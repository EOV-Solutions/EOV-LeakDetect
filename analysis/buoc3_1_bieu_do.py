"""Bước 3.1 — biểu đồ luật đêm, chỉ đọc file của buoc3_1_luat_dem.py.

Input : reports/buoc3-1/*.csv, reports/buoc2-1/doi_tuong.csv
Output: reports/buoc3-1.html
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go

sys.path.insert(0, str(Path(__file__).parent))
from buoc3_1_luat_dem import IN, OUT, statistics  # noqa: E402

INK, INK2, CRIT, BAND = "#191919", "#666666", "#dc3c3d", "rgba(37,125,224,0.16)"
FAM = {"MW": ("7 đêm gần nhất cao hơn 28 đêm trước (Mann–Whitney)", "#257de0"),
       "M7": ("Trung vị 7 đêm so 28 đêm trước", "#f47230"),
       "NC": ("N đêm liền vượt dải", "#00b894"),
       "CUSUM": ("CUSUM", "#f2a600"),
       "MW+1DEM": ("Mann–Whitney hoặc 1 đêm vượt xa", "#ee7fac")}
CHOSEN = ("MW", "a=0.01")
LAYOUT = dict(template="plotly_white", font=dict(family="system-ui", size=12, color=INK),
              margin=dict(l=60, r=30, t=60, b=50), legend=dict(orientation="h", y=1.12, x=0, font=dict(size=11)))


def main5(d: pd.DataFrame) -> pd.DataFrame:
    return d[~d.doi_tuong.str.contains("44.1")]


def frontier(fa: pd.DataFrame, b: pd.DataFrame, shape: str, size: int) -> go.Figure:
    F = main5(fa).groupby(["luat", "tham_so"]).su_kien_nham_moi_thang.mean()
    b5 = main5(b)
    B = b5[(b5.dang == shape) & (b5["co_%"] == size)].groupby(["luat", "tham_so"])["bat_14_dem_%"].mean()
    fig = go.Figure()
    for fam, (name, color) in FAM.items():
        x = pd.DataFrame({"fa": F.loc[fam], "bat": B.loc[fam]}).sort_values("fa")
        # best catch reachable at or below each false rate (the family's frontier)
        x["best"] = x.bat.cummax()
        fig.add_scatter(x=x.fa, y=x.best, mode="lines+markers", name=name, line=dict(color=color, width=3 if fam == "MW" else 2),
                        marker=dict(size=6), customdata=x.index,
                        hovertemplate="%{customdata}<br>%{x:.2f} sự kiện nhầm/DMA/tháng<br>bắt %{y:.0f}%<extra>" + name + "</extra>")
    fig.add_vline(x=float(F.loc[CHOSEN]), line=dict(color=INK2, dash="dot"), annotation_text="luật chọn")
    kind = "bậc (tăng đột ngột)" if shape == "bac" else "dốc (tăng dần trong 14 đêm)"
    fig.update_layout(**LAYOUT, height=420, title=f"Rò +{size}% lưu lượng đêm, dạng {kind}: % bắt trong 14 đêm theo mức báo nhầm",
                      xaxis=dict(title="Sự kiện nhầm mỗi DMA mỗi tháng (mô phỏng không có rò)", range=[0, 1.0]),
                      yaxis=dict(title="% bắt được trong 14 đêm", range=[0, 102]))
    return fig


def by_size(b: pd.DataFrame) -> go.Figure:
    b5 = main5(b)
    x = b5[(b5.luat == CHOSEN[0]) & (b5.tham_so == CHOSEN[1])]
    g = x.groupby(["dang", "co_%"])[["bat_7_dem_%", "bat_14_dem_%"]].mean().reset_index()
    fig = go.Figure()
    for shape, color, name in (("bac", "#257de0", "Bậc"), ("doc", "#f47230", "Dốc")):
        h = g[g.dang == shape]
        fig.add_scatter(x=h["co_%"], y=h["bat_14_dem_%"], name=f"{name}, trong 14 đêm", line=dict(color=color, width=2),
                        mode="lines+markers", marker=dict(size=8))
        fig.add_scatter(x=h["co_%"], y=h["bat_7_dem_%"], name=f"{name}, trong 7 đêm", line=dict(color=color, width=2, dash="dash"),
                        mode="lines+markers", marker=dict(size=8))
    fig.update_layout(**LAYOUT, height=400, title="Luật chọn: % rò giả bị bắt theo cỡ (5 DMA có đồng hồ riêng)",
                      xaxis=dict(title="Cỡ rò, % lưu lượng đêm của DMA", tickvals=sorted(g["co_%"].unique())),
                      yaxis=dict(title="% bị bắt", range=[0, 102]))
    return fig


def real_night(nv: pd.DataFrame, title: str, opened: list) -> go.Figure:
    v = nv.trung_vi[nv.hop_le]
    x = v.to_numpy()
    B = [x[max(0, i - 28):i] for i in range(len(x))]
    med = np.array([np.median(b) if len(b) >= 7 else np.nan for b in B])
    sig = np.array([max(1.4826 * np.median(np.abs(b - np.median(b))), 0.03 * np.median(b)) if len(b) >= 7 else np.nan for b in B])
    p = statistics(x)["mw_p"]
    fig = go.Figure()
    fig.add_scatter(x=v.index, y=med + 3 * sig, mode="lines", line=dict(width=0), showlegend=False, hoverinfo="skip")
    fig.add_scatter(x=v.index, y=med - 3 * sig, mode="lines", fill="tonexty", fillcolor=BAND, line=dict(width=0), name="Dải 1 đêm (2a, z = 3)", hoverinfo="skip")
    fig.add_scatter(x=v.index, y=med, name="Mức nền (28 đêm trước)", line=dict(color="#257de0", width=2), mode="lines+markers")
    fig.add_scatter(x=v.index, y=v, name="Lưu lượng đêm (trung vị 01–05 h)", line=dict(color=INK, width=2), mode="lines+markers",
                    customdata=p, hovertemplate="%{y:.2f} m³/h<br>p (7 đêm so 28 đêm) = %{customdata:.3f}<extra></extra>")
    if opened:
        o = v[v.index.isin(pd.to_datetime(opened))]
        fig.add_scatter(x=o.index, y=o.values, mode="markers+text", text=["Mở sự kiện"] * len(o), textposition="top center",
                        name="Luật chọn mở sự kiện", marker=dict(color=CRIT, size=13, symbol="triangle-up", line=dict(color="white", width=2)))
    fig.update_layout(**LAYOUT, height=360, title=title, yaxis=dict(title="m³/h"))
    return fig


def main() -> None:
    fa, b, r = (pd.read_csv(OUT / f) for f in ("bao_nham.csv", "bat.csv", "thuc_te.csv"))
    names = pd.read_csv(IN / "doi_tuong.csv")
    first = True

    def html(fig: go.Figure) -> str:
        nonlocal first
        s = fig.to_html(full_html=False, include_plotlyjs="inline" if first else False, config={"displaylogo": False})
        first = False
        return s

    F = fa.groupby(["luat", "tham_so"]).su_kien_nham_moi_thang.mean()
    best = []
    for fam in FAM:
        for lab in F.loc[fam].index:
            m5 = main5(fa)
            fa5 = m5[(m5.luat == fam) & (m5.tham_so == lab)].su_kien_nham_moi_thang.mean()
            if fa5 > 0.25:
                continue
            b5 = main5(b)
            g = b5[(b5.luat == fam) & (b5.tham_so == lab)].groupby(["dang", "co_%"])["bat_14_dem_%"].mean()
            real = r[(r.luat == fam) & (r.tham_so == lab)]
            best.append({"Luật": FAM[fam][0], "Tham số": lab, "Nhầm/DMA/tháng": round(fa5, 2),
                         "Bậc +10%": g[("bac", 10)], "Bậc +20%": g[("bac", 20)], "Dốc +10%": g[("doc", 10)], "Dốc +20%": g[("doc", 20)],
                         "Số thật: mở sự kiện": "; ".join(f"{d.split('(')[0].replace('DMA ', '')} {', '.join(pd.to_datetime(x.dem_mo).dt.strftime('%d/%m'))}"
                                                        for d, x in real.groupby("doi_tuong")) or "không"})
    bt = pd.DataFrame(best)
    bt["_s"] = bt[["Bậc +10%", "Bậc +20%", "Dốc +10%", "Dốc +20%"]].mean(axis=1)
    bt = bt.sort_values("_s", ascending=False).groupby("Luật").head(2).drop(columns="_s")
    bt[["Bậc +10%", "Bậc +20%", "Dốc +10%", "Dốc +20%"]] = bt[["Bậc +10%", "Bậc +20%", "Dốc +10%", "Dốc +20%"]].round(0)

    s = ["<html><head><meta charset='utf-8'><title>Bước 3.1 — Luật đêm</title><style>"
         "body{font-family:system-ui;margin:24px auto;max-width:1200px;color:#191919}"
         "h2{margin-top:40px;border-top:1px solid #e5e5e5;padding-top:16px}.note{color:#666;max-width:950px}"
         "table.t{border-collapse:collapse;font-size:13px}table.t td,table.t th{padding:4px 10px;border-bottom:1px solid #eee;text-align:right}"
         "table.t td:first-child,table.t th:first-child{text-align:left}</style></head><body>",
         "<h1>Bước 3.1 — Luật đêm: từ lưu lượng đêm tới sự kiện nghi rò</h1>",
         "<p class='note'>Mô phỏng 1 năm đêm cho từng DMA từ chính độ nhiễu thật của nó (đã bỏ xu hướng), rồi thêm rò giả dạng bậc "
         "hoặc dốc. Mức nền tính lại trên chuỗi đã thêm rò, nên hiện tượng 'học rò thành bình thường' có trong phép thử. "
         "DMA 44.1 (vào − ra) tính riêng vì quá nhiễu.</p>",
         "<h2>1. Cùng mức báo nhầm, luật nào bắt nhiều hơn</h2>",
         html(frontier(fa, b, "bac", 10)), html(frontier(fa, b, "doc", 10)),
         "<h3>Hai tham số tốt nhất của mỗi luật, ở mức ≤ 0,25 sự kiện nhầm/DMA/tháng (% bắt trong 14 đêm)</h3>",
         bt.to_html(index=False, border=0, classes="t"),
         "<h2>2. Luật chọn: bắt được rò cỡ nào, sau bao lâu</h2>", html(by_size(b)),
         "<h2>3. Luật chọn trên số thật 26/11–16/12</h2>",
         "<p class='note'>Luật cần ít nhất 14 đêm hợp lệ (7 đêm gần nhất + 7 đêm trước đó), nên trên số thật chỉ xét được vài đêm cuối "
         "của mỗi DMA; DMA 44.4 (9 đêm) chưa xét được.</p>"]
    chosen_real = r[(r.luat == CHOSEN[0]) & (r.tham_so == CHOSEN[1])]
    for _, t in names[names.dai_luong == "flow"].iterrows():
        nv = pd.read_csv(OUT / f"dem_{t.slug}.csv", index_col=0, parse_dates=True)
        opened = chosen_real[chosen_real.doi_tuong == t.doi_tuong].dem_mo.tolist()
        s.append(html(real_night(nv, t.doi_tuong, opened)))
    s.append("</body></html>")
    (OUT.parent / "buoc3-1.html").write_text("\n".join(s), encoding="utf-8")


if __name__ == "__main__":
    main()
