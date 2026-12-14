"""Select 1–3 day windows first, confirm dates and keep source metadata for reader photos."""
from datetime import date,datetime,timedelta
import json
from pathlib import Path
from urllib.parse import urlsplit
from seasonal_monthly import checked_seed,shift,PREFS
ROOT=Path(__file__).resolve().parent

def load_feed(path):
 if path.stat().st_size>1_000_000:raise ValueError('oversize feed')
 feed=json.loads(path.read_text(encoding='utf-8'))
 if not isinstance(feed,dict) or feed.get('schema')!=1 or not isinstance(feed.get('records'),list):raise ValueError('bad schema')
 if not all(isinstance(e,dict) for e in feed['records']):raise ValueError('bad records')
 if not isinstance(feed.get('months'),list) or not feed['months']:raise ValueError('missing months')
 for m in feed['months']:date.fromisoformat(m+'-01')
 datetime.fromisoformat(feed['generated_jst'])
 return feed

def choose(now,limit=12):
 today=now.date()
 rows=[]
 for m in (shift(today,-1),shift(today,0),shift(today,1)):
  rows+=checked_seed(m.strftime('%Y-%m'))
 monthly=ROOT/'cache'/'seasonal_monthly.json'
 try:
  feed=load_feed(monthly)
  if today.strftime('%Y-%m') in feed['months']:rows+=feed['records']
 except (OSError,ValueError,KeyError,TypeError):pass
 # Ignore expired items and never use last year's dates as current.
 selected={}
 for e in rows:
  try:
   u=urlsplit(e['url'])
   if e['pref'] not in PREFS or u.scheme!='https' or not u.hostname or u.username or u.password or u.port not in (None,443):continue
   if not isinstance(e.get('title'),str) or not e['title'].strip():continue
   if not isinstance(e.get('area'),str):continue
   a,b=date.fromisoformat(e['start']),date.fromisoformat(e['end']);n=(b-a).days+1
   if a>today+timedelta(days=14) or b<today or not 1<=n<=31:continue
   k=(e['pref'],e['title'],e['start'])
   if k not in selected or e.get('basis')=='reviewed':
    selected[k]=dict(e,stamp=str(today),calendar=True,status='日程公表',seasonal_db=True,duration=n,source=e.get('source','公式情報'))
  except (ValueError,TypeError,KeyError):continue
 return sorted(selected.values(),key=lambda e:(0 if e['duration']<=3 else 1 if e['duration']<=6 else 2,e['start'],e.get('basis')!='reviewed',e['title']))[:limit]

if __name__=='__main__':
 import argparse
 p=argparse.ArgumentParser();p.add_argument('--validate',type=Path,required=True);a=p.parse_args()
 try:
  f=load_feed(a.validate);print('SEASONAL feed validated',len(f['records']))
 except (OSError,ValueError,KeyError,TypeError) as e:
  p.exit(1,'Invalid monthly feed: '+str(e)+'\n')
