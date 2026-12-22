"""Check the product bands in ai.series against the analysis files of bước 2.2 (read-only):
reports/buoc2-2/dai_15p_<slug>.csv (2b_res normal/lower/upper, co_dinh centre) and reports/buoc3-1/dem_<slug>.csv
(night median). Run after a replay:  python -m leakdetect_ai.dev.band_crosscheck
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from leakdetect_ai.db import app_schema, connect
from leakdetect_ai.settings import REPORTS, config
from leakdetect_ai.vn_time import naive_col

# analysis slug → product series (meter_code, dma_name, quantity); single-meter DMAs are their inlet meter
TARGETS = [
    ("34-DMA1 (81087)", "DMA_34_DMA1__1_đồng_hồ_vào_", "81087", None, "flow"),
    ("BD75 81087 áp lực", "ĐH_81087___BD75___Ngõ_75_Yên_Phụ", "81087", None, "pressure"),
    ("Ô 44 (70101)", "DMA_Ô_44__1_đồng_hồ_vào_", "70101", None, "flow"),
    ("DMA 44.1 = 70101−70201−70301−70401", "DMA_DMA_44_1__vào___ra_", None, "DMA 44.1", "flow"),
    ("DMA 44.2 (70201)", "DMA_DMA_44_2__1_đồng_hồ_vào_", "70201", None, "flow"),
    ("DMA 44.3 (70301)", "DMA_DMA_44_3__1_đồng_hồ_vào_", "70301", None, "flow"),
    ("DMA 44.4 (70401)", "DMA_DMA_44_4__1_đồng_hồ_vào_", "70401", None, "flow"),
    ("70101 áp lực", "ĐH_70101___Tổng_cấp_Kim_Nỗ", "70101", None, "pressure"),
    ("70201 áp lực", "ĐH_70201___Thôn_Thọ_Đa___Bắc", "70201", None, "pressure"),
    ("70301 áp lực", "ĐH_70301___Thôn_Đông", "70301", None, "pressure"),
    ("70401 áp lực", "ĐH_70401___Thôn_Đoài", "70401", None, "pressure"),
]


def product(con, company, meter, dma_name, q, grain) -> pd.DataFrame:
    if meter:
        where = "meter_code = %s"
    else:
        where = f"dma_id = (SELECT dma_id FROM {app_schema()}.v_ai_meter_dma WHERE company_id = %s AND dma_name = %s LIMIT 1)"
    sql = (f"SELECT ts, value, normal, lower, upper, fixed_lower, fixed_upper, is_anomaly FROM ai.series"
           f" WHERE company_id = %s AND {where} AND quantity = %s AND grain = %s ORDER BY ts")
    params = (company, meter, q, grain) if meter else (company, company, dma_name, q, grain)
    cur = con.execute(sql, params)
    df = pd.DataFrame(cur.fetchall(), columns=[d.name for d in cur.description])
    df["ts"] = naive_col(df["ts"])
    return df.set_index("ts").astype({c: float for c in ("value", "normal", "lower", "upper", "fixed_lower", "fixed_upper")})


def main() -> None:
    company = config("sources")["company_id"]
    rows = []
    with connect() as con:
        for label, slug, meter, dma, q in TARGETS:
            a = pd.read_csv(REPORTS / "buoc2-2" / f"dai_15p_{slug}.csv", index_col=0, parse_dates=True)
            p = product(con, company, meter, dma, q, "15m")
            j = p.join(a.drop(columns=["value"]), how="inner").dropna(subset=["normal", "2b_res_normal"])
            both = int(len(j))
            only_p = int(p["normal"].notna().sum() - both)
            only_a = int(a["2b_res_normal"].notna().sum() - both)
            d = {c: (j[c] - j[f"2b_res_{c}"]).abs() for c in ("normal", "lower", "upper")}
            above = j["value"] > j["upper"] if q == "flow" else j["is_anomaly"].astype(bool)
            fixed_c = ((j["fixed_lower"] + j["fixed_upper"]) / 2 - j["co_dinh_normal"]).abs()
            rows.append({"chuoi": label, "khung_ca_hai": both, "chi_san_pham": only_p, "chi_phan_tich": only_a,
                         "trung_khop_%": round(100 * float((d["normal"] < 1e-6).mean()), 1) if both else None,
                         "lech_max_normal": round(float(d["normal"].max()), 4) if both else None,
                         "lech_max_upper": round(float(d["upper"].max()), 4) if both else None,
                         "lech_max_lower": round(float(d["lower"].max()), 4) if both else None,
                         "co_dinh_lech_max": round(float(fixed_c.max()), 4) if both else None,
                         "bat_thuong_khop_%": round(100 * float((above == j["2b_res_ngoai"].astype(bool)).mean()), 1)
                         if both else None})
            if q == "flow" and both:
                sample = j.iloc[np.linspace(0, both - 1, 3).astype(int)]
                for t, r in sample.iterrows():
                    print(f"  {label:36s} {t:%d/%m %H:%M}  ai: {r.normal:.3f} [{r.lower:.3f}, {r.upper:.3f}]"
                          f"  phân tích: {r['2b_res_normal']:.3f} [{r['2b_res_lower']:.3f}, {r['2b_res_upper']:.3f}]")
        nrows = []
        for label, slug, meter, dma, q in TARGETS:
            f = REPORTS / "buoc3-1" / f"dem_{slug}.csv"
            if q != "flow" or not f.exists():
                continue
            a = pd.read_csv(f, index_col=0, parse_dates=True)
            p = product(con, company, meter, dma, q, "night")
            j = p.join(a, how="inner").dropna(subset=["value", "trung_vi"])
            nrows.append({"chuoi": label, "dem_ca_hai": len(j),
                          "lech_max_gia_tri_dem": round(float((j["value"] - j["trung_vi"]).abs().max()), 4) if len(j) else None})
    with pd.option_context("display.width", 250, "display.max_columns", 20):
        print(pd.DataFrame(rows).to_string(index=False))
        print(pd.DataFrame(nrows).to_string(index=False))


if __name__ == "__main__":
    main()
