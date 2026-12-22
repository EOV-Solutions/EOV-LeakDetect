-- Daily forecasts of the 15-min normal line by a foundation model. Internal to the AI: not part of the contract, the BE
-- cannot read it. One row = one series, one model, 7 days from context_end; the model saw only data before context_end.
CREATE TABLE IF NOT EXISTS ai.model_forecast (
    company_id   uuid        NOT NULL,
    series       text        NOT NULL,      -- meter_code, or dma:<dma_id> for a net flow
    model        text        NOT NULL,      -- chronos2 | timesfm25
    context_end  timestamptz NOT NULL,      -- 00:00 of the first forecast day
    q10          real[]      NOT NULL,      -- 672 frames of 15 min
    q50          real[]      NOT NULL,
    q90          real[]      NOT NULL,
    context_days int         NOT NULL,      -- valid days in the context
    issued_at    timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (company_id, series, model, context_end)
);
ALTER TABLE ai.model_forecast OWNER TO ai_writer;
REVOKE ALL ON ai.model_forecast FROM be_reader;
