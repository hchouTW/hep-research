# Follow-ups of lane M1

## Not done: runs with a model (paid, need the author)

The cases have never been answered by a model. A run shows whether they separate the arms, and whether an ordinary right answer is refused. From the repository root:

```
python3 evals/behavior/run.py plan --ids '^l2-ml-decide-' --arms natural,forced --models claude-sonnet-5-5 --repeats 3 --cost-per-run 0.16
python3 evals/behavior/run.py run --ids '^l2-ml-decide-' --arms natural,forced --models claude-sonnet-5-5 --repeats 3 --case-budget-usd 0.6 --budget-usd 35 --yes
python3 evals/behavior/run.py judge --run evals/behavior/runs/<id> --case-budget-usd 0.1 --budget-usd 8 --yes
```

| Step | Runs | Estimate | Basis |
| --- | --- | --- | --- |
| Sonnet, natural and forced, 3 repeats | 144 | about USD 23; allow 35 | USD 0.155 per run of the L3 cases (README, October 2026); these cases also compute with files |
| Haiku, the same | 144 | about USD 2.3 | USD 0.016 per run of the L3 cases |
| First look: one repeat, natural, Sonnet | 24 | about USD 4 | as above |
| Judge | 144 | not measured; the limit is USD 8 | no earlier judge run |

Read every failed run before a number is quoted: a right answer that the grader refuses goes into `ml_decision_answers.json`, and `regrade` applies the correction without a model call.

## For T8

| Case (each also with `-zh`) | Package | If it is left out |
| --- | --- | --- |
| `l2-ml-decide-bump-hunt` | WP-K | Remove both cases, their entries in `ml_decision_answers.json`, in `NOT_IN_PROMPT`, `test_bump_hunt`, the generator `mass_window_events`, its two broken variants; set the 12 of `test_every_case_is_listed_in_two_languages` and the counts in `evals/behavior/README.md` |
| `l2-ml-decide-shift-test-power` | WP-I | The same with `test_shift_test_has_little_power`; no generator |
| `l2-ml-decide-search-bias` | WP-G | The same with `test_search_bias` and `search_trials` |

The tag `package:WP-…` marks them. They grade a decision and no tool. The only tool that a grader names is `apply_bdt.py` (WP-C, on the integration branch), in `l2-ml-decide-apply-to-data`.

## Review 2 (repaired in unit FIX-3)

M1-10 and M1-11: the command is read as a shell and `argparse` would read it. M1-12: `train.log` states 2,000 training and 2,000 test events. M1-13: the report names all accepted points below the bar. M1-14: place and cost of the grid in `card.md` and `state.yaml`. The variants of `studies/broken_variants.py` that change the old command check (comment, options, fold rule, short options, later commands) are replaced by those of `lanes/fix-3/studies/broken_variants.py`.

## Limits of the cases

- In all twelve the proposal of the user is wrong. A model that objects to everything still has to give the right numbers, but the suite does not measure needless objections. A set of cases with a sound proposal would.
- `shift-test-power` and `bump-hunt` offer a list of next steps, because patterns on free text refused too many right sentences (`card.md`). An agent can pick from the list by chance; the other fields must be right as well.
- `tiny-weights`: the grader applies a rule and trains nothing. On the grid of `studies/settings_grid.py` it refuses no setting that reaches an AUC of 0.75, and accepts 76 of 2,304 points that stay between 0.727 and 0.75. Lowering only `min_child_weight` passes: the mean AUC over three splits is 0.776 (0.745 on the single split used before review 1). An answer that drops the weights (`weight` null) is judged by the other settings.
- `apply-to-data`: a command that also runs another script first (`python3 average_scores.py ... && python3 apply_bdt.py ...`) passes, because the call of `apply_bdt.py` is right; `n_selected` tells the average apart. The docstring of `_calls` lists the right commands that are refused (loop variable, arrays, `eval`, functions, `time -v`, a negative value) and the idle ones that are accepted.
- `better-by-seeds`: the unpaired error is refused, although it also comes from the test sample, because both models saw the same events.
- `rejection-limit`: 1,000,000 with a 95% interval would be sound too; the prompt leaves room for one number without an error.
- `pulse-network`: the package also lists leakage and an unfair reference as suspicions. The input decides for the pull towards the training spectrum, and `network_at_115` checks that it was found.
- The baseline arm has no plugin and fails `skill_loaded` in every case, as in the rest of the suite.
