"""Seasonal photos: event, past event, venue, then clearly labelled related custom.
No image is published by GitHub; only original image URLs and source metadata.
"""
import concurrent.futures, hashlib, io, json, re, time
from functools import lru_cache
from urllib.parse import urlsplit, unquote, urlencode, quote, urljoin
from bs4 import BeautifulSoup
from PIL import Image
import photos as p

p.UA="KindleDailyPersonal/3.6 (https://github.com/ymim11/kindle-daily)"
CACHE=p.BASE/'cache'/'season_photo_v36'; CACHE.mkdir(parents=True,exist_ok=True)
# Rules are semantic fallbacks, NOT claims about this year's event or its dates.
# Japanese and English Wikipedia exact article titles, in priority order.
RULES=[
 (r'良弁忌|秘仏開扉', '東大寺', 'Tōdai-ji', '寺院で普段は公開されない仏像などを特別に公開する行事。'),
 (r'若宮おん祭', '春日若宮おん祭', 'Kasuga-taisha', '春日大社の若宮に芸能などを奉納する祭礼。'),
 (r'大根干し', '切り干し大根', 'Daikon', '大根を天日に干す冬の風物詩。'),
 (r'大根[炊焚]|大根たき', '大根焚き', 'Daikon', '大根を炊いて振る舞う冬の寺院行事。'),
 (r'ゆず[湯風呂]|柚子[湯風呂]', '柚子湯', 'Yuzu bath', '冬至にユズを浮かべた湯に入る風習。'),
 (r'冬至祭|冬至の日祭', '冬至', 'Winter solstice', '冬至に行われる季節の祭事。'),
 (r'鏡餅|餅つき|もちつき|餅搗|餅搗き|餅[搗突]き', '餅つき', 'Mochi', 'もち米をついて餅を作る年末年始の風習。'),
 (r'しめ縄|注連|門松|お笑い神事', '注連縄', 'Shimenawa', 'しめ縄などを用いて新年を迎える準備をする。'),
 (r'すす払|煤払|煤払い|お身拭|御身拭', '大掃除', 'Ōsōji', '年末に建物や仏像などを清める迎春行事。'),
 (r'朝市|マルシェ|花市|冬野菜まつり|もりやまいち|歳末市', '朝市', 'Farmers\' market', '地元の品物などが並ぶ季節の市。'),
 (r'かぎろひ', '曙', 'Dawn', '夜明けの空の光景を観賞する行事。'),
 (r'除夜|年送りの鐘|試し撞き', '除夜の鐘', 'Joya no Kane', '年の変わり目に寺院などで鐘をつく仏教の風習。'),
 (r'大祓|大晦大祓', '大祓', 'Ōharae', '年越しに罪やけがれを祓い清める神事。'),
 (r'坐禅|座禅', '坐禅', 'Zazen', '座って心身を整える仏教の修行。'),
 (r'修正会', '修正会', 'Shushō-e', '新年に行われる仏教の法会。'),
 (r'をけら詣り', '白朮祭', 'Yasaka Shrine', '年越しの火をいただく迎春行事。'),
 (r'たい松押し|松明|火祭', '松明', 'Torch', '松明を使う伝統行事。'),
 (r'十日[戎えゑ]|えびす大祭|ゑびす本祭', '十日戎', 'Tōka Ebisu', '商売繁盛を願い、えびす神をまつる正月の祭礼。'),
 (r'初詣|初参り', '初詣', 'Hatsumōde', '新年に寺社へ参拝する風習。'),
 (r'仏名会', '仏名会', 'Buddhism in Japan', '仏の名を唱え、罪を懺悔する法会。'),
 (r'節分', '節分', 'Setsubun', '季節の変わり目に行われる伝統行事。'),
 (r'七草', '七草がゆ', 'Nanakusa-no-sekku', '春の七草を使った粥を食べる正月の風習。'),
 (r'どんど|左義長', '左義長', 'Dondoyaki', '正月飾りなどを焚き上げる伝統行事。'),
 (r'盆踊', '盆踊り', 'Bon Odori', '盆の時期に踊りを行う伝統行事。'),
 (r'ひな祭|雛祭', '雛祭り', 'Hinamatsuri', '雛人形を飾る季節の行事。'),
 (r'茅の輪|夏越', '大祓', 'Ōharae', '夏越に行われる祓いの神事。'),
]
VENUES={
 '円福寺の大根干し':'円福寺 (八幡市)', '田辺城城門のすす払い':'田辺城 (丹後国)',
 '東本願寺 お煤払い':'東本願寺','かぎろひを観て万葉を偲ぶ会':'阿騎野',
 '八坂神社 をけら詣り':'八坂神社','延暦寺東塔 除夜の鐘':'延暦寺',
 '華厳宗元興寺（塔跡）除夜の鐘':'元興寺 (奈良市芝新屋町)',
 '百萬遍知恩寺 除夜の鐘':'知恩寺','京都ゑびす神社 十日ゑびす本祭':'恵美須神社 (京都市)',
 '春日若宮おん祭 御渡り式':'春日大社','春日若宮おん祭 御旅所祭':'春日大社',
 '今宮戎神社 十日戎':'今宮戎神社','柳原蛭子神社 十日えびす大祭':'柳原蛭子神社',
 '観音寺（山崎聖天） 除夜の鐘':'観音寺 (京都府大山崎町)',
}
# Some shrine/temple names are ambiguous. Do not guess a venue from an area.
AMBIG={'円福寺','観音寺','長安寺','常念寺','西禅寺','梅林寺','勝龍寺','三松寺','宮川神社','阿宗神社','了賢寺','報恩寺','天河神社'}
BAD=re.compile(r'ロゴ|地図|ポスター|チラシ|イラスト|バナー|アイコン|共通サムネ|広告|logo|map[_.-]|poster|flyer|banner|icon|placeholder|no[_-]?image|ogp[_-]?(default|common)|default[_-]?ogp|favicon|siteicon|\.svg(?:\.|$)',re.I)
REJECT={'mtr2.png','moriyamaichi2026_eyecatch_center-1024x538.png','hikone_castle_nenmatsunenshi.jpg','102_1296-scaled.jpg','73182.png','2026_9447da3495.jpg','ゆず湯2026_page-0001.jpg'}

