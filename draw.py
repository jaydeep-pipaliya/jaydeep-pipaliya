#!/usr/bin/env python3
# Draws every card of the profile README into img/: the about cards from the config below, the rest from live GitHub data.
# Run: GH_TOKEN=... python draw.py   (pip install fonttools brotli). A GitHub Action reruns it every night and commits img/.
import base64, datetime as dt, html, io, json, logging, math, os, re, subprocess, urllib.parse, urllib.request
from collections import defaultdict
from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer
logging.getLogger('fontTools').setLevel(logging.ERROR)

# ---------------------------------------------------------------- about me (edit freely)
LOGIN = 'jaydeep-pipaliya'
FIRST = 'Jaydeep'
X_HANDLE = 'jaydeepipaliya'
TAGLINE = 'Full-stack engineer. I build AI agents and fix the open source tools I use.'
CHIPS = [('full-stack engineer', True), ('AI agents', False), ('{prs} PRs merged upstream', False)]
STICKER = '@' + X_HANDLE
WHOAMI = ['jaydeep · full-stack engineer · AI agents', 'I build AI agents and the products around them.']
NOW = ['building AI agents and the tools they call',
       'making the Nuvio TV app fast on webOS and Tizen',
       'shipping search and player features to vega-app',
       '{prs} pull requests merged into other people’s repos']
BANNER = ('Code I wrote that now lives in other people’s repos. Most of it goes into TV and streaming apps,',
          'the rest is fixes for tools I use, from AI SDKs to self-hosted infra.')

# ---------------------------------------------------------------- look
BG, DOTS, EDGE, TILE, TILE_EDGE = '#0e0e11', '#1e1e25', '#26262d', '#15151a', '#2c2c34'
INK, SUB, SUB2, MUTE = '#f1f1ec', '#b9b9c0', '#9d9da5', '#7f7f88'
YEL, ON_YEL = '#fff500', '#0e0e11'
HEAT = [('#17171c', ''), ('#3a380f', '#d8d39a'), ('#6e6a12', '#f1f1ec'), ('#b8b20c', ON_YEL), (YEL, ON_YEL)]
FONTS = {'s': ('SG', 'fonts/SchibstedGrotesk.woff2'), 'm': ('JB', 'fonts/JetBrainsMono.woff2')}
SEARCH = f'is:pr is:merged author:{LOGIN} -user:{LOGIN}'
search_url = lambda q=SEARCH: 'https://github.com/search?' + urllib.parse.urlencode({'q': q, 'type': 'pullrequests'})

T = lambda s: html.escape(str(s), quote=False)
A = lambda s: html.escape(str(s))
fmt = lambda n: f'{n:,}'

def k(n):
    if n < 1000: return str(n)
    if n < 100_000: return f'{n / 1000:.1f}'.removesuffix('.0') + 'k'
    return f'{round(n / 1000)}k'

_metrics = {}
def tw(text, size, fam='s', wght=400, ls=0.0):
    """Exact advance width of text in the embedded font, so nothing collides."""
    if (fam, wght) not in _metrics:
        f = instancer.instantiateVariableFont(TTFont(FONTS[fam][1]), {'wght': wght})
        _metrics[fam, wght] = (f.getBestCmap(), f['hmtx'].metrics, f['head'].unitsPerEm)
    cmap, hmtx, upm = _metrics[fam, wght]
    return sum(hmtx[cmap.get(ord(c), cmap[0x3f])][0] for c in text) * size / upm + ls * len(text)

HEAD = '''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{a}">
<title>{a}</title>
<style>
/*FONTS*/
.s{{font-family:'SG',-apple-system,'Segoe UI',Helvetica,Arial,sans-serif}}
.m{{font-family:'JB',ui-monospace,SFMono-Regular,Menlo,monospace}}
.up{{animation:up .7s cubic-bezier(.2,.8,.2,1) both}}
@keyframes up{{from{{opacity:0;transform:translateY(12px)}}}}
{css}
@media (prefers-reduced-motion:reduce){{*{{animation:none!important}}}}
</style>
'''
OUT = {}
def svg(name, w, h, aria, body, css=''):
    OUT[name] = HEAD.format(w=w, h=h, a=A(aria), css=css) + body + '\n</svg>\n'

