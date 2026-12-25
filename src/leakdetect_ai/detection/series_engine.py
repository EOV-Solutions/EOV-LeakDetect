"""Analysis series (meter flow, meter pressure, DMA net flow) and their normal bands for one run.

Every band for day D / night D is learned only from data before D (walk-forward), inside the series'
learning context: regime start, frozen window while a LEAK is open, excluded ranges (op logs, data errors,
past leak events) and the restart point after a closure (contract §6.3, §6.5).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from leakdetect_ai.detection.model_line import day_line
from leakdetect_ai.detection.normal_band import MODELS_NIGHT, _nanmedian, band_15m, fixed_level, fixed_range, own_periods, shown, slot_labels

DAY = pd.Timedelta("1D")


@dataclass(frozen=True)
class SeriesKey:
    meter_code: str | None
    dma_id: str | None
    quantity: str            # flow | pressure

    @property
    def label(self) -> str:
        return f"{self.meter_code or 'dma:' + str(self.dma_id)[:8]}/{self.quantity}"


@dataclass
class SeriesDef:
    key: SeriesKey
    regime_start: pd.Timestamp
    meters: list[tuple[str, int]]      # (meter_code, sign)
    exact_slot: bool = False


@dataclass
class LearnCtx:
    learn_from: pd.Timestamp | None = None     # learn only from data at/after this
    freeze_at: pd.Timestamp | None = None      # open LEAK: learn only from data before this
    learn_excluded: list[tuple] = field(default_factory=list)   # [(start, end)) left out of learning
    eval_excluded: list[tuple] = field(default_factory=list)    # [(start, end)) not evaluated (op logs, data errors)
    ref_window_end: pd.Timestamp | None = None  # NO_LEAK_FOUND close: pre-event normal as reference line
    ref_from: pd.Timestamp | None = None
    ref_until: pd.Timestamp | None = None


def build_series(mapping: pd.DataFrame, params: dict) -> tuple[list[SeriesDef], dict[str, SeriesKey], dict[str, str]]:
    """Series to analyse, the detection series per DMA, and DMAs with an invalid mapping (dma_id → reason).
    One-meter DMA: its inlet meter's flow. Several meters: net = Σ sign·flow (dma series)."""
    exact = set(params["normal_15m"]["exact_slot_meters"])
    defs: list[SeriesDef] = []
    for code, g in mapping.groupby("meter_code"):
        start = g["valid_from"].max()
        for q in ("flow", "pressure"):
            defs.append(SeriesDef(SeriesKey(code, None, q), start, [(code, 1)], code in exact))
    detect, invalid = {}, {}
    for dma, g in mapping.groupby("dma_id"):
        meters = [(m, int(s)) for m, s in zip(g["meter_code"], g["sign"])]
        if not any(s > 0 for _, s in meters):
            invalid[dma] = "MAPPING_INVALID"
            continue
        if len(meters) == 1:
            detect[dma] = SeriesKey(meters[0][0], None, "flow")
        else:
            k = SeriesKey(None, dma, "flow")
            defs.append(SeriesDef(k, g["valid_from"].max(), meters, all(m in exact for m, _ in meters)))
            detect[dma] = k
    return defs, detect, invalid


def frame_values(readings: pd.DataFrame, defs: list[SeriesDef], idx: pd.DatetimeIndex) -> dict[SeriesKey, pd.Series]:
    """15-min values on a full frame index (NaN = no reading). Meter flow = forward − reverse."""
    if readings.empty:
        return {d.key: pd.Series(np.nan, index=idx) for d in defs}
    r = readings.copy()
    r["flow"] = r["flow_m3h"] - r["flow_rev_m3h"].fillna(0.0)
    flow = r.pivot(index="measured_at", columns="meter_code", values="flow").reindex(idx)
    pres = r.pivot(index="measured_at", columns="meter_code", values="pressure").reindex(idx)
    out = {}
    for d in defs:
        k = d.key
        if k.meter_code:
            src = flow if k.quantity == "flow" else pres
            out[k] = src[k.meter_code] if k.meter_code in src else pd.Series(np.nan, index=idx)
        else:
            cols = [m for m, _ in d.meters]
            sub = flow.reindex(columns=cols)
            net = sum(sub[m] * s for m, s in d.meters)
            out[k] = net.where(sub.notna().all(axis=1))
    return out


