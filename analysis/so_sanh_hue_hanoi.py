"""Hà Nội vs Huế: same measurements, same rules — does what we chose for Hà Nội transfer, and what generalises?

Data
  Hà Nội: 6 DMA flow series (bước 2.1 inputs), dense 26/11 (02/12 for 44.3/44.4) → 16/12, 15-min, m³/h.
  Huế   : 76 "detect" meters of the Huewaco pilot (experiments/huewaco_pilot/out2/clean.npz), 01/06 → 13/12,
          15-min, m³/h; flat / spike / outage frames removed, analysis from each meter's start.

A. Profile (same metrics both sites; Huế also on the same calendar window 22/11–13/12 as Hà Nội)
   night level (median 01:00–04:45, ≥14/16 frames), day mean, night/day ratio, night noise σ_n/level
   (σ_n = 1.4826·MAD of night − median of ≤28 previous nights), lag-1 autocorrelation of that residual,
   15-min noise σ/normal per period (2b normal, leave-one-day-out errors = method 2b_res), weekend/weekday ratio,
   share of missing/flagged frames.
B. Night rules on Huế real nights (6 months): alerts per meter-month on the real series (an upper bound of false
   alarms: real leaks and operations are inside) and catch within 14 nights of steps added to the real nights
   (+10/20/30 % of the meter's night level, +20/50 l/min; 5 random starts per meter, ≥28 nights of history).
   Rules: MW α=0.01 (Hà Nội 3.1), MW α=0.01 & rise ≥10 % (Huế "B2" part), CUSUM k=0.5 h=5 (Yorkshire), 2 nights r>3.
C. Can 3 weeks predict? Huế, per meter: bootstrap simulator (bước 3.1) from the first 21 valid nights → predicted
   false events/month and catch of +20 % within 14 nights; compared with B on the real 6 months. Also a simulator
   from all nights (isolates simulator error from short-window error).
D. 15-min rule on Huế real data: KM 4/4 r>2.5 (Hà Nội 3.2) on 2b_res residuals; alert episodes per meter-month
   (grouped 48 h) and catch of bursts added to real days: 2 h at +50/100 %, 6 h at +30 % of the 2b normal.
   z swept to see if the same z gives the same false rate on both sites.

Output: reports/so-sanh-hue/  ho_so.csv, luat_dem_hue.csv, du_doan_3_tuan.csv, luat_15p.csv
"""
from __future__ import annotations

import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from buoc2_1_duong_binh_thuong import OUT as IN  # noqa: E402
from buoc3_1_luat_dem import NightSimulator, night_values, onsets, statistics  # noqa: E402

warnings.simplefilter("ignore", RuntimeWarning)
OUT = IN.parent / "so-sanh-hue"
HUE = Path(__file__).resolve().parents[2] / "experiments" / "huewaco_pilot" / "out2"
DAY0 = pd.Timestamp("2026-06-01")
RNG = np.random.default_rng(20261221)
PERIODS = {"Đêm 01–05": range(1, 5), "Sáng 05–09": range(5, 9), "Ngày 09–17": range(9, 17),
           "Tối 17–22": range(17, 22), "Khuya 22–01": [22, 23, 0]}
SLOT_P = np.empty(96, dtype=object)
for _p, _h in PERIODS.items():
    for h in _h:
        SLOT_P[h * 4:h * 4 + 4] = _p
SCHEDULED = ("34-DMA1",)
LPM = 1000 / 60          # m³/h → l/min
NIGHT_RULES = {"MW a=0.01 (Hà Nội)": ("MW", 0.01, 0.0), "MW a=0.01 & tăng≥10%": ("MW", 0.01, 0.10),
               "CUSUM k=0.5 h=5": ("CUSUM", 0.5, 5.0), "2 đêm r>3": ("NC", 2, 3.0)}
KM_Z = (2.0, 2.5, 3.0, 3.5)


# ---------------------------------------------------------------- loading
def load_hanoi() -> list[dict]:
    names = pd.read_csv(IN / "doi_tuong.csv")
    out = []
    for _, t in names[names.dai_luong == "flow"].iterrows():
        f = pd.read_csv(IN / f"du_bao_15p_{t.slug}.csv", index_col=0, parse_dates=True)
        f = f[f.index >= t.dense_from]
        v = f.value.where(~f.excluded.astype(bool))
        out.append({"site": "Hà Nội", "id": t.doi_tuong.removeprefix("DMA ").split(" (")[0], "s": v,
                    "scheduled": any(k in t.doi_tuong for k in SCHEDULED)})
    return out


