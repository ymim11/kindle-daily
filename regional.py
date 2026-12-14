"""Fetch public HTML listings; no browser automation, access-control bypass or full article archive."""
import json,re,os,urllib.request,urllib.parse,urllib.robotparser,unicodedata,time
from pathlib import Path
from datetime import date,timedelta
from concurrent.futures import ThreadPoolExecutor
from bs4 import BeautifulSoup
BASE=Path(__file__).resolve().parent
CACHE=BASE/'cache'; CACHE.mkdir(exist_ok=True)
UA='KindleDailyPersonal/1.0'
SOURCES=[
 ('local','City Life 北摂','https://citylife-new.com/','北摂'),
 *[('local','City Life '+n,'https://citylife-new.com/area/'+slug+'/ ',n) for n,slug in [('豊中','toyonaka'),('吹田','suita'),('箕面','minoo'),('池田','ikeda')]],
 ('local','ほくせつさんぽ','https://hokusetsu-sanpo.com/','北摂'),
 ('local','号外NET 豊中','https://toyonaka.goguynet.jp/','豊中'),
 ('local','号外NET 吹田','https://suita.goguynet.jp/','吹田'),
 ('local','号外NET 箕面・池田','https://minoh.goguynet.jp/','箕面・池田'),
 ('event','万博記念公園','https://www.expo70-park.jp/events/during-events/','吹田'),
 ('event','大阪観光局','https://www.osaka-info.jp/','大阪'),
 ('event','京都観光Navi','https://ja.kyoto.travel/','京都'),
 ('art','京都観光Navi','https://ja.kyoto.travel/event/search.php?category_id=5','京都'),
 ('art','大阪中之島美術館','https://nakka-art.jp/exhibition/held/','大阪'),
 ('art','大阪市立美術館','https://www.osaka-art-museum.jp/special_exhibition','大阪'),
 ('art','国立国際美術館','https://www.nmao.go.jp/','大阪'),
 ('art','京都国立博物館','https://www.kyohaku.go.jp/jp/exhibitions/','京都'),
 ('season','京都・花だより','https://ja.kyoto.travel/flower/flowermail/','京都'),
 ('season','京都・紅葉だより','https://ja.kyoto.travel/flower/momiji/','京都'),
 ('season','京都・桜だより','https://ja.kyoto.travel/flower/sakura/','京都'),
 ('season','万博記念公園・花','https://www.expo70-park.jp/flower/','吹田'),
 ('event','京都・季節行事','https://ja.kyoto.travel/event/search.php?category_id=1','京都'),
 ('event','京都・体験','https://ja.kyoto.travel/event/search.php?category_id=3','京都'),
 ('event','豊中市カレンダー','https://www.city.toyonaka.osaka.jp/event/calendar/list_calendar.html','豊中'),
 ('event','吹田市カレンダー','https://www.city.suita.osaka.jp/event_calendar.html','吹田'),
 ('event','兵庫観光ナビ','https://www.hyogo-tourism.jp/event/index.html','兵庫'),
 ('event','なら旅ネット','https://yamatoji.nara-kankou.or.jp/003events/','奈良'),
]
SOURCES=[(k,n,u.strip(),a) for k,n,u,a in SOURCES]
DATE=r'(?:(20\d{2})\s*[年./-]\s*)?(\d{1,2})\s*[月./-]\s*(\d{1,2})日?'
FULL=r'20\d{2}\s*[年./-]\s*\d{1,2}\s*[月./-]\s*\d{1,2}日?'
BAD=r'満席|子育て|子ども向け|こども向け|乳幼児|保育|入札|説明会|研修|開催中止|開催終了|受付終了|募集終了|中止のお知らせ|終了しました|常設展|広告|PR記事'
ART=r'美術|博物館|展覧|特別展|特別公開|特別拝観|文化財|企画展|展示|名品|ギャラリー'
EVENT=r'祭|市集|マルシェ|朝市|フェア|イベント|催し|イルミ|ライトアップ|公演|演奏|コンサート|観察会|特産|収穫|体験|EXPO|展覧|展示|特別公開|特別拝観|餅|もちつき|フリマ|クリスマス'

