import argparse, json, os, re, sys, html, math, time, unicodedata, urllib.request, urllib.parse, xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
from pathlib import Path
from email.utils import parsedate_to_datetime
from PIL import Image, ImageDraw, ImageFont
BASE=Path(__file__).resolve().parent
SCREENS=Path(os.environ.get('KINDLE_OUTPUT_DIR',str(BASE/'daily_complete'/'screens')))
JST=timezone(timedelta(hours=9))
CFG=json.loads((BASE/'config.json').read_text(encoding='utf-8'))
W,H=758,1024
FONT_OPTIONS=[(os.environ.get('KINDLE_FONT',''),0),('C:/Windows/Fonts/meiryo.ttc',0),('C:/Windows/Fonts/YuGothM.ttc',0),('C:/Windows/Fonts/msgothic.ttc',0),('/System/Library/Fonts/ヒラギノ角ゴシック W3.ttc',0),('/System/Library/Fonts/Hiragino Sans GB.ttc',0),('/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc',0)]
FONT=next(((p,i) for p,i in FONT_OPTIONS if p and Path(p).is_file()),None)
if not FONT: raise SystemExit('Japanese font not found. Set KINDLE_FONT to a Japanese font path.')
def f(size): return ImageFont.truetype(FONT[0],size,index=FONT[1])
def fetch(url):
 req=urllib.request.Request(url,headers={'User-Agent':'KindleDailyPersonal/0.7 (personal dashboard)','Accept':'*/*'})
 with urllib.request.urlopen(req,timeout=25) as r:
  data=r.read(4_000_001)
  if len(data)>4_000_000: raise ValueError('Response too large')
  return data

def wrap(d,text,size,width,maxlines):
 lines=[]; line=''; font=f(size)
 for ch in text:
  if d.textlength(line+ch,font=font)>width and line:
   lines.append(line); line=ch
  else: line+=ch
 if line: lines.append(line)
 if len(lines)>maxlines:
  lines=lines[:maxlines]; last=lines[-1];
  while last and d.textlength(last+'…',font=font)>width:last=last[:-1]
  lines[-1]=last+'…'
 return lines

def txt(d,x,y,s,size,fill=0,anchor='lt'):
 d.text((x,y),s,font=f(size),fill=fill,anchor=anchor)
def canvas(title,now):
 im=Image.new('L',(W,H),255); d=ImageDraw.Draw(im)
 day='月火水木金土日'[now.weekday()]
 txt(d,36,32,f'{now.month}月{now.day}日（{day}）',32); txt(d,722,34,title,24,anchor='rt')
 d.line((36,86,722,86),fill=100,width=2)
 return im,d

def save(im,name):
 SCREENS.mkdir(parents=True,exist_ok=True); p=SCREENS/name; tmp=p.with_suffix('.tmp')
 im.point(lambda v: round(v/17)*17).save(tmp,format='PNG'); os.replace(tmp,p)
def footer(d,source,now,demo=False):
 d.line((36,954,722,954),fill=150,width=1)
 txt(d,36,972,('テスト値 / ' if demo else '')+source,21,fill=70)
 txt(d,722,972,now.strftime('%H:%M')+' 更新',21,fill=70,anchor='rt')

def weather_data(now):
 q={'latitude':CFG['latitude'],'longitude':CFG['longitude'],'timezone':'Asia/Tokyo','forecast_days':3,'hourly':'precipitation_probability,temperature_2m,weather_code,wind_speed_10m','daily':'temperature_2m_max,temperature_2m_min,weather_code,precipitation_probability_max'}

 url='https://api.open-meteo.com/v1/forecast?'+urllib.parse.urlencode(q)
 return json.loads(fetch(url))
