#!/usr/bin/env python3
"""
scripts/build-docs-catalog.py
MAINTAINER-ONLY (export-ignored). Renders the docs course catalogue from the
bundled starter packs plus the System Design track, so the site can
never drift from what `als init --starter <id>` actually installs.

Writes between marker comments in docs/courses.html, docs/index.html and docs/sitemap.xml:
  <!-- catalog:start --> ... <!-- catalog:end -->              full course cards
  <!-- catalog-index:start --> ... <!-- catalog-index:end -->  compact index by category
  <!-- course-pages:start --> ... <!-- course-pages:end -->    sitemap entries
  <!-- stat:courses -->N<!-- /stat -->, <!-- stat:topics -->N<!-- /stat -->
and generates one curriculum page per course in docs/courses/<id>.html.

Usage:
  python3 scripts/build-docs-catalog.py          # rewrite docs in place
  python3 scripts/build-docs-catalog.py --check  # exit 1 if docs are stale
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PACKS = REPO / "skills" / "als" / "resources" / "starter-packs"
DOCS = REPO / "docs"
COURSE_PAGES = DOCS / "courses"
SITE_URL = "https://alph-a07.github.io/agentic-learning-studio"
CURRICULUM_TEMPLATE = REPO / "skills" / "als" / "resources" / "CURRICULUM-template.md"

CATEGORIES = [
    ("cs-fundamentals", "CS fundamentals", "Algorithms, databases, operating systems and networks."),
    ("software-engineering", "Software engineering", "How production software is designed, built, shipped and secured."),
    ("data-and-ai", "Data & AI", "Statistics, machine learning, data platforms and LLM systems."),
    ("product", "Product", "Deciding what to build and proving that it worked."),
]
# Shown first on the catalogue and the home page, in this order.
POPULAR = ["system-design", "dsa", "ai-ml-systems", "high-level-design", "low-level-design", "machine-learning-foundations"]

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
    "prerequisites": [],
    "tierCodes": None,
}

# Shorter courses cut from the same syllabus; each ends with the practice tier (4).
SYSTEM_DESIGN_PARTS = [
    {
        "id": "system-design-fundamentals",
        "title": "System Design Fundamentals",
        "category": "software-engineering",
        "level": "intermediate",
        "summary": "APIs, databases, caching, queues and back-of-envelope maths: the building blocks every design leans on.",
        "audience": "Engineers new to system design, or anyone about to start High-Level or Mobile System Design",
        "outcomes": [
            "Pick a transport, API style and pagination scheme for a service and justify it",
            "Explain indexes, transactions and isolation levels well enough to choose a database",
            "Place a cache and a queue in a design and state the consistency and delivery guarantees you get",
            "Estimate QPS, storage and availability from requirements in a few minutes",
        ],
        "prerequisites": ["Comfort writing a small web service in any language", "Basic SQL"],
        "tierCodes": ["0", "4"],
    },
    {
        "id": "low-level-design",
        "title": "Low-Level Design",
        "category": "software-engineering",
        "level": "intermediate",
        "summary": "Object modelling, patterns in context, state machines, concurrency and the classic LLD interview problems.",
        "audience": "Engineers preparing for machine-coding or LLD rounds, or wanting cleaner class-level design",
        "outcomes": [
            "Turn a vague requirement into entities, invariants and clear ownership",
            "Choose a design pattern from the shape of the problem and spot when one is misused",
            "Model workflows as explicit state machines and make classes safe under concurrency",
            "Solve classic LLD problems (parking lot, rate limiter, booking, expense splitting) end to end with tests",
        ],
        "prerequisites": ["Fluency in one object-oriented language (Java, C++, Python, Kotlin, ...)", "Basic data structures"],
        "tierCodes": ["1", "4"],
    },
    {
        "id": "high-level-design",
        "title": "High-Level Design",
        "category": "software-engineering",
        "level": "advanced",
        "summary": "Scaling, partitioning, replication, consensus, storage, caching, messaging and 20+ classic case studies.",
        "audience": "Engineers preparing for HLD interviews or designing services that have to scale",
        "outcomes": [
            "Scale a service with load balancing, partitioning and replication, and say what each costs",
            "Choose consistency, coordination and storage strategies and defend the trade-off",
            "Design feeds, chat, video, payments and other classic systems end to end with failure modes",
            "Narrate a design under interview time pressure and write the decision record afterwards",
        ],
        "prerequisites": ["System Design Fundamentals, or working knowledge of APIs, databases, caching and queues"],
        "tierCodes": ["2", "4"],
    },
    {
        "id": "mobile-system-design",
        "title": "Mobile System Design",
        "category": "software-engineering",
        "level": "advanced",
        "summary": "Offline-first data, sync and conflict resolution, networking, feeds, media and push for apps at scale.",
        "audience": "Mobile engineers preparing for mobile system design interviews or leading app architecture",
        "outcomes": [
            "Split responsibilities between client and server under battery, network and storage limits",
            "Design offline-first storage and a sync protocol with a defensible conflict strategy",
            "Build the networking, pagination and media layers of a large app and explain the trade-offs",
            "Walk through mobile case studies (chat, feed, uploads, maps, payments) end to end",
        ],
        "prerequisites": ["Built or studied a native or cross-platform mobile app", "System Design Fundamentals helps but is optional"],
        "tierCodes": ["3", "4"],
    },
]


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
        tiers = []
        for tier in data.get("tiers", []):
            modules = []
            for c in tier.get("clusters", []):
                modules.append({
                    "code": c.get("code", ""),
                    "title": c.get("title", ""),
                    "description": c.get("description", ""),
                    "topics": [
                        {"title": t.get("title", ""), "detail": t.get("understandSpec", ""),
                         "minutes": int(t.get("estimatedMinutes") or 0)}
                        for t in c.get("topics", [])
                    ],
                })
            tiers.append({"title": tier.get("title", ""), "description": tier.get("description", ""), "modules": modules})
        topics = [t for tier in tiers for m in tier["modules"] for t in m["topics"]]
        courses.append({
            "id": path.stem,
            "title": data.get("courseTitle", path.stem),
            "category": data.get("category", "software-engineering"),
            "level": data.get("level", "intermediate"),
            "summary": data.get("summary", ""),
            "audience": data.get("audience", ""),
            "outcomes": data.get("outcomes", []),
            "prerequisites": data.get("prerequisites", []),
            "alignment": data.get("syllabusAlignment", ""),
            "topics": len(topics),
            "minutes": int(data.get("totalEstimatedMinutes") or sum(t["minutes"] for t in topics)),
            "tiers": tiers,
        })
    return courses


def _parse_system_design_template() -> list[dict]:
    tiers: list[dict] = []
    section = ""
    pending_description = False
    for raw in CURRICULUM_TEMPLATE.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        m = re.match(r"^# Tier (\d+)\s+[—-]\s+(.+)$", line)
        if m:
            title = re.sub(r"\s*\(.*?\)\s*$", "", m.group(2)).strip()
            tiers.append({"code": m.group(1), "title": title, "description": "", "modules": []})
            pending_description = True
            continue
        if pending_description and line.startswith("*") and line.endswith("*") and tiers:
            tiers[-1]["description"] = line.strip("*").strip()
            pending_description = False
            continue
        m = re.match(r"^## .*?\d+\.\s*\[([^\]]+)\]\s*(.+)$", line)
        if m and tiers:
            tiers[-1]["modules"].append({"code": m.group(1), "title": m.group(2).strip(), "description": "", "topics": []})
            section = ""
            pending_description = False
            continue
        if line.startswith("### "):
            section = line[4:]
            continue
        if section.startswith("Atomic Topics") and line.startswith("- [ ]") and tiers and tiers[-1]["modules"]:
            text = re.sub(r"^- \[ \]\s*", "", line)
            text = re.split(r"\s+—\s+\*Tick off", text)[0]
            title, _, detail = text.partition(" — ")
            detail = detail.strip()
            tiers[-1]["modules"][-1]["topics"].append({
                "title": title.strip(),
                "detail": detail[:1].upper() + detail[1:] if detail else "",
                "minutes": 0,
            })
    return tiers


def load_system_design() -> list[dict]:
    """The System Design course plus the shorter courses cut from the same syllabus."""
    all_tiers = _parse_system_design_template()
    courses = []
    for meta in [SYSTEM_DESIGN] + SYSTEM_DESIGN_PARTS:
        codes = meta["tierCodes"]
        tiers = [t for t in all_tiers if codes is None or t["code"] in codes]
        course = {k: v for k, v in meta.items() if k != "tierCodes"}
        course.update({
            "topics": sum(len(m["topics"]) for t in tiers for m in t["modules"]),
            "minutes": 0,
            "tiers": tiers,
            "alignment": "",
        })
        courses.append(course)
    full, parts = courses[0], courses[1:]
    full["related"] = {"label": "Also available as four shorter courses",
                       "courses": [(p["id"], p["title"], p["topics"]) for p in parts]}
    for p in parts:
        p["partOf"] = full["id"]
        p["related"] = {"label": "Part of",
                        "courses": [(full["id"], f"the full {full['title']} course", full["topics"])],
                        "note": "Every stage here comes from the full course, so your progress carries the same topic names."}
    return courses


def _meta_spans(c: dict) -> list[str]:
    meta = [f"<span><b>{c['topics']}</b> topics</span>"]
    if c["minutes"]:
        meta.append(f"<span>{_hours(c['minutes'])}</span>")
    meta.append(f"<span>{_esc(c['level'].capitalize())}</span>")
    return meta


def _topic_titles(c: dict) -> list[str]:
    return [t["title"] for tier in c["tiers"] for m in tier["modules"] for t in m["topics"]]


def render_card(c: dict, featured: bool = False) -> str:
    search = " ".join(
        [c["id"], c["title"], c["summary"], c["audience"], c["alignment"]] + c["outcomes"]
        + [t["title"] for t in c["tiers"]] + [m["title"] for t in c["tiers"] for m in t["modules"]]
        + _topic_titles(c)
    ).lower()
    cmd = f"als init --starter {c['id']}"
    page = f"courses/{c['id']}.html"
    anchor = 'data-featured="true"' if featured else f'id="{_esc(c["id"])}"'
    badge = '<span class="badge-popular">Popular</span>' if c["id"] in POPULAR else ""
    return f'''      <article class="course" {anchor} data-category="{_esc(c["category"])}" data-search="{_esc(search)}">
        <div class="course-body">
          <h3><a href="{page}">{_esc(c["title"])}</a>{badge}</h3>
          <p class="meta">{"".join(_meta_spans(c))}</p>
          <p class="summary">{_esc(c["summary"])}</p>
          <a class="course-link" href="{page}">See all {c["topics"]} topics in {len(c["tiers"])} stages</a>
        </div>
        <div class="course-foot"><div class="cmd"><code>{_esc(cmd)}</code><button class="copy" type="button" onclick="copyText(this)" aria-label="Copy command to start {_esc(c["title"])}">Copy</button></div></div>
      </article>'''


def sort_key(c: dict):
    rank = POPULAR.index(c["id"]) if c["id"] in POPULAR else len(POPULAR)
    return (rank, c["title"].lower())


def _popular(courses: list[dict]) -> list[dict]:
    by_id = {c["id"]: c for c in courses}
    return [by_id[i] for i in POPULAR if i in by_id]


def render_catalog(courses: list[dict]) -> str:
    popular = _popular(courses)
    cards = "\n".join(render_card(c, featured=True) for c in popular)
    parts = [f'''      <section class="catalog-group catalog-featured" aria-labelledby="group-popular">
        <h2 id="group-popular">Popular <small>{len(popular)} courses</small></h2>
        <p>Where most people start. Every course is also listed under its subject below.</p>
        <div class="course-grid">
{cards}
        </div>
      </section>''']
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
    for cat, label, _ in [("popular", "Popular", "")] + CATEGORIES:
        if cat == "popular":
            members = _popular(courses)
        else:
            members = sorted((c for c in courses if c["category"] == cat), key=sort_key)
        if not members:
            continue
        items = []
        for c in members:
            items.append(f'          <li><a href="courses/{_esc(c["id"])}.html">{_esc(c["title"])}<span>{c["topics"]}</span></a></li>')
        cols.append(f'''      <div>
        <h3>{_esc(label)}</h3>
        <ul>
{chr(10).join(items)}
        </ul>
      </div>''')
    return '    <div class="course-index">\n' + "\n".join(cols) + "\n    </div>"


def _site_chrome() -> tuple[str, str, str]:
    """Head boilerplate, header and footer from courses.html, rewritten for pages one level down."""
    text = (DOCS / "courses.html").read_text(encoding="utf-8")
    fonts = re.search(r'<link rel="preconnect" href="https://fonts.googleapis.com"/>.*?<link rel="stylesheet" href="styles.css"/>', text, re.S).group(0)
    theme = re.search(r"<script>\s*\(function \(\) \{.*?</script>", text, re.S).group(0)
    header = re.search(r'<header class="site-header">.*?</header>', text, re.S).group(0)
    footer = re.search(r'<footer class="site-footer".*?</footer>', text, re.S).group(0)

    def relink(block: str) -> str:
        return re.sub(r'(href|src)="(?!https?:|#|mailto:)([^"]+)"', r'\1="../\2"', block)

    head = relink(fonts) + "\n" + theme
    return head, relink(header).replace(' aria-current="page"', ""), relink(footer)


def render_course_page(c: dict, chrome: tuple[str, str, str]) -> str:
    head, header, footer = chrome
    category = next((label for cat, label, _ in CATEGORIES if cat == c["category"]), "")
    url = f"{SITE_URL}/courses/{c['id']}.html"
    title = f"{c['title']} curriculum · Agentic Learning Studio"
    description = f"{c['title']}: {c['topics']} topics in {len(c['tiers'])} stages. {c['summary']}"
    cmd = f"als init --starter {c['id']}"

    overview = []
    if c["audience"]:
        overview.append(f'          <div class="overview-block"><h2>Who it is for</h2><p>{_esc(c["audience"])}</p></div>')
    if c["outcomes"]:
        items = "".join(f"<li>{_esc(o)}</li>" for o in c["outcomes"])
        overview.append(f'          <div class="overview-block"><h2>By the end you can</h2><ul>{items}</ul></div>')
    if c["prerequisites"]:
        items = "".join(f"<li>{_esc(p)}</li>" for p in c["prerequisites"])
        overview.append(f'          <div class="overview-block"><h2>Before you start</h2><ul>{items}</ul></div>')
    if c["alignment"]:
        overview.append(f'          <div class="overview-block overview-wide"><h2>Maps to</h2><p>{_esc(c["alignment"])}</p></div>')
    related = c.get("related")
    if related:
        links = "".join(
            f'<li><a href="{_esc(rid)}.html">{_esc(rtitle)}</a> <span>{rtopics} topics</span></li>'
            for rid, rtitle, rtopics in related["courses"]
        )
        note = f'<p>{_esc(related["note"])}</p>' if related.get("note") else ""
        overview.append(f'          <div class="overview-block overview-wide related-courses"><h2>{_esc(related["label"])}</h2><ul>{links}</ul>{note}</div>')

    nav_items = []
    stages = []
    for i, tier in enumerate(c["tiers"], 1):
        count = sum(len(m["topics"]) for m in tier["modules"])
        nav_items.append(f'            <li><a href="#stage-{i}">{_esc(tier["title"])}<span>{count}</span></a></li>')
        modules = []
        for m in tier["modules"]:
            topics = []
            for t in m["topics"]:
                minutes = f'<small>{t["minutes"]} min</small>' if t["minutes"] else ""
                if t["detail"]:
                    topics.append(
                        f'                <li><details><summary><span>{_esc(t["title"])}</span>{minutes}</summary>'
                        f'<p>{_esc(t["detail"])}</p></details></li>'
                    )
                else:
                    topics.append(f'                <li><div class="topic-plain"><span>{_esc(t["title"])}</span>{minutes}</div></li>')
            desc = f'\n              <p class="module-desc">{_esc(m["description"])}</p>' if m["description"] else ""
            modules.append(f'''            <div class="module">
              <h3><span class="module-code">{_esc(m["code"])}</span>{_esc(m["title"])}<small>{len(m["topics"])} topics</small></h3>{desc}
              <ol class="topics">
{chr(10).join(topics)}
              </ol>
            </div>''')
        stage_desc = f'\n            <p>{_esc(tier["description"])}</p>' if tier["description"] else ""
        stages.append(f'''        <section class="stage" id="stage-{i}" aria-labelledby="stage-{i}-title">
          <header class="stage-head">
            <span class="stage-num">Stage {i} · {count} topics</span>
            <h2 id="stage-{i}-title">{_esc(tier["title"])}</h2>{stage_desc}
          </header>
{chr(10).join(modules)}
        </section>''')

    return f'''<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>{_esc(title)}</title>
<meta name="description" content="{_esc(description)}"/>
<link rel="canonical" href="{url}"/>
<meta name="robots" content="index, follow"/>
<meta property="og:type" content="website"/>
<meta property="og:title" content="{_esc(title)}"/>
<meta property="og:description" content="{_esc(description)}"/>
<meta property="og:url" content="{url}"/>
<meta property="og:image" content="{SITE_URL}/og-image.png"/>
<meta name="twitter:card" content="summary_large_image"/>
<meta name="theme-color" content="#f6f2ea"/>
<link rel="icon" href="../favicon.svg" type="image/svg+xml"/>
<link rel="alternate icon" href="../favicon.ico" type="image/x-icon"/>
{head}
</head>
<body>
<a class="skip-link" href="#syllabus">Skip to the curriculum</a>

{header}

<main>
  <section class="page-head course-head">
    <div class="wrap">
      <nav class="crumbs" aria-label="Breadcrumb"><a href="../courses.html">Courses</a><span aria-hidden="true">/</span><a href="../courses.html?category={_esc(c["category"])}">{_esc(category)}</a></nav>
      <h1>{_esc(c["title"])}</h1>
      <p class="meta course-meta">{"".join(_meta_spans(c))}<span>{len(c["tiers"])} stages</span></p>
      <p class="lead">{_esc(c["summary"])}</p>
      <div class="cmd course-cmd"><code>{_esc(cmd)}</code><button class="copy" type="button" onclick="copyText(this)" aria-label="Copy command to start {_esc(c["title"])}">Copy</button></div>
      <p class="course-note">Run it in an empty folder, then open your coding agent there and type <code>/als-teach</code>. You can reorder, drop or add topics before you start.</p>
    </div>
  </section>

  <section class="course-overview">
    <div class="wrap overview-grid">
{chr(10).join(overview)}
    </div>
  </section>

  <section class="syllabus" id="syllabus">
    <div class="wrap syllabus-grid">
      <aside class="stage-nav" aria-label="Stages">
        <h2>Stages</h2>
        <ol>
{chr(10).join(nav_items)}
        </ol>
        <button class="btn btn-ghost btn-sm" type="button" onclick="toggleTopicDetails(this)" aria-pressed="false">Show what each topic covers</button>
      </aside>
      <div class="stages">
{chr(10).join(stages)}
      </div>
    </div>
  </section>
</main>

{footer}

<script src="../site.js"></script>
</body>
</html>
'''


def render_sitemap_entries(courses: list[dict]) -> str:
    return "\n".join(
        f'''  <url>
    <loc>{SITE_URL}/courses/{c["id"]}.html</loc>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>''' for c in sorted(courses, key=lambda c: c["id"])
    )


def _replace_block(text: str, name: str, body: str) -> str:
    pattern = re.compile(rf"(<!-- {name}:start -->)(.*?)(\s*<!-- {name}:end -->)", re.S)
    if not pattern.search(text):
        raise SystemExit(f"marker '{name}' not found")
    return pattern.sub(lambda m: m.group(1) + "\n" + body + m.group(3), text, count=1)


def _replace_stat(text: str, name: str, value: str) -> str:
    return re.sub(rf"(<!-- stat:{name} -->)(.*?)(<!-- /stat -->)", lambda m: m.group(1) + value + m.group(3), text)


def build() -> tuple[dict[Path, str], list[Path]]:
    courses = load_packs() + load_system_design()
    total_topics = sum(c["topics"] for c in courses if not c.get("partOf"))
    stats = {"courses": str(len(courses)), "topics": _fmt_int(total_topics)}
    outputs = {}
    for path, blocks in ((DOCS / "courses.html", {"catalog": render_catalog(courses)}),
                         (DOCS / "index.html", {"catalog-index": render_index(courses)}),
                         (DOCS / "sitemap.xml", {"course-pages": render_sitemap_entries(courses)})):
        text = path.read_text(encoding="utf-8")
        for name, body in blocks.items():
            text = _replace_block(text, name, body)
        for name, value in stats.items():
            text = _replace_stat(text, name, value)
        outputs[path] = text
    chrome = _site_chrome()
    for c in courses:
        outputs[COURSE_PAGES / f"{c['id']}.html"] = render_course_page(c, chrome)
    orphans = [p for p in sorted(COURSE_PAGES.glob("*.html")) if p not in outputs] if COURSE_PAGES.is_dir() else []
    return outputs, orphans


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    ap.add_argument("--check", action="store_true", help="Fail if the docs are out of date")
    args = ap.parse_args()
    outputs, orphans = build()
    stale = [p for p, text in outputs.items() if not p.is_file() or p.read_text(encoding="utf-8") != text]
    if args.check:
        for p in stale:
            print(f"stale: {p.relative_to(REPO)} (run python3 scripts/build-docs-catalog.py)")
        for p in orphans:
            print(f"orphan: {p.relative_to(REPO)} has no matching course (run python3 scripts/build-docs-catalog.py)")
        return 1 if stale or orphans else 0
    COURSE_PAGES.mkdir(exist_ok=True)
    for p in stale:
        p.write_text(outputs[p], encoding="utf-8")
        print(f"updated {p.relative_to(REPO)}")
    for p in orphans:
        p.unlink()
        print(f"removed {p.relative_to(REPO)}")
    if not stale and not orphans:
        print("docs catalogue already up to date")
    return 0


if __name__ == "__main__":
    sys.exit(main())
