# SEL-4 Statistics of cut optimization

- Spec: Part B §6.6 SEL-4 (A5.2 row 3.2, P1; dependencies R6b, R10b, INF-2, UNC-4, all merged; coordination
  `core/blinding` (hep-computing), pre-approved Q2)
- Branch / FORK: hepstats/sel-4 / 36fc8afc66af203268240c57014c9d06af26c0ae (hepstats/integration after R3a)
- Status: in progress (steps 2-7)

## Current state check
- Search commands (worktree at FORK): `rg -n -i 's/sqrt\(b\)|s/√b|s_over_sqrt|sqrt\(s ?\+ ?b\)|punzi|cut.optimi|optimization.bias|held.out|k.fold|plateau' --type py -g '!docs/dev/**' -g '!tests/**'`;
  `git grep -n optimization-biased`; `rg -n -i 'working.point|figure.of.merit' --type py skills`; `grep -n` of
  `global_significance.py`, `expected_bands.py`, `sensitivity_and_gof.py`, `core/blinding/*.py`, `contracts/cutflow.py`,
  `core/stats/applicability.py`, `contracts/validate.py` (`_label_evidenced`, `gate.optimization_biased`).
- Existing implementations found:
  - Rules: hep-measurement `references/analysis-design.md:50` "Selection optimization without bias" (s/sqrt(s+b),
    Asimov Z, Punzi, optimize on samples not measured, cross-fitting/k-fold, fix the outcome). As the spec says.
  - Full-procedure calibration: `skills/hep-statistics/scripts/global_significance.py:1-24` (choice among selection
    variants inside every toy; binomial thinning keeps nested variants correlated). As the spec says.
  - Figures of merit: `sensitivity_and_gof.py:111` `z_asimov` (eq. 97 and the Cowan 2012 Poisson-auxiliary form);
    `expected_bands.py:558` `punzi_fom`, `:207` `exact_band` (median expected CLs limit, known b), and
    `core/stats/poisson_diagnostics.py:418` `cls_limit` (with sigma_b). No cutflow-specific FOM or optimization tool
    anywhere; the "held-out"/"k-fold" hits are hep-ml training splits (`train_bdt.py`, `check_surrogate_domain.py`,
    `domain_shift_report.py`), not cut evaluation. As the spec says ("partial").
  - Label: R6b already registered `optimization-biased` (`contracts/vocab/core.json:54`, `core/status.py:50`,
    sticky in `STICKY_STATUSES`, gate rule `gate.optimization_biased` at `contracts/validate.py:3063`, dropped only
    with a ledger item `optimization-bias` with an `evidence_ref`, `_label_evidenced` at `:232`;
    `core/stats/applicability.py` accepts `--applicability` evidence `{"for": "optimization-bias"}`). Nothing produced
    the label yet (R6a-design §6: "Set by SEL-4 tools"), and `result_artifact.py build` carried only
    `component_label`, not this label.
  - Blinding: `core/blinding/blinding.py` (masks, seal, scans, `load_project_blinding`), `transforms.py`, `residual.py`;
    no check of which samples an optimization read.
  - Inputs: `cutflow/1` (R10b) `contracts/cutflow.py read_cutflow` (view with `entry`, `totals`; masked entries with
    reason `blinded`; event tables with predicate or cumulative flags, `weight_column`, `step_weight_columns`,
    `key_columns`); sample kinds data/mc/published and `process_role` signal/background/other.
- Differences from the spec's "Current state": none in substance. Repository facts that shape the design:
  `contracts/tool_contract.py` allows `route_to` only to another operation of the same contract and no route cycle,
  so the s/sqrt(b) route needs its own operation; the gate needs the evidence of `optimization-bias` to be a
  validating artifact (`_gate_ledger`, strict validation), so the evidence is the holdout or calibrate output written by
  `result_artifact.py`.

