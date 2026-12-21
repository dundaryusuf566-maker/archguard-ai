# Render the roadmap PDF from docs/plan-data.json:
# i18n: skip-module · this module renders the Turkish roadmap PDF; its text stays Turkish on purpose.
#   python tools/project.py docs      (once: pinned reportlab from requirements-docs.txt under .ci-bin/docs)
#   python tools/render_plan.py [--date "17 ARALIK 2026"] [--out output/pdf/ArchGuard-AI-Yol-Haritasi.pdf]
# Arial is used when present; Liberation Sans has identical metrics and keeps the layout on Linux.
__import__("sys").path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))  # i18n is in the project root
from i18n import tr
from pathlib import Path
import json
import sys
ROOT=Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT/".ci-bin"/"docs"))
from reportlab.pdfgen import canvas  # noqa: E402
from reportlab.pdfbase import pdfmetrics as fm  # noqa: E402
from reportlab.pdfbase.ttfonts import TTFont  # noqa: E402
from reportlab.lib.colors import HexColor  # noqa: E402
from reportlab.lib.utils import simpleSplit  # noqa: E402
FONTS=[('C:/Windows/Fonts/arial.ttf','C:/Windows/Fonts/arialbd.ttf'),
 ('/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf','/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf'),
 ('/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf','/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf'),
 ('/Library/Fonts/Arial.ttf','/Library/Fonts/Arial Bold.ttf')]
regular,bold=next((pair for pair in FONTS if all(Path(f).exists() for f in pair)),(None,None))
if regular is None:
 sys.exit(tr('Arial veya Liberation Sans bulunamadı'))
fm.registerFont(TTFont('A',regular));fm.registerFont(TTFont('B',bold))
args=sys.argv[1:]
def option(name,default):
 return args[args.index(name)+1] if name in args else default
data=json.loads((ROOT/'docs/plan-data.json').read_bytes())
pages=data['pages'];cover=data['cover']
DATE=option('--date',cover['date'])
out=Path(option('--out',str(ROOT/'output/pdf/ArchGuard-AI-Yol-Haritasi.pdf')))
TOTAL=len(pages)+1
out.parent.mkdir(parents=True,exist_ok=True)
w,h=595,842
c=canvas.Canvas(str(out),pagesize=(w,h))
c.setAuthor("ArchGuard AI")
c.setTitle(cover['title'])
navy='#102740';mint='#62E2CC';teal='#006E68';slate='#415A70';blue='#285EAB';line='#D5E1E8';white='#FFFFFF';light='#EFF5F8'
def rect(x,y,W,H,color,r=0):
 c.setFillColor(HexColor(color));c.roundRect(x,h-y-H,W,H,r,fill=1,stroke=0)
def txt(x,y,s,size=11,font='A',color=navy,right=False):
 c.setFillColor(HexColor(color));c.setFont(font,size)
 wid=fm.stringWidth(s,font,size)
 assert (x-wid>=0 if right else x+wid<594),(x,s,wid)
 (c.drawRightString if right else c.drawString)(x,h-y,s)
def para(x,y,s,W,size=11,color=slate,dy=15,font='A'):
 for row in s.splitlines():
  for t in simpleSplit(row,font,size,W):
   txt(x,y,t,size,font,color);y+=dy
 return y
def bookmark(n,title):
 c.bookmarkPage('p'+str(n));c.addOutlineEntry(title,'p'+str(n))
def foot(n):
 rect(38,791,519,1,line)
 txt(38,813,'ARCHGUARD AI     /     '+DATE,9,'B',slate)
 txt(300,813,'İçindekilere dön' if n!=1 else 'YEREL PİLOT',9,'B',teal)
 c.linkRect('İçindekiler','p1',(295,22,385,44),relative=0,thickness=0)
 txt(557,813,f'{n:02}   /   {TOTAL:02}',10,'B',navy,True)
 c.showPage()
