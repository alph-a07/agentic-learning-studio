#!/usr/bin/env python3
"""
scripts/launch-test-dashboard.py
MAINTAINER-ONLY QA COMMAND (NOT INCLUDED IN RELEASE).
Excluded via .gitattributes (export-ignore) and skipped by install/update scripts.

Builds an isolated multi-project QA sandbox under .dev-sandbox/visual-qa/
(with its own ALS_GLOBAL_DIR so your real ~/.learning-studio is untouched),
compiles real curricula, generates real crafting directives, crafts and compiles
real offline HTML lessons across diverse domains, widget types, and light/dark
themes, records mastery logs + study notes + highlights + SM-2 revisions,
and launches serve-dashboard.py for rapid post-change visual validation.
"""

import argparse
import datetime
import json
import os
import shutil
import subprocess
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(line_buffering=True)
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(line_buffering=True)

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ALS_SCRIPTS = os.path.join(REPO_ROOT, "skills", "als", "scripts")
STARTER_PACKS = os.path.join(REPO_ROOT, "skills", "als", "resources", "starter-packs")
DEFAULT_SANDBOX = os.path.join(REPO_ROOT, ".dev-sandbox", "visual-qa")
QA_PROJECTS = (
    ("distributed-systems-qa", "Distributed Systems Core (QA)", "system-design"),
    ("language-internals-qa", "Language & Runtime Internals (QA)", "language-internals"),
    ("ml-foundations-qa", "ML Foundations & Loss Geometry (QA)", "machine-learning-foundations"),
    ("product-strategy-qa", "Product Discovery & Strategy (QA)", "product-strategy"),
)

if ALS_SCRIPTS not in sys.path:
    sys.path.insert(0, ALS_SCRIPTS)

from lesson_builder import LessonBuilder  # noqa: E402


def _run(cmd, env, check=True):
    res = subprocess.run(cmd, env=env, capture_output=True, text=True)
    if check and res.returncode != 0:
        raise RuntimeError(
            f"Command failed ({res.returncode}): {' '.join(cmd)}\nSTDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}"
        )
    return res


def _write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def _manifest_topic_count(manifest_path):
    try:
        with open(manifest_path, "r", encoding="utf-8") as f:
            manifest = json.load(f)
    except (OSError, ValueError):
        return 0

    if not isinstance(manifest, dict):
        return 0

    clusters = []
    tiers = manifest.get("tiers")
    if isinstance(tiers, list) and tiers:
        for tier in tiers:
            if isinstance(tier, dict):
                clusters.extend(tier.get("clusters", []) or [])
    else:
        curriculum = manifest.get("curriculum") or {}
        if isinstance(curriculum, dict):
            clusters = curriculum.get("clusters", []) or []
    topic_count = 0
    for cluster in clusters:
        topics = cluster.get("topics") if isinstance(cluster, dict) else None
        if isinstance(topics, list):
            topic_count += len(topics)
    return topic_count


def _qa_projects_ready(projects_dir):
    return all(
        _manifest_topic_count(
            os.path.join(projects_dir, project_id, ".learning-studio", "manifest.json")
        ) > 1
        for project_id, _, _ in QA_PROJECTS
    )


def _compile_real_lesson(env, ws_root, ws_dir, topic_id, slug, builder, theme_style, note_payload=None, highlights=None, complete_evidence=None):
    lessons_dir = os.path.join(ws_dir, "lessons")
    os.makedirs(lessons_dir, exist_ok=True)
    payload_path = os.path.join(lessons_dir, f".generated-{slug}.json")
    builder.save(payload_path, force=True)

    # 1. Generate crafting directive via 0-token analyze_pedagogy.py
    _run([
        sys.executable,
        os.path.join(ALS_SCRIPTS, "analyze_pedagogy.py"),
        "--topic-id", topic_id,
        "--workspace", ws_root,
    ], env)
    t_slug = topic_id.replace("topic.", "").replace(".", "-")
    cand_directives = [
        os.path.join(lessons_dir, f".crafting-directive-{t_slug}.json"),
        os.path.join(ws_dir, f".crafting-directive-{t_slug}.json"),
        os.path.join(ws_dir, f".crafting-directive-{slug}.json"),
    ]
    use_directive = next((p for p in cand_directives if os.path.isfile(p)), None)

    # 2. Hard audit pre-flight (--audit-only) + compile offline HTML via render-lesson.py
    audit_cmd = [
        sys.executable,
        os.path.join(ALS_SCRIPTS, "render-lesson.py"),
        "--topic-id", topic_id,
        "--instance-dir", ws_dir,
        "--style", theme_style,
        "--data-file", payload_path,
        "--output-dir", lessons_dir,
        "--audit-only",
    ]
    if use_directive:
        audit_cmd.extend(["--directive-file", use_directive])
    _run(audit_cmd, env)

    render_cmd = [c for c in audit_cmd if c != "--audit-only"]
    _run(render_cmd, env)

    html_files = [f for f in os.listdir(lessons_dir) if f.endswith(".html") and (slug in f or t_slug in f)]
    html_rel = f"lessons/{sorted(html_files)[0]}" if html_files else f"lessons/{slug}.html"

    # Link lessonArtifact inside manifest when present
    manifest_path = os.path.join(ws_dir, "manifest.json")
    if os.path.isfile(manifest_path):
        mdata = json.load(open(manifest_path, "r", encoding="utf-8"))
        for tier in mdata.get("tiers", []) or []:
            for c in tier.get("clusters", []) or []:
                for t in c.get("topics", []) or []:
                    if (t.get("topicId") or t.get("id")) == topic_id:
                        t["lessonArtifact"] = html_rel
        for c in (mdata.get("curriculum") or {}).get("clusters", []) or []:
            for t in c.get("topics", []) or []:
                if (t.get("topicId") or t.get("id")) == topic_id:
                    t["lessonArtifact"] = html_rel
        _write_json(manifest_path, mdata)

    # Optional saved highlights
    if highlights:
        hl_file = os.path.join(ws_dir, "highlights", f"lessons--{os.path.splitext(os.path.basename(html_rel))[0]}.html.json")
        _write_json(hl_file, highlights)

    # Optional completion + real study note + mastery log + telemetry
    if complete_evidence:
        note_json_path = None
        if note_payload:
            note_json_path = os.path.join(ws_dir, f".generated-note-{slug}.json")
            _write_json(note_json_path, note_payload)

        adv_cmd = [
            sys.executable,
            os.path.join(ALS_SCRIPTS, "advance-cursor.py"),
            "--instance-dir", ws_dir,
            "--complete-topic", topic_id,
            "--evidence", complete_evidence,
            "--hypothesis", "Initial mental model tested against quantitative bounds and edge conditions.",
            "--discussion-summary", "Verified primary invariant, trade-off limits, and failure boundary behavior.",
            "--turns-to-closure", "2",
            "--actual-minutes", "24",
        ]
        if note_json_path:
            adv_cmd.extend(["--notes-data-file", note_json_path])
        _run(adv_cmd, env)

    return html_rel


