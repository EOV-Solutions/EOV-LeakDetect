# Ngưỡng cố định theo khung giờ và tên gọi trên màn hình

| | |
|---|---|
| Ngày | 22/12/2026 |
| Người gửi | Đội AI |

## 1. Ngưỡng cố định: mỗi khung giờ một mức

**Trước:** một mức dưới và một mức trên dùng chung cho cả ngày, tính lại mỗi ngày. Ban đêm ngưỡng này quá rộng.

**Nay:** mỗi khung giờ có mức riêng, giữ nguyên trong tháng và tính lại vào ngày 1 hằng tháng từ 28 ngày trước đó. Tháng 12 dùng 7 ngày đủ số đầu tiên. Khung giờ là các khung đang hiện trên app, 34-DMA1 dùng khung riêng.

Đường này vẫn chỉ để so sánh. Điểm bất thường và cảnh báo không đổi.

**DMA 44.2, lưu lượng (m³/h):**

| Khung giờ | Ngưỡng dưới | Ngưỡng trên |
|---|---|---|
| Ban đêm 01:00 – 05:00 | 5,56 | 9,48 |
| Cao điểm ngày 05:00 – 09:00 | 2,27 | 49,01 |
| Ban ngày 09:00 – 17:00 | 13,69 | 35,39 |
| Cao điểm đêm 17:00 – 22:00 | 20,45 | 50,11 |
| Ban đêm 22:00 – 01:00 | 1,29 | 30,71 |

**Phía AI:** đã cập nhật `ai.series.fixed_lower`, `fixed_upper` trên DB, cả dữ liệu cũ. Tên cột không đổi, câu đọc không đổi.

**Phía app:**

| # | Việc |
|---|---|
| 1 | Vẽ hai đường này **dạng bậc thang**: ngang trong khung giờ, đổi mức đúng lúc sang khung mới. Không làm cong |
| 2 | Bỏ chỗ nào đang coi ngưỡng là một số cho cả ngày, ví dụ lấy giá trị đầu ngày rồi kẻ ngang |
| 3 | Đổi tên và chú thích theo mục 2 |

## 2. Tên gọi trên màn hình

Các tên này là chữ của giao diện, AI không trả về, nên chỉ cần FE sửa.

| Chỗ hiện | Đang dùng | Đổi thành | Chú thích khi rê chuột |
|---|---|---|---|
| Biểu đồ của vùng DMA | Lưu lượng vào vùng | **Lưu lượng cấp cho vùng** | Nước vào trừ nước ra, gồm nước khách hàng dùng và nước rò rỉ |
| Biểu đồ của đồng hồ tổng | Lưu lượng vào vùng (nếu có) | **Lưu lượng qua đồng hồ** | Lưu lượng đo được tại đồng hồ này |
| Đường ngưỡng | Ngưỡng cố định | **Ngưỡng cố định theo khung giờ** | Mỗi khung giờ một mức, giữ nguyên trong tháng, chỉ để so sánh |

Lý do đổi: "vào vùng" dễ hiểu là chỉ tính nước chảy vào, trong khi số này đã trừ phần chảy sang vùng khác.
