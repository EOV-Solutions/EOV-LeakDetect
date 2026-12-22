# Phần AI trong CSDL LeakDetect: tài liệu cho đội app

| | |
|---|---|
| Bản | 1.4 · 22/12/2026, thay cho mọi bản trước |
| Người viết | Đội AI |
| Căn cứ | Hợp đồng AI – App 1.1, thiết kế tổng thể v5, và schema `app` đội app đã dựng ngày 21/12 |
| Áp dụng | Hà Nội (Hawacom), dữ liệu eKMap |

## 1. Tóm tắt

**Phần xem số liệu đã nối thông:** app vẽ đúng số AI trên 3 DMA thật. **Việc quan trọng nhất tiếp theo là để BE đọc sự kiện của AI,** vì DMA 44.2 đang có một nghi rò mở mà app vẫn hiện 0 cảnh báo.

**Mốc đề nghị hai bên cùng nhắm tới:** chạy trọn một vòng với nghi rò `E-20261211-0001` ở DMA 44.2, trên môi trường thử: hiện cảnh báo, giao đội, ghi kết quả, đóng cảnh báo, AI kết thúc sự kiện.

| # | Việc | Bên | Xem mục |
|---|---|---|---|
| 1 | Đọc `ai.run` và `ai.event_version` theo `seq`, gom vào cảnh báo | BE | 5 |
| 2 | Có số lại từ eKMap, rồi gọi `notify` sau mỗi lần có số mới | App, eKMap | 6, 7 |
| 3 | Gửi đội AI địa chỉ và khoá của cổng `run-finished` | BE | 6 |
| 4 | Đổi kết nối của BE từ `ld_owner` sang tài khoản riêng | BE | 2 |

**Thay đổi so với bản 1.3:**

- **`ai.series.event_code` nay chỉ mang mã nghi rò (`LEAK`),** đúng như hợp đồng §4.3. Trước đó AI ghi cả đợt mất áp ngày 02–03/12, nên app tô nhầm thành "Thời gian nghi rò". Dữ liệu cũ đã sửa, FE không phải sửa gì.
- **Khung 15 phút của DMA 44.2 nay mang mã nghi rò từ 05/12 01:00,** khớp với biểu đồ đêm. Trước đó chỉ có từ 08/12.
- Góp ý về giao diện nằm ở tài liệu riêng: `CAP-NHAT-VA-GOP-Y-22-12.md`.

Không cần đổi cấu trúc bảng hay bản xem nào của app.

## 2. Kết nối

| | |
|---|---|
| CSDL | `10.0.0.73`, cổng `5441`, tên `leakdetect` |
| Dịch vụ AI | `http://10.0.0.73:8090` |
| Múi giờ | `Asia/Ho_Chi_Minh`, mọi cột thời gian là `timestamptz` |

**Tài khoản.** Mật khẩu và khoá gửi riêng, không ghi ở đây.

| Tài khoản | Dùng cho | Quyền |
|---|---|---|
| `be_reader` | Xem thử | Chỉ đọc ở `ai` |
| `ld_owner` | Chỉ để chạy migration | Toàn quyền |

BE đang nối bằng `ld_owner`. Đề nghị đội app chuyển sang một tài khoản riêng: đọc và ghi ở `app`, chỉ đọc ở `ai`. Như vậy một lỗi ở BE không thể sửa hay xoá kết quả của AI. Đội app chọn tên, hai bên thống nhất rồi tạo.

Bên nào quản lý schema thì chỉ bên đó ghi: app ghi `app`, AI ghi `ai`. AI chỉ có quyền đọc 4 bản xem `v_ai_*`.

## 3. Vẽ biểu đồ

### 3.1 Mỗi DMA lấy chuỗi nào

DMA có một đồng hồ thì dùng chuỗi của đồng hồ đó. DMA có nhiều đồng hồ thì AI tính sẵn lưu lượng ròng (vào − ra) theo `dma_id`.

