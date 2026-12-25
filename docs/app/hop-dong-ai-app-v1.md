---
title: "Hợp đồng giữa AI và app EOV LeakDetect — bản 1.1"
---

| Thuộc tính | Giá trị                                                                                                                 |
| ---------- | ----------------------------------------------------------------------------------------------------------------------- |
| Người viết | Đội AI                                                                                                                  |
| Ngày       | 21/12/2026                                                                                                              |
| Gửi        | Đội app (BE, FE)                                                                                                        |
| Căn cứ     | "Thiết kế tổng thể — EOV LeakDetect" bản 21/12/2026 (5 khối, v4); "Thống nhất về Bất thường, Cảnh báo và Hồ sơ" (17/12) |
| Thay cho   | `de-xuat-ai-app.md` (14/12) và mục 5–6 của `mo-ta-api-ai.md` (API kết quả, đã bỏ từ 14/12)                              |
| Bản 1.1    | 21/12/2026, theo "Trả lời đội AI: mã định danh" của đội app: `company_id`, `dma_id`, `alert_id`, `op_log_id` là `uuid` do app cấp (thay `dma_code`); BE báo AI mỗi lần có số mới; `ai.event_version` chỉ thêm |


## Tóm tắt

1. **BE báo AI một câu:** "đã có số đo tới 14:00". Không gửi kèm số đo (mục 2.1).
2. **AI đọc 4 bản xem** trong schema `app` bằng tài khoản chỉ đọc (mục 3).
3. **AI ghi kết quả vào schema `ai`**, rồi gọi cổng của BE: "lần chạy N đã xong" (mục 2.2, mục 4).
4. **BE đọc phần mới** theo số `seq`, chép sự kiện sang `app.events` và gom vào cảnh báo theo 4 quy tắc của thiết kế. AI không cần biết cảnh báo (mục 5).
5. **AI giữ vòng đời sự kiện.** Người dùng giữ vòng đời cảnh báo. AI đọc lý do đóng để kết thúc sự kiện và học lại mức bình thường (mục 6).
6. **Mục 9 liệt kê việc đội app cần làm** để khớp hợp đồng. Các giá trị đã được AI chốt từ dữ liệu SCADA và GIS của Huewaco.
7. **Khái niệm định nghĩa ở mục 0.** AI trả **mức nghiêm trọng** và **độ tin cậy** của sự kiện. **Ưu tiên** xử lý do công ty quyết trên app, vì nó còn phụ thuộc hậu quả mà AI không có dữ liệu (mục 6.7).
8. **Hợp đồng không phụ thuộc phương pháp.** Phương pháp, ngưỡng và tên luật nằm trong `ai.method`. Đổi chúng thì không phải đổi hợp đồng.

---

## 0. Khái niệm và định nghĩa

Đọc mục này trước. Mọi con số dùng để đánh giá một sự kiện thuộc một trong ba loại:

- **Đo được:** lấy từ số đo SCADA.
- **Học từ dữ liệu của chính đồng hồ đó:** mỗi đồng hồ có mức và dải riêng, không có ngưỡng chung cho mọi nơi.
- **Do công ty cấp nước chọn:** quyết định nghiệp vụ, không phải của AI.

AI không tự đặt ngưỡng nào cho rò hay cho ưu tiên. Các mốc của luật (đêm 01:00–05:00, gom trong 48 giờ, 2 đêm, 7 đêm) là mốc đã thống nhất trong văn bản 17/12 và thiết kế v4. Các thông số vận hành (thời gian chạy, số lần gửi lại) nằm ở mục 2 và mục 8.


| Khái niệm                     | Định nghĩa                                                                                                                                                                                                   | Loại số                    |
| ----------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | -------------------------- |
| **Số đo**                     | Lưu lượng (m³/h) và áp lực eKMap trả cho một đồng hồ, mỗi khung 15 phút                                                                                                                                      | Đo được                    |
| **Lưu lượng đêm** (đêm D)     | Trung vị các số đo từ 01:00 đến 05:00 ngày D của một đồng hồ. Dùng đêm vì lúc đó dùng nước ít nhất, phần rò lộ rõ nhất                                                                                       | Đo được                    |
| **Mức bình thường**           | Giá trị kỳ vọng khi không có rò, ước từ lịch sử của chính đồng hồ đó. Bỏ các khoảng có thao tác vận hành, đang sửa hoặc lỗi số                                                                               | Học từ dữ liệu             |
| **Dải bình thường**           | Khoảng quanh mức bình thường mà số đo tự dao động khi không có rò. Độ rộng lấy từ độ dao động thực tế của chính đồng hồ đó: đồng hồ ổn định có dải hẹp, đồng hồ nhiễu có dải rộng                            | Học từ dữ liệu             |
| **Điểm bất thường** (chấm đỏ) | Một số đo, hoặc một lưu lượng đêm, nằm ngoài dải bình thường. Một chấm đỏ có thể chỉ là nhiễu, nên không thông báo                                                                                           | Suy ra                     |
| **Sự kiện nghi rò**           | Các điểm bất thường phía trên dải, gom trong 48 giờ. Đủ mạnh và đủ lâu để không còn là dao động ngẫu nhiên, và không giải thích được bằng nhật ký vận hành hay lỗi số. Trên giao diện gọi là "Lần 1, Lần 2…" | Suy ra                     |
| **Sự kiện đã giải thích**     | Bất thường nằm trọn trong giờ của một thao tác ghi trong nhật ký vận hành                                                                                                                                    | Suy ra                     |
| **Sự kiện lỗi số đo**         | Đoạn số đo hỏng: đứng số, số âm ở đồng hồ một chiều, nhảy vọt, về 0 bất thường, thiếu số dài                                                                                                                 | Suy ra                     |
| **Lưu lượng dư** (m³/h)       | Số đo trừ mức bình thường, tính trên chuỗi AI dùng để phát hiện sự kiện (đồng hồ, hoặc lưu lượng ròng của DMA). Giá trị trong sự kiện là của đêm gần nhất (hoặc giờ gần nhất, với sự kiện từ luồng 15 phút)  | Đo được                    |
| **Lượng mất** (m³)            | Lưu lượng dư cộng dồn từ thời điểm bắt đầu tới nay. Đây là lượng nước **vượt mức bình thường**, chưa chắc toàn bộ là rò                                                                                      | Đo được                    |
| **Thời điểm bắt đầu**         | Lúc AI ước rò bắt đầu, tức điểm bất thường đầu tiên của sự kiện. Có thể ước lại khi có thêm số                                                                                                               | Suy ra                     |
| **Thời điểm phát hiện**       | Lúc AI đủ căn cứ mở sự kiện. Không bao giờ đổi                                                                                                                                                               | Ghi nhận                   |
| **Độ tin cậy**                | Trả lời câu hỏi "lưu lượng có thật sự đã đổi không". Định nghĩa ở mục 6.8                                                                                                                                    | Suy ra                     |
| **Mức nghiêm trọng**          | Trả lời câu hỏi "bất thường lớn và gấp tới đâu", chỉ từ số đo: lưu lượng dư, lượng mất, xu hướng, dấu hiệu vỡ ống. **AI trả** (mục 6.7)                                                                      | Đo được và suy ra từ số đo |
| **Ưu tiên**                   | Thứ tự nên đi xử lý. Kết hợp mức nghiêm trọng, độ tin cậy với **hậu quả**: khách bị ảnh hưởng, khách quan trọng, vị trí, loại ống, nguồn lực đội. **Công ty quyết trên app** (mục 6.7)                       | Do công ty chọn            |


