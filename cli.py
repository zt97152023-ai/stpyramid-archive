"""Research CLI. The validation path runs in a fresh process."""
import argparse,hashlib,json,os,subprocess,sys
from pathlib import Path as P
root=P(__file__).resolve().parent
sys.path.insert(0,str(root/'codec'))
def sha(p):
 with p.open('rb')as h:return hashlib.file_digest(h,'sha256').hexdigest()
def write(p,t):
 with p.open('x',encoding='utf8')as h:json.dump(t,h,indent=2)
def run():
 parser=argparse.ArgumentParser()
 parser.add_argument('image',type=P);parser.add_argument('count',type=P);parser.add_argument('metadata',type=P);parser.add_argument('case',type=P)
 parser.add_argument('--affine',type=float,nargs=4,default=[1,1,0,0],metavar=('SX','SY','TX','TY'))
 parser.add_argument('--windows',type=P);parser.add_argument('--mpp',type=float);parser.add_argument('--arm',default='ST7')
 a=parser.parse_args()
 import tifffile,numpy as np
 from h5_types import capture
 from stbaseline.integrity import h5_digest
 f=a.case.resolve();f.mkdir(parents=True)
 sx,sy,tx,ty=a.affine;inputs={}
 for n,p in [('image',a.image),('count',a.count),('metadata',a.metadata)]:
  inputs[n]=dict(path=str(p.resolve()),bytes=p.stat().st_size,sha256=sha(p))
 spec=dict(inputs=inputs,shapes=[],native_sha256=[],source_semantic_sha256=h5_digest(a.count),affine=[[sx,0,tx],[0,sy,ty],[0,0,1]],windows=json.loads(a.windows.read_bytes())if a.windows else [],mpp=a.mpp)
 with tifffile.TiffFile(a.image)as t:
  for page in t.pages:
   x=np.ascontiguousarray(page.asarray(maxworkers=1));spec['shapes'].append(list(x.shape));spec['native_sha256'].append(hashlib.sha256(x).hexdigest())
 key=inputs['count']['sha256'][:16];oracle=root/'oracles'/(key+'.json');oracle.parent.mkdir(exist_ok=True)
 typed=capture(a.count)
 if not oracle.exists():write(oracle,typed)
 assert json.loads(oracle.read_bytes())==typed
 spec['typed']=sha(oracle)
 cfg=dict(samples={key:spec},affinity=list(range(0,16,2))+list(range(16,32)))
 for op in ['encode','verify']:
  if op=='verify':
   for val in inputs.values():del val['path']
  file=f/(op+'.json');write(file,cfg)
  subprocess.run([sys.executable,'-B',root/'run.py',op,file,root,key,a.arm,f],check=True)
if __name__=='__main__':run()
