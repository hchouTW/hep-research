# ACC of lane O2, commit b0c0fbace (runs 0110 G2, 0116 acc; login: unchanged_manifests.json, wiring.json)
| Row | Result |
| --- | --- |
| Parent comparison | pass: 17 calls, manifests identical; stdout identical except the added key `warnings` for the two CSV files the shared reader refuses |
| Hash, nothing moves | pass: 0 moved for +1, +7, +500 runs and after removal (test_no_old_row_moves_when_runs_come_or_go) |
| Hash, 12 groups by sha256sum and Perl | pass, exact |
| Fractions within 3 standard deviations | pass (salt o2, 2,000 groups) |
| 2,000 salts | pass: largest mean 0.041 (limit 0.089), largest rms - 1 0.025 (limit 0.06) |
| Extension, nothing moves; fractions; strict check | pass, 6 kinds of split, +1, +7, +500 runs |
| Parent moves old rows on the same input | pass (more than 20 rows) |
| Refusals | pass: exit 2, JSON, no manifest |
| Null groups | pass for CSV, JSON, JSON lines, .npz; Parquet and ROOT with a reader replaced by its interface only; real files: JN-1 |
| CSV without NumPy; .npz without it exit 3 | pass |
| I4 check on every manifest with the record | pass |
| Broken variants | 11 of 11 noticed, unbroken copy passes |
| Largest input | 1,000,000 rows, 50,000 groups: 4.9 s, 582 MB |
