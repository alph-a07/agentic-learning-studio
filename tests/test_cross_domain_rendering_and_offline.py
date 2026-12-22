#!/usr/bin/env python3
"""
test_cross_domain_rendering_and_offline.py
Cross-domain rendering + offline guarantees for Agentic Learning Studio v5.0:
- A BYOC (byoc pack) lesson using parameter sandbox / worked example / case
  study / code workbench passes render-lesson.py audit with a crafting
  directive: no packet-drop failure-toggle requirement, no systems niche
  lints (BGP), native MathML present.
- The same payload in legacy mode (no directive) still gets the systems
  failure-injection warning (zero-regression guard for v4 behavior).
- Compiled HTML is fully offline: zero external script/link URLs, inlined
  studio-core.css, stamped typography preset.
- Multiple parameter sandboxes get unique DOM ids and uniquely named
  compute functions (no global collisions).
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).parent.parent
SCRIPTS_DIR = REPO_ROOT / "skills" / "als" / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

LT = chr(60)  # avoid literal angle-bracket sequences in this source


def build_payload():
    return {
        "meta": {
            "topicId": "topic.1.1.eigenvalues",
            "title": "Eigenvalues & Eigenvectors",
            "tier": "Tier 1",
            "cluster": "Eigen Basics",
        },
        "nodes": [
            {"type": "section", "title": "The Problem", "badge": "Problem"},
            {
                "type": "paragraph",
                "text": "Why do some directions survive unchanged? This {{jargon:eigen}} question matters.",
                "jargons": {
                    "eigen": {
                        "term": "eigenvalue",
                        "category": "Math",
                        "definition": "A scalar where stretching only occurs.",
                    }
                },
            },
            {
                "type": "worked_example",
                "title": "2x2 Diagonalization",
                "problem": "Diagonalize A = [[2,0],[0,3]].",
                "steps": [
                    {"step": "Characteristic polynomial", "explanation": "det(A - lambda I) = (2-lambda)(3-lambda)."},
                    {"step": "Eigenvalues", "explanation": "lambda = 2 and lambda = 3."},
                ],
                "takeaway": "Diagonal matrices make powers trivial.",
            },
            {"type": "section", "title": "The Mechanism", "badge": "Mechanism"},
            {
                "type": "formula",
                "name": "Eigen Equation",
                "expression": "A v = lambda v",
                "variables": {"A": "matrix", "v": "eigenvector"},
                "derivation": ["Av = lambda v by definition"],
                "conclusion": "v only scales.",
            },
            {
                "type": "parameter_sandbox",
                "title": "Eigen Sandbox One",
                "parameters": [{"name": "lambda", "min": -3, "max": 5, "default": 2, "step": 0.5, "unit": ""}],
                "compute_js": "var w = 2;",
                "svg_template": LT + 'svg viewBox="0 0 100 40">' + LT + 'rect x="1" y="10" width="60" height="20"/>' + LT + '/svg>',
                "caption": "Slide lambda.",
            },
            {
                "type": "parameter_sandbox",
                "title": "Eigen Sandbox Two",
                "parameters": [{"name": "mu", "min": 0, "max": 4, "default": 1, "step": 1, "unit": ""}],
                "compute_js": "function computeSandbox() { return 1; }",
                "svg_template": LT + 'svg viewBox="0 0 100 40">' + LT + '/svg>',
                "caption": "Second sandbox must not collide with the first.",
            },
            {"type": "section", "title": "Cases", "badge": "Cases"},
            {
                "type": "case_study",
                "title": "Repeated Eigenvalues",
                "context": "A has lambda=2 twice. Diagonalizable?",
                "options": [
                    {"label": "Yes, always", "description": "Two independent eigenvectors always exist.", "pros": "Simple", "cons": "False for defective matrices"},
                    {"label": "Only if geometric multiplicity is 2", "description": "Need two independent eigenvectors.", "pros": "Correct criterion", "cons": "Requires extra check"},
                ],
                "trade_off_summary": [{"dimension": "Rigor", "summary": "Criterion costs a rank computation."}],
            },
            {"type": "section", "title": "Code", "badge": "Code"},
            {
                "type": "code_workbench",
                "title": "numpy eig",
                "stages": [
                    {"name": "Naive", "language": "python", "code": "import numpy as np\nprint(np.linalg.eig([[2,0],[0,3]]))"},
                    {"name": "Idiomatic", "language": "python", "code": "w, v = np.linalg.eig(A)"},
                ],
                "annotations": [{"line": "1", "note": "eig returns values and vectors."}],
            },
            {"type": "section", "title": "Defense", "badge": "Defense"},
            {"type": "paragraph", "text": "Mentioning BGP convergence flaps here would be a confusing example, nominally."},
        ],
    }


DIRECTIVE = {
    "schemaVersion": "5.0",
    "topicId": "topic.1.1.eigenvalues",
    "domainPack": "byoc",
    "epistemicType": "formal-math",
    "wordCountBand": [100, 3000],
    "maxParagraphWords": 120,
    "minVisualBlocks": 2,
    "widgetClass": "parameter-intuition-sandbox",
    "jargonTooltipPolicy": "unpack-everything",
    "masteryLogFormat": "derivation-card",
    "verificationMode": "practical-micro-task",
    "pedagogicalArchetype": "feynman-intuitive",
    "persona": "patient-professor",
    "analogyAnchors": [],
    "codeLanguage": "python",
    "resolvedCustomInstructions": {},
    "driftFlags": [],
    "generatedAt": "2026-01-01T00:00:00Z",
}

class TestCrossDomainRendering(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="als-xdomain-")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.ws = Path(self.tmp) / "ws"
        self.inst = self.ws / ".learning-studio"
        (self.inst / "lessons").mkdir(parents=True)
        (self.inst / "settings.json").write_text(json.dumps({
            "artifactStyle": "slate-clean",
            "typographyPreset": "editorial-serif",
            "domainPack": "byoc",
            "paths": {"lessonsDir": ".learning-studio/lessons"},
        }), encoding="utf-8")
        (self.inst / "CURRICULUM.md").write_text(
            "# Tier 1\n## 1. [1.1] Eigen Basics\n"
            "- [ ] Eigenvalues & Eigenvectors - Intuition first - *Tick off when: Derive on a 2x2 example*\n",
            encoding="utf-8",
        )
        self.payload_path = Path(self.tmp) / "payload.json"
        self.payload_path.write_text(json.dumps(build_payload()), encoding="utf-8")
        self.directive_path = Path(self.tmp) / "directive.json"
        self.directive_path.write_text(json.dumps(DIRECTIVE), encoding="utf-8")

    def _render(self, extra_args):
        cmd = [
            sys.executable,
            str(SCRIPTS_DIR / "render-lesson.py"),
            "--topic-id", "topic.1.1.eigenvalues",
            "--instance-dir", str(self.inst),
            "--data-file", str(self.payload_path),
        ] + extra_args
        return subprocess.run(cmd, capture_output=True, text=True, cwd=str(REPO_ROOT))

    def test_byoc_render_offline_and_directive_pass(self):
        result = self._render(["--directive-file", str(self.directive_path)])
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, output[-2000:])
        self.assertNotIn("Missing Failure Injection", output)
        self.assertNotIn("BGP convergence flaps", output)
        html_path = self.inst / "lessons" / "1-1-eigenvalues.html"
        self.assertTrue(html_path.exists(), "lesson must land in .learning-studio/lessons (no doubled path)")
        self.assertFalse((self.inst / ".learning-studio").exists())
        html = html_path.read_text(encoding="utf-8")
        self.assertNotIn(LT + 'script src="http', html)
        self.assertNotIn(LT + 'link href="http', html)
        self.assertIn(LT + "math", html)
        self.assertIn('data-typography="editorial-serif"', html)
        self.assertIn(".parameter-sandbox", html)  # studio-core.css inlined
        for cls in ("worked-example", "code-workbench", "case-study", "parameter-sandbox"):
            self.assertIn(cls, html)
        input_ids = re.findall(r'id="(psandbox-\d+-input-0)"', html)
        self.assertEqual(len(input_ids), 2)
        self.assertEqual(len(set(input_ids)), 2, "sandbox input ids must be unique per instance")

    def test_legacy_mode_keeps_systems_failure_toggle_warning(self):
        result = self._render(["--audit-only"])
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 1)
        self.assertIn("Missing Failure Injection", output)

    def test_mathml_and_new_node_units(self):
        from lesson_builder import FormulaNode, LessonDocument, ParagraphNode

        formula_html = FormulaNode("Eigen", "A v = lambda^2", {}, [], "scales").render_html({})
        self.assertIn(LT + "math", formula_html)
        self.assertIn("msup", formula_html)
        para_html = ParagraphNode("Value {{math:x^2 + y}}").render_html({})
        self.assertIn(LT + "math", para_html)
        doc = LessonDocument.from_dict(build_payload())
        _tabs, panes = doc.to_html_components()
        for cls in ("worked-example", "code-workbench", "parameter-sandbox", "case-study"):
            self.assertIn(cls, panes)
        # Code workbench v5.2.3 rendering & bundled highlight.js guards
        self.assertIn("cwb-stage-btn", panes)
        self.assertIn("code-workbench-stage-header", panes)
        self.assertIn("code-workbench-copy", panes)
        self.assertIn("data-lang=", panes)
        self.assertIn('class="language-', panes)
        res_dir = REPO_ROOT / "skills" / "als" / "resources"
        self.assertTrue((res_dir / "highlight.min.js").is_file())
        self.assertTrue((res_dir / "highlight.js.LICENSE").is_file())
        self.assertTrue((res_dir / "studio-highlight.js").is_file())
        tpl = (res_dir / "lesson-template.html").read_text(encoding="utf-8")
        css = (res_dir / "studio-core.css").read_text(encoding="utf-8")
        srv = (REPO_ROOT / "skills" / "als" / "scripts" / "serve-dashboard.py").read_text(encoding="utf-8")
        self.assertIn(".narrative-prose code:not(pre code)", tpl)
        self.assertIn(".narrative-prose pre code", tpl)
        self.assertIn("{{SHARED_HLJS_SCRIPT}}", tpl)
        self.assertIn(".narrative-prose pre code", css)
        self.assertIn(".code-workbench .code-workbench-annotation-line", css)
        self.assertIn(".hljs-keyword", css)
        self.assertIn('"/assets/highlight.min.js"', srv)
        self.assertIn('"/assets/studio-highlight.js"', srv)
        self.assertIn(".narrative-prose pre code", srv)


if __name__ == "__main__":
    unittest.main(verbosity=2)