def mask(idx: pd.DatetimeIndex, ranges: list[tuple]) -> np.ndarray:
    m = np.zeros(len(idx), dtype=bool)
    for a, b in ranges:
        m |= (idx >= a) & (idx < b)
    return m


def _day_start(t: pd.Timestamp | None) -> pd.Timestamp | None:
    """First whole day at/after t."""
    if t is None or pd.isna(t):
        return None
    return t.normalize() if t == t.normalize() else t.normalize() + DAY


def _learn_bounds(D: pd.Timestamp, sd: SeriesDef, ctx: LearnCtx, window_days: int, freeze=None):
    end = D
    fz = freeze if freeze is not None else ctx.freeze_at
    if fz is not None and fz.normalize() < end:
        end = fz.normalize()
    # a reference band (freeze given) is the pre-event level: the post-closure restart does not apply to it
    restart = None if freeze is not None else _day_start(ctx.learn_from)
    starts = [end - pd.Timedelta(days=window_days), _day_start(sd.regime_start), restart]
    return max(s for s in starts if s is not None), end


@dataclass
class SeriesResult:
    frames: pd.DataFrame     # index ts: value, normal, sigma, lower, upper, enough, anomaly, above, below, evaluable,
                             # hit (above the 15-min leak rule's z), low (pressure below the urgent rule's z)
    nights: pd.DataFrame     # index night date: value, eval_value, normal, sigma, lower, upper, enough, above, ...
    night_values: pd.DataFrame   # every night of the index: value, eval_ok, learn_ok (night rule)
    regime_short: bool       # no band only because the regime (mapping) is too recent
    profiles: dict = field(default_factory=dict)   # day D → band of the day by slot (ai.normal_profile)


def fixed_by_period(long: pd.Series, sd: SeriesDef, ctx: LearnCtx, days, params: dict, periods: list) -> dict:
    """day → (lower[96], upper[96]) of the fixed threshold: one step per period of the day, the same all month, from the 28
    days before the 1st. A series with too few clean days by then keeps the steps of its first min_days clean days.
    Flow: periods and limits of the series itself; `periods` for pressure and for supply-scheduled (exact-slot) series."""
    lp, fp = params["learning"], params["fixed_threshold"][sd.key.quantity]
    own, night = fp.get("own_periods"), tuple(params["night"][k] * 4 for k in ("start_hour", "end_hour"))
    bad = mask(long.index, ctx.learn_excluded)
    mat = long.where(~bad).to_numpy(dtype=float).reshape(-1, 96)
    day0 = long.index[::96]
    usable, present = (~bad).reshape(-1, 96).sum(axis=1), np.isfinite(mat).sum(axis=1)
    valid = (present >= lp["day_min_frames"]) & (present >= lp["day_min_coverage"] * np.maximum(usable, 1)) \
        & (day0 >= _day_start(sd.regime_start))
    if ctx.freeze_at is not None:              # days of an open leak are not usual ones
        before = valid & (day0 < ctx.freeze_at.normalize())
        valid = before if before.sum() >= lp["min_days"] else valid
    done, out = {}, {}
    for D in days:
        month = D.replace(day=1)
        pick = np.flatnonzero(valid & (day0 >= month - pd.Timedelta(days=lp["window_days"])) & (day0 < month))
        if len(pick) < lp["min_days"]:
            pick = np.flatnonzero(valid & (day0 < D))[:lp["min_days"]]
        if len(pick) < lp["min_days"]:
            continue
        key = tuple(pick)
        if key not in done:
            learned, labels = mat[pick], slot_labels(periods)
            if own and not sd.exact_slot:
                curve = _nanmedian(learned, axis=0)
                if np.isfinite(curve).all():
                    labels = own_periods(tuple(curve), night, own["count"], own["min_slots"])
            lo, up = np.empty(96), np.empty(96)
            for name in dict.fromkeys(labels):
                s = labels == name
                if "percentiles" in fp:
                    lo[s], up[s] = fixed_range(learned[:, s], fp["percentiles"], fp["lower_margin"], fp["floor_frac"])
                else:
                    lvl, sig = fixed_level(learned[:, s], fp["floor_frac"])
                    lo[s], up[s] = lvl - fp["z"] * sig, lvl + fp["z"] * sig
            done[key] = shown(lo), shown(up)
        out[D] = done[key]
    return out


