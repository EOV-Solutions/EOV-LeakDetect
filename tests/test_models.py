"""Pure functions: band models, night value, rules, data faults."""
import numpy as np
import pandas as pd

from leakdetect_ai.detection.data_quality import common_mode, flow_faults, pressure_faults, pressure_low, supply_losses
from leakdetect_ai.detection.event_rules import day15_triggers, mw_p, night_opening, night_trend
from leakdetect_ai.detection.method_spec import PARAMS, for_site
from leakdetect_ai.settings import config
from leakdetect_ai.detection.normal_band import band_2b_res, fixed_level, fixed_range, night_2a_mad, own_periods, slot_labels
from leakdetect_ai.detection.series_engine import LearnCtx, SeriesDef, SeriesKey, compute, fixed_by_period

HANOI = for_site(PARAMS, config("sources")["company_id"])
P15 = dict(PARAMS["normal_15m"], periods=PARAMS["profile_periods"]["default"])


def test_2b_normal_is_median_of_neighbour_slots_same_day_type():
    days = pd.date_range("2026-03-02", periods=14)            # Mon..Sun ×2
    mat = np.tile(np.arange(96, dtype=float), (14, 1)) + np.where(days.dayofweek >= 5, 100, 0)[:, None]
    normal, sigma, day_type = band_2b_res(mat, days, pd.Timestamp("2026-03-16"), P15, exact=False)
    assert day_type == "WEEKDAY"
    assert normal[10] == 10                                   # median of slots 9, 10, 11 of the 10 weekdays
    assert normal[0] == 1                                     # wraps: slots 95, 0, 1 → median 1
    assert np.all(sigma >= 0.03 * np.abs(normal) - 1e-9)      # floor 3 %
    n_exact, _, dt = band_2b_res(mat, days, pd.Timestamp("2026-03-16"), P15, exact=True)
    assert n_exact[0] == 0 and dt == "ALL"                    # exact slot: no neighbours, no wrap, all days


def test_band_width_changes_gradually_between_periods():
    days = pd.date_range("2026-03-02", periods=14)
    noise = np.where((np.arange(96) >= 4) & (np.arange(96) < 20), 0.5, 4.0)          # quiet night, busy day
    mat = 20 + np.random.default_rng(0).normal(0, 1, (14, 96)) * noise
    _, sigma, _ = band_2b_res(mat, days, pd.Timestamp("2026-03-16"), P15, exact=False)
    _, step, _ = band_2b_res(mat, days, pd.Timestamp("2026-03-16"), dict(P15, sigma_ramp_frames=0), exact=False)
    assert step[20] > 4 * step[19] and (sigma[16:25] / sigma[15:24]).max() < 2        # 05:00 no longer a cliff
    assert abs(sigma[12] - step[12]) < 1e-9                                           # middle of the night unchanged


def test_no_limit_below_zero_unless_the_flow_really_reverses():
    idx = pd.date_range("2026-03-01", periods=96 * 12, freq="15min")
    v = pd.Series(np.abs(np.random.default_rng(0).normal(0, 3, len(idx))), index=idx)
    sd = SeriesDef(SeriesKey("M", None, "flow"), pd.Timestamp("2026-01-01"), [("M", 1)])

    def lows(x):
        r = compute(sd, x, LearnCtx(), PARAMS, idx[-96], idx[-1], 12)
        return min(r.frames["lower"].min(), r.frames["fixed_lower"].min(), min(q["lower"].min() for q in r.profiles.values()))
    assert lows(v) == 0 and lows(v - 2) < 0
    sd = SeriesDef(SeriesKey("M", None, "pressure"), pd.Timestamp("2026-01-01"), [("M", 1)])
    assert lows(v - 2) == 0                                    # a bad sensor reading below 0 does not matter for pressure


def test_night_model():
    n, s = night_2a_mad(np.array([5.0, 5.1, 4.9, 5.0, 5.2, 4.8, 5.0]), PARAMS["normal_night"])
    assert n == 5.0 and s >= 0.15


