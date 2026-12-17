# DOM-1 Full-sky anisotropy

- Spec: Part B §6.8 DOM-1 (A5.2 row 4.1, P3; dependency INF-1, merged); rules: §2, §3 (applicability, ledger,
  guards), §4 R1 (the R1 agreement and approximation rules), §5, §7.1, A6.2 (DOM-7 imports DOM-1's exposure-map
  format)
- Branch / FORK: hepstats/dom-1 / bf9f6f7c68d79d196e0c4d833dc76b6482bf5e96 (49f2c40a0 plus PR #483)
- Status: in progress. Step 7 is prepared again at HEAD 34711a8c4: WAITING_JOBS for the requests listed under Batch
  runs.
- Decisions (progress notes cbcc12719, user, and c741fff88, orchestrator):
  1. Both preregistrations are approved as written: null_agreement, sha256 607464c5…, and injection_recovery,
     a0b1d65d…. They are unchanged at HEAD.
  2. A4 #2 (user): the `anisotropy.py` connection is allowed in DOM-1, with outputs byte-identical. This is shown
     by a golden-output check written at FORK.
  3. User: correct the stale "not implemented" sentence in place.
  4. Orchestrator: no full-sky amplitude upper limit in DOM-1. Extending INF-1 is an open item.
  5. The README helper count and the command-reference section number stay as they are; they are set at merge.

## Current state check
- Search commands (worktree at FORK): `rg -l -i 'healpix|sky_anisotropy|multipole|exposure map|anisotrop'` over the
  plugin (docs/dev, CHANGELOG and VALIDATION excluded), then the hits read:
  - `skills/hep-measurement/scripts/anisotropy.py`, 574 lines: right-ascension first harmonic, Rayleigh, Linsley,
    the exposure-map covariance, `AnisotropicNull`, and a power-constrained Neyman upper limit from the Rice law or
    the anisotropic null;
  - its three test modules;
  - `cosmic-ray-measurements.md` §Anisotropy. It is guidance only and says that the full-sky dipole and the
    partial-sky joint fit "are not implemented; they belong to hep-statistics";
  - `core/stats/intervals.py` (INF-1);
  - `core/stats/toy_ensemble.py`;
  - `core/stats/model_spec.py`.
- Findings match the spec's "Current state":
  - no HEALPix code and no full-sky tool exist;
  - `anisotropy.py` has no tool contract and no applicability declaration;
  - `tools/build_applicability_table.py` PREFIXES do not cover hep-measurement scripts;
  - no other package has a sky tool in progress. DOM-7 (point sources) is later and depends on this package.
- Differences from the spec:
  - HEALPix is not installed and no dependency may be added (brief), so the RING scheme is implemented in NumPy (about
    90 lines) and tested against Górski et al. (2005) oracles;
  - scope is narrowed (below); the user must agree to this.

## Scope
- In:
  - `skills/hep-statistics/scripts/sky_anisotropy.py` with the operations `map`, `multipole` and `correlation`;
  - tool contract `sky_anisotropy.json` (1.2.0), with applicability declared for every operation;
  - the exposure-map format `sky-exposure-map/1`;
  - the fast test module;
  - two preregistered studies (the acceptance);
  - registry and doc entries;
  - an appended subsection and links in hep-measurement's `cosmic-ray-measurements.md` §Anisotropy (pre-approved,
    Q4). The guidance stays there, as the spec asks; no new hep-statistics reference is added.
- Narrowed (decision 4):
  - (a) No amplitude upper limit on the full-sky |d|. A correct limit needs a Neyman construction with the dipole
    direction as a nuisance, a supremum over directions, as `anisotropy.py` has for right ascension. G4 forbids
    writing it in L5, and INF-1 has no construction for the norm of a vector parameter. The tool says so and never
    gives a Wald interval. See Open issues 1.
- Also in (decision 2): the spec's second deliverable. `anisotropy.py`'s upper limit is connected to INF-1 by shared
  applicability conditions, without a rewrite (Design, "anisotropy.py connection").
  - The stale sentence in `cosmic-ray-measurements.md` is corrected in place (decision 3).
- Out: no core module, so no OWNERS change; no version bumps; no move or merge of hep-measurement's script (R5b).

## Design
- Pixelization:
  - HEALPix RING, `pix2ang_ring` and `ang2pix_ring` in NumPy;
  - integer ring arithmetic follows Górski et al. (2005), with the equatorial-belt offset as healpy's `t1 + nl4`;
  - nside is a power of 2 up to 64; the pixel area is 4π/(12 nside²).
- Exposure-map format `sky-exposure-map/1` (declared for DOM-7; data-format import, A6.2). It is a JSON object with:
  - `format`;
  - `nside`;
  - `ordering`: `ring` only;
  - `frame`: non-empty; the events must be in the same frame;
  - `exposure`: 12 nside² finite values ≥ 0, relative, constant per pixel, with 0 outside the field of view and at
    least one value > 0;
  - optional `provenance`, `description` and `exposure_unit`; any other key is rejected.

  DOM-7 may import `read_exposure_map`, `pix2ang_ring`, `ang2pix_ring`, `pixel_vectors`, `real_ylm`, `bin_events`,
  `isotropic_directions` and `pair_counts` (the "Importable" list of the module docstring). These names and the format
  are the interface. The definition is in `core-stats-commands.md` §"Full-sky anisotropy". `map
  --ground-latitude-deg --max-zenith-deg --nside --out` writes the declination-only planning exposure of Sommers
  (2001, eq. 4).
- Multipole fit (`multipole`):
  - The joint linear fit of Billoir and Deligny (2008): â = K⁻¹ b, with b = Σ_p n_p Y(u_p) and K = Σ_p ω_p Ω Y Yᵀ, using
    real orthonormal harmonics without the Condon–Shortley phase, so Y_1m = √(3/4π)(x, y, z).
  - The dipole is d = √3 (a_11, a_1-1, a_10)/a_00. Its isotropic covariance is (a_00/√4π) K⁻¹; its fitted-intensity
    covariance is K⁻¹ (Σ μ_p Y Yᵀ) K⁻¹; both go through the delta method.
  - `--lmax` has no default. The dipole carries `conditional_on_lmax`.
  - The fit is repeated at lmax ± 1. `lmax-sensitivity` warns when the χ² of the dipole shift, against the difference
    of the isotropic covariances of the nested fits (both at the declared fit's a_00, so the difference is positive
    semidefinite), gives p < 0.01 [Proposal].
  - `--method inverse-exposure` is Sommers' estimator. It fails on a partial sky (`multipole-coupling`, exit 1): the
    spec's "`fail` if the coupling is ignored".
  - A singular K fails (`coupling-matrix-regular`). `coupling-conditioning` warns above a condition number of 1e6
    [Proposal]. `intensity-positive` warns when the fitted intensity is ≤ 0 in an exposed pixel; the fitted covariance
    is then not computed.
