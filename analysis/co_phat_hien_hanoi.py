"""Smallest detectable leak per Hà Nội DMA, and the 7-vs-28-night step test (AR0.0-7, Huế 22/12) beside the live MW α=0.01.

Same night values and simulator as buoc3_1 (reports/buoc3-1/dem_*.csv). Detectable size = smallest step whose event opens within
14 nights in ≥ 50 / 80 % of simulated windows with no event in the leak-free twin. False rate = events per DMA-month on leak-free nights.
The simulator underestimates real false alarms about 2x (so-sanh-hue-hanoi.md). Offline only: no DB, no product code.
Output: reports/co-phat-hien/ co_phat_hien.csv, bao_nham.csv, thuc_te.csv"""
from __future__ import annotations
import sys, warnings
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).parent))
from buoc2_1_duong_binh_thuong import OUT as IN  # noqa: E402
import buoc3_1_luat_dem as B  # noqa: E402
warnings.simplefilter("ignore", RuntimeWarning)
OUT = IN.parent / "co-phat-hien"; SZ = np.array([1, 2, 3, 5, 7, 10, 15, 20, 30, 50, 75, 100, 150]); LPM = 1000/60; N, H, BURN = 200, 14, 60
THR = (2.0, 2.5, 3.0, 3.5, 4.0, 5.0)


def step_t(x):
    A = B.win(np.r_[np.full(6, np.nan), x], 7)[:len(x)]; R = B.past_windows(x, 28, 6)
    m = np.nanmedian(R, 1); s = B.robust_sigma(R, m); a = np.clip((A-m[:, None])/s[:, None], -8, 8); b = np.clip((R-m[:, None])/s[:, None], -3, 3)
    na, nb = np.isfinite(a).sum(1), np.isfinite(b).sum(1); v = (np.nanvar(a, 1)*na+np.nanvar(b, 1)*nb)/np.maximum(na+nb-2, 1)
    return np.where((na == 7) & (nb >= B.MIN_W), (np.nanmean(a, 1)-np.nanmean(b, 1))/np.sqrt(v*(1/na+1/np.maximum(nb, 1))), -np.inf)


def conds(x):
    return {"MW α=0,01 (đang chạy)": B.condition(B.statistics(x), "MW", (.01,)), **{f"Bậc 7/28 t>{c}": step_t(x) > c for c in THR}}


def size_at(c, p, lev):
    c = np.maximum.accumulate(c); k = np.flatnonzero(c >= p)
    if not len(k): return np.inf
    k = k[0]; return (SZ[0] if k == 0 else np.exp(np.interp(p, [c[k-1], c[k]], np.log([SZ[k-1], SZ[k]]))))*lev/100


def main():
    OUT.mkdir(parents=True, exist_ok=True); t = pd.read_csv(IN/"doi_tuong.csv"); fa, sz, real = [], [], []
    for _, d in t[t.dai_luong == "flow"].iterrows():
        nv = pd.read_csv(B.OUT/f"dem_{d.slug}.csv", index_col=0, parse_dates=True); x = nv.trung_vi[nv.hop_le]; sim = B.NightSimulator(x.to_numpy()); lev = sim.level
        for r, c in conds(x.to_numpy()).items(): real += [(d.doi_tuong, r, x.index[i].date()) for i in B.onsets(c)]
        ev = {}
        for _ in range(20):
            for r, c in conds(sim.draw(BURN+365)).items(): ev[r] = ev.get(r, 0)+(B.onsets(c) >= BURN).sum()
        fa += [(d.doi_tuong, r, e/(20*365/30.4)) for r, e in ev.items()]
        hit = {r: np.zeros(len(SZ)) for r in ev}; n = dict.fromkeys(ev, 0)
        for _ in range(N):
            b = sim.draw(BURN+H); c0 = conds(b); ok = {r: not c0[r][BURN-7:].any() for r in ev}
            for r in ev: n[r] += ok[r]
            for i, q in enumerate(SZ):
                y = b.copy(); y[BURN:] += q/100*lev
                for r, c in conds(y).items(): hit[r][i] += ok[r] and c[BURN:].any()
        for r in ev: sz.append((d.doi_tuong, len(x), lev*LPM, r, *(size_at(hit[r]/max(n[r], 1), p, lev*LPM) for p in (.5, .8))))
    a = pd.DataFrame(fa, columns=["dma", "luat", "bao_nham_thang"]); s = pd.DataFrame(sz, columns=["dma", "so_dem", "dem_nen_lpm", "luat", "co_50_lpm", "co_80_lpm"]); s["co_80_pct"] = 100*s.co_80_lpm/s.dem_nen_lpm
    s = s.merge(a); s.round(3).to_csv(OUT/"co_phat_hien.csv", index=False); a.to_csv(OUT/"bao_nham.csv", index=False); w = pd.DataFrame(real, columns=["dma", "luat", "dem_mo"]); w.to_csv(OUT/"thuc_te.csv", index=False)
    print(s.round(2).to_string(index=False)); print(w.to_string(index=False))


if __name__ == "__main__":
    main()
