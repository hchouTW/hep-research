# FUP4-DOM1 DOM-1 full-sky amplitude upper limit: INF-1 extension with a vector-norm construction

- Spec: Part B §6.8 DOM-1 (correctness condition "amplitude upper limits must not use symmetric Wald intervals"),
  §6.2 INF-1, §2.1 G4, §7.1, A9.6. Source of the item: gate-4 evaluation `gate4-eval-9a53e877a.md`, "Open items"
  (line 121: "DOM-1: no full-sky amplitude upper limit; extending INF-1 with a vector-norm construction is an open
  item") and `gate4-conditions-0f4aa6111.md` (DOM-1 row: "scope narrowed (no full-sky amplitude UL, ruling 12-16)");
  development notes outside the repository. User 2026-12-19: "fix Open items recorded at gate 4".
- Branch / FORK: hepstats/fup4-dom1 / 8dc32d3e1 (hepstats/integration after FUP4-LAYER; main 0.82.0 is cb5eef14f)
- Status (2026-12-21): DONE, ready for integration. Code and tests are final at f27a0fd53, and the record is
  updated after it. Step 8: review r1 at df1edeff3 was ACCEPT-COND. Its blocking conditions F1 (readers at the final
  commit: readers-final2-27, 121/121 OK), F2 (final node check) and F4 (core-hours) are met. The recommended F3,
  F5 and F6 are applied. Step 10 is complete. The study verdict is PASS. CORE_VERSION 2.6.0 is shared with
  FUP4-R3B: whichever merges second keeps 2.6.0 and both CHANGELOG bullets (block 3, orchestrator).

## Current state check
- Premise checked at FORK (sibling packages found their items already resolved; this one is not):
  - `git log 9a53e877a..8dc32d3e1 -- skills/hep-statistics/scripts/sky_anisotropy.py core/stats/intervals.py
    docs/dev/hep-statistics-plan/DOM-1.md skills/hep-measurement/scripts/anisotropy.py`: no commits. The 13 commits
    after 9a53e877a are the 0.82.0 release and FUP4-LAYER (check_layering, matrix_element).
  - `sky_anisotropy.py:767-769` still writes `"upper_limit": {"computed": false, "note": "no amplitude upper limit
    here ..."}`; `core-stats-commands.md` §"Full-sky anisotropy" line 50 says the general engine has no such
    construction; DOM-1.md Open issues 1 keeps it open.
  - `grep -n -i -E 'norm|vector|rice' core/stats/intervals.py`: no construction for the norm of a vector parameter.
    INF-1's constructions (wald, profile, neyman, cls, pcl, lrt) all take one scalar POI of a model-spec model; the
    toy Neyman construction treats nuisances by the declared ensemble (plug-in), not by a supremum, so it cannot
    give a limit valid for every dipole direction.
- Existing related code:
  - `skills/hep-measurement/scripts/anisotropy.py:201-403`: the 2-component case (right-ascension first harmonic):
    `rice_cdf` (isotropic null, Poisson mixture of chi-square CDFs), `AnisotropicNull` (bivariate normal over the
    disk, closed-form radial integral, periodic trapezoid in the polar angle, supremum over a 72-point phase grid
    aligned with the eigen-axes), `amplitude_upper_limit` (Neyman, power-constrained at the expected limit = the
    limit at the median isotropic amplitude; cl in [0.5, 1)). It is L5 code of another skill; it stays untouched.
  - `sky_anisotropy.py` `multipole`: dipole vector d = sqrt(3) (a_11, a_1-1, a_10) / a_00 with Gaussian-limit
    covariances (`covariance_isotropic`, `covariance_fitted`), the `gaussian-limit` condition (warn above
    sigma(a_00)/a_00 = 0.03).
- Literature basis checkable offline (repo evidence ledger `docs/evidence/statistics/`):
  - hepstats:S02 / claim C05 (Cowan, Cranmer, Gross, Vitells 2011, "Power-Constrained Limits", abstract+metadata):
    the power constraint. Usable as "general method" only, no numeric quotation.
  - hepstats:S13 (PDG Statistics review 2026, page): the Neyman construction in general (claim C03 is about CLs; no
    ledger claim covers the supremum over a nuisance).
  - Feldman and Cousins 1998 (`docs/evidence/scifix-sources.json`): not needed for a one-sided construction.
  - Not in the ledger, so not cited: Rice (1944), the noncentral chi distribution, Anderson's theorem (1955), Imhof
    (1961), Linsley (1975), Sommers (2001), Billoir and Deligny (2008). The mathematical facts used are instead
    verified by the oracle tests (closed forms checked against independent quadrature and seeded Monte Carlo).
- Feasibility (login-node micro-benchmark, stdlib only, no study seed, nothing coverage-related computed;
  `$HUB/.hepstats/tmp/FUP4-DOM1/proto.py`): the 3-component ball probability P(|x| <= R), x ~ N(mu, C), computed
  as Gauss-Legendre in cos(theta) x periodic trapezoid in phi with the radial integral in closed form, agrees with
  the isotropic closed form Phi(R - s) - Phi(-R - s) - [phi(R - s) - phi(R + s)] / s (sigma = 1) to 1e-15 at four
  (R, s) points, and with 4e5 seeded Monte Carlo draws (seed 12345, outside every study stream) for C =
  diag(1, 0.3, 0.05) within 0.14 binomial sd; it converges by n = 16 nodes; about 7 ms per evaluation at n = 32.

## Scope
- In (pending the decision below): a one-sided Neyman upper limit on the norm s = |a| of a 1- to 3-component
  Gaussian estimate a-hat ~ N(a, C) with a known covariance C, the direction a / |a| a nuisance handled by the
  supremum over directions, power-constrained at the expected limit (as `anisotropy.py`, so never empty); its use in
  `sky_anisotropy.py multipole` for the full-sky dipole amplitude |d| behind a new opt-in flag and a new output key.
- Out: higher multipole amplitudes with an anisotropic covariance (k = 2l + 1 >= 5 components; the direction
  supremum over S^(k-1) is not tractable on a grid; they stay "not computed"); any change of `anisotropy.py`
  (hep-measurement; a later R5-style consolidation could route it to the core function); no change of released
  outputs (A4 #8): without the new flag every DOM-1 output is byte-identical to FORK.

### Where it lives (decision needed, A4 #3)
- Option A (recommended): additive importable functions in `core/stats/intervals.py` (INF-1):
  `norm_cdf(radius, mean, covariance)` and `norm_upper_limit(estimate, covariance, cl=0.95, power_constrained=True)`.
  No new subcommand, so `contracts/tool_contracts/intervals.json` and `applicability_table.json` are unchanged;
  standard library only (as the module says); added to the module's "Importable" list. Core API addition:
  CORE_VERSION 2.5.0 -> 2.6.0 (minor) in the CHANGELOG Unreleased entry (A4 #3). Purely additive: no existing
  function changes, no other skill's file is touched. Reasons: the gate-4 item names INF-1; G4 forbids inference
  code in L5; one place for the construction that DOM-7 (point sources) and a later `anisotropy.py` consolidation can
  reuse; the fewest registry changes.
- Option B: a new core module `core/stats/norm_limits.py` (helper without CLI). Same CORE_VERSION minor, plus
  `core/OWNERS.json` `modules.stats.files`, `HELPERS` and `NO_CLI` entries and a guide section (A3.1). Cleaner file,
  more registry churn and a new module name in the load budget.
- Option C: a DOM-1-local construction in `sky_anisotropy.py`. No core change, but it is inference code in L5
  (G4); the gate-4 G4 audit already lists sky_anisotropy's own Clopper-Pearson and chi2 code (G4-6, G4-7). Not
  recommended.
- Option D: the existing toy Neyman construction on a model-spec Gaussian-vector model. It profiles or plugs in the
  direction instead of taking the supremum, so the limit is not valid for every direction, and it needs toys per
  limit. Not recommended.

## Design (for option A; applies to B with the module name changed)
- Construction. For true s and unit direction u, P_s,u(R) = P(|a-hat| <= R | a = s u, C). A value s is excluded at
  level cl when P_s,u(r_obs) < 1 - cl for every u (supremum over the nuisance). P_s,u(R) is non-increasing in s for
  each u (the density is centrally symmetric and unimodal and the ball is convex and symmetric; the same argument
  `AnisotropicNull.neyman` uses), so the allowed set is an interval [0, s_up] found by bisection. Neyman limit
  s_up(r_obs); expected limit s_exp = s_up(median of |a-hat| at s = 0); reported limit max(s_up, s_exp), with
  `neyman_limit`, `expected_limit`, `power_constrained` (S02 / C05: the power constraint). cl in [0.5, 1) as in
  `anisotropy.py` (below 0.5 the expected limit is empty).
- Probabilities: isotropic C = sigma^2 I (relative tolerance 1e-12, as ISOTROPY_RTOL): closed forms, no direction
  dependence (k = 1 folded normal Phi((R - s)/sigma) - Phi((-R - s)/sigma); k = 2 the Poisson mixture of chi-square
  CDFs; k = 3 the closed form above). Otherwise in the eigenbasis of C: k = 2 the disk integral of `AnisotropicNull`
  (re-implemented in core, not imported from hep-measurement); k = 3 Gauss-Legendre in cos(theta) x trapezoid in
  phi with the closed-form radial integral, node counts scaled with sqrt(lambda_max / lambda_min) and s /
  sqrt(lambda_min) and capped; the supremum over u on a declared grid in one octant (quadrant) of the eigenbasis
  (the law of |a-hat| is invariant under reflections about the eigen-axes), then refined by golden-section around
  the best grid point; the grid step is reported (`direction_grid_deg`). Far from the noise (s above 40 sigma) the
  second-order Gaussian form, as `AnisotropicNull`.
- `sky_anisotropy.py multipole --upper-limit-cl CL` (new, optional; method joint only; inverse-exposure has no
  Gaussian-limit covariance and is refused with exit 2): the new key `amplitude_upper_limit` {statistic "dipole
  amplitude |d|", confidence_level, upper_limit, neyman_limit, expected_limit, power_constrained,
  median_isotropic_amplitude, covariance "covariance_isotropic", direction_grid_deg, construction text}. The
  covariance is the isotropic-null Gaussian-limit covariance of d (as `anisotropy.py` uses the null covariance);
  this is valid in the Gaussian limit (existing `gaussian-limit` condition) and for small amplitudes, which the
  coverage study checks end to end on multinomial skies. The existing `upper_limit` key is not changed (A4 #8);
  its note gains nothing. Tool contract `sky_anisotropy.json` 1.2.0 -> 1.3.0 (an optional input and output, Q6);
  no new applicability condition (so `applicability_table.json` is not regenerated and the ~270-module class-1
  closure of the 2026-12-08 rule (a) is avoided).
- Tests first (four-part set, §7.1), fast tier, in `tests/core/test_intervals_norm_limit.py` and
  `tests/skills/hep_statistics/test_sky_anisotropy.py` (appended):
  - oracles: k = 1 isotropic equals the folded-normal Neyman limit and tends to the one-sided bounded limit
    x + z_cl sigma for |x| / sigma >= 8 (1e-9 relative); k = 2 isotropic equals `anisotropy.amplitude_upper_limit`
    (Rice) to 1e-9 and k = 2 anisotropic agrees with `AnisotropicNull.neyman` within its grid error (read-only use
    of the hep-measurement script in a test); k = 3 isotropic CDF equals the closed form to 1e-12; k = 3 anisotropic
    CDF agrees with seeded Monte Carlo (seed outside every study stream) within z = 4 binomial sd;
  - negatives: non-symmetric, singular or non-positive-definite C, k > 3 with anisotropic C, cl outside [0.5, 1),
    NaN or infinite input, `--upper-limit-cl` with `--method inverse-exposure`;
  - invariants: rotation (a-hat -> Q a-hat, C -> Q C Q^T gives the same limit), scale equivariance (x c), monotone
    non-decreasing in |a-hat|, limit >= expected limit, isotropic limit independent of the direction of a-hat;
  - boundary: a-hat = 0 gives the expected limit with power_constrained true; cl = 0.5 gives expected limit 0;
    far-from-noise continuity at the 40-sigma switch;
  - DOM-1 output byte-compare: `multipole` outputs without the flag identical at FORK and HEAD on the test module's
    synthetic skies (A4 #8).
- Coverage study (A9.6 tier "study"), preregistered and committed before the first request, pilot first:
  `docs/dev/hep-statistics-plan/studies/FUP4-DOM1/norm_limit_coverage.{py,prereg.json}`. Draft: a partial-sky
  exposure map (Sommers ground exposure, nside 8, lmax 1), a fixed event count chosen so sigma(a_00)/a_00 < 0.03;
  true dipoles s in {0, s_exp, 2 s_exp} (s_exp from the isotropic covariance, fixed in the prereg before any toy)
  along the poorest-exposed axis; multinomial skies p_p proportional to omega_p (1 + d . u_p); cl 0.95; criterion
  per point coverage >= 0.95 - z_{1-0.05/3} sigma_binom, 3000 toys each (sigma_binom about 0.004); denominator rule
  (a) of the 2026-12-14 ruling (a toy without a limit counts as not covering); seed block from 202666201 up,
  checked disjoint through the toy_seed streams; the 2-component and isotropic k = 3 cases are covered by the exact
  oracles. Estimated cost about 15 core-hours with the pilot (micro-benchmark to be redone at step 5).
- Records at step 9: CHANGELOG Unreleased (CORE_VERSION 2.6.0, the new functions, the new flag and key),
  VALIDATION section, core-stats-commands.md §"Full-sky anisotropy" (append; the line-50 sentence corrected in place
  only with approval, as DOM-1 decision 3), capability-matrix row note, DOM-1 Open issues 1 closed by reference
  (append-only note in this record, DOM-1.md untouched).

## Implementation notes (step 6, as built at 5bdaadd11)
- Departures from the Design above:
  - quadrature: polar coordinates about the mean direction, with a Gauss-Legendre panel within 12 sqrt(lambda_max)
    / |mean| of it and one beyond. Within 4 sigma_max of the origin the polar axis is the largest-variance axis
    instead. The radial integral is in closed form, with no 40-sigma Gaussian switch. Node counts: max(20,
    8 sqrt(ratio)) for 3 components and max(64, 40 sqrt(ratio)) for 2. Measured accuracy: at most 4.5e-8 against a
    5x-refined reference over 175 cases (eigenvalue ratios 1 to 100, means 0 to 8 sigma, radii 0.2 to 7). At 40
    sigma the second-order Gaussian law is off by 4e-3, while the quadrature agrees with Monte Carlo.
  - direction search: grid of 5 deg (2 components) or 10 deg (3) in one quadrant or octant of the eigenbasis, at
    0.6x nodes, then a pattern search at full nodes down to 0.1 deg.
  - root finding: Illinois regula falsi with a bisection every fourth step, to 1e-11 relative.
  - expected limits are cached per (covariance, cl).
  - `NORM_MAX_ANISOTROPY` is 100 `[Proposal]`, the largest ratio checked.
  - `sky_anisotropy.json` keeps `contract_version` 1.2.0 (Open issues 3).
  - Two more departures from the Design (review F6, 2026-12-21). With `--upper-limit-cl`, the note of the existing
    `upper_limit` key points to the new `amplitude_upper_limit` key; the Design said the note gains nothing. Without
    the flag every output is byte-identical, as recorded. For an isotropic covariance, 2 components use the
    quadrature `_ball_cdf` with equal variances (`_iso_cdf`), not the Poisson mixture of chi-square CDFs. The k = 2
    isotropic oracle (the Rice limit of `anisotropy.py` to 1e-9) checks it.
  - Extreme scales (review F5, orchestrator ruling "fix it", 2026-12-21). At 5bdaadd11, anisotropic covariances
    scaled by about 1e-150 (3 components) or 1e-200 (2) raised ZeroDivisionError in `_ball_cdf`, because the product
    of the eigenvalues underflowed; 3 components at 1e150 returned inf. Now `norm_cdf` and `norm_upper_limit` first
    rescale by an exact power of two (`_unit_scale`: 4**j C, 2**j a-hat and the radius, with 4**j max|C_ij| in
    [1/4, 1)) and scale the lengths back by 2**-j. A non-finite result, or a value outside the floating-point range
    after rescaling, raises IntervalsError. A power of two rescales binary floating point exactly, and every
    tolerance in the construction and in `jacobi_eigh` is relative, so results at ordinary scales are unchanged. The
    old and new code give bit-identical outputs at ordinary scales (`$HUB/.hepstats/tmp/FUP4-DOM1/f5_identity.py`,
    see Verification), so the coverage study run at 367d80efa stands for the new code. New test
    `InvariantTests.test_extreme_scales`: k = 3 at 1e-150 and 1e150, and k = 2 at 1e-200, equal the unit-scale limit
    times sqrt(scale) within 1e-9; an estimate beyond the range is refused.
  - Wording (review F3): "907 of 909 modules agree" counts agreement in test count and summary line. One of the 907,
    `skills.hep-computing.assets.event-display.test_page`, agrees as NO TESTS RAN at both sides, so 906 agree with
    OK.
- Cost: about 6 s per 3-component anisotropic limit with the expected limit computed, and about 3.4 s with it
  cached (login node).

## Verification
- Baseline: static-fork campaign (FUP4-DOM1-static-fork-2, held to be returned with the others); units at FORK
  in the units-fork campaign (Batch runs).
- Tests (login node, lrun, at 5bdaadd11):
  - `tests.core.test_intervals_norm_limit`: 20 tests OK in 33 s.
  - `tests.skills.hep_statistics.test_sky_anisotropy`: 36 OK in 39 s; 2 new tests in class AmplitudeUpperLimit.
  - 12 related modules: 149 tests OK, 1 skip, 178 s. They are test_intervals_norm_limit, test_intervals,
    test_intervals_ledger, test_intervals_studies (the 2026-12-10 rule), test_core_stats_guide,
    test_documented_output_claims, test_reconstruction_old_recipes, test_shipped_links, test_reference_links,
    test_doc_consistency, test_capability_map and test_anisotropy_ledger.
- Released outputs unchanged (A4 #8): `sky_anisotropy.py` run from the FORK run worktree and from HEAD on 9
  command lines without the new flag. The lines cover map (2), multipole joint with and without toys, lmax 2
  incomplete, uniform full sky, inverse-exposure on a full and a partial sky (exit 1), the missing-lmax rejection,
  and correlation. 8 are byte-identical in stdout, stderr and exit code. The missing-lmax case differs only in the
  argparse usage line on stderr, which now lists `[--upper-limit-cl UPPER_LIMIT_CL]`. Inputs:
  `$HUB/.hepstats/tmp/FUP4-DOM1/bc/`.
- Step-7 checks at 5bdaadd11: all pass.
  - Lint and naming: `ruff check core contracts`, mypy (lintenv; one annotation fixed before the commit),
    `check_naming --base` (also with the study script staged).
  - Tools: check_layering, check_wiring --since FORK, `build_applicability_table --check` (table unchanged),
    capability_map --check, check_instruction_text, insert_interpreter_guard --check, and reference_inventory and
    skill_scripts after regeneration.
  - Records and paths: CHANGELOG append-only, VALIDATION untouched, no path join into left-out folders, and
    `docs/evidence` untouched (the signed-off check needs no comparison).
- Targeted-modules list (step 7/10, brief-common rule) at HEAD:
  - built with modlist2.py (R5b v3 copy, unchanged), FORK 8dc32d3e1 vs HEAD, plus the two study files as extra
    changed files, and fixed.list of 74 modules;
  - 881 listed modules. CORE_VERSION in `core/__init__.py` makes 58 modules class 1 and most of the rest class 2,
    because nearly every test imports core;
  - plus the 28 "no edge" modules, added instead of being traced by hand: 909 modules;
  - 68 excluded, all tests of registered profiles, covered by the static campaigns' profile-tests checks (ruling
    2026-12-07). Reasons are in `$HUB/.hepstats/FUP4-DOM1/units.excluded.tsv`.
  - Chunking: 57 chunks of 16 by R5b's order3.py with tmax-full.json (untimed modules at 60 s); the race trio
    shares c0056. Worst chunk 294 s (c0000, the pilot), times 2.1 is 617 s, under the 01:00:00 limit; total 14,832
    s per side. The same list is used at FORK and HEAD.
- Step-7 checks after the VALIDATION and capability-matrix commit (2026-12-21, login node, worktree; logs in
  `$HUB/.hepstats/FUP4-DOM1/step7-20261221/`): all pass.
  - Block-0 CHECKS 0-8: check_wiring, measure_entrypoints --no-cli, check_routing_static, check_layering,
    test_routing_tables, test_core_stats_guide, test_cap_override_s7, test_documented_output_claims and
    test_shipped_links.
  - Lint and naming: `ruff check core contracts`, mypy (lintenv) and `check_naming --base` FORK.
  - Tools: `check_wiring --since` FORK, `build_applicability_table --check`, `capability_map --check`,
    check_instruction_text, `insert_interpreter_guard --check`, `reference_inventory --check` and
    `skill_scripts --check`.
  - Append-only: CHANGELOG.md and VALIDATION.md have no removed line against FORK.
  - Test modules, run with lrun: 298 tests plus 16, OK, 36 skipped. They are test_intervals_norm_limit,
    test_sky_anisotropy, test_capability_map, test_reconstruction_old_recipes, test_intervals_studies,
    test_core_stats_guide, the VALIDATION path readers (test_acts_tracking, test_calo_records,
    test_photon_likelihood_records, docs/dev/cr-propagation test_workflow_check), test_reference_inventory,
    test_skill_scripts, test_doc_consistency and test_reference_links. The first run named the last two with wrong
    module paths, and they were rerun as tests.skills.*.
- After review F5 (2026-12-21, login node):
  - Old vs new at ordinary scales (`f5_identity.py`, output `$HUB/.hepstats/tmp/FUP4-DOM1/f5_identity.out`): 576
    values compared, 0 differ. They are upper, Neyman and expected limits, norms, median null norms and
    probabilities, over 6 covariances (the study's Asimov covariance among them), 18 estimates per covariance
    (seed 4242) and cl 0.5, 0.9 and 0.95.
  - Extreme scales (k = 2 and 3, x1e-300 to x1e300): finite, within 4.5e-15 of the unit-scale limit times
    sqrt(scale). Inputs beyond the range raise IntervalsError.
  - Affected modules (lrun) pass: test_intervals_norm_limit (with test_extreme_scales), test_sky_anisotropy,
    test_intervals, test_intervals_ledger, test_intervals_tables and test_intervals_studies. 119 tests OK, 2
    skipped, 187 s.
  - Step-7 checks rerun, all pass (logs in `$HUB/.hepstats/FUP4-DOM1/step7-20261221b/`). They are block-0 CHECKS 0-8
    (run without lrun; the earlier rc=69 lines in step7-20261221/summary.txt came from `lrun chk`, review F7), ruff,
    mypy, `check_naming --base`, `check_wiring --since`, `build_applicability_table --check`, `capability_map --check`,
    check_instruction_text, `insert_interpreter_guard --check`, `reference_inventory --check`, `skill_scripts --check`,
    the append-only check of CHANGELOG and VALIDATION against FORK, and the step-7 test set (256 tests OK, 36
    skipped).
- Step 10, readers-final2-27 at f27a0fd53 (collected 2026-12-21):
  - The job, 8652652_0, ran on hpa-wn24 from 07:14:56 to 07:46:31Z (31:35, MaxRSS 573 MB) and COMPLETED with exit 0.
    The merge is complete: 121 modules, 121 OK, 0 failed, 0 timed out, no problems.
  - The content scan of 127 files is clean, and all 121 logs hold a complete unittest summary.
  - 2-h rule (node and end from sacct): at 09:27:36Z hpa-wn24 had no `sinfo -R` reason and no `sacctmgr` event since 07:00Z. The window closes at 09:46:31Z and was still open at that check, so it is PENDING; recheck wn24 once after 09:46:31Z.
  - Compared with each module's HEAD units result (`cmp_readers.py`, output
    `$HUB/.hepstats/FUP4-DOM1/cmp-readers-final2.txt`), 120 of 121 are identical in test count and summary line. The
    one difference is expected: test_intervals_norm_limit has 21 tests OK against 20 at units-head2, the F5 test
    `test_extreme_scales`.
  - No module failed and the race trio did not race, so no rerun was needed.

## Independent review

## Test timings and optional modules
- New module `tests.core.test_intervals_norm_limit`: 33 s on the login node. `test_sky_anisotropy` with its 2 new
  tests: 39 s. No new module needs pyhf or ROOT.

## Deferred metamorphic tests

## Batch runs
| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| FUP4-DOM1-static-fork-2 | full (check) | 8dc32d3e1 | static-fork | | | waiting approval | max 48 (expected about 1.5) | | |
| FUP4-DOM1-static-head-4 | full (check) | 367d80efa | static-head | | | waiting approval | max 48 (expected about 1.5) | | |
| FUP4-DOM1-units-fork-6 | pilot (c0000) | 8dc32d3e1 | units-fork | | | waiting approval | max 115 for the campaign; pilot under 1 | | |
| FUP4-DOM1-units-head-8 | pilot (c0000) | 367d80efa | units-head | | | waiting approval | max 115 for the campaign; pilot under 1 | | |
| FUP4-DOM1-study-coverage-10 | pilot (c0000, items 0-29) | 367d80efa | study-coverage | | | waiting approval | max 201 for the campaign; pilot under 1 | | |
| FUP4-DOM1-static-fork2-16 | full (check) | 8dc32d3e1 | static-fork2 | s001 | 8637277 | done (hpa-wn06, 9:21) | 1.25 | complete | 31 pass, 2 skip |
| FUP4-DOM1-static-head-11 | full (check) | 367d80efa | static-head | s001 | 8637305 | done (hpa-wn06, 8:00) | 1.07 | complete | 31 pass, 2 skip; same as FORK |
| FUP4-DOM1-units-fork-12 | pilot (c0000) | 8dc32d3e1 | units-fork | s001 | 8637339 | done (hpa-wn06, 4:14) | 0.07 | c0000 | 16/16 OK |
| FUP4-DOM1-units-head-13 | pilot (c0000) | 367d80efa | units-head | s001 | 8637381 | done (hpa-wn06, 4:12) | 0.07 | c0000 | 16/16 OK; same as FORK |
| FUP4-DOM1-study-coverage-14 | pilot (c0000, items 0-29) | 367d80efa | study-coverage | s001 | 8637428 | done (hpa-wn24, 9:52) | 0.16 | not read (timing and MaxRSS only) | |
| FUP4-DOM1-study-coverage-17 | full (c0001-c0099) | 367d80efa | study-coverage | s002 | 8639340 | done (hpa-wn24 98, hpa-wn15 1; 551-676 s) | 16.25 with the pilot (16.09 without) | 100/100 | PASS (VALIDATION HEPSTATS-FUP4-DOM1) |
| FUP4-DOM1-units-fork2-19 | pilot (c0000) | 8dc32d3e1 | units-fork2 | s001 | 8639391 | done (hpa-wn24, 4:03) | 0.07 | c0000 | 16/16 OK |
| FUP4-DOM1-units-head2-21 | pilot (c0000) | 367d80efa | units-head2 | s001 | 8639412 | done (hpa-wn24, 4:31) | 0.08 | c0000 | 16/16 OK; same as FORK |
| FUP4-DOM1-units-fork2-22 | full (c0001-c0055) | 8dc32d3e1 | units-fork2 | s002 | 8641901 | done (hpa-wn24 26, hpa-wn05 28, hpa-wn06 1; c0053 one scheduler restart, then done) | 2.5 | 56/56; 891 OK, 2 failed | expected (see Units comparison) |
| FUP4-DOM1-units-head2-23 | full (c0001-c0055) | 367d80efa | units-head2 | s002 | 8642856 | done (hpa-wn24 54, hpa-wn05 1) | 2.4 | 56/56; 892 OK, 1 failed | same as FORK apart from the expected differences |
| FUP4-DOM1-readers-final-25 | full (single chunk, 98 modules) | f27a0fd53 | readers-final | | | REJECTED (item 5, list incomplete); never submitted | max 5 | | |
| FUP4-DOM1-readers-final2-27 | full (single chunk, 121 modules) | f27a0fd53 | readers-final2 | s001 | 8652652 | done (hpa-wn24, 31:35, MaxRSS 573 MB) | 0.53 | 1/1; 121 OK | same as HEAD units apart from the expected +1 test |

Superseded plain block-5 requests: static-fork-1, static-head-3, units-fork-5, units-head-7, study-coverage-9
(replaced by the add_exclude_wn11 requests). Settings and costs:
- Freezes and hashes: static-head config 31c115dee062, bundle d334e22b1920; units-fork 061c20a26eaa / bca4301e2bc3;
  units-head 5cf1318da267 / 6b395d582fe2; study-coverage 46b9f60589c3 / 0e6b3fb8fb98.
- Throttles: units 12, study 10 (rulings of 2026-12-10 and 2026-12-18). Resources: S6 defaults (1 CPU, 2000 MB,
  01:00:00); static checks: 8 CPU, 16 GB, 02:00:00.
- Units: 909 modules in 57 chunks of 16, list `--list` from `$HUB/.hepstats/FUP4-DOM1/units.order.txt`, the same at
  both sides.
- Study: 3000 items in 100 chunks of 30. A chunk takes about 15.5 min on the login node, about 33 min with the 2.1
  node factor.
- Expected core-hours: about 75 in all (static 3; units about 8.7 per side; study about 55), against the share of
  2000.

Nodes (`sinfo -R` 2026-12-20, about 10:40Z): hpa-wn05 is draining with ceph_write_problem since 07:32:55Z, and
wn01 and wn13-wn20 have been drained since 2026-12-19. Only hpa-wn12 is schedulable. A fast failure on wn12 is a
site fault (2026-12-09 ruling).

Re-freeze of 2026-12-20 about 20:00Z (user: probe the excluded nodes and re-admit the passing ones,
nodeprobe-20261220T1949): exclude_nodes is [hpa-wn07, hpa-wn23], set by add_exclude_v3.sh. Nothing else changed. The
old config hash is reproduced with the old list. static-head-4, units-fork-6, units-head-8 and study-coverage-10 were
replaced in place by -11, -12, -13 and -14. static-fork-2 was submitted, then cancelled while pending at the 12-20
~19:50Z stop. Its campaign has attempt records, and resets are forbidden, so it was replaced by the new campaign
static-fork2 (same commit, items, chunk size, seed, resources and limits). Its plain request -15 is superseded by
-16. All five were approved (records in `$HUB/.hepstats/jobs/FUP4-DOM1/approvals/`), submitted and collected.

### Pilot results (2026-12-21)
- Content scan (12-09 ruling (b); `$HUB/.hepstats/tmp/FUP4-DOM1/content_scan.py`): every file under outputs/, records/
  and submissions/ of the five campaigns (68 files). No NUL bytes, no "Failed to find font", every JSON parses
  (study outputs were parsed for validity only and their values not printed or read), and every module log ends in
  OK or FAILED. 0 problems.
- Nodes: wn06 (end times 22:51:20Z to 22:57:09Z) and wn24 (23:06:23Z). At 2026-12-20T23:57Z neither node has a
  `sinfo -R` reason, and `sacctmgr show event` lists no event for them since 18:00Z. The 2-h windows close at
  00:51Z to 01:06Z on 12-21, so recheck them at approval.
- Static checks, FORK 8dc32d3e1 vs HEAD 367d80efa: 33 checks each, 31 pass and 2 skip (claude-plugin-validate,
  codex-plugin-load) on both sides. Every check has the same status on both sides.
- Units c0000, FORK vs HEAD: 16/16 modules OK on both sides, with the same test and skip counts per module. 15
  modules skip all their tests on the batch node (GPU, ROOT and optional-backend tests). test_momentum_scale_fit
  ran 61 tests OK in 245.2 s (FORK) and 238.1 s (HEAD).
- Study c0000 (sacct only): 592 s elapsed, MaxRSS 60 MB, exit 0, on wn24. Times 2.1 that is 1243 s, under the frozen
  01:00:00. So the study full fits, and FUP4-DOM1-study-coverage-17 was written by b5_request_part.sh KIND=full
  from the existing freeze (config 7998ca7b098d, bundle 0e6b3fb8fb98, the same as the approved pilot), for chunks
  c0001-c0099.

### Units full sizing (12-18 rule; 12-18 ~18:20Z and R3B/BENCH rulings)
- Table (`$HUB/.hepstats/tmp/FUP4-DOM1/size_full.py`, output `$HUB/.hepstats/FUP4-DOM1/sizing-full.json`): for the 16
  c0000 modules, this package's own time (max of units-fork and units-head). For the other modules, the max over
  `$HUB/.hepstats/*/tmax.json` (15 files; 867 modules). Fuzz floors apply as minimums (scripts_a 181 s, scripts_b
  132 s). Modules with no time at all count 60 s (26).
- Result for the frozen chunks c0001-c0056: the worst is c0007 at 2022 s, which times 2.1 is 4246 s, over the frozen
  01:00:00 (3600 s). c0008 (1857 s) and c0009 (1899 s) are also over. 7 chunks exceed 3000 s (the 1.2x margin).
  Total 52,402 s per side.
- Cause: the chunks were balanced at step 7 with `tmax-full.json`, which holds R5b's own times (labelled "own
  (units-fork-13/units-head2-14 records, max)"). Under the 12-18 ~18:20Z and R3B/BENCH rulings, another package's
  measured times never replace tmax. My 294 s worst-chunk estimate came from that table and is not valid.
- Feasibility check (nothing frozen): order3.py v3, unchanged, re-chunks the 893 modules of c0001-c0056 into 56 chunks
  of 16 with the table above. The worst chunk is 976 s, which times 2.1 is 2050 s. That fits 01:00:00 with the
  1.2x margin. The race trio shares one chunk.

### Units re-chunk campaigns (2026-12-21, Open issues 5 option (a))
- units-fork and units-head were closed by the coordinator in the ledger (pilot c0000 only, 16/16 equal, evidence
  kept).
- List: `$HUB/.hepstats/FUP4-DOM1/units2.list` holds the 893 modules of the old c0001-c0056. order3.py v3 (unchanged)
  chunks it with `$HUB/.hepstats/FUP4-DOM1/tmax-canon.json` (the table of "Units full sizing") into
  `units2.order.txt` and `units2.chunks.json`: 56 chunks, 55 of 16 and the last of 13. The race trio is in c0055.
- Checks: the 893 are unique and disjoint from the old c0000, and together with it they make `units.list` (909) once.
  The chunk plan equals the frozen order. The frozen spec.json of both campaigns carries this list (893 items, 56
  chunks).
- Sizing: the worst chunk is c0000 (the pilot) at 976 s. Times 2.1 that is 2050 s, against 3600 s (01:00:00) and the
  3000 s 1.2x margin. The total is 52,402 s per side.
- Freeze: block 5, then add_exclude_v3.sh with THROTTLE=12 (`$HUB/.hepstats/FUP4-DOM1/prep2.sh`). Both campaigns run
  at 1 CPU, 2000 MB, 01:00:00 on edr1-al9_short_serial, with throttle 12 and exclude_nodes [hpa-wn07, hpa-wn23].
  Limits are max_total_jobs 113 and max_core_hours 113 each (S7 share 2000).
  - units-fork2: commit 8dc32d3e1, config 637986c54525, bundle 5ee24aef3399.
  - units-head2: commit 367d80efa, config 6e0dec2bb57f, bundle 55d8ce4440bc.
  - The run worktrees are clean at their commits. The plain block-5 requests -18 and -20 are superseded by -19 and
    -21.
- The fulls (c0001-c0055 of each) come only after both pilots are compared, through b5_request_part.sh KIND=full from
  these freezes.

### Units2 pilots, full sizing and study progress (2026-12-21 ~02:40Z)
- Collection checks. The content scan of units-fork2 and units-head2 (22 files each) found 0 problems.
  - sacct: 8639391_0 ran on hpa-wn24 from 01:16:11 to 01:20:14Z (4:03, MaxRSS 139 MB). 8639412_0 ran on hpa-wn24
    from 01:18:19 to 01:22:50Z (4:31, MaxRSS 136 MB). Both COMPLETED, exit 0.
  - wn24 has no `sinfo -R` reason and no `sacctmgr` event since 12-20 18:00Z, checked at 02:37Z (and by the
    coordinator at 01:07Z and 02:35Z). The 2-h windows close at 03:20Z and 03:22Z, so recheck them at approval.
- c0000 module by module, FORK vs HEAD: the same 16 modules (the first 16 of `units2.order.txt`), all OK on both
  sides, with the same test and skip counts. test_extract_names_root skips 4 of 5 and test_end_to_end_sample
  skips 4 of 4, on both sides. 0 differences. The slowest module is test_propagation_fit_m1, 17 tests in 228.6 s
  (FORK) and 248.9 s (HEAD). The pilot was estimated at 976 s and took 252 s at most.
- Full sizing, 12-18 rule (`$HUB/.hepstats/FUP4-DOM1/sizing-units2-full.json`).
  - Inputs: own times replace tmax for this package's c0000 modules (units-fork2/-head2 and the old
    units-fork/-head, max). tmax-canon.json covers the rest, and the fuzz floors 181/132 s still apply.
  - Result: the worst full chunk is c0001 at 951 s, which times 2.1 is 1997 s. That fits 01:00:00 (3600 s) and the
    3000 s margin. Total 51,426 s per side, about 30 core-hours per side at the 2.1 factor.
  - So 01:00:00 holds, and FUP4-DOM1-units-fork2-22 and FUP4-DOM1-units-head2-23 were written by
    b5_request_part.sh KIND=full from the existing freezes, for chunks c0001-c0055. Their configs and bundles equal
    the approved pilots: 637986c54525 / 5ee24aef3399 and 6e0dec2bb57f / 55d8ce4440bc.
- Study full 8639340 (sacct timing and MaxRSS only; no result file read; no verdict):
  - At 02:38Z, 83 chunks were COMPLETED, 10 RUNNING and 1 PENDING, with no other states.
  - Elapsed 551-676 s, so none was fast. MaxRSS at most 132 MB.
  - Nodes: hpa-wn24 (82) and hpa-wn15 (1: c0070, 02:18:30-02:28:08Z).
  - hpa-wn15 was in DRAIN (ceph_write_problem) from 2026-12-19T07:34:09Z to 2026-12-21T02:10:00Z. c0070 ran after
    the drain ended. It becomes suspect only if wn15 is drained again before 04:28Z; recheck at collection.

### Collection, units comparison and study verdict (2026-12-21 ~03:40Z)
- Content scan (`content_scan.py`; truncation by `log_complete.py`): units-fork2, units-head2 and study-coverage have
  1121, 1121 and 404 files. There are no NUL bytes, no "Failed to find font" and no empty or bad JSON. All 1786 module
  logs hold a complete unittest summary. (21 module logs per side end with test output printed after the summary,
  which the first tail heuristic flagged. That is not truncation.)
- 2-h rule per chunk, with node and end time from sacct. The earlier of `sinfo -R` and `sacctmgr show event` was
  checked at 03:38Z: no chunk is suspect.
  - hpa-wn15 left a ceph_write_problem drain at 02:10:00Z. Study c0070 ran on it and ended at 02:28:08Z; its window
    closes at 04:28:08Z.
  - The windows of the units fulls (hpa-wn05, wn06, wn24) close by 05:18:11Z.
  - Recheck at 04:30:59Z: no new `sinfo -R` reason and no `sacctmgr` event since 00:00Z on wn05, wn06, wn15 or wn24.
    The wn15 window has closed, so c0070 is not suspect.
  - Final check at 05:47:37Z, after every window had closed (wn15 at 04:28:08Z; wn05, wn06 and wn24 at 05:18:11Z):
    there is no `sinfo -R` reason and no `sacctmgr` event since 2026-12-20T22:00Z on the four nodes, apart from the
    wn15 drain that ended at 02:10:00Z. The step-8 reviewer read the same at 05:33:24Z. No chunk is suspect, and
    VALIDATION says so (review F2).
- Units comparison (`cmp_units.py`, output `$HUB/.hepstats/FUP4-DOM1/cmp-units2.json`): all 893 modules of
  units-fork2 and units-head2 were compared by test count and unittest summary line. 891 agree. The 2 differences are
  expected:
  - `tests.core.test_intervals_norm_limit`: at FORK, ModuleNotFoundError (the module is new); at HEAD, 20 OK.
  - `tests.skills.hep_statistics.test_sky_anisotropy`: 34 OK at FORK, 36 OK at HEAD (the 2 new tests).
  - `skills.hep-computing.assets.event-display.test_page` reports NO TESTS RAN at both sides. It is the 1 failure
    common to both.
  - With the 16 c0000 modules of units-fork and units-head, 907 of 909 modules agree.
- Study verdict (prereg final; `norm_limit_coverage.py verdict` of the run worktree at 367d80efa on the merged
  counts; output `$HUB/.hepstats/FUP4-DOM1/study-verdict.json`): PASS. 0 failed runs at every point.
  - p0: 3000/3000.
  - p1: 2875/3000 = 0.9583.
  - p2: 2862/3000 = 0.9540.
  - p3: 2993/3000 = 0.9977.
  - Every point passes the line 0.94108, and every point is also at least 0.935.
  - Power-constrained shares: 0.479, 0.044, 0, 0.
- Records: the VALIDATION section HEPSTATS-FUP4-DOM1 is appended. The DOM-1 capability-matrix row replaces this
  package's own "coverage study is not yet run" clause with the result. CHANGELOG Unreleased is checked and needs no
  change: `CORE_VERSION` 2.6.0 (from 2.5.0) is shared with FUP4-R3B, and whichever merges second keeps 2.6.0 and adds
  only its entry. hepstats/integration is still at 2.5.0.

### Step-8 review r1 and readers-final (2026-12-21)
- Review r1 at df1edeff3: ACCEPT-COND (`$HUB/.hepstats/tmp/review-fup4-dom1/findings.md`). The reviewer
  independently recomputed the math, the verdict and the 907/909 count.
  - F1 (readers at the final commit): this campaign.
  - F2 (final node check) and F4 (core-hours 16.25 h with the pilot, 16.09 h without): fixed in VALIDATION
    HEPSTATS-FUP4-DOM1 (unmerged, so the package's own section was edited; the append-only check against FORK
    passes) and in this record.
  - F3, F5 and F6: in Implementation notes. F5 is also in code and tests.
  - F7: see Verification.
- Readers-final campaign `readers-final` at f27a0fd53 (`$HUB/.hepstats/FUP4-DOM1/prep-readers.sh`):
  - The list is `readers-final.list`, 98 modules, with a reason for each in `readers-final.sizing.txt`:
    - UNC-4 valreaders.list, all 51; none excluded, so no exclusion reasons are needed. It includes
      test_batch_privacy.
    - The reviewer's F1 list: test_handoffs, test_check_packaging_size, test_reference_soft_budget; the VALIDATION
      readers test_validation_volumes, test_noise_aware_verdicts, test_claim_statements and
      test_cutflow_factorization; the capability-matrix readers test_applicability_contracts,
      test_adapter_declarations, test_calo_stated_text, test_photon_likelihood_stated_text, test_step0_robust,
      test_four_part_step0, test_check_wiring and test_check_ownership.
    - The other class-1 capability-matrix readers of modlist2: test_acts_tracking, test_doc_consistency,
      test_documented_output_claims and test_pyproject.
    - The CHANGELOG.md class-1 readers, adding test_ci_plan.
    - For F5, every test module that imports `core/stats/intervals.py` (12), and every test module that runs a
      script or study that imports it (20; test_cli_input_fuzz, test_cli_robustness, test_point_source,
      test_rare_event_limits, test_resonance_search, test_syst_templates and others).
    - The whole-tree scanners of changed .py and test files: test_subprocess_timeouts, and the race trio
      test_constant_literals, test_check_layering and test_g4sim_digi_packaging_scan, kept together in the one
      chunk. Also test_anisotropy_ledger.
  - Sizing: own times only (this package's units campaigns, max of FORK and HEAD; every module has one), 1522 s.
    Times 2.1 that is 3197 s, above the 3000 s margin of 01:00:00, so 01:30:00 (12-18 rule).
  - Freeze: block 5 with MODE=modules, KIND=full and one chunk, then add_exclude_v3.sh. 1 CPU, 2000 MB, 01:30:00 on
    edr1-al9_short_serial; throttle 1; exclude_nodes [hpa-wn07, hpa-wn23]. Limits are 3 jobs and 5 core-hours.
    Config 9310907e4501, bundle 5cf42bdffaed. The run worktree is clean at f27a0fd53. The plain block-5 request -24
    is superseded by -25.
  - The commit after f27a0fd53 changes only this record.

### readers-final2 (2026-12-21, A9.8 after the rejection of readers-final-25)
- Rejection: the approver of readers-final-25 found the F5 rule only partly applied (record
  `approvals/FUP4-DOM1-readers-final-25.json`, scans in `$HUB/.hepstats/tmp/approver-readers2/`). Missing were:
  - 8 tests that run a script or study importing `intervals.py`: test_cli_input_fuzz_scripts_a and _b,
    tests.skills.test_cli_contract, test_no_bytecode, test_metamorphic (through metamorphic_cases_mod2 and
    syst_templates), and test_multi_era_fit_study, test_rare_event_limits_study and test_syst_templates_study.
  - The core/ copier test_outputs_keep_their_version.
  readers-final is never submitted, reset or frozen again. Its plain request -26 does not exist; -24 and -25 stay as
  recorded.
- List rule (readers-final2, 121 modules, `$HUB/.hepstats/FUP4-DOM1/readers-final2.list`, reasons in
  `readers-final2.sizing.txt`):
  - (1) UNC-4 valreaders.list, all 51, with test_batch_privacy.
  - (2) Every reader of VALIDATION.md, capability-matrix.md or CHANGELOG.md: the review F1 list, and modlist2
    class 1 for those files.
  - (3) Every test module in the strict import and load closure of `core/stats/intervals.py`. This is the approver's
    AST scan `closure_strict.py`, all 53 modules: imports resolved against the module paths and the scripts
    folders; string constants naming a .py file (spec_from_file_location, runpy.run_path, subprocess of a script);
    import_module names. It includes the 8 above, and also 12 hits the approver traced partly or not at all:
    test_rule_registry, test_applicability_step0, test_fault_injection_step0, test_properties_step0,
    test_four_part_t2f1, test_four_part_t2f1_toys, test_four_part_t2f2, test_cli_input_fuzz_simcal_a and _b,
    test_python_compat, test_run_all_checks and test_run_all_checks_git. They are included, not argued.
  - (4) Copiers of core/ and whole-registry readers, from my own sweep (`folder-sweep.txt`) of test modules that
    glob, rglob, walk, iterdir or copytree a folder and also run code: test_outputs_keep_their_version,
    test_validate_skill_bundle (copies the plugin root) and test_skill_scripts.
  - (5) The whole-tree scanners of changed .py and test files, with the race trio test_constant_literals,
    test_check_layering and test_g4sim_digi_packaging_scan together in the one chunk.
  - My word-based closure scans (`reach2.py`, `reach3.py`) are not used. Docstring and comment mentions of file
    names made them over-inclusive (774 or more files), so the AST closure is the basis.
- Exclusions:
  - None from UNC-4 valreaders.list.
  - The 62 other folder-sweep hits act only on adapter assets, fixtures, profile folders, recorded outputs or
    another skill's scripts (hep-computing, hep-detector, simcal_*), none of which is in the closure of
    `intervals.py`. I read these by hand: test_g4sim_inventory, test_t04_evaluation_core, test_geant4_a1,
    test_geant4_upgrade, test_input_inspector, test_profile_loading, test_provider, test_simcal_engine,
    test_executor_b2 (copies the hep-computing scripts only), test_check_geant4_study, test_script_guards and the
    heliospheric-modulation profile test.
  - Tests of registered profiles that are not in the closure stay out, by the 2026-12-07 ruling.
- Sizing: own times only. Every module has one from this package's units campaigns (max of FORK and HEAD; the fuzz
  floors are below the own times). The total is 2461 s, which times 2.1 is 5168 s. That is above the 4500 s margin
  of 01:30:00, so 02:00:00 (12-18 steps; below the short-partition limit of 04:00:00).
- Freeze (`$HUB/.hepstats/FUP4-DOM1/prep-readers2.sh`): block 5 with MODE=modules, KIND=full and one chunk, then
  add_exclude_v3.sh. 1 CPU, 2000 MB, 02:00:00 on edr1-al9_short_serial; throttle 1; exclude_nodes [hpa-wn07,
  hpa-wn23]. Limits are 3 jobs and 6 core-hours. Config ed158858b370, bundle b4ec589e8ae8. The run worktree
  run-FUP4-DOM1-readers-final2 is clean at f27a0fd53. Request FUP4-DOM1-readers-final2-27; the plain block-5
  request -26 is superseded.

## Open issues
1. A4 #3 (orchestrator under the standing auto-continue, only if purely additive and no other skill touched):
   where the construction lives. Options A-D under Scope. Recommendation: A, additive `norm_cdf` and
   `norm_upper_limit` in `core/stats/intervals.py`, CORE_VERSION 2.5.0 -> 2.6.0 in Unreleased, no contract or
   applicability-table change in INF-1, `sky_anisotropy.json` 1.2.0 -> 1.3.0 (additive), `anisotropy.py` untouched.
2. A4 #5 (prereg, approvable by the orchestrator under the standing instruction): the coverage-study draft above
   will be committed as a prereg before its pilot request.
3. Answers, dated:
   - 2026-12-20, orchestrator: chose option A under the standing auto-continue. Later the same day the orchestrator
     withdrew this: "Post-phase-4 follow-ups" says auto-continue does not cover a CORE_VERSION change. The decision
     went to the user, and no prereg or Slurm request was to be written until the user answered.
   - 2026-12-20, USER DECISION (relayed by the orchestrator): option A APPROVED as proposed. `norm_cdf` and
     `norm_upper_limit` go in `core/stats/intervals.py`, standard library only. `multipole --upper-limit-cl` is opt-in
     and its output additive. CORE_VERSION gets one minor bump, 2.5.0 -> 2.6.0, for the next release, shared with
     FUP4-R3B: whichever merges second keeps 2.6.0 and only adds its CHANGELOG entry. Prereg and Slurm requests may
     now be written, the prereg after a full seed-disjointness scan.
   - Correction to my proposal (found while implementing): `contract_version` in `sky_anisotropy.json` is the
     version of the tool-contract schema. The schema allows only 1.0.0, 1.1.0 and 1.2.0, and `tool_contract.check`
     fails on 1.3.0. Tool contracts have no version of their own. So the contract stays at `contract_version` 1.2.0
     and gets only the new input, option and output entries. A 1.3.0 would be a schema change (A4 #3), which nobody
     asked for.
4. The shared `flip-flopping` reason of `multipole` ("no interval or limit is constructed") is now out of date: the
   opt-in limit exists. It was left unchanged on purpose. Changing the declaration regenerates
   `applicability_table.json`, which makes about 270 modules class 1 (2026-12-08 rule (a)). The user decision covers
   only an additive change, and `applicability_table.json` is to stay unchanged. Instead, the new output's `note`
   and the command reference ask the user to declare before looking that the limit is reported whatever the
   isotropy p-value. Whether to update the reason later (with the class-1 campaign) is for the orchestrator or the
   user.
5. A4 stop (2026-12-21): the units fulls (c0001-c0056 of units-fork and units-head) do not fit the frozen 01:00:00
   under the 12-18 rule (see Units full sizing). No units full request was written. Options:
   - (a) Recommended, the FUP4-BENCH precedent: two new campaigns, units-fork2 and units-head2. They hold the 893
     modules of c0001-c0056, re-chunked by order3.py with the table above: 56 chunks of 16, worst 976 s, x 2.1 =
     2050 s. Same commits (8dc32d3e1 and 367d80efa), resources (1 CPU, 2000 MB, 01:00:00), throttle 12, and
     add_exclude_v3.sh list. Each runs its pilot c0000 first, then a full. units-fork and units-head close with
     their c0000 evidence, already compared. Expected about 31 core-hours per side at the 2.1 factor.
   - (b) Full requests in the existing campaigns for the chunks that fit. Then a new campaign that re-chunks only
     the modules of the oversized chunks, pilot first. That is 3 chunks over the limit or 7 over the 1.2x margin,
     which leaves 49 or 53 chunks in the existing campaigns. Fewer modules re-chunked, but the bookkeeping is
     split, and the chunks near the margin carry the risk.
   - (c) New campaigns with the current chunking, frozen at 01:30:00 (worst 4246 s, 1.27x margin), pilot first.
     The 12-18 step rule gives 01:00:00 once re-chunked, so (c) asks for a longer limit than needed.
   The study full (option-independent) is requested as FUP4-DOM1-study-coverage-17.
   - 2026-12-21, coordinator ruling: option (a), as for R3B and BENCH. Done: units-fork2-19 and units-head2-21
     (see "Units re-chunk campaigns").
