"""One analysis run (contract §2.3, §4): read the app views as known at `as_of`, recompute the last
`recheck_days` of every series, advance event lifecycles, and write series, dma_status, event versions,
seq and the final run status in ONE transaction. A failed run writes no event (status FAILED, seq only)."""
from __future__ import annotations

import json
import logging
import re
import time
import traceback
from dataclasses import dataclass

import numpy as np
import pandas as pd

from leakdetect_ai.runs import app_views
from leakdetect_ai.detection.data_quality import common_mode, flow_faults, pressure_faults, pressure_low, supply_losses
from leakdetect_ai.db import connect
from leakdetect_ai.detection.event_lifecycle import OPEN, DmaInput, Lifecycle
from leakdetect_ai.detection.method_spec import PARAMS, ensure_current, for_site
from leakdetect_ai.detection.normal_band import hhmm_slot, slot_labels
from leakdetect_ai.detection.period_summary import COARSE_LEN, coarse, summarize
from leakdetect_ai.detection.series_engine import DAY, LearnCtx, SeriesKey, build_series, compute, frame_values, mask
from leakdetect_ai.vn_time import FRAME, TZ, aware, naive, naive_col

log = logging.getLogger("leakdetect_ai.run")
EVENT_COLS = ["event_code", "dma_id", "meter_codes", "kind", "stream", "status", "started_at_est", "detected_at",
              "close_suggested_at", "ended_at", "retracted_at", "excess_m3h", "lost_m3", "trend", "urgent",
              "severity_reasons", "confidence", "confidence_reasons", "detected_by", "op_log_overlap", "note",
              "data_basis"]
TS_COLS = ("started_at_est", "detected_at", "close_suggested_at", "ended_at", "retracted_at", "changed_at")
CODE_RE = re.compile(r"E-\d{8}-\d{4}")


@dataclass
class RunOutcome:
    company_id: str
    run_id: int
    seq: int
    status: str
    data_until: pd.Timestamp
    dma_failed: list
    versions: int
    seconds: float


def create_run(con, company: str, data_until, kind: str = "DETECT", run_id: int | None = None) -> int:
    if run_id is None:
        return con.execute("INSERT INTO ai.run (company_id, kind, data_until) VALUES (%s, %s, %s) RETURNING run_id",
                           (company, kind, aware(data_until))).fetchone()[0]
    con.execute("INSERT INTO ai.run (run_id, company_id, kind, data_until) OVERRIDING SYSTEM VALUE"
                " VALUES (%s, %s, %s, %s)", (run_id, company, kind, aware(data_until)))
    return run_id


def reserve_run_id(con) -> int:
    return con.execute("SELECT nextval(pg_get_serial_sequence('ai.run', 'run_id'))").fetchone()[0]


def _next_seq(con, company: str) -> int:
    return con.execute("INSERT INTO ai.seq_counter (company_id, last_seq) VALUES (%s, 1) ON CONFLICT (company_id)"
                       " DO UPDATE SET last_seq = ai.seq_counter.last_seq + 1 RETURNING last_seq", (company,)).fetchone()[0]


def fail_run(con, company: str, run_id: int) -> int:
    seq = _next_seq(con, company)
    con.execute("UPDATE ai.run SET status = 'FAILED', seq = %s, finished_at = clock_timestamp(), dma_failed = %s"
                " WHERE run_id = %s", (seq, json.dumps([{"dma_id": None, "error": "INTERNAL"}]), run_id))
    return seq


def _event_snapshot(row: dict) -> dict:
    e = {k: row[k] for k in EVENT_COLS + ["changed_at", "version"]}
    for k in TS_COLS:
        e[k] = naive(e[k]) if e[k] is not None else None
    e["dma_id"] = str(e["dma_id"])
    for k in ("excess_m3h", "lost_m3"):
        e[k] = None if e[k] is None else float(e[k])
    return e


def load_events(con, company: str) -> tuple[dict[str, dict], dict[str, set], dict[str, set]]:
    cur = con.execute("SELECT * FROM ai.v_event WHERE company_id = %s", (company,))
    cols = [d.name for d in cur.description]
    events = {}
    for x in cur.fetchall():
        row = dict(zip(cols, x))
        events[row["event_code"]] = _event_snapshot(row)
    reasons, merged = {}, {}
    for code, dma, reason, note in con.execute(
            "SELECT event_code, dma_id::text, change_reason, note FROM ai.event_version WHERE company_id = %s"
            " AND change_reason IN ('NOT_REDUCED_AFTER_REPAIR', 'MERGED')", (company,)).fetchall():
        reasons.setdefault(code, set()).add(reason)
        if reason == "MERGED":
            merged.setdefault(dma, set()).update(CODE_RE.findall(note or ""))
    return events, reasons, merged


