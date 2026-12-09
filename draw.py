#!/usr/bin/env python3
# Draws the profile README: every card in img/ (dark and light, wide and phone-width versions) and README.md itself,
# from the config below and live GitHub data. Run: GH_TOKEN=... python draw.py  (pip install fonttools brotli).
# A nightly GitHub Action reruns it.
import base64, datetime as dt, html, io, json, logging, math, os, re, subprocess, urllib.parse, urllib.request
from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer
logging.getLogger('fontTools').setLevel(logging.ERROR)

# ---------------------------------------------------------------- about me (edit freely)
LOGIN = 'jaydeep-pipaliya'
NAME = 'Jaydeep Pipaliya'
X_HANDLE = 'jaydeeppipaliya'
INTRO = 'Full-stack engineer in Surat, India.'
ABOUT = ('I build web products end to end, from the React front to the Node.js and Python behind it. Most of my open '
         'source work is on TV and streaming apps: Nuvio on webOS and Tizen, and vega-app on Android.')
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
REGULAR = 10   # repos where at least this many PRs were merged count as "regular contributor"

# ---------------------------------------------------------------- look: flat, two themes, red means "merged pull requests"
THEMES = {'':       dict(BG='#131312', INK='#f2f0ec', SUB='#a19e98', RULE='#2b2a27', RED='#ff5a4e', ON_RED='#131312'),
          '-light': dict(BG='#ffffff', INK='#1b1a18', SUB='#5f5b55', RULE='#e2dfd9', RED='#d63a2a', ON_RED='#ffffff')}
BG = INK = SUB = RULE = RED = ON_RED = ''                                # set per theme by use()
W, L, R, NARROW, BODY, CAP, DATA = 1200, 48, 1152, False, 19.5, 18.5, 16 # set per layout by layout()
SANS = 'fonts/FamiljenGrotesk.woff2'                                     # variable weight, 400–700
MONO = 'fonts/IBMPlexMono-400.woff2'                                     # numbers, dates, line counts only
SEARCH = f'is:pr is:merged author:{LOGIN} -user:{LOGIN}'
SEARCH_URL = 'https://github.com/search?' + urllib.parse.urlencode({'q': SEARCH, 'type': 'pullrequests'})
PHONE = '(max-width: 600px)'                                             # when README serves the narrow cards

def use(theme): globals().update(THEMES[theme])
def layout(narrow):
    """Wide cards ship at about 0.65x in GitHub's column, phone cards at about 0.56x; these sizes keep text at 12px or more."""
    globals().update(dict(W=640, L=32, R=608, NARROW=True, BODY=22, CAP=21.5, DATA=18) if narrow
                     else dict(W=1200, L=48, R=1152, NARROW=False, BODY=19.5, CAP=18.5, DATA=16))

T = lambda s: html.escape(str(s), quote=False)
A = lambda s: html.escape(str(s))
fmt = lambda n: f'{n:,}'
day = lambda d: f'{d.day} {d:%b}'
plural = lambda n, w: f'{n} {w}{"" if n == 1 else "s"}'

def k(n):
    if n < 1000: return str(n)
    if n < 100_000: return f'{n / 1000:.1f}'.removesuffix('.0') + 'k'
    return f'{round(n / 1000)}k'

_metrics = {}
def tw(text, size, fam='s', wght=400):
    """Exact advance width of text in the embedded font, so layouts never collide."""
    if (fam, wght) not in _metrics:
        f = instancer.instantiateVariableFont(TTFont(SANS), {'wght': wght}) if fam == 's' else TTFont(MONO)
        _metrics[fam, wght] = (f.getBestCmap(), f['hmtx'].metrics, f['head'].unitsPerEm)
    cmap, hmtx, upm = _metrics[fam, wght]
    return sum(hmtx[cmap.get(ord(c), cmap[0x3f])][0] for c in text) * size / upm

def clip(text, size, width, fam='s', wght=400):
    if tw(text, size, fam, wght) <= width: return text
    while text and tw(text + '…', size, fam, wght) > width: text = text[:-1]
    return text.rstrip(' ,.:-') + '…'

