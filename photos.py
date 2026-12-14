"""Find the actual article/event's primary photograph, not search/venue stock.
Public site receives URLs only. Device fetches directly for personal display.
No bypass of login, robots, or access restrictions; fail closed.
"""
import html, concurrent.futures, hashlib, ipaddress, json, re, socket, time, urllib.error, urllib.parse, urllib.request, urllib.robotparser, unicodedata
from pathlib import Path
from bs4 import BeautifulSoup
BASE=Path(__file__).resolve().parent
CACHE=BASE/'cache'/'photo_urls_v26'; CACHE.mkdir(parents=True,exist_ok=True)
UA='KindleDailyPersonal/2.6'
BAD=re.compile(r'イメージ(?:画像|写真)?|参考(?:画像|写真)?|資料写真|過去の様子|昨年|去年|一昨年|以前の様子|ロゴ|地図|ポスター|チラシ|イラスト|バナー|アイコン|stock.photo|file.photo|illustration|poster|logo|placeholder|last.year|archive.photo|no.image|ogp[_-]?(default|common)|default[_-]?ogp|siteicon|favicon|common[_-]?ogp|サムネイル共通',re.I)
ARTICLE={'NewsArticle','Article','BlogPosting','ReportageNewsArticle','Event','ExhibitionEvent','Festival','MusicEvent','TheaterEvent','FoodEvent','SportsEvent','VisualArtsEvent'}
def text(s):return re.sub(r'\s+',' ',html.unescape(BeautifulSoup(str(s or ''),'html.parser').get_text(' ',strip=True) if '<' in str(s or '') else str(s or ''))).strip()
def norm(s):return re.sub(r'[^\w]','',unicodedata.normalize('NFKC',text(s))).casefold()
def same_title(a,b):
 a,b=norm(a),norm(b)
 return bool(min(len(a),len(b))>=5 and (a==b or (min(len(a),len(b))>=8 and (a in b or b in a) and min(len(a),len(b))/max(len(a),len(b))>=.60)))
def public_url(url):
 p=urllib.parse.urlsplit(url)
 if p.scheme!='https' or not p.hostname or p.username or p.password or p.port not in (None,443):raise ValueError('non-public HTTPS URL')
 if any(not ipaddress.ip_address(x[4][0]).is_global for x in socket.getaddrinfo(p.hostname,443,type=socket.SOCK_STREAM)):raise ValueError('non-public IP')
 return url
class SafeRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,req,fp,code,msg,headers,newurl):return super().redirect_request(req,fp,code,msg,headers,public_url(newurl))
OPENER=urllib.request.build_opener(SafeRedirect())
def read(url,limit=3_000_000):
 req=urllib.request.Request(public_url(url),headers={'User-Agent':UA,'Accept':'text/html,application/xhtml+xml,*/*;q=0.5'})
 with OPENER.open(req,timeout=9) as r:
  data=r.read(limit+1)
  if len(data)>limit:raise ValueError('response too large')
  return data,r.geturl()
from functools import lru_cache
@lru_cache(maxsize=128)
def robot(host):
 rp=urllib.robotparser.RobotFileParser()
 try:rp.parse(read('https://'+host+'/robots.txt',300000)[0].decode('utf-8','replace').splitlines())
 except urllib.error.HTTPError as e:return True if e.code in (404,410) else False
 except Exception:return False
 return rp
def permitted(url):
 rp=robot(urllib.parse.urlsplit(url).netloc)
 return rp if isinstance(rp,bool) else rp.can_fetch(UA,url)
def subject_caption(caption,title):
 # A short subject-specific label may be a proper subset of a long headline.
 a,b=norm(caption),norm(title)
 if len(a)<6:return False
 if a in b:return True
 pairs={a[i:i+2] for i in range(len(a)-1)}
 return len(pairs)>=5 and sum(x in b for x in pairs)/len(pairs)>=0.80

def urlkey(url):
 p=urllib.parse.urlsplit(url);return ((p.hostname or '').removeprefix('www.'),p.path.rstrip('/'),p.query)
def types(x):
 t=x.get('@type',[]);return {str(v).rsplit('/',1)[-1] for v in (t if isinstance(t,list) else [t])}
def nodes(x):
 if isinstance(x,list):
  for e in x:yield from nodes(e)
 elif isinstance(x,dict):
  yield x
  for key in ('@graph','mainEntity','mainEntityOfPage'):
   if key in x:yield from nodes(x[key])
def meta(page,key):
 n=page.find('meta',attrs={'property':key}) or page.find('meta',attrs={'name':key})
 return text(n.get('content')) if n else ''
def absimg(pageurl,src):
 if not isinstance(src,str) or not src.strip():return ''
 url=urllib.parse.urljoin(pageurl,src.strip())
 p=urllib.parse.urlsplit(url)
 if len(url)>1800 or p.scheme!='https' or not p.hostname or p.username or p.password or BAD.search(urllib.parse.unquote(p.path)) or re.search(r'\.(?:svg|ico|webp|avif)(?:$|\?)',p.path,re.I):return ''
 # No credentials/signed/private links, or whitespace in manifest.
 if re.search(r'(?:token|signature|credential|auth|key|expires)=',p.query,re.I):return ''
 return urllib.parse.quote(url,safe=':/?&=%+#@!$\'()*+,;~-._')
def img_matches(a,b):
 if not a or not b:return False
 return urlkey(a)==urlkey(b) or (urllib.parse.urlsplit(a).hostname==urllib.parse.urlsplit(b).hostname and urllib.parse.urlsplit(a).path==urllib.parse.urlsplit(b).path)
