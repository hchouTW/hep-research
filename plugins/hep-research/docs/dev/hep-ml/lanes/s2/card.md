# Split train_bdt.py into six modules with seams for the lanes B1, B2, C2 and F2 (S2)

## Background

Four lanes add features to the BDT trainer at the same time. Today all of it is one file of 984 lines, with one function of
330 lines. Each lane may edit only the files it owns, so the code must be divided first, with connections that carry a
lane's option, columns, checks and output fields through the other modules.

## Objective

`scripts/train_bdt.py` is a short sequence of stages, one or more calls per module in `assets/bdt_*.py`. No result changes.
Each of the four lanes can add its feature in its own files only.

## Scope

### In Scope

- `assets/bdt_inputs.py`, `bdt_folds.py`, `bdt_weights.py`, `bdt_backends.py`, `bdt_evaluation.py`, `bdt_records.py`.
- `scripts/train_bdt.py`: stages, command line, the names that tests and other tools import.
- `tests/skills/hep_ml/test_lane_s2.py`; registrations that G1, G4 and G6 ask for (README, CHANGELOG, inventory).

### Out of Scope

- Any option of WP-B, WP-C or WP-F, and any speed-up.
- The robustness fix for a key column that is a scalar in the `.npz` file: it comes from the P0 branch.
- `fold_rules.py`: used, not changed.

## Repository Context

Parent: 68f71970e. Interfaces used: I9 (`fold_rules.py`), I2 (part of lane A). Interface provided: the seams, described in the
docstring of `assets/bdt_inputs.py` and in `seams.md` of this folder.

## Technical Approach

1. Comparison with the parent, checked parent against parent.
2. Move the code; one shared `state`; `DEFAULTS`, `check_config`, `needed_columns` per module; one table of weight policies.
3. Example lanes: for each of B1, B2, C2, F2 a throw-away patch of the lane's own files, run end to end.
4. Gates.

## Deliverables

- The files under "In Scope" on `task/hep-ml-s2`; `seams.md`, `compare_outputs.py`, `example_lanes.py`, `state.yaml` here.

## Acceptance Criteria

Fixed before the first run. All comparisons are exact; there is no tolerance except the time limit.

- [ ] For both backends, classification and regression, with and without negative weights, each weight policy, each input
      format and each option: exit code, stdout, stderr and every output file byte-identical to the parent's. Both programs
      write to the same path, so nothing is normalized. Of a Python traceback only the last line is compared.
- [ ] The same for refused, failed and incomplete runs, missing packages, and an output folder with an earlier run.
- [ ] Configurations with one fault and with every pair of faults: the same message, so the order of the checks is the same.
- [ ] Parent against parent shows no difference. If it does, the field is named and only that field is normalized.
- [ ] Small deliberate changes in the new modules (at least five, one per module at least) are each found by the comparison.
- [ ] The existing tests pass unmodified; G3 passes.
- [ ] Each of the four lanes adds its option, columns, check, summary field and result field in its own files; the diff of
      each example names no other product file.
- [ ] `bdt_inputs.py` imports no other `bdt_*` module; there is no import cycle.
- [ ] Time of a normal training (200,000 events, 20 features, 2 folds, depth 4, 100 trees, 2 threads; parent and new code
      alternating on one node, three repetitions, median): at most 1.03 times the parent's; peak memory at most 1.03 times.

## Validation

- Tools: `compare_outputs.py`, `example_lanes.py`, `tests/skills/hep_ml/test_lane_s2.py`.
- Core-hours: at most 25 (G2 about 10, G1 3, G3 2, comparison 2, timing 1, one repetition of a part).

## Open Questions

- None that stops the work.

## References

- `docs/dev/hep-ml/hep-ml-task.md`, "S2" in Section 3.7, WP-A, WP-B, WP-C, WP-F.
- `docs/dev/hep-ml/interfaces.md`, I2 and I9.
