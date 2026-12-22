# LeakDetect: thay đổi phía AI và góp ý giao diện app

| | |
|---|---|
| Ngày | 22/12/2026 |
| Người viết | Đội AI |
| Đi kèm | Tài liệu kỹ thuật `GUI-DOI-APP.md` bản 1.3. Các mục trong bản đó vẫn đúng, trừ những điểm ghi ở mục 2 dưới đây |

## 1. Việc cần làm, theo thứ tự

Phần xem số liệu đã nối thông: app vẽ đúng số AI trên 3 DMA thật. Việc quan trọng nhất tiếp theo là cảnh báo: DMA 44.2 đang có một nghi rò mở mà app vẫn hiện 0 cảnh báo.

| # | Việc | Bên | Xem |
|---|---|---|---|
| 1 | Đọc `ai.run` và `ai.event_version` theo `seq`, gom vào cảnh báo | BE | Tài liệu kỹ thuật mục 5 |
| 2 | Có số lại từ eKMap (dừng từ khoảng 01:00 ngày 17/12), rồi gọi `notify` sau mỗi lần có số mới | App, eKMap | Tài liệu kỹ thuật mục 6, 7 |
| 3 | Báo rõ khi số đo đã cũ, không để vùng xanh "Bình thường" | BE, FE | Mục 3.1 |
| 4 | Các API mà màn hình đã gọi nhưng BE chưa có | BE | Mục 3.2 |
| 5 | Thêm biểu đồ còn thiếu và chỉnh hiển thị | FE | Mục 3.3, 3.4 |
| 6 | Gửi đội AI địa chỉ và khoá của cổng `run-finished` | BE | Tài liệu kỹ thuật mục 6 |
| 7 | Đổi kết nối của BE từ `ld_owner` sang tài khoản riêng | BE | Tài liệu kỹ thuật mục 2 |

**Mốc đề nghị hai bên cùng nhắm tới:** chạy trọn một vòng với nghi rò `E-20261211-0001` ở DMA 44.2, trên môi trường thử: hiện cảnh báo, giao đội, ghi kết quả, đóng cảnh báo, AI kết thúc sự kiện.

## 2. Phía AI vừa chỉnh gì

Không đổi cấu trúc bảng, và dữ liệu cũ trên DB đã sửa theo.

### 2.1 `ai.series.event_code` chỉ còn mang mã nghi rò

- **Trước:** AI ghi cả mã của đợt mất áp từ nguồn ngày 02–03/12, nên app tô nhầm đoạn đó thành "Thời gian nghi rò".
- **Nay:** chỉ có mã của sự kiện `LEAK`, đúng hợp đồng §4.3. FE cứ thấy `event_code` khác trống thì tô nghi rò, không phải sửa gì.

Muốn hiện thêm đoạn mất áp (`EXPLAINED`) và đoạn lỗi số (`DATA_ERROR`) bằng màu riêng thì lấy khoảng thời gian từ `ai.v_event`:

```sql
SELECT event_code, kind, started_at_est, ended_at, note
FROM ai.v_event
WHERE company_id = 'ce7b4808-94b8-4d04-80ba-d88a01f82c87'
  AND dma_id = '87869270-acc5-4b05-9c97-2d2d8ac784d5'
  AND kind <> 'LEAK' AND status <> 'RETRACTED'
ORDER BY started_at_est;
```

### 2.2 DMA 44.2 tô nghi rò từ 05/12 ở cả hai biểu đồ

Trước đó biểu đồ đêm tô từ 05/12, còn biểu đồ 15 phút chỉ tô từ 08/12. Nay cả hai cùng bắt đầu từ 05/12, khớp với `started_at_est` của sự kiện.

### 2.3 Làm rõ hai cách đọc số

- **`enough_data = false` có hai trường hợp,** nên ghi chú thích khác nhau. App đang ghi chung là "Thiếu dữ liệu".
  - `value` trống: **"Thiếu số đo"**.
  - Có `value` nhưng `normal` trống: **"Chưa đủ dữ liệu lịch sử"**, vẫn vẽ `value`. Đoạn trước 03/12 thuộc loại này.
