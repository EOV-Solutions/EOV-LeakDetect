# Rà soát phần AI cho mục tiêu "app thấy được phần bất thường" (21/12/2026)

> **Bản rà soát ngày 21/12, trước rules8.** Tình trạng hiện tại: [README](../../README.md).

Mục tiêu: với mỗi đồng hồ (lưu lượng, áp lực) và mỗi DMA (vào − ra), app vẽ được số đo, đường bình thường và dải, ngưỡng cố định, chấm đỏ. Trước hết là 34-DMA1, rồi đến Ô 44. Chạy lại quá khứ (26/11–16/12) và chạy thật theo hợp đồng 1.1.

Xếp theo mức độ: **Cao** = sai số liệu hoặc sai hợp đồng. **Vừa** = app dùng khó hoặc tốn tài nguyên. **Thấp** = nên làm gọn.

## 1. Đã sửa

| Mức | Chỗ | Vấn đề | Đã làm |
|---|---|---|---|
| Cao | `series_engine.py:199` | Đêm vẫn được tính khi có khung bị loại (nhật ký vận hành, lỗi số) nếu còn ≥ 14 khung. Bước 3.1 yêu cầu bỏ cả đêm | Đêm có bất kỳ khung bị loại nào thì không dùng để học, cũng không dùng để xét |
| Cao | `series_engine.py:109` `_learn_bounds` | Đường tham chiếu sau khi đóng "không thấy rò" lại bị cắt theo mốc học mới, nên không có giá trị (test đóng sự kiện hỏng) | Đường tham chiếu học từ trước sự kiện, không theo mốc học mới |
| Vừa | `run_pipeline.py:379` `_write_profiles` | Mỗi lần chạy xoá rồi ghi lại 96 dòng cho mỗi chuỗi. Sau 2.016 lần chạy, bảng 5.664 dòng chiếm 17 MB, phần lớn là dòng chết | Chỉ ghi lại khi dải của ngày thật sự đổi. Dải của ngày D học từ các ngày trước D, nên thường chỉ ghi một lần mỗi ngày |
| Vừa | `run_pipeline.py:235` | Áp lực BD75 (81087) vẫn được đưa vào luật báo | Chỉ hiển thị, không dùng để báo (`pressure_display_only` trong `ai.method`) |
| Thấp | `ingest/load_dev_readings.py` (docstring) | Ghi "cuối khung + 5 phút", code dùng "đầu khung + 20 phút" | Sửa lời ghi |

## 2. Đã kiểm, đúng

