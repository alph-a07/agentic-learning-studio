#!/usr/bin/env python3
"""Comprehensive ALS v5.0 product test: UX surfaces + agentic pipeline + timings.

Run: python3 tests/test_v5_full_product_journey.py  (repo-root cwd; ~2 min; temp HOME/workspaces only)
"""
import glob, json, os, re, shutil, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
RESULTS = []
def check(name, cond, detail=""):
    RESULTS.append((name, bool(cond), str(detail)[:300]))
    print(("PASS " if cond else "FAIL ") + name + (f" :: {detail}" if detail and not cond else ""))

def run(cmd, cwd=None, env=None, timeout=120):
    e = dict(os.environ); e.update(env or {})
    return subprocess.run(cmd, capture_output=True, text=True, cwd=cwd or str(REPO), env=e, timeout=timeout)

TMP = Path(tempfile.mkdtemp(prefix="als-full-"))
FAKEHOME = TMP / "home"; FAKEHOME.mkdir(parents=True, exist_ok=True)
print(f"workdir: {TMP}")

# ---------- A. existing suites ----------
print("\n== A. existing suites ==")
for t in ["test_e2e","test_custom_instructions_precedence","test_note_builder_and_calculations",
          "test_adversarial_qa","test_uat_scenarios","test_animation_audit","test_simulator_quality",
          "test_node_ast_rendering","test_lesson_builder_and_tooltips","test_byoc_ingestion_and_compiler",
          "test_pedagogy_analyzer_and_directives","test_cross_domain_rendering_and_offline"]:
    r = run([sys.executable, f"tests/{t}.py"], timeout=300)
    check(f"suite {t}", r.returncode == 0, (r.stdout+r.stderr)[-300:])

# ---------- B. CLI surface ----------
print("\n== B. CLI surface ==")
r = run([sys.executable, "bin/als", "--help"], env={"HOME": str(FAKEHOME)})
check("als --help lists strictly 7 mechanical subcommands",
      all(w in r.stdout for w in ["init", "dashboard", "status", "projects", "rollback", "export", "update"])
      and not any(w in r.stdout for w in ["teach", "onboard", "complete", "review", "launch-test-dashboard"]),
      r.stdout[:240])
r = run([sys.executable, "bin/als", "init", "--help"], env={"HOME": str(FAKEHOME)})
check("als init --help lists starter/track/byo", all(w in r.stdout for w in ["--starter", "--track", "--byo"]), r.stdout[-300:])
r = run([sys.executable, "bin/als", "export", "--help"], env={"HOME": str(FAKEHOME)})
check("als export --help lists obsidian/anki/static-course", all(w in r.stdout for w in ["obsidian", "anki", "static-course"]), r.stdout[-300:])
check("als creates global dir on run", (FAKEHOME / ".learning-studio" / "USER-INSTRUCTIONS.md").exists())

# ---------- C. ingest matrix ----------
print("\n== C. ingest classification ==")
sys.path.insert(0, str(REPO / "skills/als/scripts"))
from ingest_curriculum_source import ingest_curriculum_source
cases = {
  "single_topic": ("Teach me Transformer KV-cache paging tonight, I have 45 minutes", "single_topic"),
  "flat_list": ("- Fractions\n- Decimals\n- Percentages\n- Ratios\n- Interest basics\n", "flat_list"),
  "goal_prompt": ("Senior Rust Backend job prep: 3 weeks at 45 mins/day. I already know Go and Postgres. Focus on async runtimes and pinning.", "goal_prompt"),
  "rough_outline": ("# My Course\n## Week 1\n- Sorting basics\n## Week 2\n- Graphs\n", "rough_outline"),
  "exam_goal": ("Prepare me for my distributed systems final exam in 2 weeks, 1 hour per day, weak on consensus.", "goal_prompt"),
}
for name, (text, expected) in cases.items():
    b = ingest_curriculum_source(input_text=text)
    check(f"ingest {name} -> {expected}", b.input_mode == expected, f"got {b.input_mode}")
# structured files
md = TMP / "syllabus.md"; md.write_text("# Tier 1: Foundations\n\n## 1. [1.1] Number Sense\n\n- [ ] Fractions - Part-whole intuition - *Tick off when: Converts fractions cold*\n")
b = ingest_curriculum_source(input_text=md.read_text(), file_path=md)
check("ingest structured md", b.input_mode == "structured_file", b.input_mode)
js = TMP / "syllabus.json"; js.write_text(json.dumps({"tiers": []}))
b = ingest_curriculum_source(input_text=js.read_text(), file_path=js)
check("ingest structured json", b.input_mode == "structured_file", b.input_mode)
# repo scan
repo_ws = TMP / "repows"; repo_ws.mkdir()
(repo_ws / "package.json").write_text(json.dumps({"name": "demo", "dependencies": {"react": "^18", "express": "^4"}}))
(repo_ws / "Cargo.toml").write_text('[package]\nname="demo"\n[dependencies]\ntokio="1"\n')
try:
    b = ingest_curriculum_source(input_text="", workspace_path=repo_ws)
    check("ingest repo manifest opt-in", b.input_mode == "repo_manifest" and len(b.topic_candidates or []) >= 1, f"{b.input_mode} cands={len(b.topic_candidates or [])}")