bookmark(1,'ArchGuard AI • İçindekiler')
rect(0,0,w,238,navy)
txt(38,41,'ARCHGUARD AI     /     ÜRÜN GELİŞTİRME',11,'B',mint)
txt(557,41,DATE,10,'B',white,True)
txt(38,93,'Uygulama ve teslim planı',33,'B',white)
txt(38,125,cover['subtitle'],14,'A',mint)
para(38,160,cover['lead'],490,11.5,white,16)
rect(38,218,519,71,light,9)
for x,(num,desc) in zip((54,231,408),cover['stats']):
 txt(x,251,num,22,'B',teal);txt(x,272,desc,10,'B',slate)
txt(38,324,'İçindekiler',18,'B')
txt(557,323,'Başlığı seçerek sayfaya gidin',9.5,'A',slate,True)
for i,p in enumerate(pages):
 y=352+i*min(23,322/max(1,len(pages)-1))
 t=p[0].split(' · ',1)
 txt(40,y,t[0] if len(t)>1 else '—',10,'B',teal)
 txt(97,y,t[-1],11,'B' if len(t)==1 else 'A')
 txt(551,y,str(i+2).zfill(2),10,'B',blue,True)
 c.linkRect(p[0],'p'+str(i+2),(36,h-y-5,558,h-y+13),relative=0,thickness=0)
 rect(38,y+6,519,.55,line)
rect(38,699,519,77,'#E5F6F2',8)
txt(52,720,'Pilot sınırları',11,'B',teal)
para(52,739,cover['limits'],490,10,navy,14)
foot(1)
for n,p in enumerate(pages,2):
 title,intro,rows,end=p[:4];stage=len(p)>4
 bookmark(n,title)
 code,head=title.split(' · ',1) if stage else ('',title)
 color=teal if n<8 else blue if n<13 else '#6A458E' if n<16 or not stage else '#B5552B'
 rect(0,0,w,7,color)
 txt(38,38,'ARCHGUARD AI     /     '+('AŞAMA '+code if stage else 'PROJE REHBERİ'),10,'B',color)
 txt(557,38,'ÖNERİLEN PLAN' if stage else 'YEREL PİLOT',9,'B',slate,True)
 txt(38,80,head,min(24,515*24/fm.stringWidth(head,'B',24)),'B')
 yy=para(38,106,intro,517,11.4,slate,15.5)
 if stage:
  rect(38,yy+1,519,44,light,6)
  txt(49,yy+18,'ÖN KOŞUL',8.7,'B',color);txt(126,yy+18,p[4],10,'B')
  txt(49,yy+34,'KAYNAKLAR',8.7,'B',color);txt(126,yy+34,p[5],9.5)
  yy+=54
 y=yy+9
 endY=677
 size=10.8 if n!=3 else 10.3
 lead=14.3 if n!=3 else 13.4
 def heights():
  return [31+lead*sum(len(simpleSplit(line,'A',size,445)) for line in row[2].splitlines()) for row in rows]
 while sum(heights())>endY-y:
  size-=.1;lead-=.15
 assert size>9.4,(n,size)
 gap=(endY-y-sum(heights()))/len(rows)
 for row,rh in zip(rows,heights()):
  num,label,body=row[:3]
  rect(38,y+1,55,22,light,5);txt(45,y+16,num,10,'B',color)
  txt(107,y+16,label,12,'B',blue if len(row)>3 else navy)
  if len(row)>3:
   txt(550,y+15,'AÇ  >',8.8,'B',blue,True)
   c.linkURL(row[3],(105,h-y-22,557,h-y),relative=0,thickness=0)
  tail=para(107,y+34,body,445,size,slate,lead)
  y+=rh+gap
  if row!=rows[-1]:rect(38,y-6,519,.6,line)
 rect(38,687,519,89,light,8);rect(38,687,4,89,color)
 txt(53,707,'KABUL ÖLÇÜTÜ' if stage else 'KONTROL NOTU',9.4,'B',color)
 bottom=para(53,726,end,487,10.5,navy,14)
 assert bottom<788,(n,bottom)
 foot(n)
c.save()
print(f'{out} · {TOTAL} sayfa · {Path(regular).name}')
