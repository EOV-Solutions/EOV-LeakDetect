# Bàn giao 21/12 và kế hoạch 22/12: nối với đội app (pha đầu)

> **Tài liệu cũ, chỉ để tra lại.** Tình trạng hiện tại: [README](../../README.md) và [chay-san-pham-ai.md](chay-san-pham-ai.md).

## 1. Hôm nay đã xong

**Mục tiêu bước 1:** app vẽ được phần bất thường trên số liệu Hà Nội. Bước này đã xong và đã kiểm.

- **Bảng `ai.series`:**
  - Có cho mọi đồng hồ (lưu lượng và áp lực), và cho DMA 44.1 (vào − ra).
  - Mỗi dòng có số đo, đường bình thường kèm dải, ngưỡng cố định và chấm đỏ.
  - Có hai loại khung: 15 phút và đêm.
- **Bảng `ai.normal_profile`:**
  - Dải theo từng khung 15 phút, kèm giai đoạn trong ngày.
  - Kim Nỗ chia theo giờ cố định. BD75 (81087) theo lịch cấp nước.
- **Bảng `ai.method`** (bản `hn-2026.12.21-band1`), **`ai.run`**, **`seq`**, **`ai.dma_status`:** chạy theo hợp đồng 1.1.
- **Dịch vụ:**
  - Có `POST /ai/v1/notify` và `GET /ai/v1/health`.
  - Báo "đã chạy xong" cho BE. Chưa có BE thật thì dùng BE giả.
- **Chạy lại 26/11 → 16/12, mỗi 15 phút:**
  - 2.016 lần chạy, không lần nào hỏng.
  - Mỗi lần trung bình 0,52 giây.
- **Khớp với phân tích bước 2.2:**
  - Ở mọi khung mà cả hai bên cùng có dải, số trùng 100%, lệch 0.
  - Đã so 11 chuỗi, gồm 34-DMA1 và Ô 44.
- **Kiểm thử:** 31 kiểm thử đều qua.
  - Có một kiểm thử so trực tiếp với file `reports/buoc2-2/dai_15p_*.csv`.
- **Tài liệu:**
  - `docs/van-hanh/chay-san-pham-ai.md`: cách chạy, truy vấn mẫu cho app.
  - `docs/van-hanh/review-san-pham.md`: rà soát, các lỗi đã sửa, các câu hỏi còn mở.

**Chưa làm:** luật sự kiện chốt từ bước 3.1–3.4 (NIGHT_MW, DAY15_K4M4, URGENT_PRESSURE, lỗi số đo mới, vòng đời). Phần sự kiện vẫn chạy luật TẠM, chưa đưa cho app xem.

## 2. Trạng thái hiện tại

- **DB chính** (`leakdetect`, cổng 5441):
  - Schema `ai` đang giữ kết quả lần chạy lại cuối.
  - Đọc từ schema tạm `app_dev`.
  - App có thể xem ngay.
- **Nguồn eKMap:** đã ngừng từ 17/12 khoảng 01:00. Chưa thử chạy thật được.
- **Chạy lại từ đầu:**

  ```bash
  cd leakdetect-ai
  PYTHONPATH=src python3 -m leakdetect_ai.runs.replay --reset
  PYTHONPATH=src python3 -m leakdetect_ai.dev.band_crosscheck
  PYTHONPATH=src:tests python3 -m pytest -q tests
  ```

## 3. Chỗ lệch giữa `docs/app/GUI-DOI-APP.md` (đã gửi app) và code

Cần chốt trước buổi làm việc với app. Hôm nay chưa sửa tài liệu gửi app.

| Tài liệu gửi app ghi | Code đang làm |
|---|---|
| Ngưỡng cố định "trống nếu chưa đặt", công ty đặt cho từng đồng hồ | AI tự tính từ dữ liệu: trung vị 28 ngày ± 2 × độ phân tán (theo yêu cầu của thầy) |
| `normal_profile` tách ngày thường và cuối tuần | Mỗi ngày chỉ có một loại: loại của chính ngày đó. BD75 dùng `ALL` |
| Giai đoạn trong ngày "suy ra từ dữ liệu" | Giờ cố định ghi trong `ai.method`: Kim Nỗ chia 01/05/09/17/22 giờ; BD75 theo lịch cấp 06:15/10:15/16:15/22:15 |

## 4. Câu hỏi cần trả lời (chi tiết ở `review-san-pham.md`)

1. DMA chỉ có một đồng hồ có cần dòng riêng theo `dma_id` trong `ai.series` không? Hiện app phải lấy chuỗi của đồng hồ vào.
2. Khung có nhật ký vận hành hoặc có lỗi số đo có nên tô đỏ không? Hiện vẫn tô đỏ, ví dụ lúc mất áp 02–03/12.
3. App có cần cả hai đường (ngày thường và cuối tuần) cùng lúc không?
4. Áp lực 81087 đo bằng m hay bar? Trung bình 2,6, trong khi Kim Nỗ khoảng 20.
5. Có thêm migration 004 để `normal_profile` có khoá duy nhất không?
6. Dịch vụ AI chạy ở đâu (máy nào, cổng nào), và chạy kiểu gì (systemd hay docker)?

