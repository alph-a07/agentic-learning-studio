#!/usr/bin/env python3
"""
scripts/build-docs-catalog.py
MAINTAINER-ONLY (export-ignored). Renders the docs course catalogue from the
bundled starter packs plus the System Design track, so the site can
never drift from what `als init --starter <id>` actually installs.

Writes between marker comments in docs/courses.html and docs/index.html:
  <!-- catalog:start --> ... <!-- catalog:end -->              full course cards
  <!-- catalog-index:start --> ... <!-- catalog-index:end -->  compact index by category
  <!-- stat:courses -->N<!-- /stat -->, <!-- stat:topics -->N<!-- /stat -->

Usage:
  python3 scripts/build-docs-catalog.py          # rewrite docs in place
  python3 scripts/build-docs-catalog.py --check  # exit 1 if docs are stale
"""

from __future__ import annotations

import argparse
import html
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PACKS = REPO / "skills" / "als" / "resources" / "starter-packs"
DOCS = REPO / "docs"
SCRIPTS = REPO / "skills" / "als" / "scripts"
CURRICULUM_TEMPLATE = REPO / "skills" / "als" / "resources" / "CURRICULUM-template.md"

CATEGORIES = [
    ("cs-fundamentals", "CS fundamentals", "Algorithms, databases, operating systems and networks."),
    ("software-engineering", "Software engineering", "How production software is designed, built, shipped and secured."),
    ("data-and-ai", "Data & AI", "Statistics, machine learning, data platforms and LLM systems."),
    ("product", "Product", "Deciding what to build and proving that it worked."),
]
SYSTEM_DESIGN = {
    "id": "system-design",
    "title": "System Design",
    "category": "software-engineering",
    "level": "advanced",
    "summary": "The most complete course here: distributed systems, low- and high-level design, case studies and mobile.",
    "audience": "Engineers preparing for system design interviews or designing real services",
    "outcomes": [
        "Size a system from requirements using latency numbers, Little's Law and capacity estimates",
        "Choose between consistency, replication and partitioning strategies and defend the trade-off",
        "Design classic systems (feeds, chat, payments, storage) end to end with failure modes",
        "Write the architecture decision record a staff engineer would accept",
    ],
}


def _esc(text: str) -> str:
    return html.escape(text or "", quote=True)


def _fmt_int(n: int) -> str:
    return f"{n:,}"


def _hours(minutes: int) -> str:
    return f"~{round(minutes / 60)} h" if minutes else ""


