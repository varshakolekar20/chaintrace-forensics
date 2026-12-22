from datetime import datetime, timezone
from typing import Any, Dict

from fastapi import APIRouter, HTTPException, Response

from app.core.config import settings
from app.db.database import db
from app.models.schemas import (
    AISummaryRequest,
    AnalyzeRequest,
    CaseNoteRequest,
    FlagDispositionRequest,
    TraceFundsRequest,
)
from app.services.ai_summary import generate_ai_case_summary
from app.services.etherscan import (
    build_synthetic_demo_dataset,
    fetch_etherscan_multihop,
)
from app.services.forensics_engine import (
    analyze_forensics,
    trace_multihop_funds,
)
from app.services.report_exporter import export_json_report, export_pdf_report

router = APIRouter(prefix="/api", tags=["forensics"])


def _enrich_bundle_for_ui(bundle: Dict[str, Any]) -> Dict[str, Any]:
    """
    Rebuilds graph edges, node coordinates, and default 3-4 hop fund trace
    from stored transactions & wallets so saved cases reload with full visuals.
    """
    known_bad = db.get_known_bad_map()
    labels = {w["address"]: w["label"] for w in bundle["wallets"] if w.get("label")}
    rebuilt = analyze_forensics(
        case_id=bundle["case"]["id"],
        seed_address=bundle["case"]["seed_address"],
        data_source=bundle["case"]["data_source"],
        title=bundle["case"]["title"],
        transactions=bundle["transactions"],
        known_bad_map=known_bad,
        labels=labels,
        max_hops=bundle["case"]["max_hops"],
    )
    # Preserve persisted dispositions, notes, audit logs, and AI summary
    return {
        "case": bundle["case"],
        "wallets": [
            {
                **w,
                "x": next((rw["x"] for rw in rebuilt["wallets"] if rw["address"] == w["address"]), 120.0),
                "y": next((rw["y"] for rw in rebuilt["wallets"] if rw["address"] == w["address"]), 200.0),
            }
            for w in bundle["wallets"]
        ],
        "edges": rebuilt["edges"],
        "transactions": bundle["transactions"],
        "flags": bundle["flags"],
        "fund_trace": rebuilt["fund_trace"],
        "graph_metrics": rebuilt["graph_metrics"],
        "notes": bundle.get("notes", []),
        "audit_logs": bundle.get("audit_logs", []),
    }


def run_demo_seed_if_empty() -> None:
    if db.list_cases():
        return
    raw = build_synthetic_demo_dataset(max_hops=4)
    known_bad = db.get_known_bad_map()
    analysis = analyze_forensics(
        case_id="case_demo_phishbridge",
        seed_address=raw["seed_address"],
        data_source=raw["data_source"],
        title=raw["title"],
        transactions=raw["transactions"],
        known_bad_map=known_bad,
        labels=raw["labels"],
        max_hops=4,
    )
    analysis["case"]["ai_summary"] = generate_ai_case_summary(analysis)
    db.save_investigation(analysis)


@router.get("/health")
def health_check():
    return {
        "status": "ok",
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "database_backend": "mysql" if db.is_mysql else "sqlite",
        "etherscan_key_configured": bool(settings.ETHERSCAN_API_KEY),
    }


@router.post("/analyze")
def analyze_wallet(req: AnalyzeRequest):
    try:
        if req.mode == "demo_synthetic" or req.address.strip().lower() == "demo":
            raw = build_synthetic_demo_dataset(max_hops=req.max_hops)
            case_id = "case_demo_phishbridge"
        else:
            raw = fetch_etherscan_multihop(
                seed_address=req.address,
                max_hops=req.max_hops,
                api_key_override=req.api_key,
            )
            ts_tag = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
            case_id = f"case_{raw['seed_address'][2:10]}_{ts_tag}"
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Failed to fetch blockchain data: {exc}")

    title = req.title.strip() if req.title else raw["title"]
    known_bad = db.get_known_bad_map()
    analysis = analyze_forensics(
        case_id=case_id,
        seed_address=raw["seed_address"],
        data_source=raw["data_source"],
        title=title,
        transactions=raw["transactions"],
        known_bad_map=known_bad,
        labels=raw.get("labels"),
        max_hops=req.max_hops,
    )
    analysis["case"]["ai_summary"] = generate_ai_case_summary(analysis)
    db.save_investigation(analysis)

    saved = db.get_case_bundle(case_id)
    if not saved:
        raise HTTPException(status_code=500, detail="Failed to persist investigation case.")
    return _enrich_bundle_for_ui(saved)


