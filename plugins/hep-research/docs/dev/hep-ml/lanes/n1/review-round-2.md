# Disposition of review round 2 (reviewed head ea011b4d6)

| Finding | Disposition |
| --- | --- |
| R2-1 major, a test that cannot reject supports "no shift" | fixed in 308f140e6: `ks.critical_d`, `groups.*.dof`; not run when the critical value is 1 or more or the degrees of freedom are below the minimum of the rule |
| R2-2 critical AUC of 1 or more | fixed by the same rule in `split_test` |
| R2-3 power for few equal runs | on the page and in the changelog text: 8 runs, 0.5 sigma 51%, 1 sigma 99% |
| R2-4 reason without numbers, `--outcome no-shift` beside null | fixed: `reason_detail`, `not_run.detail`, `remark` |

Rule for the minimum: card, Technical Approach 6; computed by `studies/minimum_dof.py` (`minimum-dof.txt`) before any run of the new code: 3 for the
distances with 2 features (more with more features), 2 for the classifier. The number was not changed after the study.
The names of two variables in `minimum_dof.py` were changed after the first freeze and before the first run; its output is the same.

What the study shows and what it does not: at 20%, 25% and 30% the distances never run, so `false` cannot occur and the limit of 5% is met without
information. The 18% rows are the test of the rule: `false` in 5 of 1,000 for 1 sigma and 0 of 1,000 for the correlation. For 0.5 sigma at 18% `false`
occurs in 24%; the critical distance (median 0.25) shows it.

Difference from the request: `not_run` does not advise a coarser unit. Merging groups never raises 1 / sum W^2, so it cannot help to reach 8. The text says
more groups or groups of more equal size, and a finer unit only when its units are independent.
