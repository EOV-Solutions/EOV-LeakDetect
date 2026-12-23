-- A mark whose run FAILED may run again, under a new run_id; at most one run per mark that did not fail.
DROP INDEX IF EXISTS ai.run_detect_once;
CREATE UNIQUE INDEX run_detect_once ON ai.run (company_id, data_until) WHERE kind = 'DETECT' AND status <> 'FAILED';
