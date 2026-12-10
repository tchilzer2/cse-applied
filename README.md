# CSE Applied

### Putting the Chilzer State Engine to work on real problems

*An exploratory series by Thomas Michael Chilzer Jr. (Chilzer Quantum Labs). Each phase takes the Chilzer State Engine
(CSE) and its tools out of the setting they were built in, aims them at a problem other people already have, and tests
honestly whether they help: predictions written down first, strong existing methods as the comparison, and every
result reported, whichever way it goes.*

**DOI** [10.5281/zenodo.25067203](https://doi.org/10.5281/zenodo.25067203) (all versions; v0.3.0:
[10.5281/zenodo.25073584](https://doi.org/10.5281/zenodo.25073584); v0.2.1: [10.5281/zenodo.25072456](https://doi.org/10.5281/zenodo.25072456); v0.2.0: [10.5281/zenodo.25068800](https://doi.org/10.5281/zenodo.25068800); v0.1.0: [10.5281/zenodo.25067204](https://doi.org/10.5281/zenodo.25067204))
· **Page** [quantum.chilzer.com/applied](https://quantum.chilzer.com/applied)
· **Code** [github.com/tchilzer2/cse-applied](https://github.com/tchilzer2/cse-applied)
· **Data** [huggingface.co/datasets/LightSoldier7/cse-applied](https://huggingface.co/datasets/LightSoldier7/cse-applied)
· **Cite** [quantum.chilzer.com/library/25067203](https://quantum.chilzer.com/library/25067203)

### Start here

| Part | What it is | Predictions (written first) | Results | Status |
|---|---|---|---|---|
| Phase 1, Part 1 | Sentinel probe + 2 × 2 context design, decoder (simulation) | [PREDICTIONS_P1_PART1.md](PREDICTIONS_P1_PART1.md) | [RESULTS_P1_PART1.md](RESULTS_P1_PART1.md) | done, 7 of 9 passed |
| Phase 1, Part 1b | Timing-resolved probe, 8 contexts, 3-bit shaper engine (simulation) | [PREDICTIONS_P1B.md](PREDICTIONS_P1B.md) | [RESULTS_P1B.md](RESULTS_P1B.md) | done, 7 of 7 passed |
| Phase 1, Part 2a | The probe on IBM's Heron chip ibm_kingston | [PREDICTIONS_P2A.md](PREDICTIONS_P2A.md) | [EXPLORATORY_P2A.md](EXPLORATORY_P2A.md) (preview run, follow-up Z, leads) | first look done; scored main run next |
| What comes next | The next IBM runs, when they fit, and their cost | - | [NEXT_RUNS.md](NEXT_RUNS.md) | planned |

Who did what: [CONTRIBUTIONS.md](CONTRIBUTIONS.md) · How to cite: [CITATION.cff](CITATION.cff) · Every number in the
results comes from a file in [`results/`](results/), every chart from [`charts/`](charts/) and the script that drew
it (see [Files](#files)).

| Phase | Problem | Status |
|---|---|---|
| **1** | **Crosstalk and the error-correction decoder.** Quantum computers protect information with error correction; a *decoder* reads the checks and works out what went wrong. It needs an accurate picture of the hardware's errors, and crosstalk (errors caused by neighbouring gates, some only when two gate groups run at once, some striking two qubits together) spoils that picture. | Part 1 (simulation): **done**, 7 of 9. Part 1b (timing, simulation): **done**, 7 of 7. Part 2a (the probe on an IBM chip): **preview run and a follow-up done on ibm_kingston** (not scored; leads found, see below); the scored main run waits for IBM time ([NEXT_RUNS.md](NEXT_RUNS.md)) |

---

## Phase 1, Part 1 in plain words

**The problem.** In a surface code, groups of gates run side by side every round. On real chips, running gates can
disturb nearby qubits. If the decoder doesn't know which qubits are disturbed, how often, and which ones fail
*together*, it makes avoidable mistakes.

**What we tried.** The Chilzer plane-17 probe (from Phase 7 of the Rotational Relationship Lab) has a *sentinel*
qubit whose reading belongs to its own qubit: it shows how often that qubit's phase was knocked over while gates ran
around it. We used the sentinel on every data qubit, alone and in pairs, in four operating contexts: quiet; only the
Z-check gates; only the X-check gates; both together (normal operation). The four contexts are labelled by the CSE
configuration H5 + CQB-004, whose four exact time positions (ticks 1,457 / 4,337 / 13,553 / 16,433) form a 2 x 2
design. Then we built a decoder from what the probe measured and compared it with:

* **B0**, a decoder that only knows the usual calibration (no crosstalk);
* **B1**, one built from checking each gate group separately;
* **S**, the strongest known approach: calibrating the decoder from the error-correction run's own syndrome statistics
  (Remm et al. 2026);
* **O**, a decoder given the true error model (the ceiling).

All of this is in simulation, on 10 simulated devices whose crosstalk was drawn at random from a model fixed in
advance. Everything that would count as success or failure was committed to git before the scored run
([PREDICTIONS_P1_PART1.md](PREDICTIONS_P1_PART1.md)).

**What we found** (details in [RESULTS_P1_PART1.md](RESULTS_P1_PART1.md)); 7 of 9 predictions passed:

* **The probe finds crosstalk and names its cause.** All 102 correlated pairs on the 10 devices were found, with no
  false alarms, and every one was traced to its cause, including crosstalk that appears **only when both gate groups
  run together**, which checking one group at a time cannot see.
* **A decoder built from the probe makes 23% fewer logical errors** (median) than one that knows only the usual
  calibration, significantly so on 9 of 10 devices.
* **It falls short of the ceiling for one identified reason: timing.** The sentinel learns *how often* a qubit is hit,
  not *when* in the round; given the true times, the same measurements match the ideal decoder (99% of the gap). Two
  predictions failed: the gap closed was 58%, not the 75% predicted, and with no crosstalk at all the probe decoder
  was 2% worse than the plain one.
* **For decoder weights alone, the existing syndrome-statistics method is better** (99% of the gap at the same shot
  budget). The two do different jobs: syndrome statistics tune the decoder; the probe *finds and explains*
  crosstalk so it can be fixed.
* **Next:** a timing-resolved probe (Part 1b), which needs 8 ordered context labels. The CSE's catalogue tops out at
  4 today, so a 3-bit shaper block would give the engine a real job here. Then IBM hardware (Part 2).

## Phase 1, Part 1b in plain words

**The gap Part 1 left.** The sentinel learned *how often* each qubit is hit, not *when* in the round, and the decoder
needs the when.

**What we tried.** Stop the round after CX layer 1, 2, 3 or 4 and read the sentinels each time: the increase from one
stop to the next is the rate that strikes in that layer. With quiet, the two gate groups alone and a repeat of quiet
to check drift, that is **8 contexts**, and labelling them needs an engine with 8 exact ordered positions: a 3-bit
shaper, which the CSE catalogue did not have. A search of 2.4 million engines found that none exists in the
catalogue's plain-binary sense, but 165 do once one or two input bits are polarity-coded (4 need one, 161 need two).
**H5 + CQB-020 + CQC-0734**, one of the 4 that need only one, was
chosen and gated (64 of 64 write patterns).

**What we found** (details in [RESULTS_P1B.md](RESULTS_P1B.md)); **7 of 7 predictions passed**
([PREDICTIONS_P1B.md](PREDICTIONS_P1B.md), committed before the run):

* The probe found the right CX layer for **116 of 116** crosstalk features.
* The decoder built from it closed **98.7%** of the gap to the true-model decoder (Part 1's rule on the same data:
  69%), with **47% fewer logical errors** than the calibration-only decoder (median), significant on 10 of 10 devices.
* With no crosstalk it changes nothing (Part 1's A9 failure is fixed).
* Plainly: syndrome statistics are still marginally better for decoder weights (significantly on 4 of 10 devices, by
  small margins). At distance 3, the decoder was worse than plain on 2 of 10 devices. A post-hoc diagnostic traced
  this to how tiny extra pair mechanisms enter the matching graph; it affects the *true* model the same way, and a
  simple rule removes it.

## Phase 1, Part 2a on a real chip: first look (2026-12-10)

**What it is.** The sentinel probe on a line of 21 qubits of IBM's Heron chip **ibm_kingston**: 11 data qubits and 10
helpers between them, like a repetition code. Alternate data qubits are idle sentinels; the others are active. The
8 contexts of a 2 x 2 x 2 design are: the gate on the sentinel's left, the gate on its right, and mid-circuit
measurement of the helpers. They are labelled by the same 8-tick engine as Part 1b. The predictions for the scored
main run were committed before any job ([PREDICTIONS_P2A.md](PREDICTIONS_P2A.md)). So were the exploratory analyses
([EXPLORATORY_P2A.md](EXPLORATORY_P2A.md)) and every change to the plan.

**What has run so far** (the last of IBM's free time in the current window, 13 s of chip time in all):

* **A preview run** (the main run's exact layout at 700 instead of 10,000 shots; not scored). The probe works on the
  chip: quiet readings of 3–13% on all 11 sentinels, in line with IBM's calibration. No crosstalk was flagged; at
  this size the run can only rule out effects above about 0.4% per round (the main run: 0.1%).
* **A lead nobody predicted.** In the helpers' own mid-circuit readings, a helper that **changes state partway
  through** comes with more flips on the neighbouring sentinel: 12–16% against 6.6% (pooled over all 20 pairs; up to
  29% on the strongest). A helper that stays in |1> for the whole circuit has no effect (6.5%), because the sentinel's
  echo cancels it. The helpers' readings also showed about 2.5 times the event rate their calibration predicts.
* **A direct test of the simplest explanation** (follow-up Z: helpers put in |1> on purpose, with predictions made
  first). The echo control passed on 20 of 20 pairs, and the replication failed. The static coupling between
  neighbours is small (median 4 kHz, below 11.5 kHz on every pair), far too weak to explain the preview's effect. So
  the effect, if the main run confirms it, is tied to the **mid-circuit measurements themselves**. It matters for
  error correction: an ancilla measured without reset that changes state can leave a phase error on its neighbour,
  and the ancilla's own readings show when. Qubit 53 behaved oddly and is noted.

These are leads, not results. The scored main run (about 2 minutes of chip time) tests them (L1–L3) and scores C1–C8
when IBM's rolling window frees ([NEXT_RUNS.md](NEXT_RUNS.md)).

## What does what

| Piece | Role in Part 1 | From |
|---|---|---|
| Chilzer State Engine, H5 + CQB-004 (Part 1); H5 + CQB-020 + CQC-0734 (Part 1b) | Exact, ordered labels: 4 for the 2 x 2 design, 8 for the timing design (a polarity-coded 3-bit shaper found by search). **Bookkeeping: it runs no gates and times nothing.** | CQBlocks (DOI 10.5281/zenodo.24908937), `data/CQB-004_sheet.json`, `data/P1B_engine.json` |
| Plane-17 sentinel probe | The measuring instrument | Rotational Relationship Lab part 3, Phase 7 (DOI 10.5281/zenodo.24847073) |
| The 2 x 2 context design | Names the *cause* of each crosstalk feature (Z-check gates, X-check gates, or only both together) | This work (first proposed by Patch, see CONTRIBUTIONS.md) |
| Surface code, decoder | Standard tools: Stim rotated surface code, PyMatching | Gidney 2021; Higgott and Gidney |
| Syndrome-statistics calibration (S) | The comparison method | Spitz et al. 2018; Google Quantum AI 2021; Remm et al. 2026 |

## Run it

```
pip install numpy scipy matplotlib qiskit stim pymatching pytest
python -m pytest                          # 27 tests
python experiments/p1_part1.py            # the scored run (about 4 minutes), writes results/p1_part1/results.json
python experiments/p1_part1_charts.py     # charts/
python experiments/p1b.py                 # Part 1b scored run (about 4 minutes), writes results/p1b/results.json
python experiments/p1b_charts.py
python experiments/p1b_engine.py --cqblocks PATH --scan   # the engine search (needs a CQBlocks checkout)
```

## Files

* `csea/contexts.py` - the four contexts, read from the CQB-004 data sheet and checked
* `csea/plane17.py` - the plane-17 probe and the exact local-witness check
* `csea/code.py` - the surface code and the simulated devices (the crosstalk model)
* `csea/probe.py` - sentinel settings, simulated readings, estimates, flags, cause attribution
* `csea/decoders.py` - decoders B0, B1, P, S, O and the paired evaluation
* `csea/chip.py`, `experiments/p2a_chip.py` - Part 2a: the 21-qubit chip probe (circuits, rehearsal on a simulated copy of the chip, analysis; IBM steps run only with `--submit`)
* `experiments/p2a_explore.py`, `p2a_explore_power.py` - the exploratory analyses X1-X5 and their positive controls; `p2a_leads.py` - leads L1-L3; `p2a_preview_x2*.py` - the follow-up of X2 on the preview
* `experiments/p2a_zz.py`, `p2a_zz_score.py` - follow-up Z (static coupling); `p2a_charts.py`; `results/p2a/` - every job's record, result and every shot (`raw_*.npz`)
* `csea/timing.py` - Part 1b: the 8 contexts, their engine labels, the timing-resolved probe and decoder model
* `experiments/p1_part1.py` - the scored run; `results/p1_part1/` - its output; `charts/` - figures
* `experiments/p1b.py`, `p1b_engine.py`, `p1b_diag_d3.py` - Part 1b scored run, engine search, post-hoc diagnostic; `results/p1b/`

## Related work

* C. Gidney, "Stim: a fast stabilizer circuit simulator", Quantum 5, 497 (2021).
* O. Higgott and C. Gidney, "Sparse Blossom: correcting a million errors per core second with minimum-weight
  matching" (PyMatching 2), arXiv:2303.15933.
* S. T. Spitz, B. Tarasinski, C. W. J. Beenakker, T. E. O'Brien, "Adaptive weight estimator for quantum error
  correction in a time-dependent environment", Adv. Quantum Technol. 1, 1800012 (2018).
* Google Quantum AI, "Exponential suppression of bit or phase errors with cyclic error correction", Nature 595, 383
  (2021).
* A. Remm et al., "Experimentally informed decoding of stabilizer codes based on syndrome correlations", Physical
  Review Research (2026), doi:10.1103/z1ng-wg3k, arXiv:2502.17722.
* R. Harper et al., "Characterising the failure mechanisms of error-corrected quantum logic gates", arXiv:2504.07258
  (Nature Communications, 2026): crosstalk on IBM Heron.
* Kang, Harper, Usman, Sevior, "Time-adaptive single-shot crosstalk detector on superconducting quantum computer",
  arXiv:2502.14225 (spectator qubits as crosstalk detectors).

## Credit, license, trademarks

Author: **Thomas Michael Chilzer Jr.** AI contributors: **Patch** (ChatGPT, OpenAI), who proposed the problem and the
first design, and **Claude** (Anthropic), who designed and ran the simulation and wrote the code and documents under
the author's direction. Details in [CONTRIBUTIONS.md](CONTRIBUTIONS.md).

Code: PolyForm Noncommercial 1.0.0 ([LICENSE.md](LICENSE.md)). Documents, results, data and charts: CC BY-NC 4.0
([LICENSE-DOCS.md](LICENSE-DOCS.md)). Both carry the Stewardship & Peace Clause ([STEWARDSHIP.md](STEWARDSHIP.md)).
Commercial use: a private agreement with the author. Chilzer State Engine™ and the other names in
[TRADEMARKS.md](TRADEMARKS.md) are trademarks of Thomas Michael Chilzer Jr.

Find it everywhere: [Zenodo (DOI)](https://doi.org/10.5281/zenodo.25067203) ·
[GitHub](https://github.com/tchilzer2/cse-applied) ·
[Hugging Face data](https://huggingface.co/datasets/LightSoldier7/cse-applied) ·
[quantum.chilzer.com/applied](https://quantum.chilzer.com/applied)

Contact: [github.com/tchilzer2](https://github.com/tchilzer2) · tchilzer2@gmail.com · Discord: lightsoldier1779 ·
community server [discord.gg/TWa6tRzSux](https://discord.gg/TWa6tRzSux)
