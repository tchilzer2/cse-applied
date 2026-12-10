"""Decoders built from different knowledge of the device, compared on the same syndrome shots.

All decoders are minimum-weight perfect matching (PyMatching) on a detector error model (DEM). They differ only in
the error model behind the weights:

  B0  calibration only   the base noise model (what isolated gate and readout calibration gives); no crosstalk.
  B1  isolated contexts  + crosstalk measured with each sublayer alone (contexts 01 and 10), combined as if additive.
  P   probe              + crosstalk measured in the real operating context (11): singles and flagged pairs.
  S   syndrome calib.    error probabilities estimated from the error-correction run's own detection events
                         (correlations among up to 6 detectors; Remm et al. 2026 style), same shot budget as P.
  O   oracle             the true device model: what matching does with perfect knowledge (a practical ceiling;
                         matching itself is approximate, so a calibrated model can occasionally edge past it).

B1 and P do not know when in the round a feature strikes; they place every measured feature after CX layer 2 (the
middle of the round). The oracle uses the true times.
"""
from __future__ import annotations

import itertools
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

def _mechanisms(dem: stim.DetectorErrorModel) -> dict[frozenset, tuple[frozenset, str]]:
    """{detector signature: (observable signature, decomposed target text)} for every error in a decomposed DEM."""
    out: dict[frozenset, tuple[frozenset, str, float]] = {}
    for ins in dem.flattened():
        if ins.type != "error":
            continue
        dets, obs, parts = set(), set(), []
        for t in ins.targets_copy():
            if t.is_separator():
                parts.append("^")
            elif t.is_relative_detector_id():
                dets ^= {t.val}; parts.append(f"D{t.val}")
            elif t.is_logical_observable_id():
                obs ^= {t.val}; parts.append(f"L{t.val}")
        key = frozenset(dets)
        p = ins.args_copy()[0]
        if key and (key not in out or p > out[key][2]):
            out[key] = (frozenset(obs), " ".join(parts), p)
    return {k: (v[0], v[1]) for k, v in out.items()}


def hypothesis_dem(lay: Layout) -> stim.DetectorErrorModel:
    """Every error shape the calibration looks for: the base model's errors, plus a phase error on any data qubit and
    a joint phase error on any pair of data qubits sharing a stabilizer, at any of the four CX layers. (The same
    hypothesis class the probe uses; no knowledge of which qubits are actually hot.)"""
    feats = [Feature((n,), 1e-3, "?", L) for n in lay.data for L in range(1, 5)]
    feats += [Feature(pr, 1e-3, "?", L) for pr in lay.pairs for L in range(1, 5)]
    return with_errors(lay, feats).detector_error_model(decompose_errors=True)


MAX_SIG = 6


def syndrome_calibrated(lay: Layout, truth: stim.Circuit, shots: int, seed: int) -> pymatching.Matching:
    """Calibrate the decoder from the error-correction run's own syndrome statistics (Remm et al. 2026 style).

    For a set E of detectors, sigma_S = <prod_{i in S} (1 - 2 x_i)> = prod over errors e with |e & S| odd of
    (1 - 2 p_e). Inclusion-exclusion over the subsets S of E isolates the errors whose signature contains E:
        prod_{e >= E} (1 - 2 p_e) = exp( -2^(1-|E|) * sum_{S subset E} (-1)^|S| log sigma_S ).
    Working from the largest signatures down and dividing out the already-estimated supersets gives every candidate
    error's probability. Candidates: the hypothesis DEM's signatures with at most MAX_SIG detectors; larger ones keep
    their base-model probability. The calibrated DEM keeps the hypothesis decomposition and observables.
    """
    mech = _mechanisms(hypothesis_dem(lay))
    base_mech_p: dict[frozenset, float] = {}
    for ins in lay.base.detector_error_model(decompose_errors=True).flattened():
        if ins.type == "error":
            dets: set = set()
            for t in ins.targets_copy():
                if t.is_relative_detector_id():
                    dets ^= {t.val}
            base_mech_p[frozenset(dets)] = xor_sum(base_mech_p.get(frozenset(dets), 0.0), ins.args_copy()[0])
    sigs = sorted((k for k in mech if len(k) <= MAX_SIG), key=lambda k: (-len(k), sorted(k)))
    subsets: dict[frozenset, int] = {}
    for E in sigs:
        el = sorted(E)
        for r in range(1, len(el) + 1):
            for S in itertools.combinations(el, r):
                subsets.setdefault(frozenset(S), len(subsets))
    sub_list = [np.array(sorted(S)) for S in subsets]
    counts = np.zeros(len(sub_list))
    pop = np.array([bin(i).count("1") for i in range(256)], dtype=np.int64)
    sampler = truth.compile_detector_sampler(seed=seed)
    done = 0
    while done < shots:
        k = min(200_000, shots - done)
        x = np.packbits(sampler.sample(k), axis=0)          # (bytes, detectors)
        cols = np.ascontiguousarray(x.T)                    # (detectors, bytes)
        for idx, S in enumerate(sub_list):
            v = cols[S[0]].copy()
            for j in S[1:]:
                v ^= cols[j]
            counts[idx] += pop[v].sum()
        done += k
    sigma = 1 - 2 * counts / shots
    logs = np.log(np.clip(sigma, 1e-12, None))
    est: dict[frozenset, float] = {}
    by_det: dict[int, list[frozenset]] = {}
    for E in sigs:
        el = sorted(E)
        tot = 0.0
        for r in range(1, len(el) + 1):
            for S in itertools.combinations(el, r):
                tot += (-1) ** r * logs[subsets[frozenset(S)]]
        prod_sup = np.exp(-tot / 2 ** (len(el) - 1))
        for F in by_det.get(el[0], []):
            if F > E:
                prod_sup /= 1 - 2 * est[F]
        p = float(np.clip((1 - prod_sup) / 2, 0.0, 0.49))
        est[E] = p
        for d in el:
            by_det.setdefault(d, []).append(E)
    lines = []
    for E, (obs, text) in mech.items():
        p = est.get(E, base_mech_p.get(E, 0.0))
        if p > 1e-9:
            lines.append(f"error({p:.12g}) {text}")
    dem = stim.DetectorErrorModel("\n".join(lines))
    return pymatching.Matching.from_detector_error_model(dem)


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
