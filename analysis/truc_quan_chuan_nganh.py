"""Mẫu các kiểu biểu đồ chuẩn ngành nước (quản lý DMA / thất thoát), vẽ trên số thật Hà Nội, để chọn kiểu hiển thị.

Input : reports/buoc2-1/ (du_bao_15p_*, du_bao_dem_*, doi_tuong.csv), reports/hieu-du-lieu/hoa_don.csv
Output: reports/truc-quan-chuan-nganh.html
Bands here are PROVISIONAL (min–max envelope of the same slots in the 28 days before, as 2b) until bước 2.2.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

sys.path.insert(0, str(Path(__file__).parent))
from buoc2_1_duong_binh_thuong import MIN_DAYS, NIGHT_HOURS, OUT, WINDOW_DAYS, day_matrix  # noqa: E402

REPORTS = OUT.parent
INK, INK2, GRID = "#191919", "#666666", "#e5e5e5"
ACTUAL, NORMAL, FIXED = INK, "#257de0", "#f47230"     # text ink; series slot 1 (blue); slot 2 (orange)
BAND = "rgba(37,125,224,0.16)"
CRIT = "#dc3c3d"                                       # status: critical (always with label/marker)
PRESSURE_OF = {"Ô 44": "70101", "DMA 44.2": "70201", "DMA 44.3": "70301", "DMA 44.4": "70401", "34-DMA1": "81087"}
BILL_OF = {"Ô 44": "Ô 44 (tất cả)", "DMA 44.2": "Ô 44 / DMA 44.2", "DMA 44.3": "Ô 44 / DMA 44.3",
           "DMA 44.4": "Ô 44 / DMA 44.4", "DMA 44.1": "Ô 44 / DMA 44.1",
           "34-DMA1": "34-DMA1 (danh sách khách của BD75)"}
LAYOUT = dict(template="plotly_white", font=dict(family="system-ui", size=12, color=INK),
              margin=dict(l=60, r=30, t=60, b=50), hovermode="x unified",
              legend=dict(orientation="h", y=1.08, x=0, font=dict(size=11)))


def short(name: str) -> str:
    return name.removeprefix("DMA ").split(" (")[0]


def provisional_band(x: pd.Series, excluded: pd.Series, dense_from: pd.Timestamp) -> pd.DataFrame:
    """Per day D: min–max envelope of slots k±1 on same-type days in the 28 days before D (same data as 2b)."""
    mat = day_matrix(x.where(~excluded))
    lo, hi = pd.Series(np.nan, index=x.index), pd.Series(np.nan, index=x.index)
    for D in mat.index[mat.index >= dense_from]:
        win = mat[(mat.index >= max(D - pd.Timedelta(days=WINDOW_DAYS), dense_from)) & (mat.index < D)].dropna(how="all")
        if len(win) < MIN_DAYS:
            continue
        same = (win.index.dayofweek >= 5) == (D.dayofweek >= 5)
        a = win[same].to_numpy() if same.sum() >= 3 else win.to_numpy()
        cols = [[(k - 1) % 96, k, (k + 1) % 96] for k in range(96)]
        p10 = np.array([np.nanmin(a[:, c]) for c in cols])
        p90 = np.array([np.nanmax(a[:, c]) for c in cols])
        idx = x.index[(x.index >= D) & (x.index < D + pd.Timedelta("1D"))]
        s = idx.hour * 4 + idx.minute // 15
        lo.loc[idx], hi.loc[idx] = p10[s], p90[s]
    return pd.DataFrame({"lo": lo, "hi": hi})


def fig_water_balance(names: pd.DataFrame) -> go.Figure:
    """IWA water balance (simplified): system input volume vs billed authorised consumption, Nov 2026."""
    bill = pd.read_csv(REPORTS / "hieu-du-lieu" / "hoa_don.csv")
    rows = []
    for _, t in names[names.dai_luong == "flow"].iterrows():
        f = pd.read_csv(OUT / f"du_bao_15p_{t.slug}.csv", index_col=0, parse_dates=True)
        v = f.value.where(~f.excluded.astype(bool))[pd.Timestamp(t.dense_from):"2026-12-16"]
        daily = v.groupby(v.index.normalize()).agg(["mean", "count"])
        inflow = float(daily.loc[daily["count"] >= 90, "mean"].mean() * 24)
        b = bill[(bill.vung == BILL_OF[short(t.doi_tuong)]) & (bill.ky_hoa_don == "11/2026")]["m3_ngay_hoa_don"]
        rows.append({"dma": short(t.doi_tuong), "vao": inflow, "hd": float(b.iloc[0]) if len(b) else np.nan})
    d = pd.DataFrame(rows).sort_values("vao", ascending=False)
    d["that_thoat"] = d.vao - d.hd
    fig = go.Figure()
    fig.add_bar(y=d.dma, x=d.vao, name="Nước cấp vào (đồng hồ)", orientation="h", marker_color=NORMAL,
                hovertemplate="%{y}: %{x:,.0f} m³/ngày<extra>Cấp vào</extra>")
    fig.add_bar(y=d.dma, x=d.hd, name="Hoá đơn tháng 11", orientation="h", marker_color=FIXED,
                hovertemplate="%{y}: %{x:,.0f} m³/ngày<extra>Hoá đơn</extra>")
    for _, r in d.iterrows():
        txt = f"chênh {r.that_thoat:+,.0f} m³/ngày ({100 * r.that_thoat / r.vao:+.0f}%)" if pd.notna(r.hd) else "chưa có hoá đơn"
        fig.add_annotation(y=r.dma, x=max(r.vao, r.hd if pd.notna(r.hd) else 0), text=txt, showarrow=False,
                           xanchor="left", xshift=6, font=dict(color=INK2, size=11))
    fig.update_layout(**{**LAYOUT, "hovermode": "closest"}, barmode="group", bargap=0.35, bargroupgap=0.1,
                      title="Cân bằng nước kiểu IWA (rút gọn): nước cấp vào so với nước có hoá đơn",
                      height=380, xaxis_title="m³/ngày")
    fig.update_xaxes(range=[0, d.vao.max() * 1.35])
    return fig


def figs_for(t: pd.Series) -> list[tuple[str, str, go.Figure]]:
    name = short(t.doi_tuong)
    dense_from = pd.Timestamp(t.dense_from)
    f = pd.read_csv(OUT / f"du_bao_15p_{t.slug}.csv", index_col=0, parse_dates=True)
    n = pd.read_csv(OUT / f"du_bao_dem_{t.slug}.csv", index_col=0, parse_dates=True)
    f = f[f.index >= dense_from]
    ex = f.excluded.astype(bool)
    band = provisional_band(f.value, ex, dense_from)
    out = []

    # 1. Night flow (MNF-style) with baseline
    n = n[n.index >= dense_from]
    base = n["2a_day"]
    hist = n.value[n.index < n.index.max()]
    mad = [1.4826 * (hist[hist.index < D][-WINDOW_DAYS:] - base[D]).abs().median() if pd.notna(base[D]) else np.nan
           for D in n.index]
    upper = base + 3 * pd.Series(mad, index=n.index).clip(lower=0.03 * base)
    above = n.value > upper
    fig = go.Figure()
    fig.add_scatter(x=n.index, y=upper, name="Mức trên (tạm: +3 × độ phân tán)", line=dict(color=NORMAL, width=1, dash="dot"))
    fig.add_scatter(x=n.index, y=base, name="Mức nền đêm (trung vị các đêm trước)", line=dict(color=NORMAL, width=2))
    fig.add_scatter(x=n.index, y=n.value, name="Lưu lượng đêm thực (TB 01–05 h)", mode="lines+markers",
                    line=dict(color=ACTUAL, width=2), marker=dict(size=8))
    fig.add_scatter(x=n.index[above], y=n.value[above], name="Đêm vượt mức trên", mode="markers",
                    marker=dict(color=CRIT, size=12, symbol="triangle-up", line=dict(color="white", width=2)))
    fig.update_layout(**LAYOUT, title=f"{name} — Lưu lượng đêm theo ngày (kiểu MNF)", height=360,
                      yaxis_title="m³/h", yaxis_rangemode="tozero")
    out.append(("Lưu lượng đêm theo ngày (MNF)",
                "Chuẩn của quản lý DMA (UK, IWA): mỗi đêm một số, so với mức nền. Đêm tăng dần hoặc tăng bậc = dấu hiệu rò. "
                "Đây là biểu đồ quan trọng nhất cho rò nhỏ.", fig))

    # 2. Diurnal profile envelope + latest full day
    days = f.value.groupby(f.index.normalize()).count()
    last = days[days >= 90].index.max()
    d0 = f.loc[last:last + pd.Timedelta("23:45:00")]
    xs = d0.index.strftime("%H:%M")
    fig = go.Figure()
    fig.add_scatter(x=xs, y=band.hi.loc[d0.index], line=dict(width=0), showlegend=False, hoverinfo="skip")
    fig.add_scatter(x=xs, y=band.lo.loc[d0.index], fill="tonexty", fillcolor=BAND, line=dict(width=0),
                    name="Đường bao các ngày trước (tạm)", hoverinfo="skip")
    fig.add_scatter(x=xs, y=d0["2b"], name="Đường bình thường (2b)", line=dict(color=NORMAL, width=2))
    fig.add_scatter(x=xs, y=d0.value, name=f"Ngày {last:%d/%m} thực tế", line=dict(color=ACTUAL, width=2))
    fig.update_layout(**LAYOUT, title=f"{name} — Đường đặc trưng ngày, so với ngày {last:%d/%m}", height=360,
                      yaxis_title="m³/h", yaxis_rangemode="tozero")
    fig.update_xaxes(nticks=13)
    out.append(("Đường đặc trưng ngày (profile)",
                "Hình dạng dùng nước 24 giờ bình thường (dải) và một ngày cụ thể đặt lên trên. Người vận hành SCADA quen nhìn kiểu này.",
                fig))

    # 3. Actual vs expected, band, anomalies, fixed threshold
    g = f[f["2b"].notna()]
    b = band.loc[g.index]
    anom = (~ex.loc[g.index]) & ((g.value > b.hi) | (g.value < b.lo))
    fig = go.Figure()
    fig.add_scatter(x=g.index, y=b.hi, line=dict(width=0), showlegend=False, hoverinfo="skip")
    fig.add_scatter(x=g.index, y=b.lo, fill="tonexty", fillcolor=BAND, line=dict(width=0), name="Đường bao các ngày trước (tạm)",
                    hoverinfo="skip")
    fig.add_scatter(x=g.index, y=g["co_dinh"], name="Ngưỡng cố định", line=dict(color=FIXED, width=2, dash="dash"))
    fig.add_scatter(x=g.index, y=g["2b"], name="Đường bình thường (2b)", line=dict(color=NORMAL, width=1.5))
    fig.add_scatter(x=g.index, y=g.value, name="Số đo thực", line=dict(color=ACTUAL, width=1.2))
    fig.add_scatter(x=g.index[anom], y=g.value[anom], name="Điểm ngoài dải", mode="markers",
                    marker=dict(color=CRIT, size=8, line=dict(color="white", width=2)))
    if ex.loc[g.index].any():
        fig.add_scatter(x=g.index, y=g.value.where(ex.loc[g.index]), name="Vận hành (bỏ qua)",
                        line=dict(color="#9c9c9c", width=3))
    fig.update_layout(**LAYOUT, title=f"{name} — Thực tế so với bình thường (3 đường)", height=420, yaxis_title="m³/h",
                      yaxis_rangemode="tozero")
    out.append(("Thực tế so với bình thường (3 đường)",
                "Kiểu 'expected vs actual' của các phần mềm giám sát mạng: số đo, đường bình thường kèm dải, ngưỡng cố định, "
                "chấm đỏ ở điểm ngoài dải.", fig))

    # 4. Heatmap day × hour of % deviation
    h = f[~ex & f["2b"].notna()]
    hh = h.groupby([h.index.normalize(), h.index.hour]).agg(v=("value", "mean"), nb=("2b", "mean"))
    hh["dev"] = 100 * (hh.v - hh.nb) / hh.nb.abs().clip(lower=1e-6)
    z = hh["dev"].unstack()
    lim = float(np.nanpercentile(np.abs(z.to_numpy()), 98)) or 1
    fig = go.Figure(go.Heatmap(z=z.to_numpy(), x=[f"{c:02d}h" for c in z.columns], y=z.index.strftime("%d/%m (%a)"),
                               zmin=-lim, zmax=lim, xgap=2, ygap=2,
                               colorscale=[[0, "#1b64be"], [0.5, "#efefef"], [1, "#ec4647"]],
                               colorbar=dict(title="% lệch"),
                               hovertemplate="%{y} %{x}: %{z:+.0f}%<extra></extra>"))
    fig.update_layout(**{**LAYOUT, "hovermode": "closest"}, title=f"{name} — Lịch nhiệt: lệch so với bình thường theo giờ",
                      height=max(320, 22 * len(z) + 120), yaxis_autorange="reversed")
    out.append(("Lịch nhiệt ngày × giờ",
                "Mỗi ô là một giờ: đỏ = cao hơn bình thường, xanh = thấp hơn. Rò làm cả dải giờ đêm đỏ lên nhiều ngày liền.", fig))

    # 5. Flow and pressure, stacked (no dual axis)
    code = PRESSURE_OF.get(name)
    if code:
        pslug = next(s for s in pd.read_csv(OUT / "doi_tuong.csv").slug if s.startswith(f"ĐH_{code}"))
        p = pd.read_csv(OUT / f"du_bao_15p_{pslug}.csv", index_col=0, parse_dates=True).value
        p = p[p.index >= dense_from]
        fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.06,
                            subplot_titles=("Lưu lượng (m³/h)", f"Áp lực tại đồng hồ {code} (m)"))
        fig.add_scatter(x=f.index, y=f.value, name="Lưu lượng", line=dict(color=ACTUAL, width=1.2), row=1, col=1)
        fig.add_scatter(x=p.index, y=p, name="Áp lực", line=dict(color=NORMAL, width=1.2), row=2, col=1)
        fig.update_layout(**LAYOUT, title=f"{name} — Lưu lượng và áp lực cùng trục thời gian", height=460, showlegend=False)
        out.append(("Lưu lượng và áp lực",
                    "Hai ô xếp chồng, chung trục thời gian (không dùng 2 trục y). Vỡ ống: lưu lượng tăng và áp lực tụt cùng lúc; "
                    "mất áp nguồn: áp lực tụt ở mọi đồng hồ.", fig))

    # 6. Cumulative excess night volume
    ex_night = ((n.value - base) * 24).where(base.notna())
    cum = ex_night.fillna(0).cumsum().where(base.notna())
    fig = go.Figure()
    fig.add_scatter(x=n.index, y=cum, name="Thể tích vượt tích luỹ", mode="lines+markers", line=dict(color=ACTUAL, width=2),
                    marker=dict(size=8), hovertemplate="%{x|%d/%m}: %{y:+,.0f} m³<extra></extra>")
    fig.add_hline(y=0, line=dict(color=INK2, width=1))
    fig.update_layout(**LAYOUT, title=f"{name} — Thể tích vượt tích luỹ (đêm vượt mức nền × 24 h, cộng dồn)", height=340,
                      yaxis_title="m³")
    out.append(("Thể tích vượt tích luỹ",
                "Cộng dồn phần lưu lượng đêm vượt mức nền. Đường đi ngang = bình thường; dốc lên đều = đang mất thêm nước "
                "(ước lượng thô lượng nước rò).", fig))
    return out


def main() -> None:
    names = pd.read_csv(OUT / "doi_tuong.csv")
    flows = names[names.dai_luong == "flow"]
    order = ["DMA 44.2", "Ô 44", "34-DMA1", "DMA 44.3", "DMA 44.4", "DMA 44.1"]
    flows = flows.assign(k=flows.doi_tuong.map(lambda s: order.index(short(s)))).sort_values("k")
    sections, first = [], True

    def html(fig: go.Figure) -> str:
        nonlocal first
        s = fig.to_html(full_html=False, include_plotlyjs="inline" if first else False,
                        config={"displaylogo": False, "responsive": True})
        first = False
        return s

    toc = []
    sections.append("<h2 id='iwa'>0. Cân bằng nước (toàn bộ DMA)</h2><p class='note'>Chuẩn IWA: nước cấp vào − nước có hoá đơn = "
                    "thất thoát (gồm rò thật, sai đồng hồ, lệch kỳ đọc). Dùng để xếp hạng DMA theo tháng, không phát hiện được "
                    "rò theo ngày. Lưu ý: DMA 44.3 và 44.4 chỉ đo riêng được từ 02/12 mà hoá đơn là tháng 11; hoá đơn DMA 44.1 "
                    "chưa gồm 196 khách chưa gán DMA (86 m³/ngày).</p>" + html(fig_water_balance(names)))
    for _, t in flows.iterrows():
        name = short(t.doi_tuong)
        anchor = "".join(c if c.isalnum() else "-" for c in name)
        toc.append(f"<a href='#{anchor}'>{name}</a>")
        parts = [f"<h2 id='{anchor}'>{name}</h2>"]
        for i, (title, note, fig) in enumerate(figs_for(t), 1):
            parts.append(f"<h3>{i}. {title}</h3><p class='note'>{note}</p>" + html(fig))
        sections.append("\n".join(parts))
    page = ["<html><head><meta charset='utf-8'><title>Các kiểu biểu đồ chuẩn ngành — Hà Nội</title><style>"
            "body{font-family:system-ui;margin:24px auto;max-width:1200px;color:#191919}"
            "h2{margin-top:40px;border-top:1px solid #e5e5e5;padding-top:16px}"
            ".note{color:#666;max-width:900px}nav a{margin-right:14px}</style></head><body>",
            "<h1>Các kiểu biểu đồ chuẩn ngành nước — trên số thật Hà Nội</h1>",
            "<p class='note'>Để chọn kiểu hiển thị cho app. Dải ở đây là <b>dải tạm</b>: đường bao nhỏ nhất – lớn nhất cùng khung giờ của "
            "28 ngày trước (như 2b); dải chính thức làm ở bước 2.2. Chấm đỏ = điểm ngoài đường bao, chưa phải cảnh báo.</p>",
            "<nav><a href='#iwa'>Cân bằng nước</a>" + "".join(toc) + "</nav>", *sections, "</body></html>"]
    (REPORTS / "truc-quan-chuan-nganh.html").write_text("\n".join(page), encoding="utf-8")


if __name__ == "__main__":
    main()