def card(w, h):
    return (f'<defs><pattern id="dots" width="22" height="22" patternUnits="userSpaceOnUse"><circle cx="2" cy="2" r="1.2" fill="{DOTS}"/></pattern></defs>'
            f'<rect width="{w}" height="{h}" rx="22" fill="{BG}"/><rect width="{w}" height="{h}" rx="22" fill="url(#dots)"/>'
            f'<rect x=".5" y=".5" width="{w - 1}" height="{h - 1}" rx="21.5" fill="none" stroke="{EDGE}"/>')

def delay(s): return f'style="animation-delay:{s:.2f}s"'
def star(cx, cy, r, fill):
    pts = ' '.join(f'{cx + (r if i % 2 == 0 else r * .45) * math.cos(-math.pi / 2 + i * math.pi / 5):.1f},'
                   f'{cy + (r if i % 2 == 0 else r * .45) * math.sin(-math.pi / 2 + i * math.pi / 5):.1f}' for i in range(10))
    return f'<polygon points="{pts}" fill="{fill}"/>'

# ---------------------------------------------------------------- live data
TOKEN = os.environ.get('GH_TOKEN') or subprocess.run(['gh', 'auth', 'token'], capture_output=True, text=True).stdout.strip()

def gql(query, **variables):
    req = urllib.request.Request('https://api.github.com/graphql', json.dumps({'query': query, 'variables': variables}).encode(),
                                 {'Authorization': f'bearer {TOKEN}', 'User-Agent': 'profile-cards'})
    with urllib.request.urlopen(req, timeout=60) as r: out = json.load(r)
    if out.get('errors'): raise SystemExit(out['errors'])
    return out['data']

cal = gql('query($login: String!) { user(login: $login) { contributionsCollection { contributionCalendar { totalContributions '
          'weeks { contributionDays { date contributionCount } } } } } }', login=LOGIN)['user']['contributionsCollection']['contributionCalendar']

prs, after = [], None
while True:
    page = gql('''query($q: String!, $after: String) { search(query: $q, type: ISSUE, first: 100, after: $after) {
      pageInfo { hasNextPage endCursor }
      nodes { ... on PullRequest { mergedAt repository { nameWithOwner name stargazerCount } } } } }''', q=SEARCH, after=after)['search']
    prs += page['nodes']
    if not page['pageInfo']['hasNextPage']: break
    after = page['pageInfo']['endCursor']
repos = {}
for p in prs:
    repos.setdefault(p['repository']['nameWithOwner'], {**p['repository'], 'prs': 0})['prs'] += 1
by_prs = sorted(repos.values(), key=lambda r: -r['prs'])
by_stars = sorted(repos.values(), key=lambda r: -r['stargazerCount'])
n_prs = len(prs)
first_merge = min(dt.date.fromisoformat(p['mergedAt'][:10]) for p in prs)

weeks = [[(dt.date.fromisoformat(d['date']), d['contributionCount']) for d in w['contributionDays']] for w in cal['weeks']]
days = [d for w in weeks for d in w]
today = days[-1][0]
day = lambda d: f'{d.day} {d:%b %Y}'
stamp = f'redrawn every night · {day(today)}'
months = defaultdict(int)
for d, n in days: months[d.year, d.month] += n
mkeys = sorted(months)[-12:]
this_month = (today.year, today.month)
peak = max((m for m in mkeys if m != this_month), key=months.get)
mdate = lambda m: dt.date(m[0], m[1], 1)
best_day, best_n = max(days, key=lambda d: d[1])

# ---------------------------------------------------------------- hero
MARK = f'''<rect x="50" y="20" width="100" height="160" rx="22" fill="none" stroke="{INK}" stroke-width="9"/>
<rect x="68" y="40" width="28" height="8" rx="2" fill="{YEL}"/><rect x="104" y="40" width="28" height="8" rx="2" fill="{INK}"/>
<text x="100" y="142" class="s" font-size="66" font-weight="800" letter-spacing="-3" fill="{INK}" text-anchor="middle">jp</text>'''

