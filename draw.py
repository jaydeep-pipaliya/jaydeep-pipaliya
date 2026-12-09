#!/usr/bin/env python3
# Draws every card of the profile README into img/: the about cards from the config below, the rest from live GitHub data.
# Run: GH_TOKEN=... python draw.py   (pip install fonttools brotli). A GitHub Action reruns it every night and commits img/.
import base64, datetime as dt, html, io, json, logging, math, os, re, subprocess, urllib.request
from collections import defaultdict
from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer
logging.getLogger('fontTools').setLevel(logging.ERROR)

# ---------------------------------------------------------------- about me (edit freely)
LOGIN = 'jaydeep-pipaliya'
NAME = 'Jaydeep Pipaliya'
X_HANDLE = 'jaydeeppipaliya'
ROLE = 'Full-stack engineer'
PLACE = 'Surat, India · UTC+5:30'
STATEMENT = 'Ideas in, shipped code out'
HERO_FACTS = [('Now', 'Nuvio TV on webOS and Tizen'), ('Open source', '{prs} PRs merged in {repos} repos'), ('Stack', 'TypeScript, React, Node.js')]
ABOUT = ('Full-stack engineer in Surat, India. I build web products end to end, from the React front to the Node.js '
         'and Python behind it, and I send fixes to the open source tools I use.')
NOW = ['Making the Nuvio TV app fast and stable on webOS and Tizen',
       'Shipping search and player features to vega-app',
       'Fixing large Docker container lists in pangolin and newt']
FACTS = [('Frontend', 'React, Next.js, TypeScript, Tailwind CSS, MUI'),
         ('Backend', 'Node.js, Express, GraphQL, Python'),
         ('Data', 'PostgreSQL, MongoDB'),
         ('Infra', 'AWS, Docker, Kubernetes, Linux'),
         ('Design', 'Figma')]
PROJECTS = [('inkmd', 'VS Code extension', 'Right-click any Markdown file in VS Code and get a styled PDF, with GitHub typography and highlighted code.'),
            ('hostpilot', 'Desktop app', 'A calm UI for /etc/hosts on macOS and Linux, with tags, instant search and a backup before every save.'),
            ('taskflow', 'AWS serverless', 'Task manager on React, Lambda, DynamoDB and Cognito, deployed by GitHub Actions through Serverless.'),
            ('Linkedin-AI-Reply', 'Chrome extension', 'Adds an AI button to LinkedIn messages that drafts a reply from your prompt and inserts it in one click.')]

# ---------------------------------------------------------------- look: flat, one accent
BG, INK, SUB, MUTE, RULE, BAR, DOT = '#131312', '#f2f0ec', '#a19e98', '#6f6c67', '#2b2a27', '#4a4843', '#34332f'
RED, ON_RED = '#ff5a4e', '#131312'
SANS = 'fonts/IBMPlexSans.woff2'                                         # variable weight, 100–700
MONO = {400: 'fonts/IBMPlexMono-400.woff2', 500: 'fonts/IBMPlexMono-500.woff2'}
SEARCH = f'is:pr is:merged author:{LOGIN} -user:{LOGIN}'
L, R = 48, 1152                                                          # content edges on the 1200 wide cards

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
        f = instancer.instantiateVariableFont(TTFont(SANS), {'wght': wght}) if fam == 's' else TTFont(MONO[wght])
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
    pts = ' '.join(f'{cx + (r if i % 2 == 0 else r * .45) * math.cos(-math.pi / 2 + i * math.pi / 5):.1f},'
                   f'{cy + (r if i % 2 == 0 else r * .45) * math.sin(-math.pi / 2 + i * math.pi / 5):.1f}' for i in range(10))
    return f'<polygon points="{pts}" fill="{fill}"/>'

def label(x, y, text, color=MUTE, anchor='start', cls='m'):
    """Small uppercase mono caption, the one label style used everywhere."""
    return f'<text x="{x:.1f}" y="{y}" class="{cls}" font-size="13" letter-spacing="1.1" fill="{color}" text-anchor="{anchor}">{T(text.upper())}</text>'

def card(w, h):
    return f'<rect x=".5" y=".5" width="{w - 1}" height="{h - 1}" rx="14" fill="{BG}" stroke="{RULE}"/>'

