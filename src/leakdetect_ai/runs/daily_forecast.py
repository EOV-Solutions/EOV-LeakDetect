"""Nightly forecasts of the 15-min flow line by the foundation models, stored in ai.model_forecast (needs a GPU).

  python -m leakdetect_ai.runs.daily_forecast                                   service: every 5 min, forecast what is due
  python -m leakdetect_ai.runs.daily_forecast --from 2026-12-03 --to 2026-12-17   past nights, each as known at 00:20

Due = a successful run has reached 23:45 and the night after it has no forecast yet. A series is skipped (the pipeline then
uses 2b) while it has fewer than 7 valid days. The app never sees this table; AI_NORMAL_15M decides whether the band uses it.
"""
from __future__ import annotations

import argparse
import logging
import os
import time

import numpy as np
import pandas as pd

from leakdetect_ai.db import connect
from leakdetect_ai.detection.method_spec import PARAMS
from leakdetect_ai.detection.model_line import NS, WEEK, context
from leakdetect_ai.detection.series_engine import mask
from leakdetect_ai.runs.run_pipeline import analyse_flow, series_id
from leakdetect_ai.settings import env
from leakdetect_ai.vn_time import FRAME, aware, naive

log = logging.getLogger("leakdetect_ai.forecast")
H = NS * WEEK
POLL_S = 300
KNOWN_AT = pd.Timedelta("20min")
CONTEXT_DAYS = PARAMS["learning"]["window_days"]


class Chronos2:
    def __init__(self):
        import torch
        from chronos import BaseChronosPipeline
        self.torch = torch
        self.pipe = BaseChronosPipeline.from_pretrained("amazon/chronos-2", device_map="cuda", torch_dtype=torch.float32)

    def __call__(self, ctxs: list[np.ndarray]) -> np.ndarray:
        q, _ = self.pipe.predict_quantiles([self.torch.tensor(c) for c in ctxs], prediction_length=H,
                                           quantile_levels=[0.1, 0.5, 0.9])
        return np.stack([x.cpu().numpy()[0].T for x in q])            # (series, q, frames)


class TimesFM25:
    def __init__(self):
        import timesfm
        self.m = timesfm.TimesFM_2p5_200M_torch(torch_compile=False)
        self.m.load_checkpoint(path=env("TIMESFM_DIR"))
        self.m.compile(forecast_config=timesfm.ForecastConfig(max_context=CONTEXT_DAYS * NS, max_horizon=H,
                                                              per_core_batch_size=16,
                                                              # without this head the band shrinks to ~0 after day 1
                                                              use_continuous_quantile_head=True,
                                                              fix_quantile_crossing=True))

    def __call__(self, ctxs: list[np.ndarray]) -> np.ndarray:
        _, q = self.m.forecast(inputs=ctxs, horizon=H)
        return np.asarray(q)[:, :H, [1, 5, 9]].transpose(0, 2, 1)


MODELS = {"chronos2": Chronos2, "timesfm25": TimesFM25}
_loaded: dict = {}


def model(name: str):
    if name not in _loaded:
        _loaded[name] = MODELS[name]()
    return _loaded[name]


def contexts(company: str, night: pd.Timestamp, as_of, replay_lag=None) -> dict[str, tuple[np.ndarray, int]]:
    """series id → model input ending at `night` 00:00. An open leak is left out from its start, like a past one."""
    a = analyse_flow(company, night - FRAME, as_of, 1, replay_lag)
    out = {}
    for k, (sd, values, ctx) in a["series"].items():
        bad = mask(values.index, ctx.learn_excluded + ([(ctx.freeze_at, night)] if ctx.freeze_at is not None else []))
        starts = [night - pd.Timedelta(days=CONTEXT_DAYS), *(t.ceil("D") for t in (sd.regime_start, ctx.learn_from)
                                                             if t is not None and pd.notna(t))]
        x, n = context(values, bad, max(starts), night, PARAMS)
        if n >= PARAMS["learning"]["min_days"]:
            out[series_id(k)] = (x, n)
    return out


def issue(company: str, nights: list[pd.Timestamp], names: list[str], replay_lag=None) -> int:
    rows = [(night, s, x, n) for night in nights
            for s, (x, n) in contexts(company, night, night + KNOWN_AT if replay_lag is not None else
                                      pd.Timestamp.now(tz="Asia/Ho_Chi_Minh").tz_localize(None), replay_lag).items()]
    if not rows:
        return 0
    for name in names:
        try:
            q = np.concatenate([model(name)([r[2] for r in rows[i:i + 32]]) for i in range(0, len(rows), 32)])
        except Exception:
            log.exception("%s failed; the band falls back to 2b", name)
            continue
        with connect() as con:
            for (night, s, _, n), (q10, q50, q90) in zip(rows, q):
                if not np.isfinite([q10, q50, q90]).all():
                    log.error("%s %s %s: forecast is not finite, not stored", name, s, night)
                    continue
                con.execute("INSERT INTO ai.model_forecast (company_id, series, model, context_end, q10, q50, q90, context_days)"
                            " VALUES (%s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING",
                            (company, s, name, aware(night), q10.tolist(), q50.tolist(), q90.tolist(), n))
            con.commit()
        log.info("%s: %d forecasts, %s .. %s", name, len(rows), nights[0].date(), nights[-1].date())
    return len(rows)


def due(names: list[str]) -> list[tuple[str, pd.Timestamp, list[str]]]:
    """(company, night, models without a forecast for it); only the newest night, older ones no longer matter."""
    out = []
    with connect() as con:
        for company, last in con.execute("SELECT company_id::text, max(data_until) FROM ai.run WHERE status IN"
                                         " ('SUCCEEDED', 'PARTIAL') GROUP BY 1").fetchall():
            night = (naive(last) + FRAME).normalize()
            have = {m for m, in con.execute("SELECT DISTINCT model FROM ai.model_forecast WHERE company_id = %s"
                                            " AND context_end = %s", (company, aware(night))).fetchall()}
            miss = [m for m in names if m not in have]
            if miss:
                out.append((company, night, miss))
    return out


def main() -> None:
    from leakdetect_ai.settings import config
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="start")
    ap.add_argument("--to", dest="end")
    ap.add_argument("--models", default=os.environ.get("AI_FORECAST_MODELS") or ",".join(MODELS))
    a = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    names = a.models.split(",")
    if a.start:
        nights = list(pd.date_range(a.start, a.end or a.start))
        issue(config("sources")["company_id"], nights, names, replay_lag=KNOWN_AT)
        return
    tried: dict = {}
    while True:
        try:
            for company, night, miss in due(names):
                if tried.get((company, night), 0) < 3:        # too little data or a broken model: not every 5 min forever
                    tried[company, night] = tried.get((company, night), 0) + 1
                    issue(company, [night], miss)
        except Exception:
            log.exception("forecast round failed; next try in %d s", POLL_S)
        time.sleep(POLL_S)


if __name__ == "__main__":
    main()
