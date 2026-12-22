"""Flow or pressure by period of the day (ai.period_summary): the mean of each finished period against the normal band of that mean.

normal = mean of the 15-min normal line, so the table agrees with the chart. The band is narrower than the 15-min one: its σ
comes from how far the mean of the same period strayed from the normal line on each learned day (that day left out).
"""
from __future__ import annotations

from functools import lru_cache

import numpy as np
import pandas as pd

from leakdetect_ai.detection.normal_band import _nanmedian, _stack, shown

FRAME = pd.Timedelta("15min")


def segments(labels: np.ndarray) -> list[tuple[str, int, int]]:
    """96 slot labels → [(period, first slot, number of slots)]; a period may run over midnight."""
    starts = [i for i in range(96) if labels[i] != labels[i - 1]] or [0]
    return [(labels[a], a, (b - a) % 96 or 96) for a, b in zip(starts, starts[1:] + starts[:1])]


@lru_cache(maxsize=256)      # the learned days of a day are the same in every run of that day
def _day_errors(raw: bytes, weekend: tuple, halfwidth: int, same_min: int, exact: bool) -> np.ndarray:
    """days × 96: each learned day minus the normal line made from the other days of its type."""
    a = np.frombuffer(raw).reshape(-1, 96)
    we, st = np.array(weekend), _stack(a, 0 if exact else halfwidth)
    out = np.full(a.shape, np.nan)
    for i in range(len(a)):
        same = we == we[i]
        pick = np.ones(len(a), bool) if exact or same.sum() < same_min else same
        pick[i] = False
        out[i] = a[i] - _nanmedian(st[pick].transpose(1, 0, 2).reshape(96, -1), axis=1)
    return out


def mean_sigma(band: dict, slots: np.ndarray, p15: dict, exact: bool, min_coverage: float) -> float:
    """σ of the period mean. A period over midnight uses both its parts from the same calendar day."""
    mat, days = band["learned"]
    e = _day_errors(np.ascontiguousarray(mat, dtype=float).tobytes(), tuple(days.dayofweek >= 5), p15["slot_halfwidth"],
                    p15["same_day_type_min"], exact)[:, slots]
    e = e[np.isfinite(e).mean(axis=1) >= min_coverage]
    return float(1.4826 * np.median(np.abs(np.nanmean(e, axis=1)))) if len(e) >= 5 else np.nan


def summarize(f: pd.DataFrame, profiles: dict, labels: np.ndarray, names: dict, data_until: pd.Timestamp, params: dict,
              exact: bool, why_excluded, quantity: str = "flow") -> list[dict]:
    """f: 15-min frames of whole days (value, normal, evaluable, anomaly). why_excluded(start, end) → reason in Vietnamese."""
    p, out = params["period_summary"], []
    v, nm, ev, an = (f[c].to_numpy(dtype=t) for c, t in (("value", float), ("normal", float), ("evaluable", bool), ("anomaly", bool)))
    need = p["min_coverage"]
    for D in sorted(set(f.index.normalize())):
        for period, slot, n in segments(labels):
            start, end = D + slot * FRAME, D + (slot + n) * FRAME
            if end > data_until + FRAME:
                continue
            w = slice(*f.index.searchsorted([start, end]))
            has, line, use = ~np.isnan(v[w]), ~np.isnan(nm[w]), ev[w]
            r = {"period": period, "period_name": names[period], "period_start": start, "period_end": end, "normal": None,
                 "lower": None, "upper": None, "value": None, "deviation_pct": None, "note": None,
                 "anomaly_minutes": int(an[w].sum()) * 15, "status": "INSUFFICIENT"}
            out.append(r)
            enough = has.sum() >= need * n
            sigma = np.nan
            if line.sum() >= need * n and D in profiles:
                sigma = mean_sigma(profiles[D], (slot + np.arange(n)) % 96, params["normal_15m"], exact, need)
            excluded = (has & ~use).sum() > (1 - need) * n
            pick = line & (has if enough else True) & (use if enough and not excluded else True)
            if np.isfinite(sigma):
                r["normal"] = float(nm[w][pick].mean())
                half = p["z"][quantity] * max(sigma, p["floor_frac"] * abs(r["normal"]))
                r["lower"], r["upper"] = max(shown(r["normal"] - half), profiles[D]["least"]), shown(r["normal"] + half)
            if not enough:
                continue
            r["value"] = float(v[w][pick if r["normal"] is not None else has].mean())
            if excluded:
                r["status"], r["note"] = "EXCLUDED", why_excluded(start, end)
            elif r["normal"] is not None:
                if abs(r["normal"]) > 1e-6:
                    r["deviation_pct"] = 100 * (r["value"] - r["normal"]) / abs(r["normal"])
                r["status"] = "HIGH" if shown(r["value"]) > r["upper"] else "LOW" if shown(r["value"]) < r["lower"] else "NORMAL"
    return out
