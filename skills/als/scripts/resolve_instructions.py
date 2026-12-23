#!/usr/bin/env python3
"""
resolve-instructions.py
6-level Custom Instructions parser, merger, and CLI editor for Agentic Learning Studio v5.0.

Precedence (highest → lowest):
  1. Turn Ephemeral        — `--instruct "..."` or chat request for this lesson only
  2. Project Component Section — `.learning-studio/INSTRUCTIONS.md` (## Lesson Crafter, ## Study Notes, etc.)
  3. Project Global Section    — `.learning-studio/INSTRUCTIONS.md` (## Global)
  4. User Machine-Global       — `~/.learning-studio/USER-INSTRUCTIONS.md`
  5. Analyzer Profile          — `.learning-studio/pedagogy-profile.json` (defaults)
  6. Studio Defaults           — `resources/settings-template.json` / built-in defaults
"""

from __future__ import annotations
import argparse
import json
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

# ──────────────────────────────────────────────────────────────────────────────
# Data Structures
# ──────────────────────────────────────────────────────────────────────────────

@dataclass
class InstructionLayer:
    """A single layer in the precedence hierarchy."""
    name: str
    source: str  # file path or "builtin"
    content: dict[str, str]  # section_key -> instruction text
    raw_markdown: str = ""

    def get(self, section: str, default: str = "") -> str:
        return self.content.get(section, default)


@dataclass
class ResolvedInstructions:
    """Fully merged instructions with provenance tracking."""
    layers: list[InstructionLayer] = field(default_factory=list)
    turn_ephemeral: str = ""

    # Immutable engine invariants that CANNOT be overridden
    ENGINE_INVARIANTS = frozenset([
        "active_project_isolation",
        "valid_json_ast_output",
        "dom_js_id_coherence",
        "headless_node_syntax_validity",
        "atomic_file_writes",
        "git_history_safety",
    ])

    @staticmethod
    def get_global_dir() -> Path:
        """Delegate to studio_paths."""
        from studio_paths import get_global_dir
        return get_global_dir()

    def merged(self) -> dict[str, str]:
        """Return merged instructions: lower layers fill gaps left by higher layers."""
        sections = [
            "Global",
            "Curriculum & Pacing",
            "Lesson Crafter",
            "Visuals & Formatting",
            "Verification & Sounding Board",
            "Study Notes",
        ]
        result = {}
        for section in sections:
            # Start from lowest precedence
            value = ""
            for layer in reversed(self.layers):
                if layer.get(section):
                    value = layer.get(section)
            # Turn ephemeral overrides everything
            if self.turn_ephemeral and section == "Global":
                value = self.turn_ephemeral + ("\n\n" + value if value else "")
            result[section] = value
        return result

    def for_crafting_directive(self) -> dict:
        """Format for inclusion in .crafting-directive-<slug>.json"""
        return {
            "turnEphemeral": self.turn_ephemeral or None,
            "projectSection": {k: v for k, v in self.layers[1].content.items()} if len(self.layers) > 1 else {},
            "projectGlobal": self.layers[2].get("Global") if len(self.layers) > 2 else None,
            "userGlobal": self.layers[3].get("Global") if len(self.layers) > 3 else None,
            "analyzerProfile": {k: v for k, v in self.layers[4].content.items()} if len(self.layers) > 4 else {},
            "studioDefaults": {k: v for k, v in self.layers[5].content.items()} if len(self.layers) > 5 else {},
        }

    def check_invariants(self, user_instructions: dict[str, str]) -> list[str]:
        """Verify user instructions don't attempt to override engine invariants."""
        violations = []
        merged_text = "\n".join(user_instructions.values()).lower()
        for invariant in self.ENGINE_INVARIANTS:
            # Heuristic: check if user tries to disable core safety features
            if invariant.replace("_", " ") in merged_text and any(
                kw in merged_text for kw in ["disable", "turn off", "ignore", "bypass", "override"]
            ):
                violations.append(f"Attempt to override engine invariant: {invariant}")
        return violations


# ──────────────────────────────────────────────────────────────────────────────
# Parsing
# ──────────────────────────────────────────────────────────────────────────────

SECTION_PATTERN = re.compile(r"^##\s+(.+?)\s*$", re.MULTILINE)

DEFAULT_SECTIONS = [
    "Global",
    "Curriculum & Pacing",
    "Lesson Crafter",
    "Visuals & Formatting",
    "Verification & Sounding Board",
    "Study Notes",
]

def parse_instructions_markdown(markdown: str) -> dict[str, str]:
    """Extract ## Section → content blocks from Markdown."""
    result = {section: "" for section in DEFAULT_SECTIONS}

    # Find all ## headings and their content
    matches = list(SECTION_PATTERN.finditer(markdown))
    for i, match in enumerate(matches):
        section_name = match.group(1).strip()
        start = match.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(markdown)
        content = markdown[start:end].strip()

        # Map to canonical section names (case-insensitive fuzzy match)
        canonical = match_section(section_name)
        if canonical:
            result[canonical] = content

    return result


