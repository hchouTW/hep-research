# SEL-3 Correlations between cuts and factorization

- Spec: Part B §6.6 SEL-3 (A5.2 row 3.2, P1, goals C; dependencies R10b, TST-2, both merged)
- Branch / FORK: hepstats/sel-3 / 36fc8afc66af203268240c57014c9d06af26c0ae (hepstats/integration after R3a)
- Status: in progress (steps 2-7)

## Current state check
- Search commands (worktree at FORK): `rg -n -i 'n-1 eff|n−1|n-minus-1|nminus1|n_minus_1|minus-one' --type py --type md`;
  `rg -n -i 'factoriz'`; `rg -n -i 'odds.ratio|fisher_exact|fisher exact' --type py`; `rg -n -i thinning
  skills/hep-statistics/scripts/global_significance.py`; `rg -n -i overlap skills/hep-statistics/references/statistical-tools.md`;
  `rg -n correction_category_repeated --type py`; `rg -ln 'cutflow/1' --type py`.
- Existing implementations found:
  - N−1 efficiencies: none anywhere (the N−1 hits are interpolation orders and toy indices). As the spec says.
  - Factorization: hep-measurement `references/correction-chain.md:22` "Factorized efficiency" with the "Factorization
    bias" paragraph at :38 (chained denominators; test by measuring the total directly and comparing with the product,
    binned; correct or carry a systematic). `measurement.correction_category_repeated`
    (`skills/hep-measurement/scripts/review_measurement_spec.py:59`) refuses the same efficiency named twice; not a
    factorization check. No 2×2 odds ratio or Fisher test in any tool (the only "odds ratio" hits are hep-ml prior-ratio
    arguments). As the spec says.
  - Overlapping regions: `skills/hep-statistics/scripts/global_significance.py:8` (binomial thinning keeps nested
    selections correlated in toys); `statistical-tools.md:89` asks producers to say whether signal regions overlap. No
    yield covariance from event flags. As the spec says.
  - Inputs that now exist (phase 3): `cutflow/1` (R10b) — `contracts/cutflow.py` `read_cutflow`, schema
    `contracts/schemas/cutflow.json` with an optional event table (CSV, sha256-bound, `flag_semantics` predicate or
    cumulative, `weight_column`, `step_weight_columns`, `key_columns`); example
    `skills/hep-measurement/assets/cutflow.synthetic.json` with `cutflow.synthetic.events.csv` (predicate flags).
    `core/stats/multiplicity.py` (TST-2: `adjust`, `reject`, Holm/Bonferroni/Sidak/BH/BY). `efficiency.py` (SEL-1:
    Wilson/Jeffreys with the Brown-Cai-DasGupta modification, Clopper-Pearson, Wald on request, `weighted`,
    `weighted_bootstrap`).
- Differences from the spec's "Current state": none. Note for the scope: the spec places SEL-3 as subcommand
  `factorization` of `cutflow_stats.py`, a file SEL-2 creates in parallel from the same FORK (untracked in the SEL-2
  worktree at the time of reading, with its tool contract and, per the spec, `references/cutflow-statistics.md`).

