# WP-0 execution log

Card SHA-256 `fae1265e…`, registered at commit `git log -1 -- docs/dev/hep-measurement/tasks/wp-0.md`, before any judged run. All items of its scope checklist are done.

- **Decisions.** `cross_checks[]` requires `name` and `kind`, `method_validation_plan[]` requires `test`; everything else is optional, so that the rules of WP-A and WP-B alone report what is absent. `start`, `max_range` and `threshold` may be a number or text. `n_checks_in_family` may be text only to hold a missing marker.
- **C3.** Snapshot of the branch point (the T1 file: the plugin code is the same outside `docs/dev`) against the package: identical, 160 files compared, before and after the review fixes.
- **Tests that can fail (W5).** 53 broken variants of the schemas, the vocabularies and `validate.py`, each in a scratch copy: every one is caught; the unchanged copy passes. Output: `<work root>/wp-0/broken-variants-2.txt`. The first set had 21 variants and missed the parts of finding 1 below.
- **Jobs.** 8924551, 8924552 and 8924553 (commit `8346444b5`) were cancelled before they ended: the review fixes had superseded that commit. The run of the final state is recorded in `STATE.md`.
