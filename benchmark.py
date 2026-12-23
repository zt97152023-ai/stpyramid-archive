"""Produce the research tables from locally supplied evidence. No data download."""
from pathlib import Path
import csv,statistics as st,json,argparse
def rows(f):return list(csv.DictReader(f.open(encoding='utf-8-sig')))
def write(f,r):
 with f.open('x',encoding='utf-8')as h: json.dump(r,h,indent=2)
def main(root,out):
 out.mkdir()
 data=rows(root/'04_dev16/sections.csv');dev={x['id']for x in rows(root/'05_platform/T4_dev16_section_properties.csv')}
 assert len(dev)==16
 d=[i for i in data if i['sample']in dev]
 res={}
 for a in sorted(set(i['arm']for i in d)):
  t=[i for i in d if i['arm']==a];res[a]=dict(n=len(t),**{k:sum(float(x[k])for x in t) for k in ('B','write','read','stored','native_layers')})
 write(out/'archive.json',res)
 for tag in ['02_ST7_259/sections.csv','05_platform/evidence/count.csv']:
  rr=rows(root/tag);g={}
  for r in rr:
   key=r['platform']+'-'+r.get('method','ST7')
   g.setdefault(key,[]).append(r)
  write(out/('aggregate_'+Path(tag).stem+'.json'),{k:dict(n=len(t),B=sum(int(x.get('archive_B')or x['B'])for x in t))for k,t in g.items()})
 rv=rows(root/'03_access/R43/source/R36_sections.csv')
 write(out/'access.json',{a:{n:st.mean(float(x[n])for x in rv if x['arm']==a)for n in ['five_ms','zoom_ms','count_ms']}for a in set(i['arm']for i in rv)})
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('evidence',type=Path);p.add_argument('output',type=Path);a=p.parse_args();main(a.evidence,a.output)

