#!/usr/bin/env python3
"""
sync-status.py
Diagnostic tool for Agentic Learning Studio learning instances.
Reads manifest.json, settings.json, pedagogy-profile.json, and INSTRUCTIONS.md
from .learning-studio/ (or legacy .system-design/), reporting active focus,
running context, visual theme, pedagogy calibration, and deferred queue health.
"""

import os
import re
import sys
import json
import argparse


def resolve_instance_dir(raw_path=None):
    state_dirs = (".learning-studio", ".system-design")
    if raw_path:
        expanded = os.path.expanduser(raw_path)
        base = os.path.basename(os.path.normpath(expanded))
        if base in state_dirs and os.path.isdir(expanded):
            return expanded
        for name in state_dirs:
            cand = os.path.join(expanded, name)
            if os.path.isdir(cand) and os.path.isfile(os.path.join(cand, "manifest.json")):
                return cand
        if base not in state_dirs:
            return expanded

    for name in state_dirs:
        cwd_inst = os.path.abspath(name)
        if os.path.isdir(cwd_inst) and os.path.isfile(os.path.join(cwd_inst, "manifest.json")):
            return cwd_inst

    curr = os.getcwd()
    while True:
        for name in state_dirs:
            candidate = os.path.join(curr, name)
            if os.path.isdir(candidate) and os.path.isfile(os.path.join(candidate, "manifest.json")):
                return candidate
        parent = os.path.dirname(curr)
        if parent == curr:
            break
        curr = parent

    reg_candidates = [
        os.path.join(os.path.expanduser(os.environ.get("ALS_GLOBAL_DIR") or "~/.learning-studio"), "projects.json"),
        os.path.expanduser("~/.learning-studio/projects.json"),
        os.path.expanduser("~/.system-design-studio/projects.json"),
    ]
    for reg_path in reg_candidates:
        if os.path.isfile(reg_path):
            try:
                with open(reg_path, "r", encoding="utf-8") as f:
                    reg = json.load(f)
                active_id = reg.get("activeProjectId")
                for p in reg.get("projects", []):
                    if p.get("id") == active_id:
                        p_dir = os.path.expanduser(p.get("projectPath", ""))
                        for name in state_dirs:
                            cand = os.path.join(p_dir, name)
                            if os.path.isdir(cand) and os.path.isfile(os.path.join(cand, "manifest.json")):
                                return cand
            except Exception:
                pass

    return ".learning-studio"


