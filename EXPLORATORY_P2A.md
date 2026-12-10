# Phase 1, Part 2a: exploratory analyses (not scored)

Committed to git **before any job is sent to IBM**, alongside PREDICTIONS_P2A.md. The predictions there (C1–C8) are
the only things this part can pass or fail. The analyses below look for what those predictions do not cover. They are
listed in advance so that nothing is chosen after the data is seen. Anything they turn up is reported as a lead for a
follow-up experiment, not as a result, unless a later run with its own predictions confirms it.

Code: `experiments/p2a_explore.py` (the analyses) and `experiments/p2a_explore_power.py` (positive controls). Every
shot of the hardware run, including the helpers' mid-circuit readings, is saved to `results/p2a/raw_main.npz` by
`p2a_chip.py analyse main`, so anyone can re-run these analyses without IBM.

## What is looked at
* **X1. The helpers' own readings.** The helpers are measured mid-circuit and never reset, so each one carries its
  history. Its events (second differences of its readings, in which a constant parity cancels) are compared with the
  calibrated simulated copy of the chip, along with how they trend over the 10 rounds. This looks for heating,
  leakage or readout that worsens with repeated measurement, none of which the model contains.
* **X2. State-dependent measurement crosstalk.** Does a sentinel flip more often when its neighbouring helpers
  read 1? There are two regressors: the total number of 1s, and |1s before the echo − 1s after|. The sentinel's
  spin echo cancels a constant coupling, but not an imbalance between the two halves. Each sentinel is tested in each
  of the 4 measurement contexts and pooled over them (Stouffer).
* **X3. Correlations between sentinels at every distance.** The scored locality check (C6) covers only neighbouring
  sentinels. This one covers all pairs, up to 20 chain positions apart, plus "bursts" (shots with 3 or more flipped
  sentinels) against the number expected from independent sentinels. Long-range correlated flips would point to a
  shared cause, such as a two-level defect or a radiation event.
* **X4. The chip against its own calibration.** Each sentinel's quiet reading against what IBM's calibration data,
  run through the simulated copy of the chip, predicts for it.
* **X5. The profile along the chain.** Every channel's estimate by position (a table, not a test), to see edge or
  region effects that fall below the flag threshold.

A cell is worth a look at |z| ≥ 4. For each analysis the number of such cells expected by chance is reported with it.
X1's SEs come from 50 batches of shots, which keeps correlations between rounds of one shot.

## Checks made before the run (simulated copy of the chip, `p2a_chip.py` noise model)
**Null (no hidden effects): 0 cells at |z| ≥ 4 in every analysis** (expected by chance: X1 0.034, X2 0.007, X3 0.013).
X4's median ratio was 1.00. (A first version of X1 gave 7 false hits. They came from the first event window,
which is low by construction because nothing is read before round 0. The fix drops that window and compares with the
model instead of with zero. Both changes were made before any hardware data existed.)

**Positive controls (effects injected into simulated shots), what is found:**

| Injected | Found? |
|---|---|
| X1: one helper's readout error growing by 0.02% per round | rate, in 3 of 8 contexts |
| X1: growing by 0.05% per round | rate in 8 of 8, trend in 5 of 8 |
| X1: growing by 0.1% per round | rate and trend in 8 of 8 |
| X2: +0.05% or +0.1% sentinel flip per neighbouring helper reading of 1 | no |
| X2: +0.2% per helper reading of 1 | yes, pooled z = 5.8 |
| X2: +0.8% per unit of imbalance | yes, pooled z = 6.4 |
| X3: two sentinels 8 positions apart flipping together in 0.05% of shots | no |
| X3: in 0.1% of shots | 1 cell |
| X3: in 0.2% of shots | 5 cells |

So these analyses can see effects of a few tenths of a percent. Below that, they give an upper limit, as the scored
analysis does.
