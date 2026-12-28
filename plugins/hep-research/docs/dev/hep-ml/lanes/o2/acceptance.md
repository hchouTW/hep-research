# ACC of lane O2, commit 93cfd6312 (runs 0160 G2, 0179 acceptance job; login node: unchanged_manifests.json, wiring.json)

| Row | Result |
| --- | --- |
| Parent comparison, accepted calls | pass: 17 calls, manifests identical; stdout identical except the added key `warnings` for the two CSV files the shared reader refuses |
| Parent comparison, refused calls | pass: 16 calls, same exit code, no manifest; stdout has the added key `status_label`, and the refusal of temporal folds also names the mode hash |
| Earlier abbreviations of options | pass: every prefix that was unique in the parent |
| Hash, nothing moves | pass: 0 moved for +1, +7, +500 runs and after removal |
| Hash, 12 groups by sha256sum and Perl | pass, exact |
| Fractions within 3 standard deviations | pass (salt o2, 2,000 groups) |
| 2,000 salts | pass: largest mean 0.041 (limit 0.089), largest rms - 1 0.025 (limit 0.06) |
| Extension, nothing moves; fractions; strict check | pass, 6 kinds of split, +1, +7, +500 runs |
| Extension, balancing of unequal folds and of strata | pass |
| Extension, fractions, folds and salt of the old record | pass |
| Parent moves old rows on the same input | pass (more than 20 rows) |
| Refusals | pass: exit 2, JSON, no manifest |
| Hash record verified by `check_split_integrity.py` | pass: exchanged splits, one moved group, wrong salt and unusable records fail with exit 1; valid ones pass; ten reports without a record as in the parent |
| Null groups | pass for CSV, JSON, JSON lines, .npz; Parquet and ROOT only with the reader replaced by its interface; real files: JN-1 |
| CSV without NumPy; .npz without it exit 3 | pass |
| I4 check on every manifest with the record | pass |
| Broken variants | 19 of 19 noticed, the unbroken copy passes |
| Largest input | 1,000,000 rows, 50,000 groups: 6.4 s, 584 MB |
