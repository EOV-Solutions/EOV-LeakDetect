"""End to end on synthetic companies: notify → run → ai.* → fake BE, through the event lifecycle."""
import uuid

import pandas as pd
import pytest

from conftest import DAY0, Company, versions
from leakdetect_ai.db import connect
from leakdetect_ai.runs.replay import NOTIFY_LAG
from leakdetect_ai.runs.run_coordinator import RunCoordinator
from leakdetect_ai.vn_time import aware

D = pd.Timedelta("1D")


def drive(company_id: str, start, end, every="6h") -> RunCoordinator:
    co = RunCoordinator(company_id, background=False, as_of_from_sent_at=True)
    for T in pd.date_range(pd.Timestamp(start), pd.Timestamp(end), freq=every):
        co.notify(aware(T), aware(T + NOTIFY_LAG))
        co.drain()
    return co


def fake_be_state(company_id: str):
    with connect("be_reader") as con:
        mark = con.execute("SELECT ai_read_seq FROM fake_be.companies WHERE company_id = %s", (company_id,)).fetchone()[0]
        viol = con.execute("SELECT problem FROM fake_be.contract_violation WHERE company_id = %s", (company_id,)).fetchall()
        acts = con.execute("SELECT change_reason, action, notify FROM fake_be.action_log WHERE company_id = %s ORDER BY id",
                           (company_id,)).fetchall()
    return mark, viol, acts


def test_leak_opens_freezes_normal_suggests_close_and_ends():
    c = Company(days=34)
    c.add_flow("M1", DAY0 + 15 * D, DAY0 + 22 * D + pd.Timedelta("12h"), 3.0)   # leak, repaired day 22 12:00
    c.load()
    co = drive(c.id, DAY0 + 8 * D + pd.Timedelta("5h"), DAY0 + 33 * D + pd.Timedelta("5h"))
    assert {o.status for o in co.outcomes} == {"SUCCEEDED"}
    seqs = [o.seq for o in co.outcomes]
    assert seqs == sorted(seqs) and len(set(seqs)) == len(seqs)

    v = [x for x in versions(c.id, c.d1) if x["kind"] == "LEAK"]
    assert len({x["event_code"] for x in v}) == 1, "one leak, one event"
    first = v[0]
    assert first["change_reason"] == "NEW" and first["status"] == "ONGOING"
    assert DAY0 + 15 * D <= pd.Timestamp(first["started_at_est"]).tz_localize(None) <= DAY0 + 15 * D + pd.Timedelta("2h")
    reasons = [x["change_reason"] for x in v]
    assert reasons.index("CLOSE_SUGGESTED") < reasons.index("ENDED")
    assert any(x["stream"] == "BOTH" and x["confidence"] == "HIGH" for x in v)
    assert any(2.4 <= (x["excess_m3h"] or 0) <= 3.6 for x in v if x["status"] == "ONGOING")
    assert len({x["detected_at"] for x in v}) == 1
    lost = next(x["lost_m3"] for x in v if x["change_reason"] == "CLOSE_SUGGESTED")
    assert 7.5 * 24 * 3 * 0.8 <= lost <= 10.5 * 24 * 3 * 1.2         # 3 m³/h from the start to the suggestion
    ended = next(x for x in v if x["change_reason"] == "ENDED")
    assert pd.Timestamp(ended["ended_at"]).tz_localize(None) >= DAY0 + 29 * D    # 7 normal nights after the repair
    assert not [x for x in versions(c.id, c.d2) if x["kind"] == "LEAK"]

    with connect() as con:   # night normal frozen at the pre-leak level while the event was open
        frozen = con.execute("SELECT max(normal) FROM ai.series WHERE company_id = %s AND meter_code = 'M1'"
                             " AND grain = 'night' AND ts BETWEEN %s AND %s",
                             (c.id, aware(DAY0 + 16 * D), aware(DAY0 + 22 * D))).fetchone()[0]
        coded = con.execute("SELECT count(*) FROM ai.series WHERE company_id = %s AND meter_code = 'M1'"
                            " AND event_code = %s", (c.id, first["event_code"])).fetchone()[0]
        status = con.execute("SELECT data_status FROM ai.dma_status WHERE company_id = %s AND dma_id = %s",
                             (c.id, c.d1)).fetchone()[0]
    assert frozen < 5.5 and coded > 96 and status == "OK"
    with connect() as con:   # one step per period of the day: opening and closing the leak never change it halfway through a day
        split = con.execute("SELECT meter_code, quantity, (ts AT TIME ZONE 'Asia/Ho_Chi_Minh')::date FROM ai.series"
                            " WHERE company_id = %s AND grain = '15m' AND fixed_upper IS NOT NULL GROUP BY 1, 2, 3"
                            " HAVING count(DISTINCT fixed_upper) > 6", (c.id,)).fetchall()
    assert split == []

    mark, viol, acts = fake_be_state(c.id)
    assert viol == [] and mark == seqs[-1]
    assert any(a[0] == "NEW" and a[1].startswith("Quy tắc 2/3: C-2001 Lần 1") and a[2] for a in acts)
    assert "ABRUPT_STEP" in first["severity_reasons"] and not any(x["urgent"] for x in v)   # pressure did not drop
    assert first["detected_by"] == ["DAY15_K4M4"] and any("NIGHT_MW" in x["detected_by"] for x in v)
    assert any(a[0] == "CLOSE_SUGGESTED" and a[2] for a in acts)


