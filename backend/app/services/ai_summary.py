import json
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Set

import requests

from app.core.config import settings


def _fmt_ts(ts: int) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def _build_grounded_deterministic_summary(bundle: Dict[str, Any]) -> str:
    """
    Produces a plain-English forensic brief grounded strictly in verified
    case facts, with every claim explicitly citing [tx: <tx_hash>].
    """
    case = bundle["case"]
    wallets = bundle["wallets"]
    txs = sorted(bundle["transactions"], key=lambda t: t["tx_timestamp"])
    flags = bundle["flags"]

    seed = case["seed_address"]
    seed_wallet = next((w for w in wallets if w["address"] == seed), None)
    total_eth = sum(float(t["value_eth"]) for t in txs)
    anom_txs = [t for t in txs if t.get("is_anomaly")]

    lines: List[str] = []

    if case["data_source"] == "demo_synthetic":
        lines.append(
            "DATA NOTICE: This brief summarizes a clearly labelled SYNTHETIC DEMO dataset "
            "designed to demonstrate end-to-end forensic tracing offline."
        )
        lines.append("")

    # 1. Executive Overview
    seed_score = seed_wallet["risk_score"] if seed_wallet else case["overall_risk_score"]
    lines.append(
        f"EXECUTIVE BRIEF: Investigation {case['id']} examined {len(txs)} transactions across "
        f"{len(wallets)} wallets (total observed volume: {total_eth:.2f} ETH) centered on seed wallet "
        f"{seed} (wallet risk score: {seed_score}/100; overall case risk: {case['overall_risk_score']}/100, "
        f"{case['risk_level']})."
    )

    # 2. Initial Inflow & Pass-Through
    largest_in = max(
        (t for t in txs if t["to_address"] == seed),
        key=lambda t: t["value_eth"],
        default=None,
    )
    if largest_in:
        lines.append(
            f"1. Primary Inflow & Rapid Movement: At {_fmt_ts(largest_in['tx_timestamp'])}, the seed wallet "
            f"received {largest_in['value_eth']:.2f} ETH from {largest_in['from_address']} "
            f"[tx: {largest_in['tx_hash']}]."
        )

    # 3. Rule-by-rule cited findings
    for fl in flags[:8]:
        cites = " ".join(f"[tx: {h}]" for h in fl.get("evidence_tx_hashes", [])[:4])
        status_tag = fl.get("disposition", "worth_investigating").replace("_", " ").upper()
        lines.append(
            f"- [{fl['severity']} | +{fl['points']} pts | {status_tag}] {fl['title']} on "
            f"{fl['wallet_address']}: {fl['description']} Supporting evidence: {cites}"
        )

    # 4. Statistical Outliers
    if anom_txs:
        top_anom = max(anom_txs, key=lambda t: t.get("anomaly_score", 0.0))
        lines.append(
            f"2. Statistical Outliers (Isolation Forest): {len(anom_txs)} transfer(s) deviated "
            f"significantly in amount, gas urgency, or timing—most notably a {top_anom['value_eth']:.2f} ETH "
            f"transfer at {_fmt_ts(top_anom['tx_timestamp'])} ({top_anom.get('anomaly_reason', 'outlier')}) "
            f"[tx: {top_anom['tx_hash']}]."
        )

    # 5. Investigative Disclaimer
    lines.append("")
    lines.append(
        "INVESTIGATIVE STANDARD: Triggered flags and anomaly scores highlight patterns worth investigating; "
        "they do not constitute proof of fraud or unlawful conduct without corroborating off-chain attribution."
    )
    return "\n".join(lines)


def _validate_citations(text: str, valid_hashes: Set[str]) -> bool:
    cited = re.findall(r"\[tx:\s*(0x[a-zA-Z0-9_]+)\]", text)
    if not cited:
        return False
    return all(h.lower() in valid_hashes for h in cited)


def generate_ai_case_summary(bundle: Dict[str, Any]) -> str:
    """
    Uses Gemini or OpenAI if an API key is configured in .env, enforcing strict
    transaction ID citation verification. Falls back cleanly to the deterministic
    citation-grounded forensic brief generator when offline or unconfigured.
    """
    txs = bundle["transactions"]
    valid_hashes = {t["tx_hash"].lower() for t in txs}

    compact_facts = {
        "case_id": bundle["case"]["id"],
        "data_source": bundle["case"]["data_source"],
        "seed_address": bundle["case"]["seed_address"],
        "overall_risk_score": bundle["case"]["overall_risk_score"],
        "risk_level": bundle["case"]["risk_level"],
        "flags": [
            {
                "wallet": f["wallet_address"],
                "rule": f["title"],
                "points": f["points"],
                "severity": f["severity"],
                "description": f["description"],
                "tx_hashes": f["evidence_tx_hashes"][:5],
            }
            for f in bundle["flags"][:10]
        ],
        "anomalies": [
            {
                "tx_hash": t["tx_hash"],
                "value_eth": t["value_eth"],
                "reason": t.get("anomaly_reason"),
            }
            for t in txs
            if t.get("is_anomaly")
        ][:6],
    }

    prompt = (
        "You are a senior blockchain forensic investigator. Write a concise, plain-English "
        "case summary based ONLY on the JSON facts below. Every factual claim MUST include "
        "at least one exact transaction citation formatted strictly as [tx: <tx_hash>]. "
        "Do NOT invent any transaction hash or address. Explicitly state that flags mean "
        "'worth investigating', not proof of fraud.\n\n"
        f"FACTS:\n{json.dumps(compact_facts, indent=2)}"
    )

    if settings.GEMINI_API_KEY:
        try:
            url = (
                "https://generativelanguage.googleapis.com/v1beta/models/"
                f"gemini-2.0-flash:generateContent?key={settings.GEMINI_API_KEY}"
            )
            resp = requests.post(
                url,
                json={"contents": [{"parts": [{"text": prompt}]}]},
                timeout=15,
            )
            if resp.ok:
                candidate = (
                    resp.json()
                    .get("candidates", [{}])[0]
                    .get("content", {})
                    .get("parts", [{}])[0]
                    .get("text", "")
                    .strip()
                )
                if candidate and _validate_citations(candidate, valid_hashes):
                    return candidate
        except Exception:
            pass

    if settings.OPENAI_API_KEY:
        try:
            resp = requests.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {settings.OPENAI_API_KEY}"},
                json={
                    "model": "gpt-4o-mini",
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.2,
                },
                timeout=15,
            )
            if resp.ok:
                candidate = (
                    resp.json()
                    .get("choices", [{}])[0]
                    .get("message", {})
                    .get("content", "")
                    .strip()
                )
                if candidate and _validate_citations(candidate, valid_hashes):
                    return candidate
        except Exception:
            pass

    return _build_grounded_deterministic_summary(bundle)
