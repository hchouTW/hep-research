# Claim–evidence mapping

Use when checking whether a paper's conclusions follow from its evidence. For
external reference checks, use `citation-verification.md`; for actual reruns, use
`../../hep-authoring/references/reproducibility-auditing.md`; for a contradiction or fallacy in the argument's
logical structure itself, independent of whether evidence is strong enough, use
`../../hep-authoring/references/logical-consistency-and-argument-uniformity.md`.

## Table of contents
- [Extracting claims](#extracting-claims)
- [Building the evidence matrix](#building-the-evidence-matrix)
- [Checking evidence against claim type](#checking-evidence-against-claim-type)
- [Verdicts and reporting](#verdicts-and-reporting)
- [Rows from the citation-context audit](#rows-from-the-citation-context-audit)
- [Positioning and priority claims](#positioning-and-priority-claims)

## Extracting claims

Extract the central claims from the title, abstract, contribution statements,
results, and conclusion. Split compound claims when their parts need different
evidence. Preserve qualifiers, dataset/regime, comparison, and uncertainty rather
than paraphrasing a narrow claim into a universal one.

## Building the evidence matrix

Build a matrix with: claim ID and location; claim text; type (empirical,
theoretical, methodological, or interpretive); evidence locator; conditions and
assumptions; support verdict; gap; proposed action. Evidence may be a figure,
table, derivation, controlled comparison, or external source. Its mere presence
does not establish that it tests the claim.

Displayed numbers: an occurrence records its display `value` and a `rounding`
rule, `decimals:n` or `significant:n`, rounding half up by default (1.025 to two
decimals is 1.03); append `:half-even` (`decimals:2:half-even`) when the venue or
collaboration rounds half to even. A display without a rule passes only if it is
a rounding of the source to its own last digit (1.1 for 1.09, not 1.02), and is
then flagged so the rule gets declared. A malformed rule, or a NaN or infinite
value, is an error, never a skipped comparison. The rule `pdg` applies the Review of
Particle Physics rounding (Introduction 5.3, read 2026-10-17): the three highest digits of
the uncertainty 100-354 keep two significant digits, 355-949 one, 950-999 round up to 1000
and keep two; the value keeps the uncertainty's precision (0.827 +- 0.119 -> 0.83 +- 0.12,
0.827 +- 0.367 -> 0.8 +- 0.4); asymmetric errors within 10% of their average use the
average, otherwise the narrower sets the rounding. It needs the source uncertainty.

Numbers from artifacts: `render_results.py` writes LaTeX macros and result tables from
statistical-results and dataset-records, each annotated with the artifact id and sha256;
synthetic and preliminary values sit in watermark macros that a final build (one that
defines `\hepfinalbuild`) refuses. A single value also bound for HEPData becomes a
one-bin dataset-record (`--hepdata-record`), because `hepdata_export.py` takes
dataset-records only. `check_manuscript.py --numbers` fails when one quantity
(`SYMBOL = VALUE \pm UNC`) differs between abstract, body, tables and conclusions;
`audit_claims.py --compare A B` fails when two versions (English and Chinese drafts) differ
in numbers, status words or claim strength (evidence for vs observation of).

## Checking evidence against claim type

Check whether the evidence addresses the exact claim:

- A benchmark improvement needs the relevant metric, comparator, evaluation
  conditions, and uncertainty; one dataset does not establish universal superiority.
- A mechanism or causal claim needs evidence that separates plausible competing
  explanations; correlation alone supports an association.
  To test a correlation in the user's own data (common drivers regressed out, surrogate and
  Granger-type tests, the wording allowed), use
  `../../hep-statistics/references/attribution-in-correlations.md`.
- A theoretical claim depends on its assumptions and domain. Empirical examples
  illustrate a theorem but do not prove it. Use
  `../../hep-theory/references/mathematical-reasoning-and-proof.md`'s proof-status ladder to state how
  strong the theoretical evidence actually is (formal/analytic/perturbative/
  asymptotic/heuristic/numerical/empirical/conjecture) as a companion to the
  verdict below, which on its own doesn't say how strong the evidence is.
- A statistical claim (a significance, an exclusion, a correlation) needs the
  inference actually behind it, not just the reported number — check it
  against `../../hep-statistics/references/statistical-inference-for-physics.md`'s claim-calibration table
  before accepting the paper's own characterization of its result.
- A robustness/generalization claim needs tests over the variation named in the
  claim. Several plots from the same sample are not independent confirmations.
- An exclusion, null result, or absence-of-effect claim must retain its sensitivity,
  confidence/credible-level convention, and tested range.

## Verdicts and reporting

Use supported, partially supported, unsupported, or unresolved. Missing evidence
is not proof that a claim is false. For each gap, propose either narrower wording,
an existing evidence link, or a specific additional analysis; do not fabricate
results or perform new experiments merely to complete the matrix. Prioritize gaps
that affect the central conclusion and state the mapping's coverage.

**Done when:** every claim has a row with its evidence locator and a recorded verdict, and every display value is checked against its source with a declared rounding rule.

## Rows from the citation-context audit

`audit_citation_support.py` ([citation-context audit](citation-verification.md#citation-context-audit)) gives one row
per (citing sentence, key) with verdict `unresolved`. Record each verdict in this matrix keyed by the row's `row_id`:
the confirmed claim type, the evidence locator read, the verdict (the four words above), reader and date. Read the
passage first, by steps 3-5 of [citation verification](citation-verification.md#verification-steps); a row marked
`read-needed` gets no verdict other than unresolved until its source is read at the policy's level. For a
`paragraph_level` row, record the scope you checked (the sentence or the paragraph). An `existence` row (a bare
pointer) gets no support verdict: confirm it makes no claim, or change its type. Rerunning the script never
changes a recorded verdict; a changed sentence gets a new row and needs a new reading.

Depth: quick records no verdicts; standard records them for quoted numbers and priority claims; audit for every row,
merged into the `communication` record's assessments when one exists. Without a draft there are no rows: map claims
by hand as above.

**Done when:** every row the depth asks for has a verdict with its evidence locator, reader and date.

## Positioning and priority claims

A novelty or priority claim ("first", "most precise", "widest range") and the paper's position against prior
results are recorded in the positioning output of `build_lit_matrix.py --compare`
([positioning output](literature-review.md#positioning-output)): the verdict uses the four words above, with the
sources searched, query and date; a row read below `page` never supports a number there, and a supported priority
claim needs its sources read at `full-text`. Use that record as the
evidence row for such a claim here instead of a second verdict.

**Done when:** every priority claim of the draft points to its positioning verdict, or is marked unresolved.