def hero():
    W, H, size, ls = 1200, 300, 68, -2.4
    hx = 206 + tw('Hi, I’m', size, 's', 800, ls) + 12
    nw = tw(FIRST, size, 's', 800, ls) - ls
    chips, x = [], 208
    for i, (raw, hot) in enumerate(CHIPS):
        t = raw.format(prs=n_prs)
        cw = tw(t, 14, 'm') + 30
        chips.append(f'<g class="up" {delay(.45 + i * .08)}><rect x="{x}" y="214" width="{cw:.1f}" height="36" rx="18" fill="#15151a" stroke="{YEL if hot else TILE_EDGE}"/>'
                     f'<text x="{x + 15}" y="237" class="m" font-size="14" fill="{INK}">{T(t)}</text></g>')
        x += cw + 12
    sw = tw(STICKER, 19, 'm', 700) + 34
    css = '.st{transform-box:fill-box;transform-origin:center;animation:st .6s cubic-bezier(.34,1.56,.64,1) .7s both}@keyframes st{from{opacity:0;transform:rotate(-14deg) scale(.6)}}'
    svg('hero', W, H, f'Hi, I’m {FIRST}. {TAGLINE}', card(W, H) + f'''
<g class="up" transform="translate(40,52) scale(.72)">{MARK}</g>
<text x="206" y="118" class="s up" font-size="{size}" font-weight="800" letter-spacing="{ls}" fill="{INK}" {delay(.1)}>Hi, I’m</text>
<rect x="{hx:.1f}" y="60" width="{nw + 24:.1f}" height="76" rx="12" fill="{YEL}" class="up" {delay(.2)}/>
<text x="{hx + 12:.1f}" y="118" class="s up" font-size="{size}" font-weight="800" letter-spacing="{ls}" fill="{ON_YEL}" {delay(.2)}>{T(FIRST)}</text>
<text x="208" y="176" class="s up" font-size="23" fill="{SUB}" {delay(.3)}>{T(TAGLINE)}</text>
{"".join(chips)}
<g class="st"><g transform="rotate(-4 {1128 - sw / 2:.0f} 70)"><rect x="{1128 - sw:.1f}" y="44" width="{sw:.1f}" height="50" rx="10" fill="{YEL}"/>
<text x="{1128 - sw / 2:.1f}" y="76" class="m" font-size="19" font-weight="700" fill="{ON_YEL}" text-anchor="middle">{T(STICKER)}</text></g></g>''', css)

# ---------------------------------------------------------------- link buttons
def button(name, label, sub, hot):
    bw = round(tw(label, 17, 'm', 700) + (tw(sub, 14, 'm') + 14 if sub else 0) + 44)
    fg, bg, bd = (ON_YEL, YEL, YEL) if hot else (INK, '#15151a', TILE_EDGE)
    svg(name, bw, 46, f'{label} {sub}'.strip(), f'''<rect x="1" y="1" width="{bw - 2}" height="44" rx="12" fill="{bg}" stroke="{bd}"/>
<text x="22" y="29" class="m" font-size="17" font-weight="700" fill="{fg}">{T(label)}{f'<tspan font-weight="400" fill="{"#3d3b12" if hot else SUB2}" font-size="14" dx="14">{T(sub)}</tspan>' if sub else ''}</text>''')

# ---------------------------------------------------------------- stats: three tiles
def stats():
    yr = [(d, n) for d, n in days if d > today - dt.timedelta(days=365)]
    bd_day, bd_n = max(yr, key=lambda x: x[1])
    tiles = [(fmt(cal['totalContributions']), ['contributions in', 'the last year'], True),
             (fmt(months[peak]), ['my most productive month,', mdate(peak).strftime('%B %Y')], False),
             (fmt(bd_n), ['my record for a single day,', day(bd_day)], False)]
    out = []
    for i, (big, small, hot) in enumerate(tiles):
        x = 48 + i * 376
        fg, sc, bg = (ON_YEL, '#3d3b12', YEL) if hot else (INK, SUB2, TILE)
        out.append(f'''<g class="up" {delay(.15 + i * .1)}><rect x="{x}" y="108" width="352" height="168" rx="16" fill="{bg}" stroke="{YEL if hot else EDGE}"/>
<text x="{x + 22}" y="182" class="s" font-size="66" font-weight="800" letter-spacing="-2.4" fill="{fg}">{big}</text>
<text x="{x + 22}" y="220" class="m" font-size="14" fill="{sc}">{T(small[0])}</text><text x="{x + 22}" y="242" class="m" font-size="14" fill="{sc}">{T(small[1])}</text></g>''')
    svg('stats', 1200, 316, f'On GitHub: {tiles[0][0]} contributions in the last year, {tiles[1][0]} in my most productive month, {tiles[2][0]} as my record for a single day.',
        card(1200, 316) + f'''
<text x="48" y="72" class="s up" font-size="34" font-weight="800" letter-spacing="-1" fill="{INK}">On GitHub</text>
<text x="1152" y="70" class="m up" font-size="14" fill="{MUTE}" text-anchor="end">{stamp}</text>
{"".join(out)}''')