def clean(s):return re.sub(r'\s+',' ',unicodedata.normalize('NFKC',s or '')).strip()
def norm(s):return re.sub(r'[^\w]','',clean(s)).lower()
def parse_date(s,year=None):
 m=re.search(DATE,clean(s))
 if not m:return None
 y,mo,d=m.groups()
 if not y and not year:return None
 try:return date(int(y or year),int(mo),int(d))
 except ValueError:return None

def period(s):
 # Only explicit dated list entries; no article publication date used as event date.
 s=clean(s); m=re.search(FULL,s)
 if not m:return None
 a=parse_date(m.group());
 if not a:return None
 tail=s[m.end():]; tail=re.sub(r'^\s*\([^)]{1,8}\)\s*','',tail)
 sep=re.match(r'^\s*(?:から|[~〜～–—－-]|至)\s*',tail)
 if sep:
  rest=tail[sep.end():]; e=re.match(DATE,rest)
  if not e:
   short=re.match(r'(\d{1,2})日',rest)
   if not short:return None
   try:b=date(a.year,a.month,int(short[1]))
   except ValueError:return None
   if b<a or re.search(FULL,rest[short.end():]):return None
   return a,b
  b=parse_date(e.group(),a.year)
  if b and b<a and not e.group(1):b=parse_date(e.group(),a.year+1)
  if not b or b<a:return None
  # Repeated/limited dates are not asserted as daily events.
  if re.search(FULL,rest[e.end():]):return None
  return a,b
 if re.search(FULL,tail) or re.search(r'・\s*\d{1,2}日|、\s*\d{1,2}日',tail):return None
 return a,a

def fetch(url):
 req=urllib.request.Request(url,headers={'User-Agent':UA,'Accept':'text/html,application/xhtml+xml,*/*;q=0.5'})
 with urllib.request.urlopen(req,timeout=12) as r:
  data=r.read(4_000_001)
  if len(data)>4_000_000:raise ValueError('response too large')
  return data

def allowed(url):
 p=urllib.parse.urlsplit(url); robot=urllib.parse.urlunsplit((p.scheme,p.netloc,'/robots.txt','',''))
 rp=urllib.robotparser.RobotFileParser();rp.set_url(robot)
 try:rp.parse(fetch(robot).decode('utf-8','replace').splitlines())
 except urllib.error.HTTPError as exc:
  if exc.code in (404,410):return True
  raise
 return rp.can_fetch(UA,url)

def links(p,url):
 for a in p.find_all('a',href=True):
  dest=urllib.parse.urljoin(url,a['href']); pp=urllib.parse.urlsplit(dest)
  if pp.scheme not in ('http','https') or pp.netloc.removeprefix('www.')!=urllib.parse.urlsplit(url).netloc.removeprefix('www.'):continue
  if pp.path.rstrip('/')==urllib.parse.urlsplit(url).path.rstrip('/') or pp.fragment:continue
  h=a.find(['h1','h2','h3','h4','h5']) or (a.parent if a.parent.name in ('h1','h2','h3','h4','h5') else None)
  title=clean((h or a).get_text(' ',strip=True))
  if not (4 if h else 8)<=len(title)<=180 or re.search(r'もっと見る|一覧を|公式サイト|トップページ|アクセス|サイトマップ|プライバシー',title):continue
  yield a,h,title,dest

