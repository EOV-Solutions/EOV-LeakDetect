# Bước 2.1 — Đường bình thường (Hà Nội)

| | |
|---|---|
| Ngày | 21/12/2026 |
| Code | `analysis/buoc2_1_duong_binh_thuong.py` (thống kê), `analysis/buoc2_1_foundation.py` (mô hình nền tảng), `analysis/buoc2_1_bieu_do.py` (biểu đồ) |
| Số liệu | `reports/buoc2-1/` (`danh_gia_15p.csv`, `danh_gia_dem.csv`, `du_bao_*.csv`) |
| Biểu đồ | `reports/buoc2-1.html` |

## 1. Cách làm

- **Đầu vào:**
  - số đo 15 phút và bảng nối đồng hồ – DMA lấy từ DB;
  - 3 đoạn vận hành / mất áp bị loại ra (17/11; 01/12; 02/12 22h → 03/12 09h).
- **Học đi tới:**
  - Lúc 00:00 ngày D, đường bình thường cho 96 khung của ngày D chỉ được tính từ số **trước D**, tối đa 28 ngày.
  - Ngày D được chấm khi đã có ít nhất 7 ngày để học.
  - Lớp đêm: đêm D dự báo từ các đêm trước.
- **Ngày được chấm:**
  - 03–04/12 → 16/12: 13–15 ngày.
  - DMA 44.3: 9 ngày. DMA 44.4: 3 ngày. DMA 44.1: 8 ngày.
- Mọi cách được chấm trên **cùng một tập điểm**. Các đoạn vận hành không được học, không được chấm.
- **Chỉ số chấm** là sai số tương đối (WAPE) = tổng |đoán − thật| / tổng |thật|.

## 2. Các cách đã thử

| Mã | Cách |
|---|---|
| `2b` | Tài liệu khung: khung k−1, k, k+1 của các ngày cùng loại (ngày thường / cuối tuần) trong 28 ngày, lấy trung vị |
| `rd` | R&D: cùng khung, 28 ngày, lấy trung vị |
| `2b_cu` | 2b, thêm số thưa trước 26/11 |
| `giai_doan` | Trung vị theo giai đoạn trong ngày |
| `co_dinh` | Ngưỡng cố định: một mức cho cả ngày |
| `2a` / `2a_day` | Lớp đêm: trung vị tối đa 28 đêm, có hoặc không có đêm số thưa |
| `tfm`, `chr`, `chr_base`, `chr2` | TimesFM 2.5, Chronos-Bolt small/base, Chronos-2. Dùng nguyên, không học thêm; xem cùng số mà 2b được xem |

TimesFM 3.0 **không chạy** vì giấy phép chỉ cho dùng phi thương mại.

## 3. Kết quả (WAPE %)

**Lưu lượng, cả ngày:**

| DMA | 2b | R&D | Chronos-2 | TimesFM 2.5 | Ngưỡng cố định |
|---|---|---|---|---|---|
| Ô 44 | **8,8** | 10,1 | 9,4 | 10,3 | 39,7 |
| DMA 44.2 | 11,0 | 11,6 | **10,8** | 12,1 | 37,0 |
| DMA 44.3 | 12,6 | 15,3 | **11,2** | 12,8 | 45,2 |
| DMA 44.4 | 10,6 | 11,4 | 10,8 | 12,3 | 41,2 |
| DMA 44.1 | 25,4 | 26,2 | **25,0** | 26,3 | 55,8 |
| 34-DMA1 | 5,5 | 5,4 | **5,2** | 5,2 | 17,2 |

**Lưu lượng đêm, mỗi đêm một số:**

| DMA | 2a chỉ đêm số dày | 2a có đêm số thưa | Chronos-2 |
|---|---|---|---|
| Ô 44 | 6,8 | **4,7** | 5,5 |
| DMA 44.2 | 8,8 | 11,2 | **8,5** |
| DMA 44.3 | 7,0 | 7,0 | **6,1** |
| 34-DMA1 | 7,6 | **7,4** | 8,2 |

