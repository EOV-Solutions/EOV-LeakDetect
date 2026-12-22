-- DEV ONLY. Tables of the fake BE (src/leakdetect_ai/fake_be.py), which stands in for the app's BE until it
-- exists: it reads schema ai as be_reader exactly as contract §2.3 and keeps its own read mark here.
-- Not part of the product; drop with the dev stub.
DROP SCHEMA IF EXISTS fake_be CASCADE;
CREATE SCHEMA fake_be AUTHORIZATION ai_writer;
SET ROLE ai_writer;
SET search_path = fake_be;

CREATE TABLE companies (                    -- app.companies.ai_read_seq
    company_id   uuid   PRIMARY KEY,
    ai_read_seq  bigint NOT NULL DEFAULT 0
);
CREATE TABLE events (                       -- app.events: latest copy of each AI event + its alert
    company_id   uuid NOT NULL,
    event_code   text NOT NULL,
    version      int  NOT NULL,
    dma_id       uuid NOT NULL,
    kind         text NOT NULL,
    status       text NOT NULL,
    alert_no     int,
    lan          int,                       -- "Lần n" inside the alert
    snapshot     jsonb NOT NULL,
    PRIMARY KEY (company_id, event_code)
);
CREATE TABLE alerts (                       -- app.alerts, minimal: one open alert per DMA
    company_id   uuid NOT NULL,
    alert_no     int  NOT NULL,
    dma_id       uuid NOT NULL,
    opened_seq   bigint NOT NULL,
    is_open      boolean NOT NULL DEFAULT true,
    PRIMARY KEY (company_id, alert_no)
);
CREATE TABLE action_log (                   -- what a real BE would do per change_reason (contract §5.2)
    id           bigserial PRIMARY KEY,
    company_id   uuid NOT NULL,
    seq          bigint NOT NULL,
    run_id       bigint NOT NULL,
    event_code   text NOT NULL,
    version      int  NOT NULL,
    change_reason text NOT NULL,
    kind         text NOT NULL,
    status       text NOT NULL,
    action       text NOT NULL,
    notify       boolean NOT NULL
);
CREATE TABLE contract_violation (           -- two-sided contract check
    id           bigserial PRIMARY KEY,
    company_id   uuid NOT NULL,
    seq          bigint,
    run_id       bigint,
    event_code   text,
    problem      text NOT NULL,
    seen_at      timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE deliveries (                   -- every run-finished message received
    id           bigserial PRIMARY KEY,
    received_at  timestamptz NOT NULL DEFAULT now(),
    payload      jsonb NOT NULL
);
GRANT USAGE ON SCHEMA fake_be TO be_reader;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA fake_be TO be_reader;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA fake_be TO be_reader;
RESET ROLE;