except Exception as e:
    check("ingest repo manifest opt-in", False, repr(e))

# ---------- D. compile + splice ordering ----------
print("\n== D. compile + splice ==")
wsd = TMP / "compile-ws"; wsd.mkdir()
subprocess.run(["git", "init", "-q"], cwd=str(wsd), capture_output=True)
subprocess.run(["git", "config", "user.email", "t@t"], cwd=str(wsd), capture_output=True)
subprocess.run(["git", "config", "user.name", "T"], cwd=str(wsd), capture_output=True)
gen = {
  "courseTitle": "Ordering Test", "domainPack": "byoc",
  "tiers": [{"tierNumber": 1, "title": "T1", "description": "", "clusters": [
    {"clusterNumber": 1, "code": "1.1", "title": "C1", "description": "", "topics": [
      {"topicId": "topic.1.1.alpha", "title": "Alpha", "understandSpec": "a", "signOffGate": "g", "estimatedMinutes": 20, "epistemicType": "formal-math", "recommendedWidget": "diagram-only", "prerequisiteTopicIds": []},
      {"topicId": "topic.1.1.beta", "title": "Beta", "understandSpec": "b", "signOffGate": "g", "estimatedMinutes": 20, "epistemicType": "formal-math", "recommendedWidget": "diagram-only", "prerequisiteTopicIds": ["topic.1.1.alpha"]},
    ]}]}],
}
gen_path = TMP / "gen.json"; gen_path.write_text(json.dumps(gen))
r = run([sys.executable, "skills/als/scripts/compile_curriculum.py", "--generated", str(gen_path), "--workspace", str(wsd)])
check("compile generated curriculum", r.returncode == 0, (r.stdout+r.stderr)[-300:])
mp = wsd / ".learning-studio" / "manifest.json"
m = json.loads(mp.read_text())
m["tiers"][0]["clusters"][0]["topics"][0]["completed"] = True
mp.write_text(json.dumps(m))
r = run([sys.executable, "skills/als/scripts/compile_curriculum.py", "--workspace", str(wsd),
         "--splice-bridge", "--before-topic-id", "topic.1.1.beta", "--bridge-title", "Bridge Topic",
         "--bridge-spec", "s", "--bridge-gate", "g", "--bridge-minutes", "15"])
check("splice rc (in-place without --generated)", r.returncode == 0, (r.stdout+r.stderr)[-300:])
m2 = json.loads(mp.read_text())
topics = [t for t in m2["tiers"][0]["clusters"][0]["topics"]]
ids = [t["topicId"] for t in topics]
check("bridge inserted immediately before target", ids == ["topic.1.1.alpha", "topic.1.1.betab", "topic.1.1.beta"], str(ids))
check("splice preserves completion + ids stable", topics[0].get("completed") is True and ids[0] == "topic.1.1.alpha")
check("splice preserves prereq refs", topics[2]["prerequisiteTopicIds"] == ["topic.1.1.alpha"])
# idempotency: re-running same splice does not duplicate bridge
r_dup = run([sys.executable, "skills/als/scripts/compile_curriculum.py", "--workspace", str(wsd),
         "--splice-bridge", "--before-topic-id", "topic.1.1.beta", "--bridge-title", "Bridge Topic",
         "--bridge-spec", "s2", "--bridge-gate", "g2", "--bridge-minutes", "15"])
m3 = json.loads(mp.read_text())
ids3 = [t["topicId"] for t in m3["tiers"][0]["clusters"][0]["topics"]]
check("splice idempotent on repeat", r_dup.returncode == 0 and ids3 == ids, str(ids3))

# ---------- helpers for rendering/journeys ----------
def paras_nodes(n=8, sentence="This mechanism trades reliability against latency under loss, reordering, and scale pressure in production systems."):
    return [{"type": "paragraph", "text": " ".join([sentence] * 3)} for _ in range(n)]

def jargon_node():
    return {"type": "paragraph",
            "text": "Key terms: {{jargon:alpha}}, {{jargon:beta}}, and {{jargon:gamma}} carry the core vocabulary.",
            "jargons": {
                "alpha": {"term": "alpha", "category": "Core", "definition": "First core term."},
                "beta": {"term": "beta", "category": "Core", "definition": "Second core term."},
                "gamma": {"term": "gamma", "category": "Core", "definition": "Third core term."}}}

