# Citation verification

Use for a reference audit, questionable attribution, or checking the evidence
behind manuscript claims. For export, use
`citation-databases.md` (formatting and `.bib` hygiene: `../../hep-authoring/references/citations-and-bibliography.md`); for the lookup queries themselves (INSPIRE-HEP,
ADS, arXiv), `literature-lookup-recipes.md`.

## Table of contents
- [Verification steps](#verification-steps)
- [Deliverable](#deliverable)
- [Citation-context audit](#citation-context-audit)
- [Tooling note](#tooling-note)

## Verification steps

1. Establish scope: all references, a specified section, or selected consequential
   claims. If sampling, report the selection and do not certify the whole paper.
2. Resolve each reference against the publisher, original repository, or relevant
   scholarly index. Compare title, authors, year, DOI/arXiv identifier, and version;
   do not accept a plausible title or a search snippet as verification. This
   includes an AI-generated summary of a fetched page: a summarization pass can
   misreport a count, date, or list length even when the page was fetched
   correctly — treat it the same as a search snippet, not as having checked the
   source. For anything numeric or enumerable (a publication count, a list of
   entries), get the itemized content or the raw page/record directly, or
   cross-check two passes that reach the source by different routes (two summaries of the same page by the same
   model are not independent), rather than trusting one summarized answer.
3. Read the relevant passage, equation, table, or figure in the primary source.
   Check the population/dataset, conditions, uncertainty, and qualifiers against
   the citing sentence. Separate direct support from inference and secondary
   attribution; locate the original source for priority claims when possible.
4. Check current publisher/repository records for corrections, retractions, and
   version changes. Record the lookup date and sources consulted. If access or
   network limits prevent a check, mark it unverified rather than inferring that
   no notice exists. A notice requires assessing its effect on the specific claim,
   not silently deleting the citation. Where to look (checked 2026-10-14):
   - INSPIRE-HEP: the record's `withdrawn` field (query `withdrawn:true` works) and
     linked erratum records;
   - arXiv: the abstract page and version history (a withdrawal is a new version
     with a withdrawal comment; see arXiv, "Withdraw / Retract a Submission",
     https://info.arxiv.org/help/withdraw.html);
   - Crossref: `https://api.crossref.org/works?filter=updates:<DOI>` lists notices
     (erratum, correction, retraction) that update a DOI; each carries `update-to`
     with its `type`, and retractions may come from the Retraction Watch data
     (`source: retraction-watch`). An empty result means no notice is registered
     there, not that none exists. Documentation: Crossref REST API filters
     (https://www.crossref.org/documentation/retrieve-metadata/rest-api/rest-api-filters/, `updates`: "is an
     update to the given DOI") and Retraction Watch in the REST API
     (https://www.crossref.org/documentation/retrieve-metadata/retraction-watch/), both opened 2026-10-14.
5. Propose the smallest correction: narrow the claim, fix metadata, cite the
   relevant version, or supply a verified replacement. Keys: rename only to
   merge one paper held under two keys, by rule 9 of `../../hep-authoring/references/academic-papers-guide.md`
   (keep the current key, update every `\cite`, delete the other).

## Licence and open access

Before reusing a figure or text, read the article's licence on its journal page. HEP articles in journals covered
by SCOAP3 are immediately open access with authors keeping copyright (the article states its licence): for 2025-2027 SCOAP3 lists EPJC, JHEP, NPB and PLB at 100% coverage, while for
PRL, PRD and PRC only articles submitted to a high-energy-physics arXiv category are covered (13%, 56% and 9% of HEP
articles in its 2022-2023 coverage figures) ([SCOAP3 journals 2025-2027](https://scoap3.org/journals-2025-2027/),
opened 2026-10-14). Coverage of one article is checked on the article, not inferred from the journal.

## Reusing previously verified records

A ledger entry or a `sources_read` record from an earlier session is reused as it
is: keep its verification date, version (arXiv version, DOI version), read level
and locators. It stays a statement about what was read on that date. Never
relabel an old read event as a new one, and never raise its read level without
reading again. Recheck before quoting when the claim is time-sensitive ("the
latest result", "still the best limit", "no correction has appeared"), when the
record's version differs from the version cited, or when the manuscript now cites
a passage the old locators do not cover; otherwise the old record supports the
same claim it supported before. A recheck is a new read event with its own date
beside the old one, not a replacement of it.

## Planned claims

A schedule, an intended upgrade, an announced run or a promised release is a plan, not a result. Record it in the
ledger as a claim with `"kind": "planned"` and a `"recheck_by": "YYYY-MM-DD"` date, and write it in the future tense
with the date it was read: "as of 2026-10-12, the installation is planned for 2027 [source]", never "the detector has
the new layer". `manage_literature.py` flags a planned claim once its `recheck_by` date has passed (exit 3) and reports
one without a date; recheck at a primary source, then record the outcome as a new claim or move the date. A planned
claim never supports a measured result: `audit_claims.py` refuses a supporting edge of a measurement, search or limit
claim to a source whose only ledger claims are planned, and a measured claim marked planned (exit 1).

## Deliverable

Deliver a ledger with: manuscript location and claim; citation key and stable
identifier/version; evidence locator and source link; metadata/status findings;
support verdict (supported, partially supported, unsupported, or unresolved); proposed fix.
Keep metadata correctness separate from evidentiary support. Report unresolved
items explicitly, including sources available only as abstracts.

## Citation-context audit

In a manuscript review, hep-review decides which rows are in scope
([triage](../../hep-review/references/workflow-and-tiers.md#triage-of-the-card-rows-before-step-3)) and what is a
finding ([classes](../../hep-review/references/evidence-and-adjudication.md#finding-query-or-observation)).

Use when every citing sentence of a draft must be checked, not a sample. `audit_citation_support.py` lists the work;
the reading is still steps 3-5 above and the [Deliverable](#deliverable), done by a reader.

```
python3 <plugin root>/skills/hep-citations/scripts/audit_citation_support.py draft.tex refs.bib --record literature.json --depth standard --out support-rows.json
```

- **Rows.** One row per (citing sentence, key), read with the citation parser `check_citations.py` uses
  (`core/evidence/citations.py`): locator, sentence, key, resolved source and read level, claim type, the minimum read
  level for it, and verdict `unresolved`. `\cite{a,b,c}` gives one row per key with one locator and group id. A
  citation closing the last sentence of a paragraph is `paragraph_level`: the reader may extend its scope to the
  paragraph. Sentences end at `. ! ?` and at `。！？`, never at a listed abbreviation; a heading, `\begin`/`\end` of a
  non-math environment or `\item` opening a line ends the paragraph and never feeds the claim type. `\nocite` cites
  no sentence: its keys get no row and are named in the notes.
- **Claim types** come from `assets/citation-claim-policy.json` (edit it or pass `--policy`; no code change). The
  pre-filled type is `heuristic` (surface cues: a number with a unit, "first", 首次); when cues of several types fire,
  all are listed in `claim_type_candidates` and the strictest (highest minimum read level) is pre-filled. The reader
  confirms or changes it. A support verdict needs `page` or `full-text`, as the
  [guide](literature-guide.md#when-to-read-this-file) says: `abstract+metadata` suffices only for `existence`, a bare
  pointer that makes no support claim, and a policy may set no level below it. Defaults and why:

  | Claim type | Minimum read level | Why |
  |---|---|---|
  | attribution (default, no cue) | `page` | the sentence attributes a finding to the source; abstracts compress and drop conditions |
  | existence ("see", "for a review, see") | `abstract+metadata` | the sentence is only the pointer; no support verdict is recorded |
  | method | `page` | the abstract names a method; its assumptions are in the body |
  | quoted-number | `page` | read where the number is stated, with its uncertainty and conditions; abstracts round and drop conditions |
  | comparison-interpretation | `full-text` | conditions and caveats are spread over the paper |
  | priority | `full-text` | the source's own scope must be read, and a search record is needed ([positioning](literature-review.md#positioning-output)) |

- **Read needed.** A row whose source was read below its level is `read-needed`; a key in no record is
  `source-not-found` (never filled from memory). Exit 3 while any remain, and exit 3 (`incomplete`, "no citing
  sentence found") when the drafts give no row, and while an `\input`, `\include` or `\subfile` target is not a DRAFT
  (listed in `not_followed`): included files are not followed, so name each section file.
- **Verdicts.** The script never writes `supported`. A reader records supported, partially supported, unsupported or
  unresolved per `row_id` in the [claim-evidence matrix](claim-evidence-mapping.md#rows-from-the-citation-context-audit).
- **Unsourced statements.** Sentences with no citation and no artifact link (`\ref`, a result macro) that match a
  policy cue ("is expected", 預期) are listed as `heuristic` candidates; no recall or precision is claimed.
- **Report.** A separate JSON report (`schema_version` 1.1.0, `assets/citation-support-report.schema.json`), not
  `literature-record` fields: the record's claim types are a closed list and it has no verdict field, so storing rows
  there would bypass its validation.

Depth: **quick**, rows and read gaps only; **standard** (default), verdicts asked for rows whose type the policy marks
(quoted numbers, priority claims) and the unsourced candidates; **audit**, a verdict on every row and
`traceability_rows` to merge into a hep-authoring `communication` record (`--traceability` links rows to its existing
claims). Missing inputs: no record or ledger, every row is `source-not-found`; no `.bib`, keys resolve only through a
record's stored citation key; a draft in a language whose sentences end otherwise, sentences fall back to paragraphs
(say so in the report to the user); no draft, exit 2.

**Done when:** every row has a source at or above its minimum read level or is reported as read needed, and every row
the depth asks for has a reader's recorded verdict.

## Tooling note

`check_manuscript.py` checks local reference consistency; it does not establish
that a source exists, remains current, or supports a scientific claim.

**Done when:** every audited citation has a recorded lookup (source, date, read level) and a verdict, and every mismatch has a proposed correction or is marked unverified.

<a id="naming-n17"></a>
### Naming: literature record ids (N17)
- **Extractor:** `extract_names.py --surface N17` (hep-citations; inputs: literature-record artifacts: each source's ledger id and its DOI, arXiv, INSPIRE and ADS identifiers)
- **Entity kinds and level floors:** generated from `contracts/naming/surfaces.json`, not restated by hand:

<!-- naming-kinds:N17: generated from contracts/naming/surfaces.json by contracts/naming_registry.py sections; do not edit -->

| Kind | Level floor | Format | Rename policy |
|---|---|---|---|
| `record_id` | C4 | — | never |
| `doi` | C4 | `^10\.\d{4,9}/\S*[^\s.,;:]$` | never |
| `arxiv_id` | C4 | `^(?:\d{4}\.\d{4,5}\|[a-z][a-z\-]*(?:\.[A-Z]{2})?/\d{7})(?:v\d+)?$` | never |
| `inspire_id` | C4 | `^\d+$` | never |
| `ads_bibcode` | C4 | `^\d{4}[A-Za-z&.]{5}[A-Za-z0-9.]{4}[A-Za-z.][0-9.]{4}[A-Z]$` | never |

<!-- /naming-kinds:N17 -->

- **The name must say:** nothing: these ids are decided outside the project and quoted exactly
- **Rename policy:** never: a wrong identifier is corrected in the ledger by the procedure that verified it, never renamed (C4)
- **Rules:** see the registry for surface N17 (`naming.common.*`, `naming.n17.*`, `naming.cross.*`)
- **Good / bad:** `10.1103/PhysRevLett.114.171103`, `1503.04245` / a DOI with a trailing period

Procedure, levels and report: [semantic naming charter](../../hep-computing/references/semantic-naming.md).
