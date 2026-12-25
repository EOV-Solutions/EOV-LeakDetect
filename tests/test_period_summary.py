"""ai.period_summary: verdict of each period of the day, and what the app relies on to pick its words."""
import numpy as np
import pandas as pd

from leakdetect_ai.detection.method_spec import PARAMS, for_site
from leakdetect_ai.settings import config
from leakdetect_ai.detection.normal_band import band_2b_res, slot_labels
from leakdetect_ai.detection.period_summary import segments, summarize
from leakdetect_ai.detection.series_engine import LearnCtx, SeriesDef, SeriesKey, compute

D = pd.Timestamp("2026-03-16")          # Monday
DAY = pd.Timedelta("1D")
HANOI = for_site(PARAMS, config("sources")["company_id"])
P15 = dict(PARAMS["normal_15m"], periods=PARAMS["profile_periods"]["default"])


def day(change=None, code="default", band=True, days=3, until=None):
    rng = np.random.default_rng(3)
    shape = 20 + 10 * np.sin(np.arange(96) / 96 * 2 * np.pi)
    past = pd.date_range(D - 14 * DAY, periods=14)
    mat = shape + rng.normal(0, 1, (14, 96))
    normal, sigma, _ = band_2b_res(mat, past, D, P15, False)
    idx = pd.date_range(D, periods=96 * days, freq="15min")
    f = pd.DataFrame({"value": np.tile(shape, days), "normal": np.tile(normal, days) if band else np.nan, "evaluable": True}, index=idx)
    if change:
        change(f)
    f["anomaly"] = (f["value"] - f["normal"]).abs() > 3.2 * np.tile(sigma, days)
    prof = {D + i * DAY: {"learned": (mat, past), "least": 0.0} for i in range(days)} if band else {}
    rows = summarize(f, prof, slot_labels(HANOI["profile_periods"][code]), PARAMS["period_names"]["default"],
                     until or idx[-1], PARAMS, False, lambda a, b: "Trùng thao tác vận hành")
    return {(r["period_start"].normalize(), r["period"]): r for r in rows}


def test_segments_run_over_midnight():
    assert segments(slot_labels(PARAMS["profile_periods"]["default"]))[-1] == ("LATE", 88, 12)
    assert ("NIGHT", 89, 32) in segments(slot_labels(HANOI["profile_periods"]["81087"]))


def test_verdicts():
    def leak(f):
        f.loc[f.index[4:20], "value"] += 3.0                     # night 01:00–05:00
    r = day(leak)
    n = r[(D, "NIGHT")]
    assert n["status"] == "HIGH" and n["period_name"] == "Ban đêm" and n["value"] > n["upper"] > n["normal"] > n["lower"]
    assert abs(n["deviation_pct"] - 100 * (n["value"] / n["normal"] - 1)) < 1e-9
    assert {x["status"] for k, x in r.items() if k != (D, "NIGHT")} == {"NORMAL"}
    late = r[(D, "LATE")]
    assert (late["period_start"], late["period_end"]) == (D + pd.Timedelta("22h"), D + pd.Timedelta("25h"))


def test_unfinished_period_has_no_row():
    r = day(until=D + pd.Timedelta("8h30min"))                   # last frame 08:30: the morning peak ends 09:00
    assert set(r) == {(D, "NIGHT")}
    assert (D, "MORNING_PEAK") in day(until=D + pd.Timedelta("8h45min"))


def test_insufficient_has_two_readable_cases():
    def gap(f):
        f.loc[f.index[4:9], "value"] = np.nan                    # 5 of 16 night frames missing
    n = day(gap)[(D, "NIGHT")]
    assert n["status"] == "INSUFFICIENT" and n["value"] is None and n["normal"] is not None
    n = day(band=False)[(D, "NIGHT")]
    assert n["status"] == "INSUFFICIENT" and n["value"] is not None and n["normal"] is None


def test_excluded_carries_its_reason():
    def op(f):
        f.loc[f.index[4:12], ["value", "evaluable"]] = [40.0, False]
    n = day(op)[(D, "NIGHT")]
    assert n["status"] == "EXCLUDED" and n["note"] == "Trùng thao tác vận hành" and n["value"] is not None


def test_first_weekend_is_not_judged_by_weekdays():
    past = pd.date_range("2026-03-05", periods=9)                # Thu … Fri: one weekend only
    mat = np.where((past.dayofweek >= 5)[:, None], 45.0, 30.0) + np.random.default_rng(1).normal(0, 1, (9, 96))
    normal, _, kind = band_2b_res(mat, past, pd.Timestamp("2026-03-14"), P15, False)
    assert kind == "WEEKEND" and abs(np.median(normal) - 45) < 1


def test_first_weekend_leak_needs_flow_above_weekend_and_weekday_lines():
    idx = pd.date_range("2026-03-05", periods=96 * 10, freq="15min")          # Thu … second Saturday 14/03
    we = idx.dayofweek >= 5
    base = np.where((idx.hour >= 9) & (idx.hour < 17), np.where(we, 45.0, 30.0), np.where(we, 20.0, 30.0))
    v = pd.Series(base + np.random.default_rng(2).normal(0, 1, len(idx)), index=idx)
    sat = pd.Timestamp("2026-03-14")

    def hits(at, level):
        x = v.copy()
        x[(idx >= sat + pd.Timedelta(at)) & (idx < sat + pd.Timedelta(at) + pd.Timedelta("1h"))] = level
        r = compute(SeriesDef(SeriesKey("X", None, "flow"), idx[0], [("X", 1)]), x, LearnCtx(), PARAMS, sat, idx[-1], 1).frames
        return int(r["hit"].sum())
    assert hits("11h", 46.0) == 0          # usual for a weekend noon, high for a weekday
    assert hits("22h", 30.0) == 0          # usual for a weekday evening, high for the only weekend seen
    assert hits("11h", 90.0) == 4 and hits("22h", 60.0) == 4          # above both: still caught
