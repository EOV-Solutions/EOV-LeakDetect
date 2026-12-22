# Trả lời: thêm đồng hồ 70301, 70401 và tách vùng gộp

| | |
|---|---|
| Ngày | 22/12/2026 |
| Người gửi | Đội AI |
| Trả lời cho | `THEM-DONG-HO-VA-TACH-DMA-GUI-DOI-AI.md` |

## 1. Tóm tắt

- **Đã chạy xong cho cả 5 DMA, kết quả đã ở trong DB.** App bật được phần gom cảnh báo.
- **Vùng gộp cũ không còn dòng nào trong schema `ai`.**
- **App sẽ thấy 2 nghi rò:** DMA 44.2 (đang mở) và DMA 44.1 (đề nghị đóng).

## 2. Trả lời 5 mục

| # | Trả lời |
|---|---|
| 1 | Xong. DMA 44.1 ghi theo `dma_id`, DMA 44.3 theo `meter_code = '70301'`, DMA 44.4 theo `meter_code = '70401'`. Kết quả từ 26/11 đến 00:45 ngày 17/12 |
| 2 | Đã bỏ hẳn hai sự kiện của vùng gộp, không để ở dạng rút lại, vì app chưa đọc sự kiện nào (`ai_read_seq = 0`). App không phải xử lý gì |
| 3 | Có cả hai. `ai.dma_status` ghi `INSUFFICIENT` (44.1: `INLET_OUTLET_MISSING`, 44.4: `MISSING`), và mỗi DMA có một sự kiện `DATA_ERROR` đang `ONGOING`, bắt đầu 15:00 ngày 11/12. App hiện "Thiếu dữ liệu", không tạo cảnh báo |
| 4 | Không chạy lại. Mốc 17/12 00:45 đã phân tích nên AI trả `202` với `run_id` cũ và không gửi `run-finished`. Lần này đội AI tự chạy, app không cần gọi |
| 5 | File này là tin báo xong |

## 3. App đọc kết quả

- `seq` và `run_id` mới từ **8078 đến 10097**. App đang ở mốc 0 nên đọc như bình thường, không phải sửa gì.
- **Đọc cả lần chạy `PARTIAL`.** Từ mốc 23:45 ngày 14/12, mọi lần chạy đều là `PARTIAL` vì DMA 44.1 và 44.4 hết số. Kết quả của các DMA khác vẫn đủ.
- Mã sự kiện đã đánh lại. App đã lưu mã nào từ trước thì bỏ và đọc lại.

**Khoảng bình thường có từ:**

| DMA | Từ | Lý do |
|---|---|---|
| 34-DMA1, 44.1, 44.2 | 03/12 00:00 | Cần 7 ngày đủ số để học |
| 44.3, 44.4 | 09/12 00:00 | Học lại từ khi đổi cách cấp nước lúc 09:00 ngày 01/12 |

Trước các mốc này app chỉ vẽ đường thực tế.

## 4. Sự kiện đang có

| Mã | DMA | Loại | Trạng thái | Bắt đầu | App làm gì |
|---|---|---|---|---|---|
| `E-20261211-0001` | 44.2 | `LEAK` | `ONGOING` | 05/12 01:00 | Tạo cảnh báo. Ban đêm cao hơn bình thường 0,84 m³/h |
| `E-20261206-0001` | 44.1 | `LEAK` | `CLOSE_SUGGESTED` | 06/12 03:00 | Tạo cảnh báo và hiện đề nghị đóng. Đêm 06/12 tăng khoảng 2 m³/h, đêm sau đã về bình thường |
| `E-20261202-0001` đến `-0004` | 44.1, 44.4, 44.3, 44.2 | `EXPLAINED` | `ENDED` | 02/12 22:15 | Không tạo cảnh báo. Áp lực giảm ở nhiều đồng hồ cùng lúc |
| `E-20261211-0002`, `-0003` | 44.1, 44.4 | `DATA_ERROR` | `ONGOING` | 11/12 15:00 | Không tạo cảnh báo. 70401 mất tín hiệu |
| `E-20261217-0001`, `-0002` | 44.1, 44.2 | `DATA_ERROR` | `ONGOING` | 16/12 23:00 | Không tạo cảnh báo. 70201 mất tín hiệu |

Đây là kết quả chạy lại dữ liệu cũ, chưa kiểm tra hiện trường. Dùng để thử luồng cảnh báo, chưa giao việc cho đội hiện trường.

## 5. Điểm để app đối chiếu

Lưu lượng, m³/h:

| DMA | Lúc | Thực tế | Mức bình thường | Khoảng bình thường | Ngưỡng cố định | Điểm bất thường |
|---|---|---|---|---|---|---|
| 44.1 | 10/12 12:00 | 4,08 | 4,72 | 0,00 – 9,75 | 0,24 – 7,84 | không |
| 44.1 | 05/12 23:45 | 9,88 | 3,04 | 0,00 – 7,69 | 0,00 – 11,20 | có |
| 44.3 | 10/12 12:00 | 9,24 | 12,60 | 7,29 – 17,91 | 6,15 – 18,49 | không |
| 44.3 | 16/12 08:30 | 19,48 | 12,46 | 7,11 – 17,81 | 3,05 – 24,39 | có |
| 44.4 | 10/12 12:00 | 19,12 | 18,04 | 11,59 – 24,49 | 9,25 – 25,27 | không |

DMA 44.1 có vài khung thực tế âm rất nhẹ, thấp nhất −0,20 m³/h, do sai số khi trừ các đồng hồ. App vẽ đúng số đó, không đổi thành 0.

## 6. Tên khung giờ trong ô chú thích

App chỉ hiện Cao điểm ngày và Cao điểm đêm cũng được. Ví dụ "Ban ngày" trong `SO-THAP-PHAN.md` không bắt buộc.

## 7. Việc tiếp theo

1. App bật phần gom cảnh báo và đối chiếu mục 4, 5.
2. App áp dụng `NGUONG-CO-DINH-VA-TEN-GOI.md`: ngưỡng cố định nay theo khung giờ, và một số tên gọi đổi.
3. Hai bên hẹn giờ chạy thử trọn luồng theo `TEST-LUONG-APP-AI.md`.
