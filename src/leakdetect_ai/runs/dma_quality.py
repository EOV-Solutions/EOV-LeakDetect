"""Is the flow of each DMA good enough to look for leaks? Read-only; run when a site or a DMA is added.

  python -m leakdetect_ai.runs.dma_quality [company_id]        exit code 1 if any DMA fails
Three checks on the net flow of the last WINDOW_DAYS, op logs / supply losses / data faults left out. They only advise: a big
leak also moves the night level, and an outage also empties nights, so a live run never drops an event because of them.
"""
from __future__ import annotations

import sys

import numpy as np
import pandas as pd

from leakdetect_ai.db import app_schema, connect
from leakdetect_ai.detection.method_spec import PARAMS
from leakdetect_ai.detection.series_engine import DAY, mask
from leakdetect_ai.runs.run_pipeline import analyse_flow
from leakdetect_ai.settings import config
from leakdetect_ai.vn_time import FRAME, naive

WINDOW_DAYS = 60
MIN_NIGHTS = 20              # fewer usable nights: too early to say
NIGHT_COVERAGE = 0.85        # nights with ≥ 14 of 16 frames
NEGATIVE_HOURS, NEGATIVE_M3H = 0.01, -0.5     # more: a meter with the wrong sign, or one missing from the DMA
LEVEL_CHANGE = 0.60          # range of the 14-night median ÷ median night


def quality(values: pd.Series, excluded: np.ndarray, night: dict) -> dict:
    """values: 15-min net flow of whole days. Judged from the first full night on: a logger just installed may write only
    some of the frames for weeks."""
    v = values.where(~excluded)
    h = slice(night["start_hour"] * 4, night["end_hour"] * 4)
    mat = v.to_numpy(float).reshape(-1, 96)[:, h]
    count = np.isfinite(mat).sum(axis=1)
    full = np.flatnonzero(count >= night["min_frames"])
    first = int(full[0]) if len(full) else 0
    mat, count, v = mat[first:], count[first:], v.iloc[first * 96:]
    judged = ~excluded.reshape(-1, 96)[first:, h].any(axis=1)
    ok = judged & (count >= night["min_frames"])
    nights = pd.Series([np.nanmedian(m) for m in mat[ok]], dtype=float)
    hourly = v.resample("1h").mean().dropna()
    level = nights.rolling(14, min_periods=10).median().dropna()
    mid = abs(nights.median()) if len(nights) else np.nan
    out = {"nights": int(ok.sum()), "coverage": ok.sum() / max(judged.sum(), 1),
           "negative": float((hourly < NEGATIVE_M3H).mean()) if len(hourly) else np.nan,
           "level_change": float((level.max() - level.min()) / max(mid, 1e-9)) if len(level) else np.nan}
    problems = []
    if out["coverage"] < NIGHT_COVERAGE:
        problems.append(f"chỉ {out['coverage']:.0%} số đêm có đủ số (cần {NIGHT_COVERAGE:.0%})")
    if out["negative"] > NEGATIVE_HOURS:
        problems.append(f"{out['negative']:.1%} số giờ bị âm (tối đa {NEGATIVE_HOURS:.0%}): xem lại chiều hoặc thiếu đồng hồ")
    if out["level_change"] > LEVEL_CHANGE:
        problems.append(f"mức đêm thay đổi {out['level_change']:.0%} (tối đa {LEVEL_CHANGE:.0%}): đổi cách cấp nước hoặc có rò lớn")
    out["problems"] = problems
    out["verdict"] = "KHÔNG ĐẠT" if problems else "CHƯA ĐỦ ĐÊM" if out["nights"] < MIN_NIGHTS else "ĐẠT"
    return out


def check(company: str, until=None) -> list[tuple[str, dict]]:
    """[(DMA name, quality)] up to `until` (default: the newest reading)."""
    if until is None:
        with connect() as con:
            until = con.execute(f"SELECT max(measured_at) FROM {app_schema()}.v_ai_readings WHERE company_id = %s",
                                (company,)).fetchone()[0]
        if until is None:
            return []
        until = naive(until)
    until = pd.Timestamp(until)
    end = until.normalize() + DAY if until == until.normalize() + DAY - FRAME else until.normalize()     # whole days only
    a = analyse_flow(company, end - FRAME, pd.Timestamp.now().floor("s"), WINDOW_DAYS)
    night = PARAMS["night"]
    out = []
    for dma, k in a["detect"].items():
        sd, v, ctx = a["series"][k]
        start = max(end - WINDOW_DAYS * DAY, sd.regime_start.normalize() + DAY)
        v = v[v.index >= start]
        if not v.notna().any():
            out.append((a["names"][dma], {"nights": 0, "coverage": 0.0, "negative": np.nan, "level_change": np.nan,
                                          "problems": ["không có số đo"], "verdict": "KHÔNG ĐẠT"}))
            continue
        out.append((a["names"][dma], quality(v, mask(v.index, ctx.eval_excluded), night)))
    return sorted(out, key=lambda x: x[0])


def _pct(x: float, digits: int = 0) -> str:
    return "chưa tính được" if np.isnan(x) else f"{x:.{digits}%}"


def main() -> int:
    rows = check(sys.argv[1] if len(sys.argv) > 1 else config("sources")["company_id"])
    for name, q in rows:
        print(f"{q['verdict']:12} {name}: {q['nights']} đêm, đủ số {_pct(q['coverage'])}, giờ âm {_pct(q['negative'], 1)}, "
              f"mức đêm thay đổi {_pct(q['level_change'])}" + "".join(f"\n{'':13}- {x}" for x in q["problems"]))
    return int(not rows or any(q["verdict"] == "KHÔNG ĐẠT" for _, q in rows))


if __name__ == "__main__":
    sys.exit(main())
