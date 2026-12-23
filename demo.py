"""Small deterministic end-to-end test for the Windows research build."""
import json,subprocess,sys
from pathlib import Path
import numpy as np,h5py,tifffile
root=Path(__file__).resolve().parent
f=root/'example';f.mkdir()
rng=np.random.default_rng(5701)
x=rng.integers(0,256,size=(512,512,3),dtype=np.uint8)
with tifffile.TiffWriter(f/'sample.tif')as out:
 for n in range(5):
  out.write(x,photometric='rgb',tile=(256,256),metadata=None,subfiletype=int(n>0))
  h,w=x.shape[:2];x=(x.reshape(h//2,2,w//2,2,3).sum((1,3))//4).astype('uint8')
with h5py.File(f/'matrix.h5ad','x')as h:
 h.create_dataset('X',data=rng.integers(0,5,(48,32),dtype=np.uint32))
 h.create_dataset('obsm/spatial',data=rng.uniform(20,180,size=(48,2)))
 for k,n in [('obs',48),('var',32)]:
  g=h.create_group(k);g.attrs['_index']='_index';g.create_dataset('_index',data=np.array([str(i).encode()for i in range(n)]))
(f/'metadata.json').write_text('{}')
subprocess.run([sys.executable,'-B',root/'cli.py',f/'sample.tif',f/'matrix.h5ad',f/'metadata.json',f/'trial','--affine','2','2','-10','-10'],check=True)
assert json.loads((f/'trial/RESULT.json').read_bytes())['state']=='PASS'
print('PASS')
