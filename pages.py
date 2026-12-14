"""A description and large original-source photo per short seasonal event."""
import json
from datetime import date
from urllib.parse import urlsplit
import update as u
RECORDS=[]

def sd(s):
 d=date.fromisoformat(s);return f'{d.month}/{d.day}'

def render(row,now,ph,name,demo=False):
 im,d=u.canvas('関西の風物詩',now)
 period=sd(row['start'])+('〜'+sd(row['end']) if row['start']!=row['end'] else '')
 area=row.get('area','');pref=row.get('pref','')
 place=area if area.startswith(pref) else pref+' '+area
 u.txt(d,36,112,period+'  '+place,27,0)
 title=u.clean(row['title']);size=42
 lines=u.wrap(d,title,size,686,2)
 if lines[-1].endswith('…'):size=34;lines=u.wrap(d,title,size,686,2)
 for i,line in enumerate(lines):u.txt(d,36,158+i*49,line,size,0)
 y=158+len(lines)*49+9
 # At most four 26px lines; use shorter text rather than cover the photo.
 desc=u.clean(row['summary']);desc_lines=u.wrap(d,desc,26,686,3)
 for i,line in enumerate(desc_lines):u.txt(d,36,y+i*34,line,26,0)
 label_y=y+len(desc_lines)*34+3
 # Attribution is above the photo, so the permanent bottom nav cannot cover it.
 label=ph.get('note','関連写真（過去・会場・風習の参考含む）')
 if ph.get('alternatives'):label='関連写真（過去・会場・風習の参考含む）'
 u.txt(d,36,label_y,label,19,70)
 top=max(240,label_y+30)
 assert top<=420,(top,title)
 d.line((36,top-7,722,top-7),fill=145,width=1)
 # No fake photo in production. Actual image is composed privately on Kindle.
 if demo:
  d.rectangle((36,top,721,929),outline=140,width=2)
  u.txt(d,379,(top+930)//2,'写真領域（テスト）',32,100,anchor='mm')
 host=urlsplit(row['url']).hostname or ''
 u.footer(d,host.removeprefix('www.')[:28],now,demo)
 # Footer is transport compatibility; visible photo note is above the photo.
 u.save(im,name)
 RECORDS.append({'name':name,'url':ph['url'],'article':row['url'],'title':row['title'],'kind':'season','top':top,'start':row['start'],'end':row['end'],'summary':desc,'photo_source':ph.get('source',row['url']),'photo_kind':ph.get('kind','demo' if demo else 'official'),'photo_caption':ph.get('caption',''),'photo_file':ph.get('file',''),'alternatives':ph.get('alternatives',[])})

def finish():
 (u.SCREENS/'pages.json').write_text(json.dumps(RECORDS,ensure_ascii=False),encoding='utf-8')
