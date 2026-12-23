from pathlib import Path as P
from collections import defaultdict,Counter
import sys,csv,json,statistics as st,hashlib,random,math
D=P(__file__).parent;O=D/(sys.argv[1]if len(sys.argv)>1 else 'recomputed')
O.mkdir()
def rd(n):return list(csv.DictReader((D/(n+'.csv')).open(encoding='utf-8-sig')))
def put(n,t):
 if not t:return
 with (O/(n+'.csv')).open('x',encoding='utf-8-sig',newline='')as h:
  w=csv.DictWriter(h,list(dict.fromkeys(k for i in t for k in i)));w.writeheader();w.writerows(t)
def groups(t,*keys):
 d=defaultdict(list)
 for x in t:d[tuple(x[k]for k in keys)].append(x)
 return d
def q(x,f):
 a=sorted(x);k=(len(a)-1)*f;i=int(k)
 return a[i]+(a[min(i+1,len(a)-1)]-a[i])*(k-i)
def stats(x,p):
 if not x:return {}
 return {p+'_'+k:v for k,v in zip(['n','sum','mean','median','Q1','Q3','IQR'],[len(x),sum(x),st.mean(x),st.median(x),q(x,.25),q(x,.75),q(x,.75)-q(x,.25)])}
def sm(t,k):return sum(int(x[k])for x in t)
t=rd('A/sections');meta={i['id']:i for i in rd('source_index')};a=[]
for scope,g in [('sample',t),('image',list({i['image_source']:i for i in t}.values()))]:
 for pl,b in [(('ALL',),g)]+list(groups(g,'platform').items()):
  n=sm(b,'adjacent');assert n==sm(b,'levels')-len(b)
  z=dict(unit=scope,platform=pl[0],n=len(b),adjacent=n,matched=sm(b,'floor')+sm(b,'half_up'),stored=sm(b,'stored'),derived=sm(b,'levels')-sm(b,'stored'),pixel_skip=sm(b,'omitted')/sm(b,'pixels'))
  z['match_rate']=z['matched']/n
  if scope=='sample':
   z.update({i:sm(b,i)for i in ['TIFF_B','H5AD_B','JSON_B','input_B','archive_B']});z.update(image_fraction=z['TIFF_B']/z['input_B'],saving_pct=100*(1-z['archive_B']/z['input_B']),opt=sum(i['whole_archive_optimization']=='1'for i in b))
   for k in ['write_s','read_s']:z.update(stats([float(x[k])for x in b if x[k]],k))
  a.append(z)
put('A_summary',a);print('A',a[0])
def pct(x,y):return 100*(x/y-1)
def compare(gg,tag):
 rec=[];pair=[];leave=[]
 for (cand,ref),items in gg.items():
  if not items:continue
  for scope in ['all','no_NCBI601']:
   if scope!='all'and not any(r['id']=='NCBI601'for r in items):continue
   t=[r for r in items if scope=='all'or r['id']!='NCBI601']
   if not t:continue
   for met in ['B','write','read','cycle','count_dir_B','image_B','other_B']:
    if not all(r['x'].get(met)and r['y'].get(met)for r in t):continue
    x=[float(i['x'][met])for i in t];y=[float(i['y'][met])for i in t]
    if min(y)<=0:continue
    if scope!='all'and met!='count_dir_B':continue
    diff=[pct(u,v) for u,v in zip(x,y)];n=len(t)
    b=dict(candidate=cand,reference=ref,scope=scope,metric=met,n=n,same_block=all(i['x']['block']==i['y']['block']for i in t),X=sum(x),Y=sum(y),pct=pct(sum(x),sum(y)),wins=sum(d<0 for d in diff),**stats(diff,'paired_pct'))
    del b['paired_pct_sum']
    if met=='B':b['double']=sum(i['x']['B'] and float(i['x']['B'])<float(i['y']['B'])and float(i['x']['write'])<float(i['y']['write'])for i in t)
    for i,u,v,delta in zip(t,x,y,diff):pair.append(dict(id=i['id'],platform=i['platform'],source=i['src'],arm=cand,ref=ref,scope=scope,metric=met,candidate_value=u,reference_value=v,pct=delta))
    los=[]
    for src in sorted(set(i['src']for i in t)):
     ids=[j for j,r in enumerate(t)if r['src']!=src]
     if not ids:continue
     v=pct(sum(x[j]for j in ids),sum(y[j]for j in ids));los.append(v)
     leave.append(dict(arm=cand,ref=ref,scope=scope,metric=met,omit=src,n=len(ids),pct=v))
    if los:b.update(omit_min=min(los),omit_max=max(los))
    if cand in ('ST7','A7')and ref in ('J7_BP','J7_A0','K7_BP')and n>=2:
     rng=random.Random(5701);ci=[]
     for _ in range(10000):
      ids=rng.choices(range(n),k=n);ci.append(pct(sum(x[j]for j in ids),sum(y[j]for j in ids)))
     b.update(lower=q(ci,.025),upper=q(ci,.975))
    rec.append(b)
 put(tag+'_summary',rec);put(tag+'_pairs',pair);put(tag+'_leave_one',leave)
