"""Phase 1, Part 2a: the sentinel probe on an IBM chip (a 21-qubit line).

Layout. A line of 21 connected physical qubits, positions 0..20: data qubits d_i at even positions 2i (i = 0..10),
helper qubits h_j at odd positions 2j + 1 (j = 0..9), as in a repetition code. Helper h_j sits between d_j and d_j+1.

Settings. "even": sentinels are d_0, d_2, ..., d_10 (6); "odd": d_1, d_3, ..., d_9 (5). Every data qubit is a sentinel
in exactly one setting. The other data qubits are active. A sentinel never takes part in a gate: helpers skip their
CZ with it.

One round (all contexts, identical slot structure and length):
    H on helpers | slot A: CZ(h_j, d_j)   | slot B: CZ(h_j, d_j+1) | H on helpers | slot M: measure helpers
A CZ that touches a sentinel never runs. A CZ that is switched off by the context, and a helper measurement that is
switched off, are replaced by a delay of exactly the same length, so every context lasts exactly as long.
So for a sentinel d_i: factor A runs the gate on its LEFT (h_i-1 with d_i-1), factor B the gate on its RIGHT (h_i with
d_i+1), factor M the measurement of the helpers on both sides.

Sentinel. |+> at the start, a spin echo (X) after half the rounds, H and measure at the end. Ideal reading 0. A
stochastic phase error on the sentinel flips the reading; slow detuning and phase shifts that are the same in both
halves cancel in the echo (so the probe sees incoherent, not static coherent, phase errors).

Contexts. The 2 x 2 x 2 design (A, B, M on/off) = 8 contexts, labelled by the engine's 8 ticks
(level = A + 2B + 4M; csea.timing.labels gives the ticks by level).

Estimates. With p_c the sentinel's reading in context c and L(c) = log(1 - 2 p_c), independent error channels compose by
XOR, so L(c) = L(quiet) + sum over non-empty S subset of c of g_S, where g_S = log(1 - 2 q_S) and q_S is the flip
probability of a channel present only when every factor in S is on. Moebius inversion recovers every g_S exactly:
g_S = sum over T subset of S of (-1)^(|S|-|T|) L(T).
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from itertools import combinations
from pathlib import Path

import numpy as np

N_DATA, N_HELP = 11, 10
CHAIN_LEN = N_DATA + N_HELP
ROUNDS = 10
SIG = 4.0
FACTORS = ("A", "B", "M")
CTX_NAMES = ["quiet", "A", "B", "AB", "M", "AM", "BM", "ABM"]       # index = level = A + 2B + 4M
SUBSETS = [s for s in range(1, 8)]                                   # channel masks; name via CTX_NAMES


def dpos(i: int) -> int:
    return 2 * i


def hpos(j: int) -> int:
    return 2 * j + 1


def sentinels(setting: str) -> list[int]:
    return [i for i in range(N_DATA) if i % 2 == (0 if setting == "even" else 1)]


@dataclass
class Slot:
    name: str
    ops: list = field(default_factory=list)   # ("h"|"x", pos) / ("cz"|"idle_cz", p1, p2) / ("meas"|"idle_meas", pos)


def schedule(setting: str, level: int, rounds: int = ROUNDS) -> list[Slot]:
    a, b, m = bool(level & 1), bool(level & 2), bool(level & 4)
    sen = set(sentinels(setting))
    active = [i for i in range(N_DATA) if i not in sen]
    slots = [Slot("prep", [("h", dpos(i)) for i in range(N_DATA)])]
    for r in range(rounds):
        if r == rounds // 2:
            slots.append(Slot("echo", [("x", dpos(i)) for i in sorted(sen)]))
        slots.append(Slot(f"r{r}h1", [("h", hpos(j)) for j in range(N_HELP)]))
        slots.append(Slot(f"r{r}A", [("cz" if a else "idle_cz", hpos(j), dpos(j)) for j in range(N_HELP) if j in active]))
        slots.append(Slot(f"r{r}B", [("cz" if b else "idle_cz", hpos(j), dpos(j + 1)) for j in range(N_HELP)
                                     if j + 1 in active]))
        slots.append(Slot(f"r{r}h2", [("h", hpos(j)) for j in range(N_HELP)]))
        slots.append(Slot(f"r{r}M", [("meas" if m else "idle_meas", hpos(j)) for j in range(N_HELP)]))
    slots.append(Slot("final", [("h", dpos(i)) for i in sorted(sen)]))
    slots.append(Slot("read", [("read", dpos(i)) for i in sorted(sen)]))
    return slots


# ---------------------------------------------------------------- Qiskit circuits (hardware)

def qiskit_circuit(setting: str, level: int, durations: dict, rounds: int = ROUNDS):
    """Logical circuit on 21 virtual qubits (virtual k = chain position k). durations: {"cz": {(p1, p2): dt},
    "meas": {p: dt}} in units of dt, keyed by chain positions."""
    from qiskit import ClassicalRegister, QuantumCircuit, QuantumRegister
    q = QuantumRegister(CHAIN_LEN, "q")
    mid = ClassicalRegister(rounds * N_HELP, "mid")
    sen_list = sentinels(setting)
    sen = ClassicalRegister(len(sen_list), "sen")
    qc = QuantumCircuit(q, mid, sen, name=f"p2a_{setting}_{CTX_NAMES[level]}")
    mi = 0
    for sl in schedule(setting, level, rounds):
        for op in sl.ops:
            k = op[0]
            if k == "h":
                qc.h(op[1])
            elif k == "x":
                qc.x(op[1])
            elif k == "cz":
                qc.cz(op[1], op[2])
            elif k == "idle_cz":
                d = durations["cz"][tuple(sorted((op[1], op[2])))]
                qc.delay(d, op[1], unit="dt")
                qc.delay(d, op[2], unit="dt")
            elif k == "meas":
                qc.measure(op[1], mid[mi])
                mi += 1
            elif k == "idle_meas":
                qc.delay(durations["meas"][op[1]], op[1], unit="dt")
                mi += 1
            elif k == "read":
                qc.measure(op[1], sen[sen_list.index(op[1] // 2)])
        qc.barrier()
    return qc


# ---------------------------------------------------------------- Stim copy of the chip (rehearsal)

@dataclass
class Noise:
    t1: list[float]          # seconds, by chain position
    t2: list[float]
    readout: list[float]
    cz: dict                 # (p1, p2) -> error
    slot_time: dict          # slot kind -> seconds: "h", "x", "cz", "meas"


@dataclass(frozen=True)
class Plant:
    data: int                # data index i
    mask: int                # channel: present only when every factor in mask is on
    per_round: float         # flip probability per round (Z error on the data qubit)


def _idle(t1, t2, t):
    px = (1 - math.exp(-t / t1)) / 4
    pz = max((1 - math.exp(-t / t2)) / 2 - px, 0.0)
    return px, px, pz


def stim_circuit(setting: str, level: int, noise: Noise, plants=(), rounds: int = ROUNDS):
    import stim
    c = stim.Circuit()
    sen_list = sentinels(setting)
    allq = list(range(CHAIN_LEN))
    c.append("R", allq)
    for sl in schedule(setting, level, rounds):
        kinds = {op[0] for op in sl.ops}
        if not sl.ops:
            continue
        t = (noise.slot_time["cz"] if kinds & {"cz", "idle_cz"} else noise.slot_time["meas"]
             if kinds & {"meas", "idle_meas"} else noise.slot_time["x"] if "x" in kinds else noise.slot_time["h"])
        for op in sl.ops:
            k = op[0]
            if k in ("h", "x"):
                c.append(k.upper(), [op[1]])
            elif k == "cz":
                c.append("CZ", [op[1], op[2]])
                c.append("DEPOLARIZE2", [op[1], op[2]], noise.cz[tuple(sorted((op[1], op[2])))])
            elif k == "meas":
                c.append("M", [op[1]])
            elif k == "read":
                c.append("M", [op[1]], noise.readout[op[1]])
        if sl.name != "read":
            for p in allq:
                px, py, pz = _idle(noise.t1[p], noise.t2[p], t)
                c.append("PAULI_CHANNEL_1", [p], [px, py, pz])
        if sl.name.endswith("M"):          # end of a round: planted crosstalk on data qubits
            for pl in plants:
                if (level & pl.mask) == pl.mask:
                    c.append("Z_ERROR", [dpos(pl.data)], pl.per_round)
    return c, [dpos(i) for i in sen_list]


def stim_sample(setting, level, noise, shots, seed, plants=()):
    c, read = stim_circuit(setting, level, noise, plants)
    s = c.compile_sampler(seed=seed).sample(shots).astype(bool)
    return s[:, -len(read):]                  # the final 'read' measurements, in sentinel order


# ---------------------------------------------------------------- analysis

def _L(p):
    return math.log(max(1 - 2 * p, 1e-12))


def _varL(p, n):
    return 4 * p * (1 - p) / (n * max(1 - 2 * p, 1e-6) ** 2)


def channels(p_by_level: list[float], n: int) -> dict[str, tuple[float, float, float]]:
    """Moebius inversion: channel name -> (q, SE, z). p_by_level: reading of one sentinel in the 8 contexts."""
    L = [_L(p) for p in p_by_level]
    V = [_varL(p, n) for p in p_by_level]
    out = {}
    for S in SUBSETS:
        subs = [T for T in range(8) if T & ~S == 0]
        g = sum((-1) ** (bin(S).count("1") - bin(T).count("1")) * L[T] for T in subs)
        se_g = math.sqrt(sum(V[T] for T in subs))
        q = (1 - math.exp(g)) / 2
        se = math.exp(g) / 2 * se_g
        out[CTX_NAMES[S]] = (q, se, q / se if se > 0 else 0.0)
    return out


def predicted_p(p0: float, q_by_mask: dict[int, float], level: int) -> float:
    f = 1 - 2 * p0
    for S, qs in q_by_mask.items():
        if (level & S) == S:
            f *= 1 - 2 * qs
    return (1 - f) / 2


def analyse(bits: dict) -> dict:
    """bits[(setting, level, pass)] = bool array (shots x sentinels). Returns per-sentinel channels, locality and
    drift statistics."""
    out = {"sentinel": {}, "locality": [], "drift": []}
    for setting in ("even", "odd"):
        sen = sentinels(setting)
        passes = sorted({k[2] for k in bits if k[0] == setting})
        for col, i in enumerate(sen):
            ps, n = [], None
            for lev in range(8):
                x = np.concatenate([bits[(setting, lev, pa)][:, col] for pa in passes])
                ps.append(float(x.mean()))
                n = len(x)
                if len(passes) == 2:
                    a, b = bits[(setting, lev, passes[0])][:, col], bits[(setting, lev, passes[1])][:, col]
                    pa_, pb_ = a.mean(), b.mean()
                    se = math.sqrt(max(pa_ * (1 - pa_) / len(a) + pb_ * (1 - pb_) / len(b), 1e-300))
                    out["drift"].append(dict(data=i, ctx=CTX_NAMES[lev], z=float((pa_ - pb_) / se)))
            out["sentinel"][i] = dict(setting=setting, p=ps, shots=n, channels=channels(ps, n))
        for c1, c2 in zip(range(len(sen)), range(1, len(sen))):
            for lev in range(8):
                x = np.concatenate([bits[(setting, lev, pa)] for pa in passes])
                x1, x2 = x[:, c1], x[:, c2]
                m1, m2, m12 = x1.mean(), x2.mean(), (x1 & x2).mean()
                se = math.sqrt(max(m1 * (1 - m1) * m2 * (1 - m2), 1e-300) / len(x1))
                out["locality"].append(dict(pair=[sen[c1], sen[c2]], ctx=CTX_NAMES[lev], z=float((m12 - m1 * m2) / se)))
    return out


def flags(res: dict) -> dict[int, list[str]]:
    return {i: [k for k, (q, se, z) in s["channels"].items() if z >= SIG] for i, s in res["sentinel"].items()}


# ---------------------------------------------------------------- the chain on a real chip (free: calibration only)

def pick_chain(backend, n: int = CHAIN_LEN, seconds: float = 60.0) -> dict:
    """Best simple path of n connected qubits by: sum of CZ errors + 0.3 x sum of readout errors + a short-T2 penalty.
    Edges with CZ error >= 1% and qubits with readout error > 5% or no T2 are excluded."""
    import time
    t = backend.target
    props = backend.properties()
    cz = {frozenset(k): v.error for k, v in t["cz"].items() if v is not None and v.error is not None}
    ro, t1, t2 = {}, {}, {}
    for qb in range(backend.num_qubits):
        try:
            t1[qb], t2[qb] = props.t1(qb), props.t2(qb)
            ro[qb] = t["measure"][(qb,)].error
        except Exception:
            continue
    adj: dict[int, set] = {}
    for e, v in cz.items():
        if v < 0.01:
            a, b = tuple(e)
            adj.setdefault(a, set()).add(b)
            adj.setdefault(b, set()).add(a)

    def cost(path):
        return (sum(cz[frozenset((path[k], path[k + 1]))] for k in range(len(path) - 1))
                + 0.3 * sum(ro[x] for x in path) + 20e-6 * sum(1 / t2[x] for x in path))

    best = [None]
    t0 = time.time()

    def dfs(path, acc, budget):
        budget[0] -= 1
        if budget[0] < 0 or (best[0] and acc > best[0][0]):
            return
        if len(path) == n:
            c = cost(path)
            if best[0] is None or c < best[0][0]:
                best[0] = (c, list(path))
            return
        for nb in sorted(adj.get(path[-1], ())):
            if nb in path or nb not in ro or ro[nb] > 0.05:
                continue
            path.append(nb)
            dfs(path, acc + cz[frozenset((path[-2], nb))], budget)
            path.pop()

    for s0 in sorted(ro, key=lambda x: ro[x]):
        if time.time() - t0 > seconds:
            break
        if s0 in adj:
            dfs([s0], 0.0, [300_000])
    if best[0] is None:
        raise RuntimeError("no chain found")
    path = best[0][1]
    dt = backend.target.dt
    dur_cz = {tuple(sorted((k, k + 1))): int(round(t["cz"][(path[k], path[k + 1])].duration / dt))
              if (path[k], path[k + 1]) in t["cz"] else int(round(t["cz"][(path[k + 1], path[k])].duration / dt))
              for k in range(n - 1)}
    dur_meas = {k: int(round(t["measure"][(path[k],)].duration / dt)) for k in range(n)}
    return dict(backend=backend.name, chain=path, cost=best[0][0], dt=dt,
                calibrated=str(props.last_update_date),
                cz_error={f"{k}-{k + 1}": cz[frozenset((path[k], path[k + 1]))] for k in range(n - 1)},
                readout=[ro[x] for x in path], t1=[t1[x] for x in path], t2=[t2[x] for x in path],
                dur_cz={f"{a}-{b}": v for (a, b), v in dur_cz.items()}, dur_meas=dur_meas,
                dur_sx=int(round(t["sx"][(path[0],)].duration / dt)))


def durations_of(chain: dict) -> dict:
    return {"cz": {tuple(int(x) for x in k.split("-")): v for k, v in chain["dur_cz"].items()},
            "meas": {int(k): v for k, v in chain["dur_meas"].items()}}


def noise_of(chain: dict) -> Noise:
    dt = chain["dt"]
    t_cz = max(chain["dur_cz"].values()) * dt
    t_m = max(int(v) for v in chain["dur_meas"].values()) * dt
    t_1q = chain["dur_sx"] * dt * 2        # H = rz sx rz: one sx pulse; allow two for margin
    return Noise(t1=chain["t1"], t2=chain["t2"], readout=chain["readout"],
                 cz={tuple(int(x) for x in k.split("-")): v for k, v in chain["cz_error"].items()},
                 slot_time={"h": t_1q, "x": t_1q, "cz": t_cz, "meas": t_m})


def load_chain(path: Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))
