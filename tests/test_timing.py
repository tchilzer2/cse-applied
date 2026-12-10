"""Part 1b timing probe. Small test devices only (never the scored seeds)."""
import pytest

pytest.importorskip("stim")

from csea.code import Device, Feature, layout  # noqa: E402
from csea.timing import TCONTEXTS, increments, model, run, strongest_layer  # noqa: E402


def test_increments():
    assert increments([0.0, 0.01, 0.01, 0.01])[1] == pytest.approx(0.01)
    inc = increments([0.01, 0.01, 0.0298, 0.0298])     # 0.01 at layer 1, 0.02 at layer 3 (0.01 (+) 0.02 = 0.0296)
    assert inc[0] == pytest.approx(0.01) and inc[1] == 0 and inc[2] == pytest.approx(0.0202, abs=2e-4)
    assert increments([-0.001, 0.0, 0.0, 0.0]) == [0.0, 0.0, 0.0, 0.0]


def test_contexts():
    assert len(TCONTEXTS) == 8 and len({c.key for c in TCONTEXTS}) == 8
    assert [c.upto for c in TCONTEXTS if c.key.startswith("AB")] == [1, 2, 3, 4]


def test_timing_recovered_on_a_planted_device():
    lay = layout(3, 3, 0.002)
    d = lay.data
    dev = Device("t", [Feature((d[0],), 0.02, "A", 1), Feature((d[4],), 0.02, "AB", 3),
                       Feature((d[8],), 0.02, "B", 4), Feature(lay.pairs[0], 0.01, "AB", 2)])
    res = run(lay, dev, 200_000, seed=5)
    assert strongest_layer(res, d[0], False) == 1
    assert strongest_layer(res, d[4], False) == 3
    assert strongest_layer(res, d[8], False) == 4
    assert strongest_layer(res, lay.pairs[0], True) == 2
    m = model(res)
    by = {(f.qubits, f.layer): f.prob for f in m}
    assert by.get(((d[4],), 3), 0) == pytest.approx(0.02, abs=0.004)
    assert by.get((lay.pairs[0], 2), 0) == pytest.approx(0.01, abs=0.002)
    assert all(abs(z) < 5 for z in res.quiet_drift.values())


def test_quiet_device_model_is_nearly_empty():
    lay = layout(3, 3, 0.002)
    res = run(lay, Device("q", []), 20_000, seed=6)
    assert len(model(res)) <= 2
