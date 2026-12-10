# UNC-3 Uncertainty breakdown and reporting

- Spec: Part B §6.5 UNC-3 (A5.2 row 3.1, P1, depends on R1b and R6b); §3.5-§3.6, §7.1-§7.3, A9.6
- Branch / FORK: hepstats/unc-3 / 42a3692ec
- Status: steps 1-9 done; ready for integration (code commit 374e7b622; review r2 ACCEPT-CONDITIONAL, conditions met)

## Current state check
- Search commands: `grep -rn -il 'uncertainty_breakdown|uncertainty.breakdown'` over the plugin; read
  `adapters/pyhf-combine/assets/pyhf_nuisance_diagnostics.py`, `core/stats/model_spec.py`, `core/stats/intervals.py`,
  `core/stats/applicability.py`, `contracts/tool_contracts/{intervals,expected_bands}.json`,
  `skills/hep-statistics/references/nuisance-modeling.md` "Post-fit nuisance diagnostics" (line 199).
- Existing implementations found:
  - `pyhf_nuisance_diagnostics.py` (313 lines): pulls, constraints, pre/post-fit impacts by refit, ranking, freeze-one
    and sequential breakdown (both orders), closure; it clips negative squared differences to 0
    (`max(sigma_total**2 - s**2, 0.0)`), which UNC-3's tool does not do.
  - `ext_statistical_result.json` `uncertainty_breakdown` (method group-freeze/impacts/other, order, groups, closure).
  - `core/stats/intervals.py`: `Problem`, `_bounded_fit`, `_hessian`, `_crossing`, `load_model` reusable on any model-spec.
- Differences from the spec's "Current state": none in substance. Environment: pyhf is NOT installed in the S3 interpreter
  (`ModuleNotFoundError`, 2026-12-10); NumPy 2.4.6 and SciPy 1.17.1 are. The acceptance "agreement with the pyhf
  version on the same model" cannot run real pyhf here (same situation as INF-1, user decision 2026-12-08 option (b):
  no installs). Planned: a pyhf-gated test (card -> `model_card.to_pyhf` -> pyhf_nuisance_diagnostics vs this tool),
  plus an always-run test driving `pyhf_nuisance_diagnostics.diagnostics()` through a fake `pyhf` shim backed by the
  card's builtin NLL and SciPy. Agreed by the user as a spec deviation on 2026-12-10 (Open issues 1).

## Scope
(a) As specified: new skill script `skills/hep-statistics/scripts/uncertainty_breakdown.py` (subcommands `impacts`,
`breakdown`) on any model-spec model; tool contract `contracts/tool_contracts/uncertainty_breakdown.json` (1.2.0) with
applicability blocks; guidance appended to "Post-fit nuisance diagnostics" in `nuisance-modeling.md`. Additive:
`result_artifact.py` copies `artifact_uncertainty_breakdown` into `extension.uncertainty_breakdown` (Q6 pre-approved:
additive output with a CHANGELOG entry; artifacts from other tools unchanged). No change to the pyhf adapter, no
schema/version change, no SKILL.md or core-stats-guide.md edit (the script is listed in `skill-scripts.md`, which
holds the Skill scripts list since GUIDE-SPLIT, as UNC-4 did).

## Design
- `impacts`: global fit; inverse finite-difference Hessian (`intervals._hessian`); per free nuisance pre-fit (where a
  width is known) and post-fit impacts by refit, up/down separate, signs kept; a shift outside the bounds gives null
  (`outside-bounds`), never a clipped shift; linear Hessian approximation `+-sigma C_mu,k / C_k,k` beside, labeled,
  never ranked; ranking by max |post-fit|; pull-plot data. Pre-fit centres/widths from a builtin card
  (Gaussian/log-normal: aux, 1; Poisson: aux, width, flagged) or `--prefit FILE` (overrides; sigma null =
  unconstrained).
- `breakdown`: `--groups` (non-empty disjoint sets of free nuisances; POI never), `--sigma-method hessian|profile`
  (profile: Delta(-ln L) = 1/2 crossings, up/down separate), freeze-one and sequential (both orders) at post-fit
  theta_hat, `--stat-definition frozen-at-postfit|stat-only-fit` (nominal centres from the card or `--prefit`; checked
  before any fit), `--stat-free` (not allowed inside a group: its share would be counted twice); total systematic;
  closure reported, never adjusted (negative squared difference -> null + raw value + warning; a value within 1e-9
  sigma_total^2 below 0 is 0 with a note); `artifact_uncertainty_breakdown` in the ext_statistical_result shape
  (method group-freeze, order, groups[name,...], closure{}), validated by `contracts/validate.py` in a test.
