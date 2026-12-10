"""Phase 1, Part 2a: EXPLORATORY analyses (not scored). Written and committed before any hardware data; see
EXPLORATORY_P2A.md. Nothing here can pass or fail a prediction: it looks for things the scored analysis does not.

    python experiments/p2a_explore.py null              # run every analysis on a simulated copy of the chip (calibration)
    python experiments/p2a_explore.py data              # run on results/p2a/raw_main.npz (the hardware shots)

Analyses (X1-X5), each reported with z-scores and the number of |z| >= 4 cells expected by chance:
  X1 helper events: second differences of each helper's mid-circuit readings (no reset, so a constant parity
     cancels); rate per helper and context, and its trend over rounds (heating, leakage).
  X2 state-dependent measurement crosstalk: does a sentinel flip more when its neighbouring helpers read 1?
     Two regressors: total 1s, and |1s before the echo - 1s after| (a constant ZZ-like phase cancels in the echo;
     an imbalance does not).
  X3 sentinel-sentinel correlations at every distance, and bursts (shots with 3 or more flipped sentinels) against
     the count expected from independent sentinels.
  X4 the chip against its own calibration: each sentinel's quiet reading against the Stim copy's prediction.
  X5 the profile along the chain: each channel's estimate by position (a table; no test).
"""
from __future__ import annotations

import json
import math
import sys
from itertools import combinations
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from csea.chip import (CTX_NAMES, N_HELP, ROUNDS, analyse, load_chain, noise_of, sentinels,  # noqa: E402
                       stim_circuit)

OUT = ROOT / "results" / "p2a"
SETTINGS = ("even", "odd")
Z = 4.0
TAIL = math.erfc(Z / math.sqrt(2))          # two-sided P(|z| >= 4) under the null, 6.3e-5


def load_raw(path: Path) -> dict:
    d = np.load(path)
    raw = {}
    for k in d.files:
        s, lev, pa, reg = k.split("_")
        raw.setdefault((s, int(lev), int(pa)), {})[reg] = d[k].astype(bool)
    return raw


def simulate_raw(ch, shots: int, seed: int, plants=()) -> dict:
    """The same format as the hardware: per (setting, level, pass) a 'sen' and a 'mid' bool array."""
    nz = noise_of(ch)
    raw, k = {}, 0
    for s in SETTINGS:
        for lev in range(8):
            c, read = stim_circuit(s, lev, nz, plants)
            for pa in (0, 1):
                rec = c.compile_sampler(seed=seed + k).sample(shots).astype(bool)
                k += 1
                mid = np.zeros((shots, ROUNDS * N_HELP), bool)
                if lev & 4:
                    mid[:] = rec[:, :ROUNDS * N_HELP]
                raw[(s, lev, pa)] = {"sen": rec[:, -len(read):], "mid": mid}
    return raw


def _pool(raw, s, lev, reg):
    return np.concatenate([raw[(s, lev, pa)][reg] for pa in (0, 1) if (s, lev, pa) in raw])


BATCHES = 50
TAIL_T = 2.1348e-4                          # two-sided P(|t| >= 4), 49 degrees of freedom (SEs from 50 batches)


def _events(raw, s, lev):
    """o_r = reading of round r (o_-1 = 0); d_r = o_r xor o_(r-1) is the parity the helper picked up in round r
    (constant without errors); events e_r = d_r xor d_(r-1). e_1 is dropped: nothing is read before round 0, so the
    first window misses one readout error and is lower by construction (seen in the null rehearsal). Returns
    shots x 8 (rounds 2..9) x helpers."""
    mid = _pool(raw, s, lev, "mid").reshape(-1, ROUNDS, N_HELP)
    o = np.concatenate([np.zeros((len(mid), 1, N_HELP), bool), mid], axis=1)
    d = o[:, 1:] ^ o[:, :-1]
    return (d[:, 1:] ^ d[:, :-1])[:, 1:]


def _rate_slope(e):
    """Rate and least-squares slope per round of one helper's events (shots x rounds); SEs from shot batches,
    which keeps correlations between rounds of the same shot."""
    r = np.arange(e.shape[1], dtype=float)
    rc = r - r.mean()

    def stats(x):
        pr = x.mean(axis=0)
        return float(pr.mean()), float((rc * pr).sum() / (rc ** 2).sum())
    rate, slope = stats(e)
    bs = np.array([stats(b) for b in np.array_split(e, BATCHES)])
    se = bs.std(axis=0, ddof=1) / math.sqrt(BATCHES)
    return rate, slope, float(se[0]), float(se[1])


