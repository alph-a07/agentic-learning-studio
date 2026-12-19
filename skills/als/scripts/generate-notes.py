#!/usr/bin/env python3
"""
generate-notes.py
Automated Study Notes Synthesizer for Agentic Learning Studio.
Compiles rich, comprehensive markdown notes post-topic delivery upon verified completion.

PEDAGOGICAL CONTRACT (Active Learning Cognitive Abstraction):
The note is strictly governed by WHAT THE USER UNDERSTOOD from active learning,
not a boilerplate regurgitation of what was taught.
Abstracts the learner's understanding across 4 active cognitive phases:
1. Initial Intuition & Working Hypothesis (The naive mental model at topic start)
2. Dialectic & Friction Encountered (Where the model broke under Socratic stress)
3. Derived Invariant (The 'Aha!' Synthesis proved cold by the learner)
4. Personal Rule of Thumb & Sizing Reality (Actionable heuristic & physical bounds)

Supports 4 structuring strategies: per-topic, per-cluster, per-tier, and single-file.
"""

import os
import sys
import json
import re
import argparse
import datetime

# Attempt to load NoteDocument AST model
script_dir = os.path.dirname(os.path.abspath(__file__))
if script_dir not in sys.path:
    sys.path.insert(0, script_dir)

try:
    from lesson_builder import NoteDocument
except ImportError:
    NoteDocument = None

def slugify(text):
    text = text.replace('.', '-')
    text = re.sub(r'[^a-zA-Z0-9\s-]', '', text).strip().lower()
    return re.sub(r'[\s]+', '-', text)[:45].strip('-')

def demote_markdown_headings(content):
    """Demotes heading levels by one (# -> ##, ## -> ###) for nesting within master files."""
    return re.sub(r'^(#{1,4})\s', r'#\1 ', content, flags=re.MULTILINE)

