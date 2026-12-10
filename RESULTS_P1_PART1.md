# Phase 1, Part 1 results: a sentinel probe, crosstalk and the decoder (simulation)

Scored run of 2026-12-10, `python experiments/p1_part1.py` (225 s), output `results/p1_part1/results.json`, log
`results/p1_part1_run.log`. Predictions: [PREDICTIONS_P1_PART1.md](PREDICTIONS_P1_PART1.md), committed before the run
(git `decfe5d`). Fixes made after the unscored smoke run and before the scored run are listed in git `a009a1d`; they
changed no prediction.

## Scorecard: 7 of 9 pass

| ID | Prediction | Result | |
|---|---|---|---|
| A1 | CSE labels exact | ticks [1457, 4337, 13553, 16433] from the CQB-004 sheet | **PASS** |
| A2 | Instrument reads only its own qubit | 200 random Z channels, largest difference 1.9e-15 | **PASS** |
| A3 | Single readings honest (>= 95% within 3 SE) | 749 of 750 cells (99.9%) | **PASS** |
| A4 | Every hot pair found, <= 1% false flags | 102 of 102 found; 0 false flags among 618 | **PASS** |
| A5 | Cause named right (>= 90%) | singles 8 of 8; pairs 102 of 102 | **PASS** |
| A6 | Decoder P beats calibration-only B0: median >= 15%, significant on >= 8 of 10 | median 23.4% fewer logical errors; significant on 9 of 10 | **PASS** |
| A7 | P beats sublayers-measured-separately B1 on >= 7 of 10 | 8 of 10 | **PASS** |
| A8 | P closes >= 75% of the B0 -> true-model gap | median 58% | **FAIL** |
| A9 | No harm with no crosstalk | P 0.1098% vs B0 0.1077% logical error rate (36 vs 15 discordant shots, p = 0.002) | **FAIL** |

![Logical error rate by device](charts/p1_part1_logical_error_by_device.png)

## What is new here

1. **A sentinel probe plus the CSE-labelled 2 x 2 context design measures crosstalk qubit by qubit and names its
   cause.** Every one of the 102 correlated pairs on the 10 devices was found with no false alarms. Every pair and
   every eligible single qubit was traced to the right cause: the Z-check gates, the X-check gates, or **only the two
   running together**. That last kind is invisible to any check that runs one gate group at a time, and the syndrome
   statistics of the normal error-correction run do not say which gate group is responsible. This is the information a hardware team needs to
   *fix* crosstalk (re-schedule the gates, re-tune a frequency) rather than only decode around it.
2. **A decoder built from the probe makes fewer mistakes:** a median of 23.4% fewer logical errors than the
   calibration-only decoder on a distance-5 surface code, significant on 9 of 10 devices (A6). It beats the decoder
   built from separate gate-group checks on 8 of 10 (A7). That separate-checks decoder was sometimes more than twice
   as bad as using no crosstalk model at all (devices 107 and 109): an incomplete, wrongly-timed model can hurt.
3. **The missing piece is timing, and the simulation pins it down exactly.** A sentinel idles for a whole round, so
   it measures *how often* its qubit is hit, not *when* in the round. The decoder needs the "when", because an
   error before or after a check's gate lights up different checks. The diagnostics (added after the smoke run, not
   pre-registered) show this device by device:
   * the probe's own rates, placed at the true times: **99%** of the gap closed (median);
   * the *true* rates placed at the guessed time (mid-round): 55%, about the same as the probe's 58%.
   So the probe's numbers are right; what is lost is the time within the round. Device by device, P's gap closure
   follows the true-rates-at-guessed-time decoder closely (e.g. device 109: P 2%, true rates at the guessed time
   -1%; device 105: 96% and 97%).

![Gap closed](charts/p1_part1_gap_closed.png)

## What did not work, stated plainly

* **A8 failed** (58% of the gap, not 75%), for the timing reason above.
* **A9 failed.** With no crosstalk at all, the probe decoder made 2% more logical errors than the plain decoder (21
  more failures in 1,000,000 shots; significant). The cause is clear: the decoder model takes every qubit's small,
  noisy single-qubit estimate at face value, including the ones that are only noise. Keeping only significant
  readings is the obvious fix, but it was not the registered method, so it is left for the next part to pre-register.
* **For decoder weights alone, syndrome statistics are better (E1).** With the same number of shots, the
  syndrome-statistics decoder S closed 99% of the gap (median) and beat P on 9 of 10 devices. It learns the timing
  directly, because it reads the error-correction run itself.

## Exploratory results

* **E1** S vs P at equal budget (2.72 M shots per device): S closes 98.9% of the gap (median); S significantly better
  than P on 9 of 10; P better on 0.
* **E2** Shots per probe circuit (median gap closed): 2,000: 52% · 5,000: 55% · 20,000: 58% · 100,000: 54%. More
  shots barely help; the limit is timing, not noise. At 2,000 shots one device (107) became much worse, so about
  5,000 is the practical floor.
* **E3** Distance 3: P significantly better than B0 on 7 of 10; median gap closed P 87%, S 100%. Median logical
  error reduction only 2.4%, because at distance 3 several devices had little to gain.
* **E4** The full calibration is 136 circuits (34 sentinel settings x 4 contexts). A decoder-only calibration needs
  contexts 00 and 11: 68 circuits. At 5,000 shots that is 340,000 shots: about 2 minutes of IBM processor time at
  the rate of Phase 7's `cqd check` job (8 circuits x 4,096 shots in about 12 s), before queueing.

## What this means for the series

* **Role of the CSE in Part 1:** the labels of the four contexts, exact and checked. The useful work was done by the
  plane-17 sentinel (from the CSE's Phase 7) and the 2 x 2 design.
* **The honest division of labour:** syndrome statistics for the decoder's weights; the sentinel probe for *finding
  and explaining* crosstalk: which qubits, which pairs, which gate group, and the "only when together" kind.
* **Next, Part 1b (to pre-register): a timing-resolved probe.** Run the context's gates only up to CX layer k
  (k = 1..4), so the differences give the rate per layer. That needs **more than four labelled contexts**. The CSE
  catalogue's largest ordered time map is 2 bits (4 positions); no 3-bit shaper is known yet. Finding one (already on
  the CQBlocks "next 200" list) would give Part 1b exactly the 8 ordered labels it needs: a real job for the engine
  that the current catalogue cannot yet do.
* **Then Part 2: IBM hardware.** Is real crosstalk like the model? Does the sentinel reading on a code qubit still
  belong to that qubit when the gates around it run (the model's key assumption)?

## Limits of Part 1

Simulation only. The crosstalk model (phase errors on data qubits, with causes A, B or AB and a time within the round)
is a reasonable picture of spectator dephasing and ZZ crosstalk, but real devices also have crosstalk on ancilla
qubits, leakage, drift over time, and non-Pauli errors, none of which are modelled here. The model assumes a data
qubit's crosstalk does not depend on whether its own gates run, which is what lets it idle as a sentinel; Part 2 must
test that on hardware.

---
Credit: Thomas Michael Chilzer Jr. (author); Patch (ChatGPT, OpenAI), who proposed the problem and the first design;
Claude (Anthropic), who designed and ran the simulation and wrote the code and this report under the author's
direction. See [CONTRIBUTIONS.md](CONTRIBUTIONS.md).
