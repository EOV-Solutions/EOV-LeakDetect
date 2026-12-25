"""One method for every site: site facts, repair days left out of learning, DMA quality check."""
import numpy as np
import pandas as pd

from conftest import DAY0, Company
from leakdetect_ai.db import connect
from leakdetect_ai.detection.method_spec import PARAMS, for_site
from leakdetect_ai.runs.dma_quality import check, quality
from leakdetect_ai.runs.run_pipeline import _repair_ranges, analyse_flow
from leakdetect_ai.settings import config

D = pd.Timedelta("1D")
IDX = pd.date_range(DAY0, periods=96 * 30, freq="15min")


def test_site_facts_are_merged_and_other_companies_get_the_common_method():
    p = for_site(PARAMS, config("sources")["company_id"])
    assert p["normal_15m"]["exact_slot_meters"] == p["pressure_display_only"] == ["81087"]
    assert set(p["profile_periods"]) == {"default", "81087"}
    assert for_site(PARAMS, "00000000-0000-0000-0000-000000000000") == PARAMS
    assert PARAMS["normal_15m"]["exact_slot_meters"] == [] and "81087" not in PARAMS["profile_periods"]


def test_repair_ranges_cover_whole_days_and_the_day_after():
    ops = pd.DataFrame({"op_type": ["repair", "flushing", "repair"], "dma_id": ["a", "a", "b"], "meter_code": [None] * 3,
                        "start_at": [DAY0 + pd.Timedelta("9h")] * 3, "end_at": [DAY0 + pd.Timedelta("11h")] * 3,
                        "cancelled": [False] * 3})
    cl = pd.DataFrame({"dma_id": ["a", "a"], "repaired_at": [DAY0 + 5 * D + pd.Timedelta("16h"), pd.NaT]})
    assert _repair_ranges(ops, cl, {"a"}, {"M1"}, 1) == [(DAY0, DAY0 + 2 * D), (DAY0 + 5 * D, DAY0 + 7 * D)]
    assert _repair_ranges(ops.iloc[:0], cl.iloc[:0], {"a"}, {"M1"}, 1) == []


def test_repair_without_an_ai_event_is_not_learned_but_still_judged():
    c = Company(days=20, seed=3)
    c.load()
    c.op_log("00000000-0000-0000-0000-00000000000a", 1, c.d1, DAY0 + 9 * D + pd.Timedelta("9h"),
             DAY0 + 9 * D + pd.Timedelta("11h"), DAY0 + 9 * D + pd.Timedelta("12h"), op_type="repair")
    c.closure(c.d2, [], None, None, DAY0 + 13 * D, repaired_at=DAY0 + 12 * D + pd.Timedelta("15h"))
    end = DAY0 + 20 * D - pd.Timedelta("15min")
    a = analyse_flow(c.id, end, end + D, 5)

    def left_out(dma, what):
        _, v, ctx = a["series"][a["detect"][dma]]
        bad = np.zeros(len(v), bool)
        for s, e in getattr(ctx, what):
            bad |= (v.index >= s) & (v.index < e)
        return sorted({int((t - DAY0) / D) for t in v.index[bad].normalize()}), int(bad.sum())
    assert left_out(c.d1, "learn_excluded") == ([9, 10], 192) and left_out(c.d1, "eval_excluded") == ([9], 8)
    assert left_out(c.d2, "learn_excluded") == ([12, 13], 192) and left_out(c.d2, "eval_excluded") == ([], 0)


def test_quality_names_what_is_wrong():
    rng, none = np.random.default_rng(0), np.zeros(len(IDX), bool)
    good = pd.Series(10 + rng.normal(0, 0.3, len(IDX)), IDX)
    q = lambda v, ex=none: quality(v, ex, PARAMS["night"])        # noqa: E731
    assert q(good)["verdict"] == "ĐẠT"
    assert q(good[:96 * 12], none[:96 * 12])["verdict"] == "CHƯA ĐỦ ĐÊM"
    gaps = good.where((IDX.day % 3 != 0))
    assert q(gaps)["verdict"] == "KHÔNG ĐẠT" and "số đêm" in q(gaps)["problems"][0]
    assert q(gaps, np.asarray(IDX.day % 3 == 0))["verdict"] == "ĐẠT"            # nights left out on purpose are not missing
    sparse = good.where((IDX >= DAY0 + 8 * D) | (IDX.minute >= 30))                # logger being set up
    assert (q(sparse)["verdict"], q(sparse)["nights"]) == ("ĐẠT", 22)
    assert any("âm" in x for x in q(good - 10.2 - 2 * (IDX.hour == 7))["problems"])
    assert any("mức đêm" in x for x in q(good + 9 * (IDX >= DAY0 + 15 * D))["problems"])


def test_check_reads_every_dma():
    c = Company(days=25, seed=4)
    c.load()
    assert [(n, q["verdict"], q["nights"]) for n, q in check(c.id)] == [("D1", "ĐẠT", 25), ("D2", "ĐẠT", 25)]
    with connect() as con:
        con.execute("UPDATE app_dev.v_ai_meter_dma SET sign = 1 - 2 * (meter_code = 'M2')::int WHERE company_id = %s AND dma_id = %s",
                    (c.id, c.d2))
    assert [q["verdict"] for _, q in check(c.id)] == ["ĐẠT", "KHÔNG ĐẠT"]
    assert check("00000000-0000-0000-0000-000000000000") == []
