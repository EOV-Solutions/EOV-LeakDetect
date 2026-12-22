"""eKMap IoT history API: GET /{project}/{device}/history, max 31 days per call."""
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

from leakdetect_ai.settings import config, env


def _iso(t: datetime) -> str:
    return t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def history(device_id: str, parameter_key: str, start: datetime, end: datetime) -> list[dict]:
    """Rows {time, value, parameter_key, parameterid}; splits the range into ≤31-day calls."""
    src = config("sources")["ekgis"]
    step = timedelta(days=src["max_range_days"] - 1)
    rows: list[dict] = []
    t = start
    while t < end:
        t2 = min(t + step, end)
        q = urllib.parse.urlencode({"api_key": env("EKGIS_API_KEY"), "from_time": _iso(t),
                                    "to_time": _iso(t2), "parameterkey": parameter_key})
        url = f"{env('EKGIS_BASE_URL')}/{src['project_id']}/{device_id}/history?{q}"
        for attempt in range(3):
            try:
                with urllib.request.urlopen(url, timeout=120) as r:
                    rows.extend(json.load(r))
                break
            except (urllib.error.URLError, TimeoutError):
                if attempt == 2:
                    raise
                time.sleep(5)
        t = t2
    return rows


def devices() -> list[dict]:
    src = config("sources")["ekgis"]
    q = urllib.parse.urlencode({"api_key": env("EKGIS_API_KEY")})
    with urllib.request.urlopen(f"{env('EKGIS_BASE_URL')}/{src['project_id']}/devices?{q}", timeout=60) as r:
        return json.load(r)
