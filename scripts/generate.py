#!/usr/bin/env python3
"""Builds the animated, square-pixel SVG cards used by README.md.

Data comes from the GitHub GraphQL API (token in GITHUB_TOKEN/GH_TOKEN, or the
local `gh` login); layout and copy come from profile.json.
Output: assets/{dark,light}/*.svg and README.md.
"""
import datetime as dt
import io
import json
import math
import os
import random
import re
import subprocess
import sys
import urllib.request
from pathlib import Path
from xml.sax.saxutils import escape

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
CONFIG = json.loads((ROOT / "profile.json").read_text())
OUT = ROOT / "assets"
W = 900
MONO = "ui-monospace,SFMono-Regular,Menlo,Consolas,'Liberation Mono',monospace"
ICON_CDN = "https://cdn.jsdelivr.net/npm/simple-icons@13/icons/{}.svg"

THEMES = {
    "dark": dict(bg="#0b0b0c", panel="#111113", fg="#ececec", muted="#7c7c80",
                 accent="#e3202c", empty="#1c1416", line="#2a1a1c",
                 shades=["#e3202c", "#ff5a5f", "#a3121b", "#ffb3b5", "#6b0d13", "#f2f2f2"]),
    "light": dict(bg="#f8f2ea", panel="#f3ebe1", fg="#1b1b1b", muted="#77706a",
                  accent="#d0161f", empty="#e9ddd0", line="#e2cfc0",
                  shades=["#d0161f", "#f0545a", "#8f0f17", "#f6a8ab", "#5c0a10", "#2a2a2a"]),
}

# 5x7 bitmap font for the big pixel name.
FONT = {
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "B": ["11110", "10001", "10001", "11110", "10001", "10001", "11110"],
    "C": ["01111", "10000", "10000", "10000", "10000", "10000", "01111"],
    "D": ["11110", "10001", "10001", "10001", "10001", "10001", "11110"],
    "E": ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    "F": ["11111", "10000", "10000", "11110", "10000", "10000", "10000"],
    "G": ["01111", "10000", "10000", "10011", "10001", "10001", "01111"],
    "H": ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
    "I": ["11111", "00100", "00100", "00100", "00100", "00100", "11111"],
    "J": ["00111", "00010", "00010", "00010", "00010", "10010", "01100"],
    "K": ["10001", "10010", "10100", "11000", "10100", "10010", "10001"],
    "L": ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
    "M": ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    "N": ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    "O": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    "P": ["11110", "10001", "10001", "11110", "10000", "10000", "10000"],
    "Q": ["01110", "10001", "10001", "10001", "10101", "10010", "01101"],
    "R": ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
    "S": ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
    "T": ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    "U": ["10001", "10001", "10001", "10001", "10001", "10001", "01110"],
    "V": ["10001", "10001", "10001", "10001", "10001", "01010", "00100"],
    "W": ["10001", "10001", "10001", "10101", "10101", "10101", "01010"],
    "X": ["10001", "10001", "01010", "00100", "01010", "10001", "10001"],
    "Y": ["10001", "10001", "01010", "00100", "00100", "00100", "00100"],
    "Z": ["11111", "00001", "00010", "00100", "01000", "10000", "11111"],
    "0": ["01110", "10011", "10101", "10101", "10101", "11001", "01110"],
    "1": ["00100", "01100", "00100", "00100", "00100", "00100", "01110"],
    "2": ["01110", "10001", "00001", "00010", "00100", "01000", "11111"],
    "3": ["11110", "00001", "00001", "01110", "00001", "00001", "11110"],
    "4": ["00010", "00110", "01010", "10010", "11111", "00010", "00010"],
    "5": ["11111", "10000", "11110", "00001", "00001", "10001", "01110"],
    "6": ["00110", "01000", "10000", "11110", "10001", "10001", "01110"],
    "7": ["11111", "00001", "00010", "00100", "01000", "01000", "01000"],
    "8": ["01110", "10001", "10001", "01110", "10001", "10001", "01110"],
    "9": ["01110", "10001", "10001", "01111", "00001", "00010", "01100"],
    "-": ["00000", "00000", "00000", "11111", "00000", "00000", "00000"],
    ".": ["00000", "00000", "00000", "00000", "00000", "01100", "01100"],
    " ": ["00000"] * 7,
}


