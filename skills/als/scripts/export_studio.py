#!/usr/bin/env python3
"""
export_studio.py — Portable knowledge export for Agentic Learning Studio v5.0.

Formats:
  obsidian       Notes + mastery records as a vault of Markdown files with
                 YAML frontmatter and [[wikilinks]] between prerequisites.
  anki           revisions.json flashcards as a tab-separated deck for
                 one-click Anki import (Front \\t Back \\t Tags).
  static-course  CURRICULUM.md + compiled HTML lessons + notes + mastery log
                 packaged into a zero-server folder with an index page.

Handles both the v5.0 manifest shape (`tiers[].clusters[].topics[]` with
`topicId`) and the legacy v4 shape (`curriculum.clusters[].topics[]` with
`id`), so exports work in migrated and not-yet-migrated workspaces alike.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))


def slugify(text: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9\s-]", "", (text or "").strip().lower())
    slug = re.sub(r"[\s]+", "-", slug).strip("-")
    return slug[:60].strip("-") or "topic"


def load_json(path: Path) -> Dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def resolve_workspace(start: Path) -> Path:
    """Resolve workspace dir (.learning-studio preferred, legacy fallback)."""
    try:
        from studio_paths import find_workspace_root, get_workspace_dir

        root = find_workspace_root(start)
        if root:
            return get_workspace_dir(root)
    except Exception:
        pass
    for name in (".learning-studio", ".system-design"):
        candidate = start / name
        if (candidate / "manifest.json").exists():
            return candidate
    if (start / "manifest.json").exists():
        return start
    return start / ".learning-studio"


def iter_topics(manifest: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Yield normalized topic dicts from either manifest shape."""
    topics: List[Dict[str, Any]] = []

    def _add(t: Dict[str, Any], cluster_title: str, tier_name: str, cluster_code: str = "") -> None:
        topic_id = t.get("topicId") or t.get("id") or ""
        if not topic_id:
            return
        topics.append(
            {
                "topicId": topic_id,
                "title": t.get("title") or topic_id,
                "clusterTitle": cluster_title or "General",
                "clusterCode": cluster_code,
                "tierName": tier_name or "Tier",
                "prerequisites": list(t.get("prerequisiteTopicIds") or t.get("prerequisites") or []),
                "completed": bool(t.get("completed") or t.get("status") == "completed"),
            }
        )

    for tier in manifest.get("tiers", []) or []:
        tier_name = tier.get("name") or tier.get("title") or "Tier"
        for cluster in tier.get("clusters", []) or []:
            for topic in cluster.get("topics", []) or []:
                _add(topic, cluster.get("title", ""), tier_name, str(cluster.get("clusterCode") or cluster.get("code") or ""))

    if not topics:
        for cluster in (manifest.get("curriculum", {}) or {}).get("clusters", []) or []:
            tier_name = cluster.get("tierName") or f"Tier {str(cluster.get('code', '')).split('.')[0]}"
            for topic in cluster.get("topics", []) or []:
                _add(topic, cluster.get("title", ""), tier_name, str(cluster.get("code") or ""))

    return topics


def find_note_text(workspace_root: Path, ws_dir: Path, topic: Dict[str, Any]) -> Optional[str]:
    title_slug = slugify(topic["title"])
    leaf_slug = slugify(topic["topicId"].replace("topic.", ""))
    search_dirs = [ws_dir / "notes", workspace_root / "notes"]
    for notes_dir in search_dirs:
        if not notes_dir.is_dir():
            continue
        for md in sorted(notes_dir.rglob("*.md")):
            stem = slugify(md.stem)
            if stem == title_slug or stem == leaf_slug or title_slug in stem or leaf_slug in stem:
                try:
                    return md.read_text(encoding="utf-8")
                except Exception:
                    return None
    return None


def find_mastery_block(ws_dir: Path, topic_id: str) -> Optional[str]:
    for name in ("MASTERY-LOG.md", "DECISIONS.md"):
        path = ws_dir / name
        if not path.exists():
            continue
        try:
            content = path.read_text(encoding="utf-8")
        except Exception:
            continue
        for block in re.split(r"\n##\s+", content)[1:]:
            if f"**Topic ID**: `{topic_id}`" in block:
                return "## " + block.strip()
    return None


def curriculum_spec_line(ws_dir: Path, topic_title: str) -> Optional[str]:
    path = ws_dir / "CURRICULUM.md"
    if not path.exists():
        return None
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            if topic_title.lower() in line.lower() and line.strip().startswith("-"):
                return line.strip()
    except Exception:
        return None
    return None


def yaml_quote(value: str) -> str:
    return '"' + str(value).replace('"', "'") + '"'


def export_obsidian(workspace_root: Path, ws_dir: Path, out: Path) -> int:
    manifest = load_json(ws_dir / "manifest.json")
    domain_pack = manifest.get("domainPack") or "system-design"
    topics = iter_topics(manifest)
    by_id = {t["topicId"]: t for t in topics}
    out.mkdir(parents=True, exist_ok=True)

    for topic in topics:
        slug = slugify(topic["title"])
        prereq_links = [
            f"[[{slugify(by_id[p]['title'])}]]" for p in topic["prerequisites"] if p in by_id
        ]
        tags = ["als", domain_pack, slugify(topic["clusterTitle"])]
        lines = [
            "---",
            f"title: {yaml_quote(topic['title'])}",
            f"topicId: {topic['topicId']}",
            f"cluster: {yaml_quote(topic['clusterTitle'])}",
            f"tier: {yaml_quote(topic['tierName'])}",
            "tags: [" + ", ".join(tags) + "]",
            "prerequisites: [" + ", ".join(prereq_links) + "]",
            "---",
            "",
            f"# {topic['title']}",
            "",
        ]
        spec = curriculum_spec_line(ws_dir, topic["title"])
        if spec:
            lines += [spec, ""]
        note_text = find_note_text(workspace_root, ws_dir, topic)
        lines += ["## Study Note", "", note_text.strip() if note_text else "_No synthesized note yet._", ""]
        mastery = find_mastery_block(ws_dir, topic["topicId"])
        lines += ["## Mastery Record", "", mastery if mastery else "_Not yet verified._", ""]

        (out / f"{slug}.md").write_text("\n".join(lines), encoding="utf-8")

    print(f"Obsidian export: {len(topics)} topic notes written to {out}")
    return 0


