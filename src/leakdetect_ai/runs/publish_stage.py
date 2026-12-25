"""Replace the results of the live DB from a day on by those replayed on a copy, in one transaction.

  python -m leakdetect_ai.runs.publish_stage --stage DB --live DB --from "2026-12-11 00:00"          only checks
  python -m leakdetect_ai.runs.publish_stage --stage DB --live DB --from "2026-12-11 00:00" --yes    writes

A stage that stops just before --from takes the live DB back to that point (--rewind): the app then calls notify again.
Runs before --from keep their run_id and seq. The replayed ones get new numbers after the largest in use, so the app simply
reads on from its mark. Refused when the two DBs differ in readings, meter map, op logs or closures, in the runs or event
versions before --from, or when a run is going on. Turn maintenance on and back up schema ai first (docs/van-hanh).
"""
from __future__ import annotations

import argparse
import sys

from leakdetect_ai.db import app_schema, connect
from leakdetect_ai.settings import config

CHILDREN = ["event_version", "event_state", "series", "dma_status", "normal_profile", "period_summary"]
APP = {"số đo": "SELECT meter_code, measured_at, flow_m3h, flow_rev_m3h, pressure FROM {s}.v_ai_readings WHERE company_id = %s",
       "sơ đồ DMA": "SELECT meter_code, dma_id, sign, valid_from, valid_to, monitored FROM {s}.v_ai_meter_dma WHERE company_id = %s",
       "nhật ký vận hành": "SELECT op_log_id, version, dma_id, meter_code, op_type, start_at, end_at, cancelled FROM {s}.v_ai_op_logs"
                           " WHERE company_id = %s",
       "cảnh báo đã đóng hoặc đã sửa": "SELECT alert_id, event_codes, repaired_at, closed_at, close_reason FROM {s}.v_ai_closures"
                                       " WHERE company_id = %s AND (closed_at IS NOT NULL OR repaired_at IS NOT NULL)"}
OLD_RUNS = "SELECT data_until, status FROM ai.run WHERE company_id = %s AND data_until < %s"
OLD_VERSIONS = ("SELECT v.event_code, v.version, v.change_reason, v.status, v.changed_at, v.started_at_est, v.excess_m3h, v.note"
                " FROM ai.event_version v JOIN ai.run r USING (run_id) WHERE v.company_id = %s AND r.data_until < %s")


def _hash(con, sql: str, args: tuple) -> str:
    return con.execute(f"SELECT coalesce(md5(string_agg(t::text, '|' ORDER BY t::text)), '') FROM ({sql}) t", args).fetchone()[0]


def problems(stage, live, company: str, since: str, rewind: bool = False) -> list[str]:
    out = [f"{name} của hai DB khác nhau" for name, q in ((n, q.format(s=app_schema())) for n, q in APP.items())
           if _hash(stage, q, (company,)) != _hash(live, q, (company,))]
    for name, q in (("lần chạy", OLD_RUNS), ("phiên bản sự kiện", OLD_VERSIONS)):
        if _hash(stage, q, (company, since)) != _hash(live, q, (company, since)):
            out.append(f"{name} trước {since} khác nhau")
    q = "SELECT count(*) FILTER (WHERE status = 'RUNNING'), count(*) FILTER (WHERE status = 'FAILED'), max(data_until) FROM ai.run WHERE company_id = %s"
    (s_run, s_fail, s_last), (l_run, _, l_last) = (c.execute(q, (company,)).fetchone() for c in (stage, live))
    if s_run or l_run:
        out.append("còn lần chạy chưa xong")
    if s_fail:
        out.append(f"bản sao có {s_fail} lần chạy hỏng")
    if rewind:
        if stage.execute("SELECT count(*) FROM ai.run WHERE company_id = %s AND data_until >= %s", (company, since)).fetchone()[0]:
            out.append(f"bản sao còn lần chạy từ {since}, không phải bản lùi mốc")
    elif s_last != l_last:
        out.append(f"bản sao phân tích tới {s_last}, bản thật tới {l_last}")
    others = live.execute("SELECT count(*) FROM ai.run WHERE company_id <> %s", (company,)).fetchone()[0]
    if others:
        out.append("DB có nhiều công ty: lệnh này chưa hỗ trợ")
    return out


def _columns(con, table: str) -> list[str]:
    return [r[0] for r in con.execute("SELECT column_name FROM information_schema.columns WHERE table_schema = 'ai' AND table_name = %s"
                                      " ORDER BY ordinal_position", (table,))]


def _copy(stage, live, table: str, target: str) -> None:
    cols = ", ".join(_columns(live, table))
    with stage.cursor().copy(f"COPY ai.{table} ({cols}) TO STDOUT") as src, live.cursor().copy(f"COPY {target} ({cols}) FROM STDIN") as dst:
        for block in src:
            dst.write(block)