class CodeGen:
    """event_code E-YYYYMMDD-NNNN, unique per company, never reused."""

    def __init__(self, con, company: str, day: pd.Timestamp):
        self.prefix = f"E-{day:%Y%m%d}-"
        n = con.execute("SELECT max(substr(event_code, 12)::int) FROM ai.event_version WHERE company_id = %s"
                        " AND event_code LIKE %s", (company, self.prefix + "%")).fetchone()[0]
        self.n = n or 0

    def __call__(self) -> str:
        self.n += 1
        return f"{self.prefix}{self.n:04d}"


def _stored(con, company: str, key: SeriesKey, grain: str, since, before) -> pd.DataFrame:
    col, val = ("meter_code", key.meter_code) if key.meter_code else ("dma_id", key.dma_id)
    cur = con.execute(f"SELECT ts, value, normal, lower, upper FROM ai.series WHERE company_id = %s AND {col} = %s"
                      f" AND quantity = %s AND grain = %s AND ts >= %s AND ts < %s ORDER BY ts",
                      (company, val, key.quantity, grain, aware(since), aware(before)))
    df = pd.DataFrame(cur.fetchall(), columns=["ts", "value", "normal", "lower", "upper"])
    if df.empty:
        return pd.DataFrame(columns=["value", "normal", "upper", "sigma"], dtype=float)
    df["ts"] = naive_col(df["ts"])
    df = df.set_index("ts").astype(float)
    df["sigma"] = (df["upper"] - df["normal"])
    return df


def _ranges_for(oplogs: pd.DataFrame, dmas: set, meters: set) -> list[tuple]:
    if oplogs.empty:
        return []
    o = oplogs[~oplogs["cancelled"].astype(bool) & oplogs["dma_id"].isin(dmas)]
    o = o[o["meter_code"].isna() | o["meter_code"].isin(meters)]
    return [(r.start_at, r.end_at) for r in o.itertuples()]


def _repair_ranges(oplogs: pd.DataFrame, closures: pd.DataFrame, dmas: set, meters: set, days_after: int) -> list[tuple]:
    """Whole days with a repair, and `days_after` more: op logs of type repair, and repairs reported on an alert, whether or
    not AI had an event for it. Only left out of learning; the days are still judged."""
    out = []
    if len(oplogs):
        out += _ranges_for(oplogs[oplogs["op_type"] == "repair"], dmas, meters)
    if len(closures):
        c = closures[closures["dma_id"].isin(dmas) & closures["repaired_at"].notna()]
        out += [(t, t) for t in c["repaired_at"]]
    return [(a.normalize(), b.normalize() + (1 + days_after) * DAY) for a, b in out]


def execute_run(company: str, run_id: int, data_until, as_of=None, params: dict | None = None,
                fail_on: str | None = None, replay_lag=None) -> RunOutcome:
    """fail_on: test hook — raise inside the transaction ('run') or inside one DMA ('<dma_id>')."""
    t0 = time.monotonic()
    data_until = naive(data_until)
    # as_of is the run's clock (event times, codes). A live run also uses everything already received, however late: after
    # an outage, or when past data is sent again, received_at is long after the frame.
    known_at = None
    if as_of is None:
        as_of, known_at = data_until + 2 * FRAME, pd.Timestamp.now(tz=TZ).tz_localize(None)
    as_of = naive(as_of)
    with connect() as con:
        try:
            version, stored_params = ensure_current(con, company)
            p = params or stored_params
            outcome = _run(con, company, run_id, data_until, as_of, p, version, fail_on, replay_lag, known_at=known_at)
            seq = _next_seq(con, company)
            status = "PARTIAL" if outcome["dma_failed"] else "SUCCEEDED"
            con.execute("UPDATE ai.run SET status = %s, seq = %s, finished_at = clock_timestamp(), dma_failed = %s,"
                        " method_version = %s WHERE run_id = %s",
                        (status, seq, json.dumps(outcome["dma_failed"]), version, run_id))
            con.commit()
            return RunOutcome(company, run_id, seq, status, data_until, outcome["dma_failed"], outcome["versions"],
                              time.monotonic() - t0)
        except Exception:
            con.rollback()
            log.error("run %s failed:\n%s", run_id, traceback.format_exc())
            seq = fail_run(con, company, run_id)
            con.commit()
            return RunOutcome(company, run_id, seq, "FAILED", data_until, [], 0, time.monotonic() - t0)


def series_id(k: SeriesKey) -> str:
    """Name of a flow series in ai.model_forecast."""
    return k.meter_code or f"dma:{k.dma_id}"


def load_forecasts(con, company: str, model: str, since, until) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for s, c, *q in con.execute("SELECT series, context_end, q10, q50, q90 FROM ai.model_forecast WHERE company_id = %s"
                                " AND model = %s AND context_end >= %s AND context_end <= %s",
                                (company, model, aware(since), aware(until))).fetchall():
        out.setdefault(s, {})[naive(c)] = np.array(q, dtype=np.float32)
    return out


