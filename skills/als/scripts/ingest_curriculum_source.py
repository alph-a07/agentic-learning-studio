#!/usr/bin/env python3
"""
ingest-curriculum-source.py
Multi-format seed extractor for Agentic Learning Studio v5.0.

Accepts:
  - Single topic / urgent unblock (raw text)
  - Flat topic list / messy bullet paste
  - Goal / job description prompt
  - Repo-grounded onboarding (opt-in)
  - Structured syllabus file (.md, .json, .yaml, .csv, .txt)

Outputs: .seed-bundle.json with classified input and extracted topic candidates.
"""

from __future__ import annotations
import argparse
import csv
import json
import os
import re
import sys
try:
    import yaml  # optional; stdlib fallback handles YAML syllabi without third-party deps
except ImportError:
    yaml = None
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any, Optional


def _safe_load_yaml(text: str) -> Any:
    """Parse YAML via PyYAML if available, or fall back to JSON / key-list structure."""
    if yaml is not None:
        return yaml.safe_load(text)
    stripped = text.strip()
    if not stripped:
        return {}
    try:
        return json.loads(stripped)
    except Exception:
        pass
    items = []
    for line in stripped.splitlines():
        m = re.match(r"^\s*-\s+(?:title:\s*)?(.+?)\s*$", line)
        if m:
            val = m.group(1).strip().strip('"').strip("'")
            if val:
                items.append({"title": val})
    return items if items else {}

# ──────────────────────────────────────────────────────────────────────────────
# Data Structures
# ──────────────────────────────────────────────────────────────────────────────

@dataclass
class TopicCandidate:
    """A topic extracted from any input source."""
    title: str
    raw_spec: str = ""
    raw_gate: str = ""
    source_line: int = 0
    metadata: dict = None

    def __post_init__(self):
        if self.metadata is None:
            self.metadata = {}


@dataclass
class SeedBundle:
    """Normalized output from ingestion."""
    input_mode: str  # single_topic, flat_list, rough_outline, goal_prompt, repo_manifest, structured_file
    domain_hint: str = ""
    time_budget_hint: Optional[int] = None  # total minutes
    session_length_hint: Optional[int] = None
    known_anchors: list[str] = None
    explicit_skips: list[str] = None
    goal_context: str = ""
    topic_candidates: list[TopicCandidate] = None
    raw_input: str = ""

    def __post_init__(self):
        if self.known_anchors is None:
            self.known_anchors = []
        if self.explicit_skips is None:
            self.explicit_skips = []
        if self.topic_candidates is None:
            self.topic_candidates = []


# ──────────────────────────────────────────────────────────────────────────────
# Input Classification
# ──────────────────────────────────────────────────────────────────────────────

def classify_input(text: str, file_path: Optional[Path] = None) -> str:
    """Classify the input into one of the supported modes."""
    text_lower = text.lower().strip()

    # Check for structured file formats first
    if file_path:
        suffix = file_path.suffix.lower()
        if suffix in ['.json', '.yaml', '.yml']:
            try:
                if suffix == '.json':
                    data = json.loads(text)
                else:
                    data = _safe_load_yaml(text)
                if isinstance(data, dict) and ('tiers' in data or 'clusters' in data or 'topics' in data):
                    return 'structured_file'
                if isinstance(data, list) and all(isinstance(x, dict) for x in data):
                    return 'structured_file'
            except Exception:
                pass
        elif suffix == '.csv':
            return 'structured_file'
        elif suffix in ['.md', '.txt']:
            # Check for canonical 3-level markdown
            if re.search(r'^#\s+Tier\s+\d+', text, re.MULTILINE | re.IGNORECASE):
                return 'structured_file'

    # Single topic / urgent unblock
    if len(text.split('\n')) <= 3 and any(kw in text_lower for kw in [
        'teach me', 'explain', 'understand', 'learn', 'how does', 'what is',
        'i have', 'tonight', 'this week', 'urgent', 'quick', 'crash course'
    ]):
        return 'single_topic'

    # Goal / job description prompt
    _strong_goal = any(kw in text_lower for kw in [
        'job description', 'prepare me', 'prep me', 'job prep', 'interview prep',
    ])
    _weak_goal = any(kw in text_lower for kw in [
        'jd ', 'role:', 'requirements:', 'senior ', 'staff ',
        'career', 'roadmap', 'mins/day', 'minutes/day', 'per day', 'weeks at', 'weeks of'
    ])
    if _strong_goal or (_weak_goal and len(text) > 110):
        return 'goal_prompt'

    # Flat list / rough outline (bullet points, numbered)
    bullet_lines = [l for l in text.split('\n') if re.match(r'^[\s]*[-*•]\s+', l) or re.match(r'^[\s]*\d+\.\s+', l)]
    if len(bullet_lines) >= 3 and len(bullet_lines) / max(1, len(text.split('\n'))) > 0.3:
        return 'flat_list'

    # Default: treat as rough outline
    return 'rough_outline'


