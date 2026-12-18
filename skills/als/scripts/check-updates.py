#!/usr/bin/env python3
"""
check-updates.py
Checks for available updates to Agentic Learning Studio against the remote repository.
Uses raw plugin.json to avoid GitHub API rate limits.
Caches check results for 12 hours to prevent redundant network requests.
"""

import os
import sys
import json
import time
import argparse
import urllib.request
import re

REMOTE_PLUGIN_URL = "https://raw.githubusercontent.com/alph-a07/agentic-learning-studio/main/plugin.json"
CACHE_TTL_SECONDS = 12 * 3600


def parse_semver(v_str):
    clean = re.sub(r"^[^\d]*", "", str(v_str).strip())
    parts = []
    for piece in clean.split("."):
        m = re.match(r"^(\d+)", piece)
        parts.append(int(m.group(1)) if m else 0)
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts[:3])


def _get_global_studio_dir():
    env_dir = os.environ.get("ALS_GLOBAL_DIR")
    if env_dir:
        return os.path.expanduser(env_dir)
    return os.path.join(os.path.expanduser("~"), ".learning-studio")


def get_local_version(script_dir):
    global_dir = _get_global_studio_dir()
    candidates = [
        os.path.join(script_dir, "..", "SKILL.md"),
        os.path.join(script_dir, "SKILL.md"),
        os.path.join(script_dir, "..", "..", "SKILL.md"),
        os.path.join(script_dir, "..", "..", "..", "plugin.json"),
        os.path.join(global_dir, "plugin.json"),
        os.path.join(global_dir, "skills", "als", "SKILL.md"),
        os.path.join(os.path.expanduser("~"), ".learning-studio", "plugin.json"),
        os.path.join(os.path.expanduser("~"), ".learning-studio", "skills", "als", "SKILL.md"),
        os.path.join(os.path.expanduser("~"), ".system-design-studio", "plugin.json"),
    ]

    found_versions = []
    for p in candidates:
        if os.path.exists(p):
            try:
                with open(p, "r", encoding="utf-8") as f:
                    content = f.read()
                if p.endswith(".json"):
                    data = json.loads(content)
                    if data.get("version"):
                        found_versions.append(str(data["version"]).strip())
                elif "version:" in content:
                    m = re.search(r"version:\s*[\"']?([0-9\.]+)[\"']?", content)
                    if m:
                        found_versions.append(m.group(1).strip())
            except Exception:
                pass

    if found_versions:
        found_versions.sort(key=lambda v: parse_semver(v), reverse=True)
        return found_versions[0]

    return "5.0.1"


def get_cache_path(instance_dir=None):
    if instance_dir and os.path.isdir(instance_dir):
        return os.path.join(instance_dir, ".update-check.json")
    return os.path.join(_get_global_studio_dir(), ".update-check.json")


def check_for_updates(force=False, instance_dir=None):
    script_dir = os.path.dirname(os.path.abspath(__file__))
    if not instance_dir:
        instance_dir = ".learning-studio" if os.path.isdir(".learning-studio") else ".system-design"
    current_version = get_local_version(script_dir)
    cache_path = get_cache_path(instance_dir)

    now = time.time()
    if not force and os.path.exists(cache_path):
        try:
            with open(cache_path, "r", encoding="utf-8") as cf:
                cache = json.load(cf)
            if now - cache.get("timestamp", 0) < CACHE_TTL_SECONDS:
                cached_res = cache.get("result", {})
                cached_remote = cached_res.get("remoteVersion")
                curr_tuple = parse_semver(current_version)
                remote_tuple = parse_semver(cached_remote) if cached_remote else curr_tuple
                return {
                    "status": cached_res.get("status", "ok"),
                    "currentVersion": current_version,
                    "remoteVersion": cached_remote,
                    "updateAvailable": remote_tuple > curr_tuple,
                }
        except Exception:
            pass

    remote_version = None
    try:
        req = urllib.request.Request(
            REMOTE_PLUGIN_URL,
            headers={"User-Agent": "AgenticLearningStudio-UpdateCheck"},
        )
        with urllib.request.urlopen(req, timeout=3.0) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            remote_version = data.get("version")
    except Exception as e:
        return {
            "status": "offline_or_error",
            "currentVersion": current_version,
            "remoteVersion": None,
            "updateAvailable": False,
            "error": str(e),
        }

    curr_tuple = parse_semver(current_version)
    remote_tuple = parse_semver(remote_version) if remote_version else curr_tuple
    result = {
        "status": "ok",
        "currentVersion": current_version,
        "remoteVersion": remote_version,
        "updateAvailable": remote_tuple > curr_tuple,
    }

    try:
        os.makedirs(os.path.dirname(os.path.abspath(cache_path)), exist_ok=True)
        with open(cache_path, "w", encoding="utf-8") as cf:
            json.dump({"timestamp": now, "result": result}, cf)
    except Exception:
        pass

    return result


def main():
    parser = argparse.ArgumentParser(description="Check for Agentic Learning Studio updates.")
    parser.add_argument("--force", action="store_true", help="Bypass cached check")
    parser.add_argument("--instance-dir", default=None, help="Instance directory")
    parser.add_argument("--json", action="store_true", help="Output machine-readable JSON")
    parser.add_argument("--prompt", action="store_true", help="Output user-facing prompt alert if update available")

    args = parser.parse_args()
    res = check_for_updates(force=args.force, instance_dir=args.instance_dir)

    if args.json:
        print(json.dumps(res, indent=2))
        return

    curr = res.get("currentVersion", "unknown")
    remote = res.get("remoteVersion")

    if res.get("updateAvailable"):
        if args.prompt:
            print(f"""
🔔 **Agentic Learning Studio Update Available!**
A newer version (`v{remote}`) is available (you are currently on `v{curr}`).
To update while safely preserving all your progress, notes, and custom settings:
```bash
als update
```
""")
        else:
            print(f"🔔 Update available: v{remote} (current: v{curr})")
            print("   Run: als update")
    else:
        if not args.prompt:
            if res.get("status") == "ok":
                print(f"✅ Agentic Learning Studio is up to date (v{curr}).")
            else:
                print(f"ℹ️ Agentic Learning Studio (v{curr}) — update check skipped ({res.get('error', 'offline')}).")


if __name__ == "__main__":
    main()