| DMA | Điều kiện lọc trong `ai.series` |
|---|---|
| 34-DMA1 | `meter_code = '81087'` |
| DMA 44.2 | `meter_code = '70201'` |
| DMA 44.1 | `dma_id = '0ac3bbb3-a231-44fc-8b20-bc7c695445f3'` (70101 − 70201 − 70301 − 70401) |
| DMA 44.3 | `meter_code = '70301'` |
| DMA 44.4 | `meter_code = '70401'` |

Quy tắc chung cho mọi DMA: đếm số đồng hồ đang hiệu lực trong `app.v_ai_meter_dma`. Một đồng hồ thì lọc theo `meter_code`, từ hai trở lên thì lọc theo `dma_id`.

### 3.2 Biểu đồ theo thời gian

```sql
SELECT ts, value, normal, lower, upper, fixed_lower, fixed_upper, is_anomaly, event_code, enough_data
FROM ai.series
WHERE company_id = 'ce7b4808-94b8-4d04-80ba-d88a01f82c87'
  AND dma_id = '0ac3bbb3-a231-44fc-8b20-bc7c695445f3'      -- hoặc meter_code = '81087'
  AND quantity = 'flow' AND grain = '15m'
  AND ts >= '2026-12-04 00:00+07' AND ts < '2026-12-11 00:00+07'
ORDER BY ts;
```

| Trên biểu đồ | Cột |
|---|---|
| Thực tế | `value`. Trống thì để đứt nét, không nối và không vẽ 0 |
| Đường bình thường học từ lịch sử | `normal`, vùng tô giữa `lower` và `upper` |
| Ngưỡng cố định | `fixed_lower`, `fixed_upper` |
| Chấm đỏ | `is_anomaly = true` |
| Thời gian nghi rò | `event_code` khác trống |

- **Chấm đỏ khác với sự kiện.** Chấm đỏ là một khung nằm ngoài dải, cao hoặc thấp. Sự kiện nghi rò cần bất thường kéo dài, nên một vài chấm đỏ lẻ không tạo cảnh báo.
- **Ngưỡng cố định:** mỗi khung giờ một mức, giữ nguyên trong tháng, vẽ dạng bậc thang. Đường này chỉ để so sánh. Xem `NGUONG-CO-DINH-VA-TEN-GOI.md`.
- **`enough_data = false`** có hai trường hợp, nên ghi chú thích khác nhau:
  - `value` trống: **"Thiếu số đo"**.
  - Có `value` nhưng `normal` trống: **"Chưa đủ dữ liệu lịch sử"**. Vẫn vẽ `value`. Đoạn trước 03/12 thuộc loại này.
- **Áp lực:** `quantity = 'pressure'`, đơn vị m, chỉ có theo đồng hồ và khung 15 phút. Cách vẽ: `AP-LUC-VIEC-APP-CAN-LAM.md`.
- **Lưu lượng đêm:** `grain = 'night'`, mỗi ngày một điểm lúc 00:00, là trung vị từ 01:00 đến 05:00. Chuỗi này không có ngưỡng cố định.
- **Đọc lại 3 ngày gần nhất** sau mỗi lần chạy mới, vì AI tính lại khi có số về muộn. Khi có nghi rò đang mở thì đọc lại từ `started_at_est`.

### 3.3 Dải bình thường của một ngày

```sql
SELECT slot_start, period, normal, lower, upper
FROM ai.normal_profile
WHERE company_id = 'ce7b4808-94b8-4d04-80ba-d88a01f82c87'
  AND meter_code = '81087' AND quantity = 'flow' AND valid_to IS NULL
ORDER BY slot_start;
```

Kết quả là 96 khung của ngày mới nhất. Muốn xem ngày D thì thay `valid_to IS NULL` bằng `valid_from = D` (00:00 giờ Việt Nam). Cột `period` là giai đoạn trong ngày:

