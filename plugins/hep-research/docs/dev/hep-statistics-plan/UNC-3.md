# UNC-3 Uncertainty breakdown and reporting

- Spec: Part B §6.5 UNC-3 (A5.2 row 3.1, P1, depends on R1b and R6b); §3.5-§3.6, §7.1-§7.3, A9.6
- Branch / FORK: hepstats/unc-3 / 42a3692ec
- Status: in progress, waiting for Slurm jobs (steps 2-7 prepared; campaigns requested, see Batch runs)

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
    intervals.py), regular-mle (warn), hessian-pd (refuse), prefit-widths-declared (warn), shift-inside-bounds (warn),
    refits-converged (fail).
  - breakdown: fit-converged, boundary-minimum, regular-mle (warn), hessian-pd (refuse; hessian method only),
    groups-cover-nuisances (warn), breakdown-closure (warn; computed |sqrt(sum sq)/sigma_total - 1| <= 0.05,
    overridable), quadrature-difference-nonnegative (warn), profile-bracketed (fail; profile method), refits-converged
    (fail).
  - Shared: davies, ensemble-consistency, flip-flopping applies false (reasons in the contract).
  - These are instances of the existing R6 mechanism (no new pre-registration rule).
- Ledger: every operation prints `assumption_ledger` (own items + model-spec items); `result_artifact.py` copies it.
- Files: script; contract; `core/stats/applicability_table.json` (regenerated); `result_artifact.py` (2 lines);
  `nuisance-modeling.md` (new subsection, 23,642 B, under the 24,576 B soft budget), `skill-scripts.md`,
  `applicability.md`, README (fifty-two helpers); capability matrix row + 2 applicability rows; capability map item
  UNC-3 in `fits-and-limits` (generated table regenerated); `tools/skill_scripts.json`, reference inventory;
  `test_cli_robustness.py` MISSING_FILE_ARGS; `test_reconstruction_old_recipes.py` LATER_CONTRACTS; CHANGELOG.
- Test plan (§7.1) and tiers (A9.6):
  - Fast tier `tests/skills/hep_statistics/test_uncertainty_breakdown.py` (31 tests, about 10 s): oracle = quadratic
    NLL via `ms.from_callable` (tolerances fixed in the module docstring before the first run: 1e-6 relative Hessian,
    1e-5 profile); non-additive example (correlated groups: difference reported equal to the analytic value,
    components not rescaled, breakdown-closure warns; override recorded; negative squared difference null, not
    clipped); builtin cards (prefit from card, Poisson flag, `--prefit`, stat-only-fit); negative benchmarks (14
    rejections); refusals/failures for every condition (hessian-pd via a patched covariance, refit failure, global fit
    failure, invalid boundary stop, valid boundary minimum + regular-mle, profile not bracketed, warnings); ledger to
    `result_artifact.py`, `validate_artifact` and `publication_gate`; Hypothesis property (random covariances:
    components in [0, total], equal to the analytic value, sequential telescopes); metamorphic (nuisance rescaling).
  - Agreement `tests/skills/hep_statistics/test_uncertainty_breakdown_pyhf.py` (about 3 s): stand-in pyhf module
    driving `pyhf_nuisance_diagnostics.diagnostics()` on `model_card.to_pyhf(card)`; tolerances fixed beforehand
    (1e-3 sigma_total for POI-scale, 1e-3 absolute for nuisance-scale); measured largest difference 2.3e-5
    sigma_total; the real-pyhf class skips here (5 tests).
  - Coverage: study `studies/UNC-3/width_coverage` (§7.1 CMB-2 pattern, an existing rule; m = 2, C = 0.6827,
    delta = 0.03, N = 2400, seed 202633001, failure policy as INF-4). Micro-benchmark: 40 toys in 0.7 s (seed 7), so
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
- Full checks (step 7): static-head and units-head campaigns at HEAD; comparison with FORK after they are merged.

## Independent review

## Step 0 default tools

## Test timings and optional modules
- `tests.skills.hep_statistics.test_uncertainty_breakdown`: about 10 s (login node, lrun).
- `tests.skills.hep_statistics.test_uncertainty_breakdown_pyhf`: about 3 s; needs NumPy and SciPy for the stand-in
  class; its `RealPyhf` class needs pyhf (list for `tools/optional_modules.json`).

## Deferred metamorphic tests
None (T1 is integrated; UNC-3 adds its own property and metamorphic tests).

## Batch runs
Prepared 2026-12-10 with block 5 and `add_exclude_wn10.sh` (8-node exclude list); not submitted (the orchestrator
submits). The plain block-5 requests -1, -3, -5, -7, -9 are superseded. Resume file `$HUB/.hepstats/jobs/UNC-3/resume.json`.

| Request | Campaign | Mode | Commit | Chunks | Resources | Status |
|---|---|---|---|---|---|---|
| UNC-3-static-fork-2 | static-fork | check (static, 1 shard, 2 jobs) | 42a3692ec (FORK) | 1 | 8 CPU, 16 GB, 2 h | requested |
| UNC-3-static-head-4 | static-head | check | e6fd3170a | 1 | 8 CPU, 16 GB, 2 h | requested |
| UNC-3-units-fork-6 | units-fork | modules, pilot (c0000) | 42a3692ec (FORK) | 21 x 40 (last 10), throttle 21 | 1 CPU, 2 GB, 1 h | requested |
| UNC-3-units-head-8 | units-head | modules, pilot (c0000) | e6fd3170a | 21, same list | 1 CPU, 2 GB, 1 h | requested |
| UNC-3-width-coverage-10 | width-coverage | study, pilot = whole study | e6fd3170a | 1 x 2400, seed 202633001 | 1 CPU, 2 GB, 1 h | requested |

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

## Resume
- Done: steps 1, 3-6; code, tests, registrations, prereg and study script committed (a09d5d56e, e6fd3170a); campaigns
  prepared, requests UNC-3-static-fork-2, -static-head-4, -units-fork-6, -units-head-8, -width-coverage-10.
- Next: after block 7 merges the campaigns: compare static-fork/static-head and units-fork/units-head module by
  module; run `width_coverage.py verdict` on the merged study; record verdict in Verification and VALIDATION (step 9
  after review); then DONE_READY.