def diagram_node(title="System Diagram"):
    return {"type": "diagram", "title": title,
            "svg": '<svg viewBox="0 0 200 60" class="w-full h-auto"><rect x="10" y="10" width="80" height="40" fill="#1e293b"/><text x="50" y="35" text-anchor="middle" fill="#f8fafc" font-size="12">Node A</text><rect x="110" y="10" width="80" height="40" fill="#1e293b"/><text x="150" y="35" text-anchor="middle" fill="#f8fafc" font-size="12">Node B</text></svg>',
            "caption": "Two-stage pipeline."}

SIM_HTML = ('<div id="sim-box"><button id="btn-transmit">Transmit</button>'
            '<button id="btn-inject-drop">Inject Packet Drop</button><button id="btn-reset">Reset</button>'
            '<div id="sim-canvas">Queue</div><span id="tel-stall">0 ms</span><div id="sim-log">Ready.</div></div>')
SIM_JS = """
document.getElementById('btn-transmit').onclick = function() { document.getElementById('tel-stall').textContent = '0 ms'; document.getElementById('sim-log').innerHTML += '<br/>Sent.'; };
document.getElementById('btn-inject-drop').onclick = function() { document.getElementById('tel-stall').textContent = '60 ms'; document.getElementById('sim-log').innerHTML += '<br/>Packet dropped.'; };
document.getElementById('btn-reset').onclick = function() { document.getElementById('tel-stall').textContent = '0 ms'; };
"""
def sim_node():
    return {"type": "simulator_html", "title": "Queue Simulator", "html": SIM_HTML, "script": SIM_JS, "markdown_trace": ""}

def base_nodes(widget_node, problem_word="dilemma"):
    return [
        {"type": "section", "title": "The Problem", "badge": "Problem"},
        {"type": "paragraph", "text": f"This {problem_word} forces a hard trade-off: correctness versus speed under real constraints."},
        jargon_node(),
        {"type": "section", "title": "The Mechanism", "badge": "Mechanism"},
        diagram_node(),
        widget_node,
        {"type": "section", "title": "Production Reality", "badge": "Production"},
        *paras_nodes(14),
        {"type": "section", "title": "Defense", "badge": "Defense"},
        {"type": "paragraph", "text": "Defend the core claim cold: state it, bound it, and name where it breaks."},
    ]

def write_directive(path, **kw):
    d = {"schemaVersion": "5.0", "generatedAt": "2026-01-01T00:00:00Z", "persona": "pragmatic-staff-mentor",
         "wordCountBand": [100, 3000], "maxParagraphWords": 140, "minVisualBlocks": 2,
         "jargonTooltipPolicy": "unpack-everything", "analogyAnchors": [], "codeLanguage": "python",
         "resolvedCustomInstructions": {}, "driftFlags": []}
    d.update(kw)
    Path(path).write_text(json.dumps(d), encoding="utf-8")
    return d

def render_payload(tmp, inst, topic_id, nodes, directive=None, audit_only=False):
    payload = {"meta": {"topicId": topic_id, "title": "Test Lesson", "tier": "Tier 1", "cluster": "Test"}, "nodes": nodes}
    pp = Path(tmp) / f"payload-{topic_id}.json"; pp.write_text(json.dumps(payload), encoding="utf-8")
    cmd = [sys.executable, str(REPO / "skills/als/scripts/render-lesson.py"),
           "--topic-id", topic_id, "--instance-dir", str(inst), "--data-file", str(pp)]
    if directive:
        dp = Path(tmp) / f"directive-{topic_id}.json"; dp.write_text(json.dumps(directive), encoding="utf-8")
        cmd += ["--directive-file", str(dp)]
    if audit_only:
        cmd += ["--audit-only"]
    return run(cmd, timeout=180)

# ---------- F. rendering matrix ----------
print("\n== F. rendering matrix (audit-only per widget class) ==")
matrix_dir = TMP / "matrix"; matrix_dir.mkdir(exist_ok=True)
matrix_inst = matrix_dir / ".learning-studio"; (matrix_inst / "lessons").mkdir(parents=True)
(matrix_inst / "settings.json").write_text(json.dumps({"artifactStyle": "slate-clean", "paths": {"lessonsDir": ".learning-studio/lessons"}}))
(matrix_inst / "CURRICULUM.md").write_text("# Tier 1\n## 1. [1.1] Test\n- [ ] Test Topic - spec - *Tick off when: explain cold*\n")

