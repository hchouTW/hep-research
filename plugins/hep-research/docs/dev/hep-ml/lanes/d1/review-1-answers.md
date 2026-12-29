# Answers to review round 1

| Finding | Answer | Test |
| --- | --- | --- |
| R1-1 | Fixed. Signed weights in response, resolution, outliers and in the truth spectra of the closure. Where the cumulative weight crosses a quantile more than once: the middle between first and last crossing. Null when the net weight is not positive or n_eff min(q, 1 - q) < 1. `definition` in both blocks, `n_eff` in every bin | `SignedReportTests` |
| R1-2 | Fixed. The closure sample passes the check of validation and test before the training | `test_closure_sample_is_checked_before_the_training` |
| R1-3 | Fixed. The nine abbreviations are written out before parsing. As option strings they fail the naming gate | `test_earlier_abbreviations_still_work`, every prefix |
| R1-4 | Fixed. One line of JSON ends every run; text lines unchanged | `TrainerCase.train`, `ResumeTests.compare` |
| R1-5 | Fixed. The closure is read and its report tried before the training; results of an earlier run are removed when a training starts, and a run refused before that leaves them | same test as R1-2, `test_a_broken_off_training_leaves_no_old_summary` |
| R1-6 | Fixed, with `--epochs`, `--dropout`, `--num-workers` and `--attention-blocks` | `test_sizes_and_device` |
| R1-7 | Fixed | `test_whole_numbers_as_float_labels` |
| R1-8 | Line in `changelog.md` | |
| R1-9 | Below half the expected background events of a batch the penalty is left out; the batch counts in the classification loss. Not dropped or merged, so that the reference without the penalty sees the same batches. `min_background_events` in the summary, bias (about 3 / n) in the docstring | `test_penalty_against_the_numpy_reference` |
| R1-10 | Help | |
| A8 limit | Help of the trainer | |

Other uses of |w|, looked at one by one:

- AUC, efficiencies, rejection, working points, Jensen-Shannon divergence, rmse, bias: signed already.
- `loss_weighted` and the value that selects the epoch: signed sum over sum |w|, as in training. Without DisCo the divisor is the same in every epoch and does not move the selection. With DisCo and negative weights it sets the relative size of the loss and of lambda * dCor^2, in the selection as in the training loss (corrected in JN-3, review 2, D1-R2-3). Unchanged.
- Squared distance correlation, in the penalty, in the selection and in the report: |w|, because it is not defined for signed weights. The report now says so in `distance_correlation_weights`.
