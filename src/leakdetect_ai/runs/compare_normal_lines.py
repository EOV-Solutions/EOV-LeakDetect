"""Parallel run report: the 15-min flow band in use (2b) against the stored model forecasts, on the same frames.

  python -m leakdetect_ai.runs.compare_normal_lines [--days 14] [--until "2026-12-17 00:45"]

Read-only. Every day's line was learned or issued before that day. Per DMA and source: forecast error, frames outside the
band, 1-hour alerts (rule DAY15_K4M4), and the share caught of simulated leaks added to the same real days.
"""
from __future__ import annotations

import argparse

import numpy as np
import pandas as pd

from leakdetect_ai.db import connect
from leakdetect_ai.detection.event_rules import day15_triggers
from leakdetect_ai.detection.method_spec import MODEL_LINES, PARAMS, for_site
from leakdetect_ai.detection.series_engine import compute
from leakdetect_ai.runs.run_pipeline import analyse_flow, load_forecasts, series_id
from leakdetect_ai.settings import config
from leakdetect_ai.vn_time import FRAME, naive

LEAKS = {"+50% 2 giờ": (8, 0.5), "+100% 2 giờ": (8, 1.0), "+30% 6 giờ": (24, 0.3)}


def caught(f: pd.DataFrame, usual: np.ndarray, n: int, frac: float, rng, reps: int = 200) -> float:
    """% of simulated leaks that raise the 1-hour rule where the real frames did not."""
    z, k = PARAMS["day15_rule"]["z"], PARAMS["day15_rule"]["k"]
    r = ((f["value"] - f["normal"]) / f["sigma"]).where(f["evaluable"]).to_numpy()
    add, hit = frac * usual / f["sigma"].to_numpy(), []

    def fires(x):
        return (np.convolve(np.nan_to_num(x, nan=-9) > z, np.ones(k, int)) >= k).any()
    for s in rng.integers(0, len(r) - n - 2, size=reps):
        w = slice(s, s + n + 2)
        lift = np.where(np.arange(n + 2) < n, add[w], 0)
        if np.isfinite(r[w]).all():
            hit.append(fires(r[w] + lift) and not fires(r[w]))
    return 100 * float(np.mean(hit)) if hit else np.nan


def report(company: str, until: pd.Timestamp, days: int) -> pd.DataFrame:
    params = for_site(PARAMS, company)
    a = analyse_flow(company, until, until + 2 * FRAME, days, replay_lag=pd.Timedelta("20min"))
    with connect() as con:
        stored = {m: load_forecasts(con, company, m, a["eval_from"] - pd.Timedelta(days=40), until)
                  for m in [*MODEL_LINES, "timesfm25"]}
    rows = []
    for dma, k in a["detect"].items():
        sd, values, ctx = a["series"][k]
        bands = {"2b_res": compute(sd, values, ctx, params, a["eval_from"], until, 1)}
        for m, fc in stored.items():
            if series_id(k) in fc:
                bands[m] = compute(sd, values, ctx, params, a["eval_from"], until, 1, fc[series_id(k)])
        from_model = [{d for d, b in r.profiles.items() if b["from_model"]} for m, r in bands.items() if m != "2b_res"]
        both = set.intersection(*from_model) if from_model else set()
        for m, r in bands.items():
            f = r.frames[r.frames.index.normalize().isin(both)]
            g = f[f["enough"] & f["evaluable"]]
            if g.empty:
                continue
            usual = bands["2b_res"].frames["normal"].reindex(f.index).to_numpy()
            rows.append({"dma": a["names"][dma], "nguồn": m, "ngày": len(both),
                         "sai số %": 100 * (g["value"] - g["normal"]).abs().sum() / g["value"].abs().sum(),
                         "chấm đỏ %": 100 * g["anomaly"].mean(),
                         "lần cao liền 1 giờ": len(day15_triggers(f, None, PARAMS["day15_rule"]["k"])),
                         **{f"bắt {lab}": caught(f, usual, n, x, np.random.default_rng(0)) for lab, (n, x) in LEAKS.items()}})
    return pd.DataFrame(rows)


def main() -> None:
    company = config("sources")["company_id"]
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=14)
    ap.add_argument("--until")
    a = ap.parse_args()
    with connect() as con:
        last = con.execute("SELECT max(data_until) FROM ai.run WHERE company_id = %s AND status IN ('SUCCEEDED', 'PARTIAL')",
                           (company,)).fetchone()[0]
    d = report(company, pd.Timestamp(a.until) if a.until else naive(last), a.days)
    print(d.round(1).to_string(index=False) if len(d) else "chưa có ngày nào đủ cả hai cách")


if __name__ == "__main__":
    main()