def publish(stage, live, company: str, since: str, rewind: bool = False) -> dict:
    """Writes into `live` without committing."""
    live.execute("LOCK TABLE ai.run, ai.seq_counter IN EXCLUSIVE MODE")
    if bad := problems(stage, live, company, since, rewind):
        raise RuntimeError("; ".join(bad))
    top_run, top_seq = live.execute("SELECT max(run_id), (SELECT last_seq FROM ai.seq_counter WHERE company_id = %s) FROM ai.run",
                                    (company,)).fetchone()
    tables = ["run", "method", *CHILDREN]
    for t in tables:
        live.execute(f"CREATE TEMP TABLE in_{t} ON COMMIT DROP AS SELECT * FROM ai.{t} WITH NO DATA")
        _copy(stage, live, t, f"in_{t}")
    # stage run → its number in the live DB
    live.execute("""CREATE TEMP TABLE run_map ON COMMIT DROP AS
        SELECT i.run_id AS old, coalesce(r.run_id, %s + row_number() OVER (PARTITION BY r.run_id IS NULL ORDER BY i.seq)) AS new,
               CASE WHEN r.run_id IS NULL THEN %s + row_number() OVER (PARTITION BY r.run_id IS NULL ORDER BY i.seq) END AS seq
        FROM in_run i LEFT JOIN ai.run r ON r.company_id = i.company_id AND r.data_until = i.data_until AND r.status <> 'FAILED'
             AND i.data_until < %s""", (top_run, top_seq, since))
    # no triggers here: event_version is append-only and its owner may not delete; run_id is checked by hand below
    live.execute("SET LOCAL session_replication_role = replica")
    for t in CHILDREN:
        live.execute(f"DELETE FROM ai.{t}")
    live.execute("DELETE FROM ai.run WHERE data_until >= %s", (since,))
    current = live.execute("SELECT method_version FROM in_method WHERE is_current").fetchone()[0]
    live.execute("UPDATE ai.method SET is_current = false WHERE is_current")
    live.execute("UPDATE in_method SET is_current = false")
    live.execute("INSERT INTO ai.method SELECT * FROM in_method ON CONFLICT (company_id, method_version) DO NOTHING")
    live.execute("UPDATE ai.method SET is_current = true WHERE method_version = %s", (current,))
    for t in ("run", *CHILDREN):
        cols = _columns(live, t)
        pick = ", ".join({"run_id": "m.new", "seq": "m.seq"}.get(c, f"i.{c}") if t == "run" or c == "run_id" else f"i.{c}" for c in cols)
        src = f"in_{t} i" + (" JOIN run_map m ON m.old = i.run_id" if "run_id" in cols else "")
        live.execute(f"INSERT INTO ai.{t} ({', '.join(cols)}) OVERRIDING SYSTEM VALUE SELECT {pick} FROM {src}"
                     + (" WHERE m.seq IS NOT NULL" if t == "run" else ""))
        n_in, n_out = live.execute(f"SELECT (SELECT count(*) FROM in_{t}), (SELECT count(*) FROM ai.{t})").fetchone()
        if t != "run" and n_in != n_out:
            raise RuntimeError(f"ai.{t}: {n_in} dòng ở bản sao, chép được {n_out}")
        if "run_id" in cols and live.execute(f"SELECT 1 FROM ai.{t} x WHERE NOT EXISTS (SELECT 1 FROM ai.run r WHERE r.run_id = x.run_id)"
                                             " LIMIT 1").fetchone():
            raise RuntimeError(f"ai.{t}: có dòng không thuộc lần chạy nào")
    live.execute("SET LOCAL session_replication_role = origin")
    n, last_run, last_seq = live.execute("SELECT count(*), max(new), max(seq) FROM run_map WHERE seq IS NOT NULL").fetchone()
    if n:                                  # a rewind leaves both counters: numbers are never used twice
        live.execute("UPDATE ai.seq_counter SET last_seq = %s WHERE company_id = %s", (last_seq, company))
        live.execute("SELECT setval(pg_get_serial_sequence('ai.run', 'run_id'), %s)", (last_run,))
    return {"method": current, "runs": n, "first_seq": top_seq + 1, "last_seq": last_seq}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", required=True)
    ap.add_argument("--live", required=True)
    ap.add_argument("--from", dest="since", required=True, help="first replayed mark, Vietnam time")
    ap.add_argument("--company", default=config("sources")["company_id"])
    ap.add_argument("--rewind", action="store_true", help="the stage has no run from --from on")
    ap.add_argument("--yes", action="store_true", help="write; without it only the checks run")
    a = ap.parse_args()
    if a.stage == a.live:
        sys.exit("--stage and --live are the same DB")
    with connect("ld_owner", a.stage) as stage, connect("ld_owner", a.live) as live:
        if not a.yes:
            bad = problems(stage, live, a.company, a.since, a.rewind)
            print("\n".join(f"LỖI  {b}" for b in bad) or "Chép được. Thêm --yes để ghi.")
            return int(bool(bad))
        r = publish(stage, live, a.company, a.since, a.rewind)
        live.commit()
    print(f"{r['method']}: {r['runs']} lần chạy mới, " +
          (f"seq {r['first_seq']}–{r['last_seq']}" if r["runs"] else f"đã lùi mốc, lần chạy kế tiếp là seq {r['first_seq']}"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
