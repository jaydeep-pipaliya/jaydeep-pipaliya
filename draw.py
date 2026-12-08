#!/usr/bin/env python3
# Draws every card of the profile README into img/: the identity cards from the config below, the rest from live GitHub data.
# Run: GH_TOKEN=... python draw.py   (pip install fonttools brotli). A GitHub Action reruns it every night and commits img/.
import base64, datetime as dt, html, io, json, logging, math, os, re, subprocess, urllib.request
from collections import defaultdict
from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer
logging.getLogger('fontTools').setLevel(logging.ERROR)

# ---------------------------------------------------------------- about me (edit freely)
LOGIN = 'jaydeep-pipaliya'
FIRST = 'Jaydeep'
X_HANDLE = 'jaydeeppipaliya'
TAGLINE = ('Full-stack engineer. The human compiler: ', 'ideas in, shipped code out.')
CHIPS = ['full-stack · TypeScript', '{prs} PRs merged upstream', 'TV apps on webOS & Tizen']  # the {prs} chip glows
STICKER = 'ideas → code'
PLACE = 'surat · UTC+5:30'
ROLE = 'full-stack engineer'
BASED = 'surat, india · UTC+5:30'
NOW = ['making the Nuvio TV app fast and stable on webOS and Tizen',
       'shipping search and player features to vega-app',
       'fixing large Docker container lists in pangolin and newt']
STACK = [('frontend', 'React · Next.js · TypeScript · Tailwind CSS · MUI'),
         ('backend', 'Node.js · Express · GraphQL · Python'),
         ('data', 'PostgreSQL · MongoDB'),
         ('infra', 'AWS · Docker · Kubernetes · Linux'),
         ('design', 'Figma')]
PROJECTS = [('inkmd', 'VS Code extension', 'Right-click any Markdown file in VS Code and get a styled PDF: GitHub typography, highlighted code.'),
            ('hostpilot', 'desktop app', 'A calm UI for /etc/hosts on macOS and Linux, with tags, instant search and a backup before every save.'),
            ('taskflow', 'AWS serverless', 'Task manager on React, Lambda, DynamoDB and Cognito, deployed by GitHub Actions through Serverless.'),
            ('Linkedin-AI-Reply', 'Chrome extension', 'Adds an AI button to LinkedIn messages that drafts a reply from your prompt and inserts it in one click.')]

# ---------------------------------------------------------------- look
CARD, EDGE, GRID, TILE = '#0c0e13', '#1d212b', '#151922', '#11141a'
INK, SUB, MUTE = '#eef0f4', '#a3aab8', '#6b7280'
ACC, ACC_INK, ACC_SUB = '#2ee6f2', '#03181b', '#0b4c53'
ADD, DEL = '#4ade80', '#fb7185'
HEAT = [('#141820', ''), ('#0c2f33', '#7fd3da'), ('#0f565d', '#d4fbfd'), ('#16a3ae', ACC_INK), (ACC, ACC_INK)]
FONTS = {'s': ('GS', 'fonts/Geist.woff2'), 'm': ('GM', 'fonts/GeistMono.woff2')}
SEARCH = f'is:pr is:merged author:{LOGIN} -user:{LOGIN}'

T = lambda s: html.escape(str(s), quote=False)
A = lambda s: html.escape(str(s))
fmt = lambda n: f'{n:,}'
day = lambda d: f'{d.day} {d:%b %Y}'

def k(n):
    if n < 1000: return str(n)
    if n < 100_000: return f'{n / 1000:.1f}'.removesuffix('.0') + 'k'
    return f'{round(n / 1000)}k'

_metrics = {}
def tw(text, size, fam='s', wght=400, ls=0.0):
    """Exact advance width of text in the embedded font, so layouts never collide."""
    if (fam, wght) not in _metrics:
        f = instancer.instantiateVariableFont(TTFont(FONTS[fam][1]), {'wght': wght})
        _metrics[fam, wght] = (f.getBestCmap(), f['hmtx'].metrics, f['head'].unitsPerEm)
    cmap, hmtx, upm = _metrics[fam, wght]
    return sum(hmtx[cmap.get(ord(c), cmap[0x3f])][0] for c in text) * size / upm + ls * len(text)

def clip(text, size, width, fam='s', wght=400):
    if tw(text, size, fam, wght) <= width: return text
    while text and tw(text + '…', size, fam, wght) > width: text = text[:-1]
    return text.rstrip(' ,.:-') + '…'

def wrap(text, size, width, fam='s', wght=400):
    lines = ['']
    for word in text.split():
        t = f'{lines[-1]} {word}'.strip()
        if lines[-1] and tw(t, size, fam, wght) > width: lines.append(word)
        else: lines[-1] = t
    return lines

def star(cx, cy, r, fill):
    pts = ' '.join(f'{cx + (r if i % 2 == 0 else r * .47) * math.cos(-math.pi / 2 + i * math.pi / 5):.1f},'
                   f'{cy + (r if i % 2 == 0 else r * .47) * math.sin(-math.pi / 2 + i * math.pi / 5):.1f}' for i in range(10))
    return f'<polygon points="{pts}" fill="{fill}" stroke="{fill}" stroke-width="{r * .3:.1f}" stroke-linejoin="round"/>'

