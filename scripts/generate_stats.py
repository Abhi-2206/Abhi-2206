#!/usr/bin/env python3
"""
Generate animated, Apple-style SVG cards for a GitHub profile README.

Output (in ./assets, one light + one dark file per card):
    banner, overview, heatmap, monthly, languages, repos

Usage:
    GITHUB_TOKEN=xxx python scripts/generate_stats.py     # live data
    python scripts/generate_stats.py --demo               # fake data, no token

Only the Python standard library is used.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import sys
import urllib.request
from datetime import date, datetime, timedelta, timezone
from html import escape
from pathlib import Path

# --------------------------------------------------------------------------- #
# Config - edit these
# --------------------------------------------------------------------------- #
USERNAME = "Abhi-2206"
NAME = "Abhigyan Ganguly"
PILL = "B.Tech CSE  ·  Newton School of Technology"
TAGLINES = [
    "Building things that solve real problems.",
    "Learning DSA one problem at a time.",
    "Exploring open source  ·  GSoC 2027.",
    "Turning ideas into working software.",
]
STACK = [
    ("Languages", "#0071e3", [
        ("Python", "#3572A5"), ("C++", "#f34b7d"), ("JavaScript", "#f1e05a"),
        ("HTML5", "#e34c26"), ("CSS3", "#563d7c"),
    ]),
    ("Frontend & Backend", "#30b455", [
        ("React", "#61dafb"), ("Node.js", "#339933"),
        ("Express.js", "#8e8e93"), ("REST APIs", "#0071e3"),
    ]),
    ("Databases & ORM", "#ff9f0a", [
        ("PostgreSQL", "#4169e1"), ("MongoDB", "#47a248"), ("Prisma", "#2d3748"),
    ]),
    ("Tools & Automation", "#bf5af2", [
        ("Git", "#f05032"), ("GitHub", "#8e8e93"), ("VS Code", "#007acc"),
        ("n8n", "#ea4b71"), ("AI APIs", "#30d158"),
    ]),
]
OUT_DIR = Path(__file__).resolve().parent.parent / "assets"

W = 840  # width of every card
PAD = 32
FONT = (
    "-apple-system, BlinkMacSystemFont, 'SF Pro Display', 'SF Pro Text', "
    "'Helvetica Neue', Helvetica, Arial, sans-serif"
)

THEMES = {
    "light": dict(
        bg="#ffffff", border="#d2d2d7", text="#1d1d1f", sub="#6e6e73",
        tile="#f5f5f7", accent="#0071e3", green="#30b455", orange="#ff9f0a",
        heat=["#ebebef", "#bdecc9", "#78d894", "#34b85a", "#1e8a3e"],
    ),
    "dark": dict(
        bg="#000000", border="#2c2c2e", text="#f5f5f7", sub="#98989d",
        tile="#1c1c1e", accent="#2997ff", green="#30d158", orange="#ff9f0a",
        heat=["#1c1c1e", "#12452a", "#1b7a3d", "#30b455", "#66e088"],
    ),
}

# --------------------------------------------------------------------------- #
# Data
# --------------------------------------------------------------------------- #
GRAPHQL = "https://api.github.com/graphql"


def gql(token: str, query: str, variables: dict | None = None) -> dict:
    req = urllib.request.Request(
        GRAPHQL,
        data=json.dumps({"query": query, "variables": variables or {}}).encode(),
        headers={
            "Authorization": f"bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "profile-stats-generator",
        },
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        payload = json.load(resp)
    if payload.get("errors"):
        raise RuntimeError(json.dumps(payload["errors"], indent=2))
    return payload["data"]


def month_windows(today: date, n: int = 12):
    """Return [(label, start_dt, end_dt)] for the last n calendar months."""
    out = []
    y, m = today.year, today.month
    for i in range(n - 1, -1, -1):
        mm = m - i
        yy = y
        while mm <= 0:
            mm += 12
            yy -= 1
        start = datetime(yy, mm, 1, tzinfo=timezone.utc)
        ny, nm = (yy + 1, 1) if mm == 12 else (yy, mm + 1)
        end = datetime(ny, nm, 1, tzinfo=timezone.utc) - timedelta(seconds=1)
        end = min(end, datetime.now(timezone.utc))
        out.append((start.strftime("%b"), start, end))
    return out


def iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def streaks(days: list[tuple[str, int]]) -> tuple[int, int]:
    days = sorted(days)
    longest = run = 0
    for _, c in days:
        run = run + 1 if c > 0 else 0
        longest = max(longest, run)
    current = 0
    seq = days[:]
    if seq and seq[-1][1] == 0:  # today may not have activity yet
        seq = seq[:-1]
    for _, c in reversed(seq):
        if c > 0:
            current += 1
        else:
            break
    return current, longest


def fetch_live(token: str) -> dict:
    now = datetime.now(timezone.utc)
    start = now - timedelta(days=364)
    months = month_windows(now.date())

    aliases = "\n".join(
        f'm{i}: contributionsCollection(from: "{iso(s)}", to: "{iso(e)}") '
        "{ totalCommitContributions totalPullRequestContributions totalIssueContributions }"
        for i, (_, s, e) in enumerate(months)
    )
    query = f"""
    query($login: String!, $from: DateTime!, $to: DateTime!) {{
      user(login: $login) {{
        name
        followers {{ totalCount }}
        following {{ totalCount }}
        pullRequests {{ totalCount }}
        issues {{ totalCount }}
        repositories(ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC,
                     first: 100, orderBy: {{field: PUSHED_AT, direction: DESC}}) {{
          totalCount
          nodes {{
            name description stargazerCount forkCount pushedAt
            primaryLanguage {{ name color }}
            languages(first: 10, orderBy: {{field: SIZE, direction: DESC}}) {{
              edges {{ size node {{ name color }} }}
            }}
          }}
        }}
        year: contributionsCollection(from: $from, to: $to) {{
          totalCommitContributions
          totalPullRequestContributions
          totalIssueContributions
          totalPullRequestReviewContributions
          contributionCalendar {{
            totalContributions
            weeks {{ contributionDays {{ date contributionCount weekday }} }}
          }}
        }}
        {aliases}
      }}
    }}"""
    u = gql(token, query, {"login": USERNAME, "from": iso(start), "to": iso(now)})["user"]

    repos = sorted(
        u["repositories"]["nodes"],
        key=lambda r: (-r["stargazerCount"], -r["forkCount"]),
    )
    lang_size: dict[str, list] = {}
    for r in repos:
        for e in r["languages"]["edges"]:
            n = e["node"]
            slot = lang_size.setdefault(n["name"], [0, n["color"] or "#8e8e93"])
            slot[0] += e["size"]
    languages = sorted(((k, v[1], v[0]) for k, v in lang_size.items()), key=lambda x: -x[2])

    weeks = [
        [(d["date"], d["contributionCount"], d["weekday"]) for d in w["contributionDays"]]
        for w in u["year"]["contributionCalendar"]["weeks"]
    ]
    flat = [(d, c) for w in weeks for d, c, _ in w]
    cur, lng = streaks(flat)

    return dict(
        name=u["name"] or NAME,
        followers=u["followers"]["totalCount"],
        following=u["following"]["totalCount"],
        public_repos=u["repositories"]["totalCount"],
        stars=sum(r["stargazerCount"] for r in repos),
        forks=sum(r["forkCount"] for r in repos),
        commits=u["year"]["totalCommitContributions"],
        prs=u["year"]["totalPullRequestContributions"],
        issues=u["year"]["totalIssueContributions"],
        reviews=u["year"]["totalPullRequestReviewContributions"],
        contributions=u["year"]["contributionCalendar"]["totalContributions"],
        prs_total=u["pullRequests"]["totalCount"],
        issues_total=u["issues"]["totalCount"],
        weeks=weeks,
        months=[
            dict(
                label=label,
                commits=u[f"m{i}"]["totalCommitContributions"],
                prs=u[f"m{i}"]["totalPullRequestContributions"],
                issues=u[f"m{i}"]["totalIssueContributions"],
            )
            for i, (label, _, _) in enumerate(months)
        ],
        languages=languages,
        top_repos=[
            dict(
                name=r["name"],
                desc=r["description"] or "",
                stars=r["stargazerCount"],
                forks=r["forkCount"],
                lang=(r["primaryLanguage"] or {}).get("name", ""),
                color=(r["primaryLanguage"] or {}).get("color") or "#8e8e93",
            )
            for r in repos[:5]
        ],
        current_streak=cur,
        longest_streak=lng,
        updated=now.strftime("%d %b %Y"),
    )


def fake_data() -> dict:
    rnd = random.Random(7)
    today = date.today()
    first = today - timedelta(days=364)
    first -= timedelta(days=(first.weekday() + 1) % 7)  # back to Sunday
    weeks, d = [], first
    while d <= today:
        wk = []
        for wd in range(7):
            if d <= today:
                busy = 1.0 + 1.6 * (d.month in (7, 8, 11))
                c = 0 if rnd.random() < 0.38 else int(rnd.random() ** 2 * 9 * busy)
                wk.append((d.isoformat(), c, wd))
            d += timedelta(days=1)
        weeks.append(wk)
    flat = [(a, b) for w in weeks for a, b, _ in w]
    cur, lng = streaks(flat)
    months = [
        dict(label=lab, commits=rnd.randint(8, 95), prs=rnd.randint(0, 9), issues=rnd.randint(0, 6))
        for lab, _, _ in month_windows(today)
    ]
    return dict(
        name=NAME, followers=24, following=31, public_repos=18, stars=42, forks=9,
        commits=sum(m["commits"] for m in months), prs=sum(m["prs"] for m in months),
        issues=sum(m["issues"] for m in months), reviews=11,
        contributions=sum(c for _, c in flat), prs_total=37, issues_total=14,
        weeks=weeks, months=months,
        languages=[("JavaScript", "#f1e05a", 520), ("Python", "#3572A5", 330),
                   ("C++", "#f34b7d", 260), ("CSS", "#563d7c", 140),
                   ("HTML", "#e34c26", 90), ("TypeScript", "#3178c6", 60)],
        top_repos=[
            dict(name="mini-insta", desc="Instagram-style backend with Express, Prisma and PostgreSQL.",
                 stars=12, forks=3, lang="JavaScript", color="#f1e05a"),
            dict(name="SkyCast", desc="Weather app built with React and the Open-Meteo API.",
                 stars=8, forks=1, lang="JavaScript", color="#f1e05a"),
            dict(name="LeadGenAI", desc="n8n + Groq lead-generation workflow.",
                 stars=6, forks=2, lang="Python", color="#3572A5"),
            dict(name="expense-tracker", desc="Track spending with a clean web UI.",
                 stars=4, forks=0, lang="CSS", color="#563d7c"),
            dict(name="dsa-practice", desc="C++ solutions for LeetCode and Codeforces.",
                 stars=3, forks=0, lang="C++", color="#f34b7d"),
        ],
        current_streak=cur, longest_streak=lng, updated=today.strftime("%d %b %Y"),
    )


# --------------------------------------------------------------------------- #
# SVG helpers
# --------------------------------------------------------------------------- #
def fmt(n: int) -> str:
    return f"{n:,}"


def short(text: str, n: int) -> str:
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"


def base_css(t: dict) -> str:
    return f"""
  text {{ font-family: {FONT}; fill: {t['text']}; }}
  .sub {{ fill: {t['sub']}; }}
  .fade {{ animation: fade .7s cubic-bezier(.2,.8,.2,1) both; }}
  .rise {{ animation: rise .8s cubic-bezier(.2,.8,.2,1) both; }}
  @keyframes fade {{ from {{ opacity: 0; }} }}
  @keyframes rise {{ from {{ opacity: 0; transform: translateY(10px); }} }}
  @keyframes loopgrow {{ 0% {{ transform: scaleY(0); }} 14% {{ transform: scaleY(1); }} 100% {{ transform: scaleY(1); }} }}
  @keyframes loopgrowx {{ 0% {{ transform: scaleX(0); }} 14% {{ transform: scaleX(1); }} 100% {{ transform: scaleX(1); }} }}
  @keyframes loopdraw {{ 0% {{ stroke-dashoffset: 1; }} 28% {{ stroke-dashoffset: 0; }} 100% {{ stroke-dashoffset: 0; }} }}
  @keyframes looppop {{ 0%, 6% {{ opacity: 0; transform: translateY(8px); }} 18%, 100% {{ opacity: 1; transform: none; }} }}
  @keyframes loopfade {{ 0%, 8% {{ opacity: 0; }} 20%, 100% {{ opacity: 1; }} }}
  @keyframes wave {{ 0%, 55%, 100% {{ transform: scale(1); }} 68% {{ transform: scale(.4); }} 80% {{ transform: scale(1); }} }}
  @keyframes pulse {{ 0%, 100% {{ transform: scale(1); opacity: 1; }} 50% {{ transform: scale(1.9); opacity: .45; }} }}
  @keyframes bob {{ 0%, 100% {{ transform: translateY(0); }} 50% {{ transform: translateY(-3px); }} }}
  @keyframes sweep {{ 0% {{ transform: translateX(-90px) skewX(-18deg); }} 35%, 100% {{ transform: translateX(460px) skewX(-18deg); }} }}
  @keyframes sweepwide {{ 0% {{ transform: translateX(-160px) skewX(-18deg); }} 45%, 100% {{ transform: translateX(960px) skewX(-18deg); }} }}
  @keyframes twinkle {{ 0%, 100% {{ opacity: 1; }} 50% {{ opacity: .35; }} }}
  @keyframes spin {{ to {{ transform: rotate(360deg); }} }}
  @keyframes spinrev {{ to {{ transform: rotate(-360deg); }} }}
  @keyframes slidewave {{ 0% {{ transform: translateX(0); }} 100% {{ transform: translateX(-420px); }} }}
  @keyframes barsway {{ 0%, 100% {{ transform: scaleY(.35); }} 50% {{ transform: scaleY(1); }} }}