Mức nghiêm trọng và độ tin cậy là **hai thông tin riêng**, không trộn vào nhau. Ví dụ "dư 6 m³/h, tin cậy thấp" nghĩa là có thể đang mất nhiều nước nhưng chưa chắc. Người đặt ưu tiên đọc cả hai, cùng với hậu quả mà chỉ công ty biết.

---

## 1. Quy ước chung


| Mục           | Quy ước                                                                                                                      |
| ------------- | ---------------------------------------------------------------------------------------------------------------------------- |
| Giờ           | Giờ Việt Nam (UTC+7), kiểu `timestamptz`. Số đo Huế ghi đuôi "Z" nhưng thực chất là giờ Việt Nam. BE đổi một lần khi ghi DB. |
| Khung 15 phút | Mốc là **đầu khung**: số đo lúc 14:00 là khung 14:00–14:15.                                                                  |
| Đêm           | **Đêm D** = 01:00–05:00 sáng ngày D. Một đêm cho một số: trung vị lưu lượng trong 4 giờ đó.                                  |
| Đơn vị        | Lưu lượng m³/h. Lượng nước m³. Áp lực mét cột nước (đơn vị SCADA Huế đang dùng).                                             |
| Nhiều công ty | Mọi bản xem và mọi bảng `ai` đều có `company_id`. AI chạy riêng cho từng công ty.                                            |
| Mã            | Mã dùng chung giữa hai bên **không bao giờ đổi**. `company_id`, `dma_id`, `alert_id`, `op_log_id` là `uuid` do app cấp; tên công ty, tên DMA chỉ để hiển thị. `meter_code` = mã đồng hồ trên eKMap (`device_key`), duy nhất trong một công ty. `event_code`, `run_id`, `seq` do AI cấp. |
| Ghi           | M<br>ỗi schema một bên ghi. AI không ghi vào `app`. BE không ghi vào `ai`.                                                   |


---

## 2. Hai bên gọi nhau thế nào

### 2.1 BE báo AI: có số đo mới

Việc nền 2 gọi ngay sau mỗi lần việc nền 1 (lấy số đo, 5 phút một lần) ghi được số mới vào DB. `data_until` là **đầu khung 15 phút gần nhất đã kết thúc và đã có số**, nên nhiều lời báo liền nhau có thể cùng `data_until`.

```
POST /ai/v1/notify
X-API-KEY: <khoá của BE>
{
  "company_id": "9b2f6c1e-4a7d-4e8b-9c3a-2d5f8e1a7b40",
  "data_until": "2026-12-21T14:00:00+07:00",
  "sent_at":    "2026-12-21T14:03:12+07:00"
}
```

AI trả ngay `202`:

```
{ "run_id": 18342, "accepted": true }
```

Quy ước:

- **Gửi lại an toàn.** Cùng `company_id` và `data_until` thì AI trả lại đúng `run_id` cũ, không chạy hai lần.
- **Không chạy chồng.** Lần trước chưa xong mà có lời báo mới thì AI gộp lại: chạy xong lần đang dở, rồi chạy **một** lần tới mốc mới nhất. Các lời báo bị gộp đều nhận `run_id` của lần chạy sau đó.
- **Lỡ một lời báo không sao.** Lần sau AI vẫn đọc đủ, kể cả các số về muộn.
- AI trả lỗi `503` khi đang bảo trì. BE không cần gửi lại: lần lấy số sau đã có lời báo mới.

### 2.2 AI báo BE: lần chạy đã xong

AI gọi cổng nhận tin của BE (thiết kế BE mục ③). Thân tin **không chứa kết quả**.

```
POST {BE}/api/ai/run-finished
X-API-KEY: <khoá của AI>
{
  "company_id": "9b2f6c1e-4a7d-4e8b-9c3a-2d5f8e1a7b40",
  "run_id": 18342,
  "seq": 9051,
  "status": "SUCCEEDED",
  "data_until": "2026-12-21T14:00:00+07:00"
}
```

- `status`: `SUCCEEDED`, `PARTIAL` (một số DMA lỗi; kết quả các DMA khác vẫn dùng được) hoặc `FAILED`.
- AI thử gửi lại 3 lần, mỗi lần cách 30 giây. Hết 3 lần thì thôi. Việc nền 2 lần sau sẽ tự đọc (mục 2.3).
- BE trả `200` khi đã nhận tin, chưa cần gom xong.

### 2.3 BE đọc phần mới

Khi cổng ở mục 2.2 nhận tin, hoặc khi việc nền 2 chạy, BE làm như sau:

1. Đọc mốc `companies.ai_read_seq` (thiết kế gọi là "kết quả AI đã đọc tới đâu").
2. Đọc `ai.run` có `seq > mốc` và `status IN ('SUCCEEDED','PARTIAL')`, xếp theo `seq`.
3. Với mỗi lần chạy, đọc `ai.event_version` có `run_id` đó rồi gom vào cảnh báo (mục 5).
4. Lưu mốc mới **trong cùng một giao dịch** với việc gom. Đứt giữa chừng thì lần sau làm lại từ mốc cũ.

Ba cam kết của AI về `seq`:

- `seq` tăng dần theo từng công ty và không bao giờ đi lùi.
- `seq` được cấp **lúc lần chạy kết thúc**, không phải lúc bắt đầu. Nhờ vậy, lần chạy bắt đầu trước nhưng xong sau, ví dụ một `RECOMPUTE`, vẫn có `seq` lớn hơn mốc BE đã lưu, và không bị bỏ sót.
- Sự kiện, `seq` và trạng thái cuối của lần chạy được ghi **trong cùng một giao dịch**. BE không bao giờ đọc phải nửa lần chạy. Lần chạy `FAILED` không để lại sự kiện nào.

### 2.4 Các lần chạy khác


| Loại (`kind`) | Ai khởi động    | Ghi chú                                                                                                               |
| ------------- | --------------- | --------------------------------------------------------------------------------------------------------------------- |
| `DETECT`      | BE, qua mục 2.1 | Lần chạy thường, mỗi 15 phút                                                                                          |
| `RECOMPUTE`   | Đội AI          | Chạy lại một khoảng thời gian, ví dụ khi đổi phương pháp. Sự kiện đổi được báo như thường, kèm lý do `METHOD_CHANGE`. |
| `TRAIN`       | Đội AI          | Học lại mô hình. Không tạo sự kiện.                                                                                   |


BE chỉ cần gọi `DETECT`. Hai loại còn lại cũng ghi vào `ai.run`, nhưng chỉ `DETECT` và `RECOMPUTE` có sự kiện để đọc.

### 2.5 Tình trạng dịch vụ

