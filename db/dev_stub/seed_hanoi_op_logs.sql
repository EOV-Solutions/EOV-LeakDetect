-- DEV ONLY. Known Hà Nội operations as app_dev.v_ai_op_logs rows (stand-in until Hawacom's op logs arrive).
-- Source: docs/phan-tich/buoc-1-hieu-du-lieu.md §5 (supply-pressure losses not yet confirmed by Hawacom).
-- recorded_at is a guess of when an operator would have logged it, so replay sees them "as known then":
--   scheme change 01/12: planned, logged the afternoon before;
--   supply losses: logged 30 min after the start; 02/12 first with an expected end 06:00, extended at 06:30.
SET ROLE ai_writer;
DELETE FROM app_dev.v_ai_op_logs WHERE company_id = 'ce7b4808-94b8-4d04-80ba-d88a01f82c87';
INSERT INTO app_dev.v_ai_op_logs (company_id, op_log_id, version, dma_id, meter_code, op_type, start_at, end_at, recorded_at)
SELECT 'ce7b4808-94b8-4d04-80ba-d88a01f82c87'::uuid, o::uuid, v, d::uuid, NULL, t, s::timestamptz, e::timestamptz, r::timestamptz
FROM (VALUES
  ('0d9f7fdc-815e-5621-9c2c-b01ad2f1e5f2', 1, 'Mất áp từ nguồn', '2026-11-17 01:00+07', '2026-11-17 06:00+07', '2026-11-17 01:30+07'),
  ('486df9c8-dd8f-5a82-8982-083f02dbb3ad', 1, 'Đổi sơ đồ cấp Đông/Đoài', '2026-12-01 00:00+07', '2026-12-02 00:00+07', '2026-11-30 16:00+07'),
  ('e2802b39-bdfc-5788-9d04-73a53c4a508c', 1, 'Mất áp từ nguồn', '2026-12-02 22:00+07', '2026-12-03 06:00+07', '2026-12-02 22:30+07'),
  ('e2802b39-bdfc-5788-9d04-73a53c4a508c', 2, 'Mất áp từ nguồn', '2026-12-02 22:00+07', '2026-12-03 09:00+07', '2026-12-03 06:30+07')
) AS ol(o, v, t, s, e, r)
CROSS JOIN (VALUES  -- every Kim Nỗ zone: Ô 44, DMA 44.1–44.4
  ('218a957b-349f-4029-9ed4-0699ef6ff453'), ('0ac3bbb3-a231-44fc-8b20-bc7c695445f3'),
  ('87869270-acc5-4b05-9c97-2d2d8ac784d5'), ('6135e24d-cb8c-45f8-8470-538530abb5ca'),
  ('3652e898-5fcd-4836-9ea7-bc21534d2977')
) AS z(d);
RESET ROLE;