def analyse_flow(company: str, data_until, as_of, days: int, replay_lag=None, pressure=False) -> dict:
    """Read-only: flow (and pressure) series of the last `days` days as known at as_of, with their learning context.
    {"series": {key: (SeriesDef, values, LearnCtx)}, "detect": {dma_id: key}, "names": {dma_id: name}, "eval_from"}"""
    p = dict(for_site(PARAMS, company), run=dict(PARAMS["run"], recheck_days=days))
    with connect() as con:
        out = _run(con, company, None, naive(data_until), naive(as_of), p, None, None, replay_lag, read_only="all" if pressure else "flow")
        con.rollback()
    return out


def _run(con, company, run_id, data_until, as_of, p, version, fail_on, replay_lag=None, read_only=None,
         known_at=None) -> dict:
    rp, lp = p["run"], p["learning"]
    live, known_at = known_at is not None, max(as_of, known_at or as_of)
    mapping = app_views.meter_dma(con, company, as_of)
    defs, detect, invalid = build_series(mapping, p)
    # whole days: the band of a day changes when a leak opens or closes, and must not change halfway through the day
    eval_from = (data_until - pd.Timedelta(days=rp["recheck_days"]) + FRAME).normalize()
    hist_start = (data_until - pd.Timedelta(days=rp["recheck_days"] + rp["eval_nights"] + lp["window_days"] + 2)).normalize()
    # the fixed threshold of a month is learned before its 1st day
    long_start = min(hist_start, eval_from.replace(day=1) - pd.Timedelta(days=lp["window_days"]))
    rd = app_views.readings(con, company, long_start, data_until, known_at, replay_lag)
    long = frame_values(rd, defs, pd.date_range(long_start, data_until.normalize() + DAY - FRAME, freq="15min"))
    values = {k: v[v.index >= hist_start] for k, v in long.items()}
    idx, rd = pd.date_range(hist_start, data_until.normalize() + DAY - FRAME, freq="15min"), rd[rd["measured_at"] >= hist_start]
    oplogs = app_views.op_logs(con, company, as_of, known_at)
    closures = app_views.closures(con, company, known_at)
    events, reasons_seen, merged = load_events(con, company)
    if read_only:                         # may look back: an event detected later was not known then
        events = {c: e for c, e in events.items() if e["detected_at"] <= as_of}
    source = p["normal_15m"].get("flow_source", "2b_res")   # method rows stored before the model line lack it
    forecasts = {} if source == "2b_res" else load_forecasts(con, company, source, hist_start, data_until)
    prev = con.execute("SELECT data_until, started_at FROM ai.run WHERE company_id = %s AND status IN ('SUCCEEDED','PARTIAL')"
                       " AND run_id IS DISTINCT FROM %s::bigint ORDER BY data_until DESC LIMIT 1", (company, run_id)).fetchone()
    late_meters = set()
    if prev is not None and len(rd):      # late: a frame the previous run already covered, received since
        prev_until, prev_started = map(naive, prev)
        late = rd[(rd["received_at"] - rd["measured_at"] - FRAME > pd.Timedelta(minutes=p["events"]["late_after_minutes"]))
                  & (rd["measured_at"] <= prev_until) & (rd["received_at"] > (prev_started if live else prev_until + FRAME))]
        late_meters = set(late["meter_code"])

    meter_dmas = mapping.groupby("meter_code")["dma_id"].apply(set).to_dict() if len(mapping) else {}
    dma_meters = mapping.groupby("dma_id")["meter_code"].apply(list).to_dict() if len(mapping) else {}
    inlets = mapping[mapping["sign"] > 0].groupby("dma_id")["meter_code"].apply(set).to_dict() if len(mapping) else {}
    state = _load_state(con, company, events)
    shown_only, dr = set(p["pressure_display_only"]), p["data_rules"]

    # networks: meters that share a DMA, directly or through others; supply-pressure losses are judged per network
    net_of = _networks(dma_meters)
    net_meters: dict[int, list] = {}
    for m, g in net_of.items():
        if m not in shown_only:
            net_meters.setdefault(g, []).append(m)
    low_ok = {g: pressure_low({m: values[SeriesKey(m, None, "pressure")] for m in ms}, dr) for g, ms in net_meters.items()}
    supply = {g: supply_losses(common_mode(*lo), idx, data_until, dr) for g, lo in low_ok.items()}

    def explained_ranges(meters) -> list[tuple]:
        dmas = set().union(*(meter_dmas.get(m, set()) for m in meters))
        return _ranges_for(oplogs, dmas, set(meters)) + [
            (a, b) for g in {net_of[m] for m in meters} for a, b, _ in supply.get(g, [])]

    # data faults, computed on the whole window (learning leaves them out); events only for the recheck window
    all_faults = {}
    for code in meter_dmas:
        g = rd[rd["meter_code"] == code]
        one_way = g["flow_rev_m3h"].isna().all() if len(g) else True
        all_faults[code] = flow_faults(code, values[SeriesKey(code, None, "flow")], one_way, dr, data_until,
                                       mask(idx, explained_ranges([code])))
    det_of = {}
    for dma, k in detect.items():
        det_of.setdefault(k, set()).add(dma)

    def fault_ranges(meters, quantity) -> list[tuple]:
        out = [(f.start, f.end) for m in meters for f in all_faults.get(m, []) if f.kind != "GAP" and f.quantity == quantity]
        for e in events.values():
            if e["kind"] == "DATA_ERROR" and e["status"] != "RETRACTED" and set(e["meter_codes"]) & set(meters) \
                    and state.get(e["event_code"], {}).get("quantity", "flow") == quantity:
                out.append((e["started_at_est"], e["ended_at"] or data_until + FRAME))
        return out

    ctxs: dict[SeriesKey, LearnCtx] = {}
    results = {}

    def analyse(sd) -> None:
        k = sd.key
        meters = {m for m, _ in sd.meters}
        bad = explained_ranges(meters) + fault_ranges(meters, k.quantity)
        ctx = LearnCtx(learn_excluded=list(bad), eval_excluded=list(bad))
        if k.quantity == "flow":
            dmas = det_of.get(k) or set().union(*(meter_dmas.get(m, set()) for m in meters))
            ctx.learn_excluded += _repair_ranges(oplogs, closures, dmas, meters, lp.get("repair_days_after", 0))
        if k.quantity == "flow":
            for dma in det_of.get(k, set()):
                _leak_context(ctx, [e for e in events.values() if e["dma_id"] == dma and e["kind"] == "LEAK"],
                              closures[closures["dma_id"] == dma] if len(closures) else closures, p)
        ctxs[k] = ctx
        results[k] = compute(sd, values[k], ctx, p, eval_from, data_until, rp["eval_nights"],
                             forecasts.get(series_id(k)) if k.quantity == "flow" else None, long[k])

    for sd in defs:
        if sd.key.quantity == "flow":
            analyse(sd)

    def analysed() -> dict:
        return {"series": {sd.key: (sd, values[sd.key], ctxs[sd.key]) for sd in defs if sd.key in ctxs},
                "detect": detect, "names": dict(zip(mapping["dma_id"], mapping["dma_name"])), "eval_from": eval_from}
    if read_only == "flow":
        return analysed()
    for code in meter_dmas:              # pressure faults need to know when the meter's own flow is high (a burst)
        if code in shown_only:
            continue
        lo, ok = low_ok[net_of[code]]
        high = results[SeriesKey(code, None, "flow")].frames["hit"].reindex(idx, fill_value=False).to_numpy(dtype=bool)
        all_faults[code] += pressure_faults(code, values[SeriesKey(code, None, "pressure")], lo, ok, high, dr, data_until,
                                            mask(idx, explained_ranges([code])))
    for sd in defs:
        if sd.key.quantity == "pressure":
            analyse(sd)
    if read_only:
        return analysed()
    faults = {m: [f for f in fs if f.end > eval_from] for m, fs in all_faults.items()}
    for g, ms in net_meters.items():     # network-wide low pressure (by band) cancels the urgent flag
        low = pd.DataFrame({m: results[SeriesKey(m, None, "pressure")].frames["low"] for m in ms})
        has = pd.DataFrame({m: results[SeriesKey(m, None, "pressure")].frames["enough"] for m in ms})
        for m in ms:
            results[SeriesKey(m, None, "pressure")].frames["common"] = common_mode(low, has)
    if fail_on == "run":
        raise RuntimeError("test failure inside the run transaction")

    codes = CodeGen(con, company, as_of)
    versions, dma_failed, dma_status, state_changes = [], [], [], {}
    for dma, reason in invalid.items():
        dma_failed.append({"dma_id": dma, "error": reason})
        dma_status.append((dma, "INSUFFICIENT", "MAPPING_CHANGED"))
    for dma, k in detect.items():
        res = results[k]
        dma_events = [e for e in events.values() if e["dma_id"] == dma]
        try:
            if fail_on == dma:
                raise RuntimeError("test failure in one DMA")
            if res.frames["value"].notna().sum() == 0:
                dma_failed.append({"dma_id": dma, "error": "NO_DATA"})
            hist15, histN = _history(con, company, k, res, dma_events, eval_from, p, ctxs[k])
            meters = dma_meters[dma]
            d = DmaInput(
                dma_id=dma, meters=meters, frames=res.frames, nights=res.nights, hist15=hist15, histN=histN,
                pressure=[results[SeriesKey(m, None, "pressure")].frames for m in meters
                          if m not in shown_only],
                inlet_pressure=[results[SeriesKey(m, None, "pressure")].frames for m in meters
                                if m in inlets.get(dma, set()) and m not in shown_only],
                night_values=res.night_values, supply=supply.get(net_of[meters[0]], []), state=state,
                faults=[f for m in meters for f in faults.get(m, [])],
                oplogs=oplogs[oplogs["dma_id"] == dma] if len(oplogs) else oplogs,
                closures=closures[closures["dma_id"] == dma] if len(closures) else closures,
                events=dma_events, reasons_seen=reasons_seen, merged_refs=set(merged.get(dma, set())),
                late_data=bool(late_meters & set(meters)))
            lc = Lifecycle(d, as_of, data_until, p, codes)
            out = lc.run()
            versions += out
            new_state = {c: s for c, s in lc.state.items() if s != state.get(c)}
            state.update(new_state)
            state_changes.update(new_state)
            for e in lc.cur.values():
                events[e["event_code"]] = e
            dma_status.append((dma, *_dma_status(res, d, len(meters) > 1, data_until)))
        except Exception:
            log.error("run %s dma %s failed:\n%s", run_id, dma, traceback.format_exc())
            dma_failed.append({"dma_id": dma, "error": "INTERNAL"})

    by_length = {sd.key: coarse(results[sd.key].frames, results[sd.key].profiles, data_until, p, sd.exact_slot, sd.key.quantity,
                                _of(p["profile_periods"], sd.key.meter_code or "default")) for sd in defs}
    _write_series(con, company, run_id, results, by_length, detect, events)
    for dma, k in detect.items():
        touched = [e for e, _ in versions if e["dma_id"] == dma]
        if touched:
            _retag_older_series(con, company, k, _leak_ranges(events, dma), touched, eval_from)
    _write_profiles(con, company, run_id, results, data_until, version, p)

    def why_excluded(meters):
        ops = _ranges_for(oplogs, set().union(*(meter_dmas.get(m, set()) for m in meters)), set(meters))
        low = [(a, b) for g in {net_of[m] for m in meters} for a, b, _ in supply.get(g, [])]

        def why(start, end) -> str:
            for text, ranges in (("Trùng thao tác vận hành", ops), ("Áp lực giảm do nguồn cấp", low)):
                if any(a < end and b > start for a, b in ranges):
                    return text
            return "Số liệu bị lỗi"
        return why

    for sd in defs:
        code, res = sd.key.meter_code or "default", results[sd.key]
        rows = summarize(res.frames, res.profiles, slot_labels(_of(p["profile_periods"], code)), _of(p["period_names"], code),
                         data_until, p, sd.exact_slot, why_excluded([m for m, _ in sd.meters]), sd.key.quantity)
        _write_periods(con, company, run_id, sd.key, rows)
    _write_versions(con, company, run_id, versions)
    for code, st in state_changes.items():
        con.execute("INSERT INTO ai.event_state (company_id, event_code, state) VALUES (%s, %s, %s)"
                    " ON CONFLICT (company_id, event_code) DO UPDATE SET state = EXCLUDED.state",
                    (company, code, json.dumps(st)))
    for dma, st, why in dma_status:
        con.execute("INSERT INTO ai.dma_status (company_id, dma_id, analysed_until, data_status, insufficient_reason,"
                    " run_id, updated_at) VALUES (%s,%s,%s,%s,%s,%s, now()) ON CONFLICT (company_id, dma_id) DO UPDATE"
                    " SET analysed_until = EXCLUDED.analysed_until, data_status = EXCLUDED.data_status,"
                    " insufficient_reason = EXCLUDED.insufficient_reason, run_id = EXCLUDED.run_id, updated_at = now()",
                    (company, dma, aware(data_until), st, why, run_id))
    return {"dma_failed": dma_failed, "versions": len(versions)}


