# Literature Review

How to turn a set of individually-read papers (see `reading-papers.md`) into the basis of a literature review or a
paper's related-work section: the comparison matrix, the gap, novelty verdicts and the positioning output. Writing
the review or related-work prose itself (organizing principle, synthesis, writing pitfalls) is hep-authoring's:
[related work and literature reviews](../../hep-authoring/references/paper-structure.md#related-work-and-literature-reviews-synthesis-not-a-list).

## Table of contents
- [Building a comparison matrix](#building-a-comparison-matrix)
- [Comparison mode](#comparison-mode)
- [Spotting the gap](#spotting-the-gap)
- [Novelty assessment](#novelty-assessment)
- [Positioning output](#positioning-output)
- [Common pitfalls](#common-pitfalls)

## Building a comparison matrix

Once several papers address the same question, a table communicates faster and more
precisely than prose. Typical columns: paper (citation key), year, dataset/energy,
method, key result (with uncertainty), and any notable limitation. Build this
incrementally while reading (per `reading-papers.md`), not as a final step.

`<plugin root>/skills/hep-citations/scripts/build_lit_matrix.py` automates the formatting step: give it a CSV with one
row per paper and it produces a ready-to-paste markdown table.

```
python3 <plugin root>/skills/hep-citations/scripts/build_lit_matrix.py notes.csv --sort-by year -o lit_matrix.md
```

Expected CSV columns are flexible — the script uses whatever header row is given —
but a typical one looks like:

<!-- example: experiment-specific illustration -->
```csv
key,year,method,dataset,result,notes
ATLAS:2012yve,2012,cut-based search,7-8 TeV ATLAS,"126.0 +/- 0.4 +/- 0.4 GeV",discovery paper
Chatrchyan:2012xdj,2012,cut-based search,7-8 TeV CMS,"125.3 +/- 0.4 +/- 0.5 GeV",independent discovery
```
<!-- /example -->

The result is a compact table the user can paste straight into a draft and adjust the
prose around, rather than reformatting a spreadsheet by hand each time a paper is
added.

## Comparison mode

`build_lit_matrix.py --compare` turns the matrix into a like-with-like check (the free-CSV default above is unchanged).
It implies `--require-provenance` and needs these columns in every row (exit 1 lists rows that lack one):

| Column | Holds |
|---|---|
| `identifier`, `read_level` | as for `--require-provenance` |
| `quantity`, `quantity_definition` | what was measured, and its definition |
| `convention` | units, per-nucleon or total, CL, local or global; `units=...; cl=95%; significance=local` pairs are compared key by key |
| `regime` | energy or rigidity range, period, channel |
| `uncertainty`, `uncertainty_type` | the uncertainty and its type (stat, syst, total) |
| `status`, `version` | published, preliminary, superseded, erratum or retracted; the version read |

Optional, compared when two rows both declare them: `phase_space` (fiducial or total), `unfolding_level` (unfolded or
detector), `energy_variable` (kinetic energy per nucleon, total energy per nucleon, total energy, rigidity, momentum),
`dataset` (`experiment=...; period=...; selection=...`: the same experiment or dataset flags `may-share-data`),
`oscillation_conventions` (mass ordering, fixed or profiled parameters), `correlation_matrix` (published or not);
also `key`, `locator`, `value` and `superseded_by`.

The mode flags every pair of rows whose **declared** fields differ (quantity, definition, convention keys such as CL,
uncertainty type, regime, the optional fields). It never ranks rows, never converts a value (hep-theory's), never
judges compatibility (hep-statistics'), and the output says that equal declared fields do not prove comparability.

```
python3 <plugin root>/skills/hep-citations/scripts/build_lit_matrix.py notes.csv --compare --positioning positioning.json --draft draft.tex --draft refs.bib -o lit_matrix.md
```

The table goes to `-o` as before; the positioning JSON beside it (`lit_matrix.positioning.json`, or
`--positioning-out`).

**Done when:** every row has the required fields and every flagged pair is either explained in the text or kept out
of a like-with-like comparison.

## Spotting the gap

A review or related-work section ends by stating what the work surveyed does not yet
address; identifying that gap from the matrix is done here, writing it is
hep-authoring's. The four gap patterns (the `gap_type` of the positioning output):

- **Coverage gap** — no prior work addresses this specific regime/channel/energy.
- **Precision gap** — prior work addresses it, but with larger uncertainty than a new
  dataset or method could achieve.
- **Consistency gap** — prior results disagree with each other, and this work aims to
  resolve the tension.
- **Method gap** — prior work relies on an assumption or approximation that a new
  method avoids.

Which pattern applies is a reader's judgement from the matrix and its flags: record it as `gap_type` in the
positioning input; the script never picks it.

## Novelty assessment

Use when evaluating a proposed contribution or substantiating an Introduction's
novelty claim. State the contribution precisely: new question, method, proof,
measurement, dataset, regime, precision, or validation. Separate novelty from
usefulness and evidentiary strength; an incremental contribution can be valuable.

Search current primary literature using both the proposed terminology and nearby
methods or older names for the same idea. Follow references and subsequent work
from the closest papers. Record sources searched, queries, date, and coverage
limits; use `citation-verification.md` to verify what the nearest sources actually
establish. Search-result snippets and titles alone cannot establish equivalence.

Build a focused comparison: prior work/version, question, assumptions, method,
data/regime, result, overlap with the proposal, and substantive difference. Account
for preprint/published versions of the same work. Distinguish a conceptual change
from a new application, larger sample, implementation change, or stronger test.
Do not infer priority solely from publication year when version dates matter.

Deliver a defensible gap statement, the closest competing contributions with
evidence locators, and what must be demonstrated to substantiate the difference.
Qualify coverage: "not found in the sources searched" is not proof of absence.
Avoid "first" or "unprecedented" unless the evidence supports the stated scope.
If the novelty depends on unresolved equivalence or inaccessible prior work,
mark it unresolved rather than declaring the proposal novel or unoriginal.
Record each priority claim's verdict, with the sources searched, query and date, in the positioning input below.

**Done when:** the contribution is stated precisely, the closest prior work is read and located, and every priority
claim has a recorded verdict or is marked unresolved.

## Positioning output

The positioning JSON (`schema_version` 1.1.0, `assets/literature-positioning.schema.json`) assembles what a reader
recorded; the script decides nothing in it. The reader writes `--positioning` as JSON:

```json
{"quantity": "ratio R", "regime": "2-200 GV", "gap_type": "precision",
 "closest_prior": [{"identifier": "arXiv:0000.00001v1", "locator": "Table 2"}],
 "advance_axis": "precision",
 "coverage": {"statement": "no other result on R above 200 GV in the sources searched",
              "sources_searched": ["INSPIRE-HEP"], "queries": ["t ratio R"], "date": "2026-12-07"},
 "priority_claims": [{"claim": "most precise measurement of R", "location": "draft.tex:12",
   "verdict": "partially supported", "sources_searched": ["INSPIRE-HEP"], "query": "t ratio R",
   "date": "2026-12-07", "sources": ["arXiv:0000.00001v1"], "recorded_by": "reader"}]}
```

(Synthetic values.) The output holds:

- the **gap type**, one of the four patterns above, as recorded;
- the **closest prior results** with locator, read level, status and version from the matrix; a row read below
  `page` never supports a number here (its value is withheld and it is listed in `read_needed`); a retracted one is a
  problem, one with an erratum a note (check the erratum's effect on the value);
- the **advance axis** the user's result would move, only with `--user-result` (the user's result artifact, recorded
  with its sha256); without it the axis is omitted and flagged;
- the **coverage statement** with sources, queries and date, always with "not found in the sources searched is never
  proof of absence";
- per **priority claim** ("first", "most precise", "widest range") the verdict a reader recorded (supported,
  partially supported, unsupported, unresolved) with sources searched, query and date; a missing verdict is reported
  as `unresolved` with basis `missing`, and an incomplete search record is flagged; a supported or partially supported
  claim needs every source it names to be a matrix row read at `full-text` (the policy's priority level) and not
  retracted, and names at least one source;
- the **comparison completeness** list (with `--draft`): for the stated quantity, the matrix's prior results with
  status, marked `not-cited`, `cited-only-in-superseded-version`, `cited-in-another-arxiv-version`, `cited-retracted`
  or `cited-with-erratum`, and cross-experiment pairs whose declared fields differ. It serves the author and the manuscript card; the script does
  not judge whether a comparison is fair, and a result missing from the matrix is not listed.

Exit 3 while a positioning item above is missing (no positioning input or an empty matrix included), a number rests
on a row read below `page`, or a priority claim or closest prior result fails the checks above; comparability flags
(an optional field declared in one row only is flagged too) and completeness marks are reported but do not change the
exit code. The output is its own versioned report, not `literature-record`
fields: the record's claim types are a closed list and it has no verdict field, so these would pass unvalidated
there (a contract change would be needed to hold them). Claim-level support of the draft's citing sentences is
[claim-evidence mapping](claim-evidence-mapping.md#positioning-and-priority-claims).

Depth: **quick**, the matrix with `--require-provenance` and the gap stated inline; **standard**, `--compare` with a
positioning input (gap type, closest prior results, coverage); **audit**, also `--draft` for the completeness list,
a verdict and search record for every priority claim in the draft, and `--user-result` for the advance axis.
Missing inputs: no positioning input, only the flags and the completeness list are written (`incomplete`); no draft, the
list does not say what is cited; no user result, no advance axis; no literature records at all, build the matrix
first (`reading-papers.md`); a non-English draft is parsed the same way (citation syntax, not language).

**Done when:** the positioning JSON has status `pass`: a gap type, closest prior results read at `page` or above for
any number quoted, a coverage statement, and a recorded verdict with its search record for every priority claim.

## Common pitfalls

- **Recency bias**: over-weighting the newest papers just because they're freshest in
  mind, at the expense of foundational earlier work that a referee will expect cited.
- **Self-citation imbalance**: leaning heavily on the authors' own prior work rather
  than surveying the field broadly — referees notice and sometimes flag this
  explicitly (see also `../../hep-authoring/references/citations-and-bibliography.md`).
- **Outdated comparison**: citing a method's original paper for "the state of the
  art" when later work has since improved on it — check the comparison matrix's
  `year` column before writing "the best current approach is..."
- **Uncited or superseded prior results**: the completeness list of the positioning output
  shows results for the quantity that the draft does not cite or cites only in a superseded version.

Writing pitfalls (citation stuffing, a review as a to-do list) are in hep-authoring's
[related-work section](../../hep-authoring/references/paper-structure.md#related-work-and-literature-reviews-synthesis-not-a-list).

**Done when:** every paper in the matrix was read at the level recorded, and the gap and every novelty verdict cite the rows they rest on.
