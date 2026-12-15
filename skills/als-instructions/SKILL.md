---
name: als-instructions
description: Manage multi-scope custom instructions for the Agentic Learning Studio. View, add, or edit instructions at project or global scope. Instructions are merged with 6-level precedence and adversarially audited at lesson generation time.
version: 5.0.0
author: Agentic Learning Studio
---

# `/als-instructions` — Custom Instructions Management

## Overview
Custom Instructions in ALS are **structured, multi-scope, deterministically merged, and enforced by an explicit adversarial audit gate (Check #0)** in the pedagogy auditor. This skill provides the CLI for managing them.

## Precedence Hierarchy (Highest → Lowest)

| Rank | Scope | Source | Persistence |
|------|-------|--------|-------------|
| 1 | **Turn Ephemeral** | `/als-teach --instruct "..."` | Current turn only |
| 2 | **Project Component Section** | `.learning-studio/INSTRUCTIONS.md` (`## Lesson Crafter`, `## Study Notes`, etc.) | Project Git repo |
| 3 | **Project Global Section** | `.learning-studio/INSTRUCTIONS.md` (`## Global`) | Project Git repo |
| 4 | **User Machine-Global** | `~/.learning-studio/USER-INSTRUCTIONS.md` | Machine-wide |
| 5 | **Analyzer Profile** | `.learning-studio/pedagogy-profile.json` (defaults) | Project Git repo |
| 6 | **Studio Defaults** | Built-in | Shipped default |

## Commands

### `/als-instructions show [--global]`
Display current instructions. With `--global`, shows `~/.learning-studio/USER-INSTRUCTIONS.md`. Otherwise shows project `.learning-studio/INSTRUCTIONS.md`.

### `/als-instructions add <section> <text> [--global]`
Add or update a section. Sections: `Global`, `Curriculum & Pacing`, `Lesson Crafter`, `Visuals & Formatting`, `Verification & Sounding Board`, `Study Notes`.

### `/als-instructions edit [--global]`
Open instructions in `$EDITOR` (default: `vim`).

### `/als-instructions explain`
Show the precedence hierarchy and how instructions flow into `.crafting-directive-<slug>.json`.

## Integration with Lesson Generation

Before every `/als-teach`, `scripts/analyze-pedagogy.py` calls `resolve_instructions()` to produce `resolvedCustomInstructions` in the crafting directive. The `als-pedagogy-auditor` then runs **Check #0**:

> **Check #0 — Custom Instructions Compliance Gate (Hard Blocker)**
> Enumerate every active rule in `crafting-directive.json → resolvedCustomInstructions`. Verify 1:1 compliance in the authored draft. If the user specified "Use Go 1.23 snippets" and the draft contains Python, or "No sports analogies" and one appears, immediately return `REVISIONS_REQUIRED` citing the exact violated instruction.

## Safety Invariants (Cannot Be Overridden)
User instructions **CAN** override: natural language, word count, tone, code language, disabling JS simulators, custom note headings, disabling closure gates.

User instructions **CANNOT** override:
1. Active-project filesystem isolation
2. Valid JSON AST output schemas required by `lesson_builder.py`
3. DOM-to-JS ID coherence and headless Node syntax validity
4. Atomic file writes and Git history safety

## Examples

```bash
# View project instructions
/als-instructions show

# View global (machine-wide) instructions
/als-instructions show --global

# Add a project-specific rule for code examples
/als-instructions add "Lesson Crafter" "All code examples must use Rust 2024 edition with full type annotations. No unwrap() in production paths."

# Add a global preference
/als-instructions add "Global" "I am a Staff Backend Engineer. Prefer concise paragraphs, high visual density, and anchor distributed systems concepts to database internals when helpful." --global

# Edit in your editor
/als-instructions edit
```