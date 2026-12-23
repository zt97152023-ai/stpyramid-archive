from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.colors import HexColor
from pathlib import Path
from xml.sax.saxutils import escape
import csv,math
P=Path(__file__).resolve().parent
def data(n):return list(csv.DictReader((P/'source'/(n+'.csv')).open(encoding='utf-8-sig')))
W,H=1000,1065
c=Canvas(str(P/'Figure4.pdf'),pagesize=(W,H));c.setTitle('STPyramid | Storage and multiscale joint access')
v=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="180mm" height="191.70mm">']
ink='#172B3C';grey='#496076';grid='#D8E1E5';green='#00796A';rust='#A14E1C';blue='#28589A';white='#FFFFFF'
def txt(x,y,t,s=15,a='start',co=ink,b=False):
 t=str(t);c.setFont('Helvetica-Bold' if b else 'Helvetica',s);c.setFillColor(HexColor(co));{'start':c.drawString,'middle':c.drawCentredString,'end':c.drawRightString}[a](x,H-y,t)
 v.append(f'<text x="{x}" y="{y}" font-family="Arial, Helvetica, sans-serif" font-weight="{700 if b else 400}" text-anchor="{a}" font-size="{s}" fill="{co}">{escape(t)}</text>')
def line(x,y,X,Y,color=grid,w=1,dash=False):
 c.setLineWidth(w);c.setDash([5,4]if dash else []);c.setStrokeColor(HexColor(color));c.line(x,H-y,X,H-Y);c.setDash([])
 v.append(f'<line x1="{x}" y1="{y}" x2="{X}" y2="{Y}" stroke="{color}" stroke-width="{w}" stroke-dasharray="{"5 4" if dash else "none"}"/>')
def rect(x,y,w,h,f,stroke=None):
 c.setLineWidth(2);c.setFillColor(HexColor(f));c.setStrokeColor(HexColor(stroke or f));c.rect(x,H-y-h,w,h,fill=1,stroke=int(stroke!=None));v.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{f}" stroke="{stroke or "none"}" stroke-width="2"/>')
