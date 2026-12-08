# Paper planning

How a paper, a thesis chapter or a proposal is planned before prose and kept as a plan file beside the draft. This
file holds the plan file's format and its checker; the content plan and the section plan that fill it are added in a
later release. Length limits come from `latex-venue-setup.md`, never from memory; stage rules from
`collaboration-results-lifecycle.md`.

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
or percentage of a result, so it cannot become a second source of truth: the schema refuses a decimal number, a
percentage, an uncertainty, an exponent form, an integer with a unit or count word (125 GeV, 17 events) or a siunitx
command in free text (section titles and aliases included; a heuristic pattern: a year or Run 2 passes), an id that
is or starts with a number form (2.3pb, sigma=3.2), and any number outside the length budget and the budget shares. Claim ids link to the `communication` record without copying it.

**Checker.** `scripts/check_paper_plan.py` validates the shape first and refuses an invalid plan (exit 2) before any
mode runs. Modes, each run on the parts it needs (a mode whose part is absent is reported as not run, exit 3):

- `plan-structure` (sections): planned sections present and in order; each section's length against its budget
  share, counted as words, one unit per CJK character and one per inline formula (the report states the
  convention); floats in the planned section, supplement floats absent from the manuscript. LaTeX is read through
  its literal includes; Markdown by headings and pandoc-crossref labels.
- `content-coverage` (a blueprint type and the project): per blueprint item, the artifacts, `communication` claims and
  record fields that satisfy it by the kinds and fields the blueprint declares (`satisfied_by`); items with none and
  the owner skill to ask; items whose only evidence carries a status the intended stage cannot show
  (`assets/paper/stage-rules.json`, encoded from `collaboration-results-lifecycle.md`, which stays the home of the
  rules). Matching reads declared kinds and fields, never text, and says nothing about adequacy.
- An argument-map mode for `claims` and `assumptions` follows in a later release; until then they are checked for
  shape only.

Findings are advisory and never change the exit code; each is labelled (`declared-fields` or `counted`).
Manuscript-only checks (float references, definitions before use, numbers of the abstract and conclusions absent from
the body) are `check_manuscript.py --structure`; glossary-driven terminology is `check_terminology.py`.

**Depth.** Quick (a sentence, a caption, one section): no plan file; `check_manuscript.py --structure` at most.
Standard (a paper, thesis chapter or proposal): a plan with `sections`, checked with `plan-structure`. Audit: also
`content`, `intended_stage` and `content-coverage` against the blueprint.

**Missing inputs.** No artifacts: `content-coverage` lists every declared item as unsatisfied with its owner skill, and
every number in the draft stays `[VALUE NEEDED]`. No `communication` record: claim and field matches are empty and the
report's counts say so. No venue limit: omit `length_budget.total`; shares are still compared with each other. A
non-English draft: give translated headings as `aliases`; counting follows the stated convention. No blueprint type:
`content-coverage` cannot run (exit 2); choose a type or skip the mode.

**Done when:** the plan validates, every requested mode ran or its absence is explained, and every finding is resolved
in the draft or recorded in the plan as an author decision.