def check(x, y, s, color, sw=2.4):
    return f'<path d="M{x} {y + s * .55} L{x + s * .38} {y + s * .9} L{x + s} {y + s * .1}" fill="none" stroke="{color}" stroke-width="{sw}" stroke-linecap="round" stroke-linejoin="round"/>'

def card(w, h, gx=1.0, gy=0.0, r=22, glow=.13):
    """Dark card: a blueprint grid that fades out from one corner, a soft accent glow there, and a lit top edge."""
    R = max(w, h) * .6
    return f'''<defs>
<clipPath id="cc"><rect width="{w}" height="{h}" rx="{r}"/></clipPath>
<pattern id="gp" width="24" height="24" patternUnits="userSpaceOnUse"><path d="M24 .5H.5V24" fill="none" stroke="{GRID}"/></pattern>
<radialGradient id="gm" gradientUnits="userSpaceOnUse" cx="{gx * w:.0f}" cy="{gy * h:.0f}" r="{R * 1.5:.0f}"><stop offset="0" stop-color="#fff"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient>
<mask id="gk"><rect width="{w}" height="{h}" fill="url(#gm)"/></mask>
<radialGradient id="gl" gradientUnits="userSpaceOnUse" cx="{gx * w:.0f}" cy="{gy * h:.0f}" r="{R:.0f}"><stop offset="0" stop-color="{ACC}" stop-opacity="{glow}"/><stop offset="1" stop-color="{ACC}" stop-opacity="0"/></radialGradient>
<linearGradient id="eg" gradientUnits="userSpaceOnUse" x1="{w * .1:.0f}" x2="{w * .9:.0f}" y1="0" y2="0"><stop offset="0" stop-color="{ACC}" stop-opacity="0"/><stop offset=".5" stop-color="{ACC}" stop-opacity=".6"/><stop offset="1" stop-color="{ACC}" stop-opacity="0"/></linearGradient>
<filter id="blur" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="14"/></filter>
</defs>
<g clip-path="url(#cc)"><rect width="{w}" height="{h}" fill="{CARD}"/><rect width="{w}" height="{h}" fill="url(#gp)" mask="url(#gk)"/><rect width="{w}" height="{h}" fill="url(#gl)"/></g>
<rect x=".5" y=".5" width="{w - 1}" height="{h - 1}" rx="{r - .5}" fill="none" stroke="{EDGE}"/>
<path d="M{w * .1:.0f} .75H{w * .9:.0f}" stroke="url(#eg)" stroke-width="1.5"/>'''

def window(x, y, w, h, title):
    return f'''<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="14" fill="#0a0c10" stroke="{EDGE}"/>
<circle cx="{x + 26}" cy="{y + 26}" r="6" fill="{DEL}"/><circle cx="{x + 46}" cy="{y + 26}" r="6" fill="#343a46"/><circle cx="{x + 66}" cy="{y + 26}" r="6" fill="{ACC}"/>
<text x="{x + w / 2}" y="{y + 31}" class="m" font-size="14" fill="{MUTE}" text-anchor="middle">{T(title)}</text>
<line x1="{x}" y1="{y + 52}" x2="{x + w}" y2="{y + 52}" stroke="{EDGE}"/>'''

CSS = '''/*FONTS*/
.s{font-family:'GS',-apple-system,'Segoe UI',Helvetica,Arial,sans-serif}
.m{font-family:'GM',ui-monospace,SFMono-Regular,Menlo,monospace}
.in{animation:in .8s cubic-bezier(.16,1,.3,1) both}
@keyframes in{from{opacity:0;transform:translateY(10px)}}
.blink{animation:blink 1.1s steps(1) infinite}
@keyframes blink{50%{opacity:0}}
.grow{transform-box:fill-box;transform-origin:left;animation:grow 1.1s cubic-bezier(.16,1,.3,1) both}
@keyframes grow{from{transform:scaleX(0)}}
.ping{transform-box:fill-box;transform-origin:center;animation:ping 2.2s cubic-bezier(0,0,.2,1) infinite}
@keyframes ping{from{opacity:.9;transform:scale(1)}to{opacity:0;transform:scale(2.6)}}
'''
OUT = {}
def svg(name, w, h, label, body, css=''):
    OUT[name] = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{A(label)}">\n'
                 f'<title>{T(label)}</title>\n<style>{CSS}{css}\n@media (prefers-reduced-motion:reduce){{*{{animation:none!important}}}}</style>\n{body}\n</svg>\n')

def delay(s): return f'style="animation-delay:{s:.2f}s"'

# ---------------------------------------------------------------- live data
TOKEN = os.environ.get('GH_TOKEN') or subprocess.run(['gh', 'auth', 'token'], capture_output=True, text=True).stdout.strip()

def gql(query, **variables):
    req = urllib.request.Request('https://api.github.com/graphql', json.dumps({'query': query, 'variables': variables}).encode(),
                                 {'Authorization': f'bearer {TOKEN}', 'User-Agent': 'profile-cards'})
    with urllib.request.urlopen(req, timeout=60) as r: out = json.load(r)
    if out.get('errors'): raise SystemExit(out['errors'])
    return out['data']

def inline_image(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'profile-cards'}), timeout=60) as r:
        return f'data:{r.headers.get_content_type()};base64,{base64.b64encode(r.read()).decode()}'

