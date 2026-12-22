# Trả lời đề nghị khung giờ và bảng thuật ngữ chung

| | |
|---|---|
| Ngày | 22/12/2026 |
| Người gửi | Đội AI |
| Trả lời cho | `DE-NGHI-KHUNG-GIO-GUI-DOI-AI.md` |

## 1. Tóm tắt

- **Đồng ý trả thêm bảng tổng hợp theo khung giờ.** Đội AI đã tính thử trên số thật và ra được. Nhờ đội app chốt cấu trúc ở mục 3.
- Đội app làm trước biểu đồ một ngày được ngay, dữ liệu đã đủ.
- Số liệu trong tài liệu của đội app đã đối chiếu với DB và **khớp**.
- Mục 4 là **bảng thuật ngữ đề nghị dùng chung** cho mọi màn hình và mọi câu chữ do AI viết.

**Nhờ đội app phản hồi ba điểm:** cấu trúc bảng (mục 3), bảng thuật ngữ (mục 4), tên khung giờ của 34-DMA1 (câu 2).

## 2. Trả lời 5 câu hỏi

**Câu 1. Trả thêm bảng theo khung giờ được không?**
Được. AI tính khoảng bình thường riêng cho trung bình của cả khung giờ, không lấy trung bình cận của các khung 15 phút. Đội AI bắt đầu làm khi hai bên chốt mục 3. Trong lúc chờ, đội app làm biểu đồ trước như đã dự kiến.

**Câu 2. "Cao điểm" của 34-DMA1 là gì?**
Là **giờ cấp nhiều**, không chắc là giờ dân dùng nhiều. Lưu lượng và áp lực ở đây cùng tăng lúc 06:15 và 16:15, cùng giảm lúc 10:15 và 22:15, nên nhiều khả năng phía cấp thay đổi áp lực theo lịch. Đây là suy từ số đo, chưa được Hawacom xác nhận. Vì vậy **không ghi "Cao điểm" cho 34-DMA1**, mà dùng tên trung tính: Ban đêm, Buổi sáng, Ban ngày, Buổi tối. AI sẽ trả sẵn tên này ở cột `period_name`, app không phải phân biệt từng vùng.

**Câu 3. Giờ của từng khung lấy từ đâu?**
Giờ được **đặt sẵn** trong `ai.method.params.profile_periods`, dựa trên quan sát số đo. Cách hiểu "suy ra từ dữ liệu của từng đồng hồ" không còn đúng. Giờ này **chưa được công ty nước xác nhận**. Đọc theo `ai.normal_profile` của đúng ngày đang xem là đúng cách.

**Câu 4. Chấm đỏ Chủ nhật 06/12 có phải do chưa có khoảng bình thường cuối tuần?**
Phần lớn là như vậy. Hôm đó AI mới học được 2 ngày cuối tuần (cần ít nhất 3), nên phải so với mọi ngày trong tuần. Lưu lượng trung bình 09:00–17:00 của vùng gộp vào các ngày cuối tuần:

| 28/11 | 29/11 | 05/12 | 06/12 | 12/12 | 13/12 | Mức bình thường áp dụng ngày 06/12 |
|---|---|---|---|---|---|---|
| 37,3 | 40,9 | 39,3 | 44,8 | 34,3 | 41,1 | 30,8 |

Cuối tuần nào ban ngày cũng cao hơn 30,8 m³/h. Nghi rò `E-20261205-0001` mở đúng thứ Bảy 05/12 nên cũng có thể do nhu cầu cuối tuần. Sự kiện này đã kết thúc.

**Câu 5. Ngưỡng cố định của 70201 đổi giữa ngày 08/12 có đúng ý không?**
**Không, đây là lỗi phía AI.** Mỗi ngày phải có một mức. Khi phát hiện nghi rò sáng 11/12, AI tính lại đúng 3 ngày trở về trước, nên bắt đầu từ 05:15 ngày 08/12 thay vì từ 00:00. Mức bình thường và khoảng bình thường của ngày đó cũng đổi tại cùng thời điểm. Vùng gộp gặp tương tự vào ngày 10/12. Đội AI sẽ sửa để luôn tính lại trọn ngày. App giữ cách vẽ hiện tại.

