-- M1 KPI tracking: per-turn latency + SMS confirmation flag

ALTER TABLE calls
    ADD COLUMN IF NOT EXISTS sms_sent BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS turn_count INTEGER NOT NULL DEFAULT 0;

CREATE TABLE IF NOT EXISTS call_turn_metrics (
    id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    call_id      UUID NOT NULL REFERENCES calls (id) ON DELETE CASCADE,
    turn_index   INTEGER NOT NULL,
    stt_ms       NUMERIC(8, 2) NOT NULL,
    llm_ms       NUMERIC(8, 2) NOT NULL,
    tts_ms       NUMERIC(8, 2) NOT NULL,
    e2e_ms       NUMERIC(8, 2) NOT NULL,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_call_turn_metrics_call ON call_turn_metrics (call_id);
