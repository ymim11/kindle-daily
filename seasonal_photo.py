"""Exact event page only. No image search, stock, proxy or image uploads."""
import re, concurrent.futures, json
from urllib.parse import urlsplit, unquote
from bs4 import BeautifulSoup
import photos as p

# Reviewed aliases are restricted to a single source URL. Never apply them to
# other pages or let a broad calendar's generic OGP represent a sub-event.
# These exact photographs were inspected on the corresponding official pages.
# The original link must still be present in the live page. No copied image data.
REVIEWED={
 'https://onmatsuri.kasugataisha.or.jp/otabisyosai/':('御旅所祭','https://onmatsuri.kasugataisha.or.jp/wp-content/uploads/2024/07/kagura.jpg'),
 'https://onmatsuri.kasugataisha.or.jp/owatarishiki/':('御渡り式','https://onmatsuri.kasugataisha.or.jp/wp-content/uploads/2024/07/hinotsukai.jpg'),
 'https://www.city.takatsuki.osaka.jp/soshiki/57/75894.html':('冬の安満朝市','https://www.city.takatsuki.osaka.jp/uploaded/image/32876.JPG'),
}
# Actual checks identified these images as graphics, collages, facility-only,
# or another season. Do not accept them even if tagged as the primary image.
REJECT={'mtr2.png','moriyamaichi2026_eyecatch_center-1024x538.png','hikone_castle_nenmatsunenshi.jpg','102_1296-scaled.jpg','73182.png','2026_9447da3495.jpg','ゆず湯2026_page-0001.jpg'}

def find(row, page, url):
    if urlkey_mismatch(row['url'],url): return None
    title=row['title']; reviewed=REVIEWED.get(row['url']); alias=None
    ph=None
    if reviewed and reviewed[0] in title:
        alias,expected=reviewed
        for tag in page.find_all('img'):
            src=p.absimg(url,tag.get('data-src') or tag.get('data-original') or tag.get('src'))
            if src and p.img_matches(src,expected):
                ph={'url':src,'source':url,'caption':'公式掲載写真（撮影日不明）','kind':'公式掲載写真','note': '公式掲載写真（今回開催の撮影ではありません）' if '/2024/07/' in src else '公式掲載写真（撮影日不明）'};break
    if not ph:
        ph=p.candidate(page,url,row)
        # A generic PNG / OG cover might be a flyer, not a photograph. For
        # unreviewed items require a JPEG and subject-specific caption evidence.
        if ph and (not re.search(r'\.jpe?g$',urlsplit(ph['url']).path,re.I) or not p.subject_caption(ph.get('caption'),title)):
            ph=None
    if ph and unquote(urlsplit(ph['url']).path).rsplit('/',1)[-1] in REJECT:ph=None
    if not ph:return None
    # Explicitly marked last-year photos are not used as a substitute.
    if re.search(r'写真(?:は|：|:)?\s*(?:昨年|去年|一昨年)の',page.get_text(' ',strip=True)):return None
    # Description: use the reviewed DB first; for newly scraped records use
    # matching structured event descriptions only. No made-up descriptions.
    desc=p.text(row.get('summary'))
    if not desc:
        for script in page.find_all('script',type='application/ld+json'):
            try:nodes=p.nodes(json.loads(script.string or script.get_text()))
            except (ValueError,TypeError):continue
            for n in nodes:
                if p.types(n)&p.ARTICLE and p.same_title(n.get('name') or n.get('headline'),alias or title):
                    desc=p.text(n.get('description'));break
            if desc:break
        if not desc and any(p.same_title(h.get_text(' ',strip=True),alias or title) for h in page.find_all('h1')):
            desc=p.meta(page,'description') or p.meta(page,'og:description')
    if len(desc)<12 or p.norm(desc)==p.norm(title):return None
    # Omit operational notes from the database; preserve only source-backed facts.
    desc=re.split(r'市の歳時記にある|県の集約ページは|出典で確認|当年公表',desc)[0].strip()
    if len(desc)<12 or re.search(r'^(?:当年[、。]?|施設による)?(?:施設公式|当年案内|年中行事|日程公表|公式の案内)',desc):return None
    return ph,desc

def urlkey_mismatch(a,b):return p.urlkey(a)!=p.urlkey(b)
def locate(row):
    try:
        url=p.public_url(row['url'])
        if not p.permitted(url):raise ValueError('source access not permitted')
        raw,final=p.read(url)
        got=find(row,BeautifulSoup(raw,'html.parser'),final)
        if not got:raise ValueError('exact event photo or description unavailable')
        ph,desc=got
        if not p.permitted(p.public_url(ph['url'])):raise ValueError('photo access not permitted')
        print('SEASON PHOTO URL',row['title'],ph['url'],flush=True)
        return dict(row,summary=desc),ph
    except Exception as e:
        print('SEASON SKIP',row.get('title'),str(e)[:120],flush=True);return None

def prepare(rows):
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        result=list(pool.map(locate,rows))
    # Do not reuse the same picture for two different events.
    seen={};out=[]
    for got in result:
        if got:
            r,ph=got;key=p.urlkey(ph['url']);seen.setdefault(key,set()).add(r['title'])
    used=set()
    for got in result:
        if not got:continue
        key=p.urlkey(got[1]['url'])
        if len(seen[key])==1 and key not in used:
            out.append(got);used.add(key)
    # Preserve chronological priority, but lead with distinct categories and
    # prefectures where the pool allows. Remaining verified events are backups.
    first=[]; rest=[]; categories=set(); prefs=set()
    for got in out:
        r,_=got; cat=r.get('category') or ''; pref=r['pref']
        if len(first)<3 and cat and cat not in categories and pref not in prefs:
            first.append(got);categories.add(cat);prefs.add(pref)
        else:rest.append(got)
    return first+rest
