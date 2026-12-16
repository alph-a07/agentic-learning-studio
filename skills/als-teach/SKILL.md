---
name: als-teach
description: Deliver the next or specified interactive lesson artifact in Agentic Learning Studio (any domain). Resolves custom instructions + pedagogy profile into a per-topic crafting directive, delegates authoring/audit to als subagents, and compiles offline HTML deterministically.
argument-hint: "[topic] [--brief | --full-depth] [--instruct \"...\"]"
compatibility: Universal (Antigravity, Claude Code, Cursor, Codex)
metadata:
  version: 5.0.0
---

# /als-teach — Directive-Driven Interactive Lesson Engine

Deliver an immersive, first-principles lesson artifact for **any domain** (systems, code, math, empirical science, strategy) featuring the directive's widget class (fault-injection simulator, code workbench, parameter sandbox, case study, worked example, diagram), responsive diagrams, MathML, and collision-aware inline tooltips — in offline-safe interactive HTML deterministically compiled from structured causal JSON payloads.

**v5.0 pipeline (before delegation):**
```bash
python3 skills/agentic-learning-studio/scripts/resolve_instructions.py show --workspace <ws-root>   # 6-level custom instructions
python3 skills/agentic-learning-studio/scripts/analyze_pedagogy.py --topic-id <topic-id> --workspace <ws-root>
# -> <ws-dir>/.crafting-directive-<slug>.json  (word band, widget class, archetype, verification mode, resolved instructions, drift flags)
```
Pass that directive file to both subagents and to `render-lesson.py --directive-file`. If it reports drift flags with `autoAdjusted: true`, the directive already encodes the CX recalibration; if `driftScore` items are unadjusted, mention recalibration via `/als-profile recalibrate` in the delivery bridge. `--instruct "..."` is a turn-ephemeral custom instruction (precedence rank 1) — forward it verbatim into the directive resolution.

## Subagent Architecture & Agentic Efficiency

To ensure the highest cognitive quality without polluting coordinator dialog history, `/sds-teach` employs a specialized subagent topology where supported, with deterministic scripts handling mechanical rendering:

```
┌────────────────────────────────────────────────────────┐
│                   Coordinator Agent                    │
│   • Inline context resolution (active project only)    │
│   • Zero lecture in chat (strict 5-12 line bridge)     │
│   • Hypothesis-first dialogue prompt                   │
└───────────────┬────────────────────────▲───────────────┘
                │                        │
       1. Invoke (prompt)        3. Audit result (file path)
                │                        │
                ▼                        │
┌──────────────────────────────┐         │
│      als-lesson-crafter      │         │
│   • Visual-first ByteByteGo  │         │
│     diagrams & ambient SVGs  │         │
│   • Concise prose + callouts │         │
│   • 1-2 focused simulators   │         │
│   • Writes .generated-*.json │         │
└───────────────┬──────────────┘         │
                │                        │
       2. Audit payload on disk          │
                ▼                        │
┌──────────────────────────────┐         │
│     als-pedagogy-auditor     │─────────┘
│   • Adversarial math check   │
│   • Jargon order verification│
│   • Sign-off gate alignment  │
└──────────────────────────────┘
                │
         4. Compiled by deterministic script
                ▼
┌──────────────────────────────┐
│       render-lesson.py       │ ──► .learning-studio/lessons/<slug>.html
│   • Interactive HTML output  │ ──► Auto-stages to conversation brain
│   • Regex/AST verification   │
└──────────────────────────────┘
```

### Token-Efficiency & Architectural Pruning Rationale

