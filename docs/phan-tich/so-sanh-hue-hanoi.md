# So sánh Hà Nội và Huế: cái gì dùng chung được

Ngày: 21/12/2026. Code: `analysis/so_sanh_hue_hanoi.py`. Kết quả ở `reports/so-sanh-hue/`.

## 1. Thử thế nào

**Dữ liệu.**
- **Hà Nội:** 6 DMA, 15 phút, 26/11–16/12 (3 tuần).
- **Huế:** 76 đồng hồ dùng được, 15 phút, 01/06–13/12 (6 tháng). Đã bỏ các khung đứng số, nhảy số và mất tín hiệu.

**Cách đo.** Cùng một cách đo và **cùng các luật đã chọn cho Hà Nội**, không chỉnh lại gì cho Huế:
- dải 2b_res;
- luật đêm Mann–Whitney α = 0,01;
- luật 15 phút 4/4 khung > 2,5σ.

## 2. Dữ liệu hai nơi khác nhau thế nào

Hà Nội là số từng DMA. Huế là trung vị (25%–75%) của 76 đồng hồ trên toàn bộ dữ liệu.

| | Hà Nội | Huế |
|---|---|---|
| Lưu lượng đêm / trung bình ngày | 0,26–0,33 (34-DMA1: 0,76, cấp theo lịch) | 0,55 (0,45–0,73) |
| Nhiễu đêm (% mức đêm) | 6,5–9% (DMA 44.1 vào − ra: 23%) | 14% (8–22%) |
| Đêm này giống đêm trước (tự tương quan) | ≈ 0 (chuỗi ngắn, chưa chắc) | 0,49: mức đêm trôi chậm |
| Nhiễu 15 phút (% đường bình thường) | 9–16% đêm, 6–17% ngày | 16% đêm, 11–12% ngày |
| Cuối tuần / ngày thường | 1,03–1,16 | 1,00 |

**Đọc bảng:**
- **Đêm Hà Nội thấp so với ngày.** Đó là dấu hiệu vùng dân cư, ít nước mất nền. Ở Huế, đêm vẫn bằng khoảng nửa ngày, có thể do mất nước nền lớn hoặc khách dùng cả đêm.
- **Hà Nội nằm ở phía ít nhiễu của Huế.** Vì vậy cùng một luật, Hà Nội bắt được rò nhỏ hơn.
- **Ở Huế mức đêm trôi chậm** theo tuần và tháng. Đây là nguồn báo nhầm chính.
- **Hà Nội dùng nước cuối tuần khác ngày thường,** nên tách loại ngày ở đường 2b là cần. Huế thì không cần.
- **DMA tính bằng trừ (vào − ra) rất nhiễu** khi lưu lượng nhỏ. DMA 44.1 chỉ khoảng 0,6 m³/h đêm.

## 3. Luật Hà Nội chạy trên 6 tháng Huế

**Luật đêm.**
- **Bắt ròng** = tỉ lệ bắt trong 14 đêm sau khi rò bắt đầu, trừ tỉ lệ có báo sẵn trong cùng cửa sổ trên chuỗi không thêm rò.
- **Báo thật/tháng** đếm trên chuỗi thật. Chuỗi thật có cả rò thật và thao tác vận hành, nên đây là **mức trên** của báo nhầm.

| Luật | Báo thật/đồng hồ/tháng | +10% | +20% | +30% | +20 l/phút | +50 l/phút |
|---|---|---|---|---|---|---|
| **MW α = 0,01 (Hà Nội)** | 0,41 | **+33** | **+49** | +59 | **+23** | **+33** |
| MW α = 0,01 và tăng ≥ 10% | 0,35 | +27 | +51 | **+64** | +18 | +30 |
| CUSUM k = 0,5, h = 5 (Yorkshire) | 0,38 | +21 | +33 | +41 | +12 | +21 |
| 2 đêm liền > 3σ (kiểu "Đếm") | 0,17 | +10 | +25 | +41 | +10 | +24 |

**Luật chọn ở Hà Nội cũng là luật tốt nhất ở Huế.** Với cùng mức báo, nó bắt ròng hơn CUSUM khoảng 12–18 điểm. Điều này khớp với kết luận ngày 21/12 trên Huế: họ Mann–Whitney đã gần trần của luật đêm.

**Luật 15 phút** (4/4 khung > 2,5σ, gom trong 48 giờ):

| | Đợt báo/chuỗi/tháng | Bùng 2 giờ +100% | Bùng 2 giờ +50% | Kéo dài 6 giờ +30% |
|---|---|---|---|---|
| Hà Nội | 1,7 | 83% | 73% | 56% |
| Huế | 1,6 | 81% | 59% | 52% |