- Isotropy p-value of |d|:
  - the analytic law |d|²N/3 ~ χ²(3) is used only on a uniform full sky with N ≥ 100 (`analytic-null`, on_fail
    calibrate);
  - otherwise `--toys N --seed S` is needed. The toys are multinomial pixel counts from the opaque model-spec model
    `sky_model`, run through `toy_ensemble.run_model` as a plug-in ensemble with numpy-pcg64. Its ledger items and
    warnings are copied in.
  - p = (k + F + 1)/(N + 1). Without toys the run is incomplete (exit 3) and gives no p-value. This satisfies the
    spec's "no analytic Rayleigh law with non-uniform exposure".
- Correlation (`correlation`):
  - cumulative pair counts within the declared scales, computed in blocks; at most 20000 events;
  - isotropic skies as continuous directions, by rejection with ω_p/ω_max per pixel, through `toy_ensemble.run` with
    numpy-pcg64;
  - local p per scale and a global p of the smallest local p over the same toys (the scale trials);
  - `scale-above-pixel` warns for a scale below the pixel size;
  - davies does not apply, because the global p is always toy-calibrated.
- G4: the tool converts data and builds the model; toys go through `toy_ensemble` (L1) and the model through
  `model_spec` (L1). No interval or limit construction is written.
- `anisotropy.py` connection (decision 2, done in 4307bfff0):
  1. Tool contract `contracts/tool_contracts/anisotropy.json` (1.2.0, tool id `ra-anisotropy`) for
     `skills/hep-measurement/scripts/anisotropy.py`. It declares:
     - `exposure`: method `ra-exposure-top-hat`, with conditions:
       - `live-time-positive` (reject; the existing input checks);
       - `field-of-view-model` (warn; top-hat planning model);
     - `harmonic`: method `ra-harmonic-pcl`, with conditions:
       - `cl-range` (reject: CL in [0.5, 1));
       - `gaussian-limit`, N_eff ≥ 100 [Proposal] (warn; the Rice and anisotropic-null laws are large-N);
       - `exposure-map-given` (warn; it is already a warning text);
       - `spurious-modulation` (fail: anti-sidereal Rayleigh p < α; the existing failed status);
       - shared `flip-flopping` applies: a limit is a one-sided choice, as INF-1's `pcl`;
       - shared `davies` and `ensemble-consistency` do not apply: no toys, no scan.
  2. `tools/build_applicability_table.py` PREFIXES gains `skills/hep-measurement/scripts/anisotropy.py`, and the
     table is regenerated.
  3. `harmonic_run` and `exposure` build `core.stats.applicability.Context(load(ENTRY, op))`. `harmonic` also calls
     `ctx.flip_flopping()`. About 25 lines are added, and the module docstring names the ledger.
     - Only `assumption_ledger` is added, as the last key of the output. `ctx.finish` is not used, so warnings,
       status and exit codes are the script's own and unchanged.
     - A fired warn (`gaussian-limit`, `field-of-view-model`) appears in the ledger only. `exposure-map-given` uses
       the existing warning text.
     - There is no `--applicability` flag, so `inputs` is unchanged.
     - The existing rejection and failure paths stay.
  4. Tests:
     - `tests/skills/hep_measurement/anisotropy_cases.py`: 16 fixed CLI cases.
     - `anisotropy_golden.json`: their exit codes, stdout and stderr. They were written in 80c47a132 from the
       unmodified FORK run worktree `run-DOM-1-units-fork`, before the edit. A copy is at
       `$HUB/.hepstats/DOM-1/anisotropy-fork-outputs.json`.
     - `test_anisotropy_ledger.py` checks:
       - identity: same exit and stderr, and `json.dumps(stdout without assumption_ledger, indent=1)` equal byte for
         byte;
       - each condition firing;
       - the shared flip-flopping item;
       - the ledger reaching `result_artifact.py` and `validate_artifact`;
       - the contract equal to the table.

  Effect: the RA limit is described by the same applicability vocabulary and shared flip-flopping condition as INF-1's
  `pcl`, and the publication gate sees its ledger, without a rewrite. A real move of the construction into INF-1 would
  be R5b (move or merge) and is not proposed.

## Verification
- Fast tier, `tests.skills.hep_statistics.test_sky_anisotropy`: 25 tests OK in 2.4 s (login node, Python 3.13, NumPy
  2.4.6). Four-part set:
  - oracles:
    - the RING round trip at every pixel for nside 1 to 32;
    - the nside-1 centres;
    - equal areas: 4×10⁵ uniform points, χ²(767) within 4σ;
    - points near a pixel centre stay in that pixel;
    - Y_lm for l ≤ 2 against closed forms (1e-14), and orthonormal under pixel quadrature at nside 16, l ≤ 4 (2e-3);
    - Asimov skies: the joint fit recovers the injected a_lm exactly on the partial ground map (1e-10);
    - the dipole-only fit equals the coupling prediction a_1 + K11⁻¹K12 a_2;
    - inverse-exposure on a full non-uniform sky gives the injected dipole;
    - joint equals inverse-exposure on a uniform sky;
    - the isotropic covariance on a uniform sky is 3/N per component;
    - pair counts against a double loop;
    - the isotropic pair-count mean against N(N−1)/2·(1−cos ψ)/2;
  - coverage (null calibration): on a uniform full sky the toy p agrees with χ²(3) (600 toys, |Δ| < 0.07). The
    non-uniform agreement and the injection recovery are the preregistered studies;
  - negative benchmarks:
    - a partial sky without toys gives exit 3 and no p;
    - inverse-exposure on a partial sky gives exit 1, `multipole-coupling`;
    - a singular K gives exit 1;
    - a coupled quadrupole gives the `lmax-sensitivity` warning;
    - rejections, exit 2: lmax 0 or 7, lmax missing, toys without a seed, toys 0 or above the cap, nine malformed
      maps, an event without exposure, an incomplete planning-map request, a correlation scale ≤ 0, above 180 or repeated;
    - NumPy missing gives exit 3, and `--help` works without NumPy;
  - label and ledger:
    - the ledger reaches `result_artifact.py` and `validate_artifact`;
    - the gate summary shows `analytic-null` `method-switched`;
    - the contract equals the generated table, and `tool_contract.check` passes;
    - the same seed gives the same toys.
- anisotropy.py connection, login node at 4307bfff0:
  - all 16 golden cases are identical byte for byte without the ledger;
  - `test_anisotropy_ledger` and the three existing anisotropy modules: 33 tests OK (3 skipped).
