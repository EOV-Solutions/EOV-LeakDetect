"""Notify API (§2.1): 202, idempotent, coalescing, 503 in maintenance; health (§2.5); BE delivery retries (§2.2)."""
import http.server
import threading
import time

import pandas as pd
from fastapi.testclient import TestClient

from conftest import DAY0, Company
from leakdetect_ai.db import connect
from leakdetect_ai.runs.run_pipeline import create_run
from leakdetect_ai.service import be_client
from leakdetect_ai.runs import run_coordinator
from leakdetect_ai.runs.run_coordinator import RunCoordinator
from leakdetect_ai.service.service_api import create_app

D = pd.Timedelta("1D")
H = {"X-API-KEY": "test-key"}


def iso(t) -> str:
    return pd.Timestamp(t).tz_localize("Asia/Ho_Chi_Minh").isoformat()


def test_notify_idempotent_and_coalesced(monkeypatch, tmp_path):
    c = Company(days=10, seed=8)
    c.load()
    gate, real = threading.Event(), run_coordinator.execute_run
    started = []

    def slow_run(*a, **k):
        started.append(a[2])
        gate.wait(30)
        return real(*a, **k)

    monkeypatch.setattr(run_coordinator, "execute_run", slow_run)
    monkeypatch.setenv("AI_MAINTENANCE_FLAG", str(tmp_path / "MAINT"))
    co = RunCoordinator(c.id, background=True, as_of_from_sent_at=True)
    cl = TestClient(create_app({c.id: co}))
    T = [DAY0 + 9 * D + pd.Timedelta(minutes=15 * i) for i in range(4)]

    def notify(t, headers=H):
        return cl.post("/ai/v1/notify", headers=headers,
                       json={"company_id": c.id, "data_until": iso(t), "sent_at": iso(t + pd.Timedelta("20min"))})

    assert notify(T[0], {"X-API-KEY": "wrong"}).status_code == 401
    r0 = notify(T[0])
    assert r0.status_code == 202 and r0.json()["accepted"]
    rid0 = r0.json()["run_id"]
    for _ in range(50):
        if started:
            break
        time.sleep(0.05)
    assert notify(T[0]).json()["run_id"] == rid0                 # same mark → same run
    rid1 = notify(T[1]).json()["run_id"]
    assert rid1 != rid0
    assert notify(T[2]).json()["run_id"] == rid1                 # merged into the queued run
    assert notify(T[3]).json()["run_id"] == rid1
    assert notify(T[1]).json()["run_id"] == rid1
    gate.set()
    for _ in range(200):
        if not co.busy():
            break
        time.sleep(0.05)
    assert [o.run_id for o in co.outcomes] == [rid0, rid1]       # two runs, never overlapping
    assert co.outcomes[1].data_until == T[3]                     # the merged run goes to the newest mark
    assert co.outcomes[0].seq < co.outcomes[1].seq
    assert notify(T[2]).json()["run_id"] == rid1                 # a late resend still maps to its run

    (tmp_path / "MAINT").touch()
    assert notify(T[3] + pd.Timedelta("15min")).status_code == 503
    assert cl.get("/ai/v1/health", params={"company_id": c.id}).json()["status"] == "DOWN"
    (tmp_path / "MAINT").unlink()
    h = cl.get("/ai/v1/health", params={"company_id": c.id}).json()
    assert h["last_data_until"] == iso(T[3]) and h["status"] == "DEGRADED" and h["lag_minutes"] > 60   # replayed past


def test_failed_or_cut_off_mark_runs_again(monkeypatch):
    c = Company(days=10, seed=8)
    c.load()
    real = run_coordinator.execute_run
    monkeypatch.setattr(run_coordinator, "execute_run", lambda *a, **k: real(*a, **dict(k, fail_on="run")))
    co = RunCoordinator(c.id, background=False)
    T = DAY0 + 9 * D
    first = co.notify(T)
    co.drain()
    monkeypatch.setattr(run_coordinator, "execute_run", real)
    second = co.notify(T)
    co.drain()
    assert [o.status for o in co.outcomes] == ["FAILED", "SUCCEEDED"] and second != first
    assert co.outcomes[1].seq > co.outcomes[0].seq
    assert co.notify(T) == second                                # done: no third run

    with connect() as con:                                       # the service dies in the middle of the next mark
        cut = create_run(con, c.id, T + pd.Timedelta("15min"))
        con.commit()
    run_coordinator.fail_unfinished(c.id)
    co = RunCoordinator(c.id, background=False)
    again = co.notify(T + pd.Timedelta("15min"))
    assert again != cut and co.drain()[0].status == "SUCCEEDED"


def test_be_delivery_does_not_repeat_a_refused_call():
    calls = []

    class H401(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            calls.append(1)
            self.send_response(401)
            self.end_headers()

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), H401)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    assert be_client.post_run_finished(f"http://127.0.0.1:{srv.server_address[1]}/x", "k", {"run_id": 1}, wait_s=0) is False
    srv.shutdown()
    assert len(calls) == 1


def test_be_delivery_retries_then_succeeds():
    assert be_client.post_run_finished("http://127.0.0.1:9/x", "k", {"run_id": 1}, retries=3, wait_s=0) is False
    got = []

    class H200(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            got.append((self.headers["X-API-KEY"], self.rfile.read(int(self.headers["Content-Length"]))))
            self.send_response(200)
            self.end_headers()

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), H200)
    threading.Thread(target=srv.handle_request, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_address[1]}/api/ai/run-finished"
    assert be_client.post_run_finished(url, "ai-key", {"run_id": 7, "seq": 3}, wait_s=0) is True
    assert got and got[0][0] == "ai-key" and b'"seq": 3' in got[0][1]