# ──────────────────────────────────────────────────────────────────────────────
# Extractors per Input Mode
# ──────────────────────────────────────────────────────────────────────────────

def extract_single_topic(text: str) -> list[TopicCandidate]:
    """Extract a single topic from urgent unblock request."""
    # Try to find the core topic
    patterns = [
        r'(?:teach me|explain|understand|learn)\s+(.+?)(?:\s+(?:in|for|tonight|this week|quickly))',
        r'(?:how does|what is)\s+(.+?)(?:\s+(?:work|work\?))',
        r'^\s*(.+?)\s*$',
    ]
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            title = match.group(1).strip().rstrip('?.,!')
            if len(title) > 3:
                return [TopicCandidate(title=title, raw_spec=text, metadata={'urgent': True})]
    # Fallback: use first sentence
    first_sentence = text.split('.')[0].strip()
    return [TopicCandidate(title=first_sentence[:100], raw_spec=text)]


def extract_flat_list(text: str) -> list[TopicCandidate]:
    """Extract topics from bullet/numbered list."""
    topics = []
    lines = text.split('\n')
    for i, line in enumerate(lines):
        # Match bullet or numbered items
        match = re.match(r'^[\s]*[-*•]\s+(.+)$', line) or re.match(r'^[\s]*\d+\.\s+(.+)$', line)
        if match:
            content = match.group(1).strip()
            # Try to split title from spec (e.g., "Topic — Spec" or "Topic: Spec")
            if '—' in content:
                title, spec = content.split('—', 1)
            elif ':' in content and not content.startswith('http'):
                title, spec = content.split(':', 1)
            else:
                title, spec = content, ''
            topics.append(TopicCandidate(
                title=title.strip(),
                raw_spec=spec.strip(),
                source_line=i + 1
            ))
    return topics


def extract_goal_prompt(text: str) -> list[TopicCandidate]:
    """Extract topic candidates from a goal/job description."""
    # This is a heuristic extractor - the LLM architect will do the real work
    # We just extract key phrases that look like competencies/topics
    topics = []

    # Look for bullet points in the text
    bullet_topics = extract_flat_list(text)
    if bullet_topics:
        return bullet_topics

    # Look for capitalized phrases that might be technologies/concepts
    # e.g., "Rust async", "Kubernetes", "System Design"
    tech_pattern = r'\b([A-Z][a-z]+(?:\s+[A-Z][a-z]+)*(?:\s+(?:async|internals|runtime|compiler|patterns|architecture|design))?)\b'
    matches = re.findall(tech_pattern, text)
    seen = set()
    for match in matches:
        if len(match) > 3 and match not in seen:
            seen.add(match)
            topics.append(TopicCandidate(title=match, raw_spec=f"Extracted from goal: {text[:200]}", metadata={'from_goal': True}))

    return topics[:20]  # Cap at 20


def extract_structured_file(text: str, file_path: Path) -> list[TopicCandidate]:
    """Extract from structured files (JSON, YAML, CSV, canonical Markdown)."""
    topics = []
    suffix = file_path.suffix.lower()

    try:
        if suffix == '.json':
            data = json.loads(text)
            topics.extend(_extract_from_json(data))
        elif suffix in ['.yaml', '.yml']:
            data = _safe_load_yaml(text)
            topics.extend(_extract_from_json(data))  # Same logic
        elif suffix == '.csv':
            topics.extend(_extract_from_csv(text))
        elif suffix in ['.md', '.txt']:
            topics.extend(_extract_from_canonical_markdown(text))
    except Exception as e:
        # Fallback to flat list extraction
        topics.extend(extract_flat_list(text))

    return topics