# ---------------------------------------------------------------- two half cards: where most of my merged PRs go
def top_repos():
    for i, r in enumerate(by_prs[:2]):
        share = r['prs'] / n_prs
        bw = max(8, 484 * share)
        label = clip_mono(r['nameWithOwner'].upper(), 14, 340)
        svg(f'top-{i + 1}', 580, 230, f'{r["prs"]} pull requests merged into {r["nameWithOwner"]}, {share:.0%} of all {n_prs}. View them.',
            card(580, 230) + f'''
<text x="48" y="60" class="m up" font-size="14" font-weight="600" fill="{SUB2}" letter-spacing=".5">{T(label)}</text>
<text x="46" y="128" class="s up" font-size="64" font-weight="800" letter-spacing="-2.4" fill="{INK}" {delay(.1)}>{r['prs']}<tspan class="m" font-size="18" font-weight="400" letter-spacing="0" fill="{SUB2}" dx="14">PRs merged</tspan></text>
<rect x="48" y="152" width="484" height="10" rx="5" fill="#1d1d23"/><rect x="48" y="152" width="{bw:.1f}" height="10" rx="5" fill="{YEL}" class="bar"/>
<text x="48" y="194" class="m" font-size="14" fill="{MUTE}">{share:.0%} of all {n_prs} merged pull requests</text>
<g class="up" {delay(.5)}><rect x="436" y="40" width="96" height="36" rx="10" fill="{YEL}"/><text x="484" y="64" class="m" font-size="15" font-weight="700" fill="{ON_YEL}" text-anchor="middle">view →</text></g>''',
            '.bar{transform-box:fill-box;transform-origin:left;animation:gr 1.2s cubic-bezier(.2,.8,.2,1) .4s both}@keyframes gr{from{transform:scaleX(0)}}')

def clip_mono(text, size, width):
    while tw(text, size, 'm', 600) > width: text = text[:-2] + '…'
    return text

# ---------------------------------------------------------------- heatmap: the last 26 weeks, one cell per day with its count
def heatmap():
    last = weeks[-26:]
    vals = sorted(n for w in last for _, n in w if n)
    cuts = [vals[int(len(vals) * f)] for f in (.25, .5, .75)] if vals else [1, 2, 3]
    cells, labels, seen = [], [], set()
    for ci, w in enumerate(last):
        x = 48 + ci * 42.4
        for d, n in w:
            if d.month not in seen and (d.day <= 7 or ci == 0):
                seen.add(d.month)
                labels.append(f'<text x="{x:.1f}" y="112" class="m" font-size="14" fill="{SUB2}">{d:%b}</text>')
            y = 128 + ((d.weekday() + 1) % 7) * 42.4
            bg, fg = HEAT[0] if not n else HEAT[1 + sum(n > c for c in cuts)]
            cells.append(f'<g class="pop" {delay(ci * .025)}><rect x="{x:.1f}" y="{y:.1f}" width="38" height="38" rx="7" fill="{bg}"/>'
                         + (f'<text x="{x + 19:.1f}" y="{y + 24:.1f}" class="m" font-size="{12 if n < 100 else 11}" font-weight="600" fill="{fg}" text-anchor="middle">{n}</text>' if n else '') + '</g>')
    six = sum(n for w in last for _, n in w)
    legend = ''.join(f'<rect x="{1000 + i * 22}" y="453" width="16" height="16" rx="4" fill="{c}"/>' for i, (c, _) in enumerate(HEAT))
    svg('heatmap', 1200, 490, f'{fmt(six)} contributions in the last 6 months, shown per day.', card(1200, 490) + f'''
<text x="48" y="72" class="s up" font-size="34" font-weight="800" letter-spacing="-1" fill="{YEL}">{fmt(six)}<tspan fill="{INK}" font-size="22" font-weight="600" letter-spacing="0" dx="10">contributions in the last 6 months</tspan></text>
{"".join(labels)}{"".join(cells)}
<text x="48" y="466" class="m" font-size="14" fill="{MUTE}">contributions per day</text>
<text x="990" y="466" class="m" font-size="14" fill="{MUTE}" text-anchor="end">less</text>{legend}<text x="1112" y="466" class="m" font-size="14" fill="{MUTE}">more</text>''',
        '.pop{transform-box:fill-box;transform-origin:center;animation:pop .45s cubic-bezier(.34,1.56,.64,1) both}@keyframes pop{from{opacity:0;transform:scale(.4)}}')

