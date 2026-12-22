"""Golden test: the product band (series_engine.compute) on the analysis input must give the bước 2.2 numbers
(reports/buoc2-2/dai_15p_<slug>.csv, columns 2b_res_*, co_dinh_*; read only). No DB needed."""
import numpy as np
import pandas as pd
import pytest

from leakdetect_ai.detection.method_spec import PARAMS
from leakdetect_ai.detection.series_engine import LearnCtx, SeriesDef, SeriesKey, compute
from leakdetect_ai.settings import REPORTS

TARGETS = pd.read_csv(REPORTS / "buoc2-1" / "doi_tuong.csv") if (REPORTS / "buoc2-1" / "doi_tuong.csv").exists() \
    else pd.DataFrame(columns=["doi_tuong", "dai_luong", "slug", "dense_from"])

# what the analysis used: ≥ 3 same-type days, one set of periods, σ in steps, limits not cut at 0 (rules2 and rules3 changed these)
P = dict(PARAMS, normal_15m=dict(PARAMS["normal_15m"], same_day_type_min=3, sigma_ramp_frames=0, never_negative_from=np.inf),
         profile_periods={"default": PARAMS["profile_periods"]["default"]})


@pytest.mark.parametrize("row", TARGETS.to_dict("records"), ids=list(TARGETS["slug"]))
def test_band_matches_analysis(row):
    a = pd.read_csv(REPORTS / "buoc2-2" / f"dai_15p_{row['slug']}.csv", index_col=0, parse_dates=True)
    idx = pd.date_range(a.index[0].normalize(), a.index[-1].normalize() + pd.Timedelta("1D"), freq="15min",
                        inclusive="left")
    v = a["value"].reindex(idx)
    ex = a["excluded"].reindex(idx, fill_value=False).astype(bool)
    q = row["dai_luong"]
    exact = "81087" in row["doi_tuong"] or "34-DMA1" in row["doi_tuong"]
    ranges = [(t, t + pd.Timedelta("15min")) for t in idx[ex.to_numpy()]]
    sd = SeriesDef(SeriesKey("X", None, q), pd.Timestamp(row["dense_from"]), [("X", 1)], exact)
    r = compute(sd, v, LearnCtx(learn_excluded=ranges), P, idx[0], idx[-1], 1).frames
    j = r.join(a.drop(columns=["value"]), how="inner")
    has_a, has_p = j["2b_res_normal"].notna(), j["normal"].notna()
    # the product needs a learning day to be ≥ 48 frames and ≥ 90 % covered; analysis took any non-empty day
    assert not (has_p & ~has_a).any(), "product has a band where the analysis has none"
    both = j[has_a & has_p]
    assert len(both) >= 0.8 * has_a.sum(), f"product band on only {len(both)}/{has_a.sum()} analysis frames"
    for c in ("normal", "lower", "upper"):
        want = both[f"2b_res_{c}"].clip(lower=0) if (c, q) == ("lower", "pressure") else both[f"2b_res_{c}"]
        assert np.allclose(both[c], want, atol=1e-6), c
    assert (both["fixed_upper"] > both["co_dinh_normal"]).all()
    both = both[both["fixed_lower"] > 0] if q == "pressure" else both          # cut at 0: no longer centred
    centre = (both["fixed_lower"] + both["fixed_upper"]) / 2
    assert np.allclose(centre, both["co_dinh_normal"], atol=1e-6)
