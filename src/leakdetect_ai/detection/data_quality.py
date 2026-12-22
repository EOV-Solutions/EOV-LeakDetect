"""Data faults per meter and supply-pressure losses (bước 3.3; parameters in ai.method "data_rules").

Values come on a full 15-min index of whole days (NaN = no reading). Every detector of day D compares with the
meter's own past days (≥ 90 % of the frames present) and stays off until there are `history_min_days` of them.
"""
from __future__ import annotations

import warnings
from dataclasses import dataclass

import numpy as np
import pandas as pd

FRAME = pd.Timedelta("15min")
PRIORITY = ("P_ALONE", "ZERO", "STUCK", "NEGATIVE", "SPIKE")


@dataclass(frozen=True)
class Fault:
    meter_code: str
    kind: str                 # GAP | STUCK | ZERO | SPIKE | NEGATIVE | P_ALONE
    start: pd.Timestamp
    end: pd.Timestamp         # exclusive; for an ongoing fault = data_until + 15 min
    ongoing: bool
    quantity: str = "flow"


@dataclass
class History:
    """What the meter's own past says about each frame."""
    slot_med: np.ndarray      # median of the same slot over the past 7 days
    sig_diff: np.ndarray      # σ of frame-to-frame changes over the past 7 days
    active: np.ndarray        # enough past days to judge
    run: np.ndarray           # length of the run of identical values ending here
    limit: np.ndarray         # STUCK when run ≥ limit


def _runs(flag: np.ndarray) -> list[tuple[int, int]]:
    """[start, end) index runs where flag is True."""
    d = np.diff(np.concatenate([[0], flag.astype(int), [0]]))
    return list(zip(np.flatnonzero(d == 1), np.flatnonzero(d == -1)))


def _run_length(v: np.ndarray) -> np.ndarray:
    same = np.concatenate([[False], v[1:] == v[:-1]])          # NaN == NaN is False: a gap breaks the run
    i = np.arange(len(v))
    start = np.maximum.accumulate(np.where(same, 0, i))
    return np.where(np.isnan(v), 0, i - start + 1)


def history(v: np.ndarray, p: dict) -> History:
    n = len(v) // 96
    mat = v.reshape(n, 96)
    valid = (~np.isnan(mat)).sum(axis=1) >= p["history_day_coverage"] * 96
    past7 = pd.DataFrame(np.where(valid[:, None], mat, np.nan)).shift(1).rolling(7, min_periods=3).median().to_numpy()
    diff = np.concatenate([[np.nan], np.diff(v)]).reshape(n, 96)
    run = _run_length(v)
    day_run = run.reshape(n, 96).max(axis=1)
    sig, active, limit = np.full(n, np.nan), np.zeros(n, bool), np.full(n, 10 ** 6)
    own = np.zeros(n, dtype=int)                                # longest normal run of each day
    for d in range(n):
        w = slice(max(0, d - 28), d)
        active[d] = valid[w].sum() >= p["history_min_days"]
        if active[d]:
            limit[d] = max(p["stuck_min_frames"], int(own[w][valid[w]].max(initial=0)) + 2)
        own[d] = min(day_run[d], max(limit[d] - 2, 1)) if active[d] else day_run[d]   # a stuck day must not raise the limit
        dd = diff[max(0, d - 7):d][valid[max(0, d - 7):d]].ravel()
        dd = dd[~np.isnan(dd)]
        if len(dd) > 50:
            sig[d] = 1.4826 * np.median(np.abs(dd - np.median(dd)))
    return History(past7.ravel(), np.repeat(sig, 96), np.repeat(active, 96), run, np.repeat(limit, 96))


def _stuck(h: History) -> np.ndarray:
    out = np.zeros(len(h.run), dtype=bool)
    for i in np.flatnonzero(h.active & (h.run >= h.limit)):
        out[i - h.run[i] + 1:i + 1] = True                      # from the first repeat of the run
    return out


def _collect(code, quantity, flags: dict[str, np.ndarray], idx, n: int) -> list[Fault]:
    """Overlapping flags of one meter → one fault, named by the highest-priority detector."""
    any_ = np.zeros(n, dtype=bool)
    for f in flags.values():
        any_ |= f
    return [Fault(code, next(k for k in PRIORITY if k in flags and flags[k][a:b].any()), idx[a], idx[b - 1] + FRAME,
                  b == n, quantity) for a, b in _runs(any_)]