def load_packs() -> list[dict]:
    courses = []
    for path in sorted(PACKS.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        topics = [t for tier in data.get("tiers", []) for c in tier.get("clusters", []) for t in c.get("topics", [])]
        courses.append({
            "id": path.stem,
            "title": data.get("courseTitle", path.stem),
            "category": data.get("category", "software-engineering"),
            "level": data.get("level", "intermediate"),
            "summary": data.get("summary", ""),
            "audience": data.get("audience", ""),
            "outcomes": data.get("outcomes", []),
            "alignment": data.get("syllabusAlignment", ""),
            "topics": len(topics),
            "minutes": int(data.get("totalEstimatedMinutes") or sum(t.get("estimatedMinutes", 0) for t in topics)),
            "tiers": [
                {"title": t.get("title", ""), "clusters": [c.get("title", "") for c in t.get("clusters", [])]}
                for t in data.get("tiers", [])
            ],
            "calculators": sorted({t["calculator"] for t in topics if t.get("calculator")}),
        })
    return courses


def load_system_design() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / ".learning-studio"
        subprocess.run(
            [sys.executable, str(SCRIPTS / "configure-curriculum.py"), "--track", "full-mastery",
             "--output-dir", str(out), "--title", "System Design"],
            check=True, capture_output=True, text=True,
        )
        manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    clusters = manifest["curriculum"]["clusters"]
    tier_titles = {}
    for line in CURRICULUM_TEMPLATE.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^# Tier (\d+)\s+[—-]\s+(.+)$", line.strip())
        if m:
            tier_titles[f"tier.{m.group(1)}"] = re.sub(r"\s*\(.*?\)\s*$", "", m.group(2)).strip()
    tiers: dict[str, list[str]] = {}
    for c in clusters:
        title = re.sub(r"^\d+\.\s*\[[^\]]+\]\s*", "", c.get("title", "")).strip()
        tiers.setdefault(c.get("tierId", "tier.0"), []).append(title)
    course = dict(SYSTEM_DESIGN)
    course.update({
        "topics": sum(len(c.get("topics", [])) for c in clusters),
        "minutes": 0,
        "tiers": [{"title": tier_titles.get(tid, tid), "clusters": names} for tid, names in tiers.items()],
        "alignment": "",
        "calculators": ["bdp", "bloom", "cache", "consistent_hash", "disk", "littles_law", "quorum", "token_bucket"],
        "modules": len(clusters),
    })
    return course


def render_card(c: dict) -> str:
    search = " ".join([c["id"], c["title"], c["summary"], c["audience"], c["alignment"]] + c["outcomes"]
                      + [t["title"] for t in c["tiers"]] + [x for t in c["tiers"] for x in t["clusters"]]).lower()
    meta = [f"<span><b>{c['topics']}</b> topics</span>"]
    if c["minutes"]:
        meta.append(f"<span>{_hours(c['minutes'])}</span>")
    meta.append(f"<span>{_esc(c['level'].capitalize())}</span>")
    outline = "\n".join(f"            <li>{_esc(t['title'])}</li>" for t in c["tiers"])
    cmd = f"als init --starter {c['id']}"
    return f'''      <article class="course" id="{_esc(c["id"])}" data-category="{_esc(c["category"])}" data-search="{_esc(search)}">
        <div class="course-body">
          <h3>{_esc(c["title"])}</h3>
          <p class="meta">{"".join(meta)}</p>
          <p class="summary">{_esc(c["summary"])}</p>
          <details>
            <summary>{len(c["tiers"])} stages</summary>
            <ol class="outline">
{outline}
            </ol>
          </details>
        </div>
        <div class="course-foot"><div class="cmd"><code>{_esc(cmd)}</code><button class="copy" type="button" onclick="copyText(this)" aria-label="Copy command to start {_esc(c["title"])}">Copy</button></div></div>
      </article>'''


def sort_key(c: dict):
    return c["title"].lower()


def render_catalog(courses: list[dict]) -> str:
    parts = []
    for cat, label, blurb in CATEGORIES:
        members = sorted((c for c in courses if c["category"] == cat), key=sort_key)
        if not members:
            continue
        cards = "\n".join(render_card(c) for c in members)
        parts.append(f'''      <section class="catalog-group" aria-labelledby="group-{cat}">
        <h2 id="group-{cat}">{_esc(label)} <small>{len(members)} courses</small></h2>
        <p>{_esc(blurb)}</p>
        <div class="course-grid">
{cards}
        </div>
      </section>''')
    return "\n".join(parts)


def render_index(courses: list[dict]) -> str:
    cols = []
    for cat, label, _ in CATEGORIES:
        members = sorted((c for c in courses if c["category"] == cat), key=sort_key)
        if not members:
            continue
        items = []
        for c in members:
            items.append(f'          <li><a href="courses.html#{_esc(c["id"])}">{_esc(c["title"])}<span>{c["topics"]}</span></a></li>')
        cols.append(f'''      <div>
        <h3>{_esc(label)}</h3>
        <ul>
{chr(10).join(items)}
        </ul>
      </div>''')
    return '    <div class="course-index">\n' + "\n".join(cols) + "\n    </div>"


def _replace_block(text: str, name: str, body: str) -> str:
    pattern = re.compile(rf"(<!-- {name}:start -->)(.*?)(\s*<!-- {name}:end -->)", re.S)
    if not pattern.search(text):
        raise SystemExit(f"marker '{name}' not found")
    return pattern.sub(lambda m: m.group(1) + "\n" + body + m.group(3), text, count=1)


def _replace_stat(text: str, name: str, value: str) -> str:
    return re.sub(rf"(<!-- stat:{name} -->)(.*?)(<!-- /stat -->)", lambda m: m.group(1) + value + m.group(3), text)


def build() -> dict[Path, str]:
    courses = load_packs() + [load_system_design()]
    total_topics = sum(c["topics"] for c in courses)
    stats = {"courses": str(len(courses)), "topics": _fmt_int(total_topics)}
    outputs = {}
    for path, blocks in ((DOCS / "courses.html", {"catalog": render_catalog(courses)}),
                         (DOCS / "index.html", {"catalog-index": render_index(courses)})):
        text = path.read_text(encoding="utf-8")
        for name, body in blocks.items():
            text = _replace_block(text, name, body)
        for name, value in stats.items():
            text = _replace_stat(text, name, value)
        outputs[path] = text
    return outputs


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    ap.add_argument("--check", action="store_true", help="Fail if the docs are out of date")
    args = ap.parse_args()
    outputs = build()
    stale = [p for p, text in outputs.items() if p.read_text(encoding="utf-8") != text]
    if args.check:
        for p in stale:
            print(f"stale: {p.relative_to(REPO)} (run python3 scripts/build-docs-catalog.py)")
        return 1 if stale else 0
    for p in stale:
        p.write_text(outputs[p], encoding="utf-8")
        print(f"updated {p.relative_to(REPO)}")
    if not stale:
        print("docs catalogue already up to date")
    return 0


if __name__ == "__main__":
    sys.exit(main())