def candidate(page,url,row):
 title=row['title']; is_event=bool(row.get('start'))
 if not urllib.parse.urlsplit(url).path.strip('/') and not urllib.parse.urlsplit(url).query:return None
 headings=[text(x.get_text(' ',strip=True)) for x in page.find_all('h1')]+[meta(page,'og:title')]
 structs=[]
 for script in page.find_all('script',type='application/ld+json'):
  try:structs+=list(nodes(json.loads(script.string or script.get_text())))
  except (ValueError,TypeError):pass
 matching=[]
 for node in structs:
  if not types(node)&ARTICLE or not same_title(node.get('headline') or node.get('name'),title):continue
  own=node.get('url') or node.get('mainEntityOfPage');own=(own.get('@id') or own.get('url')) if isinstance(own,dict) else own
  if own and isinstance(own,str) and urlkey(urllib.parse.urljoin(url,own.split('#')[0]))!=urlkey(url):continue
  if row.get('start') and node.get('startDate') and str(node['startDate'])[:10]!=row['start']:continue
  matching.append(node)
 if not matching and not any(same_title(h,title) for h in headings):return None
 # Primary image only: associated matching Article/Event JSON-LD or exact page og:image.
 # Require body image/caption or structured association; no related-item/list scraping.
 options=[]
 for node in matching:
  ims=node.get('image',[]);ims=ims if isinstance(ims,list) else [ims]
  for im in ims:
   if isinstance(im,dict) and set(im)=={'@id'}:im=next((v for v in structs if v.get('@id')==im['@id'] and 'ImageObject' in types(v)),{})
   if isinstance(im,dict):options.append((absimg(url,im.get('contentUrl') or im.get('url')),text(im.get('caption') or im.get('description') or im.get('name')),True))
   elif isinstance(im,str):options.append((absimg(url,im),'',True))
 og=absimg(url,meta(page,'og:image:secure_url') or meta(page,'og:image'))
 if og and any(same_title(h,title) for h in headings):options.append((og,meta(page,'og:image:alt'),False))
 # Check exact image in main article content and collect its own caption/alt.
 body=page.select_one('article .entry-content, article .post-content, .entry-content, .article-body, #articleBody, [itemprop=articleBody]') or page.find('article') or page.find('main') or page.find(attrs={'role':'main'})
 imgs=[]
 if body:
  for tag in body.find_all('img')[:80]:
   src=absimg(url,tag.get('data-src') or tag.get('data-original') or tag.get('src'))
   fig=tag.find_parent('figure'); cap=fig.find('figcaption') if fig else None
   label=text((tag.get('alt') or '')+' '+(cap.get_text(' ',strip=True) if cap else ''))
   if src:imgs.append((src,label))
   # Explicit event-name caption is an independent primary photo candidate.
   if src and subject_caption(label,title):options.insert(0,(src,label,False))
 for src,caption,structured in options:
  if not src:continue
  matched=[lab for im,lab in imgs if img_matches(im,src)]
  label=' '.join([caption,*matched]).strip()
  if BAD.search(label):continue
  years=set(re.findall(r'(?<!\d)(20\d{2})(?!\d)',label)); day=row.get('start') or row.get('stamp')
  if day and years and years!={day[:4]}:continue
  if not structured and not matched:continue # OG-only common/site header is not evidence
  if is_event and not (structured or subject_caption(label,title) or (matched and og and img_matches(og,src))):continue
  # No generic venue-only caption when event itself isn't mentioned and image isn't Event-bound.
  if is_event and label and not subject_caption(label,title) and re.search(r'外観|施設|会場|建物|全景',label) and not re.search(r'開催|展示|公演|祭|催し',label):continue
  return {'url':src,'source':url,'caption':label[:180],'kind':'公式掲載写真' if is_event else '記事掲載写真'}
 return None

def locate(row):
 url=row.get('url',''); key=hashlib.sha256((url+'|'+row['title']+'|'+str(row.get('start',''))).encode()).hexdigest()[:24]; p=CACHE/(key+'.json')
 try:
  m=json.loads(p.read_text());age=time.time()-m['at']
  if 0<=age<(43200 if m['photo'] else 1800):return m['photo']
 except Exception:pass
 ph=None;why='no exact primary photo'
 try:
  if not permitted(public_url(url)):raise ValueError('article access not permitted')
  raw,final=read(url)
  if urlkey(final)!=urlkey(url):raise ValueError('redirect to different article')
  ph=candidate(BeautifulSoup(raw,'html.parser'),final,row)
  if ph and not permitted(public_url(ph['url'])):ph=None;why='image access not permitted'
 except Exception as e:why=str(e)[:150];ph=None
 try:p.write_text(json.dumps({'at':time.time(),'photo':ph},ensure_ascii=False))
 except OSError:pass
 print('PHOTO', 'FOUND '+ph['url'] if ph else 'SKIP '+why, row['title'][:80],flush=True)
 return ph

def prepare(rows,demo=False):
 if demo:return [None]*len(rows)
 with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:result=list(pool.map(locate,rows))
 # Repeated image across different headlines is likely a shared placeholder. Reject.
 seen={}
 for r,ph in zip(rows,result):
  if ph:seen.setdefault(urlkey(ph['url']),set()).add(norm(r['title']))
 for i,ph in enumerate(result):
  if ph and len(seen[urlkey(ph['url'])])>1:print('PHOTO SKIP shared image',rows[i]['title'][:80],flush=True);result[i]=None
 print('PHOTO original URLs',sum(bool(x) for x in result),'/',len(rows),flush=True)
 return result