def _load_state(con, company: str, events: dict) -> dict[str, dict]:
    return {c: s for c, s in con.execute("SELECT event_code, state FROM ai.event_state WHERE company_id = %s",
                                         (company,)).fetchall() if c in events}


def _networks(dma_meters: dict[str, list]) -> dict[str, int]:
    """meter → number of its connected group (meters linked by a shared DMA)."""
    net: dict[str, int] = {}
    for i, meters in enumerate(dma_meters.values()):
        old = {net[m] for m in meters if m in net}
        net = {m: (i if g in old else g) for m, g in net.items()} | {m: i for m in meters}
    return net


def _leak_context(ctx: LearnCtx, leaks: list[dict], closures: pd.DataFrame, p: dict) -> None:
    """Freeze while a LEAK is open; leave past leaks out of learning; restart learning after a close (§6.5)."""
    by_code = {e["event_code"]: e for e in leaks}
    handled = set()
    for r in closures.itertuples() if len(closures) else []:
        if pd.isna(r.closed_at):
            continue
        evs = [by_code[c] for c in (r.event_codes or []) if c in by_code]
        if not evs:
            continue
        start = min(e["started_at_est"] for e in evs)
        handled |= {e["event_code"] for e in evs}
        if r.close_reason == "REPAIRED":
            ctx.learn_excluded.append((start, r.repaired_at if pd.notna(r.repaired_at) else r.closed_at))
        elif r.close_reason == "METER_ERROR":
            ctx.learn_excluded.append((start, r.closed_at))
            ctx.eval_excluded.append((start, r.closed_at))
        else:   # NO_LEAK_FOUND, OPERATIONAL_CHANGE, LEGITIMATE_DEMAND: today's level is the new normal
            ctx.learn_from = max(filter(None, [ctx.learn_from, r.closed_at]))
            if r.close_reason == "NO_LEAK_FOUND" and r.closed_while_ai_open:
                ctx.ref_window_end, ctx.ref_from = start, r.closed_at
                ctx.ref_until = r.closed_at + pd.Timedelta(days=p["events"]["ref_normal_days"])
    for e in leaks:
        if e["event_code"] in handled or e["status"] == "RETRACTED":
            continue
        if e["status"] in OPEN:
            ctx.freeze_at = min(filter(None, [ctx.freeze_at, e["started_at_est"]]))
        else:
            ctx.learn_excluded.append((e["started_at_est"], e["close_suggested_at"] or e["ended_at"]))


