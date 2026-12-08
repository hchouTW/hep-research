# UNC-4 Expected results and sensitivity

- Spec: Part B §6.5 UNC-4 (A5.2 row 2.3, depends on R2 and R6b, P1); rules: §4 R2 (R1 approximation rule and its
  UNC-4 negative control), §3.5–§3.8 (applicability, ledger), §7.1–§7.3, A9.6 (tiers, pre-registration)
- Branch / FORK: hepstats/unc-4 / fa7345440 (hepstats/integration after R2 and FIX-AUDIT-TIMEOUT)
- Status: DONE, ready for integration (round 4 ACCEPT of d373263de; units-final5 and static-final4 match; step 10 valreaders-final and static-final5 match FORK; flaky pre-existing test_multiple_testing under Open issues)

## Current state check
- Search commands: `rg -n -i 'expected.bands|expected_bands|power.curve|punzi|average upper limit|discovery potential|asimov-z|expected-toys|cls-toys'`
  over the plugin (docs/dev excluded); `grep -n '^def \|add_parser'` in `core/stats/likelihood_limits.py`,
  `core/stats/poisson_diagnostics.py`, `skills/hep-statistics/scripts/sensitivity_and_gof.py`; the "Expected
  sensitivity" section of `inference-recipes.md`; `analysis-design.md` of hep-measurement (Punzi).
- Existing implementations found:
  - `core/stats/poisson_diagnostics.py:418` `cls_limit`: observed CLs limit and the expected band by exact enumeration
    of background-only counts (exact Phi(k) quantiles, `cum >= q`), known or Cousins-Highland-marginalized background.
  - `core/stats/likelihood_limits.py:394` `_asymptotic_cls_results`: Asimov CLs and CLs+b bands (Cowan et al. 2011
    sec. 4.3), used by `multibin_limit` (:564) and `shape_limit` (:1323).
  - `likelihood_limits.py:714` `profile_cls --expected-toys` (10..2000 pseudo-experiments, 300 inner toys, element
    `round(Phi(k) N)`); `:1241` `_toy_cls` (`shape-limit --cls-toys`, background-only toys at the nuisances profiled at
    mu = 0, quantile index `floor((1 - Phi(k)) N)`).
  - `sensitivity_and_gof.py:78` `z_asimov` (eq. 97 and the Cowan 2012 Poisson-auxiliary form); not a migrated
    operation (no ledger), left as is.
  - Punzi: only text and a worked example in hep-measurement `analysis-design.md:57,83`.
  - No toy expected-significance bands, no power curve, no FC average upper limit, no discovery-potential solver,
    no asymptotic-versus-toy comparison anywhere.
