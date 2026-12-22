import re
import time
from typing import Any, Dict, List, Optional, Set, Tuple
import requests

from app.core.config import settings

ETH_ADDRESS_RE = re.compile(r"^0x[a-fA-F0-9]{40}$")

# Clearly labelled synthetic/made-up seed address for offline 2-minute demos
DEMO_SEED_ADDRESS = "0x7a9f000000000000000000000000000000seed00"


def is_valid_eth_address(address: str) -> bool:
    return bool(ETH_ADDRESS_RE.match(address.strip()))


def build_synthetic_demo_dataset(max_hops: int = 4) -> Dict[str, Any]:
    """
    Returns a clearly-labelled MADE-UP / SYNTHETIC investigation dataset
    ("Operation PhishBridge — Synthetic Demo Case") so the full 2-minute
    forensics workflow works reliably even when the Etherscan API is down.
    """
    base_ts = 1765000000  # Dec 2026 synthetic timeline anchor

    # Synthetic wallets (all clearly labelled as made-up demo entities)
    labels = {
        "0x1111000000000000000000000000000000vict01": "[DEMO] Compromised Exchange Hot Wallet (Made-Up)",
        "0x2222000000000000000000000000000000fund02": "[DEMO] Retail User Wallet (Made-Up)",
        DEMO_SEED_ADDRESS: "[DEMO] Suspect Entry Wallet (Seed)",
        "0x3333000000000000000000000000000000muls01": "[DEMO] Mule Splitter Hub (Made-Up)",
        "0x4441000000000000000000000000000000shl1": "[DEMO] Shell Relay #1 (Made-Up)",
        "0x4442000000000000000000000000000000shl2": "[DEMO] Shell Relay #2 (Made-Up)",
        "0x4443000000000000000000000000000000shl3": "[DEMO] Shell Relay #3 (Made-Up)",
        "0x4444000000000000000000000000000000shl4": "[DEMO] Shell Relay #4 (Made-Up)",
        "0x4445000000000000000000000000000000shl5": "[DEMO] Shell Relay #5 (Made-Up)",
        "0x4446000000000000000000000000000000wash06": "[DEMO] Circular Peel Wallet #6 (Made-Up)",
        "0x5551000000000000000000000000000000exit01": "[DEMO] Off-Ramp Broker Wallet (Made-Up)",
        "0xdead000000000000000000000000000000scam01": "[DEMO] PhishVault Drainer Hub (Made-Up Data)",
        "0xdead000000000000000000000000000000mixr02": "[DEMO] ShadowSwap Tumbler Sink (Made-Up Data)",
    }

    raw_txs = [
        # Baseline routine activity around the seed wallet (for Isolation Forest baseline)
        ("0xdemo_tx_0001_routine_gas", 21450001, base_ts - 86400, "0x2222000000000000000000000000000000fund02", DEMO_SEED_ADDRESS, 0.25, 19.4, 1),
        ("0xdemo_tx_0002_routine_fee", 21450120, base_ts - 64800, DEMO_SEED_ADDRESS, "0x5551000000000000000000000000000000exit01", 0.12, 20.1, 1),
        ("0xdemo_tx_0003_routine_topup", 21450340, base_ts - 43200, "0x2222000000000000000000000000000000fund02", DEMO_SEED_ADDRESS, 0.42, 21.0, 1),
        ("0xdemo_tx_0004_routine_pay", 21450610, base_ts - 21600, DEMO_SEED_ADDRESS, "0x4445000000000000000000000000000000shl5", 0.18, 18.7, 1),
        ("0xdemo_tx_0005_routine_small", 21450890, base_ts - 10800, "0x4445000000000000000000000000000000shl5", "0x5551000000000000000000000000000000exit01", 0.15, 22.3, 2),
        ("0xdemo_tx_0006_routine_test", 21451010, base_ts - 3600, "0x2222000000000000000000000000000000fund02", DEMO_SEED_ADDRESS, 0.30, 20.5, 1),

        # Hop 1: Large anomalous inflow from compromised wallet -> Seed
        ("0xdemo_tx_0101_compromise_inflow", 21451400, base_ts, "0x1111000000000000000000000000000000vict01", DEMO_SEED_ADDRESS, 48.50, 148.0, 1),

        # Hop 1 -> Hop 2: Rapid pass-through (6 minutes later, 96.5% of incoming ETH forwarded)
        ("0xdemo_tx_0102_rapid_passthrough", 21451430, base_ts + 360, DEMO_SEED_ADDRESS, "0x3333000000000000000000000000000000muls01", 46.80, 152.5, 1),

        # Hop 2: Fan-out splitting from Mule Splitter -> 5 Shell wallets within 14 minutes
        ("0xdemo_tx_0201_fanout_split_1", 21451455, base_ts + 660, "0x3333000000000000000000000000000000muls01", "0x4441000000000000000000000000000000shl1", 9.30, 88.0, 2),
        ("0xdemo_tx_0202_fanout_split_2", 21451468, base_ts + 810, "0x3333000000000000000000000000000000muls01", "0x4442000000000000000000000000000000shl2", 9.25, 86.5, 2),
        ("0xdemo_tx_0203_fanout_split_3", 21451480, base_ts + 960, "0x3333000000000000000000000000000000muls01", "0x4443000000000000000000000000000000shl3", 9.40, 87.2, 2),
        ("0xdemo_tx_0204_fanout_split_4", 21451492, base_ts + 1110, "0x3333000000000000000000000000000000muls01", "0x4444000000000000000000000000000000shl4", 9.35, 89.1, 2),
        ("0xdemo_tx_0205_fanout_split_5", 21451505, base_ts + 1260, "0x3333000000000000000000000000000000muls01", "0x4445000000000000000000000000000000shl5", 9.20, 85.4, 2),

        # Hop 3: Circular transfer / wash peel loop (shl1 -> shl2 -> wash06 -> shl1) + link back toward seed
        ("0xdemo_tx_0301_cycle_leg_a", 21451540, base_ts + 1680, "0x4441000000000000000000000000000000shl1", "0x4442000000000000000000000000000000shl2", 6.10, 42.0, 3),
        ("0xdemo_tx_0302_cycle_leg_b", 21451565, base_ts + 1980, "0x4442000000000000000000000000000000shl2", "0x4446000000000000000000000000000000wash06", 11.80, 45.0, 3),
        ("0xdemo_tx_0303_cycle_return", 21451590, base_ts + 2280, "0x4446000000000000000000000000000000wash06", "0x4441000000000000000000000000000000shl1", 11.40, 44.0, 3),
        ("0xdemo_tx_0304_peel_to_seed", 21451610, base_ts + 2520, "0x4441000000000000000000000000000000shl1", DEMO_SEED_ADDRESS, 2.40, 29.0, 3),

        # Hop 3: Convergence onto Known Scam Drainer Hub
        ("0xdemo_tx_0305_scam_deposit_a", 21451635, base_ts + 2820, "0x4443000000000000000000000000000000shl3", "0xdead000000000000000000000000000000scam01", 9.10, 62.0, 3),
        ("0xdemo_tx_0306_scam_deposit_b", 21451650, base_ts + 3000, "0x4444000000000000000000000000000000shl4", "0xdead000000000000000000000000000000scam01", 9.05, 61.5, 3),
        ("0xdemo_tx_0307_offramp_slice", 21451675, base_ts + 3300, "0x4445000000000000000000000000000000shl5", "0x5551000000000000000000000000000000exit01", 8.85, 24.5, 3),

        # Hop 4: Final laundering hop from PhishVault Drainer Hub -> ShadowSwap Tumbler Sink
        ("0xdemo_tx_0401_tumbler_exit", 21451720, base_ts + 3840, "0xdead000000000000000000000000000000scam01", "0xdead000000000000000000000000000000mixr02", 18.00, 134.0, 4),
        ("0xdemo_tx_0402_seed_final_peel", 21451755, base_ts + 4260, DEMO_SEED_ADDRESS, "0x4446000000000000000000000000000000wash06", 2.25, 23.8, 2),
    ]

    transactions = []
    for tx_hash, block_no, ts, frm, to, val, gas_gwei, hop in raw_txs:
        if hop <= max_hops:
            transactions.append(
                {
                    "tx_hash": tx_hash,
                    "block_number": block_no,
                    "tx_timestamp": ts,
                    "from_address": frm.lower(),
                    "to_address": to.lower(),
                    "value_eth": round(val, 6),
                    "gas_price_gwei": round(gas_gwei, 2),
                    "hop_depth": hop,
                    "is_error": False,
                }
            )

    return {
        "seed_address": DEMO_SEED_ADDRESS.lower(),
        "data_source": "demo_synthetic",
        "title": "[DEMO / SYNTHETIC DATA] Operation PhishBridge — Multi-Hop Drainer Trail",
        "labels": {k.lower(): v for k, v in labels.items()},
        "transactions": transactions,
    }


