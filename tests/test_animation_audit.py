#!/usr/bin/env python3
"""
test_animation_audit.py
Verifies that render-lesson.py's automated SVG, timing, and headless kinematic audit
catches animation bugs (sequence reversal, setInterval loops, frame-rate coupling,
occluded drops/ghosting, overtake timing mismatches, premature FEC recovery,
multi-line/dynamic SVG label overflow, and unwired RTT selectors) and passes valid lessons.
"""

import os
import sys
import json
import unittest
import importlib.util

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS_DIR = os.path.join(REPO_ROOT, "skills", "system-design-studio", "scripts")
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)

spec = importlib.util.spec_from_file_location("render_lesson", os.path.join(SCRIPTS_DIR, "render-lesson.py"))
render_lesson = importlib.util.module_from_spec(spec)
spec.loader.exec_module(render_lesson)


def _base_valid_payload():
    words = "packet wire latency throughput buffer kernel window frame " * 100
    jargons = "".join([
        f'<span class="jargon-tooltip-wrapper"><span class="jargon-inline-cue">Term{i}</span>'
        f'<span class="jargon-popover-card"><span class="jargon-popover-desc">Def {i}</span></span></span> '
        for i in range(1, 6)
    ])
    return {
        "LESSON_TITLE": "Transport Physics",
        "SECTION_1_TITLE": "The Physical Wire",
        "SECTION_1_BODY": f'<div class="callout-box callout-dilemma">Dilemma</div><p>{words} {jargons}</p>',
        "SECTION_2_TITLE": "Architecture",
        "SECTION_2_BODY": f'<p>{words}</p>',
        "SECTION_3_TITLE": "Mechanics",
        "SECTION_3_BODY": f'''<p>{words}</p>
        <div id="sim-box">
          <button id="sim-btn-send">Send</button>
          <button id="sim-btn-drop">Drop #2</button>
          <select id="sim-rtt-select"><option value="40">40</option><option value="80" selected>80</option><option value="160">160</option></select>
          <span id="tel-latency">— ms</span>
          <div id="sim-log">Ready</div>
        </div>''',
        "SECTION_4_TITLE": "Production",
        "SECTION_4_BODY": f'<p>{words}</p>',
        "SECTION_5_TITLE": "Self Evaluation",
        "SECTION_5_BODY": f'<p>{words}</p>',
        "EMBEDDED_JAVASCRIPT": ""
    }


def _d1_svg(recv_w=104):
    return f"""<div class="picture-frame">
      <div><button id="d1-btn-calm" class="seg-btn is-active">Smooth Wire</button><button id="d1-btn-chaos" class="seg-btn">Real Internet Chaos</button></div>
      <svg viewBox="0 0 720 190" class="w-full max-w-full h-auto block">
        <g id="d1-packets">
          <g id="d1-pkt-1" transform="translate(76, 59)"><rect width="34" height="26" fill="#3b82f6"/><text x="17" y="17">#1</text></g>
          <g id="d1-pkt-2" transform="translate(76, 59)"><rect id="d1-pkt-2-rect" width="34" height="26" fill="#f59e0b"/><text x="17" y="17">#2</text></g>
          <g id="d1-pkt-3" transform="translate(76, 59)"><rect width="34" height="26" fill="#10b981"/><text x="17" y="17">#3</text></g>
          <g id="d1-pkt-4" transform="translate(76, 59)"><rect width="34" height="26" fill="#a855f7"/><text x="17" y="17">#4</text></g>
        </g>
        <g><rect x="16" y="34" width="94" height="76" fill="#292524"/><text x="63" y="66">Sender</text></g>
        <g><rect x="268" y="38" width="106" height="68" fill="#292524"/><text x="321" y="67">Router A</text></g>
        <g><rect x="452" y="38" width="104" height="68" fill="#292524"/><text x="504" y="67">Router B</text></g>
        <g><rect x="602" y="34" width="{recv_w}" height="76" fill="#292524"/><text x="654" y="66">Receiver</text><text id="d1-recv-sub" x="654" y="84" font-size="9.5" font-family="ui-monospace, monospace">1, 2, 3, 4</text></g>
        <text id="d1-status" x="360" y="168">Smooth wire</text>
      </svg>
    </div>"""


def _valid_sim_js():
    return """
    (function() {
      var btn = document.getElementById('sim-btn-send');
      var drop = document.getElementById('sim-btn-drop');
      var rtt = document.getElementById('sim-rtt-select');
      var tel = document.getElementById('tel-latency');
      var log = document.getElementById('sim-log');
      btn.addEventListener('click', function() {
        var r = parseInt(rtt.value, 10) || 80;
        setTimeout(function() { tel.textContent = 'Stall'; log.textContent = 'Step 1'; }, 500);
        setTimeout(function() { tel.textContent = (r + 80) + ' ms'; log.textContent = 'Step 2'; }, 1200);
      });
    })();
    """