REVIEWED={
 'https://onmatsuri.kasugataisha.or.jp/otabisyosai/':('御旅所祭','https://onmatsuri.kasugataisha.or.jp/wp-content/uploads/2024/07/kagura.jpg'),
 'https://onmatsuri.kasugataisha.or.jp/owatarishiki/':('御渡り式','https://onmatsuri.kasugataisha.or.jp/wp-content/uploads/2024/07/hinotsukai.jpg'),
 'https://www.city.takatsuki.osaka.jp/soshiki/57/75894.html':('冬の安満朝市','https://www.city.takatsuki.osaka.jp/uploaded/image/32876.JPG'),
}

def rule(row):
 return next((r for r in RULES if re.search(r[0],row['title'])),None)

def venue(row):
 title=row['title']
 if title in VENUES:return VENUES[title]
 head=title.split(' ')[0]
 if head in AMBIG or head==title:return ''
 if re.search(r'(?:寺|院|神社|神宮|天満宮|天神宮|大社|城|公園|温泉)$',head):return head
 return ''

def imgurl(page,src):
 if not isinstance(src,str) or not src.strip():return ''
 u=urljoin(page,src.strip()); s=urlsplit(u); path=unquote(s.path)
 if s.scheme!='https' or not s.hostname or s.username or s.password or s.port not in (None,443):return ''
 if BAD.search(path) or path.rsplit('/',1)[-1] in REJECT:return ''
 if re.search(r'\.(?:svg|ico|webp|avif|pdf|gif)(?:$|\?)',path,re.I):return ''
 if re.search(r'(?:token|signature|credential|auth|key|expires)=',s.query,re.I):return ''
 u=quote(u,safe=":/?&=%+#@!$'()*+,;~-._")
 return u if len(u)<1800 and '|' not in u else ''

def label_match(label,row):
 # Permit relevant historical/venue labels, not a generic month/calendar image.
 n=p.norm(label); t=p.norm(row['title']); v=p.norm(venue(row))
 return bool(n and (p.same_title(label,row['title']) or p.subject_caption(label,row['title']) or (len(t)>=6 and t in n) or (len(v)>=3 and v in n)))