# ---------------------------------------------------------------- data

def http(url, data=None, headers=None):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": "profile-readme", **(headers or {})})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


QUERY = """
query($login: String!) {
  user(login: $login) {
    login name avatarUrl createdAt
    pullRequests { totalCount }
    issues { totalCount }
    followers { totalCount }
    pinnedItems(first: 6, types: REPOSITORY) { nodes { ... on Repository { name } } }
    contributionsCollection {
      totalCommitContributions restrictedContributionsCount
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount contributionLevel } }
      }
    }
    repositories(first: 100, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC,
                 orderBy: {field: PUSHED_AT, direction: DESC}) {
      totalCount
      nodes {
        name description url stargazerCount pushedAt
        primaryLanguage { name color }
        repositoryTopics(first: 4) { nodes { topic { name } } }
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) { edges { size node { name } } }
        defaultBranchRef { target { ... on Commit { oid messageHeadline committedDate } } }
      }
    }
  }
}
"""


def fetch_user(login):
    body = json.dumps({"query": QUERY, "variables": {"login": login}}).encode()
    tok = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if tok:
        res = json.loads(http("https://api.github.com/graphql", body,
                              {"Authorization": f"bearer {tok}", "Content-Type": "application/json"}))
    else:  # local runs: reuse the GitHub CLI login
        res = json.loads(subprocess.run(["gh", "api", "graphql", "--input", "-"], input=body,
                                        capture_output=True, check=True).stdout)
    if res.get("errors"):
        sys.exit(f"GraphQL error: {res['errors']}")
    return res["data"]["user"]


_ICON_META = None


def icon(slug):
    """Returns (svg path, brand hex) or (None, None)."""
    global _ICON_META
    try:
        svg = http(ICON_CDN.format(slug)).decode()
        path = re.search(r'<path d="([^"]+)"', svg).group(1)
    except Exception as e:  # noqa: BLE001 - a missing icon falls back to initials
        print(f"icon {slug}: {e}", file=sys.stderr)
        return None, None
    if _ICON_META is None:
        try:
            raw = json.loads(http("https://cdn.jsdelivr.net/npm/simple-icons@13/_data/simple-icons.json"))
            _ICON_META = raw["icons"] if isinstance(raw, dict) else raw
        except Exception:  # noqa: BLE001
            _ICON_META = []
    title = re.search(r"<title>([^<]+)</title>", svg)
    hexcolor = None
    for item in _ICON_META:
        if item.get("slug") == slug or (title and item.get("title") == title.group(1)):
            hexcolor = "#" + item["hex"]
            break
    return path, hexcolor


def avatar_grid(url, n=36):
    sep = "&" if "?" in url else "?"
    img = Image.open(io.BytesIO(http(f"{url}{sep}s=240"))).convert("L")
    img = img.resize((n, n), Image.Resampling.BOX)
    px = list(img.tobytes())
    lo, hi = min(px), max(px)
    span = max(hi - lo, 1)
    return [[(px[y * n + x] - lo) / span for x in range(n)] for y in range(n)]


# ---------------------------------------------------------------- svg helpers