"""


def wrap(w: int, h: int, css: str, body: str, t: dict, card: bool = True) -> str:
    frame = (
        f'<rect x=".5" y=".5" width="{w-1}" height="{h-1}" rx="22" '
        f'fill="{t["bg"]}" stroke="{t["border"]}"/>' if card else ""
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
        f'viewBox="0 0 {w} {h}" role="img">\n<style>{base_css(t)}{css}</style>\n'
        f"{frame}\n{body}\n</svg>\n"
    )


def heading(title: str, subtitle: str) -> str:
    return (
        f'<text x="{PAD}" y="46" font-size="21" font-weight="600" letter-spacing="-.4" '
        f'class="fade">{escape(title)}</text>'
        f'<text x="{PAD}" y="68" font-size="13" class="sub fade" '
        f'style="animation-delay:.1s">{escape(subtitle)}</text>'
    )


# --------------------------------------------------------------------------- #
# Cards
# --------------------------------------------------------------------------- #
def card_banner(d: dict, t: dict) -> str:
    h, n = 240, len(TAGLINES)
    slot = 4.0
    total = slot * n
    p = 100 / n
    x0 = PAD + 8
    css = f"""
  .orb1 {{ animation: drift1 12s ease-in-out infinite alternate; }}
  .orb2 {{ animation: drift2 15s ease-in-out infinite alternate; }}
  @keyframes drift1 {{ to {{ transform: translate(150px, 40px); }} }}
  @keyframes drift2 {{ to {{ transform: translate(-170px, -30px); }} }}
  @keyframes float {{ 0%, 100% {{ transform: translateY(0); opacity: .25; }} 50% {{ transform: translateY(-18px); opacity: .8; }} }}
  .dot {{ animation: float 5s ease-in-out infinite; }}
  .tag {{ opacity: 0; animation: cycle {total}s linear infinite both; }}
  @keyframes cycle {{
    0% {{ opacity: 0; }}
    {p*.02:.2f}% {{ opacity: 1; }}
    {p*.94:.2f}% {{ opacity: 1; }}
    {p*.99:.2f}% {{ opacity: 0; }}
    100% {{ opacity: 0; }}
  }}
  @keyframes blink {{ 50% {{ opacity: 0; }} }}
  .cur {{ animation-name: blink; }}
  .pill {{ fill: {t['tile']}; stroke: {t['border']}; }}
  .ring1 {{ transform-origin: 730px 116px; animation: spin 28s linear infinite; }}
  .ring2 {{ transform-origin: 730px 116px; animation: spinrev 18s linear infinite; }}
  .wave1 {{ animation: slidewave 7s linear infinite; }}
  .wave2 {{ animation: slidewave 11s linear infinite reverse; }}
