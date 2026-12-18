---
name: als-onboard
description: Guided agentic onboarding for Agentic Learning Studio. Performs 1-turn gap-aware intake, invokes als-curriculum-architect, confirms scope preview, compiles .learning-studio/, and calibrates pedagogy-profile.json.
compatibility: Universal (Antigravity, Claude Code, Cursor, Codex, Gemini CLI)
metadata:
  version: 5.1.0
  author: Jeel Patel
---

# `/als-onboard` — Guided Onboarding & BYOC Curriculum Architect

Transform any learner input (single topic, flat list, goal prompt, syllabus file, starter pack, or opt-in repo scan) into a **time-boxed, causally ordered `.learning-studio/` workspace** with a live scope preview before compilation.

## Execution Sequence

### Step 1: Deterministic Classification (0 Tokens)
If the learner provided text, a file path, or requested a repo scan, inspect it mechanically first via `ingest_curriculum_source.py`:
```bash
python3 skills/als/scripts/ingest_curriculum_source.py [--text "..." | --file <path> | --repo-scan --workspace <dir>] --output /tmp/als-seed.json
```
*(Or via CLI: `als init --inspect <text|file|.> --output /tmp/als-seed.json`.)*

If they requested one of the 17 bundled starter courses (`ai-ml-systems`, `backend-engineering`, `cloud-infrastructure`, `computer-networking`, `cybersecurity`, `data-engineering`, `databases-internals`, `dbms`, `dsa`, `frontend-engineering`, `language-internals`, `machine-learning-foundations`, `mobile-development`, `operating-systems`, `product-strategy`, `software-architecture`, `statistics-and-probability`; the retired id `algorithms-intuition` maps to `dsa`), note that compilation can use `skills/als/resources/starter-packs/<pack>.json` directly while still customizing `learner-profile.json` and `pedagogy-profile.json` (and the flagship 354-topic `system-design` syllabus compiles via `als init --starter system-design` or `--track full-mastery`; its four shorter cuts `system-design-fundamentals`, `low-level-design`, `high-level-design` and `mobile-system-design` compile the same way with `--starter <id>`).

### Step 2: Gap-Aware Intake (1 Turn Max)
Inspect the opening prompt and `~/.learning-studio/USER-INSTRUCTIONS.md`. Ask **only** for missing context across the 5 axes (using `AskQuestion` when multiple discrete choices remain, or crisp concise bullets):
1. **Immediate Goal (`immediateGoal`)**: `interview-oral` | `ship-project` | `deep-mastery` | `quick-unblock` | `exam-spec-deep-dive`
2. **Time Budget & Session Length (`timeEnvelope`)**: e.g., `right-now` / `weekend` / `sprint` / `open-ended` + `micro` (10–15m) / `focused` (25–30m) / `deep` (45–60m+)
3. **Prior Background & Skip List (`learnerBaseline`)**: familiarity level, known mental-model anchors, explicit topics to prune
4. **Learning & Closure Modality (`learningPreferences`)**: `visual-diagrams` | `code-first` | `narrative-essays` | `math-derivations` | `high-density-brief`; closure mode (`autonomous-reflection` | `socratic-probe` | `interview-grill` | `practical-micro-task` | `zero-gate-reading`)
5. **Custom Rules (Optional)**: saved to `.learning-studio/INSTRUCTIONS.md`

Persist `learner-profile.json` in `<ws-dir>/learner-profile.json`.

### Step 3: Curriculum Design (`als-curriculum-architect`) & 1-Step Preview
Invoke `als-curriculum-architect` with the seed bundle and `learner-profile.json` to author `.generated-curriculum.json`. Present a compact blueprint preview (Tiers, Clusters, Topic count, Total hours, Pruned items, Anchors) and ask for 1-step confirmation or quick adjustments before compiling.

### Step 4: Deterministic Compilation & Pedagogy Calibration
1. Compile idempotently into `.learning-studio/`:
   ```bash
   python3 skills/als/scripts/compile_curriculum.py \
     --generated <path-to-.generated-curriculum.json> \
     --workspace <workspace-root> \
     --learner-profile <workspace-root>/.learning-studio/learner-profile.json
   ```
   Register workspace cleanly via `manage-projects.py register ... --set-active`.
2. Invoke `als-pedagogy-analyzer` once to synthesize `<workspace-root>/.learning-studio/pedagogy-profile.json` from `learner-profile.json`, `manifest.json`, and `resolve_instructions.py`.
3. Immediately invite the learner into Topic 1 via `/als-teach` (or start Topic 1 right away if they already asked to begin).
