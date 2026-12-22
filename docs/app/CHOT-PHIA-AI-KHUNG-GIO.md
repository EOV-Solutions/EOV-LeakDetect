# Chốt phía AI: bảng khung giờ, thuật ngữ và sự kiện 05/12

| | |
|---|---|
| Ngày | 22/12/2026 |
| Người gửi | Đội AI |
| Trả lời cho | `CHOT-KHUNG-GIO-VA-THUAT-NGU-GUI-DOI-AI.md` |

## 1. Tóm tắt

- **`E-20261205-0001`: chọn cách A.** Sự kiện này không còn trong DB, vùng gộp không có nghi rò rỉ nào. **Số mới đã lên DB, đội app chạy gom cảnh báo lần đầu được ngay.**
- **`ai.period_summary`:** đồng ý cả 4 điểm của đội app. Bảng đã có trên DB, đủ số từ 03/12. Cấu trúc ở mục 3.
- **Thuật ngữ:** đồng ý 4 chỗ app làm khác. Đội AI đề nghị đổi thêm một chữ: **"Chưa đủ ngày để học" thành "Chưa đủ dữ liệu lịch sử"**, vì "học" là từ kỹ thuật, người vận hành khó hiểu.
- **Khoảng bình thường gãy bậc lúc 05:00, 22:00:** đã sửa, khoảng này giờ rộng hẹp dần. Mức dưới không còn âm.
- **Tên khung giờ:** đổi theo ý đội app, chỉ còn ban ngày, ban đêm và hai cao điểm. Xem mục 4.
- **Mức đổi giữa ngày:** đã sửa. Mỗi ngày chỉ có một mức, kể cả 08/12 và 10/12.

## 2. Sự kiện `E-20261205-0001`

**Kết quả kiểm tra:** đây nhiều khả năng là nhu cầu cuối tuần. Lưu lượng vùng gộp (m³/h):

| Giờ | Thứ Bảy 28/11 | Chủ nhật 29/11 | Thứ Bảy 05/12 | Mức bình thường đã dùng |
|---|---|---|---|---|
| 11:00 | 43,3 | 47,2 | 53,6 | 33,5 |
| 12:00 | 43,6 | 45,5 | 47,6 | 35,4 |

Mức đã dùng thấp hơn hẳn mọi ngày cuối tuần, vì được tính chung với ngày thường. So với cuối tuần thì 05/12 không đủ lệch để thành nghi rò rỉ.

**Cách xử lý:** AI chưa có kết quả nào được app đọc (`ai_read_seq` = 0), nên đội AI đã tính lại toàn bộ và thay số, thay vì ghi thêm phiên bản `RETRACTED`. App đọc từ đầu như bình thường.

**Với vùng mới:** từ nay AI so cuối tuần với cuối tuần khi có **2 ngày** cuối tuần, thay vì 3. AI cần ít nhất 7 ngày số mới bắt đầu đánh giá, và 7 ngày liền nhau luôn có đủ thứ Bảy, Chủ nhật. Nhờ vậy thứ Bảy đầu tiên không còn bị so với ngày thường. Khi mới có 2 ngày cuối tuần, lưu lượng phải cao hơn cả mức cuối tuần lẫn mức chung mọi ngày thì mới tính là nghi rò rỉ.

## 3. `ai.period_summary`

| Cột | Kiểu | Ghi chú |
|---|---|---|
| `company_id` | uuid | |
| `meter_code` / `dma_id` | text / uuid | Đúng một trong hai có giá trị, như `ai.series` |
| `quantity` | text | `flow` hoặc `pressure`. Luôn lọc theo cột này |
| `period` | text | Cùng mã với `ai.normal_profile.period` |
| `period_name` | text | Tên để hiện thẳng, luôn có |
| `period_start`, `period_end` | timestamptz | `period_end` là lúc khung kết thúc, ví dụ 05:00 |
| `normal`, `lower`, `upper` | double precision | Của trung bình cả khung, m³/h |
| `value` | double precision | Lưu lượng trung bình thực tế, m³/h |
| `deviation_pct` | double precision | Ví dụ 44,3 nghĩa là +44,3% |
| `anomaly_minutes` | int | Luôn có, bằng 0 khi không có điểm bất thường |
| `status` | text | `NORMAL`, `HIGH`, `LOW`, `INSUFFICIENT`, `EXCLUDED` |
| `note` | text | Chỉ có khi `EXCLUDED` |
| `run_id` | bigint | Lần chạy ghi dòng này gần nhất |

**Mỗi khung một dòng,** khoá là `company_id`, `meter_code` hoặc `dma_id`, `quantity`, `period_start`. Số về muộn thì ghi đè.

**Cột nào có giá trị:**

| `status` | `value` | `normal`, `lower`, `upper` | `deviation_pct` | Hiện |
|---|---|---|---|---|
| `NORMAL`, `HIGH`, `LOW` | có | có | có | Bình thường, Cao, Thấp |
| `INSUFFICIENT`, thiếu hơn 25% số đo | **trống** | có hoặc trống | trống | Thiếu số đo |
| `INSUFFICIENT`, chưa đủ ít nhất 7 ngày trước đó để so sánh | có | **trống** | trống | Chưa đủ dữ liệu lịch sử |
| `EXCLUDED` | có | có hoặc trống | trống | Không đánh giá, kèm `note` |

