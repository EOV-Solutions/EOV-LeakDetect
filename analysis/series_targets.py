"""Series the AI analyses: net flow of every DMA, pressure of every meter, with the frames to leave out.

Input : readings + meter→DMA map from schema AI_APP_SCHEMA (via understand_data.load),
        config/known_events_dev.yaml (operations / supply events, stand-in for v_ai_op_logs).
Output: list of Target (name, quantity, 15-min series from the regime start, excluded mask, periods).
"""
from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import understand_data as u  # noqa: E402
from leakdetect_ai.settings import config  # noqa: E402

EVENTS = config("known_events_dev")
DENSE_FROM = pd.Timestamp(EVENTS["dense_from"])


@dataclass
class Target:
    name: str
    quantity: str            # flow | pressure
    x: pd.Series             # 15-min frames from regime day, NaN = no data
    excluded: pd.Series      # True = operations/supply event, not used to learn or score
    periods: list[dict]
    dense_from: pd.Timestamp  # first day with real 15-min samples in this regime

    @property
    def slug(self) -> str:
        return "".join(ch if ch.isalnum() else "_" for ch in self.name)[:40]


def _excluded(idx: pd.DatetimeIndex, meters: list[str]) -> pd.Series:
    m = pd.Series(False, index=idx)
    for e in EVENTS["events"]:
        if set(e["meters"]) & set(meters):
            m[(idx >= pd.Timestamp(e["start"])) & (idx < pd.Timestamp(e["end"]))] = True
    return m


def load_targets() -> list[Target]:
    r, m = u.load()
    ents = u.entities(r, m)
    meters_of = {f"ĐH {c} · {n}": [c] for c, n in m.drop_duplicates("meter_code")[["meter_code", "meter_name"]].values}
    for (_, dma), g in m.groupby(["dma_id", "dma_name"]):
        kind = "vào − ra" if (g["sign"] < 0).any() else "1 đồng hồ vào"
        meters_of[f"DMA {dma} ({kind})"] = list(g["meter_code"])
    per = EVENTS["periods"]
    out = []
    for name, (d, regime_start) in ents.items():
        q = "flow" if name.startswith("DMA") else "pressure"
        mets = meters_of[name]
        start = pd.Timestamp(regime_start)
        start = start.normalize() + pd.Timedelta("1D") if start != start.normalize() else start  # first whole day
        x = d[q][d.index >= start]
        if x.notna().sum() == 0:
            continue
        x = x.asfreq("15min")
        periods = per.get(mets[0], per["default"]) if len(set(mets)) == 1 else per["default"]
        out.append(Target(name, q, x, _excluded(x.index, mets), periods, max(DENSE_FROM, start)))
    return out
