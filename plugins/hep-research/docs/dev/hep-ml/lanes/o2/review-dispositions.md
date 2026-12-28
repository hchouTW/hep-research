# Review of lane O2: what was done

Conditions for the added parts, fixed before the gates were run: exact results unless a number is given.

| Finding | Done | Test |
| --- | --- | --- |
| O2-R1-1 (major) balancing of `--extend` not tested | Tests with closed-form results; both variants of the reviewer are in `studies/broken_variants.py` | `test_unequal_old_folds_are_filled_up` (100/10/10 rows and 18 groups of 10 give 100/100/100), `test_each_stratum_is_filled_up_on_its_own` (each stratum within one group of 0.6/0.2/0.2) |
| O2-R1-2 fractions of the old record ignored | Without `--fractions` and `--folds` the record decides (`taken_from_old_manifest`); without a record the default is used with a warning; explicit values win, with a warning when they differ | `test_fractions_and_folds_come_from_the_old_record` |
| O2-R1-3 abbreviations | `--allow-removed-rows` is now `--drop-removed-rows`; `--t` stays an abbreviation of `--time-column` | `test_every_earlier_abbreviation_still_names_its_option`: all prefixes that were unique in the parent |
| O2-R1-4 refused calls | 16 refused calls are compared with the parent. Differences: the key `status_label`, and the refusal of `--mode temporal --folds` names the mode hash | `test_refused_calls_differ_by_the_status_label_only`, `studies/unchanged_manifests.py`; `changelog.md`, `acceptance.md` |
| I4, version 3 | `check_split_integrity.py` verifies a `hash` record with the case rule of the record, fails (exit 1, `assignment-rule`) and names up to ten groups; an unknown mode or an unusable record fails too | `CheckerTests`; ten reports without a record have the digest of the parent |
| Few or unequal groups | Warning when the standard deviation of a split's row fraction, sqrt(f (1 - f) sum n^2) / sum n, exceeds a quarter of f **[Proposal]**; for f = 0.2 that is fewer than 64 equal groups | `test_few_or_unequal_groups_give_a_warning` |

Changed beside the findings:

- `--mode hash --extend OLD` was refused. It now takes the salt and the folds or fractions from OLD, refuses others, and gives the
  same splits as a new hash run, so that I4 can record `extended_from` for it.
- `tests/skills/hep_ml/interface_checks.py` (not owned; allowed in the driver): two lines, so that the shared check of I4 still names the groups
  after the split check has failed.