"""
    tags, defs = [], []
    for i, line in enumerate(TAGLINES):
        ew = len(line) * 10.6
        delay = i * slot
        css += f"""
  @keyframes type{i} {{ 0% {{ transform: scaleX(0); }} {p*.55:.2f}% {{ transform: scaleX(1); }} 100% {{ transform: scaleX(1); }} }}
  @keyframes move{i} {{ 0% {{ transform: translateX(0); }} {p*.55:.2f}% {{ transform: translateX({ew:.0f}px); }} 100% {{ transform: translateX({ew:.0f}px); }} }}
  .ty{i} {{ transform-box: fill-box; transform-origin: 0 50%; animation: type{i} {total}s steps({len(line)}, end) {delay}s infinite both; }}
  .mv{i} {{ animation: move{i} {total}s steps({len(line)}, end) {delay}s infinite both, blink .9s steps(2) infinite; }}
"""
        defs.append(f'<clipPath id="tp{i}"><rect class="ty{i}" x="{x0}" y="168" width="{ew+10:.0f}" height="38"/></clipPath>')
        tags.append(
            f'<g class="tag" style="animation-delay:{delay}s">'
            f'<text x="{x0}" y="196" font-size="22" font-weight="500" clip-path="url(#tp{i})" style="fill:{t["sub"]}">{escape(line)}</text>'
            f'<rect class="mv{i}" x="{x0}" y="174" width="2.5" height="26" rx="1.2" fill="{t["accent"]}"/></g>'
        )
    pill_w = 34 + len(PILL) * 6.8
    dots = "".join(
        f'<circle class="dot" cx="{cx}" cy="{cy}" r="{r}" fill="{col}" style="animation-delay:{dl}s;animation-duration:{du}s"/>'
        for cx, cy, r, col, dl, du in (
            (520, 150, 3, t["accent"], 0, 5), (600, 95, 4, t["green"], 1.2, 6.5), (690, 170, 2.5, t["accent"], .6, 4.5),
            (740, 80, 3.5, t["orange"], 2, 7), (800, 140, 2.5, t["green"], 1.6, 5.5), (470, 70, 2.5, t["orange"], 2.6, 6),
        )
    )
    wave_path1 = (
        f"M0,222 Q105,204 210,222 T420,222 T630,222 T840,222 T1050,222 T1260,222 "
        f"L1260,{h} L0,{h} Z"
    )
    wave_path2 = (
        f"M0,228 Q105,238 210,228 T420,228 T630,228 T840,228 T1050,228 T1260,228 "
        f"L1260,{h} L0,{h} Z"
    )
    body = f"""