repo_fields = 'stargazerCount pushedAt primaryLanguage { name color }'
me = gql('query($login: String!) { user(login: $login) { createdAt contributionsCollection { contributionCalendar { totalContributions '
         'weeks { contributionDays { date contributionCount } } } } %s } }'
         % ' '.join(f'p{i}: repository(name: "{p[0]}") {{ {repo_fields} }}' for i, p in enumerate(PROJECTS)), login=LOGIN)['user']

prs, after = [], None
while True:
    page = gql('''query($q: String!, $after: String) { search(query: $q, type: ISSUE, first: 100, after: $after) {
      pageInfo { hasNextPage endCursor }
      nodes { ... on PullRequest { title mergedAt additions deletions
        repository { nameWithOwner stargazerCount owner { login avatarUrl(size: 72) } } } } } }''', q=SEARCH, after=after)['search']
    prs += page['nodes']
    if not page['pageInfo']['hasNextPage']: break
    after = page['pageInfo']['endCursor']
prs.sort(key=lambda p: p['mergedAt'], reverse=True)

repos = {}
for p in prs:
    repos.setdefault(p['repository']['nameWithOwner'], {**p['repository'], 'prs': 0})['prs'] += 1
ranked = sorted(repos.values(), key=lambda r: (-r['prs'], -r['stargazerCount']))
n_prs, n_repos = len(prs), len(repos)
up_stars = sum(r['stargazerCount'] for r in repos.values())
adds, dels = sum(p['additions'] for p in prs), sum(p['deletions'] for p in prs)

cal = me['contributionsCollection']['contributionCalendar']
weeks = [[(dt.date.fromisoformat(d['date']), d['contributionCount']) for d in w['contributionDays']] for w in cal['weeks']]
days = [d for w in weeks for d in w]
today = days[-1][0]
stamp = f'redrawn nightly · {day(today)}'

longest = run = 0
for _, n in days:
    run = run + 1 if n else 0
    longest = max(longest, run)
active = sum(1 for _, n in days if n)
years = (today - dt.date.fromisoformat(me['createdAt'][:10])).days // 365

months = defaultdict(int)
for d, n in days: months[d.year, d.month] += n
mkeys = sorted(months)[-12:]
this_month = (today.year, today.month)
peak = max((m for m in mkeys if m != this_month), key=months.get)
mname = lambda m, f='%b': dt.date(m[0], m[1], 1).strftime(f)
best_day, best_n = max(days, key=lambda d: d[1])

# ---------------------------------------------------------------- hero
def hero():
    W, H = 1200, 300
    hi, size, ls = 'Hi, I’m ', 68, -2.4
    x0, base = 214, 120
    nx = x0 + tw(hi, size, 's', 800, ls) + 8
    nw = tw(FIRST, size, 's', 800, ls) - ls
    jw = tw('jp', 58, 'm', 700)
    jx = 48 + (136 - jw - 26) / 2
    chips, cx = [], 216
    for i, raw in enumerate(CHIPS):
        hot = '{prs}' in raw
        label = raw.format(prs=n_prs)
        cw = tw(label, 14.5, 'm') + (48 if hot else 32)
        tx = cx + (34 if hot else 16)
        dot = (f'<circle cx="{cx + 19}" cy="227" r="4" fill="{ACC}"/><circle cx="{cx + 19}" cy="227" r="4" fill="{ACC}" class="ping"/>' if hot else '')
        chips.append(f'<g class="in" {delay(.55 + i * .08)}><rect x="{cx}" y="208" width="{cw:.1f}" height="38" rx="19" '
                     f'fill="{"#0b1c1f" if hot else TILE}" stroke="{ACC if hot else "#262b35"}"/>{dot}'
                     f'<text x="{tx:.1f}" y="232" class="m" font-size="14.5" fill="{ACC if hot else INK}">{T(label)}</text></g>')
        cx += cw + 12
    sw = tw(STICKER, 18, 'm', 700) + 76
    css = ('.sel{transform-box:fill-box;transform-origin:left;animation:sel .55s cubic-bezier(.65,0,.35,1) .35s both}@keyframes sel{from{transform:scaleX(0)}}'
           f'.nm{{animation:nm .55s steps(1) .35s both}}@keyframes nm{{from{{fill:{INK}}}}}'
           '.st{transform-box:fill-box;transform-origin:center;animation:st .7s cubic-bezier(.34,1.56,.64,1) .9s both}@keyframes st{from{opacity:0;transform:rotate(-12deg) scale(.6)}}')
    svg('hero', W, H, f'Hi, I’m {FIRST}. {"".join(TAGLINE)}', card(W, H, 1, 0) + f'''
<defs><linearGradient id="mk" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{ACC}"/><stop offset="1" stop-color="{ACC}" stop-opacity=".12"/></linearGradient></defs>
<g class="in">
<rect x="58" y="70" width="116" height="116" rx="30" fill="{ACC}" opacity=".28" filter="url(#blur)"/>
<rect x="48" y="58" width="136" height="136" rx="32" fill="#0a181b" stroke="url(#mk)" stroke-width="2"/>
<text x="{jx:.1f}" y="136" class="m" font-size="58" font-weight="700" fill="{ACC}">jp</text>
<rect x="{jx + jw + 6:.1f}" y="132" width="20" height="7" rx="1.5" fill="{ACC}" class="blink"/>
</g>
<text x="{x0}" y="{base}" class="s in" font-size="{size}" font-weight="800" letter-spacing="{ls}" fill="{INK}" {delay(.1)}>{T(hi)}</text>
<rect x="{nx - 8:.1f}" y="{base - 60}" width="{nw + 16:.1f}" height="78" rx="10" fill="{ACC}" class="sel"/>
<text x="{nx:.1f}" y="{base}" class="s nm" font-size="{size}" font-weight="800" letter-spacing="{ls}" fill="{ACC_INK}">{T(FIRST)}</text>
<rect x="{nx + nw + 14:.1f}" y="{base - 64}" width="4" height="86" rx="2" fill="{ACC}" class="blink"/>
<text x="{x0 + 2}" y="172" class="s in" font-size="23" fill="{SUB}" {delay(.25)}>{T(TAGLINE[0])}<tspan fill="{INK}" font-weight="600">{T(TAGLINE[1])}</tspan></text>
{"".join(chips)}
<g class="in" {delay(.8)}><circle cx="{1152 - tw(PLACE, 14.5, 'm') - 14:.1f}" cy="227" r="3.5" fill="{MUTE}"/><text x="1152" y="232" class="m" font-size="14.5" fill="{MUTE}" text-anchor="end">{T(PLACE)}</text></g>
<g transform="rotate(-5 {1152 - sw / 2:.0f} 74)"><g class="st"><rect x="{1152 - sw:.1f}" y="48" width="{sw:.1f}" height="52" rx="12" fill="{ACC}"/>
<text x="{1152 - sw + 22:.1f}" y="81" class="m" font-size="18" font-weight="700" fill="{ACC_INK}">{T(STICKER)}</text>{check(1152 - 38, 65, 15, ACC_INK, 3)}</g></g>''', css)

