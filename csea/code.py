"""Surface-code memory experiments with schedule-dependent crosstalk (the simulated "device").

Base circuit: Stim's rotated surface code, X-basis memory (``surface_code:rotated_memory_x``), with uniform
circuit-level noise of strength p. In an X-basis memory, phase (Z) errors on data qubits are what flip the logical
observable, so the phase errors a sentinel sees are exactly the ones that matter.

Each round's stabilizer gates come in 4 CX layers. Every CX belongs to one of two **sublayers**:
  A = gates of the Z-type stabilizers (data qubit controls, ancilla target),
  B = gates of the X-type stabilizers (ancilla controls, data qubit target).

**Crosstalk model (the hidden truth of a simulated device).** Some data qubits pick up extra Z errors each round, and
some pairs of data qubits that share a stabilizer pick up a joint Z Z error, *caused by the activity of neighbouring
gates*. Each such feature has a cause:
  "A"  - present whenever sublayer A runs,
  "B"  - present whenever sublayer B runs,
  "AB" - present only when A and B run at the same time (e.g. frequency crowding); separate checks of A or B miss it.
and a time: it strikes after CX layer 1, 2, 3 or 4 of the round. In normal error-correction operation both sublayers
run, so every feature is active.

Model assumption (stated for Part 2 to test on hardware): the crosstalk on a qubit depends on which sublayers run
around it, not on whether its own one or two gates run. That is what lets a qubit stand in as an idle sentinel during
calibration while the gates around it run.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import stim

CAUSES = ("A", "B", "AB")


def active(cause: str, a: bool, b: bool) -> bool:
    return {"A": a, "B": b, "AB": a and b}[cause]


# ---------------------------------------------------------------- the code's layout

@dataclass
class Layout:
    d: int
    rounds: int
    p: float
    data: list[int]
    x_anc: list[int]
    z_anc: list[int]
    coords: dict[int, tuple[float, float]]
    plaquettes: dict[int, list[int]]            # ancilla -> its data qubits
    pairs: list[tuple[int, int]]                 # data pairs that share a plaquette (sorted, unique)
    base: stim.Circuit = field(repr=False)


def base_circuit(d: int, rounds: int, p: float) -> stim.Circuit:
    return stim.Circuit.generated("surface_code:rotated_memory_x", distance=d, rounds=rounds,
                                  after_clifford_depolarization=p, before_round_data_depolarization=p,
                                  before_measure_flip_probability=p, after_reset_flip_probability=p)


def layout(d: int, rounds: int, p: float) -> Layout:
    c = base_circuit(d, rounds, p)
    flat = c.flattened()
    coords = {q: (v[0], v[1]) for q, v in c.get_final_qubit_coordinates().items()}
    anc_measured, x_anc, data_final = set(), set(), set()
    plaq: dict[int, set] = {}
    for ins in flat:
        name = ins.name
        ts = [t.value for t in ins.targets_copy() if t.is_qubit_target]
        if name == "MR":
            anc_measured.update(ts)
        elif name == "H":
            x_anc.update(ts)
        elif name == "MX":
            data_final.update(ts)
    for ins in flat:
        if ins.name == "CX":
            ts = [t.value for t in ins.targets_copy()]
            for ctl, tgt in zip(ts[::2], ts[1::2]):
                anc, dat = (ctl, tgt) if ctl in anc_measured else (tgt, ctl)
                plaq.setdefault(anc, set()).add(dat)
    data = sorted(data_final)
    z_anc = sorted(anc_measured - x_anc)
    pairs = sorted({(a, b) for qs in plaq.values() for a in qs for b in qs if a < b})
    return Layout(d, rounds, p, data, sorted(x_anc), z_anc, coords, {k: sorted(v) for k, v in plaq.items()},
                  pairs, c)


# ---------------------------------------------------------------- devices (the hidden truth)

@dataclass
class Feature:
    qubits: tuple[int, ...]   # (n,) single, (n1, n2) pair
    prob: float               # per-round probability of the Z (or Z Z) error
    cause: str                # "A", "B" or "AB"
    layer: int                # strikes after CX layer 1..4 of each round


@dataclass
class Device:
    name: str
    features: list[Feature]

    def active(self, a: bool, b: bool) -> list[Feature]:
        return [f for f in self.features if active(f.cause, a, b)]


# Pre-registered device generator (PREDICTIONS_P1_PART1.md, "Simulated devices").
HOT_QUBIT_FRACTION = 0.30
HOT_QUBIT_RANGE = (0.002, 0.012)
HOT_PAIR_FRACTION = 0.15
HOT_PAIR_RANGE = (0.002, 0.008)


def log_uniform(rng, lo, hi):
    return float(np.exp(rng.uniform(np.log(lo), np.log(hi))))


def make_device(lay: Layout, seed: int, quiet: bool = False) -> Device:
    rng = np.random.default_rng(seed)
    feats: list[Feature] = []
    if not quiet:
        for n in lay.data:
            if rng.random() < HOT_QUBIT_FRACTION:
                feats.append(Feature((n,), log_uniform(rng, *HOT_QUBIT_RANGE), CAUSES[rng.integers(3)],
                                     int(rng.integers(1, 5))))
        for pr in lay.pairs:
            if rng.random() < HOT_PAIR_FRACTION:
                feats.append(Feature(pr, log_uniform(rng, *HOT_PAIR_RANGE), CAUSES[rng.integers(3)],
                                     int(rng.integers(1, 5))))
    return Device(f"{'quiet' if quiet else 'device'}-{seed}", feats)


# ---------------------------------------------------------------- circuits with extra Z errors

def with_errors(lay: Layout, features: list[Feature]) -> stim.Circuit:
    """The base circuit with each feature's Z / Z Z error inserted after its CX layer, every round."""
    by_layer: dict[int, list[Feature]] = {}
    for f in features:
        if f.prob > 0:
            by_layer.setdefault(f.layer, []).append(f)
    out = stim.Circuit()
    n_cx = 0
    for ins in lay.base.flattened():
        out.append(ins)
        if ins.name == "CX":
            n_cx += 1
            layer = (n_cx - 1) % 4 + 1
            for f in by_layer.get(layer, []):
                p = min(f.prob, 0.5)
                if len(f.qubits) == 1:
                    out.append("Z_ERROR", [f.qubits[0]], p)
                else:
                    out.append("E", [stim.target_z(f.qubits[0]), stim.target_z(f.qubits[1])], p)
    assert n_cx == 4 * lay.rounds, f"expected 4 CX layers per round, found {n_cx} over {lay.rounds} rounds"
    return out
