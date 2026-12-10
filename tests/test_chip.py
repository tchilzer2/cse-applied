"""Part 2a chip probe: circuit structure, ideal readings, the Moebius estimator and a planted-feature check (Stim).
No network, no IBM access."""
import math

import numpy as np
import pytest

from csea.chip import (CTX_NAMES, N_DATA, Noise, Plant, analyse, channels, flags, predicted_p, schedule, sentinels,
                       stim_sample)


def test_settings_cover_every_data_qubit_once():
    assert sorted(sentinels("even") + sentinels("odd")) == list(range(N_DATA))


def test_sentinels_never_gate_and_slots_match_across_contexts():
    for s in ("even", "odd"):
        sen = {2 * i for i in sentinels(s)}
        shapes = []
        for lev in range(8):
            sl = schedule(s, lev)
            for x in sl:
                for op in x.ops:
                    if op[0] in ("cz", "idle_cz"):
                        assert not ({op[1], op[2]} & sen)
            shapes.append([(x.name, len(x.ops)) for x in sl])
        assert all(sh == shapes[0] for sh in shapes)       # same slots, same number of ops: only on/off differs


def test_factors_switch_the_right_operations():
    for lev in range(8):
        ops = [op[0] for x in schedule("even", lev) for op in x.ops]
        assert ("cz" in ops) == bool(lev & 3)
        assert ("meas" in ops) == bool(lev & 4)


def test_moebius_inversion_is_exact():
    q = {1: 0.01, 2: 0.004, 3: 0.006, 4: 0.02, 5: 0.0, 6: 0.003, 7: 0.008}
    p = [predicted_p(0.03, q, lev) for lev in range(8)]
    ch = channels(p, 10 ** 12)
    for S, v in q.items():
        assert ch[CTX_NAMES[S]][0] == pytest.approx(v, abs=1e-12)


def _noise():
    n = 21
    return Noise(t1=[2e-4] * n, t2=[2e-4] * n, readout=[0.01] * n,
                 cz={(k, k + 1): 0.002 for k in range(n - 1)},
                 slot_time={"h": 5e-8, "x": 5e-8, "cz": 7e-8, "meas": 2.2e-6})


def test_ideal_readings_are_zero_and_a_plant_flips_them():
    nz = Noise(t1=[1e9] * 21, t2=[1e9] * 21, readout=[0.0] * 21, cz={(k, k + 1): 0.0 for k in range(20)},
               slot_time={"h": 5e-8, "x": 5e-8, "cz": 7e-8, "meas": 2.2e-6})
    for lev in range(8):
        assert not stim_sample("odd", lev, nz, 200, 1).any()
    x = stim_sample("odd", 4, nz, 4000, 2, plants=(Plant(3, 0b100, 0.05),))
    col = sentinels("odd").index(3)
    expect = (1 - (1 - 2 * 0.05) ** 10) / 2
    assert x[:, col].mean() == pytest.approx(expect, abs=0.03)
    assert not np.delete(x, col, axis=1).any()


def test_planted_channels_are_found():
    plants = (Plant(2, 0b100, 0.004), Plant(5, 0b011, 0.004), Plant(8, 0b001, 0.004))
    bits = {(s, lev, pa): stim_sample(s, lev, _noise(), 20_000, 10 * lev + pa + (0 if s == "even" else 500), plants)
            for s in ("even", "odd") for lev in range(8) for pa in (0, 1)}
    f = flags(analyse(bits))
    assert "M" in f[2] and "AB" in f[5] and "A" in f[8]
    assert sum(len(v) for v in f.values()) == 3
