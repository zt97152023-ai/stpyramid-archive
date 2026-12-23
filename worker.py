"""Matched research-only TIFF/H5AD writer and reader. Not a release-format writer.

Pass the fixed HEST input map, Count checkout and a fresh case directory.
Only trusted local trial directories are inputs to this research benchmark.
"""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import hashlib,json,os,struct,sys,time,zlib

for env in ("OMP_NUM_THREADS","NUMBA_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS"):
    os.environ[env]="1"
import psutil
import numpy as np
import imagecodecs
import tifffile
import h5py

from recipe_control import require,reduce,sha,read,size
TILE=256
ENTRY=struct.Struct("<QII")
PROFILE="stp-affine-st7-v2"


def write(p,x):
    with p.open("x",encoding="utf8") as f:
        json.dump(x,f,ensure_ascii=True,allow_nan=False,indent=2)


def record(path):
    return {"bytes":path.stat().st_size,"sha256":sha(path)}


def rgb_digest(image):
    return hashlib.sha256(memoryview(image)).hexdigest()


def places(shape):
    h,w,c=shape
    require(c==3 and h>0 and w>0 and h*w*3<2**32,"shape")
    for y in range(0,h,TILE):
        for x in range(0,w,TILE):
            yield x,y,min(TILE,w-x),min(TILE,h-y)


from count_adapter import count_decode,count_encode
def pixels(b,h,w):
    if EFFORT==0:
        return imagecodecs.delta_decode(np.frombuffer(imagecodecs.zstd_decode(b),dtype=np.uint8).reshape(h,w,3),axis=1)
    return imagecodecs.jpegxl_decode(b,numthreads=1)

from rgb_adapt import emit

def encode(case,spec,policy,cores):
    from integrated_encode import write_count_component
    from source_guard import read_locked_source
    from stbaseline.compat_axes import MAP_NAME, write_map
    from stbaseline.integrity import text_ids
    from stbaseline.native_wsi import _count_preflight
    from stbaseline.count_limits import SHARED2_MAX_COUNT_ENTRIES
    require(policy in ("all","every3","every2","L0","adaptive"),"policy")
    inputs={k:Path(v["path"]) for k,v in spec["inputs"].items()}
    stage=case/"stage"
    target=case/"archive"
    require(not target.exists() and not stage.exists(),"fresh case required")
    phases={"fingerprint":0.0,"tiff":0.0,"rule":0.0,"image":0.0,"count":0.0,"finalize":0.0}
    t0=time.perf_counter()
    stage.mkdir()
    with ExitStack() as stack:
        handles={k:stack.enter_context(read_locked_source(p)) for k,p in inputs.items()}
        source={k:h.fingerprint() for k,h in handles.items()}
        for k,fields in source.items():
            require(fields=={a:spec["inputs"][k][a] for a in ("bytes","sha256")},"input hash")
        phases["fingerprint"]=time.perf_counter()-t0
        rasters=[]
        digests=[]
        with tifffile.TiffFile(inputs["image"]) as tif:
            for level,page in enumerate(tif.pages):
                t=time.perf_counter()
                raster=np.ascontiguousarray(page.asarray(maxworkers=cores))
                require(raster.ndim==3 and raster.dtype==np.uint8 and raster.shape[-1]==3,"RGB8 required")
                dig=rgb_digest(raster)
                require(dig==spec["native_sha256"][level] and list(raster.shape)==spec["shapes"][level],"source pixel digest")
                rasters.append(raster)
                digests.append(dig)
                phases["tiff"]+=time.perf_counter()-t
                print("scan",level,raster.shape,flush=True)
        require(digests==spec["native_sha256"],"source level count")
        with (stage/"rgb.bank").open("xb") as bank,(stage/"index.bin").open("xb") as index:
            levels,diagnostic=emit(rasters,policy,EFFORT,cores,bank,index,phases)
        for item,d in zip(levels,digests,strict=True):item["pixel_sha256"]=d
        print("image",diagnostic["mask"],diagnostic["trials"],flush=True)
        del raster,rasters
        t=time.perf_counter()
        metadata=[{k:l[k] for k in ("level","shape","pixel_sha256")} for l in levels]
        schema=_count_preflight(inputs["count"],"spatial",max_cells=SHARED2_MAX_COUNT_ENTRIES)
        detail=count_encode(inputs["count"],inputs["metadata"],metadata,
                   {"wsi":source["image"],"h5ad":source["count"]},stage/"count",schema,KIND,case)
        affine=spec['affine']
        mat=np.asarray(affine,dtype=float)
        require(mat.shape==(3,3) and np.isfinite(mat).all() and mat[0,0]>0 and mat[1,1]>0 and mat[0,1]==mat[1,0]==0 and affine[2]==[0,0,1],"invalid map")
        f=stage/'count/manifest.json'; obj=read(f);obj["mapping"]["xy_to_level0"]=affine
        f.write_text(json.dumps(obj),encoding='utf8')
        phases["count"]=time.perf_counter()-t
        t=time.perf_counter()
        for handle in handles.values():handle.check()
        files={p.relative_to(stage).as_posix():record(p) for p in sorted(stage.rglob("*")) if p.is_file()}
        info=dict(format=PROFILE,tile=TILE,effort=EFFORT,policy=policy,levels=levels,sources=source,
                  count=KIND,affine=affine,windows=spec["windows"],mpp=spec["mpp"],files=files)
        write(stage/"manifest.json",info)
        require(read(stage/"manifest.json")==info,"manifest")
        stage.rename(target)
        phases["finalize"]=time.perf_counter()-t
    elapsed=time.perf_counter()-t0
    write(case/"PUBLISHED.json",dict(write_s=elapsed,image_diagnostics=diagnostic,count_adapter=detail,phases=phases,archive_bytes=size(target),
          manifest_sha256=sha(target/"manifest.json"),cpus=psutil.Process().cpu_affinity()))


