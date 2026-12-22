import hashlib
import io
import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Tuple

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import networkx as nx
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    Image,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)


def _fmt_ts(ts: int) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def render_graph_png(bundle: Dict[str, Any]) -> bytes:
    """Renders the NetworkX money-trail graph into a crisp PNG image for PDF embedding."""
    wallets = {w["address"]: w for w in bundle["wallets"]}
    txs = bundle["transactions"]
    seed = bundle["case"]["seed_address"]

    G = nx.DiGraph()
    for addr in wallets:
        G.add_node(addr)
    for tx in txs:
        u, v = tx["from_address"], tx["to_address"]
        if G.has_edge(u, v):
            G[u][v]["weight"] += float(tx["value_eth"])
        else:
            G.add_edge(u, v, weight=float(tx["value_eth"]))

    fig, ax = plt.subplots(figsize=(9.5, 4.8), dpi=160)
    fig.patch.set_facecolor("#0f172a")
    ax.set_facecolor("#0f172a")

    if len(G.nodes) > 0:
        # Use stored coordinates if present, else spring layout
        has_coords = all("x" in wallets[n] and "y" in wallets[n] for n in G.nodes if n in wallets)
        if has_coords:
            pos = {n: (wallets[n]["x"], -wallets[n]["y"]) for n in G.nodes}
        else:
            pos = nx.spring_layout(G, seed=42, k=1.4)

        node_colors = []
        for n in G.nodes:
            w = wallets.get(n, {})
            if n == seed:
                node_colors.append("#38bdf8")  # Cyan seed
            elif w.get("is_known_scam"):
                node_colors.append("#ef4444")  # Red scam sink
            elif w.get("risk_score", 0) >= 50:
                node_colors.append("#f59e0b")  # Amber high risk
            elif w.get("risk_score", 0) >= 25:
                node_colors.append("#eab308")
            else:
                node_colors.append("#64748b")

        nx.draw_networkx_edges(
            G,
            pos,
            ax=ax,
            edge_color="#94a3b8",
            arrows=True,
            arrowsize=13,
            width=1.4,
            alpha=0.75,
            connectionstyle="arc3,rad=0.08",
        )
        nx.draw_networkx_nodes(
            G,
            pos,
            ax=ax,
            node_color=node_colors,
            node_size=520,
            edgecolors="#f8fafc",
            linewidths=1.2,
        )

        node_labels = {
            n: (f"{n[:6]}..{n[-4:]}\n({wallets[n]['risk_score']})" if n in wallets else n[:8])
            for n in G.nodes
        }
        nx.draw_networkx_labels(
            G,
            pos,
            labels=node_labels,
            ax=ax,
            font_size=7,
            font_color="#f8fafc",
            font_weight="bold",
        )

        edge_labels = {
            (u, v): f"{d['weight']:.2f} ETH" for u, v, d in G.edges(data=True) if d["weight"] > 0
        }
        nx.draw_networkx_edge_labels(
            G,
            pos,
            edge_labels=edge_labels,
            ax=ax,
            font_size=6.5,
            font_color="#cbd5e1",
            bbox=dict(boxstyle="round,pad=0.15", fc="#1e293b", ec="none", alpha=0.8),
        )

    ax.set_title(
        f"Money Trail Graph — {bundle['case']['id']} ({len(G.nodes)} Wallets, {len(G.edges)} Flows)",
        color="#f8fafc",
        fontsize=10,
        pad=10,
    )
    ax.axis("off")
    plt.tight_layout()

    buf = io.BytesIO()
    fig.savefig(buf, format="png", facecolor=fig.get_facecolor())
    plt.close(fig)
    buf.seek(0)
    return buf.read()


def export_json_report(bundle: Dict[str, Any]) -> Tuple[bytes, str]:
    exported_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    report_obj = {
        "report_metadata": {
            "tool": "ChainTrace Crypto Transaction Forensics Tool",
            "exported_at_utc": exported_at,
            "case_id": bundle["case"]["id"],
            "data_source": bundle["case"]["data_source"],
            "dataset_sha256": bundle["case"]["dataset_sha256"],
            "investigative_disclaimer": (
                "Automated flags and risk scores highlight patterns worth investigating; "
                "they do not constitute proof of fraud."
            ),
        },
        "case": bundle["case"],
        "ai_case_summary": bundle["case"].get("ai_summary", ""),
        "wallets": bundle["wallets"],
        "flags": bundle["flags"],
        "transactions": bundle["transactions"],
        "notes": bundle.get("notes", []),
        "audit_logs": bundle.get("audit_logs", []),
    }
    raw = json.dumps(report_obj, indent=2, sort_keys=False).encode("utf-8")
    report_sha256 = hashlib.sha256(raw).hexdigest()
    return raw, report_sha256