def load_hue() -> list[dict]:
    d = np.load(HUE / "clean.npz")
    m = pd.read_csv(HUE / "meters.csv")
    Q = d["Q"].astype(float)
    Q[d["flat"] | d["spike"] | d["outage"]] = np.nan
    idx = pd.date_range(DAY0, periods=Q.shape[0], freq="15min")
    out = []
    for j in np.flatnonzero(m.use == "detect"):
        s = pd.Series(Q[:, j], index=idx)
        s = s[s.index >= DAY0 + pd.Timedelta(days=int(m.start[j]))]
        out.append({"site": "Huế", "id": m.name[j], "s": s, "scheduled": False})
    return out


def day_mat(s: pd.Series) -> pd.DataFrame:
    s = s.asfreq("15min")
    d = s.index.normalize()
    slot = s.index.hour * 4 + s.index.minute // 15
    return pd.DataFrame({"v": s.to_numpy(), "d": d, "k": slot}).pivot_table(index="d", columns="k", values="v",
                                                                              dropna=False).reindex(columns=range(96))


def nights(s: pd.Series) -> pd.Series:
    nv = night_values(pd.DataFrame({"value": s, "excluded": s.isna()}), str(s.index[0].date()))
    return nv.trung_vi[nv.hop_le]


# ---------------------------------------------------------------- 2b_res, vectorised
def bands_2b(mat: pd.DataFrame, scheduled: bool, window: int = 28, min_days: int = 7):
    """normal, σ (days × 96) with the bước 2.2 method 2b_res: k±1 slots (exact for scheduled), same day type
    when ≥3 such days, σ per period from leave-one-day-out errors, floor 3 %."""
    A = mat.to_numpy()
    nd = len(A)
    wk = mat.index.dayofweek >= 5
    sh = [0] if scheduled else [-1, 0, 1]
    A3 = np.stack([np.roll(A, -s_, axis=1) for s_ in sh], axis=2)        # day × slot × neighbour
    N, S = np.full((nd, 96), np.nan), np.full((nd, 96), np.nan)
    for D in range(nd):
        rows = np.arange(max(0, D - window), D)
        rows = rows[np.isfinite(A[rows]).any(axis=1)]
        if len(rows) < min_days:
            continue
        same = rows[wk[rows] == wk[D]]
        w = rows if scheduled or len(same) < 3 else same
        W3 = A3[w]
        n = np.nanmedian(W3.reshape(len(w), 96, -1).transpose(1, 0, 2).reshape(96, -1), axis=1)
        res = np.full((len(w), 96), np.nan)
        for i in range(len(w)):
            o = np.delete(W3, i, axis=0)
            res[i] = A[w[i]] - np.nanmedian(o.transpose(1, 0, 2).reshape(96, -1), axis=1)
        sig = np.empty(96)
        for p in PERIODS:
            mm = SLOT_P == p
            r = res[:, mm].ravel()
            r = r[np.isfinite(r)]
            sig[mm] = 1.4826 * np.median(np.abs(r - np.median(r))) if len(r) else np.nan
        N[D], S[D] = n, np.maximum(sig, 0.03 * np.abs(n))
    return N, S


