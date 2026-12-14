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

def run(now,demo):
 import pages
 try:rows=demo_rows(now) if demo else r.choose(r.collect(now),now,limit=12)
 except Exception as e:
  print('Regional collection failed',repr(e),flush=True);rows={}
 if not demo:
  import seasonal_feed
  try:
   db=seasonal_feed.choose(now,limit=12)
   if db: rows['season']=db
   print('SEASONAL DB selected',len(db),'(max 12)',flush=True)
  except Exception as e:print('SEASONAL DB fallback to existing sources',repr(e),flush=True)
 for k in NAMES:
  try:pages.run_group(k,rows.get(k,[]),now,demo)
  except Exception as e:print(k,repr(e));u.error_screen(NAMES[k],TITLES[k],now)
