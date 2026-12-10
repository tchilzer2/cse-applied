"""Phase 1, Part 2a follow-up Z: a direct test of the preview run's strongest lead (EXPLORATORY_P2A.md, X2): a
sentinel picks up phase when a neighbouring helper sits in |1> for unequal times on the two sides of its echo.

Each sentinel: |+>, wait T/2, echo X, wait T/2, read in X (ideal 0), exactly as in the probe but with no gates and
no mid-circuit measurement. Helpers on one side of every sentinel (left: helper i-1, right: helper i) are flipped to
|1> by an X at the start and
  half  - flipped back at the echo (|1> for the first half only): a coupling zeta gives phase 2 pi zeta T/2, extra
          flip probability sin^2(pi zeta T/2);
  full  - left in |1> (both halves): the echo cancels a static coupling, no extra flips;
  none  - no helper flipped (baseline).
Circuits: 2 settings x 2 sides x (half, full) + 2 settings x none = 10. Helpers are read at the end too (T1 check).

    python experiments/p2a_zz.py check                 # ideal readings all 0; a planted coupling is recovered (Aer)
    python experiments/p2a_zz.py submit --submit       # SPENDS IBM TIME (author's go)
    python experiments/p2a_zz.py analyse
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
from csea.chip import CHAIN_LEN, N_DATA, N_HELP, dpos, hpos, load_chain, sentinels  # noqa: E402

OUT = ROOT / "results" / "p2a"
HALF_DT = 2400                 # each half of the wait, in dt (4 ns): 9.6 us. sin^2(pi zeta T/2) peaks at zeta = 26 kHz,
                               # so couplings up to 26 kHz are read without ambiguity (13 us halves would alias at 19 kHz,
                               # near the preview's rough estimate for the strongest pairs); 5 kHz gives ~2% extra flips
SHOTS = 600
CIRCS = [(s, side, mode) for s in ("even", "odd") for side in ("left", "right") for mode in ("half", "full")] + \
        [("even", "-", "none"), ("odd", "-", "none")]


def helper_of(i: int, side: str) -> int | None:
    j = i - 1 if side == "left" else i
    return j if 0 <= j < N_HELP else None


def circuit(setting, side, mode, plant: dict | None = None):
    """plant: {(data, helper): theta} adds RZZ(theta) in EACH half (a static coupling; simulation check only). The
    sentinel's phase then differs by 2 theta per half between helper |0> and |1>, so theta = pi zeta T/2."""
    from qiskit import ClassicalRegister, QuantumCircuit, QuantumRegister
    q = QuantumRegister(CHAIN_LEN, "q")
    sen = sentinels(setting)
    cs, ch = ClassicalRegister(len(sen), "sen"), ClassicalRegister(N_HELP, "hlp")
    qc = QuantumCircuit(q, cs, ch, name=f"zz_{setting}_{side}_{mode}")
    hs = [] if mode == "none" else [j for j in (helper_of(i, side) for i in sen) if j is not None]
    for i in sen:
        qc.h(dpos(i))
    for j in hs:
        qc.x(hpos(j))
    qc.barrier()
    for p in range(CHAIN_LEN):
        qc.delay(HALF_DT, p, unit="dt")
    if plant:
        for (i, j), th in plant.items():
            if i in sen:
                qc.rzz(th, dpos(i), hpos(j))
    qc.barrier()
    for i in sen:
        qc.x(dpos(i))
    if mode == "half":
        for j in hs:
            qc.x(hpos(j))
    qc.barrier()
    for p in range(CHAIN_LEN):
        qc.delay(HALF_DT, p, unit="dt")
    if plant:
        for (i, j), th in plant.items():
            if i in sen:
                qc.rzz(th, dpos(i), hpos(j))
    qc.barrier()
    for k, i in enumerate(sen):
        qc.h(dpos(i))
        qc.measure(dpos(i), cs[k])
    for j in range(N_HELP):
        qc.measure(hpos(j), ch[j])
    return qc


def zeta_from(p_half, p_none, t_half_s):
    """Extra flip q from XOR composition, then |zeta| = asin(sqrt(q)) / (pi T/2) in Hz (sign is not seen)."""
    q = (1 - (1 - 2 * p_half) / max(1 - 2 * p_none, 1e-9)) / 2
    q = min(max(q, 0.0), 0.5)
    return q, math.asin(math.sqrt(q)) / (math.pi * t_half_s)


def analyse_counts(bits: dict, dt: float) -> dict:
    """bits[(setting, side, mode)] = (sen bool array, hlp bool array)."""
    t_half = HALF_DT * dt
    pairs = []
    for s in ("even", "odd"):
        sen = sentinels(s)
        base = bits[(s, "-", "none")][0]
        for side in ("left", "right"):
            for col, i in enumerate(sen):
                j = helper_of(i, side)
                if j is None:
                    continue
                row = dict(setting=s, data=i, helper=j, side=side)
                pn = float(base[:, col].mean())
                for mode in ("half", "full"):
                    x = bits[(s, side, mode)][0][:, col]
                    p = float(x.mean())
                    se = math.sqrt(p * (1 - p) / len(x) + pn * (1 - pn) / len(base))
                    row[f"p_{mode}"] = p
                    row[f"z_{mode}"] = (p - pn) / max(se, 1e-9)
                    row[f"helper_still_1_{mode}"] = float(bits[(s, side, mode)][1][:, j].mean())
                row["p_none"] = pn
                q, zeta = zeta_from(row["p_half"], pn, t_half)
                row["q_extra_half"], row["zeta_khz"] = q, zeta / 1e3
                pairs.append(row)
    return dict(t_half_us=t_half * 1e6, pairs=pairs)


