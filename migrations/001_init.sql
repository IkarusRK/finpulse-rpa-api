-- FinPulse RPA & API — PostgreSQL 16 Schema

CREATE TABLE IF NOT EXISTS economic_indicators (
    id BIGSERIAL PRIMARY KEY,
    series_code VARCHAR(32) NOT NULL,
    series_name VARCHAR(120) NOT NULL,
    bcb_series_id INTEGER NOT NULL,
    reference_date DATE NOT NULL,
    value NUMERIC(14, 6) NOT NULL,
    unit VARCHAR(32) NOT NULL,
    source VARCHAR(80) NOT NULL DEFAULT 'BCB-SGS',
    collected_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_indicator_series_date UNIQUE (series_code, reference_date)
);

CREATE INDEX IF NOT EXISTS idx_indicators_code_date
    ON economic_indicators (series_code, reference_date DESC);

CREATE TABLE IF NOT EXISTS rpa_executions (
    id BIGSERIAL PRIMARY KEY,
    run_id VARCHAR(64) NOT NULL UNIQUE,
    status VARCHAR(24) NOT NULL,
    records_collected INTEGER NOT NULL DEFAULT 0,
    quality_passed BOOLEAN NOT NULL DEFAULT TRUE,
    report_path TEXT,
    screenshot_path TEXT,
    notes TEXT,
    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    finished_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS api_keys (
    id SERIAL PRIMARY KEY,
    key_hash CHAR(64) NOT NULL UNIQUE,
    label VARCHAR(80) NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
