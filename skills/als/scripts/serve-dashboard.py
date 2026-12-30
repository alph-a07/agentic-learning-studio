#!/usr/bin/env python3
"""
serve-dashboard.py
Interactive Curriculum Studio, Project Workbench & Real-Time Living Cursor for Agentic Learning Studio.
- Dual-direction read-write workbench: dashboard updates disk; agents keep data fresh; live sync reflects changes without manual refresh.
- Projects Manager: cards-on-dashboard home view to switch, initialize, and manage learning instances.
- Single Unified Curriculum View: real-time topic status updates (not started, in progress, completed) with collapsible tiers/clusters, inline lessons, notes, and ADR defense.
- Full-Screen Lesson Workbench (Reader Mode): distraction-free lesson-only view supporting interactive HTML simulators and rich Markdown lessons + notes with zero-dependency client-side rendering and built-in highlighting.
- Revision Mode: high-value conceptual understanding distilled from sign-off defenses, failure boundaries, and formulas with Anki-style spaced review intervals.
- Top Navbar design reused directly from the docs site (docs/index.html) with flawless dark and light mode support.
- Built strictly with Python 3 standard library (zero external dependencies).
"""

import os
import sys
import json
import re
import errno
import socket
import stat
import hashlib
import argparse
import datetime
import webbrowser
import subprocess
import threading
import time
import tempfile
import shutil
from pathlib import Path
from http.server import HTTPServer, BaseHTTPRequestHandler
import urllib.parse
import urllib.request

try:
    from http.server import ThreadingHTTPServer as StudioHTTPServer
except ImportError:
    from socketserver import ThreadingMixIn
    class StudioHTTPServer(ThreadingMixIn, HTTPServer):
        daemon_threads = True

DEFAULT_PORT = 8420
PORT_SEARCH_LIMIT = 50
DASHBOARD_APP_ID = "agentic-learning-studio-dashboard"
PORT_IN_USE_ERRNOS = {errno.EADDRINUSE, errno.EACCES, 10013, 10048}

try:
    with open(os.path.abspath(__file__), "rb") as _self_file:
        DASHBOARD_BUILD = hashlib.sha1(_self_file.read()).hexdigest()[:12]
except OSError:
    DASHBOARD_BUILD = "unknown"


class DashboardServer(StudioHTTPServer):
    daemon_threads = True
    # On Windows SO_REUSEADDR lets a second process bind a port that is already
    # listening, so two dashboards would silently share it.
    allow_reuse_address = os.name != "nt"

    def server_bind(self):
        if os.name == "nt" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def _port_answers(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.3)
        return s.connect_ex(("127.0.0.1", port)) == 0


def find_running_dashboard(port):
    """Return health info if `port` serves this same dashboard build for the same studio directory."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=0.8) as resp:
            info = json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None
    if (
        isinstance(info, dict)
        and info.get("app") == DASHBOARD_APP_ID
        and info.get("build") == DASHBOARD_BUILD
        and info.get("globalDir") == normalize_path(get_global_studio_dir())
    ):
        return info
    return None


def bind_dashboard_server(host, preferred_port, handler_cls, allow_reuse=True):
    """Bind the first usable port at or after preferred_port.

    Returns (server, None) for a fresh server, or (None, port) when an identical
    dashboard is already serving the same studio directory on that port.
    """
    last_port = min(preferred_port + PORT_SEARCH_LIMIT, 65536)
    for port in range(preferred_port, last_port):
        if _port_answers(port):
            if allow_reuse and find_running_dashboard(port):
                return None, port
            continue
        try:
            return DashboardServer((host, port), handler_cls), None
        except OSError as e:
            if e.errno in PORT_IN_USE_ERRNOS or getattr(e, "winerror", None) in PORT_IN_USE_ERRNOS:
                continue
            raise
    return DashboardServer((host, 0), handler_cls), None

def get_local_network_ip():
    """Detects primary LAN IPv4 address for auto-hosting on network."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except Exception:
        try:
            return socket.gethostbyname(socket.gethostname())
        except Exception:
            return "127.0.0.1"

def get_home_dir():
    return os.environ.get("HOME") or os.environ.get("USERPROFILE") or os.path.expanduser("~")

def get_global_studio_dir():
    home = get_home_dir()
    return os.environ.get("ALS_GLOBAL_DIR") or os.path.join(home, ".learning-studio")

def get_projects_registry_path():
    return os.path.join(get_global_studio_dir(), "projects.json")


def normalize_path(raw_path):
    if not raw_path:
        return ""
    return os.path.realpath(os.path.abspath(os.path.expanduser(raw_path)))


def _force_rmtree(path):
    def _make_writable_and_retry(func, target, _exc):
        try:
            os.chmod(os.path.dirname(target), stat.S_IRWXU)
            os.chmod(target, stat.S_IRWXU)
            func(target)
        except OSError:
            pass

    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=_make_writable_and_retry)
    else:
        shutil.rmtree(path, onerror=_make_writable_and_retry)


def remove_project_directory(project_path):
    """Delete a project folder. Returns a leftover path if some files could not be removed.

    The folder is first renamed to a hidden sibling so it disappears from its
    registered location in one step, even if removing its contents is slow or
    partially fails.
    """
    if not os.path.lexists(project_path):
        return None
    parent, name = os.path.split(project_path.rstrip(os.sep))
    staging = os.path.join(parent, f".{name}.als-deleting-{os.getpid()}-{int(time.time() * 1000)}")
    try:
        os.rename(project_path, staging)
    except OSError:
        staging = project_path
    _force_rmtree(staging)
    if not os.path.lexists(staging):
        return None
    if staging == project_path:
        raise OSError(f"Could not delete every file in {project_path}. Check permissions and close programs using it.")
    return staging


def project_directory_for_deletion(project, projects):
    raw_path = project.get("projectPath")
    if not raw_path:
        raise ValueError("This project has no registered directory.")

    expanded_path = os.path.abspath(os.path.expanduser(raw_path))
    if os.path.islink(expanded_path):
        raise ValueError("Refusing to delete a project directory that is a symbolic link.")
    project_path = os.path.realpath(expanded_path)
    home_path = os.path.realpath(get_home_dir())
    if (
        project_path == os.path.abspath(os.sep)
        or project_path == home_path
        or home_path.startswith(project_path + os.sep)
    ):
        raise ValueError("Refusing to delete a filesystem root or a directory containing your home folder.")

    script_dir = os.path.realpath(os.path.dirname(__file__))
    if script_dir == project_path or script_dir.startswith(project_path + os.sep):
        raise ValueError("Refusing to delete the directory containing the running dashboard.")

    for other in projects:
        if other.get("id") == project.get("id") or not other.get("projectPath"):
            continue
        other_path = os.path.realpath(os.path.abspath(os.path.expanduser(other["projectPath"])))
        if other_path == project_path or other_path.startswith(project_path + os.sep):
            raise ValueError("This directory contains another registered project.")

    if os.path.lexists(expanded_path):
        if not os.path.isdir(project_path):
            raise ValueError("The registered project path is not a directory.")
        if not find_workspace_instance_dir(project_path):
            raise ValueError("The directory does not contain a recognized learning workspace.")

    return project_path


STATE_DIR_NAMES = (".learning-studio", ".system-design")

def get_base_dir_from_inst(inst_dir):
    if not inst_dir:
        return inst_dir
    norm = os.path.normpath(inst_dir)
    if os.path.basename(norm) in STATE_DIR_NAMES:
        return os.path.dirname(norm)
    return norm

def find_workspace_instance_dir(base_dir):
    """Return .learning-studio (preferred) or legacy .system-design inside base_dir."""
    if not base_dir:
        return None
    norm = os.path.abspath(os.path.expanduser(base_dir))
    if os.path.basename(norm) in STATE_DIR_NAMES and os.path.isdir(norm):
        return norm
    for sd in STATE_DIR_NAMES:
        cand = os.path.join(norm, sd)
        if os.path.isdir(cand) and os.path.isfile(os.path.join(cand, "manifest.json")):
            return cand
    for sd in STATE_DIR_NAMES:
        cand = os.path.join(norm, sd)
        if os.path.isdir(cand):
            return cand
    return None

def load_projects_registry():
    reg_path = get_projects_registry_path()
    if not os.path.exists(reg_path):
        return {"$schemaVersion": "3.2", "activeProjectId": None, "projects": [], "unregisteredPaths": []}
    try:
        with open(reg_path, "r", encoding="utf-8") as f:
            data = json.load(f)
            if not isinstance(data, dict):
                return {"$schemaVersion": "3.2", "activeProjectId": None, "projects": [], "unregisteredPaths": []}
            if "unregisteredPaths" not in data:
                data["unregisteredPaths"] = []
            return data
    except Exception:
        return {"$schemaVersion": "3.2", "activeProjectId": None, "projects": [], "unregisteredPaths": []}

REGISTRY_LOCK = threading.RLock()
RUNTIME_PROJECT_FIELDS = ("progress", "missingOnDisk", "gitBranch", "activeTopicTitle")


def _persistable_registry(data):
    out = dict(data)
    out["projects"] = [
        {k: v for k, v in p.items() if k not in RUNTIME_PROJECT_FIELDS}
        for p in data.get("projects", [])
        if isinstance(p, dict)
    ]
    return out


def save_projects_registry(data):
    with REGISTRY_LOCK:
        reg_path = get_projects_registry_path()
        os.makedirs(os.path.dirname(reg_path), exist_ok=True)
        temp_path = f"{reg_path}.tmp.{os.getpid()}.{threading.get_ident()}"
        with open(temp_path, "w", encoding="utf-8") as f:
            json.dump(_persistable_registry(data), f, indent=2, ensure_ascii=False)
        os.replace(temp_path, reg_path)


def _has_workspace_state(project_path):
    return any(os.path.isdir(os.path.join(project_path, sd)) for sd in STATE_DIR_NAMES)

def _parse_cursor_focus_id(inst_dir):
    cursor_path = os.path.join(inst_dir, "CURSOR.md")
    if os.path.isfile(cursor_path):
        try:
            text = open(cursor_path, "r", encoding="utf-8").read()
            m = re.search(r'"topicId"\s*:\s*"([^"]+)"', text)
            if m:
                return m.group(1)
        except Exception:
            pass
    return None

def _is_topic_done(topic):
    return bool(topic.get("completed")) or topic.get("status") in ("completed", "verified")

def resolve_manifest_metrics(manifest_path, base_dir=None):
    """Parses manifest.json (v5 tiers[] or legacy curriculum.clusters[]) live from disk."""
    if not manifest_path or not os.path.isfile(manifest_path):
        return None
    try:
        with open(manifest_path, "r", encoding="utf-8") as f:
            manifest = json.load(f)
        inst_dir = os.path.dirname(manifest_path)

        clusters = []
        if isinstance(manifest.get("tiers"), list) and manifest["tiers"]:
            for tier in manifest["tiers"]:
                for c in tier.get("clusters", []) or []:
                    clusters.append(c)
        else:
            clusters = (manifest.get("curriculum") or {}).get("clusters", []) or []

        total_topics = sum(len(c.get("topics", []) or []) for c in clusters)
        verified_topics = sum(1 for c in clusters for t in (c.get("topics", []) or []) if _is_topic_done(t))

        curriculum = manifest.get("curriculum") or {}
        active_topic_id = curriculum.get("activeTopicId") or manifest.get("activeTopicId") or _parse_cursor_focus_id(inst_dir) or "none"
        active_cluster_id = curriculum.get("activeClusterId") or "none"
        active_track = curriculum.get("activeTrackId") or curriculum.get("track") or manifest.get("track") or manifest.get("domainPack") or "full-mastery"

        active_topic_title = "Foundation Initialization"
        first_pending = None
        for c in clusters:
            for t in c.get("topics", []) or []:
                tid = t.get("topicId") or t.get("id")
                if not first_pending and not _is_topic_done(t):
                    first_pending = (tid, t.get("title") or t.get("name") or tid, c.get("id") or c.get("code") or "none")
                if tid == active_topic_id:
                    active_topic_title = t.get("title") or t.get("name") or active_topic_title
                    if active_cluster_id == "none":
                        active_cluster_id = c.get("id") or c.get("code") or "none"
        if (active_topic_id == "none" or active_topic_title == "Foundation Initialization") and first_pending:
            active_topic_id, active_topic_title, active_cluster_id = first_pending

        git_branch = "main"
        if base_dir and os.path.isdir(base_dir):
            git_branch = get_git_info(base_dir).get("branch", "main")

        pct = round((verified_topics / total_topics) * 100) if total_topics > 0 else 0
        return {
            "instanceName": manifest.get("courseTitle") or manifest.get("projectName") or manifest.get("instanceName"),
            "domainPack": manifest.get("domainPack") or "",
            "track": active_track,
            "totalTopics": total_topics,
            "verifiedTopics": verified_topics,
            "completed": verified_topics,
            "total": total_topics,
            "percentage": pct,
            "activeTopicId": active_topic_id,
            "activeTopicTitle": active_topic_title,
            "activeClusterId": active_cluster_id,
            "gitBranch": git_branch,
            "lastActive": datetime.datetime.fromtimestamp(os.path.getmtime(manifest_path), tz=datetime.timezone.utc).isoformat()
        }
    except Exception:
        return None

def get_live_projects_registry(current_inst_dir=None, save_back=True):
    """
    Live view of the project registry, reconciled with what is actually on disk.

    Entries whose folder no longer exists (or no longer holds a learning
    workspace) are dropped, duplicates of the same real path are merged, and
    only the studio projects folder plus the workspace being served are
    auto-registered. The registry file is rewritten only when it changed.
    """
    with REGISTRY_LOCK:
        loaded = load_projects_registry()
        before = json.dumps(_persistable_registry(loaded), sort_keys=True)
        reg = json.loads(json.dumps(loaded))
        active_id = reg.get("activeProjectId")

        unregistered = {normalize_path(u) for u in reg.get("unregisteredPaths", []) if u}
        unregistered = {u for u in unregistered if os.path.isdir(u)}

        projects = []
        seen_paths = set()
        for p in reg.get("projects", []):
            if not isinstance(p, dict):
                continue
            p_path = normalize_path(p.get("projectPath"))
            if not p_path or p_path in seen_paths:
                continue
            if not os.path.isdir(p_path) or not _has_workspace_state(p_path):
                continue
            seen_paths.add(p_path)
            projects.append(p)

        studio_projects_dir = os.path.join(get_global_studio_dir(), "projects")
        studio_projects_norm = normalize_path(studio_projects_dir)
        candidates = []
        if os.path.isdir(studio_projects_dir):
            try:
                for entry in sorted(os.listdir(studio_projects_dir)):
                    cand = os.path.join(studio_projects_dir, entry)
                    if os.path.isdir(cand):
                        candidates.append(cand)
            except OSError:
                pass
        if current_inst_dir:
            candidates.append(get_base_dir_from_inst(os.path.abspath(os.path.expanduser(current_inst_dir))))

        for cand_path in candidates:
            cand_path = os.path.abspath(cand_path)
            cand_norm = normalize_path(cand_path)
            if cand_norm in seen_paths or cand_norm in unregistered:
                continue
            ws_dir = find_workspace_instance_dir(cand_path)
            m_path = os.path.join(ws_dir, "manifest.json") if ws_dir else ""
            if not m_path or not os.path.isfile(m_path):
                continue

            metrics = resolve_manifest_metrics(m_path, cand_path)
            folder_name = os.path.basename(cand_path)
            name = (metrics.get("instanceName") if metrics else None) or folder_name
            slug_id = re.sub(r"[^a-zA-Z0-9_-]", "-", name.lower()).strip("-") or folder_name.lower()
            existing_ids = {p.get("id") for p in projects}
            final_id = slug_id
            counter = 1
            while final_id in existing_ids:
                final_id = f"{slug_id}-{counter}"
                counter += 1

            location_type = "default" if cand_norm.startswith(studio_projects_norm + os.sep) else "custom"
            now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
            projects.append({
                "id": final_id,
                "name": name,
                "locationType": location_type,
                "projectPath": cand_path,
                "domainPack": (metrics.get("domainPack") if metrics else "") or "",
                "track": (metrics.get("track") if metrics else None) or "full-mastery",
                "notesDir": os.path.join(cand_path, "notes"),
                "notesStructure": "per-topic",
                "createdAt": now_iso,
                "lastActive": now_iso
            })
            seen_paths.add(cand_norm)

        for p in projects:
            p_path = os.path.abspath(os.path.expanduser(p.get("projectPath", "")))
            ws_dir = find_workspace_instance_dir(p_path)
            m_path = os.path.join(ws_dir, "manifest.json") if ws_dir else ""
            metrics = resolve_manifest_metrics(m_path, p_path)
            if metrics:
                p["name"] = metrics["instanceName"] or p.get("name")
                if metrics.get("domainPack"):
                    p["domainPack"] = metrics["domainPack"]
                p["track"] = metrics["track"] or p.get("track") or "full-mastery"
                p["gitBranch"] = metrics["gitBranch"]
                p["lastActive"] = metrics["lastActive"]
                p["activeTopicTitle"] = metrics["activeTopicTitle"]
                p["progress"] = {
                    "totalTopics": metrics["totalTopics"],
                    "verifiedTopics": metrics["verifiedTopics"],
                    "completed": metrics["completed"],
                    "total": metrics["total"],
                    "percentage": metrics["percentage"],
                    "activeTopicId": metrics["activeTopicId"],
                    "activeTopicTitle": metrics["activeTopicTitle"],
                    "activeClusterId": metrics["activeClusterId"]
                }
            else:
                default_total = 114 if p.get("track") == "interview-sprint" else 0
                p["progress"] = {
                    "totalTopics": default_total,
                    "verifiedTopics": 0,
                    "completed": 0,
                    "total": default_total,
                    "percentage": 0,
                    "activeTopicId": "none",
                    "activeTopicTitle": "Foundation Initialization",
                    "activeClusterId": "none"
                }

        reg["projects"] = projects
        reg["unregisteredPaths"] = sorted(unregistered)

        if not active_id or not any(p.get("id") == active_id for p in projects):
            matched = None
            if projects and current_inst_dir:
                c_base = normalize_path(get_base_dir_from_inst(os.path.abspath(os.path.expanduser(current_inst_dir))))
                matched = next((p for p in projects if normalize_path(p.get("projectPath")) == c_base), None)
            reg["activeProjectId"] = matched["id"] if matched else (projects[0]["id"] if projects else None)

        if save_back and json.dumps(_persistable_registry(reg), sort_keys=True) != before:
            try:
                save_projects_registry(reg)
            except OSError:
                pass

        return reg

def resolve_instance_dir(raw_dir=None, project_id=None):
    reg = get_live_projects_registry(save_back=False)
    if project_id:
        for p in reg.get("projects", []):
            if p.get("id") == project_id:
                cand = find_workspace_instance_dir(p.get("projectPath", ""))
                if cand and os.path.isdir(cand):
                    return cand

    if raw_dir:
        expanded = os.path.expanduser(raw_dir)
        cand = find_workspace_instance_dir(expanded)
        if cand:
            return cand
        return expanded

    active_id = reg.get("activeProjectId")
    if active_id:
        for p in reg.get("projects", []):
            if p.get("id") == active_id:
                cand = find_workspace_instance_dir(p.get("projectPath", ""))
                if cand and os.path.isfile(os.path.join(cand, "manifest.json")):
                    return cand

    curr = os.getcwd()
    while True:
        cand = find_workspace_instance_dir(curr)
        if cand and os.path.isfile(os.path.join(cand, "manifest.json")):
            return cand
        parent = os.path.dirname(curr)
        if parent == curr:
            break

    for p in reg.get("projects", []):
        cand = find_workspace_instance_dir(p.get("projectPath", ""))
        if cand and os.path.isfile(os.path.join(cand, "manifest.json")):
            return cand

    return None

def _has_git_root(repo_dir):
    try:
        curr = os.path.abspath(repo_dir)
        for _ in range(12):
            if os.path.exists(os.path.join(curr, ".git")):
                return True
            parent = os.path.dirname(curr)
            if parent == curr:
                break
            curr = parent
    except Exception:
        pass
    return False

def get_git_info(repo_dir):
    info = {"branch": "local", "commit": "none", "clean": True, "dirtyCount": 0}
    if not repo_dir or not os.path.isdir(repo_dir) or not _has_git_root(repo_dir):
        return info
    try:
        res = subprocess.run(["git", "-C", repo_dir, "rev-parse", "--abbrev-ref", "HEAD"], capture_output=True, text=True, check=False, timeout=2)
        if res.returncode == 0 and res.stdout.strip():
            info["branch"] = res.stdout.strip()

        res2 = subprocess.run(["git", "-C", repo_dir, "log", "-1", "--format=%h %s (%cr)"], capture_output=True, text=True, check=False, timeout=2)
        if res2.returncode == 0 and res2.stdout.strip():
            info["commit"] = res2.stdout.strip()

        res3 = subprocess.run(["git", "-C", repo_dir, "status", "--porcelain"], capture_output=True, text=True, check=False, timeout=2)
        if res3.returncode == 0:
            lines = [l for l in res3.stdout.splitlines() if l.strip()]
            info["dirtyCount"] = len(lines)
            info["clean"] = (len(lines) == 0)
    except Exception:
        pass
    return info

def scan_lessons(inst_dir):
    lessons_dir = os.path.join(inst_dir, "lessons")
    if not os.path.isdir(lessons_dir):
        return []
    items = []
    for f in sorted(os.listdir(lessons_dir)):
        if f.endswith(".html") or f.endswith(".md"):
            fp = os.path.join(lessons_dir, f)
            items.append({
                "filename": f,
                "path": f"lessons/{f}",
                "size": os.path.getsize(fp),
                "modified": datetime.datetime.fromtimestamp(os.path.getmtime(fp), datetime.timezone.utc).isoformat(),
                "format": "markdown" if f.endswith(".md") else "html"
            })
    return items

def scan_notes(base_dir, inst_dir):
    notes_dir_rel = "notes"
    settings_path = os.path.join(inst_dir, "settings.json")
    if os.path.isfile(settings_path):
        try:
            with open(settings_path, "r", encoding="utf-8") as sf:
                s = json.load(sf)
                notes_dir_rel = s.get("paths", {}).get("notesDir") or s.get("notesDir") or "notes"
        except Exception:
            pass

    notes_dir = notes_dir_rel if os.path.isabs(notes_dir_rel) else os.path.join(base_dir, notes_dir_rel)
    if not os.path.isdir(notes_dir):
        return []

    items = []
    for root, _, files in os.walk(notes_dir):
        for f in files:
            if f.endswith(".md"):
                full_p = os.path.join(root, f)
                rel_p = os.path.relpath(full_p, notes_dir)
                items.append({
                    "filename": f,
                    "relPath": rel_p,
                    "fullPath": full_p,
                    "size": os.path.getsize(full_p),
                    "modified": datetime.datetime.fromtimestamp(os.path.getmtime(full_p), datetime.timezone.utc).isoformat()
                })
    return sorted(items, key=lambda x: x["relPath"])

def get_highlights_candidates(inst_dir, artifact_path):
    clean_p = artifact_path.replace("\\", "/").strip("/")
    candidates = []

    # 1. Notes artifacts: notes/... or tier-...
    if clean_p.startswith("notes/"):
        slug = clean_p.replace("/", "--")
        candidates.append(os.path.join(inst_dir, "highlights", f"{slug}.json"))
        unprefixed = clean_p[6:]
        candidates.append(os.path.join(inst_dir, "highlights", f"{unprefixed.replace('/', '--')}.json"))
        candidates.append(os.path.join(inst_dir, "highlights", f"notes--{unprefixed.replace('/', '--')}.json"))
    elif any(clean_p.startswith(pfx) for pfx in ["tier-", "tier_"]):
        candidates.append(os.path.join(inst_dir, "highlights", f"notes--{clean_p.replace('/', '--')}.json"))
        candidates.append(os.path.join(inst_dir, "highlights", f"{clean_p.replace('/', '--')}.json"))
    elif clean_p in ("DECISIONS.md", "MASTERY-LOG.md") or clean_p.endswith(("/DECISIONS.md", "/MASTERY-LOG.md")):
        base_log = os.path.splitext(os.path.basename(clean_p))[0]
        candidates.append(os.path.join(inst_dir, "highlights", f"{base_log}.json"))
        candidates.append(os.path.join(inst_dir, "highlights", f"{base_log}.md.json"))
        candidates.append(os.path.join(inst_dir, f"{base_log}.md.highlights.json"))
        candidates.append(os.path.join(inst_dir, "highlights", "DECISIONS.json"))
    else:
        # Lesson artifacts: lessons/<slug>.html, <slug>.html, <slug>.md, topic.<slug>, etc.
        base_name = os.path.basename(clean_p)
        stem, ext = os.path.splitext(base_name)
        if clean_p.startswith("topic."):
            stem = clean_p.replace("topic.", "").replace(".", "-")
        elif stem.startswith("topic."):
            stem = stem.replace("topic.", "").replace(".", "-")

        # Strip any "lessons--" prefix if already present in stem
        if stem.startswith("lessons--"):
            stem = stem[9:]

        # Canonical HTML lesson candidate is always first
        candidates.append(os.path.join(inst_dir, "highlights", f"lessons--{stem}.html.json"))
        candidates.append(os.path.join(inst_dir, "highlights", f"lessons--{stem}.json"))
        # Legacy markdown lesson highlights
        candidates.append(os.path.join(inst_dir, "highlights", f"lessons--{stem}.md.json"))
        # Unprefixed variants
        candidates.append(os.path.join(inst_dir, "highlights", f"{stem}.html.json"))
        candidates.append(os.path.join(inst_dir, "highlights", f"{stem}.json"))
        candidates.append(os.path.join(inst_dir, "highlights", f"{stem}.md.json"))
        # Sidecar variants next to lessons
        candidates.append(os.path.join(inst_dir, "lessons", f"{stem}.html.highlights.json"))
        candidates.append(os.path.join(inst_dir, "lessons", f"{stem}.highlights.json"))
        candidates.append(os.path.join(inst_dir, "lessons", f"{stem}.md.highlights.json"))

    # Direct flat-slug fallbacks
    flat_slug = clean_p.replace("/", "--")
    candidates.append(os.path.join(inst_dir, "highlights", f"{flat_slug}.json"))
    candidates.append(os.path.join(inst_dir, "highlights", f"{os.path.basename(clean_p)}.json"))
    candidates.append(os.path.join(inst_dir, clean_p + ".highlights.json"))

    # De-duplicate while preserving priority order
    seen = set()
    unique_candidates = []
    for c in candidates:
        norm = os.path.normpath(c)
        if norm not in seen:
            seen.add(norm)
            unique_candidates.append(norm)
    return unique_candidates

def get_highlights_path(inst_dir, artifact_path):
    candidates = get_highlights_candidates(inst_dir, artifact_path)
    for c in candidates:
        if os.path.isfile(c):
            return c
    return candidates[0]

def load_highlights_data(inst_dir, artifact_path):
    candidates = get_highlights_candidates(inst_dir, artifact_path)
    combined = []
    seen_ids = set()

    for c in candidates:
        if os.path.isfile(c):
            try:
                with open(c, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    items = data if isinstance(data, list) else data.get("highlights", [])
                    for item in items:
                        if isinstance(item, dict):
                            hl_id = item.get("id") or f"{item.get('text', '')}_{item.get('color', '')}"
                            if hl_id not in seen_ids:
                                seen_ids.add(hl_id)
                                combined.append(item)
            except Exception:
                pass

    return combined

def atomic_write_text(target_path, content):
    target_dir = os.path.dirname(os.path.abspath(target_path))
    os.makedirs(target_dir, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(prefix=".als-tmp-", dir=target_dir)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, target_path)
    except Exception:
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except Exception:
                pass
        raise

def save_highlights_data(inst_dir, artifact_path, data):
    candidates = get_highlights_candidates(inst_dir, artifact_path)
    canonical = candidates[0]
    atomic_write_text(canonical, json.dumps(data, indent=2))

    # Clean up legacy .md.json if canonical .html.json has been written
    for old_c in candidates[1:]:
        if os.path.isfile(old_c) and old_c.endswith(".md.json") and old_c != canonical:
            try:
                os.remove(old_c)
            except Exception:
                pass

def compute_instance_state_hash(inst_dir, base_dir):
    try:
        files_to_check = [
            os.path.join(inst_dir, "manifest.json") if inst_dir else "",
            os.path.join(inst_dir, "CURSOR.md") if inst_dir else "",
            os.path.join(inst_dir, "CURRICULUM.md") if inst_dir else "",
            os.path.join(inst_dir, "DECISIONS.md") if inst_dir else "",
            os.path.join(inst_dir, "MASTERY-LOG.md") if inst_dir else "",
            os.path.join(inst_dir, "INSTRUCTIONS.md") if inst_dir else "",
            os.path.join(inst_dir, "pedagogy-profile.json") if inst_dir else "",
            os.path.join(inst_dir, "experience-telemetry.json") if inst_dir else "",
            os.path.join(inst_dir, "settings.json") if inst_dir else "",
            os.path.join(inst_dir, "revisions.json") if inst_dir else "",
            get_projects_registry_path()
        ]
        mtimes = []
        for f in files_to_check:
            if f and os.path.isfile(f):
                mtimes.append(f"{os.path.basename(f)}:{os.path.getmtime(f)}:{os.path.getsize(f)}")

        # Watch central studio projects directory for new/deleted project folders
        studio_projects = os.path.join(get_global_studio_dir(), "projects")
        if os.path.isdir(studio_projects):
            mtimes.append(f"projects_dir:{os.path.getmtime(studio_projects)}:{len(os.listdir(studio_projects))}")

        # Watch lessons and notes directories
        if inst_dir:
            lessons_dir = os.path.join(inst_dir, "lessons")
            if os.path.isdir(lessons_dir):
                mtimes.append(f"lessons:{os.path.getmtime(lessons_dir)}:{len(os.listdir(lessons_dir))}")

        if base_dir:
            notes_dir = os.path.join(base_dir, "notes")
            if os.path.isdir(notes_dir):
                mtimes.append(f"notes:{os.path.getmtime(notes_dir)}:{len(os.listdir(notes_dir))}")

        return "|".join(mtimes)
    except Exception:
        return str(time.time())

CURRENT_SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
if CURRENT_SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, CURRENT_SCRIPTS_DIR)

try:
    import importlib
    update_revisions_mod = importlib.import_module("update-revisions")
except Exception:
    update_revisions_mod = None

DASHBOARD_HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en" class="__ALS_DARK_CLASS__" data-theme-preset="__ALS_THEME_PRESET__">
<head>
  <meta charset="UTF-8" />
  <script>
    (function() {
      var preset = "__ALS_THEME_PRESET__" || "slate-clean";
      if (preset === "__ALS_THEME_PRESET__") {
        try {
          preset = localStorage.getItem("sds_theme_preset") || "slate-clean";
        } catch(e) { preset = "slate-clean"; }
      }
      var isDark = (preset !== "editorial-paper" && preset !== "solarized-ink");
      document.documentElement.setAttribute("data-theme-preset", preset);
      document.documentElement.setAttribute("data-theme", preset);
      if (isDark) {
        document.documentElement.classList.add("dark");
      } else {
        document.documentElement.classList.remove("dark");
      }
      try {
        localStorage.setItem("sds_theme_preset", preset);
        localStorage.setItem("sds_theme", isDark ? "dark" : "light");
      } catch (e) {}
    })();
  </script>
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Agentic Learning Studio — Localhost Interactive Workbench</title>
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Space+Grotesk:wght@500;600;700;800&family=JetBrains+Mono:wght@500;600;700&display=swap" rel="stylesheet" />
  <link href="https://fonts.googleapis.com/css2?family=Material+Symbols+Outlined:opsz,wght,FILL,GRAD@20..48,100..700,0..1,-50..200" rel="stylesheet" />
  <style>
    :root {
      --surface: #f5f0e8;
      --surface-container: #eee9e0;
      --surface-container-high: #e8e3da;
      --surface-container-low: #f2ede5;
      --surface-container-lowest: #ffffff;
      --on-surface: #1a1a1a;
      --on-surface-variant: #4a4a4a;
      --primary: #1a1a1a;
      --primary-container: #ffcc00;
      --on-primary-container: #1a1a1a;
      --secondary: #dc2626;
      --tertiary: #0055ff;
      --emerald: #059669;
      --emerald-light: #10b981;
      --border-color: #1a1a1a;
      --shadow-color: #1a1a1a;
      --font-headline: 'Space Grotesk', -apple-system, BlinkMacSystemFont, sans-serif;
      --font-body: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
      --font-mono: 'JetBrains Mono', ui-monospace, Menlo, monospace;
    }

    html.dark {
      --surface: #141414;
      --surface-container: #1f1f1f;
      --surface-container-high: #282828;
      --surface-container-low: #181818;
      --surface-container-lowest: #1c1c1c;
      --on-surface: #f5f0e8;
      --on-surface-variant: #a8a398;
      --primary: #f5f0e8;
      --primary-container: #ffcc00;
      --on-primary-container: #1a1a1a;
      --secondary: #dc2626;
      --tertiary: #388bfd;
      --emerald: #10b981;
      --emerald-light: #34d399;
      --border-color: #383838;
      --shadow-color: #000000;
    }

    /* DYNAMIC LIVE READING PRESETS */
    html[data-theme-preset="slate-clean"].dark {
      --surface: #0f172a;
      --surface-container: #1e293b;
      --surface-container-high: #334155;
      --surface-container-low: #090d16;
      --surface-container-lowest: #1e293b;
      --on-surface: #f8fafc;
      --on-surface-variant: #94a3b8;
      --primary: #f8fafc;
      --primary-container: #ffcc00;
      --on-primary-container: #1a1a1a;
      --secondary: #dc2626;
      --tertiary: #38bdf8;
      --border-color: #334155;
      --shadow-color: #000000;
    }

    html[data-theme-preset="cyber-obsidian"].dark,
    html[data-theme-preset="midnight-neon"].dark {
      --surface: #05070c;
      --surface-container: #0d1117;
      --surface-container-high: #161b22;
      --surface-container-low: #020408;
      --surface-container-lowest: #0d1117;
      --on-surface: #f0f6fc;
      --on-surface-variant: #8b949e;
      --primary: #f0f6fc;
      --primary-container: #00e5ff;
      --on-primary-container: #000000;
      --secondary: #ff3366;
      --tertiary: #00e5ff;
      --border-color: #30363d;
      --shadow-color: #000000;
    }

    html[data-theme-preset="nordic-frost"].dark {
      --surface: #242933;
      --surface-container: #2e3440;
      --surface-container-high: #3b4252;
      --surface-container-low: #1e222a;
      --surface-container-lowest: #2e3440;
      --on-surface: #eceff4;
      --on-surface-variant: #d8dee9;
      --primary: #eceff4;
      --primary-container: #88c0d0;
      --on-primary-container: #242933;
      --secondary: #bf616a;
      --tertiary: #81a1c1;
      --border-color: #434c5e;
      --shadow-color: #000000;
    }

    html[data-theme-preset="warm-amber"].dark {
      --surface: #1c1917;
      --surface-container: #292524;
      --surface-container-high: #44403c;
      --surface-container-low: #141210;
      --surface-container-lowest: #292524;
      --on-surface: #fafaf9;
      --on-surface-variant: #a8a29e;
      --primary: #fafaf9;
      --primary-container: #f59e0b;
      --on-primary-container: #1c1917;
      --secondary: #ef4444;
      --tertiary: #fbbf24;
      --border-color: #44403c;
      --shadow-color: #000000;
    }

    html[data-theme-preset="solarized-ink"] {
      --surface: #fdf6e3;
      --surface-container: #eee8d5;
      --surface-container-high: #e8e0c8;
      --surface-container-low: #faf3df;
      --surface-container-lowest: #fffdf4;
      --on-surface: #073642;
      --on-surface-variant: #657b83;
      --primary: #268bd2;
      --primary-container: #f5e9c8;
      --on-primary-container: #073642;
      --secondary: #b58900;
      --tertiary: #2aa198;
      --border-color: #ded5ba;
      --shadow-color: #000000;
    }

    html[data-theme-preset="forest-zen"].dark {
      --surface: #111c18;
      --surface-container: #1b2b23;
      --surface-container-high: #24382d;
      --surface-container-low: #0d1512;
      --surface-container-lowest: #1b2b23;
      --on-surface: #e6f2ea;
      --on-surface-variant: #93b3a0;
      --primary: #b7e4c7;
      --primary-container: #7fb685;
      --on-primary-container: #111c18;
      --secondary: #d9a441;
      --tertiary: #7fb685;
      --border-color: #2d4436;
      --shadow-color: #000000;
    }

    html[data-theme-preset="editorial-paper"] {
      --surface: #f5f0e8;
      --surface-container: #eee9e0;
      --surface-container-high: #e8e3da;
      --surface-container-low: #f2ede5;
      --surface-container-lowest: #ffffff;
      --on-surface: #1a1a1a;
      --on-surface-variant: #4a4a4a;
      --primary: #1a1a1a;
      --primary-container: #ffcc00;
      --on-primary-container: #1a1a1a;
      --secondary: #dc2626;
      --tertiary: #0055ff;
      --border-color: #1a1a1a;
      --shadow-color: #1a1a1a;
    }

    * { box-sizing: border-box; margin: 0; padding: 0; }
    .material-symbols-outlined {
      font-family: 'Material Symbols Outlined';
      font-weight: normal;
      font-style: normal;
      font-size: 18px;
      line-height: 1;
      letter-spacing: normal;
      text-transform: none;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      white-space: nowrap;
      word-wrap: normal;
      direction: ltr;
      -webkit-font-feature-settings: 'liga';
      -webkit-font-smoothing: antialiased;
      vertical-align: middle;
      user-select: none;
    }
    body {
      background-color: var(--surface);
      color: var(--on-surface);
      font-family: var(--font-body);
      min-height: 100vh;
      display: flex;
      flex-direction: column;
      overflow-x: hidden;
      -webkit-font-smoothing: antialiased;
      transition: background-color 0.15s ease, color 0.15s ease;
    }

    /* TOP NAVBAR (Reused directly from docs/index.html) */
    header.studio-navbar {
      position: fixed;
      top: 0;
      left: 0;
      right: 0;
      height: 64px;
      background-color: var(--surface);
      border-bottom: 3px solid var(--border-color);
      z-index: 50;
      padding: 0 1.5rem;
      display: flex;
      align-items: center;
      justify-content: space-between;
      transition: background-color 0.15s ease, border-color 0.15s ease;
    }

    .nav-left {
      display: flex;
      align-items: center;
      gap: 12px;
      flex-shrink: 0;
    }

    .nav-content {
      display: flex;
      align-items: center;
      justify-content: space-between;
      flex: 1;
      min-width: 0;
      gap: 12px;
    }

    .nav-mobile-toggle {
      display: none;
    }

    .nav-brand {
      display: flex;
      align-items: center;
      gap: 10px;
      text-decoration: none;
      color: var(--on-surface);
      cursor: pointer;
      padding: 0;
      border: 0;
      background: transparent;
    }

    .brand-icon-box {
      width: 34px;
      height: 34px;
      display: flex;
      align-items: center;
      justify-content: center;
      border-radius: 8px;
      background-color: #ffcc00;
      color: #111318;
      font-family: var(--font-headline);
      font-size: 15px;
      font-weight: 800;
      letter-spacing: -0.05em;
      flex-shrink: 0;
    }

    .brand-title {
      font-family: var(--font-headline);
      font-weight: 800;
      font-size: 17px;
      letter-spacing: -0.02em;
      text-transform: uppercase;
      color: var(--on-surface);
    }

    .active-project-pill {
      display: flex;
      align-items: center;
      gap: 6px;
      padding: 4px 10px;
      border: 2px solid var(--border-color);
      background-color: var(--surface-container-low);
      font-family: var(--font-mono);
      font-size: 11px;
      font-weight: 700;
      box-shadow: 2px 2px 0px var(--shadow-color);
      cursor: pointer;
      max-width: 220px;
      overflow: hidden;
      white-space: nowrap;
      text-overflow: ellipsis;
    }

    .nav-project-dropdown {
      display: flex;
      align-items: center;
      gap: 6px;
      padding: 3px 8px 3px 10px;
      border: 2px solid var(--border-color);
      background-color: var(--surface-container-low);
      font-family: var(--font-mono);
      font-size: 11px;
      font-weight: 700;
      box-shadow: 2px 2px 0px var(--shadow-color);
      position: relative;
      cursor: pointer;
      min-width: 190px;
      max-width: 320px;
      transition: all 0.15s ease;
    }
    .nav-project-dropdown:hover, .nav-project-dropdown:focus-within {
      border-color: var(--primary-container);
      box-shadow: 3px 3px 0px var(--shadow-color);
    }
    .nav-project-select {
      appearance: none;
      -webkit-appearance: none;
      -moz-appearance: none;
      background: transparent;
      border: none;
      outline: none;
      font-family: var(--font-mono);
      font-size: 11px;
      font-weight: 700;
      color: var(--on-surface);
      cursor: pointer;
      padding-right: 22px;
      text-overflow: ellipsis;
      overflow: hidden;
      white-space: nowrap;
      width: 100%;
      min-width: 0;
    }
    .nav-project-select option {
      background-color: var(--surface-container-high);
      color: var(--on-surface);
      font-family: var(--font-mono);
      font-size: 12px;
    }
    .nav-project-caret {
      position: absolute;
      right: 6px;
      pointer-events: none;
      font-size: 14px;
      color: var(--on-surface-variant);
    }

    .version-tag-pill {
      display: inline-flex;
      align-items: center;
      gap: 5px;
      padding: 3px 8px;
      border: 1.5px solid var(--border-color);
      background: var(--surface-container-low);
      font-family: var(--font-mono);
      font-size: 11px;
      font-weight: 700;
      color: var(--on-surface-variant);
      cursor: pointer;
      transition: all 0.15s ease;
      box-shadow: 1px 1px 0px var(--shadow-color);
    }
    .version-tag-pill:hover {
      border-color: var(--primary-container);
      color: var(--on-surface);
      background: var(--surface-container-high);
      box-shadow: 2px 2px 0px var(--shadow-color);
    }
    .status-dot.green {
      background-color: var(--emerald-light, #10b981);
    }

    /* SLIDE-OVER HIGHLIGHTS SIDEBAR (KEY TERMS GLOSSARY PATTERN) */
    .hl-sidebar-trigger {
      padding: 3px 8px !important;
      font-size: 10.5px !important;
      display: inline-flex !important;
      align-items: center;
      gap: 4px;
      border-radius: 3px;
    }
    .hl-count-pill {
      display: inline-flex;
      align-items: center;
      justify-content: center;
      min-width: 16px;
      height: 16px;
      padding: 0 4px;
      border-radius: 9999px;
      background: var(--primary-container);
      color: var(--on-primary-container);
      font-family: var(--font-mono);
      font-size: 9.5px;
      font-weight: 800;
    }
    .hl-drawer {
      position: fixed;
      top: 0;
      right: 0;
      bottom: 0;
      width: min(360px, 92vw);
      background: var(--surface);
      border-left: 2px solid var(--border-color);
      box-shadow: -8px 0 32px rgba(0, 0, 0, 0.45);
      z-index: 1200;
      display: flex;
      flex-direction: column;
      transform: translateX(100%);
      transition: transform 0.22s cubic-bezier(0.16, 1, 0.3, 1), visibility 0s linear 0.22s;
      pointer-events: none;
      visibility: hidden;
    }
    .hl-drawer.is-open {
      transform: translateX(0);
      pointer-events: auto;
      visibility: visible;
      transition: transform 0.22s cubic-bezier(0.16, 1, 0.3, 1);
    }
    .hl-drawer-header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: 14px 16px;
      border-bottom: 1.5px solid var(--border-color);
      background: var(--surface-container-low);
      flex-shrink: 0;
    }
    .hl-drawer-filters {
      padding: 10px 14px;
      border-bottom: 1px solid var(--border-color);
      display: flex;
      flex-direction: column;
      gap: 8px;
      background: var(--surface-container-lowest);
      flex-shrink: 0;
    }
    .hl-drawer-search {
      width: 100%;
      padding: 6px 10px;
      border: 1.5px solid var(--border-color);
      background: var(--surface);
      color: var(--on-surface);
      font-family: var(--font-mono);
      font-size: 11.5px;
      border-radius: 3px;
      outline: none;
      box-sizing: border-box;
    }
    .hl-drawer-search:focus {
      border-color: var(--primary-container);
    }
    .hl-filter-pills {
      display: flex;
      gap: 4px;
      flex-wrap: wrap;
    }
    .hl-filter-pill {
      display: inline-flex;
      align-items: center;
      gap: 4px;
      padding: 3px 8px;
      border: 1px solid var(--border-color);
      background: var(--surface-container-high);
      color: var(--on-surface-variant);
      font-family: var(--font-mono);
      font-size: 10px;
      font-weight: 700;
      border-radius: 9999px;
      cursor: pointer;
      transition: all 0.12s ease;
    }
    .hl-filter-pill.active, .hl-filter-pill:hover {
      background: var(--primary-container);
      color: var(--on-primary-container);
      border-color: var(--border-color);
    }
    .hl-drawer-body {
      flex: 1;
      overflow-y: auto;
      padding: 12px 14px;
      display: flex;
      flex-direction: column;
      gap: 10px;
    }
    .hl-sidebar-card {
      padding: 10px 12px;
      background: var(--surface-container-low);
      border: 1.5px solid var(--border-color);
      border-radius: 4px;
      cursor: pointer;
      transition: transform 0.12s ease, box-shadow 0.12s ease, border-color 0.12s ease;
      display: flex;
      flex-direction: column;
      gap: 6px;
    }
    .hl-sidebar-card:hover {
      transform: translate(-1px, -1px);
      box-shadow: 3px 3px 0px var(--shadow-color);
      border-color: var(--primary-container);
    }
    .hl-sidebar-card-top {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 6px;
    }
    .hl-sidebar-meta {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      font-family: var(--font-mono);
      font-size: 10px;
      font-weight: 700;
      text-transform: uppercase;
      color: var(--on-surface-variant);
    }
    .hl-sidebar-stage-badge {
      padding: 1px 5px;
      background: var(--surface-container-high);
      border: 1px solid var(--border-color);
      border-radius: 2px;
      font-size: 9.5px;
      color: var(--on-surface);
    }
    .hl-sidebar-quote {
      font-size: 12px;
      line-height: 1.55;
      color: var(--on-surface);
      border-left: 3px solid var(--primary-container);
      padding-left: 8px;
      word-break: break-word;
    }
    .hl-sidebar-quote.color-yellow { border-left-color: #facc15; }
    .hl-sidebar-quote.color-emerald { border-left-color: #10b981; }
    .hl-sidebar-quote.color-cyan { border-left-color: #00e5ff; }
    .hl-sidebar-jump-hint {
      font-family: var(--font-mono);
      font-size: 9.5px;
      color: var(--on-surface-variant);
      display: flex;
      align-items: center;
      justify-content: flex-end;
      gap: 3px;
      opacity: 0.75;
    }
    .hl-sidebar-card:hover .hl-sidebar-jump-hint {
      opacity: 1;
      color: var(--on-surface);
    }
    .hl-popover-del-btn {
      background: transparent;
      border: none;
      color: var(--secondary);
      cursor: pointer;
      padding: 2px;
      display: flex;
      align-items: center;
      justify-content: center;
      border-radius: 2px;
      transition: all 0.1s ease;
    }
    .hl-popover-del-btn:hover {
      background: var(--secondary);
      color: #fff;
    }
    @keyframes sdsHlPulse {
      0%, 100% { box-shadow: 0 0 0 0 rgba(250, 204, 21, 0); }
      25%, 65% { box-shadow: 0 0 0 4px rgba(250, 204, 21, 0.75); }
    }
    .als-highlight.als-hl-pulse {
      animation: sdsHlPulse 1.4s ease-in-out;
    }

    /* NOTION SLASH COMMAND MENU & SAVE STATUS */
    .note-save-status {
      display: inline-flex;
      align-items: center;
      gap: 4px;
      padding: 2px 7px;
      border-radius: 9999px;
      font-family: var(--font-mono);
      font-size: 10px;
      font-weight: 700;
      border: 1px solid var(--border-color);
      background: var(--surface-container-high);
      color: var(--on-surface-variant);
    }
    .note-save-status.dirty {
      border-color: #f59e0b;
      color: #f59e0b;
    }
    .note-save-status.saved {
      border-color: #10b981;
      color: #10b981;
    }
    .note-slash-menu {
      position: absolute;
      left: 20px;
      top: 44px;
      width: 260px;
      max-height: 290px;
      overflow-y: auto;
      background: var(--surface-container-high);
      border: 1.5px solid var(--border-color);
      box-shadow: 4px 4px 0px var(--shadow-color);
      border-radius: 4px;
      padding: 4px;
      z-index: 500;
    }
    .note-slash-item {
      display: flex;
      align-items: center;
      gap: 8px;
      padding: 6px 8px;
      cursor: pointer;
      border-radius: 3px;
      font-size: 11.5px;
      color: var(--on-surface);
    }
    .note-slash-item:hover, .note-slash-item.active {
      background: var(--primary-container);
      color: var(--on-primary-container);
    }
    .note-slash-item-desc {
      font-family: var(--font-mono);
      font-size: 9.5px;
      opacity: 0.75;
    }

    .status-dot {
      width: 8px;
      height: 8px;
      border-radius: 50%;
      background-color: var(--emerald-light);
      display: inline-block;
      flex-shrink: 0;
    }

    .status-dot.pulse {
      animation: pulse-dot 2s cubic-bezier(0.4, 0, 0.6, 1) infinite;
    }

    @keyframes pulse-dot {
      0%, 100% { opacity: 1; transform: scale(1); }
      50% { opacity: 0.5; transform: scale(0.9); }
    }

    /* CENTER NAV TABS */
    .nav-tabs {
      display: flex;
      align-items: center;
      gap: 8px;
    }

    .nav-tab-btn {
      padding: 6px 14px;
      font-family: var(--font-headline);
      font-size: 12px;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.05em;
      border: 2px solid transparent;
      background: transparent;
      color: var(--on-surface-variant);
      cursor: pointer;
      transition: all 0.12s ease;
    }

    .nav-tab-btn:hover {
      color: var(--on-surface);
      background-color: var(--surface-container-high);
    }

    .nav-tab-btn.active {
      background-color: var(--primary-container);
      color: #1a1a1a;
      border: 2px solid var(--border-color);
      box-shadow: 2px 2px 0px var(--shadow-color);
    }

    /* NAV RIGHT ACTIONS */
    .nav-right {
      display: flex;
      align-items: center;
      gap: 10px;
    }

    .nav-action-label {
      display: none;
    }

    .sync-micro-badge {
      display: flex;
      align-items: center;
      gap: 6px;
      font-family: var(--font-mono);
      font-size: 11px;
      color: var(--on-surface-variant);
      font-weight: 600;
      padding: 4px 6px;
    }

    .icon-action-btn {
      width: 36px;
      height: 36px;
      border: 2px solid var(--border-color);
      background-color: var(--surface-container-lowest);
      color: var(--on-surface);
      display: flex;
      align-items: center;
      justify-content: center;
      box-shadow: 2px 2px 0px var(--shadow-color);
      cursor: pointer;
      font-family: var(--font-mono);
      font-size: 15px;
      font-weight: bold;
      transition: all 0.1s ease;
    }

    .icon-action-btn:hover {
      background-color: var(--primary-container);
      color: #1a1a1a;
    }

    .icon-action-btn:active {
      transform: translate(1px, 1px);
      box-shadow: 1px 1px 0px var(--shadow-color);
    }

    /* MAIN CONTAINER */
    main.studio-main {
      margin-top: 64px;
      flex: 1;
      width: 100%;
      max-width: 1240px;
      margin-left: auto;
      margin-right: auto;
      padding: 28px 20px 60px 20px;
    }

    /* PANELS */
    .view-panel {
      display: none;
      animation: fadeIn 0.15s ease-out;
    }

    .view-panel.active {
      display: block;
    }

    @keyframes fadeIn {
      from { opacity: 0; transform: translateY(4px); }
      to { opacity: 1; transform: translateY(0); }
    }

    /* SECTION HEADERS */
    .view-header {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 16px;
      margin-bottom: 24px;
      padding-bottom: 16px;
      border-bottom: 2px solid var(--border-color);
    }

    .view-title {
      font-family: var(--font-headline);
      font-size: 26px;
      font-weight: 800;
      text-transform: uppercase;
      letter-spacing: -0.02em;
      color: var(--on-surface);
    }

    .view-subtitle {
      font-family: var(--font-body);
      font-size: 13px;
      color: var(--on-surface-variant);
      margin-top: 4px;
    }

    /* BAUHAUS BUTTONS */
    .btn-primary {
      padding: 8px 16px;
      border: 2px solid var(--border-color);
      background-color: var(--primary-container);
      color: #1a1a1a;
      font-family: var(--font-headline);
      font-size: 12px;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.05em;
      box-shadow: 3px 3px 0px var(--shadow-color);
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      gap: 6px;
      transition: all 0.1s ease;
    }

    .btn-primary:hover {
      background-color: #1a1a1a;
      color: #ffffff;
      border-color: #1a1a1a;
    }

    .btn-primary:active {
      transform: translate(1px, 1px);
      box-shadow: 2px 2px 0px var(--shadow-color);
    }

    .btn-ghost {
      padding: 6px 12px;
      border: 2px solid var(--border-color);
      background-color: var(--surface-container-lowest);
      color: var(--on-surface);
      font-family: var(--font-headline);
      font-size: 11px;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.05em;
      box-shadow: 2px 2px 0px var(--shadow-color);
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      gap: 6px;
      transition: all 0.1s ease;
    }

    .btn-ghost:hover {
      background-color: var(--surface-container-high);
    }

    /* PROJECTS GRID (Cards Home Vibe) */
    .projects-grid {
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(min(100%, 340px), 1fr));
      gap: 22px;
      margin-top: 20px;
      min-width: 0;
    }

    .project-card {
      border: 2px solid var(--border-color);
      background-color: var(--surface-container-lowest);
      box-shadow: 4px 4px 0px var(--shadow-color);
      padding: 22px;
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      min-height: 250px;
      min-width: 0;
      transition: all 0.15s ease;
    }

    .project-card:hover {
      box-shadow: 6px 6px 0px var(--primary-container);
    }

    .project-card.active-card {
      border: 3px solid var(--border-color);
      box-shadow: 5px 5px 0px var(--primary-container);
    }

    .project-card.is-deleting {
      opacity: 0.45;
      pointer-events: none;
    }

    .card-top-row {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      min-width: 0;
      margin-bottom: 14px;
    }

    .badge-active {
      background-color: var(--primary-container);
      color: #1a1a1a;
      border: 1px solid var(--border-color);
      font-family: var(--font-headline);
      font-size: 10px;
      font-weight: 800;
      text-transform: uppercase;
      padding: 2px 6px;
    }

    .badge-registered {
      background-color: var(--surface-container-high);
      color: var(--on-surface-variant);
      border: 1px solid var(--border-color);
      font-family: var(--font-headline);
      font-size: 10px;
      font-weight: 700;
      text-transform: uppercase;
      padding: 2px 6px;
    }

    .git-branch-tag {
      font-family: var(--font-mono);
      font-size: 11px;
      color: var(--on-surface-variant);
    }

    .project-title {
      font-family: var(--font-headline);
      font-size: 19px;
      font-weight: 700;
      text-transform: uppercase;
      color: var(--on-surface);
      margin-bottom: 4px;
      overflow-wrap: anywhere;
    }

    .project-track {
      font-family: var(--font-mono);
      font-size: 11px;
      font-weight: 600;
      color: var(--tertiary);
      margin-bottom: 16px;
    }

    .progress-bar-container {
      background-color: var(--surface-container-low);
      border: 1px solid var(--border-color);
      height: 9px;
      width: 100%;
      margin: 10px 0 6px 0;
      overflow: hidden;
    }

    .progress-bar-fill {
      background-color: var(--emerald-light);
      height: 100%;
      transition: width 0.3s ease;
    }

    .progress-metric-text {
      font-family: var(--font-mono);
      font-size: 11px;
      font-weight: 700;
      color: var(--on-surface);
      display: flex;
      justify-content: space-between;
    }

    .active-topic-snippet {
      font-family: var(--font-mono);
      font-size: 11px;
      color: var(--on-surface-variant);
      margin-top: 14px;
      padding: 8px 10px;
      background-color: var(--surface-container-low);
      border-left: 3px solid var(--primary-container);
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }

    .card-footer {
      display: flex;
      align-items: center;
      justify-content: space-between;
      margin-top: 20px;
      padding-top: 14px;
      border-top: 1px solid var(--surface-container-high);
    }

    .scaffolding-card {
      border: 2px dashed var(--border-color);
      background-color: var(--surface-container-low);
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      padding: 24px;
      text-align: center;
      cursor: pointer;
      min-height: 250px;
      transition: all 0.15s ease;
    }

    .scaffolding-card:hover {
      border-color: var(--primary-container);
      background-color: var(--surface-container);
    }

    /* CALM UNIFIED CURRICULUM COMMAND BAR */
    .curriculum-toolbar {
      display: flex;
      flex-direction: column;
      gap: 6px;
      margin-bottom: 12px;
    }

    .toolbar-primary-row {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      flex-wrap: wrap;
    }

    .toolbar-actions {
      display: flex;
      align-items: center;
      gap: 8px;
      flex-wrap: wrap;
    }

    .toolbar-select {
      height: 34px;
      padding: 0 10px;
      border: 1px solid var(--border-color);
      background-color: var(--surface-container-lowest);
      color: var(--on-surface);
      font-family: var(--font-headline);
      font-size: 11px;
      font-weight: 700;
      cursor: pointer;
      box-shadow: 1px 1px 0px var(--shadow-color);
      outline: none;
      transition: border-color 0.15s ease;
      border-radius: 2px;
    }

    .toolbar-select:focus {
      border-color: var(--tertiary);
    }

    .search-input-wrapper {
      position: relative;
      display: inline-flex;
      align-items: center;
      flex: 1;
      min-width: 240px;
      max-width: 480px;
    }

    .search-leading-icon {
      position: absolute;
      left: 10px;
      color: var(--on-surface-variant);
      font-size: 16px;
      pointer-events: none;
    }

    .search-input {
      width: 100%;
      height: 34px;
      padding: 0 32px 0 32px;
      border: 1px solid var(--border-color);
      background-color: var(--surface-container-lowest);
      color: var(--on-surface);
      font-family: var(--font-body);
      font-size: 12px;
      box-shadow: 1px 1px 0px var(--shadow-color);
      outline: none;
      transition: all 0.15s ease;
      border-radius: 2px;
    }

    .search-input:focus {
      border-color: var(--tertiary);
      box-shadow: 2px 2px 0px var(--shadow-color);
    }

    .search-hints-row {
      display: flex;
      align-items: center;
      gap: 6px;
      padding: 0 2px;
      font-family: var(--font-mono);
      font-size: 10px;
      color: var(--on-surface-variant);
      flex-wrap: wrap;
    }

    .tag-hint-link {
      background: none;
      border: none;
      padding: 1px 4px;
      font-family: var(--font-mono);
      font-size: 10px;
      font-weight: 600;
      color: var(--on-surface-variant);
      cursor: pointer;
      text-decoration: none;
      transition: color 0.1s ease;
      border-radius: 2px;
    }

    .tag-hint-link:hover {
      color: var(--tertiary);
      text-decoration: underline;
    }

    .search-clear-btn {
      position: absolute;
      right: 8px;
      top: 50%;
      transform: translateY(-50%);
      width: 20px;
      height: 20px;
      background: var(--surface-container-high);
      border: 1px solid var(--border-color);
      border-radius: 50%;
      display: none;
      align-items: center;
      justify-content: center;
      cursor: pointer;
      color: var(--on-surface-variant);
      transition: all 0.1s ease;
      padding: 0;
      z-index: 2;
    }
    .search-clear-btn:hover {
      color: var(--on-surface);
      background: var(--surface-container-highest);
      border-color: var(--tertiary);
    }

    .tier-chevron-icon {
      font-size: 18px;
      color: var(--on-surface-variant);
      transition: transform 0.15s ease;
    }

    .tier-accordion {
      margin-bottom: 16px;
      border: 2px solid var(--border-color);
      background-color: var(--surface-container-lowest);
      box-shadow: 3px 3px 0px var(--shadow-color);
    }

    .tier-header {
      padding: 14px 18px;
      background-color: var(--surface-container);
      display: flex;
      align-items: center;
      justify-content: space-between;
      cursor: pointer;
      border-bottom: 2px solid transparent;
      transition: background-color 0.1s ease;
      gap: 12px;
    }

    .tier-accordion.open .tier-header {
      border-bottom-color: var(--border-color);
    }

    .tier-title {
      font-family: var(--font-headline);
      font-size: 14px;
      font-weight: 800;
      text-transform: uppercase;
      color: var(--on-surface);
      display: flex;
      align-items: center;
      gap: 8px;
    }

    .tier-subtitle {
      font-family: var(--font-body);
      font-size: 11px;
      color: var(--on-surface-variant);
      margin-top: 3px;
      text-transform: none;
      line-height: 1.4;
    }

    .tier-level-badge {
      font-family: var(--font-mono);
      font-size: 9px;
      font-weight: 800;
      text-transform: uppercase;
      padding: 2px 7px;
      border: 1px solid var(--border-color, rgba(0, 0, 0, 0.25));
      letter-spacing: 0.06em;
      border-radius: 2px;
      box-shadow: 1px 1px 0px rgba(0, 0, 0, 0.2);
    }

    .tier-badge {
      font-family: var(--font-mono);
      font-size: 10px;
      font-weight: 700;
      padding: 3px 8px;
      background-color: var(--surface-container-lowest);
      border: 1px solid var(--border-color);
      white-space: nowrap;
    }

    .tier-content {
      display: none;
      padding: 14px;
    }

    .tier-accordion.open .tier-content {
      display: block;
    }

    /* TIER QUICK-JUMP NAVIGATION BAR (SEGMENTED STRIP) */
    .tier-jump-bar {
      display: inline-flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 3px;
      padding: 3px;
      margin-bottom: 14px;
      background-color: var(--surface-container-low);
      border: 1px solid var(--border-color);
      box-shadow: 1px 1px 0px var(--shadow-color);
      border-radius: 2px;
      overflow-x: auto;
      scrollbar-width: none;
    }
    .tier-jump-bar::-webkit-scrollbar { display: none; }

    .tier-jump-btn {
      padding: 4px 10px;
      border: 1px solid transparent;
      background-color: transparent;
      color: var(--on-surface-variant);
      font-family: var(--font-headline);
      font-size: 11px;
      font-weight: 700;
      text-transform: uppercase;
      cursor: pointer;
      white-space: nowrap;
      display: inline-flex;
      align-items: center;
      gap: 5px;
      transition: all 0.1s ease;
      border-radius: 2px;
    }
    .tier-jump-btn:hover {
      color: var(--on-surface);
      background-color: var(--surface-container-high);
    }
    .tier-jump-btn.active {
      background-color: var(--primary-container);
      color: var(--on-primary-container);
      border-color: var(--border-color);
      font-weight: 800;
      box-shadow: 1px 1px 0px var(--shadow-color);
    }
    .tier-jump-btn:active {
      transform: translate(1px, 1px);
      box-shadow: none;
    }

    .tier-level-dot {
      width: 7px;
      height: 7px;
      border-radius: 50%;
      border: 1px solid rgba(0, 0, 0, 0.2);
      display: inline-block;
      flex-shrink: 0;
    }

    .tier-jump-count {
      font-family: var(--font-mono);
      font-size: 9px;
      opacity: 0.85;
      background: rgba(0, 0, 0, 0.1);
      padding: 1px 4px;
      border-radius: 2px;
    }
    html.dark .tier-jump-count {
      background: rgba(255, 255, 255, 0.15);
    }

    /* CLUSTER CARDS WITH STRUCTURED INDEXING */
    .cluster-box {
      border: 2px solid var(--border-color);
      background-color: var(--surface-container-lowest);
      margin-bottom: 14px;
      box-shadow: 2px 2px 0px var(--shadow-color);
    }

    .cluster-header {
      padding: 12px 16px;
      background-color: var(--surface-container-low);
      border-bottom: 1px solid var(--border-color);
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
    }

    .cluster-code-pill {
      font-family: var(--font-mono);
      font-size: 11px;
      font-weight: 800;
      padding: 2px 7px;
      background-color: var(--primary);
      color: #ffffff;
      border: 1px solid var(--border-color);
      letter-spacing: 0.03em;
      flex-shrink: 0;
    }
    html.dark .cluster-code-pill {
      background-color: var(--surface-container-highest);
      color: var(--primary-container);
    }

    .cluster-name {
      font-family: var(--font-headline);
      font-size: 13px;
      font-weight: 700;
      text-transform: uppercase;
      color: var(--on-surface);
      letter-spacing: -0.01em;
    }

    .cluster-meta-right {
      display: flex;
      align-items: center;
      gap: 10px;
      flex-shrink: 0;
    }

    .cluster-progress-micro-bar {
      width: 60px;
      height: 6px;
      border: 1px solid var(--border-color);
      background-color: var(--surface-container-high);
      overflow: hidden;
    }

    .cluster-progress-micro-fill {
      height: 100%;
      background-color: var(--emerald-light);
      transition: width 0.3s ease;
    }

    .cluster-stats-pill {
      font-family: var(--font-mono);
      font-size: 10px;
      font-weight: 700;
      color: var(--on-surface-variant);
      white-space: nowrap;
    }

    /* TOPIC INDEX BADGE & COMPACT GRID */
    .topic-index-badge {
      font-family: var(--font-mono);
      font-size: 10px;
      font-weight: 700;
      padding: 2px 6px;
      background-color: var(--surface-container-high);
      color: var(--on-surface-variant);
      border: 1px solid var(--border-color);
      cursor: pointer;
      user-select: none;
      flex-shrink: 0;
      transition: all 0.1s ease;
    }
    .topic-index-badge:hover {
      background-color: var(--primary-container);
      color: #1a1a1a;
      border-color: #1a1a1a;
    }

    .view-mode-toggle {
      display: inline-flex;
      border: 1px solid var(--border-color);
      background-color: var(--surface-container-lowest);
      box-shadow: 1px 1px 0px var(--shadow-color);
      overflow: hidden;
      height: 34px;
      border-radius: 2px;
    }

    .view-mode-btn {
      padding: 0 10px;
      height: 100%;
      font-family: var(--font-headline);
      font-size: 11px;
      font-weight: 700;
      text-transform: uppercase;
      background: transparent;
      border: none;
      border-right: 1px solid var(--border-color);
      cursor: pointer;
      color: var(--on-surface-variant);
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 4px;
      transition: all 0.1s ease;
    }
    .view-mode-btn:last-child {
      border-right: none;
    }
    .view-mode-btn:hover {
      background-color: var(--surface-container-high);
      color: var(--on-surface);
    }
    .view-mode-btn.active {
      background-color: var(--primary-container);
      color: #1a1a1a;
      font-weight: 800;
    }

    .compact-grid-mode .tier-content {
      display: grid !important;
      grid-template-columns: repeat(auto-fill, minmax(340px, 1fr));
      gap: 14px;
      padding: 14px;
    }
    .compact-grid-mode .cluster-box {
      margin-bottom: 0;
      display: flex;
      flex-direction: column;
    }
    .compact-grid-mode .topic-list-row {
      padding: 8px 12px;
      gap: 8px;
    }
    .compact-grid-mode .topic-title-text {
      font-size: 12px;
    }
    .compact-grid-mode .topic-actions .btn-ghost {
      padding: 2px 6px;
      font-size: 10px;
    }
    .compact-grid-mode .topic-actions .btn-ghost span:last-child {
      display: none;
    }

    .topic-list-row {
      padding: 12px 16px;
      border-bottom: 1px solid var(--surface-container-high);
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      transition: background-color 0.1s ease;
    }

    .topic-list-row:last-child {
      border-bottom: none;
    }

    .topic-list-row:hover {
      background-color: var(--surface-container-low);
    }

    .topic-left {
      display: flex;
      align-items: center;
      gap: 12px;
      min-width: 0;
    }

    .topic-title-text {
      font-family: var(--font-body);
      font-size: 13px;
      font-weight: 600;
      color: var(--on-surface);
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }

    .topic-actions {
      display: flex;
      align-items: center;
      gap: 8px;
      flex-shrink: 0;
    }

    .status-pill {
      font-family: var(--font-mono);
      font-size: 11px;
      font-weight: 700;
      text-transform: uppercase;
      padding: 3px 8px;
      border: 1.5px solid var(--border-color);
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      gap: 5px;
      user-select: none;
      transition: all 0.15s cubic-bezier(0.16, 1, 0.3, 1);
      position: relative;
    }

    .status-pill:hover {
      filter: brightness(1.12);
      box-shadow: 2px 2px 0px var(--shadow-color);
      transform: translateY(-1px);
    }

    .status-caret {
      font-size: 14px;
      opacity: 0.75;
      margin-left: -2px;
      transition: transform 0.15s ease;
    }

    .status-pill:hover .status-caret {
      opacity: 1;
      transform: translateY(1px);
    }

    .status-completed {
      background-color: #ecfdf5;
      color: #065f46;
      border-color: #10b981;
    }
    html.dark .status-completed {
      background-color: #064e3b;
      color: #a7f3d0;
      border-color: #059669;
    }

    .status-active {
      background-color: var(--primary-container);
      color: #1a1a1a;
      border-color: var(--border-color);
    }
    html.dark .status-active {
      background-color: var(--primary-container);
      color: #000000;
      border-color: var(--primary-container);
    }

    .status-unseen {
      background-color: #f1f5f9;
      color: #475569;
      border-color: #cbd5e1;
    }
    html.dark .status-unseen {
      background-color: #1e293b;
      color: #cbd5e1;
      border-color: #475569;
    }

    .status-option-btn {
      width: 100%;
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: 12px 16px;
      background: var(--surface-container-low);
      color: var(--on-surface) !important;
      border: 1.5px solid var(--border-color);
      cursor: pointer;
      text-align: left;
      transition: all 0.15s ease;
      border-radius: 4px;
    }
    .status-option-btn:hover {
      background: var(--surface-container-high);
      color: var(--on-surface) !important;
      box-shadow: 2px 2px 0px var(--shadow-color);
      transform: translateY(-1px);
    }
    .status-option-btn.selected {
      border: 2px solid var(--primary-container) !important;
      background: var(--surface-container);
      color: var(--on-surface) !important;
      box-shadow: 3px 3px 0px var(--shadow-color);
    }

    .status-option-title {
      font-family: var(--font-headline);
      font-weight: 800;
      font-size: 13.5px;
      letter-spacing: 0.04em;
      text-transform: uppercase;
      display: flex;
      align-items: center;
      gap: 8px;
      background: transparent !important;
    }
    .status-option-title.opt-title-verified {
      color: #059669 !important;
      background: transparent !important;
    }
    html.dark .status-option-title.opt-title-verified {
      color: #34d399 !important;
      background: transparent !important;
    }
    .status-option-title.opt-title-active {
      color: #b45309 !important;
      background: transparent !important;
    }
    html.dark .status-option-title.opt-title-active {
      color: var(--primary-container) !important;
      background: transparent !important;
    }
    .status-opt-active-icon {
      color: #b45309;
    }
    html.dark .status-opt-active-icon {
      color: var(--primary-container);
    }
    .status-option-title.opt-title-not-started {
      color: var(--on-surface) !important;
      background: transparent !important;
    }
    html.dark .status-option-title.opt-title-not-started {
      color: #f0f6fc !important;
      background: transparent !important;
    }

    .status-option-desc {
      font-size: 11.5px;
      color: var(--on-surface-variant) !important;
      font-family: var(--font-mono);
      margin-top: 3px;
      line-height: 1.4;
    }
    html.dark .status-option-desc {
      color: #94a3b8 !important;
    }

    .status-selected-pill {
      display: inline-flex;
      align-items: center;
      gap: 4px;
      padding: 3px 8px;
      border-radius: 3px;
      font-family: var(--font-mono);
      font-size: 10px;
      font-weight: 800;
      letter-spacing: 0.05em;
      text-transform: uppercase;
      flex-shrink: 0;
    }

    .status-selected-pill.verified {
      background: rgba(16, 185, 129, 0.18);
      color: #10b981;
      border: 1px solid #10b981;
    }
    html.dark .status-selected-pill.verified {
      background: #064e3b;
      color: #a7f3d0;
      border: 1px solid #059669;
    }

    .status-selected-pill.active {
      background: rgba(255, 204, 0, 0.18);
      color: #b45309;
      border: 1px solid #d97706;
    }
    html.dark .status-selected-pill.active {
      background: rgba(255, 204, 0, 0.2);
      color: var(--primary-container);
      border: 1px solid var(--primary-container);
    }

    .status-selected-pill.not-started {
      background: var(--surface-container-high);
      color: var(--on-surface-variant);
      border: 1px solid var(--border-color);
    }

    /* REVISION FLASHCARD MODE */
    .revision-deck-container {
      max-width: 860px;
      margin: 10px auto;
    }

    .revision-toolbar {
      max-width: 860px;
      margin: 0 auto 16px auto;
      display: flex;
      flex-direction: column;
      gap: 10px;
      padding: 12px 16px;
      background: var(--surface-container-low);
      border: 2px solid var(--border-color);
      box-shadow: 2px 2px 0px var(--shadow-color);
    }

    .revision-search-row {
      display: flex;
      align-items: center;
      gap: 8px;
      width: 100%;
    }

    .revision-search-wrapper {
      flex: 1;
      width: 100%;
      max-width: none;
    }

    .revision-controls-row {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      flex-wrap: wrap;
    }

    .revision-filter-group {
      display: flex;
      align-items: center;
      gap: 6px;
      flex-wrap: wrap;
    }

    .revision-filter-btn {
      padding: 5px 12px;
      font-family: var(--font-mono);
      font-size: 11px;
      font-weight: 700;
      background: var(--surface-container);
      color: var(--on-surface);
      border: 2px solid var(--border-color);
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      gap: 6px;
      transition: all 0.1s ease;
    }

    .revision-filter-btn:hover {
      background: var(--surface-container-high);
    }

    .revision-filter-btn.active {
      background: var(--primary-container);
      color: #000;
      border-color: #000;
      box-shadow: 2px 2px 0px var(--shadow-color);
    }

    .revision-filter-btn .badge {
      padding: 1px 5px;
      font-size: 10px;
      background: rgba(0,0,0,0.15);
      border-radius: 2px;
    }

    .revision-filter-btn.active .badge {
      background: #000;
      color: #ffcc00;
    }

    .revision-view-toggle {
      display: inline-flex;
      border: 2px solid var(--border-color);
    }

    .revision-view-toggle .view-toggle-btn {
      padding: 5px 10px;
      font-family: var(--font-mono);
      font-size: 11px;
      font-weight: 700;
      background: var(--surface-container);
      color: var(--on-surface-variant);
      border: none;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      gap: 4px;
    }

    .revision-view-toggle .view-toggle-btn.active {
      background: var(--on-surface);
      color: var(--surface);
    }

    .flashcard {
      border: 3px solid var(--border-color);
      background-color: var(--surface-container-lowest);
      box-shadow: 8px 8px 0px var(--shadow-color);
      padding: 18px 24px;
      min-height: 360px;
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      position: relative;
    }

    .flashcard-header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      margin-bottom: 10px;
      padding-bottom: 8px;
      border-bottom: 2px solid var(--border-color);
      flex-wrap: wrap;
      gap: 8px;
    }

    .flashcard-challenge-pill {
      display: inline-flex;
      align-items: center;
      gap: 5px;
      padding: 3px 8px;
      font-family: var(--font-mono);
      font-size: 10px;
      font-weight: 800;
      background: #00f0ff;
      color: #000;
      border: 2px solid #000;
      letter-spacing: 0.5px;
      text-transform: uppercase;
      box-shadow: 2px 2px 0px #000;
    }

    .flashcard-prompt-text {
      font-family: var(--font-headline);
      font-size: 18px;
      font-weight: 700;
      line-height: 1.35;
      color: var(--on-surface);
      margin: 8px 0 6px 0;
    }

    .flashcard-trap-box {
      background: var(--surface-container-low);
      border: 2px dashed var(--border-color);
      padding: 6px 10px;
      margin: 6px 0 8px 0;
      font-size: 11.5px;
      line-height: 1.4;
    }

    .flashcard-revealed-grid {
      display: grid;
      grid-template-columns: 1fr;
      gap: 8px;
      margin-top: 8px;
    }

    @media (min-width: 768px) {
      .flashcard-revealed-grid {
        grid-template-columns: 1fr 1fr;
      }
    }

    .defense-card-section {
      background: var(--surface-container-low);
      padding: 8px 12px;
      border: 2px solid var(--border-color);
      display: flex;
      flex-direction: column;
      gap: 3px;
    }

    .defense-card-section.invariant-sec {
      border-left: 5px solid #10b981;
    }

    .defense-card-section.failure-sec {
      border-left: 5px solid #ef4444;
    }

    .defense-card-section.formula-sec {
      border-left: 5px solid #3b82f6;
    }

    .defense-card-section.rule-sec {
      border-left: 5px solid #f59e0b;
    }

    .defense-section-label {
      font-family: var(--font-mono);
      font-size: 10px;
      font-weight: 800;
      text-transform: uppercase;
      letter-spacing: 0.5px;
      display: flex;
      align-items: center;
      gap: 4px;
    }

    .defense-section-body {
      font-family: var(--font-body);
      font-size: 12px;
      line-height: 1.45;
      color: var(--on-surface);
    }

    .defense-section-body.mono {
      font-family: var(--font-mono);
      font-size: 11px;
      background: var(--surface-container-high);
      padding: 4px 6px;
      border-radius: 2px;
      word-break: break-word;
    }

    .flashcard-ratings {
      display: flex;
      align-items: center;
      gap: 8px;
      margin-top: 10px;
      flex-wrap: wrap;
    }

    .flashcard-nav-controls {
      display: flex;
      align-items: center;
      justify-content: space-between;
      margin-top: 10px;
      padding-top: 8px;
      border-top: 2px solid var(--border-color);
      gap: 8px;
      flex-wrap: wrap;
    }

    /* REVISION GRID VIEW */
    .revision-grid-container {
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(360px, 1fr));
      gap: 16px;
      margin-top: 10px;
    }

    .revision-grid-card {
      background: var(--surface-container-lowest);
      border: 2px solid var(--border-color);
      box-shadow: 4px 4px 0px var(--shadow-color);
      padding: 18px;
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      gap: 12px;
      transition: transform 0.1s ease;
    }

    .revision-grid-card:hover {
      transform: translateY(-2px);
    }

    /* SHARED WORKBENCH DIALOG MODAL BOX (LESSONS & STUDY NOTES) */
    .modal-box.workbench-modal-box,
    .modal-box.note-dialog-box,
    .modal-box.lesson-dialog-box {
      width: 94% !important;
      max-width: 1040px !important;
      height: 86vh !important;
      max-height: 86vh !important;
      background-color: var(--surface-container-lowest);
      border: 3px solid var(--border-color);
      box-shadow: 6px 6px 0px var(--shadow-color);
      display: flex;
      flex-direction: column;
      padding: 20px 24px;
      position: relative;
      transition: all 0.2s cubic-bezier(0.16, 1, 0.3, 1);
    }

    .note-dialog-header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding-bottom: 14px;
      border-bottom: 2px solid var(--border-color);
      gap: 16px;
      flex-shrink: 0;
    }

    .note-modal-subtitle-row {
      display: flex;
      align-items: center;
      gap: 8px;
      flex-wrap: wrap;
      margin-top: 4px;
    }

    .note-path-badge {
      display: inline-flex;
      align-items: center;
      gap: 5px;
      font-family: var(--font-mono);
      font-size: 11px;
      color: var(--on-surface-variant);
      background: var(--surface-container-high);
      padding: 3px 8px;
      border: 1px solid var(--border-color);
      max-width: 480px;
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
      word-break: keep-all;
    }

    #note-path-text {
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
      display: inline-block;
      max-width: 420px;
    }

    .note-stats-badge {
      display: inline-flex;
      align-items: center;
      gap: 4px;
      font-family: var(--font-mono);
      font-size: 11px;
      color: var(--on-surface-variant);
      background: var(--surface-container-high);
      padding: 3px 8px;
      border: 1px solid var(--border-color);
      white-space: nowrap;
    }

    /* NOTION-STYLE NOTE EDITOR WORKBENCH */
    .note-editor-toolbar {
      display: flex;
      align-items: center;
      gap: 4px;
      padding: 6px 10px;
      background: var(--surface-container-high);
      border: 1.5px solid var(--border-color);
      border-bottom: none;
      flex-wrap: wrap;
    }

    .notion-tool-btn {
      display: inline-flex;
      align-items: center;
      justify-content: center;
      height: 28px;
      min-width: 28px;
      padding: 0 6px;
      background: transparent;
      border: 1px solid transparent;
      color: var(--on-surface-variant);
      cursor: pointer;
      border-radius: 3px;
      font-family: var(--font-headline);
      font-size: 11px;
      font-weight: 700;
      transition: all 0.12s ease;
    }

    .notion-tool-btn:hover {
      background: var(--surface-container-highest);
      color: var(--on-surface);
      border-color: var(--border-color);
    }

    .toolbar-divider {
      width: 1px;
      height: 18px;
      background: var(--border-color);
      margin: 0 4px;
    }

    /* UNIVERSAL SDS HIGHLIGHT SYSTEM (W3C TextQuote Seamless Rendering) */
    .als-highlight {
      border-radius: 0;
      padding: 1px 0;
      margin: 0;
      cursor: text;
      position: relative;
      transition: filter 0.12s ease;
      font-weight: 500;
      box-decoration-break: clone;
      -webkit-box-decoration-break: clone;
    }
    .als-highlight.als-hl-head {
      border-top-left-radius: 3px;
      border-bottom-left-radius: 3px;
      padding-left: 2px;
    }
    .als-highlight.als-hl-tail {
      border-top-right-radius: 3px;
      border-bottom-right-radius: 3px;
      padding-right: 2px;
    }
    .als-highlight.is-hovered {
      filter: brightness(0.92);
    }
    html.dark .als-highlight.is-hovered,
    .dark .als-highlight.is-hovered {
      filter: brightness(1.22);
    }
    .als-hl-del-btn {
      display: none;
      position: absolute;
      top: -9px;
      right: -8px;
      background: #dc2626;
      color: #ffffff;
      font-family: ui-monospace, SFMono-Regular, monospace;
      font-size: 10px;
      font-weight: 800;
      line-height: 12px;
      width: 14px;
      height: 14px;
      border-radius: 50%;
      border: 1.5px solid #ffffff;
      padding: 0;
      cursor: pointer;
      z-index: 60;
      box-shadow: 0 1px 4px rgba(0,0,0,0.5);
      user-select: none;
      pointer-events: auto;
    }
    .als-highlight.is-hovered .als-hl-del-btn,
    .als-hl-tail:hover .als-hl-del-btn {
      display: inline-flex;
      align-items: center;
      justify-content: center;
    }
    .als-hl-yellow {
      background-color: #fef08a !important;
      color: #1a1a1a !important;
      border-bottom: 2px solid #eab308;
    }
    html.dark .als-hl-yellow, .dark .als-hl-yellow {
      background-color: rgba(250, 204, 21, 0.35) !important;
      color: #fef08a !important;
      border-bottom: 2px solid #facc15;
    }
    .als-hl-emerald {
      background-color: #a7f3d0 !important;
      color: #064e3b !important;
      border-bottom: 2px solid #10b981;
    }
    html.dark .als-hl-emerald, .dark .als-hl-emerald {
      background-color: rgba(16, 185, 129, 0.3) !important;
      color: #6ee7b7 !important;
      border-bottom: 2px solid #10b981;
    }
    .als-hl-cyan {
      background-color: #bae6fd !important;
      color: #0369a1 !important;
      border-bottom: 2px solid #0284c7;
    }
    html.dark .als-hl-cyan, .dark .als-hl-cyan {
      background-color: rgba(56, 189, 248, 0.3) !important;
      color: #7dd3fc !important;
      border-bottom: 2px solid #38bdf8;
    }

    .highlighter-controls-group {
      display: inline-flex;
      align-items: center;
      gap: 5px;
      padding: 2px 6px;
      background: var(--surface-container-high);
      border: 1px solid var(--border-color);
      border-radius: 3px;
      box-shadow: 1px 1px 0px var(--shadow-color);
    }
    .hl-swatch-btn {
      width: 18px;
      height: 18px;
      border-radius: 50%;
      border: 1.5px solid var(--border-color);
      cursor: pointer;
      padding: 0;
      transition: transform 0.1s ease;
      flex-shrink: 0;
    }
    .hl-swatch-btn:hover {
      transform: scale(1.18);
    }
    .hl-swatch-btn:active {
      transform: scale(0.9);
    }
    .hl-swatch-btn.yellow { background: #facc15; }
    .hl-swatch-btn.emerald { background: #10b981; }
    .hl-swatch-btn.cyan { background: #00e5ff; }

    .note-workbench-layout {
      flex: 1;
      min-height: 0;
      display: flex;
      border: 1.5px solid var(--border-color);
      background: var(--surface);
      position: relative;
      overflow: hidden;
    }

    .notion-tool-btn:disabled {
      opacity: 0.35;
      cursor: not-allowed;
    }

    .note-rich-editor {
      flex: 1;
      height: 100%;
      overflow-y: auto;
      padding: 24px 32px;
      background: var(--surface);
      color: var(--on-surface);
      outline: none;
      box-sizing: border-box;
      cursor: text;
    }

    .note-rich-editor:empty::before {
      content: attr(data-placeholder);
      color: var(--on-surface-variant);
      opacity: 0.65;
      font-family: var(--font-mono);
      font-size: 13px;
      pointer-events: none;
    }

    .note-rich-editor p:empty::before {
      content: ' ';
      white-space: pre;
    }

    .note-view-pane {
      flex: 1;
      height: 100%;
      overflow-y: auto;
      padding: 24px 32px;
      background: var(--surface);
      box-sizing: border-box;
    }

    /* MERMAID & RICH CODE BLOCKS */
    .mermaid-diagram-box {
      margin: 16px 0;
      border: 1.5px solid var(--border-color);
      border-radius: 6px;
      background: var(--surface-container-lowest);
      overflow: hidden;
    }
    .mermaid-render-target {
      padding: 16px;
      display: flex;
      justify-content: center;
      align-items: center;
      overflow-x: auto;
      min-height: 72px;
      background: var(--surface-container-lowest);
    }
    .mermaid-render-target svg {
      max-width: 100%;
      height: auto;
    }
    .mermaid-src-editor {
      width: 100%;
      min-height: 92px;
      padding: 10px 14px;
      border: none;
      border-top: 1px dashed var(--border-color);
      background: var(--surface-container);
      color: var(--on-surface);
      font-family: var(--font-mono);
      font-size: 12px;
      line-height: 1.5;
      resize: vertical;
      outline: none;
      box-sizing: border-box;
    }
    .code-lang-select {
      background: var(--surface-container);
      color: var(--on-surface);
      border: 1px solid var(--border-color);
      border-radius: 3px;
      font-family: var(--font-mono);
      font-size: 10px;
      padding: 1px 6px;
      outline: none;
    }

    /* NOTION TABLE & UNIVERSAL MARKDOWN RENDERING */
    .table-responsive-wrapper {
      width: 100%;
      overflow-x: auto;
      margin: 18px 0;
      border: 2px solid var(--border-color);
      box-shadow: 3px 3px 0px var(--shadow-color);
      background: var(--surface-container-lowest);
      -webkit-overflow-scrolling: touch;
      box-sizing: border-box;
    }

    .notion-table {
      width: 100%;
      border-collapse: collapse;
      border: 1px solid var(--border-color);
      font-size: 13px;
      text-align: left;
      min-width: 520px;
    }

    .notion-table th {
      background-color: var(--surface-container-high);
      font-family: var(--font-headline);
      font-weight: 700;
      font-size: 11px;
      text-transform: uppercase;
      letter-spacing: 0.05em;
      padding: 10px 14px;
      border: 1px solid var(--border-color);
      border-bottom: 2px solid var(--border-color);
      color: var(--on-surface);
      white-space: nowrap;
    }

    .notion-table td {
      padding: 10px 14px;
      border: 1px solid var(--border-color);
      color: var(--on-surface);
      line-height: 1.6;
      vertical-align: top;
    }

    .notion-table tbody tr:nth-child(even) td {
      background-color: var(--surface-container-low);
    }

    .notion-table tbody tr:hover td {
      background-color: var(--surface-container);
    }

    .notion-task-list {
      list-style: none;
      padding-left: 0;
      margin: 14px 0;
    }

    .notion-task-item {
      display: flex;
      align-items: flex-start;
      gap: 10px;
      padding: 4px 0;
      font-size: 13px;
      line-height: 1.5;
    }

    .notion-task-item.checked span {
      text-decoration: line-through;
      opacity: 0.6;
    }

    .notion-checkbox {
      appearance: none;
      width: 16px;
      height: 16px;
      border: 1.5px solid var(--border-color);
      border-radius: 3px;
      background: var(--surface-container);
      cursor: pointer;
      margin-top: 2px;
      display: inline-grid;
      place-content: center;
      flex-shrink: 0;
    }

    .notion-checkbox:checked {
      background: var(--primary-container);
      border-color: var(--border-color);
    }

    .notion-checkbox:checked::before {
      content: "";
      width: 8px;
      height: 8px;
      clip-path: polygon(14% 44%, 0 65%, 50% 100%, 100% 16%, 80% 0%, 43% 62%);
      background-color: #1a1a1a;
    }

    .notion-inline-code {
      font-family: var(--font-mono);
      font-size: 12px;
      background: var(--surface-container-high);
      color: var(--primary-container);
      padding: 2px 6px;
      border-radius: 3px;
      border: 1px solid var(--border-color);
    }

    html:not(.dark) .notion-inline-code {
      color: #7c2d12;
      font-weight: 600;
    }

    .notion-quote {
      border-left: 4px solid var(--primary-container);
      background-color: var(--surface-container-low);
      padding: 12px 18px;
      margin: 18px 0;
      font-size: 13px;
      line-height: 1.65;
    }

    .notion-hr {
      border: none;
      border-top: 2px solid var(--border-color);
      margin: 28px 0;
    }

    .notion-link {
      color: var(--tertiary);
      text-decoration: underline;
      text-underline-offset: 3px;
    }

    .notion-h1 {
      font-family: var(--font-headline);
      font-size: 24px;
      font-weight: 800;
      text-transform: uppercase;
      margin: 24px 0 14px 0;
      padding-bottom: 8px;
      border-bottom: 3px solid var(--primary-container);
      color: var(--on-surface);
    }

    .notion-h2 {
      font-family: var(--font-headline);
      font-size: 18px;
      font-weight: 700;
      text-transform: uppercase;
      margin: 26px 0 12px 0;
      padding-bottom: 6px;
      border-bottom: 2px solid var(--border-color);
      color: var(--on-surface);
    }

    .notion-h3 {
      font-family: var(--font-headline);
      font-size: 15px;
      font-weight: 700;
      text-transform: uppercase;
      margin: 20px 0 10px 0;
      color: var(--on-surface);
    }

    .notion-p {
      margin: 12px 0;
      font-size: 13.5px;
      line-height: 1.75;
      color: var(--on-surface);
    }

    .notion-bullet-list,
    .notion-ordered-list {
      margin: 12px 0;
      padding-left: 24px;
      line-height: 1.7;
      font-size: 13.5px;
    }

    .code-block-container {
      border: 2px solid var(--border-color);
      background-color: #0d1117;
      color: #c9d1d9;
      margin: 20px 0;
      box-shadow: 3px 3px 0px var(--shadow-color);
      overflow: hidden;
    }

    .code-block-header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: 8px 14px;
      background-color: #161b22;
      border-bottom: 1px solid #30363d;
      font-family: var(--font-headline);
      font-size: 11px;
      font-weight: 700;
      color: var(--primary-container);
      text-transform: uppercase;
      letter-spacing: 0.05em;
    }

    .code-copy-btn {
      background: transparent;
      border: 1px solid #30363d;
      color: #8b949e;
      cursor: pointer;
      padding: 3px 6px;
      border-radius: 3px;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      transition: all 0.15s ease;
    }

    .code-copy-btn:hover {
      color: #fff;
      background: #30363d;
    }

    .code-block-container pre {
      padding: 16px;
      margin: 0;
      overflow-x: auto;
      font-family: var(--font-mono);
      font-size: 12px;
      line-height: 1.55;
      background: transparent;
      border: none;
      box-shadow: none;
      color: #e6edf3;
    }

    /* LESSON & SIMULATOR DIALOG (MATCHES NOTES MODAL WITH FULLSCREEN SUPPORT) */
    .lesson-dialog-box {
      width: 94%;
      max-width: 1040px;
      height: 86vh;
      max-height: 86vh;
      background-color: var(--surface-container-lowest);
      border: 3px solid var(--border-color);
      box-shadow: 6px 6px 0px var(--shadow-color);
      display: flex;
      flex-direction: column;
      padding: 20px 24px;
      position: relative;
      transition: all 0.2s cubic-bezier(0.16, 1, 0.3, 1);
    }

    .lesson-dialog-box.is-fullscreen {
      position: fixed !important;
      inset: 0 !important;
      width: 100vw !important;
      max-width: 100vw !important;
      height: 100vh !important;
      max-height: 100vh !important;
      margin: 0 !important;
      border: none !important;
      box-shadow: none !important;
      padding: 16px 24px !important;
      z-index: 1002;
      background-color: var(--surface);
    }

    .lesson-dialog-header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding-bottom: 14px;
      border-bottom: 2px solid var(--border-color);
      gap: 16px;
      flex-shrink: 0;
    }

    .lesson-dialog-body {
      flex: 1;
      min-height: 0;
      display: flex;
      flex-direction: column;
      position: relative;
      margin-top: 14px;
      border: 2px solid var(--border-color);
      background-color: var(--surface);
      overflow: hidden;
    }

    .lesson-iframe {
      width: 100%;
      height: 100%;
      border: none;
      background-color: var(--surface-container-low);
      flex: 1;
    }

    .format-pill-group {
      display: inline-flex;
      border: 2px solid var(--border-color);
      background-color: var(--surface-container-low);
      padding: 2px;
      gap: 2px;
    }

    .format-pill-btn {
      display: inline-flex;
      align-items: center;
      gap: 5px;
      padding: 4px 10px;
      font-family: var(--font-headline);
      font-size: 11px;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.04em;
      border: none;
      background: transparent;
      color: var(--on-surface-variant);
      cursor: pointer;
      transition: all 0.15s ease;
    }

    .format-pill-btn:hover {
      color: var(--on-surface);
      background-color: var(--surface-container-high);
    }

    .format-pill-btn.active {
      background-color: var(--primary-container);
      color: var(--on-primary-container);
      box-shadow: 1px 1px 0px var(--shadow-color);
    }

    /* ARTIFACT-GRADE STYLED MARKDOWN */
    .lesson-artifact-view {
      flex: 1;
      width: 100%;
      height: 100%;
      overflow-y: auto;
      padding: 32px 40px;
      max-width: 900px;
      margin: 0 auto;
      box-sizing: border-box;
      line-height: 1.75;
    }

    .lesson-artifact-view h1 {
      font-family: var(--font-headline);
      font-size: 26px;
      font-weight: 800;
      text-transform: uppercase;
      letter-spacing: -0.01em;
      margin: 0 0 16px 0;
      padding-bottom: 10px;
      border-bottom: 3px solid var(--primary-container);
      color: var(--on-surface);
    }

    .lesson-artifact-view h2 {
      font-family: var(--font-headline);
      font-size: 19px;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.02em;
      margin: 32px 0 12px 0;
      padding-bottom: 6px;
      border-bottom: 2px solid var(--border-color);
      color: var(--on-surface);
    }

    .lesson-artifact-view h3 {
      font-family: var(--font-headline);
      font-size: 15px;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.03em;
      margin: 24px 0 10px 0;
      color: var(--on-surface);
    }

    .lesson-artifact-view p {
      margin: 14px 0;
      font-size: 14px;
      line-height: 1.8;
      color: var(--on-surface);
    }

    .lesson-artifact-view hr {
      border: none;
      border-top: 2px solid var(--border-color);
      margin: 28px 0;
    }

    .lesson-artifact-view blockquote {
      border-left: 4px solid var(--primary-container);
      background-color: var(--surface-container-low);
      padding: 12px 18px;
      margin: 18px 0;
      font-size: 13px;
      line-height: 1.65;
    }

    .lesson-artifact-view .lead-meta {
      border: 2px solid var(--border-color);
      background-color: var(--surface-container-low);
      border-left: 5px solid var(--primary-container);
      box-shadow: 2px 2px 0px var(--shadow-color);
      padding: 12px 16px;
      margin: 16px 0 24px 0;
      font-family: var(--font-mono);
      font-size: 12px;
      line-height: 1.6;
    }

    .lesson-artifact-view .callout-alert {
      border: 2px solid var(--border-color);
      padding: 14px 18px;
      margin: 20px 0;
      box-shadow: 3px 3px 0px var(--shadow-color);
    }

    .lesson-artifact-view .callout-alert.alert-important {
      border-left: 5px solid var(--secondary);
      background-color: rgba(220, 38, 38, 0.06);
    }

    .lesson-artifact-view .callout-alert.alert-note {
      border-left: 5px solid var(--tertiary);
      background-color: rgba(0, 85, 255, 0.06);
    }

    .lesson-artifact-view .callout-alert.alert-tip,
    .lesson-artifact-view .callout-alert.alert-invariant {
      border-left: 5px solid var(--emerald);
      background-color: rgba(5, 150, 105, 0.06);
    }

    .lesson-artifact-view .callout-alert.alert-warning {
      border-left: 5px solid #f59e0b;
      background-color: rgba(245, 158, 11, 0.06);
    }

    .lesson-artifact-view .callout-header {
      display: flex;
      align-items: center;
      gap: 6px;
      font-family: var(--font-headline);
      font-size: 12px;
      font-weight: 800;
      text-transform: uppercase;
      letter-spacing: 0.06em;
      margin-bottom: 8px;
    }

    .lesson-artifact-view .diagram-box {
      border: 2px solid var(--border-color);
      background-color: #0d1117;
      color: #c9d1d9;
      margin: 20px 0;
      box-shadow: 3px 3px 0px var(--shadow-color);
      overflow: hidden;
    }

    .lesson-artifact-view .diagram-header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: 8px 14px;
      background-color: #161b22;
      border-bottom: 1px solid #30363d;
      font-family: var(--font-headline);
      font-size: 11px;
      font-weight: 700;
      color: #ffcc00;
      text-transform: uppercase;
      letter-spacing: 0.05em;
    }

    .lesson-artifact-view .diagram-box pre {
      padding: 16px;
      margin: 0;
      overflow-x: auto;
      font-family: var(--font-mono);
      font-size: 12px;
      line-height: 1.55;
      background: transparent;
      border: none;
      box-shadow: none;
      color: #e6edf3;
    }

    .lesson-artifact-view table {
      width: 100%;
      border-collapse: collapse;
      margin: 24px 0;
      border: 2px solid var(--border-color);
      box-shadow: 3px 3px 0px var(--shadow-color);
      font-size: 13px;
    }

    .lesson-artifact-view th {
      background-color: var(--surface-container-high);
      font-family: var(--font-headline);
      font-weight: 700;
      text-transform: uppercase;
      font-size: 11px;
      letter-spacing: 0.05em;
      padding: 10px 14px;
      border: 1px solid var(--border-color);
      color: var(--on-surface);
      text-align: left;
    }

    .lesson-artifact-view td {
      padding: 10px 14px;
      border: 1px solid var(--border-color);
      line-height: 1.55;
    }

    .lesson-artifact-view tr:nth-child(even) td {
      background-color: var(--surface-container-low);
    }

    /* TACTILE BAUHAUS TOAST */
    #studio-toast {
      position: fixed;
      bottom: 24px;
      right: 24px;
      z-index: 9999;
      display: none;
      padding: 10px 18px;
      border: 2px solid var(--border-color);
      background-color: var(--primary-container);
      color: #1a1a1a;
      font-family: var(--font-headline);
      font-size: 12px;
      font-weight: 800;
      text-transform: uppercase;
      box-shadow: 4px 4px 0px var(--shadow-color);
      pointer-events: none;
      transition: opacity 0.2s ease;
    }

    /* MODALS GENERIC WITH TACTILE SCALE TRANSITION */
    .modal-overlay {
      position: fixed;
      inset: 0;
      z-index: 900;
      background-color: rgba(0, 0, 0, 0.72);
      backdrop-filter: blur(2px);
      -webkit-backdrop-filter: blur(2px);
      display: none;
      align-items: center;
      justify-content: center;
      overflow-y: auto;
      padding: 20px;
      opacity: 0;
      transition: opacity 0.15s cubic-bezier(0.16, 1, 0.3, 1);
    }

    .modal-overlay.active {
      display: flex;
      opacity: 1;
    }

    .modal-box {
      width: 100%;
      max-width: 640px;
      background-color: var(--surface-container-lowest);
      border: 3px solid var(--border-color);
      box-shadow: 6px 6px 0px var(--shadow-color);
      padding: 26px;
      position: relative;
      transform: scale(0.97) translateY(6px);
      transition: transform 0.18s cubic-bezier(0.16, 1, 0.3, 1);
    }

    .modal-box:not(.workbench-modal-box):not(.note-dialog-box):not(.lesson-dialog-box) {
      max-height: calc(100vh - 40px);
      max-height: calc(100dvh - 40px);
      overflow-y: auto;
    }

    .modal-overlay.active .modal-box {
      transform: scale(1) translateY(0);
    }

    /* TACTILE PHYSICAL BUTTON PRESS (NEO-BRUTALIST ACTION) */
    .btn-primary:active,
    .btn-ghost:active,
    .format-pill-btn:active,
    .filter-pill:active,
    .icon-action-btn:active,
    .focus-action-btn:active {
      transform: translate(2px, 2px) !important;
      box-shadow: 1px 1px 0px var(--shadow-color) !important;
    }

    /* KEYBOARD SHORTCUTS HUD */
    kbd {
      font-family: var(--font-mono);
      font-size: 11px;
      font-weight: 700;
      background-color: var(--surface-container-high);
      color: var(--on-surface);
      border: 2px solid var(--border-color);
      box-shadow: 2px 2px 0px var(--shadow-color);
      padding: 2px 7px;
      display: inline-block;
      user-select: none;
    }
    .shortcut-group {
      border: 1px solid var(--border-color);
      background-color: var(--surface-container-low);
      padding: 10px 14px;
      margin-bottom: 8px;
    }
    .shortcut-group:last-child {
      margin-bottom: 0;
    }
    .shortcut-group-title {
      font-family: var(--font-headline);
      font-size: 10px;
      font-weight: 800;
      letter-spacing: 0.08em;
      color: var(--primary-container);
      margin-bottom: 8px;
    }
    html:not(.dark) .shortcut-group-title {
      color: #996500;
    }
    .shortcut-row {
      display: flex;
      align-items: center;
      justify-content: space-between;
      font-size: 12px;
      font-family: var(--font-body);
      color: var(--on-surface);
      padding: 4px 0;
      border-bottom: 1px solid rgba(128, 128, 128, 0.15);
    }
    .shortcut-row:last-child {
      border-bottom: none;
    }

    /* FORWARD-ASSISTED ARCHITECTURAL FOCUS STRIP (CALM & COMPACT) */
    .focus-strip {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      padding: 5px 12px;
      background-color: var(--surface-container-low);
      border: 1px solid var(--border-color);
      border-left: 4px solid var(--primary-container);
      box-shadow: 1px 1px 0px var(--shadow-color);
      margin-bottom: 12px;
      flex-wrap: wrap;
      transition: all 0.15s ease;
      border-radius: 2px;
    }
    .focus-strip-left {
      display: flex;
      align-items: center;
      gap: 8px;
      min-width: 0;
      flex: 1;
    }
    .focus-strip-label {
      font-family: var(--font-mono);
      font-size: 10px;
      font-weight: 800;
      letter-spacing: 0.05em;
      color: var(--primary-container);
      white-space: nowrap;
    }
    html:not(.dark) .focus-strip-label {
      color: #92400e;
    }
    .focus-strip-title {
      font-family: var(--font-body);
      font-size: 12px;
      font-weight: 700;
      color: var(--on-surface);
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }
    .focus-strip-tag {
      font-family: var(--font-mono);
      font-size: 10px;
      padding: 1px 5px;
      background: var(--surface-container-high);
      border: 1px solid var(--border-color);
      color: var(--on-surface-variant);
      white-space: nowrap;
    }
    .focus-strip-actions {
      display: flex;
      align-items: center;
      gap: 6px;
      flex-shrink: 0;
    }
    .focus-action-btn {
      display: inline-flex;
      align-items: center;
      gap: 4px;
      padding: 3px 8px;
      height: 26px;
      font-family: var(--font-headline);
      font-size: 11px;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.03em;
      border: 1px solid var(--border-color);
      box-shadow: 1px 1px 0px var(--shadow-color);
      cursor: pointer;
      transition: all 0.1s ease;
      border-radius: 2px;
    }
    .focus-action-btn.primary {
      background-color: var(--primary-container);
      color: #1a1a1a;
    }
    .focus-action-btn.primary:hover {
      filter: brightness(1.08);
    }
    .focus-action-btn.ghost {
      background-color: var(--surface-container-lowest);
      color: var(--on-surface);
      font-family: var(--font-mono);
      font-size: 10px;
    }
    .focus-action-btn.ghost:hover {
      background-color: var(--surface-container-high);
    }

    /* SEARCH MATCH COUNTER & QUICK TAGS */
    .search-count-badge {
      font-family: var(--font-mono);
      font-size: 11px;
      font-weight: 700;
      color: var(--on-surface-variant);
      padding: 4px 8px;
      background: var(--surface-container-high);
      border: 1px solid var(--border-color);
      white-space: nowrap;
    }
    .quick-tags-row {
      display: flex;
      align-items: center;
      gap: 6px;
      margin-top: 10px;
      width: 100%;
      flex-wrap: wrap;
    }
    .quick-tag-chip {
      font-family: var(--font-mono);
      font-size: 10px;
      font-weight: 600;
      padding: 2px 7px;
      border: 1px solid var(--border-color);
      background-color: var(--surface-container-lowest);
      color: var(--on-surface-variant);
      cursor: pointer;
      transition: all 0.1s ease;
    }
    .quick-tag-chip:hover {
      background-color: var(--primary-container);
      color: #1a1a1a;
      border-color: var(--border-color);
      box-shadow: 1px 1px 0px var(--shadow-color);
    }
    .empty-search-box {
      border: 2px dashed var(--border-color);
      background-color: var(--surface-container-low);
      padding: 40px 24px;
      text-align: center;
      margin: 20px 0;
      box-shadow: 3px 3px 0px var(--shadow-color);
    }

    /* ACTIVE FOCUS TOPIC ROW PULSE */
    .topic-list-row.active-focus-row {
      border-left: 4px solid var(--primary-container);
      background-color: var(--surface-container);
    }
    .active-focus-pill {
      font-family: var(--font-mono);
      font-size: 9px;
      font-weight: 800;
      background-color: var(--primary-container);
      color: #1a1a1a;
      padding: 1px 6px;
      display: inline-flex;
      align-items: center;
      gap: 4px;
      margin-left: 6px;
      letter-spacing: 0.05em;
    }

    /* REVISION PROGRESS BAR & ANIMATIONS */
    .revision-progress-bar {
      height: 4px;
      width: 100%;
      background-color: var(--surface-container-high);
      border: 1px solid var(--border-color);
      margin-top: 10px;
      overflow: hidden;
    }
    .revision-progress-fill {
      height: 100%;
      background-color: var(--primary-container);
      transition: width 0.25s ease;
    }
    .flashcard-revealed-box {
      animation: flashcard-reveal-in 0.22s cubic-bezier(0.16, 1, 0.3, 1) forwards;
    }
    @keyframes flashcard-reveal-in {
      from { opacity: 0; transform: translateY(8px); }
      to { opacity: 1; transform: translateY(0); }
    }

    .modal-header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      margin-bottom: 20px;
      padding-bottom: 12px;
      border-bottom: 2px solid var(--border-color);
    }

    .modal-close-btn {
      background: transparent;
      border: none;
      font-size: 18px;
      font-weight: bold;
      cursor: pointer;
      color: var(--on-surface);
    }

    .form-group {
      margin-bottom: 16px;
    }

    .form-label {
      display: block;
      font-family: var(--font-headline);
      font-size: 11px;
      font-weight: 700;
      text-transform: uppercase;
      margin-bottom: 6px;
      color: var(--on-surface);
    }

    .form-input {
      width: 100%;
      padding: 8px 12px;
      border: 2px solid var(--border-color);
      background-color: var(--surface-container-low);
      color: var(--on-surface);
      font-family: var(--font-body);
      font-size: 13px;
      outline: none;
    }

    select.form-input {
      padding-right: 28px;
      text-overflow: ellipsis;
    }

    .form-input:focus {
      border-color: var(--primary-container);
    }

    /* RESPONSIVE BREAKPOINTS */
    @media (max-width: 1280px) {
      .brand-title { display: none; }
      .nav-project-dropdown { min-width: 150px; max-width: 210px; }
      .version-tag-pill { display: none !important; }
    }
    @media (max-width: 850px) {
      .active-project-pill, .nav-project-dropdown, .version-tag-pill, .sync-micro-badge { display: none !important; }
      .studio-header, header.studio-navbar { padding: 0 10px; gap: 8px; }
      .brand-title { display: none; }
      .nav-tabs {
        overflow-x: auto;
        flex: 1;
        min-width: 0;
        gap: 4px;
        white-space: nowrap;
        -webkit-overflow-scrolling: touch;
        scrollbar-width: none;
      }
      .nav-tabs::-webkit-scrollbar { display: none; }
      .nav-tab-btn { padding: 6px 9px; font-size: 11px; flex-shrink: 0; }
      .nav-right { gap: 6px; flex-shrink: 0; }
      .icon-action-btn { width: 32px; height: 32px; }
      .studio-main { padding: 16px 12px 40px 12px; }
      .projects-grid { grid-template-columns: minmax(0, 1fr); }
      .project-card { min-width: 0; }
      .card-footer { flex-wrap: wrap; gap: 8px; }
      #projects-grid .btn-primary,
      #projects-grid .btn-ghost { min-height: 44px; }
    }
    @media (max-width: 980px) {
      .nav-mobile-toggle {
        display: flex;
        align-items: center;
        justify-content: center;
        gap: 8px;
        min-width: 44px;
        height: 44px;
        padding: 0 12px;
        border: 2px solid var(--border-color);
        background: var(--surface-container-lowest);
        color: var(--on-surface);
        box-shadow: 2px 2px 0 var(--shadow-color);
        cursor: pointer;
        font-family: var(--font-headline);
        font-size: 11px;
        font-weight: 700;
        letter-spacing: 0.05em;
        text-transform: uppercase;
      }
      .nav-content {
        display: none;
        position: absolute;
        top: 100%;
        left: 0;
        right: 0;
        z-index: 60;
        flex-direction: column;
        align-items: stretch;
        justify-content: flex-start;
        gap: 12px;
        max-height: calc(100vh - 64px);
        max-height: calc(100dvh - 64px);
        overflow-y: auto;
        padding: 12px 16px 16px;
        border-bottom: 3px solid var(--border-color);
        background: var(--surface);
      }
      header.studio-navbar.mobile-nav-open .nav-content {
        display: flex;
      }
      .nav-project-dropdown {
        display: flex !important;
        width: 100%;
        min-width: 0;
        max-width: none;
        min-height: 44px;
      }
      .nav-project-select {
        min-height: 44px;
        font-size: 16px;
      }
      .nav-tabs {
        flex: none;
        flex-direction: column;
        align-items: stretch;
        gap: 4px;
        width: 100%;
        min-width: 0;
        overflow: visible;
        white-space: normal;
      }
      .nav-tab-btn {
        display: flex;
        align-items: center;
        width: 100%;
        min-height: 44px;
        padding: 8px 12px;
        font-size: 12px;
        text-align: left;
      }
      .nav-right {
        display: grid;
        grid-template-columns: repeat(2, minmax(0, 1fr));
        gap: 8px;
      }
      .nav-right .sync-micro-badge {
        grid-column: 1 / -1;
      }
      .nav-right .icon-action-btn {
        justify-content: flex-start;
        gap: 8px;
        width: 100%;
        min-height: 44px;
        height: auto;
        padding: 0 10px;
        font-size: 12px;
        text-align: left;
      }
      .nav-action-label {
        display: inline;
      }
    }
    @media (max-width: 640px) {
      .tier-jump-bar {
        display: grid;
        width: 100%;
        min-width: 0;
        grid-template-columns: repeat(auto-fit, minmax(min(100%, 8rem), 1fr));
        overflow: visible;
      }
      .tier-jump-btn {
        min-width: 0;
        min-height: 44px;
        padding: 8px;
        white-space: normal;
        justify-content: flex-start;
      }
      .tier-jump-btn > span:not(.tier-jump-count):not(.tier-level-dot) {
        min-width: 0;
        overflow-wrap: anywhere;
      }
      .tier-jump-count { white-space: nowrap; }
      .focus-strip { align-items: flex-start; }
      .focus-strip-left {
        width: 100%;
        flex: 1 1 100%;
        flex-wrap: wrap;
      }
      .focus-strip-title {
        min-width: 0;
        flex: 1 1 8rem;
      }
      .focus-strip-tag {
        min-width: 0;
        max-width: 100%;
        overflow: hidden;
        text-overflow: ellipsis;
      }
      .focus-strip-actions {
        width: 100%;
        min-width: 0;
        flex: 1 1 100%;
        flex-wrap: wrap;
      }
      .focus-action-btn { min-height: 44px; }
      .topic-list-row {
        min-width: 0;
        flex-wrap: wrap;
      }
      .topic-left,
      .topic-actions {
        width: 100%;
        min-width: 0;
        flex: 1 1 100%;
      }
      .topic-actions {
        flex-shrink: 1;
        flex-wrap: wrap;
        gap: 6px;
      }
      .topic-actions .btn-ghost { min-height: 44px; }
    }

    /* TACTILE CONTENT-HUGGING SELECTION (PREVENTS FULL-VIEWPORT HIGHLIGHT SPAN) */
    ::selection {
      background-color: rgba(0, 229, 255, 0.28) !important;
      color: inherit !important;
    }
    html.dark ::selection {
      background-color: rgba(0, 229, 255, 0.32) !important;
      color: inherit !important;
    }
    html::selection,
    html.dark::selection,
    html:not(.dark)::selection,
    body::selection,
    html.dark body::selection,
    html:not(.dark) body::selection,
    main::selection,
    html.dark main::selection,
    html:not(.dark) main::selection,
    section::selection,
    html.dark section::selection,
    html:not(.dark) section::selection,
    article::selection,
    html.dark article::selection,
    html:not(.dark) article::selection,
    header::selection,
    html.dark header::selection,
    html:not(.dark) header::selection,
    footer::selection,
    html.dark footer::selection,
    html:not(.dark) footer::selection {
      background-color: transparent !important;
    }

    /* Suppress selection on inline tooltip cues and popovers to prevent selection leak artifacts */
    .jargon-tooltip-wrapper,
    .jargon-tooltip-wrapper *,
    .jargon-inline-cue,
    .jargon-inline-cue *,
    .jargon-pill-cue,
    .jargon-pill-cue *,
    .jargon-popover-card,
    .jargon-popover-card *,
    .als-hl-del-btn,
    .als-hl-del-btn * {
      -webkit-user-select: none !important;
      -moz-user-select: none !important;
      -ms-user-select: none !important;
      user-select: none !important;
    }
    .jargon-tooltip-wrapper::selection,
    .jargon-tooltip-wrapper *::selection,
    .jargon-inline-cue::selection,
    .jargon-inline-cue *::selection,
    .jargon-pill-cue::selection,
    .jargon-pill-cue *::selection,
    .jargon-popover-card::selection,
    .jargon-popover-card *::selection,
    .als-hl-del-btn::selection,
    .als-hl-del-btn *::selection {
      background-color: transparent !important;
      background: transparent !important;
      color: inherit !important;
      -webkit-text-fill-color: inherit !important;
    }

    /* MARKDOWN & ADR STYLES FOR NOTES, LESSONS & DECISIONS */
    .md-rendered p,
    .md-rendered h1,
    .md-rendered h2,
    .md-rendered h3,
    .md-rendered h4,
    .md-rendered h5,
    .md-rendered h6,
    .md-rendered li,
    .md-rendered blockquote,
    .lesson-artifact-view p,
    .lesson-artifact-view .editorial-lead,
    .lesson-artifact-view h1,
    .lesson-artifact-view h2,
    .lesson-artifact-view h3,
    .lesson-artifact-view h4,
    .lesson-artifact-view li,
    .lesson-artifact-view blockquote,
    .note-view-pane p,
    .note-view-pane h1,
    .note-view-pane h2,
    .note-view-pane h3,
    .note-view-pane h4,
    .note-view-pane li,
    .note-view-pane blockquote,
    .notion-p,
    .notion-h1,
    .notion-h2,
    .notion-h3,
    .notion-quote,
    .notion-callout {
      width: fit-content;
      max-width: 100%;
    }

    .md-rendered h1 { font-family: var(--font-headline); font-size: 26px; font-weight: 800; margin: 24px 0 12px 0; padding-bottom: 8px; border-bottom: 2px solid var(--border-color); }
    .md-rendered h2 { font-family: var(--font-headline); font-size: 20px; font-weight: 700; margin: 20px 0 10px 0; padding-bottom: 6px; border-bottom: 1px solid var(--border-color); }
    .md-rendered h3 { font-family: var(--font-headline); font-size: 16px; font-weight: 700; margin: 16px 0 8px 0; }
    .md-rendered p { margin: 14px 0; font-size: 14px; line-height: 1.85; }
    .md-rendered ul, .md-rendered ol { margin: 12px 0 14px 24px; font-size: 14px; line-height: 1.85; }
    .md-rendered li { margin-bottom: 8px; line-height: 1.85; }
    .md-rendered blockquote { border-left: 4px solid var(--primary-container); background: var(--surface-container-low); padding: 10px 16px; margin: 16px 0; font-style: italic; }
    .md-rendered code { font-family: var(--font-mono); font-size: 12px; font-weight: 600; background: var(--surface-container-high); padding: 2px 6px; border: 1px solid var(--border-color); }
    .md-rendered pre { background: var(--primary); color: #ffffff; padding: 14px; border: 2px solid var(--border-color); overflow-x: auto; margin: 16px 0; font-family: var(--font-mono); font-size: 12px; box-shadow: 2px 2px 0px var(--shadow-color); }
    .md-rendered pre code { background: transparent; padding: 0; border: none; color: inherit; }
    .md-rendered table { width: 100%; border-collapse: collapse; border: 1.5px solid var(--border-color); margin: 16px 0; font-size: 13px; }
    .md-rendered .table-responsive-wrapper table { margin: 0; border: none; }
    .md-rendered th, .md-rendered td { border: 1px solid var(--border-color); padding: 8px 12px; text-align: left; }
    .md-rendered th { background-color: var(--surface-container-high); font-family: var(--font-headline); font-weight: 700; }
    .md-rendered tr:nth-child(even) td { background-color: var(--surface-container-low); }
    .md-rendered .lead-meta {
      border: 2px solid var(--border-color);
      background-color: var(--surface-container-low);
      border-left: 5px solid var(--primary-container);
      box-shadow: 2px 2px 0px var(--shadow-color);
      padding: 12px 16px;
      margin: 16px 0 24px 0;
      font-family: var(--font-mono);
      font-size: 12px;
      line-height: 1.6;
    }
    .md-rendered .diagram-box {
      border: 2px solid var(--border-color);
      background-color: #0d1117;
      color: #c9d1d9;
      margin: 20px 0;
      box-shadow: 3px 3px 0px var(--shadow-color);
      overflow: hidden;
    }
    .md-rendered .diagram-header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: 8px 14px;
      background-color: #161b22;
      border-bottom: 1px solid #30363d;
      font-family: var(--font-headline);
      font-size: 11px;
      font-weight: 700;
      color: #ffcc00;
      text-transform: uppercase;
      letter-spacing: 0.05em;
    }
    .md-rendered .diagram-box pre {
      padding: 16px;
      margin: 0;
      overflow-x: auto;
      font-family: var(--font-mono);
      font-size: 12px;
      line-height: 1.55;
      background: transparent;
      border: none;
      box-shadow: none;
      color: #e6edf3;
    }
    .md-rendered .callout-alert {
      border: 2px solid var(--border-color);
      padding: 11px 16px;
      margin: 12px 0;
      box-shadow: 3px 3px 0px var(--shadow-color);
    }
    .md-rendered .callout-alert.alert-important {
      border-left: 5px solid var(--secondary);
      background-color: rgba(220, 38, 38, 0.06);
    }
    .md-rendered .callout-alert.alert-note {
      border-left: 5px solid var(--tertiary);
      background-color: rgba(0, 85, 255, 0.06);
    }
    .md-rendered .callout-alert.alert-tip,
    .md-rendered .callout-alert.alert-invariant {
      border-left: 5px solid var(--emerald);
      background-color: rgba(5, 150, 105, 0.06);
    }
    .md-rendered .callout-alert.alert-warning {
      border-left: 5px solid #f59e0b;
      background-color: rgba(245, 158, 11, 0.06);
    }
    .md-rendered .callout-alert.alert-idea {
      border-left: 5px solid #8b5cf6;
      background-color: rgba(139, 92, 246, 0.06);
    }
    .md-rendered details.callout-alert {
      padding: 8px 14px;
      margin: 8px 0;
    }
    .md-rendered details.callout-alert > summary.callout-header {
      cursor: pointer;
      list-style: none;
      margin-bottom: 0;
      user-select: none;
    }
    .md-rendered details.callout-alert > summary.callout-header::-webkit-details-marker {
      display: none;
    }
    .md-rendered details.callout-alert > summary.callout-header::after {
      content: '▸';
      margin-left: auto;
      font-size: 12px;
      opacity: 0.65;
      transition: transform 0.15s ease;
    }
    .md-rendered details.callout-alert[open] > summary.callout-header {
      margin-bottom: 6px;
    }
    .md-rendered details.callout-alert[open] > summary.callout-header::after {
      transform: rotate(90deg);
    }
    .md-rendered .callout-header {
      display: flex;
      align-items: center;
      gap: 6px;
      font-family: var(--font-headline);
      font-size: 12px;
      font-weight: 800;
      text-transform: uppercase;
      letter-spacing: 0.06em;
      margin-bottom: 8px;
    }

    /* CALM LAYER: sentence case, quieter chrome, Today panel, topic briefs */
    .view-title, .tier-title, .cluster-name, .nav-tab-btn, .btn-primary, .btn-ghost,
    .status-pill, .tier-jump-btn, .focus-action-btn, .status-option-title, .modal-header h3 {
      text-transform: none !important;
      letter-spacing: 0 !important;
    }
    .view-title { font-size: 28px; font-weight: 700; letter-spacing: -0.02em !important; }
    .brand-title { text-transform: none; font-weight: 700; font-size: 16px; }
    .view-subtitle { font-size: 14px; }
    .nav-tab-btn { font-size: 13px; font-weight: 600; }
    .btn-primary, .btn-ghost { font-size: 13px; font-weight: 600; }
    .tier-title { font-size: 16px; font-weight: 700; }
    .cluster-name { font-size: 14px; font-weight: 600; }
    .status-pill { font-family: var(--font-body); font-size: 12px; font-weight: 600; min-width: 92px; }
    .topic-index-badge { cursor: default; background: transparent; border-color: transparent; min-width: 44px; }
    .topic-index-badge:hover { background: transparent; color: var(--on-surface-variant); }
    .search-hints-row { text-transform: none; letter-spacing: 0; }

    button:focus-visible, a:focus-visible, select:focus-visible, input:focus-visible, textarea:focus-visible, summary:focus-visible {
      outline: 3px solid var(--tertiary);
      outline-offset: 2px;
    }
    /* The switcher's select is borderless inside its own box, so the box carries the focus state. */
    .nav-project-select:focus, .nav-project-select:focus-visible { outline: none; }
    .nav-project-dropdown:focus-within { outline: none; }
    .nav-project-dropdown:has(.nav-project-select:focus-visible) {
      border-color: var(--tertiary);
      box-shadow: 0 0 0 1px var(--tertiary), 3px 3px 0px var(--shadow-color);
    }

    .today-panel {
      display: grid;
      grid-template-columns: minmax(0, 2fr) minmax(0, 1fr) minmax(0, 1fr);
      gap: 16px;
      margin-bottom: 24px;
    }
    .today-panel[hidden] { display: none; }
    .today-card {
      background: var(--surface-container-lowest);
      border: 2px solid var(--border-color);
      padding: 20px;
      min-width: 0;
    }
    .today-continue { border-left: 8px solid var(--primary-container); box-shadow: 4px 4px 0 var(--shadow-color); display: flex; flex-direction: column; }
    .today-continue .today-actions { margin-top: auto; padding-top: 18px; }
    .today-eyebrow {
      font-family: var(--font-mono);
      font-size: 11px;
      font-weight: 600;
      letter-spacing: 0.08em;
      text-transform: uppercase;
      color: var(--on-surface-variant);
      margin: 0 0 8px;
    }
    .today-topic { font-family: var(--font-headline); font-size: 24px; font-weight: 700; line-height: 1.2; margin: 0; color: var(--on-surface); }
    .today-meta { font-size: 13px; color: var(--on-surface-variant); margin: 6px 0 0; }
    .today-goal { font-size: 14px; line-height: 1.55; color: var(--on-surface); margin: 12px 0 0; max-width: 62ch; }
    .today-actions { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; }
    .today-hint { font-size: 13px; color: var(--on-surface-variant); }
    .today-gate { font-size: 13px; line-height: 1.5; color: var(--on-surface-variant); margin: 10px 0 0; max-width: 62ch; }
    .today-gate b { color: var(--on-surface); font-weight: 600; }
    .today-big { font-family: var(--font-headline); font-size: 40px; font-weight: 700; line-height: 1; margin: 0 0 8px; color: var(--on-surface); }
    .today-big small { font-size: 20px; margin-left: 2px; }
    .today-review-text { font-size: 13px; line-height: 1.5; color: var(--on-surface-variant); margin: 0 0 14px; }
    .today-review button[hidden] { display: none; }
    .today-bar { height: 8px; background: var(--surface-container-high); border: 1px solid var(--border-color); margin-bottom: 8px; }
    .today-bar span { display: block; height: 100%; background: var(--emerald-light); }
    .today-next { list-style: none; margin: 0; padding: 0; display: grid; gap: 6px; }
    .today-next button {
      width: 100%;
      text-align: left;
      background: none;
      border: 0;
      border-left: 2px solid var(--border-color);
      padding: 4px 0 4px 10px;
      cursor: pointer;
      color: var(--on-surface);
      font: 500 13px/1.35 var(--font-body);
    }
    .today-next button:hover span { text-decoration: underline; }
    .today-next small { display: block; font-size: 12px; color: var(--on-surface-variant); }

    .topic-list-row { flex-wrap: wrap; }
    .topic-left { flex: 1 1 320px; }
    .topic-title-btn {
      background: none;
      border: 0;
      padding: 4px 0;
      text-align: left;
      cursor: pointer;
      min-width: 0;
      font-size: 14px;
      font-weight: 500;
    }
    .topic-title-btn:hover { text-decoration: underline; text-underline-offset: 3px; }
    .topic-title-btn[aria-expanded="true"] { font-weight: 600; }
    .topic-minutes { font-size: 12px; color: var(--on-surface-variant); white-space: nowrap; }
    .topic-bridge {
      font-size: 11px;
      font-weight: 600;
      background: var(--primary-container);
      color: var(--on-primary-container);
      padding: 1px 6px;
    }
    .topic-actions { gap: 4px; }
    .topic-primary { min-width: 96px; justify-content: center; }
    .topic-primary-quiet { opacity: 0; transition: opacity 0.12s ease; }
    .topic-list-row:hover .topic-primary-quiet,
    .topic-list-row:focus-within .topic-primary-quiet { opacity: 1; }
    .icon-btn-quiet {
      width: 34px;
      height: 34px;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      background: none;
      border: 1.5px solid transparent;
      color: var(--on-surface-variant);
      cursor: pointer;
    }
    .icon-btn-quiet:hover { border-color: var(--border-color); color: var(--on-surface); background: var(--surface-container-high); }
    .topic-detail {
      flex: 1 1 100%;
      margin: 4px 0 4px 56px;
      padding: 14px 16px;
      background: var(--surface-container-low);
      border-left: 3px solid var(--primary-container);
    }
    .topic-detail[hidden] { display: none; }
    .topic-detail dl { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px 24px; margin: 0; }
    .topic-detail dt { font-size: 12px; font-weight: 600; color: var(--on-surface-variant); margin-bottom: 2px; }
    .topic-detail dd { margin: 0; font-size: 13.5px; line-height: 1.55; color: var(--on-surface); }
    .topic-detail-empty { font-size: 13px; color: var(--on-surface-variant); margin: 0; }
    .topic-detail-foot {
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      gap: 8px;
      margin-top: 12px;
      font-family: var(--font-mono);
      font-size: 11px;
      color: var(--on-surface-variant);
    }
    .link-btn {
      background: none;
      border: 0;
      padding: 0;
      font: inherit;
      color: var(--tertiary);
      text-decoration: underline;
      cursor: pointer;
    }
    html.dark .link-btn { color: var(--primary-container); }
    .form-help { font-size: 12.5px; line-height: 1.5; color: var(--on-surface-variant); margin: 6px 0 0; }
    .topic-flash { animation: topicFlash 1.6s ease-out; }
    @keyframes topicFlash { 0%, 40% { background: color-mix(in srgb, var(--primary-container) 30%, transparent); } 100% { background: transparent; } }

    @media (max-width: 1100px) {
      .today-panel { grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); }
      .today-continue { grid-column: 1 / -1; }
    }
    @media (max-width: 640px) {
      main.studio-main { padding: 16px 12px 48px; }
      .view-header { margin-bottom: 16px; padding-bottom: 12px; }
      .view-title { font-size: 22px; }
      .view-header > div:last-child { width: 100%; }
      .view-header > div:last-child > button { flex: 1 1 0; justify-content: center; min-height: 44px; }
      .today-panel { grid-template-columns: minmax(0, 1fr); gap: 12px; }
      .today-card { padding: 16px; }
      .today-topic { font-size: 20px; }
      .today-actions > button { flex: 1 1 auto; justify-content: center; min-height: 44px; }
      .today-review, .today-progress { display: grid; grid-template-columns: auto 1fr; column-gap: 14px; align-items: center; }
      .today-review > .today-eyebrow, .today-progress > .today-eyebrow, .today-review > button,
      .today-progress > .today-bar, .today-progress > .today-next, .today-progress > p:not(.today-big) { grid-column: 1 / -1; }
      .today-review .today-big, .today-progress .today-big { font-size: 32px; }
      .search-hints-row, .view-mode-toggle { display: none !important; }
      .toolbar-actions { display: grid !important; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 8px; width: 100%; }
      .toolbar-select { width: 100%; min-height: 44px; font-size: 14px; }
      .tier-jump-bar {
        display: flex !important;
        overflow-x: auto !important;
        flex-wrap: nowrap;
        scrollbar-width: none;
        -webkit-overflow-scrolling: touch;
      }
      .tier-jump-bar::-webkit-scrollbar { display: none; }
      .tier-jump-btn { flex: 0 0 auto; white-space: nowrap !important; min-height: 40px; }
      .tier-jump-btn > span:not(.tier-jump-count):not(.tier-level-dot) { max-width: 16ch; overflow: hidden; text-overflow: ellipsis; }
      .tier-header { padding: 12px; }
      .tier-badge { display: none; }
      .cluster-stats-pill { font-size: 11px; }
      .topic-list-row { padding: 10px 12px; gap: 6px 8px; align-items: center; }
      .topic-left { display: contents; }
      .topic-index-badge { display: none; }
      .topic-title-btn { flex: 1 1 100%; order: -1; white-space: normal; font-size: 15px; }
      .status-pill { min-width: 0; min-height: 36px; }
      .topic-actions { width: auto !important; flex: 0 0 auto !important; margin-left: auto; flex-wrap: nowrap !important; }
      .topic-primary { min-height: 40px; min-width: 0; }
      .topic-primary-quiet { opacity: 1; }
      .cluster-header { flex-wrap: wrap; gap: 6px; }
      .cluster-progress-micro-bar { display: none; }
      .cluster-name { white-space: normal; }
      .icon-btn-quiet { width: 40px; height: 40px; }
      .topic-detail { margin-left: 0; order: 10; }
      .topic-detail dl { grid-template-columns: minmax(0, 1fr); }

      .modal-overlay { padding: 0 !important; align-items: stretch !important; }
      .modal-overlay .modal-box {
        width: 100% !important;
        max-width: none !important;
        height: 100% !important;
        max-height: none !important;
        min-height: 100dvh;
        margin: 0 !important;
        border-left: 0 !important;
        border-right: 0 !important;
        box-shadow: none !important;
        overflow-y: auto;
      }
      .modal-header { position: sticky; top: 0; z-index: 2; background: inherit; }
      .modal-close-btn { min-width: 44px; min-height: 44px; }
    }
    @media (prefers-reduced-motion: reduce) {
      *, *::before, *::after { animation-duration: 0.01ms !important; transition-duration: 0.01ms !important; scroll-behavior: auto !important; }
    }

  </style>
</head>
<body>

  <!-- TOP NAVBAR -->
  <header class="studio-navbar">
    <div class="nav-left">
      <button class="nav-brand" type="button" onclick="switchTab('projects')" aria-label="Agentic Learning Studio — Projects" title="Agentic Learning Studio">
        <div class="brand-icon-box" aria-hidden="true">als</div>
        <span class="brand-title">Agentic Learning Studio</span>
      </button>
    </div>

    <button id="nav-mobile-toggle" class="nav-mobile-toggle" type="button" aria-expanded="false" aria-controls="nav-content" aria-label="Open dashboard navigation" onclick="toggleMobileNav()">
      <span class="material-symbols-outlined nav-mobile-icon" aria-hidden="true">menu</span>
      <span class="nav-mobile-label">Menu</span>
    </button>

    <div id="nav-content" class="nav-content">
      <!-- Active Project Dropdown Switcher (Synchronized with Projects Tab) -->
      <div id="nav-project-dropdown-container" class="nav-project-dropdown" title="Active Project (Select to switch workspace)">
        <span class="status-dot"></span>
        <select id="nav-project-select" class="nav-project-select" onchange="setMobileNavOpen(false); handleNavProjectSelect(this.value)" aria-label="Switch active workspace">
          <option value="">Loading workspaces...</option>
        </select>
        <span class="material-symbols-outlined nav-project-caret">unfold_more</span>
      </div>

      <!-- Center Nav Tabs -->
      <nav class="nav-tabs" aria-label="Primary navigation">
        <button id="nav-tab-projects" class="nav-tab-btn active" onclick="switchTab('projects')">
          <span class="material-symbols-outlined" style="font-size:15px; margin-right:4px;">dashboard</span>
          <span>Projects</span>
        </button>
        <button id="nav-tab-curriculum" class="nav-tab-btn" onclick="switchTab('curriculum')">
          <span class="material-symbols-outlined" style="font-size:15px; margin-right:4px;">account_tree</span>
          <span>Course</span>
        </button>
        <button id="nav-tab-revision" class="nav-tab-btn" onclick="switchTab('revision')">
          <span class="material-symbols-outlined" style="font-size:15px; margin-right:4px;">psychology</span>
          <span>Review</span>
        </button>
      </nav>

      <!-- Right Actions -->
      <div class="nav-right">
        <div class="sync-micro-badge" title="Real-time disk and Git sync active">
          <span class="status-dot pulse"></span>
          <span>Sync</span>
        </div>

        <!-- Studio Version Badge (Click to check updates) -->
        <button type="button" class="version-tag-pill" id="nav-version-pill" onclick="openSettingsModal('updates')" title="Agentic Learning Studio Version (Click to check for updates)">
          <span class="status-dot green" style="width:6px; height:6px;"></span>
          <span id="nav-version-label">v5.3.3</span>
        </button>

        <button aria-label="Refresh data" class="icon-action-btn" onclick="refreshData(true)" type="button" title="Refresh local data">
          <span class="material-symbols-outlined" style="font-size:18px;">refresh</span>
          <span class="nav-action-label">Refresh</span>
        </button>

        <button aria-label="Keyboard shortcuts guide" class="icon-action-btn" onclick="openShortcutsModal()" type="button" title="Keyboard Shortcuts (?)">
          <span class="material-symbols-outlined" style="font-size:18px;">keyboard</span>
          <span class="nav-action-label">Shortcuts</span>
        </button>

        <button aria-label="ALS v5 Studio" class="icon-action-btn" onclick="openAlsStudio()" type="button" title="ALS v5 Studio (BYOC onboarding, pedagogy, instructions, DAG, export)">
          <span class="material-symbols-outlined">auto_stories</span>
          <span class="nav-action-label">ALS Studio</span>
        </button>

        <button aria-label="Settings" class="icon-action-btn" onclick="openSettingsModal()" type="button" title="Settings">
          <span class="material-symbols-outlined" style="font-size:18px;">settings</span>
          <span class="nav-action-label">Settings</span>
        </button>
      </div>
    </div>
  </header>

  <!-- EAGER AUTO-UPDATE BANNER (Displayed on page load when update is available) -->
  <div id="eager-update-banner" style="display:none; background:var(--primary-container); color:var(--on-primary-container); padding:8px 16px; border-bottom:2px solid var(--border-color); font-family:var(--font-headline); font-size:12px; font-weight:700; align-items:center; justify-content:space-between; z-index:900;">
    <div style="display:flex; align-items:center; gap:8px;">
      <span class="material-symbols-outlined" style="font-size:18px;">notifications_active</span>
      <span id="eager-update-text">Update available!</span>
    </div>
    <div style="display:flex; align-items:center; gap:8px;">
      <button type="button" class="btn-primary" style="padding:3px 10px; font-size:11px; background:#1a1a1a; color:#ffffff; border-color:#1a1a1a;" onclick="copyUpdateCommand(this)">Copy Update Command</button>
      <button type="button" class="btn-ghost" style="padding:3px 8px; font-size:11px;" onclick="openSettingsModal('updates')">View Details</button>
      <button type="button" class="btn-ghost" style="padding:2px 6px; font-size:14px; border:none;" onclick="dismissUpdateBanner()" title="Dismiss">&times;</button>
    </div>
  </div>

  <!-- MAIN WORKSPACE -->
  <main class="studio-main">

    <!-- PANEL 1: PROJECTS WORKSPACES (CARDS HOME VIEW) -->
    <section id="panel-projects" class="view-panel active">
      <div class="view-header">
        <div>
          <h1 class="view-title">Projects</h1>
          <p class="view-subtitle">Each project is a folder with its own course, progress and notes. Switch any time.</p>
        </div>
        <div style="display:flex; align-items:center; gap:8px;">
          <button class="btn-ghost" onclick="refreshData(true)" title="Rescan disk for workspaces">
            <span class="material-symbols-outlined" style="font-size:16px; margin-right:4px;">sync</span>
            <span>Rescan</span>
          </button>
          <button class="btn-primary" onclick="openNewProjectModal()">
            <span class="material-symbols-outlined" style="font-size:16px;">add</span>
            <span>New project</span>
          </button>
        </div>
      </div>

      <div id="projects-grid" class="projects-grid">
        <!-- Rendered dynamically via loadProjects() -->
      </div>
    </section>

    <!-- PANEL 2: SINGLE UNIFIED CURRICULUM VIEW -->
    <section id="panel-curriculum" class="view-panel">
      <div class="view-header">
        <div>
          <h1 class="view-title" id="curriculum-view-project-title">Course</h1>
          <p class="view-subtitle" id="curriculum-view-meta">Your progress through the course.</p>
        </div>
        <div style="display:flex; align-items:center; gap:8px;">
          <button class="btn-ghost" onclick="toggleAllTiers()">
            <span class="material-symbols-outlined" style="font-size:15px;">unfold_more</span>
            <span>Expand all</span>
          </button>
          <button class="btn-primary" onclick="openNewNoteModal()">
            <span class="material-symbols-outlined" style="font-size:15px;">post_add</span>
            <span>Quick note</span>
          </button>
        </div>
      </div>

      <!-- TODAY: continue, reviews due, next up -->
      <section id="curriculum-today" class="today-panel" aria-label="Today" hidden></section>

      <!-- CALM UNIFIED CURRICULUM COMMAND BAR -->
      <div class="curriculum-toolbar">
        <div class="toolbar-primary-row">
          <div class="search-input-wrapper">
            <span class="material-symbols-outlined search-leading-icon">search</span>
            <input type="text" id="curriculum-search" class="search-input" placeholder="Search topics, ideas or codes like 0.1.1  (press /)" oninput="handleSearch(this.value)" onkeydown="if(event.key==='Escape'){clearSearch();}" />
            <button id="search-clear-btn" class="search-clear-btn" onclick="clearSearch()" title="Clear search (Esc)">
              <span class="material-symbols-outlined" style="font-size:13px;">close</span>
            </button>
          </div>
          <span id="search-count-badge" class="search-count-badge" style="display:none;"></span>

          <div class="toolbar-actions">
            <!-- Learning Track Filter -->
            <select id="curriculum-track-select" class="toolbar-select" onchange="setTrackFilter(this.value)" title="Filter syllabus by learning track">
              <option value="all">All clusters</option>
              <option value="interview-sprint">Track: Senior Interview Sprint (15)</option>
              <option value="distributed-core">Track: Distributed Systems (T0 &amp; T2)</option>
              <option value="mobile-offline">Track: Mobile &amp; Offline-First (T0 &amp; T3)</option>
            </select>

            <!-- Topic Completion Status Filter -->
            <select id="curriculum-status-select" class="toolbar-select" onchange="setTopicFilterSelect(this.value)" title="Filter by completion status">
              <option value="all">All topics</option>
              <option value="active">Current topic</option>
              <option value="completed">Done</option>
              <option value="unseen">To do</option>
            </select>

            <!-- Layout View Mode Switcher -->
            <div class="view-mode-toggle" title="Switch layout">
              <button id="btn-view-standard" class="view-mode-btn active" onclick="setViewMode('standard')" title="Detailed List View">
                <span class="material-symbols-outlined" style="font-size:16px;">view_agenda</span>
              </button>
              <button id="btn-view-compact" class="view-mode-btn" onclick="setViewMode('compact')" title="Compact Index Grid">
                <span class="material-symbols-outlined" style="font-size:16px;">grid_view</span>
              </button>
            </div>
          </div>
        </div>

        <!-- Subtle Inline Quick Tag Links -->
        <div class="search-hints-row" id="search-hints-row">
          <span style="font-weight:600; opacity:0.7;">Try:</span>
          <button class="tag-hint-link" onclick="applySearchTag('transport')">#transport</button>
          <span style="opacity:0.35;">·</span>
          <button class="tag-hint-link" onclick="applySearchTag('database')">#database</button>
          <span style="opacity:0.35;">·</span>
          <button class="tag-hint-link" onclick="applySearchTag('consensus')">#consensus</button>
          <span style="opacity:0.35;">·</span>
          <button class="tag-hint-link" onclick="applySearchTag('cache')">#cache</button>
          <span style="opacity:0.35;">·</span>
          <button class="tag-hint-link" onclick="applySearchTag('mobile')">#mobile</button>
          <span style="opacity:0.35;">·</span>
          <button class="tag-hint-link" onclick="applySearchTag('invariant')">#invariants</button>
          <span style="opacity:0.35;">·</span>
          <button class="tag-hint-link" onclick="applySearchTag('0.1')">#0.1</button>
          <span style="opacity:0.35;">·</span>
          <button class="tag-hint-link" onclick="applySearchTag('2.1')">#2.1</button>
        </div>
      </div>

      <!-- TIER QUICK-JUMP NAVIGATION BAR (SEGMENTED TABS) -->
      <div class="tier-jump-bar" id="tier-jump-bar">
        <button class="tier-jump-btn active" data-tier="all" onclick="setTierFilter('all', this)" title="Show all curriculum tiers">
          <span class="material-symbols-outlined" style="font-size:14px;">apps</span>
          <span>All Tiers</span>
        </button>
        <button class="tier-jump-btn" data-tier="tier.0" onclick="setTierFilter('tier.0', this)" title="Tier 0: HLD Building Blocks">
          <span class="tier-level-dot" style="background:#ffcc00;"></span>
          <span>T0: Primitives</span>
          <span class="tier-jump-count" id="tier-jump-count-0">...</span>
        </button>
        <button class="tier-jump-btn" data-tier="tier.1" onclick="setTierFilter('tier.1', this)" title="Tier 1: Single-Node LLD">
          <span class="tier-level-dot" style="background:#dc2626;"></span>
          <span>T1: In-Process</span>
          <span class="tier-jump-count" id="tier-jump-count-1">...</span>
        </button>
        <button class="tier-jump-btn" data-tier="tier.2" onclick="setTierFilter('tier.2', this)" title="Tier 2: Distributed Systems">
          <span class="tier-level-dot" style="background:#0055ff;"></span>
          <span>T2: Distributed</span>
          <span class="tier-jump-count" id="tier-jump-count-2">...</span>
        </button>
        <button class="tier-jump-btn" data-tier="tier.3" onclick="setTierFilter('tier.3', this)" title="Tier 3: Mobile &amp; Sync">
          <span class="tier-level-dot" style="background:#059669;"></span>
          <span>T3: Mobile &amp; Sync</span>
          <span class="tier-jump-count" id="tier-jump-count-3">...</span>
        </button>
        <button class="tier-jump-btn" data-tier="tier.4" onclick="setTierFilter('tier.4', this)" title="Tier 4: Practice &amp; ADR Defenses">
          <span class="tier-level-dot" style="background:#8b5cf6;"></span>
          <span>T4: Synthesis</span>
          <span class="tier-jump-count" id="tier-jump-count-4">...</span>
        </button>
      </div>

      <!-- Syllabus Tree Accordions -->
      <div id="curriculum-tree-container">
        <!-- Rendered dynamically via renderCurriculum() -->
      </div>
    </section>

    <!-- PANEL 3: REVISION MODE (ACTIVE RECALL FLASHCARDS) -->
    <section id="panel-revision" class="view-panel">
      <div class="view-header" style="flex-wrap:wrap; gap:12px; margin-bottom:12px;">
        <div>
          <h1 class="view-title">Review</h1>
          <p class="view-subtitle">Cards from topics you have completed come back on a spaced schedule. Answer from memory first, then rate yourself honestly.</p>
        </div>
        <div id="revision-deck-stats" style="display:flex; align-items:center; gap:8px; font-family:var(--font-mono); font-size:12px; font-weight:700;">
          <span class="badge-status" id="revision-counter">Loading cards...</span>
        </div>
      </div>

      <!-- Revision Deck Controls Toolbar -->
      <div class="revision-toolbar">
        <!-- Top Row: Full-width Search Command Bar -->
        <div class="revision-search-row">
          <div class="search-input-wrapper revision-search-wrapper">
            <span class="material-symbols-outlined search-leading-icon">search</span>
            <input type="text" id="revision-search" class="search-input" placeholder="Search cards  (press /)" oninput="handleRevisionSearch(this.value)" onkeydown="if(event.key==='Escape'){clearRevisionSearch();}" autocomplete="off">
            <span id="revision-search-count-badge" class="search-count-badge" style="display:none;"></span>
            <button id="revision-search-clear" class="search-clear-btn" onclick="clearRevisionSearch()" title="Clear search (Esc)">
              <span class="material-symbols-outlined" style="font-size:13px;">close</span>
            </button>
          </div>
        </div>

        <!-- Bottom Row: Filter Pills + View Switcher + Shuffle -->
        <div class="revision-controls-row">
          <div class="revision-filter-group">
            <button class="revision-filter-btn active" data-filter="all" onclick="setRevisionFilter('all', this)">ALL <span class="badge" id="rev-count-all">0</span></button>
            <button class="revision-filter-btn" data-filter="due" onclick="setRevisionFilter('due', this)">DUE TODAY <span class="badge" id="rev-count-due">0</span></button>
            <button class="revision-filter-btn" data-filter="needs_review" onclick="setRevisionFilter('needs_review', this)">NEEDS REVIEW <span class="badge" id="rev-count-needs-review">0</span></button>
            <button class="revision-filter-btn" data-filter="learning" onclick="setRevisionFilter('learning', this)">LEARNING <span class="badge" id="rev-count-learning">0</span></button>
            <button class="revision-filter-btn" data-filter="mastered" onclick="setRevisionFilter('mastered', this)">MASTERED <span class="badge" id="rev-count-mastered">0</span></button>
          </div>

          <div style="display:flex; align-items:center; gap:8px;">
            <div class="revision-view-toggle">
              <button id="rev-view-cards" class="view-toggle-btn active" onclick="setRevisionViewMode('card')" title="Card Practice Mode">
                <span class="material-symbols-outlined" style="font-size:15px;">style</span>
                <span>Cards</span>
              </button>
              <button id="rev-view-grid" class="view-toggle-btn" onclick="setRevisionViewMode('grid')" title="Deck Overview Grid">
                <span class="material-symbols-outlined" style="font-size:15px;">grid_view</span>
                <span>Deck Grid</span>
              </button>
            </div>
            <button class="btn-ghost" onclick="shuffleRevisions()" title="Shuffle Cards (🔀)" style="padding:4px 8px; font-size:11px; height:28px;">
              <span class="material-symbols-outlined" style="font-size:15px;">shuffle</span>
            </button>
          </div>
        </div>
      </div>

      <div class="revision-deck-container">
        <div id="revision-card-container">
          <!-- Rendered dynamically via renderRevisionDeck() -->
        </div>
      </div>
    </section>

  </main>

  <!-- TACTILE TOAST NOTIFICATION -->
  <div id="studio-toast">Notification</div>

  <!-- LESSON & SIMULATOR DIALOG MODAL -->
  <div id="lesson-modal" class="modal-overlay">
    <div id="lesson-modal-box" class="modal-box lesson-dialog-box">
      <div class="modal-header lesson-dialog-header">
        <div style="display:flex; align-items:center; gap:10px; min-width:0;">
          <span class="material-symbols-outlined" style="font-size:22px; color:var(--primary-container);">school</span>
          <div style="min-width:0;">
            <h3 id="lesson-modal-title" style="font-family:var(--font-headline); font-size:16px; font-weight:800; text-transform:uppercase; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">
              HTML Lesson
            </h3>
            <div id="lesson-modal-subtitle" style="font-family:var(--font-mono); font-size:11px; color:var(--on-surface-variant); margin-top:2px;"></div>
          </div>
        </div>

        <div style="display:flex; align-items:center; gap:8px; flex-shrink:0;">
          <!-- Highlighter controls for reader -->
          <div id="lesson-highlighter-controls" class="highlighter-controls-group" style="display:inline-flex; align-items:center; gap:6px; position:relative;">
            <button type="button" class="hl-swatch-btn yellow" onmousedown="event.preventDefault()" onclick="applyHighlight('yellow', 'lesson')" title="Yellow highlight"></button>
            <button type="button" class="hl-swatch-btn emerald" onmousedown="event.preventDefault()" onclick="applyHighlight('emerald', 'lesson')" title="Emerald highlight"></button>
            <button type="button" class="hl-swatch-btn cyan" onmousedown="event.preventDefault()" onclick="applyHighlight('cyan', 'lesson')" title="Cyan highlight"></button>
            <button type="button" id="lesson-hl-list-btn" class="btn-ghost hl-sidebar-trigger" onclick="toggleHighlightsSidebar('lesson')" title="Open Highlights Sidebar">
              <span class="material-symbols-outlined" style="font-size:13px;">format_ink_highlighter</span>
              <span>Highlights</span>
              <span id="lesson-hl-count" class="hl-count-pill">0</span>
            </button>
          </div>

          <!-- Fullscreen Toggle Button -->
          <button id="lesson-fullscreen-btn" class="icon-action-btn" onclick="toggleLessonFullscreen()" title="Toggle Fullscreen (F)">
            <span class="material-symbols-outlined" id="lesson-fullscreen-icon" style="font-size:18px;">fullscreen</span>
          </button>

          <!-- Close Button -->
          <button class="modal-close-btn" onclick="closeLessonModal()" title="Close (Esc)">
            <span class="material-symbols-outlined" style="font-size:18px;">close</span>
          </button>
        </div>
      </div>

      <div class="lesson-dialog-body">
        <!-- Interactive HTML Lesson & Simulator -->
        <iframe id="lesson-modal-iframe" class="lesson-iframe" sandbox="allow-scripts allow-same-origin allow-forms" style="display:none;"></iframe>
      </div>
    </div>
  </div>

  <!-- NOTE VIEWER & EDITOR MODAL -->
  <div id="note-modal" class="modal-overlay">
    <div class="modal-box note-dialog-box">
      <div class="modal-header note-dialog-header">
        <div style="display:flex; align-items:center; gap:10px; min-width:0;">
          <span class="material-symbols-outlined" style="font-size:22px; color:var(--primary-container);">description</span>
          <div style="min-width:0;">
            <h3 id="note-modal-title" style="font-family:var(--font-headline); font-size:16px; font-weight:800; text-transform:uppercase; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">
              Study Note
            </h3>
            <div class="note-modal-subtitle-row">
              <span class="note-path-badge" id="note-path-badge" title="Repository file path">
                <span class="material-symbols-outlined" style="font-size:13px;">folder</span>
                <span id="note-path-text">notes/...</span>
              </span>
              <span class="note-stats-badge" id="note-stats-badge">
                <span class="material-symbols-outlined" style="font-size:13px;">schedule</span>
                <span id="note-stats-text">0 words &bull; ~1 min read</span>
              </span>
              <span id="note-save-status" class="note-save-status">Saved</span>
            </div>
          </div>
        </div>
        <div style="display:flex; align-items:center; gap:8px; flex-shrink:0;">
          <!-- Mode Switcher Pill Group (Read & Rich Edit only) -->
          <div class="format-pill-group">
            <button type="button" id="btn-note-view" class="format-pill-btn active" onclick="setNoteMode('view')" title="Read Mode">
              <span class="material-symbols-outlined" style="font-size:14px;">menu_book</span>
              <span>Read</span>
            </button>
            <button type="button" id="btn-note-edit" class="format-pill-btn" onclick="setNoteMode('edit')" title="Notion-style Rich Text Editor">
              <span class="material-symbols-outlined" style="font-size:14px;">edit_note</span>
              <span>Edit</span>
            </button>
          </div>

          <button type="button" id="note-copy-btn" class="btn-ghost" onclick="copyNoteMarkdown()" title="Copy Markdown to Clipboard">
            <span class="material-symbols-outlined" style="font-size:14px;">content_copy</span>
            <span>Copy</span>
          </button>
          <!-- Highlighter controls for Notes -->
          <div id="note-highlighter-controls" class="highlighter-controls-group" style="display:inline-flex; align-items:center; gap:6px; position:relative;">
            <button type="button" class="hl-swatch-btn yellow" onmousedown="event.preventDefault()" onclick="applyHighlight('yellow', 'note')" title="Yellow highlight"></button>
            <button type="button" class="hl-swatch-btn emerald" onmousedown="event.preventDefault()" onclick="applyHighlight('emerald', 'note')" title="Emerald highlight"></button>
            <button type="button" class="hl-swatch-btn cyan" onmousedown="event.preventDefault()" onclick="applyHighlight('cyan', 'note')" title="Cyan highlight"></button>
            <button type="button" id="note-hl-list-btn" class="btn-ghost hl-sidebar-trigger" onclick="toggleHighlightsSidebar('note')" title="Open Highlights Sidebar">
              <span class="material-symbols-outlined" style="font-size:13px;">format_ink_highlighter</span>
              <span>Highlights</span>
              <span id="note-hl-count" class="hl-count-pill">0</span>
            </button>
          </div>
          <button type="button" id="note-save-btn" class="btn-primary" onclick="saveNoteFromEditor()" style="display:none;" title="Save Note to Disk (⌘S / Ctrl+S)">
            <span class="material-symbols-outlined" style="font-size:14px;">save</span>
            <span>Save</span>
          </button>
          <button type="button" class="modal-close-btn" onclick="closeModal('note-modal')" title="Close (Esc)">
            <span class="material-symbols-outlined">close</span>
          </button>
        </div>
      </div>

      <!-- Notion Toolbar (Active in Edit mode) -->
      <div id="note-editor-toolbar" class="note-editor-toolbar" style="display:none;">
        <button type="button" id="btn-note-undo" class="notion-tool-btn" onmousedown="event.preventDefault()" onclick="noteHistoryUndo()" title="Undo (⌘Z / Ctrl+Z)" disabled><span class="material-symbols-outlined" style="font-size:15px;">undo</span></button>
        <button type="button" id="btn-note-redo" class="notion-tool-btn" onmousedown="event.preventDefault()" onclick="noteHistoryRedo()" title="Redo (⌘⇧Z / Ctrl+Y)" disabled><span class="material-symbols-outlined" style="font-size:15px;">redo</span></button>
        <div class="toolbar-divider"></div>
        <button type="button" class="notion-tool-btn" onmousedown="event.preventDefault()" onclick="execRichFormat('bold')" title="Bold (⌘B)"><span class="material-symbols-outlined" style="font-size:15px;">format_bold</span></button>
        <button type="button" class="notion-tool-btn" onmousedown="event.preventDefault()" onclick="execRichFormat('italic')" title="Italic (⌘I)"><span class="material-symbols-outlined" style="font-size:15px;">format_italic</span></button>
        <button type="button" class="notion-tool-btn" onmousedown="event.preventDefault()" onclick="execRichFormat('strikeThrough')" title="Strikethrough"><span class="material-symbols-outlined" style="font-size:15px;">strikethrough_s</span></button>
        <button type="button" class="notion-tool-btn" onmousedown="event.preventDefault()" onclick="toggleRichInlineCode()" title="Inline Code (⌘E / ⌘K)"><span class="material-symbols-outlined" style="font-size:15px;">code</span></button>
        <div class="toolbar-divider"></div>
        <button type="button" class="notion-tool-btn" onmousedown="event.preventDefault()" onclick="applyRichBlock('H1')" title="Heading 1">H1</button>
        <button type="button" class="notion-tool-btn" onmousedown="event.preventDefault()" onclick="applyRichBlock('H2')" title="Heading 2">H2</button>
        <button type="button" class="notion-tool-btn" onmousedown="event.preventDefault()" onclick="applyRichBlock('H3')" title="Heading 3">H3</button>
        <div class="toolbar-divider"></div>
        <button type="button" class="notion-tool-btn" onmousedown="event.preventDefault()" onclick="applyRichList('ul')" title="Bullet List"><span class="material-symbols-outlined" style="font-size:15px;">format_list_bulleted</span></button>
        <button type="button" class="notion-tool-btn" onmousedown="event.preventDefault()" onclick="applyRichList('ol')" title="Numbered List"><span class="material-symbols-outlined" style="font-size:15px;">format_list_numbered</span></button>
        <button type="button" class="notion-tool-btn" onmousedown="event.preventDefault()" onclick="insertRichBlockTemplate('todo')" title="Task Checklist"><span class="material-symbols-outlined" style="font-size:15px;">check_box</span></button>
        <div class="toolbar-divider"></div>
        <button type="button" class="notion-tool-btn" onmousedown="event.preventDefault()" onclick="insertRichBlockTemplate('quote')" title="Quote"><span class="material-symbols-outlined" style="font-size:15px;">format_quote</span></button>
        <button type="button" class="notion-tool-btn" onmousedown="event.preventDefault()" onclick="insertRichBlockTemplate('callout')" title="Invariant Callout"><span class="material-symbols-outlined" style="font-size:15px;">crisis_alert</span></button>
        <button type="button" class="notion-tool-btn" onmousedown="event.preventDefault()" onclick="insertRichBlockTemplate('mermaid')" title="Insert Mermaid Flowchart"><span class="material-symbols-outlined" style="font-size:15px;">account_tree</span></button>
        <button type="button" class="notion-tool-btn" onmousedown="event.preventDefault()" onclick="insertRichBlockTemplate('table')" title="Insert Table"><span class="material-symbols-outlined" style="font-size:15px;">table_chart</span></button>
        <button type="button" class="notion-tool-btn" onmousedown="event.preventDefault()" onclick="insertRichBlockTemplate('code')" title="Insert Code Block"><span class="material-symbols-outlined" style="font-size:15px;">terminal</span></button>
        <button type="button" class="notion-tool-btn" onmousedown="event.preventDefault()" onclick="insertRichBlockTemplate('template')" title="Insert Reference Template"><span class="material-symbols-outlined" style="font-size:15px;">auto_stories</span></button>
      </div>

      <!-- Workbench Body: Read Pane & Rich WYSIWYG Editor -->
      <div class="note-workbench-layout" style="margin-top:12px;">
        <div id="note-view-body" class="md-rendered note-view-pane" style="display:block;"></div>
        <div id="note-rich-editor" class="md-rendered note-rich-editor" contenteditable="true" style="display:none;" data-placeholder="Type '/' for Notion blocks, '#' for headings, or start writing..." oninput="handleRichEditorInput(event)" onkeydown="handleNoteEditorKeyDown(event)"></div>
        <textarea id="note-edit-body" style="display:none;"></textarea>
        <div id="note-slash-menu" class="note-slash-menu" style="display:none;"></div>
      </div>
    </div>
  </div>

  <!-- ADR DEFENSE VIEWER MODAL -->
  <div id="adr-modal" class="modal-overlay">
    <div class="modal-box" style="max-width:800px; max-height:90vh; overflow-y:auto;">
      <div class="modal-header">
        <h3 id="adr-modal-title" style="font-family:var(--font-headline); font-size:16px; font-weight:700; text-transform:uppercase;">
          Architecture Decision Records (DECISIONS.md)
        </h3>
        <div style="display:flex; align-items:center; gap:8px;">
          <!-- ADR Highlighter controls -->
          <div id="adr-highlighter-controls" class="highlighter-controls-group" style="display:inline-flex; align-items:center; gap:6px; position:relative;">
            <button type="button" class="hl-swatch-btn yellow" onmousedown="event.preventDefault()" onclick="applyHighlight('yellow', 'adr')" title="Yellow highlight"></button>
            <button type="button" class="hl-swatch-btn emerald" onmousedown="event.preventDefault()" onclick="applyHighlight('emerald', 'adr')" title="Emerald highlight"></button>
            <button type="button" class="hl-swatch-btn cyan" onmousedown="event.preventDefault()" onclick="applyHighlight('cyan', 'adr')" title="Cyan highlight"></button>
            <button type="button" id="adr-hl-list-btn" class="btn-ghost hl-sidebar-trigger" onclick="toggleHighlightsSidebar('adr')" title="Open Highlights Sidebar">
              <span class="material-symbols-outlined" style="font-size:13px;">format_ink_highlighter</span>
              <span>Highlights</span>
              <span id="adr-hl-count" class="hl-count-pill">0</span>
            </button>
          </div>
          <button class="modal-close-btn" onclick="closeModal('adr-modal')">
            <span class="material-symbols-outlined">close</span>
          </button>
        </div>
      </div>
      <div id="adr-modal-content" class="md-rendered" style="font-size:13px;">
        Loading decisions...
      </div>
    </div>
  </div>

  <!-- SLIDE-OVER HIGHLIGHTS SIDEBAR (KEY TERMS GLOSSARY PATTERN) -->
  <aside id="highlights-drawer" class="hl-drawer" aria-label="Highlights Sidebar">
    <div class="hl-drawer-header">
      <div style="display:flex; align-items:center; gap:8px;">
        <span class="material-symbols-outlined" style="font-size:18px; color:var(--primary-container);">format_ink_highlighter</span>
        <span style="font-family:var(--font-headline); font-size:14px; font-weight:800; text-transform:uppercase; letter-spacing:0.04em;">Highlights</span>
        <span id="hl-drawer-count" class="hl-count-pill">0</span>
      </div>
      <div style="display:flex; align-items:center; gap:6px;">
        <button type="button" id="hl-drawer-clear-btn" class="btn-ghost" style="padding:3px 7px; font-size:10px; color:var(--secondary);" onclick="clearActiveHighlights(activeHighlightsSidebarSurface)" title="Clear all highlights on this surface">Clear All</button>
        <button type="button" class="modal-close-btn" onclick="closeHighlightsSidebar()" title="Close Highlights Sidebar (Esc)">
          <span class="material-symbols-outlined" style="font-size:16px;">close</span>
        </button>
      </div>
    </div>
    <div class="hl-drawer-filters">
      <input type="text" id="hl-drawer-search" class="hl-drawer-search" placeholder="Filter highlights by text..." oninput="renderHighlightsSidebar()" />
      <div class="hl-filter-pills">
        <button type="button" class="hl-filter-pill active" data-hl-filter="all" onclick="setHighlightsFilter('all')">All</button>
        <button type="button" class="hl-filter-pill" data-hl-filter="yellow" onclick="setHighlightsFilter('yellow')"><span class="hl-swatch-btn yellow" style="width:9px; height:9px; pointer-events:none;"></span> Yellow</button>
        <button type="button" class="hl-filter-pill" data-hl-filter="emerald" onclick="setHighlightsFilter('emerald')"><span class="hl-swatch-btn emerald" style="width:9px; height:9px; pointer-events:none;"></span> Emerald</button>
        <button type="button" class="hl-filter-pill" data-hl-filter="cyan" onclick="setHighlightsFilter('cyan')"><span class="hl-swatch-btn cyan" style="width:9px; height:9px; pointer-events:none;"></span> Cyan</button>
      </div>
    </div>
    <div id="hl-drawer-list" class="hl-drawer-body"></div>
  </aside>

  <!-- NEW PROJECT WORKSPACE MODAL -->
  <div id="new-project-modal" class="modal-overlay">
    <div class="modal-box">
      <div class="modal-header">
        <h3 style="font-family:var(--font-headline); font-size:18px; font-weight:700;">Start a new course</h3>
        <button class="modal-close-btn" onclick="closeModal('new-project-modal')" aria-label="Close">
          <span class="material-symbols-outlined">close</span>
        </button>
      </div>
      <form onsubmit="handleCreateProject(event)">
        <div class="form-group">
          <label class="form-label" for="new-project-starter">Course</label>
          <select id="new-project-starter" class="form-input" onchange="toggleNewProjectTrackVisibility()">
            <option value="">System Design (354 topics, most complete)</option>
          </select>
          <p id="new-project-starter-summary" class="form-help"></p>
        </div>
        <div class="form-group" id="new-project-track-group">
          <label class="form-label" for="new-project-track">System Design track</label>
          <select id="new-project-track" class="form-input">
            <option value="full-mastery">Full course: all 50 modules (354 topics)</option>
            <option value="system-design-fundamentals">System Design Fundamentals (50 topics)</option>
            <option value="low-level-design">Low-Level Design (107 topics)</option>
            <option value="high-level-design">High-Level Design (147 topics)</option>
            <option value="mobile-system-design">Mobile System Design (89 topics)</option>
            <option value="interview-sprint">Interview sprint: core distributed systems</option>
            <option value="distributed-systems">Distributed systems and storage</option>
            <option value="mobile-offline">Mobile and offline-first systems</option>
          </select>
        </div>
        <div class="form-group">
          <label class="form-label" for="new-project-name">Project name</label>
          <input type="text" id="new-project-name" class="form-input" placeholder="e.g. OS for semester 5" required />
        </div>
        <div class="form-group">
          <label class="form-label" for="new-project-path">Folder <span style="font-weight:400; opacity:0.7;">(optional)</span></label>
          <input type="text" id="new-project-path" class="form-input" placeholder="Defaults to your studio projects folder" />
        </div>
        <p class="form-help" style="margin-top:4px;">
          Want something that is not listed, or your own syllabus? Create the project, then run <code>/als-onboard</code> with a topic or a syllabus file in your agent.
        </p>
        <div style="display:flex; justify-content:flex-end; gap:8px; margin-top:20px; flex-wrap:wrap;">
          <button type="button" class="btn-ghost" onclick="closeModal('new-project-modal')">Cancel</button>
          <button type="submit" class="btn-primary">
            <span class="material-symbols-outlined" style="font-size:15px;">add</span>
            <span>Create project</span>
          </button>
        </div>
      </form>
    </div>
  </div>

  <!-- TOPIC PROGRESSION STATUS MODAL -->
  <div id="topic-status-modal" class="modal-overlay">
    <div class="modal-box" style="max-width:480px;">
      <div class="modal-header">
        <div style="display:flex; align-items:center; gap:8px;">
          <span class="material-symbols-outlined" style="font-size:22px; color:var(--primary-container);">tune</span>
          <div>
            <h3 style="font-family:var(--font-headline); font-size:16px; font-weight:800; text-transform:uppercase; color:var(--on-surface);">
              Topic Status
            </h3>
            <div id="status-modal-topic-title" style="font-family:var(--font-mono); font-size:11px; color:var(--on-surface-variant); margin-top:2px; word-break:break-word;"></div>
          </div>
        </div>
        <button class="modal-close-btn" onclick="closeModal('topic-status-modal')">
          <span class="material-symbols-outlined">close</span>
        </button>
      </div>
      <div style="padding:16px 0; display:flex; flex-direction:column; gap:12px;">
        <button type="button" class="status-option-btn" id="opt-status-verified" onclick="selectTopicStatus('verified')">
          <div style="display:flex; align-items:center; gap:12px; min-width:0;">
            <span class="material-symbols-outlined" style="color:#10b981; font-size:24px; flex-shrink:0;">check_circle</span>
            <div style="text-align:left; min-width:0;">
              <div class="status-option-title opt-title-verified" style="color:#10b981;">Done</div>
              <div class="status-option-desc">You passed the sign-off check; it is recorded in your progress</div>
            </div>
          </div>
          <span class="status-selected-pill verified" id="check-verified" style="display:none;">
            <span class="material-symbols-outlined" style="font-size:13px;">check</span>
            <span>CURRENT</span>
          </span>
        </button>

        <button type="button" class="status-option-btn" id="opt-status-in-progress" onclick="selectTopicStatus('in_progress')">
          <div style="display:flex; align-items:center; gap:12px; min-width:0;">
            <span class="material-symbols-outlined status-opt-active-icon" style="font-size:24px; flex-shrink:0;">pending</span>
            <div style="text-align:left; min-width:0;">
              <div class="status-option-title opt-title-active">Current topic</div>
              <div class="status-option-desc">What /als-teach will pick up next</div>
            </div>
          </div>
          <span class="status-selected-pill active" id="check-in-progress" style="display:none;">
            <span class="material-symbols-outlined" style="font-size:13px;">check</span>
            <span>CURRENT</span>
          </span>
        </button>

        <button type="button" class="status-option-btn" id="opt-status-not-started" onclick="selectTopicStatus('not_started')">
          <div style="display:flex; align-items:center; gap:12px; min-width:0;">
            <span class="material-symbols-outlined" style="color:var(--on-surface-variant); font-size:24px; flex-shrink:0;">radio_button_unchecked</span>
            <div style="text-align:left; min-width:0;">
              <div class="status-option-title opt-title-not-started" style="color:var(--on-surface);">Not started</div>
              <div class="status-option-desc">You have not studied this topic yet</div>
            </div>
          </div>
          <span class="status-selected-pill not-started" id="check-not-started" style="display:none;">
            <span class="material-symbols-outlined" style="font-size:13px;">check</span>
            <span>CURRENT</span>
          </span>
        </button>
      </div>

      <div id="status-reset-confirm-box" style="display:none; background:rgba(239,68,68,0.1); border:1.5px solid #ef4444; padding:12px; margin-top:8px;">
        <div style="display:flex; align-items:flex-start; gap:8px;">
          <span class="material-symbols-outlined" style="color:#ef4444; font-size:18px;">warning</span>
          <div style="font-size:12px; line-height:1.4;">
            <strong style="color:var(--on-surface);">Mark this topic as not done?</strong>
            <p style="margin:4px 0 8px 0; color:var(--on-surface-variant);">This removes its sign-off from your progress. Your notes and lesson are kept.</p>
            <div style="display:flex; gap:8px;">
              <button type="button" class="btn-primary" style="background:#ef4444; color:#fff; border-color:#dc2626;" onclick="executeConfirmedStatusChange()">Yes, change it</button>
              <button type="button" class="btn-ghost" onclick="cancelStatusConfirmation()">Cancel</button>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>

  <!-- SETTINGS MODAL -->
  <!-- ALS v5.0 STUDIO MODAL: BYOC wizard, pedagogy center, instructions editor, curriculum DAG, export -->
  <div id="als-studio-modal" class="modal-overlay">
    <div class="modal-box" style="max-width: 880px;">
      <div class="modal-header">
        <div style="display:flex; align-items:center; gap:8px;">
          <span class="material-symbols-outlined" style="font-size:20px; color:var(--primary-container);">auto_stories</span>
          <h3 style="font-family:var(--font-headline); font-size:16px; font-weight:700; text-transform:uppercase;">ALS v5 Studio</h3>
        </div>
        <button class="modal-close-btn" onclick="closeModal('als-studio-modal')">
          <span class="material-symbols-outlined">close</span>
        </button>
      </div>
      <div style="max-height:64vh; overflow-y:auto; padding-right:4px;">
        <div style="margin-bottom:16px; padding:12px; border:2px solid var(--border-color); background:var(--surface-container-low); border-radius:8px;">
          <div style="font-family:var(--font-headline); font-size:13px; font-weight:800; text-transform:uppercase; margin-bottom:8px;">Live CX Telemetry &amp; Drift Signals</div>
          <div id="als-telemetry-summary" style="font-family:var(--font-mono); font-size:11px; color:var(--on-surface-variant);">Loading telemetry...</div>
        </div>
        <div style="margin-bottom:16px; padding:12px; border:2px solid var(--border-color); background:var(--surface-container-low); border-radius:8px;">
          <div style="font-family:var(--font-headline); font-size:13px; font-weight:800; text-transform:uppercase; margin-bottom:8px;">BYOC Importer Wizard</div>
          <textarea id="als-byoc-source" class="form-input" rows="4" placeholder="Paste a single topic, bullet list, syllabus excerpt, or goal prompt..." style="width:100%; box-sizing:border-box;"></textarea>
          <div style="display:flex; gap:8px; flex-wrap:wrap; margin-top:8px;">
            <button type="button" class="btn-primary" onclick="alsAnalyzeByoc()"><span>Analyze Source</span></button>
            <select id="als-starter-select" class="form-input" style="max-width:280px;"></select>
            <button type="button" class="btn-ghost" onclick="alsPreviewStarter()"><span>Preview Starter Pack</span></button>
          </div>
          <div id="als-byoc-result" style="font-family:var(--font-mono); font-size:11px; color:var(--on-surface-variant); margin-top:8px; white-space:pre-wrap;">Paste a source, or pick a starter pack, then Analyze / Preview. Full DAG shaping runs in /als-onboard (als-curriculum-architect).</div>
          <div id="als-starter-result" style="font-family:var(--font-mono); font-size:11px; color:var(--on-surface-variant); margin-top:4px; white-space:pre-wrap;"></div>
        </div>
        <div style="margin-bottom:16px; padding:12px; border:2px solid var(--border-color); background:var(--surface-container-low); border-radius:8px;">
          <div style="font-family:var(--font-headline); font-size:13px; font-weight:800; text-transform:uppercase; margin-bottom:8px;">Pedagogy &amp; Delivery Control Center</div>
          <div id="als-ped-rationale" style="font-size:11px; color:var(--on-surface-variant); margin-bottom:8px;">Loading pedagogy profile...</div>
          <div style="display:grid; grid-template-columns:repeat(auto-fit,minmax(150px,1fr)); gap:8px;">
            <div class="form-group"><label class="form-label">Word band min</label><input type="number" id="als-ped-word-min" class="form-input" /></div>
            <div class="form-group"><label class="form-label">Word band max</label><input type="number" id="als-ped-word-max" class="form-input" /></div>
            <div class="form-group"><label class="form-label">Max para words</label><input type="number" id="als-ped-para" class="form-input" /></div>
            <div class="form-group"><label class="form-label">Min visuals</label><input type="number" id="als-ped-visuals" class="form-input" /></div>
            <div class="form-group"><label class="form-label">Jargon policy</label><select id="als-ped-jargon" class="form-input"><option value="unpack-everything">Unpack everything</option><option value="domain-novelties-only">Domain novelties only</option><option value="acronyms-only">Acronyms only</option><option value="none-minimalist">None (minimalist)</option></select></div>
            <div class="form-group"><label class="form-label">Verification</label><select id="als-ped-verification" class="form-input"><option value="autonomous-reflection">Autonomous reflection</option><option value="socratic-probe">Socratic probe</option><option value="interview-grill">Interview grill</option><option value="practical-micro-task">Practical micro-task</option><option value="zero-gate-reading">Zero-gate reading</option></select></div>
            <div class="form-group"><label class="form-label">Default widget</label><select id="als-ped-widget" class="form-input"><option value="fault-injection-simulator">Fault-injection simulator</option><option value="interactive-code-workbench">Code workbench</option><option value="parameter-intuition-sandbox">Parameter sandbox</option><option value="step-through-execution-tracer">Step-through tracer</option><option value="branching-scenario-simulator">Branching scenario</option><option value="diagram-only">Diagram only</option><option value="none-calm-reader">None (calm reader)</option></select></div>
            <div class="form-group"><label class="form-label">Theme</label><select id="als-ped-theme" class="form-input"><option value="slate-clean">Slate Clean</option><option value="editorial-paper">Editorial Paper</option><option value="midnight-neon">Midnight Neon</option><option value="nordic-frost">Nordic Frost</option><option value="warm-amber">Warm Amber</option><option value="solarized-ink">Solarized Ink</option><option value="forest-zen">Forest Zen</option></select></div>
            <div class="form-group"><label class="form-label">Typography</label><select id="als-ped-typo" class="form-input"><option value="technical-sans">Technical Sans</option><option value="editorial-serif">Editorial Serif</option><option value="focus-readable">Focus Readable</option></select></div>
          </div>
          <div style="display:flex; gap:8px; align-items:center; margin-top:8px;">
            <button type="button" class="btn-primary" onclick="alsSavePedagogy()"><span>Save Pedagogy Defaults</span></button>
            <span id="als-ped-status" style="font-family:var(--font-mono); font-size:11px; color:var(--on-surface-variant);"></span>
          </div>
        </div>
        <div style="margin-bottom:16px; padding:12px; border:2px solid var(--border-color); background:var(--surface-container-low); border-radius:8px;">
          <div style="font-family:var(--font-headline); font-size:13px; font-weight:800; text-transform:uppercase; margin-bottom:8px;">Custom Instructions Editor</div>
          <div style="display:flex; gap:6px; flex-wrap:wrap; margin-bottom:8px;">
            <button type="button" class="btn-ghost" onclick="alsInsertInstruction('project','## Global')"><span>+ Global</span></button>
            <button type="button" class="btn-ghost" onclick="alsInsertInstruction('project','## Curriculum &amp; Pacing')"><span>+ Curriculum</span></button>
            <button type="button" class="btn-ghost" onclick="alsInsertInstruction('project','## Lesson Crafter')"><span>+ Lesson Crafter</span></button>
            <button type="button" class="btn-ghost" onclick="alsInsertInstruction('project','## Visuals &amp; Formatting')"><span>+ Visuals</span></button>
            <button type="button" class="btn-ghost" onclick="alsInsertInstruction('project','## Verification &amp; Sounding Board')"><span>+ Verification</span></button>
            <button type="button" class="btn-ghost" onclick="alsInsertInstruction('project','## Study Notes')"><span>+ Study Notes</span></button>
          </div>
          <label class="form-label">Project INSTRUCTIONS.md</label>
          <textarea id="als-inst-project" class="form-input" rows="6" style="width:100%; box-sizing:border-box; font-family:var(--font-mono); font-size:11px;"></textarea>
          <div style="margin:6px 0;"><button type="button" class="btn-ghost" onclick="alsSaveInstructions('project')"><span>Save Project Instructions</span></button></div>
          <label class="form-label">Global USER-INSTRUCTIONS.md (~/.learning-studio)</label>
          <textarea id="als-inst-global" class="form-input" rows="5" style="width:100%; box-sizing:border-box; font-family:var(--font-mono); font-size:11px;"></textarea>
          <div style="margin:6px 0;"><button type="button" class="btn-ghost" onclick="alsSaveInstructions('global')"><span>Save Global Instructions</span></button></div>
          <div id="als-inst-status" style="font-family:var(--font-mono); font-size:11px; color:var(--on-surface-variant);"></div>
        </div>
        <div style="margin-bottom:16px; padding:12px; border:2px solid var(--border-color); background:var(--surface-container-low); border-radius:8px;">
          <div style="font-family:var(--font-headline); font-size:13px; font-weight:800; text-transform:uppercase; margin-bottom:8px;">Curriculum DAG</div>
          <div id="als-dag-meta" style="font-family:var(--font-mono); font-size:11px; color:var(--on-surface-variant); margin-bottom:8px;"></div>
          <div id="als-dag" style="overflow:auto;"></div>
        </div>
        <div style="padding:12px; border:2px solid var(--border-color); background:var(--surface-container-low); border-radius:8px;">
          <div style="font-family:var(--font-headline); font-size:13px; font-weight:800; text-transform:uppercase; margin-bottom:8px;">Portable Export</div>
          <div style="display:flex; gap:8px; align-items:center; flex-wrap:wrap;">
            <select id="als-export-format" class="form-input" style="max-width:220px;"><option value="obsidian">Obsidian vault</option><option value="anki">Anki TSV deck</option><option value="static-course">Static HTML course</option></select>
            <button type="button" class="btn-primary" onclick="alsRunExport()"><span>Export Workspace</span></button>
          </div>
          <div id="als-export-status" style="font-family:var(--font-mono); font-size:11px; color:var(--on-surface-variant); margin-top:8px; white-space:pre-wrap;"></div>
        </div>
      </div>
    </div>
  </div>

  <div id="settings-modal" class="modal-overlay">
    <div class="modal-box">
      <div class="modal-header">
        <h3 style="font-family:var(--font-headline); font-size:16px; font-weight:700; text-transform:uppercase;">
          Studio Settings & Preferences
        </h3>
        <button class="modal-close-btn" onclick="closeModal('settings-modal')">
          <span class="material-symbols-outlined">close</span>
        </button>
      </div>
      <form onsubmit="handleSaveSettings(event)">
        <div class="form-group">
          <label class="form-label">Visual Theme Preset</label>
          <select id="settings-theme-preset" class="form-input" onchange="previewThemePreset(this.value)">
            <option value="slate-clean">Modern Slate (Tech Minimal Dark) [Default]</option>
            <option value="editorial-paper">Clean Editorial (Warm Cream &amp; Ink)</option>
            <option value="midnight-neon">Midnight Neon (High Contrast Dark)</option>
            <option value="nordic-frost">Nordic Frost (Clean Ice Blue)</option>
            <option value="warm-amber">Warm Amber (Classic Terminal)</option>
            <option value="solarized-ink">Solarized Ink (Warm Daylight)</option>
            <option value="forest-zen">Forest Zen (Botanical Calm)</option>
          </select>
        </div>
        <div class="form-group">
          <label class="form-label">Lesson Delivery Format</label>
          <div style="font-size:11px; font-family:var(--font-mono); color:var(--on-surface-variant); background:var(--surface-container-high); padding:6px 10px; border:1px solid var(--border-color); border-radius:3px;">
            Exclusively Interactive HTML (tactile failure simulators &amp; collision-aware inline popovers).
          </div>
        </div>
        <div class="form-group">
          <label class="form-label">Notes Storage Directory</label>
          <input type="text" id="settings-notes-dir" class="form-input" placeholder="notes" />
        </div>
        <div class="form-group" style="display:flex; align-items:center; gap:8px;">
          <input type="checkbox" id="settings-auto-notes" style="width:16px; height:16px;" />
          <label for="settings-auto-notes" style="font-size:12px; font-family:var(--font-body); cursor:pointer;">
            Automatically compile active-learning notes on topic verification
          </label>
        </div>

        <!-- Agentic Learning Studio Updates & Maintenance Section -->
        <div id="settings-updates-section" style="margin-top:16px; padding:12px; border:2px solid var(--border-color); background:var(--surface-container-low);">
          <div style="display:flex; align-items:center; justify-content:space-between; margin-bottom:6px;">
            <div>
              <div style="font-family:var(--font-headline); font-size:12px; font-weight:800; text-transform:uppercase; letter-spacing:0.02em;">
                Studio Updates &amp; Version
              </div>
              <div style="font-family:var(--font-mono); font-size:11px; color:var(--on-surface-variant); margin-top:2px;">
                Installed Version: <strong id="settings-installed-version" style="color:var(--on-primary-container); background:var(--primary-container); border:1px solid var(--border-color); padding:1px 6px; border-radius:3px; font-weight:700;">v5.3.3</strong>
              </div>
            </div>
            <button type="button" class="btn-ghost" id="btn-check-updates" onclick="checkForUpdates(true)" style="padding:4px 8px; font-size:10px; display:inline-flex; align-items:center; gap:4px;">
              <span class="material-symbols-outlined" id="update-spinner-icon" style="font-size:13px;">sync</span>
              <span>Check for Updates</span>
            </button>
          </div>
          <div id="settings-update-status" style="font-family:var(--font-mono); font-size:11px; color:var(--on-surface-variant); line-height:1.4;">
            Updates are strictly on-demand. All user progress, notes, and mastery logs are preserved during updates.
          </div>
          <div id="settings-update-command-box" style="margin-top:8px; display:none;">
            <div style="display:flex; align-items:center; gap:6px; background:var(--surface-container-high); border:1px solid var(--border-color); padding:4px 8px;">
              <code id="settings-update-cmd" style="font-family:var(--font-mono); font-size:10.5px; font-weight:700; color:var(--primary); overflow-x:auto; white-space:nowrap; flex:1; scrollbar-width:none;">als update</code>
              <button type="button" class="btn-ghost" style="padding:2px 6px; font-size:10px;" onclick="copyUpdateCommand(this)">Copy</button>
            </div>
          </div>
        </div>
        <div style="display:flex; justify-content:flex-end; gap:8px; margin-top:20px;">
          <button type="button" class="btn-ghost" onclick="closeModal('settings-modal')">
            <span class="material-symbols-outlined" style="font-size:14px;">close</span>
            <span>Cancel</span>
          </button>
          <button type="submit" class="btn-primary">
            <span class="material-symbols-outlined" style="font-size:15px;">save</span>
            <span>Save Settings</span>
          </button>
        </div>
      </form>
    </div>
  </div>

  <!-- KEYBOARD SHORTCUTS HUD MODAL -->
  <div id="shortcuts-modal" class="modal-overlay">
    <div class="modal-box" style="max-width: 580px;">
      <div class="modal-header">
        <div style="display:flex; align-items:center; gap:8px;">
          <span class="material-symbols-outlined" style="font-size:20px; color:var(--primary-container);">keyboard</span>
          <h3 style="font-family:var(--font-headline); font-size:16px; font-weight:700; text-transform:uppercase;">
            Keyboard Shortcuts &amp; Ergonomics
          </h3>
        </div>
        <button class="modal-close-btn" onclick="closeModal('shortcuts-modal')">
          <span class="material-symbols-outlined">close</span>
        </button>
      </div>

      <div style="font-family:var(--font-mono); font-size:11px; color:var(--on-surface-variant); margin-bottom:16px;">
        Tactile keybindings designed for rapid flow and distraction-free study.
      </div>

      <div class="shortcut-group">
        <div class="shortcut-group-title">Global Navigation</div>
        <div class="shortcut-row">
          <span class="shortcut-desc">Open / Close this shortcuts HUD</span>
          <div class="shortcut-keys"><kbd>?</kbd></div>
        </div>
        <div class="shortcut-row">
          <span class="shortcut-desc">Focus curriculum search input</span>
          <div class="shortcut-keys"><kbd>/</kbd></div>
        </div>
        <div class="shortcut-row">
          <span class="shortcut-desc">Switch top-level tabs (Projects / Syllabus / Revision)</span>
          <div class="shortcut-keys"><kbd>1</kbd> <kbd>2</kbd> <kbd>3</kbd></div>
        </div>
        <div class="shortcut-row">
          <span class="shortcut-desc">Dismiss open modal or active dialog</span>
          <div class="shortcut-keys"><kbd>Esc</kbd></div>
        </div>
      </div>

      <div class="shortcut-group">
        <div class="shortcut-group-title">Lesson &amp; Simulator Dialog</div>
        <div class="shortcut-row">
          <span class="shortcut-desc">Toggle borderless theater fullscreen</span>
          <div class="shortcut-keys"><kbd>F</kbd></div>
        </div>
        <div class="shortcut-row">
          <span class="shortcut-desc">Exit lesson dialog back to syllabus</span>
          <div class="shortcut-keys"><kbd>Esc</kbd></div>
        </div>
      </div>

      <div class="shortcut-group" style="margin-bottom:0;">
        <div class="shortcut-group-title">Review (spaced recall)</div>
        <div class="shortcut-row">
          <span class="shortcut-desc">Reveal defended invariant &amp; sizing math</span>
          <div class="shortcut-keys"><kbd>Space</kbd></div>
        </div>
        <div class="shortcut-row">
          <span class="shortcut-desc">Rate retention interval (Needs Review / Good / Mastered)</span>
          <div class="shortcut-keys"><kbd>1</kbd> <kbd>2</kbd> <kbd>3</kbd></div>
        </div>
      </div>
    </div>
  </div>

  <!-- ZERO-DEPENDENCY CLIENT LOGIC -->
  <script>
    let globalStatus = null;
    let projectsData = null;
    let revisionsData = { revisions: [], totalRevisions: 0, dueCount: 0, masteredCount: 0, learningCount: 0, needsReviewCount: 0 };
    let revisionsList = [];
    let currentRevisionIdx = 0;
    let revisionRevealed = false;
    let trapRevealed = false;
    let revisionFilter = 'all';
    let revisionSearchQuery = '';
    let revisionViewMode = 'card';
    let currentTopicFilter = 'all';
    let currentTierFilter = 'all';
    let currentTrackFilter = 'all';
    let currentViewMode = 'standard';
    let currentSearchTerm = '';
    let currentActiveArtifact = '';
    let activeNoteRelPath = '';
    let noteInEditMode = false;

    // Canonical Curriculum Tiers Registry & Track Definitions
    const CANONICAL_TIERS = {
      'tier.0': {
        code: 'T0',
        name: 'Tier 0 — High-Level Design (HLD) Building Blocks',
        subtitle: 'Network transport, database transactions, caching, storage & async worker foundations',
        level: 'PREREQUISITES',
        color: 'var(--primary-container)',
        textColor: 'var(--on-primary-container)'
      },
      'tier.1': {
        code: 'T1',
        name: 'Tier 1 — Low-Level Design (LLD) & In-Process Architecture',
        subtitle: 'Domain entities, ownership, SOLID patterns, concurrency & in-process isolation',
        level: 'SINGLE-NODE LLD',
        color: '#dc2626',
        textColor: '#ffffff'
      },
      'tier.2': {
        code: 'T2',
        name: 'Tier 2 — High-Level Design (HLD) & Distributed Systems',
        subtitle: 'Scalability, partitioning, replication, consensus (Raft/Paxos) & fault tolerance',
        level: 'DISTRIBUTED SCALE',
        color: '#0055ff',
        textColor: '#ffffff'
      },
      'tier.3': {
        code: 'T3',
        name: 'Tier 3 — Mobile & Offline-First Systems',
        subtitle: 'Local-first persistence, delta sync engines, CRDTs, battery & bandwidth invariants',
        level: 'EDGE & OFFLINE',
        color: '#059669',
        textColor: '#ffffff'
      },
      'tier.4': {
        code: 'T4',
        name: 'Tier 4 — Production Architecture Reviews & ADR Defenses',
        subtitle: 'Failure injection, board-level trade-off defense, ADR portfolios & synthesis',
        level: 'SYNTHESIS & DEFENSE',
        color: '#7c3aed',
        textColor: '#ffffff'
      }
    };

    const CANONICAL_TRACKS = {
      'interview-sprint': ['0.1', '0.2', '0.3', '0.4', '0.5', '1.1', '1.2', '1.3', '2.1', '2.2', '2.3', '2.4', '2.5', '2.7', '2.10'],
      'distributed-core': ['tier.0', 'tier.2'],
      'mobile-offline': ['tier.0', 'tier.3']
    };

    function getTierMeta(tierId) {
      if (CANONICAL_TIERS[tierId]) return CANONICAL_TIERS[tierId];
      const numMatch = (tierId || '').match(/\d+/);
      const num = numMatch ? numMatch[0] : '';
      const key = `tier.${num}`;
      if (CANONICAL_TIERS[key]) return CANONICAL_TIERS[key];
      return {
        code: `T${num || '?'}`,
        name: (tierId || 'Tier').replace('tier.', 'Tier ').toUpperCase() + ' — Infrastructure Mechanics',
        subtitle: 'Curriculum learning track tier',
        level: 'CUSTOM TIER',
        color: 'var(--primary-container)',
        textColor: 'var(--on-primary-container)'
      };
    }

    function setTierFilter(tierId, btn) {
      currentTierFilter = tierId;
      document.querySelectorAll('.tier-jump-btn').forEach(b => {
        b.classList.toggle('active', b.getAttribute('data-tier') === tierId);
      });
      if (globalStatus?.manifest) {
        renderCurriculum(globalStatus.manifest);
      }
    }

    function setTrackFilter(trackKey) {
      currentTrackFilter = trackKey;
      if (globalStatus?.manifest) {
        renderCurriculum(globalStatus.manifest);
      }
    }

    function setViewMode(mode) {
      currentViewMode = mode;
      const btnStd = document.getElementById('btn-view-standard');
      const btnCmp = document.getElementById('btn-view-compact');
      const container = document.getElementById('curriculum-tree-container');
      if (btnStd) btnStd.classList.toggle('active', mode === 'standard');
      if (btnCmp) btnCmp.classList.toggle('active', mode === 'compact');
      if (container) container.classList.toggle('compact-grid-mode', mode === 'compact');
      showToast(`View: ${mode === 'compact' ? 'Compact Index Grid' : 'Detailed Syllabus'}`);
    }

    // Tactile Bauhaus Toast
    function showToast(msg, duration = 2400) {
      const t = document.getElementById('studio-toast');
      if (!t) return;
      t.innerHTML = `<span class="material-symbols-outlined" style="font-size:16px; margin-right:6px; color:#1a1a1a;">check_circle</span><span>${msg}</span>`;
      t.style.display = 'inline-flex';
      t.style.alignItems = 'center';
      t.style.opacity = '1';
      clearTimeout(t._timer);
      t._timer = setTimeout(() => {
        t.style.opacity = '0';
        setTimeout(() => { t.style.display = 'none'; }, 200);
      }, duration);
    }

    // Forward-Assisted UX Helpers
    function openShortcutsModal() {
      openModal('shortcuts-modal');
    }

    async function copyAgentCommand(cmd) {
      try {
        if (navigator.clipboard && navigator.clipboard.writeText) {
          await navigator.clipboard.writeText(cmd);
        } else {
          const ta = document.createElement('textarea');
          ta.value = cmd;
          ta.style.position = 'fixed';
          ta.style.opacity = '0';
          document.body.appendChild(ta);
          ta.select();
          document.execCommand('copy');
          document.body.removeChild(ta);
        }
        showToast(`Copied: ${cmd}`);
      } catch (err) {
        showToast(`Command: ${cmd}`);
      }
    }

    async function copyNoteMarkdown() {
      const editBody = document.getElementById('note-edit-body');
      const val = editBody ? editBody.value : '';
      if (!val) {
        showToast('No note content to copy');
        return;
      }
      await copyAgentCommand(val);
      showToast('Note Markdown copied to clipboard');
    }

    function applySearchTag(tag) {
      const inp = document.getElementById('curriculum-search');
      if (inp) {
        inp.value = tag;
        handleSearch(tag);
        inp.focus();
      }
    }

    // Artifact-Grade Client Markdown Renderer (Block-Level Notion Tokenizer)
    function renderMarkdown(md) {
      if (!md) return '';
      let src = md.replace(/\r\n/g, '\n').replace(/\r/g, '\n');

      // 1. Extract Code Blocks first to protect diagrams and code from formatting
      const codeBlocks = [];
      src = src.replace(/```([a-z0-9_-]*)\n([\s\S]*?)```/g, function(match, lang, code) {
        const id = '__CODE_BLOCK_' + codeBlocks.length + '__';
        codeBlocks.push({ lang: (lang || '').trim().toLowerCase(), code: code });
        return id;
      });

      const lines = src.split('\n');
      const out = [];
      let i = 0;

      function formatInline(text) {
        if (!text) return '';
        return text
          .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
          .replace(/`([^`]+)`/g, '<code class="notion-inline-code">$1</code>')
          .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
          .replace(/\*([^*]+)\*/g, '<em>$1</em>')
          .replace(/~~([^~]+)~~/g, '<del>$1</del>')
          .replace(/\[([^\]]+)\]\(([^)]+)\)/g, '<a href="$2" target="_blank" rel="noopener" class="notion-link">$1</a>');
      }

      while (i < lines.length) {
        const line = lines[i];
        const trimmed = line.trim();

        // Empty line
        if (!trimmed) {
          i++;
          continue;
        }

        // Code block placeholder
        if (trimmed.startsWith('__CODE_BLOCK_') && trimmed.endsWith('__')) {
          out.push(trimmed);
          i++;
          continue;
        }

        // Horizontal Rule
        if (/^(---|___|\*\*\*)$/.test(trimmed)) {
          out.push('<hr class="notion-hr" />');
          i++;
          continue;
        }

        // Headings
        if (/^#{1,6}\s/.test(trimmed)) {
          const match = trimmed.match(/^(#{1,6})\s+(.*)$/);
          if (match) {
            const level = match[1].length;
            const text = formatInline(match[2]);
            out.push('<h' + level + ' class="notion-h' + level + '">' + text + '</h' + level + '>');
            i++;
            continue;
          }
        }

        // GitHub/Notion Callout Alert: > [!TYPE]
        if (/^>\s*\[!(IMPORTANT|NOTE|WARNING|TIP|CAUTION|DANGER|INVARIANT|MECHANISM|IDEA)\]/i.test(trimmed)) {
          const alertMatch = trimmed.match(/^>\s*\[!(IMPORTANT|NOTE|WARNING|TIP|CAUTION|DANGER|INVARIANT|MECHANISM|IDEA)\]\s*(.*)$/i);
          const alertType = (alertMatch[1] || 'NOTE').toUpperCase();
          const alertTitle = (alertMatch[2] || '').trim();
          let alertContent = [];
          i++;
          while (i < lines.length && /^>/.test(lines[i].trim())) {
            alertContent.push(lines[i].trim().replace(/^>\s?/, ''));
            i++;
          }
          let icon = 'info';
          let cls = 'alert-note';
          if (['IMPORTANT', 'DANGER', 'CAUTION'].includes(alertType)) { icon = 'crisis_alert'; cls = 'alert-important'; }
          else if (alertType === 'WARNING') { icon = 'warning'; cls = 'alert-warning'; }
          else if (['TIP', 'INVARIANT', 'MECHANISM'].includes(alertType)) { icon = 'verified'; cls = 'alert-tip'; }
          else if (alertType === 'IDEA') { icon = 'lightbulb'; cls = 'alert-idea'; }

          const escTitleAttr = alertTitle.replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
          const contentHtml = '<div class="callout-content" style="font-size:13px; line-height:1.8;">' + alertContent.map(l => formatInline(l)).join('<br />') + '</div>';
          if (alertType === 'NOTE' && alertTitle) {
            out.push('<details class="callout-alert ' + cls + '" data-alert-type="' + alertType + '" data-alert-title="' + escTitleAttr + '"><summary class="callout-header"><span class="material-symbols-outlined" style="font-size:16px;">' + icon + '</span><span>' + formatInline(alertTitle) + '</span></summary>' + contentHtml + '</details>');
          } else {
            const headerHtml = alertTitle
              ? '<div class="callout-header"><span class="material-symbols-outlined" style="font-size:16px;">' + icon + '</span><span>' + formatInline(alertTitle) + '</span></div>'
              : '';
            out.push('<div class="callout-alert ' + cls + '" data-alert-type="' + alertType + '" data-alert-title="' + escTitleAttr + '">' + headerHtml + contentHtml + '</div>');
          }
          continue;
        }

        // Standard Blockquote
        if (/^>/.test(trimmed)) {
          const quoteLines = [];
          while (i < lines.length && /^>/.test(lines[i].trim())) {
            quoteLines.push(lines[i].trim().replace(/^>\s?/, ''));
            i++;
          }
          const formattedQuote = quoteLines.map(l => formatInline(l)).join('<br />');
          const rawJoined = quoteLines.join(' ');
          if (rawJoined.includes('Hierarchy') || rawJoined.includes('Depth') || rawJoined.includes('Format')) {
            out.push('<div class="lead-meta">' + formattedQuote + '</div>');
          } else {
            out.push('<blockquote class="notion-quote">' + formattedQuote + '</blockquote>');
          }
          continue;
        }

        // GFM Table: line contains '|' and next line is delimiter row
        if (line.includes('|') && i + 1 < lines.length && /^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)+\|?\s*$/.test(lines[i + 1])) {
          const headerLine = line;
          const tableRows = [];
          i += 2; // skip header & delimiter
          while (i < lines.length && (lines[i].includes('|') || (tableRows.length > 0 && lines[i].trim() !== '' && !lines[i].trim().startsWith('#') && !lines[i].trim().startsWith('__CODE_BLOCK_') && !lines[i].trim().startsWith('>')))) {
            if (lines[i].includes('|')) {
              tableRows.push(lines[i]);
            } else if (tableRows.length > 0) {
              tableRows[tableRows.length - 1] += ' ' + lines[i].trim();
            }
            i++;
          }

          const parseCols = (l) => {
            let trimmedLine = l.trim();
            if (trimmedLine.startsWith('|')) trimmedLine = trimmedLine.slice(1);
            if (trimmedLine.endsWith('|')) trimmedLine = trimmedLine.slice(0, -1);
            return trimmedLine.split('|').map(c => c.trim());
          };

          const headers = parseCols(headerLine);
          const thHtml = headers.map(h => '<th>' + formatInline(h) + '</th>').join('');
          let tbodyHtml = '';
          tableRows.forEach(r => {
            const cells = parseCols(r);
            while (cells.length < headers.length) {
              cells.push('');
            }
            const tdHtml = cells.map(c => '<td>' + formatInline(c) + '</td>').join('');
            tbodyHtml += '<tr>' + tdHtml + '</tr>';
          });

          out.push('<div class="table-responsive-wrapper"><table class="notion-table"><thead><tr>' + thHtml + '</tr></thead><tbody>' + tbodyHtml + '</tbody></table></div>');
          continue;
        }

        // Task list / Checklist: - [ ] or - [x]
        if (/^-\s+\[([ xX])\]\s+(.*)$/.test(trimmed)) {
          const taskItems = [];
          while (i < lines.length && /^-\s+\[([ xX])\]\s+(.*)$/.test(lines[i].trim())) {
            const m = lines[i].trim().match(/^-\s+\[([ xX])\]\s+(.*)$/);
            const checked = m[1].toLowerCase() === 'x';
            taskItems.push('<li class="notion-task-item ' + (checked ? 'checked' : '') + '"><input type="checkbox" ' + (checked ? 'checked' : '') + ' onchange="toggleNoteTaskCheckbox(' + i + ', this.checked)" class="notion-checkbox" style="cursor:pointer;" /><span>' + formatInline(m[2]) + '</span></li>');
            i++;
          }
          out.push('<ul class="notion-task-list">' + taskItems.join('') + '</ul>');
          continue;
        }

        // Unordered List
        if (/^[-*+]\s+(.*)$/.test(trimmed)) {
          const listItems = [];
          while (i < lines.length && /^[-*+]\s+(.*)$/.test(lines[i].trim()) && !/^-\s+\[[ xX]\]/.test(lines[i].trim())) {
            const m = lines[i].trim().match(/^[-*+]\s+(.*)$/);
            listItems.push('<li>' + formatInline(m[1]) + '</li>');
            i++;
          }
          out.push('<ul class="notion-bullet-list">' + listItems.join('') + '</ul>');
          continue;
        }

        // Ordered List
        if (/^\d+\.\s+(.*)$/.test(trimmed)) {
          const listItems = [];
          while (i < lines.length && /^\d+\.\s+(.*)$/.test(lines[i].trim())) {
            const m = lines[i].trim().match(/^\d+\.\s+(.*)$/);
            listItems.push('<li>' + formatInline(m[1]) + '</li>');
            i++;
          }
          out.push('<ol class="notion-ordered-list">' + listItems.join('') + '</ol>');
          continue;
        }

        // Normal Paragraph (consume lines until blank line or block start)
        const paraLines = [];
        while (
          i < lines.length &&
          lines[i].trim() !== '' &&
          !/^#{1,6}\s/.test(lines[i].trim()) &&
          !lines[i].trim().startsWith('__CODE_BLOCK_') &&
          !/^>/.test(lines[i].trim()) &&
          !/^[-*+]\s/.test(lines[i].trim()) &&
          !/^\d+\.\s/.test(lines[i].trim()) &&
          !(lines[i].includes('|') && i + 1 < lines.length && /^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)+\|?\s*$/.test(lines[i + 1]))
        ) {
          paraLines.push(lines[i].trim());
          i++;
        }
        out.push('<p class="notion-p">' + formatInline(paraLines.join(' ')) + '</p>');
      }

      let finalHtml = out.join('\n');

      // Re-insert Code Blocks with artifact styling
      codeBlocks.forEach((cb, idx) => {
        const id = '__CODE_BLOCK_' + idx + '__';
        let blockHtml = '';
        const safeCode = cb.code.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
        const rawTrimmed = cb.code.trim();
        const attrSrc = rawTrimmed.replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
        if (cb.lang === 'mermaid') {
          let mmdTitle = 'DIAGRAM';
          const titleMatch = rawTrimmed.match(/^(?:%%\s*title:\s*|accTitle:\s*)(.+)$/im);
          if (titleMatch && titleMatch[1].trim()) {
            mmdTitle = titleMatch[1].trim();
          }
          const escMmdTitle = mmdTitle.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
          blockHtml = `<div class="mermaid-diagram-box" contenteditable="false" data-lang="mermaid" data-mermaid-src="${attrSrc}">
            <div class="diagram-header">
              <span style="display:flex; align-items:center; gap:6px;">
                <span class="material-symbols-outlined" style="font-size:14px;">account_tree</span>
                <span>${escMmdTitle}</span>
              </span>
              <div style="display:flex; align-items:center; gap:6px;">
                <button type="button" class="code-copy-btn" onclick="copyMermaidSource(this)" title="Copy Mermaid source">
                  <span class="material-symbols-outlined" style="font-size:13px;">content_copy</span>
                </button>
              </div>
            </div>
            <div class="mermaid-render-target"></div>
          </div>`;
        } else if (cb.lang === 'ascii' || cb.lang === 'diagram' || cb.code.includes('+---') || (cb.lang === 'text' && cb.code.includes('|'))) {
          blockHtml = `<div class="diagram-box" data-lang="${cb.lang || 'text'}">
            <div class="diagram-header">
              <span style="display:flex; align-items:center; gap:6px;">
                <span class="material-symbols-outlined" style="font-size:14px;">memory</span>
                <span>HARDWARE &amp; BUFFER STATE TRACE</span>
              </span>
              <span style="font-size:10px; opacity:0.8;">ASCII Diagram</span>
            </div>
            <pre><code>${safeCode.trim()}</code></pre>
          </div>`;
        } else {
          blockHtml = `<div class="code-block-container" data-lang="${cb.lang || 'text'}">
            <div class="code-block-header">
              <span style="display:flex; align-items:center; gap:6px;">
                <span class="material-symbols-outlined" style="font-size:14px;">terminal</span>
                <span>${(cb.lang || 'CODE').toUpperCase()}</span>
              </span>
              <button type="button" class="code-copy-btn" onclick="navigator.clipboard.writeText(this.closest('.code-block-container').querySelector('code').innerText); showToast('Code copied');" title="Copy code">
                <span class="material-symbols-outlined" style="font-size:13px;">content_copy</span>
              </button>
            </div>
            <pre><code>${safeCode.trim()}</code></pre>
          </div>`;
        }
        finalHtml = finalHtml.replace(id, blockHtml);
      });

      return finalHtml;
    }

    // Mermaid Flowchart Engine (Offline-Safe Built-in SVG + Progressive Mermaid.js Upgrade)
    let mermaidLoaderPromise = null;
    function ensureMermaidLoaded() {
      if (window.mermaid) return Promise.resolve(window.mermaid);
      if (mermaidLoaderPromise) return mermaidLoaderPromise;
      mermaidLoaderPromise = new Promise((resolve) => {
        try {
          const s = document.createElement('script');
          s.src = 'https://cdn.jsdelivr.net/npm/mermaid@10/dist/mermaid.min.js';
          s.async = true;
          s.onload = () => {
            try {
              const isDark = document.documentElement.classList.contains('dark');
              window.mermaid.initialize({ startOnLoad: false, theme: isDark ? 'dark' : 'default', securityLevel: 'loose' });
              resolve(window.mermaid);
            } catch (e) { resolve(null); }
          };
          s.onerror = () => resolve(null);
          document.head.appendChild(s);
          setTimeout(() => resolve(window.mermaid || null), 2500);
        } catch (e) {
          resolve(null);
        }
      });
      return mermaidLoaderPromise;
    }

    function copyMermaidSource(btn) {
      const box = btn?.closest('.mermaid-diagram-box');
      const src = box?.getAttribute('data-mermaid-src') || '';
      if (src) copyAgentCommand(src);
    }

    function renderMermaidSvgFallback(src) {
      const lines = String(src || '').split('\n').map(l => l.trim()).filter(l => l && !l.startsWith('%%'));
      const isLR = /flowchart\s+LR|graph\s+LR/i.test(lines[0] || '');
      const nodesMap = new Map();
      const edges = [];

      const parseNodeToken = (tok) => {
        const clean = tok.trim();
        let m;
        if ((m = clean.match(/^([A-Za-z0-9_-]+)\s*\[([^\]]+)\]/))) return { id: m[1], label: m[2].replace(/["']/g, ''), shape: 'rect' };
        if ((m = clean.match(/^([A-Za-z0-9_-]+)\s*\{([^}]+)\}/))) return { id: m[1], label: m[2].replace(/["']/g, ''), shape: 'diamond' };
        if ((m = clean.match(/^([A-Za-z0-9_-]+)\s*\(\(([^)]+)\)\)/))) return { id: m[1], label: m[2].replace(/["']/g, ''), shape: 'circle' };
        if ((m = clean.match(/^([A-Za-z0-9_-]+)\s*\(([^)]+)\)/))) return { id: m[1], label: m[2].replace(/["']/g, ''), shape: 'round' };
        if ((m = clean.match(/^([A-Za-z0-9_-]+)$/))) return { id: m[1], label: m[1], shape: 'rect' };
        return null;
      };

      const ensureNode = (info) => {
        if (!info) return null;
        if (!nodesMap.has(info.id)) {
          nodesMap.set(info.id, info);
        } else if (info.label !== info.id) {
          nodesMap.set(info.id, info);
        }
        return info.id;
      };

      lines.forEach(line => {
        if (/^(flowchart|graph|sequenceDiagram|subgraph|end)\b/i.test(line)) return;
        const edgeMatch = line.match(/^(.+?)\s*(?:-->|-.->|==>|->)\s*(?:\|([^|]+)\|)?\s*(.+)$/);
        if (edgeMatch) {
          const from = ensureNode(parseNodeToken(edgeMatch[1]));
          const to = ensureNode(parseNodeToken(edgeMatch[3]));
          const label = (edgeMatch[2] || '').trim();
          if (from && to) edges.push({ from, to, label });
          return;
        }
        const single = parseNodeToken(line);
        if (single) ensureNode(single);
      });

      const nodeList = Array.from(nodesMap.values());
      if (nodeList.length === 0) {
        const esc = String(src || '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
        return `<pre style="margin:0; font-size:12px;"><code>${esc}</code></pre>`;
      }

      const boxW = 148;
      const boxH = 44;
      const gapX = 64;
      const gapY = 52;
      const pad = 24;

      const positions = new Map();
      nodeList.forEach((n, idx) => {
        const col = isLR ? idx : 0;
        const row = isLR ? 0 : idx;
        positions.set(n.id, {
          x: pad + col * (boxW + gapX),
          y: pad + row * (boxH + gapY),
          w: boxW,
          h: boxH
        });
      });

      const totalW = isLR ? pad * 2 + nodeList.length * boxW + Math.max(0, nodeList.length - 1) * gapX : pad * 2 + boxW + 140;
      const totalH = isLR ? pad * 2 + boxH + 40 : pad * 2 + nodeList.length * boxH + Math.max(0, nodeList.length - 1) * gapY;

      let svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${totalW} ${totalH}" width="${totalW}" height="${totalH}" style="font-family:var(--font-mono), monospace;">`;
      svg += `<defs><marker id="als-m-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M 0 1 L 10 5 L 0 9 z" fill="currentColor"/></marker></defs>`;

      edges.forEach(e => {
        const a = positions.get(e.from);
        const b = positions.get(e.to);
        if (!a || !b) return;
        let x1, y1, x2, y2;
        if (isLR) {
          x1 = a.x + a.w; y1 = a.y + a.h / 2;
          x2 = b.x; y2 = b.y + b.h / 2;
        } else {
          x1 = a.x + a.w / 2; y1 = a.y + a.h;
          x2 = b.x + b.w / 2; y2 = b.y;
        }
        svg += `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="var(--on-surface-variant, #94a3b8)" stroke-width="1.75" marker-end="url(#als-m-arrow)" />`;
        if (e.label) {
          const lx = (x1 + x2) / 2 + (isLR ? 0 : 8);
          const ly = (y1 + y2) / 2 - (isLR ? 8 : 0);
          const escLbl = e.label.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
          svg += `<text x="${lx}" y="${ly}" font-size="10" fill="var(--on-surface-variant, #94a3b8)" text-anchor="${isLR ? 'middle' : 'start'}">${escLbl}</text>`;
        }
      });

      nodeList.forEach(n => {
        const p = positions.get(n.id);
        const escLbl = n.label.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
        if (n.shape === 'diamond') {
          const cx = p.x + p.w / 2;
          const cy = p.y + p.h / 2;
          svg += `<polygon points="${cx},${p.y - 4} ${p.x + p.w},${cy} ${cx},${p.y + p.h + 4} ${p.x},${cy}" fill="var(--surface-container-high, #1e293b)" stroke="var(--primary-container, #f59e0b)" stroke-width="1.75"/>`;
        } else {
          const rx = n.shape === 'round' || n.shape === 'circle' ? 20 : 6;
          svg += `<rect x="${p.x}" y="${p.y}" width="${p.w}" height="${p.h}" rx="${rx}" fill="var(--surface-container-high, #1e293b)" stroke="var(--primary-container, #f59e0b)" stroke-width="1.75"/>`;
        }
        svg += `<text x="${p.x + p.w / 2}" y="${p.y + p.h / 2 + 4}" font-size="11" font-weight="600" fill="var(--on-surface, #f8fafc)" text-anchor="middle">${escLbl}</text>`;
      });

      svg += `</svg>`;
      return svg;
    }

    async function hydrateMermaidDiagrams(container) {
      if (!container) return;
      const boxes = Array.from(container.querySelectorAll('.mermaid-diagram-box'));
      if (boxes.length === 0) return;

      // 1. Render immediately via built-in zero-dependency SVG engine (works offline)
      boxes.forEach(box => {
        const src = box.getAttribute('data-mermaid-src') || '';
        const target = box.querySelector('.mermaid-render-target');
        if (target && src) {
          target.innerHTML = renderMermaidSvgFallback(src);
        }
      });

      // 2. Progressively upgrade with full Mermaid.js if online
      try {
        const m = await ensureMermaidLoaded();
        if (m && typeof m.render === 'function') {
          const isDark = document.documentElement.classList.contains('dark');
          m.initialize({ startOnLoad: false, theme: isDark ? 'dark' : 'default', securityLevel: 'loose' });
          for (let idx = 0; idx < boxes.length; idx++) {
            const box = boxes[idx];
            const src = box.getAttribute('data-mermaid-src') || '';
            const target = box.querySelector('.mermaid-render-target');
            if (!target || !src) continue;
            try {
              const uid = `sds_mmd_${Date.now()}_${idx}`;
              const res = await m.render(uid, src);
              if (res && res.svg) {
                target.innerHTML = res.svg;
              }
            } catch (err) {
              // Keep built-in fallback SVG on parse/network error
            }
          }
        }
      } catch (e) {}
    }

    // Modal Control (with Body Scroll Locking to prevent background scroll leaks)
    function openModal(modalId) {
      const el = document.getElementById(modalId);
      if (el) {
        el.classList.add('active');
        document.body.style.overflow = 'hidden';
      }
    }

    let currentSettingsDraft = null;

    function closeModal(modalId) {
      if (modalId === 'settings-modal') {
        revertSettings();
      }
      const el = document.getElementById(modalId);
      if (el) {
        el.classList.remove('active');
        if (!document.querySelector('.modal-overlay.active')) {
          document.body.style.overflow = '';
        }
      }
      if (typeof closeHighlightsSidebar === 'function') closeHighlightsSidebar();
      if (modalId === 'note-modal') {
        refreshData(false);
      }
    }

    // Theme Management (Preset-driven)
    function initTheme() {
      const serverPreset = document.documentElement.getAttribute('data-theme-preset');
      const validServerPreset = (serverPreset && !serverPreset.startsWith('__')) ? serverPreset : null;
      const savedPreset = validServerPreset || localStorage.getItem('sds_theme_preset') || 'slate-clean';
      applyThemePreset(savedPreset);
    }

    function isLightThemePreset(preset) {
      return preset === 'editorial-paper' || preset === 'solarized-ink';
    }

    function previewThemePreset(preset) {
      if (!preset) return;
      if (preset === 'cyber-obsidian') preset = 'midnight-neon';
      document.documentElement.setAttribute('data-theme-preset', preset);
      document.documentElement.setAttribute('data-theme', preset);
      const isDark = !isLightThemePreset(preset);
      if (isDark) {
        document.documentElement.classList.add('dark');
        document.documentElement.classList.remove('light');
      } else {
        document.documentElement.classList.remove('dark');
        document.documentElement.classList.add('light');
      }

      // Propagate live preview to active iframes
      const iframes = [
        document.getElementById('workbench-iframe'),
        document.getElementById('lesson-modal-iframe')
      ];
      iframes.forEach(iframe => {
        if (iframe && iframe.contentWindow) {
          try {
            iframe.contentWindow.postMessage({ type: 'als-theme-change', theme: isDark ? 'dark' : 'light', preset: preset }, '*');
          } catch (e) {}
        }
        if (iframe && iframe.contentDocument) {
          try {
            if (isDark) {
              iframe.contentDocument.documentElement.classList.add('dark');
              iframe.contentDocument.documentElement.classList.remove('light');
            } else {
              iframe.contentDocument.documentElement.classList.remove('dark');
              iframe.contentDocument.documentElement.classList.add('light');
            }
            iframe.contentDocument.documentElement.setAttribute('data-theme-preset', preset);
            iframe.contentDocument.documentElement.setAttribute('data-theme', preset);
          } catch (e) {}
        }
      });
    }

    function applyThemePreset(preset) {
      if (!preset) return;
      if (preset === 'cyber-obsidian') preset = 'midnight-neon';
      previewThemePreset(preset);
      localStorage.setItem('sds_theme_preset', preset);
      localStorage.setItem('sds_theme', isLightThemePreset(preset) ? 'light' : 'dark');
    }

    function revertSettings() {
      if (!currentSettingsDraft) return;
      previewThemePreset(currentSettingsDraft.themePreset);
      const presetSelect = document.getElementById('settings-theme-preset');
      if (presetSelect) presetSelect.value = currentSettingsDraft.themePreset;
      const notesDirInput = document.getElementById('settings-notes-dir');
      if (notesDirInput) notesDirInput.value = currentSettingsDraft.notesDir;
      const autoNotesCheck = document.getElementById('settings-auto-notes');
      if (autoNotesCheck) autoNotesCheck.checked = currentSettingsDraft.autoNotes;
    }

    // Real-time Data Sync (SSE)
    function setupSSE() {
      if (!window.EventSource) return;
      const es = new EventSource('/api/events');
      es.onmessage = (e) => {
        try {
          const data = JSON.parse(e.data);
          if (data.type === 'update') {
            refreshData(false);
          }
        } catch (err) {}
      };
      es.onerror = () => {};
    }

    // Master Refresh
    async function refreshData(manual = false) {
      const prevActive = document.activeElement;
      const noteModalEl = document.getElementById('note-modal');
      const isNoteModalActive = !!(noteModalEl && noteModalEl.classList.contains('active'));
      try {
        const res = await fetch('/api/status');
        if (!res.ok) return;
        globalStatus = await res.json();

        // Update nav active project label & select
        const m = globalStatus.manifest || {};
        const instName = m.courseTitle || m.projectName || m.instanceName || 'Project Instance';
        const navNamePill = document.getElementById('nav-active-project-name');
        if (navNamePill) navNamePill.innerText = instName;
        const curProjTitle = document.getElementById('curriculum-view-project-title');
        if (curProjTitle) curProjTitle.innerText = instName;

        // Render curriculum syllabus while preserving open tier state
        renderCurriculum(m);

        // Load projects data
        loadProjects();

        // Sync theme preset from active project settings on disk if not currently drafting settings or editing a note
        if (globalStatus.settings && globalStatus.settings.artifactStyle) {
          const diskPreset = globalStatus.settings.artifactStyle;
          const modal = document.getElementById('settings-modal');
          const isModalOpen = modal && modal.classList.contains('active');
          if (!isModalOpen && !isNoteModalActive && diskPreset !== localStorage.getItem('sds_theme_preset')) {
            applyThemePreset(diskPreset);
          }
        }

        if (isNoteModalActive && prevActive && prevActive.closest && prevActive.closest('#note-modal') && document.activeElement !== prevActive) {
          try { prevActive.focus({ preventScroll: true }); } catch (err) {}
        }

        if (manual) {
          showToast('Local data synced');
        }
      } catch (e) {
        console.error('Refresh error:', e);
      }
    }

    function setMobileNavOpen(isOpen) {
      const header = document.querySelector('.studio-navbar');
      const toggle = document.getElementById('nav-mobile-toggle');
      if (!header || !toggle) return;

      header.classList.toggle('mobile-nav-open', isOpen);
      toggle.setAttribute('aria-expanded', String(isOpen));
      toggle.setAttribute('aria-label', isOpen ? 'Close dashboard navigation' : 'Open dashboard navigation');
      const icon = toggle.querySelector('.nav-mobile-icon');
      if (icon) icon.textContent = isOpen ? 'close' : 'menu';
      const label = toggle.querySelector('.nav-mobile-label');
      if (label) label.textContent = isOpen ? 'Close' : 'Menu';
    }

    function toggleMobileNav() {
      const toggle = document.getElementById('nav-mobile-toggle');
      if (!toggle) return;
      setMobileNavOpen(toggle.getAttribute('aria-expanded') !== 'true');
    }

    window.matchMedia('(min-width: 981px)').addEventListener('change', (event) => {
      if (event.matches) setMobileNavOpen(false);
    });

    // Navigation & Tab Switching
    function switchTab(tabName) {
      const tabs = ['projects', 'curriculum', 'revision'];
      if (!tabs.includes(tabName)) return;
      setMobileNavOpen(false);

      tabs.forEach(t => {
        const btn = document.getElementById(`nav-tab-${t}`);
        const panel = document.getElementById(`panel-${t}`);
        if (btn) btn.classList.toggle('active', t === tabName);
        if (panel) panel.classList.toggle('active', t === tabName);
      });

      if (tabName === 'projects') {
        loadProjects();
      } else if (tabName === 'revision') {
        loadRevisions();
      } else if (tabName === 'curriculum') {
        if (globalStatus?.manifest) {
          renderCurriculum(globalStatus.manifest);
        }
      }
    }

    // Render Projects (Cards Home Vibe)
    // Projects deleted in this tab stay hidden even if an older /api/projects
    // response that still lists them arrives after the delete.
    const deletedProjectIds = new Set();
    let projectsRequestSeq = 0;

    async function loadProjects() {
      const requestSeq = ++projectsRequestSeq;
      try {
        const res = await fetch('/api/projects', { cache: 'no-store' });
        if (!res.ok) return;
        const data = await res.json();
        if (requestSeq !== projectsRequestSeq) return;
        data.projects = (data.projects || []).filter(p => !deletedProjectIds.has(p.id));
        if (deletedProjectIds.has(data.activeProjectId)) {
          data.activeProjectId = data.projects[0]?.id || null;
        }
        projectsData = data;
        renderProjects();
      } catch (e) {
        console.error('Projects load error:', e);
      }
    }

    function renderProjects() {
      try {
        const grid = document.getElementById('projects-grid');
        grid.innerHTML = '';

        const activeId = projectsData.activeProjectId;
        const projects = projectsData.projects || [];

        projects.forEach(p => {
          const isActive = (p.id === activeId);
          const card = document.createElement('div');
          card.className = `project-card ${isActive ? 'active-card' : ''}`;
          card.dataset.projectId = p.id;

          const verified = p.progress?.verifiedTopics ?? p.progress?.completed ?? 0;
          const total = p.progress?.totalTopics ?? p.progress?.total ?? (p.track === 'full-mastery' ? 354 : (p.track === 'interview-sprint' ? 114 : 0));
          const pct = total > 0 ? Math.round((verified / total) * 100) : 0;
          const focusTitle = p.progress?.activeTopicTitle || p.activeTopicTitle || '';

          card.innerHTML = `
            <div>
              <div class="card-top-row">
                <span class="${isActive ? 'badge-active' : 'badge-registered'}">
                  <span class="material-symbols-outlined" style="font-size:12px; margin-right:3px;">${isActive ? 'check_circle' : 'folder'}</span>
                  ${isActive ? 'Active' : 'Project'}
                </span>
                <span class="git-branch-tag">
                  <span class="material-symbols-outlined" style="font-size:13px; margin-right:2px; vertical-align:-2px;">fork_right</span>
                  ${escapeHtml((p.gitBranch && p.gitBranch !== 'unknown') ? p.gitBranch : 'local')}
                </span>
              </div>
              <h2 class="project-title">${escapeHtml(p.name)}</h2>
              <div class="project-track">${p.domainPack ? `<span style="background:var(--surface-container-high); border:1px solid var(--border-color); padding:1px 6px; border-radius:3px; font-family:var(--font-mono); font-size:10px; margin-right:6px;">${escapeHtml(p.domainPack)}</span>` : ''}${(p.track && p.track !== p.domainPack) ? escapeHtml(p.track) : (!p.domainPack ? escapeHtml(p.track || 'Adaptive Mastery Track') : '')}</div>
              
              <div class="progress-metric-text">
                <span>Progress</span>
                <span>${verified} of ${total} topics (${pct}%)</span>
              </div>
              <div class="progress-bar-container">
                <div class="progress-bar-fill" style="width: ${pct}%;"></div>
              </div>

              ${focusTitle ? `<div class="active-topic-snippet" title="${escapeHtml(focusTitle)}"><strong>Up next:</strong> ${escapeHtml(focusTitle)}</div>` : ''}
            </div>

            <div class="card-footer">
              <button class="btn-primary" onclick="handleOpenProject('${p.id}')">
                <span>Open course</span>
                <span class="material-symbols-outlined" style="font-size:14px; margin-left:4px;">arrow_forward</span>
              </button>
              ${!isActive ? `<button class="btn-ghost" onclick="handleSwitchProject('${p.id}')"><span class="material-symbols-outlined" style="font-size:14px; margin-right:3px;">swap_horiz</span>Make active</button>` : ''}
              <button class="btn-ghost" style="color:var(--secondary);" onclick="handleDeleteProject('${escJsArg(p.id)}', '${escJsArg(p.name)}')" title="Remove project" aria-label="Remove ${escapeHtml(p.name)}">
                <span class="material-symbols-outlined" style="font-size:16px;">delete</span>
              </button>
            </div>
          `;
          grid.appendChild(card);
        });

        // Update Top Navbar Project Select Dropdown
        const navSelect = document.getElementById('nav-project-select');
        if (navSelect && projects.length > 0) {
          navSelect.disabled = false;
          navSelect.innerHTML = projects.map(p => `
            <option value="${escapeHtml(p.id)}" ${p.id === activeId ? 'selected' : ''}>${escapeHtml(p.name)}</option>
          `).join('');
          navSelect.value = activeId || (projects[0] ? projects[0].id : '');
        } else if (navSelect) {
          navSelect.innerHTML = '<option value="">No courses yet</option>';
          navSelect.disabled = true;
        }

        // Append "+ Scaffolding Card"
        const scaffoldCard = document.createElement('div');
        scaffoldCard.className = 'scaffolding-card';
        scaffoldCard.onclick = openNewProjectModal;
        scaffoldCard.innerHTML = `
          <span class="material-symbols-outlined" style="font-size:36px; color:var(--primary-container); margin-bottom:8px;">add_circle</span>
          <div style="font-family:var(--font-headline); font-size:15px; font-weight:700;">Start a new course</div>
          <div style="font-size:12.5px; color:var(--on-surface-variant); margin-top:4px;">Pick a ready-made course or bring your own</div>
        `;
        grid.appendChild(scaffoldCard);
      } catch (e) {
        console.error('Projects load error:', e);
      }
    }

    async function handleOpenProject(projectId) {
      if (projectsData?.activeProjectId !== projectId) {
        await handleSwitchProject(projectId);
      }
      switchTab('curriculum');
    }

    async function handleNavProjectSelect(projectId) {
      if (!projectId || projectId === projectsData?.activeProjectId) return;
      await handleSwitchProject(projectId);
    }

    async function handleSwitchProject(projectId) {
      try {
        const res = await fetch('/api/projects/switch', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ projectId })
        });
        if (res.ok) {
          const navSelect = document.getElementById('nav-project-select');
          if (navSelect) navSelect.value = projectId;
          showToast('Switched active workspace');
          await loadProjects();
          await refreshData();
        }
      } catch (e) {
        console.error('Switch error:', e);
      }
    }

    async function handleDeleteProject(projectId, name) {
      const project = projectsData?.projects?.find(p => p.id === projectId);
      const projectPath = project?.projectPath || 'the registered project directory';
      if (!confirm(`Permanently delete "${name}" and every file in:\n\n${projectPath}\n\nThis cannot be undone.`)) {
        return;
      }
      const card = [...document.querySelectorAll('#projects-grid .project-card')].find(c => c.dataset.projectId === projectId);
      if (card) {
        card.classList.add('is-deleting');
        card.querySelectorAll('button').forEach(b => { b.disabled = true; });
      }
      try {
        const res = await fetch('/api/projects/delete', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ projectId, deleteDirectory: true })
        });
        const result = await res.json().catch(() => ({}));
        if (!res.ok) {
          if (card) {
            card.classList.remove('is-deleting');
            card.querySelectorAll('button').forEach(b => { b.disabled = false; });
          }
          alert('Failed to delete project: ' + (result.error || 'Please check the project directory and permissions.'));
          return;
        }
        deletedProjectIds.add(projectId);
        if (projectsData) {
          projectsData.projects = (projectsData.projects || []).filter(p => p.id !== projectId);
          projectsData.activeProjectId = result.activeProjectId ?? projectsData.projects[0]?.id ?? null;
          projectsRequestSeq++;
          renderProjects();
        }
        showToast(result.warning ? `Project deleted. ${result.warning}` : 'Project deleted');
        await loadProjects();
        await refreshData();
      } catch (e) {
        if (card) {
          card.classList.remove('is-deleting');
          card.querySelectorAll('button').forEach(b => { b.disabled = false; });
        }
        alert('Failed to delete project: ' + (e.message || 'Please check the project directory and permissions.'));
      }
    }

    let starterCatalog = [];
    const STARTER_CATEGORY_LABELS = {
      'cs-fundamentals': 'CS fundamentals',
      'software-engineering': 'Software engineering',
      'data-and-ai': 'Data & AI',
      'product': 'Product'
    };

    function toggleNewProjectTrackVisibility() {
      const starterEl = document.getElementById('new-project-starter');
      const trackGroup = document.getElementById('new-project-track-group');
      const summary = document.getElementById('new-project-starter-summary');
      if (!starterEl) return;
      if (trackGroup) trackGroup.style.display = starterEl.value ? 'none' : 'block';
      if (summary) {
        const pack = starterCatalog.find(p => p.id === starterEl.value);
        summary.textContent = pack
          ? [pack.summary, pack.audience ? `For: ${pack.audience}` : ''].filter(Boolean).join(' ')
          : 'Low-level design, distributed systems, high-level design case studies and mobile system design.';
      }
    }

    async function openNewProjectModal() {
      openModal('new-project-modal');
      const starterSel = document.getElementById('new-project-starter');
      if (starterSel && starterSel.options.length <= 1) {
        try {
          const packs = await alsFetchJson('/api/onboard/starters');
          if (Array.isArray(packs) && packs.length) {
            starterCatalog = packs;
            const groups = {};
            packs.forEach(p => { (groups[p.category || 'other'] = groups[p.category || 'other'] || []).push(p); });
            const order = ['cs-fundamentals', 'software-engineering', 'data-and-ai', 'product', 'other'];
            starterSel.innerHTML = '<option value="">System Design (354 topics, most complete)</option>' +
              order.filter(k => groups[k]).map(k => `<optgroup label="${escapeHtml(STARTER_CATEGORY_LABELS[k] || 'Other')}">` +
                groups[k].sort((x, y) => x.title.localeCompare(y.title)).map(p =>
                  `<option value="${escapeHtml(p.id)}">${escapeHtml(p.title)} (${p.topics} topics${p.level ? ', ' + escapeHtml(p.level) : ''})</option>`
                ).join('') + '</optgroup>').join('');
          }
        } catch (e) {}
      }
      toggleNewProjectTrackVisibility();
    }

    async function handleCreateProject(event) {
      event.preventDefault();
      const name = document.getElementById('new-project-name').value;
      const track = document.getElementById('new-project-track').value;
      const starter = (document.getElementById('new-project-starter')?.value || '').trim();
      const path = document.getElementById('new-project-path').value;

      try {
        const res = await fetch('/api/projects/create', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ name, track, starter, path })
        });
        if (res.ok) {
          const created = await res.json().catch(() => ({}));
          if (created.projectId) deletedProjectIds.delete(created.projectId);
          closeModal('new-project-modal');
          showToast('Project created');
          refreshData();
        } else {
          const err = await res.json().catch(() => ({}));
          alert('Could not create the project: ' + (err.error || 'check the folder path and permissions.'));
        }
      } catch (e) {
        alert('Could not create the project.');
      }
    }

    function escJsArg(str) {
      return String(str || '').replace(/\\/g, '\\\\').replace(/'/g, "\\'").replace(/"/g, '&quot;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
    }

    // Normalize both v5 manifests (tiers[] -> clusters[] -> topics[]) and v4 manifests (curriculum.clusters[])
    function normalizeManifestData(manifest) {
      const m = manifest || {};
      const curriculum = m.curriculum || {};
      const tiers = [];
      let allClusters = [];
      let activeTopicId = curriculum.activeTopicId || m.activeTopicId || null;

      if (Array.isArray(m.tiers) && m.tiers.length > 0) {
        m.tiers.forEach((tier, tIdx) => {
          const tid = tier.tierId || (`tier.${tier.tierNumber ?? tIdx}`);
          const clusters = (tier.clusters || []).map((c, cIdx) => {
            const cCode = c.code || (c.title?.match(/\[([^\]]+)\]/) || [])[1] || `${tIdx + 1}.${cIdx + 1}`;
            const topics = (c.topics || []).map((t) => {
              const id = t.topicId || t.id || '';
              const completed = Boolean(t.completed) || t.status === 'completed' || t.status === 'verified';
              return { ...t, id, completed };
            });
            return { ...c, tierId: tid, code: cCode, topics };
          });
          allClusters = allClusters.concat(clusters);
          const palette = ['#ffcc00', '#dc2626', '#0055ff', '#059669', '#7c3aed'];
          const textPalette = ['#1a1a1a', '#ffffff', '#ffffff', '#ffffff', '#ffffff'];
          tiers.push({
            id: tid,
            meta: {
              code: `T${tier.tierNumber ?? (tIdx + 1)}`,
              name: tier.title || tier.name || `Tier ${tIdx + 1}`,
              subtitle: tier.description || tier.subtitle || 'Adaptive Curriculum Tier',
              level: '',
              color: palette[tIdx % palette.length],
              textColor: textPalette[tIdx % textPalette.length]
            },
            name: tier.title || tier.name || `Tier ${tIdx + 1}`,
            clusters
          });
        });
      } else {
        allClusters = (curriculum.clusters || []).map((c) => {
          const topics = (c.topics || []).map((t) => {
            const id = t.topicId || t.id || '';
            const completed = Boolean(t.completed) || t.status === 'completed' || t.status === 'verified';
            return { ...t, id, completed };
          });
          return { ...c, topics };
        });
        const grouped = {};
        allClusters.forEach(c => {
          const tierId = c.tierId || 'tier.0';
          if (!grouped[tierId]) {
            const meta = getTierMeta(tierId);
            grouped[tierId] = { id: tierId, meta, name: meta.name, clusters: [] };
          }
          grouped[tierId].clusters.push(c);
        });
        Object.values(grouped).forEach(g => tiers.push(g));
      }

      if (!activeTopicId) {
        for (const c of allClusters) {
          const pending = (c.topics || []).find(t => !t.completed);
          if (pending) { activeTopicId = pending.id; break; }
        }
      }

      return {
        isV5: Array.isArray(m.tiers) && m.tiers.length > 0,
        domainPack: m.domainPack || '',
        tiers,
        clusters: allClusters,
        activeTopicId
      };
    }

    function findLessonPath(topic) {
      if (!topic) return '';
      const allLessons = globalStatus?.lessons || [];
      const explicit = topic.lessonArtifact || '';
      if (explicit) {
        const html = explicit.replace(/\.md$/, '.html');
        if (allLessons.some(l => (l.path || l.filename) === html)) return html;
      }
      const cleanId = (topic.id || '').replace(/^topic\./, '').toLowerCase();
      const dashedId = cleanId.replace(/\./g, '-');
      const titleSlug = (topic.title || '').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
      const hit = allLessons.find(l => {
        const fname = (l.filename || '').toLowerCase();
        if (!fname.endsWith('.html')) return false;
        return (cleanId && fname.includes(cleanId)) || (dashedId && fname.includes(dashedId)) ||
          (titleSlug.length >= 6 && fname.includes(titleSlug));
      });
      return hit ? (hit.path || hit.filename) : '';
    }

    function clusterLabel(cluster) {
      return (cluster?.title || '').replace(/^\d+\.\s*\[[^\]]+\]\s*/, '').trim();
    }

    let todayDue = { loadedAt: 0, due: null, total: 0 };
    async function refreshTodayDue(force = false) {
      if (!force && Date.now() - todayDue.loadedAt < 30000) return;
      todayDue.loadedAt = Date.now();
      try {
        const res = await fetch('/api/revisions');
        if (!res.ok) return;
        const data = await res.json();
        const list = data.revisions || [];
        todayDue.due = list.filter(r => r.isDue).length;
        todayDue.total = list.length;
      } catch (e) {
        return;
      }
      paintTodayDue();
    }

    function paintTodayDue() {
      const box = document.getElementById('today-review');
      if (!box) return;
      const { due, total } = todayDue;
      const count = box.querySelector('.today-big');
      const text = box.querySelector('.today-review-text');
      const btn = box.querySelector('button');
      if (due === null) return;
      count.textContent = String(due);
      if (!total) {
        text.textContent = 'Cards appear here after you complete your first topic.';
        btn.hidden = true;
      } else if (!due) {
        text.textContent = `Nothing due. ${total} card${total === 1 ? '' : 's'} scheduled for later.`;
        btn.hidden = false;
        btn.querySelector('span:last-child').textContent = 'Browse cards';
      } else {
        text.textContent = `card${due === 1 ? '' : 's'} due for review. A few minutes keeps them from fading.`;
        btn.hidden = false;
        btn.querySelector('span:last-child').textContent = 'Start review';
      }
    }

    function renderToday(norm, activeTopic, activeCluster) {
      const panel = document.getElementById('curriculum-today');
      if (!panel) return;
      const flat = [];
      norm.clusters.forEach(c => (c.topics || []).forEach(t => flat.push({ topic: t, cluster: c })));
      if (!flat.length) { panel.hidden = true; return; }
      const done = flat.filter(x => x.topic.completed).length;
      const pct = Math.round((done / flat.length) * 100);
      const activeIdx = activeTopic ? flat.findIndex(x => x.topic.id === activeTopic.id) : -1;
      const upcoming = flat.slice(activeIdx + 1).filter(x => !x.topic.completed).slice(0, 3);

      let continueHtml;
      if (activeTopic) {
        const safeId = escJsArg(activeTopic.id);
        const safeTitle = escJsArg(activeTopic.title || activeTopic.id);
        const lesson = findLessonPath(activeTopic);
        const goal = activeTopic.understandSpec || '';
        const minutes = activeTopic.estimatedMinutes ? `${activeTopic.estimatedMinutes} min` : '';
        const primary = lesson
          ? `<button type="button" class="btn-primary" onclick="openLessonModal('${safeId}', '${safeTitle}', '${escJsArg(lesson)}')"><span class="material-symbols-outlined" style="font-size:16px;">play_arrow</span><span>Open lesson</span></button>
             <button type="button" class="btn-ghost" onclick="copyAgentCommand('/als-complete')" title="Paste into your agent when you are ready for the sign-off check"><span>Copy /als-complete</span></button>`
          : `<button type="button" class="btn-primary" onclick="copyAgentCommand('/als-teach')" title="Paste into your agent to generate this lesson"><span class="material-symbols-outlined" style="font-size:16px;">content_copy</span><span>Copy /als-teach</span></button>
             <span class="today-hint">Paste it into your agent to build this lesson.</span>`;
        continueHtml = `
          <div class="today-card today-continue">
            <p class="today-eyebrow">${done ? 'Continue' : 'Start here'}</p>
            <h2 class="today-topic">${escapeHtml(activeTopic.title || activeTopic.id)}</h2>
            <p class="today-meta">${escapeHtml(clusterLabel(activeCluster))}${minutes ? ` · ${minutes}` : ''}</p>
            ${goal ? `<p class="today-goal">${escapeHtml(goal)}</p>` : ''}
            ${activeTopic.signOffGate ? `<p class="today-gate"><b>Done when you can:</b> ${escapeHtml(activeTopic.signOffGate)}</p>` : ''}
            <div class="today-actions">${primary}</div>
          </div>`;
      } else {
        continueHtml = `
          <div class="today-card today-continue">
            <p class="today-eyebrow">Course complete</p>
            <h2 class="today-topic">Every topic is signed off.</h2>
            <p class="today-goal">Keep reviews going so it sticks, or add topics by asking your agent.</p>
          </div>`;
      }

      const nextHtml = upcoming.length
        ? `<ol class="today-next">${upcoming.map(x => `<li><button type="button" onclick="jumpToTopic('${escJsArg(x.topic.id)}')"><span>${escapeHtml(x.topic.title || x.topic.id)}</span><small>${escapeHtml(clusterLabel(x.cluster))}</small></button></li>`).join('')}</ol>`
        : '<p class="today-review-text">Nothing queued after this topic.</p>';

      panel.innerHTML = `
        ${continueHtml}
        <div class="today-card today-review" id="today-review">
          <p class="today-eyebrow">Review</p>
          <p class="today-big">${todayDue.due === null ? '–' : todayDue.due}</p>
          <p class="today-review-text">Checking your cards…</p>
          <button type="button" class="btn-ghost" onclick="switchTab('revision')" hidden><span class="material-symbols-outlined" style="font-size:15px;">psychology</span><span>Start review</span></button>
        </div>
        <div class="today-card today-progress">
          <p class="today-eyebrow">Progress</p>
          <p class="today-big">${pct}<small>%</small></p>
          <div class="today-bar" role="progressbar" aria-valuenow="${pct}" aria-valuemin="0" aria-valuemax="100" aria-label="Course progress"><span style="width:${pct}%"></span></div>
          <p class="today-review-text">${done} of ${flat.length} topics done</p>
          <p class="today-eyebrow" style="margin-top:14px;">Next up</p>
          ${nextHtml}
        </div>`;
      panel.hidden = false;
      paintTodayDue();
      refreshTodayDue();
    }

    function jumpToTopic(topicId) {
      if (currentSearchTerm || currentTopicFilter !== 'all' || currentTierFilter !== 'all' || currentTrackFilter !== 'all') {
        resetCurriculumFilters();
      }
      const row = document.querySelector(`.topic-list-row[data-topic-id="${CSS.escape(topicId)}"]`);
      if (!row) return;
      const tier = row.closest('.tier-accordion');
      if (tier && !tier.classList.contains('open')) {
        toggleTier(tier.id.replace(/^tier-acc-/, ''));
      }
      row.scrollIntoView({ behavior: 'smooth', block: 'center' });
      row.classList.add('topic-flash');
      setTimeout(() => row.classList.remove('topic-flash'), 1600);
      const toggle = row.querySelector('.topic-title-btn');
      if (toggle && toggle.getAttribute('aria-expanded') !== 'true') toggle.click();
    }

    function toggleTopicDetail(btn) {
      const row = btn.closest('.topic-list-row');
      const detail = row && row.querySelector('.topic-detail');
      if (!detail) return;
      const open = btn.getAttribute('aria-expanded') !== 'true';
      btn.setAttribute('aria-expanded', String(open));
      detail.hidden = !open;
    }

    function renderTopicDetail(t, topicCode) {
      const rows = [
        ['You will be able to', t.understandSpec],
        ['Sign-off check', t.signOffGate],
        ['Common misconception', t.misconception],
        ['In the real world', t.realWorldExample],
      ].filter(([, v]) => v);
      const prereqs = (t.prerequisiteTopicIds || []).length;
      const facts = [
        t.epistemicType ? `Type: ${t.epistemicType}` : '',
        t.recommendedWidget ? `Lesson style: ${t.recommendedWidget}` : '',
        t.calculator ? `Calculator: ${t.calculator}` : '',
        prereqs ? `${prereqs} prerequisite${prereqs === 1 ? '' : 's'}` : '',
      ].filter(Boolean);
      const body = rows.length
        ? `<dl>${rows.map(([k, v]) => `<div><dt>${k}</dt><dd>${escapeHtml(v)}</dd></div>`).join('')}</dl>`
        : '<p class="topic-detail-empty">Ask your agent for this topic and the lesson will cover what it means, why it matters, and how to check you understood it.</p>';
      return `
        <div class="topic-detail" hidden>
          ${body}
          <div class="topic-detail-foot">
            <span>${escapeHtml(topicCode)}${facts.length ? ' · ' + escapeHtml(facts.join(' · ')) : ''}</span>
            <button type="button" class="link-btn" onclick="copyAgentCommand('/als-teach ${escJsArg(t.id)}')">Copy /als-teach ${escapeHtml(t.id)}</button>
          </div>
        </div>`;
    }

    // Render Curriculum Syllabus (Single Unified View with State Preservation)
    function renderCurriculum(manifest) {
      const container = document.getElementById('curriculum-tree-container');
      if (!container) return;

      // Preserve opened tiers before clearing
      const existingTiers = document.querySelectorAll('.tier-accordion');
      const wasRenderedBefore = existingTiers.length > 0;
      const openTierIds = new Set(
        Array.from(document.querySelectorAll('.tier-accordion.open')).map(el => el.id)
      );
      const openDetailIds = new Set(
        Array.from(document.querySelectorAll('.topic-title-btn[aria-expanded="true"]')).map(el => el.closest('.topic-list-row')?.dataset.topicId)
      );

      container.innerHTML = '';

      const norm = normalizeManifestData(manifest);
      const clusters = norm.clusters;
      const activeTopicId = norm.activeTopicId;

      if (!clusters.length) {
        container.innerHTML = '<div style="padding:40px; text-align:center; font-family:var(--font-mono);">No curriculum clusters loaded yet.</div>';
        return;
      }

      // Sync Track selector dynamically for BYOC / domain-pack workspaces
      const isSysDesign = (!norm.isV5) || norm.domainPack === 'system-design';
      const trackSelect = document.getElementById('curriculum-track-select');
      if (trackSelect) {
        if (isSysDesign) {
          trackSelect.innerHTML = [
            `<option value="all">All clusters (${clusters.length})</option>`,
            '<option value="interview-sprint">Track: Senior Interview Sprint (15)</option>',
            '<option value="distributed-core">Track: Distributed Systems (T0 &amp; T2)</option>',
            '<option value="mobile-offline">Track: Mobile &amp; Offline-First (T0 &amp; T3)</option>'
          ].join('');
          trackSelect.value = ['all', 'interview-sprint', 'distributed-core', 'mobile-offline'].includes(currentTrackFilter) ? currentTrackFilter : 'all';
        } else {
          trackSelect.innerHTML = `<option value="all">All clusters (${clusters.length})</option>`;
          currentTrackFilter = 'all';
          trackSelect.value = 'all';
        }
      }

      // Sync Quick Tags dynamically for the active domain
      const hintsRow = document.getElementById('search-hints-row');
      if (hintsRow) {
        if (isSysDesign) {
          const sdTags = [['transport','#transport'],['database','#database'],['consensus','#consensus'],['cache','#cache'],['mobile','#mobile'],['invariant','#invariants'],['0.1','#0.1'],['2.1','#2.1']];
          hintsRow.innerHTML = '<span style="font-weight:600; opacity:0.7;">Try:</span>' + sdTags.map(([q, lbl]) => `<button class="tag-hint-link" onclick="applySearchTag('${escJsArg(q)}')">${escapeHtml(lbl)}</button>`).join('<span style="opacity:0.35;">·</span>');
        } else {
          const dynTags = [];
          const seenT = new Set();
          clusters.forEach(c => {
            const cleanTitle = (c.title || '').replace(/^\d+(?:\.\d+)?\.?\s*(?:\[[^\]]+\]\s*)?/, '').trim();
            const genericWords = new Set(['operating', 'system', 'systems', 'introduction', 'basics', 'fundamentals', 'with', 'from', 'into', 'their', 'what', 'how', 'and', 'the']);
            const firstWord = (cleanTitle.split(/[\s,/&:()]+/)
              .map(w => w.toLowerCase().replace(/[^a-z0-9-]/g, ''))
              .find(w => w.length >= 4 && !genericWords.has(w)) || '');
            if (firstWord && !seenT.has(firstWord) && dynTags.length < 5) {
              seenT.add(firstWord);
              dynTags.push([firstWord, `#${firstWord}`]);
            }
          });
          clusters.slice(0, 2).forEach(c => {
            if (c.code && !seenT.has(c.code)) {
              seenT.add(c.code);
              dynTags.push([c.code, `#${c.code}`]);
            }
          });
          if (dynTags.length) {
            hintsRow.innerHTML = '<span style="font-weight:600; opacity:0.7;">Try:</span>' + dynTags.map(([q, lbl]) => `<button class="tag-hint-link" onclick="applySearchTag('${escJsArg(q)}')">${escapeHtml(lbl)}</button>`).join('<span style="opacity:0.35;">·</span>');
          } else {
            hintsRow.innerHTML = '';
          }
        }
      }

      // Dynamically render Tier Quick-Jump Bar pills from manifest tiers
      const jumpBar = document.getElementById('tier-jump-bar');
      if (jumpBar) {
        const dotColors = ['#ffcc00', '#dc2626', '#0055ff', '#059669', '#8b5cf6'];
        let jumpHtml = `
          <button class="tier-jump-btn ${currentTierFilter === 'all' ? 'active' : ''}" data-tier="all" onclick="setTierFilter('all', this)" title="Show all curriculum tiers">
            <span class="material-symbols-outlined" style="font-size:14px;">apps</span>
            <span>All Tiers</span>
          </button>`;
        norm.tiers.forEach((tier, tIdx) => {
          let tTotal = 0, tVerified = 0;
          tier.clusters.forEach(c => (c.topics || []).forEach(t => { tTotal++; if (t.completed) tVerified++; }));
          const nameParts = tier.meta.name.split(/[—:]/).map(s => s.trim()).filter(Boolean);
          const candidateDesc = nameParts.length > 1 ? nameParts[1].replace(/\s*\(.*?\)\s*/g, ' ').trim() : nameParts[0].replace(/^Tier\s*\d+\s*/i, '').trim();
          const pillTitle = (candidateDesc && candidateDesc.toLowerCase() !== tier.meta.code.toLowerCase())
            ? `${tier.meta.code}: ${candidateDesc}`
            : tier.meta.code;
          jumpHtml += `
            <button class="tier-jump-btn ${currentTierFilter === tier.id ? 'active' : ''}" data-tier="${escapeHtml(tier.id)}" onclick="setTierFilter('${escJsArg(tier.id)}', this)" title="${escapeHtml(tier.meta.name)}">
              <span class="tier-level-dot" style="background:${dotColors[tIdx % dotColors.length]};"></span>
              <span>${escapeHtml(pillTitle)}</span>
              <span class="tier-jump-count">${tVerified}/${tTotal}</span>
            </button>`;
        });
        jumpBar.innerHTML = jumpHtml;
      }

      // Find active topic for living focus strip
      let activeTopicObj = null;
      let activeClusterObj = null;
      clusters.forEach(c => {
        (c.topics || []).forEach(t => {
          if (t.id === activeTopicId) {
            activeTopicObj = t;
            activeClusterObj = c;
          }
        });
      });

      renderToday(norm, activeTopicObj, activeClusterObj);

      // Filter Tiers & Clusters
      const tiersList = [];
      norm.tiers.forEach(tier => {
        const filteredClusters = [];
        tier.clusters.forEach(c => {
          const clusterCode = c.code || (c.title?.match(/\[([^\]]+)\]/) || [])[1] || (c.id || '').replace('cluster.', '');
          if (currentTrackFilter === 'interview-sprint' && !CANONICAL_TRACKS['interview-sprint'].includes(clusterCode)) return;
          if (currentTrackFilter === 'distributed-core' && !CANONICAL_TRACKS['distributed-core'].includes(tier.id)) return;
          if (currentTrackFilter === 'mobile-offline' && !CANONICAL_TRACKS['mobile-offline'].includes(tier.id)) return;
          if (currentTierFilter !== 'all' && tier.id !== currentTierFilter) return;
          filteredClusters.push(c);
        });
        if (filteredClusters.length > 0) {
          tiersList.push({ ...tier, clusters: filteredClusters });
        }
      });

      let totalTopicsCount = 0;
      let totalVerifiedCount = 0;
      let totalMatchingTopics = 0;

      tiersList.forEach((tier, idx) => {
        let tierTopicsCount = 0;
        let tierVerifiedCount = 0;
        let tierHasSearchMatch = false;

        const tierEl = document.createElement('div');
        const tierElId = `tier-acc-${tier.id}`;
        tierEl.id = tierElId;

        let clustersHtml = '';
        tier.clusters.forEach(cluster => {
          let topicsHtml = '';
          const topics = cluster.topics || [];
          const clusterCode = cluster.code || (cluster.title?.match(/\[([^\]]+)\]/) || [])[1] || (cluster.id || '').replace('cluster.', '');
          const cleanTitle = (cluster.title || '').replace(/^\d+\.\s*\[[^\]]+\]\s*/, '').trim();

          let clusterTopicsCount = 0;
          let clusterVerifiedCount = 0;

          topics.forEach((t, topicIdx) => {
            const topicCode = `${clusterCode}.${topicIdx + 1}`;
            tierTopicsCount++;
            totalTopicsCount++;
            clusterTopicsCount++;
            const isCompleted = Boolean(t.completed);
            const isActive = (t.id === activeTopicId);
            if (isCompleted) {
              tierVerifiedCount++;
              totalVerifiedCount++;
              clusterVerifiedCount++;
            }

            // Apply topic status filters
            let matchesFilter = true;
            if (currentTopicFilter === 'active' && !isActive) matchesFilter = false;
            if (currentTopicFilter === 'completed' && !isCompleted) matchesFilter = false;
            if (currentTopicFilter === 'unseen' && (isCompleted || isActive)) matchesFilter = false;

            if (currentSearchTerm) {
              const fullSearchSpace = (
                (t.title || '') + ' ' +
                (t.id || '') + ' ' +
                (t.epistemicType || '') + ' ' +
                (t.recommendedWidget || '') + ' ' +
                (t.understandSpec || '') + ' ' +
                (t.misconception || '') + ' ' +
                topicCode + ' ' +
                clusterCode + ' ' +
                cleanTitle + ' ' +
                (cluster.title || '') + ' ' +
                tier.name
              ).toLowerCase();
              if (!fullSearchSpace.includes(currentSearchTerm.toLowerCase())) {
                matchesFilter = false;
              } else {
                tierHasSearchMatch = true;
              }
            }

            if (!matchesFilter) return;
            totalMatchingTopics++;

            let statusBadge = '';
            const safeId = escJsArg(t.id);
            const safeTitle = escJsArg(t.title || t.id);
            const safeClusterId = escJsArg(cluster.id || clusterCode);
            const topicLessonArtifact = t.lessonArtifact || '';
            const safeArtifact = escJsArg(topicLessonArtifact);

            if (isCompleted) {
              statusBadge = `<button type="button" class="status-pill status-completed" onclick="openTopicStatusMenu(event, '${safeId}', 'verified', '${safeTitle}')" title="Done. Click to change status" aria-label="Status: done. Change status"><span class="material-symbols-outlined" style="font-size:13px;">check_circle</span><span>Done</span><span class="material-symbols-outlined status-caret">arrow_drop_down</span></button>`;
            } else if (isActive) {
              statusBadge = `<button type="button" class="status-pill status-active" onclick="openTopicStatusMenu(event, '${safeId}', 'in_progress', '${safeTitle}')" title="Current topic. Click to change status" aria-label="Status: current topic. Change status"><span class="material-symbols-outlined" style="font-size:13px;">pending</span><span>Current</span><span class="material-symbols-outlined status-caret">arrow_drop_down</span></button>`;
            } else {
              statusBadge = `<button type="button" class="status-pill status-unseen" onclick="openTopicStatusMenu(event, '${safeId}', 'not_started', '${safeTitle}')" title="Not started. Click to change status" aria-label="Status: not started. Change status"><span class="material-symbols-outlined" style="font-size:13px;">radio_button_unchecked</span><span>To do</span><span class="material-symbols-outlined status-caret">arrow_drop_down</span></button>`;
            }

            const estPill = t.estimatedMinutes ? `<span class="topic-minutes">${t.estimatedMinutes} min</span>` : '';
            const bridgePill = t.isBridge ? `<span class="topic-bridge" title="Added to fill a prerequisite gap">Bridge</span>` : '';
            const lessonPath = findLessonPath(t) || topicLessonArtifact;
            let primaryAction;
            if (lessonPath) {
              primaryAction = `<button class="${isActive ? 'btn-primary' : 'btn-ghost'} topic-primary" onclick="openLessonModal('${safeId}', '${safeTitle}', '${escJsArg(lessonPath)}')" title="Open the lesson"><span class="material-symbols-outlined" style="font-size:14px;">play_circle</span><span>${isCompleted ? 'Revisit' : 'Lesson'}</span></button>`;
            } else if (isActive) {
              primaryAction = `<button class="btn-primary topic-primary" onclick="copyAgentCommand('/als-teach')" title="Copy the command, then paste it into your agent to build this lesson"><span class="material-symbols-outlined" style="font-size:14px;">content_copy</span><span>/als-teach</span></button>`;
            } else {
              primaryAction = `<button class="btn-ghost topic-primary topic-primary-quiet" onclick="copyAgentCommand('/als-teach ${safeId}')" title="Copy the command to learn this topic out of order"><span class="material-symbols-outlined" style="font-size:14px;">content_copy</span><span>Teach</span></button>`;
            }

            topicsHtml += `
              <div class="topic-list-row ${isActive ? 'active-focus-row' : ''}" data-topic-id="${escapeHtml(t.id)}">
                <div class="topic-left">
                  <span class="topic-index-badge" title="Topic ${escapeHtml(topicCode)}">${escapeHtml(topicCode)}</span>
                  ${statusBadge}
                  <button type="button" class="topic-title-text topic-title-btn" aria-expanded="${openDetailIds.has(t.id)}" onclick="toggleTopicDetail(this)" title="Show what this topic covers">${escapeHtml(t.title)}</button>
                  ${bridgePill}
                  ${estPill}
                </div>
                <div class="topic-actions">
                  ${primaryAction}
                  <button class="icon-btn-quiet" onclick="openTopicNote('${safeClusterId}', '${safeId}', '${safeTitle}')" title="Notes" aria-label="Notes for ${escapeHtml(t.title)}"><span class="material-symbols-outlined" style="font-size:17px;">edit_note</span></button>
                  ${isCompleted ? `<button class="icon-btn-quiet" onclick="openADRModal('${safeId}', '${safeTitle}')" title="Sign-off record" aria-label="Sign-off record for ${escapeHtml(t.title)}"><span class="material-symbols-outlined" style="font-size:17px;">verified</span></button>` : ''}
                </div>
                ${renderTopicDetail(t, topicCode).replace('<div class="topic-detail" hidden>', openDetailIds.has(t.id) ? '<div class="topic-detail">' : '<div class="topic-detail" hidden>')}
              </div>
            `;
          });

          if (topicsHtml) {
            const clusterPct = Math.round((clusterVerifiedCount / (clusterTopicsCount || 1)) * 100);
            clustersHtml += `
              <div class="cluster-box">
                <div class="cluster-header">
                  <div style="display:flex; align-items:center; gap:8px; min-width:0;">
                    <span class="cluster-code-pill">${escapeHtml(clusterCode)}</span>
                    <span class="cluster-name" title="${escapeHtml(cleanTitle)}">${escapeHtml(cleanTitle)}</span>
                  </div>
                  <div class="cluster-meta-right">
                    <div class="cluster-progress-micro-bar" title="${clusterVerifiedCount} of ${clusterTopicsCount} done (${clusterPct}%)">
                      <div class="cluster-progress-micro-fill" style="width: ${clusterPct}%;"></div>
                    </div>
                    <span class="cluster-stats-pill">${clusterVerifiedCount}/${clusterTopicsCount} done</span>
                  </div>
                </div>
                <div>${topicsHtml}</div>
              </div>
            `;
          }
        });

        const shouldBeOpen = (currentSearchTerm && tierHasSearchMatch) ||
                             (wasRenderedBefore ? openTierIds.has(tierElId) : (idx === 0)) ||
                             (currentTierFilter !== 'all');

        tierEl.className = `tier-accordion ${shouldBeOpen ? 'open' : ''}`;
        const tierPct = Math.round((tierVerifiedCount / (tierTopicsCount || 1)) * 100);
        const meta = tier.meta;

        tierEl.innerHTML = `
          <div class="tier-header" onclick="toggleTier('${escJsArg(tier.id)}')">
            <div style="display:flex; align-items:center; gap:12px; min-width:0;">
              <span class="material-symbols-outlined tier-chevron-icon" id="tier-chevron-${escapeHtml(tier.id)}">${shouldBeOpen ? 'expand_more' : 'chevron_right'}</span>
              <div style="min-width:0;">
                <div style="display:flex; align-items:center; gap:8px; flex-wrap:wrap;">
                  <span class="tier-title">${escapeHtml(meta.name)}</span>
                  ${meta.level ? `<span class="tier-level-badge" style="background-color:${meta.color}; color:${meta.textColor || '#ffffff'};">${escapeHtml(meta.level)}</span>` : ''}
                </div>
                <div class="tier-subtitle">${escapeHtml(meta.subtitle)}</div>
              </div>
            </div>
            <div style="display:flex; align-items:center; gap:8px; flex-shrink:0;">
              <span class="tier-badge">${tierVerifiedCount} of ${tierTopicsCount} done</span>
            </div>
          </div>
          <div class="tier-content" id="tier-content-${escapeHtml(tier.id)}">
            ${clustersHtml || '<div style="font-family:var(--font-mono); font-size:12px; color:var(--on-surface-variant); padding:10px;">No topics matching active filter.</div>'}
          </div>
        `;
        container.appendChild(tierEl);
      });

      // Update Search Count Badge & Empty Search State
      const countBadge = document.getElementById('search-count-badge');
      if (countBadge) {
        if (currentSearchTerm || currentTopicFilter !== 'all' || currentTrackFilter !== 'all' || currentTierFilter !== 'all') {
          countBadge.style.display = 'inline-block';
          countBadge.innerText = `Showing ${totalMatchingTopics} of ${totalTopicsCount} topics`;
        } else {
          countBadge.style.display = 'none';
        }
      }

      if (totalMatchingTopics === 0) {
        container.innerHTML = `
          <div class="empty-search-box">
            <span class="material-symbols-outlined" style="font-size:32px; color:var(--on-surface-variant); margin-bottom:8px;">search_off</span>
            <div style="font-family:var(--font-headline); font-size:14px; font-weight:700; text-transform:uppercase;">No matching topics found</div>
            <div style="font-family:var(--font-body); font-size:12px; color:var(--on-surface-variant); margin-top:4px;">No topics match the current filter query. Try selecting "All Tiers" or a forward tag like #transport, #0.1, or #consensus.</div>
            <button class="btn-ghost" style="margin-top:12px;" onclick="resetCurriculumFilters()"><span class="material-symbols-outlined" style="font-size:14px;">restart_alt</span><span>Reset All Filters</span></button>
          </div>
        `;
      }

      // Update meta text
      const pct = Math.round((totalVerifiedCount / (totalTopicsCount || 1)) * 100);
      document.getElementById('curriculum-view-meta').innerText = `${totalVerifiedCount} of ${totalTopicsCount} topics done (${pct}%)`;
    }

    function resetCurriculumFilters() {
      currentTopicFilter = 'all';
      currentTierFilter = 'all';
      currentTrackFilter = 'all';
      currentSearchTerm = '';
      const inp = document.getElementById('curriculum-search');
      if (inp) inp.value = '';
      const trk = document.getElementById('curriculum-track-select');
      if (trk) trk.value = 'all';
      const sts = document.getElementById('curriculum-status-select');
      if (sts) sts.value = 'all';
      document.querySelectorAll('.filter-pill').forEach(b => b.classList.toggle('active', b.getAttribute('data-filter') === 'all'));
      document.querySelectorAll('.tier-jump-btn').forEach(b => b.classList.toggle('active', b.getAttribute('data-tier') === 'all'));
      if (globalStatus?.manifest) {
        renderCurriculum(globalStatus.manifest);
      }
    }

    function toggleTier(tierId) {
      const el = document.getElementById(`tier-acc-${tierId}`);
      if (el) {
        el.classList.toggle('open');
        const chev = document.getElementById(`tier-chevron-${tierId}`);
        if (chev) chev.innerText = el.classList.contains('open') ? 'expand_more' : 'chevron_right';
      }
    }

    function toggleAllTiers() {
      const accordions = document.querySelectorAll('.tier-accordion');
      const anyOpen = Array.from(accordions).some(el => el.classList.contains('open'));
      accordions.forEach(el => {
        if (anyOpen) {
          el.classList.remove('open');
          const ch = el.querySelector('.tier-chevron-icon');
          if (ch) ch.innerText = 'chevron_right';
        } else {
          el.classList.add('open');
          const ch = el.querySelector('.tier-chevron-icon');
          if (ch) ch.innerText = 'expand_more';
        }
      });
    }

    function setTopicFilter(filter, btn) {
      currentTopicFilter = filter;
      const sts = document.getElementById('curriculum-status-select');
      if (sts) sts.value = filter;
      document.querySelectorAll('.filter-pill').forEach(b => b.classList.remove('active'));
      if (btn) btn.classList.add('active');
      if (globalStatus?.manifest) {
        renderCurriculum(globalStatus.manifest);
      }
    }

    function setTopicFilterSelect(val) {
      currentTopicFilter = val;
      document.querySelectorAll('.filter-pill').forEach(b => b.classList.toggle('active', b.getAttribute('data-filter') === val));
      if (globalStatus?.manifest) {
        renderCurriculum(globalStatus.manifest);
      }
    }

    function handleSearch(val) {
      currentSearchTerm = val.trim().replace(/^#/, '');
      const clearBtn = document.getElementById('search-clear-btn');
      if (clearBtn) clearBtn.style.display = val.length > 0 ? 'inline-flex' : 'none';
      if (globalStatus?.manifest) {
        renderCurriculum(globalStatus.manifest);
      }
    }

    function clearSearch() {
      const inp = document.getElementById('curriculum-search');
      if (inp) {
        inp.value = '';
        inp.focus();
      }
      handleSearch('');
    }

    // Interactive Topic Progression Status Menu Engine
    let pendingStatusChange = { topicId: null, targetStatus: null, currentStatus: null };

    function openTopicStatusMenu(event, topicId, currentStatus, topicTitle) {
      if (event) event.stopPropagation();
      pendingStatusChange = { topicId, targetStatus: null, currentStatus };

      const titleEl = document.getElementById('status-modal-topic-title');
      if (titleEl) titleEl.innerText = `${topicId}: ${topicTitle || ''}`;

      const confirmBox = document.getElementById('status-reset-confirm-box');
      if (confirmBox) confirmBox.style.display = 'none';

      ['verified', 'in_progress', 'not_started'].forEach(s => {
        const btn = document.getElementById(`opt-status-${s.replace('_', '-')}`);
        const check = document.getElementById(`check-${s.replace('_', '-')}`);
        if (btn) btn.classList.toggle('selected', s === currentStatus);
        if (check) check.style.display = (s === currentStatus) ? 'inline-flex' : 'none';
      });

      openModal('topic-status-modal');
    }

    async function selectTopicStatus(targetStatus) {
      if (!pendingStatusChange.topicId) return;
      if (targetStatus === pendingStatusChange.currentStatus) {
        closeModal('topic-status-modal');
        return;
      }

      // If un-verifying from verified to not_started or in_progress, ask for confirmation to prevent accidental manifest damage
      if (pendingStatusChange.currentStatus === 'verified' && targetStatus !== 'verified') {
        pendingStatusChange.targetStatus = targetStatus;
        const confirmBox = document.getElementById('status-reset-confirm-box');
        if (confirmBox) confirmBox.style.display = 'block';
        return;
      }

      pendingStatusChange.targetStatus = targetStatus;
      await executeConfirmedStatusChange();
    }

    async function executeConfirmedStatusChange() {
      const { topicId, targetStatus } = pendingStatusChange;
      if (!topicId || !targetStatus) return;

      try {
        const res = await fetch('/api/topic/status', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ topicId, status: targetStatus })
        });
        if (res.ok) {
          showToast(`Topic status updated to ${targetStatus.replace('_', ' ').toUpperCase()}`);
          closeModal('topic-status-modal');
          refreshData();
        } else {
          showToast('Failed to update topic status');
        }
      } catch (e) {
        showToast('Network error updating status');
      }
    }

    function cancelStatusConfirmation() {
      const confirmBox = document.getElementById('status-reset-confirm-box');
      if (confirmBox) confirmBox.style.display = 'none';
      pendingStatusChange.targetStatus = null;
    }

    // Fallback for script compatibility
    async function cycleTopicStatus(topicId, nextStatus) {
      pendingStatusChange = { topicId, targetStatus: nextStatus, currentStatus: null };
      await executeConfirmedStatusChange();
    }

    // Lesson & Simulator Modal Engine
    let currentLessonContext = {
      topicId: null,
      title: '',
      htmlPath: null,
      mdPath: null,
      activeFormat: 'html'
    };

    function toggleLessonFullscreen() {
      const box = document.getElementById('lesson-modal-box');
      const icon = document.getElementById('lesson-fullscreen-icon');
      if (!box) return;
      const isFull = box.classList.toggle('is-fullscreen');
      if (icon) icon.innerText = isFull ? 'fullscreen_exit' : 'fullscreen';
    }

    function closeLessonModal() {
      closeModal('lesson-modal');
      const iframe = document.getElementById('lesson-modal-iframe');
      if (iframe) {
        iframe.removeAttribute('srcdoc');
        iframe.src = '';
      }
      const box = document.getElementById('lesson-modal-box');
      if (box) box.classList.remove('is-fullscreen');
      const icon = document.getElementById('lesson-fullscreen-icon');
      if (icon) icon.innerText = 'fullscreen';
    }

    // Aliases for backwards compatibility
    const closeLessonWorkbench = closeLessonModal;

    async function switchLessonFormat(format) {
      currentLessonContext.activeFormat = 'html';
      const iframe = document.getElementById('lesson-modal-iframe');
      const mdView = document.getElementById('lesson-modal-markdown');
      const highlighters = document.getElementById('lesson-highlighter-controls');

      if (highlighters) highlighters.style.display = 'inline-flex';
      if (mdView) mdView.style.display = 'none';
      if (iframe) iframe.style.display = 'block';
      currentActiveArtifact = currentLessonContext.htmlPath;

      const isDark = document.documentElement.classList.contains('dark');
      const activePreset = localStorage.getItem('sds_theme_preset') || 'slate-clean';
      const lessonUrl = `/api/lesson?path=${encodeURIComponent(currentLessonContext.htmlPath)}&theme=${isDark ? 'dark' : 'light'}&preset=${encodeURIComponent(activePreset)}`;
      iframe.removeAttribute('srcdoc');
      iframe.onload = () => {
        try {
          if (iframe.contentDocument && iframe.contentDocument.body) {
            if (isDark) {
              iframe.contentDocument.documentElement.classList.add('dark');
              iframe.contentDocument.documentElement.classList.remove('light');
            } else {
              iframe.contentDocument.documentElement.classList.remove('dark');
              iframe.contentDocument.documentElement.classList.add('light');
            }
            iframe.contentDocument.documentElement.setAttribute('data-theme-preset', activePreset);
            iframe.contentDocument.documentElement.setAttribute('data-theme', activePreset);
            injectHighlightStylesIntoDoc(iframe.contentDocument);
            loadAndApplyHighlights(currentLessonContext.htmlPath, iframe.contentDocument.body, 'lesson');
          }
        } catch (e) {}
      };
      try {
        const probe = await fetch(lessonUrl, { method: 'GET' });
        if (probe.ok) {
          iframe.src = lessonUrl;
        } else {
          const safeCmd = `/als-teach ${currentLessonContext.topicId || ''}`.trim();
          const bg = getComputedStyle(document.documentElement).getPropertyValue('--surface') || '#0f172a';
          const fg = getComputedStyle(document.documentElement).getPropertyValue('--on-surface') || '#f8fafc';
          const card = getComputedStyle(document.documentElement).getPropertyValue('--surface-container') || '#1e293b';
          const border = getComputedStyle(document.documentElement).getPropertyValue('--border-color') || '#334155';
          const accent = getComputedStyle(document.documentElement).getPropertyValue('--primary-container') || '#ffcc00';
          const onAccent = getComputedStyle(document.documentElement).getPropertyValue('--on-primary-container') || '#1a1a1a';
          iframe.srcdoc = `<!DOCTYPE html><html><body style="margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;background:${bg};color:${fg};font-family:system-ui,-apple-system,sans-serif;padding:24px;box-sizing:border-box;"><div style="max-width:520px;background:${card};border:2px solid ${border};border-radius:10px;padding:24px;text-align:left;"><div style="font-size:11px;font-weight:800;letter-spacing:.08em;text-transform:uppercase;opacity:.75;margin-bottom:8px;">Lesson Artifact Not Authored Yet</div><h2 style="margin:0 0 8px 0;font-size:20px;">${escapeHtml(currentLessonContext.title || currentLessonContext.topicId)}</h2><p style="margin:0 0 16px 0;font-size:14px;line-height:1.6;opacity:.88;">Interactive HTML lessons are crafted live by <code>als-lesson-crafter</code> and verified by <code>als-pedagogy-auditor</code> when you start this topic.</p><div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;"><code style="padding:8px 12px;border-radius:6px;background:${bg};border:1px solid ${border};font-family:ui-monospace,monospace;font-size:13px;font-weight:700;">${escapeHtml(safeCmd)}</code><button onclick="navigator.clipboard && navigator.clipboard.writeText('${escJsArg(safeCmd)}'); this.innerText='Copied!';" style="padding:8px 14px;border-radius:6px;border:2px solid ${border};background:${accent};color:${onAccent};font-weight:800;font-size:12px;cursor:pointer;">Copy Command</button></div></div></body></html>`;
        }
      } catch (e) {
        iframe.src = lessonUrl;
      }
    }

    async function openLessonModal(topicId, title, explicitArtifact = '') {
      currentLessonContext.topicId = topicId;
      currentLessonContext.title = title;
      currentLessonContext.htmlPath = null;
      currentLessonContext.mdPath = null;

      document.getElementById('lesson-modal-title').innerText = title || topicId;
      document.getElementById('lesson-modal-subtitle').innerText = `TOPIC: ${topicId}`;

      const allLessons = globalStatus?.lessons || [];
      const cleanId = (topicId || '').replace(/^topic\./, '');
      const dashedId = cleanId.replace(/\./g, '-');
      const titleSlug = (title || '').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');

      // Check explicit artifact (convert any .md to .html)
      if (explicitArtifact) {
        if (explicitArtifact.endsWith('.html')) {
          currentLessonContext.htmlPath = explicitArtifact;
        } else if (explicitArtifact.endsWith('.md')) {
          currentLessonContext.htmlPath = explicitArtifact.replace(/\.md$/, '.html');
        }
      }

      // Check all lessons in directory by ID or title slug
      allLessons.forEach(l => {
        const fname = (l.filename || '').toLowerCase();
        const lpath = l.path || l.filename;
        if (!fname.endsWith('.html') || currentLessonContext.htmlPath) return;
        if (
          (cleanId && fname.includes(cleanId.toLowerCase())) ||
          (dashedId && fname.includes(dashedId.toLowerCase())) ||
          (titleSlug && titleSlug.length >= 6 && fname.includes(titleSlug))
        ) {
          currentLessonContext.htmlPath = lpath;
        }
      });

      // Default fallback
      if (!currentLessonContext.htmlPath) {
        currentLessonContext.htmlPath = `lessons/${dashedId}.html`;
      }

      const toggleGroup = document.getElementById('lesson-format-toggle');
      if (toggleGroup) toggleGroup.style.display = 'none';

      switchLessonFormat('html');
      openModal('lesson-modal');
    }

    // Alias for backward compatibility
    const openLessonWorkbench = (lessonRelPath, title) => {
      openLessonModal(lessonRelPath, title, lessonRelPath);
    };

    // Active Highlights Cache & State per Surface
    const activeHighlightsCache = {
      lesson: { path: '', list: [] },
      note: { path: '', list: [] },
      adr: { path: 'DECISIONS.md', list: [] }
    };

    function updateHighlightCountBadge(surfaceHint) {
      if (!surfaceHint) return;
      const cnt = activeHighlightsCache[surfaceHint]?.list?.length || 0;
      const el = document.getElementById(`${surfaceHint}-hl-count`);
      if (el) el.innerText = cnt;
      if (activeHighlightsSidebarSurface === surfaceHint) {
        const drawer = document.getElementById('highlights-drawer');
        if (drawer && drawer.classList.contains('is-open')) {
          renderHighlightsSidebar();
        }
      }
    }

    let activeHighlightsSidebarSurface = 'lesson';
    let activeHighlightsColorFilter = 'all';

    function closeHighlightsSidebar() {
      const drawer = document.getElementById('highlights-drawer');
      if (drawer) drawer.classList.remove('is-open');
    }

    function setHighlightsFilter(color) {
      activeHighlightsColorFilter = color || 'all';
      document.querySelectorAll('.hl-filter-pill').forEach(btn => {
        btn.classList.toggle('active', btn.getAttribute('data-hl-filter') === activeHighlightsColorFilter);
      });
      renderHighlightsSidebar();
    }

    function toggleHighlightsSidebar(surfaceHint) {
      const drawer = document.getElementById('highlights-drawer');
      if (!drawer) return;
      const isAlreadyOpen = drawer.classList.contains('is-open') && activeHighlightsSidebarSurface === surfaceHint;
      if (isAlreadyOpen) {
        closeHighlightsSidebar();
        return;
      }
      activeHighlightsSidebarSurface = surfaceHint || 'lesson';
      const searchEl = document.getElementById('hl-drawer-search');
      if (searchEl) searchEl.value = '';
      setHighlightsFilter('all');
      renderHighlightsSidebar();
      drawer.classList.add('is-open');
    }

    // Backwards-compatible alias
    const toggleHighlightsPopover = toggleHighlightsSidebar;

    function renderHighlightsSidebar() {
      const listEl = document.getElementById('hl-drawer-list');
      const countEl = document.getElementById('hl-drawer-count');
      const clearBtn = document.getElementById('hl-drawer-clear-btn');
      if (!listEl) return;

      const surfaceHint = activeHighlightsSidebarSurface || 'lesson';
      const cache = activeHighlightsCache[surfaceHint] || { list: [], path: '' };
      const allList = cache.list || [];
      if (countEl) countEl.innerText = allList.length;
      if (clearBtn) clearBtn.style.display = allList.length > 0 ? 'inline-flex' : 'none';

      const searchQ = (document.getElementById('hl-drawer-search')?.value || '').toLowerCase().trim();
      const filtered = allList.filter(hl => {
        const colorOk = (activeHighlightsColorFilter === 'all') || ((hl.color || 'yellow') === activeHighlightsColorFilter);
        const textOk = !searchQ || (hl.text || '').toLowerCase().includes(searchQ);
        return colorOk && textOk;
      });

      if (allList.length === 0) {
        listEl.innerHTML = `
          <div style="padding:28px 14px; text-align:center; color:var(--on-surface-variant); font-size:12px; line-height:1.6;">
            <span class="material-symbols-outlined" style="font-size:28px; opacity:0.5; display:block; margin-bottom:6px;">format_ink_highlighter</span>
            No highlights saved yet.<br/>Select any passage and click a color swatch to highlight it.
          </div>
        `;
        return;
      }

      if (filtered.length === 0) {
        listEl.innerHTML = `
          <div style="padding:24px 14px; text-align:center; color:var(--on-surface-variant); font-size:12px;">
            No highlights match your current filter.
          </div>
        `;
        return;
      }

      const colorLabels = {
        yellow: 'Yellow',
        emerald: 'Emerald',
        cyan: 'Cyan'
      };

      const escapeHtmlLocal = (str) => String(str || '')
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;');

      let html = '';
      filtered.forEach(hl => {
        const color = hl.color || 'yellow';
        const label = colorLabels[color] || color.toUpperCase();
        const rawText = (hl.text || '').replace(/\s+/g, ' ').trim();
        const stageMatch = (hl.paneId || '').match(/section-(\d+)/);
        const stageBadge = stageMatch ? `<span class="hl-sidebar-stage-badge">Stage ${stageMatch[1]}</span>` : '';
        const safePath = (cache.path || '').replace(/'/g, "\\'");
        const safeId = (hl.id || '').replace(/'/g, "\\'");

        html += `
          <div class="hl-sidebar-card" onclick="navigateToHighlight('${surfaceHint}', '${safeId}')">
            <div class="hl-sidebar-card-top">
              <div class="hl-sidebar-meta">
                <span class="hl-swatch-btn ${color}" style="width:10px; height:10px; pointer-events:none;"></span>
                <span>${label}</span>
                ${stageBadge}
              </div>
              <button type="button" class="hl-popover-del-btn" onclick="event.stopPropagation(); deleteSingleHighlight('${safePath}', '${safeId}', null, '${surfaceHint}')" title="Delete highlight">
                <span class="material-symbols-outlined" style="font-size:14px;">close</span>
              </button>
            </div>
            <div class="hl-sidebar-quote color-${color}">"${escapeHtmlLocal(rawText)}"</div>
            <div class="hl-sidebar-jump-hint">
              <span>Jump to passage</span>
              <span class="material-symbols-outlined" style="font-size:12px;">arrow_forward</span>
            </div>
          </div>
        `;
      });
      listEl.innerHTML = html;
    }

    function navigateToHighlight(surfaceHint, hlId) {
      if (!hlId) return;
      const cache = activeHighlightsCache[surfaceHint] || { list: [], path: '' };
      const hl = (cache.list || []).find(item => item.id === hlId);

      let targetDoc = document;
      let targetContainer = null;

      if (surfaceHint === 'lesson') {
        const iframe = document.getElementById('lesson-modal-iframe');
        if (!iframe || !iframe.contentDocument) return;
        targetDoc = iframe.contentDocument;
        targetContainer = targetDoc.body;
        if (hl && hl.paneId && iframe.contentWindow && typeof iframe.contentWindow.switchSectionTab === 'function') {
          const targetTabId = hl.paneId.replace(/^pane-/, '');
          try { iframe.contentWindow.switchSectionTab(targetTabId); } catch (e) {}
        }
      } else if (surfaceHint === 'note') {
        if (currentNoteMode === 'edit') {
          setNoteMode('view');
        }
        targetContainer = document.getElementById('note-view-body');
      } else if (surfaceHint === 'adr') {
        targetContainer = document.getElementById('adr-modal-content');
      }

      const findAndPulse = () => {
        let marks = Array.from(targetDoc.querySelectorAll(`mark[data-hl-id="${hlId}"]`));
        if (marks.length === 0 && hl && targetContainer) {
          renderHighlightsInContainer(targetContainer, [hl], cache.path, surfaceHint);
          marks = Array.from(targetDoc.querySelectorAll(`mark[data-hl-id="${hlId}"]`));
        }
        if (marks.length > 0) {
          try {
            marks[0].scrollIntoView({ behavior: 'smooth', block: 'center' });
          } catch (e) {
            marks[0].scrollIntoView();
          }
          marks.forEach(m => {
            m.classList.remove('als-hl-pulse');
            void m.offsetWidth;
            m.classList.add('als-hl-pulse');
          });
          setTimeout(() => {
            marks.forEach(m => m.classList.remove('als-hl-pulse'));
          }, 1500);
          if (window.innerWidth < 768) {
            closeHighlightsSidebar();
          }
        } else {
          showToast('Highlight passage not found in current view');
        }
      };

      setTimeout(findAndPulse, 60);
    }

    // Universal Highlighting Engine (DOM TreeWalker & Multi-Surface Persistence)
    function injectHighlightStylesIntoDoc(doc) {
      if (!doc || doc.getElementById('als-highlight-styles')) return;
      const st = doc.createElement('style');
      st.id = 'als-highlight-styles';
      st.textContent = `
        ::selection {
          background-color: rgba(0, 229, 255, 0.28) !important;
          color: inherit !important;
        }
        html.dark ::selection {
          background-color: rgba(0, 229, 255, 0.32) !important;
          color: inherit !important;
        }
        html::selection,
        html.dark::selection,
        html:not(.dark)::selection,
        body::selection,
        html.dark body::selection,
        html:not(.dark) body::selection,
        main::selection,
        html.dark main::selection,
        html:not(.dark) main::selection,
        section::selection,
        html.dark section::selection,
        html:not(.dark) section::selection,
        article::selection,
        html.dark article::selection,
        html:not(.dark) article::selection,
        header::selection,
        html.dark header::selection,
        html:not(.dark) header::selection,
        footer::selection,
        html.dark footer::selection,
        html:not(.dark) footer::selection {
          background-color: transparent !important;
        }

        /* Suppress selection on inline tooltip cues and popovers to prevent selection leak artifacts */
        .jargon-tooltip-wrapper,
        .jargon-tooltip-wrapper *,
        .jargon-inline-cue,
        .jargon-inline-cue *,
        .jargon-pill-cue,
        .jargon-pill-cue *,
        .jargon-popover-card,
        .jargon-popover-card *,
        .als-hl-del-btn,
        .als-hl-del-btn * {
          -webkit-user-select: none !important;
          -moz-user-select: none !important;
          -ms-user-select: none !important;
          user-select: none !important;
        }
        .jargon-tooltip-wrapper::selection,
        .jargon-tooltip-wrapper *::selection,
        .jargon-inline-cue::selection,
        .jargon-inline-cue *::selection,
        .jargon-pill-cue::selection,
        .jargon-pill-cue *::selection,
        .jargon-popover-card::selection,
        .jargon-popover-card *::selection,
        .als-hl-del-btn::selection,
        .als-hl-del-btn *::selection {
          background-color: transparent !important;
          background: transparent !important;
          color: inherit !important;
          -webkit-text-fill-color: inherit !important;
        }

        p, .editorial-lead, h1, h2, h3, h4, h5, h6, li, blockquote,
        .notion-p, .notion-h1, .notion-h2, .notion-h3 {
          width: fit-content !important;
          max-width: 100% !important;
        }
        .als-highlight {
          border-radius: 0;
          padding: 1px 0;
          margin: 0;
          cursor: text;
          position: relative;
          transition: filter 0.12s ease;
          font-weight: 500;
          box-decoration-break: clone;
          -webkit-box-decoration-break: clone;
        }
        .als-highlight.als-hl-head {
          border-top-left-radius: 3px;
          border-bottom-left-radius: 3px;
          padding-left: 2px;
        }
        .als-highlight.als-hl-tail {
          border-top-right-radius: 3px;
          border-bottom-right-radius: 3px;
          padding-right: 2px;
        }
        .als-highlight.is-hovered {
          filter: brightness(0.92);
        }
        html.dark .als-highlight.is-hovered,
        .dark .als-highlight.is-hovered {
          filter: brightness(1.22);
        }
        @keyframes sdsHlPulse {
          0%, 100% { box-shadow: 0 0 0 0 rgba(250, 204, 21, 0); }
          25%, 65% { box-shadow: 0 0 0 4px rgba(250, 204, 21, 0.8); }
        }
        .als-highlight.als-hl-pulse {
          animation: sdsHlPulse 1.4s ease-in-out;
        }
        .als-hl-del-btn {
          display: none;
          position: absolute;
          top: -9px;
          right: -8px;
          background: #dc2626;
          color: #ffffff;
          font-family: ui-monospace, SFMono-Regular, monospace;
          font-size: 10px;
          font-weight: 800;
          line-height: 12px;
          width: 14px;
          height: 14px;
          border-radius: 50%;
          border: 1.5px solid #ffffff;
          padding: 0;
          cursor: pointer;
          z-index: 60;
          box-shadow: 0 1px 4px rgba(0,0,0,0.5);
          user-select: none;
          pointer-events: auto;
        }
        .als-highlight.is-hovered .als-hl-del-btn,
        .als-hl-tail:hover .als-hl-del-btn {
          display: inline-flex;
          align-items: center;
          justify-content: center;
        }
        .als-hl-yellow {
          background-color: #fef08a !important;
          color: #1a1a1a !important;
          border-bottom: 2px solid #eab308;
        }
        html.dark .als-hl-yellow, .dark .als-hl-yellow {
          background-color: rgba(250, 204, 21, 0.35) !important;
          color: #fef08a !important;
          border-bottom: 2px solid #facc15;
        }
        .als-hl-emerald {
          background-color: #a7f3d0 !important;
          color: #064e3b !important;
          border-bottom: 2px solid #10b981;
        }
        html.dark .als-hl-emerald, .dark .als-hl-emerald {
          background-color: rgba(16, 185, 129, 0.3) !important;
          color: #6ee7b7 !important;
          border-bottom: 2px solid #10b981;
        }
        .als-hl-cyan {
          background-color: #bae6fd !important;
          color: #0369a1 !important;
          border-bottom: 2px solid #0284c7;
        }
        html.dark .als-hl-cyan, .dark .als-hl-cyan {
          background-color: rgba(56, 189, 248, 0.3) !important;
          color: #7dd3fc !important;
          border-bottom: 2px solid #38bdf8;
        }
      `;
      (doc.head || doc.body).appendChild(st);
    }

    function renderHighlightsInContainer(container, highlights, artifactPath, surfaceHint = null) {
      if (!container || !highlights || !Array.isArray(highlights) || highlights.length === 0) return;
      const doc = container.ownerDocument || document;

      injectHighlightStylesIntoDoc(doc);

      highlights.forEach(hl => {
        if (!hl || !hl.text) return;
        const rawSearch = hl.text;
        const normalizedSearch = rawSearch.replace(/[\s\u00A0]+/g, ' ').trim();
        if (!normalizedSearch) return;

        // Skip if this exact highlight is already rendered in container
        if (hl.id && container.querySelector(`mark[data-hl-id="${hl.id}"]`)) {
          return;
        }

        // Scope search container if paneId is present to prevent cross-pane/sidebar collisions
        let searchRoot = container;
        if (hl.paneId) {
          const scoped = doc.getElementById(hl.paneId) || container.querySelector('#' + hl.paneId);
          if (scoped) searchRoot = scoped;
        }

        // Build continuous text and character offset map across all visible text nodes
        const walker = doc.createTreeWalker(
          searchRoot,
          NodeFilter.SHOW_TEXT,
          {
            acceptNode: function(node) {
              if (!node.nodeValue) return NodeFilter.FILTER_REJECT;
              const p = node.parentElement;
              if (!p) return NodeFilter.FILTER_REJECT;
              // Skip script, style, inputs, popover cards, delete buttons, and SVG/animation elements
              // (wrapping SVG text nodes in HTML <mark> hides them from the browser renderer).
              if (p.namespaceURI === 'http://www.w3.org/2000/svg' || p.closest('svg, .jargon-popover-card, .als-hl-del-btn, script, style, textarea, input, select, noscript')) {
                return NodeFilter.FILTER_REJECT;
              }
              return NodeFilter.FILTER_ACCEPT;
            }
          }
        );

        let flatText = '';
        const charMap = []; // index in flatText -> { node, offset, isVirtual }
        let textNode;
        let prevWasSpace = false;
        let lastBlock = null;

        const isBlockTag = (t) => ['p', 'div', 'article', 'section', 'header', 'footer', 'li', 'blockquote', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'pre', 'table', 'tr'].includes(t);
        const findBlock = (node) => {
          let c = node.parentElement;
          while (c && c !== searchRoot) {
            if (c.tagName && isBlockTag(c.tagName.toLowerCase())) return c;
            c = c.parentElement;
          }
          return null;
        };

        while (textNode = walker.nextNode()) {
          const block = findBlock(textNode);
          if (lastBlock && block && block !== lastBlock && !prevWasSpace && flatText.length > 0) {
            flatText += ' ';
            charMap.push({ node: textNode, offset: 0, isVirtual: true });
            prevWasSpace = true;
          }
          lastBlock = block;

          const val = textNode.nodeValue;
          for (let i = 0; i < val.length; i++) {
            const ch = val[i];
            const isSpace = /[\s\u00A0]/.test(ch);
            if (isSpace) {
              if (!prevWasSpace && flatText.length > 0) {
                flatText += ' ';
                charMap.push({ node: textNode, offset: i, isVirtual: false });
                prevWasSpace = true;
              }
            } else {
              flatText += ch;
              charMap.push({ node: textNode, offset: i, isVirtual: false });
              prevWasSpace = false;
            }
          }
        }

        if (flatText.length === 0) return;

        // Collect all candidate occurrence matches
        const occurrences = [];
        const normLower = normalizedSearch.toLowerCase();
        const flatLower = flatText.toLowerCase();
        let curIdx = 0;
        while (curIdx < flatLower.length) {
          const found = flatLower.indexOf(normLower, curIdx);
          if (found === -1) break;
          occurrences.push({ index: found, length: normalizedSearch.length });
          curIdx = found + 1;
        }

        let matchIdx = -1;
        let matchLen = normalizedSearch.length;

        if (occurrences.length === 1) {
          matchIdx = occurrences[0].index;
          matchLen = occurrences[0].length;
        } else if (occurrences.length > 1) {
          // Disambiguate using prefix and suffix context
          let bestScore = -1;
          let bestOcc = occurrences[0];
          const cleanPre = (hl.prefix || '').replace(/[\s\u00A0]+/g, ' ').trim().toLowerCase();
          const cleanSuf = (hl.suffix || '').replace(/[\s\u00A0]+/g, ' ').trim().toLowerCase();

          occurrences.forEach(occ => {
            let score = 0;
            if (cleanPre) {
              const textBefore = flatLower.slice(Math.max(0, occ.index - cleanPre.length - 12), occ.index).trim();
              if (textBefore.endsWith(cleanPre) || cleanPre.endsWith(textBefore)) {
                score += 20;
              } else {
                for (let len = Math.min(cleanPre.length, 15); len >= 4; len--) {
                  if (textBefore.endsWith(cleanPre.slice(-len))) {
                    score += len;
                    break;
                  }
                }
              }
            }
            if (cleanSuf) {
              const textAfter = flatLower.slice(occ.index + occ.length, occ.index + occ.length + cleanSuf.length + 12).trim();
              if (textAfter.startsWith(cleanSuf) || cleanSuf.startsWith(textAfter)) {
                score += 20;
              } else {
                for (let len = Math.min(cleanSuf.length, 15); len >= 4; len--) {
                  if (textAfter.startsWith(cleanSuf.slice(0, len))) {
                    score += len;
                    break;
                  }
                }
              }
            }
            if (score > bestScore) {
              bestScore = score;
              bestOcc = occ;
            }
          });

          matchIdx = bestOcc.index;
          matchLen = bestOcc.length;
        } else {
          // Fallback regex or punctuation-trimmed
          try {
            const escaped = normalizedSearch.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
            const pattern = new RegExp(escaped.replace(/\s+/g, '\\s+'), 'i');
            const m = pattern.exec(flatText);
            if (m) {
              matchIdx = m.index;
              matchLen = m[0].length;
            }
          } catch (e) {}

          if (matchIdx === -1) {
            const trimmedPunct = normalizedSearch.replace(/^[.,:;"'!?()[\]{}]+|[.,:;"'!?()[\]{}]+$/g, '').trim();
            if (trimmedPunct && trimmedPunct.length > 6) {
              matchIdx = flatLower.indexOf(trimmedPunct.toLowerCase());
              matchLen = trimmedPunct.length;
            }
          }
        }

        if (matchIdx === -1 || matchIdx >= charMap.length) return;

        const startChar = matchIdx;
        const endChar = Math.min(matchIdx + matchLen - 1, charMap.length - 1);

        // Group character indices by text node in DOM order
        const nodeMap = new Map();
        for (let k = startChar; k <= endChar; k++) {
          const item = charMap[k];
          if (!item || !item.node || item.isVirtual) continue;
          if (!nodeMap.has(item.node)) {
            nodeMap.set(item.node, { minOffset: item.offset, maxOffset: item.offset });
          } else {
            const entry = nodeMap.get(item.node);
            if (item.offset < entry.minOffset) entry.minOffset = item.offset;
            if (item.offset > entry.maxOffset) entry.maxOffset = item.offset;
          }
        }

        const markElements = [];
        nodeMap.forEach((range, tNode) => {
          const parentEl = tNode.parentElement;
          if (!tNode.parentNode || !parentEl) return;
          if (parentEl.namespaceURI === 'http://www.w3.org/2000/svg' || parentEl.closest('svg')) return;
          const nodeLen = tNode.nodeValue.length;
          const start = Math.max(0, Math.min(range.minOffset, nodeLen));
          const end = Math.max(start, Math.min(range.maxOffset + 1, nodeLen));
          if (start >= end) return;

          let targetNode = tNode;
          if (start > 0) {
            targetNode = tNode.splitText(start);
          }
          if (end - start < targetNode.nodeValue.length) {
            targetNode.splitText(end - start);
          }

          const mark = doc.createElement('mark');
          mark.className = `als-highlight als-hl-${hl.color || 'yellow'}`;
          mark.dataset.hlId = hl.id || '';

          if (targetNode.parentNode) {
            targetNode.parentNode.replaceChild(mark, targetNode);
            mark.appendChild(targetNode);
            markElements.push(mark);
          }
        });

        const totalMarks = markElements.length;
        markElements.forEach((m, idx) => {
          if (totalMarks === 1) {
            m.classList.add('als-hl-solo', 'als-hl-head', 'als-hl-tail');
          } else if (idx === 0) {
            m.classList.add('als-hl-head');
          } else if (idx === totalMarks - 1) {
            m.classList.add('als-hl-tail');
          } else {
            m.classList.add('als-hl-mid');
          }

          // Hover synchronization across all slices
          m.addEventListener('mouseenter', () => {
            markElements.forEach(other => other.classList.add('is-hovered'));
          });
          m.addEventListener('mouseleave', () => {
            markElements.forEach(other => other.classList.remove('is-hovered'));
          });
        });

        // Dedicated delete button attached ONLY to the tail slice
        if (totalMarks > 0) {
          const tailMark = markElements[totalMarks - 1];
          const delBtn = doc.createElement('button');
          delBtn.className = 'als-hl-del-btn';
          delBtn.type = 'button';
          delBtn.title = `Delete ${hl.color || 'yellow'} highlight`;
          delBtn.innerHTML = '&times;';
          delBtn.onclick = (e) => {
            e.stopPropagation();
            e.preventDefault();
            const fn = window.deleteSingleHighlight || window.parent?.deleteSingleHighlight;
            if (typeof fn === 'function') {
              fn(artifactPath, hl.id, tailMark, surfaceHint);
            }
          };
          tailMark.appendChild(delBtn);
        }
      });

      // Synchronize iframe global functions
      const iframe = document.getElementById('lesson-modal-iframe');
      if (iframe && iframe.contentWindow) {
        iframe.contentWindow.deleteSingleHighlight = deleteSingleHighlight;
        iframe.contentWindow.clearActiveHighlights = clearActiveHighlights;
        iframe.contentWindow.clearAllSelectionArtifacts = clearAllSelectionArtifacts;
      }
    }

    function clearAllSelectionArtifacts() {
      const clearInWindow = (win) => {
        if (!win) return;
        try {
          const sel = win.getSelection ? win.getSelection() : null;
          if (sel) {
            if (typeof sel.removeAllRanges === 'function') sel.removeAllRanges();
            if (typeof sel.empty === 'function') sel.empty();
          }
        } catch (e) {}
        try {
          if (win.document && typeof win.document.getSelection === 'function') {
            const docSel = win.document.getSelection();
            if (docSel && typeof docSel.removeAllRanges === 'function') docSel.removeAllRanges();
          }
        } catch (e) {}
      };

      clearInWindow(window);
      const iframes = [
        document.getElementById('lesson-modal-iframe'),
        document.getElementById('workbench-iframe')
      ];
      iframes.forEach(iframe => {
        if (iframe && iframe.contentWindow) {
          clearInWindow(iframe.contentWindow);
        }
      });
    }

    async function loadAndApplyHighlights(artifactPath, container, surfaceHint = 'lesson') {
      if (!artifactPath || !container) return;
      if (activeHighlightsCache[surfaceHint]) {
        activeHighlightsCache[surfaceHint].path = artifactPath;
      }
      try {
        const res = await fetch(`/api/highlights?artifact=${encodeURIComponent(artifactPath)}`);
        if (res.ok) {
          const data = await res.json();
          const highlights = Array.isArray(data) ? data : (data.highlights || []);
          if (activeHighlightsCache[surfaceHint]) {
            activeHighlightsCache[surfaceHint].list = highlights;
          }
          updateHighlightCountBadge(surfaceHint);
          renderHighlightsInContainer(container, highlights, artifactPath, surfaceHint);
        }
      } catch (e) {
        console.warn('Failed to load highlights for', artifactPath, e);
      }
    }

    // Alias for backwards compatibility
    async function loadHighlightsForCurrentArtifact() {
      if (!currentActiveArtifact) return;
      const container = document.getElementById('lesson-modal-markdown');
      if (container) loadAndApplyHighlights(currentActiveArtifact, container, 'lesson');
    }

    async function applyHighlight(color, surfaceHint = null) {
      let artifactPath = '';
      let targetContainer = null;
      let targetDoc = document;
      let selectedText = '';
      let selObj = null;
      let prefix = '';
      let suffix = '';
      let paneId = null;

      const adrModal = document.getElementById('adr-modal');
      const noteModal = document.getElementById('note-modal');
      const lessonModal = document.getElementById('lesson-modal');

      if (surfaceHint === 'adr' || (adrModal && adrModal.classList.contains('active'))) {
        surfaceHint = 'adr';
        artifactPath = 'DECISIONS.md';
        targetContainer = document.getElementById('adr-modal-content');
        selObj = window.getSelection();
      } else if (surfaceHint === 'note' || (noteModal && noteModal.classList.contains('active'))) {
        surfaceHint = 'note';
        artifactPath = activeNoteRelPath;
        targetContainer = document.getElementById('note-view-body');
        selObj = window.getSelection();
      } else if (surfaceHint === 'lesson' || (lessonModal && lessonModal.classList.contains('active'))) {
        surfaceHint = 'lesson';
        artifactPath = currentLessonContext.htmlPath;
        const iframe = document.getElementById('lesson-modal-iframe');
        if (iframe && iframe.contentDocument) {
          targetDoc = iframe.contentDocument;
          targetContainer = iframe.contentDocument.body;
          selObj = iframe.contentWindow ? iframe.contentWindow.getSelection() : null;
        }
      }

      // Fallback: If no selection from primary focus, check iframe selection
      if ((!selObj || !selObj.toString().trim()) && lessonModal && lessonModal.classList.contains('active')) {
        const iframe = document.getElementById('lesson-modal-iframe');
        if (iframe && iframe.contentWindow) {
          const ifSel = iframe.contentWindow.getSelection();
          if (ifSel && ifSel.toString().trim()) {
            targetDoc = iframe.contentDocument;
            targetContainer = iframe.contentDocument.body;
            artifactPath = currentLessonContext.htmlPath;
            selObj = ifSel;
            surfaceHint = 'lesson';
          }
        }
      }

      if (!selObj || selObj.rangeCount === 0 || !selObj.toString().trim()) {
        showToast('Please select text with your cursor first to highlight');
        return;
      }
      if (!artifactPath) {
        showToast('No active document to highlight');
        return;
      }

      const range = selObj.getRangeAt(0);
      const startNode = range.startContainer;
      const startEl = startNode.nodeType === Node.ELEMENT_NODE ? startNode : startNode.parentElement;
      const endNode = range.endContainer;
      const endEl = endNode.nodeType === Node.ELEMENT_NODE ? endNode : endNode.parentElement;
      const startInSvg = !!(startEl && (startEl.namespaceURI === 'http://www.w3.org/2000/svg' || startEl.closest('svg')));
      const endInSvg = !!(endEl && (endEl.namespaceURI === 'http://www.w3.org/2000/svg' || endEl.closest('svg')));
      if (startInSvg && endInSvg) {
        clearAllSelectionArtifacts();
        showToast('SVG diagram labels cannot be highlighted');
        return;
      }
      const paneEl = startEl ? startEl.closest('.section-pane, [id^="pane-"]') : null;
      paneId = paneEl ? paneEl.id : null;

      // Extract cleaned text without tooltips, scripts, delete buttons, or SVG internals
      const cloned = range.cloneContents();
      cloned.querySelectorAll('.jargon-popover-card, .als-hl-del-btn, script, style, svg').forEach(el => el.remove());
      selectedText = (cloned.textContent || selObj.toString()).replace(/[\r\n\t]+/g, ' ').replace(/[\s\u00A0]+/g, ' ').trim();

      if (!selectedText) {
        showToast('Please select text with your cursor first to highlight');
        return;
      }

      // Capture prefix and suffix context for robust occurrence disambiguation
      try {
        const rootContainer = paneEl || (startEl ? startEl.closest('.narrative-prose, article, main, body') : null) || targetDoc.body;
        const preRange = targetDoc.createRange();
        preRange.selectNodeContents(rootContainer);
        preRange.setEnd(range.startContainer, range.startOffset);
        const preCloned = preRange.cloneContents();
        preCloned.querySelectorAll('.jargon-popover-card, .als-hl-del-btn, script, style, svg').forEach(el => el.remove());
        const preText = (preCloned.textContent || '').replace(/[\r\n\t]+/g, ' ').replace(/[\s\u00A0]+/g, ' ');
        prefix = preText.slice(-40);

        const postRange = targetDoc.createRange();
        postRange.selectNodeContents(rootContainer);
        postRange.setStart(range.endContainer, range.endOffset);
        const postCloned = postRange.cloneContents();
        postCloned.querySelectorAll('.jargon-popover-card, .als-hl-del-btn, script, style, svg').forEach(el => el.remove());
        const postText = (postCloned.textContent || '').replace(/[\r\n\t]+/g, ' ').replace(/[\s\u00A0]+/g, ' ');
        suffix = postText.slice(0, 40);
      } catch (e) {
        prefix = '';
        suffix = '';
      }

      const hlObj = {
        id: `hl_${Date.now()}_${Math.random().toString(36).substr(2, 5)}`,
        color: color,
        text: selectedText,
        prefix: prefix,
        suffix: suffix,
        paneId: paneId
      };

      // Clear selection BEFORE mutating DOM so browser does not orphan active selection rects
      clearAllSelectionArtifacts();

      try {
        const res = await fetch(`/api/highlights?artifact=${encodeURIComponent(artifactPath)}`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify([hlObj])
        });
        if (res.ok) {
          if (surfaceHint && activeHighlightsCache[surfaceHint]) {
            activeHighlightsCache[surfaceHint].list.push(hlObj);
            updateHighlightCountBadge(surfaceHint);
          }
          if (targetContainer) {
            renderHighlightsInContainer(targetContainer, [hlObj], artifactPath, surfaceHint);
          }
          // Thoroughly clear selection AFTER DOM mutation
          clearAllSelectionArtifacts();
          showToast(`Highlighted in ${color.toUpperCase()}`);
        } else {
          showToast('Failed to save highlight');
        }
      } catch (e) {
        showToast('Network error saving highlight');
      }
    }

    async function deleteSingleHighlight(artifactPath, hlId, markElement, surfaceHint = null) {
      if (!artifactPath || !hlId) return;
      clearAllSelectionArtifacts();
      try {
        const res = await fetch(`/api/highlights?artifact=${encodeURIComponent(artifactPath)}&id=${encodeURIComponent(hlId)}`, {
          method: 'DELETE'
        });
        if (res.ok) {
          const unwrapMarks = (rootDoc) => {
            if (!rootDoc) return;
            rootDoc.querySelectorAll(`mark[data-hl-id="${hlId}"]`).forEach(m => {
              const p = m.parentNode;
              if (p) {
                while (m.firstChild) {
                  if (m.firstChild.classList && m.firstChild.classList.contains('als-hl-del-btn')) {
                    m.removeChild(m.firstChild);
                  } else {
                    p.insertBefore(m.firstChild, m);
                  }
                }
                p.removeChild(m);
                p.normalize();
              }
            });
          };
          unwrapMarks(document);
          const iframe = document.getElementById('lesson-modal-iframe');
          if (iframe && iframe.contentDocument) unwrapMarks(iframe.contentDocument);
          clearAllSelectionArtifacts();

          if (surfaceHint && activeHighlightsCache[surfaceHint]) {
            activeHighlightsCache[surfaceHint].list = (activeHighlightsCache[surfaceHint].list || []).filter(h => h.id !== hlId);
            updateHighlightCountBadge(surfaceHint);
          } else {
            Object.keys(activeHighlightsCache).forEach(s => {
              activeHighlightsCache[s].list = (activeHighlightsCache[s].list || []).filter(h => h.id !== hlId);
              updateHighlightCountBadge(s);
            });
          }
          showToast('Highlight removed');
        }
      } catch (e) {
        showToast('Error removing highlight');
      }
    }

    async function clearActiveHighlights(surfaceHint = null) {
      let artifactPath = '';
      let targetContainer = null;
      clearAllSelectionArtifacts();

      const adrModal = document.getElementById('adr-modal');
      const noteModal = document.getElementById('note-modal');
      const lessonModal = document.getElementById('lesson-modal');

      if (surfaceHint === 'adr' || (adrModal && adrModal.classList.contains('active'))) {
        surfaceHint = 'adr';
        artifactPath = 'DECISIONS.md';
        targetContainer = document.getElementById('adr-modal-content');
      } else if (surfaceHint === 'note' || (noteModal && noteModal.classList.contains('active'))) {
        surfaceHint = 'note';
        artifactPath = activeNoteRelPath;
        targetContainer = document.getElementById('note-view-body');
      } else if (surfaceHint === 'lesson' || (lessonModal && lessonModal.classList.contains('active'))) {
        surfaceHint = 'lesson';
        artifactPath = currentLessonContext.htmlPath;
        const iframe = document.getElementById('lesson-modal-iframe');
        targetContainer = iframe?.contentDocument?.body;
      }

      if (!artifactPath && surfaceHint && activeHighlightsCache[surfaceHint]?.path) {
        artifactPath = activeHighlightsCache[surfaceHint].path;
      }

      if (!artifactPath) return;

      try {
        const res = await fetch(`/api/highlights?artifact=${encodeURIComponent(artifactPath)}`, {
          method: 'DELETE'
        });
        if (res.ok) {
          const clearMarks = (cnt) => {
            if (!cnt) return;
            cnt.querySelectorAll('.als-highlight').forEach(mark => {
              const parent = mark.parentNode;
              if (parent) {
                while (mark.firstChild) {
                  if (mark.firstChild.nodeType === 1 && mark.firstChild.classList && mark.firstChild.classList.contains('als-hl-del-btn')) {
                    mark.removeChild(mark.firstChild);
                  } else {
                    parent.insertBefore(mark.firstChild, mark);
                  }
                }
                parent.removeChild(mark);
                parent.normalize();
              }
            });
          };

          clearMarks(targetContainer);
          clearMarks(document.getElementById('lesson-modal-markdown'));
          clearMarks(document.getElementById('note-view-body'));
          clearMarks(document.getElementById('adr-modal-content'));
          const iframe = document.getElementById('lesson-modal-iframe');
          if (iframe && iframe.contentDocument) clearMarks(iframe.contentDocument.body);
          clearAllSelectionArtifacts();

          if (surfaceHint && activeHighlightsCache[surfaceHint]) {
            activeHighlightsCache[surfaceHint].list = [];
            updateHighlightCountBadge(surfaceHint);
          }
          showToast('All highlights cleared');
        }
      } catch (e) {
        showToast('Error clearing highlights');
      }
    }

    // Attach functions globally so iframe click handlers never fail
    window.deleteSingleHighlight = deleteSingleHighlight;
    window.clearActiveHighlights = clearActiveHighlights;
    window.clearAllSelectionArtifacts = clearAllSelectionArtifacts;

    // Notion-Grade Rich Text Note Workbench Engine (Read & Rich Edit only)
    let currentNoteMode = 'view'; // 'view' | 'edit'
    let currentNoteSavedContent = '';
    let isNoteDirty = false;
    let noteAutoSaveTimer = null;
    let noteHistoryTimer = null;
    let noteSlashMenuOpen = false;
    let noteSlashRange = null;
    let noteSlashSelectedIdx = 0;
    let noteSlashFiltered = [];

    const NOTE_EMPTY_HTML = '<div style="font-family:var(--font-mono); color:var(--on-surface-variant); padding:16px 0; line-height:1.7;">No note recorded yet for this topic.<br/>Switch to <strong>Edit</strong> mode to start writing, or type <code>/</code> for Notion-style blocks, code, and Mermaid flowcharts.</div>';

    const NOTE_SLASH_COMMANDS = [
      { id: 'h1', label: 'Heading 1', desc: '# Large section title', action: () => applyRichBlock('H1') },
      { id: 'h2', label: 'Heading 2', desc: '## Subsection heading', action: () => applyRichBlock('H2') },
      { id: 'h3', label: 'Heading 3', desc: '### Topic heading', action: () => applyRichBlock('H3') },
      { id: 'text', label: 'Text', desc: 'Plain paragraph block', action: () => applyRichBlock('P') },
      { id: 'bullet', label: 'Bullet List', desc: '- Unordered list', action: () => applyRichList('ul') },
      { id: 'numbered', label: 'Numbered List', desc: '1. Ordered list', action: () => applyRichList('ol') },
      { id: 'todo', label: 'To-do Checklist', desc: 'Interactive task item', action: () => insertRichBlockTemplate('todo') },
      { id: 'quote', label: 'Blockquote', desc: '> Key insight quote', action: () => insertRichBlockTemplate('quote') },
      { id: 'callout', label: 'Invariant Callout', desc: '[!INVARIANT] highlight box', action: () => insertRichBlockTemplate('callout') },
      { id: 'mermaid', label: 'Mermaid Flowchart', desc: 'Interactive SVG flowchart diagram', action: () => insertRichBlockTemplate('mermaid') },
      { id: 'code', label: 'Code Block', desc: 'Fenced code block with language', action: () => insertRichBlockTemplate('code') },
      { id: 'table', label: 'Trade-off Table', desc: 'Editable comparison matrix', action: () => insertRichBlockTemplate('table') },
      { id: 'template', label: 'Reference Note Template', desc: 'Clean architecture reference scaffold', action: () => insertRichBlockTemplate('template') },
      { id: 'divider', label: 'Divider', desc: '--- Horizontal rule', action: () => insertRichBlockTemplate('divider') }
    ];

    // Conflict-Free Custom Undo / Redo Stack (Never collides with browser native stack)
    const NoteHistoryManager = {
      undoStack: [],
      redoStack: [],
      maxSize: 150,
      lastPushTime: 0,

      reset(initialMd) {
        this.undoStack = [{ md: initialMd || '', caretOffset: 0 }];
        this.redoStack = [];
        this.lastPushTime = Date.now();
        this.updateButtons();
      },

      getCaretOffset(root) {
        try {
          const sel = window.getSelection();
          if (!sel || sel.rangeCount === 0 || !root.contains(sel.anchorNode)) return 0;
          const r = sel.getRangeAt(0).cloneRange();
          const pre = document.createRange();
          pre.selectNodeContents(root);
          pre.setEnd(r.startContainer, r.startOffset);
          return pre.toString().length;
        } catch (e) {
          return 0;
        }
      },

      restoreCaretOffset(root, offset) {
        try {
          const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, null);
          let remaining = Math.max(0, offset || 0);
          let node;
          while ((node = walker.nextNode())) {
            const len = node.nodeValue.length;
            if (remaining <= len) {
              const range = document.createRange();
              range.setStart(node, remaining);
              range.collapse(true);
              const sel = window.getSelection();
              sel.removeAllRanges();
              sel.addRange(range);
              return;
            }
            remaining -= len;
          }
          const range = document.createRange();
          range.selectNodeContents(root);
          range.collapse(false);
          const sel = window.getSelection();
          sel.removeAllRanges();
          sel.addRange(range);
        } catch (e) {}
      },

      pushSnapshot(md, force = false) {
        const rich = document.getElementById('note-rich-editor');
        const caretOffset = rich ? this.getCaretOffset(rich) : 0;
        const top = this.undoStack[this.undoStack.length - 1];
        if (top && top.md === md) return;

        const now = Date.now();
        if (!force && top && (now - this.lastPushTime) < 420 && this.undoStack.length > 1) {
          this.undoStack[this.undoStack.length - 1] = { md, caretOffset };
        } else {
          this.undoStack.push({ md, caretOffset });
          if (this.undoStack.length > this.maxSize) this.undoStack.shift();
        }
        this.redoStack = [];
        this.lastPushTime = now;
        this.updateButtons();
      },

      updateButtons() {
        const undoBtn = document.getElementById('btn-note-undo');
        const redoBtn = document.getElementById('btn-note-redo');
        if (undoBtn) undoBtn.disabled = this.undoStack.length <= 1;
        if (redoBtn) redoBtn.disabled = this.redoStack.length === 0;
      }
    };

    function noteHistoryUndo() {
      if (currentNoteMode !== 'edit' || NoteHistoryManager.undoStack.length <= 1) return;
      const current = NoteHistoryManager.undoStack.pop();
      NoteHistoryManager.redoStack.push(current);
      const prev = NoteHistoryManager.undoStack[NoteHistoryManager.undoStack.length - 1];
      applyHistorySnapshot(prev);
      NoteHistoryManager.updateButtons();
    }

    function noteHistoryRedo() {
      if (currentNoteMode !== 'edit' || NoteHistoryManager.redoStack.length === 0) return;
      const next = NoteHistoryManager.redoStack.pop();
      NoteHistoryManager.undoStack.push(next);
      applyHistorySnapshot(next);
      NoteHistoryManager.updateButtons();
    }

    function applyHistorySnapshot(snap) {
      if (!snap) return;
      const rich = document.getElementById('note-rich-editor');
      const editBody = document.getElementById('note-edit-body');
      const md = snap.md || '';
      if (editBody) editBody.value = md;
      if (rich) {
        rich.innerHTML = markdownToRichEditorHtml(md);
        hydrateMermaidDiagrams(rich);
        rich.focus();
        NoteHistoryManager.restoreCaretOffset(rich, snap.caretOffset);
      }
      syncNoteDirtyAndSave(md);
    }

    function inlineHtmlToMarkdown(node) {
      if (!node) return '';
      if (node.nodeType === Node.TEXT_NODE) {
        return node.nodeValue.replace(/\u00A0/g, ' ');
      }
      if (node.nodeType !== Node.ELEMENT_NODE) return '';
      const tag = node.tagName.toLowerCase();
      if (tag === 'br') return '\n';
      const inner = Array.from(node.childNodes).map(inlineHtmlToMarkdown).join('');
      if (tag === 'strong' || tag === 'b') return inner ? `**${inner}**` : '';
      if (tag === 'em' || tag === 'i') return inner ? `*${inner}*` : '';
      if (tag === 'del' || tag === 's' || tag === 'strike') return inner ? `~~${inner}~~` : '';
      if (tag === 'code') return inner ? `\`${inner}\`` : '';
      if (tag === 'a') {
        const href = node.getAttribute('href') || '';
        return `[${inner}](${href})`;
      }
      return inner;
    }

    function htmlToMarkdown(root) {
      if (!root) return '';
      const blocks = [];

      const serializeNode = (el) => {
        if (el.nodeType === Node.TEXT_NODE) {
          const t = el.nodeValue.replace(/\u00A0/g, ' ').trim();
          if (t) blocks.push(t);
          return;
        }
        if (el.nodeType !== Node.ELEMENT_NODE) return;
        const tag = el.tagName.toLowerCase();

        if (/^h[1-6]$/.test(tag)) {
          const lvl = parseInt(tag[1], 10);
          const txt = Array.from(el.childNodes).map(inlineHtmlToMarkdown).join('').trim();
          if (txt) blocks.push(`${'#'.repeat(lvl)} ${txt}`);
          return;
        }
        if (tag === 'hr') {
          blocks.push('---');
          return;
        }
        if (el.classList.contains('mermaid-diagram-box')) {
          const ta = el.querySelector('.mermaid-src-editor');
          const rawVal = ta ? ta.value : '';
          const src = (rawVal.trim() ? rawVal : (el.getAttribute('data-mermaid-src') || '')).trim();
          blocks.push('```mermaid\n' + src + '\n```');
          return;
        }
        if (el.classList.contains('code-block-container') || el.classList.contains('diagram-box')) {
          const sel = el.querySelector('.code-lang-select');
          const lang = (sel ? sel.value : el.getAttribute('data-lang') || 'text').trim().toLowerCase();
          const codeEl = el.querySelector('code');
          const code = (codeEl ? codeEl.innerText : '').replace(/\n+$/, '');
          blocks.push('```' + lang + '\n' + code + '\n```');
          return;
        }
        if (el.classList.contains('callout-alert')) {
          const headerSpan = el.querySelector('.callout-header span:last-child');
          const type = (el.getAttribute('data-alert-type') || 'NOTE').trim().toUpperCase();
          const title = (el.getAttribute('data-alert-title') ?? (headerSpan ? headerSpan.innerText : '')).trim();
          const contentEl = el.querySelector('.callout-content');
          const raw = (contentEl ? Array.from(contentEl.childNodes).map(inlineHtmlToMarkdown).join('') : '').trim();
          const qLines = raw.split('\n').map(l => `> ${l.trim()}`).join('\n');
          blocks.push(`> [!${type}]${title ? ' ' + title : ''}\n${qLines}`);
          return;
        }
        if (tag === 'blockquote') {
          const raw = Array.from(el.childNodes).map(inlineHtmlToMarkdown).join('').trim();
          if (raw) {
            blocks.push(raw.split('\n').map(l => `> ${l.trim()}`).join('\n'));
          }
          return;
        }
        if (el.classList.contains('lead-meta')) {
          const raw = Array.from(el.childNodes).map(inlineHtmlToMarkdown).join('').trim();
          if (raw) blocks.push(raw.split('\n').map(l => `> ${l.trim()}`).join('\n'));
          return;
        }
        if (tag === 'ul' && el.classList.contains('notion-task-list')) {
          const items = [];
          el.querySelectorAll(':scope > li').forEach(li => {
            const cb = li.querySelector('input[type="checkbox"]');
            const mark = (cb && cb.checked) ? 'x' : ' ';
            const span = li.querySelector('span') || li;
            const txt = Array.from(span.childNodes).filter(n => n.tagName !== 'INPUT').map(inlineHtmlToMarkdown).join('').trim();
            items.push(`- [${mark}] ${txt}`);
          });
          if (items.length) blocks.push(items.join('\n'));
          return;
        }
        if (tag === 'ul') {
          const items = [];
          el.querySelectorAll(':scope > li').forEach(li => {
            const txt = Array.from(li.childNodes).map(inlineHtmlToMarkdown).join('').trim();
            items.push(`- ${txt}`);
          });
          if (items.length) blocks.push(items.join('\n'));
          return;
        }
        if (tag === 'ol') {
          const items = [];
          let idx = 1;
          el.querySelectorAll(':scope > li').forEach(li => {
            const txt = Array.from(li.childNodes).map(inlineHtmlToMarkdown).join('').trim();
            items.push(`${idx}. ${txt}`);
            idx++;
          });
          if (items.length) blocks.push(items.join('\n'));
          return;
        }
        if (el.classList.contains('table-responsive-wrapper') || tag === 'table') {
          const tbl = tag === 'table' ? el : el.querySelector('table');
          if (!tbl) return;
          const ths = Array.from(tbl.querySelectorAll('thead th')).map(th => Array.from(th.childNodes).map(inlineHtmlToMarkdown).join('').trim());
          const rows = Array.from(tbl.querySelectorAll('tbody tr')).map(tr =>
            Array.from(tr.querySelectorAll('td')).map(td => Array.from(td.childNodes).map(inlineHtmlToMarkdown).join('').trim())
          );
          if (ths.length) {
            const mdRows = [
              `| ${ths.join(' | ')} |`,
              `| ${ths.map(() => ':---').join(' | ')} |`,
              ...rows.map(r => `| ${r.join(' | ')} |`)
            ];
            blocks.push(mdRows.join('\n'));
          }
          return;
        }
        if (tag === 'p' || tag === 'div') {
          const txt = Array.from(el.childNodes).map(inlineHtmlToMarkdown).join('').replace(/\n+$/, '').trim();
          if (txt) blocks.push(txt);
          return;
        }
        Array.from(el.childNodes).forEach(serializeNode);
      };

      Array.from(root.childNodes).forEach(serializeNode);
      return blocks.join('\n\n').trim() + (blocks.length ? '\n' : '');
    }

    function markdownToRichEditorHtml(md) {
      if (!md || !md.trim()) return '<p class="notion-p"><br></p>';
      let html = renderMarkdown(md);
      const tmp = document.createElement('div');
      tmp.innerHTML = html;

      // Upgrade Mermaid diagrams inside edit mode to include live source editor
      tmp.querySelectorAll('.mermaid-diagram-box').forEach(box => {
        const src = box.getAttribute('data-mermaid-src') || '';
        const ta = document.createElement('textarea');
        ta.className = 'mermaid-src-editor';
        ta.textContent = src;
        ta.setAttribute('oninput', 'refreshMermaidEditBlock(this)');
        ta.setAttribute('onkeydown', 'event.stopPropagation()');
        box.appendChild(ta);
      });

      // Upgrade Code blocks inside edit mode to editable <code> + language selector
      tmp.querySelectorAll('.code-block-container').forEach(box => {
        const lang = (box.getAttribute('data-lang') || 'text').toLowerCase();
        const header = box.querySelector('.code-block-header');
        if (header) {
          const langs = ['text', 'python', 'go', 'sql', 'json', 'yaml', 'bash', 'javascript', 'typescript'];
          if (!langs.includes(lang)) langs.unshift(lang);
          const selHtml = `<select class="code-lang-select" onchange="this.closest('.code-block-container').setAttribute('data-lang', this.value); handleRichEditorInput();">${langs.map(l => `<option value="${l}" ${l === lang ? 'selected' : ''}>${l.toUpperCase()}</option>`).join('')}</select>`;
          header.innerHTML = `<span style="display:flex; align-items:center; gap:6px;"><span class="material-symbols-outlined" style="font-size:14px;">terminal</span>${selHtml}</span><button type="button" class="code-copy-btn" contenteditable="false" onclick="navigator.clipboard.writeText(this.closest('.code-block-container').querySelector('code').innerText); showToast('Code copied');" title="Copy code"><span class="material-symbols-outlined" style="font-size:13px;">content_copy</span></button>`;
        }
        const codeEl = box.querySelector('code');
        if (codeEl) codeEl.setAttribute('contenteditable', 'true');
      });

      // Make tables editable cell-by-cell
      tmp.querySelectorAll('table th, table td').forEach(cell => {
        cell.setAttribute('contenteditable', 'true');
      });

      // Make callout content editable
      tmp.querySelectorAll('.callout-content').forEach(cc => {
        cc.setAttribute('contenteditable', 'true');
      });

      return tmp.innerHTML;
    }

    function refreshMermaidEditBlock(ta) {
      const box = ta?.closest('.mermaid-diagram-box');
      if (!box) return;
      box.setAttribute('data-mermaid-src', ta.value);
      hydrateMermaidDiagrams(box.parentElement || box);
      handleRichEditorInput();
    }

    function updateNoteSaveStatus(state) {
      const badge = document.getElementById('note-save-status');
      if (!badge) return;
      badge.classList.remove('dirty', 'saved');
      if (state === 'dirty') {
        badge.classList.add('dirty');
        badge.innerText = 'Unsaved';
      } else if (state === 'saving') {
        badge.innerText = 'Saving...';
      } else {
        badge.classList.add('saved');
        badge.innerText = 'Saved';
      }
    }

    function updateNoteStats(content) {
      const statsText = document.getElementById('note-stats-text');
      if (!statsText) return;
      const trimmed = (content || '').trim();
      if (!trimmed) {
        statsText.innerHTML = '0 words &bull; New Note';
        return;
      }
      const words = trimmed.split(/\s+/).filter(Boolean).length;
      const readTime = Math.max(1, Math.ceil(words / 200));
      statsText.innerHTML = `${words} words &bull; ~${readTime} min read`;
    }

    function syncNoteDirtyAndSave(md) {
      updateNoteStats(md);
      const dirty = (md !== currentNoteSavedContent);
      isNoteDirty = dirty;
      updateNoteSaveStatus(dirty ? 'dirty' : 'saved');
      if (dirty && activeNoteRelPath && md.trim().length > 0) {
        if (noteAutoSaveTimer) clearTimeout(noteAutoSaveTimer);
        noteAutoSaveTimer = setTimeout(() => {
          saveNoteFromEditor(true);
        }, 1200);
      }
    }

    // Dynamic Notes Resolution (Fixes 404 Bug & Default-Text Leak)
    async function openTopicNote(clusterId, topicId, topicTitle) {
      if (noteAutoSaveTimer) { clearTimeout(noteAutoSaveTimer); noteAutoSaveTimer = null; }
      closeNoteSlashMenu();

      const cleanSlug = (topicId || '').replace('topic.', '').replace(/\./g, '-');
      const topicLeaf = cleanSlug.split('-').slice(2).join('-') || cleanSlug;
      let resolvedPath = `${clusterId || 'general'}/${cleanSlug || 'note'}.md`;

      if (globalStatus?.notes && Array.isArray(globalStatus.notes)) {
        const matched = globalStatus.notes.find(n => {
          const p = (n.relPath || n.filename || '').toLowerCase();
          return p.includes(cleanSlug.toLowerCase()) ||
                 (topicLeaf && p.includes(topicLeaf.toLowerCase())) ||
                 p.includes(cleanSlug.replace(/-/g, '_'));
        });
        if (matched) {
          resolvedPath = matched.relPath;
        }
      }

      activeNoteRelPath = resolvedPath;
      currentNoteSavedContent = '';
      isNoteDirty = false;
      updateNoteSaveStatus('saved');

      document.getElementById('note-modal-title').innerText = topicTitle || `Notes: ${topicId}`;
      const pathText = document.getElementById('note-path-text');
      const pathBadge = document.getElementById('note-path-badge');
      const statsText = document.getElementById('note-stats-text');
      if (pathText) pathText.innerText = `notes/${resolvedPath}`;
      if (pathBadge) pathBadge.title = `notes/${resolvedPath}`;
      if (statsText) statsText.innerHTML = 'Loading...';

      const viewBody = document.getElementById('note-view-body');
      const editBody = document.getElementById('note-edit-body');
      const richEditor = document.getElementById('note-rich-editor');

      if (editBody) editBody.value = '';
      if (richEditor) richEditor.innerHTML = '';
      if (viewBody) viewBody.innerHTML = '<div style="font-family:var(--font-mono);">Loading note...</div>';
      NoteHistoryManager.reset('');

      setNoteMode('view');
      openModal('note-modal');

      try {
        const res = await fetch(`/api/note?path=${encodeURIComponent(activeNoteRelPath)}`);
        if (res.ok) {
          const content = await res.text();
          currentNoteSavedContent = content;
          isNoteDirty = false;
          updateNoteSaveStatus('saved');
          updateNoteStats(content);
          if (editBody) editBody.value = content;
          if (richEditor) {
            richEditor.innerHTML = markdownToRichEditorHtml(content);
            hydrateMermaidDiagrams(richEditor);
          }
          NoteHistoryManager.reset(content);
          const rendered = content.trim() ? renderMarkdown(content) : NOTE_EMPTY_HTML;
          if (viewBody) {
            viewBody.innerHTML = rendered;
            hydrateMermaidDiagrams(viewBody);
            loadAndApplyHighlights(activeNoteRelPath, viewBody, 'note');
          }
          if (viewBody && new URLSearchParams(window.location.search).get('notescroll') === 'bottom') {
            viewBody.scrollTop = viewBody.scrollHeight;
          }
        } else {
          currentNoteSavedContent = '';
          isNoteDirty = false;
          updateNoteSaveStatus('saved');
          updateNoteStats('');
          if (editBody) editBody.value = '';
          if (richEditor) richEditor.innerHTML = '<p class="notion-p"><br></p>';
          NoteHistoryManager.reset('');
          if (viewBody) viewBody.innerHTML = NOTE_EMPTY_HTML;
          loadAndApplyHighlights(activeNoteRelPath, viewBody, 'note');
        }
      } catch (e) {
        if (viewBody) viewBody.innerText = 'Failed to load note.';
      }
    }

    function openNewNoteModal() {
      openTopicNote('general', `quick-note-${Date.now()}`, 'Quick Note');
    }

    function setNoteMode(mode) {
      if (mode === 'split') mode = 'edit';
      const prevMode = currentNoteMode;
      currentNoteMode = mode;
      closeNoteSlashMenu();

      const viewBody = document.getElementById('note-view-body');
      const richEditor = document.getElementById('note-rich-editor');
      const editBody = document.getElementById('note-edit-body');
      const toolbar = document.getElementById('note-editor-toolbar');
      const saveBtn = document.getElementById('note-save-btn');
      const btnView = document.getElementById('btn-note-view');
      const btnEdit = document.getElementById('btn-note-edit');
      const noteHls = document.getElementById('note-highlighter-controls');

      if (btnView) btnView.classList.toggle('active', mode === 'view');
      if (btnEdit) btnEdit.classList.toggle('active', mode === 'edit');
      if (noteHls) noteHls.style.display = (mode === 'edit') ? 'none' : 'inline-flex';

      if (prevMode === 'edit' && mode === 'view' && richEditor && editBody) {
        editBody.value = htmlToMarkdown(richEditor);
      }

      const rawContent = editBody ? editBody.value : '';

      if (mode === 'view') {
        if (toolbar) toolbar.style.display = 'none';
        if (saveBtn) saveBtn.style.display = 'none';
        if (richEditor) richEditor.style.display = 'none';
        if (viewBody) {
          viewBody.style.display = 'block';
          viewBody.innerHTML = rawContent.trim() ? renderMarkdown(rawContent) : NOTE_EMPTY_HTML;
          hydrateMermaidDiagrams(viewBody);
          if (rawContent.trim() && activeNoteRelPath) {
            loadAndApplyHighlights(activeNoteRelPath, viewBody, 'note');
          }
        }
      } else if (mode === 'edit') {
        if (toolbar) toolbar.style.display = 'flex';
        if (saveBtn) saveBtn.style.display = 'inline-flex';
        if (viewBody) viewBody.style.display = 'none';
        if (richEditor) {
          richEditor.style.display = 'block';
          if (prevMode !== 'edit') {
            richEditor.innerHTML = markdownToRichEditorHtml(rawContent);
            hydrateMermaidDiagrams(richEditor);
            NoteHistoryManager.reset(rawContent);
          }
          richEditor.focus();
        }
      }
      updateNoteStats(rawContent);
    }

    function toggleNoteEditMode() {
      setNoteMode(currentNoteMode === 'view' ? 'edit' : 'view');
    }

    function handleRichEditorInput(event) {
      const rich = document.getElementById('note-rich-editor');
      const editBody = document.getElementById('note-edit-body');
      if (!rich) return;

      // Live Markdown Input Rules inside Rich Editor (# , ## , ### , - , 1. , - [ ] , > , ---)
      if (!event || event.inputType === 'insertText') {
        applyLiveMarkdownInputRule(rich);
      }

      const md = htmlToMarkdown(rich);
      if (editBody) editBody.value = md;
      NoteHistoryManager.pushSnapshot(md, false);
      syncNoteDirtyAndSave(md);
      updateNoteSlashMenu();
    }

    function applyLiveMarkdownInputRule(rich) {
      const sel = window.getSelection();
      if (!sel || sel.rangeCount === 0 || !sel.isCollapsed) return;
      const node = sel.anchorNode;
      if (!node || node.nodeType !== Node.TEXT_NODE) return;
      const block = node.parentElement ? node.parentElement.closest('p, div, h1, h2, h3, li') : null;
      if (!block || block === rich || block.closest('.code-block-container, .mermaid-diagram-box')) return;

      const text = node.nodeValue || '';
      const offset = sel.anchorOffset;
      const before = text.slice(0, offset);

      if (before === '# ' || before === '## ' || before === '### ') {
        const lvl = before.trim().length;
        const h = document.createElement(`h${lvl}`);
        h.className = `notion-h${lvl}`;
        const rest = text.slice(offset);
        h.textContent = rest;
        if (!rest) h.innerHTML = '<br>';
        block.replaceWith(h);
        placeCaretStart(h);
      } else if (before === '- [ ] ') {
        const ul = document.createElement('ul');
        ul.className = 'notion-task-list';
        const li = document.createElement('li');
        li.className = 'notion-task-item';
        const rest = text.slice(offset);
        li.innerHTML = `<input type="checkbox" class="notion-checkbox" style="cursor:pointer;" onchange="handleRichEditorInput()" /><span>${rest || '<br>'}</span>`;
        ul.appendChild(li);
        block.replaceWith(ul);
        placeCaretStart(li.querySelector('span'));
      } else if (before === '- ' || before === '* ') {
        const ul = document.createElement('ul');
        ul.className = 'notion-bullet-list';
        const li = document.createElement('li');
        const rest = text.slice(offset);
        li.textContent = rest;
        if (!rest) li.innerHTML = '<br>';
        ul.appendChild(li);
        block.replaceWith(ul);
        placeCaretStart(li);
      } else if (before === '1. ') {
        const ol = document.createElement('ol');
        ol.className = 'notion-ordered-list';
        const li = document.createElement('li');
        const rest = text.slice(offset);
        li.textContent = rest;
        if (!rest) li.innerHTML = '<br>';
        ol.appendChild(li);
        block.replaceWith(ol);
        placeCaretStart(li);
      } else if (before === '> ') {
        const bq = document.createElement('blockquote');
        bq.className = 'notion-quote';
        const rest = text.slice(offset);
        bq.textContent = rest;
        if (!rest) bq.innerHTML = '<br>';
        block.replaceWith(bq);
        placeCaretStart(bq);
      } else if (before === '---') {
        const hr = document.createElement('hr');
        hr.className = 'notion-hr';
        const p = document.createElement('p');
        p.className = 'notion-p';
        p.innerHTML = '<br>';
        block.replaceWith(hr);
        hr.insertAdjacentElement('afterend', p);
        placeCaretStart(p);
      }
    }

    function placeCaretStart(el) {
      if (!el) return;
      const r = document.createRange();
      r.selectNodeContents(el);
      r.collapse(true);
      const sel = window.getSelection();
      sel.removeAllRanges();
      sel.addRange(r);
    }

    function toggleNoteTaskCheckbox(lineIdx, checked) {
      const editBody = document.getElementById('note-edit-body');
      if (!editBody) return;
      const lines = editBody.value.split('\n');
      if (lineIdx >= 0 && lineIdx < lines.length) {
        lines[lineIdx] = lines[lineIdx].replace(/^(-\s+\[)[ xX](\])/, `$1${checked ? 'x' : ' '}$2`);
        editBody.value = lines.join('\n');
        syncNoteDirtyAndSave(editBody.value);
        if (activeNoteRelPath) saveNoteFromEditor(true);
      }
    }

    function closeNoteSlashMenu() {
      noteSlashMenuOpen = false;
      noteSlashRange = null;
      const menu = document.getElementById('note-slash-menu');
      if (menu) menu.style.display = 'none';
    }

    function updateNoteSlashMenu() {
      const rich = document.getElementById('note-rich-editor');
      const menu = document.getElementById('note-slash-menu');
      if (!rich || !menu || currentNoteMode !== 'edit') {
        closeNoteSlashMenu();
        return;
      }
      const sel = window.getSelection();
      if (!sel || sel.rangeCount === 0 || !sel.isCollapsed || !rich.contains(sel.anchorNode)) {
        closeNoteSlashMenu();
        return;
      }
      const node = sel.anchorNode;
      if (node.nodeType !== Node.TEXT_NODE) {
        closeNoteSlashMenu();
        return;
      }
      const offset = sel.anchorOffset;
      const textBefore = node.nodeValue.slice(0, offset);
      const slashMatch = textBefore.match(/(?:^|\s)\/([a-z0-9_-]*)$/i);
      if (!slashMatch) {
        closeNoteSlashMenu();
        return;
      }

      const query = (slashMatch[1] || '').toLowerCase();
      const slashStart = offset - slashMatch[1].length - 1;
      const r = document.createRange();
      r.setStart(node, slashStart);
      r.setEnd(node, offset);
      noteSlashRange = r;

      noteSlashFiltered = NOTE_SLASH_COMMANDS.filter(c =>
        c.label.toLowerCase().includes(query) ||
        c.desc.toLowerCase().includes(query) ||
        c.id.includes(query)
      );
      if (noteSlashFiltered.length === 0) {
        closeNoteSlashMenu();
        return;
      }

      noteSlashSelectedIdx = 0;
      noteSlashMenuOpen = true;
      renderNoteSlashMenu();

      // Anchor slash menu right at caret coordinates inside .note-workbench-layout
      const layout = rich.closest('.note-workbench-layout');
      if (layout) {
        const layoutRect = layout.getBoundingClientRect();
        const caretRect = r.getBoundingClientRect();
        const top = Math.min(layoutRect.height - 220, Math.max(8, caretRect.bottom - layoutRect.top + 6));
        const left = Math.min(layoutRect.width - 270, Math.max(8, caretRect.left - layoutRect.left));
        menu.style.top = `${Math.round(top)}px`;
        menu.style.left = `${Math.round(left)}px`;
      }
      menu.style.display = 'block';
    }

    function renderNoteSlashMenu() {
      const menu = document.getElementById('note-slash-menu');
      if (!menu) return;
      menu.innerHTML = noteSlashFiltered.map((item, idx) => `
        <div class="note-slash-item ${idx === noteSlashSelectedIdx ? 'active' : ''}" onmousedown="event.preventDefault(); applyNoteSlashCommand(${idx})">
          <div style="flex:1;">
            <div style="font-weight:700;">${item.label}</div>
            <div class="note-slash-item-desc">${item.desc}</div>
          </div>
        </div>
      `).join('');
    }

    function applyNoteSlashCommand(idx) {
      const rich = document.getElementById('note-rich-editor');
      const cmd = noteSlashFiltered[idx];
      if (!rich || !cmd) return;

      if (noteSlashRange) {
        const sel = window.getSelection();
        sel.removeAllRanges();
        sel.addRange(noteSlashRange);
        noteSlashRange.deleteContents();
      }
      closeNoteSlashMenu();
      rich.focus();
      cmd.action();
      const md = htmlToMarkdown(rich);
      const editBody = document.getElementById('note-edit-body');
      if (editBody) editBody.value = md;
      NoteHistoryManager.pushSnapshot(md, true);
      syncNoteDirtyAndSave(md);
    }

    function handleNoteEditorKeyDown(e) {
      const rich = document.getElementById('note-rich-editor');
      if (!rich) return;

      // Conflict-free Undo / Redo (Cmd/Ctrl+Z, Cmd/Ctrl+Shift+Z, Ctrl+Y)
      if ((e.metaKey || e.ctrlKey) && !e.altKey) {
        const k = e.key.toLowerCase();
        if (k === 'z') {
          e.preventDefault();
          e.stopPropagation();
          if (e.shiftKey) noteHistoryRedo();
          else noteHistoryUndo();
          return;
        } else if (k === 'y') {
          e.preventDefault();
          e.stopPropagation();
          noteHistoryRedo();
          return;
        } else if (k === 's') {
          e.preventDefault();
          e.stopPropagation();
          saveNoteFromEditor(false);
          return;
        } else if (k === 'b') {
          e.preventDefault();
          execRichFormat('bold');
          return;
        } else if (k === 'i') {
          e.preventDefault();
          execRichFormat('italic');
          return;
        } else if (k === 'k' || k === 'e') {
          e.preventDefault();
          toggleRichInlineCode();
          return;
        }
      }

      if (noteSlashMenuOpen) {
        if (e.key === 'ArrowDown') {
          e.preventDefault();
          noteSlashSelectedIdx = (noteSlashSelectedIdx + 1) % noteSlashFiltered.length;
          renderNoteSlashMenu();
          return;
        } else if (e.key === 'ArrowUp') {
          e.preventDefault();
          noteSlashSelectedIdx = (noteSlashSelectedIdx - 1 + noteSlashFiltered.length) % noteSlashFiltered.length;
          renderNoteSlashMenu();
          return;
        } else if (e.key === 'Enter' || e.key === 'Tab') {
          e.preventDefault();
          applyNoteSlashCommand(noteSlashSelectedIdx);
          return;
        } else if (e.key === 'Escape') {
          e.preventDefault();
          e.stopPropagation();
          closeNoteSlashMenu();
          return;
        }
      }

      if (e.key === 'Tab') {
        e.preventDefault();
        document.execCommand('insertText', false, '  ');
        handleRichEditorInput();
      }

      // Prevent editor typing (/, ?, 1-3, f, space) from bubbling to global dashboard shortcuts
      if (e.key !== 'Escape') {
        e.stopPropagation();
      }
    }

    function execRichFormat(cmd) {
      const rich = document.getElementById('note-rich-editor');
      if (!rich) return;
      rich.focus();
      document.execCommand(cmd, false, null);
      const md = htmlToMarkdown(rich);
      const editBody = document.getElementById('note-edit-body');
      if (editBody) editBody.value = md;
      NoteHistoryManager.pushSnapshot(md, true);
      syncNoteDirtyAndSave(md);
    }

    function toggleRichInlineCode() {
      const rich = document.getElementById('note-rich-editor');
      if (!rich) return;
      rich.focus();
      const sel = window.getSelection();
      if (!sel || sel.rangeCount === 0) return;
      const range = sel.getRangeAt(0);
      const parentCode = (sel.anchorNode.nodeType === 1 ? sel.anchorNode : sel.anchorNode.parentElement)?.closest('code.notion-inline-code');
      if (parentCode) {
        const txt = document.createTextNode(parentCode.textContent);
        parentCode.replaceWith(txt);
      } else {
        const code = document.createElement('code');
        code.className = 'notion-inline-code';
        code.textContent = range.toString() || 'code';
        range.deleteContents();
        range.insertNode(code);
      }
      const md = htmlToMarkdown(rich);
      const editBody = document.getElementById('note-edit-body');
      if (editBody) editBody.value = md;
      NoteHistoryManager.pushSnapshot(md, true);
      syncNoteDirtyAndSave(md);
    }

    function applyRichBlock(tagName) {
      const rich = document.getElementById('note-rich-editor');
      if (!rich) return;
      rich.focus();
      document.execCommand('formatBlock', false, tagName);
      const sel = window.getSelection();
      const blk = (sel?.anchorNode?.nodeType === 1 ? sel.anchorNode : sel?.anchorNode?.parentElement)?.closest('h1, h2, h3, p');
      if (blk) {
        blk.className = `notion-${blk.tagName.toLowerCase()}`;
      }
      const md = htmlToMarkdown(rich);
      const editBody = document.getElementById('note-edit-body');
      if (editBody) editBody.value = md;
      NoteHistoryManager.pushSnapshot(md, true);
      syncNoteDirtyAndSave(md);
    }

    function applyRichList(listType) {
      const rich = document.getElementById('note-rich-editor');
      if (!rich) return;
      rich.focus();
      document.execCommand(listType === 'ol' ? 'insertOrderedList' : 'insertUnorderedList', false, null);
      rich.querySelectorAll('ul:not(.notion-task-list)').forEach(u => u.classList.add('notion-bullet-list'));
      rich.querySelectorAll('ol').forEach(o => o.classList.add('notion-ordered-list'));
      const md = htmlToMarkdown(rich);
      const editBody = document.getElementById('note-edit-body');
      if (editBody) editBody.value = md;
      NoteHistoryManager.pushSnapshot(md, true);
      syncNoteDirtyAndSave(md);
    }

    function insertRichBlockTemplate(kind) {
      const rich = document.getElementById('note-rich-editor');
      if (!rich) return;
      rich.focus();
      let mdSnippet = '';
      if (kind === 'todo') mdSnippet = '- [ ] Action item\n';
      else if (kind === 'quote') mdSnippet = '> Key architectural insight\n';
      else if (kind === 'callout') mdSnippet = '> [!INVARIANT]\n> Non-negotiable system bound.\n';
      else if (kind === 'mermaid') mdSnippet = '```mermaid\nflowchart LR\n  A[Client] --> B{Load Balancer}\n  B --> C[Service A]\n```\n';
      else if (kind === 'code') mdSnippet = '```python\ndef handle_request(req):\n    return {"status": "ok"}\n```\n';
      else if (kind === 'table') mdSnippet = '| Architectural Trade-Off | Decision Rule | Production Bound |\n|:---|:---|:---|\n| Latency vs. Consistency | Fast-path reads | Tail SLA < 15ms |\n';
      else if (kind === 'divider') mdSnippet = '\n---\n';
      else if (kind === 'template') mdSnippet = '## 1. Core Mechanism & Constraints\n- Bottleneck:\n\n## 2. Core Architectural Invariant\n> [!INVARIANT]\n> Non-negotiable invariant.\n';

      const currentMd = htmlToMarkdown(rich).trim();
      const nextMd = (currentMd ? currentMd + '\n\n' : '') + mdSnippet;
      rich.innerHTML = markdownToRichEditorHtml(nextMd);
      hydrateMermaidDiagrams(rich);
      const editBody = document.getElementById('note-edit-body');
      if (editBody) editBody.value = nextMd;
      NoteHistoryManager.pushSnapshot(nextMd, true);
      syncNoteDirtyAndSave(nextMd);
      placeCaretStart(rich.lastElementChild || rich);
    }

    async function saveNoteFromEditor(isAuto = false) {
      if (noteAutoSaveTimer) { clearTimeout(noteAutoSaveTimer); noteAutoSaveTimer = null; }
      const rich = document.getElementById('note-rich-editor');
      const editBody = document.getElementById('note-edit-body');
      const content = (currentNoteMode === 'edit' && rich) ? htmlToMarkdown(rich) : (editBody ? editBody.value : '');
      if (editBody) editBody.value = content;
      if (!activeNoteRelPath) return;
      updateNoteSaveStatus('saving');
      try {
        const res = await fetch('/api/note', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ path: activeNoteRelPath, content: content })
        });
        if (res.ok) {
          currentNoteSavedContent = content;
          isNoteDirty = false;
          updateNoteSaveStatus('saved');
          const viewBody = document.getElementById('note-view-body');
          if (viewBody && currentNoteMode === 'view') {
            viewBody.innerHTML = content.trim() ? renderMarkdown(content) : NOTE_EMPTY_HTML;
            hydrateMermaidDiagrams(viewBody);
          }
          if (!isAuto) {
            showToast('Note saved to project repository');
            refreshData();
          }
        } else {
          updateNoteSaveStatus('dirty');
          if (!isAuto) showToast('Failed to save note');
        }
      } catch (e) {
        updateNoteSaveStatus('dirty');
        if (!isAuto) showToast('Network error saving note');
      }
    }

    // Mastery Log & ADR Decisions Modal (with Topic Filtering)
    async function openADRModal(topicId, topicTitle = '') {
      openModal('adr-modal');
      const box = document.getElementById('adr-modal-content');
      const titleEl = document.getElementById('adr-modal-title');
      box.innerHTML = '<div style="font-family:var(--font-mono);">Loading mastery log...</div>';
      try {
        const res = await fetch('/api/decisions');
        const logFile = res.headers.get('X-ALS-Log-File') || 'MASTERY-LOG.md';
        const text = await res.text();
        if (topicId) {
          titleEl.innerText = `Mastery Record: ${topicTitle || topicId}`;
          const blocks = text.split(/(?=^##\\s+)/m);
          const normId = topicId.toLowerCase().replace('topic.', '');
          const matched = blocks.find(b =>
            b.includes(topicId) ||
            b.toLowerCase().includes(normId) ||
            (topicTitle && b.toLowerCase().includes(topicTitle.toLowerCase()))
          );
          if (matched) {
            box.innerHTML = `
              <div style="margin-bottom:14px; padding:6px 12px; background:var(--primary-container); color:var(--on-primary-container); border:1px solid var(--border-color); font-family:var(--font-headline); font-size:11px; font-weight:bold; display:flex; justify-content:space-between; align-items:center;">
                <span>Verified Mastery Record (${escapeHtml(logFile)})</span>
                <button class="btn-ghost" style="padding:2px 6px; font-size:10px; background:var(--surface); color:var(--on-surface);" onclick="openADRModal()">View Full Log</button>
              </div>
              <div>${renderMarkdown(matched)}</div>
            `;
            loadAndApplyHighlights(logFile, box, 'adr');
            return;
          }
        }
        titleEl.innerText = logFile === 'DECISIONS.md'
          ? 'Architecture Decision Records (DECISIONS.md)'
          : 'Mastery Log (MASTERY-LOG.md)';
        box.innerHTML = renderMarkdown(text);
        loadAndApplyHighlights(logFile, box, 'adr');
      } catch (e) {
        box.innerText = 'Failed to load mastery log.';
      }
    }

    function escapeHtml(str) {
      if (str === null || str === undefined) return '';
      return String(str)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#39;');
    }

    // Revision Mode Engine (Spaced Retrieval Practice & Invariant Challenges)
    async function loadRevisions() {
      try {
        const res = await fetch('/api/revisions');
        if (!res.ok) return;
        const data = await res.json();
        revisionsData = data;
        revisionsList = data.revisions || [];
        currentRevisionIdx = 0;
        revisionRevealed = false;
        trapRevealed = false;

        const params = new URLSearchParams(window.location.search);
        if (params.get('reveal') === '1' || params.get('reveal') === 'true') {
          revisionRevealed = true;
        }
        if (params.get('trap') === '1') {
          trapRevealed = true;
        }
        if (params.get('view') === 'grid') {
          revisionViewMode = 'grid';
          const btnCards = document.getElementById('rev-view-cards');
          const btnGrid = document.getElementById('rev-view-grid');
          if (btnCards) btnCards.classList.remove('active');
          if (btnGrid) btnGrid.classList.add('active');
        }
        if (params.get('card')) {
          const cIdx = parseInt(params.get('card'));
          if (!isNaN(cIdx)) currentRevisionIdx = cIdx;
        }

        updateRevisionCounters();
        renderRevisionDeck();
      } catch (e) {
        console.error('Revisions load error:', e);
      }
    }

    function updateRevisionCounters() {
      const allCount = revisionsList.length;
      const dueCount = revisionsList.filter(r => r.isDue).length;
      const needsReviewCount = revisionsList.filter(r => r.masteryStatus === 'needs_review').length;
      const learningCount = revisionsList.filter(r => r.masteryStatus === 'learning' || r.masteryStatus === 'proficient').length;
      const masteredCount = revisionsList.filter(r => r.masteryStatus === 'mastered').length;

      const cAll = document.getElementById('rev-count-all');
      const cDue = document.getElementById('rev-count-due');
      const cNeeds = document.getElementById('rev-count-needs-review');
      const cLearn = document.getElementById('rev-count-learning');
      const cMast = document.getElementById('rev-count-mastered');
      if (cAll) cAll.innerText = allCount;
      if (cDue) cDue.innerText = dueCount;
      if (cNeeds) cNeeds.innerText = needsReviewCount;
      if (cLearn) cLearn.innerText = learningCount;
      if (cMast) cMast.innerText = masteredCount;

      const counter = document.getElementById('revision-counter');
      if (counter) {
        const pct = Math.round((masteredCount / (allCount || 1)) * 100);
        counter.innerHTML = `<span style="color:#10b981;">●</span> ${masteredCount}/${allCount} Mastered (${pct}%) • ${dueCount} Due Today`;
      }
    }

    function getFilteredRevisions() {
      return revisionsList.filter(r => {
        // Status filter
        if (revisionFilter === 'due' && !r.isDue) return false;
        if (revisionFilter === 'needs_review' && r.masteryStatus !== 'needs_review') return false;
        if (revisionFilter === 'learning' && !['learning', 'proficient'].includes(r.masteryStatus)) return false;
        if (revisionFilter === 'mastered' && r.masteryStatus !== 'mastered') return false;

        // Search filter
        if (revisionSearchQuery) {
          const q = revisionSearchQuery;
          const hay = `${r.topicTitle || ''} ${r.realityCheckPrompt || ''} ${r.invariant || ''} ${r.formula || ''} ${r.ruleOfThumb || ''} ${r.clusterTitle || ''}`.toLowerCase();
          if (!hay.includes(q)) return false;
        }

        return true;
      });
    }

    function setRevisionFilter(filter, el) {
      revisionFilter = filter;
      currentRevisionIdx = 0;
      revisionRevealed = false;
      trapRevealed = false;
      document.querySelectorAll('.revision-filter-btn').forEach(btn => btn.classList.remove('active'));
      if (el) el.classList.add('active');
      renderRevisionDeck();
    }

    function handleRevisionSearch(val) {
      revisionSearchQuery = (val || '').trim().toLowerCase();
      currentRevisionIdx = 0;
      revisionRevealed = false;
      trapRevealed = false;
      const clearBtn = document.getElementById('revision-search-clear');
      if (clearBtn) clearBtn.style.display = revisionSearchQuery ? 'inline-flex' : 'none';
      const badge = document.getElementById('revision-search-count-badge');
      const filtered = getFilteredRevisions();
      if (badge) {
        if (revisionSearchQuery) {
          badge.style.display = 'inline-block';
          badge.innerText = `${filtered.length} match${filtered.length === 1 ? '' : 'es'}`;
        } else {
          badge.style.display = 'none';
        }
      }
      renderRevisionDeck();
    }

    function clearRevisionSearch() {
      const inp = document.getElementById('revision-search');
      if (inp) {
        inp.value = '';
        inp.focus();
      }
      handleRevisionSearch('');
    }

    function setRevisionViewMode(mode) {
      revisionViewMode = mode;
      const btnCards = document.getElementById('rev-view-cards');
      const btnGrid = document.getElementById('rev-view-grid');
      if (btnCards) btnCards.classList.toggle('active', mode === 'card');
      if (btnGrid) btnGrid.classList.toggle('active', mode === 'grid');
      renderRevisionDeck();
    }

    function toggleTrap() {
      trapRevealed = !trapRevealed;
      renderRevisionCard();
    }

    function navigateRevision(delta) {
      const filtered = getFilteredRevisions();
      if (!filtered.length) return;
      currentRevisionIdx = (currentRevisionIdx + delta + filtered.length) % filtered.length;
      revisionRevealed = false;
      trapRevealed = false;
      renderRevisionCard();
    }

    function shuffleRevisions() {
      const filtered = getFilteredRevisions();
      if (filtered.length <= 1) return;
      let nextIdx = Math.floor(Math.random() * filtered.length);
      if (nextIdx === currentRevisionIdx) nextIdx = (nextIdx + 1) % filtered.length;
      currentRevisionIdx = nextIdx;
      revisionRevealed = false;
      trapRevealed = false;
      renderRevisionCard();
    }

    function renderRevisionDeck() {
      const container = document.getElementById('revision-card-container');
      if (!container) return;

      if (revisionViewMode === 'grid') {
        renderRevisionGrid();
      } else {
        renderRevisionCard();
      }
    }

    function renderRevisionCard() {
      const container = document.getElementById('revision-card-container');
      if (!container) return;

      const filtered = getFilteredRevisions();

      if (!filtered.length) {
        if (!revisionsList.length) {
          container.innerHTML = `
            <div class="flashcard" style="text-align:center; justify-content:center;">
              <div style="font-family:var(--font-headline); font-size:20px; font-weight:700;">No review cards yet</div>
              <p style="font-size:13px; color:var(--on-surface-variant); margin-top:8px;">
                Each topic you sign off becomes a card here, scheduled to come back just before you would forget it.
              </p>
              <div style="margin-top:16px;">
                <button class="btn-primary" onclick="switchTab('curriculum')">
                  <span>Go to course</span>
                  <span class="material-symbols-outlined" style="font-size:14px; margin-left:4px;">arrow_forward</span>
                </button>
              </div>
            </div>
          `;
        } else if (revisionFilter === 'due') {
          container.innerHTML = `
            <div class="flashcard" style="text-align:center; justify-content:center; padding:48px 32px;">
              <div style="width:56px; height:56px; border:3px solid #000; background:#10b981; color:#000; border-radius:50%; display:inline-flex; align-items:center; justify-content:center; margin:0 auto 16px auto; box-shadow:4px 4px 0px #000;">
                <span class="material-symbols-outlined" style="font-size:32px;">verified</span>
              </div>
              <div style="font-family:var(--font-headline); font-size:22px; font-weight:800; letter-spacing:-0.5px;">You're done for today</div>
              <p style="font-size:14px; color:var(--on-surface-variant); max-width:540px; margin:10px auto; line-height:1.5;">
                Every card due today is reviewed. The next ones come back on their scheduled day.
              </p>
              <div style="display:flex; justify-content:center; gap:12px; margin-top:20px; flex-wrap:wrap;">
                <button class="btn-primary" onclick="setRevisionFilter('all', document.querySelector('.revision-filter-btn[data-filter=all]'))">
                  <span class="material-symbols-outlined" style="font-size:16px;">style</span>
                  <span>Browse all cards (${revisionsList.length})</span>
                </button>
                <button class="btn-ghost" onclick="switchTab('curriculum')">
                  <span class="material-symbols-outlined" style="font-size:16px;">arrow_forward</span>
                  <span>Back to course</span>
                </button>
              </div>
            </div>
          `;
        } else {
          container.innerHTML = `
            <div class="flashcard" style="text-align:center; justify-content:center;">
              <div style="font-family:var(--font-headline); font-size:18px; font-weight:700;">No Matching Cards Found</div>
              <p style="font-size:13px; color:var(--on-surface-variant); margin-top:8px;">
                No flashcards matched your active filter or search query.
              </p>
              <div style="margin-top:16px;">
                <button class="btn-primary" onclick="clearRevisionSearch(); setRevisionFilter('all', document.querySelector('.revision-filter-btn[data-filter=all]'));">
                  <span>Reset Filters</span>
                </button>
              </div>
            </div>
          `;
        }
        return;
      }

      if (currentRevisionIdx >= filtered.length) {
        currentRevisionIdx = 0;
      }

      const rev = filtered[currentRevisionIdx];
      const pct = Math.round(((currentRevisionIdx + 1) / filtered.length) * 100);

      const statusTag = rev.masteryStatus === 'mastered' ?
        '<span style="display:inline-flex; align-items:center; gap:4px; font-family:var(--font-mono); font-size:11px; font-weight:700; color:#10b981; background:rgba(16,185,129,0.12); padding:2px 8px; border:1px solid #10b981;"><span class="material-symbols-outlined" style="font-size:12px;">verified</span> MASTERED</span>' :
        (rev.masteryStatus === 'needs_review' ?
          '<span style="display:inline-flex; align-items:center; gap:4px; font-family:var(--font-mono); font-size:11px; font-weight:700; color:#ef4444; background:rgba(239,68,68,0.12); padding:2px 8px; border:1px solid #ef4444;"><span class="material-symbols-outlined" style="font-size:12px;">replay</span> NEEDS REVIEW</span>' :
          '<span style="display:inline-flex; align-items:center; gap:4px; font-family:var(--font-mono); font-size:11px; font-weight:700; color:#f59e0b; background:rgba(245,158,11,0.12); padding:2px 8px; border:1px solid #f59e0b;"><span class="material-symbols-outlined" style="font-size:12px;">schedule</span> LEARNING</span>');

      container.innerHTML = `
        <div class="flashcard">
          <div class="revision-progress-bar">
            <div class="fill" style="width: ${pct}%;"></div>
          </div>

          <div>
            <div class="flashcard-header">
              <div style="display:flex; align-items:center; gap:8px; flex-wrap:wrap;">
                <span class="badge-active">
                  <span class="material-symbols-outlined" style="font-size:12px; margin-right:3px;">school</span>
                  ${escapeHtml(rev.clusterTitle || 'Core Mechanics')}
                </span>
                ${statusTag}
                ${rev.isDue ? '<span style="font-family:var(--font-mono); font-size:10px; font-weight:800; background:#ff5f56; color:#fff; padding:2px 6px; border:1px solid #000;">DUE TODAY</span>' : ''}
              </div>

              <div style="display:flex; align-items:center; gap:8px;">
                <span style="font-family:var(--font-mono); font-size:11px; color:var(--on-surface-variant); font-weight:700;">
                  Card ${currentRevisionIdx + 1} of ${filtered.length}
                </span>
                ${rev.topicId ? `
                  <button class="btn-ghost" style="padding:2px 8px; font-size:10px;" onclick="openLessonModal('${rev.topicId}', '${escapeHtml(rev.topicTitle || '')}')" title="Open Topic Lesson">
                    <span class="material-symbols-outlined" style="font-size:12px;">school</span><span>Lesson</span>
                  </button>
                  <button class="btn-ghost" style="padding:2px 8px; font-size:10px;" onclick="openTopicNote('${escJsArg(rev.clusterId || 'general')}', '${escJsArg(rev.topicId)}', '${escJsArg(rev.topicTitle || '')}')" title="Open topic notes">
                    <span class="material-symbols-outlined" style="font-size:12px;">edit_note</span><span>Notes</span>
                  </button>
                ` : ''}
              </div>
            </div>

            <div style="display:flex; align-items:center; gap:8px; margin-top:4px;">
              <span class="flashcard-challenge-pill">
                <span class="material-symbols-outlined" style="font-size:14px;">crisis_alert</span>
                <span>Recall</span>
              </span>
              <span style="font-family:var(--font-mono); font-size:11px; color:var(--on-surface-variant); font-weight:700;">${escapeHtml(rev.topicTitle || '')}</span>
            </div>

            <div class="flashcard-prompt-text">
              ${escapeHtml(rev.realityCheckPrompt || `Explain ${rev.topicTitle || 'this topic'} from memory, then check yourself.`)}
            </div>

            ${rev.naiveTrap ? `
              <div class="flashcard-trap-box" onclick="toggleTrap()" title="Click to toggle common trap hint">
                <div style="display:flex; align-items:center; justify-content:space-between; cursor:pointer;">
                  <span style="font-family:var(--font-mono); font-size:11px; font-weight:700; color:#f59e0b; display:flex; align-items:center; gap:4px;">
                    <span class="material-symbols-outlined" style="font-size:15px;">warning</span>
                    <span>Common misconception</span>
                  </span>
                  <span class="material-symbols-outlined" style="font-size:16px; color:var(--on-surface-variant);">${trapRevealed ? 'expand_less' : 'expand_more'}</span>
                </div>
                ${trapRevealed ? `
                  <div style="margin-top:6px; font-family:var(--font-body); font-size:12px; color:var(--on-surface); line-height:1.5;">
                    ${escapeHtml(rev.naiveTrap)}
                  </div>
                ` : `
                  <div style="margin-top:4px; font-family:var(--font-body); font-size:11px; color:var(--on-surface-variant); font-style:italic;">
                    Answer first, then click to see the usual mistake.
                  </div>
                `}
              </div>
            ` : ''}

            ${revisionRevealed ? `
              <div class="flashcard-revealed-grid">
                <div class="defense-card-section invariant-sec">
                  <div class="defense-section-label" style="color:#10b981;">
                    <span class="material-symbols-outlined" style="font-size:15px;">verified</span>
                    <span>What you showed at sign-off</span>
                  </div>
                  <div class="defense-section-body">${escapeHtml(rev.invariant || rev.defenseAnswer || '')}</div>
                </div>

                ${rev.failureBoundary ? `
                <div class="defense-card-section failure-sec">
                  <div class="defense-section-label" style="color:#ef4444;">
                    <span class="material-symbols-outlined" style="font-size:15px;">dangerous</span>
                    <span>Where it breaks</span>
                  </div>
                  <div class="defense-section-body">${escapeHtml(rev.failureBoundary)}</div>
                </div>` : ''}

                ${rev.formula ? `
                <div class="defense-card-section formula-sec">
                  <div class="defense-section-label" style="color:#3b82f6;">
                    <span class="material-symbols-outlined" style="font-size:15px;">functions</span>
                    <span>The numbers</span>
                  </div>
                  <div class="defense-section-body mono">${escapeHtml(rev.formula)}</div>
                </div>` : ''}

                ${rev.ruleOfThumb ? `
                <div class="defense-card-section rule-sec">
                  <div class="defense-section-label" style="color:#f59e0b;">
                    <span class="material-symbols-outlined" style="font-size:15px;">lightbulb</span>
                    <span>Rule of thumb</span>
                  </div>
                  <div class="defense-section-body">${escapeHtml(rev.ruleOfThumb)}</div>
                </div>` : ''}

                ${rev.realWorldExample ? `
                <div class="defense-card-section rule-sec">
                  <div class="defense-section-label" style="color:#f59e0b;">
                    <span class="material-symbols-outlined" style="font-size:15px;">public</span>
                    <span>In the real world</span>
                  </div>
                  <div class="defense-section-body">${escapeHtml(rev.realWorldExample)}</div>
                </div>` : ''}
              </div>
            ` : ''}
          </div>

          <div>
            ${!revisionRevealed ? `
              <button class="btn-primary" style="width:100%; justify-content:center; padding:13px; font-size:13px;" onclick="revealRevisionCard()">
                <span class="material-symbols-outlined" style="font-size:17px;">visibility</span>
                <span>Show answer (Space)</span>
              </button>
            ` : `
              <div>
                <div style="font-family:var(--font-mono); font-size:11px; text-transform:uppercase; font-weight:700; color:var(--on-surface-variant); margin-bottom:8px; display:flex; align-items:center; gap:4px;">
                  <span class="material-symbols-outlined" style="font-size:14px;">psychology</span>
                  <span>How well did you recall it? (keys 1, 2, 3)</span>
                </div>
                <div class="flashcard-ratings">
                  <button class="btn-ghost" style="flex:1; justify-content:center; color:#ef4444; border-color:#ef4444; padding:10px;" onclick="rateRevision('learning')" title="Key [1]">
                    <span class="material-symbols-outlined" style="font-size:16px;">replay</span>
                    <span>Again (1d)</span>
                    <kbd style="margin-left:4px;">1</kbd>
                  </button>
                  <button class="btn-ghost" style="flex:1; justify-content:center; color:#f59e0b; border-color:#f59e0b; padding:10px;" onclick="rateRevision('proficient')" title="Key [2]">
                    <span class="material-symbols-outlined" style="font-size:16px;">thumb_up</span>
                    <span>Good (3d)</span>
                    <kbd style="margin-left:4px;">2</kbd>
                  </button>
                  <button class="btn-primary" style="flex:1; justify-content:center; background:#10b981; color:#000; border-color:#000; padding:10px;" onclick="rateRevision('mastered')" title="Key [3]">
                    <span class="material-symbols-outlined" style="font-size:16px;">verified</span>
                    <span>Mastered (7d+)</span>
                    <kbd style="margin-left:4px; background:#000; color:#fff; border-color:#000;">3</kbd>
                  </button>
                </div>
              </div>
            `}

            <div class="flashcard-nav-controls">
              <div style="display:flex; align-items:center; gap:8px;">
                <button class="btn-ghost" style="padding:4px 10px; font-size:11px;" onclick="navigateRevision(-1)" title="Previous card (Left Arrow)">
                  <span class="material-symbols-outlined" style="font-size:14px;">arrow_back</span>
                  <span>Prev</span>
                </button>
                <button class="btn-ghost" style="padding:4px 10px; font-size:11px;" onclick="navigateRevision(1)" title="Next card (Right Arrow)">
                  <span>Next</span>
                  <span class="material-symbols-outlined" style="font-size:14px;">arrow_forward</span>
                </button>
                <button class="btn-ghost" style="padding:4px 10px; font-size:11px;" onclick="shuffleRevisions()" title="Shuffle queue order">
                  <span class="material-symbols-outlined" style="font-size:14px;">shuffle</span>
                  <span>Shuffle</span>
                </button>
              </div>

              <div style="font-family:var(--font-mono); font-size:11px; color:var(--on-surface-variant);">
                Next Due: <strong>${rev.nextReviewDate || 'Today'}</strong>
                ${rev.streak ? ` • Streak: <strong>${rev.streak}</strong>` : ''}
              </div>
            </div>
          </div>
        </div>
      `;
    }

    function renderRevisionGrid() {
      const container = document.getElementById('revision-card-container');
      if (!container) return;

      const filtered = getFilteredRevisions();

      if (!filtered.length) {
        container.innerHTML = `
          <div style="text-align:center; padding:48px 24px; border:2px dashed var(--border-color); background:var(--surface-container-lowest);">
            <div style="font-family:var(--font-headline); font-size:18px; font-weight:700;">No Cards Found</div>
            <p style="font-size:13px; color:var(--on-surface-variant); margin-top:8px;">No cards match the active filter or query.</p>
            <button class="btn-primary" style="margin-top:14px;" onclick="clearRevisionSearch(); setRevisionFilter('all', document.querySelector('.revision-filter-btn[data-filter=all]'));">Reset Filters</button>
          </div>
        `;
        return;
      }

      let html = '<div class="revision-grid-container">';
      filtered.forEach((r, idx) => {
        const isMastered = r.masteryStatus === 'mastered';
        const isNeeds = r.masteryStatus === 'needs_review';
        const statusColor = isMastered ? '#10b981' : (isNeeds ? '#ef4444' : '#f59e0b');
        const statusLabel = isMastered ? 'MASTERED' : (isNeeds ? 'NEEDS REVIEW' : 'LEARNING');

        html += `
          <div class="revision-grid-card">
            <div>
              <div style="display:flex; align-items:center; justify-content:space-between; margin-bottom:8px; gap:8px;">
                <span style="font-family:var(--font-mono); font-size:10px; font-weight:800; color:${statusColor}; border:1px solid ${statusColor}; padding:1px 6px;">
                  ● ${statusLabel}
                </span>
                <span style="font-family:var(--font-mono); font-size:10px; color:var(--on-surface-variant);">
                  Due: ${r.nextReviewDate || 'Today'}
                </span>
              </div>

              <div style="font-family:var(--font-headline); font-size:15px; font-weight:700; line-height:1.3; color:var(--on-surface); margin-bottom:8px;">
                ${escapeHtml(r.topicTitle || 'Topic')}
              </div>

              <div style="font-size:12px; color:var(--on-surface); line-height:1.45; margin-bottom:10px; font-style:italic;">
                "${escapeHtml((r.realityCheckPrompt || r.invariant || '').slice(0, 140))}${((r.realityCheckPrompt || '').length > 140 ? '...' : '')}"
              </div>

              ${r.formula ? `
                <div style="font-family:var(--font-mono); font-size:11px; background:var(--surface-container-high); padding:4px 8px; border-left:3px solid #3b82f6; margin-bottom:8px; word-break:break-word;">
                  ${escapeHtml(r.formula.slice(0, 100))}
                </div>
              ` : ''}
            </div>

            <div style="display:flex; align-items:center; justify-content:space-between; border-top:1px solid var(--border-color); padding-top:10px; margin-top:8px;">
              <span style="font-family:var(--font-mono); font-size:10px; color:var(--on-surface-variant);">
                Reviewed: ${r.reviewCount || 0} times
              </span>
              <button class="btn-primary" style="padding:4px 10px; font-size:11px;" onclick="practiceCardById('${r.id || r.topicId}')">
                <span class="material-symbols-outlined" style="font-size:13px;">play_arrow</span>
                <span>Practice</span>
              </button>
            </div>
          </div>
        `;
      });
      html += '</div>';
      container.innerHTML = html;
    }

    function practiceCardById(cardId) {
      setRevisionViewMode('card');
      const filtered = getFilteredRevisions();
      const idx = filtered.findIndex(r => r.id === cardId || r.topicId === cardId);
      if (idx !== -1) {
        currentRevisionIdx = idx;
      }
      revisionRevealed = false;
      trapRevealed = false;
      renderRevisionCard();
    }

    function revealRevisionCard() {
      revisionRevealed = true;
      renderRevisionCard();
    }

    async function rateRevision(status) {
      const filtered = getFilteredRevisions();
      if (!filtered.length) return;
      const rev = filtered[currentRevisionIdx];
      try {
        await fetch('/api/revisions/rate', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ revisionId: rev.id, masteryStatus: status })
        });
        showToast(`Marked ${status} (scheduled review updated)`);

        // Update local state directly
        rev.masteryStatus = status;
        rev.isDue = false;
        rev.reviewCount = (rev.reviewCount || 0) + 1;
        if (status === 'mastered') {
          rev.streak = (rev.streak || 0) + 1;
        } else {
          rev.streak = 0;
        }
        updateRevisionCounters();
      } catch (e) {}

      // Move to next card
      if (filtered.length > 1) {
        currentRevisionIdx = (currentRevisionIdx + 1) % filtered.length;
      }
      revisionRevealed = false;
      trapRevealed = false;
      renderRevisionDeck();
    }

    // Keyboard navigation (Esc, Space, 1, 2, 3, ?, /)
    window.addEventListener('keydown', (e) => {
      const ae = document.activeElement;
      const isEditingText = !!(
        ae && (
          ['INPUT', 'TEXTAREA', 'SELECT'].includes(ae.tagName) ||
          ae.isContentEditable ||
          (typeof ae.closest === 'function' && ae.closest('[contenteditable="true"]'))
        )
      );
      const anyModalOpen = !!document.querySelector('.modal-overlay.active');

      if (e.key === 'Escape') {
        const revSearchInp = document.getElementById('revision-search');
        if (document.activeElement === revSearchInp) {
          clearRevisionSearch();
          revSearchInp.blur();
          return;
        }
        const curSearchInp = document.getElementById('curriculum-search');
        if (document.activeElement === curSearchInp) {
          clearSearch();
          curSearchInp.blur();
          return;
        }
        closeLessonModal();
        closeModal('note-modal');
        closeModal('adr-modal');
        closeModal('new-project-modal');
        closeModal('settings-modal');
        closeModal('shortcuts-modal');
        closeModal('topic-status-modal');
      } else if (e.key === '?' && !isEditingText && !anyModalOpen) {
        e.preventDefault();
        const scModal = document.getElementById('shortcuts-modal');
        if (scModal && scModal.classList.contains('active')) {
          closeModal('shortcuts-modal');
        } else {
          openShortcutsModal();
        }
      } else if (e.key === '/' && !isEditingText && !anyModalOpen) {
        const curPanel = document.getElementById('panel-curriculum');
        const revPanel = document.getElementById('panel-revision');
        if (curPanel && curPanel.classList.contains('active')) {
          const searchInp = document.getElementById('curriculum-search');
          if (searchInp) {
            e.preventDefault();
            searchInp.focus();
            searchInp.select();
          }
        } else if (revPanel && revPanel.classList.contains('active')) {
          const revSearchInp = document.getElementById('revision-search');
          if (revSearchInp) {
            e.preventDefault();
            revSearchInp.focus();
            revSearchInp.select();
          }
        }
      } else if (e.key === 'f' || e.key === 'F') {
        const lessonModal = document.getElementById('lesson-modal');
        if (lessonModal && lessonModal.classList.contains('active') && !isEditingText) {
          toggleLessonFullscreen();
        }
      }

      const revPanel = document.getElementById('panel-revision');
      const isRevActive = revPanel && revPanel.classList.contains('active');

      if (isRevActive && !anyModalOpen && !isEditingText) {
        if (e.code === 'Space') {
          e.preventDefault();
          if (!revisionRevealed) {
            revealRevisionCard();
          }
        } else if (e.key === 'ArrowLeft') {
          e.preventDefault();
          navigateRevision(-1);
        } else if (e.key === 'ArrowRight') {
          e.preventDefault();
          navigateRevision(1);
        } else if (e.key === 't' || e.key === 'T') {
          e.preventDefault();
          toggleTrap();
        } else if (revisionRevealed) {
          if (e.key === '1') {
            e.preventDefault();
            rateRevision('learning');
          } else if (e.key === '2') {
            e.preventDefault();
            rateRevision('proficient');
          } else if (e.key === '3') {
            e.preventDefault();
            rateRevision('mastered');
          }
        }
      } else if (!isEditingText && !anyModalOpen) {
        if (e.key === '1') { switchTab('projects'); }
        else if (e.key === '2') { switchTab('curriculum'); }
        else if (e.key === '3') { switchTab('revision'); }
      }
    });

    // ALS v5.0 Studio: BYOC wizard, pedagogy center, instructions editor, DAG, export
    async function alsFetchJson(url, options) {
      try {
        const r = await fetch(url, options);
        const t = await r.text();
        try { return JSON.parse(t); } catch (e) { return { status: 'error', message: t.slice(0, 300) }; }
      } catch (e) { return { status: 'error', message: String(e) }; }
    }
    async function openAlsStudio() {
      openModal('als-studio-modal');
      await Promise.all([alsLoadTelemetry(), alsLoadStarters(), alsLoadPedagogy(), alsLoadInstructions(), alsLoadDag()]);
    }
    async function alsLoadTelemetry() {
      const el = document.getElementById('als-telemetry-summary');
      if (!el) return;
      const d = await alsFetchJson('/api/telemetry');
      const sum = d.summary || {};
      const flags = Array.isArray(sum.flags) ? sum.flags : [];
      const avgTxt = sum.avgMinutes ? `${sum.avgMinutes}m avg/topic` : 'no timing samples yet';
      const driftTxt = flags.length ? `⚠ Drift flags: ${flags.map(f => f.type || f).join(', ')}` : '✓ No CX drift detected — pedagogy steady';
      el.innerHTML = `<div><strong>Completed topics tracked:</strong> ${sum.completedCount || 0} &middot; <strong>Velocity:</strong> ${avgTxt}</div><div style="margin-top:4px;">${escapeHtml(driftTxt)}</div>`;
    }
    async function alsAnalyzeByoc() {
      const el = document.getElementById('als-byoc-result');
      const text = document.getElementById('als-byoc-source').value;
      if (!text.trim()) { el.innerText = 'Paste a source first.'; return; }
      el.innerText = 'Analyzing source...';
      const data = await alsFetchJson('/api/onboard/ingest', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ text }) });
      if (data.status === 'error') { el.innerText = 'Ingest failed: ' + (data.message || 'unknown'); return; }
      const cands = (data.topic_candidates || []).map(c => c.title).join(', ');
      el.innerText = 'Mode: ' + data.input_mode + ' | Candidates: ' + ((data.topic_candidates || []).length) + (cands ? ' — ' + cands : '') + (data.time_budget_hint ? ' | Time hint: ' + data.time_budget_hint + ' min' : '') + '\nNext: run /als-onboard in chat to shape the causal DAG with als-curriculum-architect, then compile.';
    }
    async function alsLoadStarters() {
      const sel = document.getElementById('als-starter-select');
      const data = await alsFetchJson('/api/onboard/starters');
      if (Array.isArray(data)) sel.innerHTML = data.map(p => `<option value="${escapeHtml(p.id)}">${escapeHtml(p.title)} (${p.topics} topics)</option>`).join('');
    }
    async function alsPreviewStarter() {
      const id = document.getElementById('als-starter-select').value;
      document.getElementById('als-starter-result').innerText = id ? ('Starter: ' + id + '\nCompile with: als onboard --starter ' + id + ' --workspace <new-project-dir>') : 'No starter packs found.';
    }
    async function alsLoadPedagogy() {
      const d = await alsFetchJson('/api/pedagogy-profile');
      const defs = (d && d.defaults) || {};
      const set = (id, v) => { const e = document.getElementById(id); if (e && v !== undefined) e.value = v; };
      set('als-ped-word-min', (defs.wordCountBand || [])[0]);
      set('als-ped-word-max', (defs.wordCountBand || [])[1]);
      set('als-ped-para', defs.maxParagraphWords);
      set('als-ped-visuals', defs.minVisualBlocks);
      set('als-ped-jargon', defs.jargonTooltipPolicy || 'unpack-everything');
      set('als-ped-verification', defs.verificationMode || 'socratic-probe');
      set('als-ped-widget', defs.defaultWidgetClass || 'diagram-only');
      set('als-ped-theme', defs.recommendedThemeId || 'slate-clean');
      set('als-ped-typo', defs.typographyPreset || 'technical-sans');
      document.getElementById('als-ped-rationale').innerText = (d && d.calibrationRationale) || 'No pedagogy profile yet — run /als-onboard (als-pedagogy-analyzer synthesizes it).';
    }
    async function alsSavePedagogy() {
      const val = (id) => document.getElementById(id).value;
      const defaults = {
        wordCountBand: [parseInt(val('als-ped-word-min') || '800'), parseInt(val('als-ped-word-max') || '1500')],
        maxParagraphWords: parseInt(val('als-ped-para') || '120'),
        minVisualBlocks: parseInt(val('als-ped-visuals') || '2'),
        jargonTooltipPolicy: val('als-ped-jargon'),
        verificationMode: val('als-ped-verification'),
        defaultWidgetClass: val('als-ped-widget'),
        recommendedThemeId: val('als-ped-theme'),
        typographyPreset: val('als-ped-typo')
      };
      const data = await alsFetchJson('/api/pedagogy-profile', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ defaults }) });
      document.getElementById('als-ped-status').innerText = data.status === 'updated' ? 'Saved. New directives apply from the next /als-teach.' : ('Save failed: ' + (data.message || data.error || 'unknown'));
    }
    async function alsLoadInstructions() {
      const data = await alsFetchJson('/api/instructions');
      const p = document.getElementById('als-inst-project'); const g = document.getElementById('als-inst-global');
      if (p) p.value = data.project || '';
      if (g) g.value = data.global || '';
    }
    function alsInsertInstruction(scope, heading) {
      const el = document.getElementById(scope === 'global' ? 'als-inst-global' : 'als-inst-project');
      el.value = (el.value ? el.value.replace(/\s*$/, '\n') : '') + '\n' + heading + '\n\n';
      el.focus();
    }
    async function alsSaveInstructions(scope) {
      const content = document.getElementById(scope === 'global' ? 'als-inst-global' : 'als-inst-project').value;
      const data = await alsFetchJson('/api/instructions', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ scope, content }) });
      document.getElementById('als-inst-status').innerText = data.status === 'updated' ? (scope + ' instructions saved.') : ('Save failed: ' + (data.message || 'unknown'));
    }
    async function alsLoadDag() {
      const meta = document.getElementById('als-dag-meta');
      const wrap = document.getElementById('als-dag');
      const data = await alsFetchJson('/api/curriculum/dag');
      const nodes = data.nodes || [];
      meta.innerText = (data.domainPack ? 'Pack: ' + data.domainPack + ' · ' : '') + nodes.length + ' topics · ~' + (Math.round((data.remainingMinutes || 0) / 60 * 10) / 10) + 'h remaining (click any node to open lesson)';
      if (!nodes.length) { wrap.innerHTML = '<div style="color:var(--on-surface-variant);">No curriculum DAG available for this workspace yet.</div>'; return; }
      const W = 200, H = 36, GX = 18, GY = 14;
      const pos = {};
      nodes.forEach((n, i) => { pos[n.id] = { x: 8 + (i % 3) * (W + GX), y: 8 + Math.floor(i / 3) * (H + GY) }; });
      const rows = Math.max(1, Math.ceil(nodes.length / 3));
      const height = rows * (H + GY) + 16;
      let svg = '<svg width="100%" height="' + height + '" viewBox="0 0 ' + (3 * (W + GX) + 16) + ' ' + height + '">';
      svg += '<defs><marker id="als-dag-arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5" markerHeight="5" orient="auto"><path d="M0,1 L9,5 L0,9 z" fill="var(--border-color)"/></marker></defs>';
      (data.edges || []).forEach(e => { const a = pos[e.from], b = pos[e.to]; if (a && b) svg += '<line x1="' + (a.x + W / 2) + '" y1="' + (a.y + H) + '" x2="' + (b.x + W / 2) + '" y2="' + b.y + '" stroke="var(--on-surface-variant)" stroke-width="1.5" marker-end="url(#als-dag-arrow)"/>'; });
      nodes.forEach(n => {
        const p = pos[n.id];
        const fill = n.status === 'completed' ? 'var(--primary-container)' : 'var(--surface-container-high)';
        const textFill = n.status === 'completed' ? 'var(--on-primary-container)' : 'var(--on-surface)';
        const safeId = escJsArg(n.id);
        const safeTitle = escJsArg(n.title || n.id);
        const rawTitle = String(n.title || '');
        const truncTitle = rawTitle.length > 24 ? rawTitle.slice(0, 23).trimEnd() + '…' : rawTitle;
        svg += '<g style="cursor:pointer" onclick="closeModal(\'als-studio-modal\'); openLessonModal(\'' + safeId + '\', \'' + safeTitle + '\', \'\');">';
        svg += '<rect x="' + p.x + '" y="' + p.y + '" width="' + W + '" height="' + H + '" rx="6" fill="' + fill + '" stroke="var(--border-color)"/>';
        svg += '<text x="' + (p.x + 8) + '" y="' + (p.y + 22) + '" font-size="11" font-weight="600" fill="' + textFill + '">' + escapeHtml(truncTitle) + '</text></g>';
      });
      svg += '</svg>';
      wrap.innerHTML = svg;
    }
    async function alsRunExport() {
      const st = document.getElementById('als-export-status');
      st.innerText = 'Exporting...';
      const data = await alsFetchJson('/api/export', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ format: document.getElementById('als-export-format').value }) });
      st.innerText = data.status === 'exported' ? ('Exported to ' + data.out + ' — ' + (data.message || '')) : ('Export failed: ' + (data.message || data.error || 'unknown'));
    }

    // Settings Modal & Updates Engine
    async function openSettingsModal(section = null) {
      openModal('settings-modal');
      let savedPreset = localStorage.getItem('sds_theme_preset') || 'slate-clean';
      if (savedPreset === 'cyber-obsidian') savedPreset = 'midnight-neon';
      const savedTheme = localStorage.getItem('sds_theme') || (isLightThemePreset(savedPreset) ? 'light' : 'dark');
      const presetSelect = document.getElementById('settings-theme-preset');
      if (presetSelect) presetSelect.value = savedPreset;

      currentSettingsDraft = {
        themePreset: savedPreset,
        themeMode: savedTheme,
        notesDir: document.getElementById('settings-notes-dir')?.value || 'notes',
        autoNotes: document.getElementById('settings-auto-notes')?.checked ?? true
      };

      try {
        const res = await fetch('/api/settings');
        if (res.ok) {
          const data = await res.json();
          const p = data.project || {};
          document.getElementById('settings-notes-dir').value = p.notesDir || 'notes';
          document.getElementById('settings-auto-notes').checked = (p.autoGenerateNotes !== false);
          if (p.artifactStyle) {
            const pStyle = p.artifactStyle === 'cyber-obsidian' ? 'midnight-neon' : p.artifactStyle;
            if (presetSelect) presetSelect.value = pStyle;
            if (currentSettingsDraft) {
              currentSettingsDraft.themePreset = pStyle;
              currentSettingsDraft.themeMode = (isLightThemePreset(pStyle) ? 'light' : 'dark');
            }
          }
          if (currentSettingsDraft) {
            currentSettingsDraft.notesDir = p.notesDir || 'notes';
            currentSettingsDraft.autoNotes = (p.autoGenerateNotes !== false);
          }
        }
      } catch (e) {}
      checkForUpdates(false);
      if (section === 'updates') {
        setTimeout(() => {
          const upSec = document.getElementById('settings-updates-section');
          if (upSec) upSec.scrollIntoView({ behavior: 'smooth' });
        }, 120);
      }
    }

    async function checkForUpdates(force = false) {
      const spinner = document.getElementById('update-spinner-icon');
      const statusEl = document.getElementById('settings-update-status');
      const cmdBox = document.getElementById('settings-update-command-box');
      const verLabel = document.getElementById('nav-version-label');
      const installedEl = document.getElementById('settings-installed-version');

      if (spinner) spinner.style.animation = 'spin 1s linear infinite';
      if (statusEl) statusEl.innerText = 'Checking remote repository for updates...';

      try {
        const res = await fetch(`/api/update?force=${force}`);
        if (res.ok) {
          const data = await res.json();
          const curr = data.currentVersion || 'v5.3.3';
          const remote = data.remoteVersion || curr;
          const isAvail = (data.updateAvailable === true);

          const formattedCurr = curr.startsWith('v') ? curr : `v${curr}`;
          if (verLabel) verLabel.innerText = formattedCurr;
          if (installedEl) installedEl.innerText = formattedCurr;

          if (isAvail) {
            if (statusEl) {
              statusEl.innerHTML = `<span style="color:var(--tertiary); font-weight:bold;">🔔 Update available: v${remote}</span> (Installed: ${formattedCurr}). Run the safe updater below:`;
            }
            if (cmdBox) cmdBox.style.display = 'block';
            showToast(`Update available: v${remote}!`);
          } else {
            if (statusEl) {
              statusEl.innerHTML = `<span style="color:var(--emerald-light); font-weight:bold;">✅ You are on the latest version (${formattedCurr}).</span> All skills up to date.`;
            }
            if (cmdBox) cmdBox.style.display = 'block';
            if (force) showToast(`Studio is up to date (${formattedCurr})`);
          }
        } else {
          if (statusEl) statusEl.innerText = 'Unable to check for updates (offline or network error).';
        }
      } catch (e) {
        if (statusEl) statusEl.innerText = 'Unable to reach update service.';
      } finally {
        if (spinner) spinner.style.animation = 'none';
      }
    }

    async function checkEagerAutoUpdate() {
      try {
        const res = await fetch('/api/update?force=false');
        if (res.ok) {
          const data = await res.json();
          const curr = data.currentVersion || 'v5.3.3';
          const remote = data.remoteVersion || curr;
          const formattedCurr = curr.startsWith('v') ? curr : `v${curr}`;
          const formattedRemote = remote.startsWith('v') ? remote : `v${remote}`;
          const verLabel = document.getElementById('nav-version-label');
          const installedEl = document.getElementById('settings-installed-version');
          if (verLabel) verLabel.innerText = formattedCurr;
          if (installedEl) installedEl.innerText = formattedCurr;

          if (data.updateAvailable === true) {
            const banner = document.getElementById('eager-update-banner');
            const text = document.getElementById('eager-update-text');
            const pill = document.getElementById('nav-version-pill');
            if (text) text.innerHTML = `<span><strong>Agentic Learning Studio ${formattedRemote}</strong> is now available (Installed: ${formattedCurr}).</span>`;
            if (banner) banner.style.display = 'flex';
            if (pill) {
              pill.style.borderColor = 'var(--secondary)';
              pill.title = `Update available: ${formattedRemote}! Click to update`;
              const dot = pill.querySelector('.status-dot');
              if (dot) { dot.className = 'status-dot pulse'; dot.style.backgroundColor = '#ef4444'; }
            }
          }
        }
      } catch (e) {
        // Eager background check ignores offline/network error silently
      }
    }

    function dismissUpdateBanner() {
      const banner = document.getElementById('eager-update-banner');
      if (banner) banner.style.display = 'none';
    }

    function copyUpdateCommand(btn = null) {
      const cmd = document.getElementById('settings-update-cmd')?.innerText || 'als update';
      if (navigator.clipboard) {
        navigator.clipboard.writeText(cmd).then(() => {
          showToast('Update command copied to clipboard');
          if (btn) {
            const orig = btn.innerText;
            btn.innerText = 'Copied!';
            setTimeout(() => { btn.innerText = orig; }, 1500);
          }
        });
      }
    }

    async function handleSaveSettings(event) {
      event.preventDefault();
      const notesDir = document.getElementById('settings-notes-dir').value;
      const autoNotes = document.getElementById('settings-auto-notes').checked;
      const themePreset = document.getElementById('settings-theme-preset').value;
      const isDark = (themePreset !== 'editorial-paper' && themePreset !== 'solarized-ink');

      // Persist to localStorage
      localStorage.setItem('sds_theme_preset', themePreset);
      localStorage.setItem('sds_theme', isDark ? 'dark' : 'light');

      // Update committed draft state so modal close doesn't revert
      currentSettingsDraft = {
        themePreset: themePreset,
        themeMode: isDark ? 'dark' : 'light',
        notesDir: notesDir,
        autoNotes: autoNotes
      };

      applyThemePreset(themePreset);

      try {
        await fetch('/api/settings', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            notesDir: notesDir,
            autoGenerateNotes: autoNotes,
            artifactStyle: themePreset,
            outputType: 'html'
          })
        });
        const modal = document.getElementById('settings-modal');
        if (modal) {
          modal.classList.remove('active');
          if (!document.querySelector('.modal-overlay.active')) {
            document.body.style.overflow = '';
          }
        }
        showToast('Settings saved to disk');
        refreshData();
      } catch (e) {
        showToast('Failed to save settings');
      }
    }

    // Boot
    window.addEventListener('DOMContentLoaded', () => {
      initTheme();
      refreshData().then(() => {
        const q = new URLSearchParams(window.location.search);
        const hasCourse = normalizeManifestData(globalStatus?.manifest).clusters.length > 0;
        if (hasCourse && !q.get('tab') && !q.get('lesson')) switchTab('curriculum');
      });
      setupSSE();
      checkEagerAutoUpdate();

      // Backdrop dismissal on outside click for all dialog modals
      document.querySelectorAll('.modal-overlay').forEach(overlay => {
        overlay.addEventListener('click', (e) => {
          if (e.target === overlay) {
            if (overlay.id === 'lesson-modal') closeLessonModal();
            else closeModal(overlay.id);
          }
        });
      });

      // Dismiss Highlights Sidebar on outside click or Escape
      document.addEventListener('click', (e) => {
        const mobileNav = document.querySelector('.studio-navbar');
        const clickedNavAction = e.target instanceof Element && e.target.closest('.nav-right button');
        if (mobileNav?.classList.contains('mobile-nav-open') &&
            (!mobileNav.contains(e.target) || clickedNavAction)) {
          setMobileNavOpen(false);
        }

        const drawer = document.getElementById('highlights-drawer');
        if (drawer && drawer.classList.contains('is-open')) {
          if (!e.target.closest('#highlights-drawer') && !e.target.closest('.hl-sidebar-trigger')) {
            closeHighlightsSidebar();
          }
        }
      });
      document.addEventListener('keydown', (e) => {
        if (e.key === 'Escape') {
          const mobileNavToggle = document.getElementById('nav-mobile-toggle');
          if (mobileNavToggle?.getAttribute('aria-expanded') === 'true') {
            setMobileNavOpen(false);
            mobileNavToggle.focus();
            e.stopPropagation();
            return;
          }

          const drawer = document.getElementById('highlights-drawer');
          if (drawer && drawer.classList.contains('is-open')) {
            closeHighlightsSidebar();
            e.stopPropagation();
          }
        }
      });

      // Initialize update version badge
      checkForUpdates(false);

      // Deep linking via URL query parameters
      const params = new URLSearchParams(window.location.search);
      if (params.get('theme') === 'light') {
        document.documentElement.classList.remove('dark');
        localStorage.setItem('sds_theme', 'light');
        const icon = document.getElementById('theme-icon');
        if (icon) icon.innerText = 'dark_mode';
      } else if (params.get('theme') === 'dark') {
        document.documentElement.classList.add('dark');
        localStorage.setItem('sds_theme', 'dark');
        const icon = document.getElementById('theme-icon');
        if (icon) icon.innerText = 'light_mode';
      }
      if (params.get('preset')) {
        document.documentElement.setAttribute('data-theme-preset', params.get('preset'));
        localStorage.setItem('sds_theme_preset', params.get('preset'));
      }
      if (params.get('modal') === 'settings' || params.get('settings')) {
        setTimeout(() => openSettingsModal('updates'), 150);
      }
      if (params.get('tab')) {
        setTimeout(() => switchTab(params.get('tab')), 100);
      }
      if (params.get('lesson')) {
        setTimeout(() => {
          openLessonModal(params.get('lesson'), params.get('lesson'), params.get('artifact') || '');
          if (params.get('format')) {
            setTimeout(() => switchLessonFormat(params.get('format')), 150);
          }
          if (params.get('fullscreen') === 'true') {
            setTimeout(() => toggleLessonFullscreen(), 200);
          }
        }, 350);
      } else if (params.get('note')) {
        setTimeout(() => {
          openTopicNote(params.get('cluster') || 'cluster.0.1', params.get('note'), params.get('title') || 'Study Note');
          if (params.get('hlmenu')) {
            setTimeout(() => toggleHighlightsPopover('note'), 450);
          }
        }, 350);
      }
      if (params.get('shortcuts') === 'true') {
        setTimeout(() => openShortcutsModal(), 350);
      }
      if (params.get('adr')) {
        openADRModal(params.get('adr') === 'true' ? null : params.get('adr'));
      }
      if (params.get('search')) {
        setTimeout(() => applySearchTag(params.get('search')), 350);
      }
      if (params.get('reveal') === 'true') {
        setTimeout(() => revealRevisionCard(), 350);
      }
      if (params.get('tier')) {
        setTimeout(() => setTierFilter(params.get('tier')), 200);
      }
      if (params.get('track')) {
        setTimeout(() => {
          const sel = document.getElementById('curriculum-track-select');
          if (sel) sel.value = params.get('track');
          setTrackFilter(params.get('track'));
        }, 200);
      }
      if (params.get('status')) {
        setTimeout(() => {
          const sel = document.getElementById('curriculum-status-select');
          if (sel) sel.value = params.get('status');
          setTopicFilterSelect(params.get('status'));
        }, 200);
      }
      if (params.get('view')) {
        setTimeout(() => setViewMode(params.get('view')), 200);
      }
      if (params.get('notemode')) {
        setTimeout(() => setNoteMode(params.get('notemode')), 450);
      }
      if (params.get('notescroll') === 'bottom') {
        setTimeout(() => {
          const view = document.getElementById('note-view-body');
          if (view) view.scrollTop = view.scrollHeight;
        }, 550);
      }
      if (params.get('statusmenu')) {
        setTimeout(() => openTopicStatusMenu(null, params.get('statusmenu'), 'verified', 'TCP vs UDP'), 400);
      }
    });
  </script>
</body>
</html>
"""

def sync_workspace_shared_css(inst_dir):
    """Ensure <inst_dir>/assets/ shared CSS and bundled highlight.js assets are up-to-date."""
    if not inst_dir or not os.path.isdir(inst_dir):
        return
    res_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "resources")
    assets_dir = os.path.join(inst_dir, "assets")
    try:
        os.makedirs(assets_dir, exist_ok=True)
        for name in ("studio-core.css", "highlight.min.js", "highlight.js.LICENSE", "studio-highlight.js"):
            src = os.path.join(res_dir, name)
            if not os.path.isfile(src):
                continue
            dst = os.path.join(assets_dir, name)
            with open(src, "rb") as f:
                src_bytes = f.read()
            dst_bytes = None
            if os.path.isfile(dst):
                with open(dst, "rb") as f:
                    dst_bytes = f.read()
            if dst_bytes != src_bytes:
                shutil.copy2(src, dst)
        # Keep inline fallback CSS inside already-delivered HTML lessons synced with studio-core.css
        src_css_path = os.path.join(res_dir, "studio-core.css")
        lessons_dir = os.path.join(inst_dir, "lessons")
        if os.path.isfile(src_css_path) and os.path.isdir(lessons_dir):
            with open(src_css_path, "r", encoding="utf-8") as cf:
                src_css_text = cf.read()
            fallback_re = re.compile(r'(<style\s+id="studio-core-css-fallback">)([\s\S]*?)(</style>)')
            for fn in os.listdir(lessons_dir):
                if not fn.endswith(".html"):
                    continue
                hp = os.path.join(lessons_dir, fn)
                if not os.path.isfile(hp):
                    continue
                with open(hp, "r", encoding="utf-8") as hf:
                    content = hf.read()
                m = fallback_re.search(content)
                if m and m.group(2).strip() != src_css_text.strip():
                    updated = content[:m.start(2)] + "\n" + src_css_text + "\n  " + content[m.end(2):]
                    with open(hp, "w", encoding="utf-8") as hf:
                        hf.write(updated)
    except Exception:
        pass


class StudioDashboardHandler(BaseHTTPRequestHandler):
    inst_dir = None
    base_dir = None
    pinned_instance = False

    def log_message(self, format, *args):
        pass

    def send_cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, DELETE, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_cors()
        self.end_headers()

    def sync_active_instance(self):
        if StudioDashboardHandler.pinned_instance:
            return
        try:
            with REGISTRY_LOCK:
                reg = load_projects_registry()
            active_id = reg.get("activeProjectId")
            if active_id:
                for p in reg.get("projects", []):
                    if p.get("id") == active_id:
                        expected_inst = find_workspace_instance_dir(p.get("projectPath", ""))
                        if expected_inst and os.path.isdir(expected_inst) and os.path.isfile(os.path.join(expected_inst, "manifest.json")):
                            if StudioDashboardHandler.inst_dir != expected_inst:
                                StudioDashboardHandler.inst_dir = expected_inst
                                StudioDashboardHandler.base_dir = get_base_dir_from_inst(expected_inst)
                                sync_workspace_shared_css(expected_inst)
                        break
        except Exception:
            pass

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query)

        self.sync_active_instance()

        if path in ["/", "/index.html"]:
            active_preset = "slate-clean"
            settings_path = os.path.join(self.inst_dir, "settings.json")
            if os.path.isfile(settings_path):
                try:
                    with open(settings_path, "r", encoding="utf-8") as sf:
                        s_data = json.load(sf)
                        if s_data.get("artifactStyle"):
                            active_preset = s_data["artifactStyle"]
                except Exception:
                    pass
            if active_preset == "slate-clean":
                global_cfg = os.path.join(get_global_studio_dir(), "config.json")
                if os.path.isfile(global_cfg):
                    try:
                        with open(global_cfg, "r", encoding="utf-8") as gf:
                            g_data = json.load(gf)
                            if g_data.get("artifactStyle"):
                                active_preset = g_data["artifactStyle"]
                    except Exception:
                        pass

            dark_class = "" if active_preset in ("editorial-paper", "solarized-ink") else "dark"
            html_content = DASHBOARD_HTML_TEMPLATE.replace("__ALS_THEME_PRESET__", active_preset).replace("__ALS_DARK_CLASS__", dark_class)

            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_cors()
            self.end_headers()
            self.wfile.write(html_content.encode("utf-8"))
            return

        elif path == "/api/status":
            manifest_path = os.path.join(self.inst_dir, "manifest.json")
            manifest = {}
            if os.path.isfile(manifest_path):
                try:
                    with open(manifest_path, "r", encoding="utf-8") as f:
                        manifest = json.load(f)
                except Exception as e:
                    manifest = {"error": str(e)}

            git_info = get_git_info(self.base_dir)
            lessons = scan_lessons(self.inst_dir)
            notes = scan_notes(self.base_dir, self.inst_dir)

            settings_path = os.path.join(self.inst_dir, "settings.json")
            settings_obj = {}
            if os.path.isfile(settings_path):
                try:
                    with open(settings_path, "r", encoding="utf-8") as sf:
                        settings_obj = json.load(sf)
                except Exception:
                    pass

            payload = {
                "manifest": manifest,
                "settings": settings_obj,
                "git": git_info,
                "lessons": lessons,
                "notes": notes,
                "baseDir": self.base_dir,
                "instanceDir": self.inst_dir,
                "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat()
            }

            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_cors()
            self.end_headers()
            self.wfile.write(json.dumps(payload).encode("utf-8"))
            return

        elif path == "/api/projects":
            reg = get_live_projects_registry(current_inst_dir=StudioDashboardHandler.inst_dir)
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_cors()
            self.end_headers()
            self.wfile.write(json.dumps(reg).encode("utf-8"))
            return

        elif path == "/api/health":
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(json.dumps({
                "app": DASHBOARD_APP_ID,
                "build": DASHBOARD_BUILD,
                "globalDir": normalize_path(get_global_studio_dir()),
                "pid": os.getpid(),
            }).encode("utf-8"))
            return

        elif path == "/api/revisions":
            revisions_file = os.path.join(self.inst_dir, "revisions.json")
            data = None
            if os.path.isfile(revisions_file):
                try:
                    with open(revisions_file, "r", encoding="utf-8") as f:
                        data = json.load(f)
                except Exception:
                    data = None
            if (not data or not isinstance(data.get("revisions"), list)) and update_revisions_mod:
                try:
                    data = update_revisions_mod.sync_revisions(self.inst_dir)
                except Exception:
                    data = {"revisions": []}
            if not data:
                data = {"revisions": []}

            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_cors()
            self.end_headers()
            self.wfile.write(json.dumps(data).encode("utf-8"))
            return

        elif path in ["/update", "/api/update"]:
            force_check = query.get("force", ["false"])[0].lower() in ["true", "1"]
            try:
                scripts_dir = os.path.dirname(os.path.abspath(__file__))
                if scripts_dir not in sys.path:
                    sys.path.insert(0, scripts_dir)
                import importlib
                if "check-updates" in sys.modules:
                    check_mod = importlib.reload(sys.modules["check-updates"])
                else:
                    check_mod = importlib.import_module("check-updates")
                update_info = check_mod.check_for_updates(force=force_check, instance_dir=self.inst_dir)
            except Exception as e:
                update_info = {
                    "status": "error",
                    "currentVersion": "5.3.3",
                    "remoteVersion": None,
                    "updateAvailable": False,
                    "error": str(e)
                }
            update_info["updateCommand"] = "als update"
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_cors()
            self.end_headers()
            self.wfile.write(json.dumps(update_info).encode("utf-8"))
            return

        elif path == "/api/settings":
            settings_path = os.path.join(self.inst_dir, "settings.json")
            proj_settings = {}
            if os.path.isfile(settings_path):
                try:
                    with open(settings_path, "r", encoding="utf-8") as f:
                        proj_settings = json.load(f)
                except Exception:
                    pass

            global_cfg_path = os.path.join(get_global_studio_dir(), "config.json")
            global_settings = {}
            if os.path.isfile(global_cfg_path):
                try:
                    with open(global_cfg_path, "r", encoding="utf-8") as f:
                        global_settings = json.load(f)
                except Exception:
                    pass

            payload = {"project": proj_settings, "global": global_settings}
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_cors()
            self.end_headers()
            self.wfile.write(json.dumps(payload).encode("utf-8"))
            return

        elif path in ["/highlights", "/api/highlights"]:
            raw_target = query.get("artifact", ["default"])[0]
            clean_rel = raw_target.replace("\\", "/")
            if ".." in clean_rel.split("/") or clean_rel.startswith("/") or "\x00" in clean_rel:
                self.send_response(403)
                self.send_cors()
                self.end_headers()
                self.wfile.write(b"Access denied")
                return
            data = load_highlights_data(self.inst_dir, raw_target)
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_cors()
            self.end_headers()
            self.wfile.write(json.dumps(data).encode("utf-8"))
            return

        elif path in ("/assets/studio-core.css", "/assets/highlight.min.js", "/assets/studio-highlight.js"):
            asset_name = os.path.basename(path)
            sync_workspace_shared_css(self.inst_dir)
            asset_candidates = [
                os.path.join(self.inst_dir, "assets", asset_name) if self.inst_dir else "",
                os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "resources", asset_name),
            ]
            asset_file = next((c for c in asset_candidates if c and os.path.isfile(c)), None)
            if asset_file:
                with open(asset_file, "rb") as af:
                    asset_bytes = af.read()
                ctype = "text/css; charset=utf-8" if asset_name.endswith(".css") else "application/javascript; charset=utf-8"
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Cache-Control", "no-cache")
                self.send_cors()
                self.end_headers()
                self.wfile.write(asset_bytes)
            else:
                self.send_response(404)
                self.send_cors()
                self.end_headers()
                self.wfile.write(b"Asset not found")
            return

        elif path == "/api/lesson":
            sync_workspace_shared_css(self.inst_dir)
            raw_target = query.get("path", [""])[0]
            clean_rel = raw_target.replace("\\", "/")
            if ".." in clean_rel.split("/") or clean_rel.startswith("/") or "\x00" in clean_rel:
                self.send_response(403)
                self.send_cors()
                self.end_headers()
                self.wfile.write(b"Access denied")
                return

            clean_name = os.path.basename(raw_target)
            candidates = [
                os.path.join(self.inst_dir, "lessons", clean_name),
                os.path.join(self.base_dir, "lessons", clean_name),
                os.path.join(self.inst_dir, raw_target.lstrip("/")),
                os.path.join(self.base_dir, raw_target.lstrip("/"))
            ]
            lesson_file = None
            abs_inst = os.path.abspath(self.inst_dir)
            abs_base = os.path.abspath(self.base_dir)
            for c in candidates:
                abs_c = os.path.abspath(c)
                if (abs_c.startswith(abs_inst + os.sep) or abs_c.startswith(abs_base + os.sep) or abs_c == abs_inst or abs_c == abs_base) and os.path.isfile(abs_c):
                    lesson_file = abs_c
                    break

            if lesson_file:
                self.send_response(200)
                is_md = lesson_file.endswith(".md")
                content_type = "text/markdown; charset=utf-8" if is_md else "text/html; charset=utf-8"
                self.send_header("Content-Type", content_type)
                self.send_cors()
                self.end_headers()
                with open(lesson_file, "rb") as f:
                    content_bytes = f.read()

                if not is_md:
                    try:
                        html_str = content_bytes.decode("utf-8")
                        # Strip standalone theme style tags/vars so dashboard theme switcher owns colors dynamically
                        html_str = re.sub(r'<style id="als-standalone-theme-vars">.*?</style>', '', html_str, flags=re.DOTALL)
                        html_str = re.sub(r'/\*\s*Custom Theme CSS Variables[^*]*\*/\s*:root\s*\{[^}]*\}', '', html_str, flags=re.DOTALL)
                        html_str = re.sub(r':root\s*\{\s*--background:[^}]*\}', '', html_str, flags=re.DOTALL)
                        theme_param = query.get("theme", ["dark"])[0]
                        preset_param = query.get("preset", ["slate-clean"])[0]
                        theme_injection = f"""<style id="als-dynamic-theme-vars">
/* Agentic Learning Studio - Dynamic Live Theme Injection */
:root,
html[data-theme-preset="editorial-paper"] {{
  --background: #fbfbfa !important;
  --foreground: #18181b !important;
  --card: #ffffff !important;
  --card-border: #e4e4e7 !important;
  --border: #e4e4e7 !important;
  --muted-foreground: #71717a !important;
  --primary: #2563eb !important;
  --primary-hover: #1d4ed8 !important;
  --primary-fg: #ffffff !important;
  --theme-primary-fg: #ffffff !important;
  --accent-badge: #eff6ff !important;
  --accent-badge-text: #1d4ed8 !important;
  color-scheme: light;
}}

html.dark,
html.dark[data-theme-preset="slate-clean"] {{
  --background: #0f172a !important;
  --foreground: #f8fafc !important;
  --card: #1e293b !important;
  --card-border: #334155 !important;
  --border: #334155 !important;
  --muted-foreground: #94a3b8 !important;
  --primary: #3b82f6 !important;
  --primary-hover: #2563eb !important;
  --primary-fg: #ffffff !important;
  --theme-primary-fg: #ffffff !important;
  --accent-badge: #1e3a8a !important;
  --accent-badge-text: #93c5fd !important;
  color-scheme: dark;
}}

html.dark[data-theme-preset="cyber-obsidian"],
html.dark[data-theme-preset="midnight-neon"] {{
  --background: #05070c !important;
  --foreground: #f1f5f9 !important;
  --card: #0d1117 !important;
  --card-border: #21262d !important;
  --border: #21262d !important;
  --muted-foreground: #8b949e !important;
  --primary: #06b6d4 !important;
  --primary-hover: #0891b2 !important;
  --primary-fg: #05070c !important;
  --theme-primary-fg: #05070c !important;
  --accent-badge: #083344 !important;
  --accent-badge-text: #67e8f9 !important;
  color-scheme: dark;
}}

html.dark[data-theme-preset="nordic-frost"] {{
  --background: #242933 !important;
  --foreground: #eceff4 !important;
  --card: #2e3440 !important;
  --card-border: #434c5e !important;
  --border: #434c5e !important;
  --muted-foreground: #d8dee9 !important;
  --primary: #88c0d0 !important;
  --primary-hover: #81a1c1 !important;
  --primary-fg: #2e3440 !important;
  --theme-primary-fg: #2e3440 !important;
  --accent-badge: #434c5e !important;
  --accent-badge-text: #88c0d0 !important;
  color-scheme: dark;
}}

html[data-theme-preset="solarized-ink"] {{
  --background: #fdf6e3 !important;
  --foreground: #073642 !important;
  --card: #eee8d5 !important;
  --card-border: #ded5ba !important;
  --border: #ded5ba !important;
  --muted-foreground: #657b83 !important;
  --primary: #268bd2 !important;
  --primary-hover: #1f6fa5 !important;
  --primary-fg: #ffffff !important;
  --theme-primary-fg: #ffffff !important;
  --accent-badge: #eee8d5 !important;
  --accent-badge-text: #b58900 !important;
  color-scheme: light;
}}

html.dark[data-theme-preset="forest-zen"] {{
  --background: #111c18 !important;
  --foreground: #e6f2ea !important;
  --card: #1b2b23 !important;
  --card-border: #2d4436 !important;
  --border: #2d4436 !important;
  --muted-foreground: #93b3a0 !important;
  --primary: #7fb685 !important;
  --primary-hover: #68a06f !important;
  --primary-fg: #0b1713 !important;
  --theme-primary-fg: #0b1713 !important;
  --accent-badge: #1e3a2a !important;
  --accent-badge-text: #b7e4c7 !important;
  color-scheme: dark;
}}

html.dark[data-theme-preset="warm-amber"] {{
  --background: #1c1917 !important;
  --foreground: #fafaf9 !important;
  --card: #292524 !important;
  --card-border: #44403c !important;
  --border: #44403c !important;
  --muted-foreground: #a8a29e !important;
  --primary: #f59e0b !important;
  --primary-hover: #d97706 !important;
  --primary-fg: #1c1917 !important;
  --theme-primary-fg: #1c1917 !important;
  --accent-badge: #451a03 !important;
  --accent-badge-text: #fcd34d !important;
  color-scheme: dark;
}}

body {{
  background-color: var(--background) !important;
  color: var(--foreground) !important;
  transition: background-color 0.2s cubic-bezier(0.16, 1, 0.3, 1), color 0.2s cubic-bezier(0.16, 1, 0.3, 1);
}}

/* Light mode component & container adaptations */
html:not(.dark) .bg-\\[var\\(--card\\)\\],
html:not(.dark) .bg-\\[var\\(--background\\)\\] {{
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.05);
}}

html:not(.dark) .bg-stone-900,
html:not(.dark) .bg-stone-900\\/80,
html:not(.dark) .bg-stone-950 {{
  background-color: #f8fafc !important;
  color: #0f172a !important;
  border-color: #e2e8f0 !important;
}}

html:not(.dark) .bg-stone-800 {{
  background-color: #f1f5f9 !important;
  color: #334155 !important;
  border-color: #cbd5e1 !important;
}}

html:not(.dark) .border-stone-800,
html:not(.dark) .border-stone-700 {{
  border-color: #e2e8f0 !important;
}}

html:not(.dark) .text-stone-100,
html:not(.dark) .text-stone-200 {{
  color: #0f172a !important;
}}

html:not(.dark) .text-stone-300,
html:not(.dark) .text-stone-400 {{
  color: #475569 !important;
}}

html:not(.dark) .text-stone-500 {{
  color: #64748b !important;
}}

html:not(.dark) .text-amber-300 {{
  color: #b45309 !important;
}}

html:not(.dark) .text-amber-200 {{
  color: #92400e !important;
}}

html:not(.dark) .jargon-card {{
  background: #fffbeb !important;
  border-color: #fcd34d !important;
}}

html:not(.dark) .jargon-title {{
  color: #b45309 !important;
}}

html:not(.dark) .jargon-pill {{
  background: #fef3c7 !important;
  color: #92400e !important;
}}

html:not(.dark) .bg-blue-950,
html:not(.dark) .bg-blue-950\\/80 {{
  background-color: #eff6ff !important;
  border-color: #bfdbfe !important;
  color: #1e40af !important;
}}

html:not(.dark) .bg-emerald-950,
html:not(.dark) .bg-emerald-950\\/80 {{
  background-color: #ecfdf5 !important;
  border-color: #a7f3d0 !important;
  color: #065f46 !important;
}}

html:not(.dark) .bg-amber-950,
html:not(.dark) .bg-amber-950\\/80 {{
  background-color: #fffbeb !important;
  border-color: #fde68a !important;
  color: #92400e !important;
}}

html:not(.dark) .bg-rose-950,
html:not(.dark) .bg-rose-950\\/80 {{
  background-color: #fff1f2 !important;
  border-color: #fecdd3 !important;
  color: #9f1239 !important;
}}

html:not(.dark) .text-emerald-400 {{
  color: #059669 !important;
}}

html:not(.dark) .text-blue-400 {{
  color: #2563eb !important;
}}

html:not(.dark) .text-rose-400 {{
  color: #e11d48 !important;
}}

html:not(.dark) ::-webkit-scrollbar-track {{
  background: var(--background) !important;
}}
html:not(.dark) ::-webkit-scrollbar-thumb {{
  background: #cbd5e1 !important;
}}

/* Clean, content-hugging text selection inside lessons */
::selection {{
  background-color: rgba(0, 229, 255, 0.28) !important;
  color: inherit !important;
}}

/* Ensure complete 4-sided borders on rendered tables across already-delivered & upcoming lessons */
table {{
  border-collapse: collapse;
  border: 1.5px solid var(--border, #475569) !important;
}}
table th,
table td {{
  border: 1px solid var(--border, #475569) !important;
}}
.tradeoff-table {{
  border: 1px solid var(--card-border, var(--border, #475569)) !important;
}}
.tradeoff-table tr:last-child td {{
  border-bottom: none !important;
}}
.tradeoff-table th:last-child,
.tradeoff-table td:last-child {{
  border-right: none !important;
}}
/* Prevent inline-code styles (.narrative-prose code) from leaking into fenced/workbench code blocks across already-rendered & upcoming lessons */
.narrative-prose pre code,
.code-workbench pre code,
.code-workbench-code code {{
  background: transparent !important;
  border: none !important;
  padding: 0 !important;
  border-radius: 0 !important;
  font-size: inherit !important;
  line-height: inherit !important;
  color: inherit !important;
  display: block;
}}
.code-workbench .code-workbench-code {{
  margin: 0;
  padding: 1rem 1.25rem;
  background: var(--theme-code-bg);
  border: 1px solid var(--theme-border);
  border-radius: 8px;
  overflow-x: auto;
  font-family: var(--font-mono, ui-monospace, SFMono-Regular, monospace);
  font-size: 0.85rem;
  line-height: 1.65;
  color: var(--theme-text);
  tab-size: 4;
}}
.code-workbench .code-workbench-code.has-line-numbers {{
  padding-left: 0;
  padding-right: 1.25rem;
}}
.code-workbench .code-workbench-code.has-line-numbers code {{
  display: table !important;
  width: 100%;
}}
.code-workbench .code-workbench-panel {{
  padding: 1rem 1.25rem;
}}
.code-workbench .code-workbench-panel.is-active {{
  display: block;
}}
.code-workbench .code-workbench-tab {{
  margin-bottom: -1px;
}}
.code-workbench .code-workbench-annotations,
.code-workbench > .code-workbench-annotations {{
  margin-top: 0;
  padding: 1rem 1.25rem 1.25rem;
  border-top: 1px solid var(--theme-border);
  display: flex;
  flex-direction: column;
  gap: 0.65rem;
  font-size: 0.875rem;
  line-height: 1.6;
}}
.code-workbench .code-workbench-annotation {{
  padding: 0;
  display: flex;
  gap: 0.65rem;
  align-items: flex-start;
}}
.code-workbench .code-workbench-annotation-line {{
  display: inline-flex;
  align-items: center;
  font-family: var(--font-mono, ui-monospace, SFMono-Regular, monospace);
  font-size: 0.76rem;
  line-height: 1.45;
  color: var(--theme-accent);
  background: var(--theme-accent-soft);
  border: 1px solid color-mix(in srgb, var(--theme-accent) 28%, transparent);
  border-radius: 5px;
  padding: 0.1rem 0.45rem;
  min-width: 0;
  margin-top: 0.12rem;
  white-space: nowrap;
  flex-shrink: 0;
  font-weight: 600;
}}
.code-workbench .code-workbench-annotation-text {{
  color: var(--theme-text);
  min-width: 0;
}}
.code-workbench .code-workbench-annotation-text code,
.narrative-prose .code-workbench-annotation-text code:not(pre code) {{
  background: var(--theme-code-bg);
  border: 1px solid var(--theme-border);
  padding: 0.08em 0.35em;
  border-radius: 4px;
  font-size: 0.84em;
  line-height: 1.3;
}}
/* Theme-aware syntax highlighting tokens (already-rendered & upcoming lessons) */
:root,
html.dark,
[data-theme="slate-clean"],
[data-theme="midnight-neon"],
[data-theme="nordic-frost"],
[data-theme="warm-amber"],
[data-theme="forest-zen"] {{
  --syn-kw: #c084fc;
  --syn-type: #fbbf24;
  --syn-str: #86efac;
  --syn-cmt: #7e8ea3;
  --syn-num: #fb923c;
  --syn-fn: #60a5fa;
  --syn-ann: #f472b6;
  --syn-op: #38bdf8;
  --syn-lit: #f472b6;
}}
html[data-theme="editorial-paper"],
html[data-theme="solarized-ink"],
html[data-theme-preset="editorial-paper"],
html[data-theme-preset="solarized-ink"],
html:not(.dark) {{
  --syn-kw: #7c3aed;
  --syn-type: #a16207;
  --syn-str: #047857;
  --syn-cmt: #64748b;
  --syn-num: #c2410c;
  --syn-fn: #1d4ed8;
  --syn-ann: #be185d;
  --syn-op: #0369a1;
  --syn-lit: #be185d;
}}
html.dark[data-theme="nordic-frost"],
html.dark[data-theme-preset="nordic-frost"] {{
  --syn-kw: #b48ead;
  --syn-type: #ebcb8b;
  --syn-str: #a3be8c;
  --syn-cmt: #818fa3;
  --syn-num: #d08770;
  --syn-fn: #88c0d0;
  --syn-ann: #bf616a;
  --syn-op: #81a1c1;
  --syn-lit: #b48ead;
}}
html.dark[data-theme="warm-amber"],
html.dark[data-theme-preset="warm-amber"] {{
  --syn-kw: #f0abfc;
  --syn-type: #fcd34d;
  --syn-str: #bef264;
  --syn-cmt: #a8a29e;
  --syn-num: #fb923c;
  --syn-fn: #7dd3fc;
  --syn-ann: #fda4af;
  --syn-op: #fde047;
  --syn-lit: #f9a8d4;
}}
html.dark[data-theme="forest-zen"],
html.dark[data-theme-preset="forest-zen"] {{
  --syn-kw: #d8b4fe;
  --syn-type: #e6b86b;
  --syn-str: #86efac;
  --syn-cmt: #7fa08b;
  --syn-num: #f4a261;
  --syn-fn: #7dd3fc;
  --syn-ann: #f9a8d4;
  --syn-op: #6ee7b7;
  --syn-lit: #f472b6;
}}
.hljs {{ background: transparent; color: inherit; padding: 0; }}
.hljs-keyword,
.hljs-selector-tag,
.hljs-meta .hljs-keyword {{ color: var(--syn-kw); font-weight: 500; }}
.hljs-type,
.hljs-title.class_,
.hljs-title.class_.inherited__,
.hljs-class .hljs-title,
.hljs-built_in {{ color: var(--syn-type); }}
.hljs-string,
.hljs-regexp,
.hljs-template-tag,
.hljs-addition {{ color: var(--syn-str); }}
.hljs-comment,
.hljs-quote {{ color: var(--syn-cmt); font-style: italic; }}
.hljs-number,
.hljs-attr,
.hljs-variable.constant_ {{ color: var(--syn-num); }}
.hljs-title,
.hljs-title.function_,
.hljs-section,
.hljs-name {{ color: var(--syn-fn); }}
.hljs-meta,
.hljs-symbol,
.hljs-bullet,
.hljs-attribute {{ color: var(--syn-ann); }}
.hljs-operator {{ color: var(--syn-op); }}
.hljs-literal,
.hljs-variable.language_,
.hljs-deletion {{ color: var(--syn-lit); font-weight: 500; }}
.hljs-subst {{ color: var(--theme-text); }}
.hljs-emphasis {{ font-style: italic; }}
.hljs-strong {{ font-weight: 700; }}
html.dark ::selection {{
  background-color: rgba(0, 229, 255, 0.32) !important;
  color: inherit !important;
}}
html::selection,
html.dark::selection,
html:not(.dark)::selection,
body::selection,
html.dark body::selection,
html:not(.dark) body::selection,
main::selection,
html.dark main::selection,
html:not(.dark) main::selection,
section::selection,
html.dark section::selection,
html:not(.dark) section::selection,
article::selection,
html.dark article::selection,
html:not(.dark) article::selection,
header::selection,
html.dark header::selection,
html:not(.dark) header::selection,
footer::selection,
html.dark footer::selection,
html:not(.dark) footer::selection {{
  background-color: transparent !important;
}}
p, .editorial-lead, h1, h2, h3, h4, h5, h6, li, blockquote,
.notion-p, .notion-h1, .notion-h2, .notion-h3 {{
  width: fit-content !important;
  max-width: 100% !important;
}}
</style>
<script id="als-theme-listener">
(function() {{
  function applyTheme(theme, preset) {{
    const isDark = (theme === 'dark');
    if (isDark) {{
      document.documentElement.classList.add('dark');
      document.documentElement.classList.remove('light');
    }} else {{
      document.documentElement.classList.remove('dark');
      document.documentElement.classList.add('light');
    }}
    if (preset) {{
      document.documentElement.setAttribute('data-theme-preset', preset);
      document.documentElement.setAttribute('data-theme', preset);
    }}
  }}

  const initialTheme = '{theme_param}';
  const initialPreset = '{preset_param}';
  applyTheme(initialTheme, initialPreset);

  window.addEventListener('message', function(e) {{
    if (e.data && e.data.type === 'als-theme-change') {{
      applyTheme(e.data.theme, e.data.preset);
    }}
  }});
}})();
</script>"""
                        if "studio-highlight.js" not in html_str:
                            theme_injection += (
                                '\n<script src="/assets/highlight.min.js"></script>'
                                '\n<script src="/assets/studio-highlight.js"></script>'
                            )
                        if "</head>" in html_str:
                            html_str = html_str.replace("</head>", theme_injection + "</head>", 1)
                        else:
                            html_str = theme_injection + html_str
                        content_bytes = html_str.encode("utf-8")
                    except Exception:
                        pass

                self.wfile.write(content_bytes)
            else:
                self.send_response(404)
                self.send_cors()
                self.end_headers()
                self.wfile.write(b"Lesson file not found")
            return

        elif path == "/api/note":
            rel_path = query.get("path", [""])[0]
            clean_rel = rel_path.replace("\\", "/")
            if ".." in clean_rel.split("/") or clean_rel.startswith("/") or "\x00" in clean_rel:
                self.send_response(403)
                self.send_cors()
                self.end_headers()
                self.wfile.write(b"Access denied")
                return

            notes_dir_rel = "notes"
            settings_path = os.path.join(self.inst_dir, "settings.json")
            if os.path.isfile(settings_path):
                try:
                    with open(settings_path, "r", encoding="utf-8") as sf:
                        s = json.load(sf)
                        notes_dir_rel = s.get("paths", {}).get("notesDir") or s.get("notesDir") or "notes"
                except Exception:
                    pass

            notes_dir = notes_dir_rel if os.path.isabs(notes_dir_rel) else os.path.join(self.base_dir, notes_dir_rel)
            norm_rel = os.path.normpath(clean_rel).lstrip("/")
            target = os.path.abspath(os.path.join(notes_dir, norm_rel))
            abs_notes = os.path.abspath(notes_dir)
            if not (target == abs_notes or target.startswith(abs_notes + os.sep)):
                self.send_response(403)
                self.send_cors()
                self.end_headers()
                self.wfile.write(b"Access denied")
                return

            if os.path.isfile(target):
                self.send_response(200)
                self.send_header("Content-Type", "text/markdown; charset=utf-8")
                self.send_cors()
                self.end_headers()
                with open(target, "rb") as f:
                    self.wfile.write(f.read())
            else:
                # Recursive fallback search inside notes_dir
                fallback_target = None
                target_base = os.path.basename(norm_rel)
                target_stem = target_base.replace(".md", "")
                if os.path.isdir(notes_dir):
                    for root, _, files in os.walk(notes_dir):
                        if target_base in files:
                            fallback_target = os.path.join(root, target_base)
                            break
                        for f in files:
                            if f.endswith(".md") and (target_stem in f or f.replace(".md", "") in target_stem):
                                fallback_target = os.path.join(root, f)
                                break
                        if fallback_target:
                            break

                if fallback_target and os.path.isfile(fallback_target):
                    self.send_response(200)
                    self.send_header("Content-Type", "text/markdown; charset=utf-8")
                    self.send_cors()
                    self.end_headers()
                    with open(fallback_target, "rb") as f:
                        self.wfile.write(f.read())
                else:
                    self.send_response(404)
                    self.send_cors()
                    self.end_headers()
                    self.wfile.write(b"Note not found")
            return

        elif path == "/api/decisions":
            mastery_file = os.path.join(self.inst_dir, "MASTERY-LOG.md")
            dec_file = mastery_file if os.path.isfile(mastery_file) else os.path.join(self.inst_dir, "DECISIONS.md")
            if os.path.isfile(dec_file):
                self.send_response(200)
                self.send_header("Content-Type", "text/markdown; charset=utf-8")
                self.send_header("X-ALS-Log-File", os.path.basename(dec_file))
                self.send_cors()
                self.end_headers()
                with open(dec_file, "rb") as f:
                    self.wfile.write(f.read())
            else:
                self.send_response(200)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_cors()
                self.end_headers()
                self.wfile.write(b"No MASTERY-LOG.md or DECISIONS.md found yet.")
            return

        elif path == "/api/telemetry":
            tel_path = os.path.join(self.inst_dir, "experience-telemetry.json")
            tel_data = {"events": []}
            if os.path.isfile(tel_path):
                try:
                    with open(tel_path, "r", encoding="utf-8") as f:
                        tel_data = json.load(f)
                except Exception:
                    pass
            events = tel_data.get("events", []) if isinstance(tel_data, dict) else []
            completed_events = [e for e in events if isinstance(e, dict) and e.get("type") == "topic_completed"]
            drift_info = {"flags": [], "completedCount": len(completed_events), "avgMinutes": None}
            try:
                import analyze_pedagogy as ap_mod
                manifest_path = os.path.join(self.inst_dir, "manifest.json")
                manifest_data = json.load(open(manifest_path, "r", encoding="utf-8")) if os.path.isfile(manifest_path) else {}
                est_map = ap_mod._extract_topic_minutes_map(manifest_data) if hasattr(ap_mod, "_extract_topic_minutes_map") else {}
                drift_info["flags"] = ap_mod.detect_drift(tel_data, topic_minutes_by_id=est_map) if hasattr(ap_mod, "detect_drift") else []
            except Exception:
                pass
            mins = [e.get("actualMinutes") for e in completed_events if isinstance(e.get("actualMinutes"), (int, float))]
            if mins:
                drift_info["avgMinutes"] = round(sum(mins) / len(mins), 1)
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_cors()
            self.end_headers()
            self.wfile.write(json.dumps({"telemetry": tel_data, "summary": drift_info}).encode("utf-8"))
            return

        elif path == "/api/pedagogy-profile":
            profile_path = os.path.join(self.inst_dir, "pedagogy-profile.json")
            payload_data = {}
            if os.path.isfile(profile_path):
                try:
                    with open(profile_path, "r", encoding="utf-8") as f:
                        payload_data = json.load(f)
                except Exception:
                    payload_data = {}
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_cors()
            self.end_headers()
            self.wfile.write(json.dumps(payload_data).encode("utf-8"))
            return

        elif path == "/api/curriculum/dag":
            manifest_path = os.path.join(self.inst_dir, "manifest.json")
            manifest_data = {}
            if os.path.isfile(manifest_path):
                try:
                    with open(manifest_path, "r", encoding="utf-8") as f:
                        manifest_data = json.load(f)
                except Exception:
                    manifest_data = {}
            dag_nodes = []
            dag_edges = []
            remaining_minutes = 0

            def _dag_add(topic, cluster_title, tier_name):
                nonlocal remaining_minutes
                tid = topic.get("topicId") or topic.get("id") or ""
                if not tid:
                    return
                done = bool(topic.get("completed")) or topic.get("status") == "completed"
                est = topic.get("estimatedMinutes")
                if not done and isinstance(est, (int, float)):
                    remaining_minutes += int(est)
                dag_nodes.append({
                    "id": tid,
                    "title": topic.get("title", tid),
                    "status": "completed" if done else "pending",
                    "cluster": cluster_title,
                    "tier": tier_name,
                    "estimatedMinutes": est if isinstance(est, (int, float)) else None,
                })
                for pre in topic.get("prerequisiteTopicIds") or []:
                    dag_edges.append({"from": pre, "to": tid})

            for tier in manifest_data.get("tiers", []) or []:
                for cluster in tier.get("clusters", []) or []:
                    for topic in cluster.get("topics", []) or []:
                        _dag_add(topic, cluster.get("title", ""), tier.get("name") or tier.get("title") or "")
            if not dag_nodes:
                for cluster in (manifest_data.get("curriculum", {}) or {}).get("clusters", []) or []:
                    for topic in cluster.get("topics", []) or []:
                        _dag_add(topic, cluster.get("title", ""), cluster.get("tierName", ""))
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_cors()
            self.end_headers()
            self.wfile.write(json.dumps({"nodes": dag_nodes, "edges": dag_edges, "remainingMinutes": remaining_minutes, "domainPack": manifest_data.get("domainPack", "")}).encode("utf-8"))
            return

        elif path == "/api/onboard/starters":
            script_dir = os.path.dirname(os.path.abspath(__file__))
            packs_dir = os.path.join(script_dir, "..", "resources", "starter-packs")
            packs = []
            if os.path.isdir(packs_dir):
                for fname in sorted(os.listdir(packs_dir)):
                    if not fname.endswith(".json"):
                        continue
                    try:
                        with open(os.path.join(packs_dir, fname), "r", encoding="utf-8") as pf:
                            pdata = json.load(pf)
                    except Exception:
                        continue
                    topic_count = sum(len(c.get("topics", []) or []) for t in pdata.get("tiers", []) or [] for c in t.get("clusters", []) or [])
                    packs.append({
                        "id": fname[:-5],
                        "title": pdata.get("courseTitle", fname),
                        "domainPack": pdata.get("domainPack", ""),
                        "topics": topic_count,
                        "summary": pdata.get("summary", ""),
                        "category": pdata.get("category", ""),
                        "level": pdata.get("level", ""),
                        "audience": pdata.get("audience", ""),
                        "hours": round((pdata.get("totalEstimatedMinutes") or 0) / 60),
                        "tiers": [t.get("title", "") for t in pdata.get("tiers", []) or []],
                    })
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_cors()
            self.end_headers()
            self.wfile.write(json.dumps(packs).encode("utf-8"))
            return

        elif path == "/api/instructions":
            project_inst = os.path.join(self.inst_dir, "INSTRUCTIONS.md")
            global_inst = os.path.join(get_global_studio_dir(), "USER-INSTRUCTIONS.md")

            def _read_text(p):
                try:
                    return open(p, "r", encoding="utf-8").read() if os.path.isfile(p) else ""
                except Exception:
                    return ""

            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_cors()
            self.end_headers()
            self.wfile.write(json.dumps({"project": _read_text(project_inst), "global": _read_text(global_inst), "projectPath": project_inst, "globalPath": global_inst}).encode("utf-8"))
            return

        elif path == "/api/events":
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "keep-alive")
            self.send_cors()
            self.end_headers()

            initial_hash = compute_instance_state_hash(self.inst_dir, self.base_dir)
            try:
                self.wfile.write(b": connected\n\n")
                self.wfile.flush()
                while True:
                    time.sleep(1.2)
                    current_hash = compute_instance_state_hash(self.inst_dir, self.base_dir)
                    if current_hash != initial_hash:
                        initial_hash = current_hash
                        msg = f"data: {json.dumps({'type': 'update', 'timestamp': time.time()})}\n\n"
                        self.wfile.write(msg.encode("utf-8"))
                        self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, Exception):
                pass
            return

        else:
            self.send_response(404)
            self.send_cors()
            self.end_headers()
            self.wfile.write(b"Not found")

    def do_POST(self):
        self.sync_active_instance()
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query)

        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length) if length > 0 else b"{}"
        try:
            payload = json.loads(body.decode("utf-8")) if body else {}
        except Exception:
            payload = {}

        if path == "/api/topic/status":
            topic_id = payload.get("topicId")
            status = payload.get("status", "completed")
            if status == "verified":
                status = "completed"
            evidence = payload.get("evidence", "")
            hypothesis = payload.get("hypothesis", "")
            discussion = payload.get("discussion_summary", "")

            # 1. Topic Status Reset (Zero Git Rollback Data Hazard)
            if status == "not_started":
                manifest_path = os.path.join(self.inst_dir, "manifest.json")
                if os.path.isfile(manifest_path):
                    try:
                        with open(manifest_path, "r", encoding="utf-8") as mf:
                            m_data = json.load(mf)

                        # Find topic and reset status to unseen across v5 tiers[] and legacy clusters[]
                        topic_title = None
                        for tier in m_data.get("tiers", []) or []:
                            for c in tier.get("clusters", []) or []:
                                for t in c.get("topics", []) or []:
                                    tid = t.get("topicId") or t.get("id")
                                    if tid == topic_id:
                                        t["completed"] = False
                                        t["status"] = "unseen"
                                        topic_title = t.get("title")
                                        break
                        for c in (m_data.get("curriculum") or {}).get("clusters", []) or []:
                            for t in c.get("topics", []) or []:
                                tid = t.get("topicId") or t.get("id")
                                if tid == topic_id:
                                    t["completed"] = False
                                    t["status"] = "unseen"
                                    topic_title = t.get("title")
                                    break

                        m_data["lastUpdated"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
                        with open(manifest_path, "w", encoding="utf-8") as mf:
                            json.dump(m_data, mf, indent=2)

                        # Update CURRICULUM.md tickbox
                        curric_path = os.path.join(self.inst_dir, "CURRICULUM.md")
                        if os.path.isfile(curric_path):
                            with open(curric_path, "r", encoding="utf-8") as cf:
                                c_lines = cf.readlines()
                            new_lines = []
                            clean_id = topic_id.replace("topic.", "")
                            for line in c_lines:
                                if (topic_title and re.search(r"-\s*\[x\]\s*" + re.escape(topic_title), line)) or f"`{clean_id}`" in line or f"`{topic_id}`" in line:
                                    new_lines.append(re.sub(r"-\s*\[x\]", "- [ ]", line, count=1))
                                else:
                                    new_lines.append(line)
                            with open(curric_path, "w", encoding="utf-8") as cf:
                                cf.write("".join(new_lines))

                    except Exception as e:
                        print(f"Error resetting topic {topic_id}: {e}")

            # 2. Advance or Activate Topic
            else:
                advance_script = os.path.join(CURRENT_SCRIPTS_DIR, "advance-cursor.py")
                if os.path.isfile(advance_script):
                    cmd = [sys.executable, advance_script, "--instance-dir", self.inst_dir]
                    if status == "completed":
                        cmd.extend(["--complete-topic", topic_id])
                        if evidence: cmd.extend(["--evidence", evidence])
                        if hypothesis: cmd.extend(["--hypothesis", hypothesis])
                        if discussion: cmd.extend(["--discussion-summary", discussion])
                    elif status == "in_progress":
                        cmd.extend(["--next-topic-id", topic_id])

                    subprocess.run(cmd, check=False)

            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_cors()
            self.end_headers()
            self.wfile.write(json.dumps({"status": "ok", "topicId": topic_id, "state": status}).encode("utf-8"))
            return

        elif path == "/api/projects/switch":
            StudioDashboardHandler.pinned_instance = False
            project_id = payload.get("projectId")
            with REGISTRY_LOCK:
                reg = get_live_projects_registry(current_inst_dir=StudioDashboardHandler.inst_dir, save_back=False)
                for p in reg.get("projects", []):
                    if p.get("id") == project_id:
                        reg["activeProjectId"] = project_id
                        save_projects_registry(reg)
                        new_inst = find_workspace_instance_dir(p.get("projectPath", ""))
                        if new_inst and os.path.isdir(new_inst):
                            StudioDashboardHandler.inst_dir = new_inst
                            StudioDashboardHandler.base_dir = get_base_dir_from_inst(new_inst)
                        break

            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_cors()
            self.end_headers()
            self.wfile.write(json.dumps({"status": "ok", "activeProjectId": project_id}).encode("utf-8"))
            return

        elif path == "/api/projects/create":
            name = payload.get("name", "New Studio Project")
            custom_path = payload.get("path", "").strip()
            track = payload.get("track", "full-mastery")
            starter = (payload.get("starter") or "").strip()

            init_script = os.path.join(CURRENT_SCRIPTS_DIR, "init-learning-instance.sh")
            proj_id = re.sub(r"[^a-zA-Z0-9_-]", "-", name.lower()).strip("-") or "workspace"

            # Default to isolated ~/.learning-studio/projects/<slug> if custom path is blank
            if not custom_path:
                target_dir = os.path.join(get_global_studio_dir(), "projects", proj_id)
            else:
                target_dir = os.path.abspath(os.path.expanduser(custom_path))

            if starter == "algorithms-intuition":
                starter = "dsa"
            if starter:
                packs_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "resources", "starter-packs")
                pack_file = os.path.join(packs_dir, f"{starter}.json")
                compile_script = os.path.join(CURRENT_SCRIPTS_DIR, "compile_curriculum.py")
                if os.path.isfile(pack_file) and os.path.isfile(compile_script):
                    os.makedirs(target_dir, exist_ok=True)
                    cmd = [sys.executable, compile_script, "--generated", pack_file, "--workspace", target_dir, "--force"]
                    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
                else:
                    cmd = ["bash", init_script, "--name", name, "--id", proj_id, "--starter", starter, "--path", target_dir, "-y"]
                    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
            else:
                cmd = ["bash", init_script, "--name", name, "--id", proj_id, "--track", track, "--path", target_dir, "-y"]
                res = subprocess.run(cmd, capture_output=True, text=True, check=False)

            if res.returncode == 0:
                with REGISTRY_LOCK:
                    # Remove from unregisteredPaths if previously deleted
                    reg = load_projects_registry()
                    unreg = set(reg.get("unregisteredPaths", []))
                    norm_target = os.path.abspath(target_dir)
                    if norm_target in unreg:
                        unreg.remove(norm_target)
                        reg["unregisteredPaths"] = list(unreg)
                        save_projects_registry(reg)

                    # Re-sync live projects
                    reg = get_live_projects_registry(current_inst_dir=StudioDashboardHandler.inst_dir, save_back=False)
                    matched = next((p for p in reg.get("projects", []) if os.path.abspath(os.path.expanduser(p.get("projectPath", ""))) == norm_target), None)
                    actual_id = matched["id"] if matched else proj_id
                    reg["activeProjectId"] = actual_id
                    save_projects_registry(reg)

                    new_inst = find_workspace_instance_dir(matched.get("projectPath", "")) if matched else resolve_instance_dir(project_id=actual_id)
                    if new_inst and os.path.isdir(new_inst):
                        StudioDashboardHandler.inst_dir = new_inst
                        StudioDashboardHandler.base_dir = get_base_dir_from_inst(new_inst)
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_cors()
                self.end_headers()
                self.wfile.write(json.dumps({"status": "created", "projectId": actual_id, "path": target_dir}).encode("utf-8"))
            else:
                self.send_response(500)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_cors()
                self.end_headers()
                self.wfile.write(json.dumps({"error": res.stderr or res.stdout or "Initialization failed"}).encode("utf-8"))
            return

        elif path == "/api/projects/delete":
            project_id = payload.get("projectId")
            if payload.get("deleteDirectory") is not True:
                self.send_response(400)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_cors()
                self.end_headers()
                self.wfile.write(json.dumps({"error": "Confirm directory deletion before retrying."}).encode("utf-8"))
                return

            with REGISTRY_LOCK:
                reg = load_projects_registry()
                projects = reg.get("projects", [])
                deleted_proj = next((p for p in projects if p.get("id") == project_id), None)
                if not deleted_proj:
                    self.send_response(404)
                    self.send_header("Content-Type", "application/json; charset=utf-8")
                    self.send_cors()
                    self.end_headers()
                    self.wfile.write(json.dumps({"error": "Project not found."}).encode("utf-8"))
                    return

                try:
                    delete_path = project_directory_for_deletion(deleted_proj, projects)
                    leftover_path = remove_project_directory(delete_path)
                except (OSError, ValueError) as e:
                    self.send_response(400 if isinstance(e, ValueError) else 500)
                    self.send_header("Content-Type", "application/json; charset=utf-8")
                    self.send_cors()
                    self.end_headers()
                    self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))
                    return

                deleted_norm = normalize_path(deleted_proj.get("projectPath"))
                served_norm = normalize_path(get_base_dir_from_inst(self.inst_dir)) if self.inst_dir else ""
                was_current = (
                    reg.get("activeProjectId") == project_id
                    or (served_norm and (served_norm == deleted_norm or served_norm.startswith(deleted_norm + os.sep)))
                )

                reg["projects"] = [p for p in projects if p.get("id") != project_id]
                reg["unregisteredPaths"] = [
                    u for u in reg.get("unregisteredPaths", []) if normalize_path(u) != deleted_norm
                ]
                if was_current:
                    reg["activeProjectId"] = reg["projects"][0]["id"] if reg["projects"] else None

                save_projects_registry(reg)

                # Update in-memory handler if the active or current project was deleted
                if was_current and reg.get("activeProjectId"):
                    StudioDashboardHandler.pinned_instance = False
                    new_active_inst = resolve_instance_dir(project_id=reg["activeProjectId"])
                    if new_active_inst and os.path.isdir(new_active_inst):
                        StudioDashboardHandler.inst_dir = new_active_inst
                        StudioDashboardHandler.base_dir = get_base_dir_from_inst(new_active_inst)

            response = {
                "status": "deleted",
                "projectId": project_id,
                "deletedDirectory": delete_path,
                "activeProjectId": reg.get("activeProjectId"),
            }
            if leftover_path:
                response["warning"] = f"Some files could not be removed and were left in {leftover_path}"
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_cors()
            self.end_headers()
            self.wfile.write(json.dumps(response).encode("utf-8"))
            return

        elif path == "/api/note":
            rel_path = payload.get("path", "").strip()
            content = payload.get("content", "")
            if not rel_path:
                self.send_response(400)
                self.send_cors()
                self.end_headers()
                self.wfile.write(b"Missing path")
                return

            clean_rel = rel_path.replace("\\", "/")
            if ".." in clean_rel.split("/") or clean_rel.startswith("/") or "\x00" in clean_rel:
                self.send_response(403)
                self.send_cors()
                self.end_headers()
                self.wfile.write(b"Access denied")
                return

            notes_dir_rel = "notes"
            settings_path = os.path.join(self.inst_dir, "settings.json")
            if os.path.isfile(settings_path):
                try:
                    with open(settings_path, "r", encoding="utf-8") as sf:
                        s = json.load(sf)
                        notes_dir_rel = s.get("paths", {}).get("notesDir") or s.get("notesDir") or "notes"
                except Exception:
                    pass

            notes_dir = notes_dir_rel if os.path.isabs(notes_dir_rel) else os.path.join(self.base_dir, notes_dir_rel)
            norm_rel = os.path.normpath(clean_rel).lstrip("/")
            target = os.path.abspath(os.path.join(notes_dir, norm_rel))
            abs_notes = os.path.abspath(notes_dir)
            if not (target == abs_notes or target.startswith(abs_notes + os.sep)):
                self.send_response(403)
                self.send_cors()
                self.end_headers()
                self.wfile.write(b"Access denied")
                return

            atomic_write_text(target, content)

            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_cors()
            self.end_headers()
            self.wfile.write(json.dumps({"status": "saved", "path": rel_path}).encode("utf-8"))
            return

        elif path in ["/highlights", "/api/highlights"]:
            raw_target = query.get("artifact", ["default"])[0]
            clean_rel = raw_target.replace("\\", "/")
            if ".." in clean_rel.split("/") or clean_rel.startswith("/") or "\x00" in clean_rel:
                self.send_response(403)
                self.send_cors()
                self.end_headers()
                self.wfile.write(b"Access denied")
                return
            existing = load_highlights_data(self.inst_dir, raw_target)
            if isinstance(payload, list):
                for item in payload:
                    existing.append(item)
            elif isinstance(payload, dict) and payload:
                existing.append(payload)

            save_highlights_data(self.inst_dir, raw_target, existing)
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_cors()
            self.end_headers()
            self.wfile.write(json.dumps(existing).encode("utf-8"))
            return

        elif path == "/api/settings":
            settings_path = os.path.join(self.inst_dir, "settings.json")
            data = {}
            if os.path.isfile(settings_path):
                try:
                    with open(settings_path, "r", encoding="utf-8") as f:
                        data = json.load(f)
                except Exception:
                    pass

            for k, v in payload.items():
                data[k] = v

            with open(settings_path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)

            # Also update global config defaults
            global_cfg_path = os.path.join(get_global_studio_dir(), "config.json")
            if os.path.isfile(global_cfg_path):
                try:
                    with open(global_cfg_path, "r", encoding="utf-8") as gf:
                        g_data = json.load(gf)
                    if "artifactStyle" in payload: g_data["artifactStyle"] = payload["artifactStyle"]
                    if "outputType" in payload: g_data["outputType"] = payload["outputType"]
                    with open(global_cfg_path, "w", encoding="utf-8") as gf:
                        json.dump(g_data, gf, indent=2)
                except Exception:
                    pass

            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_cors()
            self.end_headers()
            self.wfile.write(json.dumps({"status": "updated"}).encode("utf-8"))
            return

        elif path == "/api/revisions/rate":
            rev_id = payload.get("revisionId")
            status = payload.get("masteryStatus", "proficient")
            revisions_file = os.path.join(self.inst_dir, "revisions.json")
            if os.path.isfile(revisions_file):
                try:
                    with open(revisions_file, "r", encoding="utf-8") as f:
                        r_data = json.load(f)

                    # Anki-Style Spaced Repetition Scheduling
                    interval_days = 1 if status in ["learning", "needs_review"] else (3 if status == "proficient" else 7)
                    today = datetime.date.today()
                    next_dt = today + datetime.timedelta(days=interval_days)

                    for r in r_data.get("revisions", []):
                        if r.get("id") == rev_id or r.get("topicId") == rev_id:
                            r["masteryStatus"] = status
                            r["lastReviewed"] = today.strftime("%Y-%m-%d")
                            r["nextReviewDate"] = next_dt.strftime("%Y-%m-%d")
                            r["reviewCount"] = r.get("reviewCount", 0) + 1
                            r["streak"] = (r.get("streak", 0) + 1) if status == "mastered" else 0
                            r["isDue"] = False
                            break

                    with open(revisions_file, "w", encoding="utf-8") as f:
                        json.dump(r_data, f, indent=2)
                except Exception:
                    pass

            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_cors()
            self.end_headers()
            self.wfile.write(json.dumps({"status": "rated", "masteryStatus": status}).encode("utf-8"))
            return

        elif path == "/api/instructions":
            scope = str(payload.get("scope", "project")).lower()
            content = str(payload.get("content", ""))
            if scope == "global":
                target = os.path.join(get_global_studio_dir(), "USER-INSTRUCTIONS.md")
            else:
                target = os.path.join(self.inst_dir, "INSTRUCTIONS.md")
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with open(target, "w", encoding="utf-8") as f:
                f.write(content)
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_cors()
            self.end_headers()
            self.wfile.write(json.dumps({"status": "updated", "scope": scope, "path": target}).encode("utf-8"))
            return

        elif path == "/api/export":
            fmt = str(payload.get("format", "obsidian")).lower()
            if fmt not in ("obsidian", "anki", "static-course"):
                self.send_response(400)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_cors()
                self.end_headers()
                self.wfile.write(json.dumps({"status": "error", "error": f"unsupported format: {fmt}"}).encode("utf-8"))
                return
            script_dir = os.path.dirname(os.path.abspath(__file__))
            export_script = os.path.join(script_dir, "export_studio.py")
            exports_root = os.path.join(self.base_dir, "exports")
            out_target = os.path.join(exports_root, "anki.tsv" if fmt == "anki" else fmt + "-export")
            os.makedirs(exports_root, exist_ok=True)
            try:
                proc = subprocess.run([sys.executable, export_script, "--format", fmt, "--out", out_target, "--workspace", self.base_dir], capture_output=True, text=True, timeout=120)
                ok = proc.returncode == 0
                msg = (proc.stdout or proc.stderr or "").strip()[-500:]
            except Exception as e:
                ok = False
                msg = str(e)
            self.send_response(200 if ok else 500)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_cors()
            self.end_headers()
            self.wfile.write(json.dumps({"status": "exported" if ok else "error", "out": out_target, "message": msg}).encode("utf-8"))
            return

        elif path == "/api/onboard/ingest":
            text = str(payload.get("text", ""))
            if len(text) > 200000:
                self.send_response(400)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_cors()
                self.end_headers()
                self.wfile.write(json.dumps({"status": "error", "message": "input too large"}).encode("utf-8"))
                return
            script_dir = os.path.dirname(os.path.abspath(__file__))
            ingest_script = os.path.join(script_dir, "ingest_curriculum_source.py")
            tmp_in = None
            tmp_out = None
            try:
                with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as tf:
                    tf.write(text)
                    tmp_in = tf.name
                tmp_out = tmp_in + ".json"
                proc = subprocess.run([sys.executable, ingest_script, "--file", tmp_in, "--output", tmp_out], capture_output=True, text=True, timeout=60)
                if proc.returncode == 0 and os.path.isfile(tmp_out):
                    with open(tmp_out, "r", encoding="utf-8") as bf:
                        bundle = json.load(bf)
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json; charset=utf-8")
                    self.send_cors()
                    self.end_headers()
                    self.wfile.write(json.dumps(bundle).encode("utf-8"))
                else:
                    self.send_response(500)
                    self.send_header("Content-Type", "application/json; charset=utf-8")
                    self.send_cors()
                    self.end_headers()
                    self.wfile.write(json.dumps({"status": "error", "message": (proc.stderr or proc.stdout or "ingest failed").strip()[-500:]}).encode("utf-8"))
            except Exception as e:
                self.send_response(500)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_cors()
                self.end_headers()
                self.wfile.write(json.dumps({"status": "error", "message": str(e)}).encode("utf-8"))
            finally:
                for tmp_path in (tmp_in, tmp_out):
                    if tmp_path and os.path.isfile(tmp_path):
                        try:
                            os.unlink(tmp_path)
                        except Exception:
                            pass
            return

        elif path == "/api/pedagogy-profile":
            profile_path = os.path.join(self.inst_dir, "pedagogy-profile.json")
            profile = {}
            if os.path.isfile(profile_path):
                try:
                    with open(profile_path, "r", encoding="utf-8") as f:
                        profile = json.load(f)
                except Exception:
                    profile = {}
            if not isinstance(profile, dict):
                profile = {}
            allowed = {"pedagogicalArchetype", "persona", "explanationFlow", "depthPhilosophy", "analogyAnchorDomains", "jargonTooltipPolicy", "wordCountBand", "maxParagraphWords", "minVisualBlocks", "defaultWidgetClass", "widgetPolicy", "deliveryChannel", "recommendedThemeId", "typographyPreset", "verificationMode", "masteryLogFormat", "notesDensity"}
            defaults = profile.get("defaults") if isinstance(profile.get("defaults"), dict) else {}
            for key, value in (payload.get("defaults") or {}).items():
                if key in allowed:
                    defaults[key] = value
            profile["defaults"] = defaults
            profile["lastCalibratedAt"] = datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")
            os.makedirs(os.path.dirname(profile_path), exist_ok=True)
            with open(profile_path, "w", encoding="utf-8") as f:
                json.dump(profile, f, indent=2)
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_cors()
            self.end_headers()
            self.wfile.write(json.dumps({"status": "updated", "defaults": defaults}).encode("utf-8"))
            return

        else:
            self.send_response(404)
            self.send_cors()
            self.end_headers()
            self.wfile.write(b"Not found")

    def do_DELETE(self):
        self.sync_active_instance()
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query)

        if path in ["/highlights", "/api/highlights"]:
            raw_target = query.get("artifact", ["default"])[0]
            clean_rel = raw_target.replace("\\", "/")
            if ".." in clean_rel.split("/") or clean_rel.startswith("/") or "\x00" in clean_rel:
                self.send_response(403)
                self.send_cors()
                self.end_headers()
                self.wfile.write(b"Access denied")
                return
            hl_id = query.get("id", [None])[0]
            if hl_id:
                existing = load_highlights_data(self.inst_dir, raw_target)
                filtered = [h for h in existing if (h.get("id") if isinstance(h, dict) else None) != hl_id]
                save_highlights_data(self.inst_dir, raw_target, filtered)
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_cors()
                self.end_headers()
                self.wfile.write(json.dumps({"status": "deleted", "id": hl_id}).encode("utf-8"))
                return
            for c in get_highlights_candidates(self.inst_dir, raw_target):
                if os.path.isfile(c):
                    try:
                        os.remove(c)
                    except Exception:
                        pass
            save_highlights_data(self.inst_dir, raw_target, [])
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_cors()
            self.end_headers()
            self.wfile.write(json.dumps({"status": "cleared"}).encode("utf-8"))
            return

        self.send_response(404)
        self.send_cors()
        self.end_headers()
        self.wfile.write(b"Not found")

def main():
    parser = argparse.ArgumentParser(description="Agentic Learning Studio Localhost Interactive Workbench")
    parser.add_argument("--instance-dir", default=None, help="Path to .learning-studio (or legacy .system-design) directory")
    parser.add_argument("--project-id", default=None, help="Target registered project ID")
    parser.add_argument("--port", type=int, default=None, help="Port to serve dashboard on")
    parser.add_argument("--no-browser", action="store_true", help="Do not open browser automatically")
    parser.add_argument("--network", action="store_true", help="Expose dashboard on local network (binds to 0.0.0.0)")
    args = parser.parse_args()

    inst_dir = resolve_instance_dir(raw_dir=args.instance_dir, project_id=args.project_id)
    if not inst_dir or not os.path.isdir(inst_dir):
        print("[!] Error: No valid Agentic Learning Studio workspace found.")
        print("Run 'als init' in your project root or pass '--instance-dir <path>'.")
        sys.exit(1)

    base_dir = get_base_dir_from_inst(inst_dir)
    preferred_port = args.port or DEFAULT_PORT

    StudioDashboardHandler.inst_dir = inst_dir
    StudioDashboardHandler.base_dir = base_dir
    StudioDashboardHandler.pinned_instance = bool(args.instance_dir or args.project_id)
    sync_workspace_shared_css(inst_dir)

    host = "0.0.0.0" if args.network else "127.0.0.1"
    server, running_port = bind_dashboard_server(
        host,
        preferred_port,
        StudioDashboardHandler,
        allow_reuse=not (args.instance_dir or args.network),
    )

    if server is None:
        url = f"http://127.0.0.1:{running_port}"
        if args.project_id:
            try:
                req = urllib.request.Request(
                    f"{url}/api/projects/switch",
                    data=json.dumps({"projectId": args.project_id}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                )
                urllib.request.urlopen(req, timeout=2.0).close()
            except Exception:
                pass
        print(f"[*] Agentic Learning Studio Dashboard is already running at: {url}")
        if not args.no_browser:
            webbrowser.open(url)
        return

    port = server.server_address[1]
    url = f"http://127.0.0.1:{port}"
    if port != preferred_port:
        print(f"[i] Port {preferred_port} is in use, so the dashboard is using port {port} instead.")

    print(f"[*] Agentic Learning Studio Dashboard active at: {url}")
    if args.network:
        lan_ip = get_local_network_ip()
        network_url = f"http://{lan_ip}:{port}"
        print(f"[+] Network access:                           {network_url}")
    print(f"[-] Instance Directory: {inst_dir}")
    print(f"[-] Workspace Directory: {base_dir}")
    print("Press Ctrl+C to stop.")

    if not args.no_browser:
        webbrowser.open(url)

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping dashboard server...")
        server.server_close()

if __name__ == "__main__":
    main()
