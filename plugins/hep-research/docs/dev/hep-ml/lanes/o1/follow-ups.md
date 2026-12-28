# Follow-ups of lane O1

| Where | What |
| --- | --- |
| JN-6 | Until N1 is merged the checks `split` and `source` return `not-run`, reason `split-test-not-installed`. The studies here use N1's file of commit b8823a69a; repeat `studies/toys.py` with the merged one (set `SPLIT_TEST_COMMIT`) |
| Interface I1 | A null list (a row without a list, not an empty one) has no rule. The reader gives None in `read_cells` and refuses it elsewhere |
| Interface I1 | A ROOT file with one tree is read without `tree`; with several, `tree` is required. The counter branch that uproot writes beside a list branch (`njets` for `jets`) is a column like any other |
| Lane D1 | Declared missing values are `FEATURE=VALUE`, repeatable, `*` for all features, `nan` allowed; the trainer could take the same form |
