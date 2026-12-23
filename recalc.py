import csv,io,json,sys,zipfile,hashlib,statistics as st
from pathlib import Path
P=Path(__file__).resolve().parent
dest=P/'source'
dest.mkdir(exist_ok=True)
def sha(x):return hashlib.sha256(x).hexdigest()
def write(n,x):
 with (dest/(n+'.csv')).open('w',encoding='utf-8-sig',newline='')as h:
  w=csv.DictWriter(h,list(x[0]));w.writeheader();w.writerows(x)
src=Path(sys.argv[1]) if len(sys.argv)>1 else P.parent/'STPyramid_R32_ROI_6912_verified.zip'
assert sha(src.read_bytes())=='086a78de30922d31ce30a95d9f12e00539bad5112819d054e4b0bd2bc68b5e46'
z=zipfile.ZipFile(src)
def rows(f):return list(csv.DictReader(io.StringIO(z.read(f).decode('utf-8-sig'))))
for l in z.read('SHA256SUMS').decode().splitlines():
 h,f=l.split('  ',1);assert h==sha(z.read(f))
p=json.loads(z.read('formal2/protocol.json'));S=list(p['plans']);A=p['arms'];T=list(p['plans'][S[0]]);J=T[2:]
plat={r['sample']:r['platform']for r in rows('measured.csv')};assert len(S)==16
M={};data=[];seen={};n=0
for k in S:
 for a in A:
  raw=rows('formal2/'+k+'_'+a+'.csv');assert len(raw)==48
  for j in T:
   t=[i for i in raw if i['task']==j];assert list(map(int,[i['rep']for i in t]))==list(range(6))
   for i in t:
    assert i['exact']=='1'and i['sample']==k and i['arm']==a and seen.setdefault((k,j),i['hash'])==i['hash']
   n+=len(t)
   if j in J:
    assert len(set((i.get('tiles'),i.get('payload_rgb'))for i in t))==1
    M[k,a,j]=dict(id=k,platform=plat[k],arm=a,task=j,ms=st.median(float(i['ms'])for i in t[1:]),first_ms=float(t[0]['ms']),tiles=t[0].get('tiles',''),B=t[0].get('payload_rgb',''))
assert n==6912
write('joint',list(M.values()))
L='L7_A0';K='ST7';F='J7_A0'
def cost(a,ss=S,js=J,m='ms'):return sum(float(M[k,a,j][m])for k in ss for j in js)
def acc(k,a):return json.loads(z.read(f'evidence/{k}/{a}/ACCEPTED.json'))
def size(a):return sum(acc(k,a)['archive_bytes']for k in S)
layouts=[dict(arm=a,B=size(a),ms=cost(a)/16,write_s=st.mean(acc(k,a)['write_s']for k in S),speedup=cost(L)/cost(a))for a in [L,K,'A7','F7',F]]
sections=[dict(id=k,platform=plat[k],extra_pct=100*(acc(k,K)['archive_bytes']/acc(k,L)['archive_bytes']-1),speedup=cost(L,[k])/cost(K,[k]))for k in S]
tasks=[dict(task=j,L0_tiles=int(cost(L,S,[j],'tiles')),ST7_tiles=int(cost(K,S,[j],'tiles')),L0_ms=cost(L,S,[j]),ST7_ms=cost(K,S,[j]),speedup=cost(L,S,[j])/cost(K,S,[j]))for j in J]
platform=[]
for g in ['Visium','Xenium','All']:
 ss=[s for s in S if plat[s]==g or g=='All']
 for a in [L,F,'J7_BP']:
  platform.append(dict(platform=g,n=len(ss),reference=a,pct=100*(cost(K,ss)/cost(a,ss)-1),wins=sum(cost(K,[s])<cost(a,[s]) for s in ss)))
extra=sum(int(r['delta_L3'])for r in rows('tables/extra_bytes.csv'))
derived=dict(verified=n,extra_B=size(K)-size(L),L3_B=extra,L3_pct=100*extra/(size(K)-size(L)),storage=100*(size(F)-size(K))/(size(F)-size(L)),access=100*(cost(L)-cost(K))/(cost(L)-cost(F)),first_excluded=True,L0_B=cost(L,S,J,'B'),ST7_B=cost(K,S,J,'B'),combined_speedup=cost(L)/cost(K),change=100*(cost(K)/cost(L)-1))
for name,v in [('layouts',layouts),('sections',sections),('tasks',tasks),('platform',platform),('derived',[derived])]:write(name,v)
print(derived,[(t['task'],round(t['speedup'],4))for t in tasks])
