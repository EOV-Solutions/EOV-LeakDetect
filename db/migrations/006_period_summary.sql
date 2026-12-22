-- Time-of-day summary for the app (agreed 22/12/2026): one row = one period of one day, for one meter or one DMA.
-- Display only: events and alerts come from ai.event_version. A row is overwritten when late readings change it.
ALTER TABLE ai.normal_profile ADD COLUMN IF NOT EXISTS period_name text;

CREATE TABLE IF NOT EXISTS ai.period_summary (
    company_id       uuid             NOT NULL,
    meter_code       text,
    dma_id           uuid,
    quantity         text             NOT NULL CHECK (quantity = 'flow'),
    period           text             NOT NULL,      -- same codes as ai.normal_profile.period
    period_name      text             NOT NULL,      -- Vietnamese name to show
    period_start     timestamptz      NOT NULL,      -- a period over midnight belongs to the day it starts
    period_end       timestamptz      NOT NULL,      -- exclusive
    normal           double precision,               -- normal and band of the MEAN of the whole period
    lower            double precision,
    upper            double precision,
    value            double precision,               -- mean flow; null when over 25 % of the readings are missing
    deviation_pct    double precision,
    anomaly_minutes  int              NOT NULL,
    status           text             NOT NULL CHECK (status IN ('NORMAL', 'HIGH', 'LOW', 'INSUFFICIENT', 'EXCLUDED')),
    note             text,                           -- why, when EXCLUDED
    run_id           bigint           NOT NULL REFERENCES ai.run (run_id),
    CHECK ((meter_code IS NULL) <> (dma_id IS NULL))
);
CREATE UNIQUE INDEX IF NOT EXISTS period_summary_meter_key ON ai.period_summary (company_id, meter_code, quantity, period_start) WHERE meter_code IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS period_summary_dma_key   ON ai.period_summary (company_id, dma_id, quantity, period_start)   WHERE dma_id IS NOT NULL;
ALTER TABLE ai.period_summary OWNER TO ai_writer;
GRANT SELECT ON ai.period_summary TO be_reader;