def decode_tile(job):
    bits,crc,h,w=job
    require(zlib.crc32(bits)==crc,"tile CRC")
    image=pixels(bits,h,w)
    require(image.shape==(h,w,3) and image.dtype==np.uint8,"decode")
    return image


def check(case,spec,policy,cores):
    from container_compare import IntegratedArchive
    from h5_types import capture,validate
    from stbaseline.compat_axes import MAP_NAME, validate_map
    from stbaseline.grouped_count import GroupedCountStore
    from stbaseline.integrity import h5_digest, text_ids
    archive=case/"archive"
    pub=read(case/"PUBLISHED.json")
    start=time.perf_counter()
    require(sha(archive/"manifest.json")==pub["manifest_sha256"] and size(archive)==pub["archive_bytes"],"archive ledger")
    m=read(archive/"manifest.json")
    require(m["format"]==PROFILE and m["tile"]==TILE and m["effort"]==EFFORT and m["count"]==KIND and m["policy"]==policy,"profile")
    require(m["affine"]==spec["affine"] and m["windows"]==spec["windows"] and m["mpp"]==spec["mpp"],"mapping")
    require(set(m["files"])|{"manifest.json"}=={p.relative_to(archive).as_posix() for p in archive.rglob("*") if p.is_file()},"unlisted files")
    for k,v in m["files"].items():
        require(record(archive/k)==v,k)
    for k,v in m["sources"].items():
        require(v=={field:spec["inputs"][k][field] for field in ("bytes","sha256")},"source bindings")
    require(m["files"]["count/HEST_metadata.json"]==m["sources"]["metadata"],"original metadata")
    files_s=time.perf_counter()-start
    ct=archive/"count"
    binding=read(ct/"manifest.json")
    require(binding["mapping"]["xy_to_level0"]==m["affine"],"Count binding")
    require(binding["mapping"]["spatial_key"]=="spatial" and binding["sources"]=={"wsi":m["sources"]["image"],"h5ad":m["sources"]["count"]},"source identity")
    require(binding["image"]["levels"]==[{k:l[k] for k in ("level","shape","pixel_sha256")} for l in m["levels"]],"common levels")
    require([l["shape"] for l in m["levels"]]==spec["shapes"],"dimensions")
    for name,fields in binding["files"].items():require(m["files"]["count/"+name]==fields,"inner binding")
    restored,detail=count_decode(ct,binding,KIND,case)
    require(h5_digest(restored)==binding["expression"]["semantic_sha256"]==spec["source_semantic_sha256"],"H5AD semantics")
    count_s=time.perf_counter()-start-files_s
    native=[]
    depth=0
    with ThreadPoolExecutor(max_workers=cores) as pool,(archive/"rgb.bank").open("rb") as bank,(archive/"index.bin").open("rb") as index:
        for level,item in enumerate(m["levels"]):
            require(item["level"]==level and item["start"]*ENTRY.size==index.tell(),"level order")
            rule=item["rule"]
            if rule=="store":
                depth=0
                image=np.empty(item["shape"],dtype=np.uint8)
                desc=list(places(item["shape"]))
                require(len(desc)==item["records"],"tile grid")
                for base in range(0,len(desc),128):
                    batch=desc[base:base+128]
                    jobs=[]
                    for x,y,w,h in batch:
                        off,n,crc=ENTRY.unpack(index.read(ENTRY.size))
                        require(off==bank.tell() and 0<n<2**24,"tile span")
                        jobs.append((bank.read(n),crc,h,w))
                    for (x,y,w,h),arr in zip(batch,pool.map(decode_tile,jobs),strict=True):
                        image[y:y+h,x:x+w]=arr
            else:
                require(level>0 and (policy in ("L0","adaptive") or (policy=="every3" and level%3) or (policy=="every2" and level%2)) and item["records"]==0,"missing anchor")
                depth+=1
                require(policy!="adaptive" or depth<=3,"adaptive depth")
                image=reduce(image,item["shape"],rule)
            h=rgb_digest(image)
            require(h==item["pixel_sha256"]==spec["native_sha256"][level],"native hash L"+str(level))
            native.append(h)
        require(not bank.read(1) and not index.read(1),"record directory")
        require(native==spec["native_sha256"],"incomplete pyramid")
    read_s=time.perf_counter()-start
    t=time.perf_counter()
    require(sha(ORACLE)==spec["typed"],"type oracle")
    require(validate(restored,read(ORACLE))["ok"],"typed data")
    extra=time.perf_counter()-t
    write(case/"RESULT.json",dict(state="PASS",count_adapter=detail,kind=KIND,effort=EFFORT,policy=policy,read_s=read_s,check_files_s=files_s,
          restore_count_s=count_s,read_rgb_s=read_s-count_s-files_s,extra_typed_s=extra,
          native_sha256=native,rules=[l["rule"] for l in m["levels"]],typed_exact=True,source_json_exact=True,
          members=len(m["files"]),publish=pub,cpus=psutil.Process().cpu_affinity()))


