# Add splits that do not move when groups are added (lane O2)

## Background

`make_grouped_splits.py` shuffles all groups and fills the splits in that order. One more run in the table therefore moves many
old events to another split: a model trained before then has its training events in the new test split. WP-O item 5 of the task
file asks for a split that depends only on the group and a salt, and for a way to extend a split made with the present modes.

## Objective

Adding any number of groups moves none of the old ones, in the mode `hash` and with `--extend`. A manifest made without a new
option is byte-identical to that of the parent.

## Scope

### In Scope

- `--mode hash` with `--salt`, for fractions and for `--folds K`, by the rule of `assets/fold_rules.py` (I9).
- `--extend OLD_MANIFEST` for `random-groups` (fractions, folds, strata) and `temporal`; `--allow-removed-rows`.
- The record `assignment` (I4) in every manifest made with a new option.
- Input through `assets/table_reader.py` (I1): `.csv`, `.npz`, and `.parquet` and `.root` as soon as lane O1 has built them; `--tree`.
- `check_split_integrity.py`: an `assignment` that is no object is refused also when it is empty (`[]`, `""`, `0`).

### Out of Scope

- The reader itself (O1), the copy of `assignment` in the run summary (B2), use of the record for new samples (C1).
- README, capability matrix and reference pages: not owned; the texts are in `texts-for-other-files.md`.

## Repository Context

Files owned: `skills/hep-ml/scripts/make_grouped_splits.py`, `skills/hep-ml/scripts/check_split_integrity.py`, and the test module
`tests/skills/hep_ml/test_make_grouped_splits_hash.py`. Base: the integration branch at e53f68aa4.
Interfaces used: I1, I9. Interface provided: I4. An optional key `extended_from` (SHA-256 of the old manifest) is added to
`assignment` of an extended manifest, because its seed alone does not reproduce it.

## Technical Approach

1. Hash mode: split from `group_fraction` or `group_fold` alone; no balancing, so fractions scatter. The summary gives the
   standard deviation of the row fraction for the group sizes at hand.
2. Extension, random groups: old groups keep their split. New groups are filled, in seeded order, into the rows that each split
   lacks to reach its fraction of the new total; folds: largest new group first into the smallest fold.
3. Extension, temporal: the boundaries of the old manifest hold. A new group goes to the last split whose first old group is not
   later than the group. So data after the old test split go to the test split and the fractions drift; both are reported.
4. Refused: an old manifest of another mode, key, case rule or set of splits; an old row that changed its group; old rows that the
   table lacks, unless `--allow-removed-rows`; `--extend`, `--stratify-column` and `--seed` with `--mode hash`.
5. Contradiction found: D3 (existing invocations keep working) against the strict CSV rules of I1, which refuse for example the
   empty first column name that pandas writes for its index. Without a new option such a file is still read by the earlier
   parser, with a warning on stderr and in the summary; with a new option it is refused.

## Deliverables

- The two scripts, the test module, this folder with `state.yaml`, the study and the texts for other files.

## Acceptance Criteria

Tolerances are fixed here, before the first run.

- [ ] Parent comparison: for at least 12 invocations of the parent's options (CSV, JSON, JSON lines; fractions, folds, temporal,
      strata, null policies, case, dates, pandas index column) manifest and stdout are byte-identical. Exact.
- [ ] Hash: with 200 runs plus 1, 7 and 500 new runs, and after removing runs, no old row changes its split. Exact, 0 moved.
- [ ] Hash: the split of 12 groups equals values computed with `sha256sum` and Perl or `bc`, not with the module. Exact.
- [ ] Hash: the fraction of groups agrees with the request within 3 binomial standard deviations, that of rows within 3 standard
      deviations given the group sizes, sqrt(f (1 - f) sum n^2) / sum n, for one salt fixed here (`o2`), 2,000 groups of unequal
      size, fractions 0.6/0.2/0.2 and 5 folds.
- [ ] Hash, study with 2,000 salts and 300 groups of unequal size: the pulls of both fractions have a mean within 4/sqrt(2000)
      of 0 and an rms within 0.06 of 1.
- [ ] Extension: 0 old rows moved for random groups, folds, strata and temporal, for 1, 7 and 500 new runs; for random groups of
      equal size with 500 new runs each fraction is within one group of the request; a temporal extension passes the strict check.
- [ ] The parent itself moves old rows on the same input (the test can fail).
- [ ] Every refusal in "Technical Approach" gives exit 2, JSON, no traceback and no manifest.
- [ ] Null groups: the same result under both policies for `None` (from `read_cells`), `""` and `nan`, for CSV, JSON and `.npz`.
      Parquet and ROOT with a reader that returns `None` as I1 says; the real files in JN-1.
- [ ] CSV works in an interpreter without NumPy; `.npz` there gives `missing-dependency`, exit 3 and no file.
- [ ] Every manifest with the record passes the check of I4 (`manifest_problems`), and `check_split_integrity.py --strict`.
- [ ] Gates G1 to G9.

## Validation

- Broken variants that the tests must catch: salt left out of the hash; splits cut at quantiles of the hash order; an extension
  that splits all groups anew; a group hashed before normalization.
- Largest input: 1,000,000 rows in 50,000 groups, CSV; time and peak memory recorded, no limit.
- Core-hours: at most 20 (G2 about 8, G1 3, G3 2, study 1, one repeat).

## Open Questions

- None that stops the work.

## References

- `docs/dev/hep-ml/hep-ml-task.md`, WP-O item 5 and its acceptance row "Splits".
- `docs/dev/hep-ml/interfaces.md`, I1, I4, I9.
