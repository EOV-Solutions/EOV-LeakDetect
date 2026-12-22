# Bước 3.1 — Luật đêm: từ lưu lượng đêm tới sự kiện nghi rò

Ngày: 21/12/2026. Dữ liệu: Hà Nội, các đêm có số dày 26/11–16/12.

## 1. Lưu lượng đêm tính thế nào

**Trung vị các số đo 15 phút từ 01:00 tới 05:00**, đúng như hợp đồng. Đêm hợp lệ khi có ít nhất 14 trên 16 khung và không trùng thao tác vận hành đã biết.

Đã so với trung bình của 4 giờ (cách dùng ở bước 2.1). Độ nhiễu giữa các đêm:
- ở 5 DMA có đồng hồ riêng, hai cách tương đương, chênh 0–3 điểm %, cách nào thấp hơn tuỳ DMA;
- ở DMA 44.1, trung vị ít nhiễu hơn hẳn (39% so với 71%).

Vì vậy giữ trung vị, không cần sửa hợp đồng.

## 2. Thử thế nào

**Các luật.** Mỗi luật cho biết đêm nào "có điều kiện". Sự kiện mở ở đêm có điều kiện mà 7 đêm hợp lệ trước đó đều không có.

| Luật | Ý |
|---|---|
| N đêm liền vượt dải (NC) | N đêm liền, lưu lượng đêm cao hơn mức nền (28 đêm trước) quá z lần độ dao động |
| CUSUM | Cộng dồn phần vượt; mức nền lấy ngay trước, hoặc lùi 7 đêm để khó "học rò" |
| Trung vị 7 đêm (M7) | Trung vị 7 đêm gần nhất so với 28 đêm trước đó |
| **Mann–Whitney (MW)** | Kiểm định một phía: 7 đêm gần nhất có cao hơn 28 đêm trước đó không |
| MW hoặc 1 đêm vượt xa | Thêm đường tắt cho rò lớn đột ngột |

**Mô phỏng.** Mỗi DMA chỉ có 9–21 đêm thật, nên tôi mô phỏng 1 năm đêm cho từng DMA từ **chính độ nhiễu thật** của nó:
- bỏ xu hướng tăng ở DMA 44.2 để mức tăng đó không bị tính là nhiễu;
- lấy mẫu lại theo khối 3 đêm, để giữ việc đêm này giống đêm trước.

**Rò giả** có hai dạng:
- **bậc:** tăng đột ngột +p%;
- **dốc:** tăng dần, sau 14 đêm thì đạt +p%.

Trong đó p là phần trăm lưu lượng đêm của DMA.

**Học rò thành bình thường có trong phép thử.** Mức nền được tính lại trên chuỗi đã thêm rò.

**Thước đo:**
- số sự kiện nhầm mỗi DMA mỗi tháng (trên chuỗi không có rò);
- % rò bị bắt trong 7 và trong 14 đêm;
- độ trễ.

DMA 44.1 tính riêng vì quá nhiễu.

## 3. Kết quả

### So công bằng ở cùng mức báo nhầm

Ở mức không quá 0,25 sự kiện nhầm mỗi DMA mỗi tháng, % bắt được trong 14 đêm:

| Luật | Tham số | Nhầm/DMA/tháng | Bậc +10% | Bậc +20% | Dốc +10% | Dốc +20% | Trên số thật |
|---|---|---|---|---|---|---|---|
| **MW** | α = 0,02 | 0,22 | **89%** | 97% | **63%** | 96% | Chỉ DMA 44.2, đêm 11/12 |
| **MW** | **α = 0,01** | **0,11** | 79% | 98% | 48% | 90% | **Chỉ DMA 44.2, đêm 11/12** |
| M7 | c = 1,25 | 0,23 | 74% | 96% | 44% | 86% | DMA 44.2 13/12; DMA 44.3 16/12 |
| CUSUM | lùi 7 đêm, k = 0,5, h = 4 | 0,22 | 70% | 75% | 55% | 76% | DMA 44.2 16/12 |
| NC | N = 3, z = 1 | 0,09 | 56% | 96% | 29% | 74% | Không |

- **Luật Mann–Whitney tốt nhất ở mọi mức báo nhầm,** cả với rò bậc lẫn rò dốc. Lý do: nó so cả nhóm 7 đêm với nhóm trước đó, nên không bị mức nền trượt theo rò.
- **Thêm đường tắt "1 đêm vượt xa" làm báo nhầm tăng gấp đôi,** mà số bắt được trong 14 đêm lại giảm. Lý do: một sự kiện nhầm mở trước sẽ che rò thật. Rò lớn đột ngột đã có lớp 15 phút lo.
- **CUSUM và "N đêm liền" kém hơn:** dải bị mức nền đuổi theo, đúng như đã thấy ở bước 2.2.

