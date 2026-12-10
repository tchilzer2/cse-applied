"""Part 1b, step 1: find an engine that gives 8 exact, ordered labels (a 3-bit shaper), gate it, write its sheet.

Needs a checkout of tchilzer2/cqblocks (the CQBlocks toolkit and its 200 blocks + 2,000 clocks):
    python experiments/p1b_engine.py --cqblocks C:/path/to/CQBlocks [--scan]

--scan  repeats the full search (hosts H5 and H7x, every pair of pieces from the 200 CQBlocks and 2,000 CQClocks:
        about 2.4 million engines per host, a few minutes) and records the counts in the sheet.
Without --scan it gates and writes the chosen engine only.

Definitions (CQBlocks): a time bit is a written part whose write moves the tick (Delta != 0). A *shaper* maps input
level 0..2^n-1 (plain binary, bit k driving the k-th smallest Delta) to strictly increasing ticks. A *polarity-coded*
shaper is the same after choosing, per time bit, which write state means input 1 (for the chosen engine: input 1 for one
bit means "not written"; most of the others need two bits flipped); its tick map is still t(level) = t(0) + sum_k bit_k * D_k with fixed steps D_k, strictly increasing.
"""
from __future__ import annotations

import argparse
import itertools
import json
import sys
import time
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "data" / "P1B_engine.json"
CHOSEN = ("H5", "CQB-020", "CQC-0734")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cqblocks", required=True)
    ap.add_argument("--scan", action="store_true")
    a = ap.parse_args()
    root = Path(a.cqblocks)
    sys.path.insert(0, str(root))
    from cqb.function import check_in_host
    from cqb.hosts import HOST_PARTS, host
    from cqb.lab.cse import CSE
    from cqb.lab.parts import Part

    def mk(sid, planes, fam):
        return Part(sid, [tuple(x) for x in planes], "flattened construct", fam)

    bsheets = {d.name: json.loads((d / "sheet.json").read_text()) for d in sorted((root / "blocks").iterdir())}
    csheets = {s["id"]: s for s in (json.loads(l) for l in
                                    (root / "clocks" / "CQClocks.jsonl").read_text().splitlines() if l.strip())}

    def codings(f):
        """(kind, offsets, polarity) of an increasing coding with the FEWEST flipped bits: 'plain' (CQBlocks definition,
        no flips), else 'polarity'. (Before 2026-12-10 this took the first coding in product order, not the fewest.)"""
        tp = f.time_parts
        ticks, inc, _ = f.ordered_map()
        if inc:
            return "plain", [t - ticks[0] for t in ticks], (0,) * len(tp)
        for pol in sorted(itertools.product((0, 1), repeat=len(tp)), key=sum):
            eff = sorted((f.L2 - f.delta[i]) % f.L2 if p else f.delta[i] for i, p in zip(tp, pol))
            offs = [sum(((lev >> k) & 1) * eff[k] for k in range(len(eff))) for lev in range(2 ** len(eff))]
            if all(y > x for x, y in zip(offs, offs[1:])) and offs[-1] < f.L2:
                return "polarity", offs, pol
        return None

    scan = None
    if a.scan:
        # fast path for the scan: sheet ticks (the chosen engine below is rebuilt and gated from planes)
        def fast(s, fam):
            p = mk(s["id"], s["planes"], fam)
            p.__dict__["ticks"] = list(s["ticks"])
            return p
        blocks = [fast(s, "cqb") for s in bsheets.values()]
        clocks = [fast(s, "cqclock") for s in csheets.values()]
        scan = {}
        t0 = time.time()
        for hname in ("H5", "H7x"):
            H = host(hname)
            res = {"engines": 0, "three_or_more_time_bits": 0, "plain_shapers": 0, "polarity_shapers": 0,
                   "polarity_by_fewest_flips": {}, "time_bits": {},
                   "examples": []}
            for pieces in itertools.chain(itertools.combinations(blocks, 2), itertools.product(blocks, clocks),
                                          itertools.combinations(clocks, 2)):
                f = CSE(H + list(pieces))
                res["engines"] += 1
                if len(f.time_parts) < 3:
                    continue
                res["three_or_more_time_bits"] += 1
                nb = str(len(f.time_parts))
                res["time_bits"][nb] = res["time_bits"].get(nb, 0) + 1
                c = codings(f)
                if c:
                    res[c[0] + "_shapers"] += 1
                    if c[0] == "polarity":
                        k = str(sum(c[2]))
                        res["polarity_by_fewest_flips"][k] = res["polarity_by_fewest_flips"].get(k, 0) + 1
                    if len(res["examples"]) < 10:
                        res["examples"].append(dict(pieces=[p.name for p in pieces], L=f.L, kind=c[0],
                                                    offsets=c[1], flipped=sum(c[2])))
            scan[hname] = res
            print(hname, {k: v for k, v in res.items() if k != "examples"}, f"[{time.time() - t0:.0f}s]", flush=True)

    hname, bid, cid = CHOSEN
    B = mk(bid, bsheets[bid]["planes"], "cqb")
    C = mk(cid, csheets[cid]["planes"], "cqclock")
    assert B.ticks == bsheets[bid]["ticks"] and C.ticks == csheets[cid]["ticks"], "sheet ticks do not recompute"
    H = host(hname)
    f = CSE(H + [B, C])
    names = [p.name for p in f.parts]
    kind, offs, pol = codings(f)
    tp = f.time_parts
    steps = sorted((((f.L2 - f.delta[i]) % f.L2 if p else f.delta[i]), i, p) for i, p in zip(tp, pol))
    levels = []
    for lev in range(8):
        w = {i: 0 for i in f.written}
        for k, (_, i, p) in enumerate(steps):
            w[i] = ((lev >> k) & 1) ^ p
        writes = [w[i] for i in f.written]
        pr0, pr1 = f.predict(writes, 0), f.predict(writes, 1)
        levels.append(dict(level=lev, bits=format(lev, "03b"), writes=writes, tick=pr0["ticks"][0],
                           tick_half=pr0["ticks"][1], pattern=list(pr0["pattern"]), control1_tick=pr1["tick"]))
    ticks = [x["tick"] for x in levels]
    assert all(y > x for x, y in zip(ticks, ticks[1:])), "not strictly increasing"
    assert [t - ticks[0] for t in ticks] == offs
    gate = check_in_host(C, H + [B])
    assert gate["complete"] and gate["agree"] and gate["all_two_state"], gate
    sheet = dict(
        engine=f"{hname} + {bid} + {cid}", host=hname, host_parts=HOST_PARTS[hname], pieces=[bid, cid],
        L=f.L, half_period=f.L2, X0=f.X0, carriers=[names[i] for i in f.carriers],
        written=[names[i] for i in f.written], coding=kind,
        time_bits=[dict(input_bit=k, part=names[i], delta=f.delta[i], step=s, input1_means="not written" if p
                        else "written") for k, (s, i, p) in enumerate(steps)],
        levels=levels, ticks=ticks, steps=[s for s, _, _ in steps],
        gate=dict(gate, note="built construct (direct addressing) vs engine prediction: ticks, offsets, every part's "
                             "state and class words, for every write pattern and both Auxiliary Control phases"),
        pieces_planes={bid: bsheets[bid]["planes"], cid: csheets[cid]["planes"]},
        search=scan if scan is not None else json.loads(OUT.read_text())["search"] if OUT.exists() else None,
    )
    OUT.write_text(json.dumps(sheet, indent=1), encoding="utf-8")
    print("engine", sheet["engine"], "coding", kind, "ticks", ticks, "steps", sheet["steps"], "gate", gate)
    print("wrote", OUT)


if __name__ == "__main__":
    main()
