"""AI HTTP service (contract §2.1, §2.5): POST /ai/v1/notify, GET /ai/v1/health, GET /ai/v1/peaks.

  python -m leakdetect_ai.service.service_api [--port 8090]
X-API-KEY must equal AI_API_KEY (.env). If AI_API_KEY is empty the key is not checked (dev only; logged).
"""
from __future__ import annotations

import argparse
import logging
import threading
import uuid
from datetime import datetime

import pandas as pd
from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from leakdetect_ai.admin import maintenance_flag
from leakdetect_ai.db import connect
from leakdetect_ai.runs.run_coordinator import RunCoordinator, fail_unfinished
from leakdetect_ai.service.peaks_query import peaks as find
from leakdetect_ai.settings import config, env
from leakdetect_ai.vn_time import aware, naive

log = logging.getLogger("leakdetect_ai.service")
LAG_DEGRADED_MIN = 60
PEAKS_MAX_DAYS = 31


class Notify(BaseModel):
    company_id: str
    data_until: datetime
    sent_at: datetime | None = None


def create_app(coordinators: dict[str, RunCoordinator] | None = None, now=None) -> FastAPI:
    app = FastAPI(title="LeakDetect AI")
    coords = coordinators if coordinators is not None else {}
    lock = threading.Lock()
    clock = now or (lambda: pd.Timestamp.now(tz="Asia/Ho_Chi_Minh").tz_localize(None))
    if not env("AI_API_KEY", ""):
        log.warning("AI_API_KEY is empty: notify accepts any caller (dev only)")

    def coordinator(company: str) -> RunCoordinator:
        with lock:
            if company not in coords:
                fail_unfinished(company)
                coords[company] = RunCoordinator(company)
            return coords[company]

    def check_key(given: str | None) -> None:
        key = env("AI_API_KEY", "")
        if key and given != key:
            raise HTTPException(401, "bad X-API-KEY")

    @app.get("/ai/v1/peaks")
    def peaks(company_id: uuid.UUID, since: datetime = Query(alias="from"), until: datetime = Query(alias="to"),
              meter_code: str | None = None, dma_id: uuid.UUID | None = None, x_api_key: str | None = Header(default=None)):
        check_key(x_api_key)
        if (meter_code is None) == (dma_id is None):
            raise HTTPException(422, "give exactly one of meter_code, dma_id")
        if since.tzinfo is None or until.tzinfo is None:
            raise HTTPException(422, "from and to need a UTC offset (+07:00)")
        if not pd.Timedelta(0) < until - since <= pd.Timedelta(days=PEAKS_MAX_DAYS):
            raise HTTPException(422, f"from must be before to, at most {PEAKS_MAX_DAYS} days apart")
        out = find(str(company_id), meter_code, str(dma_id) if dma_id else None, since, until)
        if out is None:
            raise HTTPException(404, "unknown meter_code or dma_id")
        return out

    @app.post("/ai/v1/notify", status_code=202)
    def notify(body: Notify, x_api_key: str | None = Header(default=None)):
        check_key(x_api_key)
        if maintenance_flag().exists():
            return JSONResponse({"accepted": False, "reason": "maintenance"}, status_code=503)
        if body.data_until.tzinfo is None:
            raise HTTPException(422, "data_until needs a UTC offset (+07:00)")
        rid = coordinator(body.company_id).notify(body.data_until, body.sent_at)
        return {"run_id": rid, "accepted": True}

    @app.get("/ai/v1/health")
    def health(company_id: str | None = None):
        company = company_id or config("sources")["company_id"]
        if maintenance_flag().exists():
            return {"status": "DOWN", "last_data_until": None, "lag_minutes": None}
        with connect() as con:
            last = con.execute("SELECT max(data_until) FROM ai.run WHERE company_id = %s"
                               " AND status IN ('SUCCEEDED','PARTIAL')", (company,)).fetchone()[0]
            latest = con.execute("SELECT status FROM ai.run WHERE company_id = %s AND seq IS NOT NULL"
                                 " ORDER BY seq DESC LIMIT 1", (company,)).fetchone()
        if last is None:
            return {"status": "DEGRADED", "last_data_until": None, "lag_minutes": None}
        # lag: from the end of the last analysed frame to now
        lag = int((clock() - naive(last) - pd.Timedelta("15min")).total_seconds() // 60)
        ok = lag <= LAG_DEGRADED_MIN and (latest is None or latest[0] == "SUCCEEDED")
        return {"status": "OK" if ok else "DEGRADED", "last_data_until": aware(last).isoformat(), "lag_minutes": lag}

    return app


def main() -> None:
    import uvicorn
    logging.basicConfig(level=logging.INFO)
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=int(env("AI_SERVICE_PORT", "8090")))
    ap.add_argument("--host", default="127.0.0.1")
    a = ap.parse_args()
    uvicorn.run(create_app(), host=a.host, port=a.port)


if __name__ == "__main__":
    main()
