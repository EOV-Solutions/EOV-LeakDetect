# Chạy thử trọn luồng: app nạp số, gọi AI, nhận kết quả

| | |
|---|---|
| Ngày | 22/12/2026 |
| Người gửi | Đội AI |
| Mục đích | Chạy lại dữ liệu cũ như đang chạy thật, vì eKMap chưa có số mới |

## 1. Tóm tắt

**Quay hệ thống về cuối ngày 10/12, rồi nạp lại số từ 00:00 ngày 11/12, mỗi lần một khung 15 phút.** Lúc 04:45 ngày 11/12, AI sẽ mở một nghi rò ở DMA 44.2. Từ đó thử tiếp phần cảnh báo, giao việc và đóng.

**Hai bên phải cùng quay lại.** App chỉ xóa số đo thì AI không chạy, vì các mốc cũ đã được phân tích: gọi `notify` sẽ nhận `202` kèm `run_id` cũ và không có tin `run-finished`.

```
App nạp số một khung ──► POST /ai/v1/notify ──► AI trả 202 và run_id ngay
                                                   │ phân tích, dưới 2 giây
App đọc ai.run, ai.event_version theo seq ◄── POST {BE}/api/ai/run-finished
        │
        └─► tạo cảnh báo ──► giao việc ──► báo đã sửa ──► đóng ──► lần chạy sau AI kết thúc sự kiện
```

## 2. Chuẩn bị

| # | Việc | Bên |
|---|---|---|
| 1 | Gửi địa chỉ và khoá của cổng `run-finished`. Địa chỉ phải gọi được từ máy `10.0.0.73` | App |
| 2 | Hẹn giờ. Trong lúc thử, biểu đồ chỉ có số tới đoạn đã nạp | Hai bên |
| 3 | Dừng việc nền lấy số và gọi AI | App |
| 4 | Sao lưu DB, đưa kết quả AI về cuối ngày 10/12 cho 5 DMA hiện có, đặt địa chỉ `run-finished`, rồi báo app | AI |
| 5 | Cất số đo từ 11/12 và quay các mốc của app, theo mục 3 | App |

Chưa có cổng `run-finished` thì vẫn thử được: sau mỗi lần gọi, BE đọc `ai.run` theo `seq`.

## 3. App quay lại cuối ngày 10/12

Chạy **sau khi đội AI báo đã xong bước 4**. Số đo được cất sang bảng tạm để nạp lại, không mất.

```sql
BEGIN;
CREATE TABLE app.test_readings AS
  SELECT * FROM app.bulk_meter_scada WHERE measured_at >= '2026-12-11 00:00+07';   -- 2.892 dòng
DELETE FROM app.bulk_meter_scada WHERE measured_at >= '2026-12-11 00:00+07';
UPDATE app.companies c
   SET ai_read_seq = 0, ai_read_at = NULL, ai_notified_until = NULL,
       readings_until = (SELECT max(measured_at) FROM app.bulk_meter_scada b WHERE b.company_id = c.company_id)
 WHERE company_id = 'ce7b4808-94b8-4d04-80ba-d88a01f82c87';
UPDATE app.meters m
   SET last_reading_at = (SELECT max(measured_at) FROM app.bulk_meter_scada b
                          WHERE b.company_id = m.company_id AND b.meter_code = m.meter_code)
 WHERE company_id = 'ce7b4808-94b8-4d04-80ba-d88a01f82c87';
COMMIT;
```

Chọn mốc khác 11/12 00:00 thì thay ngày ở các câu lệnh trong file này, và báo mốc đó cho đội AI trước (xem `GIAO-TIEP-APP-AI-KHI-TEST.md`).

Nếu đã có cảnh báo, sự kiện từ lần thử trước thì xoá ở phía app trước khi thử lại.

## 4. Chạy từng khung

Lặp cho T = `2026-12-11 00:00+07`, `00:15`, `00:30`…

**Bước 1. Nạp số của khung T.** `received_at` để mặc định là giờ hiện tại, như khi chạy thật.

```sql
INSERT INTO app.bulk_meter_scada
       (company_id, meter_code, measured_at, flow_fwd, flow_rev, vol_fwd, vol_rev, pressure)
SELECT company_id, meter_code, measured_at, flow_fwd, flow_rev, vol_fwd, vol_rev, pressure
FROM app.test_readings
WHERE measured_at >= :T AND measured_at < :T + interval '15 minutes'
ON CONFLICT DO NOTHING;
```

**Bước 2. Gọi AI** sau khi đã commit, với `data_until` = T, tức **đầu** khung vừa nạp:

```bash
curl -X POST http://10.0.0.73:8090/ai/v1/notify \
  -H "X-API-KEY: <khoá>" -H "Content-Type: application/json" \
  -d '{"company_id":"ce7b4808-94b8-4d04-80ba-d88a01f82c87","data_until":"2026-12-11T00:00:00+07:00"}'
```

Trả ngay `202` với `{"run_id": …, "accepted": true}`.

**Bước 3. Chờ `run-finished`** có đúng `run_id` đó, rồi mới sang khung sau. Gọi liên tiếp không chờ thì AI gộp nhiều mốc thành một lần chạy, đúng như hợp đồng mục 2.1.

