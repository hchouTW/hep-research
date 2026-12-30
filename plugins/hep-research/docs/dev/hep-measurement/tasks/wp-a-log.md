# WP-A execution log

Card: `tasks/wp-a.md`, registered with SHA-256 `0716809b3e05e1cbd7aa0ce38f69faa4e693cc188ca5538852b7386517738226` before any run it judges.
Branch point: `a26d31d9d`; snapshot `<work root>/wp-a/snapshots/base.json` (SHA `d200aeef…`, recorded on the integration tree after the merge of WP-0).

- **First full run** (commit `848cad94e`, jobs 8932022 to 8932024): not clean. `check_layering` and two of its tests reported an experiment name outside an example block in `analysis-validation.md`, and `check_naming` reported four names in the test modules. Both causes fixed. 5.7 core-hours.
- **Review.** 0 critical, 4 major, 12 minor; all fixed in one round (`review-dispositions/wp-a.md`).
- **A masked test error.** The blinded test spec had a mask of the wrong shape. The schema error switched off the validator's own rules, and the comparison with the base spec hid it. The test now uses the valid mask of the worked spec and requires a base without schema errors.
- **Reading of the gate "refuses a failed precondition".** `trend-available`, `systematic-listing` and `shift-consistent-with-statistics` concern the test over the variations, not the covariance of a pair, and do not refuse. A simulation correction declared `fixed` is refused: the source reports the condition as failed. A loosened threshold is refused like an override.
- `systematics.md` is unchanged, although the card lists it: it already states that integrals do not give the direction of a variation.
- **Second full run** (commit `7c0f32dbb`, jobs 8933042 to 8933044): clean, 16,389 tests, 0 failed, 31 static checks. 5.5 core-hours. Snapshot identical (160 files). The re-review found 6 minor points; they are fixed, and the full run is repeated on the final commit.

## Gates at `7e2c32881`

| Gate | Result | Evidence |
| --- | --- | --- |
| C1, C2 | pass: 31 static checks (2 host checks skipped), 16,390 tests, 0 failed, 0 errors; both AMS-optional shards | jobs 8934231 to 8934233, 5.3 core-hours |
| C3 snapshot | pass: identical, 160 files | `wp-a/snapshots/final.json` |
| C4 to C7 | pass | `check_wiring.py --since a26d31d9d` and job 8934233 |
| C8 load budgets | pass: quick load 25,472 of 25,600 bytes, net +136 of at most 150 | `measure_entrypoints.py` |
| C9 registration | script in the CLI tests, README, guide, inventories; CHANGELOG entry | diff |
| C10 strict validation | no artifact, template or fixture changed | diff |
| C11 ownership | pass: `analysis-design.md` and `skills/hep-detector/` untouched | diff |
| C12 sources | Barlow Sec. 4 and the three ATLAS papers read in the full text | `wp-a/sources/` |
| C13 review | pass: 0 critical, 4 major, 12 minor, all fixed; re-review 0, 0, 6 minor, fixed but for one message | `review-dispositions/wp-a.md` |
| Package gate | pass | the two test modules |

Merge commit `9da19ee2c`, the same tree as `7e2c32881`.

- **Broken variants at `7e2c32881`.** 81 variants of the script and the four rules: every one is caught by the two test modules, and the unchanged code passes.
