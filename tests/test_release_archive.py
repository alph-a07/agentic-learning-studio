#!/usr/bin/env python3
"""Release-archive integrity: what `curl | sh` users actually download.

GitHub builds the install tarball with `git archive`, which honours
`export-ignore` in .gitattributes. These tests build the same archive from the
working tree and install from it with git absent from PATH, so the
curl + tar code path in install.sh is exercised end to end.
"""
import os
import shutil
import subprocess
import tarfile
import tempfile
import unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
PREFIX = "agentic-learning-studio-main/"
DEV_ONLY = ("tests/", "docs/", "scripts/", "dummy-project/", ".github/", ".dev-sandbox/")


def _git(*args, env=None):
    return subprocess.run(["git", *args], cwd=REPO_ROOT, env=env, check=True,
                          capture_output=True, text=True).stdout.strip()


def _is_git_checkout():
    if not shutil.which("git"):
        return False
    try:
        return _git("rev-parse", "--is-inside-work-tree") == "true"
    except subprocess.CalledProcessError:
        return False


@unittest.skipUnless(_is_git_checkout(), "requires a git checkout")
class ReleaseArchiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="als-archive-")
        env = dict(os.environ, GIT_INDEX_FILE=os.path.join(cls.tmp, "index"))
        _git("read-tree", "HEAD", env=env)
        _git("add", "-A", env=env)
        tree = _git("write-tree", env=env)
        cls.archive = os.path.join(cls.tmp, "main.tar.gz")
        _git("archive", "--worktree-attributes", f"--prefix={PREFIX}", "--format=tar.gz",
             tree, "-o", cls.archive)
        with tarfile.open(cls.archive) as tf:
            cls.names = [n[len(PREFIX):] for n in tf.getnames() if n.startswith(PREFIX)]

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_engine_scripts_ship_in_archive(self):
        scripts = [n for n in self.names if n.startswith("skills/als/scripts/") and n.endswith(".py")]
        for required in ("serve-dashboard.py", "configure-curriculum.py", "advance-cursor.py",
                         "verify-instance.py", "lesson_builder.py"):
            self.assertIn(f"skills/als/scripts/{required}", scripts)
        self.assertIn("skills/als/SKILL.md", self.names)
        self.assertIn("bin/als", self.names)
        self.assertIn("install.sh", self.names)

    def test_dev_only_paths_are_excluded(self):
        leaked = [n for n in self.names if n.startswith(DEV_ONLY)]
        self.assertEqual(leaked, [], f"maintainer-only files leaked into release archive: {leaked[:5]}")

    def test_export_ignore_patterns_are_anchored(self):
        with open(os.path.join(REPO_ROOT, ".gitattributes"), encoding="utf-8") as fh:
            rules = [l.split()[0] for l in fh if "export-ignore" in l and not l.lstrip().startswith("#")]
        unanchored = [r for r in rules if not r.startswith("/")]
        self.assertEqual(unanchored, [], f"unanchored export-ignore rules match nested dirs: {unanchored}")

    def test_piped_install_without_git_uses_archive(self):
        nogit = os.path.join(self.tmp, "nogit-bin")
        os.makedirs(nogit, exist_ok=True)
        for d in os.environ.get("PATH", "").split(os.pathsep):
            if not os.path.isdir(d):
                continue
            for name in os.listdir(d):
                src, dst = os.path.join(d, name), os.path.join(nogit, name)
                if name == "git" or os.path.lexists(dst) or not os.access(src, os.X_OK):
                    continue
                os.symlink(src, dst)
        home = os.path.join(self.tmp, "home")
        os.makedirs(home)
        env = {"HOME": home, "PATH": nogit, "ALS_ARCHIVE_URL": "file://" + self.archive}
        with open(os.path.join(REPO_ROOT, "install.sh"), "rb") as script:
            proc = subprocess.run(["sh", "-s", "--", "--defaults", "--claude"], stdin=script,
                                  env=env, capture_output=True, text=True, timeout=300)
        self.assertEqual(proc.returncode, 0, proc.stdout[-2000:] + proc.stderr[-2000:])
        self.assertIn("Fetching Agentic Learning Studio from GitHub via curl", proc.stdout)
        installed = os.path.join(home, ".claude", "skills", "als", "scripts", "serve-dashboard.py")
        self.assertTrue(os.path.isfile(installed), "engine scripts missing after archive install")
        self.assertTrue(os.path.isfile(os.path.join(home, ".learning-studio", "bin", "als")))


if __name__ == "__main__":
    unittest.main(verbosity=2)
