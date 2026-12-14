#!/usr/bin/env python3
"""Generate the pixel-art SVGs for the GitHub profile README.

Usage:
  GITHUB_TOKEN=... python scripts/generate.py      # live data from the GitHub API
  python scripts/generate.py --sample              # offline sample data (for previewing)

Edit the CONFIG block below to change the text and featured projects.
"""
import json
import os
import sys
import urllib.request
from datetime import date, datetime, timedelta
from html import escape
from pathlib import Path

# ----------------------------------------------------------------- CONFIG ---
CONFIG = {
    "username": "shubhkashyap06",
    "display_name": "SHUBH KASHYAP",
    "tagline": "Student developer · building full-stack and mobile apps",
    "about": [
        "I like turning everyday problems into apps people actually use.",
        "Right now: Splitsa (offline-first expense splitting) and ispeak.in.",
        "Open to internships, hackathon teams and open-source work.",
    ],
    # Repos shown in the PROJECTS section, in order. Leave empty to use pinned repos.
    # "desc" overrides the GitHub description (use it while a repo has none).
    "featured": [
        {"repo": "TASK-ORBIT", "desc": ""},
        {"repo": "Splitsa", "desc": "Offline-first expense splitting with insights."},
        {"repo": "Step-sem-3", "desc": ""},
        {"repo": "ispeak.in", "desc": "Mental-health platform built with EvoDev-WWorks."},
    ],
    "commits_on_screen": 8,
}
OUT = Path(__file__).resolve().parent.parent / "assets"
API = "https://api.github.com"

PAL = {
    "bg": "#0d1117", "card": "#161b22", "line": "#2a313c", "text": "#e6edf3",
    "muted": "#8b949e", "green": "#3fb950", "green2": "#7ee787",
}
LEVELS = ["#1b222c", "#0e4429", "#006d32", "#26a641", "#39d353"]
FONT = "'Courier New', Courier, ui-monospace, monospace"


