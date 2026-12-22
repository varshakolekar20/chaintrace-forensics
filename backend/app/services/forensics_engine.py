import hashlib
import json
import math
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set, Tuple

import networkx as nx
import numpy as np
from sklearn.ensemble import IsolationForest

from app.core.config import settings


def risk_level_from_score(score: int) -> str:
    if score >= 75:
        return "CRITICAL"
    if score >= 50:
        return "HIGH"
    if score >= 25:
        return "MEDIUM"
    return "LOW"


def compute_dataset_sha256(
    seed_address: str, data_source: str, transactions: List[Dict[str, Any]]
) -> str:
    canonical = {
        "seed_address": seed_address.lower(),
        "data_source": data_source,
        "transactions": sorted(
            [
                {
                    "tx_hash": t["tx_hash"],
                    "block_number": t["block_number"],
                    "tx_timestamp": t["tx_timestamp"],
                    "from_address": t["from_address"],
                    "to_address": t["to_address"],
                    "value_eth": round(float(t["value_eth"]), 6),
                }
                for t in transactions
            ],
            key=lambda x: (x["tx_timestamp"], x["tx_hash"]),
        ),
    }
    encoded = json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _detect_isolation_forest_anomalies(
    transactions: List[Dict[str, Any]], G: nx.DiGraph
) -> List[Dict[str, Any]]:
    """
    Uses scikit-learn IsolationForest to spot statistically unusual transaction
    amounts, gas urgency, or rapid inter-transaction timing.
    """
    if len(transactions) < 6:
        for tx in transactions:
            tx["is_anomaly"] = False
            tx["anomaly_score"] = 0.0
            tx["anomaly_reason"] = None
        return transactions

    # Precompute inter-transaction timing gaps per address
    addr_timestamps: Dict[str, List[int]] = defaultdict(list)
    for tx in transactions:
        addr_timestamps[tx["from_address"]].append(tx["tx_timestamp"])
        addr_timestamps[tx["to_address"]].append(tx["tx_timestamp"])

    for addr in addr_timestamps:
        addr_timestamps[addr].sort()

    def min_gap_for_tx(tx: Dict[str, Any]) -> float:
        ts = tx["tx_timestamp"]
        gaps = []
        for addr in (tx["from_address"], tx["to_address"]):
            arr = addr_timestamps[addr]
            for other_ts in arr:
                if other_ts != ts:
                    gaps.append(abs(ts - other_ts))
        return float(min(gaps)) if gaps else 86400.0

    values = np.array([float(tx["value_eth"]) for tx in transactions], dtype=float)
    gas_vals = np.array([float(tx.get("gas_price_gwei", 20.0)) for tx in transactions], dtype=float)
    med_val = float(np.median(values)) if len(values) else 1.0
    med_gas = float(np.median(gas_vals)) if len(gas_vals) else 20.0

    features = []
    gaps_cache = []
    for tx in transactions:
        val = float(tx["value_eth"])
        gas = float(tx.get("gas_price_gwei", 20.0))
        gap = min_gap_for_tx(tx)
        gaps_cache.append(gap)
        out_deg = float(G.out_degree(tx["from_address"])) if tx["from_address"] in G else 1.0
        in_deg = float(G.in_degree(tx["to_address"])) if tx["to_address"] in G else 1.0
        features.append(
            [
                math.log1p(max(val, 0.0)),
                math.log1p(max(gas, 0.0)),
                math.log1p(max(gap, 1.0)),
                out_deg + in_deg,
            ]
        )

    X = np.array(features, dtype=float)
    clf = IsolationForest(n_estimators=120, contamination=0.18, random_state=42)
    preds = clf.fit_predict(X)
    raw_scores = -clf.decision_function(X)  # higher = more anomalous

    min_s, max_s = float(np.min(raw_scores)), float(np.max(raw_scores))
    span = (max_s - min_s) if (max_s - min_s) > 1e-9 else 1.0

    for idx, tx in enumerate(transactions):
        norm_score = round(float((raw_scores[idx] - min_s) / span), 3)
        is_anom = bool(preds[idx] == -1)
        tx["is_anomaly"] = is_anom
        tx["anomaly_score"] = norm_score

        if is_anom:
            reasons = []
            if float(tx["value_eth"]) > max(med_val * 4.0, 5.0):
                reasons.append(f"high value ({tx['value_eth']:.2f} ETH vs {med_val:.2f} median)")
            if float(tx.get("gas_price_gwei", 0.0)) > max(med_gas * 2.0, 60.0):
                reasons.append(f"urgent gas ({tx['gas_price_gwei']:.1f} Gwei)")
            if gaps_cache[idx] <= 600:
                reasons.append(f"rapid burst timing ({int(gaps_cache[idx])}s gap)")
            if not reasons:
                reasons.append("multi-feature behavioral outlier")
            tx["anomaly_reason"] = "IsolationForest outlier: " + ", ".join(reasons)
        else:
            tx["anomaly_reason"] = None

    return transactions


