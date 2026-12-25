# Chạy phần AI theo hợp đồng (bản thử Hà Nội)

Ngày: 22/12/2026, cập nhật 25/12/2026. Theo hợp đồng AI – App bản 1.1 ([hợp đồng](../app/hop-dong-ai-app-v1.md)).

## 1. Đã có gì

| Phần | Trạng thái |
|---|---|
| `GET /ai/v1/peaks` | Có. Khung giờ cao điểm để app tô nền biểu đồ (`detection/peaks.py`) |
| `POST /ai/v1/notify`, `GET /ai/v1/health` | Có. Trả `202`, gửi lại an toàn, gộp lời báo, `503` khi bảo trì |
| `ai.run`, `seq` | `seq` cấp lúc lần chạy xong, cùng giao dịch với kết quả. Lần chạy `FAILED` không để lại sự kiện |
| `ai.series` | Mọi đồng hồ (lưu lượng, áp lực) và DMA có nhiều đồng hồ (lưu lượng ròng). Khung 15 phút, giờ (`1h`), ngày (`1d`) và đêm (`night`). Đọc phải lọc theo `grain` |
| Ba đường trên biểu đồ | `value`; `normal`, `lower`, `upper` (học từ dữ liệu); `fixed_lower`, `fixed_upper` (ngưỡng cố định, chỉ để so) |
| `ai.normal_profile` | Dải của ngày theo từng khung 15 phút, loại ngày, giai đoạn trong ngày |
| `ai.period_summary` | Mỗi khung giờ của mỗi ngày một dòng: bình thường, khoảng bình thường, thực tế, đánh giá. Lưu lượng và áp lực, chỉ để hiển thị (`detection/period_summary.py`) |
| `ai.method` | Phương pháp và mọi tham số (`method_spec.py`) |
| `ai.dma_status` | `OK` hoặc `INSUFFICIENT` kèm lý do |
| Sự kiện (`ai.event_version`) | Luật chốt từ bước 3.1–3.4, bản đang chạy `hn-2026.12.24-rules8` (từ 24/12). Xem mục 2b |
| BE giả | Nhận tin "đã chạy xong", đọc `ai.*` theo `seq`, ghi việc BE thật sẽ làm |

## 2. Dải bình thường (bước 2.2)

- **Lưu lượng và áp lực 15 phút:** đường 2b (trung vị khung k±1, cùng loại ngày nếu có ít nhất 2 ngày như vậy, 28 ngày sạch gần nhất, cần ít nhất 7 ngày). Độ dao động từ sai số quá khứ của 2b, riêng từng giai đoạn trong ngày, tối thiểu 3%. Lưu lượng z = 3,2; áp lực z = 2,1.
- **Độ rộng của dải chuyển dần** trong ± 1 giờ quanh lúc đổi giai đoạn, không nhảy bậc. BD75 dùng mốc giai đoạn riêng của nó. Chuỗi chưa bao giờ âm thì mức dưới không hiện dưới 0.
- **BD75 (81087, 34-DMA1)** cấp nước theo lịch: dùng đúng khung giờ, mọi ngày. Áp lực BD75 chỉ hiển thị, không dùng để báo.
- **Đêm:** trung vị số đo 01:00–04:45. Hợp lệ khi có ít nhất 14 trên 16 khung và không có khung nào bị loại (nhật ký vận hành, lỗi số). Mức bình thường: trung vị tối đa 28 đêm hợp lệ trước đó (ít nhất 7), z = 3.
- **Ngày học được** khi có ít nhất 48 khung và ít nhất 90% số khung không bị loại. Nhờ vậy những ngày số thưa trước 26/11 không được học.
- **Ngưỡng cố định của lưu lượng:** riêng cho từng DMA và đồng hồ, cả khung giờ lẫn mức. Mức = phân vị 1% và 99% của từng khung, mức dưới hạ thêm 10%. Chi tiết: [nguong-rieng-tung-dma.md](../phan-tich/nguong-rieng-tung-dma.md). **Của áp lực:** khung giờ chung, trung vị ± 2 × độ phân tán. Cả hai lấy từ 28 ngày trước ngày 1 của tháng, giữ cả tháng. Chỉ để so; chấm đỏ (`is_anomaly`) chỉ theo dải học được.
- **Giai đoạn trong ngày** (`ai.normal_profile.period`): Kim Nỗ 01–05 NIGHT, 05–09 MORNING_PEAK, 09–17 DAY, 17–22 EVENING_PEAK, 22–01 LATE. BD75 theo lịch cấp: 22:15–06:15 NIGHT, 06:15–10:15 MORNING_PEAK, 10:15–16:15 DAY, 16:15–22:15 EVENING_PEAK.
- **Tổng hợp theo khung giờ** (`ai.period_summary`): mức bình thường là trung bình đường 15 phút của khung. Khoảng = ± 3 (áp lực 2,1) × độ dao động của trung bình khung (tính từ các ngày đã học, bỏ từng ngày ra để đoán nó), tối thiểu 3%. Thiếu hơn 25% số đo thì không đánh giá.
- **Tính lại trọn ngày:** mỗi lần chạy xét lại từ 00:00 của ngày cách 3 ngày trước, nên một ngày luôn chỉ có một mức.

