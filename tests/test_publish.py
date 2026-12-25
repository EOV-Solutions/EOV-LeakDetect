"""New results reach the live DB without a replay from the start: refresh_lines, publish_stage."""
import pandas as pd
import pytest

from conftest import DAY0, TEST_DB, Company
from leakdetect_ai import admin
from leakdetect_ai.db import connect
from leakdetect_ai.runs.publish_stage import problems, publish
from leakdetect_ai.runs.refresh_lines import refresh
from test_lifecycle import drive

D = pd.Timedelta("1D")
SERIES = "SELECT meter_code, dma_id, quantity, grain, ts, value, normal, upper, fixed_lower, fixed_upper FROM ai.series ORDER BY 1, 2, 3, 4, 5"


@pytest.fixture
def two_dbs(monkeypatch):
    live, stage = f"{TEST_DB}_live", f"{TEST_DB}_stage"
    monkeypatch.setenv("AI_DB_NAME", live)
    admin.create_db(live)
    yield live, stage
    admin.drop_db(live)
    admin.drop_db(stage)


def test_refresh_then_publish(two_dbs, monkeypatch):
    live, stage = two_dbs
    c = Company(days=16, seed=6)
    c.load()
    drive(c.id, DAY0 + 9 * D, DAY0 + 11 * D)                       # 9 marks, kept
    with connect("ld_owner", "postgres", autocommit=True) as con:
        con.execute(f'CREATE DATABASE "{stage}" TEMPLATE "{live}"')
        con.execute(f'GRANT CONNECT ON DATABASE "{stage}" TO ai_writer, be_reader')
    rest = DAY0 + 11 * D + pd.Timedelta("6h"), DAY0 + 13 * D
    drive(c.id, *rest)                                             # 8 marks, replaced
    monkeypatch.setenv("AI_DB_NAME", stage)
    drive(c.id, *rest)
    with connect() as con:
        before = con.execute(SERIES).fetchall()
        con.execute("UPDATE ai.series SET fixed_upper = 99 WHERE quantity = 'flow' AND grain = '15m' AND fixed_upper IS NOT NULL")
        con.commit()
    assert sum(n for n, _ in refresh(c.id).values()) > 0
    with connect() as con:
        assert con.execute(SERIES).fetchall() == before            # the replay's own steps are back, nothing else moved
        con.execute("UPDATE ai.series SET normal = 7 WHERE ts = (SELECT max(ts) FROM ai.series)")   # what "new results" look like
        con.commit()
    since = str(rest[0])
    with connect("ld_owner", stage) as s, connect("ld_owner", live) as v:
        assert problems(s, v, c.id, since) == []
        assert publish(s, v, c.id, since) == {"method": v.execute("SELECT method_version FROM ai.method WHERE is_current").fetchone()[0],
                                              "runs": 8, "first_seq": 18, "last_seq": 25}
        v.commit()
        assert v.execute(SERIES).fetchall() == s.execute(SERIES).fetchall()
        assert [r[0] for r in v.execute("SELECT seq FROM ai.run ORDER BY data_until")] == [*range(1, 10), *range(18, 26)]
    monkeypatch.setenv("AI_DB_NAME", live)
    assert drive(c.id, DAY0 + 13 * D + pd.Timedelta("6h"), DAY0 + 13 * D + pd.Timedelta("6h")).outcomes[-1].seq == 26
    with connect("ld_owner", stage) as s, connect("ld_owner", live) as v:
        v.execute("DELETE FROM app_dev.v_ai_readings WHERE measured_at = (SELECT max(measured_at) FROM app_dev.v_ai_readings)")
        assert len(problems(s, v, c.id, since)) == 2               # readings differ, and live went further
        with pytest.raises(RuntimeError):
            publish(s, v, c.id, since)


def test_rewind_takes_live_back_and_keeps_counting(two_dbs, monkeypatch):
    live, stage = two_dbs
    c = Company(days=14, seed=6)
    c.load()
    drive(c.id, DAY0 + 9 * D, DAY0 + 10 * D)                       # 5 marks
    with connect("ld_owner", "postgres", autocommit=True) as con:
        con.execute(f'CREATE DATABASE "{stage}" TEMPLATE "{live}"')
    since = DAY0 + 10 * D + pd.Timedelta("6h")
    rest = since, DAY0 + 11 * D
    drive(c.id, *rest)                                             # 4 marks, dropped
    with connect("ld_owner", stage) as s, connect("ld_owner", live) as v:
        first = v.execute(SERIES).fetchall()
        assert any("tới" in p for p in problems(s, v, c.id, str(since)))      # not taken for a finished replay
        assert publish(s, v, c.id, str(since), rewind=True)["runs"] == 0
        v.commit()
        assert v.execute(SERIES).fetchall() == s.execute(SERIES).fetchall() != first
    out = drive(c.id, *rest).outcomes
    assert [o.seq for o in out] == [10, 11, 12, 13]
    with connect() as con:
        assert con.execute(SERIES).fetchall() == first
