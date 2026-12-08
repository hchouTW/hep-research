# INF-3 Completing Bayesian support

- Spec: Part B §6.2 INF-3 (phase 2, order 2.4; depends on R1b, R8, R6b; P1; goals G, F, C); §2, §3.5, §3.6, §3.8,
  §5, §7.1; §4 R8 applicability table, Prior row
- Branch / FORK: hepstats/inf-3 / 49eb6d038cd7623857bfc4558c5760ef025bf125 (integration with R1a, R1b, R6b, R8)
- Status: in progress (A4 #10 answered 2026-12-08: option B; steps 3-5 done; step 6 in progress)

## Current state check

- Search commands (worktree `plugins/hep-research`):
  - `grep -rln 'bayes_diagnostics' --include=*.py .` (users: `propagation_fit.py`, `bayes_calibration.py`,
    `pdf_reweighting.py`, `result_artifact.py`, `contracts/validate.py`, `examples/propagation-fit/run.py`, 7 test
    modules)
  - `grep -rni 'emcee\|dynesty\|ultranest\|pymc\|bridge.sampl\|nested.sampl' --include=*.py --include=*.md --include=*.json .`
    (no sampler adapter, no nested sampling, no bridge sampling anywhere; only mentions: `contracts/validate.py`
    `GRADIENT_SAMPLERS_2_6`, `inference-recipes.md` line 207, `extension_points.py` point description)
  - `grep -n 'metropolis\|def run_posterior\|RHAT_MAX\|ESS_MIN' core/simcal/interval.py skills/hep-statistics/scripts/propagation_fit.py`
  - `grep -n 'improper_prior\|propriety_unsupported\|ess_too_low\|diverg\|convergence_mismatch' contracts/validate.py`
  - `grep -n -i 'posterior.predictive\|PPC\|CLs.*bayes\|credible' skills/hep-statistics/references/*.md`
  - `sed -n 160,180p core/stats/extension_points.py` (R8 sampler-optimizer point); `grep -o '"bayes[a-z_]*"'
    core/stats/applicability_table.json` (none)
  - Environment: `python3 -I -c 'import <m>'` for numpy, scipy, emcee, pymc, dynesty, ultranest, arviz, nautilus,
    zeus, blackjax, numpyro, jax, iminuit, pyhf, bilby in the S3 Python (`env.lock`: 3.13.18, NumPy 2.4.6, SciPy
    1.17.1, hypothesis 6.155.7, matplotlib, sympy, mpmath). Present: NumPy, SciPy, hypothesis. **Missing: emcee,
    PyMC, dynesty, UltraNest, ArviZ** and every other sampler package listed.
- Existing implementations found (at FORK):
  - `skills/hep-statistics/scripts/bayes_diagnostics.py` (436 lines): `diagnose` (rank-normalized split R-hat, bulk
    and folded; bulk and tail ESS; quantile MCSE, Vehtari et al. 2021), `converged` = R-hat **<** 1.01 and ESS >=
    100 x chains (`classify`); `reweight` (prior-sensitivity importance reweighting); `demo-sampler` (random-walk
    Metropolis, n ~ Pois(s + b), flat prior), checked against `counting_reference.py` in
    `tests/skills/hep_statistics/test_bayes_diagnostics.py:121` (n = 0, b = 0, 4 x 20,000 draws).
  - `tests/skills/hep_statistics/test_bayes_arviz_oracle.py`: compares with ArviZ 0.23.4 to 1e-9 **only when ArviZ
    0.23.4 is installed**; in the S3 environment that part is skipped (the SciPy IndependentOracle and health checks
    run). capability-matrix row "Bayesian diagnostics against ArviZ 0.23.4" records an E2 run on 2026-10-12.
  - `skills/hep-statistics/scripts/bayes_calibration.py`: `check-quantiles` (draws vs a conjugate posterior within
    4 MCSE) and `sbc` (Talts et al. 2018, fixed Poisson-Gamma model, 1000 reps, L = 99, 20 bins, alpha = 0.01, power
    >= 0.9 against a 0.7-width posterior). SBC exists, but only for its own built-in conjugate sampler, not for an
    arbitrary sampler.
  - Domain samplers: `propagation_fit.py:3782 run_posterior` (random-walk Metropolis, Gaussian proposal
    2.38^2/d x inverse Fisher, box as hard wall, `diagnose` with RHAT_MAX = 1.01, ESS_MIN = 400, line 293; interval
    only when both hold and < MAX_OUTSIDE_FRACTION proposals leave the box); `core/simcal/interval.py:175
    metropolis_posterior` (random-walk Metropolis, diagonal scale, half burn-in, its own non-rank-normalized
    `split_rhat` and a simplified Geyer `bulk_ess`, no tail ESS, no gating, refuses without declared priors).
  - `contracts/validate.py` Bayesian rules: `stats.improper_prior`, `stats.propriety_unsupported`,
    `stats.ess_too_low` (ESS_PER_CHAIN = 100), `stats.chains_missing`, `stats.poi_prior_missing`,
    `stats.divergences_unreported` (divergences under fit_status converged), `stats.low_e_bfmi`,
    `stats.convergence_mismatch`, `stats.paradigm_mislabeled`.
  - R8 (`core/stats/extension_points.py`): point `sampler-optimizer` with built-in `core-newton` (optimizer) only; a
    user sampler implements `sample(logp, x0, n, seed, params) -> draws` and is admitted by `oracle-comparison`
    (standard-normal moments, 4000 draws); point `prior` (built-ins `uniform`, `jeffreys-poisson` improper;
    `prior-normalized` refuse at 1e-3, obligation `prior-sensitivity`).
  - References: `inference-recipes.md` "Bayesian inference" (priors, reference priors, marginalization vs
    profiling, wording, Bayes factors with Bartlett/Cousins) and "Convergence and prior-sensitivity checks" (line 207:
    "No production sampler is shipped"); `statistical-inference-for-physics.md:130` (posterior predictive check);
    `inference-recipes.md:244` and `core-stats-commands.md:629` (flat-prior credible bound is not CLs).
  - Layering (`tools/check_layering.py`): `core/` may import only core, the stdlib and the mandatory environment
    (`MANDATORY = numpy, scipy, matplotlib, sympy, mpmath`). An in-process emcee/dynesty/UltraNest/PyMC call can
    therefore live only in `adapters/<a>/` (the `pyhf-combine` pattern: `adapter.json` with `tools[].status` and
    `tested_versions`), never in `core/stats`.
- Differences from the spec's "Current state":
  - "checked against ArviZ": true only in an environment with ArviZ 0.23.4 (E2, 2026-10-12); in S3 that comparison
    is skipped.
  - SBC already exists (`bayes_calibration.py sbc`), for one fixed conjugate model; INF-3 needs SBC of the general
    sampler (the spec does not mention the existing tool).
  - The existing `diagnose` threshold is R-hat < 1.01 and ESS >= 100 per chain; the INF-3 condition is R-hat <= 1.01
    and bulk and tail ESS >= 400 (absolute). `propagation_fit.py` already uses 1.01 / 400. Changing `diagnose`'s
    default would be a behaviour change (A4 #8); the new engine gets the INF-3 thresholds as applicability conditions
    and `diagnose` keeps its defaults.
  - None of the external samplers named by the spec (emcee, PyMC, dynesty, UltraNest) nor ArviZ is in the S3
    environment: this affects the scope (Open issues 1).

## Scope

(b) narrowed: the diagnostics, prior reweighting, SBC machinery and the R8 sampler point exist; INF-3 adds the
general sampler engine, evidence (nested sampling and bridge sampling), Bayes factors with their refuse rules, the
external-sampler adapters, the four-part tests, two pre-registered studies and the reference text. The two domain
samplers (`propagation_fit.py run_posterior`, `core/simcal/interval.py metropolis_posterior`) keep their code and
outputs: switching them to the general engine would change seeded outputs (A4 #8) for no gain in scope; the general
engine is extracted from their common pattern and the record of each points to it.

The adapter part depends on the answer to Open issues 1 (A4 #10). Steps 6-7 wait for it.

## Design

Design for the recommended option (Open issues 1, option B). Under option A the adapter row changes as stated there.

Files and interfaces:
- `core/stats/mcmc.py` (new, hep-statistics, NumPy imported lazily):
  - the diagnostics moved unchanged from `bayes_diagnostics.py` (`rank_normalize`, `split`, `rhat`, `ess`,
    `diagnose_param`, `classify`, quantile MCSE); `bayes_diagnostics.py` imports and re-exports them under the old
    names, so `diagnose`, its output and the tests (`bd._ess`, `bd.diagnose_param`, ArviZ oracle) are unchanged.
    `core/` cannot import the script, and the engine needs the diagnostics, so they move to core.
  - `metropolis(logp, x0, n, *, chains=4, seed, proposal_cov=None, scale=None, burn=None, adapt=True)`: the general
    multi-chain random-walk Metropolis extracted from the two samplers (dispersed starts as in simcal; Gaussian
    proposal from a covariance with 2.38^2/d scaling as in propagation_fit; `-inf` outside the support as a hard
    wall; proposal covariance adapted only during burn-in, frozen afterwards so the kept chain is a valid Markov
    chain). Returns `Draws(array (chains, draws, d), names, acceptance, settings)`.
  - `posterior(logp_or_model, priors, *, sampler="core-metropolis", ...)`: the engine API used by the CLI and by
    INF-4/INF-5. It takes a model-spec `ModelSpec` (R1b `nll`) or an opaque log-likelihood callable, a prior per
    parameter selected through the R8 `prior` point, and a sampler selected through the R8 `sampler-optimizer`
    point (built-in `core-metropolis` added there, kind sampler; user samplers keep the R8 oracle admission), then
    runs the INF-3 applicability conditions and returns quantiles with MCSE, credible bounds, diagnostics, ledger,
    `extension_components`.
- `core/stats/evidence.py` (new, hep-statistics, NumPy): static nested sampling (Skilling 2006) on the unit
  hypercube of proper priors (constrained draws by a slice/random-walk step from a live point, a declared number of
  steps), ln Z with the error sqrt(H / n_live); bridge sampling (Meng and Wong 1996 iterative estimator with a
  multivariate-normal proposal fitted to half of the posterior draws, error by the relative-MSE approximation of
  Fruehwirth-Schnatter 2004 / Gronau et al. 2017); analytic ln Z of Gaussian test models; `bayes_factor(ev1, ev2,
  priors1, priors2, shared)` with the refuse rule and the prior-range sensitivity.
- `skills/hep-statistics/scripts/bayes_diagnostics.py`: new subcommands (additive, Q6), existing ones unchanged:
  - `posterior --input SPEC.json` (model-spec document or a built-in test model, priors, sampler, quantiles, seed,
    `--applicability`, `--artifact`): general posterior with credible bounds and quantile MCSE.
  - `evidence --input SPEC.json`: nested-sampling ln Z with error, cross-checked by bridge sampling.
  - `bayes-factor --input SPEC.json`: two models; requires the prior-range sensitivity scan.
  - `import --format emcee|arviz-arrays|dynesty-npz|ultranest-dir --input X`: external-sampler outputs to the
    `diagnose`/`evidence` input (adapter row below).
  - `demo-sampler --sampler core-metropolis` (new opt-in flag; the default demo output is unchanged) for the
    acceptance "the demo-sampler check also passes with the general sampler".
- External-sampler adapters (option B): file-format readers in `bayes_diagnostics.py import` and `core/stats/mcmc.py`
  (stdlib/NumPy only): emcee `get_chain()` array saved as `.npy` (steps, walkers, d; walkers treated as chains, with
  the flag that ensemble walkers are not independent chains), PyMC/ArviZ posterior exported as `.npy` per variable
  (chain, draw) plus the `diverging` array (divergences > 0 forbid `converged`, as `stats.divergences_unreported`),
  dynesty results exported with `numpy.savez` (`logz`, `logzerr`, `samples`, `logwt`), UltraNest `info/results.json`
  (`logz`, `logzerr`) plus `chains/equal_weighted_post.txt`. No in-process call of any external package. Tests on
  synthetic files in those layouts; a real-package test for each is written to skip without the package, as T24
  does for ArviZ.
- Docs: `inference-recipes.md` "Bayesian inference" extended (no new reference): Bayesian upper limits vs CLs
  (different questions; agreement only in special cases such as a flat prior on s with b = 0; CLs is not a
  posterior probability), a posterior-predictive-check procedure linking `statistical-inference-for-physics.md`,
  the general sampler, evidence and Bayes factors with their refuse rules, and line 207 superseded by an appended
  sentence (append-only: the old sentence stays and the new text says what changed). `core-stats-commands.md` new
  subcommands and the two helpers (`HELPERS`); `extension-points.md` (append: the built-in `core-metropolis`);
  `core/OWNERS.json` `modules.stats.files` += `mcmc`, `evidence`; README counts; capability-map row `bayesian`
  (items) and capability-matrix rows; CHANGELOG; VALIDATION.
- Registries: `HELPERS` (`test_core_stats_guide.py`), `NO_CLI` (`test_cli_input_fuzz.py`) for the two helpers; no
  new script (no Skill-scripts line, no Exit-codes row, no SKILL.md change; load budget untouched); `ROUTES` only if
  a SKILL.md row changes (none planned).

Applicability conditions (R6b `applicability.Context`, method `bayes-posterior`, `bayes-evidence`, `bayes-factor`;
tool contract `contracts/tool_contracts/bayes_diagnostics.json` and the generated table):

| Condition | Check | on_fail | Threshold |
|---|---|---|---|
| `rhat-max` | max rank-normalized split R-hat (bulk, folded) | fail | <= 1.01 `[Proposal]`, overridable (ledger `user-override`) |
| `ess-bulk-min`, `ess-tail-min` | min bulk / tail ESS over parameters | fail | >= 400 `[Proposal]`, overridable |
| `chains-min` | number of chains | reject | >= 2 (the existing `diagnose` minimum) |
| `quantile-mcse` | every reported quantile carries its MCSE | fail (undefined MCSE) | — |
| `prior-sensitivity` | required field (R8 obligation) | calibrate | report present |
| `prior-proper-or-declared` | R8 `prior-normalized` / improper declared | refuse / declared | 1e-3 (R8) |
| `evidence-bridge-agreement` | \|ln Z_ns - ln Z_bridge\| <= z sqrt(s_ns^2 + s_br^2) | fail | z = 3 `[Proposal]` |
| `bayes-factor-proper-nonshared` | every non-shared parameter has a proper prior | refuse | — |
| `bayes-factor-prior-range` | prior-range sensitivity scan attached | calibrate | — |
| `divergences` (imported gradient chains) | divergences = 0 | warn (`converged-with-warnings`) | — |

Ledger items follow §3.6 (`result` raw outcome, `action`); labels: user priors/samplers through R8
(`component-unclosed`); outputs are `paradigm: bayesian`, never a coverage claim (`stats.paradigm_mislabeled`).

Test plan (§7.1 four parts; `tests/core/test_mcmc.py`, `tests/core/test_evidence.py`,
`tests/skills/hep_statistics/test_bayes_inference.py`, fast tier):
- Oracle: Gaussian posterior moments and quantiles (analytic), Poisson flat-prior bound at n = 0, b = 0 (-ln 0.05),
  analytic ln Z of Gaussian models (small runs, tolerance from the reported error), bridge vs analytic, the moved
  diagnostics bit-identical to FORK on the T24 cases.
- Coverage: SBC of the general sampler (study 2); evidence accuracy (study 1).
- Negative benchmarks: unconverged chains (`failed`, exit 1), one chain (`rejected`), an improper prior on a
  non-shared parameter (`refused`), no prior-sensitivity report (`incomplete`, exit 3), nested vs bridge
  disagreement injected (`failed`), malformed external files (`rejected`), divergences under `converged`.
- Label and ledger propagation: ledger items into the artifact (`result_artifact.py`), user sampler/prior label
  `component-unclosed`, gate outcomes (`unresolved` for open obligations).
- P1: one property test (Hypothesis) — R-hat and ESS invariant under a common affine map of all chains; one
  metamorphic test — ln Z shifts by ln c when the likelihood is multiplied by c (T1 is integrated, so the package
  adds it itself).

Studies (A9.6; preregistrations committed before the first request; tiers decided from a login-node micro-benchmark
at step 6; neither is drafted yet):
1. `evidence_gaussian`: nested sampling on pre-registered Gaussian models (d = 1, 2, 5, 10, one correlated, one with
   a truncated uniform prior and analytic erf evidence); per run the pass rule |Delta ln Z| <= 0.1 + z_{1-alpha/m}
   sigma_reported (the spec's example), m = models x replications, alpha = 0.05; bridge agreement within
   z_{1-alpha/m} sqrt(s_ns^2 + s_br^2).
2. `sbc_general`: SBC of `core-metropolis` on pre-registered models (conjugate normal, flat-prior Poisson on a bounded
   range, a correlated 2-D Gaussian); N replications, L draws thinned by the measured ESS, ranks uniform by the chi^2
   test at alpha/m per parameter; power against a 0.7-width posterior estimated as in `bayes_calibration.py sbc`.

## Verification
- Baseline: not yet run (step 2 is prepared together with the HEAD campaign).
- Tests: none yet.
- Full checks: none yet.

## Independent review

## Step 0 default tools

## Test timings and optional modules

## Deferred metamorphic tests
None (T1 is integrated; INF-3 adds its own property and metamorphic tests).

## Batch runs

## Open issues

1. **A4 #10 (new dependency packages): external samplers and ArviZ are not in the S3 environment.** (2026-12-08)
   - State: the spec asks for sampler adapters (emcee, PyMC; "optional") whose output feeds `bayes_diagnostics.py`,
     and for evidence "through a nested-sampling adapter (dynesty or UltraNest)". None of emcee, PyMC, dynesty,
     UltraNest or ArviZ is installed in S3 (checked with `python3 -I -c 'import ...'`; `env.lock` lists only NumPy,
     SciPy, matplotlib, sympy, mpmath, hypothesis and their dependencies). `core/` may not import them
     (`check_layering.py` MANDATORY list), so an in-process adapter would be a new `adapters/<a>/` folder whose
     `adapter.json` needs `tested_versions`. Testing any adapter against the real package, or re-running the ArviZ
     comparison, needs a download (A4 #10).
   - Option A: install emcee, dynesty (or UltraNest) and ArviZ 0.23.4 (PyMC optional, large) into a separate venv
     next to S3, used only for the adapter tests on the login node; INF-3 adds `adapters/bayesian-samplers/` with
     in-process runners (lazy imports, exit 3 without the package), tested against the real packages; the
     nested-sampling evidence of record is dynesty/UltraNest, cross-checked by core bridge sampling. Cost: downloads,
     an environment outside `env.lock` (jobs cannot use it), and a second environment to describe in VALIDATION.
     Installing into S3 itself would change `env.lock` for every package's campaigns and is not proposed.
   - Option B (recommended): no new package. The evidence engine of record is a core nested sampler (NumPy)
     cross-checked by core bridge sampling, both validated on analytic Gaussian evidence (study 1). The adapters are
     file-format readers for the documented outputs of emcee, PyMC/ArviZ (exported arrays plus divergences),
     dynesty (`savez` export) and UltraNest (`info/results.json`), tested on synthetic files in those layouts. A
     real-package test is written for each and skips without the package (the T24 ArviZ practice); the reference
     says the readers were not run against the packages in the test environment. No in-process call of an external
     sampler is shipped. Deviation from the spec to agree (A6.1 item 1): "evidence through a nested-sampling
     adapter" becomes "core nested-sampling evidence, plus a reader of dynesty/UltraNest evidence outputs".
   - Option C: B plus in-process runners in a new adapter with status `untested` and skip-only tests. Not
     recommended: it ships code paths that were never run.
   - Recommendation: B. It keeps F5 (the core runs with NumPy alone), uses only the S3 environment for every test and
     study, and leaves a clean place (the `import` formats and the R8 `sampler-optimizer` interface) for option A
     later.
   - **User answer (2026-12-08, relayed by the orchestrating agent): option B, no new packages.** Core nested
     sampling gives the evidence of record, cross-checked by core bridge sampling and validated against analytic
     Gaussian ln Z. The adapters read saved outputs of emcee, PyMC/ArviZ, dynesty and UltraNest, tested on synthetic
     files in those layouts; each also gets a real-package test that skips without the package. **Spec deviation
     agreed by the user (A6.1 item 1):** "evidence through a nested-sampling adapter (dynesty or UltraNest)" becomes
     "core nested-sampling evidence plus a reader for dynesty/UltraNest evidence outputs". No installs, no network.
     Preregistrations follow the spec's rules (§7.1, A9.6); any rule beyond the spec is A4 #5.