<defs>
  <radialGradient id="g1"><stop offset="0" stop-color="{t['accent']}" stop-opacity=".34"/><stop offset="1" stop-color="{t['accent']}" stop-opacity="0"/></radialGradient>
  <radialGradient id="g2"><stop offset="0" stop-color="{t['green']}" stop-opacity=".28"/><stop offset="1" stop-color="{t['green']}" stop-opacity="0"/></radialGradient>
  <clipPath id="cl"><rect width="{W}" height="{h}" rx="22"/></clipPath>
  <clipPath id="pl"><rect x="{x0}" y="34" width="{pill_w:.0f}" height="28" rx="14"/></clipPath>
  {''.join(defs)}
</defs>
<g clip-path="url(#cl)">
  <g class="orb1"><circle cx="520" cy="60" r="210" fill="url(#g1)"/></g>
  <g class="orb2"><circle cx="760" cy="200" r="190" fill="url(#g2)"/></g>
  <g class="ring1" opacity=".32">
    <circle cx="730" cy="116" r="88" fill="none" stroke="{t['accent']}" stroke-width="1.2" stroke-dasharray="6 8"/>
    <circle cx="818" cy="116" r="3.5" fill="{t['accent']}"/>
  </g>
  <g class="ring2" opacity=".36">
    <circle cx="730" cy="116" r="56" fill="none" stroke="{t['green']}" stroke-width="1.2" stroke-dasharray="4 6"/>
    <circle cx="674" cy="116" r="3" fill="{t['green']}"/>
  </g>
  <path class="wave1" d="{wave_path1}" fill="{t['accent']}" opacity=".09"/>
  <path class="wave2" d="{wave_path2}" fill="{t['green']}" opacity=".09"/>
  {dots}
