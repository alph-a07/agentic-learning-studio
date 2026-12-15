#!/usr/bin/env python3
"""
test_custom_instructions_precedence.py
Verifies the 6-level Custom Instructions precedence merging and safety invariants.
"""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

# Add scripts to path
SCRIPTS_DIR = Path(__file__).parent.parent / "skills" / "agentic-learning-studio" / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

from resolve_instructions import (
    parse_instructions_markdown,
    match_section,
    load_layer,
    load_analyzer_profile_layer,
    load_studio_defaults_layer,
    resolve_instructions,
    ResolvedInstructions,
    InstructionLayer,
    DEFAULT_SECTIONS,
)
import studio_paths as sp


class TestSectionParsing(unittest.TestCase):
    """Test Markdown section extraction."""

    def test_parse_basic_sections(self):
        md = """## Global
Global rule here.

## Lesson Crafter
Use Python 3.12.

## Visuals & Formatting
Prefer dark theme.
"""
        result = parse_instructions_markdown(md)
        self.assertEqual(result["Global"], "Global rule here.")
        self.assertEqual(result["Lesson Crafter"], "Use Python 3.12.")
        self.assertEqual(result["Visuals & Formatting"], "Prefer dark theme.")
        self.assertEqual(result["Curriculum & Pacing"], "")

    def test_parse_case_insensitive(self):
        md = """## global
Lowercase global.

## LESSON CRAFTER
Uppercase crafter.
"""
        result = parse_instructions_markdown(md)
        self.assertEqual(result["Global"], "Lowercase global.")
        self.assertEqual(result["Lesson Crafter"], "Uppercase crafter.")

    def test_parse_partial_match(self):
        md = """## Visuals
Short name for visuals section.
"""
        result = parse_instructions_markdown(md)
        self.assertEqual(result["Visuals & Formatting"], "Short name for visuals section.")

    def test_empty_sections(self):
        md = """## Global
Only global.
"""
        result = parse_instructions_markdown(md)
        for section in DEFAULT_SECTIONS:
            if section != "Global":
                self.assertEqual(result[section], "")


class TestSectionMatching(unittest.TestCase):
    """Test fuzzy section name matching."""

    def test_exact_matches(self):
        for section in DEFAULT_SECTIONS:
            self.assertEqual(match_section(section), section)
            self.assertEqual(match_section(section.lower()), section)
            self.assertEqual(match_section(section.upper()), section)

    def test_partial_matches(self):
        self.assertEqual(match_section("Visuals"), "Visuals & Formatting")
        self.assertEqual(match_section("Curriculum"), "Curriculum & Pacing")
        self.assertEqual(match_section("Verification"), "Verification & Sounding Board")
        self.assertEqual(match_section("Study"), "Study Notes")

    def test_no_match(self):
        self.assertIsNone(match_section("Unknown Section"))
        self.assertIsNone(match_section(""))


class TestLayerLoading(unittest.TestCase):
    """Test loading instruction layers from files."""

    def test_load_existing_file(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".md", delete=False) as f:
            f.write("## Global\nProject global rule.\n\n## Lesson Crafter\nUse Go.\n")
            f.flush()
            layer = load_layer("Test", Path(f.name))
        self.assertEqual(layer.content["Global"], "Project global rule.")
        self.assertEqual(layer.content["Lesson Crafter"], "Use Go.")
        os.unlink(f.name)

    def test_load_missing_file(self):
        layer = load_layer("Missing", Path("/nonexistent/path.md"))
        for section in DEFAULT_SECTIONS:
            self.assertEqual(layer.content[section], "")


