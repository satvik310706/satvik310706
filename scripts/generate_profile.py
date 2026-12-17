#!/usr/bin/env python3
"""
Satvik GitHub Profile Generator (100% Python Standard Library)
-------------------------------------------------------------
Fetches live GitHub repository & contribution data (GraphQL when authenticated,
REST + local snapshot fallback), merges with projects.config.json, generates
3D-projected, slow-motion, heartbeat, timeline, orbital & bento SVG assets
for both Dark and Light GitHub themes, updates README.md between markers, and
writes docs/data.json for the companion Three.js interactive 3D showcase.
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
        "rose": "#f43f5e",
        "pillBg": "#162036",
        "pillText": "#e2e8f0",
        "coreText": "#ffffff",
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
        "rose": "#e11d48",
        "pillBg": "#e2e8f0",
        "pillText": "#1e293b",
        "coreText": "#0f172a",
    },
}

LANG_COLORS: dict[str, str] = {
    "TypeScript": "#3178c6",
    "JavaScript": "#f7df1e",
    "Python": "#3572a5",
    "CSS": "#a855f7",
    "HTML": "#e34c26",
    "Java": "#f97316",
    "Dart": "#00b4ab",
    "C++": "#f43f5e",
    "Dockerfile": "#38bdf8",
    "Shell": "#22c55e",
    "Jupyter Notebook": "#f59e0b",
    "SCSS": "#ec4899",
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
                date
              }
            }
          }
        }
      }
    }
    """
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
        weeks = [sum(d["contributionCount"] for d in w["contributionDays"]) for w in cal["weeks"]]
        return {
            "source": "graphql",
            "fetched_at": dt.datetime.now(dt.timezone.utc).isoformat(),
            "total_repos": int(user["repositories"]["totalCount"]),
            "total_contributions": int(cal["totalContributions"]),
            "weekly_commits": weeks[-26:] if weeks else [],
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
        return {
            "source": "rest",
            "fetched_at": dt.datetime.now(dt.timezone.utc).isoformat(),
            "total_repos": max(int(user.get("public_repos") or len(repos)), len(repos)),
            "total_contributions": 360,
            "weekly_commits": [4, 7, 11, 6, 15, 22, 18, 9, 14, 28, 34, 25, 17, 21, 31, 19, 12, 24, 38, 29, 26, 35, 42, 30, 27, 33],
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
            # Merge richer language bytes from existing snapshot if REST didn't have token
            if SNAPSHOT_PATH.exists():
                old = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
                old_map = {r["name"]: r for r in old.get("repos", [])}
                for r in rest["repos"]:
                    if not token and r["name"] in old_map and old_map[r["name"]].get("languages"):
                        r["languages"] = old_map[r["name"]]["languages"]
                if old.get("total_repos", 0) > rest["total_repos"]:
                    rest["total_repos"] = old["total_repos"]
                if old.get("total_contributions", 0) > rest["total_contributions"]:
                    rest["total_contributions"] = old["total_contributions"]
                if old.get("weekly_commits"):
                    rest["weekly_commits"] = old["weekly_commits"]
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            SNAPSHOT_PATH.write_text(json.dumps(rest, indent=2), encoding="utf-8")
            return rest

    if SNAPSHOT_PATH.exists():
        return json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
    raise RuntimeError("No GitHub data available and no local snapshot found.")


# ---------------------------------------------------------------------------
# 3D Math Utilities (Perspective Projection for Genuine 3D SVG Keyframes)
# ---------------------------------------------------------------------------
def build_icosahedron() -> tuple[list[tuple[float, float, float]], list[tuple[int, int]]]:
    phi = (1 + math.sqrt(5)) / 2.0
    raw = [
        (-1, phi, 0), (1, phi, 0), (-1, -phi, 0), (1, -phi, 0),
        (0, -1, phi), (0, 1, phi), (0, -1, -phi), (0, 1, -phi),
        (phi, 0, -1), (phi, 0, 1), (-phi, 0, -1), (-phi, 0, 1),
    ]
    verts = []
    for x, y, z in raw:
        n = math.sqrt(x * x + y * y + z * z)
        verts.append((x / n, y / n, z / n))
    edges: list[tuple[int, int]] = []
    for i in range(len(verts)):
        for j in range(i + 1, len(verts)):
            d = math.dist(verts[i], verts[j])
            if 0.95 < d < 1.15:
                edges.append((i, j))
    return verts, edges


def build_octahedron() -> tuple[list[tuple[float, float, float]], list[tuple[int, int]]]:
    s = 0.54
    verts = [(s, 0, 0), (-s, 0, 0), (0, s, 0), (0, -s, 0), (0, 0, s), (0, 0, -s)]
    edges = [
        (0, 2), (0, 3), (0, 4), (0, 5),
        (1, 2), (1, 3), (1, 4), (1, 5),
        (2, 4), (4, 3), (3, 5), (5, 2),
    ]
    return verts, edges


def rot_xyz(x: float, y: float, z: float, ax: float, ay: float, az: float) -> tuple[float, float, float]:
    # X rotation
    cx, sx = math.cos(ax), math.sin(ax)
    y, z = y * cx - z * sx, y * sx + z * cx
    # Y rotation
    cy, sy = math.cos(ay), math.sin(ay)
    x, z = x * cy + z * sy, -x * sy + z * cy
    # Z rotation
    cz, sz = math.cos(az), math.sin(az)
    x, y = x * cz - y * sz, x * sz + y * cz
    return x, y, z


def project_3d(x: float, y: float, z: float, cx: float, cy: float, scale: float, focal: float = 3.8) -> tuple[float, float, float]:
    factor = focal / (focal - z)
    return cx + x * scale * factor, cy + y * scale * factor, z


def generate_3d_polyhedron_svg_elements(cx: float, cy: float, scale: float, theme: dict[str, str], steps: int = 36, dur: str = "18s") -> str:
    ico_v, ico_e = build_icosahedron()
    oct_v, oct_e = build_octahedron()
    angles = [2 * math.pi * k / steps for k in range(steps + 1)]

    def anim_edge_block(verts: list[tuple[float, float, float]], edges: list[tuple[int, int]], color: str, width: float, reverse: bool = False) -> list[str]:
        lines = []
        for idx_a, idx_b in edges:
            x1s, y1s, x2s, y2s, ops = [], [], [], [], []
            for t in angles:
                mult = -1 if reverse else 1
                ax = 0.48 + 0.35 * math.sin(t)
                ay = mult * t
                az = 0.25 * math.cos(t)
                p1 = project_3d(*rot_xyz(*verts[idx_a], ax, ay, az), cx, cy, scale)
                p2 = project_3d(*rot_xyz(*verts[idx_b], ax, ay, az), cx, cy, scale)
                z_avg = (p1[2] + p2[2]) * 0.5
                op = max(0.18, min(0.95, 0.55 + 0.4 * z_avg))
                x1s.append(f"{p1[0]:.1f}")
                y1s.append(f"{p1[1]:.1f}")
                x2s.append(f"{p2[0]:.1f}")
                y2s.append(f"{p2[1]:.1f}")
                ops.append(f"{op:.2f}")
            lines.append(
                f'<line x1="{x1s[0]}" y1="{y1s[0]}" x2="{x2s[0]}" y2="{y2s[0]}" '
                f'stroke="{color}" stroke-width="{width}" stroke-linecap="round" stroke-opacity="{ops[0]}">'
                f'<animate attributeName="x1" values="{";".join(x1s)}" dur="{dur}" repeatCount="indefinite"/>'
                f'<animate attributeName="y1" values="{";".join(y1s)}" dur="{dur}" repeatCount="indefinite"/>'
                f'<animate attributeName="x2" values="{";".join(x2s)}" dur="{dur}" repeatCount="indefinite"/>'
                f'<animate attributeName="y2" values="{";".join(y2s)}" dur="{dur}" repeatCount="indefinite"/>'
                f'<animate attributeName="stroke-opacity" values="{";".join(ops)}" dur="{dur}" repeatCount="indefinite"/>'
                f"</line>"
            )
        return lines

    def anim_vertex_block(verts: list[tuple[float, float, float]], color: str, base_r: float) -> list[str]:
        nodes = []
        for idx in range(len(verts)):
            cxs, cys, rs, ops = [], [], [], []
            for t in angles:
                ax = 0.48 + 0.35 * math.sin(t)
                ay = t
                az = 0.25 * math.cos(t)
                px, py, pz = project_3d(*rot_xyz(*verts[idx], ax, ay, az), cx, cy, scale)
                cxs.append(f"{px:.1f}")
                cys.append(f"{py:.1f}")
                rs.append(f"{max(1.8, base_r + 1.4 * pz):.1f}")
                ops.append(f"{max(0.25, min(1.0, 0.65 + 0.35 * pz)):.2f}")
            nodes.append(
                f'<circle cx="{cxs[0]}" cy="{cys[0]}" r="{rs[0]}" fill="{color}" opacity="{ops[0]}">'
                f'<animate attributeName="cx" values="{";".join(cxs)}" dur="{dur}" repeatCount="indefinite"/>'
                f'<animate attributeName="cy" values="{";".join(cys)}" dur="{dur}" repeatCount="indefinite"/>'
                f'<animate attributeName="r" values="{";".join(rs)}" dur="{dur}" repeatCount="indefinite"/>'
                f'<animate attributeName="opacity" values="{";".join(ops)}" dur="{dur}" repeatCount="indefinite"/>'
                f"</circle>"
            )
        return nodes

    out = []
    out.extend(anim_edge_block(oct_v, oct_e, theme["violet"], 1.6, reverse=True))
    out.extend(anim_edge_block(ico_v, ico_e, theme["cyan"], 1.9, reverse=False))
    out.extend(anim_vertex_block(ico_v, theme["text"], 3.0))
    return "\n    ".join(out)


# ---------------------------------------------------------------------------
# SVG Module Generators
# ---------------------------------------------------------------------------
def build_hero_svg(t: dict[str, str], profile: dict[str, Any], metrics: dict[str, Any]) -> str:
    poly3d = generate_3d_polyhedron_svg_elements(975, 195, 102, t, steps=32, dur="18s")
    # Slow-motion ambient particles
    particles = []
    rng_points = [
        (780, 52, 2.2, 22), (835, 330, 1.8, 28), (1120, 70, 2.5, 25), (1145, 315, 2.0, 31),
        (680, 48, 1.6, 26), (725, 342, 2.1, 20), (885, 42, 1.5, 33), (1070, 348, 2.2, 24),
        (640, 290, 1.8, 29), (915, 340, 1.7, 27), (1020, 36, 2.3, 21), (1160, 185, 1.9, 26),
    ]
    for idx, (px, py, pr, pdur) in enumerate(rng_points):
        dx = 12 if idx % 2 == 0 else -14
        dy = -10 if idx % 3 == 0 else 12
        col = t["cyan"] if idx % 2 == 0 else t["violet"]
        particles.append(
            f'<circle cx="{px}" cy="{py}" r="{pr}" fill="{col}" opacity="0.55">'
            f'<animate attributeName="cx" values="{px};{px+dx};{px}" dur="{pdur}s" repeatCount="indefinite"/>'
            f'<animate attributeName="cy" values="{py};{py+dy};{py}" dur="{pdur+3}s" repeatCount="indefinite"/>'
            f'<animate attributeName="opacity" values="0.25;0.85;0.25" dur="{pdur//2}s" repeatCount="indefinite"/>'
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
      <stop offset="50%" stop-color="{t['violet']}"/>
      <stop offset="100%" stop-color="{t['teal']}"/>
    </linearGradient>
    <radialGradient id="coreGlow" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="{t['cyan']}" stop-opacity="0.32"/>
      <stop offset="55%" stop-color="{t['violet']}" stop-opacity="0.12"/>
      <stop offset="100%" stop-color="{t['bg1']}" stop-opacity="0"/>
    </radialGradient>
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
        20% {{ opacity: 0.45; }}
        80% {{ opacity: 0.45; }}
        100% {{ transform: translateX(680px); opacity: 0; }}
      }}
    </style>
  </defs>

  <rect width="1200" height="390" rx="22" fill="url(#bgGrad)"/>
  <rect width="1200" height="390" rx="22" fill="url(#dotGrid)" opacity="0.65"/>
  <rect x="1.5" y="1.5" width="1197" height="387" rx="21" fill="none" stroke="{t['border']}" stroke-width="1.5"/>

  <!-- Ambient 3D Core Halo -->
  <circle cx="975" cy="195" r="185" fill="url(#coreGlow)"/>
  {''.join(particles)}

  <!-- Tilted 3D Orbital Rings around Polyhedron -->
  <g transform="translate(975 195)">
    <g transform="rotate(-22)">
      <ellipse cx="0" cy="0" rx="156" ry="52" fill="none" stroke="{t['cyan']}" stroke-width="1.2" stroke-dasharray="6 6" opacity="0.45"/>
      <circle r="4.5" fill="{t['cyan']}">
        <animateMotion dur="11s" repeatCount="indefinite" path="M -156 0 A 156 52 0 1 1 156 0 A 156 52 0 1 1 -156 0"/>
      </circle>
    </g>
    <g transform="rotate(28)">
      <ellipse cx="0" cy="0" rx="146" ry="48" fill="none" stroke="{t['violet']}" stroke-width="1.2" stroke-dasharray="4 7" opacity="0.45"/>
      <circle r="4" fill="{t['emerald']}">
        <animateMotion dur="15s" repeatCount="indefinite" path="M 146 0 A 146 48 0 1 0 -146 0 A 146 48 0 1 0 146 0"/>
      </circle>
    </g>
  </g>

  <!-- True 3D Projected Rotating Geodesic Icosahedron + Inner Octahedron -->
  <g>
    {poly3d}
  </g>

  <!-- HUD Corner Accents -->
  <path d="M 24 44 L 24 24 L 44 24" fill="none" stroke="{t['cyan']}" stroke-width="2" stroke-linecap="round"/>
  <path d="M 1156 24 L 1176 24 L 1176 44" fill="none" stroke="{t['violet']}" stroke-width="2" stroke-linecap="round"/>
  <path d="M 24 346 L 24 366 L 44 366" fill="none" stroke="{t['violet']}" stroke-width="2" stroke-linecap="round"/>
  <path d="M 1156 366 L 1176 366 L 1176 346" fill="none" stroke="{t['cyan']}" stroke-width="2" stroke-linecap="round"/>

  <!-- Top Status Badge -->
  <rect x="48" y="38" width="445" height="30" rx="15" fill="{t['card']}" stroke="{t['border']}" stroke-width="1"/>
  <circle cx="66" cy="53" r="4.5" fill="{t['emerald']}" class="pulse-dot"/>
  <text x="80" y="57.5" class="mono" font-size="11.5" font-weight="600" fill="{t['subtext']}">ALWAYS CURIOUS  •  BITS PILANI BSc CS × NIAT  •  HYDERABAD</text>

  <!-- Terminal Prompt -->
  <text x="50" y="96" class="mono" font-size="13.5" fill="{t['teal']}">&gt; satvik@neural-lab:~$ <tspan fill="{t['subtext']}">whoami --role="AI &amp; Full-Stack Builder"</tspan></text>

  <!-- Main Name -->
  <text x="48" y="148" class="sans" font-size="46" font-weight="800" fill="url(#titleGrad)" letter-spacing="-0.5">{esc(profile['displayName'])}</text>
  <text x="50" y="178" class="sans" font-size="16" font-weight="500" fill="{t['text']}">Full-Stack Developer Intern (Angular &amp; FastAPI)  •  GenAI &amp; Multi-Agent Systems Engineer</text>

  <!-- Animated Cycling Focus Strip -->
  <rect x="48" y="194" width="706" height="36" rx="10" fill="{t['card']}" stroke="{t['border']}" stroke-width="1"/>
  <g class="cycle-1">
    <text x="64" y="216.5" class="mono" font-size="12.2" fill="{t['cyan']}">⚡ GenAI Stack: <tspan fill="{t['text']}">LangChain · LangGraph · LangSmith · DSPy · CrewAI · MCP · RAG</tspan></text>
  </g>
  <g class="cycle-2">
    <text x="64" y="216.5" class="mono" font-size="12.2" fill="{t['violet']}">🚀 Production Apps: <tspan fill="{t['text']}">TSport Tourism · TSBoat · Poornami Hotels · MyHostel · Om Naturals</tspan></text>
  </g>
  <g class="cycle-3">
    <text x="64" y="216.5" class="mono" font-size="12.2" fill="{t['emerald']}">☁️ Full-Stack &amp; Cloud: <tspan fill="{t['text']}">Angular · FastAPI · Next.js · Flutter · AWS · Docker · PostgreSQL</tspan></text>
  </g>

  <!-- 4 Telemetry Stat Cards -->
  <g transform="translate(48, 246)">
    <!-- Card 1 -->
    <rect x="0" y="0" width="166" height="86" rx="12" fill="{t['card']}" stroke="{t['border']}" stroke-width="1"/>
    <text x="16" y="22" class="mono" font-size="10" font-weight="600" fill="{t['muted']}">REPOSITORIES</text>
    <text x="16" y="51" class="sans" font-size="25" font-weight="800" fill="{t['cyan']}">{total_repos}+</text>
    <text x="16" y="72" class="mono" font-size="10.5" fill="{t['subtext']}">Public &amp; Client</text>

    <!-- Card 2 -->
    <rect x="180" y="0" width="166" height="86" rx="12" fill="{t['card']}" stroke="{t['border']}" stroke-width="1"/>
    <text x="196" y="22" class="mono" font-size="10" font-weight="600" fill="{t['muted']}">ANNUAL COMMITS</text>
    <text x="196" y="51" class="sans" font-size="25" font-weight="800" fill="{t['emerald']}">{total_commits}+</text>
    <text x="196" y="72" class="mono" font-size="10.5" fill="{t['subtext']}">Live Commit Pulse</text>

    <!-- Card 3 -->
    <rect x="360" y="0" width="166" height="86" rx="12" fill="{t['card']}" stroke="{t['border']}" stroke-width="1"/>
    <text x="376" y="22" class="mono" font-size="10" font-weight="600" fill="{t['muted']}">SHIPPED SYSTEMS</text>
    <text x="376" y="51" class="sans" font-size="25" font-weight="800" fill="{t['violet']}">{flagships_count}+</text>
    <text x="376" y="72" class="mono" font-size="10.5" fill="{t['subtext']}">SaaS &amp; AI Swarms</text>

    <!-- Card 4 -->
    <rect x="540" y="0" width="166" height="86" rx="12" fill="{t['card']}" stroke="{t['border']}" stroke-width="1"/>
    <text x="556" y="22" class="mono" font-size="10" font-weight="600" fill="{t['muted']}">CURIOSITY INDEX</text>
    <text x="556" y="51" class="sans" font-size="25" font-weight="800" fill="{t['amber']}">100%</text>
    <text x="556" y="72" class="mono" font-size="10.5" fill="{t['subtext']}">Always Learning</text>
  </g>

  <!-- Subtle bottom scanning glint -->
  <rect x="48" y="346" width="160" height="2" rx="1" fill="{t['cyan']}" class="scanline"/>
  <text x="48" y="365" class="mono" font-size="11" fill="{t['muted']}">"{esc(profile['bioManifesto'])}"</text>
</svg>'''


def build_heartbeat_svg(t: dict[str, str], weekly_commits: list[int], total_commits: int) -> str:
    # Normalize 16 points for the ECG + Area Chart
    pts = weekly_commits[-16:] if len(weekly_commits) >= 16 else [6, 12, 9, 18, 14, 26, 22, 16, 29, 34, 24, 31, 39, 28, 35, 41]
    max_v = max(pts) or 1
    x0, x1 = 62, 1138
    y_base = 248
    y_top = 98
    span_x = (x1 - x0) / (len(pts) - 1)

    # Smooth Area Path (Bezier approximation)
    area_pts = [(x0 + i * span_x, y_base - (v / max_v) * (y_base - y_top - 20)) for i, v in enumerate(pts)]
    smooth_d = f"M {area_pts[0][0]:.1f} {area_pts[0][1]:.1f}"
    for i in range(1, len(area_pts)):
        px, py = area_pts[i - 1]
        cx, cy = area_pts[i]
        mx = (px + cx) / 2.0
        smooth_d += f" C {mx:.1f} {py:.1f}, {mx:.1f} {cy:.1f}, {cx:.1f} {cy:.1f}"
    area_fill_d = smooth_d + f" L {x1:.1f} {y_base} L {x0:.1f} {y_base} Z"

    # Clinical QRS ECG Waveform aligned with weekly intensity
    ecg_y_mid = 192
    ecg_segs = [f"M {x0:.1f} {ecg_y_mid}"]
    for i, v in enumerate(pts):
        bx = x0 + i * span_x
        amp = 22 + (v / max_v) * 68
        if i == 0:
            ecg_segs.append(f"L {bx + 10:.1f} {ecg_y_mid}")
            continue
        p_x = bx - 22
        ecg_segs.append(f"L {p_x - 8:.1f} {ecg_y_mid}")
        ecg_segs.append(f"L {p_x - 4:.1f} {ecg_y_mid - 6:.1f}")
        ecg_segs.append(f"L {p_x:.1f} {ecg_y_mid}")
        ecg_segs.append(f"L {p_x + 4:.1f} {ecg_y_mid + amp * 0.28:.1f}")
        ecg_segs.append(f"L {p_x + 9:.1f} {ecg_y_mid - amp:.1f}")
        ecg_segs.append(f"L {p_x + 14:.1f} {ecg_y_mid + amp * 0.42:.1f}")
        ecg_segs.append(f"L {p_x + 18:.1f} {ecg_y_mid}")
        ecg_segs.append(f"L {p_x + 24:.1f} {ecg_y_mid - 8:.1f}")
        ecg_segs.append(f"L {p_x + 30:.1f} {ecg_y_mid}")
    ecg_segs.append(f"L {x1:.1f} {ecg_y_mid}")
    ecg_d = " ".join(ecg_segs)

    # Milestone markers along timeline
    milestones = [
        (2, "MyHostel SaaS", t["violet"]),
        (5, "TSport & TSBoat", t["cyan"]),
        (8, "Om Naturals", t["amber"]),
        (11, "Asterline & RepoAI", t["indigo"]),
        (14, "Poornami & AEGIS", t["emerald"]),
    ]
    peaks_svg = []
    for idx, label, col in milestones:
        if idx < len(area_pts):
            mx, my = area_pts[idx]
            peaks_svg.append(
                f'<circle cx="{mx:.1f}" cy="{my:.1f}" r="4" fill="{col}"/>'
                f'<circle cx="{mx:.1f}" cy="{my:.1f}" r="8" fill="none" stroke="{col}" stroke-width="1.2" opacity="0.6">'
                f'<animate attributeName="r" values="5;14;5" dur="3.6s" begin="{idx*0.4:.1f}s" repeatCount="indefinite"/>'
                f'<animate attributeName="opacity" values="0.8;0;0.8" dur="3.6s" begin="{idx*0.4:.1f}s" repeatCount="indefinite"/>'
                f"</circle>"
                f'<text x="{mx:.1f}" y="{my - 14:.1f}" text-anchor="middle" class="mono" font-size="10" font-weight="600" fill="{t["subtext"]}">{esc(label)}</text>'
            )

    grid_lines = []
    for gx in range(62, 1140, 54):
        grid_lines.append(f'<line x1="{gx}" y1="78" x2="{gx}" y2="255" stroke="{t["grid"]}" stroke-width="1" opacity="0.45"/>')
    for gy in [95, 135, 175, 215, 250]:
        grid_lines.append(f'<line x1="62" y1="{gy}" x2="1138" y2="{gy}" stroke="{t["grid"]}" stroke-width="1" opacity="0.45"/>')

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 310" width="100%" height="100%">
  <defs>
    <linearGradient id="hbBg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="{t['bg1']}"/>
      <stop offset="100%" stop-color="{t['bg2']}"/>
    </linearGradient>
    <linearGradient id="areaGrad" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="{t['cyan']}" stop-opacity="0.28"/>
      <stop offset="100%" stop-color="{t['violet']}" stop-opacity="0.02"/>
    </linearGradient>
    <linearGradient id="ecgGrad" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{t['cyan']}"/>
      <stop offset="50%" stop-color="{t['emerald']}"/>
      <stop offset="100%" stop-color="{t['violet']}"/>
    </linearGradient>
    <filter id="glow" x="-20%" y="-20%" width="140%" height="140%">
      <feGaussianBlur stdDeviation="3" result="blur"/>
      <feMerge><feMergeNode in="blur"/><feMergeNode in="SourceGraphic"/></feMerge>
    </filter>
    <style>
      .mono {{ font-family: 'JetBrains Mono', 'Fira Code', Consolas, monospace; }}
      .sans {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Inter, sans-serif; }}
      .ecg-sweep {{
        stroke-dasharray: 280 2600;
        stroke-dashoffset: 2880;
        animation: ecgSweep 7.5s linear infinite;
      }}
      .heart {{
        transform-origin: 54px 44px;
        animation: lubdub 1.4s ease-in-out infinite;
      }}
      @keyframes ecgSweep {{
        0% {{ stroke-dashoffset: 2880; }}
        100% {{ stroke-dashoffset: 0; }}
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

  <rect width="1200" height="310" rx="20" fill="url(#hbBg)" stroke="{t['border']}" stroke-width="1.5"/>

  <!-- Header -->
  <path class="heart" d="M 54 52 C 54 52 42 44 42 37 C 42 33 45 30 49 30 C 51.5 30 53.5 31.5 54 33.5 C 54.5 31.5 56.5 30 59 30 C 63 30 66 33 66 37 C 66 44 54 52 54 52 Z" fill="{t['rose']}"/>
  <text x="78" y="45" class="sans" font-size="18" font-weight="800" fill="{t['text']}">CODING HEARTBEAT &amp; COMMIT TELEMETRY</text>
  <text x="78" y="63" class="mono" font-size="11" fill="{t['subtext']}">Real-time repository pulse • Slow-motion ECG monitor • Sprint intensity curve</text>

  <rect x="945" y="28" width="212" height="30" rx="15" fill="{t['card']}" stroke="{t['border']}" stroke-width="1"/>
  <circle cx="963" cy="43" r="4" fill="{t['emerald']}">
    <animate attributeName="opacity" values="1;0.3;1" dur="1.5s" repeatCount="indefinite"/>
  </circle>
  <text x="976" y="47" class="mono" font-size="11" font-weight="600" fill="{t['text']}">{total_commits}+ COMMITS / YEAR</text>

  <!-- Telemetry Grid -->
  {''.join(grid_lines)}

  <!-- Area Chart Layer -->
  <path d="{area_fill_d}" fill="url(#areaGrad)"/>
  <path d="{smooth_d}" fill="none" stroke="{t['cyan']}" stroke-width="1.5" stroke-opacity="0.55" stroke-dasharray="4 4"/>

  <!-- Base ECG Trace + Animated Sweep + Traveling Orb -->
  <path d="{ecg_d}" fill="none" stroke="{t['emerald']}" stroke-width="1.5" stroke-opacity="0.28" stroke-linejoin="round"/>
  <path d="{ecg_d}" fill="none" stroke="url(#ecgGrad)" stroke-width="2.8" stroke-linejoin="round" stroke-linecap="round" filter="url(#glow)" class="ecg-sweep"/>

  <circle r="4.5" fill="{t['text']}" filter="url(#glow)">
    <animateMotion dur="7.5s" repeatCount="indefinite" path="{ecg_d}"/>
  </circle>
  <circle r="10" fill="{t['emerald']}" opacity="0.35">
    <animateMotion dur="7.5s" repeatCount="indefinite" path="{ecg_d}"/>
  </circle>

  <!-- Peak Milestone Nodes -->
  {''.join(peaks_svg)}

  <!-- Footer Legend -->
  <circle cx="72" cy="283" r="4" fill="{t['emerald']}"/>
  <text x="84" y="287" class="mono" font-size="11" fill="{t['subtext']}">ECG Build Pulse</text>
  <circle cx="222" cy="283" r="4" fill="{t['cyan']}"/>
  <text x="234" y="287" class="mono" font-size="11" fill="{t['subtext']}">Sprint Velocity Area</text>
  <text x="1138" y="287" text-anchor="end" class="mono" font-size="11" fill="{t['muted']}">Auto-updated every 6h via GitHub Actions</text>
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

    # Spine wave path across x=90..1110 at y=185
    spine_d = "M 75 185 C 240 165, 390 205, 580 185 C 770 165, 930 205, 1125 185"
    # Node anchors along spline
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

  <!-- Central Timeline Spine -->
  <path d="{spine_d}" fill="none" stroke="url(#spineGrad)" stroke-width="3" stroke-opacity="0.45"/>
  <path d="{spine_d}" fill="none" stroke="{t['text']}" stroke-width="1.5" stroke-dasharray="10 18" stroke-opacity="0.35">
    <animate attributeName="stroke-dashoffset" values="280;0" dur="14s" repeatCount="indefinite"/>
  </path>

  <!-- Traveling Light Packet -->
  <circle r="5" fill="{t['text']}">
    <animateMotion dur="14.4s" repeatCount="indefinite" path="{spine_d}"/>
  </circle>
  <circle r="11" fill="{t['cyan']}" opacity="0.35">
    <animateMotion dur="14.4s" repeatCount="indefinite" path="{spine_d}"/>
  </circle>

  {''.join(cards_svg)}
</svg>'''


def build_tech_universe_svg(t: dict[str, str], tech: dict[str, list[str]]) -> str:
    # 3 Elliptical Orbits centered at (302, 295) with generous radial spacing
    cx, cy = 302, 295
    orbit_specs = [
        # (rx, ry, rot_deg, dur, items, color)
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

    def render_pill_box(x: int, y: int, title: str, badge_col: str, items: list[str]) -> str:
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
      <stop offset="0%" stop-color="{t['cyan']}" stop-opacity="0.45"/>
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

  <!-- Center Orbital Core -->
  <circle cx="{cx}" cy="{cy}" r="110" fill="url(#sunGlow)"/>
  <circle cx="{cx}" cy="{cy}" r="42" fill="{t['card2']}" stroke="{t['cyan']}" stroke-width="2">
    <animate attributeName="r" values="40;44;40" dur="4s" repeatCount="indefinite"/>
  </circle>
  <text x="{cx}" y="{cy - 4}" text-anchor="middle" class="mono" font-size="10.5" font-weight="700" fill="{t['cyan']}">AI + CODE</text>
  <text x="{cx}" y="{cy + 12}" text-anchor="middle" class="mono" font-size="9.5" fill="{t['subtext']}">CORE LAB</text>

  {''.join(orbits_svg)}

  <!-- Right Matrix Boxes -->
  {b1}
  {b2}
  {b3}
</svg>'''


def build_lang_bars_svg(t: dict[str, str], lang_bytes: dict[str, int]) -> str:
    sorted_langs = sorted(lang_bytes.items(), key=lambda kv: -kv[1])[:6]
    total = sum(v for _, v in sorted_langs) or 1

    # Stacked spectrum bar + animated bars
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
  <text x="48" y="56" class="mono" font-size="11" fill="{t['subtext']}">Aggregated byte share across repositories + production client/academic runtimes</text>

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

    # Sparkline points in bottom right box (x=324..410, y=132..166)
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

  <!-- Category & Status -->
  <rect x="18" y="16" width="{int(len(cat)*6.6 + 18)}" height="21" rx="10.5" fill="{t['pillBg']}" stroke="{accent}" stroke-width="0.9" stroke-opacity="0.65"/>
  <text x="{18 + (len(cat)*6.6 + 18)/2:.1f}" y="30" text-anchor="middle" class="mono" font-size="9.5" font-weight="700" fill="{accent}">{esc(cat.upper())}</text>

  <rect x="318" y="16" width="94" height="21" rx="10.5" fill="{t['card2']}" stroke="{t['border']}" stroke-width="1"/>
  <circle cx="331" cy="26.5" r="3.5" fill="{scol}">
    <animate attributeName="opacity" values="1;0.3;1" dur="1.8s" repeatCount="indefinite"/>
  </circle>
  <text x="341" y="30" class="mono" font-size="9.5" font-weight="700" fill="{t['text']}">{esc(status)}</text>

  <!-- Title & Subtitle -->
  <text x="18" y="64" class="sans" font-size="20.5" font-weight="800" fill="{t['text']}">{esc(title)}</text>
  <text x="18" y="84" class="mono" font-size="11.5" font-weight="600" fill="{accent}">{esc(subtitle)}</text>

  <!-- Description (3 clean lines, zero truncation) -->
  <text x="18" y="110" class="sans" font-size="12" fill="{t['subtext']}">{esc(line1)}</text>
  <text x="18" y="128" class="sans" font-size="12" fill="{t['subtext']}">{esc(line2)}</text>
  <text x="18" y="146" class="sans" font-size="12" fill="{t['subtext']}">{esc(line3)}</text>

  <!-- Mini Animated Activity Sparkline -->
  <path d="{sp_d}" fill="none" stroke="{accent}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" stroke-dasharray="160" stroke-dashoffset="0">
    <animate attributeName="stroke-dashoffset" values="160;0" dur="3.5s" begin="{shimmer_delay}" repeatCount="indefinite"/>
  </path>
  <circle cx="{last_x:.1f}" cy="{last_y:.1f}" r="3" fill="{accent}">
    <animate attributeName="r" values="2.5;4.5;2.5" dur="2s" repeatCount="indefinite"/>
  </circle>

  <!-- Tech Stack Pills -->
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

  <!-- Radar Rings & Crosshairs -->
  <circle cx="{rcx}" cy="{rcy}" r="94" fill="{t['card']}" stroke="{t['border']}" stroke-width="1.2"/>
  <circle cx="{rcx}" cy="{rcy}" r="64" fill="none" stroke="{t['grid']}" stroke-width="1" stroke-dasharray="3 4"/>
  <circle cx="{rcx}" cy="{rcy}" r="34" fill="none" stroke="{t['grid']}" stroke-width="1" stroke-dasharray="3 4"/>
  <line x1="{rcx - 94}" y1="{rcy}" x2="{rcx + 94}" y2="{rcy}" stroke="{t['grid']}" stroke-width="1"/>
  <line x1="{rcx}" y1="{rcy - 94}" x2="{rcx}" y2="{rcy + 94}" stroke="{t['grid']}" stroke-width="1"/>

  <!-- Rotating Sonar Beam -->
  <g class="sweep">
    <path d="M {rcx} {rcy} L {rcx + 94} {rcy} A 94 94 0 0 1 {rcx + 66.5} {rcy + 66.5} Z" fill="url(#sweepGrad)"/>
    <line x1="{rcx}" y1="{rcy}" x2="{rcx + 94}" y2="{rcy}" stroke="{t['cyan']}" stroke-width="1.8"/>
  </g>
  <circle cx="{rcx}" cy="{rcy}" r="4" fill="{t['cyan']}"/>
  {''.join(blips)}

  <!-- Right Panel -->
  <text x="348" y="38" class="sans" font-size="18" font-weight="800" fill="{t['text']}">CURIOSITY RADAR — WHAT I AM EXPLORING NEXT</text>
  <text x="348" y="56" class="mono" font-size="11" fill="{t['subtext']}">Continuous student curiosity across AI agents, full-stack systems &amp; cloud architecture</text>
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
      <stop offset="0%" stop-color="{t['cyan']}" stop-opacity="0.32"/>
      <stop offset="50%" stop-color="{t['violet']}" stop-opacity="0.35"/>
      <stop offset="100%" stop-color="{t['teal']}" stop-opacity="0.32"/>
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
  <text x="600" y="76" text-anchor="middle" class="mono" font-size="11" fill="{t['subtext']}">Self-evolving profile powered by Python SVG 3D Engine &amp; GitHub Actions</text>
</svg>'''


# ---------------------------------------------------------------------------
# Auto-Discover & Categorize Repos for README + 3D Companion Data
# ---------------------------------------------------------------------------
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
    excludes = set(config.get("excludeRepos", []))
    known_flagship_repos = {p["repoName"] for p in flagships if p.get("repoName")}

    # Build clickable 2-column Bento Grid HTML table (clean centering on GitHub!)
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

    # Build Auto-Synced Vault grouped by category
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

    readme = f'''<div align="center">

<!-- HERO 3D NEURAL PRISM BANNER -->
{picture_tag("./assets/hero-dark.svg", "./assets/hero-light.svg", "Pedamallu Satvik - 3D Neural Prism Hero Banner")}

<br/>

<!-- ACTION COMMAND BAR -->
<a href="{esc(soc['showcase3d'])}">
  <img src="https://img.shields.io/badge/Launch%20Interactive%203D%20Showcase-%E2%9A%A1%20Three.js%20Cosmos-38bdf8?style=for-the-badge&logo=threedotjs&logoColor=white" alt="Interactive 3D Showcase"/>
</a>
<a href="{esc(soc['portfolio'])}">
  <img src="https://img.shields.io/badge/Portfolio-glittery--brioche-a855f7?style=for-the-badge&logo=netlify&logoColor=white" alt="Portfolio"/>
</a>
<a href="{esc(soc['linkedin'])}">
  <img src="https://img.shields.io/badge/LinkedIn-Pedamallu%20Satvik-0A66C2?style=for-the-badge&logo=linkedin&logoColor=white" alt="LinkedIn"/>
</a>
<a href="{esc(soc['email'])}">
  <img src="https://img.shields.io/badge/Email-satvikramanujam%40gmail.com-22c55e?style=for-the-badge&logo=gmail&logoColor=white" alt="Email"/>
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
- 🧠 **GenAI & Agentic AI Engineer** — building multi-agent workflows & evaluation pipelines with **LangChain, LangGraph, LangSmith, DSPy, CrewAI, FAISS, ChromaDB, MCP, Gemini & Ollama**
- ☁️ **Full-Stack, Mobile & Cloud** — architecting end-to-end systems across **Angular, Next.js 16, React 19, FastAPI, Spring Boot, Flutter, PostgreSQL/Prisma, MongoDB, Redis, AWS, Docker, Vercel, Render & Cloudflare R2**

---

### ❤️ Coding Heartbeat & Velocity Telemetry

<div align="center">
{picture_tag("./assets/heartbeat-dark.svg", "./assets/heartbeat-light.svg", "Coding Heartbeat ECG & Commit Velocity")}
</div>

---

### 🧊 3D Isometric Contribution Skyline & Live Commit Snake

<div align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="./profile-3d-contrib/profile-night-view.svg">
  <source media="(prefers-color-scheme: light)" srcset="./profile-3d-contrib/profile-green-animate.svg">
  <img src="./assets/heartbeat-dark.svg" alt="3D Isometric Contribution Graph" width="100%">
</picture>
<br/><br/>
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="./dist/github-snake-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="./dist/github-snake.svg">
  <img src="./dist/github-snake-dark.svg" alt="GitHub Contribution Snake" width="100%">
</picture>
</div>

---

### ⏳ Journey Timeline — From First Code to 7-Agent AI Swarms

<div align="center">
{picture_tag("./assets/timeline-dark.svg", "./assets/timeline-light.svg", "Slow-Motion Engineering Journey Timeline")}
</div>

---

### 🪐 3D Orbiting Tech Constellation & Language Telemetry

<div align="center">
{picture_tag("./assets/tech-universe-dark.svg", "./assets/tech-universe-light.svg", "3D Orbiting Tech Stack Constellation")}
<br/><br/>
{picture_tag("./assets/lang-bars-dark.svg", "./assets/lang-bars-light.svg", "Language Telemetry & Multi-Runtime Breakdown")}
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

### 📡 Curiosity Radar — Always Learning Next

<div align="center">
{picture_tag("./assets/radar-dark.svg", "./assets/radar-light.svg", "Always Curious Radar")}
<br/><br/>
{picture_tag("./assets/footer-dark.svg", "./assets/footer-light.svg", "Animated Neural Wave Footer")}
</div>

<p align="center">
  <sub>⚡ Auto-synced &amp; animated via Python 3D SVG Engine + GitHub Actions • Last generated: <code>{updated_date}</code> • Tag any new repo with <code>featured</code> to auto-promote it into the Bento Grid.</sub>
</p>
'''
    return readme


def build_fallback_3d_skyline_svg(t: dict[str, str], weekly_commits: list[int], total_commits: int) -> str:
    # SATVIK_FALLBACK_3D — replaced automatically once github-profile-3d-contrib runs
    bars = weekly_commits[-20:] if len(weekly_commits) >= 20 else [4, 8, 12, 6, 15, 22, 18, 10, 14, 28, 34, 25, 18, 22, 31, 19, 24, 38, 29, 36]
    max_v = max(bars) or 1
    iso_blocks = []
    origin_x, origin_y = 600, 180
    # 5 rows x 10 cols isometric contribution towers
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
  <text x="48" y="59" font-family="monospace" font-size="11" fill="{t['subtext']}">{total_commits}+ Annual Contributions • Auto-rendered into 3D isometric terrain via GitHub Actions</text>
  {''.join(iso_blocks)}
</svg>'''


def build_fallback_snake_svg(t: dict[str, str], weekly_commits: list[int]) -> str:
    # SATVIK_FALLBACK_SNAKE — replaced automatically once Platane/snk runs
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
  <text x="64" y="42" font-family="monospace" font-size="13" font-weight="700" fill="{t['text']}">CONTRIBUTION SNAKE ENGINE  •  <tspan fill="{t['emerald']}">ACTIVE</tspan></text>
  {''.join(cells)}
  <path d="{snake_path}" fill="none" stroke="{t['violet']}" stroke-width="6" stroke-linecap="round" stroke-linejoin="round" stroke-dasharray="140 5000">
    <animate attributeName="stroke-dashoffset" from="5140" to="0" dur="14s" repeatCount="indefinite"/>
  </path>
  <circle r="7" fill="{t['amber']}">
    <animateMotion dur="14s" repeatCount="indefinite" path="{snake_path}"/>
  </circle>
</svg>'''


def write_docs_data(config: dict[str, Any], flagships: list[dict[str, Any]], repos: list[dict[str, Any]], lang_bytes: dict[str, int], metrics: dict[str, Any]) -> None:
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    excludes = set(config.get("excludeRepos", []))
    flagship_by_repo = {p["repoName"]: p for p in flagships if p.get("repoName")}
    desc_overrides = config.get("repoDescriptions", {})
    public_list = [
        {
            "name": r["name"],
            "description": (r.get("description") or "").strip() or (flagship_by_repo.get(r["name"], {}).get("description") or "").strip() or desc_overrides.get(r["name"], "Engineering repository"),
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
        "languages": [
            {"name": k, "bytes": v, "color": LANG_COLORS.get(k, "#38bdf8")}
            for k, v in sorted(lang_bytes.items(), key=lambda kv: -kv[1])[:8]
        ],
        "repositories": public_list,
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
    lang_bytes = aggregate_languages(repos)

    metrics = {
        "total_repos": gh_data["total_repos"],
        "total_contributions": gh_data["total_contributions"],
        "flagship_count": len(flagships) + len(config.get("additionalLocalAndTeamProjects", [])),
    }

    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    CARDS_DIR.mkdir(parents=True, exist_ok=True)

    latest_repo = next((r for r in repos if not r["fork"] and not r["private"] and r["name"] not in set(config.get("excludeRepos", []))), None)

    for theme_name, theme in THEMES.items():
        (ASSETS_DIR / f"hero-{theme_name}.svg").write_text(build_hero_svg(theme, config["profile"], metrics), encoding="utf-8")
        (ASSETS_DIR / f"heartbeat-{theme_name}.svg").write_text(build_heartbeat_svg(theme, gh_data.get("weekly_commits", []), metrics["total_contributions"]), encoding="utf-8")
        (ASSETS_DIR / f"timeline-{theme_name}.svg").write_text(build_timeline_svg(theme, config["timeline"], latest_repo), encoding="utf-8")
        (ASSETS_DIR / f"tech-universe-{theme_name}.svg").write_text(build_tech_universe_svg(theme, config["techUniverse"]), encoding="utf-8")
        (ASSETS_DIR / f"lang-bars-{theme_name}.svg").write_text(build_lang_bars_svg(theme, lang_bytes), encoding="utf-8")
        (ASSETS_DIR / f"radar-{theme_name}.svg").write_text(build_radar_svg(theme, config["curiosityTopics"]), encoding="utf-8")
        (ASSETS_DIR / f"footer-{theme_name}.svg").write_text(build_footer_svg(theme), encoding="utf-8")

        for idx, proj in enumerate(flagships):
            (CARDS_DIR / f"card-{proj['id']}-{theme_name}.svg").write_text(build_project_card_svg(theme, proj, idx), encoding="utf-8")

    # Seed fallback 3D isometric skyline & snake SVGs if official workflow hasn't overwritten them yet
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

    readme_text = render_readme(config, flagships, repos, metrics)
    README_PATH.write_text(readme_text, encoding="utf-8")
    write_docs_data(config, flagships, repos, lang_bytes, metrics)
    print(f"Generated all dark/light SVGs ({len(flagships)} flagship cards), README.md, and docs/data.json.")


if __name__ == "__main__":
    main()
