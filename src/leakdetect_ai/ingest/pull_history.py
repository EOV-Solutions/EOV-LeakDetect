"""Pull eKMap history for configured meters into data/raw/ekgis/<meter>/<param>.json (raw, as returned)."""
import argparse
import json
from datetime import datetime, timezone

from leakdetect_ai.ingest.ekgis_client import history
from leakdetect_ai.settings import DATA, config


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="start", default="2026-09-01")
    ap.add_argument("--to", dest="end", default=None)
    ap.add_argument("--meters", nargs="*")
    a = ap.parse_args()
    start = datetime.fromisoformat(a.start).replace(tzinfo=timezone.utc)
    end = datetime.fromisoformat(a.end).replace(tzinfo=timezone.utc) if a.end else datetime.now(timezone.utc)
    src = config("sources")
    for code, m in src["meters"].items():  # raw files under data/raw/ekgis/<raw_dir>
        if a.meters and code not in a.meters:
            continue
        for pkey in src["ekgis"]["parameters"]:
            rows = history(m["device_id"], pkey, start, end)
            out = DATA / "raw" / "ekgis" / m["raw_dir"] / f"{pkey.replace(' ', '_')}.json"
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(json.dumps({"pulled_at": datetime.now(timezone.utc).isoformat(), "device_id": m["device_id"],
                                       "parameter_key": pkey, "from": a.start, "rows": rows}))
            span = f"{rows[0]['time']} → {rows[-1]['time']}" if rows else "-"
            print(f"{code:22s} {pkey:11s} {len(rows):6d}  {span}")


if __name__ == "__main__":
    main()
