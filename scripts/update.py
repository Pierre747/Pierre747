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
    layout=json.loads((ROOT/'data/layout.json').read_text())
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
    for i in [0,7,14,21,27]: body+=t(47+i*22,214,f'W{i+1:02}','middle')
    body+='<path d="M42 34v168" stroke="#e6c3ff" stroke-opacity=".75" stroke-width="1.4"><animateTransform attributeName="transform" type="translate" from="0 0" to="620 0" dur="7s" repeatCount="indefinite"/></path>'
    body+=t(18,240,'LOW')+''.join(f'<path d="M{58+i*19} 236h14" stroke="{c}" stroke-width="4"/>' for i,c in enumerate(PALETTE))+t(155,240,'HIGH')+t(681,240,f'{sum(vals)} CONTRIBUTIONS / 196 DAYS','end')
    frame=(ASSETS/'spectrum-frame.svg').read_text()
    nested=f'<svg x="{layout["x"]}" y="{layout["y"]}" width="{layout["w"]}" height="{layout["h"]}" viewBox="0 0 700 258">{body}</svg>'
    (ASSETS/'spectrum.svg').write_text(frame.replace('</svg>',nested+'</svg>'),encoding='utf-8')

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
            p=ASSETS/item['asset']; s=p.read_text();s=re.sub(r'☆ [^<]+','☆ '+(f'{data["stargazers_count"]/1000:.1f}k' if data['stargazers_count']>=1000 else str(data['stargazers_count'])),s,count=1);p.write_text(s,encoding='utf-8')
        except Exception as exc: print(f'::warning::Retained previous stars for {item["repo"]}: {exc}')

if __name__=='__main__':
    stars()
    try: telemetry()
    except Exception as exc: print(f'::warning::Contribution synchronization failed; retained previous SVGs: {exc}')