`GET /ai/v1/health` trả `{ "status": "OK" | "DEGRADED" | "DOWN", "last_data_until": "...", "lag_minutes": 7 }`.

BE dùng nó và `ai.run` để hiện dòng "Phân tích tới hh:mm", và để báo đội phát triển khi AI chậm quá 1 giờ.

### 2.6 Giờ cao điểm

`GET /ai/v1/peaks?company_id=…&meter_code=…&from=…&to=…` (hoặc `dma_id` thay `meter_code`), tối đa 31 ngày, khoá `X-API-KEY`. Trả các khoảng cao điểm để tô nền biểu đồ, không liên quan tới sự kiện. Cấu trúc và mã: `TRA-LOI-3-DE-NGHI-24-12.md` mục 3.

---

## 3. AI đọc gì: 4 bản xem trong schema `app`

Đội app tạo 4 bản xem dưới đây và một tài khoản `ai_reader`. Tài khoản này chỉ có quyền `SELECT` trên 4 bản xem. Tên cột là gợi ý; đội app đặt tên khác thì AI theo.

### 3.1 `app.v_ai_readings`: số đo (từ `bulk_meter_scada`)


| Cột                        | Kiểu        | Ghi chú                                                                                                                   |
| -------------------------- | ----------- | ------------------------------------------------------------------------------------------------------------------------- |
| `company_id`               | uuid        |                                                                                                                           |
| `meter_code`               | text        |                                                                                                                           |
| `measured_at`              | timestamptz | Đầu khung 15 phút                                                                                                         |
| `flow_m3h`                 | float       | Lưu lượng chiều thuận (`luuluong` trên SCADA Huế)                                                                         |
| `flow_rev_m3h`             | float       | Lưu lượng chiều ngược (`luuluongnghich`). Trống nếu đồng hồ một chiều                                                     |
| `pressure`                 | float       | Có thể trống                                                                                                              |
| `vol_fwd_m3`, `vol_rev_m3` | float       | Chỉ số bộ đếm chiều thuận, chiều ngược (`luuluongtong`, `luuluongnghichtong`). Trống nếu đồng hồ không có (mục 9, việc 2) |
| `received_at`              | timestamptz | Lúc app nhận                                                                                                              |


- Bảng gốc chỉ thêm, không sửa. Một khung được gửi lại thì thêm dòng mới.
- **Không có số thì không có dòng.** Không ghi 0 thay cho số bị thiếu: với AI, 0 là "không có nước chảy", khác hẳn "không có số".
- Với mỗi `(meter_code, measured_at)`, AI lấy dòng có `received_at` mới nhất nhưng không muộn hơn mốc đang xét.
- Bảng gốc cần chỉ mục `(company_id, meter_code, measured_at)` và `(company_id, received_at)`.

### 3.2 `app.v_ai_meter_dma`: đồng hồ – DMA (từ `meters`)


| Cột                                                       | Kiểu        | Ghi chú                                                           |
| --------------------------------------------------------- | ----------- | ----------------------------------------------------------------- |
| `company_id`, `dma_id`                                    | uuid        |                                                                   |
| `meter_code`, `enterprise_code`                           | text        |                                                                   |
| `dma_name`                                                | text        | Tên DMA, chỉ để đọc khi kiểm tra                                  |
| `sign`                                                    | smallint    | `+1` nước vào DMA, `−1` nước ra khỏi DMA (mục 9, việc 1)          |
| `valid_from`, `valid_to`                                  | timestamptz | Hiệu lực. `valid_to` trống là đang dùng (mục 9, việc 1)           |
| `monitored`                                               | bool        | Đồng hồ có thuộc diện phân tích rò không (quy tắc ngay dưới bảng) |


Khi đối chiếu với eKMap mỗi ngày mà thấy đồng hồ đổi DMA, BE **đóng dòng cũ** (ghi `valid_to`) **và thêm dòng mới**, không ghi đè.

**Đồng hồ thuộc diện phân tích** (`monitored = true`) là đồng hồ giám sát mạng lưới. **Không phân tích**:

- đồng hồ thuộc nhánh **Khách hàng lớn** hoặc nhánh **Chất lượng nước** trên cây đơn vị quản lý của SCADA;
- đồng hồ có phân loại "Khách hàng lớn";
- đồng hồ có tên bắt đầu bằng "Khách hàng".

Lý do: sau đồng hồ khách hàng không có mạng lưới để rò, còn điểm chất lượng nước không đo lưu lượng cấp vào vùng. Chỉ dựa vào phân loại trên SCADA là chưa đủ, vì nhiều đồng hồ thuộc nhánh khách hàng vẫn ghi "Giám sát mạng lưới"; phải xét cả cây đơn vị và tên. Bản xem số đo (mục 3.1) chỉ cần các đồng hồ `monitored = true`.

### 3.3 `app.v_ai_op_logs`: nhật ký vận hành (từ `op_logs` và `history`)

Một dòng cho **mỗi phiên bản** của **mỗi DMA** trong một nhật ký.


| Cột                                          | Kiểu        | Ghi chú                                                 |
| -------------------------------------------- | ----------- | ------------------------------------------------------- |
| `company_id`, `op_log_id`, `version`         | uuid, uuid, int | `version` tăng mỗi lần sửa                          |
| `dma_id`                                     | uuid        | Nhật ký chọn nhiều DMA thì có nhiều dòng                |
| `meter_code`                                 | text        | Có thể trống                                            |
| `op_type`                                    | text        | Loại thao tác: súc xả, đóng mở van, cắt nước, thi công… |
| `start_at`, `end_at`                         | timestamptz | `end_at` bắt buộc, có thể là giờ dự kiến                |
| `recorded_at`                                | timestamptz | Lúc lưu phiên bản này                                   |
| `cancelled`, `cancel_reason`, `cancelled_at` |             | Bản xem có cả nhật ký đã huỷ                            |


AI dùng `recorded_at` để chạy lại quá khứ đúng như "lúc đó biết gì". Nhật ký nhập trước cho lịch tương lai vẫn có trong bản xem, nhưng AI chỉ dùng khi đã tới `start_at`.

### 3.4 `app.v_ai_closures`: kết luận và đóng (từ `alerts`, `events`, `field_reports`)

Một dòng cho mỗi cảnh báo, cộng thêm mã các sự kiện AI thuộc cảnh báo đó.


| Cột                                  | Kiểu        | Ghi chú                                                    |
| ------------------------------------ | ----------- | ---------------------------------------------------------- |
| `company_id`, `alert_id`, `dma_id`   | uuid        | Số hiển thị "C-2036" là cột riêng của app                  |
| `event_codes`                        | text\[\]    | Mã sự kiện AI đã gom vào cảnh báo này                      |
| `inspected`                          | bool        | Đội hiện trường đã đi kiểm tra chưa                        |
| `leak_found`                         | bool        | Có thấy rò không. Trống nếu chưa kiểm tra                  |
| `repaired_at`                        | timestamptz | Lúc sửa xong                                               |
| `cause`                              | text        | Nguyên nhân hiện trường ghi                                |
| `conclusion`, `concluded_at`         |             | Kết luận của điều hành viên và lúc lưu                     |
| `closed_at`, `close_reason`          |             | `close_reason` theo mục 7.5                                |
| `closed_while_ai_open`               | bool        | Đóng khi AI vẫn thấy nghi rò (người dùng đã xác nhận thêm) |
| `updated_at`                         | timestamptz | AI đọc phần đổi theo cột này                               |


