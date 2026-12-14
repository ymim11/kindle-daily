"""Exact-source photographs only, for PUBLIC GitHub Pages.
No stock, Commons, search-engine or venue-photo fallback. Fail closed when
article identity, photo identity or permission is not established."""
import concurrent.futures, hashlib, io, ipaddress, json, re, socket, time, urllib.error, urllib.parse, urllib.request, urllib.robotparser
from pathlib import Path
from PIL import Image, ImageDraw, ImageOps
from bs4 import BeautifulSoup
BASE=Path(__file__).resolve().parent
CACHE=BASE/'cache'/'photos_v25_exact'; CACHE.mkdir(parents=True,exist_ok=True)
UA='KindleDailyPersonal/2.5 (exact-source licensed photographs)'
CREDITS={}
# Only HTTPS public network addresses. Refuse embedded credentials/local hosts.
def public_url(url):
 p=urllib.parse.urlsplit(url)
 if p.scheme!='https' or not p.hostname or p.username or p.password or p.port not in (None,443):raise ValueError('non-public HTTPS URL')
 if not all(ipaddress.ip_address(x[4][0]).is_global for x in socket.getaddrinfo(p.hostname,443,type=socket.SOCK_STREAM)):raise ValueError('non-public IP')
 return url
class SafeRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,req,fp,code,msg,headers,newurl):
  return super().redirect_request(req,fp,code,msg,headers,public_url(newurl))
OPENER=urllib.request.build_opener(SafeRedirect())
def read(url,limit=2_000_000,accept='*/*'):
 req=urllib.request.Request(public_url(url),headers={'User-Agent':UA,'Accept':accept})
 with OPENER.open(req,timeout=10) as r:
  data=r.read(limit+1)
  if len(data)>limit:raise ValueError('photo response too large')
  return data

def permitted(url):
 p=urllib.parse.urlsplit(url); robot=f'https://{p.netloc}/robots.txt'; rp=urllib.robotparser.RobotFileParser()
 try:rp.parse(read(robot,300000).decode('utf-8','replace').splitlines())
 except urllib.error.HTTPError as e:
  if e.code in (404,410):return True
  return False
 except Exception:return False
 return rp.can_fetch(UA,url)

def text(s):return re.sub(r'\s+',' ',BeautifulSoup(str(s or ''),'html.parser').get_text(' ',strip=True)).strip()
def license_name(url):
 # Explicit licence URL, not a generic site-wide copyright notice. BY-NC/ND
 # omitted because the pipeline publicly redistributes and crops the images.
 m=re.fullmatch(r'https?://(?:www\.)?creativecommons\.org/licenses/(by|by-sa)/(2\.0|2\.5|3\.0|4\.0)/?(?:deed(?:\.[a-z-]+)?)?/?',url or '',re.I)
 if m:return 'CC '+m[1].upper()+' '+m[2]
 if re.fullmatch(r'https?://creativecommons\.org/publicdomain/zero/1\.0/?(?:deed(?:\.[a-z-]+)?)?/?',url or ''):return 'CC0'
 if re.fullmatch(r'https?://creativecommons\.org/publicdomain/mark/1\.0/?(?:deed(?:\.[a-z-]+)?)?/?',url or ''):return 'Public domain'
 return None

def author(obj):
 if isinstance(obj,str):return text(obj)
 if isinstance(obj,list):return ', '.join(filter(None,map(author,obj)))
 if isinstance(obj,dict):return text(obj.get('name',''))
 return ''

def norm(s):
 import unicodedata
 return re.sub(r'[^\w]', '', unicodedata.normalize('NFKC',text(s))).casefold()

def same_title(a,b):
 a,b=norm(a),norm(b)
 return bool(min(len(a),len(b))>=6 and (a==b or (min(len(a),len(b))>=10 and (a in b or b in a) and min(len(a),len(b))/max(len(a),len(b))>=0.72)))

def urlkey(url):
 p=urllib.parse.urlsplit(url)
 # Keep query strings (some event systems use a query as the event ID).
 return (p.hostname or '',p.path.rstrip('/'),p.query)

