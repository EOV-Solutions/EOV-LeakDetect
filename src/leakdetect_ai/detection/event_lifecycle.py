"""Event lifecycle per DMA (contract §5.1, §6.2–6.8): from this run's evidence and the latest version of each
event, decide which new versions to write. Pure: no DB access; the pipeline loads inputs and writes outputs."""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from leakdetect_ai.detection.data_quality import Fault
from leakdetect_ai.detection.event_rules import Trigger, day15_triggers, night_opening, night_trend

FRAME = pd.Timedelta("15min")
OPEN = ("ONGOING", "CLOSE_SUGGESTED")
IMMEDIATE = ("kind", "status", "urgent", "trend", "stream", "detected_by", "confidence", "confidence_reasons",
             "severity_reasons", "op_log_overlap", "meter_codes", "data_basis")
NUMBERS = ("excess_m3h", "lost_m3", "started_at_est", "note")
AUTO_NOTES = ("Lưu lượng ban đêm cao", "Lưu lượng cao hơn", "Lưu lượng hiện không cao",
              "Lưu lượng đêm cao", "Lưu lượng 15 phút cao")          # the last two: wording before rules2
FAULT_VI = {"GAP": "mất tín hiệu", "STUCK": "gửi số không đổi", "NEGATIVE": "gửi số âm",
            "ZERO": "báo lưu lượng về 0 bất thường", "SPIKE": "có số tăng vọt nhất thời", "P_ALONE": "có cảm biến áp lực lỗi"}
RETRACT_DATA = "Rút lại: bất thường do số đo lỗi, số về muộn hoặc áp lực giảm do nguồn cấp"


@dataclass
class DmaInput:
    dma_id: str
    meters: list[str]                    # meters of the DMA (detection series inputs)
    frames: pd.DataFrame                 # detection series, eval window (series_engine frames)
    nights: pd.DataFrame                 # detection series, eval nights
    hist15: pd.DataFrame                 # detection series: stored rows before the window + frames (value, normal, upper, sigma)
    histN: pd.DataFrame                  # same for nights (eval_value or value, normal, upper, sigma)
    pressure: list[pd.DataFrame]         # pressure frames of the DMA's meters
    night_values: pd.DataFrame           # every night: value, eval_ok, learn_ok (night rule)
    inlet_pressure: list[pd.DataFrame]   # pressure frames of the inlet meters, with `common` (network-wide low)
    supply: list[tuple]                  # supply-pressure losses of the DMA's network: (start, end, ongoing)
    faults: list[Fault]
    oplogs: pd.DataFrame                 # latest version per op log of this DMA (incl. cancelled)
    closures: pd.DataFrame               # this DMA's closures
    events: list[dict]                   # latest version of each event of this DMA
    reasons_seen: dict[str, set] = field(default_factory=dict)
    merged_refs: set = field(default_factory=set)          # event codes already merged into an open LEAK
    late_data: bool = False
    state: dict[str, dict] = field(default_factory=dict)   # event_code → working memory (ai.event_state)


def _fmt(x: float) -> str:
    return f"{x:.1f}".replace(".", ",")


def _ranges(ol: pd.DataFrame) -> list[tuple]:
    a = ol[~ol["cancelled"].astype(bool)] if len(ol) else ol
    return [(r.start_at, r.end_at, r.op_log_id) for r in a.itertuples()]


def _covered(idx: pd.DatetimeIndex, ranges) -> np.ndarray:
    m = np.zeros(len(idx), dtype=bool)
    for a, b, _ in ranges:
        m |= (idx >= a) & (idx < b)
    return m


