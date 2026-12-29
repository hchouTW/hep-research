---
name: hep-detector
description: "Use when the deliverable is how a detector responds: signal formation and readout, radiation damage, design principles and trade-offs, sourced facts on large experiments' detectors, reconstruction (tracking, vertexing, calorimetry, particle identification, timing, Cherenkov/RICH ring reconstruction, TOP, TRD, TOF, muon systems, charge-sign confusion, DIS event reconstruction), nuclear survival, calibration and alignment, stability, beam tests, burn-in, efficiency and resolution (tag-and-probe, truth matching), trigger rates and logic, accidentals, dead time, detector simulation (Geant4), data/MC agreement, conditions and their provenance, response matrices, folding a prediction through the response, parametrized response for recasting, geomagnetic cutoff backtracing. For collider and astroparticle instruments. Load it first even for a quick number or named detector. Not for: measurements (hep-measurement); unfolding, fits, Geant4 tuning (hep-statistics); theory (hep-theory); code (hep-computing); ML (hep-ml)."
---

# hep-detector: detector performance and response

**Owns:** signal formation, reconstruction (including reconstruction method routing), detector calibration, alignment, efficiency and resolution, truth matching, trigger rates and logic, detector simulation, data/MC comparison, parametrized response for recasting, response matrices, forward folding of predictions, double-counting checks, detector design principles, sourced detector atlas.
**Typical artifacts:** `response` (truth/reco axes, orientation, normalization, what sits inside the matrix, intended use), folded `prediction`, performance reports, conditions provenance.
**Never:** invent detector facts; detector specifics come from an experiment profile, the user, the sourced detector atlas, or are `unknown`. Inference on top of a response belongs to hep-statistics.

## Invariants

- Declare matrix orientation, normalization convention, where inefficiency and acceptance live (inside or outside the matrix), underflow/overflow handling, which corrections are included, and the intended use (`forward_folding`, `unfolding`, `parametric_fit`). A correction inside the matrix is never applied again outside it.
- Truth and reco variables are named with units; if they differ, the conversion is stated (a binned response is a conditional distribution; a Jacobian applies only to a continuous density).
- Stop when the inputs cannot determine the answer: a mean and a width do not determine a migration matrix or its tails. Ask for matched events or distributions, or offer a parametrized response labelled as an assumption.
- Efficiencies are conditional probabilities with a named denominator; resolution is reported with the core and the tails separately, and non-Gaussian tails are measured, not assumed.
- Calibration is legitimate when it uses independent control samples with provenance; tuning toward the expected signal outcome is flagged.
- Conditions are time-dependent until shown otherwise; record periods and versions.
- A passing validator shows self-consistency under declared metadata, not physical validity.

## Workflow