def test_night_value_is_median_of_01_05():
    idx = pd.date_range("2026-03-01", periods=96 * 12, freq="15min")
    v = pd.Series(10.0, index=idx)
    v[(idx.hour >= 1) & (idx.hour < 5)] = 5.0
    v[(idx.hour == 1) & (idx.minute == 0)] = 50.0             # one spike: the median ignores it
    sd = SeriesDef(SeriesKey("M", None, "flow"), pd.Timestamp("2026-01-01"), [("M", 1)])
    r = compute(sd, v, LearnCtx(), PARAMS, idx[-96], idx[-1], 12)
    assert (r.nights["value"] == 5.0).all()
    assert r.nights["normal"].notna().sum() == 12 - 7         # 7 valid nights needed before a normal


def nights(values, start="2026-03-01"):
    return pd.Series(np.asarray(values, float), index=pd.date_range(start, periods=len(values)))


def test_night_rule_opens_on_a_step_and_freezes_the_old_level():
    rng = np.random.default_rng(0)
    x = nights(np.r_[8 + rng.normal(0, 0.2, 28), 10 + rng.normal(0, 0.2, 7)])
    p = PARAMS["night_rule"]
    fired = [D for D in x.index if night_opening(x, D, p)]
    assert fired and x.index[28] < fired[0] <= x.index[33]
    o = night_opening(x, fired[0], p)
    assert o.start == x.index[28] and abs(o.B - 8) < 0.2 and abs(o.E - 2) < 0.4
    assert night_opening(x[:28], x.index[27], p) is None                  # no change, no event
    assert night_opening(x[:13], x.index[12], p) is None                  # 7 + 7 nights needed


def test_night_rule_same_p_as_analysis():
    from pathlib import Path
    import sys
    sys.path.insert(0, str(Path(__file__).parents[1] / "analysis"))
    from buoc3_1_luat_dem import statistics
    x = np.random.default_rng(3).normal(8, 1, 60)
    ref = statistics(x)["mw_p"]
    got = [mw_p(x[i - 6:i + 1], x[max(0, i - 34):i - 6]) for i in range(40, 60)]
    assert np.allclose(got, ref[40:60])


def test_day15_rule_needs_4_frames_in_a_row():
    idx = pd.date_range("2026-03-01", periods=20, freq="15min")
    hit = np.zeros(20, bool)
    hit[[2, 3, 4, 8, 9, 10, 11, 12]] = True
    f = pd.DataFrame({"hit": hit, "evaluable": True}, index=idx)
    t = day15_triggers(f, None, 4)
    assert [(x.first_ts, x.fired_ts, x.last_ts) for x in t] == [(idx[8], idx[11], idx[12])]
    f.loc[idx[10], "evaluable"] = False                        # inside an op log or a fault: breaks the run
    assert day15_triggers(f, None, 4) == []


def meter(days=12, seed=0):
    idx = pd.date_range("2026-03-01", periods=96 * days, freq="15min")
    base = 10 - 5 * np.cos(2 * np.pi * (idx.hour + idx.minute / 60 - 2) / 24)
    return pd.Series(base + np.random.default_rng(seed).normal(0, 0.15, len(idx)), index=idx)


def faults(v, one_way=True, explained=None):
    return flow_faults("M", v, one_way, PARAMS["data_rules"], v.index[-1],
                       np.zeros(len(v), bool) if explained is None else explained)


def test_flow_faults():
    v = meter()
    assert faults(v) == []
    at = 96 * 8 + 40
    w = v.copy()
    w.iloc[at:at + 4] = np.nan                                 # 1 h missing
    w.iloc[at + 20:at + 28] = w.iloc[at + 20]                  # stuck 2 h
    w.iloc[at + 40:at + 44] = 0.0                              # zero 1 h
    w.iloc[at + 60] *= 3                                       # one-frame spike
    w.iloc[at + 80] = -1.0
    got = {(f.kind, v.index.get_loc(f.start) - at) for f in faults(w)}
    assert got == {("GAP", 0), ("STUCK", 20), ("ZERO", 40), ("SPIKE", 60), ("NEGATIVE", 80)}
    ex = np.ones(len(v), bool)
    assert {f.kind for f in faults(w, explained=ex)} == {"GAP"}    # an operation explains the rest


def test_first_frame_of_a_burst_is_not_a_spike():
    v = meter()
    v.iloc[96 * 9 + 40:96 * 9 + 48] += 12
    assert faults(v) == []


