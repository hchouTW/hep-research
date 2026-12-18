# DOM-7 Astroparticle and point-source analysis

- Spec: Part B §6.8 DOM-7 (plan row 4.2; dependencies INF-1, TST-5 and DOM-1, all merged). Rules used: §2, §3
  (applicability, ledger and guards), §4 R1 (the R1 approximation rule), §5 and §7.1. A6.2 allows the import of DOM-1's
  `sky-exposure-map/1` format and sky utilities.
- Branch / FORK: hepstats/dom-7 / 30259f66274d1d9fac6c60d7e68b56c733abbae0.
- Status: WAITING_JOBS. Two things wait:
  - Step 7 pilots at HEAD b15babc0f: the requests under Batch runs.
  - The user's approval of both preregistrations (A4 #5).
- Decisions needed:
  1. Approve the preregistrations `studies/DOM-7/fixed_ts.prereg.json` (sha256 5f6ed9f5…) and
     `studies/DOM-7/scan_null.prereg.json` (sha256 ac14f197…). Their pilots are prepared. No full request is
     written, and no outcome has been computed or read.
  2. Confirm the two-token append to `core/naming/data/hep-abbreviations.json` (`ra`, `psf`). It follows the
     precedent of `ir` in 14f7ea151 and is listed under Open issues.

## Current state check
- Search at FORK: `git grep -l -i -E 'point[ -_]source|bayesian[ _-]blocks|right.ascension scrambl|ra.scrambl'` over
  skills, core, contracts, tools and tests.
- What the search found:
  - guidance only: hep-statistics `astroparticle-statistics.md` ("Point sources, test statistics, periodicity and
    variability"), `core-stats-commands.md` and `time-series-inference.md`;
  - other skills' references (hep-detector neutrino astronomy and IACT, hep-authoring, hep-citations,
    hep-measurement cosmic rays);
  - `li_ma_significance.py`, which does ON/OFF counting only.
- No point-source likelihood, scrambling, stacking, TS map or Bayesian-blocks code exists, as the spec's "Current
  state" says. DOM-1 is merged and provides `sky_anisotropy.py`, with HEALPix RING, `sky-exposure-map/1`,
  `isotropic_directions` and the Sommers exposure. TST-5 is merged and provides `core/stats/euler_characteristic.py`.
- Differences from the spec: none in scope. healpy is not installed and no dependency may be added, so the HEALPix
  utilities come from DOM-1.

## Scope
- In scope:
  - New skill script `skills/hep-statistics/scripts/point_source.py` with four operations: `fit`, `stack`, `scan`
    and `bayesian-blocks`.
  - New tool contract `contracts/tool_contracts/point_source.json` (1.2.0) with applicability declared, and the
    regenerated `core/stats/applicability_table.json`.
  - Test module `tests/skills/hep_statistics/test_point_source.py`.
  - Registrations: LATER_CONTRACTS, the MISSING_FILE_ARGS of test_cli_robustness, capability-matrix rows, DOM-7 in the
    capability map's fits-and-limits, the README and skill-scripts entries, core-stats-commands section 50 (its number
    is set at merge), an append to `astroparticle-statistics.md`, the CHANGELOG Unreleased entry, and the regenerated
    `skill_scripts.json`, reference inventory and `capability-map.md`.
  - Vocabulary append: `ra` and `psf` in `core/naming/data/hep-abbreviations.json`.
  - Study script `studies/DOM-7/ps_studies.py` and the two preregistrations.
- Out of scope:
  - Periodicity searches (Rayleigh, Z_m^2, H-test). They are not in the §6.8 deliverable; the reference keeps them as
    guidance.
  - Time scrambling for detectors whose acceptance is not uniform in right ascension. Such scrambling is refused, and
    the reference says so.
  - The PSF and the exposure. These are inputs from hep-detector (the §6.8 handoff).
- Not changed: the `.py` files and contracts of other skills.

