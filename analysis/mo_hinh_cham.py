"""Model test, stage 2 — score saved forecasts (mo_hinh_du_bao.py) inside the SAME frame as the rules:
normal line from a source → σ from that source's own past errors → the chosen rules.

Sources: 2b / 2a (bước 2.2), chr2 (Chronos-2), tfm (TimesFM 2.5); for models also "own band" σ = (q90−q10)/2.563.
  15-min (both sites): σ per period = 1.4826·MAD of the source's errors on the ≤28 previous days (≥7 days), floor 3 %
           (2b: leave-one-day-out errors, as in 2.2). Rule KM 4/4 frames > z, grouped 48 h; z swept.
           Real alert episodes per series-month; catch of bursts added to real days (same positions for every
           source; a day's forecast is made before the day, so a burst never enters its own context).
           Scored only on frames where every source exists.
  cold     (Huế): 15-min accuracy with only 3/7/14 days of history: 2b-cold (median of the h days, slots k±1)
           vs chr2 / tfm; |error| / mean of the day (WAPE).
  night    (Huế): r = (night − forecast)/σ, σ = 1.4826·MAD of the ≤28 previous one-step errors (≥7), floor 3 %.
           Rules CUSUM k=0.5 (h swept) and MW α=0.01 (no forecast) as reference. Injected steps: the models saw the
           leak in their context (forecasts redone on the injected series); net catch = caught − already alerting
           on the real series in the same 14 nights. Compared at equal real alert rate.

Output: reports/mo-hinh/  m15_doi.csv (z tradeoff), m15_chinh_xac.csv, cold.csv, dem_doi.csv, dem_bang_nhau.csv
"""
from __future__ import annotations

import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from buoc3_1_luat_dem import onsets, statistics  # noqa: E402
from so_sanh_hue_hanoi import SLOT_P, PERIODS, bands_2b, day_mat, episodes, km, load_hanoi, load_hue, nights  # noqa: E402

warnings.simplefilter("ignore", RuntimeWarning)
OUT = Path(__file__).resolve().parents[1] / "reports" / "mo-hinh"
RNG = np.random.default_rng(7)
MODELS = ("chr2", "tfm")
Z = np.round(np.arange(2.0, 6.01, 0.25), 2)
H = (1, 2, 3, 4, 5, 6, 8, 10, 12, 15, 20)
BURSTS = (("2h +50%", 8, 50), ("2h +100%", 8, 100), ("6h +30%", 24, 30))


def mad(a: np.ndarray) -> float:
    a = a[np.isfinite(a)]
    return 1.4826 * float(np.median(np.abs(a - np.median(a)))) if len(a) else np.nan


def past_sigma(E: np.ndarray, N: np.ndarray) -> np.ndarray:
    """σ per day × slot from the source's errors on the ≤28 previous days, per period, ≥7 days, floor 3 %."""
    S = np.full_like(E, np.nan)
    have = np.isfinite(E).sum(axis=1) >= 48
    for D in range(len(E)):
        rows = np.arange(max(0, D - 28), D)
        rows = rows[have[rows]]
        if len(rows) < 7:
            continue
        for p in PERIODS:
            m = SLOT_P == p
            S[D, m] = mad(E[rows][:, m].ravel())
        S[D] = np.maximum(S[D], 0.03 * np.abs(N[D]))
    return S


def load_fc():
    jobs = pd.read_csv(OUT / "jobs.csv", parse_dates=["D"])
    fc = {m: np.load(OUT / f"fc_{m}.npz") for m in MODELS if (OUT / f"fc_{m}.npz").exists()}
    return jobs, {m: (f["q10"], f["q50"], f["q90"]) for m, f in fc.items()}


