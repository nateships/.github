"""Render the profile as linked, self-contained images. Python standard library only."""

import base64
import datetime as dt
import html
import json
import os
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from functools import partial
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ART = ROOT / "art"
OUT = ROOT / "assets"
LOGIN = "nateships"
SITE = "https://nateships.dev/"
GITHUB = f"https://github.com/{LOGIN}"
RAW = f"https://raw.githubusercontent.com/{LOGIN}/.github/main/profile/assets/"
SVG = "http://www.w3.org/2000/svg"
ET.register_namespace("", SVG)
# Repository, display name, artwork, summary, show latest release
APPS = [
    (
        "hemodiff",
        "hemodiff",
        "hemodiff-mark.svg",
        ("Diff text, folders, Git changes,", "images, PDFs and CSV files."),
        True,
    ),
    (
        "rolle",
        "rolle",
        "rolle-icon.png",
        ("Get short-lived credentials for", "AWS, Azure and Google Cloud."),
        True,
    ),
    (
        "sleepbar",
        "SleepBar",
        "sleepbar-icon.webp",
        ("Put your Mac to sleep on a timer", "or when the music stops."),
        True,
    ),
]
MORE = [
    (
        "nateos",
        "nate.cx",
        "nateos.svg",
        ("My portfolio, built as a Mac", "desktop in your browser."),
        False,
    ),
    (
        "homelab",
        "homelab",
        "server",
        ("GitOps at home with Talos on", "Proxmox, deployed by ArgoCD."),
        False,
    ),
    (
        "abm-jamf-sync",
        "abm-jamf-sync",
        "sync",
        ("Sync Apple Business Manager", "orders and AppleCare to Jamf Pro."),
        True,
    ),
    ("dotfiles", "dotfiles", "terminal", ("Use chezmoi to set up my shell", "on a new Mac."), False),
]


@dataclass(frozen=True)
class AppStats:
    stars: int
    language: str
    color: str

    @property
    def label(self):
        stars = f"{self.stars:,} {'star' if self.stars == 1 else 'stars'}"
        return f"{self.language}, {stars}" if self.language else stars


def app_stats(name, repo):
    stars = repo["stargazerCount"]
    if not isinstance(stars, int) or stars < 0:
        raise ValueError(f"Invalid star count for {name}")
    # GitHub detects the supporting JavaScript. The app itself is written in Blood.
    if name == "hemodiff":
        return AppStats(stars, "Blood", "#ff3448")
    language = repo["primaryLanguage"] or {}
    return AppStats(stars, language.get("name", ""), language.get("color") or "#c2bfd2")


def fetch():
    """The workflow uses the repository token, never an owner's personal token."""
    now = dt.datetime.now(dt.timezone.utc)
    start = calendar_start(now.date())
    featured = {app[0] for app in APPS}
    queries = []
    requested = APPS + [item for item in MORE if item[-1]]
    for i, (name, *_, versioned) in enumerate(requested):
        fields = ["isPrivate"]
        if versioned:
            fields.append("latestRelease { tagName }")
        if name in featured:
            fields.append("stargazerCount primaryLanguage { name color }")
        queries.append(f'p{i}: repository(owner:"{LOGIN}",name:"{name}") {{ {" ".join(fields)} }}')
    calendar, data = fetch_calendar(start, now, "\n".join(queries))
    days = daily_counts(calendar, start, now.date())
    releases = {}
    stats = {}
    for i, (name, *_, versioned) in enumerate(requested):
        repo = data[f"p{i}"]
        if not repo or repo["isPrivate"]:
            raise ValueError(f"Public repository unavailable for {name}")
        if versioned and repo["latestRelease"]:
            releases[name] = repo["latestRelease"]["tagName"]
        if name in featured:
            stats[name] = app_stats(name, repo)
    return {
        "months": monthly_counts(days),
        "today": now.date(),
        "releases": releases,
        "stats": stats,
        "streak": current_streak(days, now.date()),
    }


