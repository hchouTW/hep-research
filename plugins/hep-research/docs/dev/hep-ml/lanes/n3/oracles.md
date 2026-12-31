| Oracle | Kind | Basis | expected_from | On the parent |
| --- | --- | --- | --- | --- |
| E1 all 400 test samples of a finite population with two equal models | exhaustive | exhaustive | exhaustive | fails by assertion (366 of 400 claims) |
| E2 scipy.stats.bootstrap over events, AUC from scipy.stats.mannwhitneyu | independent-implementation | third-party | third-party-definition | fails by assertion (claims in 8 of 8 samples) |

Further checks, not counted, because the per-event path does not exist on the parent: exact bootstrap variance from all 5^5 resamples
(exhaustive); AUC with ties against SciPy and an exhaustive pair sum; Student-t quantile of scipy.stats.t; invariances; size over toys.
