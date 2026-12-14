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
  lines=lines[:maxlines]; lines[-1]=lines[-1][:-1]+'…'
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
 q={'latitude':CFG['latitude'],'longitude':CFG['longitude'],'timezone':'Asia/Tokyo','forecast_days':1,'hourly':'apparent_temperature,precipitation_probability,temperature_2m,weather_code','daily':'temperature_2m_max,temperature_2m_min,weather_code,precipitation_probability_max'}

 url='https://api.open-meteo.com/v1/forecast?'+urllib.parse.urlencode(q)
 return json.loads(fetch(url))
def weather_values(data,now):
 daily=data['daily']; date=now.date().isoformat(); idx=daily['time'].index(date)
 h=data['hourly']; rows=[i for i,t in enumerate(h['time']) if t[:10]==date and int(t[11:13]) in CFG['commute_hours']]
 vals=[h['apparent_temperature'][i] for i in rows if h['apparent_temperature'][i] is not None]; probs=[h['precipitation_probability'][i] for i in rows if h['precipitation_probability'][i] is not None]
 if not vals or not probs: raise ValueError('Commute forecast missing')
 hi=daily['temperature_2m_max'][idx]; lo=daily['temperature_2m_min'][idx]; code=daily['weather_code'][idx]; pop=daily['precipitation_probability_max'][idx]
 if any(v is None or not math.isfinite(v) for v in (hi,lo,code,pop,*vals,*probs)): raise ValueError('Invalid weather data')
 t=min(vals); level=sum(t>=x for x in (0,5,10,15,20,25,30)); rain=max(probs)>=CFG['umbrella_threshold'];
 return hi,lo,code,pop,t,level,rain
OUTFITS=['厚手ダウン＋手袋','ダウン＋マフラー','冬用コート','コート＋ニット','ジャケット','長袖ブラウス','半袖ブラウス','涼しい夏服']
def weather_label(c):
 if c==0:return '晴れ'
 if c in (1,2):return '晴れ・曇り'
 if c==3:return '曇り'
 if c in (45,48):return '霧'
 if c in (71,73,75,77,85,86):return '雪'
 if c in (95,96,99):return '雷雨'
 if c in (51,53,55,56,57,61,63,65,66,67,80,81,82):return '雨'
 return '天気不明'

