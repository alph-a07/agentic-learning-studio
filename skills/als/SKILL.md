---
name: als
description: Agentic Learning Studio (als) — Universal adaptive learning studio for any domain. Purely agentic teaching backed by 6 specialized cognitive subagents, 6-level custom instructions, offline interactive HTML lessons, spaced repetition, and 7 strictly mechanical CLI utilities.
compatibility: Universal (Antigravity, Claude Code, Cursor, Codex, Gemini CLI)
metadata:
  version: 5.2.0
  author: Jeel Patel
  license: MIT
---

# Agentic Learning Studio (`als`) — Universal Adaptive Learning

Any learner walks in with anything — a single urgent topic, a rough outline, a syllabus file, a goal prompt, or a multi-month mastery roadmap — and gets a bespoke adaptive studio: a causally ordered curriculum, lessons calibrated to live telemetry and learning style, custom instructions enforced by an adversarial audit gate, and active-recall closure.

`pack:system-design` (50 clusters, 354 topics, quantitative calculators, failure-injection simulators) is the flagship bundled pack, also installable as four shorter courses (`system-design-fundamentals`, `low-level-design`, `high-level-design`, `mobile-system-design`); every other discipline flows through Universal BYOC and 17 bundled starter courses.

## Identity & Clean Break Architecture

- **Purely Agentic Teaching (4 Slash Commands)**:
  - `/als-onboard [topic|file|prompt]` — Gap-aware 1-round intake → curriculum architect → blueprint confirmation → workspace compilation → initial pedagogy calibration.
  - `/als-teach [topic] [--brief | --full-depth] [--instruct "..."]` — Resolve 6-level custom instructions + directive (`analyze_pedagogy.py`) → `als-lesson-crafter` → `als-pedagogy-auditor` (Check #0) → deterministic offline HTML compilation (`render-lesson.py`) → concise 5–12 line bridge + hypothesis dilemma.
  - `/als-complete [evidence]` — Verify mastery per `verificationMode` (`als-sounding-board`) → `als-notes-crafter` → `als-pedagogy-auditor` (Notes Audit) → idempotent state transition (`advance-cursor.py`), `MASTERY-LOG.md`, telemetry, SM-2 card sync, and Git checkpoint.
  - `/als-review [--count N]` — Project-pure 3–5 card SM-2 active-recall warmup from `revisions.json`.
- **Conversational Studio Actions (Zero Extra Slash Commands)**:
  - When the learner asks in natural conversation to inspect status, edit custom instructions (`.learning-studio/INSTRUCTIONS.md` or `~/.learning-studio/USER-INSTRUCTIONS.md`), update settings/themes, splice prerequisite bridges, view study notes, recalibrate pedagogy, or switch workspaces, handle it directly using the cognitive context + existing scripts rather than asking for removed slash commands.
- **Strictly Mechanical CLI (`als` — 7 Commands)**:
  - `als init [path]` (`--starter <pack> | --from <json> | --track <track> | --byo <md> | --inspect <text|file|.> | --migrate <.system-design>`)
  - `als dashboard [--port 8420]`
  - `als status [path] [--verify] [--json]`
  - `als projects [list | switch <id> | delete <id> | notes [id]]`
  - `als rollback [--list | --steps N | --id <id> | --dry-run]`
  - `als export --format <obsidian|anki|static-course> --out <path>`
  - `als update [--check]`

## Execution Topology (Cognitive vs Mechanical Labor)

- **Workspace State**: `.learning-studio/` (`manifest.json`, `settings.json`, `learner-profile.json`, `pedagogy-profile.json`, `experience-telemetry.json`, `INSTRUCTIONS.md`, `CURSOR.md`, `CURRICULUM.md`, `MASTERY-LOG.md`, `revisions.json`, `highlights/`, `lessons/`). Legacy `.system-design/` workspaces continue resolving via `studio_paths.py` and can be upgraded anytime with `als init --migrate .system-design`.
- **6 Specialized Subagents** (sequential single-agent fallback when subagent invocation isn't available):
  1. `als-curriculum-architect` — Prerequisite DAG + time-budget curriculum compilation.
  2. `als-pedagogy-analyzer` — Initial strategy synthesis & CX-drift recalibration (`pedagogy-profile.json`).
  3. `als-lesson-crafter` — Directive-driven visual-first AST authoring (`lesson_builder.py`).
  4. `als-pedagogy-auditor` — Check #0 custom instructions + math, DOM/JS, animation, & notes quality gate.
  5. `als-sounding-board` — Verification-mode closure partner (autonomous reflection / Socratic / grill / micro-task).
  6. `als-notes-crafter` — Future-safe study notes synthesis honoring highlights, manual notes, & discussions.
- **0-Token Mechanical Engine** (`skills/als/scripts/` or `~/.learning-studio/skills/als/scripts/`):
  `ingest_curriculum_source.py`, `compile_curriculum.py`, `resolve_instructions.py`, `analyze_pedagogy.py`, `render-lesson.py`, `advance-cursor.py`, `generate-notes.py`, `update-revisions.py`, `export_studio.py`, `serve-dashboard.py`, `sync-status.py`, `verify-instance.py`, `manage-projects.py`, `git-checkpoint.py`.

## Safety Invariants (Non-Overridable)

1. **Active Project Isolation**: Never read or import examples, telemetry, or notes from another project in `~/.learning-studio/projects/`.
2. **No Lecture Dumping in Chat**: Lessons belong inside offline compiled HTML artifacts (`render-lesson.py`); chat stays a crisp conversational bridge + active inquiry.
3. **Check #0 Precedence**: Custom instructions override default length (250–6,000 words), tone, code language, widget class (including `none-calm-reader`), note headings, and verification mode (`zero-gate-reading`), while NEVER compromising active-project isolation, valid AST/JSON, DOM/JS coherence, or atomic file/Git writes.
4. **Idempotency**: Re-running compilation, bridge splicing, curriculum verification, cursor advancement, or note generation for the same topic never duplicates log records, telemetry counters, or note sections.
