# Simulator parameter calibration (simcal)

The entry page of simcal: fitting the parameters of a detector simulator (for example a light yield, a Birks
constant, a gain or a photon-detection efficiency) to calibration data with a joint likelihood, so that the
simulation describes the data, with intervals, validation and an evidence grade for each result. This page routes;
the scripts, the engine and the detector types are documented where they live (below), and this page does not repeat
them.

## What simcal is, and what it is not

| Request | Owner | Where |
|---|---|---|
| Fit simulator parameters to data; intervals, closure, validation, propagation as shared nuisances | hep-statistics (this page) | the scripts below |
| Calibration and alignment constants applied to the data (gains, scales, alignment), tag-and-probe | hep-detector | [calibration and alignment](../../hep-detector/references/calibration-and-alignment.md) |
| Which parameters a detector type exposes, and its node bindings | hep-detector | [simcal detector types](../../hep-detector/references/simulation-calibration/index.md) |
| Calibration of ML model outputs (scores read as probabilities) | hep-ml | [uncertainty and calibration](../../hep-ml/references/uncertainty-and-calibration.md) |
| Running the simulation jobs, batch campaigns | hep-computing | — |

A simcal result is an inference: it declares its paradigm, its approximations and its failed gates like any other
result here. A fit to published points with a covariance is not simcal: use `covariance_fit.py` (Step 0 of
`SKILL.md`).

## Where things are

- Scripts: the simcal bullet of [Skill scripts](skill-scripts.md) (`sc/simcal_*.py`, with their NumPy
  markers); each prints its subcommands with `--help`.
- Engine: `<plugin root>/core/simcal/` (thin CLIs over it); the toy detector of the tests and examples:
  `<plugin root>/core/simcal/data/toy_detector.json`.
- Engine interface: `<plugin root>/core/simulator_inference/engine.py` (hep-statistics R3a; its own package since
  R3b, `core/simcal/engine.py` is an alias): the components `design`,
  `emulator`, `likelihood`, `fit`, `closure` and `pooling` through one module (`likelihood`, `fit` and `closure` are
  implemented in `core/simulator_inference/`, their `core/simcal` paths are deprecated aliases; `design`, `emulator`
  and `pooling` stay in `core/simcal/`), the response models of
  `propagation_fit.py` with their error component in the covariance (P10), and the operation `check --input table.json`,
  which fits a total-degree response model to a design table and checks it on held-out points (tool contract
  `simcal_engine.json`; needs NumPy).
- Closure for any client (R3b): the engine's `closure_study` runs G8 with a client's pseudo-data and fit;
  `propagation_fit.py` `engine_closure` is its first non-simcal client.
- Folder guide: the simcal paragraph of the [README](../README.md) (phases, gates and sections per script).
- Geant4 evaluator: `<plugin root>/adapters/geant4/assets/g4sim_simcal_eval.py`.
- Design record: `docs/dev/simulator-calibration/` (development record; source repository only).

## Order of work

Each step names the scripts that own it. A gate prints one JSON object with its status (`passed`; `failed`, exit 1;
`incomplete`, exit 3; for some gates `not-applicable`, and G8 can record `gap`); each script's `--help` gives its exit codes.

| Step | Scripts and subcommands |
|---|---|
| 1. Contract and data: releases, lineage, the contract checker | `simcal_data.py` (`init`, `ingest`, `draft`, ...), `simcal_contract.py preflight`, `check`, `identity` |
| 2. Stage graph and candidate methods: can each parameter be constrained (P4)? | `simcal_chain.py check`, `p4`, `candidates`; `simcal_deps.py roles` |
| 3. Design: design points, P2, P5, applicability; P0; weights; the surrogate (P6) | `simcal_design.py points`, `p2`, `p5`, `applicability`; `simcal_kernel_check.py p0`; `simcal_reweight.py weights`; `simcal_emulator.py init`, `ask`, `tell`, `train`, `p6` |
| 4. Likelihood and fit; identifiability (P3, G5); shift mode (P8, G9) | `simcal_likelihood.py layout`, `vmodel`; `simcal_identify.py p3`, `g5`; `simcal_fit.py fit`, `g6`, `g2`, `g7`; `simcal_shift.py p8`, `g9` |
| 5. Intervals, closure (G8), validation | `simcal_interval.py profile`, `total`; `simcal_closure.py nc`, `decide`; `simcal_validate.py` |
| 6. Use and propagation: evidence grade, export, versions, contributions | `simcal_use.py judge`, `lookup`, `export`; `simcal_propagate.py export`, `version`, `g4sim`; `simcal_deps.py version`, `finalize`; `simcal_contrib.py decompose` |

A first look on the toy detector, with no data:

```text
python3 <plugin root>/skills/hep-statistics/scripts/simcal_chain.py check --contract <plugin root>/core/simcal/data/toy_detector.json
python3 <plugin root>/skills/hep-statistics/scripts/simcal_chain.py p4 --contract <plugin root>/core/simcal/data/toy_detector.json
```
