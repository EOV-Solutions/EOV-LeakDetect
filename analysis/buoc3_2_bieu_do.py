"""Bước 3.2 — biểu đồ luật 15 phút, chỉ đọc file của buoc3_2_luat_15p.py.

Input : reports/buoc3-2/*.csv, reports/buoc2-2/dai_15p_*.csv
Output: reports/buoc3-2.html
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go

sys.path.insert(0, str(Path(__file__).parent))
from buoc3_2_luat_15p import BAND_DIR, IN, OUT  # noqa: E402

INK, INK2, CRIT, BAND = "#191919", "#666666", "#dc3c3d", "rgba(37,125,224,0.16)"
FAM = {"KM": ("k trên m khung vượt", "#257de0"), "MA": ("Trung bình m khung", "#f47230"), "CUSUM": ("CUSUM", "#00b894")}
CHOSEN = ("KM", "k=4,m=4,z=2.5")
LAYOUT = dict(template="plotly_white", font=dict(family="system-ui", size=12, color=INK),
              margin=dict(l=60, r=30, t=60, b=50), legend=dict(orientation="h", y=1.12, x=0, font=dict(size=11)))


def pooled(b: pd.DataFrame) -> pd.DataFrame:
    b = b[b.doi_tuong != "DMA 44.1"]
    return (b.assign(w=b["bat_%"] * b.lan_thu).groupby(["luat", "tham_so", "keo_dai", "co_%"])
            .agg(w=("w", "sum"), n=("lan_thu", "sum")).assign(bat=lambda x: x.w / x.n).bat.reset_index())


def fig_points(fa: pd.DataFrame, b: pd.DataFrame, dur: str, size: int) -> go.Figure:
    f5 = fa[fa.doi_tuong != "DMA 44.1"].groupby(["luat", "tham_so"]).su_kien.sum()
    days = int(fa[(fa.doi_tuong != "DMA 44.1")].groupby("doi_tuong").ngay.first().sum())
    p = pooled(b)
    p = p[(p.keo_dai == dur) & (p["co_%"] == size)].set_index(["luat", "tham_so"]).bat
    fig = go.Figure()
    rng = np.random.default_rng(1)
    for fam, (name, color) in FAM.items():
        x = pd.DataFrame({"sk": f5.loc[fam], "bat": p.loc[fam]})
        fig.add_scatter(x=x.sk + rng.uniform(-0.12, 0.12, len(x)), y=x.bat, mode="markers", name=name,
                        marker=dict(color=color, size=8, line=dict(color="white", width=1)), customdata=x.index,
                        hovertemplate="%{customdata}<br>bắt %{y:.0f}%<extra>" + name + "</extra>")
    c = (f5.loc[CHOSEN], p.loc[CHOSEN])
    fig.add_scatter(x=[c[0]], y=[c[1]], mode="markers+text", text=["luật chọn"], textposition="middle right",
                    marker=dict(color=INK, size=14, symbol="diamond-open", line=dict(width=2)), name="Luật chọn")
    fig.update_layout(**LAYOUT, height=420,
                      title=f"Vỡ ống giả +{size}% kéo dài {dur}: % bị bắt theo số sự kiện nhầm trên số thật ({days} DMA-ngày, 5 DMA)",
                      xaxis=dict(title="Số sự kiện nhầm trên toàn bộ số thật (mỗi điểm là một bộ tham số)", dtick=1),
                      yaxis=dict(title="% bị bắt", range=[0, 102]))
    return fig


def fig_size(b: pd.DataFrame) -> go.Figure:
    p = pooled(b)
    p = p[(p.luat == CHOSEN[0]) & (p.tham_so == CHOSEN[1])]
    fig = go.Figure()
    for dur, color in (("2 giờ", "#257de0"), ("6 giờ", "#f47230")):
        x = p[p.keo_dai == dur]
        fig.add_scatter(x=x["co_%"], y=x.bat, name=f"Kéo dài {dur}", mode="lines+markers", line=dict(color=color, width=2),
                        marker=dict(size=8))
    fig.update_layout(**LAYOUT, height=380, title="Luật chọn: % vỡ ống giả bị bắt theo cỡ (5 DMA có đồng hồ riêng)",
                      xaxis=dict(title="Cỡ, % lưu lượng trung bình của DMA", tickvals=sorted(p["co_%"].unique())),
                      yaxis=dict(title="% bị bắt", range=[0, 102]))
    return fig


def fig_event(slug: str, title: str, start: str, end: str) -> go.Figure:
    d = pd.read_csv(BAND_DIR / f"dai_15p_{slug}.csv", index_col=0, parse_dates=True)[start:end]
    fig = go.Figure()
    fig.add_scatter(x=d.index, y=d["2b_res_upper"], mode="lines", line=dict(width=0), showlegend=False, hoverinfo="skip")
    fig.add_scatter(x=d.index, y=d["2b_res_lower"], mode="lines", fill="tonexty", fillcolor=BAND, line=dict(width=0),
                    name="Dải bình thường", hoverinfo="skip")
    fig.add_scatter(x=d.index, y=d["2b_res_normal"], name="Đường bình thường", line=dict(color="#257de0", width=2))
    fig.add_scatter(x=d.index, y=d.value, name="Số đo thực", line=dict(color=INK, width=2))
    fig.update_layout(**LAYOUT, height=340, title=title, yaxis=dict(title="m³/h"), hovermode="x unified")
    return fig


def main() -> None:
    fa, b, r, k = (pd.read_csv(OUT / f) for f in ("bao_nham.csv", "bat.csv", "thuc_te.csv", "khan.csv"))
    names = pd.read_csv(IN / "doi_tuong.csv")
    slug = {n.split(" (")[0].removeprefix("DMA "): s for n, s in zip(names.doi_tuong, names.slug)}
    first = True

    def html(fig: go.Figure) -> str:
        nonlocal first
        s = fig.to_html(full_html=False, include_plotlyjs="inline" if first else False, config={"displaylogo": False})
        first = False
        return s

    urg = k[k.phan.str.startswith("vỡ")].pivot_table(index="phan", columns="doi_tuong", values="gia_tri").reset_index()
    urg.columns.name = None
    s = ["<html><head><meta charset='utf-8'><title>Bước 3.2 — Luật 15 phút</title><style>"
         "body{font-family:system-ui;margin:24px auto;max-width:1200px;color:#191919}"
         "h2{margin-top:40px;border-top:1px solid #e5e5e5;padding-top:16px}.note{color:#666;max-width:950px}"
         "table.t{border-collapse:collapse;font-size:13px}table.t td,table.t th{padding:4px 10px;border-bottom:1px solid #eee;text-align:right}"
         "table.t td:first-child,table.t th:first-child{text-align:left}</style></head><body>",
         "<h1>Bước 3.2 — Luật 15 phút: bắt vỡ ống, cờ gấp</h1>",
         "<p class='note'>Báo nhầm đếm trên số thật, không mô phỏng (50 DMA-ngày ở 5 DMA có đồng hồ riêng; mỗi sự kiện nhầm ≈ 0,6 "
         "sự kiện/DMA/tháng). Vỡ ống giả: cộng thêm vào ngày thật, mỗi 2 giờ một lần, kéo dài 2 hoặc 6 giờ.</p>",
         "<h2>1. So các luật</h2>", html(fig_points(fa, b, "2 giờ", 50)), html(fig_points(fa, b, "6 giờ", 30)),
         "<h2>2. Luật chọn: 1 giờ liền (4 khung) vượt đường bình thường quá 2,5 độ dao động</h2>", html(fig_size(b)),
         "<h2>3. Hai sự kiện luật chọn mở trên số thật</h2>",
         html(fig_event(slug["Ô 44"], "Ô 44, thứ Bảy 05/12: buổi trưa cao hơn bình thường khoảng 20 m³/h trong 1,5 giờ", "2026-12-05", "2026-12-05 23:45")),
         html(fig_event(slug["DMA 44.2"], "DMA 44.2, 15–16/12: đêm 16/12 cao (cũng là DMA luật đêm mở sự kiện)", "2026-12-15", "2026-12-16 23:45")),
         "<h2>4. Cờ gấp: lưu lượng tăng cùng lúc áp lực của chính DMA giảm</h2>",
         "<p class='note'>Trên số thật: không khung nào bị gắn gấp. Vỡ ống giả kéo dài 2 giờ kèm áp lực giảm giả (% được gắn gấp):</p>",
         urg.to_html(index=False, border=0, classes="t"), "</body></html>"]
    (OUT.parent / "buoc3-2.html").write_text("\n".join(s), encoding="utf-8")


if __name__ == "__main__":
    main()
