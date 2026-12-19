# Guide to the `core/stats` diagnostics

The owner's decision guide to the seven scripts in `<plugin root>/core/stats/`: conventions, tool choice, skill scripts. Where an experiment profile's copy of these rules differs, this guide applies.

The scripts are **diagnostics, not frameworks**: small counting, template and unfolding problems with stated simplifications. A many-nuisance shape model, a workspace combination or a production sampler goes through the pyhf/Combine adapter ([statistical tools](statistical-tools.md)).

**Reference index**: the [command reference](core-stats-commands.md) (subcommands, caps, helpers, validation tools, publication-gate rules, what is not implemented); other pages: the SKILL.md Resources table.

## Common conventions

- **Dependencies.** Standard library only (the covariance and response validators use NumPy eigenvalues when installed, recording the solver in `eigen_solver`); output is JSON labeled `[General method]`. Nothing in it is any experiment's performance.
- **Run, do not hand-compute.** When a shell is available, run the matching subcommand for an exact limit or interval and quote its JSON output; a value worked by hand (no shell, or a quick check) is labeled so, never presented as the script's result.
- **Seeds.** Every toy-based subcommand requires `--seed` and echoes it with toy count and configuration. Record the seed, toy count, confidence level and script version next to any toy-based number.
- **Exit codes** (per module, from each module's docstring):

| Script | 0 | 1 | 2 |
|---|---|---|---|
| `poisson_diagnostics.py` | ok | `failed`: a limit or interval end not bracketed below the mean limit (1e5) | rejected input |
| `likelihood_limits.py` | ok | `failed`: a fit on the observed or Asimov data did not converge (`fit_diagnostics` gives the reasons; the numbers are not results); exit 3 `incomplete`: only toy fits failed | rejected input |
| `statistical_toys.py`, `unfolding_diagnostics.py` | ok | — | rejected input |
| `template_fit.py` | ok | fit `failed` (infeasible model or no convergence) | rejected input |
| `resample.py` | ok | refused/failed | bad input |
| `poisson_bootstrap.py` | ok | refused/failed (exit 3: more replicas needed) | rejected input |
| `intervals.py` | ok | refused/failed (exit 3 incomplete: route or toys not run) | rejected input |
| `model_spec.py` | ok | — | rejected input (exit 3: declaration missing) |
| `toy_ensemble.py` | ok | `failed`: toys not of the requested ensemble's scheme | rejected input |
| `shapes.py` | ok | `failed`: normalization not verified or fit not converged | rejected input (exit 3: declaration or SciPy/NumPy missing) |
| `validate_covariance.py` | pass (or warnings without `--strict`) | errors (or warnings with `--strict`) | unreadable or not JSON |
| `validate_response.py` | pass (or warnings without `--strict`) | errors | unreadable or not JSON |

- **Caps.** Each module refuses inputs beyond its own range (exit 2), and the ranges differ by subcommand; there is no single limit. A limit that cannot be bracketed below the Poisson mean cap is reported `failed`, never clipped. This table is checked against the code by `test_core_stats_guide.py` (`CapsTable`):
  [Caps table](core-stats-commands.md#caps). Caps marked (o) lift with `--allow-outside-validated-range` (`_caps.py`): the output lists each cap exceeded and is labeled `outside-validated-range`, which the publication gate refuses without a validation record.
- **Fit verdicts** (`fit_diagnostics.py`, helper, no CLI). `shape-limit`, `shape-gof` and `contour` fits are `converged` only with a finite NLL, a positive-definite Hessian and EDM <= 1e-5, else `failed` with reasons ([details](core-stats-commands.md#conventions-in-detail)); `failed` (exit 1) when a fit on the data failed, `incomplete` (exit 3) when only toy fits failed; failed toys are counted, never dropped.
- **Toy tails** (`tail_estimation.py`, helper, no CLI). A toy p-value is k exceedances of N toys, with its Clopper-Pearson interval, and at k = 0 a one-sided 95% upper bound `1 - 0.05^(1/N)`, never p = 0 ([details](core-stats-commands.md#conventions-in-detail)).
- **Other helpers, no CLI** (`broken_power_law.py`, `change_point.py`, `distributions.py`, `batch_means.py`, `decisions.py`; `_linalg.py`: one strict Cholesky, nothing repaired silently): [conventions in detail](core-stats-commands.md#conventions-in-detail).
- A `failed` fit never feeds an inference or a `statistical-result` except one whose `fit_status` is `failed`.

## Choosing a tool

| Question | First tool | Then, or instead |
|---|---|---|
| Limit or interval for a count with a **known** background | `poisson_diagnostics.py upper-limit`, `fc-interval`, `cls-limit` | `interval` for a mean with no background; `coverage` to check a construction |
| Same with an **uncertain** background | `likelihood_limits.py profile-limit`, `profile-cls`, `profile-fc` | compare with the marginalized `--sigma-b` result; `neyman-limit` when coverage over the nuisance matters |
| Discovery significance of a count | `likelihood_limits.py profile-significance` (uncertain b), `statistical_toys.py boundary` (known b), `shape-significance` (several bins, nuisances) | ON/OFF counting: `li_ma_significance.py` |
| N hypotheses, no scan data | Bonferroni or Šidák bound (conservative), worked by hand and labeled | with scan data: `look_elsewhere.py` |
| Several bins sharing one signal strength | `likelihood_limits.py multibin-limit` | `shape-limit` when shapes and several nuisances matter; the pyhf adapter beyond that |
| Finite Monte Carlo statistics in templates | `statistical_toys.py template-stat`, then `template-bb` | `template_fit.py bb-fit`/`bb-toys` for several templates, `wbb-fit`/`wbb-toys` for weighted MC and nuisances |
| Unfolding: D'Agostini iterations | `statistical_toys.py unfold-scan`, then `unfolding_diagnostics.py closure --method dagostini` | then `dagostini-unfold` (the data, with covariance) |
| Unfolding: Tikhonov or truncated SVD | `unfolding_diagnostics.py regularized-scan` (`tikhonov`, `tsvd`; it refuses `dagostini`), `closure` | `choose-regularization`, `response-stat`, `response-covariance`, `fold-compare`, `nonparam-fold` |
| Ratio or fraction with correlated systematics | `statistical_toys.py ratio-measured` (measured covariance) | `ratio-cov` (declared structures), `ratio-cov-analytic` (the same at counts >= 1e4, full covariance), `ratio-toys` (counts with systematic nuisances) |
| Is this covariance or response matrix well formed? | `validate_covariance.py`, `validate_response.py` | — |
| Any Step 0 tool from Python (output identical to the CLI); reading HEPData, published matrices, TGraphAsymmErrors or TMatrixDSym | [Python API](python-api.md) (`hep_statistics` package) | the CLI for a one-off answer |
| Does a correlation between two series survive known common drivers (housekeeping, detector state), and what may be claimed about it? | [attribution in correlations](attribution-in-correlations.md): regress out the drivers, then `time_structure.py lag` | Granger-type test with surrogates, written in your own code |

## Skill scripts

Scripts and their (needs NumPy/SciPy/PyROOT) markers: [skill scripts](skill-scripts.md); marked scripts exit 2 without them, all print `--help`.

## Failure modes

The failure modes of quoting these results: [command reference](core-stats-commands.md#failure-modes); what is not implemented: [not implemented](core-stats-commands.md#not-implemented).
