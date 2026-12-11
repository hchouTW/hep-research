# MOD-4 Library of signal and resolution shapes

- Spec: Part B §6.4 MOD-4 (phase 3, order 3.1; depends on R1b, and R6b under A5.1; P1; layer L1; goals G, C);
  A5.2 row (coordination: hep-detector `calorimeter_resolution.py` shape functions, `resolution-shape-models.md`);
  §7.1-§7.4; Appendix C (`shapes.py`, L1); Appendix D rows (Crystal Ball, GaussExp; Voigtian; Novosibirsk, Johnson SU,
  Argus; resolution convolution; decay-time acceptance)
- Branch / FORK: hepstats/mod-4 / 3bb3e9403c071abc9083961d746c1cfc97897401 (integration 42a3692ec plus
  FIX-PHASE2-ROWS)
- Status: done-ready-for-review (step-8 reviews r1 to r6 addressed, r6 ACCEPT; FORK/HEAD units and step-10 readers
  campaigns complete, incident-checked and equal apart from the new test_shapes; code head 23f9f2388 plus record commits)

## Current state check

- Search commands (worktree `plugins/hep-research`):
  - `grep -rln 'wofz\|voigt\|Voigt\|novosibirsk\|Novosibirsk\|johnson\|argus\|Argus' --include=*.py --include=*.md .`
    (release manifests excluded)
  - `grep -n 'def \|_SHAPE' skills/hep-detector/scripts/calorimeter_resolution.py`; `grep -n 'shape' docs/capability-map.json`
  - `grep -n 'Breit\|Gamma(s)\|mass-dependent' skills/hep-theory/references/amplitudes-and-widths.md`
  - `grep -rn 'register_adapter' --include=*.py .`; `ls core/stats contracts/tool_contracts`
- Existing implementations found (at FORK):
  - `skills/hep-detector/scripts/calorimeter_resolution.py:376-650` (`_gauss_int`, `_tail_int`, `_tail_density`,
    `_tail_moments`, `_cb_int`, `_cb_density`, `_CBFamily`, the late-tail family; `shape_fit` at 1573): the
    `--shape-fit` models gauss, cb_low, cb_high, dscb, gaussexp, expgaussexp, gauss_plus_const and
    gauss_late_tail_const in the standardized variable, normalized on the whole line only; `_CBFamily.valid` requires
    n > 1 (no bounded-range normalization, no n = 1 logarithmic case, no n <= 1 on a bounded range). Capability
    `resolution-shape-fit` (docs/capability-map.json:799). As the spec says.
  - `skills/hep-detector/references/frequency-and-scan-encoded-spectroscopy-reconstruction.md`: Voigt fits mentioned,
    no tool. `docs/dev/detector-reconstruction/t11-cells.md`: a mention only.
  - `skills/hep-theory/references/amplitudes-and-widths.md:50-56`: BW(s) = 1 / (m_BW^2 - s - i m_BW Gamma(s)), energy-
    dependent width with Blatt-Weisskopf factors, BW versus pole parameters. As the spec says.
  - `adapters/unbinned-fit/assets/unbinned_fit.py`: the unbinned Gaussian plus exponential fitter (model-spec adapter
    `unbinned-gauss-exp`); no general shape library.
  - `core/stats/model_spec.py` (R1b): adapters registered by the module they wrap (`register_adapter`), spec-form
    documents with `nll.normalization {method, rel_error_bound}` and `metadata.provenance` for the model choice
    (precedent `covariance-fit`).
  - No Novosibirsk, Johnson SU or Argus implementation in the plugin; no decay-time acceptance; resolution convolution
    only inside other skills' tools (no general FFT convolution with boundary handling).
- Differences from the spec's "Current state": none. The spec asks `shapes.py` to "reuse or factor out" hep-detector's
  normalized shape functions; they are module-private, normalized only on the whole line and limited to n > 1, so they
  cannot provide the bounded-range rule of the correctness conditions. Factoring them out (hep-detector importing the
  core library) is a move inside another skill's script, which the coordination ruling (Q4) leaves to the user;
  see Open issues 1.

## Scope

As specified, narrowed in two places (Open issues 1 and 2):
- the library is new code in `core/stats/shapes.py`; hep-detector's Crystal Ball functions are not moved; instead a
  test pins the library to them (same integrals and densities on the whole line) and hep-detector's reference gets an
  appended pointer (Q4 append);
- the "pointwise comparison with the corresponding RooFit PDFs" runs only where PyROOT is installed (it is not, and
  no installs are allowed); always-run stand-ins compare with SciPy's implementations and with the RooFit formulas
  transcribed independently in the test.

## Design

