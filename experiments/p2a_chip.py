"""Phase 1, Part 2a: the sentinel probe on an IBM chip. Fixed in PREDICTIONS_P2A.md.

Free steps (no processor time; reading calibration data and simulating):
    python experiments/p2a_chip.py pick --backend ibm_kingston     # choose the 21-qubit line from today's calibration
    python experiments/p2a_chip.py check  --chain data/P2A_chain.json  # build + transpile all circuits; equal lengths;
                                                                        # ideal readings all 0; cost estimate
    python experiments/p2a_chip.py rehearse --chain data/P2A_chain.json  # simulated copy of the chip (Stim)

Steps that SPEND IBM PROCESSOR TIME (run only with the author's explicit go, and only with --submit):
    python experiments/p2a_chip.py pilot --chain data/P2A_chain.json --submit
    python experiments/p2a_chip.py main  --chain data/P2A_chain.json --submit --cap 150
    python experiments/p2a_chip.py analyse --job <job id>
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from csea.chip import (CTX_NAMES, ROUNDS, SIG, Plant, analyse, durations_of, flags, load_chain,  # noqa: E402
                       noise_of, pick_chain, qiskit_circuit, schedule, sentinels, stim_sample)
from csea.timing import labels  # noqa: E402

SETTINGS = ("even", "odd")
MAIN_SHOTS = 10_000          # per circuit per pass; 2 passes -> 20,000 per context per sentinel
PILOT_SHOTS = 700            # preview run (amendment 2026-12-10): main layout, 32 circuits, ~9.6 s
MS_PER_SHOT_PRIOR = 0.34     # worst rate seen in the author's 22 past jobs (0.27-0.34 ms per shot)
JOB_OVERHEAD_S = 3.0
OUT = ROOT / "results" / "p2a"


def engine_labels() -> dict:
    lab = labels()                       # by context key of Part 1b; re-key by level for the 2 x 2 x 2 design
    ticks = list(lab.values())
    return {CTX_NAMES[lev]: ticks[lev] for lev in range(8)}


def service():
    from qiskit_ibm_runtime import QiskitRuntimeService
    return QiskitRuntimeService()


def transpiled(chain, backend):
    from qiskit import transpile
    d = durations_of(chain)
    circs = {}
    for s in SETTINGS:
        for lev in range(8):
            qc = qiskit_circuit(s, lev, d)
            circs[(s, lev)] = transpile(qc, backend=backend, initial_layout=chain["chain"], optimization_level=0,
                                        scheduling_method="alap")
    return circs


def cmd_pick(a):
    b = service().backend(a.backend)
    ch = pick_chain(b)
    OUT.mkdir(parents=True, exist_ok=True)
    p = ROOT / "data" / "P2A_chain.json"
    p.write_text(json.dumps(ch, indent=1), encoding="utf-8")
    print(f"{ch['backend']}: chain {ch['chain']}\n  calibrated {ch['calibrated']}\n  CZ error median "
          f"{np.median(list(ch['cz_error'].values())):.4f} max {max(ch['cz_error'].values()):.4f}; readout median "
          f"{np.median(ch['readout']):.4f} max {max(ch['readout']):.4f}; T2 median {np.median(ch['t2']) * 1e6:.0f} us "
          f"min {min(ch['t2']) * 1e6:.0f} us\nwrote {p}")


def cmd_check(a):
    from qiskit_aer import AerSimulator
    ch = load_chain(a.chain)
    b = service().backend(ch["backend"])
    circs = transpiled(ch, b)
    rep = {"durations_dt": {}, "ideal_all_zero": {}, "n_cz": {}, "n_mid_measure": {}}
    for s in SETTINGS:
        durs = []
        for lev in range(8):
            c = circs[(s, lev)]
            durs.append(int(c.estimate_duration(b.target, unit="dt")))
            ops = c.count_ops()
            rep["n_cz"][f"{s}/{CTX_NAMES[lev]}"] = int(ops.get("cz", 0))
            rep["n_mid_measure"][f"{s}/{CTX_NAMES[lev]}"] = int(ops.get("measure", 0)) - len(sentinels(s))
        rep["durations_dt"][s] = durs
    # ideal readings: the logical circuits, noiseless (stabilizer method; delays are identities)
    sim = AerSimulator(method="stabilizer")
    from qiskit import transpile
    for s in SETTINGS:
        for lev in range(8):
            qc = qiskit_circuit(s, lev, durations_of(ch))
            res = sim.run(transpile(qc, sim, optimization_level=0), shots=200, seed_simulator=7).result()
            mem = res.get_counts()
            ok = all(k.split(" ")[0] == "0" * len(sentinels(s)) for k in mem)  # 'sen' is the last register -> first
            rep["ideal_all_zero"][f"{s}/{CTX_NAMES[lev]}"] = bool(ok)
    dt = ch["dt"]
    t_circ = max(max(v) for v in rep["durations_dt"].values()) * dt
    shots_main = 2 * 16 * MAIN_SHOTS
    est = shots_main * MS_PER_SHOT_PRIOR / 1000 + 2 * JOB_OVERHEAD_S
    rep["circuit_length_us"] = t_circ * 1e6
    rep["equal_length_per_setting"] = {s: len(set(v)) == 1 for s, v in rep["durations_dt"].items()}
    rep["main_shots"] = shots_main
    rep["estimated_seconds_main"] = est
    rep["estimated_seconds_pilot"] = 2 * PILOT_SHOTS * MS_PER_SHOT_PRIOR / 1000 + JOB_OVERHEAD_S
    rep["engine_labels"] = engine_labels()
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "check.json").write_text(json.dumps(rep, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in rep.items() if k not in ("n_cz", "n_mid_measure")}, indent=1))
    print("CZ counts:", rep["n_cz"])
    print("mid-circuit measurements:", rep["n_mid_measure"])


REHEARSAL_PLANTS = [Plant(3, 0b100, 0.002), Plant(4, 0b100, 0.004), Plant(6, 0b001, 0.0015), Plant(7, 0b010, 0.003),
                    Plant(8, 0b011, 0.002), Plant(5, 0b101, 0.003), Plant(9, 0b111, 0.004)]


def rehearse_once(ch, plants, shots, seed):
    nz = noise_of(ch)
    bits = {}
    k = 0
    for s in SETTINGS:
        for lev in range(8):
            for pa in (0, 1):
                bits[(s, lev, pa)] = stim_sample(s, lev, nz, shots, seed + k, plants)
                k += 1
    return analyse(bits)


def cmd_rehearse(a):
    ch = load_chain(a.chain)
    t0 = time.time()
    null = rehearse_once(ch, (), MAIN_SHOTS, 100)
    plant = rehearse_once(ch, REHEARSAL_PLANTS, MAIN_SHOTS, 200)
    fn = flags(null)
    false_null = sum(len(v) for v in fn.values())
    fp = flags(plant)
    truth = {}
    for pl in REHEARSAL_PLANTS:
        q10 = (1 - (1 - 2 * pl.per_round) ** ROUNDS) / 2
        truth.setdefault(pl.data, {})[CTX_NAMES[pl.mask]] = q10
    found = [(i, c) for i, cs in truth.items() for c in cs if c in fp.get(i, [])]
    missed = [(i, c) for i, cs in truth.items() for c in cs if c not in fp.get(i, [])]
    extra = [(i, c) for i, cs in fp.items() for c in cs if c not in truth.get(i, {})]
    se = {c: float(np.median([s["channels"][c][1] for s in null["sentinel"].values()])) for c in CTX_NAMES[1:]}
    rep = dict(
        noise="Pauli-twirled T1/T2 idling per slot, CZ depolarizing at the reported error, sentinel readout flips; "
              "chain calibration from " + ch["calibrated"],
        background_p_quiet={i: s["p"][0] for i, s in null["sentinel"].items()},
        median_SE_per_channel=se,
        detection_floor_z4_per_10_rounds={c: 4 * v for c, v in se.items()},
        detection_floor_z4_per_round={c: (1 - (1 - 8 * v) ** (1 / ROUNDS)) / 2 for c, v in se.items()},
        null_false_flags=false_null, null_cells=7 * len(null["sentinel"]),
        null_locality_max_abs_z=max(abs(x["z"]) for x in null["locality"]),
        null_drift_max_abs_z=max(abs(x["z"]) for x in null["drift"]),
        planted={f"d{i}": {c: round(v, 5) for c, v in cs.items()} for i, cs in truth.items()},
        planted_estimates={f"d{i}": {c: [round(x, 5) for x in plant["sentinel"][i]["channels"][c]] for c in cs}
                           for i, cs in truth.items()},
        planted_found=len(found), planted_missed=missed, extra_flags=extra, seconds=time.time() - t0)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "rehearsal.json").write_text(json.dumps(rep, indent=1, default=str), encoding="utf-8")
    print(json.dumps(rep, indent=1, default=str))


def _sampler(backend):
    from qiskit_ibm_runtime import SamplerV2
    smp = SamplerV2(mode=backend)
    smp.options.dynamical_decoupling.enable = False   # nothing may touch the idle sentinels
    smp.options.twirling.enable_gates = False
    smp.options.twirling.enable_measure = False
    return smp


def cmd_submit(a, which):
    if not a.submit:
        sys.exit("Refusing: this step spends IBM processor time. Add --submit only with the author's explicit go.")
    ch = load_chain(a.chain)
    svc = service()
    b = svc.backend(ch["backend"])
    circs = transpiled(ch, b)
    if which == "pilot":
        # amendment 2026-12-10 (PREDICTIONS_P2A.md): the pilot is a preview run with the main run's exact layout
        shots = PILOT_SHOTS
        est = 2 * 16 * shots * a.ms_per_shot / 1000 + JOB_OVERHEAD_S
        if est > a.cap:
            sys.exit(f"Preview estimated {est:.1f} s, over the cap of {a.cap} s; not submitted.")
        print(f"preview: {shots} shots per circuit x 32 circuits, estimated {est:.1f} s (cap {a.cap} s)")
        order = [(s, lev) for s in SETTINGS for lev in range(8)]
        meta = [(s, lev, 0) for s, lev in order] + [(s, lev, 1) for s, lev in reversed(order)]
        pubs = [(circs[(s, lev)],) for s, lev, _ in meta]
    else:
        shots = MAIN_SHOTS
        est = 2 * 16 * shots * a.ms_per_shot / 1000 + JOB_OVERHEAD_S
        if est > a.cap:     # fit the cap (rule fixed in PREDICTIONS_P2A.md): fewer shots, never more seconds
            shots = int((a.cap - JOB_OVERHEAD_S) * 1000 / (32 * a.ms_per_shot) // 1000 * 1000)
            if shots < 5_000:
                sys.exit(f"Even 5,000 shots per circuit would exceed the cap of {a.cap} s; not submitted.")
            est = 2 * 16 * shots * a.ms_per_shot / 1000 + JOB_OVERHEAD_S
        print(f"main: {shots} shots per circuit x 32 circuits, estimated {est:.0f} s (cap {a.cap} s)")
        order = [(s, lev) for s in SETTINGS for lev in range(8)]
        meta = [(s, lev, 0) for s, lev in order] + [(s, lev, 1) for s, lev in reversed(order)]
        pubs = [(circs[(s, lev)],) for s, lev, _ in meta]
    job = _sampler(b).run(pubs, shots=shots)
    OUT.mkdir(parents=True, exist_ok=True)
    rec = dict(which=which, job=job.job_id(), backend=b.name, chain=ch["chain"], shots=shots,
               meta=meta, submitted=time.strftime("%Y-%m-%dT%H:%M:%S"), engine_labels=engine_labels())
    (OUT / f"{which}_job.json").write_text(json.dumps(rec, indent=1), encoding="utf-8")
    print("submitted", which, job.job_id(), "on", b.name)


def cmd_analyse(a):
    svc = service()
    rec = json.loads((OUT / f"{a.which}_job.json").read_text(encoding="utf-8"))
    job = svc.job(rec["job"])
    res = job.result()
    m = job.metrics()
    bits, raw = {}, {}
    for (s, lev, pa), pub in zip(rec["meta"], res):
        arr = pub.data.sen.to_bool_array(order="little")      # column k = sentinel k
        bits[(s, lev, pa)] = arr
        raw[f"{s}_{lev}_{pa}_sen"] = arr
        raw[f"{s}_{lev}_{pa}_mid"] = pub.data.mid.to_bool_array(order="little")   # column r*10 + j: round r, helper j
    OUT.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(OUT / f"raw_{a.which}.npz", **raw)    # every shot, for re-analysis without IBM
    usage = m.get("usage", {})
    out = dict(job=rec["job"], backend=rec["backend"], charged_seconds=usage.get("qpu_charge_time_seconds"),
               resource_units=usage.get("value"), shots_total=sum(len(v) for v in bits.values()))
    r = analyse(bits)
    out["analysis"] = r
    out["flags"] = flags(r)
    if a.which == "pilot":
        out["note"] = "PREVIEW (amendment 2026-12-10): main layout at fewer shots; not scored"
        out["ms_per_shot"] = 1000 * out["charged_seconds"] / out["shots_total"] if out["charged_seconds"] else None
        quiet = [p for i, s in r["sentinel"].items() for p in [s["p"][0]]]
        out["quiet_by_sentinel"] = {i: s["p"][0] for i, s in r["sentinel"].items()}
        out["stop_rule_passed"] = max(quiet) <= 0.25          # PREDICTIONS_P2A.md: above 25% -> no main run
        if out["ms_per_shot"]:
            # charged seconds include the job's fixed overhead, so this per-shot rate is an overestimate (safe side)
            out["main_estimate_seconds_at_10k"] = 32 * MAIN_SHOTS * out["ms_per_shot"] / 1000 + JOB_OVERHEAD_S
    (OUT / f"{a.which}_result.json").write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")
    print(json.dumps({k: v for k, v in out.items() if k != "analysis"}, indent=1, default=str))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("pick"); p.add_argument("--backend", default="ibm_kingston")
    for name in ("check", "rehearse", "pilot", "main"):
        p = sub.add_parser(name)
        p.add_argument("--chain", default=str(ROOT / "data" / "P2A_chain.json"))
        p.add_argument("--submit", action="store_true")
        p.add_argument("--cap", type=float, default=150.0)
        p.add_argument("--ms-per-shot", type=float, default=MS_PER_SHOT_PRIOR)
    p = sub.add_parser("analyse"); p.add_argument("which", choices=["pilot", "main"])
    a = ap.parse_args()
    {"pick": cmd_pick, "check": cmd_check, "rehearse": cmd_rehearse,
     "pilot": lambda x: cmd_submit(x, "pilot"), "main": lambda x: cmd_submit(x, "main"),
     "analyse": cmd_analyse}[a.cmd](a)


if __name__ == "__main__":
    main()
