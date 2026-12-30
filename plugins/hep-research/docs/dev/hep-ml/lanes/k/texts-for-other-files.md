# Texts of lane K for files it does not own

**`CHANGELOG.md`**, in place of the one line on `scripts/weak_supervision_tests.py`:

- hep-ml: `scripts/weak_supervision_tests.py` repeats a weakly supervised selection (CWoLa with `train_bdt.py`, or a user command) on samples without signal and
  with injected signal. The local z of the signal region comes from the fit of `core/stats/background_families.py`. Random scores test the fit, permuted features test the folds
  and give the width of z, and then the runs of the chain are judged with an error rate of 1%: uniform p-values, mean above zero, spread above that of the reference. Verdicts: passed, failed (exit 1), inconclusive (exit 3),
  each with a reason; a run that finds nothing with a power below 0.8 is inconclusive. Copies of events in different folds are refused. It has no option for data of a signal region.

**`skills/hep-ml/README.md`**, list of the scripts:

- `weak_supervision_tests.py`: null and injection tests of a selection trained on data-like samples: false bump, sculpting, smallest useful signal fraction; local significance only.

**`docs/capability-matrix.md`**, new row: Null and injection tests of a selection trained on data (`weak_supervision_tests.py`) | hep-ml | the status that the page
defines for a tool tested on synthetic input only | toys of known truth with the installed trainer, 500 null runs per case, error rate of the verdict, broken variants
(`tests/skills/hep_ml/test_weak_supervision_tests.py`, `docs/dev/hep-ml/lanes/k/studies/`). Not tested: recorded sidebands, networks, background templates.

**`docs/dev/hep-ml/interfaces.md`**, version line: the page section and the tool of lane K are back. Proposed text on the arguments: "`weak_supervision_tests.py`: `--config` and
`--out-dir` are required. `--background` is required unless the configuration has a `generator`; `--signal` only with `injection`. The stub of S1 required all four, so every call that was valid then still is."
