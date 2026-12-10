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

## The preview run (2026-12-10, job dcdic4dorb1c738sgjsg, ibm_kingston; not scored)
32 circuits × 700 shots, charged 9 s (0.136 RU; 0.40 ms per shot including the job's overhead). Stop rule passed
(quiet 3.1%–13.1% on all 11 sentinels; chip/model ratio median 1.14). No channel flagged on any sentinel; locality
0 of 72 and drift 0 of 88 cells at |z| ≥ 4; the 77 channel z-scores have mean 0.17 and SD 1.09 (noise-like).
Exploratory: **X1** helper events at about 2.5× the calibrated model's rate (M context 2.0% against 0.79% per round);
**X2** 9 hits, where 0.007 were expected by chance; X3 none; X4 median ratio 1.12.

**Follow-up of X2 (written after seeing the preview, so it is a lead, not a result).** In the M-only context (no
gates), a sentinel flips more when a neighbouring helper read 1 for unequal numbers of rounds before and after the
sentinel's echo. Pooled over all 20 sentinel–helper pairs: 6.6% when the helper never read 1; **6.5% ± 2.1 when it
read 1 in all 10 rounds** (equal time on both sides of the echo, so a static coupling cancels); 12.1% ± 0.8 at
|imbalance| 1–2; 15.7% ± 2.1 at 3–5. On the 4 strongest pairs (qubits 74–73, 39–53, 70–69, 70–71), it reaches 29%.
This is the signature of a ZZ-type coupling between the sentinel and a helper left in |1> by a mid-circuit measurement
without reset. A shared "bad shot" would also raise the all-10-rounds group.

## Leads, written before the main run (to be checked on the main run's data; still exploratory)
* **L1.** The X2 effect replicates in the M-only context, pooled over all pairs (z ≥ 4), with the all-10-rounds
  group not raised (within 2 SE of the never-1 group).
* **L2.** In the preview, the single-factor channels A, B and M lean positive and the two-factor channels negative
  (pooled z about +2.6, +1.9, +2.5 for A, B, M; −2.2 for AB). That is the Möbius signature of an effect that is
  present when any operation runs, without adding up. One candidate is the same coupling, through helpers put in |1>
  by any gate or measurement. The main run (14× the shots) tells whether it is real: pooled |z| ≥ 4 on A, B and M.
* **L3.** Helper events stay at about 2–3× the calibrated model's rate (X1).

## Follow-up Z: a direct test of the coupling (the rest of the cycle's time, about 0.07 RU)
`experiments/p2a_zz.py`. No gates and no mid-circuit measurement: each sentinel has the probe's |+>, echo and
X-basis read (2 × 9.6 µs). The helpers on one side of every sentinel are put in |1> by an X at the start, and either
flipped back at the echo (**half**: a coupling ζ gives extra flips sin²(πζT/2)) or left there (**full**: the echo
cancels a static coupling). A third case flips **none**. That is 2 settings × 2 sides × (half, full) + 2 × none =
10 circuits × 600 shots (estimated about 4 s). Every one of the 20 sentinel–helper pairs is measured, with left and
right separated. Simulated check: ideal readings all 0; a planted 20 kHz coupling was read back as 20.2 kHz in
half and was absent in full (`results/p2a/zz_check.json`). Readable without ambiguity up to 26 kHz; about 5 kHz is
the smallest visible.

Predictions (made before the job):
* **Z1 (control).** full vs none: |z| < 4 for at least 19 of 20 pairs (the echo cancels).
* **Z2 (replication).** half vs none: z ≥ 3 on at least 3 of the 4 pairs the preview singled out (even d4–helper 3,
  odd d7–helper 6, even d2–helpers 1 and 2).
* **Z3 (map, no pass/fail).** ζ for all 20 pairs, with which pairs are above 5 kHz.
If Z2 fails while Z1 holds, the preview's X2 signal is not a static coupling: it may be measurement-specific (the
helper's state during its own readout), which the main run's M contexts would then have to settle.

### Follow-up Z results (job dcdiestorb1c738sgn4g, ibm_kingston; charged 4 s, 0.057 RU)
* **Z1 passed:** full vs none, |z| < 4 on 20 of 20 pairs (largest |z| 3.4). The echo cancels a helper held in |1>.
* **Z2 failed:** half vs none, z = 1.70, −0.18, 0.87 and 1.10 on the 4 pairs the preview singled out (3 of 4 needed
  z ≥ 3).
* **Z3, the map:** the static coupling is small on every pair, with a median estimate of ζ = 4.3 kHz (largest 8.9 kHz)
  and **95% upper limits below 11.5 kHz on all 20 pairs** (median 7.6 kHz). Pooled over pairs, half mode is
  slightly above none (z = 5.0, an overstatement because the baselines are shared), and full is not (z = −1.6).
  `results/p2a/zz_result.json`, every shot in `raw_zz.npz`, scored by `experiments/p2a_zz_score.py`.
* **Also seen:** helper 6 (qubit 53) still reads 1 in 17–24% of shots after being flipped to |1> and back, while the
  other helpers read 3–9% (T1 over 19 µs plus readout). Qubit 53 was in one of the preview's four strongest pairs.

**What this means, per the rule written above:** a static ZZ coupling of a few kHz exists and the echo cancels it.
It is far too weak to explain the preview's 17–29% sentinel flips after a helper changed state mid-circuit. That
effect, if the main run confirms it (L1), is tied to the measurements themselves. Candidates for a later test are a
helper leaking to |2> during its readout (which shifts its neighbours far more strongly) and the readout acting
differently on a helper in |1>. Its practical meaning stays the same either way: in circuits that measure ancillas
mid-circuit without reset, an ancilla that changes state can leave a phase error on the neighbouring data qubit,
and the ancilla's own readings show when.
