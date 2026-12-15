---
name: als-onboard
description: Guided onboarding for Agentic Learning Studio. Runs gap-aware intake, invokes curriculum architect, presents interactive scope preview, and compiles workspace. Entry point for all new learning projects.
version: 5.0.0
author: Agentic Learning Studio
---

# `/als-onboard` — Guided Onboarding & BYOC Curriculum Generator

## Overview
Transforms any learner input (single topic, messy list, goal prompt, syllabus file, repo scan) into a **time-boxed, causally ordered curriculum** with explicit preview before locking. Never forces rigid forms when signals already exist in the user's opening message.

## Flow

### Stage 1: Gap-Aware Intake (1 Turn Max)
Inspect user's opening prompt + `~/.learning-studio/USER-INSTRUCTIONS.md`. Ask **only** for missing fields across 5 axes:

1. **Immediate Goal & Why Now** (`immediateGoal`)
   - `interview-oral` — Optimize for trade-off articulation, edge cases, cold recall
   - `ship-project` — Optimize for idiomatic patterns, implementation recipes, pitfalls
   - `deep-mastery` — Optimize for bottom-up causal/mathematical derivations
   - `quick-unblock` — Optimize for 80/20 Pareto mental models
   - `exam-spec-deep-dive` — Optimize for formal precision and completeness

2. **Time Budget & Cadence** (`timeEnvelope`)
   - Total: `right-now` (30-90min) | `weekend` (4-8hr) | `sprint` (2-4 weeks) | `open-ended`
   - Session: `micro` (10-15min) | `focused` (25-30min) | `deep` (45-60min+)

3. **Prior Background & Skip List** (`learnerBaseline`)
   - Level: `brand-new` | `adjacent-expert` | `intermediate-gaps` | `advanced-stress-test`
   - Known anchors (for analogies): e.g., "Go goroutines", "C++ RAII", "React hooks"
   - Explicit skips: e.g., "Basic Rust ownership", "What async/await is"

4. **Reading & Learning Modality** (`learningPreferences`)
   - Primary: `visual-diagrams` | `code-first` | `narrative-essays` | `math-derivations` | `high-density-brief`
   - Closure: `autonomous-reflection` | `socratic-coach` | `tough-interviewer` | `hands-on-micro-task` | `zero-gate-reading`

5. **Custom Rules** (Optional) → Saved to `.learning-studio/INSTRUCTIONS.md`

**Uses `AskQuestion` structured choice cards** where available; clean compact bullets in plain terminals.

### Stage 2: Curriculum Generation & Scope Preview
Invokes `als-curriculum-architect` with seed + profile. Presents **Compact Blueprint Preview**:

```
┌─────────────────────────────────────────────────────────────┐
│  Rust Async Runtime Internals                              │
│  2 Tiers · 4 Clusters · 11 Topics · ~4h 15m total          │
├─────────────────────────────────────────────────────────────┤
│  Tier 1: Foundations (1h 30m)                              │
│    [FUT] Future Trait & Poll Semantics (2 topics, 50m)     │
│    [WAK] Waker & Task System (2 topics, 40m)               │
│  Tier 2: Runtime Mechanics (2h 45m)                        │
│    [EXE] Executor Design (3 topics, 1h 15m)                │
│    [IO] Async I/O & Reactor (4 topics, 1h 30m)             │
├─────────────────────────────────────────────────────────────┤
│  ✓ Pruned: Basic Rust ownership, async/await basics        │
│  → Anchors: Go goroutines, C++ move semantics, epoll       │
└─────────────────────────────────────────────────────────────┘
```

**1-Step Approval**: "Approve & Start Topic 1" or natural reply ("Swap Tier 2 for more on Pin/Unpin")

### Stage 3: Deterministic Compilation
Runs `compile-curriculum.py` → writes all workspace files + atomic Git commit.

## Input Modes Supported
| Mode | Trigger | Example |
|------|---------|---------|
| Single Topic | `/als-onboard "Teach me Pin/Unpin in 1hr"` | Urgent unblock |
| Flat List | `/als-onboard --file topics.txt` | Bullet paste, cert objectives |
| Goal Prompt | `/als-onboard --goal "Senior Rust JD, 3 weeks"` | Job description |
| Structured File | `/als-onboard --file syllabus.md` | Canonical 3-level MD, JSON, YAML, CSV |
| Repo Scan | `/als-onboard --repo-scan` | Opt-in: inspect Cargo.toml/package.json |

## Commands
- `/als-onboard [topic|file|prompt]` — Start guided onboarding
- `/als-onboard --file <path>` — Import from structured file
- `/als-onboard --goal <text>` — Goal-driven generation
- `/als-onboard --repo-scan` — Repo-grounded onboarding (opt-in)
- `/als-onboard --preview-only` — Show blueprint without compiling

## Integration
- Calls `ingest-curriculum-source.py` → `.seed-bundle.json`
- Calls `als-curriculum-architect` → `.generated-curriculum.json`
- Runs `compile-curriculum.py` → workspace files
- Triggers `als-pedagogy-analyzer` → `pedagogy-profile.json`
- Auto-starts `/als-teach` on first topic after approval