def _seed_system_design_project(env, root_dir):
    ws_root = os.path.join(root_dir, "distributed-systems-qa")
    _run([
        "bash",
        os.path.join(ALS_SCRIPTS, "init-learning-instance.sh"),
        "--name", "Distributed Systems Core (QA)",
        "--id", "distributed-systems-qa",
        "--track", "interview-sprint",
        "--theme", "slate-clean",
        "--path", ws_root,
        "-y",
    ], env)
    ws_dir = os.path.join(ws_root, ".learning-studio")

    _write_json(os.path.join(ws_dir, "learner-profile.json"), {
        "$schemaVersion": "5.0",
        "immediateGoal": "interview-oral",
        "timeEnvelope": {"totalHorizon": "sprint", "sessionMinutes": 35},
        "learnerBaseline": {"familiarityLevel": "adjacent-expert", "knownAnchors": ["POSIX sockets", "WAL logging"], "explicitSkips": []},
        "learningPreferences": {"primaryModality": "visual-diagrams", "closureMode": "socratic-probe"},
    })
    _write_json(os.path.join(ws_dir, "pedagogy-profile.json"), {
        "$schemaVersion": "5.0",
        "calibrationRationale": "Visual-first systems deep dive tuned for senior oral trade-off defense.",
        "defaults": {
            "pedagogicalArchetype": "first-principles-mechanistic",
            "persona": "pragmatic-staff-mentor",
            "analogyAnchorDomains": ["POSIX sockets", "freight shipping"],
            "jargonTooltipPolicy": "unpack-everything",
            "wordCountBand": [350, 1400],
            "maxParagraphWords": 130,
            "minVisualBlocks": 2,
            "defaultWidgetClass": "fault-injection-simulator",
            "deliveryChannel": "interactive-html",
            "recommendedThemeId": "slate-clean",
            "typographyPreset": "technical-sans",
            "verificationMode": "socratic-probe",
            "masteryLogFormat": "adr",
            "notesDensity": "standard",
        },
        "epistemicOverrides": {
            "mechanistic-systems": {"defaultWidgetClass": "fault-injection-simulator", "pedagogicalArchetype": "first-principles-mechanistic"}
        },
    })

    # Lesson 1: TCP vs UDP (Ambient Animated SVG + Interactive Fault-Injection Simulator)
    b1 = LessonBuilder(
        topic_id="topic.0.1.tcp-vs-udp",
        lesson_title="TCP vs UDP: Reliability Cost & Head-of-Line Stalls",
        lesson_subtitle="Why a single missing packet freezes every independent message sharing one TCP stream",
        tier_badge="Tier 0 — Primitives",
        cluster_badge="0.1 APIs & Network Transport",
        backward_anchor="IP best-effort packet routing",
        forward_hook="HTTP/2 stream multiplexing & QUIC over UDP",
    )

    svg_wire = (
        '<svg viewBox="0 0 720 155" class="w-full max-w-full h-auto block" role="img" aria-label="TCP receive buffer stall animation">'
        '<rect x="16" y="42" width="136" height="58" rx="8" fill="#1e293b" stroke="#38bdf8" stroke-width="2"/>'
        '<text x="84" y="68" text-anchor="middle" font-size="13" font-weight="700" fill="currentColor">Sender Socket</text>'
        '<text x="84" y="86" text-anchor="middle" font-size="11" fill="#94a3b8">Bytes 1..4000</text>'
        '<line x1="152" y1="71" x2="520" y2="71" stroke="#475569" stroke-width="3" stroke-dasharray="6 4"/>'
        '<g id="qa-tcp-pkt-layer">'
        '<rect id="qa-pkt-1" x="175" y="57" width="44" height="28" rx="5" fill="#10b981"/><text id="qa-pkt-1-lbl" x="197" y="75" text-anchor="middle" font-size="11" font-weight="700" fill="#052e16">#1</text>'
        '<rect id="qa-pkt-2" x="235" y="57" width="44" height="28" rx="5" fill="#38bdf8"/><text id="qa-pkt-2-lbl" x="257" y="75" text-anchor="middle" font-size="11" font-weight="700" fill="#082f49">#2</text>'
        '<rect id="qa-pkt-3" x="295" y="57" width="44" height="28" rx="5" fill="#38bdf8"/><text id="qa-pkt-3-lbl" x="317" y="75" text-anchor="middle" font-size="11" font-weight="700" fill="#082f49">#3</text>'
        '</g>'
        '<rect x="520" y="34" width="184" height="74" rx="8" fill="#1e293b" stroke="#f59e0b" stroke-width="2"/>'
        '<text x="612" y="58" text-anchor="middle" font-size="13" font-weight="700" fill="currentColor">Kernel SO_RCVBUF</text>'
        '<text id="qa-tcp-buf-status" x="612" y="80" text-anchor="middle" font-size="11" fill="#fbbf24">Smooth Delivery</text>'
        '</svg>'
    )
    ambient_js = r"""
(function(){
  var mode = 'calm';
  var lastTs = null;
  var t = 0;
  var CYCLE_MS = 10000;
  var p1 = document.getElementById('qa-pkt-1'), l1 = document.getElementById('qa-pkt-1-lbl');
  var p2 = document.getElementById('qa-pkt-2'), l2 = document.getElementById('qa-pkt-2-lbl');
  var p3 = document.getElementById('qa-pkt-3'), l3 = document.getElementById('qa-pkt-3-lbl');
  var st = document.getElementById('qa-tcp-buf-status');
  var bCalm = document.getElementById('qa-btn-calm'), bLoss = document.getElementById('qa-btn-loss');
  function setMode(m) {
    mode = m;
    t = 0;
    if (bCalm) bCalm.classList.toggle('is-active', m === 'calm');
    if (bLoss) bLoss.classList.toggle('is-active', m === 'loss');
    render(0);
  }
  if (bCalm) bCalm.addEventListener('click', function(){ setMode('calm'); });
  if (bLoss) bLoss.addEventListener('click', function(){ setMode('loss'); });
  function place(rect, lbl, x, y, op, fill) {
    if (!rect || !lbl) return;
    rect.setAttribute('x', x.toFixed(1));
    rect.setAttribute('y', y.toFixed(1));
    rect.setAttribute('opacity', op);
    if (fill) rect.setAttribute('fill', fill);
    lbl.setAttribute('x', (x + 22).toFixed(1));
    lbl.setAttribute('y', (y + 18).toFixed(1));
    lbl.setAttribute('opacity', op);
  }
  function render(phase) {
    var span = 300;
    var x1 = 175 + phase * span;
    var x2 = 235 + phase * span * 0.82;
    var x3 = 295 + phase * span * 0.68;
    place(p1, l1, x1, 57, '1', '#10b981');
    if (mode === 'loss') {
      if (phase > 0.36 && phase < 0.80) {
        place(p2, l2, 235 + 0.36 * span * 0.82, 57 + (phase - 0.36) * 145, '0.45', '#ef4444');
      } else {
        place(p2, l2, x2, 57, '1', '#38bdf8');
      }
      place(p3, l3, Math.min(x3, 470), 57, '1', '#f59e0b');
      if (st) st.textContent = '#3 held waiting for #2';
    } else {
      place(p2, l2, x2, 57, '1', '#38bdf8');
      place(p3, l3, x3, 57, '1', '#38bdf8');
      if (st) st.textContent = 'Ordered read() stream';
    }
  }
  function step(now) {
    if (lastTs === null) lastTs = now;
    var dt = Math.min(100, now - lastTs);
    lastTs = now;
    t = (t + dt / CYCLE_MS) % 1;
    render(t);
    requestAnimationFrame(step);
  }
  render(0);
  requestAnimationFrame(step);
})();
"""

    b1.add_section("The Ordering Tax on the Wire", badge="Physical Dilemma", section_id="section-1") \
        .add_lead("TCP does not magically make packets reliable; it trades tail latency whenever a single frame disappears in transit.") \
        .add_paragraph(
            "Every network application faces an unavoidable physical trade-off when sending frames across shared internet routers. Because physical links drop and reorder packets under congestion, the transport layer must pick between delivering every byte in strict sequence or handing fresh frames to the app immediately. Understanding {{jargon:rtt}} and {{jargon:hol}} makes clear why voice and video calls skip byte-stream ordering.",
            jargons={
                "rtt": {"term": "Round-Trip Time (RTT)", "category": "Physics", "definition": "Time for a signal to travel from sender to receiver and its acknowledgment to return (typically 25 to 120 ms across continents)."},
                "hol": {"term": "Head-of-Line (HOL) Blocking", "category": "Transport Bottleneck", "definition": "A kernel stall where packets that already arrived wait inside the socket receive buffer because one earlier byte range has not arrived yet."},
            },
        ) \
        .add_dilemma(
            title="The Core Dilemma: Exact Byte Order vs. Bounded Frame Latency",
            lead="You are streaming live multiplayer player positions at 60 Hz over a 60 ms RTT cellular link. When packet #2 drops on a tower handoff, packets #3 through #6 already sit inside the client kernel.",
            extremes=[
                {"label": "Strict Byte Stream (TCP)", "math": "Wait >= 1 RTT (60+ ms)", "description": "Kernel holds #3..#6 inside SO_RCVBUF until #2 retransmits cleanly."},
                {"label": "Fresh Datagrams (UDP)", "math": "0 ms stall for #3..#6", "description": "App renders latest player coordinates immediately and discards outdated #2."},
            ],
            resolution_preview="Real-time telemetry decouples independent frames from byte-sequence ordering.",
        )

    b1.add_section("Kernel Socket Queues & Memory Placement", badge="What & Where", section_id="section-2") \
        .add_paragraph(
            "TCP lives inside the operating system kernel, bounded on each connection by {{jargon:rcvbuf}}. Meanwhile, {{jargon:bdp}} sets the minimum buffer size required to keep a high-bandwidth pipe full between peers.",
            jargons={
                "rcvbuf": {"term": "SO_RCVBUF Kernel Buffer", "category": "OS Stack", "definition": "Per-socket kernel memory queue holding received out-of-order bytes until missing sequence gaps close and user code calls read()."},
                "bdp": {"term": "Bandwidth-Delay Product (BDP)", "category": "Sizing Math", "definition": "Link bitrate multiplied by Round-Trip Time; equals the volume of unacknowledged data needed in flight to saturate the wire."},
            },
        ) \
        .add_formula(
            name="Minimum Window Sizing Formula",
            expression="BDP = Bandwidth × RTT",
            variables={"Bandwidth": "Bottleneck wire rate in bytes/sec", "RTT": "Round-trip propagation + queueing delay"},
            derivation=["100 Mbps = 12.5 MB/s", "12.5 MB/s × 0.08 s = 1.0 MB in flight"],
            conclusion="Socket receive windows smaller than BDP stall the sender before ACKs return.",
        ) \
        .add_diagram(
            title="Smooth Stream vs. Head-of-Line Stall Inside SO_RCVBUF",
            svg=svg_wire,
            modes=[
                {"id": "qa-btn-calm", "label": "Smooth Wire", "active": True},
                {"id": "qa-btn-loss", "label": "Packet #2 Dropped", "active": False},
            ],
            script=ambient_js,
            caption="In packet-loss mode, frame #3 reaches the receiver but remains parked inside SO_RCVBUF until #2 retransmits.",
        )

    sim_html = """
<div id="sim-canvas" class="rounded-xl border p-4 space-y-3" style="background: var(--card); border-color: var(--border);">
  <div class="flex flex-wrap items-center justify-between gap-2">
    <strong class="text-sm">Transport Stall &amp; Retransmission Simulator</strong>
    <div class="flex flex-wrap gap-2">
      <button id="btn-sim-transmit" type="button" class="px-3 py-1.5 rounded text-xs font-semibold bg-blue-600 text-white">Transmit Burst (4 Frames)</button>
      <button id="btn-sim-drop" type="button" class="px-3 py-1.5 rounded text-xs font-semibold border" style="border-color: var(--border);">Drop Frame #2: OFF</button>
      <button id="btn-sim-reset" type="button" class="px-3 py-1.5 rounded text-xs font-semibold border" style="border-color: var(--border);">Reset</button>
    </div>
  </div>
  <div class="grid grid-cols-2 gap-3 text-xs">
    <div class="p-2.5 rounded border" style="border-color: var(--border);">App Delivery Latency: <strong id="tel-rtt">30 ms</strong></div>
    <div class="p-2.5 rounded border" style="border-color: var(--border);">Stalled Frames in Buffer: <strong id="tel-stalled">0</strong></div>
  </div>
  <div id="sim-log" class="text-xs font-mono p-2.5 rounded border" style="border-color: var(--border); min-height: 44px;">Ready: Click Transmit Burst with Drop Frame #2 toggled on or off.</div>
</div>
"""
    sim_js = """
(function(){
  var dropP2 = false;
  var btnTx = document.getElementById('btn-sim-transmit');
  var btnDrop = document.getElementById('btn-sim-drop');
  var btnReset = document.getElementById('btn-sim-reset');
  var logEl = document.getElementById('sim-log');
  var telRtt = document.getElementById('tel-rtt');
  var telStalled = document.getElementById('tel-stalled');
  function reset() {
    dropP2 = false;
    if (btnDrop) btnDrop.textContent = 'Drop Frame #2: OFF';
    if (telRtt) telRtt.textContent = '30 ms';
    if (telStalled) telStalled.textContent = '0';
    if (logEl) logEl.textContent = 'Reset complete: clean 30 ms link, 0 buffered stalls.';
  }
  if (btnDrop) btnDrop.addEventListener('click', function() {
    dropP2 = !dropP2;
    btnDrop.textContent = 'Drop Frame #2: ' + (dropP2 ? 'ON' : 'OFF');
  });
  if (btnReset) btnReset.addEventListener('click', reset);
  if (btnTx) btnTx.addEventListener('click', function() {
    if (!dropP2) {
      if (telRtt) telRtt.textContent = '30 ms';
      if (telStalled) telStalled.textContent = '0';
      if (logEl) logEl.textContent = 'Frames #1..#4 arrived in order (0.5 RTT = 30 ms). App read() unblocked immediately.';
      return;
    }
    if (telRtt) telRtt.textContent = '90 ms (1.5x RTT stall)';
    if (telStalled) telStalled.textContent = '2 (#3 & #4 parked)';
    if (logEl) logEl.textContent = 'Frame #2 dropped! Frames #3 and #4 wait in SO_RCVBUF until sender retransmits #2 (+60 ms RTT).';
    setTimeout(function() {
      if (telStalled && dropP2) telStalled.textContent = '0 (Flushed after NACK+retransmit)';
    }, 1200);
  });
})();
"""

    b1.add_section("How Retransmission & Sequence Numbers Interact", badge="Internal Mechanics", section_id="section-3") \
        .add_paragraph(
            "When a TCP sender notices a gap in selective acknowledgments, it waits at least one full round-trip time to resend the missing range. Meanwhile, frames that physically landed on time sit trapped behind the gap inside the receiver kernel buffer. Switching to UDP frees frames #3 and #4 to reach the application immediately, while leaving loss recovery to application mechanisms like jitter buffers and forward error correction.",
        ) \
        .add_simulator_html(sim_html, script=sim_js)

    b1.add_section("Production Mechanisms: Beyond Naive Frame Drops", badge="Production Reality", section_id="section-4") \
        .add_contrast_grid([
            {"title": "TCP Ordered Byte Stream", "subtitle": "Correctness First", "tone": "blue", "text": "Retransmits lost ranges automatically and hides packet boundaries, but holds newer bytes behind any single gap."},
            {"title": "UDP + App Recovery", "subtitle": "Latency Bounded", "tone": "emerald", "text": "Delivers every arriving datagram immediately; real-time media layers jitter buffers and parity packets when fresh playback beats perfect history."},
        ])

    b1.add_section("Self Evaluation: Transport Choice Defense", badge="Closure Gate", section_id="section-5") \
        .add_defense_challenge(
            title="Tick-Off Verification",
            scenario="Explain out loud why TCP stalls frames #3 and #4 when frame #2 drops on a 60 ms RTT link, compute the BDP buffer size at 100 Mbps, and justify why real-time telemetry often picks UDP + jitter buffering instead.",
            prompts=[
                "Why cannot user-space read() access Frame #3 when it already reached the client NIC?",
                "How many kilobytes must SO_RCVBUF hold at 100 Mbps and 80 ms RTT?",
                "Which real-time mechanisms replace naive blind dropping over UDP?",
            ],
        )

    note1 = {
        "topic_id": "topic.0.1.tcp-vs-udp",
        "title": "TCP vs UDP",
        "tier": {"code": "0", "name": "Tier 0"},
        "cluster": {"code": "0.1", "title": "1. [0.1] APIs & Network Transport for Design"},
        "core_context": "TCP preserves byte order across shared kernel buffers, so a single missing packet delays all newer bytes by at least one RTT. Real-time audio, video, and telemetry pick UDP so fresh frames are processed immediately.",
        "mechanics_and_failures": [
            "**Head-of-Line (HOL) Blocking**: Packet #2 loss freezes delivered packets #3 and #4 inside `SO_RCVBUF` until retransmission closes the sequence gap.",
            "**Production UDP recovery**: Media stacks pair UDP with jitter buffers, Selective NACKs, and Forward Error Correction (FEC) instead of dropping every loss blind.",
        ],
        "core_invariant": "Choose TCP when byte-sequence completeness beats tail latency; choose UDP/QUIC when stale frames lose value faster than 1 RTT.",
        "rules_of_thumb": [
            {"tradeoff": "Byte completeness vs. P99 latency", "decision_rule": "Keep ordered TCP for financial/stateful RPC streams; switch to UDP/QUIC streams for media or real-time state.", "production_bound": "BDP = 100 Mbps × 80 ms = 1.0 MB minimum flight window."}
        ],
        "formulas": [
            {"name": "Bandwidth-Delay Product (BDP)", "formula": "BDP = Bandwidth × RTT", "variables": {"Bandwidth": "Link bitrate (bytes/sec)", "RTT": "Round-trip propagation + queue time"}, "implication": "Socket buffers smaller than BDP leave link capacity idle."}
        ],
        "future_safe_anchors": [
            "**SO_RCVBUF**: Per-socket OS kernel buffer holding out-of-order bytes until sequence gaps close."
        ],
        "takeaways": ["Enterprise middleboxes may still block UDP 443, requiring HTTP/2 over TLS fallback."],
    }

    _compile_real_lesson(
        env, ws_root, ws_dir,
        topic_id="topic.0.1.tcp-vs-udp",
        slug="0-1-tcp-vs-udp",
        builder=b1,
        theme_style="slate-clean",
        note_payload=note1,
        highlights=[
            {"id": "qa-hl-1", "text": "TCP does not magically make packets reliable; it trades tail latency whenever a single frame disappears in transit.", "color": "yellow", "paneId": "pane-section-1"},
            {"id": "qa-hl-2", "text": "Bandwidth-Delay Product (BDP)", "color": "cyan", "paneId": "pane-section-2"},
        ],
        complete_evidence="TCP stalls newer frames inside SO_RCVBUF during 1+ RTT retransmission; BDP=1MB on 100Mbps/80ms; UDP avoids stream-wide HOL stalls.",
    )

    # Lesson 2 (Active focus lesson already rendered for instant visual click!)
    b2 = LessonBuilder(
        topic_id="topic.0.1.http-1-1-vs-http-2-vs-http-3",
        lesson_title="HTTP/1.1 vs HTTP/2 vs HTTP/3",
        lesson_subtitle="Tracing where Head-of-Line blocking moves across application, framing, and UDP transport layers",
        tier_badge="Tier 0 — Primitives",
        cluster_badge="0.1 APIs & Network Transport",
        backward_anchor="TCP byte-stream ordering & HOL stalls",
        forward_hook="TLS 1.3 handshake cost & 0-RTT resumption",
    )
    b2.add_section("Why Multiplexing Over One TCP Socket Still Stalls", badge="Physical Dilemma", section_id="section-1") \
        .add_lead("HTTP/2 eliminated application-layer queue blocking only to uncover transport-layer Head-of-Line stalls underneath.") \
        .add_paragraph(
            "HTTP/1.1 forced browsers to open six parallel TCP sockets per origin because {{jargon:http1}} stalled behind slow replies. HTTP/2 solved application stalls via {{jargon:mux}} across odd client streams, yet every stream still shares one kernel {{jargon:tcp}} stream.",
            jargons={
                "http1": {"term": "HTTP/1.1 Sequential Requests", "category": "Application", "definition": "Sequential request numbering (#1, #2, #3) where one slow head response blocks downstream responses on the same socket."},
                "mux": {"term": "HTTP/2 Stream Multiplexing", "category": "Framing", "definition": "Interleaving binary frames from odd client stream IDs (Stream #1, #3, #5) over one shared connection."},
                "tcp": {"term": "Shared TCP Socket", "category": "Transport", "definition": "Single OS kernel sequence space that stalls all multiplexed streams whenever any single TCP packet drops."},
            },
        ) \
        .add_dilemma(
            title="The Multiplexing Paradox",
            lead="Why does a 1% packet loss rate sometimes make multiplexed HTTP/2 slower than six independent HTTP/1.1 connections on mobile LTE links?",
            extremes=[
                {"label": "HTTP/2 Single TCP Pipe", "math": "1% drop stalls ALL streams", "description": "Stream #3 and #5 pause while Stream #1 waits 1 RTT."},
                {"label": "HTTP/3 QUIC Streams", "math": "1% drop stalls 1 stream", "description": "Stream #3 finishes independently while #1 retransmits."},
            ],
        )
    b2.add_section("Layer Placement: App vs. Framing vs. QUIC", badge="Architecture", section_id="section-2") \
        .add_contrast_grid([
            {"title": "HTTP/1.1 (6 Sockets)", "subtitle": "App-Layer HOL", "tone": "amber", "text": "Each socket runs requests #1, #2, #3 sequentially; slow SQL on #1 blocks #2 on that socket."},
            {"title": "HTTP/2 (1 TCP Socket)", "subtitle": "Transport HOL", "tone": "blue", "text": "Streams #1, #3, #5 interleave cleanly until one lost TCP packet pauses all of them."},
            {"title": "HTTP/3 (QUIC / UDP)", "subtitle": "Independent Streams", "tone": "emerald", "text": "Streams #1, #3, #5 keep separate sequence spaces so loss on Stream #1 never blocks Stream #3."},
        ], columns=3)
    sim2_html = """
<div id="sim-canvas" class="rounded-xl border p-4 space-y-3" style="background: var(--card); border-color: var(--border);">
  <div class="flex flex-wrap items-center justify-between gap-2">
    <strong class="text-sm">HTTP/2 vs HTTP/3 Stream Loss Comparator</strong>
    <div class="flex gap-2">
      <button id="btn-h3-send" type="button" class="px-3 py-1.5 rounded text-xs font-semibold bg-blue-600 text-white">Send Streams #1 &amp; #3</button>
      <button id="btn-h3-drop" type="button" class="px-3 py-1.5 rounded text-xs font-semibold border" style="border-color: var(--border);">Drop Stream #1 Packet: ON</button>
      <button id="btn-h3-reset" type="button" class="px-3 py-1.5 rounded text-xs font-semibold border" style="border-color: var(--border);">Reset</button>
    </div>
  </div>
  <div id="sim-log" class="text-xs font-mono p-2.5 rounded border" style="border-color: var(--border);">Click Send Streams to compare TCP vs QUIC recovery.</div>
</div>
"""
    sim2_js = """
(function(){
  var dropS1 = true;
  var bSend = document.getElementById('btn-h3-send');
  var bDrop = document.getElementById('btn-h3-drop');
  var bReset = document.getElementById('btn-h3-reset');
  var logEl = document.getElementById('sim-log');
  if (bDrop) bDrop.addEventListener('click', function() {
    dropS1 = !dropS1;
    bDrop.textContent = 'Drop Stream #1 Packet: ' + (dropS1 ? 'ON' : 'OFF');
  });
  if (bReset) bReset.addEventListener('click', function() {
    dropS1 = true;
    bDrop.textContent = 'Drop Stream #1 Packet: ON';
    logEl.textContent = 'Reset complete.';
  });
  if (bSend) bSend.addEventListener('click', function() {
    logEl.textContent = dropS1
      ? 'HTTP/2: Stream #3 stalled behind missing Stream #1 packet. HTTP/3 QUIC: Stream #3 completed while #1 retransmits!'
      : 'Both HTTP/2 and HTTP/3 delivered Streams #1 and #3 without stalls.';
  });
})();
"""
    b2.add_section("Independent QUIC Sequence Spaces", badge="Mechanics", section_id="section-3") \
        .add_paragraph("Moving framing into user-space QUIC over UDP isolates loss to the affected stream alone, though in-stream ordering within Stream #1 still applies.") \
        .add_simulator_html(sim2_html, script=sim2_js)
    b2.add_section("Deployment Realities", badge="Production Reality", section_id="section-4") \
        .add_paragraph("Roughly 5–8% of corporate middleboxes throttle or block UDP 443, so browsers race HTTP/3 and HTTP/2 in parallel.")
    b2.add_section("Self Evaluation", badge="Closure Gate", section_id="section-5") \
        .add_defense_challenge("Tick-Off Check", "Trace why HTTP/2 eliminates app-level stalls but inherits TCP HOL blocking, and how QUIC isolates Stream #3 from Stream #1 loss.", ["Where does HOL move from HTTP/1.1 to HTTP/2?", "Why does a lost packet on Stream #1 still stall Stream #1 itself in HTTP/3?"])

    _compile_real_lesson(
        env, ws_root, ws_dir,
        topic_id="topic.0.1.http-1-1-vs-http-2-vs-http-3",
        slug="0-1-http-1-1-vs-http-2-vs-http-3",
        builder=b2,
        theme_style="slate-clean",
    )