def header(title, note):
    return (f'<text x="{L}" y="74" class="s in" font-size="30" font-weight="600" letter-spacing="-.6" fill="{INK}">{T(title)}</text>'
            + label(R, 72, note, anchor='end', cls='m in') + f'<line x1="{L}" y1="100.5" x2="{R}" y2="100.5" stroke="{RULE}"/>')

def figures(y, items):
    """A row of big numbers with captions, split by hairlines. items: (number, caption, colour)."""
    out, cw = [], (R - L) / len(items)
    for i, (big, cap, color) in enumerate(items):
        x = L + i * cw + (28 if i else 0)
        out.append(f'<g class="in" {delay(.1 + i * .06)}>' + (f'<line x1="{L + i * cw:.1f}" y1="{y - 50}" x2="{L + i * cw:.1f}" y2="{y + 34}" stroke="{RULE}"/>' if i else '')
                   + f'<text x="{x:.1f}" y="{y}" class="s" font-size="54" font-weight="500" letter-spacing="-1.6" fill="{color}">{T(big)}</text>'
                   + label(x + 2, y + 30, cap) + '</g>')
    return ''.join(out)

CSS = '''/*FONTS*/
.s{font-family:'PS',-apple-system,'Segoe UI',Helvetica,Arial,sans-serif}
.m{font-family:'PM',ui-monospace,SFMono-Regular,Menlo,monospace}
.in{animation:in .7s cubic-bezier(.2,.7,.2,1) both}
@keyframes in{from{opacity:0;transform:translateY(6px)}}
'''
OUT = {}
def svg(name, w, h, aria, body, css=''):
    OUT[name] = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{A(aria)}">\n'
                 f'<title>{T(aria)}</title>\n<style>{CSS}{css}\n@media (prefers-reduced-motion:reduce){{*{{animation:none!important}}}}</style>\n{body}\n</svg>\n')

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

me = gql('query($login: String!) { user(login: $login) { createdAt contributionsCollection { contributionCalendar { totalContributions '
         'weeks { contributionDays { date contributionCount } } } } %s } }'
         % ' '.join(f'p{i}: repository(name: "{p[0]}") {{ stargazerCount pushedAt primaryLanguage {{ name }} }}' for i, p in enumerate(PROJECTS)),
         login=LOGIN)['user']

prs, after = [], None
while True:
    page = gql('''query($q: String!, $after: String) { search(query: $q, type: ISSUE, first: 100, after: $after) {
      pageInfo { hasNextPage endCursor }
      nodes { ... on PullRequest { title mergedAt additions deletions
        repository { nameWithOwner stargazerCount owner { avatarUrl(size: 64) } } } } } }''', q=SEARCH, after=after)['search']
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
since = dt.date.fromisoformat(me['createdAt'][:10])

longest = run = 0
for _, n in days:
    run = run + 1 if n else 0
    longest = max(longest, run)
active = sum(1 for _, n in days if n)

months = defaultdict(int)
for d, n in days: months[d.year, d.month] += n
mkeys = sorted(months)[-12:]
this_month = (today.year, today.month)
peak = max((m for m in mkeys if m != this_month), key=months.get)
mname = lambda m, f='%b': dt.date(m[0], m[1], 1).strftime(f)
best_day, best_n = max(days, key=lambda d: d[1])

# ---------------------------------------------------------------- hero: a masthead, a two-line headline, three facts
def hero():
    W, H = 1200, 440
    cols = [L, L + 368, L + 736]
    facts = ''.join(f'<g class="in" {delay(.3 + i * .06)}>{label(cols[i], 374, key)}'
                    f'<text x="{cols[i]}" y="404" class="s" font-size="19" fill="{INK}">{T(val.format(prs=n_prs, repos=n_repos))}</text></g>'
                    for i, (key, val) in enumerate(HERO_FACTS))
    svg('hero', W, H, f'{NAME}. {STATEMENT}. {ROLE}, {PLACE}.', card(W, H) + f'''
<g class="in"><circle cx="{L + 5}" cy="67.5" r="5" fill="{RED}"/>{label(L + 20, 72, LOGIN, INK)}{label(600, 72, ROLE, SUB, 'middle')}{label(R, 72, PLACE, SUB, 'end')}</g>
<line x1="{L}" y1="96.5" x2="{R}" y2="96.5" stroke="{RULE}"/>
<text x="{L - 4}" y="196" class="s in" font-size="78" font-weight="600" letter-spacing="-2.8" fill="{INK}" {delay(.08)}>{T(NAME)}</text>
<text x="{L - 4}" y="284" class="s in" font-size="78" font-weight="600" letter-spacing="-2.8" fill="{MUTE}" {delay(.16)}>{T(STATEMENT)}<tspan fill="{RED}">.</tspan></text>
<line x1="{L}" y1="330.5" x2="{R}" y2="330.5" stroke="{RULE}"/>
{facts}''')

