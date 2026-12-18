#!/usr/bin/env python3
"""The System Design syllabus installs as the full course or as four shorter courses."""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
ALS = os.path.join(REPO_ROOT, "bin", "als")
TEMPLATE = os.path.join(REPO_ROOT, "skills", "als", "resources", "CURRICULUM-template.md")

# starter id -> tiers of CURRICULUM-template.md it installs
COURSES = {
    "system-design": ["0", "1", "2", "3", "4"],
    "system-design-fundamentals": ["0", "4"],
    "low-level-design": ["1", "4"],
    "high-level-design": ["2", "4"],
    "mobile-system-design": ["3", "4"],
}


def topics_per_tier():
    counts, tier, section = {}, None, ""
    with open(TEMPLATE, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            m = re.match(r"^# Tier (\d+)\b", line)
            if m:
                tier = m.group(1)
                counts[tier] = 0
            elif line.startswith("### "):
                section = line[4:]
            elif tier and section.startswith("Atomic Topics") and line.startswith("- [ ]"):
                counts[tier] += 1
    return counts


class SystemDesignCoursesTests(unittest.TestCase):
    def test_each_course_installs_its_tiers(self):
        per_tier = topics_per_tier()
        self.assertEqual(sum(per_tier.values()), 354)
        for starter, tiers in COURSES.items():
            with self.subTest(starter=starter), tempfile.TemporaryDirectory() as home, tempfile.TemporaryDirectory() as ws:
                env = dict(os.environ, HOME=home, ALS_GLOBAL_DIR=os.path.join(home, ".learning-studio"))
                res = subprocess.run([sys.executable, ALS, "init", ws, "--starter", starter],
                                     capture_output=True, text=True, env=env)
                self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
                with open(os.path.join(ws, ".learning-studio", "manifest.json"), encoding="utf-8") as fh:
                    clusters = json.load(fh)["curriculum"]["clusters"]
                self.assertEqual(sorted({c["tierId"].split(".")[-1] for c in clusters}), tiers)
                self.assertEqual(sum(len(c["topics"]) for c in clusters), sum(per_tier[t] for t in tiers))
                with open(os.path.join(ws, ".learning-studio", "settings.json"), encoding="utf-8") as fh:
                    self.assertEqual(json.load(fh).get("domainPack"), "system-design")


if __name__ == "__main__":
    unittest.main()
