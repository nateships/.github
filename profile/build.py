#!/usr/bin/env python3
"""Render the profile page pictures (profile/assets/*.svg) from live GitHub data.

hero: the login spelled on the contribution calendar, a delivery pipeline, and
the last 52 weeks. shipped: a split-flap board of the latest releases.
project: one card for each project in PROJECTS.

Uses only the standard library. Reads GITHUB_TOKEN. Private contributions
appear when the token belongs to the profile owner, or when the profile
setting "Include private contributions on my profile" is on.
"""
import datetime as dt
import html
import json
import os
import random
import re
import sys
import urllib.error
import urllib.request

LOGIN = "nateships"
API = "https://api.github.com"
OUT = os.path.join(os.path.dirname(__file__), "assets")
WEEKS = 52

TOKEN = os.environ.get("GITHUB_TOKEN")
HEADERS = {"Accept": "application/vnd.github+json", "User-Agent": LOGIN}
if TOKEN:
    HEADERS["Authorization"] = f"Bearer {TOKEN}"


def get(path, default=None):
    req = urllib.request.Request(API + path, headers=HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return default
        raise


def graphql(query):
    if not TOKEN:
        return None
    body = json.dumps({"query": query}).encode()
    req = urllib.request.Request(API + "/graphql", data=body, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=60) as r:
        out = json.load(r)
    if out.get("errors"):
        print(out["errors"], file=sys.stderr)
    return out.get("data")


def streaks(days):
    """days: list of (date, count) oldest first. Returns (current, longest)."""
    longest = run = 0
    for _, n in days:
        run = run + 1 if n else 0
        longest = max(longest, run)
    current = 0
    tail = days[:-1] if days and days[-1][1] == 0 else days  # today may still be empty
    for _, n in reversed(tail):
        if not n:
            break
        current += 1
    return current, longest


def contributions():
    to = dt.datetime.now(dt.timezone.utc)
    frm = to - dt.timedelta(days=WEEKS * 7 - 1)
    span = 'from:"%s", to:"%s"' % (frm.strftime("%Y-%m-%dT00:00:00Z"), to.strftime("%Y-%m-%dT%H:%M:%SZ"))
    data = graphql("""{ user(login:"%s"){ contributionsCollection(%s){
        totalCommitContributions totalPullRequestContributions
        totalIssueContributions totalPullRequestReviewContributions
        restrictedContributionsCount
        contributionCalendar{ totalContributions weeks{ contributionDays{ date contributionCount } } } } } }"""
                   % (LOGIN, span))
    if not data:
        return None
    c = data["user"]["contributionsCollection"]
    calendar = [[d["contributionCount"] for d in w["contributionDays"]]
                for w in c["contributionCalendar"]["weeks"]]
    weeks = c["contributionCalendar"]["weeks"][-WEEKS:]
    days = [(d["date"], d["contributionCount"]) for w in weeks for d in w["contributionDays"]]

    # Aliased queries give the private share of every week. GraphQL caps the
    # work per request, so ask for 13 weeks at a time.
    per = {}
    for start in range(0, len(weeks), 13):
        fields = []
        for i, w in enumerate(weeks[start:start + 13], start):
            a, b = w["contributionDays"][0]["date"], w["contributionDays"][-1]["date"]
            fields.append('w%d: contributionsCollection(from:"%sT00:00:00Z", to:"%sT23:59:59Z"){ restrictedContributionsCount }'
                          % (i, a, b))
        data = graphql('{ user(login:"%s"){ %s } }' % (LOGIN, " ".join(fields)))
        per.update((data or {}).get("user") or {})

    series = []
    for i, w in enumerate(weeks):
        total = sum(d["contributionCount"] for d in w["contributionDays"])
        private = min(total, (per.get(f"w{i}") or {}).get("restrictedContributionsCount", 0))
        series.append((w["contributionDays"][0]["date"], total - private, private))

    return dict(
        calendar=calendar,
        weeks=series,
        total=c["contributionCalendar"]["totalContributions"],
        private=c["restrictedContributionsCount"],
        commits=c["totalCommitContributions"],
        prs=c["totalPullRequestContributions"],
        issues=c["totalIssueContributions"],
        reviews=c["totalPullRequestReviewContributions"],
        streak=streaks(days),
    )


def fetch():
    user = get(f"/users/{LOGIN}")
    repos = {}
    releases = []
    for r in get(f"/users/{LOGIN}/repos?type=owner&per_page=100&sort=pushed"):
        if r["fork"] or r["archived"] or r["private"]:
            continue
        rel = get(f"/repos/{LOGIN}/{r['name']}/releases/latest")
        if rel:
            releases.append((rel["published_at"], r["name"], rel["tag_name"]))
        repos[r["name"]] = dict(stars=r["stargazers_count"], language=r["language"],
                                tag=rel["tag_name"] if rel else None)
    releases.sort(reverse=True)
    return user, contributions(), releases, repos


# --- look -------------------------------------------------------------------

THEMES = {
    "dark": dict(
        panel="#0d1117", border="#30363d", text="#c9d1d9", strong="#f0f6fc", dim="#8b949e", prompt="#7ee787",
        public="#2ea043", private="#1f6feb", name=("#3fb950", "#58a6ff"), glint="#ffffff",
        levels=("#161b22", "#142a20", "#163624", "#184229"), wire="#3a4350", node="#161b22",
        cell="#1b222c", flap="#ffd866", scene="#111823", dot="#263040", window="#1c2430", bar="#2b3543"),
    "light": dict(
        panel="#ffffff", border="#d0d7de", text="#1f2328", strong="#1f2328", dim="#59636e", prompt="#1a7f37",
        public="#1a7f37", private="#0969da", name=("#1a7f37", "#0969da"), glint="#a5d8ff",
        levels=("#eff1f4", "#dff3e4", "#cfeed7", "#bfe8ca"), wire="#c3cbd4", node="#f6f8fa",
        cell="#24292f", flap="#ffe08a", scene="#f3f6fa", dot="#d5dce4", window="#ffffff", bar="#dde3ea"),
}

GAP = 10             # space between pictures on the page
FONT = "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"
LANG = {"Go": "#00add8", "Swift": "#f05138", "TypeScript": "#3178c6", "JavaScript": "#f1e05a",
        "Shell": "#89e051", "HCL": "#844fba", "Python": "#3572a5", "Rust": "#dea584", "Blood": "#c0152f"}

# The base state of every picture is its finished state, and motion only
# animates towards it. With reduced motion the finished picture is shown.
BASE_CSS = """
text{white-space:pre}
@keyframes blink{50%{opacity:.2}}
.blink{animation:blink 2.4s ease-in-out infinite}
"""
STILL_CSS = "@media (prefers-reduced-motion:reduce){*{animation:none!important}.moving{display:none}}"


def esc(s):
    return html.escape(str(s))


def svg(w, h, title, css, body, defs=""):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
            f'role="img" font-family="{FONT}">\n<title>{esc(title)}</title>\n'
            f'<style>{BASE_CSS}{css}{STILL_CSS}</style>\n<defs>{defs}</defs>\n{body}\n</svg>\n')


