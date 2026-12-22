-- DEV ONLY. Stand-in for the app team's 4 read-only views (contract §3) until their schema `app` arrives.
-- Same names and columns as the contract, as plain tables, in schema app_dev. AI reads the schema named
-- by AI_APP_SCHEMA (.env): app_dev now, app later. Drop this schema once the real views exist.
DROP SCHEMA IF EXISTS app_dev CASCADE;
CREATE SCHEMA app_dev AUTHORIZATION ai_writer;
SET ROLE ai_writer;
SET search_path = app_dev;

CREATE TABLE IF NOT EXISTS v_ai_readings (
    company_id    uuid        NOT NULL,
    meter_code    text        NOT NULL,
    measured_at   timestamptz NOT NULL,   -- start of 15-min frame
    flow_m3h      double precision,
    flow_rev_m3h  double precision,
    pressure      double precision,       -- m (mét cột nước)
    vol_fwd_m3    double precision,
    vol_rev_m3    double precision,
    received_at   timestamptz NOT NULL,
    source        text        NOT NULL,   -- dev only: ekgis_api | logger_csv
    PRIMARY KEY (company_id, meter_code, measured_at, received_at)
);

CREATE TABLE IF NOT EXISTS v_ai_meter_dma (
    company_id       uuid        NOT NULL,
    meter_code       text        NOT NULL,
    dma_id           uuid        NOT NULL,
    dma_name         text        NOT NULL,     -- display only
    enterprise_code  text,
    sign             smallint    NOT NULL CHECK (sign IN (1, -1)),
    valid_from       timestamptz NOT NULL,
    valid_to         timestamptz,
    monitored        boolean     NOT NULL DEFAULT true,
    meter_name       text,                 -- dev only, for reading
    PRIMARY KEY (company_id, meter_code, dma_id, valid_from)
);

CREATE TABLE IF NOT EXISTS v_ai_op_logs (
    company_id     uuid        NOT NULL,
    op_log_id      uuid        NOT NULL,
    version        int         NOT NULL,
    dma_id         uuid        NOT NULL,
    meter_code     text,
    op_type        text        NOT NULL,
    start_at       timestamptz NOT NULL,
    end_at         timestamptz NOT NULL,
    recorded_at    timestamptz NOT NULL,
    cancelled      boolean     NOT NULL DEFAULT false,
    cancel_reason  text,
    cancelled_at   timestamptz,
    PRIMARY KEY (company_id, op_log_id, version, dma_id)
);

CREATE TABLE IF NOT EXISTS v_ai_closures (
    company_id            uuid        NOT NULL,
    alert_id              uuid        NOT NULL,
    dma_id                uuid        NOT NULL,
    event_codes           text[]      NOT NULL DEFAULT '{}',
    inspected             boolean     NOT NULL DEFAULT false,
    leak_found            boolean,
    repaired_at           timestamptz,
    cause                 text,
    conclusion            text,
    concluded_at          timestamptz,
    closed_at             timestamptz,
    close_reason          text CHECK (close_reason IN ('REPAIRED', 'NO_LEAK_FOUND', 'OPERATIONAL_CHANGE', 'LEGITIMATE_DEMAND', 'METER_ERROR')),
    closed_while_ai_open  boolean     NOT NULL DEFAULT false,
    updated_at            timestamptz NOT NULL,
    PRIMARY KEY (company_id, alert_id)
);
RESET ROLE;
