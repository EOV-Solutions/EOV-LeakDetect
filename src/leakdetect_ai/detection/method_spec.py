"""The method in force: every model choice, threshold and rule name lives here and is stored in ai.method.

Changing a value = new METHOD_VERSION; the pipeline and the contract do not change. Values are NOT final:
they are the research picks of 21/12/2026 (docs/phan-tich/buoc-2-1 … buoc-3-4).
PARAMS is the same for every site; facts about one network (config/sites.yaml) are merged in by for_site().
"""
import json
import logging

from leakdetect_ai.settings import config, env

log = logging.getLogger("leakdetect_ai.method")
METHOD_VERSION = "hn-2026.12.24-rules8"

PARAMS: dict = {
    "learning": {
        "window_days": 28,             # learn from the 28 days / ≤28 valid nights before the day
        "min_days": 7,                 # fewer clean days → no band (enough_data = false)
        "day_min_frames": 48,          # a day needs ≥ 48 usable frames (sparse pre-26/11 days have ~48 of 96 → out)
        "day_min_coverage": 0.9,       # … and ≥ 90 % of its non-excluded frames present
        "repair_days_after": 1,        # days with a repair, and this many after, are not learned
        "meter_flow": "fwd_minus_rev",  # meter flow = flow_m3h − coalesce(flow_rev_m3h, 0)
    },
    "night": {"start_hour": 1, "end_hour": 5, "value": "median", "min_frames": 14},
    "normal_15m": {
        "model": "2b_res",             # normal: median of slots k±1 of same-type days; σ: leave-one-day-out errors
        "slot_halfwidth": 1,
        "same_day_type_min": 2,        # fewer same-type days in window → all days. 2: any 7 clean days in a row hold a
                                       # whole weekend, so a new DMA never judges a Saturday by its weekdays
        "same_day_type_sure": 3,       # with fewer, the leak rule also needs the flow above the all-days line
        "exact_slot_meters": [],       # sites.yaml: supply-scheduled meters, exact slot, all days
        "floor_frac": 0.03,
        # σ is pooled per period of the day (profile_periods of the meter), then ramps from one period to the next over
        # ± this many frames: water use changes gradually, a step would judge 04:45 and 05:00 very differently
        "sigma_ramp_frames": 4,
        "never_negative_frac": 0.03,   # nor below −3 % of its high flow (99th percentile)
        "never_negative_from": -0.05,  # a flow that never went below this gets no band limit below 0; pressure never does
        "z": {"flow": 3.2, "pressure": 2.1},
        "flow_source": "2b_res",       # or a model of ai.model_forecast; days without a usable forecast fall back to 2b
        # sigma_scale: the model's own q10–q90 band, scaled so DAY15_K4M4 alerts as often as with 2b (Huế, 76 meters)
        "model_line": {"max_age_days": 2, "sigma_scale": 0.84},
    },
    "normal_night": {"model": "2a_mad", "floor_frac": 0.03, "z": 3.0},
    # comparison line only (fixed_lower/upper), never used for is_anomaly: one step per period of the day, learned from the
    # 28 days before the 1st of the month, kept all month.
    # flow: each series' own periods and own 1st–99th percentile, the lower limit let out by 10 % of that range.
    # pressure: profile_periods, median ± z·σ (percentiles were crossed more often). docs/phan-tich/nguong-rieng-tung-dma.md
    "fixed_threshold": {
        "flow": {"percentiles": [1, 99], "lower_margin": 0.10, "floor_frac": 0.03,
                 "own_periods": {"count": 5, "min_slots": 6}},      # besides the night hours; supply-scheduled meters keep theirs
        "pressure": {"z": 2.0, "floor_frac": 0.03},
    },
    # periods of the day: σ of the band, the fixed threshold of pressure, ai.normal_profile, ai.period_summary; "default", plus the meters with a supply schedule (sites.yaml)
    "profile_periods": {
        "default": [["01:00", "05:00", "NIGHT"], ["05:00", "09:00", "MORNING_PEAK"], ["09:00", "17:00", "DAY"],
                    ["17:00", "22:00", "EVENING_PEAK"], ["22:00", "01:00", "LATE"]],
    },
    # the app's wording: day 05–17 and night 17–05, each with one peak inside
    "period_names": {
        "default": {"NIGHT": "Ban đêm", "MORNING_PEAK": "Cao điểm ngày", "DAY": "Ban ngày", "EVENING_PEAK": "Cao điểm đêm",
                    "LATE": "Ban đêm"},
    },
    # ai.period_summary, display only: band of the period mean = normal ± z·σ; below min_coverage of the frames → no verdict
    "period_summary": {"z": {"flow": 3.0, "pressure": 2.1}, "floor_frac": 0.03, "min_coverage": 0.75},
    "pressure_display_only": [],       # sites.yaml: pressure shown with its band, never used for events/urgent/faults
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
                   "spike_c": 8.0, "spike_frac": 0.5, "spike_min_m3h": 0.5,
                   "zero_frac": 0.02, "zero_min_m3h": 0.5, "negative_tolerance": -0.05,
                   "pressure_low_frac": 0.5, "pressure_min_m": 5.0,
                   "supply_tail_frames": 16},   # 4 h: refill after the 02–03/12 loss (the only case seen so far)
    "run": {"recheck_days": 3, "eval_nights": 12, "detect_budget_s": 300},
}

