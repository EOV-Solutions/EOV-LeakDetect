"""DEV ONLY fake BE: the app side of the contract, to test it from both ends until the real BE exists.

Receives run-finished (§2.2), reads schema ai as be_reader by seq (§2.3: own read mark, everything in one
transaction), copies events, groups LEAK events into one open alert per DMA, and logs what a real BE would do
per change_reason (§5.2). Contract breaches it can see go to fake_be.contract_violation.

  python -m leakdetect_ai.dev.fake_be serve [--port 8091]   HTTP: POST /api/ai/run-finished
  python -m leakdetect_ai.dev.fake_be consume                read everything new now (like BE job 2)
  python -m leakdetect_ai.dev.fake_be summary
"""
from __future__ import annotations

import argparse
import json
import logging
import re

from leakdetect_ai.db import connect
from leakdetect_ai.settings import config, env

log = logging.getLogger("leakdetect_ai.dev.fake_be")
CODE_RE = re.compile(r"^E-\d{8}-\d{4}$")
OPEN = ("ONGOING", "CLOSE_SUGGESTED")
ACTIONS = {   # change_reason → (what the BE does, notify someone?)
    "TYPE_TO_LEAK": ("Quy tắc 2/3: thêm Lần mới vào cảnh báo của DMA (sự kiện giữ mã cũ)", True),
    "UNRETRACTED": ("Gỡ gạch Lần cũ; thông báo \"Nghi rò trở lại\"", True),
    "CLOSE_SUGGESTED": ("Nhãn \"Đề xuất đóng\"; thông báo điều hành viên", True),
    "NOT_REDUCED_AFTER_REPAIR": ("Nhãn \"Chưa giảm sau sửa\"; thông báo điều hành viên; không tự giao lại", True),
    "RESUMED": ("Bỏ nhãn \"Đề xuất đóng\" (nếu hiện trường đã báo sửa: nhãn \"Chưa giảm sau sửa\" + thông báo)", False),
    "URGENT": ("Cờ \"cần xử lý gấp\"; thông báo ngay điều hành viên", True),
    "UPDATE": ("Cập nhật số liệu; app tính lại ưu tiên", False),
    "LATE_DATA": ("Cập nhật số liệu (số về muộn); app tính lại ưu tiên", False),
    "RETRACTED": ("Gạch Lần đó, nhãn \"Đã rút lại\"", False),
    "ENDED": ("Đánh dấu Lần đã kết thúc", False),
    "ENDED_BY_CLOSURE": ("Đánh dấu Lần đã kết thúc (do cảnh báo đóng)", False),
    "MERGED": ("Cập nhật Lần đang mở, hiện note", False),
}


def _violation(cur, company, seq, run_id, code, problem):
    log.warning("CONTRACT: seq=%s run=%s %s: %s", seq, run_id, code, problem)
    cur.execute("INSERT INTO fake_be.contract_violation (company_id, seq, run_id, event_code, problem)"
                " VALUES (%s,%s,%s,%s,%s)", (company, seq, run_id, code, problem))


def _new_lan(cur, company, dma, seq) -> tuple[int, int]:
    row = cur.execute("SELECT alert_no FROM fake_be.alerts WHERE company_id = %s AND dma_id = %s AND is_open",
                      (company, dma)).fetchone()
    if row:
        lan = cur.execute("SELECT coalesce(max(lan), 0) + 1 FROM fake_be.events WHERE company_id = %s AND alert_no = %s",
                          (company, row[0])).fetchone()[0]
        return row[0], lan
    no = cur.execute("SELECT coalesce(max(alert_no), 2000) + 1 FROM fake_be.alerts WHERE company_id = %s",
                     (company,)).fetchone()[0]
    cur.execute("INSERT INTO fake_be.alerts (company_id, alert_no, dma_id, opened_seq) VALUES (%s,%s,%s,%s)",
                (company, no, dma, seq))
    return no, 1


def consume(company: str) -> int:
    """Contract §2.3 steps 1–4 in one transaction. Returns the number of versions applied."""
    applied = 0
    with connect("be_reader") as con, con.cursor() as cur:
        cur.execute("INSERT INTO fake_be.companies (company_id) VALUES (%s) ON CONFLICT DO NOTHING", (company,))
        mark = cur.execute("SELECT ai_read_seq FROM fake_be.companies WHERE company_id = %s FOR UPDATE",
                           (company,)).fetchone()[0]
        runs = cur.execute("SELECT run_id, seq, status FROM ai.run WHERE company_id = %s AND seq > %s"
                           " AND status IN ('SUCCEEDED','PARTIAL') ORDER BY seq", (company, mark)).fetchall()
        bad = cur.execute("SELECT r.run_id, r.seq FROM ai.run r JOIN ai.event_version v USING (run_id)"
                          " WHERE r.company_id = %s AND r.seq > %s AND r.status = 'FAILED' GROUP BY 1, 2",
                          (company, mark)).fetchall()
        for rid, s in bad:
            _violation(cur, company, s, rid, None, "FAILED run has events")
        cols = None
        for run_id, seq, _ in runs:
            q = cur.execute("SELECT * FROM ai.event_version WHERE run_id = %s ORDER BY event_code, version", (run_id,))
            cols = cols or [d.name for d in q.description]
            for row in q.fetchall():
                v = dict(zip(cols, row))
                apply_version(cur, company, seq, run_id, v)
                applied += 1
            opened = cur.execute("SELECT dma_id, count(*) FROM fake_be.events WHERE company_id = %s AND kind = 'LEAK'"
                                 " AND status IN ('ONGOING','CLOSE_SUGGESTED') GROUP BY 1 HAVING count(*) > 1",
                                 (company,)).fetchall()
            for dma, n in opened:
                _violation(cur, company, seq, run_id, None, f"DMA {dma} has {n} open LEAK events")
            mark = seq
        cur.execute("UPDATE fake_be.companies SET ai_read_seq = %s WHERE company_id = %s", (mark, company))
    return applied


