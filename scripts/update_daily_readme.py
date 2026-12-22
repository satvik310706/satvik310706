#!/usr/bin/env python3
"""
Daily README Pulse Updater (100% Python Standard Library)
--------------------------------------------------------
Updates only the <!-- DAILY-PULSE:START --> ... <!-- DAILY-PULSE:END -->
block inside README.md with a crisp Morning or Evening edition containing:
  - Accurate IST (UTC+05:30) and UTC timestamps
  - Rotating, stack-relevant engineering tip (62 curated tips)
  - Rotating project spotlight read from projects.config.json

Also provides --count-today to count how many daily-pulse commits have already
landed on the current UTC calendar day so GitHub Actions stays strictly at
2 daily commits even with a safety-net catch-up cron.
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import pathlib
import re
import subprocess
import sys
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "projects.config.json"
README_PATH = ROOT / "README.md"

START_MARKER = "<!-- DAILY-PULSE:START -->"
END_MARKER = "<!-- DAILY-PULSE:END -->"
COMMIT_SUBJECT_PREFIX = "docs(readme): daily "
IST_TZ = dt.timezone(dt.timedelta(hours=5, minutes=30), name="IST")

# 62 concise, high-signal tips spanning GenAI, Full-Stack, Cloud & CS foundations.
ENGINEERING_TIPS: list[tuple[str, str]] = [
    ("FastAPI", "Use `Depends()` with async context managers for DB sessions so connections close cleanly even when a route raises."),
    ("LangGraph", "Keep graph state schemas minimal and typed; store large documents by reference ID rather than stuffing raw text into checkpoints."),
    ("PostgreSQL", "Always index foreign keys and columns used in `WHERE`/`ORDER BY` — Postgres does not auto-index referencing FK columns."),
    ("Angular", "Prefer Signals and `ChangeDetectionStrategy.OnPush` for dashboards so only affected subtrees re-render on live telemetry updates."),
    ("RAG", "Hybrid search (BM25 + dense vector embeddings) fused with Reciprocal Rank Fusion consistently beats pure vector search on exact IDs and acronyms."),
    ("Docker", "Order Dockerfile layers from least-volatile (system deps, lockfile) to most-volatile (app code) to maximize build cache hits."),
    ("Git", "When debugging a regression, `git bisect` finds the exact offending commit in O(log n) steps instead of scanning commit history manually."),
    ("Redis", "Add short random jitter to cache TTLs to prevent cache stampedes when popular keys expire at the exact same second."),
    ("TypeScript", "Use discriminated unions with `never` exhaustiveness checks so adding a new state immediately surfaces every unhandled branch."),
    ("LLM Eval", "Track retrieval recall separately from generation faithfulness in LangSmith/DeepEval — bad answers are often retrieval bugs."),
    ("Next.js", "Keep data fetching and secret keys in Server Components; push `'use client'` down to the smallest interactive leaf component."),
    ("API Design", "Accept an `Idempotency-Key` header on payment and booking `POST` endpoints so client retries never create duplicate charges."),
    ("Python", "Use `dataclasses(slots=True)` or Pydantic v2 models for hot-path payloads to cut memory overhead and catch schema drift early."),
    ("MCP", "Design MCP tools with narrow, composable JSON schemas and explicit error hints so agents recover in one retry instead of looping."),
    ("Security", "Never interpolate user input into SQL, shell commands, or SVG/HTML templates; use parameterized queries and context-aware escaping."),
    ("Observability", "Emit structured JSON logs with a shared `request_id` across frontend, API gateway, and background workers for instant trace correlation."),
    ("Prisma", "Watch for N+1 queries inside loops; batch relations with `include` or `findMany({ where: { id: { in: ids } } })`."),
    ("Celery", "Make background tasks idempotent and set explicit `acks_late=True` with bounded retries so worker restarts never drop jobs silently."),
    ("DSPy", "Version your evaluation dataset before tuning prompts — optimizing against 50 labeled examples beats hours of ad-hoc prompt tweaking."),
    ("GitHub Actions", "Schedule cron jobs at off-peak non-zero minutes (like `17 3 * * *`) to avoid top-of-hour queue congestion and delayed runs."),
    ("Async IO", "Never call blocking sync I/O (like `requests.get` or heavy CPU parsing) directly inside an `async def` FastAPI endpoint."),
    ("Frontend", "Use `prefers-color-scheme` inside `<picture>` tags so README SVGs and documentation visuals adapt automatically to dark and light themes."),
    ("gRPC", "Define explicit RPC deadlines on every client call; missing timeouts let one slow downstream service exhaust the entire worker pool."),
    ("MongoDB", "Model collections around your dominant read pattern, and add compound indexes following the Equality-Sort-Range rule."),
    ("Testing", "Write contract tests around external payment/webhook payloads using saved fixtures so breaking SDK upgrades fail before deploy."),
    ("Cloudflare R2", "Serve generated PDFs and assets with short-lived presigned URLs instead of making private user documents publicly readable."),
    ("React", "Lift state only as high as the closest common ancestor; deriving values during render beats synchronizing redundant `useEffect` state."),
    ("Vector DB", "Chunk documents along semantic boundaries (headings, functions, paragraphs) with modest overlap rather than blind fixed character cuts."),
    ("Payments", "Always verify webhook signatures using raw request bytes and constant-time comparison before mutating order or booking status."),
    ("SQL", "Use `EXPLAIN (ANALYZE, BUFFERS)` on slow queries to compare estimated vs. actual row counts and spot sequential scans early."),
    ("CI/CD", "Set a shared `concurrency` group on bot workflows that push to `main` so parallel runs serialize cleanly without non-fast-forward failures."),
    ("AI Agents", "Put hard step budgets, tool allowlists, and human-in-the-loop approval gates around any agent action that mutates external state."),
    ("Linux", "Check disk, inode, and socket limits (`df -hi`, `ulimit -n`) when a healthy server starts failing new writes or connections."),
    ("Spring Boot", "Validate DTOs at controller boundaries with `@Valid` and keep transaction scopes tight around database writes, not external HTTP calls."),
    ("Flutter", "Isolate expensive JSON parsing with `compute()` or `Isolate.run()` so animations stay locked at 60/120 fps on mid-range devices."),
    ("Caching", "Include schema or prompt version prefixes in Redis keys so rolling out a new format never breaks deserialization for live pods."),
    ("GitHub Actions", "Set `permissions: contents: read` at the workflow root by default and grant `write` only to jobs that genuinely push commits."),
    ("Tailwind", "Extract repeated UI patterns into reusable components rather than long duplicated utility strings or premature `@apply` rules."),
    ("Prompting", "Ask LLMs for structured JSON outputs validated by Pydantic/Zod, and handle refusals or malformed fields with bounded retries."),
    ("Reliability", "Add exponential backoff with full jitter on upstream API retries so recovering services are not knocked over again."),
    ("Databases", "Treat migrations as forward-only and additive (expand → migrate → contract) so zero-downtime deploys can roll back safely."),
    ("Web Perf", "Defer non-critical scripts, size images explicitly to prevent layout shift, and measure real LCP/INP before micro-optimizing."),
    ("Neo4j", "Anchor Cypher `MATCH` clauses on indexed node labels and unique properties to avoid full graph scans on multi-hop traversals."),
    ("Python", "Prefer `pathlib.Path` over string concatenation for file paths and always pass `encoding='utf-8'` when reading or writing text."),
    ("Architecture", "Push business logic into pure, framework-free service functions so the same core works from HTTP routes, CLI scripts, and workers."),
    ("Git", "Use conventional commit prefixes (`feat:`, `fix:`, `docs:`, `chore:`) so git logs remain scannable for humans and release tools."),
    ("Accessibility", "Ensure every icon-only button has an accessible label and preserve visible focus outlines for keyboard-first navigation."),
    ("Embeddings", "Store the embedding model name and dimension alongside every vector collection so future model upgrades never mix incompatible spaces."),
    ("Playwright", "Wait on observable UI locators and assertions (`expect(locator).toBeVisible()`) instead of brittle fixed `sleep()` delays."),
    ("Rate Limiting", "Apply per-user and per-IP token buckets on auth and LLM endpoints to protect both uptime and token budgets from spikes."),
    ("Containers", "Run production containers as a non-root user with a minimal base image and a working `HEALTHCHECK` probe."),
    ("TypeScript", "Enable `strict: true` and `noUncheckedIndexedAccess` on new projects to eliminate silent `undefined` bugs at compile time."),
    ("FastAPI", "Use `Annotated[T, Query(...)]` and strict `response_model` definitions so OpenAPI docs stay accurate and internal fields never leak."),
    ("Multi-Agent", "Have a dedicated verifier agent check tool outputs and citations against retrieved sources before returning a final response."),
    ("Search", "Normalize whitespace and lowercase carefully for exact filters, and debounce search-as-you-type requests to keep backends calm."),
    ("Queues", "Monitor dead-letter queue depth alongside consumer lag; a quiet DLQ alert catches poison-pill messages before users report missing tickets."),
    ("i18n", "Keep locale keys semantic (`booking.confirm_cta`) and format dates/currencies with `Intl` APIs instead of manual string templates."),
    ("Debugging", "Shrink the failing input to a minimal reproducible test case before proposing a fix — the root cause usually surfaces halfway through."),
    ("GitHub", "Profile README commits only light up your contribution graph when the commit author email matches an email linked to your GitHub account."),
    ("Compilers", "Table-driven DFAs tokenize source input in linear O(n) time with predictable memory — ideal for custom DSLs and config parsers."),
    ("Documentation", "Document the *why* behind non-obvious architectural trade-offs and constraints; code already explains the *what*."),
    ("Systems", "Measure before optimizing: a 30-second profile pinpoints real hot paths faster than guessing where latency hides."),
]


def esc(value: Any) -> str:
    return html.escape(str(value or ""), quote=True)


def safe_url(raw: Any, fallback: str) -> str:
    url = str(raw or "").strip()
    if url.startswith("https://") or url.startswith("http://"):
        return url
    return fallback


def collect_spotlights(config: dict[str, Any]) -> list[dict[str, str]]:
    gh_url = safe_url(
        config.get("profile", {}).get("socials", {}).get("github"),
        "https://github.com/satvik310706",
    )
    items: list[dict[str, str]] = []
    for proj in config.get("featuredProjects", []):
        stack = " · ".join(str(s) for s in proj.get("stack", [])[:3])
        items.append({
            "title": str(proj.get("title") or "Featured Build"),
            "subtitle": str(proj.get("subtitle") or proj.get("category") or "Production System"),
            "stack": stack or "Engineering",
            "url": safe_url(proj.get("url") or proj.get("repoUrl"), gh_url),
        })
    for proj in config.get("additionalLocalAndTeamProjects", []):
        stack = " · ".join(str(s) for s in proj.get("stack", [])[:3])
        items.append({
            "title": str(proj.get("title") or "Engineering System"),
            "subtitle": str(proj.get("category") or "Engineering Build"),
            "stack": stack or "Engineering",
            "url": gh_url,
        })
    if not items:
        items.append({
            "title": "GitHub Profile",
            "subtitle": "Open-Source Engineering",
            "stack": "TypeScript · Python · GenAI",
            "url": gh_url,
        })
    return items


def build_daily_pulse_block(
    config: dict[str, Any],
    now_utc: dt.datetime | None = None,
    slot: str = "morning",
) -> str:
    ts_utc = (now_utc or dt.datetime.now(dt.timezone.utc)).astimezone(dt.timezone.utc)
    ts_ist = ts_utc.astimezone(IST_TZ)

    normalized_slot = "evening" if slot == "evening" else "morning"
    slot_idx = 1 if normalized_slot == "evening" else 0
    badge = "🌙 Evening Pulse" if normalized_slot == "evening" else "☀️ Morning Pulse"
    edition = "Edition 2/2" if normalized_slot == "evening" else "Edition 1/2"

    day_of_year = ts_utc.timetuple().tm_yday
    days_in_year = 366 if dt.date(ts_utc.year, 12, 31).timetuple().tm_yday == 366 else 365
    rotation_idx = day_of_year * 2 + slot_idx

    tip_topic, tip_text = ENGINEERING_TIPS[rotation_idx % len(ENGINEERING_TIPS)]
    spotlights = collect_spotlights(config)
    spotlight = spotlights[rotation_idx % len(spotlights)]

    # Render inline backticks in tips cleanly as HTML <code> tags after escaping.
    tip_html = re.sub(r"`([^`]+)`", r"<code>\1</code>", esc(tip_text))

    ist_str = ts_ist.strftime("%Y-%m-%d %H:%M IST")
    utc_str = ts_utc.strftime("%H:%M UTC")
    workflow_link = "./.github/workflows/daily-readme-pulse.yml"

    return "\n".join([
        START_MARKER,
        '<div align="center">',
        "<table>",
        "  <tr>",
        '    <td align="left" width="60%">',
        f"      <b>{badge}</b> • <code>Day {day_of_year}/{days_in_year}</code> • <b>{edition}</b><br/>",
        f"      <sub><b>{esc(tip_topic)} Tip:</b> {tip_html}</sub>",
        "    </td>",
        '    <td align="left" width="40%">',
        f'      <b>🔦 Spotlight:</b> <a href="{esc(spotlight["url"])}"><b>{esc(spotlight["title"])}</b></a><br/>',
        f'      <sub>{esc(spotlight["subtitle"])} • <i>{esc(spotlight["stack"])}</i></sub>',
        "    </td>",
        "  </tr>",
        "</table>",
        f'<sub>🕒 Last pulse: <code>{ist_str}</code> (<code>{utc_str}</code>) • Flow: <b>2 automated README commits/day</b> • <a href="{workflow_link}">View workflow</a></sub>',
        "</div>",
        END_MARKER,
    ])


def replace_pulse_block(readme_text: str, new_block: str) -> str:
    pattern = re.compile(
        re.escape(START_MARKER) + r".*?" + re.escape(END_MARKER),
        flags=re.DOTALL,
    )
    if pattern.search(readme_text):
        return pattern.sub(lambda _m: new_block, readme_text, count=1)

    section_md = (
        "\n---\n\n"
        "### ⚡ Daily Engineering Pulse *(Auto-Updated 2× Daily)*\n\n"
        f"{new_block}\n"
    )
    anchor = '<br/><br/>\n<picture>\n  <source media="(prefers-color-scheme: dark)" srcset="./assets/footer-dark.svg">'
    if anchor in readme_text:
        footer_part = anchor.replace("<br/><br/>\n", "", 1)
        return readme_text.replace(anchor, f'</div>\n{section_md}\n<div align="center">\n{footer_part}', count=1)
    return readme_text.rstrip() + "\n" + section_md


def count_today_pulse_commits(repo_root: pathlib.Path, utc_date_str: str) -> int:
    try:
        proc = subprocess.run(
            ["git", "log", "-n", "100", "--format=%aI%x1f%s"],
            cwd=str(repo_root),
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except Exception as exc:
        print(f"[warn] git log inspection failed: {exc}", file=sys.stderr)
        return 0

    count = 0
    for line in proc.stdout.splitlines():
        if "\x1f" not in line:
            continue
        author_iso, subject = line.split("\x1f", 1)
        if not subject.startswith(COMMIT_SUBJECT_PREFIX):
            continue
        try:
            # Handle trailing 'Z' on Python <3.11 cleanly as well.
            parsed = dt.datetime.fromisoformat(author_iso.replace("Z", "+00:00"))
            commit_utc_date = parsed.astimezone(dt.timezone.utc).strftime("%Y-%m-%d")
        except ValueError:
            continue
        if commit_utc_date == utc_date_str:
            count += 1
    return count


def parse_now_utc(raw: str | None) -> dt.datetime:
    if not raw:
        return dt.datetime.now(dt.timezone.utc)
    parsed = dt.datetime.fromisoformat(raw.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return parsed.astimezone(dt.timezone.utc)


def main() -> int:
    parser = argparse.ArgumentParser(description="Update the Daily Engineering Pulse block in README.md.")
    parser.add_argument("--slot", choices=("auto", "morning", "evening"), default="auto")
    parser.add_argument("--max-per-day", type=int, default=2)
    parser.add_argument("--count-today", action="store_true", help="Print today's UTC daily-pulse commit count and exit.")
    parser.add_argument("--repo-root", type=pathlib.Path, default=ROOT)
    parser.add_argument("--config", type=pathlib.Path, default=None)
    parser.add_argument("--readme", type=pathlib.Path, default=None)
    parser.add_argument("--now", default=None, help="Optional ISO-8601 timestamp override (UTC assumed if naive).")
    parser.add_argument("--dry-run", action="store_true", help="Print generated block without modifying README.md.")
    args = parser.parse_args()

    repo_root = args.repo_root.resolve()
    config_path = (args.config or (repo_root / "projects.config.json")).resolve()
    readme_path = (args.readme or (repo_root / "README.md")).resolve()

    now_utc = parse_now_utc(args.now)
    utc_date = now_utc.strftime("%Y-%m-%d")
    today_count = count_today_pulse_commits(repo_root, utc_date)

    if args.count_today:
        print(today_count)
        return 0

    if args.slot == "auto":
        if today_count >= args.max_per_day:
            print(f"skipped: {today_count}/{args.max_per_day} daily-pulse commits already landed for {utc_date} UTC.")
            return 0
        chosen_slot = "morning" if today_count == 0 else "evening"
    else:
        chosen_slot = args.slot

    config = json.loads(config_path.read_text(encoding="utf-8"))
    pulse_block = build_daily_pulse_block(config, now_utc=now_utc, slot=chosen_slot)

    if args.dry_run:
        print(pulse_block)
        print(f"\n[dry-run] slot={chosen_slot} date={utc_date} today_before={today_count}")
        return 0

    readme_text = readme_path.read_text(encoding="utf-8")
    updated = replace_pulse_block(readme_text, pulse_block)
    readme_path.write_text(updated, encoding="utf-8", newline="\n")
    print(f"updated: slot={chosen_slot} date={utc_date} today_before={today_count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