def _history(con, company, k, res, dma_events, eval_from, p, ctx):
    """Detection series back to the earliest open LEAK start, and at least as far as the night rule can place a new
    start: stored rows before the window + this run's rows."""
    f = res.frames[["value", "normal", "upper", "sigma", "evaluable", "above", "hit"]]
    n = res.nights[["value", "eval_value", "normal", "upper", "sigma", "evaluable", "above"]]
    starts = [e["started_at_est"] for e in dma_events if e["kind"] == "LEAK" and e["status"] in OPEN]
    reach = eval_from - pd.Timedelta(days=p["night_rule"]["onset_nights"] + 7)
    since = max(min([*starts, reach]), eval_from - pd.Timedelta(days=90))
    s15 = _stored(con, company, k, "15m", since, eval_from)
    if len(s15):
        s15["sigma"] = s15["sigma"] / p["normal_15m"]["z"][k.quantity]
        s15["evaluable"] = ~mask(s15.index, ctx.eval_excluded)
        s15["above"] = s15["value"] > s15["upper"]
        s15["hit"] = (s15["value"] - s15["normal"]) / s15["sigma"] > p["day15_rule"]["z"]
        f = pd.concat([s15[f.columns], f])
    first_night = n.index.min() if len(n) else eval_from.normalize()
    sn = _stored(con, company, k, "night", since.normalize(), first_night)
    if len(sn):
        bad = pd.Series(mask(sn.index + pd.Timedelta(hours=p["night"]["start_hour"]), ctx.eval_excluded)
                        | mask(sn.index + pd.Timedelta(hours=p["night"]["end_hour"] - 1), ctx.eval_excluded), index=sn.index)
        sn["eval_value"] = sn["value"].where(~bad)
        sn["evaluable"] = sn["eval_value"].notna() & sn["normal"].notna()
        sn["above"] = sn["evaluable"] & (sn["value"] > sn["upper"])
        sn["sigma"] = sn["sigma"] / p["normal_night"]["z"]
        n = pd.concat([sn[n.columns], n])
    return f, n