AI **không cần**: đội nào được giao, hạn, trạng thái xử lý, ảnh.

---

## 4. AI ghi gì: schema `ai`

Mọi bảng đều có `company_id` (uuid). Đội AI cấp cho BE một tài khoản chỉ có quyền `SELECT` trên schema `ai`.


| Bảng / bản xem     | Một dòng là gì                                                                          | App dùng ở                                              |
| ------------------ | --------------------------------------------------------------------------------------- | ------------------------------------------------------- |
| `ai.run`           | Một lần chạy                                                                            | Đối soát, dòng "Phân tích tới hh:mm"                    |
| `ai.event_version` | Một phiên bản của một sự kiện. Mỗi lần AI đổi sự kiện thì thêm một dòng mới             | BE chép sang `app.events`                               |
| `ai.v_event`       | Phiên bản mới nhất của mỗi sự kiện                                                      | Đọc nhanh                                               |
| `ai.series`        | Một điểm của chuỗi phân tích (một đồng hồ hoặc một DMA; một khung 15 phút hoặc một đêm) | Biểu đồ, tab Phân tích                                  |
| `ai.dma_status`    | Tình trạng phân tích mới nhất của một DMA                                               | Màu DMA "Thiếu dữ liệu" trên Bản đồ, nhãn Thiếu dữ liệu |
| `ai.method`        | Phương pháp, tham số đang dùng, cùng mã, tên và mô tả của từng luật (`detected_by`)     | Chú thích biểu đồ, tên luật trên giao diện              |


### 4.1 `ai.run`


| Cột                         | Ghi chú                                                                |
| --------------------------- | ---------------------------------------------------------------------- |
| `run_id`, `seq`             | `seq` tăng dần theo công ty                                            |
| `kind`                      | `DETECT`, `RECOMPUTE`, `TRAIN`                                         |
| `data_until`                | Mốc số đo của lần chạy                                                 |
| `status`                    | `RUNNING`, `SUCCEEDED`, `PARTIAL`, `FAILED`                            |
| `started_at`, `finished_at` |                                                                        |
| `dma_failed`                | Danh sách DMA lỗi và mã lỗi (`NO_DATA`, `MAPPING_INVALID`, `INTERNAL`) |
| `method_version`            | Phiên bản phương pháp dùng cho lần chạy                                |


### 4.2 `ai.event_version`: trường của sự kiện


| Trường                                           | Ghi chú                                                                                                                                   |
| ------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------- |
| `event_code`                                     | Mã sự kiện. **Không bao giờ đổi, không dùng lại.** Duy nhất trong một công ty, dạng `E-YYYYMMDD-NNNN`, ví dụ `E-20261215-0007`                                                            |
| `version`, `run_id`, `changed_at`                |                                                                                                                                           |
| `change_reason`                                  | Vì sao có phiên bản này (mục 7.3). BE dựa vào trường này để quyết có thông báo hay không                                                  |
| `dma_id`                                         | DMA của sự kiện                                                                                                                           |
| `meter_codes`                                    | Các đồng hồ liên quan                                                                                                                     |
| `kind`                                           | `LEAK` (nghi rò), `EXPLAINED` (đã giải thích), `DATA_ERROR` (lỗi số đo)                                                                   |
| `stream`                                         | Luồng phát hiện: `NIGHT`, `DAY15` hoặc `BOTH`                                                                                             |
| `status`                                         | `ONGOING`, `CLOSE_SUGGESTED`, `ENDED`, `RETRACTED`                                                                                        |
| `started_at_est`                                 | Ước lúc bắt đầu. AI có thể ước lại                                                                                                        |
| `detected_at`                                    | Lúc AI phát hiện lần đầu. **Không bao giờ đổi**                                                                                           |
| `close_suggested_at`, `ended_at`, `retracted_at` |                                                                                                                                           |
| `excess_m3h`                                     | Lưu lượng dư hiện tại so với mức bình thường                                                                                              |
| `lost_m3`                                        | Lượng mất cộng dồn từ `started_at_est`                                                                                                    |
| `trend`                                          | Xu hướng lưu lượng dư: `RISING` (đang tăng), `STABLE`, `FALLING`                                                                          |
| `urgent`                                         | `true` khi có dấu hiệu vỡ ống: lưu lượng tăng đột ngột trong vài giờ, thường kèm áp lực giảm. Luật cụ thể ghi trong `ai.method` (mục 6.7) |
| `severity_reasons`                               | Mã giải thích mức nghiêm trọng (mục 7.4)                                                                                                  |
| `confidence`                                     | `HIGH`, `MEDIUM`, `LOW` (mục 6.8)                                                                                                         |
| `confidence_reasons`                             | Mã lý do làm giảm độ tin cậy (mục 7.4)                                                                                                    |
| `detected_by`                                    | Danh sách mã luật đã báo. Tên và mô tả của từng mã nằm trong `ai.method` (mục 7.2)                                                        |
| `op_log_overlap`                                 | Danh sách `op_log_id` trùng giờ. Trống nếu không trùng                                                                                    |
| `note`                                           | Một câu tiếng Việt để hiện cho người dùng. Ví dụ: "Bắt đầu cùng lúc với súc xả 13/12 nhưng không trở về bình thường"                      |
| `data_basis`                                     | `FULL` hoặc `PARTIAL` (có khoảng thiếu số nhưng vẫn đủ để kết luận)                                                                       |


Bảng **chỉ thêm, không sửa**: tài khoản AI chỉ có quyền `SELECT`, `INSERT`, và DB chặn mọi lệnh `UPDATE`, `DELETE`.

AI **chỉ ghi phiên bản mới khi sự kiện có thay đổi**, không ghi lại ở mỗi lần chạy:

- Đổi `kind`, `status`, `urgent` hoặc `trend`: ghi ngay.
- Chỉ đổi số liệu (`excess_m3h`, `lost_m3`, `started_at_est`): ghi tối đa mỗi giờ một lần, với lý do `UPDATE` hoặc `LATE_DATA`.

### 4.3 `ai.series`: chuỗi phân tích để vẽ biểu đồ