def local_rows(p,url,source,area,today):
 rows=[]
 for a,h,t,dest in links(p,url):
  # News pages have a dated permalink or a date in their individual card.
  if not h and not re.search(r'/(?:20\d{2}/\d{1,2}/\d{1,2}/|\d{4,}/?$)',urllib.parse.urlsplit(dest).path):continue
  dt=None; m=re.search(r'/(20\d{2})/(\d{1,2})/(\d{1,2})/',dest)
  if m:dt=parse_date('/'.join(m.groups()))
  for parent in [a,*list(a.parents)[:5]]:
   if dt:break
   text=clean(parent.get_text(' ',strip=True))
   if len(text)>600:break
   for tag in parent.find_all('time'):
    dt=parse_date(tag.get('datetime') or tag.get_text(' ',strip=True))
    if dt:break
   if not dt:
    # City Life appends publication date at end of card.
    m=re.search(r'(20\d{2}[./-]\d{1,2}[./-]\d{1,2})(?:\s+\d\d:\d\d)?$',text)
    if m:dt=parse_date(m.group(1))
  if not dt or not 0<=(today-dt).days<=10 or re.search(BAD,t):continue
  t=re.sub(r'\s+20\d{2}[./-]\d{1,2}[./-]\d{1,2}(?:\s+\d\d:\d\d)?$','',t)
  rows.append(dict(title=t,source=source,area=area,url=dest,stamp=str(dt)))
 return unique(rows)

def event_rows(p,url,source,area,today,kind):
 rows=[]
 if source=='豊中市カレンダー':
  heading=clean(p.title.get_text(' ',strip=True) if p.title else '')+' '+clean(' '.join(h.get_text(' ',strip=True) for h in p.find_all('h1')))
  m=re.search(r'(20\d{2})年\s*(\d{1,2})月',heading)
  if m:
   for tr in p.find_all('tr'):
    cells=tr.find_all(['td','th'],recursive=False)
    if len(cells)<2:continue
    daymatch=re.match(r'(\d{1,2})日',clean(cells[0].get_text(' ',strip=True)))
    if not daymatch:continue
    try:dt=date(int(m[1]),int(m[2]),int(daymatch[1]))
    except ValueError:continue
    if not today<=dt<=today+timedelta(days=45):continue
    for a in cells[1].find_all('a',href=True):
     t=clean(a.get_text(' ',strip=True));dest=urllib.parse.urljoin(url,a['href'])
     if len(t)>=5 and re.search(EVENT+'|'+ART,t) and not re.search(BAD,t):rows.append(dict(title=t,source=source,area=area,url=dest,start=str(dt),end=str(dt),kind=kind))
  return unique(rows)
 for a,h,t,dest in links(p,url):
  if not h and not re.search(EVENT+'|'+ART,t):continue
  if not h and len(t)<12:continue
  if re.search(BAD,t) or (kind=='art' and not (h or re.search(ART,t))):continue
  for parent in [a,*list(a.parents)[:6]]:
   text=clean(parent.get_text(' ',strip=True))
   if len(text)>650 or len(parent.find_all(['h1','h2','h3','h4','h5']))>2:break
   # The list cards put the date next to a title. Limit to a single card.
   date_text=text.replace(t,'',1)
   if not re.search(FULL,date_text):continue
   if len(parent.find_all('a',href=True))>6:break
   dr=period(date_text)
   if not dr:continue
   start,end=dr
   if end>=today and start<=today+timedelta(days=45):
    rows.append(dict(title=t,source=source,area=area,url=dest,start=str(start),end=str(end),kind=kind))
   break
 # Structured Event metadata is an additional route when available.
 def walk(x):
  if isinstance(x,list):
   for v in x:yield from walk(v)
  elif isinstance(x,dict):
   typ=x.get('@type',[]);typ=[typ] if isinstance(typ,str) else typ
   if any(str(t).endswith('Event') for t in typ):yield x
   for v in x.values():
    if isinstance(v,(list,dict)):yield from walk(v)
 for sc in p.find_all('script',type='application/ld+json'):
  try:items=list(walk(json.loads(sc.string or sc.get_text())))
  except (ValueError,TypeError):continue
  for e in items:
   t=clean(e.get('name',''));start=parse_date(str(e.get('startDate','')));end=parse_date(str(e.get('endDate',''))) or start
   if not t or not start or not end or not start<=end or end<today or start>today+timedelta(days=45) or re.search('Cancelled|Postponed',str(e.get('eventStatus',''))) or re.search(BAD,t):continue
   rows.append(dict(title=t,source=source,area=area,url=urllib.parse.urljoin(url,str(e.get('url') or url)),start=str(start),end=str(end),kind=kind))
 return unique(rows)