def wrap(text, size, width, fam='s', wght=400, balanced=True):
    """Greedy wrap, then narrowed until the lines are as even as the line count allows (no orphans)."""
    def greedy(w):
        lines = ['']
        for word in text.split():
            t = f'{lines[-1]} {word}'.strip()
            if lines[-1] and tw(t, size, fam, wght) > w: lines.append(word)
            else: lines[-1] = t
        return lines
    lines = greedy(width)
    if not balanced or len(lines) == 1: return lines
    lo, hi = width / 2, width
    for _ in range(18):
        mid = (lo + hi) / 2
        if len(greedy(mid)) > len(lines): lo = mid
        else: hi = mid
    return greedy(hi)

def txt(x, y, s, size, color, fam='s', w=400, anchor='start', ls=0):
    return (f'<text x="{x:.1f}" y="{y:.1f}" class="{fam}" font-size="{size}"' + (f' font-weight="{w}"' if w != 400 else '')
            + (f' letter-spacing="{ls}"' if ls else '') + f' fill="{color}"' + (f' text-anchor="{anchor}"' if anchor != 'start' else '') + f'>{T(s)}</text>')

def repo_name(x, y, full, size, room, w=600):
    """owner/name with the owner quiet and the repo name in ink."""
    text = clip(full, size, room, 's', w)
    cut = min(len(full.split('/')[0]) + 1, len(text))
    return (f'<text x="{x:.1f}" y="{y:.1f}" class="s" font-size="{size}"><tspan fill="{SUB}">{T(text[:cut])}</tspan>'
            f'<tspan fill="{INK}" font-weight="{w}">{T(text[cut:])}</tspan></text>'), tw(text, size, 's', w)

def star(cx, cy, r, fill):
    pts = ' '.join(f'{cx + (r if i % 2 == 0 else r * .45) * math.cos(-math.pi / 2 + i * math.pi / 5):.1f},'
                   f'{cy + (r if i % 2 == 0 else r * .45) * math.sin(-math.pi / 2 + i * math.pi / 5):.1f}' for i in range(10))
    return f'<polygon points="{pts}" fill="{fill}"/>'

def stars_at(x, y, n): return star(x + 6, y - 5.5, 6, SUB) + txt(x + 17, y, k(n), DATA, SUB, 'm')
def stars_w(n): return 17 + tw(k(n), DATA, 'm')

def arrow(x, y, s, color, sw=1.7):
    """North-east arrow, drawn, with its top-left corner at x,y."""
    return (f'<path d="M{x:.1f} {y + s:.1f}L{x + s:.1f} {y:.1f}M{x + s * .3:.1f} {y:.1f}H{x + s:.1f}V{y + s * .7:.1f}" fill="none" '
            f'stroke="{color}" stroke-width="{sw}" stroke-linecap="round" stroke-linejoin="round"/>')

def rule(x1, y, x2): return f'<line x1="{x1:.1f}" y1="{y + .5:.1f}" x2="{x2:.1f}" y2="{y + .5:.1f}" stroke="{RULE}"/>'
def vrule(x, y1, y2): return f'<line x1="{x + .5:.1f}" y1="{y1:.1f}" x2="{x + .5:.1f}" y2="{y2:.1f}" stroke="{RULE}"/>'
def card(w, h, x=0): return f'<rect x="{x + .5}" y=".5" width="{w - 1}" height="{h - 1}" rx="14" fill="{BG}" stroke="{RULE}"/>'
def title(text): return txt(L, 72, text, 32, INK, w=600, ls=-.5)

OUT, THEME = {}, ''
def svg(name, w, h, aria, body):
    OUT[name + ('-narrow' if NARROW else '') + THEME] = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h:.0f}" width="{w}" height="{h:.0f}" role="img" aria-label="{A(aria)}">\n'
        f'<title>{T(aria)}</title>\n<style>/*FONTS*/\n.s{{font-family:\'FG\',-apple-system,\'Segoe UI\',Helvetica,Arial,sans-serif}}\n'
        f'.m{{font-family:\'PM\',ui-monospace,SFMono-Regular,Menlo,monospace}}</style>\n{body}\n</svg>\n')

# ---------------------------------------------------------------- live data
TOKEN = os.environ.get('GH_TOKEN') or subprocess.run(['gh', 'auth', 'token'], capture_output=True, text=True).stdout.strip()

def gql(query, **variables):
    req = urllib.request.Request('https://api.github.com/graphql', json.dumps({'query': query, 'variables': variables}).encode(),
                                 {'Authorization': f'bearer {TOKEN}', 'User-Agent': 'profile-cards'})
    with urllib.request.urlopen(req, timeout=60) as r: out = json.load(r)
    if out.get('errors'): raise SystemExit(out['errors'])
    return out['data']

