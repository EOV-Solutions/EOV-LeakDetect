"""Notify handling (contract §2.1): idempotent per (company, data_until), never two runs at once per company,
notifies that arrive while a run is busy are merged into ONE next run and all get its run_id.

The next run's id is reserved from ai.run's identity sequence when it is queued; the ai.run row is inserted
only when it starts (ai.run has no QUEUED status). A queued run lives in memory: if the service restarts,
it is lost, and the next notify (every 5 min) covers it. A run cut off by a restart is closed as FAILED
(fail_unfinished), and a mark whose run FAILED runs again, under a new run_id, when notified again.
"""
from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from typing import Callable

import pandas as pd

from leakdetect_ai.service.be_client import report_run_finished
from leakdetect_ai.db import connect
from leakdetect_ai.runs.run_pipeline import RunOutcome, create_run, execute_run, fail_run, reserve_run_id
from leakdetect_ai.vn_time import aware, naive

log = logging.getLogger("leakdetect_ai.coordinator")


@dataclass
class Pending:
    run_id: int
    data_until: pd.Timestamp
    as_of: pd.Timestamp | None


def fail_unfinished(company: str) -> None:
    """At service start: runs still RUNNING belong to a process that is gone."""
    with connect() as con:
        for (rid,) in con.execute("SELECT run_id FROM ai.run WHERE company_id = %s AND status = 'RUNNING' ORDER BY run_id",
                                  (company,)).fetchall():
            fail_run(con, company, rid)
            log.warning("run %s was cut off by a restart: FAILED", rid)
        con.commit()


class RunCoordinator:
    """One per company. background=True: a worker thread runs queued runs; False: call drain() (replay, tests)."""

    def __init__(self, company_id: str, background: bool = True, as_of_from_sent_at: bool = False,
                 on_finished: Callable[[RunOutcome], None] | None = None, run_kwargs: dict | None = None):
        self.company = company_id
        self.background = background
        self.as_of_from_sent_at = as_of_from_sent_at
        self.on_finished = on_finished or report_run_finished
        self.run_kwargs = run_kwargs or {}
        self.lock = threading.Lock()
        self.running: Pending | None = None
        self.pending: Pending | None = None
        self.worker: threading.Thread | None = None
        self.outcomes: list[RunOutcome] = []

    def notify(self, data_until, sent_at=None) -> int:
        du = naive(data_until).floor("15min")
        as_of = naive(sent_at) if (self.as_of_from_sent_at and sent_at is not None) else None
        with self.lock:
            for p in (self.running, self.pending):
                if p is not None and p.data_until == du:
                    return p.run_id
            with connect() as con:
                row = con.execute("SELECT run_id FROM ai.run WHERE company_id = %s AND kind = 'DETECT'"
                                  " AND data_until = %s AND status <> 'FAILED'", (self.company, aware(du))).fetchone()
                if row:
                    return row[0]
                if self.pending is not None:      # merge: queued run moves to the newest mark
                    if du > self.pending.data_until:
                        self.pending.data_until, self.pending.as_of = du, as_of
                    return self.pending.run_id
                if self.running is not None and du < self.running.data_until:
                    return self.running.run_id    # older than the run in progress: covered by it
                if self.running is None:
                    covering = con.execute(
                        "SELECT run_id FROM ai.run WHERE company_id = %s AND kind = 'DETECT' AND data_until >= %s"
                        " AND status <> 'FAILED' ORDER BY data_until LIMIT 1", (self.company, aware(du))).fetchone()
                    if covering:                  # a late notify for a mark already analysed
                        return covering[0]
                rid = reserve_run_id(con)
            self.pending = Pending(rid, du, as_of)
            if self.background and (self.worker is None or not self.worker.is_alive()):
                self.worker = threading.Thread(target=self.drain, name=f"runs-{self.company[:8]}", daemon=True)
                self.worker.start()
            return rid

    def drain(self) -> list[RunOutcome]:
        done = []
        while True:
            with self.lock:
                if self.pending is None:
                    self.running = None
                    return done
                self.running, self.pending = self.pending, None
                p = self.running
                with connect() as con:
                    create_run(con, self.company, p.data_until, "DETECT", p.run_id)
                    con.commit()
            out = execute_run(self.company, p.run_id, p.data_until, p.as_of, **self.run_kwargs)
            log.info("run %s data_until=%s %s seq=%s %.2fs", out.run_id, out.data_until, out.status, out.seq, out.seconds)
            if out.seconds > 300:
                log.warning("run %s took %.0fs, over the 5-minute DETECT budget", out.run_id, out.seconds)
            self.outcomes.append(out)
            done.append(out)
            try:
                self.on_finished(out)
            except Exception:
                log.exception("run-finished delivery failed for run %s", out.run_id)

    def busy(self) -> bool:
        with self.lock:
            return self.running is not None or self.pending is not None
