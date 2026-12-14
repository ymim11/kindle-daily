from datetime import date,timedelta
import regional as r
import update as u
from PIL import ImageDraw
NAMES={'local':'02_local.png','event':'03_weekend.png','season':'04_seasonal.png','art':'05_art.png'}
TITLES={'local':'今日の北摂','event':'今週末どこ行く？','season':'今しか見られない','art':'大人のお出かけ'}
def shortdate(s):
 d=date.fromisoformat(s);return f'{d.month}/{d.day}'
def demo_rows(now):
 t=now.date();sat,sun=r.weekend(t)
 return {'local':[dict(title='地域ニュースの見出し '+str(i),stamp=str(t),source='表示テスト',area=a,url=str(i)) for i,a in enumerate(['豊中','吹田','箕面'],1)],'event':[dict(title='季節の催し '+str(i),start=str(sat),end=str(sun),source='表示テスト',area=a,url=str(i)) for i,a in enumerate(['北摂','大阪','京都'],1)],'season':[dict(title=x,stamp=str(t),status='見頃（仮）',source='表示テスト',area='京都',url=str(i)) for i,x in enumerate(['山茶花','十月桜','冬の花壇'],1)],'art':[dict(title='展覧会の見出し '+str(i),start=str(t),end=str(t+timedelta(days=20)),source='表示テスト',area=a,url=str(i)) for i,a in enumerate(['大阪','京都','北摂'],1)]}
def render(k,items,now,demo):
 im,d=u.canvas('',now)
 u.txt(d,36,118,TITLES[k],52)
 if k=='event':
  sat,sun=r.weekend(now.date()); subtitle=f'{sat.month}/{sat.day}（土）– {sun.month}/{sun.day}（日）'
 else:subtitle={'local':'北摂の新着記事','season':'関西の旬・風物詩・自然','art':'美術館・特別公開・文化財'}[k]
 u.txt(d,36,191,subtitle,27,65)
 d.line((36,238,722,238),fill=130,width=2)
 if not items:
  u.txt(d,379,405,'確認できた情報なし',43,anchor='mt');u.txt(d,379,486,'次回更新で再確認します',29,65,anchor='mt')
 for i,row in enumerate(items[:3]):
  y=265+i*222
  if k=='local': label=shortdate(row['stamp'])+' 掲載 / '+row['area']
  elif k=='season':label= row['status'] if row.get('calendar') else shortdate(row['stamp'])+' 掲載 / '+row['area']+' / '+row.get('category',row['status'])
  else:label=shortdate(row['start'])+('〜'+shortdate(row['end']) if row['start']!=row['end'] else '')+' / '+row['area']
  u.txt(d,36,y,label,26,65)
  for j,line in enumerate(u.wrap(d,row['title'],36,686,3)):u.txt(d,36,y+40+j*44,line,36)
  u.txt(d,36,y+181,row['source'][:25],23,80)
  d.line((36,y+210,722,y+210),fill=180,width=1)
 u.footer(d,('掲載日・開催期間を確認' if k!='event' else '開催期間内・詳細日は公式へ'),now,demo);u.save(im,NAMES[k])
def run(now,demo):
 try:rows=demo_rows(now) if demo else r.choose(r.collect(now),now)
 except Exception as e:
  print('Regional collection failed',repr(e),flush=True);rows={}
 for k in NAMES:
  try:render(k,rows.get(k,[]),now,demo)
  except Exception as e:print(k,repr(e));u.error_screen(NAMES[k],TITLES[k],now)
