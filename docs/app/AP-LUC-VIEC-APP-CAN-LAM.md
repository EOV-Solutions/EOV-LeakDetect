# Áp lực: việc đội app cần làm

| | |
|---|---|
| Ngày | 22/12/2026 |
| Người gửi | Đội AI |
| Mục đích | Hiện áp lực của từng đồng hồ tổng giống như đang hiện lưu lượng |

## 1. Tóm tắt

**Số liệu đã có đủ trên DB, app chỉ cần đọc và vẽ.** Trong tab **Phân tích** của đồng hồ tổng, thêm hai phần dưới các biểu đồ lưu lượng:

1. **Áp lực:** biểu đồ theo thời gian.
2. **Áp lực theo khung giờ:** biểu đồ một ngày và bảng.

Dùng lại được các thành phần của lưu lượng. Chỉ đổi điều kiện đọc thành `quantity = 'pressure'`, đơn vị thành m.

## 2. Khác gì so với lưu lượng

| | Lưu lượng | Áp lực |
|---|---|---|
| Đơn vị | m³/h | m |
| Đọc theo | `meter_code` hoặc `dma_id` | **Chỉ `meter_code`** |
| Màn hình | Vùng DMA và đồng hồ tổng | Chỉ đồng hồ tổng |
| Biểu đồ ban đêm (`grain = 'night'`) | Có | Không có |
| Vệt "Thời gian nghi rò rỉ" | Có | Không có, `event_code` luôn trống |
| Tạo cảnh báo | Theo `ai.event_version` | **Không.** Điểm bất thường của áp lực chỉ để xem |

Áp lực không cộng trừ giữa các đồng hồ được, nên vùng DMA không có áp lực chung.

## 3. Biểu đồ áp lực theo thời gian

```sql
SELECT ts, value, normal, lower, upper, fixed_lower, fixed_upper, is_anomaly, enough_data
FROM ai.series
WHERE company_id = 'ce7b4808-94b8-4d04-80ba-d88a01f82c87'
  AND meter_code = '70201' AND quantity = 'pressure' AND grain = '15m'
  AND ts >= '2026-12-16 00:00+07' AND ts < '2026-12-17 00:00+07'
ORDER BY ts;
```

| Trên biểu đồ | Cột |
|---|---|
| Áp lực thực tế | `value`. Trống thì để đứt nét |
| Mức bình thường | `normal` |
| Khoảng bình thường | Vùng tô giữa `lower` và `upper` |
| Ngưỡng cố định | `fixed_lower`, `fixed_upper` |
| Điểm bất thường | `is_anomaly = true`, cao hoặc thấp |
| Thiếu dữ liệu | Như biểu đồ lưu lượng |

- **Trục dọc co theo số liệu, không bắt đầu từ 0.** Áp lực ở Kim Nỗ quanh 20 m và chỉ dao động khoảng 1–2 m, vẽ từ 0 thì đường gần như phẳng.
- **Đặt ngay dưới biểu đồ lưu lượng, dùng chung khoảng thời gian.** Lưu lượng tăng cùng lúc áp lực giảm là dấu hiệu đáng chú ý, người xem cần thấy hai đường thẳng hàng theo giờ.

## 4. Áp lực theo khung giờ

```sql
SELECT period, period_name, period_start, period_end, normal, lower, upper, value,
       deviation_pct, anomaly_minutes, status, note
FROM ai.period_summary
WHERE company_id = 'ce7b4808-94b8-4d04-80ba-d88a01f82c87'
  AND meter_code = '70201' AND quantity = 'pressure'
  AND period_start >= '2026-12-16 00:00+07' AND period_start < '2026-12-17 00:00+07'
ORDER BY period_start;
```

- Cột, trạng thái, tên khung giờ và quy ước ô trống **giống hệt** bảng lưu lượng.
- **Mọi câu đọc `ai.period_summary` phải có điều kiện `quantity`.** Từ nay mỗi đồng hồ có hai dòng cho một khung giờ: một của lưu lượng, một của áp lực.
- Biểu đồ một ngày dùng lại kiểu hai thanh ngày, đêm và cao điểm như lưu lượng.
- Tên cột trong bảng: "Khung giờ", "Khoảng bình thường", "Mức bình thường (m)", "Áp lực thực tế (m)", "Chênh lệch", "Thời gian bất thường".

## 5. Số mẫu để kiểm tra

**Biểu đồ, 15 phút (m):**

| Đồng hồ | Lúc | Thực tế | Bình thường | Khoảng bình thường | Ngưỡng cố định | Điểm bất thường |
|---|---|---|---|---|---|---|
| 70201 | 16/12 18:00 | 19,85 | 19,11 | 17,91 – 20,31 | 18,03 – 20,34 | không |
| 70201 | 03/12 01:00 | 7,56 | 20,56 | 19,26 – 21,86 | 19,38 – 21,86 | có |
| 70101 | 16/12 03:00 | 22,08 | 21,55 | 20,19 – 22,91 | 19,90 – 22,44 | không |
| 81087 | 16/12 12:00 | 1,08 | 1,06 | 0,00 – 2,21 | 0,25 – 2,66 | không |

**Bảng khung giờ, đồng hồ 70201, ngày 16/12 (m):**

| Khung giờ | Bình thường | Khoảng bình thường | Thực tế | Chênh lệch | Phút bất thường | `status` |
|---|---|---|---|---|---|---|
| Ban đêm 01:00 | 20,88 | 19,57 – 22,20 | 21,38 | +2,4% | 0 | `NORMAL` |
| Cao điểm ngày 05:00 | 20,07 | 18,80 – 21,33 | 20,63 | +2,8% | 0 | `NORMAL` |
| Ban ngày 09:00 | 20,50 | 19,20 – 21,79 | 20,92 | +2,1% | 0 | `NORMAL` |
| Cao điểm đêm 17:00 | 19,43 | 18,21 – 20,65 | 20,18 | +3,9% | 0 | `NORMAL` |
| Ban đêm 22:00 | 20,43 | 19,14 – 21,71 | trống | trống | 0 | `INSUFFICIENT` |

**Ngày nên mở để thử:**
- **03/12, đồng hồ 70201 hoặc 70101:** áp lực giảm mạnh, khung 01:00 có `status = 'EXCLUDED'`, `note` là "Áp lực giảm do nguồn cấp".
- **04/12, đồng hồ 81087:** có cả khung `HIGH` (06:15) và `LOW` (22:15).

## 6. Danh sách việc

| # | Việc | Bắt buộc |
|---|---|---|
| 1 | Kiểm tra mọi câu đọc `ai.period_summary` và `ai.normal_profile` đã lọc `quantity` | Có |
| 2 | Thêm biểu đồ "Áp lực" vào tab Phân tích của đồng hồ tổng | Có |
| 3 | Thêm "Áp lực theo khung giờ": biểu đồ một ngày và bảng | Có |
| 4 | Không tạo cảnh báo và không đổi màu vùng DMA theo áp lực | Có |
| 5 | Hiện hai chữ số thập phân, theo `SO-THAP-PHAN.md` | Có |
| 6 | Trên màn hình vùng DMA, thêm lối mở nhanh sang áp lực của đồng hồ vào | Nên có |

Cần Hawacom xác nhận: đơn vị áp lực của đồng hồ 81087 (34-DMA1). Số ở đây khoảng 2, còn Kim Nỗ khoảng 20.
