"""One item per page. The public frame is text-only; device inserts the original photo.
The manifest holds only the public image URL, never a copy of the photograph.
"""
import json
from datetime import date
from pathlib import Path
import update as u
import photos
from PIL import ImageDraw
LABELS={'local':('02','今日の北摂'),'event':('03','今週末どこ行く？'),'season':('04','今しか見られない'),'art':('05','大人のお出かけ'),'news':('06','主要ニュース')}
RECORDS=[]
SEASONAL_TEXT=None
def sd(s):
 d=date.fromisoformat(s);return f'{d.month}/{d.day}'
def label(row,k):
 if k=='news':return row.get('when','')
 if k in ('art','event'):
  return sd(row['start'])+('〜'+sd(row['end']) if row['start']!=row['end'] else '')+'  '+row.get('area','')
 if k=='season' and row.get('seasonal_db'):
  place=row.get('area',''); pref=row.get('pref','')
  if pref and place!=pref and not place.startswith(pref):place=pref+' '+place
  return sd(row['start'])+('〜'+sd(row['end']) if row['start']!=row['end'] else '')+'  '+place
 if k=='season' and row.get('calendar'):return row.get('area','')+'  '+row.get('status','')
 return sd(row['stamp'])+' 掲載  '+row.get('area','')
def render(k,row,now,ph,name,demo=False):
 im,d=u.canvas(LABELS[k][1],now)
 u.txt(d,36,111,label(row,k),28,45)
 # Full headline with a generous width. Shrink only for unusually long titles.
 title=u.clean(row['title'])
 for size in (48,44,40,36,32):
  lines=u.wrap(d,title,size,686,4)
  if not lines[-1].endswith('…') and len(lines)*int(size*1.22)<=218:break
 for i,line in enumerate(lines):u.txt(d,36,161+i*int(size*1.22),line,size)
 top=161+len(lines)*int(size*1.22)+25
 d.line((36,top-10,722,top-10),fill=145,width=1)
 # Reserved rectangle for device-only photo; no stock fallback.
 x,y,w,h=36,top,686,930-top
 if demo:
  d.rectangle((x,y,x+w-1,y+h-1),outline=140,width=2)
  u.txt(d,379,y+h//2,'写真領域（テスト）',36,100,anchor='mm')
 elif not ph:
  if row.get('seasonal_db'):
   u.txt(d,36,top+38,'風物詩メモ',31,85)
   for i,line in enumerate(u.wrap(d,row.get('summary') or '詳しい内容は出典でご確認ください。',32,686,6)):
    u.txt(d,36,top+94+i*47,line,32)
  else:u.txt(d,379,y+h//2,'写真を確認できません',33,100,anchor='mm')
 u.footer(d,row.get('source','')[:21],now,demo)
 u.save(im,name)
 return {'name':name,'url':ph['url'] if ph else '', 'article':row.get('url',''),'title':row['title'],'kind':k,'top':top}
def run_group(k,rows,now,demo=False):
 global SEASONAL_TEXT
 code,title=LABELS[k]; rows=rows[:12]; candidates=photos.prepare(rows,demo)
 paired=list(zip(rows,candidates))
 chosen=[(r,p) for r,p in paired if p or demo][:8]
 for i,(r,p) in enumerate(chosen,1):
  name=f'p{code}_{i:02}.png';rec=render(k,r,now,p,name,demo)
  if p:RECORDS.append(rec)
 # Compatibility with previous six-frame readers, without public copies of photos.
 legacy={'02':'02_local.png','03':'03_weekend.png','04':'04_seasonal.png','05':'05_art.png','06':'06_news.png'}[code]
 if k=='season' and rows and rows[0].get('seasonal_db'):
  # Reserve one always-available text card even if all image URLs fail checks.
  render(k,rows[0],now,None,legacy,demo)
  SEASONAL_TEXT={key:rows[0][key] for key in ('title','url','start','end')}
 elif chosen:
  import shutil;shutil.copyfile(u.SCREENS/f'p{code}_01.png',u.SCREENS/legacy)
 else:u.error_screen(legacy,title,now)
 print('PHOTO_GROUP',k,'candidates',len(rows),'eligible',len(chosen),'device_max',3,flush=True)
def finish():
 (u.SCREENS/'pages.json').write_text(json.dumps(RECORDS,ensure_ascii=False),encoding='utf-8')
 if SEASONAL_TEXT is not None:
  (u.SCREENS/'seasonal_text.json').write_text(json.dumps(SEASONAL_TEXT,ensure_ascii=False),encoding='utf-8')
