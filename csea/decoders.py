"""Decoders built from different knowledge of the device, compared on the same syndrome shots.

All decoders are minimum-weight perfect matching (PyMatching) on a detector error model (DEM). They differ only in
the error model behind the weights:

  B0  calibration only   the base noise model (what isolated gate and readout calibration gives); no crosstalk.
  B1  isolated contexts  + crosstalk measured with each sublayer alone (contexts 01 and 10), combined as if additive.
  P   probe              + crosstalk measured in the real operating context (11): singles and flagged pairs.
  S   syndrome calib.    edge weights estimated from the error-correction run's own detection-event correlations
                         (the Remm et al. 2026 / Google 2021 family of methods), with the same shot budget as P.
  O   oracle             the true device model (an upper bound no real method can exceed on average).

B1 and P do not know when in the round a feature strikes; they place every measured feature after CX layer 2 (the
middle of the round). The oracle uses the true times.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pymatching
import stim

from .code import Device, Feature, Layout, with_errors
from .probe import ProbeResult, flags_pair, pij, xor_remove, xor_sum

GUESS_LAYER = 2


def matching_for(circuit: stim.Circuit) -> pymatching.Matching:
    return pymatching.Matching.from_detector_error_model(circuit.detector_error_model(decompose_errors=True))


def model_from_probe(res: ProbeResult, contexts: tuple[str, ...]) -> list[Feature]:
    """Features measured in the given contexts. ('11',) = probe P; ('01', '10') = isolated B1."""
    pairs: dict[tuple, float] = {}
    for c in contexts:
        for pr in flags_pair(res, c):
            pairs[pr] = xor_sum(pairs.get(pr, 0.0), res.pair[c][pr][0])
    feats = [Feature(pr, q, "?", GUESS_LAYER) for pr, q in pairs.items() if q > 0]
    qubits = res.single[contexts[0]].keys()
    for n in qubits:
        marg = xor_sum(*[max(res.single[c][n][0], 0.0) for c in contexts])
        mine = [q for pr, q in pairs.items() if n in pr]
        z = xor_remove(marg, *mine) if marg > 0 else 0.0
        if z > 0:
            feats.append(Feature((n,), z, "?", GUESS_LAYER))
    return feats


# ---------------------------------------------------------------- syndrome-correlation calibration (S)

def _det_coords(circuit: stim.Circuit) -> np.ndarray:
    c = circuit.get_detector_coordinates()
    return np.array([c[i] for i in range(circuit.num_detectors)], dtype=float)


def syndrome_calibrated(lay: Layout, truth: stim.Circuit, shots: int, seed: int,
                        radius: float = 4.01) -> pymatching.Matching:
    """Estimate every candidate edge's probability from detection-event correlations of `shots` runs of the true
    circuit, then build a matching graph with those weights. Candidate edges: the base model's edges plus every
    detector pair at most `radius` apart in space and one round apart in time. Observable flips of new edges are
    inferred from the base model's shortest path."""
    base_dem = lay.base.detector_error_model(decompose_errors=True)
    base_m = pymatching.Matching.from_detector_error_model(base_dem)
    nd = truth.num_detectors
    sampler = truth.compile_detector_sampler(seed=seed)
    s1 = np.zeros(nd)
    s2 = np.zeros((nd, nd))
    done = 0
    while done < shots:
        k = min(200_000, shots - done)
        x = sampler.sample(k).astype(np.float32)
        s1 += x.sum(axis=0, dtype=np.float64)
        s2 += (x.T @ x).astype(np.float64)
        done += k
    mu = s1 / shots
    second = s2 / shots
    xy = _det_coords(truth)
    cand = set()
    for e in base_m.edges():
        u, v, _ = e
        if v is not None:
            cand.add((min(u, v), max(u, v)))
    for i in range(nd):
        dx = np.hypot(xy[:, 0] - xy[i, 0], xy[:, 1] - xy[i, 1])
        dt = np.abs(xy[:, 2] - xy[i, 2])
        for j in np.nonzero((dx <= radius) & (dt <= 1))[0]:
            if j > i:
                cand.add((i, int(j)))
    cand = sorted(cand)
    I = np.array([c[0] for c in cand]); J = np.array([c[1] for c in cand])
    p_e = pij(mu[I], mu[J], second[I, J])
    keep = p_e > 1e-6
    # boundary edges: 1 - 2 mu_i = (1 - 2 p_ib) * prod_j (1 - 2 p_ij)
    prod = np.ones(nd)
    for (i, j), p in zip(cand, p_e):
        if p > 1e-6:
            prod[i] *= 1 - 2 * p; prod[j] *= 1 - 2 * p
    p_b = np.clip(0.5 - 0.5 * (1 - 2 * mu) / prod, 0, 0.5)
    m = pymatching.Matching()
    n_obs = truth.num_observables

    def obs_of(dets: list[int]) -> set:
        syn = np.zeros(nd, dtype=np.uint8)
        syn[dets] = 1
        pred = base_m.decode(syn)
        return {k for k in range(n_obs) if pred[k]}

    for (i, j), p, k in zip(cand, p_e, keep):
        if k:
            p = min(float(p), 0.49)
            m.add_edge(i, j, fault_ids=obs_of([i, j]), weight=np.log((1 - p) / p), error_probability=p,
                       merge_strategy="independent")
    for i in range(nd):
        p = min(max(float(p_b[i]), 1e-6), 0.49)      # every detector keeps a boundary edge, so the graph has all nodes
        m.add_boundary_edge(i, fault_ids=obs_of([i]), weight=np.log((1 - p) / p), error_probability=p,
                            merge_strategy="independent")
    return m


# ---------------------------------------------------------------- evaluation

@dataclass
class Eval:
    shots: int
    fails: dict[str, np.ndarray]      # decoder -> bool per shot

    def ler(self, k: str) -> float:
        return float(self.fails[k].mean())

    def paired(self, better: str, worse: str) -> tuple[int, int, float]:
        """(shots only `better` gets wrong, shots only `worse` gets wrong, one-sided exact p-value that `better`
        is no better)."""
        from scipy.stats import binomtest
        b = int((self.fails[better] & ~self.fails[worse]).sum())
        w = int((self.fails[worse] & ~self.fails[better]).sum())
        pv = binomtest(w, b + w, 0.5, alternative="greater").pvalue if b + w else 1.0
        return b, w, float(pv)


def evaluate(truth: stim.Circuit, decoders: dict[str, pymatching.Matching], shots: int, seed: int) -> Eval:
    det, obs = truth.compile_detector_sampler(seed=seed).sample(shots, separate_observables=True)
    fails = {}
    for k, m in decoders.items():
        pred = m.decode_batch(det)
        fails[k] = np.any(pred != obs, axis=1)
    return Eval(shots, fails)