class TestAnimationAudit(unittest.TestCase):

    def test_catches_packet_sequence_reversal_and_setinterval(self):
        data = _base_valid_payload()
        data["SECTION_1_BODY"] += _d1_svg() + _d1_svg().replace("d1-", "d9-")
        data["EMBEDDED_JAVASCRIPT"] = _valid_sim_js() + """
        (function() {
          var p1 = document.getElementById('d1-pkt-1');
          var p2 = document.getElementById('d1-pkt-2');
          var p3 = document.getElementById('d1-pkt-3');
          var p4 = document.getElementById('d1-pkt-4');
          var t = 0;
          setInterval(function() {
            t = (t + 0.015) % 1;
            p1.setAttribute('transform', 'translate(' + (112 + ((t + 0.0) % 1) * 490) + ', 59)');
            p2.setAttribute('transform', 'translate(' + (112 + ((t + 0.75) % 1) * 490) + ', 59)');
            p3.setAttribute('transform', 'translate(' + (112 + ((t + 0.5) % 1) * 490) + ', 59)');
            p4.setAttribute('transform', 'translate(' + (112 + ((t + 0.25) % 1) * 490) + ', 59)');
          }, 45);
        })();
        """
        self.assertFalse(render_lesson.audit_lesson_payload(data, topic_id="topic.0.1.tcp-vs-udp"))

    def test_catches_framerate_dependent_raf(self):
        data = _base_valid_payload()
        data["SECTION_1_BODY"] += _d1_svg() + _d1_svg().replace("d1-", "d9-")
        data["EMBEDDED_JAVASCRIPT"] = _valid_sim_js() + """
        (function() {
          var p1 = document.getElementById('d1-pkt-1');
          var x = 80;
          function tick() {
            x = (x + 3);
            if (x > 640) x = 80;
            p1.setAttribute('transform', 'translate(' + x + ', 59)');
            requestAnimationFrame(tick);
          }
          requestAnimationFrame(tick);
        })();
        """
        _, warnings = render_lesson._audit_animations_headless(
            data["SECTION_1_BODY"] + data["SECTION_3_BODY"],
            data["EMBEDDED_JAVASCRIPT"],
            render_lesson.shutil.which("node")
        )
        self.assertTrue(any("Frame-Rate Dependent" in w for w in warnings), warnings)

    def test_catches_occluded_drop_and_overtake_mismatch(self):
        data = _base_valid_payload()
        data["SECTION_1_BODY"] += _d1_svg() + _d1_svg().replace("d1-", "d9-")
        data["EMBEDDED_JAVASCRIPT"] = _valid_sim_js() + """
        (function() {
          var btnCalm = document.getElementById('d1-btn-calm');
          var btnChaos = document.getElementById('d1-btn-chaos');
          var status = document.getElementById('d1-status');
          var p1 = document.getElementById('d1-pkt-1');
          var p2 = document.getElementById('d1-pkt-2');
          var p2r = document.getElementById('d1-pkt-2-rect');
          var p3 = document.getElementById('d1-pkt-3');
          var p4 = document.getElementById('d1-pkt-4');
          var mode = 'calm', t = 0, last = performance.now();
          btnChaos.addEventListener('click', function() {
            mode = 'chaos';
            t = 0;
            status.textContent = 'Real Internet chaos: Router A drops #2; #3 takes a slower detour behind #4.';
          });
          function frame(now) {
            var dt = Math.min(100, now - last); last = now;
            t = (t + dt / 10000) % 1;
            function pos(age) { return 76 + Math.min(1, Math.max(0, age / 0.5)) * 560; }
            p1.setAttribute('transform', 'translate(' + pos(t) + ', 59)');
            if (mode === 'chaos' && t > 0.30) {
              var df = Math.min(1, (t - 0.30) / 0.25);
              p2.setAttribute('transform', 'translate(304, ' + (59 + df * 40) + ')');
              p2.setAttribute('opacity', String(Math.max(0, 1 - df)));
              p2r.setAttribute('fill', '#f43f5e');
            } else {
              p2.setAttribute('transform', 'translate(' + pos(t - 0.1) + ', 59)');
              p2.setAttribute('opacity', '1');
            }
            // #3 and #4 keep identical x speed so #4 never overtakes #3!
            p3.setAttribute('transform', 'translate(' + pos(t - 0.2) + ', ' + (mode === 'chaos' ? 110 : 59) + ')');
            p4.setAttribute('transform', 'translate(' + pos(t - 0.3) + ', 59)');
            requestAnimationFrame(frame);
          }
          requestAnimationFrame(frame);
        })();
        """
        _, warnings = render_lesson._audit_animations_headless(
            data["SECTION_1_BODY"] + data["SECTION_3_BODY"],
            data["EMBEDDED_JAVASCRIPT"],
            render_lesson.shutil.which("node")
        )
        self.assertTrue(any("Occluded Drop" in w for w in warnings), warnings)
        self.assertTrue(any("Overtake Timing Mismatch" in w for w in warnings), warnings)

    def test_catches_multiline_and_dynamic_svg_text_overflow(self):
        html = _d1_svg(recv_w=74)
        js = "var s = document.getElementById('d1-recv-sub'); s.textContent = '1, 4, 3 (gap!)';"
        issues = render_lesson._extract_svg_box_text_issues(html, js)
        self.assertTrue(any("1, 4, 3 (gap!)" in i for i in issues), issues)

    def test_ultimate_lesson_json_passes_full_audit(self):
        ult_json = "/Users/itsjeel01/Developer/system-design-ultimate/.system-design/lessons/.generated-tcp-vs-udp.json"
        if not os.path.isfile(ult_json):
            self.skipTest("Ultimate lesson payload not present")
        with open(ult_json, "r", encoding="utf-8") as f:
            raw = json.load(f)
        doc = render_lesson.LessonDocument.from_dict(raw)
        _, panes = doc.to_html_panes()
        data = {f"SECTION_{i}_TITLE": p["title"] for i, p in enumerate(panes, 1)}
        for i, p in enumerate(panes, 1):
            data[f"SECTION_{i}_BODY"] = p["body_html"]
        data["EMBEDDED_JAVASCRIPT"] = doc.embedded_javascript
        self.assertTrue(render_lesson.audit_lesson_payload(data, topic_id="topic.0.1.tcp-vs-udp", raw_data=raw))


if __name__ == "__main__":
    unittest.main()
