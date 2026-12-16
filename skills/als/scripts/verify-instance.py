#!/usr/bin/env python3
"""
verify-instance.py
Automated health-check and integrity verification for Agentic Learning Studio instances.
Supports both v5.0 (.learning-studio/, tiers[]) and legacy v4 (.system-design/, curriculum.clusters[]).
"""

import os
import sys
import json
import re


def resolve_instance_dir(raw=".learning-studio"):
    state_dirs = (".learning-studio", ".system-design")
    if raw:
        expanded = os.path.expanduser(raw)
        base = os.path.basename(os.path.normpath(expanded))
        if base in state_dirs and os.path.isdir(expanded):
            return expanded
        for name in state_dirs:
            cand = os.path.join(expanded, name)
            if os.path.isdir(cand):
                return cand
        if os.path.isdir(expanded):
            return expanded
    for name in state_dirs:
        if os.path.isdir(name):
            return name
    return raw or ".learning-studio"


def verify_instance(instance_dir=".learning-studio"):
    instance_dir = resolve_instance_dir(instance_dir)
    errors = []
    warnings = []
    passes = []

    print(f"🔍 Verifying Agentic Learning Studio instance at: {instance_dir}")

    settings_path = os.path.join(instance_dir, "settings.json")
    settings = {}
    if os.path.exists(settings_path):
        passes.append("File exists: settings.json")
        try:
            with open(settings_path, "r", encoding="utf-8") as sf:
                settings = json.load(sf)
            passes.append("settings.json is valid JSON")
            style = settings.get("themeId") or settings.get("artifactStyle")
            valid_styles = [
                "slate-clean", "editorial-paper", "midnight-neon",
                "nordic-frost", "warm-amber", "solarized-ink", "forest-zen",
            ]
            if style in valid_styles:
                passes.append(f"settings.json defines recognized theme '{style}'")
            else:
                warnings.append(f"settings.json theme '{style}' not in standard roster ({valid_styles})")

            struct = settings.get("notesStructure", "per-topic")
            valid_structs = ["per-topic", "per-cluster", "per-tier", "single-file"]
            if struct in valid_structs:
                passes.append(f"settings.json defines valid notesStructure '{struct}'")
            else:
                warnings.append(f"settings.json notesStructure '{struct}' not in ({valid_structs})")
        except json.JSONDecodeError as e:
            errors.append(f"settings.json has JSON syntax error: {e}")
    else:
        warnings.append("Missing settings.json (defaults will be used)")

    abs_inst = os.path.abspath(instance_dir)
    base_dir = os.path.dirname(abs_inst) if os.path.basename(abs_inst) in (".learning-studio", ".system-design") else abs_inst

    def resolve_configured_dir(configured_val, default_rel):
        if not configured_val:
            return os.path.join(instance_dir, default_rel) if default_rel else instance_dir
        if os.path.isabs(configured_val):
            return configured_val
        cand_base = os.path.join(base_dir, configured_val)
        if os.path.exists(cand_base):
            return cand_base
        cand_inst = os.path.join(instance_dir, configured_val)
        if os.path.exists(cand_inst):
            return cand_inst
        return cand_base

    paths_cfg = settings.get("paths", {})
    raw_cursor_dir = paths_cfg.get("cursorDir") or settings.get("cursorDir")
    raw_lessons_dir = paths_cfg.get("lessonsDir") or settings.get("lessonsDir")

    cursor_dir = resolve_configured_dir(raw_cursor_dir, "")
    lessons_dir = resolve_configured_dir(raw_lessons_dir, "lessons")

    req_files = [
        ("manifest.json", os.path.join(instance_dir, "manifest.json")),
        ("CURSOR.md", os.path.join(cursor_dir, "CURSOR.md")),
        ("CURRICULUM.md", os.path.join(instance_dir, "CURRICULUM.md")),
    ]
    for label, p in req_files:
        if os.path.exists(p):
            passes.append(f"File exists: {label}")
        else:
            errors.append(f"Missing required file: {p}")

    mastery_log = os.path.join(instance_dir, "MASTERY-LOG.md")
    decisions_log = os.path.join(instance_dir, "DECISIONS.md")
    if os.path.exists(mastery_log):
        passes.append("File exists: MASTERY-LOG.md")
    elif os.path.exists(decisions_log):
        passes.append("File exists: DECISIONS.md (legacy mastery log)")
    else:
        errors.append("Missing mastery log (MASTERY-LOG.md or DECISIONS.md)")

    if os.path.isdir(lessons_dir):
        passes.append(f"Directory exists: lessons/ ({lessons_dir})")
    else:
        errors.append(f"Missing lessons directory: {lessons_dir}")

    manifest_path = os.path.join(instance_dir, "manifest.json")
    if not os.path.exists(manifest_path):
        print("\n❌ CRITICAL: Cannot continue verification without manifest.json")
        for err in errors:
            print(f"  ❌ {err}")
        return False

    with open(manifest_path, "r", encoding="utf-8") as mf:
        try:
            m = json.load(mf)
            passes.append("manifest.json is valid JSON")
        except json.JSONDecodeError as e:
            errors.append(f"manifest.json has JSON syntax error: {e}")
            m = {}

    if "$schemaVersion" in m or "schemaVersion" in m:
        passes.append("manifest schema version present")
    else:
        errors.append("manifest missing schemaVersion key")

    is_v5 = "tiers" in m and "curriculum" not in m
    if is_v5:
        tiers = m.get("tiers") or []
        clusters = [c for t in tiers for c in (t.get("clusters") or [])]
        topics = [top for c in clusters for top in (c.get("topics") or [])]
        total_manifest_topics = len(topics)
        completed_manifest_topics = sum(1 for top in topics if top.get("completed"))
        passes.append(f"v5 manifest: {len(tiers)} tier(s), {len(clusters)} cluster(s), {total_manifest_topics} topic(s) ({completed_manifest_topics} completed)")
        if not topics:
            warnings.append("v5 manifest currently has 0 topics (uncompiled starter skeleton)")
        active_topic_id = None
    else:
        for k in ["instanceName", "curriculum", "cursor", "runningContext", "evidence"]:
            if k in m:
                passes.append(f"manifest root key '{k}' present")
            else:
                errors.append(f"manifest missing required root key '{k}'")
        curriculum = m.get("curriculum", {})
        clusters = curriculum.get("clusters", [])
        if clusters:
            passes.append(f"Curriculum contains {len(clusters)} clusters")
        else:
            errors.append("Curriculum has zero clusters")
        total_manifest_topics = sum(len(c.get("topics", [])) for c in clusters)
        completed_manifest_topics = sum(1 for c in clusters for t in c.get("topics", []) if t.get("status") == "completed")
        passes.append(f"Manifest tracks {total_manifest_topics} total topics ({completed_manifest_topics} completed)")
        active_cluster_id = curriculum.get("activeClusterId")
        active_topic_id = curriculum.get("activeTopicId")
        if any(c.get("id") == active_cluster_id for c in clusters):
            passes.append(f"Active cluster '{active_cluster_id}' exists in curriculum")
        else:
            errors.append(f"Active cluster '{active_cluster_id}' not found in curriculum clusters")
        if any(t.get("id") == active_topic_id for c in clusters for t in c.get("topics", [])):
            passes.append(f"Active topic '{active_topic_id}' exists in curriculum")
        else:
            errors.append(f"Active topic '{active_topic_id}' not found in curriculum topics")

    curriculum_path = os.path.join(instance_dir, "CURRICULUM.md")
    if os.path.exists(curriculum_path):
        with open(curriculum_path, "r", encoding="utf-8") as cf:
            curr_txt = cf.read()
        checked_boxes = len(re.findall(r"- \[[xX]\]", curr_txt))
        unchecked_boxes = len(re.findall(r"- \[ \]", curr_txt))
        total_boxes = checked_boxes + unchecked_boxes
        passes.append(f"CURRICULUM.md contains {total_boxes} checkboxes ({checked_boxes} checked, {unchecked_boxes} unchecked)")
        if checked_boxes == completed_manifest_topics:
            passes.append("CURRICULUM.md checked count matches manifest completed topic count")
        else:
            warnings.append(f"CURRICULUM.md checked count ({checked_boxes}) != manifest completed count ({completed_manifest_topics})")

    cursor_path = os.path.join(cursor_dir, "CURSOR.md")
    if os.path.exists(cursor_path):
        with open(cursor_path, "r", encoding="utf-8") as cur_f:
            cur_txt = cur_f.read()
        if active_topic_id:
            if active_topic_id in cur_txt:
                passes.append(f"CURSOR.md contains active topic '{active_topic_id}'")
            else:
                warnings.append(f"CURSOR.md does not explicitly mention active topic ID '{active_topic_id}'")
        if "{{LESSON_" in cur_txt or "{{TOPIC_" in cur_txt:
            errors.append("CURSOR.md contains unrendered template placeholders")
        else:
            passes.append("CURSOR.md is free of unrendered template tokens")

    if os.path.isdir(lessons_dir):
        lesson_files = [f for f in os.listdir(lessons_dir) if f.endswith(".html")]
        passes.append(f"Found {len(lesson_files)} HTML lesson artifacts in lessons/ ({lessons_dir})")
        for lf in lesson_files:
            lfp = os.path.join(lessons_dir, lf)
            with open(lfp, "r", encoding="utf-8") as lff:
                content = lff.read()
            if "<!DOCTYPE html>" in content and "</html>" in content:
                passes.append(f"Artifact {lf} is valid HTML document")
            else:
                errors.append(f"Artifact {lf} appears malformed or missing HTML wrapper")

    print("\n" + "=" * 60)
    print("VERIFICATION RESULTS")
    print("=" * 60)
    for p in passes:
        print(f"  ✅ {p}")
    for w in warnings:
        print(f"  ⚠️  {w}")
    for e in errors:
        print(f"  ❌ {e}")
    print("=" * 60)

    if errors:
        print(f"\n❌ FAILED with {len(errors)} error(s) and {len(warnings)} warning(s).")
        return False
    print(f"\n✨ PASSED with 0 errors and {len(warnings)} warning(s). Instance is healthy!")
    return True


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Integrity verification for Agentic Learning Studio instances.")
    parser.add_argument("pos_instance_dir", nargs="?", default=None, help="Path to .learning-studio directory (positional)")
    parser.add_argument("--instance-dir", default=None, help="Path to .learning-studio directory")
    args = parser.parse_args()

    target = args.instance_dir or args.pos_instance_dir
    success = verify_instance(target)
    sys.exit(0 if success else 1)
