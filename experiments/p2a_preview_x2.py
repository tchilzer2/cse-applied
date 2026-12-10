"""Discriminating test (exploratory, preview run, M-only context): ZZ-type coupling predicts that a helper in |1> for
ALL 10 rounds (imbalance 0, echo cancels) gives no extra sentinel flips, while |imbalance| > 0 does; a shared
'bad event' predicts extra flips whenever the helper reads 1. Pairs pooled over all sentinel-helper neighbours,
and for the 4 strongest pairs separately."""
import math, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, r"C:\Users\TC\research-publish\cse-applied")
sys.path.insert(0, r"C:\Users\TC\research-publish\cse-applied\experiments")
from p2a_explore import load_raw, _pool
from csea.chip import sentinels, N_HELP, ROUNDS

raw = load_raw(Path(r"C:\Users\TC\research-publish\cse-applied\results\p2a\raw_pilot.npz"))
STRONG = {("even", 2, 1), ("even", 2, 2), ("even", 4, 3), ("odd", 7, 6)}


def table(select):
    cats = {"never 1": [], "all 10 rounds 1 (imb 0)": [], "some 1s, imb 0": [], "|imb| 1-2": [], "|imb| 3-5": []}
    for s in ("even", "odd"):
        mid = _pool(raw, s, 4, "mid").reshape(-1, ROUNDS, N_HELP).astype(int)
        sen = _pool(raw, s, 4, "sen")
        for col, i in enumerate(sentinels(s)):
            for j in (i - 1, i):
                if not 0 <= j < N_HELP or not select(s, i, j):
                    continue
                # the other neighbouring helper must be all-0, so it cannot carry the effect
                others = [k for k in (i - 1, i) if 0 <= k < N_HELP and k != j]
                clean = np.ones(len(sen), bool)
                for k in others:
                    clean &= mid[:, :, k].sum(1) == 0
                h = mid[:, :, j]
                tot, imb = h.sum(1), h[:, :5].sum(1) - h[:, 5:].sum(1)
                f = sen[:, col]
                masks = {"never 1": tot == 0, "all 10 rounds 1 (imb 0)": tot == 10, "some 1s, imb 0": (tot > 0) & (tot < 10) & (imb == 0),
                         "|imb| 1-2": (np.abs(imb) >= 1) & (np.abs(imb) <= 2), "|imb| 3-5": np.abs(imb) >= 3}
                for c, m in masks.items():
                    cats[c].append(f[m & clean])
    for c, v in cats.items():
        x = np.concatenate(v) if v else np.array([])
        if len(x):
            p = x.mean(); se = math.sqrt(max(p * (1 - p), 1e-9) / len(x))
            print(f"  {c:26s} n={len(x):6d}  sentinel flip {100*p:5.1f}% +- {100*se:.1f}")


print("ALL sentinel-helper neighbour pairs (M-only context):")
table(lambda s, i, j: True)
print("The 4 strongest pairs:")
table(lambda s, i, j: (s, i, j) in STRONG)
print("All OTHER pairs:")
table(lambda s, i, j: (s, i, j) not in STRONG)
