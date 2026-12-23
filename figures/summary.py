import statistics as st,csv,sys,math,hashlib
from pathlib import Path
D=Path(__file__).resolve().parent
def read(f):return list(csv.DictReader((D/f).open(encoding='utf-8-sig')))
t=read('sections.csv');assert len(t)==len({x['sample']for x in t})==259
ms=read('members.csv');assert sum(int(i['members'])for i in t)==len(ms)
def sm(x,k):return sum(int(i[k])for i in x)
def stats(ls,k):
 a=[float(i[k])for i in ls];q=st.quantiles(a,n=4,method='inclusive')
 return {k+'_'+x:y for x,y in zip(('n','sum','mean','q25','median','q75','max'),[len(a),sum(a),st.mean(a),*q,max(a)])}
allstats=[]
for label in ('ST','Visium','Xenium','All'):
 s=[i for i in t if label in ('All',i['platform'])];fresh=[i for i in s if i['mode']=='fresh']
 assert all(i['status']=='PASS'and bool(i['write_s'])==(i['mode']=='fresh')for i in s)
 n=len(s);b=sm(s,'archive_B');raw=sm(s,'input_B');old=sm(s,'legacy_B')
 row=dict(platform=label,n=n,reused=n-len(fresh),fresh=len(fresh),input_B=raw,TIFF_B=sm(s,'TIFF_B'),H5AD_B=sm(s,'H5AD_B'),JSON_B=sm(s,'JSON_B'),ST7_B=b,saving_pct=100*(1-b/raw),ratio=raw/b,v010_same_id_B=old,vs_v010_pct=100*(b/old-1),smaller_vs_v010=sum(int(i['archive_B'])<int(i['legacy_B'])for i in s),levels=sm(s,'levels'),stored=sm(s,'stored'),omitted=sm(s,'levels')-sm(s,'stored'),pixel_omission_pct=100*sm(s,'omitted')/sm(s,'pixels'),pass_n=n,members=sm(s,'members'),**stats(s,'archive_B'),**stats(fresh,'write_s'),**stats(s,'read_s'),**stats(s,'extra_typed_s'))
 allstats.append(row)
 print(label,*(round(row[i],5) for i in 'input_B ST7_B saving_pct ratio v010_same_id_B vs_v010_pct smaller_vs_v010 levels stored omitted pixel_omission_pct archive_B_mean write_s_mean write_s_median read_s_mean read_s_median'.split()))
 print('time',row['write_s_sum'],row['read_s_sum'],row['members'])
dest=Path(sys.argv[1])if len(sys.argv)>1 else D/'platform.csv'
with dest.open('w',encoding='utf-8-sig',newline='')as f:
 w=csv.DictWriter(f,list(allstats[0]));w.writeheader();w.writerows(allstats)