me = gql('query($login: String!) { user(login: $login) { createdAt %s } }'
         % ' '.join(f'p{i}: repository(name: "{p[0]}") {{ stargazerCount pushedAt primaryLanguage {{ name }} }}' for i, p in enumerate(PROJECTS)),
         login=LOGIN)['user']

prs, after = [], None
while True:
    page = gql('''query($q: String!, $after: String) { search(query: $q, type: ISSUE, first: 100, after: $after) {
      pageInfo { hasNextPage endCursor }
      nodes { ... on PullRequest { title mergedAt additions deletions repository { nameWithOwner stargazerCount owner { login } } } } } }''',
               q=SEARCH, after=after)['search']
    prs += page['nodes']
    if not page['pageInfo']['hasNextPage']: break
    after = page['pageInfo']['endCursor']
prs.sort(key=lambda p: p['mergedAt'], reverse=True)

repos = {}
for p in prs:
    repos.setdefault(p['repository']['nameWithOwner'], {**p['repository'], 'prs': 0})['prs'] += 1
regular = sorted((r for r in repos.values() if r['prs'] >= REGULAR), key=lambda r: -r['prs'])
fixes = sorted((r for r in repos.values() if r['prs'] < REGULAR), key=lambda r: -r['stargazerCount'])
n_prs, n_repos = len(prs), len(repos)
up_stars = sum(r['stargazerCount'] for r in repos.values())
adds, dels = sum(p['additions'] for p in prs), sum(p['deletions'] for p in prs)
famous = [r['owner']['login'] for r in fixes[:3]]
since = dt.date.fromisoformat(me['createdAt'][:10])
today = dt.datetime.now(dt.timezone.utc).date()
PROOF = f'{n_prs} of my pull requests are merged into projects I don’t own, including {famous[0]}, {famous[1]} and {famous[2]}.'

# ---------------------------------------------------------------- hero: name, then one plain sentence with the proof
def hero():
    size, pitch = (60, 36) if NARROW else (86, 40)
    lines = [(t, INK) for t in wrap(INTRO, 28, R - L)] + [(t, SUB) for t in wrap(PROOF, 28, R - L)]
    top = 64 + size * .9
    body = txt(L - 3, top, NAME, size, INK, w=600, ls=-.03 * size)
    body += ''.join(txt(L, top + 66 + i * pitch, t, 28, c) for i, (t, c) in enumerate(lines))
    H = top + 66 + (len(lines) - 1) * pitch + 56
    svg('hero', W, H, f'{NAME}. {INTRO} {PROOF}', card(W, H) + body)

# ---------------------------------------------------------------- link buttons; each carries its own right margin so the row needs no spaces
def button(name, text, sub, primary, gap=12):
    lw, sw_ = tw(text, 16.5, 's', 500), (tw(sub, 16.5, 's') + 9 if sub else 0)
    w = round(20 + lw + sw_ + 14 + 12 + 20)
    fg, sc, bg, bd = (ON_RED, ON_RED, RED, RED) if primary else (INK, SUB, BG, RULE)
    svg(name, w + gap, 46, f'{text} {sub}'.strip(), f'''<rect x=".5" y=".5" width="{w - 1}" height="45" rx="10" fill="{bg}" stroke="{bd}"/>
<text x="20" y="29" class="s" font-size="16.5" font-weight="500" fill="{fg}">{T(text)}{f'<tspan font-weight="400" fill="{sc}" dx="9">{T(sub)}</tspan>' if sub else ''}</text>
{arrow(w - 32, 17, 11, fg)}''')