def fetch_calendar(start, now, repos=""):
    query = f"""{{
      user(login:"{LOGIN}") {{
        contributionsCollection(from:"{start}T00:00:00Z",to:"{now:%Y-%m-%dT%H:%M:%SZ}") {{
          contributionCalendar {{ totalContributions weeks {{ contributionDays {{ date contributionCount }} }} }}
        }}
      }}
      {repos}
    }}"""
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        json.dumps({"query": query}).encode(),
        {"Authorization": "Bearer " + os.environ["GITHUB_TOKEN"], "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=45) as response:
        result = json.load(response)
    if result.get("errors"):
        raise RuntimeError("GitHub returned incomplete data. Kept the previous profile.")
    data = result["data"]
    calendar = data["user"]["contributionsCollection"]["contributionCalendar"]
    return calendar, data


def embedded(name):
    kind = {".svg": "svg+xml", ".png": "png", ".webp": "webp"}[Path(name).suffix]
    return f"data:image/{kind};base64," + base64.b64encode((ART / name).read_bytes()).decode()


def hero(phone):
    root = ET.parse(ART / "desk.svg").getroot()
    for image in root.iter(f"{{{SVG}}}image"):
        image.set("href", embedded(image.get("href")))
    if phone:
        # Recompose the scene below the title, keeping Emma and the CRT in frame.
        root.attrib.update(width="400", height="388", viewBox="0 0 400 388")
        root.find(".//*[@id='frame']/*").set("d", "M0 388V14Q0 0 14 0H386Q400 0 400 14V388Z")
        root.find(".//*[@id='scene']").set("transform", "translate(-310 107) scale(.367)")
        root.find(".//*[@id='wordmark']").set("transform", "translate(59 19) scale(3.62)")
        root.find(".//*[@fill='url(#fade)']").set("y", "333")
        intro = root.find(".//*[@id='intro']")
        intro.clear()
        intro.append(
            ET.fromstring("""
          <g fill="#e5e1f6" font-size="17.4" letter-spacing="-.4">
            <text x="200" y="90" text-anchor="middle">I ship open source apps and developer tools.</text>
          </g>""")
        )
    return ET.tostring(root, encoding="unicode")


def svg(w, h, title, body):
    return f"""<svg xmlns="{SVG}" width="{w}" height="{h}" viewBox="0 0 {w} {h}" preserveAspectRatio="none" role="img"
 font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Arial, sans-serif" fill="#fffaf5">
<title>{html.escape(title)}</title>
{body}
</svg>"""


def text(x, y, label, size, weight=400, fill="#fffaf5", extra=""):
    return (
        f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" fill="{fill}" '
        f'letter-spacing="-.35" {extra}>{html.escape(label)}</text>'
    )


ICONS = {
    "chart": '<path fill="#ff8950" d="M2 13h5v9H2zm8-10h5v19h-5zm8 5h5v14h-5z"/>',
    "apps": '<path fill="#ff8950" d="M2 2h8v8H2zm12 0h8v8h-8zM2 14h8v8H2zm12 0h8v8h-8z"/>',
    "folder": '<path fill="#ff8950" fill-rule="evenodd" d="M1 4h9v2h2v1h10v2h1v10h-1v2H2v-2H1zm2 6v8h18v-8z"/>',
    "server": '<path d="M3 4h18v6H3zM3 14h18v6H3zM6 7h1m-1 10h1"/>',
    "sync": '<path d="M3 10a9 9 0 0 1 15-5l2 2m0-5v6h-6M21 14a9 9 0 0 1-15 5l-2-2m0 5v-6h6"/>',
    "terminal": '<path d="m4 5 7 7-7 7m9 0h7"/>',
    "out": '<path d="M5 19 19 5M6 5h13v13"/>',
}


def icon(name, x, y, size):
    if name not in ICONS:
        return f'<image href="{embedded(name)}" x="{x}" y="{y}" width="{size}" height="{size}"/>'
    stroke = "none" if name in ("apps", "folder", "chart") else "#c4c1d8"
    return (
        f'<g transform="translate({x} {y}) scale({size / 24:.4f})" fill="none" '
        f'stroke="{stroke}" stroke-width="2">{ICONS[name]}</g>'
    )


def section(phone, apps):
    w, m = (400, 22) if phone else (900, 40)
    label = "Featured apps" if apps else "More projects"
    body = [
        '<rect width="100%" height="100%" fill="#0b0b13"/>',
        icon("apps" if apps else "folder", m, 18, 22),
        text(m + 34, 37, label, 23, 700),
        f'<path d="M{m} 55H{w - m}" stroke="#33313e"/>',
    ]
    return svg(w, 56, label, "\n".join(body))


def app_metadata(stats, phone):
    """Two aligned columns on desktop, a compact line below the summary on phones."""
    x, y, star = (71, 104, 178) if phone else (577, 42, 665)
    parts = []
    if stats.language:
        parts += [
            f'<circle cx="{x + 5}" cy="{y - 1}" r="5" fill="{html.escape(stats.color)}"/>',
            text(x + 17, y + 4, stats.language, 15, 500, "#d4d1e3"),
        ]
    parts += [
        (
            f'<path transform="translate({star} {y - 10})" fill="#ffbc68" '
            'd="M7 0h4v4h2v2h5v3h-2v2h-3v3h2v4h-3v-2H10v-1H8v1H6v2H3v-4h2v-3H2V9H0V6h5V4h2Z"/>'
        ),
        text(star + 25, y + 4, f"{stats.stars:,}", 15, 600, "#f4eddc"),
    ]
    return "".join(parts)


def project(phone, *, item, stats, tag, last):
    featured = stats is not None
    _, name, mark, lines, _ = item
    summary = " ".join(lines)
    w, m = (400, 22) if phone else (900, 40)
    h = (121 if featured else 88) if phone else (82 if featured else 54)
    size = (36 if phone else 44) if featured else 24
    x = m + (49 if phone else 63) if featured else m + (39 if phone else 40)
    body = [
        '<rect width="100%" height="100%" fill="#0b0b13"/>',
        icon(mark, m, (13 if featured else 12) if phone else (h - size) // 2, size),
        icon("out", w - m - 21, 17 if phone else h // 2 - 10, 21),
    ]
    if phone:
        body.append(text(x, 35 if featured else 31, name, 21 if featured else 19, 700))
        for i, line in enumerate(lines):
            body.append(text(x, (59 if featured else 53) + 20 * i, line, 16, 400, "#c2bfd2"))
    elif featured:
        body += [text(x, 34, name, 23, 700), text(x, 59, summary, 17, 400, "#c2bfd2")]
    else:
        body += [text(x, 33, name, 18, 650), text(238, 33, summary, 16, 400, "#c2bfd2")]
    if featured:
        body.append(app_metadata(stats, phone))
    if tag and len(tag) <= (10 if phone else 13):
        tx = w - m - 79
        width = 18 + 8 * len(tag)
        body += [
            (
                f'<rect x="{tx - width / 2}" y="{(26 if phone else h // 2) - 13}" width="{width}" '
                'height="26" rx="6" fill="#181821" stroke="#343441"/>'
            ),
            text(
                tx,
                31 if phone else h // 2 + 5,
                tag,
                13,
                500,
                "#dbd8e7",
                'text-anchor="middle" font-family="Menlo, Consolas, monospace"',
            ),
        ]
    if not last:
        body.append(f'<path d="M{m} {h - 0.5}H{w - m}" stroke="#252531"/>')
    title = name + " — " + summary
    if featured:
        title += " " + stats.label
    return svg(w, h, title, "\n".join(body))


def calendar_start(today):
    """First day of the oldest of 12 months, including this month to date."""
    year, index = divmod(today.year * 12 + today.month - 12, 12)
    return dt.date(year, index + 1, 1)


def daily_counts(calendar, start, today):
    days = {
        dt.date.fromisoformat(d["date"]): d["contributionCount"]
        for week in calendar["weeks"]
        for d in week["contributionDays"]
    }
    for offset in range((today - start).days + 1):
        date = start + dt.timedelta(days=offset)
        count = days.get(date)
        if not isinstance(count, int) or count < 0:
            raise ValueError(f"No contribution count for {date}")
    if len(days) != (today - start).days + 1 or sum(days.values()) != calendar["totalContributions"]:
        raise ValueError("Calendar dates and total disagree")
    return days


def monthly_counts(days):
    totals = {}
    for date in sorted(days):
        month = date.replace(day=1)
        totals[month] = totals.get(month, 0) + days[date]
    return totals


def current_streak(days, today):
    """Count active calendar days, allowing today to remain open until midnight UTC."""
    day = dt.timedelta(days=1)
    cursor = today if days[today] else today - day
    end = cursor
    while True:
        if cursor not in days:
            # A continuous run can extend beyond the twelve months in the chart.
            start = cursor - 364 * day
            through = dt.datetime.combine(cursor, dt.time.max, tzinfo=dt.timezone.utc)
            calendar, _ = fetch_calendar(start, through)
            days = daily_counts(calendar, start, cursor)
        if not days[cursor]:
            return (end - cursor).days
        cursor -= day


def period(months, today):
    first = next(iter(months))
    start = first.strftime("%b 1" if first.year == today.year else "%b 1, %Y")
    return f"{start} – {today:%b} {today.day}, {today.year}"


def tower(center, base, height, index, phone):
    """The roof is the exact top of the bar. Windows stay inside the data mark."""
    if height == 0:
        return ""
    half = 18 if phone else 22
    x = center - half
    roof = base - height
    width = half * 2
    lit = []
    flicker = []
    for y in range(roof + 6, base - 3, 7):
        for col in range(x + 5, x + width - 5, 7):
            seed = (col * 23 + y * 17 + index * 3 + col * y) % 29
            if seed < 18:
                pixels = flicker if seed < 3 else lit
                pixels.append(f"M{col} {y}h4v3h-4Z")
    return (
        f'<rect x="{x}" y="{roof}" width="{width}" height="{height}" fill="#372342"/>'
        f'<path d="M{x} {roof}h{width}" stroke="#ff925e" stroke-width="2"/>'
        f'<path d="{"".join(lit)}" fill="#ff9f60"/>'
        f'<path class="lit" style="animation-delay:-{index * 1.3:.1f}s" d="{"".join(flicker)}" fill="#ffda93"/>'
    )


def streak_label(count):
    return f"{count:,}-day streak" if count else "No active streak"


def streak_mark(x, count):
    if not count:
        return text(x, 40, streak_label(count), 16, 500, "#c9c6d9")
    return (
        f'<g transform="translate({x} 20)">'
        '<path fill="#ff6745" d="M8 0h4v3h3v4h2v3h2V7h2v10h-2v3h-3v3H5v-2H2v-4H0v-6h3V8h2v4h2V8h2V4H8Z"/>'
        '<path fill="#ffaf4a" d="M10 7h2v3h2v3h2v3h2v3h-2v2h-3v2H7v-2H5v-2H3v-5h3v2h2v-4h2Z"/>'
        '<path class="ember" fill="#fff1bb" d="M10 14h2v3h2v4h-2v2H8v-2H7v-3h3Z"/>'
        "</g>" + text(x + 29, 40, streak_label(count), 17, 650, "#ffad70")
    )


def skyline(phone, months, today, streak):
    # Both phone rows share a single linear scale and a zero baseline.
    w, margin, columns, plot = (400, 22, 6, 108) if phone else (900, 40, 12, 148)
    step = (w - 2 * margin) / columns
    peak = max(1, *months.values())
    h = 452 if phone else 300
    title = "Monthly contributions"
    subtitle = f"{sum(months.values()):,} total · {period(months, today)}"
    body = [
        """<defs>
<linearGradient id="dusk" x2="0" y2="1">
<stop stop-color="#0b0b13"/><stop offset=".7" stop-color="#1d1432"/><stop offset="1" stop-color="#582944"/>
</linearGradient>
</defs>
<style>
@media(prefers-reduced-motion:no-preference){
  .lit{animation:lights 6s steps(1) infinite}
  .ember{animation:glow 1.5s steps(2) infinite}
  @keyframes glow{50%{transform:translateY(-2px);opacity:.68}}
  @keyframes lights{28%{opacity:.15} 43%{opacity:1}}
}
</style>""",
        f'<rect y="-15" width="{w}" height="{h + 15}" rx="14" fill="#0b0b13"/>',
        icon("chart", margin, 22, 22),
        text(margin + 34, 41, "Contributions" if phone else title, 23, 700),
        streak_mark(220 if phone else 333, streak),
        text(
            margin if phone else w - margin,
            69 if phone else 40,
            subtitle,
            16,
            450,
            "#c9c6d9",
            "" if phone else 'text-anchor="end"',
        ),
    ]
    for index, (month, count) in enumerate(months.items()):
        row, col = divmod(index, columns)
        base = 218 + row * 178 if phone else 246
        center = round(margin + step * (col + 0.5))
        height = max(1, round(count * plot / peak)) if count else 0
        if col == 0:
            body.append(f'<rect y="{base - plot}" width="{w}" height="{plot}" fill="url(#dusk)"/>')
            for y in (base - plot // 2, base - plot):
                body.append(
                    f'<path d="M{margin} {y}H{w - margin}" stroke="#41344f" stroke-dasharray="3 5"/>'
                )
            body.append(f'<path d="M{margin} {base}H{w - margin}" stroke="#74506a"/>')
        body += [
            tower(center, base, height, index, phone),
            text(
                center,
                base - height - 10,
                f"{count:,}",
                15 if phone else 16,
                650,
                "#fff4e7",
                'text-anchor="middle"',
            ),
            text(center, base + 26, month.strftime("%b"), 16, 500, "#d2cfe4", 'text-anchor="middle"'),
        ]
    return svg(w, h, f"{title} — {subtitle} · {streak_label(streak)}", "\n".join(body))


def render(months, today, releases, streak, stats):
    files = {}
    markup = ['<p align="center">']

    def picture(key, alt, draw, link=None):
        files[key + ".svg"] = draw(False)
        files[key + "-phone.svg"] = draw(True)
        sources = []
        narrow = "(max-width: 980px)"
        reduced = "(prefers-reduced-motion: reduce)"

        # An SVG displayed in an <img> may not inherit the page's media preferences.
        # Select still artwork in the host page as well as gating the animations in CSS.
        if key in ("desk", "skyline"):
            for suffix, query in (("-phone", f"{reduced} and {narrow}"), ("", reduced)):
                root = ET.fromstring(files[key + suffix + ".svg"])
                root.remove(root.find(f"{{{SVG}}}style"))
                if key == "desk":
                    scene = root.find(".//*[@id='scene']")
                    del scene[1:]  # sunset background only
                    root.find(f"{{{SVG}}}desc").text = "Emma sits beside a computer at sunset."
                name = key + suffix + "-still.svg"
                files[name] = ET.tostring(root, encoding="unicode")
                sources.append(f'<source media="{query}" srcset="{RAW}{name}">')
        sources.append(f'<source media="{narrow}" srcset="{RAW}{key}-phone.svg">')
        image = (
            f"<picture>{''.join(sources)}"
            f'<img src="{RAW}{key}.svg" width="100%" align="top" alt="{html.escape(alt)}"></picture>'
        )
        markup.append(f'<a href="{link}">{image}</a>' if link else image)

    picture(
        "desk",
        "nateships — I ship open source apps and developer tools. Emma sits by my computer at sunset.",
        hero,
        SITE,
    )
    # Python's stable sort preserves the catalog order on ties.
    ranked = sorted(APPS, key=lambda item: stats[item[0]].stars, reverse=True)
    for featured, group in [(True, ranked), (False, MORE)]:
        picture(
            "apps" if featured else "more",
            "Featured apps" if featured else "More projects",
            partial(section, apps=featured),
        )
        for item in group:
            repo, name, _, lines, _ = item
            summary = " ".join(lines)
            tag = releases.get(repo, "")
            details = stats[repo] if featured else None
            alt = " ".join(filter(None, [name, tag, "—", summary]))
            if details:
                alt += " " + details.label + "."
            picture(
                "project-" + repo,
                alt,
                partial(project, item=item, stats=details, tag=tag, last=item == group[-1]),
                f"{GITHUB}/{repo}",
            )
    counts = ", ".join(f"{month:%b} {count:,}" for month, count in months.items())
    picture(
        "skyline",
        f"{streak_label(streak)}. Monthly contributions, {period(months, today)}. {sum(months.values()):,} total. {counts}.",
        partial(skyline, months=months, today=today, streak=streak),
        f"{GITHUB}/.github#profile",
    )
    markup += [
        "</p>",
        "",
        (
            '<sub><a href="https://nate.cx">nate.cx</a> · '
            f'<a href="{GITHUB}/.github#profile">How this profile works</a></sub>'
        ),
    ]
    return files, "\n".join(markup) + "\n"


def main():
    files, readme = render(**fetch())
    OUT.mkdir(exist_ok=True)
    for name, contents in files.items():
        (OUT / name).write_text(contents + "\n", encoding="utf-8")
    (ROOT / "README.md").write_text(readme, encoding="utf-8")


if __name__ == "__main__":
    main()
