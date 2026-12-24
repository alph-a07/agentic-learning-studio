---
name: als-onboard
description: Guided agentic onboarding for Agentic Learning Studio. Performs low-friction, comprehensive gap-aware context & preference intake, surfaces course-specific starter defaults (overridable anytime), invokes als-curriculum-architect, confirms scope preview, compiles .learning-studio/, and calibrates pedagogy-profile.json.
compatibility: Universal (Antigravity, Claude Code, Cursor, Codex, Gemini CLI)
metadata:
  version: 5.3.1
  author: Jeel Patel
---

# `/als-onboard` — Guided Onboarding & BYOC Curriculum Architect

Transform any learner input (single topic, flat list, goal prompt, syllabus file, starter pack, or opt-in repo scan) into a **deeply personalized, context-grounded, time-boxed `.learning-studio/` workspace** with minimal friction — while letting the learner tweak any preference later at any time.

## Execution Sequence

### Step 1: Deterministic Classification & Starter-Pack Inspection (0 Tokens)
If the learner provided text, a file path, or requested a repo scan, inspect it mechanically first via `ingest_curriculum_source.py`:
```bash
python3 skills/als/scripts/ingest_curriculum_source.py [--text "..." | --file <path> | --repo-scan --workspace <dir>] --output /tmp/als-seed.json
```
*(Or via CLI: `als init --inspect <text|file|.> --output /tmp/als-seed.json`.)*

If they requested one of the 17 bundled starter courses (`ai-ml-systems`, `backend-engineering`, `cloud-infrastructure`, `computer-networking`, `cybersecurity`, `data-engineering`, `databases-internals`, `dbms`, `dsa`, `frontend-engineering`, `language-internals`, `machine-learning-foundations`, `mobile-development`, `operating-systems`, `product-strategy`, `software-architecture`, `statistics-and-probability`; the retired id `algorithms-intuition` maps to `dsa`):
- Load `skills/als/resources/starter-packs/<pack>.json` and read its `projectDefaults` (`pedagogy`, `instructions`, and course-specific `onboardingQuestions`).
- Summarize in 2–3 crisp lines how this course is configured out of the box (voice, flow, depth style, visual approach, verification) and reassure the learner they can accept it as-is or change any piece now or later.
- *(The flagship 354-topic `system-design` syllabus compiles via `als init --starter system-design` or `--track full-mastery`; its four shorter cuts `system-design-fundamentals`, `low-level-design`, `high-level-design` and `mobile-system-design` compile the same way with `--starter <id>`.)*

### Step 2: Rich, Low-Friction Gap-Aware Intake (1–2 Quick Passes Max)
Inspect the opening prompt and `~/.learning-studio/USER-INSTRUCTIONS.md` first — **never re-ask what the learner already told you**, and **never make them type essays** to get great personalization.

Use `AskQuestion` for crisp multi-choice picks (prefilled with smart defaults so hitting Enter works!) plus **one** short optional free-text line for friction/context:
1. **Goal & Real Trigger (`immediateGoal`, `goalContext`, `learnerContext.whyNow`)**: Why learn this right now? (`deep-mastery` | `interview-oral` | `ship-project` | `quick-unblock` | `exam-spec-deep-dive` + optional 1-line trigger.)
2. **Time & Session Rhythm (`timeEnvelope`)**: Horizon (`open-ended` | `time-boxed` | `deadline-driven`) and realistic session length (`10–15m` | `25–30m` | `45–60m+`).
3. **Background, Stack & Skip List (`learnerBaseline`, `learnerContext.currentWorkOrProjects`, `environmentOrStack`)**:
   - Familiarity (`brand-new` | `adjacent-expert` | `intermediate-gaps` | `advanced-stress-test`)
   - Preferred language/stack for examples (`preferredCodeLanguage`, `environmentOrStack`)
   - Anything already second nature (`knownAnchors` — skip re-explaining!) or topics to skip (`explicitSkips`) — *all optional; don't force listing things from memory*.
