# Hiện số thập phân: hai bên cùng làm

| | |
|---|---|
| Ngày | 22/12/2026 |
| Người gửi | Đội AI |
| Áp dụng | Lưu lượng và áp lực, ở mọi biểu đồ và bảng |

## 1. Vấn đề

Đồng hồ 81087, 16:00 ngày 06/12 đang hiện điểm đỏ nằm đúng trên mức dưới của khoảng bình thường:

| | Số gốc | App hiện |
|---|---|---|
| Lưu lượng thực tế | 5,48 | 5,5 |
| Mức dưới | 5,51 | 5,5 |

Điểm này đúng là bất thường, nhưng làm tròn một chữ số nên hai số trông bằng nhau. Trong dữ liệu hiện có, 13 trên 197 điểm đỏ của biểu đồ 15 phút bị như vậy. Hiện hai chữ số thì không còn điểm nào.

## 2. Quy ước chung

**Lưu lượng (m³/h) và áp lực (m) dùng hai chữ số thập phân.** Quy ước này thay cho "một chữ số" ở mục 4.5 của `TRA-LOI-KHUNG-GIO-VA-THUAT-NGU.md`.

| Loại số | Cách hiện | Ví dụ |
|---|---|---|
| Lưu lượng, áp lực, khoảng bình thường, ngưỡng cố định | 2 chữ số | 5,48 m³/h; 19,85 m |
| Mức vượt (`excess_m3h`) | 2 chữ số | 0,85 m³/h |
| Chênh lệch phần trăm | 1 chữ số, có dấu | +44,3% |
| Lượng nước (m³) | 1 chữ số | 241,3 m³ |
| Số trên trục biểu đồ | Gọn tùy ý | 5, 6, 7 |

## 3. Đội AI đã làm

- `lower` và `upper` trong `ai.series`, `ai.normal_profile`, `ai.period_summary` được làm tròn sẵn hai chữ số.
- Điểm bất thường và trạng thái `HIGH`, `LOW` được xét bằng chính các số đã làm tròn đó. Vì vậy số trên màn hình và chấm đỏ luôn khớp nhau.
- `value` và `normal` vẫn là số gốc, app tự làm tròn khi hiện.

Đã áp dụng trên DB `leakdetect` từ 22/12, cho cả dữ liệu cũ. Không điểm đỏ nào thay đổi. Tên cột và kiểu dữ liệu giữ nguyên.

## 4. Đội app làm

| # | Việc |
|---|---|
| 1 | Hiện hai chữ số thập phân trong ô chú thích, bảng khung giờ và mọi chỗ ghi lưu lượng, áp lực. Giữ cả số 0 ở cuối: 5,50 |
| 2 | Chấm đỏ lấy từ `is_anomaly`, cao hay thấp trong bảng lấy từ `status`. App không tự so sánh lại |
| 3 | Làm tròn ở bước hiện cuối cùng. Vẽ đường và tính toán thì dùng số gốc |
| 4 | Ô chú thích của điểm bất thường có thêm một dòng độ lệch, như dưới đây |

Dòng độ lệch, lấy `value` đã làm tròn hai chữ số:

- Thấp hơn: "Thấp hơn khoảng bình thường 0,03 m³/h", bằng `lower − value`.
- Cao hơn: "Cao hơn khoảng bình thường 0,03 m³/h", bằng `value − upper`.

Ví dụ ô chú thích sau khi sửa:

```
06/12/2026 16:00
Ban ngày
Lưu lượng thực tế      5,48
Mức bình thường        6,48
Khoảng bình thường     5,51 – 7,45
Thấp hơn khoảng bình thường 0,03 m³/h
```

## 5. Kiểm tra

Mở lại các điểm sau, số trên màn hình phải đúng như bảng:

| Đồng hồ | Số đo | Lúc | Thực tế | Khoảng bình thường | Điểm đỏ |
|---|---|---|---|---|---|
| 81087 | Lưu lượng | 06/12 16:00 | 5,48 | 5,51 – 7,45 | có, thấp hơn 0,03 |
| 81087 | Lưu lượng | 06/12 21:45 | 7,96 | 8,00 – 10,40 | có, thấp hơn 0,04 |
| 81087 | Lưu lượng | 06/12 15:45 | 5,44 | 5,37 – 7,39 | không |
| 70101 | Áp lực | 04/12 08:45 | 22,48 | 19,81 – 22,47 | có, cao hơn 0,01 |