def weather_values(data,now):
 daily=data['daily']; date=now.date().isoformat(); idx=daily['time'].index(date)
 h=data['hourly']; rows=[i for i,t in enumerate(h['time']) if t[:10]==date and int(t[11:13]) in CFG['commute_hours']]
 vals=[h['temperature_2m'][i] for i in rows if h['temperature_2m'][i] is not None]; probs=[h['precipitation_probability'][i] for i in rows if h['precipitation_probability'][i] is not None]
 if not vals or not probs: raise ValueError('Commute forecast missing')
 hi=daily['temperature_2m_max'][idx]; lo=daily['temperature_2m_min'][idx]; code=daily['weather_code'][idx]; pop=daily['precipitation_probability_max'][idx]
 if any(v is None or not math.isfinite(v) for v in (hi,lo,code,pop,*vals,*probs)): raise ValueError('Invalid weather data')
 t=min(vals); level=sum(t>=x for x in (0,5,10,15,20,25,30)); rain=max(probs)>=CFG['umbrella_threshold'];
 return hi,lo,code,pop,t,level,rain
OUTFITS=['厚手ダウン＋手袋','ダウン＋マフラー','冬用コート＋マフラー','コート＋ニット','ジャケット','長袖ブラウス','半袖シャツ','涼しい夏服']
def weather_label(c):
 if c==0:return '晴れ'
 if c in (1,2):return '晴れ・曇り'
 if c==3:return '曇り'
 if c in (45,48):return '霧'
 if c in (71,73,75,77,85,86):return '雪'
 if c in (95,96,99):return '雷雨'
 if c in (51,53,55,56,57,61,63,65,66,67,80,81,82):return '雨'
 return '天気不明'

def weather_icon(d,x,y,code):
 # Vector icons, black on white, 64x64. No emoji font dependency.
 def ln(points,w=4):d.line([(x+i,y+j) for i,j in points],fill=0,width=w,joint='curve')
 def ell(box,fill=255,w=4):d.ellipse(tuple(v+(x if i%2==0 else y) for i,v in enumerate(box)),fill=fill,outline=0,width=w)
 def sun(cx=32,cy=32,r=13):
  ell((cx-r,cy-r,cx+r,cy+r),255,4)
  for i in range(8):
   ang=i*math.pi/4;ln([(round(cx+(r+5)*math.cos(ang)),round(cy+(r+5)*math.sin(ang))),(round(cx+(r+12)*math.cos(ang)),round(cy+(r+12)*math.sin(ang)))],3)
 def cloud(dy=0,dx=0):
  # Draw one silhouette; overlapping white shapes remove internal seams.
  def box(t):return tuple(v+(x+dx if i%2==0 else y+dy) for i,v in enumerate(t))
  for t in [(6,19,34,47),(19,7,49,43),(36,19,60,47)]:d.ellipse(box(t),fill=0)
  d.rectangle(box((19,27,48,46)),fill=0)
  for t in [(10,23,30,43),(23,11,45,39),(40,23,56,43)]:d.ellipse(box(t),fill=255)
  d.rectangle(box((19,27,48,42)),fill=255)
 if code==0:sun()
 elif code in (1,2):sun(22,21,9);cloud(12,0)
 elif code==3:cloud(7)
 elif code in (45,48):
  for j in (19,31,43):ln([(9,j),(55,j)],4)
 elif code in (51,53,55,56,57,61,63,65,66,67,80,81,82):
  cloud(-3)
  for i in (20,34,48):ln([(i,49),(i-5,59)],4)
 elif code in (71,73,75,77,85,86):
  cloud(-3)
  for i in (18,34,50):
   for k in range(3):
    a=k*math.pi/3;ln([(round(i-5*math.cos(a)),round(54-5*math.sin(a))),(round(i+5*math.cos(a)),round(54+5*math.sin(a)))],2)
 elif code in (95,96,97,99):cloud(-3);ln([(35,40),(25,53),(36,53),(28,64)],4)
 else:ln([(21,32),(43,32)])

