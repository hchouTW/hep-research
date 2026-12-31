# Build the skeleton and frozen interfaces of the hep-ml strengthening task (S1)

## Background

Nineteen lanes start from this step. Each may edit only the files it owns, so every registration, every shared module
and every interface must exist before they start. Step S1 has no scientific content.

## Objective

After S1 no lane has to touch a registration file, and each lane can build and test against frozen interfaces with
fixtures. The default behavior of every existing tool is unchanged.

## Scope

### In Scope

- Ten stub scripts, `assets/waveform_regressor.py` (stub) and `references/detector-signal-ml.md`.
- Shared modules `assets/table_reader.py` (CSV, `.npz`), `assets/fold_rules.py`.
- `assignment` in `RESERVED_KEYS` of `check_split_integrity.py`.
- Split of `assets/train_classifier.py` into `training_data.py`, `training_models.py`, `training_loop.py`.
- All registrations, empty page sections, one test module per lane, `interfaces.md` (I1 to I9), one fixture and one
  shared test per interface.

### Out of Scope

- Any method of Section 5 of the task file.
- `train_bdt.py`, `domain_shift_report.py`, `compare_model_runs.py` and the page section "XGBoost in an analysis":
  lanes A, N1 and N3 own them.
- Parquet and ROOT in the reader (lane O1).

## Repository Context

Base: the integration branch at 42b361fc1 (main 33407bfa9). The product files are under `skills/hep-ml/`, the tests under
`tests/skills/hep_ml/`. S1 may edit every file of the plugin and `.github/workflows/tests.yml`.
Interfaces provided: I1 (reader), I4, I7, I9, and the text and fixtures of all nine. Interfaces used: the early text of
I2, I5 and I6, which stays word for word.

## Technical Approach

1. Card, then the tests of the shared code with their expected values.
2. Shared code, then the split of the trainer; compare its default run with the parent byte for byte.
3. Stubs, registrations, page sections, test modules of the lanes.
4. Interfaces with fixtures and shared checks.
5. Gates G1 to G9 and ACC as Slurm jobs.

## Deliverables

- The files listed under "In Scope", committed on `task/hep-ml-s1`.
- `docs/dev/hep-ml/lanes/s1/state.yaml` with the commit of each gate.

## Acceptance Criteria

All tolerances are fixed here, before the first run.

- [ ] G1, G3, G4, G6 and G7 pass, and so do `tests/skills/*.py` and `tests/tools/`; the existing hep-ml tests pass unmodified.
- [ ] Trainer: for the same command, output folder and environment, all output files (checkpoints, CSV, JSON) and stdout are
      byte-identical to the parent's. Cases: synthetic default sizes with 2 epochs, three classes, negative weights with
      `resample` and `equal-sum`, bf16, CSV input with a manifest, and refused runs (leaky split, fp16 on CPU).
- [ ] `fold_rules.py`: ten keys with their folds, computed with `sha256sum` and Perl, not with the module: exact.
- [ ] `fold_rules.py` against `event_keys` and `is_validation` of the present `train_bdt.py` for integer and text keys
      without a zero fraction, single and composite, below 2^53: keys, method and folds identical.
- [ ] Keys above 2^53 keep their last digit; 1, 1.0, "1" and "1.0" give one key; "007" stays text.
- [ ] `table_reader.py`: "007" and 9007199254740993 come back unchanged from CSV and `.npz`; chunks joined equal the
      whole table exactly; a ragged row, a repeated column, a missing column and a pickled array are refused.
- [ ] `fit` with a class registered by the caller and a loss passed as an argument recovers a linear function
      y = 2x − 1 within 0.02 in both coefficients, with weights 0 on corrupted rows (without the weights it must miss).
- [ ] Each stub: `--help` exit 0; a missing file exit 2 with JSON; a valid call exit 3 with `status: incomplete` and
      `reason: not-implemented`.
- [ ] Each interface check accepts its fixture and refuses at least one broken variant of it.

## Validation

- Broken variants that the tests must catch: a fold hash without the salt, a reader that converts ids through float, a
  loss that ignores the weights, a scored sample without its fold column. Recorded in the evidence folder.
- Largest input: 1,000,000 rows of CSV with 5 columns through the reader, time and peak memory recorded, no limit.
- Core-hours: at most 40, of which G2 about 16, G1 3, G3 4 per attempt.

## Open Questions

- None that stops the work.

## References

- `docs/dev/hep-ml/hep-ml-task.md`, Sections 3.5 to 3.7 and 5.
- `docs/dev/hep-ml/interfaces.md`.
