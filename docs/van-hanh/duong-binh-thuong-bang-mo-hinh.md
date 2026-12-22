# Đường bình thường bằng mô hình: chạy song song và cách bật

Ngày: 22/12/2026. Mô hình chỉ thay **đường bình thường của lưu lượng 15 phút**. Luật đêm, áp lực, lỗi số đo và vòng đời sự kiện giữ nguyên.

## 1. Chạy thế nào

```
sau nửa đêm, khi đã có số tới 23:45
  dịch vụ forecast (GPU) ── đọc 28 ngày trước, bỏ đoạn rò, lỗi số, thao tác vận hành
                         └─ Chronos-2 dự báo 7 ngày tới, 15 phút một điểm → ai.model_forecast (bảng nội bộ)
mỗi 15 phút, như hiện nay
  dịch vụ ai ── so số đo với dải ── dải lấy từ 2b_res, hoặc từ dự báo nếu đã bật
```

- **Dự báo 1 lần mỗi ngày, so số đo vẫn 15 phút một lần,** nên báo không chậm hơn. Dự báo dày hơn thì chính xác hơn, nhưng mô hình thấy luôn đoạn rò vừa bắt đầu và coi là bình thường.

  | Dự báo lại mỗi (Huế, 456 ngày, 1 ngày có báo/đồng hồ/tháng) | Sai số | Bắt +50% 2 giờ | Bắt +100% 2 giờ | Bắt +30% 6 giờ |
  |---|---|---|---|---|
  | **24 giờ** | 10,9% | **57%** | **83%** | **42%** |
  | 6 giờ | 9,3% | 55% | 78% | 35% |
  | 1 giờ | 7,7% | 27% | 33% | 20% |
  | 15 phút | 6,9% | 7% | 5% | 11% |

- **Khi có nghi rò đang mở,** AI dùng bản dự báo phát hành trước lúc rò bắt đầu. Quá 7 ngày thì lặp lại tuần dự báo đó.
- **Không có dự báo** (GPU hỏng, đồng hồ mới dưới 7 ngày số, bản dự báo cũ quá 2 ngày) thì ngày đó tự dùng 2b_res.
- **App không phải sửa gì:** vẫn đọc các cột `normal`, `lower`, `upper`.

| Phần | Ở đâu |
|---|---|
| Chọn bản dự báo cho từng ngày, chuẩn bị đầu vào | `src/leakdetect_ai/detection/model_line.py` |
| Dự báo hằng đêm, dự báo bù các đêm cũ | `src/leakdetect_ai/runs/daily_forecast.py` |
| Bảng so hai cách | `src/leakdetect_ai/runs/compare_normal_lines.py` |

## 2. Lệnh

```bash
docker compose --profile gpu up -d --build forecast     # chạy song song; máy cần GPU NVIDIA
docker logs --tail 20 leakdetect_ai_forecast
python3 -m leakdetect_ai.runs.compare_normal_lines --days 14
python3 -m leakdetect_ai.runs.daily_forecast --from 2026-12-18 --to 2026-12-20   # dự báo bù
```

**Bật:** đặt `AI_NORMAL_15M=chronos2` trong `.env`, rồi `docker compose up -d --no-deps ai`.
**Tắt:** đặt lại `2b_res`, chạy cùng lệnh.

Lần chạy đầu sau khi đổi ghi phiên bản mới vào `ai.method`, và tính lại 3 ngày gần nhất. Các ngày cũ hơn giữ dải đã ghi.

## 3. Kết quả trên Hà Nội tới 17/12 (15 ngày, 3 DMA của app)

| DMA | Cách | Sai số | Chấm đỏ | Lần cao liền 1 giờ | Bắt +50% 2 giờ | Bắt +100% 2 giờ | Bắt +30% 6 giờ |
|---|---|---|---|---|---|---|---|
| Gộp 44.1 + 44.3 + 44.4 | 2b_res | 10,9% | 2,5% | 5 | 82% | 98% | 81% |
| | Chronos-2 | 9,5% | 4,8% | 8 | 88% | 94% | 83% |
| 44.2 | 2b_res | 11,1% | 1,7% | 3 | 81% | 97% | 72% |
| | Chronos-2 | 10,6% | 2,1% | 4 | 83% | 96% | 73% |
| 34-DMA1 | 2b_res | 5,4% | 1,1% | 0 | 96% | 100% | 98% |
| | Chronos-2 | 5,2% | 2,8% | 3 | 99% | 99% | 97% |

- Chronos-2 dự báo sát hơn một chút ở cả 3 DMA, nhưng **báo nhiều hơn** (15 lần so với 8).
- Khả năng bắt chưa hơn rõ: nhỉnh hơn ở 5 trên 9 ô, kém hơn 1–4 điểm ở 4 ô còn lại, dù báo nhiều hơn.
- Chạy lại toàn bộ với công tắc bật ra 4 nghi rò thay vì 2. Chưa có kiểm tra hiện trường nên chưa biết cái nào đúng.
- Độ rộng dải (`sigma_scale` 0,84) đang lấy từ Huế, cho số lần báo bằng 2b_res ở đó.

## 4. Khi nào nên bật

Đủ cả ba, xem bằng `compare_normal_lines`:

1. Có ít nhất 4 tuần số liên tục sau khi eKMap chạy lại, để có đủ cuối tuần.
2. Ở cùng số lần báo với 2b_res, Chronos-2 bắt được bằng hoặc hơn ở cả 3 DMA. Nếu báo nhiều hơn thì nới `sigma_scale` trước khi so, và đặt `METHOD_VERSION` mới.
3. Dự báo có đủ mỗi đêm trong 2 tuần liền.

Nếu cần trình diễn sớm thì bật trên một DB riêng, không bật trên DB app đang dùng.