| Cột                          | Ghi chú                                                                                                                        |
| ---------------------------- | ------------------------------------------------------------------------------------------------------------------------------ |
| `meter_code` hoặc `dma_id`   | Mỗi dòng có đúng một trong hai. Chuỗi theo DMA (lưu lượng ròng) chỉ có ở DMA có nhiều hơn một đồng hồ                          |
| `quantity`                   | `flow` (lưu lượng, mặc định) hoặc `pressure` (áp lực)                                                                          |
| `grain`, `ts`                | `15m`, `night`, `1h` (trung bình giờ) hoặc `1d` (trung bình ngày). `ts` là đầu khung, hoặc ngày D của đêm D. Luôn lọc theo `grain`; `1h`, `1d` chỉ để vẽ |
| `value`                      | Số đo (15 phút), hoặc lưu lượng đêm                                                                                            |
| `normal`, `lower`, `upper`   | Mức bình thường và dải bình thường                                                                                             |
| `ref_normal`                 | Mức nền trước cảnh báo, chỉ có sau khi đóng "Không phát hiện rò" mà AI vẫn thấy nghi rò (mục 6.5). Trống ở các trường hợp khác |
| `is_anomaly`                 | Chấm đỏ                                                                                                                        |
| `event_code`                 | Điểm thuộc đoạn nghi rò nào. Trống nếu không thuộc                                                                             |
| `enough_data`                | Đủ số để phân tích không                                                                                                       |
| `run_id`                     | Lần chạy ghi điểm này                                                                                                          |


- Khoá là `(company_id, meter_code hoặc dma_id, quantity, grain, ts)`. AI ghi đè khi chạy lại vì có số về muộn.
- Khi FE cần vẽ, BE đọc thẳng bảng này với khoảng thời gian FE hỏi. Ước tính khoảng 2,1 triệu dòng/năm cho luồng 15 phút (60 đồng hồ) và vài chục nghìn dòng cho luồng đêm.

### 4.4 `ai.dma_status`


| Cột                   | Ghi chú                                                       |
| --------------------- | ------------------------------------------------------------- |
| `dma_id`              |                                                               |
| `analysed_until`      | Mốc số đo mới nhất đã phân tích                               |
| `data_status`         | `OK` hoặc `INSUFFICIENT` (DMA "Thiếu dữ liệu")                |
| `insufficient_reason` | `MISSING`, `STUCK`, `INLET_OUTLET_MISSING`, `MAPPING_CHANGED` |
| `run_id`              |                                                               |


Hai trạng thái thiếu số thuộc hai bên khác nhau:

- Đồng hồ **"Không gửi số"** (quá 1 giờ không có số) là trạng thái **của app**.
- DMA **"Thiếu dữ liệu"** là kết luận **của AI** và nằm ở bảng này.

---

## 5. BE dùng sự kiện thế nào

Thiết kế đã có 4 quy tắc gom. Phần dưới đây chỉ nói thêm những chỗ phụ thuộc vào sự kiện AI.

### 5.1 Cam kết của AI

- **Mỗi DMA có tối đa một sự kiện `LEAK` chưa kết thúc**, tức đang ở `ONGOING` hoặc `CLOSE_SUGGESTED`. AI gộp hai luồng đêm và 15 phút vào sự kiện này, và ghi luồng phát hiện ở `stream`.
- Sự kiện `EXPLAINED` và `DATA_ERROR` có thể có cùng lúc với sự kiện `LEAK`. Chúng chỉ hiện trên biểu đồ đồng hồ.
- **AI không xoá sự kiện.** Sự kiện không còn đúng thì chuyển sang `RETRACTED`.
- Sự kiện `ENDED` không quay lại. Rò lại sau đó là một sự kiện mới, mang mã mới.
- **Giữ cam kết một sự kiện mở.** Khi một sự kiện sắp thành `LEAK` (`TYPE_TO_LEAK` hoặc `UNRETRACTED`) mà DMA đã có sự kiện `LEAK` khác đang mở, AI **không** đổi sự kiện đó. AI gộp phần bất thường vào sự kiện đang mở, với lý do `MERGED` và một câu `note`.

### 5.2 Khi nào BE coi một phiên bản là "vào cảnh báo"

Theo Quy tắc 1, cùng mã sự kiện thì BE chỉ cập nhật số liệu. **Riêng những phiên bản dưới đây**, BE phải gom vào cảnh báo và thông báo như một sự kiện mới:


| `change_reason`           | Tình huống                                                                                          | BE làm                                                                                                                                                                    |
| ------------------------- | --------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `NEW` (với `kind = LEAK`) | Sự kiện nghi rò mới                                                                                 | Quy tắc 2 hoặc 3                                                                                                                                                          |
| `TYPE_TO_LEAK`            | Sự kiện `EXPLAINED` hoặc `DATA_ERROR` chuyển sang nghi rò, ví dụ thao tác xong mà lưu lượng vẫn cao | Quy tắc 2 hoặc 3                                                                                                                                                          |
| `UNRETRACTED`             | Sự kiện đã rút lại nay là nghi rò trở lại, ví dụ nhật ký vận hành bị huỷ                            | Gỡ gạch, giữ "Lần" cũ nếu cảnh báo còn mở. Thông báo "Nghi rò trở lại" cho điều hành viên, và cho đội nếu cảnh báo đang được giao. Cảnh báo cũ đã đóng thì theo Quy tắc 4 |


Những thay đổi dưới đây chỉ gắn nhãn hoặc thông báo, không tạo "Lần" mới. Người nhận theo bảng "Ai nhận thông báo gì" của thiết kế.


| `change_reason`                             | BE làm                                                                                                                                                                               |
| ------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `CLOSE_SUGGESTED`                           | Nhãn "Đề xuất đóng", thông báo điều hành viên                                                                                                                                        |
| `NOT_REDUCED_AFTER_REPAIR`                  | Nhãn "Chưa giảm sau sửa", thông báo điều hành viên. Không tự giao lại cho đội                                                                                                        |
| `RESUMED` (từ đề xuất đóng về đang diễn ra) | Nếu cảnh báo đã có kết quả hiện trường báo đã sửa: nhãn "Chưa giảm sau sửa", thông báo điều hành viên. Nếu chưa: bỏ nhãn "Đề xuất đóng", cập nhật lặng lẽ. Không tự giao lại cho đội |
| `URGENT`                                    | Cờ "cần xử lý gấp" (dấu hiệu vỡ ống). Thông báo ngay cho điều hành viên. Sự kiện `NEW` đã có `urgent = true` ngay từ đầu cũng được báo gấp như vậy                                   |
| `UPDATE`, `LATE_DATA`                       | Cập nhật số liệu. App tính lại ưu tiên theo quy tắc của công ty; thông báo "Ưu tiên tăng lên Cao" (thiết kế) là việc của app                                                         |
| `RETRACTED`                                 | Gạch lần đó, nhãn "Đã rút lại". Mọi lần của cảnh báo đều rút lại thì nhãn "Đề xuất đóng". Có đội đang làm thì báo điều hành viên quyết có huỷ việc hay không                         |
| `ENDED`, `ENDED_BY_CLOSURE`                 | Đánh dấu lần đó đã kết thúc                                                                                                                                                          |
| `MERGED`                                    | Cập nhật lần đang mở, hiện `note`                                                                                                                                                    |
| Các lý do còn lại                           | Cập nhật lặng lẽ                                                                                                                                                                     |


---

## 6. Luật AI giữ

### 6.1 Từ điểm bất thường tới sự kiện