</g>
<rect class="pill rise" x="{x0}" y="34" width="{pill_w:.0f}" height="28" rx="14"/>
<g clip-path="url(#pl)"><rect x="{x0}" y="34" width="56" height="28" fill="{t['accent']}" opacity=".16" style="animation:sweep 5.5s ease-in-out 1s infinite"/></g>
<circle class="rise" cx="{x0+16}" cy="48" r="4" fill="{t['green']}" style="transform-box:fill-box;transform-origin:center;animation:pulse 2.2s ease-in-out infinite"/>
<text class="rise sub" x="{x0+28}" y="52.5" font-size="12.5" font-weight="500" style="animation-delay:.1s">{escape(PILL)}</text>
<text class="rise" x="{PAD+6}" y="140" font-size="58" font-weight="700" letter-spacing="-2" style="animation-delay:.2s">{escape(d['name'])}</text>
{''.join(tags)}
"""
    return wrap(W, h, css, body, t, card=False)


def card_overview(d: dict, t: dict) -> str:
    h = 330
    tiles = [
        ("Commits", d["commits"], "last 12 months", t["accent"]),
        ("Pull requests", d["prs"], f"{fmt(d['prs_total'])} all time", t["green"]),
        ("Issues", d["issues"], f"{fmt(d['issues_total'])} all time", t["orange"]),
        ("Reviews", d["reviews"], "last 12 months", t["accent"]),
        ("Repositories", d["public_repos"], "public, original", t["green"]),
        ("Stars earned", d["stars"], f"{fmt(d['forks'])} forks", t["orange"]),
        ("Followers", d["followers"], f"{fmt(d['following'])} following", t["accent"]),
        ("Current streak", d["current_streak"], f"longest {fmt(d['longest_streak'])} days", t["green"]),
    ]
    tw, th, gap = 182, 104, 16
    defs, out = [], [heading("GitHub at a glance", f"@{USERNAME}  ·  updated {d['updated']}")]
    for i, (label, val, note, color) in enumerate(tiles):
        r, c = divmod(i, 4)
        x, y = PAD + c * (tw + gap), 92 + r * (th + gap)
        defs.append(f'<clipPath id="tc{i}"><rect x="{x}" y="{y}" width="{tw}" height="{th}" rx="16"/></clipPath>')
        out.append(
            f'<g class="rise" style="animation-delay:{.15+i*.07:.2f}s">'
            f'<rect x="{x}" y="{y}" width="{tw}" height="{th}" rx="16" fill="{t["tile"]}"/>'
            f'<g clip-path="url(#tc{i})"><rect x="{x}" y="{y}" width="52" height="{th}" fill="{color}" opacity=".15" '
            f'style="animation:sweep 6s ease-in-out {1+i*.45:.2f}s infinite"/>'
            f'<rect x="{x}" y="{y+th-3}" width="{tw}" height="3" fill="{color}" opacity=".55" '
            f'style="transform-box:fill-box;transform-origin:0 50%;animation:loopgrowx 9s cubic-bezier(.2,.8,.2,1) {.2+i*.08:.2f}s infinite both"/></g>'
            f'<circle cx="{x+20}" cy="{y+24}" r="4" fill="{color}" '
            f'style="transform-box:fill-box;transform-origin:center;animation:pulse 2.4s ease-in-out {i*.3:.1f}s infinite"/>'
            f'<text x="{x+32}" y="{y+28}" font-size="12.5" font-weight="500" class="sub">{escape(label)}</text>'
            f'<text x="{x+18}" y="{y+68}" font-size="36" font-weight="600" letter-spacing="-1" '
            f'style="animation:bob 4s ease-in-out {i*.25:.2f}s infinite">{fmt(val)}</text>'
            f'<text x="{x+18}" y="{y+90}" font-size="12" class="sub">{escape(note)}</text></g>'
        )
    return wrap(W, h, "", f"<defs>{''.join(defs)}</defs>" + "\n".join(out), t)


def card_heatmap(d: dict, t: dict) -> str:
    cell, gap = 11, 3
    step = cell + gap
    weeks = d["weeks"]
    x0, y0 = PAD + 28, 112
    h = y0 + 7 * step + 62
    counts = [c for w in weeks for _, c, _ in w]
    mx = max(counts) if counts else 1

    def level(c: int) -> int:
        if c <= 0:
            return 0
        q = c / mx
        return 1 if q <= .25 else 2 if q <= .5 else 3 if q <= .75 else 4

    out = [heading(
        f"{fmt(d['contributions'])} contributions in the last year",
        f"Current streak {d['current_streak']} day{'s' if d['current_streak'] != 1 else ''}  ·  longest {d['longest_streak']} day{'s' if d['longest_streak'] != 1 else ''}",
    )]
    last_label_x = -99
    prev_month = None
    for wi, wk in enumerate(weeks):
        x = x0 + wi * step
        month = wk[0][0][5:7]
        if month != prev_month:
            if x - last_label_x >= 40:
                name = datetime.strptime(wk[0][0], "%Y-%m-%d").strftime("%b")
                out.append(f'<text x="{x}" y="{y0-10}" font-size="11" class="sub fade">{name}</text>')
                last_label_x = x
            prev_month = month
        for ds, c, wd in wk:
            lv = level(c)
            tip = f"{c} contribution{'s' if c != 1 else ''} on {ds}"
            out.append(
                f'<rect x="{x}" y="{y0 + wd*step}" width="{cell}" height="{cell}" rx="3" fill="{t["heat"][lv]}" '
                f'style="transform-box:fill-box;transform-origin:center;'
                f'animation:fade .5s ease {.2 + wi*.018:.3f}s both, wave 6s ease-in-out {1.5 + wi*.07 + wd*.015:.3f}s infinite">'
                f"<title>{tip}</title></rect>"
            )
    for wd, lab in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
        out.append(f'<text x="{PAD}" y="{y0 + wd*step + 9.5}" font-size="10.5" class="sub">{lab}</text>')
    ly = y0 + 7 * step + 28
    lx = W - PAD - (5 * step + 70)
    out.append(f'<text x="{lx}" y="{ly+9}" font-size="11" class="sub">Less</text>')
    for i in range(5):
        out.append(f'<rect x="{lx+34+i*step}" y="{ly}" width="{cell}" height="{cell}" rx="3" fill="{t["heat"][i]}"/>')
    out.append(f'<text x="{lx+34+5*step+4}" y="{ly+9}" font-size="11" class="sub">More</text>')
    return wrap(W, h, "", "\n".join(out), t)


def card_monthly(d: dict, t: dict) -> str:
    months = d["months"]
    h = 470
    cx0, cw = PAD, W - 2 * PAD
    n = len(months)
    slot = cw / n
    bw = 26
    out = [heading("Monthly activity", "Commits, pull requests and issues over the last 12 months")]

    # --- commits bars
    top, bottom = 116, 270
    ch = bottom - top
    mx = max([m["commits"] for m in months] + [1])
    out.append(f'<text x="{cx0}" y="96" font-size="12" font-weight="600" fill="{t["accent"]}" style="fill:{t["accent"]}">Commits</text>')
    for g in range(4):
        y = top + ch * g / 3
        out.append(f'<line x1="{cx0}" x2="{cx0+cw}" y1="{y:.1f}" y2="{y:.1f}" stroke="{t["border"]}" stroke-width=".6" stroke-dasharray="2 4"/>')
    for i, m in enumerate(months):
        bh = max(3, ch * m["commits"] / mx)
        x = cx0 + i * slot + (slot - bw) / 2
        y = bottom - bh
        out.append(
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{bw}" height="{bh:.1f}" rx="7" fill="{t["accent"]}" '
            f'style="transform-box:fill-box;transform-origin:50% 100%;animation:loopgrow 9s cubic-bezier(.2,.8,.2,1) {.2+i*.06:.2f}s infinite both">'
            f'<title>{m["commits"]} commits in {m["label"]}</title></rect>'
            f'<text x="{x+bw/2:.1f}" y="{y-7:.1f}" font-size="11" font-weight="500" text-anchor="middle" '
            f'style="animation:looppop 9s ease {.3+i*.06:.2f}s infinite both">{m["commits"]}</text>'
            f'<text x="{x+bw/2:.1f}" y="{bottom+18}" font-size="11" class="sub" text-anchor="middle">{m["label"]}</text>'
        )

    # --- PR / issue lines
    ltop, lbot = 328, 420
    lh = lbot - ltop
    lmx = max([max(m["prs"], m["issues"]) for m in months] + [1])
    out.append(f'<text x="{cx0}" y="316" font-size="12" font-weight="600" style="fill:{t["green"]}">Pull requests</text>')
    out.append(f'<text x="{cx0+100}" y="316" font-size="12" font-weight="600" style="fill:{t["orange"]}">Issues</text>')
    out.append(f'<line x1="{cx0}" x2="{cx0+cw}" y1="{lbot}" y2="{lbot}" stroke="{t["border"]}" stroke-width=".8"/>')
    for key, color, delay in (("prs", t["green"], .5), ("issues", t["orange"], .8)):
        pts = [
            (cx0 + i * slot + slot / 2, lbot - lh * m[key] / lmx) for i, m in enumerate(months)
        ]
        path = "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in pts)
        out.append(
            f'<path d="{path}" fill="none" stroke="{color}" stroke-width="2.5" stroke-linecap="round" '
            f'stroke-linejoin="round" pathLength="1" stroke-dasharray="1" '
            f'style="animation:loopdraw 9s ease {delay}s infinite both"/>'
        )
        for (x, y), m in zip(pts, months):
            out.append(
                f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.6" fill="{t["bg"]}" stroke="{color}" '
                f'stroke-width="2" style="animation:loopfade 9s ease {delay+.4}s infinite both"><title>{m[key]} in {m["label"]}</title></circle>'
            )
    for i, m in enumerate(months):
        out.append(f'<text x="{cx0 + i*slot + slot/2:.1f}" y="{lbot+18}" font-size="11" class="sub" text-anchor="middle">{m["label"]}</text>')
    return wrap(W, h, "", "\n".join(out), t)


def card_languages(d: dict, t: dict) -> str:
    langs = d["languages"][:6] or [("-", "#8e8e93", 1)]
    total = sum(s for _, _, s in d["languages"]) or 1
    rest = total - sum(s for _, _, s in langs)
    if rest > 0:
        langs = langs + [("Other", "#8e8e93", rest)]
    h = 128 + ((len(langs) + 1) // 2) * 30 + 30
    bar_y, bar_h, bar_w = 92, 12, W - 2 * PAD
    out = [heading("Languages", "Share of code across public repositories"),
           f'<defs><clipPath id="lb"><rect x="{PAD}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="6"/></clipPath></defs>',
           f'<rect x="{PAD}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="6" fill="{t["tile"]}"/>',
           '<g clip-path="url(#lb)">']
    x = PAD
    for i, (name, color, size) in enumerate(langs):
        w = bar_w * size / total
        out.append(
            f'<rect x="{x:.1f}" y="{bar_y}" width="{max(w-2,1):.1f}" height="{bar_h}" fill="{color}" '
            f'style="transform-box:fill-box;transform-origin:0 50%;animation:loopgrowx 9s cubic-bezier(.2,.8,.2,1) {.15+i*.1:.2f}s infinite both"/>'
        )
        x += w
    out.append(
        f'<rect x="{PAD}" y="{bar_y}" width="90" height="{bar_h}" fill="#ffffff" opacity=".28" '
        f'style="animation:sweepwide 5.5s ease-in-out 1.4s infinite"/>'
    )
    out.append("</g>")
    for i, (name, color, size) in enumerate(langs):
        r, c = divmod(i, 2)
        lx, ly = PAD + c * (bar_w // 2), 140 + r * 30
        out.append(
            f'<g style="animation:looppop 9s ease {.4+i*.08:.2f}s infinite both">'
            f'<circle cx="{lx+6}" cy="{ly}" r="5.5" fill="{color}" style="transform-box:fill-box;transform-origin:center;animation:pulse 3s ease-in-out {i*.4:.1f}s infinite"/>'
            f'<text x="{lx+20}" y="{ly+4.5}" font-size="14" font-weight="500">{escape(name)}</text>'
            f'<text x="{lx+bar_w//2-24}" y="{ly+4.5}" font-size="13" class="sub" text-anchor="end">{100*size/total:.1f}%</text></g>'
        )
    return wrap(W, h, "", "\n".join(out), t)


def card_repos(d: dict, t: dict) -> str:
    repos = d["top_repos"]
    row = 58
    h = 96 + len(repos) * row + 14
    defs, out = [], [heading("Top repositories", "Most starred, original work")]
    for i, r in enumerate(repos):
        y = 96 + i * row
        defs.append(f'<clipPath id="rc{i}"><rect x="{PAD}" y="{y}" width="{W-2*PAD}" height="{row-10}" rx="14"/></clipPath>')
        out.append(
            f'<g style="animation:looppop 9s ease {.15+i*.1:.2f}s infinite both">'
            f'<rect x="{PAD}" y="{y}" width="{W-2*PAD}" height="{row-10}" rx="14" fill="{t["tile"]}"/>'
            f'<g clip-path="url(#rc{i})"><rect x="{PAD}" y="{y}" width="84" height="{row-10}" fill="{t["accent"]}" opacity=".10" '
            f'style="animation:sweepwide 6.5s ease-in-out {1.0+i*.45:.2f}s infinite"/></g>'
            f'<text x="{PAD+18}" y="{y+21}" font-size="14.5" font-weight="600" style="fill:{t["accent"]}">{escape(r["name"])}</text>'
            f'<text x="{PAD+18}" y="{y+38}" font-size="12" class="sub">{escape(short(r["desc"] or "No description yet", 72))}</text>'
            f'<circle cx="{W-PAD-206}" cy="{y+(row-10)/2}" r="5" fill="{r["color"]}" '
            f'style="transform-box:fill-box;transform-origin:center;animation:pulse 3s ease-in-out {i*.35:.2f}s infinite"/>'
            f'<text x="{W-PAD-195}" y="{y+(row-10)/2+4.5}" font-size="12.5" class="sub">{escape(r["lang"] or "—")}</text>'
            f'<text x="{W-PAD-82}" y="{y+(row-10)/2+4.5}" font-size="12.5" class="sub" style="animation:twinkle 2.6s ease-in-out {i*.35:.2f}s infinite">★ {r["stars"]}</text>'
            f'<text x="{W-PAD-40}" y="{y+(row-10)/2+4.5}" font-size="12.5" class="sub">⑂ {r["forks"]}</text></g>'
        )
    return wrap(W, h, "", f"<defs>{''.join(defs)}</defs>" + "\n".join(out), t)


def card_stack(d: dict, t: dict) -> str:
    bw, bh, gap = 380, 122, 16
    h = 92 + 2 * bh + gap + 24
    defs, out = [], [heading("Tech stack", "Languages, frameworks, databases and tools")]
    item_idx = 0
    for i, (cat, cat_color, items) in enumerate(STACK):
        r, c = divmod(i, 2)
        bx, by = PAD + c * (bw + gap), 92 + r * (bh + gap)
        defs.append(f'<clipPath id="sc{i}"><rect x="{bx}" y="{by}" width="{bw}" height="{bh}" rx="16"/></clipPath>')
        out.append(
            f'<g class="rise" style="animation-delay:{.12+i*.08:.2f}s">'
            f'<rect x="{bx}" y="{by}" width="{bw}" height="{bh}" rx="16" fill="{t["tile"]}"/>'
            f'<g clip-path="url(#sc{i})"><rect x="{bx}" y="{by}" width="52" height="{bh}" fill="{cat_color}" opacity=".10" '
            f'style="animation:sweep 7s ease-in-out {1.2+i*.5:.2f}s infinite"/></g>'
            f'<circle cx="{bx+20}" cy="{by+24}" r="4" fill="{cat_color}" '
            f'style="transform-box:fill-box;transform-origin:center;animation:pulse 2.6s ease-in-out {i*.35:.2f}s infinite"/>'
            f'<text x="{bx+32}" y="{by+28.5}" font-size="13" font-weight="600" class="sub">{escape(cat)}</text>'
        )
        px, py = bx + 18, by + 44
        max_x = bx + bw - 18
        for name, color in items:
            pw = round(28 + len(name) * 7.2)
            if px + pw > max_x:
                px = bx + 18
                py += 34
            out.append(
                f'<g style="animation:looppop 9s ease {.2+item_idx*.05:.2f}s infinite both">'
                f'<rect x="{px}" y="{py}" width="{pw}" height="26" rx="13" fill="{t["bg"]}" stroke="{t["border"]}"/>'
                f'<circle cx="{px+13}" cy="{py+13}" r="4" fill="{color}" '
                f'style="transform-box:fill-box;transform-origin:center;animation:pulse 3s ease-in-out {item_idx*.2:.2f}s infinite"/>'
                f'<text x="{px+23}" y="{py+17.2}" font-size="12" font-weight="500">{escape(name)}</text></g>'
            )
            px += pw + 8
            item_idx += 1
        out.append("</g>")
    return wrap(W, h, "", f"<defs>{''.join(defs)}</defs>" + "\n".join(out), t)


def card_footer(d: dict, t: dict) -> str:
    h = 96
    quote = "The best way to learn is to build something, break it, and understand why."
    w1 = f"M0,74 Q105,56 210,74 T420,74 T630,74 T840,74 T1050,74 T1260,74 L1260,{h} L0,{h} Z"
    w2 = f"M0,80 Q105,90 210,80 T420,80 T630,80 T840,80 T1050,80 T1260,80 L1260,{h} L0,{h} Z"
    eq = "".join(
        f'<rect x="{34+i*7}" y="30" width="3.5" height="18" rx="1.75" fill="{col}" opacity=".75" '
        f'style="transform-box:fill-box;transform-origin:50% 100%;animation:barsway {1.1+(i%3)*.25:.2f}s ease-in-out {i*.12:.2f}s infinite"/>'
        for i, col in enumerate((t["accent"], t["green"], t["orange"], t["accent"], t["green"]))
    )
    eq_r = "".join(
        f'<rect x="{W-68+i*7}" y="30" width="3.5" height="18" rx="1.75" fill="{col}" opacity=".75" '
        f'style="transform-box:fill-box;transform-origin:50% 100%;animation:barsway {1.1+((4-i)%3)*.25:.2f}s ease-in-out {i*.14:.2f}s infinite"/>'
        for i, col in enumerate((t["green"], t["accent"], t["orange"], t["green"], t["accent"]))
    )
    css = """
  .fw1 { animation: slidewave 8s linear infinite; }
  .fw2 { animation: slidewave 12s linear infinite reverse; }