# ---------------------------------------------------------------- A. profile
def profile(o: dict, lo: pd.Timestamp | None = None, hi: pd.Timestamp | None = None) -> dict:
    s = o["s"] if lo is None else o["s"][(o["s"].index >= lo) & (o["s"].index < hi)]
    if lo is not None and o["site"] == "Huế":
        s = o["s"][o["s"].index < hi]        # history before the window is allowed for baselines
    nv = nights(s)
    x = nv.to_numpy()
    med = np.array([np.median(x[max(0, i - 28):i]) if i >= 7 else np.nan for i in range(len(x))])
    r = (x - med)
    keep = np.isfinite(r)
    if lo is not None:
        keep &= nv.index >= lo
    rr = r[keep]
    lev = float(np.median(x[nv.index >= lo])) if lo is not None else float(np.median(x))
    sig_n = 1.4826 * np.median(np.abs(rr - np.median(rr))) if len(rr) >= 5 else np.nan
    ac = float(pd.Series(r).corr(pd.Series(r).shift(1))) if keep.sum() >= 8 else np.nan
    mat = day_mat(s)
    N, S = bands_2b(mat, o["scheduled"])
    use = np.ones(len(mat), bool) if lo is None else (mat.index >= lo)
    rel = {p: float(np.nanmedian((S / N)[use][:, SLOT_P == p])) for p in PERIODS}
    sw = s if lo is None else s[s.index >= lo]
    daily = sw.groupby(sw.index.normalize()).mean()
    wk = daily.index.dayofweek >= 5
    return {"site": o["site"], "id": o["id"], "so_dem": int(len(rr)), "dem_m3h": lev,
            "ngay_tb_m3h": float(sw.mean()), "dem_tren_ngay": lev / float(sw.mean()),
            "nhieu_dem_%": 100 * sig_n / lev if lev > 0 else np.nan, "tu_tuong_quan_dem": ac,
            **{f"nhieu_15p_%_{p.split()[0]}": 100 * v for p, v in rel.items()},
            "cuoi_tuan_tren_thuong": float(daily[wk].median() / daily[~wk].median()) if wk.any() else np.nan,
            "thieu_%": 100 * float(sw.isna().mean())}


# ---------------------------------------------------------------- B/C. night rules
def night_cond(x: np.ndarray, rule: tuple) -> np.ndarray:
    st = statistics(x)
    fam, a, b = rule
    if fam == "MW":
        c = np.nan_to_num(st["mw_p"], nan=1.0) < a
        if b > 0:
            A = np.array([np.median(x[max(0, i - 6):i + 1]) for i in range(len(x))])
            Bm = np.array([np.median(x[max(0, i - 34):max(0, i - 6)]) if i >= 13 else np.nan for i in range(len(x))])
            c &= np.nan_to_num(A / Bm - 1, nan=0) >= b
        return c
    r = np.nan_to_num(st["r0"], nan=np.nan)
    if fam == "CUSUM":
        s_, out = 0.0, np.zeros(len(r), bool)
        for i, v in enumerate(r):
            s_ = 0.0 if np.isnan(v) else max(0.0, s_ + v - a)
            out[i] = s_ > b
        return out
    hit = np.nan_to_num(r, nan=-np.inf) > b
    run = np.zeros(len(hit), int)
    for i, h in enumerate(hit):
        run[i] = run[i - 1] + 1 if h and i else int(h)
    return run >= a


def night_rules_hue(hue: list[dict]) -> pd.DataFrame:
    rows = []
    for o in hue:
        nv = nights(o["s"])
        x = nv.to_numpy()
        if len(x) < 60:
            continue
        lev = float(np.median(x))
        months = (len(x) - 28) / 30.4
        for name, rule in NIGHT_RULES.items():
            ev = onsets(night_cond(x, rule))
            rows.append({"id": o["id"], "luat": name, "dang": "thuc_te", "co": None, "dem_m3h": lev,
                         "bao_moi_thang": int((ev >= 28).sum()) / months})
        for kind, size in [("%", 10), ("%", 20), ("%", 30), ("l/p", 20), ("l/p", 50)]:
            add = size / 100 * lev if kind == "%" else size / LPM
            for rep in range(5):
                s0 = int(RNG.integers(35, len(x) - 14))
                y = x.copy()
                y[s0:] += add
                for name, rule in NIGHT_RULES.items():
                    c = night_cond(y[:s0 + 14], rule)
                    c0 = night_cond(x[:s0 + 14], rule)
                    pre = onsets(c[:s0])
                    o2 = onsets(c)
                    hit = o2[(o2 >= s0)]
                    # alert already open within the 7 nights before the leak suppresses a new opening: count a
                    # condition-true night in the window as caught as well
                    caught = len(hit) > 0 or c[s0:s0 + 14].any()
                    rows.append({"id": o["id"], "luat": name, "dang": kind, "co": size, "dem_m3h": lev,
                                 "bat_14": bool(caught), "nen_14": bool(c0[s0:s0 + 14].any()),
                                 "tre": int(np.flatnonzero(c[s0:s0 + 14])[0]) if c[s0:s0 + 14].any() else np.nan,
                                 "dang_bao_truoc": bool(len(pre) and c[max(0, s0 - 7):s0].any())})
    return pd.DataFrame(rows)