@router.get("/cases")
def list_cases():
    return {"cases": db.list_cases()}


@router.get("/cases/{case_id}")
def get_case(case_id: str):
    bundle = db.get_case_bundle(case_id)
    if not bundle:
        raise HTTPException(status_code=404, detail=f"Case '{case_id}' not found.")
    return _enrich_bundle_for_ui(bundle)


@router.post("/cases/{case_id}/trace")
def trace_case_funds(case_id: str, req: TraceFundsRequest):
    bundle = db.get_case_bundle(case_id)
    if not bundle:
        raise HTTPException(status_code=404, detail=f"Case '{case_id}' not found.")
    source = (req.source_address or bundle["case"]["seed_address"]).strip().lower()
    labels = {w["address"]: w["label"] for w in bundle["wallets"] if w.get("label")}
    trace = trace_multihop_funds(
        transactions=bundle["transactions"],
        source_address=source,
        max_hops=req.max_hops,
        min_eth=req.min_eth,
        labels=labels,
    )
    return trace


@router.patch("/cases/{case_id}/flags/{flag_id}")
def update_flag(case_id: str, flag_id: str, req: FlagDispositionRequest):
    updated = db.update_flag_disposition(
        case_id=case_id,
        flag_id=flag_id,
        disposition=req.disposition,
        actor=req.actor,
    )
    if not updated:
        raise HTTPException(status_code=404, detail="Flag not found for this case.")
    return updated


@router.post("/cases/{case_id}/notes")
def create_note(case_id: str, req: CaseNoteRequest):
    note = db.add_case_note(case_id=case_id, note_text=req.note_text, author=req.author)
    if not note:
        raise HTTPException(status_code=404, detail=f"Case '{case_id}' not found.")
    return note


@router.post("/cases/{case_id}/ai-summary")
def regenerate_ai_summary(case_id: str, req: AISummaryRequest):
    bundle = db.get_case_bundle(case_id)
    if not bundle:
        raise HTTPException(status_code=404, detail=f"Case '{case_id}' not found.")
    summary = generate_ai_case_summary(bundle)
    db.update_ai_summary(case_id=case_id, summary=summary, actor=req.actor)
    return {"case_id": case_id, "ai_summary": summary}


@router.get("/cases/{case_id}/export/json")
def export_case_json(case_id: str, actor: str = "Lead Investigator"):
    bundle = db.get_case_bundle(case_id)
    if not bundle:
        raise HTTPException(status_code=404, detail=f"Case '{case_id}' not found.")
    enriched = _enrich_bundle_for_ui(bundle)
    raw_bytes, report_sha256 = export_json_report(enriched)
    db.log_audit_event(
        case_id=case_id,
        actor=actor,
        action="JSON_REPORT_EXPORTED",
        details=f"Exported JSON forensic evidence package ({len(raw_bytes)} bytes).",
        artifact_sha256=report_sha256,
    )
    return Response(
        content=raw_bytes,
        media_type="application/json",
        headers={
            "Content-Disposition": f'attachment; filename="{case_id}_forensic_report.json"',
            "X-Report-SHA256": report_sha256,
            "X-Dataset-SHA256": bundle["case"]["dataset_sha256"],
        },
    )


@router.get("/cases/{case_id}/export/pdf")
def export_case_pdf(case_id: str, actor: str = "Lead Investigator"):
    bundle = db.get_case_bundle(case_id)
    if not bundle:
        raise HTTPException(status_code=404, detail=f"Case '{case_id}' not found.")
    enriched = _enrich_bundle_for_ui(bundle)
    pdf_bytes, report_sha256 = export_pdf_report(enriched)
    db.log_audit_event(
        case_id=case_id,
        actor=actor,
        action="PDF_REPORT_EXPORTED",
        details=f"Exported PDF investigation report ({len(pdf_bytes)} bytes).",
        artifact_sha256=report_sha256,
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{case_id}_forensic_report.pdf"',
            "X-Report-SHA256": report_sha256,
            "X-Dataset-SHA256": bundle["case"]["dataset_sha256"],
        },
    )
