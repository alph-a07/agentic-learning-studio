---
name: als-teach
description: Deliver the active or requested interactive lesson artifact in Agentic Learning Studio (any domain). Resolves 6-level custom instructions + pedagogy directive, delegates authoring & Check #0 audit to als subagents, compiles offline HTML deterministically, and opens hypothesis-first inquiry.
argument-hint: "[topic] [--brief | --full-depth] [--instruct \"...\"] [--refresh]"
compatibility: Universal (Antigravity, Claude Code, Cursor, Codex, Gemini CLI)
metadata:
  version: 5.3.1
---

# `/als-teach` — Purely Agentic Lesson Craft & Offline Delivery

Deliver a deep, causal, visual-first lesson for the active or requested topic in **any domain**, strictly respecting the active project's pedagogy profile and 6-level custom instructions, compiled offline into `.learning-studio/lessons/<slug>.html` (or legacy `.system-design/lessons/<slug>.html`).

## Step 1: Deterministic Workspace, Instructions & Directive Resolution
Resolve `<ws-root>` and `<ws-dir>` (`.learning-studio/` first, legacy `.system-design/` fallback). Never read files from external projects in `~/.learning-studio/projects/`.

Run the 0-token directive compiler (`skills/als/scripts/` or `~/.learning-studio/skills/als/scripts/`):
```bash
python3 skills/als/scripts/analyze_pedagogy.py \
  --topic-id <topic-id> \
  --workspace <ws-root> \
  [--brief | --full-depth] \
  [--instruct "<turn-ephemeral-instruction>"]
```
This resolves all 6 custom-instruction levels (`resolve_instructions.py`), telemetry CX drift flags, active-project `teaching-adaptiveness.json` takeaways, domain pack, epistemic type, word band, widget class, and verification mode into:
`<ws-dir>/lessons/.crafting-directive-<slug>.json`

If `--refresh` is NOT passed and `<ws-dir>/lessons/<slug>.html` + `.generated-<slug>.json` ALREADY exist with matching directive settings (idempotent re-entry), you may inspect/surface the existing lesson link directly without duplicating work unless `--instruct`, `--brief`, `--full-depth`, or explicit changes require re-authoring!

## Step 2: Cognitive Subagent Pipeline (Crafter → Auditor)
1. **Pose Initial Hypothesis Prompt (or capture it in chat)**:
   Ask for the learner's quick working mental model on the topic's central dilemma while/before delivering so their opening intuition feeds active learning.
2. **Invoke `als-lesson-crafter`**:
   Pass:
   - Topic metadata + `understandSpec` + `signOffGate` from `CURRICULUM.md` / `manifest.json` (the directive's `topicBrief` also carries the course-authored `misconception`, `realWorldExample`, and `calculator` when the course provides them)
   - Active-project `CURSOR.md` anchors (completed topics to build on, `deferredQueue`, `examplesTaken`, backward anchor, forward hook)
   - Path & full JSON of `<ws-dir>/lessons/.crafting-directive-<slug>.json` (including `teachingAdaptiveness.genericTakeaways` accumulated from prior topics in this project)
   - Instruct it to build the AST with `lesson_builder.py` (using v5 universal nodes matching `widgetClass`: `fault-injection-simulator`, `interactive-code-workbench`, `parameter-intuition-sandbox`, `step-through-execution-tracer`, `branching-scenario-simulator`, `diagram-only`, or `none-calm-reader`), save directly to `<ws-dir>/lessons/.generated-<slug>.json`, and return ONLY a 4-line status confirmation.
3. **Invoke `als-pedagogy-auditor` (Lesson Audit Mode)**:
   Audit `<ws-dir>/lessons/.generated-<slug>.json` against `.crafting-directive-<slug>.json` and `CURRICULUM.md`:
   - **Check #0**: 100% adherence to `resolvedCustomInstructions` (language, word bounds, tone, code language, widget class).
   - **Pedagogical & Technical Rigor**: Derived arithmetic accuracy, inline jargon unpacking, causal dilemma → resolution mechanics → cost, scoped claims, 1:1 `signOffGate` match.
   - **Mandatory Pre-Flight Audit Script**:
     ```bash
     python3 skills/als/scripts/render-lesson.py \
       --topic-id <topic-id> \
       --instance-dir <ws-dir> \
       --directive-file <ws-dir>/lessons/.crafting-directive-<slug>.json \
       --data-file <ws-dir>/lessons/.generated-<slug>.json \
       --audit-only
     ```
   Loop fixes with `als-lesson-crafter` until `APPROVED` and `--audit-only` exits `0`.

*(Universal single-agent fallback: in environments without subagent delegation, execute Step 2.2 and Step 2.3 sequentially with the same files and hard `--audit-only` gate. NEVER pass `resources/examples/` directly to `render-lesson.py`.)*

## Step 3: Deterministic Offline Compilation & Clean Delivery Bridge
Compile the verified JSON payload to standalone offline HTML:
```bash
python3 skills/als/scripts/render-lesson.py \
  --topic-id <topic-id> \
  --instance-dir <ws-dir> \
  [--full-depth] \
  --directive-file <ws-dir>/lessons/.crafting-directive-<slug>.json \
  --data-file <ws-dir>/lessons/.generated-<slug>.json
```
*(Note: omit `--style` unless explicitly overriding `settings.json` so the learner's workspace theme is honored automatically.)*

**Strict Delivery Separation (5–12 Line Chat Bridge Only)**:
- NEVER dump or summarize the full lesson essay inside chat.
- Output ONLY:
  1. **Topic Header**: `Tier` ➔ `Cluster` · **Topic Title**
  2. **Artifact Link**: `[Open Interactive Lesson (HTML)](file:///<abs-path-to-html>)` (plus local workbench note if running `:8420`)
  3. **Drift / Adaptation Note** (only if `.crafting-directive-<slug>.json` flagged CX drift)
  4. **Opening Hypothesis Dilemma**: A concrete 1–2 sentence question inviting the learner to share their intuition before diving in — and reminding them they can conclude on their terms via `/als-complete` whenever ready.
