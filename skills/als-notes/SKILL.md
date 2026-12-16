---
name: als-notes
description: List or view project-scoped active learning study notes with clickable links in Agentic Learning Studio (any domain).
argument-hint: "[topic]"
compatibility: Universal (Antigravity, Claude Code, Cursor, Codex)
metadata:
  version: 5.0.0
---

# /als-notes

Notes live under the workspace `notes/` directory regardless of state-dir name (`.learning-studio/` v5.0 or legacy `.system-design/`).

Display direct clickable links (`file:///...`) to all active-learning study notes generated in this project, or read and edit notes live in the visual dashboard on `http://localhost:8420`.

## Value to User
- **Fast Future Reference**: Access clean, agentic reference notes synthesized from topic context, failure modes, sizing bounds, and your highlighted passages.
- **Auto vs. Manual Control**: When `autoGenerateNotes` is enabled, notes compile seamlessly on completion. If disabled, generate notes on demand whenever you want.

## Instructions

1. **List project notes**:
   ```bash
   sds notes
   ```
2. **Manually generate or recompile a note** (e.g. when auto-notes is disabled):
   ```bash
   python3 ~/.system-design-studio/skills/system-design-studio/scripts/generate-notes.py --topic-id [topic]
   ```
3. **Display structured note links**:
   - Format results as a tidy table or bullet list organized by Tier and Cluster.
   - Use absolute file links: `[<note-name>](file:///<path-to-note.md>)`.
   - Notes are structured for quick re-reads: Core Context & Problem Space, Failure Modes & Bottleneck Mechanics, Core Architectural Invariant, Trade-Offs & Sizing Reference, and Highlighted Passages.