def woman(level,rain):
 if rain and level == 2:
  return Image.open(BASE/'assets'/'winter_rain.png').convert('L')
 # Original simple fashion illustration, not a generated photograph. Drawn on a fixed canvas.
 im=Image.new('L',(350,630),255); d=ImageDraw.Draw(im); edge=34
 def poly(p,fill): d.polygon(p,fill=fill,outline=edge,width=3)
 def line(p,fill=edge,w=3):d.line(p,fill=fill,width=w,joint='curve')
 # umbrella behind person
 if rain:
  d.pieslice((8,4,342,206),180,360,fill=225,outline=edge,width=3)
  line([(10,105),(340,105)]); line([(174,14),(174,105)],105,2); line([(174,14),(94,105)],105,2);line([(174,14),(255,105)],105,2)
  line([(174,8),(174,0)],edge,3);line([(174,105),(174,332)],edge,4);d.arc((154,310,194,354),0,180,fill=edge,width=3)
 # legs and shoes
 poly([(130,371),(171,371),(165,560),(144,584),(128,575)],225)
 poly([(172,371),(216,371),(222,575),(200,584),(187,563)],225)
 poly([(128,565),(148,572),(165,588),(163,599),(110,599),(108,590)],55)
 poly([(200,572),(222,565),(242,589),(240,599),(191,599),(190,589)],55)
 # hair and face
 d.ellipse((117,109,224,231),fill=50,outline=edge,width=3)
 d.rounded_rectangle((130,145,211,231),radius=35,fill=247,outline=edge,width=2)
 poly([(122,163),(133,130),(174,117),(213,134),(220,159),(192,151),(168,138),(148,162)],60)
 d.ellipse((149,171,155,178),fill=edge);d.ellipse((188,171,194,178),fill=edge)
 line([(174,176),(171,189),(176,190)],100,2);d.arc((158,191,189,210),10,170,fill=80,width=2)
 poly([(155,218),(188,218),(190,246),(152,246)],245)
 # silhouette: seasonal top, skirt/trousers
 poly([(129,345),(217,345),(220,386),(208,511),(177,511),(170,395),(163,511),(131,511),(119,386)],95 if level<5 else 130)
 hem=[479,447,457,425,350,349,345,340][level]; color=[105,145,172,202,105,240,233,215][level]
 shoulder=106 if level<4 else 120; other=238 if level<4 else 224
 poly([(153,235),(shoulder,247),(shoulder-12,270),(123,328),(114,hem),(229,hem),(219,328),(other+12,270),(other,247),(188,235),(172,253)],color)
 # sleeves (rain arm bends toward umbrella)
 end=367 if level<6 else 292
 poly([(shoulder,247),(shoulder-21,259),(83,end),(104,end+7),(128,281)],color)
 d.rounded_rectangle((83,end,105,end+25),radius=8,fill=245,outline=edge,width=2)
 if rain:
  poly([(other,247),(other+20,265),(226,328),(204,331),(174,297),(190,279),(210,301)],color)
  d.ellipse((163,279,190,305),fill=245,outline=edge,width=2)
 else:
  poly([(other,247),(other+21,263),(260,end),(239,end+7),(216,281)],color)
  d.rounded_rectangle((239,end,261,end+25),radius=8,fill=245,outline=edge,width=2)
 if level<=4:
  poly([(153,237),(138,253),(161,296),(172,272)],235)
  poly([(188,237),(203,253),(183,296),(172,272)],235)
  line([(172,272),(172,hem)],80,2)
  for y in range(310,hem-10,35):d.ellipse((180,y,186,y+6),fill=edge)
 if level<=1:
  for y in range(310,hem-8,31):line([(125,y),(219,y)],100,2)
 if level<=2:
  d.rounded_rectangle((140,229,204,260),radius=10,fill=170,outline=edge,width=3)
  poly([(155,248),(177,248),(169,327),(146,328)],170)
 if level==0:
  d.ellipse((82,end,107,end+27),fill=70,outline=edge,width=2)
  if not rain:d.ellipse((237,end,264,end+27),fill=70,outline=edge,width=2)
 # bag
 line([(224,273),(273,351),(247,377)],55,5);poly([(235,350),(283,350),(287,419),(232,419)],85)
 return im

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

def render_weather(data,now,demo=False,obtained=None):
 hi,lo,code,pop,t,level,rain=weather_values(data,now)
 im,d=canvas(CFG['location'],now)
 d.text((36,124),'今日の推移',font=f(45),fill=0,anchor='lt',stroke_width=1);d.text((36,207),f'最高 {hi:.0f}°  最低 {lo:.0f}°',font=f(32),fill=0,anchor='lt',stroke_width=1)
 im.paste(Image.open(outfit_path(level,rain)).convert('L'),(372,145));d=ImageDraw.Draw(im)
 for n,(hour,wcode,temp) in enumerate(hourly_forecast(data,now)):
  y=270+n*95
  txt(d,36,y+19,f'{hour}時',30,65)
  weather_icon(d,140,y+4,wcode)
  d.text((350,y+12),f'{temp:.0f}°' if temp is not None and math.isfinite(temp) else '—',font=f(44),fill=0,anchor='rt',stroke_width=1)
  d.line((36,y+84,350,y+84),fill=170,width=1)
 d.line((36,796,722,796),fill=100,width=2)
 d.text((36,821),OUTFITS[level]+'で出勤',font=f(43),fill=0,anchor='lt',stroke_width=1)
 txt(d,36,889,'傘を持って出かけましょう' if rain else '朝夕の体感温度を基準に',30)
 footer(d,'Open-Meteo / 前回予報' if obtained else 'Open-Meteo',obtained or now,demo);save(im,'01_weather.png')

