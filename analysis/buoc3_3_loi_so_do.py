"""Bước 3.3 — lỗi số đo (DATA_ERROR): bắt được không, và có ngăn được nghi rò nhầm không.

Detectors, per meter, on the 15-min frames (only past data + the frame itself, except SPIKE which needs the next
frame — the product re-examines late frames anyway):
  STUCK   the same value for ≥ L frames; L per meter and quantity = max(4, longest run in its past 28 days + 2),
          active once the meter has ≥ 3 days of history
          (Đoài pressure has 1 decimal and repeats often; a fixed L would flag it all the time)
  SPIKE   one frame far from its neighbours: |x_t − median(x_{t−2}, x_{t−1}, x_{t+1})| > c · σ_diff and > 30 % of
          that median, and > 30 % away from the slot median of the past 7 days (scheduled steps are not spikes); σ_diff = 1.4826·MAD of the frame-to-frame changes in the past 7 days
  ZERO    flow ≤ 2 % of the same slot's median of the past 7 days, for ≥ 2 frames, where that median ≥ 0.5 m³/h
  GAP     ≥ 4 missing frames (1 h)
  P_ALONE pressure < 50 % of its slot median at ONE meter while the other Kim Nỗ meters are normal (sensor, not supply)

Evaluation
  Real data: flags per detector and meter, 26/11–16/12 (nothing injected) → false flags.
  Faults injected into real meter data on the days that have a DMA band (bước 2.2), 6 starts a day:
    flow: stuck 2 h / 6 h (holds the last value), spike ×3 / ×0.3, zero 2 h / 6 h, gap 2 h;
    pressure: stuck 6 h, zero 1 h.
    → % caught, delay (frames).
  Consequence: the faulty meter changes its DMA series (DMA += sign · change; DMA 44.1 = 70101 − 70201 − 70301 − 70401).
    The 15-min leak rule of bước 3.2 (4/4 frames > 2.5 σ) is run on that DMA series
      a) with no filter,
      b) masking frames from the moment a detector flags them (what a live run knows),
      c) masking the whole flagged run (after the product re-examines the last 3 days).
    → % of faults that open a false leak.

Input : reports/hieu-du-lieu/frames_<meter>.csv, reports/buoc2-2/dai_15p_<DMA>.csv, chon_z.csv
Output: reports/buoc3-3/  co_that.csv, bat_loi.csv, nghi_ro_nham.csv
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from buoc2_1_duong_binh_thuong import OUT as IN  # noqa: E402

REPORTS = IN.parent
OUT = REPORTS / "buoc3-3"
RNG = np.random.default_rng(3)
METERS = {"70101": "ĐH_70101___Tổng_cấp_Kim_Nỗ", "70201": "ĐH_70201___Thôn_Thọ_Đa___Bắc", "70301": "ĐH_70301___Thôn_Đông",
          "70401": "ĐH_70401___Thôn_Đoài", "81087": "ĐH_81087___BD75___Ngõ_75_Yên_Phụ"}
DMA_OF = {"70101": [("Ô 44", 1), ("DMA 44.1", 1)], "70201": [("DMA 44.2", 1), ("DMA 44.1", -1)],
          "70301": [("DMA 44.3", 1), ("DMA 44.1", -1)], "70401": [("DMA 44.4", 1), ("DMA 44.1", -1)], "81087": [("34-DMA1", 1)]}
DMA_SLUG = {"Ô 44": "DMA_Ô_44__1_đồng_hồ_vào_", "DMA 44.1": "DMA_DMA_44_1__vào___ra_", "DMA 44.2": "DMA_DMA_44_2__1_đồng_hồ_vào_",
            "DMA 44.3": "DMA_DMA_44_3__1_đồng_hồ_vào_", "DMA 44.4": "DMA_DMA_44_4__1_đồng_hồ_vào_", "34-DMA1": "DMA_34_DMA1__1_đồng_hồ_vào_"}
KIM_NO = ("70101", "70201", "70301", "70401")
START = pd.Timestamp("2026-11-26")
START_OF = {"70301": pd.Timestamp("2026-12-02"), "70401": pd.Timestamp("2026-12-02")}   # regime change 01/12 09:00
SPIKE_C, ZERO_FRAC, ZERO_MIN = 8.0, 0.02, 0.5
FAULTS = {"flow": [("Đứng số 2 giờ", "stuck", 8), ("Đứng số 6 giờ", "stuck", 24), ("Gai ×3", "spike", 3.0),
                   ("Gai ×0,3", "spike", 0.3), ("Về 0 trong 2 giờ", "zero", 8), ("Về 0 trong 6 giờ", "zero", 24),
                   ("Mất số 2 giờ", "gap", 8)],
          "pressure": [("Đứng số 6 giờ", "stuck", 24), ("Về 0 trong 1 giờ", "zero", 4)]}
DETECTOR_OF = {"stuck": "STUCK", "spike": "SPIKE", "zero": "ZERO", "gap": "GAP"}


def run_length(x: np.ndarray) -> np.ndarray:
    """Length of the current run of identical values ending at each frame (NaN breaks runs)."""
    out = np.zeros(len(x), dtype=int)
    for i in range(len(x)):
        if np.isnan(x[i]):
            continue
        out[i] = out[i - 1] + 1 if i and x[i] == x[i - 1] else 1
    return out


def stuck_limit(x: np.ndarray, i: int) -> int:
    """Needs ≥ 3 days of the meter's own history (a coarse sensor repeats values; its normal run length must be learned)."""
    past = x[max(0, i - 28 * 96):i]
    if np.isfinite(past).sum() < 3 * 96:
        return 10 ** 6
    return max(4, int(run_length(past).max(initial=0)) + 2)


