# ChainTrace — Crypto Transaction Forensics Tool

ChainTrace is a full-stack blockchain forensics workbench that traces suspicious Ethereum fund flows across multiple hops, flags high-risk behavioral patterns with explainable scores, detects statistical outliers with Isolation Forest, and exports SHA-256-verified PDF and JSON evidence packages.

> **Investigative Standard:** Every automated warning sign and anomaly score means **"worth investigating"** — not proof of fraud.

---

## Key Capabilities

1. **Multi-Hop Ingestion (`Etherscan API v2` + Offline Synthetic Demo)**
   - Fetches live Ethereum Mainnet transaction histories via Etherscan (`1–4` hops, prioritizing highest-value counterparties).
   - Ships with a clearly labelled **Synthetic Demo Case (`Operation PhishBridge`)** so you can deliver a complete 2-minute walkthrough even without internet or an API key.
2. **Interactive Money Trail Graph & 1–4 Hop Fund Tracer (`NetworkX` + `React`)**
   - Directed transaction graph with hop-based layout, pan/zoom, edge ETH volumes, and node risk badges.
   - Chronological 1–4 hop fund tracer that highlights multi-hop paths from any selected wallet.
3. **Explainable Risk Scoring (4 Core Rules + ML)**
   - **Rapid Pass-Through:** Large incoming funds forwarded within minutes (`>= 75%` within `30m`).
   - **Fan-Out Splitting:** One wallet structuring funds across `4+` distinct recipients within `60m`.
   - **Circular Transfers:** Directed transfer loops detected via `networkx.simple_cycles`.
   - **Known Threat Exposure:** Direct and 1–3 hop links to publicly documented exploit/sanctioned/scam addresses.
   - **Isolation Forest Anomaly Detection (`scikit-learn`):** Flags statistical outliers in value, gas urgency, and burst timing.
4. **AI Case Summary (Citation-Grounded)**
   - Generates a plain-English forensic brief where every factual claim links directly to an exact `[tx: 0x...]` transaction ID (uses Gemini or OpenAI when configured, or a verified deterministic brief generator offline).
5. **Case Management, Evidence Integrity & Exports**
   - Mark flags as `Worth Investigating`, `Confirmed`, or `False Alarm`; record investigator notes; track every action in a timestamped audit log.
   - Computes a canonical **Dataset SHA-256** digest and signs every exported **PDF** (with embedded graph image, timeline, findings, and limitations) and **JSON** evidence package with an `X-Report-SHA256` header.

---

## Tech Stack

- **Backend:** Python, FastAPI, NetworkX, scikit-learn (Isolation Forest), ReportLab, Matplotlib
- **Database:** MySQL 8.4 (`backend/app/db/schema.sql` + `PyMySQL`) with zero-config SQLite fallback (`forensics.db`)
- **Frontend:** React 18, Vite, Lucide Icons, native HTML `<dialog>` & accessible CSS

---

## Quick Start (Zero-Config Local Demo)

### 1. Start the FastAPI Backend
Run from any directory:
```powershell
python crypto-forensics\backend\run_server.py
```
Or from inside `crypto-forensics\backend`:
```powershell
cd crypto-forensics\backend
pip install -r requirements.txt
python -m uvicorn app.main:app --app-dir . --reload --port 8000
```

Or double-click `crypto-forensics\start_chaintrace.bat` on Windows to launch both backend and frontend together.

### 2. Start the React Frontend
```powershell
cd crypto-forensics\frontend
npm install
npm run dev
```
Open `http://localhost:5173`. The Synthetic Demo Case loads automatically on startup.

---

## Optional: Connect MySQL & Live Etherscan API

1. Start MySQL using Docker Compose (auto-applies `backend/app/db/schema.sql`):
   ```powershell
   cd crypto-forensics
   docker compose up -d
   ```
2. Copy `backend/.env.example` to `backend/.env` and set:
   ```env
   DATABASE_URL=mysql+pymysql://forensics:forensics_pass@localhost:3306/crypto_forensics
   ETHERSCAN_API_KEY=your_etherscan_api_key
   GEMINI_API_KEY=optional_gemini_key
   ```

---

## 2-Minute Interview Demo Flow

1. **Seed & Graph:** Point to the clearly labelled **Synthetic Demo Case** banner, inspect the seed wallet (`0x7a9f...seed00`), and click **Trace 4 Hops** to highlight the downstream laundering path into the scam drainer sink.
2. **Explainable Risk Score:** Click the Mule Splitter or Seed node to show the exact rules (`+30`, `+25`, `+45` pts) and clickable transaction IDs behind the score—emphasizing that flags mean *"worth investigating, not proof of fraud."*
3. **Timeline & Isolation Forest:** Switch to **Timeline Replay**, scrub or press **Play Money Trail**, and point out the Isolation Forest outlier spike.
4. **Triage & AI Brief:** In **Explainable Flags & Triage**, mark a flag as `Confirmed`, switch to **AI Brief & Audit Log**, click any `[tx: ...]` citation chip, and click **PDF Report** to show the downloaded report and its SHA-256 digest.