def match_section(name: str) -> Optional[str]:
    """Fuzzy match section name to canonical."""
    name_lower = name.lower().strip()
    if not name_lower:
        return None
    for canonical in DEFAULT_SECTIONS:
        if canonical.lower() == name_lower:
            return canonical
        # Partial matches
        if name_lower in canonical.lower() or canonical.lower() in name_lower:
            return canonical
    return None


def load_layer(name: str, path: Path) -> InstructionLayer:
    """Load an instruction layer from a Markdown file."""
    if not path.exists():
        return InstructionLayer(name=name, source=str(path), content={s: "" for s in DEFAULT_SECTIONS})
    md = path.read_text(encoding="utf-8")
    return InstructionLayer(
        name=name,
        source=str(path),
        content=parse_instructions_markdown(md),
        raw_markdown=md,
    )


def load_analyzer_profile_layer(profile_path: Path) -> InstructionLayer:
    """Extract instruction-relevant defaults from pedagogy-profile.json."""
    if not profile_path.exists():
        return InstructionLayer(name="Analyzer Profile", source=str(profile_path), content={s: "" for s in DEFAULT_SECTIONS})

    with open(profile_path, "r", encoding="utf-8") as f:
        profile = json.load(f)

    defaults = profile.get("defaults", {})
    content = {
        "Global": (
            f"Pedagogical archetype: {defaults.get('pedagogicalArchetype', 'unset')}. "
            f"Persona: {defaults.get('persona', 'unset')}. "
            f"Flow: {defaults.get('explanationFlow', 'adaptive-per-topic')}. "
            f"Depth: {defaults.get('depthPhilosophy', 'pretext-first-clarity')}."
        ),
        "Curriculum & Pacing": f"Word count band: {defaults.get('wordCountBand', 'unset')}. Verification: {defaults.get('verificationMode', 'unset')}.",
        "Lesson Crafter": f"Jargon policy: {defaults.get('jargonTooltipPolicy', 'unset')}. Code language from learner profile. Analogy anchors: {', '.join(defaults.get('analogyAnchorDomains', []))}.",
        "Visuals & Formatting": (
            f"Theme: {defaults.get('recommendedThemeId', 'unset')}. "
            f"Typography: {defaults.get('typographyPreset', 'unset')}. "
            f"Min visuals: {defaults.get('minVisualBlocks', 'unset')}. "
            f"Widget: {defaults.get('defaultWidgetClass', 'unset')} (policy: {defaults.get('widgetPolicy', 'contextual-only')}). "
            f"Max paragraph words: {defaults.get('maxParagraphWords', 'unset')}."
        ),
        "Verification & Sounding Board": f"Mode: {defaults.get('verificationMode', 'unset')}. Mastery log format: {defaults.get('masteryLogFormat', 'unset')}.",
        "Study Notes": f"Density: {defaults.get('notesDensity', 'unset')}.",
    }
    return InstructionLayer(
        name="Analyzer Profile",
        source=str(profile_path),
        content=content,
    )


def load_studio_defaults_layer() -> InstructionLayer:
    """Built-in studio defaults (lowest precedence)."""
    content = {
        "Global": "Warm, direct, side-by-side mentoring. Pick top-down or bottom-up order per topic — never force a single lesson template.",
        "Curriculum & Pacing": "Standard topic granularity (~30-45 min). Balanced prerequisite ordering adapted to learner background.",
        "Lesson Crafter": "Pretext and plain-English intuition before lower-level mechanics. Code examples in learner's preferred language. Ground analogies in what the learner already knows.",
        "Visuals & Formatting": "Slate-clean theme. Technical-sans typography. Contextual visuals only: default to clear prose, code, and simple static sketches; add simulators, workbenches, or animated SVGs only where they genuinely clarify.",
        "Verification & Sounding Board": "Practical micro-task or causal-reasoning verification. ADR-style mastery log. Compact scannable notes.",
        "Study Notes": "Per-topic Markdown files with highlights, mental models, takeaways, and open questions.",
    }
    return InstructionLayer(
        name="Studio Defaults",
        source="builtin",
        content=content,
    )


# ──────────────────────────────────────────────────────────────────────────────
# Resolution (main entry point)
# ──────────────────────────────────────────────────────────────────────────────