- **Số liệu của sự kiện:** `lost_m3` là lượng nước đã mất, `excess_m3h` là mức đang vượt, `trend` là xu hướng. Sự kiện đã `ENDED` thì chỉ hiện `lost_m3`, vì lúc đó `excess_m3h` có thể âm.

## 3. Góp ý giao diện

Xem tại `10.0.0.55:5173` bằng tài khoản điều hành viên, chỉ xem, không tạo hay sửa dữ liệu. Màn xử lý cảnh báo và màn của đội hiện trường chưa xem được khi chạy, vì chưa có cảnh báo.

**Đã chạy tốt:** bản đồ và ranh giới 3 DMA, chi tiết vùng và đồng hồ, biểu đồ 15 phút và lưu lượng đêm của đồng hồ, lịch sử số đo, xuất Excel.

### 3.1 Trạng thái dễ làm người dùng hiểu nhầm

| Đang hiện | Đề nghị |
|---|---|
| 34-DMA1 xanh "Bình thường", trong khi đồng hồ duy nhất "Không gửi số" từ 17/12 | `ai.dma_status` là tình trạng tại `analysed_until`. Mốc này cũ hơn 1 giờ thì hiện "Mất dữ liệu từ hh:mm dd/mm", không hiện màu xanh |
| DMA 44.2 hiện "Thiếu dữ liệu", không thấy nghi rò đang mở | Có nghi rò mở thì tô "Nghi rò" và kèm nhãn "Thiếu dữ liệu" |
| "Phân tích tới 00:45" | Thêm ngày: "Phân tích tới 00:45 17/12" |
| "Thiếu đồng hồ vào, ra" (`INLET_OUTLET_MISSING`) | "Có đồng hồ vào hoặc ra không gửi số" |
| Đồng hồ hiện "--" khi mất số | Hiện số cuối và giờ của số đó. API đã trả `last_q`, `last_reading_at` |

### 3.2 API màn hình đã gọi nhưng BE chưa có

| Màn | API đang thiếu | Người dùng thấy |
|---|---|---|
| Cảnh báo | `/alerts/{id}` và `assign`, `priority`, `conclusion`, `close` | Chưa xử lý được cảnh báo |
| Đội hiện trường | `/my-tasks`, `/alerts/{id}/field-reports`, `/field-reports/{id}` | Chưa nhận việc và báo kết quả được |
| Nhật ký vận hành | `/op-logs` | "Không tải được dữ liệu" |
| Tổng quan | `/overview` | "Không tải được dữ liệu" |
| Quản trị | `/users`, `/teams` | "Không tải được dữ liệu" |
| Chuông thông báo | `/notifications` | Hiện "Không có" dù API đang lỗi |

Nên làm Cảnh báo và Nhật ký vận hành trước. AI cần nhật ký để không báo nhầm thao tác vận hành thành nghi rò.

### 3.3 Nội dung nên thêm

| Nội dung | Nguồn |
|---|---|
| Biểu đồ 15 phút ở màn chi tiết vùng (hiện chỉ có lưu lượng đêm) | API `/series` đã trả được với `dma_id` và `grain=15m` |
| Dải bình thường theo khung giờ trong ngày, cho từng đồng hồ và từng DMA | `ai.normal_profile`, tài liệu kỹ thuật mục 3.3. BE cần thêm API |
| Lượng nước mất và xu hướng ở màn cảnh báo | `lost_m3`, `trend` trong sự kiện |

### 3.4 Chỉnh nhỏ

- Ô chọn ngày hiện kiểu tháng/ngày/năm và AM/PM trên trình duyệt đã thử. Nên cố định kiểu ngày/tháng/năm, 24 giờ.
- Biểu đồ 7 ngày chỉ hiện một nhãn ngày trên trục.
- Tìm không dấu ("tho da") chưa ra "Thôn Thọ Đa".
- Ở màn hẹp (khoảng 700 px trở xuống), bảng chi tiết của điều hành viên bị cắt.