def _compute_graph_layout(
    G: nx.DiGraph, seed_address: str, hop_distances: Dict[str, int]
) -> Dict[str, Tuple[float, float]]:
    """
    Computes a deterministic left-to-right hierarchical forensic flow layout:
    X-axis encodes hop distance / flow progression from seed, Y-axis separates
    nodes cleanly without overlap.
    """
    if not G.nodes:
        return {}

    # Bucket nodes by signed topological offset relative to seed:
    # Upstream sources (nodes that only feed into seed) sit at column -1,
    # Seed at 0, downstream hops at +1, +2, +3, +4.
    columns: Dict[int, List[str]] = defaultdict(list)
    for node in G.nodes:
        if node == seed_address:
            columns[0].append(node)
            continue

        # Check if node primarily sends into seed without receiving from seed
        has_path_from_seed = nx.has_path(G, seed_address, node)
        has_path_to_seed = nx.has_path(G, node, seed_address)

        if has_path_to_seed and not has_path_from_seed:
            dist = nx.shortest_path_length(G, node, seed_address)
            columns[-min(dist, 2)].append(node)
        elif has_path_from_seed:
            dist = nx.shortest_path_length(G, seed_address, node)
            columns[min(dist, 4)].append(node)
        else:
            columns[hop_distances.get(node, 2)].append(node)

    sorted_cols = sorted(columns.keys())
    col_count = max(len(sorted_cols), 1)
    x_step = 820.0 / max(col_count - 1, 1) if col_count > 1 else 0.0

    positions: Dict[str, Tuple[float, float]] = {}
    for col_idx, col_key in enumerate(sorted_cols):
        nodes_in_col = sorted(columns[col_key])
        n = len(nodes_in_col)
        x = 120.0 + col_idx * x_step if col_count > 1 else 520.0
        usable_h = 460.0
        for row_idx, node in enumerate(nodes_in_col):
            if n == 1:
                y = 290.0
            else:
                y = 65.0 + (usable_h / (n - 1)) * row_idx
            positions[node] = (round(x, 1), round(y, 1))

    return positions