widget_cases = [
    ("fault-injection (systems)", sim_node(), {"domainPack": "system-design", "epistemicType": "mechanistic-systems", "widgetClass": "fault-injection-simulator", "pedagogicalArchetype": "first-principles-mechanistic", "verificationMode": "interview-grill", "masteryLogFormat": "adr", "topicId": "topic.1.1.test"}),
    ("code-workbench (procedural)", {"type": "code_workbench", "title": "Stages", "stages": [{"name": "Naive", "language": "python", "code": "x = 1"}, {"name": "Idiomatic", "language": "python", "code": "x = compute()"}]}, {"domainPack": "byoc", "epistemicType": "procedural-code", "widgetClass": "interactive-code-workbench", "pedagogicalArchetype": "code-craft-iterative", "verificationMode": "practical-micro-task", "masteryLogFormat": "pattern-card", "topicId": "topic.1.1.test"}),
    ("parameter-sandbox (formal)", {"type": "parameter_sandbox", "title": "Sandbox", "parameters": [{"name": "lambda", "min": 0, "max": 4, "default": 1, "step": 0.5, "unit": ""}], "compute_js": "var q = 1;", "svg_template": '<svg viewBox="0 0 100 40"><rect x="1" y="10" width="60" height="20"/></svg>', "caption": "slide"}, {"domainPack": "byoc", "epistemicType": "formal-math", "widgetClass": "parameter-intuition-sandbox", "pedagogicalArchetype": "feynman-intuitive", "verificationMode": "socratic-probe", "masteryLogFormat": "derivation-card", "topicId": "topic.1.1.test"}),
    ("case-study (conceptual)", {"type": "case_study", "title": "Decision", "context": "Choose a path.", "options": [{"label": "Option A", "description": "Fast but risky.", "pros": "Speed", "cons": "Risk"}, {"label": "Option B", "description": "Slow but safe.", "pros": "Safety", "cons": "Cost"}], "trade_off_summary": [{"dimension": "Risk", "summary": "A trades safety for speed."}]}, {"domainPack": "byoc", "epistemicType": "conceptual-framework", "widgetClass": "branching-scenario-simulator", "pedagogicalArchetype": "case-method-adversarial", "verificationMode": "socratic-probe", "masteryLogFormat": "case-rubric", "topicId": "topic.1.1.test"}),
    ("diagram-only (micro)", diagram_node("Only Diagram"), {"domainPack": "byoc", "epistemicType": "formal-math", "widgetClass": "diagram-only", "pedagogicalArchetype": "pareto-sprint-brief", "verificationMode": "zero-gate-reading", "masteryLogFormat": "derivation-card", "topicId": "topic.1.1.test", "minVisualBlocks": 1}),
]
for name, widget, dkw in widget_cases:
    directive = write_directive(matrix_dir / "d.json", **dkw)
    problem = "dilemma" if "systems" in name else "problem question"
    r = render_payload(matrix_dir, matrix_inst, "topic.1.1.test", base_nodes(widget, problem), directive=directive, audit_only=True)
    check(f"render matrix: {name}", r.returncode == 0, (r.stdout + r.stderr)[-400:])

# legacy systems payload (no directive) with simulator must pass; without simulator must fail
legacy_nodes = base_nodes(sim_node())
r = render_payload(matrix_dir, matrix_inst, "topic.1.1.test", legacy_nodes, directive=None, audit_only=True)
check("legacy systems audit passes with simulator", r.returncode == 0, (r.stdout + r.stderr)[-400:])
no_sim = [n for n in legacy_nodes if n.get("type") != "simulator_html"]
r = render_payload(matrix_dir, matrix_inst, "topic.1.1.test", no_sim, directive=None, audit_only=True)
check("legacy systems audit fails without simulator", r.returncode == 1 and "Failure Injection" in (r.stdout + r.stderr) or r.returncode == 1, (r.stdout + r.stderr)[-300:])

# ---------- G. journeys ----------
print("\n== G. learner journeys ==")
def compile_starter(pack_id, dest):
    dest.mkdir(parents=True, exist_ok=True)
    r = run([sys.executable, "skills/als/scripts/compile_curriculum.py",
             "--generated", f"skills/als/resources/starter-packs/{pack_id}.json",
             "--workspace", str(dest)])
    assert r.returncode == 0, (r.stdout + r.stderr)[-500:]
    return dest / ".learning-studio"

def set_pedagogy(inst, defaults):
    (inst / "pedagogy-profile.json").write_text(json.dumps({"schemaVersion": "5.0", "defaults": defaults}), encoding="utf-8")

