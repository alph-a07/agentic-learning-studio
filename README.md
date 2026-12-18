<p align="center">
  <a href="https://alph-a07.github.io/agentic-learning-studio">
    <img src="docs/assets/logo-badge.svg" width="120" height="120" alt="Agentic Learning Studio Logo" />
  </a>
</p>

<h1 align="center">Agentic Learning Studio (<code>als</code>)</h1>

<p align="center">
  <strong>Turn your AI coding agent into a stateful, first-principles learning studio for any technical or conceptual domain.</strong>
</p>

<p align="center">
  <a href="https://agentskills.io"><img src="https://img.shields.io/badge/Agent%20Skills-Standard-059669?style=flat-square" alt="Agent Skills Standard" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-0ea5e9?style=flat-square" alt="License: MIT" /></a>
  <a href="README.md"><img src="https://img.shields.io/badge/Agents-Antigravity%20%7C%20Claude%20%7C%20Cursor%20%7C%20Codex-6366f1?style=flat-square" alt="Universal Agents" /></a>
  <a href="https://alph-a07.github.io/agentic-learning-studio"><img src="https://img.shields.io/badge/Docs-Live%20Site-10b981?style=flat-square" alt="Documentation" /></a>
  <a href="https://github.com/alph-a07/agentic-learning-studio"><img src="https://img.shields.io/github/stars/alph-a07/agentic-learning-studio?style=flat-square&logo=github&color=ffcc00&label=Star%20Repo" alt="GitHub Stars" /></a>
  <a href="https://github.com/sponsors/alph-a07"><img src="https://img.shields.io/badge/Sponsor-GitHub-ea4aaa?style=flat-square&logo=github-sponsors&logoColor=white" alt="GitHub Sponsors" /></a>
</p>

---

## Why Agentic Learning Studio?

Most technical study stops at static summaries or stateless chat threads that nod along to hand-waving explanations. When an architecture interview probes tail-latency amplification—or a compiler, database, ML loss curve, or product strategy trade-off breaks in practice—context resets wipe away what you thought you understood.

**Agentic Learning Studio (`als`) v5.1** runs inside your local repository with **Antigravity, Claude Code, Cursor, or Codex**. Originally built as System Design Studio (still the most complete course: the 50-cluster, 354-topic `system-design` pack), `als` now handles **any subject**—from a pasted syllabus, job description, or single urgent topic—via guided onboarding, standalone zero-CDN interactive HTML lessons, direct-manipulation widgets, conversational verification, and git-backed notes.

```text
  ┌─────────────────────────────────────────────────────────────────────────────┐
  │                                                                             │
  │   1. ONBOARD (/als-onboard)  ──► 2. TEACH (/als-teach)  ──► 3. COMPLETE     │
  │   Gap-Aware Curriculum &         Adaptive HTML Lessons      (/als-complete) │
  │   Pedagogy Calibration           & Live Widgets             Mastery Log &   │
  │                                                             Living Notes    │
  │                                                                             │
  └─────────────────────────────────────────────────────────────────────────────┘
```

---

## Core Architecture

### 1. Guided BYOC Onboarding & 17 Starter Courses
Start from a structured starter pack or Bring Your Own Curriculum (BYOC) from any URL, Markdown syllabus, PDF outline, or goal prompt:
- **System Design (`--starter system-design`)**: The most complete course, a 50-cluster, 354-topic syllabus (Network Transport, LLD, Distributed Infra, Mobile Sync, Production ADRs) plus focused interview/backend/mobile goal tracks.
- **System Design as four shorter courses**, cut from the same syllabus and each ending with the practice loop: `system-design-fundamentals` (50 topics), `low-level-design` (107), `high-level-design` (147) and `mobile-system-design` (89).
- **17 Starter Courses** of 128 to 140 topics each (roughly 55 to 76 hours), each covering its subject end to end and easy to trim or extend: `computer-networking`, `dbms`, `dsa`, `operating-systems`, `ai-ml-systems`, `backend-engineering`, `cloud-infrastructure`, `cybersecurity`, `data-engineering`, `databases-internals`, `frontend-engineering`, `language-internals`, `machine-learning-foundations`, `mobile-development`, `product-strategy`, `software-architecture`, and `statistics-and-probability`. Every topic ships a specific outcome, a sign-off check, the common misconception, and a real-world example.
- **Automatic Gap Bridging**: Compiles prerequisites into a 3-level causal DAG (`Tiers -> Clusters -> Topics`) and splices bridge topics automatically (`compile_curriculum.py --splice-bridge`) whenever a prerequisite gap surfaces.

### 2. Pedagogy-Driven Directive Engine & 6 Widget Classes
Before crafting any lesson, `analyze_pedagogy.py` resolves layered custom instructions (`INSTRUCTIONS.md` + user global rules + `pedagogy-profile.json` + live telemetry drift) into a deterministic directive selecting the epistemic archetype, word budget, MathML usage, verification style, and interactive widget:
- **Fault-Injection Simulator**: Toggle drops, skew, partitions, or retries and inspect buffer telemetry live.
- **Interactive Code Workbench**: Step-by-step execution trace, state inspector, and code stage switching.
- **Parameter Intuition Sandbox**: Direct slider manipulation with live plots and threshold readouts.
- **Branching Scenario Case Study**: Constrained decision trade-offs with side-by-side matrix review.
- **Worked Example Stepper & MathML Diagrams**: Step-revealed derivations and clean offline SVG schematics.

