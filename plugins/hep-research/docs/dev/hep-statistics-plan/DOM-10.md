# DOM-10 Attribution and causality (reference only)

- Spec: Part B §6.8 DOM-10 (Appendix B row `references/attribution-in-correlations.md`; §6.1 row: L5, C, P3)
- Branch / FORK: hepstats/dom-10 / dd06eaab2 (integration with DOM-4, DOM-11 and DOM-2)
- Status: in progress (WAITING_JOBS; see Batch runs)

## Current state check
- Search commands (worktree at FORK): `grep -rniE 'attribution|granger|confound|causal' --include=*.md --include=*.py
  --include=*.json -l .`; `grep -rniE 'granger|confound|causal|correlation alone|surrogate' skills/ --include=*.md`;
  `grep -rniE 'regress out|detrend|housekeeping|covariate|partial correlation|residuali' skills/*/references
  skills/*/scripts core/stats`; `grep -rniE 'caus|correlat' skills/hep-authoring/scripts/*.py`;
  `grep -rniE 'theiler|granger|pearl|frisch|waugh|lovell|schreiber' --include=*.md --include=*.json .`.
- Existing guidance found:
  - `skills/hep-citations/references/claim-evidence-mapping.md:60-61` ("A mechanism or causal claim needs evidence
    that separates plausible competing explanations; correlation alone supports an association").
  - `skills/hep-authoring/references/logical-consistency-and-argument-uniformity.md:46-49` (defers
    correlation-vs-causation to claim-evidence-mapping when it is about evidence strength; flags only a causal premise
    in the argument's logic, "not when it's a phrasing issue").
  - hep-authoring causal DAGs: `diagrams-statistics.md` §5 and "Identification claims on causal DAGs",
    `diagram-captions.md`, `examples/statistics/03-causal-dag.md`, `academic-diagrams-guide.md`.
  - Not named by the spec: `skills/hep-statistics/references/statistical-inference-for-physics.md:190-210`
    "Statistical claim calibration" already has the row "Correlated" | "One causes the other".
  - `skills/hep-statistics/scripts/time_structure.py` `lag` (lines 200-280): Pearson r(l) over l = -L..L, statistic
    max |r(l)|, phase-randomized surrogates of b only, global p (1 + k)/(1 + N) with the look-elsewhere effect over the
    2L + 1 lags; even grid, stationarity assumed, per-point errors not used.
  - `resampling.md` (block bootstrap, Poisson bootstrap for overlapping samples), `multiple-testing.md`.
- Differences from the spec's "Current state":
  - Confirmed: no automated wording check for causal phrasing (`check_manuscript.py`, `audit_claims.py` have none);
    no inference tool for attribution or Granger tests.
  - `time_structure.py lag` is a cross-correlation test, not a Granger-type test: the spec's "Granger-type tests with
    surrogate p-values (connected to `time_structure.py lag`)" is met as guidance (the regression is the user's code;
    the surrogate scheme of `lag` is one of the two nulls the reference names). No script required by §6.8 DOM-10.
  - No regression tool for housekeeping variables exists in hep-statistics; the reference says so.
  - No literature source for Granger, surrogate data, Frisch-Waugh-Lovell, Yule or Pearl exists in the repository.
  - No capability id for DOM-10 in `docs/capability-map.json` (reference only: no map or matrix row added).

## Scope
(a) as specified, reference only: the new reference, its wiring and routing cases; no script, no tool or output
change. The optional automated wording rule in hep-authoring is not done (spec: optional, needs coordination). The
rule is stated in the new reference; a text pointer in hep-authoring is a question to the user (Open issues, Q-DOM10-1)
because hep-authoring is not in the Q4 pre-approval list.

## Design
- New `skills/hep-statistics/references/attribution-in-correlations.md` (12.3 KB): scope and the three neighbours
  (hep-citations claim-evidence mapping, hep-authoring logical consistency and statistical diagrams; the claim
  calibration table); question ladder (association, residual association, Granger-type, causal effect); step 1
  regress out declared housekeeping and detector-state variables (common causes only, never mediators or colliders;
  same Z for X and Y, weighted or GLS; residual-regression identity; identifiability R^2; n - p); step 2 residuals
  tested with `time_structure.py lag` (its conditions; direction not from the best lag; multiple testing;
  overlapping events -> Poisson bootstrap); Granger-type tests with two named surrogate nulls (phase surrogates of X:
  independence; restricted-model simulation of Y with X fixed: no incremental prediction) and their limits;
  confounder checklist (9 rows); wording rule "a correlation must not be written as a cause" with a write / do-not-write
  table; Sources, every entry marked [Unverified] (bibliographic details from memory).
- Wiring: one appended row in the "Choosing a tool" table of `core-stats-guide.md` (entry reference, routing part:
  check_wiring R1); README `references/` row twenty-four -> twenty-five plus its topic (count collides with other
  packages: the final value is set at merge); CHANGELOG Unreleased entry; added line in hep-citations'
  `claim-evidence-mapping.md` linking back (Q4 append/link, no existing line changed).
- Routing: 5 cases `dom10-attr-1..5` (set DOM-10) in `tests/routing/make_cases.py`, `cases.json` regenerated:
  two hep-statistics (own data; one `neighboring` not hep-citations), one zh-Hant natural hep-statistics case, one
  hep-citations (a paper's causal claim; not hep-authoring), one hep-authoring (revising causal wording).
- No applicability conditions, ledger items or labels (no executable behaviour). VALIDATION.md: no evidence section
  (no behaviour or measured figure to record). `docs/reference-inventory.*` regenerated.
- The residual-regression identity (slope of residual on residual = coefficient in the joint regression) was checked
  numerically on the login node (n = 200, 3 Z terms, seed 7): difference 2.2e-16. The shipped page states it as
  standard linear algebra, without this figure.

## Verification
- Baseline: the static check at FORK and the targeted modules at FORK run as campaigns (Batch runs).
- Step-7 checks on the login node at e165721d3: `check_routing_static.py` ok (565 cases, 26 natural, no failures);
  `reference_inventory.py --check` pass, no overlap pair involving the new page (soft-budget warnings unchanged in
  kind, the new page is 12.3 KB < 24 KB); `check_wiring.py --since FORK` pass (no findings); `check_layering.py` ok;
  `check_instruction_text.py` 0 findings.
- Tests: no new test module (reference only).
- Full checks: see Batch runs.

## Independent review

## Step 0 default tools

## Test timings and optional modules
No new test module.

## Deferred metamorphic tests
None (no executable behaviour).

## Batch runs

## Open issues
- Q-DOM10-1 (A4 #2, hep-authoring not in Q4; optional per spec). The spec says the wording rule is "enforced by
  hep-authoring". hep-authoring has no prose rule for causal wording (logical-consistency excludes phrasing issues).
  Options: (A) no hep-authoring change: the rule lives in the hep-statistics reference, hep-citations links it, and the
  claim-calibration table already lists it; (B) append one bullet to
  `skills/hep-authoring/references/logical-consistency-and-argument-uniformity.md` after the fallacy bullet, draft:
  "- **Causal wording of a correlation**: a sentence that states a correlation as a cause (drives, is due to,
  explains) without an intervention or stated causal assumptions is revised to the wording the test supports
  (`../../hep-statistics/references/attribution-in-correlations.md`, Wording)."; (C) an automated wording check in
  `audit_claims.py` (new behaviour in another skill's tool, tests and CHANGELOG; out of a reference-only package).
  Recommendation: (B), a pure append that keeps every existing line. Until answered: (A).
- Q-DOM10-2 (A4 #10, network): the five sources are marked [Unverified]. Verifying them needs fetching records
  (INSPIRE-HEP or Crossref/DOI pages): Granger 1969 Econometrica 37, 424; Theiler et al. 1992 Physica D 58, 77;
  Frisch and Waugh 1933 Econometrica 1, 387; Lovell 1963 JASA 58, 993; Yule 1926 J. R. Stat. Soc. 89, 1; Pearl,
  Causality, 2nd ed. 2009. Options: (A) keep [Unverified] (the page makes no claim that depends on a bibliographic
  detail); (B) allow the fetch of these six records and replace the markers with read dates; (C) drop the Sources
  list. Recommendation: (A) for this package, (B) as a later hep-citations pass.
