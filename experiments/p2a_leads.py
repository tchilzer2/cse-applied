"""Check leads L1-L3 (EXPLORATORY_P2A.md, written before the main run) on a run's saved shots.
    python experiments/p2a_leads.py main        # the main run (results/p2a/raw_main.npz, main_result.json)
    python experiments/p2a_leads.py pilot       # the preview run, for comparison (where the leads came from)

L1  the helper-state effect replicates in the M-only context, pooled over all 20 sentinel-helper pairs: sentinel
    flips with the helper's |imbalance| >= 1 vs never 1, z >= 4; and the all-10-rounds group within 2 SE of never-1.
L2  pooled channel z >= 4 on each of A, B and M (the 'any operation' pattern), from the scored analysis.
L3  helper events at 2-3x the calibrated model's rate (X1 median over helpers and M contexts: ratio in [2, 3]).
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "experiments"))
from csea.chip import N_HELP, ROUNDS, sentinels  # noqa: E402
from p2a_explore import _pool, load_raw  # noqa: E402

RES = ROOT / "results" / "p2a"


def l1(raw):
    groups = {"never": [], "all10": [], "imb": []}
    for s in ("even", "odd"):
        mid = _pool(raw, s, 4, "mid").reshape(-1, ROUNDS, N_HELP).astype(int)
        sen = _pool(raw, s, 4, "sen")
        for col, i in enumerate(sentinels(s)):
            for j in (i - 1, i):
                if not 0 <= j < N_HELP:
                    continue
                clean = np.ones(len(sen), bool)
                for k in (i - 1, i):
                    if 0 <= k < N_HELP and k != j:
                        clean &= mid[:, :, k].sum(1) == 0
                h = mid[:, :, j]
                tot, imb = h.sum(1), np.abs(h[:, :5].sum(1) - h[:, 5:].sum(1))
                f = sen[:, col]
                groups["never"].append(f[(tot == 0) & clean])
                groups["all10"].append(f[(tot == 10) & clean])
                groups["imb"].append(f[(imb >= 1) & clean])
    st = {}
    for k, v in groups.items():
        x = np.concatenate(v)
        st[k] = (float(x.mean()), len(x))

    def z(a, b):
        (pa, na), (pb, nb) = st[a], st[b]
        se = math.sqrt(pa * (1 - pa) / max(na, 1) + pb * (1 - pb) / max(nb, 1))
        return (pa - pb) / se if se > 0 else 0.0
    z_imb, z_all10 = z("imb", "never"), z("all10", "never")
    return dict(p={k: v[0] for k, v in st.items()}, n={k: v[1] for k, v in st.items()}, z_imbalanced_vs_never=z_imb,
                z_all10_vs_never=z_all10, passed=bool(z_imb >= 4 and abs(z_all10) <= 2))


def l2(result):
    a = result["analysis"]["sentinel"]
    pz = {c: sum(s["channels"][c][2] for s in a.values()) / math.sqrt(len(a)) for c in ("A", "B", "AB", "M", "AM", "BM", "ABM")}
    return dict(pooled_z=pz, passed=all(pz[c] >= 4 for c in ("A", "B", "M")))


def l3(explore):
    cells = explore["X1"]["cells"]
    ratio = float(np.median([c["event_rate"] / c["model_rate"] for c in cells if c["model_rate"] > 0]))
    return dict(median_ratio_chip_to_model=ratio, passed=2 <= ratio <= 3)


def main():
    run = sys.argv[1] if len(sys.argv) > 1 else "main"
    raw = load_raw(RES / f"raw_{run}.npz")
    result = json.loads((RES / f"{run}_result.json").read_text(encoding="utf-8"))
    ex_name = "explore.json" if run == "main" else f"explore_{run}.json"
    explore = json.loads((RES / ex_name).read_text(encoding="utf-8"))
    rep = dict(run=run, L1=l1(raw), L2=l2(result), L3=l3(explore))
    (RES / f"leads_{run}.json").write_text(json.dumps(rep, indent=1), encoding="utf-8")
    print(json.dumps(rep, indent=1))


if __name__ == "__main__":
    main()
