"""Per-DMA fixed threshold (proposal): own periods of the day + own 1st–99th percentile, next to the current shared periods ±2σ.
Learns on clean days up to 13/12, draws 14–16/12. In: CSV meter_code,ts,f (m³/h). Out: reports/nguong-rieng/."""
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

OUT = Path(__file__).resolve().parents[1] / "reports/nguong-rieng"
SHARED = [(4, 20), (20, 36), (36, 68), (68, 88), (88, 100)]           # 15-min slots; > 96 wraps past midnight
SUPPLY = [(25, 41), (41, 65), (65, 89), (89, 121)]                    # 34-DMA1: supply schedule, kept as is
CUT = {"02/12", "03/12"}                                              # supply cut and refilling
SKIP = {"44.1": CUT | {"01/12", "06/12"},                             # 01/12: supply change; 06/12: suspected leak
        "44.2": CUT | {f"{d:02d}/12" for d in range(5, 14)},          # suspected leak since 05/12
        "44.3": CUT, "44.4": CUT, "34-DMA1": set()}
FIRST = {"44.3": "2026-12-02", "44.4": "2026-12-02"}                  # after the supply change of 01/12
SHOW, END = pd.Timestamp("2026-12-14"), pd.Timestamp("2026-12-17")


def own_periods(profile: np.ndarray, k: int = 5) -> list[tuple[int, int]]:
    """Night 01–05h stays; 05h→01h is cut in k periods (≥ 1.5 h) with the least squared error around their means."""
    x = np.r_[profile[20:], profile[:4]].reshape(40, 2).mean(1)
    n, c1, c2 = 40, np.r_[0, x.cumsum()], np.r_[0, (x * x).cumsum()]
    cost, back = np.full((k + 1, n + 1), np.inf), np.zeros((k + 1, n + 1), int)
    cost[0, 0] = 0
    for i in range(1, k + 1):
        for b in range(3 * i, n + 1):
            for a in range(3 * (i - 1), b - 2):
                v = cost[i - 1, a] + (c2[b] - c2[a]) - (c1[b] - c1[a]) ** 2 / (b - a)
                if v < cost[i, b]:
                    cost[i, b], back[i, b] = v, a
    cuts, b = [], n
    for i in range(k, 0, -1):
        a = back[i, b]
        cuts.append((20 + a * 2, 20 + b * 2))
        b = a
    return [(4, 20)] + cuts[::-1]


def limits(days: np.ndarray, periods, how: str) -> tuple[np.ndarray, np.ndarray]:
    lo, up = np.empty(96), np.empty(96)
    for a, b in periods:
        s = np.arange(a, b) % 96
        v = days[:, s]
        v = v[np.isfinite(v)]
        if how == "percentile":
            lo[s], up[s] = np.percentile(v, [1, 99])
        else:
            m = np.median(v)
            sd = max(1.4826 * np.median(abs(v - m)), 0.03 * abs(m))
            lo[s], up[s] = m - 2 * sd, m + 2 * sd
    return np.maximum(lo, 0), up


