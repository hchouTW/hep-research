# Follow-ups of lane O1

| Where | What |
| --- | --- |
| JN-6 | Until N1 is merged the checks `split` and `source` return `not-run`, reason `split-test-not-installed`. The studies here use N1's file of commit b8823a69a; repeat `studies/toys.py` with the merged one (set `SPLIT_TEST_COMMIT`) |
| Interface I1 | A null list (a row without a list, not an empty one) has no rule. The reader gives None in `read_cells` and refuses it elsewhere |
| Interface I1 | A ROOT file with one tree is read without `tree`; with several, `tree` is required. The counter branch that uproot writes beside a list branch (`njets` for `jets`) is a column like any other |
| Lane D1 | Declared missing values are `FEATURE=VALUE`, repeatable, `*` for all features, `nan` allowed; the trainer could take the same form |
| Lane D1 | I7 names one function for sentinels, `training_data.is_sentinel`. It is not in the integration branch yet; `matches` in `check_training_inputs.py` has the same rule (and leaves an s beyond the range of float32 as it is). Import D1's function once both are merged |
| Lane O2 | `make_grouped_splits.py --mode hash` refuses a CSV table with another suffix (`.txt`), which I1 version 4 would read |
