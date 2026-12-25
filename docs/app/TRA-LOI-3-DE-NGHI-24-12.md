# Trả lời: chạy lại từ 11/12, khoảng theo giờ và theo ngày, giờ cao điểm

| | |
|---|---|
| Ngày | 24/12/2026 |
| Người gửi | Đội AI |
| Trả lời cho | `BO-SUNG-LUU-LUONG-70401`, `KHOANG-BINH-THUONG-THEO-GIO-NGAY`, `CAO-DIEM` |
| Cần app trả lời | Giờ chạy (mục 5) |

## 1. Tóm tắt

- **Đồng ý cả ba đề nghị.** Đội AI đã làm xong và chạy thử trên bản sao DB.
- **Gộp vào một lần cập nhật:** AI lùi về 23:45 ngày 10/12, cài bản mới, rồi app gọi lại 580 khung như đề nghị.
- Cùng lần này, **ngưỡng cố định của lưu lượng thành riêng cho từng DMA**, cả mức lẫn khung giờ (mục 4).
- Bảng, cột và cách gọi hiện có không đổi. Chỉ thêm hai loại dòng trong `ai.series` và một cổng mới.

## 2. Khoảng bình thường theo giờ và theo ngày

Ghi vào `ai.series` với `grain = '1h'` và `'1d'`, đúng như bảng ở mục 4 của app.

**Trả lời câu hỏi:**

1. **Ghi vào `ai.series` được không?** Được. Câu đọc của app dùng được ngay. Mọi câu đọc `ai.series` cần lọc theo `grain`.
2. **Theo ngày cần bao nhiêu ngày lịch sử?** Tối thiểu 7 ngày, như dòng 15 phút, nên có từ 03/12 (70301 và 70401 từ 09/12). Cuối tuần so với cuối tuần khi đã có 2 ngày cuối tuần. Khoảng này được tính lại mỗi ngày từ tối đa 28 ngày gần nhất.
3. **Khi nào chạy thử?** Ngay sau lần cập nhật ở mục 5, đủ mọi DMA, đồng hồ, cả lưu lượng và áp lực.

**Hai điểm cần để ý:**

- `enough_data = false` trong cả hai trường hợp: thiếu hơn 25% số đo (`value` trống), hoặc chưa đủ ngày lịch sử (`normal` trống).
- `value` và `normal` không tính các mốc AI đã loại vì lỗi số đo hoặc trùng thao tác vận hành.

**Số để đối chiếu, đồng hồ 70201, m³/h:**

| `grain` | `ts` | `value` | `normal` | `lower` – `upper` |
|---|---|---|---|---|
| `1d` | 06/12 | 26,54 | 23,90 | 18,13 – 29,67 |
| `1d` | 14/12 | 22,53 | 23,50 | 16,99 – 30,01 |
| `1h` | 14/12 14:00 | 19,66 | 21,15 | 10,75 – 31,55 |

Từ 03/12 đến 16/12, trung bình ngày của lưu lượng đều nằm trong khoảng bình thường ở cả 5 DMA. Nghi rò nhỏ thấy rõ nhất ở lưu lượng ban đêm, nên app vẫn tô đoạn nghi rò theo `event_code` ở kiểu xem ngày.

## 3. Giờ cao điểm

`GET http://10.0.0.73:8090/ai/v1/peaks`, tham số và cấu trúc trả về đúng như mục 3 của app, cùng khoá `X-API-KEY` với `notify`. Trả lời 31 ngày trong khoảng 0,2 giây.

**Trả lời câu hỏi:**

1. **Làm endpoint được không?** Được, như trên.
2. **Xác định thế nào?** *"Cao điểm là lúc lưu lượng cao hơn mức trung bình của ngày đó từ 20% trở lên, kéo dài ít nhất 1 giờ."* Tính riêng từng đồng hồ, từng DMA, từng ngày. Chỗ tụt dưới 1 giờ không làm tách đôi khoảng.
3. **34-DMA1?** Trả hai khoảng 06:15–10:15 và 16:15–22:15, với mã và tên riêng: `HIGH_SUPPLY`, "Giờ cấp nhiều". Hai khoảng này theo lịch cấp nước, giống nhau mọi ngày.
4. **Khi nào chạy thử?** Ngay sau lần cập nhật ở mục 5.

| `code` | `label` |
|---|---|
| `DAY_PEAK` | Cao điểm ngày |
| `NIGHT_PEAK` | Cao điểm đêm |
| `HIGH_SUPPLY` | Giờ cấp nhiều |

- Khoảng có điểm giữa từ 03:00 đến trước 15:00 là cao điểm ngày, còn lại là cao điểm đêm. Một ngày có thể có hai khoảng cao điểm ngày, ví dụ sáng và trưa.
- `skipped[].reason` có ba câu: "Thiếu số đo" (dưới 72 trên 96 mốc), "Lưu lượng gần bằng 0", "DMA chưa hoạt động".
- Ngày đang diễn ra dùng mức trung bình của ngày đủ số gần nhất. Hết ngày tính lại, nên giờ có thể xê dịch nhẹ.
- Tên khung giờ trong `ai.period_summary` vẫn theo giờ đặt sẵn, nên có thể khác vùng tô trên biểu đồ. Khi đứng cạnh nhau, bảng nên luôn ghi kèm giờ.