# ---------------------------------------------------------------- link buttons
def button(name, text, sub, primary):
    lw, sw_ = tw(text, 16, 's', 500), (tw(sub, 14, 'm') + 10 if sub else 0)
    w = round(20 + lw + sw_ + 28 + 18)
    fg, sc, bg, bd = (ON_RED, '#6b1f19', RED, RED) if primary else (INK, SUB, BG, '#3a3935')
    svg(name, w, 46, f'{text} {sub}'.strip(), f'''<rect x=".5" y=".5" width="{w - 1}" height="45" rx="10" fill="{bg}" stroke="{bd}"/>
<text x="20" y="29" class="s" font-size="16" font-weight="500" fill="{fg}">{T(text)}{f'<tspan class="m" font-size="14" font-weight="400" fill="{sc}" dx="10">{T(sub)}</tspan>' if sub else ''}</text>
<text x="{w - 20}" y="29" class="s" font-size="16" fill="{fg}" text-anchor="end">↗</text>''')

# ---------------------------------------------------------------- open source: everything merged into other people's repos
def upstream():
    W = 1200
    shown = ranked[:14]
    rows = math.ceil(len(shown) / 2)
    top, pitch, cw = 382, 54, 528
    H = top + rows * pitch + 34
    fig = figures(236, [(str(n_prs), 'pull requests merged', RED), (str(n_repos), 'repositories', INK),
                        (k(up_stars), 'stars on those repos', INK), ('+' + k(adds), f'lines added, {k(dels)} removed', INK)])
    defs = ['<filter id="mono"><feColorMatrix type="saturate" values="0"/></filter>']
    out = []
    for i, r in enumerate(shown):
        col, row = divmod(i, rows)
        x, y = L + col * (cw + 48), top + row * pitch
        owner, name = r['nameWithOwner'].split('/')
        count = str(r['prs'])
        room = cw - 82 - 64 - 70
        text = clip(f'{owner}/{name}', 17, room, 's', 500)
        cut = min(len(owner) + 1, len(text))
        sx = x + 82 + tw(text, 17, 's', 500) + 14
        defs.append(f'<clipPath id="av{i}"><circle cx="{x + 56}" cy="{y + 27}" r="14"/></clipPath>')
        out.append(f'''<g class="in" {delay(.3 + i * .03)}>{label(x, y + 32, f'{i + 1:02d}')}
<image href="{inline_image(r['owner']['avatarUrl'])}" x="{x + 42}" y="{y + 13}" width="28" height="28" clip-path="url(#av{i})" filter="url(#mono)"/>
<text x="{x + 82}" y="{y + 33}" class="s" font-size="17" font-weight="500"><tspan fill="{SUB}" font-weight="400">{T(text[:cut])}</tspan><tspan fill="{INK}">{T(text[cut:])}</tspan></text>
{star(sx + 5, y + 27.5, 5.5, MUTE)}<text x="{sx + 15}" y="{y + 32}" class="m" font-size="13.5" fill="{MUTE}">{k(r['stargazerCount'])}</text>
<text x="{x + cw}" y="{y + 33}" class="m" font-size="16" font-weight="500" fill="{RED if i == 0 else INK}" text-anchor="end">{count}</text>'''
                   + (f'<line x1="{x}" y1="{y + pitch - .5}" x2="{x + cw}" y2="{y + pitch - .5}" stroke="{RULE}"/>' if row < rows - 1 else '') + '</g>')
    more = len(ranked) - len(shown)
    svg('upstream', W, H, f'Open source: {n_prs} pull requests merged into {n_repos} repositories with {k(up_stars)} stars between them, '
        f'+{fmt(adds)} and −{fmt(dels)} lines. Most merged: ' + ', '.join(f'{r["nameWithOwner"]} ({r["prs"]})' for r in shown[:6]) + '.',
        card(W, H) + f'<defs>{"".join(defs)}</defs>' + header('Open source', f'updated {day(today)}') + f'''
<text x="{L}" y="146" class="s in" font-size="19" fill="{SUB}" {delay(.05)}>Pull requests I wrote that maintainers merged into their own projects.</text>
{fig}
<line x1="{L}" y1="300.5" x2="{R}" y2="300.5" stroke="{RULE}"/>
<line x1="{L}" y1="{top - 18.5}" x2="{R}" y2="{top - 18.5}" stroke="{RULE}"/>
{label(L, top - 32, '#')}{label(L + 82, top - 32, 'repository')}{label(L + cw, top - 32, 'merged', anchor='end')}
{label(L + cw + 48, top - 32, '#')}{label(L + cw + 48 + 82, top - 32, 'repository')}{label(R, top - 32, 'merged', anchor='end')}
{"".join(out)}''' + (f'\n{label(R, H - 18, f"and {more} more", anchor="end")}' if more else ''))

