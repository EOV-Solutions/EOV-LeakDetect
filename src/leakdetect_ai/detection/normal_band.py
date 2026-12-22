"""Normal level and band models, picked by name from ai.method params (pluggable).

A 15-min model maps (learning matrix days × 96, day D) → (normal[96], sigma[96]).
A night model maps (past valid night values) → (normal, sigma). Band = normal ± z·sigma.
"""
from __future__ import annotations

import warnings
from typing import Callable

import numpy as np
import pandas as pd

MAD_K = 1.4826


def mad_sigma(a: np.ndarray) -> float:
    a = a[~np.isnan(a)]
    return float(MAD_K * np.median(np.abs(a - np.median(a)))) if len(a) else np.nan


def _nanmedian(a: np.ndarray, axis=None):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        return np.nanmedian(a, axis=axis)


def slot_period(periods: list[list[int]]) -> np.ndarray:
    """96 slots → index of their period of the day ([start_hour, end_hour), may wrap midnight)."""
    out = np.full(96, -1)
    for i, (a, b) in enumerate(periods):
        hours = range(a, b) if a < b else [*range(a, 24), *range(0, b)]
        for h in hours:
            out[h * 4:h * 4 + 4] = i
    return out


def _stack(a: np.ndarray, halfwidth: int) -> np.ndarray:
    """days × 96 → days × 96 × (2h+1): slot k with its neighbours k±1…, wrapping midnight."""
    return np.stack([np.roll(a, -o, axis=1) for o in range(-halfwidth, halfwidth + 1)], axis=2)


def band_2b_res(mat: np.ndarray, days: pd.DatetimeIndex, D: pd.Timestamp, p: dict, exact: bool):
    """Normal 2b (returns normal, sigma, day_type): median of slots k±1 over same-type days (weekend = Sat/Sun) if ≥ 3 such days, else all days.
    Exact-slot series (supply schedule): slot k only, all days. σ per period of the day = MAD of the
    leave-one-day-out errors of that normal over the window, floor floor_frac·|normal|."""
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
    sp = slot_period(p["periods"])
    sig = np.full(96, np.nan)
    for k in np.unique(sp):
        sig[sp == k] = mad_sigma(res[:, sp == k].ravel())
    return normal, np.fmax(sig, p["floor_frac"] * np.abs(normal)), day_type


def fixed_level(mat: np.ndarray, floor_frac: float) -> tuple[float, float]:
    """Fixed threshold (comparison line only): one level = median of every value of the window,
    σ = 1.4826·MAD of them, floor floor_frac·|level|."""
    lvl = float(_nanmedian(mat))
    return lvl, max(mad_sigma(mat.ravel()), floor_frac * abs(lvl))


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