## Design
- Likelihood (Braun et al. 2008): L(n_s, gamma) = prod_i [n_s / N S_i + (1 - n_s / N) B_i], 0 <= n_s <= N.
  - S_i: a von Mises-Fisher PSF with kappa = 1 / sigma^2, per event or global, times the energy PDF
    `point-source-energy-pdf/1` at gamma. gamma is fixed and interpolated between rows, or `free` (the largest TS over
    the rows).
  - B_i, spatial part: with a map, the exposure density. A map uniform in right ascension (ring spread <= 1e-6) is
    used as a declination profile: ring means linear in cos(theta) (`declination_profile`). Without a map, the data's
    sin(dec) histogram over 2 pi. The energy part is the events' own histogram.
  - Fit: n_s and its likelihood-ratio test of n_s = 0 run in `core/stats/intervals.py` (an opaque model-spec model,
    with the boundary at 0 judged there).
  - TS map: a vectorized safeguarded Newton solve per position. It equals the INF-1 fit to 1e-6 (test).
- Reference distribution (§6.8 correctness conditions):
  - With fixed position and gamma, the asymptotic 1/2 chi2_0 + 1/2 chi2_1 holds only when b_eff >= 100 `[Proposal]`.
    b_eff = N / (E_B[(S/B)^2] - 1) is the background-only Gaussian-limit variance of n_s_hat as a count, computed by
    quadrature of int S^2 / B times the energy moment.
  - With a free gamma (`gamma-identified`) or fewer counts (`asymptotic-counts`), both conditions are `calibrate`
    with `calibration_input` scrambles. When scrambles run, the ledger records method-switched. Without them the run
    is incomplete and gives no p.
  - A scan needs scrambled trials always (`scrambled-trials`, calibrate). The trial factor and N_eff are reported.
    `--euler` adds the TST-5 expansion beside the scrambles, with its toy check (`euler-toy-check`, not-checked when
    the scrambles cannot resolve it).
  - The shared davies condition is declared applies:false with a reason. Its route would need an operation
    `scramble`, and scrambling is the calibration input of each operation instead
    (`tool.route_not_executable` otherwise).
- Scrambling: new uniform right ascensions; declination, energy and PSF width are kept.
  - Scrambles are refused when the map's per-ring spread is above 0.01 `[Proposal]` (`scramble-symmetry`), or, without
    a map, unless `ra-uniform-acceptance` is declared.
  - The declination profile was introduced after the first study smoke run (disclosed in both preregistrations). On
    the pixel density, every scramble of a Sommers sky failed: an event near the field-of-view edge moved into a pixel
    without exposure, because HEALPix pixel edges are not lines of constant declination.
- Stacking: one n_s for sum_k w_k R_k S_k / sum_k w_k R_k.
  - Weights are equal or a column; R_k is the relative exposure at source k.
  - b_eff is a Jensen lower bound here.
  - `catalogue-fixed` warns unless declared; `acceptance-weighting` warns.
- Bayesian blocks (Scargle et al. 2013): the exact dynamic programme on event cells or bins, with the eq. 21 prior
  from `--p0`. Constant-rate toys give the false-positive fraction and the p of variability. `prior-simulated` warns
  without toys.
- Exit codes: 0 ok; 1 refused or failed (an arithmetic error is reported as JSON); 2 rejected; 3 incomplete (no
  scrambles where needed, NumPy missing, or the declaration missing). Caps are rejected above, as listed in the
  docstring.

## Verification
### Baseline
- Step 2 and step 7 static checks are Slurm check campaigns at FORK and HEAD (static-fork, static-head; brief
  "Parallelism"). The targeted units campaigns run the same module list at FORK and HEAD (units-fork, units-head),
  less the HEAD-only test_point_source.

### Tests
- Fast tier `tests.skills.hep_statistics.test_point_source`: 25 tests OK in 15–19 s (login node, lrun, Python 3.13).
  It covers four parts:
  - oracles: the PSF integrates to 1 and is Gaussian at small angles; int S^2 / B = kappa coth kappa on a uniform
    sky, and b_eff from it; the closed-form MLE n_s = k - (N - k) / a, for both the INF-1 fit and the segment solver;
    the INF-1 fit equals the TS map; Bayesian blocks equal an exhaustive search over all partitions of 8 cells, and
    eq. 21 holds; gamma interpolation; a scramble keeps dec, energy and kappa; the declination profile is normalized
    and keeps every scrambled event at a positive density; `ra_symmetry`;
  - fast checks (not the acceptance): on 300 null skies, about half have TS > 0 and P(TS >= 2.706) is near 0.05;
    an injected source is recovered; the asymptotic p is used with an energy PDF and a map; a scan with `--euler`
    finds the injected spot; Bayesian blocks find an injected flare;
  - negatives: free gamma and low counts without scrambles are incomplete with no p; with scrambles the run is
    method-switched; missing symmetry is refused (no map without a declaration; a map that is not uniform in right
    ascension); 20+ malformed inputs are rejected; a missing declaration is incomplete; an arithmetic error is
    returned as JSON; NumPy missing is incomplete and --help works without it; a HEALPix scan without scrambles is
    incomplete and a coarse grid warns;
  - ledger: through `result_artifact.py` to `validate_artifact` and the gate summary; the contract equals the
    generated table and passes `tool_contract.check`.
