"""Positive controls for the exploratory analyses (EXPLORATORY_P2A.md): inject known effects into simulated shots and
report which are found. Free (simulation only).

    python experiments/p2a_explore_power.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "experiments"))

from csea.chip import N_HELP, ROUNDS, load_chain, sentinels  # noqa: E402
from p2a_explore import OUT, simulate_raw, x1_helper_events, x2_state_dependent, x3_correlations  # noqa: E402


def inject_state_dependent(raw, data, q_per_one, rng, imbalance=False):
    """Extra sentinel flip probability q per helper reading of 1 (or per unit of |before - after| imbalance)."""
    for (s, lev, pa), d in raw.items():
        if not lev & 4 or data not in sentinels(s):
            continue
        col = sentinels(s).index(data)
        hs = [j for j in (data - 1, data) if 0 <= j < N_HELP]
        mid = d["mid"].reshape(-1, ROUNDS, N_HELP)[:, :, hs]
        k = (np.abs(mid[:, :5].sum(axis=(1, 2)).astype(int) - mid[:, 5:].sum(axis=(1, 2)).astype(int))
             if imbalance else mid.sum(axis=(1, 2)))
        p = 1 - (1 - q_per_one) ** k
        d["sen"][:, col] ^= rng.random(len(p)) < p


def inject_pair(raw, a, b, q, rng):
    for (s, lev, pa), d in raw.items():
        if a in sentinels(s) and b in sentinels(s):
            hit = rng.random(len(d["sen"])) < q
            d["sen"][:, sentinels(s).index(a)] ^= hit
            d["sen"][:, sentinels(s).index(b)] ^= hit


def inject_helper_heating(raw, helper, q_growth, rng):
    """A helper whose readout flips with a probability that grows by q per round (e.g. heating or leakage)."""
    for (s, lev, pa), d in raw.items():
        if not lev & 4:
            continue
        mid = d["mid"].reshape(-1, ROUNDS, N_HELP)
        for r in range(ROUNDS):
            mid[:, r, helper] ^= rng.random(len(mid)) < q_growth * r
        d["mid"] = mid.reshape(len(mid), -1)


def main():
    ch = load_chain(ROOT / "data" / "P2A_chain.json")
    model = simulate_raw(ch, 10_000, 900)
    rep = {}
    for q in (0.0005, 0.001, 0.002):
        rng = np.random.default_rng(1)
        raw = simulate_raw(ch, 10_000, 300)
        inject_state_dependent(raw, 4, q, rng)
        hits = [(c["setting"], c.get("ctx", "pooled"), c["data"], round(c["z_total"], 1))
                for c in x2_state_dependent(raw)["hits"]]
        raw = simulate_raw(ch, 10_000, 300)
        inject_state_dependent(raw, 4, q * 4, rng, imbalance=True)
        hits_i = [(c["setting"], c.get("ctx", "pooled"), c["data"], round(c["z_imbalance"], 1)) for c in x2_state_dependent(raw)["hits"]]
        rep[f"X2 q={q} per helper 1-reading on d4"] = hits
        rep[f"X2 q={q * 4} per unit imbalance on d4"] = hits_i
    for q in (0.0005, 0.001, 0.002):
        rng = np.random.default_rng(2)
        raw = simulate_raw(ch, 10_000, 300)
        inject_pair(raw, 0, 8, q, rng)
        r3 = x3_correlations(raw)
        rep[f"X3 q={q} joint flip d0+d8"] = dict(far_hits=len(r3["far_hits"]), other_hits=len(r3["hits"]) - len(r3["far_hits"]),
                                                  burst_hits=len(r3["burst_hits"]))
    for g in (0.0002, 0.0005, 0.001):
        rng = np.random.default_rng(3)
        raw = simulate_raw(ch, 10_000, 300)
        inject_helper_heating(raw, 3, g, rng)
        r1 = x1_helper_events(raw, model)
        rep[f"X1 helper 3 readout flip growing {g}/round"] = dict(
            trend_hits=[(c["setting"], c["ctx"], c["helper"]) for c in r1["trend_hits"]],
            rate_hits=[(c["setting"], c["ctx"], c["helper"]) for c in r1["rate_hits"]])
    (OUT / "explore_power.json").write_text(json.dumps(rep, indent=1), encoding="utf-8")
    print(json.dumps(rep, indent=1))


if __name__ == "__main__":
    main()