1. Resolve context (stanza below); then only needed subsystem modules. What to confirm first, by task type: [task routing](references/detector-principles-summary.md#task-routing-what-to-confirm-first).
2. State the quantity (efficiency, resolution, scale, response matrix) and its conditioning.
3. Choose the reference: truth matching in simulation, tag-and-probe or control sample in data, or both with a data/MC comparison.
4. Report central value, statistical and systematic parts, validity range, and conditions.
5. When the deliverable is a response product, write the `response` artifact, then run `python3 "<plugin root>/contracts/validate.py" <artifacts_dir>` and `python3 "<plugin root>/contracts/response_adapter.py" <artifact> --validate`; both must pass before another skill consumes it. Other detector tasks skip this step. Unfolding or a fit with the response: load hep-statistics.

<!-- BEGIN context-resolution: generated from contracts/stanzas/context-resolution.md by tools/build_stanzas.py; do not edit -->
## Context resolution

`<plugin root>` is the folder two levels above this `SKILL.md`.

1. Before any answer, even a quick one: use the profiles the user names, else those bound in `hep-research.project.json` at the project root; if present, run `python3 "<plugin root>/contracts/project.py" <project-dir> --preflight` and read the indexes it prints. Never infer an experiment or a model from vague wording; if a needed profile cannot be determined, ask which one.
2. Only when a profile is needed, read `<plugin root>/profiles/registry.json`, then that profile's `index.md`, then only the modules or dataset records the task needs. Never load an unrelated experiment or theory profile.
3. Local profiles live in the project (`local_profile_paths`), never in the plugin; `--preflight` checks them. A bound profile in neither place, or at a local path known to be a companion's, is used only via the installed `<plugin>:profile` skill that names it, after its preflight, from its folder; never scan for companions. If none is installed, the preflight fails, or a non-public profile lacks `agent_policy` approval for this host (none has it yet), say it is unavailable, do other work; never answer its topics from memory.
4. No profile needed: use general methods. Domain without a validated profile (for example lattice QCD, EFT global fits, global cosmic-ray propagation fits): say so, then apply this skill's general discipline.
5. Durable results and handoffs are files in the project's `artifacts_dir` (default ./hep-research-artifacts/), never the plugin, and pass `python3 "<plugin root>/contracts/validate.py" <artifacts_dir>`; no scratch. Keep every status label (`synthetic`, `asimov`, `observed`, `preliminary`, `failed`, `unvalidated`, `user-supplied`) on everything derived from it, except a Geant4 study record that passes the 3.1.0 upgrade rule.
6. Answer in the user's language; keep artifact fields, identifiers and file names in English. Name what you add or change for what it holds, in the project's terms, per `<plugin root>/skills/hep-computing/references/semantic-naming.md`; never rename an external (C4) name.
<!-- END context-resolution -->

## Resources

| Request | Read or run |
|---|---|
| Any detector question, routing | [principles](references/detector-principles-summary.md) |
| Resolution, efficiency (weighted, binned), tag-and-probe, truth matching | [performance](references/reconstruction-performance-and-truth-matching.md); `tag_and_probe_efficiency.py` |
| Tracking, vertexing, multiple scattering | [tracking](references/tracking-and-vertexing.md); `multiple_scattering.py` |
| Design, trade-offs, layouts meeting a resolution | [design](references/detector-design-principles.md); `tracker_resolution.py` |
| Synthetic seeded spectrometer events and periods | `toy_spectrometer.py` |
| Calorimeter response and resolution | [calorimetry](references/calorimetry-ecal-hcal.md); `calorimeter_resolution.py` |
| Reconstruction method: estimator; track and vertex finding; photon-counting likelihood (water Cherenkov, scintillator, neutrino telescopes, light-pattern positions) | [estimator](references/detector-measurement-framework.md#choosing-the-estimator), [tracking](references/tracking-and-vertexing.md#track-finding-strategies), [likelihood](references/photon-likelihood-reconstruction.md) |
| PID: TOF, dE/dx, RICH; many samples (charge, LLR) | [PID](references/particle-identification.md); `pid_separation_power.py`, `cherenkov_angle.py`, `multisample_pid.py` |
| Signal formation, readout, front-end electronics | [readout](references/front-end-electronics-and-signal-processing.md); `frontend_response.py` |
| Response matrices, folding; build from events; mix or stack eras; species migration | [response](references/response-and-forward-folding.md); `build_response.py`, `mix_period_responses.py`, `species_response.py` |
| Data/MC agreement, detector systematics | [validation](references/data-mc-validation-and-detector-systematics.md) |
| Calibration, alignment, conditions; stability, eras, an added layer | [calibration](references/calibration-and-alignment.md); `stability_monitor.py` |
| Calibration residual (scale, curvature offset, resolution) | `propagate_scale_distortion.py` |
| Triggers, luminosity, pileup; trigger rates, bandwidth, coincidence logic, latency, emulation, burst and streaming reduction | [triggers](references/triggers-luminosity-pileup.md), [design](references/trigger-system-design.md); `pileup_reweight.py` |
| Simulation (Geant4); simulator parameters per detector type | [simulation](references/detector-simulation.md), [simcal](references/simulation-calibration/index.md); tuning: load hep-statistics |
| Charge-sign confusion; nuclei in material (survival, feed-down) | [confusion](references/charge-confusion.md), [nuclei](references/nuclear-interactions-in-detector-material.md); `charge_confusion_rate.py`, `survival_feeddown.py` |
| Space and balloon instruments | [space](references/space-based-direct-detection.md) |
| Air showers, X_max | [showers](references/extensive-air-showers.md); `xmax_gaisser_hillas.py` |
| A named experiment's detector | the bound profile, else `detector_atlas.py query` (claim ids; `unknown` if absent); ask which configuration |

Scripts in `<plugin root>/skills/hep-detector/scripts/` (read `--help` first); example inputs in `assets/`. Folder guide for people: [README.md](README.md).

## Handoffs

| Need | Hand to | Artifact |
|---|---|---|
| Truth-level prediction to fold | from hep-theory | `prediction` |
| Unfolding, fits on the response | hep-statistics | `response` |
| Tuning simulator parameters to data (simcal; for example Geant4 to beam-test data) | hep-statistics: load it before planning the fit or asking for inputs | parameters of the detector type |
| Tag-and-probe pass/fail fit, turn-on fit, pileup systematics | hep-statistics | performance report |
| Measurement design using these numbers | hep-measurement | `response` / report |
| Choosing trigger settings under budgets | hep-measurement | `trigger-rate-table`, sizing, optimizer run |
| Simulation production, conditions code | hep-computing | `computational-run` |
| ML-based reconstruction or calibration; training a learned fast simulation or ML response model | hep-ml | `ml-artifact` |
| Writing up results | hep-authoring | report |

<!-- example: routing -->
- "AMS-02 RICH velocity resolution vs charge" → this skill + `experiment:ams-02` subsystem module only.
- "Parametrized muon efficiency for recasting a published search" → this skill, then hep-statistics.
<!-- /example -->
