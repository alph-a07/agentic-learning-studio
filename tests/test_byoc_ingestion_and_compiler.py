#!/usr/bin/env python3
"""
test_byoc_ingestion_and_compiler.py
Universal BYOC pipeline: multi-format ingestion classification + deterministic
curriculum compilation + --splice-bridge mid-course adaptation.
"""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).parent.parent
INGEST = REPO_ROOT / "skills" / "agentic-learning-studio" / "scripts" / "ingest_curriculum_source.py"
COMPILE = REPO_ROOT / "skills" / "agentic-learning-studio" / "scripts" / "compile_curriculum.py"


def run_ingest(tmp, *args):
    out = Path(tmp) / "seed.json"
    result = subprocess.run(
        [sys.executable, str(INGEST), *args, "--output", str(out)],
        capture_output=True, text=True, cwd=str(REPO_ROOT))
    assert result.returncode == 0, result.stdout + result.stderr
    return json.loads(out.read_text(encoding="utf-8"))


def generated_curriculum():
    def topic(tid, title, spec, gate, minutes=30, widget="parameter-intuition-sandbox", prereqs=None):
        return {
            "topicId": tid, "title": title, "understandSpec": spec,
            "signOffGate": gate, "estimatedMinutes": minutes,
            "epistemicType": "formal-math", "recommendedWidget": widget,
            "prerequisiteTopicIds": prereqs or [],
        }
    return {
        "courseTitle": "Linear Algebra Crash",
        "domainPack": "byoc",
        "tiers": [{
            "tierNumber": 1, "title": "Eigen Theory", "description": "",
            "clusters": [{
                "clusterNumber": 1, "code": "1.1", "title": "Eigen Basics", "description": "",
                "topics": [
                    topic("topic.1.1.eigenvalues", "Eigenvalues & Eigenvectors", "Intuition first", "Derive on a 2x2 example"),
                    topic("topic.1.1.diagonalization", "Diagonalization", "Powers via eigenbasis", "Diagonalize a symmetric matrix", prereqs=["topic.1.1.eigenvalues"]),
                ],
            }],
        }],
    }


class TestByocIngestion(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="als-byoc-")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def test_single_topic_classification(self):
        bundle = run_ingest(self.tmp, "--text", "Teach me Transformer KV-cache paging tonight, I have 45 minutes")
        self.assertEqual(bundle["input_mode"], "single_topic")
        self.assertGreaterEqual(len(bundle["topic_candidates"]), 1)
        self.assertTrue(bundle["topic_candidates"][0]["title"])

    def test_flat_list_classification(self):
        text = "- Fractions and decimals\n- Percentages\n- Ratios and proportions\n- Interest basics\n"
        bundle = run_ingest(self.tmp, "--text", text)
        self.assertIn(bundle["input_mode"], ("flat_list", "rough_outline"))
        self.assertGreaterEqual(len(bundle["topic_candidates"]), 3)

    def test_structured_file_fast_path(self):
        syllabus = Path(self.tmp) / "syllabus.md"
        syllabus.write_text(
            "# Tier 1: Foundations\n\n## 1. [1.1] Number Sense\n\n"
            "- [ ] Fractions - Part-whole intuition - *Tick off when: Converts fractions to decimals cold*\n",
            encoding="utf-8")
        bundle = run_ingest(self.tmp, "--file", str(syllabus))
        self.assertEqual(bundle["input_mode"], "structured_file")


class TestByocCompiler(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="als-compile-")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.ws = Path(self.tmp) / "ws"
        self.ws.mkdir(parents=True)
        subprocess.run(["git", "init", "-q"], cwd=str(self.ws), capture_output=True)
        subprocess.run(["git", "config", "user.email", "test@local"], cwd=str(self.ws), capture_output=True)
        subprocess.run(["git", "config", "user.name", "ALS Test"], cwd=str(self.ws), capture_output=True)
        self.generated = Path(self.tmp) / "generated.json"
        self.generated.write_text(json.dumps(generated_curriculum()), encoding="utf-8")

    def compile(self, *extra):
        result = subprocess.run(
            [sys.executable, str(COMPILE), "--generated", str(self.generated),
             "--workspace", str(self.ws), *extra],
            capture_output=True, text=True, cwd=str(REPO_ROOT))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result

    def manifest_topics(self):
        manifest = json.loads((self.ws / ".learning-studio" / "manifest.json").read_text(encoding="utf-8"))
        return manifest, [t for tier in manifest["tiers"] for c in tier["clusters"] for t in c["topics"]]

    def test_compile_emits_workspace(self):
        self.compile()
        manifest, topics = self.manifest_topics()
        self.assertEqual(manifest["domainPack"], "byoc")
        self.assertEqual(len(topics), 2)
        curriculum = (self.ws / ".learning-studio" / "CURRICULUM.md").read_text(encoding="utf-8")
        self.assertIn("Eigenvalues & Eigenvectors", curriculum)
        self.assertIn("Tick off when:", curriculum)
        self.assertTrue((self.ws / ".learning-studio" / "CURSOR.md").exists())
        self.assertTrue((self.ws / ".learning-studio" / "settings.json").exists())

    def test_splice_bridge_preserves_completion(self):
        self.compile()
        # Mark first topic completed, then splice a bridge before the second.
        manifest_path = self.ws / ".learning-studio" / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["tiers"][0]["clusters"][0]["topics"][0]["completed"] = True
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

        result = subprocess.run(
            [sys.executable, str(COMPILE),
             "--generated", str(manifest_path),
             "--workspace", str(self.ws),
             "--splice-bridge", "--before-topic-id", "topic.1.1.diagonalization",
             "--bridge-title", "Repeated Eigenvalues",
             "--bridge-spec", "Geometric multiplicity warm-up",
             "--bridge-gate", "Decides diagonalizability on one defective example",
             "--bridge-minutes", "15", "--bridge-epistemic-type", "formal-math",
             "--bridge-widget", "worked-example"],
            capture_output=True, text=True, cwd=str(REPO_ROOT))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        _manifest, topics = self.manifest_topics()
        by_id = {t["topicId"]: t for t in topics}
        self.assertTrue(by_id["topic.1.1.eigenvalues"].get("completed"), "completion must survive splicing")
        bridges = [t for t in topics if t.get("isBridge")]
        self.assertEqual(len(bridges), 1)
        self.assertEqual(bridges[0]["title"], "Repeated Eigenvalues")
        curriculum = (self.ws / ".learning-studio" / "CURRICULUM.md").read_text(encoding="utf-8")
        self.assertIn("Repeated Eigenvalues", curriculum)


if __name__ == "__main__":
    unittest.main(verbosity=2)
