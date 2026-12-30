# Reviewer-style assessment

Use for a referee-style read of a manuscript (the user's own paper, paper section, thesis chapter or note), a
submission-readiness review, a recorded manuscript review, or a mock referee report on someone else's paper. For
responding to actual reviews, use `submission-and-peer-review.md`. Identify the manuscript version and the review
scope first. Apply a venue's rubric when provided; retrieve current official criteria if venue-specific scoring is
needed.

The review questions have one home: hep-review's [manuscript card](../../hep-review/references/domains/manuscript.md)
(argument and numbers, what referees and editors press on, inference patterns) and
[citations card](../../hep-review/references/domains/citations.md) (each citing sentence against its source at the
required read level). What counts as a finding, a query or an observation, also in a quick read:
[classes](../../hep-review/references/evidence-and-adjudication.md#finding-query-or-observation); which rows apply:
[triage](../../hep-review/references/workflow-and-tiers.md#triage-of-the-card-rows-before-step-3). This file is the hep-authoring route to them and never restates them. Whether the analysis
behind the text is right is the owner skill's ([analysis soundness](../../hep-review/references/domains/manuscript.md#analysis-soundness-is-not-this-cards)).
The independent-review mechanism (`independent-review.md`, its lens engine and `scripts/review.py`) reviews design
notes, handover notes and other plain-text deliverables, not manuscripts.

## Choose the depth

| Depth | When | How | What may be said |
|---|---|---|---|
| R0 referee-style read | a quick look, "what would a referee say", no record asked for | read the manuscript in the conversation, with the two cards as the checklist ([the review read](#the-review-read)); nothing stored | concerns and open questions; **never a no-defect summary** |
| R1 recorded review | the user asks for a record: a self-review or a pre-submission check to keep | load hep-review; its obligations come from the two cards plus owner-card obligations for the analysis behind the text (statistics, computing, detector; theory, measurement and ML are recorded card gaps) | what hep-review's report says |
| R2 independent review | a pre-submission review by fresh-context reviewers who did not write the text | as R1, with the R2 floor per obligation (hep-review's workflow) | what hep-review's report says |

- **The tier is the kernel's.** At R1 and R2 the achieved tier is computed by hep-review from its records; quote it
  from the report, never declare it, and when it is below the target give both with the reasons. Manuscript review
  has no measured capability claim in hep-review's [support matrix](../../hep-review/references/support-matrix.md):
  the report says so and never presents a manuscript review as evaluated.
- **LaTeX** goes to hep-review as source: `snapshot` brings the literal `\input`/`\include` files and an experimental
  plain-text view; findings cite source file and line. There is no PDF mapping: with only a PDF, give R0 and ask for
  the source before R1 or R2.
- **No verdict of correctness at any depth.** Never write that the manuscript is correct, has no defects, or is ready
  to submit. R0 ends with what was checked and what was not; a no-defect sentence exists only in a hep-review report,
  with its tier qualifier in the same sentence.

**Done when** the depth is named, and at R1 or R2 the tier quoted is the one hep-review's report computed.

## Prepare the material

Run the deterministic checks before reading; their outputs are material for the reviewer, never findings or
verdicts by themselves:

- `check_manuscript.py --main MAIN.tex --numbers --structure` (references, labels, keys; a quantity that differs
  between abstract, body, tables and conclusions; floats, definitions before use, abstract and conclusion numbers
  absent from the body). `--structure` also reads a Markdown draft.
- With a plan file: `check_paper_plan.py` ([planning](paper-planning.md)).
- The citation-context rows: load hep-citations for its citation-context audit (`audit_citation_support.py`: one row
  per citing sentence and key, with the read level its claim type needs; never a support verdict).
- Gather what the numbers and citations are checked against: the result artifacts the text cites and the
  `communication` record; the literature records and ledgers; the hep-citations positioning or comparison output,
  if one exists.

**Done when** each check that applies was run or is named as not run, and each input below is present or listed as
missing.

## The review read

Read in this order, so a defect that crosses sections is followed to its source:

1. **Abstract and conclusions first.** List their claims and numbers; trace each to the body result, table or figure
   and to its artifact. A number that differs, a claim the body never makes, a qualifier or status the body attaches
   and the summary drops (regime, model, assumption, preliminary) is a concern.
2. **Strength words against numbers.** Significance, limit and interpretation words against the number, its status
   and local or global significance: rules in `scientific-style.md`.
3. **The chain.** Follow each abstract and conclusion claim back through the manuscript card's inference patterns
   (a cross-check validating more than it varies, a "prediction" that was in the fit, diagonal uncertainties under
   correlated systematics, agreement read as confirmation, a null result read beyond its sensitivity).
4. **What referees press on.** The card's rows (`ms-syst` to `ms-open`): a row that applies and is not stated is a
   concern; a row that does not apply to the genre is skipped with the reason.
5. **Citations.** Every citing sentence that carries a number, a comparison, an interpretation or a priority claim,
   against its source at the read level required. A source read below that level is "read needed", not a concern
   against the author.
6. **Prior work and priority.** "First", "most precise" and like claims need a hep-citations positioning verdict;
   omitted or superseded prior results and unfair comparisons come from its comparison output.

**Done when** every abstract and conclusion claim has been traced, and every step above has concerns or a line saying
what was checked.

## Missing inputs

- **No result artifacts:** numbers are checked only against each other (abstract, body, tables, captions); the check
  against an artifact is listed as not done, naming the artifact, never matched against memory.
- **No literature records:** citation support, prior-work and priority questions are listed as not checked and handed
  to hep-citations; no novelty judgement is made.
- **No venue:** length and format limits are not checked; genre conventions are judged against the field's.
- **A non-English manuscript:** read in its language; the report in the user's language; identifiers in English.

**Done when** every missing input is named next to the questions it leaves open.

## Mock referee report on someone else's paper

The same card questions serve as the referee's questions. It is a judgement, not a recorded review, unless the user
asks for a record (then R1 through hep-review, with the paper as material). When a point needs a recorded review of
the underlying analysis or code, hand it to hep-review; when it needs only a judgement, hand it to the owner skill
(for example hep-statistics).

Begin with a neutral account of the question, contribution, and evidence, then identify substantive strengths.
Assess central validity, novelty relative to verified prior work, comparison fairness, uncertainty, reproducibility,
scope of conclusions, and clarity. Use `../../hep-citations/references/claim-evidence-mapping.md` for disputed
conclusions and `../../hep-citations/references/reading-papers.md` for domain-specific checks rather than duplicating
audits. Novelty judgments require comparing relevant primary sources. If that literature has not been checked,
qualify the judgment rather than declaring the result unoriginal. Do not invent reviewer quotations, venue
requirements, or acceptance probabilities. Provide a recommendation or score only when requested or required by the
supplied rubric, together with confidence and limits of the review.

**Done when** the report is framed as a judgement (or, on request, an R1 record) and every card question that applies
was asked.

## Classify and report (all depths)

Classify concerns by consequence:

- Major: threatens a central inference, leaves a necessary comparison unresolved,
  or prevents assessing the claimed contribution.
- Minor: local ambiguity, presentation problem, or correction that does not change
  the central inference.

For each concern give a precise locator, evidence or reasoning, why it matters,
and the smallest action that would resolve it. Distinguish a demonstrated defect
from a question for the authors; unclear prose is a clarity remark, not a defect. Separate necessary validation from
interesting future work; avoid demanding an unrelated new research program.

Deliver a concise contribution summary, strengths, prioritized concerns, and
actionable author questions. State whether supplements, code, result artifacts and external
literature were inspected; do not imply they were reviewed when unavailable.

**Done when:** every point names its location in the manuscript, its severity and a concrete request, and the report
states the depth and what was not checked.
