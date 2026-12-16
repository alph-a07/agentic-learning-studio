#!/usr/bin/env python3
"""
studio_paths.py
Canonical path resolver for Agentic Learning Studio v5.0 workspaces.
Primary identity: `.learning-studio/`. Legacy `.system-design/` workspaces
(v4.x) are resolved transparently when no `.learning-studio/` exists, so
existing repos keep working without a forced migration (`als migrate`
optionally upgrades them in place).
"""

from __future__ import annotations
import os
from pathlib import Path
from typing import Optional, Tuple

# ──────────────────────────────────────────────────────────────────────────────
# Constants
# ──────────────────────────────────────────────────────────────────────────────

WORKSPACE_DIR_NAME = ".learning-studio"
LEGACY_WORKSPACE_DIR_NAME = ".system-design"
GLOBAL_DIR_NAME = ".learning-studio"

REQUIRED_WORKSPACE_FILES = [
    "manifest.json",
    "settings.json",
    "learner-profile.json",
    "pedagogy-profile.json",
    "experience-telemetry.json",
    "INSTRUCTIONS.md",
    "CURSOR.md",
    "CURRICULUM.md",
    "MASTERY-LOG.md",
    "revisions.json",
]

REQUIRED_WORKSPACE_DIRS = [
    "highlights",
    "lessons",
    "notes",
]

# ──────────────────────────────────────────────────────────────────────────────
# Global (user-level) directory
# ──────────────────────────────────────────────────────────────────────────────

def get_global_dir() -> Path:
    """Return the global config directory ($ALS_GLOBAL_DIR or ~/.learning-studio/)."""
    env_dir = os.environ.get("ALS_GLOBAL_DIR")
    if env_dir:
        return Path(os.path.expanduser(env_dir))
    return Path.home() / GLOBAL_DIR_NAME


def ensure_global_dir() -> Path:
    """Create global directory and default files if they don't exist."""
    global_dir = get_global_dir()
    global_dir.mkdir(parents=True, exist_ok=True)

    # Default user instructions template
    user_instructions = global_dir / "USER-INSTRUCTIONS.md"
    if not user_instructions.exists():
        user_instructions.write_text(
            "# User Global Custom Instructions\n\n"
            "> Applies to ALL projects across this machine.\n"
            "> Edit via `/als-instructions global` or directly.\n\n"
            "## Global\n\n"
            "## Curriculum & Pacing\n\n"
            "## Lesson Crafter\n\n"
            "## Visuals & Formatting\n\n"
            "## Verification & Sounding Board\n\n"
            "## Study Notes\n",
            encoding="utf-8"
        )

    # Default settings
    settings_file = global_dir / "settings.json"
    if not settings_file.exists():
        import json
        default_settings = {
            "$schemaVersion": "5.0",
            "artifactStyle": "html",
            "typographyPreset": "technical-sans",
            "deliveryChannel": "artifact-first-html",
            "notesStructure": "per-topic",
            "themeId": "slate-clean",
            "autoCommit": True,
            "offlineMode": True,
        }
        settings_file.write_text(json.dumps(default_settings, indent=2), encoding="utf-8")

    return global_dir


# ──────────────────────────────────────────────────────────────────────────────
# Workspace (project-level) directory resolution
# ──────────────────────────────────────────────────────────────────────────────

def find_workspace_root(start: Optional[Path] = None) -> Optional[Path]:
    """
    Walk up from `start` (or cwd) to find a directory containing
    `.learning-studio/` (preferred) or a legacy `.system-design/`.
    Returns the workspace root (parent of the state directory), or
    None if not found. An edit distance of one directory level is
    preferred: `.learning-studio/` wins over `.system-design/` when
    both exist in the same parent.
    """
    cwd = Path(start or os.getcwd()).resolve()
    for parent in [cwd] + list(cwd.parents):
        for candidate_name in (WORKSPACE_DIR_NAME, LEGACY_WORKSPACE_DIR_NAME):
            candidate = parent / candidate_name
            if candidate.is_dir() and (candidate / "manifest.json").exists():
                return parent
    return None


def get_workspace_dir(workspace_root: Optional[Path] = None) -> Path:
    """Return the `.learning-studio/` directory for the active workspace."""
    root = workspace_root or find_workspace_root()
    if not root:
        raise RuntimeError(
            "No Agentic Learning Studio workspace found. "
            "Run `als init` or `als onboard` to create one."
        )
    primary = root / WORKSPACE_DIR_NAME
    if primary.is_dir():
        return primary
    legacy = root / LEGACY_WORKSPACE_DIR_NAME
    if legacy.is_dir():
        return legacy
    return primary


