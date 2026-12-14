"""Seasonal headlines from public, permitted publisher pages. No full text retention."""
import re,json,os,urllib.parse
from datetime import date,timedelta
from concurrent.futures import ThreadPoolExecutor
from bs4 import BeautifulSoup
import regional as r
SOURCES=[
 ('サンテレビ','https://www.sun-tv.co.jp/suntvnews/news_list/','兵庫',r'/suntvnews/news/20\d{2}/'),
 ('ABCテレビ','https://www.asahi.co.jp/webnews/','関西',r'/webnews/pages/abc_\d+'),
 ('関西テレビ/FNN','https://www.fnn.jp/list/author/ktv','関西',r'/articles/-/\d+'),
 ('KBS京都','https://www.kbs-kyoto.co.jp/','京都',r'/news/20\d{2}/'),
 ('奈良テレビ','https://www.naratv.co.jp/tvnnews/','奈良',r'/tvnnews/(?!index\.html)[^/]+'),
 ('テレビ和歌山','https://www.tv-wakayama.co.jp/news/','和歌山',r'/news/[^/]+'),
 ('びわ湖放送','https://www.webaminchu.jp/news/','滋賀',r'/news/\d+'),
 ('丹波新聞','https://tanba.jp/post-list/','兵庫',r'/20\d{2}/\d{1,2}/'),
 ('JAグループ京都','https://ja-kyoto.jp/groupnews/','京都',r'/groupnews/[^/]+'),
]
GROUPS=[
 ('自然現象',r'雲海|樹氷|霧氷|初雪|初冠雪|流星群|ダイヤモンドダスト|蜃気楼|雪化粧|初霜'),
 ('生き物',r'飛来|渡り鳥|冬鳥|ホタル|蛍|越冬|産卵|鹿の角切り|冬眠|巣立ち|ルリビタキ'),
 ('花・風景',r'開花|満開|見頃|見ごろ|色づ|紅葉|花畑|棚田|アイスチューリップ|水仙|ススキ|彼岸花'),
 ('漁業',r'漁解禁|初水揚げ|水揚げ|初競り|初セリ|漁が解禁|漁が始|カニ漁|シラス漁|ホタルイカ'),
 ('農業・旬',r'収穫|初出荷|出荷.{0,8}(最盛期|ピーク|始)|茶摘み|田植え|稲刈り|梅干し|干し柿|古老柿|新茶|新米|寒ブリ'),
 ('伝統産業・暮らし',r'初搾り|初絞り|新酒|酒.{0,8}仕込み|寒晒し|寒ざらし|しめ縄|注連縄|門松|すす払い|煤払い|冬支度|迎春準備|餅つき|もちつき|こいのぼり|年末の市場|年越し'),
 ('季節の行事',r'仏名会|山焼き|火祭り|節分|除夜の鐘|初詣|花祭り|七夕|盆踊り|お水取り|季節の行事|伝統行事|風物詩|海開き|山開き|スキー場開き'),
]
EXCLUDE=r'逮捕|容疑|死傷|死亡|火災|事故|詐欺|議会|選挙|感染|被害|警報|注意報|中止|終了しました|飛来していない|飛来.*今冬まだ|飛来.*確認されず'
# Verified editorial snapshots. Dates are publication/event dates as labelled, not fetched live.
SEED=[
 dict(title='東大寺の仏名会',source='奈良県・奈良公園',area='奈良',url='https://www.pref.nara.lg.jp/site/park/1241.html',annual='12-14',category='季節の行事'),
 dict(title='冬のチューリップ、草津・みずの森で展示',source='びわ湖放送',area='滋賀',url='https://www.bbc-tv.co.jp/news/index.php?d=20261213',stamp='2026-12-13',category='花・風景'),
 dict(title='暖冬でイチゴの収穫が早まる',source='関西テレビ/FNN',area='関西',url='https://www.fnn.jp/articles/-/1170199',stamp='2026-12-12',category='農業・旬'),
 dict(title='彦根城天守で年末のすす払い',source='びわ湖放送',area='滋賀',url='https://www.webaminchu.jp/news/15377/',stamp='2026-12-10',category='伝統産業・暮らし'),
 dict(title='高島市・富有柿の出荷が最盛期',source='びわ湖放送',area='滋賀',url='https://www.webaminchu.jp/news/15347/',stamp='2026-12-03',category='農業・旬'),
]
def category(title):
 if re.search(EXCLUDE,title):return None
 for k,pat in GROUPS:
  if re.search(pat,title):return k
 return None

def explicit_date(s):
 s=r.clean(str(s or ''));m=re.search(r'(20\d{2})[年./-](\d{1,2})[月./-](\d{1,2})',s)
 if not m:return None
 try:return date(*map(int,m.groups()))
 except ValueError:return None

