"""Part 1b: the timing-resolved sentinel probe.

Part 1 found that a sentinel idling for a whole round measures *how often* its qubit is hit, not *when* in the round,
and the decoder needs the when. Part 1b adds **truncated contexts**: both stabilizer sublayers run, but the round is
stopped after CX layer k (k = 1, 2, 3, 4). A feature that strikes after layer l shows up only when k >= l, so the
increase of a sentinel's reading from k - 1 to k is the rate that strikes in layer k.

Eight contexts (3 bits):
    quiet         no gates                     (baseline: preparation, idle and readout errors)
    A             Z-check gates, full round    (diagnosis: cause A)
    B             X-check gates, full round    (diagnosis: cause B)
    AB@1..AB@4    both sublayers, stopped after CX layer 1..4 (timing; AB@4 is normal operation)
    quiet again   no gates                     (drift check: the baseline repeated last)
The decoder model uses quiet, AB@1..AB@4; A and B name the cause; the repeat checks the baseline.

Decoder model rule (fixed before the run, see PREDICTIONS_P1B.md): a single qubit or pair enters the model only if its
full-round excess (AB@4 over quiet) is significant (z >= SIG_MODEL); its per-layer rates are the XOR-increments
between consecutive truncations, negative increments set to 0; each nonzero increment becomes one feature at that layer.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np

from .code import Feature, active
from .probe import background, pair_settings, pij, single_settings, xor_remove, xor_sum

if TYPE_CHECKING:
    from .code import Device, Layout

SIG = 4.0          # flags and cause attribution (as in Part 1)
SIG_MODEL = 3.0    # admission to the decoder model (the Part 1 A9 fix)


@dataclass(frozen=True)
class TContext:
    key: str        # "quiet", "A", "B", "AB1".."AB4", "quiet2"
    a: bool
    b: bool
    upto: int       # CX layers run (0 = none, 4 = full round)


TCONTEXTS = [TContext("quiet", False, False, 0), TContext("A", True, False, 4), TContext("B", False, True, 4),
             TContext("AB1", True, True, 1), TContext("AB2", True, True, 2), TContext("AB3", True, True, 3),
             TContext("AB4", True, True, 4), TContext("quiet2", False, False, 0)]
TIMING = ["AB1", "AB2", "AB3", "AB4"]

ENGINE_SHEET = Path(__file__).resolve().parent.parent / "data" / "P1B_engine.json"


def labels(path: Path = ENGINE_SHEET) -> dict[str, int]:
    """Context -> engine tick. The engine (H5 + CQB-020 + CQC-0734, found and gated by experiments/p1b_engine.py) maps
    input level 0..7 to 8 strictly increasing ticks, t(level) = t(0) + sum_k bit_k * step_k; context i in TCONTEXTS
    gets level i, so the four truncation depths AB@1..AB@4 get four consecutive ticks in their own order."""
    s = json.loads(path.read_text(encoding="utf-8"))
    ticks, steps = s["ticks"], s["steps"]
    assert len(ticks) == 8 and all(y > x for x, y in zip(ticks, ticks[1:])), "labels not 8 strictly increasing"
    for lev, t in enumerate(ticks):
        assert t == ticks[0] + sum(((lev >> k) & 1) * steps[k] for k in range(3)), "tick map is not affine"
    assert ticks[-1] < s["half_period"]
    g = s["gate"]
    assert g["complete"] and g["agree"] and g["all_two_state"], "engine gate did not pass"
    return {c.key: t for c, t in zip(TCONTEXTS, ticks)}


def _features(dev: "Device", c: TContext):
    return [f for f in dev.features if active(f.cause, c.a, c.b) and f.layer <= c.upto]


def simulate(dev: "Device", sentinels: list[int], c: TContext, p: float, shots: int, rng) -> dict[int, np.ndarray]:
    bits = {n: rng.random(shots) < background(p) for n in sentinels}
    sset = set(sentinels)
    for f in _features(dev, c):
        hit = [q for q in f.qubits if q in sset]
        if hit:
            ev = rng.random(shots) < f.prob
            for q in hit:
                bits[q] ^= ev
    return bits


@dataclass
class TProbe:
    shots: int
    n_circuits: int
    single: dict[str, dict[int, tuple[float, float]]]            # ctx -> qubit -> (excess over quiet, SE)
    pair: dict[str, dict[tuple[int, int], tuple[float, float]]]   # ctx -> pair -> (excess q, z-score)
    quiet_drift: dict[int, float]                                 # qubit -> (quiet2 - quiet) / SE

    @property
    def total_shots(self) -> int:
        return self.shots * self.n_circuits


def run(lay: "Layout", dev: "Device", shots: int, seed: int, contexts=TCONTEXTS) -> TProbe:
    rng = np.random.default_rng(seed)
    ss, ps = single_settings(lay), pair_settings(lay)
    raw_s: dict[str, dict[int, float]] = {}
    raw_p: dict[str, dict[tuple, tuple]] = {}
    for c in contexts:
        rs, rp = {}, {}
        for qs in ss:
            b = simulate(dev, qs, c, lay.p, shots, rng)
            for n in qs:
                rs[n] = float(b[n].mean())
        for prs in ps:
            qs = sorted({q for pr in prs for q in pr})
            b = simulate(dev, qs, c, lay.p, shots, rng)
            for n1, n2 in prs:
                x1, x2 = b[n1], b[n2]
                m1, m2, m12 = x1.mean(), x2.mean(), (x1 & x2).mean()
                q = float(pij(np.array(m1), np.array(m2), np.array(m12)))
                se = np.sqrt(max(m1 * (1 - m1) * m2 * (1 - m2), 1e-300) / shots)
                rp[(n1, n2)] = (q, float((m12 - m1 * m2) / se))
        raw_s[c.key], raw_p[c.key] = rs, rp
    single, pair = {}, {}
    q0 = raw_s["quiet"]
    for c in contexts:
        single[c.key] = {}
        for n, l in raw_s[c.key].items():
            l0 = q0[n]
            se = np.sqrt(l * (1 - l) / shots + l0 * (1 - l0) / shots) / (1 - 2 * l0)
            single[c.key][n] = (float((l - l0) / (1 - 2 * l0)), float(se))
        pair[c.key] = {}
        for pr, (q, zs) in raw_p[c.key].items():
            qb = raw_p["quiet"][pr][0]
            pair[c.key][pr] = (float(xor_remove(q, qb)) if q >= qb else 0.0, zs)
    drift = {}
    if "quiet2" in raw_s:
        for n, l2 in raw_s["quiet2"].items():
            l0 = q0[n]
            se = np.sqrt(l2 * (1 - l2) / shots + l0 * (1 - l0) / shots)
            drift[n] = float((l2 - l0) / se) if se > 0 else 0.0
    return TProbe(shots, (len(ss) + len(ps)) * len(contexts), single, pair, drift)


def increments(vals: list[float]) -> list[float]:
    """Per-layer rates from cumulative XOR rates at truncations 1..4 (negative -> 0)."""
    out, prev = [], 0.0
    for v in vals:
        v = max(v, 0.0)
        r = xor_remove(v, prev) if v > prev else 0.0
        out.append(max(r, 0.0))
        prev = max(prev, v)
    return out


def model(res: TProbe) -> list[Feature]:
    """The timing-resolved decoder model (rule in the module docstring)."""
    feats: list[Feature] = []
    pairs = {pr for pr, (q, zs) in res.pair["AB4"].items() if zs >= SIG}
    pair_layers: dict[tuple, list[float]] = {}
    for pr in pairs:
        inc = increments([res.pair[k][pr][0] for k in TIMING])
        pair_layers[pr] = inc
        feats += [Feature(pr, r, "?", L + 1) for L, r in enumerate(inc) if r > 0]
    for n, (z, se) in res.single["AB4"].items():
        if se <= 0 or z / se < SIG_MODEL:
            continue
        cum = [res.single[k][n][0] for k in TIMING]
        # remove this qubit's pairs (layer by layer, cumulatively) so they are not counted twice
        mine = [inc for pr, inc in pair_layers.items() if n in pr]
        cum_pairs = [xor_sum(*[inc[j] for inc in mine for j in range(k + 1)]) for k in range(4)]
        cum_single = [xor_remove(max(c, 0.0), cp) if c > cp else 0.0 for c, cp in zip(cum, cum_pairs)]
        feats += [Feature((n,), r, "?", L + 1) for L, r in enumerate(increments(cum_single)) if r > 0]
    return feats


def strongest_layer(res: TProbe, key, is_pair: bool) -> int | None:
    vals = [(res.pair if is_pair else res.single)[k][key][0] for k in TIMING]
    inc = increments(vals)
    return int(np.argmax(inc)) + 1 if max(inc) > 0 else None


def flagged(res: TProbe, ctx: str, key, is_pair: bool) -> bool:
    if is_pair:
        return res.pair[ctx][key][1] >= SIG
    z, se = res.single[ctx][key]
    return se > 0 and z / se >= SIG
