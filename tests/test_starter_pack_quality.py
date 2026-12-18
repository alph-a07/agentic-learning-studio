#!/usr/bin/env python3
"""Starter-pack quality gate.

Every bundled course must read as hand-authored, not templated: specific
outcomes and sign-off checks per topic, a named misconception and real-world
anchor, distinct cluster and tier descriptions, a valid prerequisite DAG, and
catalogue metadata for the docs site and dashboard.

Per-pack report:  python3 tests/test_starter_pack_quality.py --report [pack ...]
"""
import collections
import glob
import json
import os
import re
import sys
import unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
PACK_DIR = os.path.join(REPO_ROOT, "skills", "als", "resources", "starter-packs")
SCRIPTS_DIR = os.path.join(REPO_ROOT, "skills", "als", "scripts")
sys.path.insert(0, SCRIPTS_DIR)

from lesson_builder import CALCULATOR_REGISTRY  # noqa: E402

CATEGORIES = {"cs-fundamentals", "software-engineering", "data-and-ai", "product"}
LEVELS = {"beginner", "intermediate", "advanced"}
EPISTEMIC = {"mechanistic-systems", "procedural-code", "formal-math", "empirical-causal", "conceptual-framework"}
WIDGETS = {
    "fault-injection-simulator", "interactive-code-workbench", "parameter-intuition-sandbox",
    "step-through-execution-tracer", "branching-scenario-simulator", "diagram-only", "none-calm-reader",
}
STUDENT_PACKS = {"dsa", "dbms", "operating-systems", "computer-networking"}

# Phrases from the old generator; any of them means a field was templated, not written.
TEMPLATE_PHRASES = (
    "where it breaks under failure or scale",
    "the production trade-off it embodies",
    "explain out loud unprompted",
    "core mechanisms, failure modes, and trade-offs",
    "prerequisite-ordered depth from first principles",
    "starter: prerequisite-ordered",
    "lorem ipsum",
    "todo",
    "tbd",
)
GATE_VERBS = re.compile(
    r"\b(explain|derive|trace|compute|calculate|draw|sketch|implement|write|code|compare|contrast|design|prove|"
    r"predict|diagnose|debug|identify|choose|justify|estimate|construct|convert|normali[sz]e|simulate|analy[sz]e|"
    r"walk|state|show|list|classify|decide|rank|fix|refactor|model|plan|argue|critique|evaluate|recommend|"
    r"measure|benchmark|configure|translate|reduce|apply|solve|run|build|map|break|defend|interpret|read|spot|"
    r"detect|recognise|recognize|reproduce|recover|rewrite|tune|size|pick|propose|demonstrate|specify|place|"
    r"partition|schedule|count|fill|label|annotate|reconstruct|attack|harden|threat-model|instrument|profile)\b",
    re.I,
)
TOPIC_ID = re.compile(r"^topic\.(\d+)\.(\d+)\.[a-z0-9][a-z0-9-]*$")


def load_packs():
    packs = {}
    for path in sorted(glob.glob(os.path.join(PACK_DIR, "*.json"))):
        with open(path, encoding="utf-8") as fh:
            packs[os.path.splitext(os.path.basename(path))[0]] = json.load(fh)
    return packs


def iter_topics(pack):
    for tier in pack.get("tiers", []):
        for cluster in tier.get("clusters", []):
            for topic in cluster.get("topics", []):
                yield tier, cluster, topic


def _norm(text):
    return re.sub(r"[^a-z0-9 ]", "", (text or "").lower()).strip()