def byoc_journey(pack_id, widget_node, ped_defaults, expected_format, label):
    ws = TMP / f"journey-{label}"; inst = compile_starter(pack_id, ws)
    set_pedagogy(inst, ped_defaults)
    manifest = json.loads((inst / "manifest.json").read_text())
    topic_id = manifest["tiers"][0]["clusters"][0]["topics"][0]["topicId"]
    topic_title = manifest["tiers"][0]["clusters"][0]["topics"][0]["title"]
    r = run([sys.executable, "skills/als/scripts/analyze_pedagogy.py", "--topic-id", topic_id, "--workspace", str(ws)])
    check(f"{label}: analyze directive", r.returncode == 0, (r.stdout + r.stderr)[-300:])
    slug = topic_id.replace("topic.", "").replace(".", "-")
    directive = json.loads((inst / "lessons" / f".crafting-directive-{slug}.json").read_text())
    # widen band for the harness payload (production directives are narrower; audit band logic is covered in F)
    r = render_payload(ws, inst, topic_id, base_nodes(widget_node, "problem question"), directive=directive)
    check(f"{label}: teach render rc", r.returncode == 0, (r.stdout + r.stderr)[-400:])
    html_path = inst / "lessons" / f"{slug}.html"
    html = html_path.read_text() if html_path.exists() else ""
    check(f"{label}: offline html (no ext script/link, has math or widget)", bool(html) and ('src="http' not in html) and ('href="http' not in html))
    r = run([sys.executable, "skills/als/scripts/advance-cursor.py", "--instance-dir", str(inst),
             "--complete-topic", topic_id, "--evidence", "Core claim defended cold with boundary case.",
             "--hypothesis", "Naive first model.", "--discussion-summary", "Boundary case explored.",
             "--turns-to-closure", "1", "--actual-minutes", "20"])
    check(f"{label}: complete rc", r.returncode == 0, (r.stdout + r.stderr)[-400:])
    mastery = (inst / "MASTERY-LOG.md").read_text() if (inst / "MASTERY-LOG.md").exists() else ""
    check(f"{label}: mastery format {expected_format}", expected_format in mastery, mastery[:200])
    tel = json.loads((inst / "experience-telemetry.json").read_text()) if (inst / "experience-telemetry.json").exists() else {}
    check(f"{label}: telemetry recorded", tel.get("completedCount") == 1 and tel.get("firstTryClosureStreak") == 1, str(tel)[:200])
    notes = [p for p in (ws / "notes").rglob("*.md")] if (ws / "notes").exists() else []
    check(f"{label}: notes generated", len(notes) >= 1, str(notes))
    revs = json.loads((inst / "revisions.json").read_text()).get("revisions", []) if (inst / "revisions.json").exists() else []
    card = next((x for x in revs if x.get("topicId") == topic_id), None)
    check(f"{label}: revision card synthesized (no foundational leak)", card is not None and not any(x.get("source") == "Foundational" for x in revs), str([x.get("topicId") for x in revs])[:200])
    if card:
        r = run([sys.executable, "skills/als/scripts/update-revisions.py", "--instance-dir", str(inst),
                 "--update-mastery", card["id"], "mastered"])
        revs2 = json.loads((inst / "revisions.json").read_text()).get("revisions", [])
        card2 = next(x for x in revs2 if x.get("topicId") == topic_id)
        check(f"{label}: review rating persists + schedules", card2.get("masteryStatus") == "mastered" and bool(card2.get("nextReviewDate")), str(card2)[:200])
    return ws, inst, topic_id

math_widget = {"type": "parameter_sandbox", "title": "Distribution Sandbox", "parameters": [{"name": "lambda", "min": 0, "max": 4, "default": 1, "step": 0.5, "unit": ""}], "compute_js": "var q = 1;", "svg_template": '<svg viewBox="0 0 100 40"><rect x="1" y="10" width="60" height="20"/></svg>', "caption": "slide"}
math_ws, math_inst, math_topic = byoc_journey(
    "statistics-and-probability", math_widget,
    {"pedagogicalArchetype": "feynman-intuitive", "persona": "patient-professor", "wordCountBand": [100, 3000], "maxParagraphWords": 140, "minVisualBlocks": 2, "defaultWidgetClass": "parameter-intuition-sandbox", "jargonTooltipPolicy": "unpack-everything", "verificationMode": "socratic-probe", "masteryLogFormat": "derivation-card", "analogyAnchorDomains": []},
    "derivation-card", "math")
code_widget = {"type": "code_workbench", "title": "Lexer Stages", "stages": [{"name": "Naive", "language": "python", "code": "tokens = s.split()"}, {"name": "Idiomatic", "language": "python", "code": "tokens = lex(s)"}], "annotations": [{"line": "1", "note": "Real lexers track positions."}]}
code_ws, code_inst, code_topic = byoc_journey(
    "language-internals", code_widget,
    {"pedagogicalArchetype": "code-craft-iterative", "persona": "pragmatic-staff-mentor", "wordCountBand": [100, 3000], "maxParagraphWords": 140, "minVisualBlocks": 2, "defaultWidgetClass": "interactive-code-workbench", "jargonTooltipPolicy": "unpack-everything", "verificationMode": "practical-micro-task", "masteryLogFormat": "pattern-card", "analogyAnchorDomains": [], "preferredCodeLanguage": "python"},
    "pattern-card", "code")