def detect(x: np.ndarray, q: str, limits: np.ndarray, slot_med: np.ndarray, sig_diff: np.ndarray) -> dict:
    """Boolean flag arrays per detector (frame-level), live view: a frame is flagged when its condition is known."""
    n = len(x)
    rl = run_length(x)
    stuck = rl >= limits
    prev2 = np.concatenate([[np.nan, np.nan], x[:-2]])
    prev1 = np.concatenate([[np.nan], x[:-1]])
    nxt = np.concatenate([x[1:], [np.nan]])
    with np.errstate(invalid="ignore"):
        ref = np.nanmedian(np.vstack([prev2, prev1, nxt]), axis=0)
        dev = np.abs(x - ref)
        # scheduled supply steps change sharply at fixed times every day: a spike must also be unusual for its slot
        spike = (dev > SPIKE_C * sig_diff) & (dev > 0.3 * np.abs(ref)) & (np.abs(x - slot_med) > 0.3 * np.abs(slot_med))
        low = (x <= ZERO_FRAC * slot_med) & (slot_med >= (ZERO_MIN if q == "flow" else 5.0))
    zero = low & np.concatenate([[False], low[:-1]])
    miss = np.isnan(x)
    gap = np.zeros(n, dtype=bool)
    cnt = 0
    for i in range(n):
        cnt = cnt + 1 if miss[i] else 0
        gap[i] = cnt >= 4
    return {"STUCK": stuck, "SPIKE": spike, "ZERO": zero, "GAP": gap}


def whole_run(flag: np.ndarray, x: np.ndarray, det: str) -> np.ndarray:
    """After re-examination: extend a flagged stretch back to the start of its run (stuck values, zeros, missing)."""
    out = flag.copy()
    for i in np.flatnonzero(flag):
        j = i
        while j > 0 and not out[j - 1] and (
                (det == "STUCK" and x[j - 1] == x[i]) or (det == "ZERO" and x[j - 1] <= x[i] + 1e-9)
                or (det == "GAP" and np.isnan(x[j - 1]))):
            out[j - 1] = True
            j -= 1
    return out


