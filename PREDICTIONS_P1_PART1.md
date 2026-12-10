# Phase 1, Part 1 predictions: can a sentinel probe tell a decoder about crosstalk? (simulation)

Committed to git **before the scored run**. Scoring code: `experiments/p1_part1.py`, committed now. The unit tests in
`tests/` were run before this commit; they use their own small devices, never the scored ones below.

## The question
Quantum error correction (QEC) relies on a *decoder*: software that reads the stabilizer checks and works out which
errors happened. The decoder needs an accurate model of the hardware's errors. **Crosstalk** breaks that model: a
qubit's error rate changes when neighbouring gates run, some errors only appear when two groups of gates run
**at the same time**, and some strike two qubits together. Calibrating gates one group at a time misses all of that.

Part 1 asks, in simulation: **if a device has crosstalk of this kind, can the Chilzer plane-17 sentinel probe measure
it per qubit and per operating context, and does a decoder built from those measurements make fewer logical errors?**
And how does it compare with the best known way to calibrate a decoder: reading the error correction's own syndrome
correlations?

## What does what
| Piece | Role | Source |
|---|---|---|
| Chilzer State Engine, H5 + CQB-004 | Four exact, ordered labels for the four operating contexts of a 2 x 2 design (ticks 1,457 / 4,337 / 13,553 / 16,433). Bookkeeping; it runs no gates. | CQBlocks data sheet (data/CQB-004_sheet.json) |
| Plane-17 probe (sentinel + block) | The measuring instrument: the sentinel's odd-outcome rate is its own qubit's phase-error rate (local-witness law). | Rotational Relationship Lab part 3, Phase 7 |
| Surface code, decoder | Standard: Stim rotated surface code (X-basis memory), PyMatching | Gidney 2021; Higgott & Gidney 2023 |
| Syndrome-correlation calibration | The strong comparison method | Spitz et al. 2018; Google Quantum AI 2021; Remm et al. 2026 |

## Simulated devices (fixed here)
* Code: rotated surface code, X-basis memory. Headline: distance d = 5, 5 rounds. Exploratory: d = 3, 3 rounds.
* Base noise: uniform circuit-level noise, p = 0.002 (two-qubit gates, idle data per round, reset, measurement).
* Crosstalk (`csea/code.py`, `make_device`): each data qubit is *hot* with probability 0.30 (extra Z error per round,
  log-uniform in [0.002, 0.012]); each pair of data qubits sharing a stabilizer is *hot* with probability 0.15 (joint
  Z Z error per round, log-uniform in [0.002, 0.008]). Each feature has a cause, uniform over **A** (Z-stabilizer gates
  running), **B** (X-stabilizer gates running), **AB** (only when both run at once), and strikes after CX layer 1, 2,
  3 or 4 of the round (uniform).
* Headline devices: seeds 101-110 (10 devices). Quiet device (no crosstalk): seed 201.
* Probe: N = 20,000 shots per setting per context, all four contexts. Probe seed = device seed + 1000.
* Evaluation: 1,000,000 fresh syndrome shots per device (seed + 2000), every decoder decodes the same shots.
* Syndrome calibration S: as many error-correction shots as the probe used in total (seed + 3000).
* Significance threshold for flags: z-score >= 4. Paired decoder comparisons: exact one-sided McNemar test.

## Predictions
| ID | Prediction | Fails if |
|---|---|---|
| A1 | **The CSE labels are exact.** From the CQB-004 sheet: H5 ticks = t0 + b_A * 2880 + b_B * 12096 = [1457, 4337, 13553, 16433], four distinct, strictly increasing. | any mismatch |
| A2 | **The instrument reads only its own qubit (exact).** For 200 random Z-error channels on the 4 probe qubits (singles and correlated patterns), the probe's odd-outcome probability equals the probability that the sentinel was hit, to 1e-12. | any difference > 1e-12 |
| A3 | **Single readings are honest.** Over all 10 devices, contexts 01 / 10 / 11 and data qubits: \|estimate - true marginal excess\| <= 3 standard errors in >= 95% of cells. | < 95% |
| A4 | **Pairs are found.** In context 11, every true hot pair is flagged; among candidate pairs that are not hot, <= 1% are flagged. | a hot pair missed, or > 1% false flags |
| A5 | **The 2 x 2 design names the cause.** Hot single qubits with probability >= 0.006 that belong to no hot pair: >= 90% get the right cause (A, B or AB). Hot pairs: >= 90% get the right cause. | < 90% in either |
| A6 | **Headline: the probe makes a better decoder.** d = 5: decoder P has a lower logical error rate than B0 (calibration only); median relative reduction over the 10 devices >= 15%, and P is significantly better (p < 0.01) on >= 8 of 10 devices. | median < 15%, or < 8 devices |
| A7 | **Measuring in the real operating context matters.** P is significantly better (p < 0.01) than B1 (sublayers measured separately) on >= 7 of 10 devices. | < 7 devices |
| A8 | **Close to the best possible.** P closes >= 75% of the gap between B0 and the oracle O: median over devices of (LER_B0 - LER_P) / (LER_B0 - LER_O) >= 0.75. | median < 0.75 |
| A9 | **No harm when there is nothing to find.** Quiet device: P is not significantly worse than B0 (one-sided p >= 0.01). | P significantly worse |

Exploratory (reported, no pass/fail):
* **E1** Decoder S (syndrome correlations) against P at the same total shot budget, and against the oracle.
* **E2** Shot budget: P's gap closure at N = 2,000, 5,000, 20,000 and 100,000 shots per setting.
* **E3** The same comparison at d = 3.
* **E4** By construction the decoder model uses only contexts 00 and 11; contexts 01 and 10 serve diagnosis (A5).
  Report the shots a decoder-only calibration would need.

## What would count as success, and what would not
A6 and A8 passing means: *in simulation, under this crosstalk model,* sentinel measurements carry what the decoder
needs. It does not show that real hardware behaves like the model (Part 2 tests that on IBM hardware), and it does not
by itself beat the syndrome-correlation method (E1 answers that honestly, whichever way it goes).
