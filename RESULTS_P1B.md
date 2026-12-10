# Phase 1, Part 1b results: a timing-resolved sentinel probe (simulation)

Scored run of 2026-12-10, `python experiments/p1b.py` (232 s), output `results/p1b/results.json`, log
`results/p1b_run.log`. Predictions: [PREDICTIONS_P1B.md](PREDICTIONS_P1B.md), committed and pushed before the run (git
`0a83929`), with the scoring code, the engine search and the unscored smoke run (test seeds 31, 32, 41). Nothing was
changed between that commit and the scored run.

## Scorecard: 7 of 7 pass

| ID | Prediction | Result | |
|---|---|---|---|
| T1 | The engine's 8 labels are exact | ticks 7,793 / 17,873 / 25,937 / 36,017 / 46,673 / 56,753 / 64,817 / 74,897, strictly increasing, affine; gate 64 of 64 patterns, both control phases | **PASS** |
| T2 | The probe finds *when* (>= 90%) | the right CX layer for **116 of 116** hot pairs and eligible hot qubits | **PASS** |
| T3 | Decoder P_T closes >= 85% of the gap to the true model (median) | **98.7%** (devices: 95.0% to 102.2%; none excluded) | **PASS** |
| T4 | P_T beats Part 1's decoder P on >= 8 of 10 | **10 of 10** (largest p = 9e-19) | **PASS** |
| T5 | No harm with no crosstalk | P_T's model is empty on the quiet device, so P_T = B0 exactly (0.1174% both) | **PASS** |
| T6 | Causes still named (>= 90%) | 106 of 106 hot pairs | **PASS** |
| T7 | No false drift alarms (>= 99%) | 250 of 250 qubit readings within 4 SE | **PASS** |

![Logical error rate by device](charts/p1b_logical_error_by_device.png)

## What is new here

1. **The Chilzer State Engine now does a job its catalogue could not do before.** The design needs 8 exact, ordered
   context labels: a 3-bit *shaper*. No such engine is listed in CQBlocks. A full search found that among the
   2,418,900 engines built from host H5 and any two of the 200 CQBlocks and 2,000 CQClocks, **2,718 have three
   time bits, but none is a shaper in the catalogue's plain-binary sense; 165 are, once one or two bits are
   polarity-coded** (input 1 means "not written" for that bit): 4 need one flipped bit, 161 need two. *(Corrected
   2026-12-10: the first version said "one bit" for all 165.)* No engine on host H7x has three time bits at all. The chosen engine,
   **H5 + CQB-020 + CQC-0734** (one of the 4 one-flip shapers, which share the smallest period, 181,440; the only one
   of them built with a CQBlock), gives ticks t(level) = 7,793 + 10,080 b0 + 18,144 b1 + 38,880 b2, strictly increasing
   over all 8 levels. The built construct agrees with the engine's prediction for every write pattern and both
   Auxiliary Control phases (`data/P1B_engine.json`, `experiments/p1b_engine.py`). Polarity coding is a new, simple
   extension of the CSE's shaping law: it turns 165 engines that were not shapers into shapers.
2. **Stopping the round after each CX layer tells the sentinel *when* crosstalk strikes**, and it does so exactly: the
   layer with the largest increase was the true layer for all 116 features scored.
3. **With the timing, the probe-built decoder matches the true-model decoder.** P_T closed 98.7% of the gap (median),
   against 69% for Part 1's rule applied to the **same** measurements; 47% fewer logical errors than the
   calibration-only decoder (median), significant on 10 of 10 devices. Part 1's A9 failure (harm when there is
   nothing to find) is gone: the significance rule kept every noise-only reading out of the model.

![Gap closed](charts/p1b_gap_closed.png)

## What did not work as well, stated plainly

* **Syndrome statistics are still slightly better for decoder weights (E1).** S closed 100.8% of the gap (median,
  same total shot budget). S was significantly better than P_T on 4 of 10 devices (302, 306, 307, 309) and P_T
  better than S on none. The differences are small (largest: device 306, 0.652% vs 0.690%), but the order is clear. The
  probe's advantages are the ones Part 1 found: it names which qubits, which pairs, which gate group, the
  "only when together" kind, and now which CX layer, which is what a hardware team needs to *fix* crosstalk.