def _seed_language_internals_project(env, root_dir):
    ws_root = os.path.join(root_dir, "language-internals-qa")
    pack_path = os.path.join(STARTER_PACKS, "language-internals.json")
    os.makedirs(ws_root, exist_ok=True)
    _run([
        sys.executable,
        os.path.join(ALS_SCRIPTS, "compile_curriculum.py"),
        "--generated", pack_path,
        "--workspace", ws_root,
        "--force",
    ], env)
    ws_dir = os.path.join(ws_root, ".learning-studio")

    settings_path = os.path.join(ws_dir, "settings.json")
    settings = json.load(open(settings_path, "r", encoding="utf-8"))
    settings["artifactStyle"] = "midnight-neon"
    settings["projectName"] = "Language & Runtime Internals (QA)"
    _write_json(settings_path, settings)

    # Splice a real prerequisite bridge so BRIDGE badge & DAG edge validate visually!
    _run([
        sys.executable,
        os.path.join(ALS_SCRIPTS, "compile_curriculum.py"),
        "--workspace", ws_root,
        "--splice-bridge",
        "--before-topic-id", "topic.1.2.recursive-descent-parsing",
        "--bridge-title", "UTF-8 Byte Offsets vs Code Points",
        "--bridge-spec", "Understand why multi-byte UTF-8 graphemes decouple byte indices from character indices during lexer span tracking.",
        "--bridge-gate", "Explain why byte spans let parsers slice source buffers in O(1) without decoding every character up front.",
        "--bridge-minutes", "15",
    ], env)

    _write_json(os.path.join(ws_dir, "pedagogy-profile.json"), {
        "$schemaVersion": "5.0",
        "calibrationRationale": "Code-first compiler runtime study using interactive code workbenches.",
        "defaults": {
            "pedagogicalArchetype": "code-craft-iterative",
            "persona": "pragmatic-staff-mentor",
            "analogyAnchorDomains": ["compilers", "byte slices"],
            "jargonTooltipPolicy": "domain-novelties-only",
            "wordCountBand": [260, 1100],
            "maxParagraphWords": 120,
            "minVisualBlocks": 2,
            "defaultWidgetClass": "interactive-code-workbench",
            "deliveryChannel": "interactive-html",
            "recommendedThemeId": "midnight-neon",
            "typographyPreset": "technical-sans",
            "verificationMode": "practical-micro-task",
            "masteryLogFormat": "pattern-card",
            "notesDensity": "concise",
        },
    })

    b = LessonBuilder(
        topic_id="topic.1.1.lexing-tokenization",
        lesson_title="Lexing & Tokenization: Zero-Copy Byte Scanning",
        lesson_subtitle="Turning raw UTF-8 source text into tagged token spans without allocating per-token heap strings",
        tier_badge="Tier 1 — Source to Machine",
        cluster_badge="1.1 Compilation Pipeline",
        backward_anchor="Raw source bytes on disk",
        forward_hook="UTF-8 byte offsets & recursive-descent parsing",
    )
    b.add_section("Why Naive String Splitting Fails on Source Code", badge="Code Dilemma", section_id="section-1") \
        .add_lead("Splitting code on whitespace corrupts string literals, operators without spaces, and error line spans.") \
        .add_paragraph(
            "A compiler frontend cannot treat characters uniformly because tokens like `x==y` contain zero spaces while `\"a b\"` contains spaces that belong inside one literal. Storing {{jargon:span}} slices instead of copying substrings solves this memory problem during {{jargon:munch}}.",
            jargons={
                "span": {"term": "Byte Span (start..end)", "category": "Memory", "definition": "An offset pair into the original source buffer so tokens need zero separate String allocations."},
                "munch": {"term": "Maximal Munch Rule", "category": "Lexer Rule", "definition": "Always consume the longest valid prefix so '==' parses as EqualEqual rather than two Assign tokens."},
            },
        ) \
        .add_dilemma(
            title="Design Dilemma: Memory vs. Lookahead",
            lead="How do you distinguish `=` from `==` and report exact column numbers without copying substrings for every identifier in a 100k-line file?",
            extremes=[
                {"label": "Eager Substring Copy", "math": "O(N) heap allocs", "description": "Allocates one String object per token and wastes allocator bandwidth."},
                {"label": "Zero-Copy Byte Span", "math": "16 bytes / token", "description": "Records `(kind, start, end)` offsets into the immutable source slice."},
            ],
        )
    b.add_section("Token Layout & Scanner State Machine", badge="Data Shape", section_id="section-2") \
        .add_diagram(
            title="Zero-Copy Lexer Slice View",
            svg='<svg viewBox="0 0 680 110" class="w-full max-w-full h-auto block"><rect x="20" y="25" width="190" height="58" rx="8" fill="#0d1117" stroke="#06b6d4" stroke-width="2"/><text x="115" y="50" text-anchor="middle" font-size="13" font-weight="700" fill="currentColor">Source Buffer</text><text x="115" y="70" text-anchor="middle" font-size="11" fill="#8b949e">let x == 42;</text><line x1="210" y1="54" x2="285" y2="54" stroke="#06b6d4" stroke-width="2"/><rect x="285" y="25" width="170" height="58" rx="8" fill="#0d1117" stroke="#06b6d4" stroke-width="2"/><text x="370" y="50" text-anchor="middle" font-size="13" font-weight="700" fill="currentColor">Peek &amp; Munch</text><text x="370" y="70" text-anchor="middle" font-size="11" fill="#8b949e">1-byte lookahead</text><line x1="455" y1="54" x2="510" y2="54" stroke="#06b6d4" stroke-width="2"/><rect x="510" y="25" width="150" height="58" rx="8" fill="#0d1117" stroke="#10b981" stroke-width="2"/><text x="585" y="50" text-anchor="middle" font-size="13" font-weight="700" fill="currentColor">Token{Span}</text><text x="585" y="70" text-anchor="middle" font-size="11" fill="#34d399">16 bytes stack</text></svg>',
        )
    b.add_section("Step-by-Step Lexer Evolution", badge="Code Workbench", section_id="section-3") \
        .add_code_workbench(
            title="Progressive Lexer Implementation (Python / Rust Pattern)",
            stages=[
                {
                    "name": "1. Naive Split (Broken)",
                    "language": "python",
                    "code": "tokens = source.split()\n# Fails on 'x==42' and splits '\"hello world\"' in half!",
                },
                {
                    "name": "2. Lookahead Maximal Munch",
                    "language": "python",
                    "code": "while i < len(buf):\n    if buf[i] == '=' and i + 1 < len(buf) and buf[i + 1] == '=':\n        emit('EQ_EQ', i, i + 2); i += 2",
                },
                {
                    "name": "3. Zero-Copy Span Token",
                    "language": "python",
                    "code": "@dataclass(slots=True)\nclass Token:\n    kind: str\n    start: int\n    end: int  # slice buf[start:end] only on error",
                },
            ],
            annotations=[
                {"line": "2", "note": "Peeking 1 byte ahead resolves '==' vs '=' cleanly in O(N) time with zero backtracking."},
                {"line": "4-5", "note": "Keep byte offsets until diagnostic formatting so lexing avoids per-token String heap allocations."},
            ],
        )
    b.add_section("Pitfalls & Complexity", badge="Boundaries", section_id="section-4") \
        .add_paragraph("Single-pass scanning runs in strict O(N) time over source bytes, assuming lookahead stays bounded at 1 to 2 bytes.")
    b.add_section("Practical Verification", badge="Micro-Task", section_id="section-5") \
        .add_defense_challenge("Sign-Off Gate", "Implement a 15-line maximal-munch token scanner returning byte offsets `(start, end)` and trace its behavior on `x==10`.", ["Why does whitespace splitting fail on operators?", "How do byte spans keep token emission at O(1) allocation per token?"])

    note = {
        "topic_id": "topic.1.1.lexing-tokenization",
        "title": "Lexing & Tokenization",
        "tier": {"code": "1", "name": "From Source to Machine"},
        "cluster": {"code": "1.1", "title": "Compilation Pipeline"},
        "core_context": "Single-pass lexers map source bytes to fixed-size `(kind, start, end)` token records in O(N) time using 1-byte lookahead.",
        "mechanics_and_failures": [
            "**Maximal munch**: Always check `==` before accepting `=`, or comparisons silently tokenize as assignment pairs.",
            "**Zero-copy spans**: Keep offsets instead of slicing strings during lexing; materialize slices only when formatting diagnostics.",
        ],
        "core_invariant": "Bound lookahead to 1–2 bytes and emit `(kind, start, end)` spans so scanning remains strictly O(N) without per-token heap churn.",
        "takeaways": ["Track UTF-8 byte indices directly and validate character boundaries before column display."],
    }

    _compile_real_lesson(
        env, ws_root, ws_dir,
        topic_id="topic.1.1.lexing-tokenization",
        slug="1-1-lexing-tokenization",
        builder=b,
        theme_style="midnight-neon",
        note_payload=note,
        highlights=[{"id": "qa-hl-rust-1", "text": "Storing Byte Span (start..end) slices instead of copying substrings solves this memory problem", "color": "emerald", "paneId": "pane-section-1"}],
        complete_evidence="Implemented O(N) lookahead scanner emitting (kind, start, end) spans; distinguishes == vs = without heap copies.",
    )