Files:
- `core/stats/shapes.py` (new; owner hep-statistics, `core/OWNERS.json` `modules.stats.files`; standard library,
  SciPy for `voigtian`, NumPy for FFT convolution, both imported when used):
  - `integrate()`: adaptive Gauss-Kronrod 7-15 (relative 1e-12, at most 4000 intervals), infinite ends by
    x = a + s t / (1 - t).
  - Families (class per family: `check`, `raw`, closed-form `integral` or None, `breaks`, `unbounded_moments`):
    gauss, crystal-ball (side low/high), double-crystal-ball, voigtian, breit-wigner, relativistic-bw (constant or
    running width, l = 0, 1, 2, Blatt-Weisskopf ratios), novosibirsk, johnson-su, argus (general p), exponential,
    decay (tau, sigma_t, bias; acceptance none, power, histogram; `time` true (default: acceptance of the true decay
    time, then the resolution, the spec's lifetime model; histogram in closed form as differences of shifted
    exponentially modified Gaussians, power by a one-dimensional quadrature per point and for the normalization) or
    measured (acceptance of the measured time)). Norm method per family: `analytic` (closed form), `series` (Argus:
    positive-term series for c >= 0; for c < 0 incomplete gamma functions, the upper one by its continued fraction,
    in logarithms, without subtracting nearly equal numbers; quadrature only where the density over- or underflows), `piecewise-linear` (FFT result: exact interpolant
    integral) or `quadrature`; each family names its independent check integral (direct quadrature; Argus after the
    endpoint substitution; FFT result interval by interval on its grid).
  - `Shape` (`make(family, params, lo, hi, options)`): `pdf`, `integral`, `cdf`, `verify_normalization()`,
    `moments(order)`, `sampler()` (inverse CDF on 2048 segments, density linear within a segment).
  - `convolve(shape, resolution, method, boundary, extend, points)`: closed forms gauss*gauss, breit-wigner*gauss =
    voigtian, decay*gauss; otherwise FFT on [lo - extend, hi + extend] (`extend`: shape beyond the range;
    `mirror`: reflected at the ends), zero padded (linear, no wrap-around), cut back and renormalized (piecewise-linear
    `tabulated` shape); the record holds method, boundary, extension, grid step, points, resolution width.
  - model-spec/1 adapter `shapes-unbinned` (registered at import): `metadata.provenance.shapes_model {range,
    components [{family, params (numbers or parameter names), options?, yield?}]}`, data block `x`; extended NLL
    sum(nu) - sum ln(sum nu_c pdf_c) (constants `theta-free-dropped`, `dropped_terms` ln n!) or -sum ln pdf
    (constants `full`), +inf off the domain; magnitude; plug-in
    generator (python-random). `model_document()` writes the spec-form document (normalization method and the 1e-8
    bound in `nll.normalization`).
  - Operations `evaluate`, `convolve`, `fit` (CLI with `--input`, `--applicability`; exit 0/1/2/3). `fit` binds the
    document with `model_spec.from_document`, minimizes with `fit_diagnostics.newton_fit` (parameter bounds as +inf)
    in scaled coordinates (each free parameter in units of its estimated error, `_parameter_scales`: a second
    difference of about one unit of -ln L; newton_fit's steps are absolute), a second pass from the end point if the
    first fails, errors from the inverse finite-difference Hessian in the scaled coordinates (`errors_note` gives the
    reason when errors are missing); a converged fit whose Hessian is singular (a flat direction) fails
    `fit-converged`.
- `contracts/tool_contracts/shapes.json` (new, tool contract 1.2.0, entry `core/stats/shapes.py`), generated by a
  helper outside the tree; `core/stats/applicability_table.json` regenerated (`tools/build_applicability_table.py`).
- Docs: `core-stats-commands.md` section "`shapes.py`: signal and resolution shapes" (Contents 24);
  `core-stats-guide.md` one Exit-codes row (quick load 18,212 to 18,330 B); hep-detector `resolution-shape-models.md`
  Tool hooks: one appended paragraph linking the library (Q4); `docs/capability-matrix.md` one Capabilities row and
  three Applicability-declarations rows; `docs/capability-map.json` `fits-and-limits` items + MOD-4 (generated md
  regenerated); CHANGELOG Unreleased; VALIDATION HEPSTATS-MOD-4-SHAPES; reference inventory and skill_scripts.json
  regenerated.
- Registries: `SUBCOMMAND_MODULES` of `test_core_stats_guide.py` + `shapes` (as `model_spec`); the CLI fuzz picks
  the module up by its glob (no registry entry needed; `test_cli_robustness.py` lists skill scripts only).

Applicability conditions (contract `shapes.json`; shared davies, ensemble-consistency, flip-flopping: applies false
with reasons, since no p-value, toy or interval construction is made):

| Operation (method) | Conditions |
|---|---|
| `evaluate` (shape-normalization) | `parameters-in-domain` (reject), `normalizable-on-range` (reject: CB/DSCB tail n <= 1 on an unbounded side, exponential rising to an unbounded end, Argus range, running-width threshold, zero integral), `moments-exist` (reject, when moments are requested: a tail on an unbounded side needs n > 2 for the mean, n > 3 for the variance; Voigtian with width > 0 and Breit-Wigner on an unbounded range; relativistic BW unbounded above has a mean but no variance (m^-3) except running width with l = 2 and radius 0; not-checked with null values when the moment quadrature does not converge), `normalization-verified` (fail; threshold 1e-8, not overridable; not-checked only when the check integral does not converge) |
| `convolve` (resolution-convolution) | `parameters-in-domain`, `normalizable-on-range`, `fft-extension` (warn, >= 8 resolution widths, overridable proposal; not checked with mirror), `fft-grid-step` (warn, >= 10 steps per width, overridable proposal), `fft-discretization` (warn, discretization estimate <= 1e-8, overridable proposal), `normalization-verified` (for an FFT result: the interpolant's arithmetic only) |
| `fit` (unbinned-shape-fit) | `parameters-in-domain`, `normalizable-on-range`, `events-inside-range` (reject), `fit-converged` (fail; pass also for a minimum on a bound that passes `fit_diagnostics.boundary_minimum`), `parameter-at-bound` (warn), `normalization-verified` |

Ledger: the condition outcomes; `fit` appends the bound model's `ModelSpec.ledger_items()` (source `model-spec`,
here `model-analytic-gradient`, optional). No schema, vocabulary or contracts-version change.

Test plan (`tests/core/test_shapes.py`, tolerances registered in its docstring and per test): oracle (mpmath
normalization of all 11 families on 25 range/option cases, SciPy pointwise, transcribed RooFit formulas, RooFit
skip-if-missing, moments, limits, continuity at joins and across n = 1, convolutions against direct integrals and
closed forms, FFT tolerances, MLE oracles, hep-detector agreement); coverage (300 lifetime toys); negative benchmarks
(every reject and fail, exit codes); ledger (artifact and gate summary; model-spec items); property test
(Hypothesis, bounded DSCB normalization and CDF monotonicity) and metamorphic test (location equivariance of the fit).
Seeds 202637001 and offsets (base 202637xxx, unused elsewhere; no study, so no preregistration).

## Verification

- Baseline: static and targeted-modules campaigns at FORK prepared (see Batch runs; results pending).
- Tests (login node, lrun, at d8de43c53 working tree): `tests.core.test_shapes` 35 tests, 34 pass, 1 skipped
  (RooFit, PyROOT not installed), 26 s; 16 affected modules (test_applicability_contracts, test_capability_map,
  test_routing_tables, tools test_shipped_links, test_documented_output_claims, test_cap_override_s7,
  test_check_ownership, test_reference_soft_budget, test_doc_consistency, test_reference_links, test_python_compat,
  test_reference_inventory, test_applicability_tools, test_model_spec, test_model_spec_contract, test_check_layering)
  219 tests OK (3 skipped), 150 s; `test_cli_input_fuzz` 5 tests OK (379 s, covers shapes.py by its glob);
  `test_core_stats_guide` 15 tests OK.
- Tool checks (login node): check_layering ok; check_naming --base BASE_COMMIT: first run 12 new findings in the new
  files (vocabulary fft/bw/su/mp/sd, `g` declared twice in `integrate`, `assertSame`), all fixed by renaming
  (FOURIER_EXTEND_WIDTHS, FOURIER_POINTS, RelativisticBreitWigner, JohnsonUnbounded, `integrand`, test names), rerun
  pass with no new finding; insert_interpreter_guard --check ok (242 scripts); build_applicability_table --check ok;
  capability_map --check ok (79 rows); reference_inventory --check ok; skill_scripts --check ok; check_routing_static
  ok; measure_entrypoints --no-cli ok (no over-budget); check_instruction_text pass; check_packaging ok;
  check_wiring --since FORK pass; append-only (CHANGELOG +20/-0, VALIDATION appended); path-join check clean.
- Round 2 (login node, lrun, working tree of the round-2 code commit): `tests.core.test_shapes` 47 tests, 46 pass, 1
  skipped (PyROOT); with test_applicability_contracts, test_tool_contract, test_applicability_tools,
  test_core_stats_guide, test_documented_output_claims, tools test_shipped_links, test_doc_consistency,
  test_reference_links, test_capability_map, test_model_spec, test_model_spec_contract, test_cap_override_s7,
  test_reference_inventory, test_reference_soft_budget, test_cli_input_fuzz: 271 tests, 2 failures (both "committed
  inventory stale" after the docs edit; inventory and skill_scripts.json regenerated, both modules then OK), 843 s.
  Tool checks: check_layering ok; check_naming: 2 new findings (`su`, `bw` in two new test names), renamed, rerun pass;
  interpreter guard, applicability table, capability map, instruction text, check_wiring --since FORK pass;
  reference_inventory and skill_scripts --check pass after regeneration. Reviewer scripts chk3 (narrow-peak fits) and
  chk4 (FFT verification, kernels) rerun: results in the review-response bullets above.
- Round 3 (login node, lrun, working tree of the round-3 code commit): `tests.core.test_shapes` 49 tests, 48 pass, 1
  skipped (PyROOT), 53 s; with the 15 affected modules of round 2 plus `tests.core.test_intervals_studies`: 284 tests
  OK (5 skipped), 733 s. Tool checks: check_layering, check_naming (no new finding), interpreter guard, applicability
  table, capability map, reference_inventory and skill_scripts (both regenerated), instruction text, check_wiring
  --since FORK: pass. CHANGELOG +25/-0, VALIDATION appended (section R3).
- Full checks: static and targeted-modules campaigns at FORK and HEAD (see Batch runs; results pending).
- Module list (brief-common "Module lists"): INF-3's builder `modlist2.py` run unchanged from a copy in
  `$HUB/.hepstats/MOD-4/` (rule in its docstring) on FORK..HEAD: 693 modules (class 1: 50, class 2 import closure and
  readers: 593, whole-tree scanners/globs: 37, help runners: 9, fixed brief list: 4); every module whose closure
  reaches `core/stats/applicability.py` is in (ruling (a)). Added by hand: three modules of INF-4's final list the
  builder did not reproduce here (tests.skills.hep_authoring.test_handoff_text, tests.skills.hep_theory.
  test_dis_kinematics, tests.tools.test_measure_entrypoints_budget), so the list is a superset of INF-4's. Moved out:
  tests.adapters.test_batch_privacy (own single-chunk campaign, ~506 s). Result: 695 modules (`units.list`), ordered
  slowest first into 25 chunks of 28 by `tools/module_timings.json` (estimated max chunk 560 s, 66 modules without a
  timing counted 60 s). Excluded: 188 (`modlist2.excluded.tsv`, a reason each): 122 with no import or name edge to a
  changed file, 66 profile tests under hyphenated profile folders (covered by the static campaigns' profile-tests
  check). The same list runs at FORK and HEAD; `tests.core.test_shapes` does not exist at FORK (expected failure
  there).
- Module list correction (round 2, approver rejection of units-fork-4 and units-head-10, review B6): the round-1
  statement "every module whose closure reaches core/stats/applicability.py is in" was wrong: modlist2.py resolves
  dotless `importlib.import_module` names only against the root, the importer's folder, skills scripts, tools and
  contracts, not against folders a test adds to `sys.path`, so `tests.core.test_intervals_studies` (sys.path +
  `docs/dev/hep-statistics-plan/studies/INF-1`, `import_module("toy_cls_agreement" | "neyman_coverage_common" |
  "pyhf_toy_cls")` -> core.stats.intervals -> core.stats.applicability) was excluded as "no edge". Added. Traced by
  hand: every excluded module grepped for `sys.path.insert`, `import_module(`, `run_path`, `spec_from_file_location`,
  `run_module`, `subprocess` (`$HUB/.hepstats/MOD-4/noedge.list`, 122 "no edge" modules); each imported in a fresh
  interpreter (`noedge.probe.txt`: none loads core.stats.applicability or shapes at import); the in-function loaders:
  test_calo_scenarios (`t08_scenarios`, imported with its sys.path: no applicability), test_intervals_studies
  (added); the other `import_module` users (test_e6_harness_carried, test_toy_ensemble_model, test_hostcaps) are
  already in the list. The builder copy's whole-folder map now keys on `contracts/tool_contracts/shapes.json`
  (it still named INF-4's model_comparison.json); rerun on FORK..round-2 tree: the same 693 modules. Result: 696
  modules (`units.list`; round-1 list kept as `units.r0.list`), 25 chunks of 28 (last 24), estimated max chunk
  562 s; throttle 12 (ruling 2026-12-10).

- Review r1 (REJECT, 2026-12-10, `$HUB/.hepstats/tmp/review-MOD-4/review-r1.md`), round 2 changes:
  - B1: FFT results are `piecewise-linear` (exact interpolant integral) and checked by Gauss-Kronrod on every grid
    interval (default novosibirsk x gauss: verify 1.9e-16, `normalization-verified` pass in the op_convolve ledger);
    the record carries `normalization_grid_estimate` (trapezoid h vs 2h, 3e-10 there). Argus: closed-form series
    (norm method `series`), checked by the substituted quadrature with its convergence flag (p = -0.99 ... 2.3, ranges
    ending at and beyond m0: pass; NOT every range: review r2 found the c < 0 series cancelling on ranges far below
    m0, fixed in round 3, below; c = 0 exact m0^2/(2(p+1)) to 1e-13; 1F1 and incomplete-gamma oracles to 1e-12).
    The infinite-end substitution now takes the family's length scale (a lifetime in seconds was mis-integrated with
    the old floor of 1). Contract reason and docs corrected. Tests: `test_fourier_result_normalization_is_verified`,
    `IndependentForms.test_argus_closed_forms_and_verification`, ledger test asserts `normalization-verified` pass.
  - B2: op_fit rescales (above). Reviewer's chk3 now: 5.28 +- 0.002 and 3.097 +- 0.0005 converge, MLE equal to the
    sample mean to 4e-14 and width to 6e-10 relative, errors within 2e-5 of sd/sqrt(N), sd/sqrt(2N). Tests:
    `Fits.test_narrow_peaks_at_large_locations` (incl. 5279 +- 10), `Fits.test_lifetime_in_seconds` (N7). A flat
    direction now fails (`test_fit_that_cannot_converge_is_failed` caught that the scaled Hessian passes Cholesky).
  - B3: the n rule per unbounded tail side; Johnson SU truncated moments in closed form on half lines; the
    relativistic BW variance rule; a non-converged moment quadrature is not-checked, never a rejection (N6). Tests:
    `Moments.test_tail_on_the_bounded_side_of_a_half_line_has_moments`, `test_half_bounded_johnson_closed_form`,
    `test_relativistic_breit_wigner_moments_unbounded_above`, `test_unconverged_moment_quadrature_is_not_checked`.
  - B4: `NegativeBenchmarks.test_parameter_at_bound_warns` (background yield pinned at its lower bound: warned).
  - B5: true-time acceptance added and made the default (the spec's (exp x acceptance) convolved with the resolution);
    the measured-time form stays as `"time": "measured"`, labelled; with a true-time acceptance `convolve` of a decay
    with a Gaussian is analytic (the widths add). No deviation left. Test:
    `Convolution.test_true_time_acceptance_against_direct_convolution` (direct mpmath convolution, 1e-11).
  - B6: see Module list and Batch runs (test_intervals_studies added, loaders traced, throttle 12, all four units/HEAD
    configs re-frozen).
  - N1: extended NLL declares `theta-free-dropped` with ln n! named. N2: docs and contract text name the not-checked
    outcome. N3: independent oracles (Ikeda Novosibirsk and its FWHM property, von Hippel-Quigg running width); the
    RooFit transcriptions are labelled as transcriptions. N4: the FFT record carries `kernel_max_step` and the docs
    state the ~1e-4 accuracy with a kernel step (one-sided kernel: 0.29 > 0.2, flagged in a test). N5: `errors_note`.
    N7: lifetime in seconds and narrow peaks.

- Review r2 (REJECT, 2026-12-10, `$HUB/.hepstats/tmp/review-MOD-4/review-r2.md`), round 3 changes:
  - B1-r2: for c < 0 the Argus integral is (Gamma(a, x_b) - Gamma(a, x_a)) / b^a (a = p + 1, x = -c u), each term
    as exp(-x) x^a times its scaled series (x < a + 1) or continued fraction (x >= a + 1), in logarithms; no
    difference of nearly equal numbers, no overflow at |c| u > 700. Where the series is still not a finite positive
    number (the density itself overflows, e.g. c = +800) the norm falls back to the substituted quadrature (method
    `quadrature`, checked by direct quadrature) or the range is rejected with a reason naming floating point.
    Reviewer chk5: 0 of 640 combinations fail or are rejected (round 2: 21 and 6); its "series off" lines for
    c = -200 on [1, 2] (5.7e-6) are its single-interval mpmath reference, off by that much (a 40-piece mpmath quad
    agrees with the library to 1e-12). chk6: every listed case within 3e-15, c = -800 and -2000 on [0, m0] correct.
    Test `IndependentForms.test_argus_ranges_far_below_the_endpoint` (14 cases incl. [1, 2] and [3, 4] with c = -60,
    c = -200 with p = -0.9 and -0.999, c = -800 and -2000 on [0, m0], a 0.001-wide range; oracle a 60-piece 40-digit
    quadrature; mpmath's 1F1 is only ~1e-19 absolute at large negative argument, unusable as the oracle there). The
    round-2 "every p > -1" claims are corrected here and in VALIDATION (new section R3).
  - B3-r2: the variance unbounded above exists only for a running width with l = 2 and radius 0; l = 1 with radius
    0 grows as m^2 and leaves m^-3 (reviewer chk5: m^3 f -> 1.8938, now REJECT for the variance). Docstring,
    contract reason, applicability table, docs corrected. Test cases l = 1 / radius 0 and 3 (N-r2-3), l = 0, l = 2
    / radius 1.5 (all: mean, no variance, m^-3 checked) and l = 2 / radius 0 (m^-7, variance against mpmath).
  - N-r2-1: new warn condition `fft-discretization` (convolve): `normalization_grid_estimate` <= 1e-8 (overridable
    proposal); the contract states that `normalization-verified` re-integrates the interpolant only. Default grid
    7.6e-10 (pass); 256 points 2.2e-6 (warned, tested).
  - N-r2-2: KKT acceptance at an active bound (`_bound_kkt`): parameters within three estimated errors of a bound
    at the end of a failed search are set to it, the others refitted (must converge), and -ln L must rise when each
    moves into the interior by 0.01 of its scale (WRONG, review r3 B1/B2-r3: replaced in round 4, below); then status ok, `fit-converged` pass with evidence `kkt_at_bound`,
    `parameter-at-bound` warned, no Hessian error for it (errors_note says so). Tests: the B4 test now ends ok;
    `NegativeBenchmarks.test_signal_yield_at_zero` (ns = 0, nb = N with error sqrt(N) to 1e-3; with 150 peak events
    added the interior minimum is kept, no bound warning).
  - N-r2-4: core-stats-commands.md aligned (BW variance exception, Argus, fft-discretization, KKT).
- Review r3 (REJECT, 2026-12-10, `$HUB/.hepstats/tmp/review-MOD-4/review-r3.md`), round 4 changes:
  - B1-r3 (false acceptance) and B2-r3 (false failures): `_bound_kkt` rewritten. Candidates are the free parameters
    within three errors of their NEARER bound (lower or upper; `_near_bounds`). They are fixed there and the others
    refitted (newton_fit verdict). The value there must not exceed the failed search's end value by more than
    EDM_TOL. The point is then judged by the shared `fit_diagnostics.boundary_minimum` (first-order sign test with
    tolerance 1e-4 per error, second order for weakly active bounds, `free_verified`), in coordinates measured from
    the point in units of each parameter's error, the active ones' errors measured one-sided from the bound. If the
    test fails, `_inward_start` moves the near-bound parameters one error inside and the search is repeated (a start
    on the bound with the minimum inside now converges there), then the test again.
  - B2-r3 c: `_parameter_scales` uses one-sided second differences into the feasible side where the central one is
    not finite (`_second_difference`; a non-positive one-sided value shrinks the step), and returns d and the second
    difference of the same iteration (scale 1 at a = 0.01 and on the bound for a^2/2, tested).
  - Probes (`$HUB/.hepstats/tmp/MOD-4/chk-r4.out`): reviewer chk13 (ns started at 1e-14 to 1e-8): 122/122 ok at
    ns = 42.1614; chk11 adapted: starts at 0 and 1e-9 with 3 to 40 signal events all ok at the exact MLE, nb started
    on its bound ok at 0, ns <= 30 ok on the upper bound, mu <= 0.2 ok on the upper bound with s = 1.0868; synthetic
    `chk14.py`: 1080 interior minima (0.3 to 3 errors inside, offsets 1e3 to 1e5, end point 0 to 1e-10 errors from
    the bound) none accepted, 810 outside all accepted; r2 chk7 case (5) now ok on the bound.
  - Tests: `test_start_near_bound_with_real_signal`, `test_start_on_bound_with_minimum_on_bound`,
    `test_active_upper_bound`, `test_bound_kkt_never_accepts_an_interior_minimum`,
    `test_parameter_scales_match_their_step`; `test_signal_yield_at_zero` asserts the new evidence.
  - Limitation (documented in the docstring, core-stats-commands, the contract and CHANGELOG): candidates are tested
    together; several near-bound parameters of which only some are active stay `failed`.
  - N-r3-1: errors_note says "no free parameter is off its bound" when every free parameter is active.
  - N-r3-2: the `fft-discretization` reason, docstring and core-stats-commands call the estimate a Richardson estimate
    of the interpolant's integral, not a pointwise accuracy.
  - N-r3-3: Argus ranges narrower than 1e-4 u_b: quadrature over Delta u = (b - a)(b + a) / m0^2 (method
    `quadrature`), checked by the quadrature in m; u computed as (m0 - m)(m0 + m) / m0^2 everywhere. Five cases
    tested against 50-digit quadrature (1e-11). N-r3-4 (p within 1e-7 of -1) unchanged: the check catches it.
  - CHANGELOG own entry corrected; VALIDATION section R4 appended (corrects R3).
  - Verification (login node, lrun, round-4 code commit): `tests.core.test_shapes` 54 tests OK (1 skipped, PyROOT);
    17 affected modules (test_shapes, test_intervals_studies, test_cli_input_fuzz and its simcal_a/b variants, the
    contract, applicability, model-spec, documentation, link, capability-map and inventory modules): 280 tests OK
    (3 skipped), 860 s. Tool checks all pass (`$HUB/.hepstats/MOD-4/local-r4.txt`): check_layering, check_naming (no
    new finding), interpreter guard, applicability table, capability map, reference_inventory and skill_scripts
    (both regenerated), instruction text, check_wiring --since FORK; shapes.json passes tool_contract.check.
  - (Round 5 note: the round-4 probes held for |-ln L| <= 1e5 and errors <= 30 in the parameters' units only; see
    review r4 below.)
- Review r4 (REJECT, 2026-12-10, `$HUB/.hepstats/tmp/review-MOD-4/review-r4.md`), round 5 changes:
  - B1-r4 (error unit collapsing at a bound, false acceptance): `_parameter_scales` now GROWS the one-sided step while
    the second difference is within the rounding floor 1e3 eps max(1, |f|), and shrinks it only for a non-finite or
    clearly negative value. `_bound_kkt` additionally rejects:
    - a `boundary_minimum` result with `needs_profile_scan` or `boundary_hessian_singular`;
    - a first-order step (1e-6 error) that leaves the parameter unchanged (N-r4-2);
    - an error at the bound below 0.1 of the error one error inside.
  - B2-r4 (start on the bound failing for large samples): fixed by B1-r4 (the inward restart uses the right unit).
    The claims in the CHANGELOG entry, core-stats-commands, the fit-converged contract reason and the docstring are
    scoped to the tested samples (440 and 20 200 events; a location with an error of 1.4e4 in its own units).
    VALIDATION R5 appended with a dated correction of R4.
  - N-r4-1: a converged restart is taken only if its value is not above the first search's end value (+EDM_TOL).
  - Probes (reviewer scripts, outputs in `$HUB/.hepstats/tmp/MOD-4/r5/`):
    - chk21: the unit at the bound equals the true sigma (1 to 1000) at offsets 1e3 to 1e7; nothing accepted.
    - chk20: A accepts only delta = 1e-3 errors at offset 1e7 (an NLL drop of 5e-7 < EDM_TOL; the derivative 0 is
      rounding); the 5 accepted delta = 1 cases are now rejected. A2 0. B 24/24 accepted (strict). C None. D as
      before. E: all huge-offset cases None (no false acceptance; false failures at relative precisions 1e-12, not
      physical). F threshold unchanged. G all None (the cubic true minimum is now a false failure, honest).
    - chk22: the round-4 false acceptance is now None.
    - chk23 (20 000 + 200 events, seeds 1 to 4, ns init 0 and 1e-9): 8/8 ok at the profile MLE (within 6e-4).
    - chk24: the scale at ns = 0 is 49.67 (it was 2.5e-5).
    - chk25: N-r3-1 note unchanged; Argus narrow grid worst 8.3e-11.
    - chk26: 96/96 ok at the interior MLE (it was 4 false accepts and 36 failed).
    - chk27: ok at mu = 28284.27 +- 14142.13 from init 0, equal to init 1.
  - Tests: `test_wide_unit_parameter_started_on_bound` (S0 = 1e5, n = 50, mean 2 errors inside: ok at the sample
    mean). `test_parameter_scales_match_their_step` adds offsets 1e7 / sigma 30, 1e5 / 1000, 1e3 / 1000 (scale
    within a factor 2 of sigma). `test_start_near_bound_with_real_signal` now asserts ok for every init, 0 included.
  - Verification (login node, lrun): `tests.core.test_shapes` 55 tests OK (1 skipped, PyROOT); the reviewer's 13
    modules: 254 tests OK (3 skipped), 334 s. Tool checks all pass (`$HUB/.hepstats/MOD-4/local-r5.txt`, check_naming
    no new finding); shapes.json passes tool_contract.check. CHANGELOG and VALIDATION append-only from FORK.

- Review r5 (ACCEPT-CONDITIONAL, 2026-12-10, `$HUB/.hepstats/tmp/review-MOD-4/review-r5.md`), round 6 changes:
  - C1: the comparison point one error inside is capped at half the parameter's range, as in `_inward_start`.
    `_bound_kkt` also rejects a -ln L at that point below the bound value minus EDM_TOL. The second rule was added
    after the first rerun of chk32 accepted dscb tr 5 (ah = 5, upper) on a plateau 1e-4 deep, with the descent to a
    23-unit lower minimum starting within its 33-unit error (`chk35.py`).
  - C2: the scope is stated in the docstring, core-stats-commands, the contract reason (table regenerated) and the
    CHANGELOG, and the "(50 and 400 events)" wording is corrected. VALIDATION R6 is appended.
  - Probes (outputs in `$HUB/.hepstats/tmp/MOD-4/r6b/`):
    - chk30: A-inside 480/0, A-onbound 160/80 (the 80 at offset >= 1e8, N-r5-2), B 48/0 (r5: 30/18), C 24/0,
      D 1152/0, E 72/0, F 6/0.
    - chk31 §1: all gap-data fits ok at ns = 0, nb = 346 (U = 1 to 500, both starts, free slope).
    - chk34: 0/432 accepted.
    - chk20 A: the only acceptances are 18 cases at depth 1e-3 errors, offset 1e7.
    - chk21: no acceptance.
    - chk26: 96/96 ok-interior.
    - chk23: 8/8 ok from ns = 0 and 1e-9.
  - chk32, 216 ordinary fits on identical data:

    | | count |
    |---|---|
    | interior starts ok | 72/72 |
    | failed starts, first parameter on its lower bound | 32 |
    | failed starts, random bound | 24 |
    | r4 -> r6 ok -> ok | 150 |
    | r4 -> r6 failed -> ok | 10 |
    | r4 -> r6 ok -> failed (all bound starts: Johnson 3, Voigtian 4, rBW 3, BW+flat 1, gauss+flat 2, cb 1, dscb 1) | 15 |
    | r4 -> r6 failed -> failed | 41 |
    | r5 -> r6 ok -> failed (gauss+flat tr 2 bound start; a genuine local bound minimum, profile in `chk35.out`, now rejected by the inside-point rule) | 1 |
    | r5 -> r6 failed -> ok | 3 |
    | ok fits above the sample's lowest known NLL | 0 |

  - Tests: `test_bound_minimum_in_a_range_narrower_than_the_error` (gap data, ns in [0, 3], started at 0 and 1.5:
    ok at ns = 0, nb = N).
  - Verification (login node, lrun, final round-6 tree): `tests.core.test_shapes` 56 tests OK (1 skipped, PyROOT);
    the reviewer's 13 modules: 255 tests OK (3 skipped), 265 s. Tool checks all pass
    (`$HUB/.hepstats/MOD-4/local-r6b.txt`; check_naming no new finding); shapes.json passes tool_contract.check.

## Independent review

Filled in at the orchestrator's request (2026-12-10, after review r5). The orchestrator ran the step-8 reviews with
fresh-context reviewers; the reports are in `$HUB/.hepstats/tmp/review-MOD-4/review-r1.md` to `review-r5.md`, with
the probes in `review-MOD-4*/`. The fixes are detailed under Verification (one block per review).

- r1 (REJECT):
  - B1: FFT and Argus normalizations were not checked. Fixed: piecewise-linear exact integral with a Gauss-Kronrod
    check, and an Argus series with a substituted quadrature.
  - B2: narrow peaks failed. Fixed: op_fit rescales parameters by their errors.
  - B3: moments that exist were rejected. Fixed: per-side n rule, Johnson closed forms, relativistic BW rule.
  - B4: no test fired parameter-at-bound. Fixed: a test was added.
  - B5: unrecorded decay-acceptance deviation. Fixed: a true-time acceptance was added and made the default.
  - B6: module list. Fixed: test_intervals_studies added, throttle 12.
  - N1 to N7: handled (Verification, round 2).
- r2 (REJECT):
  - B1-r2: the Argus series cancelled for c < 0 below m0. Fixed: incomplete gamma functions.
  - B3-r2: the RBW variance rule was wrong. Fixed: the variance exists only for l = 2 with radius 0.
  - N-r2-1: added the fft-discretization warning.
  - N-r2-2: added KKT acceptance; it was flawed and replaced in round 4.
  - N-r2-3: added the RBW radius > 0 tests.
  - N-r2-4: aligned core-stats-commands.
- r3 (REJECT):
  - B1-r3: the rise test accepted one-ulp rises, giving ok at ns = 0 with a signal.
  - B2-r3: starts on the bound and upper bounds failed.
  - Both fixed in round 4: nearest-bound pinning and `fit_diagnostics.boundary_minimum` in error units.
  - N-r3-1: errors_note fixed.
  - N-r3-2: fft-discretization wording fixed.
  - N-r3-3: Argus narrow ranges fixed.
  - N-r3-4: p within 1e-7 of -1 is caught by the check; no change.
- r4 (REJECT):
  - B1-r4: the error unit collapsed at a bound, giving a false acceptance.
  - B2-r4: starts on the bound failed with 20 200 events.
  - Both fixed in round 5: the one-sided step grows within the rounding floor; profile-scan, unmoved-step and
    collapsed-unit results are rejected. Claims scoped; VALIDATION R5.
  - N-r4-1: the restart value is compared with the first end value.
  - N-r4-2: covered by the unmoved-step rule.
  - N-r4-3: the documented limitation stays.
- r5 (ACCEPT-CONDITIONAL; no false acceptance found):
  - C1: a bound minimum in a range narrower than one error was rejected (a regression from r5). Fixed in round 6:
    the inside comparison point is capped at half the range; test
    `test_bound_minimum_in_a_range_narrower_than_the_error`.
  - C2: the restart claim was broader than the evidence. Scoped in round 6 to yields and Gaussian locations, with a
    "start inside the range" note for heavy-tailed or concave locations, in the CHANGELOG, core-stats-commands,
    contract and docstring; VALIDATION R6.
  - N-r5-1 (the unit is a raw step where -ln L is concave): not changed. Acceptance there still needs a strict
    first-order derivative, and the round-6 inside-point rule rejects a lower value within one error. The C2 note
    covers the restart failures.
  - N-r5-2 (bound minima at |-ln L| >= 1e8 rejected): recorded. Honest failures outside the scoped 1e3 to 1e7.
  - N-r5-3 (flat or degenerate bound minima failed): documented ("a weakly active bound with a flat direction stays
    failed; use a profile scan").
  - N-r5-4 (the unmoved-step rule is inert at a bound of 0): recorded. Harmless; the other rules cover it.
  - N-r5-5 (KKT is local): documented ("a local minimum on the bound"). Round 6 also rejects a shallow bound
    minimum with lower -ln L within one error inside: chk32 dscb tr 5, ah = 5 on a 1e-4 plateau, accepted at the
    intermediate round-6 state.
- r6 (focused review of round 6, ACCEPT, `$HUB/.hepstats/tmp/review-MOD-4/review-r6.md`): in 3000 realistic fits
  guard (b) changed no status; no false acceptance anywhere.
  - N-r6-1: a pre-existing problem with free-slope fits and `Exponential.integral` without expm1. Recorded as Open
    issue 3 (follow-up package).
  - N-r6-2: the wording "below its value on the bound" becomes "more than EDM_TOL below". This goes in the
    post-campaign docs commit.
  - N-r6-3: VALIDATION R6 "48 of 48 narrower than the error" in fact means 36 narrower plus 12 at U = 2 errors. An
    appended scope note goes in the post-campaign docs commit.
  - N-r6-4: the inside-point guard steps a single coordinate without re-profiling the others. It is conservative: it
    can miss a lower point reachable only along a correlated direction, but it never rejects a convex bound minimum.
    Covered by the "local minimum" wording; no change.
- Post-r6 change 6e8c5c85b needs a focused re-review (not a full re-review). Review r6 covered the code at
  e3727de93; this commit came after it.
  - What changed: one appended line in `tests/contracts/test_reconstruction_old_recipes.py`,
    `LATER_CONTRACTS = LATER_CONTRACTS | {"shapes.json"}`, with a comment naming MOD-4. Nothing else changed: no
    product code, no contract, no recorded digest (`old_recipe_results.json` untouched).
  - Why: units-head6 c0017 failed 3 of 4 tests of this module at HEAD. They passed at FORK.
  - Same pattern as TST-2, SEL-1, INF-1 to INF-4, UNC-4 and FIX-R1B-R2-APPLICABILITY: a new tool contract is
    classified by name, never re-recorded.
  - Check: the module, `test_applicability_contracts` and `test_applicability_tools` give 61 OK locally. The
    units-head7 pilot c0000 is OK; the full run is pending.
  - Focused re-review question: does the appended line exempt anything except `shapes.json` from the
    old-recipe comparison? It does not: the set has a single literal member, and the 16 old contracts still have
    to match their recorded digests.

## Step 0 default tools

## Test timings and optional modules

- `tests.core.test_shapes`: 26 s (login node, round 1), about 75 s after round 2 (47 tests). Optional module: its `RooFitPointwise` class needs PyROOT (skipped
  without it).

## Deferred metamorphic tests

None (the property and metamorphic tests are in `tests/core/test_shapes.py`; T1 is integrated).

## Batch runs

Prepared 2026-12-10 with block 5 and `add_exclude_wn10.sh` (plain block-5 requests superseded by the helper's);
partition edr1-al9_short_serial; `sinfo -R` at preparation: hpa-wn12 and hpa-wn22 drained (ceph_write_problem).
Seeds 202637101 (units), 202637102 (batch-privacy).

| Campaign | Commit | Mode | Chunks | Resources | Request (to submit) |
|---|---|---|---|---|---|
| static-fork | 3bb3e9403 | check (`--layout static --shards 1 --jobs 2`) | 1 | 8 CPU, 16 GB, 2 h | MOD-4-static-fork-2 |
| units-fork | 3bb3e9403 | modules (695, 25 x 28) | pilot c0000 | 1 CPU, 2 GB, 1 h, throttle 25, 51 core-h | MOD-4-units-fork-4 |
| batch-privacy-fork | 3bb3e9403 | modules (test_batch_privacy) | 1 | 1 CPU, 2 GB, 1 h | MOD-4-batch-privacy-fork-6 |
| static-head | d8de43c53 | check (same) | 1 | 8 CPU, 16 GB, 2 h | MOD-4-static-head-8 |
| units-head | d8de43c53 | modules (same 695, same layout and seeds) | pilot c0000 | as units-fork | MOD-4-units-head-10 |
| batch-privacy-head | d8de43c53 | modules (test_batch_privacy) | 1 | 1 CPU, 2 GB, 1 h | MOD-4-batch-privacy-head-12 |

Approver (2026-12-10): static-fork-2 and batch-privacy-fork-6 APPROVED (queued); units-fork-4 and units-head-10
REJECTED (missing test_intervals_studies, throttle 25); static-head-8 and batch-privacy-head-12 approved but stale
after the round-2 code commit ac7682008. Round 2 (2026-12-10, `sinfo -R`: hpa-wn12 and hpa-wn22 drained):

| Campaign | Commit | Mode | Chunks | Resources | Request (to submit) |
|---|---|---|---|---|---|
| units-fork2 | 3bb3e9403 | modules (696, 25 x 28) | pilot c0000 | 1 CPU, 2 GB, 1 h, throttle 12, 51 core-h | MOD-4-units-fork2-14 |
| units-head2 | ac7682008 | modules (same 696, same layout and seeds) | pilot c0000 | as units-fork2 | MOD-4-units-head2-16 |
| static-head2 | ac7682008 | check (`--layout static --shards 1 --jobs 2`) | 1 | 8 CPU, 16 GB, 2 h | MOD-4-static-head2-18 |
| batch-privacy-head2 | ac7682008 | modules (test_batch_privacy) | 1 | 1 CPU, 2 GB, 1 h | MOD-4-batch-privacy-head2-20 |

Superseded (not to be submitted): MOD-4-units-fork-4, MOD-4-units-head-10, MOD-4-static-head-8,
MOD-4-batch-privacy-head-12 (and the plain block-5 requests -1, -3, -5, -7, -9, -11, -13, -15, -17, -19). Still valid:
MOD-4-static-fork-2, MOD-4-batch-privacy-fork-6 (FORK unchanged). Next: after the pilots, full requests for
units-fork2 and units-head2 c0001-c0024, the module-by-module FORK/HEAD comparison, the 2-h rule check, step 7
completion. HEAD for the campaigns is ac7682008; later commits touch only this record.

Round 3 (2026-12-10, after review r2 REJECT; `sinfo -R`: hpa-wn12 and hpa-wn22 drained). The round-3 code commit
33c72e3b4 makes units-head2-16, static-head2-18 and batch-privacy-head2-20 stale; refrozen with the same 696-module
list, layout and seeds:

| Campaign | Commit | Mode | Chunks | Resources | Request (to submit) |
|---|---|---|---|---|---|
| units-head3 | 33c72e3b4 | modules (same 696, 25 x 28) | pilot c0000 | 1 CPU, 2 GB, 1 h, throttle 12 | MOD-4-units-head3-22 |
| static-head3 | 33c72e3b4 | check (`--layout static --shards 1 --jobs 2`) | 1 | 8 CPU, 16 GB, 2 h | MOD-4-static-head3-24 |
| batch-privacy-head3 | 33c72e3b4 | modules (test_batch_privacy) | 1 | 1 CPU, 2 GB, 1 h | MOD-4-batch-privacy-head3-26 |

Valid: MOD-4-static-fork-2, MOD-4-batch-privacy-fork-6 (submitted), MOD-4-units-fork2-14 (queued),
MOD-4-units-head3-22, MOD-4-static-head3-24, MOD-4-batch-privacy-head3-26. Superseded (not to be submitted):
MOD-4-units-head2-16, MOD-4-static-head2-18, MOD-4-batch-privacy-head2-20 and the plain block-5 requests -21, -23,
-25. HEAD for the campaigns is now 33c72e3b4; later commits touch only this record.

Round 4 (2026-12-10, after review r3 REJECT; `sinfo -R`: hpa-wn12 and hpa-wn22 drained). The round-4 code commit
8a8a5780b makes the round-3 HEAD requests stale (none was submitted); refrozen with the same 696-module list, layout
and seeds:

| Campaign | Commit | Mode | Chunks | Resources | Request (to submit) |
|---|---|---|---|---|---|
| units-head4 | 8a8a5780b | modules (same 696, 25 x 28) | pilot c0000 | 1 CPU, 2 GB, 1 h, throttle 12 | MOD-4-units-head4-28 |
| static-head4 | 8a8a5780b | check (`--layout static --shards 1 --jobs 2`) | 1 | 8 CPU, 16 GB, 2 h | MOD-4-static-head4-30 |
| batch-privacy-head4 | 8a8a5780b | modules (test_batch_privacy) | 1 | 1 CPU, 2 GB, 1 h | MOD-4-batch-privacy-head4-32 |

Valid: MOD-4-static-fork-2, MOD-4-batch-privacy-fork-6 (submitted), MOD-4-units-fork2-14 (queued),
MOD-4-units-head4-28, MOD-4-static-head4-30, MOD-4-batch-privacy-head4-32. Superseded (not to be submitted):
MOD-4-units-head3-22, MOD-4-static-head3-24, MOD-4-batch-privacy-head3-26 and the plain block-5 requests -27, -29,
-31 (plus every earlier superseded id above). HEAD for the campaigns is now 8a8a5780b; later commits touch only this
record.

Round 5 (2026-12-10, after review r4 REJECT; `sinfo -R`: hpa-wn12 and hpa-wn22 drained). The round-5 code commit
774f50018 makes the round-4 HEAD requests stale (approved at 8a8a5780b, none submitted); refrozen with the same
696-module list, layout and seeds, and the 8-node exclude list (wn06-09, wn21, wn23, wn24, wn10):

| Campaign | Commit | Mode | Chunks | Resources | Request (to submit) |
|---|---|---|---|---|---|
| units-head5 | 774f50018 | modules (same 696, 25 x 28) | pilot c0000 | 1 CPU, 2 GB, 1 h, throttle 12 | MOD-4-units-head5-34 |
| static-head5 | 774f50018 | check (`--layout static --shards 1 --jobs 2`) | 1 | 8 CPU, 16 GB, 2 h | MOD-4-static-head5-36 |
| batch-privacy-head5 | 774f50018 | modules (test_batch_privacy) | 1 | 1 CPU, 2 GB, 1 h | MOD-4-batch-privacy-head5-38 |

Valid: MOD-4-static-fork-2, MOD-4-batch-privacy-fork-6 (submitted), MOD-4-units-fork2-14 (queued),
MOD-4-units-head5-34, MOD-4-static-head5-36, MOD-4-batch-privacy-head5-38. Superseded (not to be submitted):
MOD-4-units-head4-28, MOD-4-static-head4-30, MOD-4-batch-privacy-head4-32 and the plain block-5 requests -33, -35,
-37 (plus every earlier superseded id above). HEAD for the campaigns is now 774f50018; later commits touch only this
record.

Round 6 (2026-12-10, after review r5 ACCEPT-CONDITIONAL; `sinfo -R`: hpa-wn12 and hpa-wn22 drained). The round-6 code
commit e3727de93 makes the head5 requests stale (approved, none submitted); refrozen with the same 696-module list,
layout and seeds and the 8-node exclude list (checked in each config):

| Campaign | Commit | Mode | Chunks | Resources | Request (to submit) |
|---|---|---|---|---|---|
| units-head6 | e3727de93 | modules (same 696, 25 x 28) | pilot c0000 | 1 CPU, 2 GB, 1 h, throttle 12 | MOD-4-units-head6-40 |
| static-head6 | e3727de93 | check (`--layout static --shards 1 --jobs 2`) | 1 | 8 CPU, 16 GB, 2 h | MOD-4-static-head6-42 |
| batch-privacy-head6 | e3727de93 | modules (test_batch_privacy) | 1 | 1 CPU, 2 GB, 1 h | MOD-4-batch-privacy-head6-44 |

Valid: MOD-4-static-fork-2, MOD-4-batch-privacy-fork-6 (submitted), MOD-4-units-fork2-14 (queued),
MOD-4-units-head6-40, MOD-4-static-head6-42, MOD-4-batch-privacy-head6-44. Superseded (not to be submitted):
MOD-4-units-head5-34, MOD-4-static-head5-36, MOD-4-batch-privacy-head5-38 and the plain block-5 requests -39, -41,
-43 (plus every earlier superseded id above). HEAD for the campaigns is now e3727de93; later commits touch only this
record.

Collected so far (2026-12-10 ~18:00Z; read from the campaign directories, no Slurm polling; `scan_campaign.py`:
no NUL or truncation; nodes outside the drained set):

| Campaign | Request | Node | Elapsed | Result |
|---|---|---|---|---|
| static-fork | MOD-4-static-fork-2 | hpa-wn11 | 517 s | 30 checks pass, 0 fail, 2 skip |
| batch-privacy-fork | MOD-4-batch-privacy-fork-6 | hpa-wn14 | 231 s | 1/1 module ok |
| units-fork2 pilot c0000 | MOD-4-units-fork2-14 | hpa-wn13 | 650 s (limit 1 h, max RSS 335 MB) | 28/28 modules ok |

The units-fork2 pilot passed, so its full request is frozen: MOD-4-units-fork2-46, chunks c0001 to c0024, same config
hash 732c32a5 and bundle as the pilot, throttle 12, 8-node exclude list (the plain block-5 request -45 is
superseded). head6 (-40, -42, -44) has not run yet; the units-head6 full request follows its pilot. Then: the
FORK/HEAD comparison, VALIDATION, the post-campaign docs commit (N-r6-2, N-r6-3) and its readers run.

Collected 2026-12-10 ~22:15Z. Read from the campaign directories (no Slurm polling). `scan_campaign.py`: no NUL or
truncation. 2-h rule: `sinfo -R` and `sacctmgr show event` show drain events only on hpa-wn12 (11:41Z) and hpa-wn22,
none on wn11, wn13 or wn16.

| Campaign | Request | Node | Ended | Elapsed | Result |
|---|---|---|---|---|---|
| static-head6 | MOD-4-static-head6-42 | hpa-wn11 | 18:27:17Z | 482 s | 30 checks pass, 0 fail, 2 skip (= static-fork) |
| batch-privacy-head6 | MOD-4-batch-privacy-head6-44 | hpa-wn13 | 18:40:26Z | 233 s | 1/1 module ok (= batch-privacy-fork) |
| units-head6 pilot c0000 | MOD-4-units-head6-40 | hpa-wn16 | 19:01:09Z | 892 s (max RSS 409 MB) | 28/28 modules ok (FORK c0000 also 28/28) |

- static-head6 and batch-privacy-head6 are complete and their 2-h windows have passed, so they are ready to close.
  Closing is the orchestrator's block 7, which this package does not run.
- The units-head6 pilot passed, so its full request is frozen: MOD-4-units-head6-48, chunks c0001 to c0024. It has
  the same config hash (3128a5f6) and bundle as the pilot, throttle 12 and the 8-node exclude list. The plain
  block-5 request -47 is superseded.
- MOD-4-units-fork2-46 (full) was approved and submitted at ~22:20Z.

Collected 2026-12-10 ~23:30Z: units-fork2 (-46, c0001 to c0024) and units-head6 (-48, c0001 to c0024). Read from
the campaign directories (no Slurm polling). `sinfo -R`: hpa-wn13 drained for ceph_write_problem at 22:37:33Z (also
wn12, wn22); `sacctmgr show event` returned no rows for wn11, wn13, wn16, wn17, wn20 since 12-10 00:00.

- 2-h rule, units-fork2: six chunks ended on hpa-wn13 within 2 h before the drain and are suspect; their records
  are not used. `scan_campaign.py` also finds NUL bytes in four logs each of c0015 and c0018.

  | Chunk | Array task | Ended (UTC) |
  |---|---|---|
  | c0001 | 8346189_0 | 22:25:32 |
  | c0011 | 8346189_10 | 22:24:33 |
  | c0013 | 8346189_12 | 22:30:28 |
  | c0014 | 8346189_13 | 22:30:34 |
  | c0015 | 8346189_14 | 22:30:51 |
  | c0018 | 8346189_17 | 22:31:42 |

  The other 18 chunks ran on wn16 and wn17. The units-fork2 pilot c0000 (wn13, ended 13:46Z) and
  batch-privacy-head6 (wn13, ended 18:40Z) ended more than 2 h before the drain and stay valid.
- units-head6: no chunk on wn13 (c0001, c0002 on wn20; c0003 to c0024 on wn11; c0013 had one preempted attempt,
  then done). `scan_campaign.py`: no NUL.
- Both scans flag `skills.hep-computing.assets.event-display.test_page` in c0024 as TRUNC. The log is complete: "Ran 0
  tests ... NO TESTS RAN", the same at FORK and HEAD. The scan only looks for an OK or FAILED line.
- Module-by-module comparison of the 528 usable FORK modules with the 696 HEAD modules
  (`$HUB/.hepstats/tmp/MOD-4/compare_units.py`): 526 identical (test count and result). Two differ:
  - `tests.core.test_shapes`: errors at FORK (module absent), 56 tests OK (1 skipped) at HEAD. Expected.
  - `tests.contracts.test_reconstruction_old_recipes`: 4 OK at FORK, FAILED (failures=3) at HEAD. A regression of
    this package: the new `contracts/tool_contracts/shapes.json` was not classified, so the 16-old-contract count,
    the old-or-later set and the recorded digests failed. Fixed in 6e8c5c85b by one appended `LATER_CONTRACTS` line,
    as the earlier packages did (nothing re-recorded). Locally, with `test_applicability_contracts` and
    `test_applicability_tools`: 61 OK. The local 13-module set of rounds 4 to 6 did not include this module.
  - All other HEAD modules are OK or ran no tests.
- Redo request for the suspect FORK chunks (redo ruling 2026-12-09): MOD-4-units-fork3-50, a new campaign
  units-fork3. KIND=full, chunks c0001 c0011 c0013 c0014 c0015 c0018. Same 696-module list, layout, seed and
  resources as units-fork2: the batch config differs only in `campaign_dir`. Includes the 8-node exclude list,
  throttle 12, config 7bd88ae4, bundle 05b96e31. The plain block-5 request -49 is superseded.
- 6e8c5c85b makes the units-head6 results stale. Refrozen: MOD-4-units-head7-52, a pilot at 6e8c5c85b with the same
  list, layout, seed and resources. Its config differs from units-head6 only in `campaign_dir`; config eea0aaf5,
  bundle 76a66e29, 8-node exclude list, throttle 12. Its chunks field is empty: block 6's pilot takes c0000. The
  plain request -51 is superseded.
- static-head6 still holds for the code. The only change since is one line in a test module, which runs in the
  units campaigns, not in the static check. batch-privacy-head6 is unaffected for the same reason.
- Next:
  1. Collect units-fork3 and the units-head7 pilot, then freeze the units-head7 full request.
  2. Compare FORK (units-fork2 without the six suspect chunks, plus units-fork3) with units-head7.
  3. Make ONE docs commit: N-r6-2 and N-r6-3, plus the VALIDATION campaign results.
  4. Freeze its readers run.

Collected 2026-12-11 ~00:50Z: units-fork3 (-50) and the units-head7 pilot c0000 (-52). Read from the campaign
directories (no Slurm polling). `sinfo -R` at 01:08Z shows drains on hpa-wn13 (22:37:33Z), hpa-wn29 (12-11
00:12:36Z), wn12 and wn22. No drain on wn11 or wn14.

| Campaign | Chunk | Node | Ended (UTC) | 2-h window ends | Result |
|---|---|---|---|---|---|
| units-fork3 | c0001 | hpa-wn14 | 23:55:59 | 01:55:59 | 28/28 ok |
| units-fork3 | c0011 | hpa-wn14 | 23:55:54 | 01:55:54 | 28/28 ok |
| units-fork3 | c0013 | hpa-wn14 | 23:56:17 | 01:56:17 | 28/28 ok |
| units-fork3 | c0014 | hpa-wn14 | 23:56:01 | 01:56:01 | 28/28 ok |
| units-fork3 | c0015 | hpa-wn14 | 23:56:19 | 01:56:19 | 28/28 ok |
| units-fork3 | c0018 | hpa-wn11 | 23:58:10 | 01:58:10 | 28/28 ok |
| units-head7 pilot | c0000 | hpa-wn14 | 00:19:17 | 02:19:17 | 28/28 ok (495 s) |

- `scan_campaign.py`: no NUL and no truncation in either campaign.
- None of these chunks ran on wn13 or wn29. The 2-h windows were still open at 01:08Z. Check `sinfo -R` again
  after 02:19:17Z, before these results are used.
- Timing for the full request. For each of the 696 modules, take the MAX over every timing source
  (`$HUB/.hepstats/tmp/MOD-4/module_maxtime.py`, output `module_maxtime.json`):
  - `tools/module_timings.json`;
  - the "Ran ... in X s" figure of every record of every package's campaigns under `$HUB/.hepstats/jobs`;
  - the wall time between consecutive log mtimes in each record.

  Every module has at least one source. 13 modules exceed 300 s. With the units list order, two chunks hold two
  such modules:
  - c0000: test_simcal_toy_ppf 354 s and test_momentum_scale_fit 607 s. This chunk is the units-head7 pilot,
    already done at 6e8c5c85b in 495 s.
  - c0013: test_cli_input_fuzz_simcal_b 369 s and test_design_search 328 s. Both maxima come from R8/units5-fork
    wall times; in units-head6 the whole c0013 took 284 s.

  The units-head7 plan is fixed by its pilot, so units-head7 cannot get a different layout.
- MOD-4-units-head8-54 is a new campaign at the same commit, 6e8c5c85b. It uses the same 696 modules, chunk size
  28, seed, resources, throttle 12 and 8-node exclude list. The batch config differs from units-head7 only in
  `campaign_dir`; config 7a4f2476, bundle 9812c2c5, at most 51 core-hours.
  - The list changes in one swap: `tests.skills.hep_detector.test_design_search` (index 365, c0013) and
    `test_f_s12_pid_nonpositive_response` (index 395, c0014, max 2.9 s) trade places. Every other chunk holds the
    same modules as units-head7. The new list is in `$HUB/.hepstats/MOD-4/units8.arg`.
  - After the swap, every chunk c0001 to c0024 holds at most one module over 300 s. Their max-sum ranges from
    823 s to 1948 s, within the 1-h limit.
  - KIND=full, chunks c0001 to c0024. c0000 is the units-head7 pilot, which has the same 28 modules and commit, so
    it covers both the pilot and that chunk.
  - The plain request -53 is superseded. No units-head7 full request was frozen.
- After the full run: compare FORK (units-fork2 without the six wn13 chunks, plus units-fork3) with HEAD (the
  units-head7 c0000 and units-head8 c0001 to c0024), module by module. Then the docs commit (N-r6-2, N-r6-3) and
  its readers run.

Collected 2026-12-11 ~02:45Z: units-head8 (-54), chunks c0001 to c0024. Read from the campaign directories (no
Slurm polling).
- Nodes: hpa-wn14 (19 chunks), wn16 (c0016, c0017, c0024) and wn17 (c0022, c0023). Ended 02:03:54Z to 02:21:42Z.
- Every chunk is done, 28/28 modules ok; c0024 is 23/24.
- The c0024 failure is `skills/hep-computing/assets/event-display/test_page`: "NO TESTS RAN", which exits nonzero.
  units-fork2 and units-head6 give the same result.
- `scan_campaign.py`: no NUL. The TRUNC flag on that same log is the known false positive.
- 2-h rule, `sinfo -R` at 03:12Z: drains only on wn12, wn13 (22:37:33Z), wn22 and wn29 (00:12:36Z). None on wn11,
  wn14, wn16 or wn17.
  - The windows of units-fork3 and the units-head7 pilot closed by 02:19:17Z, so those results are final.
  - The units-head8 windows close by 04:21:42Z (c0023 on wn17); recheck then.

FORK/HEAD comparison, final. FORK is units-fork2 without c0001, c0011, c0013, c0014, c0015, c0018, plus
units-fork3. HEAD is units-head7 c0000 plus units-head8.
- Both sides hold all 696 modules; each appears once on each side.
- 695 modules give an identical test count and result.
- The one difference is `tests.core.test_shapes`: 1 error at FORK (module absent), 56 tests OK (1 skipped) at HEAD.
- `test_reconstruction_old_recipes` is OK at both (fixed in 6e8c5c85b).
- Test totals: 12262 at FORK, 12317 at HEAD (+55).
- HEAD non-OK: only test_page, the same at FORK.

Docs commit 23f9f2388, which changes no code:
- N-r6-2: the wording "more than EDM_TOL (1e-5) below/lower" in the shapes contract (generator
  `$HUB/.hepstats/tmp/MOD-4/make_contract.py`) and in `core-stats-commands.md`. The contract was regenerated and
  `applicability_table.json` rebuilt. `docs/reference-inventory.json/.md` were rebuilt too: the byte count of
  core-stats-commands.md changed, so `reference_inventory --check` had failed.
- N-r6-3: appended scope note, and the VALIDATION entry HEPSTATS-MOD-4-SHAPES-R7 with the campaign results.
- Local checks at 23f9f2388:
  - tool_contract.check: pass;
  - check_instruction_text and check_wiring `--since FORK`: rc 0;
  - build_applicability_table `--check` and reference_inventory `--check`: pass;
  - test_reference_inventory, test_reference_soft_budget, test_applicability_contracts, test_applicability_tools,
    test_reconstruction_old_recipes and test_core_stats_guide: all OK.

Step-10 readers run at 23f9f2388. The changed files are VALIDATION.md, shapes.json, applicability_table.json,
reference-inventory.json/.md and core-stats-commands.md.
- List rule: the union of the following sources.
  1. `modlist2.py` on the diff caca6cfd4..23f9f2388 (`$HUB/.hepstats/tmp/MOD-4/readers/modlist.tsv`, 693 modules):
     - class 1: name readers of VALIDATION.md (17), shapes.json, applicability_table.json, reference-inventory.json
       and core-stats-commands.md;
     - class 2: import closures through the loaders of these files: contracts/design.py Registry (291),
       recipe_semantics, tool_contract, applicability.py and the others, which covers rule (a);
     - class 3: the fixed scanner list.
  2. UNC-4's `valreaders.list`.
  3. R3a's `readers-final2.txt`.
  4. The brief-common Step-10 list.
  5. The 696 units modules.
- Result: the same 696 modules as the units campaigns, plus `tests.adapters.test_batch_privacy`.
- Exclusions:
  - `tests.core.test_simcal_engine` (in R3a's list) and `tests.skills.test_handoffs` / `tests.skills.test_shipped_links`
    (Step-10 names) do not exist in this tree. Their counterparts `tests.integration.test_handoffs` and
    `tests.tools.test_shipped_links` are in the list.
  - The 4 units modules that modlist2 did not select (test_intervals_studies, test_handoff_text, test_dis_kinematics,
    test_measure_entrypoints_budget) are kept anyway.
- `test_batch_privacy` runs alone, as a single-chunk campaign (brief-common rule).
- Layout: 24 chunks of 29 modules, with modules placed into chunks by their MAX-over-sources time
  (`module_maxtime.json`). The 14 modules over 300 s go one to a chunk (c0000 to c0013), and the rest fill the
  chunk with the smallest sum. Every chunk sums to 1366 s to 1371 s of max time, within the 1-h limit. The order is
  in `$HUB/.hepstats/tmp/MOD-4/readers/readers.arg`.
- Dry-run argparse proof: the `--list` value is one `+`-joined token (696 items, no spaces, 29058 characters).
  - In the detached run worktree `run-MOD-4-readers-final` (at 23f9f2388, clean), `hepstats_job.py modules --list
    <token> --index 696 --stop 697` parses and refuses with "range [696, 697) outside the 696 listed modules".
  - The token in the campaign's spec.json equals `readers.arg`.
  - Every listed module exists as a file.
- Requests:
  - MOD-4-readers-final-56: pilot c0000; config aba7d5fb, bundle c281c632; 1 CPU, 2 GB, 1 h; throttle 12;
    8-node exclude list; at most 49 core-hours. The plain request -55 is superseded.
  - MOD-4-batch-privacy-readers-58: single chunk, its own pilot; config b439f196, bundle aaf92cec. The plain request
    -57 is superseded.
  - The full request for readers-final c0001 to c0023 follows the pilot.

Readers run, round 2 (2026-12-11 ~05:00Z), after the approver verdict r8
(`$HUB/.hepstats/jobs/MOD-4/approvals/`, evidence `$HUB/.hepstats/tmp/approver-MOD-4-r8/`):
- MOD-4-readers-final-56 was REJECTED on item 5, timing; this is the first rejection of readers-final.
  - `module_maxtime.json` had missed the .summ files and the 600 s check-run timeouts.
  - Taking the MAX over all sources, 29 listed modules exceed 300 s, so 24 chunks cannot hold one each. Six chunks
    had more than one: c0001, c0003, c0005, c0007, c0008 and c0015.
  - -56 is withdrawn and was never submitted. Everything else was accepted: bundle, config, worktree, exclude list,
    S7, and coverage of the 696 modules plus the separate privacy campaign.
- MOD-4-batch-privacy-readers-58 was approved and submitted as job 8354651. It FAILED on hpa-wn17 at 04:38:09Z: state
  failed, signal 7, 298 s, max RSS 65 MB.
  - wn17 was drained for ceph_write_problem at 04:38:50Z, so this is a node failure.
  - Its only log, `tests.adapters.test_batch_privacy.log`, is 29 360 128 bytes, of which 29 360 125 are NUL. Nothing
    from it is used.
  - Under the redo ruling it is redone as a new campaign, without asking.
- wn17 also ran units-head8 c0022 (ended 02:14:03Z) and c0023 (ended 02:21:42Z). Both ended more than 2 h before
  the 04:38:50Z drain, so they stay valid. No other units-head8 node is drained. `sinfo -R` at 04:53Z: wn17
  (04:38:50Z), wn32 (03:59:55Z), and wn22 (hardware_issue).
- Timing, rebuilt: `$HUB/.hepstats/tmp/MOD-4/readers/tmax_all.py`, output `tmax_all.json` (861 modules). It takes
  the MAX over:
  - approver-SEL-3c/tmax.json and approver-SEL-2b/tmax.json;
  - all 20 `*.summ` files under `$HUB/.hepstats` outside tmp/ (SEL-4/timing.max.summ, TST-5/timing.summ,
    TST-5/readers4/tmax.summ, ...);
  - every `tools/module_timings.json`;
  - the "timed out after S s" entries of the check-run records, i.e. the 600 s timeouts;
  - and, from every record of every campaign (2189 runs): "Ran ... in X s", the wall time from the chunk start or the
    previous log, and modules timed out in modules mode (none found).
  - All 696 modules have a value. 29 exceed 300 s, from 924 s (test_propagation_fit_m1) down to 301 s.
- MOD-4-readers-final2-60: a new campaign at 23f9f2388 with the same 696 modules as readers-final.
  - Layout `readers2.arg`: 29 chunks of 24, one module over 300 s per chunk (c0000 to c0028, in descending order),
    and the rest filled into the chunk with the smallest sum. Each chunk sums to 1464 s to 1477 s of max time;
    `readers2.layout.json` has the details.
  - Module timeout: `--module-timeout 1800`, given explicitly (it is also the modules-mode default). The 600 s
    timeout modules (recorded at 601 s) get three times their recorded maximum. The chunk limit of 1 h covers any
    chunk even if its slow module runs to 1800 s.
  - Pilot c0000; 1 CPU, 2 GB, 1 h; throttle 12; at most 59 core-hours; config 87c2eed6, bundle fd62e917. The plain
    request -59 is superseded.
  - Argparse proof: in the detached run worktree `run-MOD-4-readers-final2` (at 23f9f2388, clean), the one `+`-joined
    token (696 items, no spaces) with `--module-timeout 1800 --index 696 --stop 697` refuses with "range [696, 697)
    outside the 696 listed modules". The spec token equals `readers2.arg`, and the module set equals readers-final's.
- MOD-4-batch-privacy-readers2-62: the same module (`tests.adapters.test_batch_privacy`), seed and config as -58; only
  `campaign_dir` differs. A single chunk, its own pilot; config cd16a938, bundle 7021f0d6. The plain request -61 is
  superseded.
- Exclude list: both requests carry the standard 8-node list. hpa-wn17 and hpa-wn32 could not be added:
  `batch_config.py` allows at most 8 nodes (MAX_EXCLUDE), so a 10-node list fails check-config. While drained, both
  nodes take no jobs. Which two nodes to swap out is the orchestrator's or user's decision: question to the
  orchestrator.

Collected 2026-12-11 ~06:10Z: the readers-final2 pilot (-60) and batch-privacy-readers2 (-62). Read from the
campaign directories (no Slurm polling).

| Campaign | Request | Job | Node | Ended (UTC) | Elapsed | Max RSS | 2-h window ends | Result |
|---|---|---|---|---|---|---|---|---|
| readers-final2 pilot c0000 | MOD-4-readers-final2-60 | 8356459_0 | hpa-wn14 | 05:58:08 | 485 s | 250 MB | 07:58:08Z | 24/24 modules ok |
| batch-privacy-readers2 | MOD-4-batch-privacy-readers2-62 | 8356107_0 | hpa-wn14 | 05:35:34 | 205 s | 363 MB | 07:35:34Z | 1/1 ok (test_batch_privacy) |

- Scans:
  - `scan_campaign.py`: no NUL, no truncation;
  - every outputs/*.json and state.json parses;
  - no "Failed to find font";
  - every log has an OK line, none FAILED.
- 2-h rule. Drains today: wn16 05:03:10Z, wn17 04:38:50Z, wn32 03:59:55Z, wn29 03:36:22Z (ceph_mount), wn22
  (hardware) and wn13 02:26:13Z; `sinfo -R` at 06:09Z. wn14 has no drain. Both windows are still open: they close at
  07:35:34Z (batch-privacy-readers2) and 07:58:08Z (readers-final2 c0000); recheck then.
- Earlier campaigns on now-drained nodes:
  - units-head8 c0016, c0017 and c0024 ran on wn16 (ended 02:10:58Z to 02:12:09Z). That is more than 2 h before the
    05:03:10Z drain, so they stay valid.
  - The wn17 chunks are covered above.
- Ledger row closed:

  | Request | Campaign | Job | Result | Closed |
  |---|---|---|---|---|
  | MOD-4-batch-privacy-readers-58 | batch-privacy-readers | 8354651 | FAILED on hpa-wn17 04:38:09Z (signal 7; log all NUL); node drained 04:38:50Z | closed 2026-12-11: node fault, not used; redone as MOD-4-batch-privacy-readers2-62 (ok) |

- Full request MOD-4-readers-final2-64: chunks c0001 to c0028. It keeps the pilot's list (`readers2.arg`), chunking
  (29 × 24), `--module-timeout 1800`, config 87c2eed6 and bundle fd62e917, all unchanged from -60. Throttle 12,
  8-node exclude list, at most 59 core-hours. The plain request -63 is superseded.
  - Resources: 1 CPU, 2000 MB, 1 h, kept from the pilot. The pilot chunk c0000 has the largest max-time sum,
    1477 s, and took 485 s with 250 MB RSS.
- Layout re-confirmed (`$HUB/.hepstats/tmp/MOD-4/readers/recheck_layout.py`, output `recheck_layout.txt`). It takes
  the per-module MAX over:
  - approver-SEL-3c, -SEL-2b, -SEL-3d and -UNC-2-final `tmax.json`;
  - approver-multi-0611 `tmax_corrected.json`;
  - all 20 `.summ` files outside tmp/.

  Every listed module has a value, and 29 exceed 300 s. Each of the 29 chunks holds exactly one; none holds more.
  The largest chunk sum is 1477 s.

Collected 2026-12-11 ~07:17Z: readers-final2 full (-64), chunks c0001 to c0028, at 23f9f2388. Read from the
campaign directories (no Slurm polling).
- All 28 chunks are done, with no FAILED and no TIMEOUT. Elapsed 119 s to 421 s; largest max RSS 1036 MB (c0022).
- Nodes:
  - wn19: c0001 to c0008;
  - wn13: c0009 to c0014, c0019, c0021;
  - wn12: c0015 to c0018, c0024, c0025;
  - wn14: c0020;
  - wn20: c0022, c0023, c0026 to c0028.
  They ended 06:54:15Z to 07:05:48Z.
- Scans:
  - `scan_campaign.py`: no NUL; the 696 logs hold 0 NUL bytes in total;
  - every outputs/*.json and state.json parses;
  - no "Failed to find font".
  - 695 of the 696 logs have an OK line. The other is `skills/hep-computing/assets/event-display/test_page` (c0013):
    "Ran 0 tests ... NO TESTS RAN", the same as in every units campaign at FORK and HEAD. It is also the scan's TRUNC
    flag.
- wn12 and wn13 are back in service; `sacctmgr show event` lists wn12 at 12-10 11:41:36Z and wn13 at 12-11
  02:26:13Z. Their 14 chunks (336 modules) got extra scrutiny: 0 NUL bytes, and every module gives the same test
  count and result as in the units-HEAD runs (units-head7 c0000 plus units-head8).
- 2-h rule, `sinfo -R` at 07:17Z: drains on wn16, wn17, wn32 and wn22 only; none on wn12, wn13, wn14, wn19 or wn20.
  Windows still open, by node (latest chunk end + 2 h):

  | Node | Last end (UTC) | Window closes |
  |---|---|---|
  | wn19 | 06:58:23 | 08:58:23Z |
  | wn14 | 07:02:37 (pilot 05:58:08, batch-privacy-readers2 05:35:34) | 09:02:37Z |
  | wn13 | 07:03:29 | 09:03:29Z |
  | wn12 | 07:03:51 | 09:03:51Z |
  | wn20 | 07:05:48 | 09:05:48Z |

  The latest window over all MOD-4 chunks closes at 09:05:48Z (readers-final2 c0023 on wn20). All earlier campaigns'
  windows have closed with no drain affecting them, apart from the six wn13 units-fork2 chunks, which were redone.
- Comparison of readers-final2, 696 modules at 23f9f2388:
  - with units-HEAD (6e8c5c85b, code-identical): 696 of 696 identical in test count and result;
  - with FORK (units-fork2 without the six suspect chunks, plus units-fork3): 695 identical. The one difference is
    `tests.core.test_shapes` (absent at FORK; 56 tests OK, 1 skipped, at HEAD). 12317 tests at HEAD.
  - `tests.adapters.test_batch_privacy` (batch-privacy-readers2): OK, like batch-privacy-fork and
    batch-privacy-head6.
  - The docs commit 23f9f2388 changes no result.
- Ledger (`$HUB/.hepstats/jobs/ledger.jsonl`):
  - Already closed: static-fork, batch-privacy-fork, units-fork2, static-head6, batch-privacy-head6, units-head6,
    batch-privacy-readers2 and readers-final2.
  - Still open, all with their evidence compared and ready to close: units-fork3, units-head7, units-head8, and
    batch-privacy-readers (failed node fault, row closed in this record).
  - Closing them is block 7, which belongs to the orchestrator.

DONE_READY a48e4eda6 is void (2026-12-11 ~07:40Z). `sinfo -R` at 07:39Z shows new ceph_write_problem drains:
wn01 07:30:33Z, wn13 and wn23 07:32:58Z, wn30 07:33:15Z, wn12 07:33:19Z, wn24 07:36:55Z and wn21 07:37:20Z.
- 14 readers-final2-64 chunks ended within 2 h before these drains and are suspect; their records are not used.
  - On wn13: c0009 to c0014, c0019, c0021 (job 8357930 array indices 8 to 13, 18, 20; ended 06:55:53Z to 07:03:29Z).
  - On wn12: c0015 to c0018, c0024, c0025 (indices 14 to 17, 23, 24; ended 07:00:39Z to 07:03:51Z). wn12 is not in
    the orchestrator's message or the suspect-file header, but `sinfo -R` shows its drain at 07:33:19Z.
- The other readers-final2 chunks stay valid only if their nodes stay clean through their windows:
  - c0001 to c0008 on wn19: window closes 08:58:23Z;
  - c0020 and the pilot c0000 on wn14: 09:02:37Z;
  - c0022, c0023, c0026 to c0028 on wn20: 09:05:48Z.
- Redo, a new campaign readers-redo at 23f9f2388 (redo ruling):
  - It holds exactly the 336 modules of the 14 suspect chunks, keeping their per-chunk layout. Each new chunk is one
    old chunk in ascending order: c0000 to c0013 = old c0009, c0010, c0011, c0012, c0013, c0014, c0015, c0016,
    c0017, c0018, c0019, c0021, c0024, c0025 (`$HUB/.hepstats/tmp/MOD-4/readers/redo.map`, list `redo.arg`).
  - Re-checked with `recheck_layout.py` (MAX over approver-SEL-3c, -SEL-2b, -SEL-3d and -UNC-2-final tmax.json,
    approver-multi-0611 tmax_corrected.json, and every .summ outside tmp; output `recheck_redo.txt`). Every chunk
    holds exactly one module over 300 s, and chunk sums are 1464 s to 1468 s.
  - Same as readers-final2: `--module-timeout 1800`, resources 1 CPU, 2000 MB, 1 h, throttle 12 and the 8-node
    exclude list. The batch config differs only in `campaign_dir` and the limits that scale with the chunk count
    (max_total_jobs and max_core_hours, 29).
  - Bundle 66ddaf80, config 4f2f0d78.
  - MOD-4-readers-redo-66: the pilot, c0000. MOD-4-readers-redo-68: the full request, c0001 to c0013. Both are frozen
    for one approval round, and the full request runs after the pilot. The plain requests -65 and -67 are
    superseded.
  - I used one 14-chunk campaign instead of 14 single-chunk campaigns, to keep the count of open campaigns down.
  - Argparse proof: in the clean detached run worktree `run-MOD-4-readers-redo` at 23f9f2388, the one `+`-joined
    token (336 items, no spaces) with `--module-timeout 1800 --index 336 --stop 337` refuses with "range [336, 337)
    outside the 336 listed modules". The spec token equals `redo.arg`.
  - wn12, wn13, wn01, wn21, wn23 and wn24 are drained and take no jobs; wn21, wn23 and wn24 are also in the exclude
    list. The tool caps the list at 8 nodes, so the drained nodes are not added.

readers-redo approver verdict (`$HUB/.hepstats/jobs/MOD-4/approvals/`, evidence
`$HUB/.hepstats/tmp/approver-MOD-4-redo/`):
- -66 (pilot) APPROVED. Block 6 still refused it, because the later requests -67 and -68 exist in the same campaign.
- -68 (full) REJECTED as premature: the full must be sized from a completed pilot. This is the first rejection of this
  campaign.
- The pilot is re-issued as the latest readers-redo request: MOD-4-readers-redo-70, c0000. It has the same list,
  config 4f2f0d78 and bundle 66ddaf80; 1 CPU, 2000 MB, 1 h; 8-node exclude list. The plain request -69 is
  superseded, and -66, -67 and -68 are withdrawn.
- No full request is frozen yet. It will be frozen from the pilot's elapsed_s and max_rss_mb.

readers-redo pilot collected 2026-12-11 ~11:20Z (MOD-4-readers-redo-70, job 8359610_0):
- It ran on hpa-wn11 from 10:53:35Z to 10:56:08Z: 155 s, max RSS 143 MB, 24/24 modules ok.
- Scan: 0 NUL bytes, every log has an OK line, no timeouts, and the JSON parses.
- Incident rule:
  - (a) wn11 is not drained (`sinfo -R` at 11:19Z); its window closes at 12:56:08Z.
  - (b) It did not overlap 07:20-07:50Z.
  - (c) The content is clean.
  The pilot is valid.
- The valid readers-final2 chunks were re-scanned at 11:19Z, because ceph NUL-padded some logs after their chunks
  ended. The chunks are c0000 to c0008 (wn14 and wn19), c0020 (wn14), and c0022, c0023 and c0026 to c0028 (wn20).
  Result: 0 NUL bytes, all logs have an OK line, and all chunks ended by 07:05:48Z, before 07:20Z. wn14, wn19 and
  wn20 are not drained, and their windows closed at 08:58:23Z to 09:05:48Z. These chunks stay valid.
- Full request MOD-4-readers-redo-72, c0001 to c0013, the latest readers-redo request. It keeps the pilot's list
  (`redo.arg`), chunking, config 4f2f0d78 and bundle 66ddaf80, with the 8-node exclude list and throttle 12.
  Resources stay at 1 CPU, 2000 MB, 1 h: the pilot used 155 s and 143 MB, and each chunk sums to at most 1468 s of
  MAX time. The plain request -71 is superseded.

readers-redo full collected 2026-12-11 ~13:15Z (MOD-4-readers-redo-72, job 8360222, c0001 to c0013). Read from the
campaign directories (no Slurm polling).
- Nodes: hpa-wn14 for all chunks except c0012, which ran on hpa-wn11 after one preempted attempt; only the done run's
  record exists. Ended 12:06:25Z to 12:11:56Z. Elapsed 278 s to 402 s, max RSS up to 353 MB.
- Every chunk is done: 24/24 modules ok, except c0004 at 23/24. The c0004 miss is
  `skills/hep-computing/assets/event-display/test_page`, "NO TESTS RAN", which is old readers-final2 c0013 and the
  same at FORK and HEAD.
- Scan: 0 NUL bytes, every log has an OK or NO TESTS RAN line, no timeouts, the JSON parses, no "Failed to find
  font".
- Incident rule: (a) wn11 and wn14 are not drained (`sinfo -R` at 13:13Z; the drained nodes are wn01, wn12, wn13,
  wn16, wn17, wn21, wn22, wn23, wn24, wn30 and wn32); (b) no chunk overlapped 07:20-07:50Z; (c) the content is clean.
- 2-h windows: the latest closes at 14:11:56Z (c0013 on wn14). c0012 on wn11 closes at 14:10:22Z. All other MOD-4
  windows have closed.

Final step-10 readers comparison at 23f9f2388. The combined set is the 15 valid readers-final2 chunks (360 modules)
plus readers-redo (336 modules), 696 modules in all:
- against units-HEAD: 696 of 696 identical in test count and result;
- against FORK: 695 identical, and the one difference is the new `tests.core.test_shapes` (absent at FORK; 56 tests
  OK, 1 skipped, at HEAD). 12317 tests.
- The only non-OK module is test_page (NO TESTS RAN), the same at FORK and HEAD.
- `test_batch_privacy` (batch-privacy-readers2) is OK.

Ledger: every MOD-4 campaign is closed (`$HUB/.hepstats/jobs/ledger.jsonl`, no open row).

## Open issues

1. Spec deviation (A6.1 #1, needs the user's agreement): `shapes.py` does not factor out hep-detector's Crystal Ball
   functions (`calorimeter_resolution.py` `_cb_int`, `_cb_density`, `_tail_*`); it reimplements them with the
   bounded-range and n = 1 rules the spec requires, and `Limits.test_agreement_with_hep_detector_crystal_ball_integrals`
   pins the two to agree (integrals to 1e-13 relative, densities to 1e-15). Options: (a) keep both, pinned by the test
   (done); (b) make hep-detector's `_CBFamily` call `core/stats/shapes.py` (a change to another skill's script beyond an
   append: needs the user and hep-detector's owner). Recommendation: (a) now, (b) as a later hep-detector package.
2. Spec deviation (A6.1 #1, needs the user's agreement, as ruled for UNC-3's pyhf and R9's ROOT readers): the
   acceptance "pointwise comparison with the corresponding RooFit PDFs" runs in `RooFitPointwise` only where PyROOT is
   installed; here it skips. Always-run stand-ins: SciPy (`crystalball`, `johnsonsu`, `voigt_profile`, `argus`,
   `exponnorm`, `cauchy`, `norm`) and the RooFit formulas transcribed in the test (RooNovosibirsk, RooCrystalBall,
   RooArgusBG with general p, the running-width Breit-Wigner), each to 1e-10 relative. Recommendation: accept as a
   recorded deviation and gate-3 condition (as pyhf), rerun where PyROOT exists.
3. Follow-up fix package (review r6 N-r6-1; pre-existing, outside this diff; raised by the orchestrator at gate 3):
   signal-plus-background fits with a free exponential slope often fail honestly. In the reviewer's chk40, 67 of 600
   (slope variant) and 154 of 600 (broad-signal variant) fail, identically before and after round 6.
   - newton_fit stops after one iteration (`invalid_domain_nearby`, `line_search_stalled`), often at the start
     values. Other starts converge.
   - `Exponential.integral` computes (e^(sl b) - e^(sl a)) / sl without expm1. Near slope 0, the usual start, the pdf
     is off by 5.6e-6 relative at slope 1e-12 and 8.2e-8 at 1e-10. `normalization-verified` reports this honestly,
     but -ln L is noisy there.
   - Proposed package: an expm1 form of `Exponential.integral` (and of its CDF) near slope 0, then rerun the chk40
     fits. No false ok was found, so this is not a blocker for MOD-4.