def audit_pack(stem, pack):
    """Return a list of human-readable problems for one pack (empty == passes)."""
    problems = []

    def bad(msg):
        problems.append(msg)

    if pack.get("domainPack") != stem:
        bad(f"domainPack '{pack.get('domainPack')}' must equal file name '{stem}'")
    title = pack.get("courseTitle", "")
    if not title or title.lower().endswith("starter"):
        bad("courseTitle must be a real course name (no trailing 'Starter')")
    summary = pack.get("summary", "")
    if not 60 <= len(summary) <= 140:
        bad(f"summary must be a one-line 60-140 chars (got {len(summary)})")
    if re.search(r"\b(complete|comprehensive|everything|the university)\b", summary, re.I):
        bad("summary must not claim to be complete; only the System Design course is")
    if pack.get("category") not in CATEGORIES:
        bad(f"category must be one of {sorted(CATEGORIES)}")
    if pack.get("level") not in LEVELS:
        bad(f"level must be one of {sorted(LEVELS)}")
    if not 15 <= len(pack.get("audience", "")) <= 140:
        bad("audience must be a 15-140 char description of who the course is for")
    outcomes = pack.get("outcomes", [])
    if not (3 <= len(outcomes) <= 6) or any(len(o) < 25 for o in outcomes):
        bad("outcomes must list 3-6 concrete outcomes of >= 25 chars")
    if not isinstance(pack.get("prerequisites"), list):
        bad("prerequisites must be a list (may be empty)")
    if stem in STUDENT_PACKS and pack.get("category") != "cs-fundamentals":
        bad("student packs must use category 'cs-fundamentals'")
    if stem in STUDENT_PACKS and len(pack.get("syllabusAlignment", "")) < 30:
        bad("student packs must describe syllabusAlignment (which university course / textbook chapters it maps to)")

    tiers = pack.get("tiers", [])
    if not 4 <= len(tiers) <= 8:
        bad(f"expected 4-8 tiers, got {len(tiers)}")

    seen_tier_desc, seen_cluster_desc = set(), set()
    for ti, tier in enumerate(tiers, start=1):
        if tier.get("tierNumber") != ti:
            bad(f"tier {ti}: tierNumber must be sequential")
        desc = tier.get("description", "")
        if len(desc) < 60 or _norm(desc) in seen_tier_desc:
            bad(f"tier {ti}: description must be unique and >= 60 chars")
        seen_tier_desc.add(_norm(desc))
        clusters = tier.get("clusters", [])
        if not 2 <= len(clusters) <= 7:
            bad(f"tier {ti}: expected 2-7 clusters, got {len(clusters)}")
        for ci, cluster in enumerate(clusters, start=1):
            if cluster.get("clusterNumber") != ci or cluster.get("code") != f"{ti}.{ci}":
                bad(f"cluster {ti}.{ci}: clusterNumber/code must be sequential ('{ti}.{ci}')")
            cdesc = cluster.get("description", "")
            if len(cdesc) < 60 or _norm(cdesc) in seen_cluster_desc or " within " + _norm(tier.get("title", "")) in _norm(cdesc):
                bad(f"cluster {ti}.{ci}: description must be unique, specific, and >= 60 chars")
            seen_cluster_desc.add(_norm(cdesc))
            if not 3 <= len(cluster.get("topics", [])) <= 7:
                bad(f"cluster {ti}.{ci}: expected 3-7 topics, got {len(cluster.get('topics', []))}")

    topics = list(iter_topics(pack))
    if not 100 <= len(topics) <= 160:
        bad(f"expected 100-160 topics, got {len(topics)}")

    order = {}
    seen = collections.defaultdict(set)
    widget_counts = collections.Counter()
    calculators = 0
    total = 0
    for idx, (tier, cluster, topic) in enumerate(topics):
        tid = topic.get("topicId", "")
        where = f"{tid or '<missing id>'}"
        m = TOPIC_ID.match(tid)
        if not m or (int(m.group(1)), int(m.group(2))) != (tier["tierNumber"], cluster["clusterNumber"]):
            bad(f"{where}: topicId must be topic.<tier>.<cluster>.<kebab-slug> matching its position")
        if tid in order:
            bad(f"{where}: duplicate topicId")
        for pre in topic.get("prerequisiteTopicIds", []):
            if pre not in order:
                bad(f"{where}: prerequisite '{pre}' must be an earlier topic in this pack")
        order[tid] = idx

        t_title = topic.get("title", "")
        if not t_title or t_title != t_title.strip():
            bad(f"{where}: title missing")
        fields = {
            "understandSpec": (80, 400),
            "signOffGate": (60, 320),
            "misconception": (50, 320),
            "realWorldExample": (50, 320),
        }
        for field, (lo, hi) in fields.items():
            val = topic.get(field, "")
            if not lo <= len(val) <= hi:
                bad(f"{where}: {field} must be {lo}-{hi} chars (got {len(val)})")
            low = val.lower()
            for phrase in TEMPLATE_PHRASES:
                if re.search(r"\b" + re.escape(phrase) + r"\b", low):
                    bad(f"{where}: {field} contains templated phrase '{phrase}'")
            key = _norm(val)
            if key and key in seen[field]:
                bad(f"{where}: {field} duplicates another topic's text")
            seen[field].add(key)
        spec = topic.get("understandSpec", "")
        if _norm(spec).startswith("how " + _norm(t_title)):
            bad(f"{where}: understandSpec just restates the title")
        if not GATE_VERBS.search(topic.get("signOffGate", "")):
            bad(f"{where}: signOffGate must ask for an observable action (explain/derive/trace/implement/...)")
        mins = topic.get("estimatedMinutes")
        if not isinstance(mins, int) or not 10 <= mins <= 90:
            bad(f"{where}: estimatedMinutes must be an int in 10-90")
        else:
            total += mins
        if topic.get("epistemicType") not in EPISTEMIC:
            bad(f"{where}: invalid epistemicType")
        if topic.get("recommendedWidget") not in WIDGETS:
            bad(f"{where}: invalid recommendedWidget")
        widget_counts[topic.get("recommendedWidget")] += 1
        calc = topic.get("calculator")
        if calc is not None:
            calculators += 1
            if calc not in CALCULATOR_REGISTRY:
                bad(f"{where}: unknown calculator '{calc}'")

    if pack.get("totalEstimatedMinutes") != total:
        bad(f"totalEstimatedMinutes {pack.get('totalEstimatedMinutes')} != sum of topics {total}")
    if len(widget_counts) < 4:
        bad(f"use at least 4 distinct widgets (got {len(widget_counts)})")
    if topics and widget_counts.most_common(1)[0][1] > 0.45 * len(topics):
        bad(f"widget '{widget_counts.most_common(1)[0][0]}' used on more than 45% of topics")
    if stem in STUDENT_PACKS and calculators < 3:
        bad(f"student packs should bind >= 3 topics to a calculator (got {calculators})")
    return problems


class StarterPackQualityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.packs = load_packs()

    def test_student_packs_present(self):
        missing = STUDENT_PACKS - set(self.packs)
        self.assertFalse(missing, f"missing student packs: {sorted(missing)}")

    def test_every_pack_meets_quality_gate(self):
        failures = {}
        for stem, pack in self.packs.items():
            problems = audit_pack(stem, pack)
            if problems:
                failures[stem] = problems
        if failures:
            report = "\n".join(
                f"{stem}: {len(p)} problem(s)\n  - " + "\n  - ".join(p[:8]) for stem, p in sorted(failures.items())
            )
            self.fail("starter packs below quality bar:\n" + report)

    def test_topic_ids_unique_across_catalogue_per_pack(self):
        for stem, pack in self.packs.items():
            ids = [t["topicId"] for _, _, t in iter_topics(pack)]
            self.assertEqual(len(ids), len(set(ids)), stem)

    def test_packs_compile(self):
        import tempfile
        import subprocess
        for stem in ("dsa", "dbms"):
            if stem not in self.packs:
                continue
            with tempfile.TemporaryDirectory() as ws:
                res = subprocess.run(
                    [sys.executable, os.path.join(SCRIPTS_DIR, "compile_curriculum.py"),
                     "--generated", os.path.join(PACK_DIR, f"{stem}.json"), "--workspace", ws],
                    capture_output=True, text=True,
                )
                self.assertEqual(res.returncode, 0, res.stderr)
                with open(os.path.join(ws, ".learning-studio", "manifest.json"), encoding="utf-8") as fh:
                    manifest = json.load(fh)
                self.assertEqual(manifest["courseMeta"].get("category"), "cs-fundamentals")
                first = manifest["tiers"][0]["clusters"][0]["topics"][0]
                self.assertTrue(first["misconception"])
                self.assertTrue(first["realWorldExample"])


def _report(only=None):
    packs = {k: v for k, v in load_packs().items() if not only or k in only}
    width = max(len(s) for s in packs) if packs else 10
    bad_total = 0
    for stem, pack in packs.items():
        problems = audit_pack(stem, pack)
        n = sum(1 for _ in iter_topics(pack))
        status = "PASS" if not problems else f"FAIL ({len(problems)})"
        print(f"{stem:<{width}}  topics={n:<3} {status}")
        for p in problems[: (None if only else 5)]:
            print(f"{'':<{width}}    - {p}")
        bad_total += bool(problems)
    return bad_total


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--report":
        sys.exit(1 if _report(set(sys.argv[2:])) else 0)
    unittest.main(verbosity=2)
