#!/usr/bin/env python3
"""
domains/system_design.py — Flagship `pack:system-design` domain module.

Canonical import surface for the System Design domain pack in Agentic
Learning Studio v5.0. The quantitative calculators are implemented in
`skills/system-design-studio/scripts/lesson_builder.py` (their historical
home, used by the `--calc` CLI and existing tests); this module loads that
file by path and re-exports the calculators so new v5.0 code imports them
from the domain pack instead of reaching into the legacy skill. Loading by
path (rather than `sys.path` manipulation) keeps the pack usable from any
working directory and from installed copies under ~/.agents/skills or
~/.system-design-studio/skills.

`lesson_builder.py` remains the single implementation site: there is exactly
one copy of each calculator, and both import paths (`lesson_builder.
calculate_bdp` and `domains.system_design.calculate_bdp`) return identical
results.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any, Dict, List

SYSTEM_DESIGN_PACK_ID = "system-design"


def is_system_design_pack(domain_pack: str | None) -> bool:
    """True when `domain_pack` identifies the flagship system-design pack."""
    return (domain_pack or "") == SYSTEM_DESIGN_PACK_ID


def _lesson_builder_candidates() -> List[Path]:
    here = Path(__file__).resolve()
    skills_root = here.parents[2]  # domains -> agentic-learning-studio -> skills
    return [
        skills_root / "system-design-studio" / "scripts" / "lesson_builder.py",
        Path.cwd() / "skills" / "system-design-studio" / "scripts" / "lesson_builder.py",
        Path.home() / ".agents" / "skills" / "system-design-studio" / "scripts" / "lesson_builder.py",
        Path.home() / ".system-design-studio" / "skills" / "system-design-studio" / "scripts" / "lesson_builder.py",
        Path.home() / ".learning-studio" / "skills" / "system-design-studio" / "scripts" / "lesson_builder.py",
    ]


def _load_lesson_builder():
    for candidate in _lesson_builder_candidates():
        if candidate.exists():
            spec = importlib.util.spec_from_file_location("_sds_lesson_builder", candidate)
            if spec and spec.loader:
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                return module
    raise ImportError(
        "lesson_builder.py not found; domains.system_design.py must live "
        "alongside skills/system-design-studio/scripts/lesson_builder.py"
    )


_lb = _load_lesson_builder()

# Re-exported calculators (single implementation in lesson_builder.py).
calculate_bdp = _lb.calculate_bdp
calculate_quorum = _lb.calculate_quorum
calculate_disk_tps = _lb.calculate_disk_tps
calculate_littles_law = _lb.calculate_littles_law
calculate_consistent_hash_migration = _lb.calculate_consistent_hash_migration
calculate_cache_sizing = _lb.calculate_cache_sizing
calculate_token_bucket = _lb.calculate_token_bucket
calculate_bloom_filter = _lb.calculate_bloom_filter

CALCULATORS: Dict[str, Any] = {
    "bdp": calculate_bdp,
    "quorum": calculate_quorum,
    "disk": calculate_disk_tps,
    "littles_law": calculate_littles_law,
    "consistent_hash": calculate_consistent_hash_migration,
    "cache": calculate_cache_sizing,
    "token_bucket": calculate_token_bucket,
    "bloom": calculate_bloom_filter,
}

# Systems-specific pedagogical lints. These checks only run when the active
# workspace's domainPack is `system-design` (see render-lesson.py's
# audit_lesson_payload); for every other pack they are skipped so that, e.g.,
# a linear-algebra lesson using a parameter sandbox is never warned about a
# missing packet-drop toggle. This list is the registry of what is gated.
SYSTEMS_SPECIFIC_LINTS: List[Dict[str, str]] = [
    {
        "name": "failure-injection-toggle",
        "gate": "Simulator Section requires an action trigger plus a failure/fault injection toggle.",
    },
    {
        "name": "unexplained-niche-jargon",
        "gate": "BGP convergence flaps / chromatic dispersion / optical repeaters / SRAM packet queues must be unpacked on the spot.",
    },
    {
        "name": "absolute-overclaim-scope",
        "gate": "Middlebox traversal and HDD-vs-NVMe throughput absolutes must be scoped.",
    },
    {
        "name": "protocol-notation-leakage",
        "gate": "HTTP/1.1 contexts must not use multiplexed stream identifiers (#3/#5).",
    },
    {
        "name": "tipping-point-arithmetic",
        "gate": "'500 random reads slower than sequential scan' claims are checked against planner physics.",
    },
    {
        "name": "storage-io-terminology",
        "gate": "Random/sequential I/O and FCP must be defined before use.",
    },
]

__all__ = [
    "SYSTEM_DESIGN_PACK_ID",
    "is_system_design_pack",
    "CALCULATORS",
    "SYSTEMS_SPECIFIC_LINTS",
    "calculate_bdp",
    "calculate_quorum",
    "calculate_disk_tps",
    "calculate_littles_law",
    "calculate_consistent_hash_migration",
    "calculate_cache_sizing",
    "calculate_token_bucket",
    "calculate_bloom_filter",
]
