#!/usr/bin/env python3
"""
analyze-pedagogy.py
0-token per-topic crafting directive resolver for Agentic Learning Studio v5.0.

Combines:
  - pedagogy-profile.json (workspace teaching strategy)
  - Topic metadata from manifest.json (epistemicType, estimatedMinutes, etc.)
  - Resolved custom instructions (from resolve-instructions.py)
  - Experience telemetry (CX signals)

Outputs: .crafting-directive-<slug>.json for the specific topic.
"""

from __future__ import annotations
import argparse
import json
import os
import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

# Add scripts to path for imports
SCRIPTS_DIR = Path(__file__).parent
sys.path.insert(0, str(SCRIPTS_DIR))

from resolve_instructions import resolve_instructions, ResolvedInstructions


# ──────────────────────────────────────────────────────────────────────────────
# Data Structures
# ──────────────────────────────────────────────────────────────────────────────

@dataclass
class DriftFlag:
    type: str
    severity: int
    message: str
    autoAdjusted: bool = False


def load_json(path: Path) -> dict:
    if not path.exists():
        return {}
    with open(path, 'r', encoding='utf-8') as f:
        return json.load(f)


# ──────────────────────────────────────────────────────────────────────────────
# Drift Detection
# ──────────────────────────────────────────────────────────────────────────────

def detect_drift(
    telemetry: dict,
    topic_estimated_minutes: int,
    pedagogy_defaults: dict,
    topic_minutes_by_id: Optional[dict[str, int]] = None,
) -> list[DriftFlag]:
    """Analyze experience telemetry for drift signals."""
    flags = []

    if not telemetry or telemetry.get('completedCount', 0) < 2:
        return flags

    # 1. Pacing Overrun: actual > 2x that topic's estimated minutes for 2+ consecutive topics
    events = telemetry.get('events', [])
    recent_completions = [e for e in events[-5:] if e.get('type') == 'topic_completed']
    if len(recent_completions) >= 2:
        overruns = 0
        for event in recent_completions[-2:]:
            details = event.get('details', {}) or {}
            actual = details.get('actualMinutes', 0)
            tid = event.get('topicId') or details.get('topicId', '')
            est = details.get('estimatedMinutes') or (topic_minutes_by_id or {}).get(tid) or topic_estimated_minutes
            if est > 0 and actual > est * 2:
                overruns += 1
        if overruns >= 2:
            flags.append(DriftFlag(
                type="pacing-overrun",
                severity=2,
                message="Last 2 topics took >2x estimated time. Consider tighter prose, more scaffolding.",
                autoAdjusted=True,
            ))

    # 2. Mastery Streak: 3+ consecutive first-try closures
    streak = telemetry.get('firstTryClosureStreak', 0)
    if streak >= 3:
        flags.append(DriftFlag(
            type="mastery-streak",
            severity=1,
            message=f"Learner has {streak} consecutive first-try closures. Can increase density, reduce scaffolding.",
            autoAdjusted=True,
        ))

    # 3. Modality Shift: highlight distribution
    highlights = telemetry.get('highlightNodeDistribution', {})
    total_highlights = sum(highlights.values())
    if total_highlights >= 10:
        # Check concentration
        if highlights.get('code_block', 0) / total_highlights > 0.5:
            flags.append(DriftFlag(
                type="modality-shift",
                severity=1,
                message="High code-block engagement. Consider more code-workbench widgets.",
                autoAdjusted=False,
            ))
        elif highlights.get('diagram', 0) / total_highlights > 0.5:
            flags.append(DriftFlag(
                type="modality-shift",
                severity=1,
                message="High diagram engagement. Consider more visual/spatial explanations.",
                autoAdjusted=False,
            ))

    # 4. Explicit Friction (from recent events)
    recent_friction = [e for e in events[-3:] if e.get('type') == 'explicit_friction']
    for event in recent_friction:
        details = event.get('details', {})
        msg = details.get('message', '').lower()
        if 'wordy' in msg or 'verbose' in msg or 'too long' in msg:
            flags.append(DriftFlag(
                type="explicit-friction",
                severity=2,
                message="User requested less verbose lessons.",
                autoAdjusted=True,
            ))
        elif 'math' in msg or 'formula' in msg or 'derivation' in msg:
            flags.append(DriftFlag(
                type="explicit-friction",
                severity=2,
                message="User requested more mathematical depth.",
                autoAdjusted=True,
            ))
        elif 'analog' in msg or 'metaphor' in msg:
            flags.append(DriftFlag(
                type="explicit-friction",
                severity=1,
                message="User feedback on analogies.",
                autoAdjusted=False,
            ))

    return flags


