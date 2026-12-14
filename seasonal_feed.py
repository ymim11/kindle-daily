"""Select 1–3 day windows first, confirm dates and keep source metadata for reader photos."""
from datetime import date,datetime,timedelta
import json,re,unicodedata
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

def window_end(today):
 # Monday-based current week, plus three complete following weeks.
 return today+timedelta(days=27-today.weekday())

def title_key(title):
 return re.sub(r'[^\w]','',unicodedata.normalize('NFKC',title)).casefold()

def choose(now,limit=120):
 today=now.date(); last=window_end(today)
 rows=[]
 # Also cover a short event spanning the previous month and today.
 month=shift(today-timedelta(days=2),0)
 while month<=last:
  rows+=checked_seed(month.strftime('%Y-%m'))
  month=shift(month,1)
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
   if a>last or b<today or not 1<=n<=3:continue
   k=(e['pref'],title_key(e['title']),e['start'])
   if k not in selected or e.get('basis')=='reviewed':
    selected[k]=dict(e,stamp=str(today),calendar=True,status='日程公表',seasonal_db=True,duration=n,source=e.get('source','公式情報'))
  except (ValueError,TypeError,KeyError):continue
 ordered=sorted(selected.values(),key=lambda e:(e['start'],e.get('basis')!='reviewed',e['title']))
 if len(ordered)>limit:print('SEASON candidate cap',limit,'of',len(ordered),flush=True)
 return ordered[:limit]

if __name__=='__main__':
 import argparse
 p=argparse.ArgumentParser();p.add_argument('--validate',type=Path,required=True);a=p.parse_args()
 try:
  f=load_feed(a.validate);print('SEASONAL feed validated',len(f['records']))
 except (OSError,ValueError,KeyError,TypeError) as e:
  p.exit(1,'Invalid monthly feed: '+str(e)+'\n')