# ---------------------------------------------------------------- open source: the centre of the page
def upstream():
    cols, gap = (1, 0) if NARROW else (2, 48)
    cw = (R - L - gap * (cols - 1)) / cols
    body, y = title('Open source'), 114
    for line in wrap('Pull requests I wrote that maintainers merged into their own projects.', BODY, R - L):
        body += txt(L, y, line, BODY, SUB)
        y += BODY * 1.45
    figs = [(str(n_prs), 'pull requests merged', RED), (str(n_repos), 'repositories', INK),
            (k(up_stars), 'stars on those repos', INK), ('+' + k(adds), f'lines added, {k(dels)} removed', INK)]
    per_row = 2 if NARROW else 4
    col = (R - L) / per_row
    for i, (big, cap, color) in enumerate(figs):
        r, c = divmod(i, per_row)
        x, base = L + c * col + (28 if c else 0), y + 72 + r * 104
        if c: body += vrule(L + c * col, base - 56, base + 36)
        body += txt(x - 2, base, big, 58, color, w=600, ls=-1.6) + txt(x, base + 34, cap, CAP, SUB)
    y += 72 + (len(figs) // per_row - 1) * 104 + 76
    if regular:
        body += rule(L, y, R) + txt(L, y + 46, 'Regular contributor', BODY, INK, w=600)
        for i, r in enumerate(regular[:2]):
            c, row = i % cols, i // cols
            x, ry = L + c * (cw + gap), y + 96 + row * 90
            meta = f'{plural(r["prs"], "pull request")} merged'
            name, _ = repo_name(x, ry, r['nameWithOwner'], 27, cw - 10)
            body += name + txt(x, ry + 36, meta, CAP, SUB) + stars_at(x + tw(meta, CAP) + 18, ry + 36, r['stargazerCount'])
        y += 96 + (math.ceil(len(regular[:2]) / cols) - 1) * 90 + 74
    body += rule(L, y, R) + txt(L, y + 46, 'Fixes accepted by', BODY, INK, w=600)
    shown = fixes[:12]
    rows, pitch, top = math.ceil(len(shown) / cols), CAP * 2.9, y + 66
    for i, r in enumerate(shown):
        c, row = divmod(i, rows)
        x, ry = L + c * (cw + gap), top + row * pitch
        count = plural(r['prs'], 'PR')
        room = cw - tw(count, CAP) - stars_w(r['stargazerCount']) - 40
        name, nw = repo_name(x, ry + pitch * .64, r['nameWithOwner'], CAP, room, 500)
        body += name + stars_at(x + nw + 14, ry + pitch * .64, r['stargazerCount']) + txt(x + cw, ry + pitch * .64, count, CAP, SUB, anchor='end')
        if row < rows - 1: body += rule(x, ry + pitch - 1, x + cw)
    H = top + rows * pitch + 26
    svg('upstream', W, H, f'Open source: {n_prs} pull requests merged into {n_repos} repositories with {k(up_stars)} stars between them, '
        f'+{fmt(adds)} and −{fmt(dels)} lines.', card(W, H) + body)

# ---------------------------------------------------------------- recently merged: a table when wide, two-line rows on a phone
def merges():
    n = 6
    body = title('Recently merged')
    lines_of = lambda p: f'+{k(p["additions"])}  −{k(p["deletions"])}'
    data = lambda x, y, s, anchor='start': (f'<text x="{x:.1f}" y="{y:.1f}" class="m" font-size="{DATA}" fill="{SUB}"'
                                            + (f' text-anchor="{anchor}"' if anchor != 'start' else '') + f' xml:space="preserve">{T(s)}</text>')
    if NARROW:
        top, pitch = 96, 104
        for i, p in enumerate(prs[:n]):
            y = top + i * pitch + 40
            d, lines = day(dt.date.fromisoformat(p['mergedAt'][:10])), lines_of(p)
            dx = tw('30 Mar', DATA, 'm') + 18
            name, _ = repo_name(L + dx, y, p['repository']['nameWithOwner'], CAP, R - L - dx - tw(lines, DATA, 'm') - 24, 500)
            body += data(L, y, d) + name + data(R, y, lines, 'end')
            body += txt(L, y + 36, clip(p['title'], BODY, R - L), BODY, INK)
            if i < n - 1: body += rule(L, top + (i + 1) * pitch - 1, R)
        H = top + n * pitch + 16
    else:
        top, pitch = 128, 58
        cols = (L, L + 96, L + 400)
        body += txt(cols[0], top - 16, 'Date', CAP, SUB) + txt(cols[1], top - 16, 'Repository', CAP, SUB) + txt(cols[2], top - 16, 'Pull request', CAP, SUB)
        body += txt(R, top - 16, 'Lines', CAP, SUB, anchor='end') + rule(L, top - 1, R)
        for i, p in enumerate(prs[:n]):
            y, lines = top + i * pitch + 37, lines_of(p)
            name, _ = repo_name(cols[1], y, p['repository']['nameWithOwner'], CAP, cols[2] - cols[1] - 24, 500)
            body += data(cols[0], y, day(dt.date.fromisoformat(p['mergedAt'][:10]))) + name
            body += txt(cols[2], y, clip(p['title'], BODY, R - cols[2] - tw(lines, DATA, 'm') - 40), BODY, INK) + data(R, y, lines, 'end')
            if i < n - 1: body += rule(L, top + (i + 1) * pitch - 1, R)
        H = top + n * pitch + 22
    svg('merges', W, H, 'Recently merged: ' + '; '.join(f'{p["repository"]["nameWithOwner"]}: {p["title"]}' for p in prs[:n]), card(W, H) + body)

# ---------------------------------------------------------------- about: a paragraph, what I'm on now, and the stack (beside it, or below on a phone)
def about():
    facts = [('On GitHub', f'since {since:%B %Y}')] + FACTS
    key_w = max(tw(key, CAP) for key, _ in facts) + 28
    val_w = max(tw(val, BODY) for _, val in facts)
    kx = L if NARROW else min(640, R - key_w - val_w)                    # the stack column is as wide as its longest line
    vx, text_w = kx + key_w, (R - L if NARROW else kx - 84 - L)
    body, y = title('About'), 136
    for line in wrap(ABOUT, 24, text_w):
        body += txt(L, y, line, 24, INK)
        y += 35
    y += 34
    body += txt(L, y, 'Now', BODY, INK, w=600)
    for t in NOW:
        for line in wrap(t, BODY, text_w, balanced=False):
            y += BODY * 1.5
            body += txt(L, y, line, BODY, SUB)
    fy = y + 36 if NARROW else 98
    if NARROW: body += rule(L, fy, R)
    for i, (key, val) in enumerate(facts):
        vals = wrap(val, BODY, R - vx, balanced=False)
        body += txt(kx, fy + 34, key, CAP, SUB) + ''.join(txt(vx, fy + 34 + j * BODY * 1.4, v, BODY, INK) for j, v in enumerate(vals))
        fy += 54 + (len(vals) - 1) * BODY * 1.4
        if i < len(facts) - 1: body += rule(kx, fy - 1, R)
    H = max(y, fy) + (24 if NARROW else 40)
    if not NARROW: body += vrule(kx - 44, 108, H - 40)
    svg('about', W, H, f'About: {ABOUT} Now: ' + '; '.join(NOW) + '. ' + '; '.join(f'{a}: {b}' for a, b in facts) + '.', card(W, H) + body)

# ---------------------------------------------------------------- projects: one card each, drawn with half a gutter on the inside edge
def projects():
    desc_lines = max(len(wrap(p, BODY, 484)) for _, _, p in PROJECTS)      # every card in the grid gets the same height
    for i, (repo, kind, pitch) in enumerate(PROJECTS):
        r = me[f'p{i}']
        lang = (r['primaryLanguage'] or {'name': 'Code'})['name']
        pushed = dt.date.fromisoformat(r['pushedAt'][:10])
        aria = f'{repo}: {pitch} ({kind}, {lang})'
        if NARROW:                                              # half a phone column: just the name and what it is
            cw, H, gutter = 340, 150, 8
            ox = gutter if i % 2 else 0
            body = card(cw, H, ox) + f'<g transform="translate({ox} 0)">' + txt(26, 66, clip(repo, 34, cw - 52, 's', 600), 34, INK, w=600, ls=-1)
            body += txt(28, 108, kind, 22, SUB) + arrow(cw - 46, 90, 16, INK, 2.2) + '</g>'
            svg(f'proj-{repo.lower()}', cw + gutter, H, aria, body)
            continue
        cw, gutter, lh = 580, 11, BODY * 1.45
        foot = 128 + (desc_lines - 1) * lh + 34
        H = foot + 78
        ox = gutter if i % 2 else 0
        body = card(cw, H, ox) + f'<g transform="translate({ox} 0)">' + txt(46, 84, repo, 36, INK, w=600, ls=-1)
        if r['stargazerCount']: body += stars_at(532 - stars_w(r['stargazerCount']), 82, r['stargazerCount'])
        body += ''.join(txt(48, 128 + j * lh, t, BODY, SUB) for j, t in enumerate(wrap(pitch, BODY, 484)))
        body += rule(48, foot, 532) + txt(48, foot + 40, f'{kind}, {lang}, updated {pushed:%b %Y}', CAP, SUB) + arrow(518, foot + 27, 13, INK) + '</g>'
        svg(f'proj-{repo.lower()}', cw + gutter, H, aria, body)

# ---------------------------------------------------------------- README: generated, so the alt text always carries the same numbers
def readme():
    def pic(name, alt, attr='width="100%"', href=None, narrow=True):
        src = lambda media, file: f'<source media="{media}" srcset="img/{file}.svg">'
        img = ('<picture>' + (src(f'(prefers-color-scheme: dark) and {PHONE}', f'{name}-narrow') if narrow else '')
               + src('(prefers-color-scheme: dark)', name) + (src(PHONE, f'{name}-narrow-light') if narrow else '')
               + f'<img src="img/{name}-light.svg" {attr} alt="{A(alt)}"></picture>')
        return f'<a href="{A(href)}">{img}</a>' if href else img
    x = f'https://x.com/{X_HANDLE}'
    button = lambda name, alt, href: pic(name, alt, 'height="44"', href, narrow=False)
    projects = [pic(f'proj-{repo.lower()}', f'{repo}: {pitch}', 'width="50%"', f'https://github.com/{LOGIN}/{repo}') for repo, _, pitch in PROJECTS]
    parts = [
        pic('hero', f'{NAME}. {INTRO} {PROOF}'),
        button('btn-prs', f'{n_prs} merged pull requests', SEARCH_URL) + button('btn-x', f'X @{X_HANDLE}', x)
        + button('btn-repos', 'All repositories', f'https://github.com/{LOGIN}?tab=repositories&type=source'),
        pic('upstream', f'Open source: {n_prs} pull requests merged into {n_repos} repositories with {k(up_stars)} stars between them. '
            f'Regular contributor to ' + ', '.join(f'{r["nameWithOwner"]} ({r["prs"]})' for r in regular)
            + f'. Fixes accepted by {", ".join(r["nameWithOwner"] for r in fixes)}.', href=SEARCH_URL),
        pic('merges', 'Recently merged: ' + '; '.join(f'{p["repository"]["nameWithOwner"]}, {p["title"]}' for p in prs[:6]),
            href=SEARCH_URL + '&s=updated&o=desc'),
        f'<a href="{A(SEARCH_URL)}">All {n_prs} merged pull requests</a>',
        pic('about', f'About: {ABOUT} Now: ' + '; '.join(NOW) + '.'),
        projects[0] + projects[1],
        projects[2] + projects[3],
        f'Say hi on <a href="{x}">X</a>.<br><sub>Drawn by <a href="draw.py">draw.py</a> from live GitHub data, last updated {day(today)} {today.year}.</sub>',
    ]
    with open('README.md', 'w') as fh: fh.write('\n\n'.join(f'<p>{p}</p>' for p in parts) + '\n')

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
    used = {c for attr in re.findall(r'class="([^"]+)"', body) for c in attr.split()}
    text = lambda cls: html.unescape(''.join(re.findall(r'class="%s"[^>]*>([^<]*)<' % cls, body) + re.findall(r'<tspan[^>]*>([^<]*)<', body))) + ' …'
    faces = [face('FG', SANS, text('s'), '400 700')] if 's' in used else []
    if 'm' in used: faces.append(face('PM', MONO, text('m'), '400'))
    return svg_text.replace('/*FONTS*/', ''.join(faces))

if __name__ == '__main__':
    for THEME in THEMES:
        use(THEME)
        layout(False)
        button('btn-prs', 'Merged PRs', str(n_prs), True)
        button('btn-x', 'X', '@' + X_HANDLE, False)
        button('btn-repos', 'All repositories', '', False, gap=0)
        for narrow in (False, True):
            layout(narrow)
            hero(); upstream(); merges(); about(); projects()
    os.makedirs('img', exist_ok=True)
    for f in os.listdir('img'):
        if f.endswith('.svg') and f[:-4] not in OUT: os.remove(f'img/{f}')
    for name, s in OUT.items():
        with open(f'img/{name}.svg', 'w') as fh: fh.write(embed(s))
    readme()
    print(f'{len(OUT)} cards + README · {n_prs} PRs merged into {n_repos} repos · {len(regular)} regular, {len(fixes)} fixes')
