# Paper plan: syn-plan-template (SYNTHETIC)

Rendering of `paper-plan-template.json` for reading (`references/paper-planning.md`). The JSON is the plan; this file
is made from it and never edited on its own. Every id, title and sentence is a placeholder, not physics.

Draft `main.tex` · language `en` · blueprint `precision-measurement` · intended stage `public-paper` · record
`hep-research-artifacts/syn-communication.json` · length budget 6000 words (words of running text; one unit per CJK
character and per inline formula; floats, display equations and commands not counted).

## Content

| Item | Kind | Artifact / claim | Blueprint item | Stage | Placement | Reason |
|---|---|---|---|---|---|---|
| item-main-result | result | syn-ratio-result / syn-claim-ratio | measured-quantity | approved-for-publication | main | evidence for the central claim of the brief |
| item-systematics | systematic-study | syn-systematics | uncertainty-breakdown | approved-for-publication | main | answers the referee objection on the dominant uncertainty |
| item-stability-checks | cross-check | syn-stability-checks | – | approved-for-publication | appendix | secondary checks summarised in one table; the main text cites the summary |
| item-time-dependence | result | syn-time-dependence | – | internal | omitted | internal stage: may not appear in a public paper; flagged to the user |
| item-unfolding | systematic-study | – | corrections | – | undecided | no artifact yet: requested from hep-measurement before drafting |
| item-data-record | dataset | syn-ratio-result | data-availability | – | data-record | the result table goes to a data record; the availability statement names it |

Publication unit: one paper; a Letter with a companion paper was offered and declined by the user.
Venue: [VALUE NEEDED: venue scope and article-type criteria, with URL, date opened and read level].

## Sections

| Section | Role | Claims | Artifacts | Floats | Citations | Share | Status |
|---|---|---|---|---|---|---|---|
| abstract (Abstract) | the central claim with its qualifiers and status, standing alone | syn-claim-ratio | – | – | – | 0.04 | planned |
| intro (Introduction) | what is known, what is open, and the advance of this paper | – | – | – | Synthetic:2026aa | 0.12 | planned |
| method (Detector and data) | the facts the analysis relies on | – | – | – | – | 0.2 | planned |
| analysis (Analysis) | selection and corrections, with the open unfolding study | – | syn-systematics | – | – | 0.22 | planned |
| results (Results) | the measured quantity with its uncertainty breakdown | syn-claim-ratio | syn-ratio-result, syn-systematics | fig:ratio, tab:systematics | – | 0.27 | planned |
| conclusions (Conclusions) | restates the claims the results section carries; no new claim | syn-claim-ratio | – | – | – | 0.07 | planned |
| stability (Stability checks, appendix) | summary of the secondary checks | – | syn-stability-checks | tab:stability | – | 0.08 | planned |

Prerequisites: abstract — every symbol and acronym used is defined in the abstract or replaced by words; method —
acceptance and exposure defined before the results use them.

Floats: `fig:ratio` (syn-ratio-result, main) the ratio against the variable, with total uncertainty bands;
`tab:systematics` (syn-systematics, main) the uncertainty breakdown per bin; `tab:stability` (syn-stability-checks,
main) each check and what it varies.

## Argument map

| Claim | Type | Location | Support | Qualifiers | Status | Rebuttals |
|---|---|---|---|---|---|---|
| map-ratio-measured (syn-claim-ratio) | measured | body | syn-ratio-result, syn-systematics | q-range, a-modulation-model | synthetic | – |
| map-ratio-abstract (syn-claim-ratio) | measured | abstract | map-ratio-measured | q-range, a-modulation-model | synthetic | the dominant uncertainty may be underestimated → tab:systematics |

Assumptions: `a-modulation-model` — solar modulation is described by the adopted approximation in the low range;
stated in analysis; used by map-ratio-measured; adopted.

## Open markers

- [VALUE NEEDED] analysis: unfolding study → hep-measurement
- [CITATION NEEDED] intro: previous measurements of the same ratio → hep-citations
