#!/usr/bin/env python3
"""
domains/system_design.py — Flagship `pack:system-design` domain module.

Canonical home of the System Design domain pack for Agentic Learning
Studio v5.0: the quantitative calculators (single implementation, moved
here from lesson_builder.py section 6 in the v5.0 gap-closure pass),
the pack identifier, and the registry of systems-specific pedagogical
lints that render-lesson.py gates on `domainPack == "system-design"`.

`lesson_builder.py` loads this module by path and re-exports the
calculators, so existing imports (`from lesson_builder import
calculate_bdp`, the `--calc` CLI, and both test suites) keep working
byte-for-byte.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List

SYSTEM_DESIGN_PACK_ID = "system-design"


def is_system_design_pack(domain_pack: str | None) -> bool:
    """True when `domain_pack` identifies the flagship system-design pack."""
    return (domain_pack or "") == SYSTEM_DESIGN_PACK_ID


# ==============================================================================
# 6. Reusable System Design Math Calculations
# ==============================================================================

def calculate_bdp(bandwidth_mbps: float, rtt_ms: float) -> Dict[str, Any]:
    """
    Computes Bandwidth-Delay Product (BDP) in bits, bytes, KB, and MB.
    Calculates maximum throughput achievable with a standard unscaled 64KB TCP window.
    """
    bandwidth_bps = float(bandwidth_mbps) * 1e6
    rtt_sec = float(rtt_ms) / 1000.0
    bdp_bits = bandwidth_bps * rtt_sec
    bdp_bytes = bdp_bits / 8.0

    standard_window_bytes = 65535  # 64 KB (RFC 793 unscaled max)
    if rtt_sec > 0:
        standard_window_max_bps = (standard_window_bytes * 8.0) / rtt_sec
        standard_window_cap_mbps = min(float(bandwidth_mbps), standard_window_max_bps / 1e6)
    else:
        standard_window_cap_mbps = float(bandwidth_mbps)

    window_scaling_required = bdp_bytes > standard_window_bytes
    efficiency_pct = (standard_window_cap_mbps / float(bandwidth_mbps)) * 100.0 if bandwidth_mbps > 0 else 100.0

    return {
        "bandwidth_mbps": bandwidth_mbps,
        "rtt_ms": rtt_ms,
        "bdp_bits": int(bdp_bits),
        "bdp_bytes": int(bdp_bytes),
        "bdp_kb": round(bdp_bytes / 1024.0, 2),
        "bdp_mb": round(bdp_bytes / (1024.0 * 1024.0), 2),
        "standard_tcp_window_cap_mbps": round(standard_window_cap_mbps, 2),
        "standard_window_efficiency_pct": round(efficiency_pct, 1),
        "window_scaling_required": window_scaling_required,
        "formula": "BDP = Bandwidth (bps) × RTT (sec) / 8",
        "insight": (
            f"At {bandwidth_mbps} Mbps with {rtt_ms}ms RTT, BDP requires {round(bdp_bytes / 1024.0, 1)} KB in flight. "
            f"An unscaled 64KB TCP window will artificially throttle throughput to {round(standard_window_cap_mbps, 2)} Mbps "
            f"({round(efficiency_pct, 1)}% of line rate) without RFC 7323 window scaling."
        ),
    }


def calculate_quorum(node_count: int) -> Dict[str, Any]:
    """
    Computes majority quorum size, fault tolerance, and assesses even-node trade-offs.
    """
    n = int(node_count)
    if n < 1:
        raise ValueError("node_count must be >= 1")

    quorum_majority = (n // 2) + 1
    fault_tolerance = (n - 1) // 2
    is_even = (n % 2 == 0)

    warning = ""
    if is_even:
        warning = (
            f"Even node count (N={n}) provides F={fault_tolerance} fault tolerance, "
            f"which is identical to N={n-1} nodes. Node {n} incurs network/coordination overhead "
            f"without providing additional crash resilience."
        )

    return {
        "node_count": n,
        "majority_quorum": quorum_majority,
        "fault_tolerance": fault_tolerance,
        "is_even": is_even,
        "warning": warning,
        "formula": "Q = ⌊N / 2⌋ + 1, F = ⌊(N - 1) / 2⌋",
        "quorum_configurations": {
            "balanced": {"write": quorum_majority, "read": quorum_majority, "note": "Standard linearizable reads and writes"},
            "fast_read": {"write": n, "read": 1, "note": "Single-node reads; all nodes must participate in writes"},
            "write_biased": {"write": quorum_majority, "read": (n - quorum_majority) + 1, "note": "W + R > N invariant preserved"},
        },
    }


def calculate_disk_tps(
    seek_time_ms: float,
    transfer_time_ms: float = 0.0,
    rotational_latency_ms: float = 0.0,
) -> Dict[str, Any]:
    """
    Computes random IOPS and unbatched fsync commit ceilings for storage devices.
    """
    total_latency_ms = float(seek_time_ms) + float(transfer_time_ms) + float(rotational_latency_ms)
    if total_latency_ms <= 0:
        iops = 1000000.0
    else:
        iops = 1000.0 / total_latency_ms

    group_commit_50x = iops * 50.0

    return {
        "seek_time_ms": seek_time_ms,
        "transfer_time_ms": transfer_time_ms,
        "rotational_latency_ms": rotational_latency_ms,
        "total_latency_ms": round(total_latency_ms, 3),
        "random_iops_ceiling": int(iops),
        "group_commit_50x_tps": int(group_commit_50x),
        "formula": "IOPS = 1000 / (Seek + Rotational + Transfer ms)",
        "insight": (
            f"Unbatched synchronous fsync commits on this storage device cap transaction throughput at "
            f"~{int(iops)} TPS. Group commit batching amortizes fsync latency, raising throughput to ~{int(group_commit_50x)} TPS."
        ),
    }


def calculate_littles_law(arrival_rate_rps: float, latency_ms: float) -> Dict[str, Any]:
    """
    Applies Little's Law (L = λ × W) to compute concurrent in-flight requests and simulates latency spikes.
    """
    lambda_val = float(arrival_rate_rps)
    w_sec = float(latency_ms) / 1000.0
    l_concurrency = lambda_val * w_sec

    spikes = {}
    for mult in [2, 5, 10, 50]:
        spike_w = w_sec * mult
        spikes[f"{mult}x_latency"] = {
            "latency_ms": round(latency_ms * mult, 1),
            "concurrent_requests": round(lambda_val * spike_w, 1),
        }

    return {
        "arrival_rate_rps": lambda_val,
        "latency_ms": latency_ms,
        "average_service_time_sec": round(w_sec, 4),
        "concurrent_in_flight_requests": round(l_concurrency, 2),
        "formula": "L = λ × W (Concurrency = Arrival Rate × Service Time)",
        "spike_scenarios": spikes,
        "insight": (
            f"At {lambda_val} RPS with {latency_ms}ms latency, the system holds {round(l_concurrency, 1)} requests in flight. "
            f"If downstream stalls 10x to {latency_ms * 10}ms, concurrency surges to {spikes['10x_latency']['concurrent_requests']}, "
            f"exhausting connection pools unless protected by circuit breakers and load shedding."
        ),
    }


def calculate_consistent_hash_migration(keys_count: int, nodes_count: int) -> Dict[str, Any]:
    """
    Computes key migration blast radius in consistent hashing vs naive modulo hashing.
    """
    k = int(keys_count)
    n = int(nodes_count)
    if n < 1:
        raise ValueError("nodes_count must be >= 1")

    keys_migrated_consistent = int(k / (n + 1))
    fraction_consistent = 1.0 / (n + 1)

    fraction_modulo = float(n) / (n + 1)
    keys_migrated_modulo = int(k * fraction_modulo)

    saved_migrations = keys_migrated_modulo - keys_migrated_consistent

    return {
        "keys_count": k,
        "nodes_count": n,
        "adding_node_to": n + 1,
        "consistent_hashing_keys_migrated": keys_migrated_consistent,
        "consistent_hashing_pct_moved": round(fraction_consistent * 100.0, 2),
        "modulo_hashing_keys_migrated": keys_migrated_modulo,
        "modulo_hashing_pct_moved": round(fraction_modulo * 100.0, 2),
        "unnecessary_migrations_prevented": saved_migrations,
        "recommended_vnodes_per_node": "150-250 virtual nodes (bounds variance standard deviation < 5%)",
        "formula": "Consistent Hash Movement = K / (N + 1) vs Modulo = K × N / (N + 1)",
    }


def calculate_cache_sizing(
    daily_active_users: int,
    read_requests_per_user: int,
    avg_object_size_kb: float,
    hot_data_fraction: float = 0.2,
) -> Dict[str, Any]:
    """
    Computes cache RAM requirements (80/20 Zipf working set), QPS, and network egress bandwidth.
    """
    dau = int(daily_active_users)
    reads_per_user = int(read_requests_per_user)
    obj_kb = float(avg_object_size_kb)

    total_daily_reads = dau * reads_per_user
    avg_qps = total_daily_reads / 86400.0
    peak_qps = avg_qps * 2.0

    daily_volume_gb = (total_daily_reads * obj_kb) / (1024.0 * 1024.0)
    working_set_ram_gb = daily_volume_gb * float(hot_data_fraction)
    egress_bandwidth_gbps = (peak_qps * obj_kb * 8.0) / (1000.0 * 1000.0)

    return {
        "daily_active_users": dau,
        "total_daily_reads": total_daily_reads,
        "avg_qps": round(avg_qps, 1),
        "peak_qps": round(peak_qps, 1),
        "daily_volume_gb": round(daily_volume_gb, 2),
        "working_set_ram_gb": round(working_set_ram_gb, 2),
        "hot_data_fraction": hot_data_fraction,
        "peak_egress_bandwidth_gbps": round(egress_bandwidth_gbps, 2),
        "formula": "RAM = Daily Volume × Hot Fraction (80/20 Pareto rule)",
    }


def calculate_token_bucket(
    capacity: int,
    refill_rate_per_sec: float,
    burst_duration_sec: float = 1.0,
) -> Dict[str, Any]:
    """
    Computes token bucket rate limiter burst capacity and refill dynamics.
    """
    cap = int(capacity)
    refill = float(refill_rate_per_sec)
    burst_dur = float(burst_duration_sec)

    burst_allowed = cap + (refill * burst_dur)
    sustained_rps = refill
    time_to_refill_from_empty_sec = cap / refill if refill > 0 else float("inf")

    return {
        "bucket_capacity": cap,
        "refill_rate_rps": refill,
        "burst_duration_sec": burst_dur,
        "max_burst_requests": int(burst_allowed),
        "max_sustained_rps": sustained_rps,
        "time_to_refill_from_empty_sec": round(time_to_refill_from_empty_sec, 2),
        "formula": "Max Burst = Capacity + (Refill Rate × Burst Duration)",
    }


def calculate_bloom_filter(
    expected_items: int,
    false_positive_rate: float = 0.01,
) -> Dict[str, Any]:
    """
    Computes required bits, memory in MB, and optimal hash function count for a Bloom filter.
    """
    n = int(expected_items)
    p = float(false_positive_rate)
    if n < 1 or p <= 0 or p >= 1:
        raise ValueError("expected_items >= 1 and 0 < false_positive_rate < 1")

    m_bits = - (n * math.log(p)) / ((math.log(2)) ** 2)
    k_hashes = (m_bits / n) * math.log(2)
    bits_per_item = m_bits / n
    bytes_required = math.ceil(m_bits / 8.0)
    mb_required = bytes_required / (1024.0 * 1024.0)

    return {
        "expected_items": n,
        "false_positive_rate": p,
        "required_bits": int(math.ceil(m_bits)),
        "bits_per_item": round(bits_per_item, 2),
        "optimal_hash_functions_k": int(round(k_hashes)),
        "memory_bytes": bytes_required,
        "memory_mb": round(mb_required, 2),
        "formula": "m = -n ln(p) / (ln 2)², k = (m / n) ln 2",
        "rule_of_thumb": f"~{round(bits_per_item, 1)} bits per key achieves {p*100}% false positive rate with k={int(round(k_hashes))} hash functions",
    }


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
