# EOV-LeakDetect: phần AI

Phần AI của EOV LeakDetect, triển khai Hà Nội (Hawacom, dữ liệu eKMap IoT): tính dải bình thường, chấm bất thường và sự kiện nghi rò cho từng DMA.

Đội AI quản lý **schema `ai`**. Đội app quản lý **schema `app`** và FE/BE. Hai bên gọi nhau theo hợp đồng.

| Cần gì | Xem |
|---|---|
| Đọc kết quả AI, nối BE với AI (đội app) | [docs/app/GUI-DOI-APP.md](docs/app/GUI-DOI-APP.md) |
| Hợp đồng AI – App 1.1 | [docs/app/hop-dong-ai-app-v1.md](docs/app/hop-dong-ai-app-v1.md) |
| Chạy, triển khai, chạy lại quá khứ | [docs/van-hanh/chay-san-pham-ai.md](docs/van-hanh/chay-san-pham-ai.md) |
| Mô hình Chronos-2: chạy song song, cách bật | [docs/van-hanh/duong-binh-thuong-bang-mo-hinh.md](docs/van-hanh/duong-binh-thuong-bang-mo-hinh.md) |
| Vì sao chọn dải và luật này | [docs/phan-tich/](docs/phan-tich/) (bước 1 đến 3.4) |

## Tình trạng và việc tiếp theo (25/12/2026)

- Đang chạy bản `hn-2026.12.24-rules8`. Nguồn số đo dừng lúc 00:56 ngày 17/12, nên `health` báo `DEGRADED`; dịch vụ không hỏng.
- **Việc kế tiếp, chờ duyệt quy tắc:** mỗi đồng hồ một mức nghi rò mỗi ngày. Vàng: lưu lượng đêm cao hơn mức thường. Đỏ: có dấu hiệu ít nhất 5 trong 7 đêm. Giữ màu tới khi hết dấu hiệu 3 đêm liền. Xám: chưa đủ số. Cùng một quy tắc cho mọi nơi.
- Phần này **chưa có trong code**. Bản thử và số liệu nằm ở repo nghiên cứu: `notes/khao-sat-ba-mau-25-12.md`, `experiments/pipeline3/ba_mau_chot_2512.py`.
- Khi làm: thêm bảng mới bằng migration mới, không đổi bảng đang có; loại ngày lỗi số đo và ngày có thao tác vận hành; báo đội app trước vì hợp đồng §6.7 ghi AI không đặt mức ưu tiên.

## Cấu trúc

```
├── src/leakdetect_ai/
│   ├── detection/      thuật toán (chỉ method_spec ghi ai.method)
│   │   ├── method_spec.py      phương pháp và mọi tham số (ghi vào ai.method)
│   │   ├── normal_band.py      dải 15 phút (2b_res), dải đêm (2a), ngưỡng cố định
│   │   ├── series_engine.py    chuỗi đồng hồ, lưu lượng ròng DMA, dải theo ngày
│   │   ├── model_line.py       đường bình thường lấy từ dự báo của mô hình
│   │   ├── data_quality.py     lỗi số đo và mất áp từ nguồn (bước 3.3)
│   │   ├── event_rules.py      luật đêm và luật 15 phút (bước 3.1, 3.2)
│   │   └── event_lifecycle.py  vòng đời sự kiện (bước 3.4)
│   ├── runs/           một lần chạy phân tích
│   │   ├── app_views.py        đọc 4 bản xem của app "đúng như lúc đó biết"
│   │   ├── run_pipeline.py     tính, ghi ai.* và seq trong một giao dịch
│   │   ├── run_coordinator.py  nhận lời báo: không chạy chồng, gộp, gửi lại an toàn
│   │   ├── replay.py           chạy lại quá khứ, mỗi 15 phút một lời báo
│   │   ├── refresh_lines.py    tính lại ngưỡng cố định và dòng theo giờ, ngày; không chạy lại
│   │   ├── publish_stage.py    chép kết quả từ bản sao lên DB chính
│   │   ├── contract_check.py   kiểm app và ai còn khớp nhau không
│   │   ├── dma_quality.py      số liệu của từng DMA có đủ tốt để xét rò không
│   │   ├── daily_forecast.py   dự báo hằng đêm bằng Chronos-2, TimesFM (GPU)
│   │   └── compare_normal_lines.py  so đường bình thường của mô hình với cách đang dùng
│   ├── service/        service_api.py (notify, health, peaks), be_client.py (báo BE đã chạy xong)
│   ├── ingest/         lấy số đo eKMap, nạp vào app_dev
│   ├── dev/            chỉ khi phát triển: BE giả, live_feed, so dải với bản phân tích
│   └── settings.py, db.py, vn_time.py, admin.py
├── analysis/           các bước phân tích, ghi kết quả ra reports/
├── config/             sites.yaml (khai báo riêng từng nơi), danh sách đồng hồ, sự kiện đã biết (dev)
├── db/                 init (tài khoản), migrations (schema ai), dev_stub (app_dev giả bản xem của app)
├── docs/               app/ (gửi đội app), van-hanh/, phan-tich/
└── tests/              pytest trên DB tạm
```

`data/`, `reports/` và `.env` không nằm trong git. `data/` là số đo của khách hàng; `reports/` tạo lại được bằng `analysis/`.

## Chạy

Python 3.11 trở lên.

```bash
cp .env.example .env            # điền khoá eKMap, mật khẩu và AI_API_KEY
pip install -e '.[test]'
docker compose up -d --build    # Postgres 5441 và dịch vụ AI 8090
```

Dựng dữ liệu thử từ đầu và chạy lại quá khứ (`AI_APP_SCHEMA=app_dev`):

```bash
psql ... -f db/dev_stub/app_dev.sql -f db/dev_stub/seed_hanoi_meter_dma.sql   # user ld_owner
python3 -m leakdetect_ai.ingest.pull_history --from 2026-10-01
python3 -m leakdetect_ai.ingest.load_dev_readings
python3 -m leakdetect_ai.admin dev-stub-extras
python3 -m leakdetect_ai.runs.replay --reset
```

Kiểm thử (dựng một Postgres tạm trong RAM rồi tự xoá, cần Docker và `.env`):

```bash
tests/run_in_ram.sh
```

`test_bands_vs_analysis.py` so với bảng trong `reports/`, nên tự bỏ qua khi chưa có thư mục đó.

## Quy ước

- Mọi thời gian là giờ Việt Nam. eKMap ghi "Z" nhưng là giờ Việt Nam.
- Lưu lượng m³/h, áp lực m.
- Không có số thì không có dòng, không ghi 0.
- Đổi schema `ai`: thêm file migration mới, không sửa file đã chạy.
- AI không ghi vào schema `app`.
