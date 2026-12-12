"""Generate public GitHub contribution telemetry and refresh curated stars."""
import datetime as dt
import hashlib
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

ACTIVITY_TYPES=[('COMMITS','Commit'),('PULL REQUESTS','PullRequest'),('ISSUES','Issue'),('CODE REVIEW','PullRequestReview')]

def activity_svg(counts, repos, others, start, end):
    """Activity overview as S-meters (style B), 700x230 like the spectrum panel."""
    def t(x,y,v,a='start',s=10,c='#b8a3ce',ls=0):
        return f'<text x="{x}" y="{y}" fill="{c}" font-family="monospace" font-size="{s}" text-anchor="{a}" letter-spacing="{ls}">{html.escape(str(v))}</text>'
    total=sum(counts)
    b='<rect width="700" height="230" fill="#0b0912"/><path d="M10 28V10H28M672 10h18v18M10 202v18h18M672 220h18v-18" stroke="#7750a3" fill="none"/>'
    b+=t(18,23,'RX / ACTIVITY OVERVIEW')+t(681,23,f'{start} — {end}','end')
    for i,((label,_),v) in enumerate(zip(ACTIVITY_TYPES,counts)):
        y=62+i*36; pct=round(v*100/total) if total else 0; lit=round(pct/100*36)
        b+=t(30,y+4,label,'start',9,'#8f7aa8',1.5)
        for j in range(36):
            c=PALETTE[1] if j<12 else PALETTE[2] if j<24 else PALETTE[3]
            if j<lit:
                peak=j==lit-1
                b+=(f'<rect x="{150+j*8}" y="{y-6}" width="5" height="12" fill="{PALETTE[4] if peak else c}">'
                    f'<animate attributeName="opacity" values="1;.45;1" dur="2.4s" begin="{j*.06-2.4:.2f}s" repeatCount="indefinite"/></rect>')
            else: b+=f'<rect x="{150+j*8}" y="{y-6}" width="5" height="12" fill="#21152d"/>'
        b+=t(452,y+4,v,'end',10,'#e2d0f5')+t(462,y+4,f'{pct}%','start',10,'#c18aff')
    b+='<path d="M500 46v150" stroke="#3a2752"/>'+t(518,62,'CHANNELS','start',9,'#8f7aa8',1.5)
    for i,(name,n) in enumerate(repos[:3]):
        y=84+i*22; name=name if len(name)<=22 else name[:21]+'…'
        b+=f'<path d="M518 {y-4}h6" stroke="{PALETTE[3]}" stroke-width="2"/>'+t(548,y,n,'end',10,'#c18aff')+t(558,y,name,'start',10,'#e2d0f5')
    if not repos: b+=t(518,84,'AWAITING TELEMETRY','start',10,'#7a6890')
    else: b+=t(518,84+3*22,f'+ {others} OTHER REPOSITOR{"Y" if others==1 else "IES"}','start',9,'#7a6890')
    b+=t(681,214,f'{total} CONTRIBUTIONS','end',9,'#7a6890')
    (ASSETS/'activity-body.svg').write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 700 230">'+b+'</svg>',encoding='utf-8')

def activity():
    today=dt.datetime.now(dt.timezone.utc).date()
    end=today-dt.timedelta(days=today.weekday()+1); start=end-dt.timedelta(days=195)  # same window as the spectrum
    by=''.join(f'{k[0].lower()+k[1:]}ContributionsByRepository(maxRepositories:25){{repository{{name}} contributions{{totalCount}}}} ' for _,k in ACTIVITY_TYPES)
    q=('query($login:String!,$from:DateTime!,$to:DateTime!){user(login:$login){contributionsCollection(from:$from,to:$to){'
       'totalCommitContributions totalPullRequestContributions totalIssueContributions totalPullRequestReviewContributions '+by+'}}}')
    r=request('https://api.github.com/graphql',{'query':q,'variables':{'login':USER,'from':start.isoformat()+'T00:00:00Z','to':end.isoformat()+'T23:59:59Z'}})
    if r.get('errors'): raise RuntimeError(str(r['errors']))
    c=r['data']['user']['contributionsCollection']
    counts=[c['total'+k+'Contributions'] for _,k in ACTIVITY_TYPES]
    per={}
    for _,k in ACTIVITY_TYPES:
        for item in c[k[0].lower()+k[1:]+'ContributionsByRepository']:
            name=item['repository']['name']; per[name]=per.get(name,0)+item['contributions']['totalCount']
    repos=sorted(per.items(),key=lambda kv:(-kv[1],kv[0].lower()))
    activity_svg(counts,repos,max(0,len(repos)-3),start,end)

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