- Applicability (contract, method ids `refit-impacts` and `group-freeze-breakdown`; thresholds [Proposal]):
  - impacts: fit-converged (fail), boundary-minimum (fail, summary; boundary_not_a_minimum fails it first, as
    intervals.py; a failure for another reason is fit-converged's only), regular-mle (warn), hessian-pd (refuse),
    prefit-widths-declared (warn), shift-inside-bounds (warn), refits-interior (warn; review r1 B1), refits-converged
    (fail).
  - breakdown: fit-converged, boundary-minimum, regular-mle (warn), hessian-pd (refuse; hessian method only),
    groups-cover-nuisances (warn), breakdown-closure (warn; computed |sqrt(sum sq)/sigma_total - 1| <= 0.05,
    overridable), quadrature-difference-nonnegative (warn), profile-bracketed (fail; profile method), refits-interior
    (warn), refits-converged (fail).
  - refits-interior (review r1 B1): a refit (impact shift, or the statistics-only fit) that ends with a parameter on a
    bound that was interior in the global fit is cut off by the bound; the impact (or the statistical width) is null,
    refit status `at-bound`, the cut-off value kept beside it (`impacts_cut_at_bound`, `statistical.cut_at_bound`),
    never ranked. Pre-fit width of a Poisson constraint Poisson(tau a | tau f): w sqrt(a), the curvature width at f = a
    (review r1 N3; none for a <= 0).
  - Shared: davies, ensemble-consistency, flip-flopping applies false (reasons in the contract).
  - These are instances of the existing R6 mechanism (no new pre-registration rule).
- Ledger: every operation prints `assumption_ledger` (own items + model-spec items); `result_artifact.py` copies it.
- Files: script; contract; `core/stats/applicability_table.json` (regenerated); `result_artifact.py` (2 lines);
  `nuisance-modeling.md` (new subsection, 23,642 B, under the 24,576 B soft budget), `skill-scripts.md`,
  `applicability.md`, README (fifty-two helpers); capability matrix row + 2 applicability rows; capability map item
  UNC-3 in `fits-and-limits` (generated table regenerated); `tools/skill_scripts.json`, reference inventory;
  `test_cli_robustness.py` MISSING_FILE_ARGS; `test_reconstruction_old_recipes.py` LATER_CONTRACTS; CHANGELOG.
- Test plan (§7.1) and tiers (A9.6):
  - Fast tier `tests/skills/hep_statistics/test_uncertainty_breakdown.py` (41 tests after review r1): oracle = quadratic
    NLL via `ms.from_callable` (tolerances fixed in the module docstring before the first run: 1e-6 relative Hessian,
    1e-5 profile); non-additive example (correlated groups: difference reported equal to the analytic value,
    components not rescaled, breakdown-closure warns; override recorded; negative squared difference null, not
    clipped); builtin cards (prefit from card, Poisson flag, `--prefit`, stat-only-fit); negative benchmarks (14
    rejections); refusals/failures for every condition (hessian-pd via a patched covariance, refit failure, global fit
    failure, invalid boundary stop, valid boundary minimum + regular-mle, profile not bracketed, warnings); ledger to
    `result_artifact.py`, `validate_artifact` and `publication_gate`; Hypothesis property (random covariances:
    components in [0, total], equal to the analytic value, sequential telescopes); metamorphic (nuisance rescaling).
    Added after review r1: non-quadratic oracles (refit impacts g(+-1) = +-1 + K against linear +-1; asymmetric
    profile widths from u(mu) = mu + K mu^2, tolerance 1e-5); refits on a bound (the reviewer's reproduction) and the
    statistics-only fit on a bound; a failed fit with a parameter on a bound blames fit-converged; Poisson width
    w sqrt(aux); and `WidthCoverageStudy` (A9.6 tier 1 of the study: prereg checks, schema, determinism, partial runs
    merging, verdict on synthetic counts, the batch_campaign merged layout; seed 7). The study test lives in this
    module so that the units module list stays unchanged.
  - Agreement `tests/skills/hep_statistics/test_uncertainty_breakdown_pyhf.py` (about 3 s): stand-in pyhf module
    driving `pyhf_nuisance_diagnostics.diagnostics()` on `model_card.to_pyhf(card)`; tolerances fixed beforehand
    (1e-3 sigma_total for POI-scale, 1e-3 absolute for nuisance-scale); measured largest difference 2.3e-5
    sigma_total; the real-pyhf class skips here (5 tests).
  - Coverage: study `studies/UNC-3/width_coverage2` (§7.1 CMB-2 pattern, an existing rule; m = 2, C = 0.6827,
    delta = 0.03, N = 2400, seed 202633101, failure policy as INF-4 plus the refits-interior case). It supersedes
    `width_coverage.prereg.json` (seed 202633001), which was never requested: its disclosure said no coverage had been
    computed before it was committed, which was false (the seed-7 pilot and the toys 0-4 smoke run below computed
    coverage counts into temporary files; the counts were not read). The file stays unedited (A9.6); as in the INF-3
    precedent a new preregistration with a fresh seed base and a true disclosure replaces it (review r1 B2). UNC-3 has
    no coverage acceptance of its own (the prereg quotes the conventions sentence); the study is the coverage part of
    the §7.1 test set. Bias and pull counts are not added (review N5, optional; the design stays as preregistered).
    Micro-benchmark: 40 toys in 0.7 s (seed 7), so
    the study is one chunk at the S6 pilot resources (its own pilot). Disclosure: after the preregistration was written
    and before it was committed, a smoke test ran study toys 0-4 (two partial runs to check that the counts merge); only
    the toy and failure counts were looked at.

## Verification
- Baseline (step 2): Slurm campaigns static-fork (check, FORK 42a3692ec) and units-fork (modules, FORK); see Batch runs.
- Tests (login node, lrun, 2026-12-10): 23 targeted modules (`$HUB/.hepstats/tmp/UNC-3/local.list`: the two new
  modules, test_cli_robustness, test_cli_contract, test_reconstruction_old_recipes, test_applicability_contracts,
  test_applicability_tools, test_result_artifact, test_core_stats_guide, test_documented_output_claims,
  test_capability_map, test_check_wiring, test_doc_consistency, test_python_compat, test_skill_resources,
  test_reference_links, test_shipped_links, test_nuisance_interpolation, test_routing_tables,
  test_reference_soft_budget, test_check_ownership, test_reference_inventory, test_gate_adversarial): 250 tests OK,
  9 skipped (5 real-pyhf). After the naming fixes the two new modules again: 42 OK, 5 skipped.
- Step-7 tool checks at HEAD: `contracts/tool_contract.py` on the new contract pass; `build_applicability_table.py
  --check` not stale; `check_wiring.py --since FORK` pass; `capability_map.py --check`, `skill_scripts.py --check`,
  `insert_interpreter_guard.py --check`, `reference_inventory.py --check` pass; `check_naming.py --base BASE_COMMIT`:
  pass after the fixes of Open issues 2 (no new findings).
- After review r1 (login node, lrun): the two new modules 52 tests OK, 5 skipped (real pyhf); test_applicability_contracts,
  test_cli_robustness, test_reconstruction_old_recipes, test_doc_consistency, test_reference_inventory,
  test_reference_soft_budget, test_capability_map, test_documented_output_claims, test_result_artifact (84 OK) and
  tests.core.test_applicability_tools (36 OK); tool_contract.py pass, build_applicability_table --check not stale,
  check_wiring --since FORK pass, capability_map, skill_scripts, insert_interpreter_guard and reference_inventory
  --check pass; check_naming --base BASE_COMMIT pass (after renaming one `tmp`).
- Full checks (step 7), FORK 42a3692ec against HEAD 374e7b622 (2026-12-10):
  - static-fork2 (job 8338363, hpa-wn11) and static-head2 (job 8336046, hpa-wn14): 30 pass, 2 skip, 0 fail each; no
    check differs.
  - Units, 810 modules in 21 chunks: units-fork2 c0000 (job 8340584) plus units-fork c0001-c0020 (job 8340873), all on
    hpa-wn14, against units-head2 (jobs 8336166 and 8342030, hpa-wn14 and hpa-wn13). HEAD 810 OK; FORK 808 OK. The only
    differences are the two new modules (import errors at FORK, expected). Every other module has the same status and
    the same test count.
  - Scans: no NUL bytes, truncated logs, bad JSON or "Failed to find font" in any compared chunk. sacct NodeList and
    the drain events (`sinfo -R`, `sacctmgr show event`) checked at 15:10Z and again at 15:43Z, after the last
    2-h window (units-head2 ended 13:42Z) closed: only hpa-wn12 (08:56:33Z, the earlier fork
    runs, redone) and hpa-wn22 are drained; hpa-wn11, wn13 and wn14 are not.
- Coverage study width_coverage2 (A9.6 evidence): preregistration `studies/UNC-3/width_coverage2.prereg.json`
  (committed in 374e7b622, sha256 223cbf9b…); run commit 374e7b622; request UNC-3-width-coverage2-16, config hash
  534439ad…, bundle c94261d2…; Slurm job 8336241, partition edr1-al9_short_serial, node hpa-wn14; Python 3.13.18,
  NumPy 2.4.6, SciPy 1.17.1 (`env.lock`); merged counts (merge complete, sha256 552b60be…): 2400 toys, 0 failed, total
  covered 1614 (0.6725, binomial error 0.0096), statistical covered 1653 (0.6888, 0.0095); threshold 0.6527; verdict
  pass (`$HUB/.hepstats/UNC-3/width-coverage2.verdict.json`). Failures by outcome: none. VALIDATION HEPSTATS-UNC3.

## Independent review

## Step 0 default tools

## Test timings and optional modules
- `tests.skills.hep_statistics.test_uncertainty_breakdown`: 19-40 s on the loaded login node (lrun; the reviewer
  measured 40 s); take the units-head value for `module_timings.json`.
- `tests.skills.hep_statistics.test_uncertainty_breakdown_pyhf`: about 3 s; needs NumPy and SciPy for the stand-in
  class; its `RealPyhf` class needs pyhf (list for `tools/optional_modules.json`).

## Deferred metamorphic tests
None (T1 is integrated; UNC-3 adds its own property and metamorphic tests).

## Batch runs
Prepared 2026-12-10 with block 5 and `add_exclude_wn10.sh` (8-node exclude list); not submitted (the orchestrator
submits). The plain block-5 requests -1, -3, -5, -7, -9 are superseded. Resume file `$HUB/.hepstats/jobs/UNC-3/resume.json`.

| Request | Campaign | Mode | Commit | Chunks | Resources | Status |
|---|---|---|---|---|---|---|
| UNC-3-static-fork-2 | static-fork | check (static, 1 shard, 2 jobs) | 42a3692ec (FORK) | 1 | 8 CPU, 16 GB, 2 h | completed on hpa-wn12 (8333933): suspect under the 2-h rule, redone as static-fork2 |
| UNC-3-static-head-4 | static-head | check | e6fd3170a | 1 | 8 CPU, 16 GB, 2 h | superseded (stale commit, review r1 B1) |
| UNC-3-units-fork-6 | units-fork | modules, pilot (c0000) | 42a3692ec (FORK) | 21 x 40 (last 10), throttle 21 | 1 CPU, 2 GB, 1 h | c0000 completed on hpa-wn12 (8334179): suspect, redone as units-fork2 |
| UNC-3-units-head-8 | units-head | modules, pilot (c0000) | e6fd3170a | 21, same list | 1 CPU, 2 GB, 1 h | approval withdrawn, superseded |
| UNC-3-width-coverage-10 | width-coverage | study, pilot = whole study | e6fd3170a | 1 x 2400, seed 202633001 | 1 CPU, 2 GB, 1 h | approval withdrawn; prereg superseded (review r1 B2) |
| UNC-3-static-head2-12 | static-head2 | check | 374e7b622 | 1 | 8 CPU, 16 GB, 2 h | completed hpa-wn14 (8336046), scan clean |
| UNC-3-units-head2-14 | units-head2 | modules, pilot (c0000) | 374e7b622 | 21, same list | 1 CPU, 2 GB, 1 h | c0000 completed hpa-wn14 (8336166), scan clean |
| UNC-3-width-coverage2-16 | width-coverage2 | study, pilot = whole study | 374e7b622 | 1 x 2400, seed 202633101 | 1 CPU, 2 GB, 1 h | completed hpa-wn14 (8336241), merged complete; verdict pass; closed |
| UNC-3-static-fork2-18 | static-fork2 | check (redo of static-fork-2) | 42a3692ec (FORK) | 1, throttle 1 | 8 CPU, 16 GB, 2 h | completed hpa-wn11 (8338363), compared, closed |
| UNC-3-units-fork2-20 | units-fork2 | modules, c0000 only (redo of units-fork-6 c0000) | 42a3692ec (FORK) | 21 planned, c0000 run, throttle 1 | 1 CPU, 2 GB, 1 h | c0000 completed hpa-wn14 (8340584), compared, closed |
| UNC-3-units-fork-22 | units-fork | modules, full c0001-c0020 | 42a3692ec (FORK) | 20 | 1 CPU, 2 GB, 1 h | completed hpa-wn14 (8340873), compared, closed |
| UNC-3-units-head2-24 | units-head2 | modules, full c0001-c0020 | 374e7b622 | 20 | 1 CPU, 2 GB, 1 h | completed hpa-wn13 (8342030), compared, closed |

hpa-wn12 was drained (ceph_write_problem, 08:56:33Z) within 2 h after static-fork-2 and units-fork-6 c0000 ended there
(08:02 and 08:08), so both are suspect and are redone as new campaigns at the same commit and resources (throttle 1).
The head2 jobs ran on hpa-wn14 (not drained); their records and outputs have no NUL bytes, no truncated logs, valid
JSON and no "Failed to find font". The full requests keep the frozen configurations (same config hashes) and the 1-h
limit, which holds with the default 1800 s module timeout (estimated chunks 539-613 s; c0000 took about 6 min).
width-coverage2 is one chunk, so it is complete; no further request.

After review r1 (2026-12-10): re-frozen at 374e7b622; plain block-5 requests -11, -13, -15 superseded. units-fork-6
stays valid: the module list is unchanged (rebuilt at 374e7b622, byte-identical; the study fast test went into an
existing module).

Module list `$HUB/.hepstats/UNC-3/units.list` (same at FORK and HEAD): all 807 `tests/**/test_*.py` modules at HEAD
plus the out-of-tree `docs.dev.cr-propagation.test_workflow_check` and
`profiles.theory.cr-positron-phenomenology.tests.{test_artifacts,test_model}` (810), ordered so that chunks are balanced
by `tools/module_timings.json` (untimed 30 s; estimated 539-613 s per chunk, under 1 h). Left out: the other
profile and asset test modules outside tests/ (registered profiles, run by their own suites through
`tests/` drivers as for UNC-4, untouched by this package). At FORK the two new modules do not exist and fail to
import (expected difference).

## Open issues
1. Spec deviation (A6.1 item 1): the acceptance "agreement with the pyhf version on the same model" cannot run real
   pyhf here (pyhf absent, installs forbidden). User ruling 2026-12-10: accepted as a pyhf-gated test (skips here) plus
   an always-run test against a stand-in pyhf module, recorded as a spec deviation as for INF-1. Done:
   `test_uncertainty_breakdown_pyhf.py` (`StandIn` runs, `RealPyhf` skips). Listed for the final report.
2. `check_naming.py` (first run) reported 4 new names in the new tests (`UB`, `data`); renamed (`TOOL`, `pyhf_data`,
   `observation_vector` with `setattr` for pyhf's `Workspace.data`). Rerun result recorded under Verification.

3. Review r1 (2026-12-10, ACCEPT-CONDITIONAL): B1 fixed (refits-interior); B2 fixed (width_coverage2, see Design);
   N3, N4, N6, N9 done; C3: the matrix row now says "tested, fast tier only" until the study passes; N1 and N2 done
   (non-quadratic oracles); N5 (bias and pull counts) and N8 (SKILL.md task row) not done, optional.
4. Review r2 (2026-12-10, ACCEPT-CONDITIONAL, no blockers). C1: FORK against HEAD compared module by module with the
   scans (Verification; the FORK side is the hpa-wn12 redo). C2: width_coverage2 merged, verdict pass, recorded with
   the A9.6 fields in Verification and VALIDATION HEPSTATS-UNC3. C3: the matrix row now names the study and
   HEPSTATS-UNC3. Notes N1-N8 are cosmetic or optional and left as they are (no code change after the runs): N1 the
   impacts note for a Poisson constraint with aux <= 0 says "unconstrained"; N2 `_new_bounds` compares indices, not
   sides; N3 an exact optimum on the bound is nulled (conservative, value kept); N4 the merge-status check in `verdict`
   cannot change this study's outcome; N5 the script docstring does not name `refits-interior`; N6 the prereg's list of
   changed fields omits the bookkeeping fields; N7 the seed scan now covers 44 branches, still disjoint.

## Resume
- Done: steps 1, 3-6; code, tests, registrations, prereg and study script committed (a09d5d56e, e6fd3170a); review r1
  fixes 374e7b622; valid requests UNC-3-static-fork-2 (submitted), -units-fork-6, -static-head2-12, -units-head2-14,
  -width-coverage2-16.
- Done after collection (2026-12-10): scans and the 2-h rule, FORK-HEAD comparison, the width_coverage2 verdict
  (pass), VALIDATION HEPSTATS-UNC3, matrix row; every compared campaign closed in the ledger.
- Next: integration (orchestrator).
