"""Render the profile as linked, self-contained images. Python standard library only."""

import base64
import datetime as dt
import html
import json
import os
import urllib.request
import xml.etree.ElementTree as ET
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
LEVELS = ["NONE", "FIRST_QUARTILE", "SECOND_QUARTILE", "THIRD_QUARTILE", "FOURTH_QUARTILE"]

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


def fetch():
    """The workflow uses the repository token, never an owner's personal token."""
    now = dt.datetime.now(dt.timezone.utc)
    start = (now.date() - dt.timedelta(days=363)).isoformat()
    versioned = [r for r, *_, show in APPS + MORE if show]
    repos = "\n".join(
        f'p{i}: repository(owner:"{LOGIN}",name:"{r}") {{ isPrivate latestRelease {{ tagName }} }}'
        for i, r in enumerate(versioned)
    )
    query = f"""{{
      user(login:"{LOGIN}") {{
        contributionsCollection(from:"{start}T00:00:00Z",to:"{now:%Y-%m-%dT%H:%M:%SZ}") {{
          contributionCalendar {{ totalContributions weeks {{ contributionDays {{ date contributionLevel }} }} }}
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
    days = [d for week in calendar["weeks"] for d in week["contributionDays"]]
    levels = [
        LEVELS.index(d["contributionLevel"]) for d in days if start <= d["date"] <= now.date().isoformat()
    ]
    releases = {}
    for i, name in enumerate(versioned):
        repo = data[f"p{i}"]
        if not repo["isPrivate"] and repo["latestRelease"]:
            releases[name] = repo["latestRelease"]["tagName"]
    return {"total": calendar["totalContributions"], "levels": levels, "releases": releases}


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
        root.find(".//*[@id='wordmark']").set("transform", "translate(23 21) scale(3.25)")
        root.find(".//*[@fill='url(#fade)']").set("y", "333")
        intro = root.find(".//*[@id='intro']")
        intro.clear()
        intro.append(
            ET.fromstring("""
          <g fill="#e5e1f6" font-size="17.4" letter-spacing="-.4">
            <text x="23" y="90">I ship open source apps and developer tools.</text>
            <path d="M350 53l20 -20m-19 0h19v19" stroke="#ff8950" stroke-width="3" fill="none"/>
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
    stroke = "none" if name in ("apps", "folder") else "#c4c1d8"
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


def project(phone, *, item, featured, tag, last):
    _, name, mark, lines, _ = item
    summary = " ".join(lines)
    w, m = (400, 22) if phone else (900, 40)
    h = (96 if featured else 88) if phone else (82 if featured else 54)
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
    return svg(w, h, name + " — " + summary, "\n".join(body))


def skyline(phone, levels, total):
    """One building per week. Its floors sum the seven public activity levels."""
    w, m = (400, 22) if phone else (900, 40)
    h = 165
    body = [
        """<defs>
<linearGradient id="sky" x2="0" y2="1">
<stop stop-color="#0b0b13"/><stop offset=".52" stop-color="#201638"/><stop offset="1" stop-color="#a23e59"/>
</linearGradient>
<clipPath id="clip"><rect y="-15" width="100%" height="180" rx="14"/></clipPath>
</defs>
<style>
@media(prefers-reduced-motion:no-preference){
  .lit{animation:lights 6s steps(1) infinite}
  @keyframes lights{28%{opacity:.25} 43%{opacity:1}}
}
</style>
<g clip-path="url(#clip)">
<rect width="100%" height="100%" fill="url(#sky)"/>"""
    ]
    label = f"{total:,} contributions"
    body += [
        text(m, 40, label, 20 if phone else 23, 700),
        text(w - m, 39, "Last 52 weeks", 15 if phone else 17, 500, "#c2bfd2", 'text-anchor="end"'),
    ]
    step = w / 52
    for i in range(52):
        floors = sum(levels[i * 7 : i * 7 + 7])
        left, right = round(i * step), round((i + 1) * step) - 1
        y = h - 6 - floors * 4
        color = ("#181430", "#110e24", "#1a1129", "#0c0a1e")[i % 4]
        body.append(f'<path fill="{color}" d="M{left} {h}V{y}H{right}V{h}Z"/>')
        if floors >= 8 and i % 3:
            mid = (left + right) // 2
            body.append(
                f'<path stroke="{color}" stroke-width="2" d="M{mid} {y}v-11"/>'
                f'<rect x="{mid - 1}" y="{y - 12}" width="2" height="3" fill="#ff6859"/>'
            )
        windows = []
        for j in range(floors):
            for col in range(1 if phone else 3):
                if (i * 17 + j * 7 + col * 11 + i * j) % 19 < 10:
                    windows.append(f"M{left + 2 + col * 5} {y + 4 + j * 4}h3v2h-3Z")
        if windows:
            tint = ("#ff9652", "#ffcb7c", "#ff7055")[i % 3]
            body.append(
                f'<path class="lit" style="animation-delay:-{i * 13 % 59 / 10}s" fill="{tint}" d="{"".join(windows)}"/>'
            )
    body.append("</g>")
    return svg(w, h, label + " in the last 52 weeks", "\n".join(body))


def render(total, levels, releases):
    if len(levels) != 364 or not all(0 <= n <= 4 for n in levels) or total < 0:
        raise ValueError("Incomplete contribution calendar")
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
        "nateships.dev — I ship open source apps and developer tools. Emma sits by my computer at sunset.",
        hero,
        SITE,
    )
    for featured, group in [(True, APPS), (False, MORE)]:
        picture(
            "apps" if featured else "more",
            "Featured apps" if featured else "More projects",
            partial(section, apps=featured),
        )
        for item in group:
            repo, name, _, lines, _ = item
            summary = " ".join(lines)
            tag = releases.get(repo, "")
            picture(
                "project-" + repo,
                " ".join(filter(None, [name, tag, "—", summary])),
                partial(project, item=item, featured=featured, tag=tag, last=item == group[-1]),
                f"{GITHUB}/{repo}",
            )
    picture(
        "skyline",
        f"{total:,} contributions in the last 52 weeks. Each building shows one week of GitHub activity.",
        lambda phone: skyline(phone, levels, total),
        GITHUB + "?tab=repositories",
    )
    markup += [
        "</p>",
        "",
        (
            f'<sub><a href="{SITE}">nateships.dev</a> · <a href="https://nate.cx">nate.cx</a> · '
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