To prevent token waste and latency degradation, tasks are partitioned strictly by cognitive ROI:
- **`als-lesson-crafter` (KEPT - LLM Subagent)**: High-ROI creative & causal authoring. Writes the visual-first JSON payload (diagrams, concise prose, callouts, tables, and the directive's widget) directly to `<ws-dir>/lessons/.generated-<slug>.json`, keeping large JSON payloads out of the coordinator's dialog context.
- **`als-pedagogy-auditor` (KEPT - LLM Subagent)**: High-ROI adversarial critique (Check #0 custom-instructions gate first). Prevents authoring confirmation bias by verifying math, term ordering, directive compliance, and gate alignment directly against the file on disk.
- **Pedagogy Resolver (0-token script)**: `analyze-pedagogy.py` (<15ms) compiles the per-topic directive from pedagogy-profile + topic metadata + resolved instructions + CX telemetry. Never re-derive teaching strategy in chat.
- **Context Analyzer (DROPPED - Inlined in Coordinator)**: Reading `CURSOR.md` and `settings.json` takes 5ms via `read_file`. Delegating to a subagent would waste ~3,000 tokens and 5s latency.
- **Content Renderer & Reviewer (DROPPED - Script-Automated)**: `render-lesson.py` compiles the interactive HTML lesson deterministically in <50ms with 0 token cost.
- **Notes & Revision Makers (DROPPED - Script-Automated)**: `compile-notes.py` and `update-revisions.py` handle disk formatting deterministically on sign-off with 0 token waste.

---

## Mandatory Architectural & Pedagogical Invariants

0. **STRICT ACTIVE PROJECT CONTEXT ISOLATION (ZERO CROSS-PROJECT LEAKAGE)**:
   - Under NO circumstances may any agent (coordinator or subagent) read, search, infer, or incorporate context, examples, history, notes, or code from other chats, workspaces, or projects in `~/.system-design-studio/projects/`.
   - All context MUST strictly come from the active project workspace: `<ws-dir>/CURSOR.md`, `<ws-dir>/CURRICULUM.md`, `<ws-dir>/MASTERY-LOG.md` (legacy: `DECISIONS.md`), `<ws-dir>/manifest.json`, `<ws-dir>/learner-profile.json`, `<ws-dir>/pedagogy-profile.json`, and `<ws-dir>/INSTRUCTIONS.md`, where `<ws-dir>` is `.learning-studio/` (v5.0) or legacy `.system-design/`. Resolve it once with `studio_paths.get_workspace_dir()` semantics and reuse the absolute path everywhere.
   - If the active project has zero completed topics, treat it as a pristine clean slate. Do NOT invent prior knowledge or import examples from external projects.

0b. **DETERMINISTIC FLAGSHIP GUARDRAILS & COORDINATOR DELIVERY SEPARATION**:
   - Flagship models (e.g. Claude 3.7 / 3.5 Sonnet, GPT-4o, Gemini 1.5 Pro) are STRICTLY FORBIDDEN from generating or outputting lesson text, summaries, or lectures in the coordinator chat turn.
   - The coordinator turn MUST be strictly a 5–12 line delivery bridge containing:
     1. Topic Title and Hierarchy (`Tier` -> `Cluster`)
     2. Clickable link to the delivered interactive lesson: `[Open Interactive Lesson (HTML)](file:///...)`
     3. The opening Hypothesis Dilemma / Self Evaluation prompt to invite the learner to explore the core dilemma and conclude on their terms once they achieve closure.
   - NEVER duplicate or summarize the lesson body in chat. The lesson belongs exclusively in the delivered artifacts.

---

## Mandatory Architectural & Pedagogical Invariants

1. **EXPLANATIONS OVER STATEMENTS ("THE EXPLAINER'S CONTRACT")**:
   - The reader must experience *getting explained → understanding*, never *read raw data → struggle to process → understand*. We do the reading, synthesizing, and cognitive heavy lifting for them to deliver direct, crystal-clear explanations.
   - Never just state that a mechanism exists or list its properties. Walk the reader step-by-step through *why* it was invented, the tangible friction engineers faced, the intuitive real-world mental model (non-leaky analogies), and what happens step-by-step under the hood.
   - **Answer Every Question Without Asking (WHY, WHEN, WHAT, WHERE, HOW)**:
     - **WHY**: Why does this physical dilemma or engineering problem exist?
     - **WHEN**: When in real-world scale, traffic, or failure conditions does this mechanism matter?
     - **WHAT**: What concrete data structure, packet layout, or protocol shape does it take?
     - **WHERE**: Where in the stack does it live (OS kernel buffer, user space process, network wire, client)?
     - **HOW**: How does it execute step-by-step, and how does it fail under stress?

2. **FRICTIONLESS VOCABULARY & ZERO UNEXPLAINED NICHE DROPS**:
   - **Accessible Everyday Language**: Use simple, commonly used engineering vocabulary. Ban pompous, archaic, or hyper-academic words (e.g. do NOT use *unambiguous* — use *clear* or *exact*; do NOT use *virtue* — use *advantage* or *benefit*; do NOT use *obsolete* — use *outdated* or *replaced*; do NOT use *catastrophic* — use *severe*, *critical*, or *total failure*; avoid *inexorable*, *herculean*, *tapestry*, *plethora*, *myriad*).
   - **Zero Unexplained Niche Name-Dropping**: NEVER casually drop niche technical words, hardware components, or protocols briefly without explaining them (e.g. throwaway mentions of *BGP convergence flaps*, *optical repeaters*, *chromatic dispersion compensators*, *silicon static RAM (SRAM) queues*).
   - **The Explainer's Law**: If a concept is introduced, explain it immediately on the spot (or unpack it via an inline jargon tooltip). If it is not going to be explained, or is not essential to the core causal mechanism, **OMIT IT ENTIRELY**. Never use vanity jargon drops.

3. **EDITORIAL COHESION & VOICE ("TOP-TIER TECH ESSAY / SUBSTACK VIBE")**:
   - The artifact MUST NOT read or look like a dry API reference, cold wiki page, or RFC manual.
   - It MUST read like an acclaimed, beautifully written engineering deep-dive essay (Dan Luu / Bartosz Ciechanowski / Julia Evans vibe): conversational yet rigorous, narrative-driven, connecting each puzzle piece into one overarching architectural story.
   - Use engaging section narratives, smooth conceptual transitions, and authorial guidance (*"Let's pause here, because this is where everyone gets tripped up...", "Wait, why couldn't we just...?"*).

4. **MANDATORY JARGON UNPACKING AS INLINE TOOLTIPS (ZERO ORPHANED BUZZWORDS)**:
   - Readers must NEVER have to leave the page or open a search engine to look up an acronym or buzzword while reading.
   - Unpack domain acronyms, protocol keywords, and systems buzzwords (e.g. *Head-of-Line Blocking*, *Middlebox*, *Ossification*, *RTT*, *BDP*, *TCP 3-Way Handshake*, *4-Tuple*, *ALPN*, *Alt-Svc*, *P99*) primarily as **inline tooltips** (`<span class="jargon-tooltip-wrapper"><span class="jargon-inline-cue" onclick="toggleJargonTooltip(this, event)">Term</span><span class="jargon-popover-card">...</span></span>` or generated via `lesson_builder.build_jargon_tooltip(...)`) directly inside the sentence where the term appears.
   - This keeps the reading narrative fluid and unbroken, while providing a wide 80% popover on hover/click, automatically indexed into the HTML Glossary Drawer.
   - Plain English FIRST, systems label second: Describe the concept in intuitive everyday terms before stamping it with its formal technical term.
   - Eliminate melodramatic purple prose (*"blistering"*, *"into the void"*, *"worthless garbage"*); maintain a clear, authoritative, lucid tone.

5. **VISUAL-FIRST & CONCISE NARRATIVE INVARIANT (BYTEBYTEGO-STYLE CLARITY)**:
   - Replace walls of text with **clean SVG diagrams (`add_diagram`), pictorial contrast cards (`add_contrast_grid`), callouts, and scannable tables**, connected by **1–3 sentence** narrative beats.
   - **Ambient Animated Diagrams & Observable Speed Standard**: Strongly encourage **1–2 calmly animated SVG diagrams** with a single 2–3 state switcher (`Smooth` vs `Chaos`). All ambient SVG loops MUST run at a fixed **`~9–10 s` per full cycle** (`requestAnimationFrame` delta timing), and interactive simulators MUST dwell **`>= 400 ms` per step** (or `1,200–1,600 ms` per major failure/stall stage) so motion is effortlessly observable.
   - **Responsive SVGs & Zero Overflow**: Every SVG MUST scale cleanly (`viewBox` + `w-full max-w-full h-auto block`) inside `min-w-0` grid cards, with `.seg-group` wrapping and strict box sizing (`rectWidth >= chars * fontSize * 0.65 + 18`) so text labels never clip or collide.
   - **Directive Band (authoritative when a directive exists)**: `wordCountBand` + `maxParagraphWords` + `minVisualBlocks` from `.crafting-directive-<slug>.json`; `--brief` halves the band, `--full-depth` widens it. Legacy fallback without a directive: Standard ~650–1,500 words + `>= 2` visuals; Full-Depth ~1,200–2,200 words + `>= 3` visuals.

6. **THE DILEMMA-RESOLUTION & COGNITIVE CLOSURE LAW**:
   - Section 1 must introduce a tangible engineering friction/dilemma (e.g., Stop-and-Wait vs Blasting; synchronous disk writes vs durability; polling overhead vs idle connection limits).
   - Section 3 MUST formally resolve that dilemma step-by-step with concrete mechanics (e.g., sliding window, pipelining, WAL append, multiplexing). It is strictly forbidden to state that a protocol "conquers" a dilemma without teaching *how*.
   - Section 3 MUST explicitly derive what that resolution *costs* (e.g., Head-of-Line blocking stalls, memory buffers, cwnd backoff).

7. **PRUNING THE IRRELEVANT (LASER FOCUS ON CORE CAUSALITY)**:
   - Exclude trivia that increases cognitive load without serving the core topic. (e.g., Do not dissect 20-byte binary packet headers or list exotic TCP socket flags when teaching TCP vs UDP; focus laser-sharp on why reliability costs latency and why real-time media chooses UDP).

8. **STRICT 1:1 SIGN-OFF ALIGNMENT & SELF EVALUATION (CONCLUDE ON YOUR TERMS)**:
   - Section 5 is the **Self Evaluation Scenario**. It directly reflects the explicit `— *Tick off when:*` line for that topic from `CURRICULUM.md`.
   - Frame it as concluding on the learner's terms: once they have internal closure and clarity on the trade-offs, they can discuss or finalize their sign-off.
   - Never inject out-of-scope stretch scenarios requiring untaught advanced domain knowledge.

8. **REAL-WORLD PRODUCTION NUANCE (BEYOND NAIVE TRADEOFFS)**:
   - Never present naive caricatures of engineering solutions (e.g., claiming real-time media "just drops frames"). Teach the real production mechanisms: Jitter Buffers, Packet Loss Concealment (PLC), Forward Error Correction (FEC), and Selective NACKs.
   - Never claim a protocol "guarantees" physical properties it cannot control (e.g., "UDP guarantees low latency" ➔ clarify that UDP avoids kernel queue stalls, but cannot alter physical network transit times).

9. **ARTICLE SELF-CONSISTENCY & FACTUAL RIGOR (AUDITING THE ARTICLE AGAINST ITSELF)**:
   - **Derived Numbers Audit**: Recompute every derived calculation against physical formulas. Maintain exactly one running numerical example per article without shifting parameters.
   - **Example-to-Mechanism Coherence**: Ensure scenarios do not contradict mechanisms taught in the same piece (e.g., if secondary indexes require bookmark lookups, a range scan on a secondary index cannot claim to avoid clustered index reads unless explicitly modeled as a covering index).
   - **Scoped Claims (No Unhedged Absolutes)**: Ban unhedged absolutes (*"literally cannot"*, *"passes through all firewalls"*, *"guarantees zero latency"*, *"eliminated all stalls"*). State physical boundaries and real-world exceptions explicitly (e.g., enterprise middleboxes blocking UDP 443; in-stream ordering still holding in HTTP/3).
   - **Term Ordering Invariant**: Terms must never be referenced before their defining jargon card.
   - **Clean Browser-Native Unicode**: In HTML mode, render mathematical notation with clean Unicode (`O(log N)`, `≈ 24`, `×`, `≤`) rather than uncompiled LaTeX tokens (`$O(1)$`, `\approx`).
   - **Label & Identifier Coherence**: Stream numbers, IDs, and labels must match 1:1 across prose, diagrams, and simulators (e.g., adhering to protocol standards such as HTTP/2 client-initiated streams being odd-numbered).
   - **Self-Contained Sign-Off Prompts**: Challenges must be fully answerable from the lesson's taught concepts, or explicitly marked as `[Stretch Exploration]`.

10. **STRICT PROHIBITION OF GENERIC BOILERPLATE**:
   - You MUST NOT deliver abstract or mad-libs template text (such as *"The system maintains dual kernel/storage states"*).
   - Every lesson MUST be deeply grounded in the physical reality of the topic: exact protocol headers, byte sizes, physical network propagation limits, kernel queue boundaries, OS socket syscalls, and hardware invariants.

10. **FOCUSED WIDGET & AMBIENT ANIMATED DIAGRAM CONTRACT (HTML MODE)**:
   - Keep the canvas calm: deliver **1 flagship interactive widget** in Section 3 (2 max across the lesson), avoiding noisy multi-widget dashboards across every pane. Widget class comes from the directive (`fault-injection-simulator` only for mechanistic-systems/system-design pack; `code-workbench`/`parameter-sandbox`/`case-study`/`worked_example` nodes otherwise) — a packet-drop toggle is never required outside the system-design pack.
   - Pair it with **1–2 ambient animated SVG diagrams** (with 1 simple 2–3 state toggle) so concepts feel alive and effortless to follow, with opaque node shapes so moving tokens never cover labels.

11. **HYPOTHESIS-FIRST ACTIVE LEARNING GATE**:
   - In your initial chat response, you MUST prompt the learner for their working mental model before handing over the solution:
     *"Before we inspect the internal mechanics of [Topic], what is your initial intuition on [Concrete Dilemma]?"*
   - Capture their response in chat; this becomes Section 1 of their permanent active-learning study note upon sign-off.

12. **AUTOMATED PRE-FLIGHT QUALITY AUDIT (ZERO-REGRESSION GATEWAY)**:
   - Every compiled lesson artifact is audited automatically by `render-lesson.py`:
     1. Visual explanation coverage (`>= 2` SVG/diagram/pictorial blocks) & prose breathability (no `> 180`-word walls of text).
     2. Jargon unpacking density (`>= 3` jargon callouts/tooltips).
     3. Section 1 dilemma presence & Section 3 mechanical resolution.
     4. Curriculum sign-off gate alignment against `CURRICULUM.md`.
     5. DOM-to-JS coherence, headless JS syntax check, and rejection of melodramatic fluff or leaked template tokens.
     6. **Directive-relative audit** (`render-lesson.py --directive-file`): word band, paragraph/visual/jargon thresholds, and systems-lint gating follow the crafting directive and `domainPack`.

13. **SINGLE-SOURCE REPOSITORY ENGINE**:
   - Dispatch scripts located at `~/.system-design-studio/skills/system-design-studio/scripts/` (or repository-local scripts if working inside the studio repo).

14. **READ-ONLY STUDIO ENGINE & ZERO-VCS LEAKAGE**:
   - The studio repository (`system-design-studio`) is an invariant software engine. You MUST NOT edit `render-lesson.py` or commit lesson content into the studio repository.
   - All authored lessons live exclusively in the learner's project instance (`<ws-dir>/lessons/`).
   - When generating custom lessons, author the structured payload (narrative prose, analogies, jargon unpackers, and tactile simulator) and pass it to `render-lesson.py` via `--data-file <json>` or `--data '<json>'` (or stdin). Never hardcode lessons into Python scripts.

15. **POST-EDIT REGRESSION & ORPHANED-TERM VERIFICATION PASS**:
   - After making any edit or refinement to a lesson artifact:
     1. **Audit Deleted or Renamed Explanatory Boxes**: Grep the entire lesson text for every technical term that was previously introduced in a removed, merged, or renamed card (e.g. sequential vs. random I/O, FCP). Ensure those terms are either restored with clear definitions or rephrased if left dangling without context.
     2. **Audit Protocol Notation Leakage**: Ensure notation or identifier conventions introduced for one protocol/version (e.g. odd-numbered stream IDs in HTTP/2) do not bleed backward or forward into adjacent discussions of different protocols (e.g. HTTP/1.1 pipelined requests, which lack stream IDs and must be numbered sequentially as #1, #2, #3).
     3. **Verify Tipping-Point & Arithmetic Thresholds**: Recompute any performance tipping points (e.g. query planner scan thresholds, bandwidth-delay products, or receive window limits) against physical hardware and network formulas, rather than asserting arbitrary cutoffs.

## 🚨 MANDATORY EXECUTION PROTOCOL: SUBAGENT DELEGATION & ZERO STATIC SERVING

When executing `/als-teach`:

1. **SUBAGENT INVOCATION IS REQUIRED**:
   - In Antigravity (and any environment where `invoke_subagent` is available in your tool set), you MUST invoke `als-lesson-crafter` via `invoke_subagent`.
   - You are STRICTLY FORBIDDEN from generating or compiling a lesson in the coordinator turn without delegating to `als-lesson-crafter`.
   - Never skip subagents to take a shortcut. The user expects full autonomous subagent collaboration.

2. **SECTION EXAMPLES ARE FOR CALIBRATION ONLY — NEVER SERVED DIRECTLY**:
   - The snippet files in `resources/examples/sections/*.json` and `resources/examples/ui-components.json` are SECTION-WISE REFERENCE BLUEPRINTS ONLY across diverse topics. They demonstrate dilemma formulation, simulator specifications, and inline tooltip mechanics.
   - You are STRICTLY FORBIDDEN from passing files in `resources/examples/` directly to `render-lesson.py`. `render-lesson.py` will actively abort with an error if you attempt to do so.
   - The lesson payload passed to `render-lesson.py` MUST be a freshly authored JSON payload created by `sds-lesson-crafter` that is personalized to:
     a) The user's active curriculum track (e.g. `full-mastery` vs `interview-sprint`).
     b) Topics already completed by this learner (building on them without re-explaining).
     c) Topics deferred with anchor notes (addressing known gaps).
     d) The learner's initial hypothesis on the central dilemma.
     e) Backward anchors and forward hooks in the curriculum chain.

