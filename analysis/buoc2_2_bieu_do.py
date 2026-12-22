"""Bước 2.2 — biểu đồ và bảng chứng minh dải bình thường, chỉ đọc file của buoc2_2_dai_binh_thuong.py.

Input : reports/buoc2-2/*.csv, reports/buoc2-1/doi_tuong.csv
Output: reports/buoc2-2.html
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go

sys.path.insert(0, str(Path(__file__).parent))
from buoc2_2_dai_binh_thuong import IN, OUT  # noqa: E402

INK, INK2 = "#191919", "#666666"
CRIT = "#dc3c3d"
BAND = "rgba(37,125,224,0.16)"
# categorical slots in fixed order: chosen method first, fixed threshold second
COLOR = {"2b_res": "#257de0", "co_dinh": "#f47230", "chr2_q": "#00b894", "tfm_q": "#f2a600", "2b_doc": "#ee7fac",
         "2a": "#257de0"}
NAME = {"2b_res": "2b + độ dao động từ sai số quá khứ (chọn)", "co_dinh": "Ngưỡng cố định",
        "chr2_q": "Chronos-2 (tham chiếu)", "tfm_q": "TimesFM 2.5 (tham chiếu)", "2b_doc": "2b + độ dao động theo tài liệu",
        "2a": "2a, 28 đêm trước"}
LAYOUT = dict(template="plotly_white", font=dict(family="system-ui", size=12, color=INK),
              margin=dict(l=60, r=30, t=60, b=50), legend=dict(orientation="h", y=1.1, x=0, font=dict(size=11)))


def short(name: str) -> str:
    return name.removeprefix("DMA ").removeprefix("ĐH ").split(" (")[0]


def fig_tradeoff(t: pd.DataFrame, q: str, col: str, title: str) -> go.Figure:
    x = t[(t.dai_luong == q) & (t.doi_tuong == "Tất cả")]
    fig = go.Figure()
    for m in NAME:
        g = x[x.cach == m].sort_values("diem_ngoai_moi_ngay")
        if g.empty:
            continue
        fig.add_scatter(x=g.diem_ngoai_moi_ngay, y=g[col], mode="lines+markers", name=NAME[m],
                        line=dict(color=COLOR[m], width=3 if m == "2b_res" else 2), marker=dict(size=6),
                        customdata=g.z, hovertemplate="z = %{customdata}<br>%{x:.2f} điểm ngoài/ngày<br>bắt %{y:.0f}%<extra>" + NAME[m] + "</extra>")
    fig.add_vline(x=1, line=dict(color=INK2, dash="dot"), annotation_text="chuẩn tài liệu: ≤ 1 điểm/ngày",
                  annotation_position="top right")
    fig.update_layout(**LAYOUT, title=title, height=430,
                      xaxis=dict(title="Điểm ngoài dải mỗi ngày trên số thật chưa thêm gì (báo nhầm)", range=[0, 4]),
                      yaxis=dict(title="% bất thường giả bị bắt", range=[0, 102]))
    return fig


def fig_per_dma(t: pd.DataFrame) -> go.Figure:
    x = t[(t.dai_luong == "flow") & (t.doi_tuong != "Tất cả")]
    fig = go.Figure()
    dmas = sorted(x.doi_tuong.unique(), key=lambda s: short(s))
    for m in NAME:
        if m == "2a" or x[x.cach == m].empty:
            continue
        vals = []
        for d in dmas:
            g = x[(x.cach == m) & (x.doi_tuong == d)].sort_values("diem_ngoai_moi_ngay")
            vals.append(float(np.interp(1.0, g.diem_ngoai_moi_ngay, g["bat_+30%"])))
        fig.add_bar(x=[short(d) for d in dmas], y=vals, name=NAME[m], marker_color=COLOR[m],
                    hovertemplate="%{x}: bắt %{y:.0f}%<extra>" + NAME[m] + "</extra>")
    fig.update_layout(**LAYOUT, barmode="group", bargap=0.25, bargroupgap=0.08, height=420,
                      title="Từng DMA: % bất thường +30% bị bắt khi cùng mức báo nhầm 1 điểm/ngày",
                      yaxis=dict(title="% bị bắt", range=[0, 102]))
    return fig


def fig_by_size(r: pd.DataFrame, q: str, order: list[str]) -> go.Figure:
    x = r[r.dai_luong == q]
    fig = go.Figure()
    for m in NAME:
        g = x[x.cach == m]
        if g.empty:
            continue
        p = g.groupby("co").bat.mean().reindex(order) * 100
        fig.add_scatter(x=p.index, y=p.values, mode="lines+markers", name=NAME[m],
                        line=dict(color=COLOR[m], width=3 if m in ("2b_res", "2a") else 2), marker=dict(size=8),
                        hovertemplate="%{x}: bắt %{y:.0f}%<extra>" + NAME[m] + "</extra>")
    unit = {"flow": "lưu lượng trung bình của DMA, kéo dài 1 giờ",
            "pressure": "áp lực giảm, kéo dài 1 giờ", "flow_dem": "lưu lượng đêm trung bình"}[q]
    fig.update_layout(**LAYOUT, height=400, title=f"Cỡ bất thường giả và % bị bắt, ở z đã chọn ({unit})",
                      xaxis=dict(title="Cỡ bất thường thêm vào ('Không thêm' = tỉ lệ báo nhầm nền)", type="category"),
                      yaxis=dict(title="% bị bắt", range=[0, 102]))
    return fig


def fig_series(d: pd.DataFrame, title: str, unit: str, night: bool) -> go.Figure:
    m = "2a" if night else "2b_res"
    fig = go.Figure()
    has = d[f"{m}_upper"].notna()
    d = d[has.idxmax():] if has.any() else d
    fig.add_scatter(x=d.index, y=d[f"{m}_upper"], line=dict(width=0), showlegend=False, hoverinfo="skip")
    fig.add_scatter(x=d.index, y=d[f"{m}_lower"], fill="tonexty", fillcolor=BAND, line=dict(width=0),
                    name="Dải bình thường", hoverinfo="skip")
    fig.add_scatter(x=d.index, y=d[f"{m}_normal"], name="Đường bình thường", line=dict(color=COLOR[m], width=2),
                    mode="lines+markers" if night else "lines")
    fig.add_scatter(x=d.index, y=d.value, name="Số đo thực", line=dict(color=INK, width=1.5 if not night else 2),
                    mode="lines+markers" if night else "lines")
    if not night and "co_dinh_upper" in d:
        fig.add_scatter(x=d.index, y=d.co_dinh_upper, name="Ngưỡng cố định", line=dict(color=COLOR["co_dinh"], dash="dash", width=2))
    o = d[d[f"{m}_ngoai"].astype(bool)]
    fig.add_scatter(x=o.index, y=o.value, mode="markers", name="Điểm ngoài dải",
                    marker=dict(color=CRIT, size=9, line=dict(color="white", width=2)))
    if "excluded" in d:
        ex = d.value.where(d.excluded.astype(bool))
        fig.add_scatter(x=d.index, y=ex, name="Khoảng vận hành đã biết (không chấm)", line=dict(color="#9c9c9c", width=4))
    fig.update_layout(**LAYOUT, height=380, title=title, hovermode="x unified", yaxis=dict(title=unit))
    return fig


def table(df: pd.DataFrame) -> str:
    return df.to_html(index=False, border=0, classes="t", na_rep="–")


def main() -> None:
    t = pd.read_csv(OUT / "danh_doi_bao_nham_bat_duoc.csv")
    r = pd.read_csv(OUT / "thu_bat_thuong_gia.csv")
    ev = pd.read_csv(OUT / "danh_gia.csv")
    z = pd.read_csv(OUT / "chon_z.csv")
    ke = pd.read_csv(OUT / "su_kien_da_biet.csv")
    names = pd.read_csv(IN / "doi_tuong.csv")
    first = True

    def html(fig: go.Figure) -> str:
        nonlocal first
        s = fig.to_html(full_html=False, include_plotlyjs="inline" if first else False, config={"displaylogo": False})
        first = False
        return s

    test = ev[(ev.lop == "15p") & (ev.zlab == "z chọn") & ev.phan.str.startswith("kiểm")]
    summ = test.pivot_table(index=["dai_luong", "doi_tuong"], columns="cach", values="diem_ngoai_moi_ngay").reset_index()
    cov = test.pivot_table(index=["dai_luong", "doi_tuong"], columns="cach", values="phu_90_%").reset_index()
    summ.columns.name = cov.columns.name = None
    zt = z[["dai_luong", "lop", "cach", "z_chon", "ngoai_moi_ngay_khi_hieu_chinh"]]
    ke_t = ke[ke.cach != "2b_doc"].pivot_table(index=["doi_tuong"], columns="cach", values="khung_ngoai_dai").reset_index()
    ke_t.columns.name = None

    s = ["<html><head><meta charset='utf-8'><title>Bước 2.2 — Dải bình thường</title><style>"
         "body{font-family:system-ui;margin:24px auto;max-width:1200px;color:#191919}"
         "h2{margin-top:40px;border-top:1px solid #e5e5e5;padding-top:16px}.note{color:#666;max-width:950px}"
         "table.t{border-collapse:collapse;font-size:13px}table.t td,table.t th{padding:4px 10px;border-bottom:1px solid #eee;text-align:right}"
         "table.t td:first-child,table.t th:first-child{text-align:left}</style></head><body>",
         "<h1>Bước 2.2 — Dải bình thường: cách nào tốt, và bằng chứng</h1>",
         "<p class='note'>Dải = đường bình thường ± z × độ dao động; độ dao động chỉ học từ các ngày trước. "
         "z chọn trên ngày ≤ 09/12, kiểm tra trên 10–16/12 (ngày không dùng để chọn). Bất thường giả: cộng thêm vào số thật "
         "của ngày kiểm tra, mỗi 3 giờ một lần, kéo dài 1 giờ; dải của ngày đó không thấy chính ngày đó nên phép thử công bằng.</p>",
         "<h2>1. So công bằng: cùng mức báo nhầm thì cách nào bắt được nhiều hơn</h2>",
         "<p class='note'>Mỗi đường là một cách; đi dọc đường là đổi z. Càng lên trên-trái càng tốt. Đọc tại vạch 1 điểm/ngày.</p>",
         html(fig_tradeoff(t, "flow", "bat_+30%", "Lưu lượng 15 phút: báo nhầm và % bất thường +30% bị bắt (6 DMA gộp)")),
         html(fig_per_dma(t)),
         html(fig_tradeoff(t, "pressure", "bat_−1 m", "Áp lực 15 phút: báo nhầm và % áp lực giảm 1 m bị bắt (5 đồng hồ gộp)")),
         "<h2>2. Ở z đã chọn: bắt được bất thường cỡ nào</h2>",
         html(fig_by_size(r, "flow", ["Không thêm", "+10%", "+20%", "+30%", "+50%", "+75%", "+100%"])),
         html(fig_by_size(r, "pressure", ["Không thêm", "−0.5 m", "−1 m", "−2 m", "−3 m", "−5 m"])),
         html(fig_by_size(r, "flow_dem", ["Không thêm", "+5%", "+10%", "+20%", "+30%", "+50%"])),
         "<h2>3. Bảng số</h2><h3>z đã chọn</h3>", table(zt),
         "<h3>Điểm ngoài dải mỗi ngày, ngày kiểm tra 10–16/12 (mục tiêu ≤ 1)</h3>", table(summ),
         "<h3>% điểm nằm trong khoảng 90% (đúng thì ≈ 90)</h3>", table(cov),
         "<h3>Lần mất áp đã biết 02/12 22:00 → 03/12 09:00: số khung (trên 44) ngoài dải</h3>",
         "<p class='note'>Kim Nỗ phải bị đánh dấu; DMA 34 / BD75 ở khu khác nên không được đánh dấu.</p>", table(ke_t),
         "<h2>4. Từng chuỗi với dải đã chọn</h2>"]
    for _, row in names.iterrows():
        unit = "m³/h" if row.dai_luong == "flow" else "m"
        d15 = pd.read_csv(OUT / f"dai_15p_{row.slug}.csv", index_col=0, parse_dates=True)
        s.append(f"<h3>{row.doi_tuong}</h3>")
        s.append(html(fig_series(d15, f"{short(row.doi_tuong)} — 15 phút, dải 2b đã chọn", unit, False)))
        if row.dai_luong == "flow":
            dn = pd.read_csv(OUT / f"dai_dem_{row.slug}.csv", index_col=0, parse_dates=True)
            s.append(html(fig_series(dn, f"{short(row.doi_tuong)} — lưu lượng đêm, dải 2a (z = 3)", unit, True)))
    s.append("</body></html>")
    (OUT.parent / "buoc2-2.html").write_text("\n".join(s), encoding="utf-8")


if __name__ == "__main__":
    main()