def season_rows(p,url,source,area,today):
 if source=='万博記念公園・花':
  rows=[]
  for h in p.find_all(['h1','h2','h3','h4']):
   if not re.fullmatch(str(today.month)+r'月に見ごろの花',clean(h.get_text(' ',strip=True))):continue
   for el in h.next_elements:
    if getattr(el,'name',None) in ('h1','h2','h3','h4') and el is not h:break
    if getattr(el,'name',None)!='a' or not el.get('href'):continue
    t=clean(el.get_text(' ',strip=True));dest=urllib.parse.urljoin(url,el['href'])
    if t and '/flower/' in dest and not re.search('更新終了|更新完了',t):rows.append(dict(title=t,source=source,area=area,url=dest,stamp=str(today),status='例年の見頃・現況未確認',calendar=True))
  return unique(rows)
 text=clean(p.get_text(' ',strip=True)); m=re.search(r'最終更新日\s*[:：]?\s*('+DATE+r')',text)
 if not m:return []
 # On annual official pages the update label may omit the year; only use a year explicitly present on the page near the label or current season statement.
 raw=m.group(1); year=None
 if re.search(r'(?<!\d)'+str(today.year)+r'年(?:の)?(?:秋|春|冬|夏|紅葉|桜|花)',text):year=today.year
 stamp=parse_date(raw,year)
 if not stamp or not 0<=(today-stamp).days<=8:return []
 rows=[]; kind='花'
 for h in p.find_all(['h3','h4']):
  t=clean(h.get_text(' ',strip=True));a=h.find('a')
  if not a:
   if 1<=len(t)<=14 and not re.search('一覧|使い方|もっと|たより|情報',t):kind=t
   continue
  for parent in list(h.parents)[:5]:
   s=clean(parent.get_text(' ',strip=True))
   if len(s)>350 or len(parent.find_all(['h3','h4']))>1:break
   statuses=[clean(x.get_text(' ',strip=True)) for x in parent.find_all(['li','span','p','div'])]
   status=next((v for v in statuses if v in ('見頃','見ごろ','咲き始め','満開','三分〜五分','色づき始め')),None)
   if status:
    rows.append(dict(title=t+'・'+kind,source=source,area=area,url=urllib.parse.urljoin(url,a['href']),stamp=str(stamp),status=status));break
 for tr in p.find_all('tr'):
  cells=tr.find_all('td',recursive=False)
  if len(cells)<3:continue
  a=cells[0].find('a');t=clean(a.get_text(' ',strip=True)) if a else ''
  last=cells[-1];s=clean(last.get_text(' ',strip=True)+' '+' '.join(i.get('alt','') for i in last.find_all('img')))
  if t and s in ('見頃','見ごろ','満開','三分〜五分','三分~五分','色づき始め'):
   rows.append(dict(title=t,source=source,area=area,url=urllib.parse.urljoin(url,a['href']),stamp=str(stamp),status=s))
 return unique(rows)

def unique(rows):
 out=[]; seen=[]
 for r in rows:
  key=norm(r['title']); pairs=set(zip(key,key[1:])); url=r['url']
  if not key or any(url==u or key==k or (pairs and len(pairs&p)/len(pairs|p)>.72) for u,k,p in seen):continue
  seen.append((url,key,pairs));out.append(r)
 return out

