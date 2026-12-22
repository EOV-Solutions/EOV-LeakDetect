"""22/12: do the Huế findings help the Hà Nội night rule (MW α=0.01, 7 vs 28 nights)? Offline only: no DB, no product code.

Candidates, fixed beforehand (not tuned here):
  dem7   MW OR ≥7 of the last 14 valid nights with r>1.5 and an excess ≥10 % of the 28-night median (intermittent leaks)
  ngay   Mann–Whitney on the daytime mean 07–22 h; gop = Stouffer sum of the night and the day z (a leak runs 24 h)
  va     MW night AND the 7-day daytime median is above the 28 before (day must confirm)
A Mann–Whitney at looser/stricter α is listed beside them: a candidate only helps if it beats that curve at the same alert rate.
Leaks run all day: +10/20/30 % of the night level; step, ramp (14 nights), intermittent (each day on with p=0.5).
  part hue   : 76 Huế meters, 6 real months, alerts/meter-month on the real series, catch − clean twin within 14 nights (28 intermittent)
  part hanoi : paired night/day bootstrap from the 6 real Hà Nội DMAs (optimistic), plus the nights each rule opens on real data
Output: reports/insight-hue/{hue,hanoi,thuc_te}.csv"""
from __future__ import annotations
import sys, warnings
from multiprocessing import get_context
from pathlib import Path
import numpy as np, pandas as pd
from scipy.stats import norm
sys.path.insert(0, str(Path(__file__).parent))
import so_sanh_hue_hanoi as S  # noqa: E402
from buoc3_1_luat_dem import NightSimulator, onsets, statistics  # noqa: E402
warnings.simplefilter("ignore", RuntimeWarning)
OUT = S.IN.parent/"insight-hue"; SZ = (10, 20, 30); SH = ("bac", "doc", "ngat_quang"); ALPHA = (.05, .02, .01, .005, .002)


DAY = .5 if sys.argv[-1] == "nua" else 1.   # share of the night leak that also runs by day (lower daytime pressure)


def pair(s):
    s = s.asfreq("15min"); n = S.nights(s); h = s[(s.index.hour >= 7) & (s.index.hour < 22)]; g = h.groupby(h.index.normalize())
    return pd.DataFrame({"dem": n, "ngay": g.mean().where(g.count() >= 48)}).dropna(subset=["dem"])


def rules(n, d):
    a = statistics(n); p = np.nan_to_num(a["mw_p"], nan=1.); b = statistics(np.where(np.isfinite(d), d, np.nan)); q = np.nan_to_num(b["mw_p"], nan=1.); zn, zd = norm.isf(np.clip(p, 1e-12, 1)), norm.isf(np.clip(q, 1e-12, 1)); have = np.isfinite(b["mw_p"])
    pad = np.r_[np.full(28, np.nan), n]; W = np.lib.stride_tricks.sliding_window_view(pad, 28)[:len(n)]; m = np.nanmedian(W, 1); u = (np.nan_to_num(a["r0"], nan=-9) > 1.5) & (n-m >= .1*abs(m)); c = np.cumsum(np.r_[0, u]); k = c[1:]-c[np.maximum(np.arange(len(n))-13, 0)]; cnt = (k >= 7) & u
    o = {f"MW {x:g}": p < x for x in ALPHA}; o["dem7 + MW 0.01"] = o["MW 0.01"] | cnt; o["dem7 + MW 0.005"] = o["MW 0.005"] | cnt
    for x in (.01, .005): o[f"ngày {x:g}"] = q < x
    st = np.where(have, (zn+zd)/np.sqrt(2), zn)
    for x in (.01, .005, .002, .001): o[f"gộp đêm+ngày {x:g}"] = norm.sf(st) < x
    md = np.nan_to_num(b["m7"], nan=1.) > 0
    for x in (.02, .01): o[f"MW {x:g} và ngày tăng"] = (p < x) & md
    return o


def leak(sh, L, rng):
    return np.ones(L) if sh == "bac" else np.minimum((np.arange(L)+1)/14, 1.) if sh == "doc" else (rng.random(L) < .5).astype(float)


