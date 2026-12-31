# Drafts of ledger entries (not signed, no advisory numbers)

The entries are in [ledger-drafts.json](ledger-drafts.json), in the form of `docs/evidence/sci-fixes.json`. In a trial copy they passed `test_scifix_ledger.py` and `test_scifix_schemas.py`, with a waiver in
place of the advisory. Each has a section in `VALIDATION.md`. To add when they are entered: the advisories and the release. The key `review` is absent, and stays so until a person has reviewed the entry.

| Entry | Suggested | Affected | Oracles | Fix |
| --- | --- | --- | --- | --- |
| SEED-DETECTABLE-EFFECT-LEVEL | S1, C3 D3 | 0.3.0 to 0.101.0 | `scipy.stats.nct`; densities of SymPy, integrated by it | 0deb04584 |
| EVENT-DETECTABLE-EFFECT-LEVEL | S1, C3 D3 | 0.98.0 to 0.100.0 | `scipy.stats.t`; `StudentT` of SymPy | 09a47b23e, in 0.101.0 |
| SEED-SCORES-EQUAL-UP-TO-ROUNDING | S2, C2 D3 | 0.3.0 to 0.101.0 | `decimal.Decimal` | 0deb04584, then 0a511b184 |
| CONSTANT-COLUMN-LAST-DIGIT | S1, C3 D3 | `set_classifier.py` 0.6.17 to 0.101.0; five other scripts 0.101.0 | `StandardScaler` of scikit-learn; exact fractions over 625 columns | 002f9b50c, then 0a511b184 |
| CONSTANT-COLUMN-MANY-ROWS | S1, C3 D3 | `train_classifier.py` 0.10.0 to 0.101.0, `generative_report.py` 0.101.0 | `StandardScaler` of scikit-learn; exact fractions over 25 columns | 215d2e555 |
| CONSTANT-FEATURE-DETECTOR-TESTS | S2, C2 D3 | `omnifold_train.py` 0.101.0 | `scipy.stats.ks_2samp` | 439170bab, then 5a9a232f3 |

- The large tables have an entry of their own, although the cause is that of CONSTANT-COLUMN-LAST-DIGIT: `docs/maintenance.md` asks for one entry per fix, and parent, fix and releases differ.
- Every test named in a parent record failed by assertion on the code of the parent commit and passes now.
- Each run used the code of the parent commit that the entry names, with the tests of this branch.
- The change of `calibration.py` is a line in the CHANGELOG and no entry: it was seen in a function only.
- The scikit-learn test is in a module of the `bdt-backend` job, and `ledger-evidence` has scikit-learn.
