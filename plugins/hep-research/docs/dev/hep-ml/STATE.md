# State of the hep-ml task

Work root: `<work root>`; configuration in `config.json`, driver in `bin/`. The table of units is in `STATE.json` and the driver's `report`.

`STATE.json` differs from Section 3.10 of the task file (2026-12-31, agreed by the author): finished jobs keep only number, id, owner, name, commit, result, core-hours and failed tasks, which is all that the driver reads of them, and
partition, account, QoS and left-out nodes are neutral words. The complete state stays in the work root. `init --restore` was tested with this copy; it takes the four values from `--config`.

```yaml
task_file_sha256: d18aad6e502df0dd18aad8ef89cf4db76a64477ebd7027a71441bf5b51621f86
driver_sha256: 17861b6a0c8db29795d14ce5e31170f99163bb19a8c0b27f3bf66fe215a65756  # with the local changes listed in follow-ups.md
base: {commit: 33407bfa9, plugin: 0.92.1 with the unreleased 0.93.0 content, contracts: 3.39.0, core: 2.6.0}
main_checkout_t0: {head: 33407bfa9, porcelain_lines: 0}
preconditions:
  P1: "main moved from c4c5798f to 33407bfa9 before the start; under the listed paths only five test files of hep-ml and tests.yml changed"
  P2: "the hep-computing strengthening task is running in its own clone, not merged"
  P3: "xgboost 3.4.1, scikit-learn 1.9.1, torch 2.14.1 (CPU), torchvision 0.29.1, pyhf 0.7.6, pyarrow 27.0.0, uproot 5.7.9, awkward 2.16.0"
  P4: "approvals.md"
  P5: "see T0 below"
  P6: "synthetic data only"
slurm: {partition: <partition>, account: <account>, qos: <qos>, max_walltime: 4 h, budget_core_hours: 1100, gpu: none, job_settings: {HEP_MODULE_TIMEOUT: 1800, HEP_AMS_OPTIONAL_TIMEOUT: 2400, HEP_SLOW_TESTS: unset}}
decisions: {D1 to D8: "adopted 2026-12-28"}
open_questions: {all: default}
interfaces: {version: 10, changes: ["10: spread and alone in the domain model, domain_warnings, signed mean bias, text labels, writer.run_verdict (FIX-9)", "9: labels and calibration warnings (I2, I3, I8), working_point_column (FIX-7)", "8: scoring precision, stored_as, assignment in every mode (FIX-8)", "7: lane H is a consumer of I1, I4, I7, I9", "6: one_population (I5), lanes L and K back", "5: parts of parked lanes out, sentinel_forms", "4: reader accepts unnamed columns and other suffixes (I1); sentinel rule, indicator names, parameterization (I7)", "3: a hash record in a manifest is verified (I4)", "2: clarifications after the S1 review, before any consumer started (I1 nulls, I2 validation_salt, I3 score_kind, I7 masks, non-finite particles)", "optional: I7 training_missing_rate, values of the domain check"]}
```

## Log

- 2026-12-28 T0: records, driver and environment made.
- 2026-12-28 06:17 UTC T1 done (baseline without failing ids, all five defects reproduced). S1 merged (train 2), A and N3 merged (train 3). Train 1 failed on names in committed study scripts of N3, corrected. N1 in its second review after a critical finding (groups of unequal size). S2, D1, D2, O1, O2, C1, E building.
- 2026-12-28 08:38 UTC trains 4, 5 and 6 landed (O2, E, D2); N1 in fix round 3
- 2026-12-28 09:53 UTC trains 7, 8 and 9 landed (O1, D1, F1, S2)
- 2026-12-28 12:42 UTC trains 10 to 12 landed: C1, B2, P2
- 2026-12-28 14:50 UTC trains 13 to 16 landed: C2, P1, JN-2, N1, Q2
- 2026-12-28 16:16 UTC trains 17 to 19 landed: B1, M1, FIX-1, G
- 2026-12-28 19:08 UTC trains 17 to 20 landed: B1, M1, FIX-1, G, JN-1
- 2026-12-28 19:50 UTC trains 20 and 21 landed: JN-1, JN-3, F2 with JN-7; T2 done, sign-off pack ready; L, H, K parked for the budget; Q1 and Q3 wait for the author (hours)
- 2026-12-28 22:14 UTC trains 22 and 23 landed: JN-5, Q1, J; author allowed hours for Q1, Q3, I; sign-off pack on hold, FIX-2 repairs N1
- 2026-12-28 23:13 UTC trains 24 and 25 landed: JN-4, I; FIX-2 round 2 after review 1; FIX-3 opened (T8 step 1)
- 2026-12-28 23:37 UTC train 26 landed: Q3
- 2026-12-29 02:00 UTC author allowed FIX-2 up to 22 core-hours; FIX-2 passed review 3; FIX-4 opened (closing texts)
- 2026-12-29 02:26 UTC train 27 landed: JN-6; interfaces version 5
- 2026-12-29 02:53 UTC train 28 landed: FIX-3; FIX-2 went 0.9 core-hours beyond the 22 allowed by the author (recorded)
- 2026-12-29 03:21 UTC train 29 landed: FIX-2; author: do L, K, H, total budget 1,100 core-hours; FIX-5 opened
- 2026-12-29 05:33 UTC train 30 landed: FIX-5 (whole-group permutation in the split check)
- 2026-12-29 06:13 UTC train 31 landed: L (comparison of a quantized model)
- 2026-12-29 06:14 UTC train 31 landed: L (comparison of a quantized model)
- 2026-12-30 11:48 UTC train 32 landed: K (null and injection tests)
- 2026-12-30 14:03 UTC train 33 landed: FIX-4 (closing texts)
- 2026-12-30 16:29 UTC train 34 landed: H (OmniFold)
- 2026-12-30 18:11 UTC train 35 landed: FIX-8 (network chain repairs of T8)
- 2026-12-30 22:50 UTC train 36 landed: FIX-7 and JN-5
- 2026-12-31 03:28 UTC train 37 landed: FIX-9
- 2026-12-31 06:40 UTC merged with `main` 0.100.0; the author signed the 14 ledger entries; rehearsal of the public checks passed at c38d90843 (T8, T10)
