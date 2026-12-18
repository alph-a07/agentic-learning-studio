#!/usr/bin/env python3
"""
domains/cs_core.py — Calculators for the CS-fundamentals starter courses
(DSA, DBMS, Operating Systems, Computer Networks).

Each calculator returns a JSON-serialisable dict with the inputs echoed back,
the derived numbers, the `formula` used, and a one-sentence `insight`, matching
the contract of the System Design calculators in `system_design.py`. Lesson
crafters call them through `lesson_builder.py --calc <name> --calc-args '<json>'`
so worked examples carry derived rather than hand-typed arithmetic.
"""

from __future__ import annotations

import ipaddress
import math
from typing import Any, Dict, List, Optional


# ==============================================================================
# Operating Systems
# ==============================================================================

def calculate_cpu_schedule(
    processes: List[Dict[str, Any]],
    algorithm: str = "fcfs",
    quantum: int = 2,
) -> Dict[str, Any]:
    """
    Simulates FCFS, SJF (non-preemptive), SRTF, Round Robin, or non-preemptive
    priority scheduling and returns the Gantt chart plus per-process waiting,
    turnaround, and response times.

    processes: [{"pid": "P1", "arrival": 0, "burst": 5, "priority": 2}, ...]
    Lower `priority` value means higher priority. Ties break on arrival, then pid.
    """
    algo = algorithm.lower()
    if algo not in {"fcfs", "sjf", "srtf", "rr", "priority"}:
        raise ValueError("algorithm must be one of fcfs, sjf, srtf, rr, priority")
    if not processes:
        raise ValueError("processes must be a non-empty list")
    if algo == "rr" and int(quantum) < 1:
        raise ValueError("quantum must be >= 1")

    procs = []
    for i, p in enumerate(processes):
        burst = int(p["burst"])
        if burst < 1:
            raise ValueError("burst must be >= 1")
        procs.append({
            "pid": str(p.get("pid", f"P{i + 1}")),
            "arrival": int(p.get("arrival", 0)),
            "burst": burst,
            "priority": int(p.get("priority", 0)),
            "remaining": burst,
            "order": i,
        })

    time = min(p["arrival"] for p in procs)
    gantt: List[Dict[str, Any]] = []
    first_run: Dict[str, int] = {}
    finish: Dict[str, int] = {}
    context_switches = 0

    def _push(pid: str, start: int, end: int) -> None:
        nonlocal context_switches
        if gantt and gantt[-1]["pid"] == pid and gantt[-1]["end"] == start:
            gantt[-1]["end"] = end
            return
        if gantt and gantt[-1]["pid"] != "idle" and pid != "idle":
            context_switches += 1
        gantt.append({"pid": pid, "start": start, "end": end})

    if algo == "rr":
        q = int(quantum)
        pending = sorted(procs, key=lambda p: (p["arrival"], p["order"]))
        ready: List[Dict[str, Any]] = []
        idx = 0
        while idx < len(pending) or ready:
            while idx < len(pending) and pending[idx]["arrival"] <= time:
                ready.append(pending[idx])
                idx += 1
            if not ready:
                nxt = pending[idx]["arrival"]
                _push("idle", time, nxt)
                time = nxt
                continue
            cur = ready.pop(0)
            first_run.setdefault(cur["pid"], time)
            run = min(q, cur["remaining"])
            _push(cur["pid"], time, time + run)
            time += run
            cur["remaining"] -= run
            while idx < len(pending) and pending[idx]["arrival"] <= time:
                ready.append(pending[idx])
                idx += 1
            if cur["remaining"] > 0:
                ready.append(cur)
            else:
                finish[cur["pid"]] = time
    else:
        done = 0
        while done < len(procs):
            avail = [p for p in procs if p["arrival"] <= time and p["remaining"] > 0]
            if not avail:
                nxt = min(p["arrival"] for p in procs if p["remaining"] > 0)
                _push("idle", time, nxt)
                time = nxt
                continue
            if algo == "fcfs":
                cur = min(avail, key=lambda p: (p["arrival"], p["order"]))
            elif algo == "priority":
                cur = min(avail, key=lambda p: (p["priority"], p["arrival"], p["order"]))
            else:
                cur = min(avail, key=lambda p: (p["remaining"], p["arrival"], p["order"]))
            first_run.setdefault(cur["pid"], time)
            if algo == "srtf":
                arrivals = [p["arrival"] for p in procs if p["arrival"] > time and p["remaining"] > 0]
                run = min(cur["remaining"], (min(arrivals) - time) if arrivals else cur["remaining"])
            else:
                run = cur["remaining"]
            _push(cur["pid"], time, time + run)
            time += run
            cur["remaining"] -= run
            if cur["remaining"] == 0:
                finish[cur["pid"]] = time
                done += 1

    rows = []
    for p in sorted(procs, key=lambda p: p["order"]):
        tat = finish[p["pid"]] - p["arrival"]
        rows.append({
            "pid": p["pid"],
            "arrival": p["arrival"],
            "burst": p["burst"],
            "completion": finish[p["pid"]],
            "turnaround": tat,
            "waiting": tat - p["burst"],
            "response": first_run[p["pid"]] - p["arrival"],
        })
    n = len(rows)
    avg_wait = round(sum(r["waiting"] for r in rows) / n, 2)
    avg_tat = round(sum(r["turnaround"] for r in rows) / n, 2)
    avg_resp = round(sum(r["response"] for r in rows) / n, 2)
    busy = sum(s["end"] - s["start"] for s in gantt if s["pid"] != "idle")
    span = gantt[-1]["end"] - gantt[0]["start"]

    return {
        "algorithm": algo,
        "quantum": int(quantum) if algo == "rr" else None,
        "gantt": gantt,
        "processes": rows,
        "average_waiting": avg_wait,
        "average_turnaround": avg_tat,
        "average_response": avg_resp,
        "context_switches": context_switches,
        "cpu_utilization_pct": round(100.0 * busy / span, 1) if span else 100.0,
        "formula": "turnaround = completion − arrival; waiting = turnaround − burst; response = first run − arrival",
        "insight": (
            f"{algo.upper()} gives average waiting {avg_wait}, turnaround {avg_tat}, response {avg_resp} "
            f"with {context_switches} context switch(es)."
        ),
    }