## Scope
As specified, with one placement deviation (coordination, not a change of content), as SEL-3 recorded:
- **Own script instead of the `optimize` subcommand of `cutflow_stats.py`.** SEL-2 creates `cutflow_stats.py`, its
  contract and `references/cutflow-statistics.md` in parallel from the same FORK; a second creation is an add/add
  conflict (A4 #9). SEL-4 ships `skills/hep-statistics/scripts/cutflow_optimize.py` (tool contract
  `cutflow_optimize.json`), and its command reference is a new section of `core-stats-commands.md`. Follow-up after
  integration (orchestrator): an `optimize` dispatch in `cutflow_stats.py` and a link from `cutflow-statistics.md`, if
  wanted. Recorded as a deviation from the spec's file layout (A6.1 #1).
- `core/blinding`: one new advisory module `core/blinding/optimization.py` (pre-approved Q2 outline "core/blinding
  (SEL-4)"); no change to existing blinding code.
- `result_artifact.py`: one additive line carrying the label (Q6: additive output change, CHANGELOG entry).
- hep-measurement `analysis-design.md`: one appended paragraph with a link (Q4).
- No contract schema or version change; no SKILL.md or core-stats-guide.md edit (quick load unchanged).

## Design
Files:
- `skills/hep-statistics/scripts/cutflow_optimize.py` (NumPy, lazy; `--help` without it). Candidates are steps of a
  `cutflow/1` document (`--candidates`, scan order); signal and background samples by `process_role` (mc) or
  `--signal`/`--background`; `--data-sample` adds data counts as a data-driven background.
  - `scan`: s, b (sum of `sumw`, MC variance sum of `sumw2`) per candidate; s/sqrt(b), s/sqrt(s+b), Z_A
    (`sensitivity_and_gof.z_asimov`, `--sigma-b-rel` gives sigma_b = rel b), Punzi (`expected_bands.punzi_fom`, eps =
    s / s at `--efficiency-denominator`, default root), median expected CLs limit on mu (`expected_bands.exact_band`
    median / s for known b; `poisson_diagnostics.cls_limit` with sigma_b; null with a reason above b = 200); MC errors by
    the delta method (central differences). Choice by `--fom` (default asimov-z), `--smooth W` running mean,
    plateau within `--plateau` (default 0.95), `--choose best|plateau`. Two or more candidates (or
    `--optimized-elsewhere`): `optimization_label: optimization-biased` unless an `optimization-bias` evidence item is
    attached.
  - `scan-s-over-sqrt-b`: choice by s/sqrt(b); routes in-process to `scan` with asimov-z.
  - `holdout`: folds = sha256(split_seed, event key)[:8] mod K; for each evaluated fold j, the choice on the other
    folds (yields x K/(K-1)) evaluated on fold j (x K). `--single-split` evaluates fold 0 only. Mean over folds;
    same-sample value beside.
  - `calibrate`: Poisson(1) bootstrap of the event tables (PCG64(seed)), the choice repeated per replicate; bias of
    Q = mean of Q_r(c_r) - Q(c_r) for the FOM, s and b, subtracted from the same-sample value; choice counts and the
    16/50/84% quantiles of the chosen index (location of the optimum).
  - Blinding: `core/blinding/optimization.py check_optimization_inputs(samples, blinded_steps, policy)`: data read in a
    step masked as blinded in any data sample (and below it) or listed in `--project`'s blinding block -> fail -> the
    tool's run status `refused`, exit 1 (advisory check honoured; not an applicability condition, §3.5); data without
    any policy information -> incomplete -> ledger warning.
- `contracts/tool_contracts/cutflow_optimize.json` (1.2.0): operations `scan`, `scan-s-over-sqrt-b`, `holdout`,
  `calibrate`; `core/stats/applicability_table.json` regenerated (`tools/build_applicability_table.py`).
- `skills/hep-statistics/scripts/result_artifact.py`: carries `optimization_label` as the artifact label.

Applicability conditions (all thresholds `[Proposal]`, overridable):

| Operation | Condition | Check | on_fail |
|---|---|---|---|
| scan, scan-s-over-sqrt-b | `optimization-samples` | only simulation, or data judged control-region | warn |
| scan, scan-s-over-sqrt-b | `fom-mc-precision` | relative MC error of the FOM at the choice <= 0.1 | warn |
| scan, scan-s-over-sqrt-b | `background-mc-events` | Kish effective background MC events at the choice >= 10 | warn |
| scan, scan-s-over-sqrt-b | `optimization-bias-calibrated` | evidence attached (only when a choice was made) | warn (+ label) |
| scan-s-over-sqrt-b | `s-over-sqrt-b-background` | min b over candidates >= 10 | route to scan |
| scan-s-over-sqrt-b | `s-over-sqrt-b-signal-fraction` | max s/b over candidates <= 0.1 | route to scan |
| holdout | `optimization-samples`, `fold-background-mc-events` (>= 10) | | warn |
| calibrate | `optimization-samples`, `bootstrap-replicates` (>= 1000), `replicates-defined` (undefined fraction <= 0) | | warn |

Shared conditions: none apply (reasons in the contract: no p-value, no model ensemble, no interval).
Ledger items: the conditions above; `optimization-bias` (user evidence with `evidence_ref`) lifts the label.

Test plan (§7.1): oracles (closed forms, UNC-4 backends, hand-computed folds), coverage of the acceptance (study
below; a small non-claiming toy check in the fast tier), negative benchmarks (rejected, refused, incomplete), label
and ledger propagation (`result_artifact.build` then `publication_gate`, sticky `status.not_propagated`, evidence
lifting the label, wrong hash fails); metamorphic (candidate order, luminosity scaling) and property tests (FOM
orderings, fold partition), in the package's own module (P1; T1 integrated; no §7.3 transformation key covers cut
choice, so no case module is registered in `tests/core/metamorphic.py`).

