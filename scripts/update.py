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

def generate(vals, start, end):
    if len(vals) != 196: raise ValueError('Expected 196 days')
    total = sum(vals)
    weeks = [sum(vals[i:i+7]) for i in range(0,196,7)]
    peak=max(max(vals),1)
    level=lambda v: min(4,1+int(3*v/peak)) if v else 0
    a=''.join(text(24,61+i*25,d) for i,d in enumerate('MTWTFSS'))
    for i,v in enumerate(vals):
        x=49+i//7*26; y=57+i%7*25
        a+=f'<path d="M{x} {y}h17" stroke="#30213e"/>'
        if v:
            a+=f'<path d="M{x+8} {y-4}v{5+min(v,10)}" stroke="{PALETTE[level(v)]}" stroke-width="{2+min(v,10)/3}" stroke-linecap="round"/>'+echo(x+8,y+3,v,7,(x+8-40)/740*7)
    a+='<path d="M40 43V228" stroke="#e6c3ff" opacity=".75"><animateTransform attributeName="transform" type="translate" from="0 0" to="740 0" dur="7s" repeatCount="indefinite"/></path>'
    write('spectrum','RX / CONTRIBUTION SPECTRUM',total,start,end,a)
    high=max(max(weeks),1); pts=[(45+i*26,225-v/high*166) for i,v in enumerate(weeks)]
    b=''
    for j in range(5):
        y=59+j*41.5
        b+=f'<path d="M45 {y}H760" stroke="#38274b" stroke-dasharray="3 5"/>'+text(39,y+3,round(high*(4-j)/4),9,'end')
    d=' '.join(('M' if i==0 else 'L')+f'{x:.2f} {y:.2f}' for i,(x,y) in enumerate(pts))
    b+=f'<path d="{d}L{pts[-1][0]} 225H45Z" fill="#a855f7" opacity=".12"/><path d="{d}" fill="none" stroke="#bb79ff" stroke-width="2"/>'
    for i,(x,y) in enumerate(pts):
        if weeks[i]: b+=f'<circle cx="{x}" cy="{y}" r="2.5" fill="#e8c6ff"/>'+echo(x,y,weeks[i],7,(x-40)/740*7)
    b+='<path d="M40 43V230" stroke="#e6c3ff" opacity=".65"><animateTransform attributeName="transform" type="translate" from="0 0" to="740 0" dur="7s" repeatCount="indefinite"/></path>'
    write('scope','OSC / WEEKLY CONTRIBUTION SIGNAL',total,start,end,b)
    c=''; cx,cy=400,144
    for day in range(7):c+=f'<circle cx="{cx}" cy="{cy}" r="{24+day*11}" fill="none" stroke="#4b3166"/>'
    for i,v in enumerate(vals):
        angle=i//7*2*math.pi/28;r=24+i%7*11;x=cx+math.cos(angle)*r;y=cy+math.sin(angle)*r
        c+=f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{1.2+min(v,10)*.15}" fill="{PALETTE[level(v)]}"/>'+echo(round(x,2),round(y,2),v,9,(i//7)/28*9)
    c+=f'<g transform="translate({cx} {cy})"><g><path d="M0 0H92A92 92 0 0 0 65 -65Z" fill="#a855f7" opacity=".23"/><path d="M0 0H92" stroke="#e6c3ff"/><animateTransform attributeName="transform" type="rotate" from="0" to="360" dur="9s" repeatCount="indefinite"/></g></g>'
    c+=text(cx,cy+3,'747',9,'middle')+text(24,90,'28 SECTORS / WEEKS')+text(24,108,'7 RINGS / DAYS')+text(780,108,f'{sum(v>0 for v in vals)} ACTIVE DAYS',10,'end')
    write('orbital','RAD / CONTRIBUTION ORBIT',total,start,end,c)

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
    for item in json.loads((ROOT/'data/watchlist.json').read_text()):
        try:
            data=request('https://api.github.com/repos/'+item['repo'])
            p=ASSETS/item['asset']; s=p.read_text();s=re.sub(r'☆ [^<]+',f'☆ {data["stargazers_count"]:,}',s,count=1);p.write_text(s,encoding='utf-8')
        except Exception as exc: print(f'::warning::Retained previous stars for {item["repo"]}: {exc}')

if __name__=='__main__':
    stars()
    try: telemetry()
    except Exception as exc: print(f'::warning::Contribution synchronization failed; retained previous SVGs: {exc}')