**Số để đối chiếu:**

| | Thứ Sáu 11/12 | Chủ nhật 13/12 |
|---|---|---|
| 70101 | 06:30–09:00, 17:00–22:00 | 07:45–12:15, 16:15–21:15 |
| 70301 | 06:30–08:45, 16:45–22:15 | 09:15–12:45, 14:30–21:15 |
| DMA 44.2 | 06:30–09:15, 17:15–21:15 | 07:30–11:45, 17:00–21:15 |

## 4. Ngưỡng cố định riêng từng DMA

Lưu lượng m³/h, tháng 12. Áp lực giữ như cũ.

| DMA | Khung giờ và ngưỡng dưới – trên |
|---|---|
| 34-DMA1 | 22:15–06:15: 3,29 – 6,78 · 06:15–10:15: 6,81 – 9,12 · 10:15–16:15: 5,29 – 6,84 · 16:15–22:15: 7,78 – 9,36 |
| DMA 44.1 | 23:30–01:00: 0,25 – 6,18 · 01:00–05:00: 0 – 3,86 · 05:00–06:30: 0 – 5,18 · 06:30–09:30: 2,62 – 10,35 · 09:30–17:00: 0,81 – 9,62 · 17:00–23:30: 2,18 – 11,66 |
| DMA 44.2 | 21:30–01:00: 6,79 – 29,91 · 01:00–05:00: 5,16 – 10,53 · 05:00–06:30: 6,81 – 25,00 · 06:30–12:30: 16,90 – 41,14 · 12:30–17:00: 13,91 – 34,71 · 17:00–21:30: 20,60 – 49,20 |
| DMA 44.3 | 22:30–01:00: 2,71 – 15,56 · 01:00–05:00: 1,89 – 4,77 · 05:00–06:30: 2,87 – 11,66 · 06:30–12:30: 8,29 – 22,70 · 12:30–17:00: 5,08 – 18,28 · 17:00–22:30: 11,09 – 27,72 |
| DMA 44.4 | 23:00–01:00: 5,36 – 16,78 · 01:00–05:00: 3,30 – 8,40 · 05:00–06:30: 5,76 – 16,84 · 06:30–17:30: 8,77 – 31,13 · 17:30–20:30: 21,93 – 38,19 · 20:30–23:00: 13,69 – 29,55 |

**App cần làm:** vẽ bậc thang theo `fixed_lower`, `fixed_upper` của **từng điểm 15 phút**. Không ghi cứng các mốc 01, 05, 09, 17, 22 giờ, vì mỗi DMA nay đổi mức ở giờ khác nhau.

## 5. Chạy lại 580 khung từ 11/12

| # | Bên | Việc |
|---|---|---|
| 1 | App | Trả lời giờ chạy theo mẫu dưới đây |
| 2 | App | Dừng việc nền, dọn sự kiện và cảnh báo của lần thử trước, đặt `ai_read_seq = 0`, báo "App sẵn sàng" |
| 3 | AI | Sao lưu, lùi về 23:45 ngày 10/12, cài bản mới, gọi thử `run-finished` với `FAILED`, báo "AI xong". Trong lúc này `notify` trả `503` |
| 4 | App | Gọi `notify` lần lượt từ 00:00 ngày 11/12 đến 00:45 ngày 17/12, chờ xong khung này mới sang khung sau |
| 5 | Hai bên | Đối chiếu |

- Mỗi khung khoảng 0,8 giây, cả 580 khung khoảng 8 phút.
- `seq` và `run_id` đi tiếp từ **12118**. Các lần chạy tới 10/12 giữ số cũ, 10098 đến 11537.
- **Phải dọn sự kiện cũ trước khi chạy.** Mã `E-20261211-0001` được dùng lại, phiên bản đếm lại từ 1.
- Từ lúc AI lùi mốc tới khi app chạy xong, biểu đồ AI chỉ có tới hết ngày 10/12.

**Kết quả phải ra.** Cả 580 khung đều `SUCCEEDED`:

| Khung | Sự kiện | DMA | Kết quả |
|---|---|---|---|
| Lần đọc đầu | `E-20261202-0001` đến `-0004` | | `EXPLAINED`, đã kết thúc. Không tạo cảnh báo |
| Lần đọc đầu | `E-20261206-0001` | 44.1 | `LEAK`, đang đề nghị đóng |
| 11/12 04:45 | `E-20261211-0001` | 44.2 | `LEAK` mới, vượt 0,85 m³/h |
| 13/12 04:45 | `E-20261206-0001` | 44.1 | `ENDED` |
| 14/12 01:45 | `E-20261214-0001` | 44.1 | `LEAK` mới, vượt 2,25 m³/h |
| 15/12 04:45 | `E-20261214-0001` | 44.1 | `CLOSE_SUGGESTED` |
| 16/12 23:45 | `E-20261217-0001`, `-0002` | 44.1, 44.2 | `DATA_ERROR`: 70201 mất tín hiệu từ 23:00. Không tạo cảnh báo |

Hai sự kiện "70401 mất tín hiệu" ngày 11/12 không còn. Kết quả trên áp dụng khi không có cảnh báo nào được đóng trong lúc chạy.

```
Giờ chạy:
App dọn xong sự kiện, cảnh báo cũ và đặt ai_read_seq = 0:   có / không
```
