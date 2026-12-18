#!/usr/bin/env python3
"""
manage-projects.py
Central Multi-Project Registry Manager for Agentic Learning Studio.
Manages ~/.learning-studio/projects.json (with ~/.system-design-studio fallback),
supporting .learning-studio/ and legacy .system-design/ workspaces across disk.
"""

import os
import re
import sys
import json
import argparse
import datetime


STATE_DIRS = (".learning-studio", ".system-design")


def get_home_dir():
    home = os.environ.get("HOME") or os.environ.get("USERPROFILE")
    if not home:
        home = os.path.expanduser("~")
    return home


def get_global_studio_dir():
    home = get_home_dir()
    env_dir = os.environ.get("ALS_GLOBAL_DIR") or os.environ.get("SDS_GLOBAL_DIR")
    if env_dir:
        return env_dir
    als_dir = os.path.join(home, ".learning-studio")
    sds_dir = os.path.join(home, ".system-design-studio")
    if os.path.exists(os.path.join(als_dir, "projects.json")) or not os.path.exists(os.path.join(sds_dir, "projects.json")):
        return als_dir
    return sds_dir


def get_projects_registry_path():
    return os.path.join(get_global_studio_dir(), "projects.json")


def get_global_config_path():
    return os.path.join(get_global_studio_dir(), "config.json")


def find_manifest_in_project(project_path):
    for sdir in STATE_DIRS:
        cand = os.path.join(project_path, sdir, "manifest.json")
        if os.path.isfile(cand):
            return cand, sdir
    return None, None


def load_registry(auto_discover=False):
    reg_path = get_projects_registry_path()
    data = {"$schemaVersion": "5.0", "activeProjectId": None, "projects": [], "unregisteredPaths": []}
    if os.path.exists(reg_path):
        try:
            with open(reg_path, "r", encoding="utf-8") as f:
                loaded = json.load(f)
                if isinstance(loaded, dict):
                    data = loaded
        except Exception:
            pass

    if "unregisteredPaths" not in data:
        data["unregisteredPaths"] = []

    pruned = _prune_registry(data)
    if auto_discover:
        data = discover_disk_projects(data, changed=pruned)

    return data