def channel_icon(kind, x, y, size=23):
    """Subtle animation layered over a static channel icon (24x24 icon grid)."""
    o=f'<svg x="{x}" y="{y}" width="{size}" height="{size}" viewBox="0 0 24 24" overflow="visible" fill="none" stroke-linecap="round">'  # visible: the glow may spill past the icon grid
    if kind=='antenna':  # arcs light up from the mast outwards, like an emission, then rest
        # the background's static icon was clipped flat at the top of its 24x24 grid: restore the outer arc's crown
        o+=('<defs><clipPath id="antTop"><rect x="0" y="-4" width="24" height="4.9"/></clipPath></defs>'
            '<path d="M2 4a14 14 0 0 1 20 0" stroke="#ce9aff" stroke-width="2" clip-path="url(#antTop)"/>')
        for i,d in enumerate(['M9 10a4 4 0 0 1 6 0','M5 7a9 9 0 0 1 14 0','M2 4a14 14 0 0 1 20 0']):
            k=f'0;{.05+i*.09:.2f};{.14+i*.09:.2f};{.38+i*.09:.2f};1'
            o+=(f'<path d="{d}" stroke="#c084fc" stroke-width="5" opacity="0"><animate attributeName="opacity" values="0;0;.22;0;0" keyTimes="{k}" dur="5s" repeatCount="indefinite"/></path>'
                f'<path d="{d}" stroke="#f6e8ff" stroke-width="2" opacity="0"><animate attributeName="opacity" values="0;0;.9;0;0" keyTimes="{k}" dur="5s" repeatCount="indefinite"/></path>')
    elif kind=='terminal':  # the prompt's cursor blinks slowly
        o+='<path d="M13 16h5" stroke="#231435" stroke-width="2.6" opacity="0"><animate attributeName="opacity" values="0;.85" keyTimes="0;.5" calcMode="discrete" dur="1.6s" repeatCount="indefinite"/></path>'
    elif kind=='phone':  # the screen glows now and then, like an incoming notification
        o+=('<rect x="7.2" y="3.2" width="9.6" height="13.4" rx="1" fill="#c084fc" stroke="none" opacity="0"><animate attributeName="opacity" values="0;0;.26;0;0" keyTimes="0;.33;.38;.7;1" dur="6s" repeatCount="indefinite"/></rect>'
            '<path d="M10 18h4" stroke="#f6e8ff" stroke-width="2" opacity="0"><animate attributeName="opacity" values="0;0;.9;0;0" keyTimes="0;.33;.38;.7;1" dur="6s" repeatCount="indefinite"/></path>')
    return o+'</svg>'