def _extract_from_json(data: Any, prefix: str = "") -> list[TopicCandidate]:
    """Recursively extract topics from JSON/YAML structure."""
    topics = []
    if isinstance(data, list):
        for i, item in enumerate(data):
            if isinstance(item, dict):
                title = item.get('title') or item.get('topic') or item.get('name') or f"Item {i+1}"
                spec = item.get('spec') or item.get('description') or item.get('understandSpec') or ''
                gate = item.get('gate') or item.get('signOffGate') or item.get('tick_off_when') or ''
                topics.append(TopicCandidate(title=str(title), raw_spec=str(spec), raw_gate=str(gate), metadata=item))
            elif isinstance(item, str):
                topics.append(TopicCandidate(title=item, source_line=0))
    elif isinstance(data, dict):
        # Check for tier/cluster structure
        if 'tiers' in data:
            for tier in data['tiers']:
                topics.extend(_extract_from_json(tier, prefix + "Tier "))
        elif 'clusters' in data:
            for cluster in data['clusters']:
                topics.extend(_extract_from_json(cluster, prefix + "Cluster "))
        elif 'topics' in data:
            topics.extend(_extract_from_json(data['topics'], prefix))
        else:
            # Single topic object
            title = data.get('title') or data.get('topic') or data.get('name') or 'Unnamed'
            spec = data.get('spec') or data.get('description') or data.get('understandSpec') or ''
            gate = data.get('gate') or data.get('signOffGate') or data.get('tick_off_when') or ''
            topics.append(TopicCandidate(title=str(title), raw_spec=str(spec), raw_gate=str(gate), metadata=data))
    return topics


def _extract_from_csv(text: str) -> list[TopicCandidate]:
    """Extract topics from CSV text."""
    topics = []
    reader = csv.DictReader(text.splitlines())
    for i, row in enumerate(reader):
        title = row.get('title') or row.get('topic') or row.get('name') or row.get('Title') or f"Row {i+1}"
        spec = row.get('spec') or row.get('description') or row.get('understandSpec') or row.get('Spec') or ''
        gate = row.get('gate') or row.get('signOffGate') or row.get('tick_off_when') or row.get('Gate') or ''
        topics.append(TopicCandidate(title=str(title), raw_spec=str(spec), raw_gate=str(gate), source_line=i+1, metadata=row))
    return topics


def _extract_from_canonical_markdown(text: str) -> list[TopicCandidate]:
    """Extract from canonical 3-level Markdown (# Tier N → ## [Code] Cluster → - [ ] Topic — Spec — *Tick off when:*)."""
    topics = []
    lines = text.split('\n')
    current_tier = ""
    current_cluster = ""

    for i, line in enumerate(lines):
        # Tier heading
        tier_match = re.match(r'^#\s+Tier\s+(\d+)\s*(.*)$', line, re.IGNORECASE)
        if tier_match:
            current_tier = f"Tier {tier_match.group(1)}"
            continue

        # Cluster heading
        cluster_match = re.match(r'^##\s+(\d+\.)?\s*\[([A-Z]{2,4})\]\s+(.+)$', line)
        if cluster_match:
            current_cluster = f"[{cluster_match.group(2)}] {cluster_match.group(3).strip()}"
            continue

        # Topic checkbox
        topic_match = re.match(r'^-\s*\[[\sxX]\]\s+(.+?)\s*—\s*(.+?)\s*—\s*\*Tick off when:\s*(.+)\*$', line)
        if topic_match:
            title = topic_match.group(1).strip()
            spec = topic_match.group(2).strip()
            gate = topic_match.group(3).strip()
            topics.append(TopicCandidate(
                title=title,
                raw_spec=spec,
                raw_gate=gate,
                source_line=i + 1,
                metadata={'tier': current_tier, 'cluster': current_cluster}
            ))

    return topics