def test_op_log_known_in_time_gives_explained_not_leak():
    c = Company(days=14, seed=1)
    c.add_flow("M1", DAY0 + 12 * D + pd.Timedelta("10h"), DAY0 + 12 * D + pd.Timedelta("14h"), 4.0)
    c.load()
    op = str(uuid.uuid4())
    c.op_log(op, 1, c.d1, DAY0 + 12 * D + pd.Timedelta("9h30min"), DAY0 + 12 * D + pd.Timedelta("14h30min"),
             DAY0 + 12 * D + pd.Timedelta("9h"))
    drive(c.id, DAY0 + 11 * D, DAY0 + 13 * D + pd.Timedelta("12h"), every="1h")
    v = versions(c.id, c.d1)
    assert not [x for x in v if x["kind"] == "LEAK"]
    ex = [x for x in v if x["kind"] == "EXPLAINED"]
    assert ex and ex[0]["op_log_overlap"] == [op] and ex[-1]["status"] == "ENDED"
    assert fake_be_state(c.id)[1] == []


def test_op_log_recorded_late_retracts_and_cancel_unretracts():
    c = Company(days=14, seed=2)
    c.add_flow("M1", DAY0 + 12 * D + pd.Timedelta("10h"), DAY0 + 12 * D + pd.Timedelta("14h"), 4.0)
    c.load()
    op = str(uuid.uuid4())
    s, e = DAY0 + 12 * D + pd.Timedelta("9h30min"), DAY0 + 12 * D + pd.Timedelta("14h30min")
    c.op_log(op, 1, c.d1, s, e, DAY0 + 12 * D + pd.Timedelta("20h"))
    c.op_log(op, 2, c.d1, s, e, DAY0 + 13 * D + pd.Timedelta("8h"), cancelled=True)
    drive(c.id, DAY0 + 11 * D, DAY0 + 13 * D + pd.Timedelta("10h"), every="1h")
    v = [x for x in versions(c.id, c.d1) if x["kind"] == "LEAK"]
    reasons = [x["change_reason"] for x in v]
    assert reasons[0] == "NEW" and "RETRACTED" in reasons and "UNRETRACTED" in reasons
    assert reasons.index("RETRACTED") < reasons.index("UNRETRACTED")
    r = next(x for x in v if x["change_reason"] == "RETRACTED")
    assert r["op_log_overlap"] == [op] and r["retracted_at"] is not None
    assert len({x["event_code"] for x in v}) == 1                 # UNRETRACTED keeps the code
    acts = fake_be_state(c.id)[2]
    assert any(a[0] == "UNRETRACTED" and a[2] for a in acts)


def test_closure_no_leak_found_ends_event_and_draws_reference():
    c = Company(days=22, seed=3)
    c.add_flow("M1", DAY0 + 12 * D, DAY0 + 22 * D, 3.0)
    c.load()
    drive(c.id, DAY0 + 11 * D, DAY0 + 15 * D)
    code = next(x["event_code"] for x in versions(c.id, c.d1) if x["kind"] == "LEAK")
    closed = DAY0 + 15 * D + pd.Timedelta("10h")
    c.closure(c.d1, [code], closed, "NO_LEAK_FOUND", closed, while_open=True)
    drive(c.id, DAY0 + 15 * D + pd.Timedelta("12h"), DAY0 + 18 * D + pd.Timedelta("6h"))
    v = [x for x in versions(c.id, c.d1) if x["kind"] == "LEAK"]
    assert v[-1]["change_reason"] == "ENDED_BY_CLOSURE" and v[-1]["status"] == "ENDED"
    assert len({x["event_code"] for x in v}) == 1                 # learning restarts: no new event within 7 days
    with connect() as con:
        ref = con.execute("SELECT avg(ref_normal), count(ref_normal), count(normal) FROM ai.series WHERE company_id = %s"
                          " AND meter_code = 'M1' AND grain = 'night' AND ts > %s", (c.id, aware(closed))).fetchone()
    assert ref[1] >= 2 and 4.5 < ref[0] < 5.5 and ref[2] == 0     # pre-event level drawn; no new normal yet