def mark(x,y,col,r=5,diamond=False):
 c.setFillColor(HexColor(col));c.setStrokeColor(HexColor(white));c.setLineWidth(1)
 if diamond:
  p=c.beginPath();p.moveTo(x,H-y+r);p.lineTo(x+r,H-y);p.lineTo(x,H-y-r);p.lineTo(x-r,H-y);p.close();c.drawPath(p,stroke=1,fill=1);v.append(f'<polygon points="{x},{y-r} {x+r},{y} {x},{y+r} {x-r},{y}" fill="{col}" stroke="white"/>')
 else:c.circle(x,H-y,r,stroke=1,fill=1);v.append(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{col}" stroke="white"/>')
def title(x,y,a,t):
 txt(x,y,a,24,b=True);txt(x+30,y,t,18,b=True)
rect(0,0,W,H,white)
title(10,26,'a','Reconstructing a 64 × 64 region at L4')
for x,fill,label in [(618,grey,'Read stored level'),(801,white,'Reconstruct level')]:
 rect(x,13,13,13,fill,grey);txt(x+22,26,label)
for i in range(5):
 x=170+i*144;txt(x,58,'L'+str(i),15,'middle',grey,True)
for y,start,label,color in [(86,0,'L0 only',grey),(144,3,'ST7',blue)]:
 txt(20,y+5,label,17,'start',color,True)
 for i in range(start,5):
  x=170+i*144;n=1024>>i
  if i!=start:
   line(x-132,y,x-14,y,color,1.7);line(x-20,y-4,x-14,y,color,1.7);line(x-20,y+4,x-14,y,color,1.7)
  rect(x-9,y-9,18,18,color if i==start else white,color);txt(x,y+30,f'{n} × {n}',14,'middle',color)
 txt(826,y+6,'4 reductions' if not start else '1 reduction',17,'start',color,True)
txt(170,150,'Start from the closest stored finer level',15,'start',grey)
line(10,190,990,190);title(10,221,'b','Archive size and joint query time')
txt(40,249,'Six queries per section (ms)',15,'start',grey)
X=lambda n:74+(n-4.2)*188;Y=lambda n:457-(n-500)*.173
for n in [500,750,1000,1250,1500]:
 y=Y(n);line(74,y,486,y);txt(65,y+5,f'{n:,}',14,'end',grey)
for n in [4.25,4.75,5.25,5.75,6.25]:txt(X(n),479,n,14,'middle',grey)
txt(278,502,'Total archive size (GB)',15,'middle')
for r,(name,dx,dy) in zip(data('layouts'),[('L0 only',14,-2),('ST7',18,-38),('A7',75,-12),('F7',38,0),('All levels',-81,-10)]):
 x=X(float(r['B'])/1e9);y=Y(float(r['ms']));co=blue if name=='ST7' else ink
 line(x,y,x+dx,y+dy,co,1);mark(x,y,co,4.4 if name=='ST7'else 3.5)
 txt(x+dx+2,y+dy-3,name,16,'start',co,True)
title(516,221,'c','Tile requests by task')
for x,col,label in [(548,grey,'L0 only'),(650,blue,'ST7')]:rect(x,237,16,10,col);txt(x+24,248,label,14)
txt(985,248,'Speedup',14,'end',grey)
for i,r in enumerate(data('tasks')):
 y=273+32*i;txt(566,y+5,['L0','L1','L2','L3','L4','L0*'][i],15,'end')
 for j,(col,key) in enumerate([(grey,'L0_tiles'),(blue,'ST7_tiles')]):
  n=int(r[key]);w=n*.727;yy=y-11+12*j;rect(578,yy,w,10,col);txt(583+w,yy+10,n,13,'start',col,True)
 txt(985,y+5,f"{float(r['speedup']):.2f}×",16,'end',blue if i in (3,4)else grey,i in (3,4))
txt(578,477,'Tiles across 16 sections',14,'start',grey);txt(578,500,'* All genes',14,'start',grey)
line(10,521,990,521);title(10,552,'d','Per-section trade-off');title(516,552,'e','Change in ST7 query time')
for x,co,label in [(555,green,'Visium (10)'),(747,rust,'Xenium-derived (6)')]:
 mark(x,576,co,7,co==rust);txt(x+14,581,label,15)
txt(40,581,'Speedup over L0 only',15,'start',grey)
xx=lambda n:62+32*n;yy=lambda n:751-112*(n-1)
for n in [1,1.4,1.8,2.2]:
 y=yy(n);line(62,y,478,y,grey if n==1 else grid,1.2,n==1);txt(53,y+5,f'{n:.1f}×',14,'end',grey)
for n in range(0,13,2):txt(xx(n),774,n,14,'middle',grey)
for r in data('sections'):
 x=xx(float(r['extra_pct']));y=yy(float(r['speedup']));j=r['platform']=='Xenium';mark(x,y,rust if j else green,5.7 if j else 4.2,j)
txt(265,800,'Extra storage over L0 only (%)',15,'middle')
xe=lambda n:824+2.32*n
for n in [-50,-25,0,25,50]:
 x=xe(n);line(x,600,x,751,grey if not n else grid,1.2);txt(x,774,f'{n:+}' if n else '0',14,'middle',grey)
for i,label in enumerate(['L0 only','All + A0','All + BPCells']):
 y=624+i*51;txt(631,y+5,label,14,'end',ink,True)
 for j,color in enumerate([green,rust]):
  n=float(data('platform')[i+j*3]['pct']);x=xe(n);y0=y-10+20*j
  line(xe(0),y0,x,y0,color,2);mark(x,y0,color,6,j);txt(x+(-9 if n<0 else 9),y0+5,f'{n:+.2f}',13,'end' if n<0 else 'start',color,True)
txt(818,800,'Relative change in time (%)',15,'middle')
line(10,820,990,820)
for ox,letter,sub,file,maxms in [(10,'f','Fixed field','five_levels',3500),(337,'g','Round-trip zoom','zoom_wall',6300)]:
 title(ox,850,letter,sub)
 for offset,color,tag in [(14,grey,'L0 only'),(105,blue,'ST7')]:
  rect(ox+offset,868,13,9,color);txt(ox+offset+18,878,tag,14)
 txt(ox+309,878,'Mean (ms)',13,'end',grey)
 records=list(csv.DictReader((P/'R36_verified'/(file+'.csv')).open(encoding='utf-8-sig')))
 for i,row in enumerate(records):
  y=899+56*i
  txt(ox+14,y,['Visium','Xenium-derived','All sections'][i],14,b=True)
  txt(ox+309,y,f"{float(row['reduction_pct']):.2f}% less",13,'end',blue,True)
  for j,(fld,co)in enumerate([('L0_ms',grey),('ST7_ms',blue)]):
   ms=float(row[fld]);w=ms/maxms*228;yy=y+5+j*15
   rect(ox+14,yy,w,11,co);txt(ox+19+w,yy+10,f'{ms:,.2f}',13,'start',co)
title(665,850,'h','Spatial ordering of counts')
txt(679,878,'A0 relative to original row order',14,'start',grey)
xx=lambda z:681+238*z
for j,r in enumerate(data('count')):
 if j==3:continue
 y=901+39*(j if j<3 else 3)
 txt(680,y,['Count frames','Compressed frame bytes','Nonzeros in decoded frames','','Count access time'][j],14,b=True)
 val=float(r['A0'])/float(r['A0_ROW'])
 rect(681,y+6,238,12,'#DCE4EE');rect(681,y+6,238*val,12,blue)
 txt(984,y+17,f'{100*val:.2f}%',14,'end',blue,True)
txt(681,1051,'0',13,'middle',grey);txt(919,1051,'100%',13,'middle',grey)
c.showPage();c.save();(P/'Figure4.svg').write_text('\n'.join(v+['</svg>']),encoding='utf8')