"""
    body = f"""
<defs><clipPath id="fc"><rect width="{W}" height="{h}" rx="22"/></clipPath></defs>
<g clip-path="url(#fc)">
  <path class="fw1" d="{w1}" fill="{t['accent']}" opacity=".11"/>
  <path class="fw2" d="{w2}" fill="{t['green']}" opacity=".11"/>
  {eq}
  {eq_r}
</g>
<text x="{W//2}" y="44" font-size="13.5" font-style="italic" font-weight="500" text-anchor="middle" class="sub fade">{escape(quote)}</text>
"""
    return wrap(W, h, css, body, t)


CARDS = {
    "banner": card_banner,
    "stack": card_stack,
    "overview": card_overview,
    "heatmap": card_heatmap,
    "monthly": card_monthly,
    "languages": card_languages,
    "repos": card_repos,
    "footer": card_footer,
}


# --------------------------------------------------------------------------- #
def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--demo", action="store_true", help="use fake data (no token needed)")
    ap.add_argument("--out", type=Path, default=OUT_DIR, help="output directory")
    args = ap.parse_args()

    if args.demo:
        data = fake_data()
    else:
        token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
        if not token:
            print("Set GITHUB_TOKEN (or use --demo).", file=sys.stderr)
            return 1
        data = fetch_live(token)

    args.out.mkdir(parents=True, exist_ok=True)
    for theme_name, theme in THEMES.items():
        for card_name, fn in CARDS.items():
            path = args.out / f"{card_name}-{theme_name}.svg"
            path.write_text(fn(data, theme), encoding="utf-8")
    print(f"Wrote {len(CARDS) * len(THEMES)} SVGs to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
