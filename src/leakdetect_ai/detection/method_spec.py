"""The method in force: every model choice, threshold and rule name lives here and is stored in ai.method.

Changing a value = new METHOD_VERSION; the pipeline and the contract do not change. Values are NOT final:
they are the research picks of 21/12/2026 (docs/phan-tich/buoc-2-1 … buoc-3-4).
"""
import json

METHOD_VERSION = "hn-2026.12.22-rules1"

PARAMS: dict = {
    "learning": {
        "window_days": 28,             # learn from the 28 days / ≤28 valid nights before the day
        "min_days": 7,                 # fewer clean days → no band (enough_data = false)
        "day_min_frames": 48,          # a day needs ≥ 48 usable frames (sparse pre-26/11 days have ~48 of 96 → out)
        "day_min_coverage": 0.9,       # … and ≥ 90 % of its non-excluded frames present
        "meter_flow": "fwd_minus_rev",  # meter flow = flow_m3h − coalesce(flow_rev_m3h, 0)
    },
    "night": {"start_hour": 1, "end_hour": 5, "value": "median", "min_frames": 14},
    "normal_15m": {
        "model": "2b_res",             # normal: median of slots k±1 of same-type days; σ: leave-one-day-out errors
        "slot_halfwidth": 1,
        "same_day_type_min": 3,        # < 3 same-type days in window → all days
        "exact_slot_meters": ["81087"],  # supply-scheduled (34-DMA1): exact slot, all days
        "floor_frac": 0.03,
        "periods": [[1, 5], [5, 9], [9, 17], [17, 22], [22, 1]],  # σ pooled per period of the day (all series, as bước 2.2)
        "z": {"flow": 3.2, "pressure": 2.1},
    },
    "normal_night": {"model": "2a_mad", "floor_frac": 0.03, "z": 3.0},
    # comparison line only (fixed_lower/upper), never used for is_anomaly: median of the window's values ± z·σ
    "fixed_threshold": {"z": 2.0, "floor_frac": 0.03},
    # period label of each slot in ai.normal_profile; meter series by meter_code, else "default"
    "profile_periods": {
        "default": [["01:00", "05:00", "NIGHT"], ["05:00", "09:00", "MORNING_PEAK"], ["09:00", "17:00", "DAY"],
                    ["17:00", "22:00", "EVENING_PEAK"], ["22:00", "01:00", "LATE"]],
        "81087": [["22:15", "06:15", "NIGHT"], ["06:15", "10:15", "MORNING_PEAK"], ["10:15", "16:15", "DAY"],
                  ["16:15", "22:15", "EVENING_PEAK"]],          # 34-DMA1 supply schedule steps
    },
    "pressure_display_only": ["81087"],   # BD75 pressure: series and band shown, never used for events/urgent/faults
    # bước 3.1: Mann–Whitney, last 7 valid nights higher than the 28 before them
    "night_rule": {"alpha": 0.01, "recent": 7, "before": 28, "before_min": 7, "onset_nights": 21, "floor_frac": 0.03,
                   "recent_max_span_days": 14,
                   "min_excess_frac": 0.03},   # a rank test also fires on a tiny shift of a very steady series
    # bước 3.2: 4 frames in a row above z·σ of the 15-min band; urgent = that + own inlet pressure low, not common mode
    "day15_rule": {"k": 4, "z": 2.5, "pressure_z": 2.0, "pressure_min_of_4": 2},
    # bước 3.4: B, E frozen at opening; "normal" = median of 3 nights ≤ B + close_frac·E
    "lifecycle": {
        "close_frac": 0.25, "resume_frac": 0.5, "median_nights": 3, "suggest_nights": 2, "end_after_nights": 6,
        "end_median_nights": 7, "day15_only_nights": 1, "day15_only_end_nights": 7, "quiet_frames": 8,
        "not_reduced_nights": 2,
        "trend": {"min_nights": 5, "alpha": 0.05, "min_change_frac": 0.25},
    },
    "events": {
        "group_hours": 48,
        "numbers_min_minutes": 60,     # numbers-only versions at most hourly
        "explained_min_frames": 2,     # EXPLAINED needs ≥ 2 anomalous frames inside the operation (1 is noise)
        "explained_tail_frames": 8,    # EXPLAINED ends once 2 h after the operation are back in band
        "abrupt_excess_frac": 0.3,     # ABRUPT_STEP (reason only): excess ≥ 30 % of normal after a quiet stretch
        "partial_data_frac": 0.05,     # > 5 % frames missing in the event → data_basis PARTIAL
        "recent_repair_days": 30,
        "late_after_minutes": 60,      # a reading received > 60 min after its frame is late data
        "ref_normal_days": 28,         # draw ref_normal this long after a NO_LEAK_FOUND close
    },
    # bước 3.3; stuck limit learned per meter = max(stuck_min_frames, longest run of its past 28 days + 2)
    "data_rules": {"history_min_days": 3, "history_day_coverage": 0.9, "stuck_min_frames": 4, "gap_frames": 4,
                   "spike_c": 8.0, "zero_frac": 0.02, "zero_min_m3h": 0.5, "negative_tolerance": -0.05,
                   "pressure_low_frac": 0.5, "pressure_min_m": 5.0,
                   "supply_tail_frames": 16},   # 4 h: refill after the 02–03/12 loss (the only case seen so far)
    "run": {"recheck_days": 3, "eval_nights": 12, "detect_budget_s": 300},
}

