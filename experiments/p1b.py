"""Phase 1, Part 1b: the scored run. Everything fixed in PREDICTIONS_P1B.md.

    python experiments/p1b.py            # the scored run (writes results/p1b/)
    python experiments/p1b.py --smoke    # small, unscored check on test seeds (writes results/smoke_p1b/)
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

from csea.code import layout, make_device, with_errors  # noqa: E402
from csea.decoders import evaluate, matching_for, model_from_probe, syndrome_calibrated  # noqa: E402
from csea.probe import attribute, pair_settings, single_settings  # noqa: E402
from csea.timing import TCONTEXTS, flagged, labels, model, run, strongest_layer  # noqa: E402

P_BASE = 0.002
ALPHA = 0.01


def med(xs):
    xs = [x for x in xs if x is not None]
    return float(np.median(xs)) if xs else None


def score_device(dev, res) -> dict:
    """T2 (timing), T6 (causes), T7 (drift false alarms) for one device."""
    hot_pairs = {f.qubits: f for f in dev.features if len(f.qubits) == 2}
    in_pair = {q for pr in hot_pairs for q in pr}
    t_n = t_ok = 0
    timing = []
    for pr, f in hot_pairs.items():
        got = strongest_layer(res, pr, True)
        t_n += 1
        t_ok += got == f.layer
        timing.append(dict(kind="pair", q=list(pr), prob=f.prob, layer=f.layer, found=got))
    for f in dev.features:
        if len(f.qubits) == 1 and f.prob >= 0.006 and f.qubits[0] not in in_pair:
            got = strongest_layer(res, f.qubits[0], False)
            t_n += 1
            t_ok += got == f.layer
            timing.append(dict(kind="single", q=list(f.qubits), prob=f.prob, layer=f.layer, found=got))
    c_ok = sum(attribute(flagged(res, "A", pr, True), flagged(res, "B", pr, True), flagged(res, "AB4", pr, True))
               == f.cause for pr, f in hot_pairs.items())
    drift = list(res.quiet_drift.values())
    return dict(t2_n=t_n, t2_ok=int(t_ok), t2_cases=timing, t6_pairs=len(hot_pairs), t6_ok=int(c_ok),
                t7_qubits=len(drift), t7_ok=int(sum(abs(z) < 4 for z in drift)))


def run_device(lay, seed, n_probe, n_eval, quiet=False, with_s=True, extra_n=()):
    dev = make_device(lay, seed, quiet=quiet)
    truth = with_errors(lay, dev.active(True, True))
    res = run(lay, dev, n_probe, seed + 1000)
    m_t = model(res)
    decs = {"B0": matching_for(lay.base),
            "P": matching_for(with_errors(lay, model_from_probe(res, ("AB4",)))),   # Part 1's rule, same data
            "P_T": matching_for(with_errors(lay, m_t)),
            "O": matching_for(truth)}
    if with_s:
        decs["S"] = syndrome_calibrated(lay, truth, res.total_shots, seed + 3000)
    for n in extra_n:
        r2 = res if n == n_probe else run(lay, dev, n, seed + 1000)
        decs[f"P_T@{n}"] = matching_for(with_errors(lay, model(r2)))
    ev = evaluate(truth, decs, n_eval, seed + 2000)
    rec = dict(seed=seed, n_features=len(dev.features), model_features=len(m_t), probe_shots_total=res.total_shots,
               probe_circuits=res.n_circuits, ler={k: ev.ler(k) for k in decs},
               fails={k: int(ev.fails[k].sum()) for k in decs})
    for better, worse in [("P_T", "B0"), ("P_T", "P"), ("P", "B0"), ("O", "B0"), ("P_T", "S"), ("S", "P_T"),
                          ("B0", "P_T")]:
        if better in decs and worse in decs:
            b, w, pv = ev.paired(better, worse)
            rec[f"{better}<{worse}"] = dict(only_better_wrong=b, only_worse_wrong=w, p=pv)
    lb, lo = ev.ler("B0"), ev.ler("O")
    for k in decs:
        if k not in ("B0", "O"):
            rec[f"gap_closure_{k}"] = (lb - ev.ler(k)) / (lb - lo) if lb > lo else None
    if not quiet:
        rec.update(score_device(dev, res))
    return rec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    args = ap.parse_args()
    t0 = time.time()
    if args.smoke:
        seeds, quiet_seed, n_probe, n_eval, out = [31, 32], 41, 5_000, 50_000, ROOT / "results" / "smoke_p1b"
        shot_curve = (2_000,)
    else:
        seeds, quiet_seed, n_probe, n_eval, out = list(range(301, 311)), 401, 20_000, 1_000_000, ROOT / "results" / "p1b"
        shot_curve = (2_000, 5_000, 20_000)
    out.mkdir(parents=True, exist_ok=True)
    R = {"config": dict(p=P_BASE, seeds=seeds, quiet_seed=quiet_seed, probe_shots=n_probe, eval_shots=n_eval,
                        alpha=ALPHA, contexts=[c.key for c in TCONTEXTS])}

    # T1: the engine's labels (sheet written and gated by experiments/p1b_engine.py; structure re-checked here)
    lab = labels()
    sheet = json.loads((ROOT / "data" / "P1B_engine.json").read_text(encoding="utf-8"))
    R["T1"] = dict(engine=sheet["engine"], coding=sheet["coding"], labels=lab, gate=sheet["gate"],
                   passed=len(set(lab.values())) == 8 and list(lab.values()) == sorted(lab.values())
                   and sheet["gate"]["agree"] and sheet["gate"]["complete"])
    print("T1", R["T1"]["passed"], lab, flush=True)

    lay5 = layout(5, 5, P_BASE)
    R["layout_d5"] = dict(data=len(lay5.data), pairs=len(lay5.pairs), single_settings=len(single_settings(lay5)),
                          pair_settings=len(pair_settings(lay5)))
    devs = []
    for s in seeds:
        rec = run_device(lay5, s, n_probe, n_eval, extra_n=shot_curve)
        devs.append(rec)
        print(f"d5 seed {s}: LER {{{', '.join(f'{k}: {v:.2e}' for k, v in rec['ler'].items())}}}  "
              f"T2 {rec['t2_ok']}/{rec['t2_n']}  [{time.time() - t0:.0f}s]", flush=True)
    R["d5"] = devs
    quiet = run_device(lay5, quiet_seed, n_probe, n_eval, quiet=True, with_s=False)
    R["quiet_d5"] = quiet
    print(f"quiet: {quiet['ler']}  model features {quiet['model_features']}", flush=True)

    tn, to = sum(r["t2_n"] for r in devs), sum(r["t2_ok"] for r in devs)
    R["T2"] = dict(cases=tn, right=to, fraction=to / tn if tn else None, passed=tn > 0 and to / tn >= 0.9)
    gc = [r["gap_closure_P_T"] for r in devs if r["gap_closure_P_T"] is not None]
    R["T3"] = dict(median_gap_closure=float(np.median(gc)), n=len(gc), excluded=len(devs) - len(gc), per_device=gc,
                   passed=float(np.median(gc)) >= 0.85)
    sig4 = sum(r["P_T<P"]["p"] < ALPHA for r in devs)
    R["T4"] = dict(significant=sig4, passed=sig4 >= 8)
    R["T5"] = dict(p_P_T_worse=quiet["B0<P_T"]["p"], ler=quiet["ler"], model_features=quiet["model_features"],
                   passed=quiet["B0<P_T"]["p"] >= ALPHA)
    cn, co = sum(r["t6_pairs"] for r in devs), sum(r["t6_ok"] for r in devs)
    R["T6"] = dict(pairs=cn, right=co, passed=cn > 0 and co / cn >= 0.9)
    dn, do = sum(r["t7_qubits"] for r in devs), sum(r["t7_ok"] for r in devs)
    R["T7"] = dict(qubits=dn, within=do, passed=do / dn >= 0.99)

    gs = [r["gap_closure_S"] for r in devs if r.get("gap_closure_S") is not None]
    R["E1"] = dict(median_gap_closure_S=float(np.median(gs)),
                   P_T_sig_better_than_S=sum(r["P_T<S"]["p"] < ALPHA for r in devs),
                   S_sig_better_than_P_T=sum(r["S<P_T"]["p"] < ALPHA for r in devs),
                   median_gap_closure_P=float(np.median([r["gap_closure_P"] for r in devs
                                                         if r["gap_closure_P"] is not None])))
    R["E2"] = {str(n): float(np.median([r[f"gap_closure_P_T@{n}"] for r in devs
                                        if r.get(f"gap_closure_P_T@{n}") is not None])) for n in shot_curve}
    lay3 = layout(3, 3, P_BASE)
    d3r = [run_device(lay3, s, n_probe, n_eval) for s in seeds]
    R["d3"] = d3r
    R["E3"] = dict(median_gap_closure_P_T=med([r["gap_closure_P_T"] for r in d3r]),
                   median_gap_closure_P=med([r["gap_closure_P"] for r in d3r]),
                   median_gap_closure_S=med([r.get("gap_closure_S") for r in d3r]),
                   oracle_not_better=sum(r["gap_closure_P_T"] is None for r in d3r),
                   P_T_sig_better_than_B0=sum(r["P_T<B0"]["p"] < ALPHA for r in d3r))
    ls = R["layout_d5"]
    R["E4"] = dict(circuits_d5=(ls["single_settings"] + ls["pair_settings"]) * len(TCONTEXTS),
                   shots_per_circuit=n_probe,
                   total_shots_d5=(ls["single_settings"] + ls["pair_settings"]) * len(TCONTEXTS) * n_probe)
    R["seconds"] = time.time() - t0

    def plain(o):
        if isinstance(o, np.generic):
            return o.item()
        raise TypeError(type(o))
    (out / "results.json").write_text(json.dumps(R, indent=1, default=plain), encoding="utf-8")
    for k in ["T1", "T2", "T3", "T4", "T5", "T6", "T7"]:
        print(k, "PASS" if R[k]["passed"] else "FAIL",
              {x: y for x, y in R[k].items() if x not in ("passed", "labels", "gate", "per_device")})
    for k in ["E1", "E2", "E3", "E4"]:
        print(k, R[k])


if __name__ == "__main__":
    main()
