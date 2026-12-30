# WP-0 execution log

Card SHA-256 `fae1265e…`, registered at commit `git log -1 -- docs/dev/hep-measurement/tasks/wp-0.md`, before any judged run. All items of its scope checklist are done.

- **Decisions.** `cross_checks[]` requires `name` and `kind`, `method_validation_plan[]` requires `test`; everything else is optional. An absent `threshold`, `start` or `max_range` is reported by the rules of WP-A and WP-B alone; no planned rule reports the other absent keys. `start`, `max_range` and `threshold` may be a number or text. `n_checks_in_family` may be text, meant for a missing marker; other text is not refused.
- **C3.** Snapshot of the branch point (the T1 file: the plugin code is the same outside `docs/dev`) against the package: identical, 160 files compared, before and after the review fixes.
- **Tests that can fail (W5).** 53 broken variants of the schemas, the vocabularies and `validate.py`, each in a scratch copy: every one is caught; the unchanged copy passes. Output: `<work root>/wp-0/broken-variants-2.txt`. The first set had 21 variants and missed the parts of finding 1 below.
- **Jobs.** 8924551, 8924552 and 8924553 (commit `8346444b5`) were cancelled before they ended: the review fixes had superseded that commit. The run of the final state is recorded in `STATE.md`.

## Gates (commit `6744c64c5`, tree `9be7d9ff…`, the tree of the merge commit `ffef94d25`)

| Gate | Result | Evidence |
| --- | --- | --- |
| C1 static | pass: 31 checks, 2 host checks skipped | job 8924752, `<work root>/wp-0/out/8924752/` |
| C2 suites | pass: 932 modules, 15,631 tests, 14,984 passed, 647 skipped, 0 failed; AMS-optional passes | jobs 8924750 and 8924751 |
| C2 behavior harness | not rerun: no file under `evals/` changed | T1 |
| C3 snapshot | pass: identical, 160 files | `wp-0/snapshots/head2.json` |
| C4 wiring | pass, no new gap | `check_wiring.py --since origin/main` |
| C5, C6, C7 | pass (part of C1) | job 8924752 |
| C8 load budgets | pass: no byte changed in any `SKILL.md` or guide | diff |
| C9 registration | the two effects are in the catalog and the vocabulary; CHANGELOG entry | `effect_catalog.py check` |
| C10 strict validation | no artifact, template or fixture changed; the probe spec validates | `test_measurement_design_fields.py` |
| C11 ownership | pass: `analysis-design.md` and `skills/hep-detector/` untouched | diff |
| C12 sources | no number from a publication; the direction sigma_Born/sigma_rad follows D1 | |
| C13 review | pass: 0 critical, 0 major, 5 minor (4 fixed, 1 deferred); re-review clean | `review-dispositions/wp-0.md` |
| Package gate | pass | `test_measurement_design_fields.py`, 53 broken variants |

Core-hours: 5.3 for the final run; the cancelled jobs are counted in `STATE.md`.
