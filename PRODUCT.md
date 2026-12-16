# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Stack
static HTML/CSS, Vanilla JS (GitHub Pages) + Python 3.10+ local studio engine (`als`)

## Users
Software engineers, systems architects, students, and technical learners studying systems design or any technical/conceptual domain using AI coding agents (Antigravity, Claude Code, Cursor, Codex).

## Problem
Conventional AI chat interfaces suffer from context amnesia across sessions and model switches, flatten every topic into generic walls of Markdown, and let learners skim past prerequisite gaps without working through concrete mechanics or failure modes.

## Mechanism & Solution
**Agentic Learning Studio (`als`) v5.0** turns an AI coding agent into a persistent, repo-native learning workbench backed by `.learning-studio/` (with automatic fallback discovery for legacy `.system-design/` workspaces).

The control plane cleanly separates cognitive tutoring from mechanical state tooling:
- **4 Agentic Chat Commands**:
  1. `/als-onboard`: Compiles arbitrary seeds (single topic, syllabus file, URL, or goal/JD prompt) or any of 16 curated domain starter packs + flagship `system-design` pack into a time-boxed causal DAG (`tiers -> clusters -> topics`) and calibrates `pedagogy-profile.json`.
  2. `/als-teach [topic] [--brief | --full-depth]`: Resolves multi-layer custom instructions (`INSTRUCTIONS.md` + global rules + profile + telemetry drift) via `analyze_pedagogy.py`, crafts an offline interactive HTML lesson using one of 6 epistemic widget classes, and audits every build via `render-lesson.py --audit-only`.
  3. `/als-complete [proof]`: Runs conversational trade-off verification, appends a domain-adaptive record to `MASTERY-LOG.md`, synthesizes personal study notes, schedules SM-2 spaced-repetition cards, advances `CURSOR.md`, and commits a local Git checkpoint.
  4. `/als-review`: Walks due SM-2 cards, diagnoses recall gaps, and highlights weak invariants without modifying `CURSOR.md`.
- **7 Mechanical CLI Commands (`als`)**: `init`, `dashboard`, `status`, `projects`, `rollback`, `export` (`obsidian` / `anki` / `static-course`), and `update`.

Supported by a local command center (`als dashboard` on `http://localhost:8420`) with a live lesson viewer, highlight annotations, SM-2 revision deck, `MASTERY-LOG.md` browser, Markdown notes editor, and 7 designer themes (`slate-clean`, `editorial-paper`, `midnight-neon`, `nordic-frost`, `warm-amber`, `solarized-ink`, `forest-zen`) + 3 typography presets.

## Core Surfaces
1. Landing / Product Showcase (`index.html`): Technical showcase of the `.learning-studio/` architecture, BYOC + 16 domain packs + flagship Systems syllabus, living cursor, adaptive interactive widgets, and cross-agent installer.
2. Flagship 50-Cluster Systems Syllabus Browser (`curriculum.html`): Interactive filterable catalog across the 5 engineering tiers of `pack:system-design` (354 topics) with real-time search, collapsible tiers, and local progress persistence.

## Non-Negotiable Commitments
- 100% local and file-based (`.learning-studio/`); zero cloud lock-in, zero external SaaS/database dependencies, zero CDN runtime reliance in generated HTML lessons.
- Grounded in causal mechanics and honest constraint trade-offs across domains.
- Zero AI marketing slop: clean typographic hierarchy, strict WCAG AA contrast, zero ghost/glow clutter.
- Lossless updater (`update.sh` / `als update`): Refreshing skills and binaries never overwrites user learning state, notes, highlights, mastery logs, or custom theme settings.
