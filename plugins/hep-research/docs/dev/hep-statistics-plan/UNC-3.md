# UNC-3 Uncertainty breakdown and reporting

- Spec: Part B §6.5 UNC-3 (A5.2 row 3.1, P1, depends on R1b and R6b); §3.5-§3.6, §7.1-§7.3, A9.6
- Branch / FORK: hepstats/unc-3 / 42a3692ec
- Status: in progress (stopped at a safe point on the coordinator's request, 2026-12-10)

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
  card's builtin NLL and SciPy. Needs the user's agreement as a spec deviation (Open issues 1).

## Scope
(a) As specified: new skill script `skills/hep-statistics/scripts/uncertainty_breakdown.py` (subcommands `impacts`,
`breakdown`) on any model-spec model; tool contract `contracts/tool_contracts/uncertainty_breakdown.json` (1.2.0) with
applicability blocks; guidance appended to "Post-fit nuisance diagnostics" in `nuisance-modeling.md`. No change to the
pyhf adapter, no schema/version change, no SKILL.md or core-stats-guide.md edit.

## Design
- `impacts`: global fit; inverse finite-difference Hessian; per free nuisance pre-fit (where a width is known) and
  post-fit impacts by refit, up/down separate, signs kept; linear Hessian approximation beside, labeled, never ranked;
  ranking by max |post-fit|; pull-plot data. Pre-fit centres/widths from a builtin card (Gaussian/log-normal: aux, 1;
  Poisson: aux, width) or `--prefit FILE`.
- `breakdown`: `--groups` (disjoint free nuisances), `--sigma-method hessian|profile` (profile: up/down separate),
  freeze-one and sequential (both orders) at post-fit theta_hat, `--stat-definition frozen-at-postfit|stat-only-fit`,
  `--stat-free`; total systematic; closure reported, never adjusted (negative squared difference -> null + warning);
  `artifact_uncertainty_breakdown` in the ext_statistical_result shape.
- Applicability conditions (to write into the contract): impacts: fit-converged (fail), boundary-minimum (fail,
  summary), regular-mle (warn), hessian-pd (refuse), prefit-widths-declared (warn), shift-inside-bounds (warn),
  refits-converged (fail). breakdown: fit-converged, boundary-minimum, regular-mle, hessian-pd (hessian method),
  groups-cover-nuisances (warn), breakdown-closure (warn, computed closure deviation <= 0.05 [Proposal], overridable),
  quadrature-difference-nonnegative (warn), profile-bracketed (fail, profile method), refits-converged (fail).
  Shared: davies, ensemble-consistency, flip-flopping all applies false (with reasons).
- Test plan (§7.1): oracle = quadratic NLL via `ms.from_callable` (analytic C = H^-1, conditional variances, impacts
  C_mu,k/C_k,k) plus the fake-pyhf agreement; non-additive example (correlated nuisances) as a test; negative
  benchmarks (bad groups, overlap, POI in group, unknown --prefit names, stat-only-fit without centres); ledger/label
  propagation incl. result_artifact copy; property test (freeze-one component <= total; sequential telescopes) and a
  metamorphic test (data/cov scaling or reparametrization). Coverage: a pre-registered study under existing rules only
  (CMB-2 coverage pattern of §7.1: total-width coverage under conditional-fluctuated-aux and stat-only coverage with
  nuisances at nominal), seeds checked disjoint from all studies/**/*.prereg.json on integration and hepstats/*.

## Verification
- Baseline: not yet run (static-fork/units-fork campaigns not prepared).
- Tests: none yet.
- Full checks: not yet.

## Independent review

## Step 0 default tools

## Test timings and optional modules

## Deferred metamorphic tests
None planned (T1 integrated; UNC-3 adds its own).

## Batch runs
None requested.

## Open issues
1. Spec deviation to ask (A6.1 item 1 / A4 #6): real-pyhf agreement cannot be run here (pyhf absent, installs
   forbidden); proposed substitute as in Current state check.

## Resume
- Done: steps 1, 3-5 (above); first draft of `skills/hep-statistics/scripts/uncertainty_breakdown.py` committed
  UNTESTED (never executed, not even `--help`).
- Uncommitted: nothing.
- Known cleanups in the draft: replace the `PREFIT_SOURCE` id() dict hack (run() already sets `prefit_source`; drop the
  line in impacts()); fix the bound test in impacts() (`not eng.prob.lower[i] is None and ...` -> explicit
  `lo is not None and val < lo or hi is not None and val > hi`).
- Next steps: (1) write `contracts/tool_contracts/uncertainty_breakdown.json` (clone expected_bands.json layout,
  conditions above), run `tools/build_applicability_table.py`; (2) tests `tests/skills/hep_statistics/
  test_uncertainty_breakdown.py` (+ pyhf-gated/fake-pyhf agreement); (3) registries per UNC-4's file list
  (test_cli_robustness MISSING_FILE_ARGS, LATER_CONTRACTS in test_reconstruction_old_recipes, skill-scripts.md,
  README count forty-nine -> fifty, capability-matrix row naming `uncertainty_breakdown.json` + applicability rows,
  capability-map items UNC-3 + `capability_map.py --write`, skill_scripts.py, insert_interpreter_guard.py,
  reference_inventory.py, CHANGELOG, nuisance-modeling.md append); (4) prereg + study script, seeds disjoint;
  (5) block 5 campaigns static-fork/static-head/units (whole tests/ tree, as UNC-4) + study pilot, add_exclude_wn10.sh,
  return WAITING_JOBS.
