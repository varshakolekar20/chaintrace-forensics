import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

from app.core.config import settings


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class DatabaseManager:
    """
    Unified persistence layer supporting MySQL (via PyMySQL when DATABASE_URL=mysql+pymysql://...)
    and zero-configuration SQLite fallback for local development and offline demos.
    """

    def __init__(self, database_url: str):
        self.database_url = database_url
        self.is_mysql = database_url.startswith("mysql")
        self.sqlite_path = self._extract_sqlite_path(database_url)
        self._init_schema()
        self._seed_known_bad_addresses()

    @staticmethod
    def _extract_sqlite_path(url: str) -> str:
        if url.startswith("sqlite:///"):
            return url.replace("sqlite:///", "", 1)
        return str(settings.BASE_DIR / "forensics.db")

    @contextmanager
    def connect(self):
        if self.is_mysql:
            try:
                import pymysql
                import pymysql.cursors
            except ImportError as exc:
                raise RuntimeError(
                    "PyMySQL is required for MySQL connections. Install pymysql or use sqlite:///."
                ) from exc

            parsed = urlparse(self.database_url.replace("mysql+pymysql://", "mysql://"))
            conn = pymysql.connect(
                host=parsed.hostname or "localhost",
                port=parsed.port or 3306,
                user=parsed.username or "root",
                password=parsed.password or "",
                database=(parsed.path or "/crypto_forensics").lstrip("/"),
                charset="utf8mb4",
                cursorclass=pymysql.cursors.DictCursor,
                autocommit=False,
            )
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()
        else:
            conn = sqlite3.connect(self.sqlite_path, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()

    def _ph(self, count: int) -> str:
        token = "%s" if self.is_mysql else "?"
        return ", ".join([token] * count)

    def _p(self) -> str:
        return "%s" if self.is_mysql else "?"

    def _execute(self, conn, sql: str, params: tuple = ()):
        if self.is_mysql:
            cur = conn.cursor()
            cur.execute(sql, params)
            return cur
        return conn.execute(sql, params)

    def _fetchall(self, conn, sql: str, params: tuple = ()) -> List[Dict[str, Any]]:
        cur = self._execute(conn, sql, params)
        rows = cur.fetchall()
        return [dict(r) for r in rows]

    def _fetchone(self, conn, sql: str, params: tuple = ()) -> Optional[Dict[str, Any]]:
        cur = self._execute(conn, sql, params)
        row = cur.fetchone()
        return dict(row) if row else None

    def _init_schema(self):
        if self.is_mysql:
            # MySQL tables are expected via schema.sql or auto-created without CREATE DATABASE
            statements = [
                """
                CREATE TABLE IF NOT EXISTS cases (
                    id VARCHAR(64) PRIMARY KEY,
                    title VARCHAR(255) NOT NULL,
                    seed_address VARCHAR(64) NOT NULL,
                    data_source VARCHAR(32) NOT NULL DEFAULT 'demo_synthetic',
                    max_hops INT NOT NULL DEFAULT 3,
                    overall_risk_score INT NOT NULL DEFAULT 0,
                    risk_level VARCHAR(32) NOT NULL DEFAULT 'LOW',
                    dataset_sha256 VARCHAR(64) NOT NULL,
                    ai_summary TEXT,
                    status VARCHAR(32) NOT NULL DEFAULT 'OPEN',
                    created_at VARCHAR(32) NOT NULL,
                    updated_at VARCHAR(32) NOT NULL
                )
                """,
                """
                CREATE TABLE IF NOT EXISTS wallets (
                    id BIGINT AUTO_INCREMENT PRIMARY KEY,
                    case_id VARCHAR(64) NOT NULL,
                    address VARCHAR(64) NOT NULL,
                    label VARCHAR(255),
                    role VARCHAR(64) DEFAULT 'intermediary',
                    hop_distance INT NOT NULL DEFAULT 0,
                    risk_score INT NOT NULL DEFAULT 0,
                    risk_level VARCHAR(32) NOT NULL DEFAULT 'LOW',
                    total_in_eth DOUBLE NOT NULL DEFAULT 0,
                    total_out_eth DOUBLE NOT NULL DEFAULT 0,
                    tx_count INT NOT NULL DEFAULT 0,
                    is_known_scam BOOLEAN NOT NULL DEFAULT FALSE,
                    explanation_json LONGTEXT,
                    UNIQUE KEY uq_case_wallet (case_id, address),
                    FOREIGN KEY (case_id) REFERENCES cases(id) ON DELETE CASCADE
                )
                """,
                """
                CREATE TABLE IF NOT EXISTS transactions (
                    id BIGINT AUTO_INCREMENT PRIMARY KEY,
                    case_id VARCHAR(64) NOT NULL,
                    tx_hash VARCHAR(80) NOT NULL,
                    block_number BIGINT NOT NULL,
                    tx_timestamp BIGINT NOT NULL,
                    from_address VARCHAR(64) NOT NULL,
                    to_address VARCHAR(64) NOT NULL,
                    value_eth DOUBLE NOT NULL DEFAULT 0,
                    gas_price_gwei DOUBLE NOT NULL DEFAULT 0,
                    hop_depth INT NOT NULL DEFAULT 1,
                    is_error BOOLEAN NOT NULL DEFAULT FALSE,
                    is_anomaly BOOLEAN NOT NULL DEFAULT FALSE,
                    anomaly_score DOUBLE NOT NULL DEFAULT 0,
                    anomaly_reason VARCHAR(255),
                    UNIQUE KEY uq_case_tx (case_id, tx_hash),
                    FOREIGN KEY (case_id) REFERENCES cases(id) ON DELETE CASCADE
                )
                """,
                """
                CREATE TABLE IF NOT EXISTS flags (
                    id VARCHAR(64) PRIMARY KEY,
                    case_id VARCHAR(64) NOT NULL,
                    wallet_address VARCHAR(64) NOT NULL,
                    rule_code VARCHAR(64) NOT NULL,
                    title VARCHAR(255) NOT NULL,
                    severity VARCHAR(16) NOT NULL,
                    points INT NOT NULL,
                    description TEXT NOT NULL,
                    evidence_tx_hashes_json TEXT NOT NULL,
                    disposition VARCHAR(32) NOT NULL DEFAULT 'worth_investigating',
                    reviewed_by VARCHAR(128),
                    reviewed_at VARCHAR(32),
                    FOREIGN KEY (case_id) REFERENCES cases(id) ON DELETE CASCADE
                )
                """,
                """
                CREATE TABLE IF NOT EXISTS case_notes (
                    id VARCHAR(64) PRIMARY KEY,
                    case_id VARCHAR(64) NOT NULL,
                    author VARCHAR(128) NOT NULL DEFAULT 'Lead Investigator',
                    note_text TEXT NOT NULL,
                    created_at VARCHAR(32) NOT NULL,
                    FOREIGN KEY (case_id) REFERENCES cases(id) ON DELETE CASCADE
                )
                """,
                """
                CREATE TABLE IF NOT EXISTS audit_logs (
                    id BIGINT AUTO_INCREMENT PRIMARY KEY,
                    case_id VARCHAR(64) NOT NULL,
                    actor VARCHAR(128) NOT NULL DEFAULT 'Investigator',
                    action VARCHAR(64) NOT NULL,
                    details TEXT NOT NULL,
                    artifact_sha256 VARCHAR(64),
                    created_at VARCHAR(32) NOT NULL,
                    FOREIGN KEY (case_id) REFERENCES cases(id) ON DELETE CASCADE
                )
                """,
                """
                CREATE TABLE IF NOT EXISTS known_bad_addresses (
                    address VARCHAR(64) PRIMARY KEY,
                    entity_name VARCHAR(255) NOT NULL,
                    category VARCHAR(64) NOT NULL,
                    source VARCHAR(255) NOT NULL,
                    severity VARCHAR(16) NOT NULL DEFAULT 'CRITICAL',
                    is_synthetic_demo BOOLEAN NOT NULL DEFAULT FALSE
                )
                """,
            ]
        else:
            statements = [
                """
                CREATE TABLE IF NOT EXISTS cases (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    seed_address TEXT NOT NULL,
                    data_source TEXT NOT NULL DEFAULT 'demo_synthetic',
                    max_hops INTEGER NOT NULL DEFAULT 3,
                    overall_risk_score INTEGER NOT NULL DEFAULT 0,
                    risk_level TEXT NOT NULL DEFAULT 'LOW',
                    dataset_sha256 TEXT NOT NULL,
                    ai_summary TEXT,
                    status TEXT NOT NULL DEFAULT 'OPEN',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """,
                """
                CREATE TABLE IF NOT EXISTS wallets (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    case_id TEXT NOT NULL,
                    address TEXT NOT NULL,
                    label TEXT,
                    role TEXT DEFAULT 'intermediary',
                    hop_distance INTEGER NOT NULL DEFAULT 0,
                    risk_score INTEGER NOT NULL DEFAULT 0,
                    risk_level TEXT NOT NULL DEFAULT 'LOW',
                    total_in_eth REAL NOT NULL DEFAULT 0,
                    total_out_eth REAL NOT NULL DEFAULT 0,
                    tx_count INTEGER NOT NULL DEFAULT 0,
                    is_known_scam INTEGER NOT NULL DEFAULT 0,
                    explanation_json TEXT,
                    UNIQUE(case_id, address),
                    FOREIGN KEY (case_id) REFERENCES cases(id) ON DELETE CASCADE
                )
                """,
                """
                CREATE TABLE IF NOT EXISTS transactions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    case_id TEXT NOT NULL,
                    tx_hash TEXT NOT NULL,
                    block_number INTEGER NOT NULL,
                    tx_timestamp INTEGER NOT NULL,
                    from_address TEXT NOT NULL,
                    to_address TEXT NOT NULL,
                    value_eth REAL NOT NULL DEFAULT 0,
                    gas_price_gwei REAL NOT NULL DEFAULT 0,
                    hop_depth INTEGER NOT NULL DEFAULT 1,
                    is_error INTEGER NOT NULL DEFAULT 0,
                    is_anomaly INTEGER NOT NULL DEFAULT 0,
                    anomaly_score REAL NOT NULL DEFAULT 0,
                    anomaly_reason TEXT,
                    UNIQUE(case_id, tx_hash),
                    FOREIGN KEY (case_id) REFERENCES cases(id) ON DELETE CASCADE
                )
                """,
                """
                CREATE TABLE IF NOT EXISTS flags (
                    id TEXT PRIMARY KEY,
                    case_id TEXT NOT NULL,
                    wallet_address TEXT NOT NULL,
                    rule_code TEXT NOT NULL,
                    title TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    points INTEGER NOT NULL,
                    description TEXT NOT NULL,
                    evidence_tx_hashes_json TEXT NOT NULL,
                    disposition TEXT NOT NULL DEFAULT 'worth_investigating',
                    reviewed_by TEXT,
                    reviewed_at TEXT,
                    FOREIGN KEY (case_id) REFERENCES cases(id) ON DELETE CASCADE
                )
                """,
                """
                CREATE TABLE IF NOT EXISTS case_notes (
                    id TEXT PRIMARY KEY,
                    case_id TEXT NOT NULL,
                    author TEXT NOT NULL DEFAULT 'Lead Investigator',
                    note_text TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (case_id) REFERENCES cases(id) ON DELETE CASCADE
                )
                """,
                """
                CREATE TABLE IF NOT EXISTS audit_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    case_id TEXT NOT NULL,
                    actor TEXT NOT NULL DEFAULT 'Investigator',
                    action TEXT NOT NULL,
                    details TEXT NOT NULL,
                    artifact_sha256 TEXT,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (case_id) REFERENCES cases(id) ON DELETE CASCADE
                )
                """,
                """
                CREATE TABLE IF NOT EXISTS known_bad_addresses (
                    address TEXT PRIMARY KEY,
                    entity_name TEXT NOT NULL,
                    category TEXT NOT NULL,
                    source TEXT NOT NULL,
                    severity TEXT NOT NULL DEFAULT 'CRITICAL',
                    is_synthetic_demo INTEGER NOT NULL DEFAULT 0
                )
                """,
            ]

        with self.connect() as conn:
            for stmt in statements:
                self._execute(conn, stmt)

    def _seed_known_bad_addresses(self):
        # Mix of well-known publicly documented Ethereum exploit/sanctioned addresses
        # plus clearly-labelled synthetic demo scam addresses for offline demonstrations.
        known_bad = [
            (
                "0x098b716b8aaf21512996dc57eb0615e2383e2f96",
                "Ronin Bridge Exploiter (Public OFAC List)",
                "Exploit / Sanctioned",
                "US Treasury OFAC SDN / Etherscan Public Label",
                "CRITICAL",
                0,
            ),
            (
                "0x8589427373d6d84e98730d7795d8f6f8731fda16",
                "Tornado Cash 100 ETH Pool (Public Mixer)",
                "Sanctioned Mixer",
                "US Treasury OFAC SDN / Public Registry",
                "HIGH",
                0,
            ),
            (
                "0xd90e2f925da726b50c4ed8d0fb90ad053324f31b",
                "Tornado Cash Router (Public Mixer)",
                "Sanctioned Mixer",
                "US Treasury OFAC SDN / Public Registry",
                "HIGH",
                0,
            ),
            (
                "0x59abf3837fa962d6853b4cc0a19513aa031fd32b",
                "FTX Accounts Drainer (Public Hack Label)",
                "Drainer / Hack",
                "Etherscan Public Threat Feed",
                "CRITICAL",
                0,
            ),
            (
                "0xdead000000000000000000000000000000scam01",
                "[DEMO] PhishVault Drainer Hub (Made-Up Data)",
                "Phishing Drainer (Demo)",
                "Synthetic Demo Threat Registry",
                "CRITICAL",
                1,
            ),
            (
                "0xdead000000000000000000000000000000mixr02",
                "[DEMO] ShadowSwap Tumbler Sink (Made-Up Data)",
                "Illicit Mixer Sink (Demo)",
                "Synthetic Demo Threat Registry",
                "CRITICAL",
                1,
            ),
        ]

        with self.connect() as conn:
            for row in known_bad:
                existing = self._fetchone(
                    conn,
                    f"SELECT address FROM known_bad_addresses WHERE address = {self._p()}",
                    (row[0],),
                )
                if not existing:
                    self._execute(
                        conn,
                        f"""
                        INSERT INTO known_bad_addresses
                        (address, entity_name, category, source, severity, is_synthetic_demo)
                        VALUES ({self._ph(6)})
                        """,
                        row,
                    )

    def get_known_bad_map(self) -> Dict[str, Dict[str, Any]]:
        with self.connect() as conn:
            rows = self._fetchall(conn, "SELECT * FROM known_bad_addresses")
        return {r["address"].lower(): r for r in rows}

    def save_investigation(self, payload: Dict[str, Any]) -> None:
        now = _utc_now_iso()
        case = payload["case"]
        wallets = payload["wallets"]
        transactions = payload["transactions"]
        flags = payload["flags"]
        p = self._p()

        with self.connect() as conn:
            # Replace existing case with same id if re-analyzed
            self._execute(conn, f"DELETE FROM cases WHERE id = {p}", (case["id"],))
            self._execute(
                conn,
                f"""
                INSERT INTO cases (
                    id, title, seed_address, data_source, max_hops,
                    overall_risk_score, risk_level, dataset_sha256, ai_summary,
                    status, created_at, updated_at
                ) VALUES ({self._ph(12)})
                """,
                (
                    case["id"],
                    case["title"],
                    case["seed_address"],
                    case["data_source"],
                    case["max_hops"],
                    case["overall_risk_score"],
                    case["risk_level"],
                    case["dataset_sha256"],
                    case.get("ai_summary", ""),
                    case.get("status", "OPEN"),
                    case.get("created_at", now),
                    now,
                ),
            )

            for w in wallets:
                self._execute(
                    conn,
                    f"""
                    INSERT INTO wallets (
                        case_id, address, label, role, hop_distance,
                        risk_score, risk_level, total_in_eth, total_out_eth,
                        tx_count, is_known_scam, explanation_json
                    ) VALUES ({self._ph(12)})
                    """,
                    (
                        case["id"],
                        w["address"],
                        w.get("label"),
                        w.get("role", "intermediary"),
                        w.get("hop_distance", 0),
                        w.get("risk_score", 0),
                        w.get("risk_level", "LOW"),
                        w.get("total_in_eth", 0.0),
                        w.get("total_out_eth", 0.0),
                        w.get("tx_count", 0),
                        1 if w.get("is_known_scam") else 0,
                        json.dumps(w.get("rules", [])),
                    ),
                )

            for tx in transactions:
                self._execute(
                    conn,
                    f"""
                    INSERT INTO transactions (
                        case_id, tx_hash, block_number, tx_timestamp,
                        from_address, to_address, value_eth, gas_price_gwei,
                        hop_depth, is_error, is_anomaly, anomaly_score, anomaly_reason
                    ) VALUES ({self._ph(13)})
                    """,
                    (
                        case["id"],
                        tx["tx_hash"],
                        tx["block_number"],
                        tx["tx_timestamp"],
                        tx["from_address"],
                        tx["to_address"],
                        tx["value_eth"],
                        tx.get("gas_price_gwei", 0.0),
                        tx.get("hop_depth", 1),
                        1 if tx.get("is_error") else 0,
                        1 if tx.get("is_anomaly") else 0,
                        tx.get("anomaly_score", 0.0),
                        tx.get("anomaly_reason"),
                    ),
                )

            for fl in flags:
                self._execute(
                    conn,
                    f"""
                    INSERT INTO flags (
                        id, case_id, wallet_address, rule_code, title,
                        severity, points, description, evidence_tx_hashes_json,
                        disposition, reviewed_by, reviewed_at
                    ) VALUES ({self._ph(12)})
                    """,
                    (
                        fl["id"],
                        case["id"],
                        fl["wallet_address"],
                        fl["rule_code"],
                        fl["title"],
                        fl["severity"],
                        fl["points"],
                        fl["description"],
                        json.dumps(fl.get("evidence_tx_hashes", [])),
                        fl.get("disposition", "worth_investigating"),
                        fl.get("reviewed_by"),
                        fl.get("reviewed_at"),
                    ),
                )

            self._execute(
                conn,
                f"""
                INSERT INTO audit_logs (case_id, actor, action, details, artifact_sha256, created_at)
                VALUES ({self._ph(6)})
                """,
                (
                    case["id"],
                    "System Forensics Engine",
                    "CASE_ANALYZED",
                    f"Analyzed {len(transactions)} transactions across {len(wallets)} wallets ({case['max_hops']} hops).",
                    case["dataset_sha256"],
                    now,
                ),
            )

    def list_cases(self) -> List[Dict[str, Any]]:
        with self.connect() as conn:
            return self._fetchall(
                conn,
                "SELECT id, title, seed_address, data_source, max_hops, overall_risk_score, risk_level, dataset_sha256, status, created_at, updated_at FROM cases ORDER BY updated_at DESC",
            )

    def get_case_bundle(self, case_id: str) -> Optional[Dict[str, Any]]:
        p = self._p()
        with self.connect() as conn:
            case = self._fetchone(conn, f"SELECT * FROM cases WHERE id = {p}", (case_id,))
            if not case:
                return None
            wallets = self._fetchall(
                conn, f"SELECT * FROM wallets WHERE case_id = {p} ORDER BY risk_score DESC, hop_distance ASC", (case_id,)
            )
            for w in wallets:
                w["is_known_scam"] = bool(w["is_known_scam"])
                w["rules"] = json.loads(w.pop("explanation_json") or "[]")

            txs = self._fetchall(
                conn, f"SELECT * FROM transactions WHERE case_id = {p} ORDER BY tx_timestamp ASC", (case_id,)
            )
            for tx in txs:
                tx["is_error"] = bool(tx["is_error"])
                tx["is_anomaly"] = bool(tx["is_anomaly"])

            flags = self._fetchall(
                conn, f"SELECT * FROM flags WHERE case_id = {p} ORDER BY points DESC", (case_id,)
            )
            for fl in flags:
                fl["evidence_tx_hashes"] = json.loads(fl.pop("evidence_tx_hashes_json") or "[]")

            notes = self._fetchall(
                conn, f"SELECT * FROM case_notes WHERE case_id = {p} ORDER BY created_at DESC", (case_id,)
            )
            logs = self._fetchall(
                conn, f"SELECT * FROM audit_logs WHERE case_id = {p} ORDER BY id DESC", (case_id,)
            )

        return {
            "case": case,
            "wallets": wallets,
            "transactions": txs,
            "flags": flags,
            "notes": notes,
            "audit_logs": logs,
        }

    def update_flag_disposition(
        self, case_id: str, flag_id: str, disposition: str, actor: str = "Lead Investigator"
    ) -> Optional[Dict[str, Any]]:
        p = self._p()
        now = _utc_now_iso()
        with self.connect() as conn:
            existing = self._fetchone(
                conn, f"SELECT * FROM flags WHERE id = {p} AND case_id = {p}", (flag_id, case_id)
            )
            if not existing:
                return None
            self._execute(
                conn,
                f"UPDATE flags SET disposition = {p}, reviewed_by = {p}, reviewed_at = {p} WHERE id = {p}",
                (disposition, actor, now, flag_id),
            )
            self._execute(
                conn,
                f"""
                INSERT INTO audit_logs (case_id, actor, action, details, artifact_sha256, created_at)
                VALUES ({self._ph(6)})
                """,
                (
                    case_id,
                    actor,
                    "FLAG_DISPOSITION_UPDATED",
                    f"Marked flag '{existing['title']}' ({existing['wallet_address'][:10]}...) as '{disposition}'.",
                    None,
                    now,
                ),
            )
            updated = self._fetchone(conn, f"SELECT * FROM flags WHERE id = {p}", (flag_id,))
            if updated:
                updated["evidence_tx_hashes"] = json.loads(updated.pop("evidence_tx_hashes_json") or "[]")
            return updated

    def add_case_note(
        self, case_id: str, note_text: str, author: str = "Lead Investigator"
    ) -> Optional[Dict[str, Any]]:
        p = self._p()
        now = _utc_now_iso()
        note_id = f"note_{int(datetime.now(timezone.utc).timestamp() * 1000)}"
        with self.connect() as conn:
            case = self._fetchone(conn, f"SELECT id FROM cases WHERE id = {p}", (case_id,))
            if not case:
                return None
            self._execute(
                conn,
                f"INSERT INTO case_notes (id, case_id, author, note_text, created_at) VALUES ({self._ph(5)})",
                (note_id, case_id, author, note_text, now),
            )
            self._execute(
                conn,
                f"""
                INSERT INTO audit_logs (case_id, actor, action, details, artifact_sha256, created_at)
                VALUES ({self._ph(6)})
                """,
                (
                    case_id,
                    author,
                    "INVESTIGATOR_NOTE_ADDED",
                    f"Added case note ({len(note_text)} chars).",
                    None,
                    now,
                ),
            )
            return self._fetchone(conn, f"SELECT * FROM case_notes WHERE id = {p}", (note_id,))

    def log_audit_event(
        self,
        case_id: str,
        actor: str,
        action: str,
        details: str,
        artifact_sha256: Optional[str] = None,
    ) -> None:
        now = _utc_now_iso()
        with self.connect() as conn:
            self._execute(
                conn,
                f"""
                INSERT INTO audit_logs (case_id, actor, action, details, artifact_sha256, created_at)
                VALUES ({self._ph(6)})
                """,
                (case_id, actor, action, details, artifact_sha256, now),
            )

    def update_ai_summary(self, case_id: str, summary: str, actor: str = "AI Case Analyst") -> None:
        p = self._p()
        now = _utc_now_iso()
        with self.connect() as conn:
            self._execute(
                conn,
                f"UPDATE cases SET ai_summary = {p}, updated_at = {p} WHERE id = {p}",
                (summary, now, case_id),
            )
            self._execute(
                conn,
                f"""
                INSERT INTO audit_logs (case_id, actor, action, details, artifact_sha256, created_at)
                VALUES ({self._ph(6)})
                """,
                (case_id, actor, "AI_SUMMARY_GENERATED", "Generated grounded AI forensic brief with tx citations.", None, now),
            )


db = DatabaseManager(settings.DATABASE_URL)
