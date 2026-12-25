"""Tests run against a throwaway database (leakdetect_test) on the local Postgres; the user's DB is untouched."""
import os
import uuid

import numpy as np
import pandas as pd
import pytest

TEST_DB = os.environ.get("AI_TEST_DB", "leakdetect_test")      # another name per process to run files side by side
os.environ["AI_DB_NAME"] = TEST_DB
os.environ["AI_APP_SCHEMA"] = "app_dev"
os.environ["BE_RUN_FINISHED_URL"] = ""
os.environ["AI_API_KEY"] = "test-key"
os.environ["AI_NORMAL_15M"] = ""

from leakdetect_ai import admin  # noqa: E402
from leakdetect_ai.db import connect  # noqa: E402
from leakdetect_ai.vn_time import aware  # noqa: E402

DAY0 = pd.Timestamp("2026-03-02")    # a Monday


@pytest.fixture(scope="session", autouse=True)
def test_db():
    admin.create_db(TEST_DB)
    yield
    if not os.environ.get("KEEP_TEST_DB"):
        admin.drop_db(TEST_DB)


def profile(ts: pd.DatetimeIndex) -> np.ndarray:
    """Synthetic demand: night ~5, day peaks ~15 m³/h."""
    h = ts.hour + ts.minute / 60
    return np.asarray(10 - 5 * np.cos(2 * np.pi * (h - 2) / 24), dtype=float)


class Company:
    """A synthetic company in app_dev: DMA D1 = meter M1 (inlet); DMA D2 = M2 in − M3 out."""

    def __init__(self, days: int = 30, seed: int = 0):
        self.id = str(uuid.uuid4())
        self.d1, self.d2 = str(uuid.uuid4()), str(uuid.uuid4())
        self.idx = pd.date_range(DAY0, DAY0 + pd.Timedelta(days=days) - pd.Timedelta("15min"), freq="15min")
        rng = np.random.default_rng(seed)
        base = profile(self.idx)
        self.flow = {"M1": base + rng.normal(0, 0.15, len(base)),
                     "M2": 2 * base + rng.normal(0, 0.2, len(base)),
                     "M3": base + rng.normal(0, 0.15, len(base))}
        self.pressure = {m: 25 + rng.normal(0, 0.2, len(base)) for m in self.flow}
        with connect() as con:
            for m, dma, sign in (("M1", self.d1, 1), ("M2", self.d2, 1), ("M3", self.d2, -1)):
                con.execute("INSERT INTO app_dev.v_ai_meter_dma (company_id, meter_code, dma_id, dma_name, sign,"
                            " valid_from) VALUES (%s,%s,%s,%s,%s,%s)",
                            (self.id, m, dma, "D1" if dma == self.d1 else "D2", sign, aware(DAY0 - pd.Timedelta("60D"))))

    def add_flow(self, meter: str, start, end, delta: float) -> None:
        sel = (self.idx >= pd.Timestamp(start)) & (self.idx < pd.Timestamp(end))
        self.flow[meter][sel] += delta

    def load(self, until=None, lag="20min") -> None:
        """Write readings (received_at = frame + lag) for frames up to `until`."""
        rows = []
        for m in self.flow:
            for i, t in enumerate(self.idx):
                if until is not None and t > pd.Timestamp(until):
                    break
                rows.append((self.id, m, aware(t), float(self.flow[m][i]), None, float(self.pressure[m][i]),
                             aware(t + pd.Timedelta(lag)), "test"))
        with connect() as con, con.cursor() as cur:
            with cur.copy("COPY app_dev.v_ai_readings (company_id, meter_code, measured_at, flow_m3h, flow_rev_m3h,"
                          " pressure, received_at, source) FROM STDIN") as cp:
                for r in rows:
                    cp.write_row(r)

    def op_log(self, op_id, version, dma, start, end, recorded, cancelled=False, op_type="Súc xả") -> None:
        with connect() as con:
            con.execute("INSERT INTO app_dev.v_ai_op_logs (company_id, op_log_id, version, dma_id, op_type, start_at,"
                        " end_at, recorded_at, cancelled) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                        (self.id, op_id, version, dma, op_type, aware(pd.Timestamp(start)), aware(pd.Timestamp(end)),
                         aware(pd.Timestamp(recorded)), cancelled))

    def closure(self, dma, codes, closed_at, reason, updated_at, repaired_at=None, while_open=False) -> None:
        with connect() as con:
            con.execute("INSERT INTO app_dev.v_ai_closures (company_id, alert_id, dma_id, event_codes, repaired_at,"
                        " closed_at, close_reason, closed_while_ai_open, updated_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                        (self.id, str(uuid.uuid4()), dma, codes, aware(repaired_at) if repaired_at else None,
                         aware(pd.Timestamp(closed_at)) if closed_at else None, reason, while_open,
                         aware(pd.Timestamp(updated_at))))


@pytest.fixture
def company():
    return Company


def versions(company_id: str, dma: str | None = None) -> list[dict]:
    with connect() as con:
        cur = con.execute("SELECT * FROM ai.event_version WHERE company_id = %s" +
                          (" AND dma_id = %s" if dma else "") + " ORDER BY changed_at, event_code, version",
                          (company_id, dma) if dma else (company_id,))
        cols = [d.name for d in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]