# ---------------------------------------------------------------- months: the last 12 months as bars, the current one marked "so far"
def months_card():
    top = max(months[m] for m in mkeys) or 1
    bars = []
    for i, m in enumerate(mkeys):
        n = months[m]; h = max(3, 190 * n / top); x = 48 + i * 92.5; y = 300 - h
        hot = m == peak
        bars.append(f'''<rect x="{x + 12:.1f}" y="{y:.1f}" width="66" height="{h:.1f}" rx="6" fill="{YEL if hot else '#2e2e36'}" class="bar" {delay(.1 + i * .06)}/>
<text x="{x + 45:.1f}" y="{y - 10:.1f}" class="m up" font-size="14" font-weight="600" fill="{YEL if hot else '#d9d9d4'}" text-anchor="middle" {delay(.5 + i * .06)}>{fmt(n)}</text>
<text x="{x + 45:.1f}" y="326" class="m" font-size="14" fill="{SUB2}" text-anchor="middle">{mdate(m):%b}</text>'''
                    + (f'<text x="{x + 45:.1f}" y="346" class="m" font-size="12" fill="{MUTE}" text-anchor="middle">so far</text>' if m == this_month else ''))
    low = min(months[m] for m in mkeys if m != this_month)
    svg('months', 1200, 370, f'Contributions per month over the last 12 months, from {low} to {fmt(months[peak])}.', card(1200, 370) + f'''
<text x="48" y="72" class="s up" font-size="34" font-weight="800" letter-spacing="-1" fill="{INK}">From {low} to <tspan fill="{YEL}">{fmt(months[peak])}</tspan> a month</text>
<line x1="48" y1="300.5" x2="1152" y2="300.5" stroke="{EDGE}"/>
{"".join(bars)}''', '.bar{transform-box:fill-box;transform-origin:bottom;animation:gr .9s cubic-bezier(.2,.8,.2,1) both}@keyframes gr{from{transform:scaleY(0)}}')

# ---------------------------------------------------------------- terminal: whoami and what I'm doing now
def terminal():
    lines = [('$', 'whoami', 'p'), ('', WHOAMI[0], 'b'), ('', WHOAMI[1], 'o'), ('$', 'cat now.txt', 'p')] + [('→', t.format(prs=n_prs), 'n') for t in NOW]
    y, out = 112, []
    for i, (p, t, kind) in enumerate(lines):
        if kind == 'p' and i: y += 12
        pc = YEL if p == '$' else MUTE
        tc = {'p': INK, 'b': INK, 'o': SUB, 'n': '#d9d9d4'}[kind]
        fw = '700' if kind in 'pb' else '400'
        out.append(f'<g class="ty" {delay(.4 + i * .35)}>' + (f'<text x="64" y="{y}" class="m" font-size="18" font-weight="700" fill="{pc}">{p}</text>' if p else '')
                   + f'<text x="{90 if p else 64}" y="{y}" class="m" font-size="18" font-weight="{fw}" fill="{tc}">{T(t)}</text></g>')
        y += 34
    out.append(f'<g class="ty" {delay(.4 + len(lines) * .35)}><text x="64" y="{y + 12}" class="m" font-size="18" font-weight="700" fill="{YEL}">$</text>'
               f'<rect x="90" y="{y - 3}" width="11" height="20" fill="{YEL}" class="bl"/></g>')
    H = y + 72
    svg('terminal', 1200, H, 'whoami: ' + ' '.join(WHOAMI) + ' Now: ' + '; '.join(t.format(prs=n_prs) for t in NOW) + '.', card(1200, H) + f'''
<rect x="24" y="24" width="1152" height="{H - 48}" rx="14" fill="#121217" stroke="{EDGE}"/>
<circle cx="50" cy="52" r="6" fill="#ff6b6b"/><circle cx="70" cy="52" r="6" fill="#3a3a42"/><circle cx="90" cy="52" r="6" fill="{YEL}"/>
<text x="600" y="57" class="m" font-size="14" fill="{MUTE}" text-anchor="middle">{FIRST.lower()}@github: ~</text>
<line x1="24" y1="76" x2="1176" y2="76" stroke="{EDGE}"/>
{"".join(out)}''', '.ty{animation:ty .5s steps(18) both}@keyframes ty{from{clip-path:inset(0 100% 0 0)}}.bl{animation:bl 1.1s steps(1) infinite}@keyframes bl{50%{opacity:0}}')