def apply_version(cur, company, seq, run_id, v: dict) -> None:
    code, reason = v["event_code"], v["change_reason"]
    if not CODE_RE.match(code):
        _violation(cur, company, seq, run_id, code, "event_code format")
    old = cur.execute("SELECT version, status, kind, alert_no, lan, snapshot->>'detected_at' FROM fake_be.events"
                      " WHERE company_id = %s AND event_code = %s", (company, code)).fetchone()
    if (old[0] if old else 0) + 1 != v["version"]:
        _violation(cur, company, seq, run_id, code, f"version {v['version']} after {old[0] if old else None}")
    if old and old[5] != v["detected_at"].isoformat():
        _violation(cur, company, seq, run_id, code, "detected_at changed")
    if old and old[1] == "ENDED" and v["status"] != "ENDED":
        _violation(cur, company, seq, run_id, code, "ENDED event came back")
    alert_no, lan = (old[3], old[4]) if old else (None, None)
    notify = False
    if v["kind"] == "LEAK" and (reason in ("NEW", "TYPE_TO_LEAK") or (reason == "UNRETRACTED" and alert_no is None)):
        if alert_no is None:
            alert_no, lan = _new_lan(cur, company, v["dma_id"], seq)
        action, notify = (f"Quy tắc 2/3: C-{alert_no} Lần {lan}" + (" — báo gấp (urgent)" if v["urgent"] else ""), True)
    elif reason == "NEW":
        action = f"Chỉ hiện trên biểu đồ đồng hồ ({v['kind']})"
    else:
        action, notify = ACTIONS.get(reason, ("Cập nhật lặng lẽ", False))
    snap = {k: (x.isoformat() if hasattr(x, "isoformat") else x) for k, x in v.items()}
    snap = json.loads(json.dumps(snap, default=str))
    cur.execute("INSERT INTO fake_be.events (company_id, event_code, version, dma_id, kind, status, alert_no, lan, snapshot)"
                " VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (company_id, event_code) DO UPDATE SET"
                " version = EXCLUDED.version, kind = EXCLUDED.kind, status = EXCLUDED.status,"
                " alert_no = EXCLUDED.alert_no, lan = EXCLUDED.lan, snapshot = EXCLUDED.snapshot",
                (company, code, v["version"], v["dma_id"], v["kind"], v["status"], alert_no, lan, json.dumps(snap)))
    cur.execute("INSERT INTO fake_be.action_log (company_id, seq, run_id, event_code, version, change_reason, kind,"
                " status, action, notify) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (company, seq, run_id, code, v["version"], reason, v["kind"], v["status"], action, notify))
    if notify:
        log.info("BE would notify: %s %s v%s %s — %s", code, v["kind"], v["version"], reason, action)


def on_run_finished(body: dict) -> int:
    with connect("be_reader") as con:
        con.execute("INSERT INTO fake_be.deliveries (payload) VALUES (%s)", (json.dumps(body),))
    return consume(body["company_id"])


def serve(port: int) -> None:
    import uvicorn
    from fastapi import BackgroundTasks, FastAPI, Header, HTTPException

    app = FastAPI(title="fake BE (dev)")

    @app.post("/api/ai/run-finished")
    def run_finished(body: dict, background: BackgroundTasks, x_api_key: str | None = Header(default=None)):
        key = env("BE_API_KEY", "")
        if key and x_api_key != key:
            raise HTTPException(401, "bad key")
        background.add_task(on_run_finished, body)
        return {"received": True}

    uvicorn.run(app, host="127.0.0.1", port=port)


def summary(company: str) -> None:
    with connect("be_reader") as con:
        print("read mark:", con.execute("SELECT ai_read_seq FROM fake_be.companies WHERE company_id = %s",
                                        (company,)).fetchone())
        for r in con.execute("SELECT change_reason, kind, count(*), sum(notify::int) FROM fake_be.action_log"
                             " WHERE company_id = %s GROUP BY 1, 2 ORDER BY 1, 2", (company,)).fetchall():
            print(r)
        print("violations:", con.execute("SELECT problem, count(*) FROM fake_be.contract_violation WHERE company_id = %s"
                                          " GROUP BY 1", (company,)).fetchall())


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["serve", "consume", "summary"])
    ap.add_argument("--port", type=int, default=8091)
    ap.add_argument("--company", default=config("sources")["company_id"])
    a = ap.parse_args()
    if a.cmd == "serve":
        serve(a.port)
    elif a.cmd == "consume":
        print(consume(a.company), "versions applied")
    else:
        summary(a.company)


if __name__ == "__main__":
    main()
