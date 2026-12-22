# Bước 3.3 — Lỗi số đo và nguyên nhân không phải rò

Ngày: 21/12/2026. Dữ liệu: 5 đồng hồ Hà Nội, 26/11–16/12. 70301 và 70401 tính từ 02/12, sau lần đổi sơ đồ cấp nước.

## 1. Vì sao cần

Một đồng hồ hỏng có thể tạo nghi rò nhầm. Lỗi giả cài vào số thật cho thấy, nếu **không lọc**:
- **Đứng số 6 giờ** làm luật 15 phút mở nghi rò nhầm ở **47%** số lần. Nếu đồng hồ đứng ở mức cao, dải sẽ bị vượt.
- **Đồng hồ đầu ra (70201, 70301, 70401) về 0** làm DMA 44.1 (= 70101 − 70201 − 70301 − 70401) **tăng vọt**. Nghi rò nhầm ở DMA 44.1 tới **75%** số lần.

## 2. Các bộ bắt lỗi

Mỗi bộ chạy trên từng đồng hồ, khung 15 phút.

| Mã | Lỗi | Luật |
|---|---|---|
| `STUCK` | Đứng số | Cùng một giá trị ít nhất L khung. **L học riêng từng đồng hồ:** L = max(4, chuỗi lặp dài nhất của chính đồng hồ trong 28 ngày trước + 2). Cần ít nhất 3 ngày lịch sử |
| `SPIKE` | Gai | Một khung lệch xa các khung kề, và lệch hơn 30% so với mức thường của khung giờ đó trong 7 ngày trước |
| `ZERO` | Về 0 bất thường | Lưu lượng ≤ 2% mức thường của khung giờ (7 ngày trước), ít nhất 2 khung, ở chỗ thường có từ 0,5 m³/h trở lên |
| `GAP` | Mất số | Thiếu từ 4 khung (1 giờ) trở lên |
| `P_ALONE` | Cảm biến áp lỗi | Áp lực dưới 50% mức thường ở **một** đồng hồ trong khi các đồng hồ Kim Nỗ khác bình thường |

**Vì sao L học riêng:**
- Áp lực Đoài (70401) ghi 1 chữ số thập phân, nên tự lặp lại rất thường xuyên: 88 lần lặp từ 4 khung trở lên.
- Lưu lượng Đoài trước 01/12 có 1.069 khung bằng 0: chế độ cấp nước cũ, không phải lỗi.

Dùng một mốc chung cho mọi đồng hồ thì sẽ gắn nhầm liên tục.

**Thứ tự ưu tiên:**
1. **Nhật ký vận hành** và **áp thấp đồng loạt** (ít nhất 2 đồng hồ Kim Nỗ, và ít nhất một nửa số đồng hồ có dải, cùng dưới dải): xếp là **đã giải thích**.
2. **Lỗi số đo:** xếp là `DATA_ERROR`.
3. **Nghi rò:** chỉ xét những khung không thuộc hai loại trên.

## 3. Kết quả

### Bắt lỗi giả

Khoảng 60 lần mỗi loại lỗi mỗi đồng hồ.

| Lỗi | % bị bắt | Độ trễ trung vị |
|---|---|---|
| Đứng số 2 giờ / 6 giờ (lưu lượng) | 100% | 2–3 khung |
| Về 0 trong 2 giờ / 6 giờ | 100% | 1 khung |
| Mất số 2 giờ | 100% | 3 khung (đủ 1 giờ) |
| Gai ×3 | 81–100% | 0 |
| Gai ×0,3 (tụt một khung) | 14–100% | 0 |
| Áp lực đứng số 6 giờ | 100% (Đoài: chậm hơn, 11 khung) | 2–3 khung |
| Áp lực về 0 trong 1 giờ | 100% ở Kim Nỗ; BD75 2% (áp chỉ khoảng 2 m) | 1 khung |

- **Gai tụt khó bắt, nhưng không gây hại:** lưu lượng tụt không mở nghi rò.
- **Đứng số bị bắt sau 2–3 khung,** trước khi luật 15 phút kịp mở nghi rò (cần 4 khung).

### Có ngăn được nghi rò nhầm không

% số lần lỗi làm luật 15 phút mở nghi rò nhầm ở DMA của đồng hồ đó:

| Lỗi | Không lọc | Lọc ngay khi phát hiện | Sau khi xét lại (≤ 3 ngày) |
|---|---|---|---|
| Đứng số 2 giờ | 15,6% | 1,0% | 0% |
| Đứng số 6 giờ | **47%** | 1,5% | 0,5% |
| Về 0 trong 2 giờ | 33% (DMA 44.1: 75%) | 0,2% | 0% |
| Về 0 trong 6 giờ | 34% | 0,4% | 0,4% |
| Gai ×3 / ×0,3 | 0,5–0,9% | như nhau | như nhau |
| Mất số 2 giờ | 0% (DMA 44.1 không tính được, không có số) | 0% | 0% |

Sau khi lọc, nghi rò nhầm còn **0–1,5%**, ngang mức nền của chính luật 15 phút trong cùng khoảng giờ (0,5–0,9%). **Bộ lọc gần như chặn hết.**

### Trên số thật (không cài gì)

- **Đêm 02–03/12 (mất áp nguồn):**
  - các bộ bắt gắn gai và về 0 ở 70101 và 70201;
  - **áp thấp đồng loạt** cũng bắt được, từ 02/12 22:15.

  Theo thứ tự ưu tiên, đây là **sự cố nguồn (đã giải thích)**, không phải lỗi số đo và không phải rò.
- **Ngoài lần đó chỉ có 1 khung bị gắn:** gai áp lực BD75 lúc 12/12 06:00. Áp lực BD75 vốn chưa dùng để báo.
- **Không có đứng số hay về 0 nào khác** trong 21 ngày.

## 4. Mất số và tình trạng "thiếu dữ liệu" của DMA

| Tình huống | AI làm |
|---|---|
| Thiếu số ở **đồng hồ vào hoặc ra bất kỳ** của DMA | Lưu lượng ròng của DMA không tính được ở các khung đó (bỏ trống, không đoán) |
| Đêm thiếu quá 2 trên 16 khung | Đêm không hợp lệ; không tính là đêm bình thường (không đề xuất đóng) và không tính là đêm bất thường |
| Thiếu từ 1 giờ trở lên ở đồng hồ của DMA | `ai.dma_status` = `INSUFFICIENT`, lý do `MISSING`, hoặc `INLET_OUTLET_MISSING` với DMA vào − ra |
| Đứng số, về 0 bất thường | Sự kiện `DATA_ERROR` (luật `DATA_RULE`) ở đồng hồ đó; các khung đó bị loại khỏi học và khỏi luật nghi rò. Khi kéo dài thì DMA `INSUFFICIENT`, lý do `STUCK` |
| Khoảng trống dài (như 08–13/11, 14–16/11) | Luật đêm cần ít nhất 14 đêm hợp lệ; luật 15 phút cần ít nhất 7 ngày sạch. Sau khoảng trống, AI tự nối lại khi đủ số |

## 5. Chưa bắt được

- **Đồng hồ lệch dần** (sai số tăng chậm, lệch hệ số). Với một DMA chỉ có một đồng hồ, hiện tượng này trông giống hệt rò tăng dần. Cách kiểm là **cân bằng nước theo tháng** (lượng vào so với hoá đơn) và kiểm định đồng hồ. Nên ghi vào lý do giảm độ tin cậy khi có.
- **Lỗi trùng đúng lúc có thao tác** không phân biệt được với thao tác; theo thứ tự ưu tiên thì xếp là "đã giải thích".
- **Áp lực BD75** quá thấp (khoảng 2 m) nên không bắt được về 0.

## 6. Dùng ở code sản phẩm

- Chạy các bộ `STUCK`, `SPIKE`, `ZERO`, `GAP`, `P_ALONE` trên từng đồng hồ trước luật nghi rò, với tham số như mục 2.
- Khung bị gắn thì bỏ khỏi học mức bình thường và khỏi luật nghi rò, ở **mọi DMA dùng đồng hồ đó** (kể cả DMA vào − ra).
- Mỗi lần chạy xét lại 3 ngày gần nhất, nên đoạn lỗi được gắn trọn từ đầu. Nghi rò đã mở vì lỗi thì chuyển `RETRACTED`, theo hợp đồng.
- Áp thấp đồng loạt, hoặc khung trùng nhật ký vận hành: xếp là `EXPLAINED`, đứng trước lỗi số đo.

## 7. File

- Code:
  - `analysis/buoc3_3_loi_so_do.py` (tính toán);
  - `analysis/buoc3_3_bieu_do.py` (biểu đồ, chỉ đọc file).
- Kết quả trong `reports/buoc3-3/`:
  - `co_that.csv`;
  - `bat_loi.csv`;
  - `nghi_ro_nham.csv`.
- Biểu đồ: `reports/buoc3-3.html`.