def _seed_ml_foundations_project(env, root_dir):
    ws_root = os.path.join(root_dir, "ml-foundations-qa")
    pack_path = os.path.join(STARTER_PACKS, "machine-learning-foundations.json")
    os.makedirs(ws_root, exist_ok=True)
    _run([
        sys.executable,
        os.path.join(ALS_SCRIPTS, "compile_curriculum.py"),
        "--generated", pack_path,
        "--workspace", ws_root,
        "--force",
    ], env)
    ws_dir = os.path.join(ws_root, ".learning-studio")
    settings_path = os.path.join(ws_dir, "settings.json")
    settings = json.load(open(settings_path, "r", encoding="utf-8"))
    settings["artifactStyle"] = "editorial-paper"
    settings["projectName"] = "ML Foundations & Loss Geometry (QA)"
    _write_json(settings_path, settings)

    _write_json(os.path.join(ws_dir, "pedagogy-profile.json"), {
        "$schemaVersion": "5.0",
        "calibrationRationale": "Formal-math parameter sandbox paired with Editorial Paper light theme.",
        "defaults": {
            "pedagogicalArchetype": "feynman-intuitive",
            "persona": "patient-professor",
            "analogyAnchorDomains": ["geometry", "springs"],
            "jargonTooltipPolicy": "domain-novelties-only",
            "wordCountBand": [260, 1100],
            "maxParagraphWords": 130,
            "minVisualBlocks": 2,
            "defaultWidgetClass": "parameter-intuition-sandbox",
            "deliveryChannel": "interactive-html",
            "recommendedThemeId": "editorial-paper",
            "typographyPreset": "editorial-serif",
            "verificationMode": "practical-micro-task",
            "masteryLogFormat": "derivation-card",
            "notesDensity": "standard",
        },
    })

    b = LessonBuilder(
        topic_id="topic.1.2.loss-functions-and-noise-models",
        lesson_title="Linear Models & Loss Functions: MSE vs. Regularization",
        lesson_subtitle="Why squared error explodes on a single outlier and how L2 shrinkage stabilizes small-sample weights",
        tier_badge="Tier 1 — Learning Basics",
        cluster_badge="1.1 Supervised Learning",
        backward_anchor="Least-squares line fitting",
        forward_hook="Bias-variance decomposition & Ridge geometry",
    )
    b.add_section("Why Squared Error Overreacts to Outliers", badge="Mathematical Dilemma", section_id="section-1") \
        .add_lead("Squaring residuals magnifies faraway errors quadratically, dragging a fitted slope toward noisy points.") \
        .add_paragraph(
            "When minimizing {{jargon:mse}} on small datasets, one corrupted label creates a huge optimization problem with gradient pull proportional to the error distance. Adding an {{jargon:l2}} penalty constrains weight growth when features correlate.",
            jargons={
                "mse": {"term": "Mean Squared Error (MSE)", "category": "Loss Function", "definition": "Average squared difference between predicted y_hat and observed y; derivative scales linearly with error magnitude."},
                "l2": {"term": "L2 Ridge Penalty (λ‖w‖²)", "category": "Regularization", "definition": "Quadratic weight penalty shrinking unstable slopes toward zero when features are noisy or collinear."},
            },
        ) \
        .add_dilemma(
            title="Loss Geometry Dilemma",
            lead="Why does doubling one measurement outlier quadruple its squared loss contribution and tilt the entire regression line?",
            extremes=[
                {"label": "Unregularized OLS (λ=0)", "math": "w = 4.40", "description": "Slope rotates sharply toward one corrupted observation."},
                {"label": "Ridge Shrinkage (λ=2)", "math": "w = 3.14", "description": "Denominator eigenvalue shift resists wild variance."},
            ],
        )
    b.add_section("Closed-Form Objective & Gradient", badge="Formal Core", section_id="section-2") \
        .add_formula(
            name="Regularized Ridge Objective",
            expression="L(w) = (1/n) Σ (y_i - w·x_i)² + λ·w²",
            variables={"λ": "L2 penalty weight", "w": "Fitted slope"},
            derivation=["Differentiate w.r.t. w and set derivative = 0", "w = Σ(x_i y_i) / (Σ x_i² + nλ)"],
            conclusion="Increasing λ adds curvature directly to the denominator, preventing ill-conditioned instability.",
        ) \
        .add_worked_example(
            title="Small-N Numerical Check (n = 2)",
            problem="Given points (x=1, y=2) and an outlier (x=2, y=10), compute the OLS slope vs. L2 Ridge slope at λ = 2.",
            steps=[
                {"step": "Compute OLS slope (λ=0)", "explanation": "Numerator (1×2) + (2×10) = 22; denominator 1² + 2² = 5 → w_ols = 4.40."},
                {"step": "Add Ridge penalty (λ=2)", "explanation": "w_ridge = 22 / (5 + 2) ≈ 3.14 — slope pulls back sharply from outlier."},
            ],
            takeaway="L2 adds λ directly to the denominator eigenvalues, bounding slope variance even when sample size is tiny.",
        )
    b.add_section("Live Parameter & Penalty Sandbox", badge="Interactive Sandbox", section_id="section-3") \
        .add_parameter_sandbox(
            title="Explore Outlier Leverage & L2 Regularization (λ)",
            parameters=[
                {"name": "L2 Penalty (λ)", "min": 0.0, "max": 8.0, "step": 0.5, "default": 1.0, "unit": ""},
                {"name": "Outlier y at x=2", "min": 4.0, "max": 16.0, "step": 1.0, "default": 10.0, "unit": ""},
            ],
            svg_template=(
                '<svg viewBox="0 0 420 260" class="w-full max-w-full h-auto block">'
                '<line x1="40" y1="220" x2="390" y2="220" stroke="currentColor" stroke-opacity="0.3"/>'
                '<line x1="40" y1="20" x2="40" y2="220" stroke="currentColor" stroke-opacity="0.3"/>'
                '<circle cx="140" cy="198" r="6" fill="#2563eb"/>'
                '<circle id="qa-ml-outlier-pt" cx="240" cy="130" r="7" fill="#dc2626"/>'
                '<line id="qa-ml-fit-line" x1="40" y1="220" x2="340" y2="95" stroke="#059669" stroke-width="3"/>'
                '<text id="qa-ml-readout" x="52" y="38" font-size="12" font-weight="700" fill="currentColor">Fitted Slope w = 3.67 (λ=1.0)</text>'
                '</svg>'
            ),
            compute_js="""
var root = document.querySelector('.parameter-sandbox');
if (!root) return;
var inputs = root.querySelectorAll('input[type="range"]');
var lam = parseFloat(inputs[0] ? inputs[0].value : '1.0');
var outY = parseFloat(inputs[1] ? inputs[1].value : '10.0');
var w = (1 * 2 + 2 * outY) / (1 + 4 + lam);
var pt = document.getElementById('qa-ml-outlier-pt');
var ln = document.getElementById('qa-ml-fit-line');
var rd = document.getElementById('qa-ml-readout');
if (pt) pt.setAttribute('cy', (240 - Math.min(190, outY * 11)).toFixed(1));
if (ln) ln.setAttribute('y2', (240 - Math.min(200, w * 3 * 11)).toFixed(1));
if (rd) rd.textContent = 'Fitted Slope w = ' + w.toFixed(2) + ' (λ=' + lam.toFixed(1) + ')';
""",
            caption="Drag the outlier point higher and increase λ to observe slope shrinkage visually.",
        )
    b.add_section("When Linear Models Break", badge="Boundary Conditions", section_id="section-4") \
        .add_paragraph("Quadratic penalties suppress noisy weights evenly across correlated columns, whereas L1 penalties drive weak coefficients strictly to zero.")
    b.add_section("Hand-Derived Gate", badge="Closure Gate", section_id="section-5") \
        .add_defense_challenge("Sign-Off Gate", "Work the n=2 closed-form Ridge update by hand and explain why MSE exaggerates outliers compared to Huber or MAE loss.", ["Why does OLS give w = 4.40 on (1,2) and (2,10)?", "How does λ change the gradient step?"])

    note = {
        "topic_id": "topic.1.2.loss-functions-and-noise-models",
        "title": "Linear Models & Loss Functions",
        "tier": {"code": "1", "name": "Learning Basics"},
        "cluster": {"code": "1.1", "title": "Supervised Learning"},
        "core_context": "Squared error scales gradients linearly with residual distance, making OLS sensitive to extreme points unless regularized or clipped.",
        "mechanics_and_failures": [
            "**Closed-form Ridge update**: `w = (X^T y) / (X^T X + λI)` adds positive `λ` to prevent singular feature inversion.",
        ],
        "core_invariant": "Never fit unregularized MSE on small collinear samples with extreme outliers; add L2 shrinkage or switch to Huber loss.",
        "formulas": [{"name": "1D Ridge Estimate", "formula": "w = sum(x_i y_i) / (sum(x_i^2) + λ)", "variables": {"λ": "L2 regularization strength"}, "implication": "Shrinks slope asymptotically toward 0 as λ increases."}],
        "takeaways": ["Standardize feature scales before applying isotropic L2 penalties."],
    }

    _compile_real_lesson(
        env, ws_root, ws_dir,
        topic_id="topic.1.2.loss-functions-and-noise-models",
        slug="1-2-loss-functions-and-noise-models",
        builder=b,
        theme_style="editorial-paper",
        note_payload=note,
        complete_evidence="Derived n=2 Ridge slope w = 22/(5+λ); explained quadratic residual gradient pull under extreme outliers.",
    )