- **Luồng đêm:** một số mỗi đêm, so với mức bình thường dựng từ các đêm hợp lệ gần nhất. Luồng này để bắt rò kéo dài, kể cả rò nhỏ.
- **Luồng 15 phút:** mỗi khung 15 phút, so với dự báo trong ngày. Luồng này để bắt rò lớn, vỡ ống trong vài giờ.
- Một sự kiện có thể đến từ luồng đêm, luồng 15 phút hoặc cả hai (`stream`).
- Các điểm bất thường **trong vòng 48 giờ** được gom lại. AI chỉ mở sự kiện khi đủ mạnh, đủ lâu, và không có lý do khác.
- Phương pháp và ngưỡng cụ thể nằm ở `ai.method`. App không cần biết. Đổi phương pháp không đổi hợp đồng này.

### 6.2 Nhật ký vận hành

- Đêm nào bị thao tác **phủ kín** thì AI không tính là đêm bất thường. Bất thường nằm trọn trong giờ thao tác thành sự kiện `EXPLAINED`.
- Bất thường **kéo dài quá giờ thao tác** vẫn là `LEAK`. AI ghi `op_log_overlap` và một câu `note`.
- Có nhật ký mới nhập sau, trùng giờ, phủ kín bất thường: AI chuyển sự kiện `LEAK` sang `RETRACTED`. Sự kiện `ENDED` thì giữ nguyên.
- Nhật ký bị huỷ: sự kiện đã rút vì nhật ký đó trở lại `ONGOING`, mang lý do `UNRETRACTED` và giữ mã cũ.
- Một nhật ký quá giờ dự kiến mà chưa được sửa thì AI coi như kết thúc đúng giờ dự kiến.

### 6.3 Vòng đời sự kiện


| Từ                            | Sang              | Khi nào                                                                                                                                                                                                                                  |
| ----------------------------- | ----------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| —                             | `ONGOING`         | Đủ căn cứ (mục 6.1)                                                                                                                                                                                                                      |
| `ONGOING`                     | `CLOSE_SUGGESTED` | Lưu lượng đêm trở về dải bình thường **2 đêm** liền. Sự kiện chỉ thấy ở luồng 15 phút (vỡ ống): số đo 15 phút đã về dải bình thường, **và đêm kế tiếp** cũng trong dải. Lưu lượng đêm là phép kiểm sau sửa mà hướng dẫn DMA của IWA dùng |
| `CLOSE_SUGGESTED`             | `ONGOING`         | Bất thường quay lại (`RESUMED`)                                                                                                                                                                                                          |
| `CLOSE_SUGGESTED`             | `ENDED`           | Bình thường **7 đêm** liền, tính từ đêm đầu tiên trở lại bình thường                                                                                                                                                                     |
| `ONGOING` / `CLOSE_SUGGESTED` | `ENDED`           | Cảnh báo chứa sự kiện bị đóng (`ENDED_BY_CLOSURE`, mục 6.5)                                                                                                                                                                              |
| `ONGOING` / `CLOSE_SUGGESTED` | `RETRACTED`       | Số về muộn, số lỗi hoặc nhật ký mới cho thấy không phải rò                                                                                                                                                                               |
| `RETRACTED`                   | `ONGOING`         | Căn cứ để rút lại không còn (`UNRETRACTED`)                                                                                                                                                                                              |


Bảng trên là của sự kiện `LEAK`. Sự kiện `EXPLAINED` và `DATA_ERROR` đơn giản hơn: chúng ở `ONGOING` rồi sang `ENDED` khi thao tác hoặc lỗi số đo đã hết. Sự kiện `EXPLAINED` cũng có thể chuyển thành `LEAK` (mục 6.2).

Ngoài ra:

- **"Về dải bình thường" nghĩa là lưu lượng giảm đủ bằng mức đã tăng.** Đây là cách kiểm sau sửa trong hướng dẫn DMA của IWA: so lưu lượng đêm trước và sau sửa. Giảm bằng mức đã tăng thì xong. Giảm ít hơn hoặc không giảm thì có thể còn chỗ rò khác. Vì vậy sự kiện chỉ giảm một phần thì vẫn `ONGOING`. Khi `v_ai_closures` đã có `repaired_at` mà 2 đêm sau đó lưu lượng vẫn chưa về dải, AI ghi một phiên bản với lý do `NOT_REDUCED_AFTER_REPAIR`.
- **Không đề xuất đóng khi thiếu số.** Đêm thiếu dữ liệu không được tính là đêm bình thường.
- **Giữ nguyên mức bình thường** khi DMA có sự kiện `LEAK` chưa kết thúc, để chỗ rò không bị học thành bình thường.

### 6.4 Số về muộn

- Mỗi lần chạy, AI xét lại từ khung có số về muộn sớm nhất. Mặc định AI xét lại tối đa 3 ngày. Số về muộn hơn thế cần một lần `RECOMPUTE`.
- Nhật ký vận hành và kết luận thì khác: có cái mới, sửa hoặc huỷ, AI xét lại **mọi sự kiện chưa kết thúc** có giờ trùng, dù cũ bao nhiêu ngày. Nhật ký trùng cảnh báo đã đóng thì app đã khoá, nên AI không phải xét lại.
- Sự kiện có thể được ước lại `started_at_est`, `excess_m3h`, `lost_m3`, `trend`. **`detected_at` không bao giờ đổi.**

### 6.5 Khi cảnh báo bị đóng

AI đọc `app.v_ai_closures` theo `updated_at` ở mỗi lần chạy.


| Lý do đóng                                  | AI làm                                                                                                                                                                                                                                             |
| ------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Đã sửa xong                                 | Kết thúc sự kiện. Học lại mức bình thường từ các đêm sau `repaired_at` (nếu có), không thì sau `closed_at`                                                                                                                                         |
| Thay đổi vận hành, Nhu cầu dùng nước hợp lệ | Kết thúc sự kiện. Học lại mức bình thường từ sau `closed_at`                                                                                                                                                                                       |
| Số đo lỗi                                   | Kết thúc sự kiện. Loại khoảng của sự kiện khỏi lịch sử dùng để học                                                                                                                                                                                 |
| Không phát hiện rò                          | Kết thúc sự kiện, học lại mức bình thường từ sau `closed_at`. Nếu lúc đóng sự kiện vẫn `ONGOING` (`closed_while_ai_open`), AI đánh dấu "mức nền có thể chứa rò" và vẽ thêm mức nền trước sự kiện làm đường tham chiếu trên biểu đồ (mục 9, việc 5) |


AI cũng lưu các kết luận này làm **nhãn** để chỉnh ngưỡng định kỳ. Mỗi lần chỉnh là một phiên bản mới trong `ai.method`, kèm một lần `RECOMPUTE` có báo trước.

### 6.6 Chất lượng số đo

AI tự xét:

- số đứng (cùng giá trị kéo dài);
- số âm ở đồng hồ một chiều;
- nhảy vọt một vài điểm;
- đồng hồ về 0 bất thường (không có nhật ký đóng van);
- khoảng thiếu dài.

Những đoạn này **không phải nghi rò**. AI ghi thành sự kiện `DATA_ERROR` và cập nhật `ai.dma_status`.

### 6.7 Mức nghiêm trọng (AI) và ưu tiên (công ty)

