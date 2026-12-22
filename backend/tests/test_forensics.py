import hashlib
import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from fastapi import HTTPException

from app.api.routes import (
    analyze_wallet,
    create_note,
    export_case_json,
    export_case_pdf,
    health_check,
    trace_case_funds,
    update_flag,
)
from app.models.schemas import (
    AnalyzeRequest,
    CaseNoteRequest,
    FlagDispositionRequest,
    TraceFundsRequest,
)


def test_health_and_demo_case_analysis():
    health = health_check()
    assert health["status"] == "ok"

    data = analyze_wallet(AnalyzeRequest(address="demo", mode="demo_synthetic", max_hops=4))

    # Verify all 4 core forensic warning rules + IsolationForest triggered
    rule_codes = {f["rule_code"] for f in data["flags"]}
    assert "RAPID_PASSTHROUGH" in rule_codes
    assert "FAN_OUT_SPLITTING" in rule_codes
    assert "CIRCULAR_TRANSFER" in rule_codes
    assert "SCAM_LINK_DIRECT" in rule_codes or "SCAM_EXPOSURE_HOP" in rule_codes
    assert "ISOLATION_FOREST_ANOMALY" in rule_codes

    # Verify multi-hop fund tracing (3-4 hops)
    trace = data["fund_trace"]
    assert trace["path_count"] >= 1
    assert any(p["hops"] >= 3 for p in trace["paths"])

    # Verify Isolation Forest flagged outliers
    assert data["graph_metrics"]["anomaly_tx_count"] >= 1

    # Verify AI summary cites real tx hashes from the dataset
    valid_hashes = {t["tx_hash"] for t in data["transactions"]}
    summary = data["case"]["ai_summary"]
    assert "[tx:" in summary
    assert any(h in summary for h in valid_hashes)

    # Verify dataset SHA-256 is 64-char hex
    sha = data["case"]["dataset_sha256"]
    assert len(sha) == 64


def test_case_management_and_exports():
    bundle = analyze_wallet(AnalyzeRequest(address="demo", mode="demo_synthetic", max_hops=4))
    case_id = bundle["case"]["id"]
    flag_id = bundle["flags"][0]["id"]

    # Mark flag as confirmed
    upd = update_flag(
        case_id=case_id,
        flag_id=flag_id,
        req=FlagDispositionRequest(disposition="confirmed", actor="Tester"),
    )
    assert upd["disposition"] == "confirmed"

    # Add investigator note
    note = create_note(
        case_id=case_id,
        req=CaseNoteRequest(note_text="Verified rapid pass-through hop timing.", author="Tester"),
    )
    assert note["author"] == "Tester"

    # Custom 4-hop fund trace
    tr = trace_case_funds(
        case_id=case_id,
        req=TraceFundsRequest(max_hops=4, min_eth=1.0),
    )
    assert tr["path_count"] >= 1

    # JSON export + SHA-256 integrity verification
    json_resp = export_case_json(case_id=case_id, actor="Tester")
    expected_sha = hashlib.sha256(json_resp.body).hexdigest()
    assert json_resp.headers["X-Report-SHA256"] == expected_sha
    parsed = json.loads(json_resp.body.decode("utf-8"))
    assert parsed["report_metadata"]["dataset_sha256"] == bundle["case"]["dataset_sha256"]

    # PDF export + SHA-256 integrity verification
    pdf_resp = export_case_pdf(case_id=case_id, actor="Tester")
    assert pdf_resp.body.startswith(b"%PDF")
    assert pdf_resp.headers["X-Report-SHA256"] == hashlib.sha256(pdf_resp.body).hexdigest()


def test_invalid_address_rejected():
    try:
        analyze_wallet(AnalyzeRequest(address="not-an-eth-address", mode="etherscan", max_hops=2))
        raise AssertionError("Expected HTTPException 400 for invalid address")
    except HTTPException as exc:
        assert exc.status_code == 400


if __name__ == "__main__":
    test_health_and_demo_case_analysis()
    test_case_management_and_exports()
    test_invalid_address_rejected()
    print("ALL_BACKEND_TESTS_PASSED")
