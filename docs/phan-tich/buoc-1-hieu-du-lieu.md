# Bước 1 — Hiểu dữ liệu lưu lượng, áp lực (Hà Nội)

| | |
|---|---|
| Ngày | 21/12/2026 |
| Script | `analysis/understand_data.py` (đọc từ DB, đúng như AI sẽ đọc) |
| Số liệu | `reports/hieu-du-lieu/*.csv` |
| Biểu đồ | `reports/hieu-du-lieu.html` |

## 1. Dữ liệu dùng và không dùng

| Nguồn | Dùng? | Vì sao |
|---|---|---|
| Số đo 15 phút từ API eKMap (5 đồng hồ) | **Dùng** | Nguồn chính, cũng là nguồn app sẽ lấy khi chạy thật |
| Lưu lượng Đoài (70401) từ file logger | **Dùng** | eKMap không có lưu lượng của đồng hồ này |
| Lớp đồng hồ tổng, ranh giới DMA, khách hàng (mã DMA) trên GIS | **Dùng** | Để dựng sơ đồ vào/ra |
| Hoá đơn tháng 11 | **Dùng** | Để đối chiếu với số đo |
| `hwc_raw.csv`, `hwc_so_lieu.csv` | Không | Giống hệt API (trùng 100% giờ và giá trị) |
| File logger 70101, BD75 | Không, chỉ dùng kiểm tra | Trùng API; dùng để xác nhận giờ "Z" là giờ VN |
| Mô hình EPANET (`model/O44.inp`) | Không | Dựng theo nhãn GIS sai (70401 ghi là Thọ Đa) và giả định thất thoát bằng 0 |
| Lớp ống, van, điểm đấu nối, ống dịch vụ | Chưa | Không cần để phát hiện; có thể dùng sau này khi khoanh vùng chỗ rò |
| Hoá đơn tháng 12 | Không | Kỳ hoá đơn chưa trọn tháng (thấp hơn tháng 11 khoảng 15%) |
| Số đo trước 26/11 | Chỉ để xem | Mỗi ngày chỉ có khoảng 40 trên 96 khung; không dùng để học dải bình thường |
| Hệ thống và kết quả mô phỏng Huế (`leakdetect-sim`, các thí nghiệm Huế) | Không | Hệ thống khác, dữ liệu khác. Phương pháp sẽ thử lại từ đầu trên dữ liệu Hà Nội |

## 2. Chất lượng số

- **Đủ liên tục từ 26/11 đến 16/12** (21 ngày, đủ 96 khung mỗi ngày).
  - **Số bắt đầu có từ khi lắp logger** (rà API từng tháng từ 01/2025, lúc tạo thiết bị trên eKMap, đến 21/12/2026; file logger cũng bắt đầu đúng các mốc này):
    - Kim Nỗ (cả 4 đồng hồ): **22/10 lúc 16:31**.
    - BD75: **06/11 lúc 07:51**.
    - Trước đó API trả rỗng. API không cắt bớt dòng: gọi một lần 30 ngày hay 30 lần mỗi lần 1 ngày đều ra đúng cùng số dòng. File logger không có dòng nào mà API thiếu.
  - **Giai đoạn 1, từ lúc lắp đến 25/11 lúc 15:00: số thưa.**
    - API có dòng 5 phút một lần ở phút :21–:56, nhưng phần lớn là **lặp lại** giá trị trước. Mỗi giờ chỉ có **khoảng 2 mẫu thật** (thường vào khoảng phút :30 và :45); nửa đầu mỗi giờ không có số.
    - Nhiều dòng hơn giai đoạn sau, nhưng ít thông tin hơn: phủ khoảng 45% khung 15 phút, mỗi ngày 19–24 giờ có số.
    - Kim Nỗ mất hẳn số từ 08/11 13:00 đến 13/11 15:40 và từ 14/11 20:00 đến 16/11 07:40. BD75 không bị hai khoảng này.
  - **Giai đoạn 2, từ 25/11 lúc 15:11 đến 17/12 01:00: đều 15 phút một mẫu thật** (phút :11, :26, :41, :56; Đoài :06, :21, :36, :51). Cả 5 đồng hồ ở hai khu đổi cùng một lúc, nên đây là thay đổi cấu hình phía hệ thống, không phải từng logger.
  - Đoài: lưu lượng chỉ có đến 11/12 14:45, vì file logger kết thúc ở đó.
  - eKMap: ngừng cập nhật cho cả project sau 01:00 ngày 17/12.