def live_weather(now):
 # Never publish synthetic weather. Keep the last successful same-day forecast for 6 hours.
 cache=BASE/'cache'/'weather_v14.json'; cache.parent.mkdir(parents=True,exist_ok=True)
 last_error=None
 for attempt in range(3):
  try:
   data=weather_data(now)
   weather_values(data,now)
   render_weather(data,now)
   tmp=cache.with_suffix('.tmp');tmp.write_text(json.dumps({'obtained':now.isoformat(),'data':data}),encoding='utf-8');os.replace(tmp,cache)
   print('WEATHER fresh',flush=True);return
  except Exception as e:
   last_error=e;print('WEATHER attempt',attempt+1,type(e).__name__,str(e),flush=True)
   if attempt<2:time.sleep(2*(attempt+1))
 try:
  saved=json.loads(cache.read_text(encoding='utf-8')); obtained=datetime.fromisoformat(saved['obtained']).astimezone(JST)
  age=(now-obtained).total_seconds()
  if obtained.date()!=now.date() or not 0<=age<=21600:raise ValueError('Cached forecast expired')
  render_weather(saved['data'],now,obtained=obtained);print('WEATHER cached',obtained.isoformat(),flush=True);return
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
  seen.append((link,key,pairs));out.append((title,'',date))
  if len(out)==3:break
 return out

def render_news(items,now,demo=False):
 if not items:raise ValueError('No valid news within 24 hours')
 im,d=canvas('主要ニュース',now)
 for i,(title,desc,date) in enumerate(items):
  y=130+i*267;txt(d,36,y,f'0{i+1}',29,80);txt(d,720,y,date.astimezone(JST).strftime('%H:%M'),24,80,anchor='rt')
  lines=wrap(d,title,38,684,3)
  for j,l in enumerate(lines):txt(d,36,y+46+j*47,l,38)
  if desc and desc!=title and len(lines)<=2:
   for j,l in enumerate(wrap(d,desc,26,684,2)):txt(d,36,y+150+j*34,l,26,65)
  d.line((36,y+234,722,y+234),fill=180,width=1)
 if len(items)<3:txt(d,36,920,f'取得できた記事：{len(items)}件',22,70)
 footer(d,'NHK NEWS / RSS',now,demo);save(im,'06_news.png')
def error_screen(name,label,now):
 im,d=canvas('',now);txt(d,36,125,label,46);txt(d,379,370,'情報を取得できません',43,anchor='mm');txt(d,379,460,'クラウドの更新状況を確認',31,anchor='mm');footer(d,'取得失敗',now);save(im,name)

def fake_weather(now,temp=8,pop=80):
 day=now.date().isoformat();return {'daily':{'time':[day],'temperature_2m_max':[temp+5],'temperature_2m_min':[temp-3],'weather_code':[61 if pop>=40 else 0],'precipitation_probability_max':[pop]},'hourly':{'time':[day+f'T{i:02d}:00' for i in range(24)],'apparent_temperature':[temp]*24,'precipitation_probability':[pop]*24,'temperature_2m':[temp]*24,'weather_code':[61 if pop>=40 else 0]*24}}
def main():
 parser=argparse.ArgumentParser();parser.add_argument('--demo',action='store_true');a=parser.parse_args();now=datetime.now(JST);failed=0
 for name,label,func in [('01_weather.png','天気',lambda:render_weather(fake_weather(now),now,True) if a.demo else live_weather(now)),('06_news.png','主要ニュース',lambda:render_news([(f'表示確認用の見出し {i}', '',now) for i in range(1,4)] if a.demo else news_items(fetch(CFG['news_rss']),now),now,a.demo))]:
  try:func();print('OK:',name)
  except Exception as e:
   failed+=1;print('ERROR:',name,repr(e));error_screen(name,label,now)
 import contents
 contents.run(now,a.demo)
 (SCREENS/'ready').write_text(now.isoformat(),encoding='utf-8')
 return failed
if __name__=='__main__':sys.exit(main())
