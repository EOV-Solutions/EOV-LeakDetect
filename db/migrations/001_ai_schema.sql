-- Schema ai: AI writes, app (BE) reads. Contract: notes/hop-dong-ai-app-v1.md §4 (+ additions marked "Hà Nội").
-- All timestamps are timestamptz; values are VN local time (Asia/Ho_Chi_Minh).
CREATE SCHEMA IF NOT EXISTS ai;
SET search_path = ai;

-- Methods and the rule codes the UI shows (detected_by).
CREATE TABLE IF NOT EXISTS method (
    company_id      text        NOT NULL,
    method_version  text        NOT NULL,
    created_at      timestamptz NOT NULL DEFAULT now(),
    is_current      boolean     NOT NULL DEFAULT false,
    description     text,
    params          jsonb       NOT NULL DEFAULT '{}'::jsonb,
    rules           jsonb       NOT NULL DEFAULT '[]'::jsonb,  -- [{code, name_vi, description_vi}]
    PRIMARY KEY (company_id, method_version)
);
CREATE UNIQUE INDEX IF NOT EXISTS method_one_current ON method (company_id) WHERE is_current;

-- One analysis run. seq is assigned when the run finishes (same transaction as its results).
CREATE TABLE IF NOT EXISTS run (
    company_id      text        NOT NULL,
    run_id          bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    seq             bigint,
    kind            text        NOT NULL CHECK (kind IN ('DETECT', 'RECOMPUTE', 'TRAIN')),
    data_until      timestamptz NOT NULL,
    status          text        NOT NULL DEFAULT 'RUNNING'
                                CHECK (status IN ('RUNNING', 'SUCCEEDED', 'PARTIAL', 'FAILED')),
    started_at      timestamptz NOT NULL DEFAULT now(),
    finished_at     timestamptz,
    dma_failed      jsonb       NOT NULL DEFAULT '[]'::jsonb,  -- [{dma_code, error: NO_DATA|MAPPING_INVALID|INTERNAL}]
    method_version  text,
    CHECK ((status = 'RUNNING') = (seq IS NULL))
);
CREATE UNIQUE INDEX IF NOT EXISTS run_seq ON run (company_id, seq);
-- Same company + data_until + DETECT returns the same run (idempotent notify).
CREATE UNIQUE INDEX IF NOT EXISTS run_detect_once ON run (company_id, data_until) WHERE kind = 'DETECT';

CREATE TABLE IF NOT EXISTS seq_counter (
    company_id  text   PRIMARY KEY,
    last_seq    bigint NOT NULL DEFAULT 0
);

-- Every change of an event is a new row; never updated, never deleted.
CREATE TABLE IF NOT EXISTS event_version (
    company_id          text        NOT NULL,
    event_code          text        NOT NULL,
    version             int         NOT NULL,
    run_id              bigint      NOT NULL REFERENCES run (run_id),
    changed_at          timestamptz NOT NULL DEFAULT now(),
    change_reason       text        NOT NULL CHECK (change_reason IN (
                            'NEW', 'UPDATE', 'TYPE_TO_LEAK', 'TYPE_TO_EXPLAINED', 'CLOSE_SUGGESTED', 'RESUMED',
                            'ENDED', 'ENDED_BY_CLOSURE', 'RETRACTED', 'UNRETRACTED', 'MERGED', 'URGENT',
                            'NOT_REDUCED_AFTER_REPAIR', 'LATE_DATA', 'METHOD_CHANGE')),
    dma_code            text        NOT NULL,
    meter_codes         text[]      NOT NULL DEFAULT '{}',
    kind                text        NOT NULL CHECK (kind IN ('LEAK', 'EXPLAINED', 'DATA_ERROR')),
    stream              text        NOT NULL CHECK (stream IN ('NIGHT', 'DAY15', 'BOTH')),
    status              text        NOT NULL CHECK (status IN ('ONGOING', 'CLOSE_SUGGESTED', 'ENDED', 'RETRACTED')),
    started_at_est      timestamptz NOT NULL,
    detected_at         timestamptz NOT NULL,
    close_suggested_at  timestamptz,
    ended_at            timestamptz,
    retracted_at        timestamptz,
    excess_m3h          double precision,
    lost_m3             double precision,
    trend               text        CHECK (trend IN ('RISING', 'STABLE', 'FALLING')),
    urgent              boolean     NOT NULL DEFAULT false,
    severity_reasons    text[]      NOT NULL DEFAULT '{}',
    confidence          text        NOT NULL CHECK (confidence IN ('HIGH', 'MEDIUM', 'LOW')),
    confidence_reasons  text[]      NOT NULL DEFAULT '{}',
    detected_by         text[]      NOT NULL DEFAULT '{}',
    op_log_overlap      text[]      NOT NULL DEFAULT '{}',
    note                text,
    data_basis          text        NOT NULL DEFAULT 'FULL' CHECK (data_basis IN ('FULL', 'PARTIAL')),
    PRIMARY KEY (company_id, event_code, version)
);
CREATE INDEX IF NOT EXISTS event_version_run ON event_version (run_id);
CREATE INDEX IF NOT EXISTS event_version_dma ON event_version (company_id, dma_code);