def mix(a, b, f):
    """The color at fraction f between two #rrggbb colors."""
    return "#" + "".join(f"{round(int(a[i:i + 2], 16) * (1 - f) + int(b[i:i + 2], 16) * f):02x}" for i in (1, 3, 5))


# --- hero -------------------------------------------------------------------

# Nine letters of 5 columns with 8 gaps are 53 columns by 7 rows, which is
# exactly the shape of a GitHub contribution calendar.
GLYPHS = {
    "N": "10001 11001 10101 10011 10001 10001 10001",
    "A": "01110 10001 10001 11111 10001 10001 10001",
    "T": "11111 00100 00100 00100 00100 00100 00100",
    "E": "11111 10000 10000 11110 10000 10000 11111",
    "S": "01111 10000 10000 01110 00001 00001 11110",
    "H": "10001 10001 10001 11111 10001 10001 10001",
    "I": "11111 00100 00100 00100 00100 00100 11111",
    "P": "11110 10001 10001 11110 10000 10000 10000",
}


def calendar(contrib, x0, y0, width, t):
    """The real contribution calendar, with the login lit up on it."""
    cols = len(LOGIN) * 6 - 1
    pitch = width / cols
    side = pitch * .8
    days = contrib["calendar"][-cols:]
    days = [[]] * (cols - len(days)) + days
    peak = sorted(n for week in days for n in week if n) or [1]
    cuts = [peak[len(peak) * k // 3] for k in (1, 2)]
    out = []
    for c in range(cols):
        letter, col = divmod(c, 6)
        rows = GLYPHS[LOGIN[letter].upper()].split()
        color = mix(*t["name"], c / (cols - 1))
        cells = []
        for r in range(7):
            n = days[c][r] if r < len(days[c]) else 0
            quiet = t["levels"][0 if not n else 1 + sum(n > cut for cut in cuts)]
            lit = col < 5 and rows[r][col] == "1"
            cells.append(f'<rect class="{"lit" if lit else "day"}" x="{x0 + c * pitch:.1f}" y="{y0 + r * pitch:.1f}" '
                         f'width="{side:.1f}" height="{side:.1f}" rx="{side * .2:.1f}" fill="{color if lit else quiet}"/>')
        out.append(f'<g class="col" style="--d:{c * .028:.2f}s;--c:{color}">{"".join(cells)}</g>')
    return "".join(out), 7 * pitch


def pipeline(w, y, base, releases, t, phone):
    """Commits leave their branches, pass the checks, and ship."""
    X = dict(b=132, bw=54, f=212, fw=62, s=302, sw=56, end=w - 20) if phone else dict(b=282, bw=82, f=430, fw=86, s=584, sw=90, end=w - 24)
    s0, lane = 24, 26
    size = 11 if phone else 13
    ex = X["b"] - (14 if phone else 34)                         # where branches are merged
    trunk = f"M{s0} {y}H{X['b']}"
    up = f"M{s0} {y}C{s0 + 22} {y} {s0 + 14} {y - lane} {s0 + 36} {y - lane}H{ex - 36}C{ex - 14} {y - lane} {ex - 22} {y} {ex} {y}H{X['b']}"
    mid0, mid1 = s0 + (ex - s0) * .3, ex - (ex - s0) * .08
    down = f"M{s0} {y}H{mid0:.0f}C{mid0 + 18:.0f} {y} {mid0 + 10:.0f} {y + lane} {mid0 + 28:.0f} {y + lane}H{mid1 - 28:.0f}C{mid1 - 10:.0f} {y + lane} {mid1 - 18:.0f} {y} {mid1:.0f} {y}H{X['b']}"

    def fan(k):
        a, b, c, d = X["b"] + X["bw"], X["f"], X["f"] + X["fw"], X["s"]
        yy = y + k * lane
        return (f"M{a} {y}C{(a + b) / 2:.0f} {y} {(a + b) / 2:.0f} {yy} {b} {yy}",
                f"M{c} {yy}C{(c + d) / 2:.0f} {yy} {(c + d) / 2:.0f} {y} {d} {y}")

    r = 16
    out_y = base
    tail = f"M{X['s'] + X['sw']} {y}H{X['end'] - r}Q{X['end']} {y} {X['end']} {y + r}V{out_y - r}Q{X['end']} {out_y} {X['end'] - r} {out_y}"
    wires = [trunk, up, down, tail] + [p for k in (-1, 0, 1) for p in fan(k)]
    svgs = [f'<path d="{"".join(wires)}" fill="none" stroke="{t["wire"]}" stroke-width="2"/>']
    # commits on the branches
    dots = [(s0, y), ((s0 + ex) / 2, y - lane), ((mid0 + mid1) / 2, y + lane), (ex, y)]
    if not phone:
        dots += [(s0 + 44, y - lane), (ex - 44, y - lane), (s0 + 62, y)]
    svgs += [f'<circle cx="{a:.0f}" cy="{b}" r="4" fill="{t["panel"]}" stroke="{t["dim"]}" stroke-width="2"/>' for a, b in dots]

    # Packets run under the boxes, so a check seems to swallow and release them.
    packets = []
    first = (up, trunk, down)
    for i in range(9 if not phone else 6):
        k = (i * 2) % 3 - 1
        a, b = fan(k)
        yy = y + k * lane
        path = (first[i % 3] + f"H{X['b'] + X['bw']}" + a[a.index("C"):] + f"H{X['f'] + X['fw']}" + b[b.index("C"):]
                + f"H{X['s'] + X['sw']}" + tail[tail.index("H"):] + f"H{s0 + 30}")
        color = t["private"] if i % 3 else t["public"]
        packets.append(f'<rect x="-4.5" y="-4.5" width="9" height="9" rx="2" fill="{color}">'
                       f'<animateMotion dur="9s" begin="{-9 * i / (6 if phone else 9):.2f}s" repeatCount="indefinite" path="{path}"/></rect>')
    svgs.append(f'<g class="moving">{"".join(packets)}</g>')

    def box(x, yy, bw, bh, label, delay):
        cy = yy + size * .35
        return (f'<rect x="{x}" y="{yy - bh / 2}" width="{bw}" height="{bh}" rx="6" fill="{t["node"]}" stroke="{t["wire"]}" stroke-width="1.5"/>'
                f'<rect class="ok" x="{x}" y="{yy - bh / 2}" width="{bw}" height="{bh}" rx="6" fill="{t["public"]}" fill-opacity=".16" '
                f'stroke="{t["public"]}" stroke-width="1.5" style="animation-delay:{delay}s"/>'
                f'<path d="M{x + 9} {yy}l3 3.500l6 -7" fill="none" stroke="{t["name"][0]}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>'
                f'<text x="{x + 22}" y="{cy:.1f}" font-size="{size - 1 if bh < 24 else size}" fill="{t["text"]}">{label}</text>')

    svgs.append(box(X["b"], y, X["bw"], 30, "ci" if phone else "build", 0))
    for k, label in ((-1, "lint"), (0, "test"), (1, "scan")):
        svgs.append(box(X["f"], y + k * lane, X["fw"], 22, label, .35 + (k + 1) * .15))
    sx, sw_ = X["s"], X["sw"]
    svgs.append(f'<rect class="moving ring" x="{sx}" y="{y - 20}" width="{sw_}" height="40" rx="9" fill="none" stroke="{t["name"][1]}" stroke-width="2"/>'
                f'<rect class="moving ring" x="{sx}" y="{y - 20}" width="{sw_}" height="40" rx="9" fill="none" stroke="{t["name"][0]}" stroke-width="2" style="animation-delay:1s"/>'
                f'<rect x="{sx}" y="{y - 20}" width="{sw_}" height="40" rx="9" fill="url(#ship)"/>'
                f'<text x="{sx + sw_ / 2}" y="{y + 5.5}" text-anchor="middle" font-size="{size + 3}" font-weight="800" fill="#fff">ship</text>')
    if not phone:                                               # real tags leave the ship step
        for i, (_, repo, tag) in enumerate(releases[:3]):
            label = f"{repo} {tag}"
            svgs.append(f'<text class="tag{" t0" if i == 0 else ""}" x="{sx + sw_ + 18}" y="{y - 12}" font-size="12" fill="{t["strong"]}" '
                        f'opacity="{1 if i == 0 else 0}" style="animation-delay:{i * 3}s">{esc(label)}</text>')
    return "".join(svgs)


def weekly(weeks, x, w, top, base, t):
    """Stacked weekly bars: public from the baseline, private on top."""
    n = len(weeks)
    pitch = w / n
    bw = pitch - 2.5
    most = max(a + b for _, a, b in weeks) or 1
    scale = (base - top - 4) / most
    out, last = [], None
    for k, (date, pub, prv) in enumerate(weeks):
        bx = x + k * pitch
        a, b = pub * scale, prv * scale
        rects = ""
        if a >= 1:
            rects += f'<rect x="{bx:.1f}" y="{base - 4 - a:.1f}" width="{bw:.1f}" height="{a:.1f}" rx="1.5" fill="{t["public"]}"/>'
        if b >= 1:
            yy = base - 4 - a - b - (1.5 if a >= 1 else 0)
            rects += f'<rect x="{bx:.1f}" y="{yy:.1f}" width="{bw:.1f}" height="{b:.1f}" rx="1.5" fill="{t["private"]}"/>'
        if rects:
            out.append(f'<g class="bar" style="transform-origin:0 {base - 4}px;animation-delay:{1.8 + (n - k) * 1.4 / n:.2f}s">{rects}</g>')
        if date[:7] != last and last is not None and k < n - 1:
            out.append(f'<text x="{bx:.1f}" y="{base + 16}" font-size="10" fill="{t["dim"]}">{dt.date.fromisoformat(date).strftime("%b")}</text>')
        last = date[:7]
    return "".join(out)


def hero(user, contrib, releases, theme, phone):
    t = THEMES[theme]
    w = 440 if phone else 880
    weeks = contrib["weeks"][-26:] if phone else contrib["weeks"]
    command = "git push origin main"
    who = [user.get("name") or LOGIN] + [user[k] for k in ("location", "company") if user.get(k)]
    if user.get("blog"):
        who.append(user["blog"].replace("https://", "").rstrip("/"))
    out = [f'<text x="24" y="36" font-size="14" fill="{t["prompt"]}">~ $</text>'
           f'<text class="typed" x="58" y="36" font-size="14" fill="{t["strong"]}">{command}</text>']
    if phone:
        out.append(f'<text x="24" y="60" font-size="12.5" fill="{t["dim"]}">{esc(" · ".join(who))}</text>')
    else:
        out.append(f'<text x="{w - 24}" y="36" text-anchor="end" font-size="13" fill="{t["dim"]}">{esc(" · ".join(who))}</text>')
    cal_y = 72 if phone else 52
    cells, cal_h = calendar(contrib, 24, cal_y, w - 46 if phone else 500, t)
    out.append(cells)

    streak, longest = contrib["streak"]
    updated = dt.datetime.now(dt.timezone.utc).strftime("%b %-d, %Y")
    stats = [(f'{contrib["total"]:,}', "last 52w", None),
             (f'{contrib["total"] - contrib["private"]:,}', "public", "public"),
             (f'{contrib["private"]:,}', "private", "private"),
             (f"{streak} days", "streak", None),
             (f"{longest} days", "best streak", None),
             (updated, "last build", None)]
    if phone:                                                   # one row under the calendar
        spots = [(x, cal_y + cal_h + 22) for x in (24, 126, 226, 334)]
    else:                                                       # two rows beside it
        spots = [(x, cal_y + 12 + row * 37) for row in (0, 1) for x in (556, 656, 756)]
    for (big, small, key), (x, y) in zip(stats, spots):
        if key:
            out.append(f'<rect x="{x}" y="{y - 10:.1f}" width="10" height="10" rx="2" fill="{t[key]}"/>')
        out.append(f'<text x="{x + (15 if key else 0)}" y="{y:.1f}" font-size="14" font-weight="700" fill="{t["strong"]}">{esc(big)}</text>'
                   f'<text x="{x}" y="{y + 15:.1f}" font-size="10.5" fill="{t["dim"]}">{esc(small)}</text>')

    pipe_y = round(cal_y + cal_h + (88 if phone else 48))
    base = pipe_y + (100 if phone else 98)
    h = base + 26
    out.append(weekly(weeks, 24, w - 48 - 24, pipe_y + 42, base, t))
    out.append(f'<path d="M24 {base}H{w - (36 if phone else 40)}" stroke="{t["wire"]}" stroke-width="2"/>')
    out.append(pipeline(w, pipe_y, base, releases, t, phone))

    css = f"""
@keyframes type{{from{{clip-path:inset(0 100% 0 0)}}}}
.typed{{animation:type .9s steps({len(command)},end) .2s backwards}}
@keyframes lit{{from{{fill:{t["levels"][0]}}}40%{{fill:{t["glint"]}}}}}
@keyframes glint{{0%,9%,100%{{fill:var(--c)}}3%{{fill:{t["glint"]}}}}}
.lit{{animation:lit .7s ease-out calc(1s + var(--d)) backwards,glint 9s linear calc(5s + var(--d)) infinite}}
@keyframes grow{{from{{transform:scaleY(0)}}}}
.bar{{animation:grow .6s cubic-bezier(.2,.8,.2,1) backwards}}
@keyframes ok{{0%,30%,100%{{opacity:1}}60%{{opacity:.25}}}}
.ok{{animation:ok 2s ease-in-out infinite}}
@keyframes ring{{from{{transform:none;opacity:.8}}to{{transform:scale(1.35,1.6);opacity:0}}}}
.ring{{animation:ring 2s ease-out infinite;transform-box:fill-box;transform-origin:center}}
@keyframes tag{{0%{{opacity:0;transform:translateX(-14px)}}5%,28%{{opacity:1;transform:none}}33%,100%{{opacity:0;transform:translateX(14px)}}}}
.tag{{animation:tag {3 * max(1, min(3, len(releases)))}s ease-in-out infinite backwards}}
"""
    if len(releases) != 3:                                      # the keyframe percentages assume three tags
        css += ".tag{animation:none}"
    defs = f'<linearGradient id="ship"><stop offset="0" stop-color="{t["public"]}"/><stop offset="1" stop-color="{t["private"]}"/></linearGradient>'
    frame = f'x=".5" y=".5" width="{w - 1}" height="{h - 1}" rx="12"'
    body = f'<rect {frame} fill="{t["panel"]}" stroke="{t["border"]}"/>{"".join(out)}'
    return svg(w, h + GAP, f"{LOGIN}: shipping code", css, body, defs)


# --- shipped board -------------------------------------------------------

FLAPS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"


def shipped(releases, theme, phone):
    """A split-flap board of the latest releases. It flips again every 20 seconds."""
    t = THEMES[theme]
    rng = random.Random(7)
    now = dt.datetime.now(dt.timezone.utc)
    w = 440 if phone else 880
    cw, ch = (14.2, 22) if phone else (15.5, 21)
    cols = [("PROJECT", 13), ("VERSION", 8), ("DATE", 6)] + ([] if phone else [("STATUS", 7)])
    gap = 9 if phone else 24
    table = sum(n for _, n in cols) * cw + gap * (len(cols) - 1)
    pad = (w - table) / 2 if phone else w - 24 - table          # the title sits above the table, or left of it
    row_h = ch + 6
    y0 = 58 if phone else 32
    h = y0 + row_h * len(releases) + 6
    tx, ty = (pad, 26) if phone else (24, 36)
    out = [f'<rect x=".5" y=".5" width="{w - 1}" height="{h - 1}" rx="12" fill="{t["panel"]}" stroke="{t["border"]}"/>',
           f'<text x="{tx:.1f}" y="{ty}" font-size="16" font-weight="800" letter-spacing="3" fill="{t["strong"]}">SHIPPED</text>']
    if not phone:
        out.append(f'<text x="24" y="58" font-size="11.5" fill="{t["dim"]}">latest releases,</text>'
                   f'<text x="24" y="74" font-size="11.5" fill="{t["dim"]}">live from GitHub</text>')
    x = pad
    starts = []
    for name, n in cols:
        starts.append(x)
        out.append(f'<text x="{x:.1f}" y="{y0 - 9}" font-size="10" letter-spacing="1" fill="{t["dim"]}">{name}</text>')
        x += n * cw + gap
    for r, (date, repo, tag) in enumerate(releases):
        when = dt.datetime.fromisoformat(date.replace("Z", "+00:00"))
        fields = [repo, tag, when.strftime("%b %d"), "NEW" if (now - when).days < 14 else "LIVE"]
        y = y0 + r * row_h
        for (_, n), x, text in zip(cols, starts, fields):
            text = text.upper()
            text = (text if len(text) <= n else text[:n - 1] + "…").ljust(n)
            for k, char in enumerate(text):
                cx = x + k * cw
                out.append(f'<rect x="{cx + .8:.1f}" y="{y}" width="{cw - 1.6:.1f}" height="{ch}" rx="2.5" fill="{t["cell"]}"/>')
                if char == " ":
                    continue
                delay = .3 + r * .35 + (x - pad) / table + k * .05
                at = f'x="{cx + cw / 2:.1f}" y="{y + ch * .71:.1f}"'
                for g in range(2):
                    out.append(f'<text class="g" {at} opacity="0" style="animation-delay:{delay + g * .13:.2f}s">{rng.choice(FLAPS)}</text>')
                out.append(f'<text class="f" {at} style="animation-delay:{delay:.2f}s">{esc(char)}</text>')
        split = "".join(f"M{x + k * cw + .8:.1f} {y + ch / 2}h{cw - 1.6:.1f}" for (_, n), x in zip(cols, starts) for k in range(n))
        out.append(f'<path d="{split}" stroke="#000" stroke-width="1" stroke-opacity=".4"/>')
    css = f"""
.f,.g{{font-size:{ch * .6:.1f}px;font-weight:700;text-anchor:middle;fill:{t["flap"]};transform-box:fill-box;transform-origin:center}}
@keyframes f{{0%,1.3%{{opacity:0;transform:scaleY(.1)}}2%,100%{{opacity:1;transform:none}}}}
@keyframes g{{0%{{opacity:1;transform:scaleY(.1)}}.3%,.6%{{opacity:1;transform:none}}.65%,100%{{opacity:0}}}}
.f{{animation:f 20s linear infinite backwards}}
.g{{animation:g 20s linear infinite}}
"""
    return svg(w, h + GAP, "Shipped: latest releases", css, "".join(out))


# --- projects ---------------------------------------------------------------
# Each drawing shows what the project does, in a box of about 130 by 90 around (0, 0).

def window(t, x, y, w, h):
    return (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="{t["window"]}" stroke="{t["wire"]}"/>'
            + "".join(f'<circle cx="{x + 9 + i * 8}" cy="{y + 8}" r="2.500" fill="{c}"/>' for i, c in enumerate(("#ff5f57", "#febc2e", "#28c840"))))


def d_rolle(t):
    """Credentials for three clouds. Each one runs out and is renewed."""
    s = ""
    for i, c in enumerate(("#ff9900", "#0078d4", "#34a853")):
        x, y = -62 + i * 17, -44 + i * 21
        s += (f'<g class="hop" style="animation-delay:{i * .3}s"><rect x="{x}" y="{y}" width="90" height="46" rx="6" fill="{c}" stroke="{t["scene"]}" stroke-width="2"/>'
              f'<rect x="{x + 8}" y="{y + 7}" width="11" height="8" rx="2" fill="#fff" opacity=".9"/>'
              f'<rect x="{x + 26}" y="{y + 9}" width="54" height="4" rx="2" fill="#fff" opacity=".3"/>'
              f'<rect class="drain" x="{x + 26}" y="{y + 9}" width="54" height="4" rx="2" fill="#fff" style="transform-origin:{x + 26}px 0;animation-delay:{i * .3}s"/></g>')
    return s


def d_hemodiff(t):
    """Two panes. Changes on the left join changes on the right."""
    s = "".join(f'<rect x="{x}" y="-44" width="54" height="88" rx="5" fill="{t["window"]}" stroke="{t["wire"]}"/>' for x in (-70, 16))
    rows = ((30, None), (38, None), (26, 0), (34, 0), (40, None), (22, 1), (36, None))
    for i, (n, change) in enumerate(rows):
        for x, c in ((-64, "#4f8ff7"), (22, "#e5484d")):
            yy = -36 + i * 11
            s += f'<rect x="{x}" y="{yy}" width="{n if x < 0 else 62 - n}" height="4.500" rx="2" fill="{c if change is not None else t["bar"]}"/>'
    s += ('<path class="blink" d="M-16 -17C0 -17 0 -17 16 -17V-1C0 -1 0 -1 -16 -1z" fill="url(#join)" opacity=".7"/>'
          '<path class="blink" style="animation-delay:-1.2s" d="M-16 16C0 16 0 16 16 16V26C0 26 0 26 -16 26z" fill="url(#join)" opacity=".7"/>')
    return s


def d_sleepbar(t):
    """A timer runs down around the moon."""
    z = "".join(f'<text class="rise" x="{24 + i * 4}" y="{-14 - i * 4}" font-size="{12 + i * 3}" font-weight="800" '
                f'fill="{t["dim"]}" style="animation-delay:{i * 1.5}s">z</text>' for i in range(3))
    return (f'<circle r="42" fill="none" stroke="{t["bar"]}" stroke-width="6"/>'
            '<circle class="timer" r="42" fill="none" stroke="#f05138" stroke-width="6" stroke-linecap="round" pathLength="100" stroke-dasharray="100 100" stroke-dashoffset="28" transform="rotate(-90)"/>'
            '<path d="M6 -22A23 23 0 1 0 22 10A19 19 0 0 1 6 -22z" fill="#f2bb3b"/>' + z)


def d_homelab(t):
    """Racks with busy lights."""
    s = ""
    for i in range(3):
        x = -64 + i * 44
        s += f'<rect x="{x}" y="-44" width="40" height="88" rx="4" fill="#2b3442" stroke="{t["wire"]}"/>'
        for r in range(6):
            y = -38 + r * 13.6
            s += (f'<rect x="{x + 4}" y="{y:.1f}" width="32" height="9.500" rx="1.500" fill="#414d5e"/><path d="M{x + 8} {y + 4.75:.1f}h12" stroke="#6b7a8f" stroke-width="2"/>'
                  f'<circle class="blink" cx="{x + 31}" cy="{y + 4.75:.1f}" r="2" fill="{"#3fb950" if (i * 2 + r) % 5 else "#ffbd2e"}" '
                  f'style="animation-delay:-{(i * 7 + r * 5) % 11 * .3:.1f}s;animation-duration:{1 + (i + r) % 3 * .5}s"/>')
    return s


def d_nateos(t):
    """A small desktop. A window opens from the dock."""
    dock = "".join(f'<rect x="{-33 + i * 14}" y="30" width="10" height="10" rx="2.500" fill="{c}"/>'
                   for i, c in enumerate(("#3178c6", "#f05138", "#febc2e", "#28c840", "#844fba")))
    return ('<rect x="-70" y="-48" width="140" height="94" rx="7" fill="url(#desk)"/>'
            '<path d="M-70 -38v-3a7 7 0 0 1 7 -7h126a7 7 0 0 1 7 7v3z" fill="#fff" opacity=".55"/>'
            f'<rect x="-38" y="27" width="76" height="16" rx="5" fill="#fff" opacity=".45"/>{dock}'
            f'<g class="open">{window(t, -46, -30, 84, 50)}<path d="M-38 -10h34M-38 -2h62M-38 6h48" stroke="{t["bar"]}" stroke-width="4" stroke-linecap="round"/></g>')


def d_dotfiles(t):
    """One command, and the shell is home."""
    s = window(t, -70, -46, 140, 92)
    s += (f'<text x="-62" y="-20" font-size="10.500" fill="{t["prompt"]}">$</text>'
          f'<text class="cmd" x="-52" y="-20" font-size="10.500" fill="{t["strong"]}">chezmoi apply</text>')
    for i, name in enumerate((".zshrc", ".gitconfig", ".config/")):
        s += (f'<g class="line" style="--i:{i}"><path d="M-61 {-5 + i * 15}l2.500 3l5 -6" fill="none" stroke="{t["name"][0]}" stroke-width="1.800"/>'
              f'<text x="-48" y="{-1 + i * 15}" font-size="10.500" fill="{t["text"]}">{name}</text></g>')
    return s


# Name, drawing, tagline in two short lines, language override.
PROJECTS = [
    ("rolle", d_rolle, ("Assume any role,", "any cloud"), None),
    ("hemodiff", d_hemodiff, ("Diff anything,", "written in Blood"), "Blood"),
    ("sleepbar", d_sleepbar, ("Puts your Mac to", "sleep, on time"), None),
    ("homelab", d_homelab, ("GitOps on Proxmox,", "Talos and ArgoCD"), None),
    ("nateos", d_nateos, ("A portfolio that", "boots like a Mac"), None),
    ("dotfiles", d_dotfiles, ("One command to a", "familiar shell"), None),
]


def project(index, repo, theme, phone):
    name, draw, tagline, language = PROJECTS[index]
    t = THEMES[theme]
    language = language or repo.get("language")
    w, h = (146, 124) if phone else (293, 102)
    m, x0 = GAP * 2 / 3, (index % 3) * GAP / 3                  # three to a row, flush with the page edges
    cw, ch = w - m, h - GAP
    sw, sh = (cw, 68) if phone else (98, ch)                    # the drawing
    dot = f'fill="{LANG.get(language, t["dim"])}"'
    if phone:
        tx = x0 + 9
        text = (f'<text x="{tx:.1f}" y="{sh + 19}" font-size="14" font-weight="800" fill="{t["strong"]}">{esc(name)}</text>'
                f'<circle cx="{tx + 4:.1f}" cy="{sh + 33}" r="4" {dot}/>'
                f'<text x="{tx + 13:.1f}" y="{sh + 38}" font-size="13" fill="{t["text"]}">{esc(language or "")}</text>')
    else:
        tx = x0 + sw + 13
        meta = " · ".join(s for s in (language, repo.get("tag"), f'★{repo["stars"]}' if repo.get("stars") else None) if s)
        size = min(12.5, (x0 + cw - tx - 21) / (.61 * max(1, len(meta))))   # a long line shrinks to fit the card
        text = (f'<text x="{tx:.1f}" y="24" font-size="15.5" font-weight="800" fill="{t["strong"]}">{esc(name)}</text>'
                + "".join(f'<text x="{tx:.1f}" y="{41 + i * 15}" font-size="12.5" fill="{t["text"]}">{esc(s)}</text>' for i, s in enumerate(tagline))
                + f'<circle cx="{tx + 4:.1f}" cy="{ch - 14}" r="4" {dot}/>'
                f'<text x="{tx + 13:.1f}" y="{ch - 10}" font-size="{size:.1f}" fill="{t["text"]}">{esc(meta)}</text>')
    css = """
@keyframes hop{0%,8%,100%{transform:none}4%{transform:translateY(-6px)}}
.hop{animation:hop 6s ease-in-out infinite}
@keyframes drain{8%{transform:none}96%,100%{transform:scaleX(0)}}
.drain{animation:drain 6s linear infinite}
@keyframes timer{from{stroke-dashoffset:0}to{stroke-dashoffset:100}}
.timer{animation:timer 12s linear infinite}
@keyframes rise{0%{opacity:0;transform:none}25%{opacity:1}100%{opacity:0;transform:translate(16px,-26px)}}
.rise{animation:rise 4.5s ease-out infinite backwards}
@keyframes open{0%{opacity:0;transform:translateY(34px) scale(.1)}7%,90%{opacity:1;transform:none}97%,100%{opacity:0;transform:translateY(34px) scale(.1)}}
.open{animation:open 9s cubic-bezier(.2,.8,.2,1) infinite}
@keyframes cmd{0%,4%{clip-path:inset(0 100% 0 0)}18%,100%{clip-path:inset(0 0 0 0)}}
.cmd{animation:cmd 9s steps(13,end) infinite}
@keyframes line{0%,24%{opacity:0}26%,88%{opacity:1}90%,100%{opacity:0}}
.line{animation:line 9s linear calc(var(--i)*.35s) infinite backwards}
"""
    used = set(re.findall(r'class="(\w+)', draw(t)))            # keep only the motion this card uses
    css = "".join(line + "\n" for line in css.split("\n") if any(f"@keyframes {c}{{" in line or f".{c}{{" in line for c in used))
    card = f'x="{x0 + .5:.2f}" y=".5" width="{cw - 1:.2f}" height="{ch - 1}" rx="10"'
    body = (f'<rect {card} fill="{t["panel"]}"/><g clip-path="url(#card)"><rect x="{x0:.2f}" width="{sw:.2f}" height="{sh}" fill="{t["scene"]}"/>'
            f'<rect x="{x0:.2f}" width="{sw:.2f}" height="{sh}" fill="url(#dots)"/></g>'
            f'<g transform="translate({x0 + sw / 2:.1f} {sh / 2}) scale(.6)">{draw(t)}</g>{text}<rect {card} fill="none" stroke="{t["border"]}"/>')
    defs = (f'<clipPath id="card"><rect {card}/></clipPath>'
            f'<pattern id="dots" width="12" height="12" patternUnits="userSpaceOnUse"><circle cx="6" cy="6" r=".9" fill="{t["dot"]}"/></pattern>'
            '<linearGradient id="join"><stop offset="0" stop-color="#4f8ff7"/><stop offset="1" stop-color="#e5484d"/></linearGradient>'
            '<linearGradient id="desk" x2="1" y2="1"><stop offset="0" stop-color="#5b8def"/><stop offset="1" stop-color="#b06ab3"/></linearGradient>')
    return svg(w, h, name, css, body, defs)


def build(user, contrib, releases, repos):
    """All pictures, as {file name: svg}."""
    files = {}
    for theme in THEMES:
        for phone in (False, True):
            end = f'{"-phone" if phone else ""}-{theme}.svg'
            files["hero" + end] = hero(user, contrib, releases, theme, phone)
            files["shipped" + end] = shipped(releases[:3], theme, phone)
            for i, (name, *_) in enumerate(PROJECTS):
                files[f"project-{name}{end}"] = project(i, repos.get(name, {}), theme, phone)
    return files


def main():
    user, contrib, releases, repos = fetch()
    if not contrib:
        sys.exit("No contribution data (GITHUB_TOKEN is missing or GraphQL failed). Kept the old pictures.")
    os.makedirs(OUT, exist_ok=True)
    for name, text in build(user, contrib, releases, repos).items():
        with open(os.path.join(OUT, name), "w") as f:
            f.write(text)
    print(f"{contrib['total']:,} contributions, {len(releases)} releases, {len(repos)} repos", file=sys.stderr)


if __name__ == "__main__":
    main()
