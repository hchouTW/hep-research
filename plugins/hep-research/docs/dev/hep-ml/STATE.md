# State of the hep-ml task

Work root: `<work root>`; configuration in `config.json`, driver in `bin/`. The table of units is in `STATE.json` and the driver's `report`.

```yaml
task_file_sha256: d18aad6e502df0dd18aad8ef89cf4db76a64477ebd7027a71441bf5b51621f86
driver_sha256: e5465c0dec6da43a70f29570e9270cad16cd06a3cdce00cce381f52784b12b64  # with the local option `exclude`
base: {commit: 33407bfa9, plugin: 0.92.1 with the unreleased 0.93.0 content, contracts: 3.39.0, core: 2.6.0}
main_checkout_t0: {head: 33407bfa9, porcelain_lines: 0}
preconditions:
  P1: "main moved from c4c5798f to 33407bfa9 before the start; under the listed paths only five test files of hep-ml and tests.yml changed"
  P2: "the hep-computing strengthening task is running in its own clone, not merged"
  P3: "xgboost 3.4.1, scikit-learn 1.9.1, torch 2.14.1 (CPU), torchvision 0.29.1, pyhf 0.7.6, pyarrow 27.0.0, uproot 5.7.9, awkward 2.16.0"
  P4: "approvals.md"
  P5: "see T0 below"
  P6: "synthetic data only"
slurm: {partition: edr1-al9_short_serial, account: ams, qos: normal, max_walltime: 4 h, budget_core_hours: 1000, gpu: none, job_settings: {HEP_MODULE_TIMEOUT: 1800, HEP_AMS_OPTIONAL_TIMEOUT: 2400, HEP_SLOW_TESTS: unset}}
decisions: {D1 to D8: "adopted 2026-12-28"}
open_questions: {all: default}
interfaces: {version: 1, changes: []}
```

## Log

- 2026-12-28 T0: records, driver and environment made.