def _load_json(path):
    if not os.path.isfile(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _extract_v5_topics(manifest):
    topics = []
    for tier in manifest.get("tiers", []) or []:
        for cluster in tier.get("clusters", []) or []:
            for topic in cluster.get("topics", []) or []:
                tid = topic.get("topicId") or topic.get("id") or ""
                topics.append((tier, cluster, topic, tid, bool(topic.get("completed"))))
    return topics


def _find_cursor_active_topic(cursor_path):
    if not os.path.isfile(cursor_path):
        return None
    try:
        txt = open(cursor_path, "r", encoding="utf-8", errors="ignore").read()
        for pat in (
            r"\*\*Active Topic\*\*:\s*[^\n]*?\((topic\.[^)]+)\)",
            r"\*\*Active Topic\*\*:\s*(topic\.[^\s\n]+)",
        ):
            m = re.search(pat, txt)
            if m:
                return m.group(1).strip()
    except Exception:
        pass
    return None


def main():
    parser = argparse.ArgumentParser(description="Diagnostic tool for Agentic Learning Studio learning instances.")
    parser.add_argument("pos_instance_dir", nargs="?", default=None, help="Path to .learning-studio directory (positional)")
    parser.add_argument("--instance-dir", default=None, help="Path to .learning-studio directory")
    parser.add_argument("--json", action="store_true", help="Output diagnostic summary as JSON")
    args = parser.parse_args()

    raw_dir = args.instance_dir or args.pos_instance_dir
    instance_dir = resolve_instance_dir(raw_dir)
    manifest_path = os.path.join(instance_dir, "manifest.json")
    settings_path = os.path.join(instance_dir, "settings.json")

    if not os.path.exists(manifest_path):
        print(f"❌ No Agentic Learning Studio instance found at '{instance_dir}/'. Run `als init` first.", file=sys.stderr)
        sys.exit(1)

    m = _load_json(manifest_path)
    settings = _load_json(settings_path)
    pedagogy = _load_json(os.path.join(instance_dir, "pedagogy-profile.json"))
    telemetry = _load_json(os.path.join(instance_dir, "experience-telemetry.json"))

    abs_inst = os.path.abspath(instance_dir)
    base_dir = os.path.dirname(abs_inst) if os.path.basename(abs_inst) in (".learning-studio", ".system-design") else abs_inst
    paths_cfg = settings.get("paths", {})
    raw_cursor_dir = paths_cfg.get("cursorDir") or settings.get("cursorDir")
    raw_lessons_dir = paths_cfg.get("lessonsDir") or settings.get("lessonsDir")

    if raw_cursor_dir:
        cursor_path = os.path.join(raw_cursor_dir, "CURSOR.md") if os.path.isabs(raw_cursor_dir) else os.path.normpath(os.path.join(base_dir, raw_cursor_dir, "CURSOR.md"))
    else:
        cursor_path = os.path.join(instance_dir, "CURSOR.md")

    if raw_lessons_dir:
        lessons_dir = raw_lessons_dir if os.path.isabs(raw_lessons_dir) else os.path.normpath(os.path.join(base_dir, raw_lessons_dir))
    else:
        lessons_dir = os.path.join(instance_dir, "lessons")

    is_v5 = "tiers" in m and "curriculum" not in m
    if is_v5:
        v5_rows = _extract_v5_topics(m)
        total_topics = len(v5_rows)
        completed_topics = sum(1 for _, _, _, _, done in v5_rows if done)
        pct = (completed_topics / total_topics * 100) if total_topics else 0.0
        course_title = m.get("courseTitle") or settings.get("projectName") or os.path.basename(base_dir)
        domain_pack = m.get("domainPack") or settings.get("domainPack") or "byoc"

        cursor_active_id = _find_cursor_active_topic(cursor_path)
        active_row = next((r for r in v5_rows if r[3] == cursor_active_id), None) if cursor_active_id else None
        if not active_row:
            active_row = next((r for r in v5_rows if not r[4]), None) or (v5_rows[0] if v5_rows else None)

        active_cluster_title = active_row[1].get("title", "None") if active_row else "None"
        active_topic_title = active_row[2].get("title", "None") if active_row else "None"
        active_topic_id = active_row[3] if active_row else "none"
        foundation_status = "completed" if (active_row and active_row[4]) else "queued"
        next_action = f"Teach & defend '{active_topic_title}' via /als-teach" if active_row else "Compile a curriculum via `als init` or `/als-onboard`"
        examples_taken = []
        deferred_pending = []
        mech_group = f"group.{active_topic_id.replace('topic.', '')}" if active_topic_id != "none" else "none"
        track_label = f"{domain_pack} ({course_title})"
        instance_name = course_title
    else:
        curriculum = m.get("curriculum", {})
        cursor = m.get("cursor", {})
        rc = m.get("runningContext", {})
        total_topics = sum(len(c.get("topics", [])) for c in curriculum.get("clusters", []))
        completed_topics = sum(1 for c in curriculum.get("clusters", []) for t in c.get("topics", []) if t.get("status") == "completed")
        pct = (completed_topics / total_topics * 100) if total_topics else 0.0

        active_cluster_id = curriculum.get("activeClusterId", "none")
        active_topic_id = curriculum.get("activeTopicId", "none")
        active_cluster = next((c for c in curriculum.get("clusters", []) if c["id"] == active_cluster_id), None)
        active_topic = next((t for t in active_cluster.get("topics", []) if t["id"] == active_topic_id), None) if active_cluster else None
        active_cluster_title = active_cluster.get("title", active_cluster_id) if active_cluster else active_cluster_id
        active_topic_title = active_topic.get("title", active_topic_id) if active_topic else active_topic_id
        foundation_status = cursor.get("topicFoundationStatus", "unknown")
        next_action = cursor.get("nextTeachingAction", "Deliver interactive lesson via /als-teach")
        examples_taken = rc.get("examplesTaken", [])
        deferred_pending = [d for d in rc.get("deferredQueue", []) if d.get("status") == "pending"]
        mech_group = cursor.get("activeMechanismGroupId", "none")
        track_label = f"{settings.get('track', 'full-mastery')} ({curriculum.get('title', 'Unknown')})"
        instance_name = m.get("instanceName") or m.get("courseTitle") or "Unknown"
        domain_pack = m.get("domainPack") or settings.get("domainPack") or "system-design"

    style_val = settings.get("themeId") or settings.get("artifactStyle") or "slate-clean"
    slug = active_topic_id.replace("topic.", "").replace(".", "-") if active_topic_id and active_topic_id != "none" else ""
    artifact_found = None
    if slug and os.path.isdir(lessons_dir):
        for ext in [".html", ".md"]:
            cand = os.path.join(lessons_dir, f"{slug}{ext}")
            if os.path.isfile(cand):
                artifact_found = cand
                break

    if not is_v5 and artifact_found and active_topic and active_topic.get("status") != "completed":
        curriculum = m.get("curriculum", {})
        cursor = m.get("cursor", {})
        manifest_changed = False
        if cursor.get("topicFoundationStatus") != "delivered":
            cursor["topicFoundationStatus"] = "delivered"
            manifest_changed = True
        expected_action = f"Review delivered lesson artifact ({os.path.basename(artifact_found)}) and defend trade-offs in chat"
        if cursor.get("nextTeachingAction") != expected_action:
            cursor["nextTeachingAction"] = expected_action
            manifest_changed = True
            next_action = expected_action
        if active_topic.get("lessonArtifact") != f"lessons/{os.path.basename(artifact_found)}":
            active_topic["lessonArtifact"] = f"lessons/{os.path.basename(artifact_found)}"
            manifest_changed = True
        if manifest_changed:
            try:
                with open(manifest_path, "w", encoding="utf-8") as mf:
                    json.dump(m, mf, indent=2)
            except Exception:
                pass
        if os.path.isfile(cursor_path):
            try:
                with open(cursor_path, "r", encoding="utf-8") as cf:
                    c_text = cf.read()
                if "*Topic Foundation Status*: `delivered`" not in c_text and "*Topic Foundation Status*: delivered" not in c_text:
                    c_text = re.sub(r"(\*Topic Foundation Status\*:\s*`?)[^`\n]+(`?)", r"\g<1>delivered\g<2>", c_text)
                    c_text = re.sub(r"(\*Immediate Next Teaching Action\*:)[\s\S]*?(?=\n\n|\n---|\Z)", f"*Immediate Next Teaching Action*: {expected_action}", c_text)
                    with open(cursor_path, "w", encoding="utf-8") as cf:
                        cf.write(c_text)
            except Exception:
                pass
    elif not is_v5 and not artifact_found and active_topic and active_topic.get("status") != "completed":
        cursor = m.get("cursor", {})
        manifest_changed = False
        if cursor.get("topicFoundationStatus") == "delivered":
            cursor["topicFoundationStatus"] = "queued"
            manifest_changed = True
        if active_topic.get("lessonArtifact"):
            active_topic["lessonArtifact"] = None
            manifest_changed = True
        default_action = "Deliver interactive lesson artifact via /als-teach"
        if "Review delivered lesson artifact" in (cursor.get("nextTeachingAction") or ""):
            cursor["nextTeachingAction"] = default_action
            manifest_changed = True
            next_action = default_action
        if manifest_changed:
            try:
                with open(manifest_path, "w", encoding="utf-8") as mf:
                    json.dump(m, mf, indent=2)
            except Exception:
                pass

    ped_defaults = pedagogy.get("defaults") or {}
    if args.json:
        print(json.dumps({
            "instanceDir": instance_dir,
            "instanceName": instance_name,
            "domainPack": domain_pack,
            "completedTopics": completed_topics,
            "totalTopics": total_topics,
            "percent": round(pct, 1),
            "activeCluster": active_cluster_title,
            "activeTopicId": active_topic_id,
            "activeTopicTitle": active_topic_title,
            "theme": style_val,
            "typography": settings.get("typographyPreset", "technical-sans"),
            "pedagogyArchetype": ped_defaults.get("pedagogicalArchetype"),
            "lessonArtifact": os.path.basename(artifact_found) if artifact_found else None,
            "completedTelemetry": telemetry.get("completedCount", 0),
        }, indent=2))
        return

    print("=" * 64)
    print("  AGENTIC LEARNING STUDIO — INSTANCE DIAGNOSTIC")
    print("=" * 64)
    print(f"Instance Dir:     {instance_dir}")
    print(f"Course / Name:    {instance_name}")
    print(f"Domain / Track:   {track_label}")
    print(f"Theme / Type:     {style_val} ({settings.get('typographyPreset', 'technical-sans')})")
    print(f"Study Notes:      {settings.get('paths', {}).get('notesDir', 'notes')} ({settings.get('notesStructure', 'per-topic')})")
    if ped_defaults:
        print(f"Pedagogy:         {ped_defaults.get('pedagogicalArchetype', 'default')} | {ped_defaults.get('wordCountBand', [800, 1500])}w")
    print(f"Overall Progress: {completed_topics} / {total_topics} Topics ({pct:.1f}%)")
    print(f"Cursor Path:      {cursor_path}")
    print(f"Lessons Dir:      {lessons_dir}/")
    print("-" * 64)
    print(f"Active Cluster:   {active_cluster_title}")
    print(f"Active Topic:     {active_topic_title} ({active_topic_id})")
    print(f"Status:           {foundation_status}")
    if artifact_found:
        print(f"Lesson Artifact:  {os.path.basename(artifact_found)} (Delivered · Ready for review)")
    else:
        print(f"Mechanism Group:  {mech_group}")
    print("-" * 64)
    print(f"Examples Logged:  {len(examples_taken)}")
    if examples_taken:
        last_ex = examples_taken[-1]
        print(f"  └─ Latest: [{last_ex.get('domain')}] {str(last_ex.get('scenario', ''))[:60]}...")
    print(f"Deferred Queue:   {len(deferred_pending)} pending questions")
    if deferred_pending:
        print(f"  └─ Next Due: [{deferred_pending[0].get('targetClusterId')}] {str(deferred_pending[0].get('topic', ''))[:60]}")
    print("-" * 64)
    print(f"Next Action:\n  👉 {next_action}")
    print("=" * 64)


if __name__ == "__main__":
    main()
