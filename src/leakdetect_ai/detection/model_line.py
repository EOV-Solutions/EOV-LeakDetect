"""15-min normal line from a foundation model's stored daily forecasts (ai.model_forecast).

Each night the model forecasts the next 7 days from data before midnight. Day D uses the newest forecast issued no later
than the end of learning: midnight of D, or the start of the open LEAK. So the model never learns a leak and nothing has
to be forecast again when one opens; past 7 days the forecast week is repeated.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

NS, WEEK = 96, 7
DAY = pd.Timedelta("1D")


def context(values: pd.Series, bad: np.ndarray, start: pd.Timestamp, end: pd.Timestamp, params: dict) -> tuple[np.ndarray, int]:
    """Model input for [start, end) and its number of valid days (same day test as the 2b band). Left-out ranges and gaps
    over 2 h get the usual value of their time of day; shorter gaps are interpolated."""
    lp = params["learning"]
    x = values.where(~bad)
    sel = (x.index >= start) & (x.index < end)
    x, use = x[sel], ~bad[sel]
    if x.notna().sum() == 0:
        return np.array([], np.float32), 0
    mat, usable = x.to_numpy(float).reshape(-1, NS), use.reshape(-1, NS).sum(axis=1)
    n = np.isfinite(mat).sum(axis=1)
    valid = (n >= lp["day_min_frames"]) & (n >= lp["day_min_coverage"] * np.maximum(usable, 1))
    if not valid.any():
        return np.array([], np.float32), 0
    first = int(np.flatnonzero(valid)[0])
    s = pd.Series(mat[first:].ravel())
    gap = s.isna()
    run = gap.groupby((~gap).cumsum()).transform("sum")
    usual = pd.DataFrame(mat[valid]).median().interpolate(limit_direction="both").to_numpy()
    filled = s.interpolate(limit_direction="both")
    long = (gap & (run > 8)).to_numpy()
    out = np.where(long, np.tile(usual, len(mat) - first), filled)
    return out.astype(np.float32), int(valid.sum())


def day_line(forecasts: dict[pd.Timestamp, np.ndarray], D: pd.Timestamp, end: pd.Timestamp, start: pd.Timestamp,
             p: dict, floor_frac: float) -> tuple[np.ndarray, np.ndarray, pd.Timestamp] | None:
    """(normal, σ, context_end) by slot for day D, or None → the caller falls back to 2b.
    start, end: learning bounds of the day; a forecast made before `start` still carries the old regime."""
    ok = [c for c in forecasts if start < c <= end and end - c <= pd.Timedelta(days=p["max_age_days"])]
    if not ok:
        return None
    c = max(ok)
    k = (D - c).days % WEEK
    q10, q50, q90 = forecasts[c][:, k * NS:(k + 1) * NS]
    sigma = np.maximum((q90 - q10) / 2.563, floor_frac * np.abs(q50)) * p["sigma_scale"]
    return q50.astype(float), sigma.astype(float), c