## 2b. Luật sự kiện

| Luật | Khi nào | Kết quả |
|---|---|---|
| NIGHT_MW | 7 đêm gần nhất cao hơn 28 đêm trước đó (Mann–Whitney, α 0,01) và cao hơn ít nhất 3% | `LEAK` |
| DAY15_K4M4 | 4 khung 15 phút liền cao hơn 2,5 độ dao động. Khi mới có dưới 3 ngày cùng loại (cuối tuần đầu của vùng mới), phải cao hơn cả đường của mọi ngày | `LEAK` |
| URGENT_PRESSURE | DAY15_K4M4, kèm áp lực đồng hồ vào thấp ở ít nhất 2 trên 4 khung, không phải cả vùng cùng thấp | `urgent = true` |
| SUPPLY_PRESSURE | Áp lực cả vùng tụt dưới nửa mức thường | `EXPLAINED` |
| OPLOG_EXPLAINED | Trùng nhật ký vận hành | `EXPLAINED` |
| DATA_RULE | GAP, STUCK, ZERO, SPIKE, NEGATIVE, P_ALONE | `DATA_ERROR` |

Hai chỗ khác bản phân tích:

- **SPIKE** chỉ tính khi khung sau đã về gần mức cũ. Bản ở bước 3.3 coi khung đầu của một vụ vỡ thật là số nhảy.
- **NIGHT_MW** thêm mức tăng tối thiểu 3%. Không có mức này, chuỗi rất đều sẽ mở sự kiện vì một thay đổi rất nhỏ. Mô phỏng trên 6 DMA: tỷ lệ bắt được và báo nhầm gần như không đổi.

Mức đêm cũ và mức tăng lúc mở sự kiện được giữ cố định trong `ai.event_state` (bảng nội bộ, app không đọc).

### Truy vấn mẫu cho app

Biểu đồ 15 phút của một đồng hồ (DMA có một đồng hồ dùng đồng hồ vào của nó):

```sql
SELECT ts, value, normal, lower, upper, fixed_lower, fixed_upper, is_anomaly, event_code, enough_data
FROM ai.series
WHERE company_id = $1 AND meter_code = '81087' AND quantity = 'flow' AND grain = '15m'
  AND ts >= $2 AND ts < $3
ORDER BY ts;
```

DMA có nhiều đồng hồ: thay `meter_code = …` bằng `dma_id = …`. Biểu đồ đêm: đổi thành `grain = 'night'`.

Dải theo khung giờ đang dùng:

```sql
SELECT slot_start, period, day_type, normal, lower, upper, n_samples, learned_from, learned_to
FROM ai.normal_profile
WHERE company_id = $1 AND meter_code = '81087' AND quantity = 'flow' AND valid_to IS NULL
ORDER BY slot_start;
```

## 3. Chạy