**Áp lực** (5 đồng hồ; sai số tuyệt đối, m):

| Đồng hồ | Mức | 2b cả ngày | 2b đêm | Ngưỡng cố định cả ngày |
|---|---|---|---|---|
| 70101 Tổng cấp Kim Nỗ | ~21 m | 0,36 | 0,32 | 0,40 |
| 70201 Thọ Đa | ~20 m | 0,38 | 0,31 | 0,58 |
| 70301 Đông | ~21 m | 0,36 | 0,28 | 0,56 |
| 70401 Đoài (3 ngày) | ~21 m | 0,36 | 0,22 | 0,69 |
| 81087 BD75 | ~2 m | 0,72 | 0,90 | 1,03 |

- Ban đêm, mô hình nền tảng sai ít hơn khoảng 0,1 m, tương đương độ nhảy số của cảm biến.
- Áp lực BD75 thấp và đổi bậc theo lịch cấp nước, nên khó đoán.

## 4. Kiểm tra lại

- **Tính tay một điểm** (Ô 44, 10/12 18:00, 2b): ra 102,0, trùng với file.
- **Không lọt số của tương lai:**
  - ngày chấm đầu tiên là 04/12, khi đã có đủ 7 ngày học;
  - đầu vào của mô hình nền tảng kết thúc lúc 23:45 ngày D−1.
- **Số thưa trước 26/11 không cùng mức với số dày:**
  - Áp lực đêm ở đồng hồ tổng trước 25/11 trung bình 20,6 m, từ 26/11 là 21,5 m (cao hơn khoảng 1 m). Vì vậy 2a có đêm số thưa sai gấp 3 lần ở áp lực (2,9% so với 1,0%).
  - Thay đổi này trùng đúng lúc đổi cách ghi số ngày 25/11. Chưa rõ áp lực thật đã đổi hay chỉ do cách ghi.
  - Với lưu lượng thì lúc tốt hơn, lúc kém hơn.
- **Điểm yếu nhỏ của phần mô hình nền tảng:** đầu vào phải liền mạch, nên đoạn vận hành (cả ngày 01/12) được nội suy thành đường thẳng. Việc này hơi bất lợi cho các mô hình này.
- **Mô hình nền tảng nhỉnh hơn ở lớp đêm vì bám theo mức gần đây.** Ví dụ DMA 44.2: đêm 11/12 lưu lượng cao, ngày 12/12 TimesFM đã nâng mức bình thường lên 8,9, trong khi 2a giữ 8,2. Đây là hiện tượng "nuốt rò".

## 5. Chọn

| Lớp | Chọn | Lý do |
|---|---|---|
| 15 phút (lưu lượng và áp lực) | **2b** | Tốt nhất hoặc ngang tốt nhất ở mọi DMA. Đúng theo tài liệu khung. Đơn giản, giải thích được, không nuốt rò, không cần GPU, không vướng giấy phép |
| Đêm (lưu lượng và áp lực) | **2a, chỉ đêm số dày** | Số thưa không cùng mức (áp lực lệch khoảng 1 m) và không giúp ổn định. Ô 44 tốt hơn khi có số thưa là chưa đủ để dùng |
| Tham chiếu | **Chronos-2** | Mô hình nền tảng tốt nhất, nhưng chỉ ngang 2b (chênh dưới 1,5 điểm, trong khi chỉ có 8–15 ngày chấm) |
| Không dùng | R&D, theo giai đoạn, 2b có số thưa, TimesFM, Chronos-Bolt | Không hơn 2b |
| Chỉ để so | Ngưỡng cố định | Sai gấp 2–4 lần. Giữ lại làm "đường ngưỡng cố định" trong yêu cầu |

**Giới hạn:** mỗi DMA chỉ có 8–15 ngày được chấm, nên chênh lệch dưới 1–2 điểm chưa có ý nghĩa. Cần chạy lại khi eKMap có thêm số. Khi đủ 8 tuần, chạy thêm LightGBM và Chronos-2 có biến phụ (áp lực, đồng hồ tổng).