def test_late_data_is_picked_up_on_the_next_run():
    c = Company(days=12, seed=4)
    c.load()
    late_from, late_to = DAY0 + 10 * D + pd.Timedelta("6h"), DAY0 + 10 * D + pd.Timedelta("8h")
    with connect() as con:
        con.execute("UPDATE app_dev.v_ai_readings SET received_at = %s WHERE company_id = %s AND meter_code = 'M1'"
                    " AND measured_at >= %s AND measured_at < %s",
                    (aware(DAY0 + 10 * D + pd.Timedelta("14h")), c.id, aware(late_from), aware(late_to)))

    def m1_value():
        with connect() as con:
            return con.execute("SELECT count(value) FROM ai.series WHERE company_id = %s AND meter_code = 'M1'"
                               " AND quantity = 'flow' AND grain = '15m' AND ts >= %s AND ts < %s",
                               (c.id, aware(late_from), aware(late_to))).fetchone()[0]

    drive(c.id, DAY0 + 10 * D + pd.Timedelta("12h"), DAY0 + 10 * D + pd.Timedelta("12h"))
    assert m1_value() == 0
    drive(c.id, DAY0 + 10 * D + pd.Timedelta("14h"), DAY0 + 10 * D + pd.Timedelta("14h"))
    assert m1_value() == 8


@pytest.mark.parametrize("where", ["run", "dma"])
def test_failed_run_writes_no_events_and_partial_names_the_dma(where):
    from leakdetect_ai.runs.run_pipeline import create_run, execute_run
    c = Company(days=10, seed=5)
    c.add_flow("M1", DAY0 + 9 * D, DAY0 + 10 * D, -9.0)          # negative flow → DATA_ERROR events
    c.load()
    with connect() as con:
        rid = create_run(con, c.id, DAY0 + 9 * D + pd.Timedelta("12h"))
        con.commit()
    out = execute_run(c.id, rid, DAY0 + 9 * D + pd.Timedelta("12h"), fail_on="run" if where == "run" else c.d1)
    with connect() as con:
        n_ev = con.execute("SELECT count(*) FROM ai.event_version WHERE run_id = %s", (rid,)).fetchone()[0]
        n_series = con.execute("SELECT count(*) FROM ai.series WHERE run_id = %s", (rid,)).fetchone()[0]
        seq = con.execute("SELECT seq FROM ai.run WHERE run_id = %s", (rid,)).fetchone()[0]
    assert seq == out.seq and seq is not None
    if where == "run":
        assert out.status == "FAILED" and n_ev == 0 and n_series == 0
    else:
        assert out.status == "PARTIAL" and {"dma_id": c.d1, "error": "INTERNAL"} in out.dma_failed
        assert n_series > 0


def test_event_version_is_append_only():
    c = Company(days=10, seed=6)
    c.add_flow("M1", DAY0 + 9 * D, DAY0 + 10 * D, -9.0)
    c.load()
    drive(c.id, DAY0 + 9 * D + pd.Timedelta("12h"), DAY0 + 9 * D + pd.Timedelta("12h"))
    v = versions(c.id)
    assert v and v[0]["kind"] == "DATA_ERROR" and v[0]["detected_by"] == ["DATA_RULE"]
    with connect() as con, pytest.raises(Exception, match="append-only|permission denied"):
        con.execute("UPDATE ai.event_version SET note = 'x' WHERE company_id = %s", (c.id,))
    with connect() as con, pytest.raises(Exception, match="append-only|permission denied"):
        con.execute("DELETE FROM ai.event_version WHERE company_id = %s", (c.id,))


