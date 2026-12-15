---
name: als-profile
description: Inspect and recalibrate learner profile & pedagogy strategy. View active profile, pedagogy-profile.json rationale, and adjust teaching style/pacing mid-course.
version: 5.0.0
author: Agentic Learning Studio
---

# `/als-profile` — Learner Profile & Pedagogy Inspection/Recalibration

## Commands

### `/als-profile show`
Display current learner profile and pedagogy profile in human-readable format:
- Goal, time budget, baseline, preferences
- Active archetype, persona, word count band, widget defaults
- Calibration rationale from `pedagogy-profile.json`

### `/als-profile recalibrate [--reason "..."]`
Trigger `als-pedagogy-analyzer` to regenerate `pedagogy-profile.json` based on:
- Updated learner profile (if edited)
- Accumulated CX telemetry (pacing, highlights, friction)
- Current custom instructions

### `/als-profile set-goal <goal>`
Update `immediateGoal` in learner-profile.json and trigger recalibration.

### `/als-profile set-budget <total_minutes> <session_minutes>`
Update time envelope and trigger curriculum re-compilation (adjusts topic count/depth).

### `/als-profile set-modality <style>`
Update `readingStyle` (visual-diagrams, code-first, narrative-essays, math-derivations, high-density-brief) and recalibrate.

### `/als-profile set-verification <mode>`
Update `verificationPreference` (autonomous-reflection, socratic-coach, tough-interviewer, hands-on-micro-task, zero-gate-reading) and recalibrate.

### `/als-profile add-anchor <anchor>`
Add to `knownAnchors` in learner baseline (used for analogies).

### `/als-profile add-skip <topic>`
Add to `explicitSkips` in learner baseline (pruned from curriculum).

## Example Output
```
📋 Learner Profile: Rust Async Runtime Internals
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Goal:          ship-project (Building Tokio WebSocket multiplexer)
Budget:        240 min total · 30 min/session · 8 topics target
Baseline:      adjacent-expert (Go, C++, epoll)
Skips:         Basic ownership, async/await basics
Modality:      code-first, hands-on-micro-task, Rust

🎯 Pedagogy Profile (calibrated 2026-01-15T18:31Z)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Archetype:     code-craft-iterative
Persona:       pragmatic-staff-mentor
Word Count:    800–1,300 | Max Para: 100 words | Min Visuals: 2
Widget:        interactive-code-workbench (procedural-code)
Jargon Policy: domain-novelties-only
Analogy Anchors: C++ move constructors, Go runtime netpoller
Theme:         slate-clean | Typography: technical-sans
Verification:  practical-micro-task | Mastery Log: pattern-card
Notes:         compact-scannable

Rationale: "Learner has strong C++/Go systems anchors and 30-min sittings aimed at shipping Tokio code. Selected code-craft-iterative with C++ move/epoll analogies, skipping beginner ownership tooltips."

📊 Experience Telemetry
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Completed:     2 topics | Streak: 2 first-try | Avg actual: 26 min
Highlights:    code_block: 5, diagram: 3, paragraph: 1
Drift Flags:   None pending
```

## Integration
- Reads `learner-profile.json`, `pedagogy-profile.json`, `experience-telemetry.json`
- On recalibrate: invokes `als-pedagogy-analyzer` agent
- On budget change: re-runs `als-curriculum-architect` + `compile-curriculum.py --splice-bridge` as needed