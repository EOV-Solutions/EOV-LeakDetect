# Bước 2.2 — Dải bình thường

Ngày: 21/12/2026. Dữ liệu: Hà Nội, số dày 26/11–16/12 (6 DMA lưu lượng, 5 đồng hồ áp lực).

## 1. Làm gì

- **Dải = đường bình thường ± z × độ dao động.** Đường bình thường lấy từ bước 2.1. Độ dao động chỉ học từ các ngày **trước** ngày đang xét.
- **Chọn z** trên các ngày đến 09/12, theo chuẩn của tài liệu: trung bình không quá 1 điểm vượt dải mỗi ngày mỗi chuỗi. **Kiểm tra** trên 10–16/12, là những ngày không dùng để chọn.
- **Phép thử bất thường giả.** Cộng một lượng vào số thật của ngày kiểm tra, kéo dài 1 giờ, mỗi 3 giờ một lần: lưu lượng +10…100% lưu lượng trung bình của DMA, áp lực −0,5…5 m. Dải của ngày D không thấy chính ngày D, nên phép thử công bằng.
- **So công bằng.** Thay z liên tục, rồi so các cách **ở cùng một mức báo nhầm**. Một cách có thể "bắt nhiều" chỉ vì nó báo nhầm nhiều.

| Cách | Đường bình thường | Độ dao động |
|---|---|---|
| **2b_res** | 2b | Sai số của 2b trên các ngày trước (bỏ từng ngày ra để dự báo nó), riêng cho từng khung giờ trong ngày, tối thiểu 3% |
| 2b_doc | 2b | Theo công thức tài liệu: độ phân tán (MAD) của các giá trị 2b dùng, tối thiểu 3% |
| co_dinh | Một mức chung | Độ phân tán của mọi giá trị 28 ngày |
| chr2_q, tfm_q | Chronos-2, TimesFM 2.5 | Khoảng 10–90% mô hình tự đưa ra (tham chiếu) |
| Đêm 2a | Trung vị ≤ 28 đêm trước | Độ phân tán của các đêm đó, tối thiểu 3%; z = 3 vì đến 09/12 mới có khoảng 5 đêm để chọn |

Vùng cấp nước theo lịch (34-DMA1, áp lực BD75) dùng **đúng khung giờ**, không lấy khung trước và sau, để không làm nhoè các bậc đổi lúc 6, 10, 16, 22 giờ.

## 2. Kết quả

### Lưu lượng 15 phút: chọn 2b_res, z = 3,2

- **Báo nhầm giữ đúng mục tiêu trên ngày kiểm tra:**
  - 0–0,9 điểm/ngày ở 5 DMA có đồng hồ riêng;
  - 1,5 điểm/ngày ở DMA 44.1.

  Khoảng 90% phủ được 86–92% số điểm, tức gần đúng 90% như lý thuyết.
- **Cùng mức báo nhầm 1 điểm/ngày, tỉ lệ bắt được bất thường +30% trong 1 giờ:**

| DMA | 2b_res | Chronos-2 | TimesFM | 2b_doc | Ngưỡng cố định |
|---|---|---|---|---|---|
| 34-DMA1 | 100% | 100% | 100% | 97% | 49% |
| Ô 44 | 88% | 92% | 51% | 75% | 12% |
| DMA 44.4 | 77% | 77% | 65% | 69% | 15% |
| DMA 44.3 | 40% | 42% | 46% | 41% | 12% |
| DMA 44.2 | 30% | 36% | 36% | 36% | 14% |
| DMA 44.1 | 0% | 23% | 0% | 0% | 8% |
| **Gộp 6 DMA** | **61%** | **70%** | 55% | 56% | **21%** |

- **Ngưỡng cố định kém hơn rõ rệt ở mọi DMA,** chỉ bằng khoảng 1/3. Dải theo khung giờ đã được chứng minh tốt hơn.
- **2b_res ngang Chronos-2 ở 5 DMA có đồng hồ riêng** (chênh 0–6 điểm). Chronos-2 hơn khi gộp chủ yếu nhờ DMA 44.1.

  Ngoài ra, ở z chọn trên ngày hiệu chỉnh, Chronos-2 **tự tin quá mức**: sang ngày kiểm tra nó vượt dải 2,1 điểm/ngày ở DMA 44.2 và 1,6 ở DMA 44.3.

  Vì vậy chọn 2b_res: đơn giản, giải thích được, giữ đúng mức báo nhầm. Chronos-2 giữ làm tham chiếu.
- **Cỡ bắt được ở z = 3,2** (gộp mọi khung giờ):

