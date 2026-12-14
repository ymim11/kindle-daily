from datetime import date,timedelta
import re
import regional as r
import update as u
import photos
from PIL import ImageDraw
NAMES={'local':'02_local.png','event':'03_weekend.png','season':'04_seasonal.png','art':'05_art.png'}
TITLES={'local':'今日の北摂','event':'今週末どこ行く？','season':'今しか見られない','art':'大人のお出かけ'}
def shortdate(s):
 d=date.fromisoformat(s);return f'{d.month}/{d.day}'
def demo_rows(now):
 t=now.date();sat,sun=r.weekend(t)
 return {'local':[dict(title='地域ニュースの見出し '+str(i),stamp=str(t),source='表示テスト',area=a,url=str(i)) for i,a in enumerate(['豊中','吹田','箕面'],1)],'event':[dict(title='季節の催し '+str(i),start=str(sat),end=str(sun),source='表示テスト',area=a,url=str(i)) for i,a in enumerate(['北摂','大阪','京都'],1)],'season':[dict(title=x,stamp=str(t),status='見頃（仮）',source='表示テスト',area='京都',url=str(i)) for i,x in enumerate(['山茶花','十月桜','冬の花壇'],1)],'art':[dict(title='展覧会の見出し '+str(i),start=str(t),end=str(t+timedelta(days=20)),source='表示テスト',area=a,url=str(i)) for i,a in enumerate(['大阪','京都','北摂'],1)]}
def compact_title(title):
 # Extract the informative part without inventing claims or changing dates/status.
 t=u.clean(title).strip()
 # Named shop/product and venue/event are retained if both are explicit in the title.
 shop=re.search(r'専門店[「『]([^」』]+)[」』]',t)
 if shop and '数量限定' in t and 'クリスマスチキン' in t:
  return shop.group(1)+'：数量限定クリスマスチキン'
 venue=re.search(r'【([^】]+)】\s*で\s*[「『]([^」』]+)[」』]\s*開催',t)
 if venue:return venue.group(1)+'で'+venue.group(2)+'開催'
 opening=re.search(r'[「『]([^」』]+)[」』]が(20\d{2}年\d{1,2}月(?:上旬|中旬|下旬|\d{1,2}日)?)(?:に)?(?:新規)?オープン予定',t)
 if opening:return opening.group(1)+'、'+opening.group(2)+'開店予定'
 t=re.sub(r'^(?:【[^】]{1,12}(?:市|町|区|府|県)】|[-−][^−-]{1,12}(?:市|町|区)[-−])\s*','',t)
 # Remove a promotional lead-in only when a substantive named sentence follows it.
 parts=re.split(r'(?<=。)\s*',t,maxsplit=1)
 if len(parts)>1 and re.search(r'素敵な|楽し|ひととき|いかが|おすすめ',parts[0]) and re.search(r'「[^」]+」',parts[1]):
  lead=parts[0]; t=parts[1]
  if re.search(r'数量限定',lead) and '数量限定' not in t:t='数量限定：'+t
 # Drop a second sentence, and punctuation-introduced elaboration only after a substantive first clause.
 t=t.split('。')[0].strip()
 t=re.sub(r'!{1,2}.*$','',t) if re.search(r'予定!|開催!|開店!|オープン!',t) else t
 t=re.sub(r'[。！!？?]+$','',t)
 return t or title

def short_lines(d,title,k,width=686,size=36):
 t=compact_title(title)
 # 36 px and 686 px allow around 19 full-width characters per line.
 if k=='local':
  # Prefer a semantic break over an orphaned final character.
  for pattern in (r'^(.+?)、(20\d{2}年.+)$',r'^(.+?)で(.+開催)$'):
   m=re.match(pattern,t)
   if m and all(d.textlength(x,font=u.f(size))<=width for x in m.groups()):
    return list(m.groups())
  lines=u.wrap(d,t,size,width,2)
  return lines
 return u.wrap(d,t,size,width,3)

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
 items=items[:3]; images=photos.prepare(items,demo=demo)
 for i,row in enumerate(items):
  y=265+i*222
  if k=='local': label=shortdate(row['stamp'])+' 掲載 / '+row['area']
  elif k=='season':label= row['status'] if row.get('calendar') else shortdate(row['stamp'])+' 掲載 / '+row['area']+' / '+row.get('category',row['status'])
  else:label=shortdate(row['start'])+('〜'+shortdate(row['end']) if row['start']!=row['end'] else '')+' / '+row['area']
  u.txt(d,36,y,label,26,65)
  ph=images[i]; width=492 if ph else 686; size=32 if ph else 36
  for j,line in enumerate(short_lines(d,row['title'],k,width,size)):u.txt(d,36,y+40+j*40,line,size)
  photos.draw(im,d,ph,542,y+40,180,125,u.f)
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
