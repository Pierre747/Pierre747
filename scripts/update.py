"""Generate public GitHub contribution telemetry and refresh curated stars."""
import datetime as dt
import html
import json
import math
import os
from pathlib import Path
import re
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / 'assets'
TOKEN = os.environ.get('GH_TOKEN', '')
USER = os.environ.get('PROFILE_USER', 'Pierre747')
PALETTE = ['#23152f', '#67408c', '#9954d9', '#c18aff', '#f0d6ff']

def request(url, payload=None):
    headers = {'Accept': 'application/vnd.github+json', 'User-Agent': 'Violet-Mesh', 'Content-Type': 'application/json'}
    if TOKEN: headers['Authorization'] = 'Bearer ' + TOKEN
    req = urllib.request.Request(url, data=json.dumps(payload).encode() if payload else None, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as response:
        return json.load(response)

def text(x, y, value, size=10, anchor='start'):
    return f'<text x="{x}" y="{y}" font-size="{size}" text-anchor="{anchor}" fill="#c4a2e5">{html.escape(str(value))}</text>'

def echo(x, y, amount, period, hit):
    if not amount: return ''
    return f'<g opacity="0"><circle cx="{x}" cy="{y}" r="5" fill="#c084fc" opacity=".25"/><circle cx="{x}" cy="{y}" r="3" fill="none" stroke="#e8c6ff"/><circle cx="{x}" cy="{y}" r="1.8" fill="#fff0ff"/><animate attributeName="opacity" values="0;1;.25;0;0" keyTimes="0;.015;.14;.24;1" dur="{period}s" begin="{hit-period:.4f}s" repeatCount="indefinite"/></g>'

def write(name, title, total, start, end, body):
    base = '<svg xmlns="http://www.w3.org/2000/svg" width="800" height="280" viewBox="0 0 800 280" font-family="monospace"><rect x=".5" y=".5" width="799" height="279" rx="8" fill="#0b0912" stroke="#4e326c"/>'
    base += text(20,25,title,13)+text(780,25,f'{total} CONTRIBUTIONS / 196 DAYS',10,'end')
    base += '<path d="M20 38H780M20 250H780" stroke="#533075"/>'
    base += text(24,268,start.isoformat())+text(780,268,end.isoformat(),10,'end')
    (ASSETS / f'{name}.svg').write_text(base+body+'</svg>', encoding='utf-8')

MONTHS='JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC'.split()

def generate(vals, start, end):
    if len(vals) != 196: raise ValueError('Expected 196 days')
    def t(x,y,v,anchor='start'):
        return f'<text x="{x}" y="{y}" fill="#b8a3ce" font-family="monospace" font-size="10" text-anchor="{anchor}">{html.escape(str(v))}</text>'
    body='<rect width="700" height="258" fill="#0b0912"/><path d="M10 28V10H28M672 10h18v18M10 230v18h18M672 248h18v-18" stroke="#7750a3" fill="none"/>'
    body+=t(18,23,'RX / CONTRIBUTION SPECTRUM')+t(681,23,f'{start} — {end}','end')
    for i,d in enumerate('MTWTFSS'): body+=t(24,56+i*23,d)
    for i,v in enumerate(vals):
        x=47+i//7*22;y=45+i%7*23
        body+=f'<path d="M{x} {y}h17" stroke="#30213e"/>'
        if v:
            c=PALETTE[1 if v==1 else 2 if v<=3 else 3 if v<=6 else 4]
            body+=f'<path d="M{x+8} {y-4}v{5+min(v,10)}" stroke="{c}" stroke-width="{2+min(v,10)/3}" stroke-linecap="round"/><path d="M{x+3} {y+3}h10" stroke="{c}" stroke-opacity=".4"/>'+echo(x+8,y+3,v,7,(x+8-42)/620*7)
    # month labels like GitHub's calendar: on the first week column of each month
    mondays=[start+dt.timedelta(days=7*i) for i in range(28)]
    cols=[i for i in range(28) if i==0 or mondays[i].month!=mondays[i-1].month]
    if len(cols)>1 and cols[1]-cols[0]<3: cols=cols[1:]  # too close to the next label, as GitHub does
    for i in cols: body+=t(47+i*22,214,MONTHS[mondays[i].month-1])
    body+='<path d="M42 34v168" stroke="#e6c3ff" stroke-opacity=".75" stroke-width="1.4"><animateTransform attributeName="transform" type="translate" from="0 0" to="620 0" dur="7s" repeatCount="indefinite"/></path>'
    body+=t(18,240,'LOW')+''.join(f'<path d="M{58+i*19} 236h14" stroke="{c}" stroke-width="4"/>' for i,c in enumerate(PALETTE))+t(155,240,'HIGH')+t(681,240,f'{sum(vals)} CONTRIBUTIONS / 196 DAYS','end')
    (ASSETS/'spectrum-body.svg').write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 700 258">'+body+'</svg>',encoding='utf-8')

def telemetry():
    today=dt.datetime.now(dt.timezone.utc).date()
    end=today-dt.timedelta(days=today.weekday()+1)
    start=end-dt.timedelta(days=195)
    q='query($login:String!,$from:DateTime!,$to:DateTime!){user(login:$login){contributionsCollection(from:$from,to:$to){contributionCalendar{weeks{contributionDays{date contributionCount}}}}}}'
    response=request('https://api.github.com/graphql', {'query':q,'variables':{'login':USER,'from':start.isoformat()+'T00:00:00Z','to':end.isoformat()+'T23:59:59Z'}})
    if response.get('errors'):raise RuntimeError(str(response['errors']))
    weeks=response['data']['user']['contributionsCollection']['contributionCalendar']['weeks']
    byday={d['date']:d['contributionCount'] for w in weeks for d in w['contributionDays']}
    dates=[(start+dt.timedelta(days=i)).isoformat() for i in range(196)]
    if not all(d in byday for d in dates): raise RuntimeError('Incomplete calendar returned; existing SVGs retained')
    generate([byday[d] for d in dates],start,end)

def stars():
    layout=json.loads((ROOT/'data/unified-layout.json').read_text())
    cache=ROOT/'data'/'stars-cache.json'
    values=json.loads(cache.read_text()) if cache.exists() else {}
    for item in layout['cards']:
        try:
            n=request('https://api.github.com/repos/'+item['repo'])['stargazers_count']
            values[item['repo']]=f'{n/1000:.1f}k' if n>=1000 else str(n)
        except Exception as exc: print(f'::warning::Retained previous stars for {item["repo"]}: {exc}')
    cache.write_text(json.dumps(values,indent=2))

def sweep(i, r, delay):
    """Watch-card highlight from the V7 mockup: a 105deg sheen crossing the card in 2.1 s every 7 s,
    then the SIG dot lights up. Clipped to the card's cut corners."""
    w,h=r['w'],r['h']; L=w*.9659+h*.2588; cx,cy=w/2,h/2; dx,dy=.9659*L/2,.2588*L/2
    clip=f'0,0 {w-9:.2f},0 {w:.2f},9 {w:.2f},{h:.2f} 9,{h:.2f} 0,{h-9:.2f}'
    beg=f'{delay:.2f}s'; t='dur="7s" repeatCount="indefinite"'
    return (f'<svg x="{r["x"]}" y="{r["y"]}" width="{w}" height="{h}" overflow="hidden">'
        f'<defs><clipPath id="wc{i}"><polygon points="{clip}"/></clipPath>'
        f'<linearGradient id="wg{i}" gradientUnits="userSpaceOnUse" x1="{cx-dx:.2f}" y1="{cy-dy:.2f}" x2="{cx+dx:.2f}" y2="{cy+dy:.2f}">'
        '<stop offset=".25" stop-color="#b777ff" stop-opacity="0"/><stop offset=".47" stop-color="#b777ff" stop-opacity=".082"/>'
        '<stop offset=".5" stop-color="#ce9dff" stop-opacity=".208"/><stop offset=".7" stop-color="#ce9dff" stop-opacity="0"/></linearGradient></defs>'
        f'<g clip-path="url(#wc{i})"><g transform="translate({-1.3*w:.2f} 0)">'
        f'<animateTransform attributeName="transform" type="translate" values="{-1.3*w:.2f} 0;{1.3*w:.2f} 0;{1.3*w:.2f} 0" keyTimes="0;.3;1" {t} begin="{beg}"/>'
        f'<rect width="{w}" height="{h}" fill="url(#wg{i})"/></g></g>'
        f'<circle cx="15.5" cy="16.2" r="6" fill="#c084fc" opacity="0"><animate attributeName="opacity" values="0;0;.32;0;0" keyTimes="0;.08;.16;.3;1" {t} begin="{beg}"/></circle>'
        f'<circle cx="15.5" cy="16.2" r="3.4" fill="#e8c6ff" opacity="0"><animate attributeName="opacity" values="0;0;.55;0;0" keyTimes="0;.08;.16;.3;1" {t} begin="{beg}"/></circle></svg>')

def tiles(d):
    """Cut the console into rows of tiles; each clickable region gets its own tile."""
    W,H=d['w'],d['h']; split=d['column_split']; rows=[]
    sp=d.get('spectrum_link')
    if sp:
        body=(ASSETS/'spectrum-body.svg').read_text(encoding='utf-8')
        a,b=re.search(r'(\d{4}-\d\d-\d\d) — (\d{4}-\d\d-\d\d)',body).groups()
        n=re.search(r'(\d+) CONTRIBUTIONS',body).group(1)
        rows.append((sp['y0'],sp['y1'],[(0,W,f"https://github.com/{sp['login']}?tab=overview&from={a}&to={b}",f'{n} contributions du {a} au {b}')]))
    m=d['modules']; rows.append((m['y0'],m['y1'],[(c['x0'],c['x1'],c['href'],c['label']) for c in m['cells']]))
    groups={}
    for c in d['cards']: groups.setdefault(round(c['card']['y'],3),[]).append(c)
    for y,cs in sorted(groups.items()):
        h=cs[0]['card']['h']; cs=sorted(cs,key=lambda c:c['card']['x'])
        cells=[]
        for i,c in enumerate(cs):
            x0=0 if i==0 else split; x1=split if i==0 and len(cs)>1 else W
            cells.append((x0,x1,'https://github.com/'+c['repo'],c['name'].replace(' ↗','')))
        rows.append((round(y-4),round(y+h+4),cells))
    rows.sort(); out=[]; y=0
    for y0,y1,cells in rows:
        if y0>y: out.append((y,y0,[(0,W,None,'')]))
        out.append((y0,y1,cells)); y=y1
    if y<H: out.append((y,H,[(0,W,None,'')]))
    return out

def compose():
    import base64, io
    d=json.loads((ROOT/'data/unified-layout.json').read_text())
    cache=ROOT/'data'/'stars-cache.json'
    values=json.loads(cache.read_text()) if cache.exists() else {}
    W,H=d['w'],d['h']; TD=ASSETS/'tiles'; TD.mkdir(exist_ok=True)
    els=[]  # (x,y,w,h,svg) overlays, in console coordinates
    r=d['spectrum']; body=(ASSETS/'spectrum-body.svg').read_text().split('>',1)[1].rsplit('</svg>',1)[0]
    els.append((r['x'],r['y'],r['w'],r['h'],f'<svg x="{r["x"]}" y="{r["y"]}" width="{r["w"]}" height="{r["h"]}" viewBox="0 0 700 258">{body}</svg>'))
    for i,c in enumerate(d['cards']):
        r=c['box']; v=values.get(c['repo'],c['star'].replace('☆ ','').strip())
        els.append((r['x'],r['y'],r['w'],r['h']+2,f'<text x="{r["x"]+r["w"]}" y="{r["y"]+10}" text-anchor="end" font-size="10" fill="#d5b9ef">☆ {html.escape(v)}</text>'))
        r=c['card']; els.append((r['x'],r['y'],r['w'],r['h'],sweep(i,r,c.get('sweep_delay',-i*.4))))
    anim=(ASSETS/'hero-anim.svg').read_text(encoding='utf-8').split('\n',1)[1].strip()  # radar, links, pulses, cursor (from the V7 mockup)
    els.append((0,0,W,d['hero']['y']+d['hero']['h'],anim))
    try:  # re-crop the static background when Pillow is available (locally); the Action reuses committed crops
        from PIL import Image
        bgimg=Image.open(ASSETS/'console-background.png'); sc=bgimg.width/W
    except ImportError: bgimg=None
    readme=['<div align="center">']; old={f.name for f in TD.glob('*')}; keep=set()
    for ri,(y0,y1,cells) in enumerate(tiles(d)):
        line=[]
        for ci,(x0,x1,href,label) in enumerate(cells):
            name=f'r{ri:02}-c{ci}'; w,h=x1-x0,y1-y0; png=TD/f'{name}.webp'
            if bgimg: bgimg.crop((round(x0*sc),round(y0*sc),round(x1*sc),round(y1*sc))).convert('RGB').save(png,'WEBP',lossless=True,quality=100,method=6)  # lossless: identical to PNG, about half the weight
            bg=base64.b64encode(png.read_bytes()).decode()
            svg=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="{x0} {y0} {w} {h}" font-family="monospace"><image x="{x0}" y="{y0}" width="{w}" height="{h}" preserveAspectRatio="none" href="data:image/webp;base64,{bg}"/>']
            svg+=[s for ex,ey,ew,eh,s in els if ex<x1 and ex+ew>x0 and ey<y1 and ey+eh>y0]
            (TD/f'{name}.svg').write_text(''.join(svg)+'</svg>',encoding='utf-8'); keep|={f'{name}.svg',f'{name}.webp'}
            pct=f'{int(w/W*1e6)/1e4:g}%'  # floored so a row never exceeds 100 % and wraps
            img=f'<img src="assets/tiles/{name}.svg" width="{pct}" align="top" alt="{html.escape(label or "Violet Mesh")}">'
            line.append(f'<a href="{html.escape(href)}">{img}</a>' if href else img)
        readme.append(''.join(line)+'<br>')
    readme.append('</div>')
    for f in old-keep: (TD/f).unlink()
    (ROOT/'README.md').write_text('\n'.join(readme)+'\n',encoding='utf-8')

if __name__=='__main__':
    stars()
    try: telemetry()
    except Exception as exc: print(f'::warning::Contribution synchronization failed; retained previous SVGs: {exc}')
    compose()