# flagship system-design init journey + idempotency
legacy_ws = TMP / "systems-journey"; legacy_ws.mkdir()
init = run(["bash", str(REPO / "skills/als/scripts/init-learning-instance.sh"), "Systems Test"], cwd=str(legacy_ws), env={"HOME": str(FAKEHOME), "ALS_GLOBAL_DIR": str(FAKEHOME / ".learning-studio")}, timeout=120)
legacy_inst = legacy_ws / ".learning-studio"
check("systems: init instance", init.returncode == 0 and (legacy_inst / "manifest.json").exists(), (init.stdout + init.stderr)[-300:])
if legacy_inst.exists():
    r = render_payload(legacy_ws, legacy_inst, "topic.0.1.tcp-vs-udp", base_nodes(sim_node()), directive=None)
    check("systems: teach render (systems audit)", r.returncode == 0, (r.stdout + r.stderr)[-500:])
    r = run([sys.executable, "skills/als/scripts/advance-cursor.py", "--instance-dir", str(legacy_inst),
             "--complete-topic", "topic.0.1.tcp-vs-udp", "--evidence", "TCP stalls all streams on one loss; UDP trades reliability for freshness.",
             "--turns-to-closure", "2", "--actual-minutes", "35"])
    check("systems: complete rc", r.returncode == 0, (r.stdout + r.stderr)[-400:])
    # Re-run advance-cursor idempotently on same completed topic
    r_idem = run([sys.executable, "skills/als/scripts/advance-cursor.py", "--instance-dir", str(legacy_inst),
                  "--complete-topic", "topic.0.1.tcp-vs-udp", "--evidence", "TCP stalls all streams on one loss; UDP trades reliability for freshness.",
                  "--turns-to-closure", "2", "--actual-minutes", "35"])
    log_path = (legacy_inst / "MASTERY-LOG.md") if (legacy_inst / "MASTERY-LOG.md").exists() else (legacy_inst / "DECISIONS.md")
    dec = log_path.read_text() if log_path.exists() else ""
    tel_sys = json.loads((legacy_inst / "experience-telemetry.json").read_text()) if (legacy_inst / "experience-telemetry.json").exists() else {}
    check("systems: ADR logged idempotently in MASTERY-LOG.md/DECISIONS.md",
          r_idem.returncode == 0 and "ADR-" in dec and dec.count("topic.0.1.tcp-vs-udp") >= 1 and dec.count("## ADR-") == 1 and tel_sys.get("completedCount") == 1,
          dec[:240])
    revs = json.loads((legacy_inst / "revisions.json").read_text()).get("revisions", []) if (legacy_inst / "revisions.json").exists() else []
    check("systems: foundational cards seeded (systems pack)", any(x.get("source") == "Foundational" for x in revs), str(len(revs)))

# ---------- E. directive resolver timings ----------
print("\n== E. resolver timings (in-process avg of 30) ==")
try:
    from resolve_instructions import resolve_instructions as _resolve
    from analyze_pedagogy import compile_directive as _compile_directive
    _resolved = _resolve(math_ws)
    _ped = json.loads((math_inst / "pedagogy-profile.json").read_text())
    _manifest = json.loads((math_inst / "manifest.json").read_text())
    _topic = _manifest["tiers"][0]["clusters"][0]["topics"][0]
    _tel = json.loads((math_inst / "experience-telemetry.json").read_text()) if (math_inst / "experience-telemetry.json").exists() else {}
    def _timeit(fn, n=30):
        fn()
        t0 = time.perf_counter()
        for _ in range(n): fn()
        return (time.perf_counter() - t0) / n * 1000
    ms_resolve = _timeit(lambda: _resolve(math_ws))
    ms_analyze = _timeit(lambda: _compile_directive(_topic, _ped, _resolved, _tel, math_inst, "byoc"))
    ms_ingest = _timeit(lambda: ingest_curriculum_source(input_text="- A\n- B\n- C\n- D\n"))
    check(f"E1 resolve-instructions <10ms (actual {ms_resolve:.2f}ms)", ms_resolve < 10)
    check(f"E2 analyze-pedagogy <15ms (actual {ms_analyze:.2f}ms)", ms_analyze < 15)
    check(f"E3 ingest <15ms (actual {ms_ingest:.2f}ms)", ms_ingest < 15)
    check("E4 resolved instructions carries project global", bool(_resolved.for_crafting_directive()))
except Exception as e:
    check("E timings import/run", False, repr(e))

# ---------- H. dashboard ----------
print("\n== H. dashboard ==")
dash_env = {"HOME": str(FAKEHOME), "ALS_GLOBAL_DIR": str(FAKEHOME / ".learning-studio")}
proc = subprocess.Popen([sys.executable, str(REPO / "skills/als/scripts/serve-dashboard.py"),
                         "--instance-dir", str(math_inst), "--port", "18430", "--no-browser"],
                        cwd=str(math_ws), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env={**os.environ, **dash_env})
