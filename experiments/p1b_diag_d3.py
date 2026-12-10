"""Part 1b post-hoc diagnostic (NOT pre-registered; run after the scored run): why P_T hurt at d = 3 on 2 of 10 devices.

Decoders compared on the same 200,000 fresh shots per device:
  P_T            the registered timing-resolved model
  PT_strongest   each pair kept only at its strongest layer (its layer rates XOR-summed there); singles unchanged
  PT_drop<0.001  pair-layer entries below 0.001 removed
  O              the true model
  O+spurious     the true model plus a tiny (0.0002) copy of every true pair at the next CX layer
If O+spurious is harmed like P_T, the harm comes from how small extra pair mechanisms enter the matching graph, not
from wrong probe readings.

    python experiments/p1b_diag_d3.py      (writes results/p1b/diag_d3.json)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from csea.code import Feature, layout, make_device, with_errors  # noqa: E402
from csea.decoders import evaluate, matching_for  # noqa: E402
from csea.probe import xor_sum  # noqa: E402
from csea.timing import model, run  # noqa: E402


def strongest(m):
    out, by = [], {}
    for f in m:
        (out.append(f) if len(f.qubits) == 1 else by.setdefault(f.qubits, []).append(f))
    for q, fs in by.items():
        top = max(fs, key=lambda f: f.prob)
        out.append(Feature(q, xor_sum(*[f.prob for f in fs]), "?", top.layer))
    return out


def main():
    rows = []
    for d, seeds in ((3, range(301, 311)), (5, (301, 306, 309))):
        lay = layout(d, d, 0.002)
        for seed in seeds:
            dev = make_device(lay, seed)
            res = run(lay, dev, 20_000, seed + 1000)
            m = model(res)
            act = dev.active(True, True)
            truth = with_errors(lay, act)
            spur = list(act) + [Feature(f.qubits, 0.0002, "?", f.layer % 4 + 1) for f in act if len(f.qubits) == 2]
            decs = {"B0": matching_for(lay.base), "P_T": matching_for(with_errors(lay, m)),
                    "PT_strongest": matching_for(with_errors(lay, strongest(m))),
                    "PT_drop<0.001": matching_for(with_errors(lay, [f for f in m if len(f.qubits) == 1
                                                                     or f.prob >= 0.001])),
                    "O": matching_for(truth), "O+spurious": matching_for(with_errors(lay, spur))}
            ev = evaluate(truth, decs, 200_000, seed + 2000)
            r = dict(d=d, seed=seed, ler={k: ev.ler(k) for k in decs})
            rows.append(r)
            print(f"d{d} seed {seed}: " + "  ".join(f"{k} {v * 100:.3f}%" for k, v in r["ler"].items()), flush=True)
    out = ROOT / "results" / "p1b"
    out.mkdir(parents=True, exist_ok=True)
    (out / "diag_d3.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
