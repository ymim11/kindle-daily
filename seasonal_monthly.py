"""Build a rolling three-month source-backed feed. No full text, pictures or credentials."""
from argparse import ArgumentParser
import csv,json,re
from pathlib import Path
from datetime import date,datetime,timedelta
from zoneinfo import ZoneInfo
from urllib.parse import urlsplit,urljoin
from concurrent.futures import ThreadPoolExecutor

ROOT=Path(__file__).resolve().parent
DATA=ROOT/'seasonal_data'
PREFS={'大阪府','京都府','兵庫県','奈良県','滋賀県','和歌山県'}
SEASON=re.compile('歳末|年越|しめ縄|注連|門松|煤払|すす払|餅|もちつき|冬至|ゆず湯|大根焚|大根炊|仏名会|大祓|おん祭|除夜|十日[戎え]|えびす|ゑびす|どんど|左義長|七草|小正月|山焼|火祭|かるた祭|卯杖|節分|桃の節句|ひな祭|雛祭|お水取り|花祭|夏越|茅の輪|盆踊|送り火|十五夜|収穫祭|解禁|新茶|雪吊')
def safe_url(u):
 p=urlsplit(u)
 return p.scheme=='https' and bool(p.hostname) and not (p.username or p.password) and p.port in (None,443)
def shift(d,n):
 k=d.year*12+d.month-1+n
 return date(k//12,k%12+1,1)
def checked_seed(month):
 p=DATA/f'{month}.csv'
 if not p.is_file():return []
 out=[]
 with p.open(encoding='utf-8-sig',newline='') as f:
  for r in csv.DictReader(f):
   st=r.get('確認区分','')
   if not re.fullmatch(r'20\d{2}公表|年次公表|実施確認',st):continue
   try:a,b=date.fromisoformat(r['公表開始日']),date.fromisoformat(r['公表終了日'])
   except (ValueError,TypeError):continue
   if not (0<=(b-a).days<=30) or r['府県'] not in PREFS or not safe_url(r['出典URL']):continue
   out.append(dict(title=r['風物詩'],start=str(a),end=str(b),area=r['市町村・地域'],pref=r['府県'],source='関西風物詩DB',url=r['出典URL'],summary=r['説明'][:160],category=r.get('分野',''),basis='reviewed',id=r['固定ID']))
 return out
def read_source(spec,first):
 import photos as security
 import regional as regional
 from bs4 import BeautifulSoup
 pref,name,template=spec
 url=template.format(ym=first.strftime('%Y%m'))
 try:
  if not security.permitted(security.public_url(url)):raise ValueError('robots disallows source')
  raw,final=security.read(url,3_000_000)
  if urlsplit(final).hostname!=urlsplit(url).hostname:raise ValueError('host changed')
  page=BeautifulSoup(raw,'html.parser')
  rr=regional.event_rows(page,final,name,pref,first,'event')
  # Schema.org subtypes Festival etc. are not suffixed "Event". Accept the
  # explicitly dated nodes; the same-domain check below still applies.
  for tag in page.find_all('script',type='application/ld+json'):
   try:nodes=security.nodes(json.loads(tag.string or tag.get_text()))
   except (ValueError,TypeError):continue
   for node in nodes:
    kinds=security.types(node)
    if not (kinds & {'Event','Festival','FoodEvent','ExhibitionEvent','SocialEvent'}):continue
    if re.search('Cancelled|Postponed|Rescheduled',str(node.get('eventStatus','')),re.I):continue
    title=regional.clean(str(node.get('name') or ''))
    start=str(node.get('startDate') or '')[:10]
    end=str(node.get('endDate') or node.get('startDate') or '')[:10]
    if not start or not end:continue
    rr.append({'title':title,'start':start,'end':end,'url':urljoin(final,str(node.get('url') or final))})
  out=[]
  for e in rr:
   try:
    a,b=date.fromisoformat(e['start']),date.fromisoformat(e['end'])
    u=e['url']
    if a>=shift(first,1) or b<first or not 0<=(b-a).days<=2 or not SEASON.search(e['title']):continue
    if not safe_url(u) or urlsplit(u).hostname!=urlsplit(url).hostname:continue
    if e['title']=='' or re.search(r'中止|延期|未定|開催予定なし|主な一覧|まとめ|カレンダー',e['title']):continue
    out.append(dict(title=e['title'],start=str(a),end=str(b),area=pref,pref=pref,source=name,url=u,summary='',basis='official_listing'))
   except (ValueError,KeyError):continue
  return out,{'source':name,'month':first.strftime('%Y-%m'),'status':'ok' if out else 'no_match','count':len(out),'url':url}
 except Exception as ex:return [],{'source':name,'month':first.strftime('%Y-%m'),'status':'error','reason':str(ex)[:160],'count':0,'url':url}
def assemble(fs,net=True):
 specs=json.loads((DATA/'sources.json').read_text())
 allrows=[]; audit=[]
 for first in fs:
  key=first.strftime('%Y-%m')
  found=checked_seed(key)
  if net:
   with ThreadPoolExecutor(max_workers=4) as pool:
    for rr,log in pool.map(lambda s:read_source(s,first),specs):
     found+=rr;audit.append(log)
  allrows+=found
 # Reviewed source beats auto. Use exact normalized names with prefecture/date; same source URL may legitimately handle several events.
 def norm(x):return re.sub(r'[^\w]','',x).casefold()
 seen={}
 for x in sorted(allrows,key=lambda e:e['basis']!='reviewed'):
  key=(x['pref'],norm(x['title']),x['start'])
  seen.setdefault(key,x)
 return {'schema':1,'generated_jst':datetime.now(ZoneInfo('Asia/Tokyo')).isoformat(timespec='seconds'),'months':[d.strftime('%Y-%m') for d in fs],'records':list(seen.values()),'source_audit':audit,'scope':'登録した公開情報源＋確認済み台帳。全件網羅ではありません。'}
def main():
 args=ArgumentParser()
 args.add_argument('--month',help='YYYY-MM (JST); builds previous/current/next months')
 args.add_argument('--no-network',action='store_true');args.add_argument('--output',required=True)
 a=args.parse_args()
 today=date.fromisoformat(a.month+'-01') if a.month else datetime.now(ZoneInfo('Asia/Tokyo')).date()
 fs=[shift(today,i) for i in (-1,0,1)]
 d=assemble(fs,not a.no_network)
 out=Path(a.output);out.parent.mkdir(parents=True,exist_ok=True)
 tmp=out.with_suffix('.tmp');tmp.write_text(json.dumps(d,ensure_ascii=False,separators=(',',':')),encoding='utf-8');tmp.replace(out)
 print('months=',d['months'],'records=',len(d['records']),'source_hits=',sum(x['count'] for x in d['source_audit']))
if __name__=='__main__':main()