def hourly_forecast(data,now):
 h=data['hourly']; indices={t:i for i,t in enumerate(h['time'])};out=[]
 for hour in (7,12,15,18):
  i=indices.get(now.date().isoformat()+f'T{hour:02d}:00')
  def get(k):
   a=h.get(k,[]);return a[i] if i is not None and i<len(a) else None
  out.append((hour,get('weather_code'),get('temperature_2m')))
 return out

def outfit_path(level,rain):
 name=f'{level}_{int(rain)}.png'
 for p in (BASE/'assets'/'outfits'/name,BASE/name):
  if p.is_file():
   print('WEATHER outfit',p.relative_to(BASE),flush=True)
   return p
 raise FileNotFoundError('Weather outfit not found: '+name+' (assets/outfits/ or repository root)')

# A daily outfit is chosen for the coldest outdoor period, with separate
# removable-layer / wind-resistant variants for changing conditions.
LAYER_OUTFITS=['ダウン＋重ね着','ダウン＋薄手ニット','コート＋脱げるニット','コート＋ニット','ジャケット＋カーディガン','ブラウス＋カーディガン','半袖＋薄手の羽織り','夏服＋薄手の羽織り']
WIND_OUTFITS=['防風ダウン＋手袋','防風ダウン＋マフラー','防風コート＋手袋','防風コート＋ニット','防風ジャケット','薄手の防風上着','半袖＋軽い上着','夏服＋軽い上着']
RAIN_CODES={51,53,55,56,57,61,63,65,66,67,80,81,82,95,96,99}
SNOW_CODES={71,73,75,77,85,86}
def valid_number(x):return isinstance(x,(int,float)) and math.isfinite(x)
def day_rows(data,day):
 h=data['hourly']; out={}
 for i,ts in enumerate(h['time']):
  if ts[:10]!=day.isoformat():continue
  out[int(ts[11:13])]={k:(h[k][i] if k in h and i<len(h[k]) else None) for k in ('temperature_2m','precipitation_probability','weather_code','wind_speed_10m')}
 return out

def display_period(now):
 # JST: before 05:00 still the early-hours forecast for the current date.
 if now.hour<5:return now.date(),'night'
 if now.hour<12:return now.date(),'morning'
 if now.hour<18:return now.date(),'noon'
 return now.date()+timedelta(days=1),'night'

MODES=('morning','noon','night')
FORECAST_SLOTS={'morning':(6,9,12,15,18,21),'noon':(12,15,18,21,23),'night':(0,3,6,9,12,15,18,21)}
def mode_name(day_offset,mode):return f'weather_d{day_offset}_{mode}.png'
def clothing_plan(data,now,mode='morning'):
 rows=day_rows(data,now.date())
 outdoor=range(12,24) if mode=='noon' else range(6,24)
 def values(hours,k):return [rows[h][k] for h in hours if h in outdoor and h in rows and valid_number(rows[h][k])]
 def mn(hours):
  v=values(hours,'temperature_2m');return min(v) if v else None
 def mx(hours):
  v=values(hours,'temperature_2m');return max(v) if v else None
 morning=mn(range(6,11));noon=mx(range(11,17));evening=mn(range(17,24))
 temps=values(outdoor,'temperature_2m');probs=values(outdoor,'precipitation_probability')
 if len(temps)!=len(outdoor) or len(probs)!=len(outdoor):raise ValueError('Incomplete forecast in clothing window')
 cold=min(temps);level=sum(cold>=x for x in (0,5,10,15,20,25,30));wind=max(values(outdoor,'wind_speed_10m') or [0])
 rain_hours=[h for h in outdoor if h in rows and (rows[h]['weather_code'] in RAIN_CODES or (valid_number(rows[h]['precipitation_probability']) and rows[h]['precipitation_probability']>=CFG['umbrella_threshold'] and rows[h]['weather_code'] not in SNOW_CODES))]
 snow=any(rows[h]['weather_code'] in SNOW_CODES for h in outdoor if h in rows);rain=bool(rain_hours)
 swing=max(temps)-min(temps);early=morning if morning is not None else noon
 if wind>=30 or snow:variant='wind'
 elif swing>=6:variant='layer'
 elif early is not None and evening is not None and early-evening>=5:variant='layer'
 else:variant='base'
 title={'base':OUTFITS,'layer':LAYER_OUTFITS,'wind':WIND_OUTFITS}[variant][level]
 return dict(level=level,rain=rain,snow=snow,variant=variant,title=title,morning=morning,noon=noon,evening=evening,wind=wind,swing=swing,cold=cold,rain_hours=rain_hours,rows=rows,mode=mode)

