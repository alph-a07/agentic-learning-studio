---
name: als-curriculum
description: Inspect, customize, or reorder curriculum tracks, import BYO sources (topic, list, file, goal prompt), or splice prerequisite bridge topics in Agentic Learning Studio.
compatibility: Universal (Antigravity, Claude Code, Cursor, Codex)
metadata:
  version: 5.0.0
---

# /als-curriculum

Inspect active syllabus, navigate hierarchical topic codes, filter curated study tracks, import universal BYOC sources (single topic, flat list, messy syllabus, JSON/YAML/CSV, goal/JD prompt — see `/als-onboard`), or splice a prerequisite bridge topic mid-course. `<ws-dir>` is `.learning-studio/` (v5.0) or legacy `.system-design/`.

## Curriculum Taxonomy & Indexing Nomenclature

System Design Studio organizes systems engineering concepts into a deterministic, 3-level indexing structure:

```
Tier (e.g., Tier 0, Tier 1, Tier 2, Tier 3, Tier 4)
  └── Cluster Code (e.g., 0.1, 1.2, 2.3)
        └── Topic Index Code (e.g., 0.1.1, 1.2.3, 2.3.1)
```

### Canonical Tiers
- **Tier 0 — High-Level Design (HLD) Building Blocks** (`T0`): Transport protocols, database indexes & isolation, caching primitives, blob storage, async queues.
- **Tier 1 — Low-Level Design (LLD) & In-Process Architecture** (`T1`): Domain modeling, invariants & ownership, SOLID patterns, in-process concurrency, buffers & memory safety.
- **Tier 2 — High-Level Design (HLD) & Distributed Systems** (`T2`): Scalability, data partitioning, replication, consensus (Raft/Paxos), distributed transactions, coordination.
- **Tier 3 — Mobile & Offline-First Systems** (`T3`): Client state, local persistence, delta sync engines, CRDTs, battery & bandwidth invariants, offline queues.
- **Tier 4 — Production Architecture Reviews & Self Evaluations** (`T4`): Failure injection, trade-off analysis, self evaluation closure, ADR portfolio synthesis.

### Curated Study Tracks
When working with learners, offer curated focus tracks to simplify the 354-topic surface:
- **`full-mastery`**: All 50 clusters across Tiers 0–4.
- **`interview-sprint`**: 15 high-yield clusters (`0.1`, `0.2`, `0.3`, `0.4`, `0.5`, `1.1`, `1.2`, `1.3`, `2.1`, `2.2`, `2.3`, `2.4`, `2.5`, `2.7`, `2.10`).
- **`distributed-systems`**: Core infrastructure deep dive (Tiers 0 & 2).
- **`mobile-offline`**: Edge and client resilience deep dive (Tiers 0 & 3).

## Instructions

1. **Inspect active syllabus & living cursor**:
   - Read `<ws-dir>/CURSOR.md`, `<ws-dir>/manifest.json` (v5 `tiers[]` or legacy `curriculum.clusters[]`), and `<ws-dir>/CURRICULUM.md`. Report remaining time budget from `estimatedMinutes` when present.
   - Output active topic with its clean index code (e.g., `0.1.3: TLS handshake cost and session resumption`).
   - Present progress: verified count, cluster completion, and tier distribution.
2. **Handle direct topic code lookups**:
   - When a user supplies an index code (e.g., `/als-teach 0.1.1` or `/als-complete 2.1.3`), resolve it to its corresponding cluster code (`0.1`) and topic ID (`topic.0.1.tcp-vs-udp`).
3. **Handle track switching, BYOC import, or bridge splicing**:
   - Legacy track switch / prune (system-design pack workspaces):
     ```bash
     python3 ~/.system-design-studio/skills/system-design-studio/scripts/configure-curriculum.py \
       --track <interview-sprint|distributed-systems|mobile-offline|full-mastery> \
       --output-dir <ws-dir>
     ```
   - Universal BYOC import (any source shape — ingest, architect, compile):
     ```bash
     python3 skills/agentic-learning-studio/scripts/ingest_curriculum_source.py --file <syllabus.ext> --output .seed-bundle.json
     # als-curriculum-architect shapes .generated-curriculum.json, then:
     python3 skills/agentic-learning-studio/scripts/compile_curriculum.py --generated .generated-curriculum.json --workspace <ws-root>
     ```
     Legacy fast-path import also remains available: `import-curriculum.py --input <syllabus.md> --instance-dir <ws-dir> --auto-fix`.
   - Mid-course prerequisite bridge (learner hit a gap):
     ```bash
     python3 skills/agentic-learning-studio/scripts/compile_curriculum.py --workspace <ws-root> \
       --generated <ws-dir>/manifest.json \
       --splice-bridge --before-topic-id <topic-id> \
       --bridge-title "<gap concept>" --bridge-spec "<understand spec>" \
       --bridge-gate "<tick-off gate>" --bridge-minutes 15 \
       --bridge-epistemic-type <formal-math|procedural-code|mechanistic-systems|empirical-causal|conceptual-framework>
     ```
     (`--generated` is required by the compiler CLI; the current `manifest.json` is dataclass-compatible and serves as the regeneration source.) Splicing preserves all completed progress, repoints CURSOR active topic at the bridge, and checkpoints to Git. Refresh the pedagogy directive afterwards with `/als-profile recalibrate` if the bridge changes pacing.