# ---------------------------------------------------------------- link buttons
def button(name, label, sub, hot):
    lw, sw_ = tw(label, 16.5, 'm', 700), (tw(sub, 14.5, 'm') + 12 if sub else 0)
    w = round(22 + lw + sw_ + 34 + 18)
    fg, sc, bg, bd = (ACC_INK, ACC_SUB, ACC, ACC) if hot else (INK, SUB, '#10131a', '#272c37')
    svg(name, w, 48, f'{label} {sub}'.strip(), f'''<rect x="1" y="1" width="{w - 2}" height="46" rx="13" fill="{bg}" stroke="{bd}"/>
<text x="22" y="30" class="m" font-size="16.5" font-weight="700" fill="{fg}">{T(label)}{f'<tspan font-weight="400" font-size="14.5" fill="{sc}" dx="12">{T(sub)}</tspan>' if sub else ''}</text>
<text x="{w - 22}" y="30" class="m" font-size="16" font-weight="700" fill="{fg}" text-anchor="end">↗</text>''')

# ---------------------------------------------------------------- merged upstream
def upstream():
    W = 1200
    shown = ranked[:14]
    rows = math.ceil(len(shown) / 2)
    H = 300 + rows * 58 + 26
    top = shown[0]['prs']
    metrics = [(str(n_prs), 'pull requests merged', ACC), (str(n_repos), 'repositories', INK),
               (k(up_stars), 'stars on those repos', INK), ('+' + k(adds), None, ADD)]
    m = []
    for i, (big, label, color) in enumerate(metrics):
        x = 48 + i * 276
        sub = label if label else f'lines added · <tspan fill="{DEL}">−{k(dels)}</tspan> removed'
        m.append(f'<g class="in" {delay(.15 + i * .07)}>' + (f'<line x1="{x - 24}" y1="146" x2="{x - 24}" y2="232" stroke="{EDGE}"/>' if i else '') +
                 f'<text x="{x}" y="198" class="s" font-size="54" font-weight="800" letter-spacing="-2" fill="{color}">{big}</text>'
                 f'<text x="{x + 2}" y="228" class="m" font-size="14.5" fill="{SUB}">{sub if not label else T(sub)}</text></g>')
    defs, rows_svg = [], []
    for i, r in enumerate(shown):
        col, row = divmod(i, rows)
        x, y = 48 + col * 568, 288 + row * 58
        owner, name = r['nameWithOwner'].split('/')
        defs.append(f'<clipPath id="av{i}"><circle cx="{x + 17}" cy="{y + 17}" r="17"/></clipPath>')
        count = f'{r["prs"]} PR{"s" if r["prs"] > 1 else ""}'
        cw = tw(count, 14, 'm', 600)
        room = 536 - 46 - cw - 92
        label = clip(f'{owner}/{name}', 17, room, 's', 600)
        o_len = len(owner) + 1 if len(label) > len(owner) + 1 else len(label)
        lw = tw(label, 17, 's', 600)
        sx = x + 46 + lw + 16
        bar = max(4, (536 - 46) * r['prs'] / top)
        rows_svg.append(f'''<g class="in" {delay(.35 + i * .04)}>
<circle cx="{x + 17}" cy="{y + 17}" r="17.5" fill="#1a1f29"/><image href="{inline_image(r['owner']['avatarUrl'])}" x="{x}" y="{y}" width="34" height="34" clip-path="url(#av{i})"/>
<text x="{x + 46}" y="{y + 20}" class="s" font-size="17" font-weight="600"><tspan fill="{SUB}" font-weight="400">{T(label[:o_len])}</tspan><tspan fill="{INK}">{T(label[o_len:])}</tspan></text>
{star(sx + 6, y + 14.5, 6.5, MUTE)}<text x="{sx + 17}" y="{y + 20}" class="m" font-size="14.5" fill="{MUTE}">{k(r['stargazerCount'])}</text>
<text x="{x + 536}" y="{y + 20}" class="m" font-size="14" font-weight="600" fill="{ACC if i == 0 else INK}" text-anchor="end">{count}</text>
<rect x="{x + 46}" y="{y + 32}" width="{536 - 46}" height="4" rx="2" fill="#171b24"/>
<rect x="{x + 46}" y="{y + 32}" width="{bar:.1f}" height="4" rx="2" fill="{ACC}" opacity="{1 if i == 0 else .75}" class="grow" {delay(.5 + i * .04)}/></g>''')
    more = len(ranked) - len(shown)
    svg('upstream', W, H, f'Merged upstream: {n_prs} pull requests merged into {n_repos} repositories with {k(up_stars)} combined stars, '
        f'+{fmt(adds)} and −{fmt(dels)} lines. Top: ' + ', '.join(f'{r["nameWithOwner"]} ({r["prs"]})' for r in shown[:6]) + '.',
        card(W, H, 0, 0) + f'''<defs>{"".join(defs)}</defs>
<text x="48" y="72" class="s in" font-size="34" font-weight="800" letter-spacing="-1" fill="{INK}">Merged upstream</text>
<text x="1152" y="70" class="m in" font-size="14.5" fill="{MUTE}" text-anchor="end">{stamp}</text>
<text x="48" y="104" class="s in" font-size="17" fill="{SUB}" {delay(.08)}>Pull requests I wrote that maintainers merged into their projects.</text>
{"".join(m)}
<line x1="48" y1="262" x2="1152" y2="262" stroke="{EDGE}"/>
{"".join(rows_svg)}''' + (f'\n<text x="1152" y="{H - 22}" class="m" font-size="13" fill="{MUTE}" text-anchor="end">+ {more} more</text>' if more else ''))