| Cỡ thêm, 1 giờ | +10% | +20% | +30% | +50% | +75% | +100% |
|---|---|---|---|---|---|---|
| % bị bắt | 11% | 30% | 47% | 72% | 93% | 99% |

  **Ban đêm bắt tốt hơn nhiều** (+20% bắt 69%, +30% bắt 88%), vì cùng một lượng nước là phần lớn hơn của lưu lượng đêm. Ban ngày và buổi tối kém nhất.

  **Kết luận:** lớp 15 phút để bắt vỡ ống và sự cố lớn, cỡ từ một nửa lưu lượng trung bình trở lên. Rò nhỏ phải bắt ở lớp đêm.

### Lưu lượng đêm: 2a, z = 3

| Cỡ thêm vào lưu lượng đêm | +5% | +10% | +20% | +30% | +50% |
|---|---|---|---|---|---|
| 2a | 9% | 12% | 38% | **69%** | 94% |
| Chronos-2 | 9% | 9% | 12% | 41% | 84% |
| TimesFM | 6% | 9% | 19% | 47% | 91% |

- Báo nhầm nền: 3%, tức 1 đêm trên 32 đêm kiểm tra (đêm 16/12 ở DMA 44.2).
- **2a tốt hơn hai mô hình nền tảng ở lớp đêm.**
- **Một đêm đơn lẻ chỉ bắt chắc khi lệch từ khoảng +30% trở lên.** Mức tăng dần ở DMA 44.2 (+19% trong 3 tuần) **không** bị đánh dấu, vì mức nền cũng tăng theo. Việc bắt mức tăng dần thuộc bước 3: luật cộng dồn nhiều đêm, như CUSUM hoặc so 7 đêm gần nhất với 28 đêm trước.

### Áp lực 15 phút: 2b_res, z = 2,1

- **4 đồng hồ Kim Nỗ ổn:**
  - 0–0,4 điểm/ngày trên ngày kiểm tra;
  - áp lực giảm 2 m trong 1 giờ bị bắt 85–100%, giảm 1 m bắt 15–33%.
- **Lần mất áp đã biết 02/12 22:00 → 03/12 09:00** (khoảng này không dùng để học hay chấm):
  - bị đánh dấu ở 70101 (33/44 khung) và 70201 (28/44 khung);
  - **không** bị đánh dấu ở BD75, vùng khác. Đúng như mong muốn.
- **Áp lực BD75 chưa dùng được để báo.** Mức áp ở đây chỉ khoảng 2 m mà nhảy 1–7 m theo lịch cấp nước, nên vượt dải 5 điểm/ngày. Vì z dùng chung, BD75 kéo z của cả nhóm xuống. **Đề xuất:** BD75 chỉ hiển thị, không dùng để báo, cho tới khi có thêm dữ liệu hoặc có z riêng.

### DMA 44.1 (vào − ra)

- Mọi cách đều yếu: bất thường +30% chỉ bắt được 0–23%, vì đây là hiệu của 4 đồng hồ nên sai số cộng dồn.
- Chỉ trông vào DMA này cho bất thường rất lớn.

## 3. Chọn

| Lớp | Chọn | Tham chiếu |
|---|---|---|
| Lưu lượng 15 phút | 2b + độ dao động từ sai số quá khứ, z = 3,2 | Chronos-2 |
| Lưu lượng đêm | 2a, z = 3 | Chronos-2, TimesFM |
| Áp lực 15 phút | 2b + độ dao động từ sai số quá khứ, z = 2,1 (trừ BD75) | Chronos-2 |
| So sánh | Ngưỡng cố định chỉ để so | |

## 4. Giới hạn

- **Mới có 7 ngày kiểm tra.** Một số DMA chỉ có 2–6 ngày để chọn z, như DMA 44.4 hay 44.3.
- **z tốt nhất của từng DMA khác nhau,** từ 1,2 đến 4,3. Hiện dùng z chung; khi có đủ khoảng 4 tuần thì chọn z riêng từng chuỗi và chọn lại định kỳ.
- **Bất thường giả là bậc vuông 1 giờ.** Rò thật có thể tăng dần. Phần này sẽ thử ở bước 3.
- **Khác định nghĩa đêm:** hợp đồng dùng trung vị các số đo 01–05 giờ, còn phân tích dùng trung bình của 4 giờ. Cần thống nhất một cách.

## 5. File

- Code:
  - `analysis/buoc2_2_dai_binh_thuong.py` (tính toán);
  - `analysis/buoc2_2_bieu_do.py` (biểu đồ, chỉ đọc file).
- Kết quả trong `reports/buoc2-2/`:
  - `chon_z.csv`;
  - `danh_gia.csv`;
  - `danh_doi_bao_nham_bat_duoc.csv`;
  - `thu_bat_thuong_gia.csv`;
  - `su_kien_da_biet.csv`;
  - `dai_15p_*.csv`, `dai_dem_*.csv`.
- Biểu đồ: `reports/buoc2-2.html`.
