# Bring-Your-Own-Curriculum (BYO) & Skill Customization Guide

## Overview

Agentic Learning Studio ships with a flagship System Design course (354 topics across 50 clusters) and a catalogue of starter courses, but it is curriculum-agnostic. There are three ways to bring your own material:

| Path | You provide | Command |
| --- | --- | --- |
| **BYOT** (bring your own topic) | A subject or goal in plain words, e.g. "Rust async for backend engineers" | `/als-onboard Rust async for backend engineers` |
| **BYOC** (bring your own curriculum) | A syllabus, course outline, notes file, or repo | `/als-onboard path/to/syllabus.md` or `als init --inspect <file> --output seed.json` |
| **Structured Markdown** | A syllabus already in the format below | `als init --byo path/to/syllabus.md --title "My Course"` |

BYOT and BYOC go through `/als-onboard`, which classifies the source, proposes a prerequisite-ordered course, and compiles it once you approve. Structured Markdown skips the interview and imports deterministically.

---

## 1. Structured Markdown Syllabus

The importer enforces a 3-level taxonomy: **Tier (Level 1) > Cluster (Level 2) > Topic (Level 3) + Sign-Off Gate**.

### Syllabus Format Standard:
```markdown
# My Custom Engineering Curriculum

# Tier 1: Cloud-Native Resiliency & Service Meshes

## 1. [1.1] Service Mesh Architecture
- [ ] Envoy proxy architecture — thread model, listener filters, and clusters — *Tick off when: you can trace event loop dispatching without notes.*
- [ ] Mutual TLS (mTLS) — SPIFFE/SPIRE workload identities and session costs — *Tick off when: you can derive handshake overhead cold.*
- [ ] Circuit breaking & outlier detection — panic routing thresholds — *Tick off when: you can explain cascading failure mitigation cold.*

## 2. [1.2] Distributed Tracing & Telemetry
- [ ] Trace propagation — W3C TraceContext vs B3 headers — *Tick off when: you can contrast payload overhead and header injection.*

# Tier 2: Database Sharding & Global Coordination

## 3. [2.1] Consensus & Transactions
- [ ] Two-phase commit (2PC) vs Sagas — coordinator failure modes and compensation — *Tick off when: you can trace split-brain boundaries cold.*
- [ ] Raft leader leases — clock drift bounds and monotonic ticks — *Tick off when: you can derive lease safety invariants cold.*
```

### Import Command:
```bash
als init --byo path/to/my-syllabus.md --title "Cloud-Native Resiliency & Sharding"
```

To validate without writing anything, or to normalise a syllabus with missing tiers, clusters, or gates, call the importer directly:
```bash
python3 ~/.learning-studio/skills/als/scripts/import-curriculum.py --input my-syllabus.md --check-only
python3 ~/.learning-studio/skills/als/scripts/import-curriculum.py --input my-syllabus.md --instance-dir .learning-studio --auto-fix
```

The importer:
1. Validates the `Tier > Cluster > Topic` hierarchy with line-numbered diagnostics (or normalises it with `--auto-fix`).
2. Writes `.learning-studio/manifest.json`, `CURRICULUM.md` (with checkboxes), and `CURSOR.md` pointing at the first topic.
3. Scaffolds `.learning-studio/lessons/` and registers the workspace so `als dashboard` can open it.

---

## 2. Bring Your Own Flagship Domain

By default, the studio invents fresh fictional problems to prevent codebase leakage. However, if a learner or team wants all exercises grounded in their specific engineering vertical:

In `.learning-studio/CURSOR.md` and `manifest.json`:
```json
{
  "cursor": {
    "flagshipDomain": "High-Frequency Autonomous Drone Dispatch",
    ...
  }
}
```

When configured, the tutor anchors its primary traces and examples around that domain (e.g., flight telemetry, battery limits, packet loss over RF links) while selecting deliberate contrasting workloads (e.g., static financial ledgers) for comparison.

---

## 3. Customizing the HTML Lesson Simulator & Theme

All lesson artifacts are compiled from [`skills/als/resources/lesson-template.html`](../resources/lesson-template.html).

You can customize:
1. **Color Themes & Ramps**: Supports Graphite, Ink, or Warm ramps directly via CSS variables.
2. **Interactive Simulators**: Inject custom JavaScript state machines or canvas animations via the `{{EMBEDDED_JAVASCRIPT}}` and `{{SIMULATOR_CANVAS}}` slots.
3. **Custom Invariant Matrices**: Adapt the table headers and comparison columns for specialized domain concerns (e.g., P99.9 Latency vs Hardware Cost vs Energy Budget).

---

## 4. Packaging as an Antigravity Plugin

To distribute the skill inside your organisation:
1. Keep `plugin.json` at the repository root pointing at `skills/als`.
2. Install it in your agent environment:
   ```bash
   agy plugin add /path/to/agentic-learning-studio
   ```
3. Or publish it through your team's internal marketplace repository.
