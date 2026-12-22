# Bước 3.4 — Vòng đời sự kiện nghi rò (luồng đêm)

Ngày: 21/12/2026.

**Câu hỏi của bước này:**
- Sự kiện có đóng đúng lúc sau khi sửa không?
- Sự kiện có đóng nhầm khi rò còn đó không?
- Các số của sự kiện (lưu lượng dư, lúc bắt đầu, xu hướng) có đúng không?

## 1. Thử thế nào

- **Mô phỏng.** Dùng bộ mô phỏng đêm của bước 3.1, với độ nhiễu thật của 5 DMA có đồng hồ riêng.
- **Rò giả.** Bậc +10/20/30% lưu lượng đêm, hoặc dốc tới +20% trong 14 đêm. Luật Mann–Whitney (3.1) phát hiện rò.
- **Sửa** 3–15 đêm sau khi phát hiện, theo ba kiểu:
  - **sửa hết** (rò về 0);
  - **sửa một nửa;**
  - **không sửa.**

  Khoảng 730 sự kiện cho mỗi kiểu.
- **Giữ mức nền khi sự kiện mở,** theo hợp đồng. Mức nền B là trung vị của 28 đêm so sánh lúc mở; σ là độ dao động của chúng.
- **Lưu lượng dư E** tính từ lúc rò bắt đầu ước lượng được, không tính từ cửa sổ 7 đêm.

**Các định nghĩa "về bình thường" đã so:**

| Mã | Định nghĩa |
|---|---|
| band3 | Một đêm ≤ B + 3σ: **đúng câu chữ hợp đồng** ("về dải bình thường 2 đêm liền") |
| band2 | Một đêm ≤ B + 2σ |
| quarter | Một đêm ≤ B + 0,25·E: "giảm gần bằng mức đã tăng", theo cách IWA kiểm sau sửa |
| **med3_q** | **Trung vị 3 đêm gần nhất ≤ B + 0,25·E.** Quay lại nghi rò chỉ khi trung vị 3 đêm > B + 0,5·E. Kết thúc khi trung vị 7 đêm ≤ B + 0,25·E |
| med5_q | Như med3_q nhưng trung vị 5 đêm |

## 2. Kết quả đóng sự kiện

| Định nghĩa | Sửa hết: đề xuất đóng trong 7 đêm | Số đêm tới đề xuất | Sửa hết: kết thúc trong 14 đêm | **Đề xuất đóng trước khi sửa** | Sửa nửa: kết thúc nhầm | Không sửa: kết thúc nhầm |
|---|---|---|---|---|---|---|
| band3 (hợp đồng) | 52% | 1 | 95% | **74%** | 90% | **47%** |
| band2 | 78% | 1 | 86% | 51% | 66% | 21% |
| quarter | 91% | 2 | 31% | 8% | 4% | 0,3% |
| **med3_q** | **88%** | **2** | **72%** | **7%** | 21% | **1,6%** |
| med5_q | 80% | 4 | 75% | 3% | 23% | 1,7% |

**Câu chữ hợp đồng hiện tại không dùng được.** "Về dải bình thường 2 đêm liền" là so từng đêm với dải ±3σ. Với rò nhỏ, phần rò chỉ cỡ 1–2σ, nên **rò còn nguyên mà đêm vẫn nằm trong dải**:
- 74% sự kiện bị đề xuất đóng **trước khi** sửa;
- 47% sự kiện không sửa vẫn bị **kết thúc**.

**Chọn med3_q:**
- đề xuất đóng nhanh: trung vị 2 đêm sau sửa;
- ít khi đóng nhầm: rò không sửa chỉ 1,6% bị kết thúc nhầm;
- ít "lên xuống" (0,5 lần quay lại mỗi sự kiện).

Chi tiết theo cỡ rò (med3_q):

| Rò | Đề xuất đóng trước khi sửa | Sửa hết: đề xuất trong 7 đêm | Sửa hết: kết thúc trong 14 đêm | Sửa nửa: kết thúc nhầm | Không sửa: kết thúc nhầm |
|---|---|---|---|---|---|
| Bậc +10% | 27% | 76% | 62% | 43% | 7% |
| Bậc +20% | 1% | 92% | 77% | 23% | 0,1% |
| Bậc +30% | 0% | 96% | 87% | 11% | 0% |
| Dốc +20% | 3% | 85% | 60% | 11% | 0% |

**Giới hạn không vượt được:**
- **Rò +10%** (khoảng 1,5σ mỗi đêm) nằm sát ngưỡng phát hiện, nên mở và đóng đều kém chắc chắn.
- **"Sửa một nửa"** với rò nhỏ, phần còn lại chỉ 5–10%, không phân biệt được với "sửa hết" bằng lưu lượng đêm.

**Hệ quả cho người dùng:** "Đề xuất đóng" chỉ là gợi ý. Người đóng cảnh báo vẫn là điều hành viên. Nhãn "Chưa giảm sau sửa" (`NOT_REDUCED_AFTER_REPAIR`) có ích khi rò lớn.

## 3. Số liệu sự kiện lúc mở

Đo trên các lần sửa hết.

| Rò | Phát hiện sau (đêm, trung vị) | Sai lưu lượng dư (trung vị; 25–75%) | Sai nếu tính bằng cửa sổ 7 đêm | Sai thời điểm bắt đầu (trung vị) | Bắt đầu đúng ±2 đêm |
|---|---|---|---|---|---|
| Bậc +10% | 6 | +11% (−6…+43%) | +5% | 0 đêm | 63% |
| Bậc +20% | 4 | −1% (−22…+13%) | −19% | 0 đêm | 86% |
| Bậc +30% | 4 | −2% (−19…+10%) | −20% | 0 đêm | 90% |
| Dốc +20% | 9 | −10% (−32…+16%) | −19% | +3 đêm | 36% |

