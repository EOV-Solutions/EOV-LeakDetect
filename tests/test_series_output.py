"""Step 1 output for the app: ai.series (meter flow + pressure, DMA net), fixed lines, ai.normal_profile, ai.method."""
import pandas as pd

from conftest import DAY0, Company
from leakdetect_ai.db import connect
from leakdetect_ai.detection.method_spec import METHOD_VERSION
from leakdetect_ai.detection.series_engine import SeriesKey
from leakdetect_ai.runs.run_pipeline import _retag_older_series
from test_lifecycle import drive
from leakdetect_ai.vn_time import aware

D = pd.Timedelta("1D")


def test_series_profile_and_method_rows():
    c = Company(days=12, seed=7)
    c.load()
    drive(c.id, DAY0 + 10 * D + pd.Timedelta("12h"), DAY0 + 11 * D + pd.Timedelta("1h"), every="13h")
    drive(c.id, DAY0 + 11 * D + pd.Timedelta("2h"), DAY0 + 11 * D + pd.Timedelta("2h"), every="1h")  # same day again
    with connect() as con:
        q = lambda sql, *a: con.execute(sql, (c.id, *a)).fetchall()   # noqa: E731
        kinds = q("SELECT coalesce(meter_code, 'net'), quantity, grain, count(*), count(normal), count(fixed_upper),"
                  " bool_and(fixed_upper > fixed_lower OR fixed_upper IS NULL) FROM ai.series WHERE company_id = %s"
                  " GROUP BY 1, 2, 3 ORDER BY 1, 2, 3")
        net = q("SELECT DISTINCT dma_id::text FROM ai.series WHERE company_id = %s AND dma_id IS NOT NULL")
        # DMA net D2 = M2 − M3 at one frame
        chk = q("SELECT d.value, m2.value - m3.value FROM ai.series d JOIN ai.series m2 USING (company_id, ts, grain)"
                " JOIN ai.series m3 USING (company_id, ts, grain) WHERE d.company_id = %s AND d.dma_id IS NOT NULL"
                " AND m2.meter_code = 'M2' AND m3.meter_code = 'M3' AND m2.quantity = 'flow' AND m3.quantity = 'flow'"
                " AND d.grain = '15m' LIMIT 5")
        prof = q("SELECT coalesce(meter_code, 'net'), quantity, valid_from, valid_to, count(*), count(DISTINCT period),"
                 " bool_and(lower < normal AND normal < upper) FROM ai.normal_profile WHERE company_id = %s"
                 " GROUP BY 1, 2, 3, 4 ORDER BY 1, 2, 3")
        prof_runs = q("SELECT DISTINCT run_id FROM ai.normal_profile WHERE company_id = %s AND valid_from = %s",
                      aware(DAY0 + 11 * D))
        summ = q("SELECT coalesce(meter_code, 'net') || ' ' || quantity, count(*), count(DISTINCT period), count(DISTINCT period_start),"
                 " bool_and(period_name IS NOT NULL), count(*) FILTER (WHERE status = 'NORMAL') FROM ai.period_summary"
                 " WHERE company_id = %s GROUP BY 1 ORDER BY 1")
        unnamed = q("SELECT count(*) FROM ai.normal_profile WHERE company_id = %s AND period_name IS NULL")
        method = q("SELECT method_version, params ? 'fixed_threshold' FROM ai.method WHERE company_id = %s AND is_current")
        runs = q("SELECT seq, status, method_version FROM ai.run WHERE company_id = %s ORDER BY seq")
    got = {(k[0], k[1], k[2]) for k in kinds}
    for m in ("M1", "M2", "M3"):
        assert {(m, "flow", "15m"), (m, "pressure", "15m"), (m, "flow", "night")} <= got
    assert ("net", "flow", "15m") in got and net == [(c.d2,)]            # only the 2-meter DMA has a net series
    assert all(k[6] for k in kinds) and all(k[5] == k[4] for k in kinds if k[2] == "15m")
    assert chk and all(abs(a - b) < 1e-9 for a, b in chk)
    # day 10 profile closed by day 11's; 96 slots, 5 period labels, lower < normal < upper
    assert len(prof) == 2 * 7
    day10 = [p for p in prof if p[2] == aware(DAY0 + 10 * D)]
    day11 = [p for p in prof if p[2] == aware(DAY0 + 11 * D)]
    assert all(p[3] == aware(DAY0 + 11 * D) for p in day10) and all(p[3] is None for p in day11)
    assert all(p[4] == 96 and p[5] == 5 and p[6] for p in prof)
    assert method == [(METHOD_VERSION, True)]
    assert [x[0] for x in summ] == [f"M{i} {x}" for i in (1, 2, 3) for x in ("flow", "pressure")] + ["net flow"] and unnamed == [(0,)]
    assert all(x[1] == x[3] and x[2] == 5 and x[4] and x[5] > 0 for x in summ)      # one row per period, three runs over them
    assert len(prof_runs) == 1                               # unchanged day band is not rewritten by the 3rd run
    assert [r[0] for r in runs] == [1, 2, 3] and all(r[1] == "SUCCEEDED" and r[2] == METHOD_VERSION for r in runs)


def test_leak_starting_before_the_window_is_tagged_on_older_rows():
    c = Company(days=16, seed=11)
    c.load()
    drive(c.id, DAY0 + 9 * D, DAY0 + 15 * D, every="24h")
    k, start = SeriesKey("M1", None, "flow"), DAY0 + 9 * D + pd.Timedelta("1h")
    far = pd.Timestamp("2200-01-01")

    def tagged(con):
        return {g: (n, a, b) for g, n, a, b in con.execute(
            "SELECT grain, count(*), min(ts), max(ts) FROM ai.series WHERE company_id = %s AND meter_code = 'M1'"
            " AND event_code = 'E-1' GROUP BY 1", (c.id,)).fetchall()}
    e = {"event_code": "E-1", "started_at_est": start}
    before = DAY0 + 12 * D
    with connect() as con:
        _retag_older_series(con, c.id, k, [("E-1", start, far)], [e], before)
        t = tagged(con)
        assert t["15m"][1] == aware(start) and t["15m"][2] == aware(before - pd.Timedelta("15min"))
        assert t["night"][1] == aware(DAY0 + 9 * D) and t["night"][0] == 3          # night of the start day included
        _retag_older_series(con, c.id, k, [("E-1", start + D, far)], [dict(e, started_at_est=start + D)], before)
        assert tagged(con)["15m"][1] == aware(start + D)                            # start moved later: old tags cleared
        _retag_older_series(con, c.id, k, [], [e], before)
        assert tagged(con) == {}                                                    # retracted
        con.rollback()
