# Paper Structure

Detailed section-by-section guidance for the standard experimental-physics paper
backbone: Title, Abstract, Introduction, Methods, Analysis, Systematics, Results,
Summary. For how this backbone shifts for theory papers, review articles, thesis
chapters, proceedings, astroparticle/cosmic-ray papers, and statistics/ML papers,
see `paper-genre-variants.md`; for a plain-language public/outreach summary, see
`outreach-and-public-facing-summaries.md`. Read the relevant subsection rather
than the whole file when time-pressed.

## Table of contents
- [Section backbone (quick reference)](#section-backbone-quick-reference)
- [Title](#title)
- [Abstract](#abstract)
- [Abstract and title variants](#abstract-and-title-variants)
- [Argument restructuring](#argument-restructuring)
- [Introduction](#introduction)
  - [Related work and literature reviews: synthesis, not a list](#related-work-and-literature-reviews-synthesis-not-a-list)
- [Detector / Dataset / Methods](#detector--dataset--methods)
- [Analysis](#analysis)
- [Systematic uncertainties](#systematic-uncertainties)
- [Results](#results)
- [Interpretation and Discussion](#interpretation-and-discussion)
- [Summary / Conclusion](#summary--conclusion)

## Section backbone (quick reference)

A typical experimental HEP paper (PRL/PRD/JHEP style) runs, roughly (venue limits: `latex-venue-setup.md`):

| Section | Purpose | Typical length |
|---|---|---|
| Title | States the result, not the method | ≤ 15 words |
| Abstract | Self-contained summary: context, method, result, significance | 150–250 words (venue limits: latex-venue-setup.md) |
| Introduction | Physics motivation, prior measurements, what's new here | 0.5–1.5 pages |
| Detector & Dataset | What data, what detector, what luminosity/energy | 0.25–0.75 pages |
| Analysis / Event Selection | Cuts, reconstruction, background estimation | 1–3 pages |
| Systematic Uncertainties | Sources, sizes, correlations, how propagated | 0.5–1.5 pages |
| Results | The number(s), with statistical + systematic uncertainty, comparison to theory/prior results | 0.5–1.5 pages |
| Interpretation / Discussion (optional; placement by genre) | What the result constrains and under which assumptions, alternatives, limits | 0–1.5 pages |
| Summary / Conclusion | Restate result and the interpretation already made, outlook — no new claims | 3–8 sentences |
| Acknowledgments | Funding agencies, collaboration boilerplate | fixed by collaboration |

## Title

- States the *result*, not the method: "Measurement of the top-quark mass in
  ttbar events" beats "A study of ttbar events using kinematic reconstruction."
<!-- example: experiment-specific illustration -->
- Avoid acronyms unless they are field-standard (LHC, ATLAS is fine; a
  collaboration-internal acronym is not).
<!-- /example -->
- No punctuation-heavy titles ("Results, revisited: a new look at...") for
  experimental papers; theory papers have more latitude.
- Keep it under ~15 words where the venue doesn't dictate otherwise.

## Abstract

The abstract is a self-contained paper in miniature. A referee, and most readers,
decide whether to keep reading based on this paragraph alone. Structure (roughly
one to two sentences each):

1. **Context** — what physics question, in one sentence, assuming an educated
   physicist reader but not a specialist in this exact sub-topic.
<!-- example: experiment-specific illustration -->
2. **What was done** — data source, method, in the fewest words that are still
   accurate ("Using 139 fb⁻¹ of pp collisions at √s = 13 TeV recorded by ATLAS...").
<!-- /example -->
3. **The result** — the number, with uncertainty, and its statistical
   significance if relevant. This is the sentence people will quote.
4. **Significance / comparison** — how it compares to previous measurements or
   theory predictions, and why it matters.

Do not cite references in the abstract (most venues disallow it). Do not
introduce new terminology in the abstract that isn't defined in the main text.
Write the abstract *last*, after the results are final — it should never be
the place where a number is decided.

## Abstract and title variants

Use when asked to optimize a title/abstract or adapt it to a venue, audience, or
length limit. Establish the intended reader and constraints from the request;
verify current official venue rules when needed. Treat the generic conventions
above as defaults, not universal requirements. A methods paper can appropriately
foreground its method rather than a measurement.

Extract the factual core from the manuscript: question, approach, dataset/regime,
main result and uncertainty, and bounded implication. Preserve this core across
variants. If a result is missing, mark the missing input; do not invent a number or
convert a planned experiment into a completed one.

Produce meaningfully different variants only as useful or requested, such as one
for specialists and one for a broader scientific readership. Label the purpose
and give measured word/character counts when a limit applies, stating the counting
convention if ambiguous. Improve specificity and searchability with accurate field
terms, without keyword stuffing or claims of guaranteed discoverability.

Check each version against the Results and limitations: preserve qualifiers,
uncertainty conventions, tested scope, and the distinction between association
and causation or evidence and discovery. A shorter version may omit secondary
detail but must not broaden the conclusion. Recommend the version that fits the
stated constraints and explain any substantive wording tradeoff briefly.

## Argument restructuring

Use when a draft's logic or organization needs improvement; a new paper is planned
before prose instead (`paper-planning.md` for sections and floats, `paper-argument-design.md`
for the brief and the argument map). Build a reverse
outline: each paragraph/section's purpose, claim, evidence, and prerequisites.
Trace the central chain from question to method to result to interpretation using
`../../hep-citations/references/claim-evidence-mapping.md` when support is disputed, or
`logical-consistency-and-argument-uniformity.md` for a full diagnostic pass over
contradictions, fallacies, and dropped assumptions before restructuring.

Identify missing premises, circular reasoning, definitions introduced too late,
duplicated arguments, abrupt shifts, and conclusions broader than the evidence.
Distinguish a presentation gap from a missing analysis: rearranging text cannot
repair an unsupported scientific inference.

Propose a revised outline with each section's role and an old-to-new location map
for substantial moves. Put prerequisites before dependent claims while following
the target genre; a review, theory paper, and experimental report need different
structures. Preserve caveats beside the claims they qualify and avoid moving
essential evidence to supplements merely to simplify the narrative.

If editing is requested, make the structural changes, repair transitions and
cross-references, and preserve supported technical content and author voice.
Flag required evidence or author decisions rather than supplying invented bridges.
Deliver the revised draft/outline with a brief explanation of the consequential
moves and remaining logical gaps.

## Introduction

- Open with the physics motivation in 2-4 sentences: why does this measurement or
  calculation matter, aimed at a broad-but-expert reader.
- Summarize the state of the art: what has been measured/calculated before, with
  citations, and what its limitations were (precision, assumptions, energy regime).
- State explicitly what this paper adds that is new — do not make the reader infer
  it from the rest of the paper.
- Position the paper from the hep-citations positioning output (gap type, closest prior results, priority-claim
  verdicts: [positioning output](../../hep-citations/references/literature-review.md#positioning-output)) or a
  literature record; without either, write `[CITATION NEEDED: ...]` and hand the sources to hep-citations. Priority
  words ("first", "most precise") still need a positioning verdict.
- End with a one-sentence roadmap only if the paper is long or has an unusual
  structure; for a 4-page PRL this is often unnecessary.
- Avoid a literature-review tone that reads as padding — every citation here should
  be doing work (establishing precedent, motivating the measurement, or setting up
  a comparison used later in Results).

### Related work and literature reviews: synthesis, not a list

This is the home of the prose of a related-work passage, a review section or a review article's body. What it rests
on comes from hep-citations: the comparison matrix, the gap type, the closest prior results with their read levels
and the verdict on every priority claim ("first", "most precise") are built there
([literature review](../../hep-citations/references/literature-review.md)); write from that record, never from memory.

**Organize by one principle** and keep it through the section:

- *Thematic* — group by sub-question or physical effect, whatever the date. The default for most related-work
  sections and reviews.
- *Chronological* — when understanding evolved in a clear sequence; each transition must say *why* the field moved
  on, or it reads as "and then X happened".
- *Methodological* — group by technique (cut-based, multivariate, unfolding-based) when the paper's own contribution
  is a method compared with earlier ones.

In a paper's Introduction keep it short: it sets up what is new here, not an exhaustive survey. A review article's
structure is in `paper-genre-variants.md`.

**Synthesize.** A paragraph groups papers by what they share or where they disagree and states the takeaway; it does
not narrate a bibliography in citation order.

> **List (avoid):** Smith et al. measured X using method A [1]. Jones et al. later measured X using method B [2].
> Lee et al. extended this to a wider energy range [3].
>
> **Synthesis (prefer):** Two independent measurements of X, using different methods [1, 2], agree within
> uncertainties, and an extension to a wider energy range [3] found no significant energy dependence — together they
> establish X as largely constant over the range relevant here.

(Synthetic illustration.) "Agree within uncertainties" is a compatibility statement: write it only when
hep-statistics or the cited papers establish it. End the passage with the gap the matrix identified, in one or two
sentences tied to what this paper does about it; a gap never addressed later reads as an unfulfilled promise.

Writing pitfalls:

- **Citation stuffing** — four or more references for an uncontroversial statement with no differentiation; cite the
  one or two most relevant, or say briefly how the grouped papers differ.
- **A review as a to-do list** — if a paragraph could be replaced by "see refs. [1-8]" without losing information, it
  is not yet synthesis.
- **Unsupported superlatives** — "first", "most precise", "widest range" only as far as the recorded priority-claim
  verdict allows; an unresolved verdict means the word goes or is scoped ("the first measurement above X in the
  sources searched").

Depth: **quick** (one paragraph from records already read: one principle, synthesized, the gap); **standard** (the
section, every sentence citing what it rests on, each comparison checked against the matrix's declared-field flags);
**audit** (also the citation-context audit of hep-citations on the finished text). Missing inputs: without a
literature record or matrix, draft the structure with `[CITATION NEEDED: ...]` markers and hand the sources to
hep-citations; without a priority-claim verdict, drop or scope the superlative; for a non-English draft, apply the
same rules in its language.

**Done when:** the passage follows one organizing principle, every paragraph states a takeaway, every citation comes
from a record, and every superlative matches a recorded verdict.

## Detector / Dataset / Methods

- State the experiment/detector, the dataset (collision energy, integrated
  luminosity, run period), and any triggers or preselection, in enough detail that
  an expert in the field could judge whether the dataset is adequate — not enough
  to re-derive the detector design.
- For theory/phenomenology papers, this section becomes "Methods" or
  "Theoretical Framework": the model, approximations, and tools (generators,
  codes) used, with version numbers and citations.
- Cite the detector paper and any relevant Monte Carlo generator papers here, not
  scattered through the analysis section.

## Analysis

- Describe the event selection / calculation pipeline as a narrative, not a list
  of every cut ever tried — the reader needs the selection that produced the final
  result, plus enough of the *why* to trust it (e.g. "electrons are required to
  have pT > 25 GeV to suppress QCD background, as validated in Sec. X").
- State background estimation methods explicitly, including whether they are
  data-driven or simulation-based, and validate with a control region if one
  exists.
- Use a cutflow table when it clarifies rather than clutters — see
  `figures-and-tables.md`.
- Keep derivations that are standard (well-known formulas, standard fit
  functions) brief with a citation; reserve full derivation space for anything
  novel to this paper.

## Systematic uncertainties

- Organize by source (detector calibration, theoretical modeling, background
  estimation, luminosity, statistical) not by which cut they affect.
- State how each systematic was evaluated (envelope of variations, alternate
  generator comparison, data/MC scale factor uncertainty propagated) — "assigned
  as X%" without justification invites referee pushback.
- Summarize in a table (source → size → whether correlated across bins/channels)
  even if the accompanying text is short.
- Distinguish clearly, in both text and any result quoted, statistical vs.
  systematic uncertainty (e.g. `125.3 ± 0.4 (stat) ± 0.6 (syst) GeV`).

## Results

- Lead with the headline number, stated plainly, before any supporting plot
  discussion.
- Compare explicitly to the Standard Model prediction or the previous best
  measurement — quote the pull/tension in standard deviations from the
  hep-statistics artifact or the cited source (never computed in prose; see
  [Interpretation and Discussion](#interpretation-and-discussion)) if that's the
  relevant metric, and avoid over- or under-stating significance (see
  `scientific-style.md` for phrasing conventions around "evidence" vs.
  "observation" vs. "excess").
- If there are multiple channels/bins, a summary figure (often the paper's
  Figure 1 candidate) usually communicates more than a results table alone —
  but include both if space allows.

## Interpretation and Discussion

What a result means: what it constrains, under which assumptions, against which alternatives. The wording ("proves",
"confirms", "consistent with", compatibility and tension words) has its home in `scientific-style.md`
([Interpretation wording](scientific-style.md#interpretation-wording)).

**When:** any text that says what a result implies: a Discussion or Interpretation section, Results that interpret,
a thesis chapter's discussion, conclusions, the last sentence of an abstract. Not for a methods paragraph; a
translation keeps the source's wording.

**Inputs:** the result with its status (an artifact or the user's numbers); predictions from a hep-theory artifact
(`prediction`, `theory-spec`) or a cited source; compatibility, significance and model-comparison numbers from a
hep-statistics artifact (`statistical-result`, `comparison-spec`) or the cited source; the claims and assumptions of
the paper plan when one exists ([planning](paper-planning.md)). Interpretation words follow the number and point to
where it is shown (the significance or comparison table).

**Layers, in order:**

1. *What is measured*: the result, its uncertainties, its regime (range, period, selection, model used to extract
   it) and its status (preliminary, internal, published). For a theory or phenomenology paper: the calculated
   result, its order and its validity domain.
2. *Comparison with predictions*: each prediction named with its source and the conventions it is compared under
   (like with like: papers guide rule 5), with the compatibility number from hep-statistics. Without that number,
   give the values side by side with their uncertainties and conditions, and a
   `[VALUE NEEDED: compatibility (hep-statistics)]` marker with the request in `unresolved_inputs`. If the paper goes
   out without the number, the values stand side by side with no agreement word.
3. *What is constrained or excluded, and under which assumptions*: the model, parameter point, priors, and the
   set-up the model needs (for cosmic rays, propagation or modulation); the constraint holds inside the tested range only.
4. *Alternative explanations and what would distinguish them*: every alternative the inputs name or imply
   (instrumental, background, astrophysical, another model), each with the observable or study that would separate
   it. An instrumental alternative not yet excluded is stated as open.
5. *Limits of the interpretation*: where it is model-independent and where it starts to depend on a model, the
   studies still open, and what the paper does not claim.

**Placement by genre** (venue and collaboration style decide in the end; [genre variants](paper-genre-variants.md)):

| Genre | Where the interpretation goes |
|---|---|
| Collider measurement or search | comparison with predictions in Results; model constraints in an Interpretation section; no Discussion required |
| Neutrino oscillation | usually the collider pattern |
| Rare-event search | the limit's interpretation in Results or a short Interpretation section |
| Cosmic-ray and astroparticle papers, their theses | usually a Discussion |
| Theory and phenomenology | a Discussion, or a Conclusions section that holds the interpretation |
| Letter | folded into Results |

New interpretation lives in that section. The Summary, the conclusions and the abstract restate it with its
assumptions and status; they never add interpretation the section does not make. Where the Conclusions hold the
interpretation (a theory paper without a Discussion), they are that section: they follow the layers above, and only
the abstract restates them. The questions referees in a field
ask are in [astroparticle papers](astroparticle-and-cosmic-ray-papers.md#interpretation-questions-referees-ask) and
[statistics and ML papers](statistics-and-ml-papers.md#interpretation-questions).

**Depth:** *quick* (a paragraph or an abstract sentence: layers 1, 2 and 5, one sentence each); *standard* (a
section: all five layers); *audit* (also each interpretation sentence linked to its artifact or source, and a read
against hep-review's [manuscript card](../../hep-review/references/domains/manuscript.md)). **Missing inputs:** no
prediction artifact or source, name the prediction `[CITATION NEEDED: ...]` or request it from hep-theory and write
no agreement word; no compatibility number, the side-by-side wording above and a request to hep-statistics in
`unresolved_inputs`; no venue, the genre default above; a non-English draft, the same layers and wording rule in its
language.

**Done when:** every interpretation sentence names its measured input, the source of its comparison number and its
assumptions; the alternatives the inputs imply are named with what would separate them; no compatibility, σ or
p-value is computed in prose; and the Summary adds no interpretation the section lacks.

## Summary / Conclusion

- Restate the result in one or two sentences, without new numbers not already
  given in Results.
- One sentence on implications, restating the Interpretation or Discussion with
  its assumptions (no new interpretation here) and, optionally, one on outlook (what would improve it — more data, next-gen
  detector). Do not oversell; referees notice.
- No new citations here except perhaps a forward pointer to planned/ongoing work.

For theory papers, review articles, thesis chapters, proceedings, and the
astroparticle/statistics-ML variants of this backbone, see
`paper-genre-variants.md`. For a plain-language public/outreach summary, see
`outreach-and-public-facing-summaries.md`.

**Done when:** every section of the backbone is present or deliberately omitted, and the abstract's numbers match the results.