# ---------------------------------------------------------------- recently merged, as a plain table
def merges():
    W, n, pitch, top = 1200, 6, 54, 170
    H = top + n * pitch + 30
    cols = (L, L + 108, L + 372)
    rows = []
    for i, p in enumerate(prs[:n]):
        y = top + i * pitch
        d = dt.date.fromisoformat(p['mergedAt'][:10])
        lines = f'+{k(p["additions"])}  −{k(p["deletions"])}'
        title = clip(p['title'], 17, R - cols[2] - tw(lines, 14, 'm') - 40)
        rows.append(f'''<g class="in" {delay(.15 + i * .05)}><text x="{cols[0]}" y="{y + 34}" class="m" font-size="14" fill="{RED if i == 0 else SUB}">{d:%d %b}</text>
<text x="{cols[1]}" y="{y + 34}" class="m" font-size="14" fill="{INK}">{T(clip(p['repository']['nameWithOwner'], 14, cols[2] - cols[1] - 24, 'm'))}</text>
<text x="{cols[2]}" y="{y + 34}" class="s" font-size="17" fill="{INK}">{T(title)}</text>
<text x="{R}" y="{y + 34}" class="m" font-size="14" fill="{SUB}" text-anchor="end" xml:space="preserve">{lines}</text>'''
                    + (f'<line x1="{L}" y1="{y + pitch - .5}" x2="{R}" y2="{y + pitch - .5}" stroke="{RULE}"/>' if i < n - 1 else '') + '</g>')
    svg('merges', W, H, 'Recently merged: ' + '; '.join(f'{p["repository"]["nameWithOwner"]}: {p["title"]}' for p in prs[:n]),
        card(W, H) + header('Recently merged', f'latest {n} pull requests') + f'''
{label(cols[0], top - 14, 'date')}{label(cols[1], top - 14, 'repository')}{label(cols[2], top - 14, 'pull request')}{label(R, top - 14, 'lines', anchor='end')}
<line x1="{L}" y1="{top - .5}" x2="{R}" y2="{top - .5}" stroke="{RULE}"/>
{"".join(rows)}''')

# ---------------------------------------------------------------- about: a short paragraph, what I'm on now, and the stack
def about():
    W, lx, kx, vx, pitch = 1200, L, 640, 760, 52
    para = wrap(ABOUT, 23, 520)
    left = [f'<text x="{lx}" y="{160 + j * 34}" class="s" font-size="23" fill="{INK}">{T(t)}</text>' for j, t in enumerate(para)]
    y = 160 + len(para) * 34 + 30
    left.append(label(lx, y, 'Now'))
    for i, t in enumerate(NOW):
        for j, line in enumerate(wrap(t, 17, 500)):
            y += 30 if j == 0 else 24
            left.append(f'<text x="{lx}" y="{y}" class="s" font-size="17" fill="{SUB}">{"— " if j == 0 else "   "}{T(line)}</text>')
    left_end = y
    facts = [('Role', ROLE), ('Based in', PLACE), ('On GitHub', f'since {since:%B %Y}')] + FACTS
    right = []
    for i, (key, val) in enumerate(facts):
        ry = 128 + i * pitch
        right.append(label(kx, ry + 32, key) + f'<text x="{vx}" y="{ry + 33}" class="s" font-size="17" fill="{INK}">{T(clip(val, 17, R - vx))}</text>'
                     + (f'<line x1="{kx}" y1="{ry + pitch - .5}" x2="{R}" y2="{ry + pitch - .5}" stroke="{RULE}"/>' if i < len(facts) - 1 else ''))
    H = max(left_end, 128 + len(facts) * pitch) + 52
    svg('about', W, H, f'About: {ABOUT} Now: ' + '; '.join(NOW) + '. ' + '; '.join(f'{a}: {b}' for a, b in facts) + '.',
        card(W, H) + header('About', f'{fmt(cal["totalContributions"])} contributions this year') + f'''
<line x1="{kx - 40}" y1="124" x2="{kx - 40}" y2="{H - 40}" stroke="{RULE}"/>
<g class="in" {delay(.08)}>{"".join(left)}</g>
<g class="in" {delay(.16)}>{"".join(right)}</g>''')