- `tests.contracts.test_reconstruction_old_recipes`: OK (LATER_CONTRACTS includes point_source.json).
- Login-node checks at b15babc0f's content:
  - ruff (core, contracts, the new files): pass;
  - mypy: one error, `core/stats/matrix_element.py:467` "Module has no attribute design". It is present at FORK and
    not from this package (Open issues);
  - check_naming --base: pass;
  - check_wiring --since FORK: pass;
  - check_layering: ok;
  - check_instruction_text: pass;
  - check_routing_static: ok;
  - build_applicability_table --check: not stale;
  - capability_map --check: ok;
  - skill_scripts --check: up to date;
  - reference_inventory --check: pass;
  - insert_interpreter_guard --check: 0 changed;
  - tool_contract check of point_source.json: pass.

### Full checks
- Pending: the static and units campaigns below.

## Independent review

## Studies (preregistered; waiting for approval)
- Both studies are run by `studies/DOM-7/ps_studies.py` (sha256 b68ec025…), which has the subcommands `derive`,
  `place`, `run` and `verdict`. `run` and `verdict` stop unless every derived quantity equals the preregistered one.
- Both use the same tests:
  - the R1 approximation rule, |Δ| <= τ p_toy + z σ, with m = 3, α = 0.05 (z = 2.394) and β = 0.2;
  - τ from the TST-5 example (0.15 at p = 0.1, 0.20 at p <= 0.01, log-linear between);
  - the denominator under the 2026-12-14 ruling (a): a failed run counts as exceeding;
  - the verdict: pass, fail, or inconclusive (when the control is not rejected or the power condition fails).
- fixed_ts (acceptance 1):
  - setting: the Sommers map at nside 16 (latitude -35 deg, zenith 60 deg), 20000 background events, PSF 4 deg,
    source (120, -35), and a 6-bin energy PDF at gamma 2.5 (b_eff about 105);
  - thresholds 1.642, 5.412 and 9.550, where the mixture's tail is 0.1, 0.01 and 0.001;
  - negative control: Wilks chi2_1 (error +1);
  - 360000 toys on seed 202682001 (power down to p_toy 7.3e-4), in 18 chunks of 20000.
- scan_null (acceptance 2):
  - setting: the same map, 10000 events, PSF 3 deg, spatial only, and a 2-deg grid with 651 positions over RA
    100–160 and dec -55 to -15;
  - comparison: the maximum TS from 80000 scrambles of one observed sky (seeds 202682103 and 202682102) against
    80000 toy skies (seed 202682101);
  - thresholds 10.799, 13.378 and 15.322, placed by the Euler expansion fitted on non-study seed 12 (global p 0.1,
    0.03 and 0.012);
  - negative control: the fixed-position mixture as the global p (TF about 197–265, so the error is about -0.995);
  - 40 chunks of 2000 items.
- Disclosed in both preregistrations (none on a study stream; no outcome read):
  - smoke runs on seeds 5, 3, 4 and 9;
  - the benchmark (seed 991);
  - b_eff (seeds 992 and 995);
  - the placements (seed 11 superseded, seed 12 used);
  - the `run` smoke runs on seeds 7001–7004, with the failed-scramble finding.