class Lifecycle:
    def __init__(self, d: DmaInput, as_of: pd.Timestamp, data_until: pd.Timestamp, params: dict, new_code):
        self.d, self.as_of, self.data_until, self.p = d, as_of, data_until, params
        self.ep, self.lp = params["events"], params["lifecycle"]
        self.state = {k: dict(v) for k, v in d.state.items()}
        self.nh = params["night"]["start_hour"]
        self.new_code = new_code
        self.out: list[tuple[dict, str]] = []
        self.cur = {e["event_code"]: dict(e) for e in d.events}
        self.ops = _ranges(d.oplogs)

    # ---------- helpers ----------
    def emit(self, snap: dict, reason: str) -> None:
        snap["changed_at"] = self.as_of
        self.cur[snap["event_code"]] = snap
        self.out.append((dict(snap), reason))

    def leaks(self, statuses=OPEN) -> list[dict]:
        return sorted([e for e in self.cur.values() if e["kind"] == "LEAK" and e["status"] in statuses],
                      key=lambda e: e["started_at_est"])

    def horizon(self) -> pd.Timestamp | None:
        ends = [e["ended_at"] for e in self.cur.values() if e["kind"] == "LEAK" and e["status"] == "ENDED"
                and e["ended_at"] is not None]
        return max(ends) if ends else None

    def triggers(self, after=None, open_leak: dict | None = None) -> list[Trigger]:
        """15-min stretches, plus the night rule for the nights of the recheck window. With an open leak the night
        rule only runs until it has fired once: its baseline is then frozen in the event's state."""
        t = day15_triggers(self.d.frames, after, self.p["day15_rule"]["k"])
        if open_leak is None or "B" not in self.state.get(open_leak["event_code"], {}):
            nv = self.d.night_values
            x = nv["value"][nv["eval_ok"] & nv["learn_ok"]]
            nh = pd.Timedelta(hours=self.nh)
            first = self.d.frames.index[0].normalize()
            for D in x.index[x.index >= first]:
                if after is not None and D + nh <= after:
                    continue
                o = night_opening(x, D, self.p["night_rule"], open_leak["started_at_est"] if open_leak else None)
                if o is not None:
                    t.append(Trigger("NIGHT_MW", "NIGHT", max(o.start + nh, after or o.start), D + nh, D + nh, o))
                    break
        return sorted(t, key=lambda x: x.fired_ts)

    def _nights_since(self, since: pd.Timestamp) -> pd.Series:
        x = self.d.histN["eval_value"].dropna()
        return x[x.index + pd.Timedelta(hours=self.nh) >= since]

    def _remember(self, code: str, o) -> None:
        self.state[code] = {**self.state.get(code, {}), "B": o.B, "sigma": o.sigma, "E": o.E, "p": o.p,
                            "opened_night": o.night.isoformat()}

    def oplog_ids_overlapping(self, a, b) -> list[str]:
        return sorted({i for s, e, i in self.ops if s < b and e > a})

    # ---------- run ----------
    def run(self) -> list[tuple[dict, str]]:
        self.closures()
        self.retract_unretract()
        self.explained_and_triggers()
        self.progress_open_leak()
        self.data_errors()
        return self.out

    def closures(self) -> None:
        c = self.d.closures
        for r in c.itertuples() if len(c) else []:
            codes = set(r.event_codes or [])
            for e in list(self.cur.values()):
                if e["event_code"] not in codes or e["status"] not in OPEN:
                    continue
                if pd.notna(r.closed_at):
                    s = dict(e, status="ENDED", ended_at=r.closed_at)
                    self.emit(s, "ENDED_BY_CLOSURE")
                elif pd.notna(r.repaired_at) and e["kind"] == "LEAK" \
                        and "NOT_REDUCED_AFTER_REPAIR" not in self.d.reasons_seen.get(e["event_code"], set()):
                    k, st = self.lp["not_reduced_nights"], self.state.get(e["event_code"], {})
                    if "B" in st:
                        after = self._nights_since(r.repaired_at).iloc[:k]
                        high = after > st["B"] + self.lp["resume_frac"] * st["E"]
                    else:
                        n = self.d.histN
                        high = n["above"][(n.index + pd.Timedelta(hours=self.nh) > r.repaired_at) & n["evaluable"]].iloc[:k]
                    if len(high) >= k and high.astype(bool).all():
                        s = dict(e, note=f"Đã sửa lúc {r.repaired_at:%H:%M %d/%m} nhưng lưu lượng ban đêm chưa giảm về mức trước đó")
                        self.emit(s, "NOT_REDUCED_AFTER_REPAIR")
                        self.d.reasons_seen.setdefault(e["event_code"], set()).add("NOT_REDUCED_AFTER_REPAIR")

    def _evidence_outside_ops(self, e: dict) -> bool:
        """Is there still leak evidence for e once frames covered by (current) op logs are left out?"""
        h = self.d.hist15
        h = h[h.index >= e["started_at_est"]].copy()
        h["evaluable"] = ~_covered(h.index, self.ops) & h["evaluable"].astype(bool)
        if day15_triggers(h, None, self.p["day15_rule"]["k"]):
            return True
        st = self.state.get(e["event_code"], {})
        if "B" not in st:
            return False
        x = self._nights_since(e["started_at_est"])
        nidx = x.index + pd.Timedelta(hours=self.nh)
        x = x[~_covered(nidx, self.ops) & ~_covered(nidx + pd.Timedelta(hours=3), self.ops)]
        return len(x) > 0 and float(x.median()) > st["B"] + self.lp["resume_frac"] * st["E"]

    def retract_unretract(self) -> None:
        for e in self.leaks():
            newer = [i for s, en, i in self.ops if s < self.as_of and en > e["started_at_est"]
                     and self._known_at(i) > e["changed_at"]]
            if newer and not self._evidence_outside_ops(e):
                ids = self.oplog_ids_overlapping(e["started_at_est"], self.as_of)
                s = dict(e, status="RETRACTED", retracted_at=self.as_of, op_log_overlap=ids,
                         note="Rút lại: bất thường nằm trọn trong giờ thao tác ghi ở nhật ký vận hành")
                self.emit(s, "RETRACTED")
        # a 15-min leak still inside the recheck window whose evidence is gone (late data, a fault, a supply loss)
        for e in self.leaks():
            if e["stream"] == "DAY15" and e["started_at_est"] >= self.d.frames.index[0] + self.lp["quiet_frames"] * FRAME \
                    and not [t for t in day15_triggers(self.d.frames, None, self.p["day15_rule"]["k"])
                             if t.last_ts >= e["started_at_est"]]:
                self.emit(dict(e, status="RETRACTED", retracted_at=self.as_of, note=RETRACT_DATA), "RETRACTED")
        cancelled = set(self.d.oplogs.loc[self.d.oplogs["cancelled"].astype(bool), "op_log_id"]) if len(self.d.oplogs) else set()
        for e in [x for x in self.cur.values() if x["kind"] == "LEAK" and x["status"] == "RETRACTED"]:
            ids = set(e["op_log_overlap"] or [])
            if not ids or not ids <= cancelled:
                continue
            open_ = self.leaks()
            if open_:
                o = open_[0]
                if e["event_code"] not in self.d.merged_refs:
                    self.emit(dict(o, note=f"Gộp bất thường của {e['event_code']} (nhật ký vận hành đã huỷ)"), "MERGED")
                    self.d.merged_refs.add(e["event_code"])
                continue
            s = dict(e, status="ONGOING", retracted_at=None, op_log_overlap=[],
                     note="Nghi rò rỉ trở lại: nhật ký vận hành trùng giờ đã bị huỷ")
            self.emit(s, "UNRETRACTED")

    def _known_at(self, op_id: str) -> pd.Timestamp:
        """When the AI could first use this op log version: recorded, and its start reached (§3.3)."""
        r = self.d.oplogs[self.d.oplogs["op_log_id"] == op_id]
        return max(r["recorded_at"].max(), r["start_at"].min()) if len(r) else pd.Timestamp.min

    # ---------- EXPLAINED, NEW / TYPE_TO_LEAK / MERGED ----------
    def explained_and_triggers(self) -> None:
        d, f = self.d, self.d.frames
        tail = self.ep["explained_tail_frames"] * FRAME
        anomalous = f["anomaly"].astype(bool).copy()
        for pf in d.pressure:
            anomalous |= pf["anomaly"].reindex(f.index, fill_value=False).astype(bool)
        expl = {i: e for e in self.cur.values() if e["kind"] == "EXPLAINED" for i in (e["op_log_overlap"] or [])}
        known_ops = {i for e in self.cur.values() for i in (e["op_log_overlap"] or [])}
        for r in d.oplogs.itertuples() if len(d.oplogs) else []:
            e = expl.get(r.op_log_id)
            if r.cancelled:
                if e and e["status"] in OPEN:
                    self.emit(dict(e, status="RETRACTED", retracted_at=self.as_of, note="Nhật ký vận hành đã huỷ"),
                              "RETRACTED")
                continue
            hit = anomalous[(f.index >= r.start_at) & (f.index < r.end_at)]
            hit = hit[hit]
            if r.op_log_id not in known_ops and len(hit) >= self.ep["explained_min_frames"]:
                dev = (f["value"] - f["normal"])[hit.index]
                snap = self.base_snapshot(hit.index[0], "DAY15", ["OPLOG_EXPLAINED"], kind="EXPLAINED")
                snap.update(op_log_overlap=[r.op_log_id], excess_m3h=_round(dev.mean()),
                            confidence="LOW", confidence_reasons=["OPS_LOG_OVERLAP"],
                            note=f"Bất thường trong giờ thao tác \"{r.op_type}\" {r.start_at:%H:%M %d/%m}–{r.end_at:%H:%M %d/%m}")
                self.emit(snap, "NEW")
                known_ops.add(r.op_log_id)

        self.supply_losses()
        open_now = self.leaks()
        trig = self.triggers(after=self.horizon(), open_leak=open_now[0] if open_now else None)

        def near(t):
            return [e for e in self.cur.values() if e["kind"] == "EXPLAINED" and e["status"] == "ONGOING"
                    and self._op_end(e) is not None and self._op_start(e) <= t.first_ts <= self._op_end(e) + tail]

        if not self.leaks() and trig:
            t = trig[0]
            ne = near(t)
            if ne:
                e = ne[0]
                s = dict(e, kind="LEAK", stream=t.stream, detected_by=sorted(set(e["detected_by"]) | {t.rule}),
                         severity_reasons=sorted(set(e["severity_reasons"]) | {"AFTER_OPERATION"}),
                         note="Bắt đầu cùng lúc với thao tác nhưng không trở về bình thường")
                if t.opening:
                    self._remember(e["event_code"], t.opening)
                self.emit(self.refresh(s, [t]), "TYPE_TO_LEAK")
            else:
                s = self.base_snapshot(t.first_ts, t.stream, [t.rule])
                if t.opening:
                    self._remember(s["event_code"], t.opening)
                if self.oplog_ids_overlapping(t.first_ts - pd.Timedelta(hours=self.ep["group_hours"]), t.first_ts + FRAME):
                    s["severity_reasons"] = ["AFTER_OPERATION"]
                self.emit(self.refresh(s, [t]), "NEW")
        elif self.leaks():
            self.add_evidence(self.leaks()[0], trig)
        open_ = self.leaks()
        if open_:
            for t in trig:
                o = self.cur[open_[0]["event_code"]]
                for e in near(t):
                    oid = e["op_log_overlap"][0]
                    if oid not in (o["op_log_overlap"] or []):
                        self.emit(dict(o, op_log_overlap=sorted(set(o["op_log_overlap"] or []) | {oid}),
                                       note=f"Gộp bất thường kéo dài sau thao tác của {e['event_code']}"), "MERGED")
        # EXPLAINED ends once the operation is over and the series is back in band for `tail`
        for e in [x for x in self.cur.values() if x["kind"] == "EXPLAINED" and x["status"] == "ONGOING"]:
            end = self._op_end(e)
            if end is None or self.data_until + FRAME < end + tail:
                continue
            if not anomalous[anomalous.index > self.data_until - tail].any():
                after = anomalous[(anomalous.index >= end) & anomalous]
                ended = (after.index.max() + FRAME) if len(after) else end
                self.emit(dict(e, status="ENDED", ended_at=ended), "ENDED")

    def supply_losses(self) -> None:
        """Network-wide pressure loss → EXPLAINED, unless an op log already explains the same hours."""
        for a, b, ongoing in self.d.supply:
            if b <= self.d.frames.index[0]:
                continue
            same = [e for e in self.cur.values() if e["kind"] == "EXPLAINED" and "SUPPLY_PRESSURE" in e["detected_by"]
                    and e["status"] != "RETRACTED" and e["started_at_est"] < b and (e["ended_at"] or self.as_of) > a]
            if same:
                e = same[0]
                if e["status"] == "ONGOING" and not ongoing:
                    self.emit(dict(e, status="ENDED", ended_at=b), "ENDED")
                continue
            if self.oplog_ids_overlapping(a, b):
                continue
            s = self.base_snapshot(a, "DAY15", ["SUPPLY_PRESSURE"], kind="EXPLAINED")
            s.update(note=f"Áp lực giảm ở nhiều đồng hồ tổng cùng lúc, từ {a:%H:%M %d/%m}. Nhiều khả năng do nguồn cấp, "
                          "không tính là nghi rò rỉ")
            if not ongoing:
                s.update(status="ENDED", ended_at=b)
            self.emit(s, "NEW")

    def _op_start(self, e: dict):
        ids = e["op_log_overlap"] or []
        r = self.d.oplogs[self.d.oplogs["op_log_id"].isin(ids)] if len(self.d.oplogs) else self.d.oplogs
        return r["start_at"].min() if len(r) else None

    def _op_end(self, e: dict):
        ids = e["op_log_overlap"] or []
        r = self.d.oplogs[self.d.oplogs["op_log_id"].isin(ids)] if len(self.d.oplogs) else self.d.oplogs
        return r["end_at"].max() if len(r) else None

    def add_evidence(self, o: dict, trig: list[Trigger]) -> None:
        mine = [t for t in trig if t.last_ts >= o["started_at_est"]]
        if not mine:
            return
        for t in mine:
            if t.opening and "B" not in self.state.get(o["event_code"], {}):
                self._remember(o["event_code"], t.opening)
        s = dict(o)
        if o["status"] == "CLOSE_SUGGESTED" and any(t.fired_ts > o["close_suggested_at"] or
                                                    t.last_ts > o["close_suggested_at"] for t in mine):
            s.update(status="ONGOING", close_suggested_at=None)
            s = self.refresh(s, mine)
            s["note"] = "Lưu lượng tăng trở lại sau khi đề xuất đóng"
            self.emit(s, "RESUMED")
            return
        s = self.refresh(s, mine)
        self.cur[o["event_code"]] = s       # numbers/evidence: written by progress_open_leak via diff

    # ---------- status progression and numbers ----------
    def progress_open_leak(self) -> None:
        for e in self.leaks():
            prev = self._last_written(e["event_code"])
            s = self.refresh(dict(e), [])
            st = self.state.get(e["event_code"], {})
            recent = self.d.frames[self.d.frames.index > self.data_until - self.lp["quiet_frames"] * FRAME]
            quiet15 = recent["value"].notna().any() and not (recent["above"] & recent["evaluable"]).any()
            reason = self._close_by_nights(s, st, quiet15) if "B" in st else self._close_day15_only(s, quiet15)
            if reason:
                self.emit(s, reason)
                continue
            reason = self.diff_reason(prev, s)
            if reason:
                self.emit(s, reason)
            else:
                self.cur[e["event_code"]] = prev     # keep the written version as the baseline

    def _close_by_nights(self, s: dict, st: dict, quiet15: bool) -> str | None:
        """Frozen B, E of the opening: median of the last nights against B + frac·E (bước 3.4, med3_q)."""
        lp = self.lp
        low, high = st["B"] + lp["close_frac"] * st["E"], st["B"] + lp["resume_frac"] * st["E"]
        x = self._nights_since(s["started_at_est"] - pd.Timedelta(days=lp["median_nights"]))
        med = x.rolling(lp["median_nights"]).median()
        code = s["event_code"]
        if s["status"] == "ONGOING":
            k = lp["suggest_nights"]
            last = med[med.index > pd.Timestamp(st.get("resumed_night", st["opened_night"]))].iloc[-k:]
            if len(last) == k and (last <= low).all() and quiet15:
                s.update(status="CLOSE_SUGGESTED", close_suggested_at=self.as_of,
                         note="Lưu lượng ban đêm đã giảm gần hết phần đã tăng")
                self.state[code] = {**st, "suggest_night": last.index[-1].isoformat()}
                return "CLOSE_SUGGESTED"
            return None
        after = med[med.index > pd.Timestamp(st.get("suggest_night", st["opened_night"]))]
        if len(after) and after.iloc[-1] > high:
            s.update(status="ONGOING", close_suggested_at=None, note="Lưu lượng ban đêm tăng trở lại sau khi đề xuất đóng")
            self.state[code] = {**st, "resumed_night": after.index[-1].isoformat()}
            return "RESUMED"
        if len(after) >= lp["end_after_nights"] and float(x.iloc[-lp["end_median_nights"]:].median()) <= low:
            s.update(status="ENDED", ended_at=self.as_of,
                     note=f"Lưu lượng ban đêm đã về mức trước đó {lp['end_median_nights']} đêm")
            return "ENDED"
        return None

    def _close_day15_only(self, s: dict, quiet15: bool) -> str | None:
        """Seen by the 15-min stream only: frames back in band, then the next night(s) in the band too."""
        n = self.d.histN
        nh = pd.Timedelta(hours=self.nh)
        n = n[(n.index + nh >= s["started_at_est"]) & n["evaluable"].astype(bool)]
        up = n["above"].astype(bool)
        last_bad = max([s["started_at_est"]] + [D + pd.Timedelta(hours=self.p["night"]["end_hour"]) for D in n.index[up]]
                       + [t.last_ts + FRAME for t in day15_triggers(self.d.hist15, s["started_at_est"] - FRAME,
                                                                     self.p["day15_rule"]["k"])])
        good = int(((n.index + nh >= last_bad) & ~up).sum())
        if s["status"] == "ONGOING" and good >= self.lp["day15_only_nights"] and quiet15:
            s.update(status="CLOSE_SUGGESTED", close_suggested_at=self.as_of,
                     note="Lưu lượng đã trở về khoảng bình thường")
            return "CLOSE_SUGGESTED"
        if s["status"] == "CLOSE_SUGGESTED" and good >= self.lp["day15_only_end_nights"]:
            s.update(status="ENDED", ended_at=self.as_of, note=f"Lưu lượng bình thường {good} đêm liên tục")
            return "ENDED"
        return None

    def _last_written(self, code: str) -> dict:
        for snap, _ in reversed(self.out):
            if snap["event_code"] == code:
                return snap
        return next(e for e in self.d.events if e["event_code"] == code) if any(
            e["event_code"] == code for e in self.d.events) else self.cur[code]

    def diff_reason(self, prev: dict, s: dict) -> str | None:
        if any(_norm(prev.get(k)) != _norm(s.get(k)) for k in IMMEDIATE):
            return "URGENT" if s["urgent"] and not prev.get("urgent") else ("LATE_DATA" if self.d.late_data else "UPDATE")
        if any(_norm(prev.get(k)) != _norm(s.get(k)) for k in NUMBERS):
            if self.as_of - prev["changed_at"] >= pd.Timedelta(minutes=self.ep["numbers_min_minutes"]):
                return "LATE_DATA" if self.d.late_data else "UPDATE"
        return None

    # ---------- snapshots ----------
    def base_snapshot(self, start, stream, rules, kind="LEAK") -> dict:
        return {"event_code": self.new_code(), "dma_id": self.d.dma_id, "meter_codes": sorted(self.d.meters),
                "kind": kind, "stream": stream, "status": "ONGOING", "started_at_est": start,
                "detected_at": self.as_of, "close_suggested_at": None, "ended_at": None, "retracted_at": None,
                "excess_m3h": None, "lost_m3": None, "trend": "STABLE", "urgent": False, "severity_reasons": [],
                "confidence": "MEDIUM", "confidence_reasons": [], "detected_by": sorted(rules), "op_log_overlap": [],
                "note": None, "data_basis": "FULL", "changed_at": self.as_of}

    def refresh(self, s: dict, new_trig: list[Trigger]) -> dict:
        """Recompute evidence and numbers of a LEAK snapshot (severity §6.7, confidence §6.8)."""
        ep = self.ep
        streams = {"NIGHT", "DAY15"} if s["stream"] == "BOTH" else {s["stream"]}
        streams |= {t.stream for t in new_trig}
        s["stream"] = "BOTH" if len(streams) == 2 else streams.pop()
        s["detected_by"] = sorted(set(s["detected_by"]) | {t.rule for t in new_trig})
        start = s["started_at_est"]
        h = self.d.hist15[self.d.hist15.index >= start]
        dev = (h["value"] - h["normal"]).dropna()
        st = self.state.get(s["event_code"], {})
        x = self._nights_since(start) if "B" in st else pd.Series(dtype=float)
        closing = s["status"] == "CLOSE_SUGGESTED"
        if len(x):
            s["excess_m3h"] = _round(float((x.iloc[-self.lp["median_nights"]:] if closing else x).median()) - st["B"])
            s["trend"] = night_trend(x.to_numpy(), st["sigma"], st["E"], self.lp["trend"])
            if not closing:                 # excess × hours since the start; stops growing once closing
                hours = (self.data_until + FRAME - start) / pd.Timedelta("1h")
                s["lost_m3"] = _round(max(0.0, s["excess_m3h"]) * hours, 1)
        elif len(dev) and not closing:
            s["excess_m3h"] = _round(dev.iloc[-4:].mean())
            last = [t.last_ts for t in day15_triggers(h, None, self.p["day15_rule"]["k"])]
            if last:                        # what flowed above normal up to the end of the last high stretch
                s["lost_m3"] = _round(max(0.0, float(dev[:last[-1]].sum()) * 0.25), 1)
        s["data_basis"] = "PARTIAL" if len(h) and h["value"].isna().mean() > ep["partial_data_frac"] else "FULL"
        sev = set(s["severity_reasons"])
        if "B" in st:
            sev.add("PERSISTENT")           # the night rule needs several nights to fire
        if s["stream"] == "BOTH":
            sev.add("BOTH_STREAMS")
        for t in new_trig:
            if t.stream == "DAY15":
                sev |= self.day15_severity(t)
                if self.urgent(t):
                    sev.add("PRESSURE_DROP")
                    s["urgent"] = True
                    s["detected_by"] = sorted(set(s["detected_by"]) | {"URGENT_PRESSURE"})
        if self._recent_repair(start):
            sev.add("RECENT_REPAIR")
        s["severity_reasons"] = sorted(sev)
        s["op_log_overlap"] = sorted(set(s["op_log_overlap"] or []) |
                                     set(self.oplog_ids_overlapping(start, self.data_until + FRAME)))
        cr = []
        if s["data_basis"] == "PARTIAL":
            cr.append("PARTIAL_DATA")
        if s["op_log_overlap"]:
            cr.append("OPS_LOG_OVERLAP")
        s["confidence_reasons"] = cr
        s["confidence"] = "LOW" if cr else ("HIGH" if len(set(s["detected_by"]) - {"OPLOG_EXPLAINED"}) >= 2 else "MEDIUM")
        if s["excess_m3h"] is not None and s["status"] == "ONGOING" and \
                (s.get("note") is None or s["note"].startswith(AUTO_NOTES)):
            night = s["stream"] in ("NIGHT", "BOTH")
            since = f"đêm {start:%d/%m}" if night else f"{start:%H:%M %d/%m}"
            if s["excess_m3h"] > 0:
                what = "Lưu lượng ban đêm" if night else "Lưu lượng"
                s["note"] = f"{what} cao hơn mức bình thường {_fmt(s['excess_m3h'])} m³/h, từ {since}"
            else:
                s["note"] = f"Lưu lượng hiện không cao hơn mức bình thường. Nghi rò rỉ từ {since}, chờ số của đêm tới"
        return s

    def day15_severity(self, t: Trigger) -> set:
        f = self.d.frames
        w = f[(f.index >= t.first_ts) & (f.index <= t.fired_ts)]
        before = f[(f.index < t.first_ts) & (f.index >= t.first_ts - self.lp["quiet_frames"] * FRAME)]
        nm = w["normal"].abs().mean()
        abrupt = len(w) and nm > 0 and (w["value"] - w["normal"]).mean() >= self.ep["abrupt_excess_frac"] * nm \
            and int(before["above"].sum()) <= 1
        return {"ABRUPT_STEP"} if abrupt else set()

    def urgent(self, t: Trigger) -> bool:
        """URGENT_PRESSURE (bước 3.2): while the 15-min rule holds, an inlet's own pressure is low in ≥ 2 of the last
        4 frames and the low pressure is not network-wide."""
        for pf in self.d.inlet_pressure:
            low = pf["low"].astype(int).rolling(4, min_periods=1).sum() >= self.p["day15_rule"]["pressure_min_of_4"]
            hold = (pf.index >= t.fired_ts) & (pf.index <= t.last_ts)
            if (low & ~pf["common"] & hold).any():
                return True
        return False

    def _recent_repair(self, start) -> bool:
        c = self.d.closures
        if not len(c):
            return False
        r = c["repaired_at"].dropna()
        return bool(((r < start) & (r >= start - pd.Timedelta(days=self.ep["recent_repair_days"]))).any())

    # ---------- DATA_ERROR ----------
    def data_errors(self) -> None:
        des = [e for e in self.cur.values() if e["kind"] == "DATA_ERROR"]
        seen = set()
        for flt in self.d.faults:
            same = [e for e in des if e["meter_codes"] == [flt.meter_code] and
                    self.state.get(e["event_code"], {}).get("quantity", "flow") == flt.quantity and
                    (e["started_at_est"] == flt.start or (e["status"] in OPEN and e["started_at_est"] < flt.end
                                                          and (e["ended_at"] or self.as_of) >= flt.start))]
            if same:
                e = same[0]
                seen.add(e["event_code"])
                if e["status"] in OPEN and not flt.ongoing:
                    self.emit(dict(e, status="ENDED", ended_at=flt.end), "ENDED")
                continue
            s = self.base_snapshot(flt.start, "DAY15", ["DATA_RULE"], kind="DATA_ERROR")
            s.update(meter_codes=[flt.meter_code], confidence="MEDIUM",
                     note=f"Đồng hồ tổng {flt.meter_code} {FAULT_VI[flt.kind]} từ {flt.start:%H:%M %d/%m}")
            if not flt.ongoing:
                s.update(status="ENDED", ended_at=flt.end)
            self.state[s["event_code"]] = {"quantity": flt.quantity}
            self.emit(s, "NEW")
            seen.add(s["event_code"])
        for e in des:
            if e["status"] in OPEN and e["event_code"] not in seen:
                self.emit(dict(e, status="ENDED", ended_at=self.as_of), "ENDED")


def _round(x, nd=2):
    return None if x is None or pd.isna(x) else round(float(x), nd)


def _norm(v):
    if isinstance(v, (list, tuple, set)):
        return tuple(sorted(v))
    if isinstance(v, float):
        return round(v, 2)
    if isinstance(v, pd.Timestamp):
        return v.to_pydatetime().replace(tzinfo=None)
    if hasattr(v, "tzinfo") and getattr(v, "tzinfo", None) is not None:
        return pd.Timestamp(v).tz_convert("Asia/Ho_Chi_Minh").tz_localize(None).to_pydatetime()
    return v
