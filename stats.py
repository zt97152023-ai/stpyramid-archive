from pathlib import Path
import zipfile,sys,io,json,statistics as st,hashlib,csv
from collections import defaultdict
D=Path(__file__).resolve().parent
def read(f):return list(csv.DictReader((D/f).open(encoding='utf-8-sig')))
def put(f,a):
 with (D/'source'/f).open('w',encoding='utf-8-sig',newline='')as h:
  w=csv.DictWriter(h,list(a[0]));w.writeheader();w.writerows(a)
p=Path(sys.argv[1])if len(sys.argv)>1 else D.parent/'STPyramid_R36_delta_verified_ROI.zip'
assert hashlib.sha256(p.read_bytes()).hexdigest()=='0382223ab546a1e1f83c9fc322ba83b3e3dccd576ffb4118c266e6c496393333'
z=zipfile.ZipFile(p)
def rows(f):return list(csv.DictReader(io.StringIO(z.read(f).decode('utf-8-sig'))))
pmap={i['id']:i['platform']for i in read('source/sections.csv')}
d={i['id']:i for i in read('denominator.csv')};assert len(d)==1408
for q in rows('requests.csv'):assert q['count']==d[q['id']]['digest'] and q['sample']==d[q['id']]['sample']
out=[];cf=[];trace=[]
for k,pl in pmap.items():
 for a in 'ST7 L7_A0 A0_ROW J7_A0 F7 A7 INDEPENDENT J7_BP SD source'.split():
  def session(slot):
   pref='sessions/'+k+'/'+a+'/'+slot+'/'
   h=json.loads(z.read(pref+'PASS.json'));buf=z.read(pref+'raw.jsonl');assert hashlib.sha256(buf).hexdigest()==h['raw']
   t=[json.loads(r)for r in buf.splitlines()];assert h['n']==len(t)and all(i['exact']==1 for i in t)
   return t,h['wall_including_checks_s']*1000
  t,_=session('main');assert len(t)==528
  q=defaultdict(list)
  for i in t:q[i['id']].append(i)
  assert len(q)==88
  levels=[[]for x in range(5)];counts=[]
  for j,g in q.items():
   assert [i['rep']for i in g]==list(range(6))
   r=g[0];ct=st.median(i['count_ms']for i in g[1:]);counts.append(ct)
   if r['side']==1024 and r['n']==6:levels[r['level']].append(st.median(i['ms']for i in g[1:]))
   if a in ['ST7','A0_ROW']:
    for f in ['frames','nnz','frame_B']:assert len({v[f]for v in g})==1
    cf.append(dict(sample=k,arm=a,request=j,returned=int(d[j]['output_nnz']),frames=r['frames'],B=r['frame_B'],nnz=r['nnz'],count_ms=ct))
  assert all(len(l)==8 for l in levels)
  times=[]
  for slot in ['z0','z1']:
   t,ms=session(slot);assert [i['level']for i in t]==[0,1,2,3,4,3,2,1,0]
   times.append(ms);trace.append(dict(sample=k,arm=a,slot=slot,ms=ms))
  out.append(dict(sample=k,platform=pl,arm=a,five_ms=sum(map(st.mean,levels)),zoom_ms=st.mean(times),count_ms=st.mean(counts),**{'L'+str(j):st.mean(l)for j,l in enumerate(levels)}))
put('R36_sections.csv',out);put('R36_zoom.csv',trace);put('R36_frames.csv',cf)
for a in ['ST7','L7_A0','F7','J7_A0','A7','INDEPENDENT','J7_BP','source','SD','A0_ROW']:
 t=[r for r in out if r['arm']==a];print(a,*[round(st.mean(i[k]for i in t),2)for k in ['five_ms','zoom_ms','count_ms','L0','L1','L2','L3','L4']])
x=read('R36_verified/count.csv')
for a,col in [('ST7','A0'),('A0_ROW','A0_ROW')]:
 g=[i for i in cf if i['arm']==a];assert len(g)==1408
 x[3][col]=sum(i['nnz']for i in g)/sum(i['returned']for i in g)
x[3]['reduction_pct']=100*(1-x[3]['A0']/x[3]['A0_ROW'])
print('amplification',x[3]);put('count.csv',x)
for table,m in [('five_levels','five_ms'),('zoom_wall','zoom_ms')]:
 for i in read('R36_verified/'+table+'.csv'):
  for a,col in [('ST7','ST7_ms'),('L7_A0','L0_ms')]:
   assert abs(st.mean(x[m]for x in out if x['arm']==a and i['platform']in ['All',x['platform']])-float(i[col]))<1e-6
print('count wins',sum(x['count_ms']<y['count_ms'] for x,y in zip([i for i in out if i['arm']=='ST7'],[i for i in out if i['arm']=='A0_ROW'])))
