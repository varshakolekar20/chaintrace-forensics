-- ChainTrace Crypto Transaction Forensics Tool - MySQL 8.0+ Schema
-- Run against MySQL when deploying with DATABASE_URL=mysql+pymysql://...

CREATE DATABASE IF NOT EXISTS crypto_forensics
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE crypto_forensics;

CREATE TABLE IF NOT EXISTS cases (
    id VARCHAR(64) PRIMARY KEY,
    title VARCHAR(255) NOT NULL,
    seed_address VARCHAR(64) NOT NULL,
    data_source ENUM('etherscan', 'demo_synthetic') NOT NULL DEFAULT 'demo_synthetic',
    max_hops INT NOT NULL DEFAULT 3,
    overall_risk_score INT NOT NULL DEFAULT 0,
    risk_level VARCHAR(32) NOT NULL DEFAULT 'LOW',
    dataset_sha256 VARCHAR(64) NOT NULL,
    ai_summary TEXT,
    status VARCHAR(32) NOT NULL DEFAULT 'OPEN',
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_cases_seed (seed_address)
);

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
);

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
    INDEX idx_tx_case_time (case_id, tx_timestamp),
    FOREIGN KEY (case_id) REFERENCES cases(id) ON DELETE CASCADE
);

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
    disposition ENUM('worth_investigating', 'confirmed', 'false_alarm') NOT NULL DEFAULT 'worth_investigating',
    reviewed_by VARCHAR(128),
    reviewed_at DATETIME,
    FOREIGN KEY (case_id) REFERENCES cases(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS case_notes (
    id VARCHAR(64) PRIMARY KEY,
    case_id VARCHAR(64) NOT NULL,
    author VARCHAR(128) NOT NULL DEFAULT 'Lead Investigator',
    note_text TEXT NOT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (case_id) REFERENCES cases(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    case_id VARCHAR(64) NOT NULL,
    actor VARCHAR(128) NOT NULL DEFAULT 'Investigator',
    action VARCHAR(64) NOT NULL,
    details TEXT NOT NULL,
    artifact_sha256 VARCHAR(64),
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_audit_case (case_id, created_at),
    FOREIGN KEY (case_id) REFERENCES cases(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS known_bad_addresses (
    address VARCHAR(64) PRIMARY KEY,
    entity_name VARCHAR(255) NOT NULL,
    category VARCHAR(64) NOT NULL,
    source VARCHAR(255) NOT NULL,
    severity VARCHAR(16) NOT NULL DEFAULT 'CRITICAL',
    is_synthetic_demo BOOLEAN NOT NULL DEFAULT FALSE
);