def test_a_net_flow_with_tiny_negatives_has_no_limit_below_zero():
    v = meter(30) - 4.9                                         # low at night, near 0
    v = v.clip(lower=0.0)
    lows = []
    for dip in (-0.2, -3.0):                                    # meter error; water really flowing back
        w = v.copy()
        w.iloc[96 * 20 + 8] = dip
        sd = SeriesDef(SeriesKey(None, "D", "flow"), w.index[0], [("A", 1), ("B", -1)], False)
        lows.append(compute(sd, w, LearnCtx(), PARAMS, w.index[96 * 24], w.index[-1], 3).frames["lower"].min())
    assert lows[0] == 0.0 > lows[1]


def test_small_steps_of_a_nearly_closed_meter_are_not_spikes():
    v = meter() * 0 + 0.08                                      # one pulse per frame = 0.04 m³/h
    v += np.random.default_rng(1).integers(0, 2, len(v)) * 0.04
    v.iloc[96 * 9 + 40] = 0.2
    assert not [f for f in faults(v) if f.kind == "SPIKE"]


def test_a_stuck_day_does_not_raise_the_stuck_limit():
    v = meter(14)
    for d in (8, 11):
        v.iloc[96 * d + 40:96 * d + 52] = v.iloc[96 * d + 40]
    assert [f.kind for f in faults(v)] == ["STUCK", "STUCK"]


def test_pressure_supply_loss_vs_one_bad_sensor():
    idx = meter().index
    P = {m: pd.Series(21 + np.random.default_rng(i).normal(0, 0.2, len(idx)), index=idx) for i, m in enumerate("AB")}
    at, dr = 96 * 9 + 40, PARAMS["data_rules"]
    for m in "AB":
        P[m].iloc[at:at + 6] -= 17
    P["A"].iloc[at + 60:at + 66] -= 18
    low, ok = pressure_low(P, dr)
    s = supply_losses(common_mode(low, ok), idx, idx[-1], dr)
    assert s == [(idx[at], idx[at + 6 + dr["supply_tail_frames"]], False)]
    explained = (idx >= s[0][0]) & (idx < s[0][1])
    calm = np.zeros(len(idx), bool)
    f = pressure_faults("A", P["A"], low, ok, calm, dr, idx[-1], explained)
    assert [(x.kind, x.start, x.quantity) for x in f] == [("P_ALONE", idx[at + 60], "pressure")]
    assert pressure_faults("A", P["A"], low, ok, ~calm, dr, idx[-1], explained) == []   # flow high too: a burst
    assert pressure_faults("B", P["B"], low, ok, calm, dr, idx[-1], explained) == []


def test_trend():
    p = PARAMS["lifecycle"]["trend"]
    assert night_trend(np.array([10, 10.5, 11, 11.6, 12, 12.4]), 0.3, 2, p) == "RISING"
    assert night_trend(np.array([10, 10.1, 9.9, 10, 10.1, 9.9]), 0.3, 2, p) == "STABLE"


def test_fixed_level_and_profile_labels():
    lvl, sig = fixed_level(np.array([[1.0, 2.0, 3.0], [4.0, 5.0, np.nan]]), 0.03)
    assert lvl == 3.0 and abs(sig - 1.4826 * 1.0) < 1e-9
    kim = slot_labels(PARAMS["profile_periods"]["default"])
    assert kim[4] == "NIGHT" and kim[20] == "MORNING_PEAK" and kim[0] == "LATE" and None not in kim
    bd = slot_labels(HANOI["profile_periods"]["81087"])
    assert bd[24] == "NIGHT" and bd[25] == "MORNING_PEAK" and bd[88] == "EVENING_PEAK" and bd[89] == "NIGHT" and None not in bd


def test_night_with_an_excluded_frame_is_not_valid():
    idx = pd.date_range("2026-03-01", periods=96 * 12, freq="15min")
    v = pd.Series(5.0, index=idx)
    last = idx[-96].normalize()
    ctx = LearnCtx(learn_excluded=[(last + pd.Timedelta("4h30min"), last + pd.Timedelta("4h45min"))],
                   eval_excluded=[(last + pd.Timedelta("4h30min"), last + pd.Timedelta("4h45min"))])
    sd = SeriesDef(SeriesKey("M", None, "flow"), pd.Timestamp("2026-01-01"), [("M", 1)])
    r = compute(sd, v, ctx, PARAMS, idx[-96], idx[-1], 12)
    assert r.nights.loc[last, "value"] == 5.0 and np.isnan(r.nights.loc[last, "eval_value"])
    f = r.frames
    assert (f["fixed_upper"] > f["fixed_lower"]).all() and f["fixed_upper"].notna().all()
    assert set(r.profiles) == {last} and r.profiles[last]["day_type"] in ("WEEKDAY", "WEEKEND")


