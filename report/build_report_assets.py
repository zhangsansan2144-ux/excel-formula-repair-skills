"""Build report figures and a traceable data snapshot; never run models."""
import json, hashlib, csv
from pathlib import Path
from reportlab.pdfgen import canvas
from reportlab.lib.colors import HexColor, white
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
# Public packaging adapter: use built-in fonts instead of a private runtime path.
from reportlab.pdfbase.pdfmetrics import Font
pdfmetrics.registerFont(Font("ReportSans", "Helvetica", "WinAnsiEncoding"))
pdfmetrics.registerFont(Font("ReportSans-Bold", "Helvetica-Bold", "WinAnsiEncoding"))
ROOT=Path(__file__).resolve().parent.parent
OUT=ROOT/'report/paper/figures';OUT.mkdir(parents=True,exist_ok=True)
a=json.loads((ROOT/'evaluation/analysis.json').read_text())
r=json.loads((ROOT/'evaluation/results.json').read_text())
summary=[]
for arm in ['bare','v1','v2']:
 rows=[x for x in a['rows'] if x['arm']==arm];g=[x for x in rows if x['submitted']]
 counts=[sum(x['task_success'] for x in rows),sum(x['modification_accuracy']==1 and x['regression_accuracy']<1 for x in g),sum(x['modification_accuracy']<1 and x['regression_accuracy']==1 for x in g),sum(x['modification_accuracy']<1 and x['regression_accuracy']<1 for x in g),40-len(g)]
 assert sum(counts)==40
 summary.append({'arm':arm,'categories':counts,**r['summary'][arm], 'input_tokens':sum(x['input_tokens'] or 0 for x in rows),'output_tokens':sum(x['output_tokens'] or 0 for x in rows),'total_seconds':sum(x['seconds'] for x in rows)})
c=canvas.Canvas(str(OUT/'failure_modes.pdf'),pagesize=(540,205))
colors=['#24785D','#C8822C','#497CB0','#9D5560','#AEB4BB']
labels=['Full pass','Regression only fails','Target only fails','Both fail','No submission']
for i,(label,col) in enumerate(zip(labels,colors)):
 x=10+(i%3)*180;y=191-(i//3)*17
 c.setFillColor(HexColor(col));c.rect(x,y-3,9,9,fill=1,stroke=0)
 c.setFillColor(HexColor('#222222'));c.setFont('ReportSans',11);c.drawString(x+13,y,label)
for j,s in enumerate(summary):
 y=120-j*37;c.setFont('ReportSans-Bold',12);c.setFillColor(HexColor('#222222'));c.drawRightString(60,y+9,{'bare':'Bare','v1':'Skill v1','v2':'Skill v2'}[s['arm']])
 x=75
 for n,col in zip(s['categories'],colors):
  width=n*11
  if n:
   c.setFillColor(HexColor(col));c.rect(x,y,width,25,fill=1,stroke=0);c.setFillColor(white);c.setFont('ReportSans-Bold',10.5);c.drawCentredString(x+width/2,y+9,str(int(n)))
  x+=width
c.setFillColor(HexColor('#333333'));c.setFont('ReportSans',10.5)
for n in range(0,41,10):c.drawCentredString(75+n*11,29,str(n))
c.drawCentredString(295,14,'Runs per condition (20 tasks x 2 repetitions)')
c.save()
c=canvas.Canvas(str(OUT/'pipeline.pdf'),pagesize=(540,150))
def box(x,y,w,h,title,sub,color):
 c.setStrokeColor(HexColor(color));c.setFillColor(HexColor('#F7F9FA'));c.roundRect(x,y,w,h,4,stroke=1,fill=1);c.setFillColor(HexColor('#172B3A'));c.setFont('ReportSans-Bold',10.5);c.drawCentredString(x+w/2,y+h-15,title);c.setFont('ReportSans',9.5)
 for k,t in enumerate(sub):c.drawCentredString(x+w/2,y+h-29-11*k,t)
def arrow(x1,y,x2):
 c.setStrokeColor(HexColor('#667789'));c.line(x1,y,x2,y);p=c.beginPath();p.moveTo(x2-4,y+3);p.lineTo(x2,y);p.lineTo(x2-4,y-3);c.drawPath(p)
box(5,76,108,65,'Inspect input',['Workbook + prompt','Bare / v1 / v2'],'#64748B')
box(136,76,120,65,'Propose patches',['v1: evidence + scope','v2: witnesses + copy tests'],'#497CB0')
box(279,76,116,65,'Apply and verify',['Preserve XLSX package','Recalculate + inspect'],'#24785D')
box(418,76,117,65,'Seal submission',['No grading feedback','Budget: 300 s / 15 calls'],'#64748B')
for x1,x2 in [(113,136),(256,279),(395,418)]:arrow(x1,109,x2)
c.setStrokeColor(HexColor('#64748B'));c.setDash(3,3);c.line(5,62,535,62);c.setDash()
c.setFillColor(HexColor('#333333'));c.setFont('ReportSans',9.5);c.drawCentredString(270,46,'After all 120 runs end: trusted controller loads references and grades sealed outputs')
c.setFont('ReportSans-Bold',10.5);c.drawCentredString(270,27,'Target repair checks + preservation checks = full-task result')
c.setFont('ReportSans',9);c.drawCentredString(270,11,'Scope verification proves where edits occurred; it does not prove the edits were necessary.')
c.save()
files=['evaluation/results.json','evaluation/analysis.json','evaluation/manifest.json','evaluation/supplementary-metrics.json','evaluation/grading-adapter.json']
snapshot={'summary':summary,'grouped':a['grouped'],'paired':a['paired_tasks'],'hashes':{f:hashlib.sha256((ROOT/f).read_bytes()).hexdigest() for f in files},'skill_sizes':{v:{'bytes':len((ROOT/f'skills/excel-formula-repair{suffix}/SKILL.md').read_bytes()),'whitespace_words':len((ROOT/f'skills/excel-formula-repair{suffix}/SKILL.md').read_text().split())} for v,suffix in [('v1',''),('v2','-v2')]}}
(ROOT/'report/evidence').mkdir(parents=True, exist_ok=True)
(ROOT/'report/evidence/report-data.json').write_text(json.dumps(snapshot,indent=2)+'\n')
print(json.dumps({'summary':summary,'skill_sizes':snapshot['skill_sizes']},indent=2))
