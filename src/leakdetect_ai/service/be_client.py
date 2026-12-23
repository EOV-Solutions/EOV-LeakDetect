"""Tell the BE a run finished (contract §2.2). Real BE when BE_RUN_FINISHED_URL is set (3 tries, 30 s apart,
in a background thread); otherwise the in-repo fake BE (dev), called directly."""
from __future__ import annotations

import json
import logging
import threading
import time
import urllib.error
import urllib.request

from leakdetect_ai.settings import env
from leakdetect_ai.vn_time import aware

log = logging.getLogger("leakdetect_ai.service.be_client")
RETRIES, RETRY_WAIT_S = 3, 30


def payload(out) -> dict:
    return {"company_id": out.company_id, "run_id": out.run_id, "seq": out.seq, "status": out.status,
            "data_until": aware(out.data_until).isoformat()}


def post_run_finished(url: str, key: str, body: dict, retries: int = RETRIES, wait_s: float = RETRY_WAIT_S) -> bool:
    data = json.dumps(body).encode()
    for attempt in range(1, retries + 1):
        req = urllib.request.Request(url, data=data, method="POST",
                                     headers={"Content-Type": "application/json", "X-API-KEY": key})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                if r.status == 200:
                    return True
                log.warning("run-finished %s: HTTP %s (try %d/%d)", body["run_id"], r.status, attempt, retries)
        except urllib.error.HTTPError as e:
            log.warning("run-finished %s: HTTP %s (try %d/%d)", body["run_id"], e.code, attempt, retries)
            if 400 <= e.code < 500:               # wrong key or body: the same call would fail again
                break
        except (OSError, TimeoutError) as e:
            log.warning("run-finished %s: %s (try %d/%d)", body["run_id"], e, attempt, retries)
        if attempt < retries:
            time.sleep(wait_s)
    log.error("run-finished %s not delivered; BE job 2 will read it by seq", body["run_id"])
    return False


def report_run_finished(out) -> None:
    url = env("BE_RUN_FINISHED_URL", "")
    body = payload(out)
    if url:
        threading.Thread(target=post_run_finished, args=(url, env("BE_API_KEY", ""), body), daemon=True).start()
        return
    from leakdetect_ai.dev import fake_be   # dev: no real BE configured
    fake_be.on_run_finished(body)