## Execution Sequence

### Step 1: Inlined Context Resolution & Hypothesis Gate (Coordinator)
- **Target Topic & Full-Depth**:
  - Check `$ARGUMENTS` for `--full-depth` flag or user request for exhaustive internal depth.
  - Resolve topic ID from `$ARGUMENTS` (stripping flags) or read `activeFocus.topicId` from `.system-design/CURSOR.md`.
- **Curriculum Context**: Read `CURRICULUM.md` to extract:
  - Active Track name
  - Tier & Cluster name
  - Specific `— *Tick off when:*` sign-off condition
  - Backward anchor topic & forward hook topic
- **Learner Progress & History**: Read `.system-design/CURSOR.md`:
  - `completedTopics` (established mental models to build upon)
  - `deferredQueue` (known gaps or parked questions)
  - `examplesTaken` (established real-world metaphors to maintain continuity)
- **Reference Section Snippets**:
  - The subagent can inspect `~/.system-design-studio/skills/system-design-studio/resources/examples/sections/` and `ui-components.json` for component formatting and section tone calibration.
- **Directive Resolution (v5.0, before delegation)**:
  - Run `resolve_instructions.py` + `analyze_pedagogy.py` (see pipeline above); read the emitted `.crafting-directive-<slug>.json` and pass its path + parsed fields (archetype, word band, widget class, verification mode, analyzer rationale, `resolvedCustomInstructions`) into both subagent prompts. Forward any `--instruct "..."` argument as the turn-ephemeral instruction.
  - If `analyze_pedagogy.py` fails because `pedagogy-profile.json` is missing, fall back to legacy defaults and note that `/als-profile recalibrate` will populate the profile.
