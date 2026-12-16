---
name: agentic-learning-studio
description: Master v5.0 skill for Agentic Learning Studio (als) — the universal adaptive learning studio for any domain. Guided BYOC onboarding, pedagogy analyzer with CX drift recalibration, multi-scope custom instructions, offline interactive lessons, spaced repetition, and exports. System Design is the flagship domain pack; all /sds-* commands remain working aliases.
compatibility: Universal (Antigravity, Claude Code, Cursor, Codex, Gemini CLI)
metadata:
  version: 5.0.0
  author: Jeel Patel
  license: MIT
---

# Agentic Learning Studio (`als`) — Universal Adaptive Learning

Any learner walks in with anything — a single urgent topic, a raw syllabus,
a job description, a multi-month mastery goal in any discipline — and gets a
bespoke studio: a time-boxed, causally ordered curriculum, lessons whose
pedagogy adapts to live experience, and custom instructions honored as
audited first-class rules. System Design (`pack:system-design`, the beloved
50-cluster / 354-topic roadmap) is the flagship domain pack; everything else
flows through Universal BYOC.

## Identity & Compatibility

- **CLI**: `als` (`bin/als`, plus `als.cmd` / `als.ps1` on Windows). `sds` remains a fully supported alias.
- **Workspace state**: `.learning-studio/` (v5.0). Legacy `.system-design/` workspaces resolve transparently (`studio_paths.py` dual-path) — no forced migration. `als migrate` upgrades in place when desired.
- **Global**: `~/.learning-studio/` (`USER-INSTRUCTIONS.md`, `settings.json`).
- **Commands**: primary `/als-*`; every `/sds-*` command remains a working alias.

## Command Catalog

| Command | Purpose |
|---|---|
| `/als-onboard [topic\|file\|prompt]` | Gap-aware 1-round intake → curriculum-architect preview → compile workspace → pedagogy analyzer |
| `/als-teach [topic] [--brief\|--full-depth] [--instruct "..."]` | Resolve instructions → analyze pedagogy → directive → crafter → auditor (Check #0) → offline render → 5–12 line bridge |
| `/als-complete [evidence]` | Verify per `verificationMode`, notes crafter + audit, MASTERY-LOG record, CX telemetry, SM-2 cards, Git checkpoint |
| `/als-instructions [add\|show\|global\|edit]` | Inspect/edit 6-level custom instructions (project `INSTRUCTIONS.md`, global `USER-INSTRUCTIONS.md`) |
| `/als-profile [recalibrate\|set ...]` | Show learner + pedagogy profile rationale; recalibrate mid-course |
| `/als-curriculum [view\|reorder\|prune\|bridge\|import]` | Inspect syllabus; splice prerequisite bridges; BYOC import/regenerate |
| `/als-review [--count N]` | 3–5 card SM-2 active-recall warmup from `revisions.json` |
| `/als-notes [topic]` | Clickable links to project notes / recompile on demand |
| `/als-dashboard [--port 8420]` | Localhost workbench: progress, notes editor, revisions, v5 APIs (pedagogy-profile, curriculum DAG, instructions, export) |
| `/als-status` | Cursor focus, time remaining, mastery count, active pedagogy mode |
| `/als-config [key] [value]` | `settings.json`: theme, typography preset, delivery channel, notes structure, domain pack |
| `/als-projects` / `/als-open` / `/als-delete` | Registry: list, switch, safely delete workspaces (all domains) |
| `/als-rollback` / `/als-update` | Atomic Git checkpoint rollback; zero-telemetry on-demand updater |

CLI equivalents: `als init|onboard|compile|instructions|dashboard|export|migrate`.
Exports (`als export` / `POST /api/export`): Obsidian vault (`[[wikilinks]]`),
Anki TSV, static HTML course.

## Execution Topology (Cognitive vs Mechanical Labor)

6 LLM subagents where supported (sequential single-agent fallback otherwise);
every mechanical step is 0-token Python:

- **Intake**: `ingest_curriculum_source.py` (multi-format normalizer) →
  `als-curriculum-architect` (DAG + time-budget) → `compile_curriculum.py`
  (deterministic CURRICULUM/manifest/CURSOR + Git checkpoint; `--splice-bridge`) →
  `als-pedagogy-analyzer` → `pedagogy-profile.json`.
- **Delivery**: `resolve_instructions.py` + `analyze_pedagogy.py` →
  `.crafting-directive-