```bash
cd leakdetect-ai
PYTHONPATH=src python3 -m leakdetect_ai.ingest.load_dev_readings   # nạp số đo, received_at = khung + 20 phút
PYTHONPATH=src python3 -m leakdetect_ai.admin dev-stub-extras       # nhật ký vận hành mẫu + bảng BE giả
PYTHONPATH=src python3 -m leakdetect_ai.runs.replay --reset              # 26/11 00:00 → 16/12 23:45
PYTHONPATH=src python3 -m leakdetect_ai.dev.band_crosscheck             # so với file bước 2.2
PYTHONPATH=src python3 -m leakdetect_ai.dev.fake_be summary             # BE giả đã đọc gì
```

**Dịch vụ AI trên máy chung** chạy bằng docker (`leakdetect_ai_service`, `10.0.0.73:8090`), tự bật lại khi khởi động máy:

```bash
docker compose up -d --no-deps --build ai    # chạy lại lệnh này sau khi sửa code hoặc .env; không đụng tới DB
docker logs -f leakdetect_ai_service
```

Đổi `METHOD_VERSION` hoặc `AI_APP_SCHEMA` cũng phải chạy lại lệnh trên. Trước khi `replay --reset` thì dừng dịch vụ (`docker compose stop ai`), xong bật lại.

Chạy thật khi eKMap có số lại (dừng dịch vụ docker trước nếu chạy `service_api` bằng tay, vì trùng cổng):

```bash
PYTHONPATH=src python3 -m leakdetect_ai.service.service_api &     # cổng 8090
PYTHONPATH=src python3 -m leakdetect_ai.dev.live_feed         # lấy eKMap 5 phút/lần, ghi số, báo AI
```

`live_feed` chỉ thay việc nền của BE khi chưa có app. Có app thì BE tự lấy số và gọi `notify`.

**Biến môi trường mới** (`.env`): `AI_API_KEY` (khoá BE gửi khi gọi AI), `BE_RUN_FINISHED_URL`, `BE_API_KEY` (cổng và khoá của BE). Để trống `BE_RUN_FINISHED_URL` thì dùng BE giả.

Lệnh docker lấy biến môi trường của phiên lệnh trước rồi mới tới `.env`. Nếu phiên đã nạp `.env` cũ thì mở phiên mới trước khi chạy, và xem lại bằng `docker exec leakdetect_ai_service printenv AI_APP_SCHEMA`.

**Nơi đặt cơ sở dữ liệu:** biến `AI_PG_DIR` trong `.env`. Máy này dùng `/var/lib/leakdetect_ai_pg` (SSD). **Đừng xoá dòng này:** để trống thì Docker dùng volume cũ `leakdetect-ai_pgdata`, dữ liệu dừng ở 10:53 ngày 25/12. Kiểm: `docker inspect leakdetect_ai_db --format '{{range .Mounts}}{{.Source}} {{end}}'`.

**Kiểm hai bên còn khớp không**, chạy sau mỗi lần app hoặc AI đổi gì đó: `python -m leakdetect_ai.runs.contract_check`. Chỉ đọc; có dòng `LỖI` thì mã thoát là 1.

**Thêm một nơi (công ty) mới hoặc một DMA mới.** Phương pháp và tham số dùng chung, không sửa theo từng nơi:
1. Đưa số đo và sơ đồ DMA về đúng các bản xem của app: khung 15 phút, m³/h, mét nước, thiếu thì để trống.
2. Nếu có đồng hồ cấp nước theo lịch, hoặc áp lực chỉ để hiển thị, khai báo trong `config/sites.yaml`. Không có thì không cần khai báo.
3. Chạy `python -m leakdetect_ai.runs.dma_quality <company_id>`. Chỉ đọc. Lệnh kiểm từng DMA: đủ số ít nhất 85% số đêm, giờ âm không quá 1%, mức đêm không thay đổi quá 60%. Kết quả để người cài đặt xem, không chặn sự kiện khi chạy thật.

Đổi khai báo của nơi đang chạy thì phải tăng `METHOD_VERSION`; nếu không, bản đã lưu trong `ai.method` vẫn được dùng và log có cảnh báo.

**Ngày sửa chữa** (nhật ký vận hành loại `repair`, hoặc `repaired_at` của cảnh báo) và 1 ngày sau không được dùng để học mức bình thường, kể cả khi AI không có sự kiện nào.