def trace_multihop_funds(
    transactions: List[Dict[str, Any]],
    source_address: str,
    max_hops: int = 4,
    min_eth: float = 0.0,
    labels: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """
    Follows funds downstream from `source_address` across up to `max_hops` hops,
    enforcing chronological order along paths where possible, and ranks paths
    by flow volume.
    """
    source = source_address.strip().lower()
    labels = labels or {}

    # Build adjacency of individual transactions for chronological tracing
    adj: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for tx in sorted(transactions, key=lambda t: t["tx_timestamp"]):
        if float(tx["value_eth"]) >= min_eth and not tx.get("is_error"):
            adj[tx["from_address"]].append(tx)

    discovered_paths: List[Dict[str, Any]] = []

    def dfs(
        curr: str,
        last_ts: int,
        visited: List[str],
        tx_chain: List[Dict[str, Any]],
    ):
        if len(tx_chain) > 0:
            total_moved = sum(float(t["value_eth"]) for t in tx_chain)
            bottleneck = min(float(t["value_eth"]) for t in tx_chain)
            elapsed = tx_chain[-1]["tx_timestamp"] - tx_chain[0]["tx_timestamp"]
            discovered_paths.append(
                {
                    "hops": len(tx_chain),
                    "nodes": list(visited),
                    "node_labels": [labels.get(n, n[:10] + "...") for n in visited],
                    "tx_hashes": [t["tx_hash"] for t in tx_chain],
                    "amounts_eth": [round(float(t["value_eth"]), 4) for t in tx_chain],
                    "bottleneck_eth": round(bottleneck, 4),
                    "cumulative_eth": round(total_moved, 4),
                    "elapsed_seconds": max(0, int(elapsed)),
                    "terminal_address": curr,
                }
            )
        if len(tx_chain) >= max_hops:
            return

        for tx in adj.get(curr, []):
            nxt = tx["to_address"]
            if nxt in visited:
                continue
            # Follow money chronologically (allow <= 0 only on first edge)
            if tx_chain and tx["tx_timestamp"] < last_ts:
                continue
            dfs(nxt, tx["tx_timestamp"], visited + [nxt], tx_chain + [tx])

    dfs(source, 0, [source], [])

    # Sort longest + highest-volume trails first
    discovered_paths.sort(
        key=lambda p: (p["hops"], p["bottleneck_eth"], p["cumulative_eth"]),
        reverse=True,
    )
    top_paths = discovered_paths[:15]

    highlight_nodes: Set[str] = set()
    highlight_edges: Set[Tuple[str, str]] = set()
    for p in top_paths:
        for n in p["nodes"]:
            highlight_nodes.add(n)
        for u, v in zip(p["nodes"], p["nodes"][1:]):
            highlight_edges.add((u, v))

    return {
        "source_address": source,
        "max_hops": max_hops,
        "path_count": len(discovered_paths),
        "paths": top_paths,
        "highlight_nodes": sorted(highlight_nodes),
        "highlight_edges": [{"source": u, "target": v} for u, v in sorted(highlight_edges)],
    }


def analyze_forensics(
    case_id: str,
    seed_address: str,
    data_source: str,
    title: str,
    transactions: List[Dict[str, Any]],
    known_bad_map: Dict[str, Dict[str, Any]],
    labels: Optional[Dict[str, str]] = None,
    max_hops: int = 3,
) -> Dict[str, Any]:
    """
    Core NetworkX forensic pipeline:
    1. Constructs directed transaction graph.
    2. Runs 4 forensic rules (Rapid Pass-Through, Fan-Out Splitting, Circular Transfers, Scam Links).
    3. Runs scikit-learn IsolationForest anomaly detection.
    4. Computes explainable per-wallet and overall risk scores.
    5. Computes layout & 3-4 hop fund trace highlights.
    """
    seed = seed_address.strip().lower()
    labels = {k.lower(): v for k, v in (labels or {}).items()}
    txs = sorted(transactions, key=lambda t: t["tx_timestamp"])

    G = nx.DiGraph()
    G.add_node(seed)

    wallet_in_txs: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    wallet_out_txs: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    wallet_in_eth: Dict[str, float] = defaultdict(float)
    wallet_out_eth: Dict[str, float] = defaultdict(float)
    wallet_tx_count: Dict[str, int] = defaultdict(int)

    for tx in txs:
        u = tx["from_address"].lower()
        v = tx["to_address"].lower()
        val = float(tx["value_eth"])

        G.add_node(u)
        G.add_node(v)

        if G.has_edge(u, v):
            G[u][v]["total_eth"] += val
            G[u][v]["tx_count"] += 1
            G[u][v]["tx_hashes"].append(tx["tx_hash"])
            G[u][v]["last_ts"] = max(G[u][v]["last_ts"], tx["tx_timestamp"])
            G[u][v]["first_ts"] = min(G[u][v]["first_ts"], tx["tx_timestamp"])
        else:
            G.add_edge(
                u,
                v,
                total_eth=val,
                tx_count=1,
                tx_hashes=[tx["tx_hash"]],
                first_ts=tx["tx_timestamp"],
                last_ts=tx["tx_timestamp"],
                hop_depth=tx.get("hop_depth", 1),
            )

        wallet_out_txs[u].append(tx)
        wallet_in_txs[v].append(tx)
        wallet_out_eth[u] += val
        wallet_in_eth[v] += val
        wallet_tx_count[u] += 1
        if u != v:
            wallet_tx_count[v] += 1

    # Hop distances from seed on undirected projection
    undir = G.to_undirected()
    hop_distances = nx.single_source_shortest_path_length(undir, seed) if seed in undir else {seed: 0}

    # IsolationForest statistical anomaly detection
    txs = _detect_isolation_forest_anomalies(txs, G)

    # Rule evaluation per wallet
    wallet_rules: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    flags: List[Dict[str, Any]] = []
    flag_seq = 1

    def add_flag(
        wallet_addr: str,
        rule_code: str,
        rule_title: str,
        severity: str,
        points: int,
        description: str,
        evidence_txs: List[str],
    ):
        nonlocal flag_seq
        dedup_txs = list(dict.fromkeys(evidence_txs))
        # Prevent duplicate rule_code per wallet
        if any(r["rule_code"] == rule_code for r in wallet_rules[wallet_addr]):
            return
        rule_obj = {
            "rule_code": rule_code,
            "title": rule_title,
            "severity": severity,
            "points": points,
            "description": description,
            "evidence_tx_hashes": dedup_txs,
        }
        wallet_rules[wallet_addr].append(rule_obj)
        flags.append(
            {
                "id": f"{case_id}_flg_{flag_seq:03d}",
                "case_id": case_id,
                "wallet_address": wallet_addr,
                "rule_code": rule_code,
                "title": rule_title,
                "severity": severity,
                "points": points,
                "description": description,
                "evidence_tx_hashes": dedup_txs,
                "disposition": "worth_investigating",
                "reviewed_by": None,
                "reviewed_at": None,
            }
        )
        flag_seq += 1

    # --- RULE 1: Rapid Pass-Through Transfers ---
    for addr in sorted(G.nodes):
        in_list = [t for t in wallet_in_txs[addr] if float(t["value_eth"]) >= 0.5]
        out_list = [t for t in wallet_out_txs[addr] if float(t["value_eth"]) >= 0.5]
        for in_tx in in_list:
            matched = False
            for out_tx in out_list:
                dt = out_tx["tx_timestamp"] - in_tx["tx_timestamp"]
                if 0 <= dt <= settings.RAPID_PASSTHROUGH_WINDOW_SEC:
                    ratio = float(out_tx["value_eth"]) / max(float(in_tx["value_eth"]), 1e-9)
                    if ratio >= settings.RAPID_PASSTHROUGH_RATIO:
                        mins = max(1, round(dt / 60))
                        add_flag(
                            addr,
                            "RAPID_PASSTHROUGH",
                            "Rapid Pass-Through Transfer",
                            "HIGH",
                            30,
                            (
                                f"Received {in_tx['value_eth']:.2f} ETH and forwarded "
                                f"{out_tx['value_eth']:.2f} ETH ({ratio*100:.1f}%) within "
                                f"{dt}s (~{mins} min), indicating probable transit/mule behavior."
                            ),
                            [in_tx["tx_hash"], out_tx["tx_hash"]],
                        )
                        matched = True
                        break
            if matched:
                break

    # --- RULE 2: Fan-Out Splitting (One Wallet Splitting to Many) ---
    for addr in sorted(G.nodes):
        outs = sorted(
            [t for t in wallet_out_txs[addr] if float(t["value_eth"]) >= 0.1],
            key=lambda t: t["tx_timestamp"],
        )
        if len(outs) < settings.FAN_OUT_MIN_RECIPIENTS:
            continue
        for i in range(len(outs)):
            window_txs = [
                t
                for t in outs[i:]
                if t["tx_timestamp"] - outs[i]["tx_timestamp"] <= settings.FAN_OUT_WINDOW_SEC
            ]
            unique_recips = {t["to_address"] for t in window_txs}
            if len(unique_recips) >= settings.FAN_OUT_MIN_RECIPIENTS:
                total_split = sum(float(t["value_eth"]) for t in window_txs)
                span_min = max(
                    1,
                    round((window_txs[-1]["tx_timestamp"] - window_txs[0]["tx_timestamp"]) / 60),
                )
                add_flag(
                    addr,
                    "FAN_OUT_SPLITTING",
                    "Fan-Out Fund Splitting (Structuring)",
                    "HIGH",
                    25,
                    (
                        f"Distributed {total_split:.2f} ETH across {len(unique_recips)} distinct "
                        f"recipient wallets within {span_min} minutes across {len(window_txs)} transfers."
                    ),
                    [t["tx_hash"] for t in window_txs],
                )
                break

    # --- RULE 3: Circular Transfers (NetworkX Cycle Detection) ---
    cycle_nodes_recorded: Set[str] = set()
    try:
        cycles = []
        for idx, cyc in enumerate(nx.simple_cycles(G)):
            if 2 <= len(cyc) <= 6:
                cycles.append(cyc)
            if idx >= 40:
                break
        for cyc in cycles:
            cycle_tx_hashes: List[str] = []
            for a, b in zip(cyc, cyc[1:] + [cyc[0]]):
                if G.has_edge(a, b):
                    cycle_tx_hashes.extend(G[a][b]["tx_hashes"])
            cycle_preview = " -> ".join([c[:8] + "..." for c in (cyc + [cyc[0]])])
            for node in cyc:
                if node not in cycle_nodes_recorded:
                    cycle_nodes_recorded.add(node)
                    add_flag(
                        node,
                        "CIRCULAR_TRANSFER",
                        "Circular Transfer / Peel Loop",
                        "HIGH",
                        25,
                        (
                            f"Participates in a {len(cyc)}-wallet directed transfer cycle "
                            f"({cycle_preview}), consistent with wash-cycling or layering."
                        ),
                        cycle_tx_hashes,
                    )
    except Exception:
        pass

    # --- RULE 4: Links to Publicly Reported Scam / Sanctioned Addresses ---
    known_bad_addrs = set(known_bad_map.keys())
    for addr in sorted(G.nodes):
        if addr in known_bad_addrs:
            info = known_bad_map[addr]
            conn_txs = [t["tx_hash"] for t in wallet_in_txs[addr] + wallet_out_txs[addr]]
            add_flag(
                addr,
                "SCAM_LINK_DIRECT",
                f"Known Scam / Threat Address ({info['category']})",
                "CRITICAL",
                45,
                (
                    f"Matched address in threat intelligence registry: '{info['entity_name']}' "
                    f"(Source: {info['source']})."
                ),
                conn_txs,
            )

    # Check 1-3 hop exposure to known bad addresses
    for bad_addr in sorted(known_bad_addrs.intersection(set(G.nodes))):
        info = known_bad_map[bad_addr]
        for node in sorted(G.nodes):
            if node == bad_addr:
                continue
            shortest_path = None
            direction_desc = ""
            if nx.has_path(G, node, bad_addr):
                p = nx.shortest_path(G, node, bad_addr)
                if len(p) - 1 <= 3:
                    shortest_path = p
                    direction_desc = "sent funds toward"
            elif nx.has_path(G, bad_addr, node):
                p = nx.shortest_path(G, bad_addr, node)
                if len(p) - 1 <= 3:
                    shortest_path = p
                    direction_desc = "received funds from"

            if shortest_path:
                hops_away = len(shortest_path) - 1
                pts = 30 if hops_away == 1 else (20 if hops_away == 2 else 15)
                sev = "CRITICAL" if hops_away == 1 else "HIGH"
                edge_txs = []
                for u, v in zip(shortest_path, shortest_path[1:]):
                    edge_txs.extend(G[u][v]["tx_hashes"])
                add_flag(
                    node,
                    "SCAM_EXPOSURE_HOP",
                    f"{hops_away}-Hop Exposure to Flagged Entity",
                    sev,
                    pts,
                    (
                        f"Wallet {direction_desc} flagged entity '{info['entity_name']}' "
                        f"within {hops_away} hop(s)."
                    ),
                    edge_txs,
                )

    # --- ANOMALY INTEGRATION: Isolation Forest Outliers ---
    for addr in sorted(G.nodes):
        anom_txs = [
            t
            for t in (wallet_in_txs[addr] + wallet_out_txs[addr])
            if t.get("is_anomaly")
        ]
        if anom_txs:
            top_anom = max(anom_txs, key=lambda t: t.get("anomaly_score", 0.0))
            add_flag(
                addr,
                "ISOLATION_FOREST_ANOMALY",
                "Statistical Anomaly (Isolation Forest)",
                "MEDIUM",
                15,
                (
                    f"Involved in {len(anom_txs)} statistically anomalous transfer(s). "
                    f"Top signal: {top_anom.get('anomaly_reason', 'outlier behavior')}."
                ),
                [t["tx_hash"] for t in anom_txs],
            )

    # Layout positions for React interactive graph
    positions = _compute_graph_layout(G, seed, hop_distances)

    # Build final wallet records
    wallets: List[Dict[str, Any]] = []
    wallet_scores: Dict[str, int] = {}
    for addr in sorted(G.nodes):
        rules = wallet_rules.get(addr, [])
        raw_score = sum(r["points"] for r in rules)
        score = min(100, raw_score)
        wallet_scores[addr] = score

        is_scam = addr in known_bad_addrs
        if addr == seed:
            role = "seed"
        elif is_scam:
            role = "scam_sink"
        elif any(r["rule_code"] == "FAN_OUT_SPLITTING" for r in rules):
            role = "splitter"
        elif any(r["rule_code"] == "RAPID_PASSTHROUGH" for r in rules):
            role = "passthrough"
        elif any(r["rule_code"] == "CIRCULAR_TRANSFER" for r in rules):
            role = "cycle"
        elif hop_distances.get(addr, 1) == 1 and G.has_edge(addr, seed) and not G.has_edge(seed, addr):
            role = "upstream_source"
        else:
            role = "intermediary"

        known_label = known_bad_map[addr]["entity_name"] if is_scam else None
        display_label = labels.get(addr) or known_label or f"Wallet {addr[:8]}...{addr[-4:]}"
        pos = positions.get(addr, (100.0, 200.0))

        wallets.append(
            {
                "address": addr,
                "label": display_label,
                "role": role,
                "hop_distance": int(hop_distances.get(addr, 0)),
                "risk_score": score,
                "risk_level": risk_level_from_score(score),
                "total_in_eth": round(wallet_in_eth[addr], 4),
                "total_out_eth": round(wallet_out_eth[addr], 4),
                "tx_count": int(wallet_tx_count[addr]),
                "is_known_scam": is_scam,
                "rules": rules,
                "x": pos[0],
                "y": pos[1],
            }
        )

    seed_score = wallet_scores.get(seed, 0)
    max_wallet_score = max(wallet_scores.values()) if wallet_scores else 0
    overall_score = min(100, max(seed_score, round(0.55 * seed_score + 0.45 * max_wallet_score)))

    dataset_sha256 = compute_dataset_sha256(seed, data_source, txs)

    edges = []
    for u, v, data in G.edges(data=True):
        edges.append(
            {
                "source": u,
                "target": v,
                "total_eth": round(float(data["total_eth"]), 4),
                "tx_count": int(data["tx_count"]),
                "tx_hashes": data["tx_hashes"],
                "first_ts": int(data["first_ts"]),
                "last_ts": int(data["last_ts"]),
                "hop_depth": int(data["hop_depth"]),
            }
        )

    fund_trace = trace_multihop_funds(txs, seed, max_hops=max_hops, labels=labels)

    return {
        "case": {
            "id": case_id,
            "title": title,
            "seed_address": seed,
            "data_source": data_source,
            "max_hops": max_hops,
            "overall_risk_score": overall_score,
            "risk_level": risk_level_from_score(overall_score),
            "dataset_sha256": dataset_sha256,
            "status": "OPEN",
            "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        },
        "wallets": sorted(wallets, key=lambda w: (w["risk_score"], w["total_in_eth"]), reverse=True),
        "edges": edges,
        "transactions": txs,
        "flags": sorted(flags, key=lambda f: f["points"], reverse=True),
        "fund_trace": fund_trace,
        "graph_metrics": {
            "node_count": G.number_of_nodes(),
            "edge_count": G.number_of_edges(),
            "total_volume_eth": round(sum(float(t["value_eth"]) for t in txs), 4),
            "anomaly_tx_count": sum(1 for t in txs if t.get("is_anomaly")),
            "cycle_count": len(cycle_nodes_recorded),
        },
    }
