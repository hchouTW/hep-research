# SEL-2 Cutflow efficiencies and their uncertainties

- Spec: Part B §6.6 SEL-2 (`cutflow_stats.py efficiency`); shared format §3.4 / R10 (`cutflow/1`, R10a design §7)
- Branch / FORK: hepstats/sel-2 / 36fc8afc66af203268240c57014c9d06af26c0ae (hepstats/integration after R3a)
- Status: in progress

## Current state check
- Search commands: `rg -n -i 'cumulative efficienc|conditional efficienc|cutflow.*(uncert|covarian)' -g '*.py' -g '*.md'`
  over skills, core, adapters, examples, contracts; `rg -l 'Report\('` in `adapters/root-uproot`; `grep -rn 'SEL-2\|cutflow_stats'`
  (tests, CHANGELOG, VALIDATION); the R10b, SEL-1 and INF-2 records.
- Existing implementations found:
  - `contracts/cutflow.py` (R10b): validator and reader of `cutflow/1` (CF-01 to CF-15), `read_cutflow(document, base_dir)
    -> (report, view)`, `CutflowView.entry/totals`, derived `covariance_inputs` (aggregate, weight-products, events,
    insufficient). No efficiencies (R10a §8: "point efficiencies without uncertainties are exactly the gap SEL-2 fills").
  - `skills/hep-measurement/scripts/make_yield_table.py --cutflow`: yields only; `--totals` adds in quadrature and says it
    assumes independent samples.
  - `adapters/root-uproot/assets/rdf_cutflow_analysis.cpp`, `pyroot_rdf_cutflow_analysis.py`: RDataFrame `Report()`,
    point efficiencies only. `examples/end-to-end-sample/run.py`: `cutflow.csv` (sumw, sumw2), no efficiencies.
  - `skills/hep-statistics/scripts/efficiency.py` (SEL-1): single-proportion intervals (`interval_of`, `one_sided`,
    `wilson_score`), weighted ESS and bootstrap for one efficiency; reused here (loaded by file path).
  - `core/stats/resample.py` (INF-2): `percentile_interval` (type-7 quantiles); reused by `efficiency-bootstrap`.
  - Pending hooks waiting for SEL-2: `tests/core/test_properties.py` `CutflowProperties.test_efficiencies_after_a_zero_count_wait_for_sel2`
    (fails once `cutflow_stats.py` exists), `Pending("adjacent-cut-swap", "SEL-2 / SEL-3 (statistical part)")` in
    `tests/core/metamorphic_cases_r10b.py` and `metamorphic_cases_t1.py`.
  - `skills/hep-statistics/SKILL.md:48` Step 0 row "Cutflow design, yields, step efficiencies | no tool here yet: hep-measurement ...".
- Differences from the spec's "Current state": none in substance. The spec's "routes to the bootstrap" for a weight change
  without C_ab is impossible without event weights (R10a Q14, user-confirmed): SEL-2 returns `incomplete` there.

## Scope
(a) as specified, with these placement decisions:
- `cutflow_stats.py` is a skill script (`skills/hep-statistics/scripts/`), not a `core/stats` module: it imports
  `contracts.cutflow` (R10a Q2: core may not import contracts). SEL-2 adds the subcommand `efficiency` and its two route
  targets `efficiency-toys` and `efficiency-bootstrap` (route targets must be operations of the same contract, and
  each operation of a contract with subcommands is a subcommand).
- One sample per run (`--sample`; required when the document has several data or mc samples): one assumption ledger
  per sample. Published samples are refused (SEL-6).
- The shared reference `references/cutflow-statistics.md` is created here (SEL-3 to SEL-6 append to it), reachable from
  the `core-stats-commands.md` hub (R6b D8 pattern; SKILL.md untouched).
- Not in scope: re-pointing the SKILL.md Step 0 row "step efficiencies" to the new tool (edits an existing SKILL.md
  line; orchestrator/T2), SEL-3 to SEL-6.

## Design
(being written; see the tool docstring `skills/hep-statistics/scripts/cutflow_stats.py` and the contract
`contracts/tool_contracts/cutflow_stats.json`)

Studies (A9.6; `docs/dev/hep-statistics-plan/studies/SEL-2/`, preregistrations committed before any run):
- `exact_coverage.prereg.json`: first acceptance clause, exact summation (fast tier, committed test).
- `covariance_toys.prereg.json` + `covariance_toys.py`: cumulative covariance (unit weights, R1 agreement rule, power
  tolerance 0.02) and weighted delta-method covariance with and without a weight change (R1 approximation rule,
  tau 0.05 `[Proposal]`, spec negative control); 4 settings x 500000 toys, m = 24, seeds 202645001-202645004, verdict
  bootstrap seed 202645900; timing pilot on development seeds 11-14 only (434 us per item for all four settings).

## Verification
- Baseline: (pending: static and targeted-modules campaigns at FORK)
- Tests: (pending)
- Full checks: (pending)

## Independent review

## Test timings and optional modules

## Deferred metamorphic tests

## Batch runs

## Open issues