RULES = [
    {"code": "NIGHT_MW", "name_vi": "Lưu lượng đêm tăng",
     "description_vi": "Lưu lượng đêm (trung vị 01–05 h) của 7 đêm gần nhất cao hơn rõ rệt so với tối đa 28 đêm trước đó "
                       "(kiểm định Mann–Whitney)."},
    {"code": "DAY15_K4M4", "name_vi": "Lưu lượng cao liền 1 giờ",
     "description_vi": "Bốn khung 15 phút liền nhau đều cao hơn hẳn mức bình thường của khung giờ đó."},
    {"code": "URGENT_PRESSURE", "name_vi": "Áp lực giảm cùng lúc",
     "description_vi": "Lưu lượng cao liền 1 giờ kèm áp lực ở đồng hồ vào giảm, không phải tụt áp cả vùng."},
    {"code": "SUPPLY_PRESSURE", "name_vi": "Mất áp từ nguồn",
     "description_vi": "Áp lực của nhiều đồng hồ cùng mạng tụt dưới một nửa mức thường trong cùng lúc, kể cả thời gian "
                       "nước nạp lại sau đó."},
    {"code": "OPLOG_EXPLAINED", "name_vi": "Trùng nhật ký vận hành",
     "description_vi": "Bất thường nằm trong giờ một thao tác có ghi nhật ký vận hành."},
    {"code": "DATA_RULE", "name_vi": "Lỗi số đo",
     "description_vi": "Số đứng, về 0 bất thường, nhảy vọt một khung, số âm ở đồng hồ một chiều, thiếu số từ 1 giờ, "
                       "hoặc cảm biến áp lực lỗi."},
]

DESCRIPTION = ("Dải bình thường 2b_res (15 phút, z lưu lượng 3,2, áp lực 2,1) và 2a (đêm, z 3) theo bước 2.2; ngưỡng cố "
               "định chỉ để so (±2·σ). Luật sự kiện theo bước 3.1–3.4: NIGHT_MW, DAY15_K4M4, URGENT_PRESSURE, DATA_RULE.")


def ensure_current(con, company_id: str) -> tuple[str, dict]:
    """Register METHOD_VERSION for the company (idempotent) and make it current."""
    row = con.execute("SELECT method_version, params FROM ai.method WHERE company_id = %s AND is_current",
                      (company_id,)).fetchone()
    if row and row[0] == METHOD_VERSION:
        return row[0], row[1]
    con.execute("UPDATE ai.method SET is_current = false WHERE company_id = %s AND is_current", (company_id,))
    con.execute("INSERT INTO ai.method (company_id, method_version, is_current, description, params, rules)"
                " VALUES (%s, %s, true, %s, %s, %s) ON CONFLICT (company_id, method_version)"
                " DO UPDATE SET is_current = true",
                (company_id, METHOD_VERSION, DESCRIPTION, json.dumps(PARAMS), json.dumps(RULES, ensure_ascii=False)))
    return METHOD_VERSION, PARAMS
