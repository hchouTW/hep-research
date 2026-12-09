# INF-3 Completing Bayesian support

- Spec: Part B §6.2 INF-3 (phase 2, order 2.4; depends on R1b, R8, R6b; P1; goals G, F, C); §2, §3.5, §3.6, §3.8,
  §5, §7.1; §4 R8 applicability table, Prior row
- Branch / FORK: hepstats/inf-3 / 49eb6d038cd7623857bfc4558c5760ef025bf125 (integration with R1a, R1b, R6b, R8)
- Status: step-8 r3 fixes committed (28fa74495); ready for step-8 review round 4. Waiting for the resubmit requests
  static-head2-17, evidence-gaussian2-18, sbc-general2-19 (hpa-wn06 incident, user option A) and the full requests
  units2-fork-20, units2-head2-21 (Batch runs)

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
at step 6; drafted at step 6, see "Implementation notes (step 6)" below for the committed versions):
1. `evidence_gaussian`: nested sampling on pre-registered Gaussian models (d = 1, 2, 5, 10, one correlated, one with
   a truncated uniform prior and analytic erf evidence); per run the pass rule |Delta ln Z| <= 0.1 + z_{1-alpha/m}
   sigma_reported (the spec's example), m = models x replications, alpha = 0.05; bridge agreement within
   z_{1-alpha/m} sqrt(s_ns^2 + s_br^2).
2. `sbc_general`: SBC of `core-metropolis` on pre-registered models (conjugate normal, flat-prior Poisson on a bounded
   range, a correlated 2-D Gaussian); N replications, L draws thinned by the measured ESS, ranks uniform by the chi^2
   test at alpha/m per parameter; power against a 0.7-width posterior estimated as in `bayes_calibration.py sbc`.

Implementation notes (step 6, 2026-12-08):
- Option B as answered: `core/stats/mcmc.py`, `core/stats/evidence.py`, `core/stats/sampler_formats.py` (NumPy only,
  imported under `try`, F5); the diagnostics moved verbatim from `bayes_diagnostics.py` and are re-exported by it
  (`test_mcmc.py` checks the identity of the re-exported objects, so `diagnose` output is unchanged; the T24 and ArviZ
  oracle tests pass unchanged).
- `--applicability` overrides: each R8 `Selection` and the operation's own `Context` refuse an override of a
  condition they do not declare. `bayes_diagnostics.py` therefore gives each Context only the overrides of its own
  conditions and refuses (exit 2) an override that no Context of the run declares (`_only`, `_select`,
  `_overrides_used`). Found by `test_threshold_override_is_recorded` (first run: rejected with "no such applicability
  condition of prior_uniform").
- Prior-sensitivity alternatives are selected as R8 prior components (so a user prior is admitted the same way) but
  are not passed to `finish`: their ledger rows are the reweighting result (`prior-sensitivity`), not a second
  `prior-normalized` row per alternative.
- Bayes factor: `bayes-factor-prior-range` uses the `sensitivity` alternatives of the non-shared parameters, each
  rerun by nested sampling (not reweighted: the evidence changes with the prior volume); a missing alternative for any
  non-shared parameter leaves it `incomplete`.
- Analytic oracle limits: `gaussian_box_log_evidence` refuses a correlated Gaussian unless every box edge is at least
  8 marginal standard deviations from the mean (then ln P(box) = 0 to below 1e-13); `test_evidence.py` first used a
  +-10 box with rho = 0.9 and sd 1.5 (edge 6.4 sd) and was refused, so the test box became +-15.
- Studies (committed before any request; files under `docs/dev/hep-statistics-plan/studies/INF-3/`):
  `evidence_gaussian` (6 models G1, G2C, G5, G10C, T1, T2 x 20 replications = 120 items, z = z_{1-0.05/120} = 3.3415;
  primary |Delta ln Z| <= 0.1 + z sigma_ns per item, secondary NS-bridge agreement within z times the combined error
  when the draws pass the INF-3 conditions; bridge versus analytic recorded only; 4 x 4000 draws for d <= 2 and
  4 x 12000 for d >= 5, from the micro-benchmark) and `sbc_general` (NORMAL, POISSON, LINE x 2000 replications,
  4 x 4000 draws thinned to L = 99, 20 bins, chi-square at 0.05/4 per parameter; negative control NORMAL with draws
  shrunk by 0.7, which must be rejected, and the simulated power against that alternative, 200 runs, which must be
  >= 0.9 as in `bayes_calibration.py`; power measured 1.0). Rules come from Part B §6.2 INF-3, §7.1 and A9.6 and the
  existing `bayes_calibration.py` SBC convention; no rule beyond these.
- Micro-benchmarks (login node, lrun, 2026-12-08): SBC 20 items with 4 x 1000 draws 48 s (LINE 4 of 5 unconverged:
  R-hat up to 1.02, bulk ESS 254 to 409), LINE with 4 x 4000 draws 0.5 to 0.6 s per replication with R-hat <= 1.003
  and bulk ESS >= 1143; evidence 6 items (one per model, 4 x 4000 draws) 63 s with all 6 primary tests passing and
  G5, G10C bridge_not_run (G10C at 4 x 4000: R-hat 1.017, bulk ESS 423; at 4 x 12000: 1.003 and 1374, seed 5).

## Verification
- Baseline: the static checks at FORK and at HEAD run as the Slurm check campaigns `static-fork` and `static-head`
  (prepared together, block 5); the targeted modules run as `units-fork` and `units-head` with the same list.
- Targeted-module list (brief-common "Module lists", 2026-12-08): built by a script over the plugin tree
  (`$HUB/.hepstats/tmp/INF-3/modlist.py`, output `modlist.tsv` with the class of each module) from
  `git diff --name-only FORK` plus the new files: (1) named readers: a test module or a test helper under `tests/`
  that contains a changed file's path, file name, dotted module name, a distinctive stem (one with an underscore) or
  a joined-path form `"dir" / "file"`; for the generic names `SKILL.md` and `README.md` only the path forms with
  `hep-statistics` or an iteration over skill folders (`skill / "SKILL.md"`, `*/SKILL.md`), and test modules that
  import a helper found by this rule; (2) static import closure: AST imports resolved against the plugin root, the
  importer's folder, every `skills/*/scripts`, `tools` and `contracts`, transitive through package `__init__`
  files, reaching a changed `.py` (this brings in every `propagation_fit` test: `propagation_fit.py` imports
  `bayes_diagnostics.diagnose`, and `bayes_calibration.py` imports `bayes_diagnostics`); (3) whole-tree scanners
  and loaders: `rglob`, `os.walk`, globs over `skills/*/scripts`, `references` and `stats`, `tool_contracts`,
  `contracts/design.py` `Registry()`, `recipe_semantics`, `run_module`, `run_path`, `spec_from_file_location`, and
  the fixed class-3 list of brief-common where present; `--help` runners of skill scripts. Profile test modules under
  hyphenated profile folders are left out (covered by the static campaigns' `profile-tests:<id>` checks, ruling
  2026-12-07). Left out on purpose: `test_covariance_fit` and `test_pdf_reweighting` were candidates from the R8
  `--allow-plugin` history and a `bayes_diagnostics` mention, but `covariance_fit.py` imports
  `core/provider/extensions.py` (unchanged), not `core/stats/extension_points.py`, and `pdf_reweighting.py` names
  `bayes_diagnostics.py reweight` only in its docstring (neither reads nor imports a changed file). Result: 261 modules (45 class 1, 9 through
  a helper, 14 class 2, 9 iterating skill folders, 163 class 3, 20 `--help` runners, 1 fixed class 3).
- Login-node runs before freezing (lrun): every class-1, class-2 and skill-iterating module (77): 74 OK at first run,
  3 test findings fixed in c57070025 and rerun OK (Test timings).
- **Targeted-module list v2 (2026-12-08, after the coverage rejection of units-fork-3/units-head-4; replaces the list
  above).** Builder `$HUB/.hepstats/INF-3/modlist2.py` (copy of the one run), inputs `git diff --name-only FORK
  85d3da7e7` plus the files of a0e6c4f5b (`evidence_gaussian2.prereg.json`, `sbc_general2.prereg.json`,
  `sbc_general.py`). Rule:
  - class 1: a module (any `test_*.py` in the plugin, also outside `tests/`) names a changed file (path, file name,
    stem with "_", dotted name, joined-path form; generic `SKILL.md`/`README.md` only in path form or as an iteration
    over skill folders);
  - class 2: its closure reaches a changed `.py` **or a reader**: any `.py` in the plugin whose code strings (not
    comments or docstrings) name a changed data file, or that loads the folder holding the new contract
    (`tool_contracts`, `Registry()`, `recipe_semantics`). 62 readers (`modlist2.readers.tsv`), among them
    `core/stats/applicability.py` (reads `applicability_table.json`), `contracts/design.py`, `recipe_semantics.py`,
    `tool_contract.py`, `candidate_selection.py`, `propagation_fit.py`, `tools/build_applicability_table.py`,
    `check_layering.py` (`OWNERS.json`), `check_routing_static.py`/`capability_map.py` (capability map),
    `skill_scripts.py`, `insert_interpreter_guard.py`, `platform_checks.py` (`skill_scripts.json`),
    `check_wiring.py`, `check_retired_names.py`, `check_instruction_text.py`, `reference_inventory.py` (CHANGELOG),
    `measure_entrypoints.py`, `build_stanzas.py`, `check_host_manifests.py` (SKILL.md). Edges: every AST import, at
    module level and inside functions; relative imports; resolution against the plugin root, the importer's folder,
    `skills/*/scripts`, `tools`, `contracts` and any plugin folder holding the top-level name (packages added through
    `sys.path`); package `__init__` files transitively; string literals naming a `.py` file (subprocess runs,
    `run_path`, `spec_from_file_location`, `--help` runners) and dotted module names in strings (`import_module`,
    `run_module`);
  - class 3: whole-tree scanners, globs and folder loaders; `--help` runners; the fixed lists of brief-common
    (class 3 and step-10 readers) and UNC-4's `valreaders.list`; every module of the first list (all 261 kept).
  - Result: 683 modules (45 class 1, 584 class 2, 32 class 3 glob/loader, 9 iterating skill folders, 9 `--help`
    runners, 4 fixed-list only); 422 more than the first list. The modules named by the approver are all in:
    `test_stats_likelihood_limits`, `test_sensitivity_and_gof`, `test_hep_detector_audit`, `test_script_guards`,
    `test_contract_baseline_gaps`, `test_p2_slim_fit`, `tests.examples.test_pbar_r2_setup1`, `test_crflux_job`,
    `test_stats_poisson`, `test_stats_statistical_toys`, `test_stats_toy_cls`, `test_covariance_fit`,
    `test_backend_likelihood_equivalence`, `test_reconstruction_conditions`. Out-of-tree modules by dotted name:
    `docs.dev.cr-propagation.test_workflow_check`, the 5 `profiles.experiments.eic.tests.*` modules,
    `profiles.theory.cr-positron-phenomenology.tests.test_artifacts` (profile not in the registry).
  - Left out, each with its reason in `$HUB/.hepstats/INF-3/units2.excluded.tsv` (186): 66 test modules of
    registered profiles under hyphenated folders (covered by the static campaigns' `profile-tests:<id>` checks,
    ruling 2026-12-07); `skills/hep-computing/assets/event-display/test_page.py` (a CLI browser check of a built
    bundle that needs BUNDLE_DIR, Playwright and Chromium, not a unittest module); 119 modules with no edge (they
    name no changed file, their full closure as defined above reaches neither a changed `.py` nor a reader, and they
    are no scanner, loader or `--help` runner; e.g. `test_pdf_reweighting`: `pdf_reweighting.py` names
    `bayes_diagnostics.py` only in a docstring; `profiles.theory.cr-positron-phenomenology.tests.test_model`). No
    module is left out for lack of a run-time trace.
  - Login-node runs before freezing (lrun, 2026-12-08): the 8 named run-time readers not run before, all OK:
    `test_contract_baseline_gaps` (32 s), `test_stats_likelihood_limits` (32 s), `test_pbar_r2_setup1` (27 s),
    `test_hep_detector_audit` (23 s), `test_script_guards` (21 s), `test_p2_slim_fit` (2 s),
    `test_sensitivity_and_gof` (5 s), `test_crflux_job` (10 s). The other class-1 modules ran OK in the first round.
  - Chunks: 49 chunks of 14 (throttle 49), order in `$HUB/.hepstats/INF-3/units2.list`, classes, chunk and estimate
    per module in `modules2.tsv`. Estimate per module = the largest of the worst "Ran ... in" time over every
    collected campaign log under `$HUB/.hepstats/jobs` (850 modules), `tools/module_timings.json` and the login runs
    above, plus 3 s; 30 s for the 3 never-timed eic profile modules. Slowest first, each to the lightest chunk:
    estimated chunk sums 573 to 886 s (largest module `test_propagation_fit_m1`, 846 s worst observed), so every
    chunk has a margin of at least 4x to the 1 h limit; total about 29,300 s.
  - HEAD side at 85d3da7e7 (the code commit). a0e6c4f5b after it changes only `studies/INF-3` (two new prereg
    files, two docstrings); its readers (whole-tree scanners) are rerun in the step-10 final campaign.
- Tests: new modules on the login node: `test_mcmc` 17 OK (3.3 s), `test_evidence` 10 OK (5 s), `test_sampler_formats`
  9 OK with 4 skips (emcee, PyMC/ArviZ, dynesty, UltraNest absent; 4.7 s), `test_bayes_inference` 16 OK (57 s),
  `test_extension_points` 37 OK (78 s).
- Step-7 A3.1 checks on the login node (HEAD 163971d04 plus the record): `check_layering` ok, `check_wiring --since
  FORK` pass (no finding), `reference_inventory --check` ok after regeneration (warnings only: 21 references above
  24 KB, `inference-recipes.md` now 26.1 KB among them), `skill_scripts --check` ok after regeneration (line numbers of
  `core-stats-commands.md` sources), `capability_map --check` ok, `check_instruction_text` pass, `measure_entrypoints
  --no-cli` no over-budget, `build_applicability_table --check` ok, `contracts/tool_contract.py` pass (new contract
  included), `insert_interpreter_guard --check` ok, `check_ownership` pass. Append-only: `CHANGELOG.md` gains one
  bullet under Unreleased (inserted first, no existing line changed); `inference-recipes.md` line 207 (the
  sampler sentence) is kept and the update follows it. No signed-off sci-fix is touched.
- Full checks: the static campaigns at FORK and HEAD.
- **Step-7 campaign results (collected 2026-12-09; evaluated by the package 2026-12-09).** Campaigns under
  `$HUB/.hepstats/jobs/INF-3/`: static-fork (49eb6d038), static-head2 (d832bc08e), units2-fork (49eb6d038),
  units2-head2 (d832bc08e), evidence-gaussian2 and sbc-general2 (a0e6c4f5b). All merged files `complete`, no problems,
  no provenance warnings. Scripts and inputs kept in `$HUB/.hepstats/INF-3/` (`scan2.py`, `nodetime.py`, `ucmp.py`,
  `closure_astcmp.py`, `events.txt`).
  - Scan (`scan2.py`; written for this check after reading the orchestrator's `scan_campaign.py`, which looks only at
    `records/`, at the last attempt and at nodes drained *now*): every file under `records/`, `outputs/` and
    `submissions/*/logs/` of the six campaigns (7 + 7 + 879 + 879 + 80 + 160 files): no NUL byte, no empty or
    unparsable output JSON, every unittest log ends in an `OK`/`FAILED` line (no truncation), no "Failed to find
    font". Every chunk's last attempt is `done`. Earlier attempts: only the 20 hpa-wn06 failures (exit 0:53) of
    2026-12-08, reset and redone on other nodes (Batch runs).
  - Nodes. `sinfo -R` now lists only hpa-wn22 (ceph_write_problem since 2026-12-05; no INF-3 chunk ran there). The
    drain history (`sacctmgr show event`, read only) shows ceph_write_problem drains that started AFTER chunks of these
    campaigns ended on the same node: hpa-wn23 2026-12-08T14:54Z; hpa-wn16, wn19, wn20, wn12 2026-12-09 03:30-03:57Z;
    hpa-wn15 2026-12-09T07:31Z (after "Kill task failed" at 04:20Z); all resumed 07:58Z. hpa-wn13 was DOWN
    "Not responding" 04:00-07:58Z, with no ceph_write_problem reason. hpa-wn11 had ceph drains only before the runs
    (2026-12-01/02). Under the user ruling of 2026-12-08 ~02:40Z ("any chunk whose node later shows
    ceph_write_problem is suspect and redone as a new campaign") these chunks are **suspect**:
    static-fork c0000 (wn19, ran 2026-12-08 13:15-13:25Z); units2-fork c0000 and units2-head2 c0000 (wn19);
    evidence-gaussian2 c0000 (wn23), c0001-c0002 (wn16), c0012-c0019 (wn19), 11 of 20; sbc-general2 c0000 (wn23),
    c0014-c0018 (wn12), 20 chunks on wn15, c0001 and c0037-c0039 (wn20), 30 of 40. Not suspect: the 48 units2-fork
    chunks and 27 units2-head2 chunks on wn11, 9 evidence and 10 SBC chunks on wn11, and the wn13 chunks
    (static-head2 c0000, units2-head2 21 chunks; no ceph reason; both campaigns are superseded by the step-10 final
    campaigns anyway). Content checks found nothing wrong in the suspect chunks; the redo is still required (Open
    issues 4).
  - static-fork vs static-head2, check by check (32 checks): identical statuses, 30 pass, 0 fail, 2 skip
    (claude-plugin-validate, codex-plugin-load) on both sides. Detail differences, all explained by the INF-3 files:
    `packaging_scan` 5908 -> 5925 files scanned, no finding; `reference_inventory` warnings: `core-stats-commands.md`
    80144 -> 82809 B and the new warning `inference-recipes.md` 26599 B > 24 KB (already in the step-7 notes);
    `measure_entrypoints` hep-statistics SKILL.md 11368 -> 11415 B (quick-load 17834 -> 17881 B), within budget;
    `naming` more entities (N1 238494 -> 239845, N5 4125 -> 4149), the same 990 known gaps, no new finding, no stale
    gap. Everything else identical.
  - units2-fork vs units2-head2, module by module (683 modules, same list; `ucmp.py` over the logs): 675 modules OK on
    both sides with equal test counts. FORK 7 failed, HEAD 4 failed. Differences:
    - `tests.core.test_mcmc`, `test_evidence`, `test_sampler_formats`, `tests.skills.hep_statistics.test_bayes_inference`:
      FORK ImportError (the modules are new in INF-3), HEAD OK (17, 10, 9 with 4 skips for the absent packages, 21).
      Expected.
    - **`tests.contracts.test_reconstruction_old_recipes`: FORK OK (4 tests), HEAD FAILED (3 failures). A regression
      caused by INF-3.** The test classifies every file of `contracts/tool_contracts/` as old or later
      (`LATER_CONTRACTS`); the new `bayes_diagnostics.json` is not classified, so the old-item count is 17 != 16 and
      the digests differ. Still fails at 28fa74495 (login node, lrun, 7 s). With `bayes_diagnostics.json` added to
      `LATER_CONTRACTS` in memory (no file edited) all 4 tests pass, which is the INF-2 pattern for `resample.json`.
      Not fixed: code changes wait for the r4 verdict (Open issues 5).
    - Failing on both sides with the same failure lines: `tests.examples.test_geant4_thin_silicon` (7 J14Replay
      digests, known integration-wide condition), `tests.examples.test_published_comparison` (T24
      `test_files_read_match_the_committed_output`, 1 failure), `tests.tools.test_run_all_checks`
      (`test_at_most_a_tenth_of_the_modules_lack_a_timing`: FORK 87 modules without a timing, HEAD 91, limit 79; the
      4 more are the 4 new INF-3 test modules, which have no entry in `tools/module_timings.json`).
  - Study verdicts, computed on the login node with the studies' own `verdict` commands against
    `evidence_gaussian2.prereg.json` and `sbc_general2.prereg.json`, and recomputed independently (chunk outputs
    re-summed: item ranges 0-120 and 0-8000 contiguous, sums equal to the merged files; chi-square critical value and
    z recomputed from SciPy and equal to the prereg values):
    - evidence-gaussian2: **pass**. 120/120 primary (|ln Z_ns - ln Z_exact| <= 0.1 + 3.3415 sigma_ns), 120/120
      secondary (nested vs bridge within z times the combined error), bridge_not_run 0, errors 0, 20 items per model.
      Recorded (not tested): mean ln Z_ns - ln Z_exact per model G1 -0.029, G2C -0.037, G5 0.001, G10C 0.076,
      T1 0.007, T2 -0.009; RMS pull 0.81-1.03; bridge mean deviation <= 0.0008, bridge RMS pull 0.94-1.16.
    - sbc-general2: **pass**. 2000 replications per model, 0 errors. chi-square (19 dof, reject above 35.399, alpha/m
      = 0.0125): NORMAL mu 18.58 (p 0.484), POISSON s 13.16 (p 0.830), LINE a 13.20 (p 0.828), LINE b 15.08
      (p 0.718): none rejects. Negative control NORMAL_NARROW mu 569.42 (p 1.4e-108): rejects as the prereg
      requires. Simulated power against a posterior too narrow by 0.7: 1.00 (200 runs; minimum 0.9).
    - The U-shaped NORMAL_NARROW histogram (252 and 243 in the two edge bins, 62-95 in the middle bins) is the
      preregistered negative control (`negative_control`, model index 3 of `item_map`): draws shrunk by 0.7 put the
      true value too often outside the bulk of the draws, so ranks pile up at 0 and L. Its rejection is a pass
      condition, not a finding.
    - LINE's 1 unconverged replication (counted once, for a and b) is decided by `unconverged_rule`: every
      replication's ranks are used, converged or not, and unconverged replications are counted and recorded; it does
      not enter the verdict rule. No point was left undecided by the preregs, so no A4 #5 question.
    - Both verdicts stand subject to the redo of the suspect chunks (Open issues 4).
  - Closure after a0e6c4f5b: `git diff a0e6c4f5b 28fa74495` leaves `toy_ensemble.py`, `tail_estimation.py` and the
    `studies/` folder (prereg files and scripts) byte-identical; `core/stats/evidence.py` and `core/stats/mcmc.py`
    change only in d832bc08e, by the local renames `new` -> `logz_next`, `r_next`, `refit`. `closure_astcmp.py`: the
    ASTs of both files at 28fa74495, with the three names mapped back to `new`, equal those at a0e6c4f5b, and no other
    `new` name remains at 28fa74495 (an injective rename). Run check: chunk c0000 of both studies (items 0-6 and
    0-200) rerun on the login node at 28fa74495 gives counts identical to the campaign outputs (68 s and 95 s; output
    under `$HUB/.hepstats/tmp/INF-3/repro-20261209/`). The study code paths are therefore unchanged in behaviour.
- **Step 9 (2026-12-09, after r5).** A3.1 items, against `git diff --name-status 49eb6d038`:
  - routing and references: SKILL.md row and `ROUTES` entry (step 7), `core-stats-commands.md`,
    `extension-points.md`, `inference-recipes.md` (r1-r4 updates), `skill-scripts.md`; no new script, so no
    `MISSING_FILE_ARGS`/`NO_INPUT_FILE` entry, Skill-scripts line or Exit-codes row; the three new `core/stats`
    modules are in `HELPERS` and `NO_CLI` and in `core/OWNERS.json` `modules.stats.files`;
  - generated files: capability map and matrix (step 7), reference inventory and `tools/skill_scripts.json` current
    (`reference_inventory --check` pass, `skill_scripts --check` up to date), README counts (`check_wiring --since
    FORK` pass);
  - records: `VALIDATION.md` (the current volume) gains the section `HEPSTATS-INF-3-BAYESIAN`, appended (0 removed
    lines), with the study verdicts entered as pass pending the redo; CHANGELOG gains one bullet naming the record
    and study files that the first bullet named only by stem (0 removed lines);
  - `tools/module_timings.json` not edited (A3.1): the 4 timings are under Test timings; `tools/optional_modules.json`:
    no new module needs pyhf or ROOT;
  - sci-fix: none. Every behaviour fixed in steps 6-8 was INF-3's own new code; the FORK subcommands and their
    outputs are unchanged, and no signed-off entry is touched;
  - checks after step 9: `check_layering` ok, `check_instruction_text` pass, `check_wiring --since FORK` pass,
    `reference_inventory --check` pass, `tools/check_packaging.py` ok (5925 files, no finding).

- **Step-10 final campaigns (2026-12-09; r5 conditions 1 and 2; final commit F = a4151c5d3, FORK 49eb6d038).**
  All campaigns at F and their FORK counterparts ran with the eight-node exclusion, without a failed job, and were
  collected by block 7 (Batch runs).
  - **Integrity.** `scan2.py` over every chunk of static-final, batch-privacy-final, units-final2 (782 files),
    units2-fork5 (782 files), sbc-general3, evidence-gaussian4 and static-fork2: no NUL, no truncated unittest log,
    no empty or bad JSON, no font error, every final attempt `done`, no retried attempt. Merges complete (25/25,
    25/25, 40/40, 20/20). `rule2h.py` with events refreshed at 13:11Z (`events-20261209f.txt`; no new
    `ceph_write_problem` drain since 07:35Z): **no chunk suspect**. Windows still open at 13:11Z: the last ones close
    at 15:08:53Z (units2-fork5 c0002); a recheck after that time is the only open item (Open issues 4).
  - **Condition 1, redo studies:** sbc-general3 and evidence-gaussian4 reproduce the merged counts of sbc-general2
    and evidence-gaussian2 exactly; both preregistered verdicts **pass**, verdict files byte-identical (Batch runs).
  - **Condition 2, static:** static-final against static-fork2: 30 pass, 2 skip on both, the same status check by
    check; detail differences only in reference_inventory size warnings, packaging_scan file count, the
    hep-statistics SKILL.md size and the naming counts (no new finding).
  - **Condition 2, units (module by module):** units-final2 (F) against units2-fork5 (FORK), the same 682 modules in
    the same order (`v3/units-final2.list`; 25 chunks of 28), plus `test_batch_privacy` (batch-privacy-final against
    units2-fork c0019: 4 OK on both). FORK 675 OK, 7 FAILED; F 679 OK, 3 FAILED.
    - The 4 new INF-3 modules (`tests.core.test_mcmc`, `test_evidence`, `test_sampler_formats`,
      `tests.skills.hep_statistics.test_bayes_inference`) error at FORK with `ModuleNotFoundError` (the files do not
      exist there) and pass at F: 17, 10, 9 (4 skipped, real-package readers) and 32 tests.
    - Failing on both sides, with the same failing tests: `tests.examples.test_geant4_thin_silicon` (the same 7
      `J14Replay.test_reproduces_the_committed_output` subtests), `tests.examples.test_published_comparison`
      (`test_files_read_match_the_committed_output`) and `tests.tools.test_run_all_checks`
      (`test_at_most_a_tenth_of_the_modules_lack_a_timing`: 87 modules without a timing at FORK, 91 at F, limit 79;
      the 4 more are the 4 new modules, which have no `tools/module_timings.json` entry; a pre-existing failure,
      not introduced by INF-3).
    - Every other module: OK on both with the same test and skip counts.
      `tests.contracts.test_reconstruction_old_recipes` is OK at F (the B5 fix of 11949c0f2 confirmed on Slurm).
    - **No new failure.** r5 conditions 1 and 2 are met (subject to the window recheck above).

## Independent review

Round 1 (2026-12-08, `$HUB/.hepstats/reviews/INF-3-step8-r1.md`): REJECT on B1 and B2; fixed in d832bc08e, with
N1, N2, N3, N6, the new finding F1 and the static-head-2 naming failure (Step-8 r1 fixes below).

### Step-8 r1 fixes (d832bc08e)
- **B1** `bayes-factor` subtracted two ln Z without checking that the data and the constant-term convention agree.
  New contract condition `bayes-factor-same-data` (refuse): model-spec `data_sha256`, `nll.constants` and
  `dropped_terms` of both models must agree, and `constants` must be declared. `evidence` and every model of
  `bayes-factor` report `ln_z_convention` (constants, dropped terms, data hash). Tests: different data (the reviewer's
  case: same y, covariance 0.25 I against 25 I; before: ln B = -39.7, status ok) and a `full` against a
  `theta-free-dropped` convention are both refused, with no `ln_bayes_factor`.
- **N6** new condition `bayes-factor-shared-priors` (refuse): a shared parameter needs the same prior component and
  parameters in both models. Test added.
- **B2** each model's evidence and posterior now run on their own Context (source
  `applicability:bayes-factor_model-1`, `_model-2`; the label-to-source map is `models.<label>.ledger_source`);
  their items, warnings, incomplete reasons and status are merged into the run's ledger. Test: model 1 unconverged
  (200 draws, burn 0, scale 1e-3, start -15) and model 2 fine gives exit 1, `rhat-max` fail for model 1 and pass for
  model 2, the bridge agreement of model 2 present (model 1 has none: no converged draws), and no repeated
  (source, name).
- **F1 (new, found while testing B2)** one R8 prior Selection per parameter wrote its items under the same source
  `applicability:prior_<id>`. With two parameters on the same prior component, (source, name) repeated and
  `validate_artifact` refused the result (`stats.ledger_duplicate`, error; reproduced with `posterior` on
  `gaussian-chi2/line` with two uniform priors through `result_artifact.py`). `bayes_diagnostics.py` now tags each
  Selection's source with its parameter (`applicability:prior_uniform_a`), and with the model in `bayes-factor`
  (`..._m1-c`; sampler `..._m1`). `core/stats/extension_points.py` (R8) is unchanged. Test: two-parameter
  posterior gives a valid artifact. Other R8 users that select one component per parameter may have the same
  repetition; that is R8's scope (follow-up 4).
- **static-head-2 naming failure** (29 pass, 1 fail `naming`, 2 skip at 85d3da7e7; static-fork-1 30/0/2). All 17 new
  findings were INF-3 names, so the failure is caused by INF-3. Renamed: local variables `new` in
  `core/stats/evidence.py` (`logz_next`, `r_next`) and `core/stats/mcmc.py` (`refit`); `read_arviz_npz`,
  `read_dynesty_npz` become `read_arviz_arrays`, `read_dynesty_results` (new and unreleased, so no A4 #8 rename; the
  `import --format` values are unchanged); test names `tmp`, `DATA`, `DATA_PTS`, `data`. `tools/check_naming.py`
  now passes with 990 violations, all known gaps, as at FORK. The known-gaps file is unchanged.
- **N1** CHANGELOG (a new bullet appended under Unreleased; the INF-3 bullet is not edited) and the `--help` text:
  `demo-sampler` output gains `"sampler": "demo"` and three provenance code paths. Correction to this record's
  Design: "the default demo output is unchanged" means unchanged apart from these two additions.
- **N2** `inference-recipes.md`: `quantile-mcse` requires a defined MCSE for every reported quantile; it does not
  compare the MCSE with the spread.
- **N3** capability-matrix row and `core-stats-commands.md`: the studies are pre-registered with results pending (no
  VALIDATION entry yet); the output readers are tested on synthetic files in the documented layouts only.
- **Study validity (A9.6).** The studies import `core/stats/mcmc.py` and `evidence.py`, which this commit changes
  only by local renames. Chunk c0000 of both studies was rerun on the login node with the d832bc08e code: the counts
  are identical to the Slurm pilot outputs (evidence 72 fields, SBC 112, float sums included). So the pilots and the
  full runs at a0e6c4f5b stay valid at the final commit. **N5 is deferred** (follow-up 1), so the study code is
  unchanged.
- Verification: `test_bayes_inference` 21 OK (5 new); `test_mcmc`, `test_evidence`, `test_sampler_formats` 36 OK with
  4 skips; readers of the changed files on the login node, all OK: test_core_stats_guide, test_applicability_contracts,
  test_applicability_tools, test_tool_contract, test_reference_inventory, test_capability_map, test_doc_consistency,
  test_documented_output_claims, test_reference_links, test_reference_soft_budget, test_bayes_diagnostics,
  test_bayes_arviz_oracle, test_cli_input_fuzz (262 s), test_check_naming, test_extension_points. A3.1 checks:
  check_layering ok, check_wiring --since FORK pass, reference_inventory --check pass after regeneration (size warnings
  only), skill_scripts, capability_map, check_instruction_text, measure_entrypoints --no-cli,
  build_applicability_table --check, contracts/tool_contract.py, insert_interpreter_guard --check, check_ownership
  all ok. Coverage: every file changed in d832bc08e was already in the change set of list v2. Rerunning the builder
  at d832bc08e gives the same 62 readers and no module outside `units2.list`, so units2-fork-9 stays valid and
  units2-head2 uses the same list.
- Follow-ups (not blocking, per the review): 1. N5, `evidence_gaussian.py` counts a SamplerError from
  `sample_chains`/`bridge_sampling` as a primary failure (prereg text unchanged); 2. N4, drop the double-counted dead
  point at the end of `nested_sampling` (below 3e-5 in ln Z at the defaults); 3. N7, the extra sampler Selection in
  `_overrides_used` reruns the R8 oracle for a user sampler; 3b. N8, `read_ultranest_dir` should prefer the header
  when `paramnames` lacks derived parameters; 4. R8: check other one-component-per-parameter users for repeated
  ledger sources (F1).

### Step-8 r2 fixes (b263d0949)
Round 2 (`$HUB/.hepstats/reviews/INF-3-step8-r2.md`, 2026-12-08): REJECT on B3; B1, B2, F1, N1-N3, N6 and the renames
confirmed; study validity at d832bc08e confirmed by the reviewer (closure byte-identical after reverse renaming).
- **B3** `bayes-factor-same-data` passed when neither model had data blocks: the hash of an empty block set is the
  same for every model (reviewer's repro: two plugin NLLs with internal covariance 0.25 I and 25 I gave ln B = -39.63,
  status ok). Fix: `_Setup.convention()` takes `data_sha256` from the data blocks when there are any, otherwise from a
  declared `nll.data_sha256`, otherwise None (`data_from`: blocks, declared nll.data_sha256, not identified). A model
  whose data are not identified fails the condition and the run is refused, with the reason asking for `data` blocks
  or `nll.data_sha256` (evidence `data_not_identified`). Negative test `test_data_held_by_the_nll_is_refused` (the
  reviewer's case); `test_declared_data_hash_is_used` checks that a declared hash is accepted. `model_spec.ledger_items()`
  was not wired in: its `model-data-hash` item is a model-level gap, while this condition needs the pairwise
  comparison; the refusal covers the same case.
- **N10** with `constants` other than `full` the two models must also declare the same `nll.family` (absent means
  `binned-poisson`, the schema default); `differ` then names `family`. Test `test_family_must_agree_unless_constants_are_full`.
- **N11** `_retag` keeps a set of the sources taken in the run; a truncated method that repeats one gets
  `<first 50 characters>_<12 hex of sha256(tag#k)>`. Test `test_sources_stay_unique` (parameters `p2` and `P2`).
- **N12** the `prior_range_scan` of ln B and the `bayes-factor-prior-range` verdict use the non-shared parameters
  only; the shift of a shared parameter's alternative stays in `models.<label>.sensitivity`, and each model's
  `prior-sensitivity` obligation is fulfilled from its own rows. If every parameter is shared the verdict says so (no
  empty min/max). Checked in `test_declared_data_hash_is_used` (scan parameters {b}, shared c only per model).
- **N9** `extension-points.md` (the `sel.ctx` item) and `inference-recipes.md` (Bayes factor) name the sources:
  `applicability:prior_<id>_<parameter>`, in bayes-factor `prior_<id>_m<k>-<parameter>`,
  `sampler-optimizer_<id>_m<k>` and `bayes-factor_model-<k>`. CHANGELOG: one new bullet, nothing removed. The tool
  contract's condition reason and the `--help` text say the same; `applicability_table.json`, `skill_scripts.json`
  and the reference inventory regenerated.
- **Study validity.** The fix changes only `bayes_diagnostics.py`, its contract, the applicability table, tests and
  docs. `git diff d832bc08e b263d0949` touches none of `core/stats/mcmc.py`, `evidence.py`, `toy_ensemble.py`,
  `tail_estimation.py` or `studies/`, so the study import closure is unchanged and the study runs stay valid.
- Verification: `test_bayes_inference` 25 OK (4 new); readers on the login node, all OK: test_core_stats_guide (15),
  test_applicability_contracts (18), test_applicability_tools (36), test_tool_contract (34), test_reference_inventory,
  test_capability_map, test_doc_consistency, test_documented_output_claims, the three test_reference_links,
  test_reference_soft_budget, test_bayes_diagnostics (9), test_bayes_arviz_oracle (1 skip), test_cli_input_fuzz
  (274 s), test_check_naming, test_extension_points (37), test_skill_scripts. A3.1: check_layering, check_wiring
  --since FORK, reference_inventory --check, skill_scripts --check, capability_map --check, check_instruction_text,
  measure_entrypoints --no-cli (skip), insert_interpreter_guard --check, check_ownership,
  build_applicability_table --check, contracts/tool_contract.py and tools/check_naming.py (exit 0; two test names
  renamed first) all pass.
- Coverage: the list builder rerun at b263d0949 (FORK..b263d0949, on the clean worktree) gives the same 684 modules
  and the same 62 readers as at d832bc08e; the only module outside `units2.list` is the event-display page check,
  excluded with its reason in `units2.excluded.tsv`. The step-10 final campaigns (after review round 3 and step 9) are
  therefore static and units at the final commit with the `units2.list` list and order, compared with static-fork-1
  and units2-fork; the builder is rerun at the final commit first. They are not frozen now (A3 step 10 follows the
  review fixes and step 9); `resume.json` lists them.

### Step-8 r3 fixes (28fa74495)
Round 3 (`$HUB/.hepstats/reviews/INF-3-step8-r3.md`, 2026-12-08): REJECT on B4; B3, N11, N12 fixed, N9 and N10 fixed
apart from the points below.
- **B4** a declared `nll.data_sha256` was used without a form check, so `""` (also `1` and `"AB" * 32`) made
  `bayes-factor-same-data` pass for the r2 plugin pair (ln B = -39.63). Now only a string of 64 lower-case hex digits
  (the schema's pattern) identifies the data; anything else is "not identified" (`data_from` says why) and the run
  is refused. Test `test_malformed_declared_hash_is_not_identified` (the three values).
- **N13** correction to the round-2 entry above: "absent means `binned-poisson`, the schema default" was wrong (the
  schema has no default, and a builtin's family is fixed by its `ref`). Now `_Setup.family()` takes a builtin's
  family from `ref`, the card form (no `nll`) is `binned-poisson` (what `model_spec` builds), and for plugin, adapter
  or opaque models a declared `nll.family` in `model_spec.FAMILIES`; otherwise None. Unless `constants` is `full`, a
  None family fails the condition (evidence `family_undeclared`). `describe()` uses the same rule. Tests
  `test_builtin_family_comes_from_its_ref` (builtin `gaussian-chi2/constant` without family against the same with
  family, `saturated`: pass) and `test_undeclared_family_is_refused` (that builtin against a plugin without family,
  both `saturated`: refused, `family_undeclared` [B]).
- **N14** each `model.priors` entry carries `ledger_source` (checked against the ledger in the builtin test).
- **N15** `model.data_sha256` and `model.family` equal the `ln_z_convention` values (None for a plugin without
  blocks; test `test_describe_agrees_with_the_convention` on `evidence`).
- **N9 wording** `extension-points.md`: the hashed suffix replaces the parameter for any repeat (63-character limit or
  two names with the same tag), and `model.priors[].ledger_source` gives the source.
- Contract reason, `inference-recipes.md` and a new CHANGELOG bullet (nothing removed; it withdraws the round-2
  bullet's family default) updated; applicability table, reference inventory and `skill_scripts.json` regenerated.
- Verification: `test_bayes_inference` 29 OK (4 new); the same 18 reader modules as round 2, all OK; A3.1 checks
  (check_layering, check_wiring --since FORK, reference_inventory, skill_scripts, capability_map,
  check_instruction_text, measure_entrypoints --no-cli, insert_interpreter_guard, check_ownership,
  build_applicability_table --check, contracts/tool_contract.py) and tools/check_naming.py all pass.
- Studies: `git diff d832bc08e 28fa74495` touches none of the study closure (`mcmc.py`, `evidence.py`,
  `toy_ensemble.py`, `tail_estimation.py`, `studies/`); the runs stay valid. Coverage: the files changed after
  d832bc08e are the same set as at b263d0949, so `units2.list` still covers their readers; the step-10 plan is
  unchanged. Nothing new was frozen.

### Step-8 r4 fixes (11949c0f2)
Round 4 (`$HUB/.hepstats/reviews/INF-3-step8-r4.md`, 2026-12-09): REJECT on B5; B4, N13, N14, N15 and the N9 wording
fixed; both studies pass by their preregs (subject to the redo of the suspect chunks, Open issues 4); N16 and N17
non-blocking.
- **B5** (Open issues 5): `tests/contracts/test_reconstruction_old_recipes.py` gains
  `LATER_CONTRACTS = LATER_CONTRACTS | {"bayes_diagnostics.json"}  # hep-statistics INF-3 (applicability declared)`;
  `old_recipe_results.json` is not re-recorded. The module: 4 OK (3 failures before).
- **N16** card-form models (no `nll` block) were refused by `bayes-factor-same-data` as `constants_undeclared`
  (`convention()` read `constants` from the absent block). Code fix: `_Setup._nll()` returns, for the card form, the
  nll block `model_spec.from_document` binds it to (`_CARD_NLL`: `binned-poisson` builtin, `theta-free-dropped`, no
  `dropped_terms`); `convention()` and `family()` both read it. `model_spec.py` is not changed: it keeps that block
  local to `from_document`, and exposing it would make every `model_spec` importer a step-10 reader for a
  behaviour-free refactor; the mirror is instead pinned by a test. New class `CardFormBayesFactor` in
  `test_bayes_inference` (3 tests, all failing before the fix): the card's NLL equals that of the same document in
  spec form with `_CARD_NLL` at 3 values of mu, and `evidence` reports `theta-free-dropped`, `[]`, `binned-poisson`,
  `data_from` `blocks`; two identical single-bin cards (observed 7, s 3, b 2, U(0, 10) on mu, shared mu): the
  same-data item passes and ln B is 0 within the error; cards with observed 7 and 9: refused, `differ`
  `[data_sha256]`, no `constants_undeclared`. A card against a spec-form `binned-poisson` model that names
  `dropped_terms ["ln n!"]` is still refused (different `dropped_terms`), which is conservative; the reference says
  to compare cards with cards or write both in the spec form.
- **N17** `inference-recipes.md`: `user-supplied` says nothing about the dropped terms; two models that both declare
  it with `constants` other than `full` pass the family check, and the user then asserts that their dropped terms are
  equal. Also the card-form convention sentence above.
- CHANGELOG: one new bullet under Unreleased (nothing removed). Reference inventory regenerated (the
  `inference-recipes.md` size).
- Verification (login node, lrun, 2026-12-09, at 11949c0f2's tree): `test_reconstruction_old_recipes` 4 OK;
  `test_mcmc` 17 OK, `test_evidence` 10 OK, `test_sampler_formats` 9 OK (4 skips: packages absent),
  `test_bayes_inference` 32 OK (29 + 3 new), `test_extension_points` 37 OK; readers of the changed files, all OK:
  `test_protected_entry_points` 18, `test_bayes_arviz_oracle` 5 (1 skip), `test_bayes_diagnostics` 9,
  `test_cli_input_fuzz` 5, `test_core_stats_guide` 15, `test_result_artifact` 11, `test_cli_robustness` 10,
  `test_documented_output_claims` 5, `test_routing_tables` 4, `test_reference_inventory` 2,
  `test_reference_overlap_error` 3, `test_reference_soft_budget` 4, `test_reference_links` 6, `test_doc_consistency`
  10, `test_shipped_links` 5, `test_check_instruction_text` 3, `test_check_naming` 7. A3.1 checks:
  `contracts/tool_contract.py` pass, `build_applicability_table --check` ok (the contract is unchanged),
  `skill_scripts --check` up to date, `reference_inventory --check` pass after regeneration, `check_naming` pass,
  `check_instruction_text` pass (17 rules, no finding), `check_layering` ok, `capability_map --check` ok,
  `check_wiring --since FORK` pass, `measure_entrypoints --no-cli` no over-budget, `insert_interpreter_guard --check`
  ok, `check_ownership` pass. Results in `$HUB/.hepstats/tmp/INF-3/r4fix-units.txt`.
- Studies: the fix touches no file of the study closure (`mcmc.py`, `evidence.py`, `toy_ensemble.py`,
  `tail_estimation.py`, `studies/`). Coverage: `test_reconstruction_old_recipes.py` is newly changed against FORK (a
  test file: whole-tree test scanners read it); every other changed file was already in the changed set. The
  step-10 list is rebuilt with `modlist2.py` at the final commit, which includes it. The redo requests -23, -25, -27
  and -29 are unaffected (FORK and a0e6c4f5b). No step-10 campaign was frozen (r5 first).

Round 5 (`$HUB/.hepstats/reviews/INF-3-step8-r5.md`, 2026-12-09, scope 28fa74495..11949c0f2): **ACCEPT conditional.**
B5 fixed (4 OK at 11949c0f2, 3 failures at 28fa74495; `old_recipe_results.json` untouched); N16 fixed (the 3 new
tests fail on the 28fa74495 code; card against card passes the same-data item, card against a spec form naming
`["ln n!"]` stays a documented conservative refusal); N17 fixed; no regression in B1-B4 or N10-N15; the 5 INF-3
modules 105 OK, 4 skipped; study closure unchanged since a0e6c4f5b. Conditions:
1. the redo campaigns reproduce the pass verdicts (evidence-gaussian, sbc-general: same preregs, seeds and code at
   a0e6c4f5b), and static-fork2 and units2-fork3 complete as the FORK baselines (units2-fork2 was closed as a site
   fault and replaced by units2-fork3);
2. the step-10 final static and units campaigns at the final commit show no new failure against units2-fork3, module
   by module, including `tests.contracts.test_reconstruction_old_recipes`.
- **N18 (non-blocking, follow-up outside INF-3):** the `_CARD_NLL` test pins the binding (the card's NLL against the
  spec-form builtin, and `_CARD_NLL` through the `evidence` output), not `model_spec`'s local label; a label-only
  edit inside `model_spec.from_document` passes (mutation M3), and that label has no consumer. Related:
  `ModelSpec.ledger_items()` on a card still emits `model-constant-terms` ("not declared") because it reads
  `doc["nll"]`; `bayes_diagnostics` does not call it. Follow-up for the `model_spec` owner: a public `CARD_NLL` used
  by `from_document`, `ledger_items` and `bayes_diagnostics.py`.
- Round-1 N4, N5, N7 and N8 stay deferred with their recorded reasons (accepted by r5).

## Step 0 default tools

## Test timings and optional modules
Login-node runs before freezing (lrun, 2026-12-08, the 77 class-1, class-2 and skill-iterating modules of the list; wall
times include waits for a shared lrun slot, so they are upper bounds): 74 OK at first run; 3 failed and were fixed:
- `tests.core.test_mcmc` (property `test_affine_map`, Hypothesis example a = 1, b = 2): R-hat changed by 1.0e-4 under
  x + 2.0 because the rounded shift flips near-ties of the folded draws |x - median|. The property is exact only
  for an exact map: the test now uses draws on the grid 2^-20, a = 2^e (|e| <= 6) and an integer b (rerun: 17 OK).
  The diagnostics are unchanged (they are the FORK code, moved verbatim).
- `tests.skills.hep_statistics.test_core_stats_guide` (`test_every_table_entry_has_a_route`): the new SKILL.md row
  names `sc/bayes_diagnostics.py posterior`; a `ROUTES` entry with a one-parameter posterior input was added (15 OK).
- `tests.skills.hep_statistics.test_cli_input_fuzz` (malformed-input cases of `import`): the fuzz fills a required
  option with "1", which `--format` refuses in argparse (no JSON); `FILL` gains `"--format": "emcee"`, and the
  malformed files are then refused with JSON, exit 2 (5 OK, 264 s of test time).
Slowest (wall, with slot waits): test_propagation_fit 681 s, test_acts_tracking 655 s, test_ci_plan 591 s,
test_propagation_fit_m1 303 s, test_propagation_fit_n2_breaktoys 274 s, test_check_layering 219 s. Optional modules:
`test_sampler_formats` real-package tests skip (emcee, PyMC/ArviZ, dynesty, UltraNest absent; option B).

Timings of the 4 new test modules for `tools/module_timings.json` (packages do not edit that file, A3.1; the
orchestrator adds them at the phase end). Login node, lrun, at 11949c0f2 (2026-12-09, "Ran ... in"):
`tests.core.test_mcmc` 3.6 s, `tests.core.test_evidence` 4.3 s, `tests.core.test_sampler_formats` 0.3 s,
`tests.skills.hep_statistics.test_bayes_inference` 116.8 s (32 tests; 38.3 s for its 21 tests on a batch node in
units2-head2). Without them `test_run_all_checks`' timing rule counts 4 more untimed modules (91 against 87 at FORK;
the rule fails at FORK too).

## Deferred metamorphic tests
None (T1 is integrated; INF-3 adds its own property and metamorphic tests).

## Batch runs
Prepared 2026-12-08 with block 5 (not yet submitted; resume file `$HUB/.hepstats/jobs/INF-3/resume.json`):
| request | kind | commit | campaign | resources | max core-hours | state |
|---|---|---|---|---|---|---|
| INF-3-static-fork-1 | full | 49eb6d038 | static-fork (run_all_checks --part static) | 8 CPU, 16000 MB, 2 h | 48 | requested |
| INF-3-static-head-2 | full | 85d3da7e7 | static-head | 8 CPU, 16000 MB, 2 h | 48 | requested |
| INF-3-units-fork-3 | pilot | 49eb6d038 | units-fork (261 modules, 24 chunks of 11, slowest dealt first) | 1 CPU, 2000 MB, 1 h | 49 | requested |
| INF-3-units-head-4 | pilot | 85d3da7e7 | units-head (same list and order) | 1 CPU, 2000 MB, 1 h | 49 | requested |
| INF-3-evidence-gaussian-5 | pilot | 85d3da7e7 | evidence-gaussian (120 items, 20 chunks of 6, seed 20261208) | 1 CPU, 2000 MB, 1 h | 41 | requested |
| INF-3-sbc-general-6 | pilot | 85d3da7e7 | sbc-general (8000 items, 40 chunks of 200, seed 20261209) | 1 CPU, 2000 MB, 1 h | 81 | requested |
| INF-3-evidence-gaussian2-7 | pilot | a0e6c4f5b | evidence-gaussian2 (`evidence_gaussian2.prereg.json`, 120 items, 20 chunks of 6, seed 202613001) | 1 CPU, 2000 MB, 1 h | 41 | requested |
| INF-3-sbc-general2-8 | pilot | a0e6c4f5b | sbc-general2 (`sbc_general2.prereg.json`, 8000 items, 40 chunks of 200, seed 202613011) | 1 CPU, 2000 MB, 1 h | 81 | requested |
| INF-3-units2-fork-9 | pilot | 49eb6d038 | units2-fork (683 modules, 49 chunks of 14, list v2) | 1 CPU, 2000 MB, 1 h | 99 | requested |
| INF-3-units2-head-10 | pilot | 85d3da7e7 | units2-head (same list and order) | 1 CPU, 2000 MB, 1 h | 99 | withdrawn (code changed in d832bc08e) |
| INF-3-evidence-gaussian2-11 | full | a0e6c4f5b | evidence-gaussian2, chunks c0001-c0019 | 1 CPU, 1000 MB, 20 min | 14 | requested |
| INF-3-sbc-general2-12 | full | a0e6c4f5b | sbc-general2, chunks c0001-c0039 | 1 CPU, 1000 MB, 20 min | 27 | requested |
| INF-3-static-head2-13 | full | d832bc08e | static-head2 (run_all_checks --part static) | 8 CPU, 16000 MB, 2 h | 48 | requested |
| INF-3-units2-head2-14 | pilot | d832bc08e | units2-head2 (the units2-fork-9 list and order) | 1 CPU, 2000 MB, 1 h | 99 | requested |
| INF-3-units2-fork-15 | full | 49eb6d038 | units2-fork, chunks c0001-c0048 | 1 CPU, 2000 MB, 30 min | 50 | withdrawn (no node exclusion; replaced by -20) |
| INF-3-units2-head2-16 | full | d832bc08e | units2-head2, chunks c0001-c0048 | 1 CPU, 2000 MB, 30 min | 50 | withdrawn (no node exclusion; replaced by -21) |
| INF-3-static-head2-17 | resubmit | d832bc08e | static-head2, chunk c0000 (reset), excluding hpa-wn06 | 8 CPU, 16000 MB, 2 h | 48 | requested |
| INF-3-evidence-gaussian2-18 | resubmit | a0e6c4f5b | evidence-gaussian2, chunks c0012-c0019 (reset), excluding hpa-wn06 | 1 CPU, 1000 MB, 20 min | 14 | requested |
| INF-3-sbc-general2-19 | resubmit | a0e6c4f5b | sbc-general2, chunks c0029-c0039 (reset), excluding hpa-wn06 | 1 CPU, 1000 MB, 20 min | 27 | requested |
| INF-3-units2-fork-20 | full | 49eb6d038 | units2-fork, chunks c0001-c0048, excluding hpa-wn06 | 1 CPU, 2000 MB, 30 min | 50 | requested |
| INF-3-units2-head2-21 | full | d832bc08e | units2-head2, chunks c0001-c0048, excluding hpa-wn06 | 1 CPU, 2000 MB, 30 min | 50 | requested |

Ended (from the campaign state files written by block 7, 2026-12-08): evidence-gaussian2-11 12 chunks done (c0001 to
c0011 and the pilot), 8 failed (c0012-c0019); sbc-general2-12 29 done, 11 failed (c0029-c0039); static-head2-13 its
single chunk c0000 failed; units2-fork-9 and units2-head2-14 pilots done. The 20 failures are the hpa-wn06 incident
below.

**Incident 2026-12-08, hpa-wn06 (site fault, A9.8).** 20 array tasks ended FAILED on hpa-wn06 with exit 0:53 (signal
53) after 2-8 s: static-head2 c0000 (8269502_0), evidence-gaussian2 c0012-c0019 (8269698_11 to _18), sbc-general2
c0029-c0039 (8270108_28 to _38). No stdout/stderr log was created and every failed chunk's output folder is empty;
Slurm could not open the output files, which points to the shared file system on that node. Every chunk that ran on
another node (wn11, wn12, wn15, wn16, wn20, wn23) completed with exit 0. Not a code fault. Source: the attempt records
in each campaign's `state.json` (host, native state, signal, elapsed time) and the orchestrator's sacct summary; this
package queried no scheduler. The adapter classes Slurm FAILED as `failed`, which it never resubmits on its own
(`needs-reset`); a `reset` is the user's action and block 5 sets `max_resets_per_chunk: 0`, so the adapter refuses it;
`submit --chunks` refuses chunks with attempts. No request was frozen for these chunks: a `KIND=resubmit` request
would resubmit nothing. Block 5 also has no option for `slurm.exclude_nodes`, which the adapter supports (rendered as
`#SBATCH --exclude=`). User decision needed: Open issues 3.

**User decision 2026-12-08 (A4 #14, relayed by the orchestrator): option A.** Applied the same day:
- `slurm.exclude_nodes: ["hpa-wn06"]` set in the configurations of static-head2, evidence-gaussian2, sbc-general2,
  units2-fork and units2-head2, and to be set in every future INF-3 configuration. `limits.max_resets_per_chunk` was
  raised from 0 to 1 in the first three only. Everything else is unchanged: resources, seeds, preregs, the other
  limits, and the bundles (the digests equal the earlier freezes: c7163ed3b167, e0f556d798d6, 63bb3d527d72,
  9ee4d59c9b7e, 4ea12a2e2fc0). Only the configuration hashes changed. Block 5 rewrites the configuration from
  site.json and has no exclude option, so the configurations were edited directly (backups under
  `$HUB/.hepstats/tmp/INF-3/cfg-backup-20261208T225447Z`), checked with `batch_campaign.py check-config`, frozen with
  block 5's own freeze command, and the requests appended with block 5's own request code (copied unchanged from
  `blocks/b5.sh`). No block or adapter file was edited.
- The 20 chunks were reset with `batch_campaign.py reset` (reason: the hpa-wn06 fault, reset authorised by the user).
- Dry runs (no scheduler call): `resubmit` lists exactly the 20 chunks as eligible, none blocked; `submit --chunks
  c0001..c0048` accepted for both units2 campaigns. Every rendered `job.sbatch` has `#SBATCH --exclude=hpa-wn06`.
- Requests: static-head2-17, evidence-gaussian2-18 and sbc-general2-19 (`resubmit`); units2-fork-20 and
  units2-head2-21 (`full`) replace units2-fork-15 and units2-head2-16, withdrawn before submission.

Results so far (collected by the orchestrator, 2026-12-08):
- static-fork-1 (49eb6d038): 30 pass, 0 fail, 2 skip (claude-plugin-validate, codex-plugin-load).
- static-head-2 (85d3da7e7): 29 pass, 1 fail (`naming`: 17 new INF-3 findings, fixed in d832bc08e), 2 skip. It is
  superseded by static-head2-13.
- Pilots units2-fork-9 (49eb6d038) and units2-head2-14 (d832bc08e), chunk c0000 (14 modules) on hpa-wn19: exit 0,
  435 s and 409 s, max RSS 260 MB and 133 MB, empty stdout and stderr, no NUL bytes. c0000 has the largest estimated
  time of the 49 chunks (886 s from the login-node timings; the next is 756 s), so the full requests use 30 min
  (about 4x the pilot) and keep the default 2000 MB (about 8x the pilot; other chunks hold other modules).
- Pilots evidence-gaussian2-7 and sbc-general2-8 (chunk c0000, a0e6c4f5b): both done on hpa-wn23, exit 0, empty
  stdout and stderr, no NUL bytes in the outputs or logs. Evidence: 47 s, max RSS 48 MB; items 0-5 (one per model, G10C
  with 4 x 12000 draws included), all primary and secondary tests pass, no error, no bridge_not_run. SBC: 62 s, max
  RSS 44 MB; 200 replications (50 per model), no error, none unconverged. Full requests sized from them: 1 CPU,
  1000 MB, 20 min (about 20x the time and memory seen); same prereg, seeds and bundle. hpa-wn23 is one of the
  nodes of the 2026-12-08 ceph fault; if it later shows ceph_write_problem, these chunks are redone under that ruling.

States after approval (2026-12-08): static-fork-1 and static-head-2 approved; units-fork-3 and units-head-4 rejected
(coverage; replaced by units2-fork-9 and units2-head-10, never run); evidence-gaussian-5 and sbc-general-6 rejected
(seeds; replaced by evidence-gaussian2-7 and sbc-general2-8 on the new preregs, never run). Lists:
`units2.list` and `modules2.tsv` replace `units.list` and `modules.tsv`.
The module list and its classes: `$HUB/.hepstats/INF-3/modules.tsv`; the chunk order: `$HUB/.hepstats/INF-3/units.list`.
At FORK the four new test modules (`test_mcmc`, `test_evidence`, `test_sampler_formats`, `test_bayes_inference`) do
not exist and fail to import; that is expected and is not a regression.

**Redo campaigns frozen 2026-12-09 (Open issues 4; orchestrator instruction: apply the 12-08 ruling strictly, freeze
now, independent of r4).** Each was prepared with block 5 (same list or prereg, same resources as the earlier
completed campaign, sized from its completed pilot; `max_resets_per_chunk` 0 as block 5 writes it). Block 5 cannot set
`slurm.exclude_nodes`, so after its freeze the configuration was edited by hand (`"exclude_nodes": ["hpa-wn06"]`;
backups `$HUB/.hepstats/tmp/INF-3/cfg-backup-20261209T*-<K>.batch.json`), checked with `check-config`, frozen again with
block 5's freeze command and the request appended with block 5's request code (`add_exclude.sh` and
`b5_request_part.sh` in `$HUB/.hepstats/tmp/INF-3/`, the latter extracted unchanged from `blocks/b5.sh`). Only the
configuration hash changes; the bundle digest is the same before and after. The first request of each pair was frozen
without the exclusion and is withdrawn before submission (superseded by the second). Dry runs (`submit` without
`--submit`, no scheduler call) render `#SBATCH --exclude=hpa-wn06` for all four.
| request | kind | commit | campaign | resources | max core-hours | config hash (without -> with exclusion) | bundle | state |
|---|---|---|---|---|---|---|---|---|
| INF-3-static-fork2-22 | full | 49eb6d038 | static-fork2 (check, `--layout static --shards 1 --jobs 2`) | 8 CPU, 16000 MB, 2 h | 48 | 0cc332d23052 | fe595cc0dc1e | withdrawn (no exclusion; replaced by -23) |
| INF-3-static-fork2-23 | full | 49eb6d038 | static-fork2 | 8 CPU, 16000 MB, 2 h | 48 | e3290fcaa879 | fe595cc0dc1e | requested |
| INF-3-units2-fork2-24 | pilot | 49eb6d038 | units2-fork2 (`units2.list`, 683 modules, 49 chunks of 14, seed 1; command identical to units2-fork) | 1 CPU, 2000 MB, 30 min | 50 | 401c9c041eda | 320fc8e6f01c | withdrawn (no exclusion; replaced by -25) |
| INF-3-units2-fork2-25 | pilot | 49eb6d038 | units2-fork2, chunk c0000 | 1 CPU, 2000 MB, 30 min | 50 | 6369eb1ee283 | 320fc8e6f01c | requested |
| INF-3-evidence-gaussian3-26 | pilot | a0e6c4f5b | evidence-gaussian3 (`evidence_gaussian2.prereg.json`, 120 items, 20 chunks of 6, seed 202613001) | 1 CPU, 1000 MB, 20 min | 14 | ba0c3e6d83aa | 09e8be87de7c | withdrawn (no exclusion; replaced by -27) |
| INF-3-evidence-gaussian3-27 | pilot | a0e6c4f5b | evidence-gaussian3, chunk c0000 | 1 CPU, 1000 MB, 20 min | 14 | a1836d276e8c | 09e8be87de7c | requested |
| INF-3-sbc-general3-28 | pilot | a0e6c4f5b | sbc-general3 (`sbc_general2.prereg.json`, 8000 items, 40 chunks of 200, seed 202613011) | 1 CPU, 1000 MB, 20 min | 27 | f9bc670f1fa4 | feb41ada4d32 | withdrawn (no exclusion; replaced by -29) |
| INF-3-sbc-general3-29 | pilot | a0e6c4f5b | sbc-general3, chunk c0000 | 1 CPU, 1000 MB, 20 min | 27 | 7b772d0e3631 | feb41ada4d32 | requested |

The study commands equal those of evidence-gaussian2 and sbc-general2 except the run-worktree folder; the module list
of units2-fork2 equals `units2.list` byte for byte. Pilots first (A9.5 item 5): static-fork2 is a check campaign (full
from the start); the full requests for units2-fork2, evidence-gaussian3 and sbc-general3 (chunks c0001 onward, same
resources) follow their pilots. Closed with the reason "chunks on nodes later drained with ceph_write_problem (user
ruling 2026-12-08 ~02:40Z)": static-fork, units2-fork, evidence-gaussian2 and sbc-general2 as evidence (replaced by the
four campaigns above; their results stay in the record for comparison). units2-head2 and static-head2 are superseded
by the step-10 final campaigns.

**Redo pilots lost to site faults, and re-frozen (2026-12-09).** Reported by the orchestrator (this package queried no
scheduler): INF-3-units2-fork2-25 (job 8298298, hpa-wn08) ended FAILED with exit 53 after 3 s and no logs, the
hpa-wn06 signature; INF-3-evidence-gaussian3-27 (job 8298377, hpa-wn21) ended with exit 1 after 9 s on a
PermissionError stat'ing `$HUB/.hepstats/jobs/hep-research.project.json` in `runner.py` (protected_refusal), a ceph
permission fault on that node. Neither is a code fault. By the ruling of 2026-12-08 (a chunk failed from a node or
file-system fault is not reset; a new campaign with the same list and resources), the campaigns **units2-fork2 and
evidence-gaussian3 are closed as site faults** (the orchestrator appends the ledger close rows). **Orchestrator A4 #14
decision 2026-12-09 (INF-3 only): `slurm.exclude_nodes` becomes `["hpa-wn06", "hpa-wn08", "hpa-wn21"]`** for every new
INF-3 configuration. Frozen the same way as the first redo set (block 5, then the exclusion by hand,
`check-config`, block 5's freeze command and request code; `add_exclude.sh` now writes the three nodes; bundle
unchanged by the edit; dry runs render `#SBATCH --exclude=hpa-wn06,hpa-wn08,hpa-wn21`):
| request | kind | commit | campaign | resources | max core-hours | config hash (without -> with exclusion) | bundle | state |
|---|---|---|---|---|---|---|---|---|
| INF-3-units2-fork3-30 | pilot | 49eb6d038 | units2-fork3 (`units2.list`, 683 modules, 49 chunks of 14, seed 1; command identical to units2-fork) | 1 CPU, 2000 MB, 30 min | 50 | bfeeb331452f | 351cf820376e | withdrawn (no exclusion; replaced by -31) |
| INF-3-units2-fork3-31 | pilot | 49eb6d038 | units2-fork3, chunk c0000 | 1 CPU, 2000 MB, 30 min | 50 | b04767f3c8c4 | 351cf820376e | requested |
| INF-3-evidence-gaussian4-32 | pilot | a0e6c4f5b | evidence-gaussian4 (`evidence_gaussian2.prereg.json`, 120 items, 20 chunks of 6, seed 202613001; command identical to evidence-gaussian2 but the run worktree) | 1 CPU, 1000 MB, 20 min | 14 | ff96f28d6b47 | cede8d5f649a | withdrawn (no exclusion; replaced by -33) |
| INF-3-evidence-gaussian4-33 | pilot | a0e6c4f5b | evidence-gaussian4, chunk c0000 | 1 CPU, 1000 MB, 20 min | 14 | 9b95f5346fe9 | cede8d5f649a | requested |

Collected: **static-fork2-23** (49eb6d038, hpa-wn14, 2026-12-09 09:39:51-09:47:54Z): complete, 30 pass, 0 fail, 2 skip.
Content scan (`scan2.py`): 7 files, no NUL, no bad JSON, no font error. Compared check by check with static-fork:
identical statuses and identical `detail` of all 32 checks (a deterministic baseline reproduced). Compared with
static-head2 (d832bc08e): identical statuses; the `detail` differences are the same four as static-fork vs
static-head2 (packaging_scan, reference_inventory, measure_entrypoints, naming), explained under Verification.
sbc-general3-29 is still with the queue.

**2-h ceph rule (user ruling 2026-12-09, A4 #14; replaces the "later shows ceph_write_problem" clause).** Applied by
`$HUB/.hepstats/INF-3/rule2h.py` to the drain history read at 10:07Z (`events-20261209b.txt`): a done chunk is
suspect if its node was drained with ceph_write_problem within 2 h after the chunk ended. Result: static-fork,
static-head2, units2-fork, units2-head2: none; evidence-gaussian2 c0000 and sbc-general2 c0000 (hpa-wn23, ended
13:10:53Z and 13:22:10Z, drain 14:54:51Z): suspect; static-fork2 c0000 (hpa-wn14): none so far, window open until
11:47:54Z, to be rechecked after it. Under the new ruling the 2026-12-09 drains of wn12, 15, 16, 19 and 20 (more
than 3 h after the chunks ended) no longer make chunks suspect. The redo campaigns submitted before the ruling still
run and are used, as the ruling says.

**Step 10: final campaigns frozen at the final commit a4151c5d3 (2026-12-09).** a4151c5d3 is the step-9 commit (on
top of the code commit 11949c0f2); later commits change only this record.
- Module list v3 (brief-common "Module lists" and "Step-10 readers"): `modlist2.py` rerun unchanged on the worktree at
  a4151c5d3 (`git diff --name-only 49eb6d038 a4151c5d3`, no extra files; fixed list = brief-common class 3 + step-10
  readers + UNC-4 `valreaders.list`; earlier list = all 683 modules of `units2.list`). Copies and outputs in
  `$HUB/.hepstats/INF-3/v3/` (`modlist2.py`, `fixed.list`, `old.list`, `modlist3.tsv`, `modlist2.excluded.tsv`,
  `modlist2.readers.tsv`, `timing.summ`, `order.py`, `units-final.tsv`, `units-final.list`). Result: 684 candidates
  (57 class 1, 573 class 2, 41 class 3, 9 `--help` runners, 4 fixed list), the same set as list v2 plus
  `skills/hep-computing/assets/event-display/test_page.py`, left out for the v2 reason (a CLI browser check of a
  built bundle that needs BUNDLE_DIR, Playwright and Chromium, not a unittest module). The other 184 exclusions are
  identical to `units2.excluded.tsv` (reasons there). The newly changed files after list v2 are covered:
  `tests/contracts/test_reconstruction_old_recipes.py` (class 1 for itself; whole-tree test scanners
  `test_pyproject`, `test_subprocess_timeouts` in), `VALIDATION.md` readers (`test_acts_tracking`,
  `test_calo_records`, `test_photon_likelihood_records`, `docs.dev.cr-propagation.test_workflow_check`) and the
  CHANGELOG and reference readers (`test_reference_inventory`, `test_reference_soft_budget`, `test_handoffs`,
  `test_documented_output_claims`, `test_shipped_links`, `test_doc_consistency`, `test_reference_links`,
  `test_check_packaging_size`). `sci-fixes.json` is unchanged, so `test_run_required_backends` is not added for that
  reason.
- `tests.adapters.test_batch_privacy` (about 506 s) runs alone as a single-chunk campaign (brief-common); the other
  682 modules run in units-final, 49 chunks of 14, ordered slowest first to the lightest chunk with each module's
  worst observed "Ran ... in" time over every collected campaign log, `tools/module_timings.json` and the 2026-12-09
  login runs, plus 3 s (1 module without any timing: 30 s); estimated largest chunk 899 s, total 29,577 s.
- Frozen with block 5, then `exclude_nodes ["hpa-wn06", "hpa-wn08", "hpa-wn21"]` added by hand (`add_exclude.sh`,
  `check-config`, block 5's freeze command and request code); bundles unchanged by the edit; dry runs render
  `#SBATCH --exclude=hpa-wn06,hpa-wn08,hpa-wn21`; every run worktree is at a4151c5d3.
| request | kind | campaign | resources | max core-hours | config hash (without -> with exclusion) | bundle | state |
|---|---|---|---|---|---|---|---|
| INF-3-static-final-34 | full | static-final (check, `--layout static --shards 1 --jobs 2`) | 8 CPU, 16000 MB, 2 h | 48 | 93ece460def7 | 03f4525c5347 | withdrawn (no exclusion; replaced by -35) |
| INF-3-static-final-35 | full | static-final | 8 CPU, 16000 MB, 2 h | 48 | 0a464980c27d | 03f4525c5347 | requested |
| INF-3-units-final-36 | pilot | units-final (682 modules, 49 chunks of 14, seed 1) | 1 CPU, 2000 MB, 30 min | 50 | a693ae230fc5 | a7fd4e2d3320 | withdrawn (no exclusion; replaced by -37) |
| INF-3-units-final-37 | pilot | units-final, chunk c0000 | 1 CPU, 2000 MB, 30 min | 50 | b40f76ba93f1 | a7fd4e2d3320 | requested |
| INF-3-batch-privacy-final-38 | pilot | batch-privacy-final (`tests.adapters.test_batch_privacy`, 1 chunk) | 1 CPU, 2000 MB, 1 h (S6 pilot; its own pilot under the single-chunk ruling) | 3 | 6eae466fa2f9 | 539dbea06ef9 | withdrawn (no exclusion; replaced by -39) |
| INF-3-batch-privacy-final-39 | pilot | batch-privacy-final | 1 CPU, 2000 MB, 1 h | 3 | b95ed6253951 | 539dbea06ef9 | requested |
- Comparison plan (r5 condition 2): static-final against static-fork2; units-final plus batch-privacy-final against
  units2-fork3 (the same 683 modules), module by module, with no new failure allowed, including
  `tests.contracts.test_reconstruction_old_recipes`. Each collected chunk gets the content scan and the 2-h ceph rule.
- Merge note (orchestrator, 2026-12-09): integration now holds TST-1 (076f6f53c); the `LATER_CONTRACTS` line of
  11949c0f2 conflicts there and the orchestrator resolves it by keeping both sides. Not rebased.

**User decision 2026-12-09 ~11:00Z (A4 #14): eight-node exclusion; requests re-frozen (record-only, 2026-12-09).**
Every new hep-statistics configuration gets `slurm.exclude_nodes ["hpa-wn06", "hpa-wn07", "hpa-wn08", "hpa-wn09",
"hpa-wn21", "hpa-wn22", "hpa-wn23", "hpa-wn24"]` (it replaces the INF-3-only three-node list); since the 12-09 drains
these nodes fail jobs within seconds. `add_exclude.sh` now writes the eight nodes. Reported by the orchestrator:
units2-fork3-31 failed on hpa-wn23 (PermissionError on ceph, a site fault; closed in the ledger by the orchestrator);
evidence-gaussian4-33 and sbc-general3-29 pilots completed; -35, -37 and -39 were never submitted.
- Pilot checks (sbc-general3 c0000 on hpa-wn14, 66 s, max RSS 49 MB; evidence-gaussian4 c0000 on hpa-wn13, 63 s, max
  RSS 108 MB; exit 0, no runner error): content scan clean (`scan2.py`: no NUL, no bad JSON, no font error); counts
  identical to c0000 of sbc-general2 and evidence-gaussian2 (items 0-200 and 0-6; the expected bit-for-bit
  reproduction); 2-h rule: no drain so far (events read 11:48:46Z); the windows stay open until 12:14:05Z (sbc-general3 c0000, hpa-wn14) and 12:26:45Z (evidence-gaussian4 c0000, hpa-wn13), to be rechecked at collection. Full requests use the pilots' resources (1 CPU, 1000 MB, 20 min:
  about 18x the time and 9x the memory seen).
- static-fork2 under the 2-h rule (window closed 11:47:54Z): **not suspect** (events read 11:48:46Z, `events-20261209d.txt`: hpa-wn14 has no ceph_write_problem drain after the chunk ended at 09:47:54Z; its last drain ended 07:58:59Z). static-fork2 stands as the FORK static baseline.
- The final-commit campaigns: only the configuration changed (exclusion edited, `check-config`, block 5's freeze
  command and request code); bundles unchanged. units2-fork4 and the two full study requests: block 5, then
  `add_exclude.sh`. Dry runs (no scheduler call) of all six render
  `#SBATCH --exclude=hpa-wn06,hpa-wn07,hpa-wn08,hpa-wn09,hpa-wn21,hpa-wn22,hpa-wn23,hpa-wn24`.
| request | kind | commit | campaign | resources | max core-hours | config hash | bundle | state |
|---|---|---|---|---|---|---|---|---|
| INF-3-static-final-35 | full | a4151c5d3 | static-final | 8 CPU, 16000 MB, 2 h | 48 | 0a464980c27d | 03f4525c5347 | withdrawn (three-node list; replaced by -40) |
| INF-3-units-final-37 | pilot | a4151c5d3 | units-final | 1 CPU, 2000 MB, 30 min | 50 | b40f76ba93f1 | a7fd4e2d3320 | withdrawn (replaced by -41) |
| INF-3-batch-privacy-final-39 | pilot | a4151c5d3 | batch-privacy-final | 1 CPU, 2000 MB, 1 h | 3 | b95ed6253951 | 539dbea06ef9 | withdrawn (replaced by -42) |
| INF-3-static-final-40 | full | a4151c5d3 | static-final | 8 CPU, 16000 MB, 2 h | 48 | 0538b8fba424 | 03f4525c5347 | requested |
| INF-3-units-final-41 | pilot | a4151c5d3 | units-final, chunk c0000 | 1 CPU, 2000 MB, 30 min | 50 | 12de690693fc | a7fd4e2d3320 | requested |
| INF-3-batch-privacy-final-42 | pilot | a4151c5d3 | batch-privacy-final (single chunk) | 1 CPU, 2000 MB, 1 h | 3 | c879a2dd0280 | 539dbea06ef9 | requested |
| INF-3-units2-fork4-43 | pilot | 49eb6d038 | units2-fork4 (`units2.list`, 683 modules, 49 chunks of 14) | 1 CPU, 2000 MB, 30 min | 50 | 5f45d5f1497a | 246eabac375b | withdrawn (no exclusion; replaced by -44) |
| INF-3-units2-fork4-44 | pilot | 49eb6d038 | units2-fork4, chunk c0000 | 1 CPU, 2000 MB, 30 min | 50 | bca3d0dd26fd | 246eabac375b | requested |
| INF-3-sbc-general3-45 | full | a0e6c4f5b | sbc-general3, chunks c0001-c0039 | 1 CPU, 1000 MB, 20 min | 27 | f9bc670f1fa4 | feb41ada4d32 | withdrawn (block 5 config without the exclusion; replaced by -46) |
| INF-3-sbc-general3-46 | full | a0e6c4f5b | sbc-general3, chunks c0001-c0039 | 1 CPU, 1000 MB, 20 min | 27 | 3a9a33ae09a3 | feb41ada4d32 | requested |
| INF-3-evidence-gaussian4-47 | full | a0e6c4f5b | evidence-gaussian4, chunks c0001-c0019 | 1 CPU, 1000 MB, 20 min | 14 | ff96f28d6b47 | cede8d5f649a | withdrawn (replaced by -48) |
| INF-3-evidence-gaussian4-48 | full | a0e6c4f5b | evidence-gaussian4, chunks c0001-c0019 | 1 CPU, 1000 MB, 20 min | 14 | b4a1a036c992 | cede8d5f649a | requested |
- The earlier withdrawn -34, -36 and -38 stay withdrawn. units2-fork3 is closed as a site fault (hpa-wn23); the FORK
  units baseline for r5 condition 1 and the step-10 comparison is now units2-fork4 (same list and resources).

**Approver result 2026-12-09 (relayed by the orchestrator).** APPROVED and submitted: static-final-40,
batch-privacy-final-42, sbc-general3-46, evidence-gaussian4-48. **REJECTED (first rejection of each campaign):
units-final-41 and units2-fork4-44**: item 6, throttle 49 is above the limit of 25 for targeted-modules campaigns
(and the global sum would exceed 200); -41 also fails item 5: as a new campaign (not a redo) its pilot must be at the
S6 pilot resources (1 CPU, 2000 MB, 01:00:00). Both campaigns are closed unrun.
Re-frozen as new campaigns, the same 682-module list in the same order on both sides
(`$HUB/.hepstats/INF-3/v3/units-final2.list`: `units-final.tsv` reordered by `order.py` for chunks of 28; the same set
as `units-final.list`), CHUNK 28, so 25 chunks and throttle 25 come from block 5 itself (no hand edit except
`exclude_nodes`), at the S6 pilot resources 1 CPU, 2000 MB, 01:00:00 (block 5 defaults, RES unset). Estimated largest
chunk 1208 s (worst observed times plus 3 s), a factor 3 under the 1 h limit; total 29,577 s. Then the eight-node
exclusion by hand, `check-config`, block 5's freeze command and request code; bundles unchanged by the edit.
Self-check before returning: item 5, both are pilots of new campaigns at 1/2000/01:00:00 (rendered
`--time=01:00:00 --cpus-per-task=1 --mem=2000M`); item 6, `throttle` 25 in both configurations and `--array=0-0%25`
in the dry runs; max core-hours 51 each; the two `--list` arguments are identical (diff); run worktrees at a4151c5d3
and 49eb6d038.
| request | kind | commit | campaign | resources | max core-hours | config hash | bundle | state |
|---|---|---|---|---|---|---|---|---|
| INF-3-units-final-41 | pilot | a4151c5d3 | units-final (49 x 14) | 1 CPU, 2000 MB, 30 min | 50 | 12de690693fc | a7fd4e2d3320 | rejected (items 5, 6); closed |
| INF-3-units2-fork4-44 | pilot | 49eb6d038 | units2-fork4 (49 x 14) | 1 CPU, 2000 MB, 30 min | 50 | bca3d0dd26fd | 246eabac375b | rejected (item 6); closed |
| INF-3-units-final2-49 | pilot | a4151c5d3 | units-final2 (682 modules, 25 x 28) | 1 CPU, 2000 MB, 1 h | 51 | 5b065a52933c | 73d4f38f86fc | withdrawn (no exclusion; replaced by -50) |
| INF-3-units-final2-50 | pilot | a4151c5d3 | units-final2, chunk c0000 | 1 CPU, 2000 MB, 1 h | 51 | a47d0ff98c45 | 73d4f38f86fc | requested |
| INF-3-units2-fork5-51 | pilot | 49eb6d038 | units2-fork5 (the same list and order) | 1 CPU, 2000 MB, 1 h | 51 | 3ce3c7b3475c | 4c5b80667ff6 | withdrawn (no exclusion; replaced by -52) |
| INF-3-units2-fork5-52 | pilot | 49eb6d038 | units2-fork5, chunk c0000 | 1 CPU, 2000 MB, 1 h | 51 | 8614b9c47edc | 4c5b80667ff6 | requested |
- `tests.adapters.test_batch_privacy` is not in the 682: at HEAD it runs as batch-privacy-final-42; its FORK result is
  units2-fork c0019 (hpa-wn11, `Ran 4 tests in 113.870s`, OK; not suspect under either ceph rule). Comparison for r5
  condition 2: static-final against static-fork2; units-final2 against units2-fork5 module by module, and
  batch-privacy-final against units2-fork's `test_batch_privacy`.

**Collected 2026-12-09 12:30Z (block 7, orchestrator): static-final-40, batch-privacy-final-42, sbc-general3 (full
-46 with pilot c0000), evidence-gaussian4 (full -48 with pilot c0000); pilots units-final2-50 c0000 (done 12:30:37Z)
and units2-fork5-52 c0000 (done 12:35:47Z, read from the campaign files at 12:38Z).** Evaluated by the package.
- **Content scan** (`scan2.py`, all chunks): static-final 7 files, batch-privacy-final 5, sbc-general3 160 (40 chunks),
  evidence-gaussian4 80 (20 chunks), units-final2 32, units2-fork5 32: no NUL, no truncated unittest log, no empty or
  bad JSON, no font error; every final attempt `done`, no earlier attempt. The script still flags hosts of its old
  fixed list (hpa-wn13, hpa-wn19: sbc-general3 c0026-c0039 and evidence-gaussian4 c0000, c0009-c0019); that list
  predates the 2-h ruling and is not a criterion under it.
- **2-h rule** (`rule2h.py`, events refreshed 12:31Z, `$HUB/.hepstats/INF-3/events-20261209e.txt`; the last
  `ceph_write_problem` drains start 07:33-07:35Z, none since): **no chunk suspect**. Windows still open at 12:32Z,
  to recheck before the r5 condition is reported met: static-final c0000 (hpa-wn14) until 14:09:43Z,
  batch-privacy-final c0000 (hpa-wn16) 14:10:06Z, sbc-general3 c0001-c0039 until 14:14:28Z, evidence-gaussian4
  c0001-c0019 until 14:19:40Z, units-final2 c0000 (hpa-wn15) 14:30:37Z, units2-fork5 c0000 (hpa-wn20) 14:35:47Z.
  The pilot windows of sbc-general3 c0000 (12:14:05Z) and evidence-gaussian4 c0000 (hpa-wn13, 12:26:45Z) are closed:
  not suspect. sinfo shows hpa-wn22 drained for ceph now (in the exclusion; no INF-3 chunk ran there).
- **Study verdicts (redo campaigns, r5 condition 1).** Merged files `sbc-general3.merged.json` and
  `evidence-gaussian4.merged.json`: status complete, 40/40 and 20/20 chunks (pilot c0000 included), no problems, no
  provenance warnings. The merged counts are **identical** (Python equality of the whole `merged` dictionary) to
  sbc-general2 and evidence-gaussian2. The studies' own `verdict` commands (run worktree at a0e6c4f5b) against
  `sbc_general2.prereg.json` and `evidence_gaussian2.prereg.json` give **pass** for both, and the verdict JSON is
  byte-identical to the *2 verdicts (`cmp`; files under `$HUB/.hepstats/tmp/INF-3/verdict-1230/`): evidence 120/120
  primary and 120/120 secondary, bridge_not_run 0, errors 0; SBC chi-square 18.58, 13.16, 13.20, 15.08 (critical
  35.399), NORMAL_NARROW 569.42 rejects as required, power 1.00, LINE 1 unconverged (`unconverged_rule`). No
  difference, so no finding. The pass verdicts are no longer pending (VALIDATION appended).
- **static-final (a4151c5d3) against static-fork2 (FORK):** 32 checks, 30 pass, 2 skip on both, the same status
  check by check. `detail` differences: `reference_inventory` size warnings (core-stats-commands.md 80144 -> 82809 B;
  new warning inference-recipes.md 27727 B > 24 KB, warnings only, as explained under Verification),
  `packaging_scan` files 5908 -> 5925 (no finding), `measure_entrypoints` hep-statistics SKILL.md 11368 -> 11415 B
  (within the budget), `naming` entity and satisfied counts grown (no new finding, no violation added: 990 violated,
  990 known gaps, both sides); the rest is timing. These are the four differences seen for static-head2; against
  static-head2 (d832bc08e) static-final differs only in the inference-recipes.md size (26599 -> 27727 B) and the naming
  counts. No new failure.
- **batch-privacy-final (a4151c5d3, hpa-wn16) against units2-fork c0019 (FORK, hpa-wn11):**
  `tests.adapters.test_batch_privacy` Ran 4 tests, OK on both (255.5 s vs 113.9 s; the time is well under the
  01:00:00 limit). No new failure.
- **Pilots units-final2 c0000 and units2-fork5 c0000:** the same 28 modules, the same result module by module
  (25 OK, 2 OK skipped=1, 1 OK skipped=2 on both); wall 521 s (HEAD) and 604 s (FORK) against 1292 s estimated
  for this chunk from the worst observed module times (the largest chunk estimate recomputed per 28-module slice is
  1292 s; `order.py` printed 1208 s). Largest max RSS of any units chunk so far 754 MB (units2-head2). Full
  resources therefore kept at the pilot's 1 CPU, 2000 MB, 01:00:00 (factor >= 2.8 on time over the conservative
  estimate, 2.6 on memory).
- **Full requests** (block 5 KIND=full, CHUNKS c0001-c0024, RES "1 2000 01:00:00"; then `add_exclude.sh`; dry runs
  `--array=0-23%25`, the eight-node `--exclude`, `--time=01:00:00 --cpus-per-task=1 --mem=2000M`; throttle 25 from
  block 5; max 51 jobs and 51 core-hours each; INF-3 throttle sum 50):
| request | kind | commit | campaign | resources | max core-hours | config hash | bundle | state |
|---|---|---|---|---|---|---|---|---|
| INF-3-units-final2-53 | full | a4151c5d3 | units-final2 c0001-c0024 | 1 CPU, 2000 MB, 1 h | 51 | 5b065a52933c | 73d4f38f86fc | withdrawn (no exclusion; replaced by -54) |
| INF-3-units-final2-54 | full | a4151c5d3 | units-final2 c0001-c0024 | 1 CPU, 2000 MB, 1 h | 51 | a47d0ff98c45 | 73d4f38f86fc | requested |
| INF-3-units2-fork5-55 | full | 49eb6d038 | units2-fork5 c0001-c0024 | 1 CPU, 2000 MB, 1 h | 51 | 3ce3c7b3475c | 4c5b80667ff6 | withdrawn (no exclusion; replaced by -56) |
| INF-3-units2-fork5-56 | full | 49eb6d038 | units2-fork5 c0001-c0024 | 1 CPU, 2000 MB, 1 h | 51 | 8614b9c47edc | 4c5b80667ff6 | requested |
  The full configurations hash equal to the pilots' (same resources, throttle and exclusion).

**Collected 2026-12-09 (block 7, orchestrator): units-final2-54 and units2-fork5-56 complete**, 48 chunks, no failed
job; with the pilots, 25/25 chunks each. Largest module time 518 s (F) and 500 s (FORK). Evaluation under
Verification (step-10 final campaigns): no chunk suspect, no new failure.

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

2. **Stopped 2026-12-08 (user request relayed by the orchestrator); approval results of the six requests.** The tree is
   clean; no prereg was edited after its commit; no freeze or run was started after the stop.
   - INF-3-static-fork-1 and INF-3-static-head-2: approved but NOT submitted (the orchestrator stopped the queue first).
   - INF-3-units-fork-3 and INF-3-units-head-4: rejected on item 7 (coverage), first rejection. The list missed:
     modules whose import closure reaches `core/stats/applicability.py` (it reads the regenerated
     `core/stats/applicability_table.json`; through poisson_diagnostics, statistical_toys, likelihood_limits, resample,
     tail_estimation, contracts.validate, contracts.tool_contract; about 269 per the approver; a static import of a
     loader counts even if it is not called, user decision for TST-1 2026-12-08), every `contracts/design.py`
     `Registry()` / `recipe_semantics` user (the new `bayes_diagnostics.json` contract), tests running such tools as
     subprocesses (test_stats_likelihood_limits, test_sensitivity_and_gof, test_hep_detector_audit, test_script_guards),
     and in-function chains to `bayes_diagnostics.py` / `mcmc.py` (test_p2_slim_fit and tests.examples.test_pbar_r2_setup1
     via p2_likelihood -> propagation_fit; test_crflux_job via test_cr_propagation -> usine_two_dataset_family_study ->
     propagation_fit). Pending: rebuild the list from the full closure (treat every module that names a changed data
     file as changed; follow in-function, importlib, sys.path and subprocess-script edges), give a reason for every
     exclusion, re-chunk to < 1 h per chunk at throttle <= 50, freeze `units2-fork` and `units2-head` (same list), pilots
     first.
   - INF-3-evidence-gaussian-5 and INF-3-sbc-general-6: rejected on item 7 (seeds). The seed bases overlap: evidence
     uses 20261208/09/10, SBC 20261209/10 (+k, +100+k), the SBC power seed 20261210 equals POISSON's seed + 1, and both
     collide with INF-2 (bca_coverage 20261207 + k, block_coverage 20261208 + k). **User decision (A4 #5, 2026-12-08):**
     commit NEW preregistration files with the same rules, thresholds and counts, changing only the seed bases, chosen
     disjoint (every base + offset stream, `toy_seed` hashes (base, index), so distinct bases give distinct streams)
     from each other and from every earlier package's preregs on the integration and all package branches; keep the
     old prereg files unedited, marked superseded (here) before any run. **The 2026-12-08 files
     `studies/INF-3/evidence_gaussian.prereg.json` and `sbc_general.prereg.json` are superseded and were never run.**
     Pending: the new preregs (a scan of the 14 prereg files on all branches found bases 20261207 to 20263001 plus
     offsets up to about +100 c + 75; new bases far outside that range are intended), fix the `sbc_general.py`
     docstring (still says 4 x 1000 draws), then freeze the pilots `evidence-gaussian2` and `sbc-general2`.
   - **Done (resumed 2026-12-08).** Coverage: list v2 (683 modules, Verification), frozen as units2-fork-9 (FORK) and
     units2-head-10 (85d3da7e7). Seeds: commit a0e6c4f5b adds `studies/INF-3/evidence_gaussian2.prereg.json` and
     `sbc_general2.prereg.json`, identical to the first files except the seed bases and three documentation fields
     (`supersedes`, `seed_streams`, `seed_disjointness`): evidence 202613001 (+1 MCMC, +2 bridge), SBC 202613011 + k
     (k = 0..3), sampler 202613111 + k, power 202613051. Range scanned (every prereg on `hepstats/integration` and the
     other 28 `hepstats/*` branches, INF-1 and INF-2 included, with in-study offsets): 20261207 to 20263001 (largest
     R2 20261207 + 100 c + 50, c <= 16; INF-1 pyhf_toy_cls 20261238 + 100 c + 75, c <= 10; INF-1 inner seeds 20261718 to
     20261732; TST-1 uniformity3 20263001) and raw seeds 0 to 44, 777, 20261299; the 9-digit INF-3 range 202613001 to
     202613114 meets none of them and no two INF-3 bases coincide (`toy_seed` hashes "hep-research-toy:{base}:{index}"
     with SHA-256). Study docstrings name the new files; `sbc_general.py` says 4 x 4000 kept draws. **The first files
     `evidence_gaussian.prereg.json` and `sbc_general.prereg.json` stay unedited, are superseded and were never run.**
     Before the commit, a smoke run on the login node (SBC items 0-3, evidence item 0, outputs discarded under
     `$HUB/.hepstats/tmp/INF-3`) checked that the new files load; the files were not changed after it. Pilots frozen at
     a0e6c4f5b: evidence-gaussian2-7 and sbc-general2-8.

3. **A4 #14: 20 chunks failed on hpa-wn06 (2026-12-08; Batch runs, incident).** **Resolved 2026-12-08: the user
   chose option A; applied as recorded under Batch runs.** The chunks are static-head2 c0000,
   evidence-gaussian2 c0012-c0019 and sbc-general2 c0029-c0039, all at their first attempt. The cause is the site, not
   the code. The adapter cannot resubmit them under the current configurations (`failed` needs a reset, and
   `max_resets_per_chunk` is 0). Options for the user:
   - A (recommended): the user resets the 20 chunks with the reason "hpa-wn06 file-system fault, 2026-12-08" after
     allowing one reset per chunk (`limits.max_resets_per_chunk` 1 in the three configurations; a limits change, so
     the user's call), with `slurm.exclude_nodes: ["hpa-wn06"]` added to the same configurations; the package then
     freezes `KIND=resubmit` requests (same campaigns, bundles, seeds and resources; only the chunks above), and the
     merged results combine the completed chunks with the redone ones. Block 5 needs an exclude option (or the
     orchestrator edits the configuration before the freeze); either way the configuration hash changes, the
     resources hash does not.
   - B: new campaigns for the failed chunks only (static-head3 at d832bc08e; the study chunks with the same prereg,
     seeds and item ranges) excluding hpa-wn06, merged with the completed chunks of the old campaigns; needs a merge
     across campaigns, which block 7 does not do.
   - C: an administrator drains hpa-wn06 (sinfo still shows it idle with no reason), then A without the exclusion.
   - Until hpa-wn06 is excluded or drained, any new request (units2-fork-15, units2-head2-16) may also land on it;
     their chunks would then end in the same unrecoverable state.


4. **Suspect chunks after the 2026-12-09 ceph drains (2026-12-09; Verification, step-7 campaign results).** By the
   user ruling of 2026-12-08 ~02:40Z, chunks on nodes that later showed ceph_write_problem are suspect and are redone
   as new campaigns (same list, prereg, seeds and resources, new configuration hash, pilot then full); the suspect
   campaigns are closed with that reason. No limit or criterion changes. Suspect: static-fork c0000, units2-fork
   c0000, units2-head2 c0000, evidence-gaussian2 11 of 20 chunks, sbc-general2 30 of 40 chunks. Planned redo (to be
   frozen when the orchestrator resumes the package; not frozen now, as instructed):
   - `static-fork2` at FORK 49eb6d038 (MODE=check, same WARGS and resources as static-fork): the FORK baseline that
     static-final will be compared with.
   - `units2-fork2` at FORK, the `units2.list` order (683 modules, 49 chunks of 14, 1 CPU, 2000 MB, 30 min): the
     FORK baseline for units-final. Only c0000 of units2-fork is suspect, but the ruling asks for a new campaign
     with the same list, and block 7 does not merge across campaigns.
   - `evidence-gaussian3` and `sbc-general3` at a0e6c4f5b with the unchanged files `evidence_gaussian2.prereg.json`
     and `sbc_general2.prereg.json` (same seeds, items, chunking and resources). The studies are deterministic:
     chunk c0000 of both reproduced bit for bit on the login node, so the redo should give identical merged counts;
     any difference is itself a finding. Alternatively the studies can run at the final commit F, since the study
     closure is unchanged in behaviour (renames only), and that would also show the final code reproduces them.
   - The HEAD-side static-head2 and units2-head2 need no redo: the step-10 final campaigns at F replace them.
   - Every new configuration gets `slurm.exclude_nodes: ["hpa-wn06"]` (resume.json `config_rule`).
   - The 2026-12-09 drains hit most worker nodes (wn07, 09, 10, 12-16, 19, 20, 23-27), so a finer rule (for example
     a time window between the run and the drain) would be a user decision (A4 #14); the package applies the ruling
     as written.

   - **Frozen 2026-12-09** (orchestrator: apply the ruling strictly, no narrower rule): INF-3-static-fork2-23 (full),
     INF-3-units2-fork2-25, INF-3-evidence-gaussian3-27 and INF-3-sbc-general3-29 (pilots), all with
     `exclude_nodes: ["hpa-wn06"]` (Batch runs). Requests -22, -24, -26 and -28 are withdrawn (frozen before the
     exclusion was added). The planned redo above is otherwise unchanged; the study redo runs at a0e6c4f5b.
   - **2026-12-09, later:** units2-fork2 (-25, hpa-wn08) and evidence-gaussian3 (-27, hpa-wn21) closed as site
     faults; replaced by units2-fork3-31 and evidence-gaussian4-33 (pilots) with `exclude_nodes ["hpa-wn06", "hpa-wn08",
     "hpa-wn21"]` (orchestrator A4 #14 decision; Batch runs). static-fork2-23 collected and equal to static-fork.
     **When sbc-general3's pilot (-29, frozen with hpa-wn06 only) is in, its full request must carry the three-node
     exclusion** (block 5, then `add_exclude.sh`); likewise every later INF-3 configuration (full requests of
     units2-fork3 and evidence-gaussian4, step-10 campaigns). Under the 2-h rule only evidence-gaussian2 c0000 and
     sbc-general2 c0000 would now be suspect; the redo campaigns continue as the ruling says.

5. **Regression `tests.contracts.test_reconstruction_old_recipes` (2026-12-09; Verification).** OK at FORK, 3
   failures at d832bc08e and at 28fa74495: the new `contracts/tool_contracts/bayes_diagnostics.json` is not
   classified in `LATER_CONTRACTS`. Fix after the r4 verdict: one line in the test,
   `LATER_CONTRACTS = LATER_CONTRACTS | {"bayes_diagnostics.json"}  # hep-statistics INF-3 (applicability declared)`,
   as INF-2 did for `resample.json` (no re-recording of `old_recipe_results.json`); checked in memory, all 4 tests
   pass. That is a code commit after 28fa74495, so it needs a step-8 look, and the step-10 campaigns must run at the
   commit that holds it. The units2 list missed no module (the module was in the list and ran); the login-node runs
   before freezing did not include it.
   - **Fixed in 11949c0f2 (2026-12-09, after the r4 verdict, which raised it as B5)**: the module passes (4 OK).
   - **2026-12-09 ~11:00Z:** user decision (A4 #14): the eight-node exclusion `["hpa-wn06", "hpa-wn07", "hpa-wn08",
     "hpa-wn09", "hpa-wn21", "hpa-wn22", "hpa-wn23", "hpa-wn24"]` replaces the three-node list for every new
     configuration. units2-fork3 closed as a site fault (hpa-wn23); replaced by units2-fork4-44. Full study requests
     sbc-general3-46 and evidence-gaussian4-48 and the final-commit requests -40, -41, -42 carry the eight nodes
     (Batch runs). static-fork2 is not suspect under the 2-h rule.
   - **Approver, 2026-12-09:** units-final-41 and units2-fork4-44 rejected (throttle above 25; -41 also not at S6
     pilot resources), first rejection each; re-frozen as units-final2-50 and units2-fork5-52 (25 chunks of 28,
     throttle 25, 1/2000/01:00:00, eight-node exclusion). A second rejection would go to the user (A4 #14).
   - **Collected 2026-12-09 12:30Z:** no chunk of static-final, batch-privacy-final, sbc-general3, evidence-gaussian4
     or the two units pilots is suspect under the 2-h rule (windows open until 14:09-14:36Z, recheck at the next
     collection). The redo campaigns reproduce the *2 counts exactly; both study verdicts pass (r5 condition 1
     met, subject to the open windows). Remaining for r5 condition 2: units-final2-54 and units2-fork5-56.
   - **Step 10 complete (2026-12-09, scan at 13:11Z):** all step-10 and redo campaigns collected; no chunk suspect under the
     2-h rule at 13:11Z; the remaining windows close by 15:08:53Z and need one recheck (`rule2h.py` with fresh
     `sacctmgr` events) before integration. Issue otherwise closed.

## Follow-up FIX-INF1-LEDGER (gate 2, note N1) (2026-12-09, appended)

`test_bayes_inference.test_artifact_carries_the_ledger` checked that the artifact validates but never called the
publication gate. Added (same style as TST-2/INF-4 `Ledger.test_route_reaches_the_artifact_and_the_gate_summary`):
`publication_gate(doc)["ledger_summary"]` holds exactly the calibrated `prior-sensitivity` item
(`applicability:prior_uniform_c`, the only item of the posterior run that is not a plain pass) and no `gate.ledger*`
reason fires (the gate's other reasons, `gate.not_observed_data` and `gate.model_provenance_missing`, follow from the
synthetic label and the missing model reference). No defect found; no behaviour change.
