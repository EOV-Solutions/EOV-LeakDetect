"""Bước 2.1 — mô hình nền tảng (TimesFM 2.5, Chronos-Bolt small/base, Chronos-2), dùng nguyên, không học thêm.

Usage: python buoc2_1_foundation.py [model keys...]   (default: all). TimesFM 3.0 is left out: non-commercial licence.

Same information as 2b: for day D the context is the clean series of the WINDOW_DAYS before D, from the first
dense day, excluded frames removed (gaps interpolated, models need a gap-free input); ≥ MIN_DAYS days of data.
Night layer: context = every valid night before D (same nights 2a sees), forecast 1 step.

Input : reports/buoc2-1/doi_tuong.csv, du_bao_15p_*.csv, du_bao_dem_*.csv (from buoc2_1_duong_binh_thuong.py)
Output: adds columns tfm, chr (median) and tfm_q10/q90, chr_q10/q90 to those files, then rescores.
"""
from __future__ import annotations

import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from buoc2_1_duong_binh_thuong import MIN_DAYS, OUT, WINDOW_DAYS, score_files  # noqa: E402

TIMESFM_DIR = "/mnt/new-volume/DATA/WaterLeakage/models/timesfm-2.5-200m-pytorch"
CHRONOS = {"chr": "amazon/chronos-bolt-small", "chr_base": "amazon/chronos-bolt-base", "chr2": "amazon/chronos-2"}
NS = 96


def gap_free(v: np.ndarray) -> np.ndarray:
    return pd.Series(v).interpolate(limit_direction="both").to_numpy(np.float32)


def timesfm_forecast(ctxs: list[np.ndarray], h: int) -> np.ndarray:
    """(n, h, 3): q10, q50, q90."""
    import timesfm
    m = timesfm.TimesFM_2p5_200M_torch(torch_compile=False)
    m.load_checkpoint(path=TIMESFM_DIR)
    m.compile(forecast_config=timesfm.ForecastConfig(max_context=max(len(c) for c in ctxs), max_horizon=max(h, 16),
                                                     per_core_batch_size=64))
    _, q = m.forecast(inputs=ctxs, horizon=h)
    q = np.asarray(q)
    return q[:, :h, [1, 5, 9]]


def chronos_forecast(ctxs: list[np.ndarray], h: int, model_id: str) -> np.ndarray:
    import torch
    from chronos import BaseChronosPipeline
    pipe = BaseChronosPipeline.from_pretrained(model_id, device_map="cuda", torch_dtype=torch.float32)
    out = []
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        for i in range(0, len(ctxs), 64):
            q, _ = pipe.predict_quantiles([torch.tensor(c) for c in ctxs[i:i + 64]], prediction_length=h,
                                          quantile_levels=[0.1, 0.5, 0.9])
            out.append(np.stack([x.cpu().numpy()[0] for x in q]) if isinstance(q, list) else q.cpu().numpy())  # Chronos-2: list of (variates, h, q)
    return np.concatenate(out)


def day_jobs(f15: pd.DataFrame, dense_from: pd.Timestamp) -> list[tuple[pd.Timestamp, np.ndarray]]:
    clean = f15.value.where(~f15.excluded.astype(bool))
    jobs = []
    for D in sorted(set(clean.index.normalize())):
        if D < dense_from:
            continue
        ctx = clean[(clean.index >= max(D - pd.Timedelta(days=WINDOW_DAYS), dense_from)) & (clean.index < D)]
        if ctx.dropna().index.normalize().nunique() < MIN_DAYS:
            continue
        ctx = ctx.reindex(pd.date_range(ctx.index.min(), D - pd.Timedelta("15min"), freq="15min"))
        jobs.append((D, gap_free(ctx.to_numpy())))
    return jobs


def night_jobs(fn: pd.DataFrame, dense_from: pd.Timestamp) -> list[tuple[pd.Timestamp, np.ndarray]]:
    v = fn.value.dropna()
    return [(D, v[v.index < D].to_numpy(np.float32)) for D in v.index
            if D >= dense_from and (v.index < D).sum() >= MIN_DAYS]


def main() -> None:
    names = pd.read_csv(OUT / "doi_tuong.csv")
    files = {}
    djobs, njobs = [], []
    for _, t in names.iterrows():
        f15 = pd.read_csv(OUT / f"du_bao_15p_{t.slug}.csv", index_col=0, parse_dates=True)
        fn = pd.read_csv(OUT / f"du_bao_dem_{t.slug}.csv", index_col=0, parse_dates=True)
        files[t.slug] = (f15, fn)
        djobs += [(t.slug, D, c) for D, c in day_jobs(f15, pd.Timestamp(t.dense_from))]
        njobs += [(t.slug, D, c) for D, c in night_jobs(fn, pd.Timestamp(t.dense_from))]
    print(f"{len(djobs)} ngày × 96 khung, {len(njobs)} đêm")
    models = {"tfm": timesfm_forecast,
              **{k: (lambda c, h, mid=mid: chronos_forecast(c, h, mid)) for k, mid in CHRONOS.items()}}
    for key in sys.argv[1:] or list(models):
        fc = models[key]
        qd = fc([c for _, _, c in djobs], NS)
        qn = fc([c for _, _, c in njobs], 1)
        for slug, (f15, fn) in files.items():
            for col in (key, f"{key}_q10", f"{key}_q90"):
                f15[col] = np.nan
                fn[col] = np.nan
        for (slug, D, _), q in zip(djobs, qd):
            f15 = files[slug][0]
            idx = pd.date_range(D, periods=NS, freq="15min").intersection(f15.index)
            pos = ((idx - D) / pd.Timedelta("15min")).astype(int)
            f15.loc[idx, f"{key}_q10"], f15.loc[idx, key], f15.loc[idx, f"{key}_q90"] = q[pos, 0], q[pos, 1], q[pos, 2]
        for (slug, D, _), q in zip(njobs, qn):
            fn = files[slug][1]
            fn.loc[D, [f"{key}_q10", key, f"{key}_q90"]] = q[0]
    for slug, (f15, fn) in files.items():
        f15.to_csv(OUT / f"du_bao_15p_{slug}.csv")
        fn.to_csv(OUT / f"du_bao_dem_{slug}.csv")
    score_files()


if __name__ == "__main__":
    main()
