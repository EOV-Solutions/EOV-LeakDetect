"""Which source for the daily 15-min normal line: 2b (in use), Chronos-2, TimesFM 2.5, or the mean of the two models?

Reads the saved daily forecasts (mo_hinh_du_bao.py), forecasts nothing. Models use their own band
(σ = (q90 − q10)/2.563, floor 3 %); the mean averages the q10, q50, q90 of both. Same days, same injected bursts for all.
A day alerts when 4 frames in a row exceed z·σ, i.e. when max over t of min(r[t−3..t]) > z. z is set per source and
site so real days alert equally often; a burst counts when it alerts and the same window did not alert without it.
95 % intervals: bootstrap over meters, z re-chosen in every draw.

Output: reports/mo-hinh/so_chr2_tfm.csv
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from mo_hinh_cham import OUT, load_fc  # noqa: E402
from so_sanh_hue_hanoi import bands_2b, day_mat, load_hanoi, load_hue  # noqa: E402

BURSTS = {"2h +50%": (8, .5), "2h +100%": (8, 1.), "6h +30%": (24, .3)}
SRC = ("2b", "Chronos-2", "TimesFM 2.5", "trung bình 2 mô hình")
REPS, BOOT = 4, 400
RNG = np.random.default_rng(23)


def k4_level(r: np.ndarray) -> np.ndarray:
    """Per row: the largest z at which 4 frames in a row still exceed it."""
    r = np.where(np.isfinite(r), r, -np.inf)
    return np.lib.stride_tricks.sliding_window_view(r, 4, axis=1).min(axis=2).max(axis=1)


def collect(series, jobs, fc):
    real, burst, err = [], [], []
    J = jobs[jobs.kind == "day"]
    for o in series:
        mat = day_mat(o["s"])
        A = mat.to_numpy()
        j = J[(J.site == o["site"]) & (J.id == o["id"])]
        pos = mat.index.get_indexer(j.D)
        q = {m: [np.full_like(A, np.nan) for _ in range(3)] for m in fc}
        for m in fc:
            for k in range(3):
                q[m][k][pos] = fc[m][k][j.index]
        q["tb"] = [(a + b) / 2 for a, b in zip(q["chr2"], q["tfm"])]
        band = {"2b": bands_2b(mat, o["scheduled"])}
        for name, m in zip(SRC[1:], ("chr2", "tfm", "tb")):
            lo, mid, hi = q[m]
            band[name] = (mid, np.maximum((hi - lo) / 2.563, 0.03 * np.abs(mid)))
        ok = np.isfinite(A) & np.logical_and.reduce([np.isfinite(N) & np.isfinite(S) for N, S in band.values()])
        days = np.flatnonzero(ok.mean(axis=1) >= 0.9)
        if len(days) < 5:
            continue
        y, okd = np.where(ok, A, np.nan)[days], ok[days]
        lev = np.stack([np.nanmedian(A[max(0, d - 28):d], axis=0) for d in days])
        spec = []
        for lab, (n, f) in BURSTS.items():
            for _ in range(REPS):
                s = RNG.integers(0, 96 - n + 1, size=len(days))
                t = np.arange(96)[None]
                spec.append((lab, f * lev * ((t >= s[:, None]) & (t < (s + n)[:, None])),
                             (t >= s[:, None]) & (t < (s + n + 2)[:, None])))
        for name, (N, S) in band.items():
            r = (y - N[days]) / S[days]
            real.append(pd.DataFrame({"site": o["site"], "id": o["id"], "src": name, "m": k4_level(r)}))
            e = np.abs(y - N[days])[okd]
            err.append({"site": o["site"], "id": o["id"], "src": name, "e": e.sum(), "v": np.abs(y[okd]).sum()})
            for lab, add, win in spec:
                burst.append(pd.DataFrame({"site": o["site"], "id": o["id"], "src": name, "dang": lab,
                                           "m1": k4_level(np.where(win, r + add / S[days], np.nan)),
                                           "m0": k4_level(np.where(win, r, np.nan))}))
    return pd.concat(real), pd.concat(burst), pd.DataFrame(err)


def main() -> None:
    jobs, fc = load_fc()
    real, burst, err = collect(load_hanoi() + load_hue(), jobs, fc)
    rows = []
    for site in ("Huế", "Hà Nội"):
        R, B, E = (x[x.site == site] for x in (real, burst, err))
        ids = sorted(R.id.unique())
        rm = {(i, s): g.m.to_numpy() for (i, s), g in R.groupby(["id", "src"])}
        bm = {(i, s, d): g[["m1", "m0"]].to_numpy() for (i, s, d), g in B.groupby(["id", "src", "dang"])}
        w = E.groupby("src")[["e", "v"]].sum()
        print(f"\n== {site}: {len(ids)} chuỗi, {len(R) // len(SRC)} ngày.  Sai số %:",
              (100 * w.e / w.v).round(1).reindex(SRC).to_dict())

        def catch(sample, rate):
            out = {}
            for s in SRC:
                z = np.quantile(np.concatenate([rm[i, s] for i in sample]), 1 - rate / 30.4)
                for d in BURSTS:
                    x = np.concatenate([bm[i, s, d] for i in sample])
                    out[s, d] = 100 * np.mean((x[:, 0] > z) & (x[:, 1] <= z))
            return out
        for rate in (1, 2):
            base = catch(ids, rate)
            draws = pd.DataFrame([catch(RNG.choice(ids, len(ids)), rate) for _ in range(BOOT)])
            print(f"-- {rate} ngày có báo/chuỗi/tháng: % bắt được [hơn 2b bao nhiêu điểm, khoảng 95%]")
            for s in SRC:
                line = f"{s:22s}"
                for d in BURSTS:
                    lo, hi = np.percentile(draws[s, d] - draws["2b", d], [2.5, 97.5])
                    rows.append({"site": site, "rate": rate, "src": s, "dang": d, "bat": base[s, d], "lo": lo, "hi": hi})
                    line += f" {d}: {base[s, d]:4.0f}" + (f" [{lo:+.0f}..{hi:+.0f}]" if s != "2b" else " " * 10)
                print(line)
            for d in BURSTS:
                x = draws["Chronos-2", d] - draws["TimesFM 2.5", d]
                y = draws["trung bình 2 mô hình", d] - draws["Chronos-2", d]
                print(f"   {d}: Chronos − TimesFM [{np.percentile(x, 2.5):+.1f}..{np.percentile(x, 97.5):+.1f}]"
                      f"   trung bình − Chronos [{np.percentile(y, 2.5):+.1f}..{np.percentile(y, 97.5):+.1f}]")
    pd.DataFrame(rows).to_csv(OUT / "so_chr2_tfm.csv", index=False)


if __name__ == "__main__":
    main()
