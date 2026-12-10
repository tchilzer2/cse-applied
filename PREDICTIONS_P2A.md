# Phase 1, Part 2a predictions: the sentinel probe on an IBM chip

Committed to git **before any job is sent to IBM**. Code: `csea/chip.py`, `experiments/p2a_chip.py`; tests
`tests/test_chip.py`. Free preparation already done (no processor time): circuit check `results/p2a/check.json`,
rehearsal on a simulated copy of the chip `results/p2a/rehearsal.json`.

## The question
Parts 1 and 1b rest on one assumption: that real chips have crosstalk that depends on which neighbouring operations
run, and that an idle sentinel qubit can see it, qubit by qubit, and name the cause. **Does that hold on an IBM Heron
chip?** This part measures it directly. It does not test a decoder (that would be Part 2b).

## Design (`csea/chip.py` explains every step)
* **A line of 21 connected qubits** on the chip: 11 data qubits and 10 helpers in between, as in a repetition code.
  In each of two settings, every other data qubit is an idle **sentinel** (|+>, a spin echo halfway, read in the X
  basis; ideal reading 0); the rest are active.
* **Ten rounds**, each with 5 slots: H on helpers · slot A (each helper's CZ with its left data qubit) · slot B (its
  CZ with its right data qubit) · H on helpers · slot M (helpers measured mid-circuit). CZs that touch a sentinel never
  run. So for a sentinel, **A = the gate on its left, B = the gate on its right, M = the helper measurements on both
  sides.**
* **8 contexts = A, B, M each on or off (2 x 2 x 2).** An operation that is off is replaced by a delay of exactly its
  length, so all 8 contexts of a setting last exactly as long (checked on the transpiled circuits: 6,519 dt and
  6,619 dt, about 26.5 us). Plain waiting therefore cannot create a difference between contexts.
* **Labels: the Part 1b engine, H5 + CQB-020 + CQC-0734.** Level = A + 2B + 4M; ticks quiet 7,793 · A 17,873 ·
  B 25,937 · AB 36,017 · M 46,673 · AM 56,753 · BM 64,817 · ABM 74,897. As before, the engine supplies exact ordered
  labels; it runs nothing on the chip.
* **Estimates.** For each sentinel, the 8 readings give, by exact inversion (`channels`), the flip probability of seven
  channels: A, B, M (present when that factor is on), AB, AM, BM (present only when both are on) and ABM. A channel is
  **flagged** at z >= 4. Neighbouring sentinels (two data qubits apart) are checked for correlated readings; the run
  is done in two passes (the second in reverse order) to check stability.
* **No error mitigation, no dynamical decoupling, no twirling** (nothing may touch the idle sentinels); SamplerV2 with
  those options switched off explicitly.

## What the rehearsal shows (free; simulated copy of the chosen line on ibm_kingston, today's calibration)
Quiet-context readings 2.8% to 10.6%. Detection floor at z = 4: **about 0.11% per round** for A, B and M, 0.15% for
two-factor channels, 0.22% for ABM (1.1%, 1.5%, 2.1% over the 10 rounds). Seven planted channels of every kind, 1.5%
to 3.9% over 10 rounds: **7 of 7 found**, estimates within about one standard error; no false flags among 77 cells
without plants.

## What is already known (and what we therefore expect)
Harper et al. (arXiv:2504.07258; Nature Communications 2026) ran simultaneous randomized benchmarking on IBM's
156-qubit Heron Marrakesh and found **no significant crosstalk**. They estimated crosstalk from mid-circuit
measurement to be at least ten times smaller than idling and measurement errors, and report strong crosstalk only on an
early (2024) Heron. Other work on superconducting chips found that measurement-induced dephasing of idle neighbours can limit
circuits with mid-circuit measurement (arXiv:2403.18768). **So the most likely outcome here is a clean upper limit, not a large effect**, with
measurement crosstalk (M) the likeliest to show. The predictions below say that in advance.

## Chip, qubits, cost
* **Chip: ibm_kingston**; if it is not operational on the day, ibm_marrakesh. The 21-qubit line is chosen on the day
  by `p2a_chip.py pick` (rule in `pick_chain`: lowest sum of CZ errors + 0.3 x readout errors + a short-T2 penalty;
  CZ error < 1%, readout error <= 5%). If the line differs from `data/P2A_chain.json`, `check` and `rehearse` are run
  again and the new line is committed before anything is submitted. The predictions do not change.
