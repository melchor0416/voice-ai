-- M1: clinics, patients, calls, call_transcripts
-- RLS policies added in M3; audit_log in migration 009 equivalent later

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- ── clinics ──────────────────────────────────────────────────────────────────
CREATE TABLE clinics (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name          TEXT NOT NULL,
    twilio_number TEXT UNIQUE NOT NULL,
    address       TEXT,
    hours         TEXT,
    pms_type      TEXT,
    npi           TEXT,
    tin           TEXT,
    agent_config  JSONB NOT NULL DEFAULT '{}',
    created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_clinics_twilio_number ON clinics (twilio_number);

-- ── patients (IDs only — PHI lives in PMS) ───────────────────────────────────
CREATE TABLE patients (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    clinic_id       UUID NOT NULL REFERENCES clinics (id) ON DELETE CASCADE,
    pms_patient_id  TEXT,
    display_name    TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_patients_clinic ON patients (clinic_id);

-- ── calls ────────────────────────────────────────────────────────────────────
CREATE TABLE calls (
    id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    clinic_id        UUID NOT NULL REFERENCES clinics (id) ON DELETE CASCADE,
    patient_id       UUID REFERENCES patients (id) ON DELETE SET NULL,
    twilio_call_sid  TEXT UNIQUE,
    agent_type       TEXT NOT NULL DEFAULT 'receptionist',
    direction        TEXT NOT NULL DEFAULT 'inbound',
    status           TEXT NOT NULL DEFAULT 'active',
    duration_s       INTEGER,
    cost_usd         NUMERIC(10, 6),
    latency_p95_ms   INTEGER,
    llm_calls        INTEGER NOT NULL DEFAULT 0,
    structured_output JSONB,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_calls_clinic_created ON calls (clinic_id, created_at DESC);
CREATE INDEX idx_calls_twilio_sid ON calls (twilio_call_sid);

-- ── call_transcripts ─────────────────────────────────────────────────────────
CREATE TABLE call_transcripts (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    call_id     UUID NOT NULL REFERENCES calls (id) ON DELETE CASCADE,
    s3_key      TEXT,
    full_text   TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_call_transcripts_call ON call_transcripts (call_id);

-- ── updated_at trigger ───────────────────────────────────────────────────────
CREATE OR REPLACE FUNCTION set_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER calls_updated_at
    BEFORE UPDATE ON calls
    FOR EACH ROW
    EXECUTE FUNCTION set_updated_at();