Acceptance and tiers (A9.6): the s/sqrt(b) overstatement is a committed fast test. "Bias of same-sample optimization
measured in toys, held-out has no bias" is the pre-registered study
`docs/dev/hep-statistics-plan/studies/SEL-4/optimization_bias.prereg.json` (4000 toys, seed 202647000, one chunk of
about 60 s from the login micro-benchmark: 50 toys in 0.73 s with seed 999, timing only): R1 agreement rule on the
relative differences of the held-out (K = 2) and K-fold (K = 5) signal efficiency and background yield against the
exact truth (m = 4, power tolerance 0.02 relative, beta = 0.2 — both rules of Part B R2, applied unchanged); same-sample
biases and every Z_A difference reported (Z_A keeps a plug-in bias of about +0.46% even at a fixed cut, so it is not
tested). Campaign: MODE=study, ITEMS=4000, CHUNK=4000, SEED=202647000, S6 pilot resources (its own pilot).

## Verification
- Baseline: (static campaign at FORK, see Batch runs)
- Tests: `tests/skills/hep_statistics/test_cutflow_optimize.py` (login node, lrun): Oracles, Operations,
  NegativeBenchmarks, LabelAndLedgerPropagation, MetamorphicAndProperties, BlindingCheck: 30 tests OK in 7.0 s.
- Full checks: (pending)

## Independent review

## Step 0 default tools

## Test timings and optional modules
- `tests.skills.hep_statistics.test_cutflow_optimize`: (measured below). No pyhf or ROOT.

## Deferred metamorphic tests
None (added in the package's own test module).

## Batch runs

## Open issues
- Shared files appended to (parallel SEL-2, SEL-3, SEL-6 from the same FORK): `CHANGELOG.md`, `VALIDATION.md`,
  `docs/capability-matrix.md`, `docs/capability-map.json` (items of `fits-and-limits`), `docs/capability-map.md`,
  `core/stats/applicability_table.json` (generated; regenerate after merge), `docs/reference-inventory.*`,
  `tools/skill_scripts.json` (generated), `skills/hep-statistics/README.md`, `references/core-stats-commands.md`
  (section 25), `references/skill-scripts.md` (line before `two_sample.py`), `references/applicability.md` (after the
  expected_bands paragraph), `tests/skills/test_cli_robustness.py` (after `two_sample.py`),
  `tests/contracts/test_reconstruction_old_recipes.py` (after the R10b line), `core/OWNERS.json`,
  `skills/hep-statistics/scripts/result_artifact.py` (one line plus docstring sentence),
  hep-measurement `references/analysis-design.md` (one paragraph).
- Spec file-layout deviation (own script, see Scope): for the orchestrator.
