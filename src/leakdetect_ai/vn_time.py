"""VN local time. Inside the pipeline timestamps are naive VN local; DB values are timestamptz."""
from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd

TZ = ZoneInfo("Asia/Ho_Chi_Minh")
FRAME = pd.Timedelta("15min")


def naive(t) -> pd.Timestamp:
    t = pd.Timestamp(t)
    return t.tz_convert(TZ).tz_localize(None) if t.tzinfo else t


def aware(t) -> datetime | None:
    if t is None or (not isinstance(t, datetime) and pd.isna(t)):
        return None
    t = pd.Timestamp(t)
    return (t.tz_convert(TZ) if t.tzinfo else t.tz_localize(TZ)).to_pydatetime()


def naive_col(s: pd.Series) -> pd.Series:
    return pd.to_datetime(s, utc=True).dt.tz_convert(TZ).dt.tz_localize(None)


def frame_floor(t) -> pd.Timestamp:
    return naive(t).floor("15min")