# ---------------------------------------------------------------- latest merges, drawn as a git graph
def merges():
    W, n = 1200, 6
    latest = prs[:n]
    y0, step = 150, 50
    H = y0 + (n - 1) * step + 54
    rows = []
    for i, p in enumerate(latest):
        y = y0 + i * step
        d = dt.date.fromisoformat(p['mergedAt'][:10])
        title = clip(p['title'], 16.5, 1000 - 424, 's', 500)
        node = (f'<circle cx="64" cy="{y - 5}" r="6" fill="{ACC}"/><circle cx="64" cy="{y - 5}" r="6" fill="{ACC}" class="ping"/>' if i == 0
                else f'<circle cx="64" cy="{y - 5}" r="5.5" fill="{CARD}" stroke="{ACC}" stroke-width="2"/>')
        rows.append(f'''<g class="in" {delay(.2 + i * .08)}>{node}
<text x="92" y="{y}" class="m" font-size="14" fill="{MUTE}">{d:%d %b}</text>
<text x="172" y="{y}" class="m" font-size="14" fill="{ACC}">{T(clip(p['repository']['nameWithOwner'], 14, 236, 'm'))}</text>
<text x="424" y="{y}" class="s" font-size="16.5" font-weight="500" fill="{INK}">{T(title)}</text>
<text x="1090" y="{y}" class="m" font-size="14" fill="{ADD if p['additions'] else MUTE}" text-anchor="end">+{k(p['additions'])}</text>
<text x="1152" y="{y}" class="m" font-size="14" fill="{DEL if p['deletions'] else MUTE}" text-anchor="end">−{k(p['deletions'])}</text></g>''')
    rail = f'<line x1="64" y1="{y0 - 5}" x2="64" y2="{y0 + (n - 1) * step - 5}" stroke="{ACC}" stroke-opacity=".35" stroke-width="2"/>'
    svg('merges', W, H, 'Latest merged pull requests: ' + '; '.join(f'{p["repository"]["nameWithOwner"]}: {p["title"]}' for p in latest),
        card(W, H, 1, 1, glow=.08) + f'''
<text x="48" y="72" class="s in" font-size="34" font-weight="800" letter-spacing="-1" fill="{INK}">Latest merges</text>
<text x="1152" y="70" class="m in" font-size="14.5" fill="{MUTE}" text-anchor="end"><tspan fill="{ACC}">$</tspan> gh search prs --author=@me --merged</text>
<line x1="48" y1="102" x2="1152" y2="102" stroke="{EDGE}"/>
{rail}{"".join(rows)}''')