Cùng z cho cùng mức báo và gần cùng tỉ lệ bắt ở hai nơi. **Ngưỡng tính theo σ của chính chuỗi dùng được ở cả hai nơi.**

## 4. Ba tuần dữ liệu có đoán đúng không?

Kiểm trên Huế:
1. Lấy 21 đêm đầu của mỗi đồng hồ (giống Hà Nội hiện nay).
2. Dựng bộ mô phỏng như bước 3.1 và dự đoán kết quả.
3. So với 6 tháng thật.

| Bộ mô phỏng dựng từ | Dự đoán báo/tháng | Thật | Dự đoán bắt +20% | Thật |
|---|---|---|---|---|
| 21 đêm đầu | 0,19 | 0,41 | 84% | 78% |
| Toàn bộ 6 tháng | 0,40 | 0,41 | 80% | 78% |

- **Tỉ lệ bắt đoán đúng** từ 3 tuần.
- **Số báo nhầm bị đoán thấp khoảng 2 lần.** 3 tuần chưa thấy được độ trôi theo tháng.
- **Không đoán được đồng hồ nào sẽ báo nhiều** (tương quan hạng 0,03).
- Bộ mô phỏng dựng từ đủ dữ liệu thì đúng: 0,40 so với 0,41.

**Hệ quả cho Hà Nội:**
- Con số "0,11 sự kiện nhầm/DMA/tháng" ở bước 3.1 nhiều khả năng thực tế là **0,2–0,3**.
- Cần chỉnh lại α và z sau **2–3 tháng** chạy thật, không phải 4 tuần như đã ghi.

## 5. Nhiễu quyết định bắt được gì

Trên 76 đồng hồ Huế, tỉ lệ bắt rò +20% (luật MW) theo độ nhiễu đêm:

| Nhóm | Nhiễu đêm | Bắt +20% trong 14 đêm | Báo thật/tháng |
|---|---|---|---|
| 1/3 ít nhiễu | 6,6% | 100% | 0,21 |
| 1/3 vừa | 14% | 80% | 0,43 |
| 1/3 nhiễu | 30% | 60% | 0,52 |

Tương quan hạng giữa độ nhiễu và tỉ lệ bắt: −0,66. **Độ nhiễu tính được ngay từ 3 tuần đầu**, và nó cho biết trước mỗi đồng hồ hay DMA thấy được rò cỡ nào.

## 6. Cách làm tổng quát

1. **Luật cố định, không chỉnh theo từng nơi:**
   - dải 2b_res;
   - đêm MW α = 0,01;
   - 15 phút 4/4 > 2,5σ;
   - lọc lỗi số đo (3.3);
   - vòng đời sự kiện (3.4).

   Thứ duy nhất học riêng là **đường bình thường và σ từng khung giờ của chính chuỗi**. Nhờ vậy ngưỡng tự co giãn theo độ nhiễu. Hai nơi cho cùng kết quả mà không phải chỉnh.
2. **Phiếu "thấy được gì" cho từng đồng hồ và DMA**, tính sau 3 tuần. Phiếu ghi:
   - độ nhiễu;
   - cỡ rò nhỏ nhất bắt được trong 7 và 14 đêm, theo l/phút và %.

   Đây là kết quả trung thực, so được giữa các công ty. Nó cũng cho biết chỗ nào cần thêm đồng hồ.
3. **Hiệu chỉnh báo nhầm sau 2–3 tháng** trên số báo thật, theo cách đã làm ở Huế (chọn trên giai đoạn trước, kiểm trên giai đoạn sau).
4. **Cấu hình theo nơi** chỉ là sự thật về mạng lưới, không phải tham số:
   - có tách loại ngày hay không: tự quyết bằng số liệu, khi cuối tuần lệch quá mức nhiễu;
   - cấp theo lịch;
   - sơ đồ vào/ra;
   - đồng hồ áp lực nào dùng để nhận ra sự cố nguồn.
5. **Trừ dao động chung khi có nhiều đồng hồ cùng vùng.** Ở Huế đây là cải tiến duy nhất có ích trên luật đêm. Ở Hà Nội, phần chung (áp lực) đang dùng để nhận ra sự cố nguồn.
6. **Đặt mức tối thiểu cho DMA tính bằng trừ.** Khi lưu lượng ròng quá nhỏ so với sai số đồng hồ (như 44.1), báo "Thiếu dữ liệu đủ tin" thay vì báo rò.

## 7. Chưa làm được

- **Hà Nội chưa có nhãn rò thật.** Huế có phiếu sửa, nhưng hầu hết là rò rất nhỏ mà đồng hồ tổng không thấy.
- **Chưa kiểm được rò thật ở cả hai nơi.** Mọi tỉ lệ bắt ở đây là rò giả cộng vào chuỗi thật.
