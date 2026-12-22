# Mô hình nền trong cùng khung với luật (Hà Nội và Huế)

Ngày: 21/12/2026.

- **Code:**
  - `analysis/mo_hinh_du_bao.py` tạo dự báo và lưu lại;
  - `analysis/mo_hinh_cham.py` chấm điểm, chỉ đọc file dự báo đã lưu.
- **Kết quả:** `reports/mo-hinh/`.
- **Mô hình** dùng nguyên, không học thêm:
  - Chronos-2 (`chr2`);
  - TimesFM 2.5 (`tfm`).
- **TimesFM 3.0** chưa dùng, vì giấy phép không cho dùng thương mại.

## 1. Cách so

Mô hình chỉ thay **đường bình thường**. Hai phần còn lại giữ nguyên như với 2b và 2a:

- **σ:** tính từ sai số quá khứ của chính mô hình trong 28 ngày trước, theo từng khung giờ. Có thêm một biến thể dùng dải mô hình tự đưa ra.
- **Luật:**
  - 15 phút: 4/4 khung > z;
  - đêm: CUSUM trên phần lệch. Mann–Whitney không cần đường dự báo, nên giữ làm mốc so.

**Điều kiện so:**
- So ở **cùng số đợt báo trên số đo thật**.
- Rò giả cộng vào số đo thật.
- Ở luật đêm, mô hình **thấy rò trong dữ liệu đầu vào** vì được dự báo lại trên chuỗi đã có rò, giống như khi chạy thật.

**Dữ liệu:** Huế 76 đồng hồ, 6 tháng; Hà Nội 6 DMA, 3 tuần.

## 2. Lớp 15 phút: mô hình nhỉnh hơn ở Huế

Huế, ở cùng 1 đợt báo/đồng hồ/tháng:

| Đường bình thường | Bùng 2 giờ +50% | Bùng 2 giờ +100% | Kéo dài 6 giờ +30% |
|---|---|---|---|
| 2b (đang chọn) | 48% | 77% | 36% |
| Chronos-2, σ từ sai số quá khứ | 50% | 80% | 37% |
| **Chronos-2, dải tự có** | **56%** | **82%** | **47%** |
| TimesFM 2.5, σ từ sai số quá khứ | 53% | 80% | 41% |
| TimesFM 2.5, dải tự có | 57% | 83% | 46% |

**Ở 2 đợt/tháng** khoảng cách thu hẹp còn 2–6 điểm.

**Sai số dự báo 15 phút (WAPE):**

| | 2b | Chronos-2 | TimesFM 2.5 |
|---|---|---|---|
| Huế | 13,8% | 10,6% | 11,4% |
| Hà Nội | 9,2% | 7,0% | 9,5% |

**Hà Nội chưa đủ để kết luận.** Chỉ có 6 DMA với vài ngày chấm, nên đường đánh đổi dao động mạnh: ở 1 đợt/tháng mô hình lúc hơn lúc kém 2b vài điểm.

## 3. Đồng hồ mới (Huế, chỉ có 3 / 7 / 14 ngày lịch sử)

| Lịch sử | 2b | Chronos-2 | TimesFM 2.5 |
|---|---|---|---|
| 3 ngày | 10,5% | 10,2% | 10,8% |
| 7 ngày | 10,7% | 9,7% | 10,0% |
| 14 ngày | 11,4% | 9,5% | 9,9% |

**Không có lợi thế "khởi động nhanh" đáng kể.** Chỉ với 3 ngày, trung vị cùng khung giờ đã dự báo tốt ngang mô hình.

## 4. Lớp đêm: mô hình không giúp, Mann–Whitney vẫn tốt nhất

Huế, khoảng 0,41 báo/đồng hồ/tháng. Bảng ghi bắt ròng (điểm) trong 14 đêm.

| Cách | +10% | +20% | +30% |
|---|---|---|---|
| **Mann–Whitney (không cần dự báo)** | **+34** | **+51** | **+59** |
| CUSUM trên trung vị 28 đêm (2a) | ≈ +20 | ≈ +33 | ≈ +38 |
| CUSUM trên Chronos-2 | ≈ +19 | ≈ +31 | ≈ +40 |
| CUSUM trên TimesFM 2.5 | ≈ +19 | ≈ +32 | ≈ +43 |

**Mô hình "nuốt" rò vào đường bình thường.** Mô hình thấy rò trong dữ liệu đầu vào, nên vài đêm sau dự báo đã bám theo mức mới. Ở ngưỡng chặt (h = 10), tỉ lệ bắt rò +10% như sau:
- Chronos-2: còn +4;
- trung vị 28 đêm: +17;
- Mann–Whitney: không bị vì nó so 7 đêm mới với 28 đêm trước.

## 5. Kết luận

1. **Đêm:** giữ Mann–Whitney. Mô hình chỉ ngang trung vị 28 đêm và thua Mann–Whitney 15–20 điểm.
2. **15 phút:** mô hình nhỉnh hơn 2b khoảng 2–11 điểm ở Huế. Đây là chỗ duy nhất mô hình có ích. Tuy vậy:
   - mức lợi nhỏ;
   - cần GPU và chạy mỗi ngày;
   - ở Hà Nội chưa chứng minh được.

   **Đề xuất:**
   - sản phẩm vẫn dùng 2b làm mặc định;
   - giữ Chronos-2 làm **phương án thay thế cho lớp 15 phút**, bật bằng `ai.method`;
   - chấm lại trên Hà Nội khi có 2–3 tháng dữ liệu.
3. **Đồng hồ mới:** không cần mô hình.
4. **Dải mô hình tự đưa ra** không quá hẹp trên dữ liệu này: Chronos-2 phủ 77–79% so với 80% danh nghĩa. Nhận xét "quá tự tin" ở bước 2.2 là do ít ngày chấm.
