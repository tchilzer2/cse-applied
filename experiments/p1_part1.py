"""Phase 1, Part 1: the scored run. Everything fixed in PREDICTIONS_P1_PART1.md.

    python experiments/p1_part1.py            # the scored run (writes results/p1_part1/)
    python experiments/p1_part1.py --smoke    # small, unscored check on test seeds (writes results/smoke/)
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from csea import plane17  # noqa: E402
from csea.code import Feature, layout, make_device, with_errors  # noqa: E402
from csea.contexts import CONTEXTS  # noqa: E402
from csea.decoders import (GUESS_LAYER, evaluate, matching_for, model_from_probe,  # noqa: E402
                           syndrome_calibrated)
from csea.probe import (attribute, flags_pair, flags_single, pair_settings, run_probe,  # noqa: E402
                        single_settings, xor_sum)

P_BASE = 0.002
ALPHA = 0.01


def truth_marginal(dev, n, a, b) -> float:
    return xor_sum(*[f.prob for f in dev.active(a, b) if n in f.qubits])


def score_probe(lay, dev, res) -> dict:
    """A3, A4, A5 for one device."""
    ctx = {c.bits: c for c in CONTEXTS}
    cells = within = 0
    for c in ("01", "10", "11"):
        for n, (z, se) in res.single[c].items():
            t = truth_marginal(dev, n, ctx[c].a, ctx[c].b)
            cells += 1
            within += abs(z - t) <= 3 * se
    hot_pairs = {f.qubits: f for f in dev.features if len(f.qubits) == 2}
    hot_singles = [f for f in dev.features if len(f.qubits) == 1]
    in_pair = {q for pr in hot_pairs for q in pr}
    f11 = flags_pair(res, "11")
    missed = sorted(set(hot_pairs) - f11)
    non_hot = [pr for pr in lay.pairs if pr not in hot_pairs]
    false = sorted(set(f11) - set(hot_pairs))
    fs = {c: flags_single(res, c) for c in ("01", "10", "11")}
    fp = {c: flags_pair(res, c) for c in ("01", "10", "11")}
    s_ok = s_n = 0
    for f in hot_singles:
        n = f.qubits[0]
        if f.prob >= 0.006 and n not in in_pair:
            s_n += 1
            s_ok += attribute(n in fs["01"], n in fs["10"], n in fs["11"]) == f.cause
    p_ok = sum(attribute(pr in fp["01"], pr in fp["10"], pr in fp["11"]) == f.cause for pr, f in hot_pairs.items())
    return dict(a3_cells=cells, a3_within=int(within),
                a4_hot_pairs=len(hot_pairs), a4_missed=[list(m) for m in missed],
                a4_non_hot=len(non_hot), a4_false=len(false),
                a5_singles=s_n, a5_singles_ok=int(s_ok), a5_pairs=len(hot_pairs), a5_pairs_ok=int(p_ok))


def run_device(lay, seed, n_probe, n_eval, quiet=False, with_s=True, extra_n=()):
    dev = make_device(lay, seed, quiet=quiet)
    truth = with_errors(lay, dev.active(True, True))
    res = run_probe(lay, dev, n_probe, seed + 1000)
    decs = {"B0": matching_for(lay.base),
            "B1": matching_for(with_errors(lay, model_from_probe(res, ("01", "10")))),
            "P": matching_for(with_errors(lay, model_from_probe(res, ("11",)))),
            "O": matching_for(truth)}
    if with_s:
        decs["S"] = syndrome_calibrated(lay, truth, res.total_shots, seed + 3000)
    if not quiet:
        # Diagnostics added after the smoke run (NOT pre-registered): how much of the gap is the timing guess?
        #   D_PT = the probe's measured rates placed at each feature's TRUE time (an upper bound for a probe that
        #          could also tell when in the round a feature strikes); D_OG = the true rates at the GUESSED time.
        when = {f.qubits: f.layer for f in dev.features}
        pm = model_from_probe(res, ("11",))
        decs["D_PT"] = matching_for(with_errors(lay, [Feature(f.qubits, f.prob, "?", when.get(f.qubits, GUESS_LAYER))
                                                      for f in pm]))
        decs["D_OG"] = matching_for(with_errors(lay, [Feature(f.qubits, f.prob, "?", GUESS_LAYER)
                                                      for f in dev.active(True, True)]))
    for n in extra_n:
        r2 = res if n == n_probe else run_probe(lay, dev, n, seed + 1000)
        decs[f"P@{n}"] = matching_for(with_errors(lay, model_from_probe(r2, ("11",))))
    ev = evaluate(truth, decs, n_eval, seed + 2000)
    rec = dict(seed=seed, n_features=len(dev.features), probe_shots_total=res.total_shots,
               probe_circuits=res.n_settings, ler={k: ev.ler(k) for k in decs}, fails={k: int(ev.fails[k].sum())
                                                                                     for k in decs})
    for better, worse in [("P", "B0"), ("P", "B1"), ("O", "B0"), ("P", "S"), ("S", "P"), ("S", "B0"), ("B0", "P")]:
        if better in decs and worse in decs:
            b, w, pv = ev.paired(better, worse)
            rec[f"{better}<{worse}"] = dict(only_better_wrong=b, only_worse_wrong=w, p=pv)
    lb, lp, lo = ev.ler("B0"), ev.ler("P"), ev.ler("O")
    rec["rel_reduction_P_vs_B0"] = (lb - lp) / lb if lb else None
    rec["gap_closure_P"] = (lb - lp) / (lb - lo) if lb > lo else None
    if with_s:
        rec["gap_closure_S"] = (lb - ev.ler("S")) / (lb - lo) if lb > lo else None
    for n in extra_n:
        rec[f"gap_closure_P@{n}"] = (lb - ev.ler(f"P@{n}")) / (lb - lo) if lb > lo else None
    for k in ("D_PT", "D_OG"):
        if k in decs:
            rec[f"gap_closure_{k}"] = (lb - ev.ler(k)) / (lb - lo) if lb > lo else None
    if not quiet:
        rec.update(score_probe(lay, dev, res))
    return rec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    args = ap.parse_args()
    t0 = time.time()
    if args.smoke:
        seeds, n_probe, n_eval, out = [11, 12], 5_000, 50_000, ROOT / "results" / "smoke"
        shot_curve, d3 = (2_000, 5_000), True
    else:
        seeds, n_probe, n_eval, out = list(range(101, 111)), 20_000, 1_000_000, ROOT / "results" / "p1_part1"
        shot_curve, d3 = (2_000, 5_000, 20_000, 100_000), True
    out.mkdir(parents=True, exist_ok=True)
    R = {"config": dict(p=P_BASE, seeds=seeds, probe_shots=n_probe, eval_shots=n_eval, alpha=ALPHA)}

    # A1
    R["A1"] = dict(ticks=[c.tick for c in CONTEXTS], passed=[c.tick for c in CONTEXTS] == [1457, 4337, 13553, 16433])
    # A2
    rng = np.random.default_rng(2026)
    worst = 0.0
    for _ in range(200):
        ch = plane17.random_z_channel(rng, n_terms=int(rng.integers(1, 9)))
        worst = max(worst, abs(plane17.mixture(ch)[1::2].sum() - plane17.sentinel_hit_probability(ch)))
    R["A2"] = dict(channels=200, max_difference=worst, passed=worst <= 1e-12)
    print(f"A1 {R['A1']['passed']}  A2 {R['A2']['passed']} (max diff {worst:.1e})", flush=True)

    lay5 = layout(5, 5, P_BASE)
    R["layout_d5"] = dict(data=len(lay5.data), pairs=len(lay5.pairs), single_settings=len(single_settings(lay5)),
                          pair_settings=len(pair_settings(lay5)))
    devs = []
    for s in seeds:
        rec = run_device(lay5, s, n_probe, n_eval, extra_n=shot_curve)
        devs.append(rec)
        print(f"d5 seed {s}: LER {{{', '.join(f'{k}: {v:.2e}' for k, v in rec['ler'].items())}}}  "
              f"[{time.time() - t0:.0f}s]", flush=True)
    R["d5"] = devs
    quiet = run_device(lay5, 201 if not args.smoke else 21, n_probe, n_eval, quiet=True, with_s=False)
    R["quiet_d5"] = quiet
    print(f"quiet: {quiet['ler']}", flush=True)

    # scoring
    a3c = sum(r["a3_cells"] for r in devs); a3w = sum(r["a3_within"] for r in devs)
    R["A3"] = dict(cells=a3c, within=a3w, fraction=a3w / a3c, passed=a3w / a3c >= 0.95)
    miss = sum(len(r["a4_missed"]) for r in devs); nh = sum(r["a4_non_hot"] for r in devs)
    fl = sum(r["a4_false"] for r in devs)
    R["A4"] = dict(hot_pairs=sum(r["a4_hot_pairs"] for r in devs), missed=miss, non_hot=nh, false_flags=fl,
                   false_rate=fl / nh if nh else 0.0, passed=miss == 0 and (fl / nh if nh else 0) <= 0.01)
    sn = sum(r["a5_singles"] for r in devs); so = sum(r["a5_singles_ok"] for r in devs)
    pn = sum(r["a5_pairs"] for r in devs); po = sum(r["a5_pairs_ok"] for r in devs)
    R["A5"] = dict(singles=sn, singles_ok=so, pairs=pn, pairs_ok=po,
                   passed=(so / sn if sn else 1) >= 0.9 and (po / pn if pn else 1) >= 0.9)
    red = [r["rel_reduction_P_vs_B0"] for r in devs if r["rel_reduction_P_vs_B0"] is not None]
    sig6 = sum(r["P<B0"]["p"] < ALPHA for r in devs)
    R["A6"] = dict(median_reduction=float(np.median(red)), significant=sig6,
                   passed=float(np.median(red)) >= 0.15 and sig6 >= 8)
    sig7 = sum(r["P<B1"]["p"] < ALPHA for r in devs)
    R["A7"] = dict(significant=sig7, passed=sig7 >= 7)
    gc = [r["gap_closure_P"] for r in devs if r["gap_closure_P"] is not None]
    R["A8"] = dict(median_gap_closure=float(np.median(gc)), n=len(gc), passed=float(np.median(gc)) >= 0.75)
    R["A9"] = dict(p_P_worse=quiet["B0<P"]["p"], ler=quiet["ler"], passed=quiet["B0<P"]["p"] >= ALPHA)
    # exploratory
    gs = [r["gap_closure_S"] for r in devs if r.get("gap_closure_S") is not None]
    R["E1"] = dict(median_gap_closure_S=float(np.median(gs)), S_sig_better_than_P=sum(r["S<P"]["p"] < ALPHA for r in devs),
                   P_sig_better_than_S=sum(r["P<S"]["p"] < ALPHA for r in devs))
    R["E2"] = {str(n): float(np.median([r[f"gap_closure_P@{n}"] for r in devs if r.get(f"gap_closure_P@{n}") is not None]))
               for n in shot_curve}
    if d3:
        lay3 = layout(3, 3, P_BASE)
        d3r = [run_device(lay3, s, n_probe, n_eval) for s in seeds]
        R["d3"] = d3r
        R["E3"] = dict(median_reduction=float(np.median([r["rel_reduction_P_vs_B0"] for r in d3r])),
                       P_sig_better_than_B0=sum(r["P<B0"]["p"] < ALPHA for r in d3r),
                       median_gap_closure_P=float(np.median([r["gap_closure_P"] for r in d3r if r["gap_closure_P"] is not None])),
                       median_gap_closure_S=float(np.median([r["gap_closure_S"] for r in d3r if r.get("gap_closure_S") is not None])))
    lay_s = R["layout_d5"]
    R["E4"] = dict(all_four_contexts_circuits=(lay_s["single_settings"] + lay_s["pair_settings"]) * 4,
                   decoder_only_circuits=(lay_s["single_settings"] + lay_s["pair_settings"]) * 2,
                   shots_per_circuit=n_probe)
    R["D_timing"] = {k: float(np.median([r[f"gap_closure_{k}"] for r in devs if r.get(f"gap_closure_{k}") is not None]))
                     for k in ("D_PT", "D_OG")}
    R["seconds"] = time.time() - t0

    def plain(o):
        if isinstance(o, np.generic):
            return o.item()
        raise TypeError(type(o))
    (out / "results.json").write_text(json.dumps(R, indent=1, default=plain), encoding="utf-8")
    for k in ["A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8", "A9"]:
        print(k, "PASS" if R[k]["passed"] else "FAIL", {x: y for x, y in R[k].items() if x != "passed"})
    for k in ["E1", "E2", "E3", "E4", "D_timing"]:
        if k in R:
            print(k, R[k])


if __name__ == "__main__":
    main()
