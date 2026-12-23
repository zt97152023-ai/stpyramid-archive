"""Common scientific envelope. Stored values are lossless; HDF5 physical layout may change."""
from pathlib import Path
import sys,os,hashlib,json,shutil,time,subprocess,struct
import ctypes,psutil
import h5py,numpy as np
from scipy.sparse import csr_matrix
from stbaseline.integrity import h5_digest,text_ids
from stbaseline.compat_axes import write_map,MAP_NAME,validate_map
from stbaseline.comparison import csr_from_h5
from stbaseline.native_wsi import _exact_skeleton
from stbaseline.lossless_metadata import _copy_attributes
from container_compare import IntegratedArchive
from stbaseline.grouped_count import GroupedCountStore
from integrated_encode import write_count_component
import count_compare as bp
from recipe_control import require,sha,read
bp.MAX_CELLS=100_000_000
R=Path(os.environ.get("FAIR_R","Rscript.exe"))
LIB=Path(os.environ.get("FAIR_LIB","."))
PROFILE="cellmajor_gene_sum"
SERIAL_CPU=24
GZIP_LEVEL={"G4":4,"G9":9}

def _pin_main_thread():
    """Keep the serial worker pinned after restoring its image-worker mask."""
    lib=ctypes.WinDLL("kernel32",use_last_error=True)
    thread=lib.GetCurrentThread
    thread.restype=ctypes.c_void_p
    call=lib.SetThreadAffinityMask
    call.argtypes=[ctypes.c_void_p,ctypes.c_size_t]
    call.restype=ctypes.c_size_t
    if not call(thread(),1<<SERIAL_CPU):
        raise ctypes.WinError(ctypes.get_last_error())

def bridge(case,action,source,out):
    # Thread affinity is not inherited by Rscript. Temporarily narrow the
    # worker process mask so all descendants run on CPU 24 from startup.
    p=psutil.Process()
    mask=p.cpu_affinity()
    require(SERIAL_CPU in mask,"R bridge requires CPU 24 in the worker mask")
    try:
        p.cpu_affinity([SERIAL_CPU])
        require(p.cpu_affinity()==[SERIAL_CPU],"R bridge affinity")
        return _call_bridge(case,action,source,out)
    finally:
        p.cpu_affinity(mask)
        _pin_main_thread()