def _seed_product_strategy_project(env, root_dir):
    ws_root = os.path.join(root_dir, "product-strategy-qa")
    pack_path = os.path.join(STARTER_PACKS, "product-strategy.json")
    os.makedirs(ws_root, exist_ok=True)
    _run([
        sys.executable,
        os.path.join(ALS_SCRIPTS, "compile_curriculum.py"),
        "--generated", pack_path,
        "--workspace", ws_root,
        "--force",
    ], env)
    ws_dir = os.path.join(ws_root, ".learning-studio")
    settings_path = os.path.join(ws_dir, "settings.json")
    settings = json.load(open(settings_path, "r", encoding="utf-8"))
    settings["artifactStyle"] = "solarized-ink"
    settings["projectName"] = "Product Discovery & Strategy (QA)"
    _write_json(settings_path, settings)

    with open(os.path.join(ws_dir, "INSTRUCTIONS.md"), "w", encoding="utf-8") as f:
        f.write(
            "# Studio Custom Instructions\n\n"
            "## Global\n- Ground every case in B2B developer-tools workflows.\n\n"
            "## Lesson Crafter\n- Keep case studies under 900 words and highlight leading indicators.\n\n"
            "## Study Notes\n- Include a 2-bullet executive checklist in every note.\n"
        )

    _write_json(os.path.join(ws_dir, "pedagogy-profile.json"), {
        "$schemaVersion": "5.0",
        "calibrationRationale": "Case-method strategy track rendered in warm Solarized Ink daylight palette.",
        "defaults": {
            "pedagogicalArchetype": "case-method-adversarial",
            "persona": "rigorous-examiner",
            "analogyAnchorDomains": ["B2B SaaS", "field interviews"],
            "jargonTooltipPolicy": "domain-novelties-only",
            "wordCountBand": [260, 1000],
            "maxParagraphWords": 130,
            "minVisualBlocks": 2,
            "defaultWidgetClass": "branching-scenario-simulator",
            "deliveryChannel": "interactive-html",
            "recommendedThemeId": "solarized-ink",
            "typographyPreset": "editorial-serif",
            "verificationMode": "socratic-probe",
            "masteryLogFormat": "case-rubric",
            "notesDensity": "concise",
        },
    })

    b = LessonBuilder(
        topic_id="topic.1.2.jobs-to-be-done",
        lesson_title="Jobs-to-Be-Done Interviews: Behavioral Evidence Over Opinions",
        lesson_subtitle="Separating real switching triggers from polite future-intent hypotheticals during buyer discovery",
        tier_badge="Tier 1 — Discovery Foundations",
        cluster_badge="1.1 Problem Framing",
        backward_anchor="Raw customer requests",
        forward_hook="Opportunity solution trees & measurable outcomes",
    )
    b.add_section("Why Asking Customers What They Want Misleads Roadmaps", badge="Discovery Dilemma", section_id="section-1") \
        .add_lead("Hypothetical questions invite polite agreement instead of revealing what actually pushed a team to pay or switch.") \
        .add_paragraph(
            "Teams face a common discovery problem when they ask prospects whether a shiny mockup sounds useful. Anchoring questions on past switching events surfaces the {{jargon:push}} and avoids the {{jargon:compliment}}.",
            jargons={
                "push": {"term": "Situational Push Trigger", "category": "JTBD Frame", "definition": "Concrete operational pain event in the recent past that forced a team to evaluate alternatives."},
                "compliment": {"term": "Hypothetical Compliment Trap", "category": "Research Bias", "definition": "Asking 'Would you pay for X?' yields false-positive enthusiasm because polite praise costs respondents zero commitment."},
            },
        ) \
        .add_dilemma(
            title="Discovery Dilemma",
            lead="An engineering VP loves your Figma prototype and asks for a Q3 pilot. Should you prioritize the build immediately, or probe their last 90 days of workaround costs first?",
            extremes=[
                {"label": "Accept Compliments as Demand", "math": "High roadmap rework", "description": "Teams confuse prototype excitement with willingness to rip out existing tooling."},
                {"label": "Timeline Rewind Inquiry", "math": "Verified switching cost", "description": "Exposes exact pain budget, procurement blockers, and urgency before building."},
            ],
        )
    b.add_section("The Four Forces of Switching", badge="Mental Model", section_id="section-2") \
        .add_diagram(
            title="Four Forces Governing Tool Adoption",
            svg='<svg viewBox="0 0 680 120" class="w-full max-w-full h-auto block"><rect x="20" y="20" width="290" height="38" rx="6" fill="var(--theme-surface, #eee8d5)" stroke="#268bd2" stroke-width="2"/><text x="165" y="44" text-anchor="middle" font-size="12" font-weight="700" fill="currentColor">Push of Problem + Pull of Solution</text><rect x="20" y="68" width="290" height="38" rx="6" fill="var(--theme-surface, #eee8d5)" stroke="#b58900" stroke-width="2"/><text x="165" y="92" text-anchor="middle" font-size="12" font-weight="700" fill="currentColor">Habit Inertia + Switching Anxiety</text><line x1="310" y1="60" x2="395" y2="60" stroke="#268bd2" stroke-width="2"/><rect x="395" y="34" width="265" height="52" rx="8" fill="var(--theme-surface, #eee8d5)" stroke="#859900" stroke-width="2"/><text x="527" y="64" text-anchor="middle" font-size="12" font-weight="700" fill="currentColor">Switch When Forces &gt; Friction</text></svg>',
        )
    b.add_section("Decision Simulation: Choosing an Interview Protocol", badge="Case Study", section_id="section-3") \
        .add_case_study(
            title="Case: Evaluating Three Discovery Approaches for an Observability Startup",
            context="Churn jumped among mid-market teams. Your PM team wants fast signal before committing 6 engineering weeks.",
            options=[
                {
                    "label": "Option A: Survey Future Feature Ratings",
                    "description": "Email 200 accounts asking them to rank 5 upcoming roadmap ideas from 1 to 5.",
                    "pros": "Collects 200 responses overnight.",
                    "cons": "Captures wishlists instead of actual switching friction.",
                },
                {
                    "label": "Option B: Timeline Rewind on Recent Churn & New Signups",
                    "description": "Run 45-minute structured interviews tracing the last 90 days before switching.",
                    "pros": "Extracts exact trigger event, workaround cost, and approval hurdles.",
                    "cons": "Requires prep and synthesis per call.",
                },
                {
                    "label": "Option C: Demo Prototype & Ask 'Would You Buy?'",
                    "description": "Pitch an interactive mockup to executive champions.",
                    "pros": "Polished sales momentum.",
                    "cons": "Triggers Hypothetical Compliment Trap.",
                },
            ],
            trade_off_summary=[
                {"dimension": "Signal Quality", "summary": "Timeline rewind separates real budget pain from polite future wishlists."},
                {"dimension": "Speed vs Rework", "summary": "Spending 1 week on timeline interviews avoids 6 weeks of unadopted features."},
            ],
        )
    b.add_section("Defense Rubric", badge="Closure Gate", section_id="section-5") \
        .add_defense_challenge("Case Defense", "Defend Option B against an executive asking for quick survey percentages, citing situational push vs. hypothetical compliments.", ["Why do hypothetical feature surveys inflate purchase intent?", "What exact evidence confirms a situational push trigger?"])

    note = {
        "topic_id": "topic.1.2.jobs-to-be-done",
        "title": "Jobs-to-Be-Done Interviews",
        "tier": {"code": "1", "name": "Discovery Foundations"},
        "cluster": {"code": "1.1", "title": "Problem Framing"},
        "core_context": "Switching behavior depends on recent pain triggers exceeding habit inertia and migration anxiety.",
        "mechanics_and_failures": [
            "**Timeline rewind**: Reconstruct the exact sequence from first trigger to current workaround before pitching solutions.",
        ],
        "core_invariant": "Never treat hypothetical prototype praise as buying intent; inspect past workaround spend and switching triggers.",
        "takeaways": ["Executive checklist: audit last 5 churned teams + verify actual workaround hours spent."],
    }

    _compile_real_lesson(
        env, ws_root, ws_dir,
        topic_id="topic.1.2.jobs-to-be-done",
        slug="1-2-jobs-to-be-done",
        builder=b,
        theme_style="solarized-ink",
        note_payload=note,
        highlights=[{"id": "qa-hl-prod-1", "text": "Anchoring questions on past switching events surfaces the Situational Push Trigger", "color": "yellow", "paneId": "pane-section-1"}],
        complete_evidence="Timeline rewind isolates past workaround spend & push triggers, avoiding false-positive wishlist bias.",
    )


