"""Read the app's 4 views (contract §3) exactly as they were known at `as_of` (live runs: known by now).

readings: latest row per (meter, frame) with received_at ≤ as_of.
op logs: latest version per (op_log, dma) with recorded_at ≤ as_of, only once start_at ≤ as_of.
meter→DMA: rows with valid_from ≤ as_of (valid_to after as_of or open), monitored only.
closures: rows with updated_at ≤ as_of (the view has one row per alert, its current state).
"""
from __future__ import annotations

import pandas as pd

from leakdetect_ai.db import app_schema
from leakdetect_ai.vn_time import aware, naive_col


def _df(con, sql: str, params: tuple) -> pd.DataFrame:
    cur = con.execute(sql, params)
    return pd.DataFrame(cur.fetchall(), columns=[d.name for d in cur.description])


def readings(con, company: str, since, until, as_of, replay_lag=None) -> pd.DataFrame:
    """replay_lag (replay only): history loaded in bulk carries the load time as received_at; count such a
    reading as received at frame start + replay_lag. Live runs always use the real received_at."""
    s = app_schema()
    lag = pd.Timedelta(replay_lag).to_pytimedelta() if replay_lag is not None else None
    rec = "received_at" if lag is None else "LEAST(received_at, measured_at + %s)"
    la = () if lag is None else (lag,)
    df = _df(con, f"""
        SELECT DISTINCT ON (meter_code, measured_at) meter_code, measured_at, flow_m3h::float8 AS flow_m3h,
               flow_rev_m3h::float8 AS flow_rev_m3h, pressure::float8 AS pressure,
               {rec} AS received_at
        FROM {s}.v_ai_readings r
        WHERE company_id = %s AND measured_at >= %s AND measured_at <= %s AND {rec} <= %s
        ORDER BY meter_code, measured_at, r.received_at DESC""",
             (*la, company, aware(since), aware(until), *la, aware(as_of)))
    if df.empty:
        return pd.DataFrame(columns=["meter_code", "measured_at", "flow_m3h", "flow_rev_m3h", "pressure", "received_at"])
    for c in ("measured_at", "received_at"):
        df[c] = naive_col(df[c])
    for c in ("flow_m3h", "flow_rev_m3h", "pressure"):
        df[c] = df[c].astype(float)
    return df


def meter_dma(con, company: str, as_of) -> pd.DataFrame:
    s = app_schema()
    df = _df(con, f"""
        SELECT meter_code, dma_id::text AS dma_id, dma_name, sign, valid_from, valid_to
        FROM {s}.v_ai_meter_dma
        WHERE company_id = %s AND monitored AND valid_from <= %s AND (valid_to IS NULL OR valid_to > %s)""",
             (company, aware(as_of), aware(as_of)))
    if not df.empty:
        df["valid_from"] = naive_col(df["valid_from"])
    return df


def op_logs(con, company: str, as_of, known_at) -> pd.DataFrame:
    """Recorded by known_at and started by as_of. Latest known version per (op_log, dma). Cancelled ones are kept (flag) so retractions can be undone."""
    s = app_schema()
    df = _df(con, f"""
        SELECT DISTINCT ON (op_log_id, dma_id) op_log_id::text AS op_log_id, version, dma_id::text AS dma_id,
               meter_code, op_type, start_at, end_at, recorded_at, cancelled
        FROM {s}.v_ai_op_logs
        WHERE company_id = %s AND recorded_at <= %s AND start_at <= %s
        ORDER BY op_log_id, dma_id, version DESC""", (company, aware(known_at), aware(as_of)))
    if df.empty:
        return pd.DataFrame(columns=["op_log_id", "version", "dma_id", "meter_code", "op_type", "start_at", "end_at",
                                     "recorded_at", "cancelled"])
    for c in ("start_at", "end_at", "recorded_at"):
        df[c] = naive_col(df[c])
    return df


def closures(con, company: str, as_of) -> pd.DataFrame:
    s = app_schema()
    df = _df(con, f"""
        SELECT alert_id::text AS alert_id, dma_id::text AS dma_id, event_codes, repaired_at, closed_at, close_reason,
               closed_while_ai_open, updated_at
        FROM {s}.v_ai_closures WHERE company_id = %s AND updated_at <= %s""", (company, aware(as_of)))
    for c in ("repaired_at", "closed_at", "updated_at"):
        if not df.empty:
            df[c] = naive_col(df[c])
    return df
