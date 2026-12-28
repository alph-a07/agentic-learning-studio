#!/usr/bin/env python3
"""Sign-off records and review cards must come from the course itself.

Starter courses outside system design used to inherit ADR boilerplate about
"blast radius" and "packet loss" on every mastery log entry and review card.
"""

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCRIPTS = REPO / "skills" / "als" / "scripts"
RESOURCES = REPO / "skills" / "als" / "resources"

SYSTEM_DESIGN_BOILERPLATE = [
    "blast radius",
    "packet loss",
    "partition states",
    "network/hardware boundaries",
    "Assumed naive architectural approach",
    "Quantitative trade-off defended",
]


def first_topic(manifest):
    return manifest["tiers"][0]["clusters"][0]["topics"][0]


class StarterCourseRecordsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.env = dict(os.environ, HOME=str(self.root), ALS_GLOBAL_DIR=str(self.root / ".als-global"))

    def tearDown(self):
        self.tmp.cleanup()

    def init_course(self, starter):
        project = self.root / starter
        proc = subprocess.run(
            [sys.executable, str(REPO / "bin" / "als"), "init", str(project), "--starter", starter],
            capture_output=True, text=True, env=self.env,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        return project / ".learning-studio"

    def complete_first_topic(self, ws):
        manifest = json.loads((ws / "manifest.json").read_text())
        topic = first_topic(manifest)
        for args in (
            ["advance-cursor.py", "--instance-dir", str(ws), "--complete-topic", topic["topicId"],
             "--evidence", "Explained it cold.", "--no-auto-notes"],
            ["update-revisions.py", "--instance-dir", str(ws), "--sync"],
        ):
            proc = subprocess.run([sys.executable, str(SCRIPTS / args[0]), *args[1:]],
                                  capture_output=True, text=True, env=self.env)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        revisions = json.loads((ws / "revisions.json").read_text())
        cards = revisions.get("revisions", revisions) if isinstance(revisions, dict) else revisions
        card = next(c for c in cards if c.get("topicId") == topic["topicId"])
        return topic, card

    def test_mastery_format_follows_the_course(self):
        expected = {"dsa": "derivation-card", "frontend-engineering": "pattern-card", "product-strategy": "case-rubric"}
        for starter, fmt in expected.items():
            with self.subTest(starter=starter):
                ws = self.init_course(starter)
                profile = json.loads((ws / "pedagogy-profile.json").read_text())
                self.assertEqual(profile["defaults"]["masteryLogFormat"], fmt)

    def test_records_use_topic_content_not_system_design_boilerplate(self):
        for starter in ("operating-systems", "dsa"):
            with self.subTest(starter=starter):
                ws = self.init_course(starter)
                topic, card = self.complete_first_topic(ws)

                self.assertEqual(card["realityCheckPrompt"], topic["signOffGate"])
                self.assertEqual(card["naiveTrap"], topic["misconception"])
                self.assertEqual(card["realWorldExample"], topic["realWorldExample"])
                self.assertEqual(card["clusterId"], manifest_cluster_code(ws))

                log = (ws / "MASTERY-LOG.md").read_text()
                self.assertIn(topic["misconception"], log)
                for phrase in SYSTEM_DESIGN_BOILERPLATE:
                    self.assertNotIn(phrase, log, f"{starter} mastery log: {phrase}")
                    self.assertNotIn(phrase, json.dumps(card), f"{starter} review card: {phrase}")


def manifest_cluster_code(ws):
    manifest = json.loads((ws / "manifest.json").read_text())
    return manifest["tiers"][0]["clusters"][0]["code"]


class LessonThemeVariablesTest(unittest.TestCase):
    def test_no_custom_property_cycles(self):
        """A var() cycle makes every property in it invalid, so standalone lessons lose their theme."""
        edges = {}
        for path in (RESOURCES / "lesson-template.html", RESOURCES / "studio-core.css"):
            for name, value in re.findall(r"(--[\w-]+)\s*:\s*([^;{}]+)", path.read_text()):
                edges.setdefault(name, set()).update(re.findall(r"var\(\s*(--[\w-]+)", value))

        def reaches(start, target):
            seen, stack = set(), [start]
            while stack:
                for ref in edges.get(stack.pop(), ()):
                    if ref == target:
                        return True
                    if ref not in seen:
                        seen.add(ref)
                        stack.append(ref)
            return False

        cycles = sorted(name for name in edges if reaches(name, name))
        self.assertEqual(cycles, [], f"custom properties in a var() cycle: {cycles}")


if __name__ == "__main__":
    unittest.main()