def specific_url(url):
 p=urllib.parse.urlsplit(url)
 return p.scheme=='https' and bool(p.hostname) and bool(p.path.strip('/') or p.query)

def page_read(url):
 req=urllib.request.Request(public_url(url),headers={'User-Agent':UA,'Accept':'text/html,application/xhtml+xml'})
 with OPENER.open(req,timeout=10) as r:
  final=r.geturl()
  if not specific_url(final) or urlkey(final)!=urlkey(url):
   raise ValueError('article redirected to a different URL')
  data=r.read(2_000_001)
  if len(data)>2_000_000:raise ValueError('article too large')
 return BeautifulSoup(data,'html.parser')

def article_candidate(page,url,row):
 """Require a matching Article/Event node, a specific licensed ImageObject,
 and image-level evidence that this is the subject, not a venue illustration.
 Do not infer rights from a general site copyright or use an OG-only image."""
 headline=row.get('title','')
 bad=re.compile(r'イメージ(?:画像|写真)?|参考(?:画像|写真)?|資料写真|過去の様子|昨年|去年|一昨年|以前の様子|ロゴ|地図|ポスター|チラシ|イラスト|バナー|アイコン|stock photo|file photo|illustration|poster|logo|placeholder|last year|archive photo',re.I)
 def nodes(x):
  if isinstance(x,list):
   for e in x:yield from nodes(e)
  elif isinstance(x,dict):
   yield x
   # Do not walk into related/recommended article lists.
   for key in ('@graph','mainEntity','mainEntityOfPage'):
    if key in x:yield from nodes(x[key])
 def types(x):
  t=x.get('@type',[]);return [str(v).rsplit('/',1)[-1] for v in (t if isinstance(t,list) else [t])]
 def url_value(v):
  if isinstance(v,dict):return v.get('@id') or v.get('url') or ''
  return v if isinstance(v,str) else ''
 for script in page.find_all('script',type='application/ld+json'):
  try: roots=list(nodes(json.loads(script.string or script.get_text())))
  except (TypeError,ValueError):continue
  for x in roots:
   if not any(t in ('NewsArticle','Article','BlogPosting','ReportageNewsArticle','Event','ExhibitionEvent','Festival','MusicEvent','TheaterEvent','FoodEvent','SportsEvent','VisualArtsEvent') for t in types(x)):continue
   name=text(x.get('headline') or x.get('name'))
   if not same_title(name,headline):continue
   own=url_value(x.get('url')) or url_value(x.get('mainEntityOfPage'))
   if own and urlkey(urllib.parse.urljoin(url,own.split('#')[0]))!=urlkey(url):continue
   # If event dates are explicit, reject a different occurrence.
   if row.get('start') and x.get('startDate') and str(x['startDate'])[:10]!=str(row['start']):continue
   if row.get('end') and x.get('endDate') and str(x['endDate'])[:10]!=str(row['end']):continue
   ims=x.get('image',[]);ims=ims if isinstance(ims,list) else [ims]
   for im in ims:
    if not isinstance(im,dict):continue
    if set(im)=={'@id'}:
     im=next((obj for obj in roots if obj.get('@id')==im['@id'] and 'ImageObject' in types(obj)),{})
    lic=im.get('license',''); lic=lic.get('@id','') if isinstance(lic,dict) else lic
    if not isinstance(lic,str):continue
    license=license_name(lic); src=im.get('contentUrl') or im.get('url'); who=author(im.get('creator') or im.get('creditText') or im.get('copyrightHolder'))
    if not (license and isinstance(src,str) and (who or license in ('CC0','Public domain'))):continue
    caption=text(im.get('caption') or im.get('description') or im.get('name'))
    # Photo evidence is mandatory; title matching is deliberately strict.
    # A generic photograph of the building is not proof of the event.
    if not caption or bad.search(caption) or bad.search(src):continue
    if not same_title(caption,name) and not same_title(caption,headline):continue
    if not ('Photograph' in types(im) or re.search(r'写真|撮影|photo(?:graph)?',caption+' '+text(im.get('creditText'))+' '+text(im.get('additionalType')),re.I)):continue
    years=set(re.findall(r'(?<!\d)(20\d{2})(?!\d)',caption))
    date_hint=row.get('start') or row.get('stamp')
    if date_hint and years and years!={str(date_hint)[:4]}:continue
    return dict(url=urllib.parse.urljoin(url,src),source=url,author=who,license=license,license_url=lic,kind='原典写真',caption=caption)
 return None

