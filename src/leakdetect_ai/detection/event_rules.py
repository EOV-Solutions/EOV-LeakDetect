"""Leak-evidence rules (bước 3.1, 3.2; parameters in ai.method). Pure functions on one DMA's detection series; the
lifecycle (event_lifecycle.py) decides what the evidence does to events."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.stats import kendalltau, norm

FRAME = pd.Timedelta("15min")
DAY = pd.Timedelta("1D")


@dataclass(frozen=True)
class NightOpening:
    night: pd.Timestamp       # night D on which the rule fired
    start: pd.Timestamp       # estimated first leak night (CUSUM change point)
    B: float                  # frozen baseline: median of the comparison nights
    sigma: float
    E: float                  # excess at opening: median of the nights since `start` − B
    p: float


@dataclass(frozen=True)
class Trigger:
    rule: str                 # NIGHT_MW | DAY15_K4M4
    stream: str               # NIGHT | DAY15
    first_ts: pd.Timestamp    # first anomalous point (leak start estimate)
    fired_ts: pd.Timestamp    # point at which the rule was satisfied
    last_ts: pd.Timestamp     # last anomalous point of this stretch
    opening: NightOpening | None = None


def mw_p(a: np.ndarray, b: np.ndarray) -> float:
    """One-sided Mann–Whitney (normal approximation, continuity correction): are the nights `a` higher than `b`?"""
    gt = (a[:, None] > b[None, :]).sum() + 0.5 * (a[:, None] == b[None, :]).sum()
    n1, n2 = len(a), len(b)
    return float(norm.sf((gt - n1 * n2 / 2 - 0.5) / np.sqrt(n1 * n2 * (n1 + n2 + 1) / 12)))


def night_opening(x: pd.Series, D: pd.Timestamp, p: dict, open_start: pd.Timestamp | None = None) -> NightOpening | None:
    """x: valid night values by night, up to any date. Last `recent` nights ending D vs the ≤ `before` nights before
    them (and before `open_start` when a leak is already open: its nights must not enter the baseline)."""
    x = x[x.index <= D]
    if len(x) < p["recent"] or x.index[-1] != D:
        return None
    a = x.iloc[-p["recent"]:]
    if D - a.index[0] > p["recent_max_span_days"] * DAY:
        return None
    b = x.iloc[:-p["recent"]]
    if open_start is not None:
        b = b[b.index < open_start.normalize()]
    b = b.iloc[-p["before"]:]
    if len(b) < p["before_min"]:
        return None
    pv = mw_p(a.to_numpy(), b.to_numpy())
    if pv >= p["alpha"]:
        return None
    B = float(b.median())
    sigma = max(1.4826 * float((b - B).abs().median()), p["floor_frac"] * abs(B))
    E0 = float(a.median()) - B
    if E0 <= p["min_excess_frac"] * abs(B):
        return None
    w = x.iloc[-p["onset_nights"]:]
    c = np.concatenate([[0.0], np.cumsum(w.to_numpy() - (B + E0 / 2))])
    i = min(int(np.argmin(c)), len(w) - 1)
    E = float(w.iloc[i:].median()) - B
    return NightOpening(D, w.index[i], B, sigma, E if E > 0 else E0, pv)


def day15_triggers(frames: pd.DataFrame, after: pd.Timestamp | None, k: int) -> list[Trigger]:
    """≥ k consecutive frames with (value − normal)/σ above the rule's z (column `hit`). Frames inside op logs, supply
    losses or data faults (evaluable = False) break the run."""
    a = (frames["hit"] & frames["evaluable"]).to_numpy(dtype=bool).copy()
    idx = frames.index
    if after is not None:
        a &= idx > after
    d = np.diff(np.concatenate([[0], a.astype(int), [0]]))
    return [Trigger("DAY15_K4M4", "DAY15", idx[i], idx[i + k - 1], idx[j - 1])
            for i, j in zip(np.flatnonzero(d == 1), np.flatnonzero(d == -1)) if j - i >= k]


def night_trend(x: np.ndarray, sigma: float, E: float, p: dict) -> str:
    """Theil–Sen slope per 7 nights; needs ≥ min_nights, Kendall p < alpha and a change ≥ max(σ, frac·E)."""
    if len(x) < p["min_nights"]:
        return "STABLE"
    t = np.arange(len(x))
    pv = kendalltau(t, x).pvalue
    if not pv < p["alpha"]:
        return "STABLE"
    i, j = np.triu_indices(len(x), 1)
    slope7 = 7 * float(np.median((x[j] - x[i]) / (j - i)))
    big = max(sigma, p["min_change_frac"] * E)
    return "RISING" if slope7 > big else "FALLING" if slope7 < -big else "STABLE"