def test_burst_with_its_own_pressure_drop_is_urgent():
    c = Company(days=12, seed=8)
    a = DAY0 + 10 * D + pd.Timedelta("10h")
    c.add_flow("M2", a, a + pd.Timedelta("4h"), 12.0)
    c.pressure["M2"][(c.idx >= a) & (c.idx < a + pd.Timedelta("4h"))] -= 3.0
    c.load()
    drive(c.id, a - pd.Timedelta("1h"), a + pd.Timedelta("3h"), every="15min")
    v = [x for x in versions(c.id, c.d2) if x["kind"] == "LEAK"]
    assert v[0]["change_reason"] == "NEW" and any(x["urgent"] and "PRESSURE_DROP" in x["severity_reasons"] for x in v)
    assert pd.Timestamp(v[0]["started_at_est"]).tz_localize(None) == a
    assert pd.Timestamp(v[0]["detected_at"]).tz_localize(None) <= a + pd.Timedelta("1h30min")
    assert not [x for x in versions(c.id) if x["kind"] == "DATA_ERROR"]


def test_supply_loss_without_op_log_is_explained_not_leak():
    c = Company(days=12, seed=9)
    a = DAY0 + 10 * D + pd.Timedelta("22h")
    loss, refill = (c.idx >= a) & (c.idx < a + pd.Timedelta("6h")), (c.idx >= a + pd.Timedelta("6h")) & (c.idx < a + pd.Timedelta("8h"))
    for m in ("M2", "M3"):
        c.pressure[m][loss] = 4.0
        c.flow[m][loss] *= 0.2
        c.flow[m][refill] *= 3
    c.load()
    drive(c.id, a, a + pd.Timedelta("13h"), every="30min")
    v = versions(c.id, c.d2)
    assert not [x for x in versions(c.id) if x["kind"] in ("LEAK", "DATA_ERROR")]
    ex = [x for x in v if x["kind"] == "EXPLAINED"]
    assert ex[0]["detected_by"] == ["SUPPLY_PRESSURE"] and ex[0]["op_log_overlap"] == [] and ex[-1]["status"] == "ENDED"
    assert not versions(c.id, c.d1)                                # M1 is on another network
    with connect() as con:                                         # the app shades event_code as a suspected leak
        assert con.execute("SELECT count(*) FROM ai.series WHERE company_id = %s AND event_code IS NOT NULL", (c.id,)).fetchone()[0] == 0


def test_past_data_sent_again_today_is_used_and_not_called_late():
    """Live run on old marks: received_at (now) is months after the frames; the run must still see them."""
    c = Company(days=10, seed=11)
    c.load()
    with connect() as con:
        con.execute("UPDATE app_dev.v_ai_readings SET received_at = now() WHERE company_id = %s", (c.id,))
    co = RunCoordinator(c.id, background=False)
    marks = [DAY0 + 9 * D + pd.Timedelta(f"{h}h") for h in (6, 7)]
    for T in marks:
        co.notify(aware(T), None)
        co.drain()
    assert [o.status for o in co.outcomes] == ["SUCCEEDED"] * 2
    with connect() as con:
        n, last = con.execute("SELECT count(*) FILTER (WHERE normal IS NOT NULL), max(ts) FILTER (WHERE value IS NOT NULL) FROM ai.series"
                              " WHERE company_id = %s AND meter_code = 'M1' AND quantity = 'flow' AND grain = '15m'", (c.id,)).fetchone()
    assert n > 0 and last == aware(marks[-1])
    assert not [v for v in versions(c.id) if v["change_reason"] == "LATE_DATA" or v["kind"] == "DATA_ERROR"]


def test_red_dot_reads_as_outside_at_two_decimals():
    c = Company(days=16, seed=12)
    c.add_flow("M1", DAY0 + 13 * D + pd.Timedelta("10h"), DAY0 + 13 * D + pd.Timedelta("10h30min"), 3.0)
    c.load()
    drive(c.id, DAY0 + 9 * D, DAY0 + 15 * D, every="24h")
    with connect() as con:
        rows, red, wrong = con.execute(
            "SELECT count(*), count(*) FILTER (WHERE is_anomaly), count(*) FILTER (WHERE is_anomaly IS DISTINCT FROM"
            " (round(value::numeric, 2) > upper::numeric OR round(value::numeric, 2) < lower::numeric)"
            " OR lower::numeric <> round(lower::numeric, 2) OR upper::numeric <> round(upper::numeric, 2))"
            " FROM ai.series WHERE company_id = %s AND normal IS NOT NULL AND value IS NOT NULL", (c.id,)).fetchone()
    assert rows > 1000 and red > 0 and wrong == 0
