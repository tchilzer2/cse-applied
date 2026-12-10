"""Tests that need Stim and PyMatching. They use small test devices (seeds 1-9), never the scored seeds."""
import numpy as np
import pytest

stim = pytest.importorskip("stim")
pytest.importorskip("pymatching")

from csea.code import Device, Feature, layout, make_device, with_errors  # noqa: E402
from csea.decoders import evaluate, matching_for, model_from_probe, syndrome_calibrated  # noqa: E402
from csea.probe import (attribute, flags_pair, flags_single, pair_settings, run_probe,  # noqa: E402
                        single_settings)


@pytest.fixture(scope="module")
def lay3():
    return layout(3, 3, 0.002)


def test_layout_d3(lay3):
    assert len(lay3.data) == 9 and len(lay3.x_anc) == 4 and len(lay3.z_anc) == 4
    assert all(2 <= len(v) <= 4 for v in lay3.plaquettes.values())
    assert all(a in lay3.data and b in lay3.data for a, b in lay3.pairs)


def test_settings_are_valid(lay3):
    for qs in single_settings(lay3):
        for qs_in in lay3.plaquettes.values():
            assert len(set(qs) & set(qs_in)) <= 1
    covered = {pr for s in pair_settings(lay3) for pr in s}
    assert covered == set(lay3.pairs)
    assert set().union(*map(set, single_settings(lay3))) == set(lay3.data)


def test_no_features_is_the_base_circuit(lay3):
    c = with_errors(lay3, [])
    assert str(c.detector_error_model()) == str(lay3.base.flattened().detector_error_model())


def test_feature_changes_the_dem(lay3):
    n = lay3.data[4]
    c = with_errors(lay3, [Feature((n,), 0.05, "A", 2)])
    assert c.num_detectors == lay3.base.num_detectors
    assert str(c.detector_error_model()) != str(lay3.base.detector_error_model())


def test_probe_recovers_a_planted_device(lay3):
    d = lay3.data
    dev = Device("t", [Feature((d[0],), 0.02, "A", 1), Feature((d[4],), 0.02, "AB", 3),
                       Feature((d[8],), 0.02, "B", 2), Feature(lay3.pairs[0], 0.01, "AB", 4)])
    res = run_probe(lay3, dev, 200_000, seed=5)
    assert flags_single(res, "01") >= {d[0]}
    assert d[4] not in flags_single(res, "01") | flags_single(res, "10")
    assert d[4] in flags_single(res, "11")
    assert flags_pair(res, "11") == {lay3.pairs[0]}
    assert flags_pair(res, "01") == set() and flags_pair(res, "10") == set()
    assert attribute(True, False, True) == "A" and attribute(False, False, True) == "AB"
    z, se = res.single["01"][d[0]]
    assert abs(z - 0.02) < 4 * se


def test_syndrome_calibration_matches_base_when_there_is_no_crosstalk(lay3):
    """Regression (smoke run, 2026-12-10): S once paired X-type with Z-type detectors and lost its boundary edges."""
    base = lay3.base.flattened()
    s = syndrome_calibrated(lay3, base, 500_000, seed=8)
    ev = evaluate(base, {"B0": matching_for(lay3.base), "S": s}, 200_000, seed=9)
    assert ev.ler("S") <= ev.ler("B0") * 1.25


def test_decoders_run_and_oracle_helps(lay3):
    dev = make_device(lay3, seed=3)
    truth = with_errors(lay3, dev.active(True, True))
    res = run_probe(lay3, dev, 20_000, seed=4)
    decs = {"B0": matching_for(lay3.base), "P": matching_for(with_errors(lay3, model_from_probe(res, ("11",)))),
            "O": matching_for(truth), "S": syndrome_calibrated(lay3, truth, 50_000, seed=6)}
    ev = evaluate(truth, decs, 50_000, seed=7)
    for k in decs:
        assert 0 <= ev.ler(k) < 0.5
    assert ev.ler("O") <= ev.ler("B0") * 1.05