def compute(sd: SeriesDef, values: pd.Series, ctx: LearnCtx, params: dict, eval_from: pd.Timestamp,
            data_until: pd.Timestamp, eval_nights: int, forecasts: dict | None = None,
            long: pd.Series | None = None) -> SeriesResult:
    """long: same values with the older history the fixed threshold needs (default: values).
    forecasts: stored model forecasts of this series (context_end → q10/q50/q90); None or no usable one → 2b."""
    lp, np_, nb = params["learning"], params["night"], params["normal_night"]
    pp = params["profile_periods"]
    p15 = dict(params["normal_15m"], periods=pp.get(sd.key.meter_code or "default", pp["default"]))
    z15 = p15["z"][sd.key.quantity]
    idx = values.index
    learn_bad = mask(idx, ctx.learn_excluded)
    eval_bad = mask(idx, ctx.eval_excluded)
    clean = values.where(~learn_bad)
    # an inlet − outlet flow dips slightly below 0 from meter error: small against its own size, so still never negative
    dip = min(p15["never_negative_from"], -p15["never_negative_frac"] * clean.quantile(0.99))
    one_way = sd.key.quantity == "pressure" or not clean.min() < dip
    least = 0.0 if one_way else -np.inf          # lowest limit worth showing
    slots = idx.hour * 4 + idx.minute // 15
    days = idx.normalize()
    assert slots[0] == 0 and len(idx) % 96 == 0, "frame index must cover whole days"
    mat = pd.DataFrame(clean.to_numpy(dtype=float).reshape(-1, 96), index=days[::96])
    usable = pd.Series((~learn_bad).reshape(-1, 96).sum(axis=1), index=mat.index)
    present = mat.notna().sum(axis=1)
    valid_day = (present >= lp["day_min_frames"]) & (present >= lp["day_min_coverage"] * usable.clip(lower=1))

    def day_band(D, freeze=None):
        a, b = _learn_bounds(D, sd, ctx, lp["window_days"], freeze)
        sel = valid_day[(valid_day.index >= a) & (valid_day.index < b) & valid_day.values]
        if len(sel) < lp["min_days"]:
            return None
        win = mat.loc[sel.index]
        a_np = win.to_numpy(dtype=float)
        normal, sigma, day_type = band_15m(a_np, win.index, D, p15, sd.exact_slot)
        line = day_line(forecasts, D, b, a, p15["model_line"], p15["floor_frac"]) if forecasts else None
        if line is not None:
            normal, sigma, _ = line
        also = None              # too few days of this type to trust their line alone: second line for the leak rule
        if line is None and day_type != "ALL" and \
                ((win.index.dayofweek >= 5) == (D.dayofweek >= 5)).sum() < p15["same_day_type_sure"]:
            also = band_15m(a_np, win.index, D, dict(p15, same_day_type_min=len(win) + 1), sd.exact_slot)[:2]
        return {"normal": normal, "sigma": sigma, "day_type": day_type,
                "learned": (a_np, win.index), "also": also, "from_model": line is not None, "n_days": len(sel), "learned_from": sel.index.min(), "learned_to": sel.index.max() + DAY}

    fidx = idx[(idx >= eval_from) & (idx <= data_until)]
    at = np.searchsorted(idx, fidx)
    val, slot = values.to_numpy(dtype=float)[at], slots.to_numpy()[at]
    col = {c: np.full(len(fidx), np.nan) for c in ("normal", "sigma", "ref_normal", "fixed_lower", "fixed_upper")}
    regime_short = False
    profiles = {}
    fixed = fixed_by_period(values if long is None else long, sd, ctx, days[at].unique(), params, p15["periods"])
    unsure = np.zeros(len(fidx), dtype=bool)        # not above the second line
    for D in days[at].unique():
        sel = np.asarray(days[at] == D)
        band = day_band(D)
        s = slot[sel]
        if band is not None:
            col["normal"][sel], col["sigma"][sel] = band["normal"][s], band["sigma"][s]
            if band["also"] is not None:
                n2, s2 = (x[s] for x in band["also"])
                unsure[sel] = ~(val[sel] > n2 + params["day15_rule"]["z"] * s2)
            if D in fixed:
                col["fixed_lower"][sel], col["fixed_upper"][sel] = (x[s] for x in fixed[D])
            profiles[D] = dict(band, least=least, lower=np.maximum(shown(band["normal"] - z15 * band["sigma"]), least),
                               upper=shown(band["normal"] + z15 * band["sigma"]))
        elif sd.regime_start > D - pd.Timedelta(days=lp["window_days"]):
            regime_short = True
        if ctx.ref_window_end is not None:
            rs = sel & (fidx >= ctx.ref_from) & (fidx < ctx.ref_until)
            if rs.any():
                rb = day_band(D, ctx.ref_window_end)
                if rb is not None:
                    col["ref_normal"][rs] = rb["normal"][slot[rs]]
    f = pd.DataFrame({"value": val, **col}, index=fidx)
    f["lower"] = shown(f["normal"] - z15 * f["sigma"])
    f["upper"] = shown(f["normal"] + z15 * f["sigma"])
    f["evaluable"] = ~eval_bad[at]
    has = f["value"].notna() & f["normal"].notna()
    f["enough"] = has
    f["above"] = has & (shown(f["value"]) > f["upper"])
    f["below"] = has & (shown(f["value"]) < f["lower"])
    f["anomaly"] = f["above"] | f["below"]
    r = (f["value"] - f["normal"]) / f["sigma"]
    for c in ("lower", "fixed_lower"):           # after the verdicts: only what is shown
        f[c] = f[c].clip(lower=least)
    f["hit"] = has & (r > params["day15_rule"]["z"]) & ~unsure
    f["low"] = has & (r < -params["day15_rule"]["pressure_z"])

    # night D = median of the frames 01:00–05:00 of day D (contract §1)
    h = slice(np_["start_hour"] * 4, np_["end_hour"] * 4)
    nv = values.to_numpy(dtype=float).reshape(-1, 96)[:, h]
    count = np.isfinite(nv).sum(axis=1)
    med = pd.Series(np.where(count >= np_["min_frames"], _nanmedian(nv, axis=1), np.nan), index=mat.index)
    # a night with any excluded frame (op log, data fault, past event) is not valid (bước 3.1)
    learn_val, eval_val = (med.where(~bad.reshape(-1, 96)[:, h].any(axis=1)) for bad in (learn_bad, eval_bad))
    nights = pd.DataFrame({"value": med, "n": count, "eval_value": eval_val})
    last_night = (data_until - pd.Timedelta(hours=np_["end_hour"]) + pd.Timedelta("15min")).normalize()
    learn_starts = [s for s in (_day_start(sd.regime_start), _day_start(ctx.learn_from)) if s is not None]
    night_values = pd.DataFrame({"value": nights["value"], "eval_ok": nights["eval_value"].notna(),
                                 "learn_ok": learn_val.notna() & (nights.index >= max(learn_starts))})
    night_values = night_values[night_values.index <= last_night]
    nights = nights[nights.index <= last_night]
    nights = nights[nights.index >= max(last_night - pd.Timedelta(days=eval_nights - 1), idx[0].normalize())]
    modeln = MODELS_NIGHT[nb["model"]]
    lv = learn_val.dropna()

    def night_band(D, freeze=None):
        a, b = _learn_bounds(D, sd, ctx, 10 ** 4, freeze)    # nights: last ≤ window_days valid nights
        past = lv[(lv.index >= a) & (lv.index < b)][-lp["window_days"]:]
        return modeln(past.to_numpy(), nb) if len(past) >= lp["min_days"] else None

    nights["normal"], nights["sigma"], nights["ref_normal"] = np.nan, np.nan, np.nan
    for D in nights.index:
        b = night_band(D)
        if b:
            nights.loc[D, ["normal", "sigma"]] = b
        if ctx.ref_window_end is not None and ctx.ref_from <= D + pd.Timedelta(hours=np_["end_hour"]) \
                and D < ctx.ref_until:
            rb = night_band(D, ctx.ref_window_end)
            if rb:
                nights.loc[D, "ref_normal"] = rb[0]
    nights["lower"] = shown(nights["normal"] - nb["z"] * nights["sigma"])
    nights["upper"] = shown(nights["normal"] + nb["z"] * nights["sigma"])
    nights["enough"] = nights["value"].notna() & nights["normal"].notna()
    ev = nights["eval_value"].notna() & nights["normal"].notna()
    nights["evaluable"] = ev
    nights["above"] = ev & (shown(nights["eval_value"]) > nights["upper"])
    nights["below"] = ev & (shown(nights["eval_value"]) < nights["lower"])
    nights["anomaly"] = nights["enough"] & ((shown(nights["value"]) > nights["upper"]) | (shown(nights["value"]) < nights["lower"]))
    nights["lower"] = nights["lower"].clip(lower=least)
    return SeriesResult(f, nights, night_values, regime_short, profiles)