def extract_repo_manifest(workspace_path: Path) -> list[TopicCandidate]:
    """Extract curriculum topics from repository manifests (opt-in)."""
    topics = []
    manifests = {
        'package.json': ('JavaScript/TypeScript', ['dependencies', 'devDependencies']),
        'Cargo.toml': ('Rust', ['dependencies', 'dev-dependencies']),
        'pyproject.toml': ('Python', ['project.dependencies', 'tool.poetry.dependencies']),
        'go.mod': ('Go', ['require']),
        'pom.xml': ('Java/Maven', ['dependencies']),
        'build.gradle': ('Java/Gradle', ['dependencies']),
    }

    for manifest_name, (lang, dep_keys) in manifests.items():
        manifest_path = workspace_path / manifest_name
        if manifest_path.exists():
            topics.append(TopicCandidate(
                title=f"{lang} Dependency Architecture",
                raw_spec=f"Analyze {manifest_name} dependency graph and architectural implications",
                metadata={'repo_manifest': manifest_name, 'language': lang}
            ))
            break  # Only process first found manifest for now

    return topics


# ──────────────────────────────────────────────────────────────────────────────
# Time Budget Extraction
# ──────────────────────────────────────────────────────────────────────────────

def extract_time_budget(text: str) -> tuple[Optional[int], Optional[int]]:
    """Extract total budget and session length from text."""
    total_minutes = None
    session_minutes = None

    # Total budget patterns
    total_patterns = [
        r'(\d+)\s*(?:hours?|hrs?|h)\b',
        r'(\d+)\s*(?:minutes?|mins?|m)\b',
        r'(\d+)\s*(?:weeks?|wks?)\b',
    ]
    for pattern in total_patterns:
        matches = re.findall(pattern, text, re.IGNORECASE)
        if matches:
            val = int(matches[0])
            if 'week' in pattern:
                total_minutes = val * 5 * 60  # Assume 5 days/week, 1hr/day
            elif 'hour' in pattern or 'hr' in pattern:
                total_minutes = val * 60
            else:
                total_minutes = val
            break

    # Session length patterns
    session_patterns = [
        r'(?:per\s+)?(?:session|sitting|day)\s*(?:of\s*)?(\d+)\s*(?:minutes?|mins?|m)\b',
        r'(\d+)\s*(?:minutes?|mins?|m)\s*(?:per\s+)?(?:session|sitting|day)',
        r'(?:session|sitting)\s*(?:length|duration)\s*[:=]\s*(\d+)',
    ]
    for pattern in session_patterns:
        matches = re.findall(pattern, text, re.IGNORECASE)
        if matches:
            session_minutes = int(matches[0])
            break

    return total_minutes, session_minutes


def extract_anchors_and_skips(text: str) -> tuple[list[str], list[str]]:
    """Extract known anchors and explicit skips."""
    anchors = []
    skips = []

    # Known anchors
    anchor_patterns = [
        r'(?:i know|i\'m familiar with|background in|experience with|already know)\s+([^.]+)',
        r'(?:anchor|analogy|build on)\s+([^.]+)',
    ]
    for pattern in anchor_patterns:
        matches = re.findall(pattern, text, re.IGNORECASE)
        for match in matches:
            anchors.extend([a.strip() for a in re.split(r',| and |;', match)])

    # Explicit skips
    skip_patterns = [
        r'(?:skip|don\'t need|no need for|already know)\s+([^.]+)',
        r'(?:exclude|omit)\s+([^.]+)',
    ]
    for pattern in skip_patterns:
        matches = re.findall(pattern, text, re.IGNORECASE)
        for match in matches:
            skips.extend([s.strip() for s in re.split(r',| and |;', match)])

    return anchors[:10], skips[:10]