- **Không dùng số tương lai.** Số đo lọc theo `received_at ≤ lúc chạy`. Bảng đồng hồ – DMA lọc theo `valid_from`. Nhật ký vận hành lọc theo `recorded_at` và `start_at` (`app_views.py` dòng 21–76). Dải của ngày D chỉ học từ các ngày trước D.
- **Đổi sơ đồ 01/12.** 70301 và 70401 (DMA 44.3, 44.4) học lại từ 02/12, đúng như bản phân tích (dải có từ 09/12). DMA 44.1 không đổi mốc, cũng giống phân tích.
- **Số khớp với phân tích bước 2.2.** Sau khi chạy lại đủ 2.016 lần, `band_crosscheck` so với `reports/buoc2-2/dai_15p_*.csv`. Ở mọi khung mà cả hai bên cùng có dải, `normal`, `lower`, `upper`, tâm ngưỡng cố định và chấm đỏ đều trùng, lệch 0. Có 11 chuỗi, gồm 34-DMA1 (1.344 khung) và Ô 44 (1.248 khung). Giá trị đêm cũng trùng (lệch 0).
- **Test chặn sai số liệu.** `tests/test_bands_vs_analysis.py` đưa số đo trong file phân tích vào `series_engine.compute`, rồi so dải của 11 chuỗi với file phân tích. Hiện lệch tối đa 1e-14.
- **Không ghi trùng.** `ai.series` có khoá duy nhất theo (đồng hồ hoặc DMA, đại lượng, khung, giờ). Ghi bằng upsert. Dòng không đổi thì không bị ghi lại, nên `run_id` vẫn là lần chạy đã tạo ra số đó.
- **Truy vấn của app.** Một chuỗi trong một khoảng thời gian: `WHERE company_id, meter_code|dma_id, quantity, grain, ts BETWEEN …`. Truy vấn này dùng đúng khoá `series_meter_key` hoặc `series_dma_id_key`. App không phải tính lại gì.
- **Giờ và đơn vị.** Mọi cột thời gian là `timestamptz`, phiên DB đặt múi giờ Asia/Ho_Chi_Minh. Giờ "Z" của eKMap được hiểu là giờ Việt Nam khi nạp. Lưu lượng m³/h, áp lực m (như hợp đồng).
- **Kích thước.** Mỗi ngày có khoảng 11 chuỗi × 96 khung, cộng các dòng đêm. Một năm khoảng 0,4 triệu dòng `ai.series`. Mỗi lần chạy xét lại 3 ngày nhưng chỉ ghi dòng thay đổi. Một lần chạy mất trung bình 0,54 giây, lâu nhất 0,82 giây.
- **AI chỉ ghi schema `ai`.** Chỉ những phần dùng khi phát triển mới ghi nơi khác: bảng mô phỏng app (`app_dev`), `live_feed` (đứng thay việc nền của BE), BE giả (`fake_be`). Cả ba chỉ dùng khi `AI_APP_SCHEMA=app_dev`.

## 3. Cần quyết định (không tự đoán)

| Mức | Câu hỏi |
|---|---|
| Vừa | **DMA có một đồng hồ** (34-DMA1, Ô 44, 44.2–44.4) không có dòng riêng trong `ai.series`. App phải lấy chuỗi của đồng hồ vào, qua bảng đồng hồ – DMA của app. Có nên ghi thêm dòng theo `dma_id` cho các DMA này (trùng số) để app chỉ cần một kiểu truy vấn? |
| Vừa | **Chấm đỏ trong lúc có nhật ký vận hành hoặc lỗi số.** Hiện `is_anomaly` chỉ so với dải, nên khung mất áp 02–03/12 vẫn đỏ. Có nên tắt đỏ ở những khung này, hay giữ đỏ và để app tô màu khác theo `event_code`? |
| Vừa | **`ai.normal_profile` mỗi ngày chỉ có một loại ngày** (loại của ngày đó: WEEKDAY, WEEKEND, hoặc ALL với BD75). App có cần cả hai đường thứ thường và cuối tuần cùng lúc không? |
| Thấp | **Áp lực 81087 trung bình 2,6** (Kim Nỗ khoảng 20). Đơn vị là m hay bar? Hiện chỉ hiển thị, không dùng để báo. |
| Thấp | **`ai.normal_profile` chưa có khoá duy nhất.** Hiện không bị trùng vì các lần chạy không chồng nhau, xoá và ghi trong cùng một giao dịch. Có muốn thêm migration 004 với khoá duy nhất (chuỗi, `valid_from`, `slot_start`) không? |
| Thấp | **Dải 3 ngày gần nhất có thể đổi khi số đến muộn hoặc nhật ký vận hành được ghi muộn** (hợp đồng cho xét lại 3 ngày). App nên đọc lại theo `run_id` hoặc `seq`, không nên giữ bản cũ. |
| Thấp | **Ngày mất số dài** (70401 sau 11/12 14:45): `ai.series` vẫn có dải nhưng không có số đo. Như vậy có ổn cho biểu đồ không? |

## 4. Có thể làm gọn sau (không chặn bước 1)

- Phần sự kiện (`event_rules.py`, `event_lifecycle.py`, `data_quality.py`) còn là luật TẠM. Khoảng 500 dòng sẽ được thay bằng luật bước 3.1–3.4. Bước 1 không cần phần này.
- `ref_normal` (đường tham chiếu sau khi đóng) chưa cần cho bước 1.