def main(src: str) -> None:
    r = pd.read_csv(src, parse_dates=["ts"], dtype={"meter_code": str})
    q = r.pivot(index="ts", columns="meter_code", values="f").reindex(pd.date_range("2026-11-26", END, freq="15min", inclusive="left"))
    dma = {"34-DMA1": q["81087"], "44.1": q["70101"] - q["70201"] - q["70301"] - q["70401"],
           "44.2": q["70201"], "44.3": q["70301"], "44.4": q["70401"]}
    plt.rcParams.update({"font.family": "Noto Sans", "font.size": 11})
    ink, soft, grid = "#0b0b0b", "#52514e", "#e6e5e0"
    fig, axes = plt.subplots(5, 1, figsize=(15, 19), sharex=True, facecolor="#fcfcfb")
    rows = []
    for ax, (name, s) in zip(axes, dma.items()):
        d0 = pd.Timestamp(FIRST.get(name, "2026-11-26"))
        days = [d for d in pd.date_range(d0, SHOW, inclusive="left") if d.strftime("%d/%m") not in SKIP[name]]
        L = np.stack([s[d:d + pd.Timedelta("23h45min")].to_numpy() for d in days])
        old_p = SUPPLY if name == "34-DMA1" else SHARED
        new_p = SUPPLY if name == "34-DMA1" else own_periods(np.nanmedian(L, 0))
        old, new = limits(L, old_p, "sigma"), limits(L, new_p, "percentile")
        t = pd.date_range(SHOW, END, freq="15min", inclusive="left")
        y = s[t].to_numpy()
        lo, up = np.tile(new[0], 3), np.tile(new[1], 3)
        ax.set_facecolor("#fcfcfb")
        ax.fill_between(t, lo, up, step="post", color="#1baf7a", alpha=.13, lw=0)
        for v in (lo, up):
            ax.step(t, v, where="post", color="#1baf7a", lw=2, label="Ngưỡng mới: khung giờ riêng, 98% số đo của vùng" if v is up else None)
        for v in old:
            ax.step(t, np.tile(v, 3), where="post", color="#8a8983", lw=1.3, ls=(0, (5, 3)),
                    label="Ngưỡng đang dùng: khung giờ chung, ±2σ" if v is old[1] else None)
        ax.plot(t, y, color="#2a78d6", lw=2, label="Lưu lượng thực tế")
        hit = (y > up) | (y < lo)
        ax.plot(t[hit], y[hit], "o", ms=6, color="#d03b3b", mec="#fcfcfb", mew=1, label="Nằm ngoài ngưỡng mới")
        oh = (y > np.tile(old[1], 3)) | (y < np.tile(old[0], 3))
        n = np.isfinite(y).sum()
        ax.set_title(f"{name if name[0] == '3' else 'DMA ' + name}", loc="left", fontsize=14, fontweight="bold", color=ink, pad=8)
        ax.set_title(f"học từ {len(days)} ngày  ·  ngoài ngưỡng: đang dùng {oh.sum()}/{n} điểm, mới {hit.sum()}/{n} điểm", loc="right", fontsize=11, color=soft)
        ax.set_ylabel("m³/h", color=soft)
        ax.set_ylim(0, None)
        ax.grid(axis="y", color=grid, lw=.8)
        ax.tick_params(colors=soft, length=0)
        for k in ("top", "right", "left"):
            ax.spines[k].set_visible(False)
        ax.spines["bottom"].set_color("#b9b8b2")
        for d in pd.date_range(SHOW, END, inclusive="neither"):
            ax.axvline(d, color="#b9b8b2", lw=.8)
        hm = lambda x: f"{x % 96 // 4:02d}:{x % 4 * 15:02d}"
        rows += [(name, hm(a), hm(b), round(new[0][a % 96], 2), round(new[1][a % 96], 2), len(days)) for a, b in new_p]
        print(name, len(days), "old", oh.sum(), "new", hit.sum(), "of", n, [(hm(a), hm(b)) for a, b in new_p])
    ax.set_xlim(SHOW, END)
    ax.xaxis.set_major_locator(mdates.HourLocator(byhour=range(0, 24, 3)))
    ax.xaxis.set_major_formatter(lambda v, _: (lambda d: d.strftime("%d/%m") if d.hour == 0 else f"{d.hour}h")(mdates.num2date(v)))
    fig.suptitle("Ngưỡng cố định riêng cho từng DMA, xem thử trên 14–16/12", x=.045, y=.992, ha="left", fontsize=19, fontweight="bold", color=ink)
    fig.text(.045, .966, "Ngưỡng học từ các ngày trước 14/12, đã bỏ ngày mất nước, ngày đổi cách cấp nước và ngày nghi rò", color=soft, fontsize=12)
    h, l = axes[1].get_legend_handles_labels()
    hh = {b: a for x in axes for a, b in zip(*x.get_legend_handles_labels())}
    fig.legend(hh.values(), hh.keys(), loc="upper left", bbox_to_anchor=(.04, .961), ncol=4, frameon=False, fontsize=11.5)
    fig.subplots_adjust(left=.05, right=.985, top=.905, bottom=.03, hspace=.28)
    OUT.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT / "nguong_rieng_14-16_12.png", dpi=110)
    pd.DataFrame(rows, columns=["dma", "tu", "den", "nguong_duoi", "nguong_tren", "so_ngay_hoc"]).to_csv(OUT / "nguong_rieng.csv", index=False)


main(sys.argv[1])