Các công ty nước xếp ưu tiên theo cả **lượng nước mất** lẫn **hậu quả**: khách mất nước, khách quan trọng như bệnh viện, vị trí như đường lớn, loại ống, và nguồn lực đội. Hướng dẫn DMA của IWA ưu tiên DMA theo lượng rò vượt mức, tổng hoặc trên mỗi 100 đấu nối. Các hệ thống thương mại như TaKaDu cho độ lớn và xu hướng, còn người vận hành đặt ưu tiên. AI chỉ có số đo, nên hợp đồng chia như sau.

**AI trả mức nghiêm trọng**, toàn số đo được, không chia mức:

- `excess_m3h`, `lost_m3`: nước đang mất và đã mất.
- `trend`: đang tăng, ổn định hay giảm.
- `urgent`: dấu hiệu vỡ ống. Mọi công ty nước đều xếp loại này cao nhất.
- `severity_reasons`: lý do giải thích (mục 7.4).

**App và công ty quyết ưu tiên:**

- Ưu tiên là trường của cảnh báo trong app. Điều hành viên đặt tay, hoặc app gợi ý theo quy tắc do công ty cấu hình.
- Quy tắc kết hợp mức nghiêm trọng và độ tin cậy của AI với dữ liệu hậu quả mà app có: khách quan trọng và số đấu nối trong DMA, loại ống, vị trí.
- AI không đặt ngưỡng nào cho ưu tiên.

### 6.8 Độ tin cậy

Độ tin cậy trả lời câu hỏi: lưu lượng có thật sự đã đổi, hay chỉ là dao động, thao tác hoặc lỗi số.


| Mức            | Khi nào                                                                                                                                           |
| -------------- | ------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Thấp**       | Có ít nhất một lý do làm giảm độ tin cậy: thiếu số trong khoảng sự kiện (`PARTIAL_DATA`), hoặc trùng giờ với nhật ký vận hành (`OPS_LOG_OVERLAP`) |
| **Cao**        | Không có lý do làm giảm, và sự kiện được xác nhận độc lập: hai luật trở lên cùng báo, hoặc cả hai luồng cùng thấy                                 |
| **Trung bình** | Các trường hợp còn lại                                                                                                                            |


---

## 7. Danh mục mã

### 7.1 Sự kiện


| Nhóm                  | Mã                                                                                                  |
| --------------------- | --------------------------------------------------------------------------------------------------- |
| Loại (`kind`)         | `LEAK` nghi rò · `EXPLAINED` đã giải thích (do vận hành) · `DATA_ERROR` lỗi số đo                   |
| Tình trạng (`status`) | `ONGOING` đang diễn ra · `CLOSE_SUGGESTED` đề xuất đóng · `ENDED` đã kết thúc · `RETRACTED` rút lại |
| Luồng (`stream`)      | `NIGHT`, `DAY15`, `BOTH`                                                                            |
| Độ tin cậy            | `HIGH`, `MEDIUM`, `LOW`                                                                             |
| Xu hướng (`trend`)    | `RISING`, `STABLE`, `FALLING`                                                                       |


### 7.2 Luật đã báo (`detected_by`)

Đây là **danh sách mở**. Mỗi mã có tên và mô tả tiếng Việt trong `ai.method`. AI thêm hoặc bỏ luật mà không cần đổi hợp đồng.

- BE chỉ **hiển thị** tên luật, lấy từ `ai.method`.
- BE **không rẽ nhánh** theo mã luật. Mọi quyết định của BE dựa vào `kind`, `status` và `change_reason`.

Riêng mã `DATA_RULE` cố định: nó dùng cho sự kiện `DATA_ERROR` (mục 6.6).

### 7.3 Lý do có phiên bản mới (`change_reason`)

`NEW` · `UPDATE` (chỉ đổi số liệu) · `TYPE_TO_LEAK` · `TYPE_TO_EXPLAINED` · `CLOSE_SUGGESTED` · `RESUMED` · `ENDED` · `ENDED_BY_CLOSURE` · `RETRACTED` · `UNRETRACTED` · `MERGED` · `URGENT` · `NOT_REDUCED_AFTER_REPAIR` · `LATE_DATA` · `METHOD_CHANGE`

### 7.4 Lý do giải thích mức nghiêm trọng và lý do giảm độ tin cậy

**Lý do giải thích** (`severity_reasons`). Chúng hiện kèm sự kiện để người đặt ưu tiên hiểu bất thường thuộc dạng nào.


| Mã                | Ý nghĩa                                                                                                             |
| ----------------- | ------------------------------------------------------------------------------------------------------------------- |
| `ABRUPT_STEP`     | Tăng đột ngột                                                                                                       |
| `PERSISTENT`      | Kéo dài nhiều đêm                                                                                                   |
| `BOTH_STREAMS`    | Cả luồng đêm và luồng 15 phút đều thấy                                                                              |
| `PRESSURE_DROP`   | Áp lực giảm cùng lúc                                                                                                |
| `AFTER_OPERATION` | Bắt đầu cùng lúc với một thao tác nhưng không trở về bình thường. Thiết kế gọi đây là trường hợp đáng kiểm tra nhất |
| `RECENT_REPAIR`   | DMA vừa sửa gần đây, có thể rò lại                                                                                  |


**Lý do giảm độ tin cậy** (`confidence_reasons`):


| Mã                | Ý nghĩa                           |
| ----------------- | --------------------------------- |
| `PARTIAL_DATA`    | Thiếu số trong khoảng của sự kiện |
| `OPS_LOG_OVERLAP` | Trùng giờ với nhật ký vận hành    |


### 7.5 Lý do đóng cảnh báo (app ghi, AI đọc)

App có thể dùng mã riêng, miễn bản xem `v_ai_closures` trả đúng 5 mã dưới đây.


| Mã                   | Tên trên giao diện       |
| -------------------- | ------------------------ |
| `REPAIRED`           | Đã sửa xong              |
| `NO_LEAK_FOUND`      | Không phát hiện rò       |
| `OPERATIONAL_CHANGE` | Thay đổi vận hành        |
| `LEGITIMATE_DEMAND`  | Nhu cầu dùng nước hợp lệ |
| `METER_ERROR`        | Số đo lỗi                |


---

## 8. Thời gian và sự cố


| Tình huống            | Cam kết                                                                                                                                  |
| --------------------- | ---------------------------------------------------------------------------------------------------------------------------------------- |
| Một lần chạy `DETECT` | Xong trong **5 phút** sau lời báo                                                                                                        |
| AI chậm hoặc lỗi      | Kết quả cũ vẫn dùng được. `ai.run` và `/health` cho biết "Phân tích tới hh:mm". Quá 1 giờ thì BE báo đội phát triển                      |
| Lỡ tin "đã chạy xong" | Không mất, việc nền 2 đọc theo `seq` (mục 2.3)                                                                                           |
| eKMap lỗi, mất điểm   | AI coi là thiếu số, không phải rò. eKMap có API lấy bù thì số lấy bù vào như số về muộn                                                  |
| Chạy lại quá khứ      | AI chạy lại được bất kỳ khoảng nào, đúng như "lúc đó biết gì", nhờ `received_at` và `recorded_at`. Dùng để kiểm thử và để so phương pháp |