## 3. Bảng tổng hợp theo khung giờ: cấu trúc đề nghị

Tên bảng: `ai.period_summary`. Một dòng là một khung giờ của một ngày, cho một đồng hồ hoặc một DMA.

| Cột | Kiểu | Ý nghĩa |
|---|---|---|
| `company_id` | uuid | |
| `meter_code` hoặc `dma_id` | text, uuid | Chỉ một trong hai, như `ai.series` |
| `quantity` | text | Trước mắt chỉ có `flow` |
| `period` | text | Cùng bộ mã với `ai.normal_profile` |
| `period_name` | text | **Thêm mới.** Tên tiếng Việt để hiện thẳng |
| `period_start`, `period_end` | timestamptz | Khung "Khuya" 22:00–01:00 là **một dòng**, thuộc ngày bắt đầu |
| `normal`, `lower`, `upper` | số | Mức và khoảng bình thường của trung bình cả khung giờ |
| `value` | số | Lưu lượng trung bình thực tế |
| `deviation_pct` | số | Chênh lệch % so với `normal` |
| `anomaly_minutes` | số nguyên | Tổng thời gian có điểm bất thường |
| `status` | text | `NORMAL`, `HIGH`, `LOW`, `INSUFFICIENT`, và **thêm `EXCLUDED`** |
| `run_id` | bigint | |

- **`EXCLUDED`** dành cho khung giờ trùng thao tác vận hành, mất áp từ nguồn hoặc lỗi số đo. Khung này có thể đủ số nhưng không nên kết luận cao hay thấp. Ví dụ: sáng 03/12 ở Kim Nỗ.
- **`INSUFFICIENT`** khi thiếu hơn 25% số đo của khung, hoặc chưa đủ ngày để học.
- Dòng được ghi khi khung giờ kết thúc, và ghi lại khi có số về muộn.
- Bảng chỉ để hiển thị. Nghi rò và cảnh báo vẫn theo `ai.event_version`.

**Kết quả tính thử,** đồng hồ 70201, ngày 16/12 (số cuối cùng có thể khác chút ít):

| Khung giờ | Bình thường | Khoảng bình thường | Thực tế | Chênh lệch | Thời gian bất thường | Đánh giá |
|---|---|---|---|---|---|---|
| Đêm | 7,7 | 4,8 – 10,5 | 11,1 | +44% | 3 giờ 15 phút | Cao |
| Cao điểm sáng | 25,7 | 12,6 – 38,9 | 23,2 | −10% | 0 | Bình thường |
| Ban ngày | 24,9 | 16,7 – 33,1 | 25,4 | +2% | 0 | Bình thường |
| Cao điểm tối | 36,0 | 29,7 – 42,4 | 33,6 | −7% | 0 | Bình thường |

**Có chấm đỏ mà khung vẫn "Bình thường" là đúng.** Trong 180 khung giờ thử từ 04 đến 16/12 có 15 khung như vậy, vì vài điểm lẻ không làm trung bình cả khung lệch. App hiện cả hai cột, không cần suy cột này từ cột kia.

**Hai góp ý cho bản xem trước:**
- Thời gian ghi thống nhất kiểu "3 giờ 15 phút", không ghi "3,25 giờ".
- Không hiện dòng "Cả ngày" cạnh các khung giờ, hoặc để tách riêng. "0%" đứng cạnh "+44%" dễ làm người xem hiểu là không có gì.

## 4. Bảng thuật ngữ chung

**Nguyên tắc:** một khái niệm một tên; dùng từ ngành nước đang dùng; không đưa từ thống kê và mã kỹ thuật ra màn hình.