# ---------------------------------------------------------------- stats
def stats():
    W, H = 1200, 304
    tiles = [(fmt(cal['totalContributions']), '', ['contributions in', 'the last 12 months'], True),
             (str(active), ' days', ['active in the last year,', f'best run: {longest} in a row'], False),
             (fmt(months[peak]), '', ['most productive month,', mname(peak, '%B %Y')], False),
             (fmt(best_n), '', ['record for one day,', day(best_day)], False)]
    out = []
    for i, (big, unit, lines, hot) in enumerate(tiles):
        x = 48 + i * 282
        fg, sc, bg, bd = (ACC_INK, ACC_SUB, ACC, ACC) if hot else (INK, SUB, TILE, '#232833')
        glow = f'<rect x="{x + 20}" y="124" width="224" height="140" rx="18" fill="{ACC}" opacity=".3" filter="url(#blur)"/>' if hot else ''
        out.append(f'''<g class="in" {delay(.12 + i * .08)}>{glow}<rect x="{x}" y="108" width="264" height="160" rx="18" fill="{bg}" stroke="{bd}"/>
<text x="{x + 24}" y="184" class="s" font-size="58" font-weight="800" letter-spacing="-2.2" fill="{fg}">{big}<tspan font-size="20" font-weight="600" letter-spacing="0" fill="{sc}" dx="4">{unit}</tspan></text>
<text x="{x + 25}" y="220" class="m" font-size="14.5" fill="{sc}">{T(lines[0])}</text><text x="{x + 25}" y="242" class="m" font-size="14.5" fill="{sc}">{T(lines[1])}</text></g>''')
    svg('stats', W, H, f'On GitHub: {tiles[0][0]} contributions in the last 12 months, {active} active days (best run {longest} in a row), '
        f'best month {months[peak]} ({mname(peak, "%B %Y")}), record day {best_n} ({day(best_day)}).',
        card(W, H, 0, 1, glow=.1) + f'''
<text x="48" y="72" class="s in" font-size="34" font-weight="800" letter-spacing="-1" fill="{INK}">On GitHub</text>
<text x="1152" y="70" class="m in" font-size="14.5" fill="{MUTE}" text-anchor="end">last 12 months</text>
{"".join(out)}''')

# ---------------------------------------------------------------- heatmap: the last 26 weeks, one cell per day with its count
def heatmap():
    W, H = 1200, 492
    last = weeks[-26:]
    vals = sorted(n for w in last for _, n in w if n)
    cuts = [vals[int(len(vals) * f)] for f in (.25, .5, .75)] if vals else [1, 2, 3]
    cells, labels, seen = [], [], set()
    for ci, w in enumerate(last):
        x = 48 + ci * 42.4
        for d, n in w:
            if d.month not in seen and (d.day <= 7 or ci == 0):
                seen.add(d.month)
                labels.append(f'<text x="{x:.1f}" y="114" class="m" font-size="14.5" fill="{SUB}">{d:%b}</text>')
            y = 128 + ((d.weekday() + 1) % 7) * 42.4
            bg, fg = HEAT[0] if not n else HEAT[1 + sum(n > c for c in cuts)]
            ring = (f'<rect x="{x - 3:.1f}" y="{y - 3:.1f}" width="44" height="44" rx="10" fill="none" stroke="{ACC}" stroke-width="1.5" class="blink"/>'
                    if d == today else '')
            num = (f'<text x="{x + 19:.1f}" y="{y + 24:.1f}" class="m" font-size="{12 if n < 100 else 10.5}" font-weight="600" fill="{fg}" text-anchor="middle">{n}</text>' if n else '')
            cells.append(f'<g class="pop" {delay(ci * .022)}><rect x="{x:.1f}" y="{y:.1f}" width="38" height="38" rx="8" fill="{bg}"/>{num}{ring}</g>')
    total = sum(n for w in last for _, n in w)
    legend = ''.join(f'<rect x="{1006 + i * 22}" y="453" width="16" height="16" rx="4" fill="{c}"/>' for i, (c, _) in enumerate(HEAT))
    svg('heatmap', W, H, f'{fmt(total)} contributions in the last 26 weeks, shown per day.',
        card(W, H, 1, 0, glow=.09) + f'''
<text x="48" y="72" class="s in" font-size="34" font-weight="800" letter-spacing="-1" fill="{ACC}">{fmt(total)}<tspan fill="{INK}" font-size="22" font-weight="600" letter-spacing="0" dx="10">contributions in the last 26 weeks</tspan></text>
{"".join(labels)}{"".join(cells)}
<text x="48" y="466" class="m" font-size="14.5" fill="{MUTE}">one square per day · ring marks today</text>
<text x="996" y="466" class="m" font-size="14.5" fill="{MUTE}" text-anchor="end">less</text>{legend}<text x="1118" y="466" class="m" font-size="14.5" fill="{MUTE}">more</text>''',
        '.pop{transform-box:fill-box;transform-origin:center;animation:pop .5s cubic-bezier(.34,1.56,.64,1) both}@keyframes pop{from{opacity:0;transform:scale(.4)}}')

