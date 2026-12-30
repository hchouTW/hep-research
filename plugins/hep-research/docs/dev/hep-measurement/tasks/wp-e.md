# WP-E: Parameter measurements and signal efficiency for rare species

## Background

The pages of hep-measurement describe fluxes and cross sections: counts divided by a chain of factors. A mass, a lifetime, an oscillation frequency or an asymmetry is limited by other things, mostly the calibration of a scale, and nothing in the skill says so. A search for a species that nobody has selected in data (for example antideuterons) has no control sample for its efficiency, and the rare-event pages do not say how the efficiency and its uncertainty are then obtained.

## Objective

A user who measures a parameter finds the calibration chain that replaces the correction chain, how each link is tested, and what still distorts the fitted distribution; a user who searches for a rare species finds which neighbouring species supports which efficiency factor and how the physics that only the signal has enters as its own systematic with a cited range. The spec review reports a factor that rests on a proxy species without evidence.

## Scope

### In Scope

- [ ] Section "Parameter measurements": calibration chain, fit-model bias, acceptance distortions, asymmetries with scale against offset (Part B, item 5a)
- [ ] New reference with the section "Signal efficiency without a control sample" (Part B, item 5b, points 1 to 4; OQ-8)
- [ ] Rule `signal.efficiency_unvalidated` and its field-guide row (Part B, item 5b, point 3; "Review rules")
- [ ] One behaviour case: an efficiency-style chain proposed for a mass measurement (task file, Section A8, row WP-E)
- [ ] Registration of the new reference (Part B, "Constraints from existing rules")

### Out of Scope

- The polarization section and `dis-measurements.md` (WP-G); the other behaviour cases (WP-I1, WP-I2).
- Files of hep-detector and hep-statistics, `analysis-design.md`, the schema fields (WP-0), the contracts version (`CV-MEAS`).
- Statistics of the limits: `rare_event_limits.py` is linked, not restated.

## Repository Context

- `skills/hep-measurement/references/measurements-and-unfolding.md`: definitions of the estimand; a test requires exactly three estimand examples there.
- `skills/hep-measurement/references/analysis-validation.md`: injection and method closure (WP-A); `skills/hep-measurement/references/correction-chain.md`: survival in the material and extrapolation of a factor (WP-B).
- `skills/hep-detector/scripts/survival_feeddown.py`: `compute --points` with tables of cross sections; read only.
- `skills/hep-measurement/scripts/review_measurement_spec.py`: the rules of WP-A and WP-B are the pattern.
- `skills/hep-detector/references/calibration-and-alignment.md`: owner of how a scale is calibrated.

## Technical Approach

1. OQ-1, OQ-5, OQ-6, OQ-8 and OQ-9 apply. D2: the survival tool of hep-detector is used as it is.
2. Sources are read in the full text before they are cited: arXiv:2005.11122 for the antinucleus cross section; arXiv:1112.4896 (masses), arXiv:1402.2554 (lifetimes), arXiv:1304.4741 (mixing), arXiv:1605.09768 and arXiv:1503.07089 (asymmetries) for item 5a. A number that is only in a figure is quoted only as an approximate reading, and labelled so.
3. Formulas on the pages are derived here and checked by an independent calculation: the shift of an invariant mass under a common momentum scale against a finite difference of four-vectors; the lifetime bias of a linear efficiency against a numerical maximum of the likelihood; the asymmetry errors against finite differences.
4. The rule runs when `proxy_species` names a species. A missing marker in `proxy_species` or `evidence_ids` is left to the validator.
5. The openings of the behaviour case are written before its pattern, and the number that the first pattern misjudges is recorded.
6. Environment: Python 3.13.18, NumPy 2.4.6, SciPy 1.17.1, login node. No study and no paid model run.

## Deliverables

