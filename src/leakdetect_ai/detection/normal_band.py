"""Normal level and band models, picked by name from ai.method params (pluggable).

A 15-min model maps (learning matrix days × 96, day D) → (normal[96], sigma[96]).
A night model maps (past valid night values) → (normal, sigma). Band = normal ± z·sigma.
"""
from __future__ import annotations

import json
import warnings
from functools import lru_cache
from typing import Callable

import numpy as np
import pandas as pd

MAD_K = 1.4826


def shown(x):
    """Two decimals, as the app shows them. Limits are stored and compared this way, so a red dot always reads as outside."""
    return np.round(x, 2)


def mad_sigma(a: np.ndarray) -> float:
    a = a[~np.isnan(a)]
    return float(MAD_K * np.median(np.abs(a - np.median(a)))) if len(a) else np.nan


def _nanmedian(a: np.ndarray, axis=None):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        return np.nanmedian(a, axis=axis)


def _stack(a: np.ndarray, halfwidth: int) -> np.ndarray:
    """days × 96 → days × 96 × (2h+1): slot k with its neighbours k±1…, wrapping midnight."""
    return np.stack([np.roll(a, -o, axis=1) for o in range(-halfwidth, halfwidth + 1)], axis=2)


def band_2b_res(mat: np.ndarray, days: pd.DatetimeIndex, D: pd.Timestamp, p: dict, exact: bool):
    """Normal 2b (returns normal, sigma, day_type): median of slots k±1 over same-type days (weekend = Sat/Sun) if enough such days, else all days.
    Exact-slot series (supply schedule): slot k only, all days. σ per period of the day = MAD of the
    leave-one-day-out errors of that normal over the window, ramped between periods, floor floor_frac·|normal|."""
    a, day_type = mat, "ALL"
    if not exact:
        same = (days.dayofweek >= 5) == (D.dayofweek >= 5)
        if same.sum() >= p["same_day_type_min"]:
            a, day_type = mat[same], ("WEEKEND" if D.dayofweek >= 5 else "WEEKDAY")
    st = _stack(a, 0 if exact else p["slot_halfwidth"])          # n × 96 × w
    n = len(st)
    normal = _nanmedian(st.transpose(1, 0, 2).reshape(96, -1), axis=1)
    res = np.full((n, 96), np.nan)
    for i in range(n):
        others = np.delete(st, i, axis=0).transpose(1, 0, 2).reshape(96, -1)
        res[i] = a[i] - _nanmedian(others, axis=1)
    sp = slot_labels(p["periods"])
    sig = np.full(96, np.nan)
    for k in set(sp):
        sig[sp == k] = mad_sigma(res[:, sp == k].ravel())
    h = p["sigma_ramp_frames"]
    sig = np.mean([np.roll(sig, o) for o in range(-h, h + 1)], axis=0)
    return normal, np.fmax(sig, p["floor_frac"] * np.abs(normal)), day_type


@lru_cache(maxsize=512)      # the learned days of a day rarely change between the 15-min runs of that day
def _cached(model: str, raw: bytes, days: tuple, D: pd.Timestamp, p: str, exact: bool):
    out = MODELS_15M[model](np.frombuffer(raw).reshape(-1, 96), pd.DatetimeIndex(days), D, json.loads(p), exact)
    for a in out[:2]:
        a.flags.writeable = False          # shared by every caller
    return out


def band_15m(mat: np.ndarray, days: pd.DatetimeIndex, D: pd.Timestamp, p: dict, exact: bool):
    """The 15-min model named in p["model"]: (normal, sigma, day_type)."""
    return _cached(p["model"], np.ascontiguousarray(mat, dtype=float).tobytes(), tuple(days), D, json.dumps(p, sort_keys=True), exact)


def fixed_level(mat: np.ndarray, floor_frac: float) -> tuple[float, float]:
    """Fixed threshold (comparison line only) of one period of the day: level = median of every value given,
    σ = 1.4826·MAD of them, floor floor_frac·|level|."""
    lvl = float(_nanmedian(mat))
    return lvl, max(mad_sigma(mat.ravel()), floor_frac * abs(lvl))


def fixed_range(mat: np.ndarray, percentiles: list, lower_margin: float, floor_frac: float) -> tuple[float, float]:
    """Fixed threshold of one period as the usual range of its values, the lower limit let out by lower_margin of the range;
    never closer than floor_frac to the median (a very steady flow)."""
    lo, up = np.nanpercentile(mat, percentiles)
    lvl = float(_nanmedian(mat))
    least = floor_frac * abs(lvl)
    return min(float(lo - lower_margin * (up - lo)), lvl - least), max(float(up), lvl + least)


@lru_cache(maxsize=256)
def own_periods(profile: tuple, night: tuple, count: int, min_slots: int) -> np.ndarray:
    """Period number per 15-min slot, cut where this day curve (96 values) changes: the night slots [a, b) are one period,
    the rest is split in `count` periods of ≥ min_slots with the least squared error around their means. Cuts fall on half hours."""
    a, b = night
    x = np.roll(np.asarray(profile, dtype=float), -b)[:96 - (b - a)].reshape(-1, 2).mean(axis=1)
    n, least = len(x), -(-min_slots // 2)
    s1, s2 = np.r_[0, x.cumsum()], np.r_[0, (x * x).cumsum()]
    cost, back = np.full((count + 1, n + 1), np.inf), np.zeros((count + 1, n + 1), dtype=int)
    cost[0, 0] = 0.0
    for k in range(1, count + 1):
        for j in range(least * k, n + 1):
            i = np.arange(least * (k - 1), j - least + 1)
            c = cost[k - 1, i] + (s2[j] - s2[i]) - (s1[j] - s1[i]) ** 2 / (j - i)
            m = int(np.argmin(c))
            cost[k, j], back[k, j] = c[m], i[m]
    out, j = np.zeros(96, dtype=int), n
    for k in range(count, 0, -1):
        i = back[k, j]
        out[(b + np.arange(2 * i, 2 * j)) % 96] = k
        j = i
    out.flags.writeable = False            # shared by every caller
    return out


def hhmm_slot(t: str) -> int:
    h, m = map(int, t.split(":"))
    return h * 4 + m // 15


def slot_labels(periods: list) -> np.ndarray:
    """[[start "HH:MM", end "HH:MM", label], …] (may wrap midnight) → label per 15-min slot."""
    out = np.full(96, None, dtype=object)
    for a, b, lab in periods:
        i, j = hhmm_slot(a), hhmm_slot(b)
        for k in (range(i, j) if i < j else [*range(i, 96), *range(0, j)]):
            out[k] = lab
    return out


def night_2a_mad(past: np.ndarray, p: dict) -> tuple[float, float]:
    """Night normal 2a: median of the past valid nights; σ = 1.4826·MAD of them, floor floor_frac·|normal|."""
    n = float(np.median(past))
    return n, max(mad_sigma(past), p["floor_frac"] * abs(n))


MODELS_15M: dict[str, Callable] = {"2b_res": band_2b_res}
MODELS_NIGHT: dict[str, Callable] = {"2a_mad": night_2a_mad}
