"""Charts for bước 2.1, read only from reports/buoc2-1/*.csv → reports/buoc2-1.html."""
import sys
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

sys.path.insert(0, str(Path(__file__).parent))
from buoc2_1_duong_binh_thuong import FOUNDATION, M15, MNIGHT, OUT  # noqa: E402

COLORS = {"2b": "#2563eb", "rd": "#16a34a", "2b_cu": "#7c3aed", "giai_doan": "#ea580c", "co_dinh": "#dc2626",
          "2a": "#2563eb", "2a_day": "#0891b2", "tfm": "#db2777", "chr": "#ca8a04", "chr_base": "#a16207", "chr2": "#0d9488"}
NAMES = {**M15, **MNIGHT, **FOUNDATION}


def table(df: pd.DataFrame) -> str:
    return df.to_html(index=False, float_format=lambda v: f"{v:,.2f}")


def main() -> None:
    d15 = pd.read_csv(OUT / "danh_gia_15p.csv")
    dn = pd.read_csv(OUT / "danh_gia_dem.csv")
    figs = []
    for f in sorted(OUT.glob("du_bao_15p_*.csv")):
        slug = f.stem.removeprefix("du_bao_15p_")
        a = pd.read_csv(f, index_col=0, parse_dates=True)
        n = pd.read_csv(OUT / f"du_bao_dem_{slug}.csv", index_col=0, parse_dates=True)
        name = d15.loc[d15.doi_tuong.map(lambda s: "".join(c if c.isalnum() else "_" for c in s)[:40]) == slug,
                       "doi_tuong"].iloc[0]
        a = a[a[list(M15)].notna().any(axis=1)]
        fig = make_subplots(rows=2, cols=1, row_heights=[0.65, 0.35], vertical_spacing=0.08,
                            subplot_titles=("Từng khung 15 phút (chỉ các ngày có đường bình thường)",
                                            "Mỗi đêm một số (trung bình 01–05 h)"))
        fig.add_trace(go.Scatter(x=a.index, y=a.value, name="Số đo thực", line=dict(color="#111827", width=1)), 1, 1)
        ex = a.value.where(a.excluded)
        fig.add_trace(go.Scatter(x=a.index, y=ex, name="Vận hành (bỏ qua)", line=dict(color="#9ca3af", width=3)), 1, 1)
        for m in [c for c in ("2b", "rd", "tfm", "chr2", "co_dinh") if c in a]:
            fig.add_trace(go.Scatter(x=a.index, y=a[m], name=NAMES[m], line=dict(color=COLORS[m], width=1.3,
                          dash="dash" if m == "co_dinh" else None)), 1, 1)
        fig.add_trace(go.Scatter(x=n.index, y=n.value, name="Đêm thực", mode="lines+markers",
                                 line=dict(color="#111827")), 2, 1)
        for m in [c for c in ("2a", "2a_day", "2b", "tfm", "chr2") if c in n]:
            fig.add_trace(go.Scatter(x=n.index, y=n[m], name=f"Đêm: {NAMES[m]}", mode="lines+markers",
                                     line=dict(color=COLORS[m], dash="dot" if m == "2a_day" else None)), 2, 1)
        fig.update_layout(title=name, height=640, template="plotly_white", legend=dict(font=dict(size=10)))
        figs.append(fig.to_html(full_html=False, include_plotlyjs="inline" if not figs else False))
    cols = ["doi_tuong", "lop", "cach", "ten_cach", "so_ngay", "n", "mae", "wape_%", "lech_%"]
    html = ["<html><head><meta charset='utf-8'><title>Bước 2.1 — đường bình thường</title><style>"
            "body{font-family:system-ui;margin:24px;max-width:1400px}table{border-collapse:collapse;font-size:12px}"
            "td,th{border:1px solid #ddd;padding:3px 6px}th{background:#f1f5f9}</style></head><body>",
            "<h1>Bước 2.1 — Đường bình thường (Hà Nội)</h1>",
            "<p>Ngày D chỉ học từ các ngày trước D. mae: sai số tuyệt đối trung bình (m³/h hoặc m). wape: tổng sai số / tổng"
            " số đo. lệch: dương = đường bình thường cao hơn số thật.</p>",
            "<h2>Lớp 15 phút</h2>", table(d15[cols]),
            "<h2>Lớp đêm (mỗi đêm một số)</h2>", table(dn[["doi_tuong", "cach", "ten_cach", "n", "mae", "wape_%", "lech_%"]]),
            *figs, "</body></html>"]
    (OUT.parent / "buoc2-1.html").write_text("\n".join(html), encoding="utf-8")


if __name__ == "__main__":
    main()
