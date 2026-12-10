# Phase 1, Part 1b predictions: a timing-resolved sentinel probe (simulation)

Committed to git **before the scored run**. Scoring code: `experiments/p1b.py`, committed now. Unit tests
(`tests/test_timing.py`) use their own small devices, never the scored ones below.

## The question
Part 1 found the one thing the sentinel probe was missing: a sentinel that idles through a whole round learns *how
often* its qubit is hit, not *when* in the round, and the decoder needs the when (probe rates at the true times closed
99% of the gap; at a guessed time, 58%). **Can the probe learn the timing itself, by stopping the round after each of
its four CX layers, and does that close the gap?** And can the Chilzer State Engine supply the eight exact, ordered
labels this design needs?

## The eight contexts (`csea/timing.py`)
quiet · A (Z-check gates, full round) · B (X-check gates, full round) · AB@1, AB@2, AB@3, AB@4 (both sublayers, round
stopped after CX layer 1, 2, 3, 4; AB@4 is normal operation) · quiet again (drift check, run last). The decoder model
uses quiet and AB@1..4; A and B name the cause; the repeat checks the baseline.

**Decoder model rule (P_T), fixed here:** a qubit or pair enters the model only if its full-round excess (AB@4 over
quiet) is significant (singles z >= 3; pairs flagged at z >= 4); its rate in layer k is the XOR-increment of its
excess from AB@(k-1) to AB@k (negative increments set to 0), placed after CX layer k. A qubit's pair contributions are
removed layer by layer before its single rates are taken. (The z >= 3 admission is the fix for Part 1's A9 failure.)

## Engine labels
Part 1's engine (H5 + CQB-004) has 2 time bits: 4 labels. Eight contexts need a **3-bit shaper**, and the CQBlocks
catalogue lists none. Before this file was written, `experiments/p1b_engine.py --scan` searched hosts H5 and H7x with
every pair of pieces from the 200 CQBlocks and 2,000 CQClocks (2,418,900 engines per host):

| host | engines | 3 time bits | shapers, plain binary (catalogue definition) | shapers, polarity-coded |
|---|---|---|---|---|
| H5 | 2,418,900 | 2,718 | **0** | **165** |
| H7x | 2,418,900 | 0 | 0 | 0 |

A plain-binary 3-bit shaper does not exist among them (nor, in a separate exploratory check, among H5 + three CQBlocks:
1,313,400 engines, 120 with 3 time bits, 0 plain-binary shapers). It exists once one time bit is **polarity-coded**: input 1 for that bit means *not written*.
The tick map is still t(level) = t(0) + sum_k bit_k x step_k, with fixed steps, strictly increasing.

**Chosen engine: H5 + CQB-020 + CQC-0734** (the smallest period of the 165, L = 181,440). Sheet: `data/P1B_engine.json`.

| input level | context | tick |
|---|---|---|
| 0 | quiet | 7,793 |
| 1 | A | 17,873 |
| 2 | B | 25,937 |
| 3 | AB@1 | 36,017 |
| 4 | AB@2 | 46,673 |
| 5 | AB@3 | 56,753 |
| 6 | AB@4 | 64,817 |
| 7 | quiet again | 74,897 |

Steps: 10,080 (CQB-020, written), 18,144 (H5's inner5 part, input 1 = not written: its own shift is 72,576 = -18,144
mod L/2), 38,880 (CQC-0734, written). The gate (built construct, direct addressing, vs the engine's prediction of
ticks, offsets, every part's state and class words) agrees on all 64 write patterns and both Auxiliary Control phases.

> **Correction (2026-12-10, after the scored run; found in an audit).** Two descriptions above were imprecise; no
> prediction, number or label is affected. (1) The 165 polarity-coded shapers do not all need just *one* flipped bit:
> with the fewest flips counted, **4 need one bit and 161 need two**. (2) The chosen engine is not "the" smallest
> period: **5 of the 165 share the smallest period (181,440)**; the 4 one-flip shapers are among them, and H5 + CQB-020
> + CQC-0734 is the only one of those 4 built with a CQBlock. The search script now reports the fewest flips
> (`experiments/p1b_engine.py`).
As in Part 1, the engine supplies exact ordered labels; it runs nothing on the device.

## Simulated devices
Same generator and base noise as Part 1 (`make_device`, p = 0.002, rotated surface code, X-basis memory). **New device
seeds 301-310** (d = 5, 5 rounds); quiet device seed 401. Probe: N = 20,000 shots per circuit, all 8 contexts (seed
+ 1000). Evaluation: 1,000,000 fresh shots per device (seed + 2000). Syndrome-statistics decoder S: the probe's total
shot budget (seed + 3000). Paired comparisons: exact one-sided McNemar test, alpha = 0.01.

## Predictions
| ID | Prediction | Fails if |
|---|---|---|
| T1 | **The engine's labels are exact.** 8 distinct ticks in the stated order with the affine structure above, and the gate agrees for every write pattern and both Auxiliary Control phases. (Checked before this file was committed; the scoring script re-checks the sheet. Listed so it cannot silently change.) | any disagreement |
| T2 | **The probe finds when.** For hot pairs, and for hot single qubits with probability >= 0.006 that belong to no hot pair, the layer with the largest increment is the true layer in >= 90% of cases. | < 90% |
| T3 | **Headline: the gap closes.** Decoder P_T closes >= 85% of the gap between B0 (calibration only) and the true model O: median over the 10 devices. | median < 0.85 |
| T4 | **Timing beats no timing.** P_T is significantly better than Part 1's probe decoder P on >= 8 of 10 devices. | < 8 |
| T5 | **No harm when there is nothing to find.** Quiet device: P_T not significantly worse than B0. | P_T significantly worse |
| T6 | **Causes still named.** Hot pairs: the cause read from contexts A, B and AB@4 is right in >= 90%. | < 90% |
| T7 | **No false drift alarms.** With no drift in the simulation, \|quiet-again minus quiet\| < 4 standard errors for >= 99% of qubits. | < 99% |

Gap closure = (LER of B0 - LER of decoder) / (LER of B0 - LER of O). A device where O is not better than B0 has no gap
to close (MWPM with the true model is not an exact optimum; this happened on one d = 3 test device in the smoke run):
it is left out of the T3 median and the count is reported.

Part 1's decoder P is rebuilt here from the **same** probe data (AB@4 vs quiet, Part 1's rule, all features at CX layer
2), so T4 isolates the value of the timing. The smoke run (test seeds 31, 32, 41; not scored) was run before this
file was committed and is in `results/smoke_p1b/`.

Exploratory (reported, no pass/fail): **E1** P_T vs S (syndrome statistics) at the same total shot budget. **E2**
P_T's gap closure at N = 2,000, 5,000 and 20,000 shots per circuit. **E3** d = 3. **E4** circuits and shots a hardware
run would need, and the estimated IBM processor time.
