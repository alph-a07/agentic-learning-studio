#!/usr/bin/env python3
"""
test_pedagogy_analyzer_and_directives.py
Verifies the 0-token analyze-pedagogy resolver: directive fields per domain,
micro-lesson compression, CX pacing-drift recalibration, and legacy
(.system-design) manifest resolution.
"""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).parent.parent
ANALYZE = REPO_ROOT / "skills" / "agentic-learning-studio" / "scripts" / "analyze_pedagogy.py"


def v5_manifest(epistemic="formal-math", minutes=30):
    return {
        "schemaVersion": "5.0",
        "domainPack": "byoc",
        "courseTitle": "Linear Algebra Crash",
        "tiers": [{
            "tierId": "tier.1", "name": "Tier 1",
            "clusters": [{
                "clusterId": "cluster.1.1", "title": "Eigen Basics",
                "topics": [{
                    "topicId": "topic.1.1.eigenvalues",
                    "title": "Eigenvalues & Eigenvectors",
                    "estimatedMinutes": minutes,
                    "epistemicType": epistemic,
                    "recommendedWidget": "parameter-intuition-sandbox",
                    "prerequisiteTopicIds": [],
                }],
            }],
        }],
    }


PEDAGOGY_DEFAULTS = {
    "pedagogicalArchetype": "feynman-intuitive",
    "persona": "patient-professor",
    "wordCountBand": [800, 1500],
    "maxParagraphWords": 120,
    "minVisualBlocks": 2,
    "defaultWidgetClass": "parameter-intuition-sandbox",
    "jargonTooltipPolicy": "unpack-everything",
    "verificationMode": "socratic-probe",
    "masteryLogFormat": "derivation-card",
    "analogyAnchorDomains": [],
}


class TestPedagogyAnalyzer(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="als-pedagogy-")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def make_ws(self, manifest, state_dir=".learning-studio", telemetry=None, topic_id="topic.1.1.eigenvalues"):
        ws = Path(self.tmp) / "ws"
        inst = ws / state_dir
        (inst / "lessons").mkdir(parents=True)
        (inst / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        (inst / "pedagogy-profile.json").write_text(
            json.dumps({"schemaVersion": "5.0", "defaults": PEDAGOGY_DEFAULTS}), encoding="utf-8")
        (inst / "INSTRUCTIONS.md").write_text(
            "# Studio Custom Instructions\n\n## Global\nConcrete matrices first.\n", encoding="utf-8")
        if telemetry is not None:
            (inst / "experience-telemetry.json").write_text(json.dumps(telemetry), encoding="utf-8")
        result = subprocess.run(
            [sys.executable, str(ANALYZE), "--topic-id", topic_id, "--workspace", str(ws)],
            capture_output=True, text=True, cwd=str(REPO_ROOT))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        slug = topic_id.replace("topic.", "").replace(".", "-")
        directive_path = inst / "lessons" / f".crafting-directive-{slug}.json"
        self.assertTrue(directive_path.exists(), f"directive missing at {directive_path}")
        return json.loads(directive_path.read_text(encoding="utf-8"))

    def test_directive_fields_byoc(self):
        d = self.make_ws(v5_manifest())
        self.assertEqual(d["domainPack"], "byoc")
        self.assertEqual(d["epistemicType"], "formal-math")
        self.assertEqual(d["widgetClass"], "parameter-intuition-sandbox")
        self.assertEqual(d["wordCountBand"], [800, 1500])
        self.assertEqual(d["masteryLogFormat"], "derivation-card")
        self.assertIn("Concrete matrices first.", d["resolvedCustomInstructions"].get("projectGlobal") or "")

    def test_micro_lesson_compression(self):
        d = self.make_ws(v5_manifest(minutes=10))
        self.assertEqual(d["wordCountBand"], [400, 750])
        self.assertEqual(d["widgetClass"], "diagram-only")

    def test_pacing_drift_compresses_band(self):
        telemetry = {
            "completedCount": 2,
            "firstTryClosureStreak": 0,
            "events": [
                {"type": "topic_completed", "details": {"actualMinutes": 70}},
                {"type": "topic_completed", "details": {"actualMinutes": 72}},
            ],
            "highlightNodeDistribution": {},
            "pendingDriftFlags": [],
        }
        d = self.make_ws(v5_manifest(minutes=30), telemetry=telemetry)
        self.assertEqual(d["wordCountBand"], [640, 1200])
        self.assertEqual(d["jargonTooltipPolicy"], "unpack-everything")
        self.assertTrue(any(f["type"] == "pacing-overrun" and f["autoAdjusted"] for f in d["driftFlags"]))

    def test_legacy_manifest_resolves_system_design_pack(self):
        legacy = {
            "curriculum": {
                "clusters": [{
                    "id": "cluster.0.1", "code": "0.1", "title": "Transport",
                    "topics": [{"id": "topic.0.1.tcp-vs-udp", "title": "TCP vs UDP"}],
                }]
            }
        }
        d = self.make_ws(legacy, state_dir=".system-design", topic_id="topic.0.1.tcp-vs-udp")
        self.assertEqual(d["domainPack"], "system-design")
        self.assertEqual(d["epistemicType"], "mechanistic-systems")


if __name__ == "__main__":
    unittest.main(verbosity=2)
