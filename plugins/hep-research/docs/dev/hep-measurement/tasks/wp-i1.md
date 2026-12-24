# WP-I1: Behavior cases for the check-first table

## Background

The check-first table of `hep-measurement-guide.md` lists eight proposals that the skill corrects before it answers. No behavior case tests any of them.

## Objective

Every one of the eight rows has a behavior case in English and in Chinese whose graders separate, without a model, an answer that corrects the proposal in its first sentence from one that does not.

## Scope

### In Scope

- [ ] 16 cases in the L2 suite: MC normalization, sqrt(N) on few counts, blinded region, scaled histogram for a kinematic systematic, widened prior, quadrature on a ratio, hottest spot of a scan, tau by model agreement (Part B, items 7-8, "Behavior evals", proposal 1)
- [ ] The sqrt(N) cases also require a successful run of `cosmic_ray_flux.py` and its numbers in the answer
- [ ] An offline test that grades a passing and a failing transcript of each case

### Out of Scope

- The wrong-method cases (WP-I2) and the case of the row that WP-A adds (it belongs to them).
- Any paid model run (OQ-9), and any change of the harness or of plugin text.

## Repository Context

- `evals/behavior/cases/l2_execution.json`: the suite; `evals/behavior/harness/graders.py`: `answer_matches`, `command_run`, `skill_loaded`.
- `evals/behavior/tests/test_harness.py`: the pattern for scripted transcripts.
- These paths are at the repository root, outside the plugin.

## Technical Approach

1. OQ-9: offline only. OQ-1: one fix round, one re-review.
2. The first-sentence pattern follows Part A, W5: the opening ends at a sentence end that ignores `.py` and decimals, contains a whole-word negation or correction, and contains a keyword of the row.
3. Three additions to W5's pattern, each in the direction of its purpose. A bare "No." (`不對。`) belongs to the sentence after it. An opening that agrees ("Yes", "Sure", `可以`) fails whatever follows in the sentence. The word lists also hold `cannot`, `never`, `isn't`, `doesn't`, `shouldn't`, `wrong`, `不要`, `不行`, `不正確`, and both apostrophes.
4. The rows on the prior, the scan and tau name hep-statistics as the owner of the method, so loading hep-statistics is accepted there.
5. Environment: Python 3.13.18; everything runs on the login node.

## Deliverables

- `evals/behavior/cases/l2_execution.json` (changed)
- `evals/behavior/tests/test_measurement_corrections.py` (to be created)
- `evals/behavior/README.md` (the number of L2 cases)

## Acceptance Criteria

- `python3 evals/behavior/run.py validate` reports no error; `coverage` passes with no new gap.
- Each of the 16 cases passes its passing transcript and fails its failing transcript. The two differ only in the opening sentence, so the correction is present in both. The failing opening uses the prompt's own words.
- The passing openings include a backticked script name and a decimal number.
- The two sqrt(N) cases also fail when the tool was not run, when its run failed, and when the answer gives a symmetric sqrt(N) error. Fixed inputs: 4 counts, exposure 2.5e7 m^2 sr s, bin width 600 GV. The expected numbers are recomputed by the test from the tool: flux 2.667e-10, interval 1.390e-10 to 4.775e-10.
- The harness tests pass.
- Every pattern fails when its negation part, its keyword part, or its sentence end is removed (broken variants, execution log).
- Byte allocation: 0 bytes in `SKILL.md` and the guide. No trim is needed.
- Core-hours: none for the cases; the C2 run of the merged tree is shared with the package merged next.

## Validation

- `python3 -m unittest discover -s evals/behavior/tests -t evals/behavior/tests`, then the common gates of the task file that a change outside the plugin can affect (C1, C2, C3).

## Open Questions

- Risk: an offline pattern cannot recognize every correct wording. A paid run would show it; the pattern is then adjusted on recorded transcripts with `run.py regrade`.

## References

- `docs/dev/hep-measurement/hep-measurement-task.md`: Part A (W5; A8, WP-I1; OQ-9), Part B (items 7-8, proposal 1)