- Seed disjointness: git grep over every hepstats/* branch finds no number from 202682000 to 202682199.

## Batch runs
All requests below were prepared at 2026-12-18 with block 5 and `add_exclude_wn11.sh` (8-node exclude list).
- Request numbers: the even numbers are the valid requests. The odd numbers 1, 3, 5, 7, 9, 11, 13 and 15 are block 5's
  own requests, superseded by the re-freeze.
- Throttle: 12 for units, 10 for studies. Check campaigns are full.
- Resources: S6 pilot resources (1 CPU, 2000 MB, 01:00:00), except the check campaigns (8 CPU, 16000 MB, 02:00:00).

| Request | Campaign | Kind | Commit | Content |
|---|---|---|---|---|
| DOM-7-static-fork-2 | static-fork | full (check) | 30259f662 | `--layout static --shards 1 --jobs 2` |
| DOM-7-static-head-4 | static-head | full (check) | b15babc0f | same |
| DOM-7-batch-privacy-fork-6 | batch-privacy-fork | pilot (1 chunk) | 30259f662 | tests.adapters.test_batch_privacy alone |
| DOM-7-batch-privacy-head-8 | batch-privacy-head | pilot (1 chunk) | b15babc0f | same |
| DOM-7-units-fork-10 | units-fork | pilot (c0000 of 40) | 30259f662 | 799 modules, chunks of 20 |
| DOM-7-units-head-12 | units-head | pilot (c0000 of 40) | b15babc0f | 800 modules (the FORK list plus test_point_source) |
| DOM-7-fixed-ts-14 | fixed-ts | pilot (c0000 of 18) | b15babc0f | study fixed_ts (after approval) |
| DOM-7-scan-null-16 | scan-null | pilot (c0000 of 40) | b15babc0f | study scan_null (after approval) |

- Targeted-module list:
  - Built with a copy of DOM-2's `modlist2.py`, the rule stated in its docstring:
    - class 1: readers of changed files;
    - class 2: the import closure, including every module reaching `core/naming/vocab.py` (the vocabulary change)
      and `applicability.py` (the regenerated table);
    - class 3: whole-tree scanners and `$HUB/.hepstats/T2/fixed.list`.
  - Excluded, with reasons in `$HUB/.hepstats/DOM-7/modlist2.excluded.tsv`: modules of registered profiles under
    hyphenated folders, which the static profile-tests check covers (ruling 2026-12-07), and candidates with no edge.
  - tests.adapters.test_batch_privacy runs alone (batch-privacy campaigns).
  - Required modules present: test_reconstruction_old_recipes, test_coupled_backgrounds_m4, test_intervals_studies
    and test_cli_robustness.
  - The race trio (test_constant_literals, test_check_layering, test_g4sim_digi_packaging_scan) is in one chunk,
    c0001, not the pilot.
- Sizing from R5b/v2/tmax.json: 30 s for untimed modules, and the fuzz floors of 181 s and 132 s. The worst chunk is
  1226 s; × 2.1 = 2574 s, under 1:00:00. c0000 is 1222 s (fork) and 1226 s (head).
- Study pilot sizing, from login-node smoke runs on non-study seeds:
  - fixed_ts: about 56 ms per item, so about 19 min per chunk;
  - scan_null: about 0.55 s per item, so about 18 min per chunk;
  - peak RSS: 41 MB and 102 MB;
  - both pilots run well over 15 s.
- Lists and logs: `$HUB/.hepstats/DOM-7/` (units-fork.list, units-head.list, the *.joined lists, chunker.py, b5-*.log,
  ex-*.log) and `$HUB/.hepstats/jobs/DOM-7/resume.json`.

## Open issues
1. Preregistration approval (A4 #5): fixed_ts and scan_null, as above. Pilots only until then.
2. `core/naming/data/hep-abbreviations.json` gains `ra` and `psf`, appended next to `ir`. They are experiment-neutral
   abbreviations, used in the CLI flags `--source-ra-deg`, `--ra-column` and `--psf-sigma-deg`. If an append to core
   vocabulary data is not covered by Q4, the alternatives are:
   (a) rename the flags (`--source-right-ascension-deg`, …), which is longer and unlike astroparticle usage;
   (b) a naming waiver.
   Recommendation: keep the append.
3. Pre-existing at FORK, not from this package: mypy reports `core/stats/matrix_element.py:467` "Module has no
   attribute design" (MOD-8 code).
4. Running DOM-2's `$HUB/.hepstats/DOM-2/modlist2.py` in place overwrote its side outputs
   `modlist2.excluded.tsv` and `modlist2.readers.tsv` in `$HUB/.hepstats/DOM-2/`. DOM-2 is merged; these are scratch
   files that DOM-2's own later runs had already rewritten. DOM-7 now uses its own copy.
5. The README helper count (seventy-five) and core-stats-commands section 50 are set at merge.