MODEL_LINES = {"chronos2": "Chronos-2"}


def for_site(params: dict, company_id: str) -> dict:
    """params with the site's own facts (config/sites.yaml)."""
    meters = (config("sites").get(str(company_id)) or {}).get("meters", {})
    unknown = {k for m in meters.values() for k in m} - {"supply_schedule", "pressure_display_only"}
    if unknown:
        raise ValueError(f"config/sites.yaml: unknown {', '.join(sorted(unknown))}")
    schedule = {m: x["supply_schedule"] for m, x in meters.items() if x.get("supply_schedule")}
    return dict(params,
                normal_15m=dict(params["normal_15m"], exact_slot_meters=list(schedule)),
                profile_periods={**params["profile_periods"], **schedule},
                pressure_display_only=[m for m, x in meters.items() if x.get("pressure_display_only")])


def with_flow_source(source: str) -> tuple[str, dict, str]:
    """(method_version, params, description) with the 15-min flow line taken from `source` (AI_NORMAL_15M in .env)."""
    if source == "2b_res":
        return METHOD_VERSION, PARAMS, DESCRIPTION
    if source not in MODEL_LINES:
        raise ValueError(f"AI_NORMAL_15M={source}: expected 2b_res or {', '.join(MODEL_LINES)}")
    p = dict(PARAMS, normal_15m=dict(PARAMS["normal_15m"], flow_source=source))
    return (f"{METHOD_VERSION}-{source}", p, f"Đường bình thường lưu lượng 15 phút do mô hình {MODEL_LINES[source]} dự báo mỗi "
            f"ngày; ngày không có dự báo thì dùng 2b_res. " + DESCRIPTION)


RULES = [
    {"code": "NIGHT_MW", "name_vi": "Lưu lượng ban đêm tăng kéo dài",
     "description_vi": "Lưu lượng ban đêm của 7 đêm gần nhất cao hơn rõ rệt so với các đêm trước đó."},
    {"code": "DAY15_K4M4", "name_vi": "Lưu lượng cao liên tục 1 giờ",
     "description_vi": "Lưu lượng cao hơn hẳn mức bình thường của giờ đó, liên tục trong 1 giờ."},
    {"code": "URGENT_PRESSURE", "name_vi": "Áp lực giảm cùng lúc",
     "description_vi": "Lưu lượng cao liên tục 1 giờ, đồng thời áp lực tại đồng hồ vào giảm."},
    {"code": "SUPPLY_PRESSURE", "name_vi": "Áp lực giảm do nguồn cấp",
     "description_vi": "Áp lực giảm mạnh ở nhiều đồng hồ tổng cùng lúc, tính cả thời gian nước đầy lại sau đó."},
    {"code": "OPLOG_EXPLAINED", "name_vi": "Trùng thao tác vận hành",
     "description_vi": "Lưu lượng bất thường trong giờ có thao tác ghi ở nhật ký vận hành."},
    {"code": "DATA_RULE", "name_vi": "Lỗi số đo",
     "description_vi": "Đồng hồ mất tín hiệu từ 1 giờ, số không đổi, về 0 bất thường, tăng vọt nhất thời, số âm, "
                       "hoặc cảm biến áp lực lỗi."},
]

DESCRIPTION = ("Dải bình thường 2b_res (15 phút, z lưu lượng 3,2, áp lực 2,1) và 2a (đêm, z 3) theo bước 2.2; ngưỡng cố "
               "định chỉ để so (lưu lượng: khung giờ riêng, khoảng 1–99% số đo của từng chuỗi; áp lực: ±2·σ). Luật sự kiện theo bước 3.1–3.4: NIGHT_MW, DAY15_K4M4, URGENT_PRESSURE, DATA_RULE.")


def ensure_current(con, company_id: str) -> tuple[str, dict]:
    """Register METHOD_VERSION for the company (idempotent) and make it current."""
    version, params, description = with_flow_source(env("AI_NORMAL_15M", "") or "2b_res")
    params = for_site(params, company_id)
    row = con.execute("SELECT method_version, params FROM ai.method WHERE company_id = %s AND is_current",
                      (company_id,)).fetchone()
    if row and row[0] == version:
        if row[1] != params:
            log.warning("%s: parameters differ from the stored %s, which stays in force; raise METHOD_VERSION", company_id, version)
        return row[0], row[1]
    con.execute("UPDATE ai.method SET is_current = false WHERE company_id = %s AND is_current", (company_id,))
    con.execute("INSERT INTO ai.method (company_id, method_version, is_current, description, params, rules)"
                " VALUES (%s, %s, true, %s, %s, %s) ON CONFLICT (company_id, method_version)"
                " DO UPDATE SET is_current = true",
                (company_id, version, description, json.dumps(params), json.dumps(RULES, ensure_ascii=False)))
    return version, params