def article_date(p,url):
 for tag in p.find_all('meta'):
  if tag.get('property') in ('article:published_time','og:published_time') or tag.get('name') in ('date','pubdate','publishdate','article:published_time','datePublished') or tag.get('itemprop')=='datePublished':
   dt=explicit_date(tag.get('content')); 
   if dt:return dt
 def walk(x):
  if isinstance(x,dict):
   if x.get('datePublished'):
    dt=explicit_date(x['datePublished'])
    if dt:return dt
   for v in x.values():
    dt=walk(v)
    if dt:return dt
  elif isinstance(x,list):
   for v in x:
    dt=walk(v)
    if dt:return dt
 for sc in p.find_all('script',type='application/ld+json'):
  try:dt=walk(json.loads(sc.string or sc.get_text()))
  except (TypeError,ValueError):continue
  if dt:return dt
 dt=explicit_date(urllib.parse.urlsplit(url).path)
 if dt:return dt
 for t in p.find_all('time'):
  dt=explicit_date(t.get('datetime') or t.get_text(' ',strip=True))
  if dt:return dt
 # Use explicit publication label near the heading, not an arbitrary date anywhere in article.
 for t in p.find_all(['span','p','div']):
  text=r.clean(t.get_text(' ',strip=True))
  if len(text)<65 and re.search('掲載|公開日|配信|放送|投稿日',text):
   dt=explicit_date(text)
   if dt:return dt
 return None

def candidates(p,url,pattern):
 out={}
 for a,h,title,dest in r.links(p,url):
  if not re.search(pattern,urllib.parse.urlsplit(dest).path):continue
  title=re.sub(r'^\d{1,2}月\d{1,2}日\s*','',title)
  title=re.sub(r'^[【〖]びわ湖放送ニュース[】〗]\s*','',title)
  cat=category(title)
  if cat and len(title)>=7 and dest not in out:out[dest]=(title,cat)
 return list(out.items())[:10]

def valid(row,today):
 if row.get('annual'):
  return False # annual seed only used on exact date; never treated as a live report
 try:return 0<=(today-date.fromisoformat(row['stamp'])).days<=14
 except (KeyError,ValueError):return False

def seeds(today):
 rows=[]
 for x in SEED:
  row=dict(x)
  if row.get('annual'):
   if today.strftime('%m-%d')!=row['annual']:continue
   row.update(stamp=str(today),status='例年の行事・開催未確認',calendar=True)
  elif valid(row,today):row['status']='季節の報道'
  else:continue
  rows.append(row)
 return rows

def collect(now):
 today=now.date();slot=f'{today}/{now.hour//3}';path=r.CACHE/'season_news_v11.json'
 try:old=json.loads(path.read_text(encoding='utf-8'))
 except (OSError,ValueError):old={}
 def one(src):
  name,url,area,pattern=src;prev=old.get(url,{})
  if prev.get('slot')==slot:return url,prev
  rows=[];errors=0;examined=0
  try:
   if not r.allowed(url):raise ValueError('robots.txt disallows listing')
   page=BeautifulSoup(r.fetch(url),'html.parser');cand=candidates(page,url,pattern)
   for dest,(title,cat) in cand:
    examined+=1
    try:
     # Same source domain only (enforced by regional.links), check permissions.
     if not r.allowed(dest):continue
     p=BeautifulSoup(r.fetch(dest),'html.parser');dt=article_date(p,dest)
     if not dt or not 0<=(today-dt).days<=14:continue
     h=p.find('h1');actual=r.clean(h.get_text(' ',strip=True)) if h else title
     if len(actual)>=7 and category(actual):title,cat=actual,category(actual)
     rows.append(dict(title=title,source=name,area=area,url=dest,stamp=str(dt),status='季節の報道',category=cat))
    except Exception:errors+=1
   # retain still-fresh earlier headlines even when listing has moved on
   rows=r.unique(rows+[x for x in prev.get('rows',[]) if valid(x,today)])[:100]
   result=dict(slot=slot,rows=rows,examined=examined,errors=errors,status='OK')
  except Exception as e:result=dict(slot=slot,rows=[x for x in prev.get('rows',[]) if valid(x,today)],examined=examined,errors=errors+1,status=str(e)[:150])
  return url,result
 with ThreadPoolExecutor(max_workers=9) as pool:results=dict(pool.map(one,SOURCES))
 tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(results,ensure_ascii=False),encoding='utf-8');os.replace(tmp,path)
 for src in SOURCES:
  x=results[src[1]]; print('SEASON',src[0],'candidates',x['examined'],'retained',len(x['rows']),'errors',x['errors'],x['status'],flush=True)
 return r.unique([x for v in results.values() for x in v['rows'] if valid(x,today)]+seeds(today))

def select(rows,now,limit=3):
 today=now.date(); seq=[]
 for x in rows:
  if x.get('calendar'):
   if x.get('annual') and today.strftime('%m-%d')!=x['annual']:continue
   if not x.get('annual') and date.fromisoformat(x['stamp']).month!=today.month:continue
  elif not valid(x,today):continue
  seq.append(x)
 # Fresh reports prioritized; category diversity across three slots. Rotate through each category.
 seq.sort(key=lambda x:(not bool(x.get('calendar')),x['stamp']),reverse=True)
 groups={}
 for x in seq:groups.setdefault(x.get('category','花・風景'),[]).append(x)
 keys=list(groups);slot=now.hour*2+now.minute//30
 if len(keys)>3:
  # retain the newest category and rotate the remaining categories
  rest=keys[1:]; offset=(slot//2)%len(rest);keys=[keys[0]]+(rest[offset:]+rest[:offset])
 out=[]
 for k in keys[:3]:
  values=groups[k]; out.append(values[(slot//2)%min(3,len(values))])
 if len(out)<limit:
  out.extend(x for x in seq if x not in out)
 return out[:limit]
