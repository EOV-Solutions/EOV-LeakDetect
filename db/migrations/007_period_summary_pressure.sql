-- Time-of-day summary for pressure too (one row per meter and period). Readers must filter on quantity.
ALTER TABLE ai.period_summary DROP CONSTRAINT IF EXISTS period_summary_quantity_check;
ALTER TABLE ai.period_summary ADD CONSTRAINT period_summary_quantity_check CHECK (quantity IN ('flow', 'pressure'));