- **Không thấy lỗi kiểu đứng số hay nhảy vọt.** Không có khung nào đứng yên ≥ 2 giờ, không có khung nhảy vọt nào, không có số âm. Dòng chảy ngược chỉ có ở 4–5 khung, lớn nhất 3,2 m³/h.
- **Có hai lần mất áp từ nguồn** (`mat_ap.csv`). Cả 4 đồng hồ Kim Nỗ tụt áp cùng lúc, kể cả đồng hồ tổng:
  - **17/11, khoảng 01:15–03:00:** áp lực tụt từ 21 m xuống 7–10 m, lưu lượng gần như bằng 0.
  - **02/12 22:15 → 03/12 04:45:** áp lực tụt xuống 2–10 m. Khi có nước lại, lưu lượng vọt lên **158 m³/h** (bình thường khoảng 50) vì đường ống và bể chứa của dân được nạp lại.

  Đây là thao tác hoặc sự cố ở phía nguồn, **không phải rò**. Cần ghi vào nhật ký vận hành và bỏ khỏi dữ liệu học.
- **01/12 lúc 09:00 đổi cách cấp nước giữa Đông và Đoài** (đã nêu ở `GUI-DOI-APP.md` §5). Lần này áp lực không tụt.

## 3. Mỗi đồng hồ và DMA cho thấy gì

Các số dưới đây tính trên những ngày đủ số, và chỉ lấy giai đoạn sau lần đổi sơ đồ cấp nước gần nhất (`tom_tat.csv`).

| Đối tượng | m³/ngày | Dao động giữa các ngày | Lưu lượng đêm 01–05h | Đêm / trung bình | Dao động đêm |
|---|---|---|---|---|---|
| Ô 44 (Tổng cấp Kim Nỗ) | 1.337 | 6,5% | 17,4 m³/h | 29% | 10,7% |
| DMA 44.2 (Thọ Đa - Bắc) | 566 | 6,2% | 7,9 | 33% | 11% |
| DMA 44.3 (Đông, từ 02/12) | 275 | 9,2% | 2,9 | 25% | 12% |
| DMA 44.4 (Đoài, 02–10/12) | 411 | 6,0% | 5,1 | 30% | 17% |
| DMA 44.1 (vào − ra) | 110 | 5,9% | 0,64 | 14% | 67% |
| 34-DMA1 (BD75) | 167 | 2,6% | 5,3 | **76%** | 11% |

### Kim Nỗ (ô 44)

- **Dạng một ngày giống một khu dân cư:** thấp nhất lúc 2–3 giờ sáng, hai đỉnh lúc 7 giờ và 18 giờ. Đỉnh cao gấp khoảng 1,8 lần mức trung bình.
- **Ngày thường khác cuối tuần, nhưng chỉ ban ngày:**
  - Ngày thường có đỉnh sáng nhọn lúc 6–7 giờ (Tổng cấp ~82 m³/h), trưa thấp (~57).
  - Cuối tuần dậy muộn hơn, trưa cao hơn (~75).
  - Ban đêm hai loại ngày gần như giống hệt nhau.
  - Mức lệch (7,8 m³/h ở Tổng cấp) lớn hơn dao động thường ngày (5,7), nên đây là khác biệt thật. Tuy vậy mới có **6 ngày cuối tuần**.
- **Áp lực ở đồng hồ tổng gần như không đổi** (~21 m; tương quan với lưu lượng 0,06). Nước đến từ ống chính nên áp lực ở đây không phản ánh chuyện trong ô.
- **Áp lực ở đồng hồ các thôn có tụt theo lưu lượng:** từ ~21–22 m ban đêm xuống ~19 m giờ cao điểm tối, tức khoảng 0,05–0,1 m cho mỗi m³/h. Một lần vỡ ống phía sau sẽ làm áp lực ở đây tụt thêm. Đây là tín hiệu dùng được, kèm theo lưu lượng.
- **DMA 44.1 rất nhỏ** (72 khách, 110 m³/ngày, ban đêm 0,64 m³/h). Con số này là hiệu của 4 đồng hồ, nên sai số của các đồng hồ chiếm phần lớn: ban đêm dao động 67%, có 6 khung âm nhẹ (đến −0,3). Ở vùng này chỉ thấy được rò lớn hơn khoảng 1–2 m³/h. Ngưỡng chính xác sẽ đo ở bước 3.

### DMA 34 (BD75, Yên Phụ)