def context(x: pd.Series) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Per-frame stuck limit, slot median of the past 7 days, σ of frame changes over the past 7 days."""
    v = x.to_numpy()
    days = x.index.normalize()
    slot = x.index.hour * 4 + x.index.minute // 15
    mat = pd.DataFrame({"d": days, "s": slot, "v": v}).pivot_table(index="d", columns="s", values="v", aggfunc="first")
    med = mat.shift(1).rolling(7, min_periods=3).median()
    slot_med = med.stack().reindex(pd.MultiIndex.from_arrays([days, slot])).to_numpy()
    dd = x.diff()
    sig = (dd.groupby(days).apply(lambda s: list(s.dropna())))
    sig_day = {}
    keys = list(sig.index)
    for k, D in enumerate(keys):
        past = [v for d in keys[max(0, k - 7):k] for v in sig[d]]
        sig_day[D] = 1.4826 * np.median(np.abs(np.array(past) - np.median(past))) if len(past) > 50 else np.nan
    sig_diff = np.array([sig_day.get(D, np.nan) for D in days])
    limit_day = {D: stuck_limit(v, int(np.searchsorted(x.index, D))) for D in sorted(set(days))}
    limits = np.array([limit_day[D] for D in days])
    return limits, slot_med, sig_diff


def leak_condition(r: np.ndarray) -> np.ndarray:
    hit = np.nan_to_num(r, nan=-np.inf) > 2.5
    out = np.zeros(len(r), dtype=bool)
    for i in range(3, len(r)):
        out[i] = hit[i - 3:i + 1].all()
    return out


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    zc = pd.read_csv(REPORTS / "buoc2-2" / "chon_z.csv")
    zf = float(zc[(zc.dai_luong == "flow") & (zc.lop == "15p") & (zc.cach == "2b_res")].z_chon.iloc[0])
    dma = {}
    for name, slug in DMA_SLUG.items():
        d = pd.read_csv(REPORTS / "buoc2-2" / f"dai_15p_{slug}.csv", index_col=0, parse_dates=True).asfreq("15min")
        dma[name] = (d.value, d["2b_res_normal"], (d["2b_res_upper"] - d["2b_res_normal"]) / zf, d.excluded.fillna(False).astype(bool))

    frames = {m: pd.read_csv(REPORTS / "hieu-du-lieu" / f"frames_{f}.csv", index_col=0, parse_dates=True)[START_OF.get(m, START):].asfreq("15min")
              for m, f in METERS.items()}
    real_rows, catch_rows, leak_rows = [], [], []
    for m, fr in frames.items():
        for q in ("flow", "pressure"):
            x = fr[q]
            limits, slot_med, sig_diff = context(x)
            flags = detect(x.to_numpy(), q, limits, slot_med, sig_diff)
            for det, f in flags.items():
                real_rows.append({"dong_ho": m, "dai_luong": q, "bo_bat": det, "khung_bi_gan": int(f.sum()),
                                  "lan": int((f & ~np.concatenate([[False], f[:-1]])).sum()),
                                  "ngay": int(x.notna().groupby(x.index.normalize()).sum().ge(48).sum()),
                                  "gan_luc": "; ".join(x.index[f & ~np.concatenate([[False], f[:-1]])].strftime("%d/%m %H:%M")[:8])})
            # injected faults on days where the meter's DMAs have a band
            dmas = DMA_OF[m] if q == "flow" else []
            band_days = sorted(set(dma[DMA_OF[m][0][0]][1].reindex(x.index).dropna().index.normalize()))
            for label, kind, par in FAULTS[q]:
                res = {"bat": [], "tre": [], "leak_none": [], "leak_live": [], "leak_final": []}
                L = par if kind in ("stuck", "zero", "gap") else 1
                for D in band_days:
                    for k in RNG.choice(np.arange(8, 96 - 8), 6, replace=False):
                        s = x.index.get_indexer([D + pd.Timedelta(minutes=15 * int(k))])[0]
                        if s < 4 or s + L + 4 > len(x) or x.iloc[s - 1:s + L].isna().any():
                            continue
                        y = x.to_numpy().copy()
                        if kind == "stuck":
                            y[s:s + L] = y[s - 1]
                        elif kind == "spike":
                            y[s] = y[s] * par
                        elif kind == "zero":
                            y[s:s + L] = 0.0
                        else:
                            y[s:s + L] = np.nan
                        if kind == "stuck" and np.allclose(y[s:s + L], x.to_numpy()[s:s + L]):
                            continue
                        fl = detect(y, q, limits, slot_med, sig_diff)
                        det = DETECTOR_OF[kind]
                        win = slice(s, s + L + 2)
                        hit = fl[det][win]
                        res["bat"].append(bool(hit.any()))
                        res["tre"].append(int(np.argmax(hit)) if hit.any() else None)
                        if not dmas:
                            continue
                        any_live = np.zeros(len(y), dtype=bool)
                        any_final = np.zeros(len(y), dtype=bool)
                        for dname, f_ in fl.items():
                            any_live |= f_
                            any_final |= whole_run(f_, y, dname)
                        for dname, sign in dmas:
                            v, nrm, sg, ex = (a.reindex(x.index) for a in dma[dname])
                            ex = ex.fillna(False).astype(bool)
                            if nrm.iloc[s:s + L].isna().any():
                                continue
                            change = np.nan_to_num(y - x.to_numpy())
                            if kind == "gap":
                                v2 = v.to_numpy().copy()
                                v2[s:s + L] = np.nan          # the DMA net cannot be computed without the meter
                            else:
                                v2 = v.to_numpy() + sign * change
                            r = (v2 - nrm.to_numpy()) / sg.to_numpy()
                            r[ex.to_numpy()] = np.nan
                            w = slice(s, s + L + 4)
                            for key, mask in (("leak_none", None), ("leak_live", any_live), ("leak_final", any_final)):
                                rr = r.copy()
                                if mask is not None:
                                    rr[mask] = np.nan
                                res[key].append((dname, bool(leak_condition(rr)[w].any())))
                tre = [t for t in res["tre"] if t is not None]
                catch_rows.append({"dong_ho": m, "dai_luong": q, "loi": label, "lan_thu": len(res["bat"]),
                                   "bat_%": round(100 * np.mean(res["bat"]), 1) if res["bat"] else None,
                                   "tre_trung_vi_khung": float(np.median(tre)) if tre else None})
                for dname in {d for d, _ in dmas}:
                    row = {"dong_ho": m, "loi": label, "dma": dname}
                    for key, lab in (("leak_none", "nghi_ro_nham_khong_loc_%"), ("leak_live", "nghi_ro_nham_loc_ngay_%"),
                                     ("leak_final", "nghi_ro_nham_sau_xet_lai_%")):
                        vals = [b for d, b in res[key] if d == dname]
                        row[lab] = round(100 * np.mean(vals), 1) if vals else None
                        row["lan_thu"] = len(vals)
                    leak_rows.append(row)
        print(m, "xong")

    # P_ALONE on real data: pressure < 50 % of slot median at one Kim Nỗ meter while the others are fine
    P = pd.DataFrame({m: frames[m].pressure for m in KIM_NO})
    med = P.groupby([P.index.hour, P.index.minute]).transform("median")
    lowp = P < 0.5 * med
    alone = lowp & (lowp.sum(axis=1) == 1).to_numpy()[:, None]
    for m in KIM_NO:
        real_rows.append({"dong_ho": m, "dai_luong": "pressure", "bo_bat": "P_ALONE", "khung_bi_gan": int(alone[m].sum()),
                          "lan": int((alone[m] & ~alone[m].shift(fill_value=False)).sum()),
                          "gan_luc": "; ".join(P.index[alone[m] & ~alone[m].shift(fill_value=False)].strftime("%d/%m %H:%M")[:8])})
    real_rows.append({"dong_ho": "Kim Nỗ", "dai_luong": "pressure", "bo_bat": "Áp thấp đồng loạt (sự cố nguồn)",
                      "khung_bi_gan": int((lowp.sum(axis=1) >= 2).sum()),
                      "gan_luc": "; ".join(P.index[(lowp.sum(axis=1) >= 2) & ~(lowp.sum(axis=1) >= 2).shift(fill_value=False)].strftime("%d/%m %H:%M")[:8])})
    pd.DataFrame(real_rows).to_csv(OUT / "co_that.csv", index=False)
    pd.DataFrame(catch_rows).to_csv(OUT / "bat_loi.csv", index=False)
    pd.DataFrame(leak_rows).to_csv(OUT / "nghi_ro_nham.csv", index=False)


if __name__ == "__main__":
    main()