def _tsv_safe(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "")).replace("\t", " ").strip()


def export_anki(workspace_root: Path, ws_dir: Path, out: Path) -> int:
    data = load_json(ws_dir / "revisions.json")
    revisions = data.get("revisions", []) if isinstance(data, dict) else []
    rows = []
    for rev in revisions:
        front = rev.get("realityCheckPrompt") or rev.get("topicTitle") or rev.get("invariant") or ""
        back_parts = [rev.get("invariant", ""), rev.get("ruleOfThumb", ""), rev.get("defenseAnswer", "")]
        back = " ".join(p for p in back_parts if p)
        if not front.strip():
            continue
        tags = ["als", slugify(rev.get("clusterTitle", "general")), slugify(rev.get("topicTitle", "topic"))]
        rows.append("\t".join([_tsv_safe(front), _tsv_safe(back), " ".join(tags)]))

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(rows) + ("\n" if rows else ""), encoding="utf-8")
    print(f"Anki export: {len(rows)} cards written to {out}")
    return 0


def export_static_course(workspace_root: Path, ws_dir: Path, out: Path) -> int:
    manifest = load_json(ws_dir / "manifest.json")
    topics = iter_topics(manifest)
    out.mkdir(parents=True, exist_ok=True)
    (out / "lessons").mkdir(parents=True, exist_ok=True)
    (out / "notes").mkdir(parents=True, exist_ok=True)

    for name in ("CURRICULUM.md", "MASTERY-LOG.md", "DECISIONS.md", "CURSOR.md"):
        src = ws_dir / name
        if src.exists():
            shutil.copy2(src, out / name)

    lessons_dir = ws_dir / "lessons"
    copied_lessons = 0
    if lessons_dir.is_dir():
        for html in sorted(lessons_dir.glob("*.html")):
            shutil.copy2(html, out / "lessons" / html.name)
            copied_lessons += 1

    copied_notes = 0
    for notes_dir in (ws_dir / "notes", workspace_root / "notes"):
        if not notes_dir.is_dir():
            continue
        for md in sorted(notes_dir.rglob("*.md")):
            rel = md.relative_to(notes_dir)
            dest = out / "notes" / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(md, dest)
            copied_notes += 1
        break

    items = []
    for topic in topics:
        slug = topic["topicId"].replace("topic.", "").replace(".", "-")
        href = f"lessons/{slug}.html"
        mark = "✓" if topic["completed"] else "○"
        items.append(f'<li>{mark} <a href="{href}">{topic["title"]}</a> <small>({topic["clusterTitle"]})</small></li>')

    course_title = manifest.get("courseTitle") or manifest.get("title") or "Learning Studio Course"
    mastery_link = ' \u00b7 <a href="MASTERY-LOG.md">Mastery Log</a>' if (out / "MASTERY-LOG.md").exists() else ""
    index_html = (
        "<!DOCTYPE html>\n"
        '<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        f"<title>{course_title}</title>\n"
        "<style>body{font-family:system-ui,sans-serif;margin:2rem auto;max-width:56rem;padding:0 1rem;line-height:1.6} "
        "a{color:#2563eb} small{color:#64748b}</style>\n</head>\n<body>\n"
        f"<h1>{course_title}</h1>\n"
        f"<p>{len(topics)} topics \u00b7 {copied_lessons} compiled lessons \u00b7 {copied_notes} notes</p>\n"
        "<ul>\n" + "\n".join(items) + "\n</ul>\n"
        f'<p><a href="CURRICULUM.md">Curriculum</a>{mastery_link}</p>\n'
        "</body>\n</html>\n"
    )
    (out / "index.html").write_text(index_html, encoding="utf-8")
    print(f"Static course export: {len(topics)} topics, {copied_lessons} lessons, {copied_notes} notes -> {out}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="export-studio", description="Export ALS workspace (Obsidian vault, Anki deck, or static course)")
    parser.add_argument("--format", choices=["obsidian", "anki", "static-course"], required=True)
    parser.add_argument("--out", type=Path, required=True, help="Output directory (obsidian/static-course) or .tsv file (anki)")
    parser.add_argument("--workspace", type=Path, default=Path.cwd(), help="Workspace root (default: cwd)")
    args = parser.parse_args()

    workspace_root = args.workspace.resolve()
    ws_dir = resolve_workspace(workspace_root)
    if not (ws_dir / "manifest.json").exists():
        print(f"No manifest.json found under {ws_dir}; run `als onboard` first.", file=sys.stderr)
        return 1
    if args.format == "obsidian":
        return export_obsidian(workspace_root, ws_dir, args.out)
    if args.format == "anki":
        return export_anki(workspace_root, ws_dir, args.out)
    return export_static_course(workspace_root, ws_dir, args.out)


if __name__ == "__main__":
    sys.exit(main())