for tag,path in [('B','B/sections'),('P0B','P0B/sections')]:
 if not (D/(path+'.csv')).exists():continue
 tt=rd(path);arms={k[0]:{x['sample']:x for x in g}for k,g in groups(tt,'arm').items()};gg={}
 for cand,ref in [('ST7',k)for k in arms if k!='ST7']+[('A7','J7_BP'),('A7','J7_A0'),('K7_BP','J7_BP'),('J7_A0','J7_BP')]:
  if cand not in arms or ref not in arms:continue
  gg[cand,ref]=[dict(id=k,src=arms[cand][k]['source_group'],platform=arms[cand][k]['platform'],x=arms[cand][k],y=arms[ref][k])for k in sorted(arms[cand].keys()&arms[ref].keys())]
 compare(gg,tag)
c=rd('D/count');z=groups(c,'id');valid={k for (k,),g in z.items()if len(g)==10 and all(x['reported_source_sha']==x['source_sha']for x in g)}
strict=sorted(valid);distinct=sorted({z[k,][0]['source_sha']:k for k in sorted(valid,reverse=True)}.values())
put('D_inclusion',[dict(id=k,source_sha=g[0]['source_sha'],missing='|'.join(x['method']for x in g if x['reported_source_sha']!=x['source_sha']),complete=k in valid,unique_file=k in distinct)for (k,),g in z.items()])
agg=[]
for name,ids in [('all',sorted(k[0] for k in z)),('confirmed_ID',strict),('unique_SHA',distinct)]:
 for pl in ['ALL']+sorted(set(x['platform']for x in c)):
  m={}
  subset=set(ids);m=groups([i for i in c if i['id']in subset and pl in ('ALL',i['platform'])],'method')
  if not m:continue
  ext=min((k for k in m if k!=('Shared B8/K32',)),key=lambda k:sm(m[k],'B'))
  base={x['id']:int(x['B'])for x in m[ext]}
  for (method,),g in m.items():
   agg.append(dict(scope=name,platform=pl,method=method,n=len(g),B=sm(g,'B'),best_external=ext[0],pct=pct(sm(g,'B'),sum(base.values())),wins=sum(int(i['B'])<base[i['id']]for i in g)))
put('D_shared',agg);print('Shared',len(valid),len(distinct))
v=rd('D/row');put('D_row',[dict(arm=k[0],scope=name,n=len(l),B=sm(l,'B'),index_B=sm(l,'index_B'),core_B=sm(l,'codec_B'))for k,g in groups(v,'arm').items()for name,l in [('all',g),('omit_NCBI601',[i for i in g if i['sample']!='NCBI601'])]])
put('D_faults',[dict(arm=k[0],trust=k[1],injection=k[2],result=k[3],n=len(g))for k,g in groups(rd('B/T1_faults'),'arm','scenario','injection','result').items()])
put('D_open',[dict(arm=k[0],**stats([float(i['open_s'])for i in g],'open_s'),**stats([float(i['open_plus_first_s'])for i in g],'to_first_s'))for k,g in groups(rd('B/T1_open'),'arm').items()])

