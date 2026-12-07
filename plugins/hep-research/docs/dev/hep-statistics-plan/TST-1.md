# TST-1 Multivariate/unbinned GoF and two-sample tests

- Spec: Part B §6.3 TST-1 (phase 2, order 2.3; depends on INF-2)
- Branch / FORK: hepstats/tst-1 / fa7345440
- Status: in progress (waiting for jobs)

## Current state check
- Search commands: `rg -n -il 'two.sample|two_sample|energy.distance|energy_distance|maximum mean discrepancy|\bMMD\b|anderson|kolmogorov|ks_2samp|kstest|lilliefors|kruskal'`
  over skills/, core/, adapters/, contracts/, tools/, examples/ (docs/dev, CHANGELOG, VALIDATION read, not edited);
  `rg -n 'permutation_test|permutation_p_value' core skills`; `rg -n 'unbinned' skills/hep-statistics/scripts/split_consistency.py`.
- Existing implementations found:
  - `skills/hep-ml/scripts/domain_shift_report.py:69-118`: `kolmogorov_sf`, `n_eff`, weighted `ks_test` (asymptotic
    Kolmogorov p with n_eff, Stephens' correction), `wasserstein`, `binned_chi2`, and a grouped-CV logistic classifier
    test; all asymptotic, no permutation calibration; hep-ml owns it.
  - `core/stats/resample.py:341` `permutation_test` (INF-2): scalar statistics (mean, median) of two 1D samples; exact
    enumeration up to 200000 arrangements, else (1 + k)/(B + 1). Not a multivariate or weighted statistic.
  - `skills/hep-statistics/scripts/sweighted_fit.py:139`: Kruskal-Wallis (`scipy.stats.kruskal`) as an independence
    check of an sWeighted fit; `inference-recipes.md:147`: a KS uniformity test of calibrated p-values (text).
  - KS with fixed parameters used as checks: `modulation_series_fit.py:2707` (pulls vs N(0,1)),
    `examples/modulation-series-fit/closure.py:162`, `adapters/acts-tracking/assets/fixture_tools/check_t07_generator.py`.
  - `split_consistency.py`: Gaussian vectors with covariances only (generalized chi2, pairwise Sidak, Gaussian toys).
  - No energy, MMD, kNN, k-sample AD or weighted two-sample tool on the statistics side; no Lilliefors handling.
- Differences from the spec's "Current state": none material. Sharing with hep-ml: `tools/check_layering.py` forbids
  importing another skill's script, and moving hep-ml's functions is beyond Q4 (appends and links only); as in INF-2
  the implementations live in `core/stats` (importable by hep-ml later) and hep-ml's reference gets a link (Q4).

## Scope
(a) As specified. Deliverables: `two_sample.py` (energy, kNN, MMD, Anderson-Darling, 1D KS; permutation-calibrated
p-values (1 + #{T_b >= T_obs})/(B + 1); weighted events); an unbinned mode of `split_consistency.py`; the "Goodness of
fit" section of `inference-recipes.md` extended, with the two-sample part split out into `references/two-sample.md`
(Appendix B: "split out if too long"). Additions within the correctness conditions: a centered bootstrap for samples
with different weight distributions (spec: "calibrate under the null of equal weighted distributions with a bootstrap
or toy construction and declare it"), and one-sample GoF operations so that the Lilliefors route exists. Negative
weights are rejected (spec option `reject`). No schema, vocabulary, contracts-version or CORE_VERSION change (a new
1.2.0 tool-contract instance only). hep-ml: one appended paragraph with a link (Q4 pre-approved); no hep-ml code
change. The default behaviour of `split_consistency.py` (`--mode gaussian`) is unchanged (new option only, Q6).

## Design
Files:
- `core/stats/distribution_tests.py` (new helper, no CLI; NumPy, SciPy for family CDFs): `Pooled` (k samples, weights,
  pooled-std scaling), `Statistic` (energy, mmd, knn, ad, ks as functions of per-sample mass vectors), 
  `permutation_null`, `bootstrap_null` (centered), `gof_statistic`, `fit_family`, `family_cdf`, `draw_family`,
  `kolmogorov_p` (scipy.stats.kstwo), `parametric_bootstrap`.
  - energy: sum_{i<j} (n_i n_j / N) (m_i - m_j)^T (-D) (m_i - m_j); for k = 2 the weighted energy distance (equals
    scipy.stats.energy_distance squared). mmd: the same with the Gaussian kernel, width = median pooled distance
    (label-free) or fixed. knn: Schilling's statistic, event weight (n_i/N) w_e / W_i. ad: sum_i n_i sum_t (F_i - H)^2
    h_t / (H (1 - H)), H = sum_i (n_i/N) F_i (Scholz-Stephens A2_kN / Pettitt when unweighted, no ties). ks: max over
    pairs of sup |F_i - F_j|.
  - Permutation: labels permuted with the (x, w) pairs. Centered bootstrap: (x, w) pairs resampled within each
    sample, statistic of m_i* - m_i (ad: H and its jumps fixed at the observed ones); keeps the weight distribution and
    its dependence on x (the case the spec names: data versus weighted MC). Ties count as exceedances (relative 1e-12).
- `skills/hep-statistics/scripts/two_sample.py` (new): operations `permutation`, `bootstrap`, `gof-reference`,
  `gof-parametric-bootstrap`; options `--input --statistic --resamples (999) --seed --scale (pooled-std) --bandwidth
  (median) --neighbours (5) --applicability --allow-outside-validated-range`; `execute()` importable.
- `split_consistency.py --mode unbinned` (options `--statistic --calibration --resamples --scale --applicability`):
  converts the splits to a `two_sample.py` input, runs `execute()`, carries its ledger; verdict with `--alpha`.
- `contracts/tool_contracts/two_sample.json` (1.2.0) and the regenerated `core/stats/applicability_table.json`.
- Docs: `references/two-sample.md` (new; reachable from the hub `core-stats-commands.md`, section 18, and from
  `inference-recipes.md` and `skill-scripts.md`), `inference-recipes.md` (GoF bullet appended), `skill-scripts.md`
  (line before the last bullet), `core-stats-commands.md` (Contents 18, section, caps row), hep-statistics README
  (twenty references, script line), hep-ml `robustness-and-distribution-shift.md` (appended link, Q4),
  `docs/capability-matrix.md` (capability row, four applicability rows), `docs/capability-map.json` (TST-1 in
  `split-consistency`), generated capability map, reference inventory, `tools/skill_scripts.json`, CHANGELOG.
- Registries: `MISSING_FILE_ARGS` (test_cli_robustness), `HELPERS` (test_core_stats_guide), `NO_CLI`
  (test_cli_input_fuzz), `core/OWNERS.json` `modules.stats.files`, `LATER_CONTRACTS` (appended line).

Applicability conditions (tool contract; ledger items with these names):

| Operation | Conditions (on_fail) |
|---|---|
| permutation | `non-negative-weights` (reject), `weight-exchangeability` (route to bootstrap; holds for unweighted samples, weights constant within each sample, or the declaration `joint-exchangeable`), `exchangeable-under-null` (declared; warn), `reference-not-fitted` (declared; warn), `enough-resamples` B >= 999 [Proposal] (warn) |
| bootstrap | `non-negative-weights` (reject), `mass-statistic` (refuse knn), `independent-events` (declared; warn), `validated-sample-size` min n_eff >= 100 (warn; from the study design), `reference-not-fitted` (warn), `enough-resamples` (warn) |
| gof-reference | `reference-distribution-known` (ks only; route to gof-parametric-bootstrap), `parameters-independent-of-sample` (route to gof-parametric-bootstrap: Lilliefors), `no-ties` (warn), `independent-events` (warn) |
| gof-parametric-bootstrap | `independent-events` (warn), `enough-resamples` (warn) |

Shared conditions: davies, ensemble-consistency, flip-flopping do not apply (reasons in the contract). Caps:
resamples <= 100000 (partitioning, not overridable); pooled events <= 5000 for energy, mmd, knn and <= 100000 for ad,
ks and GoF (overridable, `outside-validated-range`). Bandwidth: median heuristic of the pooled sample or a fixed
number; no label-dependent choice is offered (spec condition 2). Ledger items: one per condition that applied; no new
ledger action or vocabulary value.

Test plan (`tests/skills/hep_statistics/test_two_sample.py`, fast tier): oracles (energy vs SciPy's energy_distance,
KS vs ks_2samp, AD vs Pettitt's formula, MMD and kNN vs loops, one-sample KS and exact p vs kstest, one-sample AD vs
its sum, permutation KS p vs exact ks_2samp within 4 MC errors); the Lilliefors negative test (criterion in the
module docstring, fixed before the first run); negative benchmarks (rejected inputs, routes, refusals, caps, unknown
override, missing declaration); metamorphic tests (event order, sample order, per-sample weight factor, translation,
label-free bandwidth, same seed same p, zero centered masses); ledger propagation to `result_artifact.py` and the
publication gate; contract equals table; `split_consistency.py --mode unbinned` (three splits, verdicts, inputs,
gaussian default unchanged).

Tiers (A9.6; login-node micro-benchmark, 2026-12-07, single BLAS thread): uniformity study about 0.75 CPU-s per toy
index (28 configurations, B = 999) -> 10000 toys about 2.1 CPU-hours; power study about 1.3 CPU-s per toy index (69
configurations) -> 1000 toys about 0.4 CPU-hours. Both are studies (Slurm), not committed tests. The study script pins
the BLAS threads to one (an unpinned run used about 35 CPU-s per toy index in thread contention).

Exploration before the preregistration (login node, recorded here because it informed the bootstrap validated range;
no study numbers): centered bootstrap, 1D, an unweighted N(0,1) sample against x ~ N(0, 1.5^2) weighted to N(0,1), B =
199, rejection rate at alpha = 0.05 (400 toys; 600 at n = 200; 800 at n >= 500): n = 30: energy 0.068, ks 0.093, ad
0.068, mmd 0.063; n = 50: 0.048, 0.068, 0.068, 0.063; n = 100: 0.043, 0.050, 0.050, 0.038; n = 200: 0.052, 0.060,
0.062, 0.050; n = 500 (ks, ad): 0.045, 0.030; n = 1000: 0.051, 0.059; 3D n = 50: energy 0.048, mmd 0.043; 3D n = 100:
0.035, 0.043. So the bootstrap is tested at 200 against 200 events (1D and 3D) and recorded at 50 against 50.

Preregistered studies (committed before the first request; `docs/dev/hep-statistics-plan/studies/TST-1/`):
- `uniformity.prereg.json` (script `uniformity.py`): 23 tested configurations plus one negative control (permutation
  P1 1D 50/80 all five statistics, P2 3D 60/90 energy/mmd/knn, P3 weighted joint-exchangeable 80/80 energy/ks, P4
  three samples 40/50/60 energy/ad; bootstrap B1 1D 200/200 data vs weighted MC energy/mmd/ks/ad, B2 3D 200/200
  energy/mmd; parametric bootstrap with fitted Gaussian and exponential parameters, KS and AD, n = 50; exact Kolmogorov
  reference with fixed parameters; negative control: the Kolmogorov p-value with fitted parameters), recorded B3 1D
  50/50; levels 0.01, 0.05, 0.10; m = 72; z = z_{1-0.05/72} = 3.197; N = 10000 per configuration; two-sided for
  continuous statistics, one-sided for ks, ad, knn; seed 20261207; chunks of 200.
- `power.prereg.json` (script `power.py`, the same code): 69 recorded configurations (1D location shifts 0 to 0.5 and
  scale factors 1.1 to 1.5 for all five statistics; 3D shifts and a correlation deformation with unchanged marginals
  for energy/mmd/knn; weighted shifts under the bootstrap for energy/ks), levels 0.01 and 0.05, N = 1000, seed
  20261208, chunks of 50.
- Additivity: two partial runs (items 0-2, 2-4) sum to the one-run counts (items 0-4); the same items give identical
  counts with and without the BLAS-thread pin (login node).

## Verification
- Baseline: campaigns static-fork and units-fork at FORK fa7345440 (pending; Batch runs). `packaging_scan` fails at
  FORK because VALIDATION.md is over 2 MiB: a known integration-wide condition (FIX-VALIDATION-VOLUMES splits the
  file); recorded as known in the comparisons.
- Tests (login node, S3 Python 3.13, NumPy 2.4.6, SciPy 1.17.1): `tests.skills.hep_statistics.test_two_sample` 27
  tests OK, about 3.4 s.
- Full checks: static-head and units-head campaigns at 0168606b7 (pending; Batch runs). Login-node step-7 checks at
  the working tree of 0168606b7: `check_wiring --since FORK` pass (after the README helper count 48 -> 49);
  `check_routing_static` ok; `measure_entrypoints --no-cli` ok; `skill_scripts --check` up to date;
  `reference_inventory --check` pass; `capability_map --check` ok; `build_applicability_table --check` not stale;
  `contracts/tool_contract.py two_sample.json` pass; `tests.skills.test_routing_tables` OK; `check_naming --base
  BASE_COMMIT` no new findings (five test names renamed: no abbreviations `knn`, `ad`, `mmd`, `sps`); CHANGELOG.md and
  VALIDATION.md diffs append-only. Registry modules: `test_core_stats_guide` dependency marker fixed (two_sample.py
  imports NumPy/SciPy lazily, so no marker); `test_cli_input_fuzz` gets a per-script fill (`--statistic ks` for
  two_sample.py, since the shared `mean` is not one of its choices); both rerun on the new scripts OK.
- Studies: uniformity (10000 toys, 50 chunks of 200) and power (1000 toys, 20 chunks of 50) pilots requested;
  additivity of `run` rechecked on two toys at 0168606b7.

## Independent review

## Step 0 default tools

## Test timings and optional modules
- `tests.skills.hep_statistics.test_two_sample`: about 3.4 s (login node). Needs neither pyhf nor ROOT (NumPy and
  SciPy; skips without them).

## Deferred metamorphic tests
None: the package adds its own metamorphic tests (T1 is integrated at FORK).

## Batch runs
| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| TST-1-static-fork-1 | full | fa7345440 | static-fork | requested | | | | | |
| TST-1-static-head-2 | full | 0168606b7 | static-head | requested | | | | | |
| TST-1-units-fork-3 | pilot | fa7345440 | units-fork | requested | | | | | |
| TST-1-units-head-4 | pilot | 0168606b7 | units-head | requested | | | | | |
| TST-1-uniformity-5 | pilot | 0168606b7 | uniformity | requested | | | | | |
| TST-1-power-6 | pilot | 0168606b7 | power | requested | | | | | |

## Open issues
- Coordination (A5, Q4): hep-ml's `robustness-and-distribution-shift.md` gets one appended paragraph linking
  `two-sample.md`; `domain_shift_report.py` is not changed (moving or merging it would be A4).
- Sibling same-line edits at integration: the README reference count ("nineteen" -> "twenty"; other packages adding a
  reference change the same word), `core-stats-commands.md` Contents numbering (18), the last entries of
  `modules.stats.files` in `core/OWNERS.json` and of the `HELPERS`/`NO_CLI` tuples (one item per line), the
  `LATER_CONTRACTS` appended line, `capability-map.json` (`"S6"` gains a comma).
