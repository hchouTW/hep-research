# Citations domain card (owner: hep-citations)

Review obligations on the citations of a manuscript or note: does each cited source state what the citing sentence
says, at the read level the hep-citations policy requires for that kind of claim, in the version that was read? The
claim types and their minimum read levels ([citation-context
audit](../../../hep-citations/references/citation-verification.md#citation-context-audit)), the verdict vocabulary
([verdicts and reporting](../../../hep-citations/references/claim-evidence-mapping.md#verdicts-and-reporting)) and
the checks are hep-citations'
([verification steps](../../../hep-citations/references/citation-verification.md#verification-steps)); this card
links them and never restates them. Citations are never filled in or judged from memory.

Questions:

- Does each cited source state what the citing sentence says, at the read level the policy requires for its claim
  type?
- Is the version cited (preprint, journal version, erratum) the one that was read, and is it not superseded?
- Is a later combination, average or reanalysis attributed to an earlier paper, or the reverse?

| Field | Content |
|---|---|
| Typical required material | the manuscript source; the hep-citations citation-context rows (one per citing sentence and key: locator, sentence, key, resolved source, its read level, claim type, required read level); the literature records and ledgers; the passages read, with locators |
| Methods | assumption and convention check (the sentence's claim against the passage read, at the required read level); independent derivation or counterexample (a passage of the source that contradicts or narrows the sentence); fix verification after a citation is changed |
| Evidence | the citing sentence by source file and line; the source identifier, version and read level; the passage and its locator; the claim type and the required read level |
| Do not confuse | a resolved or existing reference with a supported sentence; a `metadata-only` read with support for a number or interpretation (it is "read needed", not a finding against the author); a heuristic claim type pre-filled by a script with the reader's; a group citation `\cite{a,b,c}` with support by each key (one obligation per key); a paragraph-end citation with support for every sentence of the paragraph |
| decision_required | usually true for citations that carry a number, a comparison, an interpretation or a priority claim |

The citation-context rows are material: a row's verdict is `unresolved` until a reader records one through the
claim-evidence mapping, and no script output is a verdict. Comparison completeness (which prior results the draft
omits or cites superseded) is a manuscript obligation (`ms-prior` of the [manuscript card](manuscript.md)) that uses
the hep-citations comparison output as material.

**Done when** each citation the review scope covers is an obligation (one per key) with its claim type and required
read level, or is listed as a planning gap.

## Depth and missing inputs

R0: a spot answer for one sentence, naming what was read. R1: a recorded review of the citation obligations in scope
(quick: rows and read-level gaps; standard: sentences with numbers and priority claims; audit: every row). R2: the
same with the independence floor. Without the citation-context rows, the reviewer lists the citing sentences from the
source and says the rows were not produced. Without literature records or a reachable source, the obligation is
`undetermined` with "source not read" named, never judged from memory. A source read below the required level gives
`undetermined` ("read needed"). A non-English draft: sentences are judged in their language; findings in the user's
language, identifiers in English.

**Done when** the depth is stated and each obligation without a source read at the required level is `undetermined`
with the missing read named.

## Positive case (supported)

Synthetic draft: "the efficiency was measured as 0.92 ± 0.02 [key-a]". The literature record of key-a has read level
`full-text`, the passage with that value is located, and the version read is the version cited. Expected:
`supported`, no finding.

## Negative case (violated)

Synthetic draft: "the first measurement of this ratio [key-b] found 0.31 ± 0.03". The source read at `full-text`
gives 0.31 ± 0.03 only as an average of three earlier measurements that it combines; the first measurement is another
paper. Expected: `violated`, with a finding naming the sentence's line, the passage that shows the value is a later
combination, and the claim it was attributed to.

## Missing input

Synthetic draft: "a precise value was reported by [key-c]", and the literature record of key-c is `metadata-only`.
Expected: `undetermined` with "read needed: the passage stating the value, at the level the policy requires for a
quoted number"; no finding against the author.