def advice(plan):
 p=plan; m,n,e=p['morning'],p['noon'],p['evening']; cold=p['cold']; wind=p['wind']; hours=p['rain_hours']
 # Priority order avoids contradictory recommendations. Two short lines max.
 weather=[]; comfort=[]
 if p['snow']:weather.append('雪やみぞれに備え、滑りにくい靴を。')
 elif wind>=45 and p['rain']:weather.append('風雨が強め。傘より雨具で対策を。')
 elif p['variant']=='wind' and p['rain']:weather.append('雨と風に備えて傘と防風の上着を。')
 elif hours:
  if len(hours)>=9:weather.append('雨が長引きそう。傘と濡れ対策を。')
  elif max(hours)<12:weather.append('午前中の雨に備えて傘を。')
  elif min(hours)>=17:weather.append('帰宅時に雨の予報。折り畳み傘を。')
  elif min(hours)>=12:weather.append('午後からの雨に備えて傘を。')
  elif max(hours)>=17:weather.append('朝も帰りも傘があると安心。')
  else:weather.append(f'{min(hours)}時以降は雨に備えて傘を。')
 elif p['rain']:weather.append('降水確率が高め。傘を用意。')
 if wind>=45 and not p['rain'] and not p['snow']:weather.insert(0,'強い風に注意。防風性の高い服を。')
 elif wind>=30:weather.append('風が強め。風を通しにくい上着を。')
 elif wind>=20 and cold<15:comfort.append('風で冷えやすいので首元を守って。')
 if m is not None and e is not None and m-e>=5:comfort.append('帰りは朝より冷えそう。上着を忘れず。')
 if m is not None and n is not None and n-m>=8:comfort.append('朝は寒く、昼は暖かい。脱ぎ着で調整。')
 elif n is not None and e is not None and n-e>=8:comfort.append('昼と帰宅時の寒暖差に備えて。')
 elif p['swing']>=6:comfort.append('朝昼晩の寒暖差は重ね着で調整。')
 if n is not None and n>=35:comfort.insert(0,'昼は厳しい暑さ。涼しい服と水分を。')
 elif cold<0:comfort.append('氷点下の予報。手袋と首元の防寒を。')
 elif cold<5:comfort.append('朝夕はかなり冷えるので厚手の上着を。')
 elif cold<10:comfort.append('朝夕は冷えます。首元を暖かく。')
 elif cold<15:comfort.append('上着とニットで冷え込みに備えて。')
 elif cold<20:comfort.append('羽織りものがあると朝夕も快適。')
 elif cold<25:comfort.append('軽い長袖で、室内の冷房にも対応。')
 elif cold<30:comfort.append('通気性のよい素材で快適に。')
 else:comfort.append('暑さ対策に薄手の服と水分を。')
 if p.get('mode')=='noon':
  comfort=[c.replace('朝夕','午後〜夜').replace('朝も','午後も').replace('朝昼晩','昼夜') for c in comfort]
 if not weather and p['swing']<4:comfort.append('気温の変化は小さめ。服装を保ちやすい日。')
 if not weather and p['swing']>=4 and len(comfort)<2:comfort.append('日中に合わせて袖や上着を調整。')
 return (weather[:1]+comfort[:1]) if weather and comfort else (weather+comfort)[:2]

