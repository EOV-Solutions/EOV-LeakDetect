# Trả lời: chốt luồng App – AI và lần chạy thử từ 16/12

| | |
|---|---|
| Ngày | 22/12/2026 |
| Người gửi | Đội AI |
| Trả lời cho | `CHOT-LUONG-APP-AI.md` |

## 1. Tóm tắt

**Đội AI đồng ý toàn bộ kịch bản của app, gồm mốc 16/12 và cách nạp một lần rồi báo từng khung.**

Đội AI đã chạy thử đúng kịch bản này trên một bản sao DB: đạt cả bảng kiểm ở mục 5 và kết quả ở mục 6 của app. 100 khung đều `PARTIAL`, trung bình 0,8 giây một khung.

**Đội AI chưa quay mốc.** Hai bên thống nhất file này xong thì AI quay, mất dưới 1 phút.

## 2. Mẫu trả lời

```
Đồng ý mốc 2026-12-16 00:00 (giờ Việt Nam):          có
Đồng ý app nạp một lần rồi báo từng khung:           có
1. Chỉ dùng số tới data_until:                       có
2. Số nạp lại (received_at muộn):                    dùng bình thường
3. changed_at, detected_at, giới hạn mỗi giờ:        theo giờ số đo
4. Gọi lại khung FAILED:                             chạy lại, với run_id mới
5. Sau quay mốc: seq tiếp theo = 12018 ; version tiếp theo của E-20261211-0001 = 117
6. IP máy gọi run-finished: 10.0.0.73  ; chờ gọi lại có chặn khung sau: không
7. Đã gửi hai tệp và hợp đồng bản 1.1:               gửi kèm file này
Giờ dự kiến "AI xong":                               trong vòng 15 phút sau khi app xác nhận
```

## 3. Giải thích thêm

**Câu 1.** AI chỉ đọc số đo có giờ đo không muộn hơn khung T. Số phía sau có sẵn trong DB cũng không ảnh hưởng.

**Câu 2.** Khi chạy thật, AI dùng mọi số đã có trong DB lúc chạy, dù `received_at` muộn bao lâu. Câu trong hợp đồng mục 3.1 chỉ áp dụng khi AI chạy lại quá khứ.
`LATE_DATA` chỉ xuất hiện khi một khung **đã phân tích** nhận thêm hoặc đổi số. Nếu app ghi lại điểm 23:56 ngày 15/12 thì khung đầu tiên có thể mang lý do này. Đó không phải lỗi.

**Câu 3.** Giờ ghi trong sự kiện là đầu khung cộng 30 phút, ví dụ khung 23:45 ghi 00:15 hôm sau. Trong kết quả cũ là cộng 20 phút, nên `changed_at` và `detected_at` lệch **10 phút** so với bảng app đã lưu. Số phiên bản không đổi. `started_at`, `finished_at` của `ai.run` là giờ máy.

**Câu 4.** Gọi lại khung `FAILED` thì AI chạy lại và trả `run_id` **mới**; dòng `FAILED` cũ vẫn còn. Nếu dịch vụ AI tắt giữa chừng, khung dở được ghi `FAILED` ở lần gọi kế tiếp và chạy lại. App chỉ nên sang khung sau nếu gọi lại 3 lần vẫn hỏng: khung sau tính lại 3 ngày gần nhất nên biểu đồ vẫn đủ.

**Câu 5.** `seq` và `run_id` luôn đi tiếp, không lùi. Các lần chạy tới 23:45 ngày 15/12 được đánh số lại từ 10098 đến 12017. App đang ở mốc 0 nên đọc từ đầu như bình thường. Ví dụ `run_id` 9998 trong tài liệu của app sẽ là 12018.

**Câu 6.** AI gửi `run-finished` ở luồng riêng nên khung sau vẫn chạy. AI gửi tối đa 3 lần, cách 30 giây. App trả `401`, `404`, `422` thì AI dừng ngay, không gửi lại.

## 4. Kết quả thử trên bản sao

| Kiểm | Kết quả |
|---|---|
| Sau khi quay mốc: khung cuối | 23:45 ngày 15/12 |
| Dòng `ai.series` từ 16/12 | 0 |
| `E-20261211-0001` | Phiên bản 116, `changed_at` 00:05 ngày 16/12 |
| Phiên bản sự kiện từ 00:20 ngày 16/12 | 0 |
| Xoá và nạp lại | 492 dòng |
| Sau 100 khung: `E-20261211-0001` | Phiên bản 141, 0,84 m³/h, 241,3 m³ |
| `E-20261217-0001`, `-0002` | Mở ở khung 23:45 ngày 16/12 |
| Điểm bất thường | Lưu lượng 11, áp lực 4 |
| `ai.series`, `ai.period_summary` so với trước khi quay mốc | Trùng toàn bộ |

## 5. Việc tiếp theo

| # | Bên | Việc |
|---|---|---|
| 1 | App | Xác nhận file này và giờ chạy. Gửi riêng khoá `run-finished` |
| 2 | AI | Quay mốc, cài địa chỉ và khoá, báo "AI xong" |
| 3 | App | Kiểm theo bảng ở mục 5 của app, mở cổng `10.0.0.55:8100` cho máy `10.0.0.73` |
| 4 | AI | Gọi thử với `FAILED`, `run_id` 0, `seq` 0, chờ `200` |
| 5 | App | Dừng việc nền, xoá, nạp lại, chạy 100 khung |
| 6 | Hai bên | Đối chiếu |

Từ khi AI quay mốc tới khi app chạy xong, biểu đồ AI chỉ có tới hết ngày 15/12.