**Đổi phương pháp rồi đưa kết quả mới lên DB chính.** Không chạy lại thẳng trên DB chính, và chỉ chạy lại từ ngày kết quả thật sự đổi:
1. Tạo bản sao DB. Đưa schema `ai` của bản sao về trạng thái ngay trước ngày đó.
2. Trên bản sao: `replay --from … --to …` (khoảng 0,7 giây một mốc). Chỉ đổi ngưỡng cố định hoặc dòng theo giờ, theo ngày thì không cần chạy lại, dùng `python -m leakdetect_ai.runs.refresh_lines` (vài giây).
3. `admin maintenance on`, sao lưu schema `ai` của DB chính, chạy các file mới trong `db/migrations/` bằng tài khoản chủ DB.
4. `python -m leakdetect_ai.runs.publish_stage --stage <bản sao> --live leakdetect --from "<ngày>"` để kiểm, thêm `--yes` để ghi. Ghi trong một giao dịch, dưới 1 giây; các lần chạy trước ngày đó giữ nguyên số, phần mới lấy `seq` tiếp theo. Lệnh từ chối nếu số đo, sơ đồ hoặc phần kết quả cũ của hai DB khác nhau.
5. Dựng lại dịch vụ `ai` bằng code mới, `maintenance off`, chạy `contract_check`.

**Lùi mốc để app tự gọi lại từng khung:** như trên, nhưng bản sao dừng ngay trước `<ngày>` (bỏ bước 2) và thêm `--rewind` ở bước 4. `seq` vẫn đi tiếp.

**Xoá kết quả để chạy lại:** `python -m leakdetect_ai.admin reset-ai-dev --yes`. Lệnh này xoá mọi dòng của schema `ai`, chỉ chạy khi `AI_APP_SCHEMA=app_dev`.

## 4. "Lúc đó biết gì"

- Mỗi mốc T được báo với giờ gửi T + 20 phút. Lần chạy chỉ thấy số đo có `received_at` không muộn hơn giờ đó.
- File eKMap không có giờ nhận. Lệnh nạp ghi `received_at` = đầu khung + 20 phút, như BE lấy số 5 phút một lần. Thêm `--received pulled` để dùng giờ tải thật.
- Nhật ký vận hành mẫu (`db/dev_stub/seed_hanoi_op_logs.sql`) có giờ ghi đoán: đổi sơ đồ 01/12 ghi từ chiều hôm trước; mất áp ghi sau 30 phút.

## 5. Kiểm thử

`PYTHONPATH=src:tests python3 -m pytest -q tests` chạy trên DB tạm `leakdetect_test`, không đụng dữ liệu thật.

**Nên dùng cách này**, cả 72 test hết khoảng 1 phút 40 giây (25/12):

```bash
PYTHON=/home/chinh303/anaconda3/bin/python3 tests/run_in_ram.sh
```

Script dựng một Postgres tạm trong RAM rồi tự xoá, không đụng cơ sở dữ liệu đang chạy. Đừng chạy `pytest` thẳng vào cơ sở dữ liệu chung vì sẽ làm chậm dịch vụ.

## 6. Kết quả chạy lại 26/11 – 16/12 trên `app_dev` (21/12: dải và chấm đỏ)

- Chạy 2.016 lần, mỗi 15 phút một lần, không lần nào `FAILED`. Mỗi lần mất trung bình 0,54 giây, lâu nhất 0,82 giây.
- Ở mọi khung mà cả hai bên cùng có dải, `normal`, `lower`, `upper`, ngưỡng cố định và chấm đỏ trong `ai.series` trùng với `reports/buoc2-2/dai_15p_*.csv`. Đã so 11 chuỗi, gồm 34-DMA1 và Ô 44. Giá trị đêm cũng trùng.
- Dải 34-DMA1 có từ 03/12, Ô 44 có từ 04/12, vì cần 7 ngày đủ số. DMA 44.3 và 44.4 có dải từ 09/12, vì chỉ học lại từ 02/12, sau khi đổi sơ đồ.
- Những điểm cần quyết định: xem [review-san-pham.md](review-san-pham.md).
