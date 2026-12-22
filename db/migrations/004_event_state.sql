-- Working memory of open events (frozen baseline of the night rule, quantity of a data error). Internal to the AI:
-- not part of the contract, the BE cannot read it.
CREATE TABLE IF NOT EXISTS ai.event_state (
    company_id  uuid  NOT NULL,
    event_code  text  NOT NULL,
    state       jsonb NOT NULL,
    PRIMARY KEY (company_id, event_code)
);
ALTER TABLE ai.event_state OWNER TO ai_writer;
REVOKE ALL ON ai.event_state FROM be_reader;