- Static, login node at 34711a8c4:
  - `ruff check core contracts` and the new or changed files: clean;
  - mypy: no issues in 222 files;
  - `check_naming --base`: pass, no new findings, no baseline growth. At d90b660d6 it had four findings that the first
    run missed, because that run was made before the files were committed: `tmp` in `ang2pix_ring`, and the test
    attributes `sa` and `td`. They were renamed in 34711a8c4;
  - these all pass: `check_wiring --since FORK`, `check_layering`, `check_instruction_text`, `check_routing_static`,
    `build_applicability_table --check`, `capability_map --check`, `tool_contract` on the new contract,
    `skill_scripts` (263 scripts), `insert_interpreter_guard --check` (0 changed) and `reference_inventory` (ok;
    `cosmic-ray-measurements.md` is 24148 B, under the 24 KB soft budget). `check_wiring` and `check_routing_static`
    were rerun at 4307bfff0, and `tool_contract` on `anisotropy.json`: pass.

  No path is joined by string in the new scripts. The full static part runs in the static campaigns.
- Class-1 modules on the login node (lrun):
  - at d90b660d6: the 36 modules that name a changed file, plus `tests.core.test_intervals_studies`: 578 tests OK
    (38 skipped) in 1775 s;
  - at 34711a8c4: 45 modules, the 41 class-1 modules plus the readers of `anisotropy.py` (hep-measurement
    `test_anisotropy*` and `test_cli_contract`, the routing tests, `tests.core.test_intervals_studies`): 638 tests OK
    (41 skipped) in 1755 s. `tests.core.test_intervals_studies` at FORK (in the units-fork run worktree): 11 tests OK (1 skipped); at HEAD: inside the run above, OK.
- Targeted modules (brief rule; `$HUB/.hepstats/DOM-2/modlist2.py` copied to `$HUB/.hepstats/DOM-1/`; FORK..d90b660d6;
  fixed list `$HUB/.hepstats/T2/fixed.list`):
  - 770 modules at d90b660d6 (`modlist2.tsv`): class 1 36, class 2 684, class 3 33 (glob, spec_from_file_location,
    run_path, tool_contracts), iterates-skills 4, fixed 4, help-runner 9;
  - rerun FORK..4307bfff0 (`modlist2.h3.tsv`; the rename commit changes no file set): 773 modules. The three
    hep-measurement modules `test_anisotropy`, `test_anisotropy_weighted_covariance` and the new
    `test_anisotropy_ledger` are added, and none is dropped. units-head2 has 772;
  - class 2 includes the closure of applicability.py (the table was regenerated) and `tests.core.test_intervals_studies`;
  - `tests.adapters.test_batch_privacy` runs alone (batch-privacy campaigns): units-head 769, units-fork 768 (without
    the new module);
  - 177 excluded (`modlist2.excluded.tsv`): 68 registered-profile tests, covered by the static campaigns'
    profile-tests check, and 109 with no edge;
  - every excluded module was grepped for the changed file names and for sys.path.insert, import_module, run_path and
    spec_from_file_location (`excluded_dyn.txt`, 151 hits): plugin-root insertions, the profiles'
    `test_missing_dependency` run_path of their own scripts, the geometry-cases loader and `t08_scenarios`. None names
    or reaches a changed file.

## Independent review
Step 8, 2026-12-17: a fresh-context reviewer, saved by the orchestrator. It reviewed FORK bf9f6f7c6 against HEAD
3733fb5a3, with the tool at 34711a8c4. Findings: `$HUB/.hepstats/tmp/review-dom1/findings.md`. 1 blocking, 7
should-fix and 9 notes. Both study verdicts were confirmed (null_agreement PASS, injection_recovery PASS).
The user decided A4 #2 on 2026-12-17: "Fix (1), record (2)". (1) is SF6 and (2) is SF5.

Dispositions (fixes in the step-9 code commit; evidence in VALIDATION HEPSTATS-DOM1-REVIEW):
- B1, fixed.
  - `_clopper_pearson` uses the log-space incomplete beta function (`_cp_large`) for every n.
  - Tests: (1000, 2000) and seven more points against scipy.stats.beta.ppf (skipped without SciPy), and the CLI with
    `--toys 2000` on the review's case.
  - `main` reports ArithmeticError as JSON (`failure` arithmetic-error, exit 1), with a test.
- SF1, fixed. With `--toys` the lmax-shift chi2 is calibrated with the same toys (`ShiftStatistic`; `p_toys` per
  row; `lmax-sensitivity` checks it). Without toys the contract reason, the row note and the command reference say
  the p is valid only in the Gaussian limit.
  - The existing quadrupole test now uses 200 toys: with 20 the smallest p_toys is 1/21, so the 0.01 check cannot
    fire. The reference says at least 99 toys are needed to reach 0.01.
- SF2, fixed.
  - New warn condition `gaussian-limit` on sigma(a_00) / a_00 > 0.03 `[Proposal]`. The reviewer's numbers justify
    the threshold: the miscalibration is seen at 0.096 (1000 events: tail at the 0.01 quantile 0.010 against 0.018,
    and P(min p < 0.01) 0.072 against about 0.020), and calibration holds at about 0.021 (20000 events: 0.021). 0.03
    sits just above the calibrated point and well below the failing one. The scaling between the two points was not
    measured, so the value stays a proposal.
  - `sigma_amplitude_isotropic` is renamed `sigma_component_rms_isotropic` and documented as sqrt(tr C / 3).
  - Study code paths: not affected. sky_studies.py imports none of the changed functions: `_clopper_pearson` and
    `_cp_large` (docstring only), `run_multipole`, `_lmax_sensitivity`, `main`, and the new `ShiftStatistic` and
    `_calibrate_shifts`. Everything it reaches has the same AST as at 34711a8c4 (checked by AST comparison), so the
    study results stand.
- SF3, fixed. Tests fire `coupling-conditioning` (polar cap, lmax 3) and `intensity-positive` (events at the north
  pole). The capability-matrix row (new and mine, edited in place) now says "four of six conditions fire; cl-range
  and live-time-positive are pre-validated by the existing input checks".
- SF4, fixed and recorded. New tests: global = local p at one scale, and a size test on 150 isotropic skies. The
  covariance pulls (injection pull widths 1.03, 1.01, 1.01) are reported, not tested; this is recorded here, in the
  matrix row and in VALIDATION.
- SF5, recorded as a known limitation (user decision: record): `anisotropy.py` has no `--applicability`, so
  flip-flopping is always not-checked, and spurious-modulation is not-checked without `--time-column`. The gate then
  gives `gate.ledger_not_checked`, which no input clears. No `--applicability` was added. Recorded here, in the
  matrix row and in Open issues 4.
- SF6, fixed (user decision: fix). `anisotropy.py` catches DeclarationMissing and reports it as incomplete (exit 3,
  JSON reason), as `sky_anisotropy.py` does. Its tool contract gains that failure state. Tests were added for both
  scripts. No other output change: the 16 golden cases are identical.
- SF7, fixed.
  - The "unless the exposure is uniform" wording now states the real condition, "a uniform full sky with at least
    100 events", in cosmic-ray-measurements.md, skill-scripts.md and the README.
  - The two older matrix rows (M9 right ascension; the cosmic-ray index) are not mine. Each got only an appended
    sentence: "Superseded for the full-sky dipole and multipole fits by the DOM-1 row below." Their text is
    unchanged apart from the full stop before it.
