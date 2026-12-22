"""Can Chronos-2 forecast every 15 min without learning a burst that has just started?

Same Huế days and injected bursts as mo_hinh_nhip_du_bao.py (same seed). Before each 15-min forecast, today's frames that
stray more than zc·σ from the daily line (forecast at midnight) are replaced by that line, so a burst never reaches the
model as normal use. Compared at the same share of real days with an alert: daily line; 15 min with cleaned input.
Also scored: error on real days, and how far the line of a frame moves between forecasts 1 h and 15 min ahead of it.

Output: reports/mo-hinh/nhip_15p_sach.csv
"""
from __future__ import annotations

import time

import numpy as np
import pandas as pd
import torch

import mo_hinh_nhip_du_bao as B
from mo_hinh_nhip_du_bao import BURSTS, CTX, OUT, Z, day_mat, filled, k4, load_hue

ZC = (2.5, 1.5)
Z = np.r_[Z, np.geomspace(8.5, 1e4, 120)]        # cleaned input can need a far wider band for the same alert rate


def score(cases: list, res: dict) -> None:
    rows = []
    for name, (N, S) in res.items():
        real, err, tot = {}, 0.0, 0.0
        for c, k in enumerate(cases):
            r = (k["v"] - N[c]) / S[c]
            if k["dang"] == "thuc_te":
                real[(k["id"], k["D"])] = r
                err, tot = err + np.nansum(np.abs(k["v"] - N[c])), tot + np.nansum(np.abs(k["v"]))
        for per_month in (1, 2, 4):
            z = next(z for z in Z if np.mean([k4(r, z) for r in real.values()]) * 30.4 <= per_month)
            row = {"cach": name, "bao_thang": per_month, "z": z, "wape": round(100 * err / tot, 2)}
            for b in BURSTS:
                hit = [k4(((k["v"] - N[c]) / S[c])[k["a"]:k["b"]], z) and not k4(real[(k["id"], k["D"])][k["a"]:k["b"]], z)
                       for c, k in enumerate(cases) if k["dang"] == b]
                row[b] = round(100 * np.mean(hit), 1)
            rows.append(row)
    d = pd.DataFrame(rows)
    d.to_csv(OUT / "nhip_15p_sach.csv", index=False)
    print(d.sort_values(["bao_thang", "cach"]).to_string(index=False))


def main(n_days: int = 6) -> None:
    from chronos import BaseChronosPipeline
    cases = []
    for o in load_hue():                                   # identical draws to B.main
        A = day_mat(o["s"]).to_numpy()
        good = np.isfinite(A).mean(axis=1) >= 0.9
        days = [D for D in range(28, len(A)) if good[D] and good[D - 28:D].sum() >= 7]
        for D in B.RNG.choice(days, size=min(n_days, len(days)), replace=False) if days else []:
            hist, y = A[D - 28:D].ravel(), A[D]
            lev = np.nanmedian(A[D - 28:D], axis=0)
            shapes = [("thuc_te", 0, 96, y)]
            for name, (n, f) in BURSTS.items():
                s = int(B.RNG.integers(0, 96 - n))
                yb = y.copy()
                yb[s:s + n] += f * lev[s:s + n]
                shapes.append((name, s, min(96, s + n + 2), yb))
            cases += [{"id": o["id"], "D": D, "dang": m, "a": a, "b": b, "v": v, "hist": hist} for m, a, b, v in shapes]
    pipe = BaseChronosPipeline.from_pretrained("amazon/chronos-2", device_map="cuda", torch_dtype=torch.float32)

    def forecast(ctx: list, h: int) -> np.ndarray:
        out = []
        for i in range(0, len(ctx), 512):
            q, _ = pipe.predict_quantiles([torch.tensor(filled(x)) for x in ctx[i:i + 512]], prediction_length=h,
                                          quantile_levels=[.1, .5, .9], batch_size=512)
            out += [p.cpu().numpy()[0] for p in q]
        return np.array(out)

    def line(q):
        return q[..., 1], np.maximum((q[..., 2] - q[..., 0]) / 2.563, 0.03 * np.abs(q[..., 1]))

    t0 = time.time()
    N24, S24 = line(forecast([k["hist"] for k in cases], 96))
    res = {"24 giờ": (N24, S24)}
    for zc in ZC:
        jobs, ctx = [], []
        for c, k in enumerate(cases):
            v = np.where(np.abs(k["v"] - N24[c]) > zc * S24[c], N24[c], k["v"])
            x = np.r_[k["hist"], v]
            for t in range(k["a"], k["b"]):
                jobs.append((c, t))
                ctx.append(x[t:t + CTX])
        q = np.full((len(cases), 96, 3), np.nan, np.float32)
        for (c, t), p in zip(jobs, forecast(ctx, 1)):
            q[c, t] = p[0]
        np.savez_compressed(OUT / f"fc_15p_sach_{zc}.npz", q=q, n24=N24, s24=S24)
        res[f"15 phút, làm sạch {zc}"] = line(q)
        score(cases, res)
        print(zc, len(jobs), f"{time.time() - t0:.0f} s", flush=True)


if __name__ == "__main__":
    main()
