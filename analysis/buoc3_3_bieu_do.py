"""Bước 3.3 — biểu đồ lỗi số đo, chỉ đọc file của buoc3_3_loi_so_do.py.

Input : reports/buoc3-3/*.csv
Output: reports/buoc3-3.html
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go

sys.path.insert(0, str(Path(__file__).parent))
from buoc3_3_loi_so_do import OUT  # noqa: E402

INK = "#191919"
LAYOUT = dict(template="plotly_white", font=dict(family="system-ui", size=12, color=INK),
              margin=dict(l=60, r=30, t=90, b=50), legend=dict(orientation="h", y=1.06, x=0, font=dict(size=11)))
ORDER = ["Đứng số 2 giờ", "Đứng số 6 giờ", "Về 0 trong 2 giờ", "Về 0 trong 6 giờ", "Gai ×3", "Gai ×0,3", "Mất số 2 giờ"]


def fig_false_leak(l: pd.DataFrame) -> go.Figure:
    g = l.groupby("loi")[["nghi_ro_nham_khong_loc_%", "nghi_ro_nham_loc_ngay_%", "nghi_ro_nham_sau_xet_lai_%"]].mean().reindex(ORDER)
    fig = go.Figure()
    for col, name, color in (("nghi_ro_nham_khong_loc_%", "Không lọc lỗi số đo", "#f47230"),
                             ("nghi_ro_nham_loc_ngay_%", "Lọc ngay khi phát hiện", "#257de0"),
                             ("nghi_ro_nham_sau_xet_lai_%", "Sau khi xét lại (≤ 3 ngày)", "#00b894")):
        fig.add_bar(x=g.index, y=g[col], name=name, marker_color=color, text=g[col].round(1), textposition="outside",
                    hovertemplate="%{x}: %{y:.1f}%<extra>" + name + "</extra>")
    fig.update_layout(**LAYOUT, barmode="group", bargap=0.25, bargroupgap=0.08, height=430,
                      title="Lỗi số đo giả ở 1 đồng hồ: % lần lỗi làm luật 15 phút mở nghi rò nhầm ở DMA của nó",
                      yaxis=dict(title="% lần lỗi gây nghi rò nhầm", range=[0, 60]))
    return fig


def main() -> None:
    real, catch, leak = (pd.read_csv(OUT / f) for f in ("co_that.csv", "bat_loi.csv", "nghi_ro_nham.csv"))
    first = True

    def html(fig: go.Figure) -> str:
        nonlocal first
        s = fig.to_html(full_html=False, include_plotlyjs="inline" if first else False, config={"displaylogo": False})
        first = False
        return s

    ct = catch.pivot_table(index=["dai_luong", "loi"], columns="dong_ho", values="bat_%").reset_index()
    dt = catch.pivot_table(index=["dai_luong", "loi"], columns="dong_ho", values="tre_trung_vi_khung").reset_index()
    by_dma = leak.pivot_table(index="loi", columns="dma", values="nghi_ro_nham_khong_loc_%").reindex(ORDER).reset_index()
    for t in (ct, dt, by_dma):
        t.columns.name = None
    rt = real[real.khung_bi_gan > 0][["dong_ho", "dai_luong", "bo_bat", "khung_bi_gan", "gan_luc"]]
    s = ["<html><head><meta charset='utf-8'><title>Bước 3.3 — Lỗi số đo</title><style>"
         "body{font-family:system-ui;margin:24px auto;max-width:1200px;color:#191919}"
         "h2{margin-top:40px;border-top:1px solid #e5e5e5;padding-top:16px}.note{color:#666;max-width:950px}"
         "table.t{border-collapse:collapse;font-size:13px}table.t td,table.t th{padding:4px 10px;border-bottom:1px solid #eee;text-align:right}"
         "table.t td:first-child,table.t th:first-child{text-align:left}</style></head><body>",
         "<h1>Bước 3.3 — Lỗi số đo: bắt được không, có ngăn nghi rò nhầm không</h1>",
         "<p class='note'>Lỗi giả cài vào số thật của từng đồng hồ (khoảng 60 lần mỗi loại mỗi đồng hồ), rồi chạy luật 15 phút "
         "của bước 3.2 trên DMA của đồng hồ đó. DMA 44.1 = 70101 − 70201 − 70301 − 70401 nên chịu lỗi của cả 4 đồng hồ.</p>",
         "<h2>1. Lỗi số đo làm nghi rò nhầm, và bộ lọc chặn được bao nhiêu</h2>", html(fig_false_leak(leak)),
         "<h3>Không lọc: % nghi rò nhầm theo DMA</h3>", by_dma.round(0).to_html(index=False, border=0, classes="t", na_rep="–"),
         "<h2>2. Bộ bắt lỗi bắt được bao nhiêu (%)</h2>", ct.to_html(index=False, border=0, classes="t", na_rep="–"),
         "<h3>Độ trễ trung vị (khung 15 phút)</h3>", dt.to_html(index=False, border=0, classes="t", na_rep="–"),
         "<h2>3. Trên số thật (không cài gì): những gì bị gắn</h2>",
         "<p class='note'>Đêm 02–03/12 là lần mất áp nguồn: luật 'áp thấp đồng loạt' xếp nó là sự cố nguồn (đã giải thích), "
         "đứng trước lỗi số đo.</p>", rt.to_html(index=False, border=0, classes="t"), "</body></html>"]
    (OUT.parent / "buoc3-3.html").write_text("\n".join(s), encoding="utf-8")


if __name__ == "__main__":
    main()