Từ ngành đối chiếu với *Chỉ dẫn thực hiện giảm nước thất thoát thất thu trên khu vực đồng hồ tổng (DMA)* của Tổng Công ty Cấp nước Sài Gòn. Tài liệu này dùng "rò rỉ", "điểm bể", "đồng hồ tổng", "áp lực", "giờ cao điểm", "lưu lượng tối thiểu ban đêm (MNF)". Nhờ Hawacom duyệt lại vì mỗi công ty có thể quen gọi khác.

### 4.1 Khái niệm trên màn hình

| Dùng | Thay cho | Giải thích hiện khi rê chuột |
|---|---|---|
| **Vùng DMA** | Vùng, khu vực | Khu vực có đồng hồ tổng đo nước vào và ra |
| **Đồng hồ tổng** | Đồng hồ | Đồng hồ đo lưu lượng vào hoặc ra vùng DMA |
| **Lưu lượng cấp cho vùng** | Lưu lượng vào vùng, lưu lượng ròng, chuỗi gộp | Nước vào trừ nước ra, gồm nước khách hàng dùng và nước rò rỉ |
| **Lưu lượng thực tế** | Số đo, thực tế | Lưu lượng đồng hồ đo được |
| **Mức bình thường** | Đường bình thường, normal | Lưu lượng thường thấy vào giờ này, tính từ những ngày trước |
| **Khoảng bình thường** | Dải bình thường | Lưu lượng nằm trong khoảng này là bình thường |
| **Ngưỡng cố định theo khung giờ** | Ngưỡng cố định | Mỗi khung giờ một mức, giữ nguyên trong tháng, chỉ để so sánh |
| **Điểm bất thường** | Chấm đỏ, bất thường | Lưu lượng nằm ngoài khoảng bình thường. Chưa phải là nghi rò rỉ |
| **Nghi rò rỉ** | Nghi rò | Bất thường kéo dài, cần kiểm tra |
| **Thời gian nghi rò rỉ** | Thời gian nghi rò | |
| **Lưu lượng ban đêm** | Lưu lượng đêm | Lưu lượng từ 01:00 đến 05:00, lúc ít người dùng nước |
| **Chênh lệch** | Lệch | Thực tế cao hay thấp hơn mức bình thường bao nhiêu % |
| **Thời gian bất thường** | | Tổng thời gian có điểm bất thường |
| **Lưu lượng vượt mức** | `excess_m3h` | Phần cao hơn mức bình thường, m³/h |
| **Lượng nước vượt mức (ước tính)** | Lượng nước mất, `lost_m3` | Lưu lượng vượt mức cộng dồn từ lúc bắt đầu nghi rò rỉ, m³ |

**Ba từ cần tránh:**

| Tránh | Vì sao |
|---|---|
| "Lưu lượng đêm tối thiểu", "MNF" | MNF là lưu lượng **thấp nhất**. Số của AI là **mức giữa** của 01:00–05:00, gọi MNF là sai định nghĩa |
| "Thất thoát" cho `lost_m3` | Trong ngành, thất thoát gồm nhiều thành phần, rò rỉ chỉ là một phần |
| "Rò rỉ" hoặc "điểm bể" khi chưa kiểm tra | Chỉ dùng sau khi đội hiện trường xác nhận. Trước đó luôn là "nghi rò rỉ" |

### 4.2 Khung giờ

| Mã | Các đồng hồ Kim Nỗ | 34-DMA1 |
|---|---|---|
| `NIGHT` | Ban đêm | Ban đêm |
| `MORNING_PEAK` | Cao điểm sáng | Buổi sáng |
| `DAY` | Ban ngày | Ban ngày |
| `EVENING_PEAK` | Cao điểm tối | Buổi tối |
| `LATE` | Khuya | Không có |

### 4.3 Trạng thái

