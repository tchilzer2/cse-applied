"""The sentinel probe: measure each data qubit's context-dependent phase errors, alone and in pairs.

A **sentinel** is the plane-17 probe's witness qubit (plane17.py): prepared in |+>, left idle for one stabilizer
round while the gates of the chosen context run around it, then measured in the X basis (ideal 0). A 1 means its
phase was flipped (or its preparation / readout failed). Phase 7 established on IBM hardware that this reading belongs
to the sentinel's own qubit.

**Calibration plan.** For each of the four CSE-labelled contexts (contexts.py) and each *setting* (a set of data
qubits that are sentinels at the same time):
  * single settings: no stabilizer holds two sentinels, so the sentinels see the gates around them;
  * pair settings: each probed pair shares a stabilizer; no stabilizer holds qubits of two different probed pairs.
Every setting is run with N shots per context.

**Estimates.** Every flip mechanism composes by XOR, so with x (+) y = x + y - 2xy:
  * single excess:  z_c(n) = (l_c(n) - l_00(n)) / (1 - 2 l_00(n))       (the quiet context absorbs preparation,
                                                                          idle and readout errors, whatever their size)
  * pair:           q(n1, n2) from the joint statistics by the standard flip-correlation formula (pij below), which
                    is exact when each bit is its own independent flips (+) one shared flip.
A qubit's single estimate includes the pairs it belongs to; the decoder model removes them (marginal -> single-only).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np

from .contexts import CONTEXTS

if TYPE_CHECKING:
    from .code import Device, Layout


def xor_sum(*ps: float) -> float:
    v = 1.0
    for p in ps:
        v *= 1 - 2 * p
    return (1 - v) / 2


def xor_remove(total: float, *parts: float) -> float:
    """y such that y (+) parts = total."""
    v = 1 - 2 * total
    for p in parts:
        v /= 1 - 2 * p
    return (1 - v) / 2


def pij(mi: np.ndarray, mj: np.ndarray, mij: np.ndarray) -> np.ndarray:
    """Probability of the shared flip, from <x_i>, <x_j>, <x_i x_j> (Google 2021 / Spitz et al. 2018 form)."""
    num = 4 * (mij - mi * mj)
    den = 1 - 2 * mi - 2 * mj + 4 * mij
    with np.errstate(divide="ignore", invalid="ignore"):
        inner = 1 - num / den
        out = 0.5 - 0.5 * np.sqrt(np.clip(inner, 0, None))
    return np.nan_to_num(out, nan=0.0)


# ---------------------------------------------------------------- settings

def _plaq_of(lay: Layout) -> dict[int, set]:
    po: dict[int, set] = {n: set() for n in lay.data}
    for anc, qs in lay.plaquettes.items():
        for n in qs:
            po[n].add(anc)
    return po


def single_settings(lay: Layout) -> list[list[int]]:
    """Greedy colouring: qubits in the same setting share no stabilizer."""
    po = _plaq_of(lay)
    settings: list[tuple[list[int], set]] = []
    for n in sorted(lay.data, key=lambda q: (-len(po[q]), q)):
        for qs, used in settings:
            if not po[n] & used:
                qs.append(n); used.update(po[n]); break
        else:
            settings.append(([n], set(po[n])))
    return [sorted(s[0]) for s in settings]


def pair_settings(lay: Layout) -> list[list[tuple[int, int]]]:
    """Greedy packing: no stabilizer holds qubits of two different pairs in one setting."""
    po = _plaq_of(lay)
    settings: list[tuple[list, set]] = []
    for pr in lay.pairs:
        touched = po[pr[0]] | po[pr[1]]
        for prs, used in settings:
            if not touched & used:
                prs.append(pr); used.update(touched); break
        else:
            settings.append(([pr], set(touched)))
    return [s[0] for s in settings]


def background(p: float) -> float:
    """What an idle sentinel shows in the quiet context under the base noise model: preparation flip, the round's
    data depolarization (Z or Y part, 2p/3) and the readout flip."""
    return xor_sum(p, 2 * p / 3, p)


# ---------------------------------------------------------------- simulating the sentinel shots

def simulate_setting(dev: Device, sentinels: list[int], a: bool, b: bool, p: float, shots: int,
                     rng: np.random.Generator) -> dict[int, np.ndarray]:
    bg = background(p)
    bits = {n: rng.random(shots) < bg for n in sentinels}
    sset = set(sentinels)
    for f in dev.active(a, b):
        hit = [q for q in f.qubits if q in sset]
        if not hit:
            continue
        ev = rng.random(shots) < f.prob          # one event, shared by every member that is a sentinel
        for q in hit:
            bits[q] ^= ev
    return bits


@dataclass
class ProbeResult:
    shots: int
    n_settings: int                                   # settings x contexts (circuits on hardware)
    single: dict[str, dict[int, tuple[float, float]]]  # ctx bits -> qubit -> (excess z, std error)
    pair: dict[str, dict[tuple[int, int], tuple[float, float]]]  # ctx -> pair -> (excess q, z-score)

    @property
    def total_shots(self) -> int:
        return self.shots * self.n_settings


def run_probe(lay: Layout, dev: Device, shots: int, seed: int) -> ProbeResult:
    rng = np.random.default_rng(seed)
    ss, ps = single_settings(lay), pair_settings(lay)
    raw_single: dict[str, dict[int, float]] = {}
    raw_pair: dict[str, dict[tuple, tuple]] = {}
    for ctx in CONTEXTS:
        rs, rp = {}, {}
        for qs in ss:
            bits = simulate_setting(dev, qs, ctx.a, ctx.b, lay.p, shots, rng)
            for n in qs:
                rs[n] = float(bits[n].mean())
        for prs in ps:
            qs = sorted({q for pr in prs for q in pr})
            bits = simulate_setting(dev, qs, ctx.a, ctx.b, lay.p, shots, rng)
            for n1, n2 in prs:
                x1, x2 = bits[n1], bits[n2]
                m1, m2, m12 = x1.mean(), x2.mean(), (x1 & x2).mean()
                q = float(pij(np.array(m1), np.array(m2), np.array(m12)))
                cov = m12 - m1 * m2
                se = np.sqrt(max(m1 * (1 - m1) * m2 * (1 - m2), 1e-300) / shots)
                rp[(n1, n2)] = (q, float(cov / se))
        raw_single[ctx.bits], raw_pair[ctx.bits] = rs, rp
    single, pair = {}, {}
    q0 = raw_single["00"]
    for ctx in CONTEXTS:
        single[ctx.bits] = {}
        for n, l in raw_single[ctx.bits].items():
            l0 = q0[n]
            z = (l - l0) / (1 - 2 * l0)
            se = np.sqrt(l * (1 - l) / shots + l0 * (1 - l0) / shots) / (1 - 2 * l0)
            single[ctx.bits][n] = (float(z), float(se))
        pair[ctx.bits] = {}
        for pr, (q, zs) in raw_pair[ctx.bits].items():
            qb = raw_pair["00"][pr][0]
            pair[ctx.bits][pr] = (float(xor_remove(q, qb)) if q >= qb else 0.0, zs)
    return ProbeResult(shots, (len(ss) + len(ps)) * len(CONTEXTS), single, pair)


# ---------------------------------------------------------------- reading the probe

SIG = 4.0   # significance threshold (z-score) used for flags and attribution (pre-registered)


def flags_single(res: ProbeResult, ctx: str) -> set[int]:
    return {n for n, (z, se) in res.single[ctx].items() if se > 0 and z / se >= SIG}


def flags_pair(res: ProbeResult, ctx: str) -> set[tuple[int, int]]:
    return {pr for pr, (q, zs) in res.pair[ctx].items() if zs >= SIG}


def attribute(sig01: bool, sig10: bool, sig11: bool) -> str | None:
    """Cause read from the 2 x 2 design: A shows in 01, B in 10, AB only in 11."""
    if sig01 and not sig10:
        return "A"
    if sig10 and not sig01:
        return "B"
    if sig11 and not sig01 and not sig10:
        return "AB"
    return None
