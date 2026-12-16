---
name: als-review
description: Run a 3-5 card SM-2 spaced-repetition warmup from the active project's revisions.json. Use at session start or via /als-review [--count N].
compatibility: Universal (Antigravity, Claude Code, Cursor, Codex, Gemini CLI)
metadata:
  version: 5.0.0
---

# `/als-review` — Spaced Repetition Warmup

Fast active-recall session over the active project's due flashcards.
Project-pure: only cards synthesized from this workspace's verified mastery records and notes are eligible (the curated systems foundational deck is only seeded into `pack:system-design` workspaces).

## Workflow

1. Sync the deck (deterministic, 0 tokens):
   ```bash
   python3 skills/als/scripts/update-revisions.py --instance-dir <ws-dir> --sync --json > /tmp/als-revisions.json
   ```
   Resolve `<ws-dir>` as `.learning-studio/` if present, else legacy `.system-design/`. Never read another project's deck.

2. Select due cards from `revisions.json`: `masteryStatus != "mastered"` first, then nearest `nextReviewDate`. Default count: `5` (or `--count N`).

3. Quiz in chat, one card at a time: pose the reality-check prompt, wait for the learner's cold answer, then reveal the invariant + rule of thumb and rate:
   - Misses the invariant -> `needs_review`
   - Rough but directionally right -> `learning`
   - Crisp and complete -> `mastered`

4. Persist each rating immediately:
   ```bash
   python3 skills/als/scripts/update-revisions.py --instance-dir <ws-dir> --update-mastery <REV_ID> <STATUS>
   ```

5. Close with a concise 2-line summary: cards cleared and weakest invariant to revisit next session. Do not advance `CURSOR.md` or log new mastery from review.