def cmd_check(a):
    from qiskit import transpile
    from qiskit_aer import AerSimulator
    ch = load_chain(ROOT / "data" / "P2A_chain.json")
    sim = AerSimulator(method="statevector")
    rng_seed = 11
    ok = True
    # 1) ideal readings all 0 (no plant)
    for s, side, mode in CIRCS:
        res = sim.run(transpile(circuit(s, side, mode), sim, optimization_level=0), shots=50, seed_simulator=rng_seed).result()
        for k in res.get_counts():
            if set(k.split(" ")[-1]) != {"0"}:
                ok = False
    print("ideal sentinel readings all 0:", ok)
    # 2) a planted coupling on two pairs is recovered from 'half' and cancelled in 'full'
    zeta = 20e3
    t_half = HALF_DT * ch["dt"]
    theta = math.pi * zeta * t_half                    # per half; expected extra flip in 'half' = sin^2(pi zeta T/2)
    plant = {(4, 3): theta, (7, 6): theta}
    print(f"planted zeta {zeta/1e3:.0f} kHz on (d4,h3) and (d7,h6): expected extra flip {math.sin(theta)**2:.3f}")
    bits = {}
    for s, side, mode in CIRCS:
        qc = circuit(s, side, mode, plant)
        res = sim.run(transpile(qc, sim, optimization_level=0), shots=4000, seed_simulator=rng_seed, memory=True).result()
        mem = res.get_memory()
        hl = np.array([[c == "1" for c in m.split(" ")[0][::-1]] for m in mem])
        se = np.array([[c == "1" for c in m.split(" ")[1][::-1]] for m in mem])
        bits[(s, side, mode)] = (se, hl)
    r = analyse_counts(bits, ch["dt"])
    for p in r["pairs"]:
        if (p["data"], p["helper"]) in plant or abs(p["z_half"]) > 3 or abs(p["z_full"]) > 3:
            print({k: (round(v, 3) if isinstance(v, float) else v) for k, v in p.items()})
    rep = dict(ideal_all_zero=ok, planted_zeta_khz=zeta / 1e3, recovered=[p for p in r["pairs"] if (p["data"], p["helper"]) in plant],
               t_half_us=r["t_half_us"])
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "zz_check.json").write_text(json.dumps(rep, indent=1), encoding="utf-8")


def cmd_submit(a):
    if not a.submit:
        sys.exit("Refusing: this step spends IBM processor time. Add --submit only with the author's explicit go.")
    from qiskit import transpile
    from qiskit_ibm_runtime import QiskitRuntimeService, SamplerV2
    ch = load_chain(ROOT / "data" / "P2A_chain.json")
    b = QiskitRuntimeService().backend(ch["backend"])
    pubs = [(transpile(circuit(*c), backend=b, initial_layout=ch["chain"], optimization_level=0,
                       scheduling_method="alap"),) for c in CIRCS]
    smp = SamplerV2(mode=b)
    smp.options.dynamical_decoupling.enable = False
    smp.options.twirling.enable_gates = False
    smp.options.twirling.enable_measure = False
    job = smp.run(pubs, shots=SHOTS)
    rec = dict(job=job.job_id(), backend=b.name, chain=ch["chain"], shots=SHOTS, circuits=CIRCS,
               submitted=time.strftime("%Y-%m-%dT%H:%M:%S"))
    (OUT / "zz_job.json").write_text(json.dumps(rec, indent=1), encoding="utf-8")
    print("submitted", job.job_id(), "on", b.name, f"({len(CIRCS)} circuits x {SHOTS} shots)")


def cmd_analyse(a):
    from qiskit_ibm_runtime import QiskitRuntimeService
    ch = load_chain(ROOT / "data" / "P2A_chain.json")
    rec = json.loads((OUT / "zz_job.json").read_text(encoding="utf-8"))
    job = QiskitRuntimeService().job(rec["job"])
    res, m = job.result(), job.metrics()
    bits, raw = {}, {}
    for c, pub in zip([tuple(x) for x in rec["circuits"]], res):
        se, hl = pub.data.sen.to_bool_array(order="little"), pub.data.hlp.to_bool_array(order="little")
        bits[c] = (se, hl)
        raw["_".join(c).replace("-", "x") + "_sen"], raw["_".join(c).replace("-", "x") + "_hlp"] = se, hl
    np.savez_compressed(OUT / "raw_zz.npz", **raw)
    r = analyse_counts(bits, ch["dt"])
    u = m.get("usage", {})
    r.update(job=rec["job"], charged_seconds=u.get("qpu_charge_time_seconds"), resource_units=u.get("value"))
    (OUT / "zz_result.json").write_text(json.dumps(r, indent=1), encoding="utf-8")
    for p in r["pairs"]:
        print({k: (round(v, 3) if isinstance(v, float) else v) for k, v in p.items()})
    print("charged", r["charged_seconds"], "s,", r["resource_units"], "RU")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check")
    p = sub.add_parser("submit"); p.add_argument("--submit", action="store_true")
    sub.add_parser("analyse")
    a = ap.parse_args()
    {"check": cmd_check, "submit": cmd_submit, "analyse": cmd_analyse}[a.cmd](a)


if __name__ == "__main__":
    main()
