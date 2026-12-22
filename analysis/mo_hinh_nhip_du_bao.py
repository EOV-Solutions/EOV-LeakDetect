"""How often should Chronos-2 forecast the 15-min normal line: every day, 6 h, 1 h or 15 min?

A forecast issued more often is more accurate, but it has also seen the first frames of a burst and may follow it.
Every cadence is scored on the same days and the same injected bursts; the burst is in the model's context from the
moment it starts, as it would be live. Band = the model's own q10–q90 (σ = (q90 − q10)/2.563, floor 3 %).

Per Huế meter: N_DAYS random days with ≥7 good days before them. Real run: the whole day. Bursts: one position per
day and shape, scored on the burst + 2 frames. Rule: 4 frames in a row > z·σ. z is set per cadence so the share of
real days with an alert is the same for all, then catches are compared (net: days/bursts already alerting removed).

Output: reports/mo-hinh/nhip_du_bao.csv (days with an alert and catches per z), nhip_du_bao_wape.csv
Usage : python mo_hinh_nhip_du_bao.py [n_days]
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import torch

sys.path.insert(0, str(Path(__file__).parent))
from so_sanh_hue_hanoi import IN, day_mat, load_hue  # noqa: E402

OUT = IN.parent / "mo-hinh"
CADENCE = {"24 giờ": 96, "6 giờ": 24, "1 giờ": 4, "15 phút": 1}
BURSTS = {"2h +50%": (8, .5), "2h +100%": (8, 1.), "6h +30%": (24, .3)}
Z = np.round(np.arange(1.0, 8.01, 0.1), 2)
CTX = 28 * 96
RNG = np.random.default_rng(22)


def filled(v: np.ndarray) -> np.ndarray:
    return pd.Series(v).interpolate(limit_direction="both").to_numpy(np.float32)


def k4(r: np.ndarray, z: float) -> bool:
    hit = np.nan_to_num(r, nan=-9) > z
    return bool((np.convolve(hit, np.ones(4, int)) >= 4).any())


def main() -> None:
    from chronos import BaseChronosPipeline
    n_days = int(sys.argv[1]) if len(sys.argv) > 1 else 6
    cases, jobs = [], {h: [] for h in CADENCE.values()}      # jobs: (case, first frame of the forecast in the day, context)
    for o in load_hue():
        A = day_mat(o["s"]).to_numpy()
        good = np.isfinite(A).mean(axis=1) >= 0.9
        days = [D for D in range(28, len(A)) if good[D] and good[D - 28:D].sum() >= 7]
        for D in RNG.choice(days, size=min(n_days, len(days)), replace=False) if days else []:
            hist, y = A[D - 28:D].ravel(), A[D]
            lev = np.nanmedian(A[D - 28:D], axis=0)            # burst size: % of the usual flow of that hour
            shapes = [("thuc_te", 0, 96, y)]
            for name, (n, f) in BURSTS.items():
                s = int(RNG.integers(0, 96 - n))
                yb = y.copy()
                yb[s:s + n] += f * lev[s:s + n]
                shapes.append((name, s, min(96, s + n + 2), yb))
            for name, a, b, v in shapes:
                c = len(cases)
                cases.append({"id": o["id"], "D": D, "dang": name, "a": a, "b": b, "v": v, "real": y})
                x = np.r_[hist, v]
                for h in CADENCE.values():
                    for t in range(a // h * h, b, h):
                        jobs[h].append((c, t, x[t:t + CTX]))
    print(len(cases), "cases", {h: len(j) for h, j in jobs.items()}, flush=True)
    pipe = BaseChronosPipeline.from_pretrained("amazon/chronos-2", device_map="cuda", torch_dtype=torch.float32)
    fc = {h: np.full((len(cases), 96, 3), np.nan, np.float32) for h in jobs}
    for h, js in jobs.items():
        t0 = time.time()
        for i in range(0, len(js), 256):
            part = js[i:i + 256]
            q, _ = pipe.predict_quantiles([torch.tensor(filled(x)) for _, _, x in part], prediction_length=h,
                                          quantile_levels=[.1, .5, .9], batch_size=256)
            for (c, t, _), p in zip(part, q):
                fc[h][c, t:t + h] = p.cpu().numpy()[0]
            if i == 0:
                print(f"h={h}: {len(part) / (time.time() - t0):.0f} dự báo/s", flush=True)
        print(f"h={h}: {len(js)} dự báo, {time.time() - t0:.0f} s", flush=True)
    rows, acc = [], []
    for name, h in CADENCE.items():
        q = fc[h]
        N, S = q[..., 1], np.maximum((q[..., 2] - q[..., 0]) / 2.563, 0.03 * np.abs(q[..., 1]))
        real_r = {}
        for c, k in enumerate(cases):
            r = (k["v"] - N[c]) / S[c]
            if k["dang"] == "thuc_te":
                real_r[(k["id"], k["D"])] = r
                acc.append({"nhip": name, "id": k["id"], "abs": np.nansum(np.abs(k["v"] - N[c])),
                            "sum": np.nansum(np.abs(k["v"]))})
                rows += [{"nhip": name, "dang": "thuc_te", "id": k["id"], "z": z, "gia_tri": k4(r, z)} for z in Z]
            else:
                w = slice(k["a"], k["b"])
                r0 = real_r[(k["id"], k["D"])][w]
                rows += [{"nhip": name, "dang": k["dang"], "id": k["id"], "z": z,
                          "gia_tri": k4(r[w], z) and not k4(r0, z)} for z in Z]
    d = pd.DataFrame(rows).groupby(["nhip", "dang", "z"], sort=False).gia_tri.agg(["mean", "size"]).reset_index()
    d.to_csv(OUT / "nhip_du_bao.csv", index=False)
    w = pd.DataFrame(acc).groupby("nhip", sort=False)[["abs", "sum"]].sum()
    (100 * w["abs"] / w["sum"]).round(2).rename("wape_%").to_csv(OUT / "nhip_du_bao_wape.csv")
    print((100 * w["abs"] / w["sum"]).round(2).to_dict())
    for per_month in (1, 2, 4):
        print(f"\n~{per_month} ngày có báo / đồng hồ / tháng")
        for name in CADENCE:
            x = d[(d.nhip == name) & (d.dang == "thuc_te")]
            z = x.z[(x["mean"] * 30.4 <= per_month)].min()
            g = d[(d.nhip == name) & (d.z == z)].set_index("dang")["mean"]
            print(f"{name:8s} z={z}  thật {g['thuc_te'] * 30.4:.2f}/tháng  " +
                  "  ".join(f"{b}: {100 * g[b]:.0f}%" for b in BURSTS))


if __name__ == "__main__":
    main()