def resolve_instructions(
    workspace_root: Path,
    turn_ephemeral: str = "",
) -> ResolvedInstructions:
    """
    Resolve all 6 layers of custom instructions for the active workspace.
    """
    from studio_paths import get_global_dir, get_global_instructions_path, get_workspace_dir

    global_dir = get_global_dir()
    ws = get_workspace_dir(workspace_root) or (workspace_root / ".learning-studio")

    layers = [
        # Layer 1: Turn Ephemeral (handled separately via turn_ephemeral param)
        InstructionLayer(name="Turn Ephemeral", source="runtime", content={}, raw_markdown=""),

        # Layer 2: Project Component Sections
        load_layer("Project Sections", ws / "INSTRUCTIONS.md"),

        # Layer 3: Project Global Section (extracted from same file, but lower precedence)
        # Note: We parse the same file but treat ## Global as lower than other sections
        # This is handled in parse_instructions_markdown by section ordering

        # Layer 4: User Machine-Global
        load_layer("User Global", get_global_instructions_path()),

        # Layer 5: Analyzer Profile
        load_analyzer_profile_layer(ws / "pedagogy-profile.json"),

        # Layer 6: Studio Defaults
        load_studio_defaults_layer(),
    ]

    # Adjust: Project Global is part of Project INSTRUCTIONS.md but lower than component sections
    # We'll handle this by creating a synthetic layer for ## Global only
    project_instructions = ws / "INSTRUCTIONS.md"
    if project_instructions.exists():
        md = project_instructions.read_text(encoding="utf-8")
        # Extract just the ## Global section
        global_match = re.search(r"^##\s+Global\s*$(.*?)(?=^##\s|\Z)", md, re.MULTILINE | re.DOTALL)
        global_content = global_match.group(1).strip() if global_match else ""
        if global_content:
            layers.insert(2, InstructionLayer(
                name="Project Global",
                source=str(project_instructions),
                content={"Global": global_content},
            ))

    resolved = ResolvedInstructions(layers=layers, turn_ephemeral=turn_ephemeral)
    return resolved


# ──────────────────────────────────────────────────────────────────────────────
# CLI: /als-instructions add/edit/show
# ──────────────────────────────────────────────────────────────────────────────

def cmd_show(args: argparse.Namespace) -> int:
    from studio_paths import find_workspace_root, get_global_instructions_path

    root = find_workspace_root()
    if args.global_scope:
        path = get_global_instructions_path()
        print(f"# User Global Instructions ({path})\n")
        print(path.read_text(encoding="utf-8") if path.exists() else "(empty)")
        return 0

    if not root:
        print("No workspace found. Run `als init` first.", file=sys.stderr)
        return 1

    ws_instructions = root / ".learning-studio" / "INSTRUCTIONS.md"
    print(f"# Project Instructions ({ws_instructions})\n")
    print(ws_instructions.read_text(encoding="utf-8") if ws_instructions.exists() else "(empty)")
    return 0


def cmd_add(args: argparse.Namespace) -> int:
    from studio_paths import find_workspace_root, get_global_instructions_path

    target_path = get_global_instructions_path() if args.global_scope else (
        find_workspace_root() / ".learning-studio" / "INSTRUCTIONS.md"
    )

    if not target_path.exists():
        # Create from template
        template = Path(__file__).parent.parent / "resources" / "INSTRUCTIONS-template.md"
        if template.exists():
            target_path.write_text(template.read_text(encoding="utf-8"), encoding="utf-8")
        else:
            target_path.write_text("# Custom Instructions\n\n## Global\n\n", encoding="utf-8")

    # Read current
    current = target_path.read_text(encoding="utf-8")

    # Append or replace section
    section_header = f"## {args.section}"
    if section_header in current:
        # Replace existing section
        pattern = rf"(^## {re.escape(args.section)}\s*$(.*?))(?=^##\s|\Z)"
        replacement = f"## {args.section}\n\n{args.text}\n"
        current = re.sub(pattern, replacement, current, flags=re.MULTILINE | re.DOTALL)
    else:
        # Append new section before end
        current = current.rstrip() + f"\n\n## {args.section}\n\n{args.text}\n"

    target_path.write_text(current, encoding="utf-8")
    print(f"Updated {args.section} in {target_path}")
    return 0


def cmd_edit(args: argparse.Namespace) -> int:
    """Open instructions in $EDITOR."""
    import subprocess
    from studio_paths import find_workspace_root, get_global_instructions_path

    target_path = get_global_instructions_path() if args.global_scope else (
        find_workspace_root() / ".learning-studio" / "INSTRUCTIONS.md"
    )

    editor = os.environ.get("EDITOR", "vim")
    subprocess.run([editor, str(target_path)])
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="resolve-instructions")
    sub = parser.add_subparsers(dest="command", required=True)

    # show
    p_show = sub.add_parser("show", help="Display current instructions")
    p_show.add_argument("--global", dest="global_scope", action="store_true", help="Show user-global instructions")
    p_show.set_defaults(func=cmd_show)

    # add
    p_add = sub.add_parser("add", help="Add or update a section")
    p_add.add_argument("section", choices=[
        "Global", "Curriculum & Pacing", "Lesson Crafter",
        "Visuals & Formatting", "Verification & Sounding Board", "Study Notes"
    ])
    p_add.add_argument("text", help="Instruction text")
    p_add.add_argument("--global", dest="global_scope", action="store_true", help="Edit user-global instructions")
    p_add.set_defaults(func=cmd_add)

    # edit
    p_edit = sub.add_parser("edit", help="Open instructions in $EDITOR")
    p_edit.add_argument("--global", dest="global_scope", action="store_true", help="Edit user-global instructions")
    p_edit.set_defaults(func=cmd_edit)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())