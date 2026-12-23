from pathlib import Path as P
import os,sys,json,csv,hashlib,time,shutil,traceback
D=P(__file__).resolve().parent;
for n in ('OMP','MKL','NUMBA','OPENBLAS'):os.environ[n+'_NUM_THREADS']='1'
os.environ['NUMBA_CACHE_DIR']=str(D/'numba')
sys.path.insert(0,str(D/'codec'))
import psutil

import h5py,numpy as np,zstandard as zs
from scipy.sparse import csr_matrix,csc_matrix
from stbaseline.native_wsi import _exact_skeleton,_copy_attributes
from stbaseline.integrity import text_ids,h5_digest
from stbaseline.grouped_count_encode import write_grouped_candidates
from stbaseline.grouped_count import GroupedCountStore
from axes23 import write_map,MAP_NAME,validate_map
from h5_types import capture,validate
def sha(p):
 with p.open('rb')as h:return hashlib.file_digest(h,'sha256').hexdigest()
def save(p,x):
 t=p.with_suffix('.pending');t.write_text(json.dumps(x));t.rename(p)
def rows(p):return list(csv.DictReader(p.open(encoding='utf-8-sig')))
def work(f,x,s):
 k=x['sample'];p=P(s['表达路径']);meta=P(s['元数据路径']);assert sha(p)==x['sha'] and sha(meta)==s['JSON摘要']
 uid=h5_digest(p);oracle=capture(p);tic=time.perf_counter();out=f/'component';out.mkdir()
 with h5py.File(p,'r')as h:
  g=h['X'];shape=tuple(map(int,g.attrs['shape']));a,b=shape
  assert shape==(int(x['n']),int(x['g']))and (b+255)//256<=65536 and a*b<2**63
  fmt=g.attrs['encoding-type'];assert fmt in ('csr_matrix','csc_matrix')
  data=g['data'][:];idx=g['indices'][:];ptr=g['indptr'][:]
  assert np.isfinite(data).all() and np.all(data==data.astype('uint32')) and data.max()<2**32
  ax=dict(spot_ids=text_ids(h['obs']),gene_ids=text_ids(h['var']),coordinates=h['obsm/spatial'][:])
  assert len(ax['spot_ids'])==a and len(ax['gene_ids'])==b and np.isfinite(ax['coordinates']).all()
  mat=(csr_matrix if fmt=='csr_matrix'else csc_matrix)((data.astype('int64'),idx.copy(),ptr.copy()),shape=shape)
  mat.check_format(full_check=True);mat=mat.tocsr();mat.sum_duplicates();mat.eliminate_zeros();mat.sort_indices()
  assert mat.data.max()<2**32
  # Preserve raw storage order, explicit zeros, repeated indices and data bits.
  major=np.repeat(np.arange(len(ptr)-1,dtype='int64'),np.diff(ptr))
  ri,ci=(major,idx)if fmt=='csr_matrix'else(idx,major)
  recover=np.asarray(mat[ri,ci]).reshape(-1).astype(data.dtype)
  different=np.flatnonzero(np.any(recover.view('u1').reshape(len(data),-1)!=data.view('u1').reshape(len(data),-1),axis=1))
  del major,ri,ci,recover
  aux={}
  for name,v in [('indices',idx),('indptr',ptr),('pos',different.astype('<u8')),('values',data[different])]:
   aux[name]=v.dtype.str;(out/name).write_bytes(zs.ZstdCompressor(level=5).compress(v.tobytes()))
  del data,idx,ptr
 _exact_skeleton(p,out/'science.h5');shutil.copyfile(meta,out/'HEST_metadata.json');write_map(out/MAP_NAME,ax['gene_ids'])
 variants,fit=write_grouped_candidates(mat,ax,f,count_arm='A0');assert len(variants)==1
 for item in list(variants[0].iterdir())+[f/'counts.model']:item.rename(out/item.name)
 save(out/'manifest.json',dict(version='A0-sparse-exact-v2.1',fmt=fmt,shape=shape,aux=aux,semantic=uid,source=x['sha'],files={i.name:sha(i)for i in out.iterdir()}))
 wr=time.perf_counter()-tic;del mat,ax
 tic=time.perf_counter();m=json.loads((out/'manifest.json').read_bytes());assert all(sha(out/n)==v for n,v in m['files'].items())
 store=GroupedCountStore(out,expected_shape=tuple(m['shape']));assert store.marginal
 arr=store.sparse_all(max_cells=int(a)*int(b));store.close()
 def unpack(n):return np.frombuffer(zs.ZstdDecompressor().decompress((out/n).read_bytes()),dtype=m['aux'][n])
 ix=unpack('indices');ip=unpack('indptr');ii=np.repeat(np.arange(len(ip)-1,dtype='int64'),np.diff(ip))
 v=np.asarray(arr[ii,ix]if m['fmt']=='csr_matrix'else arr[ix,ii]).reshape(-1).astype(m['aux']['values']);v[unpack('pos')]=unpack('values')
 del arr,ii
 dest=f/'decoded.h5ad';shutil.copyfile(out/'science.h5',dest)
 with h5py.File(dest,'r+')as h:
  validate_map(out/MAP_NAME,text_ids(h['var']))
  for n,u in [('data',v),('indices',ix),('indptr',ip)]:
   h['X'].move(n,'_prior');new=h['X'].create_dataset(n,data=u);_copy_attributes(h['X/_prior'],new);del h['X/_prior']
 assert h5_digest(dest)==uid and validate(dest,oracle)['ok']
 with h5py.File(dest)as h,h5py.File(p)as original:
  for n in ['X/data','X/indptr','X/indices','obsm/spatial']:assert h[n][:].tobytes()==original[n][:].tobytes()
 return dict(sample=k,source=x['sha'],layout=fmt,positions=a*b,corrections=len(different),fit=fit,B=sum(i.stat().st_size for i in out.iterdir()),source_B=p.stat().st_size,sidecar=sum((out/n).stat().st_size for n in aux),write=wr,verify=time.perf_counter()-tic,status='PASS',digest=uid)