## 5. Kế hoạch 22/12: nối với app, pha đầu

**Mục tiêu pha đầu:** FE vẽ được biểu đồ 34-DMA1, rồi Ô 44, từ `ai.*` thật. BE và AI gọi nhau đúng hợp đồng. Pha này chưa có cảnh báo.

### Sáng: chuẩn bị (đội AI)

1. Chốt các câu hỏi ở mục 4 với anh/chị phụ trách.
2. Sửa `docs/app/GUI-DOI-APP.md` cho khớp code (mục 3). Tăng số bản lên 1.2. Hợp đồng 1.1 giữ nguyên.
3. Chạy dịch vụ AI trên máy chung:
   - `service_api` ở cổng 8090.
   - Đặt `AI_API_KEY` trong `.env`.
   - Mở `/ai/v1/health` để kiểm tra.
4. Gửi cho app:
   - Địa chỉ dịch vụ AI.
   - Khoá `X-API-KEY`. Gửi riêng, không ghi vào tài liệu.
   - Tài khoản `be_reader`.
   - Truy vấn mẫu ở `chay-san-pham-ai.md`.

### Cùng đội app

| # | Việc | Bên làm | Kiểm bằng |
|---|---|---|---|
| 1 | FE đọc `ai.series` và `ai.normal_profile` bằng `be_reader`. Vẽ 34-DMA1: số đo, dải, ngưỡng cố định, chấm đỏ. Sau đó vẽ Ô 44 và DMA 44.1 (vào − ra) | App | Đối chiếu vài khung với `band_crosscheck`. Ví dụ 34-DMA1 lúc 03/12 10:15: 6,360 [5,079; 7,641] |
| 2 | App gửi script schema `app` (4 bản xem và tài khoản `ai_reader`). AI chạy script, rồi so tên cột với `app_views.py` | App → AI | Cả 4 truy vấn trong `app_views.py` chạy được trên `app` |
| 3 | Kiểm `v_ai_meter_dma`: dấu vào/ra, `valid_from`, và đổi sơ đồ 01/12 09:00 của 70301 và 70401 | App + AI | Kết quả chạy trên `app` khớp với kết quả chạy trên `app_dev` |
| 4 | Kiểm `v_ai_readings`: `received_at` là giờ app nhận số thật; giờ eKMap có chữ "Z" là giờ Việt Nam; áp lực tính bằng m | App | Không có số đo nào có `received_at` < `measured_at` + 15 phút |
| 5 | BE gọi `POST /ai/v1/notify` sau mỗi lần nạp số. AI gọi lại `BE_RUN_FINISHED_URL`. BE đọc theo `seq` | App + AI | Thử một vòng: gọi `notify` → `202` → `ai.run` có `seq` mới → BE nhận tin |
| 6 | Chuyển AI sang dùng `app`: đặt `AI_APP_SCHEMA=app`, xoá kết quả chạy trên `app_dev`, chạy lại | AI | Lệnh `band_crosscheck` lại khớp 100% |

**Lưu ý cho việc 6:** `reset-ai-dev` chỉ chạy được khi đang dùng `app_dev`. Muốn xoá kết quả cũ thì xoá trước khi đổi sang `app`, hoặc tạo DB mới.

### Nếu eKMap có số lại

- Bình thường, việc nền của BE tự lấy số và gọi `notify`.
- Nếu BE chưa sẵn sàng: chạy `live_feed` ghi vào `app_dev` để xem chạy thật. Chỉ dùng khi còn ở `app_dev`.

### Xong pha đầu khi

- FE hiện đúng ba đường, dải và chấm đỏ cho 34-DMA1 và Ô 44.
- Một vòng `notify` → chạy → `seq` → BE đọc chạy được trên máy chung.
- Kết quả chạy trên schema `app` khớp với kết quả trên `app_dev`, và khớp với phân tích bước 2.2.

## 6. Sau pha đầu

1. Thay luật TẠM bằng luật chốt bước 3.1–3.4:
   - NIGHT_MW, DAY15_K4M4, URGENT_PRESSURE.
   - Lỗi số đo: STUCK, SPIKE, ZERO, GAP, P_ALONE.
   - Vòng đời: B, CUSUM, med3, Theil–Sen.
2. Chạy lại và kiểm các sự kiện mong đợi:
   - DMA 44.2: sự kiện đêm khoảng 11/12; sự kiện 15 phút khoảng 01:45 ngày 16/12.
   - Ô 44: sự kiện 15 phút khoảng 11:45 ngày 05/12.
   - Mất áp 02–03/12 phải ra EXPLAINED, không ra LEAK.
3. Mở phần cảnh báo cho app: `ai.event_version`, xử lý `change_reason` theo mục 5.2 của hợp đồng.