- **Lưu lượng chạy theo lịch cấp nước, không theo nhu cầu.** Lưu lượng đổi bậc đúng lúc 6:00, 10:00, 16:00, 22:00, ngày nào cũng vậy, kể cả cuối tuần. Lúc 6:15 và 16:15, **lưu lượng và áp lực cùng tăng**; lúc 10:15 và 22:15, **cùng giảm**. Nếu do dân dùng nhiều thì áp lực phải giảm khi lưu lượng tăng. Vậy nhiều khả năng phía cấp đang tăng áp theo lịch (6–10 giờ, 16–22 giờ); cần vận hành xác nhận.
- **Áp lực rất thấp:** 0,9–5 m, trung vị 2,2 m.
- **Ban đêm lưu lượng vẫn bằng 76% mức trung bình,** trong khi khu dân cư thường chỉ 20–40%. Có thể dân dùng bể chứa và nước chảy vào bể suốt đêm. **Cần hỏi vận hành để xác nhận.**
- **Hệ quả:** cách "xem lưu lượng đêm" ít ý nghĩa ở DMA 34. Bù lại, lưu lượng rất ổn định: dao động giữa các ngày chỉ 2,6%, ngày thường và cuối tuần như nhau. Dải bình thường theo khung giờ sẽ hẹp, nên dễ thấy khi mức nền tăng thêm. Nếu đổi lịch cấp nước thì phải có nhật ký vận hành, nếu không AI sẽ báo nhầm.

### Đối chiếu hoá đơn tháng 11 (m³/ngày)

| Vùng | Đồng hồ | Hoá đơn |
|---|---|---|
| Ô 44 | ~1.340 | 1.379 |
| DMA 44.2 | ~566 | 560 |
| DMA 44.3 + 44.4 (qua đồng hồ Đông, trước 01/12) | ~650 | 274 + 378 = 652 |
| DMA 44.1 + khách chưa gán DMA | ~110 | 81 + 86 = 167 |
| 34-DMA1 | ~170 | 171 |

**Số đo và hoá đơn khớp nhau trong vài %**, tức là thất thoát theo hoá đơn gần như bằng 0. Hai cách giải thích:
- kỳ đọc hoá đơn không trùng với tháng dương lịch;
- đồng hồ tổng đo thiếu một chút.

Không dùng hoá đơn để kết luận về thất thoát.

**Riêng DMA 44.1 chưa khớp** (110 so với 167). Có thể một phần trong 196 khách "chưa gán DMA" thực ra nằm ngoài vùng này.

## 4. Hệ quả cho bước 2 (dải bình thường)

1. **Khoảng học:** từ 26/11; với DMA 44.3 và 44.4 thì từ 02/12. Bỏ 02/12 22:00 → 03/12 08:00 và 17/11 (mất áp). Bỏ cả ngày 01/12 vì đổi sơ đồ.
2. **Ngày thường và cuối tuần:**
   - Ban đêm không cần tách.
   - Ban ngày ở Kim Nỗ có khác, nhưng mới có 6 ngày cuối tuần.
   - Bước 2 thử cả hai cách (tách / không tách) và so trên các ngày chưa dùng để học.
   - Ở DMA 34 thì không cần tách.
3. **Giờ cao điểm, thấp điểm** lấy theo dạng đường của từng nơi:
   - Kim Nỗ: đêm 01–05h, đỉnh sáng 06–08h, ban ngày, đỉnh tối 17–20h.
   - DMA 34: theo đúng các bậc của lịch cấp nước (22–06, 06–10, 10–16, 16–22).
4. **Áp lực:**
   - Học dải bình thường cho áp lực ở đồng hồ các thôn và ở BD75.
   - Đồng hồ tổng chỉ dùng để nhận ra lúc mất áp từ nguồn.
   - Khi mất áp từ nguồn, mọi đồng hồ tụt cùng lúc. Đó là dấu hiệu để AI xếp vào loại "do vận hành", không phải rò.
5. **DMA 44.1:** dải bình thường sẽ rộng tương đối, vì sai số của 4 đồng hồ cộng dồn. Phải nói rõ cỡ rò nhỏ nhất thấy được.

## 5. Câu hỏi cho vận hành Hawacom

1. 17/11 khoảng 01–03 giờ và 02/12 22:15 → 03/12 04:45: ở Kim Nỗ có cắt nước hay sự cố nguồn không?
2. 01/12 lúc 09:00 ở Kim Nỗ đã làm thao tác gì (mở van cấp riêng cho Đoài)?
3. DMA 34 (Yên Phụ): có lịch tăng áp 6–10 giờ và 16–22 giờ không? Khách hàng có dùng bể chứa không?
4. 196 khách "chưa gán DMA" trong ô 44 nằm ở khu nào?
