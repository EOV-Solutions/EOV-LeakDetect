# Bước 3.2 — Luật 15 phút: bắt vỡ ống, cờ gấp

Ngày: 21/12/2026. Dữ liệu: Hà Nội, các ngày đã có dải 2.2 (khoảng 04/12–16/12).

## 1. Thử thế nào

**Phần lệch của mỗi khung** = (số đo − đường bình thường 2b) / độ dao động, lấy từ dải đã chọn ở bước 2.2. Khung trùng thao tác vận hành đã biết thì bỏ ra; những khung đó thuộc loại "đã giải thích".

**Các luật:**
- **k trên m khung vượt:** ít nhất k trong m khung gần nhất lệch quá z lần độ dao động. Ví dụ: 4/4, 6/8 (luật dùng ở Huế), 8/12.
- **Trung bình m khung** vượt ngưỡng c.
- **CUSUM** trên phần lệch.

Sự kiện mở khi luật có điều kiện mà 48 giờ trước đó không có, theo khoảng gom 48 giờ của hợp đồng.

**Báo nhầm** đếm thẳng trên số thật: 50 DMA-ngày ở 5 DMA có đồng hồ riêng. Mỗi sự kiện nhầm tương đương khoảng 0,6 sự kiện mỗi DMA mỗi tháng. **Độ phân giải còn thô.**

**Vỡ ống giả.** Cộng thêm +20…100% lưu lượng trung bình của DMA vào ngày thật, kéo dài 2 hoặc 6 giờ, bắt đầu mỗi 2 giờ một lần. Dải của ngày D không thấy chính ngày D, nên phép thử công bằng.

## 2. Kết quả

- **Đa số luật mở cùng 2 sự kiện trên số thật** ở 5 DMA (xem mục 3). Vì vậy, với 50 ngày đang có, chọn chặt hơn hay lỏng hơn một chút không làm đổi số báo nhầm. Chỉ các luật rất chặt mới về 0 sự kiện, và chúng bắt kém hơn nhiều (vỡ ống +50% trong 2 giờ chỉ bắt khoảng 67%).
- **Luật Huế 6/8 không tốt hơn 4/4:** bắt ít hơn (81% so với 84% với vỡ ống +50% trong 2 giờ) và chậm hơn khoảng 30 phút.

**Luật chọn: 4 khung liền (1 giờ), mỗi khung lệch quá 2,5 lần độ dao động.**

| Cỡ vỡ ống (% lưu lượng trung bình) | +20% | +30% | +50% | +75% | +100% |
|---|---|---|---|---|---|
| Kéo dài 2 giờ: % bị bắt | 42% | 58% | 84% | 97% | 100% |
| Kéo dài 6 giờ: % bị bắt | 64% | 76% | 95% | 100% | 100% |

- Độ trễ trung vị là 3 khung (45 phút), tức chỉ chậm hơn ngưỡng tối thiểu 1 giờ một chút.
- Quy ra lượng nước, 50% lưu lượng trung bình là khoảng:
  - 11 m³/h ở DMA 44.2;
  - 28 m³/h ở Ô 44.
- DMA 44.1 (vào − ra) yếu: vỡ ống +50% kéo dài 2 giờ chỉ bắt được 36%, kéo dài 6 giờ được 66%.

## 3. Hai sự kiện trên số thật

| DMA | Lúc | Nhận xét |
|---|---|---|
| Ô 44 | Thứ Bảy 05/12, 11:00–12:30 | Cao hơn bình thường khoảng 20 m³/h trong 1,5 giờ. Các DMA con khi đó chưa có dải nên không đối chiếu được. Có thể là dùng nước cuối tuần: lúc đó mới có rất ít ngày cuối tuần trong lịch sử. **Chưa rõ** |
| DMA 44.2 | 16/12, khoảng 01:45 | Đêm 16/12 cao (10,9 so với khoảng 8 m³/h). Trùng DMA mà luật đêm (bước 3.1) mở sự kiện từ 11/12. Theo hợp đồng, hai luồng gộp vào **một** sự kiện, luồng `BOTH` |

## 4. Cờ gấp

**Định nghĩa.** Gắn cờ gấp khi có đủ ba điều:
- luật 15 phút đang có điều kiện;
- áp lực **của đồng hồ vào chính DMA đó** dưới dải (ít nhất 2 trong 4 khung gần nhất);
- **không** phải tụt áp đồng loạt.

**Tụt áp đồng loạt** là khi ít nhất 2 đồng hồ áp lực Kim Nỗ, và ít nhất một nửa số đồng hồ đang có dải, cùng dưới dải trong một khung. Trường hợp này là sự cố nguồn, nên sự kiện thuộc loại "đã giải thích", không phải vỡ ống.

**Kết quả:**
- **Trên số thật:** không khung nào bị gắn cờ gấp.
- **Vỡ ống giả 2 giờ kèm áp lực giảm giả** (% được gắn gấp):

| Áp lực giảm | 0,5 m | 1 m | 2 m | 3 m |
|---|---|---|---|---|
| Vỡ ống +100% | 1–9% | 16–38% | 98–100% | 99–100% |
| Vỡ ống +50% | 0–8% | 10–38% | 51–94% | 52–94% |

Cờ gấp bắt chắc khi áp lực tụt từ khoảng 2 m trở lên. Khi vỡ ống +50%, cờ gấp bị giới hạn bởi chính luật lưu lượng (bắt 84%).

**Giới hạn:**
- 34-DMA1 không có cờ gấp từ áp lực, vì áp lực BD75 chưa dùng được (bước 2.2).
- Chưa có vỡ ống thật để biết áp lực thật sự giảm bao nhiêu.
- Lần mất áp 02–03/12 xảy ra trước khi có dải (cần 7 ngày sạch), nên không kiểm được ở đây. Ở bước 2.2, với dải 5 ngày, áp lực 70101 và 70201 cùng bị đánh dấu, đúng là trường hợp "đồng loạt".

## 5. Giới hạn chung

- **Mới có 50 DMA-ngày để đếm báo nhầm.** Khi eKMap có số lại cần đếm lại, và chỉnh z của luật nếu báo nhầm thật quá cao.
- **Bất thường cuối tuần** sẽ giảm khi có đủ ngày cuối tuần trong lịch sử. 2b dùng riêng ngày cùng loại từ khi có ít nhất 3 ngày như vậy.

## 6. Dùng ở code sản phẩm

- Thay luật tạm `DAY15_PROVISIONAL` bằng `DAY15_K4M4` trong `ai.method`, với các tham số:
  - z = 2,5 trên độ dao động của dải 2.2;
  - 4 trên 4 khung;
  - gom trong 48 giờ.
- Cờ gấp `URGENT_PRESSURE`:
  - áp lực đồng hồ vào dưới dải ít nhất 2 trên 4 khung, z áp lực = 2;
  - không tụt đồng loạt.
- Gộp với luật đêm: một sự kiện `LEAK` mỗi DMA, `stream` = `NIGHT`, `DAY15` hoặc `BOTH`.

## 7. File

- Code:
  - `analysis/buoc3_2_luat_15p.py` (tính toán);
  - `analysis/buoc3_2_bieu_do.py` (biểu đồ, chỉ đọc file).
- Kết quả trong `reports/buoc3-2/`:
  - `bao_nham.csv`;
  - `bat.csv`;
  - `thuc_te.csv`;
  - `khan.csv`.
- Biểu đồ: `reports/buoc3-2.html`.
