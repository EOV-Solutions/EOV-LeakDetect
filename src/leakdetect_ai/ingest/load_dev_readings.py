"""DEV ONLY: fill app_dev.v_ai_readings from pulled eKMap JSON (+ logger CSV where eKMap lacks a parameter).

Raw samples (5–15 min) → mean per 15-min frame. Missing frames get no row (never 0).

received_at (contract §3.1: "lúc app nhận"), which replay uses to show each run only what was known then:
  live (default): frame start + 20 min (frame end + one 5-min pull), i.e. what BE job 1 (eKMap pull every 5 min) would have stored. Used for
                  the logger CSV flow of 70401 too, as a stand-in for a feed eKMap does not have.
  pulled:         the real moment we pulled the JSON / exported the CSV (everything arrives late at once).
"""
import argparse
import csv
import glob
import json
from datetime import datetime, timezone

import pandas as pd

from leakdetect_ai.db import app_schema, connect
from leakdetect_ai.settings import DATA, config

COLS = ["flow_m3h", "flow_rev_m3h", "pressure"]
LOGGER_COLS = {"Q+": "flow_m3h", "Q-": "flow_rev_m3h", "P": "pressure"}


def ekgis_frames(raw_dir: str) -> tuple[pd.DataFrame, datetime]:
    params = config("sources")["ekgis"]["parameters"]
    series, pulled = {}, []
    for pkey, col in params.items():
        j = json.loads((DATA / "raw" / "ekgis" / raw_dir / f"{pkey.replace(' ', '_')}.json").read_text())
        pulled.append(datetime.fromisoformat(j["pulled_at"]))
        if j["rows"]:  # "Z" is VN local time
            s = pd.Series([r["value"] for r in j["rows"]], index=pd.to_datetime([r["time"][:19] for r in j["rows"]]))
            series[col] = s[~s.index.duplicated()].sort_index().resample("15min").mean()
    return pd.DataFrame(series), max(pulled)


def logger_frames(pattern: str) -> tuple[pd.DataFrame, datetime]:
    parts = []
    files = sorted(glob.glob(str(DATA / "raw" / "logger" / pattern)))
    for f in files:  # header order differs by file; rows with missing cells are skipped
        rows = list(csv.reader(open(f, encoding="utf-8-sig")))
        head = [c.split("(")[0].strip() for c in rows[0]]
        df = pd.DataFrame([r for r in rows[1:] if len(r) == len(head)], columns=head)
        df.index = pd.to_datetime(df["Thời gian"].str.strip(), format="%d/%m/%Y %H:%M")
        parts.append(df[[c for c in LOGGER_COLS if c in df]].astype(float).rename(columns=LOGGER_COLS))
    df = pd.concat(parts)
    df = df[~df.index.duplicated()].sort_index().resample("15min").mean()
    exported = datetime.fromtimestamp(max(glob.os.path.getmtime(f) for f in files), timezone.utc)
    return df, exported


LIVE_LAG = pd.Timedelta("20min")   # 15-min frame + one 5-min pull


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--received", choices=["live", "pulled"], default="live")
    a = ap.parse_args()
    src = config("sources")
    company = src["company_id"]
    schema = app_schema()
    with connect() as con, con.cursor() as cur:
        cur.execute(f"DELETE FROM {schema}.v_ai_readings WHERE company_id = %s", (company,))
        for code, m in src["meters"].items():
            df, received = ekgis_frames(m["raw_dir"])
            source = "ekgis_api"
            if m.get("logger_csv_glob"):  # flow only in logger files: one row per frame, flow from logger
                lg, lg_received = logger_frames(m["logger_csv_glob"])
                df = df.drop(columns=[c for c in ("flow_m3h", "flow_rev_m3h") if c in df])
                df = df.join(lg[["flow_m3h", "flow_rev_m3h"]], how="outer")
                received, source = max(received, lg_received), "ekgis_api+logger_csv"
            df = df.dropna(how="all")
            rows = [(company, code, ts.tz_localize("Asia/Ho_Chi_Minh").to_pydatetime(),
                     *[None if pd.isna(r.get(c)) else float(r.get(c)) for c in COLS],
                     received if a.received == "pulled" else (ts + LIVE_LAG).tz_localize("Asia/Ho_Chi_Minh").to_pydatetime(),
                     source)
                    for ts, r in df.iterrows()]
            cur.executemany(
                f"INSERT INTO {schema}.v_ai_readings (company_id, meter_code, measured_at, flow_m3h, flow_rev_m3h,"
                f" pressure, received_at, source) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)", rows)
            print(f"{code} {source:20s} {len(rows):6d} frames  {df.index.min()} → {df.index.max()}")


if __name__ == "__main__":
    main()