def _dma_status(res, d: DmaInput, multi: bool, data_until) -> tuple[str, str | None]:
    ongoing = [f for f in d.faults if f.ongoing and f.quantity == "flow"]
    if any(f.kind in ("STUCK", "ZERO") for f in ongoing):
        return "INSUFFICIENT", "STUCK"
    if any(f.kind == "GAP" for f in ongoing):
        return "INSUFFICIENT", "INLET_OUTLET_MISSING" if multi else "MISSING"
    last = res.frames[res.frames.index > data_until - 4 * FRAME]
    if last["enough"].any():
        return "OK", None
    if last["value"].notna().any() and res.regime_short:
        return "INSUFFICIENT", "MAPPING_CHANGED"
    return "INSUFFICIENT", "MISSING"


def _leak_ranges(events: dict, dma: str) -> list[tuple]:
    """(event_code, start, end) of the DMA's leaks. Only leaks: the app shades event_code as "nghi rò" (contract §4.3)."""
    return [(e["event_code"], e["started_at_est"], e["ended_at"] or pd.Timestamp("2200-01-01"))
            for e in events.values() if e["dma_id"] == dma and e["kind"] == "LEAK" and e["status"] != "RETRACTED"]


def _retag_older_series(con, company: str, k: SeriesKey, leaks: list[tuple], touched: list[dict], before) -> None:
    """Rows older than this run's window: a leak can start before it (night rule) or lose its start or its evidence later."""
    codes, since = [e["event_code"] for e in touched], min(e["started_at_est"] for e in touched)
    col, val = ("meter_code", k.meter_code) if k.meter_code else ("dma_id", k.dma_id)
    con.execute(f"""
        UPDATE ai.series s SET event_code = w.code
        FROM (SELECT x.ts, x.grain, (SELECT l.code FROM unnest(%s::text[], %s::timestamptz[], %s::timestamptz[]) l(code, a, b)
                                     WHERE x.till >= l.a AND x.at < l.b ORDER BY l.a DESC LIMIT 1) AS code
              FROM (SELECT ts, grain, event_code, ts + CASE grain WHEN 'night' THEN interval '1 hour' ELSE interval '0' END AS at,
                           ts + CASE grain WHEN 'night' THEN interval '1 hour' WHEN '1h' THEN interval '59 min'
                                WHEN '1d' THEN interval '23:59' ELSE interval '0' END AS till
                    FROM ai.series WHERE company_id = %s AND {col} = %s AND quantity = 'flow') x
              WHERE x.ts < %s AND (x.till >= %s OR x.event_code = ANY(%s))) w
        WHERE s.company_id = %s AND s.{col} = %s AND s.quantity = 'flow' AND s.grain = w.grain AND s.ts = w.ts
          AND s.event_code IS DISTINCT FROM w.code""",
                ([c for c, _, _ in leaks], [aware(a) for _, a, _ in leaks], [aware(b) for _, _, b in leaks],
                 company, val, aware(before), aware(since), codes, company, val))