# ---------------------------------------------------------------- months
def months_card():
    W, H = 1200, 372
    top = max(months[m] for m in mkeys) or 1
    bars = []
    for i, m in enumerate(mkeys):
        n = months[m]
        h = max(4, 180 * n / top)
        x, y = 48 + i * 92 + 14, 300 - h
        hot, now = m == peak, m == this_month
        fill = ACC if hot else 'url(#hatch)' if now else '#222833'
        glow = f'<rect x="{x}" y="{y:.1f}" width="64" height="{h:.1f}" rx="8" fill="{ACC}" opacity=".4" filter="url(#blur)"/>' if hot else ''
        bars.append(f'''{glow}<rect x="{x}" y="{y:.1f}" width="64" height="{h:.1f}" rx="8" fill="{fill}"{f' stroke="{ACC}" stroke-opacity=".5" stroke-dasharray="4 4"' if now else ''} class="bar" {delay(.1 + i * .05)}/>
<text x="{x + 32}" y="{y - 12:.1f}" class="m in" font-size="14" font-weight="600" fill="{ACC if hot else '#d4d8e0'}" text-anchor="middle" {delay(.5 + i * .05)}>{fmt(n)}</text>
<text x="{x + 32}" y="328" class="m" font-size="14.5" fill="{ACC if hot else SUB}" text-anchor="middle">{mname(m)}</text>''' +
                    (f'<text x="{x + 32}" y="348" class="m" font-size="12" fill="{MUTE}" text-anchor="middle">so far</text>' if now else ''))
    svg('months', W, H, f'Contributions per month for the last 12 months; the peak was {months[peak]} in {mname(peak, "%B %Y")}.',
        card(W, H, .5, 1, glow=.08) + f'''<defs><pattern id="hatch" width="9" height="9" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="9" height="9" fill="#10181c"/><rect width="3.5" height="9" fill="#1c4c52"/></pattern></defs>
<text x="48" y="72" class="s in" font-size="34" font-weight="800" letter-spacing="-1" fill="{INK}">Month by month<tspan font-size="22" font-weight="600" letter-spacing="0" fill="{SUB}" dx="14">peak of </tspan><tspan font-size="22" font-weight="600" letter-spacing="0" fill="{ACC}">{fmt(months[peak])} in {mname(peak, "%B")}</tspan></text>
<line x1="48" y1="300.5" x2="1152" y2="300.5" stroke="{EDGE}"/>
{"".join(bars)}''',
        '.bar{transform-box:fill-box;transform-origin:bottom;animation:bar 1s cubic-bezier(.16,1,.3,1) both}@keyframes bar{from{transform:scaleY(0)}}')

# ---------------------------------------------------------------- projects: one card each, so each links to its repo
def projects():
    W, H = 580, 248
    for i, (repo, kind, pitch) in enumerate(PROJECTS):
        r = me[f'p{i}']
        lang = r['primaryLanguage'] or {'name': 'Code', 'color': MUTE}
        pushed = dt.date.fromisoformat(r['pushedAt'][:10])
        stars = ''
        if r['stargazerCount']:
            stars = (f'{star(532 - tw(str(r["stargazerCount"]), 14.5, "m") - 12, 57.5, 6.5, SUB)}'
                     f'<text x="532" y="62" class="m" font-size="14.5" fill="{SUB}" text-anchor="end">{r["stargazerCount"]}</text>')
        desc = wrap(pitch, 16, 484)[:2]
        lw = tw(lang['name'], 14.5, 'm')
        svg(f'proj-{repo.lower()}', W, H, f'{repo}: {pitch} ({lang["name"]})', card(W, H, 1, 0, glow=.1) + f'''
<g class="in"><text x="48" y="62" class="m" font-size="12.5" font-weight="600" letter-spacing="1.2" fill="{ACC}">{T(kind.upper())}</text>{stars}</g>
<text x="46" y="112" class="s in" font-size="32" font-weight="800" letter-spacing="-1.2" fill="{INK}" {delay(.06)}>{T(repo)}</text>
<g class="in" {delay(.12)}>{"".join(f'<text x="48" y="{146 + j * 24}" class="s" font-size="16" fill="{SUB}">{T(t)}</text>' for j, t in enumerate(desc))}</g>
<line x1="48" y1="186" x2="532" y2="186" stroke="{EDGE}"/>
<g class="in" {delay(.18)}><circle cx="54" cy="{214 - 4.5}" r="6" fill="{lang['color']}"/><text x="68" y="214" class="m" font-size="14.5" fill="{SUB}">{T(lang['name'])}</text>
<text x="{68 + lw + 20:.1f}" y="214" class="m" font-size="14.5" fill="{MUTE}">updated {pushed:%b %Y}</text>
<text x="532" y="214" class="m" font-size="14.5" font-weight="600" fill="{ACC}" text-anchor="end">view repo ↗</text></g>''')

# ---------------------------------------------------------------- terminal
LOGO = ['...#.............',   # "jp_" as pixel art, for the neofetch logo
        '.................',
        '..##..####.......',
        '...#..#...#......',
        '...#..#...#......',
        '...#..#...#......',
        '...#..####..####.',
        '#..#..#..........',
        '.##...#..........']

