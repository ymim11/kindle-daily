"""Build a static HTTPS snapshot for the PW2. No LAN listener or PC is needed."""
import argparse, hashlib, os, shutil, subprocess, sys, tempfile, time, json, html, re, urllib.parse
from pathlib import Path
from PIL import Image
BASE=Path(__file__).resolve().parent
NAMES=('01_weather.png','02_local.png','03_weekend.png','04_seasonal.png','05_art.png','06_news.png')
WEATHER_NAMES=tuple(f'weather_d{i}_{m}.png' for i in (0,1) for m in ('morning','noon','night'))+('weather_d1_early.png',)
def publish(source,target,stamp=None):
    target=Path(target); source=Path(source)
    data={}
    for name in NAMES:
        p=source/name
        with Image.open(p) as im:
            if im.size!=(758,1024) or im.mode!='L': raise ValueError('Bad frame: '+name)
            im.verify()
        raw=p.read_bytes()
        if not 0<len(raw)<2_000_000: raise ValueError('Bad size: '+name)
        data[name]=raw
    extra={}; dates=None
    marker=source/'weather_date.txt'
    if marker.is_file():
        from datetime import date,timedelta
        dates=marker.read_text(encoding='ascii').splitlines()
        if len(dates)!=2 or date.fromisoformat(dates[1])-date.fromisoformat(dates[0])!=timedelta(days=1):raise ValueError('Invalid forecast dates')
        for name in WEATHER_NAMES:
            p=source/name
            with Image.open(p) as im:
                if im.size!=(758,1024) or im.mode!='L':raise ValueError('Bad weather frame: '+name)
                im.verify()
            raw=p.read_bytes()
            if not 0<len(raw)<2_000_000:raise ValueError('Bad weather frame size: '+name)
            extra[name]=raw
    records=json.loads((source/'pages.json').read_text(encoding='utf-8')) if (source/'pages.json').is_file() else []
    pages={}; manifest_rows=[]; group_counts={}
    for rec in sorted(records,key=lambda r:int(r['name'].split('_')[-1].split('.')[0])):
        name=rec['name'];url=rec['url'];top=rec['top']
        urls=list(dict.fromkeys([url]+[x['url'] for x in rec.get('alternatives',[])]))
        if len(urls)>3 or any(not x.startswith('https://') or len(x)>1800 or '|' in x or any(c.isspace() for c in x) for x in urls):raise ValueError('Bad alternative image URL')
        if not isinstance(top,int) or not 200<=top<=420:raise ValueError('Bad photo position')
        if not re.fullmatch(r'p04_(?:0[1-9]|[1-9][0-9]|1[01][0-9]|120)\.png',name) or name in pages:raise ValueError('Bad article frame name')
        if not url.startswith('https://') or len(url)>1800 or any(c.isspace() for c in url):raise ValueError('Bad image URL')
        raw=(source/name).read_bytes()
        with Image.open(source/name) as im:
            if im.size!=(758,1024) or im.mode!='L':raise ValueError('Bad article frame')
            im.verify()
        if not 0<len(raw)<2_000_000:raise ValueError('Bad article frame size')
        pages[name]=raw
        from datetime import date
        start,end=date.fromisoformat(rec['start']),date.fromisoformat(rec['end'])
        if not 0<=(end-start).days<=2:raise ValueError('Not a 1-3 day event')
        manifest_rows.append(f'{name} {len(raw)} {hashlib.sha256(raw).hexdigest()} {top} {start:%Y%m%d} {end:%Y%m%d} '+ '|'.join(urls))
    page_manifest='PAGES36\n'+'\n'.join(manifest_rows)+('\n' if manifest_rows else '')
    seasonal=None; seasonal_marker='NONE\n'
    sm=source/'seasonal_text.json'
    if sm.is_file():
        from datetime import date
        seasonal=json.loads(sm.read_text(encoding='utf-8'))
        sa,sb=date.fromisoformat(seasonal['start']),date.fromisoformat(seasonal['end'])
        url=urllib.parse.urlsplit(seasonal['url'])
        if not 0<=(sb-sa).days<=30 or url.scheme!='https' or not url.hostname or url.username or url.password:raise ValueError('Bad seasonal text record')
        seasonal_marker='SEASON32\n'+sa.strftime('%Y%m%d')+'\n'+sb.strftime('%Y%m%d')+'\n'+hashlib.sha256(data['04_seasonal.png']).hexdigest()+'\n'
    # Preserve the legacy 8-line manifest. Extra forecast and article frames have independent manifests.
    identity=b''.join(data.values())+('\n'.join(dates).encode('ascii') if dates else b'')+b''.join(extra.values())+page_manifest.encode('ascii')+b''.join(pages.values())+seasonal_marker.encode('ascii')+(json.dumps(seasonal,ensure_ascii=False,sort_keys=True).encode('utf-8') if seasonal else b'')
    ident=hashlib.sha256(identity).hexdigest()[:24]
    dest=target/ident; dest.mkdir(parents=True,exist_ok=True)
    for name,raw in data.items(): (dest/name).write_bytes(raw)
    if dates:
        for name,raw in extra.items():(dest/name).write_bytes(raw)
        weather_manifest='\n'.join(dates+[f'{len(raw)} {hashlib.sha256(raw).hexdigest()}' for raw in extra.values()])+'\n'
        (dest/'weather_manifest').write_text(weather_manifest,encoding='ascii')
    for name,raw in pages.items():(dest/name).write_bytes(raw)
    (dest/'pages_manifest').write_text(page_manifest,encoding='ascii')
    (dest/'seasonal_text').write_text(seasonal_marker,encoding='ascii')
    if (source/'season_audit.json').is_file():
        shutil.copyfile(source/'season_audit.json',dest/'season_audit.json')
        shutil.copyfile(source/'season_audit.json',target/'season_audit.json')
    (dest/'articles.json').write_text(json.dumps(records,ensure_ascii=False,indent=2),encoding='utf-8')
    print('PHOTO candidates published (URLs only)',len(pages),flush=True)
    manifest='\n'.join([ident,str(int(time.time()) if stamp is None else int(stamp))]+[f'{len(raw)} {hashlib.sha256(raw).hexdigest()}' for raw in data.values()])+'\n'
    (target/'manifest.tmp').write_text(manifest,encoding='ascii'); (target/'manifest.tmp').replace(target/'manifest')
    def esc(x):return html.escape(str(x or ''),quote=True)
    lines=['<!doctype html><meta charset="utf-8"><title>記事原典</title><h1>記事・イベント原典</h1><p>写真は公開配信せず端末が原典から取得します。</p>']
    for rec in records:
        lines.append(f'<p><a href="{esc(rec["article"])}">{esc(rec["title"])}</a> | 写真: <a href="{esc(rec.get("photo_source",rec["article"]))}">{esc(rec.get("photo_caption") or rec.get("photo_kind"))}</a> <a href="{esc(rec["url"])}">画像</a>')
        for alt in rec.get('alternatives',[]):lines.append(f' | 予備: <a href="{esc(alt["source"])}">{esc(alt.get("caption") or alt["kind"])}</a> <a href="{esc(alt["url"])}">画像</a>')
        lines.append('</p>')
    if seasonal:lines.append(f'<p><a href="{esc(seasonal["url"])}">{esc(seasonal["title"])}</a>（風物詩メモ）</p>')
    (dest/'credits.html').write_text('\n'.join(lines),encoding='utf-8')
    (target/'index.html').write_text(f'<!doctype html><meta charset="utf-8"><title>Kindle Daily</title><p>Kindle daily image feed.</p><a href="manifest">Manifest</a> | <a href="{ident}/credits.html">記事原典</a> | <a href="season_audit.json">風物詩件数</a>',encoding='utf-8')
    (target/'.nojekyll').touch()
    print('Published',ident,flush=True)
    return ident

def main():
    parser=argparse.ArgumentParser(); parser.add_argument('--demo',action='store_true'); parser.add_argument('--output',default='site'); a=parser.parse_args()
    dest=BASE/a.output
    # Generate into a new temporary directory. Publish only complete frame sets.
    with tempfile.TemporaryDirectory() as d:
        env=dict(os.environ,KINDLE_OUTPUT_DIR=d)
        p=subprocess.run([sys.executable,str(BASE/'update.py')]+(['--demo'] if a.demo else []),cwd=BASE,env=env,timeout=900)
        if p.returncode not in (0,1,2) or not (Path(d)/'ready').is_file(): raise RuntimeError('Update did not complete')
        if p.returncode: print('Source failure: visible error card(s), not synthetic data.',flush=True)
        if dest.exists(): shutil.rmtree(dest)
        publish(d,dest)
if __name__=='__main__': main()