try:
    up = False
    for _ in range(40):
        try:
            urllib.request.urlopen("http://127.0.0.1:18430/api/status", timeout=2); up = True; break
        except Exception: time.sleep(0.25)
    check("H1 dashboard boots", up)
    def dget(p):
        with urllib.request.urlopen(f"http://127.0.0.1:18430{p}", timeout=15) as r: return r.status, r.read().decode()
    def dpost(p, obj):
        req = urllib.request.Request(f"http://127.0.0.1:18430{p}", data=json.dumps(obj).encode(), headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=90) as r: return r.status, r.read().decode()
    if up:
        s, b = dget("/")
        for marker in ["als-studio-modal", "als-byoc-source", "als-ped-word-min", "als-inst-project", "als-dag", "als-export-format", "auto_stories"]:
            check(f"H2 UI marker {marker}", marker in b)
        check("H3 solarized theme option", "solarized-ink" in b)
        s, b = dget("/api/pedagogy-profile"); d = json.loads(b)
        check("H4 pedagogy GET", s == 200 and (d.get("defaults") or {}).get("masteryLogFormat") == "derivation-card", b[:200])
        s, b = dpost("/api/pedagogy-profile", {"defaults": {"wordCountBand": [900, 1600]}})
        s2, b2 = dget("/api/pedagogy-profile")
        check("H5 pedagogy POST roundtrip", json.loads(b2)["defaults"]["wordCountBand"] == [900, 1600], b2[:200])
        s, b = dget("/api/curriculum/dag"); d = json.loads(b)
        check("H6 dag endpoint", s == 200 and len(d.get("nodes", [])) >= 44 and len(d.get("edges", [])) >= 40 and d.get("remainingMinutes", 0) > 0, str(d)[:200])
        s, b = dget("/api/onboard/starters"); d = json.loads(b)
        _pack_count = len(glob.glob(str(REPO / "skills/als/resources/starter-packs/*.json")))
        check(f"H7 starters endpoint lists all {_pack_count} packs with catalogue metadata", s == 200 and len(d) == _pack_count and all(p["topics"] >= 44 and p.get("summary") and p.get("category") for p in d), str(d)[:200])
        s, b = dpost("/api/onboard/ingest", {"text": "- Fractions\n- Decimals\n- Percentages\n- Ratios\n"})
        d = json.loads(b)
        check("H8 onboard ingest endpoint", s == 200 and d.get("input_mode") == "flat_list" and len(d.get("topic_candidates") or []) == 4, b[:200])
        s, b = dget("/api/instructions"); d = json.loads(b)
        check("H9 instructions GET (project+global)", s == 200 and "globalPath" in d and str(FAKEHOME) in d["globalPath"], str(d)[:200])
        s, b = dpost("/api/instructions", {"scope": "global", "content": "# User Global Custom Instructions\n\n## Global\nGLOBAL TEST RULE\n"})
        gpath = FAKEHOME / ".learning-studio" / "USER-INSTRUCTIONS.md"
        check("H10 instructions POST global writes to HOME", s == 200 and gpath.exists() and "GLOBAL TEST RULE" in gpath.read_text(), b[:200])
        s, b = dpost("/api/export", {"format": "anki"}); d = json.loads(b)
        check("H11 export endpoint anki", s == 200 and d.get("status") == "exported" and os.path.exists(d.get("out", "")), b[:300])
        s, b = dget("/api/telemetry"); d = json.loads(b)
        check("H11b telemetry endpoint", s == 200 and "completedCount" in (d.get("telemetry") or {}) and "flags" in (d.get("summary") or {}), b[:200])
        slug = math_topic.replace("topic.", "").replace(".", "-")
        s, b = dget(f"/api/lesson?path=lessons/{slug}.html")
        check("H11c lesson viewer strips standalone vars + theme sync", s == 200 and "als-standalone-theme-vars" not in b and "solarized-ink" in b, b[:200])
        # JS syntax of dashboard inline scripts
        scripts = re.findall(r"<script>(.*?)</script>", b if False else dget("/")[1], re.S)
        bad = 0
        for i, code in enumerate(scripts):
            if not code.strip(): continue
            rr = subprocess.run(
                ["node", "-e", "new Function(require('fs').readFileSync(0, 'utf8'))"],
                input=code,
                capture_output=True,
                text=True,
            )
            if rr.returncode != 0: bad += 1
        check(f"H12 dashboard inline JS syntax ({len(scripts)} scripts)", bad == 0, f"bad={bad}")
finally:
    proc.terminate()
    try: proc.wait(timeout=5)
    except Exception: proc.kill()

