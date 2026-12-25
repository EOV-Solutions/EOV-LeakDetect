"""Hourly and daily rows of ai.series; high-use hours."""
import numpy as np
import pandas as pd
from fastapi.testclient import TestClient

from conftest import DAY0, Company
from leakdetect_ai.db import connect
from leakdetect_ai.detection.peaks import find_peaks
from leakdetect_ai.runs.refresh_lines import refresh
from leakdetect_ai.runs.run_pipeline import _retag_older_series
from leakdetect_ai.detection.series_engine import SeriesKey
from leakdetect_ai.service.service_api import create_app
from leakdetect_ai.vn_time import aware
from test_lifecycle import drive

D, H = pd.Timedelta("1D"), pd.Timedelta("1h")
ROWS = ("SELECT coalesce(meter_code, 'net'), quantity, grain, ts, round(value::numeric, 6), round(normal::numeric, 6), lower, upper,"
        " is_anomaly, event_code, enough_data FROM ai.series WHERE company_id = %s AND grain IN ('1h', '1d') ORDER BY 1, 2, 3, 4")


def test_hour_and_day_rows():
    c = Company(days=14, seed=2)
    c.add_flow("M1", DAY0 + 10 * D + 10 * H, DAY0 + 10 * D + 12 * H, 6)       # two hours high
    c.flow["M1"][12 * 96:12 * 96 + 30] = np.nan                                # day 12: 31 % missing
    c.load()
    with connect() as con:
        con.execute("DELETE FROM app_dev.v_ai_readings WHERE company_id = %s AND flow_m3h = 'NaN'", (c.id,))
        con.commit()
    drive(c.id, DAY0 + 9 * D, DAY0 + 13 * D + 9 * H + pd.Timedelta("30min"), every="6h")
    drive(c.id, DAY0 + 13 * D + 9 * H + pd.Timedelta("30min"), DAY0 + 13 * D + 9 * H + pd.Timedelta("30min"))
    with connect() as con:
        q = {(k, g, t): r for k, qn, g, t, *r in con.execute(ROWS, (c.id,)).fetchall() if qn == "flow"}
        v, n, lo, up, an, _, en = q["M1", "1h", aware(DAY0 + 10 * D + 10 * H)]
        assert an and en and v > up > n > lo
        raw = con.execute("SELECT avg(value), avg(normal), avg(upper - lower) FROM ai.series WHERE company_id = %s AND meter_code = 'M1'"
                          " AND quantity = 'flow' AND grain = '15m' AND ts >= %s AND ts < %s",
                          (c.id, aware(DAY0 + 11 * D), aware(DAY0 + 12 * D))).fetchone()
        v, n, lo, up, an, _, en = q["M1", "1d", aware(DAY0 + 11 * D)]
        assert abs(float(v) - raw[0]) < 1e-5 and abs(float(n) - raw[1]) < 1e-5 and up - lo < raw[2] and en
        assert q["M1", "1d", aware(DAY0 + 12 * D)][0] is None and not q["M1", "1d", aware(DAY0 + 12 * D)][-1]
        assert ("net", "1d", aware(DAY0 + 11 * D)) in q
        # the hour and the day still running have no row
        assert ("M1", "1h", aware(DAY0 + 13 * D + 8 * H)) in q and ("M1", "1h", aware(DAY0 + 13 * D + 9 * H)) not in q
        assert ("M1", "1d", aware(DAY0 + 13 * D)) not in q
        first = con.execute(ROWS, (c.id,)).fetchall()
    refresh(c.id)
    with connect() as con:
        assert con.execute(ROWS, (c.id,)).fetchall() == first       # same rows without a replay
        # a leak from 05:30 to 07:00: every hour and day it touches
        k, a, b = SeriesKey("M1", None, "flow"), DAY0 + 10 * D + pd.Timedelta("5h30min"), DAY0 + 10 * D + 7 * H
        _retag_older_series(con, c.id, k, [("E-1", a, b)], [{"event_code": "E-1", "started_at_est": a}], DAY0 + 12 * D)
        got = con.execute("SELECT grain, ts FROM ai.series WHERE company_id = %s AND event_code = 'E-1' AND grain IN ('1h', '1d')"
                          " ORDER BY 1, 2", (c.id,)).fetchall()
        assert got == [("1d", aware(DAY0 + 10 * D)), ("1h", aware(DAY0 + 10 * D + 5 * H)), ("1h", aware(DAY0 + 10 * D + 6 * H))]
        con.rollback()


def flow(days=3):
    v = np.full(96 * days, 10.0)
    for d in range(days):
        v[d * 96 + 28:d * 96 + 36] = v[d * 96 + 72:d * 96 + 84] = 20                # 07:00–09:00, 18:00–21:00
    return pd.Series(v, index=pd.date_range(DAY0, periods=96 * days, freq="15min"))


def spans(p):
    return [(x["start"].strftime("%d %H:%M"), x["end"].strftime("%d %H:%M"), x["code"]) for x in p]


def test_peaks():
    v = flow()
    p, skipped = find_peaks(v, v.index[-1])
    assert spans(p)[:2] == [("02 07:00", "02 09:00", "DAY_PEAK"), ("02 18:00", "02 21:00", "NIGHT_PEAK")] and len(p) == 6 and not skipped
    v.iloc[31] = 5                                                 # a short dip does not split
    assert spans(find_peaks(v, v.index[-1])[0])[0][:2] == ("02 07:00", "02 09:00")
    late = flow()
    late.iloc[84:101] = 20                                         # until 01:15 the next day: one peak
    assert ("02 18:00", "03 01:15", "NIGHT_PEAK") in spans(find_peaks(late, late.index[-1])[0])
    gone = flow()
    gone.iloc[96:130] = np.nan
    p, skipped = find_peaks(gone, gone.index[-1])
    assert skipped == {DAY0 + D: "Thiếu số đo"} and {x["start"].day for x in p} == {2, 4}
    assert list(find_peaks(flow() * 0.01, v.index[-1])[1].values()) == ["Lưu lượng gần bằng 0"] * 3
    now = DAY0 + 2 * D + pd.Timedelta("8h")                        # today, inside the morning peak: only finished ones
    run = flow().where(lambda s: s.index <= now)
    assert len(find_peaks(run, now)[0]) == 4
    now = DAY0 + 2 * D + pd.Timedelta("10h15min")
    assert len(find_peaks(flow().where(lambda s: s.index <= now), now)[0]) == 5


def test_peaks_endpoint():
    c = Company(days=5, seed=3)
    c.load()
    cl = TestClient(create_app())

    def get(key="test-key", **kw):
        q = {"company_id": c.id, "from": "2026-03-03T00:00:00+07:00", "to": "2026-03-05T00:00:00+07:00", **kw}
        return cl.get("/ai/v1/peaks", params=q, headers={"X-API-KEY": key})
    r = get(meter_code="M1").json()
    assert r["skipped"] == [] and len(r["peaks"]) == 2 and set(r["peaks"][0]) == {"from", "to", "code", "label"}
    assert r["peaks"][0]["from"].endswith("+07:00")
    assert len(get(dma_id=c.d2).json()["peaks"]) == 2              # inlet − outlet
    assert get(key="x", meter_code="M1").status_code == 401
    assert get(meter_code="none").status_code == 404
    assert [get(**kw).status_code for kw in ({}, {"meter_code": "M1", "dma_id": c.d1}, {"meter_code": "M1", "to": "2026-05-05T00:00:00+07:00"},
                                             {"meter_code": "M1", "from": "2026-03-03T00:00:00"})] == [422] * 4
