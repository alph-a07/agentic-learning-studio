---
name: als-onboard
description: Guided agentic onboarding for Agentic Learning Studio. Performs gap-aware deep context intake, surfaces course-specific starter defaults (overridable), invokes als-curriculum-architect, confirms scope preview, compiles .learning-studio/, and calibrates pedagogy-profile.json.
compatibility: Universal (Antigravity, Claude Code, Cursor, Codex, Gemini CLI)
metadata:
  version: 5.3.0
  author: Jeel Patel
---

# `/als-onboard` — Guided Onboarding & BYOC Curriculum Architect

Transform any learner input (single topic, flat list, goal prompt, syllabus file, starter pack, or opt-in repo scan) into a **context-grounded, time-boxed, causally ordered `.learning-studio/` workspace** with a live scope preview before compilation.

## Execution Sequence

### Step 1: Deterministic Classification & Starter-Pack Inspection (0 Tokens)
If the learner provided text, a file path, or requested a repo scan, inspect it mechanically first via `ingest_curriculum_source.py`:
```bash
python3 skills/als/scripts/ingest_curriculum_source.py [--text "..." | --file <path> | --repo-scan --workspace <dir>] --output /tmp/als-seed.json
```
*(Or via CLI: `als init --inspect <text|file|.> --output /tmp/als-seed.json`.)*

If they requested one of the 17 bundled starter courses (`ai-ml-systems`, `backend-engineering`, `cloud-infrastructure`, `computer-networking`, `cybersecurity`, `data-engineering`, `databases-internals`, `dbms`, `dsa`, `frontend-engineering`, `language-internals`, `machine-learning-foundations`, `mobile-development`, `operating-systems`, `product-strategy`, `software-architecture`, `statistics-and-probability`; the retired id `algorithms-intuition` maps to `dsa`):
- Load `skills/als/resources/starter-packs/<pack>.json` and read its `projectDefaults` (`pedagogy`, `instructions`, and course-specific `onboardingQuestions`).
- Summarize in 2–3 crisp lines how this course is configured out of the box (teaching style, explanation flow, visual approach, theme/verification), and make clear **every piece can be customized right now**.
- *(The flagship 354-topic `system-design` syllabus compiles via `als init --starter system-design` or `--track full-mastery`; its four shorter cuts `system-design-fundamentals`, `low-level-design`, `high-level-design` and `mobile-system-design` compile the same way with `--starter <id>`.)*

### Step 2: Deep, Gap-Aware Context Intake (1–2 Concise Turns Max)
Inspect the opening prompt and `~/.learning-studio/USER-INSTRUCTIONS.md` first — **never re-ask what the learner already told you**.

Gather only the missing high-signal context so lessons feel written *for this learner*, not filled into a template:
1. **Goal & Real Trigger (`immediateGoal`, `goalContext`, `learnerContext.whyNow`)**: Why learn this *now*? (e.g., interview loop, production incident, architecture redesign, university exam, shipping a feature, genuine mastery.)
2. **Real Work, Stack & Baseline (`learnerBaseline`, `learnerContext.currentWorkOrProjects`, `environmentOrStack`)**: What are they building or studying day-to-day? Familiarity level (`brand-new` | `adjacent-expert` | `intermediate-gaps` | `advanced-stress-test`), concrete mental-model anchors (`knownAnchors`), stack/language (`preferredCodeLanguage`), and topics to skip (`explicitSkips`).
3. **Time Budget & Session Rhythm (`timeEnvelope`)**: `time-boxed` / `deadline-driven` / `open-ended` + realistic session length (`10–15m` micro, `25–30m` focused, `45–60m+` deep).
4. **How They Want to Be Taught (`learningPreferences`)**:
   - Voice (`mentorVoice`): `side-by-side-mentor` | `pragmatic-staff-mentor` | `patient-professor` | `senior-peer` | `rigorous-examiner` | `concise-architect`
   - Ordering (`explanationFlow`): `adaptive-per-topic` (top-down or bottom-up per topic) | `top-down-code-first` | `bottom-up-first-principles` | `worked-example-first`
   - Depth (`depthPhilosophy`): `pretext-first-clarity` (plain-English setup before internals) | `concise-intuition` | `internals-first` | `practical-applied`
   - Visuals (`visualPolicy`): `contextual-only` | `minimal-paper` | `visual-forward` | `interactive-when-helpful`
   - Closure (`verificationPreference`): `autonomous-reflection` | `socratic-coach` | `tough-interviewer` | `hands-on-micro-task` | `zero-gate-reading`
5. **Friction & Anti-Preferences (`learnerContext.recurringFriction`, `antiPreferences`, `preferredAnalogies`)**:
   - Ask briefly: *"Anything you're tired of tutors doing (e.g., forced simulators, unmotivated internals, trivia), or analogies/domains that always click for you?"*
6. **Course-Specific Questions (Starter Packs Only)**:
   - Include the 2–3 tailored questions from the chosen starter pack's `projectDefaults.onboardingQuestions` when not already answered.

Use `AskQuestion` for discrete choices where helpful, plus one natural open question for real-world context/friction so the intake feels like a smart mentor getting oriented — not a bureaucratic form.

Persist the complete profile to `<workspace-root>/.learning-studio/learner-profile.json` (following `learner-profile-schema.json`). Record any extra explicit prose rules in `<workspace-root>/.learning-studio/INSTRUCTIONS.md` (preserving or refining the starter pack's seeded instructions).

### Step 3: Curriculum Design (`als-curriculum-architect`) & 1-Step Preview
- For BYOC / custom goals, invoke `als-curriculum-architect` with the seed bundle and `learner-profile.json` to author `.generated-curriculum.json`.
- For starter packs, use the pack JSON directly (pruning only explicit skips if requested).
- Present a compact blueprint preview:
  - Tiers, Clusters, Topic count, Total hours, Pruned items, Anchors
  - **Active Config Summary**: course-default style + learner overrides (voice, flow, depth philosophy, visual policy, verification mode, code language, anti-preferences)
- Ask for 1-step confirmation or quick tweaks before compiling.

### Step 4: Deterministic Compilation & Pedagogy Calibration
1. Compile idempotently into `.learning-studio/`:
   ```bash
   python3 skills/als/scripts/compile_curriculum.py \
     --generated <path-to-.generated-curriculum.json-or-starter-pack> \
     --workspace <workspace-root> \
     --learner-profile <workspace-root>/.learning-studio/learner-profile.json
   ```
   *(This automatically layers `studio baseline < starter-pack projectDefaults < learner-profile overrides` into `pedagogy-profile.json` and seeds `INSTRUCTIONS.md` with course + learner context.)*
   Register workspace cleanly via `manage-projects.py register ... --set-active`.
2. Invoke `als-pedagogy-analyzer` once to finalize `<workspace-root>/.learning-studio/pedagogy-profile.json` from `learner-profile.json`, `manifest.json` (including `courseMeta.projectDefaults`), and `resolve_instructions.py`.
3. Immediately invite the learner into Topic 1 via `/als-teach` (or start Topic 1 right away if they already asked to begin).