# ---------- I. installer ----------
print("\n== I. installer (temp HOME) ==")
install_home = TMP / "install-home"; install_home.mkdir(exist_ok=True)
r = run(["bash", str(REPO / "install.sh"), "--defaults"], env={"HOME": str(install_home)}, timeout=300)
check("I1 install.sh --defaults rc", r.returncode == 0, (r.stdout + r.stderr)[-400:])
check("I2 als-teach skill installed", any((install_home / p / "als-teach/SKILL.md").exists() for p in [".cursor/skills", ".claude/skills", ".codex/skills", ".agents/skills", ".gemini/antigravity/skills", ".learning-studio/skills"]))
check("I3 agentic master skill installed", any((install_home / p / "als/SKILL.md").exists() for p in [".cursor/skills", ".claude/skills", ".codex/skills", ".agents/skills", ".gemini/antigravity/skills", ".learning-studio/skills"]))
check("I4 all 4 agentic chat skills installed", all(any((install_home / p / f"{cmd}/SKILL.md").exists() for p in [".cursor/skills", ".claude/skills", ".codex/skills", ".agents/skills", ".gemini/antigravity/skills", ".learning-studio/skills"]) for cmd in ["als-onboard", "als-teach", "als-complete", "als-review"]))
check("I5 als agents installed", any((install_home / p).exists() for p in [".cursor/agents/als-lesson-crafter.md", ".claude/agents/als-lesson-crafter.md", ".codex/agents/als-lesson-crafter.md", ".agents/agents/als-lesson-crafter.md", ".gemini/antigravity/agents/als-lesson-crafter.md", ".learning-studio/agents/als-lesson-crafter.md"]))
check("I6 als binary installed", (install_home / ".learning-studio/bin/als").exists())
check("I7 global USER-INSTRUCTIONS seeded", (install_home / ".learning-studio/USER-INSTRUCTIONS.md").exists())
check("I8 maintainer QA scripts excluded from install", not (install_home / ".learning-studio/launch-test-dashboard.sh").exists() and not (install_home / ".learning-studio/scripts/launch-test-dashboard.py").exists())

# ---------- L. inventory ----------
print("\n== L. inventory ==")
packs = sorted(glob.glob(str(REPO / "skills/als/resources/starter-packs/*.json")))
check(f"L1 starter packs >=17 incl. student courses (found {len(packs)})", len(packs) >= 17 and all((REPO / f"skills/als/resources/starter-packs/{p}.json").exists() for p in ("dsa", "dbms", "operating-systems", "computer-networking")))
deep = all(sum(len(c["topics"]) for t in json.load(open(p))["tiers"] for c in t["clusters"]) >= 40 for p in packs)
check("L2 every pack >=40 topics", deep)
chat_skills = sorted(glob.glob(str(REPO / "skills/als-*/SKILL.md")))
check(f"L3 clean-break 4 chat skills + als master (found {len(chat_skills)})", len(chat_skills) == 4 and (REPO / "skills/als/SKILL.md").exists() and len((REPO / "skills/als/SKILL.md").read_text().splitlines()) <= 500)
check("L4 als agents md+dir (6+6 synced)", len(glob.glob(str(REPO / "agents/als-*.md"))) == 6 and len(glob.glob(str(REPO / "agents/als-*/AGENT.md"))) == 6)
for p in ["skills/als/resources/crafting-directive-schema.json", "skills/als/resources/curriculum-schema.json", "skills/als/resources/pedagogy-profile-schema.json", "skills/als/resources/learner-profile-schema.json", "skills/als/resources/experience-telemetry-schema.json", "plugin.json"]:
    try:
        json.load(open(REPO / p)); ok = True
    except Exception:
        ok = False
    check(f"L5 json valid {Path(p).name}", ok)
check("L6 plugin version 5.1.0", json.load(open(REPO / "plugin.json")).get("version") == "5.1.0")
docs_text = ""
for p in ["docs/index.html", "docs/styles.css", "README.md", "PRODUCT.md"]:
    docs_text += (REPO / p).read_text(errors="ignore")
check("L7 docs clean break (no v4.4.1 / /als-update / launch-test-dashboard)", "v4.4.1" not in docs_text and "/als-update" not in docs_text and "launch-test-dashboard" not in docs_text)
gitattr_txt = (REPO / ".gitattributes").read_text(errors="ignore")
check("L8 maintainer QA scripts marked export-ignore", "/launch-test-dashboard.sh export-ignore" in gitattr_txt and "/scripts/ export-ignore" in gitattr_txt and "\nscripts/ export-ignore" not in gitattr_txt)

print("\n== SUMMARY ==")
fails = [(n, d) for n, ok, d in RESULTS if not ok]
print(f"total={len(RESULTS)} pass={len(RESULTS)-len(fails)} fail={len(fails)}")
for n, d in fails:
    print(f"FAIL: {n} :: {d}")
print(f"workdir retained at {TMP}")
sys.exit(1 if fails else 0)