| | NIGHT | MORNING_PEAK | DAY | EVENING_PEAK | LATE |
|---|---|---|---|---|---|
| Kim Nỗ | 01:00–05:00 | 05:00–09:00 | 09:00–17:00 | 17:00–22:00 | 22:00–01:00 |
| 34-DMA1, theo lịch cấp nước | 22:15–06:15 | 06:15–10:15 | 10:15–16:15 | 16:15–22:15 | không có |

## 4. Số liệu đang có và khung mẫu

Số đo có từ 23/11 đến 00:45 ngày 17/12/2026. Dải bình thường cần 7 ngày đủ số để học, nên có từ 00:00 ngày 03/12 với 34-DMA1, DMA 44.1, DMA 44.2; từ 00:00 ngày 09/12 với DMA 44.3, DMA 44.4.

FE vẽ đúng thì ra các số sau (lưu lượng 15 phút, m³/h):

| DMA | Khung | Thực tế | Bình thường | Dải | Ngưỡng cố định | Chấm đỏ |
|---|---|---|---|---|---|---|
| 34-DMA1 | 07/12 12:00 | 5,16 | 6,44 | 5,11 – 7,77 | 5,65 – 7,07 | không |
| 34-DMA1 | 06/12 15:30 | 5,20 | 6,34 | 5,29 – 7,39 | 5,65 – 7,07 | có |
| DMA 44.2 | 07/12 12:00 | 23,60 | 27,64 | 16,06 – 39,22 | 13,69 – 35,39 | không |
| DMA 44.2 | 04/12 22:15 | 29,52 | 23,36 | 15,45 – 31,27 | 1,29 – 30,71 | không |
| DMA 44.1 | 10/12 12:00 | 4,08 | 4,72 | 0,00 – 9,75 | 0,24 – 7,84 | không |
| DMA 44.1 | 05/12 23:45 | 9,88 | 3,04 | 0,00 – 7,69 | 0,00 – 11,20 | có |

Số chấm đỏ từ 04/12 đến hết 10/12: 34-DMA1 có 11, DMA 44.1 có 21, ba DMA còn lại có 0.

## 5. Sự kiện: BE đọc và gom cảnh báo

### 5.1 Đọc phần mới

1. Lấy mốc `companies.ai_read_seq`.
2. Đọc `ai.run` có `company_id` của mình, `seq` lớn hơn mốc, `status IN ('SUCCEEDED','PARTIAL')`, xếp theo `seq`.
3. Với mỗi lần chạy, đọc `ai.event_version WHERE run_id = …`, chép sang `app.events` và gom theo 4 quy tắc của thiết kế.
4. Lưu mốc mới **trong cùng giao dịch** với việc gom.

`seq` chỉ tăng, không bao giờ đi lùi. Trên DB hiện tại `seq` bắt đầu từ 6058; mốc đang là 0 nên BE sẽ đọc từ đầu.

### 5.2 Ba loại sự kiện

| `kind` | Là gì | BE làm gì |
|---|---|---|
| `LEAK` | Nghi rò rỉ | Gom vào cảnh báo. Mỗi DMA có tối đa một sự kiện chưa kết thúc |
| `EXPLAINED` | Bất thường đã rõ nguyên nhân: trùng nhật ký vận hành, hoặc áp lực giảm do nguồn cấp | Không tạo cảnh báo. Có thể hiện trên biểu đồ bằng màu riêng |
| `DATA_ERROR` | Lỗi số đo: mất số, đứng số, về 0, nhảy vọt | Không tạo cảnh báo. Có thể hiện trên biểu đồ bằng màu riêng |

- **Dựa vào `kind`, `status`, `change_reason` để xử lý,** theo bảng ở hợp đồng §5.2. Không rẽ nhánh theo `detected_by`.
- **Tên và mô tả luật** để hiện cho người dùng lấy ở `ai.method.rules`, dòng `is_current`.
- **`note`** là một câu tiếng Việt hiện được ngay.
- **`lost_m3`** là lượng nước đã mất, **`excess_m3h`** là mức đang vượt, **`trend`** là xu hướng. Sự kiện đã `ENDED` thì chỉ hiện `lost_m3`, vì lúc đó `excess_m3h` có thể âm.
- **`urgent = true`** là lưu lượng cao liên tục 1 giờ kèm áp lực giảm tại đồng hồ vào.