def get_candidate(row):
 url=row.get('url','')
 if not specific_url(url):return None
 try:
  if not permitted(url):return None
  cand=article_candidate(page_read(url),url,row)
  if cand and permitted(cand['url']):return cand
 except Exception as e:print('PHOTO exact source error',type(e).__name__,flush=True)
 return None

def load(row):
 key=hashlib.sha256(('v25|'+row.get('url','')+'|'+row.get('title','')+'|'+str(row.get('start',''))+'|'+str(row.get('end',''))+'|'+str(row.get('stamp',''))).encode()).hexdigest()[:24]
 meta_path=CACHE/(key+'.json'); img_path=CACHE/(key+'.png'); now=time.time()
 try:
  meta=json.loads(meta_path.read_text()); age=now-meta['at']
  if 0<=age<(7*86400 if meta.get('photo') else 6*3600):
   if not meta.get('photo'):return None
   if img_path.is_file() and meta['photo'].get('kind')=='原典写真' and meta['photo'].get('source')==row.get('url'):return dict(meta['photo'],path=img_path,credit_id=key[:8])
 except (OSError,ValueError,KeyError,TypeError):pass
 ph=None
 try:
  cand=get_candidate(row)
  if cand:
   with Image.open(io.BytesIO(read(cand['url']))) as src:
    if src.width*src.height>16_000_000 or min(src.size)<100:raise ValueError('invalid photo dimensions')
    # No artificial photo enhancement; grayscale and resize only. Preserve entire image.
    im=ImageOps.exif_transpose(src).convert('L');im.thumbnail((360,280));im.save(img_path)
   ph={**{k:v for k,v in cand.items() if k!='url'},'photo_url':cand['url']}
 except Exception as e:print('PHOTO download',type(e).__name__,flush=True)
 try:meta_path.write_text(json.dumps(dict(at=now,photo=ph),ensure_ascii=False),encoding='utf-8')
 except OSError:pass
 return dict(ph,path=img_path,credit_id=key[:8]) if ph else None

def prepare(rows,demo=False):
 if demo:return [None for row in rows]
 with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:result=list(pool.map(load,rows))
 for row,ph in zip(rows,result):
  if ph:CREDITS[ph['credit_id']]={**{k:v for k,v in ph.items() if k!='path'},'credit_id':ph['credit_id'],'headline':row['title'],'article_url':row.get('url','')}
 print('PHOTO exact usable',sum(bool(x) for x in result),'/',len(rows),flush=True)
 for row,ph in zip(rows,result):
  print('PHOTO '+('EXACT' if ph else 'SKIP no verified reusable original photo')+' '+row.get('title','')[:100],flush=True)
  if ph:print('PHOTO SOURCE',ph.get('source',''),'IMAGE',ph.get('photo_url',''),'CAPTION',ph.get('caption',''),flush=True)
 return result

def draw(im,d,ph,x,y,w,h,font):
 if not ph:return
 try:
  with Image.open(ph['path']) as src:
   thumb=ImageOps.contain(src.convert('L'),(w,h));im.paste(thumb,(x+(w-thumb.width)//2,y+(h-thumb.height)//2))
  # Full attribution, licence and article URL are published on credits.html.
  d.text((x+w//2,y+h+4),ph['kind']+' '+ph['credit_id'],font=font(15),fill=70,anchor='mt')
 except Exception as e:print('PHOTO draw',type(e).__name__,flush=True)

def write_credits(path):
 Path(path).write_text(json.dumps(list(CREDITS.values()),ensure_ascii=False,indent=2),encoding='utf-8')