---

## 9. Việc đội app cần làm

Các giá trị dưới đây AI đã chốt từ dữ liệu Huewaco: thiết bị và thông số SCADA, các lớp GIS trên eKMap, phiếu công việc.


| #   | Việc                                                              | Chi tiết                                                                                                                                                                                                                                                                                                                                                                     | Căn cứ trong dữ liệu Huế                                                                                                                                                                                                                                                                                                                                   |
| --- | ----------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1   | Lưu chiều vào/ra, hiệu lực và diện phân tích của đồng hồ theo DMA | Thêm `sign`, `valid_from`, `valid_to`, `monitored` vào `meters` (mục 3.2). `monitored` theo quy tắc ở mục 3.2: bỏ đồng hồ khách hàng lớn và chất lượng nước. Đổi DMA thì đóng dòng cũ, thêm dòng mới. **Giá trị ban đầu do AI cung cấp** (chiều từ truy vết mạng ống GIS và số liệu đo, diện phân tích từ cây đơn vị SCADA); app nhập một lần, sau đó cập nhật khi eKMap đổi | Lớp đồng hồ GIS ghi chức năng từng đồng hồ (biên CMA, biên SubCMA); lớp ống và ranh DMA cho phép truy vết chiều chảy. Cây đơn vị quản lý SCADA có nhánh Khách hàng lớn và nhánh Chất lượng nước                                                                                                                                                            |
| 2   | Lấy đủ 4 thông số lưu lượng mỗi đồng hồ                           | Lưu lượng thuận, lưu lượng ngược, bộ đếm thuận, bộ đếm ngược, cùng áp lực (mét cột nước). Đưa vào `v_ai_readings` (mục 3.1)                                                                                                                                                                                                                                                  | SCADA Huế có sẵn `luuluong`, `luuluongnghich`, `luuluongtong`, `luuluongnghichtong`, `apluc` (đơn vị m)                                                                                                                                                                                                                                                    |
| 3   | Xử lý tín hiệu `change_reason`                                    | Theo bảng ở mục 5.2. Đặc biệt `TYPE_TO_LEAK`, `UNRETRACTED`, `URGENT`, `NOT_REDUCED_AFTER_REPAIR` phải được thông báo, dù sự kiện giữ mã cũ                                                                                                                                                                                                                                  | Thiết kế v4, Phần 7: "thao tác xong mà lưu lượng vẫn cao" và "huỷ nhật ký"                                                                                                                                                                                                                                                                                 |
| 4   | Trường ưu tiên trên cảnh báo                                      | Thêm trường ưu tiên vào `alerts` (Cao, Trung bình, Bình thường, cùng thang với phần mềm công việc của Huewaco). Điều hành viên đặt; app gợi ý theo quy tắc công ty cấu hình, kết hợp mức nghiêm trọng và độ tin cậy của AI với dữ liệu hậu quả (mục 6.7)                                                                                                                     | Phiếu công việc Huewaco đã có trường `mucDoUuTien` do người đặt. Dữ liệu hậu quả có sẵn: danh sách khách hàng lớn trong từng DMA (nhánh Khách hàng lớn của SCADA; dùng làm thông tin hậu quả, không phải điểm phân tích); lớp ống GIS có đường kính, vật liệu, năm lắp đặt và DMA cho từng đoạn ống. Lớp ranh DMA có trường số hộ (`soho`) để công ty điền |
| 5   | Đường mức nền trước cảnh báo trên biểu đồ                         | Khi cảnh báo đóng với lý do "Không phát hiện rò" mà AI vẫn thấy nghi rò, FE vẽ thêm đường mức nền trước sự kiện, chú thích "Mức nền trước cảnh báo C-…". AI cung cấp đường này trong `ai.series` (mục 6.5)                                                                                                                                                                   | —                                                                                                                                                                                                                                                                                                                                                          |


## 10. Ví dụ đầy đủ một vòng

Ví dụ dùng cảnh báo C-2036 trong thiết kế. DMA Thị trấn Lăng Cô đã có cảnh báo mở từ 04/12. Lần 1 đã kết thúc ngày 11/12, nhưng chưa ai đóng cảnh báo.

1. 15/12 lúc 05:08, BE gọi `POST /ai/v1/notify` với `data_until = 15/12 05:00`, ngay sau khi đêm 15/12 có đủ số. AI trả `run_id = 17801`.
2. AI đọc `v_ai_readings` 8 tuần gần nhất, cùng nhật ký và kết luận mới. AI thấy DMA Lăng Cô vượt dải 3 đêm liền (13, 14, 15/12), không trùng nhật ký.
3. AI ghi `ai.series` và `ai.dma_status`, rồi ghi một dòng `ai.event_version`:

```json
{
  "event_code": "E-20261215-0007", "version": 1, "run_id": 17801,
  "change_reason": "NEW", "dma_id": "5c1d9e2a-7b3f-4a60-8e4d-1f2a3b4c5d6e", "meter_codes": ["LC-01"],
  "kind": "LEAK", "stream": "NIGHT", "status": "ONGOING",
  "started_at_est": "2026-12-13T01:00:00+07:00",
  "detected_at": "2026-12-15T05:10:00+07:00",
  "excess_m3h": 6.4, "lost_m3": 333, "trend": "STABLE", "urgent": false,
  "severity_reasons": ["PERSISTENT"], "confidence": "MEDIUM", "confidence_reasons": [],
  "detected_by": ["NIGHT_COUNT"], "op_log_overlap": [],
  "note": "Lưu lượng đêm cao hơn bình thường 6,4 m³/h từ đêm 13/12", "data_basis": "FULL"
}
```

4. Trong cùng giao dịch đó, AI ghi `ai.run.status = SUCCEEDED` và `seq = 8720`. Lúc 05:10, AI gọi `POST {BE}/api/ai/run-finished`.
5. BE đọc `seq > mốc`. Thấy `NEW` với `kind = LEAK`, BE chép sang `app.events`:
   - DMA Lăng Cô đang có cảnh báo C-2036 mở, nên sự kiện thành "Lần 2" (Quy tắc 2).
   - BE thông báo "Nghi rò lần 2" và lưu mốc mới, trong cùng một giao dịch.
   - "Thời điểm cảnh báo" của C-2036 vẫn là 04/12 05:10. "Bắt đầu nghi rò" hiện 13/12, lấy từ `started_at_est`.
6. Ngày 18/12 đội hiện trường báo đã sửa. Đêm 19 và 20/12 lưu lượng về bình thường:
   - AI ghi một phiên bản mới với `CLOSE_SUGGESTED`. App gắn nhãn "Đề xuất đóng" và thông báo điều hành viên.
   - Điều hành viên đóng với lý do `REPAIRED`.
   - Lần chạy sau, AI đọc `v_ai_closures`, ghi phiên bản mới với `ENDED_BY_CLOSURE`, và học lại mức bình thường từ sau `repaired_at`.