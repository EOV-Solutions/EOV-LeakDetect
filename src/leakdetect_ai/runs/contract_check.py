"""Do the two sides still fit? Read-only; run after either side changes something.

  python -m leakdetect_ai.runs.contract_check        exit code 1 if any line is LỖI
Checks the 4 app views (columns, ids, signs, 15-min frames, received_at) and that every DMA of the app has
the ai.* rows the UI needs.
"""
from __future__ import annotations

import sys

from leakdetect_ai.db import app_schema, connect
from leakdetect_ai.detection.method_spec import METHOD_VERSION
from leakdetect_ai.settings import config

COLUMNS = {
    "v_ai_readings": "company_id meter_code measured_at flow_m3h flow_rev_m3h pressure received_at",
    "v_ai_meter_dma": "company_id meter_code dma_id dma_name sign valid_from valid_to monitored",
    "v_ai_op_logs": "company_id op_log_id version dma_id meter_code op_type start_at end_at recorded_at cancelled",
    "v_ai_closures": "company_id alert_id dma_id event_codes repaired_at closed_at close_reason closed_while_ai_open updated_at",
}
CLOSE_REASONS = ["REPAIRED", "NO_LEAK_FOUND", "OPERATIONAL_CHANGE", "LEGITIMATE_DEMAND", "METER_ERROR"]


def check(con, company: str) -> list[tuple[str, str]]:
    s, out = app_schema(), []

    def add(ok: bool, text: str, bad: str = "LỖI") -> None:
        out.append(("OK" if ok else bad, text))

    def one(sql, *a):
        return con.execute(sql, a).fetchone()[0]

    missing = False
    for view, want in COLUMNS.items():
        have = {r[0] for r in con.execute("SELECT attname FROM pg_attribute WHERE attrelid = to_regclass(%s) AND attnum > 0",
                                          (f"{s}.{view}",))}
        lack = sorted(set(want.split()) - have)
        missing |= bool(lack)
        add(not lack, f"{s}.{view}: " + ("đủ cột" if not lack else f"thiếu cột {', '.join(lack)}"))
    if missing:
        return out
    maps = con.execute(f"SELECT dma_id::text, min(dma_name), count(*), count(*) FILTER (WHERE sign > 0), bool_and(sign IN (1, -1)),"
                       f" min(meter_code) FROM {s}.v_ai_meter_dma WHERE company_id = %s AND monitored"
                       f" AND valid_from <= now() AND (valid_to IS NULL OR valid_to > now()) GROUP BY 1 ORDER BY 2", (company,)).fetchall()
    add(bool(maps), f"{len(maps)} DMA đang phân tích")
    r = f"{s}.v_ai_readings WHERE company_id = %s"
    add(one(f"SELECT count(*) FROM {r} AND extract(epoch FROM measured_at)::bigint %% 900 <> 0", company) == 0,
        "số đo nằm đúng đầu khung 15 phút")
    n = one(f"SELECT count(*) FROM {r} AND received_at < measured_at", company)
    add(n == 0, f"received_at không sớm hơn giờ đo ({n} dòng sai)")
    n = one(f"SELECT count(*) FROM {r} AND measured_at > now()", company)
    add(n == 0, f"không có số đo ở tương lai ({n} dòng) — có thì giờ eKMap đang bị cộng 7 giờ")
    n = one(f"SELECT count(*) FROM {s}.v_ai_closures WHERE company_id = %s AND close_reason IS NOT NULL"
            " AND NOT close_reason = ANY(%s)", company, CLOSE_REASONS)
    add(n == 0, f"lý do đóng đúng 5 mã ({n} dòng sai)")
    add(one("SELECT count(*) FROM ai.method WHERE company_id = %s AND is_current AND method_version = %s", company,
            METHOD_VERSION) == 1, f"ai.method đang là {METHOD_VERSION}")
    last = one("SELECT max(data_until) FROM ai.run WHERE company_id = %s AND status IN ('SUCCEEDED', 'PARTIAL')", company)
    newest = one(f"SELECT max(measured_at) FROM {r}", company)
    add(last is not None and newest is not None and last >= newest, f"AI phân tích tới {last}, số đo mới nhất {newest}", "CHÚ Ý")
    for dma, name, meters, inlets, signs, meter in maps:
        add(inlets > 0 and signs, f"{name}: {meters} đồng hồ, {inlets} vào")
        col, key = ("meter_code", meter) if meters == 1 else ("dma_id::text", dma)
        pts, band, prof = con.execute(
            f"SELECT count(*), count(normal), (SELECT count(*) FROM ai.normal_profile p WHERE p.company_id = %s AND p.{col} = %s"
            f" AND p.quantity = 'flow' AND p.valid_to IS NULL) FROM ai.series s WHERE s.company_id = %s AND s.{col} = %s"
            f" AND quantity = 'flow' AND grain = '15m'", (company, key, company, key)).fetchone()
        add(pts > 0 and band > 0 and prof > 0, f"{name}: {pts} điểm để vẽ, {band} điểm có dải, {prof} khung ở ngày mới nhất")
        st = con.execute("SELECT data_status, insufficient_reason FROM ai.dma_status WHERE company_id = %s AND dma_id = %s",
                         (company, dma)).fetchone()
        add(st is not None and st[0] == "OK", f"{name}: tình trạng {st}", "CHÚ Ý")
        n, late = con.execute(f"SELECT count(*), max(period_end) FROM ai.period_summary WHERE company_id = %s AND {col} = %s"
                              " AND quantity = 'flow'",
                              (company, key)).fetchone()
        add(n > 0, f"{name}: {n} dòng theo khung giờ, tới {late}")
    n = one("SELECT count(*) FROM ai.period_summary WHERE company_id = %s AND ((status IN ('NORMAL', 'HIGH', 'LOW')"
            " AND (value IS NULL OR normal IS NULL OR lower IS NULL OR upper IS NULL))"
            " OR (status = 'INSUFFICIENT' AND value IS NOT NULL AND normal IS NOT NULL)"
            " OR (status = 'EXCLUDED') <> (note IS NOT NULL))", company)
    add(n == 0, f"ô trống trong ai.period_summary đúng quy ước ({n} dòng sai)")
    n = one("SELECT count(*) FROM ai.normal_profile WHERE company_id = %s AND period_name IS NULL", company)
    add(n == 0, f"ai.normal_profile có tên khung giờ ({n} dòng thiếu)")
    lack = [r[0] for r in con.execute(
        "SELECT DISTINCT meter_code FROM ai.series s WHERE company_id = %s AND quantity = 'pressure' AND NOT EXISTS (SELECT 1"
        " FROM ai.period_summary p WHERE p.company_id = s.company_id AND p.meter_code = s.meter_code"
        " AND p.quantity = 'pressure')", (company,))]
    add(not lack, "áp lực có bảng theo khung giờ" + (f", thiếu {', '.join(lack)}" if lack else ""))
    known = [m[0] for m in maps]
    n = one("SELECT count(DISTINCT dma_id) FROM ai.event_version WHERE company_id = %s AND NOT dma_id::text = ANY(%s)", company, known)
    add(n == 0, f"mọi sự kiện thuộc DMA có trong app ({n} DMA lạ)")
    return out


def main() -> None:
    with connect() as con:
        rows = check(con, config("sources")["company_id"])
    for st, text in rows:
        print(f"{st:6s} {text}")
    sys.exit(any(st == "LỖI" for st, _ in rows))


if __name__ == "__main__":
    main()