def terminal():
    W, fs, lh = 1200, 17, 32
    cmd = lambda y, t, d: (f'<g class="ty" {delay(d)}><text x="64" y="{y}" class="m" font-size="{fs}" font-weight="700" fill="{ACC}">$</text>'
                           f'<text x="90" y="{y}" class="m" font-size="{fs}" font-weight="700" fill="{INK}">{T(t)}</text></g>')
    out = [cmd(116, 'neofetch', .2)]
    ix, kx, y = 438, 548, 150
    info = [('role', ROLE), ('based in', BASED), ('uptime', f'{years} years on GitHub'),
            ('shipped', f'{n_prs} PRs merged into {n_repos} repos'), *STACK]
    px, lx = 18, 70
    ly = round(y - 14 + (20 + lh * (len(info) + 1) + 6 - len(LOGO) * px) / 2)   # centred on the info column
    out.append(f'<rect x="{lx + 10}" y="{ly + 20}" width="{len(LOGO[0]) * px - 20}" height="{len(LOGO) * px - 30}" rx="30" fill="{ACC}" opacity=".18" filter="url(#blur)"/>')
    for c, r in ((c, r) for r, row in enumerate(LOGO) for c, ch in enumerate(row) if ch == '#'):
        cursor = c >= 11 and r == 6
        out.append(f'<rect x="{lx + c * px}" y="{ly + r * px}" width="{px - 3}" height="{px - 3}" rx="3" fill="{ACC}"'
                   f' class="{"blink" if cursor else "px"}" {"" if cursor else delay(.35 + (c + r) * .035)}/>')
    rows = [f'<text x="{ix}" y="{y}" class="m" font-size="{fs}" font-weight="700"><tspan fill="{ACC}">{T(FIRST.lower())}</tspan>'
            f'<tspan fill="{MUTE}">@</tspan><tspan fill="{ACC}">github</tspan></text>',
            f'<line x1="{ix}" y1="{y + 16}" x2="{ix + tw(FIRST + "@github", fs, "m", 700):.1f}" y2="{y + 16}" stroke="{MUTE}" stroke-dasharray="6 4"/>']
    y += 20 + lh
    for key, val in info:
        vt = f'<tspan fill="{MUTE}"> · </tspan>'.join(f'<tspan fill="{INK}">{T(v)}</tspan>' for v in val.split(' · '))
        rows.append(f'<text x="{ix}" y="{y}" class="m" font-size="{fs}" font-weight="700" fill="{ACC}">{T(key)}</text>'
                    f'<text x="{kx}" y="{y}" class="m" font-size="{fs}">{vt}</text>')
        y += lh
    swatches = [CARD, DEL, ADD, '#facc15', '#60a5fa', '#c084fc', ACC, INK]
    rows.append(''.join(f'<rect x="{ix + i * 34}" y="{y - 12}" width="30" height="18" rx="3" fill="{c}" stroke="{EDGE}"/>' for i, c in enumerate(swatches)))
    out += [f'<g class="ty" {delay(.5 + i * .09)}>{r}</g>' for i, r in enumerate(rows)]
    y += 30 + lh
    d = .5 + len(rows) * .09
    out.append(cmd(y, 'cat now.txt', d))
    for i, t in enumerate(NOW):
        y += lh
        out.append(f'<g class="ty" {delay(d + .15 + i * .12)}><text x="64" y="{y}" class="m" font-size="{fs}" fill="{MUTE}">→</text>'
                   f'<text x="90" y="{y}" class="m" font-size="{fs}" fill="#d4d8e0">{T(t)}</text></g>')
    y += lh + 14
    out.append(f'<g class="ty" {delay(d + .2 + len(NOW) * .12)}><text x="64" y="{y}" class="m" font-size="{fs}" font-weight="700" fill="{ACC}">$</text>'
               f'<rect x="90" y="{y - 15}" width="10" height="19" fill="{ACC}" class="blink"/></g>')
    H = y + 56
    svg('terminal', W, H, f'neofetch: {FIRST}, {ROLE}, {BASED}, {years} years on GitHub, {n_prs} PRs merged into {n_repos} repos. Stack: '
        + '; '.join(f'{a}: {b}' for a, b in STACK) + '. Now: ' + '; '.join(NOW) + '.',
        card(W, H, 0, 1, glow=.07) + window(24, 24, W - 48, H - 48, f'{FIRST.lower()}@github: ~') + '\n' + '\n'.join(out),
        '.ty{animation:ty .45s steps(20) both}@keyframes ty{from{clip-path:inset(0 100% 0 0)}}'
        '.px{transform-box:fill-box;transform-origin:center;animation:px .4s cubic-bezier(.34,1.56,.64,1) both}@keyframes px{from{opacity:0;transform:scale(0)}}')

# ---------------------------------------------------------------- embed the fonts, subset to the glyphs each card uses
def embed(svg_text):
    body = re.sub(r'<(style|title)>.*?</\1>', '', svg_text, flags=re.S)
    text = html.unescape(''.join(re.findall(r'>([^<>]+)<', body))) + ' …'
    used = {c for attr in re.findall(r'class="([^"]+)"', body) for c in attr.split()}
    faces = []
    for cls, (family, path) in FONTS.items():
        if cls not in used: continue
        f = TTFont(path)
        s = subset.Subsetter(subset.Options(flavor='woff2', layout_features=['kern', 'liga', 'calt']))
        s.populate(text=text)
        s.subset(f)
        b = io.BytesIO(); f.flavor = 'woff2'; f.save(b)
        faces.append("@font-face{font-family:'%s';src:url(data:font/woff2;base64,%s) format('woff2');font-weight:100 900}" % (family, base64.b64encode(b.getvalue()).decode()))
    return svg_text.replace('/*FONTS*/', ''.join(faces))

if __name__ == '__main__':
    hero()
    button('btn-x', 'X', '@' + X_HANDLE, False)
    button('btn-prs', 'Merged PRs', str(n_prs), True)
    button('btn-repos', 'Projects', '', False)
    upstream(); merges(); stats(); heatmap(); months_card(); projects(); terminal()
    os.makedirs('img', exist_ok=True)
    for name, s in OUT.items():
        s = embed(s)
        with open(f'img/{name}.svg', 'w') as fh: fh.write(s)
        print(f'img/{name}.svg  {len(s) / 1024:.0f} KB')
    print(f'{today} · {cal["totalContributions"]} contributions · {n_prs} PRs merged into {n_repos} repos · {active} active days')
