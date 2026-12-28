# Texts of lane Q1 for files it does not own

**`CHANGELOG.md`**, in place of the line on `scripts/correct_inputs.py` under "in preparation":

- hep-ml: `scripts/correct_inputs.py` corrects simulated classifier inputs to data with chained quantile regression (extra `bdt`): conditional on declared
  kinematics, with correlations, for continuous, zero-inflated and integer features and signed weights. It is fitted on half of a control sample and judged on the
  other half and on a required validation sample, with the verdicts `closes`, `does-not-close` and `inconclusive` against declared tolerances, for distributions, correlations and named cuts. Replicas carry
  the statistical uncertainty; rows outside the control sample are flagged. The decorrelation page compares event weights, scale factors and corrected inputs.

**`skills/hep-ml/README.md`**: take `correct_inputs.py` out of the line "In preparation" and add to the list:

- `correct_inputs.py`: chained quantile regression of simulated inputs to a control sample in data; closure on held-out rows and on a validation sample with three verdicts, replicas for the uncertainty, flags for extrapolation; the correction can be stored and applied later.

**`docs/capability-matrix.md`**, row "Correction of simulated inputs to data, with its uncertainty": status as the page defines it for a tool tested on synthetic
input only; evidence: exact map of a Gaussian pair, known spike fractions and Poisson probabilities, error rates of the verdicts over 1,000 toys per case and
of the whole chain over 200 toys per case, replicas against the scatter of toys (`tests/skills/hep_ml/test_correct_inputs.py`). No normalizing flow is shipped.

**For JN-6** (after N1 is merged): take the `except ImportError` of `split_test_record` out of `correct_inputs.py` and the branch `not-available` out of
`test_split_test_is_reported`; both exist only because `split_test` is not on the integration branch yet.