## Scope
As specified, with one placement deviation (coordination, not a change of content):
- **Own script instead of a subcommand of `cutflow_stats.py`.** SEL-2 creates `cutflow_stats.py`, its tool contract
  and the shared reference in parallel; a second creation of the same files on this branch is an add/add conflict that
  the block-3 resolver refuses (A4 #9). The orchestrator asked to keep to SEL-3's own files. SEL-3 therefore ships
  `skills/hep-statistics/scripts/cutflow_factorization.py` (tool contract `cutflow_factorization.json`) with the
  operations `n-minus-one`, `factorization`, `bootstrap` and `overlap`; the command reference is a new section of
  `core-stats-commands.md`. Follow-up after both are integrated (orchestrator or SEL-4..6): a `factorization`
  dispatch in `cutflow_stats.py` and a link from `cutflow-statistics.md`, if wanted. Recorded as a deviation from the
  spec's file layout (A6.1 #1).
- Topic text: hep-measurement owns `correction-chain.md`; SEL-3 appends one paragraph with a link to the command
  reference (pre-approved Q4).

## Design
Files (own): `skills/hep-statistics/scripts/cutflow_factorization.py`; `contracts/tool_contracts/cutflow_factorization.json`
(tool contract 1.2.0, four operations with applicability blocks; no schema, vocabulary or CONTRACTS_VERSION change);
`tests/skills/hep_statistics/test_cutflow_factorization.py`; `tests/core/metamorphic_cases_sel3.py`;
`docs/dev/hep-statistics-plan/studies/SEL-3/factorization-acceptance.prereg.json`.
Shared files appended to (one block or line each; SEL-2 and other phase-3 packages append to the same files):
`core/stats/applicability_table.json` (regenerated: one new entry block), `docs/capability-matrix.md` (one Capabilities
row after the last row, four rows at the end of "Applicability declarations"), `CHANGELOG.md` (entry under
Unreleased), `VALIDATION.md` (section HEPSTATS-SEL3-FACTORIZATION at the end), `tests/core/metamorphic.py` (one
CASE_MODULES line), `tests/contracts/test_reconstruction_old_recipes.py` (one LATER_CONTRACTS line),
`tests/skills/test_cli_robustness.py` (one MISSING_FILE_ARGS line), `skills/hep-statistics/references/skill-scripts.md`
(one line before the last bullet), `core-stats-commands.md` (Contents item 25 and a section at the end; SEL-2 may also
take number 25: renumber at block 3), `applicability.md` (one sentence after the UNC-3 one), hep-statistics README
(one script line and the script count fifty-two -> fifty-three: the count line is an edit of an existing line that
SEL-2 also edits; the orchestrator sets the final count at block 3, as after TST-2 + SEL-1), hep-measurement
`correction-chain.md` (one appended paragraph; pre-approved Q4); generated `tools/skill_scripts.json`,
`docs/reference-inventory.*`. Not edited: SKILL.md and `core-stats-guide.md` (no Step 0 route; the script is reached
through `skill-scripts.md` and the command reference), `docs/capability-map.json` (SEL-1 precedent: the
capability-matrix row carries the capability), `tools/module_timings.json` (listed below).

Interfaces (all read a cutflow/1 file through `contracts/cutflow.py read_cutflow`; a rejected document exits 2; the
sample needs an event table that the validator read):

| Operation | Method id | Conditions (on_fail) | Shared |
|---|---|---|---|
| n-minus-one | n-minus-one-efficiency | wald-requested (warn), weights-at-base (warn), event-weights-positive (route -> bootstrap), effective-sample-size >= 10 [Proposal] (route -> bootstrap), denominators-nonempty (warn) | none apply (reasons in the contract) |
| factorization | cut-factorization-2x2 | weights-at-base (warn), event-weights-positive (route), effective-sample-size (smallest Kish cell n_eff) >= 10 [Proposal] (route), delta-interval-counts (smallest cell count) >= 5 [Proposal] (warn, unweighted), correction-factor-defined (fail) | none |
| bootstrap | cut-factorization-bootstrap | bootstrap-replicates >= 1000 [Proposal] (warn), bootstrap-defined-fraction <= 0.01 [Proposal] (warn) | none |
| overlap | region-overlap-covariance | count-model-declared (warn), variances-positive (warn) | none |

Declared rules (decisions of this package):
- Cut set: every step between the base and a cut must be a cut (else reject); an event "passes cut k" when its
  predicate flag is 1; the base population is the events surviving the base step. With cumulative flags, or an empty
  predicate inside the base population, the predicate is unknown: incomplete (exit 3, reasons `cumulative-flags`,
  `predicates-not-evaluated`), never imputed. No event table: incomplete (`no-event-table`), pointing to UNC-2.
- Weights: the event weight at the base step (`weight_column`, or the base's step weight); a weight change declared at
  a cut is not applied (warn). Unit and constant weights are counted (binomial intervals, Fisher test, exact odds-ratio
  interval); non-negative and signed weights use weight sums (effective-sample-size intervals, delta method, Wald test).
- Correction factor: C = W11 W / (WA WB); Var(log C) = sum_c g_c^2 S_c, g_11 = 1/W11 + 1/W - 1/WA - 1/WB, g_10 =
  1/W - 1/WA, g_01 = 1/W - 1/WB, g_00 = 1/W (independent Poisson cells; for unit weights equal to the multinomial
  value 1/n11 - 1/nA - 1/nB + 2 n11/(nA nB) - 1/N, since C is scale invariant); interval C exp(+-z sigma). Always
  reported for every pair; `extra_systematic_indicated` is the (corrected) test decision; the interpretation text says
  that a non-rejection does not show independence.
- Fisher test: two-sided, tables with pmf <= pmf(observed) (1 + 1e-7) (scipy's tolerance), computed from the
  hypergeometric pmf (vectorized, so that exact enumeration is fast); odds ratio: scipy.stats.contingency.odds_ratio
  (conditional MLE, exact interval) and the sample odds ratio; weighted: sample odds ratio with a log-scale delta
  interval.
- Multiple testing: core/stats/multiplicity.py adjust/reject, Holm by default (FWER under any dependence; the pairs
  share events); one pair is tested at the level; the choices exclude "none".
- Bootstrap: Poisson(1) event multiplicities in blocks of 100 replicates; replicates where C is undefined are left
  out and counted; test p = min(1, 2 (k + 1)/(B + 1)).
- Overlap: Cov(W_r, W_s) = C_rs (Poisson; data always) or C_rs - W_r W_s / N (simulation with `initial_count: fixed`,
  N the number of events in the table); each region uses its own step weight.

Test plan (four-part set, section 7.1): (1) oracles: Fisher p vs scipy.stats.fisher_exact and a math.comb sum; Var(log C)
vs the multinomial closed form; conditional odds-ratio interval vs an independent bisection on the noncentral
hypergeometric tails; N-1 interval vs efficiency.wilson; (2) coverage/acceptance: exact super-uniformity (pre-registered
grid), Holm family, exact recovery, weighted coverage of C (CMB-2 pattern, fast tier); (3) negative benchmarks:
incomplete and rejected inputs, the undefined correction factor (fail), the naive-quadrature counterexample; (4) ledger
and label propagation: every condition through main(), routes with method-switched, result_artifact.py and the
publication-gate summary. Metamorphic: weight scaling, swapping the two cuts, bootstrap seed reproducibility, and the
registered case `sel3-adjacent-cut-swap-statistical` (the statistical part of the section 7.3 adjacent-cut swap that
R10b left pending: eps_b(after c) / eps_b(before c) = C exactly; independent cuts: Fisher p > 0.05 and C's interval
covers 1; correlated cuts: both fail; seeds 202646010-11).

Tiers (A9.6, from the login-node run of the committed tests): every judged item is fast tier (exact summation; 2 x 2200
weighted toys of about 2000 events take about 2 s); the whole module runs in about 9 s of test time. No Slurm study.

## Verification

## Independent review

## Step 0 default tools

## Test timings and optional modules

## Deferred metamorphic tests

## Batch runs

## Open issues
