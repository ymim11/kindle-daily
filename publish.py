"""Build a static HTTPS snapshot for the PW2. No LAN listener or PC is needed."""
import argparse, hashlib, os, shutil, subprocess, sys, tempfile, time
from pathlib import Path
from PIL import Image
BASE=Path(__file__).resolve().parent
NAMES=('01_weather.png','02_local.png','03_weekend.png','04_seasonal.png','05_art.png','06_news.png')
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
    ident=hashlib.sha256(b''.join(data.values())).hexdigest()[:24]
    dest=target/ident; dest.mkdir(parents=True,exist_ok=True)
    for name,raw in data.items(): (dest/name).write_bytes(raw)
    manifest='\n'.join([ident,str(int(time.time()) if stamp is None else int(stamp))]+[f'{len(raw)} {hashlib.sha256(raw).hexdigest()}' for raw in data.values()])+'\n'
    (target/'manifest.tmp').write_text(manifest,encoding='ascii'); (target/'manifest.tmp').replace(target/'manifest')
    (target/'index.html').write_text('<!doctype html><meta charset="utf-8"><title>Kindle Daily</title><p>Kindle daily image feed.</p><a href="manifest">Manifest</a>',encoding='utf-8')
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
