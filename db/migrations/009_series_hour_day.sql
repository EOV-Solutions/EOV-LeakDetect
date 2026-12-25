-- Hourly and daily points for the charts (asked by the app 24/12/2026): means with the normal band of that mean. Display only.
ALTER TABLE ai.series DROP CONSTRAINT IF EXISTS series_grain_check;
ALTER TABLE ai.series ADD CONSTRAINT series_grain_check CHECK (grain IN ('15m', 'night', '1h', '1d'));