* **Pilot** (not scored): 2 circuits (even setting, quiet and ABM) x 2,000 shots. Measures the real cost per shot and
  the quiet reading. About 5 seconds.
* **Main:** 2 settings x 8 contexts x 2 passes = 32 circuits x 10,000 shots = 320,000 shots (20,000 per context per
  sentinel). Estimated about 90-120 s: the author's 22 earlier jobs were charged 0.27-0.34 ms per shot (their circuits were
shorter; these last about 26 us, which adds a little). **Hard cap:
  150 s.** If the pilot's measured rate would take the main run over the cap, the shots per circuit are reduced to fit
  (rounded down to a thousand); below 5,000 per circuit the main run is not sent.
* **Stop rule:** if the pilot's quiet reading is above 25% on any sentinel, the main run is not sent (the instrument
  is not working) and that is reported.
* Total: about **2 minutes** of the 10-minute monthly allowance.

> **Amendment (2026-12-10, 05:40 ET, committed before any Part 2a job was sent).** (1) *The allowance is a rolling
> 28-day window, not a monthly reset.* IBM's usage API reports a period whose start and end move with the clock
> (end 19:09Z at 02:12 ET, 21:57Z at 04:59 ET, 22:20Z at 05:22 ET), and all 9.795 RU used so far comes from 22 jobs on
> 2026-12-03/04. That time returns around 2026-12-31 (6.98 RU) and 2027-01-01 (2.82 RU). Until then 0.205 RU (about
> 12 charged seconds) remains. (2) *The pilot becomes a preview run* that uses that remainder: the main run's exact
> layout (2 settings x 8 contexts x 2 passes = 32 circuits), at **700 shots per circuit** (22,400 shots; estimated
> 9.6 s). It is analysed with the same code as the main run, and the exploratory analyses (EXPLORATORY_P2A.md) run on
> it, but **it is not scored**: C1–C8 are judged on the main run only. Its detection floor is about 0.4% per round
> (the main run's: 0.1%). The stop rule now covers all 11 sentinels (every quiet circuit). Its measured cost per shot
> sets the main run's shot count as before. (3) The main run waits until the window frees. The line is picked again
> then, as already stated above.

## Predictions
| ID | Prediction | Fails if |
|---|---|---|
| C1 | **Labels exact:** the engine sheet (ticks above) passes its checks, as in Part 1b T1. | any disagreement |
| C2 | **The instrument works on the chip:** quiet reading <= 15% on >= 9 of 11 sentinels. | fewer than 9 |
| C3 | **No gate crosstalk above the floor:** no A, B or AB channel flagged on >= 9 of 11 sentinels. | fewer than 9 |
| C4 | **Measurement crosstalk small:** M channel < 2% over 10 rounds (about 0.2% per round) on >= 9 of 11 sentinels. | fewer than 9 |
| C5 | **No measurement interactions:** AM, BM or ABM flagged on at most 1 sentinel. | 2 or more |
| C6 | **Sentinel readings stay local:** neighbouring sentinels uncorrelated, \|z\| < 4, in >= 95% of the 72 (pair, context) cells. | fewer than 95% |
| C7 | **Stable during the run:** pass 1 vs pass 2, \|z\| < 4 in >= 98% of the 88 (sentinel, context) cells. | fewer than 98% |
| C8 | **Cost as stated:** main job charged <= 150 s. | more than 150 s |

Reported whatever the outcome (exploratory): every sentinel's seven channel estimates with standard errors and 95%
upper limits; the number of M flags; the quiet readings next to the rehearsal's; the pilot's cost per shot.

A result that flags crosstalk where the literature leads us to expect none would be **reported as a finding**, with
the run repeated on the backup chip only if the author decides to spend the time.

## Limits
One line of 21 qubits on one chip on one day. Only phase (Z-type) errors on idle sentinels that survive a spin echo
are seen: static coherent phase shifts equal in both halves cancel, and bit flips (T1) count only as background. The
floor is about 0.1% per round; smaller effects give an upper limit only.