def extract_domain_hint(text: str) -> str:
    """Guess the domain from text content."""
    domain_keywords = {
        'system-design': ['distributed', 'consensus', 'raft', 'paxos', 'kafka', 'redis', 'database', 'sharding', 'load balancer', 'microservice', 'tcp', 'udp', 'http', 'grpc'],
        'rust-internals': ['rust', 'tokio', 'async', 'pin', 'unpin', 'future', 'poll', 'waker', 'ownership', 'borrow', 'lifetime', 'unsafe'],
        'ml-theory': ['transformer', 'attention', 'gradient', 'backprop', 'neural', 'llm', 'training', 'inference', 'fine-tun', 'embedding'],
        'algorithms': ['algorithm', 'complexity', 'big-o', 'dynamic programming', 'graph', 'tree', 'sort', 'search', 'hash'],
        'language-internals': ['compiler', 'interpreter', 'ast', 'bytecode', 'jit', 'garbage collection', 'runtime', 'vm', 'type system'],
        'ai-ml-systems': ['mlops', 'training pipeline', 'inference serving', 'feature store', 'model registry', 'kubeflow', 'mlflow'],
        'product-strategy': ['product', 'strategy', 'roadmap', 'metrics', 'okr', 'kpi', 'user research', 'experimentation'],
    }

    text_lower = text.lower()
    scores = {}
    for domain, keywords in domain_keywords.items():
        score = sum(1 for kw in keywords if kw in text_lower)
        if score > 0:
            scores[domain] = score

    if scores:
        return max(scores, key=scores.get)
    return 'byoc'


# ──────────────────────────────────────────────────────────────────────────────
# Main Ingestion Function
# ──────────────────────────────────────────────────────────────────────────────

def ingest_curriculum_source(
    input_text: str = "",
    file_path: Optional[Path] = None,
    workspace_path: Optional[Path] = None,
) -> SeedBundle:
    """Main entry point: ingest any supported input format into a SeedBundle."""

    # Read file if provided
    if file_path and file_path.exists():
        input_text = file_path.read_text(encoding="utf-8")

    if not input_text.strip() and not workspace_path:
        raise ValueError("No input provided. Provide text, file, or use repo scan mode.")

    # Classify input (explicit opt-in repo scan bypasses text classification)
    if workspace_path and not input_text.strip():
        input_mode = 'repo_manifest'
    else:
        input_mode = classify_input(input_text, file_path)

    # Extract based on mode
    if input_mode == 'single_topic':
        topics = extract_single_topic(input_text)
    elif input_mode == 'flat_list':
        topics = extract_flat_list(input_text)
    elif input_mode == 'goal_prompt':
        topics = extract_goal_prompt(input_text)
    elif input_mode == 'structured_file':
        topics = extract_structured_file(input_text, file_path or Path("input"))
    elif input_mode == 'repo_manifest':
        topics = extract_repo_manifest(workspace_path or Path.cwd())
    else:  # rough_outline
        topics = extract_flat_list(input_text)
        if not topics:
            topics = extract_single_topic(input_text)

    # Extract metadata
    total_budget, session_length = extract_time_budget(input_text)
    anchors, skips = extract_anchors_and_skips(input_text)
    domain_hint = extract_domain_hint(input_text)

    return SeedBundle(
        input_mode=input_mode,
        domain_hint=domain_hint,
        time_budget_hint=total_budget,
        session_length_hint=session_length,
        known_anchors=anchors,
        explicit_skips=skips,
        goal_context=input_text[:2000] if len(input_text) > 2000 else input_text,
        topic_candidates=topics,
        raw_input=input_text[:5000],  # Store truncated raw input
    )


# ──────────────────────────────────────────────────────────────────────────────
# CLI
# ──────────────────────────────────────────────────────────────────────────────

def main() -> int:
    parser = argparse.ArgumentParser(
        prog="ingest-curriculum-source",
        description="Ingest curriculum source into normalized seed bundle"
    )
    parser.add_argument("--text", help="Raw input text")
    parser.add_argument("--file", type=Path, help="Input file path")
    parser.add_argument("--repo-scan", action="store_true", help="Scan current directory for repo manifests")
    parser.add_argument("--workspace", type=Path, default=Path.cwd(), help="Workspace root for repo scan")
    parser.add_argument("--output", type=Path, help="Output JSON file (default: stdout)")

    args = parser.parse_args()

    try:
        bundle = ingest_curriculum_source(
            input_text=args.text or "",
            file_path=args.file,
            workspace_path=args.workspace if args.repo_scan else None,
        )

        output = json.dumps(asdict(bundle), indent=2, default=lambda o: o.__dict__ if hasattr(o, '__dict__') else str(o))

        if args.output:
            args.output.write_text(output, encoding="utf-8")
            print(f"Seed bundle written to {args.output}")
        else:
            print(output)

        return 0

    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())