### Luật chọn: Mann–Whitney, α = 0,01

Báo nhầm khoảng **0,11 sự kiện mỗi DMA mỗi tháng**, tức khoảng 1,3 sự kiện mỗi DMA mỗi năm.

| Rò, % lưu lượng đêm | 5% | 10% | 15% | 20% | 30% | 50% |
|---|---|---|---|---|---|---|
| Bậc: bắt trong 7 đêm | 18% | 57% | 89% | 95% | 99% | 98% |
| Bậc: bắt trong 14 đêm | 37% | 79% | 96% | 98% | 99% | 98% |
| Dốc: bắt trong 14 đêm | 20% | 48% | 75% | 90% | 99% | 99% |
| Độ trễ trung vị (bậc / dốc), đêm | 7 / 10 | 5 / 10 | 5 / 9 | 4 / 9 | 4 / 7 | 4 / 6 |

Quy ra lượng nước, 15% lưu lượng đêm là khoảng:
- 1,2 m³/h ở DMA 44.2;
- 2,6 m³/h ở Ô 44;
- 0,45 m³/h ở DMA 44.3.

Rò cỡ này bị bắt 96% sau trung vị 5 đêm.

**Trên số thật, luật mở đúng một sự kiện: DMA 44.2, đêm 11/12.** Đó là DMA có lưu lượng đêm tăng dần mà bước 2.2 chưa bắt được. Các DMA khác không có sự kiện nào.

### DMA 44.1 (vào − ra)

- Luật chỉ bắt chắc rò từ khoảng +50% (bậc: 88%; +30%: 62%; +10%: 2%).
- Lưu lượng đêm DMA 44.1 chỉ khoảng 0,6 m³/h, nên 50% chỉ là khoảng 0,3 m³/h. Rò cỡ này đồng thời làm Ô 44 tăng khoảng 2%, chưa đủ để Ô 44 tự thấy.

## 4. Giới hạn

- **Độ nhiễu học từ 9–21 đêm.** Mô phỏng chưa có biến đổi theo mùa, theo tuần dài, hay nghỉ Tết. Báo nhầm thật có thể cao hơn mô phỏng, nên tôi chọn α = 0,01 (thận trọng) thay vì 0,02. Khi eKMap có số lại thì đo lại báo nhầm trên số thật.
- **Luật cần ít nhất 14 đêm hợp lệ** (7 đêm gần nhất và 7 đêm trước đó). Sau khi mới có số hoặc sau khi đổi sơ đồ cấp nước sẽ có khoảng 2 tuần chưa báo được. Trên số thật mới xét được vài đêm cuối; DMA 44.4 (9 đêm) chưa xét được.
- **Sự kiện ở DMA 44.2 chưa được kiểm hiện trường.** Đây vẫn là "nghi rò", chưa phải nhãn thật.
- **Khi đã mở sự kiện,** mức nền phải giữ nguyên (theo hợp đồng). Đóng sự kiện theo luật "2 đêm về bình thường" sẽ thử ở bước 3.4.

## 5. Dùng ở code sản phẩm

- Thay luật đêm tạm `NIGHT_PROVISIONAL` bằng `NIGHT_MW` trong `ai.method`, với các tham số:
  - đêm = trung vị 01:00–05:00, ít nhất 14 trên 16 khung;
  - 7 đêm gần nhất so với 28 đêm trước đó, tối thiểu 7 đêm;
  - α = 0,01, một phía;
  - không mở sự kiện mới trong 7 đêm sau đêm có điều kiện.
- Lưu lượng dư = trung vị 7 đêm gần nhất trừ trung vị 28 đêm trước đó.
- Thời điểm bắt đầu ước lượng = đêm đầu tiên trong 7 đêm gần nhất vượt mức nền.

## 6. File

- Code:
  - `analysis/buoc3_1_luat_dem.py` (tính toán);
  - `analysis/buoc3_1_bieu_do.py` (biểu đồ, chỉ đọc file).
- Kết quả trong `reports/buoc3-1/`:
  - `bao_nham.csv`;
  - `bat.csv`;
  - `thuc_te.csv`;
  - `dem_*.csv`.
- Biểu đồ: `reports/buoc3-1.html`.