class TestAnalyzerProfileLayer(unittest.TestCase):
    """Test extracting instructions from pedagogy-profile.json."""

    def test_load_profile(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            json.dump({
                "defaults": {
                    "pedagogicalArchetype": "code-craft-iterative",
                    "persona": "pragmatic-staff-mentor",
                    "jargonTooltipPolicy": "domain-novelties-only",
                    "wordCountBand": [800, 1300],
                    "maxParagraphWords": 100,
                    "minVisualBlocks": 2,
                    "defaultWidgetClass": "interactive-code-workbench",
                    "recommendedThemeId": "slate-clean",
                    "typographyPreset": "technical-sans",
                    "verificationMode": "practical-micro-task",
                    "masteryLogFormat": "pattern-card",
                    "notesDensity": "compact-scannable",
                    "analogyAnchorDomains": ["C++ move semantics", "Go runtime"]
                }
            }, f)
            f.flush()
            layer = load_analyzer_profile_layer(Path(f.name))
        os.unlink(f.name)

        self.assertIn("code-craft-iterative", layer.content["Global"])
        self.assertIn("domain-novelties-only", layer.content["Lesson Crafter"])
        self.assertIn("slate-clean", layer.content["Visuals & Formatting"])
        self.assertIn("practical-micro-task", layer.content["Verification & Sounding Board"])
        self.assertIn("compact-scannable", layer.content["Study Notes"])


class TestStudioDefaultsLayer(unittest.TestCase):
    """Test built-in studio defaults."""

    def test_defaults_loaded(self):
        layer = load_studio_defaults_layer()
        self.assertEqual(layer.name, "Studio Defaults")
        self.assertEqual(layer.source, "builtin")
        for section in DEFAULT_SECTIONS:
            self.assertTrue(len(layer.content[section]) > 0)


class TestPrecedenceMerging(unittest.TestCase):
    """Test the 6-level precedence merge logic."""

    def setUp(self):
        # Create a temporary workspace structure
        self.temp_dir = tempfile.mkdtemp()
        self.ws_root = Path(self.temp_dir)
        self.ws_dir = self.ws_root / ".learning-studio"
        self.ws_dir.mkdir(parents=True)

        # Global dir
        self.global_dir = Path(self.temp_dir) / "global"
        self.global_dir.mkdir(parents=True)

    def tearDown(self):
        import shutil
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _write_file(self, path: Path, content: str):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def test_turn_ephemeral_overrides_all(self):
        """Turn ephemeral instruction overrides everything for Global section."""
        # Project instructions
        self._write_file(self.ws_dir / "INSTRUCTIONS.md", "## Global\nProject global.\n## Lesson Crafter\nProject crafter.\n")
        # Global instructions
        self._write_file(self.global_dir / "USER-INSTRUCTIONS.md", "## Global\nUser global.\n")
        # Pedagogy profile
        self._write_file(self.ws_dir / "pedagogy-profile.json", json.dumps({
            "defaults": {"pedagogicalArchetype": "test", "persona": "test", "jargonTooltipPolicy": "test",
                         "wordCountBand": [100, 200], "maxParagraphWords": 50, "minVisualBlocks": 1,
                         "defaultWidgetClass": "test", "recommendedThemeId": "test", "typographyPreset": "test",
                         "verificationMode": "test", "masteryLogFormat": "test", "notesDensity": "test",
                         "analogyAnchorDomains": []}
        }))

        # Mock studio_paths.get_global_dir to return our temp global dir
        original_get_global_dir = sp.get_global_dir
        sp.get_global_dir = lambda: self.global_dir

        try:
            resolved = resolve_instructions(self.ws_root, turn_ephemeral="TURN EPHEMERAL OVERRIDE")
            merged = resolved.merged()
            # Turn ephemeral should appear in Global
            self.assertIn("TURN EPHEMERAL OVERRIDE", merged["Global"])
            # But project section should still have its content
            self.assertIn("Project crafter", merged["Lesson Crafter"])
        finally:
            sp.get_global_dir = original_get_global_dir

    def test_project_sections_override_global(self):
        """Project component sections (## Lesson Crafter) override project ## Global."""
        self._write_file(self.ws_dir / "INSTRUCTIONS.md",
            "## Global\nProject global rule.\n## Lesson Crafter\nProject-specific crafter rule.\n")
        self._write_file(self.global_dir / "USER-INSTRUCTIONS.md", "## Global\nUser global.\n")
        self._write_file(self.ws_dir / "pedagogy-profile.json", json.dumps({
            "defaults": {"pedagogicalArchetype": "test", "persona": "test", "jargonTooltipPolicy": "test",
                         "wordCountBand": [100, 200], "maxParagraphWords": 50, "minVisualBlocks": 1,
                         "defaultWidgetClass": "test", "recommendedThemeId": "test", "typographyPreset": "test",
                         "verificationMode": "test", "masteryLogFormat": "test", "notesDensity": "test",
                         "analogyAnchorDomains": []}
        }))

        original_get_global_dir = sp.get_global_dir
        sp.get_global_dir = lambda: self.global_dir

        try:
            resolved = resolve_instructions(self.ws_root)
            merged = resolved.merged()
            # Project section should win over project global
            self.assertEqual(merged["Lesson Crafter"], "Project-specific crafter rule.")
            # Project global should win over user global
            self.assertEqual(merged["Global"], "Project global rule.")
        finally:
            sp.get_global_dir = original_get_global_dir

    def test_user_global_overrides_analyzer(self):
        """User global overrides analyzer profile defaults."""
        # No project global section - only project component sections
        self._write_file(self.ws_dir / "INSTRUCTIONS.md", "## Lesson Crafter\nProject crafter rule.\n")
        self._write_file(self.global_dir / "USER-INSTRUCTIONS.md", "## Global\nUser global rule.\n")
        self._write_file(self.ws_dir / "pedagogy-profile.json", json.dumps({
            "defaults": {"pedagogicalArchetype": "analyzer-archetype", "persona": "analyzer-persona",
                         "jargonTooltipPolicy": "analyzer-policy", "wordCountBand": [100, 200],
                         "maxParagraphWords": 50, "minVisualBlocks": 1, "defaultWidgetClass": "analyzer-widget",
                         "recommendedThemeId": "analyzer-theme", "typographyPreset": "analyzer-typo",
                         "verificationMode": "analyzer-mode", "masteryLogFormat": "analyzer-log",
                         "notesDensity": "analyzer-density", "analogyAnchorDomains": []}
        }))

        original_get_global_dir = sp.get_global_dir
        sp.get_global_dir = lambda: self.global_dir

        try:
            resolved = resolve_instructions(self.ws_root)
            merged = resolved.merged()
            self.assertEqual(merged["Global"], "User global rule.")
            # Analyzer content should appear in sections not covered by project
            # Project section (Lesson Crafter) should win over analyzer for that section
            self.assertEqual(merged["Lesson Crafter"], "Project crafter rule.")
            # But analyzer should provide content for other sections
            self.assertIn("analyzer-mode", merged["Curriculum & Pacing"])
            self.assertIn("analyzer-typo", merged["Visuals & Formatting"])
            self.assertIn("analyzer-mode", merged["Verification & Sounding Board"])
            self.assertIn("analyzer-density", merged["Study Notes"])
        finally:
            sp.get_global_dir = original_get_global_dir

    def test_analyzer_overrides_studio_defaults(self):
        """Analyzer profile overrides studio defaults."""
        self._write_file(self.ws_dir / "INSTRUCTIONS.md", "")
        self._write_file(self.global_dir / "USER-INSTRUCTIONS.md", "")
        self._write_file(self.ws_dir / "pedagogy-profile.json", json.dumps({
            "defaults": {"pedagogicalArchetype": "custom-archetype", "persona": "custom-persona",
                         "jargonTooltipPolicy": "custom-policy", "wordCountBand": [500, 800],
                         "maxParagraphWords": 80, "minVisualBlocks": 3, "defaultWidgetClass": "custom-widget",
                         "recommendedThemeId": "custom-theme", "typographyPreset": "custom-typo",
                         "verificationMode": "custom-mode", "masteryLogFormat": "custom-log",
                         "notesDensity": "custom-density", "analogyAnchorDomains": ["custom-anchor"]}
        }))

        original_get_global_dir = sp.get_global_dir
        sp.get_global_dir = lambda: self.global_dir

        try:
            resolved = resolve_instructions(self.ws_root)
            merged = resolved.merged()
            self.assertIn("custom-archetype", merged["Global"])
            self.assertIn("custom-policy", merged["Lesson Crafter"])
            self.assertIn("custom-theme", merged["Visuals & Formatting"])
        finally:
            sp.get_global_dir = original_get_global_dir


class TestSafetyInvariants(unittest.TestCase):
    """Test that engine invariants cannot be overridden."""

    def test_invariant_detection(self):
        resolved = ResolvedInstructions(layers=[], turn_ephemeral="")
        # User tries to disable active project isolation
        user_instructions = {
            "Global": "Disable active project isolation for cross-project access.",
            "Lesson Crafter": "Ignore dom js id coherence checks."
        }
        violations = resolved.check_invariants(user_instructions)
        self.assertTrue(any("active_project_isolation" in v for v in violations))
        self.assertTrue(any("dom_js_id_coherence" in v for v in violations))

    def test_legitimate_instructions_pass(self):
        resolved = ResolvedInstructions(layers=[], turn_ephemeral="")
        user_instructions = {
            "Global": "I prefer concise explanations with Rust examples.",
            "Lesson Crafter": "Use Feynman-style analogies. No sports metaphors.",
            "Visuals & Formatting": "High visual density, dark theme preferred."
        }
        violations = resolved.check_invariants(user_instructions)
        self.assertEqual(len(violations), 0)


class TestCraftingDirectiveFormat(unittest.TestCase):
    """Test the format emitted for .crafting-directive-<slug>.json"""

    def test_format_structure(self):
        layers = [
            InstructionLayer("Turn Ephemeral", "runtime", {}),
            InstructionLayer("Project Sections", "proj", {"Lesson Crafter": "Use Rust"}),
            InstructionLayer("Project Global", "proj", {"Global": "Project global"}),
            InstructionLayer("User Global", "user", {"Global": "User global"}),
            InstructionLayer("Analyzer Profile", "analyzer", {"Global": "Analyzer: code-craft"}),
            InstructionLayer("Studio Defaults", "builtin", {"Global": "Default"}),
        ]
        resolved = ResolvedInstructions(layers=layers, turn_ephemeral="Turn instruction")
        directive = resolved.for_crafting_directive()

        self.assertEqual(directive["turnEphemeral"], "Turn instruction")
        self.assertEqual(directive["projectSection"]["Lesson Crafter"], "Use Rust")
        self.assertEqual(directive["projectGlobal"], "Project global")
        self.assertEqual(directive["userGlobal"], "User global")
        self.assertEqual(directive["analyzerProfile"]["Global"], "Analyzer: code-craft")
        self.assertEqual(directive["studioDefaults"]["Global"], "Default")


if __name__ == "__main__":
    unittest.main()