# WP-D: Weighted efficiencies and non-collider weights in the references

## Background

`histograms-efficiencies.md` says how to compute a weighted efficiency, but not when the estimator is biased, what ROOT's TEfficiency assumes for weighted events, or where the tag-and-probe tool is. `weights-normalization.md` is written for collider samples: it has no generation-spectrum reweighting and no cosmic-ray simulation weights. The toy tests of the weighted interval in `efficiency.py` use one weight spread (0.5), one event number (300) and efficiencies from 0.2 to 0.85.

## Objective

A user with weighted events finds in the references when the weighted efficiency is biased and by how much, what TEfficiency does with weights, and how to weight a simulation generated with another spectrum. The coverage of the two weighted operations of `efficiency.py` is measured over a wider range of spreads, efficiencies and event numbers, and is recorded.

## Scope

### In Scope

- [ ] Bias of the weighted estimator in `histograms-efficiencies.md` (Part B, item 4, table and "Basis")
- [ ] TEfficiency approximation caveat with a link to the rules of hep-computing (Part B, item 4)
- [ ] Link to the tag-and-probe script and reference of hep-detector (Part B, item 4)
- [ ] Section "Non-collider weights" in `weights-normalization.md` (Part B, item 4)
- [ ] Coverage and bias study of `weighted` and `weighted-bootstrap` (task file, Section A8, WP-D)

### Out of Scope

- The null-test list (WP-A) and any rewriting of the paragraphs that hep-statistics added.
- `SKILL.md`, the guide, `analysis-design.md`, every file under `skills/hep-detector/`, contracts and versions.
- Any change to `efficiency.py`, and any new recommendation drawn from the study.

## Repository Context

- `skills/hep-statistics/scripts/efficiency.py`: `weighted`, `weighted_bootstrap`, `weighted_summary`; the command line passes `weighted` to the bootstrap when n_eff is below the threshold in `contracts/tool_contracts/efficiency.json` (10).
- `tests/skills/hep_statistics/test_efficiency.py`, class `WeightedToys`: the present single-spread test (tolerance 0.03 at 68.27%).
- `skills/hep-computing/references/root-usage-patterns.md`: owner of the TEfficiency rules.
- `skills/hep-detector/references/triggers-luminosity-pileup.md` and `skills/hep-detector/scripts/tag_and_probe_efficiency.py`: owners of tag-and-probe and prescales.
- `skills/hep-measurement/references/correction-chain.md`: owner of the acceptance from generation records.

## Technical Approach

1. Read arXiv:2110.00294 in full before the bias statement is written. OQ-1 (one fix round) applies; D1 to D3 are not touched.
2. Run the study with main's `efficiency.py`, imported and unchanged. The routing of the command line is reproduced: a toy with n_eff below the contract's threshold gets the bootstrap interval.
3. The task file (Section A4) runs this study as a Slurm job. The coordinator assigned it to the login node, with at most 4 processes and about 20 minutes; the design is sized for that.
4. Write the references: additions only in `histograms-efficiencies.md`; links to the owner of each neighbouring topic.
5. Environment: Python 3.13, NumPy and SciPy of the task environment (versions in the result file).

## Deliverables

- `docs/dev/hep-measurement/studies/wp-d/coverage_study.py` (to be created)
- `docs/dev/hep-measurement/studies/wp-d/coverage_result.json` (to be created)
- `skills/hep-measurement/references/histograms-efficiencies.md`, `skills/hep-measurement/references/weights-normalization.md` (additions)
- `tests/skills/hep_measurement/test_weight_references.py` (to be created)
- Regenerated: `docs/reference-inventory.json`, `docs/reference-inventory.md`
- `CHANGELOG.md` (an entry under `Unreleased`)

## Acceptance Criteria

- Study, common: seed 20261224, independent streams per point; nominal level 0.6827 (the default of the tool); 1000 bootstrap replicates (the least the tool contract accepts without a warning; the default is 2000); fixed number of events per toy.
- Study, part A (weight independent of the outcome): gamma weights with mean 1 and relative spread 0 (unit weights), 0.5, 1 and 2; efficiency 0.01, 0.05, 0.2, 0.5, 0.85 and 0.99; 100, 300 and 1000 events. 72 points, 2500 toys each, both operations.
- Study, part B (weight and efficiency both depend on x): model `paper`, x uniform in [0, 1], w = x^3, p = x (target 0.8); model `spectrum`, x generated as 1/x in [1, 10], w = x^-1.7, p = 0.2 + 0.7 log10(x) (target 0.3646). 100, 300 and 1000 events, 2500 toys each, both operations.
- Coverage band: a point meets the band if its coverage is at least 0.6827 - 0.03 = 0.6527, the tolerance of the present test. The standard error at the nominal level is 0.0093, so a point with exactly nominal coverage falls below with probability 6e-4 (about 0.1 expected among the 156 results). Coverage above 0.7127 meets the band and is labelled conservative.
- Harness check: for unit weights the coverage of `weighted` agrees with the exact binomial sum of the same Wilson interval within 4 standard errors at all 18 points. If it does not, the study is invalid and is repaired and registered again.
- Bias, 200,000 toys per point. Part A, 30 events, spreads 0.5, 1 and 2, efficiencies 0.05 and 0.5: the bias is zero within 4 standard errors. Part B, 100 and 1000 events: the bias equals the first-order value -E[w^2 (p - p_target)]/(n E[w]^2) within 4 standard errors plus 20% of that value; at 30 events it is recorded and not judged.
- Meaning of the outcomes. Coverage in the band: the operation is usable at that point, and nothing is added to the reference. Below the band: a limitation of the tool at that point; it is recorded, reported to the coordinator and may be stated in the reference with its numbers; no threshold, default or recommendation changes. A bias outside its band: the bias statement is not written until the cause is found.
- Diagnostics without a band: the share of toys passed to the bootstrap, the share with an estimate of 0 or 1, the share of bootstrap intervals with zero width, and the coverage of a Wilson interval at Kish's effective count.
- `histograms-efficiencies.md`: the diff has no removed line.
- The worked example of the new section and the bias formula are recomputed by the test module, and each test fails on a broken variant (execution log).
- Byte allocation: 0 bytes in `SKILL.md` and the guide. Both references stay below 24 KB.
- Snapshot identical to the branch point; no core-hours for the study; at most four C2 runs.

## Validation

- `python3 docs/dev/hep-measurement/studies/wp-d/coverage_study.py --out FILE` (the registered design is the default).
- The new test module, then the common gates C1 to C13 of the task file.

## Open Questions

- Risk: near 0 and 1 a percentile bootstrap has zero width when no event passes or none fails, so points at 0.01 and 0.99 with 100 events are expected to miss the band. They are kept and reported.
- Pilot: one run with another seed (991), 60 toys and 20,000 bias toys was made before this card, to measure the run time and test the script. It had the same grid, and it suggested low coverage at spread 2 near 0 and 1. No band was changed after it; only the toy count was set from the run time.
- Stop: the harness check fails twice, or a statement needs a source that was not read.

## References

- `docs/dev/hep-measurement/hep-measurement-task.md`: Part A (A8, WP-D), Part B (item 4; "Constraints from existing rules")
- H. Dembinski, M. Schmelling, arXiv:2110.00294 (full text read)
- ROOT, class documentation and source of TEfficiency (master); ROOT forum topic 18067, reply of 2014-08-22 (read)