- Note 1, the recomputed verdicts: they agree with the record; nothing to do.
- Note 2, merges and the bit-identical injection rerun: nothing to do.
- Note 3, the prereg hashes: they match; nothing to do.
- Note 4, fixed by an appended VALIDATION correction (HEPSTATS-DOM1-REVIEW). The prereg file is not edited.
  - The Gaussian-limit tails 0.5, 0.1 and 0.01 are tautological.
  - The column 0.606, 0.069, 0.00096 is chi2(3) at the moment-matched sigma, not the tool's |d|^2 N / 3 law (0.0143,
    7.4e-9, 3.1e-20). The prereg's description of it is wrong.
  - The Gaussian-limit failure is −3.6% at 0.1 and −45% at 0.01, not "neither describes".
- Note 5, recorded. injection_recovery is close to tautological. It draws from the tool's own pixel-centre generator
  (`sky_model`) in one configuration, so it tests the estimator and its covariance on the model's own sky, not the
  pixelization: event positions inside a pixel are not modelled, an effect of about 0.1% of d at nside 8.
- Note 6, recorded, no change.
  - The estimators are correct.
  - lmax 1 on a partial sky passes `multipole-coupling` and is caught only by the `lmax-sensitivity` warn.
  - A d^T C^-1 d statistic would be more powerful than |d|. That would be a later method choice: the preregistered
    studies test |d|.
  - The raw amplitude is Rice-biased. The command reference now says so (`sigma_component_rms_isotropic` paragraph),
    but no condition flags it.
- Note 7, the scope of the `anisotropy.py` change: it is slightly beyond the literal "about 20 lines in
  harmonic_run". There are 5 lines in main for the exposure operation, an 8-line helper and 2 docstring lines. Now add
  the SF6 catch: 3 lines and the docstring's exit-code line. Recorded; the user approved both.
- Note 8, fixed. The capability map moves DOM-1 from hep-measurement's `cosmic-ray-flux` to hep-statistics'
  `fits-and-limits` (fits, significance and look-elsewhere effects); `capability_map.py --write`.
- Note 9, the "Sommers 2001 eq. 4" number: unverified (no network); recorded. The planning model is labelled a
  planning model, and no result depends on the equation number.
- Step-9 checks, at 58b6cf6e9:
  - test_sky_anisotropy 34 OK; test_anisotropy_ledger 6 OK;
  - on the login node, the 78 reader modules of the changed files (`$HUB/.hepstats/DOM-1/readers3.run`): 1675 tests
    OK, 41 skipped;
  - ruff and mypy (222 files) clean;
  - these pass: build_applicability_table --check, capability_map --check, check_instruction_text, check_naming (run
    after the commit; no new findings), check_layering, insert_interpreter_guard --check, check_wiring --since FORK,
    check_routing_static, reference_inventory --check and skill_scripts --check.

## Test timings and optional modules
- `tests.skills.hep_statistics.test_sky_anisotropy`: about 2.4 s, or 11 s with the interpreter start (login node). It
  needs NumPy; the missing-NumPy test simulates its absence. It is not added to `tools/module_timings.json` or
  `tools/optional_modules.json`.
- Study micro-benchmark (timing only, seeds 991 to 993): about 1.3 ms per null item (two ensembles), about 3.5 ms per
  injection sky.

## Studies (preregistered, approved as written)
- `studies/DOM-1/sky_studies.py` has `derive`, `run` and `verdict`. It has no `#!` line, sets dont_write_bytecode, and
  its plugin root is parents[5]. It writes additive counts only.
- `null_agreement.prereg.json`:
  - setting: the nside-8 Sommers map (−35°, 60°, sky fraction 0.729), N = 1000, lmax 2;
  - compares the tool's toy null (the sky_model plug-in stream, identical to run_model's) with this script's own
    brute-force continuous isotropic skies;
  - thresholds: the Gaussian-limit quantiles of |d| at tails 0.5, 0.1 and 0.01 (0.17804, 0.34966, 0.53089), computed
    exactly by spherical quadrature;
  - test: the R1 agreement rule, m = 3, α = 0.05; a toy with no amplitude counts as exceeding (denominator ruling (a));
  - toy count: 6.0×10⁶ per ensemble, from the power tolerance 0.02 relative (R1, β = 0.2, holds for pooled p ≥
    0.00865);
  - reported only: the Rayleigh χ²(3) form with σ̄, as a negative benchmark;
  - seeds 202667001 and 202667002; 15 chunks of 4×10⁵ items, about 2.2 core-hours.
- `injection_recovery.prereg.json`:
  - setting: the nside-16 map, 2000 skies of 5000 events, c_lm (1,1) 0.03, (1,−1) −0.02, (1,0) 0.04, (2,0) 0.1,
    (2,1) 0.03, (2,2) −0.04;
  - test: the bias of the joint lmax-2 dipole per component by the R1 approximation rule (m = 3; τ = 0.1 σ_c, σ_c the
    Asimov fitted-intensity standard deviation: 0.0305, 0.0317, 0.0836);
  - negative control: the lmax-1 fit, whose Asimov coupling bias in z is −0.2773 against a required 0.0186;
  - failed fits up to 1%; seed 202667101; one chunk, about 10 s.
- Result of injection_recovery: PASS. It ran in the one chunk of DOM-1-injection-recovery2-30 (job 8473666),
  2000 runs, 0 failed. Verdict: `sky_studies.py verdict` on that chunk's counts
  (`$HUB/.hepstats/DOM-1/injection.verdict.json`).
  - Joint lmax-2 dipole, bias per component, against the bound τ + z·SE (z = 2.394):

    | component | bias | SE | bound |
    |---|---|---|---|
    | x | −0.00072 | 0.00070 | 0.00473 |
    | y | −0.00080 | 0.00072 | 0.00489 |
    | z | −0.00043 | 0.00189 | 0.0129 |

    Every component is within its bound, and the power condition is met. Reported pull widths are 1.03, 1.01 and 1.01.
  - Negative control, the lmax-1 fit, component z: bias −0.2778 against the predicted −0.2773. The control is valid
    and rejected. Its x and y components are also outside their bounds (−0.0326 and −0.0052).
- Result of null_agreement: PASS. It ran in DOM-1-null-agreement2-24 (c0000, job 8477015) and -36 (c0001 to c0014,
  job 8486632): 15 chunks, attempt a01 each, contiguous from item 0 to 6,000,000.
  - The counts were summed (`$HUB/.hepstats/DOM-1/null.merged.json`) and run through `sky_studies.py verdict`
    exactly as preregistered, at 34711a8c4, with prereg sha256 607464c5… unchanged. The output is
    `$HUB/.hepstats/DOM-1/null.verdict.json`.
  - Runs: 6,000,000 tool and 6,000,000 brute force, 0 failed on each side. The denominator is ruling (a).
  - Results by threshold (z = 2.394):

    | threshold | p_tool | p_brute | difference | bound |
    |---|---|---|---|---|
    | 0.17804 | 0.49830 | 0.49815 | +0.000149 | 0.000691 |
    | 0.34966 | 0.10356 | 0.10369 | −0.000128 | 0.000421 |
    | 0.53089 | 0.01811 | 0.01816 | −0.000046 | 0.000184 |

    All three agree, and the power condition is met at all three.
  - Reported only: the Gaussian-limit tails are 0.5, 0.1 and 0.01, and the isotropic-σ Rayleigh tails are 0.606,
    0.0688 and 0.00096.
