# FIX-ISOTOPE-BOUNDARY toy-calibrated interval of isotope_fraction.py at a valid boundary minimum (R7b M3)

- Spec: orchestrator follow-up package (gate 2), no Part B section; plan section 3.7 (boundary route); closes R7b
  open item M3 and INF-1 Open issues item 2
- Branch / FORK: hepstats/fix-isotope-boundary / 688c4ed1a
- Status: done-ready-for-review

## User decision
2026-12-10 (relayed by the orchestrating agent): close R7b M3. This authorizes the cross-owner verdict change of
hep-measurement's `skills/hep-measurement/scripts/isotope_fraction.py` (A4 #2), which INF-1 had left out of its scope.

## Current state check
- At FORK, `isotope_fraction.py fit` profile-scans each fraction in a bin whose fit outcome is converged-at-boundary
  or covariance-warning (R7b) and reports the asymptotic Delta(-ln L) = 0.5 interval (`profile_interval_68`), also
  at a boundary minimum: pure A (the input of `tests/core/test_fault_injection.py` ProfileIntervalEnds) [0.99321, 1].
  Section 3.7 asks for a toy-calibrated profile likelihood ratio or Feldman-Cousins interval there.
- INF-1 implemented that route in `core/stats/intervals.py` for any model-spec/1 model (`Problem.fit`: bounded fit
  judged by `fit_diagnostics.boundary_minimum`; `neyman_grid`: toy Neyman construction, ordering feldman-cousins).
  `isotope_fraction.py` had no model-spec adapter.
- The "unvalidated" label of the M3 example comes from `tails_validated_on_data: false` (MC-only templates), not from
  the boundary: the tool never labels a boundary bin.

## Scope
(a) as specified. Changed: `isotope_fraction.py` (adapter, route, CLI options), a new test module, docs
(`core-stats-commands.md` "Identifiability in a CLI", `correction-chain.md` "Isotopes"), CHANGELOG, VALIDATION,
`tools/module_timings.json` (one appended entry), R7b.md and INF-1.md (follow-up sections). The engine
(`core/stats/intervals.py`, `model_spec.py`, `toy_ensemble.py`) is not changed. Not edited (sibling FIX-MULTISTART):
`covariance_fit.py`, `tests/core/test_fault_injection.py`. No new dependency, schema, contract or label. OWNERS.json:
no new core module, no change.

## Design
- Adapter (preferred route of the task): `fraction_model(bin_counts, m, mc, n_iso, i, y_hat)` builds an opaque
  `model_spec.ModelSpec` (Binding with the data block `observed`) whose NLL is the tool's own
  `template_fit._ll_bb` (yields floored at 1e-9, as the R7b scan). Parameters: `fraction` (POI, [0, 1]),
  `total_yield` (>= 0), stick-breaking `share_k` in [0, 1] for the other isotopes when there are more than one (a
  bounded, non-degenerate parametrization; the scan's normalized shares have a flat scale direction), `background_k`
  (>= 0). Toy generator, ensemble `conditional-fixed-aux`: the nuisances at their conditional best fit on the
  observed counts at the generated fraction (engine `Problem.fit`), Poisson data with means sum_j Y_j m_jb / mc_j; the
  MC templates (the auxiliary observations of Barlow-Beeston) are held at their measured values. This ensemble
  choice is a simplification: the per-bin BB nuisances are not regenerated.
- Route (`boundary_route`, called from `fit_all` for the nominal templates only, not for the nuisance refits): in a
  bin that reached the R7b scan, the engine's global bounded fit decides. Valid boundary minimum (ok and a parameter
  on a bound, KKT) -> route; otherwise the bin is untouched (a converged-at-boundary bin the engine does not confirm
  gets `boundary_route.run: false` with the reason). Routed fractions: those the scan identified with an interval.
  With two isotopes the second interval is the mirror [1 - hi, 1 - lo] of the first (f_B = 1 - f_A exactly; halves
  the cost).
- Construction (`toy_calibrated_interval`): `neyman_grid(ordering feldman-cousins, cl 0.682689492)` on
  BOUNDARY_GRID = 7 values spanning the asymptotic interval widened by its width on each side (clipped to [0, 1]) plus
  the engine's fitted fraction, then BOUNDARY_BISECT = 3 one-value constructions bisecting each end that is not 0 or 1
  (the reported end is the outermost accepted point; `end_resolution` is recorded). Status incomplete (asymptotic
  interval kept, warning) when no or a non-contiguous set is accepted, the set reaches a scan end that is not a
  physical bound, or the engine refuses.