def x1_helper_events(raw, model_raw) -> dict:
    """Helper events and their trend over rounds, each against the calibrated Stim copy of the chip (which already
    holds the expected readout and idling errors and the no-reset design): z = (chip - model) / combined SE."""
    cells = []
    for s in SETTINGS:
        for lev in (4, 5, 6, 7):
            e, em = _events(raw, s, lev), _events(model_raw, s, lev)
            for j in range(N_HELP):
                r, sl, se_r, se_s = _rate_slope(e[:, :, j])
                rm, slm, se_rm, se_sm = _rate_slope(em[:, :, j])
                cells.append(dict(setting=s, ctx=CTX_NAMES[lev], helper=j, event_rate=r, model_rate=rm,
                                  z_rate=(r - rm) / math.sqrt(max(se_r ** 2 + se_rm ** 2, 1e-300)),
                                  slope_per_round=sl, model_slope=slm,
                                  z_slope=(sl - slm) / math.sqrt(max(se_s ** 2 + se_sm ** 2, 1e-300))))
    return dict(cells=cells, rate_hits=[c for c in cells if abs(c["z_rate"]) >= Z],
                trend_hits=[c for c in cells if abs(c["z_slope"]) >= Z], expected_by_chance=2 * len(cells) * TAIL_T)


def _corr_z(x, y):
    x = x.astype(float); y = y.astype(float)
    if x.std() == 0 or y.std() == 0:
        return 0.0, 0.0
    r = float(np.corrcoef(x, y)[0, 1])
    return r, r * math.sqrt(len(x))


def x2_state_dependent(raw) -> dict:
    """Helpers next to data i are helper i-1 and helper i (chain positions 2i-1, 2i+1)."""
    half = ROUNDS // 2
    out = []
    for s in SETTINGS:
        sen = sentinels(s)
        for lev in (4, 5, 6, 7):
            mid = _pool(raw, s, lev, "mid").reshape(-1, ROUNDS, N_HELP)
            flips = _pool(raw, s, lev, "sen")
            for col, i in enumerate(sen):
                hs = [j for j in (i - 1, i) if 0 <= j < N_HELP]
                ones = mid[:, :, hs].sum(axis=(1, 2))
                imb = np.abs(mid[:, :half, hs].sum(axis=(1, 2)).astype(int) - mid[:, half:, hs].sum(axis=(1, 2)).astype(int))
                r1, z1 = _corr_z(flips[:, col], ones)
                r2, z2 = _corr_z(flips[:, col], imb)
                out.append(dict(setting=s, ctx=CTX_NAMES[lev], data=i, helpers=hs, r_total=r1, z_total=z1,
                                r_imbalance=r2, z_imbalance=z2))
    # pooled per sentinel over the 4 measurement contexts (Stouffer): a state-dependent effect of the helpers'
    # measurement should be present in all of them; one context alone has about half the power (positive controls)
    pooled = []
    for s in SETTINGS:
        for i in sentinels(s):
            cs = [c for c in out if c["setting"] == s and c["data"] == i]
            pooled.append(dict(setting=s, data=i, z_total=sum(c["z_total"] for c in cs) / math.sqrt(len(cs)),
                               z_imbalance=sum(c["z_imbalance"] for c in cs) / math.sqrt(len(cs))))
    tests = 2 * (len(out) + len(pooled))
    hits = [c for c in out + pooled if abs(c["z_total"]) >= Z or abs(c["z_imbalance"]) >= Z]
    return dict(cells=out, pooled=pooled, hits=hits, expected_by_chance=tests * TAIL)


