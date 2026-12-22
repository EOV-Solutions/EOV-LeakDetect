"""Model test, stage 1 — forecasts only (saved, never recomputed by the scoring stage).

Models: Chronos-2 ("chr2") and TimesFM 2.5 ("tfm"), zero-shot (bước 2.1 loaders). TimesFM 3.0 left out (licence).
Series: Hà Nội 6 DMA + Huế 76 meters (so_sanh_hue_hanoi loaders), clean frames only.

Jobs (every job = one context → one forecast; the job table says what it is):
  day      day D, context = the 28 days before D (gaps interpolated), ≥7 clean days → 96 frames of D
  cold     Huế only: 12 days D per meter (≥35 days in), context = only the h ∈ {3, 7, 14} days before D → 96 frames
  night    every valid night i ≥ 7, context = the ≤90 valid nights before it → 1 step     (Huế; Hà Nội too short
           for the injection test but forecast anyway)
  nightinj Huế: step +p % (10/20/30 % of the meter's night level) from night s0 (5 random s0 per meter, ≥35):
           forecasts for nights s0..s0+13 on the injected series (the model sees the leak in its context)

Output: reports/mo-hinh/jobs.csv (job table), fc_<model>.npz (q10/q50/q90 per job, 96 columns; night jobs use col 0)
Usage : python mo_hinh_du_bao.py [chr2] [tfm]
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from buoc2_1_foundation import chronos_forecast, timesfm_forecast  # noqa: E402
from so_sanh_hue_hanoi import IN, day_mat, load_hanoi, load_hue, nights  # noqa: E402

OUT = IN.parent / "mo-hinh"
RNG = np.random.default_rng(20261222)
COLD_H, COLD_N, INJ = (3, 7, 14), 12, (10, 20, 30)


def gap_free(v: np.ndarray) -> np.ndarray:
    return pd.Series(v).interpolate(limit_direction="both").to_numpy(np.float32)


def build() -> tuple[pd.DataFrame, list[np.ndarray]]:
    rows, ctxs = [], []
    for o in load_hanoi() + load_hue():
        mat = day_mat(o["s"])
        A = mat.to_numpy()
        good = np.isfinite(A).sum(axis=1) >= 48
        for D in range(len(A)):
            lo = max(0, D - 28)
            if good[lo:D].sum() >= 7:
                rows.append({"site": o["site"], "id": o["id"], "kind": "day", "D": mat.index[D], "h": D - lo})
                ctxs.append(gap_free(A[lo:D].ravel()))
        if o["site"] == "Huế":
            cand = [D for D in range(35, len(A)) if good[D] and good[D - 14:D].all()]
            for D in RNG.choice(cand, size=min(COLD_N, len(cand)), replace=False):
                for h in COLD_H:
                    rows.append({"site": o["site"], "id": o["id"], "kind": "cold", "D": mat.index[D], "h": h})
                    ctxs.append(gap_free(A[D - h:D].ravel()))
        nv = nights(o["s"])
        x = nv.to_numpy(np.float32)
        for i in range(7, len(x)):
            rows.append({"site": o["site"], "id": o["id"], "kind": "night", "D": nv.index[i], "h": i})
            ctxs.append(x[max(0, i - 90):i])
        if o["site"] == "Huế" and len(x) >= 60:
            lev = float(np.median(x))
            for rep in range(5):
                s0 = int(RNG.integers(35, len(x) - 14))
                for p in INJ:
                    y = x.copy()
                    y[s0:] += p / 100 * lev
                    for t in range(s0, s0 + 14):
                        rows.append({"site": o["site"], "id": o["id"], "kind": "nightinj", "D": nv.index[t], "h": t,
                                     "rep": rep, "s0": s0, "p": p})
                        ctxs.append(y[max(0, t - 90):t])
    return pd.DataFrame(rows), ctxs


def run(fc, ctxs: list[np.ndarray], jobs: pd.DataFrame) -> np.ndarray:
    out = np.full((len(ctxs), 96, 3), np.nan, np.float32)
    for kinds, h in ((("day", "cold"), 96), (("night", "nightinj"), 1)):
        sel = np.flatnonzero(jobs.kind.isin(kinds).to_numpy())
        q = np.asarray(fc([ctxs[i] for i in sel], h))
        out[sel, :h] = q[:, :h, :]
        print(kinds, "done", flush=True)
    return out


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    jobs, ctxs = build()
    jobs.to_csv(OUT / "jobs.csv", index=False)
    print(jobs.groupby(["site", "kind"]).size(), flush=True)
    models = {"chr2": lambda c, h: chronos_forecast(c, h, "amazon/chronos-2"), "tfm": timesfm_forecast}
    for key in sys.argv[1:] or list(models):
        q = run(models[key], ctxs, jobs)
        np.savez_compressed(OUT / f"fc_{key}.npz", q10=q[..., 0], q50=q[..., 1], q90=q[..., 2])
        print(key, "saved", flush=True)


if __name__ == "__main__":
    main()
