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
(see below; filled in step 5)

## Verification

## Independent review

## Step 0 default tools

## Test timings and optional modules

## Deferred metamorphic tests

## Batch runs

## Open issues
