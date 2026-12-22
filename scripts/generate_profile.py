#!/usr/bin/env python3
"""
Satvik GitHub Profile Generator (100% Python Standard Library)
-------------------------------------------------------------
Fetches live GitHub repository & contribution data (GraphQL when authenticated,
REST + public calendar + local snapshot fallback), merges with projects.config.json,
generates Orange-Lit Black Hole 3D, synchronized 1-2-3 intersecting Heartbeat ECG,
slow-motion Timeline, 3D Orbiting Tech Constellation, Language Telemetry & Clickable
Project Bento SVGs for Dark and Light GitHub themes, post-processes 3D Skyline
colors so Python & TypeScript are completely distinct, updates README.md, and
writes docs/data.json (including 365-day daily commit counts for the interactive
Playable Snake & Interactive 3D Isometric Skyline).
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
    # 8 evenly phase-spaced spiraling tech nodes with uniform duration so they never collide or clip.
    tech_stream = [
        ("TypeScript", "#38bdf8"),
        ("Python", "#22c55e"),
        ("FastAPI", "#2dd4bf"),
        ("LangChain", "#facc15"),
        ("LangGraph", "#fb923c"),
        ("FastMCP", "#a855f7"),
        ("Angular", "#f43f5e"),
        ("DSPy", "#06b6d4"),
    ]
    dur = 16.0

    spiral_nodes = []
    for idx, (label, col) in enumerate(tech_stream):
        begin_offset = idx * (dur / len(tech_stream))
        steps = 28
        pts = []
        scales = []
        ops = []
        start_ang = idx * (2.0 * math.pi / len(tech_stream))
        for i in range(steps + 1):
            u = i / steps
            r = 152.0 * (1.0 - 0.72 * (u ** 0.85))
            ang = start_ang + u * 2.1 * math.pi * 2.0
            sx = math.cos(ang) * r
            sy = math.sin(ang) * r * 0.56  # tilted perspective spiral
            pts.append(f"{sx:.1f},{sy:.1f}")
            sc = max(0.28, 1.0 - 0.72 * (u ** 1.3))
            scales.append(f"{sc:.2f}")
            op = min(1.0, u * 4.5) * (1.0 - max(0.0, (u - 0.72) / 0.28))
            ops.append(f"{op:.2f}")
        path_d = "M " + " L ".join(pts)
        pw = max(56, len(label) * 6.4 + 16)
        key_times = ";".join(f"{k/steps:.3f}" for k in range(steps + 1))

        spiral_nodes.append(f'''
      <g opacity="0">
        <animateMotion dur="{dur:.1f}s" begin="-{begin_offset:.1f}s" repeatCount="indefinite" path="{path_d}"/>
        <animate attributeName="opacity" values="{";".join(ops)}" keyTimes="{key_times}" dur="{dur:.1f}s" begin="-{begin_offset:.1f}s" repeatCount="indefinite"/>
        <g>
          <animateTransform attributeName="transform" type="scale" values="{";".join(scales)}" keyTimes="{key_times}" dur="{dur:.1f}s" begin="-{begin_offset:.1f}s" repeatCount="indefinite"/>
          <rect x="{-pw/2:.1f}" y="-10" width="{pw:.1f}" height="20" rx="10" fill="{t['card']}" stroke="{col}" stroke-width="1.2"/>
          <circle cx="{-pw/2 + 8:.1f}" cy="0" r="2.5" fill="{col}"/>
          <text x="4" y="3.5" text-anchor="middle" class="mono" font-size="9.2" font-weight="700" fill="{t['text']}">{esc(label)}</text>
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


def build_hero_svg(t: dict[str, str], profile: dict[str, Any], metrics: dict[str, Any]) -> str:
    blackhole = build_blackhole_elements(956, 195, t)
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
    skill_domains = metrics.get("skill_domains", 10)
    skill_count = metrics.get("skill_count", 77)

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

  <!-- Top Profile Badge -->
  <rect x="48" y="38" width="374" height="30" rx="15" fill="{t['card']}" stroke="{t['border']}" stroke-width="1"/>
  <circle cx="66" cy="53" r="4.5" fill="{t['orange']}" class="pulse-dot"/>
  <text x="80" y="57.5" class="mono" font-size="11.2" font-weight="600" fill="{t['subtext']}">BITS PILANI BSc CS × NIAT  •  HYDERABAD, INDIA</text>

  <!-- Profile Subline -->
  <text x="50" y="96" class="mono" font-size="13" fill="{t['orange']}">&gt; <tspan fill="{t['subtext']}">full-stack developer  •  backend engineering  •  generative ai</tspan></text>

  <!-- Main Name -->
  <text x="48" y="148" class="sans" font-size="46" font-weight="800" fill="url(#titleGrad)" letter-spacing="-0.5">{esc(profile['displayName'])}</text>
  <text x="50" y="178" class="sans" font-size="15.5" font-weight="500" fill="{t['text']}">Angular &amp; FastAPI Developer Intern  •  Building AI Agents &amp; Web Platforms</text>

  <!-- Animated Cycling Focus Strip -->
  <rect x="48" y="194" width="676" height="36" rx="10" fill="{t['card']}" stroke="{t['border']}" stroke-width="1"/>
  <g class="cycle-1">
    <text x="64" y="216.5" class="mono" font-size="11.8" fill="{t['cyan']}">Currently: <tspan fill="{t['text']}">FastAPI &amp; Angular Intern — Async APIs, Auth &amp; Dashboards</tspan></text>
  </g>
  <g class="cycle-2">
    <text x="64" y="216.5" class="mono" font-size="11.8" fill="{t['orange']}">Exploring: <tspan fill="{t['text']}">LangChain · LangGraph · FastMCP · DSPy · Hybrid RAG &amp; Evals</tspan></text>
  </g>
  <g class="cycle-3">
    <text x="64" y="216.5" class="mono" font-size="11.8" fill="{t['emerald']}">Shipped: <tspan fill="{t['text']}">TSport · Telangana Boat · Poornami Hotels · MyHostel · Om Naturals</tspan></text>
  </g>

  <!-- 4 Portfolio Stat Cards -->
  <g transform="translate(48, 246)">
    <rect x="0" y="0" width="160" height="86" rx="12" fill="{t['card']}" stroke="{t['border']}" stroke-width="1"/>
    <text x="16" y="22" class="mono" font-size="10" font-weight="600" fill="{t['muted']}">REPOSITORIES</text>
    <text x="16" y="51" class="sans" font-size="25" font-weight="800" fill="{t['cyan']}">{total_repos}+</text>
    <text x="16" y="72" class="mono" font-size="10.2" fill="{t['subtext']}">Public &amp; Client</text>

    <rect x="172" y="0" width="160" height="86" rx="12" fill="{t['card']}" stroke="{t['border']}" stroke-width="1"/>
    <text x="188" y="22" class="mono" font-size="10" font-weight="600" fill="{t['muted']}">ANNUAL COMMITS</text>
    <text x="188" y="51" class="sans" font-size="25" font-weight="800" fill="{t['emerald']}">{total_commits}+</text>
    <text x="188" y="72" class="mono" font-size="10.2" fill="{t['subtext']}">GitHub Activity</text>

    <rect x="344" y="0" width="160" height="86" rx="12" fill="{t['card']}" stroke="{t['border']}" stroke-width="1"/>
    <text x="360" y="22" class="mono" font-size="10" font-weight="600" fill="{t['muted']}">SHIPPED WORK</text>
    <text x="360" y="51" class="sans" font-size="25" font-weight="800" fill="{t['violet']}">{flagships_count}+</text>
    <text x="360" y="72" class="mono" font-size="10.2" fill="{t['subtext']}">Web, Mobile &amp; AI</text>

    <rect x="516" y="0" width="160" height="86" rx="12" fill="{t['card']}" stroke="{t['border']}" stroke-width="1"/>
    <text x="532" y="22" class="mono" font-size="10" font-weight="600" fill="{t['muted']}">SKILL DOMAINS</text>
    <text x="532" y="51" class="sans" font-size="25" font-weight="800" fill="{t['orange']}">{skill_domains}</text>
    <text x="532" y="72" class="mono" font-size="10.2" fill="{t['subtext']}">{skill_count} Skills &amp; Tools</text>
  </g>

  <rect x="56" y="343" width="160" height="2" rx="1" fill="{t['orange']}" class="scanline"/>
  <text x="56" y="362" class="mono" font-size="11" fill="{t['muted']}">"{esc(profile['bioManifesto'])}"</text>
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
  <text x="44" y="38" class="sans" font-size="18" font-weight="800" fill="{t['text']}">EXPERIENCE &amp; LEARNING JOURNEY</text>
  <text x="44" y="56" class="mono" font-size="11" fill="{t['subtext']}">BITS Pilani foundations, internship work, client builds &amp; AI systems • Auto-updates with new repositories</text>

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
        (96, 48, -12, 24, [("LangGraph", 0.0), ("FastMCP", 0.2), ("LangChain", 0.4), ("DSPy", 0.6), ("LangSmith", 0.8)], t["cyan"]),
        (174, 88, 9, 36, [("FastAPI", 0.05), ("Angular", 0.25), ("Next.js", 0.45), ("React", 0.65), ("Flutter", 0.85)], t["violet"]),
        (258, 134, -5, 52, [("Docker", 0.08), ("AWS", 0.25), ("PostgreSQL", 0.41), ("Redis", 0.58), ("MongoDB", 0.75), ("Celery", 0.91)], t["emerald"]),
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
  <text x="44" y="38" class="sans" font-size="18" font-weight="800" fill="{t['text']}">TECHNOLOGY ECOSYSTEM &amp; FOCUS AREAS</text>
  <text x="44" y="56" class="mono" font-size="11" fill="{t['subtext']}">Core stacks across Generative AI, Full-Stack Web &amp; Mobile, Cloud &amp; Distributed Systems</text>

  <circle cx="{cx}" cy="{cy}" r="110" fill="url(#sunGlow)"/>
  <circle cx="{cx}" cy="{cy}" r="42" fill="{t['card2']}" stroke="{t['orange']}" stroke-width="2">
    <animate attributeName="r" values="40;44;40" dur="4s" repeatCount="indefinite"/>
  </circle>
  <text x="{cx}" y="{cy - 4}" text-anchor="middle" class="mono" font-size="10.5" font-weight="700" fill="{t['orange']}">SATVIK</text>
  <text x="{cx}" y="{cy + 12}" text-anchor="middle" class="mono" font-size="9.5" fill="{t['subtext']}">CS • AI</text>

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
  <text x="48" y="38" class="sans" font-size="18" font-weight="800" fill="{t['text']}">LANGUAGE BREAKDOWN &amp; RUNTIMES</text>
  <text x="48" y="56" class="mono" font-size="11" fill="{t['subtext']}">TypeScript (Cyan) vs Python (Emerald) • Public repositories plus mobile, data &amp; systems stacks</text>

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


def build_radar_svg(t: dict[str, str], topics: list[dict[str, Any]]) -> str:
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

  <text x="348" y="38" class="sans" font-size="18" font-weight="800" fill="{t['text']}">CURRENTLY EXPLORING</text>
  <text x="348" y="56" class="mono" font-size="11" fill="{t['subtext']}">Focus areas I am actively building, researching, and deepening next</text>
  {''.join(list_rows)}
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
  <text x="600" y="54" text-anchor="middle" class="mono" font-size="13" font-weight="700" fill="{t['text']}">PEDAMALLU SUBRAMANYA SATVIK  •  BITS PILANI BSc CS  •  HYDERABAD</text>
  <text x="600" y="76" text-anchor="middle" class="mono" font-size="11" fill="{t['subtext']}">Full-Stack Developer  •  Generative AI  •  Backend &amp; Distributed Systems</text>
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
  <text x="48" y="40" font-family="sans-serif" font-size="18" font-weight="800" fill="{t['text']}">CONTRIBUTION ACTIVITY SKYLINE</text>
  <text x="48" y="59" font-family="monospace" font-size="11" fill="{t['subtext']}">{total_commits}+ Annual Contributions • Click to inspect exact daily commit dates &amp; counts</text>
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
  <text x="64" y="42" font-family="monospace" font-size="13" font-weight="700" fill="{t['text']}">CONTRIBUTION ACTIVITY  •  <tspan fill="{t['orange']}">CLICK TO EXPLORE INTERACTIVELY →</tspan></text>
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
    return "Backend APIs & Core Systems"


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


# ---------------------------------------------------------------------------
# Technical Skills Matrix (Replaces Heartbeat ECG)
# ---------------------------------------------------------------------------
def skill_category_icon(icon_name: str, color: str) -> str:
    """Crisp 24x24 Lucide-style inline SVG vector icons scaled neatly inside a 34x34 badge."""
    paths = {
        "code": f'<polyline points="16 18 22 12 16 6" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/><polyline points="8 6 2 12 8 18" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>',
        "layout": f'<rect x="3" y="3" width="18" height="18" rx="2" fill="none" stroke="{color}" stroke-width="2"/><line x1="3" y1="9" x2="21" y2="9" stroke="{color}" stroke-width="2"/><line x1="9" y1="21" x2="9" y2="9" stroke="{color}" stroke-width="2"/>',
        "server": f'<rect x="2" y="3" width="20" height="8" rx="2" fill="none" stroke="{color}" stroke-width="2"/><rect x="2" y="13" width="20" height="8" rx="2" fill="none" stroke="{color}" stroke-width="2"/><circle cx="6" cy="7" r="1" fill="{color}"/><circle cx="6" cy="17" r="1" fill="{color}"/>',
        "coffee": f'<path d="M17 8h1a4 4 0 0 1 0 8h-1" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round"/><path d="M3 8h14v7a4 4 0 0 1-4 4H7a4 4 0 0 1-4-4Z" fill="none" stroke="{color}" stroke-width="2" stroke-linejoin="round"/><line x1="6" y1="2" x2="6" y2="5" stroke="{color}" stroke-width="2" stroke-linecap="round"/><line x1="10" y1="2" x2="10" y2="5" stroke="{color}" stroke-width="2" stroke-linecap="round"/><line x1="14" y1="2" x2="14" y2="5" stroke="{color}" stroke-width="2" stroke-linecap="round"/>',
        "database": f'<ellipse cx="12" cy="5" rx="8" ry="3" fill="none" stroke="{color}" stroke-width="2"/><path d="M4 5v14c0 1.66 3.58 3 8 3s8-1.34 8-3V5" fill="none" stroke="{color}" stroke-width="2"/><path d="M4 12c0 1.66 3.58 3 8 3s8-1.34 8-3" fill="none" stroke="{color}" stroke-width="2"/>',
        "sparkles": f'<path d="M12 3l1.9 5.8L20 11l-6.1 2.2L12 19l-1.9-5.8L4 11l6.1-2.2Z" fill="none" stroke="{color}" stroke-width="1.9" stroke-linejoin="round"/><circle cx="19" cy="5" r="1.3" fill="{color}"/><circle cx="5" cy="19" r="1.3" fill="{color}"/>',
        "cloud": f'<path d="M17.5 19H9a5 5 0 0 1-.8-9.9A6 6 0 0 1 19.8 11a4 4 0 0 1-2.3 8Z" fill="none" stroke="{color}" stroke-width="2" stroke-linejoin="round"/>',
        "network": f'<circle cx="12" cy="5" r="2.5" fill="none" stroke="{color}" stroke-width="2"/><circle cx="5" cy="18" r="2.5" fill="none" stroke="{color}" stroke-width="2"/><circle cx="19" cy="18" r="2.5" fill="none" stroke="{color}" stroke-width="2"/><line x1="10.8" y1="7.2" x2="6.2" y2="15.8" stroke="{color}" stroke-width="1.8"/><line x1="13.2" y1="7.2" x2="17.8" y2="15.8" stroke="{color}" stroke-width="1.8"/><line x1="7.5" y1="18" x2="16.5" y2="18" stroke="{color}" stroke-width="1.8"/>',
        "chart": f'<line x1="4" y1="20" x2="20" y2="20" stroke="{color}" stroke-width="2" stroke-linecap="round"/><rect x="5" y="12" width="3" height="8" rx="0.8" fill="{color}" opacity="0.85"/><rect x="10.5" y="8" width="3" height="12" rx="0.8" fill="{color}" opacity="0.92"/><rect x="16" y="4" width="3" height="16" rx="0.8" fill="{color}"/>',
        "cpu": f'<rect x="6" y="6" width="12" height="12" rx="2" fill="none" stroke="{color}" stroke-width="2"/><rect x="9.5" y="9.5" width="5" height="5" rx="0.8" fill="{color}" opacity="0.8"/><path d="M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4" stroke="{color}" stroke-width="1.8" stroke-linecap="round"/>',
        "layers": f'<polygon points="12 2 2 7 12 12 22 7 12 2" fill="none" stroke="{color}" stroke-width="2" stroke-linejoin="round"/><polyline points="2 12 12 17 22 12" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/><polyline points="2 17 12 22 22 17" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>',
    }
    return paths.get(icon_name, paths["code"])


def build_skills_matrix_svg(t: dict[str, str], technical_skills: list[dict[str, Any]], theme_name: str = "dark") -> str:
    """Renders all 10 technical skill categories and every skill chip cleanly for Dark & Light GitHub themes."""
    light_accents = {
        "#38bdf8": "#0369a1",
        "#f43f5e": "#be123c",
        "#22c55e": "#15803d",
        "#f97316": "#c2410c",
        "#a855f7": "#7e22ce",
        "#2dd4bf": "#0f766e",
        "#06b6d4": "#0e7490",
        "#f59e0b": "#b45309",
        "#ec4899": "#be185d",
        "#818cf8": "#4338ca",
    }
    col_w = 548
    gap_x = 24
    margin_x = 40
    top_y = 86
    gap_y = 14
    inner_pad = 16
    chip_h = 24
    chip_gap_x = 7
    chip_gap_y = 7
    header_h = 62

    def layout_chips(items: list[str]) -> tuple[list[tuple[str, int, int, int]], int]:
        max_line_w = col_w - inner_pad * 2
        cx, cy = 0, 0
        placed: list[tuple[str, int, int, int]] = []
        for label in items:
            pw = min(max_line_w, max(54, int(len(label) * 6.45 + 26)))
            if cx > 0 and cx + pw > max_line_w:
                cx = 0
                cy += chip_h + chip_gap_y
            placed.append((label, cx, cy, pw))
            cx += pw + chip_gap_x
        total_chips_h = cy + chip_h if placed else 0
        return placed, total_chips_h

    total_skills = sum(len(cat.get("items", [])) for cat in technical_skills)
    cards_svg: list[str] = []
    cur_y = top_y

    for row_idx in range(0, len(technical_skills), 2):
        pair = technical_skills[row_idx : row_idx + 2]
        layouts = [layout_chips(cat.get("items", [])) for cat in pair]
        row_h = max(header_h + h + 16 for _, h in layouts)

        for col_idx, (cat, (placed, _)) in enumerate(zip(pair, layouts)):
            x = margin_x + col_idx * (col_w + gap_x)
            y = cur_y
            raw_col = cat.get("color") or t["cyan"]
            col = light_accents.get(raw_col.lower(), raw_col) if theme_name == "light" else raw_col
            count_txt = f"{len(cat.get('items', []))} skills"
            summary = (cat.get("summary") or "")[:68]
            icon_markup = skill_category_icon(cat.get("icon", "code"), col)
            delay = f"{(row_idx + col_idx) * 0.35:.2f}s"

            chips_markup = []
            for label, ox, oy, pw in placed:
                px = x + inner_pad + ox
                py = y + header_h + oy
                chips_markup.append(
                    f'<rect x="{px}" y="{py}" width="{pw}" height="{chip_h}" rx="7" fill="{t["pillBg"]}" stroke="{t["border"]}" stroke-width="0.9"/>'
                    f'<circle cx="{px + 9.5}" cy="{py + chip_h / 2:.1f}" r="2.6" fill="{col}"/>'
                    f'<text x="{px + 17.5}" y="{py + 15.5}" class="mono" font-size="10.1" font-weight="600" fill="{t["pillText"]}">{esc(label)}</text>'
                )

            cards_svg.append(f'''
  <g>
    <rect x="{x}" y="{y}" width="{col_w}" height="{row_h}" rx="14" fill="{t['card']}" stroke="{t['border']}" stroke-width="1.2"/>
    <rect x="{x + 16}" y="{y}" width="110" height="3" rx="1.5" fill="{col}" opacity="0.9"/>
    <rect x="{x + 16}" y="{y + 15}" width="34" height="34" rx="9" fill="{t['pillBg']}" stroke="{col}" stroke-width="1" stroke-opacity="0.55"/>
    <g transform="translate({x + 22}, {y + 21}) scale(0.92)">{icon_markup}</g>
    <text x="{x + 62}" y="{y + 30}" class="sans" font-size="14" font-weight="800" fill="{t['text']}">{esc(cat['category'])}</text>
    <text x="{x + 62}" y="{y + 46}" class="mono" font-size="10" fill="{t['subtext']}">{esc(summary)}</text>
    <rect x="{x + col_w - 78}" y="{y + 19}" width="62" height="20" rx="10" fill="{t['pillBg']}" stroke="{col}" stroke-width="0.85" stroke-opacity="0.55"/>
    <text x="{x + col_w - 47}" y="{y + 32.5}" text-anchor="middle" class="mono" font-size="9.5" font-weight="700" fill="{col}">
      {esc(count_txt)}
      <animate attributeName="opacity" values="0.82;1;0.82" dur="5s" begin="{delay}" repeatCount="indefinite"/>
    </text>
    {''.join(chips_markup)}
  </g>''')

        cur_y += row_h + gap_y

    total_h = cur_y + 18
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 {total_h}" width="100%" height="100%">
  <defs>
    <linearGradient id="skBg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="{t['bg1']}"/>
      <stop offset="55%" stop-color="{t['bg2']}"/>
      <stop offset="100%" stop-color="{t['bg3']}"/>
    </linearGradient>
    <pattern id="skDots" width="28" height="28" patternUnits="userSpaceOnUse">
      <circle cx="2" cy="2" r="0.9" fill="{t['grid']}" opacity="0.45"/>
    </pattern>
    <style>
      .mono {{ font-family: 'JetBrains Mono', 'Fira Code', Consolas, monospace; }}
      .sans {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Inter, sans-serif; }}
    </style>
  </defs>

  <rect width="1200" height="{total_h}" rx="20" fill="url(#skBg)"/>
  <rect width="1200" height="{total_h}" rx="20" fill="url(#skDots)" opacity="0.6"/>
  <rect x="1" y="1" width="1198" height="{total_h - 2}" rx="19" fill="none" stroke="{t['border']}" stroke-width="1.5"/>

  <text x="40" y="38" class="sans" font-size="18.5" font-weight="800" fill="{t['text']}">TECHNICAL SKILLS &amp; ENGINEERING TOOLKIT</text>
  <text x="40" y="59" class="mono" font-size="11.2" fill="{t['subtext']}">{len(technical_skills)} domains  •  {total_skills} skills  •  FastAPI, LangChain, FastMCP, Agents, Frontend, Databases &amp; Core CS</text>

  <rect x="862" y="25" width="298" height="32" rx="16" fill="{t['card']}" stroke="{t['orange']}" stroke-width="1.2" stroke-opacity="0.8"/>
  <circle cx="881" cy="41" r="4" fill="{t['orange']}">
    <animate attributeName="opacity" values="1;0.35;1" dur="2s" repeatCount="indefinite"/>
  </circle>
  <text x="894" y="45" class="mono" font-size="10.8" font-weight="700" fill="{t['text']}">Click to drag &amp; arrange skills ↗</text>

  {''.join(cards_svg)}
</svg>'''


def render_readme(config: dict[str, Any], flagships: list[dict[str, Any]], repos: list[dict[str, Any]], metrics: dict[str, Any]) -> str:
    prof = config["profile"]
    soc = prof["socials"]
    base_3d = soc["showcase3d"].rstrip("/")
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
    grouped: dict[str, list[str]] = {"GenAI & Multi-Agent": [], "Full-Stack & SaaS": [], "Backend APIs & Core Systems": []}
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
        "#### ⚙️ Backend APIs & Core Engineering",
        *(grouped["Backend APIs & Core Systems"] or ["- _New backend builds appear here automatically._"]),
        "",
        "#### 🛠️ Production Client, Mobile & Academic Systems",
        *local_rows,
        "",
        "</details>",
    ])

    skills_data = config.get("technicalSkills", [])
    total_skills = sum(len(cat.get("items", [])) for cat in skills_data)
    skills_md_lines = [
        "<details>",
        f"<summary><b>📋 View Full Technical Skills List ({len(skills_data)} Categories · {total_skills} Skills) — Click to Expand</b></summary>",
        "",
    ]
    for cat in skills_data:
        skills_md_lines.append(f"**{cat['category']}:** {', '.join(cat.get('items', []))}.")
        skills_md_lines.append("")
    skills_md_lines.append("</details>")
    skills_details_md = "\n".join(skills_md_lines)

    readme = f'''<div align="center">

<!-- HERO BANNER -->
<a href="{esc(base_3d)}/#overview">
{picture_tag("./assets/hero-dark.svg", "./assets/hero-light.svg", "Pedamallu Satvik — Full-Stack Developer & GenAI Engineer")}
</a>

<br/>

<!-- QUICK LINKS -->
<a href="{esc(base_3d)}/">
  <img src="https://img.shields.io/badge/Interactive%20Portfolio-Explore%20Live-f97316?style=for-the-badge&logo=googlechrome&logoColor=white" alt="Interactive Portfolio"/>
</a>
<a href="{esc(base_3d)}/#skills">
  <img src="https://img.shields.io/badge/Technical%20Skills-Drag%20%26%20Explore-22c55e?style=for-the-badge&logo=stackshare&logoColor=white" alt="Drag and Explore Technical Skills"/>
</a>
<a href="{esc(soc['portfolio'])}">
  <img src="https://img.shields.io/badge/Portfolio-Website-a855f7?style=for-the-badge&logo=netlify&logoColor=white" alt="Portfolio"/>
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

### 💡 About Me

> **"Always curious to understand how AI agents think, how backends scale under real traffic, and how interfaces feel alive."**

- 🎓 **BSc Computer Science @ BITS Pilani** (`2024 – Present`) & Full-Stack Engineering @ **NIAT**, Hyderabad
- 💼 **Full-Stack Developer Intern — Angular & FastAPI** — shipped production dashboards, auth systems, async APIs & real-world client commerce platforms
- 🧠 **Generative AI, Agents & FastMCP** — building stateful multi-agent workflows, MCP tool servers, hybrid RAG & evaluation pipelines with **LangChain, LangGraph, LangSmith, DSPy, FastMCP, MCP, CrewAI, ChromaDB, FAISS, Gemini & Groq**
- ☁️ **FastAPI Backend, Full-Stack & Cloud** — architecting async APIs & apps across **Python FastAPI, Pydantic v2, SQLModel, Celery, Flask, Node.js, Angular, React, Next.js, PostgreSQL, MongoDB, MySQL, Redis, Docker, Linux, Render & Vercel**

---

### 🛠️ Technical Skills

<div align="center">
<a href="{esc(base_3d)}/#skills">
{picture_tag("./assets/skills-matrix-dark.svg", "./assets/skills-matrix-light.svg", "Pedamallu Satvik — Technical Skills across 10 engineering domains")}
</a>
<br/>
<sub><i><a href="{esc(base_3d)}/#skills"><b>Open the interactive skills board to drag, rearrange &amp; search every skill icon →</b></a></i></sub>
</div>

<br/>

{skills_details_md}

---

### 📊 Activity & Contribution History

<div align="center">
<a href="{esc(base_3d)}/#activity">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="./profile-3d-contrib/profile-night-view.svg">
  <source media="(prefers-color-scheme: light)" srcset="./profile-3d-contrib/profile-green-animate.svg">
  <img src="./profile-3d-contrib/profile-night-view.svg" alt="Pedamallu Satvik — Annual GitHub Contribution History" width="100%">
</picture>
</a>
<br/>
<sub><i>Daily commits across TypeScript (Cyan) &amp; Python (Emerald) • <a href="{esc(base_3d)}/#activity"><b>Hover any day to inspect exact commit counts →</b></a></i></sub>

<br/><br/>

<a href="{esc(base_3d)}/#snake">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="./dist/github-snake-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="./dist/github-snake.svg">
  <img src="./dist/github-snake-dark.svg" alt="Pedamallu Satvik — GitHub Contribution Activity" width="100%">
</picture>
</a>
<br/>
<sub><i><a href="{esc(base_3d)}/#snake"><b>Explore my contribution calendar interactively →</b></a></i></sub>
</div>

---

### ⏳ Experience & Learning Journey

<div align="center">
<a href="{esc(base_3d)}/#journey">
{picture_tag("./assets/timeline-dark.svg", "./assets/timeline-light.svg", "Pedamallu Satvik — Experience and Learning Journey")}
</a>
</div>

---

### 🧭 Technology Ecosystem & Language Breakdown

<div align="center">
<a href="{esc(base_3d)}/#skills">
{picture_tag("./assets/tech-universe-dark.svg", "./assets/tech-universe-light.svg", "Pedamallu Satvik — Technology Ecosystem and Focus Areas")}
</a>
<br/><br/>
<a href="{esc(base_3d)}/#activity">
{picture_tag("./assets/lang-bars-dark.svg", "./assets/lang-bars-light.svg", "Pedamallu Satvik — Programming Language Breakdown")}
</a>
</div>

---

### 🚀 Selected Projects & Production Work

<!-- AUTO-PROJECTS:START -->
<div align="center">
{bento_table}
</div>

<br/>

{vault_md}
<!-- AUTO-PROJECTS:END -->

---

### 🔭 Currently Exploring

<div align="center">
{picture_tag("./assets/radar-dark.svg", "./assets/radar-light.svg", "Pedamallu Satvik — Currently Exploring")}
</div>

---

### ⚡ Daily Engineering Pulse *(Auto-Updated 2× Daily)*

{daily_pulse_block}

<div align="center">
{picture_tag("./assets/footer-dark.svg", "./assets/footer-light.svg", "Pedamallu Subramanya Satvik — Full-Stack Developer and Generative AI Engineer")}
</div>

<p align="center">
  <sub>Pedamallu Satvik • Profile synced automatically via GitHub Actions • Last updated: <code>{updated_date}</code> • Tag any repository with <code>featured</code> to showcase it.</sub>
</p>
'''
    return readme


def write_docs_data(
    config: dict[str, Any],
    flagships: list[dict[str, Any]],
    repos: list[dict[str, Any]],
    lang_bytes: dict[str, int],
    metrics: dict[str, Any],
    daily_contributions: list[dict[str, Any]],
) -> None:
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    excludes = set(config.get("excludeRepos", []))
    flagship_by_repo = {p["repoName"]: p for p in flagships if p.get("repoName")}
    desc_overrides = config.get("repoDescriptions", {})
    public_list = [
        {
            "name": r["name"],
            "description": (r.get("description") or "").strip()
            or (flagship_by_repo.get(r["name"], {}).get("description") or "").strip()
            or desc_overrides.get(r["name"], "Engineering repository"),
            "url": r["url"],
            "homepage": r.get("homepage") or "",
            "language": r.get("primary_lang") or "Code",
            "stars": r.get("stars", 0),
            "pushed_at": (r.get("pushed_at") or "")[:10],
            "category": classify_repo(r, flagship_by_repo),
        }
        for r in repos
        if not r["fork"] and not r["private"] and r["name"] not in excludes
    ]
    payload = {
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "profile": config["profile"],
        "metrics": metrics,
        "flagships": flagships,
        "additionalProjects": config.get("additionalLocalAndTeamProjects", []),
        "timeline": config["timeline"],
        "techUniverse": config["techUniverse"],
        "technicalSkills": config.get("technicalSkills", []),
        "curiosityTopics": config.get("curiosityTopics", []),
        "languages": [
            {"name": k, "bytes": v, "color": LANG_COLORS.get(k, "#38bdf8")}
            for k, v in sorted(lang_bytes.items(), key=lambda kv: -kv[1])[:8]
        ],
        "dailyContributions": daily_contributions,
        "repositories": public_list,
    }
    (DOCS_DIR / "data.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--offline", action="store_true", help="Use cached GitHub snapshot without network calls")
    parser.add_argument("--postprocess-only", action="store_true", help="Only re-color profile-3d-contrib SVGs")
    args = parser.parse_args()

    if args.postprocess_only:
        postprocess_3d_contrib_svgs()
        print("Post-processed 3D contribution SVG colors (TypeScript=#38bdf8, Python=#22c55e).")
        return

    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    username = config["profile"]["username"]
    gh_data = load_github_data(username, offline=args.offline)
    repos = gh_data["repos"]

    extra_featured = discover_extra_featured(repos, config)
    flagships = list(config["featuredProjects"]) + extra_featured
    lang_bytes = aggregate_languages(repos)

    technical_skills = config.get("technicalSkills", [])
    metrics = {
        "total_repos": gh_data["total_repos"],
        "total_contributions": gh_data["total_contributions"],
        "flagship_count": len(flagships) + len(config.get("additionalLocalAndTeamProjects", [])),
        "skill_domains": len(technical_skills),
        "skill_count": sum(len(cat.get("items", [])) for cat in technical_skills),
    }

    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    CARDS_DIR.mkdir(parents=True, exist_ok=True)

    latest_repo = next((r for r in repos if not r["fork"] and not r["private"] and r["name"] not in set(config.get("excludeRepos", []))), None)

    for theme_name, theme in THEMES.items():
        (ASSETS_DIR / f"hero-{theme_name}.svg").write_text(build_hero_svg(theme, config["profile"], metrics), encoding="utf-8")
        (ASSETS_DIR / f"skills-matrix-{theme_name}.svg").write_text(build_skills_matrix_svg(theme, technical_skills, theme_name=theme_name), encoding="utf-8")
        (ASSETS_DIR / f"timeline-{theme_name}.svg").write_text(build_timeline_svg(theme, config["timeline"], latest_repo), encoding="utf-8")
        (ASSETS_DIR / f"tech-universe-{theme_name}.svg").write_text(build_tech_universe_svg(theme, config["techUniverse"]), encoding="utf-8")
        (ASSETS_DIR / f"lang-bars-{theme_name}.svg").write_text(build_lang_bars_svg(theme, lang_bytes), encoding="utf-8")
        (ASSETS_DIR / f"radar-{theme_name}.svg").write_text(build_radar_svg(theme, config["curiosityTopics"]), encoding="utf-8")
        (ASSETS_DIR / f"footer-{theme_name}.svg").write_text(build_footer_svg(theme), encoding="utf-8")

        for idx, proj in enumerate(flagships):
            (CARDS_DIR / f"card-{proj['id']}-{theme_name}.svg").write_text(build_project_card_svg(theme, proj, idx), encoding="utf-8")

    skyline_dir = ROOT / "profile-3d-contrib"
    dist_dir = ROOT / "dist"
    skyline_dir.mkdir(parents=True, exist_ok=True)
    dist_dir.mkdir(parents=True, exist_ok=True)
    for fname, tname in [("profile-night-view.svg", "dark"), ("profile-green-animate.svg", "light")]:
        fp = skyline_dir / fname
        if not fp.exists() or "SATVIK_FALLBACK_3D" in fp.read_text(encoding="utf-8", errors="ignore"):
            fp.write_text(build_fallback_3d_skyline_svg(THEMES[tname], gh_data.get("weekly_commits", []), metrics["total_contributions"]), encoding="utf-8")
    for fname, tname in [("github-snake-dark.svg", "dark"), ("github-snake.svg", "light")]:
        fp = dist_dir / fname
        if not fp.exists() or "SATVIK_FALLBACK_SNAKE" in fp.read_text(encoding="utf-8", errors="ignore"):
            fp.write_text(build_fallback_snake_svg(THEMES[tname], gh_data.get("weekly_commits", [])), encoding="utf-8")

    postprocess_3d_contrib_svgs()
    readme_text = render_readme(config, flagships, repos, metrics)
    README_PATH.write_text(readme_text, encoding="utf-8")
    write_docs_data(config, flagships, repos, lang_bytes, metrics, gh_data.get("daily_contributions", []))
    print(f"Generated all dark/light SVGs ({len(flagships)} flagship cards), README.md, and docs/data.json.")


if __name__ == "__main__":
    main()
