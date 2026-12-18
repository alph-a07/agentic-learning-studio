#!/usr/bin/env python3
"""Dashboard port handling and project registry reconciliation."""

import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SCRIPTS_DIR = os.path.join(REPO_ROOT, "skills", "als", "scripts")
DASHBOARD = os.path.join(SCRIPTS_DIR, "serve-dashboard.py")
MANAGE_PROJECTS = os.path.join(SCRIPTS_DIR, "manage-projects.py")


def free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def make_workspace(path, title):
    ws = os.path.join(path, ".learning-studio")
    os.makedirs(ws, exist_ok=True)
    with open(os.path.join(ws, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump({"courseTitle": title, "domainPack": "byoc", "tiers": []}, f)
    os.makedirs(os.path.join(path, "notes"), exist_ok=True)
    return ws


def get_json(url, method="GET", payload=None):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=3.0) as resp:
        return json.loads(resp.read().decode("utf-8"))


class DashboardRegistryTests(unittest.TestCase):
    def setUp(self):
        self.root = os.path.realpath(tempfile.mkdtemp(prefix="als-dash-reg-"))
        self.home = os.path.join(self.root, "home")
        self.global_dir = os.path.join(self.home, ".learning-studio")
        os.makedirs(self.global_dir)
        self.env = os.environ.copy()
        self.env["HOME"] = self.home
        self.env["ALS_GLOBAL_DIR"] = self.global_dir
        self.env["PYTHONUNBUFFERED"] = "1"
        self.procs = []

    def tearDown(self):
        for proc in self.procs:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()
            for stream in (proc.stdout, proc.stderr):
                if stream:
                    stream.close()
        shutil.rmtree(self.root, ignore_errors=True)

    def registry_path(self):
        return os.path.join(self.global_dir, "projects.json")

    def write_registry(self, projects, active=None, unregistered=None):
        with open(self.registry_path(), "w", encoding="utf-8") as f:
            json.dump({
                "$schemaVersion": "5.0",
                "activeProjectId": active or (projects[0]["id"] if projects else None),
                "projects": projects,
                "unregisteredPaths": unregistered or [],
            }, f)

    def read_registry(self):
        with open(self.registry_path(), encoding="utf-8") as f:
            return json.load(f)

    def start(self, *args, env=None, cwd=None):
        proc = subprocess.Popen(
            [sys.executable, DASHBOARD, "--no-browser", *args],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=env or self.env,
            cwd=cwd,
        )
        self.procs.append(proc)
        deadline = time.time() + 10
        lines = []
        while time.time() < deadline:
            line = proc.stdout.readline()
            if not line:
                if proc.poll() is not None:
                    break
                continue
            lines.append(line)
            if "active at:" in line or "already running at:" in line:
                url = line.split("at:", 1)[1].strip()
                return proc, url, "".join(lines)
        self.fail(f"Dashboard did not start: {''.join(lines)}{proc.stderr.read() if proc.poll() is not None else ''}")

    def test_busy_port_falls_back_to_next_free_port(self):
        proj = os.path.join(self.root, "proj")
        ws = make_workspace(proj, "Proj")
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as blocker:
            blocker.bind(("127.0.0.1", 0))
            blocker.listen(1)
            busy_port = blocker.getsockname()[1]
            _proc, url, output = self.start("--instance-dir", ws, "--port", str(busy_port))
            self.assertIn(f"Port {busy_port} is in use", output)
            self.assertNotEqual(url, f"http://127.0.0.1:{busy_port}")
            health = get_json(f"{url}/api/health")
            self.assertEqual(health["app"], "agentic-learning-studio-dashboard")

    def test_second_launch_reuses_running_dashboard(self):
        proj = os.path.join(self.root, "proj")
        make_workspace(proj, "Proj")
        self.write_registry([{"id": "proj", "name": "Proj", "projectPath": proj}])
        port = free_port()
        _first, url, _ = self.start("--project-id", "proj", "--port", str(port))
        second, second_url, output = self.start("--project-id", "proj", "--port", str(port))
        self.assertIn("already running", output)
        self.assertEqual(second_url, url)
        self.assertEqual(second.wait(timeout=5), 0)

    def test_stale_entries_are_pruned_and_saved(self):
        live = os.path.join(self.root, "live")
        ws = make_workspace(live, "Live")
        no_workspace = os.path.join(self.root, "plain-folder")
        os.makedirs(no_workspace)
        link = os.path.join(self.root, "live-link")
        os.symlink(live, link)
        self.write_registry([
            {"id": "live", "name": "Live", "projectPath": live},
            {"id": "gone", "name": "Gone", "projectPath": os.path.join(self.root, "deleted-long-ago")},
            {"id": "plain", "name": "Plain", "projectPath": no_workspace},
            {"id": "live-dup", "name": "Live again", "projectPath": link},
        ], active="gone", unregistered=[os.path.join(self.root, "also-gone")])

        _proc, url, _ = self.start("--instance-dir", ws, "--port", str(free_port()))
        data = get_json(f"{url}/api/projects")
        self.assertEqual([p["id"] for p in data["projects"]], ["live"])
        self.assertEqual(data["activeProjectId"], "live")

        saved = self.read_registry()
        self.assertEqual([p["id"] for p in saved["projects"]], ["live"])
        self.assertEqual(saved["unregisteredPaths"], [])
        self.assertNotIn("progress", saved["projects"][0])

        mtime = os.path.getmtime(self.registry_path())
        time.sleep(0.05)
        get_json(f"{url}/api/projects")
        self.assertEqual(os.path.getmtime(self.registry_path()), mtime, "unchanged registry must not be rewritten")

    def test_sibling_workspaces_are_not_auto_registered(self):
        parent = os.path.join(self.root, "code")
        sibling = os.path.join(parent, "someone-elses-course")
        make_workspace(sibling, "Not mine")
        cwd = os.path.join(parent, "current")
        os.makedirs(cwd)
        proj = os.path.join(self.root, "proj")
        make_workspace(proj, "Proj")
        self.write_registry([{"id": "proj", "name": "Proj", "projectPath": proj}])
        env = dict(self.env)
        env.pop("ALS_GLOBAL_DIR")

        _proc, url, _ = self.start("--project-id", "proj", "--port", str(free_port()), env=env, cwd=cwd)
        data = get_json(f"{url}/api/projects")
        self.assertEqual([p["id"] for p in data["projects"]], ["proj"])

    def test_delete_removes_folder_and_entry_immediately(self):
        keep = os.path.join(self.root, "keep")
        doomed = os.path.join(self.root, "doomed")
        make_workspace(keep, "Keep")
        doomed_ws = make_workspace(doomed, "Doomed")
        read_only = os.path.join(doomed_ws, "lessons")
        os.makedirs(read_only)
        with open(os.path.join(read_only, "lesson.html"), "w", encoding="utf-8") as f:
            f.write("<p>x</p>")
        os.chmod(os.path.join(read_only, "lesson.html"), 0o444)
        self.write_registry([
            {"id": "doomed", "name": "Doomed", "projectPath": doomed},
            {"id": "keep", "name": "Keep", "projectPath": keep},
        ], active="doomed")

        _proc, url, _ = self.start("--project-id", "doomed", "--port", str(free_port()))
        result = get_json(f"{url}/api/projects/delete", "POST", {"projectId": "doomed", "deleteDirectory": True})
        self.assertEqual(result["status"], "deleted")
        self.assertEqual(result["activeProjectId"], "keep")
        self.assertNotIn("warning", result)
        self.assertFalse(os.path.exists(doomed))
        self.assertEqual([n for n in os.listdir(self.root) if "als-deleting" in n], [])

        data = get_json(f"{url}/api/projects")
        self.assertEqual([p["id"] for p in data["projects"]], ["keep"])
        saved = self.read_registry()
        self.assertEqual([p["id"] for p in saved["projects"]], ["keep"])
        self.assertEqual(saved["unregisteredPaths"], [])
        status = get_json(f"{url}/api/status")
        self.assertEqual(status["manifest"].get("courseTitle"), "Keep")

    def test_manage_projects_list_prunes_missing_projects(self):
        live = os.path.join(self.root, "live")
        make_workspace(live, "Live")
        self.write_registry([
            {"id": "gone", "name": "Gone", "projectPath": os.path.join(self.root, "gone")},
            {"id": "live", "name": "Live", "projectPath": live},
        ], active="gone")
        res = subprocess.run([sys.executable, MANAGE_PROJECTS, "list", "--json"], capture_output=True, text=True, env=self.env, check=True)
        listed = json.loads(res.stdout)
        self.assertEqual([p["id"] for p in listed["projects"]], ["live"])
        saved = self.read_registry()
        self.assertEqual([p["id"] for p in saved["projects"]], ["live"])
        self.assertEqual(saved["activeProjectId"], "live")


if __name__ == "__main__":
    unittest.main(verbosity=2)
