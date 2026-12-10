"""Exploratory follow-up of X2 on the preview run: sentinel flip probability vs each neighbouring helper's signed
imbalance (rounds read 1 before the echo minus after), M-only context (no gates), both passes pooled."""
import json, math, sys
import numpy as np
sys.path.insert(0, r"C:\Users\TC\research-publish\cse-applied")
sys.path.insert(0, r"C:\Users\TC\research-publish\cse-applied\experiments")
from p2a_explore import load_raw, _pool
from csea.chip import sentinels, N_HELP, ROUNDS, load_chain

raw = load_raw(__import__("pathlib").Path(r"C:\Users\TC\research-publish\cse-applied\results\p2a\raw_pilot.npz"))
ch = load_chain(r"C:\Users\TC\research-publish\cse-applied\data\P2A_chain.json")
out = {}
for s in ("even", "odd"):
    for lev in (4,):
        mid = _pool(raw, s, lev, "mid").reshape(-1, ROUNDS, N_HELP)
        sen = _pool(raw, s, lev, "sen")
        for col, i in enumerate(sentinels(s)):
            for j in (i - 1, i):
                if not 0 <= j < N_HELP:
                    continue
                h = mid[:, :, j].astype(int)
                imb = h[:, :5].sum(1) - h[:, 5:].sum(1)
                f = sen[:, col]
                quiet = imb == 0
                rows = []
                for k in sorted(set(np.abs(imb))):
                    m = np.abs(imb) == k
                    rows.append((int(k), int(m.sum()), float(f[m].mean())))
                ne = np.abs(imb) > 0
                p0, n0 = f[quiet].mean(), quiet.sum()
                p1, n1 = (f[ne].mean(), ne.sum()) if ne.sum() else (float("nan"), 0)
                se = math.sqrt(p0 * (1 - p0) / n0 + (p1 * (1 - p1) / n1 if n1 else 0)) if n1 else float("nan")
                key = f"{s} d{i} <- helper {j} (qubits {ch['chain'][2*i]}-{ch['chain'][2*j+1]})"
                out[key] = dict(p_flip_balanced=round(float(p0), 4), n_balanced=int(n0),
                                p_flip_imbalanced=round(float(p1), 4), n_imbalanced=int(n1),
                                z=round(float((p1 - p0) / se), 2) if n1 else None, by_abs_imbalance=rows)
for k, v in out.items():
    print(k, {kk: vv for kk, vv in v.items() if kk != "by_abs_imbalance"})
json.dump(out, open(r"C:\Users\TC\AppData\Local\Temp\claude\s\438469386081\scratchpad\zz_cond.json", "w"), indent=1)
