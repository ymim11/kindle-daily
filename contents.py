"""Only seasonal event cards; legacy names are transport compatibility frames."""
import update as u
import seasonal_feed, seasonal_photo, pages

def run(now,demo):
    for name,label in [('02_local.png','今日の北摂'),('03_weekend.png','今週末どこ行く？'),('04_seasonal.png','関西の風物詩'),('05_art.png','大人のお出かけ'),('06_news.png','主要ニュース')]:
        u.error_screen(name,label,now)
    rows=seasonal_feed.choose(now,limit=120)
    print('SEASON window',now.date(),'to',seasonal_feed.window_end(now.date()),'short events candidates',len(rows),flush=True)
    if demo:
        # Explicitly synthetic URLs for local tests; not used in live mode.
        pairs=[(r,{'url':'https://example.com/test-%s.jpg'%i,'source':r['url']}) for i,r in enumerate(rows) if r.get('summary')]
    else:
        pairs,audit=seasonal_photo.prepare(rows)
        import json
        (u.SCREENS/'season_audit.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2),encoding='utf-8')
    for i,(row,ph) in enumerate(pairs,1):
        pages.render(row,now,ph,f'p04_{i:02}.png',demo)
    print('SEASON event photo+description candidates',len(pairs),'/',len(rows),flush=True)
