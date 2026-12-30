## {VERSION} release check ({DAY}, CI, Slurm and login node)

Release commit `{EDITS}` on `release/{VERSION}`, based on `{MERGE}`, the merge commit of PR #{PR}. Minor release. FILL: your approval, for example "Approved by the maintainer on YYYY-MM-DD together with the sign-offs".
- PR #{PR}: BDT-WEIGHT-SCALE (S1), BDT-ASIMOV-TIED-SCORES (S1), BDT-EVENT-KEY-FORM (S2), DOMAIN-SHIFT-CORRELATION-BLIND (S2),
  DOMAIN-SHIFT-GROUPS-AS-ROWS (S2), MODEL-COMPARISON-TEST-SAMPLE (S2), BDT-KEY-COLUMN-LENGTH (S4) and BDT-KEY-COLUMN-SCALAR (S4), fixed in this release.

What changed on the release branch: version {VERSION} in 15 files; a CHANGELOG `{VERSION}` section made from the former `Unreleased` entries; the eight
ledger entries and the five advisories name the release; the manifest window of the plugin's `.gitattributes` moves by one release. No committed output was
regenerated.

| Check | Result |
|---|---|
| all unit tests on the merge with main, `acdfe993d`, Slurm | 17,880 tests, 463 skipped, 1 failed: the job `ledger-evidence` did not install xgboost and scikit-learn; corrected in `299ca6f85` |
| tests without the AMS part, tests with the BDT and PyTorch backends required, behavior evaluations, `acdfe993d`, Slurm | pass |
| static checks, the hep-ml and tool tests, the evidence of the eight entries as in `ledger-evidence`, on the head of the pull request branch, `299ca6f85`, Slurm | pass |
| CI on PR #{PR} at its head | pass before its merge |
| CI on main at `{MERGE}` | pass before the release commits |
| ledger and advisory tests and `scifix_advisories.py check` on the release edits | pass |
| CI on the release pull request (this section and the release manifest included) | required to pass before the merge |
| CI on main after that merge | required to pass before the tag |