def _call_bridge(case,action,source,out):
    env=os.environ.copy()
    tmp=case/("temp_"+action)
    tmp.mkdir()
    env.update(R_LIBS_USER=str(LIB),LANG="C",LC_ALL="C",RCPP_PARALLEL_NUM_THREADS="1",TEMP=str(tmp),TMP=str(tmp),TMPDIR=str(tmp))
    receipt=case/(action+"_bp_seconds.txt")
    start=time.perf_counter()
    p=subprocess.run([R,"--vanilla",Path(__file__).with_name("bridge.R"),action,source,out,receipt],env=env,capture_output=True,timeout=500,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    elapsed=time.perf_counter()-start
    (case/(action+"_R.log")).write_bytes(p.stdout+p.stderr)
    require(p.returncode==0,"R bridge failed "+str(p.returncode))
    return dict(bridge_s=elapsed,bp_native_s=float(receipt.read_text(encoding="utf8").strip()),bp_exit=p.returncode)
def put(path,object):
    with path.open("x",encoding="utf8",newline="") as f:json.dump(object,f,indent=2,allow_nan=False)
def write_h5(src,dst,level=4):
    require(level in GZIP_LEVEL.values(),"H5AD gzip level")
    with h5py.File(src,"r") as f,h5py.File(dst,"x") as h:
        _copy_attributes(f,h)
        for k in f:
            if k!="X":f.copy(k,h)
        def transfer(obj,parent,name):
            opts=dict(compression="gzip",compression_opts=level,shuffle=True,fletcher32=True) if obj.size else {}
            out=parent.create_dataset(name,shape=obj.shape,dtype=obj.dtype,track_times=False,**opts)
            _copy_attributes(obj,out)
            for j in range(0,len(obj),1024):out[j:j+1024]=obj[j:j+1024]
        x=f["X"]
        if isinstance(x,h5py.Dataset): transfer(x,h,"X")
        else:
            group=h.create_group("X");_copy_attributes(x,group)
            for k in x:transfer(x[k],group,k)
def count_encode(src,meta,levels,ident,dest,schema,kind,case):
    detail={}
    if kind in ("A0","A2"):
        write_count_component(src,meta,{"levels":levels},ident,dest,schema,count_arm=kind)
    else:
        dest.mkdir()
        scientific=dest/"science.h5"
        shutil.copyfile(meta,dest/"HEST_metadata.json")
        semantic=h5_digest(src)
        if kind=="BP":
            _exact_skeleton(src,scientific)
            a=csr_from_h5(src)
            perm=bp.stable_sum_order(a,"genes")
            bp._write_layout(dest,a.shape,PROFILE,ident["h5ad"]["sha256"],perm)
            x=a[:,perm].tocsr()
            x.sort_indices()
            ipc=case/"bp_input.bin"
            with ipc.open("xb") as f:
                f.write(struct.pack("<iii",*x.shape,x.nnz));x.indptr.astype("<i4").tofile(f);x.indices.astype("<i4").tofile(f);x.data.astype("<f8").tofile(f)
            detail=bridge(case,"encode",ipc,dest/"counts.bp")
        elif kind in GZIP_LEVEL:write_h5(src,scientific,GZIP_LEVEL[kind])
        else:raise ValueError(kind)
        files={p.relative_to(dest).as_posix():dict(bytes=p.stat().st_size,sha256=sha(p)) for p in sorted(dest.rglob("*")) if p.is_file()}
        binding=dict(method=kind,sources=ident,expression=dict(schema[0],path="science.h5",semantic_sha256=semantic),
            image={"levels":levels},mapping={"spatial_key":"spatial","xy_to_level0":[[1,0,0],[0,1,0],[0,0,1]]},attachments=["HEST_metadata.json"],files=files)
        put(dest/"manifest.json",binding)
    with h5py.File(dest/"science.h5","r") as f:write_map(dest/MAP_NAME,text_ids(f["var"]))
    return detail
def count_decode(folder,bind,kind,case):
    restored=case/"decoded.h5ad"
    science=folder/"science.h5"
    detail={}
    with h5py.File(science,"r") as f:validate_map(folder/MAP_NAME,text_ids(f["var"]))
    require(bind["method"]=={"BP":"BP","A0":"Shared_2","A2":"Shared_2","G4":"G4","G9":"G9"}[kind],"codec")
    if kind in GZIP_LEVEL:shutil.copyfile(science,restored)
    else:
        shape=bind["expression"]["shape"]
        if kind=="BP":
            layout,_,gene=bp.load_layout(folder,shape)
            require(layout["profile"]==PROFILE and layout["source_h5ad_sha256"]==bind["sources"]["h5ad"]["sha256"],"permutation index")
            tmp=case/"bp_output.bin"
            detail=bridge(case,"decode",folder/"counts.bp",tmp)
            with tmp.open("rb") as f:
                n,g,nz=struct.unpack("<iii",f.read(12))
                require([n,g]==list(shape) and 0<=nz<=n*g,"dimensions")
                p=np.fromfile(f,"<i4",n+1);i=np.fromfile(f,"<i4",nz);x=np.fromfile(f,"<f8",nz)
                require(not f.read(1) and len(x)==nz and p[-1]==nz and np.all((x>=0)&(x<=4294967295)&(x==np.floor(x))),"count returned")
            vals=csr_matrix((x.astype(np.uint32),i,p),shape=(n,g))[:,gene].tocsr()
            vals.sort_indices()
        elif kind in ("A0","A2"):
            store=GroupedCountStore(folder,expected_shape=shape)
            try:
                require(store.marginal==(kind=="A0"),"wrong marginal/causal profile")
                vals=store.sparse_all()
            finally:store.close()
        else:raise ValueError(kind)
        IntegratedArchive._write_count_matrix(science,restored,vals)
    return restored,detail