def med(g,f):return st.median(float(i[f])for i in g if int(i['rep'])>0)
for key in ['R32','R36']:
 data=rd('C/'+key);formal=key=='R36';assert len(data)==(87488 if formal else 6912)and all(r['exact']=='1' for r in data)
 result=[];unit=[];zoom=groups(rd('C/zoom'),'sample','arm')
 for (s,a),g in groups(data,'sample','arm').items():
  if formal:g=[i for i in g if i['slot']=='main']
  gg=groups(g,'id'if formal else 'task');assert len(gg)==(88 if formal else 8)
  rr=[]
  for (name,),v in gg.items():
   assert sorted(int(i['rep'])for i in v)==list(range(6))
   f=next(i for i in v if i['rep']=='0')
   if formal:l,side,n,density=f['level'],f['side'],f['n'],f['kind']
   else:
    l,side,n={'1rgb':(0,256,0),'1count':(0,256,6),'1joint':(0,256,6),'2joint':(1,256,32),'3joint':(2,512,6),'4joint':(3,512,1),'5joint':(4,1024,32),'6joint':(0,512,'all')}[name];density=''
   z=dict(sample=s,arm=a,platform=meta[s]['platform'],request=name,level=l,L0_side=side,genes=n,kind=density,rows=f['rows'],start_ms=float(f['ms']),median_ms=med(v,'ms'),count_ms=med(v,'count_ms')if name!='1rgb'else None,frames=f.get('frames'),frame_B=f.get('frame_B'),nnz=f.get('nnz'),tiles=f['tiles'],rgb_B=f.get('rgb_B',f.get('payload_rgb')))
   rr.append(z);unit.append(z)
  sub=[i for i in rr if i['L0_side']=='1024' and i['genes']=='6']if formal else [i for i in rr if i['request'].endswith('joint')]
  assert len(sub)==(40 if formal else 6)
  start=g[0];op=float(start['open_s'if formal else 'setup_s'])
  result.append(dict(sample=s,platform=meta[s]['platform'],arm=a,open_s=op,first_ms=start['ms'],open_first_s=op+float(start['ms'])/1000,first_endpoint_ms=sum(r['start_ms']for r in sub)/(8 if formal else 1),repeat_endpoint_ms=sum(r['median_ms']for r in sub)/(8 if formal else 1),zoom_wall_ms=st.mean(float(x['ms'])for x in zoom[s,a])if formal else None,count_ms=st.mean(i['count_ms']for i in rr if i['count_ms']!=None)if formal else next(i['median_ms']for i in rr if i['request']=='1count')))
 put(key+'_section',result);put(key+'_unit',unit)
 put(key+'_summary',[dict(arm=a[0],n=len(g),**{f:st.mean(float(i[f])for i in g)for f in ['open_s','first_ms','open_first_s','first_endpoint_ms','repeat_endpoint_ms','count_ms']+(['zoom_wall_ms']if formal else [])})for a,g in groups(result,'arm').items()])
 by=[]
 for field in ['platform','level','L0_side','genes','kind']if formal else ['platform','request']:
  for (a,v),gg in groups(unit,'arm',field).items():
   cells=groups(gg,'sample');by.append(dict(factor=field,category=v,arm=a,n=len(cells),tasks=len(gg),mean_ms=st.mean(st.mean(i['median_ms']for i in cell)for cell in cells.values()),mean_first_ms=st.mean(st.mean(i['start_ms']for i in cell)for cell in cells.values())))
 put(key+'_strata',by)