def save_registry(data):
    reg_path = get_projects_registry_path()
    os.makedirs(os.path.dirname(reg_path), exist_ok=True)
    temp_path = f"{reg_path}.tmp.{os.getpid()}"
    with open(temp_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(temp_path, reg_path)


def _norm_path(raw_path):
    if not raw_path:
        return ""
    return os.path.realpath(os.path.abspath(os.path.expanduser(raw_path)))


def _prune_registry(reg):
    """Drop entries whose workspace folder is gone and duplicates of the same real path. Returns True if changed."""
    unregistered = {_norm_path(u) for u in reg.get("unregisteredPaths", []) if u}
    unregistered = {u for u in unregistered if os.path.isdir(u)}
    changed = sorted(unregistered) != list(reg.get("unregisteredPaths", []))
    reg["unregisteredPaths"] = sorted(unregistered)

    projects = []
    seen_paths = set()
    for p in reg.get("projects", []):
        pp = _norm_path(p.get("projectPath", "")) if isinstance(p, dict) else ""
        has_state = pp and any(os.path.isdir(os.path.join(pp, sdir)) for sdir in STATE_DIRS)
        if not has_state or pp in seen_paths:
            changed = True
            continue
        seen_paths.add(pp)
        projects.append(p)
    reg["projects"] = projects

    active_id = reg.get("activeProjectId")
    if active_id and not any(p.get("id") == active_id for p in projects):
        reg["activeProjectId"] = projects[0]["id"] if projects else None
        changed = True
    return changed


def discover_disk_projects(reg, changed=False):
    """Register workspaces found in the studio projects folder or the current directory."""
    unregistered = set(reg.get("unregisteredPaths", []))
    projects = reg.get("projects", [])
    seen_paths = {_norm_path(p.get("projectPath", "")): p for p in projects}

    candidates = []
    studio_projects_dir = os.path.join(get_global_studio_dir(), "projects")
    if os.path.isdir(studio_projects_dir):
        try:
            for entry in os.listdir(studio_projects_dir):
                cand = os.path.join(studio_projects_dir, entry)
                if os.path.isdir(cand):
                    candidates.append(cand)
        except Exception:
            pass

    if not os.environ.get("ALS_GLOBAL_DIR") and not os.environ.get("SDS_GLOBAL_DIR"):
        candidates.append(os.path.abspath(os.getcwd()))

    for cand_path in candidates:
        cand_path = os.path.abspath(cand_path)
        cand_norm = _norm_path(cand_path)
        if cand_norm in unregistered:
            continue
        m_path, _sdir = find_manifest_in_project(cand_path)
        if not m_path:
            continue

        if cand_norm not in seen_paths:
            m = {}
            try:
                with open(m_path, "r", encoding="utf-8") as f:
                    m = json.load(f)
            except Exception:
                pass
            folder_name = os.path.basename(cand_path)
            name = m.get("courseTitle") or m.get("instanceName") or folder_name
            slug_id = re.sub(r"[^a-zA-Z0-9_-]", "-", name.lower()).strip("-") or folder_name.lower()
            existing_ids = {p.get("id") for p in projects}
            final_id = slug_id
            counter = 1
            while final_id in existing_ids:
                final_id = f"{slug_id}-{counter}"
                counter += 1

            location_type = "default" if cand_path.startswith(studio_projects_dir) else "custom"
            now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
            track = m.get("domainPack") or m.get("curriculum", {}).get("activeTrackId") or m.get("curriculum", {}).get("track") or "byoc"
            new_p = {
                "id": final_id,
                "name": name,
                "locationType": location_type,
                "projectPath": cand_path,
                "track": track,
                "notesDir": os.path.join(cand_path, "notes"),
                "notesStructure": "per-topic",
                "createdAt": now_iso,
                "lastActive": now_iso,
            }
            projects.append(new_p)
            seen_paths[cand_norm] = new_p
            changed = True

    reg["projects"] = projects
    if not reg.get("activeProjectId") and projects:
        reg["activeProjectId"] = projects[0]["id"]
        changed = True

    if changed:
        try:
            save_registry(reg)
        except Exception:
            pass

    return reg


def resolve_project_progress(project_path):
    manifest_path, _sdir = find_manifest_in_project(project_path)
    if not manifest_path:
        return {"completed": 0, "total": 0, "verifiedTopics": 0, "totalTopics": 0, "activeTopicId": "none", "activeClusterId": "none", "activeTopicTitle": "Not Initialized"}
    try:
        with open(manifest_path, "r", encoding="utf-8") as f:
            m = json.load(f)
        if "tiers" in m and "curriculum" not in m:
            topics_flat = [
                (c, t)
                for tier in (m.get("tiers") or [])
                for c in (tier.get("clusters") or [])
                for t in (c.get("topics") or [])
            ]
            total = len(topics_flat)
            completed = sum(1 for _, t in topics_flat if t.get("completed"))
            next_pair = next(((c, t) for c, t in topics_flat if not t.get("completed")), topics_flat[0] if topics_flat else (None, None))
            active_c, active_t = next_pair
            return {
                "completed": completed,
                "total": total,
                "verifiedTopics": completed,
                "totalTopics": total,
                "activeTopicId": (active_t.get("topicId") or active_t.get("id") or "none") if active_t else "none",
                "activeClusterId": (active_c.get("clusterId") or active_c.get("id") or "none") if active_c else "none",
                "activeTopicTitle": (active_t.get("title") or "Completed") if active_t else "Curriculum Pending",
            }
        curriculum = m.get("curriculum", {})
        clusters = curriculum.get("clusters", [])
        total = sum(len(c.get("topics", [])) for c in clusters)
        completed = sum(1 for c in clusters for t in c.get("topics", []) if t.get("status") in ("completed", "verified"))
        active_topic_id = curriculum.get("activeTopicId", "none")
        active_cluster_id = curriculum.get("activeClusterId", "none")
        active_topic_title = "Foundation Initialization"
        for c in clusters:
            for t in c.get("topics", []):
                if t.get("id") == active_topic_id:
                    active_topic_title = t.get("title") or t.get("name") or active_topic_title
                    break
        return {
            "completed": completed,
            "total": total,
            "verifiedTopics": completed,
            "totalTopics": total,
            "activeTopicId": active_topic_id,
            "activeClusterId": active_cluster_id,
            "activeTopicTitle": active_topic_title,
        }
    except Exception:
        return {"completed": 0, "total": 0, "verifiedTopics": 0, "totalTopics": 0, "activeTopicId": "none", "activeClusterId": "none", "activeTopicTitle": "Not Initialized"}


def find_project(projects, query):
    if not query:
        return None
    for p in projects:
        if p.get("id") == query or p.get("name") == query or p.get("projectPath") == query:
            return p
    query_str = str(query).strip()
    query_lower = query_str.lower()
    for p in projects:
        pid = (p.get("id") or "").lower()
        pname = (p.get("name") or "").lower()
        ppath = p.get("projectPath") or ""
        pbase = os.path.basename(ppath.rstrip("/\\")).lower()
        if query_lower in (pid, pname, pbase):
            return p
    for p in projects:
        pid = (p.get("id") or "").lower()
        pname = (p.get("name") or "").lower()
        ppath = p.get("projectPath") or ""
        pbase = os.path.basename(ppath.rstrip("/\\")).lower()
        if query_lower in pid or query_lower in pname or query_lower in pbase:
            return p
    return None


def cmd_list(args):
    reg = load_registry(auto_discover=True)
    projects = reg.get("projects", [])
    active_id = reg.get("activeProjectId")

    if args.json:
        for p in projects:
            p["progress"] = resolve_project_progress(p.get("projectPath", ""))
        print(json.dumps(reg, indent=2))
        return

    if not projects:
        print("📁 No Agentic Learning Studio projects registered yet.")
        print("   Initialize a workspace with: als init")
        return

    print("=" * 86)
    print("  AGENTIC LEARNING STUDIO — REGISTERED PROJECTS")
    print("=" * 86)
    print(f"{'ACTIVE':<8} {'ID':<30} {'DOMAIN/TRACK':<22} {'PROGRESS':<12} {'LOCATION':<10}")
    print("-" * 86)

    for p in projects:
        is_active = "*" if p.get("id") == active_id else " "
        raw_pid = p.get("id", "unknown")
        pid = (raw_pid[:28] + "…") if len(raw_pid) > 29 else raw_pid
        raw_track = p.get("track", "byoc")
        track = (raw_track[:20] + "…") if len(raw_track) > 21 else raw_track
        prog = resolve_project_progress(p.get("projectPath", ""))
        prog_str = f"{prog['completed']}/{prog['total']}"
        loc_type = p.get("locationType", "custom")

        print(f"  {is_active:<6} {pid:<30} {track:<22} {prog_str:<12} {loc_type:<10}")
        print(f"         Path:  {p.get('projectPath')}")
        print(f"         Notes: {p.get('notesDir')} ({p.get('notesStructure', 'per-topic')})")
        print("-" * 86)


def cmd_register(args):
    reg = load_registry()
    projects = reg.get("projects", [])

    project_path = os.path.abspath(os.path.expanduser(args.path))
    notes_dir = os.path.abspath(os.path.expanduser(args.notes_dir)) if args.notes_dir else os.path.join(project_path, "notes")

    studio_dir = get_global_studio_dir()
    default_projects_dir = os.path.join(studio_dir, "projects")
    location_type = "default" if project_path.startswith(default_projects_dir) else "custom"

    unregistered = set(reg.get("unregisteredPaths", []))
    if project_path in unregistered:
        unregistered.remove(project_path)
        reg["unregisteredPaths"] = list(unregistered)

    existing = next((p for p in projects if p.get("id") == args.id or p.get("projectPath") == project_path), None)
    now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()

    project_entry = {
        "id": args.id,
        "name": args.name or args.id,
        "locationType": location_type,
        "projectPath": project_path,
        "track": args.track or "byoc",
        "notesDir": notes_dir,
        "notesStructure": args.notes_structure or "per-topic",
        "lastActive": now_iso,
    }

    if existing:
        existing.update(project_entry)
        print(f"✅ Updated existing project entry for '{args.id}'")
    else:
        project_entry["createdAt"] = now_iso
        projects.append(project_entry)
        print(f"✅ Registered new project '{args.id}' in projects registry")

    reg["projects"] = projects
    if not reg.get("activeProjectId") or args.set_active:
        reg["activeProjectId"] = args.id

    save_registry(reg)


def cmd_unregister(args):
    reg = load_registry()
    projects = reg.get("projects", [])
    before_count = len(projects)
    target = find_project(projects, args.id)
    target_id = target["id"] if target else args.id
    if target and target.get("projectPath"):
        unreg = set(reg.get("unregisteredPaths", []))
        unreg.add(os.path.abspath(os.path.expanduser(target.get("projectPath"))))
        reg["unregisteredPaths"] = list(unreg)

    projects = [p for p in projects if p.get("id") != target_id]
    if len(projects) == before_count:
        print(f"⚠️ Project '{args.id}' not found in registry.")
        return

    reg["projects"] = projects
    if reg.get("activeProjectId") == target_id:
        reg["activeProjectId"] = projects[0]["id"] if projects else None

    save_registry(reg)
    print(f"✅ Project '{target_id}' removed from registry (files on disk preserved).")


def cmd_delete(args):
    reg = load_registry()
    projects = reg.get("projects", [])
    target = find_project(projects, args.id)

    if not target:
        resolved_path = os.path.abspath(os.path.expanduser(args.id))
        target = next((p for p in projects if os.path.abspath(p.get("projectPath", "")) == resolved_path), None)

    if not target:
        print(f"❌ Error: Project '{args.id}' not found in registry.", file=sys.stderr)
        print("   Use 'als projects list' to view registered projects.", file=sys.stderr)
        sys.exit(1)

    project_id = target.get("id")
    project_path = target.get("projectPath")
    notes_dir = target.get("notesDir")
    studio_dir = get_global_studio_dir()
    default_projects_dir = os.path.join(studio_dir, "projects")

    dot_dirs = []
    if project_path:
        for sdir in STATE_DIRS:
            cand = os.path.join(project_path, sdir)
            if os.path.exists(cand):
                dot_dirs.append(cand)

    is_default_location = (
        project_path and
        os.path.abspath(project_path).startswith(os.path.abspath(default_projects_dir)) and
        os.path.abspath(project_path) != os.path.abspath(default_projects_dir)
    )

    home_dir = os.path.abspath(get_home_dir())
    is_home_or_root = (
        not project_path or
        os.path.abspath(project_path) == home_dir or
        os.path.abspath(project_path) == "/"
    )

    will_delete_entire_dir = is_default_location and not is_home_or_root and (args.purge or not args.keep_project_dir)
    will_delete_notes = args.delete_notes and notes_dir and os.path.exists(notes_dir) and os.path.abspath(notes_dir) != home_dir and os.path.abspath(notes_dir) != "/"

    if args.dry_run:
        print("=" * 76)
        print(f"🔍 DRY RUN — DELETE PROJECT: {project_id}")
        print("=" * 76)
        print(f"   Registry Entry:   Will remove from {get_projects_registry_path()}")
        for dd in dot_dirs:
            print(f"   Learning State:   Will remove {dd}")
        if will_delete_entire_dir:
            print(f"   Project Folder:   Will remove default project dir: {project_path}")
        else:
            print(f"   Workspace Folder: PRESERVED ({project_path})")
        if will_delete_notes:
            print(f"   Study Notes:      Will remove notes dir: {notes_dir}")
        else:
            print(f"   Study Notes:      PRESERVED ({notes_dir})")
        return

    if not args.force:
        print(f"⚠️  Are you sure you want to delete project '{project_id}'?")
        print(f"   • Location: {project_path}")
        if will_delete_entire_dir:
            print(f"   • Action:   Entire default project folder will be removed ({project_path})")
        else:
            print(f"   • Action:   Learning state ({', '.join(dot_dirs) or 'none'}) will be removed; workspace source files kept.")
        if will_delete_notes:
            print(f"   • Notes:    Study notes directory ({notes_dir}) will be DELETED.")
        else:
            print(f"   • Notes:    Study notes ({notes_dir}) will be KEPT.")

        try:
            confirm = input("Type 'yes' or project name to confirm deletion: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nAction cancelled.")
            return

        if confirm.lower() != "yes" and confirm != project_id:
            print("Action cancelled. No files or registry entries were changed.")
            return

    import shutil
    deleted_items = []

    if will_delete_entire_dir and os.path.exists(project_path):
        shutil.rmtree(project_path)
        deleted_items.append(f"Project directory ({project_path})")
    else:
        for dd in dot_dirs:
            if os.path.exists(dd):
                shutil.rmtree(dd)
                deleted_items.append(f"Instance state ({dd})")

    if will_delete_notes and os.path.exists(notes_dir):
        shutil.rmtree(notes_dir)
        deleted_items.append(f"Notes directory ({notes_dir})")

    if target and target.get("projectPath"):
        unreg = set(reg.get("unregisteredPaths", []))
        unreg.add(os.path.abspath(os.path.expanduser(target.get("projectPath"))))
        reg["unregisteredPaths"] = list(unreg)

    projects = [p for p in projects if p.get("id") != project_id]
    reg["projects"] = projects
    if reg.get("activeProjectId") == project_id:
        reg["activeProjectId"] = projects[0]["id"] if projects else None
        if reg["activeProjectId"]:
            print(f"🔄 Active project switched to '{reg['activeProjectId']}'")
        else:
            print("ℹ️  No other registered projects remaining.")

    save_registry(reg)

    print("=" * 76)
    print(f"✅ Successfully deleted project '{project_id}'!")
    for item in deleted_items:
        print(f"   • Removed: {item}")
    if not will_delete_notes and notes_dir and os.path.exists(notes_dir):
        print(f"   • Kept notes at: {notes_dir}")
    if not will_delete_entire_dir and project_path and os.path.exists(project_path):
        print(f"   • Kept workspace at: {project_path}")
    print("=" * 76)


def cmd_switch(args):
    reg = load_registry()
    projects = reg.get("projects", [])
    target = find_project(projects, args.id)

    if not target:
        if getattr(args, "json", False):
            print(json.dumps({"error": f"Project '{args.id}' not found in registry."}))
        else:
            print(f"❌ Error: Project '{args.id}' not found in registry.", file=sys.stderr)
        sys.exit(1)

    target["lastActive"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
    reg["activeProjectId"] = target["id"]
    save_registry(reg)
    if getattr(args, "json", False):
        print(json.dumps({"activeProjectId": target["id"], "project": target}, indent=2))
    else:
        print(f"✅ Switched active project to '{target['id']}' ({target['projectPath']})")


def cmd_active(args):
    reg = load_registry()
    active_id = reg.get("activeProjectId")
    projects = reg.get("projects", [])
    active_proj = next((p for p in projects if p.get("id") == active_id), None)

    if not active_proj:
        if args.json:
            print(json.dumps({"activeProject": None}))
        else:
            print("No active project currently set.")
        return

    prog = resolve_project_progress(active_proj.get("projectPath", ""))
    active_proj["progress"] = prog

    if args.json:
        print(json.dumps(active_proj, indent=2))
    else:
        print(f"Active Project: {active_proj['id']} ({active_proj.get('name')})")
        print(f"Path:           {active_proj['projectPath']}")
        print(f"Track:          {active_proj['track']}")
        print(f"Notes:          {active_proj['notesDir']} ({active_proj.get('notesStructure', 'per-topic')})")
        print(f"Progress:       {prog['completed']}/{prog['total']} topics completed")


def cmd_notes(args):
    reg = load_registry()
    projects = reg.get("projects", [])
    target_id = args.id or reg.get("activeProjectId")
    target_proj = find_project(projects, target_id) if target_id else None

    if not target_proj:
        for sdir in STATE_DIRS:
            spath = os.path.join(sdir, "settings.json")
            if os.path.exists(spath):
                with open(spath, "r", encoding="utf-8") as sf:
                    s = json.load(sf)
                target_proj = {
                    "id": s.get("projectId", "local"),
                    "name": s.get("projectName", "Local Project"),
                    "projectPath": os.getcwd(),
                    "notesDir": s.get("paths", {}).get("notesDir", "notes"),
                    "notesStructure": s.get("notesStructure", "per-topic"),
                }
                break

    if not target_proj:
        print("❌ Error: No registered or local project found.", file=sys.stderr)
        sys.exit(1)

    notes_dir = target_proj.get("notesDir", "notes")
    if not os.path.isabs(notes_dir):
        notes_dir = os.path.normpath(os.path.join(target_proj.get("projectPath", os.getcwd()), notes_dir))

    print("=" * 76)
    print(f"📝 STUDY NOTES FOR PROJECT: {target_proj.get('name')} ({target_proj.get('id')})")
    print(f"   Directory: {notes_dir}")
    print(f"   Structure: {target_proj.get('notesStructure', 'per-topic')}")
    print("=" * 76)

    if not os.path.exists(notes_dir):
        print(f"   (No notes directory found at {notes_dir}. Notes will be generated as topics complete).")
        return

    note_files = []
    for root, _, files in os.walk(notes_dir):
        for f in files:
            if f.endswith(".md"):
                rel_path = os.path.relpath(os.path.join(root, f), notes_dir)
                abs_path = os.path.join(root, f)
                note_files.append((rel_path, abs_path))

    if not note_files:
        print("   No study notes generated yet. Topic completion will automatically synthesize notes here.")
        return

    for rel, abs_p in sorted(note_files):
        print(f"   • {rel}  ➔  file://{abs_p}")


def cmd_rollback(args):
    import subprocess
    script_dir = os.path.dirname(os.path.abspath(__file__))
    cp_script = os.path.join(script_dir, "git-checkpoint.py")
    if not os.path.exists(cp_script):
        print("❌ Error: git-checkpoint.py not found.", file=sys.stderr)
        sys.exit(1)
    cmd = [sys.executable, cp_script, "rollback"]
    if getattr(args, "target_id", None):
        cmd.extend(["--id", args.target_id])
    if getattr(args, "steps", None):
        cmd.extend(["--steps", str(args.steps)])
    if getattr(args, "dry_run", False):
        cmd.append("--dry-run")
    if getattr(args, "instance_dir", None):
        cmd.extend(["--instance-dir", args.instance_dir])
    subprocess.run(cmd)


def cmd_dashboard(args):
    import subprocess
    script_dir = os.path.dirname(os.path.abspath(__file__))
    dash_script = os.path.join(script_dir, "serve-dashboard.py")
    if not os.path.exists(dash_script):
        print("❌ Error: serve-dashboard.py not found.", file=sys.stderr)
        sys.exit(1)
    cmd = [sys.executable, dash_script]
    if getattr(args, "port", None):
        cmd.extend(["--port", str(args.port)])
    if getattr(args, "project", None):
        cmd.extend(["--project-id", args.project])
    if getattr(args, "instance_dir", None):
        cmd.extend(["--instance-dir", args.instance_dir])
    if getattr(args, "no_browser", False):
        cmd.append("--no-browser")
    subprocess.run(cmd)


def main():
    parser = argparse.ArgumentParser(description="Manage Agentic Learning Studio multi-project registry")
    subparsers = parser.add_subparsers(dest="command")

    p_list = subparsers.add_parser("list", help="List all registered projects")
    p_list.add_argument("--json", action="store_true", help="Output as JSON")

    p_reg = subparsers.add_parser("register", help="Register a project")
    p_reg.add_argument("--id", required=True, help="Project unique identifier")
    p_reg.add_argument("--name", help="Display name")
    p_reg.add_argument("--path", required=True, help="Project filesystem path")
    p_reg.add_argument("--track", default="byoc", help="Domain / curriculum track")
    p_reg.add_argument("--notes-dir", help="Project notes directory path")
    p_reg.add_argument("--notes-structure", default="per-topic", choices=["per-topic", "per-cluster", "per-tier", "single-file"], help="Notes structuring strategy")
    p_reg.add_argument("--set-active", action="store_true", help="Set this project as active")

    p_unreg = subparsers.add_parser("unregister", help="Unregister a project")
    p_unreg.add_argument("id", help="Project identifier")

    p_switch = subparsers.add_parser("switch", help="Switch active project")
    p_switch.add_argument("id", help="Project identifier or name")
    p_switch.add_argument("--json", action="store_true", help="Output as JSON")

    p_act = subparsers.add_parser("active", help="Show active project")
    p_act.add_argument("--json", action="store_true", help="Output as JSON")

    p_notes = subparsers.add_parser("notes", help="List notes for a project")
    p_notes.add_argument("id", nargs="?", help="Project identifier (defaults to active)")

    p_del = subparsers.add_parser("delete", aliases=["rm", "remove"], help="Safely delete a project learning instance")
    p_del.add_argument("id", help="Project identifier, display name, or path")
    p_del.add_argument("-f", "--force", action="store_true", help="Skip confirmation prompt")
    p_del.add_argument("--delete-notes", action="store_true", help="Also delete the generated study notes directory")
    p_del.add_argument("--purge", action="store_true", help="Purge entire project folder if default location")
    p_del.add_argument("--keep-project-dir", action="store_true", help="Keep project folder even if default location")
    p_del.add_argument("--dry-run", action="store_true", help="Show what would be removed without touching disk")

    p_roll = subparsers.add_parser("rollback", aliases=["restore", "undo"], help="Roll back state to a previous checkpoint")
    p_roll.add_argument("--id", dest="target_id", help="Target checkpoint ID")
    p_roll.add_argument("--steps", type=int, default=1, help="Number of checkpoints to roll back (default 1)")
    p_roll.add_argument("--dry-run", action="store_true", help="Preview rollback without modifying files")
    p_roll.add_argument("--instance-dir", help="Target .learning-studio directory")

    p_dash = subparsers.add_parser("dashboard", aliases=["serve", "tracker"], help="Launch localhost curriculum workbench")
    p_dash.add_argument("--port", type=int, default=None, help="Preferred HTTP port (default 8420; the next free port is used if it is taken)")
    p_dash.add_argument("--project", help="Target project ID")
    p_dash.add_argument("--instance-dir", help="Target .learning-studio directory")
    p_dash.add_argument("--no-browser", action="store_true", help="Do not open browser automatically")

    args = parser.parse_args()
    if args.command == "list" or not args.command:
        cmd_list(args if args.command else argparse.Namespace(json=False))
    elif args.command == "register":
        cmd_register(args)
    elif args.command == "unregister":
        cmd_unregister(args)
    elif args.command in ("delete", "rm", "remove"):
        cmd_delete(args)
    elif args.command == "switch":
        cmd_switch(args)
    elif args.command == "active":
        cmd_active(args)
    elif args.command == "notes":
        cmd_notes(args)
    elif args.command in ("rollback", "restore", "undo"):
        cmd_rollback(args)
    elif args.command in ("dashboard", "serve", "tracker"):
        cmd_dashboard(args)


if __name__ == "__main__":
    main()