CREATE OR REPLACE VIEW v_event AS
SELECT DISTINCT ON (company_id, event_code) *
FROM event_version
ORDER BY company_id, event_code, version DESC;

-- Points to draw. One row per (entity, quantity, grain, ts); AI overwrites on recompute.
-- Hà Nội additions: quantity (flow | pressure), fixed_lower/fixed_upper (company-set fixed threshold line).
CREATE TABLE IF NOT EXISTS series (
    company_id   text             NOT NULL,
    meter_code   text,
    dma_code     text,
    quantity     text             NOT NULL DEFAULT 'flow' CHECK (quantity IN ('flow', 'pressure')),
    grain        text             NOT NULL CHECK (grain IN ('15m', 'night')),
    ts           timestamptz      NOT NULL,
    value        double precision,
    normal       double precision,
    lower        double precision,
    upper        double precision,
    fixed_lower  double precision,
    fixed_upper  double precision,
    ref_normal   double precision,
    is_anomaly   boolean          NOT NULL DEFAULT false,
    event_code   text,
    enough_data  boolean          NOT NULL DEFAULT true,
    run_id       bigint           NOT NULL REFERENCES run (run_id),
    CHECK ((meter_code IS NULL) <> (dma_code IS NULL))
);
CREATE UNIQUE INDEX IF NOT EXISTS series_meter_key ON series (company_id, meter_code, quantity, grain, ts) WHERE meter_code IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS series_dma_key   ON series (company_id, dma_code, quantity, grain, ts)   WHERE dma_code IS NOT NULL;

-- Hà Nội addition: the learned normal band by time of day, so the UI can show
-- "giờ cao điểm dùng dải này, giờ thường dùng dải kia" and why a point is red.
CREATE TABLE IF NOT EXISTS normal_profile (
    company_id      text             NOT NULL,
    meter_code      text,
    dma_code        text,
    quantity        text             NOT NULL CHECK (quantity IN ('flow', 'pressure')),
    day_type        text             NOT NULL CHECK (day_type IN ('WEEKDAY', 'WEEKEND', 'ALL')),
    slot_start      time             NOT NULL,          -- start of the 15-min slot of the day
    period          text,                              -- NIGHT | MORNING_PEAK | DAY | EVENING_PEAK | LATE (from data)
    normal          double precision NOT NULL,
    lower           double precision NOT NULL,
    upper           double precision NOT NULL,
    n_samples       int              NOT NULL,
    learned_from    timestamptz      NOT NULL,          -- training window
    learned_to      timestamptz      NOT NULL,
    valid_from      timestamptz      NOT NULL,          -- when this profile applies
    valid_to        timestamptz,                        -- null = current
    method_version  text             NOT NULL,
    run_id          bigint           NOT NULL REFERENCES run (run_id),
    CHECK ((meter_code IS NULL) <> (dma_code IS NULL))
);
CREATE INDEX IF NOT EXISTS normal_profile_meter ON normal_profile (company_id, meter_code, quantity, valid_from) WHERE meter_code IS NOT NULL;
CREATE INDEX IF NOT EXISTS normal_profile_dma   ON normal_profile (company_id, dma_code, quantity, valid_from)   WHERE dma_code IS NOT NULL;

-- Latest analysis status per DMA ("Thiếu dữ liệu" is AI's verdict).
CREATE TABLE IF NOT EXISTS dma_status (
    company_id           text        NOT NULL,
    dma_code             text        NOT NULL,
    analysed_until       timestamptz,
    data_status          text        NOT NULL CHECK (data_status IN ('OK', 'INSUFFICIENT')),
    insufficient_reason  text        CHECK (insufficient_reason IN ('MISSING', 'STUCK', 'INLET_OUTLET_MISSING', 'MAPPING_CHANGED')),
    run_id               bigint      NOT NULL REFERENCES run (run_id),
    updated_at           timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (company_id, dma_code)
);
