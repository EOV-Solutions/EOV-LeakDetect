"""Flow or pressure by period of the day (ai.period_summary): the mean of each finished period against the normal band of that mean.

normal = mean of the 15-min normal line, so the table agrees with the chart. The band is narrower than the 15-min one: its σ
comes from how far the mean of the same period strayed from the normal line on each learned day (that day left out).
"""
from __future__ import annotations

from functools import lru_cache

import numpy as np
import pandas as pd

from leakdetect_ai.detection.normal_band import _nanmedian, _stack, shown, slot_labels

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


@lru_cache(maxsize=512)
def _mean_sigmas(raw: bytes, weekend: tuple, halfwidth: int, same_min: int, exact: bool, segs: tuple, min_coverage: float,
                 pool: tuple | None) -> tuple:
    errors, out = _day_errors(raw, weekend, halfwidth, same_min, exact), []
    for slot, n in segs:
        e = errors[:, (slot + np.arange(n)) % 96]
        e = e[np.isfinite(e).mean(axis=1) >= min_coverage]
        out.append(np.abs(np.nanmean(e, axis=1)) if len(e) >= 5 else np.array([]))
    if pool:                     # one σ for the segments of a group, ramped to the next group like the 15-min band
        out = [np.concatenate([e for e, g in zip(out, pool) if g == own]) for own in pool]
    sig = np.array([1.4826 * np.median(e) if len(e) else np.nan for e in out])
    return tuple(np.mean([np.roll(sig, o) for o in (-1, 0, 1)], axis=0) if pool else sig)


def mean_sigmas(band: dict, segs: list, p15: dict, exact: bool, min_coverage: float, pool: tuple | None = None) -> tuple:
    """σ of the mean of each period of `segments`; pool: group of each one, when a single one has too few days to tell. A period over midnight uses both its parts from the same calendar day."""
    mat, days = band["learned"]
    return _mean_sigmas(np.ascontiguousarray(mat, dtype=float).tobytes(), tuple(days.dayofweek >= 5), p15["slot_halfwidth"],
                        p15["same_day_type_min"], exact, tuple((a, n) for _, a, n in segs), min_coverage, pool)


def summarize(f: pd.DataFrame, profiles: dict, labels: np.ndarray, names: dict, data_until: pd.Timestamp, params: dict,
              exact: bool, why_excluded, quantity: str = "flow", pool: tuple | None = None) -> list[dict]:
    """f: 15-min frames of whole days (value, normal, evaluable, anomaly). why_excluded(start, end) → reason in Vietnamese."""
    p, out = params["period_summary"], []
    v, nm, ev, an = (f[c].to_numpy(dtype=t) for c, t in (("value", float), ("normal", float), ("evaluable", bool), ("anomaly", bool)))
    need = p["min_coverage"]
    segs = segments(labels)
    for D in sorted(set(f.index.normalize())):
        sigmas = mean_sigmas(profiles[D], segs, params["normal_15m"], exact, need, pool) if D in profiles else [np.nan] * len(segs)
        for (period, slot, n), sigma in zip(segs, sigmas):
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
            if line.sum() < need * n:
                sigma = np.nan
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


COARSE = {"1h": np.repeat(np.arange(24), 4), "1d": np.zeros(96, dtype=int)}
COARSE_LEN = {"1h": pd.Timedelta("1h"), "1d": pd.Timedelta("1D")}


def coarse(f: pd.DataFrame, profiles: dict, data_until: pd.Timestamp, params: dict, exact: bool, quantity: str, periods: list) -> dict:
    """grain → finished hours / days for ai.series, judged like the periods. index = start of the hour or day.
    An hour takes the σ of the hours of its period of the day."""
    out, of_hour = {}, tuple(slot_labels(periods)[2::4])
    for grain, labels in COARSE.items():
        rows = summarize(f, profiles, labels, dict.fromkeys(labels), data_until, params, exact, lambda a, b: None, quantity,
                         of_hour if grain == "1h" else None)
        d = pd.DataFrame(rows, columns=["period_start", "value", "normal", "lower", "upper", "status"]).set_index("period_start")
        d = d.astype(dict.fromkeys(["value", "normal", "lower", "upper"], float))
        d["anomaly"] = d.pop("status").isin(["HIGH", "LOW"])
        d["enough"] = d["value"].notna() & d["normal"].notna()
        out[grain] = d
    return out
