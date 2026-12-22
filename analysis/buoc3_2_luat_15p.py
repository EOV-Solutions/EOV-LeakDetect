"""Bước 3.2 — luật 15 phút: bắt vỡ ống / rò lớn trong vài giờ, và cờ "gấp".

Residual per frame r = (value − 2b normal) / σ, σ from the chosen 2.2 band (2b_res): σ = (upper − normal) / z_2.2.
Known-operation frames are NaN (they go to EXPLAINED, not to a leak rule).

Rule families (condition per frame; an event opens when the condition holds and did not hold in the previous
48 h — the contract's grouping window):
  KM     ≥ k of the last m frames have r > z
  MA     mean r of the last m frames > c
  CUSUM  S = max(0, S + r − k) > h, S reset at missing frames

False events: on the real data (every frame with a band, nothing added), per DMA per month.
Bursts: +p% of the DMA's mean flow, lasting 2 h or 6 h, starting every 2 h on each real day with a band; the band of
day D never sees D, so adding to D is fair. Caught = condition true at some frame inside the burst; delay in frames.

Urgent (cờ "gấp"): a flow condition while the DMA's own inlet pressure is below its band (r_p < −z_p, ≥ 2 of the last
4 frames), and NOT common mode (common = Kim Nỗ pressure meters below their bands in the same frame:
supply event; with fewer meters having a band: ≥ 2 and ≥ half of them). BD75 pressure is unfit (bước 2.2), so 34-DMA1 gets no urgent flag from pressure.

Input : reports/buoc2-2/dai_15p_<slug>.csv, chon_z.csv, reports/buoc2-1/doi_tuong.csv
Output: reports/buoc3-2/
  bao_nham.csv   rule × param × DMA: false events per month, days with a band
  bat.csv        rule × param × DMA × duration × size: % caught, median delay (frames)
  thuc_te.csv    rule × param × DMA: event-opening frames on the real data, with the known-event flag
  khan.csv       urgent check: real-data urgent flags, known-event classification, synthetic pressure drops
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from buoc2_1_duong_binh_thuong import OUT as IN  # noqa: E402

BAND_DIR = IN.parent / "buoc2-2"
OUT = IN.parent / "buoc3-2"
GROUP = 192                                   # 48 h in frames
SIZES = [20, 30, 50, 75, 100]
DURATIONS = {"2 giờ": 8, "6 giờ": 24}
STARTS = range(0, 96, 8)
PRESSURE_OF = {"Ô 44": "70101", "DMA 44.2": "70201", "DMA 44.3": "70301", "DMA 44.4": "70401"}
KIM_NO = ("70101", "70201", "70301", "70401")
KNOWN = (pd.Timestamp("2026-12-02 22:00"), pd.Timestamp("2026-12-03 09:00"))
ZP, DROPS = 2.0, [0.5, 1.0, 2.0, 3.0]
CHOSEN = ("KM", (4, 4, 2.5))
RULES = ([("KM", f"k={k},m={m},z={z}", (k, m, z)) for k, m in ((1, 1), (2, 2), (3, 4), (4, 4), (6, 8), (5, 8), (8, 12), (12, 16))
          for z in (1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0)]
         + [("MA", f"m={m},c={c}", (m, c)) for m in (4, 8, 16) for c in (1.0, 1.25, 1.5, 1.75, 2.0, 2.5, 3.0, 3.5)]
         + [("CUSUM", f"k={k},h={h}", (k, h)) for k in (0.5, 1.0, 1.5) for h in (2, 3, 4, 6, 8, 10, 15)])


def short(name: str) -> str:
    return name.removeprefix("DMA ").removeprefix("ĐH ").split(" (")[0].split(" ·")[0]


def residual(d: pd.DataFrame, z: float) -> pd.Series:
    sig = (d["2b_res_upper"] - d["2b_res_normal"]) / z
    r = (d.value - d["2b_res_normal"]) / sig
    return r.where(~d.excluded.astype(bool))


def condition(R: np.ndarray, fam: str, p: tuple) -> np.ndarray:
    """R: (n, T) residual rows (NaN allowed) → (n, T) boolean condition, computed along time."""
    n, T = R.shape
    if fam == "KM":
        k, m, z = p
        hit = np.nan_to_num(R, nan=-np.inf) > z
        cs = np.concatenate([np.zeros((n, 1)), np.cumsum(hit, axis=1)], axis=1)
        cnt = cs[:, 1:] - cs[:, np.maximum(np.arange(T) - m + 1, 0)]
        return cnt >= k
    if fam == "MA":
        m, c = p
        valid = ~np.isnan(R)
        X = np.nan_to_num(R)
        cs = np.concatenate([np.zeros((n, 1)), np.cumsum(X, axis=1)], axis=1)
        cv = np.concatenate([np.zeros((n, 1)), np.cumsum(valid, axis=1)], axis=1)
        lo = np.maximum(np.arange(T) - m + 1, 0)
        s, v = cs[:, 1:] - cs[:, lo], cv[:, 1:] - cv[:, lo]
        with np.errstate(invalid="ignore", divide="ignore"):
            return (v >= m * 0.75) & (s / np.maximum(v, 1) > c)
    k, h = p
    S, out = np.zeros(n), np.zeros((n, T), dtype=bool)
    for t in range(T):
        col = R[:, t]
        S = np.where(np.isnan(col), 0.0, np.maximum(0.0, S + np.nan_to_num(col) - k))
        out[:, t] = S > h
    return out


def onsets(c: np.ndarray) -> np.ndarray:
    idx = np.flatnonzero(c)
    keep, last = [], -10 ** 9
    for i in idx:
        if i - last > GROUP:
            keep.append(i)
        last = i
    return np.array(keep, dtype=int)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    names = pd.read_csv(IN / "doi_tuong.csv")
    zc = pd.read_csv(BAND_DIR / "chon_z.csv")
    zf = float(zc[(zc.dai_luong == "flow") & (zc.lop == "15p") & (zc.cach == "2b_res")].z_chon.iloc[0])
    zp = float(zc[(zc.dai_luong == "pressure") & (zc.lop == "15p") & (zc.cach == "2b_res")].z_chon.iloc[0])

    # pressure residuals of the 4 Kim Nỗ meters (for urgent + common mode); known-event frames kept here on purpose
    pres = {}
    for _, t in names[names.dai_luong == "pressure"].iterrows():
        code = next((c for c in KIM_NO if c in t.doi_tuong), None)
        if code:
            d = pd.read_csv(BAND_DIR / f"dai_15p_{t.slug}.csv", index_col=0, parse_dates=True)
            sig = (d["2b_res_upper"] - d["2b_res_normal"]) / zp
            pres[code] = (d.value - d["2b_res_normal"]) / sig
    P = pd.DataFrame(pres)
    low = (P < -ZP)
    avail = P.notna().sum(axis=1)
    common = (low.sum(axis=1) >= 2) & (low.sum(axis=1) >= np.ceil(avail / 2))   # supply event, not a local burst

    fa_rows, catch_rows, real_rows, urgent_rows = [], [], [], []
    for _, t in names[names.dai_luong == "flow"].iterrows():
        name = short(t.doi_tuong)
        d = pd.read_csv(BAND_DIR / f"dai_15p_{t.slug}.csv", index_col=0, parse_dates=True)
        d = d[d["2b_res_upper"].notna()]
        d = d.asfreq("15min")
        r = residual(d.fillna({"excluded": False}), zf)
        known = (d.index >= KNOWN[0]) & (d.index < KNOWN[1])
        # known-event frames: rules see them (to test what the event looks like), false counts do not
        r_known = (d.value - d["2b_res_normal"]) / ((d["2b_res_upper"] - d["2b_res_normal"]) / zf)
        r_all = r.where(~known, r_known)
        days = int(r.notna().groupby(r.index.normalize()).sum().ge(80).sum())
        mean_flow = float(d.value[r.notna()].mean())
        print(name, "ngày có dải", days)

        own_low = None
        if name in PRESSURE_OF:
            pl = low[PRESSURE_OF[name]].reindex(d.index, fill_value=False)
            own_low = (pl.astype(int).rolling(4, min_periods=1).sum() >= 2) & ~common.reindex(d.index, fill_value=False)

        R_real = r_all.to_numpy()[None, :]
        for fam, lab, p in RULES:
            c = condition(R_real, fam, p)[0]
            c_clean = c & r.notna().to_numpy()
            on = onsets(c_clean)
            fa_rows.append({"doi_tuong": name, "luat": fam, "tham_so": lab, "ngay": days,
                            "su_kien": len(on), "su_kien_moi_thang": round(len(on) / days * 30.4, 2),
                            "khung_co_dieu_kien_moi_ngay": round(c_clean.sum() / days, 2)})
            for i in on:
                real_rows.append({"doi_tuong": name, "luat": fam, "tham_so": lab, "mo_luc": d.index[i]})
            kc = c & known
            if known.any():
                real_rows.append({"doi_tuong": name, "luat": fam, "tham_so": lab, "mo_luc": None,
                                  "su_kien_da_biet_khung_co_dieu_kien": int(kc.sum()),
                                  "su_kien_da_biet_ap_dong_loat": bool((kc & common.reindex(d.index, fill_value=False).to_numpy()).any())})
            if own_low is not None:
                urg = c_clean & own_low.to_numpy()
                urgent_rows.append({"doi_tuong": name, "luat": fam, "tham_so": lab, "phan": "số thật: khung gấp mỗi ngày",
                                    "gia_tri": round(urg.sum() / days, 3)})

        # bursts
        val, nrm = d.value.to_numpy(), d["2b_res_normal"].to_numpy()
        sig = ((d["2b_res_upper"] - d["2b_res_normal"]) / zf).to_numpy()
        ok = r.notna().to_numpy()
        PRE = 16
        for dur, L in DURATIONS.items():
            segs = []
            for D in sorted(set(d.index.normalize())):
                for k in STARTS:
                    s = d.index.get_indexer([D + pd.Timedelta(minutes=15 * k)])[0]
                    if s < PRE or s + L > len(d) or not ok[s:s + L].all():
                        continue
                    segs.append(s)
            if not segs:
                continue
            idx = np.array([np.arange(s - PRE, s + L) for s in segs])
            base_v, base_n, base_s = val[idx], nrm[idx], sig[idx]
            base_r = np.where(ok[idx], (base_v - base_n) / base_s, np.nan)
            for size in SIZES:
                add = np.zeros_like(base_v)
                add[:, PRE:] = size / 100 * mean_flow
                R = np.where(ok[idx], (base_v + add - base_n) / base_s, np.nan)
                for fam, lab, p in RULES:
                    c = condition(R, fam, p)[:, PRE:]
                    c0 = condition(base_r, fam, p)[:, PRE:]
                    hit = c.any(axis=1)
                    first = np.where(hit, c.argmax(axis=1), -1)
                    catch_rows.append({"doi_tuong": name, "luat": fam, "tham_so": lab, "keo_dai": dur, "co_%": size,
                                       "lan_thu": len(segs), "bat_%": round(100 * hit.mean(), 1),
                                       "bat_khi_khong_them_%": round(100 * c0.any(axis=1).mean(), 1),
                                       "do_tre_trung_vi_khung": float(np.median(first[hit])) if hit.any() else None})
                # urgent with a synthetic local pressure drop at the same time (Kim Nỗ DMAs with own pressure)
                if name in PRESSURE_OF and dur == "2 giờ" and size in (50, 100):
                    pr = P[PRESSURE_OF[name]].reindex(d.index).to_numpy()
                    ps = ((pd.read_csv(BAND_DIR / f"dai_15p_{names[names.doi_tuong.str.contains(PRESSURE_OF[name])].slug.iloc[0]}.csv",
                                       index_col=0, parse_dates=True)["2b_res_upper"]
                           - pd.read_csv(BAND_DIR / f"dai_15p_{names[names.doi_tuong.str.contains(PRESSURE_OF[name])].slug.iloc[0]}.csv",
                                         index_col=0, parse_dates=True)["2b_res_normal"]) / zp).reindex(d.index).to_numpy()
                    for drop in DROPS:
                        rp = pr[idx].copy()
                        rp[:, PRE:] -= drop / ps[idx][:, PRE:]
                        lowp = (rp < -ZP).astype(int)
                        cs = np.concatenate([np.zeros((len(segs), 1)), np.cumsum(lowp, axis=1)], axis=1)
                        T = lowp.shape[1]
                        lo4 = (cs[:, 1:] - cs[:, np.maximum(np.arange(T) - 3, 0)]) >= 2
                        cflow = condition(R, *CHOSEN)
                        urgent_rows.append({"doi_tuong": name, "luat": CHOSEN[0], "tham_so": "k=4,m=4,z=2.5",
                                            "phan": f"vỡ ống giả +{size}% 2 giờ, áp giảm {drop} m: % gắn gấp",
                                            "gia_tri": round(100 * (cflow & lo4)[:, PRE:].any(axis=1).mean(), 1)})
    pd.DataFrame(fa_rows).to_csv(OUT / "bao_nham.csv", index=False)
    pd.DataFrame(catch_rows).to_csv(OUT / "bat.csv", index=False)
    pd.DataFrame(real_rows).to_csv(OUT / "thuc_te.csv", index=False)
    pd.DataFrame(urgent_rows).to_csv(OUT / "khan.csv", index=False)


if __name__ == "__main__":
    main()