def svg_doc(t, h, body, css=""):
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{h}" viewBox="0 0 {W} {h}" font-family="{MONO}">
<style>
.t{{fill:{t['fg']}}} .m{{fill:{t['muted']}}} .a{{fill:{t['accent']}}}
.sq{{opacity:0;animation:pop .45s cubic-bezier(.2,.8,.2,1.4) forwards;transform-box:fill-box;transform-origin:center}}
.fade{{opacity:0;animation:fade .6s ease-out forwards}}
@keyframes pop{{0%{{opacity:0;transform:scale(.2)}}100%{{opacity:1;transform:scale(1)}}}}
@keyframes fade{{to{{opacity:1}}}}
{css}
</style>
<rect width="{W}" height="{h}" rx="10" fill="{t['bg']}"/>
{body}
</svg>
"""


def sq(x, y, s, fill, delay, extra=""):
    return f'<rect class="sq" x="{x:.1f}" y="{y:.1f}" width="{s}" height="{s}" fill="{fill}" style="animation-delay:{delay:.2f}s"{extra}/>'


def section(t, x, y, title, cmd, delay=0.0):
    return (f'<g class="fade" style="animation-delay:{delay:.2f}s">'
            f'<rect x="{x}" y="{y - 11}" width="11" height="11" fill="{t["accent"]}"/>'
            f'<text x="{x + 20}" y="{y}" class="t" font-size="16" font-weight="700">{escape(title)}</text>'
            f'<text x="{x + 30 + len(title) * 9.6:.0f}" y="{y}" class="m" font-size="12">{escape(cmd)}</text></g>')


def trunc(s, n):
    s = (s or "").strip()
    return s if len(s) <= n else s[: n - 1].rstrip() + "…"


def wrap(s, n, lines):
    words, out, cur = (s or "").split(), [], ""
    for w in words:
        if len(cur) + len(w) + (1 if cur else 0) > n:
            out.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}" if cur else w
    if cur:
        out.append(cur)
    if len(out) > lines:
        out = out[:lines]
        out[-1] = trunc(out[-1] + " …", n)
    return out


def ago(iso, now):
    d = dt.datetime.fromisoformat(iso.replace("Z", "+00:00"))
    days = (now - d).days
    if days <= 0:
        return "today"
    if days == 1:
        return "yesterday"
    if days < 14:
        return f"{days} days ago"
    if days < 60:
        return f"{days // 7} weeks ago"
    return d.strftime("%b %Y")


def fmt(n):
    return f"{n:,}"


# ---------------------------------------------------------------- cards

def card_header(t, user, grid):
    h = 268
    rng = random.Random(7)
    cells = [(x, y) for y in range(len(grid)) for x in range(len(grid))]
    order = list(range(len(cells)))
    rng.shuffle(order)
    rank = {c: i for i, c in enumerate(order)}
    s, gap, ox, oy = 5, 1, 24, 26
    parts = []
    for i, (x, y) in enumerate(cells):
        b = grid[y][x]
        delay = 0.05 + rank[i] / len(cells) * 1.3
        if b < 0.12:
            parts.append(sq(ox + x * (s + gap), oy + y * (s + gap), s, t["empty"], delay))
        else:
            parts.append(sq(ox + x * (s + gap), oy + y * (s + gap), s, t["accent"], delay,
                            f' fill-opacity="{0.35 + 0.65 * b:.2f}"'))

    name = CONFIG.get("display_name") or (user["name"] or user["login"]).upper()
    name = "".join(c for c in name.upper() if c in FONT)[:9]
    cell = min(12, int(560 / max(len(name), 1) / 6.2))
    nx, ny = 270, 40
    for ci, ch in enumerate(name):
        for r, row in enumerate(FONT[ch]):
            for c, bit in enumerate(row):
                if bit == "1":
                    col = ci * 6 + c
                    parts.append(sq(nx + col * cell, ny + r * cell, cell - 2, t["accent"], 0.6 + col * 0.03 + r * 0.01))
    ty = ny + 7 * cell + 34
    parts.append(f'<text x="{nx}" y="{ty}" class="t fade" font-size="14" font-weight="700" style="animation-delay:1.6s">'
                 f'{escape(trunc(CONFIG.get("tagline", ""), 68))}</text>')
    sub = CONFIG.get("location") or f"github.com/{user['login']}"
    parts.append(f'<g class="fade" style="animation-delay:1.8s"><rect x="{nx}" y="{ty + 15}" width="8" height="8" fill="{t["accent"]}"/>'
                 f'<text x="{nx + 16}" y="{ty + 23}" class="m" font-size="12">{escape(sub)}</text></g>')
    return svg_doc(t, h, "\n".join(parts))


def about_entries(user, now):
    if CONFIG.get("about"):
        return [(e.get("hash", "")[:7], e["text"], e.get("when", "")) for e in CONFIG["about"]]
    out = []
    for r in user["repositories"]["nodes"]:
        if r["name"].lower() == user["login"].lower():
            continue
        c = (r.get("defaultBranchRef") or {}).get("target") or {}
        if not c.get("oid"):
            continue
        desc = r["description"] or c.get("messageHeadline") or ""
        out.append((c["oid"][:7], f"{r['name']}: {desc}" if desc else f"pushed {r['name']}", ago(c["committedDate"], now)))
        if len(out) == 5:
            break
    out.append(("0000000", "init: joined GitHub", dt.datetime.fromisoformat(user["createdAt"].replace("Z", "+00:00")).strftime("%b %Y")))
    return out


def card_about(t, user, now):
    entries = about_entries(user, now)
    row, top = 30, 62
    h = top + row * len(entries) + 14
    parts = [section(t, 24, 34, "about", "git log --graph --oneline")]
    gx = 40
    parts.append(f'<rect x="{gx - 1}" y="{top - 4}" width="2" height="{row * (len(entries) - 1) + 8}" fill="{t["accent"]}" '
                 f'class="fade" style="animation-delay:.2s"/>')
    for i, (sha, text, when) in enumerate(entries):
        y = top + i * row
        d = 0.35 + i * 0.35
        parts.append(sq(gx - 6, y - 6, 12, t["accent"], d))
        head = ""
        msg_x = 0
        if i == 0:
            head = f'<tspan class="a" font-weight="700"> (HEAD -&gt; main)</tspan>'
            msg_x = 1
        label = escape(trunc(text, 72 - 16 * msg_x))
        width = 720
        parts.append(
            f'<clipPath id="c{i}"><rect x="60" y="{y - 14}" width="0" height="22">'
            f'<animate attributeName="width" from="0" to="{width}" begin="{d:.2f}s" dur=".7s" fill="freeze"/></rect></clipPath>'
            f'<text x="62" y="{y + 4}" font-size="13" clip-path="url(#c{i})"><tspan class="m">{sha}</tspan>{head}'
            f'<tspan class="t"> {label}</tspan></text>'
            f'<text x="{W - 24}" y="{y + 4}" class="m fade" font-size="11" text-anchor="end" style="animation-delay:{d + .5:.2f}s">{escape(when)}</text>')
    return svg_doc(t, h, "\n".join(parts))


def card_stack(t, items, icons):
    per_row, tile = 8, 106
    rows = math.ceil(len(items) / per_row)
    h = 60 + rows * 96
    parts = [section(t, 24, 34, "stack", f"ls ~/stack | wc -l   {len(items)}")]
    for i, it in enumerate(items):
        x = 24 + (i % per_row) * tile
        y = 56 + (i // per_row) * 96
        d = 0.2 + i * 0.09
        path, color = icons.get(it["icon"], (None, None))
        color = color or t["accent"]
        lum = int(color[1:3], 16) * .299 + int(color[3:5], 16) * .587 + int(color[5:7], 16) * .114
        if (t is THEMES["dark"] and lum < 60) or (t is THEMES["light"] and lum > 225):
            color = t["fg"]
        cx = x + tile / 2 - 6
        parts.append(f'<rect class="sq" x="{cx - 26:.0f}" y="{y}" width="52" height="52" rx="6" fill="{t["panel"]}" '
                     f'stroke="{t["line"]}" style="animation-delay:{d:.2f}s"/>')
        if path:
            parts.append(f'<g class="fade" style="animation-delay:{d + .15:.2f}s">'
                         f'<path transform="translate({cx - 14:.0f} {y + 12}) scale(1.1667)" d="{path}" fill="{color}"/></g>')
        else:
            parts.append(f'<text x="{cx:.0f}" y="{y + 32}" class="a fade" font-size="16" font-weight="700" text-anchor="middle" '
                         f'style="animation-delay:{d + .15:.2f}s">{escape(it["label"][:2])}</text>')
        parts.append(f'<text x="{cx:.0f}" y="{y + 72}" class="m fade" font-size="11" text-anchor="middle" '
                     f'style="animation-delay:{d + .2:.2f}s">{escape(it["label"])}</text>')
    return svg_doc(t, h, "\n".join(parts))


def card_stats(t, user):
    repos = user["repositories"]["nodes"]
    cc = user["contributionsCollection"]
    stats = [("commits", cc["totalCommitContributions"] + cc["restrictedContributionsCount"]),
             ("PRs", user["pullRequests"]["totalCount"]),
             ("issues", user["issues"]["totalCount"]),
             ("stars", sum(r["stargazerCount"] for r in repos)),
             ("repos", user["repositories"]["totalCount"])]
    h = 290
    parts = [section(t, 24, 34, "stats", "gh api /users/" + user["login"])]
    top = max(v for _, v in stats) or 1
    cell, maxc, base = 14, 11, 240
    for i, (label, v) in enumerate(stats):
        x = 40 + i * 92
        n = 0 if v == 0 else max(1, round(maxc * math.log1p(v) / math.log1p(top)))
        for k in range(maxc):
            parts.append(f'<rect class="sq" x="{x}" y="{base - (k + 1) * (cell + 2)}" width="52" height="{cell}" '
                         f'fill="{t["accent"] if k < n else t["empty"]}" style="animation-delay:{0.2 + i * 0.12 + k * 0.05:.2f}s"/>')
        parts.append(f'<text x="{x + 26}" y="{base - max(n, 1) * (cell + 2) - 10}" class="t fade" font-size="15" '
                     f'font-weight="700" text-anchor="middle" style="animation-delay:{0.4 + i * 0.12 + n * 0.05:.2f}s">{fmt(v)}</text>')
        parts.append(f'<text x="{x + 26}" y="{base + 22}" class="m" font-size="12" text-anchor="middle">{label}</text>')

    # languages waffle: 10x10, one square per percent
    sizes = {}
    for r in repos:
        for e in r["languages"]["edges"]:
            sizes[e["node"]["name"]] = sizes.get(e["node"]["name"], 0) + e["size"]
    total = sum(sizes.values()) or 1
    langs = sorted(sizes.items(), key=lambda kv: -kv[1])[:6]
    counts = [round(s / total * 100) for _, s in langs]
    counts[0] += 100 - sum(counts)
    colors = []
    for li, c in enumerate(counts):
        colors += [t["shades"][li % len(t["shades"])]] * max(c, 0)
    colors = (colors + [t["empty"]] * 100)[:100]
    lx, ly = 520, 64
    parts.append(f'<text x="{lx}" y="{ly - 10}" class="t" font-size="13" font-weight="700">'
                 f'<tspan class="a">■</tspan> languages</text>')
    for k, col in enumerate(colors):
        cx, cy = k % 10, k // 10
        parts.append(sq(lx + cx * 17, ly + cy * 17, 15, col, 0.5 + (cx + cy) * 0.05))
    for li, ((name, s), c) in enumerate(zip(langs, counts)):
        y = ly + 10 + li * 26
        parts.append(f'<g class="fade" style="animation-delay:{1.2 + li * .1:.2f}s">'
                     f'<rect x="{lx + 190}" y="{y - 9}" width="10" height="10" fill="{t["shades"][li % len(t["shades"])]}"/>'
                     f'<text x="{lx + 208}" y="{y}" class="t" font-size="12">{escape(trunc(name, 12))}</text>'
                     f'<text x="{W - 24}" y="{y}" class="m" font-size="12" text-anchor="end">{s / total * 100:.1f}%</text></g>')
    return svg_doc(t, h, "\n".join(parts))


LEVELS = {"NONE": 0, "FIRST_QUARTILE": .35, "SECOND_QUARTILE": .55, "THIRD_QUARTILE": .78, "FOURTH_QUARTILE": 1}


def streaks(days, today):
    cur = longest = run = 0
    for d in days:
        run = run + 1 if d["contributionCount"] > 0 else 0
        longest = max(longest, run)
    past = [d for d in days if d["date"] <= today]
    if past and past[-1]["contributionCount"] == 0:
        past = past[:-1]  # today isn't over yet
    for d in reversed(past):
        if d["contributionCount"] == 0:
            break
        cur += 1
    return cur, longest


def card_streak(t, user, now):
    cal = user["contributionsCollection"]["contributionCalendar"]
    weeks = cal["weeks"]
    days = [d for w in weeks for d in w["contributionDays"]]
    cur, longest = streaks(days, now.date().isoformat())
    h = 190
    parts = [section(t, 24, 34, "streak", "git log --since='1 year ago' | wc -l")]
    s, g, ox, oy = 10, 3, 60, 76
    last_month = None
    for wi, w in enumerate(weeks):
        first = w["contributionDays"][0]["date"]
        month = first[5:7]
        if month != last_month and wi < len(weeks) - 2:
            parts.append(f'<text x="{ox + wi * (s + g)}" y="{oy - 10}" class="m" font-size="10">'
                         f'{dt.date.fromisoformat(first).strftime("%b")}</text>')
            last_month = month
        for d in w["contributionDays"]:
            wd = dt.date.fromisoformat(d["date"]).isoweekday() % 7
            lv = LEVELS.get(d["contributionLevel"], 0)
            fill = t["accent"] if lv else t["empty"]
            op = f' fill-opacity="{lv}"' if lv else ""
            parts.append(sq(ox + wi * (s + g), oy + wd * (s + g), s, fill, 0.2 + wi * 0.025, op))
    for wd, lab in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
        parts.append(f'<text x="24" y="{oy + wd * (s + g) + 9}" class="m" font-size="10">{lab}</text>')
    sx = ox + len(weeks) * (s + g) + 22
    for k, (val, lab) in enumerate(((fmt(cal["totalContributions"]), "contributions"),
                                    (f"{cur} days", "current streak"),
                                    (f"{longest} days", "longest streak"))):
        y = oy + 12 + k * 34
        parts.append(f'<g class="fade" style="animation-delay:{1.6 + k * .15:.2f}s">'
                     f'<text x="{sx}" y="{y}" class="a" font-size="15" font-weight="700">{val}</text>'
                     f'<text x="{sx}" y="{y + 14}" class="m" font-size="9.5">{lab}</text></g>')
    return svg_doc(t, h, "\n".join(parts))


def card_projects_title(t):
    return svg_doc(t, 50, section(t, 24, 32, "projects", "gh repo list --pinned"))


def card_project(t, repo, desc, idx):
    w, h = 440, 150
    lang = repo.get("primaryLanguage") or {}
    tags = [lang.get("name")] if lang.get("name") else []
    tags += [n["topic"]["name"] for n in repo["repositoryTopics"]["nodes"]]
    lines = wrap(desc or "No description yet.", 50, 2)
    d = 0.1 + idx * 0.15
    body = [f'<rect x="1" y="1" width="{w - 2}" height="{h - 2}" rx="8" fill="{t["panel"]}" stroke="{t["line"]}"/>',
            f'<g class="fade" style="animation-delay:{d:.2f}s">',
            f'<rect x="20" y="22" width="12" height="14" rx="2" fill="none" stroke="{t["muted"]}" stroke-width="1.5"/>',
            f'<text x="42" y="34" class="a" font-size="15" font-weight="700">{escape(trunc(repo["name"], 26))}</text>',
            f'<text x="{w - 20}" y="34" class="m" font-size="11" text-anchor="end">Public  ★ {repo["stargazerCount"]}</text>']
    for k, ln in enumerate(lines):
        body.append(f'<text x="20" y="{66 + k * 18}" class="t" font-size="12.5">{escape(ln)}</text>')
    x = 20
    for k, tag in enumerate(tags[:4]):
        if k == 0:
            body.append(f'<circle cx="{x + 5}" cy="{h - 27}" r="5" fill="{t["accent"]}"/>')
            x += 14
        body.append(f'<text x="{x}" y="{h - 23}" class="m" font-size="11">{escape(tag)}</text>')
        x += len(tag) * 6.7 + 16
    body.append("</g>")
    # a row of squares sweeping in along the top edge, like the reference
    for k in range(8):
        body.append(sq(w - 20 - 8 * 7 + k * 7, 46, 5, t["accent"], d + 0.3 + k * 0.06, f' fill-opacity="{1 - k * 0.1:.1f}"'))
    svg = svg_doc(t, h, "\n".join(body))
    return svg.replace(f'width="{W}" height="{h}" viewBox="0 0 {W} {h}"', f'width="{w}" height="{h}" viewBox="0 0 {w} {h}"') \
              .replace(f'<rect width="{W}" height="{h}" rx="10"', f'<rect width="{w}" height="{h}" rx="10"')


def card_footer(t, user):
    h = 110
    objs = user["repositories"]["totalCount"] * 113
    parts = [f'<text x="24" y="36" font-size="14"><tspan class="a" font-weight="700">$</tspan>'
             f'<tspan class="t" font-weight="700"> git push origin main</tspan></text>',
             f'<text x="24" y="64" class="m fade" font-size="12" style="animation-delay:.6s">'
             f'Writing objects: 100% ({fmt(objs)}/{fmt(objs)}), done.  thanks for stopping by.</text>']
    for k in range(52):
        parts.append(sq(24 + k * 16, 80, 12, t["accent"], 0.8 + k * 0.04))
    return svg_doc(t, h, "\n".join(parts))


# ---------------------------------------------------------------- readme

def picture(name, alt, width=None, href=None):
    w = f' width="{width}"' if width else ' width="100%"'
    img = (f'<picture><source media="(prefers-color-scheme: dark)" srcset="assets/dark/{name}.svg">'
           f'<img alt="{escape(alt)}" src="assets/light/{name}.svg"{w}></picture>')
    return f'<a href="{href}">{img}</a>' if href else img


def readme(user, projects):
    login = user["login"]
    rows = []
    for i in range(0, len(projects), 2):
        rows.append("".join(picture(f"project-{j}", r["name"], "49%", r["url"]) + " "
                            for j, (r, _) in enumerate(projects[i:i + 2], start=i)).strip())
    socials = " &nbsp;·&nbsp; ".join(f'<a href="{s["url"]}">{escape(s["label"])}</a>' for s in CONFIG.get("socials", []))
    return f"""<!-- Generated by scripts/generate.py — edit profile.json instead. -->