def calculate_page_replacement(
    reference_string: List[int],
    frames: int,
    algorithm: str = "lru",
) -> Dict[str, Any]:
    """Counts page faults for FIFO, LRU, or OPT and records frame contents per step."""
    algo = algorithm.lower()
    if algo not in {"fifo", "lru", "opt"}:
        raise ValueError("algorithm must be one of fifo, lru, opt")
    if int(frames) < 1:
        raise ValueError("frames must be >= 1")
    refs = [int(r) for r in reference_string]
    f = int(frames)

    memory: List[int] = []
    fifo_queue: List[int] = []
    last_used: Dict[int, int] = {}
    steps = []
    faults = 0
    for i, page in enumerate(refs):
        fault = page not in memory
        evicted: Optional[int] = None
        if fault:
            faults += 1
            if len(memory) < f:
                memory.append(page)
            else:
                if algo == "fifo":
                    victim = fifo_queue.pop(0)
                elif algo == "lru":
                    victim = min(memory, key=lambda p: last_used[p])
                else:
                    future = refs[i + 1:]
                    victim = max(memory, key=lambda p: future.index(p) if p in future else math.inf)
                evicted = victim
                memory[memory.index(victim)] = page
                if victim in fifo_queue:
                    fifo_queue.remove(victim)
            fifo_queue.append(page)
        last_used[page] = i
        steps.append({"ref": page, "frames": list(memory), "fault": fault, "evicted": evicted})

    hits = len(refs) - faults
    return {
        "algorithm": algo,
        "frames": f,
        "references": len(refs),
        "page_faults": faults,
        "hits": hits,
        "fault_rate_pct": round(100.0 * faults / len(refs), 1) if refs else 0.0,
        "steps": steps,
        "formula": "fault rate = page faults / references",
        "insight": f"{algo.upper()} with {f} frame(s) takes {faults} fault(s) on {len(refs)} references.",
    }


