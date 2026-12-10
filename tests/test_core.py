import itertools

import numpy as np
import pytest

from csea import plane17
from csea.contexts import CONTEXTS


# ---------------- A1: the CSE labels

def test_context_ticks():
    assert [c.tick for c in CONTEXTS] == [1457, 4337, 13553, 16433]
    assert [c.bits for c in CONTEXTS] == ["00", "01", "10", "11"]
    assert [(c.a, c.b) for c in CONTEXTS] == [(False, False), (True, False), (False, True), (True, True)]


# ---------------- A2: the instrument (exact)

def test_plane17_spectrum_matches_data_sheet():
    p = plane17.outcome_probs()
    assert np.abs(p - plane17.EXACT).max() < 1e-12
    assert p[1::2].max() < 1e-15


@pytest.mark.parametrize("seed", range(5))
def test_local_witness_law_random_channels(seed):
    rng = np.random.default_rng(seed)
    ch = plane17.random_z_channel(rng)
    p = plane17.mixture(ch)
    assert abs(p[1::2].sum() - plane17.sentinel_hit_probability(ch)) < 1e-12


def test_block_errors_never_reach_odd_outcomes():
    for r in range(1, 4):
        for pat in itertools.combinations([1, 2, 3], r):
            assert plane17.outcome_probs(pat)[1::2].sum() < 1e-12


# ---------------- probe arithmetic

def test_xor_helpers():
    from csea.probe import xor_remove, xor_sum
    a, b, c = 0.01, 0.003, 0.2
    t = xor_sum(a, b, c)
    assert abs(t - (a + b + c - 2 * (a * b + a * c + b * c) + 4 * a * b * c)) < 1e-15
    assert abs(xor_remove(t, b, c) - a) < 1e-12


def test_pij_exact_on_flip_model():
    from csea.probe import pij
    a1, a2, q = 0.03, 0.05, 0.01
    # x1 = f1 ^ j, x2 = f2 ^ j: exact moments
    m1 = a1 + q - 2 * a1 * q
    m2 = a2 + q - 2 * a2 * q
    m12 = q * (1 - a1) * (1 - a2) + (1 - q) * a1 * a2
    assert abs(float(pij(np.array(m1), np.array(m2), np.array(m12))) - q) < 1e-12