Nếu `value` và `normal` cùng trống thì hiện "Thiếu số đo".

**`note` có ba câu:** "Trùng thao tác vận hành", "Áp lực giảm do nguồn cấp", "Số liệu bị lỗi".

**Khung qua nửa đêm** thuộc ngày bắt đầu: khung 22:00–01:00, và khung 22:15–06:15 của 34-DMA1.

**Ví dụ đọc các khung giờ của một ngày:**

```sql
SELECT period_name, period_start, period_end, normal, lower, upper, value,
       deviation_pct, anomaly_minutes, status, note
FROM ai.period_summary
WHERE company_id = 'ce7b4808-94b8-4d04-80ba-d88a01f82c87'
  AND meter_code = '70201' AND quantity = 'flow'
  AND period_start >= '2026-12-16 00:00+07' AND period_start < '2026-12-17 00:00+07'
ORDER BY period_start;
```

Kết quả của câu trên (m³/h):

| Khung giờ | Bình thường | Khoảng bình thường | Thực tế | Chênh lệch | Phút bất thường | `status` |
|---|---|---|---|---|---|---|
| Ban đêm 01:00 | 7,7 | 4,6 – 10,7 | 11,05 | +44,3% | 150 | `HIGH` |
| Cao điểm ngày 05:00 | 25,7 | 12,6 – 38,9 | 23,19 | -9,9% | 0 | `NORMAL` |
| Ban ngày 09:00 | 24,9 | 15,5 – 34,4 | 25,42 | +2,0% | 0 | `NORMAL` |
| Cao điểm đêm 17:00 | 36,0 | 27,7 – 44,4 | 33,58 | -6,8% | 0 | `NORMAL` |
| Ban đêm 22:00 | 17,0 | 11,9 – 22,1 | trống | trống | 0 | `INSUFFICIENT` |

Bảng này chỉ để hiển thị. Cảnh báo vẫn chỉ lấy từ `ai.event_version`: một khung `HIGH` chưa chắc là nghi rò rỉ.

**`ai.normal_profile`** có thêm cột `period_name`, cùng tên với bảng trên.

## 4. Tên khung giờ

Hai phần chính là ban ngày và ban đêm, mỗi phần có một cao điểm nằm bên trong:

| Phần chính | `period` | `period_name` | Kim Nỗ | 34-DMA1 |
|---|---|---|---|---|
| Ban ngày | `MORNING_PEAK` | Cao điểm ngày | 05:00–09:00 | 06:15–10:15 |
| | `DAY` | Ban ngày | 09:00–17:00 | 10:15–16:15 |
| Ban đêm | `EVENING_PEAK` | Cao điểm đêm | 17:00–22:00 | 16:15–22:15 |
| | `LATE` | Ban đêm | 22:00–01:00 | không có |
| | `NIGHT` | Ban đêm | 01:00–05:00 | 22:15–06:15 |

- **Biểu đồ:** thanh trên tô hai phần ngày và đêm, thanh dưới chỉ tô hai đoạn cao điểm.
- **Bảng:** giữ đủ các dòng, luôn kèm giờ, vì có hai dòng cùng tên "Ban đêm". Phân biệt dòng theo `period` hoặc `period_start`, không theo tên.
- **Giữ riêng dòng 01:00–05:00.** Đây là lúc ít người dùng nước nhất nên dễ thấy rò rỉ nhất. Biểu đồ "Lưu lượng ban đêm" vẫn là số của 01:00–05:00, nên ghi kèm giờ.
- **Giờ lấy từ DB, không ghi cứng.** Mốc hiện tại đặt theo số đo, chờ Hawacom xác nhận.

**Đề nghị thêm về chữ trên màn hình:** "Cao +44%" nên viết "Cao hơn 44%". "Khoảng bình thường" nên viết "Khoảng dao động bình thường".

## 5. Số mới trên DB, app cần để ý

- `seq` và `run_id` tiếp tục tăng, từ 6058. `seq` mới nhất là 8077. App đang có mốc 0 nên đọc từ đầu, không phải sửa gì.
- **Sự kiện đang có:** `E-20261211-0001` (`LEAK`, DMA 44.2), `E-20261202-0001` và `E-20261202-0002` (`EXPLAINED`), `E-20261217-0001` và `E-20261217-0002` (`DATA_ERROR`). Chỉ `E-20261205-0001` bị bỏ, các mã khác giữ nguyên.
- Vùng gộp và DMA 44.2 đang là "Thiếu dữ liệu", vì đồng hồ tổng 70201 mất tín hiệu từ 23:00 16/12.
- `ai.method` có phiên bản mới `hn-2026.12.22-rules4`, tên và mô tả luật theo bảng thuật ngữ chung.
- Vì tính lại toàn bộ, câu `note` của **mọi** sự kiện đều theo câu chữ mới, không còn câu cũ.