def calculate_effective_access_time(
    memory_ns: float = 100.0,
    tlb_ns: float = 10.0,
    tlb_hit_ratio: float = 0.9,
    page_table_levels: int = 1,
    page_fault_rate: float = 0.0,
    page_fault_service_ms: float = 8.0,
) -> Dict[str, Any]:
    """
    Effective memory access time with a TLB, multi-level page tables, and an
    optional page-fault rate (demand paging).
    """
    h = float(tlb_hit_ratio)
    if not 0.0 <= h <= 1.0:
        raise ValueError("tlb_hit_ratio must be between 0 and 1")
    p = float(page_fault_rate)
    if not 0.0 <= p <= 1.0:
        raise ValueError("page_fault_rate must be between 0 and 1")
    levels = int(page_table_levels)
    m, t = float(memory_ns), float(tlb_ns)

    hit_cost = t + m
    miss_cost = t + levels * m + m
    eat_ns = h * hit_cost + (1 - h) * miss_cost
    with_faults_ns = (1 - p) * eat_ns + p * float(page_fault_service_ms) * 1e6
    slowdown = with_faults_ns / m if m else 0.0

    return {
        "memory_ns": m,
        "tlb_ns": t,
        "tlb_hit_ratio": h,
        "page_table_levels": levels,
        "tlb_hit_cost_ns": round(hit_cost, 2),
        "tlb_miss_cost_ns": round(miss_cost, 2),
        "effective_access_ns": round(eat_ns, 2),
        "page_fault_rate": p,
        "effective_access_with_faults_ns": round(with_faults_ns, 2),
        "slowdown_vs_raw_memory": round(slowdown, 2),
        "formula": "EAT = h·(t + m) + (1 − h)·(t + L·m + m);  with faults: (1 − p)·EAT + p·fault_service",
        "insight": (
            f"At {h:.0%} TLB hits and {levels}-level tables, each access costs {round(eat_ns, 1)} ns; "
            f"a fault rate of {p} raises it to {round(with_faults_ns, 1)} ns ({round(slowdown, 1)}× raw memory)."
        ),
    }


# ==============================================================================
# Database Management Systems
# ==============================================================================