Muốn tô `EXPLAINED` và `DATA_ERROR` lên biểu đồ thì lấy khoảng thời gian từ `ai.v_event`:

```sql
SELECT event_code, kind, started_at_est, ended_at, note
FROM ai.v_event
WHERE company_id = 'ce7b4808-94b8-4d04-80ba-d88a01f82c87'
  AND dma_id = '87869270-acc5-4b05-9c97-2d2d8ac784d5'
  AND kind <> 'LEAK' AND status <> 'RETRACTED'
ORDER BY started_at_est;
```

### 5.3 Các sự kiện đang có để thử

| Mã | DMA | Loại | Trạng thái | Bắt đầu | Kết thúc | Ghi chú của AI |
|---|---|---|---|---|---|---|
| `E-20261202-0001` | DMA 44.1 | `EXPLAINED` | `ENDED` | 02/12 22:15 | 03/12 08:45 | Áp lực giảm ở nhiều đồng hồ tổng cùng lúc, từ 22:15 02/12. Nhiều khả năng do nguồn cấp, không tính là nghi rò rỉ |
| `E-20261202-0002` | DMA 44.4 | `EXPLAINED` | `ENDED` | 02/12 22:15 | 03/12 08:45 | Áp lực giảm ở nhiều đồng hồ tổng cùng lúc, từ 22:15 02/12. Nhiều khả năng do nguồn cấp, không tính là nghi rò rỉ |
| `E-20261202-0003` | DMA 44.3 | `EXPLAINED` | `ENDED` | 02/12 22:15 | 03/12 08:45 | Áp lực giảm ở nhiều đồng hồ tổng cùng lúc, từ 22:15 02/12. Nhiều khả năng do nguồn cấp, không tính là nghi rò rỉ |
| `E-20261202-0004` | DMA 44.2 | `EXPLAINED` | `ENDED` | 02/12 22:15 | 03/12 08:45 | Áp lực giảm ở nhiều đồng hồ tổng cùng lúc, từ 22:15 02/12. Nhiều khả năng do nguồn cấp, không tính là nghi rò rỉ |
| `E-20261206-0001` | DMA 44.1 | `LEAK` | `CLOSE_SUGGESTED` | 06/12 03:00 |  | Lưu lượng đã trở về khoảng bình thường |
| `E-20261211-0001` | DMA 44.2 | `LEAK` | `ONGOING` | 05/12 01:00 |  | Lưu lượng ban đêm cao hơn mức bình thường 0,8 m³/h, từ đêm 05/12 |
| `E-20261211-0002` | DMA 44.1 | `DATA_ERROR` | `ONGOING` | 11/12 15:00 |  | Đồng hồ tổng 70401 mất tín hiệu từ 15:00 11/12 |
| `E-20261211-0003` | DMA 44.4 | `DATA_ERROR` | `ONGOING` | 11/12 15:00 |  | Đồng hồ tổng 70401 mất tín hiệu từ 15:00 11/12 |
| `E-20261217-0001` | DMA 44.1 | `DATA_ERROR` | `ONGOING` | 16/12 23:00 |  | Đồng hồ tổng 70201 mất tín hiệu từ 23:00 16/12 |
| `E-20261217-0002` | DMA 44.2 | `DATA_ERROR` | `ONGOING` | 16/12 23:00 |  | Đồng hồ tổng 70201 mất tín hiệu từ 23:00 16/12 |

Đây là kết quả chạy lại dữ liệu cũ, **chưa được kiểm tra hiện trường**. Dùng để thử luồng cảnh báo, không giao việc cho đội hiện trường.

## 6. Hai bên gọi nhau

**BE gọi AI** mỗi lần có số mới vào DB:

```bash
curl http://10.0.0.73:8090/ai/v1/health

curl -X POST http://10.0.0.73:8090/ai/v1/notify \
  -H "X-API-KEY: <khoá>" -H "Content-Type: application/json" \
  -d '{"company_id":"ce7b4808-94b8-4d04-80ba-d88a01f82c87","data_until":"2026-12-17T00:45:00+07:00"}'
```

- `data_until` là **đầu khung 15 phút gần nhất đã kết thúc và đã có số**, không phải giờ hiện tại.
- Gửi lại cùng một mốc thì nhận lại `run_id` cũ, AI không chạy lại. Mốc trong ví dụ đã được phân tích, nên dùng để thử kết nối: trả `202` và `run_id` 10097.
- Thiếu hoặc sai khoá thì trả `401`. Đang bảo trì thì trả `503`, BE không cần gửi lại.
- `health` đang trả `DEGRADED` vì eKMap chưa có số mới. Có số lại thì về `OK`.

**AI gọi BE** khi chạy xong: `POST {BE}/api/ai/run-finished` với `{company_id, run_id, seq, status, data_until}`. Đội app gửi đội AI **địa chỉ và khoá** của cổng này. Trong lúc chưa có, BE đọc theo `seq` là đủ, không mất kết quả nào.

## 7. Dữ liệu cần phối hợp

| # | Việc | Bên |
|---|---|---|
| 1 | **eKMap ngừng cập nhật** từ khoảng 01:00 ngày 17/12/2026, ở mọi thiết bị. Cần có số lại để chạy thật | App, eKMap |
| 2 | **`received_at` của số mới** ghi đúng giờ app nhận. Số cũ đang mang giờ nạp 21/12 16:36; đội AI đã xử lý, app không cần sửa | App |
| 3 | **Nhật ký vận hành:** nhờ Hawacom xác nhận rồi nhập vào `op_logs`. (a) Mất áp ở Kim Nỗ 17/11 01:00–06:00. (b) Mất áp ở Kim Nỗ 02/12 22:00 đến 03/12 09:00. (c) Đổi cách cấp nước Thôn Đông, Thôn Đoài ngày 01/12 lúc 09:00 | App, Hawacom |
| 4 | **Thôn Đoài (70401)** trên eKMap chỉ có áp lực, chưa có lưu lượng. Có `Flow 1`, `Flow 2` thì mới tách được DMA gộp thành 44.1, 44.3 và 44.4 | eKMap |
| 5 | **Áp lực BD75 (81087)** trung bình khoảng 2,5, trong khi Kim Nỗ khoảng 20–21. Nhờ xác nhận đơn vị là mét cột nước. AI đang chỉ hiển thị, chưa dùng để báo | Hawacom |
| 6 | **GIS** ghi logger 70401 cho đồng hồ "Tổng cấp Thọ Đa - Bắc". Thực tế 70401 là Thôn Đoài, còn Thọ Đa - Bắc là 70201 | Hawacom |

**Khi tách DMA gộp:** đóng các dòng cũ bằng `valid_to` và thêm dòng mới với `valid_from`, không sửa đè. AI tự học lại dải từ ngày đổi. DMA mới dùng `dma_id` mới.

## 8. Tra cứu nhanh các bảng `ai`

| Bảng | Một dòng là |
|---|---|
| `ai.run` | Một lần chạy phân tích |
| `ai.series` | Một điểm để vẽ |
| `ai.normal_profile` | Dải bình thường của một khung 15 phút trong một ngày |
| `ai.event_version` | Một phiên bản của một sự kiện. Chỉ thêm, không sửa |
| `ai.v_event` | Phiên bản mới nhất của mỗi sự kiện |
| `ai.dma_status` | Tình trạng dữ liệu mới nhất của một DMA, để tô "Thiếu dữ liệu" trên bản đồ |
| `ai.method` | Phương pháp, tham số và tên các luật |

Ý nghĩa từng cột và mọi mã nằm ở hợp đồng §4 và §7.
