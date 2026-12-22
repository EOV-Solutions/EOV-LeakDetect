"""Model line (stored forecasts) inside the 15-min band: which forecast a day uses, fallback, and one full run."""
import numpy as np
import pandas as pd
import pytest

from leakdetect_ai.db import connect
from leakdetect_ai.detection.method_spec import METHOD_VERSION, PARAMS, with_flow_source
from leakdetect_ai.detection.model_line import context, day_line
from leakdetect_ai.runs.run_pipeline import create_run, execute_run
from leakdetect_ai.vn_time import aware

T, D = pd.Timestamp, pd.Timedelta("1D")
P = PARAMS["normal_15m"]["model_line"]


def fc(level):
    """7 days; day k is at level + k, band ± 1.2815·1."""
    mid = np.repeat(level + np.arange(7.0), 96)
    return np.stack([mid - 1.2815, mid, mid + 1.2815]).astype(np.float32)


def test_day_uses_the_newest_forecast_before_the_end_of_learning():
    F = {T("2026-03-10"): fc(10), T("2026-03-12"): fc(100)}
    start = T("2026-02-10")
    n, s, c = day_line(F, T("2026-03-12"), T("2026-03-12"), start, P, 0.03)
    assert c == T("2026-03-12") and n[0] == 100 and s[0] == pytest.approx(max(1, 3) * P["sigma_scale"], rel=1e-3)
    # open leak since 10/03: the forecast issued on 12/03 has seen the leak and must not be used
    n, _, c = day_line(F, T("2026-03-12"), T("2026-03-10"), start, P, 0.03)
    assert c == T("2026-03-10") and n[0] == 12
    n, _, _ = day_line(F, T("2026-03-19"), T("2026-03-10"), start, P, 0.03)    # day 9 → same weekday of the forecast week
    assert n[0] == 12


def test_no_usable_forecast_falls_back():
    F = {T("2026-03-10"): fc(10)}
    assert day_line(F, T("2026-03-13"), T("2026-03-13"), T("2026-02-10"), P, 0.03) is None      # 3 days old
    assert day_line(F, T("2026-03-11"), T("2026-03-11"), T("2026-03-10"), P, 0.03) is None      # from before the restart
    assert day_line({}, T("2026-03-11"), T("2026-03-11"), T("2026-02-10"), P, 0.03) is None


def test_context_leaves_excluded_ranges_out():
    idx = pd.date_range("2026-03-01", periods=96 * 10, freq="15min")
    v = pd.Series(5.0 + (idx.hour >= 12), index=idx)
    bad = (idx >= T("2026-03-05 06:00")) & (idx < T("2026-03-06 18:00"))
    v[bad] = 500
    v.iloc[96 * 8 + 3] = np.nan
    x, n = context(v, bad, T("2026-03-01"), T("2026-03-11"), PARAMS)
    assert len(x) == 960 and np.isfinite(x).all() and x.max() <= 6
    assert n == 8        # 05/03 and 06/03 keep only 24 usable frames each


def test_switch_names_a_new_version_and_rejects_typos():
    v, p, text = with_flow_source("chronos2")
    assert v == METHOD_VERSION + "-chronos2" and p["normal_15m"]["flow_source"] == "chronos2" and "Chronos-2" in text
    assert PARAMS["normal_15m"]["flow_source"] == "2b_res"
    with pytest.raises(ValueError):
        with_flow_source("chronos")


def test_run_uses_the_model_only_when_switched_on(monkeypatch):
    from conftest import DAY0, Company
    c = Company(days=14, seed=5)
    c.load()
    night, t = DAY0 + 12 * D, DAY0 + 12 * D + pd.Timedelta("10h")
    with connect() as con:
        q = np.stack([np.full(672, 40.0), np.full(672, 41.0), np.full(672, 42.0)])
        con.execute("INSERT INTO ai.model_forecast (company_id, series, model, context_end, q10, q50, q90, context_days)"
                    " VALUES (%s, 'M1', 'chronos2', %s, %s, %s, %s, 12)", (c.id, aware(night), *(x.tolist() for x in q)))
        con.commit()

    steps = iter(range(9))

    def normals(meter):
        until = t + next(steps) * pd.Timedelta("15min")
        with connect() as con:
            r = create_run(con, c.id, until)
            con.commit()
            assert execute_run(c.id, r, until).status == "SUCCEEDED"
            return dict(con.execute("SELECT ts::date::text || ' ' || to_char(ts, 'HH24'), avg(normal) FROM ai.series WHERE company_id = %s"
                                    " AND meter_code = %s AND quantity = 'flow' AND grain = '15m' GROUP BY 1", (c.id, meter)).fetchall())
    day, before = f"{night:%Y-%m-%d} 09", f"{night - D:%Y-%m-%d} 09"
    off = normals("M1")
    assert off[day] < 25
    monkeypatch.setenv("AI_NORMAL_15M", "chronos2")
    on = normals("M1")
    assert on[day] == pytest.approx(41) and on[before] == pytest.approx(off[before])    # no forecast that day → 2b
    assert normals("M2")[day] < 35                                                      # a series without forecasts → 2b
    monkeypatch.setenv("AI_NORMAL_15M", "")
    assert normals("M1")[day] == pytest.approx(off[day])                                # switching back
