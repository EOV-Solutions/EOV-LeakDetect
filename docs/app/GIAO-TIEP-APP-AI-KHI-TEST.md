# App và AI giao tiếp thế nào, và cách phối hợp để test lại


|                 |                               |
| --------------- | ----------------------------- |
| Ngày            | 22/12/2026                    |
| Người gửi       | Đội AI                        |
| Cần app gửi lại | Mốc bắt đầu xoá số đo (mục 3) |


## 1. Hai bên giao tiếp qua đâu

Hai bên dùng chung DB `leakdetect`, và gọi nhau bằng hai lời báo ngắn. **Số đo và kết quả luôn nằm trong DB, lời báo chỉ để nói "có số mới" và "đã xong".**


| Bên | Ghi vào                                                        | Đọc từ       |
| --- | -------------------------------------------------------------- | ------------ |
| App | schema `app`: số đo, sơ đồ đồng hồ, cảnh báo, nhật ký vận hành | schema `ai`  |
| AI  | schema `ai`: khoảng bình thường, điểm bất thường, sự kiện      | schema `app` |


## 2. Một vòng, mỗi 15 phút


| Bước | Bên | Làm gì                                                                                                             |
| ---- | --- | ------------------------------------------------------------------------------------------------------------------ |
| 1    | App | Ghi số đo mới vào `app.bulk_meter_scada`                                                                           |
| 2    | App | Gọi AI: `POST http://10.0.0.73:8090/ai/v1/notify`, kèm `data_until` là đầu khung 15 phút vừa có số                 |
| 3    | AI  | Trả ngay `202` và `run_id`, rồi phân tích, thường khoảng 1 giây                                                    |
| 4    | AI  | Ghi kết quả vào `ai`, rồi gọi app: `POST {BE}/api/ai/run-finished`, kèm `run_id`, `seq`, `status`                  |
| 5    | App | Đọc các lần chạy có `seq` lớn hơn mốc đã đọc, trạng thái `SUCCEEDED` hoặc `PARTIAL`, rồi lấy sự kiện theo `run_id` |
| 6    | App | Sự kiện `LEAK` thì tạo hoặc cập nhật cảnh báo. Vẽ lại biểu đồ                                                      |
| 7    | App | Khi điều hành viên đóng cảnh báo, chỉ cần lưu vào `app`. Lần chạy sau AI tự đọc và kết thúc sự kiện                |


App chưa có cổng `run-finished` thì bỏ qua bước 4: đọc theo `seq` ở bước 5 là đủ, không mất kết quả.

## 3. Test lại bằng cách xoá số gần nhất

AI nhớ các mốc đã phân tích. Nếu chỉ app xoá số rồi nạp lại, AI trả `run_id` cũ và **không chạy lại**. Vì vậy AI phải quay về cùng mốc với app.


| Bước | Bên     | Làm gì                                                                                         |
| ---- | ------- | ---------------------------------------------------------------------------------------------- |
| 1    | **App** | **Gửi đội AI mốc bắt đầu xoá**, theo mẫu ở mục 4. Chưa xoá                                     |
| 2    | AI      | Sao lưu, đưa kết quả về ngay trước mốc đó, rồi báo "AI xong"                                   |
| 3    | App     | Dừng việc lấy số tự động, cất số ra bảng tạm, xoá số từ mốc đó tới hết, đặt lại các mốc đã đọc |
| 4    | App     | Nạp lại từng khung 15 phút và gọi AI như mục 2. Chờ xong khung này mới sang khung sau          |
| 5    | Hai bên | Đối chiếu kết quả                                                                              |


Câu lệnh cho bước 3, 4 và kết quả phải ra: `TEST-LUONG-APP-AI.md`. File đó viết sẵn cho mốc 11/12 00:00; chọn mốc khác thì thay ngày trong câu lệnh.

**Chọn mốc:**

- Mốc khác thì chọn 00:00 của một ngày từ 04/12 đến 16/12. AI cần khoảng 30 phút chuẩn bị. Mốc sau 11/12 thì nghi rò ở DMA 44.2 đã có sẵn, không thấy được lúc nó mở.

  **Đề nghị dùng 00:00 ngày 11/12.** Lúc 04:45 hôm đó AI mở nghi rò ở DMA 44.2, nên thử được cả phần cảnh báo. AI đã chuẩn bị sẵn mốc này, chỉ cần vài phút.
- 
- **Xoá từ mốc đó tới số cuối cùng**, không xoá một đoạn ở giữa.
- Xoá số của **cả 5 đồng hồ**.

App lỡ xoá trước rồi thì cũng không sao: cho AI biết mốc đã xoá, và chưa gọi `notify` cho tới khi AI báo xong.

## 4. App gửi lại đội AI

```
Mốc bắt đầu xoá:            2026-12-11 00:00 (giờ Việt Nam)
Đã xoá chưa:                chưa
Giờ muốn test:
Địa chỉ cổng run-finished:  (chưa có thì ghi "chưa có")
```

Khoá của cổng `run-finished` gửi riêng, không ghi vào file.