- **Learner Hypothesis Prompt**:
  - In your chat turn, prompt the learner for their initial working hypothesis on the topic's core dilemma before handing over the solution:
    *"Before we inspect the internal mechanics of [Topic], what is your initial intuition on [Concrete Dilemma]?"*

### Step 2: Mandatory Subagent Delegation (`als-lesson-crafter`)
- Call `invoke_subagent`:
  ```json
  {
    "TypeName": "als-lesson-crafter",
    "Role": "Directive-Driven Lesson Author",
    "Prompt": "<Comprehensive prompt containing topic details, domainPack/epistemicType, the FULL crafting directive JSON (archetype, wordCountBand, widgetClass, jargonTooltipPolicy, codeLanguage, verificationMode, resolvedCustomInstructions), completed topics (active project ONLY), and instructions to use lesson_builder.py incl. v5 nodes (add_worked_example/add_code_workbench/add_parameter_sandbox/add_case_study). Instruct subagent to write JSON directly to <ws-dir>/lessons/.generated-<slug>.json>"
  }
  ```
- The subagent crafts a completely fresh visual-first lesson payload (`add_diagram`, `add_contrast_grid`, concise prose beats, callouts, tables, and 1–2 focused simulators) using the shipped builder script (`from lesson_builder import LessonBuilder...`), unpacking jargons primarily as inline tooltips, and saves it directly to `.system-design/lessons/.generated-<slug>.json`.
- The subagent returns a concise status message with word count, file path, and the central dilemma.