**Bước 4. BE đọc kết quả** theo hợp đồng mục 2.3: `ai.run` có `seq` lớn hơn `ai_read_seq`, rồi `ai.event_version` theo `run_id`. Lần đọc đầu có cả các sự kiện trước 11/12: 4 sự kiện `EXPLAINED` đã kết thúc (không tạo cảnh báo) và nghi rò `E-20261206-0001` ở DMA 44.1 đang đề nghị đóng (có tạo cảnh báo).

Nên thử bằng chính việc nền của BE. Các câu lệnh trên để thử tay hoặc khi việc nền chưa đọc được dữ liệu cũ.

## 5. Kết quả phải ra

Đội AI đã chạy thử trọn đoạn này trên một bản sao DB, qua đúng các bước trên.

| T | Kết quả | App phải làm |
|---|---|---|
| 11/12 00:00 – 04:30 | Không có sự kiện mới | Biểu đồ dài thêm từng khung |
| **11/12 04:45** | **`E-20261211-0001`, DMA 44.2, `LEAK`, `NEW`**. Bắt đầu 05/12 01:00, vượt 0,85 m³/h | Tạo cảnh báo, báo điều hành viên |
| 11/12 05:00 | Khoảng bình thường của DMA 44.2 đổi từ 06/12 tới nay, vì AI bỏ đoạn nghi rò ra khỏi mức bình thường | Đọc lại biểu đồ từ `started_at_est`, không chỉ nối thêm điểm mới |
| Từ 11/12 05:45 | Phiên bản `UPDATE` khoảng mỗi giờ | Cập nhật cảnh báo cũ, không tạo cảnh báo mới |
| 11/12 15:45 | 2 sự kiện `DATA_ERROR` ở DMA 44.1 và 44.4: đồng hồ 70401 mất tín hiệu từ 15:00 | Không tạo cảnh báo. Hai vùng hiện "Thiếu dữ liệu" |
| Khoảng cuối 14/12 trở đi | `status = 'PARTIAL'`: DMA 44.1 và 44.4 không còn số đo | Vẫn đọc kết quả của các DMA khác |
| Khoảng 23:45 ngày 16/12 | 2 sự kiện `DATA_ERROR` ở DMA 44.1 và 44.2: đồng hồ 70201 mất tín hiệu từ 23:00 | Không tạo cảnh báo |

Chạy 24 khung đầu là đủ thấy nghi rò mở và cập nhật. Mỗi khung mất khoảng 1 giây, cả ngày 11/12 khoảng 2 phút. Khung cuối cùng có số là 00:45 ngày 17/12.

`GET /ai/v1/health` trả `DEGRADED` trong suốt lúc thử, vì số đo là của tuần trước.

## 6. Thử đóng cảnh báo

Làm sau khung 05:45 ngày 11/12:

1. Trên app: giao đội, đội báo đã sửa xong (`fixed`), điều hành viên đóng với lý do `REPAIRED`.
2. Kiểm tra `app.v_ai_closures` có dòng của cảnh báo, `event_codes` chứa `E-20261211-0001`, và có `closed_at`.
3. Nạp khung kế tiếp và gọi AI.
4. AI ghi phiên bản mới: `change_reason = 'ENDED_BY_CLOSURE'`, `status = 'ENDED'`. App đánh dấu lần nghi rò đã kết thúc.

- **Dùng lý do `REPAIRED`.** Các lý do "không phải rò" khiến AI học lại mức bình thường từ lúc đóng, nên biểu đồ DMA 44.2 không có khoảng bình thường trong phần thử còn lại.
- **Giờ đóng là giờ thật hôm nay, còn số đo là của 11/12.** Vì vậy sau khi đóng, AI không mở nghi rò mới ở DMA 44.2 cho tới hết lần thử. Muốn thử lại từ đầu thì làm mục 8.

## 7. Các tình huống nên thử thêm

| Tình huống | Cách thử | Kết quả đúng |
|---|---|---|
| Gọi trùng | Gửi lại đúng mốc vừa xong | `202`, `run_id` cũ, không có `run-finished` mới |
| Sai khoá | Đổi `X-API-KEY` | `401` |
| Mất kết nối rồi nạp bù | Nạp 3 giờ số một lúc, gọi một lần với mốc cuối | Một lần chạy, đủ 3 giờ trên biểu đồ |
| BE tắt lúc AI báo | Tắt cổng `run-finished`, chạy 2 khung, bật lại | AI thử gửi 3 lần, cách 30 giây. BE đọc theo `seq` thì không mất kết quả |
| Đồng hồ mất số | Bỏ qua các dòng của một đồng hồ trong 2 giờ. Không ghi 0 | Có sự kiện `DATA_ERROR`, không có nghi rò |

## 8. Kết thúc hoặc thử lại

**Kết thúc:** nạp hết phần còn lại một lần rồi gọi AI với mốc 00:45 ngày 17/12. Kiểm tra đủ số rồi xoá bảng tạm.

```sql
INSERT INTO app.bulk_meter_scada SELECT * FROM app.test_readings ON CONFLICT DO NOTHING;
SELECT count(*) FROM app.bulk_meter_scada WHERE measured_at >= '2026-12-11 00:00+07';   -- 2.892
DROP TABLE app.test_readings;
```

Nạp một lần thì AI chỉ tính lại 3 ngày cuối, nên các ngày ở giữa sẽ trống. Báo đội AI để đưa lại kết quả đầy đủ.

**Thử lại từ đầu:** báo đội AI đưa kết quả về cuối ngày 10/12 một lần nữa, rồi app nạp lại hết số vào bảng gốc, xoá bảng tạm, và làm lại từ mục 3.