# ---------------------------------------------------------------- projects: one card each, so each links to its repo
def projects():
    W, H = 580, 262
    for i, (repo, kind, pitch) in enumerate(PROJECTS):
        r = me[f'p{i}']
        lang = (r['primaryLanguage'] or {'name': 'Code'})['name']
        pushed = dt.date.fromisoformat(r['pushedAt'][:10])
        stars = ''
        if r['stargazerCount']:
            n = str(r['stargazerCount'])
            stars = star(532 - tw(n, 14, 'm') - 12, 63, 5.5, SUB) + f'<text x="532" y="68" class="m" font-size="14" fill="{SUB}" text-anchor="end">{n}</text>'
        desc = wrap(pitch, 17, 484)[:2]
        svg(f'proj-{repo.lower()}', W, H, f'{repo}: {pitch} ({lang})', card(W, H) + f'''
<g class="in">{label(48, 68, f'{i + 1:02d}', RED)}{label(84, 68, kind, SUB)}{stars}</g>
<text x="46" y="124" class="s in" font-size="34" font-weight="600" letter-spacing="-1" fill="{INK}" {delay(.05)}>{T(repo)}</text>
<g class="in" {delay(.1)}>{"".join(f'<text x="48" y="{162 + j * 25}" class="s" font-size="17" fill="{SUB}">{T(t)}</text>' for j, t in enumerate(desc))}</g>
<line x1="48" y1="208.5" x2="532" y2="208.5" stroke="{RULE}"/>
<g class="in" {delay(.15)}>{label(48, 238, f'{lang} · updated {pushed:%b %Y}')}<text x="532" y="239" class="s" font-size="18" fill="{INK}" text-anchor="end">↗</text></g>''')

# ---------------------------------------------------------------- activity: four numbers, then the last 26 weeks as a dot matrix
def activity():
    W = 1200
    fig = figures(190, [(fmt(cal['totalContributions']), 'contributions', RED), (str(active), f'active days, best run {longest}', INK),
                        (fmt(months[peak]), f'best month, {mname(peak, "%B")}', INK), (str(best_n), f'best day, {best_day.day} {best_day:%b}', INK)])
    last = weeks[-26:]
    top_n = max((n for w in last for _, n in w), default=0) or 1
    total = sum(n for w in last for _, n in w)
    gy, pitch = 352, 42.4
    dots, labels, seen = [], [], set()
    for ci, w in enumerate(last):
        cx = L + 19 + ci * pitch
        for d, n in w:
            if d.month not in seen and (d.day <= 7 or ci == 0):
                seen.add(d.month)
                labels.append(label(cx - 19, gy - 18, f'{d:%b}'))
            cy = gy + 19 + ((d.weekday() + 1) % 7) * pitch
            if n:
                r = 4.5 + 11.5 * math.sqrt(n / top_n)
                dots.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" fill="{RED if n == top_n else INK}"/>')
            else:
                dots.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="2.5" fill="{DOT}"/>')
    H = round(gy + 7 * pitch + 44)
    legend_x = R - 186
    legend = (label(legend_x - 12, 294, 'fewer', anchor='end')
              + ''.join(f'<circle cx="{legend_x + 10 + i * 34}" cy="289.5" r="{r}" fill="{c}"/>' for i, (r, c) in enumerate([(2.5, DOT), (5, INK), (8.5, INK), (12, INK)]))
              + label(legend_x + 10 + 3 * 34 + 24, 294, 'more'))
    svg('activity', W, H, f'Activity: {fmt(cal["totalContributions"])} contributions in the last 12 months over {active} active days; '
        f'{fmt(total)} in the last 26 weeks, shown as one dot per day sized by count. Best day {best_n} on {day(best_day)}.',
        card(W, H) + header('Activity', 'last 12 months') + fig + f'''
<line x1="{L}" y1="252.5" x2="{R}" y2="252.5" stroke="{RULE}"/>
<text x="{L}" y="296" class="s in" font-size="19" fill="{INK}">Last 26 weeks<tspan fill="{SUB}">, {fmt(total)} contributions, one dot per day</tspan></text>
{legend}
<g class="in" {delay(.2)}>{"".join(labels)}{"".join(dots)}</g>''')

