-- Ids agreed with the app team (21/12/2026, "tra-loi-doi-ai-ma-dinh-danh"):
-- company_id and DMA ids are app-issued uuids that never change; names stay display-only in schema app.
-- meter_code (= eKMap device_key), event_code, run_id, seq stay as they are.
SET search_path = ai;

DROP VIEW IF EXISTS v_event;

ALTER TABLE method        ALTER COLUMN company_id TYPE uuid USING company_id::uuid;
ALTER TABLE run           ALTER COLUMN company_id TYPE uuid USING company_id::uuid;
ALTER TABLE seq_counter   ALTER COLUMN company_id TYPE uuid USING company_id::uuid;

ALTER TABLE event_version ALTER COLUMN company_id TYPE uuid USING company_id::uuid;
ALTER TABLE event_version RENAME COLUMN dma_code TO dma_id;
ALTER TABLE event_version ALTER COLUMN dma_id TYPE uuid USING dma_id::uuid;
ALTER INDEX event_version_dma RENAME TO event_version_dma_id;

ALTER TABLE series        ALTER COLUMN company_id TYPE uuid USING company_id::uuid;
ALTER TABLE series        RENAME COLUMN dma_code TO dma_id;
ALTER TABLE series        ALTER COLUMN dma_id TYPE uuid USING dma_id::uuid;
ALTER INDEX series_dma_key RENAME TO series_dma_id_key;

ALTER TABLE normal_profile ALTER COLUMN company_id TYPE uuid USING company_id::uuid;
ALTER TABLE normal_profile RENAME COLUMN dma_code TO dma_id;
ALTER TABLE normal_profile ALTER COLUMN dma_id TYPE uuid USING dma_id::uuid;
ALTER INDEX normal_profile_dma RENAME TO normal_profile_dma_id;

ALTER TABLE dma_status    ALTER COLUMN company_id TYPE uuid USING company_id::uuid;
ALTER TABLE dma_status    RENAME COLUMN dma_code TO dma_id;
ALTER TABLE dma_status    ALTER COLUMN dma_id TYPE uuid USING dma_id::uuid;

-- run.dma_failed entries become {dma_id, error}
COMMENT ON COLUMN run.dma_failed IS '[{dma_id, error: NO_DATA|MAPPING_INVALID|INTERNAL}]';

CREATE VIEW v_event AS
SELECT DISTINCT ON (company_id, event_code) *
FROM event_version
ORDER BY company_id, event_code, version DESC;
GRANT SELECT ON v_event TO be_reader;

-- event_version is append-only: one row per change, never updated or deleted (contract §4.2).
REVOKE UPDATE, DELETE, TRUNCATE ON event_version FROM ai_writer;
CREATE OR REPLACE FUNCTION event_version_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'ai.event_version is append-only: add a new version instead of %', TG_OP;
END $$;
DROP TRIGGER IF EXISTS event_version_append_only ON event_version;
CREATE TRIGGER event_version_append_only BEFORE UPDATE OR DELETE ON event_version
    FOR EACH ROW EXECUTE FUNCTION event_version_append_only();

-- same owner whether applied by the superuser (fresh volume) or by ai_writer
ALTER VIEW v_event OWNER TO ai_writer;
ALTER FUNCTION event_version_append_only() OWNER TO ai_writer;
