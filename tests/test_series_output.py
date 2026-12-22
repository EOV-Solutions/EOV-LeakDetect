"""Step 1 output for the app: ai.series (meter flow + pressure, DMA net), fixed lines, ai.normal_profile, ai.method."""
import pandas as pd

from conftest import DAY0, Company
from leakdetect_ai.db import connect
from leakdetect_ai.detection.method_spec import METHOD_VERSION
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
    assert len(prof_runs) == 1                               # unchanged day band is not rewritten by the 3rd run
    assert [r[0] for r in runs] == [1, 2, 3] and all(r[1] == "SUCCEEDED" and r[2] == METHOD_VERSION for r in runs)