def export_pdf_report(bundle: Dict[str, Any]) -> Tuple[bytes, str]:
    """
    Generates a comprehensive forensic PDF report containing:
    - Evidence integrity SHA-256 & synthetic/live banner
    - AI Case Summary with transaction ID citations
    - Embedded Money Trail Graph PNG
    - Explainable Risk Score & Warning Signs table
    - Chronological Transfer Timeline
    - Investigator Notes, Audit Log & Methodology Limitations
    """
    case = bundle["case"]
    wallets = bundle["wallets"]
    flags = bundle["flags"]
    txs = sorted(bundle["transactions"], key=lambda t: t["tx_timestamp"])
    notes = bundle.get("notes", [])
    audit_logs = bundle.get("audit_logs", [])
    exported_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=letter,
        leftMargin=0.55 * inch,
        rightMargin=0.55 * inch,
        topMargin=0.55 * inch,
        bottomMargin=0.55 * inch,
        title=f"ChainTrace Forensic Report - {case['id']}",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "ReportTitle",
        parent=styles["Heading1"],
        fontSize=16,
        textColor=colors.HexColor("#0f172a"),
        spaceAfter=6,
    )
    h2_style = ParagraphStyle(
        "SectionH2",
        parent=styles["Heading2"],
        fontSize=11.5,
        textColor=colors.HexColor("#1e3a8a"),
        spaceBefore=10,
        spaceAfter=4,
    )
    body_style = ParagraphStyle(
        "BodySmall",
        parent=styles["Normal"],
        fontSize=8.5,
        leading=12,
        textColor=colors.HexColor("#1e293b"),
    )
    mono_style = ParagraphStyle(
        "MonoSmall",
        parent=styles["Normal"],
        fontName="Courier",
        fontSize=7.5,
        leading=10,
        textColor=colors.HexColor("#334155"),
    )

    story: List[Any] = []
    story.append(Paragraph("ChainTrace — Crypto Transaction Forensics Report", title_style))

    if case["data_source"] == "demo_synthetic":
        banner = Table(
            [[Paragraph("<b>DEMO NOTICE:</b> Generated from clearly labelled SYNTHETIC / MADE-UP demonstration data.", body_style)]],
            colWidths=[7.3 * inch],
        )
        banner.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#fef3c7")),
                    ("BOX", (0, 0), (-1, -1), 0.75, colors.HexColor("#d97706")),
                    ("PADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
        story.append(banner)
        story.append(Spacer(1, 8))

    # Case & Evidence Integrity Table
    meta_rows = [
        ["Case ID", case["id"], "Exported At", exported_at],
        ["Seed Wallet", case["seed_address"], "Max Hops", str(case["max_hops"])],
        ["Overall Risk", f"{case['overall_risk_score']}/100 ({case['risk_level']})", "Data Source", case["data_source"]],
        ["Dataset SHA-256", case["dataset_sha256"], "Transactions", str(len(txs))],
    ]
    meta_table = Table(meta_rows, colWidths=[1.15 * inch, 3.35 * inch, 1.05 * inch, 1.75 * inch])
    meta_table.setStyle(
        TableStyle(
            [
                ("FONTNAME", (0, 0), (-1, -1), "Helvetica"),
                ("FONTSIZE", (0, 0), (-1, -1), 7.5),
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f1f5f9")),
                ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#f1f5f9")),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                ("PADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    story.append(meta_table)
    story.append(Spacer(1, 8))

    # AI Case Summary
    story.append(Paragraph("1. Executive & AI Case Summary (Citation-Grounded)", h2_style))
    summary_text = case.get("ai_summary") or "No AI summary generated yet."
    for para in summary_text.split("\n"):
        if para.strip():
            story.append(Paragraph(para.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"), body_style))
            story.append(Spacer(1, 3))

    # Money Trail Graph Image
    story.append(Paragraph("2. Money Trail Graph Visualization", h2_style))
    png_bytes = render_graph_png(bundle)
    img = Image(io.BytesIO(png_bytes), width=7.2 * inch, height=3.6 * inch)
    story.append(img)
    story.append(Spacer(1, 6))

    # Flagged Warning Signs & Explainable Risk Breakdown
    story.append(Paragraph("3. Explainable Risk Flags & Warning Signs", h2_style))
    if flags:
        flag_rows = [["Rule / Warning Sign", "Wallet", "Pts", "Status", "Evidence Tx IDs"]]
        for fl in flags[:20]:
            cites = ", ".join(h[:14] + "..." for h in fl.get("evidence_tx_hashes", [])[:3])
            flag_rows.append(
                [
                    Paragraph(f"<b>{fl['title']}</b><br/>{fl['description'][:110]}", body_style),
                    Paragraph(f"{fl['wallet_address'][:12]}...{fl['wallet_address'][-4:]}", mono_style),
                    f"+{fl['points']}",
                    fl.get("disposition", "worth_investigating").replace("_", " "),
                    Paragraph(cites or "-", mono_style),
                ]
            )
        flag_table = Table(flag_rows, colWidths=[2.75 * inch, 1.3 * inch, 0.45 * inch, 1.05 * inch, 1.75 * inch])
        flag_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 7.5),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                    ("PADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.append(flag_table)
    else:
        story.append(Paragraph("No warning signs triggered under active thresholds.", body_style))

    # Chronological Transfer Timeline
    story.append(Paragraph("4. Transaction Timeline & Anomaly Log", h2_style))
    tx_rows = [["Timestamp (UTC)", "From -> To", "ETH", "Anomaly", "Tx Hash"]]
    for tx in txs[:30]:
        route = f"{tx['from_address'][:8]}.. -> {tx['to_address'][:8]}.."
        anom = "OUTLIER" if tx.get("is_anomaly") else "Normal"
        tx_rows.append(
            [
                _fmt_ts(tx["tx_timestamp"]),
                Paragraph(route, mono_style),
                f"{tx['value_eth']:.3f}",
                anom,
                Paragraph(tx["tx_hash"][:22] + "...", mono_style),
            ]
        )
    tx_table = Table(tx_rows, colWidths=[1.45 * inch, 2.0 * inch, 0.7 * inch, 0.75 * inch, 2.4 * inch])
    tx_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 7.2),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                ("PADDING", (0, 0), (-1, -1), 3.5),
            ]
        )
    )
    story.append(tx_table)

    # Investigator Notes & Audit Trail
    story.append(Paragraph("5. Investigator Notes & Audit Log", h2_style))
    if notes:
        for n in notes[:10]:
            story.append(Paragraph(f"• <b>{n['author']}</b> ({n['created_at']}): {n['note_text']}", body_style))
    else:
        story.append(Paragraph("No investigator notes recorded.", body_style))

    story.append(Spacer(1, 4))
    for log in audit_logs[:10]:
        sha_part = f" [SHA-256: {log['artifact_sha256'][:16]}...]" if log.get("artifact_sha256") else ""
        story.append(
            Paragraph(
                f"• [{log['created_at']}] <b>{log['action']}</b> by {log['actor']}: {log['details']}{sha_part}",
                mono_style,
            )
        )

    # Methodology & Limitations
    story.append(Paragraph("6. Scope, Methodology & Forensic Limitations", h2_style))
    story.append(
        Paragraph(
            "1) Indicators Not Proof: Rule flags (rapid pass-through, fan-out splitting, circular transfers, "
            "scam exposure) and Isolation Forest anomaly detections signify investigative leads ('worth investigating'), "
            "not definitive proof of fraud or intent. Exchange hot wallets, automated market makers, and payroll "
            "contracts can mimic splitting or pass-through behavior.<br/>"
            "2) Scope Limits: Analysis covers standard ETH value transfers fetched within the configured hop depth "
            "(1–4 hops). Cross-chain bridges, off-chain order books, and ERC-20 token internal swaps require "
            "supplementary protocol decoding.<br/>"
            "3) Evidence Integrity: The Dataset SHA-256 digest above cryptographically binds the collected transaction "
            "set so investigators can verify report data has not been altered post-collection.",
            body_style,
        )
    )

    doc.build(story)
    pdf_bytes = buf.getvalue()
    report_sha256 = hashlib.sha256(pdf_bytes).hexdigest()
    return pdf_bytes, report_sha256
