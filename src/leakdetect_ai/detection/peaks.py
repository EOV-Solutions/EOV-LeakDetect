"""High-use hours of each day, for the app to shade on its charts (GET /ai/v1/peaks). Display only: no rule reads them.

A peak: the flow stays ≥ 20 % above the mean of that day for an hour or more. Short dips do not split it.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from leakdetect_ai.vn_time import FRAME

DAY = pd.Timedelta("1D")
ABOVE = 1.2                 # × mean of the day
SMOOTH = 5                  # frames, centred: one odd reading is not a peak
MIN_FRAMES = MAX_DIP = 4    # one hour
MIN_COVERAGE = 72           # of the 96 frames of a day
MIN_MEAN = 0.5              # m³/h: below, the shape of the day is meter noise
NAMES = {"DAY_PEAK": "Cao điểm ngày", "NIGHT_PEAK": "Cao điểm đêm", "HIGH_SUPPLY": "Giờ cấp nhiều"}


def _segments(on: np.ndarray) -> list[list[int]]:
    e = np.flatnonzero(np.diff(np.r_[0, on.astype(int), 0]))
    out: list[list[int]] = []
    for a, b in e.reshape(-1, 2):
        if out and a - out[-1][1] < MAX_DIP:
            out[-1][1] = b
        else:
            out.append([a, b])
    return [s for s in out if s[1] - s[0] >= MIN_FRAMES]


def find_peaks(values: pd.Series, data_until: pd.Timestamp, schedule: list | None = None) -> tuple[list[dict], dict]:
    """values: 15-min flow of whole days. Returns the peaks (start, end, code) and {day: reason} of the days that cannot tell.
    schedule: periods of a meter whose flow follows supply hours: its two high periods are returned as they are."""
    v = values.to_numpy(dtype=float)
    days = values.index[::96]
    mat = v.reshape(-1, 96)
    level, skipped, ok = np.full(len(days), np.nan), {}, None
    for i, D in enumerate(days):
        if D > data_until:
            continue
        m = np.nanmean(mat[i]) if np.isfinite(mat[i]).any() else np.nan
        if D == data_until.normalize() and data_until + FRAME < D + DAY:
            level[i] = np.nan if ok is None else ok        # the day still runs: the level of the last whole day
        elif np.isfinite(mat[i]).sum() < MIN_COVERAGE:
            skipped[D] = "Thiếu số đo"
        elif m < MIN_MEAN:
            skipped[D] = "Lưu lượng gần bằng 0"
        else:
            level[i] = ok = m
    known = data_until + FRAME
    if schedule:
        out = []
        for i, D in enumerate(days):
            for a, b, code in schedule:
                s, e = D + pd.Timedelta(a + ":00"), D + pd.Timedelta(b + ":00")
                if code in ("MORNING_PEAK", "EVENING_PEAK") and np.isfinite(level[i]) and e <= known:
                    out.append({"start": s, "end": e, "code": "HIGH_SUPPLY"})
        return sorted(out, key=lambda p: p["start"]), skipped
    smooth = values.interpolate(limit=MAX_DIP - 1, limit_area="inside").rolling(SMOOTH, center=True, min_periods=3).mean().to_numpy()
    with np.errstate(invalid="ignore"):
        on = smooth >= ABOVE * np.repeat(level, 96)
    out = []
    for a, b in _segments(on):
        s, e = values.index[a], values.index[a] + (b - a) * FRAME
        if e + MAX_DIP * FRAME > known and e > data_until.normalize():       # may still go on
            continue
        mid = (s + (e - s) / 2)
        out.append({"start": s, "end": e, "code": "DAY_PEAK" if 3 <= mid.hour < 15 else "NIGHT_PEAK"})
    return out, skipped