All compiled lesson HTML artifacts are **100% self-contained and offline** (zero external CDNs).

### 3. Inline Terminology Tooltips & Anti-Slop Pedagogy Gate
Essential technical terms are unpacked in place via collision-aware inline popovers—plain language first, formal term second—and every lesson passes an automated **Pedagogical Quality Audit** (`render-lesson.py --audit-only`) enforcing Check #0 instruction compliance, SVG label bounds, JavaScript DOM coherence, syntax checks, paragraph breathability, and causal anchors.

### 4. Active-Learning Notes, Mastery Log & Spaced Review
Completing a topic via `/als-complete` logs an entry in `.learning-studio/MASTERY-LOG.md` (domain-adaptive: ADR, derivation card, pattern card, mechanism card, or case rubric), synthesizes structured Markdown study notes into `<workspace>/notes/` (configurable via `settings.json`), schedules SM-2 spaced-repetition cards in `revisions.json`, advances `CURSOR.md`, and commits a local Git checkpoint.

### 5. Localhost Workbench (`als dashboard`)
Run `als dashboard` to open `http://localhost:8420`:
- Multi-project workspace switcher & starter pack creation modal
- Interactive Tier Quick-Jump roadmap, prerequisite DAG view, and bridged topic badges
- Standalone HTML lesson reader with live highlight annotations
- **7 Built-In Studio Themes** (`slate-clean`, `editorial-paper`, `midnight-neon`, `nordic-frost`, `warm-amber`, `solarized-ink`, `forest-zen`) + **3 Typography Presets**
- SM-2 Revision Mode flashcards, `MASTERY-LOG.md` viewer, live Markdown notes editor, and multi-format export (Obsidian, Anki TSV, Static Course)

---

## Quickstart

Requires Python 3.10+ and standard shell (`bash` / PowerShell). Zero external Python packages required.

### Step 1: Install Globally (Run Once)

```bash
# macOS / Linux:
curl -fsSL https://raw.githubusercontent.com/alph-a07/agentic-learning-studio/main/install.sh | bash

# Windows (PowerShell):
irm https://raw.githubusercontent.com/alph-a07/agentic-learning-studio/main/install.ps1 | iex
```

Auto-detects Antigravity, Claude Code, Cursor IDE, Codex, and `.agents`, installs the `als` skills, subagents, and CLI binary, and adds `als` to your `PATH`.

### Step 2: Initialize a Workspace

```bash
# Option A: Let /als-onboard interview you and design any curriculum in chat:
als init

# Option B: Compile a starter course or the System Design syllabus:
als init --starter system-design
# or:
als init --starter machine-learning-foundations

# Option C: Compile from a custom Markdown syllabus:
als init --byo path/to/syllabus.md
```

### Step 3: Learn & Open Workbench

Open your AI coding agent in the project directory:
1. Run `/als-onboard` *(if using bare `als init` or wanting a bespoke syllabus/pedagogy calibration)*
2. Run `/als-teach` to generate and open an interactive offline HTML lesson
3. Run `/als-complete` when ready to confirm mastery, log `MASTERY-LOG.md`, synthesize study notes, and advance
4. Run `als dashboard` anytime to browse all workspaces, notes, SM-2 cards, and rendered lessons on `http://localhost:8420` (or the next free port if 8420 is taken)

### Uninstall

From a repository checkout, remove the skills, subagents, chat commands, the `als` (and legacy `sds`) CLI and their PATH entries with:

```bash
bash uninstall.sh
```