def radio_rack(y):
    """Thin RX-747 audio rack (oscilloscope style) under the network modules — purely decorative, no link."""
    def t(x,yy,v,a='start',sz=9,c='#b8a3ce',ls=0,w='normal'):
        return f'<text x="{x}" y="{yy}" fill="{c}" font-family="monospace" font-size="{sz}" text-anchor="{a}" letter-spacing="{ls}" font-weight="{w}">{html.escape(str(v))}</text>'
    o=f'<svg x="0" y="{y}" width="905" height="70" viewBox="0 0 905 70">'
    o+='<rect x="18.5" y="8.5" width="868" height="53" fill="#0e0a16" stroke="#4e326c"/><path d="M18 16V8h8M879 8h8v8M18 54v8h8M879 62h8v-8" stroke="#b777ff" fill="none"/>'
    o+=t(34,24,'RX-747 // AUDIO MODULE','start',7,'#8f7aa8',1.5)+t(34,39,'MESH FM 869','start',11,'#eddaff',1,'bold')+t(34,51,'869.618 MHZ · BW 62.5 · SF8 · CR 4/8','start',6.5,'#9d8ab0',.4)  # fake station: the MeshCore radio settings
    # oscilloscope window: two glowing traces scrolling at different speeds
    o+=('<defs><clipPath id="rkS"><rect x="231" y="14" width="300" height="42"/></clipPath><linearGradient id="rkG" x1="0" x2="1">'
        '<stop offset="0" stop-color="#c084fc" stop-opacity="0"/><stop offset=".2" stop-color="#c084fc"/><stop offset=".8" stop-color="#e879f9"/><stop offset="1" stop-color="#e879f9" stop-opacity="0"/></linearGradient></defs>')
    o+='<rect x="230" y="13" width="302" height="44" rx="2" fill="#0f0918" stroke="#3a2752"/>'
    o+=''.join(f'<path d="M{x} 14V56" stroke="#1f1430"/>' for x in range(256,532,25))+''.join(f'<path d="M231 {yy}H531" stroke="#1f1430"/>' for yy in (24.5,35,45.5))
    def wave(amp,per,ph,n=900):
        return 'M'+' L'.join(f'{231+i} {35+amp*math.sin((i+ph)/per*2*math.pi)*(.6+.4*math.sin(i/97)):.1f}' for i in range(0,n,2))
    w1=wave(11,58,0)
    o+=(f'<g clip-path="url(#rkS)"><g><path d="{w1}" fill="none" stroke="url(#rkG)" stroke-width="3" opacity=".25"/><path d="{w1}" fill="none" stroke="url(#rkG)" stroke-width="1.3"/>'
        '<animateTransform attributeName="transform" type="translate" values="0 0;-290 0" dur="3s" repeatCount="indefinite"/></g>'
        f'<g><path d="{wave(5,23,7)}" fill="none" stroke="#f0d6ff" stroke-width=".8" opacity=".45"/><animateTransform attributeName="transform" type="translate" values="0 0;-276 0" dur="2.2s" repeatCount="indefinite"/></g></g>')
    o+=t(236,22,'CH1 · AUDIO','start',6,'#6f5d86',1)+t(526,22,'STANDBY','end',6,'#6f5d86',1)
    # volume knob with 0-10 graduations
    cx,cy,r=600,33,14
    for i in range(11):
        a=math.radians(-225+i*27)
        o+=f'<path d="M{cx+math.cos(a)*(r+4):.1f} {cy+math.sin(a)*(r+4):.1f}L{cx+math.cos(a)*(r+7):.1f} {cy+math.sin(a)*(r+7):.1f}" stroke="{"#c18aff" if i<=7 else "#4e326c"}"/>'
    o+=(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="#1a1027" stroke="#6b4a92"/><circle cx="{cx}" cy="{cy}" r="{r-3}" fill="none" stroke="#2b1c3d" stroke-width="3" stroke-dasharray="1.2 1.6"/>'
        f'<circle cx="{cx}" cy="{cy}" r="{r-6}" fill="#22152f"/><path d="M{cx} {cy-r+3}V{cy-r+10}" stroke="#f0d6ff" stroke-width="2" stroke-linecap="round" transform="rotate(30 {cx} {cy})"/>')
    o+=t(cx,cy+r+9,'VOL','middle',6.5,'#8f7aa8',1)
    # military toggle with guard
    cx=680
    # shown OFF, like the radio page, which always opens silent
    o+=(f'<path d="M{cx-11} {cy+9}V{cy-12}a3 3 0 0 1 3-3h16a3 3 0 0 1 3 3V{cy+9}" fill="none" stroke="#6b4a92" stroke-width="1.6"/>'
        f'<circle cx="{cx}" cy="{cy-3}" r="6" fill="#1a1027" stroke="#6b4a92"/><path d="M{cx} {cy-3}L{cx+4} {cy+11}" stroke="#d9c6ee" stroke-width="2.6" stroke-linecap="round"/><circle cx="{cx+4.3}" cy="{cy+12}" r="2.6" fill="#efe3fb"/>')
    o+=t(cx+16,cy-6,'ON','start',6.5,'#5d4a74',1)+t(cx+16,cy+11,'OFF','start',6.5,'#c18aff',1)
    # live LED
    o+='<circle cx="752" cy="30" r="2.8" fill="#2b1c3d" stroke="#4e326c" stroke-width=".8"/>'+t(752,42,'LIVE','middle',6.5,'#5d4a74',1)  # LED off
    # SMA antenna jack and serial plate (fills the right-hand side of the rack)
    jx,jy=800,31
    o+='<polygon points="'+' '.join(f'{jx+11*math.cos(math.radians(a)):.1f},{jy+11*math.sin(math.radians(a)):.1f}' for a in range(0,360,60))+'" fill="#1a1027" stroke="#6b4a92" stroke-width="1.2"/>'
    o+=f'<circle cx="{jx}" cy="{jy}" r="6.5" fill="#22152f" stroke="#8f6ab8"/><circle cx="{jx}" cy="{jy}" r="1.8" fill="#e8d2ff"/>'+t(jx,52,'ANT · 50Ω','middle',5.8,'#8f7aa8',1)
    o+=('<rect x="824" y="18" width="52" height="30" rx="2" fill="#140d1f" stroke="#4e326c"/>'
        +''.join(f'<circle cx="{x}" cy="{y}" r="1" fill="#4e326c"/>' for x in (828,872) for y in (22,44)))
    o+=t(850,30,'S/N 747','middle',6,'#c18aff',1)+t(850,40,'0869-RX','middle',6,'#8f7aa8',1)
    return o+'</svg>'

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
    if 'activity' in d and (ASSETS/'activity-body.svg').exists():
        r=d['activity']; body=(ASSETS/'activity-body.svg').read_text(encoding='utf-8').split('>',1)[1].rsplit('</svg>',1)[0]
        els.append((r['x'],r['y'],r['w'],r['h'],f'<svg x="{r["x"]}" y="{r["y"]}" width="{r["w"]}" height="{r["h"]}" viewBox="0 0 700 230">{body}</svg>'))
    r=d['spectrum']; body=(ASSETS/'spectrum-body.svg').read_text().split('>',1)[1].rsplit('</svg>',1)[0]
    els.append((r['x'],r['y'],r['w'],r['h'],f'<svg x="{r["x"]}" y="{r["y"]}" width="{r["w"]}" height="{r["h"]}" viewBox="0 0 700 258">{body}</svg>'))
    for ic in d.get('channel_icons',[]): els.append((ic['x'],ic['y'],23,23,channel_icon(ic['kind'],ic['x'],ic['y'])))
    if d.get('radio'): els.append((0,d['radio']['y'],W,70,radio_rack(d['radio']['y'])))
    snap=d.get('snapshot')
    if snap:  # date of this refresh, written live instead of baked into the background
        today=dt.datetime.now(dt.timezone.utc).date().isoformat()
        els.append((snap['x'],snap['y']-9,200,12,f'<text x="{snap["x"]}" y="{snap["y"]}" font-size="8.5" fill="#9d8ab0">\u2606 GITHUB STARS \u00b7 SNAPSHOT {today}</text>'))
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
            ver=hashlib.sha1((TD/f'{name}.svg').read_bytes()).hexdigest()[:8]  # changes with the tile, so browsers and GitHub's cache fetch the new one
            img=f'<img src="https://raw.githubusercontent.com/{USER}/{USER}/main/assets/tiles/{name}.svg?v={ver}" width="{pct}" align="top" alt="{html.escape(label or "Violet Mesh")}">'
            line.append(f'<a href="{html.escape(href)}">{img}</a>' if href else img)
        readme.append(''.join(line)+'<br>')
    readme.append('</div>')
    for f in old-keep: (TD/f).unlink()
    (ROOT/'README.md').write_text('\n'.join(readme)+'\n',encoding='utf-8')

if __name__=='__main__':
    stars()
    try: telemetry()
    except Exception as exc: print(f'::warning::Contribution synchronization failed; retained previous SVGs: {exc}')
    try: activity()
    except Exception as exc: print(f'::warning::Activity overview synchronization failed; retained previous panel: {exc}')
    compose()