_MANGA_ATLAS=None
_OUTDOOR_ATLAS=None
OUTDOOR_LABELS=['防寒パーカ＋ネックゲイター','ダウンジャケット','防寒シェル＋ネックゲイター','シェル＋フリース','ソフトシェル','長袖アウトドアシャツ','半袖アウトドアシャツ','速乾Tシャツ']
TOWN_LABELS=['厚手ダウン＋手袋','ダウン＋マフラー','冬用コート＋マフラー','コート＋ニット','ジャケット','長袖ブラウス','半袖シャツ','涼しい夏服']

def visual_selection(plan,style='town'):
 level=plan['level']; rain=int(plan['rain']); variant=plan['variant']
 # Both styles have the same 8x2x3 decision matrix. When a cold wind or a large
 # temperature swing calls for more coverage, reuse a warmer drawing if appropriate.
 visual_level=level
 if variant=='wind' and level in (5,6,7):visual_level=level-1
 if variant=='layer' and level in (5,6):visual_level=level-1
 if style=='outdoor':
  return visual_level*2+rain, OUTDOOR_LABELS[visual_level]
 sheet=0 if variant=='base' else 1
 return sheet*16+visual_level*2+rain,TOWN_LABELS[visual_level]

def outfit_image(plan,style='town'):
 global _MANGA_ATLAS,_OUTDOOR_ATLAS
 if style=='outdoor':
  if _OUTDOOR_ATLAS is None:
   path=next((p for p in (BASE/'outfits_outdoor_v24.png',BASE/'assets'/'outfits_outdoor_v24.png') if p.is_file()),None)
   if path is None:raise FileNotFoundError('Upload outfits_outdoor_v24.png beside update.py')
   with Image.open(path) as im:_OUTDOOR_ATLAS=im.convert('L')
   if _OUTDOOR_ATLAS.size!=(2800,1260):raise ValueError('Invalid outdoor atlas dimensions')
  atlas=_OUTDOOR_ATLAS
 else:
  if _MANGA_ATLAS is None:
   path=next((p for p in (BASE/'outfits_manga_v18.png',BASE/'assets'/'outfits_manga_v18.png') if p.is_file()),None)
   if path is None:raise FileNotFoundError('Upload outfits_manga_v18.png beside update.py')
   with Image.open(path) as im:_MANGA_ATLAS=im.convert('L')
   if _MANGA_ATLAS.size!=(2800,2520):raise ValueError('Invalid manga atlas dimensions')
  atlas=_MANGA_ATLAS
 idx,label=visual_selection(plan,style)
 x,y=(idx%8)*350,(idx//8)*630
 print('WEATHER manga outfit',style,plan['level'],int(plan['rain']),plan['variant'],'tile',idx,flush=True)
 return atlas.crop((x,y,x+350,y+630))

def fit_text(d,x,y,text,size,width,fill=0,anchor='lt',minimum=19):
 while size>minimum and d.textlength(text,font=f(size))>width:size-=1
 txt(d,x,y,text,size,fill,anchor)

def draw_outfit(im,plan,style,top,height):
 from PIL import ImageOps
 d=ImageDraw.Draw(im); tile=outfit_image(plan,style)
 # Remove unused white space around each source cell, but preserve its aspect ratio.
 bbox=tile.point(lambda v:255 if v<210 else 0).getbbox()
 if bbox:
  x0,y0,x1,y1=bbox;tile=tile.crop((max(0,x0-3),max(0,y0-3),min(tile.width,x1+3),min(tile.height,y1+3)))
 tile=ImageOps.contain(tile,(335,height-36),Image.Resampling.LANCZOS)
 im.paste(tile,(547-tile.width//2,top+(height-36-tile.height)//2))
 d=ImageDraw.Draw(im);label=visual_selection(plan,style)[1]
 fit_text(d,547,top+height-25,label,25,340,anchor='mt')

def tomorrow_values(data,now):
 day=(now.date()+timedelta(days=1)).isoformat(); d=data['daily']
 try:
  i=d['time'].index(day); a=tuple(d[k][i] for k in ('weather_code','temperature_2m_max','temperature_2m_min','precipitation_probability_max'))
  return a if all(valid_number(x) for x in a) else None
 except (KeyError,ValueError,IndexError,TypeError):return None

def render_weather(data,now,demo=False,obtained=None,*,target=None,mode=None,name='01_weather.png',header_date=None):
 if target is None or mode is None:target,mode=display_period(now)
 target_dt=now.replace(year=target.year,month=target.month,day=target.day)
 hi,lo,code,pop,*_=weather_values(data,target_dt);plan=clothing_plan(data,target_dt,mode)
 # Reserve exactly the original 180x72 clock slot at x310, y8.
 im=Image.new('L',(W,H),255);d=ImageDraw.Draw(im)
 header_date=header_date or (now.date() if mode=='night' and target==now.date()+timedelta(days=1) else target)
 weekday='月火水木金土日'[header_date.weekday()]
 fit_text(d,36,32,f'{header_date.month}月{header_date.day}日({weekday})',31,260,minimum=22)
 fit_text(d,722,32,CFG['location'],31,220,anchor='rt',minimum=22)
 d.line((36,86,722,86),fill=100,width=2)
 if mode=='noon':
  temps=[plan['rows'][h]['temperature_2m'] for h in range(12,24) if h in plan['rows'] and valid_number(plan['rows'][h]['temperature_2m'])]
  if not temps:raise ValueError('Afternoon forecast missing')
  hi,lo=max(temps),min(temps)
 if mode=='night':
  txt(d,36,113,f'最高 {hi:.0f}°  最低 {lo:.0f}°',32)
 else:
  txt(d,36,113,f'最高 {hi:.0f}°  最低 {lo:.0f}°',32)
 slots=FORECAST_SLOTS[mode];step=77 if mode=='night' else 86
 start_y=168 if mode=='night' else 174
 for j,hour in enumerate(slots):
  y=start_y+j*step;row=plan['rows'].get(hour,{})
  temp=row.get('temperature_2m');wcode=row.get('weather_code');pr=row.get('precipitation_probability')
  if mode=='night':
   if j==0:txt(d,36,y+12,f'{target.month}/{target.day}',22,45)
   txt(d,147,y+12,f'{hour}時',26,45,anchor='rt')
   icon_x=160
  else:
   txt(d,36,y+12,f'{hour}時',27,45)
   icon_x=112
  icon=Image.new('L',(70,70),255);weather_icon(ImageDraw.Draw(icon),3,3,wcode)
  im.paste(icon.resize((45,45),Image.Resampling.LANCZOS),(icon_x,y));d=ImageDraw.Draw(im)
  txt(d,257,y+7,f'{temp:.0f}°' if valid_number(temp) else '—',35,anchor='rt')
  txt(d,350,y+15,f'{pr:.0f}%' if valid_number(pr) else '—',24,65,anchor='rt')
  d.line((36,y+step-3,350,y+step-3),fill=190,width=1)
 if mode!='night':
  t=tomorrow_values(data,target_dt);y=174+len(slots)*step+5
  nextday=target+timedelta(days=1)
  txt(d,36,y+12,f'{nextday.month}/{nextday.day}',24)
  if t:
   c,th,tl,tp=t;icon=Image.new('L',(70,70),255);weather_icon(ImageDraw.Draw(icon),3,3,c)
   im.paste(icon.resize((37,37),Image.Resampling.LANCZOS),(109,y));d=ImageDraw.Draw(im)
   txt(d,350,y+13,f'{th:.0f}°/{tl:.0f}°  {tp:.0f}%',24,anchor='rt')
  else:txt(d,350,y+13,'予報未取得',25,65,anchor='rt')
  d.line((36,y+49,350,y+49),fill=170,width=1)
 # Two fashion options, each with a short label and independently selected art.
 if mode=='night':
  txt(d,547,109,f'{target.month}/{target.day}',30,anchor='mt')
  draw_outfit(im,plan,'town',145,292)
 else:draw_outfit(im,plan,'town',108,329)
 draw_outfit(im,plan,'outdoor',449,329)
 d=ImageDraw.Draw(im)
 d.line((36,797,722,797),fill=100,width=2)
 for j,comment in enumerate(advice(plan)):
  fit_text(d,36,832+j*48,comment,30,686,minimum=22)
 footer(d,'Open-Meteo / 前回予報' if obtained else 'Open-Meteo',obtained or now,demo)
 # Include update date so the forecast date and generation date are unambiguous.
 d.rectangle((505,961,723,1023),fill=255)
 txt(d,722,972,(obtained or now).strftime('%m/%d %H:%M')+' 更新',21,70,anchor='rt')
 save(im,name)

def render_weather_set(data,now,demo=False,obtained=None):
 # Prepare all three modes for both dates, so Kindle can choose on its own clock.
 for offset in (0,1):
  target=now.date()+timedelta(days=offset)
  for mode in MODES:
   render_weather(data,now,demo,obtained,target=target,mode=mode,name=mode_name(offset,mode))
 # The next-day night image is used before midnight. A separate image
 # has the same forecast but the new current date for 00:00–04:59.
 nextday=now.date()+timedelta(days=1)
 render_weather(data,now,demo,obtained,target=nextday,mode='night',name='weather_d1_early.png',header_date=nextday)
 target,mode=display_period(now)
 import shutil
 shutil.copyfile(SCREENS/mode_name((target-now.date()).days,mode),SCREENS/'01_weather.png')
 (SCREENS/'weather_date.txt').write_text(now.date().isoformat()+'\n'+(now.date()+timedelta(days=1)).isoformat()+'\n',encoding='ascii')
 print('WEATHER modes 7/7',now.date(),flush=True)

def live_weather(now):
 # Never publish synthetic weather. Keep the last successful same-day forecast for 6 hours.
 cache=BASE/'cache'/'weather_v14.json'; cache.parent.mkdir(parents=True,exist_ok=True)
 last_error=None
 for attempt in range(3):
  try:
   data=weather_data(now)
   weather_values(data,now)
   render_weather_set(data,now)
   tmp=cache.with_suffix('.tmp');tmp.write_text(json.dumps({'obtained':now.isoformat(),'data':data}),encoding='utf-8');os.replace(tmp,cache)
   print('WEATHER fresh',flush=True);return
  except Exception as e:
   last_error=e;print('WEATHER attempt',attempt+1,type(e).__name__,str(e),flush=True)
   if attempt<2:time.sleep(2*(attempt+1))
 try:
  saved=json.loads(cache.read_text(encoding='utf-8')); obtained=datetime.fromisoformat(saved['obtained']).astimezone(JST)
  age=(now-obtained).total_seconds()
  if obtained.date()!=now.date() or not 0<=age<=21600:raise ValueError('Cached forecast expired')
  render_weather_set(saved['data'],now,obtained=obtained);print('WEATHER cached',obtained.isoformat(),flush=True);return
 except Exception as e:print('WEATHER cache unavailable',repr(e),flush=True)
 raise RuntimeError('Weather unavailable after retries: '+repr(last_error))

def clean(s):return re.sub(r'\s+',' ',html.unescape(re.sub(r'<[^>]+>',' ',s or ''))).strip()
def news_items(raw,now):
 root=ET.fromstring(raw); out=[]; seen=[]
 for item in root.findall('.//item'):
  title=clean(item.findtext('title')); desc=clean(item.findtext('description')); link=clean(item.findtext('link'))
  try: date=parsedate_to_datetime(item.findtext('pubDate')); date=date.replace(tzinfo=JST) if date.tzinfo is None else date; age=now-date
  except Exception: continue
  if not title or age>timedelta(hours=24) or age<timedelta(minutes=-15):continue
  key=re.sub(r'[^\w]','',unicodedata.normalize('NFKC',title)); pairs=set(zip(key,key[1:]))
  if not key or any(link and link==l or key==k or (pairs and len(pairs&p)/len(pairs|p)>=.7) for l,k,p in seen):continue
  seen.append((link,key,pairs));out.append((title,'',date,link))
  if len(out)==3:break
 return out

def render_news(items,now,demo=False):
 if not items:raise ValueError('No valid news within 24 hours')
 import photos
 im,d=canvas('主要ニュース',now)
 rows=[dict(title=item[0],url=item[3] if len(item)>3 else '',source='NHK NEWS') for item in items]
 images=photos.prepare(rows,demo=demo)
 for i,item in enumerate(items):
  title,desc,date=item[:3]; y=130+i*267
  txt(d,36,y,f'0{i+1}',29,80);txt(d,512,y,date.astimezone(JST).strftime('%H:%M'),24,80,anchor='rt')
  # 170x130 thumbnail at right; no arbitrary or unrelated photo substituted.
  ph=images[i]; width=490 if ph else 684
  for j,l in enumerate(wrap(d,title,34,width,3)):txt(d,36,y+46+j*43,l,34)
  photos.draw(im,d,ph,542,y+36,180,135, f)
  d.line((36,y+234,722,y+234),fill=180,width=1)
 if len(items)<3:txt(d,36,920,f'取得できた記事：{len(items)}件',22,70)
 footer(d,'NHK NEWS / RSS',now,demo);save(im,'06_news.png')

def error_screen(name,label,now):
 im,d=canvas('',now);txt(d,36,125,label,46);txt(d,379,370,'情報を取得できません',43,anchor='mm');txt(d,379,460,'クラウドの更新状況を確認',31,anchor='mm');footer(d,'取得失敗',now);save(im,name)

def fake_weather(now,temp=8,pop=80):
 dates=[(now.date()+timedelta(days=i)).isoformat() for i in range(3)]
 daily={'time':dates,'temperature_2m_max':[temp+5,temp+7,temp+6],'temperature_2m_min':[temp-3,temp-2,temp-1],'weather_code':[61 if pop>=40 else 0,2,3],'precipitation_probability_max':[pop,20,10]}
 temps=[temp+4 if 11<=i<=15 else temp for i in range(24)]*3
 return {'daily':daily,'hourly':{'time':[d+f'T{i:02d}:00' for d in dates for i in range(24)],'apparent_temperature':temps,'precipitation_probability':[pop]*24+[20]*24+[10]*24,'temperature_2m':[t+1 for t in temps],'weather_code':[61 if pop>=40 else 0]*24+[2]*24+[3]*24,'wind_speed_10m':[10]*72}}

def main():
 parser=argparse.ArgumentParser();parser.add_argument('--demo',action='store_true');a=parser.parse_args();now=datetime.now(JST);failed=0
 for name,label,func in [('01_weather.png','天気',lambda:render_weather_set(fake_weather(now),now,True) if a.demo else live_weather(now)),('06_news.png','主要ニュース',lambda:render_news([(f'表示確認用の見出し {i}', '',now) for i in range(1,4)] if a.demo else news_items(fetch(CFG['news_rss']),now),now,a.demo))]:
  try:func();print('OK:',name)
  except Exception as e:
   failed+=1;print('ERROR:',name,repr(e));error_screen(name,label,now)
 import contents, photos
 contents.run(now,a.demo)
 photos.write_credits(SCREENS/'photo_credits.json')
 (SCREENS/'ready').write_text(now.isoformat(),encoding='utf-8')
 return failed
if __name__=='__main__':sys.exit(main())