Your learning projects are kept. To delete everything the skill created as well (every registered project's `.learning-studio/` workspace and notes, settings, instructions, the project registry and `~/.learning-studio`), add `--purge`:

```bash
bash uninstall.sh --purge
```

Add `--defaults` for non-interactive use.

---

## Clean-Break v5.0 Control Plane

### 4 Agentic Chat Slash Commands

| Command | Purpose |
| :--- | :--- |
| **`/als-onboard`** | Guided BYOC intake from a topic, syllabus file, or goal prompt -> causal DAG compilation + pedagogy profiling. |
| **`/als-teach [topic]`** | Resolves custom instructions + telemetry drift, crafts an interactive offline HTML lesson, and opens exploration. Pass `--brief` or `--full-depth` to override depth. |
| **`/als-complete [proof]`** | Runs conversational trade-off confirmation, writes `MASTERY-LOG.md` + study notes, schedules SM-2 flashcards, advances `CURSOR.md`, and checkpoints Git. |
| **`/als-review`** | Walks due SM-2 spaced-repetition cards from `revisions.json`, diagnoses recall gaps, and reports weak invariants without mutating `CURSOR.md`. |

Custom instructions (`INSTRUCTIONS.md`), workspace status, theme tweaks, prerequisite bridges, and note regenerations are handled **directly in chat**—just ask naturally.

### 7 Mechanical CLI Commands (`als`)

| Command | Purpose |
| :--- | :--- |
| **`als init [path]`** | Scaffolds `.learning-studio/` from `--starter <pack>`, `--track <track>`, `--from <json>`, `--byo <file>`, `--inspect <text\|file\|.>`, or `--migrate <.system-design>`. |
| **`als dashboard`** | Launches the localhost workbench on `http://localhost:8420`. |
| **`als status [path]`** | Prints active cursor, completion metrics, and runs workspace integrity verification (`--verify`). |
| **`als projects`** | Runs `list`, `switch <id>`, `delete <id>`, `notes [id]`, or `active` across registered workspaces. |
| **`als rollback`** | Restores `.learning-studio/` state safely from atomic checkpoints (`--list`, `--steps N`, `--id <id>`, `--dry-run`). |
| **`als export`** | Exports workspace lessons and notes (`--format <obsidian\|anki\|static-course> --out <path>`). |
| **`als update`** | Checks (`--check`) or applies on-demand studio updates without touching user state. |

### 6 Specialized Subagents

`als-curriculum-architect` &bull; `als-pedagogy-analyzer` &bull; `als-lesson-crafter` &bull; `als-pedagogy-auditor` &bull; `als-sounding-board` &bull; `als-notes-crafter`

---

## Workspace Layout (`.learning-studio/` + `<workspace>/notes/`)

```text
my-project/
├── .learning-studio/
│   ├── manifest.json               # Canonical v5 tiers -> clusters -> topics graph
│   ├── settings.json               # Active theme preset, typography, and notesDir config
│   ├── CURSOR.md                   # Living focus cursor & verified conceptual anchors
│   ├── CURRICULUM.md               # Human-readable syllabus checklist
│   ├── MASTERY-LOG.md              # Domain-adaptive proof records (ADR / Pattern / Derivation)
│   ├── INSTRUCTIONS.md             # Workspace custom pedagogy & formatting overrides
│   ├── learner-profile.json        # Learner intake baseline, budget, and modality preferences
│   ├── pedagogy-profile.json       # Calibrated widget/pacing defaults & epistemic overrides
│   ├── experience-telemetry.json   # Friction & pacing telemetry driving adaptive drift detection
│   ├── revisions.json              # SM-2 spaced-repetition schedule
│   ├── lessons/                    # Self-contained offline interactive HTML artifacts
│   └── highlights/                 # Saved inline passage annotations
├── notes/                          # Synthesized active-learning Markdown notes (`notesDir: "notes"`)
└── ...
```

*(Existing `.system-design/` workspaces continue to be discovered automatically.)*

---

## 7 Studio Themes & Typography

Configured via `settings.json` or live-switched inside the localhost workbench:

| Theme ID | Mode | Palette |
| :--- | :--- | :--- |
| **`slate-clean`** *(Default)* | Dark | Deep slate (`#0f172a`) with crisp blue telemetry accents. |
| **`editorial-paper`** | Light | Warm paper canvas (`#fbfbfa`) with ink contrast. |
| **`midnight-neon`** | Dark | Obsidian (`#05070c`) with cyan and mint neon accents. |
| **`nordic-frost`** | Dark | Polar slate (`#2e3440`) with frost teal highlights. |
| **`warm-amber`** | Dark | Espresso stone (`#1c1917`) with amber gold accents. |
| **`solarized-ink`** | Light | Daylight ivory (`#fdf6e3`) with solarized blue contrast. |
| **`forest-zen`** | Dark | Botanical dark slate (`#111c18`) with sage accents. |

Typography presets (`typographyPreset`): `technical-sans`, `editorial-serif`, `focus-readable`.

---

## Keeping `als` Updated

Updates are strictly **on-demand** with zero background telemetry and preserve all notes, progress, mastery logs, highlights, and custom instructions:

```bash
# Via CLI:
als update

# Or via universal updater:
curl -fsSL https://raw.githubusercontent.com/alph-a07/agentic-learning-studio/main/update.sh | bash
```

---

## Support & License

Agentic Learning Studio is free, local-first, and licensed under the [MIT License](LICENSE). Contributions are welcome—see [CONTRIBUTING.md](CONTRIBUTING.md) and [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).

<p align="left">
  <a href="https://github.com/sponsors/alph-a07"><img src="https://img.shields.io/badge/Sponsor%20on%20GitHub-ea4aaa?style=for-the-badge&logo=github-sponsors&logoColor=white" alt="Sponsor on GitHub" /></a>
  &nbsp;&nbsp;
  <a href="https://buymeacoffee.com/itsjeel01"><img src="https://img.shields.io/badge/Buy%20Me%20A%20Coffee-itsjeel01-FFDD00?style=for-the-badge&logo=buy-me-a-coffee&logoColor=black" alt="Buy Me A Coffee" /></a>
</p>