- Capability grade: the row stays `tested`. It now names both passed studies (VALIDATION HEPSTATS-DOM1).
  - `robust` would need property, metamorphic and fault-injection tests beyond those recorded.
  - `benchmarked` would need a published record. Neither is claimed.
- The seeds are disjoint from every prereg on hepstats/integration, on every hepstats/* branch, and in the DOM-2,
  DOM-4, DOM-11 and TST-4 worktrees. Every smoke run is disclosed in the preregistrations.

## Batch runs
| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| DOM-1-static-fork-2 | full | bf9f6f7c6 | static-fork (check, static layout; site check resources); 8-node exclusion (add_exclude_wn11); config a26641e4f700, bundle 3b7feb6a74f9; cap 48 core-hours | submitted by the orchestrator (2026-12-17) | 8470967 | COMPLETED, exit 0, 7:27, MaxRSS 2.08 GB, hpa-wn19, end 00:03:45Z | 0.99 | complete (1/1) | 31 pass, 2 skip, 0 fail; equal to static-head2 check by check |
| DOM-1-batch-privacy-fork-8 | pilot (single chunk) | bf9f6f7c6 | batch-privacy-fork (tests.adapters.test_batch_privacy alone; 1 CPU, 2000 MB, 1 h); 8-node exclusion; config 83bc183865e2, bundle e9e8566066cb; cap 3 | submitted by the orchestrator (2026-12-17) | 8473272 | COMPLETED, exit 0, 3:18, MaxRSS 394 MB, hpa-wn19, end 00:36:11Z | 0.06 | complete (1/1) | 1 module OK |
| DOM-1-units-fork-6 | pilot (c0000 of 34) | bf9f6f7c6 | units-fork (768 modules, 34 chunks of 23, throttle 12; worst estimated chunk 1435 s; 1 CPU, 2000 MB, 1 h); config a2412503bb5e, bundle b755bc45b995; cap 69 | rejected by the approver (item 7: list frozen from FORK..d90b660d6, lacking test_anisotropy and test_anisotropy_weighted_covariance); superseded by -28, never submitted | - | - | - | - | - |
| DOM-1-static-head2-18 | full | 34711a8c4 | static-head2 (check, static layout); 8-node exclusion; config 71fad10e9d29, bundle 70d4bfb37769; cap 48 | submitted by the orchestrator (2026-12-17) | 8472075 | COMPLETED, exit 0, 7:03, MaxRSS 2.37 GB, hpa-wn19, end 00:21:06Z | 0.94 | complete (1/1) | 31 pass, 2 skip, 0 fail; equal to static-fork |
| DOM-1-batch-privacy-head2-22 | pilot (single chunk) | 34711a8c4 | batch-privacy-head2 (tests.adapters.test_batch_privacy alone; 1 CPU, 2000 MB, 1 h); config e2297a96a088, bundle fa48f2649f2f; cap 3 | submitted by the orchestrator (2026-12-17) | 8474231 | COMPLETED, exit 0, 3:24, MaxRSS 394 MB, hpa-wn19, end 00:51:37Z | 0.06 | complete (1/1) | 1 module OK, as at FORK |
| DOM-1-units-head2-20 | pilot (c0000 of 34) | 34711a8c4 | units-head2 (772 modules, 34 chunks of 23, throttle 12; worst estimated chunk 1438 s; 1 CPU, 2000 MB, 1 h); config ad25d38ff9ae, bundle 76e9cd3abe84; cap 69 | submitted by the orchestrator (2026-12-17) | 8475497 | COMPLETED, exit 0, 8:26 (estimate 1438 s), MaxRSS 267 MB, hpa-wn19, end 01:16:18Z | 0.14 | pilot c0000 (1/34) | 23 modules OK, 439 tests; full request -34 |
| DOM-1-units-head2-34 | full (c0001-c0033) | 34711a8c4 | units-head2 full (throttle 12); 1 CPU, 2000 MB, 01:30:00; 8-node exclusion; config 7244163fd2e7, bundle 76e9cd3abe84 (as the pilot); cap 104 | submitted by the orchestrator (2026-12-17) | 8487939 | COMPLETED ×33, exit 0; hpa-wn05 20, wn19 9, wn22 4; slowest 734 s, largest MaxRSS 1.05 GB; last end 05:22:49Z | 2.84 | complete (34/34 with the pilot) | 772 modules: 771 OK, 1 NO TESTS RAN (event-display test_page, also at FORK); equal to FORK apart from the two HEAD-only modules |
| DOM-1-units-fork2-28 | pilot (c0000 of 34) | bf9f6f7c6 | units-fork2 (770 modules: the units-head2 list without the HEAD-only test_sky_anisotropy and test_anisotropy_ledger, in units-head2's chunks: chunks 9 and 24 each lose that module and take test_spectrum_transform and test_worked_example from the last chunk, which holds 11; worst estimated chunk 1438 s, at most one module over 300 s per chunk; 1 CPU, 2000 MB, 1 h, throttle 12); 8-node exclusion; config 4f5151575580, bundle bf4b108569ba; cap 69 | submitted by the orchestrator (2026-12-17) | 8472679 | COMPLETED, exit 0, 6:59 (estimate 1438 s), MaxRSS 259 MB, hpa-wn19, end 00:30:29Z | 0.12 | pilot c0000 (1/34) | 23 modules OK, 439 tests, the same modules as units-head2 c0000; full request -32 |
| DOM-1-units-fork2-32 | full (c0001-c0033) | bf9f6f7c6 | units-fork2 full (throttle 12); 1 CPU, 2000 MB, 01:30:00; 8-node exclusion; config bc63e6d74f0a, bundle bf4b108569ba (as the pilot); cap 104 | submitted by the orchestrator (2026-12-17) | 8486939 | COMPLETED ×33, exit 0; hpa-wn05 13, wn19 9, wn22 11; slowest 764 s, largest MaxRSS 1.14 GB; last end 04:47:38Z | 2.95 | complete (34/34 with the pilot) | 770 modules: 769 OK, 1 NO TESTS RAN (event-display test_page) |
| DOM-1-null-agreement2-24 | pilot (c0000 of 15; preregistration approved) | 34711a8c4 | null-agreement2 (study null_agreement, 6.0e6 items, 15 chunks of 4e5, about 9 min each; 1 CPU, 2000 MB, 1 h, throttle 10); config a322393da642, bundle 809e15aee342; cap 31 | submitted by the orchestrator (2026-12-17) | 8477015 | COMPLETED, exit 0, 3:02 (above the 15 s MaxRSS sampling), MaxRSS 52 MB, hpa-wn19, end 01:35:22Z | 0.05 | pilot c0000 (1/15) | counts only; merged with -36: PASS (Studies above) |
| DOM-1-null-agreement2-36 | full (c0001-c0014) | 34711a8c4 | null-agreement2 full (throttle 10); 1 CPU, 1000 MB, 00:30:00; 8-node exclusion; config 40d333036254, bundle 809e15aee342 (as the pilot); cap 16 | submitted by the orchestrator (2026-12-17) | 8486632 | COMPLETED ×14, exit 0; hpa-wn05 12, wn19 2; slowest 170 s, largest MaxRSS 57 MB; last end 04:13:28Z | 0.66 | complete (15/15 with the pilot) | PASS (Studies above) |
| DOM-1-injection-recovery2-26 | pilot (the single chunk; preregistration approved) | 34711a8c4 | injection-recovery2 (study injection_recovery, 2000 items, one chunk; 1 CPU, 2000 MB, 1 h); config 0947de09b8c1, bundle 0f9899f3c30b; cap 3 | rejected by the approver (item 5: a 10 s chunk is below the 15 s MaxRSS sampling); superseded by -30, never submitted | - | - | - | - | - |
| DOM-1-injection-recovery2-30 | pilot (the single chunk; preregistration approved) | 34711a8c4 | injection-recovery2 (same campaign, config 0947de09b8c1 and bundle 0f9899f3c30b, identical to -26); peak memory measured on the login node (below); cap 3 | submitted by the orchestrator (2026-12-17) | 8473666 | COMPLETED, exit 0, 0:22, MaxRSS 18 MB (below the sampling; the login-node measurement, 37.6 MB, stands), hpa-wn19, end 00:39:37Z | 0.01 | complete (1/1: the pilot is the whole study) | PASS (Studies below) |
| DOM-1-static-head3-38 | full | 58b6cf6e9 | static-head3 (check, static layout; site check resources 8 CPU, 16000 MB, 02:00:00, the S6 check values); 8-node exclusion (add_exclude_wn11); config 1c6d28110bc8, bundle 61be9861b68c; cap 48 | submitted by the orchestrator (2026-12-17) | 8499033 | COMPLETED, exit 0, 9:15, MaxRSS 2.29 GB, hpa-wn18, end 15:47:32Z | 1.23 | complete (1/1) | 31 pass, 2 skip, 0 fail; equal to static-fork check by check |
| DOM-1-batch-privacy-head3-40 | pilot (single chunk) | 58b6cf6e9 | batch-privacy-head3 (tests.adapters.test_batch_privacy alone; 1 CPU, 2000 MB, 1 h); 8-node exclusion; config e6d8047e559b, bundle a8a27cd680b1; cap 3 | submitted by the orchestrator (2026-12-17) | 8500190 | COMPLETED, exit 0, 3:47, MaxRSS 393 MB, hpa-wn22, end 15:58:53Z | 0.06 | complete (1/1) | 1 module OK, as at FORK |
| DOM-1-units-head3-42 | pilot (c0000 of 34) | 58b6cf6e9 | units-head3 (the same 772 modules and chunking as units-head2: modlist2 at 58b6cf6e9 gives the same 773-module set, test_batch_privacy run apart; throttle 12; 1 CPU, 2000 MB, 1 h); 8-node exclusion; config 0092343ddab5, bundle 07db778d570b; cap 69 | submitted by the orchestrator (2026-12-17) | 8498896 | COMPLETED, exit 0, 8:04 (estimate 1429 s), MaxRSS 265 MB, hpa-wn05, end 15:24:00Z | 0.13 | pilot c0000 (1/34) | 23 modules OK, the same status and test counts as units-fork2 c0000; full request -44 |
| DOM-1-units-head3-44 | full (c0001-c0033) | 58b6cf6e9 | units-head3 full, in the same campaign as the pilot (throttle 12); 1 CPU, 2000 MB, 01:30:00; 8-node exclusion; config d980b7fba1d3, bundle 07db778d570b (as the pilot); cap 104 | submitted by the orchestrator (2026-12-17) | 8506084 | COMPLETED ×33, exit 0; hpa-wn05 20, wn18 7, wn22 6; slowest 687 s, largest MaxRSS 393 MB; last end 16:55:41Z | 2.29 | complete (34/34 with the pilot) | 772 modules: 771 OK, 1 NO TESTS RAN (event-display test_page, also at FORK); equal to units-fork2 apart from the two HEAD-only modules |

- Superseded before submission: the plain block-5 requests DOM-1-static-fork-1, -static-head-3, -units-fork-5,
  -batch-privacy-fork-7, -units-head-9, -batch-privacy-head-11, -null-agreement-13 and -injection-recovery-15. The
  exclusion requests replace them.
- Superseded at the new HEAD, never submitted:
  - the d90b660d6 requests DOM-1-static-head-4, -units-head-10, -batch-privacy-head-12, -null-agreement-14 and
    -injection-recovery-16;
  - their plain block-5 requests -17, -19, -21, -23 and -25.
  The two study requests were re-frozen too, because the tool file `sky_anisotropy.py` changed: a rename only, in
  34711a8c4. The study script and the preregistrations are unchanged: their sha256 at HEAD are 607464c5… and
  a0b1d65d…, as approved. The run worktrees `$HUB/run-DOM-1-{static-head,units-head,batch-privacy-head,null-agreement,
  injection-recovery}` can be removed.
- Peak memory of injection_recovery (orchestrator ruling 2026-12-17: a login-node measurement counts as the study
  measuring its own peak memory, because the 10 s chunk is shorter than the 15 s MaxRSS sampling):
  - Command, in `$HUB/run-DOM-1-injection-recovery2` at 34711a8c4: `OMP_NUM_THREADS=1 python3
    docs/dev/hep-statistics-plan/studies/DOM-1/sky_studies.py run --prereg <copy of injection_recovery.prereg.json with
    seed 991> --start 0 --stop 2000 --out <tmp>`. It is the full chunk on seed 991, outside the study stream.
  - It ran under a Python wrapper that reads `resource.getrusage(RUSAGE_CHILDREN)`, because `/usr/bin/time` is not
    installed on the login node.
  - Result: exit 0, elapsed 5.25 s, CPU 4.96 s, peak RSS 37.6 MB, against the 2000 MB request.
  - The output was deleted unread. sky_studies.py and the preregistration are unchanged.
- Correction: earlier versions of this record and of resume.json said six requests were "submitted by the
  orchestrator" when they were approved. At that time only static-fork-2 had been submitted. The orchestrator
  submitted the others one after another from its serial queue; none was lost. All eight have now ended, COMPLETED
  with exit 0 (table).
- Collection (2026-12-17 about 03:00Z):
  - Static: static-fork and static-head2 are equal check by check: 33 checks, 31 pass, the same 2 skips
    (claude-plugin-validate, codex-plugin-load), 0 fail.
  - batch-privacy: 1 module OK on both sides.
  - Units pilots: units-fork2 and units-head2 c0000 are the same 23 modules. All OK, 439 tests on each side.
    tests.core.test_constant_literals is not in c0000, so its known race with test_g4sim_digi_packaging_scan did
    not arise here.
  - Scan of every record and output: no NUL bytes, no "Failed to find font", every output JSON parses, every units
    and batch-privacy log has a "Ran" line and OK. The two static `stderr.log` files are empty.
  - Nodes: every job ran on hpa-wn19.
    - At 03:02Z wn19 is not in `sinfo -R`, and `sacctmgr show event nodes=hpa-wn19` has no event since 2026-12-16
      22:00Z.
    - `sinfo -R` shows wn05, wn17 and wn10 drained. wn10 is excluded and drained again since 02:34:40Z, by slurm.
    - The 2-hour windows of the six earlier chunks are closed. units-head2 c0000 (ended 01:16:18Z) closes at
      03:16:18Z, and null-agreement2 c0000 (01:35:22Z) at 03:35:22Z.
    - Recheck at 03:36:18Z, after both windows closed: wn19 is `mixed`, and `sacctmgr show event` has no event
      for it, so no chunk is suspect. `sinfo -R` now lists only hp-rtx6kp01. wn05, wn10 and wn17 are back in
      service. wn05 and wn17 are not on the 8-node exclusion list, so the full runs may land on them.
  - Memory: null-agreement2's pilot ran 182 s, above the 15 s MaxRSS sampling, so its own MaxRSS (52 MB) counts.
    injection-recovery2 ran 22 s; the login-node measurement covers it (37.6 MB, ruling 2026-12-17).
- Full requests, sized from the pilots by the brief's rules. Each is the last request of its campaign:
  - Units, 1 CPU, 2000 MB, 01:30:00. Correction (coordinator, 2026-12-17): this line first gave the worst chunk
    estimate as 1438 s, times 2.1 = 3020 s. That was the c0000 estimate, not the worst chunk. The approver measured
    the worst chunk at 1657 s; times the 2.1 node factor that is 3480 s, and 1:30:00 (5400 s) leaves 1.55× over it.
    The pilots took 419 s and 506 s. 2000 MB is 7.5× the pilots' 267 MB. In the full runs the slowest chunk took
    764 s and the largest MaxRSS was 1.14 GB (below).
  - Null study, 1 CPU, 1000 MB, 00:30:00 for 400000 items per chunk. The pilot took 182 s; 2.1× is 382 s, so the
    limit leaves 4.7×. 1000 MB is 19× the pilot's 52 MB.
  - injection-recovery2 needs no full request: its one chunk is the whole study.
  - The plain block-5 requests -31, -33 and -35 are superseded by the exclusion requests -32, -34 and -36. Each has
    the same bundle as its pilot.
- Collection of the full runs (2026-12-17, about 09:50Z): 80 array tasks, all COMPLETED with exit 0, 0 quarantined.
  Jobs: 8486632 (null-agreement2-36, 14 tasks), 8486939 (units-fork2-32, 33) and 8487939 (units-head2-34, 33),
  about 6.45 core-hours in all.
  - Scan (`$HUB/.hepstats/DOM-1/compare_units_full.py`, output in `compare_units_full.txt`):
    - no NUL bytes and no "Failed to find font";
    - every output JSON parses, and no `runner_error`;
    - every units module log has a "Ran" line;
    - one run directory per chunk, and each list is complete (770 and 772 modules).
  - Units FORK against HEAD, module by module with c0000:
    - FORK: 770 modules, 769 OK, 13,634 tests. HEAD: 772 modules, 771 OK, 13,664 tests.
    - `skills.hep-computing.assets.event-display.test_page` has NO TESTS RAN on both sides, in c0008, as at earlier
      collections.
    - No shared module differs in status or test count.
    - The HEAD-only modules are test_sky_anisotropy (25 OK) and test_anisotropy_ledger (5 OK).
  - Known GATE-4 items:
    - test_constant_literals (c0009) and test_g4sim_digi_packaging_scan (c0030) are in different chunks and both
      OK, so the race could not happen.
    - The three test_t04_evaluation modules (core c0032, layout c0008, tasks c0010) are OK on both sides, so the
      ruled test_t04 deadline issue did not recur.
    - No failure needs attributing.
  - 2-hour drain windows (`sinfo -R` and `sacctmgr show event` checked at 09:47:35Z). wn05 and wn17 are back in
    service (cfd1c5ea8). Last chunk end and window close per node:

    | node | chunks | last chunk end | window closes | events |
    |---|---|---|---|---|
    | hpa-wn05 | 45 | 05:22:49Z | 07:22:49Z | the drain that ended 03:10:59Z, before any chunk started (04:07Z); none after |
    | hpa-wn19 | 20 | 05:14:19Z | 07:14:19Z | none |
    | hpa-wn22 | 15 | 05:21:19Z | 07:21:19Z | none |

    `sinfo -R` lists only hp-rtx6kp01, so no chunk is suspect.
- Step 10 (2026-12-17, about 13:45Z): new HEAD-side campaigns at the final code commit 58b6cf6e9 (step-9 fixes),
  prepared with block 5 and add_exclude_wn11.sh: static-head3-38 (full, S6 check values), batch-privacy-head3-40
  (pilot) and units-head3-42 (pilot c0000).
  - Units list: modlist2.py at 58b6cf6e9, with units-head2 as the earlier list, gives the same 773 modules as at
    4307bfff0 (`$HUB/.hepstats/DOM-1/modlist2.h4.tsv`; class1 53, class2 671, class3 49). It covers:
    - every reader of the changed files;
    - the modules importing applicability.py (the table and both contracts changed);
    - test_coupled_backgrounds_m4 (JSON changed);
    - every reader of anisotropy.py and of the hep-measurement and hep-statistics docs;
    - the whole-tree scanners.
    test_batch_privacy runs apart, so units-head3 is the 772-module units-head2 list in the same order and chunks.
  - The plain block-5 requests -37, -39 and -41 are superseded by -38, -40 and -42.
  - The full units-head3 request follows its pilot. The FORK side (static-fork, batch-privacy-fork, units-fork2) is
    unchanged and already collected.
- Collection of the step-10 jobs (2026-12-17, about 16:20Z). Jobs 8498896 (units-head3-42 pilot), 8499033
  (static-head3-38) and 8500190 (batch-privacy-head3-40): all COMPLETED with exit 0, 0 quarantined, one run directory
  per chunk.
  - Scan:
    - no NUL bytes and no "Failed to find font";
    - every output JSON parses, and no `runner_error`;
    - every module log has a "Ran" line (the static stdout and stderr logs are not unittest logs; stderr is empty).
  - Comparison with FORK:
    - static-head3 equals static-fork check by check: 33 checks, 31 pass, the same 2 skips.
    - batch-privacy-head3: 1 module OK, as at FORK.
    - units-head3 c0000 equals units-fork2 c0000 module by module: 23 modules OK, with the same statuses and test
      counts.
  - 2-hour drain windows:

    | node | chunk | window closes | status at 16:20Z |
    |---|---|---|---|
    | hpa-wn05 | pilot, ended 15:24:00Z | 17:24:00Z | not in `sinfo -R`, no `sacctmgr` event since 13:00Z |
    | hpa-wn18 | static, ended 15:47:32Z | 17:47:32Z | not in `sinfo -R`, no `sacctmgr` event since 13:00Z |
    | hpa-wn22 | batch-privacy, ended 15:58:53Z | 17:58:53Z | not in `sinfo -R`, no `sacctmgr` event since 13:00Z |

    The windows were still open at collection; recheck after 17:59Z.
- Full request DOM-1-units-head3-44 (c0001 to c0033): in the same campaign units-head3, with the same bundle as the
  pilot. c0000 is not resubmitted. Sized by the brief's phase-4 rule:
  - Per module: the max of tmax.json (`$HUB/.hepstats/DOM-2/tmax.json`; the other packages' copies give the same
    sums) and every measured "Ran ... in" time in units-fork2, units-head2 and the -42 pilot.
    test_cli_input_fuzz_scripts_a is set to 181 s and _b to 132 s. Modules without a tmax entry (37) take their
    measured times from the approver's collection (`$HUB/.hepstats/tmp/approver-dom1c/ran.txt`).
  - The times are summed per chunk in the units-head2 order. Script: `$HUB/.hepstats/DOM-1/size_units_head3.py`;
    output in `size_units_head3.txt`.
  - Result: the worst chunk is c0006 at 1618 s (test_model_comparison 602 s). The approver's figure for the same
    lists is 1657 s (c0002) and is the larger, so it governs: × 2.1 = 3480 s. That is within 1.2× of 1 h, so the
    request is 1:30:00, which leaves 1.55× over it.
  - The pilot took 484 s against its 1429 s estimate. 2000 MB is 7.5× the pilot's 265 MB.
  - The plain block-5 request -43 is superseded by -44.
- Collection of DOM-1-units-head3-44 (job 8506084, 2026-12-17 about 17:00Z): 33 of 33 tasks COMPLETED with exit 0, 0
  quarantined, about 2.29 core-hours.
  - Merged with c0000 of pilot -42: 34 chunks, attempt a01 each, contiguous from item 0 to 772.
  - Scan (`$HUB/.hepstats/DOM-1/compare_units_head3.py`, output in `compare_units_head3.txt`):
    - no NUL bytes and no "Failed to find font";
    - every output JSON parses, and no `runner_error`;
    - every module log has a "Ran" line;
    - one run directory per chunk, and the list is complete.
  - Comparison with units-fork2, module by module (status and test count):
    - FORK: 770 modules, 769 OK, 13,634 tests. HEAD at 58b6cf6e9: 772 modules, 771 OK, 13,674 tests.
    - No shared module differs.
    - The HEAD-only modules are test_sky_anisotropy (34 OK) and test_anisotropy_ledger (6 OK).
    - `skills.hep-computing.assets.event-display.test_page` has NO TESTS RAN on both sides.
  - Known items:
    - test_constant_literals (c0009) and test_g4sim_digi_packaging_scan (c0030) are both OK.
    - The three test_t04_evaluation modules are OK.
    - test_g4sim_digi_fuzz is OK; its pre-existing seed-3386122464 failure did not occur.
    - No failure needs attributing.
  - Drain windows (`sinfo -R` and `sacctmgr show event` at 17:00:09Z): no event on wn05, wn18 or wn22 since 13:00Z,
    and `sinfo -R` lists only hp-rtx6kp01.

    | node | last chunk end | window closes | state at 17:00Z |
    |---|---|---|---|
    | hpa-wn05 | pilot 15:24:00Z; full 16:55:41Z | 17:24:00Z; 18:55:41Z | open |
    | hpa-wn18 | static 15:47:32Z; full 16:55:32Z | 17:47:32Z; 18:55:32Z | open |
    | hpa-wn22 | batch-privacy 15:58:53Z; full 16:54:46Z | 17:58:53Z; 18:54:46Z | open |

    The last window closes at 18:55:41Z, and the orchestrator rechecks.
- Step 10 result: at the final code commit 58b6cf6e9, static, batch-privacy and the 772 targeted unit modules equal
  FORK apart from the two HEAD-only modules.
- Superseded at the approver's review: -6 and -26 (rejected), and the plain block-5 requests -27 and -29. At the full
  requests: the plain block-5 requests -31, -33 and -35. The old
  units-fork campaign stays unsubmitted.
- HEAD for every HEAD-side campaign is 34711a8c4. The later record commit changes only this file. The FORK-side
  requests are unchanged.
- Nodes: `sinfo -R` on 2026-12-16, at about 19:10Z and again before the re-freeze, shows hpa-wn05, -wn10 and -wn17 drained (ceph_write_problem). wn10
  is in the exclusion list; wn05 and wn17 cannot be scheduled.
- Expected use is about 34 core-hours in all, within the 2000 per package:
  - static: about 1 core-hour each;
  - units: about 13.4 core-hours each side;
  - batch-privacy: about 0.05 each;
  - studies: about 2.2 and under 0.01.

## Open issues
1. Full-sky amplitude upper limit (decision 4: not in DOM-1). Open item: extend INF-1 with a Neyman construction on the
   norm of a vector parameter, with its direction as a nuisance. That is a sup over a direction grid,
   power-constrained like `anisotropy.py`. `sky_anisotropy.py` would then call it. Until then the tool says it gives
   no limit.
2. README helper count ("sixty-seven") and the command-reference section number (42): kept as decided. They are set at
   merge, together with DOM-2.
3. The user accepted the added `assumption_ledger` key of `anisotropy.py` on 2026-12-17 (progress 0adb309a5). It
   gets the ledger through the context, but it does not use `ctx.finish`: decision 2 keeps the
   outputs byte-identical. A fired warn is therefore in the ledger only and not in `warnings`. If hep-measurement
   wants these warnings in the output, that is a later, visible output change.
4. Known limitation (review SF5, user decision 2026-12-17 "record"): `anisotropy.py` has no `--applicability`.
   flip-flopping is therefore always not-checked, and spurious-modulation is not-checked without `--time-column`. The
   publication gate gives `gate.ledger_not_checked`, which no input clears. The INF-1 connection is shared vocabulary
   only. Adding `--applicability` is a later, visible change and needs the user.
5. The covariance pulls of the joint fit (injection pull widths 1.03, 1.01, 1.01) are reported, not tested (review
   SF4).
6. The `gaussian-limit` threshold 0.03 is a proposal, bracketed by the reviewer's two points (0.021 calibrated, 0.096
   not). The scaling between them was not measured.
