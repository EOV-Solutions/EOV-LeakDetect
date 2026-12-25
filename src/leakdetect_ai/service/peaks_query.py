"""Reads what GET /ai/v1/peaks needs and answers in the shape agreed with the app (docs/app/TRA-LOI-3-DE-NGHI-24-12.md)."""
from __future__ import annotations

import pandas as pd

from leakdetect_ai.db import app_schema, connect
from leakdetect_ai.detection.method_spec import PARAMS, for_site
from leakdetect_ai.detection.peaks import DAY, NAMES, find_peaks
from leakdetect_ai.detection.series_engine import SeriesDef, SeriesKey, frame_values
from leakdetect_ai.runs import app_views
from leakdetect_ai.vn_time import FRAME, aware, naive


def _whole_day(t: pd.Timestamp) -> pd.Timestamp:
    return t.normalize() if t == t.normalize() else t.normalize() + DAY


def peaks(company: str, meter: str | None, dma: str | None, since, until) -> dict | None:
    """None: the company has no such meter or DMA."""
    a, b = naive(since), naive(until)
    first, last = a.normalize() - DAY, (b - FRAME).normalize() + DAY      # a peak may cross midnight
    now = pd.Timestamp.now(tz="Asia/Ho_Chi_Minh")
    s, col, val = app_schema(), *(("meter_code", meter) if meter else ("dma_id::text", dma))
    with connect() as con:
        # monitored or not: the app may show a meter the AI does not analyse
        rows = con.execute(f"SELECT meter_code, sign, valid_from, valid_to FROM {s}.v_ai_meter_dma WHERE company_id = %s"
                           f" AND {col} = %s AND valid_from <= now()", (company, val)).fetchall()
        if not rows:
            return None
        rd = app_views.readings(con, company, first - DAY, last + DAY - FRAME, now)
        data_until = con.execute(f"SELECT max(measured_at) FROM {s}.v_ai_readings WHERE company_id = %s", (company,)).fetchone()[0]
    idx = pd.date_range(first - DAY, last + DAY - FRAME, freq="15min")
    if meter:
        parts = [([(meter, 1)], idx[0], None)]
    else:                                      # one part per set of meters the DMA has had
        cuts = sorted({naive(r[2]) for r in rows} | {naive(r[3]) for r in rows if r[3] is not None})
        parts = [([(m, int(g)) for m, g, f, t in rows if naive(f) <= c and (t is None or naive(t) > c)], c, n)
                 for c, n in zip(cuts, [*cuts[1:], None])]
    v = pd.Series(float("nan"), index=idx)
    for meters, c, n in parts:
        if meters:
            sd = SeriesDef(SeriesKey(None, "x", "flow"), c, meters)
            w = (idx >= c) & ((idx < n) if n is not None else True)
            v[w] = frame_values(rd, [sd], idx)[sd.key][w]
    p = for_site(PARAMS, company)
    codes = {m for m, _ in parts[-1][0]}
    code = next(iter(codes)) if len(codes) == 1 else None
    schedule = p["profile_periods"][code] if code in p["normal_15m"]["exact_slot_meters"] else None
    found, skipped = find_peaks(v, naive(data_until).floor("15min") if data_until else idx[0], schedule)

    born = _whole_day(parts[0][1])
    skipped = {D: "DMA chưa hoạt động" if D < born else why for D, why in skipped.items()}

    def iso(t):
        return aware(t).isoformat()
    return {"meter_code": meter, "dma_id": dma, "from": iso(a), "to": iso(b),
            "peaks": [{"from": iso(x["start"]), "to": iso(x["end"]), "code": x["code"], "label": NAMES[x["code"]]}
                      for x in found if x["end"] > a and x["start"] < b],
            "skipped": [{"date": f"{D:%Y-%m-%d}", "reason": why} for D, why in skipped.items() if a.normalize() <= D < b]}