def predict_3w(hue: list[dict]) -> pd.DataFrame:
    rule = NIGHT_RULES["MW a=0.01 (Hà Nội)"]
    rows = []
    for o in hue:
        x = nights(o["s"]).to_numpy()
        if len(x) < 60:
            continue
        for src, xs in (("21 đêm đầu", x[:21]), ("toàn bộ", x)):
            sim = NightSimulator(xs)
            fa = sum(int((onsets(night_cond(sim.draw(60 + 365), rule)) >= 60).sum()) for _ in range(10)) / (10 * 12)
            catch = []
            for _ in range(60):
                b = sim.draw(60 + 28)
                b[60:] += 0.2 * sim.level
                catch.append(night_cond(b, rule)[60:74].any())
            rows.append({"id": o["id"], "nguon": src, "du_doan_bao_nham_thang": fa, "du_doan_bat_20%": np.mean(catch),
                         "nhieu_%": 100 * 1.4826 * np.median(np.abs(sim.res)) / sim.level})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- D. 15-min rule
def km(R: np.ndarray, z: float, k: int = 4, m: int = 4) -> np.ndarray:
    hit = np.nan_to_num(R, nan=-np.inf) > z
    cs = np.concatenate([[0], np.cumsum(hit)])
    T = len(R)
    return (cs[1:] - cs[np.maximum(np.arange(T) - m + 1, 0)]) >= k


def episodes(c: np.ndarray, group: int = 192) -> np.ndarray:
    idx = np.flatnonzero(c)
    keep, last = [], -10 ** 9
    for i in idx:
        if i - last > group:
            keep.append(i)
        last = i
    return np.array(keep, int)


def rule15(series: list[dict]) -> pd.DataFrame:
    rows = []
    for o in series:
        mat = day_mat(o["s"])
        N, S = bands_2b(mat, o["scheduled"])
        A = mat.to_numpy()
        ok = np.isfinite(N).all(axis=1)
        if ok.sum() < 5:
            continue
        R = ((A - N) / S)[ok].ravel()
        days = ok.sum()
        for z in KM_Z:
            rows.append({"site": o["site"], "id": o["id"], "z": z, "dang": "thuc_te",
                         "bao_moi_thang": len(episodes(km(R, z))) / (days / 30.4)})
        Ad, Nd, Sd = A[ok], N[ok], S[ok]
        for lab, frames, pct in (("2h +50%", 8, 50), ("2h +100%", 8, 100), ("6h +30%", 24, 30)):
            for rep in range(min(40, 4 * days)):
                d = int(RNG.integers(0, days))
                st = int(RNG.integers(0, 96))
                v = Ad.ravel().copy()
                pos = d * 96 + st
                seg = slice(pos, min(pos + frames, len(v)))
                v[seg] += pct / 100 * Nd.ravel()[seg]
                Rl = (v - Nd.ravel()) / Sd.ravel()
                lo, hi = max(0, pos - 8), min(len(v), pos + frames + 8)
                for z in KM_Z:
                    c = km(Rl[lo:hi], z)
                    base = km(R[lo:hi], z)
                    w = slice(pos - lo, pos - lo + frames + 3)
                    rows.append({"site": o["site"], "id": o["id"], "z": z, "dang": lab,
                                 "bat": bool(c[w].any() and not base[w].any())})
    return pd.DataFrame(rows)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    hn, hue = load_hanoi(), load_hue()
    lo, hi = pd.Timestamp("2026-11-22"), pd.Timestamp("2026-12-14")
    prof = [dict(profile(o), cua_so="toàn bộ") for o in hn + hue]
    prof += [dict(profile(o, lo, hi), cua_so="22/11–13/12") for o in hue]
    pd.DataFrame(prof).to_csv(OUT / "ho_so.csv", index=False)
    print("A done")
    night_rules_hue(hue).to_csv(OUT / "luat_dem_hue.csv", index=False)
    print("B done")
    predict_3w(hue).to_csv(OUT / "du_doan_3_tuan.csv", index=False)
    print("C done")
    rule15(hn + hue).to_csv(OUT / "luat_15p.csv", index=False)
    print("D done")


if __name__ == "__main__":
    main()
