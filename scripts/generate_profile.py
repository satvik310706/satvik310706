#!/usr/bin/env python3
"""
Satvik GitHub Profile Generator (100% Python Standard Library)
-------------------------------------------------------------
Fetches live GitHub repository & contribution data (GraphQL when authenticated,
REST + public calendar + local snapshot fallback), merges with projects.config.json,
generates a personal profile banner, categorized skills map, exploration notes,
timeline and clickable project cards for Dark and Light GitHub themes, updates
README.md, and writes the data used by the interactive GitHub Pages portfolio.
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import math
import os
import pathlib
import re
import textwrap
import urllib.error
import urllib.request
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "projects.config.json"
ASSETS_DIR = ROOT / "assets"
CARDS_DIR = ASSETS_DIR / "cards"
DOCS_DIR = ROOT / "docs"
DATA_DIR = ROOT / "data"
SNAPSHOT_PATH = DATA_DIR / "github_snapshot.json"
README_PATH = ROOT / "README.md"

THEMES: dict[str, dict[str, str]] = {
    "dark": {
        "bg1": "#050814",
        "bg2": "#0b1224",
        "bg3": "#090d1a",
        "card": "#0f172a",
        "card2": "#131c31",
        "border": "#1e293b",
        "borderGlow": "#38bdf8",
        "grid": "#1e293b",
        "text": "#f8fafc",
        "subtext": "#94a3b8",
        "muted": "#64748b",
        "cyan": "#38bdf8",
        "teal": "#2dd4bf",
        "violet": "#a855f7",
        "indigo": "#818cf8",
        "emerald": "#22c55e",
        "amber": "#f59e0b",
        "orange": "#f97316",
        "rose": "#f43f5e",
        "pillBg": "#162036",
        "pillText": "#e2e8f0",
        "void": "#010205",
    },
    "light": {
        "bg1": "#f8fafc",
        "bg2": "#eef2ff",
        "bg3": "#f1f5f9",
        "card": "#ffffff",
        "card2": "#f8fafc",
        "border": "#cbd5e1",
        "borderGlow": "#0284c7",
        "grid": "#cbd5e1",
        "text": "#0f172a",
        "subtext": "#475569",
        "muted": "#64748b",
        "cyan": "#0284c7",
        "teal": "#0d9488",
        "violet": "#7c3aed",
        "indigo": "#4f46e5",
        "emerald": "#16a34a",
        "amber": "#d97706",
        "orange": "#ea580c",
        "rose": "#e11d48",
        "pillBg": "#e2e8f0",
        "pillText": "#1e293b",
        "void": "#070912",
    },
}

# Distinct high-contrast colors: TypeScript (Cyan-Blue) vs Python (Emerald-Green) vs JavaScript (Yellow)
LANG_COLORS: dict[str, str] = {
    "TypeScript": "#38bdf8",
    "Python": "#22c55e",
    "JavaScript": "#facc15",
    "CSS": "#a855f7",
    "HTML": "#f43f5e",
    "Java": "#f97316",
    "Dart": "#2dd4bf",
    "C++": "#ec4899",
    "Dockerfile": "#06b6d4",
    "Shell": "#84cc16",
    "Jupyter Notebook": "#fb923c",
    "SCSS": "#f472b6",
}


def esc(val: Any) -> str:
    return html.escape(str(val or ""), quote=True)


def http_json(url: str, headers: dict[str, str] | None = None, payload: dict | None = None) -> Any:
    hdrs = {"User-Agent": "satvik310706-profile-engine", "Accept": "application/vnd.github+json"}
    if headers:
        hdrs.update(headers)
    data_bytes = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data_bytes, headers=hdrs, method="POST" if payload else "GET")
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_public_daily_calendar(username: str) -> list[dict[str, Any]]:
    try:
        req = urllib.request.Request(
            f"https://github.com/users/{username}/contributions",
            headers={"User-Agent": "satvik310706-profile-engine"},
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            page_html = resp.read().decode("utf-8", errors="ignore")
        cells = re.findall(
            r'data-date="(\d{4}-\d{2}-\d{2})"\s+id="(contribution-day-component-(\d+)-(\d+))"\s+data-level="(\d)"',
            page_html,
        )
        tips = dict(re.findall(r'for="(contribution-day-component-[^"]+)"[^>]*>(\d+|No) contributions?', page_html))
        days = []
        for date_str, cid, weekday, week_idx, lvl in cells:
            raw_c = tips.get(cid, "0")
            cnt = 0 if raw_c == "No" else int(raw_c)
            days.append({
                "date": date_str,
                "week": int(week_idx),
                "day": int(weekday),
                "level": int(lvl),
                "count": cnt,
            })
        return sorted(days, key=lambda d: (d["week"], d["day"]))
    except Exception as exc:
        print(f"[warn] public daily calendar fetch failed: {exc}")
        return []


def fetch_github_graphql(username: str, token: str) -> dict[str, Any] | None:
    query = """
    query($login: String!) {
      user(login: $login) {
        login
        name
        followers { totalCount }
        repositories(first: 100, ownerAffiliations: OWNER, orderBy: {field: PUSHED_AT, direction: DESC}) {
          totalCount
          nodes {
            name
            description
            url
            homepageUrl
            isFork
            isPrivate
            stargazerCount
            forkCount
            createdAt
            pushedAt
            primaryLanguage { name color }
            repositoryTopics(first: 10) { nodes { topic { name } } }
            languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
              edges {
                size
                node { name color }
              }
            }
          }
        }
        contributionsCollection {
          contributionCalendar {
            totalContributions
            weeks {
              contributionDays {
                contributionCount
                contributionLevel
                weekday
                date
              }
            }
          }
        }
      }
    }
    """
    lvl_map = {
        "NONE": 0,
        "FIRST_QUARTILE": 1,
        "SECOND_QUARTILE": 2,
        "THIRD_QUARTILE": 3,
        "FOURTH_QUARTILE": 4,
    }
    try:
        res = http_json(
            "https://api.github.com/graphql",
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            payload={"query": query, "variables": {"login": username}},
        )
        user = (res.get("data") or {}).get("user")
        if not user:
            return None
        repos_raw = user["repositories"]["nodes"]
        repos = []
        for r in repos_raw:
            langs = {edge["node"]["name"]: edge["size"] for edge in (r.get("languages") or {}).get("edges", [])}
            topics = [t["topic"]["name"] for t in (r.get("repositoryTopics") or {}).get("nodes", [])]
            repos.append({
                "name": r["name"],
                "description": r.get("description") or "",
                "url": r["url"],
                "homepage": r.get("homepageUrl") or "",
                "fork": bool(r.get("isFork")),
                "private": bool(r.get("isPrivate")),
                "stars": int(r.get("stargazerCount") or 0),
                "forks": int(r.get("forkCount") or 0),
                "created_at": r.get("createdAt") or "",
                "pushed_at": r.get("pushedAt") or "",
                "primary_lang": (r.get("primaryLanguage") or {}).get("name") or "",
                "languages": langs,
                "topics": topics,
            })
        cal = user["contributionsCollection"]["contributionCalendar"]
        weeks = []
        daily = []
        for w_idx, w in enumerate(cal["weeks"]):
            w_sum = 0
            for d in w["contributionDays"]:
                cnt = int(d["contributionCount"])
                w_sum += cnt
                daily.append({
                    "date": d["date"],
                    "week": w_idx,
                    "day": int(d.get("weekday") or 0),
                    "level": lvl_map.get(d.get("contributionLevel", "NONE"), 0 if cnt == 0 else min(4, 1 + cnt // 4)),
                    "count": cnt,
                })
            weeks.append(w_sum)
        return {
            "source": "graphql",
            "fetched_at": dt.datetime.now(dt.timezone.utc).isoformat(),
            "total_repos": int(user["repositories"]["totalCount"]),
            "total_contributions": int(cal["totalContributions"]),
            "weekly_commits": weeks[-52:] if weeks else [],
            "daily_contributions": daily,
            "repos": repos,
        }
    except Exception as exc:
        print(f"[warn] GraphQL fetch failed: {exc}")
        return None


def fetch_github_rest(username: str, token: str | None) -> dict[str, Any] | None:
    hdrs = {"Authorization": f"Bearer {token}"} if token else {}
    try:
        user = http_json(f"https://api.github.com/users/{username}", headers=hdrs)
        repos_raw = http_json(f"https://api.github.com/users/{username}/repos?per_page=100&sort=pushed", headers=hdrs)
        repos = []
        for r in repos_raw:
            langs = {}
            if token and not r.get("fork") and r.get("name") != "cpython":
                try:
                    langs = http_json(f"https://api.github.com/repos/{username}/{r['name']}/languages", headers=hdrs)
                except Exception:
                    langs = {}
            elif r.get("language") and r.get("size"):
                langs = {r["language"]: int(r["size"]) * 100}
            repos.append({
                "name": r["name"],
                "description": r.get("description") or "",
                "url": r.get("html_url") or f"https://github.com/{username}/{r['name']}",
                "homepage": r.get("homepage") or "",
                "fork": bool(r.get("fork")),
                "private": bool(r.get("private")),
                "stars": int(r.get("stargazers_count") or 0),
                "forks": int(r.get("forks_count") or 0),
                "created_at": r.get("created_at") or "",
                "pushed_at": r.get("pushed_at") or "",
                "primary_lang": r.get("language") or "",
                "languages": langs,
                "topics": r.get("topics") or [],
            })
        daily = fetch_public_daily_calendar(username)
        total_contrib = sum(d["count"] for d in daily) if daily else 381
        weeks_map: dict[int, int] = {}
        for d in daily:
            weeks_map[d["week"]] = weeks_map.get(d["week"], 0) + d["count"]
        weekly = [weeks_map[k] for k in sorted(weeks_map)] if weeks_map else []
        return {
            "source": "rest",
            "fetched_at": dt.datetime.now(dt.timezone.utc).isoformat(),
            "total_repos": max(int(user.get("public_repos") or len(repos)), len(repos)),
            "total_contributions": total_contrib,
            "weekly_commits": weekly,
            "daily_contributions": daily,
            "repos": repos,
        }
    except Exception as exc:
        print(f"[warn] REST fetch failed: {exc}")
        return None


def load_github_data(username: str, offline: bool = False) -> dict[str, Any]:
    token = os.getenv("GH_METRICS_TOKEN") or os.getenv("GITHUB_TOKEN") or os.getenv("GH_TOKEN")
    if not offline:
        if token:
            gql = fetch_github_graphql(username, token)
            if gql:
                DATA_DIR.mkdir(parents=True, exist_ok=True)
                SNAPSHOT_PATH.write_text(json.dumps(gql, indent=2), encoding="utf-8")
                return gql
        rest = fetch_github_rest(username, token)
        if rest:
            if SNAPSHOT_PATH.exists():
                old = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
                old_map = {r["name"]: r for r in old.get("repos", [])}
                for r in rest["repos"]:
                    if not token and r["name"] in old_map and old_map[r["name"]].get("languages"):
                        r["languages"] = old_map[r["name"]]["languages"]
                if old.get("total_repos", 0) > rest["total_repos"]:
                    rest["total_repos"] = old["total_repos"]
                if not rest.get("daily_contributions") and old.get("daily_contributions"):
                    rest["daily_contributions"] = old["daily_contributions"]
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            SNAPSHOT_PATH.write_text(json.dumps(rest, indent=2), encoding="utf-8")
            return rest

    if SNAPSHOT_PATH.exists():
        snap = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
        if not snap.get("daily_contributions") and not offline:
            daily = fetch_public_daily_calendar(username)
            if daily:
                snap["daily_contributions"] = daily
                SNAPSHOT_PATH.write_text(json.dumps(snap, indent=2), encoding="utf-8")
        return snap
    raise RuntimeError("No GitHub data available and no local snapshot found.")


# ---------------------------------------------------------------------------
# Hero: Gargantua Orange-Lit Black Hole Consuming Technologies
# ---------------------------------------------------------------------------
def build_blackhole_elements(cx: float, cy: float, t: dict[str, str]) -> str:
    # Spiraling tech nodes pulled inward from r=178 -> r=42 into the orange event horizon
    tech_stream = [
        ("TypeScript", "#38bdf8", 0.0, 12.0),
        ("Python", "#22c55e", 1.5, 12.5),
        ("JavaScript", "#facc15", 3.0, 11.8),
        ("LangGraph", "#fb923c", 4.5, 13.0),
        ("Angular", "#f43f5e", 6.0, 12.2),
        ("FastAPI", "#2dd4bf", 7.5, 12.8),
        ("DSPy", "#a855f7", 9.0, 12.4),
        ("Next.js", "#fbbf24", 10.5, 11.9),
        ("Docker", "#38bdf8", 2.2, 13.4),
        ("AWS", "#f97316", 5.2, 13.1),
    ]

    spiral_nodes = []
    for label, col, begin_offset, dur in tech_stream:
        steps = 28
        pts = []
        scales = []
        ops = []
        start_ang = (begin_offset * 1.1)
        for i in range(steps + 1):
            u = i / steps
            r = 178.0 * (1.0 - 0.77 * (u ** 0.85))
            ang = start_ang + u * 2.35 * math.pi * 2.0
            sx = math.cos(ang) * r
            sy = math.sin(ang) * r * 0.56  # tilted perspective spiral
            pts.append(f"{sx:.1f},{sy:.1f}")
            sc = max(0.22, 1.0 - 0.78 * (u ** 1.3))
            scales.append(f"{sc:.2f}")
            op = min(1.0, u * 5.0) * (1.0 - max(0.0, (u - 0.74) / 0.26))
            ops.append(f"{op:.2f}")
        path_d = "M " + " L ".join(pts)
        pw = max(56, len(label) * 6.2 + 14)
        key_times = ";".join(f"{k/steps:.3f}" for k in range(steps + 1))

        spiral_nodes.append(f'''
      <g opacity="0">
        <animateMotion dur="{dur}s" begin="-{begin_offset:.1f}s" repeatCount="indefinite" path="{path_d}"/>
        <animate attributeName="opacity" values="{";".join(ops)}" keyTimes="{key_times}" dur="{dur}s" begin="-{begin_offset:.1f}s" repeatCount="indefinite"/>
        <g>
          <animateTransform attributeName="transform" type="scale" values="{";".join(scales)}" keyTimes="{key_times}" dur="{dur}s" begin="-{begin_offset:.1f}s" repeatCount="indefinite"/>
          <rect x="{-pw/2:.1f}" y="-10" width="{pw:.1f}" height="20" rx="10" fill="{t['card']}" stroke="{col}" stroke-width="1.2"/>
          <circle cx="{-pw/2 + 8:.1f}" cy="0" r="2.5" fill="{col}"/>
          <text x="4" y="3.5" text-anchor="middle" class="mono" font-size="9.5" font-weight="700" fill="{t['text']}">{esc(label)}</text>
        </g>
      </g>''')

    return f'''
  <!-- Black Hole Ambient Orange Lensing Halo -->
  <circle cx="{cx}" cy="{cy}" r="195" fill="url(#bhOuterGlow)"/>

  <g transform="translate({cx} {cy})">
    <!-- Back Upper Gravitational Lensing Arc (light bent above black hole) -->
    <path d="M -98 2 A 98 86 0 0 1 98 2" fill="none" stroke="url(#orangeRing)" stroke-width="11" stroke-linecap="round" opacity="0.82" filter="url(#orangeBlur)">
      <animate attributeName="stroke-width" values="9.5;13;9.5" dur="5s" repeatCount="indefinite"/>
    </path>
    <path d="M -78 2 A 78 68 0 0 1 78 2" fill="none" stroke="#ffedd5" stroke-width="2.6" opacity="0.72"/>

    <!-- Back Half of Swirling Accretion Disk -->
    <g transform="rotate(-14)">
      <ellipse cx="0" cy="0" rx="172" ry="44" fill="none" stroke="#ea580c" stroke-width="14" stroke-opacity="0.32" filter="url(#orangeBlur)"/>
      <ellipse cx="0" cy="0" rx="150" ry="37" fill="none" stroke="#f97316" stroke-width="6" stroke-dasharray="28 14 12 10" opacity="0.85">
        <animate attributeName="stroke-dashoffset" from="0" to="-256" dur="8s" repeatCount="indefinite"/>
      </ellipse>
      <ellipse cx="0" cy="0" rx="122" ry="29" fill="none" stroke="#fbbf24" stroke-width="3.5" stroke-dasharray="18 10" opacity="0.9">
        <animate attributeName="stroke-dashoffset" from="0" to="-224" dur="5.5s" repeatCount="indefinite"/>
      </ellipse>
    </g>

    <!-- Lower Gravitational Lens Halo -->
    <path d="M -84 4 A 84 62 0 0 0 84 4" fill="none" stroke="#f97316" stroke-width="6" opacity="0.55" filter="url(#orangeBlur)"/>

    <!-- Event Horizon (Pure Void Core + Blazing Photon Ring) -->
    <circle cx="0" cy="0" r="49" fill="none" stroke="#ffedd5" stroke-width="3.2" filter="url(#orangeBlur)" opacity="0.95">
      <animate attributeName="r" values="48;51;48" dur="4s" repeatCount="indefinite"/>
    </circle>
    <circle cx="0" cy="0" r="46" fill="{t['void']}" stroke="#fb923c" stroke-width="1.8"/>

    <!-- Front Foreground Accretion Disk Arc (wraps across lower front of Event Horizon) -->
    <g transform="rotate(-14)">
      <path d="M -166 0 A 166 42 0 0 0 166 0" fill="none" stroke="#f97316" stroke-width="8" stroke-linecap="round" opacity="0.88" filter="url(#orangeBlur)"/>
      <path d="M -142 0 A 142 34 0 0 0 142 0" fill="none" stroke="#fed7aa" stroke-width="2.8" stroke-dasharray="40 16" opacity="0.92">
        <animate attributeName="stroke-dashoffset" from="0" to="-224" dur="6s" repeatCount="indefinite"/>
      </path>
    </g>

    <!-- Consumed Technologies Spiraling into Event Horizon -->
    {''.join(spiral_nodes)}
  </g>'''


def build_legacy_blackhole_hero_svg(t: dict[str, str], profile: dict[str, Any], metrics: dict[str, Any]) -> str:
    blackhole = build_blackhole_elements(972, 195, t)
    particles = []
    rng_points = [
        (760, 52, 2.0, 22), (815, 338, 1.8, 28), (1140, 68, 2.2, 25), (1152, 315, 1.9, 31),
        (680, 48, 1.6, 26), (725, 342, 2.0, 20), (885, 42, 1.5, 33), (1070, 348, 2.1, 24),
    ]
    for idx, (px, py, pr, pdur) in enumerate(rng_points):
        dx = 10 if idx % 2 == 0 else -12
        dy = -9 if idx % 3 == 0 else 10
        col = t["orange"] if idx % 2 == 0 else t["amber"]
        particles.append(
            f'<circle cx="{px}" cy="{py}" r="{pr}" fill="{col}" opacity="0.55">'
            f'<animate attributeName="cx" values="{px};{px+dx};{px}" dur="{pdur}s" repeatCount="indefinite"/>'
            f'<animate attributeName="cy" values="{py};{py+dy};{py}" dur="{pdur+3}s" repeatCount="indefinite"/>'
            f'<animate attributeName="opacity" values="0.2;0.85;0.2" dur="{pdur//2}s" repeatCount="indefinite"/>'
            f"</circle>"
        )

    total_repos = metrics["total_repos"]
    total_commits = metrics["total_contributions"]
    flagships_count = metrics["flagship_count"]

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 390" width="100%" height="100%">
  <defs>
    <linearGradient id="bgGrad" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="{t['bg1']}"/>
      <stop offset="55%" stop-color="{t['bg2']}"/>
      <stop offset="100%" stop-color="{t['bg3']}"/>
    </linearGradient>
    <linearGradient id="titleGrad" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{t['cyan']}"/>
      <stop offset="52%" stop-color="{t['orange']}"/>
      <stop offset="100%" stop-color="{t['amber']}"/>
    </linearGradient>
    <linearGradient id="orangeRing" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#ea580c"/>
      <stop offset="50%" stop-color="#ffedd5"/>
      <stop offset="100%" stop-color="#f97316"/>
    </linearGradient>
    <radialGradient id="bhOuterGlow" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="#000000" stop-opacity="0.9"/>
      <stop offset="28%" stop-color="#f97316" stop-opacity="0.48"/>
      <stop offset="55%" stop-color="#ea580c" stop-opacity="0.18"/>
      <stop offset="100%" stop-color="{t['bg1']}" stop-opacity="0"/>
    </radialGradient>
    <filter id="orangeBlur" x="-30%" y="-30%" width="160%" height="160%">
      <feGaussianBlur stdDeviation="4" result="b"/>
      <feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>
    </filter>
    <pattern id="dotGrid" width="28" height="28" patternUnits="userSpaceOnUse">
      <circle cx="2" cy="2" r="1" fill="{t['grid']}" opacity="0.55"/>
    </pattern>
    <style>
      .mono {{ font-family: 'JetBrains Mono', 'Fira Code', 'Cascadia Code', Consolas, monospace; }}
      .sans {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Inter, sans-serif; }}
      .pulse-dot {{ animation: pulseDot 2.2s ease-in-out infinite; transform-origin: center; }}
      .cycle-1 {{ animation: cycle1 12s infinite; }}
      .cycle-2 {{ animation: cycle2 12s infinite; }}
      .cycle-3 {{ animation: cycle3 12s infinite; }}
      .scanline {{ animation: scan 9s linear infinite; }}
      @keyframes pulseDot {{
        0%, 100% {{ opacity: 1; transform: scale(1); }}
        50% {{ opacity: 0.45; transform: scale(1.35); }}
      }}
      @keyframes cycle1 {{
        0%, 28% {{ opacity: 1; transform: translateY(0px); }}
        33%, 95% {{ opacity: 0; transform: translateY(-6px); }}
        100% {{ opacity: 1; transform: translateY(0px); }}
      }}
      @keyframes cycle2 {{
        0%, 30% {{ opacity: 0; transform: translateY(6px); }}
        35%, 62% {{ opacity: 1; transform: translateY(0px); }}
        67%, 100% {{ opacity: 0; transform: translateY(-6px); }}
      }}
      @keyframes cycle3 {{
        0%, 64% {{ opacity: 0; transform: translateY(6px); }}
        69%, 95% {{ opacity: 1; transform: translateY(0px); }}
        100% {{ opacity: 0; transform: translateY(-6px); }}
      }}
      @keyframes scan {{
        0% {{ transform: translateX(-180px); opacity: 0; }}
        20% {{ opacity: 0.5; }}
        80% {{ opacity: 0.5; }}
        100% {{ transform: translateX(680px); opacity: 0; }}
      }}
    </style>
  </defs>

  <rect width="1200" height="390" rx="22" fill="url(#bgGrad)"/>
  <rect width="1200" height="390" rx="22" fill="url(#dotGrid)" opacity="0.65"/>
  <rect x="1.5" y="1.5" width="1197" height="387" rx="21" fill="none" stroke="{t['border']}" stroke-width="1.5"/>

  {''.join(particles)}
  {blackhole}

  <!-- HUD Corner Accents -->
  <path d="M 24 44 L 24 24 L 44 24" fill="none" stroke="{t['orange']}" stroke-width="2" stroke-linecap="round"/>
  <path d="M 1156 24 L 1176 24 L 1176 44" fill="none" stroke="{t['amber']}" stroke-width="2" stroke-linecap="round"/>
  <path d="M 24 346 L 24 366 L 44 366" fill="none" stroke="{t['cyan']}" stroke-width="2" stroke-linecap="round"/>
  <path d="M 1156 366 L 1176 366 L 1176 346" fill="none" stroke="{t['orange']}" stroke-width="2" stroke-linecap="round"/>

  <!-- Top Status Badge -->
  <rect x="48" y="38" width="445" height="30" rx="15" fill="{t['card']}" stroke="{t['border']}" stroke-width="1"/>
  <circle cx="66" cy="53" r="4.5" fill="{t['orange']}" class="pulse-dot"/>
  <text x="80" y="57.5" class="mono" font-size="11.5" font-weight="600" fill="{t['subtext']}">ALWAYS CURIOUS  •  BITS PILANI BSc CS × NIAT  •  HYDERABAD</text>

  <!-- Terminal Prompt -->
  <text x="50" y="96" class="mono" font-size="13.5" fill="{t['orange']}">&gt; satvik@singularity:~$ <tspan fill="{t['subtext']}">consume --all-stacks --interactive</tspan></text>

  <!-- Main Name -->
  <text x="48" y="148" class="sans" font-size="46" font-weight="800" fill="url(#titleGrad)" letter-spacing="-0.5">{esc(profile['displayName'])}</text>
  <text x="50" y="178" class="sans" font-size="16" font-weight="500" fill="{t['text']}">Full-Stack Developer Intern (Angular &amp; FastAPI)  •  GenAI &amp; Multi-Agent Systems Engineer</text>

  <!-- Animated Cycling Focus Strip -->
  <rect x="48" y="194" width="706" height="36" rx="10" fill="{t['card']}" stroke="{t['border']}" stroke-width="1"/>
  <g class="cycle-1">
    <text x="64" y="216.5" class="mono" font-size="12.2" fill="{t['cyan']}">⚡ GenAI Stack: <tspan fill="{t['text']}">LangChain · LangGraph · LangSmith · DSPy · CrewAI · MCP · RAG</tspan></text>
  </g>
  <g class="cycle-2">
    <text x="64" y="216.5" class="mono" font-size="12.2" fill="{t['orange']}">🚀 Production Apps: <tspan fill="{t['text']}">TSport Tourism · TSBoat · Poornami Hotels · MyHostel · Om Naturals</tspan></text>
  </g>
  <g class="cycle-3">
    <text x="64" y="216.5" class="mono" font-size="12.2" fill="{t['emerald']}">☁️ Full-Stack &amp; Cloud: <tspan fill="{t['text']}">Angular · FastAPI · Next.js · Flutter · AWS · Docker · PostgreSQL</tspan></text>
  </g>

  <!-- 4 Telemetry Stat Cards -->
  <g transform="translate(48, 246)">
    <rect x="0" y="0" width="166" height="86" rx="12" fill="{t['card']}" stroke="{t['border']}" stroke-width="1"/>
    <text x="16" y="22" class="mono" font-size="10" font-weight="600" fill="{t['muted']}">REPOSITORIES</text>
    <text x="16" y="51" class="sans" font-size="25" font-weight="800" fill="{t['cyan']}">{total_repos}+</text>
    <text x="16" y="72" class="mono" font-size="10.5" fill="{t['subtext']}">Public &amp; Client</text>

    <rect x="180" y="0" width="166" height="86" rx="12" fill="{t['card']}" stroke="{t['border']}" stroke-width="1"/>
    <text x="196" y="22" class="mono" font-size="10" font-weight="600" fill="{t['muted']}">ANNUAL COMMITS</text>
    <text x="196" y="51" class="sans" font-size="25" font-weight="800" fill="{t['emerald']}">{total_commits}+</text>
    <text x="196" y="72" class="mono" font-size="10.5" fill="{t['subtext']}">Live Commit Pulse</text>

    <rect x="360" y="0" width="166" height="86" rx="12" fill="{t['card']}" stroke="{t['border']}" stroke-width="1"/>
    <text x="376" y="22" class="mono" font-size="10" font-weight="600" fill="{t['muted']}">SHIPPED SYSTEMS</text>
    <text x="376" y="51" class="sans" font-size="25" font-weight="800" fill="{t['violet']}">{flagships_count}+</text>
    <text x="376" y="72" class="mono" font-size="10.5" fill="{t['subtext']}">SaaS &amp; AI Swarms</text>

    <rect x="540" y="0" width="166" height="86" rx="12" fill="{t['card']}" stroke="{t['border']}" stroke-width="1"/>
    <text x="556" y="22" class="mono" font-size="10" font-weight="600" fill="{t['muted']}">SINGULARITY</text>
    <text x="556" y="51" class="sans" font-size="25" font-weight="800" fill="{t['orange']}">100%</text>
    <text x="556" y="72" class="mono" font-size="10.5" fill="{t['subtext']}">Click to Interact ↗</text>
  </g>

  <rect x="48" y="346" width="160" height="2" rx="1" fill="{t['orange']}" class="scanline"/>
  <text x="48" y="365" class="mono" font-size="11" fill="{t['muted']}">"{esc(profile['bioManifesto'])}"</text>
</svg>'''


def build_hero_svg(t: dict[str, str], profile: dict[str, Any], metrics: dict[str, Any], topics: list[dict[str, Any]]) -> str:
    explorations = []
    is_light = t["bg1"] == THEMES["light"]["bg1"]
    for idx, topic in enumerate(topics[:5], start=1):
        y = 101 + (idx - 1) * 49
        color = topic.get("lightColor" if is_light else "color", t["cyan"])
        detail = textwrap.wrap(topic.get("detail", "Currently exploring this area."), width=48)[:2]
        detail_1 = esc(detail[0]) if detail else ""
        detail_2 = esc(detail[1]) if len(detail) > 1 else ""
        explorations.append(
            f'<rect x="748" y="{y - 20}" width="410" height="43" rx="10" fill="{t["card"]}" stroke="{t["border"]}" stroke-width="1"/>'
            f'<rect x="748" y="{y - 20}" width="3" height="43" rx="1.5" fill="{color}"/>'
            f'<text x="763" y="{y - 3}" class="mono" font-size="9.5" font-weight="700" fill="{color}">{idx:02d}</text>'
            f'<text x="790" y="{y - 4}" class="sans" font-size="12.2" font-weight="700" fill="{t["text"]}">{esc(topic["label"])}</text>'
            f'<text x="790" y="{y + 12}" class="sans" font-size="9.6" fill="{t["subtext"]}">{detail_1}</text>'
            + (f'<text x="790" y="{y + 22}" class="sans" font-size="9.6" fill="{t["subtext"]}">{detail_2}</text>' if detail_2 else "")
        )

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 390" width="100%" height="100%" role="img" aria-labelledby="heroTitle heroDesc">
  <title id="heroTitle">Pedamallu Satvik — Full-Stack Developer and Computer Science Student</title>
  <desc id="heroDesc">Personal profile with education, internship, location, and current areas of exploration.</desc>
  <defs>
    <linearGradient id="heroBg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="{t['bg1']}"/><stop offset="100%" stop-color="{t['bg2']}"/>
    </linearGradient>
    <linearGradient id="heroAccent" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{t['cyan']}"/><stop offset="100%" stop-color="{t['violet']}"/>
    </linearGradient>
    <pattern id="heroDots" width="24" height="24" patternUnits="userSpaceOnUse">
      <circle cx="2" cy="2" r="1" fill="{t['grid']}" opacity="0.6"/>
    </pattern>
    <style>
      .mono {{ font-family: 'JetBrains Mono', 'Fira Code', Consolas, monospace; }}
      .sans {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Inter, sans-serif; }}
    </style>
  </defs>
  <rect width="1200" height="390" rx="22" fill="url(#heroBg)"/>
  <rect width="1200" height="390" rx="22" fill="url(#heroDots)" opacity="0.35"/>
  <rect x="1" y="1" width="1198" height="388" rx="21" fill="none" stroke="{t['border']}" stroke-width="1.5"/>

  <rect x="42" y="32" width="642" height="326" rx="18" fill="{t['card']}" stroke="{t['border']}" stroke-width="1.2"/>
  <rect x="42" y="32" width="642" height="4" rx="2" fill="url(#heroAccent)"/>
  <text x="66" y="68" class="mono" font-size="10.5" font-weight="700" letter-spacing="1.1" fill="{t['cyan']}">COMPUTER SCIENCE • FULL-STACK • GENERATIVE AI</text>
  <text x="64" y="122" class="sans" font-size="43" font-weight="800" letter-spacing="-1.1" fill="{t['text']}">{esc(profile['displayName'])}</text>
  <text x="66" y="153" class="sans" font-size="16" font-weight="700" fill="{t['subtext']}">Full-Stack Developer Intern • Angular &amp; FastAPI</text>

  <rect x="64" y="177" width="598" height="54" rx="11" fill="{t['bg2']}" stroke="{t['border']}" stroke-width="1"/>
  <circle cx="84" cy="194" r="4" fill="{t['cyan']}"/>
  <text x="98" y="198" class="mono" font-size="9.5" font-weight="700" fill="{t['muted']}">EDUCATION</text>
  <text x="98" y="217" class="sans" font-size="11.8" font-weight="600" fill="{t['text']}">{esc(profile['education'])}</text>

  <rect x="64" y="243" width="289" height="65" rx="11" fill="{t['bg2']}" stroke="{t['border']}" stroke-width="1"/>
  <circle cx="84" cy="262" r="4" fill="{t['violet']}"/>
  <text x="98" y="266" class="mono" font-size="9.5" font-weight="700" fill="{t['muted']}">CURRENT ROLE</text>
  <text x="80" y="288" class="sans" font-size="12" font-weight="600" fill="{t['text']}">Angular &amp; FastAPI developer intern</text>

  <rect x="365" y="243" width="297" height="65" rx="11" fill="{t['bg2']}" stroke="{t['border']}" stroke-width="1"/>
  <circle cx="385" cy="262" r="4" fill="{t['emerald']}"/>
  <text x="399" y="266" class="mono" font-size="9.5" font-weight="700" fill="{t['muted']}">BASED IN</text>
  <text x="381" y="288" class="sans" font-size="12" font-weight="600" fill="{t['text']}">{esc(profile.get('location', 'Hyderabad, India'))}</text>
  <text x="66" y="335" class="sans" font-size="11.4" fill="{t['subtext']}">“{esc(profile['bioManifesto'])}”</text>

  <rect x="708" y="32" width="450" height="326" rx="18" fill="{t['card']}" stroke="{t['border']}" stroke-width="1.2"/>
  <text x="732" y="66" class="mono" font-size="10.5" font-weight="700" letter-spacing="1" fill="{t['violet']}">CURRENT EXPLORATION</text>
  <text x="732" y="86" class="sans" font-size="13" font-weight="700" fill="{t['text']}">Questions I’m learning through</text>
  {''.join(explorations)}
</svg>'''


def _skill_mark(label: str) -> str:
    marks = {
        "C++": "C+", "JavaScript": "JS", "TypeScript": "TS", "HTML5": "H5", "CSS3": "C3",
        "Next.js": "NX", "Node.js": "ND", "Python FastAPI": "FA", "Large Language Models (LLMs)": "LLM",
        "Spring Boot fundamentals": "SB", "Spring Data JPA concepts": "JPA", "JWT Authentication": "JWT",
        "Role-Based Access Control": "RB", "Microservices Architecture fundamentals": "MS",
        "Apache Kafka concepts": "KF", "Event-Driven Architecture": "EDA", "Redis and Celery fundamentals": "RC",
        "Data Structures and Algorithms": "DSA", "Object-Oriented Programming": "OOP", "Operating Systems": "OS",
        "Computer Networks": "CN", "SOLID Principles": "S", "Design Patterns": "DP", "Low-Level Design": "LLD",
    }
    if label in marks:
        return marks[label]
    pieces = re.findall(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[0-9]+", label)
    if len(pieces) > 1:
        return "".join(piece[0] for piece in pieces[:3]).upper()
    return (pieces[0][:2] if pieces else label[:2]).upper()


def build_skills_svg(t: dict[str, str], profile: dict[str, Any], groups: list[dict[str, Any]]) -> str:
    col_x = [26, 614]
    col_w = 560
    y_cursor = [146, 146]
    cards: list[str] = []
    total = sum(len(group.get("items", [])) for group in groups)

    is_light = t["bg1"] == THEMES["light"]["bg1"]
    for group in groups:
        items = group.get("items", [])
        chip_rows: list[list[tuple[str, float]]] = [[]]
        row_used = 0.0
        max_inner = col_w - 38
        for item in items:
            chip_w = min(max_inner, max(90.0, 36.0 + len(item) * 7.1))
            if row_used and row_used + chip_w + 8 > max_inner:
                chip_rows.append([])
                row_used = 0.0
            chip_rows[-1].append((item, chip_w))
            row_used += chip_w + 8

        col = 0 if y_cursor[0] <= y_cursor[1] else 1
        x = col_x[col]
        y = y_cursor[col]
        color = group.get("lightColor" if is_light else "color", t["cyan"])
        card_h = 62 + max(1, len(chip_rows)) * 36
        count = len(items)
        chips = []
        for row_idx, row in enumerate(chip_rows):
            cx = x + 18
            cy = y + 50 + row_idx * 36
            for item, chip_w in row:
                mark = esc(_skill_mark(item))
                label = esc(item)
                chips.append(
                    f'<rect x="{cx:.1f}" y="{cy:.1f}" width="{chip_w:.1f}" height="28" rx="7" fill="{t["bg2"]}" stroke="{t["border"]}" stroke-width="1"/>'
                    f'<rect x="{cx + 5:.1f}" y="{cy + 5:.1f}" width="22" height="18" rx="5" fill="{color}" fill-opacity="0.2"/>'
                    f'<text x="{cx + 16:.1f}" y="{cy + 18:.1f}" text-anchor="middle" class="mono" font-size="8" font-weight="700" fill="{color}">{mark}</text>'
                    f'<text x="{cx + 34:.1f}" y="{cy + 18.5:.1f}" class="sans" font-size="11.5" font-weight="600" fill="{t["text"]}">{label}</text>'
                )
                cx += chip_w + 8

        icon = esc(group.get("icon", "•"))
        cards.append(
            f'<rect x="{x}" y="{y}" width="{col_w}" height="{card_h}" rx="13" fill="{t["card"]}" stroke="{t["border"]}" stroke-width="1.2"/>'
            f'<rect x="{x}" y="{y}" width="4" height="{card_h}" rx="2" fill="{color}"/>'
            f'<rect x="{x + 17}" y="{y + 11}" width="27" height="27" rx="8" fill="{color}" fill-opacity="0.16" stroke="{color}" stroke-opacity="0.42"/>'
            f'<text x="{x + 30.5}" y="{y + 29.5}" text-anchor="middle" class="mono" font-size="9" font-weight="700" fill="{color}">{icon}</text>'
            f'<text x="{x + 54}" y="{y + 29}" class="sans" font-size="14" font-weight="750" fill="{t["text"]}">{esc(group["title"])}</text>'
            f'<text x="{x + col_w - 16}" y="{y + 28}" text-anchor="end" class="mono" font-size="9" fill="{t["subtext"]}">{count:02d} SKILLS</text>'
            + "".join(chips)
        )
        y_cursor[col] += card_h + 14

    height = max(y_cursor) + 8
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 {height}" width="100%" height="100%" role="img" aria-labelledby="skillsTitle skillsDesc">
  <title id="skillsTitle">Technical skills of Pedamallu Satvik</title>
  <desc id="skillsDesc">{total} skills across {len(groups)} labeled areas, including programming, frontend, backend, AI, cloud, data, and computer science.</desc>
  <defs>
    <linearGradient id="skillsBg" x1="0%" y1="0%" x2="100%" y2="100%"><stop offset="0%" stop-color="{t['bg1']}"/><stop offset="100%" stop-color="{t['bg2']}"/></linearGradient>
    <style>.mono {{ font-family: 'JetBrains Mono', Consolas, monospace; }} .sans {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Inter, sans-serif; }}</style>
  </defs>
  <rect width="1200" height="{height}" rx="20" fill="url(#skillsBg)" stroke="{t['border']}" stroke-width="1.5"/>
  <text x="28" y="38" class="mono" font-size="10" font-weight="700" letter-spacing="1" fill="{t['cyan']}">PEDAMALLU SATVIK • TECHNICAL TOOLKIT</text>
  <text x="28" y="75" class="sans" font-size="25" font-weight="800" fill="{t['text']}">Skills I use to build interfaces, APIs, AI systems &amp; data tools</text>
  <text x="28" y="101" class="sans" font-size="12" fill="{t['subtext']}">{esc(profile['education'])} • {esc(profile['internship'])} • {esc(profile['location'])}</text>
  <rect x="28" y="116" width="1144" height="1" fill="{t['border']}"/>
  {''.join(cards)}
</svg>'''


# ---------------------------------------------------------------------------
# Synchronized 1-2-3 Intersecting Flagged Heartbeat (TS -> Python -> GenAI)
# ---------------------------------------------------------------------------
def build_heartbeat_svg(t: dict[str, str], weekly_commits: list[int], total_commits: int) -> str:
    x0, x1 = 56, 1144
    y_mid = 198
    # 6 rhythmic beats repeating 1 -> 2 -> 3 -> 1 -> 2 -> 3
    beats = [
        {"num": 1, "label": "TypeScript", "sub": "Next.js • Angular", "col": t["cyan"], "bx": 156, "ch": 0, "delay": 0.6},
        {"num": 2, "label": "Python", "sub": "FastAPI • DSPy", "col": t["emerald"], "bx": 334, "ch": 1, "delay": 2.1},
        {"num": 3, "label": "GenAI & Cloud", "sub": "LangGraph • AWS", "col": t["violet"], "bx": 512, "ch": 2, "delay": 3.6},
        {"num": 1, "label": "TypeScript", "sub": "Prisma • React 19", "col": t["cyan"], "bx": 690, "ch": 0, "delay": 5.1},
        {"num": 2, "label": "Python", "sub": "LangChain • RAG", "col": t["emerald"], "bx": 868, "ch": 1, "delay": 6.6},
        {"num": 3, "label": "GenAI & Cloud", "sub": "LangSmith • Docker", "col": t["violet"], "bx": 1046, "ch": 2, "delay": 8.1},
    ]

    # Sample densely along x0..x1 for 3 intersecting braided waves + QRS spikes on respective channel
    def channel_path(ch_idx: int) -> str:
        phase = ch_idx * (2.0 * math.pi / 3.0)
        pts = []
        xs = list(range(x0, x1 + 1, 4))
        for x in xs:
            # Braided baseline intersecting smoothly 1-2-3-1-2-3
            u = (x - x0) / (x1 - x0)
            y = y_mid + 14.0 * math.sin(u * 6.0 * math.pi + phase)
            # Check if near any beat belonging to this channel
            for b in beats:
                if b["ch"] != ch_idx:
                    continue
                dx = x - b["bx"]
                if -28 <= dx <= 32:
                    if -28 <= dx < -14:
                        y -= 8 * math.sin(((dx + 28) / 14.0) * math.pi)
                    elif -14 <= dx < -6:
                        y += 18 * ((dx + 14) / 8.0)
                    elif -6 <= dx < 4:
                        y = y_mid - 78.0 * (1.0 - abs(dx + 1) / 5.0)
                    elif 4 <= dx < 14:
                        y = y_mid + 34.0 * (1.0 - abs(dx - 9) / 5.0)
                    elif 14 <= dx <= 32:
                        y -= 13 * math.sin(((dx - 14) / 18.0) * math.pi)
            pts.append(f"{x:.1f} {y:.1f}")
        return "M " + " L ".join(pts)

    ch_specs = [
        (0, "TypeScript", t["cyan"], "0s"),
        (1, "Python", t["emerald"], "-0.6s"),
        (2, "GenAI & Cloud", t["violet"], "-1.2s"),
    ]
    traces_svg = []
    for ch_idx, cname, col, _ in ch_specs:
        d = channel_path(ch_idx)
        traces_svg.append(
            f'<path d="{d}" fill="none" stroke="{col}" stroke-width="1.6" stroke-opacity="0.34" stroke-linejoin="round"/>'
            f'<path d="{d}" fill="none" stroke="{col}" stroke-width="2.8" stroke-linejoin="round" stroke-linecap="round" '
            f'stroke-dasharray="220 2600" filter="url(#hbGlow)">'
            f'<animate attributeName="stroke-dashoffset" from="2820" to="0" dur="9s" repeatCount="indefinite"/>'
            f'</path>'
            f'<circle r="4.5" fill="{col}" filter="url(#hbGlow)">'
            f'<animateMotion dur="9s" repeatCount="indefinite" path="{d}"/>'
            f'</circle>'
        )

    flags_svg = []
    for b in beats:
        bx = b["bx"]
        col = b["col"]
        delay = b["delay"]
        fw = 138
        fx = bx - fw / 2.0
        fy = 78
        flags_svg.append(f'''
  <line x1="{bx}" y1="{fy + 42}" x2="{bx}" y2="{y_mid - 74}" stroke="{col}" stroke-width="1.2" stroke-dasharray="3 3" opacity="0.65"/>
  <circle cx="{bx}" cy="{y_mid - 74}" r="4.5" fill="{col}">
    <animate attributeName="r" values="4;8;4" dur="9s" begin="{delay:.1f}s" repeatCount="indefinite"/>
  </circle>
  <g>
    <rect x="{fx:.1f}" y="{fy}" width="{fw}" height="42" rx="10" fill="{t['card']}" stroke="{t['border']}" stroke-width="1.2">
      <animate attributeName="stroke" values="{t['border']};{col};{t['border']}" dur="9s" begin="{delay:.1f}s" repeatCount="indefinite"/>
    </rect>
    <circle cx="{fx + 16:.1f}" cy="{fy + 15}" r="8" fill="{col}"/>
    <text x="{fx + 16:.1f}" y="{fy + 18.5}" text-anchor="middle" class="mono" font-size="10" font-weight="800" fill="{t['void']}">{b['num']}</text>
    <text x="{fx + 30:.1f}" y="{fy + 19}" class="sans" font-size="12" font-weight="800" fill="{t['text']}">{esc(b['label'])}</text>
    <text x="{fx + 14:.1f}" y="{fy + 34}" class="mono" font-size="9.5" fill="{t['subtext']}">{esc(b['sub'])}</text>
  </g>''')

    grid_lines = []
    for gx in range(56, 1146, 54):
        grid_lines.append(f'<line x1="{gx}" y1="74" x2="{gx}" y2="268" stroke="{t["grid"]}" stroke-width="1" opacity="0.45"/>')
    for gy in [110, 154, 198, 242]:
        grid_lines.append(f'<line x1="56" y1="{gy}" x2="1144" y2="{gy}" stroke="{t["grid"]}" stroke-width="1" opacity="0.45"/>')

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 326" width="100%" height="100%">
  <defs>
    <linearGradient id="hbBg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="{t['bg1']}"/>
      <stop offset="100%" stop-color="{t['bg2']}"/>
    </linearGradient>
    <filter id="hbGlow" x="-20%" y="-20%" width="140%" height="140%">
      <feGaussianBlur stdDeviation="2.5" result="blur"/>
      <feMerge><feMergeNode in="blur"/><feMergeNode in="SourceGraphic"/></feMerge>
    </filter>
    <style>
      .mono {{ font-family: 'JetBrains Mono', 'Fira Code', Consolas, monospace; }}
      .sans {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Inter, sans-serif; }}
      .heart {{
        transform-origin: 54px 44px;
        animation: lubdub 1.5s ease-in-out infinite;
      }}
      @keyframes lubdub {{
        0%, 100% {{ transform: scale(1); }}
        18% {{ transform: scale(1.24); }}
        32% {{ transform: scale(0.96); }}
        48% {{ transform: scale(1.18); }}
        65% {{ transform: scale(1); }}
      }}
    </style>
  </defs>

  <rect width="1200" height="326" rx="20" fill="url(#hbBg)" stroke="{t['border']}" stroke-width="1.5"/>

  <path class="heart" d="M 54 52 C 54 52 42 44 42 37 C 42 33 45 30 49 30 C 51.5 30 53.5 31.5 54 33.5 C 54.5 31.5 56.5 30 59 30 C 63 30 66 33 66 37 C 66 44 54 52 54 52 Z" fill="{t['rose']}"/>
  <text x="78" y="45" class="sans" font-size="18" font-weight="800" fill="{t['text']}">SYNCHRONIZED 1-2-3 CODING HEARTBEAT</text>
  <text x="78" y="63" class="mono" font-size="11" fill="{t['subtext']}">Intersecting channels cycling TypeScript (1) → Python (2) → GenAI &amp; Cloud (3) → Repeat</text>

  <rect x="945" y="28" width="212" height="30" rx="15" fill="{t['card']}" stroke="{t['border']}" stroke-width="1"/>
  <circle cx="963" cy="43" r="4" fill="{t['emerald']}">
    <animate attributeName="opacity" values="1;0.3;1" dur="1.5s" repeatCount="indefinite"/>
  </circle>
  <text x="976" y="47" class="mono" font-size="11" font-weight="600" fill="{t['text']}">{total_commits}+ COMMITS / YEAR</text>

  {''.join(grid_lines)}
  {''.join(traces_svg)}
  {''.join(flags_svg)}

  <!-- Channel Legend -->
  <circle cx="64" cy="298" r="4.5" fill="{t['cyan']}"/>
  <text x="76" y="302" class="mono" font-size="11" font-weight="600" fill="{t['text']}">1 • TypeScript</text>
  <circle cx="204" cy="298" r="4.5" fill="{t['emerald']}"/>
  <text x="216" y="302" class="mono" font-size="11" font-weight="600" fill="{t['text']}">2 • Python</text>
  <circle cx="326" cy="298" r="4.5" fill="{t['violet']}"/>
  <text x="338" y="302" class="mono" font-size="11" font-weight="600" fill="{t['text']}">3 • GenAI &amp; Cloud</text>
  <text x="1144" y="302" text-anchor="end" class="mono" font-size="11" fill="{t['muted']}">Click to open live oscilloscope ↗</text>
</svg>'''


def build_timeline_svg(t: dict[str, str], timeline: list[dict[str, str]], latest_repo: dict[str, Any] | None) -> str:
    items = list(timeline[:5])
    if latest_repo:
        pushed = (latest_repo.get("pushed_at") or "")[:7] or "LIVE"
        lang = latest_repo.get("primary_lang") or "Multi-Stack"
        items.append({
            "period": f"{pushed} • NEW",
            "title": latest_repo["name"][:22],
            "detail": f"Auto-synced • {lang} • Latest Ship",
            "color": t["teal"],
        })
    else:
        items.append({
            "period": "NEXT",
            "title": "Curiosity In Progress",
            "detail": "Auto-appends whenever a new repo ships",
            "color": t["teal"],
        })

    spine_d = "M 75 185 C 240 165, 390 205, 580 185 C 770 165, 930 205, 1125 185"
    anchors = [
        (170, 178, True),
        (330, 186, False),
        (520, 191, True),
        (690, 179, False),
        (870, 184, True),
        (1030, 190, False),
    ]
    top_xs = [42, 392, 742]
    bot_xs = [190, 540, 860]
    t_idx, b_idx = 0, 0

    cards_svg = []
    for idx, item in enumerate(items[:6]):
        nx, ny, is_top = anchors[idx]
        if is_top:
            cx = top_xs[t_idx]
            cy = 72
            t_idx += 1
            conn_d = f"M {cx + 150} {cy + 74} L {nx} {ny}"
        else:
            cx = bot_xs[b_idx]
            cy = 236
            b_idx += 1
            conn_d = f"M {cx + 150} {cy} L {nx} {ny}"

        col = item.get("color", t["cyan"])
        delay = idx * 2.4
        cards_svg.append(f'''
  <line x1="{conn_d.split()[1]}" y1="{conn_d.split()[2]}" x2="{nx}" y2="{ny}" stroke="{col}" stroke-width="1.5" stroke-dasharray="3 3" opacity="0.6"/>
  <circle cx="{nx}" cy="{ny}" r="6" fill="{col}">
    <animate attributeName="r" values="5;8;5" dur="14.4s" begin="{delay:.1f}s" repeatCount="indefinite"/>
  </circle>
  <circle cx="{nx}" cy="{ny}" r="12" fill="none" stroke="{col}" stroke-width="1.2" opacity="0">
    <animate attributeName="r" values="6;18;6" dur="14.4s" begin="{delay:.1f}s" repeatCount="indefinite"/>
    <animate attributeName="opacity" values="0.85;0;0" dur="14.4s" begin="{delay:.1f}s" repeatCount="indefinite"/>
  </circle>
  <g>
    <rect x="{cx}" y="{cy}" width="300" height="74" rx="12" fill="{t['card']}" stroke="{t['border']}" stroke-width="1.2">
      <animate attributeName="stroke" values="{t['border']};{col};{t['border']}" dur="14.4s" begin="{delay:.1f}s" repeatCount="indefinite"/>
    </rect>
    <rect x="{cx}" y="{cy}" width="300" height="3" rx="1.5" fill="{col}" opacity="0.85"/>
    <text x="{cx + 14}" y="{cy + 22}" class="mono" font-size="10.5" font-weight="700" fill="{col}">{esc(item['period'])}</text>
    <text x="{cx + 14}" y="{cy + 42}" class="sans" font-size="14.5" font-weight="700" fill="{t['text']}">{esc(item['title'])}</text>
    <text x="{cx + 14}" y="{cy + 60}" class="mono" font-size="10.5" fill="{t['subtext']}">{esc(item['detail'][:42])}</text>
  </g>''')

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 350" width="100%" height="100%">
  <defs>
    <linearGradient id="tlBg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="{t['bg1']}"/>
      <stop offset="100%" stop-color="{t['bg2']}"/>
    </linearGradient>
    <linearGradient id="spineGrad" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{t['cyan']}"/>
      <stop offset="50%" stop-color="{t['violet']}"/>
      <stop offset="100%" stop-color="{t['emerald']}"/>
    </linearGradient>
    <style>
      .mono {{ font-family: 'JetBrains Mono', 'Fira Code', Consolas, monospace; }}
      .sans {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Inter, sans-serif; }}
    </style>
  </defs>

  <rect width="1200" height="350" rx="20" fill="url(#tlBg)" stroke="{t['border']}" stroke-width="1.5"/>
  <text x="44" y="38" class="sans" font-size="18" font-weight="800" fill="{t['text']}">JOURNEY TIMELINE — STUDENT TO AI &amp; FULL-STACK ARCHITECT</text>
  <text x="44" y="56" class="mono" font-size="11" fill="{t['subtext']}">Slow-motion chronological signal • Automatically appends newly pushed projects</text>

  <path d="{spine_d}" fill="none" stroke="url(#spineGrad)" stroke-width="3" stroke-opacity="0.45"/>
  <path d="{spine_d}" fill="none" stroke="{t['text']}" stroke-width="1.5" stroke-dasharray="10 18" stroke-opacity="0.35">
    <animate attributeName="stroke-dashoffset" values="280;0" dur="14s" repeatCount="indefinite"/>
  </path>

  <circle r="5" fill="{t['text']}">
    <animateMotion dur="14.4s" repeatCount="indefinite" path="{spine_d}"/>
  </circle>
  <circle r="11" fill="{t['cyan']}" opacity="0.35">
    <animateMotion dur="14.4s" repeatCount="indefinite" path="{spine_d}"/>
  </circle>

  {''.join(cards_svg)}
</svg>'''


def build_tech_universe_svg(t: dict[str, str], tech: dict[str, list[str]]) -> str:
    cx, cy = 302, 295
    orbit_specs = [
        (96, 48, -12, 24, [("LangGraph", 0.0), ("DSPy", 0.25), ("LangChain", 0.5), ("LangSmith", 0.75)], t["cyan"]),
        (174, 88, 9, 36, [("Angular", 0.05), ("FastAPI", 0.25), ("Next.js", 0.45), ("React", 0.65), ("Flutter", 0.85)], t["violet"]),
        (258, 134, -5, 52, [("AWS", 0.08), ("Docker", 0.25), ("PostgreSQL", 0.41), ("Redis", 0.58), ("MongoDB", 0.75), ("gRPC", 0.91)], t["emerald"]),
    ]

    orbits_svg = []
    for rx, ry, rot, dur, nodes, col in orbit_specs:
        path_d = f"M -{rx} 0 A {rx} {ry} 0 1 1 {rx} 0 A {rx} {ry} 0 1 1 -{rx} 0"
        orbits_svg.append(f'<g transform="translate({cx} {cy}) rotate({rot})">')
        orbits_svg.append(f'<ellipse cx="0" cy="0" rx="{rx}" ry="{ry}" fill="none" stroke="{col}" stroke-width="1.2" stroke-dasharray="5 5" opacity="0.48"/>')
        for label, phase in nodes:
            begin_s = f"-{phase * dur:.1f}s"
            pw = max(54, len(label) * 6.5 + 14)
            orbits_svg.append(f'''
      <g>
        <animateMotion dur="{dur}s" begin="{begin_s}" repeatCount="indefinite" path="{path_d}"/>
        <g transform="rotate({-rot})">
          <rect x="{-pw/2:.1f}" y="-10.5" width="{pw:.1f}" height="21" rx="10.5" fill="{t['card']}" stroke="{col}" stroke-width="1.15"/>
          <text x="0" y="3.5" text-anchor="middle" class="mono" font-size="9.5" font-weight="700" fill="{t['text']}">{esc(label)}</text>
        </g>
      </g>''')
        orbits_svg.append("</g>")

    def render_pill_box(x: int, y: int, title: str, badge_col: str, items: list[str]) -> tuple[str, int]:
        box_w = 552
        pills = []
        px, py = x + 16, y + 42
        for it in items:
            pw = int(len(it) * 6.8 + 20)
            if px + pw > x + box_w - 14:
                px = x + 16
                py += 30
            pills.append(
                f'<rect x="{px}" y="{py}" width="{pw}" height="23" rx="6" fill="{t["pillBg"]}" stroke="{t["border"]}" stroke-width="1"/>'
                f'<text x="{px + pw/2:.1f}" y="{py + 15.5}" text-anchor="middle" class="mono" font-size="10.5" font-weight="600" fill="{t["pillText"]}">{esc(it)}</text>'
            )
            px += pw + 8
        box_h = (py - y) + 36
        return f'''
  <rect x="{x}" y="{y}" width="{box_w}" height="{box_h}" rx="14" fill="{t['card']}" stroke="{t['border']}" stroke-width="1.2"/>
  <circle cx="{x + 22}" cy="{y + 21}" r="4.5" fill="{badge_col}"/>
  <text x="{x + 34}" y="{y + 25}" class="sans" font-size="13.5" font-weight="700" fill="{t['text']}">{esc(title)}</text>
  {''.join(pills)}''', box_h

    b1, h1 = render_pill_box(608, 72, "GenAI, Multi-Agent & Evaluation Ecosystem", t["cyan"], tech["genai"])
    b2, h2 = render_pill_box(608, 72 + h1 + 14, "Full-Stack, Mobile & Internship Core (Angular + FastAPI)", t["violet"], tech["fullstack"])
    b3, h3 = render_pill_box(608, 72 + h1 + h2 + 28, "Cloud, Databases & Distributed Systems", t["emerald"], tech["cloudAndData"])
    total_h = max(530, 72 + h1 + h2 + h3 + 42)

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 {total_h}" width="100%" height="100%">
  <defs>
    <linearGradient id="tuBg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="{t['bg1']}"/>
      <stop offset="100%" stop-color="{t['bg2']}"/>
    </linearGradient>
    <radialGradient id="sunGlow" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="{t['orange']}" stop-opacity="0.45"/>
      <stop offset="60%" stop-color="{t['violet']}" stop-opacity="0.16"/>
      <stop offset="100%" stop-color="{t['bg1']}" stop-opacity="0"/>
    </radialGradient>
    <style>
      .mono {{ font-family: 'JetBrains Mono', 'Fira Code', Consolas, monospace; }}
      .sans {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Inter, sans-serif; }}
    </style>
  </defs>

  <rect width="1200" height="{total_h}" rx="20" fill="url(#tuBg)" stroke="{t['border']}" stroke-width="1.5"/>
  <text x="44" y="38" class="sans" font-size="18" font-weight="800" fill="{t['text']}">3D TECH CONSTELLATION &amp; ENGINEERING ARSENAL</text>
  <text x="44" y="56" class="mono" font-size="11" fill="{t['subtext']}">Slow-motion concentric orbits • GenAI (LangChain, LangGraph, LangSmith, DSPy) + Internship Stack + Cloud</text>

  <circle cx="{cx}" cy="{cy}" r="110" fill="url(#sunGlow)"/>
  <circle cx="{cx}" cy="{cy}" r="42" fill="{t['card2']}" stroke="{t['orange']}" stroke-width="2">
    <animate attributeName="r" values="40;44;40" dur="4s" repeatCount="indefinite"/>
  </circle>
  <text x="{cx}" y="{cy - 4}" text-anchor="middle" class="mono" font-size="10.5" font-weight="700" fill="{t['orange']}">AI + CODE</text>
  <text x="{cx}" y="{cy + 12}" text-anchor="middle" class="mono" font-size="9.5" fill="{t['subtext']}">CORE LAB</text>

  {''.join(orbits_svg)}

  {b1}
  {b2}
  {b3}
</svg>'''


def build_lang_bars_svg(t: dict[str, str], lang_bytes: dict[str, int]) -> str:
    sorted_langs = sorted(lang_bytes.items(), key=lambda kv: -kv[1])[:6]
    total = sum(v for _, v in sorted_langs) or 1

    stack_rects = []
    sx = 48.0
    bar_w_total = 700.0
    for name, val in sorted_langs:
        seg_w = max(8.0, (val / total) * bar_w_total)
        col = LANG_COLORS.get(name, t["cyan"])
        stack_rects.append(f'<rect x="{sx:.1f}" y="76" width="{seg_w:.1f}" height="12" fill="{col}"/>')
        sx += seg_w

    rows_svg = []
    for idx, (name, val) in enumerate(sorted_langs):
        pct = (val / total) * 100.0
        col = LANG_COLORS.get(name, t["cyan"])
        ry = 110 + idx * 30
        fill_w = max(12.0, (pct / 100.0) * 410.0)
        kb = val / 1024.0
        size_lbl = f"{kb/1024.0:.2f} MB" if kb >= 1024 else f"{kb:.0f} KB"
        delay = idx * 0.25
        rows_svg.append(f'''
    <circle cx="56" cy="{ry + 7}" r="4.5" fill="{col}"/>
    <text x="70" y="{ry + 11}" class="mono" font-size="12" font-weight="600" fill="{t['text']}">{esc(name)}</text>
    <rect x="195" y="{ry + 1}" width="410" height="12" rx="6" fill="{t['pillBg']}"/>
    <rect x="195" y="{ry + 1}" width="{fill_w:.1f}" height="12" rx="6" fill="{col}">
      <animate attributeName="width" from="0" to="{fill_w:.1f}" dur="1.6s" begin="{delay:.2f}s" fill="freeze"/>
    </rect>
    <text x="670" y="{ry + 11}" text-anchor="end" class="mono" font-size="11.5" font-weight="700" fill="{t['text']}">{pct:.1f}%</text>
    <text x="748" y="{ry + 11}" text-anchor="end" class="mono" font-size="10.5" fill="{t['muted']}">{size_lbl}</text>''')

    extra_runtimes = [
        ("Dart / Flutter", "MyHostel & Bonalu Mobile", t["teal"]),
        ("C++ (DSA)", "Algorithms & Data Structures", t["rose"]),
        ("SQL / Cypher", "Postgres, Neo4j, DynamoDB", t["violet"]),
        ("Protobuf / gRPC", "Distributed Banking RPC", t["amber"]),
        ("Private Client", "TSport, TSBoat, MyHostel", t["emerald"]),
    ]
    extra_svg = []
    for idx, (k, desc, col) in enumerate(extra_runtimes):
        ey = 114 + idx * 34
        extra_svg.append(f'''
    <rect x="812" y="{ey - 12}" width="342" height="27" rx="8" fill="{t['card2']}" stroke="{t['border']}" stroke-width="1"/>
    <circle cx="826" cy="{ey + 1.5}" r="3.5" fill="{col}"/>
    <text x="838" y="{ey + 5}" class="mono" font-size="11" font-weight="700" fill="{t['text']}">{esc(k)}</text>
    <text x="1142" y="{ey + 5}" text-anchor="end" class="mono" font-size="10" fill="{t['subtext']}">{esc(desc)}</text>''')

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 302" width="100%" height="100%">
  <defs>
    <linearGradient id="lbBg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="{t['bg1']}"/>
      <stop offset="100%" stop-color="{t['bg2']}"/>
    </linearGradient>
    <clipPath id="barClip"><rect x="48" y="76" width="700" height="12" rx="6"/></clipPath>
    <style>
      .mono {{ font-family: 'JetBrains Mono', 'Fira Code', Consolas, monospace; }}
      .sans {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Inter, sans-serif; }}
    </style>
  </defs>

  <rect width="1200" height="302" rx="20" fill="url(#lbBg)" stroke="{t['border']}" stroke-width="1.5"/>
  <text x="48" y="38" class="sans" font-size="18" font-weight="800" fill="{t['text']}">LANGUAGE TELEMETRY &amp; MULTI-RUNTIME COVERAGE</text>
  <text x="48" y="56" class="mono" font-size="11" fill="{t['subtext']}">Distinct TypeScript (Cyan) vs Python (Emerald) • Aggregated byte share + local/client runtimes</text>

  <g clip-path="url(#barClip)">{''.join(stack_rects)}</g>
  {''.join(rows_svg)}

  <rect x="792" y="72" width="380" height="206" rx="14" fill="{t['card']}" stroke="{t['border']}" stroke-width="1.2"/>
  <text x="812" y="94" class="mono" font-size="11.5" font-weight="700" fill="{t['cyan']}">EXTENDED &amp; LOCAL RUNTIMES</text>
  {''.join(extra_svg)}
</svg>'''


def build_project_card_svg(t: dict[str, str], proj: dict[str, Any], idx: int) -> str:
    accent = proj.get("accent") or t["cyan"]
    status = proj.get("status") or "SHIPPED"
    scol_name = proj.get("statusColor") or "cyan"
    scol = t.get(scol_name, t["cyan"])
    title = proj["title"]
    subtitle = proj.get("subtitle") or ""
    cat = proj.get("category") or "Project"
    raw_desc = (proj.get("description") or "").strip()
    line1_list = textwrap.wrap(raw_desc, width=56)
    line1 = line1_list[0] if line1_list else ""
    rest = raw_desc[len(line1):].strip()
    rest_lines = textwrap.wrap(rest, width=41)[:2]
    line2 = rest_lines[0] if len(rest_lines) > 0 else ""
    line3 = rest_lines[1] if len(rest_lines) > 1 else ""
    stack = proj.get("stack") or []

    sp = proj.get("sparkline") or [20, 38, 32, 55, 62, 74, 80, 92]
    sp_max = max(sp) or 1
    sp_min = min(sp)
    sp_span = max(1, sp_max - sp_min)
    pts = []
    for i, v in enumerate(sp):
        sx = 324 + i * (84.0 / max(1, len(sp) - 1))
        sy = 166 - ((v - sp_min) / sp_span) * 26.0
        pts.append((sx, sy))
    sp_d = "M " + " L ".join(f"{x:.1f} {y:.1f}" for x, y in pts)
    last_x, last_y = pts[-1]

    pills = []
    px = 18
    for tag in stack[:4]:
        pw = int(len(tag) * 6.5 + 16)
        if px + pw > 410:
            break
        pills.append(
            f'<rect x="{px}" y="182" width="{pw}" height="21" rx="6" fill="{t["pillBg"]}" stroke="{t["border"]}" stroke-width="1"/>'
            f'<text x="{px + pw/2:.1f}" y="196" text-anchor="middle" class="mono" font-size="9.5" font-weight="600" fill="{t["pillText"]}">{esc(tag)}</text>'
        )
        px += pw + 6

    shimmer_delay = f"{(idx * 0.9) % 6.0:.1f}s"

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 430 220" width="430" height="220">
  <defs>
    <linearGradient id="cbg{idx}" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="{t['card']}"/>
      <stop offset="100%" stop-color="{t['bg2']}"/>
    </linearGradient>
    <linearGradient id="sh{idx}" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{accent}" stop-opacity="0"/>
      <stop offset="50%" stop-color="{accent}" stop-opacity="0.16"/>
      <stop offset="100%" stop-color="{accent}" stop-opacity="0"/>
    </linearGradient>
    <clipPath id="clip{idx}"><rect width="430" height="220" rx="16"/></clipPath>
    <style>
      .mono {{ font-family: 'JetBrains Mono', 'Fira Code', Consolas, monospace; }}
      .sans {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Inter, sans-serif; }}
      .sheen{idx} {{ animation: sheen{idx} 7.5s ease-in-out {shimmer_delay} infinite; }}
      @keyframes sheen{idx} {{
        0%, 60% {{ transform: translateX(-460px); }}
        100% {{ transform: translateX(480px); }}
      }}
    </style>
  </defs>

  <g clip-path="url(#clip{idx})">
    <rect width="430" height="220" rx="16" fill="url(#cbg{idx})"/>
    <rect x="-120" y="0" width="140" height="220" fill="url(#sh{idx})" transform="skewX(-18)" class="sheen{idx}"/>
  </g>
  <rect x="1" y="1" width="428" height="218" rx="15" fill="none" stroke="{t['border']}" stroke-width="1.3"/>
  <rect x="16" y="1" width="140" height="3" rx="1.5" fill="{accent}"/>

  <rect x="18" y="16" width="{int(len(cat)*6.6 + 18)}" height="21" rx="10.5" fill="{t['pillBg']}" stroke="{accent}" stroke-width="0.9" stroke-opacity="0.65"/>
  <text x="{18 + (len(cat)*6.6 + 18)/2:.1f}" y="30" text-anchor="middle" class="mono" font-size="9.5" font-weight="700" fill="{accent}">{esc(cat.upper())}</text>

  <rect x="318" y="16" width="94" height="21" rx="10.5" fill="{t['card2']}" stroke="{t['border']}" stroke-width="1"/>
  <circle cx="331" cy="26.5" r="3.5" fill="{scol}">
    <animate attributeName="opacity" values="1;0.3;1" dur="1.8s" repeatCount="indefinite"/>
  </circle>
  <text x="341" y="30" class="mono" font-size="9.5" font-weight="700" fill="{t['text']}">{esc(status)}</text>

  <text x="18" y="64" class="sans" font-size="20.5" font-weight="800" fill="{t['text']}">{esc(title)}</text>
  <text x="18" y="84" class="mono" font-size="11.5" font-weight="600" fill="{accent}">{esc(subtitle)}</text>

  <text x="18" y="110" class="sans" font-size="12" fill="{t['subtext']}">{esc(line1)}</text>
  <text x="18" y="128" class="sans" font-size="12" fill="{t['subtext']}">{esc(line2)}</text>
  <text x="18" y="146" class="sans" font-size="12" fill="{t['subtext']}">{esc(line3)}</text>

  <path d="{sp_d}" fill="none" stroke="{accent}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" stroke-dasharray="160" stroke-dashoffset="0">
    <animate attributeName="stroke-dashoffset" values="160;0" dur="3.5s" begin="{shimmer_delay}" repeatCount="indefinite"/>
  </path>
  <circle cx="{last_x:.1f}" cy="{last_y:.1f}" r="3" fill="{accent}">
    <animate attributeName="r" values="2.5;4.5;2.5" dur="2s" repeatCount="indefinite"/>
  </circle>

  {''.join(pills)}
</svg>'''


def build_legacy_radar_svg(t: dict[str, str], topics: list[dict[str, Any]]) -> str:
    rcx, rcy, max_r = 165, 138, 94
    blips = []
    list_rows = []
    for idx, tp in enumerate(topics[:5]):
        ang = math.radians(tp["angle"])
        dist = tp["dist"] * max_r
        bx = rcx + math.cos(ang) * dist
        by = rcy + math.sin(ang) * dist
        col = tp.get("color", t["cyan"])
        delay = (tp["angle"] / 360.0) * 10.0
        blips.append(
            f'<circle cx="{bx:.1f}" cy="{by:.1f}" r="4" fill="{col}"/>'
            f'<circle cx="{bx:.1f}" cy="{by:.1f}" r="10" fill="none" stroke="{col}" stroke-width="1.3" opacity="0">'
            f'<animate attributeName="r" values="4;16;4" dur="10s" begin="{delay:.1f}s" repeatCount="indefinite"/>'
            f'<animate attributeName="opacity" values="0.9;0;0" dur="10s" begin="{delay:.1f}s" repeatCount="indefinite"/>'
            f"</circle>"
        )
        ly = 82 + idx * 34
        list_rows.append(
            f'<rect x="348" y="{ly - 14}" width="804" height="27" rx="8" fill="{t["card"]}" stroke="{t["border"]}" stroke-width="1"/>'
            f'<circle cx="366" cy="{ly - 0.5}" r="4" fill="{col}"/>'
            f'<text x="380" y="{ly + 4}" class="mono" font-size="12" font-weight="600" fill="{t["text"]}">{esc(tp["label"])}</text>'
            f'<text x="1136" y="{ly + 4}" text-anchor="end" class="mono" font-size="10.5" fill="{col}">ACTIVE RESEARCH</text>'
        )

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 268" width="100%" height="100%">
  <defs>
    <linearGradient id="rdBg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="{t['bg1']}"/>
      <stop offset="100%" stop-color="{t['bg2']}"/>
    </linearGradient>
    <linearGradient id="sweepGrad" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="{t['cyan']}" stop-opacity="0.42"/>
      <stop offset="100%" stop-color="{t['cyan']}" stop-opacity="0"/>
    </linearGradient>
    <style>
      .mono {{ font-family: 'JetBrains Mono', 'Fira Code', Consolas, monospace; }}
      .sans {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Inter, sans-serif; }}
      .sweep {{
        transform-origin: {rcx}px {rcy}px;
        animation: radarSpin 10s linear infinite;
      }}
      @keyframes radarSpin {{
        from {{ transform: rotate(0deg); }}
        to {{ transform: rotate(360deg); }}
      }}
    </style>
  </defs>

  <rect width="1200" height="268" rx="20" fill="url(#rdBg)" stroke="{t['border']}" stroke-width="1.5"/>

  <circle cx="{rcx}" cy="{rcy}" r="94" fill="{t['card']}" stroke="{t['border']}" stroke-width="1.2"/>
  <circle cx="{rcx}" cy="{rcy}" r="64" fill="none" stroke="{t['grid']}" stroke-width="1" stroke-dasharray="3 4"/>
  <circle cx="{rcx}" cy="{rcy}" r="34" fill="none" stroke="{t['grid']}" stroke-width="1" stroke-dasharray="3 4"/>
  <line x1="{rcx - 94}" y1="{rcy}" x2="{rcx + 94}" y2="{rcy}" stroke="{t['grid']}" stroke-width="1"/>
  <line x1="{rcx}" y1="{rcy - 94}" x2="{rcx}" y2="{rcy + 94}" stroke="{t['grid']}" stroke-width="1"/>

  <g class="sweep">
    <path d="M {rcx} {rcy} L {rcx + 94} {rcy} A 94 94 0 0 1 {rcx + 66.5} {rcy + 66.5} Z" fill="url(#sweepGrad)"/>
    <line x1="{rcx}" y1="{rcy}" x2="{rcx + 94}" y2="{rcy}" stroke="{t['cyan']}" stroke-width="1.8"/>
  </g>
  <circle cx="{rcx}" cy="{rcy}" r="4" fill="{t['cyan']}"/>
  {''.join(blips)}

  <text x="348" y="38" class="sans" font-size="18" font-weight="800" fill="{t['text']}">CURIOSITY RADAR — WHAT I AM EXPLORING NEXT</text>
  <text x="348" y="56" class="mono" font-size="11" fill="{t['subtext']}">Continuous student curiosity across AI agents, full-stack systems &amp; cloud architecture</text>
  {''.join(list_rows)}
</svg>'''


def build_exploration_svg(t: dict[str, str], topics: list[dict[str, Any]], profile: dict[str, Any]) -> str:
    rows = []
    is_light = t["bg1"] == THEMES["light"]["bg1"]
    for idx, topic in enumerate(topics[:8]):
        y = 113 + idx * 59
        color = topic.get("lightColor" if is_light else "color", t["cyan"])
        rows.append(
            f'<rect x="28" y="{y}" width="1144" height="49" rx="11" fill="{t["card"]}" stroke="{t["border"]}" stroke-width="1"/>'
            f'<rect x="28" y="{y}" width="4" height="49" rx="2" fill="{color}"/>'
            f'<circle cx="53" cy="{y + 24.5}" r="11" fill="{color}" fill-opacity="0.17" stroke="{color}" stroke-opacity="0.45"/>'
            f'<text x="53" y="{y + 28}" text-anchor="middle" class="mono" font-size="8.5" font-weight="700" fill="{color}">{idx + 1:02d}</text>'
            f'<text x="78" y="{y + 21}" class="sans" font-size="12.2" font-weight="750" fill="{t["text"]}">{esc(topic["label"])}</text>'
            f'<text x="78" y="{y + 38}" class="sans" font-size="10.7" fill="{t["subtext"]}">{esc(topic.get("detail", "A current learning focus."))}</text>'
            f'<text x="1148" y="{y + 28}" text-anchor="end" class="mono" font-size="8.5" font-weight="700" fill="{color}">LEARNING</text>'
        )
    height = 128 + len(rows) * 59
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 {height}" width="100%" height="100%" role="img" aria-labelledby="exploreTitle exploreDesc">
  <title id="exploreTitle">What {esc(profile['displayName'])} is exploring</title>
  <desc id="exploreDesc">Five current learning interests across AI agents, evaluation, distributed systems, and full-stack engineering.</desc>
  <defs>
    <linearGradient id="exploreBg" x1="0%" y1="0%" x2="100%" y2="100%"><stop offset="0%" stop-color="{t['bg1']}"/><stop offset="100%" stop-color="{t['bg2']}"/></linearGradient>
    <style>.mono {{ font-family: 'JetBrains Mono', Consolas, monospace; }} .sans {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Inter, sans-serif; }}</style>
  </defs>
  <rect width="1200" height="{height}" rx="20" fill="url(#exploreBg)" stroke="{t['border']}" stroke-width="1.5"/>
  <text x="28" y="39" class="mono" font-size="10" font-weight="700" letter-spacing="1" fill="{t['violet']}">{esc(profile['displayName']).upper()} • WHAT I’M EXPLORING</text>
  <text x="28" y="70" class="sans" font-size="21" font-weight="800" fill="{t['text']}">Current questions, experiments, and learning goals</text>
  {''.join(rows)}
</svg>'''


def build_footer_svg(t: dict[str, str]) -> str:
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 130" width="100%" height="100%">
  <defs>
    <linearGradient id="ftBg" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{t['bg1']}"/>
      <stop offset="50%" stop-color="{t['bg2']}"/>
      <stop offset="100%" stop-color="{t['bg1']}"/>
    </linearGradient>
    <linearGradient id="w1" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{t['orange']}" stop-opacity="0.32"/>
      <stop offset="50%" stop-color="{t['violet']}" stop-opacity="0.35"/>
      <stop offset="100%" stop-color="{t['cyan']}" stop-opacity="0.32"/>
    </linearGradient>
    <style>
      .mono {{ font-family: 'JetBrains Mono', 'Fira Code', Consolas, monospace; }}
      .wave-a {{ animation: waveA 14s linear infinite; }}
      .wave-b {{ animation: waveB 19s linear infinite; }}
      @keyframes waveA {{
        0% {{ transform: translateX(0px); }}
        100% {{ transform: translateX(-600px); }}
      }}
      @keyframes waveB {{
        0% {{ transform: translateX(-600px); }}
        100% {{ transform: translateX(0px); }}
      }}
    </style>
    <clipPath id="ftClip"><rect width="1200" height="130" rx="18"/></clipPath>
  </defs>

  <g clip-path="url(#ftClip)">
    <rect width="1200" height="130" fill="url(#ftBg)"/>
    <path class="wave-a" d="M 0 70 Q 150 35 300 70 T 600 70 T 900 70 T 1200 70 T 1500 70 T 1800 70 L 1800 130 L 0 130 Z" fill="url(#w1)"/>
    <path class="wave-b" d="M 0 85 Q 150 112 300 85 T 600 85 T 900 85 T 1200 85 T 1500 85 T 1800 85 L 1800 130 L 0 130 Z" fill="{t['violet']}" opacity="0.18"/>
  </g>
  <rect x="1" y="1" width="1198" height="128" rx="17" fill="none" stroke="{t['border']}" stroke-width="1.2"/>
  <text x="600" y="54" text-anchor="middle" class="mono" font-size="13" font-weight="700" fill="{t['text']}">BUILT WITH CURIOSITY  •  PEDAMALLU SUBRAMANYA SATVIK  •  HYDERABAD</text>
  <text x="600" y="76" text-anchor="middle" class="mono" font-size="11" fill="{t['subtext']}">Full-stack engineering • AI systems • learning in public</text>
</svg>'''


def postprocess_3d_contrib_svgs() -> None:
    """Ensure Python (#22c55e) and TypeScript (#38bdf8) are completely distinct inside profile-3d-contrib SVGs."""
    contrib_dir = ROOT / "profile-3d-contrib"
    if not contrib_dir.exists():
        return
    for svg_path in contrib_dir.glob("*.svg"):
        txt = svg_path.read_text(encoding="utf-8", errors="ignore")
        if "SATVIK_FALLBACK_3D" in txt:
            continue
        updated = txt
        updated = re.sub(r"#3572[aA]5", "#22c55e", updated)
        updated = re.sub(r"#3178[cC]6", "#38bdf8", updated)
        if updated != txt:
            svg_path.write_text(updated, encoding="utf-8")


def build_fallback_3d_skyline_svg(t: dict[str, str], weekly_commits: list[int], total_commits: int) -> str:
    bars = weekly_commits[-20:] if len(weekly_commits) >= 20 else [4, 8, 12, 6, 15, 22, 18, 10, 14, 28, 34, 25, 18, 22, 31, 19, 24, 38, 29, 36]
    max_v = max(bars) or 1
    iso_blocks = []
    origin_x, origin_y = 600, 180
    for row in range(4):
        for col in range(14):
            val = bars[(row * 5 + col) % len(bars)]
            h = 8 + (val / max_v) * 62
            ix = origin_x + (col - row) * 24 - 110
            iy = origin_y + (col + row) * 12 - 50
            w, d = 18, 9
            top_col = t["emerald"] if val > max_v * 0.65 else (t["cyan"] if val > max_v * 0.35 else t["violet"])
            left_col = t["card2"]
            right_col = t["border"]
            delay = ((col + row) * 0.14) % 3.0
            iso_blocks.append(f'''
    <g opacity="0.92">
      <polygon points="{ix},{iy-h:.1f} {ix+w},{iy+d-h:.1f} {ix},{iy+2*d-h:.1f} {ix-w},{iy+d-h:.1f}" fill="{top_col}">
        <animate attributeName="opacity" values="0.72;1;0.72" dur="4s" begin="{delay:.2f}s" repeatCount="indefinite"/>
      </polygon>
      <polygon points="{ix-w},{iy+d-h:.1f} {ix},{iy+2*d-h:.1f} {ix},{iy+2*d:.1f} {ix-w},{iy+d:.1f}" fill="{left_col}" stroke="{top_col}" stroke-width="0.6" stroke-opacity="0.45"/>
      <polygon points="{ix},{iy+2*d-h:.1f} {ix+w},{iy+d-h:.1f} {ix+w},{iy+d:.1f} {ix},{iy+2*d:.1f}" fill="{right_col}" stroke="{top_col}" stroke-width="0.6" stroke-opacity="0.35"/>
    </g>''')
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 320" width="100%" height="100%">
  <!-- SATVIK_FALLBACK_3D -->
  <rect width="1200" height="320" rx="20" fill="{t['bg1']}" stroke="{t['border']}" stroke-width="1.5"/>
  <text x="48" y="40" font-family="sans-serif" font-size="18" font-weight="800" fill="{t['text']}">3D ISOMETRIC CONTRIBUTION SKYLINE</text>
  <text x="48" y="59" font-family="monospace" font-size="11" fill="{t['subtext']}">{total_commits}+ Annual Contributions • Click to inspect interactive commit counts on hover</text>
  {''.join(iso_blocks)}
</svg>'''


def build_fallback_snake_svg(t: dict[str, str], weekly_commits: list[int]) -> str:
    cells = []
    bars = weekly_commits[-20:] if len(weekly_commits) >= 20 else [4, 8, 12, 6, 15, 22, 18, 10, 14, 28, 34, 25, 18, 22, 31, 19, 24, 38, 29, 36]
    max_v = max(bars) or 1
    for r in range(5):
        for c in range(34):
            val = bars[(r * 7 + c) % len(bars)]
            col = t["emerald"] if val > max_v * 0.68 else (t["teal"] if val > max_v * 0.4 else (t["cyan"] if val > max_v * 0.2 else t["pillBg"]))
            cx = 64 + c * 32
            cy = 72 + r * 24
            cells.append(f'<rect x="{cx}" y="{cy}" width="18" height="18" rx="4" fill="{col}" opacity="0.82"/>')
    snake_path = "M 73 81 L 1129 81 L 1129 105 L 73 105 L 73 129 L 1129 129 L 1129 153 L 73 153 L 73 177 L 1129 177"
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 220" width="100%" height="100%">
  <!-- SATVIK_FALLBACK_SNAKE -->
  <rect width="1200" height="220" rx="20" fill="{t['bg1']}" stroke="{t['border']}" stroke-width="1.5"/>
  <text x="64" y="42" font-family="monospace" font-size="13" font-weight="700" fill="{t['text']}">CONTRIBUTION SNAKE ARENA  •  <tspan fill="{t['orange']}">CLICK TO PLAY WITH ARROW KEYS →</tspan></text>
  {''.join(cells)}
  <path d="{snake_path}" fill="none" stroke="{t['violet']}" stroke-width="6" stroke-linecap="round" stroke-linejoin="round" stroke-dasharray="140 5000">
    <animate attributeName="stroke-dashoffset" from="5140" to="0" dur="14s" repeatCount="indefinite"/>
  </path>
  <circle r="7" fill="{t['amber']}">
    <animateMotion dur="14s" repeatCount="indefinite" path="{snake_path}"/>
  </circle>
</svg>'''


def classify_repo(repo: dict[str, Any], flagship_by_repo: dict[str, dict[str, Any]] | None = None) -> str:
    if flagship_by_repo and repo.get("name") in flagship_by_repo:
        cat = (flagship_by_repo[repo["name"]].get("category") or "").lower()
        if "genai" in cat or "agent" in cat:
            return "GenAI & Multi-Agent"
        if "full-stack" in cat or "saas" in cat or "commerce" in cat or "internship" in cat:
            return "Full-Stack & SaaS"
    text = f"{repo.get('name', '')} {repo.get('description', '')} {' '.join(repo.get('topics', []))}".lower()
    if re.search(r"\b(agent|agents|swarm|ai|genai|rag|llm|langgraph|langchain|langsmith|dspy|blueprint|whatsapp|prompt|asterline)\b", text):
        return "GenAI & Multi-Agent"
    if re.search(r"\b(hotel|hotels|commerce|nune|angular|dashboard|amazon|career|skillspark|startup|travel|portfolio|next)\b", text):
        return "Full-Stack & SaaS"
    return "Backend, Java & Systems"


def discover_extra_featured(repos: list[dict[str, Any]], config: dict[str, Any]) -> list[dict[str, Any]]:
    known = {p["repoName"] for p in config["featuredProjects"] if p.get("repoName")}
    excludes = set(config.get("excludeRepos", []))
    extras = []
    for r in repos:
        if r["fork"] or r["private"] or r["name"] in excludes or r["name"] in known:
            continue
        topics = {tp.lower() for tp in r.get("topics", [])}
        if "featured" in topics or "flagship" in topics:
            extras.append({
                "id": r["name"].lower().replace("_", "-"),
                "repoName": r["name"],
                "title": r["name"].replace("-", " ").title(),
                "subtitle": r.get("primary_lang") or "Auto-Promoted Build",
                "description": r.get("description") or "Newly shipped project auto-promoted via GitHub topic.",
                "category": classify_repo(r),
                "status": "LIVE" if r.get("homepage") else "SHIPPED",
                "statusColor": "emerald" if r.get("homepage") else "cyan",
                "url": r.get("homepage") or r["url"],
                "repoUrl": r["url"],
                "stack": [k for k in list((r.get("languages") or {}).keys())[:4]] or ["Code"],
                "accent": "#38bdf8",
                "year": (r.get("pushed_at") or "")[:7],
                "sparkline": [20, 35, 50, 62, 74, 86, 95],
            })
    return extras


def aggregate_languages(repos: list[dict[str, Any]]) -> dict[str, int]:
    totals: dict[str, int] = {}
    for r in repos:
        if r.get("fork"):
            continue
        for k, v in (r.get("languages") or {}).items():
            totals[k] = totals.get(k, 0) + int(v)
    return totals


def picture_tag(rel_dark: str, rel_light: str, alt: str, width: str = "100%") -> str:
    return (
        f'<picture>\n'
        f'  <source media="(prefers-color-scheme: dark)" srcset="{rel_dark}">\n'
        f'  <source media="(prefers-color-scheme: light)" srcset="{rel_light}">\n'
        f'  <img src="{rel_dark}" alt="{esc(alt)}" width="{width}">\n'
        f'</picture>'
    )


def render_readme(config: dict[str, Any], flagships: list[dict[str, Any]], repos: list[dict[str, Any]], metrics: dict[str, Any]) -> str:
    prof = config["profile"]
    soc = prof["socials"]
    base_pages = soc["pages"].rstrip("/")
    excludes = set(config.get("excludeRepos", []))
    known_flagship_repos = {p["repoName"] for p in flagships if p.get("repoName")}

    bento_rows = []
    for i in range(0, len(flagships), 2):
        pair = flagships[i : i + 2]
        cells = []
        for p in pair:
            cid = p["id"]
            href = p.get("url") or p.get("repoUrl") or soc["github"]
            pic = (
                f'<picture>'
                f'<source media="(prefers-color-scheme: dark)" srcset="./assets/cards/card-{cid}-dark.svg">'
                f'<source media="(prefers-color-scheme: light)" srcset="./assets/cards/card-{cid}-light.svg">'
                f'<img src="./assets/cards/card-{cid}-dark.svg" alt="{esc(p["title"])}" width="430">'
                f'</picture>'
            )
            cells.append(f'<td align="center" width="50%"><a href="{esc(href)}">{pic}</a></td>')
        if len(cells) == 1:
            cells.append('<td width="50%"></td>')
        bento_rows.append("<tr>\n" + "\n".join(cells) + "\n</tr>")
    bento_table = "<table>\n" + "\n".join(bento_rows) + "\n</table>"

    flagship_by_repo = {p["repoName"]: p for p in flagships if p.get("repoName")}
    desc_overrides = config.get("repoDescriptions", {})
    grouped: dict[str, list[str]] = {"GenAI & Multi-Agent": [], "Full-Stack & SaaS": [], "Backend, Java & Systems": []}
    for r in repos:
        if r["fork"] or r["private"] or r["name"] in excludes:
            continue
        cat = classify_repo(r, flagship_by_repo)
        lang = r.get("primary_lang") or "Multi"
        stars = f"⭐ {r['stars']}" if r.get("stars", 0) > 0 else ""
        live = f" • [Live Demo]({r['homepage']})" if r.get("homepage") else ""
        tag = " *(Featured)*" if r["name"] in known_flagship_repos else ""
        desc = (
            (r.get("description") or "").strip()
            or (flagship_by_repo.get(r["name"], {}).get("description") or "").strip()
            or desc_overrides.get(r["name"], "").strip()
            or "Engineering repository"
        )
        grouped[cat].append(f"- **[{r['name']}]({r['url']})**{tag} — `{lang}` {stars}{live}  \n  _{desc}_")

    client_flagships = [
        f"- **{p['title']}** (`{p['category']}`) — {', '.join(f'`{s}`' for s in p['stack'])}"
        + (f" • [Live Platform]({p['url']})" if p.get("url") and not p["url"].startswith("https://github.com/satvik310706") else "")
        + f"  \n  _{p['description']}_"
        for p in flagships if not p.get("repoName")
    ]
    local_rows = client_flagships + [
        f"- **{p['title']}** (`{p['category']}`) — {', '.join(f'`{s}`' for s in p['stack'])}  \n  _{p['description']}_"
        for p in config.get("additionalLocalAndTeamProjects", [])
    ]

    updated_date = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    daily_pulse_block = ""
    if README_PATH.exists():
        existing_readme = README_PATH.read_text(encoding="utf-8", errors="ignore")
        m_pulse = re.search(
            r"<!-- DAILY-PULSE:START -->.*?<!-- DAILY-PULSE:END -->",
            existing_readme,
            flags=re.DOTALL,
        )
        if m_pulse:
            daily_pulse_block = m_pulse.group(0)
    if not daily_pulse_block:
        try:
            import update_daily_readme
            daily_pulse_block = update_daily_readme.build_daily_pulse_block(config, slot="morning")
        except Exception:
            daily_pulse_block = (
                "<!-- DAILY-PULSE:START -->\n"
                f"<sub>🕒 Daily Pulse initialized: <code>{updated_date}</code></sub>\n"
                "<!-- DAILY-PULSE:END -->"
            )

    vault_md = "\n".join([
        "<details>",
        f"<summary><b>🚀 Explore Full Auto-Synced Project Catalog ({metrics['total_repos']} Repositories + Client &amp; BITS Labs) — Click to Expand</b></summary>",
        "",
        "#### 🧠 GenAI, RAG & Multi-Agent Systems",
        *(grouped["GenAI & Multi-Agent"] or ["- _New AI builds appear here automatically._"]),
        "",
        "#### 🌐 Full-Stack SaaS, E-Commerce & Web Platforms",
        *(grouped["Full-Stack & SaaS"] or ["- _New web builds appear here automatically._"]),
        "",
        "#### ⚙️ Backend APIs, Java & Core Engineering",
        *(grouped["Backend, Java & Systems"] or ["- _New backend builds appear here automatically._"]),
        "",
        "#### 🛠️ Production Client, Mobile & Academic Systems",
        *local_rows,
        "",
        "</details>",
    ])

    skills_markdown = "\n\n".join(
        f"#### {group['title']}\n" + ", ".join(f"`{item}`" for item in group.get("items", []))
        for group in config.get("technicalSkills", [])
    )

    readme = f'''<div align="center">

<!-- PERSONAL PROFILE HERO -->
<a href="{esc(base_pages)}/#about">
{picture_tag("./assets/hero-dark.svg", "./assets/hero-light.svg", "Pedamallu Satvik — education, current role, location, and learning interests")}
</a>

<br/>

<!-- ACTION COMMAND BAR -->
<a href="{esc(base_pages)}/#skills">
  <img src="https://img.shields.io/badge/Explore%20My%20Skills-%E2%86%97%20Search%20%26%20Drag-0ea5e9?style=for-the-badge" alt="Explore and build a skills toolkit"/>
</a>
<a href="{esc(soc['portfolio'])}">
  <img src="https://img.shields.io/badge/Portfolio-glittery--brioche-a855f7?style=for-the-badge&logo=netlify&logoColor=white" alt="Portfolio"/>
</a>
<a href="{esc(soc['linkedin'])}">
  <img src="https://img.shields.io/badge/LinkedIn-Pedamallu%20Satvik-0A66C2?style=for-the-badge&logo=linkedin&logoColor=white" alt="LinkedIn"/>
</a>
<a href="{esc(soc['email'])}">
  <img src="https://img.shields.io/badge/Email-satvikramanujam%40gmail.com-38bdf8?style=for-the-badge&logo=gmail&logoColor=white" alt="Email"/>
</a>
<a href="{esc(soc['instagram'])}">
  <img src="https://img.shields.io/badge/Instagram-%40sath__vik____18-E4405F?style=for-the-badge&logo=instagram&logoColor=white" alt="Instagram"/>
</a>

</div>

---

### 💡 About Me — Curious Student & Systems Builder

> **"Always curious to understand how AI agents think, how backends scale under real traffic, and how interfaces feel alive."**

- 🎓 **BSc Computer Science @ BITS Pilani** (`2024 – Present`) & Full-Stack Engineering @ **NIAT**, Hyderabad
- 💼 **Full-Stack Developer Intern — Angular & FastAPI** — shipped production dashboards, auth systems, async APIs & real-world client commerce platforms
- 🧠 **Generative AI & Agents** — exploring **LLMs, prompt engineering, LangChain, LangGraph, DSPy, RAG, AI agents, MCP, Gemini API, Groq API, Hugging Face, embeddings & vector databases**
- 🧩 **Full-Stack Engineering** — building across **Angular, React, Next.js, FastAPI, Flask, Node.js, Spring Boot fundamentals, PostgreSQL, MySQL, MongoDB, Redis, Docker, Git & CI/CD fundamentals**

---

### 🧰 Technical Skills — Search, Explore & Build a Toolkit

<div align="center">
<a href="{esc(base_pages)}/#skills">
{picture_tag("./assets/skills-dark.svg", "./assets/skills-light.svg", "Pedamallu Satvik’s technical skills across ten labeled areas")}
</a>
<br/>
<sub><i>Click to open the live skills explorer. Search and filter skills, then click or drag them into a personal toolkit →</i></sub>
</div>

<details>
<summary><b>Open the complete skills list</b></summary>

{skills_markdown}

</details>

---

### ⏳ Journey Timeline — From First Code to 7-Agent AI Swarms

<div align="center">
<a href="{esc(base_pages)}/#journey">
{picture_tag("./assets/timeline-dark.svg", "./assets/timeline-light.svg", "Slow-Motion Engineering Journey Timeline")}
</a>
</div>

---

### 🚀 Flagship Systems & Production Builds *(Click Any Card to Explore)*

<!-- AUTO-PROJECTS:START -->
<div align="center">
{bento_table}
</div>

<br/>

{vault_md}
<!-- AUTO-PROJECTS:END -->

---

### 🔎 What I’m Exploring — Learning in Public

<div align="center">
  {picture_tag("./assets/exploration-dark.svg", "./assets/exploration-light.svg", "Pedamallu Satvik’s current learning interests in AI, distributed systems, and full-stack engineering")}
</div>

---

### ⚡ Daily Engineering Pulse *(Auto-Updated 2× Daily)*

{daily_pulse_block}

<div align="center">
{picture_tag("./assets/footer-dark.svg", "./assets/footer-light.svg", "Animated Neural Wave Footer")}
</div>

<p align="center">
  <sub>⚡ Profile, projects, skills, and exploration notes are kept current with GitHub Actions • Last generated: <code>{updated_date}</code> • Tag any new repo with <code>featured</code> to auto-promote it.</sub>
</p>
'''
    return readme


def write_docs_data(
    config: dict[str, Any],
    flagships: list[dict[str, Any]],
    metrics: dict[str, Any],
) -> None:
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    payload = {
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "profile": config["profile"],
        "metrics": metrics,
        "flagships": flagships,
        "additionalProjects": config.get("additionalLocalAndTeamProjects", []),
        "timeline": config["timeline"],
        "technicalSkills": config.get("technicalSkills", []),
        "curiosityTopics": config.get("curiosityTopics", []),
    }
    (DOCS_DIR / "data.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--offline", action="store_true", help="Use cached GitHub snapshot without network calls")
    args = parser.parse_args()

    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    username = config["profile"]["username"]
    gh_data = load_github_data(username, offline=args.offline)
    repos = gh_data["repos"]

    extra_featured = discover_extra_featured(repos, config)
    flagships = list(config["featuredProjects"]) + extra_featured
    metrics = {
        "total_repos": gh_data["total_repos"],
        "total_contributions": gh_data["total_contributions"],
        "flagship_count": len(flagships) + len(config.get("additionalLocalAndTeamProjects", [])),
    }

    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    CARDS_DIR.mkdir(parents=True, exist_ok=True)

    latest_repo = next((r for r in repos if not r["fork"] and not r["private"] and r["name"] not in set(config.get("excludeRepos", []))), None)

    for theme_name, theme in THEMES.items():
        (ASSETS_DIR / f"hero-{theme_name}.svg").write_text(build_hero_svg(theme, config["profile"], metrics, config.get("curiosityTopics", [])), encoding="utf-8")
        (ASSETS_DIR / f"skills-{theme_name}.svg").write_text(build_skills_svg(theme, config["profile"], config.get("technicalSkills", [])), encoding="utf-8")
        (ASSETS_DIR / f"timeline-{theme_name}.svg").write_text(build_timeline_svg(theme, config["timeline"], latest_repo), encoding="utf-8")
        (ASSETS_DIR / f"exploration-{theme_name}.svg").write_text(build_exploration_svg(theme, config.get("curiosityTopics", []), config["profile"]), encoding="utf-8")
        (ASSETS_DIR / f"footer-{theme_name}.svg").write_text(build_footer_svg(theme), encoding="utf-8")

        for idx, proj in enumerate(flagships):
            (CARDS_DIR / f"card-{proj['id']}-{theme_name}.svg").write_text(build_project_card_svg(theme, proj, idx), encoding="utf-8")

    readme_text = render_readme(config, flagships, repos, metrics)
    README_PATH.write_text(readme_text, encoding="utf-8")
    write_docs_data(config, flagships, metrics)
    print(f"Generated the personal profile, skills and exploration SVGs, {len(flagships)} project cards, README.md, and docs/data.json.")


if __name__ == "__main__":
    main()