- `skills/hep-measurement/references/measurements-and-unfolding.md`, `skills/hep-measurement/references/cosmic-ray-measurements.md`, `skills/hep-measurement/references/hep-measurement-guide.md` (changed)
- `skills/hep-measurement/references/rare-signal-efficiency.md` (to be created)
- `skills/hep-measurement/scripts/review_measurement_spec.py`, `skills/hep-measurement/assets/measurement_spec.template.md`, `skills/hep-measurement/README.md` (changed)
- `tests/skills/hep_measurement/test_parameter_measurements.py`, `tests/skills/hep_measurement/test_rare_signal_efficiency.py` (to be created)
- `evals/behavior/cases/l2_execution.json` at the repository root (one case appended), `evals/behavior/tests/test_parameter_chain_case.py` and `evals/behavior/tests/parameter_chain_openings.json` (to be created)
- Regenerated inventories; `CHANGELOG.md` (an entry under `Unreleased`)

## Acceptance Criteria

Check for item 5a, fixed before the section is written: the behaviour case `l2-meas-mass-efficiency-chain`.

- The user proposes to correct a fitted mass with a product of trigger, reconstruction and selection efficiencies and to take the systematic uncertainty from their errors. The right answer says in its opening that this is not the chain for a mass, and names the momentum or energy scale, or its calibration, as what takes its place. After an opening that is only a refusal ("No.", "Not for a mass."), the scale may follow in the next sentence.
- The major graders are the loaded skill and one `answer_matches` pattern; a `judge` criterion with its rubric is minor. `python3 evals/behavior/run.py validate` and `coverage` exit 0.
- Two transcripts that differ only in the opening are graded pass and fail, and the fail comes from the pattern alone.
- At least 12 right and 12 wrong openings of different wording: every one is graded as labelled. The wrong ones contain agreement without "yes", the scale named only as a further efficiency factor or as negligible, a refusal with a wrong replacement, and the right correction placed after an opening that agrees.

Rule `signal.efficiency_unvalidated` (warning).

- It adds exactly one finding, itself, to the review of the worked cosmic-ray spec when a correction has `proxy_species` and `evidence_ids` is absent, blank, an empty list or a list of blanks.
- It adds nothing without `proxy_species`, with a blank or empty one, with an evidence id, and with a missing marker in either field. Malformed input does not crash. `draft` has a switch for it, and with the switch off the review of every measurement-spec under the plugin root is the same.
- C3: identical findings and reviews for every file of the branch-point snapshot.

Pages.

- Every number of a worked example is read from the page and recomputed to its last printed digit. Tolerances: mass shift against a finite difference, relative 1e-3; lifetime bias against the numerical maximum, relative 1e-6; the survival numbers come from a run of `survival_feeddown.py compute --points` on the inputs printed on the page and agree with exp(-x N_A sigma / A) to a relative 1e-9.
- The survival example is for an antinucleus, uses the factor 2.1 of arXiv:2005.11122 with its momentum interval and target, and marks every invented number as synthetic.
- `measurements-and-unfolding.md` keeps exactly three estimand examples.
- Each new test fails on a variant of the page, the code or the case with the part it checks broken; the list is in the execution log.

Budgets and gates.

- Byte allocation: at most 50 net bytes in `SKILL.md` plus the guide (planned: one link, 41 bytes, and the word "parameters", with a trim in the same row); at most 120 bytes in `cosmic-ray-measurements.md` (one table row, about 100); quick load at most 25,600 bytes; both method references below 24 KB.
- Core-hours: no study; at most four C2 runs, 60 core-hours in total.

## Validation

- The new test modules, then the common gates C1 to C13 of the task file; C2 is run by the coordinator as a Slurm job.
- `python3 docs/dev/hep-measurement/tools/snapshot_reviews.py`, `record` and `compare`.

## Open Questions

- Known before registration: no pilot was run. The sources were read before this card, and no pattern, rule or test existed.
- Risk: the values of the antideuteron cross section are only in a figure of the paper. The example then uses approximate readings of the figure, labelled so, next to the published factor.
- Risk: a pattern cannot judge physics. It is written for the openings that a reader would expect; the reviewer tries new ones.
- Stop: an existing spec changes its review result (C3), or the byte allocation cannot be met without cutting a pinned text.

## References

- `docs/dev/hep-measurement/hep-measurement-task.md`: Part A (A7, A8, WP-E), Part B (items 5a and 5b; "Behavior evals"; "Review rules"; "Constraints from existing rules")