- **Thời điểm bắt đầu:** tìm bằng điểm đổi (CUSUM) trên 21 đêm gần nhất. Kết quả đúng tới từng đêm với rò bậc.
- **Lưu lượng dư:** tính từ điểm đổi đó, thì hết lệch thấp khoảng 20% so với cách lấy 7 đêm gần nhất.
- **Xu hướng:** đòi Kendall p < 0,05 và mức thay đổi ≥ max(σ, 0,25·E) mỗi 7 đêm.
  - Rò bậc được báo **ổn định** đúng 98–99%, nên không báo "đang tăng" nhầm.
  - Rò dốc lúc vừa mở **chưa** được báo "đang tăng" (1%). Lúc đó mới có khoảng 9 đêm, chưa đủ chắc. Xu hướng sẽ được cập nhật ở các lần chạy sau khi có thêm đêm.
- **Lượng mất (m³)** = lưu lượng dư × số giờ, cộng từ lúc bắt đầu. Rò thật thường lớn hơn vào ban đêm vì áp lực cao hơn. Vì vậy dùng ×24 giờ là ước lượng **trên**. Nên hiển thị là "lượng nước vượt mức bình thường", như hợp đồng đã định nghĩa.

## 4. Sau khi đóng: học lại mức bình thường thế nào

Sửa hết, sự kiện kết thúc, rồi 10 đêm sau có rò mới +15%:

| Cách | Bắt rò mới trong 14 đêm | Độ trễ | Mở nhầm trước rò mới |
|---|---|---|---|
| Học lại chỉ từ sau khi đóng (câu chữ hợp đồng 6.5) | 82% | 6 đêm | 0% |
| **Giữ các đêm trước sự kiện + các đêm sau khi đóng, bỏ các đêm của sự kiện** | **96%** | **4 đêm** | 2% |

**Chọn cách thứ hai cho lý do đóng "Đã sửa xong".** Cách học lại từ đầu làm AI "mù" khoảng 2 tuần sau mỗi lần sửa, vì cần đủ 14 đêm.

Với lý do "Thay đổi vận hành" hoặc "Nhu cầu dùng nước hợp lệ", mức mới là mức thật, nên vẫn học lại từ sau khi đóng, đúng như hợp đồng.

## 5. Cần sửa câu chữ ở hợp đồng (mục 6.3 và 6.5)

Đây là chi tiết phương pháp. Theo nguyên tắc của hợp đồng, nó nên nằm ở `ai.method`, không ghi số cứng. Đề xuất:

1. **6.3, `ONGOING` → `CLOSE_SUGGESTED`:**
   - Hiện tại: "Lưu lượng đêm trở về dải bình thường 2 đêm liền".
   - Sửa thành: "Lưu lượng đêm **giảm gần hết mức đã tăng**, xét trên vài đêm liền (luật cụ thể ở `ai.method`)".
2. **6.3, `CLOSE_SUGGESTED` → `ENDED`:**
   - Hiện tại: "Bình thường 7 đêm liền".
   - Sửa thành: "**Bảy đêm**, tính từ đêm đầu tiên trở lại bình thường, **nhìn chung** đã về mức trước sự kiện". Mốc 7 đêm giữ nguyên.
3. **6.5, đóng với lý do "Đã sửa xong":**
   - Hiện tại: "Học lại mức bình thường từ các đêm sau `repaired_at`".
   - Sửa thành: "**Bỏ các đêm của sự kiện** khỏi lịch sử học; giữ các đêm trước sự kiện và các đêm sau sửa".

Cả ba sửa đổi **không đổi giao diện** giữa AI và app (cùng trạng thái, cùng `change_reason`). Chỉ đổi luật AI dùng bên trong.

## 6. Luật đưa vào code sản phẩm (`ai.method`)

| Việc | Luật |
|---|---|
| Mở sự kiện (đêm) | Mann–Whitney, 7 đêm so với 28 đêm trước, α = 0,01 (bước 3.1) |
| Mức nền khi mở | B, σ của 28 đêm so sánh; giữ nguyên khi sự kiện mở |
| Thời điểm bắt đầu | Điểm đổi CUSUM trên 21 đêm gần nhất, với ngưỡng B + E₀/2 (E₀ = trung vị 7 đêm − B) |
| Lưu lượng dư | Trung vị các đêm từ lúc bắt đầu − B; cập nhật mỗi đêm |
| Đề xuất đóng | Trung vị 3 đêm ≤ B + 0,25·E, hai đêm liền |
| Quay lại (`RESUMED`) | Trung vị 3 đêm > B + 0,5·E |
| Kết thúc | Từ lúc đề xuất ít nhất 6 đêm, và trung vị 7 đêm ≤ B + 0,25·E |
| Xu hướng | Theil–Sen trên các đêm từ lúc bắt đầu (≥ 5 đêm), Kendall p < 0,05, mức đổi ≥ max(σ, 0,25·E) mỗi 7 đêm |
| Sau "Đã sửa xong" | Bỏ đêm của sự kiện; mức nền học từ đêm trước sự kiện và đêm sau đóng |

## 7. File

- Code: `analysis/buoc3_4_vong_doi.py`.
- Kết quả trong `reports/buoc3-4/`:
  - `dong.csv` (đóng sự kiện);
  - `so_lieu.csv` (số liệu lúc mở);
  - `ro_lai.csv` (rò lại sau khi đóng).
