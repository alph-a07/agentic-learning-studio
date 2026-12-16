---
name: als-config
description: View or dynamically update studio settings (theme, typography preset, delivery channel, notes structure, domain pack) in Agentic Learning Studio.
argument-hint: "[key] [value]"
compatibility: Universal (Antigravity, Claude Code, Cursor, Codex)
metadata:
  version: 5.0.0
---

# /als-config

Inspect or dynamically update `<ws-dir>/settings.json` (`.learning-studio/` v5.0 or legacy `.system-design/`): `artifactStyle`/`themeId` (incl. `solarized-ink`, `forest-zen`), `typographyPreset` (`technical-sans`/`editorial-serif`/`focus-readable`), `deliveryChannel`, `notesStructure`, `domainPack`, `offlineMode`. Settings can also be updated directly in the visual dashboard on `http://localhost:8420`.

> **Note**: Lessons are strictly delivered as interactive HTML artifacts featuring embedded simulators and collision-aware tooltips. Active-learning notes are compiled into Markdown upon topic verification.

## Instructions

1. **If arguments are provided** (e.g. `artifactStyle midnight-neon` or `notesStructure per-cluster`):
   ```bash
   python3 ~/.system-design-studio/skills/system-design-studio/scripts/merge-settings.py \
     --settings .system-design/settings.json \
     --key "$1" --value "$2"
   ```
2. **If no arguments are provided**:
   - Read `.system-design/settings.json` and display current configuration:
     - `artifactStyle`: visual CSS theme
     - `notesStructure`: `per-topic`, `per-cluster`, `per-tier`, or `single-file`
     - `notesDir`: target directory for active-learning notes
