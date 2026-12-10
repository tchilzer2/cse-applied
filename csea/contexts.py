"""The four operating contexts of the experiment, labelled by the Chilzer State Engine (CSE).

Configuration H5 + CQB-004 (selected for this application by Patch, checked here against the published data sheet).
In host H5, CQB-004 is pinned and moves time by 2,880 ticks; H5's own time-carrying part moves time by 12,096 ticks.
With both written bits, the engine's input-level -> tick map has 2 time-carrying bits and is strictly increasing
(the sheet's ``shaping_ticks``). Each of the four ticks names one context of the 2 x 2 design:

    bits (b_B b_A)   tick     context
    00               1,457    quiet: neither stabilizer sublayer runs
    01               4,337    sublayer A only (Z-type stabilizer gates)
    10               13,553   sublayer B only (X-type stabilizer gates)
    11               16,433   A and B together (normal error-correction operation)

What the CSE does here, stated plainly: it supplies four exact, distinct, ordered labels with a known
structure (tick = t0 + b_A * 2880 + b_B * 12096). It does not run gates or time anything on the hardware. The labelling
is bookkeeping; the physics of Part 1 is in the probe (probe.py) and the decoders (decoders.py).
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

SHEET = Path(__file__).resolve().parent.parent / "data" / "CQB-004_sheet.json"


@dataclass(frozen=True)
class Context:
    bits: str          # "b_B b_A", e.g. "01" = A only
    tick: int
    a: bool            # sublayer A (Z-type stabilizer gates) runs
    b: bool            # sublayer B (X-type stabilizer gates) runs
    name: str


def load_sheet(path: Path = SHEET) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def contexts(path: Path = SHEET) -> list[Context]:
    s = load_sheet(path)
    h5 = s["hosts"]["H5"]
    assert s["id"] == "CQB-004" and h5["role"] == "pinned" and h5["time_carrying"] and h5["time_bits"] == 2
    ticks = h5["shaping_ticks"]
    t0, d_blk = ticks[0], h5["delta"]
    d_host = ticks[2] - t0
    names = {"00": "quiet", "01": "A only", "10": "B only", "11": "A and B"}
    out = []
    for i, bits in enumerate(["00", "01", "10", "11"]):
        b_b, b_a = int(bits[0]), int(bits[1])
        t = t0 + b_a * d_blk + b_b * d_host
        assert t == ticks[i], "tick map is not t0 + bA*delta_block + bB*delta_host"
        out.append(Context(bits, t, bool(b_a), bool(b_b), names[bits]))
    assert all(x.tick < y.tick for x, y in zip(out, out[1:])), "tick map not strictly increasing"
    assert t0 + d_blk + d_host < h5["L"] // 2
    return out


CONTEXTS = contexts()
BY_BITS = {c.bits: c for c in CONTEXTS}
