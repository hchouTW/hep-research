# Paper planning

How a paper, a thesis chapter or a proposal is planned before prose and kept as a plan file beside the draft: the
content plan (what the paper contains and where), the paper plan (sections, floats, claims per section) and the plan
file with its checker. The argument map that completes the plan, and the brief it serves, are in
[argument design](paper-argument-design.md). Length limits come from `latex-venue-setup.md`, never from memory; stage
rules from `collaboration-results-lifecycle.md`.

Planning order for a paper: inventory → brief → placement → paper plan → argument map → drafting → revision passes →
checks (`check_manuscript.py --structure`, hep-citations's citation-context audit, `check_paper_plan.py`). A sentence,
a caption, a local edit or one section skips the plan by rule; see each section's depth line.

## Content plan

Decide what the paper contains before deciding how it reads. The result is the `content` part of the plan file.
The failures this prevents: every artifact in the folder lands in the main text; an internal result reaches a public
draft; a study the paper type needs is missing and the prose papers over it; the data-availability statement is
forgotten.

**Depth.** Quick (one section): skip the inventory; list only the artifacts the section cites. Standard (a paper,
thesis chapter or proposal): steps 1–6. Audit: also run `check_paper_plan.py --mode content-coverage` with the
blueprint type and `intended_stage`, and resolve each finding.

1. **Inventory.** List every candidate item as a `content.items` entry: each result artifact in `artifacts_dir`, each
   claim of the `communication` record, each figure and table the user lists, each cross-check and systematic study.
   Give its `kind`, its `artifact_id`, `claim_id` or `citation_key`, the blueprint item it serves, and its `stage`
   (internal, approved preliminary, approved for publication, published; `collaboration-results-lifecycle.md`). Copy
   no value: the artifact holds the number and its status labels. An item the user names but no artifact holds gets
   an entry without `artifact_id`, and its number stays `[VALUE NEEDED]`.
2. **Placement, after the brief.** For each item choose `main`, `supplement`, `appendix`, `companion-paper`,
   `data-record` (HEPData or a repository) or `omitted`, with a `reason` tied to the brief and the blueprint
   (`undecided` until then). Rules:
   - **Stage.** An item is placed only in documents whose target stage the lifecycle allows for it: an internal result
     may appear in an internal note or a draft for collaboration review, never in a public preprint or a journal
     submission (`content-coverage` reports `content.item_stage_not_allowed`). Flag such an item to the user; do not
     drop it silently.
   - **Evidence first.** The main text carries the evidence for the central claim. Secondary checks do not crowd it
     out: cross-checks and stability studies go to one summary table or figure, an appendix or the supplement
     (`supplementary-material-planning.md`), unless the brief needs one to answer a named objection. A result outside
     the brief's claim goes to a companion paper, a data record or `omitted`, each with its reason.
   - **Never omitted to simplify the story:** contradicting evidence, a cross-check that disagrees, and caveats that
     change what the claim means. Each stays where a reader judging the claim sees it.
3. **Required-content gaps.** A blueprint item with no supporting artifact (`content-coverage` lists it with its owner
   skill) becomes a request before drafting, never prose: in `unresolved_inputs`, to hep-measurement for a missing
   study, hep-statistics for a missing interval or correlation matrix, hep-detector for a missing performance number.
   Record it as an `open_markers` entry (`[VALUE NEEDED]`, `handed_to` the owner skill) and keep the marker visible in
   any draft written meanwhile. Which analysis to run is decided by those skills, not here.
4. **Publication unit.** State the options and their consequences, and let the user decide: one paper; a Letter with a
   companion paper; results split across papers. Each unit has a self-contained central claim; no result is published
   twice; units cross-reference each other; each unit meets the lifecycle's stage rules. Record the choice in
   `content.publication_unit`; the relation between a Letter and its companion and the duplicate-publication
   disclosure are `multi-venue-reformatting.md`'s.
5. **Venue fit.** Judge fit from the venue's own published scope and article-type criteria, recorded with URL, date
   opened and read level in `content.venue`; never from memory. The length limit comes from `latex-venue-setup.md` into
   `length_budget.total`; without a source, leave `total` out and mark the limit `[VALUE NEEDED]`.
6. **Data availability, planned up front.** List which tables go to HEPData or a repository (`render_results.py`
   writes the records), which code or configuration is released, and what the availability statement will say. Each
   is a content item (`data-record` for the tables). A plan for a public paper always has a data-availability item,
   `undecided` when the release is not settled, so the draft carries a visible placeholder section rather than none.
   Drafting the statement is `citations-and-bibliography.md` ("Availability statements").

**Missing inputs.** No artifacts: work from the user's list, mark every number `[VALUE NEEDED]`, and expect
`content-coverage` to list every declared item as unsatisfied. No `communication` record: items by artifact id only,
and claim-based placement waits for the record. No blueprint type: take the closest genre from
`paper-genre-variants.md` and say that coverage was not checked. No venue: skip venue fit and the length limit, and
say so. A non-English draft: the plan's prose is in the user's language; ids, enum values and file names stay English.

**Done when:** every candidate item has a placement with its reason, no item is placed beyond its stage, every
required-content gap is a request to its owner skill, the publication unit is the user's choice, and data
availability has an item.

## Paper plan

Plan the sections before prose, from the brief and the chosen blueprint. The result is the `sections` part of the plan
file; it replaces a free-form skeleton for a paper. The failures this prevents: the abstract or conclusions state a
claim no body section makes; the abstract uses a symbol or acronym it never defines; a float is never referenced, or
first referenced out of order.

**Depth.** Quick (one section): no plan; one-sentence placeholders per paragraph at most. Standard (a paper, thesis
chapter or proposal): the plan below, checked with `--mode plan-structure` once a draft exists. A thesis built from
papers: `thesis-by-publication-assembly.md`; each included paper is one entry, and only the framing chapters are planned
in full. Audit: also `--mode content-coverage` against the blueprint (see the plan file and its checker below).

1. **Floats first.** List the figures and tables before the sections: one message per float (`floats[].message`), in
   the order the narrative needs them, `main` or `supplement` (`supplementary-material-planning.md`), and the artifact
   behind each (`artifact_id`). A float whose message no section needs is a placement question (Content plan step 2),
   not a figure to keep.
2. **Sections in order**, with appendices. For each: `role` (one line: what the reader learns here), the `claims` it
   carries (`communication` claim ids when a record exists), the `artifacts` and `floats` it uses, the `citations` it
   needs (resolved keys, or an `open_markers` entry `[CITATION NEEDED]` handed to hep-citations), its `budget_share` of
   `length_budget`, its `prerequisites` (definitions, notation, detector or method facts it relies on, each introduced
   in an earlier section or in itself) and its `status` (`planned`, `drafted`, `checked`).
3. **Abstract and conclusions carry no new claim.** List their claim ids, and check that each is carried by a body
   section. A statement planned only for the conclusions (an explanation, a "does not require" conclusion, an
   alternative named for the first time) is first given to the body section that argues it, or dropped. Their
   qualifiers follow the claims they summarise (argument design, "Qualifiers travel").
4. **The abstract stands alone.** Its `prerequisites` list every symbol and acronym it uses; each is defined in the
   abstract itself or replaced by words. A symbol that means two things in the paper (σ for a cross section and for a
   significance) gets one meaning in the abstract.
5. **The plan is the state of the job.** A long or multi-session job reads the plan first, continues at the first
   section not `checked`, and updates the plan as it goes: statuses, and the `open_markers` still in the draft. A
   section becomes `checked` only after `check_manuscript.py --structure` and `--mode plan-structure` ran on it and
   their findings are resolved or recorded as author decisions.
6. **No contract change.** Claim ids link to the `communication` record without copying it; the plan stays beside the
   draft, not in `artifacts_dir`.

The template `assets/paper/paper-plan-template.json` (with its rendering `paper-plan-template.md`) has a synthetic
plan in this shape to copy.

**Missing inputs.** No brief: write it first (argument design). No blueprint: take the backbone of
`paper-structure.md` or the genre's variant in `paper-genre-variants.md`. No artifacts: floats are planned without
`artifact_id`, their numbers `[VALUE NEEDED]`. No venue limit: leave `length_budget.total` out; shares still apply.
A non-English draft: give the translated headings as `aliases`.

**Done when:** every section has a role, its claims, floats and citations (or open markers) and a status; every float
has one message and an artifact or a marker; the abstract and conclusions carry only claims a body section carries;
and the abstract's symbols are defined in it.

## The plan file and its checker

**Where.** `paper-plan.json` beside the draft, with an optional Markdown rendering for reading (paper-plan.md, made
from the JSON and never edited on its own). It is a working document, not a result: it never goes into
`artifacts_dir`, is not an artifact type, and `contracts/validate.py` does not read it. The format is
`assets/paper/paper-plan.schema.json` (`schema_version` 1.0.0).

**Shape.** Every part is optional, so a plan grows with the work:

| Part | Holds |
|---|---|
| `content` | the inventory and placement decisions: per item its artifact id, `communication` claim id or citation key, the blueprint item it serves, its result stage and its placement (main, supplement, appendix, companion paper, data record, omitted, undecided) |
| `sections` | the ordered sections: id, title and aliases (a translated heading), role, claim ids, artifact ids, citation keys, floats (label, artifact id, main or supplement), prerequisites, budget share, and a `status` (planned, drafted, checked) |
| `claims`, `assumptions` | the argument map: claim nodes with their support by id, qualifiers and rebuttals; assumptions with where they are stated and which claims use them |
| `open_markers` | `[VALUE NEEDED]`, `[CITATION NEEDED]`, `[WARRANT NEEDED]` with their section and the skill they were handed to |

Top-level fields name the draft, the blueprint type (`assets/paper-blueprints.json`), the intended stage, the
`communication` record and the length budget (total, unit, counting convention, tolerance).

**Ids, never numbers.** The plan refers to results, citations and claims by id only. It holds no value, uncertainty
or percentage of a result, so it cannot become a second source of truth. The schema guards this with a heuristic
pattern, not a guarantee (a number written in words passes): free text may not carry a decimal number, a percentage,
an uncertainty, an exponent form, name = number, an integer with a unit or count word (125 GeV, 3-sigma, 17 events) or
a siunitx command; a year or Run 2 passes, and a section title or alias may name an integer run condition (13 TeV). An
id may not be or start with a number form (2.3pb, sigma=3.2) nor carry a percentage or a decimal with a unit; the
draft and record paths are plain paths; numbers stand only in the length budget and the budget shares. Claim ids link
to the `communication` record without copying it.

**Checker.** `scripts/check_paper_plan.py` validates the shape first and refuses an invalid plan (exit 2) before any
mode runs. Modes, each run on the parts it needs (a mode whose part is absent is reported as not run, exit 3; an
option of a mode not requested is refused, exit 2):

- `plan-structure` (sections): planned sections present and in order; each section's length against its budget
  share, counted as words, one unit per CJK character and one per inline formula (the report states the
  convention); floats in the planned section, supplement floats absent from the manuscript. LaTeX is read through
  its literal includes; Markdown by headings and pandoc-crossref labels.
- `content-coverage` (a blueprint type, with `--blueprint-variant` one of its variants, and the project): per
  blueprint item, the artifacts, `communication` claims and record fields that satisfy it by the kinds and fields the
  blueprint declares (`satisfied_by`); items with none and
  the owner skill to ask; items whose only evidence carries a status the intended stage cannot show
  (`assets/paper/stage-rules.json`, encoded from `collaboration-results-lifecycle.md`, which stays the home of the
  rules; evidence with no status label counts like caution). Matching reads declared kinds and fields, never text,
  and says nothing about adequacy.
- `argument` (claims, assumptions): the two structural checks of the argument map, described in argument design
  ("Checking the map"): every abstract and conclusion claim (else every top-level claim, else every claim) reaches
  evidence leaves without a cycle (a cycle elsewhere in the map is reported too), and carries the
  qualifiers and statuses of what it rests on or an explicit removal entry; with a `communication` record, the
  claim ids exist there. It shows that the map is consistent, not that the argument is sound.

Findings are advisory and never change the exit code; each is labelled (`declared-fields` or `counted`).
Manuscript-only checks (float references, definitions before use, numbers of the abstract and conclusions absent from
the body) are `check_manuscript.py --structure`; glossary-driven terminology is `check_terminology.py`.

**Depth.** Quick (a sentence, a caption, one section): no plan file; `check_manuscript.py --structure` at most.
Standard (a paper, thesis chapter or proposal): a plan with `sections`, checked with `plan-structure`, and `claims`
checked with `argument`. Audit: also `content`, `intended_stage` and `content-coverage` against the blueprint.

**Missing inputs.** No artifacts: `content-coverage` lists every declared item as unsatisfied with its owner skill, and
every number in the draft stays `[VALUE NEEDED]`. No `communication` record: claim and field matches are empty, the
argument mode skips the claim-id check, and the report says so. No venue limit: omit `length_budget.total`; shares are
still compared with each other. A non-English draft: give translated headings as `aliases`; counting follows the
stated convention. No blueprint type: `content-coverage` cannot run (exit 2); choose a type or skip the mode.

**Done when:** the plan validates, every requested mode ran or its absence is explained, and every finding is resolved
in the draft or recorded in the plan as an author decision.
