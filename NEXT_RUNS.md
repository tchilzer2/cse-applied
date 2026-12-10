# Next runs on IBM hardware (plan; prepared 2026-12-10)

## When there is time
IBM's Open Plan allowance is **10 RU in a rolling 28-day window**: each job counts for 28 days after it runs, and
there is no monthly reset date. Usage in the window on 2026-12-10: 9.987 RU (22 jobs on 2026-12-03/04, plus the
preview run and follow-up Z on 2026-12-10). It comes back:

| About | Returns | Available |
|---|---|---|
| 2026-12-31, 5 pm ET | 6.98 RU (the 8 jobs of Dec 3) | ~7.0 RU |
| 2027-01-01, noon ET | 2.82 RU (the 14 jobs of Dec 4) | ~9.8 RU |
| 2027-01-07, 6 am ET | 0.19 RU (today's two jobs) | 10 RU |

The account is a trial that ends around 2027-01-01. It must be upgraded first (the author does this; the Open Plan
stays free). IBM's one-time 180-RU offer needs an upgraded account and 20 RU used within 12 months: 9.987 now, so
about 10 more, which the window allows in full from about 2027-01-07.

## Run 1: Part 2a main run (scored; about 2.2 RU)
Exactly as fixed in PREDICTIONS_P2A.md: 32 circuits × 10,000 shots. Measured cost 0.40 ms per shot
(preview, including overhead), so about 132 s against the 150 s cap.
```
python experiments/p2a_chip.py pick --backend ibm_kingston     # the line, from that day's calibration; commit
python experiments/p2a_chip.py check && python experiments/p2a_chip.py rehearse   # only if the line changed; commit
python experiments/p2a_chip.py main --submit --cap 150 --ms-per-shot 0.40
python experiments/p2a_chip.py analyse main                    # scores C1-C8; saves every shot
python experiments/p2a_explore.py data                         # X1-X5
python experiments/p2a_leads.py main                           # leads L1-L3 (EXPLORATORY_P2A.md)
```
The chain rule is unchanged, so qubit 53 (the anomalous helper seen in follow-up Z) may be chosen again. That is
allowed: the predictions fix the rule, not the qubits, and the anomaly is reported either way.

## Run 2: follow-up M, the measurement-linked effect (about 0.3 RU; design to be fixed before its job)
Question: why does a helper that changes state mid-circuit disturb its neighbour, when the static coupling (follow-up
Z) is too small to do it? Plan: the sentinel probe with helpers flipped to |1> at a chosen round, with and without
mid-circuit measurement of the helpers in the rounds that follow, and with and without a reset after each
measurement. Measured-and-flipped minus flipped-only isolates the measurement. Reset vs no reset tells whether
leaving the helper excited (or leaked) is what matters. Predictions and a simulated check are committed before
its job, as for Z.

## Run 3: Part 2b, the decoder on hardware (the rest of the window; design after Run 1)
A repetition-code memory on the same kind of line, decoded with and without the probe's context model and, if L1
holds, with the helpers' own reading history as extra decoder input (a helper that changed state flags a likely
phase error on its neighbour). Sized from Run 1's results.

## Order and budget for the first full window (10 RU)
Run 1 (~2.2) → Run 2 (~0.3) → Run 3 (up to ~7, sized after Run 1). Every job needs the author's go and is sent with
`--submit` only.