* **At distance 3 (E3), P_T was significantly worse than the plain decoder on 2 of 10 devices** (302: 6.99% vs
  6.13%; 310: 3.32% vs 2.40%), and better on 8. A post-hoc diagnostic (`experiments/p1b_diag_d3.py`, **not
  pre-registered**) found the cause. The harm comes from the probe's small leftover pair rates at layers other than
  the main one. It is not a wrong reading: **adding a tiny copy (rate 0.0002) of each true pair at the next layer to
  the *true* model produces the same harm** (device 310: 2.40% becomes 3.31%; 307: 3.29% becomes 4.18%). So it lies in
  how small extra two-qubit mechanisms enter the matching graph at distance 3. Keeping each pair only at its strongest
  layer removes it (302: 6.16%; 310: 2.39%; on all 13 devices checked, d = 3 and d = 5, it was better than P_T or
  within 0.01 percentage points of it). That
  rule is for the next part to pre-register.
* **Fewer shots cost more here than in Part 1 (E2).** The median gap closed was 90% at 2,000 shots, 96% at 5,000 and
  99% at 20,000. At 2,000, two devices fell to 49% and 57%. Splitting the rate over four layers needs more shots per
  circuit than measuring one total.

## Exploratory results

* **E1** S vs P_T at equal budget (5.44 M shots per device): S 100.8%, P_T 98.7% of the gap (medians); S
  significantly better on 4, P_T on 0. Part 1's P from the same data: 68.9%.
* **E2** Shots per probe circuit (median gap closed by P_T): 2,000: 90% · 5,000: 96% · 20,000: 99%.
* **E3** Distance 3: P_T significantly better than B0 on 8 of 10, significantly worse on 2 (see above). Gap-closure
  medians are not meaningful here: on several devices the gap is tiny or the true-model decoder is itself no better
  than B0 (one device), so ratios explode.
* **E4** The full calibration is 272 circuits (34 sentinel settings x 8 contexts); the decoder alone needs quiet and
  AB@1..AB@4, 170 circuits. At 5,000 shots that is 1.36 M and 0.85 M shots. At the rate of Phase 7's `cqd check` job
  (about 0.37 ms per shot), that is roughly 8.3 and 5.2 minutes of IBM processor time, before queueing. The Open
  Plan's 10 minutes per 28 days would cover one decoder-only calibration of a distance-5 patch, not much more.

## What this means for the series

* **Role of the CSE in Part 1b:** the 8 labels, exact, ordered and gated, from an engine that had to be found first.
  Finding it extended the engine's shaping law (polarity coding). In this simulation the labels are bookkeeping, as
  in Part 1; the physics is in the truncated-round design and the sentinel.
* **The method is now complete in simulation:** the probe finds crosstalk, names its cause and its layer, and builds a
  decoder model that matches the truth on distance 5. One rule is to be pre-registered next (pairs at their strongest
  layer only).
* **Next, Part 2: IBM hardware.** Do real devices have context-dependent crosstalk like this model? Does the sentinel
  reading on a code qubit still belong to that qubit when gates run around it? IBM's heavy-hex chips do not host the
  rotated surface code natively, so Part 2 will be designed for the hardware (a repetition code or a small
  heavy-hex patch) and sized to the available processor time.

## Limits of Part 1b

Simulation only, with the same crosstalk model as Part 1 (phase errors on data qubits with a cause and a CX layer).
The truncated contexts assume that a feature striking in layer l appears exactly when the round reaches layer l, and
that stopping the round early changes nothing else. On hardware, the mid-round stop, the measurement that follows it
and any drift between circuits are extra effects; the quiet-again context checks drift, and only that. Real devices
also have ancilla crosstalk, leakage and non-Pauli errors, none modelled here.

---
Credit: Thomas Michael Chilzer Jr. (author); Patch (ChatGPT, OpenAI), who proposed the problem and the first design;
Claude (Anthropic), who designed and ran the simulation, ran the engine search and wrote the code and this report under
the author's direction. See [CONTRIBUTIONS.md](CONTRIBUTIONS.md).
