"""Evaluate an authorized ST7 affine regional bundle with its own scientific recipe."""
import sys,json
from pathlib import Path
import numpy as np,h5py
sys.path.insert(0,str(Path(__file__).resolve().parent/'codec'))
from stbaseline.grouped_count import GroupedCountStore
from stbaseline.integrity import text_ids,sha256
from spatial import region,project,window_indices,make_tissue,scientific_record
def replay(p):
 m=json.loads((p/'manifest.json').read_bytes())
 assert m['format']=='stp-affine-st7-v2' and m['count']=='A0'
 for n,r in m['files'].items():
  f=(p/n).resolve();assert f.is_relative_to(p.resolve()) and sha256(f)==r['sha256']
 ct=p/'count';binding=json.loads((ct/'manifest.json').read_bytes());recipe=json.loads((ct/'HEST_metadata.json').read_bytes())
 assert binding['mapping']['xy_to_level0']==m['affine']
 spec=dict(mapping=m['affine'],mpp=m['mpp'])
 tissue=make_tissue(spec,recipe)
 profile={w['region']:[dict(gene=g,lo_um=i)for i in range(-200,200,40)for g in recipe['genes']]for w in m['windows']}
 with h5py.File(ct/'science.h5')as h:
  ids=np.array(text_ids(h['obs']));xy=h['obsm/spatial'][:];genes=h['var/feature_name'].asstr()[:];panel=h['var/feature_type'].asstr()[:]=='Gene Expression'
 bank=GroupedCountStore(ct,expected_shape=tuple(binding['expression']['shape']))
 out=[]
 try:
  for w in m['windows']:
   box=w['local_pixels'];rows=window_indices(project(xy,m['affine']),box)
   rgb=region(p,m['levels'][0],box)
   data=bank.read(rows,np.arange(len(genes)))
   out.extend(scientific_record('affine',spec,w['region'],rgb,ids[rows],xy[rows],data,genes,panel,tissue,profile,box))
 finally:bank.close()
 return out
if __name__=='__main__':
 if not __debug__:raise RuntimeError('Assertions required')
 with Path(sys.argv[2]).open('x')as h:json.dump(replay(Path(sys.argv[1])),h)