def collect(now):
 today=now.date(); path=CACHE/'regional.json'
 try:old=json.loads(path.read_text(encoding='utf-8'))
 except (OSError,ValueError):old={}
 # Each source runs once per day (local news every 3h); failed sites do not suppress other sites.
 def one(item):
  k,n,url,area=item; previous=old.get(url,{}); slot=str(today)+(f'/{now.hour//3}' if k=='local' else '')
  if previous.get('slot')==slot:return url,previous
  try:
   if not allowed(url):raise ValueError('robots.txt disallows access')
   p=BeautifulSoup(fetch(url),'html.parser')
   rows=local_rows(p,url,n,area,today) if k=='local' else season_rows(p,url,n,area,today) if k=='season' else event_rows(p,url,n,area,today,k)
   return url,dict(slot=slot,rows=rows,count=len(rows),status='OK' if rows else 'NO_MATCH',kind=k,source=n,success_date=str(today))
  except Exception as e:
   return url,dict(slot=slot,rows=previous.get('rows',[]) if previous.get('success_date','')>=str(today-timedelta(days=2)) else [],count=0,status='ERROR '+str(e)[:150],kind=k,source=n,success_date=previous.get('success_date',''))
 with ThreadPoolExecutor(max_workers=6) as pool: results=dict(pool.map(one,SOURCES))
 tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8');os.replace(tmp,path)
 for url,r in results.items():print(r['kind'],r['source'],r['status'],'new/parsed:',r['count'],'cached:',len(r['rows']),flush=True)
 out={k:[] for k in ('local','event','season','art')}
 for r in results.values():out[r['kind']].extend(r['rows'])
 import seasonnews
 try:out['season'].extend(seasonnews.collect(now))
 except Exception as e:print('Season news collection failed',repr(e),flush=True);out['season'].extend(seasonnews.seeds(today))
 out={k:unique(v) for k,v in out.items()}
 for k in out:
  print('TOTAL',k,len(out[k]),flush=True)
 return out

def weekend(today):
 a=today+timedelta(days=(5-today.weekday())%7)
 if today.weekday()==6:a=today-timedelta(days=1)
 return a,a+timedelta(days=1)

def choose(rows,now,limit=3):
 today=now.date(); sat,sun=weekend(today)
 local=[r for r in rows['local'] if 0<=(today-date.fromisoformat(r['stamp'])).days<=10]
 local.sort(key=lambda r:(r['stamp'],r['area'] in ('豊中','吹田','箕面','池田')),reverse=True)
 # prefer diversity of sources and cities, but never pad with fake news
 def diverse(seq):
  out=[]; used=set()
  for r in seq:
   if r['area'] not in used:out.append(r);used.add(r['area'])
  return out+[r for r in seq if r not in out]
 events=[r for r in rows['event'] if date.fromisoformat(r['end'])>=max(sat,today) and date.fromisoformat(r['start'])<=sun and not re.search(ART,r['title'])]
 events.sort(key=lambda r:(r['area'] not in ('豊中','吹田','箕面','池田','北摂'),(date.fromisoformat(r['end'])-date.fromisoformat(r['start'])).days,r['start']))
 art=[r for r in rows['art']+rows['event'] if (r.get('kind')=='art' or re.search(ART,r['title'])) and date.fromisoformat(r['end'])>=today and date.fromisoformat(r['start'])<=today+timedelta(days=45)]
 art=unique(art);art.sort(key=lambda r:(r['end'],r['start']))
 import seasonnews
 season=seasonnews.select(rows['season'],now,limit=limit)
 # rotate eligible items each half-hour, preserve newest news ordering
 slot=today.toordinal()*48+now.hour*2+now.minute//30
 def rotate(seq):
  if len(seq)<=limit:return seq
  n=(slot*3)%len(seq);return (seq[n:]+seq[:n])[:limit]
 return {'local':diverse(local)[:limit],'event':rotate(events),'season':season,'art':rotate(art)}
