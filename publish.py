"""Build a static HTTPS snapshot for the PW2. No LAN listener or PC is needed."""
import argparse, hashlib, os, shutil, subprocess, sys, tempfile, time, json, html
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
    # Preserve the legacy 8-line manifest. Extra forecast frames have their own manifest.
    identity=b''.join(data.values())+('\n'.join(dates).encode('ascii') if dates else b'')+b''.join(extra.values())
    ident=hashlib.sha256(identity).hexdigest()[:24]
    dest=target/ident; dest.mkdir(parents=True,exist_ok=True)
    for name,raw in data.items(): (dest/name).write_bytes(raw)
    if dates:
        for name,raw in extra.items():(dest/name).write_bytes(raw)
        weather_manifest='\n'.join(dates+[f'{len(raw)} {hashlib.sha256(raw).hexdigest()}' for raw in extra.values()])+'\n'
        (dest/'weather_manifest').write_text(weather_manifest,encoding='ascii')
    manifest='\n'.join([ident,str(int(time.time()) if stamp is None else int(stamp))]+[f'{len(raw)} {hashlib.sha256(raw).hexdigest()}' for raw in data.values()])+'\n'
    (target/'manifest.tmp').write_text(manifest,encoding='ascii'); (target/'manifest.tmp').replace(target/'manifest')
    credits_file=source/'photo_credits.json'
    credits=json.loads(credits_file.read_text(encoding='utf-8')) if credits_file.is_file() else []
    def esc(x):return html.escape(str(x or ''),quote=True)
    lines=['<!doctype html><meta charset="utf-8"><title>写真の出典</title><h1>写真の出典・ライセンス</h1><p>写真は縮小・モノクロ化しています。写真は掲載元が対象記事・イベントの原典として明示し、利用条件を確認できたものに限定しています。CC BY-SA の写真の加工部分も同じライセンスです。</p>']
    for c in credits:
        lines.append(f'<section><h2>{esc(c.get("credit_id"))} {esc(c.get("headline"))}</h2><p>{esc(c.get("kind"))} {esc(c.get("subject"))} / {esc(c.get("author"))} / <a href="{esc(c.get("license_url"))}">{esc(c.get("license"))}</a> / <a href="{esc(c.get("source"))}">写真原典</a> / <a href="{esc(c.get("article_url"))}">記事</a></p></section>')
    (dest/'credits.html').write_text('\n'.join(lines),encoding='utf-8')
    (target/'index.html').write_text(f'<!doctype html><meta charset="utf-8"><title>Kindle Daily</title><p>Kindle daily image feed.</p><a href="manifest">Manifest</a> | <a href="{ident}/credits.html">写真の出典</a>',encoding='utf-8')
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