def _is_safe_sandbox_target(sandbox_dir):
    """Refuse to delete arbitrary user directories via --sandbox-dir."""
    import tempfile

    resolved = os.path.realpath(sandbox_dir)
    sentinel = os.path.join(resolved, ".als-qa-sandbox")
    if os.path.isfile(sentinel):
        return True

    allowed_roots = [
        os.path.realpath(os.path.join(REPO_ROOT, ".dev-sandbox")),
        os.path.realpath(tempfile.gettempdir()),
    ]
    for root in allowed_roots:
        try:
            if os.path.commonpath([resolved, root]) == root and resolved != root:
                return True
        except ValueError:
            pass
    return False


def prepare_sandbox(sandbox_dir, rebuild=False):
    sandbox_dir = os.path.abspath(sandbox_dir)
    sentinel = os.path.join(sandbox_dir, ".als-qa-sandbox")
    if rebuild and os.path.exists(sandbox_dir):
        if not _is_safe_sandbox_target(sandbox_dir):
            raise RuntimeError(
                f"Refusing to delete unsafe sandbox directory '{sandbox_dir}'. "
                "Only subdirectories under .dev-sandbox/ or system temp, or folders "
                "marked with .als-qa-sandbox, may be rebuilt automatically."
            )
        shutil.rmtree(sandbox_dir)
    os.makedirs(sandbox_dir, exist_ok=True)
    with open(sentinel, "w", encoding="utf-8") as sf:
        sf.write("Agentic Learning Studio maintainer QA sandbox\n")
    global_dir = os.path.join(sandbox_dir, ".als-global")
    projects_dir = os.path.join(sandbox_dir, "projects")
    os.makedirs(global_dir, exist_ok=True)
    os.makedirs(projects_dir, exist_ok=True)

    user_inst = os.path.join(global_dir, "USER-INSTRUCTIONS.md")
    if not os.path.isfile(user_inst):
        with open(user_inst, "w", encoding="utf-8") as f:
            f.write("# Global Studio User Instructions (QA Sandbox)\n\n## Global\n- Prefer concrete small-N numbers before formal definitions.\n")

    env = os.environ.copy()
    env["ALS_GLOBAL_DIR"] = global_dir
    env["PYTHONPATH"] = ALS_SCRIPTS + os.pathsep + env.get("PYTHONPATH", "")
    # Isolate Git discovery so git-checkpoint inside sandbox projects NEVER finds or mutates a parent repo.
    env["GIT_CEILING_DIRECTORIES"] = os.pathsep.join(
        dict.fromkeys([os.path.realpath(REPO_ROOT), os.path.dirname(os.path.realpath(sandbox_dir)), os.path.realpath(sandbox_dir)])
    )
    env["GIT_CONFIG_GLOBAL"] = os.devnull

    if rebuild or not _qa_projects_ready(projects_dir):
        if os.path.isdir(projects_dir):
            shutil.rmtree(projects_dir)
        os.makedirs(projects_dir, exist_ok=True)
        _seed_system_design_project(env, projects_dir)
        _seed_language_internals_project(env, projects_dir)
        _seed_ml_foundations_project(env, projects_dir)
        _seed_product_strategy_project(env, projects_dir)

    reg_entries = []
    now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
    for pid, pname, dpack in QA_PROJECTS:
        p_path = os.path.join(projects_dir, pid)
        reg_entries.append({
            "id": pid,
            "name": pname,
            "domainPack": dpack,
            "locationType": "custom",
            "projectPath": p_path,
            "notesDir": os.path.join(p_path, "notes"),
            "notesStructure": "per-topic",
            "createdAt": now_iso,
            "lastActive": now_iso,
        })
    _write_json(os.path.join(global_dir, "projects.json"), {
        "$schemaVersion": "5.0",
        "activeProjectId": "distributed-systems-qa",
        "projects": reg_entries,
        "unregisteredPaths": [],
    })
    return env, global_dir, projects_dir