<div align="center">

{picture("header", f"{login} — {CONFIG.get('tagline', '')}")}

{picture("about", "about")}

{picture("stack", "stack")}

{picture("stats", "GitHub stats")}

{picture("streak", "contribution streak")}

{picture("projects", "projects")}

{chr(10).join(p + chr(10) for p in rows)}
{picture("footer", "git push origin main")}

{socials}

</div>
"""


def main():
    now = dt.datetime.now(dt.timezone.utc)
    user = fetch_user(CONFIG["login"])
    grid = avatar_grid(user["avatarUrl"])
    icons = {it["icon"]: icon(it["icon"]) for it in CONFIG.get("stack", [])}

    by_name = {r["name"].lower(): r for r in user["repositories"]["nodes"]}
    wanted = CONFIG.get("projects") or [{"repo": n["name"]} for n in user["pinnedItems"]["nodes"] if n]
    projects = [(by_name[p["repo"].lower()], p.get("description")) for p in wanted if p["repo"].lower() in by_name]
    if not projects:
        projects = [(r, None) for r in user["repositories"]["nodes"] if r["name"].lower() != user["login"].lower()][:4]

    for name, t in THEMES.items():
        d = OUT / name
        d.mkdir(parents=True, exist_ok=True)
        for old in d.glob("project-*.svg"):
            old.unlink()
        files = {
            "header": card_header(t, user, grid),
            "about": card_about(t, user, now),
            "stack": card_stack(t, CONFIG.get("stack", []), icons),
            "stats": card_stats(t, user),
            "streak": card_streak(t, user, now),
            "projects": card_projects_title(t),
            "footer": card_footer(t, user),
        }
        for i, (repo, desc) in enumerate(projects):
            files[f"project-{i}"] = card_project(t, repo, desc or repo["description"], i)
        for fname, svg in files.items():
            (d / f"{fname}.svg").write_text(svg)
    (ROOT / "README.md").write_text(readme(user, projects))
    print(f"generated {len(files)} cards x {len(THEMES)} themes")


if __name__ == "__main__":
    main()
