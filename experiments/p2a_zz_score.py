"""Score follow-up Z (predictions in EXPLORATORY_P2A.md, made before its job) and add 95% upper limits on zeta.
    python experiments/p2a_zz_score.py
"""
import json
import math
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
f = ROOT / "results" / "p2a" / "zz_result.json"
r = json.loads(f.read_text(encoding="utf-8"))
P, th = r["pairs"], r["t_half_us"] * 1e-6
N = 600


def ul(p):
    pn, ph = p["p_none"], p["p_half"]
    se = math.sqrt(ph * (1 - ph) / N + pn * (1 - pn) / N)
    qu = min(max((ph + 1.96 * se - pn) / max(1 - 2 * pn, 1e-9), 0.0), 0.5)
    return math.asin(math.sqrt(qu)) / (math.pi * th) / 1e3


zh, zf = [p["z_half"] for p in P], [p["z_full"] for p in P]
for p in P:
    p["zeta_ul95_khz"] = ul(p)
flagged = [("even", 4, 3), ("odd", 7, 6), ("even", 2, 1), ("even", 2, 2)]
z2 = {f"{s} d{i}-h{j}": round(next(p["z_half"] for p in P if (p["setting"], p["data"], p["helper"]) == (s, i, j)), 2)
      for s, i, j in flagged}
r["scored"] = dict(Z1_cells_abs_z_below_4=sum(abs(z) < 4 for z in zf), Z1_pass=sum(abs(z) < 4 for z in zf) >= 19,
                   Z2_flagged_pairs_z_half=z2, Z2_pass=sum(v >= 3 for v in z2.values()) >= 3)
r["summary"] = dict(
    pooled_z_half=sum(zh) / math.sqrt(len(zh)), pooled_z_full=sum(zf) / math.sqrt(len(zf)),
    pooled_note="the 'none' baseline is shared by the 10 pairs of a setting, so pooled z overstates significance",
    zeta_khz_median=float(np.median([p["zeta_khz"] for p in P])), zeta_khz_max=max(p["zeta_khz"] for p in P),
    zeta_ul95_khz_median=float(np.median([p["zeta_ul95_khz"] for p in P])),
    zeta_ul95_khz_max=max(p["zeta_ul95_khz"] for p in P),
    helper_still_1_in_half_mode_top=sorted(((round(p["helper_still_1_half"], 3), p["setting"], p["helper"]) for p in P),
                                           reverse=True)[:4])
f.write_text(json.dumps(r, indent=1), encoding="utf-8")
print(json.dumps(r["scored"], indent=1))
print(json.dumps(r["summary"], indent=1))
