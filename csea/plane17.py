"""The plane-17 known-answer probe, from the Chilzer State Engine (Phases 6-7, Rotational Relationship Lab part 3).

Plane 17 (1/17 in base 10, a full-reptend prime, period 16 = 2^4) fills a 4-qubit register. Remainder r_t = 10^t mod
17; tick t is a Hit when 3 divides 17 + r_t; the Hit field f(t) = -1 on Hits, +1 elsewhere. Theorem 2 (Thomas Michael
Chilzer Jr.): the half-turn t -> t + 8 keeps every Hit, so f(t + 8) = f(t). Hence the field never acts on the top
tick qubit, and the 4-qubit readout splits exactly into a 3-qubit block (H, diagonal field, inverse QFT) plus a
**sentinel** qubit (H, wait in |+>, H; ideal 0). Every odd 4-bit outcome is forbidden; only the sentinel's own error
can produce one (the local-witness law, established on IBM hardware in Phase 7).

This module rebuilds that probe so the repository stands alone, and gives an exact check (no sampling) that a phase
error pattern of the kind Part 1 models (independent and correlated Z errors, anywhere on the 4 qubits) shows up in the
odd outcomes with exactly the probability that the sentinel itself was hit.
"""
from __future__ import annotations

import itertools

import numpy as np
from qiskit import QuantumCircuit
from qiskit.circuit.library import DiagonalGate, QFTGate
from qiskit.quantum_info import Statevector

P, M = 17, 16


def hit_field(p: int = P, base: int = 10) -> np.ndarray:
    r, out = 1, []
    for _ in range(p - 1):
        out.append(r)
        r = r * base % p
    r = np.array(out)
    return np.where((p + r) % 3 == 0, -1, 1)


HIT = hit_field()
F8 = HIT[:8]
EXACT = np.abs(np.fft.fft(HIT) / M) ** 2          # P(k), k = 0..15
assert np.array_equal(HIT[8:], F8)                # Theorem 2
assert EXACT[1::2].max() < 1e-15                  # selection rule: odd k forbidden
assert abs(EXACT[8] - (2 * 2 / 16) ** 2) < 1e-15  # h(-51) = 2


def probe_circuit(z_errors: tuple[int, ...] = ()) -> QuantumCircuit:
    """Qubit 0 = sentinel, qubits 1..3 = block. ``z_errors`` = qubits hit by a Z while the block runs."""
    qc = QuantumCircuit(4)
    qc.h(range(4))
    for q in z_errors:
        qc.z(q)
    qc.append(DiagonalGate([complex(x) for x in F8]), [1, 2, 3])
    qc.append(QFTGate(3).inverse(), [1, 2, 3])
    qc.h(0)
    return qc


def outcome_probs(z_errors: tuple[int, ...] = ()) -> np.ndarray:
    """P(k), k = sentinel bit + 2 * block value (k = 0..15), exact."""
    p = Statevector(probe_circuit(z_errors)).probabilities()   # little-endian: index bit 0 = qubit 0 = sentinel
    return p


def mixture(channel: dict[tuple[int, ...], float]) -> np.ndarray:
    """Outcome distribution under a Z-error channel given as {pattern of hit qubits: probability}."""
    total = sum(channel.values())
    assert abs(total - 1) < 1e-12
    out = np.zeros(16)
    for pattern, pr in channel.items():
        out += pr * outcome_probs(pattern)
    return out


def random_z_channel(rng: np.random.Generator, n_terms: int = 5) -> dict[tuple[int, ...], float]:
    """A random Z channel on the 4 probe qubits: a mix of single and correlated Z patterns."""
    patterns = [c for r in range(1, 5) for c in itertools.combinations(range(4), r)]
    pick = rng.choice(len(patterns), size=n_terms, replace=False)
    w = rng.dirichlet(np.ones(n_terms + 1))
    ch = {(): float(w[0])}
    for i, j in enumerate(pick):
        ch[patterns[j]] = float(w[i + 1])
    return ch


def sentinel_hit_probability(channel: dict[tuple[int, ...], float]) -> float:
    return sum(pr for pat, pr in channel.items() if 0 in pat)