if (D/'P1/coverage.csv').exists():
 v=rd('P1/coverage');assert len(v)==1000
 good=[r for r in v if r['status']in ('fresh','reuse')]
 assert len(good)==len({i['sha']for i in good})==781
 snap=[];ref=groups(rd('D/count'),'id','method')
 for r in good:
  k=r['sample'];z=dict(id=k,platform=r['platform'],scope=r['scope'],A0_full_B=r['B'],A0_model_B=r['model_B'],A0_bank_B=r['bank_B'],A0_index_B=r['index_B'])
  for m in ['Shared B8/K32','BP_gene_none','BP_spot_mean','IVCSC_bz2','Pcodec']:
   y=ref[k,m][0]
   z[m]=y['B']if y['reported_source_sha']==r['sha']else None
  snap.append(z)
 put('P1_side_by_side_not_ranked',snap)
 tables=[]
 for (pl,),sub in list(groups(v,'platform').items())+[(('ALL',),v)]:
  for mode in ['fresh','reuse','unsupported','conflict']:
   t=[r for r in sub if r['status']==mode]
   if t:tables.append(dict(platform=pl,mode=mode,n=len(t),cohort=len(sub),**(stats([int(i['B'])for i in t],'B')if t[0]['B']else {})))
 put('P1_coverage',tables)
 m=rd('P1/matched');out=[]
 for (scope,),gg in groups(m,'scope').items():
  for k,t in [('all',gg),('excluding_NCBI601',[x for x in gg if x['sample']!='NCBI601'])]:
   if k!='all'and len(t)==len(gg):continue
   x=sm(t,'A0_B');y=sm(t,'BP_B');out.append(dict(scope=scope,section_set=k,n=len(t),A0=x,BP=y,pct=pct(x,y),wins=sum(int(i['A0_B'])<int(i['BP_B'])for i in t),**stats([pct(int(i['A0_B']),int(i['BP_B']))for i in t],'change')))
 put('P1_same_contract',out)
 for row in rd('P0B/sections'):
  f=D/'P0B/receipts'/(row['sample']+'_'+row['arm']+'_'+row['attempt'])
  assert hashlib.sha256((f/'RESULT.json').read_bytes()).hexdigest()==row['receipt']
  assert hashlib.sha256((f/'manifest.json').read_bytes()).hexdigest()==row['manifest']
  m=json.loads((f/'manifest.json').read_bytes());assert int(row['B'])==sum(q['bytes'] for q in m['files'].values())+(f/'manifest.json').stat().st_size
 print('Verified all new package receipts and A0 coverage')
if (D/'P1/coverage.csv').exists():
 pp=rd('P0B/sections')
 results=[]
 for (pl,),g in groups(pp,'platform').items():
  for metric in ['B','write','read','cycle']:
   x=[r for r in g if r['arm']=='ST7'];y=[r for r in g if r['arm']=='J7_BP']
   a=sum(float(r[metric])for r in x);b=sum(float(r[metric])for r in y)
   results.append(dict(platform=pl,n=len(x),metric=metric,ST7=a,J7_BP=b,pct=pct(a,b)))
 put('P0B_platform',results)
 for i in rd('P1/coverage'):
  x=json.loads((D/'P1/receipts'/(i['sample']+'.json')).read_bytes())
  assert x['sha']==i['sha'] and x['status']==i['status']
  if i['B']:assert x['matrix']==i['matrix'] and int(i['B'])==x['B']
 for i in ['selection.csv','inventory.csv','plan.md','count_freeze.csv','exclusions.csv','config.json']:
  assert hashlib.sha256((D/i).read_bytes()).hexdigest()==json.loads((D/'frozen.json').read_bytes())[i]
 rows=[]
 for tagkey in ['R32','R36']:
  for arm in sorted(set(i['arm'] for i in rd('C/'+('legacy' if tagkey=='R32' else 'arms')))):
   desc={'source':'source TIFF/H5AD','SD':'SpatialData + Zarr','split':'split root, shared reader','INDEPENDENT':'same streams, separate adapters and external map','A0_ROW':'ST7, original row order','J7_BP':'JXL e7 all + BPCells R bridge','J7_A0':'JXL e7 all + A0','ST7':'JXL e7 every 3 + A0','L7_A0':'JXL e7 L0 + A0','F7':'JXL e7 every 2 + A0','A7':'adaptive JXL e7 + A0'}
   rows.append(dict(test=tagkey,arm=arm,description=desc[arm],cpu='single',cache='OS unmanaged',storage='E source H archives'if tagkey=='R32'else 'H staged',initialization='coordinates and axes preloaded during open'))
 put('C_systems',rows)