# -------------------------------------------------------------- DATA -------
def _req(url, token, body=None):
    headers = {"User-Agent": "profile-generator", "Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = json.dumps(body).encode() if body is not None else None
    with urllib.request.urlopen(urllib.request.Request(url, data, headers), timeout=30) as r:
        return json.loads(r.read())


REPO_FIELDS = "name description stargazerCount url pushedAt primaryLanguage { name color }"
QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      totalCommitContributions
      restrictedContributionsCount
      totalPullRequestContributions
      contributionCalendar { totalContributions
        weeks { contributionDays { date contributionCount } } }
    }
    pinnedItems(first: 6, types: REPOSITORY) { nodes { ... on Repository { %s } } }
    repositories(first: 100, ownerAffiliations: OWNER, isFork: false,
                 orderBy: {field: PUSHED_AT, direction: DESC}) {
      nodes { %s languages(first: 10) { edges { size node { name color } } } }
    }
  }
}""" % (REPO_FIELDS, REPO_FIELDS)


def fetch_live(token):
    user = CONFIG["username"]
    res = _req(f"{API}/graphql", token, {"query": QUERY, "variables": {"login": user}})
    if "errors" in res:
        raise SystemExit(f"GraphQL error: {res['errors']}")
    u = res["data"]["user"]
    cc = u["contributionsCollection"]
    repos = u["repositories"]["nodes"]
    days = [d for w in cc["contributionCalendar"]["weeks"] for d in w["contributionDays"]]

    # Languages by total bytes across own repos.
    langs = {}
    for r in repos:
        for e in r["languages"]["edges"]:
            n = e["node"]
            langs.setdefault(n["name"], [0, n["color"] or "#8b949e"])[0] += e["size"]
    languages = [(n, c) for n, (s, c) in sorted(langs.items(), key=lambda x: -x[1][0])]

    # Latest commits from the most recently pushed repos.
    commits = []
    for r in [x for x in repos if x["name"].lower() != user.lower()][:5]:
        try:
            items = _req(f"{API}/repos/{user}/{r['name']}/commits?author={user}&per_page=5", token)
        except Exception:
            continue
        for c in items:
            msg = c["commit"]["message"].splitlines()[0]
            commits.append((c["commit"]["author"]["date"], f"{r['name']}: {msg}"))
    commits = [m for _, m in sorted(commits, reverse=True)][: CONFIG["commits_on_screen"]]

    # Commits to this profile repo (the daily auto-refresh) are not real work:
    # subtract them from the calendar so streaks and totals stay honest.
    since = days[0]["date"] + "T00:00:00Z"
    profile_commits, page = {}, 1
    while True:
        try:
            items = _req(f"{API}/repos/{user}/{user}/commits?author={user}&since={since}"
                         f"&per_page=100&page={page}", token)
        except Exception:
            break
        for c in items:
            day = c["commit"]["author"]["date"][:10]
            profile_commits[day] = profile_commits.get(day, 0) + 1
        if len(items) < 100:
            break
        page += 1
    excluded = sum(profile_commits.values())
    for d in days:
        d["contributionCount"] = max(0, d["contributionCount"] - profile_commits.get(d["date"], 0))

    by_name = {r["name"].lower(): r for r in repos}
    pinned = [p for p in u["pinnedItems"]["nodes"] if p]
    projects = []
    for f in CONFIG["featured"] or [{"repo": p["name"]} for p in pinned[:4]]:
        r = by_name.get(f["repo"].lower()) or next(
            (p for p in pinned if p["name"].lower() == f["repo"].lower()), None)
        if not r:  # e.g. an org repo: "owner/name"
            full = f["repo"] if "/" in f["repo"] else f"{user}/{f['repo']}"
            try:
                x = _req(f"{API}/repos/{full}", token)
                r = {"name": x["name"], "url": x["html_url"], "stargazerCount": x["stargazers_count"],
                     "description": x["description"],
                     "primaryLanguage": {"name": x["language"] or "", "color": None}}
            except Exception:
                print(f"warning: repo {f['repo']} not found, using placeholder", file=sys.stderr)
                r = {"name": f["repo"].split("/")[-1], "url": f"https://github.com/{full}",
                     "stargazerCount": 0, "description": None, "primaryLanguage": None}
        lang = r["primaryLanguage"] or {"name": "", "color": "#8b949e"}
        projects.append({
            "name": r["name"], "url": r["url"], "stars": r["stargazerCount"],
            "desc": f.get("desc") or r["description"] or "Work in progress.",
            "lang": lang["name"], "color": lang["color"] or "#8b949e",
        })

    return {
        "commits_year": max(0, cc["totalCommitContributions"] + cc["restrictedContributionsCount"] - excluded),
        "prs": cc["totalPullRequestContributions"],
        "stars": sum(r["stargazerCount"] for r in repos),
        "contributions": max(0, cc["contributionCalendar"]["totalContributions"] - excluded),
        "days": [(d["date"], d["contributionCount"]) for d in days],
        "languages": languages, "commits": commits, "projects": projects,
    }


def fetch_sample():
    import random
    rnd = random.Random(6)
    start = date(2026, 12, 14) - timedelta(days=364)
    days = []
    for i in range(365):
        d = start + timedelta(days=i)
        busy = 160 < i < 220 or rnd.random() < 0.18
        days.append((d.isoformat(), rnd.choice([0, 1, 2, 3, 5, 8]) if busy else 0))
    return {
        "commits_year": 105, "prs": 2, "stars": 1, "contributions": 291, "days": days,
        "languages": [("JavaScript", "#f1e05a"), ("Dart", "#00B4AB"), ("Java", "#b07219"),
                      ("TypeScript", "#3178c6"), ("Python", "#3572A5"), ("HTML", "#e34c26"),
                      ("C++", "#f34b7d")],
        "commits": [
            "Splitsa: feat: offline-first data layer",
            "Splitsa: fix: calculator expression engine",
            "Splitsa: feat: data layer, ML pipeline",
            "Splitsa: feat: build Insights and Pots",
            "Step-sem-3: docs: update README",
            "Step-sem-3: merge(session_5): add week 5",
            "Step-sem-3: merge(session_4): add week 4",
            "TASK-ORBIT: feat: drag-and-drop board",
        ],
        "projects": [
            {"name": "TASK-ORBIT", "url": "#", "stars": 1, "desc": "Work in progress.",
             "lang": "JavaScript", "color": "#f1e05a"},
            {"name": "Splitsa", "url": "#", "stars": 0,
             "desc": "Offline-first expense splitting with insights.", "lang": "Dart", "color": "#00B4AB"},
            {"name": "Step-sem-3", "url": "#", "stars": 0, "desc": "Work in progress.",
             "lang": "Java", "color": "#b07219"},
            {"name": "ispeak.in", "url": "#", "stars": 0,
             "desc": "Mental-health platform built with EvoDev-WWorks.", "lang": "HTML", "color": "#e34c26"},
        ],
    }


def plural(n, word):
    return f"{n} {word}" + ("" if n == 1 else "s")


def streaks(days):
    best = cur = run = 0
    for _, n in days:
        run = run + 1 if n else 0
        best = max(best, run)
    for i, (_, n) in enumerate(reversed(days)):
        if n:
            cur += 1
        elif i > 0:  # today with no commits yet doesn't break the streak
            break
    return cur, best


# -------------------------------------------------------------- SVG --------
def svg(w, h, body, style=""):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
            f'viewBox="0 0 {w} {h}" shape-rendering="crispEdges">'
            f"<style>text{{font-family:{FONT}}}{style}</style>{body}</svg>\n")


def R(x, y, w, h, fill, extra=""):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}" {extra}/>'


def T(x, y, s, size, fill, extra=""):
    return f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}" {extra}>{escape(s)}</text>'


def clip(s, n):
    return s if len(s) <= n else s[: n - 1] + "…"


def hero(d):
    W, H = 880, 420
    o = []
    # Wall with stripes, then floor planks.
    o.append(R(0, 0, W, H, "#1c2033"))
    for x in range(0, W, 40):
        o.append(R(x, 0, 20, 340, "#20253b"))
    o.append(R(0, 330, W, 10, "#141726"))
    o.append(R(0, 340, W, 80, "#4b3627"))
    for i, y in enumerate(range(352, 420, 18)):
        o.append(R(0, y, W, 3, "#3a2a1e"))
        for x in range(40 + (i % 2) * 70, W, 140):
            o.append(R(x, y - 15, 3, 15, "#3a2a1e"))

    # Window: night sky, moon, twinkling stars, skyline.
    o.append(R(48, 56, 184, 164, "#0f1220"))
    o.append(R(56, 64, 168, 148, "#16234a"))
    o.append(R(56, 140, 168, 72, "#1d2d5c"))
    o.append(R(176, 80, 24, 24, "#f4e3a1"))
    o.append(R(184, 80, 16, 8, "#16234a"))
    for i, (sx, sy) in enumerate([(72, 84), (100, 102), (140, 76), (120, 128), (206, 128), (84, 132)]):
        o.append(R(sx, sy, 4, 4, "#ffffff", f'class="tw" style="animation-delay:{i * 0.5}s"'))
    for bx, bw, bh in [(56, 28, 40), (84, 20, 56), (104, 34, 30), (138, 22, 48), (160, 30, 36), (190, 34, 52)]:
        o.append(R(bx, 212 - bh, bw, bh, "#0c1328"))
        for wy in range(212 - bh + 6, 206, 10):
            for wx in range(bx + 5, bx + bw - 5, 9):
                if (wx * 7 + wy * 3) % 5 < 2:
                    o.append(R(wx, wy, 3, 4, "#f2cc60"))
    o.append(R(136, 64, 8, 148, "#0f1220"))
    o.append(R(56, 134, 168, 8, "#0f1220"))
    o.append(R(40, 220, 200, 10, "#6b4a33"))

    # Name sign.
    name = d["name"]
    sw = max(260, len(name) * 23 + 40)
    sx = (W - sw) // 2
    o.append(R(sx - 4, 18, sw + 8, 60, "#0f1220"))
    o.append(R(sx, 22, sw, 52, "#f3e9d2"))
    o.append(T(W // 2, 60, name, 34, "#1c2033",
               'text-anchor="middle" font-weight="bold" letter-spacing="2"'))

    # Clock with turning hands.
    o.append('<circle cx="790" cy="90" r="30" fill="#0f1220"/><circle cx="790" cy="90" r="25" fill="#f3e9d2"/>')
    o.append('<g class="hand-m"><rect x="788.5" y="70" width="3" height="21" fill="#1c2033"/></g>')
    o.append('<g class="hand-h"><rect x="788" y="78" width="4" height="13" fill="#1c2033"/></g>')

    # Bookshelves: one book per language.
    for sy in (170, 250):
        o.append(R(660, sy, 180, 10, "#6b4a33"))
        o.append(R(668, sy + 10, 6, 6, "#4b3627"))
        o.append(R(826, sy + 10, 6, 6, "#4b3627"))
    bx = 668
    for i, (_, color) in enumerate(d["languages"][:12]):
        if i == 6:
            bx = 668
        sy = 170 if i < 6 else 250
        h = [44, 36, 48, 40, 32, 46][i % 6]
        o.append(R(bx, sy - h, 18, h, color))
        o.append(R(bx + 3, sy - h + 6, 12, 3, "#00000033"))
        bx += 22
    o.append(R(790, 226, 22, 24, "#f2cc60"))  # trophy
    o.append(R(796, 222, 10, 4, "#f2cc60"))
    o.append(R(798, 250 - 8, 6, 8, "#c9a227"))

    # Desk, monitor, lamp, mug.
    o.append(R(290, 290, 320, 14, "#7a5638"))
    o.append(R(290, 304, 320, 4, "#5b3f29"))
    o.append(R(306, 308, 12, 32, "#5b3f29"))
    o.append(R(582, 308, 12, 32, "#5b3f29"))
    o.append(R(336, 140, 228, 140, "#2b303d"))
    o.append(R(344, 148, 212, 124, "#0a0f1a"))
    o.append(R(440, 280, 20, 10, "#2b303d"))
    o.append(R(420, 286, 60, 4, "#2b303d"))
    lines = ["$ git log --oneline"] + [clip(c, 33) for c in d["commits"]]
    body = lines[1:] or ["no recent commits"]
    lh = 13
    scroll = "".join(T(352, 180 + i * lh, s, 10, PAL["green2"]) for i, s in enumerate(body + body))
    o.append('<clipPath id="scr"><rect x="344" y="168" width="212" height="102"/></clipPath>')
    o.append(T(352, 162, lines[0], 10, "#ffffff", 'font-weight="bold"'))
    o.append(f'<g clip-path="url(#scr)"><g class="scroll">{scroll}</g></g>')
    o.append(R(352, 262, 7, 3, PAL["green2"], 'class="blink"'))
    # lamp
    o.append(R(304, 282, 30, 8, "#2b303d"))
    o.append(R(316, 170, 6, 112, "#2b303d"))
    o.append(R(300, 160, 40, 14, "#f2cc60"))
    o.append('<polygon points="300,174 340,174 380,290 260,290" fill="#f2cc60" opacity="0.08"/>')
    # mug with steam
    o.append(R(576, 266, 18, 24, "#e6e1d6"))
    o.append(R(594, 272, 6, 10, "#e6e1d6"))
    for i, sx in enumerate((580, 588)):
        o.append(R(sx, 250, 3, 8, "#ffffff55", f'class="steam" style="animation-delay:{i * 0.8}s"'))
    # chair
    o.append(R(470, 300, 60, 10, "#2b303d"))
    o.append(R(496, 310, 8, 30, "#2b303d"))
    o.append(R(480, 336, 40, 4, "#2b303d"))

    # Plant.
    o.append(R(120, 300, 44, 40, "#b5653b"))
    o.append(R(116, 296, 52, 8, "#9a5330"))
    o.append(R(140, 230, 6, 66, "#2f8f3a"))
    for lx, ly, lw in [(146, 238, 26), (114, 252, 26), (146, 266, 22), (120, 278, 20)]:
        o.append(R(lx, ly, lw, 8, "#3fb950"))

    # Cat with wagging tail.
    o.append('<g class="tail"><rect x="636" y="346" width="34" height="6" fill="#e39b4a"/></g>')
    o.append(R(668, 336, 56, 20, "#e39b4a"))
    o.append(R(714, 324, 24, 22, "#e39b4a"))
    o.append(R(716, 318, 6, 6, "#e39b4a"))
    o.append(R(730, 318, 6, 6, "#e39b4a"))
    o.append(R(722, 332, 10, 2, "#1c2033"))
    o.append(R(680, 342, 30, 3, "#c97f33"))
    o.append(T(748, 318, "z", 14, PAL["muted"], 'class="zz"'))

    style = (
        "@keyframes tw{0%,100%{opacity:1}50%{opacity:.15}}.tw{animation:tw 3s infinite}"
        f"@keyframes sc{{from{{transform:translateY(0)}}to{{transform:translateY(-{len(body) * lh}px)}}}}"
        f".scroll{{animation:sc {len(body) * 2.2:.1f}s linear infinite}}"
        "@keyframes bl{50%{opacity:0}}.blink{animation:bl 1s steps(1) infinite}"
        "@keyframes rot{to{transform:rotate(360deg)}}"
        ".hand-m,.hand-h{transform-origin:790px 90px;transform-box:view-box}"
        ".hand-m{animation:rot 12s linear infinite}.hand-h{animation:rot 144s linear infinite}"
        "@keyframes wag{0%,100%{transform:rotate(0)}50%{transform:rotate(-14deg)}}"
        ".tail{transform-origin:670px 349px;transform-box:view-box;animation:wag 1.6s ease-in-out infinite}"
        "@keyframes st{0%{opacity:0;transform:translateY(6px)}50%{opacity:1}100%{opacity:0;transform:translateY(-10px)}}"
        ".steam{animation:st 2.4s infinite}"
        "@keyframes z{0%{opacity:0;transform:translate(0,0)}50%{opacity:1}100%{opacity:0;transform:translate(8px,-14px)}}"
        ".zz{animation:z 3s infinite}"
    )
    # Rounded frame around the scene.
    framed = (f'<clipPath id="fr"><rect width="{W}" height="{H}" rx="14"/></clipPath>'
              f'<g clip-path="url(#fr)">{"".join(o)}</g>')
    return svg(W, H, framed, style)


def header(o, y, label, W):
    o.append(T(24, y, f"> {label}", 22, PAL["green"], 'font-weight="bold" letter-spacing="2"'))
    o.append(f'<line x1="{int(34 + (len(label) + 2) * 15.2)}" y1="{y - 7}" x2="{W - 24}" y2="{y - 7}" '
             f'stroke="{PAL["line"]}" stroke-dasharray="4 4"/>')


def about(d):
    W = 880
    cur, best = streaks(d["days"])
    H = 150 + len(CONFIG["about"]) * 22 + 120
    o = [R(0, 0, W, H, PAL["bg"], 'rx="14"')]
    header(o, 44, "ABOUT", W)
    o.append(T(24, 90, d["name"], 30, PAL["text"], 'font-weight="bold"'))
    o.append(T(24, 118, CONFIG["tagline"], 15, PAL["muted"]))
    y = 152
    for line in CONFIG["about"]:
        o.append(T(24, y, "▸ " + line, 14, PAL["text"]))
        y += 22
    y += 10
    o.append(R(24, y, W - 48, 92, PAL["card"], f'rx="10" stroke="{PAL["line"]}"'))
    stats = [(d["commits_year"], "COMMITS / YR"), (d["prs"], "PULL REQS"),
             (d["stars"], "STARS"), (f"{best}D", "BEST STREAK")]
    cw = (W - 48) / 4
    for i, (v, lbl) in enumerate(stats):
        x = 24 + cw * i + 26
        o.append(T(x, y + 52, str(v), 36, PAL["text"], 'font-weight="bold"'))
        o.append(T(x, y + 76, lbl, 13, PAL["muted"], 'letter-spacing="1"'))
    return svg(W, H, "".join(o))


def project_card(p):
    W, H = 430, 150
    o = [R(0, 0, W, H, PAL["card"], f'rx="12" stroke="{PAL["line"]}"')]
    # Symmetric 5x5 identicon from the repo name, tinted with the language colour.
    seed = 0
    for ch in p["name"]:
        seed = (seed * 131 + ord(ch)) & 0xFFFFFFFF
    color = p["color"]
    o.append(R(18, 18, 100, 100, color, 'rx="8" opacity="0.28"'))
    cell = 16
    for row in range(5):
        for col in range(3):
            seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
            if (seed >> 16) % 2:
                for c in {col, 4 - col}:
                    o.append(R(28 + c * cell, 28 + row * cell, cell, cell, color))
    o.append(T(136, 44, clip(p["name"], 24), 17, PAL["text"], 'font-weight="bold"'))
    words, line, y = p["desc"].split(), "", 70
    for w in words:  # simple word wrap, max 2 lines
        if len(line) + len(w) + 1 > 34:
            o.append(T(136, y, line, 13, PAL["muted"]))
            y += 18
            line = w
            if y > 88:
                line = ""
                break
        else:
            line = (line + " " + w).strip()
    if line:
        o.append(T(136, y, line, 13, PAL["muted"]))
    o.append(T(136, 132, f"★ {p['stars']}", 15, PAL["green"]))
    o.append(R(W - 24 - len(p["lang"]) * 8 - 18, 122, 12, 12, color, 'rx="2"'))
    o.append(T(W - 24, 132, p["lang"], 13, PAL["muted"], 'text-anchor="end"'))
    return svg(W, H, "".join(o))


def activity(d):
    W, H = 880, 230
    cur, best = streaks(d["days"])
    o = [R(0, 0, W, H, PAL["bg"], 'rx="14"')]
    header(o, 44, "ACTIVITY", W)
    days = d["days"][-26 * 7:]
    first = datetime.fromisoformat(days[0][0]).weekday()  # Mon=0
    offset = (first + 1) % 7  # GitHub columns start on Sunday
    peak = max([n for _, n in days] + [1])
    for i, (_, n) in enumerate(days):
        k = i + offset
        lvl = 0 if n == 0 else min(4, 1 + int(3 * n / peak))
        o.append(R(24 + (k // 7) * 18, 68 + (k % 7) * 18, 14, 14, LEVELS[lvl], 'rx="2"'))
    x = 24 + 27 * 18 + 40
    for i, (lbl, v) in enumerate([("CURRENT STREAK", plural(cur, "day")), ("BEST STREAK", plural(best, "day")),
                                   ("THIS YEAR", f"{d['contributions']} contributions")]):
        o.append(T(x, 82 + i * 48, lbl, 12, PAL["muted"], 'letter-spacing="1"'))
        o.append(T(x, 104 + i * 48, v, 20, PAL["text"], 'font-weight="bold"'))
    return svg(W, H, "".join(o))


def main():
    sample = "--sample" in sys.argv
    if sample:
        d = fetch_sample()
    else:
        token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
        if not token:
            raise SystemExit("Set GITHUB_TOKEN (or run with --sample).")
        d = fetch_live(token)
    d["name"] = CONFIG["display_name"]
    OUT.mkdir(exist_ok=True)
    (OUT / "hero.svg").write_text(hero(d), encoding="utf-8")
    (OUT / "about.svg").write_text(about(d), encoding="utf-8")
    (OUT / "activity.svg").write_text(activity(d), encoding="utf-8")
    for i, p in enumerate(d["projects"][:4], 1):
        (OUT / f"project-{i}.svg").write_text(project_card(p), encoding="utf-8")
    (OUT / "projects.json").write_text(json.dumps(
        [{"name": p["name"], "url": p["url"]} for p in d["projects"][:4]], indent=2))
    print(f"wrote SVGs to {OUT}")


if __name__ == "__main__":
    main()
