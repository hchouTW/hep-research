# Simulator parameter calibration (simcal): detector-type specializations

The specialization interface of simcal (simulator parameter calibration), the workflow of Part B
(`docs/dev/simulator-calibration/simulator-calibration-v7.37.4-clean-en.md`, §11.1, §12, §13; development record; source repository only), for eight detector
types. simcal differs from detector calibration and alignment (hep-detector) and from the calibration of ML model
outputs (hep-ml). Each page gives the eight items a detector type must provide (§11.1) and a node-binding example (§11.4) that
the existing generic layer accepts unchanged. The engine, gates and scripts are hep-statistics'
([simcal scripts](../../../hep-statistics/references/core-stats-guide.md#skill-scripts), `simcal_*.py`); this
folder only describes detector types. Experiment-specific content (control samples, conditions, thresholds, model
identities) belongs to an experiment instance (§11.2), never here.

## Contents

| Type | Page | Example (`assets/simulation-calibration/`) |
|---|---|---|
| Electromagnetic calorimeter | [ECAL](ecal.md) | `ecal.binding.example.json` |
| Hadronic calorimeter | [HCAL](hcal.md) | `hcal.binding.example.json` |
| Ring-imaging Cherenkov | [RICH](rich.md) | `rich.binding.example.json` |
| Detection of internally reflected Cherenkov light | [DIRC](dirc.md) | `dirc.binding.example.json` |
| Transition-radiation detector | [TRD](trd.md) | `trd.binding.example.json` |
| Silicon or gas tracker | [Tracker](tracker.md) | `tracker.binding.example.json` |
| Time of flight | [TOF](tof.md) | `tof.binding.example.json` |
| Muon detector | [μ detector](muon-detector.md) | `muon.binding.example.json` |

## Rules that hold on every page

- Source of each mapping: Part B §3.1 (derivation basis), §3.2 (mechanisms), §3.5 (degeneracy modes), §11.4 (g4sim
  binding) and the type's §12 row. A physics statement without such a source is marked *Inferred*.
- Item 7 is advisory (approval A21, §19-1): the table lists f, C, ℓ with a verified citation per value, or "no
  literature value". A contract still declares f, C, ℓ (§5.4), and `hep-statistics/scripts/simcal_contract.py check` never reads the table.
  Correlation lengths come from physics and are never chosen to make G6 pass (§5.4).
- Item 8 is advisory (A21, §19-4): alternative hypotheses are simulation settings, never parameter shifts (§9.4), each
  with the observable expected to see it. A contract still declares at least one when validation is not `none`
  (§5.2 clause 10 item 2, D32); nothing here is applied automatically.
- Degeneracy modes are diagnostic hints (§3.5); identifiability is decided only by P3 and G5.

## Node-binding examples

Each example holds a contract fragment (`contract_fragment`: simulator, source, stage graph, parameters with their
g4sim field bindings, references, models, `validation_alternatives`) and a plan with the node binding of §11.4
Table 1. The experiment instance completes the contract: observables, event samples, data releases, the five model
identity items of §5.1 and the V_model kernel. Bounds in the examples are placeholders, not detector facts.

A known-photon-count injection between full optical tracking and the PDE (Table 1 row 1 to 4a, e.g. DIRC/RICH `tir` →
`pde`) needs the sensor surfaces at efficiency 1 (§11.4, full optical tracking path). `simcal_chain.py` cannot read the
detector spec, so the plan states it: `node_binding.pde_split: true`, the contract's `pde_split.sensor_surfaces`, and
`node_binding.sensor_efficiency: {surface: [values]}`, all 1. This statement is not checked against the spec there.
`simcal_contract.py check --model-documents` reads the production spec for that edge (`pde_split.optical_efficiency_not_one`),
but only when a declared PDE parameter acts on the target node and the model entry gives neither an efficiency map nor a
`mapping` with a fixed split. An entry with `mapping`, a `varies-with-theta` split, or a PDE parameter that does not list
the target node is judged at plan level only: there the stated efficiency is not checked against the spec by any tool.

`tests/core/test_simcal_specialization.py` completes each fragment with the synthetic fixture of
`tests/core/simcal_fixtures.py` and runs `hep-statistics/scripts/simcal_contract.py check`, `hep-statistics/scripts/simcal_chain.py p4` and
`hep-statistics/scripts/simcal_chain.py candidates` unchanged (the §12 acceptance criterion: a new type must not need a change of the
generic layer). The candidate methods each page lists are the ones that test asserts.

## Item 7: literature search record

Searched 2026-11-13 through the hep-citations route (INSPIRE-HEP literature API, arXiv API), read level
`metadata-only` except where an abstract was opened. Queries: title "model discrepancy" (2 hits; abstract of the
second opened: a generic hybrid-model method, no detector values); `"model discrepancy"` in arXiv abstracts with
`physics.ins-det` (1 hit) and `hep-ex` (4 hits; titles on neutrino cross sections, cosmic rays and an open-data
search, none a detector-simulation kernel); "Gaussian process" with each of electromagnetic calorimeter, hadronic
calorimeter, RICH, DIRC, transition radiation, silicon tracker, time-of-flight, muon chamber and "simulation" in
INSPIRE abstracts (1 hit in total, on electron reconstruction by its title; not opened); Kennedy–O'Hagan, "Bayesian calibration"
with detector, and correlation length with data–simulation and calorimeter (no relevant hit). No published value of
a model-discrepancy kernel amplitude, cross-group correlation or correlation length was found for any of the eight
types, so every item-7 table reads "no literature value". A later search that finds one adds the value with its
identifier, the passage and the read level.

## g4sim binding limits met by the examples

These are limits of g4sim or of its binding (§11.4), not of the generic layer: each example states which §12
parameters it could not bind and why.

- Hashed tables (`charge_sharing`, `drift_table`) carry no stage parameter value, so Lorentz angle, diffusion,
  charge sharing, cluster size and the r–t relation have no Table 2 row (Tracker, TRD, μ detector).
- No gas-avalanche stage kind: gas gain is bound to the `sensor` stage gain (*Inferred* mapping; TRD, μ detector).
- No field for TTS or the effective light speed (TOF, DIRC); the scintillation emission time has detector-spec fields
  (scintillation component `rise_ns`, `decay_ns`) but no Table 2 row (TOF); no SiPM saturation stage (HCAL); no
  single-photoelectron injection before response stage 3 (ECAL).
- A mid-chain injection into node 5 is declarable only on a g4sim hand-off: sensor (4b) → electronics (5e, stages
  3→4) or electronics (5e) → readout (5r, stages 4→5); `simcal_chain.py` refuses every other edge into 5e or 5r
  (`binding.injection_without_handoff`), and an injection whose `from` or `to` node has no Table 1 row in the plan's
  node binding (`binding.injection_node_unbound`; A66).
- No run-card field for cross-section scaling or hadronic-model internal parameters: the hadronic model is a discrete
  model M (HCAL).
- simreco (`adapters/geant4/assets/simreco/`) forms each TOF layer time as the true crossing time plus one Gaussian
  draw of width `sigma_t_ps`; it reads no amplitude and applies no T0 or slewing step, so T0 and slewing columns come
  from the user's reconstruction (TOF).
- Misalignment through `alignment-overlay/1` has no recorded run yet (D83 (7)); the RICH mirror is bound as a
  detector-spec parameter instead.
- The run-card physics fields `/physics/pai`, `/physics/xtr`, `/physics/optical` and `/physics/decay` are discrete
  model choices: the g4sim binding refuses a θ bound there (phase 4, after this page's first version found them in
  the continuous "geometry" row). The examples enter the PAI choice as a discrete model and bind no θ there.