def _fetch_address_txs_etherscan(
    address: str, api_key: str, offset: int = 40
) -> List[Dict[str, Any]]:
    params = {
        "chainid": settings.ETHERSCAN_CHAIN_ID,
        "module": "account",
        "action": "txlist",
        "address": address,
        "startblock": 0,
        "endblock": 99999999,
        "page": 1,
        "offset": offset,
        "sort": "desc",
        "apikey": api_key,
    }
    resp = requests.get(settings.ETHERSCAN_BASE_URL, params=params, timeout=15)
    resp.raise_for_status()
    data = resp.json()

    status = str(data.get("status", ""))
    message = str(data.get("message", ""))
    result = data.get("result", [])

    if status == "0":
        if "No transactions found" in message:
            return []
        if isinstance(result, str):
            raise RuntimeError(f"Etherscan API error: {result}")
        raise RuntimeError(f"Etherscan API error: {message}")

    if not isinstance(result, list):
        return []
    return result


def fetch_etherscan_multihop(
    seed_address: str,
    max_hops: int = 3,
    api_key_override: Optional[str] = None,
    max_addresses_per_hop: int = 5,
    tx_limit_per_address: int = 35,
) -> Dict[str, Any]:
    """
    Fetches live Ethereum transaction history via Etherscan API v2 across 1..4 hops.
    Uses breadth-first expansion prioritizing highest-value counterparties at each hop.
    """
    seed = seed_address.strip().lower()
    if not is_valid_eth_address(seed):
        raise ValueError("Invalid Ethereum address. Expected 0x followed by 40 hex characters.")

    api_key = (api_key_override or settings.ETHERSCAN_API_KEY or "").strip()
    if not api_key:
        raise RuntimeError(
            "ETHERSCAN_API_KEY is missing. Provide an Etherscan API key or run in Synthetic Demo Mode."
        )

    visited_addresses: Set[str] = set()
    frontier: List[Tuple[str, int]] = [(seed, 1)]
    seen_tx_hashes: Dict[str, Dict[str, Any]] = {}

    while frontier:
        next_frontier_candidates: Dict[str, float] = {}
        current_batch = frontier[:max_addresses_per_hop]
        frontier = []

        for addr, hop_depth in current_batch:
            if addr in visited_addresses:
                continue
            visited_addresses.add(addr)

            raw_list = _fetch_address_txs_etherscan(addr, api_key, offset=tx_limit_per_address)
            for raw in raw_list:
                tx_hash = str(raw.get("hash", "")).lower()
                frm = str(raw.get("from", "")).lower()
                to = str(raw.get("to", "") or "").lower()
                if not tx_hash or not frm or not to:
                    continue

                wei_val = float(raw.get("value", "0") or 0)
                eth_val = wei_val / 1e18
                gas_wei = float(raw.get("gasPrice", "0") or 0)
                gas_gwei = gas_wei / 1e9
                is_err = str(raw.get("isError", "0")) == "1"

                if tx_hash not in seen_tx_hashes:
                    seen_tx_hashes[tx_hash] = {
                        "tx_hash": tx_hash,
                        "block_number": int(raw.get("blockNumber", 0) or 0),
                        "tx_timestamp": int(raw.get("timeStamp", 0) or 0),
                        "from_address": frm,
                        "to_address": to,
                        "value_eth": round(eth_val, 6),
                        "gas_price_gwei": round(gas_gwei, 2),
                        "hop_depth": hop_depth,
                        "is_error": is_err,
                    }

                if hop_depth < max_hops and eth_val > 0 and not is_err:
                    other = to if frm == addr else frm
                    if other and other not in visited_addresses:
                        next_frontier_candidates[other] = max(
                            next_frontier_candidates.get(other, 0.0), eth_val
                        )

            time.sleep(0.22)  # Stay politely under free-tier 5 req/sec limit

        if next_frontier_candidates:
            top_next = sorted(
                next_frontier_candidates.items(), key=lambda kv: kv[1], reverse=True
            )[:max_addresses_per_hop]
            current_hop = current_batch[0][1] + 1 if current_batch else max_hops + 1
            if current_hop <= max_hops:
                frontier = [(a, current_hop) for a, _ in top_next]

    transactions = sorted(seen_tx_hashes.values(), key=lambda t: t["tx_timestamp"])
    return {
        "seed_address": seed,
        "data_source": "etherscan",
        "title": f"Ethereum Mainnet Investigation — {seed[:10]}...{seed[-6:]}",
        "labels": {seed: "Target Seed Wallet"},
        "transactions": transactions,
    }
