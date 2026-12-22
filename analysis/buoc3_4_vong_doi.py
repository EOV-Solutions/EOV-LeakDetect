"""Bước 3.4 — vòng đời sự kiện nghi rò (luồng đêm): đóng đúng lúc, không đóng nhầm, số liệu sự kiện có đúng không.

Night simulator and the opening rule come from bước 3.1 (Mann–Whitney, last 7 nights vs the 28 before, α = 0.01).
At opening the baseline is FROZEN (contract 6.3): B = median of the 28 comparison nights, σ_B = max(1.4826·MAD, 3 % B),
excess at opening E = median(last 7) − B.

"Back to normal" for one night (definitions compared):
  band3   x ≤ B + 3 σ_B          band2   x ≤ B + 2 σ_B
  half    x ≤ B + 0.5 E          quarter x ≤ B + 0.25 E
  mix     x ≤ B + max(2 σ_B, 0.25 E)
  med3_q / med3_h / med5_q   median of the last 3 (5) nights ≤ B + 0.25 E (0.5 E)
E is re-estimated from the estimated start (CUSUM change point over the last 21 nights), not from the 7-night window.
Lifecycle (contract): ONGOING → CLOSE_SUGGESTED after 2 normal nights in a row → ENDED after 7 normal nights in a row
(counted from the first); an abnormal night in CLOSE_SUGGESTED → ONGOING (RESUMED).

Scenarios per DMA (5 DMAs with their own meter): a leak (step +10/20/30 % or ramp to +20 % over 14 nights) starts at
night s; after it is detected, it is repaired 3–15 nights later: fully, by half, or not at all.
  full    → % close suggested within 7 nights of the repair, nights to suggestion, % ended within 14 nights
  half    → % close suggested within 21 nights (wrong: half the leak remains)
  none    → % close suggested within 30 nights of detection (wrong)
  flapping: number of RESUMED per event
Event numbers at opening: excess error vs the true leak, started_at_est error (nights), trend (step should be STABLE,
ramp RISING; rule: Theil–Sen slope of the nights since the estimated start, × 7 > σ_B → RISING, < −σ_B → FALLING).
After ENDED (full repair), a new +15 % step starts 10 nights later; baseline policies for the next opening:
  restart  learn only from nights after the closure (contract text "học lại từ sau closed_at")
  skip     the 28 comparison nights = valid nights before the event + nights after the closure (event nights left out)
  → % of the new leak caught within 14 nights.

Input : reports/buoc2-1/doi_tuong.csv, du_bao_15p_<slug>.csv (via bước 3.1)
Output: reports/buoc3-4/  dong.csv (closing), so_lieu.csv (event numbers), ro_lai.csv (after closure)
Chosen: med3_q; after "REPAIRED" the skip policy (bước 3.4 doc).
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import kendalltau, norm

sys.path.insert(0, str(Path(__file__).parent))
from buoc3_1_luat_dem import IN, FLOOR, NightSimulator, night_values  # noqa: E402

OUT = IN.parent / "buoc3-4"
RNG = np.random.default_rng(34)
ALPHA, K7, W, MIN_W = 0.01, 7, 28, 7
N_SIM, BURN = 150, 60
CHOSEN = "med3_q"
DEFS = ("band3", "band2", "half", "quarter", "mix", "med3_q", "med3_h", "med5_q")


def mw_p(a: np.ndarray, b: np.ndarray) -> float:
    gt = (a[:, None] > b[None, :]).sum() + 0.5 * (a[:, None] == b[None, :]).sum()
    n1, n2 = len(a), len(b)
    return float(norm.sf((gt - n1 * n2 / 2 - 0.5) / np.sqrt(n1 * n2 * (n1 + n2 + 1) / 12)))


def sigma(b: np.ndarray) -> float:
    m = np.median(b)
    return max(1.4826 * np.median(np.abs(b - m)), FLOOR * abs(m))


def theil_sen(y: np.ndarray) -> float:
    t = np.arange(len(y))
    return float(np.median([(y[j] - y[i]) / (j - i) for i in range(len(y)) for j in range(i + 1, len(y))]))


def is_normal(x: np.ndarray, t: int, B: float, s: float, E: float, d: str) -> bool:
    """Single-night definitions look at night t; med* look at the median of the last 3 or 5 nights."""
    if d.startswith("med"):
        k = int(d[3])
        return float(np.median(x[t - k + 1:t + 1])) <= B + (0.25 if d.endswith("q") else 0.5) * E
    thr = {"band3": 3 * s, "band2": 2 * s, "half": 0.5 * E, "quarter": 0.25 * E, "mix": max(2 * s, 0.25 * E)}[d]
    return x[t] <= B + thr


def onset(x: np.ndarray, D: int, B: float, E0: float) -> int:
    """CUSUM change point: the night after the minimum of Σ (x − B − E0/2) over the last 21 nights."""
    lo = max(0, D - 20)
    c = np.cumsum(x[lo:D + 1] - (B + E0 / 2))
    i = int(np.argmin(np.concatenate([[0.0], c])))
    return min(lo + i, D)


def detect(x: np.ndarray, start: int, pool: list[int] | None = None) -> int | None:
    """First night ≥ start where the opening rule fires. `pool` (indices) restricts the 'before' nights."""
    for D in range(start, len(x)):
        a = x[D - K7 + 1:D + 1]
        before = [i for i in (pool if pool is not None else range(D - K7 - W + 1, D - K7 + 1)) if 0 <= i <= D - K7]
        b = x[before[-W:]]
        if len(b) >= MIN_W and mw_p(a, b) < ALPHA:
            return D
    return None


def lifecycle(x: np.ndarray, D: int, B: float, s: float, E: float, d: str, until: int) -> dict:
    """Run the event from opening night D to `until`; return the nights of the transitions.
    Single-night definitions: contract wording (2 normal nights → suggest, 7 → end, 1 abnormal → resume).
    med* definitions: suggest after the median condition holds 2 nights in a row; resume only when the median of the
    same nights is above B + 0.5 E (hysteresis); end when the median of the last 7 nights ≤ B + 0.25 E."""
    group = d.startswith("med")
    k = int(d[3]) if group else 1
    state, run, first_normal, out = "ONGOING", 0, None, {"suggest": [], "ended": None, "resumed": 0}
    for t in range(D + 1, min(until, len(x))):
        ok = is_normal(x, t, B, s, E, d)
        bad = (float(np.median(x[t - k + 1:t + 1])) > B + 0.5 * E) if group else not ok
        if ok:
            run += 1
            first_normal = t if run == 1 else first_normal
        else:
            run, first_normal = 0, None
        if state == "ONGOING" and run >= 2:
            state = "CLOSE_SUGGESTED"
            out["suggest"].append(t)
            since = t
        elif state == "CLOSE_SUGGESTED" and bad:
            state = "ONGOING"
            out["resumed"] += 1
        elif state == "CLOSE_SUGGESTED" and (
                (group and t - since >= 6 and float(np.median(x[t - 6:t + 1])) <= B + 0.25 * E) or (not group and run >= 7)):
            out["ended"] = t
            break
    return out


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    names = pd.read_csv(IN / "doi_tuong.csv")
    flows = names[(names.dai_luong == "flow") & ~names.doi_tuong.str.contains("44.1")]
    close_rows, num_rows, again_rows = [], [], []
    for _, t in flows.iterrows():
        f = pd.read_csv(IN / f"du_bao_15p_{t.slug}.csv", index_col=0, parse_dates=True)
        nv = night_values(f, t.dense_from)
        sim = NightSimulator(nv.trung_vi[nv.hop_le].to_numpy())
        name = t.doi_tuong.split(" (")[0].removeprefix("DMA ")
        print(name)
        for shape, size in (("bac", 10), ("bac", 20), ("bac", 30), ("doc", 20)):
            for repair in ("full", "half", "none"):
                for _ in range(N_SIM):
                    x0 = sim.draw(BURN + 120)
                    s0 = BURN + int(RNG.integers(0, 10))
                    leak = np.zeros(len(x0))
                    amp = size / 100 * sim.level
                    ramp = np.clip((np.arange(len(x0)) - s0 + 1) / 14, 0, 1) if shape == "doc" else (np.arange(len(x0)) >= s0)
                    leak = amp * ramp
                    x = x0 + leak
                    D = detect(x, s0)
                    if D is None or D > s0 + 30:
                        continue
                    before = x[D - K7 - W + 1:D - K7 + 1]
                    B, s = float(np.median(before)), sigma(before)
                    E0 = float(np.median(x[D - K7 + 1:D + 1]) - B)
                    st = onset(x, D, B, E0)
                    E = float(np.median(x[st:D + 1]) - B)          # excess from the estimated start, not the 7-night window
                    rep = D + int(RNG.integers(3, 16))
                    if repair != "none":
                        keep = 0.0 if repair == "full" else 0.5
                        x[rep:] = x0[rep:] + keep * leak[rep:]
                    # event numbers at opening
                    if repair == "full":
                        est_start = st
                        seg = x[st:D + 1]
                        slope = theil_sen(seg) * 7 if len(seg) >= 4 else 0.0   # trend only on nights since the start
                        # trend needs ≥ 5 nights, a significant Kendall τ (p < 0.05) and a change of ≥ max(σ_B, 0.25 E) per 7 nights
                        sig_t = len(seg) >= 5 and kendalltau(np.arange(len(seg)), seg).pvalue < 0.05
                        big = max(s, 0.25 * E)
                        trend = "RISING" if sig_t and slope > big else "FALLING" if sig_t and slope < -big else "STABLE"
                        num_rows.append({"dma": name, "dang": shape, "co_%": size, "do_tre_mo": D - s0,
                                         "du_thuc": float(leak[D]), "du_uoc": E, "du_uoc_7dem": E0,
                                         "sai_du_7dem_%": 100 * (E0 - leak[D]) / leak[D],
                                         "sai_du_%": 100 * (E - leak[D]) / leak[D],
                                         "sai_bat_dau_dem": est_start - s0, "xu_huong": trend})
                    for d in DEFS:
                        lc = lifecycle(x, D, B, s, E, d, rep + 40 if repair != "none" else D + 31)
                        sug = [n for n in lc["suggest"] if n >= rep] if repair != "none" else lc["suggest"]
                        early = [n for n in lc["suggest"] if n < rep] if repair != "none" else []
                        close_rows.append({"dma": name, "dang": shape, "co_%": size, "sua": repair, "dinh_nghia": d,
                                           "de_xuat_dong_truoc_khi_sua": bool(early),
                                           "de_xuat_dong_7_dem": bool([n for n in sug if n - rep < 7]) if repair == "full" else None,
                                           "dem_toi_de_xuat": (sug[0] - rep) if (repair == "full" and sug) else None,
                                           "ket_thuc_14_dem": bool(lc["ended"] is not None and lc["ended"] - rep < 14) if repair == "full" else None,
                                           "ket_thuc_nham": bool(lc["ended"] is not None) if repair != "full" else None,
                                           "dong_nham": bool(sug and ((repair == "half" and sug[0] - rep < 21) or repair == "none")),
                                           "mo_lai_resumed": lc["resumed"]})
                    # a new leak after the closure (full repair, chosen definitions only)
                    if repair == "full" and shape == "bac" and size == 20:
                        lc = lifecycle(x, D, B, s, E, CHOSEN, rep + 40)
                        if lc["ended"] is None:
                            continue
                        end = lc["ended"]
                        s2 = end + 10
                        if s2 + 20 > len(x):
                            continue
                        y = x.copy()
                        y[s2:] += 0.15 * sim.level
                        pre = list(range(max(0, s0 - W), s0))
                        for policy, pool in (("restart", list(range(end + 1, len(y)))),
                                             ("skip", pre + list(range(end + 1, len(y))))):
                            D2 = detect(y, s2, pool)
                            fa = detect(y[:s2], end + 1, pool) if s2 > end + 1 else None
                            again_rows.append({"dma": name, "chinh_sach": policy,
                                               "bat_14_dem": D2 is not None and D2 - s2 < 14,
                                               "tre": (D2 - s2) if D2 is not None else None,
                                               "mo_nham_truoc_ro_moi": fa is not None})
    pd.DataFrame(close_rows).to_csv(OUT / "dong.csv", index=False)
    pd.DataFrame(num_rows).to_csv(OUT / "so_lieu.csv", index=False)
    pd.DataFrame(again_rows).to_csv(OUT / "ro_lai.csv", index=False)


if __name__ == "__main__":
    main()