def _write_series(con, company, run_id, results, by_length, detect, events) -> None:
    code_at: dict[SeriesKey, list] = {}
    for dma, k in detect.items():
        code_at.setdefault(k, []).extend(_leak_ranges(events, dma))
    rows = []
    nh = pd.Timedelta(hours=1)
    for k, res in results.items():
        ranges = code_at.get(k, [])
        for grain, df in (("15m", res.frames), ("night", res.nights if k.quantity == "flow" else None), *by_length[k].items()):
            if df is None or df.empty:
                continue
            df = df[df["value"].notna() | df["normal"].notna()]
            ts = df.index + (nh if grain == "night" else pd.Timedelta(0))
            code = np.full(len(df), None, dtype=object)
            for c, a, b in ranges:
                code[(ts + COARSE_LEN[grain] > a if grain in COARSE_LEN else ts >= a) & (ts < b)] = c
            nums = [_floats(df[c]) if c in df else [None] * len(df)
                    for c in ("value", "normal", "lower", "upper", "fixed_lower", "fixed_upper", "ref_normal")]
            head = (company, k.meter_code, k.dma_id, k.quantity, grain)
            rows += [(*head, t, *v, an, c, en, run_id) for t, *v, an, c, en in zip(
                df.index.tz_localize(TZ).to_pydatetime(), *nums, df["anomaly"].astype(bool).tolist(), code,
                df["enough"].astype(bool).tolist())]
    con.execute("CREATE TEMP TABLE IF NOT EXISTS series_in (LIKE ai.series) ON COMMIT DROP")
    with con.cursor().copy("COPY series_in (company_id, meter_code, dma_id, quantity, grain, ts, value, normal, lower,"
                           " upper, fixed_lower, fixed_upper, ref_normal, is_anomaly, event_code, enough_data, run_id)"
                           " FROM STDIN") as cp:
        for r in rows:
            cp.write_row(r)
    cols = "value, normal, lower, upper, fixed_lower, fixed_upper, ref_normal, is_anomaly, event_code, enough_data"
    upd = ", ".join(f"{c} = EXCLUDED.{c}" for c in cols.split(", ")) + ", run_id = EXCLUDED.run_id"
    changed = f"(s.{cols.replace(', ', ', s.')}) IS DISTINCT FROM (EXCLUDED.{cols.replace(', ', ', EXCLUDED.')})"
    for key, cond in (("meter_code", "meter_code IS NOT NULL"), ("dma_id", "dma_id IS NOT NULL")):
        con.execute(f"INSERT INTO ai.series AS s SELECT * FROM series_in WHERE {cond}"
                    f" ON CONFLICT (company_id, {key}, quantity, grain, ts) WHERE {cond}"
                    f" DO UPDATE SET {upd} WHERE {changed}")


def _of(by_meter: dict, code: str):
    return by_meter.get(code, by_meter["default"])


PERIOD_COLS = ["period", "period_name", "period_end", "normal", "lower", "upper", "value", "deviation_pct", "anomaly_minutes",
               "status", "note"]


