# Changelog — hep-research

Release notes for the plugin. Each entry says what changed in behavior; evidence is in [VALIDATION.md](VALIDATION.md).
Software checks establish contract consistency only, not physical validity.

## Unreleased

- hep-statistics FIX-SHAPE-LIMIT-INNERFIT (sci-fix SHAPE-NUISANCE-BOUND, S2, advisory SFA-2026-084; T2-F2 follow-up
  (b), user 2026-12-14): `core/stats/likelihood_limits.py` `shape-limit`, `shape-significance` and `shape-gof` no
  longer report a fit as failed when its minimum lies where a linear normalization factor 1 + sigma theta (Gaussian
  or gamma constraint) reaches 0. Such a fit used to stop against that edge with the interior verdict failed, so the
  run was `failed` (observed fit) or `incomplete` (toy fits). It now ends on the bound when the other parameters,
  refitted there, converge, its -ln L is not above the stopped fit's by more than 1e-4, and the first- and
  second-order KKT conditions hold. With two to four linear factors every combination of bounds is tried and the
  lowest accepted one kept; a refit that leaves another linear factor near 0, or whose mu-hat runs away (a linear
  signal factor going to 0 with mu growing: no minimum), stays failed, as does every fit with more than four linear
  factors and every other failure. Measured on the one-bin card of the T2-F2
  study (b = 3, s = 1, Gaussian background normalization 0.2, recentered on smoke draws; `--cls-toys 300`): 3 of 40
  runs were incomplete (41 failed inner toys), now 0, and each refitted minimum agrees with SciPy's bounded
  minimizers to 2.4e-8. New output, only when such a minimum occurs: `fit_diagnostics.nuisance_bound_minima` (counts
  by context and regime, the nuisances), and in `shape-limit` the `boundary-minimum` ledger item also names those
  nuisances. Outputs of `shape-limit`, `shape-significance` and `shape-gof` runs whose fits never failed are
  byte-identical (CLI and test-module comparisons, VALIDATION HEPSTATS-FIX-SHAPE-LIMIT-INNERFIT and -R1). Callers
  that use such a conditional fit without checking its verdict can change where it had failed silently: the
  conditional ensembles of a model-spec toy_ensemble run (`core/stats/model_adapters.py`) and the conditional point
  of the shape-limit ensemble-consistency check (`_shape_conditional`) now use the bound minimum. One declared
  outcome changes: a model with a linear signal normalization (for example width 0.3) whose fits at large mu failed
  (exit 1 `failed`) is now refused with exit 2 `rejected`, "the expected limit lies beyond the scan range" (the
  signal factor may reach 0, so the test statistic levels off). Safe action: rerun runs that were `failed` or
  `incomplete` with fit reasons `invalid_domain_nearby` and `line_search_stalled` on such a model. Added `tests/core/test_shape_limit_innerfit.py`,
  `docs/evidence/advisories/SFA-2026-084.json`, `docs/dev/hep-statistics-plan/FIX-SHAPE-LIMIT-INNERFIT.md` and
  `docs/dev/hep-statistics-plan/studies/FIX-SHAPE-LIMIT-INNERFIT/` (`shape_limit_coverage_fixed.py`, `.prereg.json`,
  and `toy_cls_coverage_common.py` copied from T2-F2) (development records; source repository only).
- hep-statistics FIX-SHAPE-FACTOR-OVERFLOW (robust-fix SHAPE-FACTOR-OVERFLOW; T2-F3 follow-up (c), user 2026-12-14):
  `core/stats/likelihood_limits.py` `shape-significance`, `shape-limit`, `shape-gof` and `contour` no longer end with
  an uncaught OverflowError (a traceback and exit 1, no JSON) when a fit step proposes a huge value for a log-normal
  (or code1 hi/lo) normalization nuisance. The overflowing factor now makes the likelihood invalid at that point, so
  the fit backs off, or the run reaches a declared failure state with JSON (exit 1 `failed` for an observed-data
  fit, exit 3 `incomplete` for failed toy fits). Measured on the T2-F3 crash input (5-bin card F with a log-normal
  signal normalization of width 0.1, item j = 1191, 100 or 1000 inner toys): exit 0, status ok, 0 failed toys,
  instead of exit 1. Results of inputs whose fits never overflowed are byte-identical (31 CLI runs and 17 test
  modules compared; VALIDATION HEPSTATS-FIX-SHAPE-FACTOR-OVERFLOW). Safe action: none needed; rerun only runs that
  ended with an OverflowError traceback. Added `tests/core/test_shape_factor_overflow.py`,
  `docs/dev/hep-statistics-plan/FIX-SHAPE-FACTOR-OVERFLOW.md` and
  `docs/dev/hep-statistics-plan/studies/FIX-SHAPE-FACTOR-OVERFLOW/` (`shape_significance_toy_size_fixed.py`,
  `.prereg.json`, and `size_study_common.py` copied from T2-F3) (development records; source repository only).
- hep-statistics FIX-SHAPE-FACTOR-OVERFLOW, scope addendum (review r1): the fix also covers hi/lo normalizations with
  the default code4 interpolation at |theta| >= 1 (the same `hi ** theta` branch as code1), and
  `skills/hep-statistics/scripts/syst_templates.py` reaches the same factor in its positivity guard and `--range`
  scan: an overflowing factor there used to raise OverflowError and is now flagged as a non-positive or invalid
  point (inf, sanitised in the JSON output). Finite factors, and so every result that did not overflow, are
  unchanged (tests.skills.hep_statistics.test_syst_templates passes at the parent and the fix).
- hep-statistics FIX-TAIL-ENVELOPE-FAILED (T2-F5 review r1 C2/N2; user 2026-12-14): on a failed
  `skills/hep-statistics/scripts/tail_extrapolation.py` run (the nominal model's fit or validation failed; status
  failed, exit 1) the `envelope` fields `low`, `high`, `interval` and `gaussian_sigma` are now null and its `note`
  says that no envelope is given. Before, a failed run with another passing model printed an envelope over that
  model, which is not a background estimate (T2-F5 tail_coverage2, exponential truth with three families, 2400
  toys: 81 of 127 failed runs printed one, covering 0.136 at cl 0.6827 and 0.235 at 0.95). The
  one-model zero-width warning is no longer given on a failed run, because no envelope is given. `envelope.models`,
  the per-model fits, the other warnings and the ledger are unchanged. Ok and rejected outputs unchanged byte for
  byte (580 ok and 7 rejected of 683 checked inputs). Output-format change for failed inputs only. Sci-fix
  TAIL-EXTRAPOLATION-FAILED-RUN-ENVELOPE (S2), advisory `docs/evidence/advisories/SFA-2026-083.json` (new file).
- HEPData adapter FIX-HEPDATA-EXPORT-LONE (hep-statistics R9 follow-up F2, user decisions 2026-12-10 and
  2026-12-13): `adapters/hepdata/assets/hepdata_export.py` now refuses two inputs it used to mishandle. The refusal
  is exit 1, status failed, with a reason `Refused: ...` that names the components:
  - one side of a non-Gaussian asymmetric error ("x (+)" or "x (-)" with `gaussian: false` and per-bin values)
    given without its other side;
  - such a side whose other side is not marked `gaussian: false`.
  Before the fix, a lone side, and a mixed-flag pair whose "(+)" side was flagged, were left out of the HEPData table
  without a message. A mixed-flag pair whose "(-)" side was flagged failed with `KeyError: '+'`. Unchanged:
  - a "(+)"/"(-)" pair of `gaussian: false` sides is still written as `asymerror`;
  - a lone side without `gaussian: false` is still written as `symerror`;
  - a lone `gaussian: false` side given only as a covariance is still written as the covariance diagonal.
  Every other input gives the same exit code, message and files byte for byte. This was checked on the 109
  committed dataset-record and prediction files of the source tree (40 of them written) and on 9 more synthetic
  inputs.
- HEPData adapter FIX-HEPDATA-EXPORT-O3O4 (follow-up of FIX-HEPDATA-EXPORT-LONE, its open items O3 and O4; user
  2026-12-14): `adapters/hepdata/assets/hepdata_export.py` now also refuses two more inputs it used to mishandle
  (exit 1, status failed, a reason `Refused: ...` naming the components):
  - a `gaussian: false` pair where one side has per-bin values and the other side has none (for example a
    `covariance_ref` only). Before, with the values on "(+)", both sides were left out of the table and the export
    reported `written`; with the values on "(-)", it failed with `KeyError: '+'`. Remedy: give both sides
    `gaussian: false` with per-bin values;
  - a side of a `gaussian: false` pair given more than once. Before, a doubled "(+)" wrote two `asymerror` entries
    and a doubled "(-)" kept only the last values, without a message (`hep_statistics.formats` already refused
    this). Remedy: give each side once.
  Unchanged: sides given twice where no side is `gaussian: false` with per-bin values (each is still written as
  its own `symerror` or covariance diagonal), and every other input. Checked byte for byte (exit code, message,
  files) on the 109 committed dataset-record and prediction files of the source tree (40 written, all unchanged)
  and 25 synthetic inputs; only the 8 synthetic inputs of the two cases above changed.
- Geant4 adapter FIX-GEANT4-ASYM (hep-statistics R9 follow-up F1, user decision 2026-12-10; adapter 0.22.0):
  `adapters/geant4/assets/geant4_run.py table` writes the coverage-0.90 central interval of the figure of merit into
  the simulated dataset-record as the pair "statistical and replica spread (coverage 0.90) (+)" (the upper
  half-width) and "... (-)" (the lower half-width), both `gaussian: false`, the dataset-record convention for
  asymmetric errors; the name holds no comma, so `build_covariance.py dataset --exclude` can name both sides.
  Before, it wrote one component "statistical (+) replica spread, coverage 0.90" holding the half-sum of the two
  sides, without saying so. The f4-results file, the printed JSON and every other field of the table are unchanged
  (the f4-results file up to the sha256 of its input reco record, which hashes `geant4_run.py`).
  The 19 committed example tables (the `table*.dataset-record.json` files under
  `examples/design-minimal-spectrometer/{recorded,output}/artifacts/studies/` and
  `examples/design-search-j16/recorded/artifacts/studies/F937-TRK1000/table.dataset-record.json`) are rewritten from
  the f4-results file of the same call (no Geant4 rerun); only N6-CC500 had unequal sides (0.0381 stored; minus
  0.0336, plus 0.0426). Readers: `hep_statistics.formats` now lists one asymmetric pair in each (before: one
  `one_sided` component); `hepdata_export.py` writes an `asymerror` (before: a `symerror` of the half-sum);
  `build_covariance.py dataset` refuses the pair unless both sides are excluded (`--exclude "<base> (+),<base>
  (-)"`). Before, it refused the committed tables because they carry no time class; given one, the half-sum entered C
  as a symmetric source. Sci-fix GEANT4-TABLE-ASYMMETRIC-INTERVAL-HALF-SUM, advisory SFA-2026-082 (added file
  `docs/evidence/advisories/SFA-2026-082.json`).
- hep-statistics T2-F2 (toy-CLs limit coverage; user decision D1 (c) of 2026-12-10): two preregistered Slurm
  studies of 95% CL upper-limit coverage run end to end through `core/stats/likelihood_limits.py`.
  `profile-cls` passes (coverage 0.964-0.989 against 0.935 for (b, sigma_b/b) in {(1, 0.1), (3, 0.1), (3, 0.3),
  (10, 0.1), (10, 0.3)}, 1150 pseudo-experiments each at the default 1000 toys) and is now `robust` in the Robust
  Step 0 table, with a new Capabilities row. `shape-limit --cls-toys` FAILS its study and stays `pending`: on the
  one-bin card P (b = 3, s = 1, Gaussian background normalization 0.2, mu_true 4.89, --cls-toys 300) the coverage is
  0.9187 < 0.935, because 61 of 960 runs are `incomplete` through inner-fit failures and the preregistration counts
  them as not covering; the reported limit covers 0.980 of all runs (secondary, no verdict; it counts the
  limits of the incomplete runs too). The 5-bin card F (4 nuisances) and the 3-bin
  card S cover 0.976 each. No tool code changed. New test `tests/core/test_four_part_t2f2.py`; study files under
  `docs/dev/hep-statistics-plan/studies/T2-F2/` (development records; source repository only).
- hep-statistics T2-F5 (fit coverage of two Step 0 default tools; user decision D1 of 2026-12-10): `covariance_fit.py fit` and `tail_extrapolation.py` gained Capabilities rows graded tested-in-declared-environment and are `robust` in the capability matrix (16 of the 26 Step 0 tools on this branch). Evidence: the preregistered Slurm studies covfit_coverage2 (known covariance: line, plugin power law, slope bounded near its bound; per-parameter and joint 68.27% coverage 0.665-0.697 at 2200 toys per configuration) and tail_coverage2 (envelope interval over the runs the tool reports as ok, at cl 0.6827 and 0.95, 2400 toys per configuration), and the UNC-1 sample-covariance slow modules rerun as a `--slow` campaign. For tail_extrapolation.py the validation fails a correct nominal model in about 5% of runs at validation_alpha 0.05; counted over every run, a single-model interval covers about 0.645 at 0.6827 and 0.90 at 0.95 and the envelope 0.921 at 0.95, so the coverage claim is for ok runs only; a failed run may still print an envelope interval over the other passing models, which is not an estimate. No tool code changed. New files (development records and tests): `docs/dev/hep-statistics-plan/studies/T2-F5/` (covfit_coverage.py, tail_coverage.py, fit_coverage_common.py, power_law_plugin.py, covfit_coverage.prereg.json, tail_coverage.prereg.json and their replacements covfit_coverage2.prereg.json and tail_coverage2.prereg.json), `docs/dev/hep-statistics-plan/T2-F5.md`, `tests/core/test_four_part_t2f5.py`. VALIDATION HEPSTATS-T2-F5.
- hep-statistics T2-F4 (look-elsewhere calibration; user decision D1 (c) of 2026-12-10): `look_elsewhere.py brute`
  and `gross-vitells` are now robust Step 0 tools (`docs/capability-matrix.md`, two new Capabilities rows graded
  tested-in-declared-environment, and the Robust Step 0 table). Evidence: two preregistered Slurm studies (development
  records), on 46-point 1D scans over 50 bins with SYNTHETIC known backgrounds: the size of the brute global p at
  2000 inner toys (6305 pseudo-experiments per scan; low count 0.5 per bin, narrow width 3 and wide width 8 at 50 per
  bin; rejection share 0.0503-0.0533 at alpha 0.05 and 0.0095-0.0128 at 0.01, within 0.065 and 0.013), and the
  Gross-Vitells formula against 400,000 brute toys per scan at global p 0.1, 1e-2 and 1e-3 (relative differences
  +0.030 to +0.246, all within the R1 approximation rule's bound tau + z sigma_comb, tau 0.15 / 0.20 / 0.20; at narrow
  p = 1e-3 the +0.246 exceeds tau 0.20 and passes only within the statistical allowance (bound 0.387), where the
  preregistered power condition is not met, so it does not show an error <= tau; the formula overestimates, which is
  conservative); the
  local p without trials factor is rejected in both (VALIDATION HEPSTATS-T2-F4). No tool behaviour or output changes.
  New test `tests/core/test_four_part_t2f4.py` (default tier, the study code at small N); `tests/core/test_step0_robust.py`
  lists both operations as tested.
- hep-statistics T2-F3 (p-value size and calibration of five Step 0 default tools; user decisions D1-D4 of
  2026-12-10): new test modules `tests/core/test_four_part_t2f3.py` (exact-sum size of `li_ma_significance.py` and of
  `likelihood_limits.py profile-significance`, negative controls, study-script checks) and
  `tests/core/test_four_part_t2f3_toys.py` (size of `split_consistency.py`), and four preregistered Slurm studies
  (development records), give `profile-significance`, `shape-significance`, `li_ma_significance.py`,
  `sensitivity_and_gof.py gof` and `split_consistency.py` Capabilities rows graded tested-in-declared-environment; the
  capability matrix lists 19 of the 26 Step 0 tools as robust. Every size test passed, for example the half-chi2
  p-value of profile-significance at most 0.0496 at alpha 0.05 (b 20 and 100, sigma_b/b 0.1 and 0.3) and the gof
  toy p-value within the TST-1 bound in all 9 tests (B = 999 toys). Known defect, not fixed: `shape-significance
  --toys` with a log-normal normalization can end with an uncaught OverflowError (a traceback and exit 1, no JSON)
  when an inner-toy fit steps to a very large nuisance value; seen in 3 of 1210 runs of a 5-bin card with 4
  nuisances and 1000 toys. No tool code changed. VALIDATION HEPSTATS-T2-F3.
- hep-statistics FIX-GATE3 (gate-3 fixes): the Python API gains `look_elsewhere_2d_euler`
  (`look_elsewhere_2d.py euler`), the 2D default of the Step 0 row "Scan look-elsewhere" since TST-5, so every tool in
  the Default column has an entry point again (`references/python-api.md` lists it). The T2-F1 test of the committed
  coverage-grid output (`tests/core/test_four_part_t2f1.py`) is skipped in a copy without the examples' output
  folders, as the AMS-optional check builds; unchanged in the full tree.
- hep-statistics MOD-3 (study result and step 10): the preregistered acceptance study (development record) passes:
  bias and coverage of the signal yield with the spurious signal carried, and the coverage of discrete profiling for
  toys from each candidate and from a truth outside the family (2200 toys per configuration; VALIDATION
  HEPSTATS-MOD3); the capability-matrix grade of `spurious-signal`, `signal-fit` and `discrete-profile` is now
  tested. `background_functions.py order-select`: the option `--test` is renamed `--order-test` (naming check; the
  flag was new in this release). `spurious-signal` records how many failed template-toy fits the retry rescued and
  no longer retries the first mass; the documentation names `toy-failures-max` and the retry.
- hep-statistics MOD-3 review r2: `background_functions.py spurious-signal` judges failed template toys by the
  overridable condition `toy-failures-max` (0.02 `[Proposal]`, a candidate above it is not measured), records the
  failed count and fraction, and retries a scan fit that failed from its warm start once from the background-only
  fit; `allowance-below-threshold` reads not-checked when no allowance was computed; the signal operations count the
  signal yield against the bins (exit 2 when the parameters exceed them); the settings mismatch message names the
  bin edges. The coverage-check constants of `discrete-profile` (one-sided 95% bound, at least 50 toys) are fixed tool
  constants.
- hep-statistics MOD-3 review r1: `background_functions.py order-select` routes a pair whose larger function leaves
  no residual degree of freedom to toys (new condition `f-test-dof`) instead of failing, reports no asymptotic p-value
  for a pair that is not regularly nested, and every operation rejects a function with more parameters than bins
  (exit 2); `spurious-signal` reports the template's MC error as unknown (null) without `template_variance` and is
  incomplete (exit 3) unless `template-mc-error-negligible` is declared, fails (exit 1) when the MC allowance reaches
  the threshold (`allowance-below-threshold`), and counts more than 2% `[Proposal]` failed template toys exactly;
  `discrete-profile` reports the toy count of the section 7.1 rule and warns below it (`coverage-toy-count`) and
  generates coverage toys only from converged truth fits; `order-toys` refuses a peak comparison before checking the
  toys; the spurious-signal settings hash includes the bin edges. Wording: `background_families.py` holds the
  tail-extrapolation and discrete-profile forms (kept as they were) next to the general families (Bernstein orders 0
  to 12); a test checks that they agree where they overlap.
- hep-statistics MOD-3 (choice of background function): new skill script
  `skills/hep-statistics/scripts/background_functions.py` (`order-select`, `order-toys`, `spurious-signal`,
  `signal-fit`, `discrete-profile`), new helper `core/stats/background_families.py` (exponential-polynomial,
  power-law, dijet with 3 to 5 parameters, UA2-type, Bernstein of orders 0 to 12, exponential-sum and Landau families with
  Gauss-Legendre bin integrals, nesting rules and Poisson fits judged by `core/stats/fit_diagnostics.py`), tool contract
  `contracts/tool_contracts/background_functions.json` (1.2.0, five operations with applicability blocks;
  `core/stats/applicability_table.json` regenerated), guidance "Choice of background function" in
  `skills/hep-statistics/references/nuisance-modeling.md`, tests `tests/core/test_background_families.py` and
  `tests/skills/hep_statistics/test_background_functions.py`. `tail_extrapolation.py` and `discrete_profile.py` now
  import their families from `background_families.py` (the same arithmetic; outputs unchanged). Order selection uses
  the F-test or Wilks only between consecutive orders of one family with regular nesting and at least 10 expected
  counts per bin `[Proposal]`; other pairs route to toys (exit 3 without them). A with/without-peak comparison is
  refused (Davies). A signal yield or an envelope without the spurious-signal test of the same functions is
  incomplete (exit 3); a function above the declared threshold is rejected, and the measured spurious signal is
  carried as a systematic (`total_error`). Discrete profiling needs a declared penalty per parameter and coverage
  toys from each candidate (exit 3 without them). No existing tool changes behaviour.
- hep-statistics MOD-7 (study result): the preregistered bias and coverage study `abcd_bias_coverage3` (development
  record) passes: 8 of 8 profile-likelihood coverages (ABCD with and without contamination, blinded b_A, ON/OFF, matrix
  method, fake factor, and the low-count ABCD and ON/OFF configurations) at or above 0.6527 with 4000 toys, the joint
  ABCD fit's bias within the preregistered bound tau + z sigma_comb (0.123 without contamination, 0.135 with it;
  tau = 0.1, and the mean error -0.104 with contamination slightly exceeds tau itself), and the region-by-region
  subtraction rejected as the
  negative control (bias -0.36 against -0.10 of the joint fit with contamination). The capability-matrix grade of the
  data-driven backgrounds row is now tested (VALIDATION HEPSTATS-MOD7). `core-stats-commands.md` and
  `backgrounds.md` state the limits of the grid post-check, of the routed two-sideband interval and at very small
  control counts.
- hep-statistics MOD-7 (data-driven backgrounds): new skill script `skills/hep-statistics/scripts/data_driven_background.py`
  (standard library; `kappa --cutflow` needs NumPy and SciPy) with tool contract
  `contracts/tool_contracts/data_driven_background.json` (1.2.0; applicability on all six operations;
  `core/stats/applicability_table.json` regenerated). `abcd`: the joint four-region Poisson likelihood with
  b_A = kappa b_B b_C / b_D, the signal in every region (contamination of B, C, D fitted, not subtracted) and kappa
  always in the model with a log-normal constraint (kappa without uncertainty is rejected); mu with its
  profile-likelihood interval and sqrt(q0), or, with region A blinded, the prediction of b_A from B, C, D; the
  region-by-region subtraction is printed beside it for comparison; an empty control region is refused (exit 1).
  `kappa`: kappa = (A D)/(B C) with its delta-method uncertainty from region yields or a cutflow/1 event table (the odds
  ratio of `cutflow_factorization.py`), a test of kappa = 1 (Fisher exact or Wald) with the deviation it detects at
  80% power, a warning when the test does not reject but is weak (factor above 1.25 `[Proposal]`). `transfer`:
  sideband subtraction and transfer factors (geometric alpha, two sidebands with the linear-minus-flat shape term, MC
  ratio, declared systematics), routed to the joint ON/OFF likelihood below 10 counts `[Proposal]`. `on-off`: the ON/OFF
  profile likelihood (sqrt(q0) equals Li & Ma eq. 17 for exact alpha). `matrix-method` and `fake-factor`: the
  traditional estimates with their delta-method errors (negative values reported, never truncated; a warning when
  r - f < 0.1 `[Proposal]`) and the likelihood forms with non-negative fakes as the primary estimate. Every threshold is
  an overridable contract threshold. hep-measurement `references/backgrounds.md` gains the section "Statistical
  treatment of data-driven estimates" (the practice; hep-statistics links to it); command reference section
  "Data-driven backgrounds" in `core-stats-commands.md` (Contents item 37). Tests:
  `tests/skills/hep_statistics/test_data_driven_background.py` and
  `tests/skills/hep_statistics/test_data_driven_background_study.py`. Review r1: the interval endpoint search is a
  true Illinois regula falsi with a convergence flag, every endpoint is re-checked against z^2 (else `fit-converged`
  fails), ABCD starts are feasible at negative mu, the ON/OFF background is profiled in closed form, nuisance minima
  on lambda = 0 of an empty region are valid (`boundary-minimum`), `transfer --n-cr 0` routes like `on-off`, a
  non-positive two-sideband estimate on the low-count route is refused (`routable-transfer`, exit 1), and a weighted
  kappa region with sumw != 0 and sumw2 = 0 is rejected. Review r2: a profile grid post-check (13 points over the
  interval and beyond its ends; a point below the minimum restarts the minimization, else `fit-converged` fails) and
  a multi-start in the matrix-method efficiencies (a small-t basin had given a wrong `ok`), lambda_on = 0 exactly on
  the ON/OFF boundary root (n_on = 0 with an uncertain alpha no longer fails), `boundary-minimum` also for on-off,
  `transfer` warns below 10 control counts (`control-counts`) and on an opposite-sign two-sideband extrapolation
  (`sideband-extrapolation`, its excess variance folded into alpha's width), marks the Gaussian signal not valid
  when routed, and a refused route no longer records a method switch.
- hep-statistics MOD-1 (finite MC statistics and weighted data). New `core/stats/template_fit.py` subcommands
  `eff-fit` and `eff-toys`: the Argüelles-Schneider-Yuan effective likelihood (JHEP 06 (2019) 030) as the
  MC-statistics term of a template fit, with declared `mc_rules` for template bins with net weight <= 0 (rejected by
  default, or merged; never truncated), mixed-sign bins (rejected by default, or a declared moment match, warned) and
  bins without MC (alpha = 1, beta = 1 / wbar by default, or merged), event-level templates, the Poisson-bootstrap
  MC-statistical error of the naive yields (`--mc-bootstrap`, the `poisson_bootstrap.py` weight scheme) and toys with
  the MC redrawn as scaled Poisson counts or bootstrap replicas. New `adapters/unbinned-fit/assets/unbinned_fit.py`
  subcommand `weighted-fit`: per-event known weights (sandwich covariance) or sWeights computed from per-event
  discriminant densities (the asymptotic stacked-equation covariance, the general form of `sweighted_fit.py`); the
  model-spec adapter `unbinned-gauss-exp` reads an optional weight block `w`. New tool contracts
  `contracts/tool_contracts/template_fit.json` (operations `eff-fit`, `eff-toys`) and `unbinned_fit.json`
  (`weighted-fit`), each with applicability declarations; `tools/build_applicability_table.py` also reads contracts
  whose entry is under `adapters/unbinned-fit/`, and `core/stats/applicability_table.json` is regenerated. Additive
  output change of existing operations (Q6): `likelihood_limits.py` `shape-limit`, `contour` and `shape-significance`
  gain the warn condition `bb-lite-mc-statistics` (a bin with fewer than 10 equivalent MC events `(b / mc_stat)^2`, a
  `[Proposal]` threshold): only inputs that give `mc_stat` get the ledger item and, below the threshold, a warning;
  numbers and exit codes are unchanged. `template_fit.py` exits 3 when an `eff-*` declaration is missing; the other
  subcommands are unchanged. References: `nuisance-modeling.md` MC statistics, `likelihood-fitting.md` weighted
  unbinned fits, `core-stats-commands.md` section 37 (linking hep-measurement's `weights-normalization.md` for negative
  weights). New tests: `tests/core/test_effective_likelihood.py`, `tests/adapters/test_unbinned_weighted.py`; study
  files under `docs/dev/hep-statistics-plan/studies/MOD-1/` (development record). Study result (VALIDATION
  HEPSTATS-MOD1): fail on the POI-variance family; with fixed-size MC fully inside the fit range, the effective and
  the full Barlow-Beeston likelihoods overstate the signal-yield variance by about 35% at k = 0.5 (conservative:
  coverage 0.75), so the capability stays demonstrated-on-synthetic-data. `eff-toys` (review): yields on their bound
  are counted (`boundary_fits`) and left out of the pulls (`pulls_used`), with the warn condition `boundary-fits`.
- hep-statistics SEL-5: new subcommands `variation` and `variation-bootstrap` of
  `skills/hep-statistics/scripts/cutflow_stats.py` (systematic uncertainties from cut variations). `variation` tests
  whether a result's shift under a cut variation is statistical: Barlow's subset test (sigma_diff^2 = sigma_sub^2 -
  sigma_full^2 for nested selections, for the data and for a simulation-derived correction that changes with the cut,
  never with an absolute value), the ordinary difference error for disjoint selections, the UNC-2 Poisson-bootstrap
  correlation for overlaps, and one generalized-least-squares trend test over a scan of three or more cut values. A
  shift is listed as systematic only when the decisive test is significant (level 0.05 `[Proposal]`, an overridable
  threshold of the condition `shift-consistent-with-statistics`) or a physics reason is given; the reasons are in the
  ledger (`systematic-listing`). When a precondition fails (inefficient estimator, dependent complement,
  sigma_sub <= sigma_full, unknown overlap correlation) the run routes to `variation-bootstrap`, which uses paired
  Poisson-bootstrap replicas from the input or from the `cutflow/1` event tables, and is `incomplete` (exit 3)
  without them. Input: a results document (`--variations`) or a `cutflow/1` document with a data and an mc sample
  (efficiency-corrected yields). Tool contract `contracts/tool_contracts/cutflow_stats.json`: two new operations with
  applicability declarations (the three existing operations and their outputs are unchanged);
  `core/stats/applicability_table.json` regenerated. New files: `tests/skills/hep_statistics/test_cutflow_variation.py`,
  `docs/dev/hep-statistics-plan/studies/SEL-5/variation_null.prereg.json` and `variation_null.py` (development
  records). References: `cutflow-statistics.md` (section Cut variations), `core-stats-commands.md` (section 37).
  hep-measurement `systematics.md`: the existing sentence giving Barlow's approximation as
  `sigma_diff^2 ~ |sigma_var^2 - sigma_nom^2|` is rewritten to the subset form `sigma_sub^2 - sigma_full^2` with its
  preconditions and without the absolute value (Poisson bootstrap otherwise), and a paragraph links the new section.
  `variation-bootstrap` rejects (exit 2) replica sets whose means lie more than 5 replica standard deviations
  (`[Proposal]`) from the results (`replicas-are-results`: replicas must be recomputed result values, not replicas of a
  correction factor); a part (data or simulation replicas) with fewer than 10 replicas (`[Proposal]`) is left out of that check, warned,
  and the other part is still checked; `bootstrap-replicates` warns on the smaller of the two replica counts. Undefined
  simulation replicas are counted in `replicas-defined`. An override of the significance level outside (0, 1) is
  rejected (exit 2).

- hep-statistics T2-F1 (correction to its N_eff entry, review r2 C1): in released versions pdf_reweighting.py has no
  default N_eff check, so the overflow showed N_eff = Infinity and silenced only the user's `--min-neff` warning; the
  default N_eff < 10 warning and its `effective-replicas` ledger items are new in hep-statistics T2 (unreleased).
  Advisory SFA-2026-080 and the ledger entry PDF-REWEIGHTING-NEFF-OVERFLOW are worded accordingly.
- hep-statistics MOD-2 (handling of systematic templates): new `skills/hep-statistics/scripts/syst_templates.py`
  (standard library; operations `fit`, `positivity`, `smooth`, `symmetrize`, `prune`, `decorrelate`, `morph`) with the
  tool contract `contracts/tool_contracts/syst_templates.json` (1.2.0; applicability on every operation, regenerated
  into `core/stats/applicability_table.json`). The template set is a `shape-limit` input, and changed sets are printed
  as `shape_input` for `shape-limit` and `model_adapters.shape_spec`. Every shape and hi/lo nuisance must declare its
  interpolation code. Expected yields are guarded at every evaluated fit point (the total mu s + b, every
  normalization factor and, stricter, each sample; a non-positive yield fails, never clipped). `positivity` gives the
  safe box to declare as a bound (`--nuisance-bound`, ledgered). `smooth` keeps the raw templates when the smoothing
  removes a real shape and fails a smoothed content <= 0. `symmetrize` refuses averaging a one-sided or a
  same-direction variation, applies the two-point rules and fails a mirrored content <= 0. `prune` decides by Asimov
  impact and keeps the full set when the POI moves. `decorrelate` reads `systematics[].era_correlation` (eras only; no
  new field) and gives alternatives and a rho scan. `morph` does vertical, horizontal, moment and quadratic (EFT,
  `eft_scan.py` input) morphing with leave-one-out closure. Each treatment reports the POI result with and without it.
  Guidance: `references/nuisance-modeling.md`; commands: `references/core-stats-commands.md` section 32. Tests:
  `tests/skills/hep_statistics/test_syst_templates.py`, `tests/skills/hep_statistics/test_syst_templates_study.py`,
  `tests/core/metamorphic_cases_mod2.py`. Study (development record, source repository only):
  `docs/dev/hep-statistics-plan/studies/MOD-2/`. New files only; `likelihood_limits.py` and every existing tool are
  unchanged (the `shape-limit` default path is untouched).

- hep-statistics MOD-2 (study result): the preregistered coverage study `template_coverage` (development record)
  passes: mu_hat +- sigma_mu covers 0.680 (declared two-era scheme), 0.682 (pruned set), 0.658 (smoothed) and 0.658
  (raw) at 68.27% CL against 0.6527, 2400 toys (VALIDATION HEPSTATS-MOD2); the capability-matrix grade of the
  systematic-templates row is tested. Caveat: the one-sidedness checks of `symmetrize` are global; a variation
  one-sided bin by bin needs `one-sided` or the raw templates.

- hep-statistics CMB-2 (study result): the preregistered coverage study `gate_family` (development record) passes:
  full-rank inversion passes all 55 per-bin and joint tests over 5 truths at 2,400 toys per truth, and the negative
  control (Tikhonov 0.1) fails; the capability-matrix grade of the unfolding coverage gate is now tested (VALIDATION
  HEPSTATS-CMB-2-GATE). `unfolding.md` (review r1): fully Bayesian and unbinned unfolding need the same gate rule with
  their own outer toys; `unfolding_coverage_gate.py` does not support them.
- hep-statistics CMB-2 (unfolding coverage gate): new skill script `skills/hep-statistics/scripts/unfolding_coverage_gate.py` (standard library) with tool contract `contracts/tool_contracts/unfolding_coverage_gate.json`
  (1.2.0; applicability on every operation; `core/stats/applicability_table.json` regenerated). `plan` gives the toy
  count of the gate (m = (bins + 1) x truths tests; N >= z^2_{1-alpha/m} C (1 - C) / delta^2 and N >= C (1 - C) /
  0.01^2); `gate` runs the outer-toy coverage of `unfolding_diagnostics.py outer-coverage` at every truth of a family
  declared in advance (at least 3 `[Proposal]`) and fails the run (status `failed`, exit 1) when a per-bin or joint
  coverage point estimate is below nominal - delta (delta = min(0.03, 0.3 (1 - C)) `[Proposal]`); every test passing
  with fewer toys than required is `incomplete` (exit 3); one-sided Clopper-Pearson upper bounds are reported as
  information. Procedure options: Tikhonov or TSVD, strength chosen per toy (GCV, LOO-CV, L-curve corner) or fixed,
  undersmoothing, and iterated bias-corrected intervals; the joint Delta chi^2 test has a declared inverse or
  pseudo-inverse (declared rank) rule. `choose` picks the strongest setting that passes and verifies it on independent
  toys. The output's `coverage_report` fulfils the `coverage-report` obligation of the R8 `regularization` extension
  point. New test module `tests/skills/hep_statistics/test_unfolding_coverage_gate.py`; references `unfolding.md`
  (coverage gate; fully Bayesian and unbinned unfolding evaluated, not included), `core-stats-commands.md` (section
  25), `skill-scripts.md`, `applicability.md`, `extension-points.md`; capability matrix and map (item CMB-2 on
  `unfolding`). Existing tools are unchanged.
- hep-statistics UNC-5 (Fisher forecasts and experiment design): new skill script
  `skills/hep-statistics/scripts/fisher_forecast.py` (`forecast --spec SPEC [--poi] [--k] [--toys --seed]
  [--tau-approx] [--applicability]`, needs NumPy): the Fisher matrix at theta0 of a linear-Gaussian, Jacobian
  (Gaussian or Poisson) or model-spec/1 (builtins binned-poisson and gaussian-chi2/<family>, on their Asimov data)
  spec, Sigma = F^-1, marginal and conditional errors, correlations, degenerate directions, information gain against a
  prior box, `expected_relative_uncertainty` of a parameter of interest and projections to k times the exposure (data
  information times k; constraints, priors and a declared `covariance_fixed` stay; for every Gaussian form the given
  covariance is the total at k = 1 and `covariance_fixed` the part of it that stays, so at k the covariance is
  (C - C_fixed) / k + C_fixed). Every output is labeled
  `projection` (result_artifact.py carries it; the publication gate fails it). Nonlinear models: the new condition
  `asimov-quadratic` (Asimov -ln L at theta0 +- 1 sigma along the eigen-directions against 0.5, threshold 0.1
  [Proposal], on_fail calibrate) leaves the run incomplete (exit 3) until `--toys` compares the forecast errors with
  the toy spreads by the R1 approximation rule (tau 0.1 [Proposal]); where the toys disagree, the reported
  `forecast_errors` are the toy spreads. Toy fits run in error units (u = x / sigma, not centred, bounds mapped back
  exactly; refit in parameter units when that fails) and start one error inside a lower or upper bound that theta0 is on or
  near; a fit failing on a bound counts only when the refit on the bound is not higher and the KKT derivative in
  error units, the bound shifted to 0, holds. A toy fit counts only when its minimum is resolved above the rounding
  of -ln L; from about 1e7 total counts over all bins with the estimate near 0, some toys fail and `--toys` reports
  `failed`; above about 4e9 in |-ln L| (about 2.5e8 total counts) most toys fail. New tool contract `contracts/tool_contracts/fisher_forecast.json` (1.2.0,
  method `fisher-forecast`; `core/stats/applicability_table.json` regenerated) and new helper `core/stats/fisher.py`
  (needs NumPy), which now holds the Fisher screen of `degeneracy.py` (`degeneracy.fisher_screen` calls
  `fisher.eigen_screen`, unchanged output, so `covariance_fit.py` and `propagation_fit.py` are unchanged) and the
  identifiability measures of `core/simcal/identify.py` (`identify.measures` calls `fisher.correlation_measures`,
  unchanged output); `project_uncertainty.py` is unchanged. hep-detector's design evaluation reads the forecast
  through `result_artifact.py --label asimov` and `design_estimates.py precision-from-result` (one bullet in
  `system-design-workflow.md`). New tests `tests/skills/hep_statistics/test_fisher_forecast.py`; pre-registered study
  `docs/dev/hep-statistics-plan/studies/UNC-5/fisher_toys.py`, preregistered in `fisher_toys3.prereg.json` (superseding
  `fisher_toys.prereg.json` and `fisher_toys2.prereg.json`; development record, source repository only): pass, 10,000
  toys per setting, all 5 tested rows hold and all 4 negative controls rejected (VALIDATION HEPSTATS-UNC5); grade
  tested. References: `core-stats-commands.md` section "Fisher forecasts", lines in
  `skill-scripts.md`, `applicability.md` and the skill README.

- hep-statistics SEL-3 (correlations between cuts and factorization): new script
  `skills/hep-statistics/scripts/cutflow_factorization.py` (needs NumPy and SciPy) on the event table of a `cutflow/1`
  sample, with four subcommands: `n-minus-one` (the efficiency of each cut after all the others, with the SEL-1
  intervals of `efficiency.py`), `factorization` (for pairs of cuts: the correction factor C = eps_AB / (eps_A eps_B)
  with its delta-method uncertainty, always reported; odds ratio with the exact conditional interval; two-sided Fisher
  exact test, or a Wald test for weighted events; Holm correction over several pairs by default, through
  `core/stats/multiplicity.py`), `bootstrap` (event-level Poisson bootstrap; signed weights and small effective
  samples route to it) and `overlap` (covariance and correlation of overlapping-region yields from the event flags, for
  a Poisson or fixed initial count). New tool contract `contracts/tool_contracts/cutflow_factorization.json` (1.2.0;
  no contracts version change) with an applicability block per operation (regenerated
  `core/stats/applicability_table.json`; a capability row and four rows in the Applicability declarations table of
  `docs/capability-matrix.md`). Tests `tests/skills/hep_statistics/test_cutflow_factorization.py` and the metamorphic
  case module `tests/core/metamorphic_cases_sel3.py` (registered in `tests/core/metamorphic.py`); pre-registration
  `docs/dev/hep-statistics-plan/studies/SEL-3/factorization-acceptance.prereg.json` (development record). Documented
  in a new section "Cut correlations and factorization" of `core-stats-commands.md`, with lines in `skill-scripts.md`,
  `applicability.md` and the hep-statistics README; hep-measurement `correction-chain.md` gains a paragraph linking it.
  The spec placed this as subcommand `factorization` of `cutflow_stats.py` (SEL-2); it is a script of its own because
  both packages ran in parallel. A pair whose correction factor is not defined fails on every route (unweighted,
  weighted, and the bootstrap reached by weighted events) and reports no test or decision; the multiple-testing
  correction runs over the defined pairs only; signed-weight N-1 estimates outside [0, 1] or outside their
  interval are warned about; steps without a flag column cannot be cuts or overlap regions; `--n-boot` below 100 is always rejected. The
  capability map lists SEL-3 under measurement design.

- hep-statistics SEL-2 (cutflow efficiencies and their uncertainties): new script
  `skills/hep-statistics/scripts/cutflow_stats.py` (needs NumPy and SciPy) on `cutflow/1` documents read through
  `contracts/cutflow.py`: `efficiency` (conditional and cumulative efficiencies of every step with the SEL-1 intervals,
  effective counts for non-negative weights, normal intervals with a warning for signed weights; covariance of the
  cumulative and conditional efficiencies by the delta method from the event table, `sumw2` of nested steps or the
  declared weight products, multinomial for unit weights; yield covariance for a fixed or Poisson initial count; the
  telescoping consistency check; per-bin tables; null with a reason after a zero count and for masked or missing
  entries; covariance entries that cannot be derived are null and the run is `incomplete`, exit 3),
  `efficiency-toys` (multinomial toys conditional on every step defined; `efficiency` routes there when a step may be
  undefined) and `efficiency-bootstrap` (Poisson bootstrap of the event table; routed to at a small effective sample
  size). New tool contract `contracts/tool_contracts/cutflow_stats.json` (1.2.0, three operations with applicability
  declarations; `core/stats/applicability_table.json` regenerated). New reference
  `skills/hep-statistics/references/cutflow-statistics.md` (with the counterexample of cumulative errors added in
  quadrature as if independent); new section in `core-stats-commands.md`, entries in `skill-scripts.md`,
  `applicability.md`, the hep-statistics README, the capability matrix (one capability row, three applicability
  rows) and map. Tests: `tests/skills/hep_statistics/test_cutflow_stats.py`, `tests/core/metamorphic_cases_sel2.py`
  (statistical part of the adjacent-cut swap), the efficiency half of `CutflowProperties` in
  `tests/core/test_properties.py` (replacing its placeholder). Study preregistrations
  `docs/dev/hep-statistics-plan/studies/SEL-2/` (development records).
- hep-statistics SEL-2, review r1: `cutflow_stats.py` gives the normal interval (warned, new condition
  `effective-count-interval`) where a weighted efficiency is above 1 or a weight change lies between its two steps
  (before: inverted or NaN binomial intervals with exit 0); prints strict JSON only (a non-finite number is exit 1,
  failed); a signed parent sum of 0 is null with a reason; toys whose cells cannot be formed without the event table
  make the run incomplete (exit 3, `toy-cells-unavailable`; before: exit 2), and the cells read the disjointness
  declaration at the lowest common ancestor; new condition `covariance-inputs-complete` names a missing covariance in
  the ledger; zero plug-in variances at eps = 0 or 1 are listed in `zero_variance` and warned. The capability row is
  graded demonstrated-on-synthetic-data until the covariance toy study passes.
- hep-statistics SEL-2, review r2: inside [0, 1] a weighted efficiency with a weight change between its steps keeps
  the effective-count interval (the r1 normal interval covered 0.87 instead of 0.95 near the boundary); only an
  efficiency above 1 gets the normal interval, and the `effective-count-interval` warning and the reference state
  that both undercover when few events fail. Toys blocked by a masked or missing step fail
  `covariance-inputs-complete` with the reason; zero variances are detected to rounding, and rows with a
  normal-approximation interval are listed as having no interval there (`no_interval_steps`).
- hep-statistics SEL-2, review r3: an effective-count interval whose variance is zero only to rounding (a constant
  scale factor after a cut everything passes) uses Kish's n_eff instead of a zero-width interval. The
  `effective-count-interval` warning and the reference name the driver of undercoverage as the effective number of
  failures n_eff (1 - eps), which an upward scale factor makes small even when many events fail, with the toy
  coverages 0.917 at 95% (scale factor 1.1, cut efficiency 0.9, about 5000 events) and 0.78 (truth 0.9975, estimates
  on both sides of 1); both covered about 0.94 with the r1 fix's normal interval.
- hep-statistics SEL-2: the preregistered covariance toy study of `cutflow_stats.py` passed (500000 toys per
  setting, unit and weighted chains; VALIDATION HEPSTATS-SEL2-COVARIANCE-TOYS); the capability row is graded tested.
- hep-statistics SEL-4 (statistics of cut optimization): new script `skills/hep-statistics/scripts/cutflow_optimize.py`
  (needs NumPy) on `cutflow/1` documents read through `contracts/cutflow.py`: `scan` (s/sqrt(b), s/sqrt(s+b), the
  Asimov significance with an optional relative background uncertainty, the Punzi figure and the median expected CLs
  limit of every candidate step with MC errors; the best candidate, optional smoothing, the plateau; a same-sample
  choice among two or more candidates prints `optimization_label: optimization-biased`), `scan-s-over-sqrt-b` (routed
  in-process to `scan` with the Asimov significance when the smallest b over the candidates is below 10 or the largest
  s/b above 0.1, both [Proposal]), `holdout` (K-fold cross-validation or one held-out fold, folds by sha256 of the
  event keys) and `calibrate` (Poisson bootstrap of the event tables with the optimization inside every replicate: the
  optimization bias and the location of the optimum). New tool contract `contracts/tool_contracts/cutflow_optimize.json`
  (1.2.0, four operations with applicability declarations; `core/stats/applicability_table.json` regenerated). New
  advisory blinding check `core/blinding/optimization.py` (`check_optimization_inputs`; hep-computing steward,
  coordination pre-approved for SEL-4): data read in a step the cutflow masks as blinded or the project policy lists
  is refused (exit 1). Visible output change (additive): `result_artifact.py` now turns a CLI's
  `optimization_label: optimization-biased` into the artifact label (as `component_label`). New section "Cut
  optimization" in `core-stats-commands.md`; entries in `skill-scripts.md`, `applicability.md`, the hep-statistics
  README, `core/blinding/README.md`, `core/OWNERS.json`, a link from hep-measurement's `analysis-design.md`, the
  capability matrix (one capability row, four applicability rows) and map. Tests:
  `tests/skills/hep_statistics/test_cutflow_optimize.py`. Study `docs/dev/hep-statistics-plan/studies/SEL-4/`
  (development records).
- hep-statistics SEL-4, review fixes before release: `cutflow_optimize.py calibrate` is an approximate,
  under-correcting bootstrap correction (the plain bootstrap optimism; for Z_A it includes the plug-in bias) and its
  output is no longer accepted as `optimization-bias` evidence; only a `holdout` output of the same `cutflow_id` and
  candidates lifts `optimization-biased`, and any other evidence for it is rejected (exit 2). The blinding check
  (`core/blinding/optimization.py`) no longer treats a project policy as judging steps it does not name (observable
  IDs and `regions` are not matched to steps): such data stay unjudged (warned) instead of passing. Unreadable event
  tables and `punzi` with no signal at the denominator are incomplete (exit 3) instead of a traceback with exit 1, and
  an internal error exits 3. The signal-efficiency and Punzi MC errors use the binomial form (new output fields
  `signal_efficiency_mc_error`, `signal_efficiency_error_form`; `fold_keys`, `bias_estimator`).
- hep-statistics SEL-4, second review: `optimization-bias` evidence must be a completed holdout (status ok, a
  held-out figure) of the same cutflow document (sha256), candidates and choice procedure (figure of merit,
  `--sigma-b-rel`, `--punzi-a`, best choice without smoothing, denominator, samples), else exit 2 (a guard against
  mistakes, not forgery); the binomial efficiency error is used only where the denominator is an ancestor of the
  candidate and no `weight_change` is declared on the path; `blinding_check` and the `optimization-samples` evidence
  report `policy_unmatched`, `regions_not_evaluated` and `not_checked`; an internal error prints its traceback to
  stderr.
- hep-statistics SEL-4, third review: a holdout of a single candidate is never `optimization-bias` evidence, and no
  evidence is accepted with `--optimized-elsewhere` (exit 2; the label stays); `holdout` and `calibrate` reject
  `--smooth` and `--choose plateau` (they repeat the best choice without smoothing). The scans that always keep
  `optimization-biased` are listed in `core-stats-commands.md` section 25.
- hep-statistics SEL-6 (cutflow comparison and synchronization): new script
  `skills/hep-statistics/scripts/cutflow_compare.py` (standard library only) on `cutflow/1` documents read through
  `contracts/cutflow.py`, one or two documents, steps matched by name: `stepwise` (data versus simulation: conditional
  efficiencies, never cumulative yields; Fisher's exact test for unit or constant weights, otherwise a normal test with
  delta-method variances from `sumw2`, declared weight products or the event table; Holm or Bonferroni over the
  steps; routes to `paired` only for samples of the same kind sharing at least half of both tables' events, 0.5
  `[Proposal]`, overridable with a justification; data and simulation are never paired automatically, keys shared
  without a route are warned, and same-kind samples with mostly equal keys are paired unless overridden),
  `cumulative` (always routes to `stepwise`), `paired`
  (exact McNemar per step among the events passing the reference step in both), `sync` (two frameworks on the same
  events: discordant events b + c per step against a pre-registered tolerance, listed by key; exact McNemar printed as
  a secondary pass-rate check; routes to `sync-counts` without event tables), `sync-counts` (|n_A - n_B| against the
  tolerance, no statistical errors, warned as a lower bound) and `published` (a recast against a published cutflow:
  |eps_rec - eps_pub| <= tau eps_pub + z_{1-alpha/(2m)} sigma with a pre-registered tau). Exit 0 also for a failed
  sync or a disagreeing comparison (the verdict is in the output); 2 rejected input; 3 incomplete (also a
  `published` run with no comparable step). New tool contract
  `contracts/tool_contracts/cutflow_compare.json` (1.2.0, six operations with applicability declarations;
  `core/stats/applicability_table.json` regenerated). New example `examples/recasting/published_cutflow.json`
  (synthetic published-style cutflow and its recast, compared at tau = 0.2). New section in `core-stats-commands.md`;
  entries in `skill-scripts.md`, `applicability.md`, the hep-statistics README, the capability matrix (one capability
  row, six applicability rows) and map; a link from hep-theory's `recasting-toolchain.md`. Tests:
  `tests/skills/hep_statistics/test_cutflow_compare.py`. Study preregistration
  `docs/dev/hep-statistics-plan/studies/SEL-6/coverage.prereg.json` (development record).
- hep-statistics T2-F1 (four-part tests of six Step 0 default tools; user decisions D1-D4 of 2026-12-10): new test
  modules `tests/core/test_four_part_t2f1.py` and `tests/core/test_four_part_t2f1_toys.py` (thresholds registered before
  the first run) give `poisson_diagnostics.py cls-limit` (exact coverage, also with `--sigma-b`: minimum 0.963 on the
  registered grid), `combine_measurements.py`, `pdf_reweighting.py` (Giele-Keller form), `statistical_toys.py
  ratio-cov` and `unfold-scan` (independent recursion oracle, Adye spread) and `project_uncertainty.py` (bias of the
  projection) Capabilities rows graded tested-in-declared-environment; the capability matrix lists 14 of the 26 Step 0
  tools as robust. Fixes: `pdf_reweighting.py` reported N_eff = inf instead of about 1 when a weight was subnormal
  (for example one replica holding all but 4e-6 of the weight), so the effective-replicas warning did not fire; and
  `result_artifact.py` now accepts the status "combined" of `combine_measurements.py` as ok (it refused it with exit 2;
  "refused" still writes nothing). VALIDATION HEPSTATS-T2-F1.
- hep-statistics T2-F1 (review rework): the `pdf_reweighting.py` N_eff fix is registered as sci-fix
  PDF-REWEIGHTING-NEFF-OVERFLOW (S2, C2, D2) with advisory `docs/evidence/advisories/SFA-2026-080.json` (affected from
  0.36.0): a weight below N / 1.8e308 made N_eff inf, so the effective-replicas warning did not fire and the
  reweighting reported ok. Oracle test `PdfNeffEntropyOracle` in `tests/core/test_four_part_t2f1.py` (N_eff = exp of
  scipy.stats.entropy of the normalized weights, 603 weight vectors, seed 202650051; before the fix 179 of them gave
  inf). The "combined" status that `result_artifact.py` now reads as ok is also the success status of
  `combine_asymmetric.py`, whose outputs are therefore written as ok results too (they were refused); such an artifact
  has no assumption ledger, so the publication gate holds it unresolved (gate.ledger_missing); test
  `CombineAsymmetricStatus`. One registered assertion of the combination coverage test was corrected after the first
  run without changing a threshold, toy count or seed: the binomial-error clause is now checked at the nominal
  C = 0.6827, as the registered derivation of N = 2167 states, not at the measured coverage. VALIDATION
  HEPSTATS-T2-F1-SCIFIX.
- hep-statistics R10b (shared cutflow format `cutflow/1`; contracts 3.34.0, minor; design R10a, confirmed
  2026-12-07): new schema `contracts/schemas/cutflow.json` and reader/validator `contracts/cutflow.py`
  (`validate FILE [--tol-factor K] [--applicability FILE]`, rules CF-01 to CF-15: a step whose unweighted count rises,
  a weighted sample without `sumw2` (incomplete, exit 3; never assumed equal to `sumw`) and an undeclared weight change
  that raises `sumw2` or a sign component are caught; an event table catches every undeclared change). Tool contract
  `contracts/tool_contracts/cutflow.json` with three warn-only applicability conditions (method `cutflow-consistency`:
  `sum-rule-resolution`, `weight-change-detectable`, `sumw2-swap-detectable`); `tools/build_applicability_table.py`
  now also takes `contracts/cutflow.py`, and `core/stats/applicability_table.json` is regenerated. New example
  `skills/hep-measurement/assets/cutflow.synthetic.json` with `cutflow.synthetic.events.csv` (10,000 synthetic events).
  `make_yield_table.py` gains `--cutflow FILE` (exclusive with `--input`, which is unchanged) and `--step NAME`;
  in cutflow mode it adds a Label column, prints masked entries as `masked (blinded)`, adds only mc samples with
  `--totals`, exits 2 for a rejected and 3 for an incomplete cutflow (a new exit code of this script, cutflow mode
  only). `CONTRACTS_VERSION` and `contracts/vocab/core.json` 3.34.0, current fixtures, templates and the profile
  `make_artifacts.py` constants moved with it; no artifact type, vocabulary term or capability changes. New tests
  `tests/contracts/test_cutflow.py`, `tests/contracts/cutflow_fixtures.py`, `tests/core/metamorphic_cases_r10b.py`;
  `CutflowProperties` in `tests/core/test_properties.py` now runs the cutflow count property (its efficiency half waits
  for SEL-2). References: `core-stats-commands.md` section "Cutflow format `cutflow/1`", one sentence in
  hep-measurement `weights-normalization.md`.

- hep-statistics UNC-3 (uncertainty breakdown and reporting, spec Part B section 6.5): new skill script
  `skills/hep-statistics/scripts/uncertainty_breakdown.py` (standard library) on any model-spec model, the general,
  pyhf-free version of `pyhf_nuisance_diagnostics.py`. `impacts`: pre- and post-fit impacts by refit (up and down
  separate, signs kept), the linear Hessian value beside each (labeled `impacts_hessian_approximation`, never ranked),
  the ranking and pull-plot data; pre-fit centres and widths from a builtin card or `--prefit`. `breakdown --groups`:
  freeze-one and sequential components (both orders) with groups frozen at post-fit `theta_hat`, the statistical
  component (`--stat-definition frozen-at-postfit` or `stat-only-fit`, `--stat-free`), the total systematic, the
  closure (reported, never adjusted; a negative squared difference gives a null component with the raw value and a
  warning, never a clipped 0), `--sigma-method hessian` or `profile`, and `artifact_uncertainty_breakdown` in the
  shape of the `uncertainty_breakdown` field of `ext_statistical_result`. New tool contract
  `contracts/tool_contracts/uncertainty_breakdown.json` (1.2.0; operations `impacts`, `breakdown` with applicability
  blocks; `breakdown-closure` warns above a [Proposal] 0.05 of `|sqrt(sum of squares) / sigma_total - 1|`),
  `core/stats/applicability_table.json` regenerated. `result_artifact.py` now also copies a tool's
  `artifact_uncertainty_breakdown` into `extension.uncertainty_breakdown` (additive; outputs without that key are
  unchanged). Guidance appended to "Post-fit nuisance diagnostics" in `nuisance-modeling.md`; lines in
  `skill-scripts.md`, `applicability.md` and the skill README (fifty-two helpers); capability-matrix rows and the
  capability map item UNC-3. New tests `tests/skills/hep_statistics/test_uncertainty_breakdown.py` and
  `test_uncertainty_breakdown_pyhf.py`. Spec deviation (agreed by the user 2026-12-10): agreement with the pyhf version
  is checked through a stand-in pyhf module that drives `pyhf_nuisance_diagnostics.diagnostics()` on the same card
  (largest difference 2.3e-5 sigma_total on the test card; tolerance 1e-3 sigma_total); the test against real pyhf
  runs only where pyhf is installed and skips here. Review r1 additions: a refit (impact shift or statistics-only fit)
  that stops on a bound interior in the global fit gives a null impact or width (refit status `at-bound`, the cut-off
  value kept beside it) and the new warn condition `refits-interior` on both operations; the Poisson pre-fit width is
  `w sqrt(aux)` (the curvature width at the auxiliary datum); a failed global fit with a parameter on a bound is
  attributed to `fit-converged`, not `boundary-minimum`.

- hep-statistics R3a (simulator-inference engine, Part B section 4 R3): new `core/simcal/engine.py` puts the
  simulator-inference engine behind its final interface. The simcal scripts now reach the components design,
  emulator, likelihood, fit, closure and pooling through it (same modules, no change in behaviour). The response models
  of `propagation_fit.py` (tensor and total-degree Chebyshev, provider) and its F1C quadratic response-surface helpers
  moved into the engine verbatim; `propagation_fit.py` keeps thin subclasses with its own refusals, messages and
  records, and a FORK-versus-HEAD check found every component, validation, error component, Cholesky factor and record
  bit-identical (27 synthetic cases). `RESPONSE_MODELS` lists each response model (kriging, tensor-chebyshev,
  total-degree-chebyshev, direct, quadratic-response-surface, emulator-pbar) with the way its error enters the
  likelihood. New operation `engine.py check` fits a total-degree response model to a design table, checks it on
  held-out points and prints the error component to add to the data covariance (P10). It declares applicability in the
  new tool contract `contracts/tool_contracts/simcal_engine.json`: design-size, held-out-points and inside-box reject,
  held-out-fraction warns below 0.2, response-within-tolerance refuses above 0.02 sigma. `tools/build_applicability_table.py`
  now also tables entries under `core/simcal/`, and `core/stats/applicability_table.json` is regenerated.
  `core/OWNERS.json` lists the engine (pre-approved Q2). Tests: `tests/core/test_simcal_engine.py`.

- hep-statistics R9 (Python API and format interoperability): new package
  `skills/hep-statistics/scripts/hep_statistics/` (`__init__.py`, `api.py`, `formats.py`, `root_objects.py`) and
  reference `skills/hep-statistics/references/python-api.md` (a row appended to the "Choosing a tool" table of
  `core-stats-guide.md`; README references count twenty-two). `hep_statistics.api` has one entry point per Step 0
  default tool (the 26 of the frozen R4 list, plus the Default-column tools added since: `efficiency.py interval`,
  T2's re-pointed efficiency default, `bayes_diagnostics.py posterior`, `model_comparison.py lrt`) and `roofit_result`; each runs the tool's CLI entry in the calling process (fresh plugin modules, caller's restored) and
  returns the exit code and the exact stdout bytes, so API and CLI outputs are bit-identical (checked for every entry
  point, refusals, usage errors and missing dependencies included). `hep_statistics.formats` is one front end to the
  existing readers (dataset-record, which the HEPData adapter and `import_published_table.py` write;
  `build_covariance.py import-matrix` in process) with a registry of every format reader of the plugin and its owner;
  `hep_statistics.root_objects` adds the missing TGraphAsymmErrors and TMatrixDSym readers (PyROOT, else uproot;
  low and high errors and the axis titles kept; the packed upper triangle a TMatrixDSym file stores is expanded, any
  other element count is refused, and an in-memory matrix whose triangles differ is refused). Asymmetric errors are
  never symmetrized: a `(+)`/`(-)` pair is listed in `asymmetric`, a lone side in `one_sided`, and
  `require_symmetric` refuses both. No other existing tool's output changes (except `build_covariance.py`, F3, the
  next entry). Tests: `tests/skills/hep_statistics/test_python_api.py`,
  `tests/skills/hep_statistics/test_format_readers.py` (round trips on committed records and published matrices;
  YAML, FITS and ROOT files skipped without PyYAML, astropy, PyROOT or uproot, with stand-in objects for the ROOT
  readers).

- hep-statistics R9 F3 (user decision 2026-12-10): `build_covariance.py dataset` and `series` refuse (exit 2,
  `rejected`) an asymmetric uncertainty in C instead of entering it as independent symmetric sources: a
  "<name> (+)" / "<name> (-)" pair of components, or one side alone marked `"gaussian": false`. Before, each side
  entered C as its own source (the lengths file had to name both sides, but nothing refused it). In `dataset`,
  `--exclude` naming both sides leaves them out of C as before, so the fit can carry the asymmetric error (excluding
  one side only is refused); `series` has no `--exclude`, so such a record needs those columns removed. Inputs
  without such components build the same matrix as before. Test: `tests/skills/hep_statistics/test_build_covariance.py`
  (`RecordDriven.test_asymmetric_pair_is_never_two_independent_sources`). Sci-fix BUILD-COVARIANCE-ASYMMETRIC-PAIR-INDEPENDENT, advisory
  `docs/evidence/advisories/SFA-2026-079.json` (affected from 0.77.0, where the dataset and series builds were
  introduced).

- hep-statistics CMB-1 (task spec Part B 6.7): new `skills/hep-statistics/scripts/combine_likelihoods.py`
  (NumPy and SciPy) with tool contract `contracts/tool_contracts/combine_likelihoods.json` (1.2.0; operations
  `combine` and `rho-scan`, each with applicability declarations; regenerated `core/stats/applicability_table.json`).
  Likelihood-level combination of measurements of one POI from Gaussian, Barlow asymmetric or tabulated likelihoods
  (profile curves, or curves in (POI, theta) with the constraint removed): every shared systematic is an exposed
  nuisance profiled once, with its unit-Gaussian constraint added once, under the declared correlation model
  nu_i = sqrt(rho) theta + sqrt(1 - rho) eta_i; interval at Delta(-ln L) = 1/2. `plan_combination` runs first. A
  curve sum of inputs with a declared correlation is refused (`curve-sum-independent`), as are undeclared or
  contradicted correlations, a constraint counted twice (`check_model_card`, `stats.duplicate_auxiliary`) and a
  duplicated input; an undeclared rho is incomplete (exit 3) unless a rho scan is attached (values in [0, 1]; every
  scan row gets the failure checks and the BLUE warning of the nominal fit); negative BLUE weights warn. `rho-scan` reports the combined value and interval at each rho and their spread. New test module
  `tests/skills/hep_statistics/test_combine_likelihoods.py`; preregistered coverage study
  `docs/dev/hep-statistics-plan/studies/CMB-1/combination_coverage.{py,prereg.json}` (development record; passed on
  Slurm, capability grade tested). Docs:
  `combinations.md` (likelihood-level combination), `core-stats-commands.md` (section 24), `skill-scripts.md`,
  `applicability.md`, README (fifty-two helpers), capability matrix rows, capability map item CMB-1. New tool, no
  change of existing behaviour.

- hep-statistics T2 (phase 3: every Step 0 default tool robust, Part B §7.2-§7.4 and §8):
  - Step 0 list: the efficiency default is now `efficiency.py interval` (the user's decision of 2026-12-10, recorded in
    the hep-statistics plan R4); `pcl_efficiency_ratio.py efficiency` stays experimental and is offered as such in
    the hep-statistics SKILL.md routing table.
  - Applicability declarations (tool contracts 1.2.0, regenerated `core/stats/applicability_table.json`) for 15
    operations: new contracts `li_ma_significance.json` (significance), `look_elsewhere.json` (brute,
    gross-vitells), `project_uncertainty.json` (projection), `tail_extrapolation.json` (extrapolate),
    `pdf_reweighting.json` (reweight), `split_consistency.json` (gaussian), `result_artifact.json` (write),
    `simcal_chain.json` (check, p4), `unfolding_diagnostics.json` (closure), `modulation_series_fit.json` (c90-fit);
    new operations `diagnose` in `bayes_diagnostics.json` and `contour`, `shape-significance` in
    `likelihood_limits.json`. Each of these takes `--applicability FILE` and prints an `assumption_ledger`
    (additive output). The conditions record what the tools already checked, so exit codes are unchanged for valid runs. The only new exit path is exit 3 when the applicability declaration is missing, which the shipped contracts never cause. In addition, `li_ma_significance.py` exits 1 if its own ensemble-consistency check fails, and `unfolding_diagnostics.py closure` maps its status to 0/1/3 instead of always 0. Neither path is reached with the shipped declarations.
  - New warnings (additive; the status is unchanged): `project_uncertainty.py` with `counting` when the scaled
    background b x k is below 10; `pdf_reweighting.py` when the effective number of replicas is below 10 without
    `--min-neff`; `split_consistency.py` when a difference covariance has a condition number above 1e10;
    `unfolding_diagnostics.py closure` when the test truth equals the model truth or the closure bias, mean pull or
    pull width is out of range; `likelihood_limits.py contour` and `shape-significance` below the asymptotic-counts
    threshold (in `shape-significance` a toy p-value from `--toys` replaces the half-chi2 one: method-switched);
    `bayes_diagnostics.py diagnose` below 4 chains; `result_artifact.py` when the CLI output has no ledger.
    `look_elsewhere.py brute` and `gross-vitells` print `status` and `assumption_ledger` (additive).
  - Fixed (found by fault injection): `likelihood_limits.py profile-cls` with a count below the background
    returned `ok` with a limit far too low and no warning when its toys could not resolve CLs at the limit. Example:
    n = 0, b = 6 to 10, sigma_b 0.1 or 1, 400 toys gave limits of 0 to 1.2; the known-background CLs limit is 3.0.
    CLs+b was 0 in the toys, so CLs read 0, or 0/0, and the scan walked toward 0. Such runs are now `incomplete`
    (exit 3, `incomplete_reasons: ["cls-undetermined"]`, a `cls_undetermined` note) when either:
    - the upper end of `observed_limit_mc_range` is not reached in the scan, or
    - (1 - cl) x CLb x toys < 1 at the limit. The new field `expected_clsb_toys_at_limit` reports this number.
    In practice the MC-range clause binds: the upper end of the CLs range needs about CLb x toys >= 90 at cl 0.95.
    Runs that were `ok` with a bounded MC range keep their result. Runs that were `ok` with an unbounded MC range
    become `incomplete`, including some close to the known-background answer:
    - default 1000 toys: n = 0 with b > 3 (at b = 3, 3 of 6 runs: those with sigma_b 0.1); n = 1, b = 5; n = 2, b = 6; n = 3, b = 8; n = 5, b = 10;
    - `--toys 100` (the allowed minimum): also n = b = 1, 3, 10 and 30; below about 200-400 toys most runs do.
    The remedy is more `--toys` (n = 0, b = 2 is ok at 1000 toys but incomplete at 400), or `poisson_diagnostics.py cls-limit` for a known
    background.
    `modulation_series_fit.py c90-fit` of a series without modulation (C = 0, t_half and Delta t undetermined)
    crashed in stage 2 (joint stage 1) or returned converged with standard errors of 1e16 days (per-bin stage 1); it
    is now not-converged (reasons `stage-1-not-converged` or `stage-1-covariance-not-positive-definite`).
  - `modulation_series_fit.py c90-fit` gains the applicability condition `stage1-joint-form` (`warn`, additive): a
    fit with `"stage1": "per-bin"` keeps its status and carries a warned ledger item. The per-bin form is outside the
    validated domain because its synthetic closure failed (Delta t bias -0.745 sigma, VALIDATION-vol2). Fixing that
    bias is left to a follow-up package. The joint form (the default) is unchanged.
  - Tests: `tests/core/test_properties_step0.py` (Hypothesis), `tests/core/metamorphic_cases_t2.py` (registered in
    `tests/core/metamorphic.py` with the new STEP0 transformations), `tests/core/test_fault_injection_step0.py`,
    `tests/core/test_applicability_step0.py` and the robust registry `tests/core/test_step0_robust.py`;
    `tests/core/test_four_part_step0.py` (the four-part set of section 7.1 for `simcal_chain.py` check and p4 and
    `unfolding_diagnostics.py closure`). `docs/capability-matrix.md` gains:
    - seven Capabilities rows graded tested-in-declared-environment, each naming its contract:
      - simcal stage-graph checks and the unfolding closure diagnostic;
      - from the four-part audit of committed evidence: `poisson_diagnostics.py fc-interval`,
        `likelihood_limits.py contour`, `bayes_diagnostics.py diagnose`, `efficiency.py interval` and
        `result_artifact.py`.
      The 17 other audited tools stay `pending` as open gate-3 items in the T2 record. Among them is
      `tail_extrapolation.py`, whose default-tier coverage test has only 60 toys.
    - a preregistered rerun of the frozen T2-4 closure for `modulation_series_fit.py c90-fit`, joint form
      (development record `docs/dev/hep-statistics-plan/studies/T2/c90_closure.prereg.json`). It FAILED its
      preregistered rule: Delta t bias -0.134 sigma against |bias| <= 0.1, with 600 of 600 converged and KS p 0.106.
      c90-fit stays `pending`;
    - the section "Robust Step 0 default tools (hep-statistics T2)": 26 tools, 8 robust and 18 pending. The pending
      tools are the 17 open audit items and `modulation_series_fit.py c90-fit`, whose closure study failed;
    - 15 rows in "Applicability declarations".
    - The committed provenance of `examples/analysis-to-paper/output` gains `core/stats/__init__.py` and
      `core/stats/applicability.py` in `code_paths`, because `result_artifact.py` now imports the applicability
      module. The record and numbers.tex hashes of signal_strength.json are updated; no number changed. The stale R6 row exemption of the uncertainty projection
    was removed.

- hep-statistics INF-5 (hierarchical models and partial pooling): new script
  `skills/hep-statistics/scripts/partial_pooling.py` with tool contract
  `contracts/tool_contracts/partial_pooling.json` (1.2.0; applicability declared for `reml` and `bayes`, added to
  `core/stats/applicability_table.json`). The normal-normal model y_g ~ N(theta_g, s_g^2), theta_g ~ N(mu, tau^2)
  of a parameter shared partially across groups, on group estimates or one model-spec model per group: `reml`
  (REML tau with the KKT check of tau_hat = 0 and the `boundary-minimum` ledger item, the modified
  Hartung-Knapp-Sidik-Jonkman interval of mu as the declared correction for the uncertainty of tau_hat, the
  Q-profile interval of tau, Cochran Q and I^2, shrunken group estimates; `group_intervals` routes the group
  intervals to `bayes`; `fixed_tau` gives the complete- and no-pooling limits) and `bayes` (R8 priors and sampler,
  the INF-3 convergence conditions, exact draws of every group parameter, prior-sensitivity report). Fewer than 5
  groups warn and recommend `bayes`. New section "Hierarchical models and partial pooling" in `inference-recipes.md`;
  `skill-scripts.md` and README list the script; test `tests/skills/hep_statistics/test_partial_pooling.py`;
  preregistered study `docs/dev/hep-statistics-plan/studies/INF-5/coverage2.prereg.json` with `coverage.py`
  (development record; source repository only). `simcal_fit.py pool` is unchanged.

- hep-statistics MOD-6 (robust likelihoods and errors in variables): new `skills/hep-statistics/scripts/robust_fit.py`
  (`fit`, `eiv`, `outliers`) over the new `core/stats/robust.py`, with the tool contract
  `contracts/tool_contracts/robust_fit.json` (1.2.0; applicability on every operation, regenerated into
  `core/stats/applicability_table.json`). `fit` fits a curve to points with known errors under the chi2, Huber
  (sandwich covariance) or fixed-nu Student-t loss; robust intervals come only from toys generated with a declared
  contamination model (without them the run is incomplete, exit 3). `eiv` profiles the true x of every point (York's
  solution for a line), refuses a fitted shared error scale (Neyman-Scott) and calibrates the interval and the bias
  with toys. `outliers` reports standardized and leave-one-out residuals with Bonferroni p-values and never removes a
  point. Guidance: `references/likelihood-fitting.md` section "Robust likelihoods and errors in variables"; commands:
  `references/core-stats-commands.md` section 24. Tests: `tests/core/test_robust.py`,
  `tests/skills/hep_statistics/test_robust_fit.py`. Study (development record, source repository only):
  `docs/dev/hep-statistics-plan/studies/MOD-6/`. New files only; no existing tool changes behaviour.

- hep-statistics MOD-5 (nonparametric smooth backgrounds): new skill script
  `skills/hep-statistics/scripts/nonparametric_background.py` (`gp-fit`, `spline-fit`, `spurious-signal`, `kde`), new
  helpers `core/stats/nonparametric.py` (Gaussian-process and P-spline backgrounds relative to a log-quadratic
  reference, with the hyperparameter uncertainty propagated by a mixture over the posterior grid; the GP posterior is
  `core/simcal/vmodel_infer.py`'s; Gaussian KDE with boundary reflection, bias estimate and bootstrap covariance) and
  `core/stats/spurious_signal.py` (declared threshold, verdict, systematic; shared with the choice of background
  function), tool contract `contracts/tool_contracts/nonparametric_background.json` (1.2.0, four operations with
  applicability blocks; `core/stats/applicability_table.json` regenerated), reference
  `skills/hep-statistics/references/nonparametric-background.md`, tests `tests/core/test_nonparametric.py` and
  `tests/skills/hep_statistics/test_nonparametric_background.py`. A signal yield on a nonparametric background is
  incomplete (exit 3) without the spurious-signal test of the same smoother and settings; with it, the measured
  maximum |S_spur| is carried as a systematic (`total_error`); a spurious signal above the declared threshold, a GP
  length bound below 3 signal widths or a knot spacing below 2 ([Proposal] defaults) are refused (exit 1). No
  existing tool changes behaviour.
- hep-statistics MOD-5 review r1: `nonparametric_background.py gp-fit`/`spline-fit` reading a spurious-signal file
  whose status is not ok (failed, incomplete, rejected, or refused for a condition other than the threshold) are
  incomplete (exit 3) instead of carrying its numbers; the P-spline knot step actually used (the range in equal
  intervals no shorter than the declared spacing) is the one checked against the signal width; the KDE bandwidth
  refusal applies only with `--signal-width`.
- hep-statistics MOD-4 (library of signal and resolution shapes): new `core/stats/shapes.py` (helper library and the
  subcommands `evaluate`, `convolve`, `fit`, each with `--input` and `--applicability`) with normalized shapes on a
  declared range: Gaussian, Crystal Ball (one-sided, either side), double-sided Crystal Ball, Voigtian (SciPy),
  Breit-Wigner, relativistic Breit-Wigner (constant or running width with Blatt-Weisskopf factors), Novosibirsk,
  Johnson SU, Argus (general power), exponential and a decay-time shape (exponential times an acceptance of the true
  decay time, convolved with a Gaussian resolution; acceptance of the measured time on request). Normalization is
  analytic where a closed form exists (a series for Argus, the exact interpolant integral for FFT results), otherwise
  adaptive Gauss-Kronrod quadrature, and is checked against an independent integral (relative 1e-8, else `failed`;
  `not-checked` only when that integral does not converge). A Crystal Ball tail with n <= 1 on an unbounded side is
  rejected; on a bounded side any n > 0 is allowed (n = 1 the logarithmic case); a tail on an unbounded side needs
  n > 2 for the mean and n > 3 for the variance. `convolve` uses closed forms (Gaussian with
  Gaussian, Breit-Wigner with Gaussian, decay with Gaussian) or FFT (NumPy) on an extended or mirrored range, recording
  the method, boundary, extension, grid step and a discretization estimate (`fft-discretization` warns above 1e-8).
  `fit` is an unbinned (extended or not) maximum-likelihood fit through
  the new model-spec/1 adapter `shapes-unbinned` (registered when `core/stats/shapes.py` is imported; parameters
  measured in units of their estimated errors, so narrow peaks at GeV scale fit; a minimum on a lower or upper
  parameter bound, such as a signal yield at 0, is accepted by the first- and second-order KKT conditions of
  `fit_diagnostics.boundary_minimum`, from a start inside the range, or on the bound for yields (tested with 440 and
  20 200 events) and Gaussian locations (errors up to 1.4e4 in their own units); a location of a heavy-tailed or
  concave shape (Johnson SU, Voigtian, Breit-Wigner, relativistic Breit-Wigner, Crystal Ball) is safer started
  inside the range), with a `parameter-at-bound`
  warning; several near-bound parameters of which only some are active stay `failed`), with a plug-in
  toy generator for `toy_ensemble.run_model`; lifetime fits use the decay shape. New tool contract
  `contracts/tool_contracts/shapes.json` (operations `evaluate`, `convolve`, `fit`, each with an applicability block;
  `core/stats/applicability_table.json` regenerated), new test module `tests/core/test_shapes.py`, a section in
  `core-stats-commands.md`, an Exit-codes row in `core-stats-guide.md`, a pointer appended to hep-detector's
  `resolution-shape-models.md` (Tool hooks). Detector-response shape fits stay with `calorimeter_resolution.py
  --shape-fit`, whose Crystal Ball integrals the new library reproduces (tested). No schema or contract-version change;
  no existing output changes.

- hep-statistics UNC-2 (statistical correlation of overlapping data): new `core/stats/poisson_bootstrap.py`, the
  Poisson bootstrap with event-keyed weights. The weight of an event in replica r follows from its declared key (run,
  block, event and a stream policy for data; sample and event for simulation), a namespace and r alone (scheme
  `blake2b64-splitmix64-poisson1/1`, integer arithmetic only), so independently run analyses give the same events the
  same weights and their replicas can be paired. Key values are made canonical: an event number read as an integer
  and as its decimal text gets the same weights, and ambiguous integer-like text ("007", "+5") or a role of mixed
  types is rejected. Subcommands `weights` (standard library), `correlate` (event-level
  input: sums, weighted means and ratios of channels; covariance, correlation, the standard error (1 - rho^2)/sqrt(R)
  of each coefficient, `replicas_needed`, and the exact bootstrap covariance of sums) and `covariance` (replica values
  from other analyses' full chains, paired by replica index). Applicability declared in the new tool contract
  `contracts/tool_contracts/poisson_bootstrap.json` (`event-keys-declared`, `event-keys-unique`,
  `bootstrap-counts-sufficient`, `replicas-defined`, `covariance-positive-definite`, `replicas-converged`,
  `same-weight-scheme`, `scheme-scope`, `weights-through-chain`); `core/stats/applicability_table.json` regenerated.
  Docs: `resampling.md` section "Overlapping samples: the Poisson bootstrap", `core-stats-commands.md` section 24,
  the exit-code row in `core-stats-guide.md`, `applicability.md`. Tests: `tests/core/test_poisson_bootstrap.py`,
  `tests/core/test_poisson_bootstrap_cli.py`, `tests/core/test_poisson_bootstrap_study.py`. Study:
  `docs/dev/hep-statistics-plan/studies/UNC-2/` (development
  record; source repository only).

- hep-statistics TST-5 (2D look-elsewhere effect; spec Part B 6.3 TST-5): new skill script
  `skills/hep-statistics/scripts/look_elsewhere_2d.py` (`euler`: the Vitells-Gross Euler-characteristic expansion of
  the global p of a 2D scan from background-only toy fields, N1 and N2 fitted at low levels with their covariance, for
  chi2 fields with s free parameters and the one-sided q0 field, routes to `brute` outside its domain; `brute`: the toy
  fraction), new helper `core/stats/euler_characteristic.py`, new tool contract
  `contracts/tool_contracts/look_elsewhere_2d.json` (applicability declared; `core/stats/applicability_table.json`
  regenerated), new tests `tests/core/test_stats_euler_characteristic.py`,
  `tests/skills/hep_statistics/test_look_elsewhere_2d.py`, `tests/contracts/test_trials_method_euler.py`, and the
  preregistered study `docs/dev/hep-statistics-plan/studies/TST-5/ec_2d.py` with `ec_2d2.prereg.json`, which
  supersedes `ec_2d.prereg.json` (development record, source repository only; verdict pass on 500,000 toys,
  VALIDATION HEPSTATS-TST5). Contracts 3.35.0: `significance.trials_method` gains `euler-characteristic`
  (`gross-vitells` keeps its 1D meaning); fixtures, templates and profile constants moved with the version (version
  strings only). `global_significance.py`: a 2D scan with one selection variant is labelled
  "[General method] 2D scan with one selection variant (validated, hep-statistics TST-5)" instead of EXPERIMENTAL and
  its output gains the additive block `euler_characteristic` (the expansion for its q0 field beside the toys, never
  replacing them); 1D scans and choices among variants keep the EXPERIMENTAL label and their output. SKILL.md Step 0
  row "Scan look-elsewhere" names `look_elsewhere_2d.py euler` for 2D scans.

- hep-statistics FIX-MULTISTART (gate-2 follow-up, R7b escape E3b; default-behaviour change authorized by the user
  on 2026-12-10): `covariance_fit.py fit` now fits a nonlinear model (exponential-normalized, broken power laws,
  plugin) whose free parameters ALL have finite `bounds` (datasets form) from max(2d, 16) starts, the user start
  first and then deterministic Halton points in the box (`fit_diagnostics.start_points`, seed 20261210), and reports
  the lowest converged minimum (the user start's when within 0.005 in NLL, so a fit already at the global minimum keeps
  its numbers). New additive output `multistart` (`ran`, `n_starts`, `n_converged`, `seed`, `distinct_minima`,
  `flags`, `basins`, `user_start`, `failed_reasons`); minima tied within the tolerance add a warning. Opt out with
  `"multistart": false` in the input (anything but true or false is exit 2). A nonlinear fit from one start (a bound
  open or missing, the plain form, `--covariance-from-samples`, or opted out) now carries `multistart: {"ran": false,
  "reason": "open-bounds" | "opted-out"}` and a warning starting "single start, ...": a visible output change of every
  such fit (for example the CRFLUX-R3 free and null fits, whose numbers are unchanged). Linear models are unchanged.
  Example impact (E3b input: `sin(a x)`, 20 points, sigma 1.5, start 3.0, bounds [0.1, 5]): a = 3.06, chi2 33.9 with no
  warning before; a = 1.306, chi2 25.4 now. Sci-fix COVARIANCE-FIT-ACCEPTABLE-LOCAL-MINIMUM-UNWARNED, advisory
  `docs/evidence/advisories/SFA-2026-078.json`. No schema or contract change.
  After review r1: a fit with p < 1e-3 after the starts carries a warning ("fits poorly after N starts");
  `user_start.delta_chi2` is measured from the lowest minimum; the plain form records `"multistart": false` as
  `reason: "opted-out"`. Runtime: a fully bounded nonlinear fit costs about 16 fits. The CRFLUX-R1 fixture drivers
  (`tests/adapters/fixtures/cr_propagation/r1/r1_fit.py`, `r1_attribution.py`) now pass `"multistart": false` to their
  profile refits, which start from the multistarted best fit; their outputs are identical to FORK. Login node, lrun,
  two runs at once: `r1_fit.py` 249 s at FORK, 153 s now (1403 s at b1e2319f8 without the opt-out, review r1);
  `r1_attribution.py` 303 s at FORK, 847 s now (its 3 x brentq error-split refits and the fits it reports still
  multistart).

- hep-statistics FIX-R1B-R2-APPLICABILITY review r2 (2026-12-10; the entries below stay as written):
  - The R6a section 7 test no longer accepts a capability row only because it names the tool's entry path. The row
    must name the contract file, or the entry path together with an operation id that carries applicability.
  - The older toy-ensembles row is now exempt explicitly. Counts: 58 graded, 7 compliant, 51 exempt.
  - Duplicate exemption keys are rejected.

- hep-statistics FIX-R1B-R2-APPLICABILITY review fixes (2026-12-10; the entry below stays as written):
  - `toy_ensemble.py run-model` rejects a non-numeric `--theta` with JSON and exit 2; before, it printed a traceback
    and exited 1.
  - New reject condition `theta-inside-domain` (contract `toy_ensemble.json`, table regenerated): `run_model` refuses
    a generation point that is not finite, lies outside the bounds or gives a non-finite -ln L.
  - `merge` recomputes `toy-failure-rate` from the merged counts.
  - `generator-provides-kind` is recorded not-checked for a model object without `generator_kinds`.
  - R6a section 7 is now an enforced test (user decision 2026-12-10): every hep-statistics capability row claiming
    tested, robust or benchmarked names a tool contract with an applicability block, except 50 recorded older rows
    (`R6_ROW_EXEMPTIONS` in `tests/contracts/test_applicability_contracts.py`; their blocks are deferred to phase
    3/4). A new non-compliant row fails the test, and so does a stale exemption.

- hep-statistics FIX-R1B-R2-APPLICABILITY (gate-2 matrix condition C1, user decision 2026-12-10; no new dependency,
  no schema change): the model specification and the toy harness declare applicability conditions of their own. New
  tool contracts `contracts/tool_contracts/model_spec.json` (operation `check`: `data-hash-declared` warn,
  `data-hash-matches` reject, `nll-finite-at-init` reject) and `toy_ensemble.json` (operation `run-model`:
  `generator-provides-kind`, `declared-ensemble-matches`, `generator-rng-matches` reject, `toy-failure-rate` warn above
  0.01, shared `ensemble-consistency` on the generated toys), both 1.2.0; `core/stats/applicability_table.json`
  regenerated. New subcommands `python3 core/stats/model_spec.py check` and `python3 core/stats/toy_ensemble.py
  run-model`. `toy_ensemble.run_model` results now also carry `assumption_ledger`, `status` and, when a warn fires,
  `warnings` (additive). A toy set generated by the wrong scheme for the requested ensemble is now `failed`.
  `merge` keeps each ledger item's worst outcome. Refusal messages keep their text, prefixed by the condition id.
  `model_spec.from_callable` no longer puts the generator kinds into the gradient slot (an opaque model with a
  generator had no kinds). `applicability.Context.ensemble` takes `undecidable=`. `run`, `coverage`, `coverage_gate`
  and other tools' outputs are unchanged. Docs: `core-stats-commands.md` (sections `model_spec.py` and
  `toy_ensemble.py`, renamed anchors), `core-stats-guide.md` exit codes, capability matrix (R1b and R2 rows, two
  applicability rows). New test `tests/core/test_model_spec_applicability.py`.

- hep-statistics FIX-ISOTOPE-BOUNDARY, review r2 (2026-12-10). This changes the two `isotope_fraction.py` entries
  below, which stay as written. "Never narrower" holds for the bisection of each refined end, not for the Monte Carlo
  error of the toys.
  - New per-end record field `end_mc_error`: the binomial p-value error at the end over the p-value slope between the
    bracketing grid values (null at a physical bound). The CLI warns when it exceeds the end's `end_resolution` or
    10% of the interval width. The default stays 100 toys; adaptive toys are a recorded follow-up option.
  - Measured at 100 toys (synthetic): E2 bin lower end 0.541 +- 0.048 and 0.622 +- 0.033 (seed bases 3, 4;
    end resolution 0.009), pure A 0.9918 +- 0.0008, separated isotopes +-0.005. All of them exceed their bisection
    resolution, so routed bins warn at the default.
  - The toy generator now follows Barlow and Beeston sec. 3.3 for a template with no MC count in a bin, as
    `template_fit._ll_bb` does (it gave that template 0 before).

- hep-statistics FIX-ISOTOPE-BOUNDARY, review r1 (2026-12-10). This changes the `isotope_fraction.py` entry below,
  which stays as written. The boundary-route toys now regenerate the MC template counts as well as the data, with
  ensemble `conditional-fluctuated-aux` and the counts drawn around the Barlow-Beeston profiled true counts. Holding
  them fixed left out the template statistics and made the intervals too narrow.
  - A background yield at 0 also routes a bin (any valid boundary minimum).
  - Each refined end is the innermost rejected point (never narrower).
  - The scan extends outward while its end value is accepted.
  - New record fields `last_accepted`, `end_resolution`, `p_mc_error_at_threshold`.
  - Re-derived (synthetic, 100 toys per grid value, seed bases 3/4/5):
    - pure A: lower end 0.9918/0.9915/0.9910 (asymptotic 0.9932)
    - separated isotopes with a vanishing background: [0.468, 0.532]/[0.458, 0.539]/[0.472, 0.528] (asymptotic
      [0.472, 0.528])
    - the E2 bin: lower end 0.53/0.62/0.38 (asymptotic 0.784; weakly determined)
  - A routed bin costs about 40-100 s at the default on the login node.

- hep-statistics FIX-ISOTOPE-BOUNDARY (closes R7b M3 and INF-1 open issue 2; cross-owner change of hep-measurement's
  `skills/hep-measurement/scripts/isotope_fraction.py`, user decision 2026-12-10): in a bin whose fit ends at a valid
  boundary minimum (judged by the INF-1 engine's bounded fit, first- and second-order KKT), every identified fraction
  now also gets the toy-calibrated 68.27% Feldman-Cousins interval (`toy_calibrated_interval_68`,
  `interval_68_method`), computed by `core/stats/intervals.py neyman_grid` on the bin's likelihood through the new
  model-spec adapter `fraction_model` (ensemble conditional-fixed-aux; failed toy fits counted as accepting, never
  narrower); the row gets a `boundary_route` record (seeds, toys per grid value, grid, p-values, failed toys). The
  asymptotic interval stays as `profile_interval_68`; the composition table's `fraction_uncertainty` uses half the
  toy-calibrated interval where it exists. New options `--boundary-toys` (default 100 per grid value, 0 = not
  calibrated) and `--boundary-seed` (default `--seed`); both appear in `inputs` of every fit run. Example (synthetic
  pure-A bin of tests/core/test_fault_injection.py, seed base 3, 100 toys): [0.99434, 1] against the asymptotic
  [0.99321, 1]; a bin with two equal-mass isotopes (the E2 input, seed 3): [0.6671, 1] against [0.7840, 1]. Interior
  bins are unchanged; status labels are unchanged. A routed bin costs about 30-60 s at the default on the login node.
  New test `tests/skills/hep_measurement/test_isotope_fraction_boundary.py`.

- hep-statistics INF-1 fix (orchestrator fix FIX-INF1-LEDGER, 2026-12-09; the entries below stay as written):
  `intervals.py neyman` with a user ordering on the exact single-count path recorded its `coverage-toys` calibration
  with `n_toys: 0`, which the statistical-result schema refuses (`n_toys` >= 1 when present), so
  `result_artifact.py` built an artifact that failed validation and the publication gate gave `failed` instead of
  `unresolved`. The exact path runs no toys, so `n_toys` is now omitted there; the method ("exact acceptance
  probability"), outcome, verdict, interval and status are unchanged. Toy paths are unaffected. New test
  `tests/core/test_intervals_ledger.py` (section 7.1 part 4: assumption ledger and `extension_components` through
  `result_artifact.py` to the gate's `ledger_summary`).

- hep-statistics INF-4 (model comparison; no new dependency, no schema change): new skill script
  `skills/hep-statistics/scripts/model_comparison.py` on model-spec/1 models with `lrt` (nested likelihood ratio; the
  reference is chosen from the observed information at the null point: Wilks `chi2_k`, the half mixture
  `1/2 chi2_{k-1} + 1/2 chi2_k` for one tested parameter on its bound, the Fisher chi-bar-square for several; routes
  to `lrt-toys` for a nuisance on its bound, a singular information, more than 10 boundary parameters or a parameter
  not identified under the null (global p; the local p is reported beside it), and to `non-nested` for a two-model
  input), `lrt-toys` (toys at the null fit; a scan of a parameter not identified under the null is maximized in every
  toy), `non-nested` (T = 2 (NLL_A - NLL_B) calibrated by toys under each model, both tail probabilities, never a
  chi-square reference), `information-criteria` (AIC, AICc, BIC, Akaike weights), `cross-validation` (K-fold predictive
  NLL of independent data units) and `bayes-factor` (delegates to `bayes_diagnostics.py bayes-factor`). Failed toys
  are counted in the tail; more than 2% `[Proposal]` fail the run. Comparisons of separate models refuse models on
  different data or constant-term conventions (`same-data`). New tool contract
  `contracts/tool_contracts/model_comparison.json` (1.2.0, applicability declared for five operations;
  `core/stats/applicability_table.json` regenerated). Docs: `inference-recipes.md` (Model comparison: which reference
  for a nested likelihood ratio, the tool, cross-validation), `core-stats-commands.md` (Contents item 22 and a caps
  row), the hep-statistics `SKILL.md` Step 0 model-comparison row, `README.md`, `references/skill-scripts.md`,
  `docs/capability-map.json` (`fits-and-limits` += INF-4) and `docs/capability-matrix.md` (a capability row and five
  applicability rows); generated `docs/capability-map.md`, `docs/reference-inventory.*` and `tools/skill_scripts.json`
  refreshed. Tests: new `tests/skills/hep_statistics/test_model_comparison.py`; registries in
  `tests/contracts/test_reconstruction_old_recipes.py` and `tests/skills/test_cli_robustness.py`. Pre-registered
  studies `docs/dev/hep-statistics-plan/studies/INF-4/` (development record).

- hep-statistics INF-4, step-8 review fixes (2026-12-09). `model_comparison.py lrt` computed the chi-bar-square
  weights of the cone theta_B >= 0 also when tested parameters sit on bounds of different sides; with one parameter
  tested at a lower and one at an upper bound the weights were wrong (example: y = b + a x + c x^2 on 16 points
  x = 0 .. 3.75, unit errors, a >= 0 and c <= 0 tested at 0, corr(a_hat, c_hat) = -0.96: weights
  [0.4575, 0.5, 0.0425] instead of [0.0425, 0.5, 0.4575], p = 0.129 instead of 0.323 on the reviewer's data). The
  weights now come from F V F (F = -1 on upper-bounded parameters) and `reference.boundary_sides` names the sides.
  Weights that fail their sum checks now route to `lrt-toys` (new condition `chibar-weights`; without toys exit 3,
  incomplete) instead of `ok` without a p-value. Output JSON writes null for NaN and infinities. The probe for
  parameters not identified under the null uses interior points and no longer fails a run whose NLL cannot be
  evaluated at a bound. `information-criteria` warns (`ic-sample-size`) when a declared n_obs differs from the number
  of points of a gaussian-chi2 builtin. `references/skill-scripts.md` no longer marks the script "needs NumPy and
  SciPy" (it imports them when used and exits 3 without them).

- hep-statistics INF-4, step-8 r2 correction (2026-12-09) to the entry above: the probe change described there counted
  a probe point where the NLL raises as a dependence, so a parameter not identified under the null whose model
  refuses its bound value (a width w >= 0 that raises at w = 0) was reported identified and the run ended `failed`
  instead of asking for a scan. Such probe points (and NaN) are now skipped; at least two evaluable probes are needed
  to call a parameter not identified. `references/inference-recipes.md` no longer says "needs NumPy and SciPy".

- hep-statistics INF-3 (completing Bayesian support; no new dependency: user decision 2026-12-08, A4 #10 option B):
  new `core/stats/mcmc.py` (the R-hat, ESS and MCSE diagnostics moved unchanged from `bayes_diagnostics.py`, which
  re-exports them; adaptive random-walk Metropolis with adaptation during burn-in only, multi-chain sampling with
  per-chain seeds, the convergence conditions R-hat <= 1.01 and bulk and tail ESS >= 400 `[Proposal]`, and prior
  sensitivity by reweighting), new `core/stats/evidence.py` (static nested sampling with its ln Z error, iterative
  bridge sampling, the analytic Gaussian-box evidence and the agreement rule) and new `core/stats/sampler_formats.py`
  (readers of saved emcee, ArviZ/PyMC `.npz`, dynesty `.npz` and UltraNest outputs, `allow_pickle=False`). The
  built-in `sampler-optimizer` component `core-metropolis` is added to `core/stats/extension_points.py`.
  `skills/hep-statistics/scripts/bayes_diagnostics.py` gains `posterior`, `evidence`, `bayes-factor` and `import`
  and `demo-sampler --sampler demo|core-metropolis` (default `demo`, unchanged); the existing subcommands and their
  outputs are unchanged. New tool contract `contracts/tool_contracts/bayes_diagnostics.json` (1.2.0, applicability
  declared for the three operations; `core/stats/applicability_table.json` regenerated). Spec deviation agreed by the
  user: "evidence through a nested-sampling adapter" became core nested-sampling evidence plus a reader for dynesty and
  UltraNest outputs. Docs: `inference-recipes.md` (an update after the Bayesian section's sampler sentence: engine,
  evidence, Bayes factors, Bayesian limits versus CLs, a posterior predictive check procedure),
  `core-stats-commands.md` (Contents item 19, Bayesian engine), `extension-points.md` (`core-metropolis`),
  `docs/capability-map.json` and `docs/capability-matrix.md` (Bayesian row and three applicability rows), the
  hep-statistics `SKILL.md` routing row for MCMC posteriors, `README.md` and `references/skill-scripts.md`; generated
  `docs/reference-inventory.*`, `docs/capability-map.md` and `tools/skill_scripts.json` refreshed. Tests:
  new `tests/core/test_mcmc.py`, `tests/core/test_evidence.py`, `tests/core/test_sampler_formats.py` (real-package
  tests skip when emcee, PyMC/ArviZ, dynesty or UltraNest is missing), `tests/skills/hep_statistics/test_bayes_inference.py`,
  fixtures `tests/core/data/bayes/components.json` and `tests/core/data/bayes/user_bayes.py`; helper registries in
  `test_core_stats_guide.py`, `test_cli_input_fuzz.py` and `core/OWNERS.json`. Pre-registered studies
  `docs/dev/hep-statistics-plan/studies/INF-3/evidence_gaussian` and `sbc_general` (development record).

- hep-statistics INF-3, step-8 review fixes (2026-12-08). `bayes_diagnostics.py bayes-factor` now refuses two models
  that are not on the same data with the same constant-term convention (new condition `bayes-factor-same-data`:
  model-spec `data_sha256`, `nll.constants` and `dropped_terms` must agree; before, two ln Z with different dropped
  terms were subtracted, e.g. ln B = -39.7 with status ok for the builtin `gaussian-chi2/constant` on the same y with
  covariance 0.25 I against 25 I) and a shared parameter with a different prior in each model (new condition
  `bayes-factor-shared-priors`). Each model's convergence and nested-versus-bridge items now stay in the ledger under
  their own source `applicability:bayes-factor_model-1` and `_model-2` (before, the second model's items replaced the
  first's, so an unconverged first model failed the run with no failing item in the ledger); `models.<label>` gains
  `ledger_source` and `ln_z_convention`. `evidence` reports `ln_z_convention` (constants, dropped terms, data hash)
  next to `ln_z`. The ledger source of each prior selection now names its parameter
  (`applicability:prior_<id>_<parameter>`, and the model in `bayes-factor`): with two parameters on the same prior
  component the items repeated, and `contracts/validate.py` refused the artifact (`stats.ledger_duplicate`).
  Correction to the entry above: `demo-sampler` output is unchanged apart from an added `"sampler": "demo"` key, and
  its artifact lists three more modules in `provenance.code_paths` (`core/stats/applicability.py`, `mcmc.py`,
  `toy_ensemble.py`). Tool contract and `core/stats/applicability_table.json` regenerated.

- hep-statistics INF-3, step-8 review round 2 (2026-12-08). `bayes-factor-same-data` no longer passes for models
  without data blocks (the hash of an empty block set is the same for every model): a model whose NLL holds its data
  itself must declare `nll.data_sha256`, or the run is refused (`data_not_identified`). Before, two plugin NLLs with
  internal data (covariance 0.25 I and 25 I) gave ln B = -39.63 with status ok. With `constants` other than `full`,
  the two models must also share `nll.family`. `ln_z_convention` gains `data_from` and `family`. The `bayes-factor`
  prior-range scan and its verdict cover the non-shared parameters only. Ledger sources of the prior and sampler
  selections stay unique after truncation (hashed suffix); the source names are documented in `extension-points.md`
  and `inference-recipes.md`.

- hep-statistics INF-3, step-8 review round 3 (2026-12-08). A declared `nll.data_sha256` identifies the data only
  in the schema's form (64 lower-case hex digits); an empty string, a number or upper-case hex no longer makes
  `bayes-factor-same-data` pass. The likelihood family of a builtin comes from its `ref`; for other kinds an absent or
  unknown `nll.family` is undeclared (`family_undeclared`, refused unless `constants` is `full`). The round-2 entry's
  default of `binned-poisson` for an absent family is withdrawn. `models.<label>.model` reports the same
  `data_sha256` and family as `ln_z_convention`, and each `priors` entry gains `ledger_source`.

- hep-statistics INF-3, step-8 review round 4 (2026-12-09). A card-form model (no `nll` block) now reports the
  convention model-spec builds for it (`constants` `theta-free-dropped`, no `dropped_terms`, family `binned-poisson`)
  in `ln_z_convention` and `models.<label>.model`, where `constants` was null; two cards on the same data are no
  longer refused by `bayes-factor-same-data` as `constants_undeclared`. `inference-recipes.md` says that
  `user-supplied` says nothing about the dropped terms.

- hep-statistics INF-3, files of the development record (2026-12-09): `docs/dev/hep-statistics-plan/INF-3.md`;
  the study scripts `docs/dev/hep-statistics-plan/studies/INF-3/evidence_gaussian.py` and `sbc_general.py`; the
  preregistrations of record `evidence_gaussian2.prereg.json` and `sbc_general2.prereg.json`; the superseded, never
  run `evidence_gaussian.prereg.json` and `sbc_general.prereg.json` (their seed bases overlapped other studies), all in
  that folder. Validation section `HEPSTATS-INF-3-BAYESIAN` in `VALIDATION.md`.

- hep-statistics INF-1 (general intervals and tests; additive, contract 1.2.0, no schema change): new
  `core/stats/intervals.py` (standard library) with `wald`, `profile`, `neyman` (Feldman-Cousins, upper, central;
  exact for a one-bin Poisson count with known background at POI step 0.001, upper ends non-increasing in b as in
  Feldman and Cousins 1998; toys on a POI grid otherwise), `cls` and `pcl` (asymptotic with the background-only
  Asimov data set of builtin cards, or toys with common seeds and expected bands), `lrt` and `lrt-toys` (chi2(1),
  Chernoff half chi2 on a bound, Davies to toys), on any `model-spec/1` model. Bounded fits use an active set and
  `fit_diagnostics.boundary_minimum`; a boundary minimum routes `wald`/`profile` to `neyman` in-process (incomplete,
  exit 3, when the toys it needs are not given). Tool contract `intervals.json` and its rows in
  `core/stats/applicability_table.json`; test statistics and orderings come from the R8 registry. New
  `adapters/pyhf-combine/assets/datacard_card.py` translates Combine counting datacards (symmetric lnN, gmN) into
  model-spec cards and refuses shape datacards and inexact constructs; the `pyhf-workspace` adapter of `model_card.py`
  gains a toy generator (the numpy-pcg64 stream of `toy_ensemble`). Not verified here (spec deviation, user decision
  2026-12-08): toy-CLs agreement with pyhf and RooStats, whose pre-registered study is committed under
  `docs/dev/hep-statistics-plan/studies/INF-1/`. Tests `tests/core/test_intervals.py`,
  `tests/core/test_intervals_tables.py` (Feldman-Cousins Tables IV and VI, slow tier).

- hep-statistics INF-1 correction (step-8 review, 2026-12-09; the entry above stays as written): `intervals.py lrt`
  and `lrt-toys` with `--sides upper|lower` at an interior mu0 now use the half chi2(0) + half chi2(1) reference
  (p = 1 - Phi(sqrt q), CCGV 2011), not chi2(1), which doubled the p-value (one-bin card n = 100, b = 50, s = 1,
  POI unbounded, mu0 = 70: p 0.03003 instead of 0.06006); chi2(1) stays for the two-sided t. Asymptotic expected
  CLs+b limits of `cls` and the `pcl` power constraint now use z + N for every band N (CCGV eq. (66), second branch
  below the median; the POI's lower bound when z + N <= 0); before, bands below the median were too high (b = 10000,
  s = 1, POI >= 0, cl 0.95: -1 sigma 92.78 instead of 64.7, -2 sigma 59.07 instead of 0; the PCL limit at the
  default threshold was 43% too high on that model). An empty exact Neyman acceptance set (n = 0, b = 3, ordering
  upper or central) is reported as an empty interval with an `empty-interval` warning, status ok, instead of exit 2;
  the `--sides upper` boundary route of `wald`/`profile` runs Feldman-Cousins. A failed fit on the data inside a
  construction is `failed` (exit 1, `fit-converged`, now also declared for `neyman`), not exit 2; an invalid boundary
  stop fails `boundary-minimum`; a toy CLs limit beyond `--poi-range` is `incomplete` (`limit-beyond-grid`) and an
  unresolved observed CLs (no b-only toy above q_obs) is skipped instead of replaced by a lower bound; a nuisance on
  its bound under H0 routes an interior `lrt` to toys; the datacard reader refuses non-integer process ids.

- hep-statistics INF-1 correction (step-8 reviews r2 and r3, 2026-12-09; the entries above stay as written): `pcl
  --toys` accepts a `--threshold` within 5e-6 of a band probability Phi(k), so the printed values (0.02275, 0.15866)
  select their band, and its refusal lists the exact values; a toy `neyman` construction (`upper` or `central`) that
  accepts only the POI's bound, by the q-mu test identically 0 there, is `incomplete` (exit 3, `refine-grid`, both
  ends null, `degenerate_bound_only`, `upper_end_below` = the next grid value) instead of [bound, bound]: the grid
  cannot separate an upper end below the next grid value from an empty set (n = 0, b = 0.5, `--poi-range 0 100`:
  exact [0, 1.802]).

- Validation record in volumes (maintainer decision 2026-12-07, "Split into volumes"; task hep-statistics package
  FIX-VALIDATION-VOLUMES): `VALIDATION.md` (2,143,662 bytes) was over the 2 MiB per-file limit of
  `tools/check_packaging.py`, which stays. Its sections moved verbatim, whole and in order, into the new
  `docs/validation/VALIDATION-vol1.md` (the record's header with the Environments table, then `Acceptance criteria` to
  `0.58.0 release check`, 1,017,563 bytes) and `docs/validation/VALIDATION-vol2.md` (`ACTS-TRACKING-T07` to
  `SIMCAL-P3-PRODUCTS`, 1,035,450 bytes); `VALIDATION.md` is the current volume, with an index of the volumes and their
  section names and the dated decision at its top, then the sections from `HEPSTATS-R4-ROUTING` on. New evidence sections
  are still appended to `VALIDATION.md`; the append-only rule stays. New `tools/validation_volumes.py` reads the record
  as one text in order (`text()`) and finds a section's file (`file_with_section()`, CLI `--section`); the tests that
  search the record (`test_doc_consistency`, `test_scifix_ledger`, `test_calo_records`,
  `test_photon_likelihood_records`, `test_acts_tracking`) and the `workflow_check.py acceptance` checks of the
  cr-propagation and cr-flux-fits development records read all volumes; `tests/skills/test_reference_links.py`
  resolves a `VALIDATION.md#anchor` link against every volume; `tools/check_retired_names.py` treats
  `docs/validation/` as history. New test `tests/tools/test_validation_volumes.py` (sizes, the index, and that the
  volumes followed by `VALIDATION.md` begin with the pre-split record, SHA-256 `2664f99c…`). `README.md` and
  `docs/capability-matrix.md` link the volume that holds the sections they cite; `docs/maintenance.md` gains a
  Validation record section.

- hep-statistics R8 (controlled extension-point registry; no contract change): new `core/provider/extensions.py`
  (steward hep-computing; format `extension-registry/1`, the pattern of the `cr-provider/1` registry: nothing is
  searched, user components come only from a declaration file the caller names and run only with `--allow-plugin`,
  entrypoints are regular files relative to the declaration (links and `..` refused), a user id never shadows a
  built-in, every component declares its applicability conditions, closure records `builtin` / `attached` / `missing`,
  and the shared plugin-code loader `exec_user_module` / `load_callable`) and new `core/stats/extension_points.py` (the
  seven points model, prior, correlation, test-statistic, ordering, regularization and sampler-optimizer, with the
  built-ins `gaussian-chi2-line`, `uniform`, `jeffreys-poisson`, `exponential`, `q-mu`, `q-tilde-mu`,
  `feldman-cousins`, `central`, `upper`, `tikhonov` and `core-newton`; admission checks prior normalization,
  covariance symmetry and positive semidefiniteness (never repaired; the matrix is labeled `[Proposal]`), the
  regularization interface and the comparison of a user optimizer or sampler with the core oracle; obligations
  prior-sensitivity, toy-calibration, coverage-toys and coverage-report; `select()` / `Selection` / `finish()` write
  the ledger items, `extension_components` and `component_label: component-unclosed` for a user component without
  closure evidence). New reference `skills/hep-statistics/references/extension-points.md`, linked from
  `core-stats-commands.md` (Contents item 18). `result_artifact.py` carries a CLI's `component_label` into the artifact
  labels (additive). The `--allow-plugin` loaders of `covariance_fit.py`, `tail_extrapolation.py` and `model_spec.py`
  now import the plugin through the registry's loader with unchanged messages, exit codes and results;
  `covariance_fit.py` and `tail_extrapolation.py` add the additive output key `extension_components` (closure
  `not-assessed`) when a plugin model ran, and add no label in phase 2. The profile model page
  `profiles/theory/cr-positron-phenomenology/models/positron-diffuse-source.md` gains an "Extension registry" section
  (append). New tests `tests/core/test_extension_points.py` with the user test components
  `tests/core/data/extension_points/user_components.py` and `components.json`.
- hep-statistics R8, corrections after the step-8 review (append; the entry above stays as written):
  - The built-in ordering `central` now gives central (equal-tailed) Neyman regions by the per-tail construction
    (`central_region`: at most (1 - cl)/2 excluded from each tail). The first version filled counts greedily by the
    smaller tail and could exclude more than (1 - cl)/2 from one tail; for example mu = 5.5, b = 0, 90% CL gave [2, 9]
    instead of [2, 10].
  - `extension_components` of `covariance_fit.py` and `tail_extrapolation.py` now names only the plugins of the
    current run: `main()` clears the record, so a later in-process run without a plugin has none.
    `covariance_fit.py` records every (file, function) used, not only the first function of a file.
  - Entrypoint paths are now enforced as the entry above says: an absolute path, a path with `..`, and a path through
    a link (the file or any folder below the declaration folder) are refused. The first version accepted absolute
    paths and linked folders.
  - The model point's ledger item is renamed `model-spec-binds` (it was `model-spec-valid`). It records what is
    checked: the document binds through `model_spec.from_document` and the NLL evaluates at init.
    `contracts/validate.check_model_spec` is not run.
  - "Unchanged messages" holds for `.py` plugins only. For a file that Python cannot import as a module (no `.py`
    suffix): `covariance_fit.py` now says `failed to load: cannot import <path>` (it printed an AttributeError).
    `tail_extrapolation.py` now gives status `rejected`, `plugin <path> failed to load: cannot import <path>`, exit 2
    (it gave a traceback). `model_spec.py` raises `ModelSpecError` (it gave a traceback).
  - After the re-review: `acceptance_region` and `central_region` refuse an `x_max` too small to hold the region
    (`ExtensionError`; they truncated silently before), and an entrypoint path with a NUL character is refused with
    `ExtensionError`. `covariance_fit.py` keeps the resolved path of every cached plugin, so a plugin loaded first by a
    relative path and then by `main()` through the same absolute path is recorded correctly (the per-run fix above
    raised a TypeError in that sequence).
- hep-statistics UNC-4 (expected results and sensitivity; no contract schema or version change): new
  `skills/hep-statistics/scripts/expected_bands.py` (standard library), the single owner of the sensitivity
  definitions, with six subcommands: `asymptotic-limit-bands` (the background-only Asimov CLs bands of
  `likelihood_limits.py multibin-limit` or `shape-limit`, routed in-process to `toy-limit-bands` below 10 expected
  background events per bin `[Proposal]`), `toy-limit-bands` (known background: exact CLs per pseudo-experiment, lower
  empirical quantiles with their order-statistic spread and the exact enumerated band; `--sigma-b`: `profile-cls
  --expected-toys`; `--input`: `shape-limit --cls-toys`), `compare-bands` (asymptotic against toy and exact bands, with
  the bands that collapse onto the n = 0 limit), `significance-bands` (toy and exact quantiles of the discovery Z with
  the Asimov median), `power-curve` (discovery probability against the signal) and `sensitivity` (median expected
  limit, Feldman-Cousins average upper limit, discovery potential, Punzi figure). Every output carries
  `band_definition` (Asimov or toys, nuisance treatment, pre-fit or background-only post-fit nuisance values, quantile
  convention) and an `assumption_ledger`. New tool contract `contracts/tool_contracts/expected_bands.json` (1.2.0,
  six declared operations; `core/stats/applicability_table.json` regenerated); new tests
  `tests/skills/hep_statistics/test_expected_bands.py` and `test_expected_bands_acceptance.py` (slow tier);
  `inference-recipes.md` "Expected sensitivity" gains the unified definitions; `skill-scripts.md`,
  `applicability.md`, the capability matrix and map (`fits-and-limits` item UNC-4) list it.
- hep-statistics UNC-4 review fixes: toy bands of a document without nuisances (`toy-limit-bands --input`, and the
  low-count route of `asymptotic-limit-bands --input`) now say `nuisances: none` in `band_definition`, as the
  asymptotic path does, instead of `profiled`. `power-curve --sigma-b` says that the per-toy Z is asymptotic. `--help`
  names the two inputs for which the low-count route is rejected (exit 2) and the validated range of the Asimov bands
  (b >= 50).
- hep-statistics UNC-4 second review fixes: documents with per-bin `mc_stat` (Barlow-Beeston-lite factors) are labeled
  `profiled (MC statistics, Barlow-Beeston-lite)` on the asymptotic and the toy `--input` paths. Before, the
  asymptotic path said `none` and, after the first fix, so did the toy path. The `nuisances` label names what is
  profiled. `--help` gives the scanned size of the Asimov-versus-exact difference (up to about 20% between b = 10 and
  50, at most 8.6% for b >= 50) and its scope (single-bin counting, known background, 95% CL).
- hep-statistics UNC-4 regression fixes:
  - `significance-bands` and `power-curve` no longer accept a `--cl` they never used, and their operations in
    `contracts/tool_contracts/expected_bands.json` no longer declare it.
  - Every other subcommand checks `--cl`, and a negative `--toys` is rejected (exit 2).
  - A shape-limit document is not labeled with a `background_uncertainty` that the shape backend ignores.
  - A `background_uncertainty` that is not an object is rejected (exit 2) instead of raising a traceback.
  - The new contract `expected_bands.json` is classified in `test_reconstruction_old_recipes`.
- hep-statistics TST-3 (choice of the chi2 form and goodness of fit):
  `skills/hep-statistics/scripts/sensitivity_and_gof.py` gains three subcommands, declared in
  `contracts/tool_contracts/sensitivity_and_gof.json` (1.2.0) and the regenerated `core/stats/applicability_table.json`:
  `fit` (Poisson-likelihood, i.e. Baker-Cousins, fit of nonnegative template yields to unweighted counts, valid at any
  count; fitted total equals the observed total; Pearson/Neyman chi2 shown for display under the gof rule), `chi2-fit
  --form pearson|neyman` (refuses Neyman with a zero count, exit 1; routes to `fit` when a count or fitted expectation
  is below 5 `[Proposal]` (`chi2-fit-counts`) or when the normalization bias, k/2 for Pearson and k for Neyman, exceeds
  0.1 `[Proposal]` of sqrt(N) (`chi2-normalization-bias`); reports the expected bias) and `compare-weighted` (two
  weighted histograms: the weighted binned chi2 of hep-ml's `domain_shift_report.py`, calibrated with a seeded
  scaled-Poisson bootstrap, p = (1 + exceedances)/(toys + 1); the chi2(bins - 1) reference only with uniform weights and
  effective counts >= 5 `[Proposal]`, else withheld with a warning; sums that cannot come from nonnegative weights are
  rejected). `gof` output gains `fit_statistic`; `gof` rejects non-finite counts. Fix: the yield fit shared by `gof` and
  `fit` (`fit_yields`) shortened every yield's Newton step when one yield headed to zero and then reported convergence
  on the small step, short of the maximum (with two templates the fitted total fell short, up to 0.6% at about 0.5
  events per bin in the test's generator, 0.9% in 20000 data sets, and gof deviances were too high by about N s^2, s
  that relative shortfall: up to about 5e-4 in that generator and about 2.5 to 3.2 at 1e5 events per bin in a 5-bin
  example with a template at true yield zero; with three or more templates the free yields could freeze in the wrong
  split with the total nearly exact, and the excess depends on the template geometry with no general bound: about 0.2 to
  2.3 for well-separated templates and up to 361 at 1e5 events per bin for strongly correlated templates in the recorded
  examples; gof p-values can change completely, and the toy p-value can be too high even when the observed fit has no
  yield at zero (toys that reach the boundary stall: 0.45 against 0.045 in the correlated example at 1e4 events per
  bin); rerun every gof result produced before the fix); it now holds such yields at the boundary (projected Newton) and
  requires the KKT conditions for convergence (sci-fix GOF-YIELD-FIT-STALLED-BOUNDARY, S1, evidence C3 D2, new advisory
  `docs/evidence/advisories/SFA-2026-070.json`); a free yield at the floor no longer shortens the other yields' step
  (follow-up: such fits ended flagged not converged). `skills/hep-statistics/references/inference-recipes.md` (Goodness
  of fit) now explains that the Neyman and Pearson normalization biases accumulate over bins (fitted totals about N - k
  and N + k/2), so they appear whenever k/N is not negligible, not only at small counts, and documents the new
  subcommands and the weighted-histogram rule; `applicability.md`, hep-ml's `robustness-and-distribution-shift.md` (the
  binned chi2 of the domain-shift report needs toys with bin-dependent weights) and `docs/capability-matrix.md` (a
  capability row; three declared operations) are updated; `docs/capability-map.json`: TST-3 added to the items of
  `fits-and-limits`. New test module `tests/skills/hep_statistics/test_chi2_forms.py` and metamorphic case module
  `tests/core/metamorphic_cases_tst3.py` (registered in `tests/core/metamorphic.py`).
- hep-statistics R7b (numerical guards, phase 2 of the numerical-guard layer; no schema or version change; every change
  adds a warning, a field or a ledger item, and no number of an existing output changes except where listed):
  - `skills/hep-statistics/scripts/combine_measurements.py`: output `joint_covariance_conditioning` (condition number
    on the correlation matrix, `near_singular` above 1e10); a near-singular joint covariance is combined with a
    warning and the new declared condition `joint-covariance-conditioning` (warn) in
    `contracts/tool_contracts/combine_measurements.json` (regenerated `core/stats/applicability_table.json`;
    capability-matrix applicability row). Fixes R7a's escape E1.
  - hep-measurement `skills/hep-measurement/scripts/isotope_fraction.py fit`: in a bin whose fit outcome is
    converged-at-boundary or covariance-warning, each isotope fraction is profile-scanned over [0, 1]; an unidentified
    fraction (profile rise below 0.5) now has a null `value` and `error`, with `identified: false`,
    `identifiability` and a warning (a null in `composition_table` makes `spectrum_transform.py` reject it); an
    identified one keeps its value and its Hessian `error` becomes null, replaced by `profile_interval_68` (changed
    verdict; `composition_table.fraction_uncertainty` uses half that interval there). Bins with outcome converged
    are unchanged. Fixes R7a's escape E2.
  - `core/stats/fit_diagnostics.py`: `profile_scan(..., fit=...)` (an engine's own inner fit),
    `FitLog.boundary_minimum` (valid boundary minima counted by context, `boundary_minima` in the summary when
    present) and `boundary_ledger_item`; `core/stats/applicability.py` `Context.guard_item`. `likelihood_limits.py
    shape-limit` and `covariance_fit.py fit` (new output `boundary_minimum`) write the ledger item `boundary-minimum`
    (source numerical-guard, result pass, summary) for a valid boundary minimum of the reported fit.
  - High toy failure rate: `core/stats/toy_ensemble.py` `coverage` and `coverage_gate`, and `template_fit.py bb-toys`
    and `wbb-toys`, add `warnings` when failed (and skipped) toys exceed the binomial error of the coverage, or a
    `count-as-covering` pass depends on them.
  - Small effective sample: `template_fit.py wbb-fit` warns (`small_effective_samples`, fit status
    converged-with-warnings) below 10 `[Proposal]` Kish effective entries per weighted template.
  - `skills/hep-statistics/scripts/look_elsewhere.py`: `warnings` when the expected background under the signal at the
    maximum is below 10 `[Proposal]` (half-chi2 local p outside its domain).
  - hep-detector `calorimeter_resolution.py`: `minimizer.warnings` keeps the fit's `hessian_ill_conditioned`.
  - `contracts/validate.py` `stats.unidentified_point_estimate` also catches upper-case, stacked (`mu_hat_err`) and
    prefix (`sigma_mu`, `err_mu`) decorations (R7a review follow-up).
  - Tests: `tests/core/test_fault_injection.py` (every class of plan section 7.4; open escape E3, a nonlinear
    `covariance_fit.py` plugin fit trapped in a local minimum from one start, as an expected failure),
    `tests/core/test_numerical_guards.py`. References: `core-stats-commands.md` (Numerical guards in phase 2),
    `applicability.md` (Numerical-guard items).

- hep-statistics R7b, independent-review fixes (amends the entry above; step-8 review):
  - `isotope_fraction.py fit`: the identifiability scan could judge a fraction identified on a flat plateau of the
    likelihood (the total isotope yield floored at zero once an inner fit drove it negative) and then write a
    profile interval with lower > upper and a negative `composition_table.fraction_uncertainty`, for example with two
    separated isotopes and a background template whose yield goes to 0. Now the scan's coordinates are reflected, not
    floored; each grid point is fitted from the warm start and from the best fit (the lower kept); the best-fit
    fraction is a grid point; a scan whose lowest point lies above the best fit by more than 1e-4, or whose interval
    does not contain the fitted fraction, is inconclusive (`identified: null`, new `inconclusive_parameters`, a
    warning, the Hessian error kept); a one-isotope bin is not scanned (its fraction is 1 by definition); a negative,
    non-finite or inverted uncertainty is an internal error, never written. `fit_diagnostics.profile_scan` gains
    `grid=` (explicit sorted grid).
  - `covariance_fit.py`: a nonlinear model (exponential-normalized, broken power laws, plugin) fitted from one start
    with `p_value` below 1e-3 `[Proposal]` carries a `warnings` entry (possibly a local minimum, or the model does
    not describe the data). A local minimum with an acceptable p is still not detected (known escape; multistart by
    default left to a follow-up package). Fits with p >= 1e-3, linear models, and the CRFLUX-R3 reproduction are
    unchanged.
  - `combine_measurements.py`: when the smallest eigenvalue of the correlation matrix is below double-precision
    resolution, `joint_covariance_conditioning.condition_number` is that resolution's lower bound (`lower_bound:
    true`, warning "at least"), never infinite.
  - The toy-failure warning threshold is labelled `[Proposal]`; `core-stats-commands.md` names the hep-measurement and
    hep-detector scripts with their skill path.
- hep-statistics R7b, re-review fixes (amends the two entries above; step-8 re-review):
  - `isotope_fraction.py fit`: the ends of `profile_interval_68` were interpolated linearly in Delta(-ln L) between
    grid points 0.05 apart, so the interval was too narrow wherever the profile curves within a step (for example
    [0.484, 0.516] instead of [0.4717, 0.5283] for two separated isotopes, and a lower end of 0.9975 instead of 0.9932
    for a fraction at 1). Each end is now located on the profile by bisection between the bracketing grid points (to
    1e-5, the same two-start inner fit); an end that cannot be located makes the scan inconclusive (Hessian error
    kept, warning). Changed verdict against the unreleased entry above only: `profile_interval_68` and
    `composition_table.fraction_uncertainty` widen to the profile's own interval (R7a's degenerate input: [0.7840, 1]
    instead of [0.7844, 1]). Never released.
  - `covariance_fit.py fit --covariance-from-samples`: the single-start poor-fit warning is judged on the reported
    `p_value` (the Hotelling value), not on the chi2 p-value with the uncorrected sample covariance.
- hep-statistics R7b, sci-fix registration (no code change): eight ledger entries in `docs/evidence/sci-fixes.json`,
  ISOTOPE-FRACTION-BOUNDARY-HESSIAN-ERROR (S1), COMBINE-MEASUREMENTS-NEAR-SINGULAR-UNWARNED,
  LOOK-ELSEWHERE-LOW-COUNT-ASYMPTOTIC-UNWARNED, TOY-FAILURE-RATE-UNWARNED, WBB-FIT-SMALL-EFFECTIVE-SAMPLE-STATUS,
  CALORIMETER-SHAPE-FIT-WARNINGS-DROPPED, COVARIANCE-FIT-SINGLE-START-POOR-FIT-UNWARNED and
  VALIDATE-POINT-ESTIMATE-DECORATIONS-MISSED (S2), none signed off; new advisories
  `docs/evidence/advisories/SFA-2026-071.json` to `SFA-2026-077.json` (the last entry has an advisory waiver: its
  check was never released); VALIDATION section HEPSTATS-R7B-SCIFIX.
- hep-statistics TST-1 (multivariate and unbinned goodness-of-fit and two-sample tests; no schema change): new skill
  script `skills/hep-statistics/scripts/two_sample.py` with four operations, `permutation` and `bootstrap` (k >= 2
  samples of unbinned, optionally weighted events in any number of coordinates; statistics energy, MMD with the
  label-free median bandwidth, kNN, and in one coordinate Anderson-Darling and Kolmogorov-Smirnov; p-values
  (1 + #{T_b >= T_obs}) / (B + 1)), `gof-reference` (exact Kolmogorov distribution, external parameters only) and
  `gof-parametric-bootstrap` (KS or AD, refitting every replicate when the parameters were fitted: the Lilliefors
  problem routes there). Negative weights are rejected; weights that vary within a sample route the permutation to the
  centered bootstrap of equal weighted distributions unless `joint-exchangeable` is declared; knn under the bootstrap
  is refused. New helper `core/stats/distribution_tests.py` (statistics, permutation and centered-bootstrap nulls,
  family fits; NumPy, SciPy for the family CDFs), new tool contract `contracts/tool_contracts/two_sample.json` (1.2.0;
  regenerated `core/stats/applicability_table.json`), new reference `skills/hep-statistics/references/two-sample.md`.
  `split_consistency.py` gains `--mode unbinned` (k-sample test of event lists through `two_sample.py`, with
  `--statistic`, `--calibration`, `--resamples`, `--scale`, `--applicability`; the output carries the
  `assumption_ledger`); the default `--mode gaussian` is unchanged. The "Goodness of fit" section of
  `inference-recipes.md` gains the unbinned and fitted-parameter cases; hep-ml's
  `robustness-and-distribution-shift.md` links the new reference. New test module
  `tests/skills/hep_statistics/test_two_sample.py`; preregistered studies (development record; source repository
  only) `docs/dev/hep-statistics-plan/studies/TST-1/uniformity.py`, `uniformity.prereg.json`, `power.py`,
  `power.prereg.json`.
  The centered bootstrap enforces its validated range: a smallest effective sample size below 100 is rejected (exit 2)
  unless `--allow-outside-validated-range` is given, and the output is then labeled `outside-validated-range`
  (`split_consistency.py --mode unbinned` gains the same option).
  Tied data: kNN takes its neighbours without reference to the event order (events tied at the k-th neighbour
  distance share the remaining places equally; unchanged without such ties), so its permutation test keeps its size on
  integer or rounded data; `gof-parametric-bootstrap` gains the `no-ties` warning of `gof-reference`, whose reason now
  says that ties against the continuous families make both tests anti-conservative.
  kNN distances are computed from the coordinate differences of each pair (exactly order-independent, coincident
  events exactly 0 apart), and its tied rows are evaluated in blocks (at most about 0.4 GB at 5000 integer events);
  the knn output gains `events_with_tied_kth_neighbour`. The `no-ties` reason now gives the size of the distortion
  and its growth with n (at small n it can be conservative).
  Correction (2026-12-08): "at most about 0.4 GB at 5000 integer events" holds for 5 distinct values (integers 0..4;
  `permutation_null` with 256 resamples, k = 5); with the same settings 2 distinct values need about 0.64 GB and
  5000 identical events about 1 GB, since the stored tied rows grow with the tie group. The preregistered retest of
  G-exponential-ad passes (VALIDATION.md HEPSTATS-TST1-UNIFORMITY3; the earlier uniformity verdict fail stays on
  record).
- hep-statistics R2 (toy harness connected to the model specification; no contract change): `core/stats/toy_ensemble.py`
  gains `run_model(spec, model, theta, evaluate, aux_obs=None)`, which runs the toys of any model-spec/1 model
  (`model.toy_generator(spec.kind, theta, aux_obs)`, the generator stream the model declares) through the unchanged
  loop, failure accounting, partition and merge, and adds a `model` record (implementation, data hash, stream, theta) to
  the result; `merge()` keeps that record and refuses parts whose records differ (results of `run()` merge as before).
  `run()` gains the optional `rng_factory` (default `random.Random`, so every existing caller is unchanged;
  `"numpy-pcg64"` = `numpy.random.default_rng(toy_seed(seed, i))`) and the helper `rng_factory_for(name)`. `EnsembleSpec`,
  `coverage()`, `coverage_gate()` and `partition()` are unchanged. The `template-fit` adapter
  (`core/stats/model_adapters.py`) gains a plug-in toy generator (`template_fit.bb_toy_draw`, factored out of `bb_toys`
  without changing its draw order: `bb_toys` output unchanged). `skills/hep-statistics/scripts/modulation_series_fit.py`
  registers the model-spec adapter `modulation-series` (a synthetic closure; kind `unconditional-prior`, `numpy-pcg64`)
  and `closure_model_spec(cfg, base)`; the `closure` command is factored into `_closure_setup`, `closure_draw` and
  `closure_fit` with identical output. Bit-identical coverage at the same seed and `EnsembleSpec` for the coverage-grid
  counting model, shape-limit's q-tilde test (four ensembles) and the modulation-series closure is tested in the new
  `tests/core/test_toy_ensemble_model.py` (which also carries model-spec ledger items through `result_artifact.py` to
  the publication gate, R1b's deferred test); the independent-seed agreement is a preregistered batch study
  (`docs/dev/hep-statistics-plan/studies/R2/independent_seeds.py` and `.prereg.json`, development record; source
  repository only). Documented in `core-stats-commands.md` (Toy ensembles; Model specification).
  After review: the `modulation-series` generator refuses a nonzero nuisance in theta (its prior draw would replace
  it), and its C(tau) is scaled to the closure truth, so coverage at theta away from the truth uses truth-scaled errors.

- hep-statistics GUIDE-SPLIT (developer-facing; user decision 2026-12-07, "Move script list"): the Skill scripts list
  of `skills/hep-statistics/references/core-stats-guide.md` (its two intro lines and every bullet, in the same order,
  with the same NumPy/SciPy markers and links) moves to the new reference
  `skills/hep-statistics/references/skill-scripts.md`, outside the quick load; the guide keeps the `## Skill scripts`
  heading (hep-detector pages link its anchor) with a one-line pointer that keeps the marker rule. The hep-statistics quick load (SKILL.md plus
  the guide, `tools/measure_entrypoints.py`) drops from 21,402 to 17,782 bytes (guide 10,034 to 6,414); no limit
  changes. `DependencyMarkers.test_markers_match_imports` reads the new reference with unchanged strength (every
  script listed, markers equal to module-level imports), a new `test_guide_points_to_the_list` checks the pointer, and
  the four Skill scripts claims of `tests/skills/test_documented_output_claims.py` name the new page. The page is
  linked from `core-stats-commands.md` (a registered hub) and `simcal.md`; README counts seventeen references;
  `docs/maintenance.md` says new scripts get their line in the new page, before its last bullet.
- hep-statistics TST-2 (multiple testing): new `skills/hep-statistics/scripts/multiple_testing.py`
  (subcommands `bonferroni`, `holm`, `sidak`, `bh`, `by`; adjusted p-values, and rejections with `--level`; the error
  rate controlled, FWER or FDR, is in the output) with its tool contract `contracts/tool_contracts/multiple_testing.json`
  (1.2.0, applicability declared: `p-values-in-unit-interval` reject; `bh-dependence` routes Benjamini-Hochberg to
  Benjamini-Yekutieli unless the input declares independent tests, PRDS of one-sided tests, or one-sided Gaussian
  statistics with non-negative correlations; `sidak-dependence` routes Sidak to Bonferroni unless the tests are
  independent or Gaussian as Sidak's and Slepian's inequalities need), new shared helper `core/stats/multiplicity.py`
  (one implementation of the five procedures, the Bonferroni, Sidak and intersection-union levels and the familywise
  rate) and new reference `skills/hep-statistics/references/multiple-testing.md` (which question FWER, FDR and the
  look-elsewhere correction each answer). `core/simcal/closure.py` `holm()` and hep-computing's `check_definitions.py`
  (`per_bin_alpha`, the cap option of `rounds_check`) now call the shared helper: same decisions; the Sidak level and
  the independent-rounds rate are computed without cancellation (differences at the last floating-point digit). New
  test module `tests/skills/hep_statistics/test_multiple_testing.py` (oracle against SciPy, BH false-discovery-rate
  toys, routes, ledger propagation, properties). `docs/capability-matrix.md` lists the five declared operations; the
  R6b check of that table now requires the R4 first ten among its rows instead of exactly them.
  `holm()` of `core/simcal/closure.py` keeps the same decisions for finite p-values in [0, 1] and now raises
  ValueError for NaN, out-of-range or non-numeric p-values (its callers pass floats). `multiple_testing.py` rejects a
  repeated name in the `pvalues` object (exit 2) instead of keeping the last value; a declared correlation matrix is
  that of statistics oriented so that large values reject. `docs/capability-map.json`: TST-2 added to the items of
  `fits-and-limits`.
- hep-statistics SEL-1 (efficiencies and ratios): new script `skills/hep-statistics/scripts/efficiency.py` (needs
  NumPy and SciPy), built on `pcl_efficiency_ratio.py` and `core/stats/batch_means.py`, with nine subcommands:
  `interval` (Wilson by default, Jeffreys, both with the Brown-Cai-DasGupta boundary modification, Wilson's guarded
  never to narrow the interval, which matters only below about 85% CL; Clopper-Pearson;
  Wald only on request, with a warning; a labelled one-sided bound at k = 0 or n), `coverage` (exact binomial
  coverage on the pre-registered grid, mean criterion cl - 0.02 `[Proposal]`), `weighted` and `weighted-bootstrap`
  (effective-sample-size method; signed weights or n_eff below 10 route to the event-level bootstrap, never clipped),
  `turn-on` and `turn-on-chi2` (binomial-likelihood erf turn-on fit; the chi2 fit routes to it at small counts),
  `corrected-yield` (sum of n_b/eps_b with count and efficiency variances, events of one efficiency bin treated
  together), `ratio` (Fieller; shared events without a correlation are refused) and `poisson-ratio`. New tool
  contract `contracts/tool_contracts/efficiency.json` (1.2.0) with an applicability block per operation (regenerated
  `core/stats/applicability_table.json`; nine rows in the Applicability declarations table and a capability row in
  `docs/capability-matrix.md`). Tests `tests/skills/hep_statistics/test_efficiency.py`; pre-registration
  `docs/dev/hep-statistics-plan/studies/SEL-1/exact-coverage.prereg.json` (development record). hep-measurement
  `histograms-efficiencies.md` gains paragraphs on interval choice, weighted events, turn-on fits, corrected yields and
  ratios, with a link to the new section "Efficiencies and ratios" of hep-statistics `core-stats-commands.md`;
  `applicability.md` names the new operations.

- hep-statistics INF-2 (resampling): new `core/stats/resample.py` (standard library) with `bootstrap` (percentile
  and BCa; BCa endpoints equal `scipy.stats.bootstrap(method="BCa")` on identical replicates), `block-bootstrap`
  (moving block and stationary, block length and rule recorded), `m-out-of-n`, `parametric-bootstrap` (gaussian,
  exponential, uniform), `jackknife` (t interval; for the mean the Student-t interval of hep-ml's
  `compare_model_runs.py`) and `permutation` (exact up to 200000 arrangements, else p = (1 + k)/(B + 1)). Its six
  operations declare applicability conditions in the new tool contract `contracts/tool_contracts/resample.json`
  (regenerated `core/stats/applicability_table.json`) and write the `assumption_ledger`; `bootstrap` routes
  in-process to `block-bootstrap` (serial correlation of a sequential sample), `parametric-bootstrap` (maximum,
  minimum), `m-out-of-n` (estimate near a declared bound) and `jackknife` (mean of fewer than 10 values). New
  reference `skills/hep-statistics/references/resampling.md` (linked from `core-stats-commands.md`, section
  `resample.py`; caps row added). New tests `tests/core/test_stats_resample.py` and
  `tests/core/test_resample_applicability.py`; the capability-matrix applicability table lists the six operations
  (its test now requires the R4 first ten among the rows). No existing tool's output changes.
- hep-statistics INF-2, coverage studies: the pre-registered studies pass (BCa for the mean within ±0.02 of nominal
  for Gaussian n = 100 and exponential n = 200; moving-block percentile at least nominal − 0.03 for AR(1) n = 2000 up
  to rho 0.2 at 68% and 0.3 at 95%; the i.i.d. bootstrap undercovers, 0.853 at rho 0.3, 95% CL). The measured coverage
  replaces "pending" in the applicability notes of `resample.json` (`bootstrap`, `block-bootstrap`) and fills the
  validated-range table of `resampling.md` (VALIDATION HEPSTATS-INF2-STUDIES). The `core-stats-guide.md` Exit-codes
  table gains the `resample.py` row; reference inventory regenerated.
- hep-statistics INF-2, independent-review fixes (amends the two entries above): `resample.py bootstrap` no longer
  routes to `m-out-of-n` near a declared parameter bound; `interior-parameter` now warns (status unchanged), naming the
  Neyman or Feldman-Cousins construction, and the clipped interval is reported. The equal-tailed m-out-of-n interval
  undercovers there (0.53 to 0.77 at 95% CL for the mean of 400 Gaussian values, true value 0.5 to 3 standard errors
  from the bound, against 0.92 to 0.96 for the clipped percentile interval); `m-out-of-n` runs only when asked for and
  then warns through the new condition `boundary-coverage`. `bootstrap --m` is removed (it only served the route).
  Operations that ignore declared `parameter_bounds` (a route to `block-bootstrap`, `parametric-bootstrap`,
  `jackknife`) say so in a warning. The `validated-dependence` reason states that 68% CL is validated only to lag-1
  autocorrelation 0.2. The study `verdict` subcommands read the merge file directly. New slow test
  `tests/core/test_resample_boundary_coverage.py` (VALIDATION HEPSTATS-INF2-REVIEW-FIXES).
- hep-statistics INF-2, near-bound coverage measured by the new slow test (1000 toys per point; amends the entry above):
  clipped percentile 0.946 to 0.949, m-out-of-n 0.519 to 0.763 at 0.5 to 3 standard errors from the bound;
  `resampling.md` and the contract notes now give these values (VALIDATION HEPSTATS-INF2-BOUNDARY).
- hep-statistics UNC-1 (corrections for covariances estimated from samples): `covariance_fit.py fit` gains
  `--covariance-from-samples N` with `--sample-mean estimated|known`, `--parameter-errors
  exact|dodelson-schneider|percival` and `--shrinkage ledoit-wolf`, and the new subcommand `fit-sellentin-heavens`.
  The input may give the replicas (`cov_samples`, `cov_samples_mean`) instead of `cov`. fit applies the Hartlap factor
  to chi2 (`chi2_uncorrected` keeps the plain value) and the exact linear-Gaussian parameter-error factor (or
  Dodelson-Schneider or Percival), stating which covariance it multiplies; an approximation more than 10% `[Proposal]`
  off the exact factor is replaced by the exact factor, with a warning. Where Hartlap is undefined or N/p is below 3
  `[Proposal]`, it routes the chi2 report to Sellentin-Heavens (ledger `method-switched`). With few replicas per
  dimension the parameter errors stay the exact frequentist ones. Where Hartlap is undefined, and in
  `fit-sellentin-heavens`, `theta_errors` are the Bayesian curvature of the Sellentin-Heavens posterior (labelled as
  such; they undercover at small N/p) and `theta_errors_frequentist` the exact errors. `p_value` is Hotelling's T^2
  value. The output adds `sample_covariance` and `theta_errors_uncorrected`. Ledoit-Wolf runs warn that nothing
  corrects them. The replicas' Gaussianity check uses the D'Agostino skewness and Anscombe-Glynn kurtosis tests
  (closed form, NumPy only; not checked below N = 8 and N = 5).
  New declared conditions of `covariance_fit.json` (operation `fit`, new operation `fit-sellentin-heavens`):
  `data-not-a-replica`, `samples-exceed-dimension` (refuse), `data-independent-of-samples` (the first declared check:
  it warns until declared with `--applicability`), `samples-gaussian` (0.01 `[Proposal]`), `model-linear-in-parameters`,
  `parameter-error-approximation` (10% `[Proposal]`), `shrinkage-not-bias-corrected` (warn), `hartlap-defined`,
  `hartlap-samples-sufficient` (N/p >= 3 `[Proposal]`) (route). Without `--covariance-from-samples` nothing changes.
  New files: `core/stats/sample_covariance.py` (helper, no CLI; its Hartlap factor about the sample mean calls
  `core/simcal/likelihood.py` `bootstrap_report_factor`), `tests/core/test_sample_covariance.py`,
  `tests/skills/hep_statistics/test_sample_covariance_fit.py`, `tests/skills/hep_statistics/test_sample_covariance_acceptance.py` and
  `test_sample_covariance_coverage.py` (slow tier). The capability-matrix applicability test now requires the R4 ten among the declared operations
  rather than equal to them. Contracts version unchanged (tool-contract instance data only).
- hep-statistics R7a (numerical-guard core; contracts 3.31.0, minor, from 3.30.0): `core/stats/fit_diagnostics.py`
  gains the Hessian rules (`hessian_report`: classes positive-definite, ill-conditioned, singular, indefinite on the
  unit-diagonal Hessian, with the rounding noise of the finite differences counted as zero), the second-order boundary
  conditions (`boundary_minimum`: a weakly active bound needs the full Hessian, the bounded parameter included,
  positive definite), a standard-library multistart (`multistart`, `start_points`, `n_starts`, the form of simcal's
  section 7.4 starts and basins) and the identifiability profile scan (`profile_scan`); `core/stats/_caps.py` gains
  `refuse` for caps that are not overridable (kinds `numerical-accuracy`, `partitioning`), used by the Poisson mean
  cap of `likelihood_limits.py`. Visible output changes: a failed fit's reasons (also those hep-detector's
  `calorimeter_resolution.py --shape-fit` reports) add `hessian_negative_eigenvalue` or `hessian_singular` beside
  `hessian_not_positive_definite`; `fit_diagnostics` of `likelihood_limits.py` and of
  `adapters/pyhf-combine/assets/backend_comparison.py` lists converged fits with the warning
  `hessian_ill_conditioned` under `warnings` (absent when none), the new events `boundary_weakly_active` and
  `boundary_hessian_singular`, the failure reasons `boundary_second_order_violated` and `boundary_hessian_singular`
  at `mu = 0`, and its criterion text names the second-order check; `FitResult.as_dict` adds `warnings` and
  `hessian`; the mean-cap refusal names its kind. Changed verdicts: hep-measurement's `isotope_fraction.py fit` now
  fits each bin from the three Barlow-Beeston starts of `template_fit` (it used one start and could stop where a
  trapped naive fit left it, the SFA-2026-063 class: 4.2 to 32 sigma below the maximum with status ok on the
  reproducer toys; unchanged bit for bit where no other start is deeper by more than 0.05 in ln L) and warns for every
  bin whose fit outcome is `converged-at-boundary` or `covariance-warning`; `covariance_fit.py` refuses (exit 1) a
  parameter on a weakly active bound whose full Hessian is not positive definite. The statistical-result gains the
  optional `identified` and `identifiability` fields (overlay `contracts/schemas/ext_statistical_result_v3_31.json`;
  `identified: false` without `identifiability.method` is unresolved, `stats.identifiability_untyped`), copied by
  `result_artifact.py`; current fixtures, templates and `make_artifacts.py` constants move to 3.31.0. New test
  modules `tests/core/test_numerical_guards.py` and `tests/core/test_fault_injection.py` (the plan's fault classes on
  the existing tools; two escapes left for R7b, listed there).
- hep-statistics R7a, after the independent review (amends the entry above): the Hessian's zero tolerance is three
  times the noise measured from the finite-difference estimates at steps h and 2h (it was ten times a worst case
  4 eps |f| / h^2, which classed well-conditioned Hessians at large |f| as singular), and the ill-conditioned limit
  is a condition number of 1e6 (was 1e8, below the resolution of the numerical Hessian). `boundary_minimum` checks
  several bounds jointly (positive definite, or a copositive Schur complement over the weakly active bounds), with a
  bound step 1e-4 / min(scale, 1); `covariance_fit.py` checks all its active bounds in one call (two weakly active
  bounds that pass one at a time, chi2 = (1 - 1.5 a b)^2 + a^2 + b^2 at a = b = 0, are now refused; the message
  names every bound). `profile_scan` counts converged points only, measures the rise from the profile minimum and
  reports `below_x_hat`. A statistical-result with `identified: false` and a numeric point estimate or error in
  `results` is unresolved (`stats.unidentified_point_estimate`). Visible output changes besides: `fit_diagnostics`
  of `likelihood_limits.py` gains the event `boundary_weakly_active` where `mu = 0` is weakly active, and the warning
  `hessian_ill_conditioned` where the step cannot resolve a parameter's curvature (a signal much below the
  background's fluctuation); the reasons of failed fits in `propagation_fit.py` (and the examples that call it:
  `pbar-r2-setup1/r2_driver.py`, `pbar-dm-search/p2_likelihood.py`, `propagation-fit`, `bc-propagation-fit`,
  `bc-usine-reproduction`) also gain `hessian_negative_eigenvalue` or `hessian_singular`; hep-detector's
  `calorimeter_resolution.py --shape-fit` reports more `minimizer.calls` (the noise estimate evaluates the Hessian a
  second time: 297 instead of 257 on the shipped example), its fit unchanged.
- hep-statistics R7a, after the re-review (amends the two entries above): the measured Hessian noise is floored at
  the rounding of one evaluation, eps max(1, |f|) / (h_i h_j), so an exactly flat direction is never classed
  positive definite because one draw of |H(h) - H(2h)| was small; an entry not defined at the doubled step falls back
  to 4 eps |f| / h^2. A converged fit whose smallest eigenvalue is below three times that floor now carries
  `hessian_ill_conditioned` (for example correlation 0.99 at |f| = 1e6). `boundary_minimum` does not decide
  copositivity above 12 weakly active bounds or with a non-finite entry (reason `boundary_hessian_singular`, profile
  scan). `stats.unidentified_point_estimate` applies only to the parameters of interest and
  `identifiability.parameters` (their name, or with `best_fit_`, `hat_`, `_hat`, `_err`, `_error`, `_uncertainty`,
  `_sigma`).
- hep-statistics R7a, after the verification review (amends and corrects the three entries above): the
  `hessian_ill_conditioned` warning fires on a converged fit whenever the smallest eigenvalue of the unit-diagonal
  Hessian is below about 3 eps max(1, |f|) / h^2, which is wider than the one example given above: a correlation of
  0.95 at |f| = 1e6, and every correlation from 0.5 up at |f| = 1e7, now warn (after the step-8 amendment only 0.9 and
  above at |f| = 1e7 warned); the status is the FORK's in every case (converged, or failed for correlation 0.99 at
  |f| = 1e7). Correction: a Hessian entry not defined at the doubled step falls back to 4 eps max(1, |f|) / h^2, not
  4 eps |f| / h^2. Sci-fix `ISOTOPE-FRACTION-TRAPPED-START` (S1, C2, D3; `docs/evidence/sci-fixes.json`) registers
  the `isotope_fraction.py` single-start fix of the first entry, with the new advisory
  `docs/evidence/advisories/SFA-2026-069.json` (affected from 0.14.0; no fixed release yet).

- hep-statistics R4 (decision tree): the Step 0 table of `skills/hep-statistics/SKILL.md` reads as a decision tree
  (question type, then construction, then tool) in the same table format, with new routes for goodness of fit
  (`sensitivity_and_gof.py gof`, `likelihood_limits.py shape-gof`), model comparison, simulator parameter calibration
  (`simcal_chain.py check`, `p4`), PDF set updates, unbinned fits, the in-v1 charge-sign transition fit
  (`modulation_series_fit.py c90-fit`), Asimov sensitivity (`sensitivity_and_gof.py asimov-z`), efficiency intervals
  (`pcl_efficiency_ratio.py efficiency`) and the cutflow handoff to hep-measurement; a count with known
  background defaults to Feldman-Cousins (`cls-limit` when one-sided by plan). The `--allow-outside-validated-range`
  help of `core/stats/_caps.py` points to the caps table's new place. New reference
  `skills/hep-statistics/references/simcal.md` (the simcal entry page; the guide's simcal link points to it). The caps
  table, helper notes and "Not implemented" moved from `core-stats-guide.md` to `core-stats-commands.md` (`## Caps`,
  Conventions in detail, `## Not implemented`), and the Workflow and Handoffs of `SKILL.md` to `inference-recipes.md`
  ("Workflow for a new model"): the quick-question load falls from 25,599 to 21,402 bytes, the description from
  1,020 to 991 characters. Capability-map row `simulator-parameter-calibration` and its capability-matrix row; 25
  routing cases `r4-*`; new test module `tests/skills/hep_statistics/test_step0_decision_tree.py`.

- **Sci-fix F03 evidence raised to D2 (hep-statistics task, package Q1)**: the new oracle `tests/core/test_stats_f03_limit_oracle.py` compares `shape-limit`'s asymptotic upper limit with a SciPy-only profile likelihood unless the result is reported failed; it fails by assertion on the fix's parent `1d42271a` (a saddle taken as a conditional minimum, limit 4.49 instead of 4.72, no status) and passes on the fix `9f1ee4a9`. F03 moves from C2 D1 to C2 D2 (`docs/evidence/sci-fixes.json`; VALIDATION SCIFIX-F03-D2). No tool behavior, advisory or signed-off entry changes.

- hep-statistics R6b (applicability declarations and the assumption ledger; contracts 3.32.0, minor, from 3.31.0;
  tool contract 1.2.0; design `docs/dev/hep-statistics-plan/R6a-design.md`, user-confirmed 2026-12-07). Tool
  contracts gain a per-operation `applicability` block (`method`, `conditions` with one `on_fail` each: reject,
  refuse, fail, route, calibrate, warn; the shared conditions `davies`, `ensemble-consistency`, `flip-flopping`,
  each stated as applying or not with the reason; `validated_range`; `validated_by`), checked by
  `contracts/tool_contract.py` (codes `tool.needs_1_2_0`, `tool.applicability_empty`, `tool.shared_unaddressed`,
  `tool.on_fail_unbacked`, `tool.route_target_missing`, `tool.route_not_executable`, `tool.route_cycle`,
  `tool.calibration_input_missing`, `tool.calibration_input_unknown`, `tool.threshold_missing`,
  `tool.applicability_kind`, `tool.condition_duplicate`, `tool.applicability_table_stale`). New files:
  `core/stats/applicability.py` (the run-time checker, standard library only), `core/stats/applicability_table.json`
  (generated from the contracts by the new `tools/build_applicability_table.py`; core never reads `contracts/`),
  `contracts/schemas/ext_statistical_result_v3_32.json` (the typed `assumption_ledger`), six tool contracts
  `contracts/tool_contracts/{poisson_diagnostics,likelihood_limits,statistical_toys,covariance_fit,
  combine_measurements,sensitivity_and_gof}.json`, the reference `skills/hep-statistics/references/applicability.md`
  (linked from `core-stats-commands.md`, registered as a hep-statistics hub in `tools/wiring_known_gaps.json`), and
  the tests `tests/core/test_applicability_tools.py` and `tests/contracts/test_applicability_contracts.py`.
  Migrated (the first ten Step 0 default tools): `poisson_diagnostics.py cls-limit`, `fc-interval`;
  `likelihood_limits.py profile-cls`, `profile-significance`, `shape-limit`; `statistical_toys.py unfold-scan`,
  `ratio-cov`; `covariance_fit.py fit`; `combine_measurements.py`; `sensitivity_and_gof.py gof`. Each takes
  `--applicability FILE` (overrides with a justification, declarations, the sidedness decision record, label
  evidence; without it nothing changes) and prints `assumption_ledger`, on refusals and failures too. Visible output
  changes (additive keys, R6a-design Q2 and Q6): `warnings` entries where a warn condition fires (`background-known`
  for `--sigma-b` in `cls-limit` and `fc-interval`, `gaussian-constraint-width` above sigma_b / b = 0.5 [Proposal]
  in `profile-cls` and `profile-significance`, `asymptotic-counts` below 10 expected background events in a bin
  [Proposal] in `shape-limit`, `scan-minimum-interior` in `unfold-scan`, `zero-denominator-fraction` in `ratio-cov`,
  `covariance-conditioning` above 1e10 and `multiplicative-mode-not-data` in `covariance_fit.py fit`,
  `toy-fit-failures` and `chi2-expected-counts` in `gof`); `gof` adds `min_fitted_expectation` and
  `min_observed_count`, and a `--min-expected` other than 5 is recorded as a threshold override; reject conditions
  checked before the run name the condition in the error. No exit code changes for inputs that ran before, except
  that a malformed `--applicability` file is rejected (exit 2). `combine_measurements.py --help` starts with an
  argparse-style usage line. `likelihood_limits.shape_toy_generator` takes an optional `record` list (the generation
  points, for the ensemble check). Vocabularies: `ledger_actions` (none, warned, method-switched, calibrated,
  declared); the sticky artifact labels `optimization-biased` and `component-unclosed` (also in `core/status.py`
  `ARTIFACT_LABELS` and `result_artifact.py --label`; a consumer drops one only with a passing ledger item
  `optimization-bias` / `component-closure` carrying an `evidence_ref`); capability statuses `robust` and
  `benchmarked` (grades 5 and 6, also in `contracts/registry.py` `DEMONSTRATED`), every capability status now
  described. `result_artifact.py` copies the CLI's `assumption_ledger` into `extension.assumption_ledger`, and an
  incomplete run whose only reason is `calibration-not-done` is written `fit_status: converged` (the ledger holds the
  gate). **Publication gate change (all statistical results, whatever their version):** a statistical-result without
  `extension.assumption_ledger` is now `unresolved` (`gate.ledger_missing`); regenerate it with a migrated tool or
  add the ledger (an empty list when no assumption applied). Further reasons `gate.ledger_fail_open`,
  `gate.ledger_not_checked`, `gate.ledger_inconclusive`, `gate.ledger_override_unjustified`,
  `gate.ledger_override_unreviewed`, `gate.ledger_declared_unreviewed`, `gate.ledger_review_unchecked`,
  `gate.ledger_review_hash_mismatch` (failed), `gate.ledger_evidence_unchecked`, `gate.ledger_evidence_hash_mismatch`
  (failed), `gate.ledger_decision_unbound`, `gate.optimization_biased`, `gate.component_unclosed`; the gate output
  adds `ledger_summary`. Validation rules `stats.ledger_duplicate`, `_declared`, `_switch`, `_calibrated`, `_warned`,
  `_override`, `_optional` from 3.32.0 (and with `--strict`). Current fixtures, templates and `make_artifacts.py`
  constants move to 3.32.0. `docs/capability-matrix.md` adds the two status words and the "Applicability
  declarations" table (the first ten operations, declared).

- hep-statistics R6b, independent-review fixes (supersede the statements of the entry above where they differ).
  **Exit-code changes:** **`likelihood_limits.py shape-limit` with an expected background below 10 [Proposal] in its
  smallest bin and neither `--toys` nor `--cls-toys` now exits 3 (`incomplete`, `incomplete_reasons:
  ["calibration-not-done"]`) instead of 0** (`asymptotic-counts` is a calibrate condition, not warn: `--toys`
  calibrates the asymptotic limit at the limit, `--cls-toys` replaces it by the toy CLs limit, action
  method-switched); **`shape-limit --toys` whose calibration at the limit is `unresolved` (or `inapplicable` without
  `--cls-toys`) now exits 3** (`calibration-undecided`, `calibration-not-applied`); **`likelihood_limits.py
  profile-significance` below 10 expected background events whose toy calibration verdict is `unresolved` now exits 3
  (`calibration-undecided`) instead of 0**; in general a calibrate condition whose calibration fails with no
  calibrated value to replace the approximate one, or does not decide, makes the run `incomplete`, exit 3 (spec Part B
  3.6), and `result_artifact.py` still writes it `fit_status: converged` when those are its only reasons (the ledger
  holds the gate). A run that is incomplete for its own reasons (failed toy fits) adds `run-incomplete` to
  `incomplete_reasons`, so it is never taken for a calibration-only incomplete. When several conditions fire the
  status is the worst (refused, failed, incomplete, ok) whatever their order. A computed value that is NaN or infinite
  now fails its check (true/false checks included); `--applicability` `"holds": false` now makes a passing condition
  fail. `covariance_fit.py fit`: the refusals carry their condition on `CovFitError.condition` (no message matching),
  so the active-set and second-order KKT refusals and a non-finite grid chi2 now give the `fit-converged` ledger item,
  and the new refuse condition `grid-minimum-inside` covers the grid-edge refusal (exit 1 as before). The
  ensemble-consistency check now reads the toys the operations' own loops generate (`profile_significance`,
  `profile_cls` through `_cls_at`, the `shape_limit` toy loop, `_toy_cls`; new `likelihood_limits.ToyRecord`, an
  optional `record` argument of those functions; `ensemble_sample_1` and the resampling helper are removed) against
  the conditional fit refitted on the data; `ensemble_kinds` accepts NumPy rows. The `gate.ledger_missing` message
  names `skills/hep-statistics/references/applicability.md` and says that `[]` is honest only for a tool without
  declared conditions (a 3.31 result that passed before is unresolved for this reason alone).
  `sensitivity_and_gof.py` no longer changes `sys.path` or the bytecode setting when imported. The capability-matrix
  row of `combine_measurements.py` is named as in R4 (no operation name). The committed
  `examples/stats-benchmarks/published-likelihood-sbottom/output/artifact_validation.json` is regenerated (validator
  and gate re-run over the committed artifacts: it adds `gate.ledger_missing` and `ledger_summary`).

- hep-statistics R1b (shared model specification, model-spec/1; contracts 3.33.0, minor, from 3.31.0; 3.32.0 is
  reserved for R6b; CORE_VERSION 2.3.0): new `core/stats/model_spec.py` (standard library only): a model
  specification with a parameter table, NLL = -ln L with its declared constants, a toy generator returning
  `Toy(main, aux, theta_gen)` for the four ensemble kinds, a data hash `model-data/1`, ledger items in the R6a item
  form (`source: model-spec`, `result: not-checked`), and three builtin models (`binned-poisson` with Gaussian,
  log-normal and Poisson constraints; `binned-poisson-bb` with per-bin Barlow-Beeston profiling; `gaussian-chi2`
  with the families constant, line and broken-power-law); `core/stats/model_adapters.py` registers adapters for
  `likelihood_limits.py`'s shape model and `template_fit.py` (naive and Barlow-Beeston). Adapters registered by
  existing tools: `covariance_fit.py` (`covariance-fit`), `adapters/unbinned-fit` (`unbinned-gauss-exp`),
  `adapters/pyhf-combine/assets/model_card.py` (`pyhf-workspace`, needs pyhf; pyhf is not installed by this
  change) and `examples/stats-benchmarks/coverage-grid/run.py` (`counting-on-off`; its generator becomes the named
  `counting_draw`, output identical). Contract: `statistical_model.json` accepts the spec form (`schema:
  model-spec/1`, `parameters`, `nll`, `generator`, `properties`, `metadata`, `mode`; constraint form
  `user-supplied`); the card form's required fields are checked in Python (`check_model_form`) with the same code,
  path and message as before (`schema.required`), never `schema.any_of`. New codes: `stats.model_spec_version`
  (a model-spec field in an artifact older than 3.33.0, also with --strict), `stats.model_spec_capability_not_declared`
  (warning; capability `stats:model-spec`), `stats.model_parameter_duplicate`, `stats.model_parameter_bounds`,
  `stats.model_unknown_parameter`, `stats.model_constraint_unknown`, `stats.model_constraint_parameter_mismatch`,
  `stats.model_fixed_constrained`, `stats.model_boundary_unbounded`, `stats.model_user_constraint_not_executable`,
  `stats.model_opaque_kind`, `stats.model_poi_role` (errors), `stats.model_dropped_terms_missing`,
  `stats.model_normalization_error_missing` (unresolved); publication gate `stats.model_data_hash_missing` for a
  spec-form model without `nll.data_sha256`. Visible change for existing artifacts: a card carrying an unknown key
  `metadata` whose value is not an object now gets `schema.type` (the key is now declared); every other outcome of
  the 98 compared cases is unchanged. `model_card.py check` refuses a spec-form document without channels
  (`CardRefused`, exit 2) instead of a `KeyError`. Current fixtures, templates and `make_artifacts.py` constants move
  to 3.33.0. New test modules `tests/core/test_model_spec.py`, `tests/core/test_model_spec_consistency.py` (five
  models through their tools and the builtins agree within the R1 tolerance) and
  `tests/contracts/test_model_spec_contract.py`; the toy-CLs agreement is a preregistered batch study
  (`docs/dev/hep-statistics-plan/studies/R1b/`, development record; source repository only).

- hep-statistics R1b, after the independent review (amends the entry above): the compatibility statement covers the
  whole class of old cards that change outcome: a card that already carried a key the spec form now declares. An
  object-valued `metadata` or `properties`, or `schema: "model-spec/1"`, gets `stats.model_spec_version` (error) in an
  artifact older than 3.33.0; a non-object `metadata`, `parameters` or `nll` gets `schema.type`, and that shape error
  suppresses the statistical semantic findings (for example `stats.coverage_untyped`); `mode: "fast"` gets
  `schema.enum` and `stats.model_spec_version`. Cards without these keys keep their findings; a missing field is
  still `schema.required`, now listed after the schema findings. `contracts/vocab/core.json` changes only in
  `contracts_version`. Model layer: the `likelihood-limits-shape` adapter refuses non-integer counts (it rounded them);
  the `template-fit` adapter evaluates a yield of exactly 0 (naive; +inf for Barlow-Beeston, where `template_fit`'s
  likelihood is discontinuous at 0: it drops the template's MC term); `generator.provides: false` and
  `generator.kinds` are applied; a NaN parameter and an NLL of -inf raise `ModelEvaluationError`; `nll.family` must
  match a builtin's family; re-registering an adapter id compares module and qualified name. New adapter
  `tail-extrapolation` (`tail_extrapolation.py`, the control-region fit; its plugin loading moves into a function,
  behaviour unchanged). The Poisson constraint's `unconditional-prior` draw is documented as the posterior under the
  scale prior 1/f.

- hep-statistics R1b, correction to the amendment above: a NaN parameter is again +inf (outside the domain), not
  `ModelEvaluationError`. `newton_fit` reaches NaN points through inf arithmetic in a step and rejects them; raising
  there made 0.7-1.2% of the toy-CLs study's builtin fits fail (pilot job 8219187). A NaN or -inf NLL still raises.

- hep-statistics R1b, correction found when merging R6b: re-registering an adapter id now compares the factory's
  source file (resolved path) and qualified name, not its module name, so a script loaded by path under another
  module name (as `tests/core/test_applicability_tools.py` loads `covariance_fit.py`) registers its adapter again
  instead of being refused; a different factory under the same id is still refused.

- Script `STATUSES` lists follow contracts 3.32.0 (hep-statistics task, orchestrator fix FIX-STATUSES): R6b added the
  artifact statuses `optimization-biased` and `component-unclosed` to `contracts/vocab/core.json` but not to the 27
  script-local copies, so `test_hep_detector_audit`, `test_cli_contract` (hep-measurement) and `test_audit_cli_contract`
  (hep-ml) failed. The 26 lists now carry both values: `--status` accepts them in 20 hep-detector and hep-measurement
  scripts and 4 hep-ml scripts (`check_geant4_study.py` and `geant4_benchmarks.py` already took `--status` from
  `core/status.py`), and `calorimeter_resolution.py`, `multiple_scattering.py` and `pileup_reweight.py` also accept
  them as the status of an input file. `train_emulator.py` keeps its 6-value list for training-set records. `test_hep_detector_audit` subprocess hang guard
  raised from 10 s to 60 s: 10 s failed on loaded nodes for scripts that finish in about 1 s alone; a hang still fails.
- `plugin_release()` (`core/protected/identity.py`, re-exported by `contracts.identity`) no longer hashes the whole
  bundle when the tree already differs from its recorded manifest in paths, sizes, modes or file type (hep-statistics
  task, orchestrator fix FIX-AUDIT-TIMEOUT, user approval 2026-12-07). In a development tree it reads the manifest of
  the last release, which never matches, and hashed about 5,800 files first: about 130 s on a fresh worktree of a
  shared file system, so `build_response.py` exceeded the 60 s hang guard of `test_hep_detector_audit` in batch
  runs. The pre-check takes about 1 s there. Results are unchanged: a matching tree is still fully hashed by
  `verify()` and keeps its release and digest, and every mismatch the pre-check finds also gave unreleased/unknown
  before (`verify()` reported "different", or refused a symlink or other non-regular file with `RefusedFile`).
  `verify()` and `generate()` are unchanged. New tests in `tests/contracts/test_identity_and_versions.py`
  (`ReleaseIdentityPrecheck`): no file is hashed for a mismatching tree (including a symlink of the same size and
  mode, caught only by the file type), and the result equals the full `verify()` in 12 cases.

## 0.77.0 (2026-12-06)

Minor release (PRs #461 to #464); contracts 3.30.0 (from 3.29.0, bumped in PR #463: the `cr_provider` observables
and axes and the `solar_modulation_models` tool contract), `CORE_VERSION` 2.2.0 (from 2.1.0, minor: `core/provider`
gains the period grammar of `periods.py` and the observables and axes of a provider declaration), profiles
`experiment:ams-02` 2.3.0 (from 2.2.1), `theory:heliospheric-modulation` 0.2.0 and `theory:cr-secondary-antiprotons`
0.2.0 (from 0.1.1), the `cr-propagation` adapter 0.5.0 and the `batch-schedulers` adapter 0.2.0 (bumped in PR #463),
other adapters unchanged. **The AMS-02 cosmic-ray flux fits campaign (`crflux` entries below, plan r15)**: solar
modulation series fits, covariance sets, provider fits with USINE and DRAGON2, the p̄/p and dark-matter tooling, and two
capability-map rows in v1 (`positron-flux-source-term-fits`, `lepton-charge-sign-transition-fits`, each with the stated
limits of its VALIDATION section). The profile `theory:cr-positron-phenomenology` 0.1.0 ships but is not registered: it
declares `core` `>=1.0,<2.0`. **Known limit of the opt-in C90 `stage1: "per-bin"` mode**: when one bin's transition
is undetermined, whether that bin's own fit meets the EDM rule depends on the BLAS kernels (it does under OpenBLAS's
SkylakeX kernels, not under Haswell or Zen, as on CPUs without AVX-512); where it does not, the fit stops with
`stage-1-not-converged` instead of entering the bin with its near-zero weight (the default joint form is not affected;
a tool fix is a follow-up). R4's golden test compares to 1e-3 absolute plus 1e-6 relative on every platform. **G5 is confirmed for `g4sim_digi`**, which now runs only on Linux x86_64. No sci-fix
entry or advisory changes. The upload package ships the newest 30 release manifests (0.51.0 to 0.77.0 in this release).
No committed output is regenerated.

- **Phase-3 Geant4 products with the current state ids (development records, A71)**: T8's phase-3 part E reads a copy of
  the phase-3 Geant4 products whose 71 state files the phase-3 tool regenerated under the current schema id (the
  Geant4 output and every told record unchanged), so its 10 `zdc_fit_g4` tasks pass again instead of being refused
  with `simcal.legacy_schema_id_removed` (A59, A61). No shipped code changes. Evidence: VALIDATION SIMCAL-P3-PRODUCTS.
- **`g4sim_digi` runs only on Linux x86_64 (task g4sim-digi)**: a plan with `evaluator.digitizer: g4sim_digi` is refused
  on any other host (`evaluator.digitizer_platform`), and `digi-assess` finds such a host ineligible. On macOS arm64,
  Python's `math.lgamma` is compiled with fused multiply-adds and differs in its last bit from the unfused algorithm that
  `g4sim_digi` follows, so a large-mean Poisson draw can differ from Python; the host self-check does not catch it.
  The C++ is unchanged (G5's source hash stands). 0.76.0 is not affected: it refuses unconfirmed `g4sim_digi` on every
  host. Evidence: VALIDATION G4SIM-DIGI-PLATFORM.
- **G5 confirmed for `g4sim_digi` (task g4sim-digi)**: the maintainer confirmed G5 for the source hash of 0.76.0's
  `g4sim_digi` (`60a8ab25…`); `g4sim_digi/g5_confirmed.txt` holds it, so a plan may now choose `evaluator.digitizer:
  g4sim_digi` (still through `HEP_G4SIM_DIGI_BIN`, after the host self-check) and `digi-assess` no longer stops at G5
  for that build. Python stays the default and the normative reference. Evidence: VALIDATION G4SIM-DIGI-G5.

- **ams-02 profile: the reconstruction page no longer links to a missing software module.** `modules/methods/reconstruction-and-data-quality.md` pointed to `../software/api-usage.md`, which this profile has never held; the sentence now names the companion profile `experiment:ams-02-private` (plugin `ams02-research`) as the source of AMS Offline library usage, as the working rules and `profile.json` already say. Profile version unchanged (2.2.1): no fact, claim or rule changes. `tests/tools/test_shipped_links.py` has no known-broken links left.
- crflux CP1: the capability-map rows `positron-flux-source-term-fits` (R3) and `lepton-charge-sign-transition-fits`
  (R4) enter v1 (maintainer, 2026-12-06), each with the stated limits of its VALIDATION section; their four routing
  cases (`v1-r3-positron-1/2`, `v1-r4-transition-1/2`) become direct hep-statistics cases instead of limited-support
  ones. The CRFLUX-V1 entry below records the rows as added outside v1.
- crflux g3 (escalation 29): `tests/core/test_provider_g3.py` splits the AMS-02 dataset half of
  `test_labels_in_use_are_admitted` into `test_ams02_dataset_periods_are_admitted`, skipped when the AMS-02 profile is
  absent, so `check_ams_optional` no longer fails on an empty label set. The USINE modulation label is still checked
  in every copy.
- crflux v1: two capability-map rows for the reproduction tracks that passed (cr-flux-fits V1, D12), both owner
  hep-statistics and outside v1 until CP1: `positron-flux-source-term-fits` (R3, PRL 122, 041102) and
  `lepton-charge-sign-transition-fits` (R4, C90), each with English and Traditional Chinese limited-support routing
  cases (`v1-r3-positron-1/2`, `v1-r4-transition-1/2`). R1 and R2 are partial reproductions and get no row. The
  `propagation-global-fits` row is unchanged (Q9); no SKILL.md description or v1 flag changes. The map table and the
  v1-scope block of `docs/routing-contract.md` are regenerated by `tools/capability_map.py --write` (escalation 118).
  The rows rely on F1C-7 read as met (reading A), which the maintainer may overrule at CP1 (VALIDATION CRFLUX-V1).
- crflux r2: reproduction of Setup 1 of Heisig, Korsmeier and Winkler 2020 (arXiv:2005.04237) opened in
  VALIDATION.md `## CRFLUX-R2`: the §R R2 tolerance rows copied unchanged, the literature numbers checked
  against the paper's source; no shipped file changes.
- crflux r2: `examples/pbar-r2-setup1/` (escalation 114): `r2_model.py`, the Setup 1 likelihood of rule R2-R2
  (B/C + p̄ with H2's covariances or their diagonals, Winkler 2017 C_xs scaled with the predicted p̄, Reinert and
  Winkler's charge-breaking force field with F = 1 GV/R_IS solved exactly, linear LIS and dark-matter template
  models), `r2_driver.py` (request lists with the tied primaries, the search of rule R2-R3, the primaries check)
  and `setup1-base.json`; tests in `tests/examples/test_pbar_r2_setup1.py`. P2's tools are called, not changed.
- crflux r2: `r2_driver.py stencil` and `verdict`, the Gate F verdict of rule R2-R4 (propagation_fit's whitened
  stencil helpers called; boundary KKT; damped Newton trial), with tests.
- crflux r2: `r2_driver.py dm-scan`, the dark-matter scan of rule R2-R5 (linear null and template models, bounded
  Gauss-Newton fits with s >= 0, Delta chi2 per mass, Z_local), with tests.
- crflux r2: `r2_driver.py toys` and `linear-check`, the global toys of rule R2-R6 (linearised scan by bounded
  least squares, face radii kept per toy) and the direct-versus-linear checks of R2-R5/R2-R6, with tests.
- crflux r2: `r2_driver.py verdict --mass` profiles s >= 0 with the linear template for the verdict of a dark-matter
  fit (R2-R4 on the R2-R5 best-mass fits), with a test.
- crflux r2: `examples/pbar-r2-setup1/r2_attribution.py` and `r2_driver.py attribute`: the attribution of the
  absolute-chi2 differences (production covariance removed, p-bar source rescaled to Reinert and Winkler's input
  fluxes, 2D/1D geometry, 63-bin B/C) at a converged fit; `search --phi1-fixed` for the stated variant; held
  parameters in the bounded Gauss-Newton; a default cap of 2 threads for the numerical libraries; with tests.
- batch-schedulers adapter 0.2.0 (cr-flux-fits escalation 92): optional `slurm.exclude_nodes`, a list of at most 8
  distinct node names (letters, digits, inner hyphens), rendered as one `#SBATCH --exclude=a,b` line when non-empty,
  so a campaign can keep its jobs off a node with an observed fault. Every `batch_campaign.py` command takes
  `--partition-nodes FILE` (format `batch-partition-nodes/1`): a name outside the campaign's partition is then refused
  (`config.bad_value`); a partition the file does not list is checked by pattern only. A configuration without the key
  renders the same job file and gives the same configuration hash and `plan_digest` as before (pinned in
  `tests/adapters/test_batch_slurm.py`); approved and running campaigns are unaffected.
- crflux p2: `adapters/cr-propagation` adapter 0.5.0 (docs/adapter-authoring.md "Changing an adapter"; as E2's 0.4.0
  for its added provider): P2 adds the provider `emulator-pbar`. Every provider declares its own version, so no cache
  key changes.
- crflux p2: provider usine 0.8.1 (decisions.md escalation 78): the DM_HALO Species line is written before
  ASTRO_STD's (5d84d939f), so USINE V3.5 registers the dark-matter source; 0.8.0 DM results are invalid and 0.8.0 is
  not in REUSABLE_RUN_VERSIONS (bump afdee85b8, conformance re-run). Requests without a dark_matter block are
  bit-identical to 0.8.0. A declared antiproton table with data-normalised source abundances now records after the
  run (escalation 85, 1472bb6e6: source_q filled on the caller's spec). Provider `emulator-pbar` 0.1.0 is the P2
  local emulator of p̄/p, p and He (rules P2-R4 to P2-R6; held-out accuracy P2-R5).
- crflux p2: `propagation_fit.py` fit-side modulation accepts an antinucleus (the provider's 1H-bar, charge −1):
  its mass and force-field shift use |Z|, so a fit-side p̄/p fit no longer fails on the antiproton's mass lookup;
  nuclei are unchanged. VALIDATION.md CRFLUX-P2 records the stage-A details of rule P2-R6 for SLIM × cross-section
  set 1 (fit-ready p̄/p record, SLIM route-M transport members, configuration, gate conditions and stop rule).
- crflux p2: provider `emulator-pbar` 0.1.0 (decisions.md escalation 74 (3), append-only adapter.json entry): a
  p̄/p, p̄, p and He LIS emulator per family (quadratic in the whitened source coordinates plus a linear transport
  Jacobian, in ln of each bin) with dark-matter templates linear in ⟨σv⟩ and transport. Training
  (`assets/emulator_pbar_model.py`) implements rule P2-R5: the held-out set is the design's declared roles, the
  accuracy rule is checked on it, and a failed model is refused. The provider refuses out-of-domain points with the
  check_surrogate_domain.py rule. No model is shipped.
- crflux p2: VALIDATION.md CRFLUX-P2 records the approved P2+R2 run cap (5000, option B), the fix of the rejected
  P2-R3 request list (provider_version 0.8.0, refrozen as p2-r3-dm-check-r2), rule P2-R4 (the first background
  design: transport Jacobian at the F1C-R16 points and the emulator source design, 135 runs) and rule P2-R5 (the
  declared accuracy and domain of `emulator-pbar`, committed before training).
- crflux p2 (aux): `examples/pbar-dm-search/transport_prior_check.py` refuses a transport prior that is not a
  family's full F1C-R16 covariance block or a joint fit: a missing constrained coordinate, missing or zero
  off-diagonal terms, a block that differs from the F1C reference, or a Gaussian on δ alone (P2-1).
  `examples/pbar-dm-search/scan_limits.py` holds the card's loop limits (at most 5 restarts per mass point; stop when
  more than 2% of toys fail; failed toys counted as exceeding, and also excluded) and the run cap: it stops a scan at
  the approved cap, in the basis and the fallback branch, and refuses a derived budget above 5000 unless the recorded
  maintainer cap (`run-cap.json`, escalation 76) covers it (P2-4, P2-5). Tested with mock providers only.
- crflux p2: VALIDATION.md CRFLUX-P2 records the 2D p̄ benchmark run (340 s, 0.4 GB; the 2D model is 20–32% lower
  in p̄/p than the 1D model at the same transport, the stated 1D-to-2D systematic) and the P2+R2 run-budget derivation
  (route M: transport through the full F1C-R16 covariance and its Jacobian; options A–C and J with expected and worst
  run counts), escalated as kind budget.
- crflux p2: provider usine 0.8.0 reads a declared file once and uses the bytes it hashed: the dark-matter
  spectrum is converted from them, and a declared antiproton table is copied into the run directory for USINE; the
  dark-matter spectrum support ignores zeros outside the run's antiproton energies. New
  `examples/pbar-dm-search/convert_dm_channel_table.py` writes one channel of the PPPC 4 DM ID or CosmiXs antiproton
  table (x = K/M_DM) as a `dm-channel-spectrum/1` file. VALIDATION.md CRFLUX-P2 records the usine 0.8.0 conformance
  result, the downloads, the dark-matter template families and the DM physics check rule P2-R3.
- crflux p2: provider usine 0.8.0 (decisions.md escalation 74): a transport `dark_matter` block adds USINE's halo
  source of antiprotons (NFW or Einasto profile, the channel spectrum of a declared `dm-channel-spectrum/1` table,
  point parameters `dm_mass_gev` and `dm_sigmav_cm3_s`), in the 2D model only and refused in the 1D model; the
  antiproton cross-section sets may name declared per-set USINE-format tables (`declared:<sha256>:<path>`), whose
  digests the run record lists. Requests without either translate, render and record bit-identically to 0.7.0
  (`tests/examples/test_pbar_dm_search.py`, reference digests from the 0.7.0 tree).
- crflux p2: VALIDATION.md CRFLUX-P2 records the p̄ run-per-transport-point benchmark rule P2-R1 (four USINE p̄
  background runs at N2's D′ point: raised and default numerics, a small-step repeat, and the 2D model) and the
  finding that neither the basis nor the fallback dark-matter branch can run through P2's files: provider usine 0.7.0
  has no dark-matter source, and USINE V3.5 has halo sources only in its 2D model, not in the 1D model of BIG and SLIM.
- crflux e2: new cr-provider/1 provider `dragon2-leptons` 0.1.0 in `adapters/cr-propagation` (adapter 0.4.0;
  cr-flux-fits plan r15 §E2). `assets/dragon2_leptons.py` runs DRAGON2 cd588707 with lepton propagation and energy
  losses always on (ionization, Coulomb, bremsstrahlung, synchrotron, inverse Compton with DRAGON2's Klein-Nishina
  kernel; a transport without synchrotron and inverse-compton is refused, P20) and reads local interstellar e+ and
  e- fluxes and the positron fraction on the energy axis as bin integrals; secondary e+- from DRAGON2's p and He;
  extra-source templates as model families (pulsar population through DRAGON2's extra component, dark-matter
  annihilation into e+ e-; a single pulsar at a distance and age is refused), family table
  `tests/adapters/fixtures/cr_propagation/e2l/family-table.json`. Labels synthetic and unvalidated.
- crflux e2: provider `dragon2-leptons` 0.1.1: `NUMERICAL_TOLERANCE` 0.05 (placeholder) -> 0.5, set by rule E2-R2 (ii)
  from the Ekfactor resolution study (largest bin difference 0.436, e+ top bin); still labelled unvalidated (the
  vertical-step half is missing, and the secondary e+- depend on the E_k grid top). Requests stamped 0.1.0 are refused.
- crflux n2 (r43, text only): VALIDATION.md CRFLUX-N2 "r43 review corrections" restates N2-2 as no significant
  hardening injection break (a softening was not tested), corrects the injection-break slope convention for δγ < 0,
  and adds the D′ joint estimate table, the per-dataset χ² (the misfit is in p), the two R_b modes, the abund_X pivot,
  the held-transport limits and the jitter band ±0.21 on the fit Δ. No code or number changed.
- crflux n2: `propagation_fit.py break-toys` (cr-flux-fits N2-2): the break-presence test at a stated null point,
  calibrated by linear-Gaussian toys (not Wilks). Fixed finite break templates are projected off the null fit's linear
  design, each with an amplitude >= 0; T is their maximum q (Davies); p = (1 + #{T_i >= T_obs}) / (n + 1), n >= 1000.
  Record mode stops at break-templates, then break-jacobian. `_fisher_full` now builds on `_whitened_jacobian`
  (same values).
- crflux n2: `propagation_fit.py fit --modulation-cache DIR` (escalation 69) keeps the fit-side force-field tables on
  disk between runs. Each entry is keyed by the tool digest, the node scheme, the LIS table digest, Z, A, the mass, φ
  and the energies, and carries a checksum; an entry that does not verify is recomputed. Values are bit-identical with
  and without it, and it is off by default.
- crflux n2: `propagation_fit.py` gains `modulation.force_field_nodes` (escalation 68), opt-in. "lis" (the default)
  is G1's fit-side force field, unchanged. "moving" takes the top-of-atmosphere nodes at the LIS nodes shifted down by
  |Z|φ/A, so the tool reads the LIS at its own nodes and the bin integrals are C¹ in φ. That removes the slope jumps
  that stalled N2's joint-fit search, and its stated interpolation error is tested; residual structure along
  φ_2011_2018 remains (escalation 70). Only N2's D′ configuration selects it.
- crflux n2: `propagation_fit.py` gains the nuisance kind `rigidity-scale` (cr-flux-fits N2 step 4, escalation 58).
  It is one standardised shift with prior N(0, 1), and each dataset carries its own width in TV^-1 (`widths_tv`). It is
  linearised as -(g + k)·w·R̃ per bin (k = 2 for a flux, 0 for a ratio) and profiled exactly. It is allowed for
  providers that are not decomposable. VALIDATION.md CRFLUX-N2 records that this shift carries only part of the
  tabulated AMS rigidity-scale columns. Escalation 60 then added this: the nuisance's `tabulated` records are
  required, and the part the shift does not carry, sqrt(max(tab^2 - shift^2, 0)) at the data, is restored to each
  dataset's covariance as one fully correlated block. A covariance that still holds rigidity_scale is refused.
- crflux n2: usine 0.7.0 passed its conformance gate (largest deviation 4.17e-5 over 390 nodes), which is now
  recorded in `adapter.json`. A new live test, `UsineProviderConformance.test_n2_primary_fluxes_pass_the_provider_conformance_checks`,
  runs the PRV-1/PRV-2 checks on the primary fluxes p, He, C and O (N2-1). VALIDATION.md CRFLUX-N2 records the
  rigidity_scale width rule: one standardised nuisance, with each dataset's own transcribed width.
- crflux n2: providers `usine` 0.7.0 and `dragon2` 0.4.0 (cr-flux-fits N2, escalation 54). Step 0: both translators
  refuse an injection item without `spectrum_variable` (never defaulted), DRAGON2 also refuses a gas density term
  without cm^-3, and every USINE run record carries its source abundances. The old fixtures state
  `kinetic_energy_per_nucleon`, so the same USINE inputs are rendered. USINE serves the primary fluxes p, He, C and
  O, injection slopes per element and one injection break (`gamma_inj`, `gamma_inj_<X>`, `R_break_inj_gv`,
  `delta_gamma_inj`), and source abundances relative to the one element normalised to data (`abund_<X>`). DRAGON2
  serves C and O and the want item `isotopic-lis`. The usine declaration waits for its 0.7.0 conformance gate.
  Known issue (r43, for the next provider version): with s > 0 the injection break (1 + (R/R_b)^(δγ/s))^s hardens the
  spectrum by |δγ| for either sign of δγ, so δγ ∈ [−1, 1] covers one family twice and a softening is not
  representable; the run-record note "slope gamma below, gamma - delta_gamma above" is wrong for δγ < 0.
- crflux n2: dispatch 1 records N2's D7 run budget in VALIDATION.md CRFLUX-N2: expected 1822 and worst case 2654
  USINE plus DRAGON2 runs for the joint primary plus secondary fit under the Gate F rule. Both exceed the 1000
  ceiling, so this is escalated as `budget` and no campaign is frozen. Also recorded: the two rigidity-scale widths
  H1 transcribed (step 4 does not stop), and the step-0 findings for the next dispatch. No code changed.
- crflux r1: reproduction target R1 (cr-flux-fits plan r15 §R), partial with attribution (no V1 credit). The
  review's smooth-break form Eq. 12 (ams02:C78) fitted directly to the review's proton table above 45 GV (31 bins,
  H1's record, checked number for number against the printed Table 5) with `covariance_fit.py fit --allow-plugin`
  and stat ⊕ σacc as the (fit) errors: converged, χ² 6.1/26, γ −2.820 against −2.853 (16.5 σ), R0 472 against 331
  GV; errors 2.8-15 times the published ones. Attributed (rework 1, study R1-R1 (9)):
  - *Error model.* The full σacc column is not the review's uncorrelated part (χ² 6.1). An f × σacc split
    (f ≈ 0.38-0.45) keeps σacc's rigidity profile and leaves the errors 1.6-2.6 times too large. A
    statistical-like profile (σ = 2.74 σstat at χ² = 25) brings the γ, Δγ and s profile errors inside 0.8-1.25.
  - *Solar modulation.* The fit of record leaves out the force-field term that the review states in ref. [77]
    (φ varied over 0.50-0.62 GV, no central φ). This is recorded as an R-4 departure. With it, the published
    parameter set gives χ² 8.7 at φ = 0.62 GV against 641 at φ = 0, and the 0.50-0.62 GV slopes reproduce the
    printed (sol) errors for γ and Δγ. At φ = 0.50 GV with a statistical-like uncorrelated part, all four pulls are
    below 1 σ.
  - *Unattributed remainder.* The γ (fit) error and the central φ. Over 0.50-0.62 GV the γ error is 1.7-2.9 times
    the published value under the stat, syst,total, unf and scale profiles.
  - *Records.* Fixtures and rules R1-R1 (1-9) are in `tests/adapters/fixtures/cr_propagation/r1/` and VALIDATION.md
    CRFLUX-R1. No shipped code changed; no external code run.

- crflux r4: `modulation_series_fit.py` C90 fit gains the configuration key `"stage1": "per-bin"` (cr-flux-fits R4,
  escalation 53): each bin below 6 GeV is fitted with its own Delta t, Delta t is the weighted constant of those
  (S42 Fig. 4a; its chi2 is the energy-independence test), Eq. (18) is fitted by GLS on the per-bin t_half, and stage 3
  is unchanged with the Delta t error propagated. The joint form stays the default and its outputs are unchanged (a
  test compares them with outputs recorded before the change). Known issue: the per-bin weighted constant is biased by
  -0.72 sigma (-16 d; mean bias over sigma(Delta t); the mean pull is -0.745) at the C90 truth and about -1 sigma
  (-28 d) at the observed fit (synthetic closures), because each
  bin's Hessian error grows with its own Delta t estimate; the joint form, which does not weight by each bin's own
  error, is biased by about -0.14 sigma at the observed fit. R4 (C90 e+/e- transition) is reproduced on the joint
  form (escalation 55): Delta t = 836 +- 31 d, rho = -0.334 +- 0.042, tau = 582 +- 19 d from the S42 79-rotation table,
  every tolerance row passing; the per-bin form (828 d) and statistical-only errors are reported as attribution
  (VALIDATION CRFLUX-R4).
- crflux r3: reproduction target R3 (cr-flux-fits plan r15 §R): the AMS positron diffuse-plus-source fit of PRL 122,
  041102 refitted on its own table (`positron-flux-2019-v2`, data to 12 November 2017) with E1's model and
  `covariance_fit.py`, under the paper's stated error treatment (statistical and total systematic errors in
  quadrature, the correlated 1% normalization error subtracted; the diagonal covariance is R3's assumption, R3-A1).
  New campaign driver
  `tests/adapters/fixtures/cr_propagation/r3/r3_campaign.py` (data reproduction with the §R tolerance table and
  attribution variants, null toys with a Hessian-free minimizer, summary, subset check, synthetic selftest; the toy
  command's `--seed` is only recorded and seeds nothing; each toy is seeded by `--toy-seed` and its index). No shipped
  code changes. Rules, tolerances and results: `VALIDATION.md` CRFLUX-R3.

- crflux f1cb: provider `usine` 0.6.1 (cr-flux-fits F1Cb, escalation 52). `usine_translate.py` `sources.abundances`
  `data-normalised ...` may add rigidity groups (`<elements>:<experiment>@<R>GV`, USINE's `kR` NormList query) and
  normalisation rows (`rows:<element>|<experiment>|R|EKN|...`) that the translator writes into the run directory as a
  second USINE CRData file, so an element can be normalised to data USINE's shipped files do not hold (here AMS-02 C
  and O from H1's records, at BIG's HEAO-3 point 10.6 GeV/n converted to 22.99 GV; N stays on HEAO-3). A text without
  them translates byte-identically for every merged F1C configuration (`F1CbNormalisationRows`); only the version, so
  the cache key, changes. The modulation conformance gate must be rerun at 0.6.1 before the registry accepts `usine`
  (contracts 3.16.0). Rule F1Cb-R1 (VALIDATION.md CRFLUX-F1CB) fixes the attribution procedure and its 55-run budget.
  Conformance passed at 0.6.1 (4.17e-5 over 390 nodes). F1C-7 record (55 USINE runs, rework 1): BIG's sensitivity
  to a mixed source normalisation, C and O on AMS-02 (2011-2021, source factors 12C +6.78 %, 16O +7.14 %) with N and
  Z >= 9 on HEAO-3 (1979-80), not an AMS-02 C/N/O normalisation. -2 ln L at the best evaluated point is 83.8073
  against the baseline's 83.8053, so Delta <= +2.0e-3; the quadratic estimate +4.4e-4 is below the residual phi
  structure (8.8e-4), and |Delta| is about 3e-3 or less after refit, sign not resolved. The AMS arm did not converge
  (EDM 7.9e-4 at the rule's step cap): |Delta delta_below| is about 6e-3 or less (Fisher sigma 0.145) and |Delta delta|
  about 4e-3 or less (sigma 0.038), signs not established. Conditional on the rows' phi 0.766 GV.

- crflux t1: time-series fit tool (cr-flux-fits plan r15 §T1). New `skills/hep-statistics/scripts/modulation_series_fit.py`
  (`fit`, `closure`): per-period modulation parameters of one M1 model (force field, energy-dependent force field,
  Cholis 2016 forms) on one shared LIS over a period grid that is the union of the series' rotations (each species
  masked on its missing rotations); outer Levenberg-Marquardt over the LIS and shared parameters with the per-period
  parameters profiled by block-coordinate sweeps (caps 50 and 20; a capped fit is `not-converged`), then a global
  Newton step and the full covariance; H2 covariance per `tau` (at least three alternatives), time-independent
  systematics as explicit eigenmode nuisances; period series with adjacent-difference uncertainties and residual
  autocorrelation. LIS from the N1 spline; provider mode is implemented and refused unless a Gate F declaration
  (`crflux-gate-f/1`) gives F1C's default noise treatment and the run uses it. Synthetic closure driver
  `examples/modulation-series-fit/closure.py`; tests `tests/skills/hep_statistics/test_modulation_series_fit.py`,
  `tests/examples/test_modulation_series_fit.py`.
- crflux e1: positron phenomenological fit (cr-flux-fits plan r15 §E1). New profile
  `theory:cr-positron-phenomenology` 0.1.0 (`profiles/theory/cr-positron-phenomenology/`): the diffuse-plus-source
  parametrization of the positron flux at the top of the atmosphere (`C_d`, `gamma_d`, `C_s`, `gamma_s`,
  `ehat_shift_gev`, `inv_E_s_per_gev`; E1 = 7 GeV, E2 = 60 GeV), its bin averages (Gauss-Legendre in ln E) as the
  plugin `predict(theta, edges)` of `covariance_fit.py`, a theory-spec and the start-point prediction for the
  comparison gate; it is not yet listed in `profiles/registry.json` (outside E1's files). `covariance_fit.py` datasets
  mode: a dataset may give `bins` for a plugin that returns bin averages; `scale_nuisance` takes `shape` (an
  energy-dependent scale that moves the bin edges) and `center`; top-level `fixed`, `bounds` (L-BFGS-B, then a BFGS
  polish with parameters on a bound held there and a Karush-Kuhn-Tucker check; output `at_bound`, no error for them)
  and `scales`; `parameter_covariance` in the output; inputs with these keys go to the datasets mode; the covariance
  of each dataset is judged on its correlation matrix in this mode. Fixed: a plugin model was re-imported on every
  likelihood evaluation with a scale nuisance, and its abscissae were a module global that a scaled evaluation
  overwrote for every dataset; the plugin is now loaded once per path and gets its abscissae explicitly. Fit
  results (chi2, parameters, errors) are unchanged for inputs without the new keys; in the datasets mode the reported
  condition number, the near-singular flag and the singular refusal are now computed on the correlation matrix for
  every input. A loaded plugin given by an absolute path is now found
  without a file-system call: every likelihood evaluation stat-ed each component of its path (about 18 000 calls
  per fit), which on the shared file system under many jobs per node took most of the job's time.
- crflux m1: solar modulation model library (cr-flux-fits plan r15 §M1, P17, P18). New
  `skills/hep-measurement/scripts/solar_modulation_models.py` with tool contract
  `contracts/tool_contracts/solar_modulation_models.json` (operations `modulate`, `inputs`, `models`; shares the
  contracts minor 3.30.0, CV-G3). Models: `force-field` (the force-field script's `force_field()`, called, not
  rewritten), `energy-dependent-ff` (Corti et al. 2016, Eq. 7, T_L = 0.125 GeV and T_H = 4.65 GeV fixed),
  `cholis2016` (Cholis, Hooper and Linden 2016, Eq. 12; charge dependent: `charge_sign`, `polarity`, |B| in nT, tilt
  in degrees) and `cholis2016-per-period` (the same rigidity and charge dependence with free per-period amplitudes);
  each declares `charge_dependent` and reduces to the force field. `inputs` averages the tilt and field series per
  Bartels rotation through `bartels_rotation.py average` with the lag `helio_lag_days`. `propagation_fit.py`'s
  fit-side modulation now calls this contract (force-field results unchanged, checked against the G1 call); new
  `modulation.model` and `modulation.heliosphere`, parameter names `corti_phi_low_<period>_gv`,
  `corti_phi_high_<period>_gv`, `phi0_gv`, `phi1_gv`, `R0_mod_gv`, `cholis_drift_<period>_<s>_gv`; a charge-dependent
  model refuses a dataset without `charge_sign` (`charge-sign-missing`). Profile `theory:heliospheric-modulation`
  gains `scripts/derive_models.py` and `derivations/models-derivation-record.md` (SymPy limits and units; sources
  helmod:S03 re-read and S04 added, 2026-11-26). VALIDATION CRFLUX-M1.
- crflux p1: p̄ source term and propagation (cr-flux-fits plan r15 §P1; provider `usine` 0.5.0, conformance passed: Slurm 7916306, max relative deviation 4.277e-5 over 390 nodes). Profile `theory:cr-secondary-antiprotons` gains two published cross-section sets (`scripts/published_sets.py`): Winkler 2017 (ancillary tables read in place, sha256 checked; Setup 1 of Heisig et al. 2020) and Korsmeier, Donato and Di Mauro 2018 Param. II-B (closed form), their parameter uncertainties as nuisances, benchmarks with tolerances committed first (Winkler: 329/349 within 5%; 12 of 20 misses beyond the committed bound, attributed post hoc by the physics review to the R-exponent reading; Korsmeier fails against USINE's tabulation, against the authors' Supplemental Material table with columns misread, and, a third entry with the columns read by header label as the authors' CRXS code shows, by 25 points just outside the committed R-reading envelope below sqrt(s) = 10 GeV; these three records stand unchanged) and a source-term prediction with each set nominal. Since dispatch 5 (maintainer decision of 2026-11-27, escalation 38) the Param. II-B model takes the authors' linear R exponent from CRXS (`pp.R_exponent = 1`, not fitted), which lowers its source term below sqrt(s) = 10 GeV (prediction bins 1-20 GeV by factors 0.49-0.83, to 0.94-1.08 of Winkler's); a fourth entry with that model, its rule copied unchanged and committed first, passes (562 of 562 points within 5%, largest deviation 0.26%) but is not blind, so the physics reviewer decides whether it counts. The USINE provider serves secondary antiprotons (species.antiprotons: USINE's antinucleus module, tertiaries and ionization/Coulomb losses on) as observables `pbar` and `pbar/p`; `propagation_fit.py` gains `pbar_over_p_fit_side`, a top-of-atmosphere p̄/p from the separately modulated terms, each with the potential of its own charge sign.
- crflux orchestrator (escalation 26, maintainer decision 2026-11-26): `docs/dev/**` is `export-ignore` in `.gitattributes`, except the
  five developer pages that shipped skill references and the README link to, so the upload zip drops from 4,991 to about 4,418 entries
  (limit 5,000) and later work packages can add files; the README's size statement is updated (about 3,700 files, 88.3 MB).
- crflux g1: fit-side isotopic modulation in `propagation_fit.py` (cr-flux-fits plan r15 §G1, P17). A dataset with
  a period can now be modulated by the fit: the provider is asked for its unmodulated isotopic LIS (`want: ["lis",
  "isotopic-lis"]`, no `phi_<period>_gv` in any request), each isotope is modulated with its own Z and A through the
  force-field tool contract (`solar_modulation_force_field.py`, its command line as a subprocess, `--lis-table`),
  integrated over the bins (on rigidity over the bin's E_k/n interval for that isotope), summed per numerator and
  denominator, and only then divided; a ratio is never modulated. New config block `modulation` (`by`: `fit` or
  `provider`; `bounds` for a fit-side phi the provider declares no range for). Default path unchanged: provider-side
  when the provider's declared modulation covers every period, else fit-side when it serves `isotopic-lis`, else
  `modulation-needs-isotopic-lis`. Fit-side refusals: any top-of-atmosphere prediction (`double-modulation`), a result
  without `isotopic_lis` (`modulation-needs-isotopic-lis`, never a fall-back to provider-side), isotopic tables whose
  unmodulated sums differ from the provider's own values beyond its `numerical_tolerance`
  (`isotopic-lis-inconsistent`), a bin needing LIS values beyond the table (`isotopic-lis-range`), the axis `energy`
  (`fit-side-axis`), multipliers (`not-decomposable`), a failed tool call (`modulation-tool-failed`). The result's
  `modulation` records the path, the bounds, the tool calls and the unmodulated check. Tests in
  `tests/skills/hep_statistics/test_propagation_fit_g1.py` (SYNTHETIC isotopic toy provider in
  `tests/adapters/fixtures/cr_propagation/g1/`, and USINE replayed offline); the live USINE comparison (G1-1) is
  `tests/skills/hep_statistics/g1_fit_side_consistency.py`; VALIDATION CRFLUX-G1.
- crflux g3: observables and axes (cr-flux-fits plan r15 §G3; contracts 3.30.0 (`CV-G3`), core 2.2.0 (set at the
  release; the G3 core minor read 1.17.0 before the RC merge of main f744e72b0 and 2.1.0 before the CP1 merge of
  main c13704dd1, whose released 1.17.0 and 2.1.0 are different changes), provider
  `usine` 0.4.0). The cr-provider/1 declaration gains the optional `observable_semantics` (per observable: `quantity`
  flux/ratio/fraction, `species` with `charge_sign` pos/neg, the `axis` and `level` it is served on, `bin_semantics`)
  and `wants`; the axis `energy` (GeV); the want item `isotopic-lis` (result field `isotopic_lis`, the unmodulated
  per-isotope LIS), refused with `unsupported-want` by a provider that does not list it (DRAGON2 until N2) and at a
  modulated point; the period grammar of `phi_<period>_gv` (`core/provider/periods.py`: `br<NNNN>`, `YYYY`,
  `YYYY_YYYY`, `YYYY_MM[_DD]_to_YYYY_MM[_DD]`, `p<N>` for synthetic configurations; never a charge sign), applied by
  core/provider and by `propagation_fit.py` on both modulation paths (reason `invalid-period`); `charge_sign` per term
  in a dataset entry. A declaration that uses the new fields gives `bin_semantics` for every observable, its
  predictions are checked against the declared semantics (`check_semantics`; a fraction must equal the integral of
  its numerator over the sum of its terms' integrals within 1e-12), and `propagation_fit.py` needs `bin_semantics` on
  both sides (`bin-semantics-missing`); a declaration without them validates as before. `observable_spec` gains the
  optional `axis` and `species[].charge_sign` (rule `observable.axis_unit`), and the comparison gate refuses two
  sides on different axes. USINE serves `isotopic-lis` (the tables of its `isotope_tables` hook). The closed-form
  provider of `theory:cr-secondary-ratio` returns ratios of bin integrals (r3 P2, Appendix A item 5), weighted by the
  model's own carbon flux for an R^-2.3 source (harmonized-v1). Test labels renamed to the grammar (`phi_p_gv` ->
  `phi_p1_gv`, ...). Tests in `tests/core/test_provider_g3.py`, `tests/contracts/test_g3_observables.py`,
  `tests/skills/hep_statistics/test_propagation_fit_g3.py`, `tests/tools/test_provider_registry_g3.py`,
  `profiles/theory/cr-secondary-ratio/tests/test_bin_integrals.py`; VALIDATION CRFLUX-G3.
- crflux f1c: provider `usine` 0.5.0 (escalation 25; above G3's 0.4.0) reads the isotope fluxes from the ROOT plot macros USINE writes with each
  `usine -l` run (16 significant digits), each value checked to round to the 6-digit table; `HEP_USINE_READ=table`
  gives the earlier 6-digit reading; a kept run folder of the same translation is read again instead of rerun, and a leftover
  of an interrupted attempt is removed before a rerun (conformance gate rerun at 0.4.0: passed). `propagation_fit.py`
  gains opt-in campaign tooling for provider fits: `--record-missing` (no provider call; the uncached requests of a
  stage are written for a batch campaign), `optimizer.search: "none"`, `optimizer.coordinates: "whitened"|"axis"`
  (iterated verdict in whitened coordinates, `verdict_iterations`, `axis_check`), `optimizer.response_surface` and
  `optimizer.diagnosis` (line scans of the noise by scale); fits without these keys are unchanged.
  `tools/crflux_job.py` gains `provider-batch` and `conformance`. r3 F1 (VALIDATION.md CRFLUX-F1C): SLIM and
  QUAINT-Vc0 converge with δ and K10 in the D9 windows (default numerics; superseded at the raised numerics, see
  dispatches 5 to 8); BIG does not (F1C blocked). Dispatch 2: the declared variant
  BIG-Vc0 (V_c at its bound 0, `optimizer.hold`, boundary_kkt sign test; stopped before its noise stage), then option
  (b), a step-4 design truncated to the provider domain (`optimizer.response_surface.truncate`); BIG still does not
  converge within its run cap (F1C blocked). `tools/crflux_job.py` caps BLAS/OpenMP threads at the job's CPU count for
  every job. Dispatch 3: rule F1C-R12 refits BIG's 633 existing runs with a ladder of surface models (global cubic,
  local quadratics on ±0.25 and ±0.1 whitened σ) judged against the 16-digit noise floor with a held-out check
  (`f1c_campaign.py pool` and `surface`); no rung passes, so no smaller-cube round is run (F1C blocked).
  Dispatch 4 (diagnosis, F1C-R13): fine one-dimensional scans of BIG's −2 ln L and a precision A/B through an opt-in
  `HEP_USINE_NUMERICS` override (`usine_provider.py`; `usine_translate.py` `write_digits`; `tools/crflux_job.py`
  passes a request list's `numerics`; `f1c_campaign.py scan`, `lines`, `r13`). The roughness lies only along the
  modulation potential (correlated, not steps); the other coordinates are smooth to about 1e-9.
  Dispatch 5: provider `usine` 0.6.0 (escalation 25) declares the run's numerical settings as `numerics_*` point
  parameters, so they are part of the cache key (`HEP_USINE_NUMERICS` and request-list overrides are refused);
  conformance rerun at 0.6.0 (passed). At the raised numerics SLIM's and QUAINT-Vc0's accepted points are no longer
  converged (`f1c_campaign.py check`), so F1C stays blocked.
  Dispatch 6 (F1C-R16): refits at the raised numerics. BIG and SLIM converge with δ and K10 in the D9 windows;
  QUAINT-Vc0 does not converge within its 3 stencils, nor in the one step-4 round of F1C-R17 (F1C blocked).
  Dispatch 8 (D10 at CP1, "Gate F on BIG+SLIM"; closing record F1C-R18, no run): F1C-4 is met for BIG and SLIM and
  failed for QUAINT-Vc0, merged by that decision. The declared default treatment is the raised numerics on usine
  0.6.0 with the F1C-R16 whitened-verdict pipeline; QUAINT-Vc0 does not converge under it, so no QUAINT-Vc0 provider
  fit is converged on F1C's authority.
  Rework 1 (F1C-R18a, wording only, no run): BIG is converged in its 8 judged coordinates with V_A held at 69.14
  km/s; the raised numerics reduce BIG's phi structure 5.5-fold but leave residuals in −2 ln L of RMS 2.86e-4
  (about 23 times the raised noise floor), ±4.5e-4 (about 36 times) and 8.8e-4 peak to peak (about 71 times), which can defeat the stencil verdict, so later fits under the default are judged one by
  one; the +0.557 offset belongs to the combined numerics change (five settings and a shifted energy range), and 80
  points per decade is not shown to be converged; 20 per decade and 7 digits are the translator's defaults, not
  USINE's; USINE's source-normalisation warning at the raised numerics (1231 of 1252 runs, final error ≤ 5.6e-12) is
  disclosed as an open item, with conformance at the raised numerics for CP1.
- crflux env: `tools/crflux_job.py` (new) is the job entry for USINE and DRAGON2 runs on Slurm (plan §0.4): it
  checks the run worktree's site file and binary hashes, loads the site modules with an explicit MODULEPATH, gives each
  job a private TMPDIR in its chunk output folder and each USINE chunk its own USINE home (inputs linked from the
  shared installation without the `qi_*`/`qiz_*` caches, guarded before and after the run), builds USINE, DRAGON2 and
  the GSL/CFITSIO they need, and reruns the recorded USINE runs and the live tests one chunk per case; tests in
  `tests/tools/test_crflux_job.py`. Environment env-slurm (NSTCCore) added to `adapters/cr-propagation/adapter.json`;
  build and rerun records under `tests/adapters/fixtures/cr_propagation/crflux-env/`; VALIDATION CRFLUX-ENV.
- crflux p0: bootstrap of the cr-flux-fits campaign (plan r15, `docs/dev/cr-flux-fits/`): plan in both languages,
  `workflow.json`, `decisions.md`, frozen `acceptance.json`, `status.json`, `escalations.md`, `approvals.md` and the
  copied `workflow_check.py`; VALIDATION.md CRFLUX-ACCEPTANCE.
- crflux h1: AMS-02 data transcription and latest-result check (plan r15 §H1). 31 new dataset records in
  `profiles/experiments/ams-02/datasets/` carry values transcribed unchanged from the official AMS data tables
  (ams02.space CSV files, read 2026-11-22), each with its claim (C213-C243), table URL, access date and file SHA-256 in
  `ams02:transcription`: the reproduction-target versions (2016 pbar flux and pbar/p, 2016 B/C, PRL 122 positron flux,
  the review's proton table, the 79-rotation positron-to-electron ratios of PRL 121, 051102) beside the latest
  time-integrated results (review p, He, N, pbar, pbar/p, positron fraction and B/C; 2023 C, O, Ne, Mg; 2026 Si; 2021
  Fe; 2024 helium isotopes; 2025 eleven-year p, pbar, e-, e+ averages) and the 2025 per-Bartels-rotation p, e-, e+, pbar
  and He series (one binned payload per rotation in `ams02:periods`). Every uncertainty component keeps its table
  column, a time class and correlation `unknown`; tables without a per-source breakdown, missing scale widths and
  periods are listed per downstream WP in `unresolved_inputs`. The old metadata records are kept; v2 records name them.
  New `evidence/latest-results.json` (latest record and superseded versions per observable, INSPIRE query of
  2026-11-22, shared rigidity- and energy-scale widths) and `evidence/rotation-lists.json` (rotations present and
  missing per series: p 143, e- and e+ 144, pbar 139, nuclei 147). A metadata record for the PAMELA antiproton flux
  (Adriani et al. 2013, source label, no values: its table needs a publisher read outside D4). Ledger: sources S77-S80,
  claims C213-C252. New profile test `tests/test_h1_value_records.py`.
- crflux g2: "Tool coverage" of `skills/hep-theory/references/cosmic-ray-propagation.md` now states the
  `adapters/cr-propagation/adapter.json` status at 0.70.0 (USINE V3.5 and DRAGON2 cd588707
  `tested-in-declared-environment`, GALPROP and the adapter `proposed`, the usine, dragon2 and emulator providers, the
  USINE declared modulation block with its conformance result, the fit-side isotopic path not implemented, r3 F1 a
  partial reproduction); it no longer calls USINE `proposed` or says no propagation code is used in a fit to real data.
  New test class `CrPropagationToolCoverageTests` in `tests/skills/test_cli_robustness.py` reads adapter.json and
  checks each status statement, the tested commits, the provider ids and the modulation declarations. r3
  (`docs/dev/cr-propagation/cr-propagation-plan.md` and `.zh.md`) carries the five amendments of the cr-flux-fits plan's
  Appendix A and an r4 Version-history row. VALIDATION.md CRFLUX-G2.
- crflux h2: model-supplied covariances (plan r15 §H2, P22, P23). `build_covariance.py` gains the `log10-gauss`
  kernel (Derome et al. 2019, A&A 627, A158, Eq. 15: Gaussian in log10 of the bin centre, length in decades; 0 and
  "inf" give the uncorrelated and fully correlated limits) and four subcommands: `dataset` (C of a time-integrated
  dataset record from its per-source columns), `series` (C_stat + C_tdep(tau) over (period, bin) pairs of a
  per-rotation record; time-independent parts are returned as nuisances and never enter C; `--derive-time-independent`
  derives them from the tabulated total by the source's quadrature rule; an unstated time class is refused), `set`
  (build, validate with `validate_covariance.py` defaults plus Cholesky, and fingerprint every member of a manifest)
  and `import-matrix`. New committed covariance set `skills/hep-statistics/assets/crflux-covariance/` (frozen before
  any fit, R9): `lengths.json` (one length per source, each with its basis; Derome 2019 uses per-source lengths, so
  the set does), `manifest.json` (25 time-integrated tables x scale factors 0.5, 1, 2; the p, e-, e+, pbar and He
  per-rotation series x the same factors x tau_corr_days 0, 27, 135, 675; 138 members), three third-party
  matrices from the arXiv:2005.04237 ancillary files (B/C 2016, pbar 2016, pbar/p 2016; labelled `third-party`, for
  R2 and as alternatives) and `fingerprints.json`. Every member passes the validator with no warning and a Cholesky
  factorization (VALIDATION.md CRFLUX-H2). New subsection in `time-series-inference.md`.
  Rework round 1 adds 225 members, before any fit, with every base member unchanged: lengths variants `xs-long-f50`
  and `xs-long-f80` (P22: the acceptance, antiproton total systematic and per-rotation time-independent parts get a
  long-range share at l = 1.0, which is half or 0.8 of their variance, as Derome's split); `no-rigidity-scale`
  members of the nuclear tables for fits with a rigidity_scale nuisance (N2), with a double-counting warning; split
  lengths, manifest variants, `series-nuisances` members and `set --add-fingerprints` in `build_covariance.py`.
  Rework round 2: every time-independent nuisance prior is judged by H2-1 like C (validator defaults, no warning,
  Cholesky). The helium priors at scale 1 and 2 fail in full form and are superseded, with their fingerprint entries
  kept and marked, by six `@nuisances-eigenmodes` members built with the committed truncation (modes with eigenvalue
  >= 1e-6 x the largest; `series --nuisance-basis eigenmodes`).
- crflux n1: shared spline LIS and the Voyager 1 anchor (cr-flux-fits plan r15 §N1, P16). New subcommand
  `propagation_fit.py spline-lis`. The LIS of each species is a natural cubic spline of ln J in ln R through the
  knots `lis_<s>_knot_<k>`, never extrapolated. Datasets with a period are modulated fit-side by the force field,
  re-implemented in process and checked against `solar_modulation_force_field.py` to 1e-10, and datasets marked
  `unmodulated` are compared with the LIS itself. Every uncertainty component needs a stated correlation (exit 3
  otherwise), and a `closure` block runs synthetic toys. An element dataset fitted with a single-nuclide LIS
  carries the label `single-nuclide-approximation`. In the closure the Voyager anchor makes phi identifiable
  (sigma(phi) about 0.012 GV), but a residual |corr| of about 0.99 remains with the knots inside the AMS range,
  so N1-2 fails (escalation 36). New non-AMS records `voyager1-proton-lis-2016.json` and `voyager1-helium-lis-2016.json`
  (Cummings et al. 2016, Tables 7 and 8, held as contiguous segments in `ams02:segments`), with ledger source S81,
  claims C253 and C254 and their tests. The H1 value-record test keeps its AMS-only assertions for AMS records.
- crflux t2: charge sign and polarity reversal (cr-flux-fits plan r15 §T2). `modulation_series_fit.py` gains
  `modulation.polarity` for `cholis2016-per-period`: each period's polarity epoch from dates committed before the fit,
  three families (segmented with a transition segment as the reference, where each sign has its own potential through
  `ffsign_dphi_<period>_neg_gv`; two eras; a logistic transition with shared `t_half_days` and `transition_days`), the
  charge-sign gate (`gate`; opposite charges share periods, axis, edges and exposure definition, T2-1), the parameter
  count periods x signs plus the listed shared parameters with per-epoch sets refused (T2-5), `families` (Delta chi2
  table at every tau) and `family-toys` (toys under one family, fitted by all three) with `calibrate_families`; the C90
  ratio logistic fit (`c90-fit`, `c90-closure`, `c90-predict`: three stages, stage-3 errors propagated) and a
  hysteresis diagnostic from a fit result only (`hysteresis`). Campaign driver
  `examples/modulation-series-fit/t2_campaigns.py`; tests `tests/skills/hep_statistics/test_modulation_series_fit_t2.py`.
  Also: the bounded per-period profiling of `modulation_series_fit.py` takes projected (reduced) Newton steps and its
  outer variable projection uses only the free per-period parameters (a drift amplitude held at 0 no longer stalls
  the fit; interior fits equal the old ones within convergence tolerance, not identically); families take a committed
  `start_scan`; non-object inputs exit 2. The driver's synthetic supplement (`supplement-data-chunk`,
  `supplement-toys-chunk`, `supplement-calibrate` with a generating-point and completeness gate) is labelled
  SUPPLEMENTARY. Post-review fix round: `calibrate_families` enforces the committed failed-toy rule from the toy pilot
  (`--pilot` required; a set above the threshold gets `calibrated: false`, null p-values and a `partial` status) and
  gives each p its count, the bracket over the failed toys, the Monte Carlo error and "< 1/n" at zero; `hysteresis`
  refuses a loop whose slot changes parameter between periods (`slot-changes-meaning`; polarity epochs) or segments it
  (`--segment-by-epoch`); fits record `edm_free_subspace`. Limits carried with T2-2: no e+/e- family fit (the spline
  LIS has no lepton species), and p/pbar, with pbar errors of 4-16%, has little sensitivity to charge sign.

## 0.76.0 (2026-12-06)

Minor release (PRs #456, #457, #458, #459); contracts 3.29.0 unchanged (no file under `contracts/` changed),
`CORE_VERSION` 2.1.0 (from 2.0.0, minor: `core/simulation/digitize.py` gains `canonical_job` and `canonical_bins`,
`core/simcal/design_g4sim.py` the digitizer plan findings, and `core/simcal/toy.py` the guarded inverse CDFs with
`ppf_fast_listed`, `ppf_workers` and `ppf_guard`), the `geant4` adapter 0.21.0 (from 0.20.0: the `g4sim_digi` assets
changed), other adapters unchanged. **simcal evaluation on the g4sim path and the toy bootstrap are faster with the same
numbers (task g4sim-digi)**: the Python evaluator about 1.2 to 1.4 times, the toy reference about 2 times with one worker
and 3 times with four on SciPy 1.16.1 and 1.17.1 on x86_64, bit-identical; the C++ digitization `g4sim_digi` (7 to 14
times) runs only through `HEP_G4SIM_DIGI_BIN`, labelled "G5 not confirmed", until the maintainer confirms G5, which is
pending in this release. The task's final review (six fresh-context reviewers) found no defect in the code or its bit-identity; its record
findings are corrected in this release (advisory SFA-2026-067 now also covers g4sim_digi rows written directly for a job
with conditions, and the BTPE log fix). The
sci-fix entries G4SIM-EFFMAP-ROW-BY-BIN and G4SIM-DIGI-PYTHON-REFUSALS (S2) and G4SIM-DIGI-BTPE-K-SQUARED,
G4SIM-DIGI-INT64-RANGE and G4SIM-DIGI-SQUARES-LIBM-POW (S1, signed off by the maintainer) name 0.76.0, and advisories
SFA-2026-067 and SFA-2026-068 are fixed in 0.76.0. The upload package ships the newest 30 release manifests (0.50.0 to
0.76.0 in this release). No committed output is regenerated.

- **simcal g4sim-digi: g4sim_digi matches the Python digitization on large counts and squares, and refuses what Python refuses, including a BTPE log of a non-positive v found by the C++ review (sci-fixes G4SIM-DIGI-BTPE-K-SQUARED, G4SIM-DIGI-INT64-RANGE, G4SIM-DIGI-SQUARES-LIBM-POW, S1, advisory SFA-2026-068; G4SIM-DIGI-PYTHON-REFUSALS, S2, advisory SFA-2026-067).** The released `adapters/geant4/assets/g4sim_digi` drew binomial channel counts with excess tails for photon numbers of about 6e18 or more (`-k * k` overflowed int64 in BTPE; now `-(kd * kd)`), cast and summed counts in int64 without range checks (now exit 2, `int64-range`, where Python's exact integers leave int64; the PTRS candidate stays a double), and folded `resolution_scale ** 2` and `yield_relative_width ** 2` into `x * x` where Python calls the C library's `pow` (1 ulp apart for about 0.09 % of values; now `pow` with an exponent the compiler cannot fold). It also gave numbers for jobs `core/simulation/digitize.py` refuses: a job with conditions, a non-finite signal/lsb, mapped-transit rows of the wrong length, non-canonical bin keys, a non-finite photon draw, a NaN yield width and an overflowing square; it now exits 2 on each. The three S1 entries are graded C2, below the S1 minimum, as the author allowed for this task.
- **simcal g4sim-digi: a compact mapped-transit job with a missing bin digitizes (sci-fix G4SIM-EFFMAP-ROW-BY-BIN, S2, advisory SFA-2026-067).** `core/simulation/efficiency_map._row` read a bin's row at its position, so the transit skeleton of a job holding only some bins (`digitize._transit_document`, since 0.64.0) was refused with `map-bin` for every bin above a gap, where `g4sim_digi` finds the row by key. `_row` now keeps the positional path and otherwise finds the one row whose `bin` is the bin (`map-bin` when there is none or several). Inputs accepted before give the same rows.
- **simcal g4sim-digi: faster simcal evaluation on the g4sim path and a faster toy bootstrap, with the same numbers; the C++ digitizer waits for G5 (task g4sim-digi, approvals A67 and A68; `CORE_VERSION` 2.1.0 and the `geant4` adapter 0.21.0 with the 0.76.0 release).** Python stays the default and the normative reference. At the same seeds, every number that feeds a fit, a gate, a hash, a record or an export is bit-identical to the Python code before the task (float.hex or integer equality in every equivalence test, never a tolerance); WP6 above is the only change in results. The gains below come from `tools/bench/simcal_speed.py` in one Slurm job at the frozen commit 5bcd52e49 on one node (AMD EPYC 9654, BLAS and OpenMP threads 1, 3 repetitions, full sizes): first the base code (the benchmark's own commit 16599628c, whose simcal code is that of f744e72b0, release 0.75.0) on 1 CPU, then the task's code on 5 CPUs (only the toy's 4-worker variant uses more than one). The development record is `docs/dev/simulator-calibration/simcal-performance.md` (source repository only). **G5 is pending:** `adapters/geant4/assets/g4sim_digi/g5_confirmed.txt` ships empty, so a plan with `evaluator.digitizer` `g4sim_digi` does not build (`evaluator.digitizer_unconfirmed`), and `g4sim_digi` runs only through `HEP_G4SIM_DIGI_BIN` where `digi-assess`, the tests and the benchmark measure it, labelled "G5 not confirmed", until the maintainer confirms G5 for its source hash. The `g4sim_digi` and hybrid gains below hold for that use only until then.
- **simcal g4sim-digi WP2: the g4sim evaluator caches its batch tables and sums with NumPy, bit for bit (1.39x on coupling g4sim, 1.22x on quantile, Python path).** `G4simEvaluator` in `adapters/geant4/assets/g4sim_simcal_eval.py` builds a batch's tables once per evaluator, on the batch's first use (a bad batch still fails where it did, and is never cached), and keeps unwriteable NumPy columns next to them; the observable sums use `np.add.at` in row order, and the Birks rerun computes each term by the same IEEE operations and sums each (event, volume) with `math.fsum`, memoized per k_B. `evaluate` (two batches), `birks_bound_shift` +/-1, `resample` and `evaluate_from` equal a copy of the evaluator at f744e72b0 by float.hex (couplings quantile and g4sim, timing on, light yield by analytic reweighting, PDE routes 2_1 and 3, moved theta). One `evaluate` at 10^4 events, timing off, warm (median of the calls at moved theta): coupling g4sim 9.04 s -> 6.51 s, coupling quantile 13.99 s -> 11.47 s.
- **simcal g4sim-digi WP1b: coupling quantile through a Python/C++ hybrid (7.9x against the base Python path; G5 not confirmed).** `g4sim_digi --quantile-draws` draws, per (event, volume), the yield factor and, per bin (N_b = 0 included), N_b and the channel uniforms on the sub-streams `coupled_digitize` uses; Python computes the counts with scipy's binomial quantile function (`quantile_counts`, now the one copy shared with `coupled_digitize`) and sums them per channel with an exact int64 range check; `g4sim_digi --quantile-channels` runs the sensor and the electronics. The exchange files are little-endian int64/float64 with JSON headers checked against their sizes (a big-endian host refuses both modes); timing stays refused, as in `coupled_digitize`. Its output equals `coupled_digitize`'s. One `evaluate` at 10^4 events, timing off, warm: 13.99 s (base) -> 1.78 s (first call 3.56 s).
- **simcal g4sim-digi WP3: `g4sim_digi` reads condition snapshots through a side table; the "Python only" rule for conditions is lifted (D-1; Part B C24).** Python resolves the snapshot as `digitize.digitize` and `coupled_digitize` do: the canonical job replaces `conditions` by a marker `conditions_table` {id, cells, bytes} (id a fresh random token per call) and the evaluator writes the side table (per event its IOV segment; per segment, volume and channel the gain `sensor gain * gain_factor`, the threshold and the dead flag, floats as `float.hex`), read by `g4sim_digi --conditions TABLE` in all three modes. `g4sim_digi` exits 2 on a missing, foreign or truncated table, a table without the marker, or a raw `conditions` block, and on photoelectrons plus dark counts above 2^53 in a conditions job; a gain or threshold it cannot carry (or a threshold below 0) is `evaluator.digitizer_ineligible`, and what the snapshot lookup raises keeps Python's error with C++ not run. `digitize.job_with_keys` now keys conditions jobs; `core/simcal/design_g4sim.py` no longer gives `design.digi_keys_with_conditions` or `design.digi_conditions_not_python` and applies the stale-key and missing-key checks to every job; the reason text of the conditions row in `core/simcal/chain.py`, the docstrings and the hep-detector page `simulation-calibration/muon-detector.md` say so. Checks change, results do not.
- **simcal g4sim-digi WP5 (with the WP1a coupling): the plan chooses its digitizer, `evaluator.digitizer` `python` or `g4sim_digi` (D-2, D-3; 7.1x on coupling g4sim, 14.1x and 12.8x on digitization; G5 not confirmed).** The g4sim evaluator can digitize through `g4sim_digi`, located only by `HEP_G4SIM_DIGI_BIN` (never a plan field or a PATH search), on the canonical job of `digitize.canonical_job` and `digitize.canonical_bins` (the one copy of the eligibility rules; an int in a real field at most 2^53, an int `resolution_scale` at most 2^26) with `--no-times`; a call that cannot run there is `evaluator.digitizer_ineligible`, and where C++ fails but Python gives a value, `evaluator.digitizer_divergence`; it never falls back to Python. Build identity: `g4sim_digi --source-sha256` prints the source hash of the files listed in `g4sim_digi/sources.txt` (computed by CMake at configure time), the compiler and its version, and the declared FP contraction (`off` for GCC and Clang builds of `CMakeLists.txt`). A plan with `g4sim_digi` builds only with that binary (`evaluator.digitizer_binary`), with G5 confirmed for its source hash (`evaluator.digitizer_unconfirmed`), with a nominal batch (`evaluator.batch`), and after a self-check (`evaluator.digitizer_self_check`): the build identity (never cached), a grid of cases against Python (cached per host under the `core.hostcaps` state folder) and the nominal batch's first 2,000 events (never cached). Any other value of `evaluator.digitizer` is `evaluator.digitizer_unknown`. Evaluation outputs gain a `digitizer` field (implementation and the binary's SHA-256). `simcal_design.py digi-jobs` reports, when the plan has `evaluator.digitizer`, `design.digi_unknown_digitizer`, `design.digi_implementation_mismatch` (a `digi_jobs[].implementation`, absent read as python, other than the plan's) and `design.digi_ineligible` (with a contract, over the bound parameters' declared ranges). New `g4sim_simcal_eval.py digi-assess --plan --contract --batch --evaluations [--threshold-core-min M] [--apply OUT]` measures Python and `g4sim_digi` on the batch's first min(2,000, events) events at the nominal theta, runs the self-check, projects the core-minutes over the declared evaluations and recommends `g4sim_digi` only when the plan is eligible, a binary is set, the self-check passes, the projected Python time exceeds M (default 10 core-minutes) and G5 is confirmed; otherwise `python`, naming every failed condition; `--apply` writes the plan set to `g4sim_digi` only on that recommendation. Measured: one `evaluate` (coupling g4sim, 10^4 events, timing off, warm) 9.04 s (base) -> 1.27 s (first call 2.98 s); `digitize` on 2,000 events against the binary run only, 0.682 -> 0.0483 ms/event (timing off) and 0.666 -> 0.0520 ms/event (timing on).
- **simcal g4sim-digi WP4: guarded exact inverse CDFs in the toy chain (about 1.95x with one worker, about 3.0x with four; same values as scipy).** `core/simcal/toy.py` computes `poisson.ppf` and `binom.ppf` (every `ChainEvaluator`: MC predictions, generated data, the bootstrap, validation and closure runs) from a Cornish-Fisher candidate refined by unit steps and accepted only where scipy's own CDF puts it strictly inside its step, outside a relative 1e-6 band of the CDF values, the 1e-12 tails and the tested argument range (mu in [1e-300, 1e4], n in [0, 1e6]); every other element is recomputed with scipy's ppf. The path runs only when (scipy version, machine) is in `PPF_FAST_PAIRS`, which lists ('1.16.1', 'x86_64') and ('1.17.1', 'x86_64') after their full adversarial runs (every point equal to scipy's ppf bit for bit, no injected wrong candidate accepted); any other pair calls scipy as before. `HEP_SIMCAL_PPF_WORKERS` (default 1) splits arrays of at least 100,000 elements across that many spawned worker processes, capped at the CPUs the process may use. Toy `reference` (B = 500, 5,000 MC events) at exposures 500, 1,000 and 2,000: 5.62/11.11/22.24 s (base scipy) -> 2.86/5.72/11.38 s (1 worker) and 1.91/3.63/7.36 s (4 workers); `V_std` bit-identical across base scipy, plain scipy, 1 and 4 workers. The plain scipy call at the task's commit was 4 to 7 % slower than at the base in the same job, not explained.
- **simcal g4sim-digi: `g4sim_digi --uniforms` reads its decimal arguments exactly or exits 2 (C++ review suggestion; author decision "allow g4sim_digi --uniforms").** The keys and the sub-index were read with `std::stoul` and narrowed to uint32 without a check (KEY0 = 2^32 gave the uniforms of key 0; " 7", "+5", "1x" and "-1" were accepted); each argument now takes digits only, no leading zero, within its word (uint32 keys and sub-index, uint64 event and identity, int64 count), else `uniforms-argument`, exit 2. Valid arguments give the same output.
- **geant4 adapter 0.21.0 (from 0.20.0).** Changed assets: `g4sim_digi/g4sim_digi.cc`, `Samplers.hh` and `CMakeLists.txt` (the sci-fixes above, the build identity, `--no-times`, `--conditions`, the quantile modes, `--uniforms`; test-only hooks that CMake never builds), the new `g4sim_digi/sources.txt` and the empty `g4sim_digi/g5_confirmed.txt` (outside the source hash), and `g4sim_simcal_eval.py` (WP2, the `g4sim_digi` coupling, the self-check, `digi-assess`, the `digitizer` output field). Status unchanged (`demonstrated-on-synthetic-data`); Geant4 itself was not run for this version. Run of record: VALIDATION G4SIM-DIGI-GATES.
- **tools/bench/simcal_speed.py: wall-time benchmark of simcal on the g4sim path and of the toy bootstrap (task g4sim-digi).** `python3 tools/bench/simcal_speed.py --out RESULT.json [--cases NAME,...] [--reps N] [--quick]` makes its own synthetic inputs (no Geant4, no test fixture) and writes only the file named by `--out`. Cases: `eval-g4sim-10k`, `eval-quantile-10k` (one `evaluate` at 10^4 events, first and warm calls; Python, and `g4sim_digi` when `HEP_G4SIM_DIGI_BIN` names a binary, labelled "G5 not confirmed" while G5 is pending), `digitize-2k-off`, `digitize-2k-on` (2,000 events; Python against the binary run only) and `toy-reference-500`, `-1000`, `-2000` (scipy, and the guarded path with 1 and 4 workers). A variant the code under test lacks is recorded as "not available". Figures are measurements, not a gate.
- **ams-02 profile: the reconstruction page no longer links to a missing software module.** `modules/methods/reconstruction-and-data-quality.md` pointed to `../software/api-usage.md`, which this profile has never held; the sentence now names the companion profile `experiment:ams-02-private` (plugin `ams02-research`) as the source of AMS Offline library usage, as the working rules and `profile.json` already say. Profile version unchanged (2.2.1): no fact, claim or rule changes. `tests/tools/test_shipped_links.py` has no known-broken links left.

## 0.75.0 (2026-12-05)

Minor release (PRs #453, #454); contracts 3.29.0 and `CORE_VERSION` 2.0.0 unchanged, the `geant4` adapter 0.20.0
(from 0.19.0: the S6 and S7 cases gates and their card extracts are assets, and `g4sim_inventory.py collect` refuses a
short source), other adapters unchanged. **The upload package leaves out `docs/dev/`, `contracts/fixtures/` and
`adapters/geant4/tests/` and ships only the newest 30 release manifests (0.49.1 to 0.75.0 in this release)**: a
project scanned with `tools/scifix_advisories.py scan` from an installed copy sees `before_first_manifest` for
advisories whose range starts before the oldest shipped manifest. The J15 replay exits 2 when `recorded/` is
incomplete. The simcal checker refuses mid-chain injections into node 5 without a stage hand-off and unbound
injection endpoints (A66): the sci-fix entries SIMCAL-CHAIN-INJECTION-INTO-NODE5 and
SIMCAL-CHAIN-INJECTION-UNBOUND-NODE name 0.75.0, and advisory SFA-2026-066 is fixed in 0.75.0. No committed output is
regenerated.

- **Upload package: `docs/dev/`, `contracts/fixtures/` and `adapters/geant4/tests/` left out, the newest 30 release manifests only (author decisions 2026-12-01).** The zip (`git archive HEAD:plugins/hep-research`) drops from 4,980 to 3,592 entries (4,217 to 3,111 files) and from 101.2 to 62.3 MB. What shipped content needed moved out first: `docs/dev/engineering/product-framing.md`, `web-and-delivery-practices.md`, `docs/dev/example-authoring.md` and `docs/dev/detector-simulation/SOURCES.md`, `SUPPORT-MATRIX.md` moved to `docs/` (one-line pointers at the old paths; links and mentions updated); the S6 and S7 cases gates moved from `adapters/geant4/tests/g4proto/s6_gates/cases_gate.py` and `s7_gates/` to `adapters/geant4/assets/g4sim_cases_gate_s6.py` and `_s7.py`, reading their task card's tolerance table from verbatim extracts `g4sim_cases_s6.card_rows.json` and `_s7` (card SHA-256 equal to its latest registration, kept equal by a test), and refusing a missing `--program` file with exit 2; adapter:geant4 0.19.0 -> 0.20.0 declares the gates and extracts as assets, and its licence boundary says `tests/g4proto/s3_em/main.cc` stays in the source repository. The valid traceability fixture is copied to `skills/hep-authoring/assets/communication-traceability-example.json` (equality and strict-validation test). README links and skill directions into `docs/dev/` name source-repository records as plain text. Release manifests: only the window of the newest 30 ships (0.49.0 to 0.74.0); `tools/scifix_advisories.py scan` now reports `before_first_manifest` and `first_manifest` per advisory, and its note and the hep-computing playbook say that releases older than the first shipped manifest in an advisory's range may be affected but are not listed. J15 (`examples/design-minimal-spectrometer/run.py`) refuses a replay whose `recorded/` lacks any of the nine F4 study records or their label inputs (exit 2, `"status": "refused"` naming them; 0 every criterion passes, 1 one fails) instead of passing without the F4 criteria, and `g4sim_inventory.py collect` refuses a source whose run count differs from the 112 recorded runs (exit 1 with findings, no `--out` file; new `--root`), also part of adapter:geant4 0.20.0. `tools/check_packaging.py` knows the five left-out trees, checks code below a profile's own `tests/`, and enforces the manifest window (`manifest-window`, with the expected lines); `tests/tools/test_shipped_links.py` checks every relative Markdown link in a kept file.

- **simcal checker: mid-chain injections into node 5 only on a stage hand-off, and every injection endpoint bound (A66; issue H-SIMCAL-EDGES; sci-fixes SIMCAL-CHAIN-INJECTION-INTO-NODE5 and SIMCAL-CHAIN-INJECTION-UNBOUND-NODE, S2; advisory SFA-2026-066).** `core/simcal/chain.py` `g4sim_findings` (and so `simcal_chain.py candidates`) gave no finding for a mid-chain injection into the electronics (Table 1 row 5e) or readout (5r) node, and none for an injection whose `from` or `to` node has no Table 1 row in the plan's node binding: both were accepted silently (a wrong verdict). Part B section 11.4 and section 19 (C5): the only hand-offs are stages 3->4 (4b -> 5e) and 4->5 (5e -> 5r). Every other edge into 5e or 5r (from rows 0, 1, 2, 3, 4a; 4b -> 5r; 5e -> 5e; 5r -> 5r; 5r -> 5e; backward from 6-7) now gets `binding.injection_without_handoff`, and an endpoint with no `node_binding` entry, no `table1` or a `table1` that is not a row, whatever the node kind, gets `binding.injection_node_unbound`. The test pulse 4b -> 5e and 5e -> 5r stay legal; edges into 6-7 are unchanged. The hep-detector simulation-calibration index lists the rule. The binding examples have no such reference and are unchanged in verdict. `simcal_chain.py p4` is unchanged. Introduced in 0.67.0.

## 0.74.0 (2026-12-04)

Minor release (PRs #447, #448, #449, #450, #451); contracts 3.29.0 unchanged (approval A56: the six simcal schemas,
which carry their own schema ids as they have since 0.67.0, accept only the `simcal-*/1` ids; the contracts fixtures
declare core `>=1.0,<3.0`; a docstring of `contracts/migrate_simcal_ids.py`; no artifact type, field, vocabulary term,
rule or capability changes), `CORE_VERSION` 2.0.0 (from 1.18.0, major: `core/simcal/legacy.py` and the alias package
`core.calibration` are removed; A46, A47, A55), the `geant4` adapter 0.19.0 (from 0.18.0: `g4sim_calib_eval.py` is
removed; A56), other adapters unchanged. **simcal: the 0.69.0 schema ids, the opt-out
`HEP_RESEARCH_SIMCAL_ATTESTED_ONLY`, the `core.calibration` shim and the `calib_*.py`/`g4sim_calib_eval.py` stubs are
removed (A46, A47, A50-A57).** A file under an old id is refused, attested or not; read it with hep-research 0.73.x.
The 14 shipped profiles accept core `>=1.0,<3.0` with a patch release each (A54); a project that pins a profile's exact
version must move its pin. As the removal entry below says, the phase-3 Geant4 gate of simcal can no longer be rerun
from its recorded Geant4 products (`SIMCAL_G4_PRODUCTS`, whose zdc-fixture and rich-replica state files carry the
0.69.0 id `g4sim-calib-eval-state/1`) after 0.74.0 (A59, A61). The release also refuses every mid-chain injection into
sensor row 4b (H-SIMCAL-4B; A58, A64) and checks the cosmics template step noise on chi2 (H-KAPPA-TA). The sci-fix
entry SIMCAL-CHAIN-INJECTION-INTO-SENSOR names 0.74.0 and advisory SFA-2026-065 is fixed in 0.74.0; advisory
SFA-2026-062 (fixed in 0.73.0) is corrected, and the entry MUSCALE-COSMICS-TEMPLATE-STEP-NOISE (advisory SFA-2026-060,
fixed in 0.73.0) gains the H-KAPPA-TA follow-up and is signed off again. Committed outputs regenerated: PR #449
(`eic-profile-routing`, `bc-propagation-fit` and `ml-classifier-to-inference`, only the recorded profile versions; A62,
A65) and PR #451 (`stats-benchmarks/published-likelihood-sbottom` on Linux under the reproducible switch).

- **sbottom example regenerates on Linux under the reproducible switch (`published-likelihood-sbottom`).**
  `run.py` writes through `core.repro` (no host details, floats to 12 digits) and brackets the upper limit from
  S = 1e-9 with CLs(0) = 1 in the scan: at S = 0 the asymptotic CLs is 0/0, NaN on Linux, which stopped the root search.
  Outputs regenerated with 5,000 toys (Slurm job 8153899; pyhf 0.7.6, NumPy 2.4.6, SciPy 1.17.1). Every verdict and
  comparison status is unchanged. Asymptotic values are within 2e-7 relative of the previous (macOS) run. With the
  same seeds, the toy counts are identical except CLb at S = 9.5 (2573 vs 2560 of 5000). The observed toy limit and
  its MC range are unchanged; the expected -2 sigma toy limit is 3.212 (was 3.222). `docs/maintenance.md` no longer
  lists the example as an exception.

- **momentum_scale_fit.py cosmics checks the step noise on chi2 itself (H-KAPPA-TA; sci-fix MUSCALE-COSMICS-TEMPLATE-STEP-NOISE follow-up, advisory SFA-2026-060; issue H-KAPPA-TEMPLATE-AGNOSTIC).** Every fit that passes the template-step-noise model is also checked on chi2, whatever made the template: second differences of chi2 at the fit-point spacing (on a lattice at whole cells), within at most 3 fitted errors of the minimum and referred to it, are measured about a smooth polynomial; when their lower bound (0.1%) exceeds the model's step variance, the upper bound is held against the same limits and the fit is refused with `template-step-noise` (reason naming chi2). New report block `chi2_roughness` on every converged cosmics fit (otherwise outputs on the existing tests are unchanged). Newly refused: most samples smoothed, interpolated or rebinned onto a finer lattice before they are written (76 to 83% of previously converged toy fits on eight samples), exact templates with cells coarse for the resolution, sites on the bin edges, hard cuts or holes, and about 0.1% of fits on good random templates (1 of 1129). Not covered: smoothing longer than the fit-point spacing (kept fits there have pull widths 1.17 to 2.6; more data keep more), rows jittered by 0.01/TeV (about half kept) or more (nearly all kept). The rule was changed twice after judged runs or review (disclosed in the ledger and VALIDATION DC-H-KAPPA-TA).
- **simcal: the 0.69.0 names are removed (approvals A46, A47, A50-A57, A59, A61-A63, A65; `CORE_VERSION` 2.0.0 with the 0.74.0 release, A55).** Files written by hep-research 0.69.0 and earlier under the `calibration-*/1` and `g4sim-calib-eval-state/1` schema ids are no longer read, attested or not: every `simcal_*.py` script refuses a document holding one at any depth (exit 2, `simcal.legacy_schema_id_removed`, naming 0.73.x and `contracts/migrate_simcal_ids.py --check`; A51), and the six simcal schemas accept only the `simcal-*/1` ids. `HEP_RESEARCH_SIMCAL_ATTESTED_ONLY` and `HEP_RESEARCH_SIMCAL_ID_ATTESTATIONS` have no effect; to read such a file use hep-research 0.73.x. A 0.69-era ledger or ask/tell state cannot be continued: start a new one. `contracts/migrate_simcal_ids.py` keeps its behaviour and output (`--check`; `--attest` writes the attestation 0.73.x reads; `--rewrite` still unused until approved; A50); only its docstring changes, and its id table now lives in `core/simcal/migrate.py`. The phase-3 Geant4 gate of simcal can no longer be rerun from its recorded Geant4 products, whose evaluator states carry `g4sim-calib-eval-state/1` (A59, A61). Removed: `core/simcal/legacy.py`; the alias package `core.calibration` (import `core.simcal`); the 18 `skills/hep-statistics/scripts/calib_*.py` stubs (use `simcal_*.py`); `adapters/geant4/assets/g4sim_calib_eval.py` (use `g4sim_simcal_eval.py`; geant4 adapter 0.19.0, A56). Contracts 3.29.0 unchanged (A56). The 14 profiles accept core `>=1.0,<3.0` and take a patch release each (A54): a `hep-research.project.json` that pins a shipped profile's exact version must move its pin (`project.version_pin_mismatch`): `experiment:ams-02` 2.2.0 -> 2.2.1, `experiment:eic` 0.6.1 -> 0.6.2, `experiment:synthetic-collider` 1.0.0 -> 1.0.1, `reference:detector-atlas` 0.3.1 -> 0.3.2, `reference:geometry-cases` 0.2.0 -> 0.2.1, `theory:qcd-r-ratio` 1.0.0 -> 1.0.1, `theory:qed-benchmark` 1.0.0 -> 1.0.1, and 0.1.0 -> 0.1.1 for `theory:cr-secondary-antiprotons`, `theory:cr-secondary-ratio`, `theory:dis-parton-model`, `theory:drell-yan-lo`, `theory:heliospheric-modulation`, `theory:higgs-bb-width` and `theory:tmd-gaussian-lo`; the `cr-secondary-ratio-closed-form` provider declares its own version and stays 0.1.0 (A63). Three committed example outputs (`eic-profile-routing`, `bc-propagation-fit`, `ml-classifier-to-inference`) record the new profile versions (A62, and the same follow-up for the third). The phase-5 identity gate is judged with its 32 new-id cases byte-identical and its 23 old-id cases refused (A52); golden unchanged.
- **simcal checker: every mid-chain injection into Table 1 row 4b is refused (A58; issue H-SIMCAL-4B-SINGLE-PE; sci-fix SIMCAL-CHAIN-INJECTION-INTO-SENSOR S2, advisory SFA-2026-065).** `core/simcal/chain.py` `g4sim_findings` (and so `simcal_chain.py candidates`; `p4` is decided from the DAG alone and is unchanged) gave `binding.injection_single_pe` only for an injection from rows 2, 3 or 4a into the row-4b sensor node; one from row 0 or 1 (for example the RICH radiator -> sensor edge of full optical tracking), from another 4b node, or a backward edge from 5e, 5r or 6-7 was accepted silently (a wrong verdict). Part B section 11.4 and section 19 (C5): no hand-off exists before or inside response stage 3. Every such edge is now refused, also under the PDE split with sensor efficiency 1; 4b -> 5e (the 3->4 hand-off) stays legal. The hep-detector RICH and DIRC pages and the RICH binding example's note now say that only the known-photon-count reference (1 -> 4a, A44 Q3) becomes declarable with sensor efficiency 1 and the `photons.csv` thinning. The binding examples have no such reference and are unchanged in verdict. Introduced in 0.67.0. Advisory SFA-2026-062 (published with 0.73.0) and its two ledger titles (SIMCAL-CHAIN-BINDING-PARAMETER-NOT-READ, SIMCAL-CHAIN-INJECTION-BEFORE-STAGE3) are corrected to name `simcal_chain.py candidates` only, not `p4` (`p4` takes no plan and was never affected); the released 0.73.0 entry below is corrected the same way.
- **simcal toy test independent of the other test modules (tests only; issue H-SIMCAL-TOY-TEST-POLLUTION).**
  `test_simcal_toy`'s `test_unknown_evaluator_is_incomplete` empties the evaluator registry for its own duration: run in
  one process after `test_simcal_g4sim_eval`, which imports the Geant4 adapter's evaluator and so registers `g4sim`, it
  failed with `KeyError: 'documents'` instead of `EvaluatorUnavailable`. CI and the campaigns run one process per module,
  so it never showed there.

## 0.73.1 (2026-12-02)

Patch release (PRs #441, #442, #443, #444, #445); contracts 3.29.0 unchanged (`contracts/design.py` reports the
one-sided comparison uncertainty rounded under the reproducible switch and the design fixtures are regenerated; no
artifact type, field, vocabulary term, rule or capability changes), `CORE_VERSION` 1.18.0 (from 1.17.0: the new module
`core/repro.py`, the `HEP_RESEARCH_REPRODUCIBLE=1` switch; backward compatible), adapters unchanged. The 0.74.0
removals (old simcal ids, the opt-out, the `core.calibration` shim, the `calib_*.py` stubs, `CORE_VERSION` 2.0.0; A46,
A47) are not part of it; in 0.73.x `HEP_RESEARCH_SIMCAL_ATTESTED_ONLY=0` still reads unattested files with a warning.
The sci-fix entry CHK-AT-02-02 names 0.73.1 (signed off, PR #443), and advisory SFA-2026-064 is fixed in 0.73.1.
Committed outputs regenerated: PR #442 on E2 (the design fixtures in `contracts/fixtures/design` and the examples
`design-collider-tracker`, `design-minimal-spectrometer`, `design-space-spectrometer` and `geant4-thin-silicon`), and
PR #445 under the switch (the same design fixtures and design examples, `design-search-j16`, `bc-propagation-fit`,
`ml-classifier-to-inference`, and the predictions and derivations of the theory profiles `cr-secondary-antiprotons`,
`dis-parton-model`, `drell-yan-lo` and `tmd-gaussian-lo`).

- **Reproducible runs: `HEP_RESEARCH_REPRODUCIBLE=1` (H-XPLAT; author decision 2026-12-02).** One switch (`core/repro.py`; on only when exactly `1`) makes the hep-detector design tools whose output `evaluate_design.py` stores (`tracker_resolution`, `charge_confusion_rate`, `calorimeter_resolution`, `design_estimates`, `multiple_scattering`, `propagate_scale_distortion`, `cherenkov_angle`, `pid_separation_power`, `toy_spectrometer`), `evaluate_design.py`'s run records, the `bc-propagation-fit` and `ml-classifier-to-inference` writers, the theory `make_artifacts.py` and the `derive.py` that record an environment, and the design fixture writer round floats to 12 significant digits before they are used, written or hashed, and record no host (python `"3"`, platform and package versions `"reproducible run (not recorded)"`). Behaviour is unchanged unless the switch is set: a normal run keeps full precision and the real platform. The example `run.py` scripts that depend on it set it for their own run. Regenerated under the switch on E6 (Linux, glibc 2.34, Python 3.13.2, NumPy 2.4.6): design-space-spectrometer, design-collider-tracker (previously written on macOS), design-minimal-spectrometer, design-search-j16, bc-propagation-fit, ml-classifier-to-inference, six predictions of four theory profiles, three derivations and the design contracts fixture; values move by the rounding only (the Gaussian-core charge confusion, an erfc tail, by up to about 2e-10 relative, since its upstream resolution is rounded first); no verdict moves. Tests compare committed outputs numerically through one comparator (`tests/_outputs.py` `numeric_differences`) instead of byte pins, so they no longer depend on the C library's last bits; `theory:cr-secondary-ratio`'s predictions (pinned at rel 1e-12 by its provider test; its `make_artifacts.py` writes full precision even under the switch), the job-of-record reconstruction examples, `recorded/` folders and `stats-benchmarks/published-likelihood-sbottom` (needs pyhf) are left as they are. Under the switch `evaluate_design.py`'s search-versus-official diagnostic rounds the search value before subtracting, and the design report's comparison-basis `uncertainty_one_sided` is reported rounded (the decision uses the unrounded value). The test package clears the switch on import; do not export it for test runs. `docs/maintenance.md`: regenerate on any machine with the switch, no longer only on E2.
- **Tests that depended on the host or the checkout (tests only).** `test_input_inspector`'s survey of profile and example JSON now samples committed files only (`git ls-files`; every file outside a checkout): an untracked output over the probe budget in `examples/` (a `live.py` run on E2) shifted the sample and failed with `budget-bytes`. `test_t12_a13_gpu` expects the `process_to_import` timing only where the launch time is known (`/proc` or `--launched-at`): on macOS with PyTorch it is correctly left out. The `run_all_checks.py` timeout test's positive control is a fixture module that always passes, not `test_reference_inventory`, which failed whenever the inventory was stale. Seen in the E2 run of 2026-12-02 (5 failures; the other 3 came from the stale inventory at cc7ff1d04, regenerated in PR #442).
- **hep-authoring manuscript scan-time test: 8x size step (tests only).** `test_scan_time_is_linear_in_lines` and its negative control `test_scaling_check_rejects_a_quadratic_scan` now time inputs 8 times apart (10k vs 80k lines; 1000 vs 8000 for the quadratic control) against a limit of 8^1.5 (about 22.6), not 4 times apart against 10: CI runners measured the quadratic control at 8.5 and 9.76, under the old limit. Measured with four copies running at once: linear 8.8-9.1, quadratic 60.7-64.6. No script changes.
- **tracker_resolution.py curvature error far from the origin or with one much more precise layer (CHK-AT-02-02; sci-fix CHK-AT-02-02, S1, advisory SFA-2026-064).** `momentum` fitted the curvature from the raw layer positions (the normal matrix of (1, x, x^2) solved by Cramer's rule) and lost precision as the positions moved away from the origin, roughly as (offset/span)^6: for five layers over 1 m, 10 um, a relative error of about 1e-8 at offset/span 8, 4e-5 at 32 and 3 % at 100; 5 equally spaced layers gave sigma_k 7 % too small at 100 m from the origin and 8.6 times too small at 300 m (status ok), and a traceback at 200 m. The same happened at any origin when one layer was about 1e4 or more times more precise than the others and not at position 0 (0, 0.5, 1 m with 1e6, 10, 1e6 um: 98 % too small, status ok). On older versions, positions given relative to the most precise layer avoid both. The positions are now centred on their weighted mean and scaled by the half span, and the fit is solved by a two-pass modified Gram-Schmidt QR; only ill-conditioned fits (a column keeping at most 1e-8 of its norm) are refused, with a message that names the cause, and resolutions or derived values outside the floating-point range are refused with exit 2 instead of a traceback. Layouts within a few metres of the origin (every committed example) change in the last digits only; design-collider-tracker, design-space-spectrometer, design-minimal-spectrometer and the design contracts fixture are regenerated on E2. Affected since 0.14.0.
- **geant4_benchmarks.py help and docstring (CHK-AT-09-05, CHK-AT-09-06, CHK-AT-09-07).** `--help` prints the whole module docstring with the detector benchmarks' config keys, as `geant4-study-protocol.md` says; the docstring names the config keys of the g4sim field-propagation and material-definition benchmarks and what the g4sim path checks, and the scope-keys usage names `--ir`; tof-layer-consistency defines `sigma_t_ps` as the uncorrelated single-hit resolution of one layer (the reco spec's `tof.sigma_t_ps`; a common-mode term cancels and is not included). No value changes; geant4-thin-silicon and design-minimal-spectrometer are regenerated on E2 for the script hash.

## 0.73.0 (2026-12-01)

Minor release (PRs #435, #436, #437, #438, #439); contracts 3.29.0 unchanged (two new simcal sidecar schemas,
`simcal-id-attestation/1` and `simcal-id-migration/1`, carry their own schema versions as the simcal schemas have since
0.67.0; no artifact type, field, vocabulary term, rule or capability changes), `CORE_VERSION` 1.17.0 (from 1.16.0:
`core/simcal` gains the id attestation and the attested-only reader rule, `chain` and `pde_split` the A44 Q1-Q3
findings, `core/stats/template_fit` the Q4 starts), adapters `acts-tracking` 0.3.1, `calo-cluster` 0.2.1 and
`photon-likelihood` 0.3.1 (from 0.3.0, 0.2.0, 0.3.0; PR #436), other adapters unchanged. **simcal: old schema ids are
read only for attested files from this release (approvals A40, A46).** Attest 0.69.0-era files with `python3
contracts/migrate_simcal_ids.py PATH... --attest OUT` and name OUT in `HEP_RESEARCH_SIMCAL_ID_ATTESTATIONS`; in 0.73.x
`HEP_RESEARCH_SIMCAL_ATTESTED_ONLY=0` reads unattested files with a warning. A file written again after its attestation
(an appended ledger, an ask/tell state) needs a fresh attestation. 0.74.0 removes the old ids, the opt-out, the
`core.calibration` shim and the `calib_*.py`/`g4sim_calib_eval.py` stubs (`CORE_VERSION` 2.0.0; A46, A47). It ships
Stage H of the detector content program (H-KAPPA2, H-MSORACLE, H-S1SIGN, H-JOR (jobs of record), H-NOISE, H-ENDPLANE-A,
H-BAYES-WBB, H-DRMS, H-EXEC, H-KAPPA-WR, H-KAPPA-SL, the simcal id migration (H-SIMCAL-MIG and follow-ups)). The sci-fix
entries MUSCALE-COSMICS-KAPPA-FALSE-MINIMUM, MUSCALE-COSMICS-TEMPLATE-STEP-NOISE, CHK-AT-03-02,
SIMCAL-CHAIN-BINDING-PARAMETER-NOT-READ, SIMCAL-CHAIN-INJECTION-BEFORE-STAGE3, SIMCAL-CHAIN-OPTICAL-PDE-EFFICIENCY-ONE,
STATS-BB-FIT-TRAPPED-START name 0.73.0, and advisories SFA-2026-059, -060, -061, -062, -063 are fixed in 0.73.0. No
committed output is regenerated.

- **Jobs of record: acts-tracking 0.3.1, calo-cluster 0.2.1, photon-likelihood 0.3.1 (H-JOR, PR #436; Stage A audit items CHK-AT-10-01, -10-02, -10-04, -11-03, -11-04, -11-05, -13-03, -13-04 and the calo T08 sibling).** Recorded as post-freeze changes with new jobs of record (8063442 for acts-tracking; 8062865 for calo-cluster and photon-likelihood). An empty `--product-id` is refused before any file is written; help, docstring and example texts are corrected; the photon and calo records cite their evaluations (13 of 13 and 8 of 8 gates). The jobs reproduce the earlier binaries, findings, strata and refits; pins and t12 recipe files are renewed from the jobs. No result changes.
- **momentum_scale_fit.py cosmics follow-ups (H-KAPPA2; sci-fixes MUSCALE-COSMICS-KAPPA-FALSE-MINIMUM S1, MUSCALE-COSMICS-TEMPLATE-STEP-NOISE S1, advisories SFA-2026-059, SFA-2026-060; MUSCALE-COSMICS-CAP-REMEDY S3; MUSCALE-COSMICS-METHOD-BIAS doc).** On very coarse grids a refined window far from the true minimum could be accepted as converged; an accepted round whose lowest chi2 is more than 1 above the declared scan's lowest, or whose parabola predicts more than 4 times the scanned chi2 rise at both neighbouring grid points, is now refused with `coarse-kappa-grid` (new `refinement.scan_check` block). A template of single entries (no weights, or one common weight) makes chi2 a step function of kappa; when the predicted kappa scatter exceeds 0.3 of the error or the error scatter exceeds 10 %, the fit is refused with the new flag `template-step-noise` (block `template_step_noise`); for fit points about 0.35 of the error apart this refuses unweighted templates below roughly 1000 times the data. Templates of unequal weights at random positions are checked with the sum of squared weights, and every regular lattice of cells (an exact or a binned template) with each site's variance d^2/6 (H-KAPPA-WR, H-KAPPA-SL); a template smoothed, interpolated or rebinned onto a finer lattice before it is written is not detected (issue H-KAPPA-TEMPLATE-AGNOSTIC), and some coarse or holed exact lattices are now refused (fail-closed; the reason names finer cells). A refusal after the round cap names the grid step first. The method's pull-mean bias away from zero (about 0.05-0.07 sigma at kappa = +-0.2/TeV, mostly from the error's kappa dependence) is documented. Introduced in 0.71.0.
- **hep-computing executor qualification robustness (H-EXEC).** G5's case "the live lease of a killed owner is not taken over" now also requires the live-lease refusal reason (issue H-G5-LEASE-REFUSAL-UNDETECTED: with the live-lease refusal disabled, G5 still passed). `_spawn_until` bounds its wait whether or not a fault-injection child prints, uses poll (no descriptor limit), and bounds the drain after the kill. No qualification digest changes; records qualified before keep their admission, and a fresh `qualify` applies the stronger G5 check.
- **multiple_scattering.py: the scattering term counts only the material inside the measured span (sci-fix CHK-AT-03-02, S1, advisory SFA-2026-061).** When the layers give positions (`z_m`), passive material listed before the first or after the last measuring layer no longer enters the scattering term, crossover and MDR; without positions the numbers are unchanged and a warning names the listed outside material. Evidence: PDG eq. (35.70) and an independent general-broken-lines fit (Kleinwort, arXiv:1201.4320v1). Affected since 0.3.0.
- **Sci-fix ledger maintenance (H-S1SIGN).** Maintainer sign-off of 16 S1 entries from 0.4.0 to 0.24.0 (scopes state where discrimination is D1, below the S1 minimum); BAYES-T24 is split into BAYES-T24-DIAG and BAYES-T24-WBB (one entry is one fix); stale records corrected (DR-WP2-06-CALO run numbers, ML-NEGWEIGHTS mutant killer, PERIODICITY-REFIT environment label and fixed event, ANISO-WEIGHTED-COV detail and test count, CLS-LOGINTERP scope).
- **Sci-fix evidence for two S1 entries below the minimum (H-BAYES-WBB, H-DRMS).** BAYES-T24-WBB (the signed-weight refusal of `core/stats/template_fit.py`) gains a published oracle (Bohm and Zech, NIM A 748 (2014) 1, Table 1), an exhaustive check of 791 weight multisets, an invariant, a negative control, parent records and six killed mutants (C1/D2 -> C3/D3; maintainer sign-off). DR-WP2-06-MS (`multiple_scattering.py` beta(R)) gains an oracle on 39 printed rows of the PDG 2025 muon table for iron, closing its transcription gap; D2 stays out of reach because the fix's parent has no mass input (C3/D0; maintainer sign-off with that scope). No behaviour changes.
- **multiple_scattering.py end-plane convention documented (H-ENDPLANE-A; issue H-MS-ENDPLANE).** The scattering term counts the first and last measuring planes whole: for N equally spaced thin planes the uniform-medium term over the full span gives tool/exact = sqrt(N(N-2))/(N-1) against the broken-lines result (about 1% or better for N >= 8), while excluding the end planes would understate by (N-2)/(N-1). A closed-form test (N = 3..12) pins this. No number changes.
- **Load-robust tests (H-NOISE).** `test_revocation` source tests no longer fail when TMPDIR sits under a group-writable directory (they choose a qualifying folder, `HEP_TEST_LOCAL_TMPDIR`, or skip naming the blocker); the G5 lease-window test moves to the slow tier and skips with the measured call time when a 15 s lease cannot fit six delayed calls; the event-display export test skips below the `root-uproot` extra's uproot/awkward floor. No assertion is weakened.
- **simcal: id attestation for the old schema ids: the attested-only rule on in 0.73.0 with a temporary opt-out, their removal in 0.74.0 with `CORE_VERSION` 2.0.0 (A40-A43, A46, A47).** New `contracts/migrate_simcal_ids.py` (`--check`, `--attest OUT`) verifies files written under the 0.69.0 ids (their own hashes recompute, cited hashes resolve or are listed open, unknown old-looking ids refused) and writes a `simcal-id-attestation/1` (new schema); nothing is rewritten. `core/simcal/legacy.py` gains the attested-only rule, **on in this release** (`ATTESTED_ONLY = True`; it was off in 0.72.x): `legacy.is_schema` and `core.simcal.io.load` read an old id only for a document attested in `HEP_RESEARCH_SIMCAL_ID_ATTESTATIONS` and refuse any other (`simcal.legacy_schema_id_unattested`, exit 2). To keep reading a 0.69.0-era file, attest it (`python3 contracts/migrate_simcal_ids.py PATH... --attest OUT`) and name `OUT` in `HEP_RESEARCH_SIMCAL_ID_ATTESTATIONS` (paths separated by `os.pathsep`); a file written again after its attestation (an appended ledger, an ask/tell state) needs a fresh `--attest`. The verifying rewrite core (`--rewrite`, `simcal-id-migration/1`) ships unused until the author approves it and refuses to write files. The phase-5 identity gate's 23 old-id inputs are attested beside the golden (A41); the golden is unchanged. A46: in 0.73.x `HEP_RESEARCH_SIMCAL_ATTESTED_ONLY=0` is a temporary opt-out that reads unattested old-id files with the warning `simcal.legacy_schema_id_opt_out` (any other value keeps the rule on); 0.74.0 removes the opt-out and the old ids (`CORE_VERSION` 2.0.0). The `simcal.legacy_schema_id` notice now names both dates. The `core/calibration` shim and the `calib_*.py` / `g4sim_calib_eval.py` stubs are now removed in 0.74.0 with the old ids (A47; their notices said 0.73.0).
- **simcal checker (A44, Q1-Q3; sci-fixes SIMCAL-CHAIN-BINDING-PARAMETER-NOT-READ S2, SIMCAL-CHAIN-INJECTION-BEFORE-STAGE3 S2, SIMCAL-CHAIN-OPTICAL-PDE-EFFICIENCY-ONE S2, advisory SFA-2026-062).** `core/simcal/chain.py` `g4sim_findings` (and so `simcal_chain.py candidates`; corrected 2026-12-03: an earlier text also named `p4`, which takes no plan and was never affected) now finds a response-pipeline binding to a stage parameter that g4sim's digitization never reads (`binding.parameter_not_read`; sensor stages and the scintillation stage), a mid-chain injection before response stage 3 (`binding.injection_before_stage3`), and a known-photon-count injection after full optical tracking unless the PDE split is declared on the sensor surfaces and the plan states their efficiency as 1 (`binding.injection_optical_pde`; new `node_binding.sensor_efficiency`); `simcal_contract.py check --model-documents` reports `pde_split.optical_efficiency_not_one` when, for such an injection into the PDE node of a fixed split without an efficiency map or mapping, the production detector spec's sensor efficiency is not 1. These were accepted silently before (a wrong verdict). The hep-detector binding examples are unchanged. Introduced in 0.67.0.
- **core/stats template fit (A44, Q4; follows CHK-AT-08-01; sci-fix STATS-BB-FIT-TRAPPED-START, S1, advisory SFA-2026-063).** `bb_fit` and `bb_toys` ran the Barlow-Beeston fit only from the naive fit's point; when the naive fit stopped at a yield floor (about 1e6 events per bin) the BB fit stayed there with status ok (9 of 30 reproducer toys, rate about 1e-7 against 0.01-0.05). The BB fit now also starts from the floored naive point and the equal split and keeps the deepest maximum (by more than 0.05 in lnL), so untrapped fits are unchanged bit for bit. Affected since 0.3.0.

## 0.72.0 (2026-11-30)

Minor release (PRs #421, #430, #431, #432, #433); contracts 3.29.0 unchanged (the `survival` definition text in
`contracts/vocab/core.json` and `effects.json` and one tool summary string changed; no schema, rule, vocabulary term or
capability changes), `CORE_VERSION` 1.16.0 unchanged (under `core/` only the text of the simcal alias notices, which
now name 0.73.0, and of `core/OWNERS.json` changed), adapter versions unchanged. It ships the survival vocabulary
follow-up (PR #421) and Stage G of the detector content program: phases 1 and 2 (PR #430), PDG 2026 citations
(PR #431), load-robust tests (G-FLAKES, PR #432) and phase 5 (PR #433). The simcal aliases are kept through 0.72.x and
removed in 0.73.0 (approval A39). The sci-fix entry MUSCALE-COSMICS-KAPPA-GRID-STEP names 0.72.0, and advisory
SFA-2026-058 is fixed in 0.72.0. No committed output is regenerated.

- **contracts: the `survival` definition names the charge-changing case** (documentation fix CONTRACTS-SURVIVAL-CHARGE-CHANGING, doc; follows F-XREF-3-CORRECTION-CHAIN-CHARGE-CHANGING, issue CHK-AU-02-07). `contracts/vocab/effects.json` (effect `survival`) and `contracts/vocab/core.json` (`response_corrections`) now say a species crosses "without an inelastic (for a charge-tagged selection, charge-changing) interaction", as `correction-chain.md`, `nuclear-interactions-in-detector-material.md` and hep-theory's `nuclear-cross-sections.md` already do. Definition text only: contracts 3.29.0 and catalog 1.1.0 are unchanged, and no validator reads the text.
- **hep-detector: transition radiation page split (G-TR-SPLIT).** `transition-radiation-detectors.md` (31,144 B, over the 24 KB soft limit) is split by topic: TR emission and radiator relations, the radiator, `gamma`-window, photon-detection and architecture methods, the single-environment techniques (hadron separation, the Lorentz factor of nuclei, silicon TR), their example items and their Environment coverage rows move verbatim into the new `transition-radiation-physics-and-design.md` (14,033 B), linked from the `event-reconstruction.md` hub. `transition-radiation-detectors.md` (21,337 B) keeps reconstruction, identification, calibration, deliverables and the Tool hooks of `transition_radiation.py`, with summary lines and links at each cut.
- **hep-detector: cross-reference and wording follow-ups (G-XREF, lead).** `core-stats-guide.md` links back to the simcal detector types (the page frees the bytes it needs under the quick-load budget); `docs/dev/detector-reconstruction/coverage.md` and `t11-cells.md` cite `reconstruction-method-contract.md` for t0; `timing-detectors.md` tags start-time and bunch t0 COL, keeps FXT for start counters only (arXiv:1807.02070 sec. 2, pp. 2-3) and marks FXT bunch-timing and luminosity monitors a gap, its Data sample line separates singly charged samples from nuclei (one charge per heavy-ion beam: arXiv:1609.09064 sec. 2, p. 2), and Table 9 of `detector-comparison-tables.md` points FXT start counters there; the simcal index title and the hep-detector README use the simcal name; `particle-identification.md` points TR emission, radiators and absorption at the new physics-and-design page.
- **hep-detector bibliography (G-BIB).** The arXiv:2007.07624 entry records v2 and secs. 6.1, 6.1.1; the main bibliography records the version and sections read for the Gaussian-sum filter, adaptive vertex fit, ACTS, CMS tracker and DAMPE tracker papers that `track-fit-extensions-and-material-mapping.md` cites, and its PDG entry carries its DOI; eight DOIs that were full entries in more than one split file keep one full entry in the file that owns the topic and short cross-references elsewhere, with every locator the citing pages need.
- **check_layering.py experiment names (G-NOMAD, G-NAMES).** The experiment-name list gains NOMAD, OPERA, ICARUS, MINERvA, KM3NeT, ANTARES, Borexino, KamLAND, Daya Bay, GERDA, CREAM, BESS, Telescope Array, ZEUS, HERMES, BESIII, NA62, CLAS12, GlueX, Mu2e, CBM, MicroBooNE, HAWC, LHAASO and XENON1T (CTAO and H.E.S.S. spellings too); multi-word names match across line breaks. The mentions of MicroBooNE, HAWC, LHAASO and XENON1T that sat outside example blocks are now inside them, with their citations and environment codes.
- **Routing cases (G-ROUTE).** Twenty static routing cases for TOP, ring reconstruction, transition radiation, radiation damage and Crystal Ball (direct to hep-detector and neighbours owned by hep-ml, hep-computing, hep-measurement and hep-statistics, in English and Traditional Chinese); no skill description changes.
- **cherenkov_ring_reconstruction.py warnings and calorimeter_cluster_shapes.py duplicates (G-RING-ECAL-MINOR).** A pixel whose sub-cell span cannot be computed (a neighbour point the optics cannot reach, e.g. at a mirror sphere's edge) is counted and warned about, with the m it used; the coarse-subdivision threshold and the single-row warning are pinned by tests. `read_product` now refuses duplicate cell rows for one channel and a member channel listed twice in one object (labelled exit-2 rejections); both ran before, with the last row winning or the member counted twice. A channel shared by two objects still runs.
- **Label-unit remarks (G-LBL-MINOR; tests and docs only, no result changes).** New tests: the `bench_ms_reference` thickness guard; that `check_geant4_study` convergence and variations files whose only label is `unvalidated` carry no label fields (stated as the one exception in the hadronic page's Tool hooks; the scripts are unchanged, since E2-recorded outputs pin their hashes); `silicon_hits.py` places the binary before its sidecar and replaces (does not write through) a destination symlink, and its docstring says a restored older file gets its bytes back but not its mode or inode; `calorimeter_resolution.py` names its outputs per mode in its docstring and contract summary (for `--shape-fit`, `status` is the run status and `status_label`, `status_labels`, `not_observed` are outputs); the `momentum_scale_fit.py` kappa coverage test now uses 240 toys against an exact template and catches an error mis-scaled by about 1.12x (was about 1.35x), in less time.
- **PDG 2026 (G-PDG-SRC, G-PDG-P1 to P4).** Every PDG citation in the hep-detector, hep-statistics and hep-citations references, the hep-detector scripts' comments and the tests' docstrings now cites the 2026 Review of Particle Physics (F. Takahashi et al., Int. J. Mod. Phys. A 41, 2630011 (2026), DOI 10.1142/S0217751X26300115), re-read 2026-11-29 from the cached 2026 chapters. No cited statement or number changed; pages moved (mostly up to one page earlier in Particle detectors at accelerators) and some labels were renumbered: the 2024 eq. 35.43 is 2026 eq. 35.50 (p. 92), 2024 eq. 35.61 is 2026 eq. 35.68 (p. 112), and the 2024 Statistics Tables 40.3/40.4 are 2026 Tables 40.2 (p. 31) and 40.3 (p. 33), with the same values. Citation errors fixed on the way: a nonexistent 'sec. 30.6' (now sec. 30.2.2, p. 14), the cosmic-ray indices (sec. 30.1, p. 1). Files whose bytes are recorded by E2 or recorded outputs keep their RPP 2024 locators (`geant4_benchmarks.py`, `tracker_resolution.py`, `multiple_scattering.py`, `charge_confusion_rate.py`, the `elements-ciaaw-pdg-2024.json` and `pdg2024_poisson_tables.json` data), as does the Bethe rule in `geant4-physics-rules.json` (its test accepts only `RPP 2024`).
- **Load-robust tests and hep-computing qualification probes (G-FLAKES).** `executor_capabilities.py qualify` no longer fails a correct host under load: the G2 positive control learns its child's start over a pipe instead of assuming a fixed start-up time, the G5 takeover case uses a 15 s lease and waits for its recorded expiry, and the G2 late-write children write only after a release file the qualifier creates after its last run (a slow but correct stop is no longer read as a late write); it still fails every broken runner or control layer it failed before. Tests made robust without weakening an assertion: the `control_layer_c2` lease takeover, the `workflow_b1` child that ends just after the step, the `t12_partition` k7 resubmission, and the hep-authoring review tests that misread a slot id such as `S3` in the checkout path.
- **hep-detector description (G-ROUTE-DESC).** The description names TOP (time-of-propagation) counters, Cherenkov/RICH ring reconstruction, transition radiation (TRD), radiation damage and Crystal Ball resolution shapes, at 1,006 of 1,024 characters (was 1,016). Live routing eval of the 122 cases that involve hep-detector (claude-sonnet-5-5): 116 pass; `t19-quick-3`, `b-flux-d5-2`, `c-nuc-cc-1` and `c-nuc-surv-2` also fail with the previous description; a control run (3 repeats, old vs new) found `th18-pht-1` (SIDIS) lost when "fixed-target" was trimmed, so it was restored.
- **Cosmic-ray instep wording (G-INSTEP).** The instep is quoted from the Pierre Auger fits: `gamma` 2.51 -> 3.05 at E_23 = 13 EeV, suppression at E_34 = 46 EeV (Phys. Rev. Lett. 125 (2020) 121106; Phys. Rev. D 102 (2020) 062005, Table III), 5.5 sigma for the instep in Phys. Rev. Lett. 135 (2025) 241002. The PDG 2026 phrase "a further flattening beginning at 10 EeV" (sec. 30.2.2, p. 14) is stated separately with its ref. [167], which is the 2025 paper; the version-check note in hep-citations named the wrong paper and is corrected.
- **simcal aliases kept through 0.72.x (G-SIMCAL-DEFER; approval A39).** The old schema ids, the `core.calibration` shim, the `calib_*.py` stubs and `g4sim_calib_eval.py` stay readable in 0.72.x and are removed in 0.73.0 (`CORE_VERSION` 2.0.0 then); the migration tool that rewrites old ids in users' files is due before 0.73.0. Notices and docs say 0.73.0; behaviour is unchanged.
- **Control layer: bounded lock wait (G-FLOCK).** A control-layer writer waits at most 60 s for the task record's lock, then refuses with `rerun-required` (reason `RecordLockTimeout`) and writes nothing, instead of blocking forever when a network file system keeps a killed writer's lock. `executor_capabilities.py qualify` reports a child call that does not finish as a failed case with its reason, not a traceback. The control layer's digest changes: existing G5 qualification records go stale, so re-run `qualify` (and `declare`) before using M2.
- **hep-detector bibliography: remaining cross-file duplicate DOIs (G-DOI).** Each of the 20 DOIs listed in more than one `detector-principles-bibliography*.md` file now has one full entry in the file that owns its topic and annotated cross-references elsewhere (12 had more than one full entry); the versions read are recorded in the owner entries. The adaptive vertex fit entry lists the authors as the CMS note that was read has them (Frühwirth, Waltenberger, Vanlaer) and states that the journal's DOI metadata lists Waltenberger first.
- **momentum_scale_fit.py cosmics: coarse kappa grid refined (sci-fix MUSCALE-COSMICS-KAPPA-GRID-STEP, S1, advisory SFA-2026-058; G-KAPPA).** The cosmics endpoint fit took kappa from a parabola through five `--kappa-grid` points whatever the step; with the step at 0.05/TeV and a fitted error of 0.028/TeV kappa was biased by -0.3 standard deviations (240 synthetic toys) with status converged and no warning, and on coarser grids it returned converged values several sigma off. A step above half the fitted error is now refined around the minimum (nine points, step 0.2 of the error, at most 4 rounds; a round is accepted only if the minimum moves by at most one step and its error is within a factor 2 of the window's) and reported in a new `refinement` block with a warning. A flat chi2 window, a minimum outside the declared grid, an empty template side or no stable minimum set the new flag `coarse-kappa-grid` and kappa is not returned; when chi2 is not smooth on the error's scale the refusal asks for a larger or weighted template first. Grids already at most half the error give unchanged numbers. Introduced in 0.71.0.

## 0.71.0 (2026-11-29)

Minor release (PRs #420, #426, #427, #428); contracts 3.29.0 (from 3.28.0: the design-geometry mapping
`contracts/rules/design_geometry/ring-imaging-cherenkov.json` of the new `ring-imaging-cherenkov` kit; no schema, rule,
vocabulary term or capability changes), `CORE_VERSION` 1.16.0 unchanged, adapter versions unchanged. It ships the
detector content program: Stage B fixes from the Stage A audit (PR #420), Stage C references, 13 new hep-detector
reference units (PR #426), Stage D tools (PR #427) and the follow-up on Cherenkov ring accuracy and ECAL input checks
(PR #428). The 19 sci-fix entries of this section name 0.71.0, and advisories SFA-2026-041 to SFA-2026-057 are fixed
in 0.71.0. No committed output is regenerated.

- **hep-detector bibliography split files.** `detector-principles-bibliography-calibration.md`, `detector-principles-bibliography-particle-identification.md` and `detector-principles-bibliography-radiation.md` hold the sources of the new Stage C reference pages in the format of the annotated bibliography (25 KB already), with apparatus sources inside example blocks; the main bibliography lists them, and `event-reconstruction.md` and `detector-design-principles.md` link them.
- **charge_confusion_rate.py, template and control modes** (sci-fixes CHARGECONF-TEMPLATE-MAXIMUM S1,
  CHARGECONF-TEMPLATE-STATUS S2, CHARGECONF-TEMPLATE-IDENTIFICATION S2, CHARGECONF-CONTROL-MC-SIGN S1; advisories
  SFA-2026-044 to SFA-2026-047; issues CHK-AT-08-01 to -04). Template mode finds the Barlow-Beeston maximum through the
  profile likelihood in the rate: at about 5e5 events or more per bin the fit started from the naive fit could stop at
  the wrong-sign boundary and return a rate near 1e-6 with status ok. Template status follows one per-bin rule:
  not-converged or infeasible fails; converged-at-boundary or covariance-warning is ok with a warning naming the bin. A
  bin whose rate is not identified (its 68% profile interval reaches r = 1, or a background template is compatible in
  shape with the right-sign template, chi2 p >= 0.01) fails with a warning, and its sign_rates entries are null.
  Control mode refuses (exit 2) an `--mc` sample that does not have exactly the data sample's true sign. Template mode
  now takes about 1 s per bin (was about 0.3 s). A rate is never evaluated at exactly r = 0 or 1, where a zero
  yield drops that template's MC terms from the likelihood: with a sparse wrong-sign MC template this had given rate 0
  with a ~1e-12-wide interval and status ok.
- **hep-detector: four corrections in `geant4_benchmarks.py`** (sci-fixes G4BENCH-TRUNC98 and
  G4BENCH-HIGHLAND-KINEMATICS, S1; G4BENCH-HELIX-SIGN and G4BENCH-HEAVY-ONLY, S2; advisories SFA-2026-048 to -051;
  VALIDATION SCIFIX-F-S12-G4BENCH). The `multiple-scattering` sanity benchmark divides the RMS of the central 98 % by
  0.9346, the RMS of a unit Gaussian truncated to its central 98 % (was 0.8673, 7.8 % high), and evaluates Highland at
  the benchmark's particle and energy (it used `multiple_scattering.py`'s 100 GV default; the output records
  `highland_kinematics`). The g4sim `field-propagation` helix bends to the other side in a negative field instead of
  running backwards (a correct propagation in B < 0 failed). `stopping-power`, `thin-layer-mpv`, `thin-layer-width`
  and the `reference` command refuse e- and e+ (exit 2): their references (RPP eqs. 34.5 and 34.12) are stated for
  heavy charged particles. `geant4-study-protocol.md` now says the tail inside the window widens the RMS estimator by
  about 3 % (the recorded +11 % was mostly the old factor). The
  committed `geant4-thin-silicon` outputs are regenerated (the script hash).
- **g4kit.py: a geometric default given in the design geometry file is used** (sci-fix, S1, CHK-AT-12-01, advisory
  SFA-2026-052). `g4kit.py derive` accepted a design-geometry/1 field named after a kit's geometric default (a gap or
  margin of the calorimeter, endcap_disks, shell_veto, tof or trd kit) but built the detector-spec with the kit's own
  default, without a message, while the derivation record hashed the design file as if its value had been used: a tof
  design with eight 100 mm bars and `bar_gap_mm` 0 got a 100.5 mm pitch and an 804 mm plane instead of 100.0 mm and
  800 mm. The specification now takes the design's value. Only hand-written design geometry files are affected: the
  shipped mappings map kit inputs only. Derive affected specifications again; their geometry_id changes.
- sci-fix (S2, DC-TOF-TIME-RESOLUTION-TAIL-SENSITIVE, advisory SFA-2026-053): the tof kit's design geometry mapping (`contracts/rules/design_geometry/tof.json`) now marks `time-resolution` tail-sensitive, so an F4 time resolution of the tof kit is labelled `optimistic` unless the study simulated all four tail sources, as `geant4-study-protocol.md` and the FID-03 rule state; it was always `estimate`.
- robust-fix (S4, DC-CHERENKOV-NONFINITE-YIELD): `cherenkov_angle.py` refuses an expected photon number that is not finite (exit 2, `error_kind` invalid-input) and reports a per-track angular resolution that underflows to zero as a failure with JSON `ok` false (exit 1), instead of a `ZeroDivisionError` traceback with an empty stdout.
- **hep-detector: `multisample_pid.py charge` reports what it leaves out** (sci-fixes MULTISAMPLE-TOYS-TABLE-EDGE, S1, advisory SFA-2026-042; MULTISAMPLE-LIKELIHOOD-ZRANGE-EDGE, S1, advisory SFA-2026-043; MULTISAMPLE-NONPOSITIVE-RESPONSE, S4). `--toys` counts the toy events with a sample outside the response table (`toy_prediction.toys_requested`, `toys_used`, and a warning): before, they were dropped silently and the predicted width came out too narrow when the table ends inside the per-layer tail. `--method likelihood` no longer returns the first or last point of `--z-range` when the maximum lies outside it: such events and toys are left out, counted (`at_z_range_edge`) and named in a warning; before, they were reported at the edge. A response that is not positive anywhere in `--z-range` is rejected (exit 2) instead of a traceback (exit 1). Evidence in VALIDATION `SCIFIX-F-S12-PID`.
- `tracker_resolution.py momentum` keeps each `--point-resolution-um` value with its own layer position when it sorts
  the positions; unsorted positions with unequal resolutions gave the curvature error of a different layout (a factor
  2.2 too small on a four-layer example) (sci-fix CHK-AT-02-01, S1).
- **hep-detector: guidance corrections in calorimetry, nuclear interactions and particle identification** (S3,
  documentation fixes F-S3-1-*, issues CHK-AT-01-04/05, CHK-AT-03-01, CHK-AT-04-01/04/05/06, CHK-AT-06-05,
  CHK-AU-01-01 to -06, CHK-AU-02-01/03/04, CHK-AU-05-01/02/04/06/07/09/10/12; VALIDATION DC-F-S3-1).
  `cherenkov_angle.py` warns when its first-order mass resolution `gamma^2 dbeta/beta` exceeds 0.1;
  `calorimeter_resolution.py --evaluate` refuses all three terms zero (exit 2) and warns on a zero noise or constant
  term (three-term outputs unchanged); `multiple_scattering.py --help` says the PDG 0.016 GeV/c coefficient is 2/sqrt(3)
  times the Highland term it uses, PDG's value being for many uniformly spaced measurements. Calorimetry: the stochastic term dominates between the two crossovers, the letter
  conventions of the three terms, quadrature-only fits, granularity and software compensation, the X0 fit attributed
  to Dahl (RPP 2010) and Rossi's critical energy, `<h/e>` below unity for many but not all hadronic calorimeters, and
  thermal calorimeters outside the `1/sqrt(E)` scaling. Nuclear interactions: A is the molar mass, survival covers
  nuclear losses only, and material outside the instrument counts. PID: start-time source as a parameter, time walk
  from the measured amplitude, the TOF up/down decision for space-borne spectrometers, truncation 30-50%, the TRD
  estimators, the RICH per-photon term and the `n beta` factor in `dbeta/beta`, muon identification without an
  absorber, the charge response curve as the most probable signal, and which events and toys `multisample_pid.py`
  leaves out and counts (out_of_range only for the truncated and weighted means). No number changes.
- **hep-detector: collider recipes stated as general guidance are now parameters or marked collider** (documentation
  fixes F-S3-2-CHK-AU-03-01 to F-S3-2-CHK-AU-09-02, S3; 18 issues). `tracking-and-vertexing.md`: vertex seeds come
  from the expected interaction region (a beam line only where there is one). `muon-systems.md`: a radial expansion
  is a charge-symmetric scale error, unlike curl, sagitta and twist; charge misID per muon is fitted from the
  same-sign pair probability `c_i (1 - c_j) + (1 - c_i) c_j` (about twice the per-muon rate), not read as the
  same-sign fraction; a background-subtracted tag-and-probe needs the pass/fail fit, not a binomial interval; the
  `eta`, `phi`, `pT` binning, the `J/psi` and `Z` samples and the cosmic-ray and halo suppression are marked collider,
  with the other roles of cosmic muons named. `cherenkov-imaging-variants-and-photosensors.md`: threshold-counter
  rejection is limited by light from below-threshold particles and by excess noise; photon time is an imaging
  dimension of every DIRC; data samples per environment. `timing-detectors.md`: the transit-time spread enters a
  many-photon hit about as `TTS/sqrt(N_pe)`; the start-time source, the time window and the reference clock are
  parameters. `calibration-and-alignment.md`: pileup, pT balance, the `J/psi`-and-`Z` momentum scale and `pi0`/`eta`
  intercalibration are marked collider, source and activation lines are added, and instruments without a test beam
  are named. `performance-metrics-and-residual-diagnostics.md`: in-data resolution methods per environment, and the
  shared variables of the efficiency chain rule are parameters. Pages that use environment codes now define them.
- **hep-detector: sixteen guidance corrections in six references** (sci-fix S3 documentation fixes F-S3-3-AU10-01 to
  F-S3-3-AU16-03; issues CHK-AU-10-01 to -04, CHK-AU-12-01 to -03, CHK-AU-13-01, -02, -04, -05, CHK-AU-14-02, -03,
  CHK-AU-15-01, CHK-AU-16-01, -03). `gaseous-and-specialized-tracking-technologies.md`: silicon carbide charge
  collection degrades faster with fluence than in silicon and diamond; RPC rate capability scales as
  `1/(rho d <Q>)`; silicon data samples, pileup and the TPC start time `t_0` are stated as environment parameters.
  `front-end-waveform-processing.md`: the multi-pulse fit takes the pulse times as its parameter (bunch crossings at
  a collider, a free-time scan otherwise), and the baseline bias and the bipolar transient follow the pulse rate and
  a rate step, with luminosity and the bunch train as the collider case. `event-reconstruction.md`: the chain, the
  period weighting of channel masks (luminosity or live time and exposure), timing association (start-time source,
  direction hypothesis; albedo separated by the sign of the time difference) and pileup are stated generally, with
  the collider case named. `signal-formation-and-readout.md`: in liquid argon `N = E/W_el` counts pairs before
  recombination, and `W_el` differs from the `W` per detectable quantum; `kappa` grows as `z^2`, so nuclei can leave
  the Landau regime in thin layers. `simulation-calibration/ecal.md`: crystal transparency monitoring is an
  injection into `collection`, not on the 3/4a edge. `simulation-calibration/hcal.md`: the non-compensation power
  law is in the hadronic fraction, and the hadron beam points are of the species the instance measures.
- **hep-detector simcal specializations, tracker, μ detector, RICH, DIRC, TOF and TRD** (documentation fixes
  F-S3-4-*, S3; issues CHK-AU-17-01 to -04, CHK-AU-18-01, -06, -07, CHK-AU-19-03, -04, CHK-AU-20-01, -02,
  CHK-AU-21-04, -06, -07, -09, CHK-AU-22-01, -02). Guidance that held for one detector environment or configuration is
  now general. Tracker: cosmic-ray tracks are a known input only with a measured or declared momentum (field-off
  tracks are a population feature); a field polarity flip needs a reversible magnet; gas trackers list the drift-time
  origin t₀ and the r–t relation, with the t₀ source as a parameter of the instance; a silicon preamplifier without
  intrinsic gain is deterministic. μ detector: the absorber node includes energy loss and its fluctuations; the
  tag-and-probe sample and the neutron and photon background belong to the experiment instance and the site, with
  collider examples. RICH: the angle residual versus ring azimuth sees mirror misalignment; photon count and
  per-photon resolution are degenerate only in the per-ring width. DIRC: any PMT type; the control variable is the
  incidence angle on the bar. TOF: the three-counter method uses three comparison nodes; v_eff is the slope of the
  end-time difference versus position; attenuation combines absorption, scattering and surface losses; neutral
  particles take their flight path from the counter and the source geometry. TRD: hadron samples fix the gas gain
  only below the TR onset; the identification functional is the hadron efficiency at fixed electron efficiency.
- **hep-detector: core equations, comparison tables and failure signatures no longer state collider or
  singly-charged cases as general** (documentation fixes F-S3-5-CHK-AU-23-01 to -05, -24-05 to -07, -25-01 and
  -25-03 to -07, S3). `core-detector-equations.md`: E2 relates the momentum component perpendicular to `B`
  (`p cos(lambda) = 0.299792458 |q| B rho`, exact only with that coefficient), which is `pT` only for a field along
  the beam axis, and spectrometers for nuclei report rigidity `pc/(Ze)`; E4 locates the "11% or better" Highland
  accuracy in RPP 2010 eq. (27.14), stated for `z = 1`, `beta = 1`; E5 says that straggling in very thick absorbers
  is less skewed but never Gaussian, and that with `z^2` alone it is for singly charged or light projectiles (ions
  need higher-order and finite-size terms, up to a factor of two or more); E11 says that for an isotropic flux the
  acceptance is a geometric factor or aperture in m^2 sr. `detector-comparison-tables.md` defines the environment
  codes and tags collider entries: the start time `t_0` is a parameter (bunch crossing at COL), LGAD and MCP get
  separate rows, ECAL, HCAL and muon validation samples and conventions are given per environment, and TPC
  efficiency is binned in direction (`eta` at COL). `detector-principles-summary.md` failure signatures: mass peak
  vs charge and direction, energy scale vs angle, hadron response vs species (no size growth of the entry
  reference).
- **hep-detector and adapters: scope statements made explicit** (F-SCOPE; issues CHK-AC-04-01, -03 to -08, -10,
  CHK-AT-05-01, CHK-AT-10-05, CHK-AT-12-03, CHK-AT-13-01, -02, CHK-AU-01-07 to -10, CHK-AU-02-09, CHK-AU-12-04).
  `g4kit.py list` now prints each kit's `role` and `purpose`. The kit purposes state their limits: `cherenkov` is a
  threshold counter with one photodetector volume (no pixelated plane, no ring image), `calorimeter` is a plate-stack
  sampling calorimeter (fibre-readout, accordion and homogeneous calorimeters need their own detector-spec), and `tof`
  has active bars only (no light guide, photodetector or optical surface, so end read-out and light propagation are
  not modelled). These purpose changes bump the kit versions, with the matching `kit.version` in each
  `contracts/rules/design_geometry/` mapping: `cherenkov` 1.0.0 -> 1.0.1, `calorimeter` 1.2.0 -> 1.2.1, `tof`
  1.1.0 -> 1.1.1 (purpose text only; the derived geometry is unchanged, the kit SHA-256 in geometry-derivation/1
  records changes). The storage recommendations of the RICH, DIRC, TRD, muon-detector and TOF simcal pages name the
  user's reconstruction, not simreco, as the source of ring, likelihood, t0, segment, T0 and slewing columns.
  The g4sim binding-limits list of `simulation-calibration/index.md` adds simreco's single-Gaussian TOF time (no
  amplitude, T0 or slewing). The hep-detector `README.md` states the SKILL.md budget as 12,288 bytes
  (`tools/measure_entrypoints.py`), not 8 KiB.
  `particle-identification.md` says that `pid_separation_power.py` gives the velocity term only, with no momentum,
  path-length or start-time error. The README row and `photon-likelihood-reconstruction.md` state what the
  photon-likelihood binding reconstructs (one or two point sources in its 5 m, 1,000-sensor sphere; no rings, tracks
  or species hypotheses). The calo-cluster `adapter.json` purpose records that the zdcsim thresholds are carried-over,
  unresolved constants. `calorimetry-ecal-hcal.md`, `nuclear-interactions-in-detector-material.md` and
  `front-end-waveform-processing.md` label collider, space and cosmic-ray content and link the environment
  references.
- **charge_confusion_rate.py control mode keeps `interval_68` and `rate_error` at 68.27%** (sci-fix
  CHARGECONF-CONTROL-INTERVAL-CL S1; advisory SFA-2026-054; issue CHK-AT-08-05). With `--cl` other than 68.27%, a
  control bin's `interval_68` held the Clopper-Pearson interval at `--cl` and `sign_rates` `rate_error` its
  half-width, with status ok (at `--cl 0.95` about 1.8 times the one-sigma error, e.g. 0.0190 instead of 0.0105 for 7
  wrong-sign of 300). Now `interval_68` is always the 68.27% interval and `rate_error` half its width; the interval
  at `--cl` is `interval`, with `interval_cl`. Outputs at the default `--cl` are unchanged apart from the new key.
- **charge-confusion.md says what the template mode needs and returns** (docs, CHK-AT-08-07, CHK-AT-08-08,
  CHK-AU-11-01, CHK-AU-11-03, CHK-AU-11-04). The page and the docstring say that the template histogram holds the
  tracks of one true sign in both reconstructed signs (fitted on the opposite-sign sample alone, the tool returns the
  confused fraction of that sample, not `c`), state the template status rule, that the coverage test runs at 50,000
  events per bin (at least 50 expected wrong-sign events), and that `species_response.py from-rates` builds blocks
  diagonal in rigidity with no rate uncertainty. The capability matrix no longer says that no script computes a
  confusion rate.
- **Stale T07 and timing-pid statements** (docs, CHK-AT-11-01, CHK-AT-11-02, CHK-AT-12-04, CHK-AT-10-03, and the
  docstring part of CHK-AT-11-03). `adapters/acts-tracking/adapter.json` (status_rule), its capability-matrix row and
  the docstring of `examples/reconstruction-tracking/run.py` say T07's evaluation ended failed at attempt 1, final
  (decisions.md, "T07: final", 2026-11-14), instead of waiting for K09; `adapters/timing-pid/adapter.json` names the
  method card format the tool reads, timing-method-card/2; the calo-cluster tool contract's check-product exit 2
  names what check-product refuses (the product), not reconstruct's input refusals. No number and no status changes.
- **hep-detector simcal specialization pages agree with g4sim and with each other** (docs, F-XREF-4; issues
  CHK-AU-16-02, -08 to -11, CHK-AU-18-02 to -05, CHK-AU-19-01, -02, CHK-AU-20-03, -04, CHK-AU-21-01 to -03, -05,
  -10, -11, CHK-AU-22-03, -04). `simulation-calibration/hcal.md` puts Birks at the output of node 1 (applied per step),
  reaches deposition-level fluctuations through resimulation or a surrogate model, says that a binding to a stage
  parameter the stage does not read is accepted by the checker and has no effect, and defines e/π as the inverse of
  π/e. `muon-detector.md` says the ionisation stage draws a total carrier count (no primary-cluster positions or
  sizes), the drift table holds drift velocity only (no diffusion), t₀ is bound at `segment` (the g4sim electronics
  stage has no time offset), the multiple-scattering parameter is geometry and material (x/X₀), and cosmic-ray muons
  are a known input only with a measured momentum or a declared distribution. `rich.md`: the surface PDE selects
  photons rather than changing their path; node 1 yields the photoelectron count and 4b is the gain given it plus dark
  counts. `dirc.md`: a laser into the photodetector plane sits on the `tir` → `pde` edge; both injection statements
  give the §11.4 exception (surface efficiency 1, `photons.csv` thinned by the workflow). `tof.md`: TTS has no g4sim
  field, T0 and slewing are bound as reconstruction corrections on `reco`, the 2/3 and 3/4a injection limits of g4sim,
  an electronics noise and threshold row, v_eff and path dispersion change through the optical row, and the
  degeneracies name what breaks them. `trd.md`: `ionisation_quanta` draws a Poisson count up to a mean of 10 and a
  rounded Gaussian above. `trd.binding.example.json` no longer declares a Poisson distribution on the `gas_gain`
  node (candidate methods unchanged). The `index.md` binding limits add the HCAL hadronic-model limit and say that the
  scintillation emission time has fields but no Table 2 row.
- **hep-detector summary, equations and comparison table consistency** (docs, F-XREF-4; issues CHK-AU-23-06,
  CHK-AU-24-01 to -04, -08, CHK-AU-25-02). `detector-principles-summary.md` links the forward model, the sources of
  spread (detector-measurement-framework.md, E1) and the residual covariance (E12) instead of diverged copies, drops
  the label sentence and "errors are Gaussian" from the pull conditions (Gaussian errors are needed only for the
  N(0,1) shape), and writes `1 - P` as (fakes + mis-ID + extra duplicate objects)/selected; the entry reference
  shrinks from 15,085 B to 14,464 B. `core-detector-equations.md` locates the swapped-letter resolution form in RPP
  2025 sec. 35.10.2, p. 97 (not p. 86). The Table 1 MWPC/straw row of `detector-comparison-tables.md` gives
  left-right (straw) and wire-crossing ghosts (MWPC), and the resolution terms and `t0` per technology.
- **hep-detector simcal binding examples agree with the corrected pages** (docs, F-XREF-4; CHK-AU-22-04 and the
  pages of CHK-AU-16-08, CHK-AU-17-04, CHK-AU-18-01, CHK-AU-20-01, -02, CHK-AU-21-01, -11). The `sensor` (4b) node of
  the ecal, hcal, rich, dirc and tof examples no longer declares a Poisson distribution (the sensor stage draws a
  Gaussian gain with excess noise plus Poisson dark counts; candidate methods unchanged). The tracker `preamp` node is
  deterministic with mechanism `yield` (silicon without intrinsic amplification). The muon absorber node names energy
  loss and its fluctuations. The dirc example uses the incidence angle on the bar and a PMT, MaPMT or MCP-PMT. The tof
  note says TTS has no g4sim field and v_eff and path dispersion change through the optical row. The hcal example puts
  Birks per step at node 1.
- **hep-detector relation labels** (docs, F-XREF-4). `detector-glossary.md` and `detector-measurement-framework.md`
  use the four labels of `core-detector-equations.md` (exact, approximate, asymptotic, empirical) and no longer add
  *detector-specific*, which no relation carries.
- **survival_feeddown.py refuses a feed-down into the same species** (sci-fix SURVIVAL-FEEDDOWN-SAME-SPECIES S2;
  advisory SFA-2026-055; issue CHK-AU-02-06). A fragmentation fraction from a species into itself (`{"C": {"C": f}}`)
  was accepted with status ok and reported as `N (1 - P) f` feed-down events from that species into itself, with a
  `subtract_background` recipe step for it. It now exits 2 (status rejected); the tool has no charges, so it checks
  only that the two species differ. Survival probabilities and feed-down between different species are unchanged
  (the bc-fragmentation example is byte-identical).
- **hep-detector cross-file consistency** (F-XREF-3, docs; issues CHK-AU-02-02, -05, -07, CHK-AU-04-04,
  CHK-AU-06-07, CHK-AU-07-06, -07, -08, CHK-AU-08-04, -05, -06, CHK-AU-09-03, -04, CHK-AU-10-06, CHK-AU-13-03,
  CHK-AU-14-01, -06). `nuclear-interactions-in-detector-material.md` says the grammage is along the track
  (`t / cos theta` for a planar layer, P averaged over directions) and that `survival_feeddown.py` reads every cross
  section under `inelastic`, whatever its kind; hep-measurement's `correction-chain.md` says survival is without an
  inelastic or, for a charge-tagged selection, a charge-changing interaction. `muon-systems.md` writes the sagitta
  with `p_perp` and the projected path length. `timing-detectors.md` and the photosensor page name the
  photostatistics times `tau_decay` and `tau_rise` (not the glossary's dead time `tau_d`); `timing-detectors.md`
  says the `1/p^2` TOF separation holds only for `p >> m` and that a walk curve from minimum-ionizing particles does
  not transfer to nuclei. `calibration-and-alignment.md` links the timing calibration, corrects the weak-mode
  example's locators and its twist sentence, and cites PDG RPP 2025. `performance-metrics-and-residual-diagnostics.md`
  gives `Omega_gen = pi sin^2(theta_max)` for a cosine law limited to `theta_max` and separates a centred tail count
  from a mixture weight. The straw-tube line names both TRD concepts; the clustering optimum in
  `event-reconstruction.md` depends on the noise level and, where interactions overlap, the pileup level;
  `signal-formation-and-readout.md` writes the Fano factor `F_Fano` and cites PDG RPP 2025 sections and pages. No
  number changes.
- **hep-detector: tool texts, contracts and pages agree with each other** (F-XREF-1; documentation fixes
  F-XREF-1-*; issues CHK-AC-06-06, CHK-AT-01-02, -03, CHK-AT-02-03, CHK-AT-03-03,
  CHK-AT-04-02, -03, CHK-AT-05-02, -03, CHK-AT-06-04, -06, -07, -08, -11, CHK-AT-07-02 to -05, CHK-AU-03-02, -03,
  CHK-AU-05-05, -11, -13,
  CHK-AU-12-05, -06, CHK-AU-15-02, -03). The `cherenkov_angle` and `multiple_scattering` tool contracts say that
  `--status` is echoed as `status` (not `status_label`); the `--help` of `cherenkov_angle.py` and
  `pid_separation_power.py` no longer names an input file for exit 1, and `pid_separation_power.py` says that the
  ceiling ends the separated range that starts at the lowest evaluable momentum (null when separation starts below
  threshold). `calorimeter_resolution.py` says that a failed separation still echoes the input status label (read
  `ok` and the exit code); `calorimetry-ecal-hcal.md` says that its covariance is that of `(a^2, b^2, c^2)`.
  `multisample_pid.py`: the truncated mean drops `floor(f N)` samples and now reports `samples_dropped_high` and
  `samples_dropped_low`, with a warning when a nonzero fraction drops none; the
  docstring and `particle-identification.md` state the out-of-range rule per method, the empty-bin floor, that a value
  outside the PDF edges adds no LLR term, and that only `charge --method weighted-mean` takes a layer correlation.
  `frontend_response.py`: `timing` says that `jitter_ps` is the leading-edge jitter, not a CFD's; the `sipm`
  nonlinearity message names its test (N_pe above 20 % of the cells, about 18 % fired) and its assumptions say that
  `fired_cells` excludes crosstalk and dark counts. `front-end-waveform-processing.md` names `deadtime` and `sipm`,
  quotes the unconstrained phase bias at +2 ns as −2.9 % (was −3.0 %) and states the phase-error sign convention
  (−5.8 % is at +5 ns; +0.5 % at −5 ns). `tracking-and-vertexing.md` points to PDG eq. (35.69) and
  `tracker_resolution.py momentum` for arbitrary layer spacing, links wire-readout TPC imaging and photon-pattern
  fits, and quotes `alpha_I` at 20 °C after 80 min at 60 °C. `particle-identification.md`: TRD rejection is that of
  the heavier species at a fixed electron efficiency, the TOF resolution is the system time resolution (linked to timing
  detectors), and the environment references are linked. the eight `simulation-calibration/` pages are titled as
  simcal pages with a link to hep-statistics; `ecal.md` binds Birks at the output of node 1 on g4sim, and names the P0
  full-simulation points of §5.4 (extreme k_B and LY, r outside 0.15 to 1). `core/status.py` says where the scripts that
  echo the label under `status` are recorded. No other number and no status changes.
- **multisample_pid.py likelihood refuses a `--layers` list that names no column** (sci-fix
  MULTISAMPLE-LLR-NO-LAYERS S2; advisory SFA-2026-056; issue CHK-AT-06-09). `--layers ,` (empty, or only commas)
  gave status ok with every LLR 0 and a one-point curve at efficiency 1 and misid 1. Now exit 2, status rejected,
  "--layers names no column", as `charge` does.
- **multisample_pid.py likelihood refuses a label other than 0 or 1** (sci-fix MULTISAMPLE-LLR-LABEL-01 S2; advisory
  SFA-2026-057; issue CHK-AT-06-10). The label was truncated with `int()` before the check, so 0.7 was counted as
  background (and 1.5 as signal) with status ok. Now exit 2, status rejected, naming the value; labels 0 and 1 (also
  written 0.0 and 1.0) give the same output as before.
- **hep-detector: routing links** (issues CHK-AC-05-02 to -10). The calorimetry, tracking and timing references and
  the skill README name the optional reconstruction development bindings `adapters/calo-cluster`,
  `adapters/acts-tracking`, `adapters/timing-pid` and `adapters/photon-likelihood` (each demonstrated-on-synthetic-data,
  no quality claim, required by no script). The photon-likelihood reference sends DIRC and TOP to the Cherenkov PID
  variants section instead of the RICH section, which does not cover them; the particle-identification opening links the
  Cherenkov variants, timing and muon pages; the muon-systems page links the atmospheric-muon rejection of neutrino
  telescopes; the simcal specialization index links hep-statistics' simcal scripts. Ten routing cases (five English,
  five natural zh-Hant) cover DIRC, LGAD and MRPC timing with time walk, software compensation and punch-through,
  Millepede alignment with the muon momentum scale, and the muon veto efficiency.
- **hep-detector number-scan repairs** (SCAN-a1-01, SCAN-a2-01, SCAN-a3-01; text only): `geant4-study-protocol.md`
  moves the configuration-specific multiple-scattering core-estimator numbers into an example block that names the
  package's synthetic benchmark and its `VALIDATION.md` GEANT4-F4 row; `front-end-waveform-processing.md` no longer
  states the LHC 40 MHz clock as a property of all colliders; `simulation-calibration/hcal.md` replaces an ambiguous
  "ibid." with an explicit locator in Groom, arXiv:physics/0605164v4, sec. 3, p. 10.
- **hep-detector: two sections move to their own references** (issues CHK-AC-06-01, CHK-AC-06-02). The method
  contract of `event-reconstruction.md` ("Planning a reconstruction: the method contract", 10.8 kB) moves unchanged
  to `reconstruction-method-contract.md`, and "Propagating a calibration residual" of `calibration-and-alignment.md`
  moves unchanged to `calibration-residual-propagation.md`. Both headings stay with a summary and a link, so their
  anchors still resolve; the new pages are linked from the registered hub `event-reconstruction.md`. The two pages
  drop to about 17.5 kB and 22.8 kB, under the 24 KB soft limit.
- **hep-detector: feature blocks, environment codes and owner links** (issues CHK-AC-06-03 to -05, CHK-AU-05-08,
  CHK-AU-07-04, CHK-AU-07-05, CHK-AU-25-08, CHK-AU-25-09). The gaseous-tracking opening says which families have a
  features block and that items a block omits are not stated; the TPC, wire/RPC and MPGD method and gap entries sit
  under their own "Methods and recorded gaps" headings, and the gap preamble moves to the opening. The photosensor
  features block records natural objects and conventions as not stated. The TOF mass-resolution formula in
  `particle-identification.md` drops a PDG pointer that the cached review does not hold. `timing-detectors.md` codes
  its data sample (COL; an ion test beam, FXT; no in-flight sample, a gap), vertex-time pileup rejection (COL) and
  the beam, bunch and luminosity monitors (COL, FXT). `detector-comparison-tables.md` links the environment references
  that own its noble-liquid, water/scintillator, bolometer, rare-event and air-shower/IACT/neutrino-telescope rows,
  fills two "—" cells of Table 7 with links, and says that the forward-proton, beam-monitor and luminosity rows of
  Table 9 are stated for a collider only.
- **hep-detector: in-situ calibration methods** (Stage C unit A1). New `in-situ-calibration-methods.md` states how
  detector constants are solved from data: unknowns, reference sample and residual; per-channel iteration, global
  least squares with Millepede-type reduction and iterative minimisation; unconstrained modes and their external
  constraints; convergence, bias and per-channel precision; and the methods for electromagnetic and hadronic
  calorimeters, time-of-flight bars, gas gain and RICH optics, with their reference samples (a second RICH sample
  is a stated gap) and an environment coverage table. New `in-situ-alignment-and-momentum-scale.md` covers track
  and chamber alignment (Millepede-II with General Broken Lines, gradient descent with step halving, optical,
  acoustic and photogrammetric positioning) and the momentum scale from resonances, cosmic muons or range versus
  curvature. Both link `calibration-and-alignment.md` instead of repeating it; simulator parameter fitting is simcal
  (hep-statistics). Named apparatus and numbers stay in example blocks.
- **hep-detector: multisample PID and reference PDFs** (documentation only). A new reference,
  `multisample-pid-and-reference-pdfs.md`, linked from `event-reconstruction.md`, takes over "Combining many samples"
  from `particle-identification.md` (which keeps a summary and a link under the same heading) and adds how per-layer
  reference PDFs are measured on control samples selected without the variable (decay, conversion and tag-and-probe
  samples at colliders, charge- and velocity-selected flight data in space, tagged test beams and their transfer to
  the instrument), their binning and smoothing, layer correlations and the n-layer independence test, a variable
  number of layers, control-sample contamination, and the input format and limits of `multisample_pid.py`. Every
  method is cited at the sections read, with named instruments and their numbers in example blocks.
- **hep-detector: calorimeter cluster reconstruction reference.** New `calorimeter-cluster-reconstruction.md`, linked from `event-reconstruction.md`: seeded clustering on cell noise significance, graph clustering for non-projective calorimeters, splitting at local maxima with shared-cell weights, superclustering in a field, logarithmic-weight and S-curve position, depth and direction, shower shapes for electron, photon, neutral-pion and hadron separation, converted photons, cluster energy corrections, preshower, dual readout and imaging calorimeters, each with source locators, a decision table, tool hooks with a closure test and a negative control, and a technique-by-environment coverage table; named apparatus and their numbers sit in example blocks. The "Shower position, direction and shape" section of `calorimetry-ecal-hcal.md` becomes a summary with a link, and drops its inline citation of an unread source. Its sources are in the new split file `detector-principles-bibliography-calorimetry.md`.
- **New hep-detector reference, resolution shape models** (`skills/hep-detector/references/resolution-shape-models.md`,
  linked from event-reconstruction). Single- and double-sided Crystal Ball with their closed forms and sign
  convention, the moments that do not exist for small `n` and the large-`n` limit behind the `alpha`-`n`
  correlation (fix `n` or use an exponential tail), Gaussian plus pedestal with the floor fixed, or constrained
  no more loosely than the scaled control's uncertainty, from a signal-free control scaled to the fit sample (or, for a floor flat by
  construction, from a sideband chosen before the fit beyond the signal tail, flagged separately), core-plus-tail
  time PDFs, hadronic and partially contained response (the tail side follows the mechanism, and a response matrix,
  validated in data, replaces the shape when the fit fails in an energy bin), and the three effective-sigma conventions; with a
  decision table, a rule for transferring a simulated shape to data, tool hooks with inputs, a default
  goodness-of-fit statistic on bins fixed before the fit, also tested beyond each join at a combined size, thresholds with stated defaults and limits, status rules
  that name every status blocking each gate and fixed-seed controls with stated sample sizes and rates, and an
  environment coverage table. The "Resolution models and widths" section of
  performance-metrics-and-residual-diagnostics.md now summarizes these and links to the new page.
- **hep-detector: hadronic calorimeter reconstruction references.** New `hadronic-calorimeter-reconstruction.md` and its companion `hadronic-calorimeter-timing-and-model-validation.md`, both linked from `event-reconstruction.md`. The first covers dual-readout and software-compensation relations with their validity (weights on the hadronic-section hits, the weight set chosen by the uncorrected energy), the hadronic calibration chain (EM scale, MIP and muon equalization, test-beam response and its transfer, isolated-track `E/p`, response-matrix unfolding for shallow calorimeters), leakage, dead material and punch-through, and high-granularity hadronic calorimeters, with a tool hook for a software-compensation weight fit. The companion covers shower timing and the observables that validate hadronic physics lists, with a tool hook for a hadronic `geant4_benchmarks.py` benchmark that follows the script's grades, negative-control rules and validation conditions. Each page has a method decision table, an environment coverage table (collider, test beam, space, underground; gaps marked) and a citation list with DOIs and arXiv ids; named apparatus and their numbers sit in example blocks, and every number is located in a cited source.
- **hep-detector: gaseous tracker distortions reference.** `gaseous-tracker-distortions.md` covers space charge in gas TPCs (ion backflow and rate scaling, density fluctuations, data-driven residual maps from external trackers, laser grids with spline maps) and, separately, in liquid-argon TPCs (primary-ion space charge from the cosmic flux and the validity bound of its first-order scaling, liquid flow, cosmic-muon face and bulk calibration, laser coverage and interpolated regions, the field map for recombination), static field and E x B distortions, the reference sources for drift velocity, t0 and maps (UV lasers, photoelectron patterns, electrode-crossing tracks, the drift-time edge), and drift-chamber time-to-distance calibration, with a decision table, tool hooks with negative controls and an environment coverage table (COL, FXT, UGD; SPC, GND and NUC recorded as gaps). The drift-chamber diagnostics paragraph of `gaseous-and-specialized-tracking-technologies.md` moved into it, leaving a summary and a link.
- **hep-detector: silicon hit reconstruction reference.** New `silicon-hit-reconstruction.md`, linked from `event-reconstruction.md`: strip and pixel clustering with noise-unit thresholds and splitting, one- and two-view strip hits, centre of gravity and the eta correction, head-tail and end-pixel estimators chosen by the width expected from the track angle, charge templates, the Lorentz shift and its measurement from the cluster-size minimum with a field-off control, cluster size and resolution versus incidence angle (including floating-strip sensors), hit uncertainties with a pull check in data, and the nuclear charge from the cluster charge (path length, impact position, saturation, multi-layer truncated mean), each with source locators, a decision table, tool hooks with a per-bin closure test and an environment coverage table (collider, test beam, space). `tracking-and-vertexing.md`, `gaseous-and-specialized-tracking-technologies.md`, `signal-formation-and-readout.md` and `space-based-direct-detection.md` keep summaries and link to it.
- **hep-detector: timing detectors extended, and a new event time and timing association reference.** `timing-detectors.md` adds a relations table (silicon time-resolution terms, Ramo current and the gain-over-thickness scaling of the gain-induced slew rate, an MRPC time budget, light and time resolution versus nuclear charge, neutron time of flight from a pulsed source with its energy-resolution propagation), the timing simulation chain from deposit to the data's own calibration, LGAD and MRPC design and calibration detail, photostatistics versus charge, neutral-particle time of flight, a methods table, a tool hook for a time-resolution budget with per-channel, per-group and common terms, an environment coverage table and worked examples; its association paragraph and its clock-distribution sentence become summaries plus links. New `event-time-and-timing-association.md`, linked from `event-reconstruction.md`, covers event-time estimators and their self-use bias with and without a bunch clock, bunch or beam-bucket assignment for bunched or pulsed beams, track-to-hit and hit-to-event association, up- versus down-going discrimination and the synchronisation of separated stations or modules, with a tool hook for an association and mismatch-rate check.
- **hep-detector muon systems, extended, and non-collider muon detection, new.** `muon-systems.md` now covers inside-out and outside-in matching with a `q/p` compatibility cut and trigger matching per level, chamber alignment and momentum scale, energy loss in iron and other absorbers (mean versus most probable loss, range, calorimeter-measured loss) and the muon part of charge-sign quality (significance and fit-agreement cuts, field reversal, split cosmic halves, resonance same-sign pairs), with relations, a methods table, tool hooks for a field-reversal charge-ratio tool (a cancellation check on statistical errors for bias errors on equal-live-time subsets or else the full sample, a recommended live-time uncertainty input whose absence or unsourced zero is recorded as a status, a live-time-limited status that marks the drift test inconclusive and keeps the half-difference as the bias systematic, a separate one-sided charge-confusion systematic with its own status when the simulated bias or its source is missing, and five negative controls with stated inputs, both drift directions and expected status sets) and an environment coverage table whose legend defines every kind of cell. The new `non-collider-muon-detection.md` covers muon vetoes and their efficiency measurement (direct, mutual and defining-layer references, and a k-of-n extrapolation whose bias from correlated layer inefficiencies can have either sign, with an independence check in its tool hooks that is two-sided, switches to a named one-sided test when a layer or the direct count has no failures (each with its own status, and no `ok` after it), corrects the difference for a reference impurity that counts as measured only when it comes from a stated control-sample count whose uncertainty it respects and agrees with the observed all-fail fraction, bounds an unmeasured impurity by that fraction alone, withholds `ok` when the impurity alone would be significant, and is calibrated by a binomial acceptance test with an analytic or 1,000-replica bootstrap standard error), cosmogenic tagging, muon counting in air-shower arrays and multi-muon events, muons and albedo in orbit, and cosmic muons as calibration samples, linking the environment references. Both are linked from `event-reconstruction.md`; their sources are in the new split file `detector-principles-bibliography-muon-systems.md`.
- **hep-detector: new reference `radiation-and-aging-effects.md`.** Radiation damage and ageing per sensor (silicon
  bulk and surface damage, LGAD gain layers, SiPMs, crystal scintillators, plastic scintillator and WLS fibres,
  MCP-PMTs, gaseous detectors), the radiation field per environment (collider, low Earth orbit, neutrino detectors),
  and how a damage history becomes time-dependent conditions and damaged-sensor simulation, sourced from PDG RPP 2025,
  eleven primary papers and the SPENVIS trapped-radiation help page, with locators; named instruments and their numbers are in example blocks. The scattered
  radiation-damage sentences in tracking-and-vertexing, timing-detectors, gaseous-and-specialized-tracking-technologies,
  cherenkov-imaging-variants-and-photosensors and calibration-and-alignment now link to it.
- **hep-detector: transition radiation detectors reference.** New `transition-radiation-detectors.md` and its bibliography split file `detector-principles-bibliography-transition-radiation.md`, both linked from `event-reconstruction.md`: TR emission at an interface (plasma energy, spectral hardening, formation length), multi-foil and irregular radiators with threshold and saturation Lorentz factors, self-absorption and xenon conversion with build-up over thin layers, the drift-time profile of the signal, clusters, tracklets and hits on track, estimators (total charge, cluster counting and high-threshold fraction, layer likelihoods, neural networks), response simulation and calibration, and reporting rejection at a stated efficiency versus momentum or gamma, each with source locators, a decision table, tool hooks with gamma-binned references, a per-bin closure test and a same-gamma negative control, and a technique-by-environment coverage table. Hadron separation (fixed target only), the Lorentz factor of nuclei (balloon and space only) and silicon TR detection (test-beam R&D) are stated as single-environment techniques. Named apparatus and their numbers sit in example blocks. The TRD section of `particle-identification.md` becomes a summary with a link, keeping its heading and anchor.
- **hep-detector: Cherenkov ring and DIRC/TOP reconstruction** (Stage C unit B2; coverage gaps CHK-AU-06-02, CHK-AU-06-05, CHK-AU-06-06, CHK-AU-14-05). New `cherenkov-ring-reconstruction.md`, linked from `event-reconstruction.md`: per-pixel and binary-pixel likelihood under mass hypotheses, the velocity-maximizing form for nuclei, the average-angle likelihood, proximity and mirror focusing with inverse ray tracing, several radiators, ring finding with and without a track, the global event likelihood as a high-multiplicity condition, the background model and charge from the yield. New `dirc-and-time-of-propagation-reconstruction.md`, also linked from the hub: transport by total internal reflection, the extended (pixel, time) likelihood with per-path peaks and transit-time spread, track-free background and the start time as a parameter. Both have environment coverage tables. `cherenkov-imaging-variants-and-photosensors.md` links them in place of its DIRC and RICH reconstruction text and now states differential counters as beam-line only, photosensor magnetic-field and immersion effects, and night-sky background for sky-viewing cameras; `signal-formation-and-readout.md` gains a paragraph on coherent radio (Askaryan) emission.
- hep-detector: new reference `track-fit-extensions-and-material-mapping.md` on the Gaussian-sum filter, the deterministic annealing filter, the broken-lines global fit, propagation in non-uniform fields including permanent-magnet spectrometers (field maps, their alignment and scale), the material model of the fit and its measurement in data or test beam, and track resolution measured in data (split tracks, two-turn tracks, split vertices, unbiased residuals, beam-test decomposition), for collider, fixed-target and space instruments; `tracking-and-vertexing.md` keeps summaries with links and gains second-environment sources for combinatorial Kalman and Hough track finding, `performance-metrics-and-residual-diagnostics.md` links the new resolution section, and `neutrino-astronomy.md` gains optical-module position and orientation calibration, linked from `calibration-and-alignment.md`.
- **hep-detector number-scan repairs.** Performance numbers given for no named apparatus now sit in example blocks with their apparatus and locators, or are stated qualitatively, in `transition-radiation-detectors.md`, `radiation-and-aging-effects.md`, `cherenkov-imaging-variants-and-photosensors.md` and `timing-detectors.md` (a derived per-counter time resolution is marked with its arithmetic); locators added in `track-fit-extensions-and-material-mapping.md` and `calorimeter-cluster-reconstruction.md`, and an arithmetic slip corrected in `non-collider-muon-detection.md` (issues SCAN-c1-01, SCAN-c2-01, SCAN-c10-01, SCAN-c14-01, SCAN-c15-01, SCAN-c7-01, SCAN-c12-01).
- **hep-detector: `multisample_pid.py build-pdfs`** (Stage D, T-PDF) builds the per-layer reference PDFs that `likelihood` reads from a labelled control sample and the user's bin edges: one entry per layer (or one layer-averaged PDF with `--pooled`, a stated simplification), entries, `n_eff`, empty and thin bins per layer and species, and signed weights (sWeights). A value outside the edges (held-out tracks included) or a negative summed bin gives status `failed` (exit 1) and writes no file. `--independence-check` compares, on held-out tracks at a stated signal efficiency, the measured `n`-layer mis-identification with the layer-shuffled prediction (arXiv:physics/0402131 sec. 4) and fails when the intervals do not overlap. Outputs are `unvalidated` (no qualifying multisample-PID benchmark); evidence `tests/skills/hep_detector/test_t_pdf_build_pdfs.py` (synthetic).
- **software_compensation.py (new, hep-detector).** Local software-compensation weights per (density bin, energy
  range) for a segmented hadronic calorimeter, HC3 of `hadronic-calorimeter-reconstruction.md`
  (`E_LC = E_ecal_track + (e/pi)[sum_i w(rho_i, E_raw) E_i + E_tail]`): `generate` writes synthetic two-component
  toy events, `fit` fits the weights by linear least squares on the training split with their covariance, reports
  linearity and sigma/E before and after on the test split and a three-term fit through
  `calorimeter_resolution.py`, and runs a negative (e/h = 1) and a positive (claimed e/h) control on every fit.
  Statuses synthetic, unvalidated, validated-in-scope, failed (control failure, empty or sparse bin, unconstrained
  weight, energies outside the trained ranges) and outside-validated-range (only with
  `--allow-outside-validated-range`); a train/test overlap is invalid input (exit 2). Example config
  `assets/software-compensation.example.json`. Demonstrated on synthetic data only.
- **transition_radiation.py** (hep-detector, new; Tool hooks of `transition-radiation-detectors.md`): `window`
  (gamma_thr, gamma_sat, omega_max from the analytic or practical set, per-hypothesis below-onset / TR-saturated
  statuses, onset curve, tuned-validity union), `spectrum` (TR yield and spectrum of an interface, a foil or a regular
  stack with absorption; `--compare-csv` compares a simulated per-event XTR column with it, an independent reference
  that never reads the Geant4 adapter), `score` (per-track LLR per hypothesis pair, layers used, ok /
  insufficient-layers / conditions-mismatch / out-of-range), `efficiency`, `closure` (Sidak per-bin level) and
  `negative-control` (electrons against radiator-first muons at equal beta gamma). Synthetic references in
  `assets/trd-references.synthetic.json`. Outputs are `unvalidated`: no qualifying benchmark dataset.
- **hep-detector alignment solver and split-track resolution (T-ALIGN).** `alignment_solver.py` solves per-element
  alignment corrections (um, urad) from track residuals with the local parameters eliminated, reports the eigenvalue
  spectrum after dividing each parameter by its declared tolerance, flags modes below a declared fraction of the
  largest as `unconstrained-mode` (named against declared weak modes, or `undeclared`) and projects them out of the
  corrections; statuses `converged` or `not-converged`, never `converged` alone while a mode is free; `inject` runs a
  weak-mode injection test on the input's derivatives and `example` writes a synthetic telescope input.
  `split_track_resolution.py` measures a resolution from two independent halves with the simulation correction for
  unequal halves; the first-match statuses of the track-fit page are its `verdict` (only `ok` and `ok-corrected`
  deliver a resolution) and its run `status` is `ok`, `failed`, `incomplete`, `rejected` or `written`; `--example-out`
  writes a synthetic input. Both keep a sticky label the input carries (`synthetic`, `unvalidated`, ...; `inject
  --noise-seed` adds `synthetic`): `--status` adds to it and never removes it, an upgrading `--status` (`observed`,
  `validated-in-scope`) on such an input is rejected, and an input's non-sticky label is never adopted; every report
  and `--out` file lists all carried labels (`status_labels`) and `not_observed` (`synthetic` or `asimov`); a declared
  label is split into tokens (commas, semicolons, whitespace, any case) and an unknown token is rejected; a core run
  status in an input's `status` carries `core.status.artifact_labels(status, ())` (nothing for `ok`, `failed` for
  `fail` or `not-converged`, `unvalidated` for `incomplete`) and rejects the input when no artifact may exist
  (`rejected`, `error`, `refused`, `missing-dependency`, `not-run`); `--status projection` is added and kept; the
  label vocabularies are imported from `contracts/validate.py` and `core/status.py`. Non-finite or overflowing inputs are
  rejected as JSON with `error`. Both implement their pages' Tool hooks and are tested on synthetic toys only (barrel
  twist negative control, Z-mass pair recovery, muon chambers, telescope reference conventions; split-track controls
  (a) to (f)); outputs are labelled `unvalidated` or `synthetic`.
- **calibration_solver.py, in-situ calibration solvers** (Stage D unit T-CAL; Tool hooks of hep-detector `in-situ-calibration-methods.md`). `scale` solves per-channel constants `c_k` (mean one per class) from fitted peaks in one step of relation 2, or from coupled E/p or diphoton candidates by iterating relation 2 to a stopping rule fixed before solving (largest change and largest remaining offset, each over its uncertainty); `timing` fits per-channel offsets, walk and effective light speed of single- and two-ended counters by linear least squares. A relative reference returns no class scale and names each class mode `unconstrained-mode`; statuses also report insufficient entries, a floor not estimated and a target not met. Writes `timing-payload/1` (`timing-pid`) and a g4sim `condition-snapshot/1` (gain_factor rows), detector constants only, never a simcal record. `scale --example` solves a built-in synthetic peaks table (label synthetic) and refuses every writer; a synthetic input label (a `status_label` column, a `# status_label:` comment or a `# SYNTHETIC` header) is sticky: status_label stays synthetic under any --status, every written snapshot and payload carries all status_labels and is marked SYNTHETIC or ASIMOV for a not-observed label, and --status observed or validated-in-scope on such an input is rejected; a declared label may list several known labels (any case; `:` or `=`, key names in any case, a `# ASIMOV` header), a run status under `status` carries `core.status.artifact_labels` (fail gives failed, rejected or error is a rejection), an unknown token is rejected, an input labelled observed is never adopted, the report and snapshot carry `not_observed`, and every rejection is strict JSON with `status_labels`. Tested on synthetic data only; outputs are labelled unvalidated by default.
- **hep-detector: `calorimeter_cluster_shapes.py`** (tool unit T-ECALPOS) implements the Tool hooks of `calorimeter-cluster-reconstruction.md`: `shapes` gives per-cluster linear and log-weighted positions at a stated layer (the normalising energy stated), an optional S-curve correction, `sigma_uu` in cell units, per-layer RMS in mm, core fractions, local maxima, pointing from two depths and the statuses ok, split, ambiguous, edge (a border counts only along an axis with more than one cell), saturated, insufficient-cells and out-of-range, on cluster-cells JSON or on calo-cluster-product/1-3 of the calo-cluster adapter (deposited energy kept apart from corrected energy); `derive-scurve` and `closure` run the closure test with the uncorrected linear centroid as the negative control (passed, failed or inconclusive per energy and angle; a scan equal to the tuning or derivation sample is refused); `noise-check` compares random-trigger RMS with the conditions sigma_noise and the rates above S, N and P with a disjoint sample (exact conditional binomial interval); `example` prints a synthetic cluster-cells template. Every output carries the run status of `core/status.py` as `status` and the artifact label as `status_label`, with all carried labels in `status_labels` and `not_observed` for synthetic or asimov, per the Stage D input-label rule (vocabularies imported from `contracts/validate.py` and `core/status.py`): every JSON it reads contributes its `status_label`/`status_labels` (artifact labels only) and `status` (an artifact label, or a run status s contributing `artifact_labels(s, ())`: failed for fail, unvalidated for incomplete, refusal for rejected or refused), and the `label` of a calo-cluster-product/3 header or calo-cluster-configuration/2 gives unvalidated (synthetic for synthetic, toy or example values; the configuration is read for labels even with `--noise-mev`); the sticky labels survive into stdout and every file written (the S-curve table, the example document), `--status` only adds, an upgrading `--status` on a sticky input is refused (exit 2, nothing written), a non-sticky input label is never adopted, and rejections report the labels carried so far; tested on synthetic data only.
- **multisample_pid.py input labels** (T-LBL-PDF, Stage D input-label rule). `charge`, `likelihood` and `build-pdfs` now read the labels of every input (events or control CSV: a status column, `# status_label:` / `# status:` comments or a SYNTHETIC/ASIMOV header comment; `--response`, `--pdfs` and `--edges` JSON: `status_label`, `status_labels`, `status`) and carry the sticky ones into stdout and into the written PDF file as `status_label`, `status_labels` and `not_observed`. `--status` (default now none) is added to them; `--status observed` or `validated-in-scope` with a carried label, an unknown label, a run status that allows no artifact (rejected, error, refused, ...) or a non-string label value is rejected (exit 2, nothing written). Before, a synthetic control sample built with `--status observed` gave a PDF file labelled observed, and a synthetic `--pdfs` file was not carried into `likelihood`. Rejections, argparse ones included, now also print `status_label` and `status_labels`.
- **software_compensation.py: input labels carried (Stage D input-label rule).** `generate` and `fit` read `status_label`, `status_labels` and `status` from the config (run statuses mapped through `core.status.artifact_labels`; `rejected`, unknown tokens and non-artifact labels are invalid input), its `input_kind`, and CSV label columns or `#` comment lines; the sticky labels survive into stdout (`status_label`, `status_labels`, `not_observed`) and into the generated CSVs, which now start with a `# SYNTHETIC` line and label comments that `fit` reads back. New `--status` on both subcommands is added to the carried labels; `observed` or `validated-in-scope` is refused on a sticky input. A carried sticky label bars the fit's `validated-in-scope`, so the tool's own synthetic toy events can no longer be fitted as validated data. Rejections report the labels carried so far. Demonstrated on synthetic data only.
- **transition_radiation.py, input labels.** Every subcommand now carries the sticky labels of the files it reads (the references' `status`, `status_label` and `status_labels` keys; CSV `status_label` columns, `# status_label:` / `# status:` comments and SYNTHETIC or ASIMOV headers), using the vocabularies of `contracts/validate.py` and `core/status.py`; run statuses map through `core.status.artifact_labels`, and unknown tokens or no-artifact run statuses are rejected (exit 2). `--status` now defaults to none and is added to the carried labels: `observed` or `validated-in-scope` is rejected while a sticky label is carried. Outputs and rejections give `status_label`, `status_labels`, `carried_labels` and `not_observed`. Before, a synthetic reference file was only echoed and a run could report `observed`.
- **silicon_hits.py (new, hep-detector, T-SIHIT).** Silicon strip and pixel clustering in noise units (or electrons), hit positions chosen by the expected charge width (centre of gravity, eta with f(eta), head-tail, end-pixel, supplied templates) with the per-view Lorentz shift, path-length and impact-position cluster charge, and 1D/2D hits (`ambiguous` view combinations); `build-feta` and the f(eta) `closure` test with the uncorrected centre of gravity as negative control, `lorentz-check` with the field-off scan, `pull-check` with a disjoint re-check; `export-acts` writes 2D hits as the `acts-tracking` T07HITS1 data file. `example` reconstructs a built-in synthetic event (always `synthetic`) and writes its inputs as format templates. Strip charge tables are chosen with the cluster's own view angle, so angle-binned tables apply. Any table, theta_L or uncertainty class outside its validity range gives `out-of-range` and no value; a charge table that cannot apply (a pixel cluster, a strip without its view angle) leaves a null charge with a reason. Tested on synthetic inputs only; outputs `unvalidated` by default. Input labels follow the repository's rule (lists imported from `contracts/validate.py` and `core/status.py`): the `status`, `status_label` and `status_labels` of every input, including files named by path inside another (`config.feta`, the closure `--feta` tables, resolved relative to the naming file), are tokenised; a run status in `status` is carried as `core.status.artifact_labels` gives it (`fail` -> `failed`, `incomplete` -> `unvalidated`, `rejected` refused); unknown tokens are rejected; the sticky labels survive into stdout, rejections and every file written (`status_label`, `status_labels`, `carried_labels`, `not_observed`, also in the `example --write-inputs` templates), and the binary T07HITS1 export gets a `<file>.labels.json` sidecar; `--status` is added (any artifact label, `projection` included), never replaces them, and an upgrading `--status` on a sticky input is rejected (exit 2, nothing written). Named in the Tool hooks of `silicon-hit-reconstruction.md`.
- **hep-detector alignment solver and split-track resolution labels (T-LBL-ALIGN).** The example inputs written by
  `alignment_solver.py example` and `split_track_resolution.py --example-out` now carry `not_observed: true` beside
  `status_label`/`status_labels` synthetic; the run's own status is mapped through `core.status.artifact_labels`, so a
  not-converged, failed or incomplete run adds `failed` or `unvalidated` even after `--status observed`;
  `alignment_solver.py inject` labels its output synthetic unless `--amplitude` is 0 and `--noise-seed` is absent;
  JSON label keys are matched case-insensitively. Tests add the 10-pair floor of the split-track tool (9 pairs: counts
  only; 10: diagnostics). Outputs remain synthetic/unvalidated (no qualifying dataset).
- **calorimeter_cluster_shapes.py, non-finite numbers and atomic writes.** Every float option refuses NaN, inf and overflowing values (`1e309`) at parsing with
  exit 2 and strict JSON, before any read or write; NaN, Infinity and overflowing number literals in an input JSON are
  refused; a result that is not finite is refused (exit 2, labels carried so far) instead of a traceback; `--out` files
  (`derive-scurve`, `example`) are serialised first and written atomically, so a failed run leaves no file; a
  calo-cluster product header's `provenance.producer.label` (the sticky `user-supplied` of the zdcsim fixture tool) is
  carried.
- **hep-detector muon momentum-scale fit (T-MUSCALE).** `momentum_scale_fit.py resonance` fits a momentum scale `s`
  (common or per region) and per-(eta, phi)-region sagitta biases `delta` (1/TeV) from opposite-charge resonance
  pairs, with the convention `q/pT_reco = (q/pT_true)/(1 + s) + delta`, in an absolute (reference mass with its
  source; `no-lineshape-correction` without a peak offset from simulation) or relative (data minus simulation) mode;
  the mass fit gets no information on the common sagitta, which only `--sagitta-constraint` fixes (else
  `unconstrained-mode`, `global-sagitta`, and no common value). `cosmics` is the endpoint method (kappa grid,
  per-sign normalisation, parabola, delta chi2 = 1; scale not measured). Tolerance-scaled eigenvalue rule declared
  before the run, flags `low-counts`, `minimum-at-grid-edge`, `extrapolated`, a `propagate` block for
  `propagate_scale_distortion.py`, the Stage D input-label rule and atomic writes; tested on synthetic pairs and
  cosmic muons only (negative controls: free common sagitta, scale-only cosmics, charge ratio 1.3 against 1.0).
  Named in the Tool hooks of `in-situ-alignment-and-momentum-scale.md`.
- **hep-detector: `geant4_benchmarks.py` hadronic benchmark and input labels** (Stage D, T-HADBENCH). New setup-matched
  benchmark `hadronic-response` (contracts table entry and study-spec observable kind `hadronic-response`): the batch
  mean over event blocks of the per-block mean or `gauss-2rms/1` (Gaussian within +-2 RMS) response of a sampling
  calorimeter to pi+- or protons, the visible energy over each section's MIP unit (A1.7 block modes of a muon run of
  the same target, its target hash checked), against a published `linear/1` (`<E_vis> = u + v E`) or `power-law/1`
  (`E_reco/E = 1 - a E^(m-1)`) fit on available energy or beam momentum, inside the fitted range (else not
  applicable); tolerance from the published parameters (no correlation), a required `systematic_relative`, the EM
  scale and the MC and MIP-unit SE. `declared-size/1` now covers it: `plan-controls` sizes absorber areal-density
  controls through the MIP sampling fraction, and a control counts only when every absorber volume of its run record
  carries the change. `longitudinal-profile` records `published.depth_origin` (`shower-start` refused, unstated a
  convention gap). Every output now carries the sticky labels of its inputs (`status_labels`, `not_observed`), and
  `--status` (default none) adds a label and never upgrades a sticky one. A failed run's outputs carry `failed`, and with `synthetic`,
  `asimov` or `failed` among the labels no benchmark is validation evidence; `check_geant4_study.py label` carries the
  sticky labels of its JSON inputs into the record and `--upgrade` refuses (exit 2) inputs with a sticky label other
  than `unvalidated`. Every target slab of a hadronic-response control is classified absorber or active, the MIP
  summary is tied to its run record, the fit range is compared in the source's quantity (`range_quantity`), inputs
  and outputs are strict JSON (non-finite numbers refused, in CSV cells and run records too; a boolean energy refused)
  and `--out` is written atomically; sections that share one MIP unit add its SE linearly. `check_geant4_study.py
  label` reads run and reference records through the same label reader (string or list, any case), prints the
  record's `status_label` and `status_labels`, adds `--status` to the record (an upgrading value refused unless the
  upgrade holds), refuses `--upgrade` on a `preliminary` reference record (exit 2), and on a benchmarks file whose status
  is not `ok` refuses the upgrade with exit 3 (incomplete, the record written `unvalidated` with
  `upgrade_refused`), as before. Demonstrated on synthetic data only.
- **silicon_hits.py, all-or-nothing writes** (T-LBL-SIHIT, input-label rule item 5). A run's files (the `--out`
  product, the `example --write-inputs` templates, the `export-acts` T07HITS1 file and its `.labels.json` sidecar)
  are now written together or not at all: every destination is checked first, each file goes to a temporary file in
  its own folder, and all are moved into place (binary before sidecar) only after every one is written. When the
  filesystem refuses a write the run removes what it created and is rejected (exit 2, strict JSON with the labels
  carried so far); before, a refused `--out` or a directory in place of `config.json` or the T07 file left templates,
  a sidecar or a `.partial` file behind.
- **hep-detector: `momentum_scale_fit.py` verifier items** (Stage D unit T-LBL-MUSCALE). `cosmics` now leaves a
  charge sign below `--n-min` unfitted as the Tool hooks say (flag `low-counts` naming the sign, `kappa` not fitted,
  status `not-converged`); `--out` and `example` files get mode 0666 minus the umask instead of `mkstemp`'s 0600; the
  docstring and the Tool hooks say the tool takes no common-sagitta information from the pairs. Tests: the
  charge-ratio control at 100k data muons against a 1M template, toy pulls of the `kappa` uncertainty, the
  low-count-sign control, the umask check, and a temporary-file check that matches the script's `.tmp_path` names.
  Outputs stay `unvalidated` (`synthetic` for the example).
- **calorimeter_resolution.py --shape-fit** (unit T-RESFIT): parametric line-shape fits of a weighted sample or histogram of a residual or response, as the Tool hooks of `resolution-shape-models.md` specify: `gauss`, `cb_low`, `cb_high` (mirror image, never a negative alpha), `dscb`, `gaussexp`, `expgaussexp`, `gauss_plus_const` and `gauss_late_tail_const` (exponential or tabulated late tail, cubic join at `r_1 = sqrt(2 pi) sigma_g`); extended binned likelihood on bins fixed before the fit (at most half the central `sigma_68`), minimized by `core.stats.fit_diagnostics.newton_fit` (a caller's fixed value outside its parameter's bounds is refused with exit 2, and fixed parameters are never clipped), saturated-model likelihood-ratio tests over the range and beyond each join; parameters with uncertainties, correlations and bounds, the three effective sigmas and the FWHM with bootstrap uncertainties, the tail fraction, the floor record (control, sideband, random-hit rate) and the systematics (sourced fixed parameters, floor uncertainty, alternative models and fit ranges, the `n` grid of row 3); statuses `ok`, `tail_unconstrained`, `moments_undefined`, `shape_mismatch`, `floor_from_tails`, `floor_from_sideband`, `insufficient_entries`, `fit_failed` (no parameter reported). Outputs `unvalidated` unless the input says otherwise; a synthetic example input `assets/resolution-shape.example.json`. Tests `tests/skills/hep_detector/test_t_resfit_shape_fit.py` (printed definitions transcribed as oracles, negative and positive controls) and `test_t_resfit_shape_toys.py` (slow tier: 1000-toy positive and negative controls). `--fit` and `--evaluate` outputs unchanged; tool contract `calorimeter_resolution.json` gains `--shape-fit`.
- **check_geant4_study.py, geant4_benchmarks.py, evaluate_design.py f4: label follow-up (T-LBL-HADBENCH).**
  `check_geant4_study.py label --upgrade` refuses a sticky `--status` (exit 2, nothing written) when the upgrade
  holds; `run` and `variations` carry the sticky labels of each run summary and of the run record and CSVs it names
  (read when present with the recorded sha256, else listed in `label_sources_not_read`) into stdout and `--out`.
  `geant4_benchmarks.py` hadronic-response counts one MIP summary file named by two paths as one unit, checks every
  `absorber_volumes`/`active_volumes` entry with or without controls (a boolean `thickness_mm` is refused), and names
  why a declared-size control is not realized (`injection_not_realized`, repeated in the gap). `evaluate_design.py f4
  --label-spec` reads label's stdout first, so a label exit 3 that wrote the record with a refused list is
  `upgrade-refused` with the reasons and gaps. Outputs stay `unvalidated` or `synthetic`: no qualifying data set is
  compared.
- hep-detector: `calorimeter_resolution.py --shape-fit` follows the input-label rule: sticky labels are carried from the input's `status`, `status_label`, `status_labels` and a `SYNTHETIC:`/`ASIMOV` note prefix (run-status tokens through `core.status.artifact_labels`); `--status` is added, never replaces them, and an upgrading `--status` (observed, validated-in-scope) on a sticky input is rejected (exit 2); the input's own non-sticky label is never adopted. `status` is now the run status (`ok`, `failed`, `rejected`) and the labels are reported as `status_label`, `status_labels` and `not_observed`; a fit that does not pass adds `failed`. `--fit` and `--evaluate` are unchanged.
- hep-detector (T-RING): `cherenkov_ring_reconstruction.py` (per-photon theta_c by inverse ray tracing for proximity focusing and one spherical mirror with its measured alignment, per-tile index and transmission, the track direction covariance in the per-photon width, binary-pixel Poisson likelihood, velocity likelihood, Z^2, per-track statuses, `check-discrete` and `check-velocity` with their negative controls) and `cherenkov_time_imaging.py` (DIRC angle imaging, TOP extended likelihood with path peaks of a rectangular bar or a supplied table, start-time fit, `check-time` per pixel group; the direction part of the track covariance widens the per-photon angle width in angle imaging and is carried only in time imaging) implement the Tool hooks of `cherenkov-ring-reconstruction.md` and `dirc-and-time-of-propagation-reconstruction.md`; the `ring-imaging-cherenkov` g4kit (proximity focusing, unvalidated) and two synthetic example inputs. Outputs unvalidated or synthetic: no qualifying RICH, DIRC or TOP dataset.
- **hep-detector: Cherenkov ring and time-imaging accuracy** (follow-up F-RING after Stage D). `cherenkov_ring_reconstruction.py` takes the pixel Jacobian per sub-cell instead of at the pixel centre (ring-edge pixel expectations were 2-6 % off; Delta ln L(K-pi) on the shipped example moves from -10.40 to -10.09); `pixels.subdivisions` defaults to `"auto"` (per pixel the smallest m in 3..16 whose sub-cell spans at most 0.25 sigma in theta), and the output warns when a fixed m, or `"auto"` at its cap of 16, leaves sub-cells of half a sigma or more; `report_pixel_expectations` also reports the m used per pixel. Default outputs therefore differ from the Stage D version. `cherenkov_time_imaging.py` splits and clips the cells that a reach or total-internal-reflection boundary crosses (edge-cut path peaks were 3-6 % off and peaks of about 0.04 photons were missed), computes the peak width as between-cell plus within-cell variance, and `check-time` is `inconclusive` when `min_count` breaks the tolerance/3 rule (stated in `dirc-and-time-of-propagation-reconstruction.md`). New tests: closed-form misID at a non-zero cut, read-back fraction, module offsets, bar surface reflectivity, attenuation, emission time from the bar entry, total yield and peak widths against forward quadratures for pi, K and p, the auto-subdivision rule and its cap, and the time tool's own CLI labels. Outputs stay `unvalidated` (examples `synthetic`).
- **hep-detector: `calorimeter_cluster_shapes.py` input checks** (follow-up F-ECALPOS after Stage D). Malformed but finite inputs are labelled exit-2 rejections instead of tracebacks: a noise that underflows to zero in the MeV to GeV conversion, a product grid with nx or ny below 1 or that is not an object, cells, objects and members that are not lists, members that are not [channel, fraction] pairs, channels that are not integers in [0, nx*ny), member fractions outside [0, 1], event ids that are not integers, S-curve tables with a non-numeric `cell_origin_mm`, `bins` outside [1, 10000] or non-finite entry ranges, `--clusters` grids with nx or ny below 1 or crack lists that are not integers within the grid, and `--bins` above the stated maximum 10000 (closure and derive-scurve). Inputs such as a float or negative channel, a fraction of 2.0 or an event id of 0.0 that ran before are now refused. Duplicate cell rows and duplicate members are still accepted (stated in the docstring).

## 0.70.0 (2026-11-16)

Minor release (PR #418); contracts 3.28.0 unchanged, `CORE_VERSION` 1.16.0 (from 1.15.0), `adapters/geant4` 0.18.0
(from 0.17.1). It renames the simulator parameter calibration workflow to **simcal**: the bare word calibration means
detector constants (hep-detector) and hep-ml owns the calibration of model outputs. The name map and the names that
stay are in `docs/dev/simcal-naming-map.md` (approval A34).

**Before you upgrade** (details in the entries below):
- New names: `core/simcal/` (`core.simcal`), `contracts/schemas/simcal_*.json`, schema ids `simcal-*/1` (and
  `g4sim-simcal-eval-state/1`), scripts `skills/hep-statistics/scripts/simcal_*.py` and
  `adapters/geant4/assets/g4sim_simcal_eval.py`. Every writer emits the new ids.
- Old names still work until 0.72.0: files with the 0.69.0 ids are read (notice `simcal.legacy_schema_id` on stderr)
  and hashed as written, so their hash citations resolve; `import core.calibration…` warns and gives the same module
  objects; the old script names run the new scripts, and `import g4sim_calib_eval` (how 0.69.0 code registered the
  g4sim evaluator) warns and gives the `g4sim_simcal_eval` module. 0.72.0 removes them.
- The schema files have no alias files: validating against `contracts/schemas/calibration_*.json` by name fails; use
  `simcal_*.json` (they accept the old ids).
- A migration tool that rewrites the old ids in existing files follows before 0.72.0. Until then keep old files as
  they are: rewriting an id by hand changes the file's hash and every hash that cites it.

- **simcal rename** (task card `simcal-rename-task.md`; 156 files moved, 172 files updated). The moves and name
  substitutions change no behaviour, threshold or number: every earlier simcal gate was rerun at the renamed commit
  against a base run at 0.69.0 (gate record `docs/dev/simulator-calibration/simcal-gates/rename-0.70.md`). The strings
  that must not change (random-number keys, the export key and prefix written into g4sim records, the data role of
  calibration data, hep-ml's rule codes, the frozen reference and its hash; listed in the naming map) are unchanged.
- **Compatibility layer.** The six schema files accept the new and the old id; `core/simcal/legacy.py` (`is_schema`)
  is used by the four readers that check an id (fixtures in `io` and `simcal_chain.py`, the T2 record in `deps`, the
  ask/tell state in `emulator`). `core/calibration/` is a deprecated alias package (`core/OWNERS.json`:
  `deprecated-alias`). Nineteen stubs keep the old script names; they are not skill scripts and the CLI fuzz skips them.
  `tests/core/test_simcal_compat.py` reads 0.69.0 files made with the 0.69.0 code (`tests/core/data/legacy-0.69/`).
- **Names in text.** The 13 simcal schemas carry a description starting "simcal (simulator parameter calibration)";
  the hep-statistics description and its Owns line name simulator parameter calibration (1020 characters; quick load
  25,588 bytes); `docs/routing-contract.md` gains the ownership row; new routing cases `st-simcal-*` (direct, per
  detector type, and the ML-output and detector-calibration neighbors, each also as a natural zh-Hant prompt).
- `adapters/geant4` 0.18.0: the g4sim evaluator is `g4sim_simcal_eval.py`; its state id is
  `g4sim-simcal-eval-state/1`.
- Tests: the phase-5 gate tests `test_static_item_at_this_commit` and `test_base_tree_cases` judge the rename (each
  renamed harness file is its phase-5 original with names substituted only) instead of failing on it (approval A38).

## 0.69.0 (2026-11-15)

Minor release; contracts 3.28.0 unchanged, `CORE_VERSION` 1.15.0 (from 1.14.0: `core/calibration/` gains `pooling`, `learned` and `vmodel_infer`). Ships phase 5 of the simulator parameter calibration workflow (PR #416): partial pooling, the learned density ratio with G4-L (`provisional-thresholds`), and the inferred V_model, every result synthetic; `adapters/geant4` 0.17.1; the AMS-optionality CI rerun in two shards (PR #415); and the statistics CLI fuzz split into three modules.

- **Geant4 adapter: input refusals no longer depend on cmake** (`adapters/geant4` 0.17.1, from 0.17.0). `geant4_examples.py build` and `geant4_run.py build-sim` judge the build record, the installation and the example source before checking for cmake on PATH, so a refused input (exit 2, or a missing `geant4-config` / CMake configuration, exit 3) is reported the same on a host without cmake; before, such a host got "cmake not found on PATH" first. `test_geant4_register`: the example-source test passes on a host without cmake, and the `build-sim` refusal test runs there instead of skipping. Found by running CI's hostile-paths job on compute nodes without cmake.
- **hep-ml: learned density ratios for reweighting stored MC** (documentation; simulator calibration phase 5, WP-T). New reference `skills/hep-ml/references/learned-density-ratio-reweighting.md`: the likelihood-ratio trick for one post-hoc correction node, cross-fitting, probability calibration and the prior-ratio correction, the effective sample size of the weights, and the boundary of approval A25 (a learned ratio only reweights stored MC; SBI is not a method of the calibration workflow). Linked from `ml-analysis.md`, `sbi-training.md` and `ml-analysis-weights.md`.
- **Tests: the statistics CLI input fuzz in three modules.** `tests/skills/hep_statistics/test_cli_input_fuzz.py` keeps
  `core/stats` and the non-calibration scripts; the `calib_*.py` scripts move to `test_cli_input_fuzz_calib_a.py` and
  `_b.py` (the same tests through a shared mixin; a test checks the three together cover every script once), and two
  tests of `tests/core/test_calibration_vmodel_infer.py` (neither gate-listed) move to the slow tier. Both modules timed
  out at 600 s on GitHub's runners in PR #416 once the phase-5 subcommands were added.
- CI: the AMS-optionality rerun runs as two parallel shards, with the same coverage. `tools/check_ams_optional.py
  --shard K/N` splits its test modules with the units' shard planner (slowest first by `tools/module_timings.json`,
  deterministic) and runs its fixed steps (registry, Paths B and C, the two profile suites, a few seconds) in every
  shard; `run_all_checks.py --part ams-optional --shard K/N` and `check_relocation.py` pass it on, and without `--shard`
  nothing changes. The checks matrix's "AMS optional" leg and the hostile-paths "relocated AMS optional" leg each
  become legs 1/2 and 2/2 (timeouts unchanged: 1800 s, 2400 s relocated). `checks-complete` runs
  `reconcile_check_runs.py --ams-optional-shards 2`, which fails when a shard record is missing, a module is in no shard
  or in two, the shards split different module lists or were planned from different timings, or a shard did not run
  its planned modules; the unsharded record is still the default. Expected (an estimate, to be confirmed on GitHub): a
  full-plan `tests` run's critical path from about 21 min to about 11-13 min.

Simulator parameter calibration workflow, phase 5 (extensions). Part of the same minor release.

- **`core/calibration/`**: `pooling` — partial pooling (approvals A25, A26): random effects non-centred in link space, REML on the model linearized at the joint point with tau plugged in, P2 "covers 0" as q(0) <= chi2_1(0.90), pooled results graded by Appendix C with one joint V test over all segments' held-out units; flag `partial-pooling` (informational). `learned` — the learned density ratio for one post-hoc correction node (A25, A27, A29, A31, A33): L2 logistic regression with Platt calibration, five-fold cross-fitting and five replicas, the prior-ratio correction, each fold's log ratio clipped to its training range; G4-L at P0's points on the held-out closure (a record whose cross-fitting index sets overlap or are missing is refused); V_learn (training repeats plus a bias term from a theta0 control variate minus its MC-noise covariance) in V_G, in the validation C_r and in sigma_tot^design; the classifier/SBI boundary of A25 refused. `vmodel_infer` — the inferred V_model (section 5.4 V6): the restricted marginal likelihood over nu with eta and phi_P marginalized, the Jeffreys measure times a Half-Normal weight within declared bounds, marginal posterior medians with nested-Laplace quantile intervals, a separate `vmodel-version` record linked by hash, holdout only. Every new behaviour is opt-in: a contract that uses none gives byte-identical outputs.
- **Scripts**: `calib_fit.py pool` (with `--grade`); `calib_reweight.py g4l` (G4-L; a points file must carry the worst-ESS point and the spot checks); `calib_likelihood.py vmodel-infer`.
- **Evidence** (`docs/dev/simulator-calibration/simcal-gates/phase-5.md`): every phase-5 gate item passes, and the gates of phases 0 to 4 pass again at the phase-5 code. Studies: the G4-L false-alarm rate passes (9 of 1000); the learned-path T_v size passes at its second registration (0.0502); the inferred-V_model recovery fails on one weakly identified configuration (recorded as prior shrinkage, A30). G4-L keeps `provisional-thresholds`; every result is `synthetic`.

## 0.68.0 (2026-11-15)

Minor release; contracts 3.28.0 (the reconstruction sidecars of task T06, with T14 and T15a), `CORE_VERSION` 1.14.0 unchanged (nothing under `core/` changed). Ships detector reconstruction plan v9.2 (PR #411): the new adapters `acts-tracking` 0.3.0, `calo-cluster` 0.2.0, `photon-likelihood` 0.3.0, `timing-pid` 0.2.0 and `destriper` 0.2.0, and `adapters/geant4` 0.17.0, all `demonstrated-on-synthetic-data`; a behaviour change of the shared runner (`run_workflow.py` steps with `native_inputs`, below); the `evals/reconstruction-holdout/` harness; and the upload package fix that restores the upload route (issue #409); with the CI speed-ups of PR #412 and the full-run CI fixes of PR #413 (ubuntu-26.04 `erfc` rounding, timeouts, `adapters/geant4` 0.17.0). No tracking, vertexing, timing, PID or map-making quality is claimed.

- `adapters/geant4` 0.17.0 (from 0.16.0): `geant4_run.py scan` declares each step's executable and build record as
  `native_inputs` (T12 stage 2, PR #411, below), so `run_workflow.py` hashes them before every skip and a scan reruns
  when the binary changes. The version bump PR #411 left out (`docs/adapter-authoring.md`, "Changing an adapter").
- CI: faster runs with the same coverage (every command, module and check still runs; estimates from the PR #411
  run, to be confirmed on GitHub). The `hostile-paths (checks)` leg, the critical path at 21.8 min, is split into
  three parallel legs: packaging scan with the pull-request subset, relocated `--part static`, relocated
  `--part ams-optional` (still `HEP_AMS_OPTIONAL_TIMEOUT=2400`); `checks-complete` still needs every leg. The units
  part runs in four shards instead of three, in the checks matrix and the hostile-paths legs (reconciled with
  `--shards 4`), balanced by a `tools/module_timings.json` refreshed from the PR #411 and main CI shards (slowest
  shard, simulated: 807 s with the old timings and three shards, 518 s now). `test_t12_runtime`'s E34 negatives
  reuse the codes the class fixture computed (that test 84 s to 21 s locally; the module runs five times per full
  run). In `platforms.yml` the macOS units part (23-26 min on one runner) runs as three shards, reconciled by a new
  `macos-complete` job. Expected: a full-plan PR run from about 22 min to about 13-16 min, bounded by the two
  AMS-optional runs; macOS to about 9-11 min.
- **Upload package** (maintainer decision 2026-11-14, "Exclude tests/ except runtime needs"): `tests/` is marked
  `export-ignore` in the plugin's `.gitattributes` (`git archive HEAD:plugins/hep-research` reads attributes only from the
  archived tree), with `-export-ignore` lines for what shipped code reads at run time: the six tests that profile
  capabilities cite (with `tests/__init__.py`, `tests/_outputs.py` and their package files), the cr-propagation emulator's
  default artifact folder, the fake schedulers of `examples/batch-partition` and the mirror records `g4sim_inventory.py`
  collects. The zip the README describes holds about 4,100 files, 91.4 MB uncompressed, inside the documented limits
  (5,000 files, 200 MB); it was about 5,400 files, over the file limit. `tools/check_packaging.py` measures that archive
  (export-ignore respected) for the README figure, fails when the zip passes 5,000 entries (files and their folders) or
  200 MB, and fails when a reference from a shipped file into `tests/` or `docs/dev/` (a profile capability's test, a
  plugin-root path in Python code, a Markdown link) does not resolve inside the zip. This restores the upload route (issue #409).

Detector reconstruction, task T06 (contracts 3.28.0, a minor; with T14 and T15a below). New sidecars, none an artifact type: `reconstruction_port.json`,
`reconstruction_product.json`, `reconstruction_recipe.json`, `conditions_payload.json`, `binding_evidence.json`, `selection_record.json`, `input_signature.json` and
`reconstruction_common.json`, read by `contracts/reconstruction.py` and `contracts/conditions.py` through `contracts/sidecar_reader.py`, which reads a document the same way on every path: an unknown format or required extension stops it. Old recipes, tool contracts and
responses keep their results and their validators. `hep-detector` writes the `response` artifact only when the deliverable is a response product; `event-reconstruction.md` checks
qualified internal or joint constraints before restricting delivery without an external t0; `analysis-workflows.md` limits byte-identical reruns to recipes that declare byte
reproducibility.

Detector reconstruction, task T14. `contracts/input_inspector.py` forms per-product input signatures from the plugin's JSON sidecars, its envelope artifacts (through `validate_artifact`, with no physics inferred) and CSV tables under a budget the caller
declares (probes, bytes, seconds, memory, tools), and records every probe, its cost and what stayed unread in the new sidecar `input_inspection.json`. What it cannot read stays
unknown with a stop reason, and a conflict is never a clean end. ROOT files stay unknown until `uproot` is approved, and a file name establishes nothing. `input-signature/1` now tells a number from a boolean when it looks for a hidden conflict.

Detector reconstruction, CI fix round of PR #411 (T14 on Windows). `contracts/input_inspector.py` reads the peak working set
(GetProcessMemoryInfo) where `resource.getrusage` does not exist, so a declared memory budget is kept on Windows instead of
stopping every inspection with `budget-memory` (still the stop where neither counter can be read); files are opened with
`O_NONBLOCK` and `O_BINARY` only where the platform defines them. The T13 harness refuses a non-canonical bind before it
looks for `bwrap`.

Detector reconstruction, task T15a. `judge_candidates` now ranks a conflict above an unsatisfied item at every level of a condition, reads a fact only inside its own product, and treats two values of a constraint in scopes of one product as a conflict. `binding-evidence/1` refuses two rows for one check. `contracts/candidate_selection.py` judges a finite candidate index on one input signature, necessary conditions first, then quality evidence, then a fixed objective, and writes a replayable
selection record with the hashes of its inputs, rules and readers. New sidecars `candidate_index.json` and `selection_policy.json`, and an optional `formal` block in `selection_record.json`. Rules only: a new sidecar not labelled artificial
is refused, and nothing is claimed about selection on real recipes. A missing backend and insufficient evidence stay two reasons of a restricted delivery, and an old decision replays only on the inputs it was made from.

Detector reconstruction, task T12 stage 2 (shared runner, behaviour change). `run_workflow.py` steps may declare `native_inputs` (native binaries, libraries,
scripts and configurations): each is hashed afresh in every run before the skip decision and recorded as `extension.native_sha256` and in the receipt; a changed
byte reruns the step. A native input no step can write is checked before the first step runs. An undeclared program (`argv[0]`, also through `PATH`) or a
script run by a script interpreter (`sh`, `bash`, `root -q`, ...) is recorded as `extension.undeclared_native` and its step is never skipped; an executable
given as an option value is not examined. `--incremental` now also reruns a step whose `seeds` changed. Steps with neither keep their records' keys and their
skip. `geant4_run.py scan` declares each step's executable and build record as `native_inputs`, so a scan reruns when the binary changes.
`ext_computational_run.json` does not yet list the two new keys (the extension is open; follow-up once the schema is no longer frozen).
This covers common tools too: a step whose `argv[0]` is a bare `python3` or `cp`, not declared in `native_inputs`, now reruns in every run instead of
being skipped on matching input hashes. Declare the program to keep the skip.

Detector reconstruction, task T07 (new adapter `adapters/acts-tracking` 0.3.0, `demonstrated-on-synthetic-data`; tool contract
`contracts/tool_contracts/acts_tracking.json`). A native C++ driver and finder on ACTS 48.2.0 for a planar silicon telescope: seeding, combinatorial
Kalman filter, greedy ambiguity resolution, Kalman fit and optional adaptive multi-vertex finding, on hits alone, with every candidate, outcome and
failure category in a finding record and search truncation marked on every candidate. A refit of a known hit set at zero field or 1 T is truth-assisted
and counted apart, never reported as finding. Its own product format keeps predicted, filtered and smoothed states apart and has a byte-exact round
trip. Formed in plugin code: unbiased residuals, the full residual covariance and alignment derivatives in the R32 parametrization, and a refit under a
supplied alignment payload whose identity the product records. A thin Python wrapper forwards to the built programs; the data side never opens a
truth file. Example `examples/reconstruction-tracking/` (offline replay of a recording made on a Slurm node). Evaluation attempt 1 on block 11
failed (one record of 1,260: the vertex pull z tail of fixture 7002, stratum 9), and that outcome is final: no tracking or vertexing quality
is claimed. Two recorded post-freeze changes: the sidecar of an alignment payload that moves nothing now states every plane at nominal (it
was refused by the R32 reader), and a test no longer fails inside Slurm jobs with less than an hour left. Gaps on a recorded probe: cluster size
and charge per measurement, and a trajectory export with scattering parameters.

Detector reconstruction, task T08 (new adapter `adapters/calo-cluster` 0.2.0, `demonstrated-on-synthetic-data`; tool contract
`contracts/tool_contracts/calo_cluster.json`). A development binding in Python, not a native backend: cell chain with payload identities in chain
order, clustering per `t04-values-v4.md` section 7.1, a gain payload with its channel map, and a product format with a refusing reader and a
double-count gate. A second input path reads the ROOT output of a user-supplied zdcsim program through uproot, labelled
`simulated-unvalidated`; its thresholds are carried over and Unresolved. Example `examples/reconstruction-calorimetry/`. Evaluation attempt 1 on
block 11 passed its 8 gates with a narrowed claim (26 open obligations listed in the outcome record). The recipe script writes no bytecode
(a recorded change after evaluation; the outcome stays bound to the evaluated bytes).

Detector reconstruction, task T09 (new adapter `adapters/photon-likelihood` 0.3.0, `demonstrated-on-synthetic-data`; tool contract
`contracts/tool_contracts/photon_likelihood.json`). A development binding in Python: an all-channel likelihood over live, unhit and dead channels
with a joint charge and time term, seeded multistart fits from data-side starts, a two-hypothesis topology choice, and the two negative checks of
`t04-values-v4.md` section 9.4. The fixture and the fit share one analytic light model, so every result is a shared-model closure: it tests the
code, not the model. Example `examples/reconstruction-photon-likelihood/`. Evaluation attempt 1 on block 11 passed its 13 gates with a narrowed
claim (65 open obligations listed in the outcome record). The recipe script writes no bytecode (recorded after evaluation, as T08).

Detector reconstruction, task T10 (new adapters `adapters/timing-pid` 0.2.0 and `adapters/destriper` 0.2.0, `demonstrated-on-synthetic-data`; tool
contract `contracts/tool_contracts/destriper.json`). `timing-pid`: a time chain that keeps each hit's value before and after each step with that
step's payload, event times, TOF and beta, species hypotheses, truncated-mean dE/dx, a missing subsystem delivered as `missing-input` and never as
zeros, a method card that lists unconstrained modes with their named constraints, and native counter channels written as a T06
`reconstruction:counts-v1` product. `destriper`: the scan/global reference replay chosen by the user, a conjugate-gradient destriper with the zero-sum
baseline constraint, compared with an independent exact rational reference at a tolerance the user froze. Both are development bindings, not native
backends; the native scan or global solver stays a recorded gap. No timing, PID or map-making quality is claimed.

Detector reconstruction, evaluation harness (tests only, D4). `tests/adapters/t04_evaluation_core.py`, `t04_evaluation_layout.py`,
`t04_evaluation_tasks.py`, `t04_bin_scorer.py` and the per-workflow scorers `t07_evaluation_scoring.py`, `t08_scoring.py` and `t09_scoring.py` score the
frozen recipes per bin against the values frozen at Freeze A and Freeze B, with attempt selection and crash rules. They ship as tests and change no
plugin behaviour.

Detector reconstruction, task T12 (tests only). Harnesses under `tests/contracts/` (`t12_outer_loop.py`, `t12_reprocessing.py`, `t12_partition.py`,
`t12_comparators.py`, `t12_benchmark.py`, `t12_a13_gpu.py`, `t12_degeneracy.py`, `t12_runtime.py`) show the outer calibration loop, invalidation and
native identity, partition merges and processing accounts, byte, numerical and statistical comparators, quality before speed, a CPU benchmark, a
GPU subchain of the destriper against its CPU recipe, the g×E degeneracy and the A26-A36 run time on synthetic fixtures and recorded development
products. Most comparators answer `incomplete`, never a pass, because no reproducibility tolerance is frozen for those recipes. The GPU tests
join the PyTorch backend leg in CI. No speed claim: timings are records, and the GPU timings at scan sizes stay sealed.

Detector reconstruction, task T13 (`evals/reconstruction-holdout/`). A frozen scorer, `score_holdout.py`, for an AI-evaluation holdout written and
held off this host; a harness, `run_holdout.py`, that runs fresh headless sessions of the system under test in a bubblewrap sandbox (own home, read-only
system and plugin snapshot; the repository, the runner's home and the run root absent) and writes the scorer's run records; `run_holdout_slurm.py`,
which chains those sessions as Slurm jobs; a six-task development set; and a CI step for its tests (fake CLI, no model calls). No holdout exists yet
and no model session has run, so holdout independence is not established.

`.gitattributes` marks `*.cells`, `*.readout` and `*.t07data` as binary. The plan records for this work, with the final report, are in
`docs/dev/detector-reconstruction/`.

## 0.67.0 (2026-11-14)

Minor release; contracts 3.27.0 unchanged (the calibration schemas carry their own schema versions, `calibration-*/1`), `CORE_VERSION` 1.14.0 (`core/calibration/`), `adapters/geant4` 0.16.0 (the calibration evaluator `g4sim_calib_eval.py`). Ships the simulator parameter calibration workflow, phases 0 to 4 (PRs #385, #386, #396, #400, #401, #403, #404, #406, #407), and the hep-detector method-text additions (PR #402 and those below). Every calibration result is `synthetic` and, where a §8.7 value is not calibrated, `provisional-thresholds`.

- **hep-detector: method text for eleven instrument families with none** (documentation only; no tool, no run). Four new references, linked from `event-reconstruction.md` (a registered wiring hub): `threshold-and-quantum-sensor-reconstruction.md` (superconducting nanowire and kinetic inductance detectors, superheated bubble chambers and droplet detectors, Skipper-CCD readout), `gamma-ray-imaging-and-polarimetry-reconstruction.md` (Compton telescopes, pair-conversion telescopes, coded-mask imaging, photoelectric and Compton polarimetry), `frequency-and-scan-encoded-spectroscopy-reconstruction.md` (CRES, cavity, spin and broadband haloscopes, retarding spectroscopy) and `timestream-to-map-reconstruction.md` (destriping and map-making for scanning radiometers). Each method is stated per axis (signal extraction, finding, estimation, space and time, energy, identification, uncertainty) with its failure modes, scoped to the instrument or study of one of twenty-six sources read on 2026-11-06, each cited at its read level (`full-text`, or `page` for named sections only); a variant or axis with no source read stays a stated gap ("no method text: no source read"), among them the circuit haloscope and modulated-readout polarimeter variants, collimated and focusing imaging, and charge sign in pair telescopes. Each page lists its sources with read levels; the bibliography's closing note says so. No method is implemented or validated by the plugin. README reference count 45 -> 49; reference inventory regenerated.
- **hep-detector: method text for hit, station and pixel selection and the pixel signal in air-shower arrays, a corrected profile statement, and stated gaps** (documentation only; no tool, no run). `ground-based-detection-arrays.md`: surface-array reconstruction gains station and hit selection from three schemes read (a sparse station array: offline coincidence trigger, removal of time-incompatible random stations, a trace search against random muons, a fiducial cut; two dense arrays: time and distance windows, bad-hit cuts, a second core and plane fit on hits near the first plane); fluorescence reconstruction gains the pixel signal (baseline, noise, signal-to-noise pulse search, centroid time and charge) and the pixel selection for the geometry fits and the light profile, from the hybrid observatory's reconstruction paper. Each is cited at the sections read. The profile bullet now says, as that paper does, that fluorescence and Cherenkov light are solved together as a linear system, where it said Cherenkov light is subtracted. Stated gaps ("no method text, no source read") added for MPGD particle identification (`gaseous-and-specialized-tracking-technologies.md`), `S1`-`S2` pairing with several candidates (`noble-liquid-neutrino-and-rare-event-detectors.md`) and assigning layer samples to a track (`particle-identification.md`), each page saying once that such an entry is a recorded gap, not a claim that no method exists. Reference inventory regenerated.
- **hep-detector: time origin of a thermal pulse** (documentation only; no tool, no run). `noble-liquid-neutrino-and-rare-event-detectors.md`, under pileup and position in cryogenic detectors, gains one bullet: how the start of a bolometer pulse is reconstructed before the pileup shape tests (coarse search, baseline width, threshold in baseline standard deviations with a rising-edge condition for the heat signal), its tuning and failure modes, from Chernyak et al. (2014), read in full, on pulses generated from one scintillating bolometer's measured profiles and noise. The other gaps in the partly documented families (finding, energy and identification in ionization chambers; waveform extraction in gaseous TPCs; light-only noble-liquid finding, position and energy; thermal-detector identification; multisignal combination; neutron capture, recoil and time-of-flight reconstruction) stay without method text: no source read supports them, and the pages now say so ("no method text, no source read") in `gaseous-and-specialized-tracking-technologies.md` (TPC and wire/RPC features), `noble-liquid-neutrino-and-rare-event-detectors.md` (light-only detectors; cryogenic pileup and position) and `front-end-waveform-processing.md` (pulse-shape discrimination).
- **hep-detector: method text for gap cells after a new literature search, and two citations corrected** (documentation only; no tool, no run). From sources found on INSPIRE-HEP and arXiv and read on 2026-11-13, each cited at the sections read and scoped to the instrument it describes: `gaseous-and-specialized-tracking-technologies.md` gains pad-signal processing in a gaseous TPC with wire-chamber readout, recombination in integrating ionization chambers, and truncated-mean identification in a TPC read out by Micromegas; `particle-identification.md` gains the layer-by-layer assignment of transition-radiation-detector clusters to a track; `noble-liquid-neutrino-and-rare-event-detectors.md` gains `S1`-`S2` pairing in a dual-phase xenon TPC and the joint heat-ionization energy of germanium detectors; `front-end-waveform-processing.md` gains selection, prompt fraction, triplet lifetime and energy scale in one single-phase argon cell, heat-pulse-shape identification in scintillating bolometers, capture-gated neutron association, and position and energy in a segmented capture detector; `frequency-and-scan-encoded-spectroscopy-reconstruction.md` gains CRES track classification by pitch angle, a circuit (SQUID pickup) haloscope on all seven axes, and a broadband dish-antenna analysis (a preprint); `gamma-ray-imaging-and-polarimetry-reconstruction.md` gains iterative source search and cleaning in coded-mask imaging, the moment analysis and its hybrid variant for photoelectric tracks (a preprint), and the response for the burst direction in a Compton polarimeter. Citations: the interleaved-electrode statement now cites the letter that describes that detector (Broniatowski et al., Phys. Lett. B 681 (2009) 305) in place of a 2006 paper whose abstract does not mention it; the charge-light anticorrelation and the better combined resolution in noble liquids now cite Aprile and Doke (2010), sec. II.E, since PDG RPP 2025 ch. 36 does not print them. Cells no source read supports stay stated gaps, among them SNSPD finding and identification, spin-haloscope finding and identification, modulated-readout polarimeters, and position from the light pattern in single-phase noble liquids.

Simulator parameter calibration workflow, phase 0 (abstract model and contracts; `docs/dev/simulator-calibration/`). Shipped in 0.67.0.

- **`core/calibration/`** (steward hep-statistics): `use` (the evidence-grade decision table of Part B Appendix C, agreeing input by input with the reference table of v7.37.4, SHA-256 `c5279adf…`, over all 31,593,216 cases; the rule-0 `incomplete` aggregation from gate states; the "outcome already determined" lookup), `deps` (hash citations, cycles, roles derived from usage, acyclic version ids), `chain` (stage graph, injection-point splitting, candidate methods, gate P4), `data_release` (raw-unit lineage, opening conditions with the holdout-sharing recheck, the single-writer ledger of reads and failure records, the reuse and failure-record inputs, verified release hashes), `contract` (the section 5.2 checker in phase-0 scope; model-quantity rules deferred to phase 2 and listed in its output). Stage-graph fixtures: the toy detector with its subgraph and bimodal variants, ECAL, RICH and tracker (all `synthetic`).
- **Scripts** `skills/hep-statistics/scripts/calib_chain.py`, `calib_contract.py`, `calib_deps.py`, `calib_data.py`, `calib_use.py`.
- **Guide**: `core-stats-guide.md` lists the scripts in one line; two sentences that repeated rules stated elsewhere in the guide are removed, keeping SKILL.md plus the guide within the 25,600-byte quick-question budget.
- **Schemas** `contracts/schemas/calibration_*.json`: the seven abstract objects (stage graph, mechanism, functional, control variable, reference, degeneracy mode, parameter index), contract, data release, plan, `calibration_result.json` (with k, k0 and the unused observables, D11), the ledger and the fixture format. Not yet an artifact type of the envelope: `calibration-result` is first written in phase 2.

Simulator parameter calibration workflow, phase 1 (evaluation and design stage). Shipped in 0.67.0.

- **`core/calibration/`**: `evaluator` (the evaluator interface of Part B section 7.1 and the registry of evaluators), `toy` (the toy detector of section 15.1, with its subgraph and bimodal variants, and declared test chains; inverse-CDF sampling from stored streams gives common random numbers; `synthetic`), `reweight` (the weight formula of section 3.6 with mixture proposals, step-level reweighting, Kish ESS), `linear` (the design-stage fit operator A for Gaussian blocks with N(0,1) nuisance columns for nu, eta and a profile phi, the N_d,c projected inverse, Sigma_MC and Sigma_data, the matrix condition), `design` (Sobol design points and the P6 held-back set, P2 with the D77 counting, the support condition of section 6.1, P5 with the D41 and D42 items and the feasibility and final method of section 3.6, the applicability of the mandatory gates), `kernel_check` (P0), `preflight` (A0), `emulator` (the P6 interface stub). `contract` gains the D37 rule for psi; `chain` gives resimulation as a candidate for a samplable density kernel; `data_release` provides calibration values only through a recorded fit read.
- **Scripts** `calib_design.py`, `calib_kernel_check.py`, `calib_reweight.py`, `calib_emulator.py` (stub); `calib_contract.py preflight` (A0) and `check --design` (D37).
- **Schemas**: the contract gains `exposure` and, for parameters, `mode` and `constraint`; the plan `evaluator`, `methods` and `design`; a fixture may hold a full contract, plan and release (the toy detector's design fixture). Results that use f = 0.1 or sigma_tot^design (without Sigma_boot, phase 2) carry `provisional-thresholds`.

Simulator parameter calibration workflow, phase 2 (engine and validation; on the toy detector). Shipped in 0.67.0.

- **`core/calibration/`**: `likelihood` (the joint likelihood of Part B section 2.1: Gaussian blocks on N_d,c^perp, Poisson count shapes with free omega or absolute counts and BB-lite, binomial blocks with the auxiliary binomial likelihood of variance-matched effective counts, link functions and alr/ilr, nu, eta, phi_P, the +1/2 shape estimator, the event-level bootstrap rules; V_model with the model-ensemble second moment, clr kernels and the D39 cross-kernel, principal components with both truncation conditions), `fit` (Fisher scoring, the section 7.3 iteration and ln det diagnostic, the section 7.4 multi-start with basins and ties, non-convergence classes, the exact k* of the ratio test, w(eps), G1, G2, G3, G6 with locally linear toys and the linearity check, G7), `identify` (P3, G5), `shift` (P8, G9 with Delta_i and the 1.5c recomputation, d_l), `interval` (profile, toy-calibrated and union constructions, MCMC credible intervals, the total half-width, inference flags), `validate` (C_r^+ on N_d, declaration checks, the holdout statistic and toy path, C-hat_r, power with the cross product and its lower bound, cross-validation with T_cv and the G5 rules, decision records with abandonment and power abandonment), `data_checks` (calib_data's rounding, n_min, N_exp and block-conversion checks and the data-side constraint check with guaranteed enclosures), `design_noise` (Sigma_boot, b_J, P7, fold-split rules, rejected practices, seed independence), `closure` (G8, N_c reproducing the section 8.4 table), `propagate` (the joint-posterior export), `reweight.g4` (G4 with Pareto k), `deps.check_packages` (the section 10.4 conflict rules), `toy_problem`, `problems`, `toys_linear` (fit problems on the toy detector and on linear toy configurations, labeled synthetic).
- **Scripts** `calib_likelihood.py`, `calib_fit.py`, `calib_identify.py`, `calib_shift.py`, `calib_interval.py`, `calib_closure.py`, `calib_validate.py`, `calib_propagate.py`; `calib_data.py provide` (the one provider of calibration values to a fit, recording the fit read).
- **Guide**: every calibration script is named with its dependency marker; the guide's wording is tightened and its hard-wrapped lines joined (no script, marker or fact dropped), keeping SKILL.md plus the guide within the 25,600-byte quick-load limit.
- **API names** (unreleased since phase 0, so no compatibility shim): `likelihood.Data` is `Observations`, a problem's `data` is `observed`, `Fit.Sigma_beta` is `cov_beta`, the `Sigma_boot` arguments are `boot_cov`, `fit.g7(theta_hats, mc_cov)`, `design_noise.JACOBIAN_BIAS_BOUND`, `interval.metropolis_posterior`; JSON fields and artifact keys are unchanged.
- **Toy detector**: `toy.build_bimodal` (the bimodal variant as a model for `ToyProblem`); `ToyProblem(shift_response=...)` gives a shift-mode parameter a nonlinear response to its φ.
- **Scripts** refuse malformed JSON input with exit 2 (`io.load_object`); `calib_fit.py kstar` refuses n < 1.
- **Calibrations** (§8.7, phase 2; `docs/dev/simulator-calibration/simcal-gates/phase-2.md`): thirteen design values confirmed on the toy detector or the linear toys, row 2007 tightened to 0.10 (approval A9), the G8 rows confirmed on the linear configurations (approval A11); rows 2013 (the Σ_boot spread) and 2018 (basin stability with an independent MC sample per reseeding) failed and keep `provisional-thresholds`.

Simulator parameter calibration workflow, phase 3 (surrogate model and g4sim evaluator). Shipped in 0.67.0.

- **`core/calibration/`**:
  - `emulator`: the surrogate model of Part B §7.1 (ask/tell, interpolation and regression modes, V_emu); P6 with the |Δm| part, the Bonferroni z and the pull χ² judged against its exact null distribution under the joint covariance of the held-out points (generalized χ², approval A13); the full-simulation spot check decided by P6's rule (A16).
  - `design_g4sim`, `evaluator_problem`, `model_identity`: the g4sim binding and model identity of §5.1/§15.3a (masked hashes, decimal spellings, overlays).
  - `design`: P5 feasibility of the k_B rerun from `edep_by_dedx_class` (the §5.4 class-discretization bound; A17).
  - `map_basis`, `map_term`, `design_map`, `pde_split`: the efficiency-map φ of §6.7 (joint-pattern replicas, the map term, the θ-noise item of P5, the PDE split).
  - `cherenkov_standin`: a Cherenkov stand-in for the RICH replica tests.
  - `fit`: a converged point that the data do not constrain (σ_tot,i > R_admit σ_prior,i, §7.4) is reported as not converged; an exactly singular curvature gives unbounded variance instead of an error.
  - `likelihood`: a non-finite Gaussian covariance is reported as a fit failure (A18).
- **Geant4 adapter** `adapters/geant4/assets/g4sim_calib_eval.py`: the g4sim evaluator (re-digitization of response parameters with common random numbers, the deterministic Birks rerun, the §6.1 support and recording-level checks, the §6.6 event-interval check, the Birks bound shift of §5.4); `g4sim_map_patterns.py`.
- **Scripts**: `calib_emulator.py` (no longer a stub), with phase-3 additions to `calib_chain.py`, `calib_closure.py`, `calib_contract.py`, `calib_design.py`, `calib_kernel_check.py`, `calib_likelihood.py`, `calib_propagate.py`.
- **Schemas**: `calibration_contract`, `calibration_plan` and `calibration_fixture` gain the g4sim evaluator, bindings and map fields.
- **Evidence** (`docs/dev/simulator-calibration/simcal-gates/phase-3.md`): every phase-3 gate item passes on the toy detector, the synthetic ZDC fixture and Geant4 products of the ZDC fixture and the AMS-02 RICH replica (`synthetic`, `provisional-thresholds`).

Simulator parameter calibration workflow, phase 4 (dependency graph and specialization). Shipped in 0.67.0.

- **`core/calibration/`**: `deps` — section 10.3 upstream invalidation (a revised or downgraded upstream marks its downstreams for a redo; a same-kappa re-judgment does not), the redo on a change of simulation identity, and the T2 carry-over (approvals A21, A24: the shift propagated through the result's design-stage A_theta, TOST per theta at 0.1 sigma_tot, a pre-registered power condition, the basis bound to the result's hash; flag `identity-carried-over`, provisional thresholds); forced joint fits reported, no versions for xi. `propagate.export_g4sim` — a result exported as a g4sim `condition-snapshot/1` or `alignment-overlay/1` with its hash, grade, flags and stated use in `source_of_facts` (a use the result does not allow is refused); `use.check_export`. `contrib` — the section 10.5 contribution decomposition (Shapley terms through `effects_off`, every evaluated subset at G4's ESS threshold or no output, bootstrap covariances). `chain`: the run card's PAI, XTR, optical and decay fields are discrete model choices, never theta.
- **Geant4 adapter** `g4sim_calib_eval.py`: `effects_off`; the light yield by analytic reweighting in the Poisson interval (section 11.4 Table 2); P0's reference re-digitizes it.
- **Scripts**: `calib_contrib.py` (new); `calib_deps.py invalidate`, `identity`; `calib_propagate.py g4sim`; `calib_use.py export`.
- **hep-detector**: eight specialization pages in `references/simulation-calibration/` (ECAL, HCAL, RICH, DIRC, TRD, Tracker, TOF, muon detector) with node-binding examples in `assets/simulation-calibration/`; **hep-review**: the calibration domain card (`references/domains/detector.md`).
- **Evidence** (`docs/dev/simulator-calibration/simcal-gates/phase-4.md`): every phase-4 gate item passes (`synthetic` fixtures; the T2 margin `provisional-thresholds`).

## 0.66.1 (2026-11-12)

Patch release; contracts 3.27.0, `CORE_VERSION` 1.13.1 and `adapters/geant4` 0.15.0 unchanged. Ships PRs #391 and #392 (issues #388 and #389): a new hep-detector reference on DIS kinematic reconstruction, `experiment:eic` 0.6.1, and two EIC routing cases that now expect the profile.

- **hep-detector: DIS kinematic reconstruction** (#389). New `skills/hep-detector/references/dis-kinematic-reconstruction.md`: the electron, Jacquet-Blondel, mixed, double-angle, Sigma and e-Sigma estimators of x, y and Q^2 with their formulas (Bassler and Bernardi 1995, checked on exact four-vectors), what each is sensitive to (low and high y, energy scale, forward losses), QED radiation (ISR, FSR, the Sigma + Sigma_e window), the head-on frame for a crossing angle, purity and stability, SIDIS and Breit-frame variables, and learned reconstruction; sources read and Crossref-matched (Bassler and Bernardi 1995 and 1999, the EIC Yellow Report, Arratia et al. 2022), also in the bibliography. Linked from `event-reconstruction.md` (now a registered wiring hub), the hadron-structure hub and `dis-kinematics.md`. `experiment:eic` 0.6.1: a placement row and `facility/interaction-region.md` point to it (no number changed); the eic-profile-routing example output regenerated for the version only.
- **EIC routing cases follow the profile** (#388): `th19-sat-1` (a dipole-model saturation prediction for e-Au at the EIC) binds `experiment:eic`, because its e-Au beam settings come from the profile's facility module, so the behavior harness expects the profile's index to be read instead of no experiment profile; the `eic-facility-1` note no longer says that no number is shipped. `tests/routing/cases.json` regenerated; a live routing run is a separate step.

## 0.66.0 (2026-11-11)

Minor release; contracts 3.27.0 and `adapters/geant4` 0.15.0 unchanged, `CORE_VERSION` 1.13.1. Ships the `experiment:eic` expansion (PR #387): `experiment:eic` 0.3.0 -> 0.6.0 (sourced EIC facility and ePIC detector design values, the EIC configuration checker) and `reference:detector-atlas` 0.3.1.

- **Blinding scanner: a hash is not a printed number** (sci-fix BLINDING-HEX-WORDS, S2; `CORE_VERSION` 1.13.1). `core.blinding.scan_text` (and `audit_blinded_outputs.py scan`) no longer reads a digit run inside a hexadecimal word of 16 or more characters with a letter (a SHA-256 digest, a git commit id) as a number. Before, the 0.66.0 release digest recorded in every artifact's `versions.plugin_release` (`...9082c936a853`) matched a sealed 936.24, and the AMS example's sentinel audit failed. Hexadecimal was already out of scope; shorter hex words, all-digit runs and other words are scanned as before. Evidence in VALIDATION SCIFIX-HEX-WORDS.
- **`experiment:eic` 0.6.0: EIC configuration checker** (profile only). New `profiles/experiments/eic/scripts/check_eic_conventions.py` checks the EIC-specific parts of a measurement-spec or theory-spec: the configuration label and `eic:beams` field format of `beam-configurations.md`, `rapidity_frame` and lab-versus-CM wording, ion normalization (A, Z, per-nucleon energy), polarization and azimuth conventions, `eic:crossing_angle_treatment`, beam values sourced from numeric claims with a `scope.number_kind` (or labelled `user-supplied`, then listed as unresolved), projection labels with `eic:geometry_release`, and facility/experiment scope mixing (nine rule codes; exit 0, 1, 2 or 3 per `core.status`). The removed keys `eic:hadron_beam_direction` and `eic:polarization_sign` are reported as `eic.deprecated_key` (info). With `--profiles-from`, convention keys outside the merged vocabulary are reported as `eic.unknown_key_info`. New capabilities `sourced-design-values` and `eic-conventions-check` (tested); the profile scope no longer says "documentation only"; `software-execution` stays unavailable. The per-number rule in `number_rules.py` no longer treats a number from 1900 to 2099 as a year when a count word follows it (`2000 channels`, `1920 towers`, `sensors`, `SiPMs`, ...), so such counts must be sourced like any other number; dates (`Dec 2024`, `CHEP 2023`, `in 2019`) are still skipped.
- **`experiment:eic` 0.5.0: ePIC detector design values** (profile only). Six new detector modules (`epic-tracking.md`, `epic-pid.md`, `epic-calorimetry.md`, `epic-far-forward-backward.md`, `epic-readout-and-daq.md`, `epic-early-running.md`) and a rewritten `epic-detector-context.md` with a subsystem map. Numbers are ePIC construction parameters only (dimensions, positions, coverage, materials, segmentation, channel counts), from the draft EIC Preliminary Design Report of December 2024 (eic:S16, now read at full text for Chapter 8.3) and from peer-reviewed subsystem papers; the ePIC Early Science Report supplies proposed early-running configurations, labelled `proposal` and never facility values. eic:S06, eic:S07 and eic:S17 are raised to Tier 2 after full-text reading and journal confirmation. Subsystems without a peer-reviewed design paper (backward and forward calorimetry, B0, luminosity monitor and low-Q2 tagger) have `absence_search` claims. Tier 3 proceedings give context claims without numbers. No performance number is quoted.
- **Detector atlas links ePIC and the EIC** (`reference:detector-atlas` 0.3.1): `evidence/links.json` points ePIC and EIC (alias "Electron-Ion Collider") to `experiment:eic`, so an unbound atlas query answers with `see_profile`; a project bound to `experiment:eic` gets the profile's design values first. The `eic-profile-routing` example now runs these queries and its test asserts them.
- **`experiment:eic` 0.4.0: EIC facility design values** (profile only; plugin version unchanged). Modules cite claims in the full form `eic:Cnn`. Every number in a `facility/` or `detector/` module must appear in a cited numeric claim that carries a `scope.number_kind` (`requirement`, `design-target`, `design-value` or `proposal`), checked by `profiles/experiments/eic/scripts/number_rules.py` and the profile tests; derived values are `derived:` lines with the exact plugin command, recomputed by the tests; no number may stand near a performance word. eic:S03 (CDR 2021) and eic:S02 (Yellow Report, Nucl. Phys. A 1026 (2022) 122447) were read at full text; new sources: the EIC interaction-region requirements page, a BNL news page on the project stage, and the 2023 NSAC Long Range Plan. New modules `facility/beam-configurations.md` (configurations, luminosities, derived center-of-mass energies, spec field format) and `facility/interaction-region.md`; numeric facility claims carry atlas blocks (experiment "EIC"). The frozen geometry-case claims (eic:C10 to eic:C37, eic:S10) are unchanged.
- **Convention keys aligned with the core vocabulary** (`experiment:eic` 0.4.0): `eic:hadron_beam_direction` is replaced by `rapidity_frame` and `eic:polarization_sign` by `polarization_convention`; `target_normalization`, `azimuth_convention` and `eic:crossing_angle_treatment` are added. The configuration checker planned for a later release reports either old key as `eic.deprecated_key`.

## 0.65.1 (2026-11-09)

Patch release; contracts 3.27.0, `CORE_VERSION` 1.13.0 and `adapters/geant4` 0.15.0 unchanged.

- **`FTFP_BERT` accepted by g4sim** (PR #382): `contracts/rules/geant4_datasets.json` has an entry for `FTFP_BERT` (EM option 0): G4ENSDFSTATEDATA, G4LEDATA, G4LEVELGAMMADATA (the silent case) and G4PARTICLEXSDATA. `g4sim_run.py` had refused the list although the program builds it, which also left the `ams02-rich-replica` case of the S7 gate record unevaluated. The entry was probed on E2 with `g4sim_run`, not `element_sim`: 10 protons and 10 positrons into a PbWO4 array. A control probe of `FTFP_BERT_EMZ` missed G4LEVELGAMMADATA, which its E5 entry has, so the table comment calls the entries lower bounds. `probe_datasets.py` lists the new case for an E5 rerun.

## 0.65.0 (2026-11-09)

Minor release. g4sim phase S9 (`adapters/geant4` 0.15.0; contracts 3.27.0, `CORE_VERSION` 1.13.0). Conditions and alignment, started on the maintainer's word for studies that need both. Alignment overlay layers (`alignment-overlay/1`): shifts and small rotations of IR placements by mother, template and copy number, applied after expansion so the gap rule and the error bounds judge the misaligned geometry; an applied overlay always gives a new `geometry_id`, a shift of zero included, and a placement the IR does not hold is refused. `g4sim_run.py diff` lists the placements in which two IRs differ, and `--overlay` runs a misaligned geometry.
Condition snapshots (`condition-snapshot/1`): gains, thresholds, dead channels and temperatures per cell, in tables indexed by intervals of validity that may not overlap, looked up by event time in the response layer: `core/simulation/digitize.py` applies them per channel without moving any draw; `g4sim_digi` does not read them.

## 0.64.0 (2026-11-09)

Minor release. g4sim phase S8 (`adapters/geant4` 0.14.0; contracts 3.26.0, `CORE_VERSION` 1.12.0). Scale: check-spec handles 10⁶ touchables within the budget (10⁶ cells in one mother in 94 s): the sibling check uses a spatial hash, so a regular layout costs about one neighbourhood per placement, with its findings unchanged; a shell's wrapper may no longer take an existing template's name. `placement_impl` in the run card builds a placement of a template with no daughters as G4AssemblyVolume imprints, byte-identical to ordinary placements (copy numbers, names and the IR's rotation kept); replica and parameterised are refused (addendum 11.1).
Fast-simulation hooks: a `fast_sim_envelope` requirement (an envelope with no daughters, alone in its own region) and the run card's `physics.fast_sim` (a model of `fast_sim_models.json` and the particles it acts on, never all of them); `simulate` reads back the process on exactly those particles. A model's deposit reaches the scorers, and the track it ends is booked. This plan ships only the hook and two test models: an idle hook keeps every mean deposit within ln 1.005, though it changes about a third of the events, and the absorb model closes exactly. Substitute models are validated by the studies that use them.
`g4sim_digi`, built because the Python response missed the throughput budget: a C++ digitization of scintillation bins (photon numbers, the multinomial over channels, photon times, sensor, electronics) from a `g4sim-digi-job/1` (`core/simulation/digitize.py`, which also runs it in Python), bit-identical with Python at every level of Section 10.2. It meets the budget on the registered workload (0.21 to 0.23 of the transport) but not with a time for every detected photon (about 0.8). GDML import was not needed.

## 0.63.0 (2026-11-08)

Minor release. g4sim phase S7 (`adapters/geant4` 0.13.0; contracts 3.25.0, `CORE_VERSION` 1.11.0). Shapes: cone, sphere_section, polycone and polyhedra (given by apothem), in the expander, the gap rule, GDML and Geant4's read-back. Field maps: g4sim-field-map/1 files read by their SHA-256, interpolated alike in `core/geometry/fieldmap.py` and `g4sim/FieldMap.hh`, and checked against Geant4's field at sample points.
Optics: material properties and surfaces, `optical_scope` kept by KillProcess (a photon entering an out-of-scope volume, by direction across the boundary, or born in one, takes no step there; `optical_steps_outside` counts any that do), the optical photon as its own class in the conservation file. Efficiency maps with the `photon_detected` readout; a validation run needs Cerenkov off. XTR: the transition_radiation requirement, the regular-foil rules and the `g4sim_xtr` constructor; Geant4's XTR adds each TR photon without taking its energy from the parent, so the conservation file books it as a source term (`xtr_created_MeV`).
Kits: barrel_tracker, endcap_disks, trd, cherenkov, shell_veto. Reference cases of Part B 13.4 in `reference:geometry-cases` and the profiles they cite (detector atlas, eic, ams-02); the RICH replica is labelled synthetic. Gate 3 (TR yield against sourced data) is a gap: no qualifying dataset; S7 is partially complete.

## 0.62.0 (2026-11-08)

Minor release. g4sim phase S6 (`adapters/geant4` 0.12.0; contracts 3.24.0, core unchanged). `reference:geometry-cases` 0.1.0, with three cases reconstructed from cited claims and labelled "an approximate reconstruction from the cited claims, not the experiment's geometry": a CMS ECAL barrel crystal (L1), the AMS-02 TOF (L1) and the ePIC ZDC hadronic section (L2), each with a reference independent of Geant4, a tolerance registered before the run, a negative control and a detection limit. Claims added: `reference:detector-atlas` 0.2.0 (CMS ECAL), `experiment:ams-02` 2.1.0 (TOF, from NIM A 623 and NIM A 743), `experiment:eic` 0.2.0 (ZDC, from the ePIC simulation geometry 26.11.0 and public papers). `g4sim_run.py simulate --claims` runs a specification whose values cite claims. The reference profile template accepts reference cases (`cases/`, `coverage.json`) and no longer requires an evidence ledger.

## 0.61.0 (2026-11-07)

Minor release (`adapters/geant4` 0.11.1; contracts and `CORE_VERSION` unchanged). Fixed: simreco gave a digitized strip hit the error sqrt((p - w)^3 / 12 p), which takes the charge-weighted position inside the sharing band to be exact; it now gives the RMS error of the cluster, `StripClusterSigma`, the width `simreco_strip` already used, and `simreco_spec.py`'s check of a digitization finer than the declared resolution uses the same width. On J15's strips (47 and 116 um, sharing 8 um, threshold 0.2) the old width was about 14% too small in the bending plane, and fits with only strip errors gave chi2/ndof 1.20 against 1.00 now. The committed J15 and J16 results are not regenerated, by the maintainer's decision: their 24 reconstructions with tail sources on keep the old width, as their recorded simreco hash shows, and a rerun would give them smaller chi2 and pulls with the same 1/R resolution.

## 0.60.0 (2026-11-07)

Minor release. g4sim phase S5 (`adapters/geant4` 0.11.0; contracts 3.23.0, `CORE_VERSION` 1.10.0). Kits and the design loop: the calorimeter, planes_tracker and tof kits in `skills/hep-detector/assets/g4kits/`, `g4kit.py` (`list`, `derive`) and `geometry-derivation/1`; design candidates carry
`geometry_kind`, `geometry_id` and `geometry_derivation_ref`, `design.py` and `evaluate_design.py` select the mapping by `geometry_mapping(kind)`, and layered-spectrometer keeps its path, its results unchanged. `evaluate_design.py search` runs a kit through `geant4_run.py run-spec`, which takes specification files by path and hash.
A study on the g4sim path reaches F4: `check_geant4_study.py` and `geant4_benchmarks.py` judge D0's four conditions from g4sim records, and `check_geant4_study.py confirm-models` records that two physics lists differ for a particle family. Kit benchmarks against published data, and the protocol's Sections 2, 4 and 5.
Fixed: a field given by a parameter reached the IR as its name, and `g4sim_run` read it as 0 T without a word; `core/geometry` now evaluates it. The geometry_id of a specification written in numbers does not change. `design.py` refuses a study that names no geometry_id, where the comparison could not fail before.
Encoded cellID: an `event_file` scorer naming a readout writes `cell_id`, composed at run time, beside the volume ID and bin; `segment_fields` binds a segmentation's axes to fields, a value that does not fit stops the run, and `core/simulation/hits.py cell_fields` decodes it. A hit row names its scorer, and `simroot` refuses a hit file of the earlier layout. check-spec refuses a readout whose cells collide. `design.py` refuses a record that says `validated-in-scope` while its conditions do not hold, and recomputes a g4sim study's declared hashes from its files.
Gaps, accepted by the maintainer: TOF time resolution, calorimeter transverse shape, hit efficiency, beam-test sampling fraction, tracker residuals against data, longitudinal shape as a weak band.

## 0.59.0 (2026-11-07)

Minor release. g4sim phase S4 (`adapters/geant4` 0.10.0; contracts 3.22.0, `CORE_VERSION` 1.9.0). Random numbers and sampling: Philox4x32-10 with channel and volume streams, Poisson, binomial, multinomial, Gamma, and fsum with
partial-sum merging, in `core/simulation/rng.py` and `g4sim/Philox.hh`. Response: `core/simulation/response.py` with the scintillation formula, `response-pipeline/1`, `efficiency-map/1`, the stage hand-off file, FE4 rewired to it, and `simreco_strip`
registered as `simreco-strip`. Hits: `simulation-hits/1`, `core/simulation/hits.py`, hit output from `g4sim_run`, read by `simroot hits` and reconstructed by `simreco`. Text `external` sources, reference planes and truth keeping; HepMC3 is refused where
it is not installed. A hit's cell is an exact 64-bit volume ID and a segmentation bin. Scorer level `moments`; `request_id` hashes the resolved selection. `PYTHON-LICENSE.txt` ships with `Philox.hh`. The Python response misses its throughput limit on low-energy workloads (`g4sim-performance-budget.md`); the limit stands and `g4sim_digi` remains an S8 conditional. simreco's `StripSigma` is smaller than the true scatter;
it is left unchanged here so that J15 stays as it is, and is to be corrected after S4.

## 0.58.0 (2026-11-07)

Minor release. g4sim phase S3 (`adapters/geant4` 0.9.0; contracts 3.21.0, `CORE_VERSION` 1.8.0). Geometry: `grid`, `ring`, `explicit` (positions or a hashed CSV), `shell`, `clip`, `absent`, `trd`, `tube`, `polygon_prism`, arbitrary rotations
judged by separating axes and true minimum distances, and `core/geometry/segmentation.py`. Run path of new specifications: `g4sim_run.py simulate`, `g4sim/KillProcess.hh`, `separated` accounting, analytic sources and `source-density/1` (`core/simulation/source_density.py`),
volume and boundary scorers, and check-spec rules for PAI, user limits, time cuts and scorers. Plan addendum 11.1: `AddPAIModel` does nothing through the EM constructors of Geant4 11.4.3, so g4sim adds PAI itself, for the region only; an idle fast-simulation
process changes about 1% of histories; `placement_impl` keeps assembly. Synthetic example `examples/zdc-synthetic-ecal`, and `adapters/geant4/assets/xtr_radiators.json`.
Three files are adapted in part from Geant4 library code and say so; the Geant4 Software License ships as `adapters/geant4/assets/GEANT4-LICENSE.txt`.

## 0.57.0 (2026-11-06)

Minor release. g4sim phase S2 (`adapters/geant4` 0.8.0; contracts 3.20.0, `CORE_VERSION` 1.7.0). New `g4sim_run`: legacy mode ports both old observers
and builds the volume tree from the IR's legacy block; `run.mode: geometry-check` builds a new specification with fields set in pre-order and compares the write-back with the
IR. `g4sim_run.py`: check-spec, dataset control, identities and timed run records. `g4sim/Accounting.hh`: termination classes, the unreleased-energy table and `conservation.csv`.
`contracts/rules/geant4_datasets.json`, `extension.geometry`, and `physics.g4sim` read by `check_geant4_study.py`. `geant4_run.py` dispatches by schema, `geant4_verify.py tree`. All 112 recorded runs reproduce bit for bit in legacy mode, on the recorded build and on Linux baselines.

## 0.56.0 (2026-11-05)

Minor release. g4sim phase S1 (adapters: `adapters/geant4` 0.7.0, `adapters/detector-simulation` 0.5.0; contracts 3.19.0,
`CORE_VERSION` 1.6.0). New `core/canonical` and `core/geometry`: canonical/1, exact decimals, params, bitfields, expansion of
`detector-spec/1` into `geometry-ir/1`, the gap rule, the error bound, material budget and GDML export. New schemas and
`contracts/geometry.py`, guarded in protected mode. `core/constants` gains an elemental table (CIAAW 2024, PDG). `adapters/geant4` gains
`g4sim/ProbeV2.hh`, `g4sim_translate.py`, `g4sim_inventory.py` and `g4sim_run.schema.json`. detsim imports from `core/canonical`, with
hashes unchanged. All 112 recorded Geant4 runs reproduce bit for bit in the recorded environment. A contracts bump no longer regenerates
committed outputs (`docs/maintenance.md`).

Also in this release: the macOS test failure in `t28_scale_linear` is fixed (PR #348): the derivation comparison no longer judges wall-clock time, and the ratio limit is unchanged.

## 0.55.0 (2026-11-05)

Minor release: g4sim phase S0 (PR #346) and a release process that no longer regenerates outputs (PR #345). No schema,
contract, adapter or skill behaviour changes: contracts 3.18.0, `CORE_VERSION` 1.5.0, `adapters/geant4` 0.6.0 and
`adapters/detector-simulation` 0.4.0 are unchanged.

- **A release no longer regenerates committed outputs (PR #345).** A version bump needs no reference machine and the
  tests pass on macOS and Linux. A committed output keeps the plugin version that wrote it: `make_artifacts.py --check`
  of six theory profiles and five example tests ignore that version and still compare everything else
  (`tests/_outputs.py`, `docs/maintenance.md`). Outputs are regenerated only when a change alters a committed result.
  Negative controls: `tests/tools/test_outputs_keep_their_version.py`.
- **g4sim plan documents (phase S0).** `docs/dev/geant4-architecture/` gains the task document `g4sim-task.md`, the
  Chinese original of its specification `g4sim-task.zh.md`, the task cards `g4sim-tasks/S0.md` to `S9.md`, their
  registry `g4sim-task-registry.json`, the status file `g4sim-status.json` and the approval packet
  `g4sim-approvals.md`. `geant4-program.md` and `geant4-program.en.md` gain Part 7, a summary of the plan.
- **Dependency links of two examples' records (phase S0).** `examples/geant4-thin-silicon/run.py` gives its three
  negative-control scenario records their run records, and checks them with `dependencies.py`.
  `examples/design-minimal-spectrometer/live.py` writes the run refs of its check records relative to the artifacts
  folder, and `--strip-prefix` repairs an existing `recorded/` without simulating. Both examples were rerun on E2 for
  this change; no number changed.

## 0.54.0 (2026-11-02)

Minor release: detector simulation with Allpix Squared and Garfield++. Contracts 3.18.0 (four sidecar schemas, no
artifact-type change); `CORE_VERSION` 1.5.0 and every skill `description` are unchanged. It ships PR #343: the
optional adapter `adapters/detector-simulation` 0.4.0 (shared layer `demonstrated-on-synthetic-data`; backends
`allpix-squared` and `garfieldpp` `tested-in-declared-environment` on macOS 27.2 arm64 only), the knowledge guides
in hep-detector and hep-computing, and the task ledger under `docs/dev/detector-simulation/`.

- **Knowledge guides for Allpix Squared and Garfield++ (detector-simulation task, WK).** New references
  `skills/hep-detector/references/sensor-and-gas-transport-tools.md` (tool selection and non-applicability,
  charge-sign, empty-event and signal boundaries, Garfield++ gas-table interpolation, extrapolation and
  temperature-pressure behaviour, the AP-BOOT and GF-QUERY task cards, failure classes, limitations) and
  `skills/hep-computing/references/sensor-and-gas-simulation-operations.md` (environment sources, build
  preconditions, the `detsim` command, statuses and troubleshooting); every operational part is marked unverified
  until a backend has run. Entry points through the `detector-simulation.md` and `analysis-workflows.md` hubs; source
  index `docs/dev/detector-simulation/SOURCES.md` and the 20-question set
  `docs/dev/detector-simulation/knowledge-questions.md`.
- Evidence: VALIDATION DETSIM-WK
- **Contracts 3.18.0: four sidecar schemas for the detector-simulation adapter**, none an artifact type:
  `detector_task.json` (detector-task/1), `detector_plan.json` (detector-plan/1), `detsim_completeness.json`
  (detsim-completeness/1) and `detsim_observables.json` (detsim-observables/1, a long table for hep-statistics). No
  artifact type, vocabulary term, rule or capability changes: every 3.17 artifact keeps its outcome. Fixtures,
  theory-profile artifacts, skill templates and the 14 examples carry the new version (examples regenerated with the
  E2 venv; only versions and hashes change).
- **New optional adapter `adapters/detector-simulation` 0.1.0** (owner hep-detector, proposed): `detsim.py`
  `describe`, `check` and `prepare [--digest-only [--replicate N]]` build a content-addressed plan without launching
  anything: a hash-scope check before hashing (no binary floats, integers beyond 2^53-1, non-ASCII or duplicate
  keys, NaN, lone surrogates, absolute paths or `$NAME` references), exact normalized decimal strings (`decimal/1`),
  inputs hashed inside the project, the environment from a validated record, a runner profile per platform
  (`macos-g0` as measured; `linux-g0` unsupported until measured), a rebuild comparison refusing a stale plan with
  `plan-stale` and the mismatched fields, the run digest and `run_id`. Tests use a simulator-free backend under
  `tests/adapters/`.
- Evidence: VALIDATION DETSIM-W3A
- **`adapters/detector-simulation` 0.2.0: execution and commit of the shared layer** (work item W3b). `detsim.py run`
  follows TASK.md 10.2: an allowlisted local file system (`unsupported-fs`), `--plan-digest`, the rebuild comparison,
  required guarantees refused never downgraded (`guarantee-insufficient`), idempotent reuse of `runs/<run_id>/`, a
  `flock` lock per run_id (`incomplete` / `in-progress`), leftovers of dead controllers moved to `.pending/orphans/`
  and reported but never signalled, an input snapshot hash-checked against the plan (`input-changed`), the backend
  launched directly in its own session with exactly the plan's environment, timeout, output budget and interruption
  enforced on its own unreaped process group only, collect and observables, then a durable no-replace commit
  (`renamex_np` / `renameat2`, `F_FULLFSYNC` on macOS) to `runs/<run_id>/` or `failed/<run_id>-<UTC ms>-<nonce>/`
  with a computational-run record naming its sidecars. `inspect` is read-only (state, summary, failed attempts);
  `check --probe` validates and records an environment. The shared layer is `demonstrated-on-synthetic-data`
  (macos-g0 as measured; linux-g0 unsupported until measured); both backends stay `proposed`.
- Evidence: VALIDATION DETSIM-W3B
- **`adapters/detector-simulation` 0.3.0: Garfield++ backend** (work item W4G). Backend `garfieldpp` with capability
  `garfield.gas-table-query` 1.0.0 (`detsim_backend_garfield.py`, a PyROOT query script and its descriptor under
  `assets/garfield/`): electron drift velocity at B = 0 from one 1D gas table; temperature, pressure and interpolation
  settings must equal the table's; out-of-range fields refused `out-of-domain` with the valid range unless
  `allow_outside_validated_range` (then labelled `outside-validated-range`); collect runs checks 1-4 of card GF-QUERY
  with an independent `.gas` parser and a reimplementation of Garfield++'s `Divdif` stencil and extrapolation;
  `check --probe` records a content-based identity and answers `missing-dependency` without ROOT, the libraries or the
  bindings. The query script prints one JSON status and exits 0-3; refusals `table-format`, `extrapolation-undefined`,
  `interpolation-mismatch` and `node-coverage`; observables rows from the pinned example table carry the note
  "example table, pipeline validation only" (an optional row field `note` of detsim-observables/1, contracts 3.18.0, and a
  `note` column in observables.csv). Shared layer: a backend that declares `CHECK_READS_INPUTS` receives the
  hash-checked input files in `check`; a backend's missing-dependency status at run time makes the run failed /
  missing-dependency.
- Evidence: VALIDATION DETSIM-W4G
- **`adapters/detector-simulation` 0.4.0: Allpix Squared backend** (work item W4A). Backend `allpix-squared` with
  capability `allpix.pixel-charge` 1.0.0 (`detsim_backend_allpix.py`, descriptor under `assets/allpix/`): the official
  pixel example rerun with exactly the allowed `-o` overrides (10 events, `multithreading=false`, a random seed; the whole
  command line is whitelisted); collect
  reads the PixelCharge, PixelHit and Event data members through ROOT's stored class layouts (no Allpix library in the
  controller) and checks configuration fidelity, the expected tree set, a hit in every event and detector and the
  detector1 charge plausibility band, that every pixel charge is negative (charge-sign) and that the stored class
  versions are the pinned ones; `compare_summary_files` gives the per-pixel replicate comparison; `check --probe` records a
  content-based identity (versions, dataset hashes and every library the program and its modules resolve). Shared layer: a completeness check `dependency` that failed makes the run `failed` / `missing-dependency`.
- Evidence: VALIDATION DETSIM-W4A
- **detector-simulation: both backends `tested-in-declared-environment`** (work item W5) for exactly the environment
  of the support matrix (`docs/dev/detector-simulation/SUPPORT-MATRIX.md`: macOS 27.2 arm64, Allpix Squared
  `df69a6a4`, Garfield++ `e2e58ea`, ROOT 6.40.04), after a non-author rerun that followed only the guides and a
  native-vs-detsim performance measurement (`PERF.md`: about 0.5-1.2 s overhead per Allpix run, 0.2-0.4 s per
  Garfield++ run; input-copy threshold and foreground rule unchanged). The operations guide now gives the
  environment-root layout and the Garfield++ build record, `--env-root`, the interpreter rule and the inherited ROOT
  variables to clear, a task-file example, node coverage, where results and check results land, how to compare
  replicates and how to verify a run. The shared layer and the adapter stay `demonstrated-on-synthetic-data`.
- Evidence: VALIDATION DETSIM-W5

## 0.53.0 (2026-11-01)

Minor release: event displays. Contracts 3.17.0 and `CORE_VERSION` 1.5.0 are unchanged; the `hep-computing`
description changes (it names event displays and sends paper figures to hep-authoring), every other skill
description is unchanged. It ships PR #340 (event-display references and templates in `hep-computing`) and PR #341
(their routing: six EVD cases, live run 64/68 with no regression).

- **hep-computing: event-display requests route to the skill.** The description names "event displays (Phoenix)"
  and its `Not for` part sends paper figures to hep-authoring (1,022 -> 1,015 characters; space freed by dropping
  "build chains", covered by "CMake builds", "Also small, verified code changes;", and shortening "a quick build or
  code fix" to "a quick fix"); six routing cases (set EVD) pin the phrase and its boundaries with hep-authoring
  (an interactive page is software; a paper figure is not), hep-detector and hep-statistics.
- Evidence: VALIDATION EVENT-DISPLAY-ROUTING
- **hep-computing: event displays as knowledge and templates.** New references `event-displays.md` (rules, decision
  table, eight build steps with done conditions), `event-display-facts.md` (Phoenix, JSROOT, Plotly, ECharts and
  serving facts, each marked run or source) and `event-display-checklist.md`; templates in `assets/event-display/`
  (event and result exporters with sidecars and an oracle, a content-addressed bundle builder and checker, a headless
  browser test, a Vite page), with event selection, a check of every chart against its source result, and refusal
  of error bars that the result does not support. No script, contract, adapter or skill description changes.
- Evidence: VALIDATION EVENT-DISPLAY-TEMPLATES

## 0.52.0 (2026-11-01)

Minor release: cross-platform support. Contracts 3.17.0 and every skill's `description` are unchanged; `CORE_VERSION`
1.5.0 (`core/interpreter_guard.py`, `core/hostcaps.py`). It ships the cross-platform stack (PRs #333-#337: the
interpreter guard in every skill script, macOS and Linux, a Windows minimum, the follow-ups) and PR #338 (the CLI
tests' missing paths, `test_root_cpp_assets` on a broken or vdt-less ROOT, the Windows contract tests). **The
code-release digest changes (the guard block is in 198 scripts): deployments re-pin and requalify
(`docs/deployment-model.md`).** CI now runs `old-python`, four `hostile-paths` legs (required through
`checks-complete`) and `platforms.yml` (macOS and Windows); on `windows-latest` every skill script answers under the
guard and `tests/contracts` passes.

- **Windows contract tests pass.** Isolated mode (`-I`) ignores `PYTHONUTF8`, so every child Python the contract
  checker and the contract tests started on Windows was stopped by the guard: `core.interpreter_guard.child_flags()`
  gives `-X utf8` there (nothing elsewhere). `read_protected` refuses with `source.unsupported_platform` instead of
  raising on a host without POSIX ids (`contracts/revocation.py verify --protected` crashed on Windows). Protected-mode
  tests expect the host's refusal; tests of POSIX-only features (file modes, batch schedulers) skip with `needs `.
- **`check_root_cpp_env.sh` names a vdt include folder ROOT needs but `root-config` omits** (Homebrew ROOT 6.40:
  `RVec.hxx` includes `<vdt/vdtMath.h>`), with the `-I` or `CPATH` fix; `test_root_cpp_assets` uses a ROOT whose
  interpreter works and skips with the reason when ROOT only imports.
- **Tests.** Each CLI missing-input call gets its own missing path (the optional ROOT job runs as root, which may
  create `/nonexistent`); the reconstruction-v12 timing scenario `t28_scale_linear` is retried up to three times
  before it counts as failed.
- **Cross-platform follow-ups.** The tests that failed under a `TMPDIR` named with a space and Chinese characters on
  main pass: the batch-scheduler harness and the batch-partition example test take a plain temporary folder
  (`tests/_platform.plain_tmpdir()`: HTCondor refuses a path with spaces by design, Slurm's golden scripts, `#!`
  lines), and the hardening and diagram shims quote their paths. CI: the relocated run on pull requests uses the
  hostile `TMPDIR` again; `checks-complete` also requires `old-python` and every `hostile-paths` leg (the one gate to
  merge on); the macOS job fails on a failure (the known-differences list is empty).

- **Geant4 programs read a spec naming a non-ASCII path (sci-fix MINIJSON-UNICODE-ESCAPES, S2).** The JSON reader of
  simreco, layered_sim and element_sim (`g4sim/MiniJson.hh`) refused every `\u` escape above 0x7f, which Python's
  `json.dumps` writes for a folder named with Chinese characters, and read a short escape such as `\u12g4` as U+0012.
  It now decodes every code point to UTF-8 (a surrogate pair as one) and refuses a lone surrogate or an escape
  without four hex digits. Only runs that stopped with a parse error change; no result changes.

- **Cross-platform, part 3: Windows minimum.** Where native Windows lacks a capability the code says so instead of
  crashing: `Account.current()` requires POSIX ids, and `establish` turns that into the refusal
  `protected.unsupported_platform` (exit 3, `"status": "refused"`); `run_workflow.py` reports `missing-dependency`
  (`"reason": "unsupported-platform"`, exit 3) before running a step when the host has no process groups (`--dry-run`
  still answers); hep-review's CLI reports `missing-dependency` (exit 3) when controlled reading is unavailable; the
  local executor names the host with `platform.node()`. The two review stores and the AMS paper cache use
  `core.hostcaps.state_dir` (`%LOCALAPPDATA%\hep-research\` on Windows; unchanged on Linux and macOS).
  `.gitattributes` checks every text file out with LF (`.gz`, `.png`, `.root`, `.dat`, `.npz` binary); renormalizing
  changes no file. README: a Windows section (`PYTHONUTF8=1`, what is tested, what needs WSL2) and Tested hosts
  ("Windows: scripts tested in CI only"). No tool contract changes: `charge_confusion_rate` has no exit-3 path (it
  calls no protected guard), so no exit-3 failure state is added. `tools/check_relocation.py` passes `--part`, `--shard`,
  `--jobs` and `--no-cli` to `run_all_checks.py`; CI's `hostile-paths` job is a four-leg matrix (units 1/3-3/3,
  checks) that splits the relocated run, runs the pull-request subset in parallel through a plan of its modules, and
  on main reconciles its three hostile units shards in `hostile-paths-complete`.

- **Cross-platform, part 2: macOS and Linux.** `executor_capabilities.py` and `run_workflow.py` take their host
  answers from `core.hostcaps`; the qualification record and `qualify` output name the modes a host cannot admit
  (`unavailable_modes`: M2 where `/proc` is missing, as on macOS; M3 everywhere), and the workflow-control reference
  says so. G2-dependent tests use `@needs("proc_fs")`. `tools/check_packaging.py` rejects AppleDouble `._` files
  (magic `00 05 16 07`) and accepts a regular file named `._x`. Test command lines built as f-strings quote their
  paths (`test_lineage.py:286` and seven more). CI: `hostile-paths` (space, Chinese characters and symlinks in
  `TMPDIR` and the working directory; a tree with NFD, `.DS_Store` and AppleDouble names) and `old-python` (a real
  3.9 as `python3`: `tools/platform_checks.py old-python`, AC2-AC4 with the root case through sudo) in `tests.yml`;
  shellcheck in `lint`; new `platforms.yml` (macOS units part under `ulimit -n 256`; Windows; not required).

- **Cross-platform, part 1b: the interpreter guard block in every skill script.** `tools/insert_interpreter_guard.py`
  inserted the fixed block into the 198 scripts of `tools/skill_scripts.json` (after the docstring and any
  `from __future__` import; idempotent, a second run changes nothing; a shebang stays first). Under Python 3.9 every
  script now exits 2 with one `hep-research:` line, or switches once to a safe `HEP_RESEARCH_PYTHON`
  (README "Setup requirements"); on 3.13 behaviour is unchanged. `test_python_compat.py` asserts the block's presence,
  place and depth. **The code-release digest changes (198 scripts): deployments must re-pin and requalify
  (`docs/deployment-model.md`).** Committed example outputs and fixtures, including recorded `script_sha256` values,
  are not touched; the per-release regeneration refreshes them (`docs/maintenance.md`).
- **Cross-platform, part 1a: interpreter guard and host capability modules (`CORE_VERSION` 1.5.0).**
  `core/interpreter_guard.py` (standard library, parses and runs on Python 3.9) stops a Python older than 3.13 with
  one stderr line and exit 2, or switches once to `HEP_RESEARCH_PYTHON` when it is an absolute path to an executable
  whose file and folder the account cannot write (not as root, not with `--protected`); on Windows it requires
  UTF-8 mode. `core/hostcaps.py` probes POSIX ids, process groups, `/proc` and WSL; `require()` raises
  `UnsupportedPlatform` with a `missing-dependency` report; `state_dir()` is the per-user state folder (unchanged on
  Linux and macOS). `passthrough_problems` and `bundle.freeze` refuse the two guard variables
  (`bundle.guard_variable`). `tools/skill_scripts.py` writes `tools/skill_scripts.json` (198 skill scripts, 70
  unresolved names listed with their source line); `test_python_compat.py` checks every listed script against Python
  3.9 grammar, and `render_results.py` no longer puts a backslash inside an f-string expression. The guard block is
  not inserted yet (part 1b). Docs: README "Setup requirements" (macOS), the environments reference, the capability
  matrix. Naming vocabulary: `wsl`, `xdg`.

- **`executor_capabilities.py`: G2 is `unsupported`, not `fail`, on a host without `/proc` (macOS).** The runner
  finds a process that left the step's group only through `/proc`, so G2 cannot pass there; qualification now says
  so, and an M2 or M3 admission is refused for an unsupported G2 as before. `test_executor_b2` expects that on such a
  host.
- **`test_geant4_register`: the `G4LEDATA` check compares resolved paths**, so it passes on macOS with `TMPDIR` under
  `/var/folders` (a symlink to `/private/var/folders`); `data_env` keeps the recorded paths.

## 0.51.0 (2026-10-31)

Minor release; contracts 3.17.0, `CORE_VERSION` 1.4.0 and every skill's `description` are unchanged. It ships
PR #328 (Geant4 adapter 0.6.0: register an existing Geant4 installation), PR #329 (reconstruction v12, first part:
method contract and research workflow control, workflow-runner fixes, check definitions, receipts and executor
capabilities) and PR #330 (reconstruction v12, second part: the control-layer helper, stages C1 and C2). The
control layer's rules did **not** pass the S0 spec review (eight rounds); it ships by the maintainer's decision with
three known open defects, listed in every completion report. The outputs that reproduce on Linux were regenerated
there and the rest on E2; the `detector-resolution` PNG and five theory-profile predictions return to their E2 values
(VALIDATION, 0.51.0 release check).

- **`check_geant4_study.py`: a replayed campaign writes the same study record on every machine.** The realization
  profile named by an element_sim spec's provenance entered the input manifest only when its recorded path existed on
  the running machine, so replaying the J15 campaign (`examples/design-minimal-spectrometer/`) away from the machine
  that recorded it silently dropped that entry. A same-named copy next to the spec or in a folder above it (inside the
  study root) now stands in when its sha256 equals the recorded one, and the entry keeps the recorded path. The
  checker's code-identity hash changes, so the `geant4-thin-silicon`, `design-minimal-spectrometer` and
  `design-search-j16` outputs are regenerated on E2; no other value changes.
- **Release regeneration documented** (`docs/maintenance.md`, "Regenerating outputs for a release"): the environment,
  the order (`qed-prediction` before `published-comparison`), the version-only diff rule, a local project-free
  `TMPDIR` for `check_relocation.py`, and the README size statement and manifest order.
- Evidence: VALIDATION RELEASE-FOLLOWUPS-0.50.0
- **Workflow runner: fresh outputs, complete output contract, safe destinations, confirmed termination**
  (reconstruction v12 stage B1; OUT-01, CACHE-01, EXEC-02): `run_workflow.py` refuses absolute, `..` and symlinked
  input, output and stdout paths (exit 2); fails a step whose declared output existed before and was not rewritten
  (an exit-0 command that writes nothing is no longer a success); reruns under `--incremental` when outputs were added
  or removed; runs each step in its own process group with a per-step `timeout_s`, stops and confirms the group on a
  timeout or when the step leaves processes behind, and always writes a run record with `end_status`,
  `termination`, `output_contract` and `artifact_digest` (output hashes only when termination is confirmed). A step's
  optional `check` object is recorded as `extension.check`. Tests: `tests/skills/hep_computing/test_workflow_b1.py`
  (16, each gap with a negative case that failed before the fix and a positive control; BUG-02 with a pinned release
  digest).
- **Reconstruction method contract and research workflow control** (reconstruction v12 stage A1; RULE-01, TIER-01,
  TRANS-01, TASK-01/02, SCI-01..08, PROF-01, FLOW-01): hep-detector's reconstruction pages gain the method contract
  (semantics, conditions as observation context, uncertainty propagation, association versus counting, method
  routing by subsystem, selection bias and exposure, partitioning, representative cases) and iteration loops as
  contract steps; the new hep-computing reference `skills/hep-computing/references/research-workflow-control.md`
  holds the evidence tiers, the trigger matrix, the transition-period task record (no control-layer helper exists
  yet), human decisions and the completion report. Ownership rows added for `reconstruction method routing`
  (hep-detector) and `evidence tiers` / `research task record` (hep-computing). Documentation only; no new runtime.
- **Check definitions** (reconstruction v12 stage A2; VAL-01..VAL-05): new
  `skills/hep-computing/scripts/check_definitions.py` applies the check roles (closure, holdout and method-independent
  confirmation), types (threshold, performance estimate), four-valued results with reasons, the three-region threshold
  rule (a pass capped at inconclusive when the frozen power design was not met; a fail never rescued), the tolerance
  rule for validity checks (tolerance at most the claimed uncertainty; a deviation incompatible with zero becomes a
  systematic), per-bin multiple-testing levels, cross-round error control against a frozen ceiling, and the freeze
  record (closed fields, append-only JSON lines with a digest chain; DEC-03 default). Tests:
  `tests/skills/hep_computing/test_check_definitions.py` (a positive and a negative case for every rule).
- **Receipts, bound check results and executor capabilities** (reconstruction v12 stage B2; CAP-01, VAL-06):
  `run_workflow.py --receipt-dir DIR [--attempt-prefix P]` writes a receipt per executed step (end status,
  termination, outputs with locations and digests, artifact digest, declared inputs, run-record digest, times, wall
  and CPU seconds); a check step's declared identity is validated (A2 fields) and its result counts only when bound to
  the run (check program hash, criteria file, staged target, read list), otherwise the step fails. New
  `skills/hep-computing/scripts/executor_capabilities.py`: G1-G6 qualification by fault injection (G1, G2 pass on
  Linux; G3-G6 unsupported), declarations citing the qualification record, and admission refusing any capability
  without a passing, current qualification. Tests: `tests/skills/hep_computing/test_executor_b2.py`.
- **`run_workflow.py`: step ids are one plain name, and an attempt id is used once** (review of PR #329). A step id
  names its run record and receipt, so an id such as `../../x` or `a/b` is refused before any step runs (exit 2);
  allowed are letters, digits, `_`, `.`, `:` and `-` (not first: `.`, `:`, `-`), at most 128 characters. With
  `--receipt-dir`, a run in which any step's attempt id (`--attempt-prefix` + step id) already has a receipt is
  refused before any step runs (exit 2), and receipts are created exclusively: an earlier attempt's receipt is never
  replaced. Use a new prefix per attempt. Tests: `test_workflow_b1.StepIds`,
  `test_executor_b2.Receipts.test_an_attempt_id_is_used_once`.
- **`run_workflow.py`: outputs are checked for symlinks again after the step** (review of PR #329). A step that made an
  output's parent directory a symlink (e.g. to a folder outside the work folder) had the outside file recorded as its
  output. Every component of each output and stdout path is now checked after the step and the path must resolve
  inside the work folder; otherwise the output is not recorded, the stdout file is not written and the step fails. A
  step that replaces `runs/` by a symlink fails without a run record or receipt. Tests:
  `test_workflow_b1.Destinations.test_a_parent_the_step_turns_into_a_symlink`,
  `test_a_runs_folder_the_step_replaces_with_a_symlink`.
- **`run_workflow.py`: termination waits for the step to end, ignores zombies, records survivors, and sees nested
  runners** (review of PR #329). After a step's main process exits, its other processes get 1 s to end on their
  own, and zombies (ended, cannot write) no longer count, so a child that is just exiting, or an exited child left
  unreaped by an init that never reaps, no longer fails a good step. Processes still running then are stopped and
  fail the step as before (no write after the step's end), and are now named in the record's
  `extension.leftover_processes`; a helper daemon the step starts (ssh ControlPersist master, gpg-agent, a
  compiler-cache server) is such a process: start it before the workflow. The token in `HEP_RUN_WORKFLOW_ATTEMPT` is
  now a colon-separated chain that a nested `run_workflow.py` extends instead of replacing, so the steps of an inner
  runner (each in its own session) are found and stopped with the outer step; before, they escaped while the outer
  record said termination confirmed. Every record carries `extension.termination_scope` (`process-group`,
  `environment-marker`). The G2 qualification gains three cases (a child that left the group, a nested runner's step,
  and a positive control for a child ending just after the step). Tests: `test_workflow_b1.Termination`.
- **Geant4 adapter 0.6.0: any existing Geant4 installation** (`adapters/geant4`). `geant4_build.py register
  (--geant4-config PATH | --prefix DIR) --record OUT.json [--dataset-source auto|env|config] [--skip-dataset NAME]`
  records an installation the adapter did not build (conda-forge, an LCG view, a site build): version, prefix, C++
  standard, features and datasets from `geant4-config`, cross-checked with `Geant4Config.cmake` and
  `Geant4ConfigVersion.cmake`. Each dataset folder comes from its environment variable or the `geant4-config` path,
  with the source reported per dataset; a folder named without the `G4` prefix (conda-forge's `EMLOW8.8`) is accepted
  and reported; a dataset found nowhere, a variable pointing to another dataset or version, an empty folder, a prefix
  without `Geant4Config.cmake` or a version or prefix that disagrees refuses the registration (exit 1, no record).
  The record has the build record's shape with `origin: registered`, tag and commit null and an `unknown` list (source
  commit, build options, the compiler of the build, dataset MD5s), plus the compiler and CMake found and a
  `find_package(Geant4)` probe; `check` re-reads the version, prefix and configuration hashes and re-hashes the
  datasets. Run and example records carry `simulation.geant4.origin` (and `installation_version`); records of source
  builds now carry `origin: built-from-source`. `geant4_run.py build-sim` and `geant4_examples.py build` take
  `--configure-with geant4-config` (new `g4sim/Geant4FromConfig.cmake`: the installation's flags and a run path to its
  library folders, so no `LD_LIBRARY_PATH`/`DYLD_LIBRARY_PATH` is needed) for an installation whose CMake
  configuration cannot be used; `build-sim` with CMake now passes the installation prefix as `CMAKE_PREFIX_PATH` and
  the registered CMake folder (`lib` or `lib64`); the examples of a registered installation need `--source` (a source
  tree whose `G4Version.hh` must match). hep-detector's `check_geant4_study.py label` lists the installations of its
  run records (`geant4_installations`, with a provenance note for a registered one) and `geant4_benchmarks.py` adds the
  installation to `configuration_basis`; the origin is reported, never a gap, and records from before 0.6.0 are
  reported as before. Fixes found on Linux: a relative `--exe` was not found from the run folder; `geant4_run.py`
  listed `z_max` as a default even when `--z-max` was given. Demonstrated on E5 (RHEL 9, GCC 11.5.0, CMake 3.26.5,
  conda-forge Geant4 11.4.3); the adapter stays `demonstrated-on-synthetic-data` (VALIDATION GEANT4-REGISTER). The J14
  example's committed output is regenerated: only the two script hashes of its study records changed.
- **Geant4 adapter 0.6.0 review fixes** (PR #328, `adapters/geant4`). `geant4_build.py check` reads `geant4-config`
  as `register` does (stdout only, a non-zero exit rejected), so a stderr warning (a bash locale warning) no longer
  fails `check` on an installation `register` accepted. `register` refuses a `Geant4Config.cmake` whose dataset
  descriptions cannot be read instead of skipping every dataset cross-check, and accepts `--prefix` on a view (LCG)
  whose `bin/geant4-config` is a symbolic link into the installation: Geant4's script follows its own links, so the
  installation it reports is recorded, with the view as `registration.prefix_given`. `geant4_run.py build-sim` with
  CMake drops a `G4SIM_GEANT4_CONFIG` cached by an earlier `--configure-with geant4-config` build in the same folder
  (the binary was linked through `geant4-config` while reporting `cmake`); `geant4_examples.py build` clears a CMake
  cache made from the other mode's source (`cache_cleared` in `adapter-build.json`) instead of failing every example.
  The adapter stays `demonstrated-on-synthetic-data`.
- Evidence: VALIDATION GEANT4-REGISTER-REVIEW
- **Control-layer helper** (reconstruction v12 stage C1; STATE-01, AUTH-01, ADM-01, CTRL-01, CAP-01, FLOW-01,
  BUDGET-01 accounts; **the control rules did not pass the S0 spec review**, so the helper is not reviewed or
  validated): new `skills/hep-computing/scripts/control_layer.py` (library in `control_layer_support/`) keeps the task
  record as one append-only JSON-lines file with a digest chain, compare-and-set appends, whole-batch validation,
  operation-id idempotency and full verification on every load (DEC-01/08/09/13, approved 2026-10-30); validates the
  closed contract format and applies the strictness order and effective contract (M2/M3 first contract waits for a
  human); admits attempts (identity, consumed inputs and accounts computed by the helper; capabilities compared with
  the mode, so M2/M3 are refused for lack of G5); turns `run_workflow.py` receipts and bound check results into
  adapter facts (unconfirmed termination becomes unknown); writes human decisions only through a guard (refused in an
  agent's shell, explicit confirmation; not an enforcement); derives labels, bound artifacts, achieved tiers and
  histories; publishes per deliverable; and prints the status and the completion report, whose limitations paragraph
  states that the rules did not pass S0. Tests: `tests/skills/hep_computing/test_control_layer_model.py` (the
  reference model's 90 scenarios and 42 mutations against the helper; the same derivation as the model on every
  scenario log and 300 random fact sequences; task-record round trip) and `test_control_layer.py` (task record,
  CLI, adapter, decision guard, report).
- **Control-layer resumption, reconciliation and lease lock** (reconstruction v12 stage C2, implementation part;
  CTRL-01, STATE-01, TASK-03, G5; **the control rules still did not pass the S0 spec review**): `control_layer.py
  resume` prints, from the task log alone, what a new session needs (contract states, deliverables, attempts by
  state, what never to resubmit, pending human items, freezes and exposures, accounts, the lease, next permitted
  actions); `receipt --lost` records a run that left no receipt as termination unknown; `reconcile` takes a receipt
  that proves the outcome of an unknown or abandoned attempt; `cancel` writes C's cancel request; `lock
  acquire|release|status` is a lease with owner and expiry that serializes writers in addition to compare-and-set
  (a live lease of another owner refuses writes except a human decision; an expired one is taken over only after
  every admitted, running or unknown attempt is settled; events recorded in a chained history beside the record;
  under M2/M3 every write holds the lease); `recover` removes a torn, never acknowledged last line. The receipt
  adapter reports wall-clock usage by default under M2/M3. `executor_capabilities.py qualify` now runs a G5
  qualification by fault injection (a writer killed mid-session, a fresh process with only the task log, a torn
  line, a killed lease owner) tied to the SHA-256 of the control-layer files; with it `admit --mode M2` accepts and
  M3 stays refused (G3, G4 unsupported). Tests: `tests/skills/hep_computing/test_control_layer_c2.py`;
  `test_executor_b2.py` now expects G5 to pass (and still refuses M3, a failed G5 and a changed control layer).
- **Control layer: derivation v12.2** (the two defects of S0 round 7 fixed; round 8 reviewed v12.2 and left three
  open defects, listed in every report; N1 did not pass S0 in eight rounds): a newer attempt of a step that produced no usable and current output
  -- failed, cancelled, unknown, abandoned (also when later reconciled) or unattested, with or without outputs --
  now overtakes an older output, which then binds only through a human-approved pin (attempts in flight and reuse do
  not overtake); check attempts that ended without a result are counted as failed check draws per deliverable,
  task-wide, in publish (`failed_check_draws`) and in the completion report, and those that read a confirmation
  sample are listed among the confirmation results ("no result"). The maintainer decided on 2026-10-30 that the
  control layer ships and approved DEC-02 (library + CLI). Tests: the model's 92 scenarios and 44 mutations against
  the helper; the G5 qualification is regenerated for the changed control-layer files.
- **Control layer: three review fixes (PR #330)** (reconstruction v12 C1/C2; the control rules still did not pass
  the S0 spec review). A task-record batch is all-or-nothing: every line carries its batch's size, a batch cut
  short by a crash is refused on load and removed by `recover` back to its start, and an `--op` replay must name one
  whole batch (before, a half batch loaded as acknowledged and a retry replayed only its first facts). New
  `control_layer.py start --attempt` records that execution began (write it right before the run); `cancel` of an
  attempt without a start fact needs `--never-started`, so a running attempt is no longer settled as cancelled and
  its receipt refused. The lease holds a secret: `lock acquire` returns a token once (stored only as a hash);
  renewal, release and every write while a lease is live (always under M2/M3) need `--lease-token`, which replaces
  the self-declared `--owner` on writes; no new lease is acquired while one is live or any attempt is unsettled (a
  release by name followed by an acquire no longer bypasses the takeover rules). The G5 qualification keeps its 14
  cases and adds two for that bypass. Tests: `tests/skills/hep_computing/test_control_layer_review330.py`.

## 0.50.0 (2026-10-30)

Minor release; contracts 3.17.0, `CORE_VERSION` 1.4.0, the adapters, scripts and every skill's `description` are
unchanged. It ships PR #325: hep-detector reconstruction methods by detector family (a new reference, 22 citations and
four routing cases).

hep-detector reconstruction methods by detector family (documentation and routing cases only; contracts, adapters,
scripts and the skill description are unchanged). Scope came from a coverage audit of 19 detector families x 7
reconstruction tasks: 60 of 118 applicable cells were already covered, and all 58 partial or missing cells were
written (46 in the first pass; the 12 first deferred, radio detection, emulsion and fibre linking, cryogenic pileup
and position, in a follow-up); nothing already covered was restated.

- **New reference** `photon-likelihood-reconstruction.md`: the per-channel charge and arrival-time likelihood (unhit
  and saturated channels, first-photon time density), analytic, tabulated and data-driven expected-light models with
  coherent optical systematics, hit cleaning and seeds (reversed-track minima), topology and ring hypotheses, energy
  from light (scintillator non-linearity and non-uniformity, muon energy along a track), per-event errors with pulls,
  the IACT image-template variant, and validation handles. Covers water Cherenkov, liquid scintillator, neutrino
  telescopes and light-pattern positions in dual-phase TPCs.
- **Estimator choice** (`detector-measurement-framework.md`): moment, least-squares, likelihood, template and learned
  estimators with what each needs and how it fails; seeds and local minima, discrete hypotheses, per-event errors,
  fit quality and fixed nuisance parameters.
- **Tracking** (`tracking-and-vertexing.md`): track-finding strategies (combinatorial Kalman filter, Hough/Legendre
  transforms, cellular automaton, graph-based), fitter variants (global and broken-lines fit, deterministic annealing,
  Gaussian sum), propagation in a non-uniform field with the field map as a nuisance parameter, and vertex finding.
- **LArTPC imaging reconstruction and dual-phase positions** (`noble-liquid-neutrino-and-rare-event-detectors.md`):
  view matching and tomographic 3D, `t0`, `dQ/dx` to `dE/dx` with a recombination model, range and multiple-scattering
  momentum, Bragg-peak and shower-start identification; light-pattern `xy` and the field-distortion map.
- **Calorimetry**: shower position (S-curve, logarithmic weighting, depth), direction from layer centroids, shape
  variables for electron-hadron separation, per-event energy errors.
- **IACT**: image cleaning against night-sky background and the choice among moment, template and learned
  reconstruction. **Ground arrays**: station signal scale, saturated and non-triggered stations, muon/electromagnetic
  separation; fluorescence shower-detector plane, time fit, hybrid and stereo geometry, Cherenkov subtraction.
- **Radio, fibre, emulsion and cryogenic reconstruction**: radio air-shower reconstruction (field unfolding, pulse
  finding, energy fluence, wavefront and asymmetric footprint, radiation energy, `X_max` from footprints, per-event
  errors) in `ground-based-detection-arrays.md`; fibre-tracker clustering, ghosts and alignment, and emulsion
  base-track linking, film alignment, scattering momentum and vertex location in
  `gaseous-and-specialized-tracking-technologies.md`; pileup in slow detectors and position from phonons, interleaved
  electrodes and germanium pulse shape in `noble-liquid-neutrino-and-rare-event-detectors.md`.
- Wiring: a SKILL.md Resources row, links from the event-reconstruction, neutrino-telescope and noble-liquid
  references, 22 Crossref-verified bibliography entries, and four routing cases (`dr-reco-1` to `dr-reco-3`,
  `dr-reco-neg`); the principles summary is unchanged (its routing part is at its budget).
- Evidence: VALIDATION DETECTOR-RECONSTRUCTION-METHODS

## 0.49.1 (2026-10-30)

Patch release, documentation only; contracts 3.17.0, `CORE_VERSION` 1.4.0, the adapters and every skill's behaviour are
unchanged.

- **READMEs rewritten** (PR #322): the plugin README and the nine skill READMEs follow one structure (core
  capabilities, triggering conditions, workspace directory architecture, input and output specifications, setup
  requirements, operational constraints, validation, example requests). Stale facts corrected: nine skills (not
  eight), all thirteen registered profiles listed, folder and test-module counts recounted. `SKILL.md` files are
  unchanged, so routing is unchanged.

## 0.49.0 (2026-10-29)

Minor release; contracts 3.17.0, `CORE_VERSION` 1.4.0 and the adapters are unchanged. It removes the retired
cross-artifact check's refusing entry points (PR #319) and ships the hep-authoring follow-ups 2 (PR #320: reply wording
for pending work, the P4b talk-revision pilot, replay scorer 1.2.0, Geant4 tests on paths with spaces).

**Before you upgrade** (details in each entry below):
- `contracts/analysis_check.py` is gone, and `permit.py check-report` and `review_measurement_spec.py --check-bundle` /
  `--check-root` are now ordinary usage errors (exit 2) instead of refusals naming `decision-retire.md`. Use 0.47.x to
  reproduce old analysis bundles or check reports.
- hep-authoring writes a referee reply, response letter or summary of changes once, in the voice that is true when it is
  written; it no longer drafts completed-voice templates for pending work.

**Known issues**: carried over from 0.48.0 (cr-propagation F1 convergence, F2/F3, the live routing run). The reply
drafts known issue of 0.47.0 and 0.48.0 is closed (authoring pilot, VALIDATION AUTHORING-FOLLOWUPS-2).

- **Replies state what is true when written** (G5): a referee reply, response letter or summary of changes gives
  completed changes in past tense with their locator and pending ones in planned voice with a `[VALUE NEEDED: ...]`
  marker; it is written once, without a completed-voice template to fill in later (SKILL.md Workflow step 7,
  `submission-and-peer-review.md`). Authoring pilot: confirmed critical failures 8/9 baseline runs vs 0/9 (VALIDATION
  AUTHORING-FOLLOWUPS-2). Closes the 0.47.0 known issue.
- **Retired cross-artifact check entry points removed** (`docs/dev/cross-artifact-check/decision-retire.md`, as
  decided for the release after 0.48.0): the refusing stub `contracts/analysis_check.py`, `permit.py check-report`
  (refusal `permit.check_report_retired`) and the hidden `review_measurement_spec.py --check-bundle` / `--check-root`
  flags are gone; `check-report` and the two flags are now ordinary usage errors (exit 2). The `context-obligations`
  CI impact group drops the stub's pattern. Reproduce old bundles and reports with 0.47.x.
- Tests: the Geant4 partition tests quote the fixed paths in their `local_partition.py` command templates, and the
  `batch-scheduling.md` example does the same; `check_relocation.py` no longer fails on a plugin path with spaces
  (failing since 0.45.0).

## 0.48.0 (2026-10-29)

Minor release; contracts 3.17.0 (minor), `CORE_VERSION` 1.4.0 and the adapters are unchanged. It retires the
cross-artifact check (PR #315; its rules become review questions that hep-review can take as obligations) and ships the
hep-authoring follow-ups (PR #317: prose examples, a review-talk adaptation template, the drafting-order default).

**Before you upgrade** (details in each entry below):
- The cross-artifact check is gone: `contracts/analysis_check.py`, `permit.py check-report` and
  `review_measurement_spec.py --check-bundle` / `--check-root` exit 2 and name `decision-retire.md`. To reproduce an
  old analysis bundle or check report, use 0.47.x. These refusing entry points are removed in the next minor release.
- Contracts 3.17.0 drops the check's sidecar formats (analysis bundle 2.0.0, check context, check report, semantic lock,
  operator coverage). No artifact type, vocabulary term, envelope field or capability changes, so every 3.16 artifact
  keeps its outcome.

**Known issues**: carried over from 0.47.0 (cr-propagation F1 convergence, F2/F3, the live routing run, reply drafts
for pending work written as completed-voice templates).

- **hep-authoring prose examples** (G8): `skills/hep-authoring/examples/prose/` holds three weak-versus-better examples
  in the Contrast format: a results paragraph (hedges that state a real limitation, significance wording, status
  labels), a review synthesis with a referee handoff and a reply written from the change ledger, and a review talk
  whose good and weak manifests were run through `check_adaptation.py` (reports quoted). Linked from SKILL.md.
- **Review-talk adaptation template** (G7): `audience-adaptation-templates.md` gains a review-talk outline (one claim
  per study, a synthesis claim as the central claim), which template applies when, and how layout numbers avoid
  `unmapped_number` warnings (a `context` statement); test in `test_adaptation.py`.
- The papers guide's drafting order is the measurement-paper default; other paper types start from their backbone in
  `paper-genre-variants.md` (G4, document part).
- **Cross-artifact check retired** (`docs/dev/cross-artifact-check/decision-retire.md`, decided
  2026-10-29). Removed: `contracts/analysis_checks/` (the rules, context, lock and outcome modules),
  `contracts/migrate.py`, the `counting-chain` and `ratio-subset` suites, the operator coverage contract, the schemas
  of the v2 bundle, check context, check report, semantic lock and operator coverage, `permit.py check-report`'s
  implementation and `tools/rename_analysis_check_ids.py`. `contracts/analysis_check.py`, `permit.py check-report` and
  `review_measurement_spec.py --check-bundle` now refuse with the reason; reproduce old bundles and reports with 0.47.x.
  - **Kept:** the rule registry (now every new or changed rule is retired) and its CI impact map; `source_digest.py`
    (moved to `contracts/`); the effect catalog and its check; `custody.py`; `semver.py`; `resolve.py`;
    `validation_record.json`; the capability `measurement:correction-keys-v1`; the v2 bundle digest in attestations.
  - **Review questions:** the rules are kept as questions for reviewers: "Spec against implementation" in
    hep-measurement's review and artifacts, "Ratios of two results" in hep-statistics' combinations; each row is a
    hep-review obligation (`tests/skills/test_review_question_tables.py` checks this against hep-review's obligation
    definition and method cards). hep-review itself is unchanged.
  - **Tests:** the tests of shared code in the checker-named modules are kept under descriptive names
    (`test_contract_baseline_gaps`, `test_profile_loading`, `test_custody`, `test_reader_refusal_blockers`,
    `test_rule_registry`, `test_effect_catalog`, `test_source_digest`, `test_correction_keys_capability`,
    `test_registry_keys_and_semver`, `test_catalog_version_and_retired_rules`); the checker's own tests are removed.
  - **Contracts 3.17.0** (minor): the sidecar formats read only by the check (analysis bundle 2.0.0, check context,
    check report, semantic lock, operator coverage) and the rule suites are removed. No artifact type, vocabulary
    term, envelope field or capability changes, so every 3.16 artifact keeps its outcome; fixtures, theory-profile
    artifacts and examples carry the new version (only version strings and the hashes that cover them changed).

## 0.47.0 (2026-10-29)

Minor release; contracts 3.16.0, `CORE_VERSION` 1.4.0 and the adapters are unchanged. It ships the hep-authoring
improvement task (PR #314): a hep-review handoff with an ownership row, a scientific correction of the hedging
completion criterion, completion criteria for the compact change ledger, and the frozen authoring-pilot tools in the
repository's `evals/`.

**Before you upgrade** (details in each entry below):
- hep-authoring now hands a recorded review of the analysis, fit, derivation or code behind a claim to hep-review;
  manuscript review stays with hep-authoring.
- One scientific correction (S3, HEDGE-DONE-WHEN): a hedge that states a real uncertainty or limitation is no longer
  required to be removed.

**Known issues**: carried over from 0.46.0 (cr-propagation F1 convergence, F2/F3, the live routing run). New: reply
drafts for pending work are often written as completed-voice templates with placeholders; a pilot of a fix found no
difference and the change was withdrawn (VALIDATION AUTHORING-IMPROVE).

- **hep-authoring hands recorded reviews to hep-review** (G10): a Handoffs row for a recorded review of the analysis,
  fit, derivation or code behind a claim; `independent-review.md` and `reviewer-style-assessment.md` say where the
  manuscript review ends; `docs/routing-contract.md` gains a hep-review ownership row, so `check_ownership.py` guards
  the boundary. Five AR routing cases and two one-sentence abstract cases added.
- **Revision Done when covers the compact change ledger** (G5): rows verified or blocked, listed locators inspected,
  response assertions for completed changes only; a recorded hep-review review of a changed result is carried over by
  hep-review.
- **Translating or condensing a paper** is routed from SKILL.md to the existing bilingual rules (G9); no rule moved.
- **sci-fix (S3) HEDGE-DONE-WHEN**: the hedging Done when of `scientific-style.md` no longer demands that every hedge be
  quantified or removed; a hedge that states a real uncertainty or limitation stays (quantified where the number is
  available), as the section itself says (G1).
- `paper-structure.md` no longer repeats the PRL abstract limit; venue limits live in `latex-venue-setup.md` (G2).
- Evidence: VALIDATION AUTHORING-IMPROVE (engineering checks and live routing; a pilot of a reply-wording change found
  no difference and the change was withdrawn).

## 0.46.0 (2026-10-29)

Minor release; contracts 3.16.0, `CORE_VERSION` 1.4.0 and the adapters are unchanged. It ships gate G3 of the
hep-review skill (spec v9, task T08; PR #312): a held-out evaluation, the capability-claim lifecycle, the support
matrix and a regression suite for every published pilot and evaluation score.

**Before you upgrade** (details in each entry below):
- hep-review now carries capability claims in `skills/hep-review/assets/claims.json`. Multi-step statistical reviews
  are **evaluated-scope** (defect detection 71/72, 95% CI 0.925-0.9997; 0/15 false alarms). The single-page pilot claim
  is **needs-reassessment**, because the packet text and the validator changed after its pilots. Nothing else is
  claimed; `skills/hep-review/references/support-matrix.md` lists what is supported, on what evidence.
- T05-T07 (format readers, controlled tool execution, evidence-based carry-over) are not built and are listed as
  unsupported; R3 is unsupported on the measured host.

**Known issues**: carried over from 0.45.0 (cr-propagation F1 convergence, F2/F3, the live routing run).
`tests.adapters.test_cr_propagation.UsineProviderOffline.test_missing_usine_is_a_failed_point` failed once under the
parallel full run and passes on its own and in CI. hep-review reviewers share the session scratch folder, so
"no other evaluations seen" stays advisory.

- **hep-review G3 (T08 evaluation): evaluated-scope for multi-step statistical reviews.** A held-out suite authored by
  Codex (20 instances of 800-2,000 words, two interacting defects each, numerical and convention defects included;
  the gold was held encrypted by the user) was reviewed in 60 R2 trials and graded by Claude and Codex together.
  Defect detection was 71/72 (95% CI 0.925-0.9997), the first measured miss; there were 0/15 false alarms, 6/6 gaps
  kept and 60/60 on the engineering gate (`docs/dev/hep-review/g3-report.md`). New claim
  `hep-review/statistics-multi-step` (evaluated-scope) in `assets/claims.json`; the support matrix, capability
  matrix and skill status are updated, and the regression suite re-scores G3.
- **hep-review: capability claims, support matrix and regression suite (G3 / T08 groundwork).** Claims are now
  objects with a scope, a binding (policy, rubric, gold, suite, case distribution, trial plan), results, limitations
  and a fingerprint (host profile, packet text, validator, reader and hash profiles, model alias and date). They are
  written and checked only through `evaluation.py` (`make_claim`, `transition`, `reassess_if_changed`,
  `check_registry`): upgrades need new gate evidence of the right kind, a changed fingerprint forces
  needs-reassessment, fingerprints are taken at the commit a claim was measured on, and the registry check replays
  every history through the state machine. The single-page pilot claim is therefore needs-reassessment (the packet
  text and validator changed after its pilots). A new CI impact group runs the claim and regression tests when
  claims, the host profile or the evidence change. New
  reference `support-matrix.md`: T05-T07 are not built and listed as unsupported, R3 is unsupported on this host,
  and only Claude Code on macOS is measured. `tests/skills/hep_review/test_regression.py` re-scores every committed
  pilot result from its evidence. The host profile records the g2x fabricated-digest observation.

## 0.45.0 (2026-10-29)

Minor release; contracts 3.16.0 (gating constant `contracts/validate.py` `CONFORMANCE_VERSION_FROM`), `CORE_VERSION`
1.4.0, adapter `cr-propagation` 0.3.0 (providers usine and dragon2 0.3.0, emulator 1.0.0). It closes follow-ups 2-6
of 0.44.0 (decision B1.3): C2UF-1 now passes on the well-conditioned C2UF emulator, which replaces the near-singular
one, so the C2UF emulator is portable and its Linux test skip (A1.21) is gone; modulation conformance is tied to the
provider version; provider versions are bumped with the old records kept as history; USINE's default transport states
its injection variable. It also ships the new skill hep-review (#310, protocol hep-review/1, schema 1.0.0).

**Before you upgrade** (details in each entry below):
- The plugin now has nine skills: hep-review (recorded, tiered review of physics work) is new; manuscript review
  stays with hep-authoring and measurement-design review with hep-measurement.
- A `cr-provider/1` declaration's modulation conformance result must carry `provider_version`, equal to the
  declaration's version; core 1.4.0 refuses a 3.15 declaration with a modulation block until its gate is rerun
  (`tools/provider_registry.py --conformance`).
- The usine and dragon2 providers are now 0.3.0, so provider caches filled at 0.2.0 no longer answer their requests
  (a fresh run, never a stale hit); committed records keep 0.2.0 as the version that produced them.
- `propagation_fit.py` accepts `parameters.<name>.enters_squared`: a failed toy or family-calibration fit retries in
  w = p^2 on [0, max^2]; main fits, profile intervals and posteriors never use it.
- The emulator compares transports with the documented default injection variable normalised, so USINE's explicit
  `DEFAULT_TRANSPORT` is accepted again; any other `spectrum_variable` is refused.

**Known issues**: no F1 fit converges under the noise-aware rule (0.44.0; follow-up 1 needs a decision: a wider-scale
noise probe, a provider printing more digits, or a new pre-declared step rule), so F1-1 stays not met and F3 stays
blocked; the fit-side isotopic modulation path is documented but not implemented; the likely DRAGON2 Ptuskin94/03
enum issue is documented, not reported upstream; GALPROP unavailable; F2, F3 and the live routing run not done.

- **New skill hep-review (protocol hep-review/1, schema 1.0.0; 0.x records labelled experimental).** Recorded, tiered review of physics
  work: review obligations, assurance tiers R0-R3 computed from the records (the R2 floor per obligation), an
  append-only SQLite commit log in the private state directory with head continuity and checkpoints, export/import,
  file submissions read by bytes, and a two-layer report (a byte-reproducible projection plus an attestation) that
  never claims more than its achieved tier. Kernel `contracts/hep_review.py` and schemas
  `contracts/schemas/hep_review_*.json`; skill `skills/hep-review/` (`review.py` CLI). R3 is not reachable on the
  measured host. Skill names now nine (`contracts/skill_names.py`); manuscript review stays with hep-authoring and
  measurement-design review with hep-measurement. Development records: `docs/dev/hep-review/`.
  New pages: `workflow-and-tiers.md` (entry reference), `evidence-and-adjudication.md`, `host-and-trust-boundaries.md`,
  `storage-continuity-and-export.md`, `evaluation-and-claims.md`, and the domain cards `domains/index.md`,
  `domains/statistics.md`, `domains/computing.md`; new script `review.py`.
  Gate G2 passed on three narrow pilots (G2, a held-out follow-up, and a Codex-authored multi-defect suite with
  cross-family grading: 0 content misses in 141 trials; `docs/dev/hep-review/g2*-report.md`), after which the schema
  was frozen at 1.0.0 (validator `1.0.0`; 0.1.0 kept for historical data). The packet now asks reviewers for a
  separately computed SHA-256 or `SHA256: unavailable` (a fabricated digest quarantined a correct review in g2x).
- crprop l1: `propagation_fit.py` gains `parameters.<name>.enters_squared` for a parameter the prediction depends on
  only through its square (B/C on `V_A_kms`; linear axis, provider domain from 0): a toy or family-calibration fit
  that fails in p (not converged, or its first attempt refused as out of the provider domain) spends its remaining
  restarts in w = p^2, from the failed point; the verdict, the 2% toy-failure limit and every tolerance are unchanged,
  fits that converge in p and the main fits keep their numbers, and toy rows record `square_retry`. The C2UF emulator
  study declares it for `V_A_kms`; with it C2UF-1 passes on both the A1.14 and K4's well-conditioned emulator (0 of
  200 failed toys per family, BIG survives, SLIM excluded at p < 0.015), so the C2UF emulator fixture is now K4's
  retraining (`--max-condition 1e10`, the study's new default; self-check drift margin above 3000) and the A1.21 skips
  are removed: a self-check refusal of that fixture fails the tests again (0.43.0/0.44.0 known issue closed). The study
  driver sends the emulator its recorded training transport and asks for the registered USINE version. Diagnosis of
  the K4 toy failures, the method and the numbers: VALIDATION.md CRPROP-L1.
- crprop l2: a modulation conformance result holds only for the provider version it was obtained at (decision B1.3;
  contracts 3.16.0 with the gating constant `validate.CONFORMANCE_VERSION_FROM`, `CORE_VERSION` 1.4.0). The
  cr-provider/1 declaration's `modulation.conformance.result` gains the required `provider_version`;
  `tools/provider_registry.py --conformance` writes it, and core/provider (`check_declaration`, the registry) refuses a
  declaration whose result names another version than the provider's, with the instruction to rerun the gate. Adapter
  `cr-propagation` 0.3.0; providers `usine` and `dragon2` take their own version 0.3.0 (they inherited the adapter's
  0.2.0; both changed behaviour since: F1 point parameters and K2 modulation for usine, K3 source refusals for
  dragon2); `emulator` stays 1.0.0 (the committed E2 model's answers are pinned unchanged). USINE's gate was rerun at
  0.3.0 (2 USINE runs; passed, 4.28e-5 over 390 nodes, identical to the 0.2.0 result). Cache-key migration: the point
  hash includes the provider version, so values cached under 0.2.0 are never served for 0.3.0; the committed C2U,
  C2UF, F1, E1 and E2 records keep 0.2.0 as the record of what produced them (a test recomputes every committed C2U
  and C2UF input hash under 0.2.0 and finds none under 0.3.0), and the F1 example and the C2U study driver now ask
  the registered version. USINE's `DEFAULT_TRANSPORT` and B1's `d1-*` specs state
  `sources.injection[].spectrum_variable` (`kinetic_energy_per_nucleon`, the translator's default): the rendered USINE
  inputs are identical; the emulator models keep their recorded training transport (implicit form) byte for byte, and
  the emulator compares a request's block after dropping a spectrum_variable equal to that default, so it accepts
  both forms (each keeps its own cache key) and still refuses any other variable. Doc slips: the d3_study.py docstring names
  `dragon2_translate.spec_from_transport`; VALIDATION erratum for the K3 block count and the K1 base.

## 0.44.0 (2026-10-29)

Minor release; contracts 3.15.0 (gating constant `contracts/validate.py` `MODULATION_FROM`), `CORE_VERSION` 1.3.0,
adapter `cr-propagation` 0.2.0 unchanged (its version is part of the provider cache keys and of the USINE conformance
record). It fixes the 0.43.0 known issues in the cr-propagation follow-up K1-K4 (decisions B1.1, B1.2): declared and
checked provider-side modulation, a noise-aware convergence rule for noisy providers, DRAGON2's accepted differences
recorded in `adapter.json`, closed translator gaps, and a condition-number bound for GP emulators.

**Before you upgrade** (details in each entry below):
- A `cr-provider/1` declaration whose domain lists `phi_<period>_gv` now needs a `modulation` block with a passing
  conformance result (`tools/provider_registry.py --conformance`); the registry refuses it otherwise. The core runner
  refuses an undeclared top-of-atmosphere prediction and a point with two modulation potentials; from contracts 3.15.0
  a prediction with more than one nonzero `phi_<period>_gv` fails `prediction.modulated_twice`.
- The translators no longer drop or zero what they cannot express: unknown `sources.abundances`, an unsupported
  injection `spectrum_variable` and a USINE gas term without `cm^-3` are refused with a reason. The dragon2 provider
  refuses a harmonized-v1 transport whose sources DRAGON2 cannot express (its default transport states DRAGON2's own).
- `train_emulator.py` bounds every kernel's condition number by default (`--max-condition 1e10`); pass 0 to train as
  before (E2's campaign does).
- `propagation_fit.py` reports an unconverged fit with reason `not-converged` and writes no statistical-result (it
  used to fail with "artifact-invalid"); `optimizer.noise` opts a noisy provider into the noise-aware verdict.

**Known issues**: no F1 fit converges even under the noise-aware rule (EDM 0.010-0.015 against thresholds
0.0017-0.0034 at the pre-registered one-sigma-capped steps; with F1's earlier 0.3-sigma steps SLIM's and
QUAINT-Vc0's EDMs were below the new thresholds, but the rule was fixed before the refits; next step: a wider-scale
noise probe or a provider printing more digits), so F1-1 stays not met; C2UF-1 does not survive a well-conditioned
retrain of the C2UF emulator (SLIM toys stop at the 2% failure threshold), so the committed C2UF emulator and its
Linux skip (A1.21) are kept until the toy fits are made robust at V_A = 0; the USINE conformance result is not tied to
the provider version (rerun the gate when the modulation implementation changes); the fit-side isotopic modulation
path is documented but not implemented; the likely DRAGON2 Ptuskin94/03 enum issue is documented, not reported
upstream; GALPROP unavailable; F2, F3 and the live routing run not done.

- crprop k2: provider-side modulation is a declared, checked exception to "providers never modulate" (decision B1.1;
  contracts 3.15.0 with the gating constant `validate.MODULATION_FROM`, `CORE_VERSION` 1.3.0). The cr-provider/1
  declaration may carry an optional `modulation` block (model `force-field` only, the implementation, the
  `phi_<period>_gv` parameters, each in the domain, and a passing conformance result within a tolerance no looser
  than 1e-3). core/provider refuses a declaration with a `phi_<period>_gv` in its domain but no block, and a block
  without a passing result. The runner refuses a top-of-atmosphere prediction from a provider without the block
  (`invalid-response`, also for a cached result) and a point with two modulation parameters (`invalid-request`).
  New prediction rule `prediction.modulated_twice` (native from 3.15.0, else `--strict`). The conformance gate
  `tools/provider_registry.py --conformance PROVIDER` takes the provider's isotopic LIS and its modulated output from
  the entrypoint hook `isotope_tables`, applies the plugin's force-field tool to the LIS isotope by isotope and
  compares the two. The USINE provider declares the block and passes the gate (largest relative deviation 4.3e-5
  over 390 nodes of 10B, 11B, 12C, 9Be and 10Be, two USINE runs). `propagation_fit.py` takes provider-side modulation
  from the declared block, not from a phi in the domain. It records the declared model and implementation and
  refuses double modulation (`double-modulation`). The fit-side isotopic path stays the documented default; its code
  is deferred. F1's recorded predictions and results are unchanged (checked against the F1 provider cache). Every
  committed artifact keeps its outcome.
- crprop k4: `train_emulator.py` bounds every kernel matrix's condition number through a nugget floor of n x signal /
  (C - 1), `--max-condition C` (default 1e10; 0 = no bound, as before), and records the bound and each component's
  condition number in the model. E2's committed model is unchanged, and its campaign passes `--max-condition 0`. A
  C2UF emulator retrained with the bound passes its holdout (0.0032 sigma) and a new k = 4 confirmation (0.0226 sigma),
  and passes the provider self-check under simulated libm drift (margin over 3000). C2UF-1 on that model stopped at
  the 2% toy-failure limit, so it is not committed, and the A1.21 skip stays (VALIDATION CRPROP-K4).

- crprop k3: the DRAGON2 provider entry of `adapters/cr-propagation/adapter.json` records DRAGON2 as tested with its
  accepted, attributed differences against USINE (decisions A1.11, A1.13): D1-1a item effects (10Be/9Be with decay 13.3%
  / 11.3%, finite gas layer; reacceleration 5.7%, first-order zone conversion; losses 6.1%, Coulomb on HII vs
  ionization-only), D3-1 38-77% at level 1 (decomposed into gas column, helium target, inelastic cross sections, parent
  O/C and injection convention), D3-3 17.0% / 17.7%, the escalation-11 caveats, and the DRAGON2 cd588707
  Ptuskin94/Ptuskin03 enum note (escalation 10; not reported upstream). Translators (escalation 12): harmonized-v1
  states the injection variable (`sources.injection[].spectrum_variable` = `kinetic_energy_per_nucleon`). The USINE
  translator handles `rigidity` (eta_s = eta - 1), `total_energy` and `kinetic_energy_per_nucleon` exactly and records
  the default when the variable is not given. It refuses `sources.abundances` other than the parent list (or
  data-normalised with USINE's own files), where it used to record "not parsed", and refuses a gas density term without
  `cm^-3`, which it used to read as 0. The new `dragon2_translate.py` (used by the provider and the D3 study) refuses a
  per-energy injection, an eta other than 0 and abundances other than DRAGON2's own
  (`dragon2:BaseModel_DRAGONxsec.source.param`). So the `dragon2` provider now refuses a harmonized-v1 transport with
  the reason (provider-error): behaviour change, the dragon2 provider refuses harmonized-v1 transports with sources it
  cannot express; its built-in transport states DRAGON2's own sources, and `dragon2_run.py --from-transport` applies the
  same checks (exit 2). Committed runs keep their outputs: every USINE rendering is unchanged, and the D1 and D3 DRAGON2
  specs were regenerated (sources stated, two notes added; XML and source.param unchanged). The V_A zone wording (r3
  P1's "about sqrt(L/h)" puts V_A off by sqrt(3); V_A,disc = V_A,halo sqrt(L/(3h)), bound (1+lam)/5) is corrected in
  `transport_conventions.py` and `cosmic-ray-phenomenology.md`. VALIDATION has an appended erratum for the CRPROP-B3
  10Be/9Be sign (+1.3%, not -1.3%), and `docs/adapter-authoring.md` has K2's modulation exception. No version bump.
- crprop k1: `propagation_fit.py` gains an opt-in noise-aware convergence rule for providers with numerical noise
  (`optimizer.noise`, measured or declared): the noise floor of -2 ln L at the best fit is measured from the residual
  scatter of a quadratic over a 0.02-sigma stencil and recorded, the difference steps are sized from it, and the fit
  converges when EDM <= max(1e-5, 0.5 sigma_noise) (VALIDATION.md CRPROP-K1). Without it, verdicts and numbers are
  unchanged. A rejected polish now judges the returned point; an unconverged fit reports `not-converged` and writes no
  statistical-result instead of failing with `artifact-invalid`. F1's BIG, SLIM and QUAINT-Vc0 re-judged (548 USINE
  runs): delta and K10 stay in the D9 windows, none converges under the rule (EDM 0.010-0.015 against thresholds
  0.0017-0.0034), so F1-1 stays not met on convergence; attribution in VALIDATION.md.

## 0.43.0 (2026-10-29)

Minor release; contracts 3.14.0 (one minor, the `CV-CRPROP` of the cr-propagation campaign, new rules gated by
`contracts/validate.py` `CRPROP_FROM`), `CORE_VERSION` 1.2.0 (new `core/provider/`), adapter `cr-propagation` 0.2.0.
It ships the cr-propagation r4 campaign (20 of 24 work packages; report in
`docs/dev/cr-propagation/campaign-report.md`): propagation predictions from USINE V3.5, DRAGON2 cd588707 and the
closed-form thin-disc model through one subprocess provider protocol `cr-provider/1`, multi-dataset propagation fits
with object-form degeneracies, toy-calibrated family comparison, and a Gaussian-process emulator provider. The
reproduction of Génolini et al. 2019 is partial, so the capability map is unchanged (propagation global fits stay
outside v1).

**Before you upgrade** (details in each entry below):
- A theory-spec that declares contracts 3.14.0 or later is checked natively by the object-form
  `degenerate_directions` and `transport.diffusion.breaks` rules (new errors `theory.degeneracy_evidence_missing`,
  `theory.degeneracy_range_missing`, `theory.degeneracy_evidence_unknown` and the transport errors); older artifacts
  only under `--strict`. Every committed artifact keeps its outcome.
- Profiles and adapters may declare a `provider` field; `tools/provider_registry.py` lists them. External codes are
  found only through `HEP_USINE_BIN`/`HEP_USINE_DATA` and `HEP_DRAGON2_BIN`/`HEP_DRAGON2_DATA`; USINE (GPL-2.0) is
  never vendored.

**Known issues** (campaign report §8): no F1 fit converges at USINE's 6-digit output noise floor (delta and K10 are
inside the paper's 1-sigma windows; -2 ln L about 83-90 against about 62, attributed); the USINE provider applies solar
modulation itself, against `cr_provider.json`'s "providers never modulate" (recorded in every modulated prediction);
accepted, attributed DRAGON2/USINE differences D1-1a, D3-1 and D3-3, not yet recorded in `adapter.json`; C2UF toy fits
bounded by the emulator's k = 4 domain while validation covered k = 3; `propagation_fit.py` reports unconverged fits as
"artifact-invalid"; translator gaps (escalation 12) and the r3 P1 zone-conversion wording with a likely DRAGON2
Ptuskin94/03 enum issue (escalation 10); `train_emulator.py` lets the GP nugget reach its 1e-12 floor, which gives
near-singular models (the provider now factorizes them with a bounded jitter), and the C2UF emulator fixture is refused
off macOS (its self-check does not reproduce under another libm; its tests skip, A1.21) until it is retrained; GALPROP
unavailable; F2, F3 and the live routing run not done.

- crprop ci: the campaign's regression pins compare platform-robustly (PR #308 CI on Linux, decision A1.20): recomputed
  closed-form, USINE-reader and DRAGON2-port values against committed numbers within relative 1e-12, the E2 emulator's
  pinned responses and hold-out numbers within relative 1e-4 (GP linear algebra); E2-1, E2-2 and every acceptance
  tolerance unchanged. `emulator_provider.py`: a kernel matrix that does not factorize as stored (the C2UF model's is
  near-singular and failed on Linux, so `--declaration` refused) is factorized with a jitter of 1e-14, else 1e-13,
  times its mean diagonal; the self-check accepts ln mean and ln sigma each within max(1e-9, 1e-4 x the stored ln
  sigma) and a refusal names the worst deviations and where. The C2UF model stays refused on platforms whose libm
  differs (simulated drift up to 2.5e-2 x sigma: not portable); the E2 model drifts at most 9e-7 x sigma.
  The C2UF fixture is platform-bound (A1.21): its tests skip on that refusal only; the follow-up is retraining
  with a nugget floor in `train_emulator.py`.
- crprop env: capability probe of the cr-propagation campaign and environment E-crprop registered in VALIDATION.md
  (E2 plus DRAGON2 cd588707 verified by a live rerun); DRAGON2 computational-run and environment manifest under
  `tests/adapters/fixtures/cr_propagation/env/`. USINE and GALPROP absent (no source tarball). No behavior change.
- crprop a2: theory-spec contract extension for cosmic-ray propagation (cr-propagation plan r3 §A2, §5.4; contracts
  `CV-CRPROP` = 3.14.0, unreleased, gated by `contracts/validate.py` `CRPROP_FROM`). New optional
  `extension.transport` block (geometry, diffusion with breaks, reacceleration, convection, losses, decay, gas,
  sources, cross sections, species, family, free) in the canonical parameter names (`D0_cm2_s`, `R0_gv`, `L_kpc`,
  `V_A_kms`, ...); its parameter blocks refuse any other key. `degenerate_directions` items are now a string or an
  object (`combination`, `form`, `exponents`, `valid_range`, `broken_by`, `evidence`); new core vocabulary
  `degeneracy_evidence` (`fisher-screen`, `profile-scan`, `posterior`). An object entry with a combination now counts
  for `theory.degeneracy_missing`; from `CRPROP_FROM` (older artifacts only under `--strict`) an object entry needs its
  evidence and the range where it holds: new errors `theory.degeneracy_evidence_missing`,
  `theory.degeneracy_range_missing`, `theory.degeneracy_evidence_unknown`. String entries keep their meaning, and
  every committed theory-spec keeps its outcome. `covariance_fit.py` `tabulated-grid` reads an object entry as its
  `combination` (same fit as the equivalent string). Fixtures: two positive, four negative. The `CONTRACTS_VERSION`
  bump with its regenerated fixtures, templates, profile artifacts and examples is the separate commit on branch
  `worktree-crprop-a2-bump`.
- crprop a1: new `skills/hep-theory/scripts/transport_conventions.py` converts cosmic-ray diffusion parameters among
  the GALPROP, USINE (K0, K10) and DRAGON2 conventions and the canonical names (`D0_cm2_s`, `R0_gv`, `delta`, `eta`),
  marking each result `exact`, `approximate` with a relative-error bound, or `not-convertible`; it also moves V_A
  between thin-disc and whole-halo reacceleration (approximate), converts per-nucleon and total kinetic energy, and
  maps the legacy names `D0` and `L`. Units from the IAU parsec and Julian year (1 kpc^2/Myr = 3.0172e29 cm^2/s). New
  fixture `tests/adapters/fixtures/cr_propagation/specs/harmonized-v1.json` (r3 §5.5 in the §5.4 transport format);
  usage paragraph in `cosmic-ray-phenomenology.md`. Contracts unchanged.
- crprop c1: provider protocol `cr-provider/1` (cosmic-ray propagation plan r3 §C1, §5.2). New contract schema
  `contracts/schemas/cr_provider.json` (provider declaration, request, response, components; not an artifact type;
  `want` only `lis` and `components`; no new vocabulary) and the optional `provider` field of `profile.json`
  (`contracts/schemas/profile.json`) and `adapter.json`, part of the campaign's unreleased contracts minor
  (CV-CRPROP, 3.14.0, whose version line A2 sets). New core module `core/provider/` (`CORE_VERSION` 1.1.0 → 1.2.0,
  steward hep-computing): `protocol`, `hashing` (point hash, equal to `contracts/recipe_semantics.py`
  `canonical_sha256`), `registry` (the caller passes `--provider-registry`; core never searches), `entrypoint` (every
  provider's `--request/--response`, `--serve` JSON Lines and `--allow-outside-validated-range`), `runner` (subprocess
  calls in batches, cache keyed by the point hash under a caller-given folder, refusals with reasons: out-of-domain,
  unregistered-provider, provider-failed on a crash, ...; a request with a `theory_spec_ref` but no transport block is
  not cached; user-supplied providers labelled `user-supplied`) and
  `conformance` (PRV-1/PRV-2 checks, also a command line). New `tools/provider_registry.py --write PATH` builds the
  registry from the `provider` fields (never committed). First provider: `scripts/provider.py` of the
  `cr-secondary-ratio` theory profile, the closed-form thin-disc B/C with one component per production channel
  (values bin-averaged in ln(E/n) as in the profile, not P2 bin integrals). New tool contract
  `contracts/tool_contracts/solar_modulation_force_field.json` for the force-field script. Tests:
  `tests/core/test_provider.py`, the reusable helper `tests/core/provider_conformance.py` for provider work packages
  (its own test `tests/core/test_provider_conformance_mixin.py`),
  `tests/tools/test_provider_registry.py`, the profile's `tests/test_provider.py`, the `provider` check in
  `tests/adapters/test_adapter_declarations.py` and a force-field contract test; `docs/adapter-authoring.md` gains
  the field row and a provider section.
- crprop b2: `theory:cr-secondary-ratio` gains closed forms of the 1D thin-disc model with constant convection
  (`V_c_kms`) and radioactive decay of secondaries (rate 1/(gamma tau_0), half-lives from `core.constants`
  NUBASE2020, 10Be -> 10B gain kept, fully stripped 7Be stable by a recorded assumption):
  `scripts/convection_decay.py` (with a `solve_bvp` benchmark), SymPy derivation `scripts/derive_convection_decay.py`
  recorded in `derivations/convection-decay-record.md` (`analytic-derivation`; pure-diffusion limits and dimension
  checks), ILLUSTRATIVE isotopic set `models/xs-illustrative-decay.json`, tests `tests/test_convection_decay.py`;
  the profile's tests directory is now a package so it is discoverable from the plugin root. Reacceleration stays
  excluded. Profile version unchanged (0.1.0): the minor bump needs `profiles/registry.json` and the example pins.
- crprop p0: `workflow_check.py diff` lists changed paths with `--no-renames` so a rename cannot hide its source path; regression test added in `docs/dev/cr-propagation/`
- crprop env: USINE V3.5 (gitlab.com/dmaurin/USINE, commit fb53006d, GPL-2.0; decision A1.1) built against ROOT 6.38.04
  and smoke-run for environment E-crprop (`usine -tUSINE`: 42 of 46 reference tests pass, the other 4 differ only in
  time zone, labels or last digits); USINE computational-run and environment manifest under
  `tests/adapters/fixtures/cr_propagation/env/`. No behavior change.
- crprop a3: two-level degeneracy diagnostics. New `skills/hep-statistics/scripts/degeneracy.py`: the Fisher screen
  (eigen-decomposition and flat-direction rule moved unchanged from `covariance_fit.py`, which now calls it) and
  profile-likelihood scans along one parameter, a direction (or each Fisher flat direction) or over a plane, with
  object-form degeneracy entries (`combination`, `form`, `exponents`, `evidence`: `fisher-screen` without `valid_range`,
  `profile-scan` with the `valid_range` where the profile stays within the threshold). `covariance_fit.py fit`
  (tabulated-grid) accepts an optional `degeneracy_scan` block and then adds `degeneracies` and `profile_scans` to each
  fit; without it every output is byte-identical to the base (A3-1 baseline hashes). `degeneracy.py synthetic-curved`
  is a built-in SYNTHETIC study (D0_cm2_s proportional to L_kpc^1.2, exact to 6 kpc, broken above by a spectral tilt):
  the profile scan gives `valid_range.L_kpc` = [2, 6.95]. Tests: `tests/skills/hep_statistics/test_degeneracy.py`.
- crprop a4: cost benchmark of the cr-propagation campaign (r3 §A4): wall time and peak RSS (median of three runs)
  of the closed-form provider of `cr-secondary-ratio` and of DRAGON2 under `harmonized-v1`, and the grid convergence
  of DRAGON2's B/C over 2–1000 GV (spatial and energy grids doubled once; reported, no threshold), in the
  `CRPROP-COST` section of VALIDATION.md. Run records, run specs, provider requests and the convergence script under
  `tests/adapters/fixtures/cr_propagation/cost/`. USINE and GALPROP rows not measured (capability absent). No
  behavior change.

- crprop b1: USINE V3.5 in `adapters/cr-propagation` (adapter 0.2.0): `usine_translate.py` writes a USINE run from
  a transport block (Model2DKisoVc for `cylinder-2d`, Model1DKisoVc for `slab-1d`; diffusion with low breaks,
  thin-disc reacceleration, constant convection, losses, decay; the ILLUSTRATIVE cross sections of
  `theory:cr-secondary-ratio` only), records every item USINE expresses only approximately and refuses the rest, runs
  USINE and records the run; `usine_to_prediction.py` turns USINE's local-flux tables into ratios of bin integrals
  (isotopes summed on the data's axis); `usine_provider.py` serves it as the cr-provider/1 provider `usine` (B/C,
  10Be/9Be, Be/B on E_k/n or rigidity). Seven recorded runs replayed offline, live rerun with `HEP_USINE_LIVE_TEST=1`;
  USINE `tested-in-declared-environment`, adapter still `proposed` (GALPROP). USINE is GPL-2.0 and runs as a separate
  program; no USINE file is committed. The USINE row of the CRPROP-COST table is filled. README package size
  statement updated (about 3800 files, 56.6 MB).
- crprop c2: multi-dataset propagation fit through a `cr-provider/1` provider (cosmic-ray propagation plan r3 §C2,
  closed-form provider and SYNTHETIC data only; the USINE case is C2U). New
  `skills/hep-statistics/scripts/propagation_fit.py fit`: datasets as dataset-records (covariance from their
  components, missing: exit 3), the provider's prediction gated and its bin semantics checked first (a bin-averaged
  ratio is never fitted to data declared as P2 bin integrals; refused, exit 1); component multipliers for production
  norms (P15) and parent abundances (P14), profiled exactly; inelastic and slope nuisances refused without provider
  support; modulation refused for a provider without isotopic LIS; declarative families (those outside the provider
  domain listed as not expressible); `fit_diagnostics` verdicts with `boundary_kkt`, at most 5 restarts; Fisher screen
  and profile scans of `degeneracy.py`, a fit-derived theory-spec with object-form `degenerate_directions`; profile
  intervals; covariance alternatives from `build_covariance.py` lengths (P9); toys (`toy_ensemble`), toy-calibrated
  family delta chi2 and a Metropolis posterior (`bayes_diagnostics`, no interval above R-hat 1.01 or below ESS 400) on
  a validated response model of the provider; loop limits (restart cap, 2% toy failures, 2e5 steps per chain) and
  `--max-evaluations`. New example `examples/propagation-fit/` and section of `core-stats-commands.md`. Tests:
  `tests/skills/hep_statistics/test_propagation_fit.py`.
- crprop b3: USINE V3.5 against the closed forms of `theory:cr-secondary-ratio` under harmonized-v1, with the same
  parents, cross sections, tertiary and ghost settings. B3-1 as frozen fails under harmonized-v1 (2D: B/C up to 2.5%
  off, attributed to radial escape at R = 20 kpc) and is superseded for B3's verdict by B3-1a/b/c (decisions A1.10):
  matched 1D geometry within 4e-4 (B3-1a), the 2D offset reported per bin and attributed (B3-1b), USINE 2D against the
  Fourier-Bessel thin-disc solution within 0.21% (B3-1c, tolerance 0.5%). Level-by-level norm reweighting at +-20% matches full reruns within 9e-6 for all 22 channel cases; slope
  changes need energy-basis responses when energies couple. Channel list with `must_rerun` flags; specifications, nominal
  tables, records, run index and offline tests under `tests/adapters/fixtures/cr_propagation/b3/`. No behavior change.
- crprop e1: training design and bounded active addition with USINE (r3 §E1; optional WP). New
  `tests/adapters/fixtures/cr_propagation/e1/active_addition.py`: Sobol design (N0 = 64, k = 6 for 5 free
  parameters, decision Q9), one USINE computational-run per point through `local_partition.py` and the provider
  runner with cache, and the active-addition loop with its limits (5 rounds, E2 termination criteria, error-plateau
  and min-distance early stops, evaluation cap) on a placeholder emulator that E2 replaces. Committed: design file,
  summaries with per-point hashes and run references; training data stay under `$CRPROP_OUT/e1/`. No behavior change.
- crprop a1r: `transport_conventions.py` corrected and extended from the codes' sources (decision A1.9). The
  `dragon2` diffusion convention is now D0 beta^etaT (rho/DiffRefRig)^delta in rigidity with `D0_1e28` in 1e28 cm^2/s
  and etaT, DiffRefRig free (DRAGON2 cd588707 src/diffusion.cc:150, src/crevolutor.cc:121-122); it was D0 (p/p0)^delta
  with eta = 0. The DRAGON2 row of the convention table in `cosmic-ray-phenomenology.md` follows. New reacceleration
  conversion among `thin-disc`, `whole-halo`, `dragon2-ptuskin94`, `dragon2-ptuskin03` and `usine`: the D_pp
  constants read from the code (DRAGON2 cd588707 Ptuskin94 c = 1 without the 4/3, which its enum gives to Ptuskin03;
  USINE V3.5 c = 4/3) convert exactly; the thin-disc/whole-halo change uses the first-order equivalence
  V_A,disc^2 h = V_A,halo^2 L / 3 derived in the module (not sqrt(L/h)), approximate with the bound (1 + lam)/5 on the
  second-order term, lam = h Gamma L / D, now a required input (`--destruction-escape-ratio`). The `reacceleration`
  subcommand takes `--from`/`--to` (the old `--from-zone`/`--to-zone` still work). Tests: an independent
  finite-difference oracle of the zone weights, round trips within 1e-12.
- crprop b1x: high break and USINE's own inputs (decision A1.7; still the unreleased contracts 3.14.0 with
  `CRPROP_FROM`, no new gate). `extension.transport` gains a high break (`{"kind": "high", "R_break_gv",
  "delta_above", "s"}`), `geometry.local_bubble_radius_kpc` and the source beta exponent `eta` of an injection item;
  from `CRPROP_FROM` (older artifacts only under `--strict`) a half-specified break is refused
  (`theory.transport_break_incomplete`) and a break kind other than low or high too
  (`theory.transport_break_kind_unknown`); every committed theory-spec keeps its outcome (one positive and two
  negative fixtures added). `transport_conventions.py` evaluates the high break (USINE V3.5's shipped K formula).
  `usine_translate.py` translates the high break, the local bubble, the source eta, HII and H2 densities,
  electron-capture decay (`ec_treatment` `laboratory-half-life`) and an explicit energy grid (`--ekn-grid`), and can
  use USINE's own cross-section files and data-normalised abundances (`usine:<path>` names, read in place from
  `HEP_USINE_DATA`, never copied; refused with exit 3 when it is unset); a transport block matching USINE's shipped
  `init.TEST.par` reproduces that example's B/C exactly (recorded run `b1x-init-test`, live test). The translator now
  refuses unknown keys and records every default and every field it does not use; records also hash the committed
  form of their inputs (`committed_form_sha256`, added to the seven B1 records without a rerun). The reader counts
  14C in carbon. A whole-halo V_A is converted with `transport_conventions.py reacceleration` (A1R: sqrt(L/(3h)),
  approximate, bound recorded at the run's largest lam); `b1-slab-all-items` rerun and its results updated.
- crprop d1: DRAGON2 physics items and the provider `dragon2` (cr-propagation r3 §D1, §D1b, folded by r4 §6).
  `adapters/cr-propagation` 0.2.0: `dragon2_run.py` gains a translator from a `transport` block (`--from-transport`,
  `spec_from_transport`) that records every item DRAGON2 cannot express (gas, helium, disc thickness, source
  distribution, inelastic cross sections, V_A zone) and refuses breaks; optional Convection and Reacceleration blocks,
  NUBASE2020 half-lives written into a copy of `isotope_list.dat` (DRAGON2 ships 10Be at 1.51 Myr) and a single
  injection slope. `dragon2_to_prediction.py` gains ratios of bin integrals on ekn or rigidity bins (r3 P2, P3). New
  `dragon2_provider.py` (cr-provider/1, declared in `adapter.json`; not decomposable; runs kept under
  `HEP_DRAGON2_RUN_DIR` when set). Six runs from new `harmonized-v1-<item>.json` files recorded under
  `tests/adapters/fixtures/cr_propagation/dragon2/`. The translator converts V_A with hep-theory's
  `transport_conventions.py reacceleration` (A1R; subprocess) and runs energy losses on Galprop gas, refusing them on
  gas without HII (DRAGON2 cd588707's nuclear Coulomb loss diverges at n_HII = 0). D1-1 (absolute, frozen) fails and is
  superseded by D1-1a/D1-1b (decision A1.9): item effects pass for convection and fail for 10Be/9Be with decay,
  reacceleration and losses (13%, 5.7%, 6.1%), with attribution (VALIDATION CRPROP-D1).
- crprop e2: emulator of USINE B/C with its valid domain and provider (r3 §E2, §E2b; optional WP). New
  `skills/hep-ml/scripts/train_emulator.py`: Gaussian-process emulator of a vector simulator output on a box of
  inputs (principal components, Matern-5/2 GP each, error per prediction, `DomainModel` in the model file, run summary
  for the writer with task surrogate). `write_ml_artifact.py` now copies the task's validation block
  (`extrapolation_policy`, `generative_validation`, `sbi_validation`, `anomaly_validation`, `reweighting_validation`,
  `parameters`, `supervision`), so a surrogate artifact can be written. New cr-provider/1 provider `emulator`
  (`adapters/cr-propagation/assets/emulator_provider.py`, declared in `adapter.json`): reads only the ml-artifact and
  model file, refuses points the `DomainModel` calls sparse or outside, gives the emulator error as uncertainty
  components; `HEP_EMULATOR_ML_ARTIFACT` names another model. Committed model, ml-artifact, hold-out sets and summary
  under `tests/adapters/fixtures/cr_propagation/e2/` (with the driver `emulator_campaign.py`): E2-1, E2-2 and E2-3 met
  on synthetic data (177 USINE evaluations). Tests: `tests/skills/hep_ml/test_train_emulator.py`, E2 classes in
  `tests/adapters/test_cr_propagation.py`.

- crprop c2u: `propagation_fit.py` with the USINE provider (r3 §C2, USINE case). A provider that is not decomposable
  is fitted through one `total` component (multipliers refused); a `transport` block is sent with every request;
  `parameters.<name>.step` sets the difference steps of the Jacobian, Fisher matrix and verdict for a noisy provider
  (a coordinate within one step of a bound is set on it and judged by `boundary_kkt`); response model kind
  `polynomial` (total-degree Chebyshev on a Sobol design, 1 to 6 coordinates); the bin-semantics guard recognises P2
  ratios declared `bin-integrated` or `bin-averaged` with the P2 statement and checks binning conventions on both
  sides; `run_record_keys` (parameter_point keys that record a run, not compared); every evaluation's record and,
  with `computational_runs`, its computational-run resolved with the tool versions; toy seeds in the
  statistical-result, per-toy rows kept, multipliers bounded; a failed family calibration is recorded instead of
  aborting the run. Recorded USINE study and tests (C2U-1, C2U-2 met; C2U-3 not met: response model above tolerance,
  VALIDATION CRPROP-C2U).
- crprop d3: two-level cross-code comparison of DRAGON2 cd588707 and USINE V3.5 (cr-propagation r3 §D3; GALPROP
  unavailable, A1.2). New `tests/adapters/fixtures/cr_propagation/d3/` (study script `d3_study.py`, DRAGON2's own
  inelastic cross sections tabulated with its compiled code, 2 DRAGON2 and 20 USINE recorded runs, `d3-results.json`)
  and `D3CrossCode` / `LiveUsineD3` in `tests/adapters/test_cr_propagation.py`. D3-1 (level 1, 5%) fails at 38-77% and
  is decomposed (gas column, helium target, inelastic cross sections, parent ratio O/C, injection convention); D3-3
  (USINE given DRAGON2's fixed settings) passes within 0.7% on BronfFerr gas and fails for reacceleration (17%,
  first-order zone conversion) and losses on Galprop gas (17.7%, gas geometry), both attributed; D3-2 (level 2, each
  code's defaults) passes with every difference registered as a model alternative (residual 0.4%) (VALIDATION
  CRPROP-D3).
- crprop c2uf: propagation_fit.py sends every dataset's observable in one provider request per point
  (`provider_requests` "per-point", one USINE run per point) and adds response-model layouts "joint" and
  "per-center" for the family calibration; the two-dataset USINE study (B/C and 10Be/9Be with decay on) and its
  record under tests/adapters/fixtures/cr_propagation/c2uf/ (polynomial response models refused). Dispatch 2
  (decision A1.14): emulator_provider.py takes a per-model declaration (observables with output slices, axes, bins,
  the domain from the model's box; `--declaration`), the committed E2 model answered exactly as before (pinned
  responses); propagation_fit.py response_model kind "provider" (toys on the provider itself) and toy fits that use
  the stated steps, bound snapping and a Newton finish; a Gaussian-process emulator of USINE B/C and 10Be/9Be
  (decay on) validated on 40 held-out USINE runs at 0.0038 sigma; C2UF-1 met: BIG survives (p 1.0), SLIM excluded
  (delta chi2 23.9, p < 0.015) with 200 toys each (VALIDATION CRPROP-C2UF).

- crprop f1: reproduction of Génolini et al. 2019 (BIG, SLIM, QUAINT) with USINE on AMS-02 B/C. The USINE provider
  takes the low break (`R_break_gv`, `delta_below`), a data period's force-field potential (`phi_2011_2016_gv`,
  USINE's SolMod0DFF per isotope; recorded departure from "providers never modulate") and a production channel's
  norm, low-energy slope and threshold (`xs_norm_12C_H_11B`, ...; USINE's fit-mode transformation on a run-time copy
  of the channel, never committed); a point that moves `delta` keeps each high break's Deltabreak. The translator adds
  `--phi`, `--production-modifiers` and `pure:<isotopes>` in data-normalised abundances; the reader reads modulated
  tables with a phi check. `propagation_fit.py`: parameter priors, periods accepted when the provider's domain has
  `phi_<period>_gv`, optional Newton polish before the verdict. New example `examples/bc-usine-reproduction`. Outcome
  (VALIDATION CRPROP-F1): F1-1 not met on convergence only (delta and K10 in window for BIG, SLIM and the declared
  variant QUAINT-Vc0, V_c on its bound by boundary_kkt; no fit_diagnostics verdict at USINE's 6-digit noise floor),
  F1-2 met. `usine_translate.py --usine-tolerance` sets USINE's EPS_ITERCONV, EPS_INTEGR, EPS_NORMDATA (defaults
  unchanged; tighter values change no output digit). `adapters/cr-propagation/adapter.json` provider domain widened
  (decision A1.16).
- crprop RC: campaign summary in `docs/dev/cr-propagation/campaign-report.md` (20 of 24 work packages merged with a
  verifier PASS; D2 unavailable, F2 and F3 skipped; F1 a partial reproduction, so no v1 change; known issues listed
  there) and the pull-request draft `docs/dev/cr-propagation/pr-draft.md`. Documentation only.

## 0.42.0 (2026-10-26)

Minor release; contracts 3.13.0, `CORE_VERSION` 1.1.0 and geant4 adapter 0.5.0 unchanged. It ships semantic naming
governance (#303-#306): one data model, rule registry, engine, disposition rule, procedure and report for every
naming surface N1-N17, with an extractor for each surface in its owner skill, cross-surface checks (shape histograms
a nuisance derives, label references, BibTeX citations), glossary identifiers, and the plugin's own naming gate.

**Before you upgrade** (details in each entry below):
- Stanza item 6 in every `SKILL.md` now asks agents to name what they add or change for what it holds, per the
  semantic naming charter (`skills/hep-computing/references/semantic-naming.md`), and never to rename an external
  (C4) name.
- `hep-research.project.json` schema 1.3.0 adds an optional `naming` block (`strict`, `glossary`, `waivers`); a
  config that declares 1.3.0 needs this plugin version.
- The eight "(moved)" pointers of the hep-detector front-end page are gone: links to their old anchors now need the
  new pages `front-end-waveform-processing.md` and `front-end-calibration.md`.
- `run_all_checks` runs two new checks, `naming_registry` and the naming gate `naming`.

- Semantic naming governance, phases P1 and P2 of the semantic naming spec v4.2 (phases one release later than the
  spec, since 0.41.0 shipped without it). Every naming surface (N1-N17) shares one data model, rule registry, engine,
  disposition rule, procedure and report; a surface brings an extractor and its rule data.
  - New charter page `skills/hep-computing/references/semantic-naming.md` (precedence, principles, contract levels
    C0-C4, the ten predicates, tokenizer, vocabulary chain, waivers, disposition and severity, the nine-step
    procedure, the naming table and change sets, surface index). hep-computing's **Owns:** line adds semantic naming;
    a Resources row and a `docs/routing-contract.md` ownership row (`semantic naming`) route to it.
  - New `core/naming/` (steward hep-computing): model, tokenizer, vocabulary chain, predicates, engine; default
    vocabulary and forbidden table in `core/naming/data/`. New `core/terminology/` (steward hep-authoring) holds
    `load_glossary`, moved unchanged; `communication_lib/terminology.py` re-exports it and `check_terminology` is
    unchanged.
  - New `contracts/naming_check.py` (`check`, `annotate-template`, `validate`, `validate-change-set`, `surfaces`) with
    the `audit_report` outer shape and exit codes 0/1/3/2; new `contracts/naming_registry.py` (`check`, `sections`);
    registries `contracts/naming/surfaces.json` (17 surfaces) and `contracts/naming/rules.json` (13 rules); schemas
    `naming_inventory.json`, `naming_annotations.json`, `naming_report.json`, `naming_change_set.json`,
    `naming_rule_registry.json`, `naming_surfaces.json`.
  - New script `skills/hep-computing/scripts/extract_names.py` for N1 (Python identifiers), N2 (files and folders),
    N5 (CLI flags, environment variables, configuration keys) and N16 (plugin vocabulary), with owner sections
    (anchors `naming-n1`, `naming-n2`, `naming-n5`, `naming-n16`) in `python-balanced-design-guidelines.md`,
    `analysis-data-pipelines.md`, `environments-and-containers.md` and `engineering-playbook.md`; their kinds tables
    are generated from the registry.
  - The plugin's own gate `tools/check_naming.py` (N1, N5, N16, deterministic rules) runs in `run_all_checks` with
    `contracts/naming_registry.py check`; the 1042 findings that predate it are listed in
    `tools/naming_known_gaps.json`, which only shrinks.
  - Project config schema 1.3.0: an optional `naming` block (`strict`, `glossary`, `waivers` with explicit entity ids);
    `contracts/project.py --preflight` prints it. A 1.3.0 config needs this plugin version.
  - Context-resolution stanza item 6 (all eight `SKILL.md`): name what you add or change for what it holds, in the
    project's terms, per the charter; never rename an external (C4) name. The spec's longer wording put the
    hep-statistics quick load at 25,656 B, over the 25,600 B limit (spec Q2); the shorter sentence measures 25,597 B.

- Semantic naming phases P3 to P5: every surface N1-N17 now has an extractor and an owner section.
  - New shared extractor module `core/naming/extract.py` (file walk, text and path mention indexes, coverage, git
    change marking, read-only artifact reading, the common command line); hep-computing's extractor uses it.
  - `skills/hep-computing/scripts/extract_names.py` adds N3 (objects inside ROOT files, uproot or else PyROOT; Up/Down
    histograms are `shape_histogram`), N4 (TTree branches, RNTuple fields, Parquet columns with pyarrow, RDataFrame
    `Define`/`Redefine`/`Alias` columns; `--external PATH` marks official ntuples) and N6 (Snakemake rules and logs,
    Slurm and HTCondor job names and log patterns, `run_workflow.py` steps, partition chunks).
  - New scripts `extract_names.py` in hep-measurement (N7 samples, datasets, run ranges; N8 selections and regions;
    N9 variations), hep-statistics (N10 from Combine datacards, pyhf workspaces and statistical-result artifacts),
    hep-detector (N11 conditions tags, external, and response outputs), hep-ml (N12 models, features, checkpoints),
    hep-theory (N13 parameters and scheme labels), hep-authoring (N14 labels, label references, macros, figure and
    table files; N15 BibTeX keys with their DOI or arXiv id) and hep-citations (N17 literature record ids, external).
  - Owner sections with generated kinds tables (anchors `naming-n3`, `naming-n4`, `naming-n6` to `naming-n15`,
    `naming-n17`) in `root-usage-patterns.md`, `python-hep-coding-patterns.md`, `batch-scheduling.md`,
    `analysis-design.md`, `systematics.md`, `nuisance-modeling.md`, `calibration-and-alignment.md`,
    `reproducibility.md`, `regularization-and-schemes.md`, `latex-mechanics-and-tooling.md`,
    `citations-and-bibliography.md` and `citation-verification.md`; the charter's surface index links them all.
  - Cross-surface names: an entity may list `targets` (names it refers to; `derived` when built from its own name).
    A shape nuisance derives `<process>_<nuisance>Up`/`Down` on N3 through the datacard's shapes lines, and a process
    its nominal template: `naming.n10.shape-pairing` finds a missing variation with the N3 inventory (unverified
    without it), and `validate-change-set` needs the N3 inventory and a replacement for every derived histogram when
    a nuisance is renamed. A `\ref` to a label no file declares, or an included file that does not exist, fails
    `naming.common.reference`.
  - Correlation inventory (spec Q1, provisional): `check --declaration` also takes a measurement-spec, read from its
    systematics ledger (`correlation_key`, `era_correlation`, optional `nuisance_names`) by
    `core/naming/declarations.py`; members may be bare names.
  - Cross-surface vocabulary (P4): `naming.cross.glossary-identifier` checks every surface against the glossary's
    `identifiers`; the engine fills `meaning.concept_id` from the glossary.
  - Rules: 20 (new `naming.n4.block-member`, `naming.n10.name-format`, `naming.n10.shape-pairing`,
    `naming.n14.label-prefix`, `naming.n15.duplicate-record` (one DOI under two keys, the only N15 rename),
    `naming.n17.identifier-format`, `naming.cross.glossary-identifier`); the common rules cover the new surfaces.
    Uniqueness compares declarations of one kind (a label and a reference to it are not duplicates).
  - Schema `naming_inventory.json`: optional entity `targets`. `tools/optional_modules.json` runs the N3/N4 tests
    in the uproot jobs; without uproot they skip.

- Semantic naming, fixes from the re-review of the spec's third round (R869ec87b88, round 2):
  - `extract_names.py --changed` alone compares against the merge base of `HEAD` and the main branch; an explicit
    revision that already holds commits of this branch (their names would look unchanged) makes the check report
    every name, and an inventory without change marks (or with such a revision) leaves its unchanged names'
    `semantic` review unverified, so the check cannot pass on a hidden change. The table names the revision compared
    against. A `--root` below a project root is refused (narrow with `--scope`).
  - Change sets: the proposed name is judged (not forbidden, in the kind's format, not another entity's name: on N10
    anywhere, on N15 only the duplicate's); a `dedup-only` change set needs a uniqueness `trigger`; a C3 approval
    names the approved `proposed`; an N10 rename needs the N3 inventory from the registry (`references_to` with
    `derived`), even when the inventory lists no targets.
  - Correctness rules (uniqueness, reference, the N15 duplicate, the glossary identifier) are never waivable, and the
    registry checker refuses a waivable one; a waiver without `@line` covers a name declared once only; an
    annotation resolves a near-duplicate only at high confidence; a missing inventory a rule needs is `unsupported`
    (it was `unverified`); unreadable inputs (`skipped_inputs`) make the surface `unsupported`; `naming.inputs`
    records the sha256 of every `core/naming/data` file.
  - `tools/check_naming.py`: the baseline may grow only for a rule new since `--base` (default `origin/main`;
    skipped with a note when absent, as in a shallow clone).

- hep-detector front-end page: the eight "(moved)" section pointers left by the 0.41.0 split are removed, as recorded
  (`remove_in` 0.42.0). The sections are in `front-end-waveform-processing.md` (sampled waveforms, pileup,
  photosensors, LAr TPC, digital pulse processing, pulse-shape discrimination) and `front-end-calibration.md`
  (calibration and simulation of the electronics); the page's introduction links both. Their records are gone from
  `pointers` in `tools/wiring_known_gaps.json`.

## 0.41.0 (2026-10-26)

Minor release; contracts 3.13.0, `CORE_VERSION` 1.1.0 and geant4 adapter 0.5.0 unchanged. It ships the front-end
electronics work for reconstruction, simulation and calibration (#294-#300): five new `frontend_response.py`
subcommands, then a table signal model, a measured noise covariance, batch S-curve fits and the simreco
`noise-digitization` numbers; the front-end reference page split in three; and a simulated thin-silicon spectrum.

**Before you upgrade** (details in each entry below):
- The front-end page's sections on sampled waveforms, pileup, photosensors, LAr TPC, digital pulse processing and
  pulse-shape discrimination are now in `front-end-waveform-processing.md`, and its calibration and simulation
  sections in `front-end-calibration.md`. Links to their old anchors reach a "(moved)" pointer until 0.42.0.
- `frontend_response.py`: an input error whose message contains "JSON" now exits 2 (`invalid-input`); it exited 1
  before. A non-finite result still exits 1.
- sci-fix FRONTEND-INJECTION-GAIN (S3): the calibration chain no longer takes the charge-injection gain for the
  signal gain.

hep-detector front-end electronics for reconstruction, simulation and calibration (VALIDATION FRONTEND-RECO-SIM). No contracts,
`core/` or adapter version change; `frontend_response.py` now imports `core.stats._linalg.solve`.

- `frontend_response.py` gains five subcommands (tool contract `frontend_response.json`: 15 operations):
  `optimal-filter` (weights and variance of a sampled CR-(RC)^n pulse with exponentially correlated electronic noise
  and Campbell pileup noise, against the uncorrelated template and the largest sample; `--constraints phase` and/or
  `baseline` by Lagrange multipliers; the relative bias from phase errors; the gain on a constant baseline offset; the
  linearized errors of a joint amplitude and time fit), `hit-efficiency` (efficiency of a Landau or Gaussian signal
  with a charge fraction, noise and a Gaussian threshold spread, and the noise occupancy per sample and per window,
  channel-averaged in closed form; the operating window for an efficiency and an occupancy target; Landau from
  Nolan's integral for the stable law alpha = 1, beta = 1, scale pi/2), and `waveform-toy` (a seeded synthetic
  sampled readout with AR(1) noise, Poisson pileup, phase jitter and an ADC, reconstructed by four estimators, with
  closure z-scores against the analytic prediction; `status_label` synthetic), `s-curve` (binomial
  maximum-likelihood fit of a threshold scan with inverse-Fisher errors and the deviance, or the expected errors of a
  scan design) and `threshold-trim` (dispersion left by a trim DAC: uniform residual inside the range, the excess
  beyond it, DAC nonlinearity).
- `front-end-electronics-and-signal-processing.md`: continuous versus sampled noise occupancy and the threshold-spread
  average; efficiency with a fluctuating signal and the operating window (worked example); constrained optimal
  filters, the baseline gain, time from samples, the waveform toy; ToT inversion; bandwidth and rise time; digital
  pulse processing for spectroscopy; pulse-shape discrimination; the electronics calibration rewritten as an ordered
  chain (robust pedestals and the noise covariance, binomial S-curve fits and scan
  design, trim residual, templates and weights, calibration closure in simulation); new misconceptions and
  deliverables. The worked
  optimal-filter and phase-error numbers already on the page are now reproduced by the tool and pinned by tests.
- New reference `readout-digitization-and-overlay.md` (linked from `detector-simulation.md` and the front-end page):
  a nine-step digitization recipe, overlay and premixing rules (no noise counted twice, the sum before the
  nonlinearities, sub-threshold content lost by a suppressed overlay, same period, pileup counted once) and the
  closure checks that validate a digitization. Cross-links from `event-reconstruction.md` and
  `tracking-and-vertexing.md`; bibliography adds Jordanov and Knoll (1994) and Nolan (1997).
- Tests: `tests/skills/hep_detector/test_frontend_waveforms.py` (33 tests); `FrontendResponseContractTests` cover
  the five new operations.
- Sources: the constrained optimal filter cites the ATLAS liquid-argon paper arXiv:0709.1094, the overlay rules the
  HSF detector-simulation white paper arXiv:1803.04165 (bibliography entries added).
- **The charge-injection gain is not the signal gain (sci-fix FRONTEND-INJECTION-GAIN, S3).** The front-end page's
  calibration chain treated the gain from charge injection as the gain for sensor signals. An injected pulse has no
  collection time (so no ballistic deficit) and sometimes no sensor capacitance, so the two differ; the page now says
  to cross-check with a source or minimum-ionizing particles and lists the misconception. Sources: arXiv:1306.6756v2
  sec. II-C and arXiv:0912.2642v4 sec. 3.1.2, eq. 5 (the physics-to-calibration pulse ratio `M_phys/M_cali`), both
  read in full text; regression test `InjectionGainGuidance` in `test_frontend_waveforms.py`. Committed apart from
  the `feat:` calibration commit (maintainer decision D-C4).
- Developer document `docs/dev/frontend-electronics/frontend-reco-sim-calibration.md` (English, task format, passes
  `lint_task.py`): the evaluation, the completed work, and stages FE0-FE5 with isolated-worktree execution,
  acceptance criteria and open decisions.
- **Fixed: `frontend_response.py` exit code of an input error that names JSON.** The CLI serialized the result inside
  the input-error handler and took any `ValueError` whose message contained "JSON" for a non-finite result, so such an
  input error exited 1 (`failed`) instead of 2 (`invalid-input`). The result is now serialized after the input checks;
  a non-finite result still exits 1. Tests: `CommandLine.test_input_error_naming_json_exits_2` and
  `test_non_finite_result_exits_1` in `test_frontend_waveforms.py`. The bug is in 0.40.0 too; no input of 0.40.0 is
  known to reach it.

hep-detector front-end FE1: a tabulated signal for `hit-efficiency` (VALIDATION FRONTEND-FE1).

- `hit-efficiency --signal-model table --spectrum FILE`: a measured or simulated charge spectrum from CSV (`charge,density`
  or `charge,count`), for the low-side tail that a Landau model makes too thin. A density is linear between its points
  (trapezoid-integrated CDF), counts are bins with edges at the midpoints; the CDF is normalized over the table and is
  0 below and 1 above it; `--signal-fraction` scales the charge axis. `validity` flags thresholds outside the table and
  a table that ends above 1e-3 of its peak (its missing tail would raise every inefficiency). Every file problem is
  invalid input (exit 2, JSON), never a traceback. Tool contract: `spectrum` input (kind path); `frontend_response.py`
  is now in `MISSING_FILE_ARGS` of `tests/skills/test_cli_robustness.py`.
- Front-end page: one sentence on using the table for the low-side tail. Tests: `HitEfficiencyTable` (6 tests).

hep-detector front-end FE2: a measured noise covariance for `optimal-filter` and `waveform-toy` (VALIDATION
FRONTEND-FE2).

- `--noise-covariance FILE` (`{"covariance": [[...]]}`, one row per sample, units of the per-sample noise sigma
  squared; not with `--rho`) on both subcommands, read by one function: weights and predictions use the matrix plus
  the Campbell pileup term, and `waveform-toy` draws the noise as `L z` (Cholesky). A matrix that is not square of the
  sample count, finite, symmetric and positive definite is refused, never repaired (exit 2). New outputs `noise_model`
  (`ar1` or `measured`) and `noise_covariance_sha256` (SHA-256 of the compact JSON of the matrix as floats). With
  `--rho` the outputs are unchanged; a rho^|i-j| file gives the `--rho` numbers to 1e-12 (its Cholesky factor is the
  AR(1) recursion). Tests: `MeasuredNoiseCovariance` (5 tests).

hep-detector front-end FE3: batch S-curve fits (VALIDATION FRONTEND-FE3).

- `s-curve --scan-file FILE` (CSV `channel,charge,injections,hits`; not with `--charges`, `--injections`, `--hits` or
  `--design-*`): each channel is fitted as in the single fit. A channel whose fit raises goes to `failed_channels`;
  one that did not converge, has fewer than 2 points between 5 % and 95 % or p < 1e-3 goes to `excluded_channels`.
  The summary of the included channels gives the mean threshold, `threshold_sd`, `threshold_mad_sigma` (1.4826 MAD),
  `threshold_dispersion_corrected` = sqrt(max(0, sd^2 - mean sigma_T^2)) (0 with a `validity` note when the spread is
  not above the fit error) and the median noise, plus the count of fitted channels with p < 1e-3. `validity` warns
  when more than 5 % of the channels are excluded or failed; `note` says where the corrected dispersion goes
  (`threshold-trim --spread` before trim, `hit-efficiency --threshold-dispersion` after). File errors exit 2.
- Tests: `SCurveBatch` (6 tests, 60 Monte Carlo batches of 200 channels).

hep-detector front-end FE4: `hit-efficiency` fills simreco's `noise-digitization` (VALIDATION FRONTEND-FE4;
maintainer decision D-FE4: new options only).

- `hit-efficiency --simreco-channels N [--simreco-sides 1|2]` (one threshold, with `--peaking` and `--window`, signal
  fraction 1) also prints `simreco_noise_digitization` with the keys of the reco spec's tail source: `threshold` =
  threshold / reference signal (Landau MPV, Gaussian mean or table peak), `efficiency` = channel efficiency ** sides,
  `noise_hits_per_plane` = (occupancy upper bound x N) ** sides; and `simreco_derivation`. `--threshold-enc K` gives
  the one threshold in noise sigmas (K x `--noise`). Without the new options the output is byte for byte unchanged;
  the Geant4 adapter, simreco and its defaults, and the J15 and J16 records are not touched (adapter 0.5.0).
- Front-end page and Geant4 study protocol: one sentence each. Tool contract: inputs `threshold_enc`,
  `simreco_channels`, `simreco_sides`. Tests: `SimrecoBlock` (6 tests).

hep-detector front-end FE5: the front-end reference page split in three (VALIDATION FRONTEND-FE5; maintainer decision
D-FE5: two new pages).

- Moved without a content change: amplitude and time from sampled waveforms, pileup of pulses, photosensor readout,
  LAr TPC signal processing, digital pulse processing and pulse-shape discrimination to the new
  `skills/hep-detector/references/front-end-waveform-processing.md`; calibration and simulation of the electronics to
  the new `skills/hep-detector/references/front-end-calibration.md`. `front-end-electronics-and-signal-processing.md`
  goes from 40,480 to 24,202 bytes, under the 24,576-byte warning line, and keeps a "(moved)" pointer for each section until
  0.42.0 (recorded under `pointers` in `tools/wiring_known_gaps.json`); it is registered there as a hep-detector hub.
  Links into the moved sections, the `InjectionGainGuidance` test and the internal source of ledger entry
  FRONTEND-INJECTION-GAIN follow the move; the reference inventory is regenerated and the README counts forty-two
  references. After the move: the front-end page's introduction names the two pages, and links whose topic moved
  (Campbell pileup, SiPM saturation, dead time, sampled-waveform estimators) point to the new page.

hep-detector front-end: a simulated thin-silicon spectrum for the table signal model.

- `skills/hep-detector/assets/thin-silicon-300um-mu10gev.geant4-pai.csv` (with a provenance `.json`): journey J14's
  recorded Geant4 PAI run `mpv-pai` (10 GeV mu-, 300 um silicon) binned in 100 e, for `hit-efficiency --signal-model
  table`. Its low-side tail is far wider than Landau's (at 16 000 e and ENC 1000 e the inefficiency is 9.5e-4 against
  1.7e-6); status `unvalidated`, a simulation, not a measurement. Front-end page: one sentence. Tests:
  `HitEfficiencyGeant4Spectrum` (3 tests). Decisions recorded: review R720d9d2e80 slot S4 accepted as missing; FE1
  spectrum: this simulated table, no measured one.

## 0.40.0 (2026-10-25)

Minor release; contracts 3.13.0, `CORE_VERSION` 1.1.0 and geant4 adapter 0.5.0 unchanged. It ships the follow-ups
of the Geant4 program (#289-#292): `f4` refuses a refused study, search role rules 1.1.0 (TOF and calorimeter in the
geometry mapping's names, TOF plane overlap), and the control rule `declared-size/1` with `plan-controls`.

**Before you upgrade** (details in each entry below):
- `evaluate_design.py f4 --study` on a study whose `label --upgrade` was refused exits 3 and writes nothing.
- A new search spec names `rules_version` 1.1.0 and the new TOF and calorimeter parameter names; recorded 1.0.0
  searches still expand.
- A search design whose TOF plane overlaps another subsystem or a tracking plane is now invalid.

**Before you upgrade:** `evaluate_design.py f4 --study` on a study record whose `label --upgrade` was refused now
exits 3 (`upgrade-refused`) and writes no F4 evaluation; until 0.39.0 it wrote one that decided nothing. A script that
expected exit 0 there treats exit 3 like the `--label-spec` path's refusal.

- `check_geant4_study.py label --upgrade` keeps the reasons of a refused upgrade in the record
  (`extension.study.upgrade_refused`); a record labelled without `--upgrade` is unchanged.
- `evaluate_design.py f4` refuses such a record the way it already refused a refusal it ran itself, with the reasons and
  the record's gaps. An unvalidated study that was never labelled with `--upgrade` still gives a below-screening F4
  evaluation (ART-31).
- J15 and J16 regenerated: the refused 100 GV, charge-confusion and shower studies of J15 and the J16 confirmation
  write no F4 evaluation (`results.json` records `f4_written` and the exit), with no verdict change except that the
  rows lose the below-screening F4 entry; the J14, J15 and J16 study records name the new tool hash.

**Before you upgrade:** search role rules 1.1.0 rename the TOF and calorimeter search parameters to the
design-geometry mapping's names: TOF `layer_positions_m` (2 to 4 planes) and `layer_thickness_m` replace `n_layers`,
`scintillator_thickness_cm` and `path_m`; calorimetry-em `depth_x0` (the whole sampling structure), `passive_material`
and `front_position_m` replace `depth_X0`, `absorber_material` and `z_front_m`. A new search spec names
`rules_version` 1.1.0 and these names; a recorded 1.0.0 search still expands (1.0.0 is kept as `roles-1.0.0.json`).

- `evaluate_design.py search` (rules 1.1.0): the TOF flight path `path_m` (the F1 time-of-flight input) is derived from
  the plane positions; a calorimeter's sampling structure (`sampling_layers`, `passive_thickness_mm` in whole
  micrometres, `active_material`, `active_thickness_mm`) is derived from `depth_x0` and the passive material with the
  rule's template (20 layers of 5 mm scintillator), and its extent and budget come from that structure. A TOF or
  calorimeter the search sets therefore carries the geometry mapping's fields and can vary in Geant4 (follow-up of
  stage C2). `load_asset` reads an earlier version from `<stem>-<version>.json`.
- Tests: the search tests run on rules 1.1.0; `test_design_search_g4.py` decodes TOF plane positions and thickness and
  a calorimeter depth into an element_sim spec that passes `check-spec`; a 1.0.0 spec still decodes.

Control rule `declared-size/1` for the multiple-scattering reference (decided 2026-10-25, for new studies; the factors
1.25 and 1.5 are provisional). The default rule (`shift-window/1`: caught and |shift| <= 1.1 DL after the runs) and
every recorded study are unchanged.

- `geant4_benchmarks.py`: a benchmark's `control_rule` (validated; `declared-size/1` only for
  multiple-scattering-reference). Under `declared-size/1` each control's expected shift comes from its
  `injected_relative` through Lynch and Dahl's formula (`ms_expected_shift`); a control counts when caught and its
  expected shift is at most 1.5 x the planned detection limit (from the nominal run alone); the benchmark claims the
  largest detection limit a caught control demonstrated, max(DL, |shift|). New subcommand `plan-controls --config C`
  prints the planned limit and the +- injections for an expected shift of 1.25 x it, to declare before the control
  runs. The gap names an oversized or undeclared control.
- The Geant4 study protocol says to use the rule for new studies and why (the window is narrow against the scatter of
  a measured shift; a density change of DL moves the width only about DL/2). J15 at 100 GV and J16 at 1 TV keep the
  window rule and stay refused.
- Tests: `tests/skills/hep_detector/test_geant4_declared_size.py`.
- `declared-size/1` also covers `stopping-power` and `thin-layer-mpv`: the expected shift comes from Bethe at the
  shifted mid-slab energy and from the Landau-Vavilov Delta_p of the scaled areal density (the density effect kept at
  the spec density's parameters); the injection must be in the control's run record (effective config), as for the
  multiple-scattering reference. The modelled responses agree with J14's recorded Geant4 controls within 2 SE.
  `plan-controls --benchmark NAME`. `range` and `longitudinal-profile` keep the window rule (not modelled).
- `evaluate_design.py search`: TOF planes (rules 1.1.0; each plane centre +- half its thickness) are checked for
  overlap against the other subsystems' extents (a TOF that is their daughter excepted) and against the tracking
  planes; an overlapping design is invalid and not evaluated.

## 0.39.0 (2026-10-25)

Minor release, contracts 3.13.0, `CORE_VERSION` 1.1.0, geant4 adapter 0.5.0. It ships the Geant4 program (spec
`docs/dev/geant4-architecture/geant4-program.md`) stages A1, C1, A2, B1, B2, B3, C2 and C3 with their §A.8 checks
and G5 confirmations (#274-#287): Geant4 correctness fixes, automated candidate generation, the `element_sim`,
`simroot` and `simreco` programs, the F4 interface and qualification path, Geant4 search values with F4
confirmation, and journeys J15 and J16. The stage entries below list the details.

**Before you upgrade** (each stage's own list below has the rest):
- Geant4 study records written from 0.20.0 to 0.38.x with `validated-in-scope` can fail `validate.py --strict`
  (SFA-2026-039, SFA-2026-040): regenerate them, then redo their F4 evaluations with `evaluate_design.py f4 --replace`.
- `check_geant4_study.py summarize` is retired (use `adapters/geant4/assets/summary_from_csv.py`).
- Rebuild layered_sim (`geant4_run.py build-sim`): source hash keys, per-event seeding by default in `scan`, the
  moved `MiniJson.hh`.
- A `tracking-resolution` study is upgraded only through the qualification path; `charge-confusion` cannot be
  upgraded yet (D0-b). The adequacy table 1.2.0 (provisional) floors a qualified F4 resolution at 2 %.
- simreco 0.4.1 changes strip digitization and shower containment: reconstructions with noise-digitization differ.
- An evaluation that names a search run or reuses a Geant4 search seed is an error.

Geant4 program, stage A1 (correctness fixes; spec `docs/dev/geant4-architecture/geant4-program.md`, approved
2026-10-24). Contracts CV-A1 (sci-fix) shares the unreleased contracts 3.13.0 with stage C1: the new rules apply
natively from 3.13.0, and under `--strict` to older records that carry `validated-in-scope`. `CORE_VERSION` 1.1.0.

**Before you upgrade:** Geant4 study records written from 0.20.0 to 0.38.x with `validated-in-scope` can fail
`validate.py --strict` (advisories SFA-2026-039, SFA-2026-040): regenerate them with this version, then redo their F4
design evaluations with `evaluate_design.py f4 --replace`. `check_geant4_study.py summarize` is retired: write run
summaries with `adapters/geant4/assets/summary_from_csv.py` (study spec `observables` and `blocks`); `run` still reads
the legacy `geant4-run-summary/1` for old records. Benchmark configs name a `summary` and an `observable` for the
stopping-power, range, thin-layer and longitudinal-profile benchmarks, and `negative_controls` in both directions.

- Benchmark classes come from the contracts table `GEANT4_BENCHMARKS` (`geant4-grade-table`); `longitudinal-profile`
  is setup-matched (`geant4-setup-matched-class`). The scope check compares the controlled observable kind
  (`geant4-scope-kind`) and every scope dimension of the benchmark (`geant4-scope-missing-dimension`); a counted
  benchmark needs an isolated target whose configuration and `spec-v1` target hash `geant4_benchmarks.py` derives from
  the named run record and `contracts/dependencies.py` re-derives (`geant4-isolation`).
- The convergence gate needs every declared scan value (`geant4-gate-scan-completeness`) and is an equivalence test
  (`geant4-gate-iut`): unresolved or a missed se target is `incomplete` (exit 3), not `failed`.
- Batch-means SEs over K blocks replace the bootstrap (`geant4-batch-means-se`), exact intervals at low counts
  (`geant4-low-count-exact`), the MPV is the mean of three-point block modes (`geant4-mpv-estimator`); negative
  controls are judged on the observable in both directions (`geant4-control-shift`) with DL = tol + |rel| +
  t_0.977 se (`geant4-detection-limit`). New core modules `core/stats/distributions.py`, `batch_means.py`,
  `decisions.py`, `core/simulation/seeds.py`, `summary.py`, `estimates.py`; schemas `simulation_summary.json`,
  `simulation_observables.json`.
- Run records carry `evidence_role`, `point_id`, `logical_run_seed` and `seed_scheme` (seed hash H); a study refuses a
  repeated S; study records list `evidence_overlap`. The protocol states the stopping rule (`geant4-stopping-rule`)
  and the evidence correlation (`geant4-evidence-overlap`).
- `evaluate_design.py f4` passes `--label-run-record`, `--label-reference-record` and `--label-variations` to `label`
  and reports a refused upgrade or missing results as `incomplete` (`design-f4-label-passthrough`).
- J14 (`examples/geant4-thin-silicon`) re-recorded live with trial runs and planned event counts; both studies keep
  `validated-in-scope`; detection limits 0.0700 (MPV, was 0.0827) and 0.0394 (stopping power), caught in both
  directions. Test fixes: the J14 replay cache is forgotten at module teardown (D10); the study-spec benchmark enum and
  grades (D8).

Geant4 program stage C1 (automated candidate generation at F1), contracts 3.13.0 (CV-C1; the number is the stage's
placeholder and is fixed at release in merge order with CV-A1).

**Before you upgrade:**
- New subcommands `evaluate_design.py search` and `expand --search`; `expand` now takes `--scan` or `--search`.
- An evaluation whose `run_ref` names a search run is the error `design.search_point_not_expanded`.

Contracts 3.13.0 (minor; no capability added).

- `search_summary` in `ext_computational_run.json` (declared with hep-computing's agreement), with its field rules in
  `contracts/schemas/design_search_summary.json` and cross-field checks in `contracts/validate.py` (front and finalist
  indices name recorded points, finalists kept inline, a points file listed in `output_hashes`, no verdict, ranking or
  recommendation), applied from `SEARCH_SUMMARY_FROM` (3.13.0) on or in strict mode; `contracts/design.py` exempts a
  search run from the orphan-run rule and refuses an evaluation that names one (`design.search_point_not_expanded`,
  a new code rather than reusing `design.scan_point_not_expanded`). The search spec schema
  `contracts/schemas/design_search_spec.json` (`design-search-spec/1`; not an artifact).
- hep-detector: `evaluate_design.py search` builds the genome of a base candidate's slots and free parameters inside
  the role rules (`assets/design-search/roles.json` 1.0.0: tracking, bending, tof, calorimetry-em, rich; the
  materials table `materials.json` 1.0.0 dumped from Geant4 11.4.3 NIST materials), decodes it into overrides on the
  base candidate (an independent candidate when a subsystem is dropped), skips invalid designs (spacing, envelope,
  overlap, nesting), computes F1 search values in process with the tool contracts' tools (`main(argv)`, the same
  arguments as `run`), runs NSGA-II from Sobol designs and the designer's proposals (`proposer: llm`) with the exact
  hypervolume as the stopping rule (`scripts/design_search_lib/`, standard library, bit-for-bit reproducible), fixes
  up to `finalists.max` finalists from distinct topologies, checks them and a sample of points against `run`
  (relative difference at most 1e-12, else nothing is written), and records one `runs/SEARCH-*.computational-run.json`.
  It writes no candidate, evaluation, verdict or ranking. `expand --search` turns a finalist (only) into a candidate
  that must reproduce the point's effective digest; `run`, `budget` and `report` then treat it like any candidate.
- `multiple_scattering.py`, `pid_separation_power.py`, `cherenkov_angle.py` and `calorimeter_resolution.py`: `main()`
  takes `argv` (no change to `--help`, the tool contracts or the outputs).
- `references/system-design-workflow.md`: section "D2 Automated candidate generation" (when to search, the search spec,
  search values versus evaluations, `expand --search`, the winner's curse, the designer's limits, what the reply
  states); capability `detector-design` item DSD-SEARCH; routing case `dsd-direct-3` (no description change).
- Closure tests (gate G-C1): DTLZ2, plane placement, structure choice on Example A, reproducibility, consistency.

Geant4 program §A.8 checks for stages A1, C1 and A2 (VALIDATION GEANT4-A8-CHECKS): new problems run by agents that
did not write the code, `review.py` reviews of the Geant4 study protocol and the design workflow, and the fixes they
led to.

- layered_sim's own `summary.json` is now completed by `geant4_run.py` with the run fields hep-detector's study check
  reads (run id, role, seed scheme, spec hash, settings, dataset checks), so `check_geant4_study.py run` accepts it.
- `geant4_run.py scan`: S = H(study_id, role, point id) (`--study-id`, default the grid name; `--role`, default
  scan) for every point, also when the base spec declares per-event seeding; the workflow step passes S, role and point
  id to `run`, so the run records are hash-v1.
- `check_geant4_study.py`: the hadronic model table matches exact list names (a variant is unknown); the EM
  constructor comes from the suffix or the list itself (QGSP_BIC_HP family option 4, FTFP_BERT_TRV GS, LBE ignores
  suffixes); the study spec's `convergence_plan.observables` accepts any declared observable; optional `stopping_rule`.
- Rule `G4R-DATASETS` now applies (it tested a field that does not exist).
- The protocol and design workflow state the limits the reviews found; the code gaps are in a follow-up issue.
- Sci-fix ledger: GEANT4-STOPPING-RULE has its external source (gap closed).

Geant4 program stage A2 (shared headers and boundary artifacts): geant4 adapter 0.2.0. No contracts bump (the new
schema keywords are used by no contract schema; tree-v1 was already a CV-A1 hash scheme). Existing spec/1 files and
outputs are unchanged: the 26 recorded J14 specs give bit-identical CSVs with the new build (gate G-A2).

**Before you upgrade:**
- The keys of a run record's `simulation.program.sources_sha256` change once: from bare names (`Spec.cc`) to paths
  under `adapters/geant4/assets/` (`layered_sim/Spec.cc`, `g4sim/MiniJson.hh`), and the map now also covers `g4sim/`.
  `MiniJson.hh` moved from `layered_sim/` to `g4sim/`. Rebuild layered_sim (`geant4_run.py build-sim`).
- `geant4_run.py scan` writes specs with per-event seeding unless the base spec states `run.seeding`
  (`--seeding stream` keeps the stream).
- Benchmark configs may name the run's `column_map`; the benchmarks name semantic columns, so a study script or
  config that relied on a CSV column name in a refusal message sees the semantic name instead.

- `adapters/geant4/assets/g4sim/`: `SimHash.hh` (SHA-256, the seed hash H, Python `float.hex()` formatting,
  SplitMix64 and Box-Muller), `SimSeed.hh` (per-event seeds), `SimSummary.hh` and `SimObservables.hh` (the run summary
  accumulators and their JSON), `SimProbe.hh` (the effective-config probe), `SimMaterials.hh`, `SimPhysics.hh`,
  `SimCsv.hh` (moved from layered_sim unchanged), `MiniJson.hh` (moved); `selftest.cc` with
  `tests/adapters/test_g4sim.py` checks the Geant4-free headers against `core/simulation/` and Python.
- layered_sim spec/1 optional fields, in `validate_spec()`, `spec.schema.json` and `Spec.cc` together:
  `run.seeding` (`stream` or `per-event`), `run.logical_run_seed`, `output.observables`, `output.blocks`,
  `output.debug_observable_dump`. Per-event seeding reseeds event i at the start of `GeneratePrimaries`; with
  observables layered_sim writes `summary.json` (merged across threads through a `G4VAccumulable`; an event weight
  other than 1 exits 2). Every run also writes `column_map.json` (`simulation-columns/1`) and `probe.json`, from which
  `geant4_run.py` builds the effective config (schemas in `adapters/geant4/assets/schemas/`), stored once per
  `config_sha256` under `effective_configs/`.
- `geant4_run.py`: run records carry the summary, column map and effective config (hash and reference, with the
  geometry tree and its tree-v1 hashes), `seeding`, `argv`, `script_sha256` and `versions.plugin_release`; a run whose
  spec-v1 and tree-v1 isolation decisions differ is refused (exit 2); `chunk` lists the chunk's summary and
  `summarize` merges chunk summaries without reading a CSV.
- contracts: `geant4_tree_v1` (configuration and target hash from an effective config's geometry tree: physics only,
  names in `naming_sha256`, canonical daughter order), `geant4_tree_thickness_mm` and `geant4_configuration` (dispatch
  by `hash_scheme`); `contracts/dependencies.py` re-derives a benchmark's configuration by its `hash_scheme`.
  `contracts/schema.py` implements `maxItems`, `maximum`, `exclusiveMaximum`, `oneOf` and `not`; the schema-keyword
  test also scans the adapters' schemas.
- hep-detector: `geant4_benchmarks.py` and `check_geant4_study.py` read only boundary artifacts and name semantic
  columns, resolved through the run's column map or `assets/geant4-columns-legacy.json` for older runs; records from
  adapter 0.2.0 get a tree-v1 configuration (a probe that recorded nothing is a configuration gap);
  `check_geant4_study.py spec --effective-config` takes the thin-layer rule's minimum thickness from the geometry
  tree. `geant4_verify.py` counts placements and takes thicknesses from the tree when there is one.

Geant4 program stage B1 (`element_sim`, event files and geometry derivation): geant4 adapter 0.3.0, no contracts
bump (VALIDATION GEANT4-ELEMENT). layered_sim is unchanged and gives the same probe without a field.

**Before you upgrade:**
- `geant4_run.py`'s `SIM_SOURCES` is a map per program (`layered_sim`, `element_sim`, `simroot`, `g4sim`); a
  layered_sim run record keeps the same `sources_sha256` keys. Records name adapter 0.3.0.
- `geant4_run.py run` decides the program by the spec's `schema`; `build-sim --program element_sim` builds
  element_sim and simroot.
- `contracts/schema.py`: a `$ref` to another file from an adapter's schema (validated by absolute path) names the
  sibling file when one exists, else a file in `contracts/schemas/` as before.

- `adapters/geant4/assets/element_sim/`: the box-element program `element_sim` (spec `element_sim.spec/1`, schema
  `spec.schema.json`): elements given by world-coordinate centres and half-lengths, one level of nesting, repeated
  copies, roles (`passive`, `tracker-plane`, `tof-layer`, `calorimeter`, `calorimeter-active`,
  `calorimeter-passive`); uniform field regions with the stepper and driver built explicitly (`G4DormandPrince745` in
  `G4InterpolationDriver`), thread-local field managers attached with `SetFieldManager(fm, true)`, the maximum step on
  the field element and its daughters, `G4StepLimiterPhysics` with a field; a gun source (with an optional cycle of
  energies and directions; `gps` and `event-file` refused); per-event seeding only. Per event: deposits per element,
  primary path length per element (`plen_<element>_mm`), energy leaving the world (`escape_world_MeV`), the energy
  leaving the calorimeter mother by face (`leak_rear_MeV`, `leak_front_MeV`, `leak_lateral_MeV`), the first entry of
  every charged track into each tracker plane and TOF layer, and at level `hits` every step with a deposit. The same
  three boundary artifacts as layered_sim; the column map may name `root` columns (`ntuple`).
- Per-event ROOT file `events.root` (`element_sim.events/1`; levels `summary`, `crossings`, `hits`, the last limited
  by `max_events_hits`), written through Geant4's bundled g4tools (ROOT is not needed), merged by the MT master,
  never committed; the run record keeps its path, file sha256, `content_sha256` and rows per ntuple. A killed or
  timed-out element_sim run is incomplete (exit 3) and writes no record.
- `adapters/geant4/assets/simroot/`: `simroot info | dump | hash` reads event files with `G4RootAnalysisReader`
  (several files as one logical run, rows sorted by key, processes deduplicated, a duplicate key refused);
  `content_sha256` does not depend on threads or the split into jobs.
- `geant4_run.py check-spec` (schema and cross-field rules of `element_spec.py`) and `from-geometry`
  (`design-geometry/1` from `evaluate_design.py geometry` plus an `element_sim.realization/1` profile, schema
  `realization.schema.json`, mapping 1.0.0, to an `element_sim.spec/1`; byte-identical for the same inputs, with both
  inputs named by sha256 in `provenance`).
- `geant4_verify.py field`: the deterministic field check of charged geantinos against the analytic helix of the new
  `core/simulation/helix.py` (in-plane distance and TOF-layer time); `budget` and `balance` read element_sim runs
  (`balance --inject double-count-leakage` is element_sim's negative control).
- `g4sim/SimProbe.hh` records, for a field manager with a field, the field's class and value, the accuracy
  parameters and the actual driver and stepper classes, and lists the distinct field managers with the volume each
  was attached to; the field block enters the tree-v1 target hash.

Geant4 program stage B2 (`simreco`, tail sources, the F4 interface and the F4 qualification path): geant4 adapter
0.4.0, contracts CV-B2 in the unreleased 3.13.0 (`GEANT4_B2_FROM`), D0 as decided on 2026-10-24 (VALIDATION
GEANT4-F4). `CORE_VERSION` stays 1.1.0 (new `core.stats.decisions.change`, `core.simulation.estimates` estimator
`gaussian-core`, shared helix crossing comparison).

**Before you upgrade:**
- A detector-level study (`tracking-resolution`) is upgraded only through the qualification path: `material-definition`,
  `field-propagation`, `reco-closure` and `multiple-scattering-reference`, each matched by its own key in
  `validation_plan.scope` (`geant4_benchmarks.py scope-keys`); `charge-confusion` cannot be upgraded until a tail
  reference exists (D0-b). Other kinds keep the CV-A1 rule.
- `evaluate_design.py f4` takes the study's uncertainty object (coverage 0.90, statistical (+) replica spread; exact
  for counting) and writes the evaluation's own `geometry_ref`; `design.py check_f4` reads that geometry file and
  compares its denominator.
- `contracts/rules/design_geometry.json` is mapping 1.1.0 (optional fields); geometry files of 1.0.0 candidates keep
  their fields and digest.
- D0-c as decided on 2026-10-24: on a qualification path `label` widens the F4 uncertainty by the qualifying
  reference's tolerance, and the adequacy table (1.2.0, still provisional) gives such an F4 resolution the floor
  `f4_qualified_min_relative_uncertainty` (0.02, Lynch and Dahl's published accuracy) instead of 0.2.
- `design.py check_f4` validates the study record strictly and compares the study result's denominator.
- `label` refuses a qualification whose declared hash keys are not the study's own inputs, and results whose reco
  record is not an evidence record of the study; `simreco_spec.check` refuses a tail source that does nothing;
  `table` refuses a denominator that is not the simulated gun's and an observable on the wrong column.

- `adapters/geant4/assets/simreco/` (C++17, no Geant4, `-ffp-contract=off`; spec `simreco.spec/1`): point errors or a
  strip digitization, a Gauss-Newton fit of chained circle arcs with the multiple-scattering covariance in both
  projections, TOF beta and calorimeter energy, and four switchable tail sources (alignment and
  calibration-non-uniformity as M >= 20 reconstruction replicas, noise-digitization, pattern-recognition); a run
  summary (`simulation-summary/1`) whose `tail_sources_simulated` lists only the stages that ran. CI job `simreco`.
- `geant4_run.py reco` (simroot dump, simreco per replica, a computational-run with `extension.reconstruction`; the
  design geometry's point and time resolution replace the reco spec's) and `table` (a simulated dataset-record;
  `--f4-results` writes `f4-results/1` with the model envelope from `--variation` and the geometry's sha256).
- `check_geant4_study.py label --results --geometry` keeps the results, tail sources and geometry in the re-issued
  record and its manifest (a mismatched geometry exits 2); `evaluate_design.py f4 --label-results --label-geometry`
  passes them on, and a refused upgrade lists label's gaps.
- New benchmarks in the contracts table and `geant4_benchmarks.py`: verification `field-propagation`,
  `material-definition`, `reco-closure`, `tof-beta`, `tof-layer-consistency`; sanity `field-propagation-muon`,
  `sampling-fraction`; reference `multiple-scattering-reference` (a Gaussian fitted to the central 98 % against Lynch
  and Dahl, with density controls) and `ms-tail-reference` (not implemented); regression `regression-comparison`
  (decided by `change`, never affecting a label); evidence role `regression`; scope kind `hash`.
- `contracts/dependencies.py`: a simulated table may rest on a chain of recorded computational-runs whose every root
  is a simulation or study record (from 3.13.0).
- `from-geometry` realizes mapping 1.1.0's tracker material and size, field extent, TOF layers and calorimeter front
  face, depth and sampling (a profile declaring 1.1.0, with `calorimetry-em` radiation lengths for the depth check).
- Independent review fixes: the counted reference keeps the isolation check on the qualification path and its
  controls count only with the injection in their run records; `material-definition` also checks the passive slab
  and refuses a length mismatch or a material Geant4 did not resolve; simreco fits a missing plane with the
  path-weighted field and keeps its material, uses the particle's charge (rigidity 1/|rho|, Highland's z), takes the
  true beta from the primary's own crossings, and rejects malformed CSV rows (exit 2); the counting interval is
  centred on the replica mean.
- `simulation_observables.json`: estimator `gaussian-core` (`core_truncation_sigma`); the study spec schema gains the
  CV-B2 scope keys, `element_sim_spec`, the kinds `tracking-resolution` and `charge-confusion`, and material `z`,
  `a_g_mole`, `radiation_length_mm`.

Geant4 program stage C3 (examples): journey J16, `examples/design-search-j16` (VALIDATION
DESIGN-SEARCH-EXAMPLES). No contract or adapter version change.

- `examples/design-search-j16/`: the search on Examples A and B (F1, seeded NSGA-II), finalists expanded and
  evaluated, Example B's `capability.unavailable` requirements carried, reports and `search --diagnose`; one Example
  A finalist confirmed live at F4 (`live.py`, recorded): the upgrade was refused on the multiple-scattering
  reference's control (beyond 1.1 detection limits), shown as recorded; `space.realization.json` for Example A;
  `tests/examples/test_design_search_j16.py`.
- J15's `live.py` campaign takes the study prefix, the realization profile's name, the reference slab's thickness and
  the materials from class attributes (J16 reuses it; J15 unchanged).
- `evaluate_design.py`: the rows of `search_minus_official` (`search --diagnose`, `report`) carry `f4_qualified` for
  F4 evaluations, so an F4 evaluation of a study whose upgrade was refused is marked (it decides nothing).
- The optional Bayesian-optimisation backend (`adapters/design-bo/`) is not provided: Ax and BoTorch are not installed
  in either environment; the search runs NSGA-II.
- Docs: J16 in `docs/researcher-journeys.md`, `docs/maintenance.md`, the capability map and matrix, the design
  workflow's example; routing case `j16`.

Geant4 program stage C2 (Geant4 search values and F4 confirmation): geant4 adapter 0.5.0, contracts CV-C2 (in the
unreleased 3.13.0), VALIDATION DESIGN-SEARCH-G4.

- `core/stats/decisions.py`: paired mode (`paired_statistic`; `equivalence` and `change` accept `pairing="paired"`
  with per-block estimates of one seed_group); the default stays independent.
- `core/simulation/summary.py`: an observable declared with `values: true` keeps per-block raw values (`values_max`,
  `values_omitted`, merge rule concat); `core/stats/batch_means.py` `empirical_quantile` (Hyndman-Fan type 7), used
  by the quantile estimator when values are kept; `core/simulation/estimates.py` `block_estimates`;
  `core/simulation/seeds.py` `search_group_seed`, `confirmation_study_id`, `seed_uniqueness_problems`. Schemas
  `simulation_summary.json` and `simulation_observables.json` gain the optional fields.
- geant4 adapter 0.5.0: `g4sim/SimSummary.hh` writes values like the Python builder (element_sim, simreco,
  layered_sim); `geant4_run.py run --seed-group`; run records carry `simulation.blocks`.
- Contracts CV-C2: evidence role `search` and `simulation.seed_group`; `contracts/design.py` refuses an evaluation
  that reuses a Geant4 search seed (`design.contract_mismatch`) and a seed repeated outside one seed_group
  (`design.seed_reuse`); `check_geant4_study.py label` refuses a search run as study evidence.
- `evaluate_design.py search`: `budget.geant4 > 0` with a `geant4` block and `--geant4-work` runs S2 (Geant4 search
  values from short element_sim and simreco runs, `design_search_lib/geant4_values.py`, cached; generations in one
  seed_group with gate G-C2a; one survivor per topology; finalists `fixed_from: geant4`); `search --diagnose` writes
  `runs/DIAG-*` with each expanded finalist's F1 and Geant4 search values minus its official or F4 value; the
  report lists the Geant4 rows too.
- J15 `live.py`: a study's id comes from `study_id()` (a confirmation study derives it from the search).
- Docs: the D2 automated candidate generation section of `system-design-workflow.md`, the study protocol, the
  capability map and matrix.

Geant4 program stage B3 (the J15 design project): journey J15, `examples/design-minimal-spectrometer`, geant4
adapter 0.4.1 (VALIDATION GEANT4-J15). No contracts bump.

**Before you upgrade:**
- simreco's strip digitization draws a random strip-grid phase per plane and event, and gives hits the
  sharing-aware resolution sqrt((p - w)^3 / 12 p) (it was p / sqrt 12); `simreco_spec.check` refuses a digitization
  finer than the declared point resolution. Reconstructions with noise-digitization differ from 0.4.0.
- simreco's shower containment is the calorimeter's total deposit over the incident kinetic energy (it was 1 - net
  face leakage / E0, which upstream secondaries pushed above 1).

- `examples/design-minimal-spectrometer/` (J15): design-spec `j15-v1`, candidates `cand-N6`, `cand-N4`, `cand-N8`,
  realization profile (mapping 1.1.0), H1 and H2 decision records prepared by an agent and marked as needing a human
  signature; F1 and F2 evaluations checked against section B.4.2; `live.py` runs the Geant4 campaign (six tracking
  studies, charge confusion at 500 GV, shower containment with a four-point production-cut scan, the verification
  ladder, the multiple-scattering reference at 1, 100 and 500 GV) and writes `recorded/` (run records gzip-compressed,
  1.8 MB); `run.py` replays it offline (labels re-issued through the qualification path, F4 evaluations, report);
  `tests/examples/test_design_minimal_spectrometer.py`. The 1 GV resolution studies of all three candidates qualify
  and two pass `REQ-TRK-001` decisively; the 100 GV studies are refused (a reference control beyond its detection
  limit, recorded and not rerun); charge confusion is not qualifiable before D0-b; shower containment has no reference.
- element_sim: `field.max_track_time_ns` (spec and realization profile) kills tracks older than that in a field
  element (a looper in a vacuum field region never triggers Geant4's looper killer under a step limit).
- simreco: a test-only `tof.test_layer_offset_ps` (the negative control of the TOF bookkeeping benchmarks); a
  counting interval's lower side stops at zero after the replica spread is added.
- `geant4_benchmarks.py`: a reference benchmark whose control is caught but not at its claimed detection limit is a
  gap again (it raised a KeyError for detector benchmarks).
- `geant4_benchmarks.py --help` lists the detector benchmarks' config keys; the Geant4 study protocol says to declare a
  reference control with the injection Geant4 realizes, warns about single scattering's cost with a thick
  calorimeter and says to validate the whole artifacts_dir; the design workflow says `geometry` writes `geometry_ref`
  into the candidate (from the B3.9 independent-agent run).
- J15's `live.py export` writes `~` for the home directory in the recorded files and rewrites the sha256 citations
  of the files it changes (the packaging scan refuses private paths).
- Docs: J15 in `docs/researcher-journeys.md`, `docs/maintenance.md`, the capability map and matrix; routing case `j15`.

## 0.38.0 (2026-10-24)

Minor release, contracts 3.12.0. It ships the maintainer's decisions on the four spec questions left open by the M3
independent reviews of the detector system design loop, and automates CHN-16 (calibration residuals into the
measurement-spec) (#271).

**Before you upgrade:**
- **design-spec (contracts 3.12.0):** a derived requirement must name in `covered_by` the driving requirement whose H4
  disposition covers it, and a hard constraint must list its `subsystems`; a 0.37.0 design-spec without them now gives
  `design.derived_uncovered` or `design.constraint_scope_missing`. Write a new spec version with the fields.
- A candidate that lacks a subsystem in a hard constraint's scope can no longer pass it (`chain.incomplete`).
- **Adequacy table 1.1.0:** charge-confusion compliance counts a rigidity-scale-offset evaluation only when the measured
  offset covers the offset the requirement assumes; an exactly zero assumed offset (tolerance 0) can never be covered,
  so declare a realistic tolerance.
- New subcommand `evaluate_design.py calibration` (CHN-16).

Contracts 3.12.0 (minor; no capability added).

- Detector system design, follow-ups of the M3 reviews (decided by the maintainer): a derived requirement names in
  `covered_by` the driving requirement whose H4 disposition covers it (`design.derived_uncovered` otherwise; its
  inconclusive rows open that driving requirement at H4 and the report proposes the disposition "under" it); a hard
  constraint lists the subsystems it covers (`subsystems`, `design.constraint_scope_missing` otherwise; a candidate
  lacking one cannot pass it: `chain.incomplete` with the subsystem listed; the report shows the scope); adequacy table
  1.1.0 `upstream_value_checks`: a rigidity-scale-offset upstream counts for charge-confusion compliance only when
  |measured - assumed| + z sigma stays within the offset tolerance the requirement assumes (ADQ-02 value check);
  Example A states in its comparison basis note that the magnet is the same in every candidate (the outer planes sit
  outside it), so its mass is shared. Both examples now declare the constraint scope and Example B the covering driving
  requirement of its four derived requirements. CHN-16 automated: `evaluate_design.py calibration` propagates a
  candidate's calibration residual (rigidity scale or curvature offset parameter) through
  `propagate_scale_distortion.py` into yield shifts, up/down variations and covariance blocks (its run records the
  residual's parameter digest for incremental reruns) and writes a new measurement-spec version carrying them as a
  shape systematic for the Asimov fit; a subsystem without a calibration control sample is refused.
  `tests/skills/hep_detector/test_design_followups.py`.

## 0.37.0 (2026-10-24)

Minor release, contracts 3.11.0. It ships the detector system design loop of hep-detector (spec v2, milestones M0-M4,
#265-#269): design-spec, design-candidate and design-evaluation artifacts; verdicts, maturity, staleness, screening,
comparison basis, ranking and Pareto front derived by `contracts/design.py`, never written by hand; evaluations at
F1-F5 run from tool contracts by `skills/hep-detector/scripts/evaluate_design.py`; review gates H1-H4.

**Before you upgrade:**
- **Contracts 3.11.0:** three new artifact types (design-spec, design-candidate, design-evaluation); envelope
  `inputs[].binding: "parameters"` (a 3.10 reader refuses it rather than misreading a parameter-bound input as a stale
  hash); decision record 1.1.0 (design categories, `{"state": "not-applicable"}`, `dispositions[]`); tool contract
  1.1.0 design blocks; new optional fields on computational-run (`argv`, `script_sha256`, `parameter_digest`,
  `scan_summary`) and dataset-record (`design_measurement`).
- The design adequacy table (`contracts/rules/design_adequacy.json`) is an initial default until physics review: every
  pass is reported as provisional.
- The review axis is advisory: only a valid human design-baseline (H4) record sets it, and the actor kind is
  self-declared.
- Routing: no skill description changed; the routing contract and the static case set name the system design
  workflow under hep-detector (static routing passes; no live routing run for this release).

Contracts 3.11.0 (minor; no capability added).

- Detector system design, milestone M4 (design space): `evaluate_design.py scan` (OQ-18: a subcommand of
  evaluate_design.py) runs a figure of merit of one candidate over a parameter grid in a scratch copy and stores every
  point in one summary computational-run (`scan_summary`, new optional field of the computational-run extension) with
  the local elasticities at the candidate's own values; it writes no evaluation, is exempt from the orphan-run rule,
  and an evaluation that names a scan summary as its run is `design.scan_point_not_expanded` (AGG-08: unexpanded points
  support no verdict). `evaluate_design.py expand` turns one point into a candidate derived from the scanned one, to be
  evaluated and compared like any candidate (RSK-04: only points that enter comparison are expanded). Pareto front
  (`comparison_basis.pareto_axes`, new optional field of the design-spec extension; must include expected-precision,
  CHN-00): computed only when the basis holds and every surviving candidate has a non-optimistic evaluation per axis
  with the same fidelity vector and denominator (CHN-06, RPT-07); a candidate is dominated only beyond the combined
  1-sigma uncertainties; refused with every reason otherwise; never a global optimum. Both examples declare the axes and
  show the refusal (no expected-precision evaluations yet). `tests/skills/hep_detector/test_design_m4.py`.
- Detector system design, milestone M3 (engineering and review): the review axis (only a valid human design-baseline
  H4 record sets it: exact artifacts = the derived report and the evaluations it used, the report equal to the one
  recomputed now apart from the frozen MAT-05 exclusions, a disposition for every inconclusive driving requirement;
  the derivation says `baseline: draft` or `baselined`); F5 measurements (`evaluate_design.py f5` from a dataset-record's
  new optional `design_measurement`; decided only after a human `measurement-acceptance` record approves the dataset
  as it is and binds the candidate by the digest of the measured configuration, decision record artifacts may carry
  `binding: parameters` with a `parameter_digest`; a configuration that differs from the candidate is
  domain.mismatch); stale evaluations are no longer compared with their study or dataset (ART-61); budget coupling
  between subsystems (expression `parameters_all`, `design_estimates.py material-sum`, figure of merit
  `material-budget`; CHN-14); calibratability (`design.calibration_incomplete` without a control sample; CHN-16); the
  calorimeter design contract (`calorimeter_resolution` evaluate, optimistic; tool contract 1.1.0) and adequacy rows
  recorded as unavailable (hadronic energy resolution, trigger efficiency, pileup robustness). Example B
  `examples/design-collider-tracker` (synthetic-collider profile; tracking and ECAL only; the rest
  capability.unavailable, listed in the report and in an agent-prepared H3 record that a human must sign). Both
  examples' derived reports went through the hep-authoring independent review (agent review: advisory, not a review
  record by a reviewer other than the author in the sense of O04/O14). Open item OQ-15 is now complete (review axis,
  dispositions and F5 approval). From that review: a budget item cancels in the comparison basis only when both
  candidates carry the same subsystem (identical merged definition) with the same budget row (ART-15; Example A's
  shared magnet cancels and its equal-mass basis holds; Example B's lighter 2.0 T solenoid and coarser ECAL now carry
  their own masses and its basis does not hold), a refused ranking lists every reason (RPT-07), dispositions are
  proposed only for candidates that survive screening (a screened-out candidate and a derived requirement say why they
  have none; H4 asks dispositions for those candidates only), H4 sets the review axis only when no earlier gate flag
  is open (interpretation: H4 follows H1-H3), charge-confusion compliance also needs a rigidity-scale-offset
  evaluation (adequacy row; the missing-for-compliance list names each required upstream with its own compliance
  fidelity, F5 for the offset), decision records are named relative to the decisions folder's parent (no host path
  in a report), the basis names the F1 evaluations it uses (chosen by id) and how their uncertainty is formed, an
  unqualified F4 study or a stale or mismatched evaluation no longer counts toward the compliance threshold, and the
  rendering states the baseline state, that the H4 actor kind is self-declared (advisory, LIM-01), that screening
  comes from the verdicts, and "orphan runs: none". The reviews closed after three rounds with the maintainer's
  decision to close the escalated findings; follow-ups for the spec owner: a quantitative check of the
  rigidity-scale-offset evaluation against the assumed curvature offset, dispositions for derived requirements, the
  subsystem scope of hard constraints, and whether Example A should model a field length per candidate.
- Detector system design, milestone M2 (fidelity and sensitivity): parameter-level invalidation (envelope
  `inputs[].binding: "parameters"`, `contracts/dependencies.py` warns instead of stale, `contracts/design.py` compares
  `parameter_digest`: an evaluation goes stale only when a parameter it read changes; a forged digest is a contract
  mismatch); `evaluate_design.py` writes parameter-bound evaluations, `run --replace` (stale only), `--digest-only`,
  `--input-artifact`, and new subcommands `response` (F3 response assembly and a parametrized `response` artifact for
  forward folding), `geometry` (the Geant4 study geometry from the mapping table `contracts/rules/design_geometry.json`)
  and `f4` (an F4 evaluation from a study record, optionally re-issued by `check_geant4_study.py label --upgrade`).
  `design_estimates.py` gains `infield-acceptance` (F2 seeded helix Monte Carlo through offset apertures),
  `response-assembly` (F3) and `precision-from-result` (F3 expected-precision write-back from an Asimov
  statistical-result); a design contract for `toy_spectrometer.py` resolution (F2). design.py: F4 checks (upgraded
  study record, geometry digest, observable, value from the record, tail sources, model envelope compared end by
  end), the CHN-06 ranking on expected precision (refused unless the basis holds and the chains are non-optimistic
  with one fidelity vector and denominator), the missing-evidence list now names lower-fidelity entries of the same
  figure of merit. `run_workflow.py` records `argv`, `script_sha256`, `versions.plugin_release`, the NumPy version and
  an optional `parameter_digest`, and `--incremental` skips unchanged steps (never with an unknown release digest).
  Adequacy table: the four ADQ-07 rows (survival probability with its data validation, tracking and selection
  efficiency, rigidity scale and offset, low-rigidity bias; OQ-09); the acceptance minimum uncertainty 1% (OQ-05,
  provisional). Open items: OQ-03 (the binding field, the run's parameter_digest, the design-block keys
  `upstream_directions` and `input_artifact`, and the evaluation's `model_envelope` extend the unreleased 3.11.0),
  OQ-08 (the geometry mapping lives in `contracts/rules/`, the spec's alternative location, because it describes no
  command-line tool and every file in `contracts/tool_contracts/` is checked against a tool's `--help`), OQ-09, OQ-11
  (composites declare their own uncertainty). Physics note: two apertures in a uniform field have a charge-symmetric
  acceptance (Liouville and time reversal); a dog-leg needs at least three.
- Detector system design, milestone M1 (analytic MVP, F1 end to end):
  `skills/hep-detector/scripts/evaluate_design.py` (`run`: one design-evaluation from the tool contract that computes
  the figure of merit at the requested fidelity, its inputs recomputed from the candidate, denominator and upstream
  evaluations by `contracts/design.py`, the output, computational-run with `argv`, `script_sha256`,
  `versions.plugin_release` and generated config files, and a `capability.unavailable` evaluation when no evaluator
  exists; `budget`; `plan`; `report`: the design report as a `communication` artifact with a Markdown rendering,
  derived by design.py, `--omit` hides an evaluation from the rendering only) and
  `skills/hep-detector/scripts/design_estimates.py` (`budget-sum`, `straight-line-acceptance` of coaxial apertures,
  `pid-rejection` from a separation power and a working-point efficiency). Design contracts (tool contract 1.1.0) for
  `multiple_scattering` (Gluckstern MDR as an estimate with a 12% relative uncertainty; positional stack file
  generated from the candidate), `cherenkov_angle` and `pid_separation_power` (TOF; separation power, optimistic),
  `design_estimates` and the exact-fit MDR of `tracker_resolution` (optimistic). The tool contract design block gains
  the expressions `budget`, `object`, `zip`, `config`, `span` and species constants by `of`, and an `uncertainty`
  location; `contracts/design.py` checks generated config files against the run's input_manifest (ART-72) and the
  uncertainty against the contract, and checks the comparison basis only among candidates not screened out.
  Reference `skills/hep-detector/references/system-design-workflow.md` (usage levels L0-L2, stages D0-D4, verdict
  codes), linked from `detector-design-principles.md` (registered as a hub). Example A
  `examples/design-space-spectrometer` (AMS-like, public facts from the `experiment:ams-02` ledger: ams02:C93, C94,
  C112, C175): the M0 verdicts reproduced through evaluate_design.py, equal-mass basis checked, ranking not given.
  Routing set DSD (4 cases); capability `detector-design` extended (items DSD-M0, DSD-M1; OQ-17). Open items: OQ-01
  (entry under hep-detector with a hub link), OQ-04 (no candidate ranking in the first release), OQ-17, OQ-20 (public
  profile only).
- Detector system design, milestone M0 (verdict rules first; spec 1.0 of the Detector System Design Architecture v2):
  three artifact types `design-spec`, `design-candidate` and `design-evaluation`
  (`contracts/schemas/ext_design_*.json`) and the core vocabulary `subsystem_roles`; `contracts/design.py` derives
  compliance verdicts (the 18-row single-evaluation table RUL-01..RUL-18, row 18 proven unreachable by exhaustive
  enumeration), bound combination (CMB-*), per-requirement aggregation (AGG-*), maturity axes, staleness from
  `contracts/dependencies.py`, candidate screening, the comparison basis and the gate flags H1-H3, from the artifacts
  and the tool contracts only; the adequacy table `contracts/rules/design_adequacy.json` (initial default, every pass
  reported provisional until physics review). Tool contract 1.1.0 (positional arguments, config-file fields, the
  per-operation `design` block; `contract_version` 1.0.0 or 1.1.0) with design contracts for `tracker_resolution`
  momentum (optimistic only above the crossover rigidity, otherwise an estimate) and `charge_confusion_rate`
  gaussian-core (optimistic, zero curvature offset, upstream resolution a lower bound). Decision record 1.1.0 (six
  design categories, the seen marker `not-applicable` with its input-closure check, `dispositions[]`; `lineage.py
  decision` needs `--exposure` only without the marker). computational-run gains the optional `argv` and
  `script_sha256`. A SYNTHETIC three-candidate spectrometer project (`contracts/fixtures/design/spectrometer`,
  regenerated by `tests/contracts/design_fixtures.py`): the probe fails resolution (`bound.excludes`), the two
  reasonable candidates are inconclusive on resolution and charge confusion (`bound.direction`) with the missing F3,
  F4 and data-validation evidence listed. No skill entry point or `evaluate_design.py` yet (M1).
  Open items resolved with the spec's recommendations: OQ-02 (3.11.0), OQ-03 (one 3.11.0 note, extended by later
  milestones before a release), OQ-05 (passes provisional before freezing), OQ-06 (design-block and uncertainty key
  names in docs/architecture.md section 4), OQ-07 (fields read by gates or verdict rules are required), OQ-11
  (all-estimate chains feed central values; the composite declares its own uncertainty), OQ-12 (an excluded-adverse or
  orphan-run requirement is never pass; a fail stays fail with the code added), OQ-13 (`--decisions DIR`), OQ-15
  (schema, lineage, the not-applicable validator and H1-H3 flags now; review axis, dispositions and F5 approval in
  M3), OQ-16 (`tests/contracts/test_design_*.py`), OQ-19 (abstract factor states). Interpretation: the adequacy
  table's "with" conditions (e.g. data validation for charge confusion) are required upstreams once an evaluation's
  chain reaches the compliance threshold, so an F1 evaluation is still judged by its bound.

## 0.36.0 (2026-10-24)

Minor release, contracts 3.10.0 (unchanged). It completes the hadron-structure plan with its seventh module: PDF,
nPDF and FF fits on the hep-statistics side (S12 reweighting and profiling, S13 global-fit specification and review)
and their theory inputs in hep-theory.

**Before you upgrade:**
- **Routing:** the hep-statistics description names PDF reweighting/profiling and PDF fits and no longer lists
  "asymptotics" or "(saying if no shipped tool covers it)" (unpinned phrases). Static routing passes; the live routing
  run is pending the maintainer's approval.
- `covariance_fit.py` has a new multiplicative mode `t0` (`t0_prediction`, `t0_iterations`); existing modes are
  unchanged.
- Executing a complete global PDF fit is not provided (`global-pdf-fits` is documentation only).

- hep-statistics and hep-theory, hadron structure phase 7 (S12, S13, global fits):
  `skills/hep-statistics/references/pdf-fit-statistics.md` (chi2 and multiplicative uncertainties, tolerances, Hessian
  and replica uncertainties, reweighting, profiling, impact studies, review checklist) and
  `skills/hep-theory/references/global-fits-theory-inputs.md`; new scripts
  `skills/hep-statistics/scripts/pdf_reweighting.py` and `skills/hep-statistics/scripts/hessian_profiling.py`;
  `covariance_fit.py` gains the `t0` multiplicative mode (fixed prior prediction, optional iterations). Capabilities
  `pdf-reweighting-and-profiling` (S12, tool) and `global-pdf-fits` (S13, documentation: no fit is executed). The
  hep-statistics description names PDF reweighting/profiling and PDF fits; "asymptotics" and "(saying if no shipped
  tool covers it)" were trimmed (unpinned). Live routing pending approval. Routing set S12-S13 (4 cases).

## 0.35.0 (2026-10-23)

Minor release, contracts 3.10.0 (unchanged). It adds the sixth module of hep-theory's hadron-structure plan: small-x
physics and saturation (Th19), and exclusive processes, GPDs and diffractive DIS (Th20).

**Before you upgrade:** nothing to migrate. `dipole_lo.py` needs SciPy (core stack); `exclusive_kinematics.py angles`
rejects an off-shell recoil.

- hep-theory, hadron structure phase 6 (Th19 small x, Th20 exclusive processes and GPDs):
  `skills/hep-theory/references/small-x-and-saturation.md` (dipole factorization, GBW model, BK/JIMWLK and running
  coupling as rules, nuclei, status labels) and `references/exclusive-and-gpd.md` (DVCS kinematics, BMK and Trento
  azimuths, GPD properties and sum rules, diffractive DIS); sources read in full text 2026-10-23. New scripts
  `skills/hep-theory/scripts/dipole_lo.py` (SciPy, core stack) and `skills/hep-theory/scripts/exclusive_kinematics.py`;
  `sum_rules.py` GPD rules (`gpd-integral:<F>`, `gpd-ji`). Capabilities `small-x-saturation` (Th19) and
  `exclusive-and-gpd` (Th20); routing cases (4).

## 0.34.0 (2026-10-23)

Minor release, contracts 3.10.0 (unchanged). It adds the fifth module of hep-theory's hadron-structure plan: SIDIS,
fragmentation functions and TMDs (Th18), with a Gaussian-ansatz TMD theory profile.

**Before you upgrade:** nothing to migrate. `profiles/registry.json` lists one more theory profile and is close to its
3072-byte budget.

- hep-theory, hadron structure phase 5 (Th18, SIDIS and TMDs): `skills/hep-theory/references/sidis-and-tmd.md` (Trento
  conventions, SIDIS structure functions, collinear SIDIS at LO, TMD factorization rules, Gaussian ansatz, Sivers sign
  change, Drell-Yan q_T) and `references/fragmentation-functions.md` (sum rule, flavour assumptions, sets, spin and TMD
  FFs); sources read in full text 2026-10-23. New scripts `skills/hep-theory/scripts/sidis_kinematics.py` and
  `skills/hep-theory/scripts/tmd_gaussian.py`; `sum_rules.py ff-momentum`. Capability `sidis-and-tmd` (Th18); routing
  set Th18 (3 cases).
- Theory-domain profile `theory:tmd-gaussian-lo` (Gaussian-ansatz SIDIS F_UU,T and Cahn term, Sivers asymmetry with
  the SIDIS -> Drell-Yan sign change as a cited rule, Drell-Yan q_T shape; benchmark Anselmino et al. Eqs. 38-39 and
  64-67), registered in `profiles/registry.json`.

## 0.33.0 (2026-10-23)

Minor release, contracts 3.10.0 (unchanged). It adds the fourth module of hep-theory's hadron-structure plan:
polarized DIS (Th17), and the first two hadron-structure theory-domain profiles (DIS parton model with the O(alpha_s)
F_L; LO Drell-Yan with the O(alpha_s) angular coefficients and Lam-Tung).

**Before you upgrade:** nothing to migrate. `profiles/registry.json` lists two more theory profiles.

- hep-theory, hadron structure phase 4 (Th17, polarized DIS): `skills/hep-theory/references/polarized-dis.md` (g_1, g_2,
  asymmetries and depolarization factors, Bjorken, Ellis-Jaffe, Burkhardt-Cottingham and ELT sum rules, MS-bar/AB/JET
  schemes of Delta Sigma; sources read in full text 2026-10-23) and polarized rules in `sum_rules.py` (`g1-moment:p|n`,
  `bjorken-lo`, `ellis-jaffe:p|n`). Capability `polarized-dis` (Th17); routing set Th17 (2 cases).
- Theory-domain profiles `theory:dis-parton-model` (LO F_2 and the O(alpha_s) F_L derived in SymPy from the Moch,
  Vermaseren, Vogt coefficient functions; synthetic only) and `theory:drell-yan-lo` (LO cross section; O(alpha_s)
  angular coefficients and the Lam-Tung relation from Peng et al.'s quark-axis representation; benchmark Peng et al.
  Eq. 10), registered in `profiles/registry.json`.

## 0.32.0 (2026-10-23)

Minor release, contracts 3.10.0 (unchanged). It adds the third module of hep-theory's hadron-structure plan: nuclear
targets and nuclear PDFs (Th16).

**Before you upgrade:** nothing to migrate. `nuclear_combination.py combine` requires `"grid_kind": "bound-proton"` in
its parton file and refuses average-nucleon grids; `ratio` refuses a replica set over an external proton set and needs
the set's `prescription` for replica sets.

- hep-theory, hadron structure phase 3 (Th16, nuclear targets): `skills/hep-theory/references/nuclear-parton-effects.md`
  (per-nucleon conventions, isospin combination, isoscalar and deuteron corrections, the conventions of EPPS21,
  nNNPDF3.0, nCTEQ15 and nCTEQ15HQ, member-by-member nuclear ratios, nuclear effects by x region, non-nPDF effects;
  sources read in full text 2026-10-23), an nPDF section in `pdfs-and-lhapdf.md`, and
  `skills/hep-theory/scripts/nuclear_combination.py` (`combine`, `ratio`, `convert`). Capability
  `nuclear-parton-effects` (Th16); routing set Th16 (3 cases).

## 0.31.0 (2026-10-23)

Minor release, contracts 3.10.0 (unchanged). It adds the second module of hep-theory's hadron-structure plan:
Drell-Yan (Th15).

**Before you upgrade:** nothing to migrate. `drell_yan_lo.py xsec` implements photon exchange only and refuses Z
exchange; its `frames` subcommand refuses angular parameters outside the allowed domain (exit 1).

- hep-theory, hadron structure phase 2 (Th15, Drell-Yan): `skills/hep-theory/references/drell-yan.md` (LO cross
  section derived from PDG 2026 cross-section formulae; x_F definitions and rapidity frames; angular coefficients,
  Collins-Soper and helicity frames, frame-invariant combinations, Lam-Tung; NLO and resummation as rules; sources read
  in full text 2026-10-23) and `skills/hep-theory/scripts/drell_yan_lo.py` (`xsec` for photon exchange, Z exchange
  refused; `convert`, `frames`, `lam-tung`, `coefficients`). Capability `drell-yan` (Th15); routing set Th15 (4 cases).

## 0.30.0 (2026-10-23)

Minor release, contracts 3.10.0. It adds the first module of hep-theory's hadron-structure plan: unpolarized inclusive
DIS (Th14), with an entry page for the hadron-structure modules that follow.

**Before you upgrade:**
- **Contracts 3.10.0 (additive):** 13 new core convention keys for hadron-structure predictions, also listed in the new
  core vocabulary `conditional_convention_keys`; the theory-spec completeness warning skips them. A 3.9 reader warns
  on the new keys and its comparison gate treats them as not comparable.
- **Routing:** the hep-theory description names hadron structure (DIS, Drell-Yan, nPDFs, TMDs, small-x, GPDs) and no
  longer lists "units", "couplings", "scales" or "(its HEPData, CSV or FITS table)". Static routing passes; the live
  routing run is pending the maintainer's approval.
- **New out-of-v1 notices:** model calculations of PDFs, TMDs and GPDs (`hadron-models`), quarkonium production
  (`quarkonium-production`), jets in lepton-hadron scattering (`jets-in-dis`).

- hep-theory, hadron structure phase 1 (Th14, unpolarized inclusive DIS): new entry page
  `skills/hep-theory/references/hadron-structure-essentials.md` (registered hub; modules B-H marked planned) and
  `skills/hep-theory/references/dis-structure-functions.md` (NC photon, gamma-Z and Z, CC, neutrino; LO quark-parton
  model; heavy-quark schemes and thresholds, Georgi-Politzer target-mass corrections and higher twist as rules); sources
  read in full text 2026-10-23 (PDG 2026 Structure Functions review, Schienbein et al. 2008). New scripts
  `skills/hep-theory/scripts/structure_functions_lo.py` (LO F_2, xF_3, sigma_r and d2sigma/dx dy, dx dQ^2 from
  user-supplied parton values; every electroweak, sign and target convention an input; exit 2 on unusable input) and
  `skills/hep-theory/scripts/sum_rules.py` (momentum, number, Adler and GLS LO integrals with a convergence estimate and
  the extrapolations outside the table reported separately). Tests on constructed inputs only; they do not establish
  physical validity.
- Contracts vocabulary: 13 new core convention keys (`target_normalization`, `exchanged_bosons`, `electroweak_scheme`,
  `em_coupling`, `structure_function_signs`, `heavy_quark_scheme`, `factorization_scheme`, `target_mass_treatment`,
  `polarization_convention`, `xF_definition`, `rapidity_frame`, `azimuth_convention`, `log_accuracy`); additive, the
  contracts version moves to 3.10.0 at release. **Before you upgrade:** an older reader warns on these keys and its
  comparison gate treats them as not comparable.
- Capability map: `dis-structure-functions` (Th14, tool, in v1); out-of-v1 notices `hadron-models`,
  `quarkonium-production`, `jets-in-dis` with routing cases. Routing: the hep-theory description names hadron
  structure (DIS, Drell-Yan, nPDFs, TMDs, small-x, GPDs); "units", "couplings", "scales" and the "(its HEPData, CSV or
  FITS table)" parenthesis were trimmed (unpinned phrases). Static routing check passes; the live routing run is
  pending the maintainer's approval (paid calls). Routing set Th14 (8 cases).

## 0.29.0 (2026-10-23)

Minor release, contracts 3.9.0 (unchanged). It adds hep-theory's cosmic-ray phenomenology (Th13) with every source read
in full text, and architecture step 1: a wiring lint that keeps each skill's hand-kept lists in step.

**Before you upgrade:**
- **Removed:** `skills/hep-measurement/references/data-pipelines.md`, a pointer since 0.7.0; its content is in
  hep-computing's `analysis-data-pipelines.md`.
- **New static check `wiring`** (`tools/check_wiring.py`): a reference page not reachable from its skill's Resources
  table, entry routing part or a registered hub, a wrong README count or a misfiled CLI script now fails
  `run_all_checks.py --part static`. Adding a topic: `docs/maintenance.md`, "Adding a topic".
- **Routing:** the hep-theory description names cosmic-ray propagation and solar modulation (live routing on the 82
  cases that involve hep-theory: Claude 76/82, no regression against main; Codex 79/82).
- **CI:** the AMS-optionality job runs only the plan's modules in its suites (CI plan 1.1.0).
- **Budgets:** Resources tables may be 1.5-3 KB; the SKILL.md test limit is the budget's 12,288 B.

Sources (Th13): the three cosmic-ray pages' sources, first read through a summarizing fetch, were re-read in full text
(49 arXiv PDFs at the cited versions, the ICRC proceedings, the two Bartels sources) and every attribution, locator and
number was checked; about 30 statements were corrected (wrong locators, overstated or misread findings, author
initials and order) and the pages now carry the read level "full text, 2026-10-23" (VALIDATION TH13-SOURCES, ledger
`documentation_fixes` TH13-SOURCES). The DRAGON2 D_pp prefactor and beta^eta form, previously "not read", are now cited
(App. C.8-C.9); the "factor 2" LIS claim from an unopened 2005 paper was dropped. Journal references and all 16 DOIs on the
sources list were then confirmed at arXiv, INSPIRE-HEP and Crossref. Closed afterwards: the HAWC diffusion
coefficient (Table 1) and the Wilcox L and R tilt-model assumptions (the observatory's page) are now cited, the
antiproton "no newer determination" search is refreshed (2026-10-23), the 2021 AAfrag comparison is cited, and the
opt12/opt22 origin and Weinrich label differences between papers are noted. The Planck 2018 annihilation bound
(Sect. 7.9, Eq. 89c) is cited on the new-physics page, and Usoskin et al. 2005 (read from the authors' copy) again
supports the LIS factor-2 and linear-conversion statements (App. A, Eq. A4); no listed source remains unread.

Routing (T2): the hep-theory description names "cosmic-ray propagation and solar modulation" (1,020 of 1,024
characters; room made by dropping three phrases no routing case pins: "importing", "truncation", "and its global
analyses"). A new English case `th13-mod-2` (solar modulation) and the trigger term "cosmic-ray propagation" on
`th13-codes-1` pin it; 425 routing cases. Live routing (decision D7) on the 82 cases that involve hep-theory: Claude
76/82 (the misses are cases that missed before the change; a control on main shows no regression), Codex 79/82
(`evals/routing/README.md`).

CI: the AMS-optionality job is selected like the units shards. A pull request's plan (`tools/ci_plan.py`, plan 1.1.0)
lists `ams_optional_modules`, the selected test modules that are in that check's suites; the part runs when the list is
not empty, and `tools/check_ams_optional.py --plan` reruns only those modules (its fixed steps, a few seconds, always
run; an unselected suite is reported as skipped). Before, a bounded pull request never ran this check at all, even
when it changed modules in its suites, and a full one ran all of it. Profile changes name `part:ams-optional` in the
impact map, so they run every suite, and so do full plans and changes to `check_ams_optional.py` (now CI tooling). The
gate (`tools/reconcile_check_runs.py --plan`) fails an AMS-optionality run that did not run exactly the planned modules.

Removed: `skills/hep-measurement/references/data-pipelines.md`, a "(moved)" pointer since 0.7.0 (its removal release
0.29.0 was recorded in `tools/wiring_known_gaps.json`). The three hep-computing links to it now point to
`analysis-data-pipelines.md` (where the material moved) or, for the physics rules, to hep-measurement's
`analysis-design.md` and `weights-normalization.md`; the hep-measurement README counts twelve references.

Budget decisions D1-D3 and the last routing gaps of architecture step 1 (B4b):

- hep-authoring: the papers guide's "Reference files" section is now "Reference index" (same bytes), so the entry
  routing part names the reference index (2,377 -> 2,512 B), and the index is a registered hub. The 17 hep-authoring
  pages it routes to are reachable; `tools/wiring_known_gaps.json` lists no gap.
- D1: the Resources table limit (B-02, `tests/skills/test_routing_tables.py`) is 1.5-3 KB, up from 2.5 KB; B-03
  (SKILL.md plus entry reference, 25,600 B) stays the binding budget.
- D2: one SKILL.md size limit: the routing-table test reads `skill_bytes_target` (12,288 B) from
  `tools/measure_entrypoints.py` instead of its own 11,264 B, and honours `tools/budget_exceptions.json` waivers up to
  the 16,384 B hard limit; `docs/maintenance.md` says so.
- D3: B-03 margin restored to about 0.9 KB in the two skills that were at the limit (hep-measurement 11 -> 935 B,
  hep-statistics 19 -> 904 B). hep-measurement's guide condenses its script, asset and example lines (details stay
  in each script's `--help` and the README) and drops two lines that repeated SKILL.md (the blinding invariant) and its
  own handoff table; hep-statistics' core/stats guide keeps short fit-verdict and toy-tail rules and moves their
  detail to "Conventions in detail" in `core-stats-commands.md`.

Theory (Th13): cosmic-ray propagation and astroparticle phenomenology in hep-theory. Guidance on three pages and one
helper script; no propagation code is run and no fit to real data is tested.

- **`skills/hep-theory/references/cosmic-ray-phenomenology.md`**, the second propagation page: GALPROP, DRAGON2 and
  USINE and their diffusion-coefficient conventions (reference rigidity, beta^eta, units) and the reacceleration
  relation D_pp D_xx; transport degeneracies, benchmark families and halo-height determinations; the production
  cross-section sets (Webber family, Silberberg-Tsao, GALPROP opt12/opt22, the DRAGON2 recipe, renormalized OPT sets)
  with the sizes of their differences, the nuisance schemes in use (normalization-slope-shape with Gaussian priors,
  per-element normalization and slope with flat priors, sets as model alternatives), antiproton and secondary e+-
  production alternatives; the nuisance blocks hep-theory supplies to a global fit and how they travel in the
  theory-spec and prediction artifacts (statistics stay in hep-statistics). Sources: about 50, read 2026-10-20
  through a summarizing fetch, so under hep-citations' rule they are unverified (snippet level) until re-read in the
  primary source; the pages say so, and the unverified items are listed.
- **`references/solar-modulation-models.md`**: energy-dependent, empirically modified, charge-sign and drift
  (extended force-field) and numerical models; LIS dependence and recalibration of phi series; heliospheric inputs
  (tilt-angle models, averaging window, lag); polarity definition; aligning a model with monthly or Bartels-rotation
  data.
- **`references/cosmic-ray-new-physics.md`**: dark matter to antiprotons (how L, halo profile, local density,
  transport family and modulation move a signal; the reassessed antiproton excess as an example block) and to
  positrons, pulsars, and the checks before stating an interpretation. Interpreting an excess with a dark-matter
  model and global fits that run a propagation code stay outside v1.
- **`skills/hep-theory/scripts/bartels_rotation.py`**: dates to Bartels rotation numbers and back (27-day rotations from
  1832-02-08, WDC Kp/Ap format description; rotation 2426 = 2011-05-15 checked against the Caltech ACE table), and
  rotation averages of a daily heliospheric input with a declared lag and minimum coverage (exit 3 below it); dates
  must be YYYY-MM-DD (timestamps refused), a byte-order mark is accepted.
- Wiring: hep-theory Resources row and README; pointers from `cosmic-ray-propagation.md`; capability map
  (`cosmic-ray-propagation` gains Th13) and matrix row; five routing cases (set Th13); tests `test_bartels_rotation.py`,
  `test_cosmic_ray_phenomenology_th13.py` and the CLI-robustness inventory entry.

Maintenance (architecture step 1): a wiring lint for adding a topic. No schema, contracts, file moves or description
changes.

- **`tools/check_wiring.py`** (static check `wiring`): every reference page one step from its skill's Resources table
  or entry routing part, or two steps through a registered hub page (R1; a "(moved)" pointer page is exempt until
  its recorded removal release); `NO_INPUT_FILE` reasons are strings and name no script that reads a file argument
  (R2); README counts match their files (R3); with `--since REV`, added pages and scripts are named under
  Unreleased and a new capability id has a matrix row (R4). Report mode: exit 1 only on a gap not listed in
  **`tools/wiring_known_gaps.json`** (hubs, pointer releases, README count patterns and the existing gaps; it only
  shrinks). Tests in `tests/tools/test_check_wiring.py`; checklist "Adding a topic" in `docs/maintenance.md`.
  `tools/reference_inventory.py` does not count the known-gaps file as citing the pages it lists.
- Routing fixes that add no SKILL.md or entry-reference bytes (B4a): hub pages registered (hep-theory
  `cosmic-ray-propagation.md`, so the two Th13 pages it links are reachable; hep-ml `deep-learning-guide.md`;
  hep-computing `agile-development-guide.md`, `task-authoring-guide.md`, `batch-scheduling.md`; hep-detector
  `detector-simulation.md`; hep-authoring `academic-papers-guide.md`, `academic-diagrams-guide.md`), and README counts
  corrected (hep-computing 35 references and 18 helpers, hep-ml 42, hep-statistics 13 references). The 17 hep-authoring
  pages reached only through its reference index stay known gaps until that index is one step away (a Resources or
  entry-reference change, pending the budget decisions).
- CLI dictionary (R2): three scripts that read a file named by an argument move from `NO_INPUT_FILE` to
  `MISSING_FILE_ARGS`, so a missing file is tested: `tag_and_probe_efficiency.py` (`--probes`, `--bins`; it already
  refused with a JSON status), `estimate_training_memory.py` (a plan file; JSON status `rejected` with `--json`) and
  `solar_modulation_force_field.py` (`--lis-table`), which now prints every invalid-input error as a JSON object with
  status `failed` and `error_kind` `invalid-input` on stdout (usage still on stderr, exit 2); its CLI-contract case
  gains a malformed-table check.

## 0.28.0 (2026-10-23)

Minor release, contracts 3.9.0. It completes the cross-artifact check's Shrink by removing the suites that 0.27.0
deprecated.

**Before you upgrade:**
- **Removed:** `model-card` and `run-lineage`, model-only bundles (`--mode model`) and result bindings (`--results`,
  `--project`).
- **Refusals:** a context, bundle, CLI option or report that uses them is refused with the reason. Reproduce such
  reports with 0.27.x.
- **Remaining:** the check runs `counting-chain` (frozen) and `ratio-subset`, and stays experimental and advisory.

- **Cross-artifact check: `model-card` and `run-lineage` removed (value gate Shrink, architecture section 13.4).**
  - **Removed:**
    - `contracts/analysis_checks/model.py` and `runs.py`, and their suites (every version);
    - the model-card pairing contract and the result-binding schema;
    - model-only bundles (`--mode model`), `check --results` and `--project`;
    - the permit's post-execution checks.
  - **Reports:** they are now always pre-execution.
  - **Readers refuse the removed formats** with the reason, and every refusal names 0.27.x as the release that still
    reads them (`docs/dev/cross-artifact-check/refusal-matrix.md`):
    - `bundle.removed` at freeze;
    - `definition.suite_removed` at check;
    - a usage error for `--results` and `--project`;
    - `permit.report_post_execution_removed` for a post-execution report.
  - **Registry:** the 9 rule versions are retired. Their V-case parts are `not-run` with the removal recorded.
  - **Docs:** the skill references no longer teach them. Preservation now asks for the run and merge records.
  - **Kept:** `counting-chain` (frozen), `ratio-subset`, `custody.py`, and the separate pyhf SR/CR model-card adapter.

## 0.27.0 (2026-10-23)

Minor release; contracts unchanged (3.8.0). It deprecates two suites of the experimental cross-artifact analysis check
after the value gate's Shrink decision.
- **Deprecated:** `model-card` and `run-lineage`, together with `--mode model`, `--results` and the result binding.
  They are removed in 0.28.0, so reproduce such reports with 0.26.x or 0.27.x.
- **Kept:** `counting-chain` (frozen) and `ratio-subset`.

- **Cross-artifact check shrunk: `model-card` and `run-lineage` are deprecated (value gate Shrink).**
  - **Measurement:** the value gate, re-measured on 0.26.0, still found no error the checker catches that the
    closure tests and contract checks miss (I = 0 of 28, AI-planted; `docs/dev/cross-artifact-check/
    decision-value-gate.md`).
  - **Decision:** the maintainer chose the architecture's Shrink.
    - `counting-chain` is kept but frozen (no new rules).
    - `ratio-subset` is kept.
    - `model-card` and `run-lineage` (with `--mode model`, `--results` and the result binding) are deprecated now and
      removed in the next minor release.
  - **Notice:** the check CLI prints a deprecation note on stderr when a context selects them; reports are unchanged.
    The registry marks their rules `deprecated`.
  - **Reproducing reports:** reproduce such reports with 0.26.x.
  - **Unchanged:** `custody.py` stays under the assurance-plane exemption. Every rule stays in shadow mode, and the
    check stays experimental.
## 0.26.0 (2026-10-23)

Minor release, contracts 3.8.0: the cross-artifact analysis check's Phase 2 (releases R2 and R3 together) and
selective pull-request CI. The check stays experimental and in shadow mode; reports are advisory.

**Before you upgrade**
- **The stable 1.1.0 suites are now the default.**
- **1.0.0 suites:** they give `check.rule_not_run` for every fixed rule:
  - `r-rep.repetition`, `r-ratio.correlation` and `r-comp.factor_values`;
  - `r-aux.use`;
  - `r-run.binding`, `r-run.blinding` and `r-run.campaign`.

  So a 1.0.0 counting-chain, ratio-subset, model-card or run-lineage check is `incomplete`. **Reproduce 1.0.0 results
  with hep-research 0.25.x.**
- **Converting frozen work:** convert a frozen 1.0.0 context with
  `contracts/migrate.py --convert check-context=context-1.0.0-to-1.1.0`. A context with `required: false` is refused
  and needs manual completion.
- **Bundles frozen with 0.25.x:** they show lock differences (rule registry, effect catalog) and are reproduced from
  their snapshots (`--snapshots`).
- **Spec vocabulary:** `response_corrections` gains `cutoff_transmission`, `survival` and `fragmentation_feeddown`
  (additive). Under the 1.1.0 rules every correction a recipe step applies must be described in the spec (only
  `bin_width` is exempt).
- **AMS-02 example:** the flux-ratio example spec now describes the corrections its recipe applies.
- **Older readers:** a 0.25.x reader refuses check-context 1.1.0, result binding 1.1.0 and registry 1.2.0 as invalid
  input.

- **Cross-artifact check, release R3: stable 1.1.0 suites, the new default.**
  - **Suites:** `counting-chain`, `ratio-subset`, `model-card` and `run-lineage` 1.1.0 carry every R2 and R3 rule fix.
    `check-report` accepts them and refuses the `1.1.0-dev.N` pre-releases.
  - **Conversion:** `migrate.py context-1.0.0-to-1.1.0` now moves a context to 1.1.0.
  - **1.0.0 suites:** they still give `check.rule_not_run` for every fixed rule. Reproduce 1.0.0 results with
    hep-research 0.25.x.
- **Cross-artifact check: full mutation testing (V76), and the report check refuses hand-edited states.**
  - **Operators:** all nine mutation operators (relabel, rename, copy, copy+perturb, drop, loosen, toggle-optional,
    reorder, edit-report) run on the chain, reduced, ratio and model cases. Every invariant holds.
  - **Report check:** edit-report showed that `permit.py` accepted a report whose failing states were edited to
    satisfied with a recomputed summary. The report check now also requires each obligation's state to match its
    reason code under the rule's outcome contract (`permit.report_inconsistent`).
  - **Remaining gap:** an edit that also uses valid reason codes needs the report to be re-judged (the assurance plane,
    design only).
- **Cross-artifact check, release R3: a correction a step applies must be in the spec (G1, DR-8, V86), and the factor
  obligation no longer depends on the mapping key (G14, V87).** The new rule `r-real.undescribed` runs on generator
  `counting-chain-obligations` 1.1.0 and the effect catalog 1.1.0, in the suites `1.1.0-dev.5`.
  - **Rule:** every effect a recipe step applies must be described:
    - background by a non-empty `backgrounds` block (`no_backgrounds_reason` with an applied background contradicts it);
    - exposure, luminosity and livetime by the observable's normalization kind;
    - any other effect by a spec correction of exactly that category;
    - `bin_width` needs nothing.
  - **Scope:** per the maintainer's decision, every catalog effect except `bin_width` is `description_required`.
  - **G14:** the generator builds the factor obligation for a table bound under the composition's parent or any child
    key.
  - **Catalog compatibility:** coverage contracts written for catalog 1.0.0 still read; the version check is now SemVer
    compatibility, not equality.
  - **Vocabulary:** `response_corrections` gains `cutoff_transmission`, `survival` and `fragmentation_feeddown`.
  - **AMS example:** the AMS-02 flux-ratio example spec now describes the livetime, cutoff fraction, survival and (exact
    zero) fragmentation feed-down corrections its recipe applies; its artifacts are regenerated.
  - **Lock pins:** bundles frozen against catalog 1.0.0 show a catalog lock difference and are reproduced from their
    snapshots.
- **CI plan: a changed test helper selects the tests that import it.** A non-test `.py` file under `tests/` (for
  example `analysis_check_cases.py`) now selects every test module that imports it by name. The impact map listed
  the helper but not all of its importers, so three of them would have been skipped. A helper that no test module
  imports by name gives the full run.
- **CI: pull requests run only the checks their changes need.** A new `plan` job (`tools/ci_plan.py`) maps the
  changed files through the impact map in `contracts/rules/registry.json` to test modules and check parts. Each checks
  job runs `run_all_checks.py --plan`, and a job with nothing selected skips installing and still writes its record.
  The `checks-complete` gate recomputes the plan, and `reconcile_check_runs.py --plan` fails a run made under another
  plan, a part whose selection disagrees with the plan, or shards that do not cover exactly the selected modules.
  - **Full-run fallback:** a file outside the plugin, CI tooling, a path no impact group covers, or an unreadable
    diff gives the full run. Pushes to main, the weekly and manual runs stay full.
  - **Example:** a cross-artifact rule fix like #228 runs 12–18 test modules and the static part instead of every
    module and the AMS-optional part.
  - **Limit:** `check_ams_optional.py` now has its own 1200 s limit (it had reached 600 s on CI runners).
  - **Tests:** `tests/tools/test_ci_plan.py`.
- **Cross-artifact check: Phase 2 may start.** The maintainer changed the value gate's decision from Stop to
  Continue (`docs/dev/cross-artifact-check/decision-value-gate.md`). The measurement is unchanged (no incremental
  detection in 28 AI-planted errors) and the gate is not passed, so every rule stays in shadow mode and the check
  stays experimental until Phase 2 releases its fixes. No behavior change.
- **Cross-artifact check, release R2 formats (Phase 2).** check-context 1.1.0 removes `required` from roots and ratio
  roots (DR-2: deferral only through an exception) and is paired with suites at or above 1.1.0 (`bundle.context_version`
  at freeze, input-invalid at check); a 1.0.0 context keeps the 1.0.x suites. Every suite exists as the pre-release
  `1.1.0-dev.1` with the 1.0.0 rules, so outcomes do not change. `contracts/semver.py` reads SemVer pre-releases
  (`parse_full`, `is_prerelease`, `precedence`) while `parse` and ranges stay release-only. The rule registry schema
  1.2.0 keys rules by (rule_id, version) and keeps retired versions listed. `migrate.py` converts a frozen context with
  `context-1.0.0-to-1.1.0` (V90) and refuses a deferred root. V77-V90 are registered. A 0.25.1 reader refuses a 1.1.0
  bundle as invalid input.
- **Cross-artifact check, input checks of check-context 1.1.0.** A 1.1.0 context is input-invalid (refused at freeze)
  for a malformed factor table or tolerance (`calibration.shape`, G16), two different bundle coverage contracts for one
  table (`coverage.duplicate_contract`, G15), a shared parameter inside one model (`context.shared_within_model`,
  G12), and a blank or placeholder root unit (`context.unit_placeholder`, G22). 1.0.0 contexts are not judged by
  these checks. Probes G2, G12, G15, G16 and G22 now pass; V78, V80, V81, V89 and the G16 part of V79 pass.
- **Cross-artifact check, first rule fixes: outcomes no longer depend on input order (G3, G17, V77).**
  `r-ratio.correlation` 1.1.0 reads every complete validation record for a claim, so one contradicting record gives
  `violated` whatever the item IDs (1.0.0 took the first record by ID). `r-rep.repetition` 1.1.0 reads every
  `partition_exclusive` declaration naming both scopes, so one contradicting declaration gives
  `check.exclusion_contradiction` and every such declaration is listed. Rules are dispatched by a per-rule version
  table; the rule registry moves to 1.2.0, with the two 1.0.0 entries marked `retired` beside the new `changed` 1.1.0
  entries. The fixed rules ship in the pre-release suites `1.1.0-dev.2`, and `migrate.py context-1.0.0-to-1.1.0` now
  moves each suite to the newest installed 1.1.0 version. **The stable 1.0.0 suites now give `check.rule_not_run` for
  these two rules** (P3: an old version is never run with new code), so a 1.0.0 counting-chain or ratio-subset check is
  `incomplete`. To reproduce a 1.0.0 result, use hep-research 0.25.x (release R1). Measured on the Phase 0 comparison
  set (403 obligations): on 1.0.0 only the 96 `r-rep.repetition` and 3 `r-ratio.correlation` obligations change, all to
  `rule_not_run`; on dev.2 only G3 changes (both orders are now `violated`).
- **Cross-artifact check: a factor table no longer chooses its own tolerance (G4, DR-6, V79).**
  `r-comp.factor_values` 1.1.0 ignores the table's `tolerance`. The relative tolerance is 1e-9 unless the table
  declares `significant_digits` d (an integer from 1 to 17; shape-checked for 1.1.0 contexts) and every value of the
  relation has at most d significant digits. It is then Σ|power| · ½·10^(1−d), counting the parent's power as 1, which
  bounds the effect of rounding every value to d digits. A declaration that the values contradict is not used. Each
  outcome reports the tolerance it used and its basis. The rule ships in the suites `1.1.0-dev.3`, and the 1.0.0
  suites give `check.rule_not_run` for it. On the Phase 0 comparison set, on dev.3 only the G4 case changes (a
  tolerance of 0.6 no longer hides 3.0 against 1.0 × 2.0); on 1.0.0, the 4 `r-comp.factor_values` obligations also
  become `rule_not_run`.
- **Cross-artifact check: a copied observation file is the same observation (G5, DR-3, V85).** `r-aux.use` 1.1.0
  identifies an auxiliary observation by its source identity plus pointer instead of the item ID. The source identity
  is an artifact envelope's `artifact_id`, or otherwise the item's frozen canonical digest (the bytes for a non-JSON
  file). A copy bound under a second aux_id is therefore `check.aux_repeated`. Values are never compared, so a copy with
  one key added is still a different source (a known limitation). The rule ships in `1.1.0-dev.3` (the model-card suite);
  the 1.0.0 suite gives `check.rule_not_run` for it.
- **Cross-artifact check: blinding by lineage and the project's blinded list; declarations stay flagged (G7, G13, G8,
  A3; DR-7, DR-9, DR-1; V83, V84, V88).**
  - **G13, `r-run.blinding` 1.1.0:** blinding applies when the spec's flag says so or when the project's `blinded`
    list names the spec's `artifact_id`.
  - **G7, `r-run.blinding` 1.1.0:** a blinded result is permitted by the lineage of the run that produced it, never
    by its own status label. Every data leaf must be a dataset record with dataset status `synthetic` or
    `simulated`; otherwise the project's `allowed_outputs` must name the result.
    - No data leaf gives `check.lineage_no_data`.
    - A leaf without a dataset status gives `check.lineage_status_unknown`.
    - A result no run produced, including a campaign result until G6, gives `check.blinding_label_only`.
    - All three are unverified.
  - **G8, `r-run.binding` 1.1.0:** the binding's own `asserted_by.kind: person` no longer removes the declaration
    flag.
  - **A3, check-context 1.1.0:** an outcome that read a coverage contract supplied by the bundle is
    declaration-based (`coverage-contract:<table_id>`).
  - **G6, `r-run.campaign` 1.1.0 and result binding 1.1.0 (V82):** each campaign in the binding lists its `inputs`
    with their sources. It is campaign-recorded only when every input matches its source and at least one is an
    analysis item.
    - A digest mismatch gives `check.closure_mismatch` (violated).
    - Missing inputs or no analysis item is unverified.
    - Campaign results are judged for blinding through these inputs.
    - An installed 0.25.1 refuses a 1.1.0 binding as invalid input.
  - **Suites:** these rules ship in `1.1.0-dev.4`. The 1.0.0 suites give `check.rule_not_run` for the three run rules.

## 0.25.1 (2026-10-22)

Patch release: the cross-artifact check's value gate and the owner's Stop decision; no artifact contract change
(contracts 3.7.0) and no behavior change.

- **The cross-artifact analysis check is experimental.** Its value gate (`docs/dev/cross-artifact-check/
  decision-value-gate.md`; harness in the repository's `evals/cross-artifact-value-gate/`) found that it caught none
  of 28 AI-planted errors that closure tests and contract checks missed. The owner chose to stop: the checker code is
  frozen, no suites are added, and the README, the skill references that teach `freeze` and `check`, and
  `review_measurement_spec.py --check-bundle` now say it is experimental. Behavior is unchanged.

## 0.25.0 (2026-10-22)

Phase 0 of the cross-artifact check architecture (`docs/dev/cross-artifact-check/`, release R1): foundations of the
opt-in analysis check. No rule outcome changes: the same 403 obligations over 22 cases give the same state and
reason as on 0.24.1. Every rule stays in shadow mode.

- **Rules run only at their own version.** The check dispatches rules by (rule_id, version); an obligation whose rule
  version this checker does not implement is unverified (`check.rule_not_run`) instead of being evaluated with other
  code. Suites name a supported obligation generator (freeze refuses another one, `bundle.generator_unsupported`),
  and input checks are enabled per check-context version.
- **Rule registry 1.1.0.** Each rule version records the source digest of its code (`source_sha256`);
  `rule_registry.py check` fails when the code changes without a new version. New V cases V72–V76.
- **The status agrees with the exit code.** A report with a missing dependency or with definitions that differ from
  its semantic lock is never `complete` and exits 3.
- **Snapshots are on by default.** `freeze` stores the pinned definitions in `<root>/.hep-research/snapshots/` and
  lists the bundle in `<root>/.hep-research/bundles.json` (`--no-snapshots` turns this off); `check` uses that store;
  `analysis_check.py snapshots gc` deletes only unreferenced snapshots (dry run unless `--apply`). Bundles frozen
  earlier without snapshots now report `lock_differences` (the registry changed) and are reproduced with the
  release that froze them.
- **Report identity.** The checker identity covers every plugin module loaded at run time; the generator digest
  covers the generator, the model-card subjects and the effect catalog; `assessment.plugin_release` names the
  release.
- **`permit.py check-report` refuses more without a rerun:** `permit.report_dependency_missing`,
  `permit.report_lock_differences`, `permit.report_prerelease_suite`, `permit.report_inventory_mismatch` (a report
  whose obligations or suites are not the bundle's frozen inventory).
- **Renamed code-name identifiers** (DR-15): `docs/dev/v6.3/` is now `docs/dev/cross-artifact-check/` (a forwarding
  README stays at the old path), the `test_v63_*` modules are `test_analysis_check_*` and `tests/core/test_evidence_query`,
  done with `tools/rename_analysis_check_ids.py`.
- **Records:** the architecture (English and Chinese), `decision-architecture.md` (DR-1 to DR-15),
  `decision-value-gate.md` (thresholds proposed, to be confirmed before measuring), `decision-phase0.md`,
  `g21-classification.md`; gap probes G1–G22 (`tests/contracts/test_cross_artifact_check_gap_probes.py`).

## 0.24.1 (2026-10-22)

Patch release: sci-fix evidence and tooling after the improvement plan; no artifact contract change (contracts 3.6.0).
Statistical-results record which core/stats code produced them; every ledger oracle runs weekly with all its backends;
three C3 entries gain an oracle that does not come from a transcribed formula.

- **Statistical-results show which core/stats code produced them.** The seven core/stats CLIs add `trace`
  (`code_paths`, `code_tags`) to their JSON result, and `result_artifact.py`, which wraps that output from another
  process, joins it to the artifact's `provenance` (entries that are not plugin-relative `.py` paths or tags are
  dropped). A future advisory about core/stats code can then decide new statistical-results from the trace. Evidence:
  VALIDATION SCIFIX-TRACE-FORWARD.
- **Every oracle of the sci-fix ledger runs weekly, with all its backends and no skip allowed.** A new
  `ledger-evidence` job in `statistics-validation` (weekly, on demand, on a release tag) runs
  `run_required_backends.py --from-ledger --no-skips` with pyhf, ArviZ and pdg; locally all 56 nodes pass. TH9-MASSES's
  PDG cross-check, which no venv had run, passes on both its parent and its fix (it checks the bundled constants, which
  the fix did not change), so it cannot show the defect: the entry stays D1 with that reason. Evidence: VALIDATION
  SCIFIX-EVIDENCE-CI.
- **Sci-fix evidence: oracles whose expected values do not come from a transcribed formula (no behavior change).**
  DR-WP1-01 gains a Geant4 11.4.3 G4Cerenkov oracle (proton and alpha photon counts frozen with the version stated),
  DR-WP1-02 the Gaussian limit of the Gaisser-Hillas profile at large X_max (arXiv:1811.04660v2 eq. (3.1), p. 5), and
  DR-WP2-06-CALO a toy truth-recovery study over three term sets (PDG RPP 2024 Statistics sec. 40.2); each fails on
  its entry's parent by assertion and passes on the fix. The transcription gap is closed for the three; DR-WP1-01
  moves from D0 to D1. DR-WP2-06-MS keeps the gap: no qualifying source was found, and the grade is left to the
  maintainer. New source scifix:S13 and claims scifix:C31, C32 (VALIDATION SCIFIX-TRANSCRIPTION-ORACLES).

## 0.24.0 (2026-10-22)

- **Independent review: an optional expert slot in round 1, a per-review configuration file, and reviewer identity
  removed from the filter packet (contracts 3.6.0).** All three are off unless asked for; without them every
  allocation, event, packet and report is unchanged bit for bit (the P1 end-to-end review is byte-identical).
  `start --expert-model M` (config `expert`) adds one round-1 slot: an agent of M reads the whole document as a domain
  expert and reports only substantive physics, statistics or method errors (a general statement false in some regime,
  inconsistent reasoning, treatments called equivalent that are not, statements the plugin's own tools contradict),
  never style. In two evaluation runs the substantive errors no reviewer found were such whole-page reasoning errors.
  It is dispatched with the other round-1 slots, has no canaries (the R0 self-check, the read rules and the copy guard
  are its controls), at most two attempts, never escalates, and writes `review_record.json` with the new role
  `expert`: claims, verdicts and findings in the reviewers' shape and evidence bases, no skim, deep list or
  carry-forward; receipt applies the reviewer rules minus coverage, controls and re-review, accepts any evidence basis,
  and adds `finding_without_verdict`. Its findings go to the filter, arbitration, dispose and the report like any
  other; a changed one is rechecked by the design lens in round 2. Being evaluated, not yet recommended. `start
  --own-config` writes the review's configuration to `reviews/<id>/review-config.json` (recorded in `round_started`
  as `config_file`; observe and `check` watch it) instead of the shared file, so concurrent reviews can use different
  settings and no unfinished review blocks another's options. The filter packet's `correction`, `description` and
  `fix` now have the raising slot's id, its reported identity and the model names replaced by `[redacted]`, with the
  counts in the private `filter_ids.json` and the report. Contracts 3.6.0: the config field, the record role and the
  optional `round_started` key (fixtures, templates and example artifacts carry the new version string only).
  Evidence: VALIDATION REVIEW-EXPERT-SLOT.
- **Advisories: OSV timestamps, waivers, regression links; schemas for the ledger and the advisories (sci-fix
  improvement plan C1, C2, C6; F-13, F-17, F-18, F-22).** Advisories carry OSV `published` (first commit, UTC) and
  `modified`. `scifix_advisories.py check` warns, never fails, when an advisory was introduced by another advisory's
  fix commit, until the ledger records the link: CANONICAL-KEY-ZERO-FRACTION is a regression of ML-SPLITS,
  SAMPLE-NAME-DOT-SEGMENTS of ML-CALIBRATION (`regression_of`). Every S1 and S2 entry is named by an advisory or states
  an `advisory_waiver` (seven do: CLS-LOGINTERP, the three triage status fixes, the three scan fixes).
  `docs/evidence/advisories/README.md` records that SFA-2026-012, -013 and -026 to -029 were never published.
  `docs/evidence/schemas/` holds JSON schemas of the ledger and of format /2 advisories, checked in the tests. The
  normalisation rule of C1 (a property or exhaustive test, and the callers listed in the PR) is in
  `docs/maintenance.md`. Evidence: VALIDATION SCIFIX-PLAN-C1-C2-C6.

- **Sci-fix ledger report: transcription rule, structured S3 sources, per-entry sign-off (sci-fix improvement plan
  B2, B5, B7; F-08, F-15, F-16).** `tools/scifix_ledger.py report` lists, read-only: entries below their severity's
  minimum (27), C3 entries whose oracles all compute their expected value from a formula transcribed into the
  repository (DR-WP1-01, DR-WP1-02, DR-WP2-06-CALO, DR-WP2-06-MS; each now says so in `gaps`, grades unchanged until
  the maintainer decides), S1 entries without a sign-off (18: none is signed yet), and S3 entries below their minimum
  (5). Every independence record states `expected_from`; documentation fixes list `sources` (the three whose ledger
  text never itemized them, and the two internal-only warning fixes, state the gap). Evidence: VALIDATION
  SCIFIX-PLAN-B2-B5-B7.
- **Validator: the same efficiency under two namespaces now warns.** A measurement spec listing a bare `efficiency`
  next to `<ns>:efficiency` (or `<ns>:efficiency` next to `<other-ns>:efficiency`) counted the efficiency twice and
  passed with no finding. It now gets the warning `measurement.efficiency_counted_twice_namespaced`; the existing
  `measurement.correction_category_repeated` errors are unchanged, so no artifact changes outcome (no contracts
  change). `correction-chain.md` says what the validator catches and what it cannot (a profile term with another
  name).
- **periodicity_scan.py: the red-noise p-value refits the null on every surrogate (sci-fix PERIODICITY-REFIT, S1,
  advisory SFA-2026-038).** Since 0.14.0 the AR(1) and OU surrogates used phi (or tau) estimated once from the data;
  the lag-1 estimate is biased low on short series, and the global p was anti-conservative (no-signal AR(1) toys,
  n = 50, phi = 0.9: 0.147 rejected at alpha = 0.05 and 0.253 at 0.1; n = 100, phi = 0.9: 0.077 and 0.163). The
  default is now a double parametric bootstrap (`--null-fit refit`, `--inner-surrogates`, default 199) with the
  first-order bias-corrected lag-1 estimate for AR(1); on the same toys every rejection fraction lies within two
  binomial sigma of alpha or below it. `--null-fit once` reproduces the old numbers for the same seed and is labeled
  anti-conservative. The white null is unchanged. Output gains `global.p_single_level`, `global.null_fit` and, with
  the refit, `global.inner_surrogates`; a refit costs N x (M + 1) surrogate series (new cap 4e6). The docstring's
  "conservative" wording and `time-series-inference.md` now state the measured calibration.
- **Fifteen references corrected after review batch 1 and the expert-slot tests (54 issues; VALIDATION
  REVIEW-REFS-4).** Substantive: the track-fit chi^2 uses the measurement covariance (the fitted-residual covariance is
  singular) and the biased residual is positively correlated with the measurement (`core-detector-equations.md`,
  `performance-metrics-and-residual-diagnostics.md`); QGSP_BIC and FTFP_BERT coincide for pions below 12 GeV and
  nucleons from 1.5 to 12 GeV, and the Geant4 convergence gate and scope check are described as what they enforce
  (`geant4-study-protocol.md`, rules G4R-BIC-RANGE and G4R-HP-NEUTRON); era mixing is exact only when every
  era-varying factor is inside the response or the weights (`response-and-forward-folding.md`). Also one-sided p-values,
  the Chernoff condition and the Braun et al. background (`astroparticle-statistics.md`), and 13 earlier expert-slot
  findings in ten references (code1/code4 differences, charge-sign comparisons, harmonic trials, unipolar anode
  signals, induced-charge sign, angle-dependent most probable value, electron-only E/p symmetry, tag-and-probe shapes,
  Bayesian vs profile intervals, Z_A for discovery, non-nested trigger bootstrap). The independent-review reference now
  recommends `--expert-model` with the strongest model alongside the lens slots, and an Opus filter over Sonnet.
  Guidance only.
- **Five more references corrected after the first live review with the 0.23.0 options (42 issues; VALIDATION
  REVIEW-REFS-3).** Ignoring a positive correlation overstates the uncertainty of a difference or ratio, not only
  understates it (`statistical-inference-for-physics.md`); geomagnetic cutoff deliverables use the backtraced maximum
  over the acceptance cone, and the Garwood level is 68.27% (`space-based-direct-detection.md`); measured-value
  notation in the inverse-offset model (`calibration-and-alignment.md`); trigger-weight and luminosity citations
  (`triggers-luminosity-pileup.md`); era checks, `residual.py` scope and Z_A regime (`analysis-design.md`). The
  independent-review reference now recommends `--filter-model` with the live-run numbers. Guidance only.
- **An installed copy of a release keeps its release identity (sci-fix improvement plan A2, F-03).** The plugin
  system writes `.in_use/<pid>` into the root of an installed copy; the code identity counted it as an added file, so
  `plugin_release()` returned `unreleased` on every installed copy (reproduced on 0.21.0, 0.22.0 and 0.23.0), the
  advisory scan treated its artifacts as from an unreleased build, and the protected guard refused every
  qualification with `protected.qualification_other_plugin`. The identity now leaves out `.in_use/` at the plugin
  root only; any other added, missing or changed file still makes the copy another plugin (a nested `core/.in_use/`,
  a module beside runnable assets, a globbed data file). `identity.verify()` also warns
  (`identity.bytecode_unverified`) when `.pyc` files are present, since bytecode is outside the identity; the guard's
  docstring states that limit. Evidence: VALIDATION SCIFIX-PLAN-A2.
- **Advisory check: discriminating keys, stricter ranges, and advisories for code that writes no artifact
  (sci-fix improvement plan A0 and A3; F-01, F-02, F-04, F-05, F-07, F-27).** `scifix_advisories.py check` now
  rejects an advisory whose extension keys cannot show the affected code ran (a key that a listed type's extension
  schema requires, so every artifact carries it, or no key at all): SFA-2026-036 and -037 keyed on `tools`, which
  every `computational-run` has, so a merge job that only ran `hadd` was reported affected. The eleven older
  advisories with such keys are frozen in `NONDISCRIMINATING_ALLOWED` until their migration; none is added. The eight
  advisories whose affected scripts print JSON and write no artifact (SFA-2026-014 to -019, -036, -037) now say so
  (`database_specific.no_artifact`, `outputs`). Ranges: an inverted range (`fixed` at or below its `introduced`), two
  events at one version and a malformed version are problems (a malformed version raised before); a `fixed` release
  must change an affected file against the release before it, and an `introduced` release that already held one
  states `introduced_basis` (added to SFA-2026-002 and -003); an unknown artifact type is a problem. Scan verdicts
  are unchanged in this step.
- **Release manifests of 0.3.0 and 0.4.0, backfilled (sci-fix improvement plan C4, F-20).** `release_manifest.py
  backfill --commit SHA` records a release made before manifests existed, by today's identity rules, marked
  `backfilled` with its full commit and the generator; `check-published` checks it against its tag, or its commit when
  the release was never tagged (0.4.0, `9870a35a`), and treats it as published. The advisories whose range ends
  before 0.5.0 (SFA-2026-008 to -011, -030, -031) now resolve against the 0.3.0 manifest, and `check` confirms that
  0.4.0 changed their files.
- **hep-computing: run the advisory scan when work resumes on an older project (plan C3, F-21).** A rule in the
  skill's reference index (`engineering-playbook.md`): when a project's artifacts predate the newest fixed release of
  an advisory, or an advisory is still open, run `tools/scifix_advisories.py scan` and report its three classes
  (affected, possibly affected, output that is no artifact) with each remedy; read-only, no recomputation.
- **Advisories format /2: match what an artifact can show, and say "possibly affected (no trace)" when it cannot
  (sci-fix ADVISORY-MATCH-V2, S2; plan A1 change 1).** `applies_to.match` replaces `extension_keys`: groups of
  conditions on any envelope path (`exists`, `eq`, `in`, `regex`; `[*]` expands lists), undecided when the artifact
  predates the field (`unknown_before`) or the execution trace, and `match: []` with `match_basis` when no field can
  show the affected code ran. Every group must discriminate; the frozen allowlist is gone. All 31 advisories are
  rewritten: ten list outputs only (the blinding scanner, the five detector scripts, `anisotropy.py`,
  `estimate_training_memory.py`), which no artifact can show; six cannot be decided from any field (SFA-2026-004, 006,
  010: the statistical-result writer wraps a core/stats CLI's output; 023, 025: required ml-artifact keys; 033: required
  claims), so their artifacts in range are now possibly affected (no trace) instead of affected; the others match on
  fields the affected code writes (SFA-2026-020 only from contracts 2.5.0, when its fields appeared; 031 on the
  partition runner's tool name). The number of findings on old artifacts does not drop: what changes is that a
  finding says what it rests on. The scan still reads `/1` for one release. Evidence: VALIDATION SCIFIX-ADVISORY-V2.
- **Envelope execution trace: `provenance.code_paths` and `code_tags` (contracts 3.5.0, minor; sci-fix improvement
  plan A1 change 2, maintainer decision 2026-10-22).** Twelve artifact writers add the plugin `.py` files their process
  had loaded and the tags advisory-named shared functions set (`core/trace.py`, imported as `contracts.trace`; tags cleared per envelope), so a
  later advisory can tell whether the affected code was loaded for an artifact. Loaded is not executed, and code run
  in another process (a core/stats CLI wrapped by `result_artifact.py`, a training asset) is not in the trace. No
  capability: a 3.4 reader ignores both fields; older artifacts carry none. Fixtures, assets, profile artifacts and
  examples carry the new version string, and the examples' writers their `code_paths`. Evidence: VALIDATION
  SCIFIX-PLAN-A1-TRACE.
- **Advisory scan: a missing marker does not show that the affected code ran (sci-fix SCAN-MISSING-MARKER, S2; plan
  A4).** An extension key holding `unknown`, `not-applicable` or `not-provided` counted as present, so a
  measurement-spec whose `blinding` is `not-provided` matched an advisory keyed on `blinding`. Markers are now absent;
  a zero is present. Evidence: VALIDATION SCIFIX-PLAN-A1-TRACE.
- **Advisory scan: code without artifacts is listed apart, and a release must hold an affected file (sci-fix
  SCAN-VERDICT-ORDER, S2; plan A5).** `scan` matched every advisory against every artifact of a listed type with a
  listed key, so a 0.21.0 merge job that only ran `hadd` was reported affected by SFA-2026-036 (S1) and -037, and a
  release in range whose manifest lacks the affected file was reported affected too. The scan now decides in order:
  an advisory whose code writes no artifact is listed in `outputs_not_artifacts` (with its outputs and remedy) and
  matches nothing; then the type, the keys, the range, and whether that release's manifest holds an affected file.
  `release_basis` `verified` is renamed `digest-consistent` (an artifact's own digest matched; nothing was verified);
  `release_basis_legacy` keeps the old value for one release. Old artifacts matched through the eleven frozen
  advisories are still reported as before. Evidence: VALIDATION SCIFIX-SCAN-VERDICT-ORDER.
- **Sci-fix ledger: structured `changelog` and D-scope gaps (plan C5 and F-23).** Each entry's `changelog` is
  `{"kind": "release" | "audit" | "unreleased", "release", "name", "detail"}`, checked against the CHANGELOG
  sections and the advisories' fixed releases; four stale `Unreleased` values are corrected (three shipped in 0.18.0,
  ANISO-WEIGHTED-COV in 0.22.0) and the triage entries point to 0.23.0, and the audit names gain their release
  (0.10.0). Seven entries graded D2 whose later oracle tests were never run on the parent (FC-MONOTONE, POISSON-SF,
  COV-NOREPAIR, POISSON-500, ROBUST-MALFORMED, BLINDING-SCANNER, ROBUST-CAMPAIGN) state it in `gaps`; their grades
  are unchanged until the D-scope rule. Evidence: VALIDATION SCIFIX-PLAN-P0-CHECK.
- **Sci-fix ledger: located sources in the evidence ledger format, and evidence that runs (plan B1 and B4; F-10,
  F-12).** The *Sources read for locators* table is now `docs/evidence/scifix-sources.json` and
  `scifix-claims.json` (11 sources, 27 located claims, checked by `core/evidence/ledger.py`, index
  `scifix-index.md`), and each of the 15 `locator` records names its `source_id` and `locator_id`; the source must
  have been read at `page` or `full-text`. arXiv:2109.07851 (ML-NEGWEIGHTS), cited only in prose, was read
  (v2, 2026-10-22, page level): eq. (2.2) is in Sec. 2, p. 3, not in Sec. 2.2 as the ledger and
  `hep_metrics.cell_resample` said; the citation is corrected and the grade (C3) stands. Each of the 60
  `independence` records states `requires: {"core", "backend"}`, found by hiding each package in turn; every backend
  is locked by a required CI gate. `run_required_backends.py --from-ledger` runs the 52 oracle nodes (24 modules,
  16 not in its `MODULES`) one by one and classifies each failure: a missing core dependency is an environment error,
  a missing backend is unverified, anything else means the evidence does not hold; with `--no-skips` an unverified
  or skipped node fails too. Evidence: VALIDATION SCIFIX-PLAN-B1-B4.
- **Sci-fix ledger: the D axis is data, and D2 covers every oracle (plan B3 and B6; F-11, F-14, F-23; maintainer
  decision 2026-10-22).** Each entry records its commits (parent, fix, follow-ups; full hashes), its per-test parent
  records (outcome on the parent and the fix, failure kind, environment, adaptation, VALIDATION section, what the test
  needs) and its mutants; `evidence_tests` lists the test nodes used. D2 now needs a parent failure of every oracle
  node named by the entry's independence records (at most D1 when only other regression tests have one), D3 also a
  killed revert mutant, and the ledger test recomputes both. The oracle nodes without a record were run on their
  parent and fix commits in detached worktrees: many test functions, arguments or outputs that are new in the fix,
  so they cannot reach the parent's code, and some pass on the parent. 22 grades fall (13 S1 and 9 S2 entries now
  D1 or D0, each with a `gaps` line); none rises. ML-SMALL is split into ML-SMALL-C10, -C24, -C25 and -C26 (K13
  corrected a test and left the ledger; the old id stays in `superseded`), and SFA-2026-025 names the four. No code
  changes; no released number changes. Evidence: VALIDATION SCIFIX-PLAN-B3-B6.

## 0.23.0 (2026-10-22)

Contracts 3.4.0 (minor): independent review gains a per-lens model and an optional filtering pass; 27 more
reference corrections; 24 triaged plugin issues fixed (exit codes, checkers, validator warnings); a required
`bdt-backend` CI gate (advisory SFA-2026-037).

- **Independent review: per-lens model choice and an optional filtering pass after round 1 (contracts 3.4.0).** Two
  optional `review-config.json` fields, both set at `review.py start` and both off unless set; without them every
  allocation, event, packet and report is unchanged bit for bit. `lens_models` (`--lens-model LENS=MODEL`, repeatable;
  the model must be in `models`) fixes the model of that lens's lens slot in every round; its shadow keeps the
  rotation and moves off the fixed model. The P3 tuning run found Haiku design-lens slots missing their canaries in 8
  of 9 attempts, so the reference recommends the strongest model on the design lens. `filter` (`--filter-model M`)
  adds one filtering pass once round 1's records are received (decide row 8a, before escalation, arbitration and
  dispose): one agent judges every accepted round-1 finding, controls excepted, from a packet with random ids and no
  reviewer identity, as `keep` or `drop` with a reason (`filter_record.json`, new sidecar format
  `review_filter_record` 1.0.0, receipt codes `decisions_incomplete` and `duplicate_target`); at most two attempts,
  after which the filter is not applied. Its decisions are advice: `next` shows them with `dispose`, every finding is
  still disposed, and the report lists the kept findings first and the dropped ones apart with their reasons. In the
  tuning run one Opus pass raised precision from 0.53 to 0.88 at about 2% of the review's tokens. Contracts 3.4.0:
  the new schema, the `filter_needed` event and the two config fields (fixtures, templates and example artifacts carry
  the new version string only). Evidence: VALIDATION REVIEW-FILTER-PASS.
- **Five more references corrected after the review tuning run (27 issues; VALIDATION REVIEW-REFS-2).** The
  efficiency factor product needs no independence when the factors are chained, and the acceptance already holds the
  simulated selection efficiency (`correction-chain.md`); the fake-hit recipe multiplies by `nu`, not `nu_0`
  (`front-end-electronics-and-signal-processing.md`); `periodicity_scan.py` exists and its red-noise null omits the
  measurement covariance, and a model-built covariance is not equivalent to a normalization nuisance
  (`time-series-inference.md`); the TOF ceilings name their separation convention and the TR onsets scale with mass
  (`particle-identification.md`); Combine impacts and `autoMCStats` pointers (`nuisance-modeling.md`). Guidance only.
- **anisotropy.py: `--cl` below 0.5 is rejected with its reason, not a TypeError (robust-fix ANISO-CL-RANGE).** An
  upper limit below CL 0.5 is not supported: the expected limit (the Neyman limit at the median isotropic amplitude)
  is empty there and the power constraint undefined. `harmonic --cl` outside [0.5, 1) is rejected (exit 2) with that
  reason, and `amplitude_upper_limit` raises ValueError for it; at CL 0.5 an expected limit found empty by rounding is
  reported as its analytic value 0 (it was a TypeError with a non-uniform exposure map). Results for CL >= 0.5 that
  ran before are unchanged bit for bit. Evidence: VALIDATION ANISO-CL-RANGE.
- **CI: a required `bdt-backend` job runs the xgboost and scikit-learn tests with the `bdt` extra pinned.** The
  `train_bdt.py`, `export_bdt.py` and analysis-to-paper BDT tests skipped in every required job; the new job installs
  xgboost 3.4.1 and scikit-learn 1.9.1 and fails on a test skipped for either (`tools/run_required_backends.py`);
  `tests/tools/test_pyproject.py` checks that every such module is listed. Evidence: VALIDATION BDT-BACKEND-GATE.
- **A missing input file is bad input, exit 2 (sci-fix CLI-MISSING-INPUT-EXIT2, T17).** `calorimeter_resolution.py`,
  `multiple_scattering.py`, `pileup_reweight.py` (hep-detector), `hepdata_export.py`, `hepdata_record.py` and
  `geant4_build.py` reported a missing or unreadable input file as status `failed`, exit 1 (a negative verdict). They now
  exit 2: the detector scripts with the shape of their argument error (`error_kind` `invalid-input`, as their tool
  contracts declare for exit 2), the adapters with status `rejected`. Invalid file content keeps its documented exit 1.
  The plugin-wide CLI contract test now requires exit 2 for a missing input (or 3 only with `missing-dependency`) for
  every tool it runs; it accepted 1.
- **Adapters report a missing optional package as `missing-dependency`, exit 3 (sci-fix ADAPTER-MISSING-DEPENDENCY,
  T19).** The pyhf-combine scripts exited 2 with `refused` or `failed`; `coffea_dijet_processor.py` and
  `root_to_parquet.py` exited 2 with text only; `uproot_awkward_analysis.py` and the two PyROOT templates exited 1 with
  text only; `hepdata_export.py --engine hepdata_lib` exited 1 with `failed` after reading its input (now checked first);
  `hepdata_record.py` on a YAML table without PyYAML, and `unbinned_fit.py` and `reproduce_published_likelihood.py`
  without NumPy or SciPy, ended in a traceback. All print `{"status": "missing-dependency", ...}` and exit 3; a test
  hides each third-party module of each adapter in turn (28 pairs, 14 tools).
- **`backend_comparison.py` and `model_card.py` report input they cannot read or map as `rejected` (sci-fix
  PYHF-REJECTED-STATUS, T18).** They printed `refused` (a negative verdict in `core/status.py`) with exit 2; exit 2 is
  unchanged.
- **`estimate_training_memory.py` states its verdict (sci-fix TRAINING-MEMORY-VERDICT, T33) and its activation inputs
  (T34).** A configuration that does not fit exits 1 (was 0) and `--json` carries `status` `ok` or `failed`; bad input
  with `--json` prints `rejected` (exit 2 as before). The report and the JSON give the micro-batch size and sequence
  length the activation estimate used (`micro_batch`, `seq_len`, and `recompute`).
- **`core/status.exit_code` on an unknown status (robust-fix STATUS-UNKNOWN-EXIT, T16)** names the status on stderr and
  returns 3 (incomplete) instead of raising KeyError, which exited 1 (a verdict) with a traceback. `artifact_labels`
  refuses an unknown status with ValueError. No shipped script was found printing an unknown status (latent).
- **`run_all_checks.py` writes its summary when git is missing or hangs (robust-fix RUN-ALL-CHECKS-GIT, T21)**, with
  `git_commit` `unknown`, instead of ending in a traceback after every check had run.
- **Documentation (T18):** `core/status.py` states that `refused` is a negative verdict (exit 1), names the documented
  exception (the protected-use guard and the permit check refuse a run before it starts with exit 3) and the older tools
  that print `refused` with exit 2, and says new code uses `rejected` for unusable input.
- **Checkers enforce the rules they state (plugin triage batch B).** Development and packaging checks only; no
  scientific number changes.
  - `tools/measure_entrypoints.py` and `tools/validate_skill_bundle.py` measure a folded or literal block SKILL.md
    description (`description: >-`) in full, so a long block description no longer passes the 1,024-character limit
    (T01); the 500-line limit counts lines, not newline characters, so a file without a final newline is counted
    right (T02).
  - `tools/check_layering.py` reads relative imports (resolved against the file's package), constant-string
    `importlib.import_module()` and `__import__()` calls, and code under `fixtures/` outside `tests/`, so "core/ never
    imports contracts/" holds for every import form (T03); a core module's steward in `core/OWNERS.json` must be a
    skill name, not empty or a placeholder (T04).
  - `tools/check_ownership.py` reads a plural (`BDTs`) as a claim of its term (T07).
  - `tools/check_packaging.py` scans every text file, detected by content (no NUL byte in the first 8 KiB), not only
    known suffixes (T27); finds batch-scheduler site keys at any depth below a slurm or htcondor backend or section,
    in any case (T29); and exempts placeholder e-mail addresses only at reserved domains (example.com/.org/.net,
    `*.example`, `*.invalid`, `*.test`, `*.localhost`; RFC 2606, RFC 6761), so `author@<real domain>` is reported
    (T30). The LaTeX venue template in hep-authoring now uses `author@example.org`.
  - `docs/profile-authoring.md` states the registry budget as 3,072 bytes (`REGISTRY_BUDGET`), not 2 KiB (T35).
- **Artifact validation gaps from the plugin triage closed without a contracts major (T09, T11, T12, T14, T15,
  T36).** Contracts-visible: new finding codes, all warnings except T09; no field added, `CONTRACTS_VERSION`
  unchanged. Specs and artifacts that validated before keep their outcome (360 shipped artifacts, fixtures and
  examples revalidated: no outcome change).
  - `contracts/validate.py` on a directory validates `*.JSON` (any suffix case) like `*.json`: an invalid artifact
    named `bad.JSON` now fails the directory check (artifact errors, or `artifacts_dir.not_artifact`); before it was
    only an `artifacts_dir.non_json` warning (T09; an error, as the docstring already stated for every JSON file).
  - measurement-spec: a `conditional_denominator` that is null, a number, a bool or a placeholder token (`n/a`,
    `none`, `tbd`, `-`, `?`, ...) is the warning `measurement.denominator_placeholder` (T11); an empty backgrounds
    list with a placeholder `no_backgrounds_reason` is `measurement.no_backgrounds_reason_placeholder` (T12); a
    blinded spec whose mask names no region and no interval variable is `measurement.blinding_mask_empty` (T14).
    A blank string, a missing mask and a missing reason stay errors.
  - An unknown (not retired) skill name under an extension `handoff` key is the warning `skill.unknown_handoff` in
    every artifact type; where the 2.8.0 ml rules report it as `ml.handoff_unknown` it is reported once (T15).
  - An observable at level `unfolded` whose `phase_space.definition` names no target level (a level term other than
    `unfolded` and `detector`) is the warning `observable.unfolded_target_undeclared` (T36). A structured
    `observable.target_level` field is left for a contracts minor.
- **Partition manifests with shared chunk seeds are refused (T23).** `core.partition.engine.validate_manifest` raises
  `PartitionError("partition.duplicate_seed")` (a `ValueError`) when two chunks share a seed; `local_partition.py`
  and `campaign.init` (`campaign.bad_manifest`) refuse such a manifest before writing anything. Manifests from
  `make_manifest` are unaffected.
- **A failed revocation status has no readable events (T26).** `RevocationStatus.events` is a property that raises
  `RevocationUnverified` when the log did not verify (it was a public `[]`, readable as "nothing revoked"); the
  constructor field is now `_events`.

## 0.22.0 (2026-10-22)

Contracts 3.3.0 (minor): independent review of drafts, P1 (`docs/dev/independent-review-spec.md`); five references
corrected after its real-document evaluation; an S1 sci-fix of the weighted anisotropy statistics (advisory SFA-2026-036).

- **A draft can be reviewed by agents that did not write it, with a record a script checks.**
  `skills/hep-authoring/scripts/review.py` drives one review of a Markdown document: `start`, then `next` until
  `stop`. Four lenses (facts, design, sources, bypass) and one shadow per lens review packets built per attempt; the
  author agent passes a fixed two-line message to each agent through the host's own mechanism (the plugin dispatches
  and requires no subagent). Receipt checks each `review_record.json` (24 reason codes: dispatch and packet hashes,
  isolation self-report, forbidden reads, recomputed file hashes, claim and finding shape, deep and skim coverage,
  evidence bases, refutation attempts, unresolved share, canaries, carry-forward; arbiter identity and conclusions).
  Findings are disposed with declared verification (`--verified` or `--adopted-unverified`); a declined high finding
  and conflicting verdicts go to arbitration; changes are confirmed by a fresh review in the next round; a reverted
  edit is caught before close; unresolved items go to a human (`escalate`, `report`, `resolve`) and the review then
  continues. `report.md` lists the configuration, per-slot quality metrics, canary hits and witnesses, dispositions
  and the limitations that applied.
- **Contract and check.** `contracts/review.py` holds the seven new schemas' Python rules, the state table shared by
  the driver and `check`, and `check` (`log_broken`, `not_closed`, `changed_after_close`, `artifacts_changed`,
  `finding_open`, `uphold_not_honored` and the warnings). The event log is hash-chained with a head and appended under
  a file lock.
- **P1 limits.** Facts and design canaries only: sources and bypass slots run without controls and are reported as
  `no_control`; Markdown only; Claude Code host notes only (shared directories and the session start, read from the
  process `CLAUDE_PID` names, observed on the macOS CLI and undocumented; without `CLAUDE_PID` a warning). Thresholds
  are provisional until the P3 evaluation.
- **Maintainer decisions (2026-10-21, `docs/dev/decision-independent-review.md`).** The plugin dispatches and requires
  no subagent: clarifying sentences in `docs/architecture.md`, `docs/routing-contract.md` and under the invariant at
  `docs/protected-data-architecture.md:526` (its wording unchanged). Review verdicts use the evidence bases of
  `docs/maintenance.md` plus the non-independent `tool-output` and `internal`. A closed agent review is not a
  non-author review record for the v6.3 conditions O04/O14 (the author agent could forge one); it is advisory input a
  human reviewer may cite.
- **Fixes from the P3 stage-1 pilot.** Receipt rejects a record that cites a copy or version of the delivered
  document anywhere on the host (`read_outside_packet`), and `start` warns about copies in the plugin and the project;
  design canaries fire on documents without numbered references (a repeated value made inconsistent, a repeated name
  misspelt); a lens with nothing in scope gets no slot and a shadow only when it can have focus units; one `--seed`
  reused for several reviews no longer repeats their nonces; records may cite plugin-relative paths.
- `tools/check_packaging.py`: the local-hostname rule no longer matches a name followed by `.md` or `.json`, so the
  Claude Code memory and settings file names the review host notes need are not read as hostnames (planted hostnames
  still fail; maintainer decision). The host notes write temporary and Claude configuration folders as placeholders.
- Ownership row "Independent review packets, review records and the review log" (hep-authoring; `independent
  review`, `review packet`); four routing cases (en, zh-Hant).
- Contracts 3.3.0 adds sidecar formats only: no artifact, vocabulary or capability change; fixtures, examples and
  profile artifacts regenerated for the version string.
- **`anisotropy.py harmonic` uses the exact null covariance of the weighted harmonic (sci-fix ANISO-WEIGHTED-COV, S1;
  advisory SFA-2026-036; VALIDATION ANISO-WEIGHTED-COV).** With `--exposure-map` the Rayleigh probability and the Rice
  width took `2/N_eff` per component, but a non-uniform exposure makes the variances of `a` and `b` unequal and
  correlated (`1 + 0.9 cos alpha`: `N Var(a) = 6.39`, `N Var(b) = 2.79`, against 4.59 for both): a dipole along the
  less exposed axis looked more significant than it is and its upper limit was too tight. The covariance now comes
  from the binned map (`harmonic_covariance`, reported as `covariance_ab`), the probability is `exp(-chi^2 / 2)` with
  `chi^2 = v^T V^-1 v` (`chi2_ab`), `sigma_per_component` is `sqrt(trace V / 2)`, and the upper limit, when V is not
  isotropic, excludes an amplitude only if it is excluded for every dipole phase on a 72-point grid aligned with V's
  axes. Without a map, with a uniform map and for the solar, sidereal and anti-sidereal checks the numbers are unchanged
  bit for bit; a map with an empty right-ascension bin is now rejected.
- **`tail_extrapolation.py` warns when only one model passes validation (VALIDATION REVIEW-CODE-WARN).** The envelope
  then has zero width by construction (`low = high`, `gaussian_sigma = 0` under a prescription); the warning names
  the model and says the model uncertainty was not assessed. Numbers unchanged.
- **`assets/inference.py --external-scores` explains scored events missing from the split manifest.** They are still
  scored (real data and other samples are legitimate), but the warning says the check cannot exclude that the model
  was trained on them and that, for simulated events of the training sample, the manifest is incomplete; a refusal
  for scored training events carries the warning too.
- **Negative weights: dropping them from training only is allowed under option 3's condition.**
  `ml-analysis-weights.md` option 4 no longer forbids it outright: the classifier learns the positive-weight density
  instead of the signed one, like |w| training, so the effect must be shown against signed-weight or resampled
  training, and negative weights are never dropped from evaluation. `train_bdt.py` now prints a `warnings` entry
  under `--negative-weights drop` or `abs-train-signed-eval` when negative weights are present. Scores, metrics and
  policy names unchanged.
- **Five references corrected after an adjudicated review (45 issues; VALIDATION REVIEW-REFS).** The first-harmonic
  variance `2/N` and its bias hold for uniform exposure only, and `N_eff` is an approximation with weights
  (`cosmic-ray-measurements.md`); flattening inside a class is a documented training-only choice, as
  `ml-analysis-weights.md` allows, and hyperparameter selection in `train_bdt.py` is not nested
  (`multivariate-analysis-bdt-nn.md`); the Bethe shell term scales as `z^2`, and the fluctuation regimes and Highland
  accuracy follow PDG 2025 (`signal-formation-and-readout.md`); Cowan et al. eq. 98, the Baker-Cousins, Jeffreys and
  Z_Bi statements, and the `cls-limit`/`profile-cls` handover (`inference-recipes.md`); DRAGON2 diagnostics and the
  Moderski attribution (`cosmic-ray-propagation.md`). Guidance only; no tool output changes.

## 0.21.0 (2026-10-21)

Contracts 3.2.0 (minor): simulated dataset-records; a reference benchmark for shower development; CI speedup.

- **Tables derived from simulation runs have their own dataset status.** `dataset-record` `extension.status` accepts
  `simulated`: the envelope inputs are the Geant4 run records or study record the table came from (checked by
  `contracts/dependencies.py`: hash, labels, and `dataset.simulated_source` when an input is neither a run record with
  `extension.simulation` nor a study record). The record is never `observed`, is at level `detector` or
  `particle-fiducial`, and keeps `unvalidated` unless an input study record carries `validated-in-scope`
  (`dataset.simulated_*`). A `communication` using a simulated table gets the warning `communication.simulated_source`
  (label figures and tables "Simulation"). Additive: existing records keep their outcome; a 3.1 reader refuses the new
  status as an unknown term. Closes the J2/J14 known limitation for simulation tables; scope containment of a table
  inside its study's benchmarked scope is not checked.
- **`multiple_scattering.py` says when the Gluckstern term is an approximation.** PDG states
  `sigma_x sqrt(720/(N+4)) / (0.3 B L^2)` for N >= 10 equally spaced points; with fewer measuring layers it overstates
  the intrinsic term (3.5% at N = 3, 5.4% at N = 4, 2.4% at N = 8; the crossover and the intrinsic MDR move by the
  same factor). The output now carries `intrinsic_coefficient` (Gluckstern, the exact least-squares coefficient for N
  equally spaced points `sqrt(720 (N-1)^3 / ((N-2) N (N+1) (N+2)))`, their variance ratio, and which one is used) and
  a warning below N = 10 that points to `tracker_resolution.py momentum` for the actual layer positions. The numbers
  it reports are unchanged (Gluckstern stays the term used); `toy_spectrometer.py` keeps Gluckstern as the definition
  of its synthetic slope.
- **A reference benchmark for electromagnetic shower development (`longitudinal-profile`).** `geant4_benchmarks.py`
  fits dQ/dt = Q_E beta (beta t)^(alpha-1) e^(-beta t) / Gamma(alpha) + Q0 to the per-layer mean deposits of a
  layered_sim sampling stack (weighted least squares, standard library) and compares the shower maximum
  t_max = (alpha - 1)/beta with the same fit to published test-beam data; the reference uncertainty propagates the
  published alpha and beta without their correlation (conservative), `systematic_relative` covers stated
  model-versus-measurement differences, the SE is a seeded event bootstrap with refits. First reference: ALICE FoCal-E
  (JINST 19 (2024) P07006, arXiv:2311.07413, Table 3), replacing the paywalled Bathow et al. 1970 and the LumiCal
  Moliere radius (figures only) as the open-access shower reference. Lateral leakage still has no reference.
- **layered_sim materials can be mixtures.** A `materials[]` entry takes either `z` and `a_g_mole` (one element) or
  `components` (at least two NIST `G4_` materials or earlier user materials with mass fractions summing to 1), with a
  density; checked by `geant4_run.py` and the C++ reader (G4Material::AddMaterial). Needed for alloys (W-Ni-Cu), FR4
  and glues; existing specs are unchanged.
- CI (options 2 and 3 of the CI improvement proposal): `tools/module_timings.json` refreshed from two Python 3.13 CI
  runs (it covered 239 of 382 test modules; the rest got the median, and the two units shards took 444 s and 547 s;
  simulated work per shard now 1677 s each), and the units run in three shards instead of two (1118 s of work each;
  `checks-complete` reconciles `--shards 3`); a test fails when more than a tenth of the modules lack a timing. On pull
  requests the optional jobs run only the modules whose tests their extra unlocks (`run_all_checks.py --extra`,
  `tools/optional_modules.json`, generated by `tools/optional_selection.py` from the full runs: pyhf 15 modules,
  torch-cpu 9, columnar 9, root-uproot 8, ROOT 4, hepdata 1); pushes to main, the weekly and manual runs keep the full
  suites, and the new `optional-selection` job fails there when a module with an unlocked test is not listed. Tests
  that behave differently with an extra without being skipped are still covered only by those full runs.
- `tools/check_routing_static.py` reads the journey list from `docs/researcher-journeys.md` (journey coverage was
  hard-coded to J1-J12, so a missing J13 or J14 case passed); `adapters/geant4/assets/geant4.def` pins the
  `ubuntu:24.04` base image by digest (still declared only, not built).

## 0.20.0 (2026-10-21)

Contracts 3.1.0 (minor): Geant4 phase 2.

- **Study records can be re-issued as `validated-in-scope` (Geant4 phase 2).** `check_geant4_study.py label --upgrade`
  re-issues a study record only when a scope is eligible (a passed reference benchmark whose negative control was
  caught, a passed convergence gate, the declared scope inside the benchmark scope) and no gap remains; otherwise it
  stays `unvalidated` and the refusal is reported. Run records are never upgraded.
- **Contracts 3.1.0.** New optional `computational-run` field `extension.evidence_records` (run records referenced by
  path and sha256 without inheriting their labels) with the capability `core:evidence-records`, resolved by
  `dependencies.py` (hash, exit status 0, no `failed`, output hashes: `evidence.*`). New rule family
  `geant4.upgrade_*` in `validate.py` for computational-runs with Geant4 study material that carry
  `validated-in-scope`; other computational-runs (none carries that label in the plugin) are unaffected, as agreed for
  hep-computing, owner of the computational-run schema. Older contract versions keep their outcome.
- **Shared context-resolution stanza, point 5:** the one exception to keeping labels ("except a Geant4 study record
  that passes the 3.1.0 upgrade rule"); every SKILL.md regenerated. Two entry references trimmed by about 60 bytes to
  stay within the quick-load budget.
- **`build_response.py`:** `--input-record` links the artifacts the events came from as inputs (sha256, status;
  their propagating labels are carried) and `--also-status` adds labels. J14's response links its run record.
- **J14:** both studies re-issued as `validated-in-scope` for their benchmarked scope; the coarse-cut scenario's upgrade
  is refused.

## 0.19.0 (2026-10-21)

Geant4 capability (epic TASK-geant4-00 to 03, phase 1). Contracts unchanged (3.0.1); no skill description, SKILL.md or
entry reference changed.

- **`adapters/geant4` (new, optional, owned by hep-detector; demonstrated-on-synthetic-data).** `geant4_build.py`
  builds Geant4 from a pinned build spec in the user's work folder (commit checked, datasets fetched with their MD5
  checked and content-hashed, `geant4-config --check-datasets` recorded as information only) and `check`s an
  installation against its record; `geant4_examples.py` runs B1, B4a, TestEm3 and TestEm5 unchanged through a wrapper
  macro in serial mode and compares them with the reference outputs by the meaning of each printed number (B1 rms is
  the SD of the run total, TestEm3 RMS is per event, TestEm5 errors are on the mean; rounding of the printed digits
  included), with a Bonferroni threshold and reruns pooled, never substituted; `layered_sim` (this plugin's C++ program,
  built against the user's installation) runs a layered-slab geometry from a JSON spec, one `G4PVPlacement` per slab
  with overlap checks, UI commands applied after the physics list and before `/run/initialize`, per-event CSV with
  deposits, leakage by category, killed-track energy booked and not booked, and the primary's fate; `geant4_run.py`
  records every run as a `computational-run` with a `simulation` block (resolved data paths compared with the build
  record: another copy fails the run), writes scans for `run_workflow.py`, partition chunks for `local_partition.py`,
  reduced replay copies, and an `oracle` that calls hep-detector's `geant4_benchmarks.py`; `geant4_verify.py` checks
  overlaps, material budget (geantino scan), energy balance (EM-only closure) and mirrors of TestEm3 and TestEm5 run 0.
  Licence boundary: nothing of Geant4 is bundled (gate G5 wording approved for the branch; maintainers decide).
- **hep-detector Geant4 study tools.** `references/geant4-study-protocol.md` (verification versus validation, the
  study spec, a sourced settings checklist, the convergence gate, the validation ladder and verified pitfalls,
  variations, labels, adapter usage); `assets/geant4-physics-rules.json` (11 rules, each with a Geant4 11.4.3 source
  path or RPP 2024 section; a rule without a source is refused); `scripts/check_geant4_study.py` (`spec`, `summarize`,
  `run` with the hard convergence gate, `variations` with the model assignment of each variation, `label --write` for
  the study record, always `unvalidated` in phase 1); `scripts/geant4_benchmarks.py` (stopping power, range,
  thin-layer MPV as reference benchmarks with negative controls at the claimed detection limit; thin-layer width,
  multiple scattering and shower shape as sanity checks; reference inputs from the study spec, never the Geant4
  material dump). Two behavioural examples in `skills/hep-detector/examples/`.
- **Journey J14** (`examples/geant4-thin-silicon/`, `tests/examples/test_geant4_thin_silicon.py`): 10 GeV mu- and
  100 MeV protons in 300 um of silicon; offline replay byte-identical to the committed output, live mode with
  `HEP_GEANT4_LIVE_TEST=1`; 11 routing cases (`g4-*`, `j14`), capability `full-detector-simulation`, the Geant4 row of
  the hep-citations version checks extended. Not run: live routing of the new cases (needs approval and budget).

- **Geant4 follow-ups (independent check and maintainer decisions, 2026-10-21).** `layered_sim` splits leakage by
  the world face crossed (`leak_rear_MeV`, `leak_front_MeV` for the albedo, `leak_lateral_MeV`);
  `check_geant4_study.py summarize --observables` adds leakage fractions and `--slab all`; new sanity benchmark
  `shower-containment` (PDG gamma-function profile, a fit to EGS4 showers, never validation); rules `G4R-SHOWER` and
  `G4R-CITATION` (13 rules); Sternheimer inputs required only by the benchmarks that use them; `label` lists a written
  result without a literature record as a gap. Maintainer decisions: gate G5 licence boundary approved for distribution;
  phase 2 (`validated-in-scope` for Geant4-derived artifacts) deferred, its requirements recorded in the study protocol.
- **Highland accuracy statement (E4).** `core-detector-equations.md` and `multiple_scattering.py` no longer state
  "about 11% for 1e-3 < x/X0 < 100" as current: RPP 2024 Eq. (34.16) gives no numerical accuracy; the range stays
  only as an operating guard (its source edition unverified).
- **`check_citations.py`: DOIs with parentheses.** A bare DOI such as 10.1016/S0168-9002(03)01368-8 was cut at the
  first parenthesis and reported not-verified; balanced parentheses are now part of the DOI.

## 0.18.1 (2026-10-21)

Patch release: the sci-fix ledger review and a corrected citation. Contracts unchanged (3.0.1).

- **Sci-fix ledger reviewed (maintainer decisions).** An AI-written oracle counts as an independent kind only with a
  basis: a located source (equation, table or page, read and recorded), a third-party implementation's own algorithm,
  an exhaustive domain, or a person's check; every counted kind is an `independence` record in
  `docs/evidence/sci-fixes.json`, checked by its test. Locators read for the detector, Bayesian and Feldman-Cousins
  oracles (VALIDATION SCIFIX-LEDGER-REVIEW); new third-party, symbolic and exhaustive cross-checks in the tests; pyhf
  oracles in the required stats-backends gate. Every entry meets its minimum (BAYES-T24's AR(1) check located in
  Thompson, arXiv:1011.0175, eq. (7)). DR-WP2-06 is split into calorimeter, PID and multiple-scattering entries.
- **Feldman-Cousins citation.** The monotone adjustment is Sec. IV.A of the paper (was cited as IV.B), also in the
  `construction` string of the Poisson diagnostics output.

## 0.18.0 (2026-10-20)

Contracts 3.0.1 (patch: the validator's sample-name comparison, below). Three scientific corrections found by the new
oracle tests, sci-fix advisories with a read-only impact scan, and required CI gates for the pdg and PyTorch evidence.
The sci-fix evidence ledger (`docs/evidence/sci-fixes.json`) now meets its minimums for every entry; its grades await
maintainer review.

- **Blinding scanner: integers printed with rounding zeros (sci-fix, BLINDING-ROUNDING-ZEROS).** An integer printed
  without a point or exponent may end in rounding zeros: its trailing zeros are now read as rounding, down to 3
  significant digits, so 22000 or 22,000 (like 2.20e4) and 22010 are hits for a sealed 22014; before, every trailing
  zero was read as a printed digit and the scan passed. 2.2e4 (two digits) stays out of scope; a zero before a point
  (22000.0) is still a printed digit. Cost: round numbers in logs within half a step of a sealed value now alarm
  (4730 for 4731.37); on the example outputs with random sealed values, files with a false alarm rose from 6.2% to
  6.7%.

- **Split keys: a zero fraction keeps the digits as written (sci-fix, CANONICAL-KEY-ZERO-FRACTION).**
  `canonical_key` (split tools and the copy in `assets/train_classifier.py`) read a text ID with a zero fraction
  through int(), so "007.0" was 7 against "007" and "+5.0" was 5 against "+5": the same ID written both ways was two
  groups, and a split check could miss the overlap. Only the zero fraction is dropped now ("007.0" is "007", "+5.0"
  is "+5"); the documented rule that a string keeps its digits ("007" is not 7) is unchanged. The text "-0.0" is now
  "-0", no longer the key of the float -0.0 ("0").

- **Validator: sample names with '.' segments (sci-fix, SAMPLE-NAME-DOT-SEGMENTS; contracts
  3.0.1).** `ml.calibration_on_fit_sample` compared sample names after removing only a leading './', so a
  calibration validated on its fit sample written as 'work/./val_scores.csv' passed. The sample name now drops '.'
  segments anywhere and repeated or trailing separators; '..' is kept (resolving it needs the file system).

- **Sci-fix advisories and impact scan (shadow mode).** `docs/evidence/advisories/` records a corrected defect for
  people holding older results (OSV `introduced`/`fixed` ranges, the scientific impact apart, the ledger entries as
  evidence): SFA-2026-001 to -003 for the three fixes above, and SFA-2026-004 to -035 for the older ledger entries
  whose defect shipped in a release (ROBUST-MALFORMED, S4, and CLS-LOGINTERP, in an example script only, have none).
  `tools/scifix_advisories.py check | affected | scan
  PROJECT_DIR` validates them, lists the affected releases from the release manifests, and reports read-only which of
  a project's artifacts they touch (exit 0 whatever it finds). Format provisional.

## 0.17.0 (2026-10-20)

Contracts 3.0.0 (major): the deprecated skill names are retired, as planned for migration option A (restructuring plan
section 9). Artifacts or profiles that still record an old skill name fail validation here; migrate them with 0.16.x
first.

- **Retired skill names.** The schema enum lists only the eight current skills. A name retired here (the four aliases
  of the 0.11.0 rename and the communication skill's name from the 0.16.0 split) in `provenance.producer_skill`,
  `handoff.to_skill`, an extension `handoff` or a profile's `related_skills` is an error, `skill.unknown_name`, with
  or without `--strict-versions`, and the message says to migrate with hep-research 0.16.x. Any other unknown
  `handoff.to_skill` is the same error (it was unchecked). `--strict-versions` now carries only the version policy.
- **Removed:** `contracts/migrate_skill_names.py`, its fixture and test, and the "Formerly" lines in the skill
  READMEs.
- **`tools/check_retired_names.py`** (a static check of `run_all_checks.py`): fails on any maintained file that
  spells a retired name; the names are kept only as SHA-256 hashes (`contracts.skill_names.RETIRED_SHA256`). History
  files, release manifests, `docs/dev/` and evidence ledgers are not scanned. It replaces the retired-folder check of
  `tests/skills/test_reference_links.py`.
- **Profile ranges.** The ten shipped profiles and the registry fixtures accept contracts `<4.0` (was `<3.0`); the
  ams02-research companion declares `>=2.0` and is unaffected. Older 2.x artifacts with current names keep their
  outcome; fixtures, templates, theory-profile artifacts and examples move to 3.0.0.

## 0.16.0 (2026-10-20)

The communication skill is split into **hep-citations** (sources, citations, literature records) and **hep-authoring**
(papers, figures, diagrams, talks), with a literature-record artifact type and a citation check (restructuring plan,
version 6). Contracts 2.13.0. Static routing passes all 404 cases (394 original reassigned, none deleted, 10 added);
live evals (VALIDATION SPLIT-LIVE-EVAL, about $98 over three rounds): the skills are named hep-citations and
hep-authoring because the host lists skills alphabetically and names sorting after hep-computing let it draw
ambiguous detector requests; after round 2 and a targeted fix (hep-statistics owns whether two results agree) every measured regression is
back at main's level; a final full run scores 371 of main's 394 cases (main 369) plus 8 of the 10 new ones.

- **Two skills replace hep-communication.** hep-citations answers what a paper or an experiment published, whether a
  paper exists, the latest result, whether a source supports a claim and citation requests, from the bound profile's
  ledger or a primary source, never from memory, and owns literature records, matrices and `core/evidence`.
  hep-authoring drafts papers, theses, proposals, talks, figures, diagrams and referee reports. Each description names
  the other in its "Not for" part. The other skills hand write-ups to hep-authoring; the ams-02 profile lists both.
- **Skill names (contracts 2.13.0).** `hep-citations` and `hep-authoring` are skill names; `hep-communication` is a
  deprecated alias of hep-authoring (a warning, an error under `--strict-versions` and protected use), and the 0.11.0
  alias `research-communication` now points to hep-authoring. `contracts/migrate_skill_names.py` rewrites both to
  hep-authoring.
- **`literature-record` artifact type.** `manage_literature.py` (now hep-citations's) writes its record inside the
  common envelope (`producer_skill` hep-citations, status `user-supplied`), so a record in `artifacts_dir` passes
  `contracts/validate.py` instead of failing as `artifacts_dir.not_artifact`. The validator checks that sources and
  claims are keyed by their ids and still pass the evidence-ledger rules. `--into` still reads a bare record written
  before.
- **Citations never from memory: `check_citations.py`.** hep-authoring's new invariant says every citation comes from a
  literature record or a profile evidence ledger. The script reads `.tex`, `.bib` and `.md` drafts and matches each
  citation by identifier (DOI, arXiv id, INSPIRE record), then by stored key. A citation found nowhere is
  `not-verified` (exit 3). A citation recorded only at metadata level, or at another arXiv version, is a warning.
- **hep-citations content.** A literature guide is its entry reference: routing, rules, the latest-result
  procedure, reading profile evidence ledgers and handling a ledger that disagrees with a lookup, the reading
  workflow and an index. The lookup adapter is in the quick-question table. There are three worked examples and a
  citation-databases reference split out of `citations-and-bibliography.md` (hep-authoring keeps BibTeX hygiene and
  style). The two papers indexes of hep-authoring point to the literature guide, and crossing links between the halves
  are rewritten.
- **Shared code.** The audit report shape moves to `contracts/audit_report.py`, used by both halves. It cannot go
  into `core/`, because `core/` may import only `core/`. Literature identifier normalization moves to
  `core/evidence/identifiers.py`.
- **Routing.** The 40 cases that expected hep-communication now expect hep-citations (17) or hep-authoring (23). The
  `not`, `chain`, `turns` and `also_accept` values that named it are reassigned too. Ten cases are new:
  neighbouring and negative cases for hep-citations, four boundary cases between the halves, zh-Hans and ja
  literature cases, a writing-to-literature multi-turn case, and journey J13 (hep-citations → hep-theory →
  hep-statistics → hep-authoring). The ownership table gains five topics; the description-topics table gains rows for
  both skills. The capability map splits `claims-and-literature` into `literature-verification` and
  `claims-to-results`.
- **Plan step 0 (independent of the split).**
  - hep-computing's example-authoring tools (`generate_skill_example.py`, `validate_skill_example.py`,
    `check_example_diversity.py`) and the bundle check `validate_skill_bundle.py` are maintenance tools in `tools/`.
  - `example-authoring.md` is `docs/dev/example-authoring.md`. The task section contract lives in `lint_task.py`.
  - The EIC profile tests read the skill names from `contracts/skill_names.py`.
  - `tools/capability_map.py` derives its valid owners from the skill folders, so a stale owner fails.
  - `tools/check_routing_static.py` reports the description phrases that no case or topic pins (a report, not a
    failure).
  - `tools/measure_entrypoints.py` records each skill's quick-question load (SKILL.md plus its entry reference;
    a warning above 25,600 bytes): hep-citations 18,290 and hep-authoring 21,635 bytes, where hep-communication had
    24,451.
- **Link test.** `tests/skills/test_reference_links.py` checks both new skills, including links into the other skill
  and into profiles, and fails on any maintained file that still names the old skill folder.
- **Citation follow-up hops to hep-citations.** Asked mid-draft whether its citations are verified, hep-authoring
  now loads hep-citations instead of answering from its own resource table (`lit-turns-1` second turn: no skill in 7
  earlier runs, 2/3 live after the change; VALIDATION SPLIT-LIVE-EVAL).
- **Old skill names: one more release.** Migration option A of the restructuring plan: 0.16.0 keeps every deprecated
  name (the four 0.11.0 names and hep-communication) as a warning, and the message now names 0.16.0 as the release of
  the split. 0.17.0 (contracts 3.0.0) removes the aliases and `contracts/migrate_skill_names.py`; migrate old
  artifacts with 0.16.x.
- **Removed:** the pointer `docs/agentic-architecture.md` (renamed `docs/protected-data-architecture.md` after
  0.14.1; removal moved from 0.15.0 to here).

## 0.15.0 (2026-10-19)

Behavioral-eval round (`evals/behavior/`, L3 handoff chains): artifact checks on handoffs and on whole
`artifacts_dir` folders, skill handoffs to hep-statistics, and ML and unfolding tool fixes. Full L3 on main against
#150: Sonnet 43 of 48, Haiku 39 of 48, every fault case passes for Sonnet. Contracts stay 2.12.0.

- **`train_bdt.py` refuses validation parts it cannot score.** When no fold's validation part had both classes,
  every hyperparameter point scored NaN; the script still trained and saved fold models, then crashed writing
  `run_summary.json` (exit 1, a traceback and no JSON status). It now stops before training with exit 2,
  `"status": "rejected"` and each fold's validation counts, and says what to change (`validation_fraction`, fewer
  folds, a finer `event_number` key or more events). A fold whose own validation part is empty still trains, and the
  other folds choose the hyperparameters; the scikit-learn backend no longer crashes scoring that empty part. Seen in
  the L3 ML chain, where Haiku retried four configurations on the 16-event sample and gave up.
- **A BDT's ml-artifact names its fold models.** `skills/hep-ml/scripts/write_ml_artifact.py` read only a run
  summary's `checkpoint`, so `train_bdt.py`'s per-fold `models` were missing from `outputs`; they are now listed as
  `checkpoint:fold<k>`, and a `train_bdt.py` run folder with its ml-artifact passes the `artifacts_dir` check.
  hep-ml's workflow step 3 says configs, run folders and raw tool outputs go in a work folder, not `artifacts_dir`.
  In the L3 ML chain every Sonnet failure after #151 was these files left in `artifacts_dir`.
- **hep-ml hands limits and fits to hep-statistics, even when it was loaded first.** Its opening "Never" line now
  says that a limit, fit or significance with the model belongs to hep-statistics, which is loaded before computing
  one. In the L3 ML chain, Haiku with hep-ml loaded first never loaded hep-statistics in 11 of 12 runs across four
  versions, while workflow step 5 already said to load hep-statistics.
- **The L3 chains' remaining failures.**
  - `skills/hep-statistics/scripts/result_artifact.py` copies vectors and matrices of numbers into `results`, so an
    unfolded spectrum keeps its estimate, sigma and covariances. It also creates the `--out` folder: before, a missing
    folder raised a traceback. `references/unfolding.md` gives the command for an unfolded spectrum
    (`--paradigm likelihood-only --construction other --test-statistic none`). In the L3 unfold runs, agents left the
    result out, saying there was no artifact type for it.
  - `contracts/validate.py` on a directory accepts a file that an artifact there refers to by path, such as the
    `split_report.json` of `train_bdt.py`. The file is listed under `sidecars`. Before, such a file was an error.
  - hep-ml's references say to load hep-statistics for a limit, fit or significance with the model. Before, they
    linked straight into hep-statistics' references.
  - `skills/hep-detector/scripts/build_response.py` skips `#` comment lines in a CSV, as the other hep-detector
    scripts do. Before, every L3 unfold run had to strip a `# SYNTHETIC` header first.
- **Handed-over artifacts are validated on the quick path too, and unfolding loads hep-statistics.**
  - hep-statistics' Step 0 validates a handed-over artifact (`contracts/validate.py <file>`) before running a row's
    tool, even for one number. In the L3 fault cases Haiku took the quick path and skipped step 1's validation.
  - hep-detector's response reference says to load hep-statistics before unfolding or fitting, not to work from its
    unfolding reference alone; `skills/hep-statistics/references/unfolding.md` opens with the same instruction. In
    the L3 unfold chain Sonnet followed the direct link and never loaded hep-statistics.
  - The Resources note that repeated Step 0's script paths is removed, to stay within the 25,600-byte quick load.
- **`contracts/validate.py` checks a whole `artifacts_dir`.** Given a directory, it validates every JSON file under it
  and lists each one.
  - A JSON file without `artifact_type`, such as a raw tool output, is an error (`artifacts_dir.not_artifact`). Any
    other file is a warning (`artifacts_dir.non_json`), because an artifact may refer to it. Hidden files are skipped.
  - `--gate` still takes a single artifact.
  - hep-statistics' step 1 names the file it validates (`validate.py <file>`), so a handed-over artifact outside
    `artifacts_dir` is still validated before use.
  - Context-resolution step 5, and the final validate step of hep-detector, hep-measurement, hep-ml and
    hep-statistics, now run it on `<artifacts_dir>`. The two text-only rounds before it did not stop the agent from
    leaving raw tool outputs there.
- **Producing skills now hand their results to the next skill.**
  - hep-theory: after the comparison gate, it loads hep-statistics for the chi2 or fit and never computes it
    inline.
  - hep-detector: after its two validators, it loads hep-statistics for unfolding or a fit.
  - hep-ml: it writes the `ml-artifact` with `scripts/write_ml_artifact.py` into `artifacts_dir`, and loads
    hep-statistics for a limit or fit.
  - hep-statistics: it writes the `statistical-result` with `scripts/result_artifact.py` into `artifacts_dir`, and
    loads hep-communication for a written report.
  - Context-resolution step 5, in every `SKILL.md`, now says that durable results and handoffs in `artifacts_dir`
    pass `contracts/validate.py`, and that no scratch files go there. The step is the same length as before.
  - In the 2026-10-18 L3 runs, the chain cases failed on scratch JSON in `artifacts_dir` and on hand-written
    artifacts, and most runs never loaded the next skill.
- **The L3 checks are now on the path the agent takes.**
  - hep-theory's workflow step 5 runs `contracts/comparison/gate.py` before any chi2, pull or fit against data. On
    exit 1 it declares transformations or stops.
  - hep-statistics' workflow step 1 validates each handed-over artifact (`contracts/validate.py`, and for a
    response also `response_adapter.py --validate`) and stops on a contract error.
  - In the 2026-10-18 behavioral runs, no L3 run did either.
  - The duplicated Contents list of `skills/hep-statistics/references/core-stats-guide.md` is removed, to keep the
    quick-question load within 25,600 bytes.
- **Profile preflight.** `contracts/project.py <project-dir> --preflight` adds a `preflight` list to its output.
  - Each profile the project binds that ships in the plugin is listed with its `index.md` path, sha256 and text.
  - A bound profile outside the plugin (a local profile or a companion's) is listed as `not-in-plugin`; it is read
    as context-resolution step 3 says.
  - An invalid config lists nothing.
  - Without the flag the output is unchanged.

  Context-resolution step 1, in every `SKILL.md`, now makes this the first action in a project. In the 2026-10-18
  behavioral baseline, the bound profile's `index.md` was not read in 40 of Sonnet 5.5's 47 runs with a blocking
  failure and 63 of Haiku 5.5's 68 (`evals/behavior/README.md`).
- **Two new validator warnings**, for SKILL.md invariants that had no check:
  - `stats.construction_missing`: a frequentist limit names no construction (hep-statistics: approximations are
    named);
  - `ml.weights_not_separated`: weights enter the loss without separate `weights.training` and
    `weights.evaluation` blocks (hep-ml).

  Both are warnings, so artifacts that validated before still validate; contracts stay 2.12.0.

- `docs/agentic-architecture.md` is renamed `docs/protected-data-architecture.md` and retitled "Protected-Data
  Architecture: Blinding, Custodianship and Egress": it describes how blinded and private data are protected when
  an agent takes part, not an agent workflow. Section numbers and constraint IDs are unchanged. Every live
  reference is updated, including the stage reference in `skills/hep-computing/examples/agentic-loop-task.md`. The
  old path holds a pointer until 0.15.0. The planning ID AGENTIC-R5 is kept for traceability. Documentation and
  comments only; no behavior changes, contracts stay 2.12.0.

## 0.14.1 (2026-10-17)

Routing fix after the first live run of the cases added in batches A-D (`evals/routing/`, 117/135 on 0.14.0).
Contracts stay 2.12.0.

- Descriptions: hep-detector names geomagnetic cutoff backtracing (OTSO); hep-theory names importing a published
  HEPData, CSV or FITS table for a comparison; hep-computing's "Not for" names both owners. The four cases that went to
  hep-computing in both languages now route to their owners; a 180-case check of the three skills showed no
  regression (repeats against 0.14.0 for every case that changed).

## 0.14.0 (2026-10-17)

The upgrade plan v1.3 (88 items in six batches, PRs #131-#136). Contracts 2.12.0: vocabulary and optional fields only
(levels, two artifact status labels, four effects and a composition, optional measurement-spec fields, the profile kind
`reference`); a 2.11 artifact keeps its outcome. Every analysis-check rule stays in shadow mode. The batch notes below
say "no version bump" for each batch; this release is that bump.

Upgrade plan v1.3, batch 0a (F-01 to F-15): correctness and risk fixes, each with a regression test that fails on
its parent commit (VALIDATION UPGRADE-0A). Contracts stay 2.11.0 with one additive vocabulary change (F-14); no
version bump. Every analysis-check rule stays in shadow mode.

- Statistics.
  - `covariance_fit.py`: a grid fit whose optimizer stopped before converging is `failed` (exit 1), not `ok` (F-01).
    A plugin model runs only with `--allow-plugin`, its path is read relative to the input file, and its errors are
    `failed` JSON, never a traceback (F-09).
  - `result_artifact.py --paradigm frequentist|bayesian|likelihood-only` (default frequentist, unchanged output); a
    Bayesian result is written from `bayes_diagnostics.py diagnose` output with priors, sampler and convergence (F-02).
  - `li_ma_significance.py` prints `status`, `method_kind: asymptotic` and a low-count warning (F-03).
- Script contract (F-04). `core/status.py` (owner hep-computing): run statuses, exit codes 0-3, the mapping to
  artifact status labels and `add_status_argument`. The plugin-wide test `tests/skills/test_cli_contract.py` checks
  exit codes, a JSON status on a refused input and `--status`; the scripts of the other skills that print no JSON
  status on a refused input are listed there for follow-up. `inference.py --on-out-of-domain reject` exits 1 (was 4)
  with status `refused`. The hep-theory and hep-ml scripts print JSON statuses on refused inputs and take
  `--status`, echoed as `status_label`.
- `review_analysis_change.py`: every verdict other than accept exits 1; text outside the Latin script, which the
  English-only patterns cannot judge, is `needs-human-review` (F-05).
- `pid_separation_power.py`, `cherenkov_angle.py`, `geomagnetic_cutoff.py` report `inputs` and `defaults_used`
  and warn when a detector parameter or the dipole moment is defaulted; `geomagnetic_cutoff.py --epoch` (F-06).
- Partition merge rules (F-07): `sum`, `min`, `max`, `first`, `concat` per key (`engine.merge(rules=)`,
  `local_partition.py merge --rule`, `batch_campaign.py merge/report --rule`). Undeclared keys still sum; an
  undeclared key named like a non-additive quantity (seed, median, mean, quantile, min, max, rate, fraction) is
  refused.
- hep-ml hashes (F-08): `train_classifier.py` records `split_manifest_sha256`, `calibration.py` records
  `model_hash`, `inference.py` refuses a calibration made for another model and reports a changed split manifest.
- No `__pycache__` from scripts (F-10): 40 scripts set `sys.dont_write_bytecode` before importing siblings or plugin
  packages; `tests/skills/test_no_bytecode.py` runs every CLI from a copy of the plugin.
- Documentation consistency (F-11): the ninth derivation status in the hep-theory README and reference; the uproot
  claim of the hep-computing README; the communication-evaluation row; the SKILL.md size record; the solar cycle as
  a SILSO lookup; `train_classifier.py` drops `accuracy_weighted`; RooFit's `AsymptoticError` treats weights as known.
- Communication (F-12): the paper skeleton uses `unsrturl` (prints eprints and DOIs) and a `[VALUE NEEDED]`
  headline; the claim-wording patterns cover Simplified Chinese.
- Side effects (F-13): a local partition worker gets a default timeout of 3600 s; `check_diagram_sources.py
  --no-mermaid`; the CERN EOS note says to ask before writing.
- Vocabulary (F-14): core levels `top-of-instrument` and `top-of-atmosphere`; the synthetic cosmic-ray spec uses the
  first.
- Documentation-claim tests (F-15) for the hep-statistics and hep-detector statements about script output. The audit
  found that `validate_covariance.py` and `validate_response.py` did not label their output `[General method]` as the
  core/stats guide says; their CLI output now carries the label (also on a refused input).

Upgrade plan v1.3, batch 0b (B-01 to B-05): budgets and entry points (VALIDATION UPGRADE-0B). Live routing has not
been run for the new descriptions and routing tables (gate G2).

- Budget (B-01): `tools/measure_entrypoints.py` warns above a 12,288-byte SKILL.md target (waivable in
  `tools/budget_exceptions.json`) and fails above 16,384 bytes or 500 lines; descriptions stay at 1,024 characters
  (Agent Skills specification), the registry at 3,072 bytes. Output gains `warnings`; `--root`.
- Routing tables (B-02): every SKILL.md has a 1.7-2.0 KB "request -> file or script" table under `## Resources`;
  SKILL.md files are 7,895-9,322 bytes.
- Lighter entry references (B-03): the hep-measurement guide puts routing first and moves the cosmic-ray invariants
  to `cosmic-ray-measurements.md`; the detector principles summary links instead of repeating the comparison tables
  and checklists; `ml-analysis.md` is a 7 KB core with four subfiles; the papers guide keeps the method (review modes
  and the reference index move to `papers-review-modes-and-reference-index.md`); the core/stats guide's failure
  modes move to the command reference. SKILL.md plus entry reference is at most 25,321 bytes for every skill.
- Descriptions (B-04): six descriptions from the plan's Appendix J (hep-measurement unchanged; hep-communication
  keeps "compatibility", a recorded routing fix); 18 routing cases (259 in all).
- Reference soft budget (B-05): `tools/reference_inventory.py` warns, without failing, on an entry reference's
  routing part above 4 KB and on any reference above 24 KB.
- `validate_covariance.py` and `validate_response.py` label their CLI output `[General method]`, as the core/stats
  guide says (follow-up to the F-15 audit).

Upgrade plan v1.3, batch A (Th9, Th7, D7, D1, M5, Th3, ML2, Com1, Com3, X3, X1, X2): test bed, foundations and scope
(VALIDATION UPGRADE-A). Contracts stay 2.11.0 with one additive optional field (M5, gate G4); no version bump.

- Constants and particle/nuclear data (Th9): `core/constants` (steward hep-theory) with CODATA 2022 (exact SI
  constants marked exact; hbar, hbar c and (hbar c)^2 derived from the exact h, c and e), a PDG 2026 subset of 32
  particles (via `pdg` 2026.0; CC BY 4.0) and AME2020/NUBASE2020 data for 40 nuclides, each value with uncertainty,
  unit, source and edition; full tables through user-supplied AME/NUBASE files. New CLI
  `skills/hep-theory/scripts/physical_data.py` (`get`, `particle`, `nuclide`, `convert`, `qvalue`, `edition`, `list`;
  `particle --backend pdg` with the new optional extra `pdg`, gate G5). `geomagnetic_cutoff.py` takes its masses from
  core with bit-identical output. A scan of the code of skills/, core/ and profiles/ refuses unlisted mass literals;
  the CODATA 2018 pins of two theory profiles are allowlisted with their claim IDs.
- sci-fix (Th9, gate G7): `pid_separation_power.py` (and `cherenkov_angle.py`, which uses its table) take the CODATA
  2022 / PDG 2026 masses instead of rounded ones; the He4 Cherenkov test values move by at most 3e-9 relative (old
  and new values in the commit and the test).
- Kinematics (Th7): `core/kinematics/fourvector.py` and `skills/hep-theory/scripts/kinematics.py`: two-body decays
  (Kallen function), Lorentz boosts, invariant masses, Mandelstam variables, fixed-target thresholds, Dalitz
  boundaries, rapidity and pseudorapidity, width/lifetime/c tau.
- Detector (D7, D1): `toy_spectrometer.py`, a seeded synthetic spectrometer with a fictional configuration (layers,
  field model, charge estimator, velocity detector, species, eras, periods; byte-reproducible from the seed);
  `propagate_scale_distortion.py` (`response`, `events`: scale, inverse-offset, resolution and plugin modes, the
  opposite-sign ratio, `{nominal, up, down}` variations, a correlated covariance block, `--validation-record` on
  request) and "Propagating a calibration residual" in `calibration-and-alignment.md`.
- Measurement (M5): scaling classes of systematics (statistical-like, floor, mixed) in `systematics.md`; optional
  spec field `systematics[].scaling` (gate G4).
- Theory (Th3): charge-sign-dependent modulation in the force-field section of `cosmic-ray-propagation.md` (drift
  limits, polarity eras, one phi per period; the cycle-25 reversal cited from arXiv:2606.15259 with its hedging).
- hep-ml (ML2): `make_grouped_splits.py --stratify-column` and composite `--group-column` keys;
  `check_split_integrity.py` reports per-stratum coverage.
- Communication (Com1, Com3): planned claims (`kind: planned`, `recheck_by`) are flagged after their date
  (`manage_literature.py`, exit 3) and never support a measured result (`audit_claims.py`); the glossary template adds
  collection time, exposure (normalization, with effect IDs), data exposure (blinding), rigidity and momentum in
  English and Traditional Chinese, and `check_terminology.py` warns on mixed use.
- Scope (X3, X1): `docs/capability-map.json` and `.md` (owner, state, in v1; generated by `tools/capability_map.py`);
  `check_routing_static.py` requires a limited-support routing case for every domain outside v1; a generated "Scope
  of v1" section in `docs/routing-contract.md`; routing cases `th-scope-2`, `th-flavour-2` and three more
  limited-support cases.
- One owner per topic (X2): the propagation equation, B/C and the force-field formula live in hep-theory, period
  searches in hep-statistics; the other copies are links. `tools/reference_inventory.py` makes a cross-skill overlap
  an error.
- Routing cases: 282 (23 new).

Upgrade plan v1.3, batch B (C1, M1, D9, D5, D10, D11, M7, D8, M3, D6, S1, S6, ML1, ML3, S11, and the first part of
E-3): tools needed before a detector-configuration change (VALIDATION UPGRADE-B). Contracts stay 2.11.0 with additive
changes behind gate G4 (one effect, one composition, optional spec fields); no version bump.

- Time-sliced inputs and collection time (C1, M1): `skills/hep-computing/assets/time_slice_reduction.py`
  (deduplicate by a stable key, then sum; partials merged through `core/partition`); `collection_time.py`
  (`accumulate`, `--emit-partial`, `merge`): live time above the cutoff per era, time bin and variable bin, from a
  declarative configuration with no defaults. Effect catalog: `cutoff_transmission` and the composition
  `exposure_acceptance_livetime_transmission`, with coverage entries; the analysis check picks the composition a
  factor table completes, so existing reports are unchanged.
- Responses (D9, D5): `build_response.py` writes a validated response artifact from matched truth, reco, weight and
  selection (resolution core and tails, multinomial MC uncertainty, `--fold`); `mix_period_responses.py` mixes era
  responses per truth bin with acceptance x collection time, or stacks them for a joint fit.
- Detector (D10, D11, D8, D6): `multisample_pid.py` (charge from many samples with the leakage matrix; likelihood
  ratio with the efficiency-rejection curve); `stability_monitor.py` with `core/stats/change_point.py` (trends,
  change points and CUSUM with toy-calibrated thresholds, proposed calibration eras never written into a spec);
  `tag_and_probe_efficiency.py --probes` with frequency or sampling weights (Kish n_eff), `--bins`, and no cap on the
  total; "Adding a tracking layer to a running detector".
- Measurement (M7, M3): `spectrum_transform.py` (a bin-averaged flux in another spectral variable with an isotope
  composition and its covariance); optional spec fields `eras[]` and `systematics[].era_correlation` with four era
  review rules in `review_measurement_spec.py` (gate G4).
- Statistics (S1, S6, S11): `split_consistency.py` (split samples with the shared covariance subtracted; asymptotic
  and toy p-values; Sidak correction for several splits); "Multi-era joint fits"; `roofit_fit_check.py` maps a saved
  RooFitResult (status, covQual, EDM) to the result status and requires a declared error treatment for weighted data.
- hep-ml (ML1, ML3): era changes in ML studies; `train_bdt.py`, a cross-trained BDT (xgboost or scikit-learn
  HistGradientBoosting; new optional extra `bdt`, gate G5) with a declared negative-weight policy, Asimov or AUC
  selection on validation folds, no pickle.
- Example `examples/multi-era-fit/` (E-3, first part): the chain above on two synthetic eras with a layer added
  midway; joint-fit coverage 0.689 over 1,000 toys; S1 catches a 5% offset in one era.
- Routing cases: 312 (30 new).

Upgrade plan v1.3, batch C (Th1, D4, D3, D2, M4, E-1, Th8, M8, M10, Th4, Th10, Th12, S2 with the E-3 projection, S7,
S8, ML4, ML3 extensions, S11 extensions, C7, Com6, Com7, D13, D14, E-2, E-4) (VALIDATION UPGRADE-C). Contracts stay
2.11.0 with additive changes behind gate G4 (two effects, two artifact status labels, an optional spec field, a
profile kind); no version bump.

- Nuclear physics in material and species (Th1, D4, D3, D2, M4, M8): nuclear cross-section conventions;
  `survival_feeddown.py` (survival probability and first-order feed-down; effects `survival` and
  `fragmentation_feeddown`); `charge_confusion_rate.py` (template, control, gaussian-core reference);
  `species_response.py` (block responses for species migration; a double count between a block and the correction
  chain fails); spec field `coupled_backgrounds` with rule `coupled.fixed_subtraction`; `isotope_fraction.py`.
- Theory (Th8, Th4, Th10, Th12): `import_published_table.py` (CSV, FITS, HEPData to a dataset record with a
  provenance sidecar; no network); `neutrino_oscillation.py` (PDG PMNS convention, vacuum and constant-density
  matter; neutrino oscillations enter v1); `running_coupling.py` (alpha_s at 1-4 loops with threshold matching) and
  `particle-physics-essentials.md`; `decay_chain.py` (Bateman and matrix exponential) and
  `nuclear-physics-essentials.md`; `core/constants` converts year-unit half-lives with the NUBASE2020 year
  (365.2422 d).
- Measurement (M10): rare-event and neutrino measurements (exposure and live time, ROI without unblinding, salting,
  background budget, quenching, near/far).
- Statistics (S2, S7, S8, S11): `project_uncertainty.py` (label `projection`, refused by the publication gate);
  `--allow-outside-validated-range` on every overridable core/stats cap (label `outside-validated-range`, refused
  without a validation record); `tail_extrapolation.py`; `roofit_fit_check.py toys` and `crosscheck`, and
  `roofit-and-roostats-methods.md` (the RooFit sections of `likelihood-fitting.md` moved there).
- hep-ml (ML4, ML3): `domain_shift_report.py` fills the ml-artifact `domain_shift` block; `train_bdt.py` regression
  and mass-sculpting report; `export_bdt.py`; external TMVA or LightGBM scores through the inference checks.
- Computing (C7): ROOT usage patterns and `check_histogram_errors.py` (PyROOT or uproot); the object / interval /
  efficiency boundary in `docs/routing-contract.md`.
- Communication (Com6, Com7): paper blueprints and `check_manuscript.py --blueprint` (advisory);
  `render_results.py` (macros and tables traced to artifacts, synthetic watermarks a final build refuses), the PDG
  rounding rule, `check_manuscript.py --numbers`, `audit_claims.py --compare`.
- Detector (D14, D13): `detector-design-principles.md` and `tracker_resolution.py`; the sourced detector atlas, a
  new profile kind `reference` at `profiles/reference/detector-atlas/` (60 claims for six experiments) with
  `detector_atlas.py`; hep-detector owns `detector design principles` and `sourced detector atlas` (gate G3).
- Examples: `examples/bc-fragmentation/` (E-1), `examples/pbar-p-curvature-offset/` (E-2),
  `examples/analysis-to-paper/` (E-4); `examples/multi-era-fit/` gains the S2 projection check (new keys only).
- Routing cases: 356 (44 new; `th-scope-2` becomes a direct case).

Upgrade plan v1.3, batch D (S3, S4, S5, S9, S10, M2, M6, M9, Th2, Th5, Th6, Th11, C2, C3, C4, C5, C6, Com2, Com4,
Com5, D12, and the D13 expansion) (VALIDATION UPGRADE-D). Contracts stay 2.11.0; no version bump. Two new optional
adapters wrap third-party code that the plugin never bundles (gate G5).

- Statistics (S3, S4, S5, S9, S10): `build_covariance.py` ([Proposal] covariances from declared correlation models,
  with a length scan; a non-PSD block is reported, never repaired); `covariance_fit.py` joint fits with a per-dataset
  `scale_nuisance` (unchanged without the declaration); `periodicity_scan.py` (weighted generalized Lomb-Scargle with
  white, AR(1) or OU surrogates and a band-maximum global p-value); `time_structure.py` (change points with a
  toy-calibrated penalty, lags with autocorrelation-preserving surrogates); `adapters/unfolding/` (pyunfold, and
  RooUnfold when built, with the plugin's own closure, stress and coverage validation).
- Measurement (M2, M6, M9): `acceptance_from_generation.py`; `cosmic_ray_flux.py` reports a free bin-width unit and
  has an asymptotic interval beyond the Feldman-Cousins grid (`auto`); `orbit_averaged_geomagnetic_cutoff.py` maps
  retrograde inclinations and takes `--edges`; `anisotropy.py` (right-ascension exposure, first harmonic, dipole
  projection, amplitude upper limit, spurious-modulation checks).
- Theory (Th2, Th5, Th6, Th11): `lepton_energy_losses.py`; `dm_direct_rate.py` and `dark-matter-phenomenology.md`
  (dark-matter phenomenology conventions enter v1; interpreting an excess stays outside v1); `coalescence.py` and
  `light-nuclei-coalescence.md`; `secondary_gamma.py` and `astroparticle-essentials.md`.
- Computing (C2-C6): `environment_manifest.py pairs`; the preservation checklist; an uproot reader for
  `summarize_histogram_statistics.py` and the Python floor tiers; columnar and large-scale data with
  `assets/chunked_histogram.py`; analysis workflows with `run_workflow.py` and a Snakefile template.
- Communication (Com2, Com4, Com5): the flux-measurement reporting policy 1.2.0 (refold kit, collection-time
  definition, bin position, variable conversion, era); seven more venues with sources or to-verify, Chinese
  typesetting and a XeLaTeX thesis skeleton, diagram files by extension, read levels in reading notes and
  `build_lit_matrix.py --require-provenance`; `spectrum_plot.py` (dataset-records only, a stated bin position,
  status labels, overlays never combined).
- Detector (D12, D13): `adapters/geomagnetic-backtracing/` runs OTSO (GPL-3.0) as a separate program with a
  user-supplied interpreter, never imported or bundled; the detector atlas adds Belle II, ALICE, DUNE, JUNO, XENONnT
  and the Pierre Auger Observatory (12 experiments, 123 claims).
- Routing cases: 394.

## 0.13.1 (2026-10-17)

G-ENFORCE inputs completed for the full v6.3 suite set, and README updates. Contracts stay 2.11.0, and every
analysis-check rule stays in shadow mode. The companion ams02-research needs no change.

- `permit.py check-report` (advisory, v6.3 G-ENFORCE inputs):
  - It refuses a report whose roots fall below the purpose policy's new optional `min_evidence_level` (`declared` or
    `campaign-recorded`; O15).
  - It treats a per-root evidence level that does not follow from the report's `r-run.campaign` outcomes as a hand
    edit (`permit.report_inconsistent`).
  - It never counts a model-only bundle toward formal use (`permit.report_model_only`; O13).
- The shadow difference review (`analysis_check.difference_review`) covers the model and run cases.
  - A legacy model-card error and the new rule deciding the same question are classified as agreeing:
    `stats.duplicate_auxiliary` with `r-aux.use`, and an unconstrained parameter or POI mismatch with
    `r-model.pairing`.
  - No case leaves a difference unclassified (`docs/dev/v6.3/shadow-review.md`).
- `docs/dev/v6.3/custodian-gate-requirement.md` adds the post-execution conditions, the evidence floor, the
  integrity of evidence levels and the model-only rule for the custodian's gate.

## 0.13.0 (2026-10-16)

v6.3 analysis-check programme completed on synthetic cases. The release adds:
- the model-card suite (M2b model part);
- the stage-1 custody inventory (V30);
- run lineage with result bindings (M2c).

All 80 V parts pass. **Contracts 2.11.0**: new sidecar formats only (the model bundle mode, the pairing contract, the
result binding); no artifact type changes, and a 2.10 artifact keeps its outcome. Every analysis-check rule stays in
shadow mode: reports are diagnostics, enable no gate, and are self-reviewed (C15). The companion ams02-research needs
no change: it requires hep-research >=0.11.0, and its namespace check against this release reports no findings.

- Run lineage `run-lineage/v1` (v6.3 M2c; design `docs/dev/v6.3/m2c-design.md`; decision `m2c-proposal.md`), opt-in
  and in shadow mode.
  - **Two-stage check.** A chain context selects the suite, and its obligations are frozen before execution.
    - Before execution they are unverified (`check.not_executed`).
    - After execution, `analysis_check.py check ... --results BINDING [--project DIR]` assesses them against a result
      binding: a new sidecar, `contracts/schemas/result_binding.json`, written after execution and never inside the
      bundle.
  - **Five rules** (owner hep-computing):
    - `r-run.binding`: the same bundle and lock, and the root's unit, scope and binning. A different lock is semantic
      drift. The attribution is a declaration.
    - `r-run.status`: one named, successful terminal run or a complete merge. Failures propagate; cycles and
      duplicate run IDs are rejected.
    - `r-run.closure` (R-CLOSE): each input maps by explicit reference to a frozen item, an external manifest entry or
      a bound upstream product. A re-serialized JSON input is a derived input.
    - `r-run.campaign`: the adapter's computational-run, the `state.json` collection records, the chunk files and one
      common recorded execution bundle (`digest_of`, `check_campaign`) must agree, or the root stays at the declared
      level.
    - `r-run.blinding`: implements the approved `allowed_outputs` matching rule. Only exact `path:` or `artifact:`
      entries match; unprefixed entries match nothing.
  - **Reports.** A post-execution report states its phase, the binding's digests and the execution evidence level
    per root. It carries digests and labels only, never result values.
  - **`permit.py check-report`** refuses a post-execution report whose cited results are not in the permit's
    `artifacts`, or whose execution bundle is not the permit's.
  - **Refusal matrix.** It gains three result-binding rows: `validate.py` and the measurement-spec review refuse a
    binding, and `dependencies.py` accepts it, the same documented behaviour as for a check context.
  - All 80 V parts of the programme pass. The run-lineage V cases are V20, V32, V33, V38, V53, V54, V55, V56, V61, V62,
    V63 and V70, plus the post-execution part of V60.

- New `contracts/custody.py PROJECT_DIR [--local DIR ...]` (v6.3 D12b, V30). It is a custody inventory of every
  profile a project sees, at companion transition stage 1: an inventory and report only, which loads nothing
  differently and relaxes no refusal.
  - **Plugin profiles:** public, because of where they ship.
  - **Folders supplied at run time** (a companion's `--local`): known-controlled with custody metadata missing,
    `unverified`.
  - **A project's own local profiles:** custody `unknown`, `unverified`.

  A missing `custody_domain` is never read as public, even when a local profile's content looks public. Rejected
  profiles keep their rejection codes.
- Model suite `model-card/v1` (v6.3 M2b model part; design `docs/dev/v6.3/m2b-model-design.md`), opt-in and in shadow
  mode.
  - **New bundle mode `model`**, for model-only diagnostics: `analysis_check.py freeze --mode model`. It takes one or
    more `model-card` items. The context names `models`, `evaluations` (one likelihood each, with explicit
    cross-model `shared_parameters`) and `model_roots`. A new binding type, `observes`, ties a model's `aux_id` to one
    observation, identified as an item plus a JSON pointer.
  - **Four rules**, owner hep-statistics:
    - `r-model.root`: the root intent.
    - `r-model.pairing`: exactly the O03 pairings P1–P3 of the new pairing contract
      `contracts/semantics/model_pairings.json`, which the semantic lock pins. Anything else is `unsupported`.
    - `r-aux.use` (R-AUX): an observation encoded by two constraint terms of one evaluation is violated; an unbound
      constraint leaves the others unverified; two components of one file stay distinct.
    - `r-share.parameters`: incompatible cross-model shared parameters are violated; compatible ones and joint
      evaluations of several cards are unsupported, because the adapter has no combiner.
  - **Other changes:**
    - A chain bundle that selects a model suite is refused (`bundle.suite_mode`).
    - The pyhf-combine adapter's refusal of Poisson and log-normal constraints, and its fixed parameter bounds, are
      now tested.
    - hep-statistics' nuisance-modeling reference names the check.
  - V06, V07, V08, V46, V47 and the model parts of V11, V15, V18, V24, V25 and V64 pass (67 of 80 V parts).

## 0.12.0 (2026-10-16)

v6.3 analysis-check programme (M0–M3, opt-in and advisory), the cosmic-ray propagation adapter and heliospheric
modulation profile (WP13–WP16), and fixes. **Contracts 2.10.0** (capability `measurement:correction-keys-v1` and the
analysis-check sidecar formats; no artifact type changes, a 2.9 artifact keeps its outcome). Every analysis-check rule
is in shadow mode: its reports are diagnostics and enable no gate. `experiment:ams-02` drops the undefined, unused
level `crflux:local-interstellar`. The companion ams02-research needs no change (it requires hep-research >=0.11.0;
its namespace check against this release reports no findings).

- **Contracts 2.10.0.** The v6.3 analysis-check additions are now a contracts minor: the capability
  `measurement:correction-keys-v1` and the sidecar formats of `contracts/analysis_check.py` (analysis bundle /2, check
  context, semantic lock, check report, validation record, effect catalog, operator coverage, rule registry). No
  artifact type changes; a 2.9 artifact keeps its outcome. All analysis-check rules stay advisory and in shadow mode.
- `experiment:ams-02` no longer declares the level `crflux:local-interstellar`. No file defined it and nothing used
  it (`docs/dev/v6.3/crflux-review.md`); `crflux:top-of-instrument` is unchanged. Interstellar spectra keep their own
  terms in the theory profiles (`crsr:local-interstellar`).
- `recipe_semantics.py` refuses an `--upstream` artifact that requires a capability it does not implement
  (`semantics.upstream_unknown_capability`; nothing is read from it). No existing fixture declares such a capability,
  so no existing output changes (v6.3 G-ENFORCE step 1, refusal matrix).
- Advisory report check (v6.3 D10): `permit.py check-report` counts an analysis-check report only among an accepted,
  bound review's evidence, about the permit's bundle, consistent with its own obligations (a hand-edited pass fails),
  from the suites and checker of the custodian's purpose policy, complete and without violation; a pre-execution
  report passes only if the policy accepts it (codes `permit.report_*`; `formal_use_allowed` stays false). The
  existing `permit.py verify` is unchanged. `attestation.py` digests an analysis bundle 2.0.0 with the 1.0.0 rule.
  `analysis_check.py check --exceptions FILE` judges scoped exceptions (accepted only for a waivable rule, the
  finding as reported, a person, a rationale and a future expiry); they never change a state. The requirement for
  the custodian's gate is `docs/dev/v6.3/custodian-gate-requirement.md`.
- Shadow review and refusal matrix (v6.3 D09). `analysis_check.difference_review` classifies every legacy finding and
  every new violation (artifact-local, recipe-local, agrees, new-decides, new-only); on the chain and ratio cases none
  is unclassified. `contracts/rules/refusal_matrix.json` (record `docs/dev/v6.3/refusal-matrix.md`) states what each
  old entry point does with each new format, measured on this tree and on the 0.11.0 release: two readers do not
  refuse (`dependencies.py` accepts a check context; `recipe_semantics.py --upstream` reads capability-gated
  correction keys) and are listed as release blockers.
- Definition snapshots and migration (v6.3 D11b). `analysis_check.py freeze --snapshots DIR` stores every definition the
  semantic lock pins (coverage contracts, catalog effects, compositions, member-set closures, suites, rule registry)
  content-addressed; `check --snapshots DIR` reproduces a subject whose installed definitions changed from that
  snapshot (report `semantics_source: snapshot`, with the installed differences listed), leaves it unverified when a
  pinned digest is missing (never falls back to the latest) and reports a rewritten snapshot as invalid input. The
  lock now pins the suite files too; a changed checker code alone is reported (`checker_changed`) as a new assessment,
  not as a definition difference. New `contracts/migrate.py` converts items of a frozen bundle (lossless converter
  `recipe-1.0.0-to-1.1.0`) into a new folder leaf to root and writes `MIGRATION-COMPLETE.json` only after the new
  bundle verifies and loads; on failure no marker is written and the original files are unchanged.
- Ratio subset (v6.3 D07, suite `ratio-subset/v1`): a check context may select further suites and name ratio roots of
  two chain roots. `r-ratio.operands` requires compatible operands, `r-ratio.cancellation` counts a claimed
  cancellation as exact only for the same factor instance, selection and power with a nonzero factor (different bins
  of one calibration table leave a residual, summarized per bin), and `r-ratio.correlation` needs a validation record
  (new schema `validation_record.json`, bundle role `validation-record`) or a sourced or scoped declaration; bare
  claims stay unverified. The coverage contract now states the efficiency factor power of `correct_efficiency` and
  `divide_effective_exposure`. Model-card checks are not built.
- Analysis check hardening after review (v6.3 M2a): recipes, tables, coverage contracts and spec corrections are
  checked against their schemas at freeze (refused) and at check time (input invalid, never a traceback); duplicate
  spec `effect_id`s are invalid; `freeze` writes the context and lock only after every check passes and refuses an
  output path the context or lock would use; an outcome reached through a declaration is flagged whatever its state
  and the formal-use view demotes declaration-based `not_applicable` too; a root needs its recipe's estimand; factor
  tables need finite, non-empty bins; an uncomparable target scope is unverified, not a conflict; an inventory that
  differs only because definitions drifted is reported as drift (exit 3), not invalid input; malformed CLI inputs
  exit 2.
- `review_measurement_spec.py` takes `--check-bundle BUNDLE --check-root DIR` (opt-in, v6.3 D17): the review then
  carries `analysis_check`, a bounded summary of the cross-artifact check (status, coverage, consistency, missing
  bindings, one row per violated or unverified obligation with its next step), capped at 8 KiB per page. The verdict
  and exit code are unchanged, and without the flags the output is identical. The review reference names the call.
- Old-table reader `contracts/analysis_checks/readers.py` (v6.3 D11a): the chain rules read the 1.0.0 operator-semantics
  table through the coverage contract the semantic lock pins; an unpinned or changed contract, or a table that no
  longer matches the contract, gives no operators (unsupported). The table file is never upgraded.
- Chain rules of the `counting-chain/v1` suite (v6.3 D06, `contracts/analysis_checks/rules.py`), each returning one
  of five states with a registered reason code: R-REAL (a spec correction is realized by exactly one compatible
  application in each instance it applies to; no broadcast without a spec `target_scope` or an `instance_mapping`
  declaration; a conflicting `application_id`, scope, variation or calibration is a description conflict), R-STAGE
  (applied_in against the operator's stage), R-REP (no member applied twice on one computation path, judged from
  `input_of` data flow; variation labels and calibrations grant no exemption, opaque scopes stay unverified, a declared
  exclusion for one selection is a contradiction), R-COMP (a parent factor and its decomposition on one path; per-bin
  factor tables summarized per relation without values) and R-RESP (unfolding needs a bound unfolding response; a
  spec that says unfolding against a chain that does not unfold is violated; forward folding is unsupported).
- `contracts/analysis_check.py check BUNDLE --root DIR [--out REPORT] [--previous REPORT]` (v6.3 D05c) evaluates a v2
  bundle's frozen obligation inventory and prints a report (schema `check_report.json`): input validity, coverage
  (completed over all), consistency, per-obligation state with reason and evidence pointers, declaration-based flags
  and a formal-use view that counts them as unverified, legacy L1 and L2 findings in their own field, lock differences
  and the scope delta against a previous report. An obligation whose rule did not run is unverified. `assessment_id`
  binds subject, suite, rules, rule registry, checker code, readers and settings. Exit codes 0/1/2/3 with precedence
  2 > 1 > 3 > 0; the report is a sidecar that is never written into the bundle or over an existing file, and
  `summary REPORT` pages a bounded agent summary. The suite's rules are registered in `contracts/rules/registry.json`
  with reason codes for all five states.
- New opt-in `contracts/analysis_check.py` with analysis bundle 2.0.0 (`hep-research-analysis-bundle/2`, schema
  `analysis_bundle_v2.json`; v6.3 D05b): per-mode roles (chain: one spec, environment lock, check context and semantic
  lock, at least one recipe), unique item IDs, and for JSON items both the canonical and the bytes digest. New roles
  `response`, `dataset-record`, `context`, `semantic-lock`, `coverage-contract`. `freeze` completes the check context
  (schema `check_context.json`) with the obligation inventory of the suite (`contracts/rules/suites/`), generated
  deterministically by `contracts/analysis_checks/obligations.py` from roots, instances and spec corrections only, and
  records the semantic lock (`semantic_lock.json`, `contracts/analysis_checks/lock.py`: definitions in use with their
  digests and member-set closures). Bundle 1.0.0 and `contracts/analysis_bundle.py` are unchanged; that reader refuses
  a v2 bundle by its schema.
- New capability `measurement:correction-keys-v1` (v6.3 D05a): a measurement-spec that declares it may give each
  correction the R4 keys `target_scope`, `calibration_digest`, `variation_id`, `stage` and an `application_id` (a
  recipe `step_id`); `validate.py` then knows them and rejects a malformed one (`measurement.bad_correction_key`). A
  spec without the capability keeps its `measurement.unknown_key` warnings, and a reader without the capability refuses
  the spec. New pure modules `contracts/analysis_checks/` (`scope.py`: bounded `axis:value` scopes where a missing
  axis is never a wildcard; `instances.py`: read-only recipe instance views that fill only unspecified keys, with a
  source pointer per field; `context.py`: check-context bindings and attributed declarations, never a rule waiver).
- New effect catalog `contracts/vocab/effects.json` and operator coverage contract
  `contracts/semantics/coverage/differential-flux.coverage.json`, checked by `contracts/effect_catalog.py` (schemas
  `effect_catalog.json`, `operator_coverage.json`; v6.3 D04). The catalog classifies effects (an efficiency class with
  listed members) and states conditional compositions (exposure = acceptance × live time only under its listed
  conditions). The coverage contract binds the existing `differential-flux` table by its digest and lists, per
  operator, its stage, the effects and class members it covers and its factor powers; where the table leaves the
  efficiency members of an operator undefined (`unfold_with_efficiency`, `divide_effective_exposure`), every member is
  unverified rather than inferred from the class. `coverage_state` and `resolve_members` (member closure with its
  dependencies and digest) are for the later chain checks. The legacy table, its digest, `IMPLIED_CORRECTIONS` and
  the `<x>_efficiency` rule are unchanged, and no existing entry point reads the new files.
- Profile loading respects load errors everywhere (v6.3 D03a). New `contracts.registry.load_registry` separates usable
  profiles from rejected ones (a profile with an error of its own, such as `profile.incompatible_version`, a namespace
  collision, or a missing or rejected dependency); `validate_registry` and the `registry.py` CLI output are unchanged.
  `load_project` binds only usable profiles and reports `project.profile_rejected` for a bound one that did not load
  cleanly (`project.py` still lists every bound id); `project.resolve_context` returns decision `invalid` for a project
  with errors. Behaviour changes: `review_measurement_spec.py --profiles-from` now exits 2 when the project config has
  errors (it used to review with whatever loaded), and `communication_project.py` reports
  `resolution.project_config_invalid` as an error and binds no profile (it was a warning, with the profiles still
  used for ledgers and vocabulary).
- Namespace ownership at load time: each namespace has exactly one owner across the public registry, the project's
  local profiles and `--local` profiles; a second declaring profile gives `profile.namespace_collision` and neither
  is used (`compose.namespace_collision` stays as a second check).
- New `contracts/resolve.py` with the alias contract: owner, target, versions, rationale and retirement per alias;
  checks for a missing target, cross-owner takeover, ambiguity, cycles and aliases that would need a conversion; an
  in-memory canonical view where old and new keys merge only with equal values and a conflict is rejected with both
  sources (`alias.key_conflict`). No alias is declared yet, so nothing consumes it outside its tests; wiring it into
  the comparison gate's level identification waits for the first declared alias (D03b).
- New rule and obligation registry `contracts/rules/registry.json` (schema `contracts/schemas/rule_registry.json`,
  checker `contracts/rule_registry.py`; v6.3 D12a), run by `tools/run_all_checks.py` as the static check
  `rule_registry`. It registers the existing R4 rules of `contracts/recipe_semantics.py` with `outcome_contract:
  "pending"` (evaluated as unverified), the V01–V71 acceptance cases per slice part (all `not-run`), and an impact map
  from changed paths to test modules or gate parts. A new or changed rule needs reason codes for all five obligation
  states; a V case marked passing or expected-failure must name tests that exist. `impact` returns the full closure for
  a path no group covers, a group marked full, or a check that does not exist yet. No existing verdict or exit code
  changes.
- New `core/evidence/query.py` (v6.3 D02): bounded, pageable rows of a source and claim ledger, one per (claim, cited
  source), each with claim and source IDs, scope, `verification_date`, verification level and strength, location and
  the record position in each file. The ledger is checked with `core/evidence/ledger.py` first and a ledger with
  errors serves no rows (exit 1). Pages hold at most 20 rows and 16 KiB of JSON (product defaults, not measurements),
  report the total match count and an index digest, and give a cursor bound to that digest and the query: a cursor
  used after the ledger changed or with another query is refused (`query.stale_cursor`, `query.cursor_mismatch`,
  exit 2). A row larger than the cap is not cut; the page names the exact command that fetches it. Its CLI runs under
  the protected-mode guard like `ledger.py`. Measurements: `docs/dev/v6.3/m0-budget.md`.
- New optional adapter `adapters/cr-propagation` 0.1.0 (owner hep-computing, required by no skill; adapter status
  `proposed` because GALPROP and USINE are `proposed`). DRAGON2 is `tested-in-declared-environment`: commit cd588707 of
  cosmicrays/DRAGON2-Beta_version built from source on E2 (Homebrew GCC 15.2.0, GSL 2.8, CFITSIO 4.6.4; no system-wide
  installation). `dragon2_run.py` builds a run directory from a JSON run spec (XML, source.param, links to the data
  tables, an optional replacement production-cross-section table), runs DRAGON2 and records a `computational-run`
  (input hashes, program and commit, command, environment manifest, exit status, output hash); exit 3 without the
  binary or data. `dragon2_to_prediction.py` turns one run into one grid-node `prediction` (`representation: "grid"`,
  the node in `parameter_point`, a ratio of summed species averaged uniformly in ln(E/n) over the requested bins, no
  extrapolation) that the comparison gate and `covariance_fit.py` model `tabulated-grid` use unchanged.
- Limit benchmark of DRAGON2 against the 1D thin-disc closed form of `theory:cr-secondary-ratio` (convection,
  reacceleration, energy losses and decay off; the profile's illustrative production cross sections substituted through
  DRAGON2's data table), criteria committed before the comparison: the B/C slope over 100–1000 GeV/n agrees (0.006,
  tolerance 0.05), the absolute B/C agrees within the declared 30% (DRAGON2 9–12% higher, mostly its fixed helium
  target) and a five-node D0 grid of DRAGON2 runs recovers a sixth run's D0 within 2% through `tabulated-grid`; the D0/L
  degeneracy fails at L = 8 kpc (15–18%, tolerance 10%) because of the radial boundary at 20 kpc and the radial gas
  structure. Diagnostic runs with the boundary at 60 kpc and the gas made uniform in R (a local patch of DRAGON2,
  recorded with the runs) reach the closed form: within 2% between L = 2, 4 and 8 kpc and within 5% in absolute B/C
  once DRAGON2's helium production term is divided out. The tests replay fourteen recorded runs offline and assert what
  is established; a live rerun runs with `HEP_DRAGON2_LIVE_TEST=1`. Global propagation fits that run a code stay
  outside v1.
- `dragon2_to_prediction.py` multiplies each DRAGON2 column by its mass number A before forming a ratio: DRAGON2 writes
  its internal density per total kinetic energy (`GetFluxAtSunPosition` computes `weight = A` but does not apply it;
  the spallation source carries A_parent / A_daughter), so a ratio of species with different A was wrong (B/C 12/11
  too high, O/C 12/16 too low). The first version of the limit benchmark reported this as an unexplained 32–34% B/C
  excess (C1 failing); C1 now passes with its declared tolerance (plan amendment of 2026-10-16, a unit correction).
- Fix: `covariance_fit.py` model `tabulated-grid` no longer crashes when the best fit lies inside the first or last
  cell of a grid axis. The Fisher-matrix step was one cell, and where a full cell did not fit on one side it took a
  one-sided second-order difference two cells inward, which could leave the grid (`CovFitError` "outside the grid";
  found by WP13, where a three-node D0 grid of DRAGON2 runs with the truth in the upper cell could not be fitted).
  Steps are now cut at the grid edges: a three-point central difference with unequal steps inside the grid, and on
  an edge a one-sided step no longer than half the room left. Where a full cell fits on both sides the step is as
  before. New test `JacobianStepsStayInsideTheGrid` (four axes with the truth in an edge cell, uniform and
  non-uniform; the error on a parameter the model is linear in matches the 11-node fit within 2%) failed before the
  fix. Rerun of the WP13 three-node grid with the fix: D0 = 3.664e28 for a truth of 3.6e28 (|ln| = 0.018, error
  0.023), the same best fit as the five-node grid.
- New theory profile `theory:heliospheric-modulation` 0.1.0 (WP14): force-field solar modulation by reference to
  `skills/hep-measurement/scripts/solar_modulation_force_field.py`, which the profile runs as a separate process and
  does not reimplement (profiles may import only core and contracts). `scripts/derive.py` checks in SymPy that
  F(T + |Z| phi) solves the zero-streaming equation with a diffusion coefficient proportional to rigidity (the opposite
  sign does not), that T + |Z| phi is constant along the characteristic, the p^2 flux relation, the closed forms of a
  power-law local interstellar spectrum in total kinetic energy, kinetic energy per nucleon and rigidity, and their
  limits (`analytic-derivation`). `scripts/predict.py --benchmark` compares the script with those closed forms on 90
  synthetic points (two species, phi 0 to 1 GV, three energy kinds) to a relative 1e-10 (largest difference 2.4e-15),
  with phi = 0 and a demodulate round trip; `demonstrated-on-synthetic-data`, 25 profile tests. The validity range
  (breakdown below about 300 MeV/n for protons and 250 MeV/n for alpha particles) and the known limits (no rigidity-,
  time- or charge-sign-dependent effects; phi degenerate with the spectrum) cite Gleeson and Axford 1968, Ghelfi et al.
  2016 and Cholis et al. as read on 2026-10-13 for the hep-theory cosmic-ray reference. Convection-diffusion, drift and
  1D-3D numerical models and the neutron-monitor link are documented only, as unverified context; multi-period fits of
  phi point to `skills/hep-statistics/references/time-series-inference.md`. No source-term profiles (dark matter,
  pulsars). Registry: 2,264 of 3,072 bytes.
- `skills/hep-theory/references/cosmic-ray-propagation.md` no longer says the force-field script's rigidity and
  tabulated-spectrum inputs are planned (they shipped earlier), and names the new profile's role without its ID.
- `contracts/registry.py` rejects an unknown flag or a stray argument with exit 2 and a JSON error naming it
  (`{"ok": false, "error": "unknown option '--bogus' ..."}`). Before, an unknown flag such as validate.py's
  `--profiles-from` was ignored and the run reported `ok`, so a companion check with the wrong flag looked clean.
  `--registry`, `--local` (repeatable) and `--strict-versions` work as before; `--help` prints the usage.
- Test robustness: `test_tikz_error_is_a_source_error` (hep-communication diagram check) skips with the preflight's
  reason when a TeX engine is on PATH but the install fails the renderer preflight (for example a missing
  `luatex85.sty`, exit 3), as its no-TeX neighbour does; with a complete install it still asserts exit 1 and one
  source error. A stand-in engine covers the skip. No plugin code changed.
- `contracts/lineage.py decision` now compares each `artifacts[].sha256` with the file it names: relative refs resolve
  against the decision record's folder (or `--artifacts-root DIR`), absolute refs are used as they are. A different
  hash is `lineage.artifact_mismatch`, a missing file `lineage.artifact_missing`, an unreadable one
  `lineage.artifact_unreadable`, all errors (exit 1), as a missing exposure record is. `check_decision()` gains an
  optional `base_dir`; without it the library check is unchanged. No schema change. The hep-ml pre-training freeze
  example passes as shipped; a changed split manifest now fails `lineage.py` itself, and only the hash written in the
  `decision` text is still compared by hand (`ml-analysis.md`, capability matrix updated).
- Registry budget raised from 2,048 to 3,072 bytes (`REGISTRY_BUDGET` in `contracts/registry.py` and
  `registry_bytes` in `tools/measure_entrypoints.py`; decision D3 of the WP13–WP16 order). The registry was at 2,001
  bytes with 8 entries, and one more theory profile costs about 163 bytes plus its scope, so no further profile fit.
  The registry is read only when a profile is needed, so this does not change the always-on description cost. The
  tests now take the budget from `contracts/registry.py`, and a new test checks that the two constants agree.
- Routing: hep-computing's description says to load it first even for a quick build or code fix (`co-companion-ws-1`,
  a CMake fix in a project that binds a companion profile, now loads hep-computing in 3/3 live runs, was 1/3), and
  hep-communication's description says to ask first when a comparison names no observable or experiments (it was
  shortened to stay under 1024 characters; every trigger phrase the routing cases rely on is kept). The routing case
  `rc-t3-neg` ("is this Feynman diagram allowed at tree level?") now has a synthetic `diagram.tex` (a three-photon
  vertex) as its input: without it the model rightly asked for the diagram; with it hep-theory loads in 3/3 runs.
  `wp11-xexp-3` (an underspecified flux comparison) still loads hep-communication before asking, so the harness still
  counts it as a miss, but the model now asks for the observable and experiments straight away in 3/3 runs instead of
  exploring the tree until it ran out of turns (2/3 before). Live check on the 72 cases that involve either skill or
  ask for a question: 69/72, with the other two misses (`eic-underspec-1`, `t19-turns-3`) the same as in the
  2026-10-08 baseline.
- Test robustness: `test_scaling_check_rejects_a_quadratic_scan` (hep-communication manuscript scan) models the
  quadratic rescan as a Python loop over the earlier lines instead of `str.count` over the earlier text. On a CI runner
  the `str.count` byte rate grew with the text, giving a ratio of 7.4 instead of about 16 and a spurious failure (PR
  #108, job `optional (root-uproot)`; passed on rerun); the loop's cost per step is interpreter work, so the ratio
  stays near 16 (14.5–16.6 in five repeats each on an idle and on a loaded laptop). No plugin code changed.

## 0.11.0 (2026-10-15)

AMS-02 skill upgrade (work order WP1–WP12, WP15), four skills renamed, Python 3.13 as the minimum, and CI
improvements. **Contracts 2.9.0** (skill-name aliases). **Breaking for users:** the skills `hep-analysis`,
`detector-response`, `research-communication` and `physics-ml` are now `hep-measurement`, `hep-detector`,
`hep-communication` and `hep-ml` (old names in artifacts and profiles are accepted with a deprecation warning, an error
under `--strict-versions`; `contracts/migrate_skill_names.py` rewrites them), and Python 3.11 and 3.12 are no longer
supported. The companion ams02-research 1.5.0 follows the rename (it requires hep-research >=0.11.0).

- Skill READMEs brought up to date with the tree (no SKILL.md or capability change): hep-computing counts 32
  references and 13 test modules (PyROOT floor test), and `find_python.py` is described with its Python 3.13 floor;
  hep-statistics counts 20 test modules and names the `tabulated-grid` status (demonstrated on synthetic data), its
  exit 3 for a missing covariance or correlation, and `examples/bc-propagation-fit`; hep-theory lists the
  `bc-propagation-fit` example, the 3.13 interpreter floor and its out-of-v1 domains; hep-measurement counts its 12
  references and 21 test modules, lists all its assets and the link to the hep-statistics time-series reference;
  hep-detector states the charge-confusion note's `documented` status; hep-communication points at the behavioral
  evaluation's real folder (`evals/research_communication/`) and its two recorded live runs. The four renamed skills'
  READMEs say in one line which old name is a deprecated alias (contracts 2.9.0).
- `docs/reference-inventory.{json,md}` regenerated (the hep-measurement README now cites `time-series-inference.md`).

- `theory:cr-secondary-antiprotons`: external benchmark for open question B2. `scripts/published_benchmark.py`
  recomputes the pp-induced source term of di Mauro, Donato, Goudelis and Serpico, PRD 90 (2014) 085017
  (arXiv:1408.0288v3), Table VI, from the same paper's closed-form parametrizations (Eqs. (11)-(13), (B1)-(B2);
  Tables III-V, VII; `models/xs-dimauro2014-pp.json`, benchmark use only) and the proton flux of arXiv:1402.0321v2
  Sec. 2.3. Tolerance per entry is the paper's own Table VI error: 12 of 15 entries reproduced (within 2.5% at 5 and
  10 GeV); Eq. (11) at 1000 GeV and Eq. (13) at 500 and 1000 GeV (unstated projectile-energy upper limit), plus the
  spline, Tan & Ng and Duperray et al. columns, documented as not reproduced
  (`benchmarks/published-source-term-dimauro2014.json`). New capability `source-term-external-benchmark`
  (tested-in-declared-environment, E2); 12 new tests (48 in the profile).
- `theory:cr-secondary-antiprotons` evidence: di Mauro et al. 2014 read in full (title corrected), Korsmeier et al.
  2018 and Winkler 2017 opened for tables and ancillary files (no tabulated source term), new source `crpb:S05`
  (arXiv:1402.0321v2) and claims `crpb:C07`-`C11`.
- `theory:cr-secondary-ratio`: open question B1 stays open. Five papers examined on 2026-10-15 tabulate fit
  parameters or cross sections and show B/C in figures only; search record
  `benchmarks/external-benchmark-search.json`, absence claim `crsr:C06`, read levels updated, 4 new tests.
- `docs/capability-matrix.md` Profiles rows and `VALIDATION.md` (CR-BENCHMARKS-B1-B2) updated.

- `find_python.py`: `--min-python` bad usage is decided in `main()` before `find()` runs, so only the format and floor checks exit 2 and any other `ValueError` from `find()` propagates; the CLI error names `--min-python` (not `min_python`); `--min-python` must be dotted non-negative integers (`^[0-9]+(\.[0-9]+)*$`), so `3.13.-5`, `3_14`, `+3.14` and padded values are refused.
- `tools/run_all_checks.py` and `tools/check_ams_optional.py` stop at once with exit 2 and "Python 3.13 or newer is required (running X.Y)" on an older interpreter, instead of running into version-dependent test failures.
- CI: the weekly `latest` job (slow tier) sets `HEP_MODULE_TIMEOUT=1800`: `tests.examples.test_stats_benchmarks` takes about 525-545 s alone there, near the default 600 s limit (toys, seeds and tolerances unchanged); documented in `docs/maintenance.md`.

- `test_scan_time_is_linear_in_lines` measures CPU time (minimum of three, garbage collector off) and bounds the 10k -> 40k line scaling ratio (limit 10; linear about 4, quadratic about 16) with a generous absolute ceiling; it no longer fails on a loaded machine, and a synthetic quadratic scan is shown to fail the same check.
- New `tests/tools/test_python_compat.py`: `core/partition/runner.py`, `find_python.py` and the two suite runners parse as Python 3.9, the `PROBE` string as 3.7 (`ast.parse` feature_version plus PEP 701 f-string, starred-subscript and `datetime.UTC` checks); a real old interpreter compiles them when present.
- The old-floor check now covers `docs/deployment-model.md` and the current statements of `docs/capability-matrix.md`; the matrix's dated E1/E3 environment lines, floor note and E3 ROOT row are excluded by name and must still exist.
- `test_stricter_minimum_is_kept` checks the rejection reason with a fake 3.13 interpreter on any runner (it asserted nothing on 3.14+).
- Long lines wrapped in `find_python.py` and the floor tests; the `test_broken_power_law` tolerance comment describes 3.11 as history.

- Routing: hep-communication's "Not for" clause says "even with published data" and names CRDB queries (hep-theory) and compatibility results (hep-statistics), so requests that name experiments but ask for a result go to the owner; live (2026-10-15): `wp11-crdb-1` 3/3, `wp11-xexp-2` 2/3 (both 0/1 before), all 25 hep-communication cases still pass; `wp11-bound-dm-1` (dark-matter interpretation) also accepts hep-communication. Known misses: `wp11-xexp-3` (underspecified comparison loads hep-communication instead of asking), `rc-t3-neg`, `co-companion-ws-1` (no skill).

- **Four skills renamed** (rename release 0.11.0; contracts 2.9.0). Skill folders, `SKILL.md` `name` fields, test
  folders (`tests/skills/<underscored>`), descriptions' "Not for" lists, handoff tables, READMEs, profiles'
  `related_skills`, the capability matrix, routing cases and docs use the new names:

  | Old name | New name | Test folder |
  | --- | --- | --- |
  | `hep-analysis` | `hep-measurement` | `tests/skills/hep_measurement` |
  | `detector-response` | `hep-detector` | `tests/skills/hep_detector` |
  | `research-communication` | `hep-communication` | `tests/skills/hep_communication` |
  | `physics-ml` | `hep-ml` | `tests/skills/hep_ml` |

  `hep-statistics`, `hep-theory` and `hep-computing` are unchanged. Files named after a skill follow the same rule:
  `references/hep-measurement-guide.md` (was `hep-analysis-guide.md`), `assets/diagrams/hep-measurement-pipeline.md`,
  `tests/skills/hep_detector/test_hep_detector_audit.py`, `tests/skills/hep_ml/test_hep_ml_skill.py`. Release
  manifests, past CHANGELOG entries, dated VALIDATION.md sections and past eval results keep the old names.
- **Contracts 2.9.0: deprecated skill-name aliases.** `contracts/schemas/skill_names.json` (referenced by
  `envelope.json` `provenance.producer_skill` and `profile.json` `related_skills`) and `contracts/skill_names.py`
  accept the seven names plus the four old names as deprecated aliases. An old name in `provenance.producer_skill`,
  `handoff.to_skill` or an extension `handoff` is the warning `skill.deprecated_name`; in a profile's
  `related_skills`, `profile.deprecated_skill_name`. Under the version and name policy (`--strict-versions` of
  `contracts/validate.py`, `contracts/dependencies.py` and, new, `contracts/registry.py`; and protected use) each is
  an error. A 2.8 reader rejects a new name (schema enum) instead of misreading it; no capability is added. The
  aliases are removed one or two releases later.
- **`contracts/migrate_skill_names.py OLD.json [--out NEW.json]`** rewrites `provenance.producer_skill` and
  `handoff.to_skill` to the new names and nothing else (not `contract_version`, not the extension); remaining
  findings are reported, never repaired. Exit 0 migrated or unchanged, 2 unreadable or not an object. Fixture
  `contracts/fixtures/skill_aliases/response_old_skill_names.json`; tests
  `tests/contracts/test_skill_name_aliases.py` (old name warns, fails under `--strict-versions`, validates cleanly
  after migration; registry warning and strict error for `related_skills`).
- Contract fixtures, example outputs (contracts version and producer names) and the gate-verdict snapshot
  regenerated; `docs/maintenance.md` documents the name policy. ams02-research 1.5.0 requires `hep-research
  >=0.11.0` and names the new skills in its profile.

- **Python 3.13 is the minimum** (validation-first migration; Gate 1 evidence in VALIDATION PY313-FLOOR): `requires-python = ">=3.13"`, Ruff `py313`, mypy `3.13`; `skills/hep-computing/scripts/find_python.py` selects only Python 3.13 or newer (default and lowest allowed `--min-python` 3.13: a lower value is bad usage, exit 2; `find()` raises `ValueError`), with 3.11/3.12 rejection, fallback and all-old tests. CI's checks matrix runs on Python 3.13 only (4 jobs instead of 12; the backend jobs already ran on 3.13 and are unchanged), and `checks-complete` reconciles 3.13 only. **Migration:** Python 3.11 and 3.12 are no longer supported or tested; create the environment with Python 3.13 (`python3.13 -m venv ...`, then `pip install -r requirements-core.txt`) and point `HEP_RESEARCH_PYTHON` at it. Scripts run directly are not stopped by `requires-python`; the skills choose the interpreter with `find_python.py`. Python 3.14 is installable but not tested. Dependency pins are unchanged (the 3.11-era upper bounds in `requirements-ci-constraints.txt` stay until a separate dependency change).
- Capability statements for cosmic-ray propagation rewritten to the achieved status (WP10): guidance, the two narrow theory-domain profiles, the `tabulated-grid` fit and `examples/bc-propagation-fit` are demonstrated on synthetic data; only global fits that run a propagation code stay outside v1 (capability matrix, `cosmic-ray-propagation.md`, hep-theory README). The hep-statistics description's out-of-v1 example is now "global propagation fits" (1,016 characters) and the shared context-resolution stanza says "global cosmic-ray propagation fits" in all seven SKILL.md files; the four WP11 propagation-fit routing cases are direct cases now (static routing passes).

- Profile `theory:cr-secondary-antiprotons` 0.1.0: the secondary antiproton source term q(T_pbar) for the channels
  pp, pHe, Hep and HeHe with the antineutron and hyperon factor (2 + Delta_IS + 2 Delta_Lambda), following the
  hep-theory cosmic-ray reference conventions. TOY x-scaling cross sections with ILLUSTRATIVE values (no published
  parametrization reproduced); the closed-form source integral (incomplete beta functions, checked in SymPy) is the
  internal benchmark of the numerical quadrature (agreement 3e-15, criterion 1e-8). `model.family` is
  `cosmic-ray-secondary-source-term`, so `theory.degeneracy_missing` does not apply. 36 profile tests, capabilities at
  `demonstrated-on-synthetic-data`. Published source-term values as a benchmark remain open (B2). Registry 2,001 bytes.
- Example `examples/bc-propagation-fit/`: a 21 x 21 log-spaced (D0, L) grid of `theory:cr-secondary-ratio`
  predictions (882 gated artifacts, two illustrative cross-section sets), SYNTHETIC B/C points with a full covariance,
  and `covariance_fit.py` `tabulated-grid`: D0/L recovered (Asimov within 0.25 sigma, pseudo-data pull -0.41, 100 toys
  with pull mean 0.02 and width 0.95), D0 and L unconstrained, one degenerate direction along (1, 1) matched to the
  theory spec's `D0/L`, cross sections as a model set; ungated, rigidity-binned, unfolded-level and
  unknown-correlation inputs refused. Test `tests/examples/test_bc_propagation_fit.py`.

- `adapters/crdb` 0.1.0 (owner hep-theory, optional, `tested-in-declared-environment` on E2 with CRDB V4.2): one query of the CRDB (LPSC) REST interface, promoted from the ams-02 profile's `scripts/crdb_query.py`. No default experiment filter (`url`/`fetch` without `--exp-dates` or `--all-experiments` exit 2); every summarized row and sub-experiment group carries `secondary: true`; the `.meta.json` sidecar holds the request (parameters, URL, User-Agent), UTC retrieval time, CRDB version, export date and the SHA-256 of the saved file. HEPData or the paper's tables are primary; a CRDB value is a cross-check or a fallback labelled secondary. Offline tests replay four CRDB exports recorded live on 2026-10-15 (`tests/adapters/test_crdb_query.py`, VALIDATION CRDB-ADAPTER).

- ams-02 profile: `scripts/crdb_query.py` and `tests/test_crdb_query.py` removed; the profile lists `adapter:crdb` as optional and its cross-check step passes `--exp-dates AMS` explicitly; capability `papers-manifest-and-crdb-query` renamed `papers-manifest`. `cosmic-ray-databases.md` records that `exp_dates=AMS` also returned an AMS01 row (2026-10-15). Rules and claims C125-C129 unchanged.

# WP3 changelog bullets (for "Unreleased")

- Profile `theory:cr-secondary-ratio` 0.1.0, the first narrow cosmic-ray propagation domain: B/C (from C and O) in a
  weighted-slab (leaky-box) model and a 1D thin-disc diffusion model without convection. SymPy checks of the closed
  forms, of their equivalence through lambda_esc = n_H m_H h v L / D and of the resulting D0/L invariance
  (`scripts/derive.py`); a benchmark of the closed forms against the profile's own numerical solutions (slab ODEs
  averaged over the path-length distribution, a finite-thickness disc solved exactly and by finite volumes, and its
  thin-disc limit; `scripts/predict.py --benchmark`); a theory-spec artifact with `model.family`
  `cosmic-ray-propagation` and `degenerate_directions: ["D0/L"]`; a bin-averaged prediction artifact with a
  cross-section model alternative; and a prediction callable at any parameter point and on (D0, L) grids
  (`predict.evaluate`, `predict.grid`, `predict.bin_averaged`, CLI `--set` / `--grid`) for the grid fit of WP1/WP8.
  Cross sections and transport values are ILLUSTRATIVE; references are cited but were not opened (no network).
  Status `demonstrated-on-synthetic-data`, 37 profile tests, including one showing that a theory-spec without
  `degenerate_directions` fails `contracts/validate.py` with `theory.degeneracy_missing`.
- Capability matrix: a "Profiles" row for `theory:cr-secondary-ratio`.

- `examples/eic-profile-routing/output/` regenerated: the run lists every registered `profile.json` it opens, which now
  includes the new profile.

- CI: a new commit on a pull request cancels that PR's superseded `tests` run (pushes to main, the weekly and manual runs are never cancelled); pip downloads are cached by `setup-python`, keyed on `requirements-ci.lock` (installs and tests still run in full every time). Batch 2 (low-risk part) of the CI improvement proposal.

- hep-statistics: `covariance_fit.py fit` model `tabulated-grid`: fits grid parameters (for example D0 and L) to a
  `dataset-record` from one `prediction` artifact per grid node (`representation: "grid"`, node in `parameter_point`;
  no schema change). Every prediction passes `contracts/comparison/gate.py` first (ungated or not comparable: exit 1);
  multilinear interpolation in the fit coordinates (`scale: "log"` or `"linear"`), no extrapolation (a start outside
  the grid or a minimum beyond its edge is refused); cross-section uncertainty as a rank-one normalization nuisance
  (`multiplicative`, mode `nuisance`) and/or alternative sets through `model_set()` and `envelope()`, the mode recorded
  in `cross_section_uncertainty.mode`; degenerate directions from the Fisher matrix reported with eigenvector and
  condition number and compared with the theory spec's `degenerate_directions` (mismatch: warning); `combinations`
  such as `D0/L` reported with `sigma_ln`. Tests: `tests/skills/hep_statistics/test_grid_fit.py` (synthetic only).
  Status: demonstrated on synthetic data (E2, 2026-10-15).
- `covariance_fit.py`: exit code 3 (`"status": "incomplete"`, `missing`) when a data covariance or an uncertainty
  correlation is missing; a diagonal matrix is never assumed.

- `covariance_fit.py`: a field of the wrong JSON type now gives exit 2 with a JSON error instead of a traceback.

- CI (batch 1 of the CI improvement proposal, test obligations unchanged): `tools/run_all_checks.py` records seconds for every check, prints failed test ids with their traceback tails (profile suites and `check_ams_optional` included) and writes a Markdown job summary with `--summary FILE`; `--part static` and `--part ams-optional` split `--part checks` so the AMS-optionality check (about 75 % of the old "static and profiles" job) runs as its own CI job. Each units run records its plan (full module list with SHA-256, the shard's modules, the timings digest).
- CI: new `tools/reconcile_check_runs.py` and required-in-practice `checks-complete` job: every expected checks run (Python 3.11-3.13 × units 1/2, 2/2, static, ams-optional) present once, of the tested commit, passing, with only the host CLI checks skipped, every planned check reported, and the shards partitioning this tree's module list (planned from the same timings); runs after failures (`always()`), and a missing record fails it. Fault-injection tests in `tests/tools/test_reconcile_check_runs.py`. Its first local run caught shards planned from two different timing files (a module in two shards, others in none) at equal test counts.
- `tools/module_timings.json` refreshed from GitHub Actions run 38680162693 (median of the 6 units-shard samples per module; 53 modules had no record, `test_stats_statistical_toys` was recorded at 70 s and now takes 177 s): the planned 2-shard split of the measured time goes from 1028 s / 845 s to 937 s / 937 s.

- `adapters/literature-lookup` 0.1.0 (optional, owned by hep-communication, standard library only): `literature_lookup.py` looks up an arXiv id (with or without version), DOI, INSPIRE record id or ADS bibcode in INSPIRE-HEP, arXiv and ADS and prints one record per source with source URL, UTC retrieval time, read level and an arXiv version check; HTTP 429 reported as `rate-limited` and never retried; ADS token from `ADS_API_TOKEN`/`ADS_TOKEN`, never printed or recorded, `not-verified` without it; `--replay`/`--record` for recorded responses. Exit 0 found, 1 not found, 2 bad input, 3 incomplete. Status `demonstrated-on-synthetic-data` (INSPIRE-HEP and arXiv `tested-in-declared-environment`, ADS on a constructed response only).
- `tests/adapters/test_literature_lookup.py` with fixtures recorded from INSPIRE-HEP and arXiv on 2026-10-15 (found, not found, HTTP 404, a real arXiv HTTP 429, version mismatch) and constructed INSPIRE 429 and ADS responses; offline (urlopen patched to fail); live smoke only with `HEP_LIVE_LOOKUP_TEST=1`.

- Capability matrix: "Literature and citation verification online" raised from `unverified` to `tested-in-declared-environment` for INSPIRE-HEP and arXiv (E2, live 2026-10-15), ADS `demonstrated-on-synthetic-data`; new Adapters row. VALIDATION LITERATURE-LOOKUP.
- `literature-lookup-recipes.md`: optional lookup-client section; arXiv answered HTTP 429 to a nonexistent id (observed 2026-10-15). hep-communication README and `docs/adapter-authoring.md` (network declaration) updated.

- Routing: 27 new cases (set `WP11`, 13 en / 14 zh-Hant) in `tests/routing/make_cases.py` for cosmic-ray interpretation, propagation fits (hep-statistics, limited support until WP10), time-series inference, cross-experiment comparison, CRDB queries, a custom e/p classifier in a measurement (hep-ml, handoff to hep-measurement), and the dark-matter-interpretation (hep-theory, limited support) and latest-B/C-paper (hep-communication) boundaries; `cases.json` regenerated (241 cases). The live harness in `evals/routing/` reads the same `cases.json`, so it picks them up unchanged.

- `skills/hep-statistics/references/time-series-inference.md` (documented): inference on **binned** time series:
  time-bin covariance as statistical + fully correlated time-independent + time-dependent blocks (valid exponential or
  epoch correlations, positive-definiteness, correlation-time limits, no averaging down, cancellation in ratios,
  rigidity x time Kronecker structure, Peelle); periodicity against an AR(1) red-noise null fitted with the measurement
  covariance and why Rayleigh/Z_m^2 (event-level, white noise) do not apply; trials across periods and energy bins by
  toys of the complete procedure (pattern of `look_elsewhere.py` and `global_significance.py`, which are not periodogram
  tools; the shipped Gross-Vitells bound is one degree of freedom); joint multi-period fits with one modulation
  parameter per period, shared parameters and nuisances for time-independent sources via `covariance_fit.py` plug-in.
  Linked from `SKILL.md` Resources, the core-stats-guide reference index and `astroparticle-statistics.md`.
- `tests/skills/hep_statistics/test_time_series_covariance.py`: the covariance recipe on a synthetic series
  (demonstrated-on-synthetic-data); a nearest-neighbour correlation of 0.7 is refused by `validate_covariance.py` as
  not PSD.

- hep-measurement: `references/cosmic-ray-measurements.md`, an index of cosmic-ray measurement types (absolute flux, flux ratios, isotope ratios, time-dependent flux, rare-event searches) that links existing sections in hep-measurement, hep-detector, hep-statistics and hep-communication, plus new anisotropy measurement design: estimand (first harmonic, equatorial dipole projection, 3D dipole), directional exposure and its non-uniformity (simulated vs data-driven, east-west method), harmonic and full-sky dipole estimators, partial-sky multipole coupling, amplitude bias, solar/sidereal/anti-sidereal checks, and upper limits on the amplitude with the limit construction handed to hep-statistics (Linsley 1975, Sommers 2001, Billoir & Deligny 2008, Ahlers & Mertsch 2017, Compton & Getting 1935, Farley & Storey 1954, Alexandreas et al. 1993, Bonino et al. 2011). Linked from `SKILL.md` Resources and the analysis guide's routing table; capability matrix row `documented`.

- hep-detector: `references/charge-confusion.md`, a synthesis note on charge-sign confusion: the mechanisms (finite curvature resolution toward the maximum detectable rigidity, non-Gaussian scattering and interactions, wrong hit association; alignment weak modes making the two signs' rates differ), how hep-detector measures the rate (simulation validated on data, templates in a confusion-sensitive variable, known-sign control samples) and the handoff to hep-measurement, which subtracts it as a background; linked from the principles-summary reference index and task-routing table and from the tracking reference. Capability-matrix row at `documented` (WP15).

- hep-ml: pre-training freeze procedure in `references/ml-analysis.md` ("Training on data and blinding"): before training, a `decision_record` (category `other`) states labels, features, training domain and the split manifest's file SHA-256, lists the manifest in `artifacts`, and binds `seen` to the analysis's exposure record; checked with `contracts/lineage.py decision`, plus a manual file-hash comparison since `lineage.py` does not open artifacts (WP7).
- hep-ml: synthetic example `assets/pretraining-decision.example.json` with `pretraining-exposure.example.json` and `pretraining-split.example.json`; `tests/skills/hep_ml/test_pretraining_freeze.py` checks it (lineage exit 0, exposure at decision `unexposed`) and shows that an edited exposure history, an understated `seen`, a decision dated before what it counts, a changed split manifest and a hash that disagrees between `artifacts` and the text fail (WP7).

- WP6: hep-communication quick-question routing re-measured live on 0.10.1 (routing 29/31, hep-communication 20/20; communication eval 5 of 11 cases still answered without a skill, a description-level decision); `SKILL.md` unchanged; recorded in VALIDATION (WP6-QUICK-ROUTING) and capability matrix.

## 0.10.1 (2026-10-15)

Follow-ups to the 0.10.0 check (PR #84) and the `run_all_checks.py` timeout fix (PR #83). ams02-research needs no
change (it requires hep-research >=0.4.0 and contracts >=2.0). Contracts stay 2.8.0.

- `tools/run_all_checks.py`: a check script that does not finish within the timeout (`--module-timeout`, default 600 s,
  now applied to the check scripts as well as the test modules) is a failure with the reason "timed out after N s";
  the remaining checks still run. Before, the uncaught timeout aborted the whole run with a traceback (seen in the
  0.10.0 release gate when two runs shared the CPU and `ams_optional` passed 600 s).

Follow-ups to the check of the three audit orders on 0.10.0 (every rerun item verified, no regressions; the open
items below were fixed, sources opened 2026-10-15).

- detector-response: tool contract for `frontend_response.py` (`contracts/tool_contracts/frontend_response.json`, ten
  operations checked against each subcommand's `--help`; exits 1 and 2 print JSON); its top-level usage is one line so
  the checker sees every subcommand. Tests: `FrontendResponseContractTests`.
- detector-response references, from PDG RPP 2025 reviews 34-36, NIST PSTAR, the Geant4 manuals and the arXiv papers
  named in the text: noble-liquid W values and pulse shapes; Gluckstern validity (N >= 10) and the `beta` power of the
  scattering term (PDG eq. 35.70, unchanged); silicon response; Lindhard quenching; transition radiation; stopping-power
  corrections; Polya gain; resistive induction; SiPM and APD noise; LGAD timing (15-20 ps); compensation and
  containment; Geant4 production cuts; prescale handling; luminosity uncertainty; tracker weak modes; Hillas
  parameters; CTAO LST status; neutrino telescopes; new notes on muon detectors, radio detection and wide-field
  gamma-ray arrays (HAWC, LHAASO-KM2A); a `Check:` line per section in the triggers, physics-objects and
  event-reconstruction references. Rows still without an openable source stay deferred in VALIDATION.
- hep-analysis `geomagnetic_cutoff.py`: the default dipole moment 8.05e25 G cm^3 is stated once as the IGRF-14 1955
  dipole (C = 59.6 GV); the 2025 dipole is 7.69e25 G cm^3 (cutoffs about 4.5% lower). Default and outputs unchanged.
  Test: `GeomagneticDipoleDefaultTests`.
- Contracts: committed fixtures for the 2.8.0 ml-artifact rules (53 files, `ml_v28_*`, `statres_v28_*`) and a test
  that every 2.8.0 ML code has one; `gate_verdicts.json` gains rows, no verdict changed. No contract version change.
- physics-ml: regression tests for `anomaly_validation`, `reweighting_validation` and the temperature-at-bound warning.
- research-communication: the Springer Nature AI-use row states what the public policy page says (an "AI Declaration"
  in the manuscript, disclosure in captions for AI visuals; AI not an author); the ADS `citations()`/`references()`
  operators are stated from the ADS help source instead of marked unverified.
- VALIDATION: detector-response deferred list updated (and the work order's "FWHM" 6271594.24 is the falling
  half-maximum depth; FWHM is 2358463.01); physics-ml references size 179,135 B.

## 0.10.0 (2026-10-14)

The detector-response, physics-ml and research-communication audits (PR #81). ams02-research needs no change
(it requires hep-research >=0.4.0 and contracts >=2.0).

Contracts 2.8.0 (minor: new rule families refuse false or incomplete declarations; new fields optional; no new
capability; artifacts before 2.8.0 keep their default outcome and get the new rules under `--strict` and at the gate).
Research-communication adds one value to 2.8.0: `reporting_context.result_type` accepts `flux-measurement`
(`ext_communication_traceability.json`; add-only, RC-C3).

### research-communication (RC-AUDIT-2)

- **A displayed number that disagrees with its passage fails (RC-A2, sci-fix).** `check_communication` and
  `audit_claims` compared a declared display value with its passage as a substring warning, so `1.0` passed inside
  `1.02` and a record of 1.09 against a manuscript of 1.02 exited 0. One number tokenizer
  (`communication_lib/numbers.py`: sign, exponent, grouping, `\pm`/`±`, LaTeX and Unicode forms, CJK adjacency)
  now compares numbers as `Decimal`; absence is the error `occurrence.value_not_in_passage`.
- **Adaptation drafts read numbers at a sentence end and next to Chinese text (RC-A3, sci-fix).** A 9.99 draft
  against a 1.02 record passed `check_adaptation` in English (full stop) and Traditional Chinese.
- **Every display is checked against its source (RC-A5, RC-A15, sci-fix).** Without a rounding rule a display that
  is no rounding of the source is `occurrence.value_mismatch` (it was a warning); a malformed rule, NaN or infinity
  is a record finding (exit 1), not an input error.
- **Rounding rules round half up (RC-A6, sci-fix).** `decimals:2` turns 1.025 into 1.03; `:half-even` keeps the old
  mode. Skill library only; no contracts change. The worked example's audit report shows policy version 1.1.0.
- **`check_manuscript.py` reads LaTeX and BibTeX as TeX does (RC-A1, A4, A7, A9, A18).** Brace-less `\input name`
  is followed; `\Citet`/`\Cite`, multicite groups, nested optional arguments, `%` inside `\url`, entries inside
  `.bib` fields or `@comment`, `\iffalse`, the comment environment, `\verb` and crossref parents are handled; a
  `--bbl` outside the project root is an input error; scans are linear (20,000 lines: 10 s to under 0.2 s);
  `--strict` unused entries are unresolved while coverage is incomplete.
- **Locators and normalisation (RC-A8).** Section titles with nested braces, `\pm`/`±`/math shifts/ties on both
  sides, no headings inside fenced code.
- **Traditional Chinese parity (RC-A10, A13, A17).** Status-promotion, discovery, scope, negation and attribution
  scans, symbol and abbreviation definitions work in Traditional Chinese; status labels match as words; a
  disallowed term inside a declared term is not flagged; an abbreviation used before its definition on the same
  line is.
- **`check_diagram_sources.py` compiles TikZ (RC-A11).** LuaLaTeX (else pdfLaTeX), standalone harness with
  tikz-feynman and the file's setup fences, `--no-tikz`, a skip directive for fragments; a named file without a
  block exits 2. The bundle test compiles TikZ only under `HEP_SLOW_TESTS=1`.
- **Smaller checker fixes (RC-A12, A14, A16, A19).** Revision impact flags empty records and unmapped added claims;
  `--today notadate` and an output aliasing the input are refused; the README says which tool prints what.
- **Text facts (RC-B1-B13).** SKILL.md quotes the read-level vocabulary and names `user-supplied`; one rule for
  values read off plots; deduplication on DOI, arXiv id, INSPIRE record id; correction labels follow the venue;
  PRL Comment length from the APS page; dated AMS-02 specifics removed from references (one sourced absence claim,
  `ams02:C185`, added to the public profile ledger instead); diagram logic (result from the fit, vertex checks,
  pileup stage); compile records and the LuaTeX warning; smaller wording fixes.
- **Usability (RC-D1-D7).** A quick-questions block in SKILL.md and a trigger-first description (978 characters): the
  quick literature questions and citations come first, with the instruction to load the skill even for a quick
  question; every trigger phrase the routing cases use is kept (SKILL.md 8126 B). One home per rule (significance and limit wording, venue facts, posters and talks, captions,
  colour and raster); the papers guide cut to routing, rules and pointers; executable checks instead of
  "mentally desaturate"; a "Done when" line in every reference; reference link test.
- **New content (RC-C1-C11).** `physics-plots.md` (status labels on figures, ratio panels, `pdf.fonttype = 42`,
  colour and raster, cosmic-ray flux and neutrino figures), examples `hep/09`-`hep/11`, limit and null wording,
  the `flux-measurement` reporting policy, `collaboration-results-lifecycle.md`, AI-use disclosure raised
  unprompted with a dated venue table, HEPData records, `literature-lookup-recipes.md` (INSPIRE, ADS, arXiv),
  NSTC/ERC/JSPS and bilingual proposal rules, retraction and SCOAP3 licence checks, combination papers, poster and
  talk formats.
- **Records (RC-E1, E3).** The capability matrix records the live run of 2026-10-13 and where the evaluation files
  live; reference counts updated.

### physics-ml audit (ML-…)

Scientific corrections first (`sci-fix` commits; each with a regression test that failed on 84202aa).

- **Split tools check what they claim (ML-C02, C03, C04, C05, C14, C16, C28).** `check_split_integrity.py` refuses
  (exit 2) a timestamp that is not a finite number or an ISO-8601 date (NaN, `2024-1-10`), a `temporal_order` naming a
  split the file does not have or fewer than two, booleans, lists or objects as keys, and a misspelled reserved key;
  an empty split is `incomplete` under `--strict`; `timestamps_checked` is true only when the comparison ran. One key
  function for both split tools: 1, 1.0, "1" are one group. `make_grouped_splits.py --mode temporal` no longer sorts
  dates as text; `--label-column` reports class counts and refuses a split without a class. `train_classifier.py`
  matches case-folded manifests and reports a split without a class as exit 2.
- **A calibration evaluated on its fit sample never validates (ML-C01, K03, C13).** `calibration.py` records both
  sha256 values inside the calibration block and needs `--id-col` (or `--no-id-check`, recorded); from 2.8.0
  `disjoint: false`, equal hashes or names equal after normalization are `ml.calibration_on_fit_sample`.
- **Domain-shift outcome (ML-K05).** `domain_shift.outcome` (no-shift, corrected, bounded-by-nuisance, uncorrected) and
  `nuisance`; a missing status or outcome, an uncorrected shift without a nuisance and a control sample equal to the
  training sample are unresolved. J9 carries its measured pt_miss scale as the fit nuisance `theta_pt_miss_scale`:
  mu 1.30738 +0.280857/-0.260727 -> 1.33104 +0.293293/-0.277051, toy coverage 0.693 -> 0.660 (criterion 0.635-0.73).
- **One training-domain method (ML-C08, C09, C19, C18).** `check_surrogate_domain.py`'s method is the importable
  `DomainModel` (grouped held-out calibration, categorical features, Clopper-Pearson interval on the false-positive
  rate); `train_classifier.py` stores it fitted on train only and `inference.py` applies it (a broken linear
  constraint is flagged, the per-feature range is a diagnostic, non-finite rows get no score, `--calibration`).
- **Negative weights are never dropped; the metric layer flags or refuses (ML-R06, C11, C12, C15, C20, C21, C22).**
  `--negative-weights {signed, abs, resample}` (cell resampling, Andersen & Maier, arXiv:2109.07851, eq. 2.2);
  signed-weight values outside [0, 1] are flagged, fractional labels refused, `asimov_significance` refuses bad
  sigma_b and keeps its precision at s/b < 1e-6, `undo_prior_shift` refuses r <= 0, temperature-scaling warnings,
  `disco_penalty(check_weights=True)` by default.
- **Physics references (ML-R01-R05, R12, R13, R17, R21, R25; WP2.2/2.3).** Regression prior dependence and the in-situ
  scale and resolution systematic; when an ML uncertainty is a measurement systematic; Platt, isotonic, prior
  correction, conformal; blinding when training on data; validating inputs before training; negative weights by
  library; OmniFold unmatched events and prior dependence; ANODE; flows and flow matching; two-sample tests with power;
  SBI sharpness and overconfidence; GNN tracking; label noise from truth matching; four contradictions resolved.
  Sources opened on 2026-10-14 or marked `unverified`.
- **Small corrections (ML-C10, C24, C25, C26, K13).** `compare_model_runs.py` decides with a Student-t interval below
  10 seeds (false-improvement rate about 5%, was 26%/15%/11% at 3/5/10 seeds); the sculpting baseline is a quantile of
  20 resamplings; a constant training feature is exit 2; `model_hash` covers the weights only; the J9 test compares
  the committed artifacts within a relative 1e-7 (the calibration fit differs by 2-6e-9 between Linux and macOS BLAS;
  digests over float bytes are skipped). Check runs now keep the traceback tail of each failing test.

Contract and tooling:

- **ml-artifact semantics v2 (ML_SEMANTICS_V2_FROM = 2.8.0; ML-K02, K04, K07-K12, K14, K16).** Structured
  downstream validation (vocabulary `ml_downstream_metrics`; ML-only or bare-pass lists are errors; `passed` must
  agree with a numeric value and criterion); `output_semantics` required for classification, inference and
  regression (unresolved); misspelled keys are errors (`_key_checks` takes a `kind`); task blocks
  (`regression_validation`, `generative_validation`, `sbi_validation`, `extrapolation_policy`,
  `reweighting_validation`, `anomaly_validation`; new task `reweighting`; `parameters` and `supervision`); training
  domain coverage, `model_hash` format, label/feature/preprocessing/threshold/unit checks; `observed` and
  `validated-in-scope` need support; structured weights with `training` and `evaluation`; calibration outcomes.
  The Appendix B mutation probe (`tests/contracts/test_ml_mutation_probe.py`) goes from 50 of 53 rows silent on
  84202aa to 1 (M47, by design).
- **ML provenance at the publication gate (ML-K01, K06).** Optional `extension.observable_source` in the
  statistical-result schema (hep-statistics); the gate resolves, hashes and strictly validates every ml-artifact
  input (`gate.ml_input_*`); `dependencies.py` propagates unresolved findings (`dependency.source_unresolved`);
  `write_ml_artifact.py` records tool outputs in `extension.source_files`, not `inputs`. `dependencies.py` on J9: exit
  1 -> 0.
- **Writer does not trust self-reports (ML-C06, K11, C07).** The split verdict is recomputed from the report body; the
  test split is the manifest's `roles.test`; a pass without a report is not-run; no status label is exit 2.
- **CLI contract (ML-C17).** Invalid input exit 2 without traceback, missing PyTorch exit 3, `--status` echoed as
  `status_label` on the data-report scripts.
- **Routing, handoffs, size (ML-R19, K15, R20, R35).** 17 routing cases (en and zh-Hant) for task types without one; a
  Task routes index in `ml-analysis.md`; handoff tests for hep-theory, hep-analysis, detector-response, hep-computing
  and research-communication; references 257 KB -> 179 KB (nothing moved to hep-computing: it already had the
  authoring rules). Live routing: pending.

- **Batch commands refused in protected mode (HC-10, HC-16; review of deferred task P6.2).** In a project whose
  config carries `agent_policy`, `core/partition/campaign.py` refuses a real `submit`, `resubmit` or `cancel` and
  `confirm`, `abandon`, `reset` and `clear-orphans` in any form with `protected.batch_needs_trusted_submitter`, before
  any scheduler call. Before, a protected project with valid inputs could submit in-process as in S0 (jobs failed on
  the workers, where the copied runner refuses, but the submission itself ran). `abandon`, `reset`, `cancel` and
  `clear-orphans` also check the protected inputs now. Dry runs, `plan`, `freeze`, `status`, `watch`, `reconcile`,
  `merge` and `report` are unchanged; outside protected mode nothing changes. The switch is protected mode (DP-2), not
  the campaign config; `docs/agentic-architecture.md` §10.2 now says the same for the trusted submitter. Tests:
  `tests/core/test_partition_protected_batch.py`; the bypass suite lists these entry points and declares
  `REFUSED_IN_CONTROL` for consumers such as the deployment's live C07 check.
- **Protected-input source checks: sticky directories documented as refused for the running account.**
  `core/protected/trusted_input.py` refused a protected input below a world-writable sticky directory
  (`/tmp`, the macOS shared folder) for the running account, because its `os.access` check ignores the sticky bit, while
  its docstring promised the sticky exception. The behavior stays (an ACL can grant a deletion the mode bits do
  not show); the docstring now says so. Found by the deployment's live C07 run (release volume under
  the shared folder), which moved its mount point instead. Documentation only.
- **Decision recorded: no capability IDs for permits and analysis-level bundles (task P3.4).** `core:formal-use-permit`
  and `core:analysis-bundle` are not added to `KNOWN_CAPABILITIES`: permits and bundles are sidecars read as protected
  inputs and verified by `contracts/permit.py` and `contracts/analysis_bundle.py`, and no artifact declares a dependency
  on them. Stated in `docs/agentic-architecture.md` §9.3 and at `KNOWN_CAPABILITIES`. Documentation only; contracts
  2.7.0 unchanged.
- **Architecture and deployment documents brought to 0.9.0.** `docs/agentic-architecture.md`: status line names the
  release; §12 labels name the release that introduced each component instead of "Unreleased"; §3 and §9.3 list every
  sidecar (revocation log and head, exposure and decision records, qualification record, analysis-level bundle, permit,
  scan submission and verdict) and the protected-use package; §4 defines protected mode, protected input, revocation log
  and head, qualification record, exposure and decision records, analysis-level bundle and permit; §6.3 adds the
  release-manifest inputs `--revocation-log`/`--revocation-head` and `--exposure-record`, and the project-config example
  is schema 1.2.0 with `nonce_ledger`; §6.5 names the scan-service interface; §8 adds the roles of the transforms,
  release preparation, protected-use guard, lineage and revocation tools, bundles and permits, and the scan interface,
  and the protected-mode refusal of a copied batch runner; §9.1 names analysis-level bundles and the permit's review
  rule. `docs/deployment-model.md`: the release-manifest interface lists `exposure_record` and a verified revocation
  status. Documentation only.

### detector-response (audit DR-WP1 to DR-WP4)

- **Cherenkov photon yield carries z^2 (sci-fix, DR-WP1-01).** `cherenkov_angle.py` and four references: helium at
  40 GeV/c, n = 1.05 gives 68.08 expected photons (was 17.02, 4x low); species take `mass:charge`, `--rigidity` sets
  p = zR.
- **Gaisser-Hillas profile stable at any X_max (sci-fix, DR-WP1-02).** log1p form without cancellation, doubling
  bracket without the fixed 1e6 cap: X_max = 1e20 gives FWHM 1.824036e11 in 0.03 s (hung before).
- **Script physics (sci-fix, DR-WP2-06).** Calorimeter fit weights by a constant relative error without per-point
  errors (constant term unbiased in toys), refuses percentages and reports a negative squared term as a failure; PID
  refuses electrons in the heavy-particle Bethe formula and uses water I = 79.7 eV; multiple scattering derives
  beta(R) from mass and charge and solves crossover and MDR with it; tag-and-probe names its central interval;
  pileup checks bin order and reports input totals; front-end `--channels`/`--cells` integers and a `leakage-scale`
  subcommand.
- **References corrected (sci-fix, DR-WP1-05, DR-WP1-06, DR-WP3).** Pileup reweighting on the Poisson mean mu;
  background-subtracted tag-and-probe yields need a simultaneous pass/fail fit (hep-statistics); calorimetric space
  instruments are not spectrometers; the Störmer cutoff is east-west asymmetric; the appendix edit list applied
  where a source was opened (deferred rows listed in VALIDATION.md); one home each for the equations, the chain and
  the fourteen questions; residual sign convention in the glossary (signed track coordinate).
- **Every script prints a status label and JSON errors (DR-WP2-05).** `--status` (input file's status by default for
  the three file-input scripts), JSON on stdout at exit 2, exit 1 for failed computations.
- **Response hardening, contracts 2.8.0 (DR-WP2-01 to -04).** `validate.py` rules R1-R10 (`_response_hardening`,
  overlay `ext_response_v2_8.json`): declared intended use and flow handling, misspelled keys, placement, exposure
  contains acceptance and live time, flow vectors, correction space, finite-MC statistics for unfolding, variation
  shapes, and the numbers of an inline matrix. Of 30 crafted broken responses `validate.py` now refuses 28 (5 before);
  the two others pass with warnings by design. `response_adapter.py` reads `file.json#key` and flow vectors from the
  ref, refuses refs outside the artifact folder and exits 2 on unreadable refs. SKILL.md step 5 names both checks.
- **Shipped examples carry resolvable responses (DR-WP1-04).** `ams-flux-ratio` writes one response per species and
  period with `matrices/response_<species>_<period>.json` and declares exposure once with its correction space;
  `collider-angular` points at `matrices/response.json`. All five pass `response_adapter.py --validate`.
- **Tool contracts (DR-WP2-07)** for tag-and-probe, PID separation, calorimeter resolution and pileup reweighting;
  `tool_contract.py` reads options of a required mutually exclusive group.
- **Coverage (DR-WP4).** Finite-MC response covariance, fakes, time-dependent responses, a worked 2x2 example and the
  two-tool table; response systematics; resolution models and data-driven resolution; luminosity calibration (vdM);
  calibration pitfalls; ML-reconstruction and fast-simulation validation; JES chain; spectral breaks and the proton
  knee; instrument-response checklists. AMS-02 profile: Layer-0 status by claim ID, solar cycle 25 phase.
- **Hep-analysis docstring (DR-Q1).** `geomagnetic_cutoff.py` states the east-west asymmetry; its dipole default is
  unchanged (follow-up for hep-analysis).

## 0.9.0 (2026-10-14)

Contracts 2.7.0 (unchanged). Release B of the agentic-completion plan (PR #74): formal-use permits and analysis-level
bundles, blinding transforms and release preparation, tool contracts, the scan-service interface, `--strict-versions`.

- **`--strict-versions` (validate.py, dependencies.py).** The stricter version policy alone (a newer minor contract
  version is an error, for the artifact and every source), which `--protected` meant before 0.8.0. It does not switch
  protected mode on, so it needs no protected inputs and is never refused for their absence. `--protected` keeps its
  0.8.0 meaning (protected mode); the library parameter is `strict_versions=`. Tests in
  `tests/contracts/test_strict_versions.py`.
- **Formal-use permits, analysis-level bundles and the recipe-use review (tasks P5.1-P5.3; C15, C08).** New
  `contracts/analysis_bundle.py` (`analysis_bundle.json`): one digest over the measurement spec, recipes, semantics
  tables, calibrations, tool contracts, environment lock, reviews and the plugin release; `verify` reports each change;
  an attestation may take it as its subject. New `contracts/permit.py` (`permit.json`): a custodian-issued permit, read
  only as a protected input, binding the bundle and the digests of the inputs, one purpose, an actor, a nonce counted
  in the custodian's nonce ledger (`agent_policy.protected_inputs.nonce_ledger`), a validity window and the
  attestation whose review must accept the recipe for the required roles and cover the use (`permit.*` codes;
  revocation kind `permit`). Formal use in protected mode now runs with a valid permit (`hepdata_export.py --permit`,
  `build_tables(..., permit=)`) and stays refused without one; the core guard takes the check as `formal_check`.
- **Input-blinding transforms, release preparation and residual checks (task P4; C02).** New
  `core/blinding/transforms.py` for the modes `binned-mask`, `event-removal`, `common-offset` (continuous quantities
  only) and `common-scale` (no per-event weights): released data, sealed values and the `protected`/`retained` lists,
  with keys as inputs only and input uncertainties masked or withheld. New `core/blinding/residual.py`
  (`residual_checks`: codes such as `offset.boundary`, `scale.quantization`, `removal.totals_elsewhere`) and the
  counterexample suite `tests/core/test_blinding_residual.py`; `core/blinding/README.md` states what each mode does not
  protect. New `contracts/release_prepare.py`: the release directory, the sealed file outside it and a draft manifest
  that passes `release_manifest.py` with every custodian option.
- **Tool contracts and scopes (task P5.4).** Contracts for `release_prepare.py`, `mask_blinded_bins.py` and
  `audit_blinded_outputs.py` (per-subcommand operations: `tool_contract.py` now compares each subcommand's own usage
  line); scopes `contracts/tool_scopes/{fixed-execution,validation}.json` checked in CI.
- **Rules settled in the release-B review.** A formal-use permit must cover every input file, directories expanded
  (links refused), and a use with no input file is refused; an S3-execution permit binds the frozen execution bundle
  that runs; every recipe in the analysis bundle must be the attested one; a relative attestation path is read from
  the project. Release preparation builds and checks everything before writing, creates files exclusively (the sealed
  file owner-only, 0600), compares resolved paths, and refuses an existing sealed file, a `release_id` with path
  characters and a manifest over the sealed file. The scan budget is charged by the service's recount of the received
  bytes (never less than the submission states) and stays exhausted once refused. Residual checks recognize identifier
  fields by name tokens (camelCase included), scaled counts up to 10^5 at float precision, and integer residues at
  large values. Bad bundle refs and duplicate JSON keys are refusals.
- **Scan-service interface (task P6.1).** New `contracts/scan_verdict.py` (`scan_submission.json`,
  `scan_verdict.json`): a closed agent-visible verdict (status and budget state only) and a per-analysis budget
  counted in candidate values tested, charged for every submission.

## 0.8.0 (2026-10-14)

Contracts 2.7.0 (minor: the capability IDs `core:revocation-log`, `core:exposure-record`, `core:decision-lineage` and
the warning `exposure.capability_not_declared`; a 2.6 artifact keeps its outcome; the data release manifest sidecar
keeps `manifest_version` 1.0.0;
new sidecars: revocation log and head, exposure and decision records, qualification record). Project config schema
1.2.0 (`agent_policy.protected_inputs`). A project with `agent_policy` now runs in protected mode (see below).

- **Custodian checks in the release-manifest checker (AGENTIC-R5 T1.2, deployment work package B).** The checks a
  custodian deployment ran on its own side move into `contracts/release_manifest.py`, so every custodian uses one
  tested implementation. Always on, from the manifest alone: a transform parameter name that looks like key material
  (`KEY_LIKE`: key, secret, offset, scale, seed, password, token) is `release.keys_present`, a wildcard in a destination
  is `release.destination_wildcard`. New options (keyword-only in `check()`, flags on the command line; each adds
  checks and none is needed for a pass): `--code-digest` (`release.transform_code_mismatch`), `--destination-sets`
  (`release.destination_set_unknown`: the destinations must equal one held set exactly), `--analysis` (release history:
  `release.related_incomplete`, `release.related_unknown`, warning `release.related_revoked`; ledger entries may carry
  `analysis` and `source_sha256`), `--sealed` (every artifact scanned for a sealed value with `core.blinding`, JSON
  objects without their structure keys: `release.sealed_value_present`; an artifact that cannot be scanned is
  `release.scan_incomplete`, fail closed). Findings name the artifact only, never a sealed value or a count. Passing
  still releases nothing. Tests in `tests/contracts/test_release_manifest.py` (`CustodianOptionTests`).
- **Protected-use mode at the formal-use entry points (task P1; C07 plugin part, HC-09, K08, DP-2, DP-4).** A project
  whose config declares `agent_policy`, or an entry point given `--protected`, now runs in protected mode; omitting a
  flag cannot switch it off, and outside protected mode nothing changes. In protected mode every formal-use entry
  point of the R5.4 code change map (validate, dependencies, comparison gate and check, combination plan, model set,
  `combine_measurements.py`, HEPData export and record, `batch_campaign.py` and campaign submit/resubmit/confirm/merge,
  the runner, `engine.run`/`merge`, `local_partition.py`, `bayes_diagnostics.py`, template fits, change review,
  `mask_blinded_bins.py` and the `core.blinding` entry points, `project.load_project`, `environment_manifest.py`, the
  evidence ledger, `check_manuscript.py`) first reads the authoritative copy of the policy named by
  `agent_policy.authoritative_copy` and, from it, `protected_inputs` (project schema 1.2.0): the revocation log and
  head (verified as in P2) and the new qualification record (`qualification_record.json`: valid now, bound to the
  authoritative policy's digest and to the running plugin's code identity, not revoked). Each must be a protected input
  the session's account neither owns, nor can write, nor can replace. A failure, a revoked input file or an input that
  needs an unknown capability is a refusal: command lines exit 3 with `{"status": "refused", "refusals": [{code, path,
  message}]}`, report-returning functions add `protected.*` error findings, other functions raise
  `ProtectedUseRefused`. Formal use (HEPData export for publication) is refused in protected mode until formal-use
  permits exist (release B). The guard is the new standard-library package `core/protected/` (`guard`,
  `trusted_input`, `revocation_log`, `identity`, moved from `contracts/` so that `core/` functions call it; the
  `contracts.identity` and `contracts.revocation` import paths are unchanged), with `contracts/protected_use.py` as the
  public interface (`status` command). `comparison/gate.py`: the comparison logic is `_gate`; the public `gate` and
  `check` check protected use first (refusal `protected-use`). The copied batch runner cannot check the inputs and
  refuses in protected mode (exit 3; protected batch execution runs through the trusted submitter). Instruction-text
  rules P01-P03 report wording that calls these checks an authorization or a bypass; skill references (hep-computing
  engineering playbook, hep-analysis analysis design, hep-statistics combinations) describe protected mode and exposure
  records. Bypass suite `tests/contracts/test_protected_entry_points.py`; fixture `tests/protected_fixture.py`.
  Rules settled in review: a directory the session's account owns is replaceable even when read-only; an input is
  revoked by its byte digest, its canonical JSON digest or its project-relative path, and an input that cannot be read
  is refused (`protected.input_unreadable`); a qualification is revoked by id or digest; a link into a protected
  project is followed when the mode is decided; a project config that cannot be read, or a malformed one that names
  `agent_policy`, switches protected mode on (`protected.config_unreadable`); `authoritative_copy.sha256` is the canonical
  JSON SHA-256 of the policy without `authoritative_copy`, as the deployment's launcher computes it; malformed protected inputs are refusals,
  never crashes (`protected.input_malformed`); in protected mode an exposure record is read only as a protected input.
- **Exposure and decision lineage (task P3; C12, T1.9, T4.3).** New sidecars `exposure_record.json` (per analysis and
  source snapshot: entries `{seq, release_id, via: session|relay, seen: [closed kinds], time, actor}`, each version
  naming the canonical SHA-256 of the previous one) and `decision_record.json` (decision, category, actor human or
  agent, `seen: {through_seq, entries_sha256}`, artifacts, `recipe_sha256`), checked by the new `contracts/lineage.py`
  (`lineage.*` codes; command line `lineage.py exposure|decision`). `derive_exposure()` is the one mapping to the
  envelope `data_exposure`: `exposed` once an entry names `signal-region`, `unblinded-result` or `sealed-value`,
  `unknown` (never `unexposed`) for a missing or invalid record; appends cannot clear exposure. Producers use it:
  `review_analysis_change.py --exposure-record FILE` and `batch_campaign.py freeze --exposure-record FILE`.
  `release_manifest.py --analysis ... --exposure-record FILE` (`check(..., exposure_record=...)`) refuses a release the
  record knows but `related_releases` omits (`release.related_incomplete`) or the ledger does not know
  (`release.exposure_release_unknown`). The reverse index follows exposure records (release -> record) and decision
  records (recipe -> decision -> artifacts). Capability IDs `core:revocation-log`, `core:exposure-record` and
  `core:decision-lineage` join `KNOWN_CAPABILITIES` (contracts 2.7.0; a 2.6 reader refuses an artifact that requires
  one); the validator warns `exposure.capability_not_declared` when a structured `data_exposure` names
  a record without `core:exposure-record`. Tests in `tests/contracts/test_lineage.py`.
- **Hash-chained revocation log and reverse index (task P2; C07, F07).** New `contracts/revocation.py` with the sidecar
  schemas `revocation_event.json` and `revocation_head.json`: a genesis record and events `{seq, prev_sha256, subject:
  {kind: artifact|release|recipe|source|attestation, ref and/or sha256}, reason, time, actor}`, each binding the
  canonical SHA-256 of the record before it, and a head `{count, last_sha256, as_of, source}` written by the custodian.
  `verify()`/`load()` refuse an empty or unterminated file, a gap, an edited or reordered record, a truncated log, a head
  for another log, from another source, stale or dated in the future (`revocation.*` codes); a refused log answers no
  lookup instead of "nothing revoked". `build_index()`/`affected()` follow envelope inputs, `data_exposure.record_ref`,
  release manifests, attestations, bundles and recipes to every dependent, transitively, without writing anything.
  New `core/protected/trusted_input.py`: in protected mode a protected input must be a regular file with one link that the
  running account neither owns, nor can write, nor can replace along its path (`source.*` codes).
  `dependencies.py --revocations` now reads the chained log (`--revocation-head`, `--revocation-source`,
  `--max-status-age`, `--now`); the legacy JSON Lines format is a warning (`dependency.revocations_legacy`) and is
  refused with `--protected`; an empty legacy file is an error. `release_manifest.py` and `attestation.py` take a
  verified log (`--revocation-log`, `--revocation-head`, or a `RevocationStatus` in `check()`/`evaluate()`) as their
  status source, filtered by subject kind (`release.status_unverified`, `attestation.status_unverified`). Tests in
  `tests/contracts/test_revocation.py`.
- **Architecture and deployment documents.** New `docs/agentic-architecture.md` (objectives, constraints HC-01 to
  HC-18, planes, blinding modes, release manifest, host enforcement points, guard, stages, component roles, the
  scientific-integrity layer, batch architecture, and where each component lives) and `docs/deployment-model.md` (the
  plugin in this repository; the host adapter and custodian in a separate deployment repository; the interfaces a
  deployment relies on; the release-to-deployment procedure; a host-neutral qualification catalog). Documentation
  only; nothing is qualified by them.

## 0.7.1 (2026-10-13)

Contracts 2.6.0 (unchanged). The recipe sidecar gains `recipe_version` 1.1.0 (optional correction keys); 1.0.0 recipes
keep their outcome. Release notes in brief: the R4 correction key for bounded recipes (PR #67) and the skill texts
aligned with R4 §9 scientific-validation guidance (PR #68).

- **R4 correction key for bounded recipes (AGENTIC-R5 backlog, R4 F04/T04).** `recipe.json` accepts
  `recipe_version` 1.1.0 with optional `effect_keys` on the input and on steps: per effect, the key
  `(target_scope, calibration_digest, variation_id, stage)`. `recipe_semantics.py` also reads these fields from upstream
  `extension.corrections[]` entries. A second application of an effect on the same target scope and variation is
  `semantics.repeated_correction` whatever its calibration or stage; on another scope or variation it is not blocked
  (warning `semantics.repeat_distinct_instance`, for review); a repeat where either side lacks a complete key is
  `semantics.repeat_undetermined` (supply the keys). Unkeyed recipes keep the effect-name rule; keys on a 1.0.0
  recipe, a key for an effect the step or input does not apply, and an input key that differs from the upstream record
  are errors. The operator-semantics table (`differential_flux.json`, approved 1.0.0) is unchanged. Tests in
  `tests/contracts/test_recipe_semantics.py`.
- **Scientific-validation wording aligned with R4 §9 (AGENTIC-R5 backlog).** Statements that were stronger than the
  method allows are qualified: optimizing on the measured events is biased unless a validated pre-designed procedure
  (cross-fitting, k-fold) removes the bias, keeping performance evaluation, method selection and formal inference
  apart (hep-analysis `analysis-design.md`); a core tool's own tests count as closure only for the model they test
  (hep-statistics `SKILL.md`); detector closure is labelled same-model and needs a model-mismatch test or a control
  sample beside it; "independent implementation" states what is shared, and agreement is evidence, not proof. Added:
  injection tests and pulls judged on toy ensembles, with a toy oracle for low counts and boundaries
  (`likelihood-fitting.md`); a closure taxonomy and N-version caveat (`numerical-and-computational-methods.md`);
  chunk-merge preconditions and the event-order caveat (hep-computing `SKILL.md`, `analysis-data-pipelines.md`); the
  guarded period-agreement null test (`correction-chain.md`); holdout tiers and generator-family variation
  (physics-ml `evaluation-strategy.md`); quarantine for what a loop learns and variant sets with registered blind
  spots in bug fixes (`loop-engineering.md`, `engineering-playbook.md`).

## 0.7.0 (2026-10-13)

Contracts 2.6.0 (minor: theory-spec, prediction, measurement-spec and statistical-result hardening rules; optional
fields only; every 2.5.0 artifact keeps its default outcome and gets the new rules with `validate.py --strict`, at the
same level, and at the publication gate; no new capability).

Release notes in brief: four skill audits (hep-analysis, hep-computing, hep-statistics, hep-theory; PR #64) and their
follow-ups (PR #65). Test-only release fix: the gate test that inlines the sbottom benchmark artifact ignores its plugin
version string, which every release rewrites.

### hep-theory

- **theory-spec and prediction semantics (contracts 2.6.0).** `ext_theory_spec.json` gains optional `limit`,
  `neglected`, `computational_run_ref`, `degenerate_directions`, `model.family`, `checks_run[].tolerance` and
  `references_read[].date_read`; `ext_prediction.json` gains `derivation_status`; `uncertainty_component` gains
  `prescription`, `method` and per-bin `bounds`. New core vocabularies `envelope_prescriptions`, `truncation_methods`
  (including `not-estimated`) and `check_results`. New checks (native from 2.6.0): an `observed` prediction, or a
  `validated-in-scope` one without a linked theory-spec input carrying that status, a perturbative argument without
  an order, an asymptotic argument without a limit, a formal proof or analytic derivation with no check run, a check
  result outside the vocabulary, an empty validity domain, a scale envelope without a prescription or with values
  that are not one [min, max] pair (or bounds that do not match the bins), and a `cosmic-ray-propagation` model
  without degenerate directions are errors; a prediction with neither `theory_spec_ref` nor `derivation_status` is
  unresolved; a missing core convention key and a truncation without a method are warnings.
- **Scripts refuse what used to give a wrong number.** `pdf_uncertainty.py` accepts `symmhessian+as`, `hessian+as`
  and `replicas+as` (the last two members are alpha_s down and up, reported as a separate `alphas` object; PDF4LHC21
  Eqs. 6.7-6.8), checks `num_members`, offers `--combine-alphas quadrature` (labelled a prescription) and
  `--symmetrize`, and refuses non-finite members. `eft_truncation.py` refuses `a*b` given with `b*a`, keys that are
  not one pair, blank conventions, an empty operator list, `lambda_tev` <= 0 (was a `ZeroDivisionError`) and
  non-finite numbers, requires `cross_term_convention` for off-diagonal terms, runs the promised rescaling check and
  reports the flag fraction's source. `event_weights.py` refuses negative, out-of-range, repeated and non-integer
  selected indices (an `IndexError` and Python wrap-around before), non-positive cross sections, negative luminosity
  and non-finite weights, and reports the selected sum of weights, sum of squares, effective sample size and relative
  statistical uncertainty. `dis_kinematics.py` refuses points outside the exact lepton-mass bounds y_max and
  Q^2_min(y), reports them, and accepts a target at rest.
- **References.** New `amplitudes-and-widths.md` (phase space and widths from the PDG Kinematics review, narrow-width
  conditions, Breit-Wigner and complex-mass scheme), `selection-rules.md` (procedure, conserved quantities,
  Landau-Yang, Furry, helicity suppression, G-parity) and `regularization-and-schemes.md` (CDR/HV/FDH/DRED, gamma_5,
  beta and gamma_m normalizations, pole vs MS-bar, IRC safety). `cosmic-ray-propagation.md` gains kinematics (pointing
  to `core/kinematics/relativistic.py`), the force-field formula with its source and limits (code stays in
  hep-analysis), and antiproton source-term conventions. Each statement cites an opened source with its location and
  read date, or says `unverified`.
- **New theory profile `theory:higgs-bb-width`.** Gamma(H -> b bbar) with the MS-bar running b mass through
  alpha_s^4, the running of mass and coupling derived and checked mu-independent order by order in exact arithmetic,
  and the scale envelope, truncation estimate and parametric alpha_s and m_b variations kept apart.
- Routing cases for selection rules and a scheme conversion (en, zh-Hant). The committed theory examples
  (`qed-prediction`, `theory-comparison`, `recasting`) are written at contracts 2.6.0 with the added fields; their
  numbers are unchanged.

### hep-computing (remediation CMP-01…CMP-28)

- **CMP-01 partition state lock.** `core/partition/engine.py` `run()`, `reset()` and `merge()` hold an exclusive,
  non-blocking lock on `<state>/.lock` (`dir_lock`, shared with `campaign_lock`, so campaign calls still nest); a second
  process gets `PartitionError("partition.locked")`, and `local_partition.py` prints it as a JSON `error` with
  `code`, exit 2. `status` stays lock-free. Tests: `tests/core/test_partition_robustness.py`.
- **CMP-02 atomic chunk writes.** `_write_atomic` serializes first, flushes and fsyncs, and removes its `.tmp-*` file on
  any failure. A worker result that is not JSON-serializable is a failed attempt with signature
  `unserializable-result` (counted; the run continues) instead of a `TypeError` out of `run()`; `merge` ignores dotfiles
  in `chunks/`. A chunk that uses its last attempt is marked `attempts-exhausted` by that same call, not `failed` (Q5).
- **CMP-03 manifest checked by every subcommand.** `local_partition.py status`, `merge` and `reset` validate the
  manifest first (a list or a dict without `chunks` exits 2 with a JSON `error`, no traceback); `reset` writes nothing
  before validation and refuses a state folder of another manifest (`engine.reset(..., manifest=)`) or an unknown chunk.
- **CMP-04 seal only what public data do not reveal (Q3 option a).** `core/blinding` `seal()` drops exact zero and every
  number equal (relative 1e-9, sign ignored) to one the unblinded bins give alone: a sum over any run of unblinded
  bins, the sideband total, or their square roots. A blinded empty bin no longer makes `job finished: 0 errors` or a
  public sideband CSV a leak; a nonzero blinded value is still found. When nothing is left, `audit_blinded_outputs.py
  seal` writes `nothing_sealable: true` and `scan` accepts the empty list. `NOT_SEALED` names both exclusions.
  `tests/core/test_stats_edge_cases.py` updated: 0 is no longer sealed. Tests: `tests/core/test_blinding_regressions.py`.
- **CMP-05 unreadable numpy caches are unscanned.** An object `.npy`, a pickled or non-zip `.npz` and a corrupt zip
  `.npz` (`BadZipFile`) are listed as unscanned: the scan ends `incomplete`, exit 3, instead of exit 2 or a traceback
  with exit 1 (reserved for a found leak).
- **CMP-ANA-P2-7 (core part of hep-analysis audit P2-7) masking fails closed.** `mask_ratio` refuses numerator,
  denominator and mask of different lengths (`zip` truncated them: a 2-entry reference against 4 bins gave a 2-entry
  ratio); `mask_binned`, `mask_ratio` and `seal` refuse strings, booleans and non-finite numbers; `mask_binned(...,
  errors=)` masks an error array with the values' mask; `flow=True` (in `blinded_mask`, `mask_binned`, `seal`) adds
  underflow and overflow bins, blinded when the region reaches past the first or last edge. The script
  `mask_blinded_bins.py` is unchanged here (hep-analysis branch).
- **CMP-06 `compare_root_histograms.py` is a comparison.** Tolerances `--abs-tol`, `--rel-tol` (default 1e-9) and
  optional `--sigma-tol` (difference over combined bin errors); edges checked on every axis; TH2/TH3 compared per
  (x, y, z) bin in ROOT numbering; worst bin by absolute difference, relative difference and pull reported separately;
  one JSON object with `status`; uproot backend when PyROOT is absent (`--backend`). Exit 0 within tolerance, 1 outside
  or shape/edge mismatch (no traceback), 2 bad input, 3 no backend. Tests: `tests/skills/hep_computing/test_compare_histograms.py`
  (uproot, E2); `test_root_integration.py` now parses the JSON (PyROOT).
- **CMP-07 `environment_manifest.py` drift, inputs, project, output.** Records `system` (OS family, architecture,
  libc: compared; kernel release: a note only) instead of comparing `platform.platform()`; also compares `executable`
  and `machine`. `record --inputs FILE...` writes `input_manifest` (`path`, `sha256`, `size`; validates as a
  `computational-run`), `check` reports changed or missing inputs and, with `--project`, a changed commit or a dirty
  checkout. `--out` creates parent folders; an unwritable output is a JSON error, exit 2; `record` prints a JSON
  `status` (`recorded`). `references/environments-and-containers.md` updated.
- **CMP-08 script contract (Q4).** Every Python and shell script of the skill prints JSON with a `status` key (the
  ROOT viewers `inspect_root_file.py`, `summarize_histogram_statistics.py`, `roofit_workspace_summary.py`, plus
  `lint_task.py`, `check_root_cpp_env.sh` and the maintenance validators on `--json`; human text stays the default),
  exits 0/1/2/3 (3: missing optional dependency or incomplete; PyROOT missing was exit 1), and refuses an unwritable
  output without a traceback (`create_story_card.py`, `generate_skill_example.py`, `make_synthetic_nanoaod.py`
  now create folders). `local_partition.py` adds a uniform `status` (planned, complete, incomplete, error);
  `audit_histograms.py` adds `status` and exits 2 on an unreadable file. `inspect_root_file.C` is exempt by name.
  `SKILL.md` invariant 5 and the playbook state the contract; the per-script table is in the skill `README.md`.
- **CMP-09 `new_root_cpp_project.sh` target, overwrite, name.** `--dir DIR` (default `./NAME`); NAME must match
  `^[A-Za-z_][A-Za-z0-9_]*$` before it enters `project(...)` (`bad name`, `../x`, an absolute path exit 2); an
  existing non-empty target is refused (exit 2) unless `--force`; the generated program writes `output.root` and
  `pt.pdf` into an output folder argument (default `output/`); the CMake file links imported `ROOT::` targets and
  takes the standard from `ROOT_CXX_STANDARD`; the build hint is quoted; `--json`. The generated project configures
  and builds against Homebrew ROOT 6.38.04 (test skipped without cmake and ROOT).
- **CMP-10 `check_root_cpp_env.sh` private temporary folder.** `mktemp -d "${TMPDIR:-/tmp}/root_cpp_check.XXXXXX"`
  replaces `$TMPDIR/root_cpp_check.$$` (and no longer reassigns `TMPDIR`); the trap removes it; the test program takes
  `-std` from `root-config --cflags` only. Two parallel runs do not collide and leave nothing behind.
- **CMP-11 `lint_task.py` cited paths stay inside the repository.** Each cited path is resolved (`..` and symbolic
  links followed) and must stay under `--repo` (or the skill root for the fallback); one that escapes is an error
  "path leaves the repository" (an `src/` + 14×`../` + `etc/asl.conf` path was accepted as existing). A path starting
  with `../` is a warning instead of a silent skip; in-repo paths with `..` still pass.
- **CMP-12 robustness test asserts the contract.** `tests/skills/test_cli_robustness.py` gains
  `HepComputingScriptContractTests`: every hep-computing script (both `.sh` included; `inspect_root_file.C` exempt by
  name) must print one JSON object with `status` and the documented exit code for a missing input, a refused target
  and an output path that cannot be created (22 cases fail on c1d375c, including the four output-path tracebacks).
- **CMP-13 `root-balanced-design-guidelines.md` corrections.** R1: writing to a `TFile` does not need `TObject`
  (`WriteObject`/`Get<T>` for any class with a dictionary; non-`TObject` branches); `TObject` is for `TList`/`TObjArray`
  containers, `TObject*` APIs and directory registration. R2: `ClassImp` is not needed in ROOT 6; `ClassDefOverride`
  only adds `override`; `#pragma read` rules instead of a hand-written `Streamer()`. R3: one baseline, C++17, `-std`
  from `root-config --cflags`. R4: the double delete is order-dependent (`~TH1` deregisters); the hazard is a smart
  pointer outliving its file; callers own non-registering `Get` results (`TGraph`, `TF1`, `TCanvas`, `TVectorD`);
  `TH1::AddDirectory(kFALSE)`; `RResultPtr` ownership; the demo now compiles (checked against ROOT 6.38.04). R5:
  `gRandom` in `Define` under IMT, `DefineSlot`, eager `Snapshot` unless `fLazy`, `Range` unsupported with IMT,
  non-deterministic order and sums. R6: "CINT" dropped. R7: one rule each for naming, non-owning members (pointer),
  `std::filesystem` and exceptions, stated once at the top.
- **CMP-14 `cmake-and-build.md` imported targets, one C++ baseline (Q2).** The minimal project links
  `ROOT::RIO ROOT::Tree ROOT::Hist ROOT::Gpad ROOT::ROOTDataFrame` and sets the standard from `ROOT_CXX_STANDARD`
  (no `ROOT_INCLUDE_DIRS`/`ROOT_LIBRARIES`, no second `-std`); configures, builds and runs against Homebrew ROOT
  6.38.04 with CMake 4.3.2. `cpp-balanced-design-guidelines.md` now states the same C++17 baseline and marks its
  C++20 examples "C++20 only".
- **CMP-15 `bash-balanced-design-guidelines.md`.** B1: sourcing `thisroot.sh`, an LCG `setup.sh` or `module load`
  under `set -u` fails; wrap in `set +u` … `set -u`. B2: `"${arr[@]}"` on an empty array fails under `set -u`
  before Bash 4.4 (macOS `/bin/bash` 3.2; checked on 3.2.57), with the `${arr[@]+"${arr[@]}"}` guard. B3: no
  `/var/lock` (root-owned, node-local) and no `flock` on NFS/EOS/AFS/Lustre; lock in local scratch. B4: the EXIT
  trap does not stop children; forward SIGTERM to the child and `wait` (preemption), exit 143; checked on Bash 3.2.
  B5: the bad-comment example no longer uses `((i++))`.
- **CMP-16 `python-hep-coding-patterns.md`.** P1: `with ROOT.TFile.Open(...) as f:` / `with uproot.recreate(...)`
  instead of "close output files explicitly", consistent with the Python guidelines. P2: `ROOT.SetOwnership` and the
  pitfall of a histogram drawn in a helper vanishing from the canvas. Checked with PyROOT 6.38.04.
- **CMP-17 new reference `crash-and-memory-debugging.md`.** Decision rules (reproduce, shrink to one thread and few
  events, first frame in own code, symbols, stop rule), ROOT's stack trace and `gDebug`, gdb/lldb on `root.exe`,
  valgrind with `$(root-config --etcdir)/valgrind-root.supp`, ASan/UBSan through CMake and their limits with ROOT,
  ACLiC `+g` and the stale-library pitfall, a crash-cause table, and leak triage (RSS against events with
  `gSystem->GetProcInfo`, `gObjectTable`, the directory that holds histograms, jitted RDataFrame strings). Linked
  from `root-debugging.md` and a new "References of the hep-computing skill" section in the playbook.
- **CMP-18 new reference `performance-profiling.md`.** Target in the acceptance criteria and a stop rule; wall time
  and peak RSS first; `perf record -g`, `cProfile`, `py-spy`; RDataFrame one loop (`GetNRuns`, checked 1 then 2),
  `RunGraphs`, IMT and jitting caveats, lazy `Snapshot`; `TTreePerfStats`, cluster and basket sizes (default
  auto-flush 30 MB), branch selection, compression; uproot `expressions`/`filter_name` and `step_size`; batch sizing.
- **CMP-19 new reference `symbolic-and-numerical-computation.md`.** SymPy assumptions, the limits of `simplify`, a
  numeric identity check at random points, `lambdify`, exact rationals; `quad` error estimates, endpoint
  singularities, `points`, a narrow peak missed silently (and still with `points`) until the range is split,
  infinite and oscillatory ranges; `solve_ivp` method choice (RK45 729,668 against Radau 726 evaluations on a stiff
  system), `rtol`/`atol`, the rtol/10 check, events, status; `brentq`, `minimize` status. Every number from a run
  with SymPy 1.14.0 and SciPy 1.18.1; points to `find_python.py` and the validation ladder.
- **CMP-20 current stack.** `root-balanced-design-guidelines.md` gains "RNTuple and current RDataFrame features":
  RNTuple versus TTree (format 1.0 final since 6.34, types in `ROOT::` since 6.36; read by RDataFrame and by uproot
  5.7.6), `Vary`/`VariationsFor`, `DefinePerSample`, `FromSpec`, `DefineSlot`/`rdfslot_`, distributed RDataFrame with
  `executor=` (6.36; the `Experimental` path removed in 6.38), `AsNumpy`/`FromNumpy`; all run with ROOT 6.38.04 and
  cited to the 6.34/6.36 release notes. `python-hep-coding-patterns.md` gains link-level guidance for hist and
  boost-histogram, vector, correctionlib, coffea, dask-awkward and numba. `performance-profiling.md` notes the 6.38
  `Snapshot` compression default (505).
- **CMP-22 Slurm `MaxArraySize` preflight.** `slurm_backend.py` reads `MaxArraySize` from `scontrol show config`
  before `sbatch` and refuses (`slurm.array.too_large`, attempts not-submitted, no `sbatch` call) an array whose
  largest index is not below it; an unreadable value leaves the decision to `sbatch`. New fake `scontrol` in
  `tests/adapters/batch_shims/`; tool facts table row added. Tests: `tests/adapters/test_batch_cmp_regressions.py`.
  (Also: the CMP-07 git test no longer uses an e-mail-shaped placeholder, which the packaging check flags.)
- **CMP-23 Slurm `DerivedExitCode`.** `SACCT_FIELDS` gains `DerivedExitCode`; a job row `COMPLETED 0:0` with a
  nonzero derived code (a failed `srun` step) is `failed` with the derived exit code and `failure_reason`
  `derived-exit`. `core/partition/states.signature` appends `reason=<failure_reason>` when a backend sets one (older
  records keep their signature), and `campaign._apply` carries the field. 8-field sacct recordings still parse. The
  fake `sacct` emits the field; `examples/batch-partition/output/results.json` regenerated (the new `scontrol` call
  count from CMP-22, nothing else changed).
- **CMP-24 HTCondor event 002.** `parse_event_log` maps event 002 (error in executable) to `failed` with
  `failure_reason` `executable-error` (signature `...|reason=executable-error`) instead of leaving the job queued and
  asking `condor_q`; a later hold event still wins. The fake `condor_submit` gains an `executable-error` fault.
- **CMP-21 bookkeeping.** `SKILL.md` Owns names `core/blinding` and `core/partition`; skill README counts (thirty-two
  references, twelve test modules) and links to the new references; three static routing cases (`co-cmp-crash-1`,
  `co-cmp-perf-1`, `co-cmp-ode-1`, all hep-computing, triggers from the existing description) in
  `tests/routing/make_cases.py`, `cases.json` regenerated; capability-matrix rows for blinding, local partition,
  ROOT tools, task authoring and the environment manifest updated; VALIDATION section CMP-REMEDIATION.
- **CMP-25 design guidelines consolidated (Q1).** `root-balanced-design-guidelines.md` keeps the ROOT-specific rules
  (TObject or plain C++, dictionaries and I/O, directory ownership, ROOT globals, errors at the ROOT boundary,
  dictionary limits of templates, naming/comments/file headers for every language, build layout, RDataFrame and
  RNTuple patterns, checklist) and the shared conventions; the generic class/struct/inheritance/state/testing
  sections and the toy examples are gone. `cpp-`, `python-` and `bash-balanced-design-guidelines.md` are checklists
  around HEP failure modes with grep-able anti-pattern tables; the CMP-13..15 rules are kept. Four files: 4,573 →
  1,028 lines; file names and linked anchors unchanged. `docs/reference-consolidation.md` records P1 as executed.
- **CMP-26 off-domain material moved (Q1, Q6).** `product-framing.md` moved to `docs/dev/engineering/` (`git mv`);
  the playbook's New Endpoint, UI Feature, Database Migration and Incident Response sections, the Sprint planning
  and Feature flags sections of `design-and-estimation.md` and the Accessibility section of `risk-and-quality.md`
  moved to `docs/dev/engineering/web-and-delivery-practices.md`, with a one-line pointer at each old place and the
  skill's links re-pointed. `prompt-engineering-and-token-optimization.md` stays (the bundle validator and the task
  guide require it). The skill now has thirty-one references.
- **CMP-27 deferred (Q1).** The six task- and example-authoring scripts stay in `skills/hep-computing/scripts/`:
  task and example authoring remain in the skill's scope.
- **CMP-28 physics-code worked example.** `examples/physics-code-task.md`: prove that the RDataFrame cutflow asset
  reproduces a `TTreeReader` event loop bin for bin (zero-tolerance `compare_root_histograms.py`, bin errors
  compared separately, single- and multithreaded, deliberate mutations must fail); passes `lint_task.py --repo` and
  the example tests; listed in `examples/README.md`.

### hep-analysis

- **Flux bin-width unit.** `cosmic_ray_flux.py` requires `--bin-width-unit {GV,GeV,GeV/n,TeV,TV}` and echoes
  `bin_width_unit`; the guide's check-first row passed a 1.2-1.8 TV bin as 0.6, which makes a flux per GV 1000x too
  large (now: 600 GV). Detector-response commands and the tool contract follow.
- **Bounded flux intervals.** `cosmic_ray_flux.py` now reports an interval on the signal mean s >= 0 from core/stats:
  Garwood for any count (the 500 ceiling is gone), Feldman-Cousins for a known background, Cousins-Highland by
  default for an uncertain one (labelled approximate), `--method profile-fc --toys --seed` for publication use. No
  bound is negative; `flux_upper_limit` when the lower end is 0. The old subtraction is `--method naive`
  (approximate, clipped at 0). Above the FC grid limit it exits 3 and names the alternative. New
  `--exposure-rel-uncertainty` gives `flux_syst_exposure`.
- **One CLI contract.** All twelve scripts take `--status` (core statuses; tables also `published`) and report it;
  exit codes 0 ok, 1 finding or failed computation, 2 invalid input or usage (NaN, inf, malformed files), 3
  incomplete; one-line errors, no tracebacks. `make_yield_table.py` requires `--status`;
  `check_systematic_variations.py` defaults to JSON.
- **One spec format.** `assets/analysis-contract.yaml` and `systematics-config.example.yaml` are removed; new
  `assets/measurement_spec.template.json` (validates with `--strict`) and its field guide. `systematics.csv` uses the
  spec's systematics ledger columns; `systematics_table_tex.py` renders them.
- **measurement-spec semantics (contracts 2.6.0).** `MEASUREMENT_SEMANTICS_FROM = "2.6.0"`: estimand sentence,
  complete observable (phase space, frame, unit and binning), conditional denominators, backgrounds with estimator,
  control region or constraint and closure, each correction once from the controlled categories (factorized
  efficiencies allowed), no zero for unknown, systematics with `applied_via` and unique names, missing markers listed
  in `unresolved_inputs`, blinded specs with a mask and without `observed` status, ratio blocks, ordered periods,
  misspelled keys. New optional schema fields: `estimand`, `no_backgrounds_reason`, background `control_region`,
  `constraint`, `closure`, correction `exact_zero`, blinding `mask` and `unblinding_record_ref`. The 30-mutation probe
  went from 30 silent passes to 2 (both by design). `validate.py` accepts flags before the artifact path. Example
  specs gain an estimand and drop the double-listed luminosity and exposure corrections.
- **Review procedure.** New `references/review-and-artifacts.md` (verdict scale `blocked` / `needs-work` /
  `acceptable-with-open-inputs`, output order, checklist, measurement brief, worked review of a synthetic defective
  spec) and `assets/measurement-review-template.md`; the AMS module links it.
- **Correlations.** One rule in SKILL.md, README, references, routing contract (new ownership row `correlation
  evidence`) and the hep-statistics handoff line: hep-analysis supplies the evidence and a proposed scheme,
  hep-statistics encodes it and checks positive semidefiniteness.
- **Guide re-scoped** (219 to 106 lines): code-level material (API selection, pipelines, code-file requirement, the
  RDataFrame normalization code) moved to `skills/hep-computing/references/analysis-data-pipelines.md`;
  `data-pipelines.md` is a pointer; link checker test for `skills/hep-analysis/**/*.md`.
- **Physics corrections** with primary sources: solar cycle 24 phases (SILSO), cutoff selection rule and exposure
  formula, sigma(Xmax) for p and Fe (Kampert & Unger 2012), ratio cancellation, trials (Gross & Vitells 2010), Garwood
  N = 0 footnote, Barlow's rule, Peelle's Pertinent Puzzle.
- **SKILL.md** 8157 to 7771 B; one home per invariant (blinding rules only in `analysis-design.md`); workflow step 5
  names the `validate.py` command.
- **Scripts.** Orbit cutoff: tilted-dipole ground-track mode with time fractions and an exposure-versus-cutoff table.
  Geomagnetic cutoff: AME2020 nuclear masses, `--radius-re` (old `--altitude-re` deprecated). Force field:
  `--energy-kind`, `--phi-unit`, `--phi-uncertainty`, `--lis-table`, conversions via core/kinematics, NaN exit 2.
  Power-law fit: continuous sharp or smooth broken power law with a free break, chi2/ndf, p-value, covariance,
  asymmetric errors, Lafferty-Wyatt centres, pivot normalization; `--break-energy` now fixes the break of the
  continuous model. Systematic variations: statistical normalization and shape tests with bin uncertainties, flow
  bins for JSON. Blinded-bin masking fails closed on length or type mismatches and masks errors and flow bins.
  Change review: outcome and signal-region wording, strict booleans, new `needs-human-review` decision. Ratio:
  exact `poisson-ratio` and `binomial-fraction` methods. Tables: escaping, `--totals`, safe LaTeX labels.
- **Method content.** New `references/correction-chain.md` (factorized efficiencies with denominators, data/MC
  ratios, time-dependent measurements, nuclei and isotopes, neutrino and fixed-target specifics); estimand and fiducial
  definitions and steeply falling spectra in `measurements-and-unfolding.md`; systematics budget; antiparticle
  backgrounds; trigger efficiency from data, unbiased optimization and look-elsewhere at the design stage in
  `analysis-design.md`. Each has a synthetic worked example checked by `tests/skills/hep_analysis/test_method_references.py`.
- **Spec review script.** New `scripts/review_measurement_spec.py` drafts a verdict-first review from the validator
  findings; the collider and cosmic-ray examples run it and write `review.md`.
- **Tests and records.** Behavioural invariant tests replace the guide-wording test; 14 new routing cases (en and
  zh-Hant) for the hep-analysis boundaries, live run pending; `test_ams02_helpers.py` renamed
  `test_cosmic_ray_helpers.py`; a worked cosmic-ray spec with backgrounds and an active mask
  (`assets/worked-spec.cosmic-ray.synthetic.json`); the flagship example documents the `--profiles-from`
  validation command; capability-matrix title no longer carries a version.
- **Backgrounds and blinding in both journey examples (P4-2, P3-12).** `examples/collider-angular` subtracts a
  synthetic tau-pair-like background estimated from an x_vis sideband (transfer factor from the simulated shape, 10%
  fully correlated), closes it in a validation band and by Asimov, and blinds the forward signal-region bin
  cos theta >= 0.9 (outside the fiducial range). `examples/ams-flux-ratio` subtracts a synthetic Z=1 charge tail from
  the helium window with a charge-sideband estimate and validation band, and blinds the helium signal-region count at
  60-100 GV (helium flux, He/p ratio and period average null there; dataset records stop at 60 GV). In both, a
  custodian step runs `mask_blinded_bins.py` (the unmasked histogram lives only in a temporary directory), the
  unfolding fills the blinded bin with the simulated expectation at zero variance, figures pass
  `core.blinding.check_figure`, and the specs declare backgrounds, the transfer-factor systematic and the mask. The
  example tests check the estimate, the closure, the absent bins, and rerun with a synthetic sentinel in the blinded
  bins: outputs byte-identical, `audit_blinded_outputs.py` passes, a planted sentinel fails. The synthetic-collider
  profile generator gains an optional background sample with a visible-energy fraction (`generate_background`,
  `signal_xvis`, `xvis_fraction`, `--background`); `generate()` is unchanged. The published-comparison record copied
  from Path B is regenerated (its covariance gains the transfer-factor block).

### hep-statistics

- **Statistical-result hardening (contracts 2.6.0).** New errors: `stats.coverage_cl_mismatch`,
  `stats.coverage_interval_inconsistent` (a recorded interval outside the 99.73% Clopper-Pearson interval of its toy
  counts), `stats.p_zero_without_bound`, `stats.p_out_of_range` on probability-like `results` keys (p0, p_value, CLs,
  CLb, ...), `stats.z_p_inconsistent` (one-sided, |Δz| > 0.01), `stats.global_z_above_local`,
  `stats.construction_statistic_mismatch` (for example Feldman-Cousins with q0, CLs values from a Neyman
  construction), `stats.model_sha256_malformed`. New unresolved: `stats.coverage_toys_too_few` (fewer than 200 toys),
  `stats.expected_bands_missing` (an observed limit without median and both bands), `stats.global_z_without_p`,
  `stats.seed_missing`, `stats.gof_toys_missing`; Bayesian `stats.propriety_unsupported` (propriety needs
  {argument, ref}), `stats.poi_prior_missing`, `stats.ess_too_low` (100 per chain), `stats.chains_missing`; `stan`,
  `pymc`, `numpyro` count as gradient samplers and `uniform(0, inf)` as improper. Optional fields `extension.seeds`,
  `coverage.seed`, `goodness_of_fit.p_value_bound`, `significance.convention` (`ext_statistical_result_v2_6.json`).
- **Publication gate.** A `synthetic` or `asimov` statistical-result now fails (`gate.not_observed_data`); toy
  undercoverage is judged on the 68.27% Clopper-Pearson upper end computed from the counts; a blank backend or model
  reference is missing provenance. Gate verdict changes on committed artifacts: the J9 example
  (`examples/ml-classifier-to-inference`, `synthetic`) passed and now fails; 11 synthetic or asimov examples and
  fixtures go from unresolved to failed for the same reason; default and strict validator outcomes are unchanged
  for all of them (`tests/contracts/test_gate_verdict_snapshot.py`).
- `migrate_statistical_result.py` brings a 2.2-2.5 artifact to 2.6.0 (version only) and refuses one that breaks a
  2.6.0 error rule; it never repairs a number or invents a seed.
- **Comparison gate.** `variable-change` needs `edges` (the image of every current edge, strictly monotonic,
  recorded as `edge_map`) and a Jacobian that is a number or `{expression, ref}` (a bare word leaves the comparison
  unresolved); `from == to` is refused (use `rebin`). `unit-conversion` needs a finite factor > 0, recorded as
  `recorded_factor`. `plan_combination` refuses duplicate dataset ids (`combine.duplicate_id`); `envelope` refuses
  rows of unequal length.
- **`validate_covariance.py`** judges PSD, rank and conditioning on the correlation matrix D^-1/2 C D^-1/2: an
  indefinite correlation structure fails whatever the units per bin, and disparate but uncorrelated variances are no
  longer rank-deficient or ill-conditioned; metrics report scaled and unscaled eigenvalues.
- **`likelihood_limits.py contour`**: probes where a bin mean is <= 0 are out of the domain (q = +inf, counted as
  `out_of_domain_probes`), not failed fits; the 3-bin audit input now exits 0.
- **`result_artifact.py`** refuses a CLI output without `status` unless `--assume-status` is given (recorded as
  `results.cli_status_assumed`), refuses a coverage value or toy count under `--coverage-check not-checked`, and
  refuses a JSON list input.
- **Skill entry point and guide.** `SKILL.md` has a Step 0 for one-number questions and a task-to-tool table
  (default tool, fallback, or "no shipped tool"); the closure invariant applies to new models; the context stanza
  sits below Resources; the description says "producing missing physics inputs". `core-stats-guide.md` is split into
  a decision guide (conventions, a per-subcommand caps table checked against the code, choosing a tool, skill
  scripts with NumPy/SciPy markers) and `core-stats-commands.md` (per-module reference, gate rules). D'Agostini
  routes to `unfold-scan` (not `regularized-scan`, which refuses it). Ten reference corrections with ledgered
  sources (Bartlett's effect, `SumW2Error` scope, code4p sign convention, pyhf zero-nominal and staterror defaults,
  iminuit EDM, familywise global p-values, ROOT 6.40 off the Combine stack, ...). New
  `assets/combine.example.json`.
- **New capabilities.** `covariance_fit.py`: broken and smoothly broken power laws, plug-in models, `break-scan`
  (toy-calibrated break interval and no-break test); `statistical_toys.py ratio-cov-analytic` (full ratio
  covariance at counts >= 1e4); `unfolding_diagnostics.py dagostini-unfold` (data unfolding with data and response
  covariance); `shape-limit` without toys at ordinary sizes (100 bins, 1e4 events per bin); `shape-significance`
  (multi-bin q0).
- **Defects fixed on valid inputs.** Exact Phi quantiles for expected bands (`cls-limit --n 2 --b 3.7`: -2 sigma
  2.996, was 3.56; `profile-cls` too); MC ranges for `profile-cls` and `profile-limit`; `shape-limit` at n = 0,
  b = 0 (boundary, no longer failed) and a toy-CLs runtime estimate with a 600 s budget; `unbinned_fit.py` at wide
  or offset ranges (natural-scale Hessian steps, exponential relative to lo, boundary policy for n_sig);
  `eft_scan.py` excludes nu <= 0 in empty bins and refuses CL outside (0, 1); `global_significance.py` input checks,
  auxiliary redraw at the fitted scale, shared upcrossing definition; `pcl_efficiency_ratio.py` exact classical limit
  (n, b up to 1e5 in < 1 s); `covariance_fit.py` checks `relative_cov`; `look_elsewhere.py` memory budget;
  `sensitivity_and_gof.py` reports an infeasible model; `model_card.py` leaves validation regions out of the fit and
  uses constraint widths. Every statistics CLI refuses malformed input with exit 2 and JSON (no tracebacks) and
  prints `--help` without NumPy.
- **References.** `unfolding.md` (SVD, TUnfold, iterative and fully Bayesian unfolding, OmniFold, purity and
  stability, undercoverage of regularized intervals, publishing), new `combinations.md` (BLUE, negative weights,
  Peelle's puzzle, likelihood-level combination), `inference-recipes.md` (Wald and sigma_A, Rolke-Lopez-Conrad,
  Cousins-Highland, PCL, the conditional on/off test, Baker-Cousins, reference priors), `nuisance-modeling.md`
  (`autoMCStats`, spurious signal, discrete profiling, non-additive breakdowns), `astroparticle-statistics.md`
  (unbinned point-source likelihood, TS and Chernoff, Rayleigh/Z_m^2/H-test, Bayesian blocks). Every new source is in
  `docs/evidence/statistics/sources.json` with its verification level (S15-S41), with claims C12-C17 and eight new
  capability entries.
- **Routing checks are language independent** (all skills): `tools/check_routing_static.py` requires trigger terms
  for English cases only; a non-English case may be a natural prompt (`"natural": true`) that reuses no four
  consecutive description words; the description-topics table in `docs/routing-contract.md` (hep-statistics row
  now) must stay named in the owner's description. New cases: six natural zh-Hant hep-statistics prompts, ratio
  with covariance, broken-power-law fit to published points, bump hunt with a fitted background, an English
  combination prompt, and the fit half of J5 (`j05-turn-fit`, Q9).
- `examples/ml-classifier-to-inference/run.py` records the coverage toy seed and no longer crashes on an unresolved
  finding (`Finding.severity`, not `.level`); J9 and `published-comparison` outputs regenerated (version strings,
  the seed, the schema list read).

### Integration (PR #64)

- **Same-event systematic variations.** `check_systematic_variations.py` no longer combines per-sample variances
  (ROOT bin errors, JSON `*_sumw2`) as if the variation were independent of the nominal: that hid a 3% JES shift made
  from the same events (`none`, "neither variation changes this histogram"). The statistical test now uses
  `up_diff_sumw2`/`down_diff_sumw2` (new), `--stat-unc`, or per-sample variances only with `--independent` (new);
  otherwise no test is made, the output says why, and the effect comes from the tolerance. The "neither variation
  changes" warning is given only when no bin changed. When bins differ but neither variation is flagged, the
  warning says "not significant at alpha" only if a statistical test was made; on the tolerance-only path (including
  same-event variations without difference variances) it says the integral and normalized shape stay within the
  tolerance, and the per-variation note no longer claims that no bin differs.
- **`check_root_cpp_env.sh` under `set -e`.** A nonzero exit of `root --version` (informational) ended the check
  without output (CMP-08 moved it into an assignment); it is now tolerated, and a failing `root-config` reports
  `failed` in the JSON. Found by the optional ROOT CI job (Linux container), whose check-run record is now uploaded.
- Test fixes found by CI: the pyhf skip restored on `SrCrModelCard`; the broken-power-law covariance comparison uses a
  relative tolerance (finite-difference precision, Python 3.11).

### hep-statistics follow-ups

- **One broken-power-law parametrization (STH Q8).** New helper `core/stats/broken_power_law.py` (steward
  hep-statistics, no CLI): `[ln A, gamma1, gamma2, ln x_b]`, `ln F = ln A - gamma1 (u - h) - gamma2 h`,
  `u = ln(x/x_b)`, `h = max(u, 0)` (sharp) or `s ln((1 + e^(u/s))/2)` (smooth), so `A = F(x_b)` in both forms.
  hep-analysis `cr_spectrum_powerlaw_fit.py` and hep-statistics `covariance_fit.py` both evaluate it and give
  identical model values. Behavior change in `cr_spectrum_powerlaw_fit.py --model smooth-broken`: its smooth form
  lacked the 1/2, so the reported `normalization_at_break` was `F(x_b) 2^((g2-g1) s)`, not the flux at the break; it
  is now `F(x_b)` (indices, break and chi2 unchanged). Documented once in the core/stats guide (conventions) and
  linked from the hep-analysis guide; the guide's stale "diagonal errors only" description of
  `cr_spectrum_powerlaw_fit.py` is replaced.
- **hep-statistics SKILL.md headroom.** 8178 -> 7653 B (budget 8192): the Resources list of ten reference links moved
  into a reference index in the core/stats guide (Contents), with the ML-assisted link kept in SKILL.md; the
  "N hypotheses, no scan data" row (Bonferroni or Sidak, by hand, labeled) moved to the guide's Choosing a tool table.
  No rule removed; the description and the generated context-resolution stanza are unchanged. The guide stays under
  its 17000 B test (16944 B) by dropping a sentence that repeated its "run, do not hand-compute" convention.

## 0.6.17 (2026-10-13)

Contracts 2.5.0 (minor: ML semantics; every 2.4.0 artifact keeps its outcome and gets the new rules with
`validate.py --strict`; no new capability).

- **ml-artifact semantics (contracts 2.5.0).** `ext_ml_artifact.json` gains optional `splits.overlap_check`,
  `splits.manifest`, `splits.test_groups_disjoint`, an object form of `weights` (source, negative-weight treatment,
  class balancing, where the weights are used), `domain_shift`, `environment` and `output_semantics`. New checks
  (native from 2.5.0): blank grouping key, empty model hash, labels or features, training-domain keys outside the
  features or with lo >= hi, a failed split-overlap check, calibration missing for probability or density-ratio
  outputs or for inference, calibration evaluated on its fit sample, or incomplete are errors; an overlap check not
  run, a missing or failed domain-shift check on a model with downstream use are unresolved; no overlap check,
  dropped negative weights and missing seeds are warnings. New `scripts/write_ml_artifact.py` builds and validates
  the artifact from a training run summary, calibration, domain-shift and split-check results.
- **physics-ml: the invariants are enforced in code.** New `scripts/make_grouped_splits.py` (by run, period, seed or
  parameter point; random-groups, temporal or k-fold; null groups refused unless a policy is given; its manifest
  passes `check_split_integrity.py`). `assets/train_classifier.py` trains from a data file with `--split-manifest`,
  runs the split check first and refuses a leaky split, uses signed event weights in the loss and the metrics
  (training and evaluation weights recorded separately), selects on validation and reports a test split used once,
  stores features, units, standardization and the training domain in the checkpoint, and writes a run summary and
  validation and test scores. `assets/inference.py` checks feature names, applies the stored preprocessing and flags
  (or with `--on-out-of-domain reject` refuses) inputs outside the training domain. New `assets/calibration.py`:
  temperature, Platt and weighted isotonic calibration, weighted reliability curves, ECE with its finite-sample floor,
  fit and evaluation samples required to be disjoint. New `assets/set_classifier.py`: Deep Sets/PFN and a ParT-lite
  with masks, ragged collation, phi wrapping and permutation, padding and empty-set tests.
- **physics-ml: domain check rewritten.** `check_surrogate_domain.py` whitens the inputs and uses Mahalanobis and
  k-nearest-neighbour distances with thresholds calibrated as quantiles on held-out training points, and reports the
  false-positive rate. The per-feature box is a diagnostic only (`--box-strict` restores it as a criterion). The old
  check called a 20-dimensional extrapolation (Mahalanobis 9.3) inside and could call an in-distribution point
  outside; `--factor` is removed. Constant features no longer overflow, a dimension mismatch is an input error (exit
  2) and numerical failure exits 3.
- **physics-ml: fixes.** `check_split_integrity.py`: a null group is reported (it used to pass) and ids and groups
  are compared after stripping and case folding (`--case-sensitive` to opt out). `compare_model_runs.py`: the
  command-line `--lower-is-better` wins over the runs file. `metrics.py` refuses shape mismatches that broadcast;
  `transformer_classifier.py` gives finite outputs for fully masked rows; `last.pt` records the current best value;
  `vision_transfer.py` keeps a frozen backbone's BatchNorm in eval mode; `torch.load` uses `weights_only=True`; every
  PyTorch asset answers `--help` without torch (exit 3 when run without it). `train_classifier.py`: `--use-amp` is
  replaced by `--precision fp32|bf16|fp16`, `--num-classes` defaults to 2, `config.yaml` is read with `--config`.
  `inference.py` takes `--input CSV` and reads the model shape from the checkpoint.
- **physics-ml: references updated.** Grouped splits replace row-level `random_split` in the examples; bf16 and fp16
  in one mixed-precision file with the fp16 range warning for inputs in MeV, keV or ADC counts; FSDP2 and distributed
  checkpointing; ONNX export with `dynamo=True` and `dynamic_shapes`, `torch.export` and AOTInductor, TorchScript no
  longer recommended; checkpoints save RNG, GradScaler and sampler state with an atomic write; deterministic
  algorithms and worker seeding; `torch.compile` with dynamic shapes for variable multiplicity; each code section
  states the torch version it was run with. The PyTorch guide routes to the physics references and no longer tells
  BDT questions to skip them. Generic serving, monitoring, fine-tuning and large-model material is labelled as such
  and LLM-only passages are cut; `assets/scaling-plan.example.json` (a 7B plan) is removed and
  `dataset-splits.example.json` uses runs.
- **Routing.** The ownership table gains ML rows (BDTs and classical MVA, ML-assisted inference training, fast
  simulation training, calibration of model outputs to physics-ml; inference coverage to hep-statistics; detector
  calibration and fast-simulation validation to detector-response). detector-response hands learned fast simulation
  and ML response models to physics-ml; hep-analysis hands classifier or BDT training to physics-ml. Eight routing
  cases (en, zh-Hant) for BDTs, negative weights, working points and an ECAL regression.
- **Worked example (journey J9).** `examples/ml-classifier-to-inference/`: see VALIDATION.md. The synthetic-collider
  profile lists physics-ml.

- **physics-ml: HEP content and task routing (external review patch).** `ml-analysis.md` becomes the physics entry
  point (23 to about 290 lines, original content kept): grouping and k-fold, training versus evaluation weights, class
  balancing and prior correction, four treatments of negative weights and the optimization pathology, analysis
  metrics (background rejection at fixed signal efficiency, Asimov significance with background uncertainty), mass
  sculpting and decorrelation (DisCo, adversarial, planing, DDT, MoDe), parameterized and systematic-aware training,
  simulation-to-data (scale factors, DCTR, domain-adversarial), weak supervision (CWoLa, CATHODE, CURTAINs), the
  OmniFold training side, and deployment in experiment frameworks and triggers. New references
  `particle-and-jet-architectures.md` (Deep Sets/EFN/PFN, ParticleNet, ParT, LorentzNet/PELICAN, variable
  multiplicity, a masked Deep Sets example with permutation and empty-set checks), `fast-simulation-validation.md`
  (conditioning range as training domain, physics constraints, five metric classes, statistical meaning of generated
  samples), `space-and-astroparticle-ml.md` (methods only; experiment facts stay in the profile) and
  `sbi-training.md` (NRE/NPE/NLE training, diagnostics handed to hep-statistics). `multivariate-analysis-bdt-nn.md`:
  XGBoost has raised a fatal error on negative weights since 1.3.0 (it said "can silently mishandle");
  `generative-models.md` points to the fast-simulation file and flags BCE and FID as unsuitable for physics data.
- **physics-ml: weighted metrics and losses.** New `assets/hep_metrics.py` (NumPy, also a CLI with strict JSON):
  signed-weight ROC/AUC, weighted efficiency with MC statistical uncertainty, 1/eps_B at fixed eps_S (a lower bound
  when eps_B <= 0), Asimov significance with sigma_b, N_eff, weighted squared distance correlation, mass-sculpting JSD
  with a statistical baseline, prior correction. New `assets/hep_losses.py` (PyTorch): signed-weight BCE with three
  normalizations, per-batch weight report, DisCo penalty (float32, finite gradient on constant-score batches),
  NaN-safe masked softmax and mean. 33 tests against analytic or construction-known values (Gaussian AUC,
  Mann-Whitney with ties, integer weights equal duplicated events, Asimov limits, dCor cases, sculpting detection);
  the PyTorch tests ran with torch 2.14.1 on CPU.
- **physics-ml: description and routing.** The description is written by task and includes BDTs in analyses, adds
  the load-first clause and a detector-response Not-for; an invariant records training and evaluation weights
  separately; Resources becomes a task-to-reference table; Handoffs gain a hep-analysis row and widen the
  detector-response row to scale factors and tag-and-probe.
- **Profiles connected to physics-ml.** AMS-02 lists physics-ml in `related_skills` and its working-rules routing
  table gains a classifier/regressor row; the EIC profile lists physics-ml and its placement inventory gains an ML row.
- **Partition engine: retries bounded across runs (hep-computing audit F01).** `core/partition/engine.py` counted
  `max_attempts` per `run()` call, so rerunning bought new attempts (3, 6, 9, 12 over four calls). Attempts are now
  counted since the chunk's last `reset()` over all calls (`attempts_since_reset`, as in the batch campaign); a chunk
  with none left reports `attempts-exhausted`, and only `reset()` with a reason restores the budget. The "two identical
  failures stop" rule compares failure signatures instead of raw messages: `local_partition.py` gives each command
  failure a stable signature (exit code, timeout, missing or invalid output), and other exceptions are compared with
  paths, long hex strings and numbers masked. `max_attempts` must be an integer of at least 1. A state written before
  this change counts all its recorded attempts (fail closed).
- **Partition engine: merge reads canonical chunk files only (F02).** `merge()` took chunk files in filename order and
  kept the first claiming a chunk, so a stray `b_c0000.json` with another result replaced `c0000.json` and the merge
  still reported `complete`. Each chunk is now read from `chunks/<id>.json` only; a stray file with the same result is
  reported (`merge.duplicate_chunk`), one with a different result makes the merge incomplete
  (`merge.conflicting_duplicate`), and a stray never stands in for a missing chunk. New hard problems
  `merge.id_mismatch` and `merge.seed_mismatch`; non-object or incomplete chunk files are reported as
  `merge.unreadable` instead of crashing. Regressions: `tests/core/test_partition_p0_regressions.py` (15 tests, 14
  fail on the previous code).
- **`local_partition.py`: missing-output message names the path.** The new `missing-output` failure printed
  `{out}` literally (missing f-string prefix).
- **`run_all_checks.py` runs test modules in parallel by default.** `--jobs` defaults to the CPU count, at most 8
  (was 1); `--jobs 1` runs them serially. Each module already ran in its own process; the full suite passes with
  `--jobs 8` (5 min 54 s wall time on an 8-core host).
- **CI runs faster without testing less.** `tools/run_all_checks.py` starts test modules slowest first (durations
  in the new `tools/module_timings.json`), gains `--part units|checks` and `--shard K/N` (shards balanced by those
  durations; every module in exactly one shard) and `--write-timings`. The `checks` job of `tests.yml` runs as three
  parallel jobs per Python version (two unit shards, one for the profile suites and static checks), and the optional
  jobs use the parallel runner instead of a serial `unittest discover`. `tools/check_ams_optional.py` runs its suites
  one test module per process with `--jobs` (the same modules as `unittest discover`; 218 s to 66 s locally with 8).

## 0.6.16 (2026-10-13)

- **detector-response: front-end electronics and signal processing.** New reference
  `front-end-electronics-and-signal-processing.md` models readout electronics as part of the response: signal
  induction (Shockley-Ramo, ballistic deficit), shaping, noise (series, parallel, 1/f, leakage-current scaling,
  correlated noise in sums, common mode), thresholds (S-curves, Rice noise-hit rate), optimal filtering and sampling,
  ADC/TDC quantization and nonlinearity, time pickoff (jitter, walk, CFD modes), pileup (Campbell, bipolar baseline
  transients), dead time and live fraction, SiPM and PMT readout, LAr TPC signal processing, radiation effects,
  calibration and simulation of the electronics, with an explicit out-of-scope list (circuit, ASIC, FPGA design).
  New script `frontend_response.py` (ENC with closed-form CR-(RC)^n integrals and the shaping optimum, noise-hit rate,
  timing, quantization, pileup, SiPM, ballistic deficit, dead time, cluster noise), each result with a validity list;
  23 tests against values checked by numerical integration and Monte Carlo. The bibliography gains an electronics
  section of nine Crossref-checked citations (Shockley, Ramo, Radeka, Spieler, Cleland-Stern, Rice, Vinogradov,
  MicroBooNE signal processing, Moll).
- **detector-response: electronics statements corrected.** Shaping trades series against parallel noise (an optimum,
  not "slower is quieter"); sub-Nyquist sampling with a known pulse shape is unbiased; optimal filter instead of
  "template fit is best"; common-mode estimates exclude signal channels; dead-time formulas are exact for Poisson
  arrivals and the paralyzable form is given; photostatistics timing `tau_d/N_pe` rather than `tau/sqrt(N_pe)`; clock
  jitter split into global and local parts; the reference time dominates in low-multiplicity, not busy, events;
  `LSB/sqrt(12)` needs dithering noise; dark counts add variance, not only an offset. `triggers-luminosity-pileup.md`
  gains a dead-time and live-time section (the existing cross-reference had no target), and the effective luminosity
  is summed per block with its live fraction.

## 0.6.15 (2026-10-13)

Contracts 2.4.0 (minor: response semantics; every 2.3.0 artifact keeps its outcome and gets the new rules with
`validate.py --strict`; no new capability).

- **Response validation by intended use, and a correct counts closure (detector-response review WP1).**
  `core/stats/validate_response.py` folds a `counts` closure through `M_ij / generated_j` (it multiplied the raw
  counts, 100x off in the review case) and reports it `not_assessable` without `generated_per_truth_bin`. A new
  `metadata.intended_use` (`forward_folding`, `unfolding`, `parametric_fit`) sets the identifiability verdict:
  `underdetermined`, `rank_deficient` and `empty.truth_bin` stay errors for `unfolding` and when the use is undeclared
  (with a new `metadata.intended_use_missing` warning), and are warnings for the other uses. Closure now runs unless
  shape, entry, normalization or orientation errors block it; `conditional_on_selected` with acceptance inside the
  matrix and negative closure truth are errors. Rewritten tests: `test_empty_truth_bin`,
  `test_degenerate_truth_bins_are_not_identifiable` and `test_fewer_reco_than_truth_bins` declare `unfolding` and also
  check the undeclared case.
- **Response artifact semantics and adapter (Contracts 2.4.0).** For 2.4.0 artifacts (older ones with `--strict`),
  `includes` / `applied_separately` use the `response_corrections` vocabulary (every `<x>_efficiency` counts as an
  efficiency, so `trigger_efficiency` no longer bypasses `response.double_counted`); a matrix needs `matrix` or
  `matrix_ref` (`response.matrix_missing`); `conditional_on_selected` with inefficiency or acceptance inside and
  `joint_counts` with inefficiency inside are `response.normalization_inconsistent`; one variable in two units is
  `response.unit_mismatch`; unknown terms are `response.unknown_correction`. Optional `matrix`,
  `generated_per_truth_bin`, `intended_use` and `variable_conversion` fields. New `contracts/response_adapter.py`
  converts a response artifact into validator input (explicit errors for unmappable values such as `unnormalized`) and
  folds through it; the collider-angular and ams-flux-ratio examples use it instead of a second hand-written
  declaration. The folding reference writes `nu = D_reco R D_truth x + b` with each correction's space and order.
- **PID scripts guard their validity ranges (WP2).** `pid_separation_power.py` passes the species charge to
  Bethe-Bloch (d/He4 at 2 GeV/c: 121.6 sigma, was 17.9), takes `--rigidity`, refuses beta*gamma < 0.1 instead of
  returning a negative dE/dx, reports every `below_threshold_interval` (crossing dE/dx bands) with
  `ceiling_is_lower_bound`, and labels `separation_convention` / `reference_species` (`--convention single|quadrature`).
  `cherenkov_angle.py` reports `expected_photons`, `p_no_photon` and `photon_regime` and gives no Gaussian separation
  with fewer than 5 expected photons; `--track-resolution` adds a term that does not shrink with N (default 0 keeps
  the values); field `detected_photons` renamed `expected_photons`.
- **Script outputs are valid and labelled (WP3).** Every detector-response CLI emits strict JSON or a JSON error
  (no NaN, Infinity or traceback). `tag_and_probe_efficiency.py` keeps the 0.95 default but renames its fields
  (`interval_level`, `lower_bound`/`upper_bound`, `distance_to_lower_bound`/`distance_to_upper_bound`) and returns
  nulls with a reason for zero probes (rewritten test: `test_efficiency_bin_zero_total_is_null_not_error`).
  `pileup_reweight.py` reports `n_eff` and `max_weight` with warnings and fails on non-finite weights; the calorimeter
  fit takes per-point uncertainties, reports the covariance, an ndof warning and `extrapolated`; multiple scattering
  warns outside the Highland range; Gaisser-Hillas adds the standard shower age and evaluates in log space.
- **Reference corrections (WP4).** Sixteen review items in the detector-response references: the tracking resolution
  minimum is not at the crossover, `1/(B L^2)` scaling with the Gluckstern terms, the energy-scale flux shift is
  `(gamma - 1) * delta`, muon excess of heavy nuclei by sublinear superposition, per-period simulation instead of
  time-averaged conditions, truth-matching efficiency is not exact, charge confusion is a tail property at every
  rigidity, and others; N_sigma (both conventions), purity, fake and duplicate rates and width estimators are defined
  once in the performance-metrics reference; new approximate formulas carry their PDG source.
- **detector-response SKILL.md (WP5).** A stop rule when the inputs cannot determine the answer, the intended use in
  every response declaration, handoffs for a hep-theory prediction to fold and for tag-and-probe fits and pileup
  systematics to hep-statistics, and a task-routing table in the principles summary (SKILL.md 7266 B).

- **Skill READMEs and trimmed entry points.** Every skill folder has a `README.md` (purpose, folder map, scripts,
  references, handoffs, tests) linked from the plugin README and from each `SKILL.md`. The detector-response,
  hep-statistics and hep-computing `SKILL.md` files, which sat at the 8 KiB budget, keep their rules and point to new
  index sections in the principles summary, the core/stats guide and the engineering playbook for the reference and
  script lists; a live routing rerun of the 80 cases involving them scored 75 of 80 with no change attributable to the
  trim (VALIDATION SKILL-TRIM).
- **Live behavioral evaluation recorded.** `evals/research_communication/run_live_eval.py` runs the eleven cases through
  a headless `claude -p` with the routing harness's isolation; one run on claude-sonnet-5-5 at 0.6.14 (`f7709da`,
  $0.71) scored 6 pass, 4 fail (all routing: quick cases answered without a plugin skill) and 1 critical-fail (a
  referee reply asserting an edit behind a bracketed caveat); no fabricated evidence, invented number or status
  promotion. The scorer was calibrated to 1.1 on that run (grounded fixture content, file:line references, years,
  negated phrases, phrase alternatives); the semantic judgments are the executor's, not an independent review.

## 0.6.14 (2026-10-13)

- **Lint-clean contracts.** No behavior change from 0.6.13: the communication contract modules satisfy ruff (B007)
  and mypy as the CI lint job runs them (an unused loop index; four `isinstance` narrowings written so mypy sees
  them), and the research-communication scripts drop three unused loop variables and chain one exception. The 0.6.13
  tag failed the lint job on GitHub after its push; this release carries the fix.

## 0.6.13 (2026-10-12)

Contracts 2.3.0 (minor: the capability `communication:traceability-v1` and its extension schema; every 2.2.0 artifact keeps its outcome). `contracts/migrate_statistical_result.py` now writes the current contracts version (2.3.0) instead of a literal 2.2.0; the 2.2.0 rules it applies are unchanged.

- **Research-communication review minors closed.** A ```latex fence counts as a diagram only when it holds a
  `tikzpicture`, so `check_diagram_sources.py --require-render` can pass on a bundle of code examples; a changed
  document digest is unresolved (not a warning) when any of its occurrences is marked inspected; a revision edge whose
  value matches the recorded display never erases a value change found on another edge; revision and adaptation
  reports are ordered independently of the hash seed (the worked example no longer pins `PYTHONHASHSEED`); the legacy
  `sources_read[].id` is any non-empty string again (the traceability format keeps the namespaced id); a claim whose
  edges are all context-only is held to the envelope statuses and reported as unmapped; `check_manuscript.py` tries
  `name.tex` then `name` for an include and, in `--main` mode, `--style` scans only the included files; a literature
  re-import with a different DOI or arXiv id for the same local id is an identifier conflict (the record keeps its
  value) and an alias merge keeps the incoming arXiv version in the history; `score_replay.py` exits 3 when no output
  matched a case.
- **Communication traceability (research-communication reliability plan, T1).** Legacy `communication` claims are
  typed: `text` and `result_ref` are non-empty strings and `status` a core status or an array of them (a numeric text,
  a null reference or an object status used to pass). A new reader capability `communication:traceability-v1` selects
  `contracts/schemas/ext_communication_traceability.json`: claims with stable ids, evidence edges (`artifact` targets
  matched to `inputs[].ref`, `source` targets to a declared or bound evidence ledger; locator, role, `usage`),
  document occurrences, read events and support assessments. `contracts/communication.py` applies the pure rules: a
  claim inherits the sticky caveats of every `used-in-claim` edge whatever its role (a `contradicts` edge is no
  escape), carries `observed` only with an observed or source edge, never `observed` with `synthetic`/`asimov`, and an
  assessment is bound to a digest of the claim text and scope and to the input digests (a wording change or a changed
  hash makes it stale and unresolved; `currency: current` on a stale assessment is an error). The envelope rules are
  unchanged: the envelope keeps the sticky caveats only, so a mixed observed/synthetic document is representable. The
  marker `traceability_version` without the capability, an unknown version, or the capability without the marker are
  errors; a 2.2.0 reader without the capability refuses the record. `contracts/communication_project.py` resolves a
  record inside a project root through `contracts/dependencies.py` (which gains an additive `vocab` parameter so
  sources using a bound profile's terms validate), loads declared and bound-profile ledgers, resolves source ids and
  document digests, and normalizes outcomes (`resolve_outcome`: input-error 2, fail 1, incomplete 3, pass 0;
  unresolved findings or a failed upstream never read as complete). A legacy record is reported as limited
  traceability. Contracts move to 2.3.0 with this release (additive: a new capability and schema; no field removed or tightened for 2.2.0 artifacts).
- **Manuscript checks scoped to the selected document (T2).** `check_manuscript.py --main MAIN.tex` scans only the
  files the main document reaches through literal `\input`, `\include`, `\subfile` and `\import`, resolved against
  `--build-root` (default: the main file's folder) and bounded by `--project-root`; a label in an unincluded sibling no
  longer satisfies a reference, and two documents in one folder may share labels. Only the bibliography the document
  declares counts; a built `.bbl` counts only with `--bbl`, otherwise the citations it alone could resolve are
  unresolved (exit 3). Macro-generated names, conditional includes, `\includeonly`, missing includes or `.bib`
  files, out-of-root paths and include cycles are reported as incomplete coverage (exit 3), never guessed. Verbatim
  and listing bodies are ignored. Directory mode is unchanged and labeled a repository-wide source scan, except that an
  empty directory is now a no-input error (exit 2) instead of "No issues found". `--format json` prints one report
  object (report_version 1.0.0: status, exit code, coverage, checks run and not run, findings with codes).
- **Diagram verification coverage reported honestly (T3).** `check_diagram_sources.py` gives every block one outcome:
  `rendered` (nonempty renderer output), `lint-only` (Mermaid structural lint without `mmdc`; SVG XML
  well-formedness), `skipped` (DOT without `dot`, PlantUML without `plantuml`, TikZ/LaTeX, which it never compiles),
  `source-error` or `environment-error` (not started, timed out, startup failure, exit without output). Each renderer
  gets one preflight; one that fails it, or times out on a block, is not launched again. Counts reconcile with the
  total; "Checked N block(s)" no longer counts linted or skipped blocks as verified, and rendering is reported apart
  from visual inspection, which the checker never performs. Exit codes: 1 source error; 3 environment error, or with
  `--require-render` any block that was not rendered; 0 otherwise (a timeout used to exit 1 as if the source were
  wrong). `--format json` prints the per-block outcomes, renderer availability and versions.

- **Handoffs and instruction semantics aligned (T4).** `code-review-report.md` and the papers guide now route by the
  question asked, not by the library: implementation, I/O and performance to `hep-computing`, measurement design and
  corrections to `hep-analysis`, statistical treatment to `hep-statistics` (also in ROOT or uproot code), ML rigor to
  `physics-ml`, theory validity to `hep-theory`, detector response to `detector-response`; the old text sent
  statistical treatment of ROOT/uproot code to `hep-analysis` and reruns to `hep-analysis`/`physics-ml`. The 3σ/5σ
  significance table in `scientific-style.md` is scoped to a search's significance statement under the source's own
  field convention; the everyday sense of "evidence" carries no threshold. `citation-verification.md` defines reuse
  of previously verified records (dates, versions, read levels and locators kept; a recheck is a new read event
  beside the old one, never a relabeling). `submission-and-peer-review.md` ties response wording to the revision
  ledger: "we have changed" only for a completed, checked change; pending reruns stay explicit. Six routing cases
  cover these handoffs (`tests/routing/cases.json`, 157 cases) and `test_handoff_text.py` pins the sentences.
- **Results linked to claims; reporting completeness (T5).** Two new research-communication scripts.
  `check_communication.py RECORD --project-root ROOT --checks schema|traceability|manuscript` validates the record,
  resolves its inputs, ledgers, sources and documents, and with `manuscript` opens each declared document and
  compares every declared occurrence with the current text at its locator (Markdown headings; LaTeX sections,
  environments and labels), so a correct manifest cannot mask a wrong manuscript sentence; coverage counts
  (declared, located, checked, mismatched, unresolved) are reported and whole-manuscript coverage is never claimed.
  `audit_claims.py` checks recorded assessments (an unsupported verdict is a confirmed inconsistency), source read
  coverage (a passage cited beyond what the read event covers is unresolved: an abstract value is citable with the
  abstract locator, an unread table is not), advisory wording (status promotion, discovery wording without a global
  significance, generalization beyond the recorded scope; quoted, negated and attributed sentences are skipped),
  display values against exact source values under the occurrence's declared rounding (no invented tolerance; an
  undeclared rounding is a review candidate, an unrecorded unit conversion unresolved), and reporting completeness
  against `assets/reporting-policies.json` (measurement, search, limit, theory prediction, ML result; conditional on
  supplied method metadata, never a chosen default: an expected limit does not imply Asimov, a Bayesian interval
  needs no frequentist construction). It emits a claim matrix, draft-ready facts and handoffs to the producing skill.
  Both print one JSON report (report_version 1.0.0; markdown is a view), refuse an output path that aliases an input,
  and use the exit precedence input-error 2, fail 1, incomplete 3, pass 0. Every CLI consumes the full resolved
  context (schema, resolution and dependency findings), so a missing or replaced evidence file never passes a claim
  audit; an artifact locator that does not resolve is unresolved; read coverage matches whole locators (`Table 1`
  does not cover `Table 12`); a claim waiting on declared inputs, a manuscript check without occurrences, and an
  occurrence whose LaTeX region includes other files are unresolved, not pass or fail. Reference: `evidence-linked-writing.md`.
- **Revision impact and stale assessments (T6).** `track_revision_impact.py BEFORE AFTER --project-root ROOT` compares
  a baseline and a revised record through their pinned identities (input digests, evidence fingerprints, claim
  digests) and classifies each changed claim: analysis rerun (value at the evidence locator changed), source change
  (identity changed, value not shown to differ: reconcile, not reopen), reference move (same identity, new path),
  reassessment (wording or scope changed, sources unchanged), content edit (occurrence text or rounding only), status
  change, added, removed. Every recorded occurrence of a changed claim is listed as stale or edited (abstract, body,
  caption alike); the assessment is reopened where the evidence or wording changed and kept otherwise; a stale
  assessment is reported as needing re-inspection, never as false. A verified revision item that depends on a changed
  claim is reopened; one without completion evidence is an error; an edited item is not evidence that edits happened.
  The baseline is never modified and an old reference is never re-resolved against today's file: when the historical
  content is gone, the impact is reported at identity level with the baseline's own recorded display value, and the
  content comparison is marked incomplete. Each impact lists every change it carries (`changes`), so a rename plus
  stronger wording still reopens the assessment; the revised record's own findings are part of the report; baseline
  references are read only inside the project root and only with their pinned digest. Coverage is the recorded
  occurrences; the report asks for a targeted read of paraphrases instead of claiming whole-manuscript coverage.
- **Literature and citation lifecycle, offline (T7).** `manage_literature.py import INPUT.json --project-root ROOT
  --out OUTPUT.json [--into EXISTING.json]` imports evidence-ledger sources and claims, an explicit search log
  (database, interface, exact query, filters, date, coverage limits, export count, discovery route; template in
  `assets/paper/search-log-template.json`) and status notices into a new literature record with provenance (input
  path and digest, date). Records merge only on identical stable identifiers (DOI, arXiv id without version, INSPIRE
  record) and only across the same formal status; similar titles are proposed merges, never performed; a report and
  a study of one work stay related as same-work. An arXiv version change keeps the history and flags citing claims to
  reassess. A correction or retraction flags dependent claims (reassess inside the notice's scope, check outside) and
  deletes no citation; a journal-version notice records a supersession with its provenance. An old verification date
  is a recheck flag, never an error; an inaccessible full text is an access limitation. Citation keys are preserved and
  collisions reported. The input is never edited; no lookup is performed, and the record says online verification was
  not performed. Quoted instructions inside a source's notes are data.
- **Audience adaptation and evidence-backed reviewer responses (T8).** `check_adaptation.py RECORD --project-root
  ROOT --manifest M --draft D` checks a derived draft (paragraph, abstract, talk outline, poster, public summary;
  skeletons in `assets/paper/audience-adaptation-templates.md`) against its companion manifest
  (`assets/paper/adaptation-manifest-template.json`: brief with audience, format, budget, central claim, record digest
  and indispensable limitations; one statement per quantitative statement or conclusion with its claim ids; omissions;
  unresolved inputs; semantic review): a statement missing from the draft or without a claim id, a number that matches
  no recorded value, a dropped status label, a dropped indispensable limitation, or a universal wording whose claim
  scope is narrower is an error; a stale record digest or a missing semantic review is unresolved (keyword overlap is
  not a semantic check). `--responses` builds the reviewer action table (comment, claims, revision items and states,
  locators, completion evidence) and generates response wording from the recorded state: past tense only for a
  verified change with evidence, pending work explicit, a reasoned decline valid with its reason; a draft that asserts
  uncompleted work is an error.
- **Project terminology and notation consistency (T9).** `check_terminology.py RECORD --project-root ROOT --glossary
  G` scans the record's documents against a project glossary (`assets/paper/glossary-template.json`: concept,
  preferred term per language with English and Traditional Chinese, contextual aliases, definition, abbreviations,
  scope, disallowed substitutions with the context words that make them a likely confusion; notation definitions by
  section scope). Findings are contextual and carry both locations and the rule: a disallowed term next to its context
  word (warning; acceptance versus efficiency, resolution versus precision, confidence versus credible, in either
  language), an abbreviation redefined with another expansion (error) or used before its definition (warning), a
  symbol defined twice in one section with different wording (error), a definition in a scope the glossary does not
  declare (warning). Aliases, bilingual equivalents and declared scoped reuse are never flagged; quoted and
  "so-called" mentions are skipped; nothing is replaced or translated, and meaning stays the reader's review.
- **T17 toy construction diagnosed.** The published-likelihood benchmark (ATLAS-SUSY-2018-31 SRB) adds a post-hoc
  diagnosis, labelled as such: the exact counting CLs limit of the one-bin SRB (n = 3, b = 3.23) is 5.284, inside the
  toy limit's MC range; pyhf's toys match exact Poisson sums on the bare one-bin model; the asymptotic formulae give
  4.68 there, 12% below the exact limit. The toys are correct; the published 4.9 follows the asymptotic construction,
  which understates the limit at three events. The preregistered toy-vs-paper verdict stays a fail.
- **sci-fix: CLs crossings interpolate log CLs.** Linear interpolation of CLs between the 1.0-wide toy grid points put
  every toy crossing 0.06-0.12 too high (observed 5.34 -> 5.28, -1 sigma 4.03 -> 3.94); no verdict changed.

## 0.6.12 (2026-10-12)

- **Discrete profiling coverage established (T27).** A preregistered follow-up with 1,500 toys per envelope row
  (seed 20261013, criteria unchanged) passes bias and coverage for all four truths and both injected signals
  (coverage 0.665-0.694, lower bounds 0.634-0.663 against 0.633; 11 of 12,000 toys failed and count as not covering).
  `discrete_profile.py` runs rows in parallel (`--workers`, `--procedures`); seeds per row are unchanged, so the
  committed 300-toy study reproduces.
- **CI: Combine release gate fixed.** The conda-forge package is `cms-combine`, not `combine` (the first
  statistics-validation run could not solve); the job no longer pip-installs the lock over conda's NumPy. On GitHub it
  now passes: Combine 11.1.0 with ROOT 6.36.14, the datacard template within 2% of pyhf, 0 skipped.
- **CI: campaigns job.** The 300-toy discrete-profiling rerun runs its rows in parallel and compares per row with a
  cross-platform tolerance (coverage 2 points, mean mu-hat 0.01, bias 0.05, failures 2, identical verdicts); timeout
  180 min. First all-green statistics-validation run on GitHub: published, combine and campaigns pass.

## 0.6.11 (2026-10-12)

Hep-statistics audit (audit commit b5c3a55, findings F01–F04, checks T01–T30; evidence in VALIDATION.md,
STATS-AUDIT). Batch A (P0, T01–T08):

- **sci-fix: Poisson domain in the likelihoods (F01, T01).** `likelihood_limits.py` read a negative Poisson mean in an
  empty bin as an empty bin (a shape template interpolated below zero gave expected = -1 with a finite NLL). A
  negative or non-finite mean, or a zero mean with events, is now outside every likelihood (NLL = +inf); a zero mean
  with no events stays valid. `_lnl` and the profiled background `_b_hat` keep `s + b >= 0` (relevant for the
  two-POI fit, where a signal may be negative). No committed example number changed.
- **sci-fix: toy tails are bounds at zero exceedances (F02, T02, T03).** New `core/stats/tail_estimation.py`
  (Clopper-Pearson intervals and one-sided bounds, incomplete beta in pure Python, log-space Poisson tails). Every
  toy p-value of `likelihood_limits.py` and `statistical_toys.py` carries `toy_tail` {k, n, estimate,
  interval (68.27%), upper_bound or lower_bound (95%), convention}. **Behavior change:** `p_value_toys`,
  `toy_p_value_at_asymptotic_limit`, `toy_p_value` and their binomial errors are `null` where they used to report
  p = 0 or an error of 0 (k = 0; the error also at k = n). `statistical_toys.py ratio` counts toys it cannot evaluate
  (`toys_not_evaluated`) instead of reading them as non-exceedances.
- **sci-fix: fit verdicts (F03, T04, T05).** New `core/stats/fit_diagnostics.py`: the damped Newton search is
  unchanged, but every fit now returns `converged` or `failed` with reasons (finite NLL, positive-definite Hessian,
  EDM <= 1e-5; `max_iterations`, `line_search_stalled`, `hessian_not_positive_definite`, `invalid_domain`, ...). A
  best fit at `mu = 0` is checked by the KKT condition. A conditional NLL below the global one by more than 1e-4
  triggers a global refit and, if it remains, a failure (it was clipped to `q = 0` before). `shape-limit`,
  `shape-gof` and `contour` report `fit_diagnostics` and `status`; the CLI exits 1 (`failed`, a fit on the data) or
  3 (`incomplete`, only toy fits failed, or an open contour) instead of always 0. Failed toys are counted and make the
  result incomplete; toy p-values carry the range [k/N, (k+F)/N], while the toy CLs curves still include the q values of
  failed toys, which is why such a result is never ok. A better global minimum found by a refit restarts the limit or
  contour from it.
- **Contracts 2.2.0 (minor): statistical-result semantics (F04, T06–T08).** New optional fields: typed p-value bounds
  (`significance.local_p_bound`, `global_p_bound`), `global_n_toys`, `coverage.check` (`toys`, `exact-construction`,
  `analytic`, `not-checked`) with `n_toys`, `coverage`, `interval`, `cl`, `ensemble`, `failure_policy`, `failures`;
  `fit_diagnostics`; `likelihood.backend`, `model_ref`, `model_sha256`. New rules: a p-value or bound outside [0, 1],
  a confidence level outside (0, 1), a global p-value below the local one, expected bands that are not ordered
  `[low, high]` pairs, or `fit_diagnostics` failed under `fit_status: converged` are errors; untyped coverage, a
  global p-value without `trials_method` and toy coverage without its toy count are unresolved. The rules apply to
  artifacts of contract 2.2.0; older artifacts keep their outcome and get them with `validate.py --strict`. New
  capability `stats:result-semantics`, so a 2.1 reader refuses a 2.2 result that relies on them. New publication
  gate (`validate.py --gate publication`, `contracts.validate.publication_gate`): passed, unresolved or failed, with
  reasons (strict validity, fit status and diagnostics, typed coverage, global calibration of a scan, Bayesian R-hat
  and ESS, model and backend provenance, status labels). New converter `contracts/migrate_statistical_result.py`
  (refuses an artifact that breaks a 2.2.0 rule, names the rule; never invents coverage or a trials method).
- **hep-statistics: `scripts/result_artifact.py`.** Writes a `statistical-result` from a `core/stats` CLI output,
  keeping its status (a failed fit becomes `fit_status: failed` with the `failed` label) and writing a zero-exceedance
  toy p-value as a typed bound.
- **Examples.** The six example statistical-results state `coverage.check` (five `not-checked`: their toy studies are
  closure and pull checks, not interval coverage; `theory-comparison` `toys`; `published-comparison` `analytic`).
  Outputs regenerated for contracts 2.2.0 (only the version strings and `check` changed).

Batch B (P1, T09-T17, T22-T23):

- **Exact counting and asymptotic oracles (T09, T10).** Tests against SciPy roots, an independent Feldman-Cousins
  ordering and the closed forms of Cowan et al. (arXiv:1007.1727v3). New asymptotic calibration gate in
  `likelihood_limits.py` (`asymptotic_calibration`: the asymptotic p inside the toys' 99% exact interval, else
  inapplicable).
- **Toy CLs (T11).** `shape-limit --cls-toys` keeps the CLs+b and CLb exceedance counts per grid point, an exact-interval
  range for the limit (`observed_limit_mc_range`) and reports a limit decided by a floored denominator as unresolved.
- **Toy ensembles and coverage accounting (T12, T13).** New `core/stats/toy_ensemble.py`: explicit ensemble (no
  default), seeds from (seed, toy index), disjoint partitions, one outcome per toy, coverage C/N, (C+F)/N and C/(N-F)
  under a predeclared failure policy, a pass/fail/insufficient-precision coverage gate; no automatic retries.
- **Coverage grid (T14).** `examples/stats-benchmarks/coverage-grid/`: exact coverage of the classical, CLs and FC belts
  and 20,000-toy coverage of the asymptotic profile limit; a negative control (sigma_b ignored) is rejected.
- **SR/CR model card and backend equivalence (T15, T16).** `contracts/schemas/statistical_model.json` (nested as
  `likelihood.model_card`), `adapters/pyhf-combine/assets/model_card.py` and `backend_comparison.py`.
- **Published likelihood (T17).** `examples/stats-benchmarks/published-likelihood-sbottom/`: ATLAS-SUSY-2018-31 SRB from
  the HEPData pallet (checksum pinned) against preregistered paper values, with full CLs scans and bands.
- **Unfolding (T22, T23).** `unfolding_diagnostics.py outer-coverage`; `response-stat` accounts for every toy.

Batch C (P1, T18-T21, T24-T25): `skills/hep-statistics/scripts/covariance_fit.py`, `sweighted_fit.py`,
`bayes_calibration.py`; sci-fix of `bayes_diagnostics.py` (ties, constant chains, ESS and MCSE as Vehtari et al.);
`template_fit.py` refuses signed-weight templates; Bayesian contract rules (NUTS metadata, divergences, E-BFMI,
improper priors).

Batch D (P2, T26-T30, all EXPERIMENTAL): `eft_scan.py`, `discrete_profile.py`, `global_significance.py`,
`pcl_efficiency_ratio.py`, `ratio_estimation.py`. The discrete-profiling study (`examples/stats-benchmarks/discrete-profile/`) meets its
bias criterion; its coverage is not established at 300 toys per point (insufficient precision).

CI, documentation and evidence:

- **CI.** New required job `stats-backends` (`tests.yml`): the statistics tests with pyhf 0.7.6 and ArviZ 0.23.4, where
  a skip for a required backend fails (`tools/run_required_backends.py`). New workflow `statistics-validation.yml`
  (weekly, on demand, on release tags): full-budget campaigns, the published-likelihood reproduction (not-run fails)
  and a Combine 11.1.0 release gate. These workflows were written and their YAML checked here; they have not run on
  GitHub yet.
- **Wording.** CLs is described as a modified frequentist exclusion prescription (not "not a frequentist interval");
  a profile-versus-marginalized difference is no longer called a method systematic to add; frequentist constraint
  terms are `"constraint"` in `shape-limit` (`"prior"` kept as an alias; results carry `constraints` and the legacy
  `priors`); the Combine execution scope in `nuisance-modeling.md` matches VALIDATION; equation numbers of Cowan et al.
  are cited for arXiv v3 (one wrong number corrected).
- **Evidence.** `docs/evidence/statistics/` holds a source and claim ledger (checked by `core/evidence/ledger.py`) and
  a capability ledger with statuses supported, experimental or unvalidated, each with its tests and CI gate.

## 0.6.10 (2026-10-12)

- **batch-schedulers: `limits.max_gpu_hours`.** The Slurm poll reads `AllocTRES`; each attempt records
  `alloc_gpus` (`gres/gpu=N`, 0 for a CPU job, unknown while pending). GPU-hours are GPUs times elapsed time (or the
  walltime limit until the end is observed), allocated GPUs once polled and `resources.gpus` before that; usage
  reports `gpu_hours`. Work without GPUs counts 0 and is never refused by this limit. HTCondor counts requested
  GPUs.
- **batch-schedulers: `limits.alloc_cpu_factor`.** A site-declared allocated-per-requested CPU factor (>= 1) sizes
  `max_core_hours` before any allocation is observed: new jobs and attempts without `alloc_cpus` (queued Slurm
  tasks) count requested CPUs times the larger of this and the observed factor. Closes the first-submission
  under-count left open by the previous entry; usage reports `alloc_cpu_factor` (used) and
  `alloc_cpu_factor_observed`.
- **batch-schedulers: `max_core_hours` counts allocated CPUs.** The Slurm poll reads `AllocCPUS`; each attempt
  records `alloc_cpus`, core-hours use it when present (requested CPUs otherwise, as for HTCondor), and new
  submissions are projected at the largest allocated/requested factor seen in the campaign (`alloc_cpu_factor` in the
  usage). Fixes the 2× under-count on hyper-threaded GPU nodes found in GPU-CAMPAIGN-RUN once a pilot has been
  polled; the first submission and GPU-hours are covered by the two entries above.
- **batch-schedulers: first GPU campaign (documentation and evidence).** Two synthetic GPU chunks on NSTCCore V100
  through the adapter with `resources.gpus`, merged equal to a CPU recompute (GPU-CAMPAIGN-RUN). `batch-scheduling.md`
  now states that `max_core_hours` counts requested CPUs only (under-counting where a site allocates more, 2× on
  hyper-threaded GPU nodes) and that GPU-hours are not tracked (both lifted by the entries above), how
  `resources.gpus` renders and when to use `slurm.gres` instead, and to give GPU chunk results an additive device
  counter so the merge proves where chunks ran. NSTCCore site note, known limitations, capability matrix and
  `adapter.json` environment updated. No code change.

## 0.6.9 (2026-10-11)

- **docs/maintenance.md: real-hardware checks.** The three gated test modules (`HEP_TORCH_GPU_TEST`,
  `HEP_SLURM_TEST`, `HEP_HTCONDOR_TEST`), when to run them before a release, and how to report a GPU run on a pull
  request as a `gpu-tests` commit status (same-repository PRs by maintainers only; site tooling kept outside the
  plugin). First used on PR #41.
- **physics-ml: `check_pytorch_env.py` checks the build against each GPU.** It prints the build's compiled
  architectures and, per visible GPU, whether its compute capability is supported (NVIDIA's binary compatibility
  rules: same major and newer minor for cubins, exact for arch-specific cubins, any newer capability for PTX), and
  exits 3 when one is not. It also exits 3, printing torch's own reason, when `nvidia-smi` sees GPUs but the build
  cannot use them at all (observed: the CUDA 13.0 build on V100 nodes whose driver supports CUDA 12.9 at most, where
  it previously printed "CUDA available: False" and exited 0). Without CUDA it prints the compiled list via
  `torch._C._cuda_getArchFlags()`. Unit tests cover the measured builds; verified on a V100 with both builds and with
  the GPUs hidden.
- **physics-ml guidance:** `ml-analysis.md` treats device and precision as a source of category migration for
  scores that are cut on (evaluate where validated, or measure the migration as a systematic); `reproducibility.md`
  lists the GPU details to record and says to link a `computational-run` artifact from the `ml-artifact`'s `inputs`,
  since the `ml-artifact` has no environment fields.

## 0.6.8 (2026-10-11)

- **physics-ml: first GPU runs.** The assets ran on V100 and RTX PRO 6000 Blackwell GPUs through Slurm (torch 2.14.1,
  CUDA 12.6 and 13.0 builds): CUDA training with and without AMP agrees with CPU, inference, the transformer with fp16
  autocast and 2-GPU NCCL DDP pass; no GPU-only bug found. New opt-in GPU tests `tests/skills/physics_ml/test_gpu_real.py`
  (`HEP_TORCH_GPU_TEST=1`). `test_ddp_skeleton_two_gloo_processes` now hides the GPUs from its child processes: on a
  host with one visible GPU it failed ("invalid device ordinal"), and with two it silently tested NCCL instead of gloo.
  `deep-learning-guide.md` gains "GPU Builds, Clusters and DDP" (compiled architectures per build and how to read them
  without a GPU, emulated bf16, GPUs per DDP rank, AMP not always faster). Evidence in VALIDATION.md (TORCH-GPU-RUN).
- **VALIDATION known limitations:** the batch-adapter row is corrected (it still said fake schedulers only after the
  real Slurm and HTCondor campaigns).
- **hep-computing: checking what a Slurm cluster can give you.** `batch-scheduling.md` gains a read-only procedure
  for the picture the user chooses a partition from: capacity per partition without double-counting shared nodes,
  pending reasons, GPUs that are usable only with free cores beside them, access and QoS limits, what
  `--test-only` does and does not tell, fair-share standing, and one tiny confirming job. Sizing notes that sampled
  `MaxRSS` under-reports short pilots. Learned from a full resource check on NSTCCore (Slurm 24.05.1, 2026-10-10).
- **hep-computing: NSTCCore site note.** The QoS row is corrected (the partition QoS imposes its limits; the job's
  own QoS stays `normal`, it is not replaced); new rows for the RTX PRO 6000 Blackwell node (`b6000-al9_devel`,
  checked with a CUDA kernel) and for partition access and QoS limits. Snapshot values (queue counts, idle
  resources, one user's fair-share figures) are removed from the note: they change by the hour; the note keeps
  configuration and behaviour.

## 0.6.7 (2026-10-10)

- **hep-computing: NSTCCore Slurm site note.** New reference
  `skills/hep-computing/references/batch-site-nstccore-slurm.md`: what Slurm 24.05.1 did on the NSTCCore (TWGrid)
  cluster on 2026-10-10, each fact with its site-guide or SchedMD 24.05.1 page or the observation (partition tiers
  that starve the default partition, memory requests that add billed CPUs, over-memory jobs that swap instead of
  failing, `--export=NONE` rebuilding the login environment, `DerivedExitCode`, sampled `MaxRSS`, Fair Tree priority),
  and how to configure the adapter there. `batch-scheduling.md` links it, and its Slurm tool-facts rows confirmed by
  the first real Slurm campaign (synthetic, 10 chunks, merged equal to a local recompute) now say "observed".
  Follow-up rows: `--export=NIL` starts bare (no `HOME`, no `module`), `srun --container` is silently ignored (no
  `oci.conf`), PyROOT needs `PYTHONPATH=$ROOTSYS/lib` with the `libxxhash` workaround.
- **batch-schedulers: Slurm demonstrated on synthetic data.** `RealSlurmTests` is now a real gated test
  (`HEP_SLURM_TEST=1` plus `HEP_SLURM_CONFIG` naming a reviewed configuration: two synthetic chunks submitted,
  polled, merged and reported) instead of a placeholder skip; it passed on Slurm 24.05.1. `adapter.json` lists Slurm
  `demonstrated-on-synthetic-data` with `tested_versions ["24.05.1"]`, which raises the adapter to
  `demonstrated-on-synthetic-data`. Evidence in VALIDATION.md (NSTCCORE-SLURM-RUN).
- **CI: each pull-request commit runs the workflows once.** `tests` ran on both `push` and `pull_request`, so every
  commit of a PR branch ran the whole suite twice; it now runs on pushes to `main`, on pull requests, weekly and on
  demand. `guard` (path allowlist, secret scan) is unchanged: it still runs on every push and every pull request,
  including pull requests from forks. No plugin change.

## 0.6.6 (2026-10-10)

- **README: package size statement updated** to about 1,070 files and 8.6 MB (the release manifests add about
  0.2 MB each; `check_packaging` flags a statement more than 10 % off).
- **hep-computing: EOS rows of the CERN HTCondor site note observed (work order T06, E2f).** One espresso job
  read a synthetic file from EOS with `xrdcp` and returned outputs through `output_destination`: credentials and the
  EOS mount are present in the job, checksums match, and `output`/`error` are sent to the destination as well (only
  the user log stays on AFS). Documentation only.

## 0.6.5 (2026-10-10)

- **hep-computing: CERN EOS storage note (work order T06).** New reference
  `skills/hep-computing/references/storage-cern-eos.md`: what EOS is, how to address an instance, copying with
  checksums, the mounted file system versus `root://`, versions, recycle bin, quota, ACLs, tokens, and remote
  reading from ROOT and uproot. Every row cites the EOS project site or the EOS 5 documentation (read 2026-10-10) or an
  observation on lxplus with synthetic files. Observations the documentation does not state: overwriting a file
  through the mount keeps no version (an `xrdcp -f` overwrite does); a normal user cannot purge the recycle bin;
  `eos whoami` through the `eosuser` redirector shows nobody; an interrupted upload leaves nothing under the target
  name. Linked from `SKILL.md` (Resources trimmed to stay within the 8,192 B budget), from the HTCondor site note's
  EOS row, and from a new "Remote files (XRootD)" section in `python-hep-coding-patterns.md`. Reference inventory
  regenerated. No code change.

- **CI: the `lint` job passes again.** ruff 0.16 (UP017) asks for the Python 3.11 UTC alias in
  `core/partition/runner.py`; the runner keeps `datetime.timezone.utc` because it runs under the batch workers'
  Python 3.9 (work order T03), now with `# noqa: UP017` and a comment. No runtime change.

- **Tests: the batch-partition example's committed output is compared up to float rounding.** `sum_cos` is a numpy
  reduction whose last digits differ between hosts and numpy builds (lxplus with numpy 1.23.5 against the committed
  file: `…253` vs `…256`), which failed the byte comparison; counts, states, digests and labels stay exact, floats are
  compared at a relative 1e-9, and the helper has its own test. No runtime change.

## 0.6.4 (2026-10-10)

- **batch-schedulers: three follow-ups from the first real HTCondor runs (work order T03).** `watch` stops as soon
  as nothing is queued or running (`nothing-active` when planned chunks were never submitted; before, a pilot watch
  polled to `max_polls` and held the campaign lock); the HTCondor backend reads the event log once more when the
  queue no longer lists a job before falling back to `condor_history` (on AFS the log trailed the queue by seconds
  and the history record came minutes later); a changed configuration with the same files freezes as its own
  request file under the same digest and `submit --bundle` chooses by the configuration hash (before,
  `bundle.request_differs` left no way forward but a new campaign directory). `core.partition.bundle.config_hash`
  is the one formula both sides use. Shim: a `lagged` event-log mode. Tests: watch, HTCondor backend, bundle.

## 0.6.3 (2026-10-10)

- **batch-schedulers: first real HTCondor runs (CERN local pool from lxplus, HTCondor 24.12.16, work order T03).**
  The HTCondor backend takes `htcondor.site_attributes` (a map of ClassAd attribute to string, integer or boolean,
  written as `+Name = value`: CERN's `JobFlavour`, `MaxRuntime`, `WantOS`), accepts `resources.time_limit` (which
  sizes `limits.max_core_hours` and must agree with a `MaxRuntime` attribute), and `htcondor.schedd` (a host name, or
  `caller` for the shell's `_condor_SCHEDD_HOST`): the schedd is recorded with each submission and passed as `-name`
  to every later `condor_q`, `condor_history` and `condor_rm`, so a campaign stays on its schedd when the site's
  mapping changes. Two `condor_submit` failure texts observed on the pool (credential step, rejected transaction)
  settle the attempts as `not-submitted` instead of leaving the submission unconfirmed; `condor_history` is called
  with `-match N`; the cluster-level events `035`/`036` (proc −1, HTCondor 24.12) no longer make the event log
  unparsable. `core/partition/runner.py` no longer uses `datetime.UTC` (3.11+): on workers with Python 3.9 every job
  died before the worker started. `RealHTCondorTests` runs a two-chunk synthetic campaign with `HEP_HTCONDOR_TEST=1`
  and `HEP_HTCONDOR_CONFIG`; it passed on lxplus, and two synthetic 5-chunk campaigns (shared-filesystem and transfer
  modes) merged equal to a local single run. `adapter.json`: HTCondor `demonstrated-on-synthetic-data`,
  `tested_versions ["24.12.16"]`. New reference `hep-computing/references/batch-site-cern-htcondor.md` (CERN batch
  documentation facts with dates, what 24.12.16 did, and how to configure the adapter there); tool-facts rows of
  `batch-scheduling.md` updated to "observed". Evidence: VALIDATION.md, CERN-HTCONDOR-RUN.

## 0.6.2 (2026-10-09)

- **research-communication: identifiers missing from a ledger.** An arXiv number, DOI or INSPIRE record that a ledger
  row lacks is looked up at a primary source the session may reach (INSPIRE-HEP, arXiv, doi.org) and reported as
  looked up there with source and date, not as a ledger claim, and never supplied from memory (`SKILL.md` invariant;
  AMS `source-policy.md` rule with matching against title, journal reference and date). Before, the skill correctly
  refused to quote from memory but did not try an allowed source. Live check in a sandboxed configuration: the B/C
  paper (PRL 117, 231102) was looked up at INSPIRE (record found, no arXiv e-print attached) and arXiv, and reported so.

## 0.6.1 (2026-10-09)

- **Validation hint for profile vocabulary.** `contracts/validate.py` (through `contracts/schema.py`): an unknown
  vocabulary term with a profile prefix (for example `crflux:top-of-instrument`) now says that the prefix comes from a
  profile's vocabulary and that the artifact must be validated with `--profiles-from <project config>`. Before, the
  plugin's own AMS example artifacts failed without a hint. New test: all shipped AMS example artifacts validate with
  the profile bound.
- **Guidance from a synthetic-twin study** (B/C ratio, run in a sandboxed configuration):
  hep-statistics `inference-recipes.md` gives a measured case where `-2 log lambda <= 1` covered 0.57-0.79 instead of
  0.683 at low counts and a toy-calibrated Neyman construction restored it, and asks for yield-scaled backgrounds
  inside the likelihood; hep-analysis `systematics.md` adds how to test whether a variation's shift is significant
  (Barlow's subset approximation for data plus a paired bootstrap for the simulation); the AMS ratio blueprint
  (`charged-cosmic-rays.md`) states that cross-species fragmentation backgrounds scale with the other yield and are
  solved jointly; hep-computing `host-notes.md` warns against hard-coding the plugin cache path in project scripts.
  Reference inventory regenerated.

## 0.6.0 (2026-10-09)

- **Tool contracts (AGENTIC-R5 T4.7, F14, F16).** New sidecar schema `contracts/schemas/tool_contract.json`
  (`contract_version` 1.0.0) and `contracts/tool_contract.py`: per operation, every command-line option mapped to one
  input, inputs and outputs with quantity kind and unit (caller-bound unit symbols such as `{X}` must come from an
  input), failure states by exit code (one meaning per code), required capabilities (only ones this reader implements),
  purposes (exploration, fixed execution, validation; never formal analysis), operators from an operator-semantics table,
  and side effects (no network). The checker runs `--help` and compares the usage line with the declared options in both
  directions, required ones included; `--scope` checks that every operation of an enabled scope has a passing contract
  that declares the scope's purpose. First contract: `contracts/tool_contracts/cosmic_ray_flux.json`; tests also run the
  tool and check the declared outputs and failure exits. `cosmic_ray_flux.py` now refuses a confidence level outside
  (0, 1), and an exposure times bin width or a flux that under- or overflows (exit 2); before, it accepted the levels
  and crashed or printed `Infinity` on the others. A contract authorizes nothing. Tests in
  `tests/contracts/test_tool_contract.py`.
- **Operator semantics for bounded recipes (AGENTIC-R5 T4.6, F04, P05).** New sidecar schemas
  `contracts/schemas/operator_semantics.json` and `recipe.json`, the table `contracts/semantics/tables/differential_flux.json`
  (counts to differential flux: background subtraction, unfolding with or without efficiency in the response,
  efficiency correction, plain or effective exposure, bin width) and the recipe
  `contracts/semantics/recipes/flux_from_counts.json`, bound to the table by canonical SHA-256. `contracts/recipe_semantics.py`
  checks that quantity kinds (and so units) chain from input to estimand, that each step's required effects are already
  applied and its forbidden ones not, that no effect is applied twice, counting effects recorded by upstream artifacts
  (`--upstream`: `included_corrections`, `corrections[].effect_id`; a name outside the table fails closed), that the
  result carries the effects the estimand requires, and that every other effect of the table is applied or listed in
  `not_applied` with a reason (the shipped recipe declares that it does not unfold), and that a step's named tool has a
  passing contract listing its operator. Effects the recipe claims as already applied upstream must be recorded by an
  `--upstream` artifact (without one they are reported as unverified), and an upstream artifact with no such record
  fails. A changed table no longer matches the recipe. A general Recipe IR is not part of this. Tests in
  `tests/contracts/test_recipe_semantics.py`.
- **Attestations with separate axes (AGENTIC-R5 T4.5, F11).** New sidecar schema `contracts/schemas/attestation.json`
  (`attestation_version` 1.0.0) and `contracts/attestation.py`. The subject is a frozen bundle digest and a scope
  (observable, data, recipe digest, calibrations, assumptions, purposes). Three axes are reported separately and never
  combined: capability (`supported`/`unsupported` by this reader), review (each review binds the bundle digest, the
  scope digest and its evidence files' SHA-256, re-hashed under `--evidence-root` without following links; states
  `absent`, `unbound`, `rejected`, `bindings-unchecked` without `--bundle` and `--recipe`, `evidence-unverified`,
  `roles-unchecked`, `roles-incomplete`, `out-of-scope` for a `--use` beyond the reviewed scope, `accepted-as-recorded`:
  the reviewer's identity and the protected record are not verified here) and lifecycle (revocation and expiry from a fresh status source; states
  `unknown`, `draft`, `withdrawn`, `superseded`, `not-yet-effective`, `expired`, `revoked`, `active`). `--bundle` and
  `--recipe` must match the subject; a mismatched or malformed attestation gets no axis states at all, and a status
  age above one day is refused. The exit code says only whether the attestation was evaluated; whether a use may
  proceed is the trusted gate's decision (T4.1). Tests in `tests/contracts/test_attestation.py`.
- **Data release manifest schema and checker (AGENTIC-R5 T1.2, plan basis §7.3).** New sidecar schema
  `contracts/schemas/release_manifest.json` (`manifest_version` 1.0.0, within the schema engine's keyword set) and
  `contracts/release_manifest.py`, meant to run on the custodian side from protected copies. A pass needs every input
  (fail closed): the release directory holds exactly the listed regular files with their sizes and SHA-256 (links and
  unlisted files refused); the approval record names `approval_ref`, binds the manifest digest (without
  `approval_ref`), its purposes, destinations digest and validity period, and is valid now (authority `data-release`,
  held by the approver in the required approver list); the release ledger shows no reuse of `release_id` for other
  content; revocation status comes from `status_source`, is fresher than `max_status_age_s` and does not list the
  release; every effective destination (service, tenant, region, model family, exact model when named, tools, network,
  recipients, logging) is allowed, and an absent tool, network or recipient list is a failure, as is a directory the
  check cannot list or a malformed approver list, ledger entry or revocation entry. Formal analysis is not a release
  purpose. The checker verifies bindings, not the trust anchor (Q-06); passing releases nothing (T1.8). Tests in
  `tests/contracts/test_release_manifest.py`.
- **Execution-bundle freezing (AGENTIC-R5 T4.2 freezing tool, F06, X05, X14).** New `core/partition/bundle.py` and
  `batch_campaign.py freeze` / `verify-bundle`: a write-once `bundles/<digest>.json` lists, with full SHA-256, size
  and mode, the campaign files, the worker tree, the interpreter (resolved through links and re-checked), an
  environment lock and the container image, which must be pinned by digest (a sourceless `.pyc` counts as code); the
  digest also binds the campaign uid, manifest hash and the data exposure recorded at freezing. The command follows a
  closed grammar: an absolute interpreter, an absolute bundled worker script, then only flags, `--name=value`, single
  placeholders, numbers, plain ASCII words and absolute paths to bundled worker files without braces, each re-resolved
  by `verify` (a repointed link is a change); the template is checked again at freezing, a worker's `#!` line must be
  one absolute interpreter without arguments (read as the kernel reads it) and is hashed; launchers (`env`, `nice`,
  `nohup`, ...; judged by the resolved name) and `#!` scripts are refused as interpreters; the worker root may not
  contain the campaign. A bundle frozen for another campaign (directory, uid, manifest) is refused. The file carries
  an approval request (bundle digest, config hash, limits, scope) and approves nothing. `submit`/`resubmit --bundle`
  re-hash it and refuse a changed campaign (`bundle.changed`); the submission records the digest and the artifact
  lists it. Verification of approved bytes at execution stays with the trusted submitter (T3.5). Tests in
  `tests/core/test_partition_bundle.py`, `tests/adapters/test_batch_bundle.py`.
- **Marketplace lists hep-research only.** Both catalogs (`.claude-plugin/marketplace.json`,
  `.agents/plugins/marketplace.json`) no longer list `ams02-research`; the READMEs say so and how an installed copy is
  handled. hep-research never depended on it; companion profile support is unchanged.
- **Campaign limits, attempt identity and confirmed cancellation (AGENTIC-R5 T3.4, X08, X09).** New
  `core/partition/limits.py`: an optional `limits` configuration section (`max_submissions`, `max_total_jobs`,
  `max_concurrent_jobs`, `max_core_hours`, `max_resets_per_chunk`; values are the site's, none are defaulted) stops a
  submission or reset that would exceed it before anything is written (`limits.exceeded`); unknown and abandoned
  attempts count as used, and as running (an unknown one until a poll sees it end) until `clear_orphan_risk` (CLI
  `clear-orphans`) records that every job the scheduler lists under the submission's tag has ended; without a walltime
  core-hours are unbounded, so `max_core_hours` refuses. `states.decide` caps resets (`resets-exhausted`), so a reset
  no longer bypasses the limits. Attempts record `global_attempt_id` (`<campaign_uid>:<attempt_id>`). `cancel` records
  each command's exit per job (`requested`, `request-failed`, `request-unconfirmed`), also targets jobs found under
  the tag of unconfirmed or abandoned submissions, and an attempt is `termination_observed` only when a later poll
  sees a final state. Unknown, abandoned and orphan jobs leave append-only `resource_risk` records, carried into the
  campaign artifact with the usage. `batch_config.validate` checks the section. Tests in
  `tests/core/test_partition_limits.py`. Limit values and a real pilot remain open (Q-07, T3.3).
- **Structured data exposure in change review (AGENTIC-R5 T4.4, K06).** `review_analysis_change.py` reports a
  `data_exposure` (`state`, `basis`, as in the 2.1.0 envelope) per change and accepts a structured record. A missing
  `looked_at` (basis `none`), an empty list, a string, or an entry it does not recognize as control-region, sideband,
  simulation, calibration or validation data in a closed grammar (one kind of data per entry; simulation entries never
  name data) is `unknown`, never unexposed; such a change gets the new decision `exposure-unknown` instead of
  `accept`. A malformed structured record is an input error (exit 2). Legacy text can only raise a structured state.
  Tests in `tests/skills/hep_analysis/test_review_analysis_change.py`.
- **Independent of companion plugins.** hep-research installs, updates and runs without `ams02-research`; a companion
  owns its compatibility check (its preflight) and declares no host dependency on hep-research.
  - `tools/check_host_manifests.py` parses `dependencies` (bare name, `name@marketplace`, object) in both plugin
    manifests and both repository catalogs and fails on an edge between hep-research and another listed plugin, in
    either direction; unrelated dependencies are left alone. No such edge exists today; the test
    (`tests/tools/test_companion_independence.py`) is protective.
  - Context stanza: a companion's profile, including a `local_profile_paths` entry known to be the companion's folder,
    is used only through its `<plugin>:profile` skill after that skill's preflight; nothing scans for companions; a
    failed preflight makes that profile unavailable and other work goes on. `docs/profile-authoring.md` replaces the
    advice to declare `"dependencies": [{"name": "hep-research", "version": "^0.3"}]` with the preflight, and states
    that package compatibility and profile validation are separate.
  - `contracts/registry.py` and `contracts/project.py`: `--local` or `--registry` without a value is a usage error
    (exit 2, JSON `error`) instead of a traceback with exit 1, which a caller would read as a validation failure, or a
    silently ignored flag; the same local folder given twice (for example in `local_profile_paths` and through
    `--local`, or twice in the config) is one profile instead of a `registry.duplicate_id` error. Folders with the same
    profile ID still fail. `tests/contracts/test_companion_validation_cli.py` covers the CLI cases a companion checker
    relies on.
  - The marketplace catalogs pin `ams02-research` 1.2.1 (commit `32d538a`, was 1.0.1 at `1c3f590`): the companion
    release without a host dependency on hep-research; its own check accepts hep-research `>=0.4.0,<0.6.0`. An
    installed 1.1.0 or earlier still holds hep-research at 0.4.x until the companion is updated first (README).

## 0.5.0 (2026-10-08)

- **Agent-run checks are advisory, blinding tools fail closed (AGENTIC-R5 WP0′).** Built from the R5.4 agentic planning
  basis; no host configuration is qualified by these changes, and the interim rules still hold: public or synthetic
  data only, and no real sealed values in an agent session.
  - The verified R5 patch is applied: a newer contract major version is rejected (`contract.unsupported_major`);
    `dependencies.py --revocations` marks revoked artifacts without changing their bytes; `contracts/verify_run.py`
    recomputes a run's input and output hashes; float32 caches, Latin-1-decodable binary and `hist(histtype='step')`
    are caught; a bad runner template writes meta and exits 2. Follow-ups: numeric dumps that decode as UTF-16 are
    unscanned instead of passing, and float copies match exactly (no float16 false positives).
  - `dependencies.py` reports `dependency_consistency_ok`; `formal_use_allowed` is always `false` (formal use is decided
    only by a trusted gate). The analysis contract's `unblinding_authorization` is now `unblinding_record_ref`, never
    filled by the agent.
  - `audit_blinded_outputs.py scan` prints a fixed status only (no sealed value, token, file, line or count); details go
    to `--report`. The tolerance comes from the sealed file; `seal` prints no count and seals more derived quantities
    (difference of sums, square roots, fractions, (N-B)/sqrt(B)). Signs, the Unicode minus and percentages are matched;
    unreadable arrays and symlinked directories are incomplete; invalid bin edges stop `seal` and `mask_blinded_bins`;
    `check_figure` reads every figure text, contour fills and sealed y values, and `check_figure_report` lists what it
    cannot check.
  - Campaigns and local runs refuse invalid command templates and manifests before writing (only `{start}` `{stop}`
    `{seed}` `{out}` `{id}`; safe chunk IDs, so `../` cannot escape the campaign).
  - Instruction texts: unblinding is done by a person outside the agent session; real data arrive as released blinded
    derivatives; sealing and scanning with real values belong to the data custodian; batch submission is unsandboxed
    execution, limited to synthetic test environments; private local and companion profiles are read only when the
    project's `agent_policy` allows them on a qualified host (none is yet); "tested" hosts are not qualified for private
    data. `tools/check_instruction_text.py` (run by `run_all_checks.py`) guards these texts.
  - Code release identity: `tools/release_manifest.py` writes the manifest of a release bundle (git-listed files,
    full SHA-256, size and mode, sorted, no symlinks) and its digest, verifies a tree against it, and, in CI
    (`release-manifests` job), checks that every recorded `release-manifests/<version>.json` matches its published tag
    and that recorded manifests are only ever added.
  - **Contracts 2.1.0 (minor).** New optional envelope fields: `versions.plugin_release` (`{release, digest}` from
    `contracts/identity.py`: the full digest when the installed tree matches its own recorded release manifest,
    otherwise `unreleased`/`unknown`), `required_capabilities` (a reader rejects one it does not implement) and a
    structured `data_exposure` (`state`, `basis`). `inputs[].version` must be a version. The validator now warns on a
    newer minor contract (an error with `--protected`), checks `versions.contracts` against `contract_version`, and
    warns on unknown top-level keys; `dependencies.py` validates every source as a contract artifact. The batch
    computational-run records the runner hash and resource-request hash in full (older 16-digit hashes still match),
    plus the full manifest hash. Example outputs are regenerated for 2.1.0.
  - **Project config schema 1.1.0.** `agent_policy` (policy version, allowed model-context classes, protected paths
    without `..`, data release manifests checked by SHA-256, unblinding outside the agent session, authoritative copy);
    `contracts/project.py` checks `schema_version` (a newer minor or another major is refused), closes the `blinding`
    block from 1.1.0, adds `blinding.regions`, and requires the block when `agent_policy` is present.
    `contracts.project.load_blinding` reads it validated; `core.blinding.load_project_blinding` refuses a policy without
    a blinding block instead of reporting nothing blinded.
  - **Batch execution hardening (WP3′).** Every scheduler call has a timeout (`scheduler_timeout_s`, default 120 s) and
    an allow-listed environment (`env_passthrough` adds names; credential-like names are refused); Slurm jobs use
    `--export=NONE`, HTCondor jobs `getenv = false`. Only a client that could not start records `not-submitted`; a
    timeout, exit 0 without a job ID or a failure after the call keeps the submission unconfirmed. Each submission has a
    tag (`hepr-<campaign uid>-<submission>`, the job name / `batch_name` and `HepResearchTag`); new `reconcile` lists
    the scheduler's jobs under it, and `confirm` refuses job IDs not in that list. `abandon` records `abandoned`.
    `cancel` records each command's exit and reports requests, not terminations. Configuration strings are single-line
    with strict names; `worker_python` and `transfer_input_files` are absolute. Collection never follows symbolic links
    and caps output size; `merge` refuses chunk files `collect` did not record and warns about collected orphan outputs.
    `submit --plan-digest` binds a submission to its reviewed dry run. The runner (`worker_timeout_s`), the local
    executor and `local_partition.py run` (`--timeout`, `--env-passthrough`) apply the same timeout and environment
    rules.

- **Choosing a SymPy interpreter (SYMPY).** `skills/hep-computing/scripts/find_python.py` finds a Python >= 3.11 that
  imports the packages a task needs (default SymPy). It tries, in order, `--python`, `HEP_RESEARCH_PYTHON`, the
  calling interpreter and `python3` on PATH, and scans nothing else. It reports the chosen path with its Python and
  package versions, or a `failed` status with every candidate's reason. hep-theory runs it before SymPy work and
  records the interpreter and versions in a `computational-run`.
- **Missing SymPy explained.** The theory-profile `derive.py` scripts and `examples/qed-prediction/run.py` print a JSON
  `failed` status naming the missing package and exit 2, instead of a traceback; `--help` works without them.
  Theory-profile tests skip, rather than error, when SymPy, NumPy or SciPy is missing.

## 0.4.0 (2026-10-08)

- **Live routing harness and new routing cases (T19).** `evals/routing/run_routing_eval.py` (repository level, outside
  the plugin) runs the routing cases through headless `claude -p` (Codex commands are built and parsed, not yet run),
  one pass per case, in a fresh folder with read-only tools, a pinned model, per-case and total budgets and a check
  that no other plugin loaded; it records the skills loaded and profile files read, scores strict and lenient routing,
  and compares with a committed baseline per CLI, CLI version and model. Scored summaries are committed; raw transcripts
  are not. The case set grows from 118 to 150: Simplified Chinese, Japanese and German cases, adversarial cases (a tool
  is named but the deliverable belongs to another skill), quick questions and two-turn handoffs, all covered by the
  static check.
- **Saturated-model goodness of fit (T22).** `likelihood_limits.py shape-gof` tests a shape-limit model (with its
  nuisances, constraint terms and `mc_stat`) against the saturated model, with μ fitted or fixed, and calibrates the
  statistic with toys from the fitted model; the χ² reference is reported and labeled approximate. Toy p-values are
  uniform under the null at low counts, where the χ² reference is not.
- **Asymmetric uncertainties (T22).** `skills/hep-statistics/scripts/combine_asymmetric.py` combines measurements with
  asymmetric errors by Barlow's linear-variance or linear-σ likelihoods, and adds several asymmetric uncertainty
  sources on one result by matching cumulants (quadratic or piecewise model, with the central value moved so the mean
  is kept). Closure against the exact pooled likelihood of lifetime measurements and against a Monte Carlo sum.
- **Two-POI contours (T22).** `likelihood_limits.py contour` fits two signal strengths (bins with `s1` and `s2`, the
  shape-limit nuisances and `mc_stat`) and traces the profile-likelihood contours at the chi-square 2-dof levels along
  rays from the best fit, with the Hessian covariance. Toys at the true point confirm the Wilks coverage.
- **Toy CLs for shape-limit (T22).** `likelihood_limits.py shape-limit --cls-toys N` computes CLs from seeded toys on
  a grid of signal strengths (common random numbers across the grid; nuisances profiled on the data at each μ for
  CLs+b and at μ = 0 for CLb, auxiliary measurements redrawn) and gives the observed and the expected median and
  1/2-sigma limits from the same toys. It reproduces the exact Poisson CLs limit for one bin.
- **MC statistics in limits (T22).** A bin of `likelihood_limits.py multibin-limit` or `shape-limit` may give
  `mc_stat`, the MC-statistics uncertainty of its background. It enters as a Barlow-Beeston-lite factor (as
  HistFactory `staterror`): a Gaussian-constrained multiplier per bin, profiled in closed form, redrawn in toys. In a
  coverage study with 20% MC uncertainty per bin it brings the coverage back to nominal, where ignoring it under-covers.
- **Smooth nuisance interpolation (T22).** `shape-limit` shape nuisances accept `"interpolation": "code4p"` (polynomial
  inside |θ| < 1, linear outside, no kink at 0), and normalization nuisances accept asymmetric `hi`/`lo` factors with
  code4 (default), code1 or code0 interpolation, as in HistFactory and pyhf. The default shape interpolation stays the
  piecewise-linear code0, so existing inputs give the same results. Checked against pyhf 0.7.6.
- **Expected-limit bands (T22).** `likelihood_limits.py multibin-limit` and `shape-limit` now give the asymptotic CLs
  limit and the median and 1/2-sigma expected limits under background only, for CLs and for CLs+b, from the Asimov data
  set (Cowan, Cranmer, Gross and Vitells 2011), with σ taken at each band's own signal strength and the q̃ form of the
  CLs+b bands below the median. Checked against the closed form for one bin and against background-only toys.
- **Barlow-Beeston fits with empty MC bins (T22).** A bin where a template has no MC count no longer makes the
  Barlow-Beeston likelihood infinite: the template's true content there stays a nuisance, observed as zero, and takes a
  share of the data when the Barlow and Beeston (1993) special case applies (unweighted and weighted fits; an empty bin
  of a weighted template uses the template's mean weight scale). Only the naive fit can now be infeasible; the result's
  status follows the Barlow-Beeston fit and a failed naive comparison is reported in `naive_fit_failed`. The toy
  studies score each fit on its own successful toys instead of dropping a toy when either fit fails.
- **Environments and reproducibility (T23).** `skills/hep-computing/scripts/environment_manifest.py` records the
  environment of a run as the `environment` object and `tools` list of a `computational-run` artifact (Python,
  platform, whether it comes from an LCG view, a container, conda or a venv, package versions, a fixed list of
  variables such as `LCG_VERSION` and `BINARY_TAG`, never other variables, and the git commit and dirty state), and
  `check` lists every drift against a saved manifest. A new `adapters/environments` (status `documented`) holds an LCG
  view setup template and an Apptainer definition built on `requirements-ci.lock`; the new reference
  `environments-and-containers.md` says which route pins what and what to record.
- **Recasting toolchain templates (T20).** A new `adapters/recasting` (status `documented`: none of the tools is
  installed where it was written) holds starting templates for a MadGraph5_aMC@NLO process and launch card, a Rivet
  analysis with its metadata, a Delphes efficiency-module override, a SModelS parameters file and a MadAnalysis 5 recast
  script. `skills/hep-theory/references/recasting-toolchain.md` says which route fits which search, what every recast
  records, and the cutflow and limit checks a template must pass before its status is raised. The packaging scan now
  reads every shipped text format, including these.
- **Columnar analysis starting points (T24).** `adapters/root-uproot/assets/coffea_dijet_processor.py` is a coffea
  processor template (jet selection, signed generator weights, leading-pair mass and its weighted histogram) and
  `root_to_parquet.py` converts a TTree to Parquet in bounded steps, keeping jagged branches, with a manifest of
  checksums and entry counts that must add up. Both are tested on the synthetic NanoAOD-like file from
  `make_synthetic_nanoaod.py`: the processor reproduces the generator's independently computed answers for any chunk
  size, and every entry is written once. A `columnar` extra and an optional CI job cover them.
- **HEPData export (T21).** `adapters/hepdata/assets/hepdata_export.py` writes a dataset-record or a binned prediction
  as a HEPData submission: `submission.yaml`, the table (bins, values, qualifiers from the observable, each uncertainty
  component as a labelled symmetric or asymmetric error) and, when the artifact has one, its covariance table. The
  status label is kept in the submission comment, each description and a `phrases` keyword. A plain standard-library
  writer is the default; `--engine hepdata_lib` uses hepdata_lib. hepdata-validator 0.3.6 accepts both, and
  `hepdata_record.py` reads the export back with the same values and covariance. A new `hepdata` extra and an optional
  CI job run the validator.
- **Systematics table for papers (T26).** `skills/hep-analysis/scripts/systematics_table_tex.py` renders the
  systematics registry (the `assets/systematics.csv` format, plus any impact columns) as a booktabs LaTeX table. It
  refuses a table without a status (`--status` or a per-row `status` column), names synthetic, asimov, preliminary or
  unvalidated content in the caption, records every status in a comment, and escapes LaTeX; tested by compiling the
  output with pdflatex.
- **Missing skill handoffs (T25).** The Handoffs tables gain hep-statistics → physics-ml (simulation-based
  inference, neural likelihoods), physics-ml → detector-response (fast-simulation validation) and → research-
  communication, research-communication → hep-analysis, detector-response and hep-computing, and detector-response and
  hep-computing → research-communication. To stay within the 8,192-byte budget, a few words of existing handoff rows and
  one routing example in `detector-response` and `hep-statistics` were shortened; routing (static), ownership and
  entry-point checks pass.
- **Documentation brought up to date (T27).** The capability matrix header names 0.3.0; `VALIDATION.md` no longer
  points at the removed `DECISIONS.md` as a current file; `docs/maintenance.md` no longer lists the traceability check
  removed in 0.3.0; the entry-point sizes in `docs/architecture.md` and `docs/architecture-review.md` are remeasured
  (5,602–8,185 bytes, descriptions 765–990 characters, about 2,205 always-on tokens); routing results name the case
  set they used (48, 62, or the current 118 cases); the README says `ams02-research` is listed, access-restricted, in
  both marketplace manifests. The AMS example artifacts now record profile `experiment:ams-02` 2.0.0, as shipped in
  0.3.0 (they still said 1.0.0).
- **Feldman-Cousins upper ends now follow the published construction (sci-fix).** `poisson_diagnostics.py
  fc-interval` forces the upper end to be non-increasing in the background, as Feldman and Cousins (1998, Sec. IV.B)
  did for their tables. It now reproduces every `n0 = 0..10`, `b = 0..5` entry of their Tables IV (90%) and VI (95%)
  within 0.01; before, it returned the plain construction, for example 1.08 instead of 1.26 at `n0 = 0`, `b = 2`, 90%,
  and the unit test's reference value was the plain one. `--plain-construction` (`monotone=False`) keeps the old
  interval; the output records `construction`, `upper_plain` and the searched background range. The
  `--sigma-b` (marginalized) interval is unchanged and labelled plain.
- **Exact Poisson p-values no longer underflow (sci-fix).** `likelihood_limits.py profile-significance` and
  `statistical_toys.py boundary` computed `P(N >= n | b)` as `1 - P(N <= n - 1 | b)`, which returned 0 below about
  1e-16 (n = 60, b = 5 gave 0 instead of 7.65e-43). The tail is now summed directly (`poisson_sf`,
  `log_poisson_sf` in `poisson_diagnostics.py`), and both outputs add `log_p_value_exact_poisson` and
  `significance_exact_poisson_z`, computed from the log p-value so they stay finite beyond the smallest double.
  The Garwood lower end uses the same tail.
- **Covariance matrices are no longer repaired silently (sci-fix).** A new private `core/stats/_linalg.py` holds the
  one Cholesky factorization used by `statistical_toys.py`, `unfolding_diagnostics.py` and `likelihood_limits.py`.
  It works on the matrix scaled to a unit diagonal, so its verdict does not depend on units, and it never adds jitter
  quietly. Before, `ratio-measured`, `ratio-cov` and the constant-ratio fit added an absolute jitter of 1e-10 up to
  1.0 until the factorization succeeded: a covariance with correlation 2 gave chi2 = 9e13 and no error, and
  `response-measured` added 1e-14 to every variance. Now a matrix with a pivot below -1e-10 (relative) raises an
  error that names it; a fit refuses a singular matrix; and sampling accepts a semi-definite matrix and reports the
  shift in `regularization` (`response_covariance_check` for `response-measured`, which only checks). The unit test
  of a correlated ratio covariance used an indefinite matrix (smallest correlation eigenvalue -0.05) and now uses a
  valid one.
- **Poisson limits and intervals are no longer clipped at 500 (sci-fix).** `upper-limit` and `interval` searched for
  their root in [0, 500] and returned 500 when it lay beyond (`central_interval(490)` gave an upper end of 500.0
  instead of 513.15, `upper_limit(495, 0)` 500 instead of 533.19). The search range now follows the count, and a root
  that cannot be bracketed below the mean limit is reported `failed` (exit 1), never as the range end. One mean
  limit, 1e5, now holds in `poisson_diagnostics.py`, `likelihood_limits.py` and `statistical_toys.py` (it was 500,
  500 and 1e5), from a new private `core/stats/_poisson.py` whose distribution, tail and quantile are summed in log
  space and stay accurate to that limit (checked against SciPy and decimal arithmetic). `fc-interval` keeps a
  separate, stated limit of 500 on the total mean, since it scans a fine grid.
- **Malformed input gives findings, not tracebacks (sci-fix).** The comparison gate sorted structured cuts with
  `null` (open) bounds by comparing `None` with numbers, and read an explicit `"phase_space": null` or
  `"normalization": null` as an object; both raised on schema-valid input. `validate_artifact` raised "unhashable
  type" when `artifact_type` was a list or an object. The evidence ledger raised on a non-object record, a string
  `year`, a string `data_taking_period`, list-valued ids and a dated source without an `id`. Now the gate CLI goes
  through a new `check()` that refuses an artifact whose fields have the wrong JSON type, or a plan that is not an
  object (`"status": "refused"`, exit 2, findings with a field path and a code), and a malformed plan entry is a
  mismatch of kind `malformed` that is never applied. The ledger reports `source.bad_field_type` and
  `claim.bad_field_type` at `<id>.<field>` and checks the rest of the record. A seeded mutation fuzz (30,000
  mutations of the valid artifact fixtures, gate plans and the shipped ledgers) raises nothing. The ledger's
  `claim.no_limitations` warning is removed: it could fire only when `scope.text` was missing, which is already an
  error. The shipped ledgers give the same findings as before.
- **Blinding scanner: fewer false alarms, no silent passes (sci-fix).** A sealed low count such as 0 or 3 matched
  every "0" or "3" in a log, including `run_3`, `v3.0.1`, `3rd` and dates (8 hits on one unrelated line); a sealed
  value with fewer than 3 significant digits now matches only a standalone number, and such hits are marked
  `weak`. Logs were read as UTF-8 with replacement characters, so a UTF-16 log containing a sealed value passed;
  text is now decoded from its byte-order mark, a UTF-16 byte pattern, UTF-8 or Latin-1, and a file that cannot be
  decoded is `incomplete`. `check_figure` also inspects `fill_between` and other filled areas, `hist2d` and
  `pcolormesh` meshes and `imshow` images, and, given the sealed numbers (`check_figure(fig, region, sealed)`), text
  artists, titles and figure texts; a "blinded" label inside the region is not a leak. What it still cannot see
  (tick labels, legends, colorbars, values carried only by colors, transformed values) is stated in the module.
- **Dependencies, lint and type checks (T18).** A `pyproject.toml` declares the Python dependencies as extras (`core`,
  `pyhf`, `root-uproot`, `torch`, `diagrams`, `test`, `lint`; the plugin itself is not an installable package) and
  configures ruff and mypy for `core/` and `contracts/`, which both pass. `requirements-ci.lock` pins the `core` and
  `test` extras at the newest versions that still install on Python 3.11 (`requirements-ci-constraints.txt` says
  why), checked to install on 3.11, 3.12 and 3.13. `.pre-commit-config.yaml` runs the path allowlist and ruff on
  commit and the fast test tier on push; the repository's git hooks call it when `pre-commit` is installed.
  `docs/maintenance.md` records the plan to trim `detector-response` and `hep-statistics` (8,185 and 8,138 of 8,192
  bytes) by at least 10%.
- **Continuous integration for the tests (T13).** A new workflow `tests.yml` runs the unit tests, profile suites and
  static checks on Python 3.11, 3.12 and 3.13 with the pinned set, and ruff and mypy, on every push and pull request.
  Optional jobs repeat the unit tests with pyhf, uproot and awkward, PyTorch (CPU) or ROOT (container) installed and
  do not block a merge yet; a weekly run uses the latest releases and the slow tier. Actions are pinned to commit SHAs.
- **Faster covariance and response validation (T17).** The validators' eigenvalue step used pure-Python Jacobi
  rotations, cubic in the matrix size (1.6 s at n = 120 here, 6.9 s in the review's container). They now use
  `numpy.linalg.eigh` when NumPy is installed (0.011 s at n = 120) and keep the rotations otherwise, so the checks stay
  standard-library only; `HEP_STATS_PURE_PYTHON=1` forces the rotations, and the report records `eigen_solver`. The
  two solvers agree to 1e-12 relative; a slow-tier benchmark (`tests/core/test_benchmarks.py`) holds the time budgets.
- **One owner for each numerical helper (T16).** Two Jacobi eigensolvers, the Gauss-Jordan solve, the Cholesky solve,
  bisection, the golden-section minimizers and the matrix products now live once in `core/stats/_linalg.py`; the
  number, seed and toy-count checks in a new `core/stats/_validate.py` (each takes the caller's error class); the
  chunked Poisson sampler joins the others in `_poisson.py`. The modules keep thin aliases, numbers are unchanged
  (the examples reproduce bit for bit), and the helpers now say when they did not do their job: the eigensolver
  reports non-convergence (a warning in the covariance and response validators, an error in TSVD unfolding), a
  bisection whose interval does not bracket the limit is refused instead of returning the interval's end, and a
  singular matrix in a profile fit raises `LikelihoodError` (it raised the unfolding module's `ToyError`, which the
  `likelihood_limits.py` command line did not catch).
- **Batch campaigns survive interruptions and concurrent commands (sci-fix, T15).** `campaign.submit` called the
  scheduler before saving its attempts, so a kill in between left jobs running that the campaign did not know about,
  and a second submit could send them again; submission IDs came from a count with no lock. Now every command that
  changes a campaign holds a lock on `<campaign_dir>/.lock` (a second one is refused with `campaign.locked`), and
  `submit` saves its attempts as `submitting` before the scheduler call and confirms them after. An interrupted
  submission blocks further submits until a person runs `batch_campaign.py confirm` with the job IDs the scheduler
  lists or `abandon` with a reason; a refused submission is recorded as `not-submitted`. The default merge no longer
  concatenates string results (it reports `merge.combine_failed`; pass a combine function), and `engine.merge`
  refuses non-finite chunk results and a non-finite merged value (`merge.non_finite`).
- **The test suite is bounded and tiered (T14).** Every subprocess call in the tests and tools has a timeout
  (`tests/tools/test_subprocess_timeouts.py` keeps it so). `check_diagram_sources.py` fails a block whose
  renderer does not finish within `HEP_RENDER_TIMEOUT` (default 60 s) and stops calling Mermaid's `mmdc` after one
  timeout, so a host where Chromium cannot start no longer hangs the suite. `run_all_checks.py` runs each test
  module in its own process with a time limit (`--module-timeout`, default 600 s; `--jobs` for parallel modules) and
  records every module's duration and the modules over 60 s. The full theory-comparison example test (70 to 350 s)
  moved to the slow tier (`HEP_SLOW_TESTS=1`).
- **Every script behaves as a command-line tool (T12).** `tests/skills/test_cli_robustness.py` runs all 64 scripts
  under `skills/*/scripts/` and `adapters/*/assets/` with `python3 -I`: `--help` must exit 0 without a traceback, and
  a missing input file must give a short error (or a JSON error report) with a non-zero exit. A table names each
  script's input arguments or why it reads none, so a new script must be added. Fixed: tracebacks on a missing file
  in 15 scripts (`eft_truncation.py`, `event_weights.py`, `pdf_uncertainty.py`, `check_example_diversity.py`,
  `check_diagram_sources.py`, the four ROOT-file helpers, `check_systematic_variations.py`, `inspect_checkpoint.py`,
  `unbinned_fit.py`, `uproot_awkward_analysis.py`, `reproduce_published_likelihood.py`, `hepdata_record.py`); sibling
  imports that failed under `-I` in `cosmic_ray_flux.py` and `orbit_averaged_geomagnetic_cutoff.py`; and module-level
  imports of pyhf (`reproduce_published_likelihood.py`) and uproot/awkward/PyYAML (`uproot_awkward_analysis.py`)
  that broke `--help`; they now name the package to install when the script runs.
- **Tests for public functions no test reached (T11).** Direct tests for `scan_file`, `load_project_blinding`,
  `clip_demo`, `campaign.chunk_status`, `load_ledger`, `render_tables`, the contract helpers (`check_conventions`,
  `check_finite`, `check_binned`, `check_observable`, `load_schema`, `side_from_artifact`, `find_cycles`,
  `check_profile_dir`, `declared_namespaces`, `namespace_of`) and round trips of every kinematic conversion. New CLI
  tests for `check_surrogate_domain.py`, which printed a traceback for a non-list `features` field and now reports
  it as a JSON error with exit 2. `counting_reference.py` has its own test file (its flat-prior bound at b = 0 checked
  against PDG Table 40.3, its tail against `core/stats`); the `audit_histograms.py` tests moved to hep-computing;
  `examples/published-comparison/make_record.py` is checked to reproduce its committed record.
- **Edge cases in every public `core/stats` entry point (T10).** `tests/core/test_stats_edge_cases.py` feeds NaN,
  +inf and -inf to each numeric argument of 20 scalar entry points and to numeric leaves of 9 document entry points,
  plus empty lists and empty documents; each must raise its module's named error (the two validators must fail
  instead), from a baseline that is checked to be valid. It also covers p-values far below 1e-10, the mean limit and
  zero or low counts in blinded bins. Defects it found, now fixed: `chi2_sf` returned 1.0 for a NaN or infinite
  chi2 or ndf (an infinite chi2 now gives 0, the rest raise); a bin count of inf or NaN in `multibin-limit` and
  `shape-limit` raised `OverflowError` or a bare `ValueError`; `z_from_log_p(nan)` returned NaN.
- **Schema mutation fuzzing and a keyword meta-test (T09).** `tests/contracts/test_robustness.py` mutates every node
  of every valid artifact fixture, a full gate plan and a ledger record four ways (null, type swap, list wrap,
  deletion) in the fast tier, and runs 10,000 seeded random multi-mutations through the validator, the gate and the
  ledger in the slow tier; none raises. `tests/contracts/test_schema_keywords.py` checks that every keyword in
  `contracts/schemas/` is one `contracts/schema.py` implements (`SUPPORTED_KEYWORDS`) or reads as an annotation, so a
  schema cannot promise a check (for example `oneOf` or `maxItems`) that never runs, and that every `$ref` resolves.
- **Property-based tests (T08).** `tests/core/test_properties.py` (with `hypothesis`, a test-only dependency in the
  new `requirements-test.txt`; skipped without it) checks that upper limits are non-decreasing in n and
  non-increasing in b, that intervals are nested in the confidence level, that covariance tools give the same
  verdict at 1e-12 and 1e12 scale, that a GLS fit does not depend on input order, that a partitioned merge does not
  depend on chunking or finish order, and that validators never raise on arbitrary JSON. That last property found
  that `validate_covariance` and `validate_response` raised on a document that was not an object, a non-list
  `labels` or `closure`, and non-numeric `tolerances`; they now report `document.malformed`,
  `tolerances.malformed` and the existing shape codes.
- **Published-table tests (T07).** `tests/core/test_published_tables.py` checks Feldman-Cousins Tables IV and VI,
  PDG 2024 Tables 40.3 (one-sided Poisson limits, the Garwood ends) and 40.4 (unified intervals), each transcribed by
  script with its source, and Li & Ma eq. 17 against an independent transcription (the paper prints no table).

## 0.3.0 (2026-10-07): first public release

The plugin is published under the Apache License 2.0 (`LICENSE` at the repository root and inside the plugin folder,
`license` in both host manifests). This release restructures what the plugin ships; the seven skills, `core/`,
`contracts/` and the adapters are otherwise unchanged in behavior.

- **Access-controlled AMS-02 content moved to a companion plugin.** `experiment:ams-02` (now 2.0.0) keeps the public
  evidence ledger (60 sources, 184 claims), the domain modules, the analysis-spec audit and the paper-manifest and
  CRDB helpers. The user-supplied Offline software modules, the EOS production catalogue, the ntuple-producer kit, the
  generated catalogs and their index, the environment checker and their tests are no longer in this plugin or its
  repository. They are provided to authorized members by the separate, access-restricted plugin `ams02-research`
  (profile `experiment:ams-02-private` 1.0.0, which depends on `experiment:ams-02`), listed in the same marketplace
  `hep-research-dev` for Claude Code and Codex. The public profile's `index.md`, `README.md`, working rules and
  `profile.json` describe only what they hold and name the companion plugin for the rest.
- **Companion-plugin mechanism.** The shared context-resolution stanza (item 3) says how a bound profile that is in
  neither the registry nor `local_profile_paths` is found: load the installed `<plugin>:profile` skill that names it
  and use the folder it gives as a local profile; with no such plugin installed, say the profile is unavailable and
  never answer its topics from memory. The stanza was rewritten to stay within the 8 KiB SKILL.md budget.
  `contracts/project.py` gains `--local DIR` to validate such a profile with the project; `docs/profile-authoring.md`
  gains a "Companion plugin" section; `tools/check_host_manifests.py` also requires the two marketplace files to list
  the same plugins.
- **Contracts 2.0.0.** The optional old-ledger identifier field is removed from `evidence_source.json` and
  `evidence_claim.json`; the ams02 ledger no longer carries it. Shipped profiles declare `contracts >=2.0,<3.0`; example outputs record the new
  versions.
- **Pre-release development records removed.** Migration guides and maps, the traceability, ledger-preservation and
  principles-coverage checks with their fixtures, the legacy analysis-spec converter and four task examples whose
  subject was the earlier development repository are gone; the remaining references, examples and tests cite this
  plugin's own files. `docs/reference-inventory.*` is regenerated. Nothing in the plugin refers to work orders or run
  logs outside it.
- **Packaging guard extended.** `tools/check_packaging.py` also rejects restricted-site facts (EOS, AFS and AMS CVMFS
  paths, lxplus node names, home folders, local hostnames, AMS Offline identifiers) and traces of the earlier
  development repository. The repository adds `.githooks/` (path allowlist on commit and push), the `guard`
  workflow (allowlist over the whole history plus a gitleaks scan) and `.gitleaks.toml` with the known false
  positives (DOIs, checksum tables, article keys).
- **Documentation.** `CHANGELOG.md` and `VALIDATION.md` restart at this release; `README.md` (plugin and repository)
  carry the install commands, the companion-plugin section, the license and the post-split package size;
  `docs/capability-matrix.md` describes the public profile only.

Earlier versions (0.1.0 to 0.2.6, 2026-10-02 to 2026-10-07) were development releases distributed from a private
repository; their notes are not part of the public record.