### Step 3: Adversarial Pedagogical Audit (`als-pedagogy-auditor`)
- Invoke `als-pedagogy-auditor` pointing to `<ws-dir>/lessons/.generated-<slug>.json` and the crafting directive to verify Check #0 (custom instructions), derived math, term ordering, inline tooltip usage, 1:1 sign-off gate alignment, directive compliance (word band/widget/gate mode), **AND animated illustration / widget kinematics** (packet sequence order where applicable, visible failure drops in systems mode, detour overtaking, `requestAnimationFrame` delta timing, simulator RTT/step timing; unique DOM ids + scoped JS for v5 widgets).
- `als-pedagogy-auditor` MUST run `render-lesson.py --topic-id <topic-id> --data-file <json> --directive-file <directive-path> --audit-only` as a hard pre-flight gate; crafter amends the payload file on disk if any flaws or audit warnings are flagged until `APPROVED` (`--audit-only` exits `0`).

### Step 4: Deterministic Compilation (`render-lesson.py`)
- Compile via `render-lesson.py` (which emits the interactive HTML lesson artifact with tactile simulators and HUD, applies full-depth badges if requested, and syncs cursor status to `delivered`):
  ```bash
  python3 ~/.system-design-studio/skills/system-design-studio/scripts/render-lesson.py \
    --topic-id <topic-id> \
    --style <theme> \
    [--full-depth] \
    --directive-file <ws-dir>/.crafting-directive-<slug>.json \
    --data-file <project-dir>/<ws-dir>/lessons/.generated-<slug>.json
  ```

### Step 5: Clean Delivery Bridge (Coordinator)
- Deliver a concise 5–12 line response in chat (NEVER dump lecture text):
  1. Topic Title and Hierarchy (`Tier` ➔ `Cluster`)
  2. Clickable link to the interactive HTML lesson:
     - `[Open Interactive Lesson (HTML)](file:///<path-to-lesson.html>)`
  3. The Opening Hypothesis Dilemma / Self Evaluation prompt:
     *"Before we dissect the underlying mechanics, consider this core dilemma: [Concrete Dilemma from Lesson]. How would you approach this? Review the artifact and tactile simulator, and conclude on your terms when you have closure."*

---

### Universal Fallback (Only in runtimes without `invoke_subagent`)
If and ONLY IF running in a non-subagent CLI (e.g. vanilla terminal script runner):
1. The coordinator acts as both author and auditor sequentially.
2. Author the full custom JSON payload in-context following all 15 invariants.
3. Save the payload to `.system-design/lessons/.generated-<slug>.json`.
4. Compile with `render-lesson.py --data-file <path>`. NEVER point to `resources/examples/`.
