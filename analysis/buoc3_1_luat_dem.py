"""Bước 3.1 — luật đêm: từ lưu lượng đêm tới sự kiện nghi rò (bắt rò nhỏ, rò tăng dần).

Night value (contract): median of the 15-min readings 01:00–04:45, ≥ 14 of 16 frames, no excluded frame.
Baseline (2a): median of the ≤ 28 valid nights before (≥ 7), σ = max(1.4826·MAD, 3% of the median).

Rule families (each gives a boolean 'condition' per night; an event opens on a night where the condition holds
and did not hold on any of the previous 7 valid nights):
  NC   N consecutive nights with r > z            r = (night − 2a) / σ
  CUSUM S = max(0, S + r − k) > h                 r against a baseline lagged 0 or 7 nights (lag 7 resists absorbing a slow rise)
  M7   (median of last 7 nights − median of the 28 before them) / σ_before > c
  MW   one-sided Mann–Whitney: last 7 nights > the 28 before them, p < α (normal approximation)
  MW+1DEM  MW, or a single night with r > z (catches a big step on its first night)

Evaluation
  Null: per DMA, nights simulated from its own dense real nights: robust linear trend removed (the suspected
        DMA 44.2 rise must not count as noise), residuals block-bootstrapped (block 3, keeps night-to-night
        correlation) around the median level. N_NULL series × NULL_NIGHTS nights → false events per DMA per month.
  Leak: the same simulator, plus a step (+p% from night s) or a ramp (0 → +p% over 14 nights, then flat),
        p in % of the DMA's median night flow; caught = an event opens within 7 / 14 nights of s; delay in nights.
        Baselines are recomputed walk-forward on the injected series, so absorption is part of the test.
  Real: every rule on the real dense nights 26/11–16/12 (excluded nights dropped).

Input : reports/buoc2-1/doi_tuong.csv, du_bao_15p_<slug>.csv
Output: reports/buoc3-1/
  dem_<slug>.csv        night value (median, contract) and mean of hourly means (research 2.1), valid flag
  bao_nham.csv          rule × param × DMA: false events per month on the null simulation
  bat.csv               rule × param × DMA × shape × size: % caught within 7 / 14 nights, median delay
  thuc_te.csv           rule × param × DMA: event-opening nights on the real data
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from numpy.lib.stride_tricks import sliding_window_view as win
from scipy.stats import norm

sys.path.insert(0, str(Path(__file__).parent))
from buoc2_1_duong_binh_thuong import OUT as IN  # noqa: E402

OUT = IN.parent / "buoc3-1"
RNG = np.random.default_rng(20261221)
W, MIN_W, K7, FLOOR, REFRACTORY = 28, 7, 7, 0.03, 7
N_NULL, NULL_NIGHTS, BURN = 40, 365, 60
N_LEAK, HORIZON = 120, 14
SIZES = [5, 10, 15, 20, 30, 50]
SHAPES = ("bac", "doc")             # step, ramp
RULES = ([("NC", f"N={n},z={z}", (n, z)) for n in (1, 2, 3, 4) for z in np.round(np.arange(1.0, 4.01, 0.25), 2)]
         + [("CUSUM", f"lag={lag},k={k},h={h}", (lag, k, h)) for lag in (0, 7) for k in (0.25, 0.5, 1.0)
            for h in (1, 2, 3, 4, 5, 6, 8, 10)]
         + [("M7", f"c={c}", (c,)) for c in np.round(np.arange(0.5, 4.01, 0.25), 2)]
         + [("MW", f"a={a}", (a,)) for a in (0.1, 0.05, 0.02, 0.01, 0.005, 0.002, 0.001, 0.0005)]
         + [("MW+1DEM", f"a={a},z={z}", (a, z)) for a in (0.02, 0.01, 0.005) for z in (3.0, 3.5, 4.0, 5.0)])


def night_values(f: pd.DataFrame, dense_from: str) -> pd.DataFrame:
    f = f[f.index >= dense_from]
    x = f.value.where(~f.excluded.astype(bool))
    n = x[(x.index.hour >= 1) & (x.index.hour < 5)]
    day = n.index.normalize()
    g = n.groupby(day)
    bad = f.excluded.astype(bool)[(f.index.hour >= 1) & (f.index.hour < 5)].groupby(day).any()
    ok = (g.count() >= 14) & ~bad.reindex(g.count().index, fill_value=False)
    hourly = n.groupby([day, n.index.hour]).mean()
    hc = hourly.groupby(level=0).count()
    return pd.DataFrame({"trung_vi": g.median(), "tb_4_gio": hourly.groupby(level=0).mean().where(hc == 4),
                         "hop_le": ok})


def past_windows(x: np.ndarray, size: int, lag: int) -> np.ndarray:
    """Row D = the `size` values ending `lag + 1` nights before D (NaN-padded at the start)."""
    pad = np.concatenate([np.full(size + lag, np.nan), x])
    return win(pad, size)[: len(x)]


def robust_sigma(b: np.ndarray, med: np.ndarray) -> np.ndarray:
    mad = 1.4826 * np.nanmedian(np.abs(b - med[:, None]), axis=1)
    return np.maximum(mad, FLOOR * np.abs(med))


def statistics(x: np.ndarray) -> dict:
    """Per-night statistics for every rule family on one night series (valid nights only, in order)."""
    with np.errstate(all="ignore"):
        import warnings
        warnings.simplefilter("ignore", RuntimeWarning)
        out = {}
        for lag in (0, 7):
            B = past_windows(x, W, lag)
            enough = (~np.isnan(B)).sum(axis=1) >= MIN_W
            med = np.where(enough, np.nanmedian(B, axis=1), np.nan)
            out[f"r{lag}"] = (x - med) / robust_sigma(B, med)
        A = win(np.concatenate([np.full(K7 - 1, np.nan), x]), K7)[: len(x)]          # last 7 incl. D
        B = past_windows(x, W, K7 - 1)                                                # 28 before them
        nb = (~np.isnan(B)).sum(axis=1)
        okA = (~np.isnan(A)).all(axis=1) & (nb >= MIN_W)
        medB = np.nanmedian(B, axis=1)
        out["m7"] = np.where(okA, (np.median(A, axis=1) - medB) / robust_sigma(B, medB), np.nan)
        gt = (A[:, :, None] > B[:, None, :]).sum(axis=(1, 2)) + 0.5 * (A[:, :, None] == B[:, None, :]).sum(axis=(1, 2))
        n1, n2 = K7, nb
        mu, sd = n1 * n2 / 2, np.sqrt(n1 * n2 * (n1 + n2 + 1) / 12)
        out["mw_p"] = np.where(okA, norm.sf((gt - mu - 0.5) / sd), np.nan)
    return out


def condition(st: dict, family: str, p: tuple) -> np.ndarray:
    if family == "NC":
        n, z = p
        hit = np.nan_to_num(st["r0"], nan=-np.inf) > z
        run = np.zeros(len(hit), dtype=int)
        for i, h in enumerate(hit):
            run[i] = run[i - 1] + 1 if h and i else int(h)
        return run >= n
    if family == "CUSUM":
        lag, k, h = p
        r = st[f"r{lag}"]
        s, out = 0.0, np.zeros(len(r), dtype=bool)
        for i, v in enumerate(r):
            s = 0.0 if np.isnan(v) else max(0.0, s + v - k)
            out[i] = s > h
        return out
    if family == "M7":
        return np.nan_to_num(st["m7"], nan=-np.inf) > p[0]
    if family == "MW+1DEM":
        return (np.nan_to_num(st["mw_p"], nan=1.0) < p[0]) | (np.nan_to_num(st["r0"], nan=-np.inf) > p[1])
    return np.nan_to_num(st["mw_p"], nan=1.0) < p[0]


def onsets(c: np.ndarray) -> np.ndarray:
    """Event-opening nights: condition true and false on the previous REFRACTORY nights."""
    idx = np.flatnonzero(c)
    keep, last = [], -10 ** 9
    for i in idx:
        if i - last > REFRACTORY:
            keep.append(i)
        last = i
    return np.array(keep, dtype=int)


class NightSimulator:
    """Nights with the real DMA's noise: detrended residuals, block bootstrap, around the median level."""

    def __init__(self, x: np.ndarray):
        t = np.arange(len(x))
        slopes = [(x[j] - x[i]) / (j - i) for i in range(len(x)) for j in range(i + 1, len(x))]
        b = np.median(slopes)                        # Theil–Sen slope
        res = x - b * t
        self.level = float(np.median(x))
        self.res = res - np.median(res)

    def draw(self, n: int) -> np.ndarray:
        blocks = []
        while sum(len(b) for b in blocks) < n:
            i = RNG.integers(0, len(self.res) - 2)
            blocks.append(self.res[i:i + 3])
        return self.level + np.concatenate(blocks)[:n]


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    names = pd.read_csv(IN / "doi_tuong.csv")
    flows = names[names.dai_luong == "flow"]
    fa_rows, catch_rows, real_rows = [], [], []
    for _, t in flows.iterrows():
        f = pd.read_csv(IN / f"du_bao_15p_{t.slug}.csv", index_col=0, parse_dates=True)
        nv = night_values(f, t.dense_from)
        nv.to_csv(OUT / f"dem_{t.slug}.csv")
        real = nv.trung_vi[nv.hop_le]
        x = real.to_numpy()
        print(t.doi_tuong, "đêm hợp lệ", len(x))

        # real data
        st = statistics(x)
        for fam, lab, p in RULES:
            for i in onsets(condition(st, fam, p)):
                real_rows.append({"doi_tuong": t.doi_tuong, "luat": fam, "tham_so": lab, "dem_mo": real.index[i].date()})

        sim = NightSimulator(x)
        # null: false events per month
        null_st = [statistics(sim.draw(BURN + NULL_NIGHTS)) for _ in range(N_NULL)]
        for fam, lab, p in RULES:
            ev = sum(int((onsets(condition(s, fam, p)) >= BURN).sum()) for s in null_st)
            fa_rows.append({"doi_tuong": t.doi_tuong, "luat": fam, "tham_so": lab,
                            "su_kien_nham_moi_thang": round(ev / (N_NULL * NULL_NIGHTS / 30.4), 3)})

        # leaks
        for shape in SHAPES:
            for size in SIZES:
                delays = {lab: [] for _, lab, _ in RULES}
                for _ in range(N_LEAK):
                    base = sim.draw(BURN + 2 * HORIZON + 30)
                    s0 = BURN + int(RNG.integers(0, 30))
                    add = np.zeros(len(base))
                    ramp = np.minimum((np.arange(len(base)) - s0 + 1) / HORIZON, 1.0) if shape == "doc" else 1.0
                    add[s0:] = (size / 100 * sim.level * (ramp[s0:] if shape == "doc" else 1.0))
                    st_l = statistics(base + add)
                    for fam, lab, p in RULES:
                        o = onsets(condition(st_l, fam, p))
                        after = o[(o >= s0) & (o < s0 + HORIZON)]
                        # an event already open just before s0 (false alarm) would absorb the leak: count it as missed
                        delays[lab].append(int(after[0] - s0) if len(after) else None)
                for fam, lab, p in RULES:
                    d = [v for v in delays[lab] if v is not None]
                    catch_rows.append({"doi_tuong": t.doi_tuong, "luat": fam, "tham_so": lab, "dang": shape,
                                       "co_%": size, "bat_7_dem_%": round(100 * sum(v < 7 for v in d) / N_LEAK, 1),
                                       "bat_14_dem_%": round(100 * len(d) / N_LEAK, 1),
                                       "do_tre_trung_vi_dem": float(np.median(d)) if d else None})
    pd.DataFrame(fa_rows).to_csv(OUT / "bao_nham.csv", index=False)
    pd.DataFrame(catch_rows).to_csv(OUT / "bat.csv", index=False)
    pd.DataFrame(real_rows).to_csv(OUT / "thuc_te.csv", index=False)


if __name__ == "__main__":
    main()
