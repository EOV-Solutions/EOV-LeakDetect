-- DEV ONLY. Meter → DMA rows for the Hà Nội pilot, as checked on 21/12/2026 (docs/app/GUI-DOI-APP.md §5).
-- company_id / dma_id: uuids proposed to the app team (app issues them; replace here if app sends others).
-- meter_code = eKMap device_key (= logger id). dma_name = maDMA / maO on Hawacom GIS (display only).
SET ROLE ai_writer;
DELETE FROM app_dev.v_ai_meter_dma WHERE company_id = 'ce7b4808-94b8-4d04-80ba-d88a01f82c87';
INSERT INTO app_dev.v_ai_meter_dma (company_id, meter_code, dma_id, dma_name, enterprise_code, sign, valid_from, valid_to, meter_name)
SELECT 'ce7b4808-94b8-4d04-80ba-d88a01f82c87'::uuid, m, d::uuid, n, e, s, f::timestamptz, NULL, mn FROM (VALUES
 -- Ô 34: one inlet
 ('81087', 'f009ce97-452d-43f2-aef3-2b731d87f745', '34-DMA1',  '08',  1, '2026-10-01 00:00+07', 'BD75 - Ngõ 75 Yên Phụ'),
 -- Ô 44 (Kim Nỗ): Tổng cấp feeds the whole ô
 ('70101', '218a957b-349f-4029-9ed4-0699ef6ff453', 'Ô 44',     '09',  1, '2026-10-01 00:00+07', 'Tổng cấp Kim Nỗ'),
 ('70201', '87869270-acc5-4b05-9c97-2d2d8ac784d5', 'DMA 44.2', '09',  1, '2026-10-01 00:00+07', 'Thôn Thọ Đa - Bắc'),
 -- Before 01/12 09:00 Thôn Đông also fed DMA 44.4 (Đoài meter at 0) → 44.3 and 44.4 measurable only from then
 ('70301', '6135e24d-cb8c-45f8-8470-538530abb5ca', 'DMA 44.3', '09',  1, '2026-12-01 09:00+07', 'Thôn Đông'),
 ('70401', '3652e898-5fcd-4836-9ea7-bc21534d2977', 'DMA 44.4', '09',  1, '2026-12-01 09:00+07', 'Thôn Đoài'),
 -- DMA 44.1 (+ unassigned customers) = in − out; holds before and after 01/12 (Đoài flow was 0 before)
 ('70101', '0ac3bbb3-a231-44fc-8b20-bc7c695445f3', 'DMA 44.1', '09',  1, '2026-10-01 00:00+07', 'Tổng cấp Kim Nỗ'),
 ('70201', '0ac3bbb3-a231-44fc-8b20-bc7c695445f3', 'DMA 44.1', '09', -1, '2026-10-01 00:00+07', 'Thôn Thọ Đa - Bắc'),
 ('70301', '0ac3bbb3-a231-44fc-8b20-bc7c695445f3', 'DMA 44.1', '09', -1, '2026-10-01 00:00+07', 'Thôn Đông'),
 ('70401', '0ac3bbb3-a231-44fc-8b20-bc7c695445f3', 'DMA 44.1', '09', -1, '2026-10-01 00:00+07', 'Thôn Đoài')
) AS v(m, d, n, e, s, f, mn);
RESET ROLE;