def main():
    parser = argparse.ArgumentParser(
        description="[Maintainer Only] Launch isolated QA dashboard populated with real multi-domain generated lessons."
    )
    parser.add_argument("--sandbox-dir", default=DEFAULT_SANDBOX, help="Isolated QA sandbox directory (default: .dev-sandbox/visual-qa)")
    parser.add_argument("--port", type=int, default=8425, help="Preferred port for QA dashboard (default: 8425; the next free port is used if it is taken)")
    parser.add_argument("--project", default="distributed-systems-qa", help="Initial active project ID")
    parser.add_argument("--no-browser", action="store_true", help="Do not automatically open browser")
    parser.add_argument("--rebuild", action="store_true", help="Rebuild all QA projects and real lessons from scratch")
    parser.add_argument("--prepare-only", action="store_true", help="Generate QA sandbox & exit without starting HTTP server")
    args = parser.parse_args()

    sandbox_dir = os.path.abspath(args.sandbox_dir)
    need_rebuild = args.rebuild or not os.path.isfile(os.path.join(sandbox_dir, ".als-global", "projects.json"))
    print(f"[QA] Preparing isolated multi-project sandbox at: {sandbox_dir}")
    env, global_dir, projects_dir = prepare_sandbox(sandbox_dir, rebuild=need_rebuild)

    print("[QA] Real generated QA workspaces ready:")
    for pid, _, _ in QA_PROJECTS:
        lessons_dir = os.path.join(projects_dir, pid, ".learning-studio", "lessons")
        htmls = sorted(f for f in os.listdir(lessons_dir) if f.endswith(".html")) if os.path.isdir(lessons_dir) else []
        print(f"  - {pid:28s} | lessons: {', '.join(htmls) or 'none'}")

    if args.prepare_only:
        print(f"[QA] Prepare-only complete. Launch anytime with: ./launch-test-dashboard.sh --port {args.port}")
        return 0

    cmd = [
        sys.executable,
        os.path.join(ALS_SCRIPTS, "serve-dashboard.py"),
        "--project-id", args.project,
        "--port", str(args.port),
    ]
    if args.no_browser:
        cmd.append("--no-browser")
    print(f"[QA] Launching isolated visual QA dashboard with {len(QA_PROJECTS)} projects (ALS_GLOBAL_DIR={global_dir})...")
    return subprocess.call(cmd, env=env)


if __name__ == "__main__":
    sys.exit(main())