- Failed toys (deviation from INF-1, which makes a run with failed toys incomplete): counted as t >= t_obs, so each
  p-value is the largest the failed toys could give and the interval contains the one with their true statistics
  (never narrower). Reason: the engine's bounded fit fails on about 1.4% of pure-A toys (`boundary_not_a_minimum`:
  the minimum lies within `BOUND_TOL` = 1e-4 of f = 1, about 8e-6 below the bound in -ln L, while the one-sided
  derivative at the bound is about -0.9, beyond the KKT tolerance 1e-4); with INF-1's rule every routed bin would be
  incomplete. A note is added above 1% failures (INF-1's toy-failure-rate threshold, [Proposal]).
- Seeds: per bin and fraction `int(sha256('isotope-boundary:<seed_base>:<bin>:<isotope>')[:6])`, seed_base =
  `--boundary-seed` (default `--seed`); toy i: `toy_ensemble.toy_seed(seed, i)`, the same toys at every grid value.
  Recorded in `boundary_route` (seed_base, derivation) and per fraction (`seed`).
- Output in routed bins (additive, Q6): per fraction `toy_calibrated_interval_68`, `interval_68_method`
  ("toy-calibrated Feldman-Cousins, 68.27% CL, N toys per grid value ..."); `profile_interval_68` is kept unchanged
  (the asymptotic interval, for comparison; the R7b tests read it); row `boundary_route` (condition, parameters at
  bound, engine, cl, ensemble, toys, seeds, per-fraction grid, p-values, accepted flags, refinement, failed toys,
  status). Warnings: one per routed bin, one when no toy interval was obtained. `composition_table`
  `fraction_uncertainty` uses half the toy-calibrated interval where present. Every fit run gets
  `inputs.boundary_toys` and `inputs.boundary_seed` (the only change of an all-interior output).
- Default `--boundary-toys` 100 (0 = not calibrated, the route record says so). Cost on the login node (load 5-7):
  pure A 37 s per routed bin (1000-1100 toys, two fits each); the E2 input (15 mass bins) 55 s for its one routed
  bin. 100 toys give a p-value MC error of about 0.047 at the 0.317 threshold; fewer would make the ends noisy.
- Label decision: no label change. Section 3.7 says a valid boundary minimum may be `ok` and its intervals route to a
  toy-calibrated construction; INF-1's routed results carry no label. The boundary never set "unvalidated" here; the
  MC-only-tails rule still does (the toys come from the same templates and cannot validate their tails).
- Identifiability (E2, Degeneracy tests): unchanged; only identified fractions with an interval are routed;
  unidentified (value null) and inconclusive fractions are not.

## Verification
- Outputs changed: only bins with a valid boundary minimum. Pure A (seed base 3, 100 toys): A [0.99434, 1]
  (asymptotic [0.99321, 1]), B mirrored [0, 0.00566]; 14 of 1000 toy fits failed (note). E2 input (seed 3): bin 1
  A [0.6671, 1] (asymptotic [0.7840, 1]), B [0, 0.3329], no failed toy; bin 2 converged, unchanged.
- FORK comparison, example configuration with the data of `test_isotope_fraction.Fractions` (seed 7), `fit --seed 3`
  with nuisances: both bins converged; `bins` sha256 (sorted-key JSON) 6d0ab05a3c65a3ba0aa0008da38da236e5264838765aa7b334968b6d9a5deaf6 at FORK and HEAD; the whole
  output differs only in `inputs` (two new keys).
- New `tests/skills/hep_measurement/test_isotope_fraction_boundary.py` (10 tests, 40.9 s with lrun): routing record,
  seeds and toy count; asymptotic interval kept; interval ends at 1; mirror; composition uncertainty; an independent
  in-test Feldman-Cousins construction (scipy minimizers, NumPy toys, own seed, same likelihood) whose p-values agree
  within 4 sigma at every grid value and whose accepted lower end agrees within 1.5 coarse grid steps; determinism
  (same seed, same record; other seed, other toys); `--boundary-toys 0`; interior bins of the example equal FORK
  values (1e-12) with no new key; `--boundary-toys -1` rejected.
- Module runs (login node, lrun, HEAD 4eb874bb8): test_isotope_fraction 13 s OK (1 slow skipped); test_fault_injection
  103 s OK (1 expected failure E3b; a FORK tree export ran it in 85 s test time with two unrelated import errors from the partial export, so the difference is about 20 s at that load, against about 55 s measured directly for the E2 CLI run); test_cli_contract 24 s OK; test_cli_robustness 156 s OK;
  test_intervals 168 s OK. Further checks: see Full checks.

## Full checks
Rerun at 6fe681554 (after the naming fix and the regenerated reference inventory; login node, lrun, load 5-7):
- `python3 tools/check_naming.py --base 688c4ed1a`: exit 0 (the first run found four generic names, `test` and `data`,
  in the new code and test; renamed `fc_row`, `bin_counts`, `counts`). `python3 tools/check_wiring.py --since
  688c4ed1a`: exit 0. `python3 tools/check_ownership.py`: exit 0, no problem.
- test_isotope_fraction_boundary 10 OK (48.5 s test time, 79 s wall); test_isotope_fraction OK, 20 s; test_fault_injection
  OK (1 expected failure), 96 s; test_cli_contract OK, 9 s; test_reference_soft_budget OK, 18 s (it had failed on the
  stale `docs/reference-inventory.*`, regenerated with `tools/reference_inventory.py`: two size/date rows);
  test_reference_inventory OK, 19 s; test_check_ownership OK, 2 s; test_run_all_checks OK, 5 s; test_doc_consistency OK,
  0.5 s. Earlier at b7a3958db (unchanged since except the renames): test_cli_robustness OK 156 s, test_intervals OK
  168 s, test_documented_output_claims OK, test_reference_links OK, test_shipped_links OK, test_core_stats_guide OK 72 s.
- Not run: the static campaign and the full unit campaign (no Slurm in this package); the orchestrator decides.

## Open issues
1. test_fault_injection runtime (not editable here): `_isotope_degenerate` runs the CLI on the E2 input, which now
   routes one bin at the default 100 toys (about 55 s). The module takes 103 s at HEAD. Options: the sibling or a
   later package passes `--boundary-toys 0` there (the test reads only the asymptotic interval), or accept it.
2. Engine limitation (INF-1, not changed): `_bounded_fit` pins a minimum within `BOUND_TOL` of a bound and its KKT
   check then fails when the one-sided derivative exceeds 1e-4 although the possible gain is below `DNLL_TOL`; the
   adapter counts those toys conservatively instead.
3. No coverage study was run (none needed for the wiring; a coverage check of the routed interval would need a
   pre-registration and a batch campaign). The ensemble holds the MC templates fixed.
4. docs/evidence/sci-fixes.json: not changed. The pattern (a defect with parent records and oracles) does not fit:
   the asymptotic interval was a declared limitation (gap "follow-up M3" of ISOTOPE-FRACTION-BOUNDARY-HESSIAN-ERROR,
   left as written), not a wrong result; the new tests error on the parent (new output key), so no D2 record exists.

## Independent review
(Review r1, 2026-12-10: REJECT on B1. Reviewer's record: `$HUB/.hepstats/FIX-ISOTOPE-BOUNDARY/review-r1.md`.)

## Independent review r1: findings and how each was handled (2026-12-10)
The Design and Verification sections above describe the first version (b4af401f4) and are left as written. Where
they conflict with this section, this section holds.
- B1 (blocking; orchestrator decision: option (a)). The `conditional-fixed-aux` toys left out the MC-template
  statistics of the Barlow-Beeston likelihood, so the toy intervals were too narrow. Fixed in 460339833:
  - `fraction_model` now gives the engine the MC template counts as the auxiliary data block `aux`.
  - The toy generator works at the conditional best fit of the nuisances. It takes the Barlow-Beeston profiled true
    template counts A_jb there (`bb_true_templates`, the per-bin stationary point of `_ll_bb`).
  - Every toy draws the data as Poisson(sum_j Y_j A_jb / mc_j) and every MC template count as Poisson(A_jb).
    Ensemble kind `conditional-fluctuated-aux` (model_spec's name for auxiliary observations regenerated around the
    conditional fit). It is named in the output (`boundary_route.ensemble`, per fraction, `interval_68_method`).
  - `conditional-fixed-aux` stays available only as a parameter, used as the negative control of the tests.
  - Routing on any valid boundary minimum is kept, background yields included (section 3.7, INF-1's rule).
  - Separated case, f = 0.4717, 200 toys: mean t is 0.961 with regenerated MC (chi2(1): 1) and 0.622 with fixed MC.
- Re-derived numbers. 100 toys per grid value, seed bases 3, 4, 5, login node at load 5-7. The binomial p-value error
  at the threshold is 0.047.
  - Pure A: lower end 0.99180, 0.99151, 0.99095 (mean 0.99142, spread 4.3e-4); asymptotic 0.99321. The toy interval is
    now wider than the asymptotic one. Failed toys 6, 6, 2 of 1000. 42-45 s per bin.
  - Separated case (routed by `background_0` at 0): [0.4682, 0.5318], [0.4576, 0.5389], [0.4717, 0.5283] (lower-end
    spread 0.007); asymptotic [0.4717, 0.5283], so they agree within the Monte Carlo spread. No failed toy. 93-101 s.
  - E2 bin 1: lower end 0.532, 0.622, 0.379 (spread 0.12); asymptotic 0.784. The p-value stays near 0.35-0.45 over
    [0.4, 0.75], so the end is weakly determined at 100 toys. The grid now extends outward (one step at a time, up to
    `BOUNDARY_EXTEND` = 10) while its end value is accepted; before, seed 3 was incomplete at the scan end.
    Failed toys 1, 0, 0. 75-100 s.
- N1. New discriminating tests:
  - `EnsembleCalibration`: mean t of chi2(1) on the separated case, plus the fixed-MC negative control, which fails it.
  - `IndependentConstructionE2`: an in-test construction (scipy minimizers, NumPy toys, MC regenerated around the
    measured counts, own seed) at f = 0.5 on the E2 bin.
    - With 100 toys: tool 0.19, oracle 0.22, chi2(1) p of the same t_obs 0.090.
    - The test requires the tool to agree with the oracle (4 sigma) and both to exceed the chi2 p by 0.06, about
      1.5 binomial sigma: a modest margin, recorded.
  - The non-discriminating pure-A oracle was removed.
- N2. The refined end is now the innermost rejected point, i.e. the outer end of the final bracket, so it is never
  narrower; the docstring is fixed. The record now carries `last_accepted`, `end_resolution` (pure A 2.8e-4, separated
  3.5e-3, E2 9.0e-3) and `p_mc_error_at_threshold`.
- N3. Unchanged; the note above 1% failures remains.
- N4. test_fault_injection.py is not edited; the orchestrator adds `--boundary-toys 0` there after the merge. The new
  module takes 77.6 s (17 tests; module_timings entry updated).
- N5. correction-chain.md and core-stats-commands.md now say that a background yield at 0 also routes a bin, and
  describe the ensemble.
- N6. Agreed, no change.
- N7. The fitted fraction is added to the grid only if no grid value lies within 1e-4 of the scanned width.
- Tests at 460339833 (login node, lrun, load 5-7): test_isotope_fraction_boundary 17 OK (87.4 s; 77.6 s in an earlier run), test_isotope_fraction OK (1 slow skipped), test_cli_contract OK, test_cli_robustness OK (163 s), test_intervals 44 OK (148 s), test_doc_consistency, test_documented_output_claims, test_reference_inventory, test_reference_soft_budget OK; check_naming --base 688c4ed1a, check_wiring --since 688c4ed1a and check_ownership exit 0.

## Independent review r2 (2026-12-10)

Review: `.hepstats/FIX-ISOTOPE-BOUNDARY/review-r2.md`, ACCEPT conditional on C1. This section adds to the record
above and changes nothing in it.

- C1, Monte Carlo error of the ends. New per-end field `end_mc_error` in `toy_calibrated_interval` (`end_mc_error()`):
  the binomial error of the p-value at the end, sqrt(p (1 - p) / n_toys) with p clipped to [1/n, 1 - 1/n], divided by
  |dp/df| between the bracketing grid values. It is null at a physical bound; a mirrored fraction gets the reversed
  list.
  - CLI warning (`imprecise_ends`) when the error exceeds the end's `end_resolution` or 10% of the interval width.
  - The default stays 100 toys. The composition table still uses the toy interval.
  - Follow-up option, not implemented: adaptive toys (rerun the bracketing points at 4x the toys when
    |p - alpha| < 2 p_err).
  - Measured at 100 toys (login node, lrun):

    | Case | Seed base | End | end_mc_error | end_resolution |
    |---|---|---|---|---|
    | E2 bin 1, lower end | 3 | 0.541 | 0.048 | 0.009 |
    | E2 bin 1, lower end | 4 | 0.622 | 0.033 | 0.009 |
    | pure A, lower end | 11 | 0.99180 | 7.5e-4 | 2.8e-4 |
    | pure A, lower end | 3 | 0.99180 | 8.0e-4 | 2.8e-4 |
    | separated, both ends | 3 | [0.4682, 0.5318] | 0.0045 / 0.0048 | 0.0035 |

  - Deviation from the request. The coordinator asked that pure A should not warn. With the specified rule it does:
    its end_mc_error, 7.5-8.0e-4, is about 9-10% of the width but 2.7x its end resolution. The reviewer's own figure,
    +-4e-4, also exceeds 2.8e-4. At 100 toys the bisection resolution, an eighth of a grid step, is always below the
    Monte Carlo error, so every routed bin warns under the rule as specified.
  - The test asserts what the rule gives: pure A, 20 toys, flags exactly "A lower". A rule-level test
    (`EndMcErrorRule`) checks the thresholds, including the no-warning cases.
  - The coordinator decides whether to keep the rule (always warns at 100 toys), or to use only the 10% width
    criterion (pure A then sits at 9-10%, E2 seed 4 at 8.7%, so neither warns reliably).
  - The estimate ignores the correlation of the p-values across grid values, which share toy seeds. The seed spread
    of the pure-A end (0.99180, 0.99151, 0.99095) is smaller than 8e-4, while the E2 spread (0.38-0.62) is larger
    than 0.05.
- N1, BB sec. 3.3 generator. `bb_true_templates` now handles a template with no MC count in the bin as
  `template_fit._bb_bin_w` does. When the empty template with the largest p_k exceeds every filled one and n > 0,
  t = -1/p_k and that template takes the positive share.
  - The full BB -ln L at the returned counts reproduces `_ll_bb` up to a constant: spread 1.4e-13 over 300 random
    cases with empty templates.
  - E2 bin 1, f = 0.5 (bin 13 has n = 1 and no MC in either template):

    | Seed, toys | p before | p after |
    |---|---|---|
    | seed 5, 100 toys | 0.19 | 0.30 |
    | seed 5, 300 toys | 0.223 | 0.270 |
    | seed 6, 300 toys | 0.253 | 0.283 |

    The reviewer's own run went 0.197 to 0.217.
  - The in-test oracle generates around the observed MC counts and puts no events in that bin. It gives 0.22, and the
    tool now gives 0.30, inside the 4-sigma band.
  - The E2 lower end at seed 3 moved from 0.532 to 0.541.
- N2. `EnsembleCalibration` uses 400 toys and both statistics, with bands of about 2.5 sigma: mean within 0.18 of 1,
  and P(t >= 1) within 0.06 of 0.317.
  - Regenerated MC: 0.953 and 0.310.
  - Fixed MC: 0.669 and 0.220. It falls outside both bands, the mean by 0.15, about 3 sigma of its own ensemble.
- N3. Unchanged, as accepted.
- N4. core-stats-commands.md, the `_bisect_end` and `toy_calibrated_interval` docstrings, and a new CHANGELOG entry say
  that "never narrower" holds for the bisection, not for the Monte Carlo error.
- Tests, login node with lrun, Python 3.13:
  - `test_isotope_fraction_boundary`: 21 OK in 112 s. It was 17 tests; the new ones are an E2 route at 20 toys,
    `EndMcErrorRule` with 2 tests, and the pure-A end_mc_error test. The `module_timings` entry is now 112.0.
  - `test_isotope_fraction`: OK, 1 skipped.
  - Both `test_cli_contract` modules: OK.
  - `test_doc_consistency`, `test_documented_output_claims`, `test_reference_inventory` (inventory regenerated) and
    `test_reference_soft_budget`: OK.
  - `check_naming --base 688c4ed1a`, `check_wiring --since 688c4ed1a` and `check_ownership`: exit 0.
  - `test_fault_injection` (not edited, run read-only): 56 OK, 1 expected failure (E3b), 111 s.