def resolve_settings(instance_dir):
    settings_path = os.path.join(instance_dir, "settings.json")
    if os.path.exists(settings_path):
        try:
            with open(settings_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {}

def resolve_topic_metadata(instance_dir, topic_id):
    manifest_path = os.path.join(instance_dir, "manifest.json")
    normalized_id = topic_id if topic_id.startswith("topic.") else f"topic.{topic_id}"
    
    tier_info = None
    cluster_info = None
    topic_info = None

    if os.path.exists(manifest_path):
        try:
            with open(manifest_path, "r", encoding="utf-8") as f:
                m = json.load(f)
            # v5.0 manifest shape: tiers[].clusters[].topics[] with topicId.
            for tier in m.get("tiers", []) or []:
                for c in tier.get("clusters", []) or []:
                    for t in c.get("topics", []) or []:
                        if t.get("topicId") == topic_id or t.get("topicId") == normalized_id or t.get("id") == topic_id:
                            topic_info = dict(t)
                            topic_info.setdefault("id", t.get("topicId") or topic_id)
                            cluster_info = {"code": c.get("clusterCode") or c.get("code", ""), "title": c.get("title", "General"), "id": c.get("clusterId") or c.get("id", "")}
                            tier_info = {"code": str(tier.get("tierCode") or tier.get("code") or ""), "name": tier.get("name") or tier.get("title") or "Tier"}
                            break
                    if topic_info:
                        break
                if topic_info:
                    break
            clusters = m.get("curriculum", {}).get("clusters", [])
            for c in (clusters if not topic_info else []):
                for t in c.get("topics", []):
                    if t.get("id") == topic_id or t.get("id") == normalized_id:
                        topic_info = t
                        cluster_info = c
                        tier_code = c.get("code", "0").split(".")[0] if "." in c.get("code", "") else "0"
                        tier_info = {"code": tier_code, "name": f"Tier {tier_code}"}
                        break
                if topic_info:
                    break
        except Exception:
            pass

    if not topic_info:
        raw_core = topic_id.replace("topic.", "")
        tier_code = raw_core.split(".")[0] if "." in raw_core else "0"
        tier_info = {"code": tier_code, "name": f"Tier {tier_code}"}
        cluster_info = {"code": f"{tier_code}.1", "title": "General", "id": f"cluster.{tier_code}.1"}
        clean_name = raw_core.replace("-", " ").title()
        topic_info = {"id": topic_id, "title": clean_name}

    return tier_info, cluster_info, topic_info

def extract_or_infer_hypothesis(topic_id, topic_title, cluster_title, discussion_summary, user_hypothesis=None, domain_pack="system-design"):
    if user_hypothesis and user_hypothesis.strip():
        return user_hypothesis.strip()
    
    # Check if discussion_summary contains an explicit hypothesis marker
    if discussion_summary:
        m = re.search(r'(?:hypothesis|initial intuition|initial assumption|working model|assumed)\s*:\s*([^\n\.]+[\.\n]?)', discussion_summary, re.IGNORECASE)
        if m:
            return m.group(1).strip()

    # Domain-aware context summary for fast future reference
    t_lower = (topic_id + " " + topic_title).lower()
    if domain_pack != "system-design":
        return f"Initial working model for {topic_title}: a first-pass mental model that the lesson then stress-tests against boundary cases and counterexamples."
    if "tcp" in t_lower or "udp" in t_lower:
        return "Choosing between TCP and UDP balances ordered byte-stream reliability against head-of-line blocking and tail-latency predictability."
    elif "lru" in t_lower or "lfu" in t_lower or "cache" in t_lower:
        return "Cache replacement policies trade recency sensitivity against scan resistance and metadata overhead under skewed workloads."
    elif "consistent-hash" in t_lower or "hashing" in t_lower:
        return "Distributed partitioning requires bounding key remapping to O(K/N) during node churn instead of full O(K) re-sharding."
    elif "raft" in t_lower or "paxos" in t_lower or "consensus" in t_lower or "leader" in t_lower:
        return "Replicated state machines rely on strict quorum intersection and monotonic term numbers to preserve linearizability across partitions."
    elif "wal" in t_lower or "write-ahead" in t_lower or "lsm" in t_lower or "btree" in t_lower or "storage" in t_lower:
        return "Storage engines reconcile durable commit guarantees with disk I/O physics by decoupling sequential log appends from background page/table compaction."
    elif "rate" in t_lower or "token-bucket" in t_lower or "leaky" in t_lower:
        return "Traffic shaping must absorb legitimate micro-bursts while preventing boundary-window spikes from saturating downstream capacity."
    elif "crdt" in t_lower or "sync" in t_lower or "offline" in t_lower or "eventual" in t_lower:
        return "Offline-first and multi-region state replication requires deterministic convergence without relying on synchronized physical wall clocks."
    elif "queue" in t_lower or "kafka" in t_lower or "pub-sub" in t_lower or "backpressure" in t_lower:
        return "Asynchronous messaging decouples producer bursts from consumer throughput using bounded buffers and explicit backpressure."
    else:
        return f"Architectural design for {topic_title} centers on bounding tail latency, failure blast radius, and resource saturation under load."

def extract_or_synthesize_friction(discussion_summary, topic_title, domain_pack="system-design"):
    if discussion_summary and len(discussion_summary.strip()) > 30:
        return discussion_summary.strip()
    if domain_pack != "system-design":
        return f"""- **Key Constraints**: The core claim for {topic_title} only holds while its preconditions are satisfied; violating them is where naive applications break.
- **Boundary Cases**: Edge cases and counterexamples encountered during discussion exposed where the first-pass model was incomplete.
- **Trade-Off Implication**: Every application of the claim carries a measurable cost (time, precision, scope, or complexity) that must be weighed explicitly."""
    return f"""- **Failure Boundaries**: Uncoordinated node crashes, cross-AZ network partitions, and asymmetric packet loss expose hidden synchronous dependencies in {topic_title}.
- **Bottleneck Mechanics**: Under partial degradation or membership churn, unbounded retries and head-of-line stalls amplify tail latency and queue depth.
- **Trade-Off Implication**: Strong consistency or ordering guarantees always carry a measurable tax in round-trip latency, memory buffering, or operational complexity."""

def build_rules_of_thumb(topic_id, topic_title, domain_pack="system-design"):
    t_lower = (topic_id + " " + topic_title).lower()
    if domain_pack != "system-design":
        return [
            ("Core Invariant", f"State the invariant of {topic_title} in one sentence, then name the condition under which it stops holding.", "Validity bound: the invariant is only as strong as its stated preconditions; re-verify them whenever the setting changes."),
            ("Application Rule", "Apply the core claim only where its preconditions hold. Verify preconditions before generalizing a worked example to a new case.", "Transfer check: if a precondition cannot be verified, treat the claim as a hypothesis, not a rule.")
        ]
    if "tcp" in t_lower or "udp" in t_lower:
        return [
            ("Ordering vs. Head-of-Line Blocking", "Use single-stream TCP when sequential byte-stream order is strictly mandatory. When concurrent independent requests share a lossy link, switch to QUIC/multiplexed UDP so packet loss on stream A never stalls stream B.", "RTT latency floor (~5 μs/km silica). Bandwidth-Delay Product (BDP = RTT × Bandwidth) dictates buffer sizing; standard 64KB window caps 10Gbps link at 50ms RTT to ~10Mbps."),
            ("Connection Lifecycle & Handshake Tax", "Avoid establishing fresh TCP handshakes (1 RTT) + TLS (1-2 RTTs) on the critical RPC path. Maintain persistent, warmed connection pools with keep-alives.", "SYN flood backlog limits; TCP TIME_WAIT socket exhaustion (~60s socket recycle) limits ephemeral port pool (65,535).")
        ]
    elif "lru" in t_lower or "lfu" in t_lower or "cache" in t_lower:
        return [
            ("Recency vs. Frequency Pollution", "Use W-TinyLFU or 2Q/SLRU instead of naive LRU when workloads exhibit batch table scans. A single analytical query will evict entire hot working sets in pure LRU.", "Cache hit ratio curve: P80 working set requires P20 memory footprint (Zipfian distribution α ≥ 0.8)."),
            ("Cache Penetration & Stampede (Thundering Herd)", "Always protect cache misses with single-flight mutexes (coalescing) and probabilistic early expiration (XFetch algorithm) or cached tombstone nulls for non-existent keys.", "Bloom filter sizing: ~10 bits per key guarantees ≤ 1% false positive rate for cache avoidance.")
        ]
    elif "consistent-hash" in t_lower or "hashing" in t_lower:
        return [
            ("Membership Churn vs. Key Migration", "Never use modulo hashing `hash(k) % N` in dynamic clusters. Consistent hashing bounds key migration to exactly K/N keys during node addition or departure.", "Ring topology: Minimum 150-250 virtual nodes (vnodes) per physical node to bring load variance standard deviation below 5%."),
            ("Hot-Spot & Cascade Prevention", "Virtual nodes must be distributed pseudo-randomly across physical failure domains (racks, availability zones) so node loss redistributes load evenly across all surviving peers.", "Rebalance blast radius: O(K/N) keys moved vs O(K) in naive modulo hashing.")
        ]
    elif "wal" in t_lower or "write-ahead" in t_lower or "lsm" in t_lower or "btree" in t_lower or "storage" in t_lower:
        return [
            ("Random I/O vs Sequential Log Append", "Never write transactional updates randomly across disk pages on the critical commit path. Append sequentially to an append-only Write-Ahead Log (WAL), then asynchronously flush dirty memory pages (B-Tree checkpoint) or compact SSTables (LSM).", "Sequential SSD write: 2,500+ MB/s vs Random 4KB IOPS ceiling (~50-100K IOPS without fsync batching). Group commit batching amortizes fsync latency."),
            ("Read vs. Write Amplification", "LSM-Trees optimize for ultra-high write throughput (Write Amplification ~10-30x, Read Amplification managed via Bloom filters). B-Trees optimize for point reads and range scans at the cost of random write page fragmentation.", "Space amplification bound: Keep LSM compaction tiering tuned to prevent disk fill-up during peak ingestion.")
        ]
    elif "raft" in t_lower or "paxos" in t_lower or "consensus" in t_lower or "leader" in t_lower:
        return [
            ("Quorum Intersection Invariant", "Any two majorities of size Q = ⌊N/2⌋ + 1 in a cluster of N nodes MUST overlap by at least one node: (2Q > N). This single overlapping node is guaranteed to hold the highest monotonic term/log index.", "Fault tolerance bound: F = ⌊(N - 1) / 2⌋ failures tolerated. 3 nodes tolerate 1 failure; 5 nodes tolerate 2 failures. Even node counts add cost without increasing fault tolerance."),
            ("Split-Brain & Asymmetric Network Partitions", "Leaders must maintain quorum heartbeats and lease renewals before serving linearizable reads. When partitioned into a minority partition, reject writes immediately to avoid stale state accumulation.", "Heartbeat interval << Election timeout (typically 50ms vs 150-300ms randomized) to prevent spurious leader elections.")
        ]
    elif "crdt" in t_lower or "sync" in t_lower or "offline" in t_lower:
        return [
            ("Commutativity & Convergence vs. Central Locking", "In offline-first or multi-region mobile topologies, mutations must be formulated as mathematically monotonic semi-lattices (associative, commutative, idempotent). Never rely on synchronized wall clocks for LWW.", "State-based CRDTs transmit full state or delta-state; operation-based CRDTs require exactly-once causal delivery."),
            ("Tombstone Garbage Collection", "Deletions cannot physically discard records immediately while offline peers exist. Mark records as tombstoned, propagating deletions through causal vectors before purging.", "Tombstone compaction interval must exceed maximum client offline grace window.")
        ]
    else:
        return [
            ("Failure Domain Isolation & Blast Radius", "Decouple critical synchronously coordinated paths from asynchronous eventual background reconciliation. Design every boundary assuming the downstream dependency will fail with high latency rather than immediate connection reset.", "Little's Law: Concurrent In-Flight Requests = Arrival Rate (λ) × Average Service Time (W). Under downstream latency spikes from 10ms to 1000ms, concurrency surges 100x, exhausting thread and connection pools unless circuit breakers trip."),
            ("Idempotency & Retry Safety", "All network mutations across distributed boundaries must carry unique client-generated Idempotency Keys (`Idempotency-Key: <UUID>`). Retries without idempotency guarantees duplicate writes and ledger corruption.", "Exponential backoff with full jitter formula: `sleep = rand(0, min(max_backoff, base * 2^attempt))` eliminates thundering herd synchronization.")
        ]

def build_note_markdown(tier, cluster, topic, evidence, discussion_summary, hypothesis, today_str, domain_pack="system-design"):
    title = topic.get("title", "Topic Note")
    cluster_title = cluster.get("title", cluster.get("code", "General"))
    tier_title = tier.get("name", f"Tier {tier.get('code')}")
    topic_id = topic.get("id", "")

    user_hypothesis = extract_or_infer_hypothesis(topic_id, title, cluster_title, discussion_summary, hypothesis, domain_pack=domain_pack)
    friction_text = extract_or_synthesize_friction(discussion_summary, title, domain_pack=domain_pack)
    if evidence and evidence.strip():
        derived_claim = evidence.strip()
    elif domain_pack == "system-design":
        derived_claim = f"{title} enforces deterministic ordering and bounded blast radius by decoupling volatile state from the critical write path."
    else:
        derived_claim = f"{title}: verified core claim (see lesson synthesis) with explicit preconditions and boundary conditions."
    rules = build_rules_of_thumb(topic_id, title, domain_pack=domain_pack)

    lines = []
    lines.append(f"# {title}")
    lines.append(f"**Track**: {tier_title} ➔ {cluster_title}")
    lines.append(f"**Updated**: {today_str}\n")
    
    lines.append("## 1. Core Context & Problem Space")
    lines.append(f"> {user_hypothesis}\n")

    lines.append("## 2. Failure Modes & Bottleneck Mechanics" if domain_pack == "system-design" else "## 2. Friction, Boundary Cases & Counterexamples")
    lines.append(friction_text + "\n")

    lines.append("## 3. Core Architectural Invariant" if domain_pack == "system-design" else "## 3. Core Claim")
    lines.append(f"> {derived_claim}\n")

    lines.append("## 4. Trade-Offs & Sizing Reference" if domain_pack == "system-design" else "## 4. Decision Rules & Bounds")
    lines.append("| Architectural Trade-Off / Constraint | Operational Decision Rule | Production Bound / Sizing Invariant |" if domain_pack == "system-design" else "| Trade-Off / Constraint | Operational Decision Rule | Bound / Validity Condition |")
    lines.append("| :--- | :--- | :--- |")
    for r in rules:
        lines.append(f"| **{r[0]}** | {r[1]} | {r[2]} |")
    lines.append("")

    return "\n".join(lines)

def load_topic_highlights(instance_dir, topic_id, topic_info=None):
    """Load and deduplicate learner highlights persisted for this topic."""
    if not instance_dir or not os.path.isdir(instance_dir):
        return []
    hl_dir = os.path.join(instance_dir, "highlights")
    if not os.path.isdir(hl_dir):
        return []

    raw_slug = topic_id.replace("topic.", "").replace(".", "-")
    slugified = slugify(topic_id.replace("topic.", ""))
    stems = []
    for s in [raw_slug, slugified]:
        if s and s not in stems:
            stems.append(s)

    if topic_info and topic_info.get("lessonArtifact"):
        art_base = os.path.splitext(os.path.basename(topic_info["lessonArtifact"]))[0]
        if art_base and art_base not in stems:
            stems.append(art_base)

    candidates = []
    for st in stems:
        candidates.extend([
            os.path.join(hl_dir, f"lessons--{st}.html.json"),
            os.path.join(hl_dir, f"lessons--{st}.json"),
            os.path.join(hl_dir, f"lessons--{st}.md.json"),
            os.path.join(hl_dir, f"{st}.html.json"),
            os.path.join(hl_dir, f"{st}.json"),
            os.path.join(hl_dir, f"{st}.md.json"),
        ])

    # Also include any highlight files matching the topic leaf slug
    leaf = stems[-1].split("-", 2)[-1] if stems else ""
    try:
        for fname in sorted(os.listdir(hl_dir)):
            if fname.endswith(".json") and (any(st in fname for st in stems) or (leaf and len(leaf) > 3 and leaf in fname)):
                cand = os.path.join(hl_dir, fname)
                if cand not in candidates:
                    candidates.append(cand)
    except Exception:
        pass

    combined = []
    seen_ids = set()
    for c in candidates:
        if os.path.isfile(c):
            try:
                with open(c, "r", encoding="utf-8") as f:
                    data = json.load(f)
                items = data if isinstance(data, list) else data.get("highlights", [])
                for item in items:
                    if isinstance(item, dict) and item.get("text"):
                        hl_id = item.get("id") or f"{item.get('text', '')}_{item.get('color', '')}"
                        if hl_id not in seen_ids:
                            seen_ids.add(hl_id)
                            combined.append(item)
            except Exception:
                pass
    return combined

def format_highlights_markdown_section(highlights):
    """Format saved highlights as clean reference passages without decorative color semantics."""
    if not highlights:
        return ""
    lines = [
        "## Highlighted Passages",
        "",
    ]
    for hl in highlights:
        pane_id = hl.get("paneId") or ""
        m = re.search(r"section-(\d+)", pane_id)
        stage_prefix = f"**[Stage {m.group(1)}]** " if m else ""
        text = re.sub(r"\s+", " ", str(hl.get("text") or "")).strip()
        if text:
            lines.append(f"- {stage_prefix}*\"{text}\"*")
    lines.append("")
    return "\n".join(lines)

def _strip_html_tags(raw):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", str(raw or ""))).strip()

def extract_lesson_glossary_terms(instance_dir, topic_id, topic_info=None):
    """Extract key glossary terms from the topic's generated lesson JSON or HTML artifact."""
    if not instance_dir or not os.path.isdir(instance_dir):
        return []
    base_dir = os.path.dirname(os.path.abspath(instance_dir))
    raw_slug = slugify(topic_id.replace("topic.", ""))
    cand_files = [
        os.path.join(instance_dir, "lessons", f".generated-{raw_slug}.json"),
        os.path.join(instance_dir, "lessons", f"{raw_slug}.json"),
        os.path.join(instance_dir, "lessons", f"{raw_slug}.html"),
        os.path.join(base_dir, "lessons", f"{raw_slug}.html"),
    ]
    if topic_info and topic_info.get("lessonArtifact"):
        art_rel = topic_info["lessonArtifact"].lstrip("/")
        cand_files.insert(0, os.path.join(instance_dir, art_rel))
        cand_files.insert(1, os.path.join(base_dir, art_rel))

    terms = []
    seen = set()

    def add_term(title, badge, body):
        clean_title = _strip_html_tags(title).replace("💡", "").replace("Jargon Unpacked:", "").strip()
        clean_badge = _strip_html_tags(badge)
        clean_body = _strip_html_tags(body)
        if clean_title and clean_body and clean_title.lower() not in seen:
            seen.add(clean_title.lower())
            terms.append({"term": clean_title, "badge": clean_badge, "definition": clean_body})

    def scan_html_blob(blob):
        if not blob:
            return
        # Match inline tooltip popovers
        for m in re.finditer(
            r'<span[^>]*class="jargon-popover-title"[^>]*>(.*?)</span>.*?'
            r'<span[^>]*class="jargon-popover-badge"[^>]*>(.*?)</span>.*?'
            r'<div[^>]*class="jargon-popover-body"[^>]*>(.*?)</div>',
            blob,
            flags=re.DOTALL | re.IGNORECASE,
        ):
            add_term(m.group(1), m.group(2), m.group(3))
        for m in re.finditer(
            r'<span[^>]*class="jargon-popover-title"[^>]*>(.*?)</span>.*?'
            r'<span[^>]*class="jargon-popover-badge"[^>]*>(.*?)</span>.*?'
            r'<span[^>]*class="jargon-popover-body"[^>]*>(.*?)</span>',
            blob,
            flags=re.DOTALL | re.IGNORECASE,
        ):
            add_term(m.group(1), m.group(2), m.group(3))
        # Match standalone jargon cards
        for m in re.finditer(
            r'<[^>]*class="jargon-title"[^>]*>(.*?)</[^>]+>.*?'
            r'<[^>]*class="jargon-pill"[^>]*>(.*?)</[^>]+>.*?'
            r'<div[^>]*class="jargon-body"[^>]*>(.*?)</div>',
            blob,
            flags=re.DOTALL | re.IGNORECASE,
        ):
            add_term(m.group(1), m.group(2), m.group(3))

    for cf in cand_files:
        if not os.path.isfile(cf):
            continue
        try:
            with open(cf, "r", encoding="utf-8") as f:
                raw = f.read()
            if cf.endswith(".json"):
                data = json.loads(raw)
                for node in data.get("nodes", []):
                    if isinstance(node, dict):
                        if node.get("type") == "jargon":
                            add_term(node.get("term") or node.get("title", ""), node.get("badge", ""), node.get("definition") or node.get("body", ""))
                        for k in ("html", "text", "content", "explanation"):
                            if isinstance(node.get(k), str) and "jargon-" in node[k]:
                                scan_html_blob(node[k])
                for sec in data.get("sections", []):
                    if isinstance(sec, dict):
                        for k in ("html", "text", "content"):
                            if isinstance(sec.get(k), str) and "jargon-" in sec[k]:
                                scan_html_blob(sec[k])
            else:
                scan_html_blob(raw)
        except Exception:
            pass
    return terms

def format_glossary_markdown_section(glossary_terms):
    """Format extracted key glossary terms as a concise quick-reference section."""
    if not glossary_terms:
        return ""
    lines = [
        "## Key Glossary",
        "",
    ]
    for g in glossary_terms:
        term = g.get("term", "").strip()
        badge = g.get("badge", "").strip()
        defn = g.get("definition", "").strip()
        badge_str = f" ({badge})" if badge else ""
        if term and defn:
            lines.append(f"- **{term}**{badge_str}: {defn}")
    lines.append("")
    return "\n".join(lines)

def get_clean_tier_slug(tier):
    tier_name = tier.get("name", "")
    clean_name = re.sub(r'^tier\s*\d+\s*[:—\-]?\s*', '', tier_name, flags=re.IGNORECASE).strip()
    tier_code = str(tier.get("code", "0")).strip()
    if clean_name:
        return f"tier-{tier_code}-{slugify(clean_name)}"
    return f"tier-{tier_code}"

def get_clean_cluster_slug(cluster):
    raw_title = cluster.get('title', '')
    clean_title = re.sub(r'^(?:🔁\s*)?\d+\.?\s*(?:\[[^\]]+\])?\s*', '', raw_title).strip()
    return f"cluster-{slugify(cluster.get('code', '0'))}-{slugify(clean_title or 'general')}"

def write_note_per_topic(notes_dir, tier, cluster, topic, note_content):
    tier_slug = get_clean_tier_slug(tier)
    cluster_slug = get_clean_cluster_slug(cluster)
    topic_slug = f"{slugify(topic['id'].replace('topic.', ''))}.md"

    target_dir = os.path.join(notes_dir, tier_slug, cluster_slug)
    os.makedirs(target_dir, exist_ok=True)
    target_path = os.path.join(target_dir, topic_slug)

    with open(target_path, "w", encoding="utf-8") as f:
        f.write(note_content)

    return target_path

def write_note_per_cluster(notes_dir, tier, cluster, topic, note_content):
    tier_slug = get_clean_tier_slug(tier)
    cluster_slug = f"{get_clean_cluster_slug(cluster)}.md"

    target_dir = os.path.join(notes_dir, tier_slug)
    os.makedirs(target_dir, exist_ok=True)
    target_path = os.path.join(target_dir, cluster_slug)

    demoted_content = demote_markdown_headings(note_content)
    header = f"# Cluster Notes: {cluster.get('title', cluster['code'])}\n**Tier**: {tier['name']}\n\n"

    if not os.path.exists(target_path):
        with open(target_path, "w", encoding="utf-8") as f:
            f.write(header + f"---\n\n{demoted_content}\n")
    else:
        with open(target_path, "r", encoding="utf-8") as f:
            existing = f.read()
        topic_title = topic.get("title", topic["id"])
        topic_header = f"## {topic_title}"
        if topic_header in existing:
            pattern = re.escape(topic_header) + r"[\s\S]*?(?=(?:\n---\n|\Z))"
            updated = re.sub(pattern, demoted_content.strip(), existing)
            with open(target_path, "w", encoding="utf-8") as f:
                f.write(updated)
        else:
            with open(target_path, "a", encoding="utf-8") as f:
                f.write(f"\n\n---\n\n{demoted_content}\n")

    return target_path

def write_note_per_tier(notes_dir, tier, cluster, topic, note_content):
    tier_slug = get_clean_tier_slug(tier)
    tier_filename = f"{tier_slug}.md"
    os.makedirs(notes_dir, exist_ok=True)
    target_path = os.path.join(notes_dir, tier_filename)

    demoted_content = demote_markdown_headings(note_content)
    header = f"# Tier Notes: {tier['name']}\n\n"

    if not os.path.exists(target_path):
        with open(target_path, "w", encoding="utf-8") as f:
            f.write(header + f"---\n\n{demoted_content}\n")
    else:
        with open(target_path, "r", encoding="utf-8") as f:
            existing = f.read()
        topic_title = topic.get("title", topic["id"])
        topic_header = f"## {topic_title}"
        if topic_header in existing:
            pattern = re.escape(topic_header) + r"[\s\S]*?(?=(?:\n---\n|\Z))"
            updated = re.sub(pattern, demoted_content.strip(), existing)
            with open(target_path, "w", encoding="utf-8") as f:
                f.write(updated)
        else:
            with open(target_path, "a", encoding="utf-8") as f:
                f.write(f"\n\n---\n\n{demoted_content}\n")

    return target_path

def write_note_single_file(notes_dir, tier, cluster, topic, note_content, domain_pack="byoc"):
    os.makedirs(notes_dir, exist_ok=True)
    legacy_path = os.path.join(notes_dir, "SYSTEM-DESIGN-NOTES.md")
    neutral_path = os.path.join(notes_dir, "STUDY-NOTES.md")
    if domain_pack == "system-design" or os.path.exists(legacy_path):
        target_path = legacy_path
        master_title = "# Agentic Learning Studio — Master Study Notes\n"
    else:
        target_path = neutral_path
        master_title = "# Agentic Learning Studio — Master Study Notes\n"

    topic_title = topic.get("title", topic["id"])
    today_str = datetime.date.today().isoformat()
    demoted_content = demote_markdown_headings(note_content)
    topic_header = f"## {topic_title}"

    if not os.path.exists(target_path):
        header = [
            master_title,
            "> Consolidated living notes synthesized during active learning topic defenses.\n",
            "## Table of Contents",
            f"- [{topic_title}](#{slugify(topic_title)}) — Verified {today_str}\n",
            "---\n"
        ]
        with open(target_path, "w", encoding="utf-8") as f:
            f.write("\n".join(header) + f"\n{demoted_content}\n")
    else:
        with open(target_path, "r", encoding="utf-8") as f:
            existing = f.read()

        toc_entry = f"- [{topic_title}](#{slugify(topic_title)}) — Verified {today_str}"
        if "## Table of Contents" in existing:
            parts = existing.split("## Table of Contents", 1)
            toc_and_rest = parts[1].split("---\n", 1)
            toc_block = toc_and_rest[0].strip()
            rest = toc_and_rest[1] if len(toc_and_rest) > 1 else ""
            if topic_title not in toc_block:
                toc_block = toc_block + "\n" + toc_entry
            if topic_header in rest:
                pattern = re.escape(topic_header) + r"[\s\S]*?(?=(?:\n---\n|\Z))"
                updated_rest = re.sub(pattern, demoted_content.strip(), rest)
                new_content = parts[0] + "## Table of Contents\n\n" + toc_block + "\n\n---\n" + updated_rest
            else:
                new_content = parts[0] + "## Table of Contents\n\n" + toc_block + "\n\n---\n" + rest.rstrip() + f"\n\n---\n\n{demoted_content}\n"
        else:
            if topic_header in existing:
                pattern = re.escape(topic_header) + r"[\s\S]*?(?=(?:\n---\n|\Z))"
                new_content = re.sub(pattern, demoted_content.strip(), existing)
            else:
                new_content = existing.rstrip() + f"\n\n---\n\n{demoted_content}\n"

        with open(target_path, "w", encoding="utf-8") as f:
            f.write(new_content)

    return target_path

def resolve_instance_dir(raw_path=None):
    state_dirs = (".learning-studio", ".system-design")
    if raw_path:
        expanded = os.path.expanduser(raw_path)
        base = os.path.basename(os.path.normpath(expanded))
        if base in state_dirs and os.path.isdir(expanded):
            return expanded
        for name in state_dirs:
            cand = os.path.join(expanded, name)
            if os.path.isdir(cand) and os.path.isfile(os.path.join(cand, "manifest.json")):
                return cand
        if base not in state_dirs:
            return expanded

    for name in state_dirs:
        cwd_inst = os.path.abspath(name)
        if os.path.isdir(cwd_inst) and os.path.isfile(os.path.join(cwd_inst, "manifest.json")):
            return cwd_inst

    curr = os.getcwd()
    while True:
        for name in state_dirs:
            candidate = os.path.join(curr, name)
            if os.path.isdir(candidate) and os.path.isfile(os.path.join(candidate, "manifest.json")):
                return candidate
        parent = os.path.dirname(curr)
        if parent == curr:
            break
        curr = parent

    reg_candidates = [
        os.path.expanduser(os.environ.get("ALS_GLOBAL_DIR", "~/.learning-studio") + "/projects.json"),
        os.path.expanduser("~/.learning-studio/projects.json"),
        os.path.expanduser("~/.system-design-studio/projects.json"),
    ]
    for reg_path in reg_candidates:
        if os.path.isfile(reg_path):
            try:
                with open(reg_path, "r", encoding="utf-8") as f:
                    reg = json.load(f)
                active_id = reg.get("activeProjectId")
                for p in reg.get("projects", []):
                    if p.get("id") == active_id:
                        p_dir = os.path.expanduser(p.get("projectPath", ""))
                        for name in state_dirs:
                            cand = os.path.join(p_dir, name)
                            if os.path.isdir(cand) and os.path.isfile(os.path.join(cand, "manifest.json")):
                                return cand
            except Exception:
                pass

    return ".learning-studio"

def main():
    parser = argparse.ArgumentParser(description="Generate synthesized active-learning study notes for Agentic Learning Studio")
    parser.add_argument("--instance-dir", default=None, help="Path to .learning-studio directory")
    parser.add_argument("--topic-id", required=True, help="Completed topic identifier")
    parser.add_argument("--evidence", help="Mastery explanation text (derived invariant)")
    parser.add_argument("--hypothesis", help="Learner's initial intuition or hypothesis at the start of the topic")
    parser.add_argument("--discussion-summary", help="Summary of chat dialectic, edge cases, and friction explored")
    parser.add_argument("--notes-dir", help="Explicit target notes directory")
    parser.add_argument("--notes-structure", choices=["per-topic", "per-cluster", "per-tier", "single-file"], help="Notes structuring mode")
    parser.add_argument("--data-file", help="Path to NoteDocument or Lesson AST JSON file")
    parser.add_argument("--data", help="Raw JSON string of NoteDocument or Lesson AST")

    args = parser.parse_args()

    instance_dir = resolve_instance_dir(args.instance_dir)

    # Domain pack (v5.0): gates systems-specific fallback heuristics.
    domain_pack = "system-design"
    _manifest_path = os.path.join(instance_dir, "manifest.json")
    if os.path.isfile(_manifest_path):
        try:
            with open(_manifest_path, "r", encoding="utf-8") as _mf:
                _m = json.load(_mf)
            domain_pack = _m.get("domainPack") or ("system-design" if "curriculum" in _m else "byoc")
        except Exception:
            pass

    settings = resolve_settings(instance_dir)
    if not settings.get("autoGenerateNotes", True):
        print("ℹ️ Auto-generation of notes is disabled in settings. Skipping.")
        sys.exit(0)

    # Resolve notes directory
    abs_inst = os.path.abspath(instance_dir)
    base_dir = os.path.dirname(abs_inst) if os.path.basename(abs_inst) in (".system-design", ".learning-studio") else abs_inst

    configured_notes_dir = args.notes_dir or settings.get("paths", {}).get("notesDir") or settings.get("notesDir") or "notes"
    if os.path.isabs(configured_notes_dir):
        notes_dir = configured_notes_dir
    else:
        notes_dir = os.path.normpath(os.path.join(base_dir, configured_notes_dir))

    notes_structure = args.notes_structure or settings.get("notesStructure") or "per-topic"

    tier, cluster, topic = resolve_topic_metadata(instance_dir, args.topic_id)
    today_str = datetime.date.today().isoformat()

    # Dynamic NoteDocument AST Construction
    note_body = None
    explicit_payload = None
    raw_topic_slug = slugify(args.topic_id.replace("topic.", ""))
    if args.data_file and os.path.isfile(args.data_file):
        try:
            with open(args.data_file, "r", encoding="utf-8") as f:
                explicit_payload = json.load(f)
        except Exception:
            pass
    elif args.data:
        try:
            explicit_payload = json.loads(args.data)
        except Exception:
            pass
    else:
        # Auto-discover signed-off notes JSON produced by als-notes-crafter
        for cand_note_json in [
            os.path.join(instance_dir, f".generated-note-{raw_topic_slug}.json"),
            os.path.join(instance_dir, "notes", f".generated-note-{raw_topic_slug}.json"),
        ]:
            if os.path.isfile(cand_note_json):
                try:
                    with open(cand_note_json, "r", encoding="utf-8") as f:
                        explicit_payload = json.load(f)
                    break
                except Exception:
                    pass

    is_v52_mental_model = False
    if explicit_payload and NoteDocument:
        try:
            note_keys = (
                "mental_model_sections",
                "mentalModelSections",
                "sections",
                "rules_of_thumb",
                "rulesOfThumb",
                "derived_invariant",
                "core_invariant",
                "core_context",
                "mechanics_and_failures",
                "future_safe_anchors",
            )
            if any(k in explicit_payload for k in note_keys):
                doc = NoteDocument.from_dict(explicit_payload)
                is_v52_mental_model = bool(doc.mental_model_sections)
            else:
                doc = NoteDocument.from_lesson(
                    explicit_payload,
                    hypothesis=args.hypothesis or "",
                    friction=args.discussion_summary or "",
                    evidence=args.evidence or ""
                )
            if not doc.rules_of_thumb and not is_v52_mental_model:
                domain_rules = build_rules_of_thumb(args.topic_id, doc.title or topic.get("title", ""), domain_pack=domain_pack)
                for r in domain_rules:
                    doc.add_rule(r[0], r[1], r[2])
            note_body = doc.to_markdown(domain_pack=domain_pack)
        except Exception:
            note_body = None

    # Check for delivered lesson AST on disk if not explicitly passed
    if not note_body and NoteDocument:
        raw_topic_slug = slugify(args.topic_id.replace("topic.", ""))
        cand_paths = [
            os.path.join(instance_dir, "lessons", f".generated-{raw_topic_slug}.json"),
            os.path.join(instance_dir, "lessons", f"{raw_topic_slug}.json"),
            os.path.join(base_dir, "lessons", f".generated-{raw_topic_slug}.json"),
            os.path.join(base_dir, "lessons", f"{raw_topic_slug}.json"),
        ]
        if topic and topic.get("lessonArtifact"):
            base_art = os.path.splitext(topic["lessonArtifact"])[0]
            cand_paths.append(os.path.join(instance_dir, f"{base_art}.json"))
            cand_paths.append(os.path.join(base_dir, f"{base_art}.json"))

        for cp in cand_paths:
            if os.path.isfile(cp):
                try:
                    with open(cp, "r", encoding="utf-8") as f:
                        l_payload = json.load(f)
                    doc = NoteDocument.from_lesson(
                        l_payload,
                        hypothesis=args.hypothesis or "",
                        friction=args.discussion_summary or "",
                        evidence=args.evidence or ""
                    )
                    if not doc.rules_of_thumb:
                        domain_rules = build_rules_of_thumb(args.topic_id, topic.get("title", ""), domain_pack=domain_pack)
                        for r in domain_rules:
                            doc.add_rule(r[0], r[1], r[2])
                    note_body = doc.to_markdown()
                    break
                except Exception:
                    pass

    # Fallback to domain synthesis if no AST available
    if not note_body:
        note_body = build_note_markdown(tier, cluster, topic, args.evidence, args.discussion_summary, args.hypothesis, today_str, domain_pack=domain_pack)

    # Incorporate key glossary terms from lesson context (unless already integrated/callouted by agentic v5.2 JSON)
    has_glossary_callout = bool(
        re.search(r"^>\s*\[!NOTE\]\s*(?:Key Terms|Key Glossary|Glossary)", note_body, re.MULTILINE)
        or "## Key Glossary" in note_body
    )
    if not is_v52_mental_model and not has_glossary_callout:
        glossary_terms = extract_lesson_glossary_terms(instance_dir, args.topic_id, topic)
        if glossary_terms:
            gl_section = format_glossary_markdown_section(glossary_terms)
            if gl_section:
                note_body = note_body.rstrip() + "\n\n" + gl_section

    # Incorporate learner highlights persisted on disk (unless already woven contextually by v5.2 crafter)
    highlights_already_integrated = bool(
        is_v52_mental_model
        or (isinstance(explicit_payload, dict) and explicit_payload.get("highlights_integrated"))
        or "## Highlighted Passages" in note_body
    )
    if not highlights_already_integrated:
        topic_highlights = load_topic_highlights(instance_dir, args.topic_id, topic)
        if topic_highlights:
            hl_section = format_highlights_markdown_section(topic_highlights)
            if hl_section:
                note_body = note_body.rstrip() + "\n\n" + hl_section

    if notes_structure == "per-cluster":
        saved_path = write_note_per_cluster(notes_dir, tier, cluster, topic, note_body)
    elif notes_structure == "per-tier":
        saved_path = write_note_per_tier(notes_dir, tier, cluster, topic, note_body)
    elif notes_structure == "single-file":
        saved_path = write_note_single_file(notes_dir, tier, cluster, topic, note_body, domain_pack=domain_pack)
    else: # per-topic
        saved_path = write_note_per_topic(notes_dir, tier, cluster, topic, note_body)

    print(f"📝 Study note compiled successfully ({notes_structure}):")
    print(f"   file://{saved_path}")

if __name__ == "__main__":
    main()