def test_fixed_threshold_steps_by_period_and_holds_for_the_month():
    idx = pd.date_range("2026-03-02", "2026-05-20", freq="15min", inclusive="left")
    rng = np.random.default_rng(3)
    level = np.where((idx.hour >= 1) & (idx.hour < 5), 5.0, 20.0) + np.where(idx >= "2026-04-10", 4.0, 0.0)
    v = pd.Series(level + rng.normal(0, 0.3, len(idx)), index=idx)
    sd = SeriesDef(SeriesKey("M", None, "flow"), idx[0], [("M", 1)], False)
    periods = PARAMS["profile_periods"]["default"]
    days = pd.date_range("2026-03-05", "2026-05-19")
    out = fixed_by_period(v, sd, LearnCtx(), days, PARAMS, periods)
    D = pd.Timestamp
    assert D("2026-03-08") not in out and D("2026-03-09") in out                       # seven clean days first
    for month in ("2026-03", "2026-04", "2026-05"):
        lows = {tuple(out[d][0]) for d in days if d in out and f"{d:%Y-%m}" == month}
        assert len(lows) == 1, month                                                   # same steps all month
    lo, up = out[D("2026-04-20")]
    assert len(set(up)) <= 6 and up[8] < 7 < 17 < lo[40]                                # night step far below the day step
    assert out[D("2026-05-02")][1][40] > up[40] + 2                                     # new level enters on the 1st


def test_own_periods_follow_the_series():
    x = np.full(96, 20.0)
    x[4:20], x[20:26], x[26:50], x[70:88] = 5.0, 9.0, 30.0, 40.0
    p = own_periods(tuple(x), (4, 20), 5, 6)
    assert len(set(p)) == 6 and len(set(p[4:20])) == 1 and not set(p[4:20]) & set(np.delete(p, np.arange(4, 20)))
    assert {4, 20, 26, 50, 70, 88} == {k for k in range(96) if p[k] != p[k - 1]} | {4}
    y = x.copy()
    y[50:60] = 30.0                                                     # another series, other cuts
    p2 = own_periods(tuple(y), (4, 20), 5, 6)
    assert p2[59] != p2[60] and p2[49] == p2[50]


def test_fixed_range_is_the_usual_range():
    v = np.linspace(10, 20, 1001).reshape(1, -1)
    lo, up = fixed_range(v, [1, 99], 0.10, 0.03)
    assert abs(up - 19.9) < 0.01 and abs(lo - (10.1 - 0.98)) < 0.01
    assert fixed_range(np.full((2, 4), 5.0), [1, 99], 0.10, 0.03) == (4.85, 5.15)


def test_fixed_threshold_supply_scheduled_pressure_and_open_leak():
    idx = pd.date_range("2026-03-02", "2026-05-10", freq="15min", inclusive="left")
    rng = np.random.default_rng(4)
    h = idx.hour + idx.minute / 60
    base = 20 + 10 * np.sin((h - 9) / 24 * 2 * np.pi) + rng.normal(0, 0.3, len(idx))
    v = pd.Series(base + np.where(idx >= "2026-04-20", 6.0, 0.0), index=idx)
    periods, D = PARAMS["profile_periods"]["default"], pd.Timestamp("2026-05-05")
    shared = slot_labels(periods)
    steps = lambda sd, ctx=LearnCtx(): fixed_by_period(v, sd, ctx, [D], PARAMS, periods)[D]
    sd = lambda q, exact: SeriesDef(SeriesKey("M", None, q), idx[0], [("M", 1)], exact)
    for s in (sd("flow", True), sd("pressure", False)):                                  # shared periods kept
        assert all(len(set(steps(s)[1][shared == k])) == 1 for k in set(shared))
    leak = LearnCtx(freeze_at=pd.Timestamp("2026-04-20 02:00"))
    assert steps(sd("flow", False), leak)[1].max() < steps(sd("flow", False))[1].max() - 4   # leak days are not learned