def x3_correlations(raw) -> dict:
    pairs, bursts = [], []
    for s in SETTINGS:
        sen = sentinels(s)
        for lev in range(8):
            x = _pool(raw, s, lev, "sen")
            m = x.mean(axis=0)
            for a, b in combinations(range(len(sen)), 2):
                m12 = (x[:, a] & x[:, b]).mean()
                se = math.sqrt(max(m[a] * (1 - m[a]) * m[b] * (1 - m[b]), 1e-300) / len(x))
                pairs.append(dict(setting=s, ctx=CTX_NAMES[lev], pair=[sen[a], sen[b]], distance=2 * (sen[b] - sen[a]),
                                  z=float((m12 - m[a] * m[b]) / se)))
            # Poisson-binomial expectation of shots with >= 3 flips, from the marginals
            dist = np.array([1.0])
            for p in m:
                dist = np.convolve(dist, [1 - p, p])
            exp3 = float(dist[3:].sum()) * len(x)
            obs3 = int((x.sum(axis=1) >= 3).sum())
            bursts.append(dict(setting=s, ctx=CTX_NAMES[lev], observed=obs3, expected=exp3,
                               z=(obs3 - exp3) / math.sqrt(max(exp3, 1e-9))))
    far = [p for p in pairs if p["distance"] > 4]
    return dict(pairs=pairs, hits=[p for p in pairs if abs(p["z"]) >= Z], far_hits=[p for p in far if abs(p["z"]) >= Z],
                expected_by_chance=len(pairs) * TAIL, bursts=bursts,
                burst_hits=[b for b in bursts if b["z"] >= Z])


def x4_vs_calibration(raw, ch, model_raw) -> dict:
    out = []
    for s in SETTINGS:
        sen = sentinels(s)
        obs = _pool(raw, s, 0, "sen").mean(axis=0)
        mod = _pool(model_raw, s, 0, "sen").mean(axis=0)
        for col, i in enumerate(sen):
            out.append(dict(setting=s, data=i, qubit=ch["chain"][2 * i], observed=float(obs[col]),
                            model=float(mod[col]), ratio=float(obs[col] / mod[col]) if mod[col] > 0 else None))
    return dict(cells=out)


def x5_profile(res) -> dict:
    return {str(i): {c: round(v[0], 5) for c, v in s["channels"].items()} for i, s in sorted(res["sentinel"].items())}


def explore(raw, ch, model_raw) -> dict:
    res = analyse({k: v["sen"] for k, v in raw.items()})
    return dict(note="EXPLORATORY: not scored; see EXPLORATORY_P2A.md. 'expected_by_chance' is the number of |z| >= 4 "
                     "cells a run with no effect would give on average.",
                X1=x1_helper_events(raw, model_raw), X2=x2_state_dependent(raw), X3=x3_correlations(raw),
                X4=x4_vs_calibration(raw, ch, model_raw), X5=x5_profile(res))


def summary(rep) -> dict:
    return dict(
        X1_rate_hits=len(rep["X1"]["rate_hits"]), X1_trend_hits=len(rep["X1"]["trend_hits"]),
        X1_expected=round(rep["X1"]["expected_by_chance"], 3),
        X1_event_rate_median={c: [float(np.median([x[k] for x in rep["X1"]["cells"] if x["ctx"] == c]))
                                  for k in ("event_rate", "model_rate")] for c in ("M", "AM", "BM", "ABM")},
        X2_hits=len(rep["X2"]["hits"]), X2_expected=round(rep["X2"]["expected_by_chance"], 3),
        X3_pair_hits=len(rep["X3"]["hits"]), X3_far_hits=len(rep["X3"]["far_hits"]),
        X3_expected=round(rep["X3"]["expected_by_chance"], 3), X3_burst_hits=len(rep["X3"]["burst_hits"]),
        X4_ratio_median=float(np.median([c["ratio"] for c in rep["X4"]["cells"] if c["ratio"]])))


def main():
    which = sys.argv[1] if len(sys.argv) > 1 else "null"
    ch = load_chain(ROOT / "data" / "P2A_chain.json")
    shots = 10_000
    model_raw = simulate_raw(ch, shots, 900)
    run = sys.argv[2] if len(sys.argv) > 2 else "main"         # 'data pilot' = the preview run
    raw = simulate_raw(ch, shots, 300) if which == "null" else load_raw(OUT / f"raw_{run}.npz")
    rep = explore(raw, ch, model_raw)
    rep["summary"] = summary(rep)
    OUT.mkdir(parents=True, exist_ok=True)
    name = "explore_null.json" if which == "null" else ("explore.json" if run == "main" else f"explore_{run}.json")
    (OUT / name).write_text(json.dumps(rep, indent=1, default=str), encoding="utf-8")
    print(json.dumps(rep["summary"], indent=1))


if __name__ == "__main__":
    main()
