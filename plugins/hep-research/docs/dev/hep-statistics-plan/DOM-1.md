# DOM-1 Full-sky anisotropy

- Spec: Part B §6.8 DOM-1 (A5.2 row 4.1, P3; dependency INF-1, merged); rules: §2, §3 (applicability, ledger,
  guards), §4 R1 (the R1 agreement and approximation rules), §5, §7.1, A6.2 (DOM-7 imports DOM-1's exposure-map
  format)
- Branch / FORK: hepstats/dom-1 / bf9f6f7c68d79d196e0c4d833dc76b6482bf5e96 (49f2c40a0 plus PR #483)
- Status: in progress. Step 7 is prepared: WAITING_JOBS for the requests listed under Batch runs. Two items need an
  answer first: the two study preregistrations need approval (A4 #5), and the A4 question on connecting hep-measurement's
  `anisotropy.py` limit to INF-1 is open (Open issues 1).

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
- Narrowed (needs the user's agreement):
  - (a) No amplitude upper limit on the full-sky |d|. A correct limit needs a Neyman construction with the dipole
    direction as a nuisance, a supremum over directions, as `anisotropy.py` has for right ascension. G4 forbids
    writing it in L5, and INF-1 has no construction for the norm of a vector parameter. The tool says so and never
    gives a Wald interval. Open issues 2 lists the options.
  - (b) The spec's second deliverable, connecting `anisotropy.py`'s upper limit to INF-1 by sharing applicability
    conditions without a rewrite, needs edits to hep-measurement's script and tests. Those edits go beyond the
    pre-approved appends and links. They are drafted below (Design, "Draft: anisotropy.py connection") and asked as A4
    (Open issues 1), not done.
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
- Draft: `anisotropy.py` connection (the A4 question, not implemented):
  1. A tool contract `contracts/tool_contracts/anisotropy.json` (1.2.0) for `skills/hep-measurement/scripts/
     anisotropy.py`. It declares:
     - `exposure`: method `ra-exposure`; condition `fov-model-declared` (warn: top-hat planning model);
     - `harmonic`: method `ra-harmonic-pcl`, with conditions:
       - `cl-range` (reject: CL in [0.5, 1));
       - `gaussian-limit`, N_eff ≥ 100 [Proposal] (warn; the Rice and anisotropic-null laws are large-N);
       - `exposure-map-given` (warn; it is already a warning text);
       - `spurious-modulation` (fail: anti-sidereal Rayleigh p < α; the existing failed status);
       - shared `flip-flopping` applies: a limit is a one-sided choice, as INF-1's `pcl`;
       - shared `davies` and `ensemble-consistency` do not apply: no toys, no scan.
  2. `tools/build_applicability_table.py` PREFIXES gains `skills/hep-measurement/scripts/anisotropy.py`, and the
     table is regenerated.
  3. `harmonic_run` builds `core.stats.applicability.Context(load(ENTRY, "harmonic"))`, makes the four checks and
     `ctx.flip_flopping()`, and adds `assumption_ledger` to the output. About 20 added lines. No number, status or exit
     code changes: the existing rejection and failure paths stay and are recorded in the ledger.
  4. `tests/skills/hep_measurement/test_anisotropy_ledger.py` gets:
     - the declarations equal to the contract;
     - each condition firing;
     - the ledger reaching `result_artifact.py`;
     - unchanged outputs on the existing fixtures.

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
- Static, login node at d90b660d6:
  - `ruff check core contracts` and the new files: clean;
  - mypy: no issues in 222 files;
  - `check_naming --base`: exit 0, no baseline growth;
  - these all pass: `check_wiring --since FORK`, `check_layering`, `check_instruction_text`, `check_routing_static`,
    `build_applicability_table --check`, `capability_map --check`, `tool_contract` on the new contract,
    `skill_scripts` (263 scripts), `insert_interpreter_guard --check` (0 changed) and `reference_inventory` (ok;
    `cosmic-ray-measurements.md` is 23993 B, under the 24 KB soft budget).

  No path is joined by string in the new scripts. The full static part runs in the static campaigns.
- Class-1 modules on the login node at HEAD (lrun): the 36 modules that name a changed file, plus
  `tests.core.test_intervals_studies`. Result: 578 tests OK (38 skipped) in 1775 s. `tests.core.test_intervals_studies` at FORK (in the units-fork run worktree): 11 tests OK (1 skipped); at HEAD: inside the run above, OK.
- Targeted modules (brief rule; `$HUB/.hepstats/DOM-2/modlist2.py` copied to `$HUB/.hepstats/DOM-1/`; FORK..d90b660d6;
  fixed list `$HUB/.hepstats/T2/fixed.list`):
  - 770 modules (`modlist2.tsv`): class 1 36, class 2 684, class 3 33 (glob, spec_from_file_location, run_path,
    tool_contracts), iterates-skills 4, fixed 4, help-runner 9;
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

## Test timings and optional modules
- `tests.skills.hep_statistics.test_sky_anisotropy`: about 2.4 s, or 11 s with the interpreter start (login node). It
  needs NumPy; the missing-NumPy test simulates its absence. It is not added to `tools/module_timings.json` or
  `tools/optional_modules.json`.
- Study micro-benchmark (timing only, seeds 991 to 993): about 1.3 ms per null item (two ensembles), about 3.5 ms per
  injection sky.

## Studies (preregistered, A4 #5; not run)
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
- The seeds are disjoint from every prereg on hepstats/integration, on every hepstats/* branch, and in the DOM-2,
  DOM-4, DOM-11 and TST-4 worktrees. Every smoke run is disclosed in the preregistrations.

## Batch runs
| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| DOM-1-static-fork-2 | full | bf9f6f7c6 | static-fork (check, static layout; site check resources); 8-node exclusion (add_exclude_wn11); config a26641e4f700, bundle 3b7feb6a74f9; cap 48 core-hours | not submitted | - | - | - | - | - |
| DOM-1-static-head-4 | full | d90b660d6 | static-head (same); 8-node exclusion; config 31c115dee062, bundle 7086f8523187; cap 48 | not submitted | - | - | - | - | - |
| DOM-1-batch-privacy-fork-8 | pilot (single chunk) | bf9f6f7c6 | batch-privacy-fork (tests.adapters.test_batch_privacy alone; 1 CPU, 2000 MB, 1 h); 8-node exclusion; config 83bc183865e2, bundle e9e8566066cb; cap 3 | not submitted | - | - | - | - | - |
| DOM-1-batch-privacy-head-12 | pilot (single chunk) | d90b660d6 | batch-privacy-head (same); config 0fd02e0c1f6a, bundle 423def31391e; cap 3 | not submitted | - | - | - | - | - |
| DOM-1-units-fork-6 | pilot (c0000 of 34) | bf9f6f7c6 | units-fork (768 modules, 34 chunks of 23, throttle 12; worst estimated chunk 1435 s; 1 CPU, 2000 MB, 1 h); config a2412503bb5e, bundle b755bc45b995; cap 69 | not submitted | - | - | - | - | - |
| DOM-1-units-head-10 | pilot (c0000 of 34) | d90b660d6 | units-head (769 modules, same); config 0af9bcd71d95, bundle cd7626aab9d5; cap 69 | not submitted | - | - | - | - | - |
| DOM-1-null-agreement-14 | pilot (c0000 of 15; needs the preregistration approved first) | d90b660d6 | null-agreement (study null_agreement, 6.0e6 items, 15 chunks of 4e5, about 9 min each; 1 CPU, 2000 MB, 1 h, throttle 10); config 48a372a68ee2, bundle 50890ceacc49; cap 31 | not submitted | - | - | - | - | - |
| DOM-1-injection-recovery-16 | pilot (the single chunk; needs the preregistration approved first) | d90b660d6 | injection-recovery (study injection_recovery, 2000 items, one chunk; 1 CPU, 2000 MB, 1 h); config 39820dfb3e2f, bundle 049a89f25689; cap 3 | not submitted | - | - | - | - | - |

- Superseded before submission: the plain block-5 requests DOM-1-static-fork-1, -static-head-3, -units-fork-5,
  -batch-privacy-fork-7, -units-head-9, -batch-privacy-head-11, -null-agreement-13 and -injection-recovery-15. The
  exclusion requests replace them.
- HEAD for every HEAD-side campaign is d90b660d6 (code, tests, docs, registries, study and preregistrations). The later
  record commit changes only this file.
- Nodes: `sinfo -R` on 2026-12-16 at about 19:10Z shows hpa-wn05, -wn10 and -wn17 drained (ceph_write_problem). wn10
  is in the exclusion list; wn05 and wn17 cannot be scheduled.
- Expected use is about 34 core-hours in all, within the 2000 per package:
  - static: about 1 core-hour each;
  - units: about 13.4 core-hours each side;
  - batch-privacy: about 0.05 each;
  - studies: about 2.2 and under 0.01.

## Open issues
1. A4 (coordination, hep-measurement): should `anisotropy.py`'s upper limit be connected to INF-1 by the draft above?
   That is a new contract, an extended PREFIXES, about 20 additive lines in `harmonic_run` and a new test module, with
   no change to outputs.
   - (a) Yes, in DOM-1 as a follow-up commit before step 8 (recommended: it is the spec's second deliverable, and it is
     additive).
   - (b) Yes, as a separate package that hep-measurement owns.
   - (c) No; record it as a spec deviation.
2. The full-sky amplitude upper limit is not provided (scope narrowed under G4). Options:
   - (a) a follow-up INF-1 extension: a Neyman construction on the norm of a vector parameter with its direction as a
     nuisance (sup over a direction grid, power-constrained like `anisotropy.py`), which `sky_anisotropy.py` would then
     call (recommended);
   - (b) implement it inside `sky_anisotropy.py`, a G4 deviation;
   - (c) leave it out and record it.
3. README count: this branch says "sixty-seven helpers". DOM-2 makes the same edit, so the merge must say
   sixty-eight.
4. The sentence in `cosmic-ray-measurements.md` that the full-sky dipole and the joint fit "are not implemented" is
   left as it is. The appended subsection that follows it points to the tool. Only appends were pre-approved; the
   owner may want to edit the sentence.
5. Preregistrations `null_agreement` and `injection_recovery` await approval (A4 #5). Until a study passes, the
   capability row claims no coverage beyond the fast tier.