# ---------------------------------------------------------------- months
def months_card():
    W, H, base, tall = 1200, 380, 300, 150
    top = max(months[m] for m in mkeys) or 1
    bars = []
    for i, m in enumerate(mkeys):
        n, x = months[m], L + i * 92 + 18
        h = max(2, tall * n / top)
        hot, now = m == peak, m == this_month
        shape = (f'<rect x="{x}" y="{base - h:.1f}" width="56" height="{h:.1f}" fill="none" stroke="{MUTE}" stroke-dasharray="3 3"/>' if now
                 else f'<rect x="{x}" y="{base - h:.1f}" width="56" height="{h:.1f}" fill="{RED if hot else BAR}" class="bar" {delay(.1 + i * .04)}/>')
        bars.append(shape + f'<text x="{x + 28}" y="{base - h - 12:.1f}" class="m in" font-size="14" fill="{RED if hot else SUB}" text-anchor="middle" {delay(.4 + i * .04)}>{fmt(n)}</text>'
                    + label(x + 28, base + 30, mname(m), INK if hot else MUTE, 'middle') + (label(x + 28, base + 50, 'so far', MUTE, 'middle') if now else ''))
    svg('months', W, H, f'Contributions per month for the last 12 months; the best was {months[peak]} in {mname(peak, "%B %Y")}.',
        card(W, H) + header('Month by month', f'best: {mname(peak, "%B")}, {months[peak]}') + f'''
<line x1="{L}" y1="{base + .5}" x2="{R}" y2="{base + .5}" stroke="{RULE}"/>
{"".join(bars)}''', '.bar{transform-box:fill-box;transform-origin:bottom;animation:bar .9s cubic-bezier(.2,.7,.2,1) both}@keyframes bar{from{transform:scaleY(0)}}')

# ---------------------------------------------------------------- embed the fonts, subset to the glyphs each card uses
def face(family, path, text, weight):
    f = TTFont(path)
    s = subset.Subsetter(subset.Options(flavor='woff2', layout_features=['kern', 'liga']))
    s.populate(text=text)
    s.subset(f)
    b = io.BytesIO(); f.flavor = 'woff2'; f.save(b)
    return "@font-face{font-family:'%s';src:url(data:font/woff2;base64,%s) format('woff2');font-weight:%s}" % (family, base64.b64encode(b.getvalue()).decode(), weight)

def embed(svg_text):
    body = re.sub(r'<(style|title)>.*?</\1>', '', svg_text, flags=re.S)
    text = html.unescape(''.join(re.findall(r'>([^<>]+)<', body))) + ' …'
    used = {c for attr in re.findall(r'class="([^"]+)"', body) for c in attr.split()}
    faces = [face('PS', SANS, text, '100 700')] if 's' in used else []
    if 'm' in used: faces += [face('PM', path, text, w) for w, path in MONO.items()]
    return svg_text.replace('/*FONTS*/', ''.join(faces))

if __name__ == '__main__':
    hero()
    button('btn-x', 'X', '@' + X_HANDLE, False)
    button('btn-prs', 'Merged PRs', str(n_prs), True)
    button('btn-repos', 'Projects', '', False)
    upstream(); merges(); about(); projects(); activity(); months_card()
    os.makedirs('img', exist_ok=True)
    for f in os.listdir('img'):
        if f.endswith('.svg') and f[:-4] not in OUT: os.remove(f'img/{f}')
    for name, s in OUT.items():
        s = embed(s)
        with open(f'img/{name}.svg', 'w') as fh: fh.write(s)
        print(f'img/{name}.svg  {len(s) / 1024:.0f} KB')
    print(f'{today} · {cal["totalContributions"]} contributions · {n_prs} PRs merged into {n_repos} repos · {active} active days')
