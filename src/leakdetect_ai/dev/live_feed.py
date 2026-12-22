"""DEV stand-in for BE jobs 1+2 while the app's BE does not exist: every 5 min pull the last hours from eKMap,
append new/changed 15-min frames to app_dev.v_ai_readings (received_at = now), then notify the AI service.

  python -m leakdetect_ai.dev.live_feed [--service http://127.0.0.1:8090] [--once]

The eKMap feed for Hà Nội stopped on 17/12/2026 ~01:00; this keeps polling and notifies only when there are
frames. With the real app, delete this: BE does the pulling and calls POST /ai/v1/notify itself.
"""
from __future__ import annotations

import argparse
import json
import logging
import time
import urllib.request
from datetime import datetime, timedelta, timezone

import pandas as pd

from leakdetect_ai.db import app_schema, connect
from leakdetect_ai.ingest.ekgis_client import history
from leakdetect_ai.settings import config, env
from leakdetect_ai.vn_time import TZ, aware

log = logging.getLogger("leakdetect_ai.dev.live_feed")
COLS = ["flow_m3h", "flow_rev_m3h", "pressure"]
LOOKBACK = timedelta(hours=3)


def pull_frames(now: datetime) -> pd.DataFrame:
    """Last LOOKBACK of every meter, as 15-min means (eKMap "Z" times are VN local)."""
    src = config("sources")
    out = []
    start = (now - LOOKBACK).replace(tzinfo=timezone.utc)      # the API's clock is VN local labelled Z
    end = now.replace(tzinfo=timezone.utc)
    for code, m in src["meters"].items():
        cols = {}
        for pkey, col in src["ekgis"]["parameters"].items():
            rows = history(m["device_id"], pkey, start, end)
            if rows:
                s = pd.Series([r["value"] for r in rows], index=pd.to_datetime([r["time"][:19] for r in rows]))
                cols[col] = s[~s.index.duplicated()].sort_index().resample("15min").mean()
        if cols:
            df = pd.DataFrame(cols).dropna(how="all")
            df["meter_code"] = code
            out.append(df)
    return pd.concat(out) if out else pd.DataFrame()


def store(frames: pd.DataFrame, company: str, received: datetime, now: datetime) -> pd.Timestamp | None:
    """Append frames that are new or changed (the source table is append-only). Returns the newest finished frame."""
    s = app_schema()
    last_done = pd.Timestamp(now).floor("15min") - pd.Timedelta("15min")
    newest = None
    with connect() as con:
        for ts, r in frames.iterrows():
            if ts > last_done:
                continue                       # frame not finished yet
            vals = [None if c not in r or pd.isna(r[c]) else float(r[c]) for c in COLS]
            old = con.execute(f"SELECT flow_m3h, flow_rev_m3h, pressure FROM {s}.v_ai_readings WHERE company_id = %s"
                              f" AND meter_code = %s AND measured_at = %s ORDER BY received_at DESC LIMIT 1",
                              (company, r["meter_code"], aware(ts))).fetchone()
            if old is None or [None if x is None else round(x, 6) for x in old] != [None if x is None else round(x, 6) for x in vals]:
                con.execute(f"INSERT INTO {s}.v_ai_readings (company_id, meter_code, measured_at, flow_m3h, flow_rev_m3h,"
                            f" pressure, received_at, source) VALUES (%s,%s,%s,%s,%s,%s,%s,'ekgis_live')",
                            (company, r["meter_code"], aware(ts), *vals, received))
            newest = ts if newest is None or ts > newest else newest
    return newest


def notify(service: str, company: str, data_until: pd.Timestamp) -> dict:
    body = json.dumps({"company_id": company, "data_until": aware(data_until).isoformat(),
                       "sent_at": datetime.now(TZ).isoformat()}).encode()
    req = urllib.request.Request(f"{service}/ai/v1/notify", data=body, method="POST",
                                 headers={"Content-Type": "application/json", "X-API-KEY": env("AI_API_KEY", "")})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.load(r)


def tick(service: str, company: str) -> None:
    now = datetime.now(TZ).replace(tzinfo=None)
    frames = pull_frames(now)
    if frames.empty:
        log.info("eKMap returned nothing for the last %s", LOOKBACK)
        return
    newest = store(frames, company, datetime.now(TZ), now)
    if newest is not None:
        log.info("stored up to %s → notify %s", newest, notify(service, company, newest))


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    ap = argparse.ArgumentParser()
    ap.add_argument("--service", default=f"http://127.0.0.1:{env('AI_SERVICE_PORT', '8090')}")
    ap.add_argument("--every-s", type=int, default=300)
    ap.add_argument("--once", action="store_true")
    a = ap.parse_args()
    company = config("sources")["company_id"]
    while True:
        try:
            tick(a.service, company)
        except Exception:
            log.exception("live tick failed")
        if a.once:
            return
        time.sleep(a.every_s)


if __name__ == "__main__":
    main()