# ──────────────────────────────────────────────────────────────────────────────
# Directive Compilation
# ──────────────────────────────────────────────────────────────────────────────

def compile_directive(
    topic_meta: dict,
    pedagogy_profile: dict,
    resolved_instructions: ResolvedInstructions,
    telemetry: dict,
    workspace_root: Path,
    domain_pack: str = "byoc",
    brief: bool = False,
    full_depth: bool = False,
    topic_minutes_by_id: Optional[dict[str, int]] = None,
) -> dict:
    """Compile per-topic crafting directive."""

    # Base defaults from pedagogy profile
    defaults = pedagogy_profile.get('defaults', {})
    epistemic_overrides = pedagogy_profile.get('epistemicOverrides', {})

    # Topic-specific epistemic type
    epistemic_type = topic_meta.get('epistemicType', 'mechanistic-systems')
    override = epistemic_overrides.get(epistemic_type, {})

    # Valid v5 widget classes (starter-pack suggestions & learner policies)
    valid_widgets = {
        'fault-injection-simulator', 'interactive-code-workbench', 'parameter-intuition-sandbox',
        'step-through-execution-tracer', 'branching-scenario-simulator', 'diagram-only', 'none-calm-reader',
    }
    recommended_widget = topic_meta.get('recommendedWidget')
    if recommended_widget not in valid_widgets:
        recommended_widget = None

    # Load learner profile early so onboarding context feeds the entire directive
    learner = {}
    learner_profile_path = workspace_root / "learner-profile.json"
    if not learner_profile_path.exists():
        learner_profile_path = workspace_root / ".learning-studio" / "learner-profile.json"
    if learner_profile_path.exists():
        learner = load_json(learner_profile_path)
    learner_prefs = learner.get('learningPreferences') or {}
    learner_baseline = learner.get('learnerBaseline') or {}

    # Resolve contextual visual policy (learner profile overrides profile default)
    visual_policy_to_widget_policy = {
        'contextual-only': 'contextual-only',
        'minimal-paper': 'minimal-paper',
        'visual-forward': 'require-recommended',
        'interactive-when-helpful': 'interactive-preferred',
    }
    widget_policy = (
        visual_policy_to_widget_policy.get(learner_prefs.get('visualPolicy'))
        or defaults.get('widgetPolicy')
        or 'contextual-only'
    )

    # Resolve widget class contextually:
    # - minimal-paper keeps calm reader/diagram-only baseline unless no fallback exists
    # - contextual-only / require-recommended respects per-topic recommendedWidget when present
    # - interactive-preferred favors override/default interactive widget when topic is only diagram/none
    base_widget = override.get('defaultWidgetClass', defaults.get('defaultWidgetClass', 'diagram-only'))
    if widget_policy == 'minimal-paper':
        resolved_widget = 'none-calm-reader' if recommended_widget == 'none-calm-reader' else 'diagram-only'
    elif widget_policy in ('contextual-only', 'require-recommended'):
        resolved_widget = recommended_widget or base_widget
    elif widget_policy == 'interactive-preferred':
        resolved_widget = (
            base_widget
            if recommended_widget in (None, 'diagram-only', 'none-calm-reader')
            else recommended_widget
        )
    else:
        resolved_widget = recommended_widget or base_widget

    analogy_anchors = list(defaults.get('analogyAnchorDomains') or [])
    if not analogy_anchors:
        analogy_anchors = list((learner.get('learnerContext') or {}).get('preferredAnalogies') or []) or list(learner_baseline.get('knownAnchors') or [])

    persona = defaults.get('persona', 'side-by-side-mentor')
    if learner_prefs.get('mentorVoice') and persona in ('', 'pragmatic-staff-mentor', 'side-by-side-mentor'):
        persona = learner_prefs['mentorVoice']

    explanation_flow = learner_prefs.get('explanationFlow') or defaults.get('explanationFlow') or 'adaptive-per-topic'
    depth_philosophy = learner_prefs.get('depthPhilosophy') or defaults.get('depthPhilosophy') or 'pretext-first-clarity'

    # Start with workspace defaults
    directive = {
        'domainPack': domain_pack,
        'epistemicType': epistemic_type,
        'pedagogicalArchetype': override.get('pedagogicalArchetype', defaults.get('pedagogicalArchetype', 'first-principles-mechanistic')),
        'persona': persona,
        'explanationFlow': explanation_flow,
        'depthPhilosophy': depth_philosophy,
        'wordCountBand': list(override.get('wordCountBand', defaults.get('wordCountBand', [800, 1500]))),
        'maxParagraphWords': defaults.get('maxParagraphWords', 120),
        'minVisualBlocks': override.get('minVisualBlocks', defaults.get('minVisualBlocks', 2)),
        'widgetClass': resolved_widget,
        'widgetPolicy': widget_policy,
        'jargonTooltipPolicy': defaults.get('jargonTooltipPolicy', 'unpack-everything'),
        'analogyAnchors': analogy_anchors,
        'codeLanguage': learner_prefs.get('preferredCodeLanguage') or 'python',
        'verificationMode': defaults.get('verificationMode', 'practical-micro-task'),
        'masteryLogFormat': defaults.get('masteryLogFormat', 'adr'),
    }
    if recommended_widget:
        directive['recommendedWidget'] = recommended_widget

    # Apply topic-specific adjustments
    estimated_minutes = topic_meta.get('estimatedMinutes', 30)
    if estimated_minutes <= 15:
        # Micro-lesson: compress everything
        directive['wordCountBand'] = [max(200, directive['wordCountBand'][0] // 2), max(400, directive['wordCountBand'][1] // 2)]
        directive['maxParagraphWords'] = min(80, directive['maxParagraphWords'])
        directive['minVisualBlocks'] = max(1, directive['minVisualBlocks'] - 1)
        if directive['widgetClass'] not in ['diagram-only', 'none-calm-reader']:
            directive['widgetClass'] = 'diagram-only'

    # Apply drift auto-adjustments
    drift_flags = detect_drift(
        telemetry,
        estimated_minutes,
        defaults,
        topic_minutes_by_id=topic_minutes_by_id,
    )
    for flag in drift_flags:
        if flag.autoAdjusted:
            if flag.type == 'pacing-overrun':
                directive['wordCountBand'] = [int(directive['wordCountBand'][0] * 0.8), int(directive['wordCountBand'][1] * 0.8)]
                directive['maxParagraphWords'] = min(90, directive['maxParagraphWords'])
                directive['jargonTooltipPolicy'] = 'unpack-everything'
            elif flag.type == 'mastery-streak':
                directive['wordCountBand'] = [int(directive['wordCountBand'][0] * 0.9), int(directive['wordCountBand'][1] * 0.9)]
                directive['jargonTooltipPolicy'] = 'domain-novelties-only'
                directive['minVisualBlocks'] = max(1, directive['minVisualBlocks'] - 1)
            elif flag.type == 'explicit-friction':
                pass

    # Explicit turn pacing flags override bands deterministically
    if brief:
        directive['wordCountBand'] = [max(350, int(directive['wordCountBand'][0] * 0.55)), min(800, int(directive['wordCountBand'][1] * 0.55))]
        directive['maxParagraphWords'] = min(85, directive['maxParagraphWords'])
    elif full_depth:
        directive['wordCountBand'] = [max(1400, int(directive['wordCountBand'][0] * 1.35)), max(2400, int(directive['wordCountBand'][1] * 1.4))]
        directive['minVisualBlocks'] = max(2, directive['minVisualBlocks'])

    if widget_policy == 'minimal-paper':
        directive['minVisualBlocks'] = min(1, directive['minVisualBlocks'])

    # Build optional learner-context snapshot so crafter/auditor always have real pretext
    learner_context_snapshot = _learner_context_snapshot(learner)

    # Build final directive with metadata
    result = {
        'schemaVersion': '5.0',
        'topicId': topic_meta.get('topicId', 'unknown'),
        'generatedAt': _utc_now_iso(),
        **directive,
        'topicBrief': _topic_brief(topic_meta),
        'resolvedCustomInstructions': resolved_instructions.for_crafting_directive(),
        'teachingAdaptiveness': _load_teaching_adaptiveness(workspace_root),
        'driftFlags': [asdict(f) for f in drift_flags],
    }
    if learner_context_snapshot:
        result['learnerContext'] = learner_context_snapshot
    return result


def _learner_context_snapshot(learner: dict) -> dict:
    """Compact situational context forwarded from learner-profile.json into every directive."""
    if not learner or not isinstance(learner, dict):
        return {}
    snap: dict[str, Any] = {}
    for key in ('immediateGoal', 'goalContext'):
        val = learner.get(key)
        if val:
            snap[key] = val
    baseline = learner.get('learnerBaseline') or {}
    for key in ('familiarityLevel', 'knownAnchors', 'explicitSkips'):
        val = baseline.get(key)
        if val:
            snap[key] = val
    ctx = learner.get('learnerContext') or {}
    if isinstance(ctx, dict):
        for key, val in ctx.items():
            if val:
                snap[key] = val
    return snap


def _load_teaching_adaptiveness(workspace_root: Path) -> dict:
    """Load active-project generic teaching takeaways logged by /als-complete."""
    ta_path = workspace_root / "teaching-adaptiveness.json"
    if not ta_path.exists():
        return {'genericTakeaways': [], 'recentHistory': []}
    data = load_json(ta_path)
    takeaways = data.get('genericTakeaways') or []
    if not isinstance(takeaways, list):
        takeaways = []
    history = data.get('history') or []
    if not isinstance(history, list):
        history = []
    return {
        'genericTakeaways': [str(t).strip() for t in takeaways if str(t).strip()][-15:],
        'recentHistory': history[-5:],
    }


def _topic_brief(topic_meta: dict) -> dict:
    """Curriculum-authored teaching anchors the crafter must honour for this topic."""
    brief = {'title': topic_meta.get('title', '')}
    for key in ('understandSpec', 'signOffGate', 'misconception', 'realWorldExample', 'calculator'):
        value = topic_meta.get(key)
        if value:
            brief[key] = value
    return brief


# ──────────────────────────────────────────────────────────────────────────────
# Main
# ──────────────────────────────────────────────────────────────────────────────

def main() -> int:
    parser = argparse.ArgumentParser(
        prog="analyze-pedagogy",
        description="Generate per-topic crafting directive from pedagogy profile + topic metadata"
    )
    parser.add_argument("--topic-id", required=True, help="Topic ID (e.g., topic.1.1.1)")
    parser.add_argument("--workspace", type=Path, default=Path.cwd(), help="Workspace root")
    parser.add_argument("--output", type=Path, help="Output directive file (default: .learning-studio/lessons/.crafting-directive-<slug>.json)")
    parser.add_argument("--brief", action="store_true", help="Compress word-count band for a quick/focused lesson")
    parser.add_argument("--full-depth", action="store_true", help="Expand word-count band for deep architectural coverage")
    parser.add_argument("--instruct", type=str, default=None, help="Ephemeral turn-level teaching instruction")

    args = parser.parse_args()

    workspace_root = args.workspace
    ws_dir = workspace_root / ".learning-studio"
    try:
        from studio_paths import find_workspace_root, get_workspace_dir
        _found_root = find_workspace_root(workspace_root)
        if _found_root:
            ws_dir = get_workspace_dir(_found_root)
    except Exception:
        pass
    if not ws_dir.exists() and (workspace_root / ".system-design").exists():
        ws_dir = workspace_root / ".system-design"

    # Load manifest to get topic metadata & per-topic minute lookup
    manifest = load_json(ws_dir / "manifest.json")
    topic_meta = None
    topic_minutes_by_id: dict[str, int] = {}

    def _collect_minutes(clusters):
        for cluster in clusters or []:
            for t in cluster.get('topics', []) or []:
                tid = t.get('topicId') or t.get('id')
                if tid and isinstance(t.get('estimatedMinutes'), (int, float)):
                    topic_minutes_by_id[tid] = int(t['estimatedMinutes'])

    def _find_topic(clusters):
        for cluster in clusters or []:
            for topic in cluster.get('topics', []) or []:
                if topic.get('topicId') == args.topic_id or topic.get('id') == args.topic_id:
                    return topic
        return None

    for tier in manifest.get('tiers', []) or []:
        _collect_minutes(tier.get('clusters', []))
        if not topic_meta:
            topic_meta = _find_topic(tier.get('clusters', []))
    _collect_minutes((manifest.get('curriculum') or {}).get('clusters', []))
    if not topic_meta:
        topic_meta = _find_topic((manifest.get('curriculum') or {}).get('clusters', []))
    if topic_meta:
        topic_meta = dict(topic_meta)
        topic_meta.setdefault('topicId', args.topic_id)
        topic_meta.setdefault('epistemicType', 'mechanistic-systems')
        topic_meta.setdefault('estimatedMinutes', 30)

    if not topic_meta:
        print(f"Error: Topic {args.topic_id} not found in manifest", file=sys.stderr)
        return 1

    # Load pedagogy profile
    pedagogy_profile = load_json(ws_dir / "pedagogy-profile.json")
    if not pedagogy_profile:
        print("Error: pedagogy-profile.json not found. Run als-pedagogy-analyzer first.", file=sys.stderr)
        return 1

    # Load telemetry
    telemetry = load_json(ws_dir / "experience-telemetry.json")

    # Resolve custom instructions (including optional turn ephemeral --instruct)
    resolved_instructions = resolve_instructions(workspace_root, turn_ephemeral=args.instruct or "")

    # Compile directive
    domain_pack = manifest.get('domainPack') or ('system-design' if 'curriculum' in manifest else 'byoc')
    directive = compile_directive(
        topic_meta=topic_meta,
        pedagogy_profile=pedagogy_profile,
        resolved_instructions=resolved_instructions,
        telemetry=telemetry,
        workspace_root=ws_dir,
        domain_pack=domain_pack,
        brief=args.brief,
        full_depth=args.full_depth,
        topic_minutes_by_id=topic_minutes_by_id,
    )

    # Output path
    if args.output:
        output_path = args.output
    else:
        slug = args.topic_id.replace('topic.', '').replace('.', '-')
        output_path = ws_dir / "lessons" / f".crafting-directive-{slug}.json"

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(directive, indent=2), encoding='utf-8')

    print(f"Directive written to {output_path}")
    print(f"  Archetype: {directive['pedagogicalArchetype']}")
    print(f"  Word count: {directive['wordCountBand']}")
    print(f"  Widget: {directive['widgetClass']}")
    print(f"  Drift flags: {len(directive['driftFlags'])}")
    ta_count = len((directive.get('teachingAdaptiveness') or {}).get('genericTakeaways') or [])
    if ta_count:
        print(f"  Teaching takeaways: {ta_count}")

    return 0


if __name__ == "__main__":
    sys.exit(main())