def score15(series: list[dict], jobs: pd.DataFrame, fc: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    trade, acc = [], []
    J = jobs[jobs.kind == "day"]
    for o in series:
        mat = day_mat(o["s"])
        A = mat.to_numpy()
        src = {}
        N2b, S2b = bands_2b(mat, o["scheduled"])
        src["2b"] = (N2b, S2b)
        j = J[(J.site == o["site"]) & (J.id == o["id"])]
        pos = mat.index.get_indexer(j.D)
        for m, (q10, q50, q90) in fc.items():
            N = np.full_like(A, np.nan)
            Q = np.full_like(A, np.nan)
            N[pos], Q[pos] = q50[j.index], (q90[j.index] - q10[j.index]) / 2.563
            src[m] = (N, past_sigma(A - N, N))
            src[m + " (dải tự có)"] = (N, np.maximum(Q, 0.03 * np.abs(N)))
        ok = np.isfinite(A) & np.logical_and.reduce([np.isfinite(N) & np.isfinite(S) for N, S in src.values()])
        days = ok.any(axis=1)
        if days.sum() < 5:
            continue
        n_month = days.sum() / 30.4
        # same burst positions for every source
        bpos = [(lab, fr, pct, int(RNG.choice(np.flatnonzero(days))), int(RNG.integers(0, 96)))
                for lab, fr, pct in BURSTS for _ in range(min(40, 4 * int(days.sum())))]
        for name, (N, S) in src.items():
            R = np.where(ok, (A - N) / S, np.nan).ravel()
            e = (A - N)[ok]
            acc.append({"site": o["site"], "id": o["id"], "nguon": name,
                        "wape_%": 100 * np.abs(e).sum() / np.abs(A[ok]).sum(),
                        "sigma_%": 100 * np.nanmedian((S / np.abs(N))[ok]),
                        "phu_80_%": 100 * np.mean(np.abs(((A - N) / S)[ok]) < 1.2816)})
            for z in Z:
                trade.append({"site": o["site"], "id": o["id"], "nguon": name, "z": z, "dang": "thuc_te",
                              "gia_tri": len(episodes(km(R, z))) / n_month})
            Nf, Sf = N.ravel(), S.ravel()
            for lab, fr, pct, d, st in bpos:
                p0 = d * 96 + st
                seg = np.arange(p0, min(p0 + fr, len(R)))
                Rl = R.copy()
                Rl[seg] += pct / 100 * Nf[seg] / Sf[seg]
                lo, hi = max(0, p0 - 8), min(len(R), p0 + fr + 8)
                w = slice(p0 - lo, p0 - lo + fr + 3)
                for z in Z:
                    c, b = km(Rl[lo:hi], z), km(R[lo:hi], z)
                    trade.append({"site": o["site"], "id": o["id"], "nguon": name, "z": z, "dang": lab,
                                  "gia_tri": float(c[w].any() and not b[w].any())})
        print(o["site"], o["id"], flush=True)
    return pd.DataFrame(trade), pd.DataFrame(acc)


def cold(hue: list[dict], jobs: pd.DataFrame, fc: dict) -> pd.DataFrame:
    rows = []
    J = jobs[jobs.kind == "cold"]
    for o in hue:
        mat = day_mat(o["s"])
        A = mat.to_numpy()
        j = J[J.id == o["id"]]
        for i, r in j.iterrows():
            D = mat.index.get_loc(r.D)
            y = A[D]
            W = A[D - r.h:D]
            W3 = np.stack([np.roll(W, -s, axis=1) for s in (-1, 0, 1)], axis=2)
            pred = {"2b (chỉ " + str(r.h) + " ngày)": np.nanmedian(W3.transpose(1, 0, 2).reshape(96, -1), axis=1)}
            for m, (_, q50, _) in fc.items():
                pred[m] = q50[i]
            okd = np.isfinite(y)
            for name, p in pred.items():
                k = okd & np.isfinite(p)
                rows.append({"id": o["id"], "h": r.h, "nguon": name.split(" (")[0],
                             "wape_%": 100 * np.abs(y[k] - p[k]).sum() / np.abs(y[k]).sum()})
    return pd.DataFrame(rows)


def cusum_cond(r: np.ndarray, h: float, k: float = 0.5) -> np.ndarray:
    s, out = 0.0, np.zeros(len(r), bool)
    for i, v in enumerate(r):
        s = 0.0 if np.isnan(v) else max(0.0, s + v - k)
        out[i] = s > h
    return out


def night_resid(x: np.ndarray, f: np.ndarray) -> np.ndarray:
    e = x - f
    r = np.full(len(x), np.nan)
    for i in range(len(x)):
        past = e[max(0, i - 28):i]
        past = past[np.isfinite(past)]
        if len(past) >= 7 and np.isfinite(e[i]):
            r[i] = e[i] / max(mad(past), 0.03 * abs(f[i]))
    return r


def f2a(x: np.ndarray) -> np.ndarray:
    return np.array([np.median(x[max(0, i - 28):i]) if i >= 7 else np.nan for i in range(len(x))])


def night(hue: list[dict], jobs: pd.DataFrame, fc: dict) -> pd.DataFrame:
    rows = []
    for o in hue:
        x = nights(o["s"]).to_numpy()
        if len(x) < 60:
            continue
        months = (len(x) - 35) / 30.4
        jr = jobs[(jobs.id == o["id"]) & (jobs.kind == "night")]
        ji = jobs[(jobs.id == o["id"]) & (jobs.kind == "nightinj")]
        F = {"2a": f2a(x)}
        for m, (_, q50, _) in fc.items():
            f = np.full(len(x), np.nan)
            f[jr.h.to_numpy()] = q50[jr.index, 0]
            F[m] = f
        Rr = {s: night_resid(x, f) for s, f in F.items()}
        for s, r in Rr.items():
            for h in H:
                ev = onsets(cusum_cond(r, h))
                rows.append({"id": o["id"], "nguon": s, "h": h, "dang": "thuc_te", "gia_tri": (ev >= 35).sum() / months})
        st = statistics(x)
        mw_real = np.nan_to_num(st["mw_p"], nan=1) < 0.01
        rows.append({"id": o["id"], "nguon": "MW (không dự báo)", "h": 0, "dang": "thuc_te",
                     "gia_tri": (onsets(mw_real) >= 35).sum() / months})
        lev = float(np.median(x))
        for (rep, p), g in ji.groupby(["rep", "p"]):
            s0 = int(g.s0.iloc[0])
            y = x.copy()
            y[s0:] += p / 100 * lev
            Fi = {"2a": f2a(y)}
            for m, (_, q50, _) in fc.items():
                f = F[m].copy()
                f[g.h.to_numpy()] = q50[g.index, 0]
                Fi[m] = f
            end = s0 + 14
            for s, f in Fi.items():
                r = night_resid(y[:end], f[:end])
                for h in H:
                    c, b = cusum_cond(r, h), cusum_cond(Rr[s][:end], h)
                    rows.append({"id": o["id"], "nguon": s, "h": h, "dang": f"+{p}%",
                                 "gia_tri": float(c[s0:end].any()), "nen": float(b[s0:end].any())})
            c = np.nan_to_num(statistics(y[:end])["mw_p"], nan=1) < 0.01
            rows.append({"id": o["id"], "nguon": "MW (không dự báo)", "h": 0, "dang": f"+{p}%",
                         "gia_tri": float(c[s0:end].any()), "nen": float(mw_real[s0:end].any())})
        print("đêm", o["id"], flush=True)
    return pd.DataFrame(rows)


def main() -> None:
    jobs, fc = load_fc()
    hn, hue = load_hanoi(), load_hue()
    what = sys.argv[1:] or ["15", "cold", "night"]
    if "15" in what:
        t, a = score15(hn + hue, jobs, fc)
        t.to_csv(OUT / "m15_doi.csv", index=False)
        a.to_csv(OUT / "m15_chinh_xac.csv", index=False)
    if "cold" in what:
        cold(hue, jobs, fc).to_csv(OUT / "cold.csv", index=False)
    if "night" in what:
        night(hue, jobs, fc).to_csv(OUT / "dem_doi.csv", index=False)


if __name__ == "__main__":
    main()