def calculate_bplus_tree(
    records: int,
    key_bytes: int = 8,
    pointer_bytes: int = 8,
    block_bytes: int = 4096,
    record_bytes: int = 200,
    fill_factor: float = 0.69,
) -> Dict[str, Any]:
    """
    Sizes a B+ tree index: internal fanout, leaf capacity, height, and the
    I/O cost of a point lookup versus a full table scan.
    """
    n = int(records)
    if n < 1:
        raise ValueError("records must be >= 1")
    if not 0.0 < float(fill_factor) <= 1.0:
        raise ValueError("fill_factor must be in (0, 1]")
    block = int(block_bytes)
    max_fanout = (block + int(key_bytes)) // (int(key_bytes) + int(pointer_bytes))
    leaf_capacity = max(1, (block - int(pointer_bytes)) // (int(key_bytes) + int(pointer_bytes)))
    eff_fanout = max(2, int(max_fanout * float(fill_factor)))
    eff_leaf = max(1, int(leaf_capacity * float(fill_factor)))

    leaves = math.ceil(n / eff_leaf)
    height = 1
    nodes_at_level = leaves
    while nodes_at_level > 1:
        nodes_at_level = math.ceil(nodes_at_level / eff_fanout)
        height += 1

    records_per_block = max(1, block // int(record_bytes))
    table_blocks = math.ceil(n / records_per_block)
    lookup_ios = height + 1

    return {
        "records": n,
        "block_bytes": block,
        "max_internal_fanout": max_fanout,
        "leaf_capacity": leaf_capacity,
        "effective_fanout": eff_fanout,
        "leaf_nodes": leaves,
        "tree_height": height,
        "point_lookup_ios": lookup_ios,
        "table_blocks": table_blocks,
        "full_scan_ios": table_blocks,
        "formula": "fanout = ⌊(B + k) / (k + p)⌋; height = 1 + ⌈log_f(leaves)⌉; lookup = height + 1 data block",
        "insight": (
            f"{n:,} records fit in a height-{height} tree (effective fanout {eff_fanout}); a point lookup "
            f"reads {lookup_ios} blocks instead of scanning {table_blocks:,}."
        ),
    }


def _closure(attrs: frozenset, fds: List[tuple]) -> frozenset:
    result = set(attrs)
    changed = True
    while changed:
        changed = False
        for lhs, rhs in fds:
            if lhs <= result and not rhs <= result:
                result |= rhs
                changed = True
    return frozenset(result)


def calculate_normal_form(
    attributes: List[str],
    functional_dependencies: List[str],
) -> Dict[str, Any]:
    """
    Finds candidate keys and the highest normal form (1NF/2NF/3NF/BCNF) of a
    relation. FDs are strings like "A,B->C" or "StudentId -> Name, Email".
    """
    attrs = [a.strip() for a in attributes if a.strip()]
    if not attrs:
        raise ValueError("attributes must be non-empty")
    universe = frozenset(attrs)
    fds: List[tuple] = []
    for raw in functional_dependencies:
        if "->" not in raw:
            raise ValueError(f"functional dependency must contain '->': {raw}")
        lhs_s, rhs_s = raw.split("->", 1)
        lhs = frozenset(a.strip() for a in lhs_s.split(",") if a.strip())
        rhs = frozenset(a.strip() for a in rhs_s.split(",") if a.strip())
        unknown = (lhs | rhs) - universe
        if unknown:
            raise ValueError(f"unknown attribute(s) {sorted(unknown)} in '{raw}'")
        fds.append((lhs, rhs))

    if len(attrs) > 14:
        raise ValueError("calculate_normal_form supports at most 14 attributes")
    from itertools import combinations
    keys: List[frozenset] = []
    for size in range(1, len(attrs) + 1):
        for combo in combinations(attrs, size):
            cand = frozenset(combo)
            if any(k <= cand for k in keys):
                continue
            if _closure(cand, fds) == universe:
                keys.append(cand)
    prime = frozenset().union(*keys) if keys else frozenset()

    violations: Dict[str, List[str]] = {"2NF": [], "3NF": [], "BCNF": []}
    for lhs, rhs in fds:
        nontrivial = rhs - lhs
        if not nontrivial:
            continue
        label = f"{','.join(sorted(lhs))} -> {','.join(sorted(nontrivial))}"
        is_superkey = _closure(lhs, fds) == universe
        if not is_superkey:
            violations["BCNF"].append(label)
            if not nontrivial <= prime:
                violations["3NF"].append(label)
                if any(lhs < k for k in keys) and (nontrivial - prime):
                    violations["2NF"].append(label)

    if violations["2NF"]:
        nf = "1NF"
    elif violations["3NF"]:
        nf = "2NF"
    elif violations["BCNF"]:
        nf = "3NF"
    else:
        nf = "BCNF"

    return {
        "attributes": attrs,
        "candidate_keys": [sorted(k) for k in keys],
        "prime_attributes": sorted(prime),
        "highest_normal_form": nf,
        "violations": violations,
        "formula": "X is a superkey iff X⁺ = R; BCNF: every non-trivial X→Y has X a superkey; 3NF also allows prime Y",
        "insight": (
            f"Candidate key(s) {', '.join('{' + ','.join(sorted(k)) + '}' for k in keys)}; relation is in {nf}."
            + (f" Next violation to fix: {next(v for f in ('2NF', '3NF', 'BCNF') for v in violations[f])}." if nf != "BCNF" else "")
        ),
    }


# ==============================================================================
# Computer Networks
# ==============================================================================

def calculate_subnet(cidr: str, subnets: int = 1) -> Dict[str, Any]:
    """Network, broadcast, usable host range for an IPv4 CIDR, optionally split into equal subnets."""
    net = ipaddress.ip_network(cidr, strict=False)
    if net.version != 4:
        raise ValueError("calculate_subnet supports IPv4 only")
    want = int(subnets)
    if want < 1:
        raise ValueError("subnets must be >= 1")
    extra_bits = math.ceil(math.log2(want)) if want > 1 else 0
    if net.prefixlen + extra_bits > 32:
        raise ValueError("not enough host bits for that many subnets")

    def _usable(n: ipaddress.IPv4Network) -> int:
        if n.prefixlen >= 31:
            return n.num_addresses
        return n.num_addresses - 2

    children = list(net.subnets(prefixlen_diff=extra_bits)) if extra_bits else [net]
    listed = [{
        "network": str(c.network_address),
        "prefix": f"/{c.prefixlen}",
        "broadcast": str(c.broadcast_address),
        "first_host": str(c.network_address + 1) if c.prefixlen < 31 else str(c.network_address),
        "last_host": str(c.broadcast_address - 1) if c.prefixlen < 31 else str(c.broadcast_address),
        "usable_hosts": _usable(c),
    } for c in children[:16]]

    return {
        "cidr": str(net),
        "netmask": str(net.netmask),
        "wildcard": str(net.hostmask),
        "total_addresses": net.num_addresses,
        "usable_hosts": _usable(net),
        "subnet_bits_borrowed": extra_bits,
        "subnet_count": len(children),
        "subnets": listed,
        "formula": "usable hosts = 2^(32 − prefix) − 2; subnets = 2^(borrowed bits)",
        "insight": (
            f"{net} has {_usable(net)} usable hosts; borrowing {extra_bits} bit(s) gives {len(children)} "
            f"subnet(s) of /{net.prefixlen + extra_bits} with {_usable(children[0])} usable hosts each."
        ),
    }


def calculate_link_efficiency(
    bandwidth_mbps: float,
    frame_bytes: int,
    propagation_ms: float,
    window_frames: int = 1,
    loss_rate: float = 0.0,
) -> Dict[str, Any]:
    """
    Sender utilisation and throughput for stop-and-wait (window 1) or sliding
    window (Go-Back-N / Selective Repeat) over a link with propagation delay.
    """
    bw = float(bandwidth_mbps) * 1e6
    if bw <= 0:
        raise ValueError("bandwidth_mbps must be > 0")
    w = int(window_frames)
    if w < 1:
        raise ValueError("window_frames must be >= 1")
    p = float(loss_rate)
    if not 0.0 <= p < 1.0:
        raise ValueError("loss_rate must be in [0, 1)")
    tx_ms = int(frame_bytes) * 8 / bw * 1000.0
    a = float(propagation_ms) / tx_ms if tx_ms else 0.0
    ideal = min(1.0, w / (1 + 2 * a))
    utilisation = ideal * (1 - p)
    window_needed = math.ceil(1 + 2 * a)

    return {
        "bandwidth_mbps": float(bandwidth_mbps),
        "frame_bytes": int(frame_bytes),
        "propagation_ms": float(propagation_ms),
        "transmission_ms": round(tx_ms, 4),
        "a_ratio": round(a, 3),
        "window_frames": w,
        "utilisation_pct": round(100.0 * utilisation, 2),
        "throughput_mbps": round(float(bandwidth_mbps) * utilisation, 3),
        "window_for_full_utilisation": window_needed,
        "formula": "a = Tp / Tt; U = min(1, W / (1 + 2a)) × (1 − loss)",
        "insight": (
            f"With a = {round(a, 2)}, a window of {w} frame(s) keeps the link {round(100.0 * utilisation, 1)}% busy; "
            f"{window_needed} frames in flight would fill the pipe."
        ),
    }


# ==============================================================================
# Data Structures & Algorithms
# ==============================================================================

_COMPLEXITIES = (
    ("O(log n)", lambda n: math.log2(max(n, 2))),
    ("O(sqrt n)", lambda n: math.sqrt(n)),
    ("O(n)", lambda n: n),
    ("O(n log n)", lambda n: n * math.log2(max(n, 2))),
    ("O(n^2)", lambda n: n ** 2),
    ("O(n^3)", lambda n: n ** 3),
    ("O(2^n)", lambda n: 2.0 ** n if n < 1024 else math.inf),
    ("O(n!)", lambda n: math.factorial(n) if n <= 170 else math.inf),
)


def calculate_complexity_budget(
    n: int,
    time_limit_s: float = 1.0,
    ops_per_second: float = 1e8,
) -> Dict[str, Any]:
    """Which growth rates fit in a time limit for input size n (the contest/interview rule of thumb)."""
    size = int(n)
    if size < 1:
        raise ValueError("n must be >= 1")
    budget = float(time_limit_s) * float(ops_per_second)
    rows = []
    for name, fn in _COMPLEXITIES:
        try:
            ops = float(fn(size))
        except OverflowError:
            ops = math.inf
        rows.append({
            "complexity": name,
            "operations": ops if math.isfinite(ops) else "overflow",
            "estimated_seconds": round(ops / float(ops_per_second), 6) if math.isfinite(ops) else "overflow",
            "fits": math.isfinite(ops) and ops <= budget,
        })
    fitting = [r["complexity"] for r in rows if r["fits"]]
    return {
        "n": size,
        "time_limit_s": float(time_limit_s),
        "ops_budget": budget,
        "table": rows,
        "slowest_that_fits": fitting[-1] if fitting else None,
        "formula": "fits ⇔ f(n) ≤ time_limit × ops_per_second",
        "insight": (
            f"For n = {size:,} and a {time_limit_s}s budget (~{budget:,.0f} ops), the slowest growth rate that fits is "
            f"{fitting[-1] if fitting else 'none of the listed classes'}."
        ),
    }


def calculate_master_theorem(a: float, b: float, d: float) -> Dict[str, Any]:
    """Solves T(n) = a·T(n/b) + Θ(n^d) with the Master theorem."""
    a, b, d = float(a), float(b), float(d)
    if a < 1 or b <= 1 or d < 0:
        raise ValueError("require a >= 1, b > 1, d >= 0")
    crit = math.log(a, b)
    if math.isclose(crit, d, rel_tol=1e-9, abs_tol=1e-9):
        case, result = 2, f"Θ({_power(d, 'log n')})"
    elif d < crit:
        case, result = 1, f"Θ({_power(crit)})"
    else:
        case, result = 3, f"Θ({_power(d)})"
    dominant = {1: "the leaves (subproblem count)", 2: "every level equally", 3: "the root (combine step)"}[case]
    return {
        "a": a,
        "b": b,
        "d": d,
        "critical_exponent": round(crit, 4),
        "case": case,
        "result": result,
        "formula": "compare d with log_b(a): d < log_b a → n^(log_b a); equal → n^d log n; d > log_b a → n^d",
        "insight": f"log_{_fmt(b)}({_fmt(a)}) = {round(crit, 3)} vs d = {_fmt(d)}: case {case}, work dominated by {dominant}, T(n) = {result}.",
    }


def calculate_hash_table(
    keys: int,
    buckets: int,
    strategy: str = "chaining",
) -> Dict[str, Any]:
    """Load factor and expected probes for successful/unsuccessful lookups (chaining or linear probing)."""
    n, m = int(keys), int(buckets)
    if m < 1 or n < 0:
        raise ValueError("buckets must be >= 1 and keys >= 0")
    strat = strategy.lower()
    if strat not in {"chaining", "linear-probing"}:
        raise ValueError("strategy must be 'chaining' or 'linear-probing'")
    alpha = n / m
    if strat == "chaining":
        success = 1 + alpha / 2
        failure = 1 + alpha
    else:
        if alpha >= 1:
            raise ValueError("linear probing requires keys < buckets")
        success = 0.5 * (1 + 1 / (1 - alpha))
        failure = 0.5 * (1 + 1 / (1 - alpha) ** 2)
    resize_at = 0.75 if strat == "chaining" else 0.5
    return {
        "keys": n,
        "buckets": m,
        "strategy": strat,
        "load_factor": round(alpha, 4),
        "expected_probes_hit": round(success, 3),
        "expected_probes_miss": round(failure, 3),
        "should_resize": alpha > resize_at,
        "formula": (
            "chaining: hit 1 + α/2, miss 1 + α" if strat == "chaining"
            else "linear probing (Knuth): hit ½(1 + 1/(1−α)), miss ½(1 + 1/(1−α)²)"
        ),
        "insight": (
            f"α = {round(alpha, 3)}: a lookup costs ~{round(success, 2)} probes on a hit and ~{round(failure, 2)} on a miss"
            + ("; resize now." if alpha > resize_at else ".")
        ),
    }


def _power(exp: float, suffix: str = "") -> str:
    if math.isclose(exp, 0.0, abs_tol=1e-9):
        base = ""
    elif math.isclose(exp, 1.0, abs_tol=1e-9):
        base = "n"
    else:
        base = f"n^{_fmt(exp)}"
    return " ".join(x for x in (base, suffix) if x) or "1"


def _fmt(x: float) -> str:
    return str(int(x)) if float(x).is_integer() else str(round(x, 3))


CS_CORE_CALCULATORS = {
    "cpu_schedule": calculate_cpu_schedule,
    "page_replacement": calculate_page_replacement,
    "effective_access_time": calculate_effective_access_time,
    "bplus_tree": calculate_bplus_tree,
    "normal_form": calculate_normal_form,
    "subnet": calculate_subnet,
    "link_efficiency": calculate_link_efficiency,
    "complexity_budget": calculate_complexity_budget,
    "master_theorem": calculate_master_theorem,
    "hash_table": calculate_hash_table,
}