- Differences from the spec's "Current state": none in substance. Repository facts that shape the design: the
  asymptotic CLs bands at b = 0.5 are 1.150, 1.749, 2.876, 4.909, 8.106 against the exact 2.996, 2.996, 2.996, 4.358,
  5.816 (the spec's "about -62%" is -61.6%); `contracts/tool_contract.py` allows `route_to` only to another operation
  of the same contract, so the low-count route needs a separate toy operation; `fc_interval`'s default monotone-in-b
  construction costs 2-30 s per count (b = 3 to 100), about 100 times the plain construction.

## Scope
As specified: a new skill script `expected_bands.py` (front end over the existing bands; new code only for the
known-background toy band, the comparison, toy expected-significance bands, power curves and the sensitivity summary)
and the extended "Expected sensitivity" section. Out of scope: toy CLs of the pyhf adapter (INF-1, per the spec),
asimov-z migration (not asked). No contract schema or version change (a new tool-contract instance and the generated
table only); no SKILL.md or core-stats-guide.md edit (quick load unchanged).

## Design
Files:
- `skills/hep-statistics/scripts/expected_bands.py` (standard library; imports `core.stats` poisson_diagnostics,
  likelihood_limits, _poisson, applicability). Subcommands and their backends:
  - `asymptotic-limit-bands`: counting form = one bin of `multibin_limit` (kind none, or independent with
    `--sigma-b`); `--input` multibin-limit JSON, or shape-limit JSON when it has `nuisances`. Route in-process to
    `toy-limit-bands` (needs `--toys`, `--seed`; else exit 2 naming the route); the routed output keeps the unused
    asymptotic bands and the toy operation's own ledger (`toy_assumption_ledger`).
  - `toy-limit-bands`: known b: `counting_toy_bands` (n ~ Pois(b) by CDF inversion of `random.Random(seed)`, exact CLs
    limit per n, lower empirical quantile = Hyndman-Fan type 1, the same convention as cls_limit's enumeration, Monte
    Carlo spread = half width of the order-statistic interval at ranks N q -+ sqrt(N q (1 - q))) plus the exact band;
    `--sigma-b` (needs `--n`): `profile_cls`; `--input` shape-limit JSON: `shape_limit(cls_toys=T)`.
  - `compare-bands`: known b only: asymptotic, toy and exact bands, relative differences (asymptotic / toy - 1), and
    `bands_at_n0_limit` per construction (n = 0 limit -ln(1 - CL)).
  - `significance-bands`: known b: Z = Phi^-1(1 - P(N >= n | b)) clipped at 0, toys and exact enumeration, Asimov
    eq. 97; `--sigma-b`: Z = sqrt(q0) with the Gaussian-constrained profile (`likelihood_limits._q0`), auxiliary
    redrawn, Asimov sqrt(q0) of the same model plus the Cowan 2012 Poisson-auxiliary value, both labeled.
  - `power-curve`: known b exact (n_crit = smallest n with P(N >= n | b) <= Phi(-z)); `--sigma-b` toys with Wilson
    68% intervals (boundary-safe).
  - `sensitivity`: median expected CLs limit (cls_limit), FC average upper limit (sum of P(n | b) times the plain
    FC upper end until the remaining mass < 1e-9; construction stated), discovery potential (exact, bisection on s;
    Asimov s with Z_A = z), Punzi eps / (a/2 + sqrt(b)) with a = z.
  - Every band output has `band_definition` (construction, statistic, nuisances, nuisance values pre-fit or
    background-only post-fit, quantile convention), as the correctness conditions ask.
- `contracts/tool_contracts/expected_bands.json` (1.2.0, six operations); `core/stats/applicability_table.json`
  regenerated (`tools/build_applicability_table.py`).
- Applicability conditions (thresholds `[Proposal]`, overridable):
  - `asymptotic-band-counts` (smallest expected background of a bin with signal >= 10; route to toy-limit-bands in
    asymptotic-limit-bands, warn in compare-bands). 10 matches shape-limit's `asymptotic-counts`; at b = 10 the
    Asimov bands differ from the exact ones by -13.5% to +5.5%, at b = 3 by -26% to +12%.
  - `toys-in-lower-band` (toys x Phi(-2) >= 10; warn), `gaussian-constraint-width` (sigma_b / b <= 0.5; warn, as
    profile-cls), `fit-converged` (fail; shape and multibin paths), `background-known` (warn, as cls-limit),
    `punzi-background` (b >= 1; warn).
  - Shared: davies does not apply (reason given); ensemble-consistency applies to toy-limit-bands (recorded by the
    backends' ToyRecord; known b: no auxiliary, generation at mu = 0); flip-flopping applies to the two limit-band
    operations (not-checked without a decision record, as cls-limit).
- Ledger: every operation prints `assumption_ledger` (gate.ledger_missing applies to every statistical result);
  `result_artifact.py` copies it unchanged (test).
- Registries and docs: `MISSING_FILE_ARGS` (`test_cli_robustness.py`); `skill-scripts.md` line; `inference-recipes.md`
  "Sensitivity definitions" paragraph (23,897 B, under the 24,576 B soft budget); `applicability.md` paragraph;
  capability matrix row and six applicability rows; capability map `fits-and-limits` item UNC-4 (generated table
  regenerated); `tools/skill_scripts.json`, reference inventory regenerated; CHANGELOG.
- Test plan (four-part set, §7.1):
  - Oracle (`tests/skills/hep_statistics/test_expected_bands.py`, fast tier, 10 s): exact band equals cls_limit at
    b = 0.5, 3, 25; Asimov bands equal multibin-limit's; b = 0.5 collapse and -61.6% / -41.6%; toy = exact at b = 3;
    quantile convention; significance against the exact Poisson tail and eq. 97; Cowan 2012 value 0.9755; power curve
    against a brute-force sum; discovery potential, Asimov solution, Punzi (hep-measurement worked value 0.0435); FC
    average at b -> 0 equals the FC table's 2.44.
  - Coverage / acceptance: `tests/skills/hep_statistics/test_expected_bands_acceptance.py`, slow tier; its header is
    the pre-registration, committed before any run of the module. Criteria: R1 approximation rule, tau_approx = 0.15
    relative (within the spec's bound tau <= 0.23 at m >= 10), m = 15 (b = 50, 100, 200 x five bands), alpha = 0.05,
    beta = 0.2, z = 2.935; sigma_comb = order-statistic spread with the worst-case binomial variance N/4 (boundary-safe,
    R2 record O1); the spec's negative control (asymptotic -2 sigma band at b = 0.5, error -0.616) must be rejected
    and meet |Delta_nc| >= tau + (z + 3.1) sigma_nc; toys 100,000 per setting; seeds 64001-64005. Low-count statements
    L1-L2 (b = 0.5 three bands on the n = 0 limit; b = 3 only the -2 sigma band). Disclosure: before the
    pre-registration, exploratory runs compared the Asimov bands with the exact enumeration (not with toys) at b = 0.5,
    3, 10, 25, 50, 100, 200 (largest high-count difference 6.1%, at b = 100, -2 sigma) and timed 20,000 toys; tau = 0.15
    (stricter than the spec's 0.2 example) and the settings b >= 50 were chosen after that. No toy comparison of the
    acceptance settings was run before the commit. The pre-registration header's sentence "nothing here is tuned after
    seeing results" is qualified by this disclosure (step-8 review B2). The header is not edited (A9.6); the disclosure
    is appended to VALIDATION HEPSTATS-UNC4 (2026-12-08). The acceptance therefore validates the Asimov bands for
    b >= 50 only. Micro-benchmark: 20,000 toys take 0.5 s (b = 100) and 0.9 s
    (b = 200), so the module runs well under the 1800 s slow-tier cap; it is slow tier because it claims the criterion
    (A9.6).
  - Negative benchmarks: 11 rejections (exit 2), a non-shape `--input` to toy-limit-bands, an unknown override.
  - Label and ledger: a ledger in every operation; the route item (fail, method-switched, toy-limit-bands) and the
    toy ledger; a justified threshold override keeps the Asimov bands; warnings fire; artifact copy and gate summary.
  - Property / metamorphic (P1; T1 is integrated, so no deferral): Hypothesis property (band ordering, no band below
    the n = 0 limit, power non-decreasing in s); metamorphic signal scaling (s times c divides every Asimov band by c).

## Verification
- Baseline: Slurm campaigns prepared (brief: static checks not on the login node): static-fork (check, FORK) and
  units-fork (93 targeted modules, `$HUB/.hepstats/UNC-4/modules-fork.txt`, about 2,500 s by module_timings, so a
  modules campaign; pilot first). See Batch runs.
- Tests (login node): `tests.skills.hep_statistics.test_expected_bands` 19 OK in 10.1 s;
  `test_expected_bands_acceptance` skips (3) without HEP_SLOW_TESTS. Contract check pass; applicability table,
  capability map, skill_scripts, interpreter guard and reference inventory current.
- Acceptance (VALIDATION HEPSTATS-UNC4): acceptance-slow-5 (job 8229899, single chunk at the pilot resources, so it is
  the study result under the standing ruling). The module ran in full: 3 tests, none skipped, 9.1 s for 4 x 100,000
  pre-registered toys plus the b = 3 ensemble, consistent with the micro-benchmark. Results:
  - H1-H15 pass by the approximation rule. |delta| <= 0.053 against bounds from 0.150 to 0.203; the largest is
    b = 50, -2 sigma, -0.0533. The power requirement holds for every comparison (sigma <= 0.018).
  - The negative control (delta -0.616, sigma 0) is rejected and meets the control requirement.
  - L1-L2 hold: at b = 0.5 the toy -2, -1 sigma and median bands equal 2.9957 against asymptotic 1.150, 1.749 and 2.876;
    at b = 3 only the toy -2 sigma band is on the n = 0 limit.
  - The run is the pre-registered one; nothing changed after it.
- Static: static-fork (job 8229442) and static-head (job 8229494) agree check by check (32 checks: 29 pass, 2 skip,
  1 fail). The failure is `packaging_scan`, known at FORK (VALIDATION.md over 2 MiB, FIX-VALIDATION-VOLUMES).
- Targeted modules. The first list, 93 modules (units-fork-3 and units-head-4 pilots, both completed), does not meet
  the approver's coverage rule (brief "Module lists for targeted-modules campaigns" and the standing user rulings), so
  it is superseded and no full run was requested. The new list is `$HUB/.hepstats/UNC-4/units2.list`, 793 modules,
  the same file at FORK and HEAD:
  - Rule: the whole `tests/` tree (790 test modules at HEAD). This contains every named reader of a changed file,
    every module whose import closure reaches a changed .py, the whole-tree scanners, subprocess and importlib
    readers, and the earlier list.
  - Out-of-tree: `profiles.theory.cr-positron-phenomenology.tests.test_model` and `test_artifacts`, a profile not in
    `profiles/registry.json`, so static does not cover it; and `docs.dev.cr-propagation.test_workflow_check`, which
    runs `workflow_check.py`, a reader of the changed VALIDATION.md.
  - Left out: the profile test modules of registered profiles, covered by the static `profile-tests:<id>` checks at
    FORK and HEAD (user ruling). Also `skills/hep-computing/assets/event-display/test_page.py`: a command-line browser
    check (argparse, HTTP server, Chromium) with no unittest TestCase, so the runner would collect nothing from it. It
    imports, runs and reads no file this package changed.
  - The two new modules `test_expected_bands` and `test_expected_bands_acceptance` are absent at FORK, an expected
    failure there.
  - Chunking: 20 chunks of 40 (the last 33), balanced by `tools/module_timings.json` (90 untimed modules counted as
    30 s), about 627 s recorded per chunk. Throttle 20, pilot resources; full requests follow the pilots.
  - Campaign units2-fork is closed in the ledger. Reason: its c0000 pilot failed on hpa-wn23 (ceph_write_problem:
    SIGBUS, NUL-padded logs, no test failure). User ruling A4 #14 (2026-12-08): new FORK campaigns. The retry
    UNC-4-units2-fork-8 was rejected at approval, because the attempt is recorded as failed and would need a reset
    (resets are forbidden), and because its chunks field was empty. The FORK side runs as the new campaign units3-fork at
    fa7345440, with the same list, chunking and resources (throttle 20) and a new config hash.
  - Campaign units2-head is closed in the ledger as invalid. The cluster's ceph fault spread to hpa-wn22, wn23 and wn24,
    which are drained or draining with "ceph_write_problem". Every chunk of the full request units2-head-9 ran on
    hpa-wn24: 12 failed, several logs are NUL-corrupted, and the orchestrator cancelled the 7 still running (user
    decision: pause, cancel, redo). Its c0000 pilot (units2-head-7) also ran on hpa-wn24, so it is not trusted either.
    The HEAD side runs again as the new campaign units4-head at 7829e53ce, with the same list, chunking and resources
    (throttle 20), a new config hash, and its own pilot. units4-head is at the same commit as its pilot, so the
    commit-of-record statement below still applies. No submission until the orchestrator reports the cluster healthy.
  - c0000 at FORK (units3-fork-10) and HEAD (units4-head-11): own scan of all 40 logs at each end found no NUL bytes,
    and every log has its "Ran" line and OK/FAILED summary (searched over the whole file). The outcomes are identical
    module by module. `tests.examples.test_collider_angular` fails at both ends in setUpClass with "ValueError: Failed to
    find font DejaVu Sans … fallback to the default font was disabled" (raised in `fig.tight_layout()`). This comes
    from the environment, not from this package. The shared matplotlib font cache
    `~/.cache/matplotlib/fontlist-v3.11.0.json` was rewritten at 01:32:39Z, during the ceph fault, with an empty font
    list, while the font file in the environment is intact. `examples/` and `tests/examples/` are the same at FORK and
    HEAD, and the module passed in units2-head-7 before the cache was rewritten. Removing the cache file is left to
    the orchestrator or the user (shared state outside the worktree). While the cache is broken, modules that render
    text with matplotlib fail at both ends, which can hide a difference but cannot create one.
  - Font cache fix and redo. With the user's approval, the orchestrator deleted and rebuilt the matplotlib font cache
    (now 137 fonts; DejaVu Sans resolves and `tight_layout` works) and kept a copy of the broken file. The full requests
    units3-fork-12 and units4-head-13 run after the fix. The c0000 result of `tests.examples.test_collider_angular`
    was a font failure at both ends, so it is redone as the single-chunk campaign pair angular-fork (fa7345440) and
    angular-head (7829e53ce): 1 CPU / 2000 MB / 01:00:00, throttle 1. Under the single-chunk ruling, each counts as
    its own pilot. The other 39 c0000 modules stand.
  - Approver note on units2-head: the subprocess in `tests.core.test_provider` wrote `__pycache__` into
    `run-UNC-4-units2-head`. Git ignores it and the bundle is still identical, so it is not a blocker.
  - Final confirmation at the fixed commit e4e754692 (step-8 review fix). Changed since 7829e53ce: `expected_bands.py`,
    `test_expected_bands.py`, `docs/capability-matrix.md`, `CHANGELOG.md`, `VALIDATION.md` and this record. Campaigns:
    static-final, a full static check run, and units-final, 109 modules in `$HUB/.hepstats/UNC-4/final.list`. units-final
    has 3 chunks (37, 37, 35), balanced to about 1040 s of recorded time each (19 untimed modules counted as 30 s). A
    single chunk would be about 52 min of recorded time, too close to the 1 h pilot limit, so c0000 is the pilot and
    c0001-c0002 follow as a full request. The list is the union of:
    - test modules that name a changed file (path, file name or stem; 39 modules, including both new modules and
      `test_cli_robustness`, which runs `expected_bands.py`);
    - test modules that run a tool that opens a changed file: `check_ownership` and `check_wiring` (capability matrix,
      CHANGELOG), `check_instruction_text` (VALIDATION.md, docs/), `check_retired_names`, `reference_inventory`, and
      `docs/dev/cr-propagation/workflow_check.py` (VALIDATION.md), the last through
      `docs:dev:cr-propagation:test_workflow_check`;
    - the whole-tree scanners named in the brief, and the routing and capability-map tests;
    - test modules that walk files or iterate over the scripts, contracts or applicability table (`glob`, `rglob`,
      `os.walk`, `skill_scripts`, `tool_contracts`, `applicability_table`), included without checking whether each
      walk reaches the plugin tree.
    - Added after the approver's item-7 rejection of units-final-17, which makes `$HUB/.hepstats/UNC-4/final2.list`
      (111 modules, 3 chunks of 37, about 1055 s recorded each; campaign units-final2):
      - `tests.skills.test_cli_contract`, which globs `skills/*/scripts/*.py` and runs each `MISSING_FILE_ARGS`
        script from `test_cli_robustness` as a subprocess, `expected_bands.py` among them;
      - `tests.skills.test_skill_resources`, a wildcard glob over `skills/*/scripts`, included although the
        hep-statistics SKILL.md does not name `expected_bands.py`.
    - Rechecked for the gaps seen in other packages:
      - importlib loaders: `tests.core.test_metamorphic` loads `metamorphic_cases_t1` only, which does not reach
        `expected_bands.py`. The other `import_module` users load fixed modules that are not changed (calo, photon
        likelihood, communication, hostcaps, review store, torch-guarded scripts, `core.stats` parsers).
      - `--help` runners: `test_step0_decision_tree` is in the list.
      - wildcard globs over `skills/*/scripts`: `test_cli_robustness`, `test_cli_contract`, `test_routing_tables`,
        `test_skill_resources`, `test_capability_map`, `test_check_wiring` and `test_reference_soft_budget` are all
        in the list.
    Left out, with reasons:
    - Modules whose only link is a prose citation such as "VALIDATION.md CRFLUX-…" in an example, adapter asset,
      fixture or library docstring (examples/pbar-*, examples/modulation-series-fit, adapters/cr-propagation assets,
      tests/adapters/fixtures/cr_propagation, `core/status.py`, `core/stats/likelihood_limits.py`,
      `propagation_fit.py`, `convection_decay.py`). None of them opens a changed file.
    - `contracts/validate.py`: it names the code `stats.expected_bands_missing`, not the script.
    - `docs/dev/cr-flux-fits/workflow_check.py`: it reads VALIDATION.md, but it has no test module.
    - The cr-positron-phenomenology profile tests: they do not read any changed file.
    - Registered profile tests: the static profile-tests checks cover them.
    - `test_page.py`: as above.
    - No changed .py is imported by anything other than its own tests.
  - units3-fork (FORK baseline, complete): 793 modules, 786 OK, 7 failed.
    - Expected failures: `test_collider_angular` (font cache, redone by the angular pair), and
      `test_expected_bands` and `test_expected_bands_acceptance` (absent at FORK).
    - Failing at FORK already: `test_geant4_thin_silicon` (7 replay failures; the committed
      computational-run `tools[0].version` differs from the run worktree), `test_run_all_checks` (85 modules
      without a timing, limit 78), `test_published_comparison` (files-read list), and `test_batch_privacy`
      (planted-account packaging check).
    - The verdict is the module-by-module comparison with units4-head.
  - Final confirmation at 1b5763f18 (round 2): static-final3, and units-final3 on
    `$HUB/.hepstats/UNC-4/final3.list` (113 modules, 3 chunks, about 1065 s recorded each). final3.list is final2.list
    plus `tests.tools.test_check_naming` and `tests.tools.test_g4sim_digi_packaging_scan`, the scanners that reach
    the new `docs/dev/hep-statistics-plan/studies/UNC-4/band_scan.py`. `test_example_authoring` is left out: it reads
    only `docs/dev/example-authoring.md`, which is not changed.
  - FORK against 7829e53ce, module by module: units3-fork against units4-head, with angular-fork and angular-head
    standing in for test_collider_angular.
    - Scans: no NUL bytes, every log has its summary, no chunk on hpa-wn21, wn22 or wn24.
    - Same 793 modules. test_collider_angular passes at both ends (13 tests).
    - Failing at both ends with the same counts: test_batch_privacy, test_geant4_thin_silicon,
      test_published_comparison, test_run_all_checks. These are pre-existing.
    - Fixed at HEAD as expected: test_expected_bands and test_expected_bands_acceptance (absent at FORK).
    - **Two regressions caused by UNC-4.** Both modules are also in final3.list, so units-final3 at 1b5763f18 will
      fail them too.
      - `tests.contracts.test_reconstruction_old_recipes`: 3 failures. The test classifies every file in
        `contracts/tool_contracts/`. The new `expected_bands.json` is neither an old item nor in `LATER_CONTRACTS`
        (17 != 16). Fix: one line, `LATER_CONTRACTS = LATER_CONTRACTS | {"expected_bands.json"}` with an
        "hep-statistics UNC-4 (1.2.0, applicability declared)" comment, as INF-2 did for `resample.json`.
      - `tests.skills.hep_statistics.test_cli_input_fuzz`: 7 failures, exit 0 where 2 is required.
        `significance-bands` and `power-curve` accept `--cl` (through the shared `counting()` parser helper) but never
        use or check it, so `--cl 1.5`, `0` and `nan` are accepted. `power-curve` also accepts `--toys -5` when no toys
        are run. Fix: validate `--cl` with `_cl` for every subcommand (or drop `--cl` from those two), and reject a
        negative `--toys` in `power-curve`.
    - Both fixes change code (one test line, a few lines in `expected_bands.py`). Under the instruction not to change
      code during the pending runs, they were reported to the orchestrator for a decision.
    - The orchestrator approved a fix commit. static-final3-19 and units-final3-20 were stopped before submission and
      are superseded. The fixes are in the regression-fix commit described under Independent review.
  - Commits of record. The comparison of FORK with 7829e53ce runs as units3-fork (FORK) and units4-head
    (7829e53ce), with the angular pair; units2-head is closed. Each full run stays at the commit of its own pilot.
    `git diff --stat 7829e53ce e4205a659` touches only this record and `VALIDATION.md` (35 lines appended, none
    removed: the HEPSTATS-UNC4 entry, which is record, not code). The step-8 review fix changes code after
    7829e53ce, so the fixed commit is confirmed by its own final campaigns (static and a targeted units chunk, see
    Batch runs).
## Independent review
- Step 8 (fresh-context subagent, 2026-12-08, `$HUB/.hepstats/reviews/UNC-4-step8.md`): REJECT on two small blocking
  items. The statistics are confirmed independently: Asimov bands to 1.2e-11, exact bands to 5e-13, Cowan eq. 97,
  FC averages and Punzi all match, and the acceptance reproduces on the login node.
  - B1 (fixed): `_shape_toy_bands` labeled toy bands of a document without nuisances `nuisances: profiled`. The label
    now follows `doc["nuisances"]` (`none`, as the asymptotic path says). New test
    `test_toy_band_definition_follows_the_model` covers the asymptotic path, the route and the direct toy path; it
    fails before the fix and passes after. The acceptance used only known-background toys, whose label was right.
  - B2 (fixed, append only): disclosure of the tolerance choice appended to VALIDATION HEPSTATS-UNC4, and the note
    in the Design above. The pre-registration is not edited.
  - N1 (fixed): the validated range (b >= 50, tau = 0.15) is stated in `--help` and the capability-matrix row; the
    routing threshold b = 10 stays a `[Proposal]`.
  - N2 (documented): `--help` names the two inputs for which the low-count route is rejected (exit 2): a
    multibin-limit document with a background uncertainty other than none, and `--sigma-b` without `--n`.
  - N3 (fixed): the Commits of record paragraph names units3-fork and units4-head; a correction is appended to
    VALIDATION HEPSTATS-UNC4, and the results will be appended when they arrive.
  - N4 (noted, not changed): the front end recomputes eq. 97 and the Poisson-auxiliary Z_A inline instead of calling
    `sensitivity_and_gof.z_asimov`. The tests pin equality to 1e-12, so drift would be caught.
  - N5 (fixed): `power-curve --sigma-b` says that the per-toy Z is the asymptotic half-chi2 significance.
  - N6 (open): the section number "Feldman and Cousins 1998, sec. VI" has not been checked against the paper (no
    access from this session). The values agree with FC's published average upper limits.
  - N7 (noted): sigma = 0 for b = 50, -2 sigma, is a property of this ensemble (both worst-case ranks on the n = 36
    atom, a margin of about 2 binomial standard deviations), not a guarantee. tau alone covers it, so the verdict
    stands.

- Step 8 round 2 (fresh-context subagent, 2026-12-08, `$HUB/.hepstats/reviews/UNC-4-step8-r2.md`): REJECT on two
  small blocking items. B1, B2, N1-N3 and N5 are verified as fixed; N4, N6 and N7 are accepted as recorded. Because
  this supersedes e4e754692, static-final-16 is not submitted and units-final2-18 is replaced.
  - B3 (fixed): documents with per-bin `mc_stat` (Barlow-Beeston-lite factors) were labeled `none`. This affected
    the asymptotic `--input` path at both commits, and the toy path after the B1 fix. A shared helper
    `doc_nuisances` now names what is profiled (declared nuisances, background uncertainty, MC statistics) for both
    paths. `test_toy_band_definition_follows_the_model` covers the `mc_stat` case on all three paths, at low and high
    counts. It fails before the fix and passes after; the fast module is 20 OK in 25.9 s.
  - B4 (fixed, append only): the disclosed differences were values at the tested b, not range bounds. My own scan,
    `docs/dev/hep-statistics-plan/studies/UNC-4/band_scan.py` (deterministic, 23 s, login node), gives -19.2% at
    b = 10.4 and +10.7% at b = 10.5 for b = 10-50, and -8.6% at b = 51.3 and +4.8% at b = 53.4 for b = 50-200. This
    matches the reviewer. `--help` and the capability-matrix row are corrected, and a correction is appended to
    VALIDATION HEPSTATS-UNC4. The verdict stands (8.6% < 0.15). The Design sentence "largest high-count difference
    6.1%" is scoped to the tested grid and stays.
  - N8 (fixed): the validated range is qualified as single-bin counting, known background, 95% CL, in `--help` and
    in the capability row.
  - Wording (optional, done): the `power-curve` method text says "asymptotic sqrt(q0) significance (Wilks/Chernoff),
    not a toy-calibrated p-value".

- Step 8 round 3 (fresh-context subagent, 2026-12-08, `$HUB/.hepstats/reviews/UNC-4-step8-r3.md`): ACCEPT, on the
  condition that the pending runs match:
  - units4-head against units3-fork, module by module, with the angular pair standing in for test_collider_angular;
  - static-final3 against static-head;
  - units-final3 against the FORK results.
  No blocking findings. B3, B4 and N8 are verified as fixed. The code is frozen at 1b5763f18, because a new code
  commit would restart the runs. These follow-ups are recorded and not changed:
  - N9: a shape-limit document (with "nuisances") that also carries `background_uncertainty` is labeled
    "profiled (background uncertainty)", but the shape backend ignores that key. Suggested one-line fix: count
    `background_uncertainty` in `doc_nuisances` only when "nuisances" is absent, or reject documents that have both.
  - N10: a `background_uncertainty` that is not an object gives a traceback with exit 1 instead of a rejection
    (exit 2). This predates UNC-4.
  - N11: the wording "the exact band is the expectation of the toy quantile" (record, VALIDATION, band_scan.py)
    should say "the limit of the toy quantile" (large N). The numbers are unaffected.
  - N12: the `band_scan.py` docstring says "a few minutes", but the run takes about 20 s. `significance-bands` still
    says "half-chi2" where `power-curve` now says "asymptotic sqrt(q0) significance (Wilks/Chernoff)".
  - Approver note on units-final3: `test_check_naming` and `test_g4sim_digi_packaging_scan` do not actually reach
    `band_scan.py`. Including them only adds coverage.

- Regression fixes after round 3 (fix commit on top of 1b5763f18, approved by the orchestrator; a 4th review covers
  the diff):
  - `test_reconstruction_old_recipes`: `expected_bands.json` added to `LATER_CONTRACTS`, as INF-2 did for
    `resample.json`.
  - `test_cli_input_fuzz`: `significance-bands` and `power-curve` drop the unused `--cl` (parser and contract
    invocation; contract regenerated with `$HUB/.hepstats/UNC-4/mkcontract.py`; applicability table unchanged).
    Every other subcommand checks `--cl` with `_cl` before running, and a negative `--toys` is rejected (exit 2).
    New test `test_confidence_level_and_toys_are_checked`.
  - N9 (folded in): `doc_nuisances` counts `background_uncertainty` only when "nuisances" is absent, since the shape
    backend ignores it.
  - N10 (one line, folded in): a `background_uncertainty` that is not an object is rejected (exit 2) by
    `_uncertainty_kind`. New test `test_background_uncertainty_label_and_type`, which also covers N9.
  - N11: `band_scan.py` says "large-N limit". A wording note is appended to VALIDATION, and the record's Design
    paragraph is read the same way.
  - N12: the `band_scan.py` docstring says "about 20 s", and `significance-bands` uses the "asymptotic sqrt(q0)
    significance (Wilks/Chernoff)" wording.
  - Local checks (login node, lrun, TMPDIR on ceph), all OK:
    - the fast module, 22 tests in 39.4 s;
    - `test_expected_bands_acceptance` with HEP_SLOW_TESTS=1;
    - `test_cli_input_fuzz` (5 tests, 335 s);
    - `test_cli_robustness` and `test_cli_contract` (13 tests, 253 s);
    - the contract and applicability readers: `test_applicability_contracts`, `test_tool_contract`,
      `test_applicability_tools`, `test_resample_applicability`, `test_identity_and_versions`,
      `test_protected_entry_points`, `test_reconstruction_old_readers`, `test_reconstruction_reader`,
      `test_reconstruction_old_recipes`. `test_tool_contract` failed until the contract dropped `--cl`;
    - the generators with --check, `check_wiring`, `check_naming`.
  - Other final3.list modules: all 113 ran against UNC-4 code in units4-head at 7829e53ce, and only the two
    regressions differed from FORK. Since then only `expected_bands.py`, its contract, the fast test, the
    old-recipes test, the docs and `band_scan.py` changed. Their readers are the modules run above.
  - Final pair at d373263de: static-final4 and units-final4, on the same final3.list. All 31 test modules that read
    `contracts/tool_contracts/` or `expected_bands.py` are in it. `test_reconstruction_records` is left out: it only
    matches the phrase "old recipe" and does not read the changed test.
  - units-final4-22 was rejected on item 7. Two loaders read the whole `contracts/tool_contracts/` folder, so they reach
    the regenerated `expected_bands.json` although they never name it:
    - `contracts/design.py`: `Registry()`, used by `derive`, `Project`, `evaluate_design.py`, the `design-*`
      examples and `tests/contracts/design_fixtures.py`;
    - `contracts/recipe_semantics.py`: `check_recipe` without contracts, and its main.
  - The new list is `$HUB/.hepstats/UNC-4/final5.list`: 165 modules in 5 chunks of 33, about 822 s recorded each.
    It is final3.list plus every test module that:
    - imports `contracts.design` or `design_fixtures`/`make_fixtures`;
    - runs `evaluate_design.py`, a `design-*` example, `recipe_semantics.py`, `tool_contract.py`, `design.py` or
      `build_applicability_table.py` (path, file name or joined-path form);
    - calls `check_recipe` or `_load_dir`;
    - is `test_contract_baseline_gaps`, as the approver asked.
    For safety it also includes the modules that import `contracts.reconstruction` or `contracts.candidate_selection`,
    the simcal phase-3/phase-5 helper users, and the reconstruction suites. They matched a prefix
    (`check_recipe_evidence`) and are probably not readers.
  - Local check: `test_design_reproducible` and `test_contract_baseline_gaps`, 16 tests OK in 43.5 s.
  - A first automatic import-closure scan was too broad. `contracts/__init__.py` names the folder in a comment, so
    837 modules matched. It was replaced by the pattern scan above.

- Step 8 round 4 (fresh-context subagent, 2026-12-08, `$HUB/.hepstats/reviews/UNC-4-step8-r4.md`): ACCEPT of
  d373263de, on the condition that the confirmation runs match (static-final4, matched; units-final5, pending). No
  code changes. Follow-ups recorded:
  - N13: for a shape document, a `background_uncertainty` that is not an object is rejected on the asymptotic path
    but accepted on the toy path, which strips the key. The CHANGELOG bullet and docstring slightly overstate the
    toy path.
  - N14: `[]` is now rejected earlier, with a different message.
  - N15: `--cl 0.5` at b = 60 gives "limit is not bracketed". This predates d373263de.
  - N16: argparse errors go to stderr, not JSON. This is the plugin's normal behaviour.
- Confirmation of d373263de (2026-12-08). units-final5 (jobs 8244983, 8245138), all 165 modules, compared with
  units3-fork and units4-head:
  - no NUL bytes, every summary present, all 5 chunks on hpa-wn23 (not a drained node);
  - `test_reconstruction_old_recipes` and `test_cli_input_fuzz` pass again, as at FORK;
  - `test_expected_bands` (22) and `test_expected_bands_acceptance` pass (absent at FORK);
  - `test_batch_privacy` and `test_geant4_thin_silicon` fail with the same counts at all three commits;
  - `test_multiple_testing` fails once, and passes at FORK and 7829e53ce. It is a non-deterministic Hypothesis test
    whose code (`core/stats/multiplicity.py`) is unchanged since FORK, and FORK gives the same output for the
    falsifying input (see Open issues). It is not a regression;
  - every other module matches both earlier runs. The results are appended to `VALIDATION.md`.
- Step 10 (2026-12-08). After d373263de only this record and `VALIDATION.md` (appended) change. `VALIDATION.md` has
  readers, so they run as a single-chunk modules campaign (valreaders-final, 1 CPU / 2000 MB / 01:00:00, its own
  pilot under the single-chunk ruling), with a final static campaign (static-final5), both at the record commit.
  - List: `$HUB/.hepstats/UNC-4/valreaders.list`, 51 modules, about 745 s by module_timings (3 untimed). It is the
    union of:
    - every test module that names VALIDATION (29, by path, file name or joined path);
    - readers through code: `docs/dev/cr-propagation/test_workflow_check.py` (runs `workflow_check.py`, which reads
      `VALIDATION.md`), and the tests of the whole-tree tools that scan it (`check_instruction_text`,
      `check_retired_names`, `reference_inventory`, packaging rules and size, `shipped_links`, `check_wiring`,
      `check_layering`, `scifix_ledger`, `scifix_advisories`, and the runners `test_skill_names`, `hep_review.test_store`,
      `test_routing_tables`, `test_g4sim_digi_packaging_scan`, `test_reference_overlap_error`,
      `test_reference_soft_budget`);
    - whole-tree scanners: `test_batch_privacy` (file sizes from git ls-files, about 506 s), `integration.test_handoffs`
      (all .md text), `test_identity_and_versions`, the three `test_reference_links`;
    - `test_documented_output_claims`, as the orchestrator asked.
  - Every module has a FORK reference log in units3-fork.
  - A first local run of 18 of these modules was stopped before it finished, because the campaign replaces it.
  - Results: valreaders-final (job 8245303) gives 50 OK and 1 failed. The failure is `test_batch_privacy`
    (failures=1), the same as at FORK. Every module matches units3-fork and units-final5, with no NUL bytes and every
    summary present. static-final5 (job 8245331) gives 29 pass, `packaging_scan` fail (known), and 2 skip
    (`claude-plugin-validate`, `codex-plugin-load`), identical to static-final4 and static-fork check by check.
  - Step-9 checks on lrun all exit 0: `reference_inventory`, `capability_map` and `skill_scripts` with `--check`,
    `check_wiring --since FORK`, `insert_interpreter_guard --check`, `check_routing_static`. `docs/evidence` is
    unchanged since FORK, so there is no sci-fix entry.

## Step 0 default tools

## Test timings and optional modules
- `tests.skills.hep_statistics.test_expected_bands`: 10.1 s (login node, lrun); 17.5 s with the B1 test, 25.9 s with the mc_stat cases (20 tests); 39.4 s with the regression tests (22 tests). `test_expected_bands_acceptance`:
  skipped in the default tier; slow tier measured in the campaign. None needs pyhf or ROOT (Hypothesis optional).

## Deferred metamorphic tests
- None deferred.

## Batch runs
| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| UNC-4-static-fork-1 | full | fa7345440 | static-fork | orchestrator | 8229442 | COMPLETED (7:03) | | c0000 | 29 pass, 1 fail (packaging_scan, known), 2 skip |
| UNC-4-static-head-2 | full | 7829e53ce | static-head | orchestrator | 8229494 | COMPLETED (7:16) | | c0000 | identical to static-fork check by check |
| UNC-4-units-fork-3 | pilot (93 modules, chunk 4) | fa7345440 | units-fork | orchestrator | 8229648 | COMPLETED (0:43) | | c0000 (not merged) | superseded: the list does not meet the coverage rule |
| UNC-4-units-head-4 | pilot (95 modules, chunk 4) | 7829e53ce | units-head | orchestrator | 8229683 | COMPLETED (0:38) | | c0000 (not merged) | superseded, as units-fork |
| UNC-4-acceptance-slow-5 | pilot (one chunk: the study) | 7829e53ce | acceptance-slow | orchestrator | 8229899 | COMPLETED (0:15) | | c0000 | 3/3 ran; H1-H15 pass, control rejected, L1-L2 hold |
| UNC-4-units2-fork-6 | pilot (793 modules, 20 chunks of 40) | fa7345440 | units2-fork | orchestrator | 8239184 | FAILED (6:33), SIGBUS on hpa-wn23 | | c0000 a01 | node or file-system fault, not a test failure: the 8 modules that ran all OK; 3 logs NUL-padded to 29,360,128 bytes; test_simcal_phase3_g4 starting (0-byte log); no traceback; R8's FORK pilot failed on hpa-wn23 at the same time |
| UNC-4-units2-head-7 | pilot (same list) | 7829e53ce | units2-head | orchestrator | 8239666 | COMPLETED (7:10), not trusted | | c0000 | 40/40 modules OK on hpa-wn24, a node later drained for ceph_write_problem; campaign closed as invalid |
| UNC-4-units2-fork-8 | resubmit of c0000 (attempt 2) | fa7345440 | units2-fork | rejected at approval | | | | | the failed attempt needs a reset (resets forbidden) and the chunks field was empty; replaced by the new campaign units3-fork (user A4 #14, 2026-12-08) |
| UNC-4-units2-head-9 | full c0001-c0019 | 7829e53ce | units2-head | approved, submitted | | invalid: 12 chunks FAILED, 7 cancelled by the orchestrator (user: pause, cancel, redo) | | | every chunk on hpa-wn24 (ceph_write_problem); several logs NUL-corrupted; campaign closed in the ledger as invalid |
| UNC-4-units3-fork-10 | pilot (c0000; same 793-module units2.list, 20 chunks of 40) | fa7345440 | units3-fork | orchestrator | 8240952 | COMPLETED (5:13) | | c0000 | hpa-wn23 (back in service), 313 s, 198 MB RSS; 40 logs, 0 NUL bytes, all summaries present; 39 OK, 1 failed: test_collider_angular (environment, see Full checks) |
| UNC-4-units4-head-11 | pilot (c0000; same list) | 7829e53ce | units4-head | orchestrator | 8240946 | COMPLETED (6:59) | | c0000 | hpa-wn20, 419 s, 178 MB RSS; 40 logs, 0 NUL bytes, all summaries present; same outcome as FORK module by module (39 OK, test_collider_angular failed) |
| UNC-4-units3-fork-12 | full c0001-c0019 | fa7345440 | units3-fork | orchestrator | | COMPLETED, merged (20/20 with c0000) | | c0000-c0019 | 793 modules: 786 OK, 7 failed, 0 timed out; 0 NUL bytes, all summaries present; hosts hpa-wn06 x15, hpa-wn23 x5 (none on wn21/22/24) |
| UNC-4-units4-head-13 | full c0001-c0019 | 7829e53ce | units4-head | orchestrator | 8243188 | COMPLETED, merged (20/20 with c0000) | | c0000-c0019 | 793 modules: 786 OK, 7 failed; 0 NUL bytes, all summaries present; hosts wn19 x12, wn06 x4, wn23 x3, wn20 x1 (none on wn21/22/24); 2 regressions against FORK (see Verification) |
| UNC-4-angular-fork-14 | single chunk, its own pilot (tests.examples.test_collider_angular) | fa7345440 | angular-fork | orchestrator | 8243305 | COMPLETED, merged | | c0000 | 13 tests OK (hpa-wn23) |
| UNC-4-angular-head-15 | single chunk, its own pilot (same module) | 7829e53ce | angular-head | orchestrator | 8243535 | COMPLETED, merged | | c0000 | 13 tests OK (hpa-wn23); same as FORK |
| UNC-4-static-final-16 | full (static check) | e4e754692 | static-final | approved, not submitted | | | | | superseded by step-8 round 2 (e4e754692 replaced by 1b5763f18) |
| UNC-4-units-final-17 | pilot (c0000 of 3; 109-module final.list) | e4e754692 | units-final | rejected at approval (item 7) | | | | | missing tests.skills.test_cli_contract (globs skills/*/scripts and runs the MISSING_FILE_ARGS scripts, expected_bands.py among them); replaced by units-final2 |
| UNC-4-units-final2-18 | pilot (c0000 of 3; 111-module final2.list) | e4e754692 | units-final2 | superseded, not submitted | | | | | replaced by units-final3 at 1b5763f18 |
| UNC-4-static-final3-19 | full (static check) | 1b5763f18 | static-final3 | approved, stopped before submission | | | | | superseded by the regression fix d373263de |
| UNC-4-units-final3-20 | pilot (c0000 of 3; 113-module final3.list) | 1b5763f18 | units-final3 | approved, stopped before submission | | | | | superseded by the regression fix d373263de |
| UNC-4-static-final4-21 | full (static check) | d373263de | static-final4 | orchestrator | 8244513 | COMPLETED (7:04), merged | | c0000 | 29 pass, 1 fail (packaging_scan, known), 2 skip; identical to static-head and static-fork check by check |
| UNC-4-units-final4-22 | pilot (c0000 of 3; final3.list) | d373263de | units-final4 | rejected at approval (item 7) | | | | | missing the whole-folder contract loaders (contracts/design.py Registry users, recipe_semantics runners) that reach the regenerated expected_bands.json |
| UNC-4-units-final5-23 | pilot (c0000 of 5; 165-module final5.list) | d373263de | units-final5 | orchestrator | 8244983 | COMPLETED (9:13), collected | | c0000 | 33 modules on hpa-wn23, 553 s, 382 MB RSS; 0 NUL bytes, all summaries; identical to units4-head module by module, and to units3-fork except test_expected_bands_acceptance (absent at FORK) |
| UNC-4-units-final5-24 | full c0001-c0004 | d373263de | units-final5 | orchestrator | 8245138 | COMPLETED (7:04-10:10), collected | | c0001-c0004 | same config hash d3141bca and bundle 7c9ddb40 as the pilot; all on hpa-wn23, 424-610 s, at most 214 MB RSS; 0 NUL bytes, all summaries; merged 165 modules, 162 OK, 3 failed (2 predate UNC-4, `test_multiple_testing` flaky, see Open issues) |
| UNC-4-valreaders-final-25 | pilot (single chunk; 51-module valreaders.list, step 10) | d06a798e4 | valreaders-final | orchestrator | 8245303 | COMPLETED (9:07), merged | | c0000 | config 954affe0, bundle 481c7e60; hpa-wn23; 0 NUL bytes, all summaries; 50 OK, 1 failed (test_batch_privacy, failures=1, as at FORK); every module matches units3-fork and units-final5 |
| UNC-4-static-final5-26 | full (static check, step 10) | d06a798e4 | static-final5 | orchestrator | 8245331 | COMPLETED (7:15), merged | | c0000 | config 47f953fb, bundle d4d00d76; 29 pass, 1 fail (packaging_scan, known), 2 skip; identical to static-final4 and static-fork check by check |

## Open issues
- Pre-existing defect, outside UNC-4 (found by units-final5 c0004): `Properties.test_adjusted_bounds_and_nesting`
  in `tests/skills/hep_statistics/test_multiple_testing.py` drew p = [0.25] at level 0.25. With m = 1,
  `core/stats/multiplicity.sidak_level` returns 0.24999999999999997, so Sidak does not reject p = 0.25 while
  Bonferroni does, and the nesting assertion fails. The code is unchanged since FORK and gives the same output at
  FORK. The test is not derandomized, so the failure depends on the draw. Hypothesis may have saved the example in
  its database under the job's temporary directory (shared state, not changed here). Not fixed in UNC-4; for the
  owner of `core/stats/multiplicity.py`. The orchestrator reports that FIX-G4-DIGESTS hit the same case (Sidak at
  p = level = 0.25), where it is recorded as a pre-existing defect and a follow-up for the TST-2 area.
- `[Proposal]` thresholds: asymptotic-band-counts 10, toys-in-lower-band 10, punzi-background 1,
  gaussian-constraint-width 0.5 (as profile-cls).
- Merge notes for the orchestrator: `docs/capability-matrix.md` (capability row after UNC-1's; applicability rows at
  the table end), `docs/capability-map.json` (`fits-and-limits` items), `tests/skills/test_cli_robustness.py`
  (`MISSING_FILE_ARGS` line after sensitivity_and_gof), `skill-scripts.md` (line before the last bullet),
  `applicability.md` (paragraph after UNC-1's), `core/stats/applicability_table.json` (regenerate after merging).