def flow_faults(code: str, flow: pd.Series, one_way: bool, p: dict, data_until: pd.Timestamp,
                explained: np.ndarray) -> list[Fault]:
    """explained: frames inside op logs / supply losses; only GAP is looked for there."""
    idx, v = flow.index, flow.to_numpy(dtype=float)
    n = int(idx.searchsorted(data_until, side="right"))
    if np.isnan(v[:n]).all():
        return []
    h = history(v, p)
    nxt = np.concatenate([v[1:], [np.nan]])
    before = np.vstack([np.concatenate([[np.nan, np.nan], v[:-2]]), np.concatenate([[np.nan], v[:-1]])])
    with warnings.catch_warnings(), np.errstate(invalid="ignore"):
        warnings.simplefilter("ignore", RuntimeWarning)
        level = np.nanmean(before, axis=0)
        ref = np.nanmedian(np.vstack([before, nxt]), axis=0)
        dev = np.abs(v - ref)
        # the next frame must be back near the old level: the first frame of a real burst is not a spike
        spike = ((dev > p["spike_c"] * h.sig_diff) & (dev > p["spike_frac"] * np.abs(ref)) & (dev > p["spike_min_m3h"])
                 & (np.abs(v - h.slot_med) > 0.3 * np.abs(h.slot_med)) & (np.abs(nxt - level) < 0.5 * np.abs(v - level)))
        zero = (v <= p["zero_frac"] * h.slot_med) & (h.slot_med >= p["zero_min_m3h"])
        negative = (v < p["negative_tolerance"]) if one_way else np.zeros(len(v), bool)
    long_zero = np.zeros(len(v), dtype=bool)
    for a, b in _runs(zero):
        long_zero[a:b] = b - a >= 2
    flags = {"ZERO": long_zero & h.active, "STUCK": _stuck(h), "NEGATIVE": negative, "SPIKE": spike & h.active}
    out = _collect(code, "flow", {k: (f & ~explained)[:n] for k, f in flags.items()}, idx, n)
    first = int(np.flatnonzero(~np.isnan(v))[0])
    for a, b in _runs(np.isnan(v[:n])):
        if a > first and b - a >= p["gap_frames"] and h.active[a]:
            out.append(Fault(code, "GAP", idx[a], idx[b - 1] + FRAME, b == n))
    return out


def pressure_low(p_values: dict[str, pd.Series], p: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Per meter: pressure < low_frac of its slot median of the past 7 days; and whether it can be judged."""
    low, ok = {}, {}
    for m, s in p_values.items():
        v, med = s.to_numpy(dtype=float), history(s.to_numpy(dtype=float), p).slot_med
        with np.errstate(invalid="ignore"):
            ok[m] = ~np.isnan(v) & (med >= p["pressure_min_m"])
            low[m] = ok[m] & (v < p["pressure_low_frac"] * med)
    idx = next(iter(p_values.values())).index
    return pd.DataFrame(low, index=idx), pd.DataFrame(ok, index=idx)


def common_mode(low: pd.DataFrame, ok: pd.DataFrame) -> np.ndarray:
    """≥ 2 meters, and at least half of those that can be judged, low in the same frame: the supply, not a burst."""
    n = low.sum(axis=1).to_numpy()
    return (n >= 2) & (n >= np.ceil(ok.sum(axis=1).to_numpy() / 2))


def supply_losses(common: np.ndarray, idx: pd.DatetimeIndex, data_until: pd.Timestamp, p: dict) -> list[tuple]:
    """[(start, end, ongoing)]: ≥ 2 common-low frames; stretches closer than the tail are one event; the tail covers
    the refill surge after the pressure is back."""
    tail = p["supply_tail_frames"]
    n = int(idx.searchsorted(data_until, side="right"))
    out: list[list[int]] = []
    for a, b in _runs(common[:n]):
        if b - a < 2:
            continue
        if out and a <= out[-1][1] + tail:
            out[-1][1] = b
        else:
            out.append([a, b])
    return [(idx[a], idx[b - 1] + FRAME * (tail + 1), b + tail > n) for a, b in out]


def pressure_faults(code: str, pressure: pd.Series, low: pd.DataFrame, ok: pd.DataFrame, flow_high: np.ndarray, p: dict,
                    data_until: pd.Timestamp, explained: np.ndarray) -> list[Fault]:
    """STUCK, and P_ALONE: this meter's pressure is low while the others of its network are normal and its own flow is
    not high (a high flow with a low pressure is a burst, not a sensor fault)."""
    idx = pressure.index
    n = int(idx.searchsorted(data_until, side="right"))
    others = [m for m in low if m != code]
    alone = np.zeros(len(idx), dtype=bool)
    if others and code in low:
        fine = ok[others].any(axis=1).to_numpy() & ~low[others].any(axis=1).to_numpy()
        for a, b in _runs(low[code].to_numpy() & fine & ~flow_high):
            alone[a:b] = b - a >= 2
    flags = {"P_ALONE": alone, "STUCK": _stuck(history(pressure.to_numpy(dtype=float), p))}
    return _collect(code, "pressure", {k: (f & ~explained)[:n] for k, f in flags.items()}, idx, n)
