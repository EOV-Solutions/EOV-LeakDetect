"""Rewrite what is only drawn on the charts for the days already stored, without a replay: the fixed threshold of flow (15-min rows)
and the hourly and daily rows.

  python -m leakdetect_ai.runs.refresh_lines [company_id]
Uses what is known at the last finished run. Normal levels come from the stored 15-min rows; nothing that decides events changes.
"""
from __future__ import annotations

import sys

import numpy as np
import pandas as pd

from leakdetect_ai.db import connect
from leakdetect_ai.detection.method_spec import PARAMS, for_site
from leakdetect_ai.detection.period_summary import COARSE_LEN, coarse
from leakdetect_ai.detection.series_engine import compute, mask
from leakdetect_ai.runs.run_pipeline import _leak_ranges, _of, analyse_flow, load_events
from leakdetect_ai.settings import config
from leakdetect_ai.vn_time import aware, naive


def _nums(s: pd.Series) -> list:
    return [None if x != x else float(x) for x in s]


def refresh(company: str) -> dict[str, tuple[int, int]]:
    """series → (15-min rows whose fixed threshold changed, hourly and daily rows written)"""
    with connect() as con:
        first, last = con.execute(
            "SELECT (SELECT min(ts) FROM ai.series WHERE company_id = %s AND grain = '15m'),"
            " (SELECT max(data_until) FROM ai.run WHERE company_id = %s AND status IN ('SUCCEEDED', 'PARTIAL'))",
            (company, company)).fetchone()
    if first is None or last is None:
        return {}
    first, last = naive(first).normalize(), naive(last)
    a = analyse_flow(company, last, pd.Timestamp.now().floor("s"), (last.normalize() - first).days + 1, pressure=True)
    p, out = for_site(PARAMS, company), {}
    with connect() as con:
        events = load_events(con, company)[0]
        run_id = con.execute("SELECT max(run_id) FROM ai.run WHERE company_id = %s AND status IN ('SUCCEEDED', 'PARTIAL')",
                             (company,)).fetchone()[0]
        for k, (sd, values, ctx) in a["series"].items():
            res = compute(sd, values, ctx, p, first, last, 1)
            col, val = ("meter_code", k.meter_code) if k.meter_code else ("dma_id", k.dma_id)
            where, args = f"company_id = %s AND {col} = %s AND quantity = %s", (company, val, k.quantity)
            changed = 0
            if k.quantity == "flow":
                f = res.frames
                changed = con.execute(
                    f"UPDATE ai.series s SET fixed_lower = n.lo, fixed_upper = n.up"
                    f" FROM unnest(%s::timestamptz[], %s::float8[], %s::float8[]) n(ts, lo, up)"
                    f" WHERE {where} AND grain = '15m' AND s.ts = n.ts AND (fixed_lower, fixed_upper) IS DISTINCT FROM (n.lo, n.up)",
                    ([aware(t) for t in f.index], _nums(f["fixed_lower"]), _nums(f["fixed_upper"]), *args)).rowcount
            rows = con.execute(f"SELECT ts, value, normal, is_anomaly FROM ai.series WHERE {where} AND grain = '15m'", args).fetchall()
            s = pd.DataFrame(rows, columns=["ts", "value", "normal", "anomaly"])
            s = s.set_index(pd.DatetimeIndex([naive(t) for t in s.pop("ts")])).reindex(res.frames.index)
            s = s.astype({"value": float, "normal": float}).assign(
                anomaly=s["anomaly"].eq(True), evaluable=~mask(res.frames.index, ctx.eval_excluded))
            leaks = [r for dma, key in a["detect"].items() if key == k for r in _leak_ranges(events, dma)]
            n = 0
            con.execute(f"DELETE FROM ai.series WHERE {where} AND grain = ANY(%s)", (*args, list(COARSE_LEN)))
            with con.cursor().copy(f"COPY ai.series (company_id, {col}, quantity, grain, ts, value, normal, lower, upper, is_anomaly,"
                                   " event_code, enough_data, run_id) FROM STDIN") as cp:
                for grain, d in coarse(s, res.profiles, last, p, sd.exact_slot, k.quantity,
                                       _of(p["profile_periods"], k.meter_code or "default")).items():
                    d = d[d["value"].notna() | d["normal"].notna()]
                    code = np.full(len(d), None, dtype=object)
                    for c, x, y in leaks:
                        code[(d.index + COARSE_LEN[grain] > x) & (d.index < y)] = c
                    for t, *v, an, en, c in zip(d.index, *(_nums(d[c]) for c in ("value", "normal", "lower", "upper")),
                                                d["anomaly"], d["enough"], code):
                        cp.write_row((company, val, k.quantity, grain, aware(t), *v, bool(an), c, bool(en), run_id))
                        n += 1
            out[k.label] = changed, n
        con.commit()
    return out


if __name__ == "__main__":
    for name, (n, m) in refresh(sys.argv[1] if len(sys.argv) > 1 else config("sources")["company_id"]).items():
        print(f"{name}: {n} dòng đổi ngưỡng cố định, {m} dòng theo giờ và ngày")