def hue_one(a):
    i, m = a; rng = np.random.default_rng([2212, i]); P = pair(m["s"]); n, d = P.dem.to_numpy(), P.ngay.to_numpy(); L = len(n); R = []
    if L < 80: return R
    c0 = rules(n, d); on = {r: onsets(c) for r, c in c0.items()}; lev = np.median(n); R += [("fa", i, r, "", 0, (o >= 35).sum(), (L-35)/30.4) for r, o in on.items()]
    for s0 in rng.integers(35, L-29, 5):
        for sh in SH:
            pr = leak(sh, L-s0, rng); H = 28 if sh == "ngat_quang" else 14
            for q in SZ:
                y = np.zeros(L); y[s0:] = pr*q/100*abs(lev); c = rules(n+y, d+DAY*y); R += [("bat", i, r, sh, q, float(((onsets(c[r]) >= s0) & (onsets(c[r]) < s0+H)).any()), float(((on[r] >= s0) & (on[r] < s0+H)).any())) for r in c]
    return R


def hanoi_one(a):
    i, name, P = a; rng = np.random.default_rng([2213, i]); P = P.copy(); P["ngay"] = P.ngay.fillna(P.ngay.median()); sn, sd = NightSimulator(P.dem.to_numpy()), NightSimulator(P.ngay.to_numpy()); lev = sn.level; R = []
    def draw(n):
        k = np.concatenate([np.arange(b, b+3) for b in rng.integers(0, len(sn.res)-2, n//3+1)])[:n]; return sn.level+sn.res[k], sd.level+sd.res[k]
    for _ in range(12):
        for r, c in rules(*draw(425)).items(): R.append(("fa", name, r, "", 0, (onsets(c) >= 60).sum(), 365/30.4))
    for _ in range(60):
        for sh in SH:
            n, d = draw(92); H = 28 if sh == "ngat_quang" else 14; pr = leak(sh, 32, rng); c0 = rules(n, d)
            for q in SZ:
                y = np.zeros(92); y[60:] = pr*q/100*lev; c = rules(n+y, d+y)
                for r in c: o, z = onsets(c[r]), onsets(c0[r]); R.append(("bat", name, r, sh, q, float(((o >= 60) & (o < 60+H)).any()), float(((z >= 60) & (z < 60+H)).any())))
    return R


def table(R):
    D = pd.DataFrame(R, columns=["loai", "nguon", "luat", "dang", "co", "a", "b"]); f = D[D.loai == "fa"].groupby("luat")[["a", "b"]].sum(); b = D[D.loai == "bat"].copy(); b["l"] = 100*(b.a-b.b)
    t = b.pivot_table(index="luat", columns="dang", values="l")[list(SH)]; t.insert(0, "hon_nen", b.groupby("luat").l.mean()); t.insert(0, "bat", 100*b.groupby("luat").a.mean()); t.insert(0, "bao_thang", f.a/f.b); return D, t.reindex(list(dict.fromkeys(D.luat)))


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True); part = sys.argv[1]  # hue [nua] | hanoi; pd.set_option("display.width", 200)
    if part == "hue":
        with get_context("fork").Pool(8) as p: R = sum(p.imap_unordered(hue_one, list(enumerate(S.load_hue()))), [])
        D, t = table(R); D.to_parquet(OUT/f"hue_ca{'_nua' if DAY < 1 else ''}.parquet")
    else:
        H = [(i, m["id"], pair(m["s"])) for i, m in enumerate(S.load_hanoi())]; w = [(n, r, P.index[k].date()) for _, n, P in H for r, c in rules(P.dem.to_numpy(), P.ngay.to_numpy()).items() for k in onsets(c)]; w = pd.DataFrame(w, columns=["dma", "luat", "dem_mo"]); w.to_csv(OUT/"thuc_te.csv", index=False); print(w.groupby(["luat", "dma"]).dem_mo.apply(lambda x: ", ".join(map(str, x))).to_string())
        with get_context("fork").Pool(6) as p: R = sum(p.map(hanoi_one, H), [])
        D, t = table(R)
    t.round(3).to_csv(OUT/f"{part}{'_nua' if DAY < 1 else ''}.csv"); print(t.round(2).to_string())