| Mã | Hiện trên app |
|---|---|
| `ONGOING` | Đang diễn ra |
| `CLOSE_SUGGESTED` | Đề xuất đóng |
| `ENDED` | Đã kết thúc |
| `RETRACTED` | Đã rút lại |
| `EXPLAINED` | Đã rõ nguyên nhân |
| `DATA_ERROR` | Lỗi số đo |
| `urgent` | Khẩn cấp |
| `HIGH`, `LOW`, `NORMAL` của khung giờ | Cao, Thấp, Bình thường |
| `EXCLUDED` của khung giờ | Không đánh giá |
| `INSUFFICIENT`: `value` trống | Thiếu số đo |
| `INSUFFICIENT`: `normal` trống | Chưa đủ dữ liệu lịch sử |
| `INLET_OUTLET_MISSING` | Có đồng hồ vào hoặc ra không gửi số |
| Số đo cũ hơn 1 giờ | Mất dữ liệu từ hh:mm dd/mm |
| `RISING`, `STABLE`, `FALLING` | Đang tăng, Ổn định, Đang giảm |
| Độ tin cậy `HIGH`, `MEDIUM`, `LOW` | Cao, Trung bình, Thấp |

### 4.4 Câu chữ do AI viết

App hiện thẳng cột `note` và tên luật, nên đội AI sẽ sửa cho khớp bảng trên:

| Hiện nay | Sẽ đổi thành |
|---|---|
| Lưu lượng đêm cao hơn bình thường 0,8 m³/h từ đêm 05/12 | Lưu lượng ban đêm cao hơn mức bình thường 0,8 m³/h, từ đêm 05/12 |
| Lưu lượng 15 phút cao hơn bình thường … m³/h từ … | Lưu lượng cao hơn mức bình thường … m³/h, từ … |
| Áp lực cả vùng tụt từ 22:15 02/12: sự cố nguồn cấp, không phải rò | Áp lực giảm ở nhiều đồng hồ tổng cùng lúc, từ 22:15 02/12. Nhiều khả năng do nguồn cấp, không tính là nghi rò rỉ |
| Thiếu số dài ở đồng hồ 70201 từ 23:00 16/12 | Đồng hồ tổng 70201 không gửi số từ 23:00 16/12 |
| Lưu lượng 15 phút và lưu lượng đêm đã về dải bình thường | Lưu lượng đã trở về khoảng bình thường |
| Bất thường quay lại sau khi đề xuất đóng | Lưu lượng tăng trở lại sau khi đề xuất đóng |
| Tên luật `DAY15_K4M4`: Lưu lượng cao liền 1 giờ | Lưu lượng cao liên tục 1 giờ |
| Tên luật `NIGHT_MW`: Lưu lượng đêm tăng | Lưu lượng ban đêm tăng kéo dài |
| Mô tả luật có "trung vị", "kiểm định Mann–Whitney" | Lưu lượng ban đêm của 7 đêm gần nhất cao hơn rõ rệt so với các đêm trước đó |

Câu mới áp dụng cho kết quả ghi từ lúc đổi. Các phiên bản sự kiện đã ghi giữ nguyên câu cũ.

### 4.5 Cách viết số

- Số thập phân dùng dấu phẩy. Lưu lượng và áp lực ghi **hai chữ số**: 7,72 m³/h; 19,85 m. Phần trăm ghi một chữ số. Trục biểu đồ ghi gọn tùy ý.
- Chênh lệch luôn có dấu: +44%, −10%.
- Thời gian: 14:30 16/12/2026; khoảng thời gian: 3 giờ 15 phút.

## 5. Việc tiếp theo

| # | Việc | Bên |
|---|---|---|
| 1 | Phản hồi mục 3, mục 4 và tên khung giờ của 34-DMA1 | App |
| 2 | Làm biểu đồ một ngày theo khung giờ | App |
| 3 | Sửa lỗi mức đổi giữa ngày (câu 5) | AI |
| 4 | Tạo `ai.period_summary` và đổi câu chữ, sau khi chốt | AI |
| 5 | Xác nhận giờ cao điểm ở Kim Nỗ, lịch cấp nước của 34-DMA1 và bảng thuật ngữ | Hawacom |
