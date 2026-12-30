---
name: als-complete
description: Verify mastery per verificationMode (als-sounding-board), author future-safe study notes (als-notes-crafter + auditor), record mastery in MASTERY-LOG.md, append CX telemetry, sync SM-2 revisions, and advance CURSOR.md idempotently.
argument-hint: "[evidence]"
compatibility: Universal (Antigravity, Claude Code, Cursor, Codex, Gemini CLI)
metadata:
  version: 5.3.3
---

# `/als-complete` — Mastery Verification, Telemetry & Note Synthesis

Close the active topic on the learner's terms once they reach conceptual clarity: verify per `verificationMode`, craft future-safe notes, record mastery in `MASTERY-LOG.md` (or legacy `DECISIONS.md`), append CX telemetry, sync `revisions.json`, and atomically advance `CURSOR.md` & `CURRICULUM.md`.

`<ws-dir>` resolves to `.learning-studio/` (v5.0) or legacy `.system-design/` within the active workspace only. Never read other workspaces under `~/.learning-studio/projects/`.

## Execution Sequence

### Step 1: Closure Verification (`als-sounding-board`)
1. Inspect `<ws-dir>/CURRICULUM.md` (`— *Tick off when:*`) and `.crafting-directive-<slug>.json` (`verificationMode`).
2. Unless `verificationMode` is `zero-gate-reading` or the learner has already clearly demonstrated the sign-off gate in `$ARGUMENTS` / chat, collaborate with `als-sounding-board` to help the learner verify core claims, numerical bounds, and edge cases without lecturing.

### Step 2: Agentic Study Notes Pipeline (when `autoGenerateNotes` is enabled)
1. **Invoke `als-notes-crafter`**:
   Read `<ws-dir>/lessons/.generated-<slug>.json`, `<ws-dir>/highlights/`, existing notes in `notes/`, `<ws-dir>/INSTRUCTIONS.md` (`## Study Notes`), `<ws-dir>/notes-adaptiveness.json`, plus self-evaluation answers and post-lesson discussions from chat. Author a cohesive v5.2 end-to-end conceptual mental model (`schema_version: "5.2"`, `mental_model_sections`) that weaves every highlight seamlessly with surrounding explanation (`highlights_integrated: true`) and selectively calls out **only** glossary terms that truly deserve it (typically 0–3) in-flow via `> [!NOTE]` callouts — never dump all lesson glossary words. Write `<ws-dir>/.generated-note-<slug>.json` and update `<ws-dir>/notes-adaptiveness.json`.
2. **Invoke `als-pedagogy-auditor` (Notes Audit Mode)**:
   Check #0 (`INSTRUCTIONS.md ## Study Notes`), mental-model cohesion (neither a lesson clone nor a disconnected bullet summary), technical/math parity, contextual highlight weaving, selective in-flow glossary callouts (no glossary spam), zero learning-process leakage, decorative-only highlight colors, and future-safety. Iterate until `APPROVED`.
3. **Update Generic Teaching Takeaways (`<ws-dir>/teaching-adaptiveness.json`)**:
   Distill **1–4 reusable, topic-agnostic teaching takeaways** from this topic's follow-up discussions and self-evaluation performance (e.g., missing foundational definitions, ungrouped edge-case lists, proof depth that clicked, misconceptions worth hitting earlier). Upsert idempotently by `topicId` inside `history[]` and deduplicate `genericTakeaways[]` (cap at the 15 highest-signal rules) so `analyze_pedagogy.py` injects them automatically into the next `/als-teach` directive. Strictly scoped to the active project — never mix across projects.

### Step 3: Idempotent State Advance & Compilation
Run `advance-cursor.py` (which updates `manifest.json`, `CURRICULUM.md`, `CURSOR.md`, `MASTERY-LOG.md` / `DECISIONS.md`, `experience-telemetry.json`, invokes `generate-notes.py`, syncs `revisions.json`, and creates an atomic Git checkpoint):
```bash
python3 skills/als/scripts/advance-cursor.py \
  --instance-dir <ws-dir> \
  --complete-topic <topic-id> \
  --evidence "<concise verified claim>" \
  --hypothesis "<learner's initial mental model>" \
  --discussion-summary "<key boundary cases & edge cases explored>" \
  --turns-to-closure <turns> \
  --actual-minutes <minutes> \
  --notes-data-file <ws-dir>/.generated-note-<slug>.json
```
*(Note: `advance-cursor.py` is strictly idempotent — re-running `--complete-topic` for an already completed topic will NOT duplicate `MASTERY-LOG.md` records, `evidence` entries, or `experience-telemetry.json` completion counters.)*

### Step 4: Clean Summary
Confirm:
- Topic ticked `[x]` in `CURRICULUM.md` & mastery record appended in `MASTERY-LOG.md`
- Clickable `[Open Study Note](file:///<abs-path-to-note.md>)` (when generated)
- Next active topic & forward hook from `CURSOR.md`, ready whenever the learner wants `/als-teach`.
