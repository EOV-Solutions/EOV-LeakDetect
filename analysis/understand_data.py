"""Bước 1 — hiểu dữ liệu lưu lượng, áp lực (Hà Nội).

Reads the 15-min readings and meter→DMA map the AI reads (schema AI_APP_SCHEMA), writes every number to
reports/hieu-du-lieu/*.csv and the charts to reports/hieu-du-lieu.html. Charts read the CSVs' frames, nothing
is recomputed for plotting.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from leakdetect_ai.db import app_schema, connect  # noqa: E402
from leakdetect_ai.settings import DATA, REPORTS, config  # noqa: E402

COMPANY = config("sources")["company_id"]
OUT = REPORTS / "hieu-du-lieu"
NIGHT = ("01:00", "04:45")         # frames starting 01:00..04:45 = night 01–05 (contract)
FULL_DAY_FRAMES = 96
STUCK_FRAMES = 8                   # same non-zero value for ≥ 2 h
LOGGER = DATA / "raw" / "logger"


def load() -> tuple[pd.DataFrame, pd.DataFrame]:
    s = app_schema()
    with connect() as con:
        r = pd.read_sql(f"SELECT meter_code, measured_at, flow_m3h, flow_rev_m3h, pressure, received_at "
                        f"FROM {s}.v_ai_readings WHERE company_id = %(c)s", con, params={"c": COMPANY})
        m = pd.read_sql(f"SELECT * FROM {s}.v_ai_meter_dma WHERE company_id = %(c)s", con, params={"c": COMPANY})
    r["measured_at"] = r["measured_at"].dt.tz_convert("Asia/Ho_Chi_Minh").dt.tz_localize(None)
    r = r.sort_values("received_at").drop_duplicates(["meter_code", "measured_at"], keep="last")
    for c in ("valid_from", "valid_to"):
        m[c] = pd.to_datetime(m[c], utc=True).dt.tz_convert("Asia/Ho_Chi_Minh").dt.tz_localize(None)
    return r, m


def entities(r: pd.DataFrame, m: pd.DataFrame) -> dict[str, tuple[pd.DataFrame, pd.Timestamp]]:
    """name → (frames, regime_start). Meter: flow, rev, pressure. DMA: flow = Σ sign·flow, only frames where every
    meter has flow. regime_start = last time the meter→DMA map changed for it (data before it is another regime)."""
    out = {}
    names = m.drop_duplicates("meter_code").set_index("meter_code")["meter_name"]
    for code, g in r.groupby("meter_code"):
        g = g.set_index("measured_at")[["flow_m3h", "flow_rev_m3h", "pressure"]].asfreq("15min")
        g = g.rename(columns={"flow_m3h": "flow", "flow_rev_m3h": "rev"})
        out[f"ĐH {code} · {names.get(code, '')}"] = (trim(g), m.loc[m.meter_code == code, "valid_from"].max())
    wide = r.pivot(index="measured_at", columns="meter_code", values="flow_m3h").asfreq("15min")
    for (_, dma), g in m.groupby(["dma_id", "dma_name"]):
        start = g["valid_from"].max()  # all rows of the DMA valid from here
        cols = list(g["meter_code"])
        sub = wide.loc[wide.index >= start, cols]
        net = (sub * g.set_index("meter_code")["sign"]).sum(axis=1, min_count=len(cols))
        net[sub.isna().any(axis=1)] = np.nan
        kind = "vào − ra" if (g["sign"] < 0).any() else "1 đồng hồ vào"
        out[f"DMA {dma} ({kind})"] = (trim(pd.DataFrame({"flow": net, "rev": np.nan, "pressure": np.nan})), start)
    return out


def trim(d: pd.DataFrame) -> pd.DataFrame:
    return d.loc[d["flow"].first_valid_index():d["flow"].last_valid_index()]


def quality(name: str, d: pd.DataFrame, regime_start: pd.Timestamp) -> dict:
    f = d["flow"]
    have = f.notna()
    per_day = have.groupby(d.index.date).sum()
    full_days = per_day[per_day >= FULL_DAY_FRAMES - 2]
    inner = per_day.iloc[1:-1]  # first/last day are cut by the export window
    first_full = next((day for day in inner.index if (inner.loc[day:] >= FULL_DAY_FRAMES - 2).all()), None)
    regime_day = (regime_start + pd.Timedelta(days=1)).date() if regime_start.time() != pd.Timestamp(0).time() else regime_start.date()
    start = max(first_full, regime_day) if first_full else None
    gaps = (~have).astype(int).groupby(have.cumsum()).sum()
    runs = (f != f.shift()).cumsum()
    run_len = f.groupby(runs).transform("size")
    stuck = ((run_len >= STUCK_FRAMES) & (f > 0)).sum()
    # spike: one frame far from both neighbours while the neighbours agree (ramps are not spikes)
    lvl = f.rolling(9, center=True, min_periods=5).median()
    spikes = (((f - (f.shift(1) + f.shift(-1)) / 2).abs() > 0.3 * lvl + 3)
              & ((f.shift(1) - f.shift(-1)).abs() < 0.15 * lvl + 2)).sum()
    return {
        "doi_tuong": name, "tu": d.index.min(), "den": f.last_valid_index(),
        "khung_co_so_%": round(100 * have.mean(), 1), "ngay_du_96_khung": len(full_days),
        "du_lien_tuc_tu": first_full, "so_do_doi_luc": regime_start if regime_start > d.index.min() else None,
        "phan_tich_tu": start, "phan_tich_den": inner.index[-1] if len(inner) else None, "khoang_trong_dai_nhat_gio": round(gaps.max() / 4, 1),
        "khung_dung_so_>=2h": int(stuck), "khung_nhay_vot": int(spikes),
        "khung_luu_luong_0": int((f == 0).sum()), "khung_am": int((f < 0).sum()),
        "khung_co_dong_nguoc": int((d["rev"] > 0).sum()), "dong_nguoc_max": d["rev"].max(),
        "ap_luc_co_so_%": round(100 * d["pressure"].notna().mean(), 1) if d["pressure"].notna().any() else None,
    }


def pressure_drops(name: str, d: pd.DataFrame) -> list[dict]:
    """Episodes where pressure falls below half its median and by ≥ 5 m (supply interruptions, valve work)."""
    p = d["pressure"]
    if p.notna().sum() < 100:
        return []
    low = ((p < 0.5 * p.median()) & (p.median() - p >= 5)).astype(int)
    out = []
    for _, g in p[low == 1].groupby((low != low.shift()).cumsum()[low == 1]):
        out.append({"doi_tuong": name, "bat_dau": g.index.min(), "ket_thuc": g.index.max() + pd.Timedelta("15min"),
                    "so_khung": len(g), "ap_luc_thap_nhat_m": round(g.min(), 1), "ap_luc_trung_vi_m": round(p.median(), 1),
                    "luu_luong_max_2h_sau": round(d["flow"].loc[g.index.max():g.index.max() + pd.Timedelta("2h")].max(), 1)})
    return out


def window(d: pd.DataFrame, q: dict) -> pd.DataFrame:
    """Full days only: from data being continuously full and the current meter→DMA regime, to the last full day."""
    return d.loc[pd.Timestamp(q["phan_tich_tu"]):pd.Timestamp(q["phan_tich_den"]) + pd.Timedelta("23:45:00")]


def profile(d: pd.DataFrame) -> pd.DataFrame:
    x = d.copy()
    x["slot"] = x.index.strftime("%H:%M")
    x["day_type"] = np.where(x.index.dayofweek >= 5, "Cuối tuần", "Ngày thường")
    q = x.groupby(["day_type", "slot"])["flow"].quantile([0.1, 0.5, 0.9]).unstack()
    q.columns = ["p10", "p50", "p90"]
    q["n_ngay"] = x.groupby(["day_type", "slot"])["flow"].count()
    p = x.groupby(["day_type", "slot"])["pressure"].median()
    q["ap_luc_p50"] = p
    return q.reset_index()


def daily(d: pd.DataFrame) -> pd.DataFrame:
    f = d["flow"]
    n = f.groupby(f.index.date).count()
    night = f.between_time(*NIGHT)
    out = pd.DataFrame({
        "khung": n,
        "m3_ngay": (f.groupby(f.index.date).mean() * 24).round(1),
        "luu_luong_dem": night.groupby(night.index.date).median().round(2),
        "khung_dem": night.groupby(night.index.date).count(),
        "ap_luc_dem": d["pressure"].between_time(*NIGHT).groupby(night.index.date).median().round(2)
        if d["pressure"].notna().any() else np.nan,
    })
    out["dem_chia_tb_%"] = (100 * out["luu_luong_dem"] / (out["m3_ngay"] / 24)).round(0)
    out.index.name = "ngay"
    return out


def summary(name: str, d: pd.DataFrame, prof: pd.DataFrame, day: pd.DataFrame) -> dict:
    full = day[(day["khung"] >= FULL_DAY_FRAMES - 2) & (day["khung_dem"] >= 15)]
    wd = prof[prof.day_type == "Ngày thường"].set_index("slot")
    we = prof[prof.day_type == "Cuối tuần"].set_index("slot")
    hourly = wd["p50"].groupby(wd.index.str[:2]).mean()
    mean_flow = d["flow"].mean()
    # weekend effect vs ordinary day-to-day spread at the same slot
    spread = ((wd["p90"] - wd["p10"]) / 2).mean()
    we_diff = (we["p50"] - wd["p50"]).abs().mean() if len(we) else np.nan
    res = {
        "doi_tuong": name, "so_ngay_du": len(full),
        "m3_ngay_tb": round(full["m3_ngay"].mean(), 0), "m3_ngay_cv_%": round(100 * full["m3_ngay"].std() / full["m3_ngay"].mean(), 1),
        "gio_thap_nhat": hourly.idxmin() + "h", "gio_cao_nhat": hourly.idxmax() + "h",
        "dinh_chia_tb": round(hourly.max() / mean_flow, 2),
        "luu_luong_dem_tv": round(full["luu_luong_dem"].median(), 2),
        "dem_chia_tb_%": round(full["dem_chia_tb_%"].median(), 0),
        "dem_cv_%": round(100 * full["luu_luong_dem"].std() / full["luu_luong_dem"].mean(), 1),
        "lech_cuoi_tuan_m3h": round(we_diff, 2), "dao_dong_ngay_m3h": round(spread, 2),
        "so_ngay_cuoi_tuan": int(sum(pd.to_datetime(full.index).dayofweek >= 5)),
    }
    p = d["pressure"]
    if p.notna().sum() > 100:
        both = d.dropna(subset=["flow", "pressure"])
        hp = both.groupby(both.index.hour).median()
        slope = np.polyfit(hp["flow"], hp["pressure"], 1)[0] if len(hp) > 5 else np.nan
        res.update({
            "ap_luc_tv_m": round(p.median(), 2), "ap_luc_p5_m": round(p.quantile(0.05), 2), "ap_luc_p95_m": round(p.quantile(0.95), 2),
            "ap_luc_dem_m": round(p.between_time(*NIGHT).median(), 2),
            "ap_luc_gio_cao_diem_m": round(hp.loc[hp["flow"].idxmax(), "pressure"], 2),
            "ap_giam_m_moi_m3h": round(slope, 3),
            "tuong_quan_Q_P_15p": round(both["flow"].corr(both["pressure"]), 2),
        })
    return res


def billing() -> pd.DataFrame:
    """Billed m³/day by DMA (customer files from Hawacom GIS export) next to metered m³/day."""
    rows = []
    o44 = next(LOGGER.glob("dma_O_44_*"))
    k = json.loads((o44 / "2_khach_hang.geojson").read_text(encoding="utf-8"))
    dma = {str(f["properties"].get("maKhachHang")): f["properties"].get("maDMA") or "chưa gán DMA" for f in k["features"]}
    t = pd.read_csv(o44 / "tieuthu.csv", dtype={"maKhachHang": str})
    t["dma"] = t["maKhachHang"].map(dma)
    for mcol, days, label in (("T11_2026", 30, "11/2026"), ("T12_2026", 31, "12/2026")):
        g = t.groupby("dma")[mcol].sum()
        for d, v in g.items():
            rows.append({"vung": f"Ô 44 / {d}", "ky_hoa_don": label, "khach": int((t["dma"] == d).sum()), "m3_ngay_hoa_don": round(v / days, 0)})
        rows.append({"vung": "Ô 44 (tất cả)", "ky_hoa_don": label, "khach": len(t), "m3_ngay_hoa_don": round(g.sum() / days, 0)})
    d34 = next(LOGGER.glob("dma_34-*"))
    x = pd.read_excel(d34 / "034_DSKHTieuThu.xlsx")
    for th, days in ((11, 30), (12, 31)):
        s = x[x.thang == th]
        rows.append({"vung": "34-DMA1 (danh sách khách của BD75)", "ky_hoa_don": f"{th}/2026", "khach": s.makhachhang.nunique(),
                     "m3_ngay_hoa_don": round(s.tieuThu.sum() / days, 0)})
    return pd.DataFrame(rows)


def figures(name: str, d: pd.DataFrame, prof: pd.DataFrame, day: pd.DataFrame) -> go.Figure:
    has_p = d["pressure"].notna().sum() > 100
    fig = make_subplots(rows=2, cols=2, column_widths=[0.62, 0.38], vertical_spacing=0.14, horizontal_spacing=0.07,
                        specs=[[{"secondary_y": True}, {}], [{"secondary_y": True}, {}]],
                        subplot_titles=("Số đo 15 phút theo thời gian", "Một ngày điển hình (trung vị, vùng 10–90%)",
                                        "Mỗi ngày: m³/ngày và lưu lượng đêm 01–05h", "Áp lực theo lưu lượng (15 phút)" if has_p else ""))
    fig.add_trace(go.Scatter(x=d.index, y=d["flow"], name="Lưu lượng (m³/h)", line=dict(width=1, color="#2a6fdb")), 1, 1)
    if has_p:
        fig.add_trace(go.Scatter(x=d.index, y=d["pressure"], name="Áp lực (m)", line=dict(width=1, color="#d97706")), 1, 1, secondary_y=True)
    for dt, color, band in (("Ngày thường", "#2a6fdb", "rgba(42,111,219,0.13)"), ("Cuối tuần", "#16a34a", "rgba(22,163,74,0.13)")):
        p = prof[prof.day_type == dt]
        if p.empty:
            continue
        fig.add_trace(go.Scatter(x=p.slot, y=p.p90, line=dict(width=0), showlegend=False, hoverinfo="skip"), 1, 2)
        fig.add_trace(go.Scatter(x=p.slot, y=p.p10, fill="tonexty", line=dict(width=0), fillcolor=band,
                                 showlegend=False, hoverinfo="skip"), 1, 2)
        fig.add_trace(go.Scatter(x=p.slot, y=p.p50, name=dt, line=dict(color=color)), 1, 2)
    x = pd.to_datetime(day.index)
    fig.add_trace(go.Bar(x=x, y=day["m3_ngay"].where(day["khung"] >= FULL_DAY_FRAMES - 2), name="m³/ngày (ngày đủ số)",
                         marker_color="#94a3b8"), 2, 1)
    fig.add_trace(go.Scatter(x=x, y=day["luu_luong_dem"], name="Lưu lượng đêm (m³/h)", mode="lines+markers",
                             line=dict(color="#7c3aed")), 2, 1, secondary_y=True)
    if has_p:
        both = d.dropna(subset=["flow", "pressure"])
        fig.add_trace(go.Scatter(x=both["flow"], y=both["pressure"], mode="markers", name="Q–P",
                                   marker=dict(size=3, opacity=0.25, color=both.index.hour, colorscale="Twilight")), 2, 2)
        fig.update_xaxes(title_text="Lưu lượng (m³/h)", row=2, col=2)
        fig.update_yaxes(title_text="Áp lực (m)", row=2, col=2)
    fig.update_xaxes(nticks=12, row=1, col=2)
    fig.update_layout(title=name, height=680, margin=dict(t=70, l=50, r=30, b=40), legend=dict(orientation="h", y=-0.08),
                      template="plotly_white", font=dict(family="system-ui", size=12))
    return fig


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    r, m = load()
    ents = entities(r, m)
    q_rows, s_rows, figs, drops = [], [], [], []
    for name, (d, regime_start) in ents.items():
        q = quality(name, d, regime_start)
        q_rows.append(q)
        w = window(d, q)
        prof, day = profile(w), daily(d)
        slug = "".join(ch if ch.isalnum() else "_" for ch in name)[:40]
        prof.to_csv(OUT / f"profile_{slug}.csv", index=False)
        day.to_csv(OUT / f"daily_{slug}.csv")
        d.to_csv(OUT / f"frames_{slug}.csv")
        s_rows.append(summary(name, w, prof, daily(w)))
        drops += pressure_drops(name, d)
        figs.append(figures(name, d, prof, day))
    qd, sd, bd = pd.DataFrame(q_rows), pd.DataFrame(s_rows), billing()
    qd.to_csv(OUT / "chat_luong.csv", index=False)
    sd.to_csv(OUT / "tom_tat.csv", index=False)
    bd.to_csv(OUT / "hoa_don.csv", index=False)
    dd = pd.DataFrame(drops)
    dd.to_csv(OUT / "mat_ap.csv", index=False)
    html = ["<html><head><meta charset='utf-8'><title>Hiểu dữ liệu — Hà Nội</title>"
            "<style>body{font-family:system-ui;margin:24px;max-width:1400px}table{border-collapse:collapse;font-size:12px}"
            "td,th{border:1px solid #ddd;padding:3px 6px}th{background:#f1f5f9}</style></head><body>",
            "<h1>Bước 1 — Hiểu dữ liệu lưu lượng, áp lực (Hà Nội)</h1>",
            "<h2>Chất lượng số</h2>", qd.to_html(index=False), "<h2>Tóm tắt (từ ngày dữ liệu đủ liên tục)</h2>",
            sd.to_html(index=False), "<h2>Hoá đơn (m³/ngày)</h2>", bd.to_html(index=False),
            "<h2>Mất áp (áp lực &lt; 50% trung vị và tụt ≥ 5 m)</h2>", dd.to_html(index=False)]
    for i, f in enumerate(figs):
        html.append(f.to_html(full_html=False, include_plotlyjs=(i == 0)))
    (REPORTS / "hieu-du-lieu.html").write_text("\n".join(html) + "</body></html>", encoding="utf-8")
    pd.set_option("display.width", 250, "display.max_columns", 30)
    print(qd.to_string(index=False)); print(); print(sd.to_string(index=False)); print(); print(bd.to_string(index=False)); print(); print(dd.to_string(index=False))


if __name__ == "__main__":
    main()