def official_options(row,page,url):
 title=row['title']; headings=[p.text(h.get_text(' ',strip=True)) for h in page.find_all('h1')]+[p.meta(page,'og:title')]
 specific=any(p.same_title(h,title) for h in headings)
 body=page.select_one('article .entry-content, .entry-content, .article-body, #articleBody, [itemprop=articleBody]') or page.find('article') or page.find('main') or page.find(id='main') or page
 options=[]
 def add(raw,label,score):
  src=imgurl(url,raw)
  if src and not BAD.search(label):options.append((score,{'url':src,'source':url,'caption':label[:150],'kind':'official','note':'原典関連写真（過去・会場写真含む）'}))
 reviewed=REVIEWED.get(row['url'])
 if reviewed and reviewed[0] in title:
  for tag in page.find_all('img'):
   raw=tag.get('data-src') or tag.get('data-original') or tag.get('src')
   if p.img_matches(imgurl(url,raw),reviewed[1]):add(raw,reviewed[0],120)
 for script in page.find_all('script',type='application/ld+json'):
  try:ns=list(p.nodes(json.loads(script.string or script.get_text())))
  except (ValueError,TypeError):continue
  for n in ns:
   if not p.types(n)&p.ARTICLE or not p.same_title(n.get('name') or n.get('headline'),title):continue
   ims=n.get('image',[]);ims=ims if isinstance(ims,list) else [ims]
   for im in ims:
    if isinstance(im,dict):add(im.get('contentUrl') or im.get('url'),p.text(im.get('caption') or im.get('description')),100)
    else:add(im,'',100)
 for tag in body.find_all('img')[:150]:
  if tag.find_parent(['header','nav','footer','aside']):continue
  fig=tag.find_parent('figure');cap=fig.find('figcaption') if fig else None
  lab=p.text((tag.get('alt') or '')+' '+(cap.get_text(' ',strip=True) if cap else '')+' '+(tag.get('title') or ''))
  src=tag.get('data-src') or tag.get('data-original') or tag.get('src')
  if label_match(lab,row):add(src,lab,95)
  elif specific:add(src,lab,65)
 if specific:add(p.meta(page,'og:image:secure_url') or p.meta(page,'og:image'),p.meta(page,'og:image:alt'),75)
 # Explicit past-year markers are permitted; don't reject the whole page.
 return [ph for _,ph in sorted(options,key=lambda x:-x[0])]

@lru_cache(maxsize=512)
def wiki_options(lang,title):
 if not title:return ()
 # Exact-title lookup (redirects allowed). No unrelated top search hit.
 url='https://'+lang+'.wikipedia.org/w/api.php?'+urlencode({'action':'query','format':'json','formatversion':2,'redirects':1,'titles':title,'prop':'pageimages|info|pageprops','inprop':'url','piprop':'thumbnail|name','pithumbsize':800,'pilicense':'free'})
 try:
  raw,_=p.read(url,1_000_000); pages=json.loads(raw).get('query',{}).get('pages',[])
  out=[]
  for page in pages:
   if 'missing' in page or 'invalid' in page or page.get('ns')!=0 or 'disambiguation' in page.get('pageprops',{}):continue
   if p.norm(page.get('title'))!=p.norm(title) and not p.same_title(page.get('title'),title):continue
   src=imgurl(url,page.get('thumbnail',{}).get('source'))
   if not src or urlsplit(src).hostname!='upload.wikimedia.org' or BAD.search(page.get('pageimage','')):continue
   source=page.get('fullurl') or 'https://'+lang+'.wikipedia.org/wiki/'+quote(page['title'].replace(' ','_'))
   out.append({'url':src,'source':source,'caption':page['title'],'file':page.get('pageimage','')})
  return tuple(out)
 except Exception as e:
  print('SEASON WIKI ERROR',lang,title,str(e)[:100],flush=True);return ()

@lru_cache(maxsize=8)
def commons_bells():
 url='https://commons.wikimedia.org/w/api.php?'+urlencode({'action':'query','format':'json','formatversion':2,'generator':'categorymembers','gcmtitle':'Category:Joya no Kane','gcmtype':'file','gcmlimit':16,'prop':'imageinfo','iiprop':'url|mime','iiurlwidth':800})
 try:
  raw,_=p.read(url,1_000_000);out=[]
  for page in json.loads(raw).get('query',{}).get('pages',[]):
   info=next(iter(page.get('imageinfo',[])),{});title=page.get('title','')
   if info.get('mime') not in ('image/jpeg','image/png') or BAD.search(title):continue
   src=imgurl(url,info.get('thumburl') or info.get('url'))
   if not src or urlsplit(src).hostname!='upload.wikimedia.org':continue
   out.append({'url':src,'source':info.get('descriptionurl') or 'https://commons.wikimedia.org/wiki/'+quote(title.replace(' ','_')),'caption':title,'kind':'wiki_custom','note':'Commons参考写真（同じ風習）'})
  return tuple(out)
 except Exception as e:
  print('SEASON COMMONS ERROR',str(e)[:100],flush=True);return ()

def wiki_related(row):
 # Event subject first for a specific festival; venue before generic custom.
 r=rule(row);v=venue(row)
 if r and r[1] in ('春日若宮おん祭','十日戎','白朮祭'):
  for ph in wiki_options('ja',r[1]):yield dict(ph,kind='wiki_custom',note='Wiki関連写真（行事・風習の参考）')
 if v:
  for ph in wiki_options('ja',v):
   # Same-name redirect must still be about the requested entity; reject disambiguation titles.
   if '曖昧さ回避' in ph['caption']:continue
   yield dict(ph,kind='wiki_venue',note='Wiki関連写真（会場・撮影時期不明）')
 if r:
  for lang,subject in [('ja',r[1]),('en',r[2])]:
   for ph in wiki_options(lang,subject):yield dict(ph,kind='wiki_custom',note='Wiki参考写真（同じ風習・題材）')
  if r[1]=='除夜の鐘':yield from commons_bells()