def ensure_workspace_dir(workspace_root: Path) -> Path:
    """Create workspace directory structure and required files."""
    ws_dir = workspace_root / WORKSPACE_DIR_NAME
    ws_dir.mkdir(parents=True, exist_ok=True)

    for subdir in REQUIRED_WORKSPACE_DIRS:
        (ws_dir / subdir).mkdir(parents=True, exist_ok=True)

    return ws_dir


# ──────────────────────────────────────────────────────────────────────────────
# High-level accessors for specific files
# ──────────────────────────────────────────────────────────────────────────────

class WorkspacePaths:
    """Convenience accessor for all workspace file paths."""

    def __init__(self, workspace_root: Optional[Path] = None):
        self.root = workspace_root or find_workspace_root()
        if not self.root:
            raise RuntimeError("No workspace found. Run `als init` first.")
        self.ws = get_workspace_dir(self.root)

    @property
    def manifest(self) -> Path: return self.ws / "manifest.json"
    @property
    def settings(self) -> Path: return self.ws / "settings.json"
    @property
    def learner_profile(self) -> Path: return self.ws / "learner-profile.json"
    @property
    def pedagogy_profile(self) -> Path: return self.ws / "pedagogy-profile.json"
    @property
    def experience_telemetry(self) -> Path: return self.ws / "experience-telemetry.json"
    @property
    def instructions(self) -> Path: return self.ws / "INSTRUCTIONS.md"
    @property
    def cursor(self) -> Path: return self.ws / "CURSOR.md"
    @property
    def curriculum(self) -> Path: return self.ws / "CURRICULUM.md"
    @property
    def mastery_log(self) -> Path: return self.ws / "MASTERY-LOG.md"
    @property
    def revisions(self) -> Path: return self.ws / "revisions.json"
    @property
    def highlights_dir(self) -> Path: return self.ws / "highlights"
    @property
    def lessons_dir(self) -> Path: return self.ws / "lessons"
    @property
    def notes_dir(self) -> Path: return self.ws / "notes"

    def lesson_html(self, slug: str) -> Path:
        return self.lessons_dir / f"{slug}.html"

    def lesson_directive(self, slug: str) -> Path:
        return self.lessons_dir / f".crafting-directive-{slug}.json"

    def lesson_generated(self, slug: str) -> Path:
        return self.lessons_dir / f".generated-{slug}.json"

    def highlight_file(self, slug: str) -> Path:
        return self.highlights_dir / f"{slug}.json"


def get_global_instructions_path() -> Path:
    return get_global_dir() / "USER-INSTRUCTIONS.md"


def get_global_settings_path() -> Path:
    return get_global_dir() / "settings.json"


# ──────────────────────────────────────────────────────────────────────────────
# Validation
# ──────────────────────────────────────────────────────────────────────────────

def validate_workspace(workspace_root: Path) -> Tuple[bool, list[str]]:
    """Check that workspace has all required files and directories."""
    ws_dir = workspace_root / WORKSPACE_DIR_NAME
    missing = []

    for f in REQUIRED_WORKSPACE_FILES:
        if not (ws_dir / f).exists():
            missing.append(f)

    for d in REQUIRED_WORKSPACE_DIRS:
        if not (ws_dir / d).is_dir():
            missing.append(d + "/")

    return (len(missing) == 0, missing)


# ──────────────────────────────────────────────────────────────────────────────
# CLI entrypoint for debugging
# ──────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import sys
    import json

    cmd = sys.argv[1] if len(sys.argv) > 1 else "info"

    if cmd == "global":
        ensure_global_dir()
        print(json.dumps({"global_dir": str(get_global_dir())}, indent=2))

    elif cmd == "workspace":
        try:
            ws = WorkspacePaths()
            print(json.dumps({
                "workspace_root": str(ws.root),
                "workspace_dir": str(ws.ws),
                "files": {
                    "manifest": str(ws.manifest),
                    "settings": str(ws.settings),
                    "learner_profile": str(ws.learner_profile),
                    "pedagogy_profile": str(ws.pedagogy_profile),
                    "experience_telemetry": str(ws.experience_telemetry),
                    "instructions": str(ws.instructions),
                    "cursor": str(ws.cursor),
                    "curriculum": str(ws.curriculum),
                    "mastery_log": str(ws.mastery_log),
                    "revisions": str(ws.revisions),
                },
                "dirs": {
                    "highlights": str(ws.highlights_dir),
                    "lessons": str(ws.lessons_dir),
                    "notes": str(ws.notes_dir),
                }
            }, indent=2))
        except RuntimeError as e:
            print(json.dumps({"error": str(e)}), indent=2)
            sys.exit(1)

    elif cmd == "validate":
        root = find_workspace_root()
        if not root:
            print(json.dumps({"valid": False, "error": "No workspace found"}))
            sys.exit(1)
        valid, missing = validate_workspace(root)
        print(json.dumps({"valid": valid, "missing": missing}, indent=2))

    else:
        print("Usage: studio_paths.py [global|workspace|validate]")