4. **How You Want to Be Taught (`learningPreferences`)**:
   - **Voice (`mentorVoice`)**: `side-by-side-mentor` (1-on-1, warm, plain paper) | `senior-peer` | `pragmatic-staff-mentor` | `patient-professor` | `concise-architect` | `rigorous-examiner`
   - **Ordering (`explanationFlow`)**: `adaptive-per-topic` (top-down or bottom-up as fits) | `top-down-code-first` | `bottom-up-first-principles` | `worked-example-first`
   - **Depth & Pacing (`depthPhilosophy`)**: `pretext-first-clarity` (strict progressive disclosure — plain concept first, names/APIs/internals only *after* it clicks) | `concise-intuition` | `practical-applied` | `internals-first`
   - **Visuals (`visualPolicy`)**: `contextual-only` (default — no forced widgets) | `minimal-paper` (calm reading + rare static sketches) | `interactive-when-helpful` | `visual-forward`
   - **Closure (`verificationPreference`)**: `autonomous-reflection` | `socratic-coach` | `tough-interviewer` | `hands-on-micro-task` | `zero-gate-reading`
5. **What Frustrates You & Anti-Preferences (`learnerContext.recurringFriction`, `antiPreferences`, `preferredAnalogies`)** — *multi-select quick picks + optional line!* Offer common friction options so they can just tap:
   - Buzzwords, abbreviations, APIs, or decompiled internals shown *before* the concept is understood
   - Forced simulators, workbenches, or animated SVGs where plain text + code works better
   - Essay/blog-article tone instead of direct 1-on-1 teaching
   - Personal-codebase examples (prefer clean, self-contained examples)
   - Canned reality-check exercises / teaching to the test (prefer fresh unseen transfer checks or no quiz)
6. **Course-Specific Questions (Starter Packs Only)**:
   - Fold in any unanswered questions from `projectDefaults.onboardingQuestions` (keep total intake effortless — skip anything already covered!).

Persist the full profile to `<workspace-root>/.learning-studio/learner-profile.json` (matching `learner-profile-schema.json`). Write any explicit extra rules directly into `<workspace-root>/.learning-studio/INSTRUCTIONS.md` (preserving or refining the starter pack's seeded instructions).

### Step 3: Curriculum Design (`als-curriculum-architect`) & 1-Step Preview
- For BYOC / custom goals, invoke `als-curriculum-architect` with the seed bundle and `learner-profile.json` to author `.generated-curriculum.json`.
- For starter packs, use the pack JSON directly (pruning only explicit skips if requested).
- Present a compact blueprint preview:
  - Tiers, Clusters, Topic count, Total hours, Pruned items, Anchors
  - **Active Personalization Summary**: course-default style + learner overrides (voice, flow, progressive-disclosure depth, visual policy, verification mode, code language, anti-preferences)
  - Note clearly: *"You can adjust any of these later at any time — in chat, in `.learning-studio/INSTRUCTIONS.md` / `learner-profile.json`, or in `als dashboard` — and future lessons adapt automatically."*
- Ask for 1-step confirmation or quick tweaks before compiling.

### Step 4: Deterministic Compilation & Pedagogy Calibration
1. Compile idempotently into `.learning-studio/`:
   ```bash
   python3 skills/als/scripts/compile_curriculum.py \
     --generated <path-to-.generated-curriculum.json-or-starter-pack> \
     --workspace <workspace-root> \
     --learner-profile <workspace-root>/.learning-studio/learner-profile.json
   ```
   *(Layers `studio baseline < starter-pack projectDefaults < learner-profile overrides` into `pedagogy-profile.json` and seeds `INSTRUCTIONS.md` with course + learner context.)*
   Register workspace cleanly via `manage-projects.py register ... --set-active`.
2. Invoke `als-pedagogy-analyzer` once to finalize `<workspace-root>/.learning-studio/pedagogy-profile.json` from `learner-profile.json`, `manifest.json` (including `courseMeta.projectDefaults`), and `resolve_instructions.py`.
3. Immediately invite the learner into Topic 1 via `/als-teach` (or start Topic 1 right away if they already asked to begin).
