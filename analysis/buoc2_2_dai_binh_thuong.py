"""Bước 2.2 — dải bình thường quanh đường bình thường (lưu lượng 6 DMA, áp lực 5 đồng hồ).

Band = normal ± z·σ. σ only from data before day D (walk-forward, as 2.1). z is chosen on calibration days
(D ≤ CALIB_END) per quantity, so that on average ≤ 1 point per day per series is outside (criterion of the
framework doc: flow counts points above upper, pressure both sides), then checked on the later days.

Methods (15-min):
  2b_doc   normal 2b; σ = 1.4826·MAD of the same values 2b uses (k±1, same day type, 28 days), floor 3% of normal
  2b_res   normal 2b; σ per period of the day from leave-one-day-out errors of 2b in the same 28 days, floor 3%
  co_dinh  fixed threshold: median of the 28 days ± z·(1.4826·MAD of all their values)
  chr2_q / tfm_q  reference: model median, σ = (q90 − q10) / 2.563
Night (one value per night): 2a (median of ≤ 28 dense nights, σ = 1.4826·MAD of them, floor 3%), chr2_q, tfm_q.

Input : reports/buoc2-1/doi_tuong.csv, du_bao_15p_*.csv, du_bao_dem_*.csv
Output: reports/buoc2-2/
  su_kien_da_biet.csv   known supply-pressure loss 02–03/12: frames flagged per series × method
  thu_bat_thuong_gia.csv synthetic anomalies on test days: caught or not, per series × method × size × period
  danh_doi_bao_nham_bat_duoc.csv  z swept on test days: points outside/day vs % synthetic caught (fair comparison)
  chon_z.csv            z chosen per quantity × method, with the calibration result
  danh_gia.csv          per series × method × (hiệu chỉnh | kiểm tra) × z (3 and chosen): points/episodes outside per day,
                        coverage of the 90% band, mean width, smallest deviation flagged per period
  dai_15p_<slug>.csv, dai_dem_<slug>.csv  value, excluded, per method normal/lower/upper at chosen z, flags
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from buoc2_1_duong_binh_thuong import MIN_DAYS, NIGHT_HOURS, OUT as IN, WINDOW_DAYS, day_matrix  # noqa: E402

OUT = IN.parent / "buoc2-2"
CALIB_END = pd.Timestamp("2026-12-09")
FLOOR = 0.03
Z_GRID = np.round(np.arange(1.0, 10.01, 0.1), 1)
Z90 = 1.645
Q_SPAN = 2.563          # q90 − q10 of a normal distribution in σ
PERIODS = {"Đêm 01–05": range(1, 5), "Sáng 05–09": range(5, 9), "Ngày 09–17": range(9, 17),
           "Tối 17–22": range(17, 22), "Khuya 22–01": [22, 23, 0]}
SLOT_PERIOD = np.empty(96, dtype=object)
for _name, _hrs in PERIODS.items():
    for _h in _hrs:
        SLOT_PERIOD[_h * 4:_h * 4 + 4] = _name
SCHEDULED = ("34-DMA1", "81087")   # supply-scheduled steps at 06/10/16/22 h (bước 1): exact slot, no k±1 smoothing
MIN_DAYS_EVENT = 5                  # bands for the known-event check only (02–03/12 has 6 clean days before it)
INJ_FLOW_PCT = [10, 20, 30, 50, 75, 100]
INJ_PRESSURE_M = [0.5, 1, 2, 3, 5]
INJ_STARTS = range(0, 96, 12)       # one injection every 3 h of each test day, lasting INJ_FRAMES
INJ_FRAMES = 4
M15 = {"2b_doc": "2b, độ phân tán theo tài liệu", "2b_res": "2b, độ phân tán từ sai số quá khứ",
       "co_dinh": "Ngưỡng cố định", "chr2_q": "Chronos-2 (tham chiếu)", "tfm_q": "TimesFM 2.5 (tham chiếu)"}
MN = {"2a": "2a, độ phân tán 28 đêm", "chr2_q": "Chronos-2 (tham chiếu)", "tfm_q": "TimesFM 2.5 (tham chiếu)"}


def mad_sigma(a: np.ndarray) -> float:
    a = a[~np.isnan(a)]
    return float(1.4826 * np.median(np.abs(a - np.median(a)))) if len(a) else np.nan


def sigma_day(win: np.ndarray, normal: np.ndarray, method: str, exact: bool = False) -> np.ndarray:
    """96 σ for one day from the window matrix (days × 96) the normal was learned from."""
    cols = [[k] for k in range(96)] if exact else [[(k - 1) % 96, k, (k + 1) % 96] for k in range(96)]
    if method == "2b_doc":
        sig = np.array([mad_sigma(win[:, c].ravel()) for c in cols])
    elif method == "2b_res":
        res = np.full_like(win, np.nan)
        for i in range(len(win)):
            others = np.delete(win, i, axis=0)
            res[i] = win[i] - np.array([np.nanmedian(others[:, c]) for c in cols])
        sig = np.empty(96)
        for p in PERIODS:
            m = SLOT_PERIOD == p
            sig[m] = mad_sigma(res[:, m].ravel())
    else:  # co_dinh
        sig = np.full(96, mad_sigma(win.ravel()))
    return np.maximum(sig, FLOOR * np.abs(normal))


def bands_15(f: pd.DataFrame, dense_from: pd.Timestamp, scheduled: bool, min_days: int = MIN_DAYS) -> pd.DataFrame:
    """normal and σ per method for every frame with ≥ min_days clean days before its day.
    2b_* use the 2b normal, or for scheduled supply the exact-slot (R&D) normal over all days."""
    mat = day_matrix(f.value.where(~f.excluded))
    base = "rd" if scheduled else "2b"
    out = pd.DataFrame(index=f.index)
    for m in ("2b_doc", "2b_res", "co_dinh"):
        out[f"{m}_n"], out[f"{m}_s"] = np.nan, np.nan
    for D in mat.index[mat.index >= dense_from]:
        idx = f.index[(f.index >= D) & (f.index < D + pd.Timedelta("1D"))]
        win = mat[(mat.index >= max(D - pd.Timedelta(days=WINDOW_DAYS), dense_from)) & (mat.index < D)]
        win = win[win.notna().any(axis=1)]
        if len(win) < min_days:
            continue
        a = win.to_numpy()
        same = (win.index.dayofweek >= 5) == (D.dayofweek >= 5)
        w2b = a if scheduled or same.sum() < 3 else win[same].to_numpy()
        s = idx.hour * 4 + idx.minute // 15
        cols = [[k] for k in range(96)] if scheduled else [[(k - 1) % 96, k, (k + 1) % 96] for k in range(96)]
        n2b = np.array([np.nanmedian(w2b[:, c]) for c in cols])      # = the 2.1 column when ≥ MIN_DAYS
        if f.loc[idx, base].notna().all():
            assert np.allclose(n2b[s], f.loc[idx, base].to_numpy(), equal_nan=True), (D, base)
        for m, w, normal in (("2b_doc", w2b, n2b), ("2b_res", w2b, n2b),
                             ("co_dinh", a, np.full(96, np.nanmedian(a)))):
            out.loc[idx, f"{m}_n"] = normal[s]
            out.loc[idx, f"{m}_s"] = sigma_day(w, normal, m, scheduled)[s]
    for m, k in (("chr2_q", "chr2"), ("tfm_q", "tfm")):
        if k in f:
            out[f"{m}_n"] = f[k]
            out[f"{m}_s"] = np.maximum((f[f"{k}_q90"] - f[f"{k}_q10"]) / Q_SPAN, FLOOR * f[k].abs())
    return out


def bands_night(n: pd.DataFrame, dense_from: pd.Timestamp) -> pd.DataFrame:
    out = pd.DataFrame(index=n.index)
    v = n.value.dropna()
    v = v[v.index >= dense_from]
    nn, ss = pd.Series(np.nan, index=n.index), pd.Series(np.nan, index=n.index)
    for D in v.index:
        past = v[v.index < D][-WINDOW_DAYS:]
        if len(past) >= MIN_DAYS:
            nn[D] = past.median()
            ss[D] = max(mad_sigma(past.to_numpy()), FLOOR * abs(nn[D]))
    out["2a_n"], out["2a_s"] = nn, ss
    for m, k in (("chr2_q", "chr2"), ("tfm_q", "tfm")):
        if k in n:
            out[f"{m}_n"] = n[k]
            out[f"{m}_s"] = np.maximum((n[f"{k}_q90"] - n[f"{k}_q10"]) / Q_SPAN, FLOOR * n[k].abs())
    return out


def outside(value: pd.Series, n: pd.Series, s: pd.Series, z: float, quantity: str) -> pd.Series:
    up = value > n + z * s
    return up if quantity == "flow" else up | (value < n - z * s)


def episodes(flag: pd.Series) -> int:
    f = flag.astype(int)
    return int(((f == 1) & (f.shift(fill_value=0) == 0)).sum())


def known_event_check(series: list, zbest: dict) -> None:
    """Known supply-pressure loss 02/12 22:00 → 03/12 09:00 (excluded from learning and scoring): flagged?
    Bands with ≥ MIN_DAYS_EVENT clean days, since only 6 clean days precede it."""
    start, end = pd.Timestamp("2026-12-02 22:00"), pd.Timestamp("2026-12-03 09:00")
    rows = []
    for s in series:
        t, q, f, b = s["t"], s["t"].dai_luong, s["f"], s["bev"]
        sel = (f.index >= start) & (f.index < end) & f.value.notna()
        if not sel.any():
            continue
        for m in ("2b_doc", "2b_res", "co_dinh"):
            if b[f"{m}_s"][sel].isna().all():
                continue
            o = outside(f.value[sel], b[f"{m}_n"][sel], b[f"{m}_s"][sel], zbest[(q, "15p", m)], q)
            rows.append({"doi_tuong": t.doi_tuong, "dai_luong": q, "cach": m, "khung": int(sel.sum()),
                         "khung_ngoai_dai": int(o.sum()), "bat_duoc": bool(o.any()),
                         "lech_lon_nhat": round(float((f.value[sel] - b[f"{m}_n"][sel]).abs().max()), 2)})
    pd.DataFrame(rows).to_csv(OUT / "su_kien_da_biet.csv", index=False)


def injection_test(series: list, zbest: dict) -> None:
    """Synthetic anomalies on test days only (band of day D never sees day D, so adding to D is fair).
    Flow: +Δ for INJ_FRAMES frames, Δ = % of the series' mean flow; pressure: −Δ m. Caught = any frame outside.
    'Không thêm' = same windows untouched → the chance of flagging regardless of size."""
    rows = []
    for s in series:
        t, q, f, b, ok = s["t"], s["t"].dai_luong, s["f"], s["b15"], s["ok"]
        test = ok & (f.index > CALIB_END + pd.Timedelta("23:45:00"))
        mean_flow = float(f.value[ok].mean())
        sizes = [("Không thêm", 0.0)] + ([(f"+{p}%", p / 100 * mean_flow) for p in INJ_FLOW_PCT] if q == "flow"
                                         else [(f"−{d} m", -d) for d in INJ_PRESSURE_M])
        for D in sorted(set(f.index[test].normalize())):
            for k in INJ_STARTS:
                w = pd.date_range(D + pd.Timedelta(minutes=15 * k), periods=INJ_FRAMES, freq="15min")
                if not test.reindex(w, fill_value=False).all():
                    continue
                gio = SLOT_PERIOD[k]
                for m in M15:
                    nrm, sg = b.loc[w, f"{m}_n"], b.loc[w, f"{m}_s"]
                    for lab, d in sizes:
                        caught = outside(f.value[w] + d, nrm, sg, zbest[(q, "15p", m)], q).any()
                        rows.append({"doi_tuong": t.doi_tuong, "dai_luong": q, "cach": m, "co": lab,
                                     "co_m": round(d, 2), "khung_gio": gio, "bat": bool(caught)})
        # night layer: + % of mean night flow on each test night
        if q == "flow":
            n, bn, okn = s["n"], s["bn"], s["okn"]
            tn = okn & (n.index > CALIB_END)
            mean_night = float(n.value[okn].mean())
            for D in n.index[tn]:
                for m in MN:
                    for lab, p in [("Không thêm", 0)] + [(f"+{p}%", p) for p in (5, 10, 20, 30, 50)]:
                        d = p / 100 * mean_night
                        caught = bool(n.value[D] + d > bn.loc[D, f"{m}_n"] + zbest[(q, "dem", m)] * bn.loc[D, f"{m}_s"])
                        rows.append({"doi_tuong": t.doi_tuong, "dai_luong": "flow_dem", "cach": m, "co": lab,
                                     "co_m": round(d, 2), "khung_gio": "Đêm (1 số/đêm)", "bat": caught})
    pd.DataFrame(rows).to_csv(OUT / "thu_bat_thuong_gia.csv", index=False)


def tradeoff(series: list) -> None:
    """Fair comparison: sweep z, on test days only; false side = points outside per day on untouched data,
    catch side = share of synthetic anomalies caught. Methods are compared at the same false rate.
    Rows per series and pooled ('Tất cả')."""
    rows = []
    for q, sizes in (("flow", [0.2, 0.3, 0.5]), ("pressure", [1.0, 2.0])):
        labels = [f"+{int(d * 100)}%" if q == "flow" else f"−{d:g} m" for d in sizes]
        for m in M15:
            pooled = {}
            for s in [s for s in series if s["t"].dai_luong == q]:
                f, b, ok = s["f"], s["b15"], s["ok"]
                test = ok & (f.index > CALIB_END + pd.Timedelta("23:45:00"))
                if not test.any():
                    continue
                nrm, sg, v = b[f"{m}_n"], b[f"{m}_s"], f.value
                days = f.index[test].normalize().nunique()
                mean_flow = float(v[ok].mean())
                wins = [w for D in sorted(set(f.index[test].normalize())) for k in INJ_STARTS
                        for w in [pd.date_range(D + pd.Timedelta(minutes=15 * k), periods=INJ_FRAMES, freq="15min")]
                        if test.reindex(w, fill_value=False).all()]
                # (frames × window) arrays for vectorised sweep
                V = np.array([v[w].to_numpy() for w in wins]); N = np.array([nrm[w].to_numpy() for w in wins])
                G = np.array([sg[w].to_numpy() for w in wins])
                for z in Z_GRID:
                    fp = int(outside(v[test], nrm[test], sg[test], z, q).sum())
                    row = {"dai_luong": q, "doi_tuong": s["t"].doi_tuong, "cach": m, "z": z,
                           "diem_ngoai_moi_ngay": round(fp / days, 2)}
                    acc = pooled.setdefault(z, {"fp": 0, "days": 0, **{lb: [] for lb in labels}})
                    acc["fp"] += fp
                    acc["days"] += days
                    for d, lb in zip(sizes, labels):
                        delta = d * mean_flow if q == "flow" else -d
                        hit = ((V + delta > N + z * G) | ((q == "pressure") & (V + delta < N - z * G))).any(axis=1)
                        row[f"bat_{lb}"] = round(100 * hit.mean(), 1)
                        acc[lb].extend(hit.tolist())
                    rows.append(row)
            for z, acc in pooled.items():
                rows.append({"dai_luong": q, "doi_tuong": "Tất cả", "cach": m, "z": z,
                             "diem_ngoai_moi_ngay": round(acc["fp"] / acc["days"], 2),
                             **{f"bat_{lb}": round(100 * np.mean(acc[lb]), 1) for lb in labels}})
    pd.DataFrame(rows).to_csv(OUT / "danh_doi_bao_nham_bat_duoc.csv", index=False)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    names = pd.read_csv(IN / "doi_tuong.csv")
    series = []
    for _, t in names.iterrows():
        f = pd.read_csv(IN / f"du_bao_15p_{t.slug}.csv", index_col=0, parse_dates=True)
        f["excluded"] = f.excluded.astype(bool)
        n = pd.read_csv(IN / f"du_bao_dem_{t.slug}.csv", index_col=0, parse_dates=True)
        df = pd.Timestamp(t.dense_from)
        sched = any(k in t.doi_tuong for k in SCHEDULED)
        b15, bn = bands_15(f, df, sched), bands_night(n, df)
        bev = bands_15(f, df, sched, MIN_DAYS_EVENT)
        # common scoring points: clean frames where every 15-min method has a band
        ok = (~f.excluded) & f.value.notna() & b15.filter(like="_s").notna().all(axis=1)
        okn = n.value.notna() & bn.filter(like="_s").notna().all(axis=1)
        series.append(dict(t=t, f=f, n=n, b15=b15, bn=bn, bev=bev, ok=ok, okn=okn))
        print(t.doi_tuong, "khung chấm", int(ok.sum()), "đêm chấm", int(okn.sum()))

    # choose z per quantity × method on calibration days
    zrows = []
    zbest = {}
    for q in ("flow", "pressure"):
        S = [s for s in series if s["t"].dai_luong == q]
        for layer, methods in (("15p", M15), ("dem", MN)):
            for m in methods:
                best = None
                for z in Z_GRID:
                    cnt, days = 0, 0
                    for s in S:
                        val, b, ok = (s["f"].value, s["b15"], s["ok"]) if layer == "15p" else (s["n"].value, s["bn"], s["okn"])
                        sel = ok & (val.index <= CALIB_END + pd.Timedelta("23:45:00"))
                        if not sel.any():
                            continue
                        o = outside(val[sel], b[f"{m}_n"][sel], b[f"{m}_s"][sel], z, q)
                        cnt += int(o.sum())
                        days += val[sel].index.normalize().nunique()
                    rate = cnt / days if days else np.nan
                    # night: ~5 calibration nights cannot pick z → the framework doc's z = 3, rate only reported
                    if (layer == "15p" and rate <= 1.0) or (layer == "dem" and z == 3.0):
                        best = (z, rate)
                        break
                zbest[(q, layer, m)] = best[0] if best else np.nan
                zrows.append({"dai_luong": q, "lop": layer, "cach": m, "z_chon": best[0] if best else None,
                              "muc_tieu": "≤ 1 điểm/ngày/chuỗi" if layer == "15p" else "z = 3 theo tài liệu (quá ít đêm để chọn)",
                              "ngoai_moi_ngay_khi_hieu_chinh": round(best[1], 3) if best else None})
    pd.DataFrame(zrows).to_csv(OUT / "chon_z.csv", index=False)

    rows = []
    for s in series:
        t, q = s["t"], s["t"].dai_luong
        for layer, methods, val, b, ok in (("15p", M15, s["f"].value, s["b15"], s["ok"]),
                                           ("dem", MN, s["n"].value, s["bn"], s["okn"])):
            for part, sel in (("hiệu chỉnh ≤09/12", ok & (val.index <= CALIB_END + pd.Timedelta("23:45:00"))),
                              ("kiểm tra 10–16/12", ok & (val.index > CALIB_END + pd.Timedelta("23:45:00")))):
                if not sel.any():
                    continue
                v = val[sel]
                nd = v.index.normalize().nunique()
                for m in methods:
                    nrm, sg = b[f"{m}_n"][sel], b[f"{m}_s"][sel]
                    for zlab, z in (("z=3", 3.0), ("z chọn", zbest[(q, layer, m)])):
                        if np.isnan(z):
                            continue
                        o = outside(v, nrm, sg, z, q)
                        row = {"doi_tuong": t.doi_tuong, "dai_luong": q, "lop": layer, "phan": part, "cach": m,
                               "ten_cach": methods[m], "z": z, "zlab": zlab, "so_ngay": nd, "n": len(v),
                               "diem_ngoai_moi_ngay": round(o.sum() / nd, 2),
                               "phu_90_%": round(100 * float(((v - nrm).abs() <= Z90 * sg).mean()), 1),
                               "do_rong_tb": round(float((2 * z * sg).mean()), 3),
                               "do_rong_%": round(float(100 * (2 * z * sg).mean() / nrm.abs().mean()), 1)}
                        if layer == "15p":
                            row["dot_ngoai_moi_ngay"] = round(episodes(o) / nd, 2)
                            for p in PERIODS:
                                pm = np.array([SLOT_PERIOD[h * 4] for h in v.index.hour]) == p
                                row[f"lech_nho_nhat_{p}"] = round(float((z * sg[pm]).mean()), 2) if pm.any() else None
                        rows.append(row)
    ev = pd.DataFrame(rows)
    ev.to_csv(OUT / "danh_gia.csv", index=False)

    known_event_check(series, zbest)
    injection_test(series, zbest)
    tradeoff(series)

    for s in series:
        t, q = s["t"], s["t"].dai_luong
        for layer, methods, frame, b in (("15p", M15, s["f"], s["b15"]), ("dem", MN, s["n"], s["bn"])):
            o = frame[["value"] + (["excluded"] if layer == "15p" else [])].copy()
            for m in methods:
                z = zbest[(q, layer, m)]
                o[f"{m}_normal"] = b[f"{m}_n"]
                o[f"{m}_lower"] = b[f"{m}_n"] - z * b[f"{m}_s"]
                o[f"{m}_upper"] = b[f"{m}_n"] + z * b[f"{m}_s"]
                o[f"{m}_ngoai"] = outside(frame.value, b[f"{m}_n"], b[f"{m}_s"], z, q) & b[f"{m}_s"].notna()
            o.to_csv(OUT / f"dai_{layer}_{t.slug}.csv")
    with pd.option_context("display.width", 250, "display.max_rows", 400):
        print(pd.DataFrame(zrows).to_string(index=False))


if __name__ == "__main__":
    main()
