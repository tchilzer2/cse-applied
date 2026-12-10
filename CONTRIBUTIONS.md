# Contributions and credit

Everyone who helps this work is credited by name. This file is where that credit lives.

## Phase 1, Part 1

| Who | What |
|---|---|
| **Thomas Michael Chilzer Jr.** (author) | The Chilzer State Engine, its planes, Parts, CQClocks and CQBlocks, the Hit rule and Theorem 2, the plane-17 probe and its local-witness law (Phases 1-7); the idea of this series (take the engine out of its own setting and aim it at real problems); the direction of Phase 1; every decision on what to test, publish and license; review of all results and documents |
| **Patch** (Thomas's name for ChatGPT, OpenAI), AI contributor | Proposed the target problem (crosstalk and correlated errors seen by surface-code decoders) and the first design, in a conversation with Thomas on 2026-12-10: the H5 + CQB-004 configuration and its four-context map, the plane-17 sentinel beside a stabilizer layer, the two-sentinel covariance, and feeding context-dependent error models to a matching decoder |
| **Claude** (Anthropic, Claude Opus 5.5), AI contributor | Review of Patch's design (checked CQB-004 against its data sheet; noted that the CSE's role here is labelling, and that the probe is the working part); the simulation design and the pre-registered predictions; all code (`csea/`, experiments, tests); the syndrome-calibration comparison; the analysis and the documents, directed and reviewed by the author |

## Phase 1, Part 1b

| Who | What |
|---|---|
| **Thomas Michael Chilzer Jr.** (author) | The engine, its shaping law and the CQBlocks and CQClocks searched; the choice to do Part 1b in simulation before using IBM time; every decision on what to test, publish and license; review |
| **Claude** (Anthropic, Claude Opus 5.5), AI contributor | The timing-resolved design (round stopped after each CX layer), the engine search that found the polarity-coded 3-bit shapers, the pre-registered predictions, the code, the post-hoc distance-3 diagnostic and the documents, directed and reviewed by the author |

## Phase 1, Part 2a (preview run and follow-up Z done; main run pending)

| Who | What |
|---|---|
| **Thomas Michael Chilzer Jr.** (author) | The decision to take the work to IBM hardware, the processor-time budget, the request for a full audit before any run, and the go / no-go on the run; the decision to spend the window's last chip time on a calculated test, and the request to look in the results for anything not predicted |
| **Claude** (Anthropic, Claude Opus 5.5), AI contributor | The 2 x 2 x 2 chip design (left gate, right gate, mid-circuit measurement), the circuits, the chain choice from live calibration, the rehearsal on a simulated copy of the chip, the cost check from the author's past jobs, the pre-registered predictions, and the audit that found and corrected the Part 1b engine-search wording; the exploratory analyses X1-X5 with their null and positive-control checks, the finding that IBM's allowance is a rolling window, the preview-run design, the follow-up of the helper-state lead, follow-up Z (design, simulated check, predictions, analysis) and the plan for the next runs |

The prior work this builds on is cited in the README: Stim (Gidney), PyMatching (Higgott and Gidney),
syndrome-correlation calibration (Spitz et al.; Google Quantum AI; Remm et al.), and spectator-qubit crosstalk
detection (Kang et al.). Their methods are theirs.

## Outside contributors

None yet. You can be the first.

**How credit works**

* **Reports, reproductions and results that disagree with ours**: credited here and in the release notes of the next
  version, by your name or handle, with a link to your report.
* **Corrections and bug reports**: credited the same way.
* **Your own original ideas, methods or proofs** stay yours. They are credited to you here and linked from our work, and
  you publish them under your own name (and your own DOI, if you want one). Our records never present your original
  work as ours.
* **Prefer not to be named?** Say so and you will be listed as "anonymous contributor", or not at all.

**Code.** The project does not accept code contributions. If you have an improvement in mind, describe it in an
issue; if it is adopted, it will be implemented in the project and you will be credited by name for the idea.
Contributions of any kind create no claim to payment; the author may, at his sole discretion, offer compensation for a
contribution, but does not promise it.

Contact: https://github.com/tchilzer2 · tchilzer2@gmail.com · Discord: lightsoldier1779 (community server:
https://discord.gg/TWa6tRzSux)

| Who | What | Where | Version |
|---|---|---|---|
| | | | |