@lru_cache(maxsize=1024)
def verify_image(url):
 # Verify bytes server-side, without publishing/storing the actual photograph.
 # The PW2 composer supports ordinary JPEG/PNG. Exclude tiny icons/unsupported files.
 try:
  if not p.permitted(p.public_url(url)):return False
  raw,_=p.read(url,6_000_000)
  with Image.open(io.BytesIO(raw)) as im:
   if im.format not in ('JPEG','PNG') or im.width<320 or im.height<220 or im.width*im.height>16_000_000:return False
   im.verify()
  return True
 except Exception:return False

def description(row,page=None):
 db=p.text(row.get('summary'));r=rule(row)
 # Keep the DB's confirmed event details, but supplement administrative-only notes.
 if r and (len(db)<35 or re.search(r'当年|日程変更|公式|案内|時刻|出典|県の集約|公表|予定',db)):
  db=r[3]+(' '+db if db else '')
 if len(db)>=12:return db[:200]
 if page:
  for script in page.find_all('script',type='application/ld+json'):
   try:ns=p.nodes(json.loads(script.string or script.get_text()))
   except (ValueError,TypeError):continue
   for n in ns:
    if p.types(n)&p.ARTICLE and p.same_title(n.get('name') or n.get('headline'),row['title']):
     desc=p.text(n.get('description'))
     if len(desc)>=12:return desc[:200]
  if any(p.same_title(h.get_text(' ',strip=True),row['title']) for h in page.find_all('h1')):
   desc=p.meta(page,'description') or p.meta(page,'og:description')
   if len(desc)>=12:return desc[:200]
 return db if len(db)>=12 else ''

@lru_cache(maxsize=256)
def official_page(url):
 try:
  if not p.permitted(p.public_url(url)):return None
  raw,final=p.read(url)
  # Permit redirects on the same host but not to arbitrary unrelated sites.
  if (urlsplit(final).hostname or '').removeprefix('www.')!=(urlsplit(url).hostname or '').removeprefix('www.'):return None
  return BeautifulSoup(raw,'html.parser'),final
 except Exception:return None

def locate(row):
 key=hashlib.sha256(json.dumps([row['title'],row['url'],row['start'],row.get('summary')],ensure_ascii=False).encode()).hexdigest()[:24]; cache=CACHE/(key+'.json')
 try:
  data=json.loads(cache.read_text());age=time.time()-data['at']
  if 0<=age<(86400 if data['photos'] else 1800):
   return dict(row,summary=data['summary']),data['photos']
 except Exception:pass
 op=official_page(row['url']); page,final=op if op else (None,row['url']);desc=description(row,page)
 options=[]; seen=set()
 def collect(candidates,limit):
  for ph in candidates:
   if ph['url'] in seen:continue
   seen.add(ph['url'])
   if verify_image(ph['url']):options.append(ph)
   if len(options)>=limit:break
 if desc:
  if page:collect(official_options(row,page,final)[:6],1)
  # Even if official image works on GitHub, keep a Wiki alternative for Kindle TLS/format failures.
  collect(wiki_related(row),3)
 try:cache.write_text(json.dumps({'at':time.time(),'summary':desc,'photos':options},ensure_ascii=False))
 except OSError:pass
 return dict(row,summary=desc),options

def prepare(rows):
 with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:result=list(pool.map(locate,rows))
 out=[];counts={};missing=[];used=set()
 for row,opts in result:
  if not opts:
   missing.append({'title':row['title'],'url':row['url'],'reason':'photo unavailable' if row.get('summary') else 'description unavailable'});print('SEASON SKIP',row['title'],missing[-1]['reason'],flush=True);continue
  # Prefer original source, then unused wiki photos. A shared photo of the same
  # practice is allowed for DISTINCT events; never discard the event for that reason.
  ph=next((x for x in opts if x['kind']=='official'),None) or next((x for x in opts if x['url'] not in used),opts[0])
  used.add(ph['url']);counts[ph['kind']]=counts.get(ph['kind'],0)+1
  ph=dict(ph,alternatives=[x for x in opts if x['url']!=ph['url']])
  out.append((row,ph));print('SEASON PHOTO',ph['kind'],row['title'],ph['url'],flush=True)
 audit={'candidates':len(rows),'photo_ready':len(out),'unique_primary_images':len(used),'by_source':counts,'missing':missing}
 print('SEASON AUDIT',json.dumps(audit,ensure_ascii=False),flush=True)
 return out,audit
