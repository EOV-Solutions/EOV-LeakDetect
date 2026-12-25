# Ngưỡng cố định riêng cho từng DMA

| | |
|---|---|
| Ngày | 24/12/2026 |
| Trạng thái | Đã code (`hn-2026.12.24-rules8`), 62/62 test đạt, chưa đưa lên bản đang chạy. Bản đang chạy là `hn-2026.12.22-rules7` |
| Script | `analysis/nguong_rieng_dma.py` |
| Ảnh, số | `reports/nguong-rieng/` |

## 1. Vì sao đổi

Mức ngưỡng đã tính từ số của từng DMA, nhưng bốn vùng Kim Nỗ dùng chung khung giờ và mọi vùng dùng chung hệ số ±2. Khung 05–09h của 44.2 gộp lúc vắng với lúc cao điểm, nên ngưỡng ra 2,3 – 49 m³/h.

## 2. Cách tính

1. **Khung giờ theo từng DMA:** đêm 01–05h để riêng. Phần 05h → 01h cắt thành 5 khung, mỗi khung ít nhất 1,5 giờ, sao cho tổng sai lệch bình phương quanh trung bình khung là nhỏ nhất trên đường trung vị ngày. 34-DMA1 giữ khung theo lịch cấp nước.
2. **Ngưỡng trên:** phân vị 99% của mọi số đo trong khung. **Ngưỡng dưới:** phân vị 1%, hạ thêm 10% khoảng cách giữa hai phân vị. Mỗi ngưỡng cách trung vị ít nhất 3%.
3. **Kỳ học:** 28 ngày trước ngày 1, giữ cả tháng. Bỏ ngày mất nước, ngày đổi cách cấp nước, ngày nghi rò.
4. **Áp lực giữ cách cũ** (khung giờ chung, ±2σ): thử cách mới thì điểm vượt trên tăng từ 64 lên 167.
5. **Chỉ là đường so sánh.** Điểm bất thường và cảnh báo vẫn theo khoảng bình thường.

## 3. Kết quả thử

**Học các ngày còn lại, chấm từng ngày** (88 ngày-vùng):

| | Đang dùng | Đề xuất |
|---|---|---|
| Ngày bị vượt ngưỡng trên ≥ 1 giờ | 14/88 | 4/88 |
| Thấy rò giả 20% lưu lượng vùng, không tính 44.1 | 68/68 | 63/68 |
| Thấy rò giả 10%, không tính 44.1 | 52/68 | 30/68 |

**Chỉ học các ngày trước, chấm 09–16/12** (40 ngày-vùng, gần với chạy thật hơn; có cả ngày đang nghi rò của 44.2):

| | Đang dùng | Đề xuất |
|---|---|---|
| Ngày vượt ngưỡng trên ≥ 1 giờ | 8/40 | 2/40 |
| Điểm trên ngưỡng trên | 125 | 57 |
| Điểm dưới ngưỡng dưới | 44 | 86 |

Hai bảng trên là bản chưa hạ ngưỡng dưới. **Học 7 ngày đủ số đầu tiên như tháng 12 đang chạy, chấm 10–16/12** (33 ngày-vùng):

| | Đang dùng | Chưa hạ | Đã hạ 10% (bản code) |
|---|---|---|---|
| Ngày vượt ngưỡng trên ≥ 1 giờ | 9 | 2 | 2 |
| Điểm trên ngưỡng trên | 106 | 45 | 45 |
| Điểm dưới ngưỡng dưới | 56 | 94 | 19 |

So code cũ và mới trên cùng số đo: chỉ `fixed_lower`, `fixed_upper` của lưu lượng đổi. Dải bình thường, điểm bất thường, chuỗi đêm và áp lực giống hệt.

## 4. Điểm yếu

- 34-DMA1: điểm trên ngưỡng trên tăng từ 5 lên 15 trong 10–16/12, còn điểm dưới giảm từ 28 xuống 6.
- 44.1 là hiệu của 4 đồng hồ, dao động lớn: rò giả bằng 50% lưu lượng vùng chỉ thấy 40% số ngày.
- Số còn ít. Khung giờ của 44.3 và 44.4 còn đổi khi thêm bớt vài ngày học. Chạy lại phép thử khi đủ 28 ngày.
- Ngưỡng học từ quá khứ không thấy được rò đã có sẵn.

## 5. Đã thử và không chọn

- **Mức đêm theo IWA** (số khách, chiều dài ống, áp lực): ước tính thấp hơn số đo ở mọi vùng, ví dụ 34-DMA1 0,2–0,3 so với 5,3 m³/h. Làm ngưỡng thì đêm nào cũng vượt.
- **Hệ số riêng từng DMA thay cho ±2:** số ngày vượt nhầm gần như không giảm (12–17 so với 14/88).
- **Theo giờ cao nhất mỗi ngày:** vượt nhầm 30–36/88.

## 6. Đưa lên chạy

Thử trên bản sao DB, rồi chạy lại cùng lần tính bù 44.1 và 44.4 (70401 đã có lưu lượng tới 17/12). Báo app trước khi quay mốc.
