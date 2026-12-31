# Technical reports

How to write a technical report on one result, on several, or on all the work done. A report is good if its reader can
act on it, follow it and recompute it; completeness alone is not the aim. Papers are planned with
[paper planning](paper-planning.md) instead.

Files: the [LaTeX skeleton](../assets/paper/technical-report-skeleton.tex), a
[worked example](../examples/technical-report/) (read only when needed) and the format of the
[work notes](../../hep-computing/references/work-notes.md).

## Working order

A report on a single topic needs this section, the next three and the
[new reader's questions](#questions-for-a-new-reader). [Whole work](#report-on-a-whole-piece-of-work) is for
a report on a whole piece of work, [the last section](#languages-formats-and-limits-set-by-the-user) for special wishes
of the user.

1. **Record** while working, in the work notes, if notes exist or the user asked for a full report at the start.
2. **List the main results**: what the report exists to deliver, plus decisions that shaped later work. A result with a
   number, method or check of its own is a main result; descriptions of the sample or set-up, ranges of validity and
   values inserted into a formula belong to the result they serve. Inputs made in this work are argued too, either as
   main results or, grouped, where they are used; otherwise the missing argument only moves into the inputs.
3. **Ask the [questions by result type](#questions-by-result-type)** for each result, before writing. They find the
   faults; the seven items only show where the argument stands.
4. **Write** one main result at a time, the summary last. For large work, fix main results, symbols and shared
   assumptions first; topics can then be written in separate sessions.
5. **Check** with the available scripts and a [new reader](#questions-for-a-new-reader). Then **cut**: remove what a
   reader does not need to follow, repeat or judge a result.

## What every main result needs

| Item | Sufficient when |
|---|---|
| 1. Question | the reader knows what the result answers |
| 2. Inputs and assumptions | the values are printed, per bin, unit or option, so that a reader can recompute from the text; ranges are not enough |
| 3. Method | steps, equations, parameters and settings allow the reader to repeat it |
| 4. Reasoning | why each step follows and why the method and its assumptions hold here |
| 5. Intermediate results | the key equations, values, figures or tables between input and result are shown |
| 6. Checks | what was checked, with what outcome, and what was not |
| 7. Result and limits | the result, its range of validity, and what follows from it |

**The items are a checklist, not headings.** They may stand together in a paragraph or a table; a minor result may need
three sentences.

**Complete**

- "It was calculated", "it can be shown", "the standard method was used" do not complete an item. A standard method may
  be cited, with settings and why it applies.
- Item 5 is not applicable only if nothing stands between input and result. "Routine", "long" or "in the script" are no
  reasons.
- The body stands alone: symbols, defining formulas and units before use; a unit or quantity that the author inferred is
  marked. A check names what is needed to repeat it. A script or file is cited only if it is delivered with the report.

**Honest**

- Never invent a process, number or reason. If a reason, record or check is missing, say so in a plain sentence with its
  consequence ("the log gives no reason for ..."). Markers such as `[WARRANT NEEDED: ...]` are for drafts; none is left
  in a delivered report.
- Say "not in the material" when a record was not found; "not kept" or "not done" needs evidence. Look for the entry
  first, and cite it if it says something.
- Never present a later reason as the reason at the time. The author's own conclusions, estimates and recommendations are
  recognizable as such, and carry only the strength their basis allows. Before a recommendation is written, it is tried
  against every reading and case that the report leaves open.
- Where the work did not do what is asked here, say so. Writing never silently changes a result, an uncertainty or a
  criterion; an error found while writing is reported, both values are shown, and the corrected one is new work.
- Keep status labels of the sources (`synthetic`, `preliminary`, `failed` and so on). No protected or blinded value
  enters the report; a blinded result is "withheld: blinded".

**Usable**

- **The first paragraph gives the answer the reader can act on**: the result or a working verdict, also when it is
  provisional or negative. If it hangs on an open choice, recommend one reading with the reason, and give the outcome for
  each. Say which decision is needed from whom.
- The limit that could overturn a result stands with it in the summary, with the case its numbers hold for; it is
  explained once in full and elsewhere in a clause.
- Apart from the summary, each number, caveat and table appears once. No repeated template, no remarks on the writing, no
  trivial checks, no statistics that change nothing.
- Digits as far as the result supports them.
- Length follows the argument. As orientation, a small finished work with one to four main results needs at most about
  1,000 to 1,500 words, tables included, formulas not; beyond that, cut or move material to an appendix. Input tables
  there do not count.

## Questions by result type

The type belongs to each main result, not to the document. Calibrations use the analysis row, a design choice the
decision row. If no row fits, take the nearest and say what differs.

| Type | What to show | Questions to answer before writing |
|---|---|---|
| Derivation | strategy, key equations, reason and condition of each step; limits, dimensions, a numerical value | Where does each assumption enter? Is it fulfilled in the case at hand, with numbers? Does a second method share the starting equation? |
| Analysis | selection, corrections, inputs per bin, uncertainty components with correlation; closure, second method, varied conditions | Does every deviation seen in a check appear in the uncertainty budget? Is it signed or correlated? Do the checks cover the range and shape of the real data? Was the second method checked itself? What do two methods share? What was excluded, why, and is it removed everywhere? |
| Test | setup, procedure, criterion with its date and every change, outcome of every unit, attribution of failures | Is the criterion the one of the requirement? What is the count under each criterion in question, under all together, and by the version in force for each unit? Was it changed with results known? How large is the measurement error against the limit? Was there a control? Can an average hide a local fault? Are other units exposed to the same failure, and what is left without them? Could a retest settle the open cases? Do dates and durations fit? |
| Computation (simulation, numerical study, trained model) | configuration, versions, seeds, data split; convergence or learning; a known case | Does it converge? Does the test lie outside what was tuned? Which part of the result comes from the model, not from data? |
| Decision | the selection rule; every option, also rejected ones, against every requirement; reason and date | Which options pass each requirement, at the time of the decision and now? How firm is each number (measured, simulated, assumed)? Under which conditions does the requirement hold? Is the condition behind each requirement stated? What would reverse the choice? |

- An approximation is tested with numbers, or its size is estimated and the missing test named. Inputs assumed for the
  test are marked, and its equation is derived or cited.
- A difference from an earlier result or between two methods is quantified, with the statement whether the uncertainty
  budget includes it; words of agreement or tension follow
  [interpretation wording](scientific-style.md#interpretation-wording).
- Checking the same equation with a second program verifies the calculation, not the derivation.
- Test reports of hardware also follow hep-detector:
  [qualification](../../hep-detector/references/hardware-qualification-and-stress-screening.md) and
  [beam tests](../../hep-detector/references/beam-test-measurements.md).

## Structure

1. Summary.
2. Question and scope, with the sources used.
3. Shared inputs and method, if several results use them.
4. One section per main result, most important first.
5. What the results mean together, open points and next steps.
6. Appendices.

Sections may be merged or renamed. A short report has no separate conclusions.

## Report on a whole piece of work

An outer layer that contains any combination of the types above.

**Before writing, go through the work once more**: every request, every result file and log, every earlier answer. List
what was computed, changed, dropped, failed or said wrongly. Memory of the work is not enough, least of all after a long
session.

**Two layers.** The main text can be read in about 15 minutes (as orientation 1,500 to 2,500 words, or 2,500 to 4,000
Chinese characters) and is complete as an argument. Appendices hold what is needed to check it, without a limit but
without repetition.

| Main text | Appendices |
|---|---|
| Summary: answers, how far each can be trusted and under which assumption, failed checks, decisions needed from the reader | input values, per bin, unit or period; a worked example |
| Question, sources and date or commit up to which the report goes; how the topics depend on each other | full tables of checks and variants |
| One part per topic, starting with its conclusion; the final method first, then why it was chosen | long derivations |
| How results enter each other, with their assumptions, limits and uncertainties | one table of requests: done, partly, not done |
| What was corrected: earlier results or statements that no longer hold, what replaced them, why, and what was overlooked | one table of replaced values |
| What is not done, what is needed for it, and the most useful next step | files, how to run them, which are obsolete |

- **No selective reporting.** Every variant of a main result that was computed is in an appendix table, or named with the
  reason for leaving it out. The main text shows those that would change a conclusion or a decision, grouped by cause.
- **One number to use.** Name the value, setting and uncertainty the reader should quote, from one and the same setting,
  and put beside it the values that hold if its condition fails. A headline uncertainty that does not cover them says so.
- **An error that happened once** (wrong live time, swapped label) is tested on the other main results: how far would they
  move?
- "Insensitive to" and "robust" name what was varied and what was not.
- "Fixed beforehand" is checked against the file and its date.
- A check made while writing is allowed and marked once; a comparison drawn from it carries uncertainties and
  follows the wording rule like any other.
- Meaning comes before formulas and lists of variants, and a concept is explained before it is used.
- Organize by topic, not by time. Merge repeated attempts into one paragraph or table. No running commentary ("then I
  ran"), no long command output.
- If notes exist, the ids of requests, failures, changes and replaced results stand in the two tables (requests, replaced
  values).
- A later report names the earlier one and what changed. A long topic may become a separate report.

## Questions for a new reader

The reader took no part in the work and gets only the report. Where no separate agent can be started, the summary
says "not independently reviewed". Give the reader the report and this list, whatever the format. `scripts/review.py`
([independent review](independent-review.md)) is an optional addition for Markdown only and does not ask these
questions; the LaTeX reader of hep-review is experimental.

1. For each main result, restate the reasoning from input to result. Where does it break? Which statements of the summary
   have no argument of their own and do not follow from a main result?
2. List every assumption used, including any the report does not state.
3. Recompute one result per type from numbers and equations in the report, or, where a simulation or a trained model
   cannot be repeated, a number derived from its output.
4. Compare statements about the same quantity or method in different places.
5. Name what failed, what is unverified, and what remains to be done.
6. For a whole-work report, explain how the topics connect and which limits pass from one to another.
7. Say what the main results are and where each one's argument stands. Is the report arranged by topic, or does it follow
   the order of the work?

Every question the reader cannot answer returns to writing, at most twice. What the work itself cannot answer is then
stated in the report.

## Languages, formats and limits set by the user

- **Format.** The rules hold for LaTeX and Markdown alike; the skeleton is LaTeX. If the user wants another format or has
  a template, keep that and place the seven items in its sections.
- **Length.** If the user sets a limit, keep all main results and all seven items. Move algebra and tables to a second
  file, or to an appendix if the limit does not cover it, and say what was moved. If it still does not fit, ask which
  main results to drop instead of thinning all of them.
- **Chinese.** Use the chapters and items of the English skeleton and write Chinese directly; in LaTeX use `ctex` and
  XeLaTeX ([set-up](latex-venue-setup.md)), and the log must show no "Missing character": the default font drops common
  Traditional characters silently. Do not write English first and translate. Other languages work the same way. If both
  languages are requested, compare them with `scripts/audit_claims.py --compare A B` (the two text files).

**Done when:** every main result has its seven items or a plain statement of what is missing, a new reader answered the
questions above from the report alone (or the report says "not independently reviewed"), what stayed unanswered is stated
in the report, and no draft marker is left.
