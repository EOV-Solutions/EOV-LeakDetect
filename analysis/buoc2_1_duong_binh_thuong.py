"""Bước 2.1 — đường bình thường (Bước 1 của khung slide), học "đi tới": ngày D chỉ học từ trước D.

Input : series_targets.load_targets() (DB readings + map + config/known_events_dev.yaml).
Output (reports/buoc2-1/):
  du_bao_15p_<doi_tuong>.csv  ts, value, excluded, one normal column per method
  du_bao_dem_<doi_tuong>.csv  night D, value (mean of the 4 hourly means 01–05 h), one normal column per method
  doi_tuong.csv               target name, quantity, file slug, first dense day
  danh_gia_15p.csv            per target × method × (cả ngày | đêm): MAE, WAPE, bias, n — on points every method has
  danh_gia_dem.csv            same for the night layer
Excluded frames are neither learned nor scored.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from series_targets import Target, load_targets  # noqa: E402
from leakdetect_ai.settings import REPORTS  # noqa: E402

OUT = REPORTS / "buoc2-1"
WINDOW_DAYS = 28
MIN_DAYS = 7
NIGHT_HOURS = (1, 2, 3, 4)

M15 = {  # order = order tried (best in Huế first)
    "2b": "2b tài liệu: khung k±1, cùng loại ngày, 28 ngày, trung vị",
    "rd": "R&D: cùng khung, 28 ngày, trung vị",
    "2b_cu": "2b + số thưa trước 26/11",
    "giai_doan": "Theo giai đoạn trong ngày (28 ngày)",
    "co_dinh": "Ngưỡng cố định: 1 mức cả ngày (28 ngày)",
}
FOUNDATION = {
    "tfm": "TimesFM 2.5 (không học thêm)",
    "chr": "Chronos-Bolt small (không học thêm)",
    "chr_base": "Chronos-Bolt base (không học thêm)",
    "chr2": "Chronos-2 (không học thêm)",
}
MNIGHT = {
    "2a": "2a tài liệu: trung vị 28 đêm hợp lệ (cả đêm số thưa)",
    "2a_day": "2a, chỉ đêm số dày",
    "2b": "Trung bình đường 2b trong 01–05 h",
    "rd": "Trung bình đường R&D trong 01–05 h",
}


def day_matrix(x: pd.Series) -> pd.DataFrame:
    """days × 96 slots."""
    df = pd.DataFrame({"v": x.values, "d": x.index.normalize(), "s": x.index.hour * 4 + x.index.minute // 15})
    return df.pivot_table(index="d", columns="s", values="v", aggfunc="first").reindex(columns=range(96))


def period_slots(periods: list[dict]) -> dict[str, list[int]]:
    out = {}
    for p in periods:
        hrs = range(p["start"], p["end"]) if p["start"] < p["end"] else [*range(p["start"], 24), *range(0, p["end"])]
        out[p["name"]] = [h * 4 + q for h in hrs for q in range(4)]
    return out


def predict_day(mat: pd.DataFrame, D: pd.Timestamp, method: str, t: Target) -> np.ndarray:
    """96 normals for day D from the WINDOW_DAYS before D (NaN if < MIN_DAYS with data)."""
    win = mat[(mat.index >= D - pd.Timedelta(days=WINDOW_DAYS)) & (mat.index < D)]
    if method != "2b_cu":
        win = win[win.index >= t.dense_from]
    win = win[win.notna().any(axis=1)]
    if len(win) < MIN_DAYS:
        return np.full(96, np.nan)
    a = win.to_numpy()
    if method == "co_dinh":
        return np.full(96, np.nanmedian(a))
    if method == "rd":
        return np.nanmedian(a, axis=0)
    if method == "giai_doan":
        out = np.full(96, np.nan)
        for slots in period_slots(t.periods).values():
            out[slots] = np.nanmedian(a[:, slots])
        return out
    # 2b / 2b_cu: slots k-1, k, k+1 of same-type days (weekend = Sat/Sun); < 3 such days → all days
    weekend = D.dayofweek >= 5
    same = (win.index.dayofweek >= 5) == weekend
    if same.sum() >= 3:
        a = a[same]
    out = np.empty(96)
    for k in range(96):
        out[k] = np.nanmedian(a[:, [(k - 1) % 96, k, (k + 1) % 96]])
    return out


def night_value(x: pd.Series) -> pd.Series:
    """Night D = mean of the hourly means 01,02,03,04 h; every hour needs data (works on sparse days too)."""
    n = x[x.index.hour.isin(NIGHT_HOURS)].dropna()
    hourly = n.groupby(n.index.floor("h")).mean()
    g = hourly.groupby(hourly.index.normalize())
    return g.mean()[g.count() == len(NIGHT_HOURS)]


def metrics(y: pd.Series, f: pd.Series) -> dict:
    e = f - y
    return {"n": len(y), "mae": round(float(e.abs().mean()), 3),
            "wape_%": round(float(100 * e.abs().sum() / y.abs().sum()), 2),
            "lech_%": round(float(100 * e.sum() / y.abs().sum()), 2)}


def run(t: Target) -> tuple[pd.DataFrame, pd.DataFrame]:
    clean = t.x.where(~t.excluded)
    mat = day_matrix(clean)
    days = [D for D in mat.index if D >= t.dense_from]
    f15 = pd.DataFrame({"value": t.x, "excluded": t.excluded})
    for meth in M15:
        pred = pd.Series(np.nan, index=t.x.index)
        for D in days:
            idx = pred.index[(pred.index >= D) & (pred.index < D + pd.Timedelta("1D"))]
            pred.loc[idx] = predict_day(mat, D, meth, t)[idx.hour * 4 + idx.minute // 15]
        f15[meth] = pred

    nv = night_value(clean)
    fn = pd.DataFrame({"value": nv})
    for meth in ("2a", "2a_day"):
        vals = []
        for D in nv.index:
            past = nv[nv.index < D]
            if meth == "2a_day":
                past = past[past.index >= t.dense_from]
            past = past[-WINDOW_DAYS:]
            vals.append(past.median() if len(past) >= MIN_DAYS and D >= t.dense_from else np.nan)
        fn[meth] = vals
    night_frames = f15[f15.index.hour.isin(NIGHT_HOURS)]
    for meth in ("2b", "rd"):
        fn[meth] = night_frames[meth].groupby(night_frames.index.normalize()).mean().reindex(fn.index)
        fn.loc[night_frames[meth].isna().groupby(night_frames.index.normalize()).any().reindex(fn.index, fill_value=True).values, meth] = np.nan

    return f15, fn


def score(name: str, quantity: str, f15: pd.DataFrame, fn: pd.DataFrame) -> tuple[list[dict], list[dict]]:
    """Every method on the same points: frames/nights where all methods present in the file have a normal."""
    m15 = [m for m in {**M15, **FOUNDATION} if m in f15]
    mn = [m for m in {**MNIGHT, **FOUNDATION} if m in fn]
    rows15, rowsn = [], []
    ok = f15[~f15.excluded.astype(bool) & f15.value.notna()].dropna(subset=m15)
    for part, sel in (("cả ngày", ok), ("đêm 01–05", ok[ok.index.hour.isin(NIGHT_HOURS)])):
        for meth in m15:
            rows15.append({"doi_tuong": name, "dai_luong": quantity, "lop": part, "cach": meth,
                           "ten_cach": {**M15, **FOUNDATION}[meth], "so_ngay": sel.index.normalize().nunique(),
                           "tu": sel.index.min().date(), "den": sel.index.max().date(), **metrics(sel.value, sel[meth])})
    okn = fn.dropna(subset=["value", *mn])
    for meth in mn:
        rowsn.append({"doi_tuong": name, "dai_luong": quantity, "cach": meth, "ten_cach": {**MNIGHT, **FOUNDATION}[meth],
                      "tu": okn.index.min().date() if len(okn) else None,
                      "den": okn.index.max().date() if len(okn) else None,
                      **(metrics(okn.value, okn[meth]) if len(okn) else {"n": 0})})
    return rows15, rowsn


def score_files() -> None:
    """Rebuild danh_gia_*.csv from the du_bao_*.csv files (so later methods only add columns)."""
    names = pd.read_csv(OUT / "doi_tuong.csv")
    r15, rn = [], []
    for _, t in names.iterrows():
        f15 = pd.read_csv(OUT / f"du_bao_15p_{t.slug}.csv", index_col=0, parse_dates=True)
        fn = pd.read_csv(OUT / f"du_bao_dem_{t.slug}.csv", index_col=0, parse_dates=True)
        a, b = score(t.doi_tuong, t.dai_luong, f15, fn)
        r15 += a
        rn += b
    d15, dn = pd.DataFrame(r15), pd.DataFrame(rn)
    d15.to_csv(OUT / "danh_gia_15p.csv", index=False)
    dn.to_csv(OUT / "danh_gia_dem.csv", index=False)
    with pd.option_context("display.width", 250, "display.max_rows", 500):
        print(d15.drop(columns=["ten_cach", "dai_luong", "tu", "den"]).to_string(index=False))
        print(dn.drop(columns=["ten_cach", "dai_luong"]).to_string(index=False))


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    names = []
    for t in load_targets():
        f15, fn = run(t)
        f15.to_csv(OUT / f"du_bao_15p_{t.slug}.csv")
        fn.to_csv(OUT / f"du_bao_dem_{t.slug}.csv")
        names.append({"doi_tuong": t.name, "dai_luong": t.quantity, "slug": t.slug,
                      "dense_from": t.dense_from.date()})
    pd.DataFrame(names).to_csv(OUT / "doi_tuong.csv", index=False)
    score_files()


if __name__ == "__main__":
    main()