# ---------------------------------------------------------------- open source banner: the repos that merged my work
def upstream():
    W, H = 1200, 440
    tiles = []
    label = lambda r: r['nameWithOwner'] if r['name'] == 'ai' else r['name']
    famous = [r for r in by_stars if tw(label(r), 17, 'm', 700) <= 140][:6]    # names that fit a tile at full size
    for i, r in enumerate(famous):
        x, name, size = 48 + i * 186, label(r), 17
        tiles.append(f'''<g class="up" {delay(.35 + i * .06)}><rect x="{x}" y="292" width="170" height="78" rx="12" fill="#15151a" stroke="{EDGE}"/>
<text x="{x + 16}" y="324" class="m" font-size="{size:.1f}" font-weight="700" fill="{INK}">{T(name)}</text>
{star(x + 22, 343, 6, MUTE)}<text x="{x + 34}" y="348" class="m" font-size="13" fill="{SUB2}">{k(r['stargazerCount'])} · {r['prs']} PR{'s' if r['prs'] > 1 else ''}</text></g>''')
    svg('upstream', W, H, f'Open source since {first_merge:%b %Y}: {n_prs} pull requests merged into {len(repos)} repositories, including '
        + ', '.join(r['nameWithOwner'] for r in famous) + '.', card(W, H) + f'''
<text x="48" y="70" class="m up" font-size="15" font-weight="700" fill="{YEL}" letter-spacing="1">OPEN SOURCE · SINCE {f'{first_merge:%b %Y}'.upper()}</text>
<text x="46" y="132" class="s up" font-size="52" font-weight="800" letter-spacing="-1.8" fill="{INK}" {delay(.08)}>{n_prs} pull requests merged upstream</text>
<text x="48" y="184" class="s up" font-size="21" fill="{SUB2}" {delay(.16)}>{T(BANNER[0])}</text>
<text x="48" y="214" class="s up" font-size="21" fill="{SUB2}" {delay(.16)}>{T(BANNER[1])}</text>
<text x="48" y="264" class="m up" font-size="14" fill="{MUTE}" {delay(.25)}>the best-known repos that merged my work</text>
{"".join(tiles)}
<text x="1152" y="410" class="m up" font-size="15" font-weight="700" fill="{YEL}" text-anchor="end" {delay(.7)}>all {n_prs} merged PRs →</text>''')

# ---------------------------------------------------------------- embed the fonts, subset to the glyphs each card uses
def embed(svg_text):
    body = re.sub(r'<(style|title)>.*?</\1>', '', svg_text, flags=re.S)
    text = html.unescape(''.join(re.findall(r'>([^<>]+)<', body))) + ' …'
    used = {c for attr in re.findall(r'class="([^"]+)"', body) for c in attr.split()}
    faces = []
    for cls, (family, path) in FONTS.items():
        if cls not in used: continue
        f = TTFont(path)
        s = subset.Subsetter(subset.Options(flavor='woff2', layout_features=['kern']))
        s.populate(text=text)
        s.subset(f)
        b = io.BytesIO(); f.flavor = 'woff2'; f.save(b)
        faces.append("@font-face{font-family:'%s';src:url(data:font/woff2;base64,%s) format('woff2');font-weight:100 900}" % (family, base64.b64encode(b.getvalue()).decode()))
    return svg_text.replace('/*FONTS*/', ''.join(faces))

if __name__ == '__main__':
    hero()
    button('btn-prs', 'Merged PRs', str(n_prs), True)
    button('btn-site', 'Website', 'itsjaydeep.com', False)
    button('btn-x', 'X', '@' + X_HANDLE, False)
    button('btn-repos', 'Projects', '', False)
    stats(); top_repos(); heatmap(); months_card(); terminal(); upstream()
    os.makedirs('img', exist_ok=True)
    for f in os.listdir('img'):
        if f.endswith('.svg') and f[:-4] not in OUT: os.remove(f'img/{f}')
    for name, s in OUT.items():
        with open(f'img/{name}.svg', 'w') as fh: fh.write(embed(s))
    print(f'drawn {today} · {cal["totalContributions"]} contributions · {n_prs} PRs into {len(repos)} repos · top month {months[peak]}')
