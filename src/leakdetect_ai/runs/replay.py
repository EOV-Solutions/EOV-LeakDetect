"""Replay the past as if live: one notify per 15-min mark, each run seeing only what was known by then
(readings by received_at, op logs by recorded_at, closures by updated_at).

  python -m leakdetect_ai.runs.replay --from "2026-11-26 00:00" --to "2026-12-16 23:45" [--reset]
  python -m leakdetect_ai.runs.replay --summary

Each mark T is notified with sent_at = T + 20 min (frame end + one 5-min pull), the run's "as of".
Run-finished goes to the real BE if BE_RUN_FINISHED_URL is set, else to the in-repo fake BE.
"""
from __future__ import annotations

import argparse
import logging
import time

import pandas as pd

from leakdetect_ai import admin
from leakdetect_ai.db import app_schema, connect
from leakdetect_ai.runs.run_coordinator import RunCoordinator
from leakdetect_ai.settings import config

log = logging.getLogger("leakdetect_ai.runs.replay")
NOTIFY_LAG = pd.Timedelta("20min")


def replay(company: str, start, end, every: str = "15min") -> RunCoordinator:
    co = RunCoordinator(company, background=False, as_of_from_sent_at=True, run_kwargs={"replay_lag": NOTIFY_LAG})
    marks = pd.date_range(pd.Timestamp(start), pd.Timestamp(end), freq=every)
    t0 = time.monotonic()
    for i, T in enumerate(marks):
        co.notify(T.tz_localize("Asia/Ho_Chi_Minh"), (T + NOTIFY_LAG).tz_localize("Asia/Ho_Chi_Minh"))
        co.drain()
        if i % 96 == 95 or i == len(marks) - 1:
            o = co.outcomes[-1]
            log.info("%s  %d/%d runs  last %.2fs  %s  elapsed %.0fs", T, i + 1, len(marks), o.seconds, o.status,
                     time.monotonic() - t0)
    return co


def summarize(company: str) -> None:
    with connect() as con:
        r = con.execute("SELECT count(*), count(*) FILTER (WHERE status = 'SUCCEEDED'),"
                        " count(*) FILTER (WHERE status = 'PARTIAL'), count(*) FILTER (WHERE status = 'FAILED'),"
                        " avg(extract(epoch FROM finished_at - started_at)), max(extract(epoch FROM finished_at - started_at))"
                        " FROM ai.run WHERE company_id = %s", (company,)).fetchone()
        print(f"runs {r[0]}  succeeded {r[1]}  partial {r[2]}  failed {r[3]}  avg {r[4] or 0:.2f}s  max {r[5] or 0:.2f}s")
        names = dict(con.execute(f"SELECT DISTINCT dma_id::text, dma_name FROM {app_schema()}.v_ai_meter_dma"
                                 " WHERE company_id = %s", (company,)).fetchall())
        rows = con.execute(
            "SELECT e.dma_id::text, e.event_code, e.kind, e.stream, e.status, e.started_at_est, e.detected_at,"
            " e.ended_at, e.excess_m3h, e.lost_m3, e.confidence, e.detected_by, e.note,"
            " (SELECT string_agg(change_reason, ',' ORDER BY version) FROM ai.event_version v"
            "   WHERE v.company_id = e.company_id AND v.event_code = e.event_code)"
            " FROM ai.v_event e WHERE e.company_id = %s ORDER BY e.dma_id, e.started_at_est", (company,)).fetchall()
        for x in rows:
            print(f"{names.get(x[0], x[0]):10s} {x[1]} {x[2]:10s} {x[3]:5s} {x[4]:15s} start {x[5]:%d/%m %H:%M}"
                  f" detect {x[6]:%d/%m %H:%M} end {x[7]:%d/%m %H:%M}" if x[7] else
                  f"{names.get(x[0], x[0]):10s} {x[1]} {x[2]:10s} {x[3]:5s} {x[4]:15s} start {x[5]:%d/%m %H:%M}"
                  f" detect {x[6]:%d/%m %H:%M} end -          ", end="")
            print(f"  excess {x[8]}  lost {x[9]}  {x[10]}  {','.join(x[11])}  [{x[13]}]  {x[12] or ''}")
        print(con.execute("SELECT dma_id, data_status, insufficient_reason FROM ai.dma_status WHERE company_id = %s",
                          (company,)).fetchall())


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    logging.getLogger("leakdetect_ai.coordinator").setLevel(logging.WARNING)
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="start", default="2026-11-26 00:00")
    ap.add_argument("--to", dest="end", default="2026-12-16 23:45")
    ap.add_argument("--every", default="15min", help="mark spacing (15min = live cadence)")
    ap.add_argument("--company", default=config("sources")["company_id"])
    ap.add_argument("--reset", action="store_true", help="empty schema ai (dev stub only) before replaying")
    ap.add_argument("--summary", action="store_true", help="only print the summary of what is in schema ai")
    a = ap.parse_args()
    if not a.summary:
        if a.reset:
            admin.reset_ai_dev()
        replay(a.company, a.start, a.end, a.every)
    summarize(a.company)


if __name__ == "__main__":
    main()
