---
name: als-complete
description: Complete topic sign-off with self evaluation, record mastery (ADR / derivation-card / pattern-card / mechanism-card / case-rubric in MASTERY-LOG.md), update CX telemetry, and compile active-learning notes in Agentic Learning Studio.
argument-hint: "[evidence]"
compatibility: Universal (Antigravity, Claude Code, Cursor, Codex)
metadata:
  version: 5.0.0
---

# /als-complete — Topic Sign-Off & Active-Learning Note Synthesis

Verify closure per the topic's active `verificationMode` (autonomous reflection, Socratic probe, interview grill, practical micro-task, or zero-gate reading — from `.crafting-directive-<slug>.json`), tick off the topic, advance `CURSOR.md`, record mastery in `MASTERY-LOG.md` (legacy `DECISIONS.md` ADRs preserved for pre-v5 system-design workspaces), append CX telemetry, and compile discussion-synthesized study notes. `<ws-dir>` below is `.learning-studio/` (v5.0) or legacy `.system-design/`. Learners conclude on their terms once they have internal closure.

## Strict Active Project Context Isolation Invariant

- **ZERO EXTERNAL PROJECT CONTEXT**: Record and verify sign-off strictly within the active project workspace (`<ws-dir>/CURSOR.md`, `<ws-dir>/MASTERY-LOG.md`, `<ws-dir>/CURRICULUM.md`, `notes/`).
- Never pull context or reference external projects in `~/.system-design-studio/projects/`. Treat every project as an independent, self-contained learning environment.

## Agentic Notes Pipeline (Crafter ➔ Auditor ➔ Deterministic Markdown Render)

When `autoGenerateNotes` is enabled, notes are authored agentically rather than mechanically:
1. **`als-notes-crafter` (Subagent)**: Synthesizes the topic context, the lesson's key glossaries, the user's self-evaluation answers, saved highlights (`<ws-dir>/highlights/`), any existing manual notes in `notes/`, all additional discussions since `/als-teach`, `INSTRUCTIONS.md ## Study Notes`, and prior adaptiveness history (`<ws-dir>/notes-adaptiveness.json`). Writes `<ws-dir>/.generated-note-<slug>.json` and appends an adaptiveness decision entry to `<ws-dir>/notes-adaptiveness.json`.
2. **`als-pedagogy-auditor` (Notes Audit Mode)**: Check #0 (custom instructions incl. Study Notes section) first, then audits `<ws-dir>/.generated-note-<slug>.json` against topic context, user context, `<ws-dir>/notes-adaptiveness.json`, zero learning-process leakage, decorative-only highlight colors, and future-safety.
3. **`generate-notes.py` (Deterministic Renderer)**: Once `als-pedagogy-auditor` returns `APPROVED`, `advance-cursor.py --notes-data-file <ws-dir>/.generated-note-<slug>.json` deterministically compiles the signed-off JSON into clean Markdown under `notes/` (domain-gated fallbacks: systems heuristics only for `pack:system-design`).

## Mandatory Architectural Invariants

1. **SELF EVALUATION & CLOSURE (CONCLUDE ON YOUR TERMS)**:
   - You MUST inspect `<ws-dir>/CURRICULUM.md` for the active topic's tick-off requirement (`— *Tick off when:*`).
   - Confirm that the learner has achieved internal closure and articulated the physical invariants and trade-offs.
   - Learners conclude on their terms: once they have clarity and confidence in the trade-offs, approve the sign-off and seal the record into Git.

2. **CONTEXTUAL, FRICTIONLESS, FUTURE-SAFE NOTE GOVERNANCE**:
   - Notes MUST read as clean, direct technical reference documents built for effortless re-reads months later—never leaking meta-commentary about the learning/study process.
   - Highlight colors (`yellow`, `emerald`, `cyan`) are purely decorative—never assign semantic meanings to colors.

## Execution Sequence

1. **Verify Evidence & Closure**:
   - Ensure the learner has addressed the core tick-off criterion from `CURRICULUM.md` and reached internal closure.

2. **Invoke `als-notes-crafter` (when `autoGenerateNotes` is enabled)**:
   - Pass the active topic ID, self-evaluation answers, any post-`als-teach` discussions from chat, and instruct it to read `<ws-dir>/highlights/`, any existing manual note in `notes/`, `<ws-dir>/lessons/.generated-<slug>.json`, `<ws-dir>/INSTRUCTIONS.md` (`## Study Notes`), and `<ws-dir>/notes-adaptiveness.json`.
   - `als-notes-crafter` writes `<ws-dir>/.generated-note-<slug>.json` and logs its adaptiveness decision in `<ws-dir>/notes-adaptiveness.json`.

3. **Invoke `als-pedagogy-auditor` (Notes Audit Mode)**:
   - Audit `<ws-dir>/.generated-note-<slug>.json` against topic context, user context, `<ws-dir>/notes-adaptiveness.json`, zero leakage, and future-safety.
   - If `REVISIONS_REQUIRED`, route fixes back to `als-notes-crafter` until `APPROVED`.

4. **Execute State Advance & Deterministic Markdown Render**:
   ```bash
   python3 ~/.system-design-studio/skills/system-design-studio/scripts/advance-cursor.py \
     --instance-dir <ws-dir> \
     --complete-topic <topic-id> \
     --evidence "$ARGUMENTS" \
     --hypothesis "<core context / initial framing>" \
     --discussion-summary "<key boundary cases and edge cases explored>" \
     --turns-to-closure <chat-turns-to-closure> \
     --actual-minutes <elapsed-minutes> \
     --notes-data-file <ws-dir>/.generated-note-<slug>.json
   ```
   `advance-cursor.py` resolves the mastery format (`adr` / `derivation-card` / `pattern-card` / `mechanism-card` / `case-rubric`) from the pedagogy profile / domain pack, appends to `MASTERY-LOG.md` (legacy `DECISIONS.md` untouched), and records the CX telemetry event that drives future directive drift adjustments.
   ```

5. **Verify Generated Artifacts**:
   - Confirm `CURRICULUM.md` shows `[x]`.
   - Confirm `MASTERY-LOG.md` has a new record (or `DECISIONS.md` ADR in legacy system-design workspaces) and `experience-telemetry.json` gained a `topic_completed` event.
   - If auto-notes is enabled, confirm `notes/` contains the newly compiled study note: `[Open Study Note](file:///<path-to-note.md>)`. If disabled, remind learner that notes can be compiled manually on demand via `/als-notes`.
   - Note the atomic Git commit created in your local repository (`als(learn): complete ...`).
