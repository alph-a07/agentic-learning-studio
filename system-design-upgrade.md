# Agentic Learning Studio (`v5.0`) — Comprehensive Architecture & Upgrade Plan

> **Document Scope**: End-to-end product, pedagogical, and engineering blueprint for evolving **System Design Studio (`v4.4.1`)** from a domain-restricted distributed systems tutor into a universal, adaptive **Agentic Learning Studio (`v5.0`)** (`als`), while preserving 100% backward compatibility with existing System Design workspaces (`sds` / `.system-design/`).

---

## Table of Contents

1. [Executive Vision & Core Design Thesis](#1-executive-vision--core-design-thesis)
2. [Codebase Diagnosis: What `v4.4.1` Gets Right & Where It Is Locked In](#2-codebase-diagnosis-what-v441-gets-right--where-it-is-locked-in)
3. [Brand, Namespace, Pluggable Domain Packs & Backward Compatibility](#3-brand-namespace-pluggable-domain-packs--backward-compatibility)
4. [Target `v5.0` Agentic & Deterministic Execution Topology](#4-target-v50-agentic--deterministic-execution-topology)
5. [Pillar 1: Guided Onboarding & Universal BYOC Curriculum Generator + Formatter](#5-pillar-1-guided-onboarding--universal-byoc-curriculum-generator--formatter)
6. [Pillar 2: Dedicated Pedagogy & Delivery Analyzer](#6-pillar-2-dedicated-pedagogy--delivery-analyzer)
7. [Pillar 3: Multi-Scope Custom Instructions Engine](#7-pillar-3-multi-scope-custom-instructions-engine)
8. [Pillar 4: Product Polish, Universal AST, Offline Engine & Workbench `v5.0`](#8-pillar-4-product-polish-universal-ast-offline-engine--workbench-v50)
9. [Canonical `v5.0` Data Contracts & JSON Schemas](#9-canonical-v50-data-contracts--json-schemas)
10. [Complete Skill Command & CLI Catalog](#10-complete-skill-command--cli-catalog)
11. [File-by-File Implementation & Migration Inventory](#11-file-by-file-implementation--migration-inventory)
12. [Phased Rollout Plan, Test Suite Strategy & Open Decisions](#12-phased-rollout-plan-test-suite-strategy--open-decisions)

---

## 1. Executive Vision & Core Design Thesis

### Why Upgrade?
`system-design-studio` (`v4.4.1`) already solves the hardest structural flaws of conversational AI learning:
- **Context Amnesia** $\rightarrow$ Solved via a Git-backed living cursor (`CURSOR.md`), roadmap (`CURRICULUM.md`), and machine manifest (`manifest.json`).
- **Walls of Chat Markdown** $\rightarrow$ Solved via standalone, interactive HTML artifacts paired with a crisp 5–12 line chat delivery bridge.
- **Token Waste & Hallucinated Markup** $\rightarrow$ Solved by splitting **creative/adversarial cognition** (LLM subagents) from **mechanical compilation and verification** (`<50ms`, `0-token` Python scripts).
- **Passive Skimming** $\rightarrow$ Solved via inline jargon popovers, persistent text highlights, active closure gates, and future-safe reference note synthesis.

However, the current codebase fuses **universal learning mechanics** with **hardcoded distributed-systems assumptions** (mandatory packet-drop toggles, BGP/NVMe regex linters, ADR-only completion logs, rigid 3-level Markdown BYOC imports, and fixed prose lengths).

### The `v5.0` Thesis
An **Agentic Learning Studio** should allow any learner or team to walk in with *anything*—a single urgent topic (*"Understand Rust `Pin`/`Unpin` in 45 minutes"*), a raw syllabus dump, a job description, or a multi-month mastery goal in **any** discipline (Systems, Programming Languages, Machine Learning & Math, Algorithms, Economics, Law, Bioengineering, Product Strategy)—and experience a bespoke studio that:
1. **Extracts high-signal learner context effortlessly** (goal, time budget, prior background, reading/modality preferences) without interrogating what the user already stated.
2. **Generates and normalizes a time-boxed, causally ordered curriculum** into a deterministic hierarchy automatically.
3. **Dynamically selects the right teaching pedagogy, prose density, visual pacing, interactive widget class, and verification style**—and continuously adapts based on live customer experience (CX) signals.
4. **Honors explicit user & project Custom Instructions** as audited, first-class rules across every agent and script.

---

## 2. Codebase Diagnosis: What `v4.4.1` Gets Right & Where It Is Locked In

### Core Architectural Invariants to Preserve Unchanged
1. **100% Local, File-Backed & Private**: Zero external databases or cloud accounts; state lives in Git-friendly JSON, Markdown, and standalone HTML.
2. **Strict Active-Project Context Isolation**: Subagents read *only* the active workspace state—never leaking context across separate projects.
3. **"Setup Once, Pure Chat Thereafter"**: Learners never manually invoke internal Python scripts during study sessions.
4. **Dual-Mode Universal Agent Compatibility**: First-class subagent orchestration where supported (Antigravity, Cursor, Claude Code) with seamless single-agent sequential fallback where subagent delegation is unavailable.

### Six Concrete Domain Lock-Ins & Bugs Found in the `v4.4.1` Audit

| # | File & Location | Current Behavior / Bug Discovered | Why It Blocks an Agentic Learning Studio | `v5.0` Resolution |
| :--- | :--- | :--- | :--- | :--- |
| **1** | `skills/system-design-studio/scripts/render-lesson.py` (`L777–L1065`) | `audit_lesson_payload()` hardcodes regex checks for `BGP convergence flaps`, `NVMe`, `middlebox`, `HTTP/1.1`, `500 random page reads`, `FCP`, and **mandates a failure-injection toggle** (`drop\|fail\|corrupt\|partition\|stall...`) in Section 3. | Non-systems lessons (e.g., Linear Algebra, Rust Traits, Monetary Policy) fail or emit false warnings if they use a slider plot or code workbench instead of a packet-drop button. | Make `render-lesson.py` validate dynamically against `.crafting-directive-<slug>.json`; extract systems-specific lints into `domains/system_design.py`. |
| **2** | `skills/sds-teach/SKILL.md` (`L116`) vs. `agents/sds-lesson-crafter/AGENT.md` (`L60`) & `sds-pedagogy-auditor/AGENT.md` (`L61`) | **Internal prompt contradiction**: `sds-teach` asks for concise `~650–1,500` words, while `sds-lesson-crafter` and `sds-pedagogy-auditor` enforce `1,800–3,500` words! | Causes unnecessary revision loops between Crafter and Auditor, and prevents time-boxed micro-lessons (`400–700` words) or deep essays (`2,500+` words). | Remove hardcoded word/visual counts from static agent prompts; inject a single `wordCountBand` from `crafting-directive.json`. |
| **3** | `skills/system-design-studio/scripts/import-curriculum.py` (`L21–L195`) | Accepts **only** a pre-existing Markdown file strictly formatted as `# Tier N` $\rightarrow$ `## [Code] Cluster` $\rightarrow$ `- [ ] Topic — Spec — *Tick off when:*`. | Users bringing a single topic, unformatted bullet list, JSON/CSV, or raw goal prompt cannot start without hand-authoring strict syntax. | Build `/als-onboard` + `ingest-curriculum-source.py` + `als-curriculum-architect` + `compile-curriculum.py`. |
| **4** | `skills/system-design-studio/scripts/update-revisions.py` (`L28–L120`) | `DEFAULT_FOUNDATIONAL_REVISIONS` injects hardcoded TCP, QUIC, TLS 1.3, and LSM-Tree flashcards into `revisions.json`. | Pollutes custom BYOC courses (e.g., Python Data Science or Constitutional Law) with networking/database flashcards. | Gate default cards strictly behind `domainPack == "system-design"`; synthesize flashcards purely from the active project's verified artifacts. |
| **5** | `skills/system-design-studio/scripts/advance-cursor.py` (`L50–L95`) & `generate-notes.py` (`L102–L150`) | `log_adr_record()` hardcodes *"physical network/hardware boundaries, uncoordinated failure modes, and latency floors"* into `DECISIONS.md`; `generate-notes.py` uses `if "tcp" in t_lower ... elif "lru"` fallbacks. | Completion logs and fallback notes read nonsensically for non-infrastructure subjects. | Upgrade to domain-adaptive `MASTERY-LOG.md` (`adr`, `derivation-card`, `pattern-card`, `case-rubric`) and move systems note heuristics into `domains/system_design.py`. |
| **6** | `skills/system-design-studio/resources/lesson-template.html` (`L7`) | Loads `<script src="https://www.gstatic.com/antigravity/web/dev/tailwindcss.min.js"></script>`. | Breaks true offline rendering (`PRODUCT.md` commitment) and risks unstyled lessons in offline browsers or strict CSP webviews. | Bundle a self-contained, zero-CDN `resources/studio-core.css` (~18 KB) inlined at compile time by `render-lesson.py`. |

---

## 3. Brand, Namespace, Pluggable Domain Packs & Backward Compatibility

### Thought: Evolve Without Breaking Muscle Memory or Existing Repos
Existing users may already have `~/.system-design-studio/`, `sds` on `PATH`, and active `.system-design/` workspaces. `v5.0` introduces the clean domain-agnostic namespace while keeping legacy paths working transparently:

1. **Primary Identity**: **Agentic Learning Studio (`als`)**
   - **Primary CLI**: `bin/als` (`bin/sds` remains installed as a thin forwarding shim).
   - **Primary Workspace State Directory**: `.learning-studio/` (global registry/config at `~/.learning-studio/`).
   - **Dual-Path Resolution (`scripts/studio_paths.py`)**:
     - Checks `.learning-studio/` first; if absent and `.system-design/` exists in the directory tree, operates directly on `.system-design/` without forcing migration.
     - Optional `als migrate` command upgrades a `.system-design/` folder to `.learning-studio/` (schema `5.0`) cleanly in one Git commit if desired.
   - **Skill Commands**: Primary `/als-*` suite (`/als-onboard`, `/als-teach`, `/als-complete`, `/als-curriculum`, `/als-profile`, `/als-instructions`, `/als-review`, `/als-notes`, `/als-dashboard`, `/als-status`, `/als-projects`, `/als-config`, `/als-rollback`, `/als-update`) + lightweight `/sds-*` alias wrappers.

2. **Pluggable Domain Pack Architecture (`skills/agentic-learning-studio/domains/`)**
   - **System Design is Elevated, Not Deleted**: The beloved 50-cluster / 354-topic roadmap, its 5 goal tracks (`interview-sprint`, `distributed-systems`, `staff-architect`, `mobile-offline`, `full-mastery`), its 7 quantitative math calculators (`calculate_bdp`, `calculate_littles_law`, `calculate_quorum`, etc.), and its protocol notation linters become **`domains/system_design.py` (`pack:system-design`)**.
   - **Starter Curated Blueprints + Universal BYOC**: Alongside `pack:system-design`, universal BYOC sits at the top of `als init` and `/als-onboard`, optionally accompanied by lightweight starter packs (`pack:ai-ml-systems`, `pack:language-internals`, `pack:algorithms-intuition`).

---

## 4. Target `v5.0` Agentic & Deterministic Execution Topology

### Division of Cognitive vs. Mechanical Labor
Following the high-ROI principle established in `v4.4`, `v5.0` expands from **4 to 6 specialized subagents** while keeping **all file parsing, merging, per-topic directive resolution, HTML compilation, and AST validation at 0 tokens in Python**:

```mermaid
flowchart TB
    subgraph Intake["Phase A: Onboarding & BYOC Architecture (Once per Course / On Edit)"]
        U["User Seed<br/>(Single Topic / List / File / Prompt)"] --> ING["ingest-curriculum-source.py<br/>(0-Token Multi-Format Normalizer)"]
        U --> ONB["/als-onboard Coordinator<br/>(Gap-Aware 1-Round Intake)"]
        ONB --> LP[".learning-studio/learner-profile.json<br/>+ INSTRUCTIONS.md"]
        ING --> CA["als-curriculum-architect<br/>(LLM Subagent: Scope, DAG & Gates)"]
        LP --> CA
        CA --> CC["compile-curriculum.py<br/>(0-Token Validator, Slugger & Git Commit)"]
        CC --> STATE["CURRICULUM.md + manifest.json v5.0 + CURSOR.md"]
        LP --> PA["als-pedagogy-analyzer<br/>(LLM Subagent: Strategy Synthesis)"]
        STATE --> PA
        PA --> PP[".learning-studio/pedagogy-profile.json"]
    end

    subgraph Delivery["Phase B: Adaptive Lesson Crafting & Delivery (/als-teach)"]
        PP --> AP["analyze-pedagogy.py + resolve-instructions.py<br/>(0-Token Per-Topic Directive & Drift Check)"]
        CX[".learning-studio/experience-telemetry.json"] --> AP
        STATE --> AP
        AP -. "If CX Drift Detected" .-> PA
        AP --> DIR[".crafting-directive-<slug>.json"]
        DIR --> LC["als-lesson-crafter<br/>(LLM Subagent + lesson_builder.py)"]
        LC --> AUD["als-pedagogy-auditor<br/>(LLM Subagent: Check #0 Instructions + Directive Audit)"]
        AUD -- "Revisions Required" --> LC
        AUD -- "Approved" --> REN["render-lesson.py<br/>(0-Token Offline HTML/MD Compiler + NodeJS Check)"]
        REN --> ART[".learning-studio/lessons/<slug>.html"]
    end

    subgraph Closure["Phase C: Verification, Notes & Retention (/als-complete & /als-review)"]
        ART --> SB["als-sounding-board<br/>(LLM Subagent: Adaptive Closure Guide)"]
        SB --> NC["als-notes-crafter<br/>(LLM Subagent: Future-Safe Notes)"]
        NC --> AUD2["als-pedagogy-auditor (Notes Mode)"]
        AUD2 --> ADV["advance-cursor.py + generate-notes.py + update-revisions.py<br/>(0-Token State Advance, MASTERY-LOG.md, CX Telemetry & SM-2 Cards)"]
    end
```

| Component | Type | When It Runs | Token / Latency Cost | Core Responsibility |
| :--- | :--- | :--- | :--- | :--- |
| `ingest-curriculum-source.py` | Python Script | Onboarding / Import | `0 tokens` (`<15ms`) | Extracts and classifies raw text, `.md`, `.json`, `.yaml`, `.csv`, or opt-in repo manifests into `.seed-bundle.json`. |
| **`als-curriculum-architect`** | **NEW Subagent** | Course creation / major restructure | `~1.5k–3k tokens` (once) | Converts seed + time budget + baseline into a prerequisite-ordered `Tier > Cluster > Topic` DAG with minute estimates and mastery gates. |
| `compile-curriculum.py` | Python Script | After architect approval / edits | `0 tokens` (`<30ms`) | Deterministically emits `CURRICULUM.md`, `manifest.json` `v5.0`, `CURSOR.md`, and atomic Git checkpoint; handles `--splice-bridge`. |
| **`als-pedagogy-analyzer`** | **NEW Subagent** | Post-onboarding + on CX drift / profile edit | `~1k tokens` (rare) | Synthesizes learner goals, subject epistemology, custom instructions, and CX history into `pedagogy-profile.json`. |
| `resolve-instructions.py` | Python Script | Every command / pre-flight | `0 tokens` (`<10ms`) | Merges 6 levels of Custom Instructions (Turn $\rightarrow$ Project Section $\rightarrow$ Project Global $\rightarrow$ User Global $\rightarrow$ Profile $\rightarrow$ Defaults). |
| `analyze-pedagogy.py` | Python Script | Before every `/als-teach` | `0 tokens` (`<15ms`) | Combines `pedagogy-profile.json` + topic metadata + merged instructions + CX signals into `.crafting-directive-<slug>.json`; flags drift. |
| **`als-lesson-crafter`** | Upgraded Subagent | Every `/als-teach` | Isolated turn | Authors personalized semantic AST via `lesson_builder.py` strictly obeying `.crafting-directive-<slug>.json`. |
| **`als-pedagogy-auditor`** | Upgraded Subagent | Every `/als-teach` & `/als-complete` | Isolated turn | Enforces **Check #0 (Custom Instructions)** + directive-relative word/visual/widget/math/gate invariants. |
| `render-lesson.py` | Upgraded Script | After Auditor approval | `0 tokens` (`<50ms`) | Compiles offline-safe HTML (or pure Markdown) and runs directive-aware AST/DOM/JS verification. |
| **`als-sounding-board`** | Upgraded Subagent | Chat exploration / verification | Conversational | Adapts dynamically between gentle reflection, Socratic coaching, Staff/Oral interview grill, or practical code/math verification. |
| **`als-notes-crafter`** | Upgraded Subagent | `/als-complete` | Isolated turn | Synthesizes highlights, manual notes, chat Q&A, and custom note instructions into future-safe `NoteDocument` JSON. |

---

## 5. Pillar 1: Guided Onboarding & Universal BYOC Curriculum Generator + Formatter

### Design Philosophy: "Infer First, Ask Only the Missing High-Signal Deltas, Preview Before Locking"
Users arrive with wildly varying specificity. Onboarding must **never** force a rigid 10-question form when 3 signals are already in the user's opening sentence, and must **never** silently lock a 40-topic syllabus before letting the learner sanity-check the scope.

### 1. Universal Input Shapes Supported Out-of-the-Box

| Input Mode | Example User Input | `ingest-curriculum-source.py` Classification | `als-curriculum-architect` Strategy |
| :--- | :--- | :--- | :--- |
| **1. Single Topic / Urgent Unblock** | *"Teach me Transformer KV-Cache & PagedAttention—I have 1 hour tonight."* | `single_topic` | Decomposes into 1 Tier, 1 Cluster, **3–4 sequential 15-min micro-topics** (Naive Autoregressive Cache $\rightarrow$ Memory Fragmentation Bottleneck $\rightarrow$ Block-Table PagedAttention $\rightarrow$ Production Trade-offs). |
| **2. Raw Topic List / Messy Paste** | Pasted bullet list, certification objectives (AWS SAA / CKA), book TOC, or lecture titles. | `flat_list` or `rough_outline` | Groups flat items into logical Clusters & Tiers, topologically sorts prerequisites, inserts missing conceptual bridges, prunes known basics, and writes `understandSpec` + `signOffGate` per topic. |
| **3. Goal / Job Description Prompt** | *"Here is a Senior Rust Backend JD. Prep me in 3 weeks at 45 mins/day. I already know Go and Postgres."* | `goal_prompt` | Extracts target competencies, subtracts Go/Postgres overlap, budgets `21 × 45m ≈ 15.75 hours` (~22 topics), and anchors analogies to Go/Postgres! |
| **4. Repo-Grounded Onboarding (Explicit Opt-In)** | *"Onboard me to the architecture and libraries used in this repository."* | `repo_manifest` (requires explicit user request) | Inspects dependency manifests (`package.json`, `Cargo.toml`, `pyproject.toml`) and high-level directory layout to synthesize a bottom-up stack & architecture curriculum while respecting IP isolation rules. |
| **5. Structured Syllabus File** | `als init --byo syllabus.md` (or `.json`, `.yaml`, `.csv`, `.txt`) | `structured_file` (`canonical_3level_md` fast-path if already valid) | If already valid `Tier > Cluster > Topic`, compiles in `<30ms` with 0 tokens; if missing tiers, specs, or sign-off gates, upgrades via `als-curriculum-architect` or `--auto-fix`. |

### 2. Guided Onboarding Flow (`skills/als-onboard/SKILL.md`)

#### Stage 1: Gap-Aware Intake (1 Conversational Turn Max)
The coordinator inspects the user's prompt and `~/.learning-studio/USER-INSTRUCTIONS.md`, then asks **only** for missing fields across 5 axes (using native `AskQuestion` structured choice cards where available, or a clean compact 4-bullet message in plain text terminals):

1. **Immediate Goal & Why Now (`immediateGoal`)**:
   - *Interview / Oral Defense* (optimizes for trade-off articulation, edge cases, and cold recall)
   - *Build / Ship Something Concrete* (optimizes for idiomatic patterns, implementation recipes, and pitfalls)
   - *Deep First-Principles Mastery* (optimizes for bottom-up causal/mathematical derivations)
   - *Quick Conceptual Unblock / Crash Course* (optimizes for 80/20 Pareto mental models)
   - *Exam / Paper / Spec Deep Dive* (optimizes for formal precision and completeness)
2. **Time Budget & Session Cadence (`timeEnvelope`)**:
   - Total horizon (*Right now: 30–90 mins*, *This weekend: 4–8 hrs*, *Multi-week sprint: 2–4 weeks*, *Open-ended*)
   - Typical single sitting (*10–15m Micro-Sprint*, *25–30m Focused Module*, *45–60m+ Deep Dive*)
3. **Prior Background & Skip List (`learnerBaseline`)**:
   - Familiarity (*Brand new*, *Experienced in adjacent field—specify*, *Intermediate filling gaps*, *Advanced stress-testing internals*)
   - Known anchors to build analogies from (e.g., *"I know React & TypeScript, learning SwiftUI"*).
4. **Reading & Learning Modality (`learningPreferences`)**:
   - Primary absorption mode: *Visual diagrams & spatial flows* | *Code-first & runnable traces* | *Narrative essays & analogies* | *Math & formal derivations* | *Crisp high-density brief*
   - Closure preference: *Conclude on my own terms* | *Socratic coach* | *Tough interviewer grill* | *Hands-on micro-exercise* | *No gate (pure reading)*
5. **Custom Rules / Preferences (Optional Seed)**:
   - Any must-haves or pet peeves (saved directly to `.learning-studio/INSTRUCTIONS.md`).

#### Stage 2: Time-Budgeted Curriculum Generation & Interactive Scope Preview
`als-curriculum-architect` applies deterministic time-budget arithmetic:
$$\text{Target Topic Count} = \left\lfloor \frac{\text{Total Available Minutes} \times 0.85}{\text{Preferred Session Minutes}} \right\rfloor$$
*(reserving 15% buffer for review and prerequisite bridges)*.

Before writing final workspace files, `/als-onboard` presents a **Compact Curriculum Blueprint Preview**:
- Total Tiers, Clusters, Topics, and total estimated hours (`e.g., 2 Tiers · 4 Clusters · 11 Topics · ~4h 45m total`).
- Tier/Cluster outline with per-topic minute badges and interactive widget types.
- **Explicitly Pruned / Assumed-Known List** (*"Skipped basic HTTP, JSON, and SQL syntax based on your Go backend background"*).
- **1-Step Approval / Refinement**: Learner clicks *Approve & Start Topic 1* or replies naturally (*"Swap Cluster 3 for more coverage on lock-free ring buffers"*).

#### Stage 3: Deterministic Formatting & Compilation (`scripts/compile-curriculum.py`)
Once approved, `compile-curriculum.py` takes `.learning-studio/.generated-curriculum.json` and deterministically writes:
- `.learning-studio/CURRICULUM.md` — formatted cleanly in the studio's canonical 3-level Markdown (`# Tier N` $\rightarrow$ `## Order. [Code] Cluster` $\rightarrow$ `- [ ] Topic — Understand Spec — *Tick off when: Gate*`) so human readability and Git checkbox diffs remain pristine.
- `.learning-studio/manifest.json` (`v5.0`) — storing rich topic metadata (`estimatedMinutes`, `epistemicType`, `recommendedWidget`, `prerequisiteTopicIds`).
- `.learning-studio/CURSOR.md` — initialized with the learner's `knownAnchors` as the starting `backwardAnchor`.
- `.learning-studio/learner-profile.json` & `.learning-studio/INSTRUCTIONS.md`.
- Atomic initial Git commit (`als(init): initialize <course-title> curriculum`).

### 3. Dynamic Mid-Course Adaptation ("Prerequisite Bridge Splicing")
Static syllabi fail when a learner discovers mid-lesson that they are missing an underlying concept.
- `compile-curriculum.py --splice-bridge --before <topic-id> --title "..." --spec "..." --gate "..." --minutes 15` inserts a targeted bridge topic (e.g., `1.2b`), preserves all completed progress, updates `CURSOR.md` (`activeTopic` $\rightarrow$ bridge topic, `forwardHook` $\rightarrow$ original topic), and logs a Git checkpoint.

---

## 6. Pillar 2: Dedicated Pedagogy & Delivery Analyzer

### Architectural Thought: Why a Two-Tier Hybrid Analyzer Beats Both Pure Rules and Every-Turn LLMs
- A **pure static rule table** cannot interpret nuanced qualitative inputs like *"I'm dyslexic and get lost in dense notation—show me concrete 3x3 matrix numbers before any $\Sigma$ symbols, and frame examples around audio DSP."*
- Invoking an **LLM analyzer subagent on every single `/als-teach` turn** wastes `~1,500 tokens` and `4–6 seconds` of latency when the learner's profile hasn't changed since 20 minutes ago.
- **Optimal Design**:
  1. **`als-pedagogy-analyzer` (Cognitive Subagent)** runs **at workspace creation** and **whenever drift or profile/instruction updates occur**, producing `.learning-studio/pedagogy-profile.json`.
  2. **`scripts/analyze-pedagogy.py` (`0-token`, `<15ms` Deterministic Resolver)** runs **before every `/als-teach`**, combining `pedagogy-profile.json` + the specific topic's `epistemicType` and `estimatedMinutes` + `resolve-instructions.py` output + `experience-telemetry.json` into `.learning-studio/.crafting-directive-<slug>.json`.

### Subject Epistemology $\times$ Pedagogical Archetype $\times$ Interactive Widget Matrix

| Subject Epistemology (`epistemicType`) | Example Domains | Default Pedagogical Archetype | Narrative Arc (5 Phases) | Default Interactive HTML Widget Class | Mastery Log Mode (`MASTERY-LOG.md`) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **`mechanistic-systems`** | Distributed Systems, OS Kernels, Networking, Databases, Cloud Infra | `first-principles-mechanistic` | Physical Bottleneck $\rightarrow$ Stack Placement $\rightarrow$ State/Protocol Mechanics $\rightarrow$ Production Workloads $\rightarrow$ Failure Scenario | `fault-injection-simulator` (Action trigger + fault toggle + live telemetry log) | `adr` (Architecture Decision Record) |
| **`procedural-code`** | Rust/Go/TS Internals, Frameworks, Design Patterns, Compilers, SQL Tuning | `code-craft-iterative` | Naive/Broken Code $\rightarrow$ Memory/Runtime Model $\rightarrow$ Step-by-Step Execution & Idiomatic Refactor $\rightarrow$ Production Edge Cases $\rightarrow$ Bug/Refactor Challenge | `interactive-code-workbench` (Diff/stage switcher + execution/memory state tracer) | `pattern-card` (Idiom, Pitfalls & Complexity) |
| **`formal-math`** | Linear Algebra, Calculus, Probability, ML Theory, Quantitative Finance, Cryptography | `feynman-intuitive` + `worked-example-scaffolding` | Geometric/Everyday Intuition $\rightarrow$ Concrete Small-$N$ Numerical Example $\rightarrow$ Formal Law & Derivation $\rightarrow$ Boundary Breakdown $\rightarrow$ Transfer Problem | `parameter-intuition-sandbox` (Live parameter sliders + reactive SVG curve/matrix/vector plot) | `derivation-card` (Intuition, Law & Bounds) |
| **`empirical-causal`** | Biology, Neuroscience, Chemistry, Physics, Macroeconomics, Climate | `causal-pathway-explorer` | Observable Phenomenon $\rightarrow$ System Entities & Scales $\rightarrow$ Stepwise Causal Mechanism & Feedback Loops $\rightarrow$ Real-World Interventions $\rightarrow$ Counterfactual Prompt | `step-through-execution-tracer` or `parameter-intuition-sandbox` (Perturb variable $\rightarrow$ observe pathway cascade) | `mechanism-card` (Pathway, Equilibrium & Perturbation) |
| **`conceptual-framework`** | Product Strategy, Law, Philosophy, History, Security Governance, Management | `case-method-adversarial` | Concrete Historical/Business Dilemma $\rightarrow$ Competing Lenses/Frameworks $\rightarrow$ Stress-Testing Edge Cases $\rightarrow$ Synthesis Rubric $\rightarrow$ Case Judgment | `branching-scenario-simulator` (Choose decision path $\rightarrow$ inspect second-order consequences & trade-offs) | `case-rubric` (Thesis, Competing Lenses & Decision Rule) |
| *(Any Domain + `sessionMinutes <= 15`)* | Urgent Interview / Exam Crunch | `pareto-sprint-brief` | Core Problem in 2 Sentences $\rightarrow$ 80/20 Visual Mental Model $\rightarrow$ Mechanism & Top 2 Traps $\rightarrow$ Cheat-Matrix $\rightarrow$ 60-Second Cold Check | Focused 1-toggle interactive diagram or `diagram-only` | Matches domain above (compact) |

### Customer Experience (CX) Signals & Closed-Loop Drift Recalibration
`scripts/analyze-pedagogy.py` inspects `.learning-studio/experience-telemetry.json` before each lesson and triggers automatic adjustments (or escalates to `als-pedagogy-analyzer` when `driftScore >= 2`):

1. **Pacing Overrun Signal**: If actual time-to-complete (or chat turn count before closure) exceeds `2.0x` target across 2 consecutive topics $\rightarrow$ automatically tighten `wordCountBand` by `-20%`, lower `maxParagraphWords` to `90`, and switch `jargonTooltipPolicy` to `unpack-everything`.
2. **Rapid Mastery Streak Signal**: If the learner completes 3 consecutive topics on the first self-evaluation turn with high precision $\rightarrow$ switch `jargonTooltipPolicy` to `domain-novelties-only` and reduce introductory scaffolding so lessons feel crisp and senior-level.
3. **Modality Engagement Signal**: `serve-dashboard.py` / `highlight-server.py` records which AST node types receive highlights (`diagram`, `code_block`, `formula`, `analogy`, `comparison_matrix`). High highlight concentration on `code_block` shifts future directives toward `codeBlockRequirement: "progressive-diff-required"`; high concentration on `analogy` boosts narrative mental models.
4. **Explicit User Friction Tags**: Whenever a user says *"too wordy"*, *"more math"*, *"skip the analogies"*, *"give me harder questions"*, the coordinator logs an explicit CX event in `experience-telemetry.json` and updates `INSTRUCTIONS.md` or invokes `als-pedagogy-analyzer` immediately.

---

## 7. Pillar 3: Multi-Scope Custom Instructions Engine

### Architectural Thought: Explicit User Intent Must Trump Heuristics—And Be Adversarially Audited
In most AI tools, custom instructions sit passively in a system prompt and get ignored halfway through a complex generation task. In `v5.0`, Custom Instructions are **structured, multi-scope, deterministically merged, and enforced by an explicit adversarial audit gate (`Check #0`)**.

### 1. The 6-Level Precedence Hierarchy (`scripts/resolve-instructions.py`)

| Rank | Scope | Source | Persistence | Example |
| :---: | :--- | :--- | :--- | :--- |
| **1 (Highest)** | **Turn Ephemeral** | `/als-teach 1.3 --instruct "..."` or chat request for *this* lesson only | Current turn only | *"Compare this specifically against Kafka KRaft and keep under 600 words."* |
| **2** | **Project Component Section** | `.learning-studio/INSTRUCTIONS.md` (`## Lesson Crafter`, `## Study Notes`, etc.) | Project Git repo | *"Under `## Lesson Crafter`: All code examples must use Python 3.12 `asyncio` with strict type hints."* |
| **3** | **Project Global Section** | `.learning-studio/INSTRUCTIONS.md` (`## Global`) | Project Git repo | *"Ground scenarios in high-frequency equity order books; avoid e-commerce cart examples."* |
| **4** | **User Machine-Global** | `~/.learning-studio/USER-INSTRUCTIONS.md` | Machine-wide across all projects | *"I am a Staff Frontend Engineer. Use concise paragraphs, high visual density, and anchor backend concepts to browser/V8 analogies when helpful."* |
| **5** | **Analyzer Profile** | `.learning-studio/pedagogy-profile.json` | Project Git repo | `feynman-intuitive`, `editorial-paper`, `850–1,400` words. |
| **6 (Lowest)** | **Studio Defaults** | `resources/settings-template.json` | Shipped default | `slate-clean`, `balanced-studio`, `per-topic` notes. |

### 2. Canonical Structure of `.learning-studio/INSTRUCTIONS.md`
```markdown
# Studio Custom Instructions

> Rules in this file override default studio pedagogy and formatting for this project.
> Edit directly in Markdown, via `/als-instructions`, or in the Localhost Workbench (`:8420`).

## Global
<!-- Applies to every agent in this workspace -->

## Curriculum & Pacing
<!-- Controls als-curriculum-architect topic granularity, ordering, and exclusions -->

## Lesson Crafter
<!-- Controls explanations, analogies, code language, depth, and examples -->

## Visuals & Formatting
<!-- Controls diagram preferences, widget choices, paragraph length, math notation, and prose density -->

## Verification & Sounding Board
<!-- Controls self-evaluation tone, question style, and sign-off strictness -->

## Study Notes
<!-- Controls personal note sections, checklists, language, and takeaways -->
```

### 3. Safety Invariant: Pedagogical Freedom vs. Engine Integrity
`resolve-instructions.py` separates **User-Overridable Rules** from **Immutable Engine Invariants**:
- **User Instructions CAN Override**: Natural language (English, Spanish, Japanese, etc.), word count (`250` words to `6,000` words), tone (casual, academic, Socratic, terse), code language, disabling interactive JS simulators (`widgetClass: "none-calm-reader"`), custom note headings, and disabling closure gates (`verificationMode: "zero-gate-reading"`).
- **User Instructions CANNOT Override**:
  1. Active-project filesystem isolation (no cross-project snooping).
  2. Valid JSON AST output schemas required by `lesson_builder.py` and `generate-notes.py`.
  3. DOM-to-JS ID coherence and headless Node syntax validity *when* executable JS is included.
  4. Atomic file writes and Git history safety.

### 4. Adversarial Enforcement (`Check #0` in `als-pedagogy-auditor`)
Both Lesson Audit Mode and Notes Audit Mode in `als-pedagogy-auditor/AGENT.md` begin with:
> **Check #0 — Custom Instructions Compliance Gate (Hard Blocker)**:
> Enumerate every active rule in `crafting-directive.json -> resolvedCustomInstructions`. Verify 1:1 compliance in the authored draft. If the user specified *"Use Go 1.23 snippets"* and the draft contains Python, or the user specified *"No sports analogies"* and one appears, immediately return `REVISIONS_REQUIRED` citing the exact violated instruction.

---

## 8. Pillar 4: Product Polish, Universal AST, Offline Engine & Workbench `v5.0`

### 1. True Zero-CDN Offline HTML Shell & Reading Ergonomics
- **Self-Contained `resources/studio-core.css`**: Pre-compile all layout, typography, grid, spacing, badge, callout, tooltip, and dark/light theme utilities used by `lesson_builder.py` and `lesson-template.html` into a single local stylesheet injected inline by `render-lesson.py`. Lessons open instantaneously on airplanes, corporate VPNs, Cursor webviews, Safari, and Chrome with zero external network requests.
- **Native Zero-JS MathML Support**: Upgrade `FormulaNode` and add inline `{{math:...}}` support in `lesson_builder.py` emitting clean browser-native `<math>` MathML (supported across Chrome, Edge, Safari, and Firefox) alongside readable Unicode fallbacks for Markdown exports.
- **Three Typography & Accessibility Presets** (stored in `settings.json -> typographyPreset` and toggleable live inside the HTML lesson header):
  1. `technical-sans` (`Archivo` / system geometric sans + `Red Hat Mono` — crisp engineering console)
  2. `editorial-serif` (Warm high-contrast serif prose + crisp sans chrome — effortless long-form reading, especially in `editorial-paper` and `warm-amber`)
  3. `focus-readable` (`60ch` line width cap, `1.95` line-height, wider paragraph rhythm, reduced motion — tailored for high cognitive comfort / ADHD / fatigue-free night study).
- **Expanded Theme Roster (7 Themes)**: Keep all 5 beloved themes (`slate-clean`, `editorial-paper`, `midnight-neon`, `nordic-frost`, `warm-amber`) and add 2 requested classics:
  - `solarized-ink` (Warm daylight sepia-ivory `#fdf6e3` for zero-glare daytime study)
  - `forest-zen` (Deep botanical slate `#111c18` with sage accents for calm multi-hour reading).

### 2. Four New Universal AST Nodes in `lesson_builder.py`
Extend `LessonBuilder` so `als-lesson-crafter` has rich, zero-boilerplate building blocks for **every** discipline:
1. **`WorkedExampleNode` (`builder.add_worked_example(title, problem, steps, takeaway)`)**:
   - Renders a progressive, clickable "Reveal Next Step / Show All" worked derivation or problem trace in HTML (and clean numbered blockquotes in Markdown). Essential for Math, Physics, Algorithms, Accounting, and Finance.
2. **`CodeWorkbenchNode` (`builder.add_code_workbench(title, stages, annotations)`)**:
   - Multi-stage tabbed code evolution (`1. Naive` $\rightarrow$ `2. Failure / Bottleneck` $\rightarrow$ `3. Idiomatic Solution`) with inline line callouts and 1-click copy.
3. **`ParameterSandboxNode` (`builder.add_parameter_sandbox(title, parameters, compute_js, svg_template)`)**:
   - Standardized reactive slider + live readout + SVG canvas scaffold that guarantees valid DOM IDs, reset button, and telemetry wiring out of the box!
4. **`CaseStudyNode` (`builder.add_case_study(title, context, options, trade_off_summary)`)**:
   - Structured decision-analysis block for Product Management, Law, Architecture Reviews, Economics, and Strategy.

### 3. Domain-Adaptive `MASTERY-LOG.md` & Project-Pure `/als-review`
- **`MASTERY-LOG.md` (Upgraded from `DECISIONS.md`)**:
  - In `pack:system-design` (or when `masteryLogFormat == "adr"`), keeps writing classic ADRs (and maintains backward compatibility if `DECISIONS.md` already exists in `.system-design/`).
  - For other domains, formats verified completions cleanly as **Theorem & Intuition Records**, **Language Idiom & Pitfall Cards**, or **Case Synthesis Rubrics**.
- **Spaced Repetition Warmup (`/als-review`)**:
  - Removes hardcoded networking flashcards from non-systems projects in `update-revisions.py`.
  - Auto-generates SM-2 spaced-repetition cards from *every* completed topic's verified mastery claim, `core_invariant`, `formulas`, and `rules_of_thumb`.
  - Adds `/als-review` for a fast 3–5 card active-recall warmup directly in chat or in the `:8420` dashboard.

### 4. Localhost Studio Workbench `v5.0` (`serve-dashboard.py` on `:8420`)
Upgrade the zero-dependency localhost workbench with four high-impact studio capabilities:
1. **Visual Onboarding & BYOC Importer Wizard**: Create a new project or import a topic/syllabus/prompt right from the browser UI.
2. **Pedagogy & Delivery Control Center**: View active `pedagogy-profile.json` settings in plain language, inspect recorded CX adaptations, and adjust sliders for *Lesson Length*, *Visual-vs-Prose Ratio*, *Jargon Unpacking*, and *Verification Style* with 1 click.
3. **Custom Instructions Split-Pane Editor**: Live Markdown editor for Project `INSTRUCTIONS.md` and Global `USER-INSTRUCTIONS.md` with quick-insert section chips.
4. **Interactive Curriculum DAG View**: Toggle between the hierarchical Tier/Cluster checklist and an SVG prerequisite graph highlighting completed nodes, active focus, spliced bridge topics, and remaining time budget (`~2h 40m remaining`).

### 5. Portable Knowledge Export (`scripts/export-studio.py` / `als export`)
- `als export --format obsidian --out <vault-dir>`: Exports `notes/` + `MASTERY-LOG.md` with clean YAML frontmatter (`tags`, `cluster`, `prerequisites`) and `[[wikilinks]]` connecting related topics.
- `als export --format anki --out deck.tsv`: Exports project `revisions.json` cards for 1-click Anki import.
- `als export --format static-course --out ./dist-course`: Packages `CURRICULUM.md` + compiled standalone `.html` lessons + index shell into a static, zero-server folder shareable with teammates or students.

---

## 9. Canonical `v5.0` Data Contracts & JSON Schemas

### Workspace File Layout (`.learning-studio/`)
```text
my-learning-workspace/
├── .git/
├── .learning-studio/                 # (Falls back to .system-design/ in legacy repos)
│   ├── manifest.json                 # v5.0 canonical curriculum + cursor + mastery state
│   ├── settings.json                 # Theme, typographyPreset, paths, notesStructure
│   ├── learner-profile.json          # Onboarding goal, time budget, baseline, preferences
│   ├── pedagogy-profile.json         # Analyzer-computed workspace teaching & delivery strategy
│   ├── experience-telemetry.json     # Local CX signals (pace, highlights, friction, streaks)
│   ├── INSTRUCTIONS.md               # Project-scoped Custom Instructions (Git-tracked)
│   ├── CURSOR.md                     # Living cognitive brain across sessions & models
│   ├── CURRICULUM.md                 # Canonical Tier > Cluster > Topic syllabus checklist
│   ├── MASTERY-LOG.md                # Verified ADRs / Derivations / Patterns / Case Rubrics
│   ├── revisions.json                # Project-pure SM-2 spaced-repetition cards
│   ├── highlights/                   # Sidecar highlight & annotation JSONs
│   └── lessons/                      # Standalone offline-ready HTML lessons & directives
│       ├── 1-1-topic-slug.html
│       ├── .generated-1-1-topic-slug.json
│       └── .crafting-directive-1-1-topic-slug.json
├── notes/                            # Future-safe personal Markdown study notes
└── README.md
```

### 1. `learner-profile.json` (`v5.0`)
```json
{
  "$schemaVersion": "5.0",
  "createdAt": "2026-12-15T18:30:00Z",
  "updatedAt": "2026-12-15T18:30:00Z",
  "domainSubject": "Rust Async Runtime & Pinning Internals",
  "domainPack": "byoc",
  "immediateGoal": "ship-project",
  "goalContext": "Building a low-latency WebSocket multiplexer in Tokio without unnecessary Arc<Mutex<T>> overhead.",
  "timeEnvelope": {
    "mode": "time-boxed",
    "totalBudgetMinutes": 240,
    "sessionMinutes": 30,
    "deadlineDate": null
  },
  "learnerBaseline": {
    "familiarityLevel": "adjacent-expert",
    "knownAnchors": ["Go goroutines and channels", "C++ RAII and move semantics", "OS epoll"],
    "explicitSkips": ["Basic Rust ownership and borrowing syntax", "What async/await is at a high level"]
  },
  "learningPreferences": {
    "readingStyle": "code-and-traces",
    "visualDensity": "high",
    "verificationPreference": "hands-on-micro-task",
    "preferredCodeLanguage": "rust"
  }
}
```

### 2. `pedagogy-profile.json` (`v5.0`)
```json
{
  "$schemaVersion": "5.0",
  "computedBy": "als-pedagogy-analyzer",
  "lastCalibratedAt": "2026-12-15T18:31:10Z",
  "calibrationRationale": "Learner has strong C++/Go systems anchors and 30-min sittings aimed at shipping Tokio code. Selected code-craft-iterative with C++ move/epoll analogies, skipping beginner ownership tooltips.",
  "defaults": {
    "pedagogicalArchetype": "code-craft-iterative",
    "persona": "pragmatic-staff-mentor",
    "analogyAnchorDomains": ["C++ move constructors", "Go runtime netpoller / epoll"],
    "jargonTooltipPolicy": "domain-novelties-only",
    "wordCountBand": [800, 1300],
    "maxParagraphWords": 100,
    "minVisualBlocks": 2,
    "defaultWidgetClass": "interactive-code-workbench",
    "deliveryChannel": "artifact-first-html",
    "recommendedThemeId": "slate-clean",
    "typographyPreset": "technical-sans",
    "verificationMode": "practical-micro-task",
    "masteryLogFormat": "pattern-card",
    "notesDensity": "compact-scannable"
  },
  "epistemicOverrides": {
    "mechanistic-systems": { "defaultWidgetClass": "step-through-execution-tracer" },
    "formal-math": { "defaultWidgetClass": "parameter-intuition-sandbox" }
  }
}
```

### 3. `experience-telemetry.json` (`v5.0`)
```json
{
  "$schemaVersion": "5.0",
  "completedCount": 2,
  "firstTryClosureStreak": 2,
  "averageActualMinutesPerTopic": 26,
  "highlightNodeDistribution": {
    "code_block": 5,
    "diagram": 3,
    "paragraph": 1
  },
  "events": [
    {
      "timestamp": "2026-12-15T19:05:00Z",
      "topicId": "topic.1.1.future-poll-state-machines",
      "type": "topic_completed",
      "turnsToClosure": 1,
      "signals": ["smooth_closure", "high_code_engagement"]
    }
  ],
  "pendingDriftFlags": []
}
```

---

## 10. Complete Skill Command & CLI Catalog

### In-Chat Skill Commands (`skills/als-*/SKILL.md`)

| Command | Arguments | Purpose & `v5.0` Behavior |
| :--- | :--- | :--- |
| **`/als-onboard`** | `[topic \| file \| prompt]` | Launches gap-aware guided onboarding, invokes `als-curriculum-architect`, previews time-boxed syllabus, compiles workspace, and runs `als-pedagogy-analyzer`. |
| **`/als-teach`** | `[topic] [--brief \| --full-depth] [--instruct "..."]` | Runs `analyze-pedagogy.py` $\rightarrow$ `als-lesson-crafter` $\rightarrow$ `als-pedagogy-auditor` $\rightarrow$ `render-lesson.py` and outputs a crisp 5–12 line delivery bridge. |
| **`/als-complete`** | `[reflection / proof]` | Evaluates closure according to active `verificationMode`, synthesizes & audits future-safe notes, logs to `MASTERY-LOG.md`, updates CX telemetry & SM-2 cards, and commits to Git. |
| **`/als-instructions`** | `[add \| show \| global \| edit]` | Views or updates project (`.learning-studio/INSTRUCTIONS.md`) or global (`~/.learning-studio/USER-INSTRUCTIONS.md`) custom instructions. |
| **`/als-profile`** | `[recalibrate \| set ...]` | Displays active learner profile & `pedagogy-profile.json` rationale, or recalibrates teaching style/pacing mid-course. |
| **`/als-curriculum`** | `[view \| reorder \| prune \| bridge \| import]` | Inspects syllabus, splices prerequisite bridge topics (`bridge`), reorders clusters, or imports/regenerates BYOC tracks. |
| **`/als-review`** | `[--count N]` | Runs a 5-minute active-recall warmup using due SM-2 cards from the active project's `revisions.json`. |
| **`/als-notes`** | `[topic]` | Lists clickable links to project-scoped Markdown notes or recompiles on demand. |
| **`/als-dashboard`** | `[--port 8420]` | Launches the `v5.0` live visual workbench on `http://localhost:8420`. |
| **`/als-status`** | — | Reports active cursor focus, estimated time remaining, verified mastery count, and active pedagogy mode. |
| **`/als-config`** | `[key] [value]` | Updates `settings.json` (`artifactStyle`, `typographyPreset`, `notesStructure`, `deliveryChannel`). |
| **`/als-projects` / `/als-open` / `/als-delete`** | `[id]` | Multi-project workspace switcher and registry manager across all learning domains. |
| **`/als-rollback` / `/als-update`** | — | Atomic Git checkpoint rollback and zero-telemetry on-demand studio updater. |

*(All existing `/sds-*` commands remain mapped as aliases so existing workflows never break.)*

---

## 11. File-by-File Implementation & Migration Inventory

### A. New Files to Create

| File Path | Role & Key Implementation Notes |
| :--- | :--- |
| `skills/agentic-learning-studio/SKILL.md` | Master `v5.0` skill entrypoint (`<400` lines, progressive disclosure links 1 level deep per `create-skill` standards). |
| `skills/als-onboard/SKILL.md` | Guided 2-stage onboarding workflow, `AskQuestion` schema prompts, and scope preview contract. |
| `skills/als-instructions/SKILL.md` | Multi-scope custom instructions management & ambient chat rule capture instructions. |
| `skills/als-profile/SKILL.md` | Pedagogy & learner profile inspection and live recalibration command. |
| `skills/als-review/SKILL.md` | 5-minute SM-2 spaced-repetition active-recall session runner. |
| `skills/als-{teach,complete,curriculum,notes,dashboard,status,config,projects,open,delete,rollback,update}/SKILL.md` | Upgraded `als-*` command skills (`sds-*` retained as thin forwarding aliases). |
| `agents/als-curriculum-architect/AGENT.md` (+ `.md`) | Dedicated BYOC curriculum generator, prerequisite DAG builder, and time-budget calibrator. |
| `agents/als-pedagogy-analyzer/AGENT.md` (+ `.md`) | Dedicated analyzer mapping learner profile + epistemology + CX telemetry $\rightarrow$ `pedagogy-profile.json`. |
| `agents/als-lesson-crafter/AGENT.md` (+ `.md`) | Domain-agnostic lesson crafter driven strictly by `.crafting-directive-<slug>.json`. |
| `agents/als-pedagogy-auditor/AGENT.md` (+ `.md`) | Upgraded auditor with **Check #0 (Custom Instructions)** + directive-relative lesson & notes checks. |
| `agents/als-sounding-board/AGENT.md` (+ `.md`) | Adaptive closure partner supporting autonomous reflection, Socratic probing, interview grill, and code/math checks. |
| `agents/als-notes-crafter/AGENT.md` (+ `.md`) | Domain-generalized future-safe note synthesizer honoring `INSTRUCTIONS.md ## Study Notes`. |
| `skills/agentic-learning-studio/scripts/studio_paths.py` | Shared dual-path workspace & global directory resolver (`.learning-studio/` $\rightarrow$ `.system-design/` fallback). |
| `skills/agentic-learning-studio/scripts/ingest-curriculum-source.py` | Multi-format seed extractor (`.md`, `.txt`, `.json`, `.yaml`, `.csv`, raw text, opt-in repo scan). |
| `skills/agentic-learning-studio/scripts/compile-curriculum.py` | Unified deterministic curriculum compiler + `--splice-bridge` mid-course adapter. |
| `skills/agentic-learning-studio/scripts/resolve-instructions.py` | 6-level Custom Instructions parser, merger, and `--add` CLI editor. |
| `skills/agentic-learning-studio/scripts/analyze-pedagogy.py` | `0-token` per-topic `crafting-directive.json` compiler + CX drift score calculator. |
| `skills/agentic-learning-studio/scripts/export-studio.py` | Exporter for Obsidian vaults (`[[wikilinks]]`), Anki `.tsv`, and shareable static HTML courses. |
| `skills/agentic-learning-studio/domains/system_design.py` | Houses the 50-cluster canonical syllabus metadata, 7 systems math calculators, Systems linter rules, and default systems flashcards. |
| `skills/agentic-learning-studio/resources/studio-core.css` | Offline-first zero-CDN utility & component stylesheet injected into HTML artifacts. |
| `skills/agentic-learning-studio/resources/{learner-profile,curriculum,pedagogy-profile,crafting-directive,experience-telemetry}-schema.json` | Canonical JSON Schemas (`Draft 2020-12`) for deterministic validation. |
| `skills/agentic-learning-studio/resources/INSTRUCTIONS-template.md` | Clean starter template for project/global Custom Instructions. |
| `bin/als`, `bin/als.cmd`, `bin/als.ps1` | Cross-platform primary CLI entrypoints (`init`, `onboard`, `dashboard`, `instructions`, `profile`, `export`, `migrate`, etc.). |

### B. Existing Files to Refactor / Upgrade

| Existing File | Specific Changes Required |
| :--- | :--- |
| `skills/system-design-studio/scripts/lesson_builder.py` | Add `WorkedExampleNode`, `CodeWorkbenchNode`, `ParameterSandboxNode`, `CaseStudyNode`, and native `<math>` MathML rendering; delegate `calculate_*` math functions to `domains/system_design.py` while keeping re-exports in `lesson_builder.py` so existing imports never break. |
| `skills/system-design-studio/scripts/render-lesson.py` | Accept `--directive-file`; parameterize word-count bands, paragraph limits, visual counts, and widget checks from directive; inline `studio-core.css`; gate BGP/NVMe/HTTP checks behind `domainPack == "system-design"`. |
| `skills/system-design-studio/resources/lesson-template.html` | Remove external `gstatic.com` Tailwind script; add `{{INLINE_STUDIO_CORE_CSS}}` slot, typography preset switcher (`technical-sans` / `editorial-serif` / `focus-readable`), and 2 new themes (`solarized-ink`, `forest-zen`). |
| `skills/system-design-studio/scripts/advance-cursor.py` | Support `MASTERY-LOG.md` across all 4 domain templates (`adr`, `derivation-card`, `pattern-card`, `case-rubric`), preserve legacy `DECISIONS.md` updates if present, and append completion events to `experience-telemetry.json`. |
| `skills/system-design-studio/scripts/generate-notes.py` | Generalize fallback extractors for any domain; delegate TCP/LRU/WAL heuristics to `domains/system_design.py`. |
| `skills/system-design-studio/scripts/update-revisions.py` | Only load `DEFAULT_FOUNDATIONAL_REVISIONS` when `domainPack == "system-design"`; add domain-agnostic card synthesis from `NoteDocument` + `MASTERY-LOG.md`. |
| `skills/system-design-studio/scripts/merge-settings.py` | Preserve `typographyPreset`, `deliveryChannel`, `domainPack`, and dual-path settings losslessly across updates. |
| `skills/system-design-studio/scripts/serve-dashboard.py` | Add REST endpoints (`/api/onboard`, `/api/pedagogy-profile`, `/api/instructions`, `/api/curriculum/dag`, `/api/export`) and UI views for BYOC Wizard, Pedagogy Control Center, Custom Instructions Split-Editor, and Prerequisite DAG. |
| `bin/sds`, `install.sh`, `install.ps1` | Install both `als` and `sds` binaries, register `agentic-learning-studio` + `als-*` skills/agents across Antigravity, Claude Code, Cursor, and Codex, and initialize `~/.learning-studio/USER-INSTRUCTIONS.md` if absent. |
| `plugin.json`, `marketplace.json`, `PRODUCT.md`, `DESIGN.md`, `README.md` | Update product positioning, architecture documentation, and live docs (`docs/`) to showcase Universal BYOC, Adaptive Pedagogy Analyzer, Custom Instructions, and the Flagship System Design Pack. |

---

## 12. Phased Rollout Plan, Test Suite Strategy & Open Decisions

### Phased Implementation Sequence

1. **Phase 1 — Foundation, Schemas, Compatibility Layer & Custom Instructions**
   - Build `studio_paths.py` (`.learning-studio/` + `.system-design/` fallback).
   - Define all `v5.0` JSON schemas and `INSTRUCTIONS-template.md`.
   - Implement `resolve-instructions.py` + `/als-instructions` skill + unit tests for 6-level precedence merging.

2. **Phase 2 — Guided Onboarding & Universal BYOC Curriculum Engine**
   - Build `ingest-curriculum-source.py` (supporting single topic, flat list, messy Markdown, JSON/YAML/CSV, goal prompt, and opt-in repo manifest scan).
   - Author `als-curriculum-architect` subagent + `compile-curriculum.py` (including `--splice-bridge` mid-course adaptation).
   - Author `/als-onboard` skill with gap-aware 1-round intake and interactive scope preview.

3. **Phase 3 — Dedicated Pedagogy & Delivery Analyzer + CX Loop**
   - Author `als-pedagogy-analyzer` subagent and `analyze-pedagogy.py` `0-token` per-topic directive resolver.
   - Wire `experience-telemetry.json` signal capture and drift detection rules.
   - Author `/als-profile` skill.

4. **Phase 4 — Generalized AST, Offline Renderer & Upgraded Core Agents**
   - Extract `domains/system_design.py` cleanly.
   - Add `WorkedExampleNode`, `CodeWorkbenchNode`, `ParameterSandboxNode`, `CaseStudyNode`, native MathML, and `studio-core.css` offline bundling to `lesson_builder.py` / `lesson-template.html`.
   - Upgrade `render-lesson.py` to audit dynamically against `crafting-directive.json`.
   - Upgrade `als-lesson-crafter`, `als-pedagogy-auditor` (adding **Check #0**), `als-sounding-board`, and `als-notes-crafter` (resolving the `v4.4.1` word-count contradiction).

5. **Phase 5 — Domain-Adaptive Mastery Log, Pure Spaced Repetition & Exporters**
   - Upgrade `advance-cursor.py` (`MASTERY-LOG.md` modes), `generate-notes.py`, and `update-revisions.py` (project-pure SM-2 cards).
   - Add `/als-review` and `export-studio.py` (`obsidian`, `anki`, `static-course`).

6. **Phase 6 — Localhost Workbench `v5.0`, CLI/Installer Polish & Full Regression Suite**
   - Upgrade `serve-dashboard.py` UI & endpoints, `bin/als`, `install.sh` / `install.ps1`, and public docs.
   - Run full regression + new cross-domain E2E test suites.

### Automated Verification & Test Suite Strategy (`tests/`)
- **Zero-Regression Guarantee on Existing Suite**: All 7 existing test suites (`test_e2e.py`, `test_lesson_builder_and_tooltips.py`, `test_node_ast_rendering.py`, `test_note_builder_and_calculations.py`, `test_simulator_quality.py`, `test_adversarial_qa.py`, `test_uat_scenarios.py`) must continue passing 100% against both `.system-design/` legacy instances and `pack:system-design` new instances.
- **Four New Test Suites to Add**:
  1. `tests/test_byoc_ingestion_and_compiler.py`: Tests single-topic expansion schema, flat bullet normalization, `--splice-bridge` cursor preservation, and legacy Markdown fast-path.
  2. `tests/test_pedagogy_analyzer_and_directives.py`: Verifies directive generation across Systems, Programming (Rust), Math/ML, and Strategy profiles, plus CX drift triggering on pacing overruns and mastery streaks.
  3. `tests/test_custom_instructions_precedence.py`: Verifies all 6 precedence ranks and ensures engine safety invariants cannot be bypassed.
  4. `tests/test_cross_domain_rendering_and_offline.py`: Asserts zero external `<script src="http...">` or `<link href="http...">` URLs in compiled HTML, validates MathML output, and verifies that non-systems lessons with `ParameterSandboxNode` or `CodeWorkbenchNode` pass `render-lesson.py` with zero false-positive packet-drop warnings.

### Three High-Level Product Confirmation Points Before Coding
1. **CLI & Skill Prefix**: Proceed with **`als` / `/als-*` / `.learning-studio/`** as the primary `v5.0` identity while keeping `sds` / `/sds-*` / `.system-design/` as 100% supported aliases?
2. **Built-In Curated Packs**: Ship **System Design** (`pack:system-design`) as Flagship Pack #1 plus 2–3 lightweight curated starter templates (*AI/ML Systems*, *Language & Runtime Internals*) alongside Universal BYOC—or ship System Design as the sole curated pack and drive all other domains through Universal BYOC?
3. **First Implementation Slice**: Kick off **Phases 1–3** first (Core v5.0 Schemas + Dual-Path Resolver + Custom Instructions + Guided BYOC Onboarding + Pedagogy Analyzer) so the new brain and onboarding pipeline are testable end-to-end immediately?