def _write_periods(con, company, run_id, k: SeriesKey, rows: list[dict]) -> None:
    """One row per period; overwritten only when something changed (late readings, a leak opened or closed)."""
    key = "meter_code" if k.meter_code else "dma_id"
    cols, new = ", ".join(PERIOD_COLS), ", ".join(f"EXCLUDED.{c}" for c in PERIOD_COLS)
    with con.cursor() as cur:
        cur.executemany(
            f"INSERT INTO ai.period_summary AS s (company_id, {key}, quantity, period_start, run_id, {cols})"
            f" VALUES (%s, %s, %s, %s, %s{', %s' * len(PERIOD_COLS)})"
            f" ON CONFLICT (company_id, {key}, quantity, period_start) WHERE {key} IS NOT NULL"
            f" DO UPDATE SET ({cols}, run_id) = ({new}, EXCLUDED.run_id)"
            f" WHERE ({', '.join('s.' + c for c in PERIOD_COLS)}) IS DISTINCT FROM ({new})",
            [(company, getattr(k, key), k.quantity, aware(r["period_start"]), run_id,
              *(aware(r[c]) if c == "period_end" else r[c] for c in PERIOD_COLS)) for r in rows])


def _write_profiles(con, company, run_id, results, data_until, version, p) -> None:
    """ai.normal_profile: the band of the current day by 15-min slot, for every series. Rows of day D are
    valid_from D; the previous current rows get valid_to = their day end. Rewritten while the day runs."""
    D = data_until.normalize()
    periods = p["profile_periods"]
    rows = []
    for k, res in results.items():
        prof = res.profiles.get(D)
        col, val = ("meter_code", k.meter_code) if k.meter_code else ("dma_id", k.dma_id)
        key = (company, val, k.quantity, aware(D))
        con.execute(f"UPDATE ai.normal_profile SET valid_to = valid_from + interval '1 day' WHERE company_id = %s"
                    f" AND {col} = %s AND quantity = %s AND valid_to IS NULL AND valid_from < %s", key)
        old = con.execute(f"SELECT slot_start, normal, lower, upper, n_samples, method_version FROM ai.normal_profile"
                          f" WHERE company_id = %s AND {col} = %s AND quantity = %s AND valid_from = %s"
                          f" ORDER BY slot_start", key).fetchall()
        if prof is not None and old and len(old) == int(np.isfinite(prof["normal"]).sum()) and all(
                r[4] == prof["n_days"] and r[5] == version
                and np.allclose(r[1:4], [prof[c][hhmm_slot(f"{r[0]:%H:%M}")] for c in ("normal", "lower", "upper")])
                for r in old):
            continue                       # the day's band is learned from past days: usually written once per day
        con.execute(f"DELETE FROM ai.normal_profile WHERE company_id = %s AND {col} = %s AND quantity = %s"
                    f" AND valid_from = %s", key)
        if prof is None:
            continue
        labels, names = (slot_labels(_of(periods, k.meter_code or "default")), _of(p["period_names"], k.meter_code or "default"))
        for i in range(96):
            if np.isnan(prof["normal"][i]):
                continue
            rows.append((company, k.meter_code, k.dma_id, k.quantity, prof["day_type"],
                         f"{i // 4:02d}:{i % 4 * 15:02d}", labels[i], names[labels[i]], float(prof["normal"][i]),
                         float(prof["lower"][i]), float(prof["upper"][i]), prof["n_days"],
                         aware(prof["learned_from"]), aware(prof["learned_to"]), aware(D), None, version, run_id))
    if rows:
        with con.cursor().copy("COPY ai.normal_profile (company_id, meter_code, dma_id, quantity, day_type, slot_start,"
                               " period, period_name, normal, lower, upper, n_samples, learned_from, learned_to, valid_from,"
                               " valid_to, method_version, run_id) FROM STDIN") as cp:
            for r in rows:
                cp.write_row(r)


def _floats(s: pd.Series) -> list:
    return [None if x != x else x for x in s.astype(float).tolist()]


def _f(x):
    return None if x is None or pd.isna(x) else float(x)


def _write_versions(con, company, run_id, versions) -> None:
    last = {}
    for snap, reason in versions:
        code = snap["event_code"]
        if code not in last:
            last[code] = con.execute("SELECT coalesce(max(version), 0) FROM ai.event_version WHERE company_id = %s"
                                     " AND event_code = %s", (company, code)).fetchone()[0]
        last[code] += 1
        snap["version"] = last[code]
        vals = [snap[c] for c in EVENT_COLS]
        vals = [aware(v) if c in TS_COLS else v for c, v in zip(EVENT_COLS, vals)]
        con.execute(f"INSERT INTO ai.event_version (company_id, version, run_id, changed_at, change_reason,"
                    f" {', '.join(EVENT_COLS)}) VALUES (%s, %s, %s, %s, %s, {', '.join(['%s'] * len(EVENT_COLS))})",
                    (company, last[code], run_id, aware(snap["changed_at"]), reason, *vals))
