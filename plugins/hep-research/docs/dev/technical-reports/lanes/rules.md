# Hand-over: lane `rules`

Branch `technical-reports/rules`; the commit is the one that adds this file.

## Files

- `skills/hep-authoring/references/technical-reports.md` (new, 14,291 bytes; limit 14,336)
- `docs/dev/technical-reports/lanes/rules.md` (this file)

## Requirement table

Compared sentence by sentence with `report-requirements.md`, sections 1 to 7, by a script that ignores punctuation. In
the first version eight sentences differed, only in how they refer to a section, page or script. The review then changed
the wording in the places listed below. No requirement was dropped.

| Requirements | Place in `technical-reports.md` |
|---|---|
| core idea | opening paragraph |
| 1: which sections a report needs; steps 1 to 5 | "Working order" |
| 2: seven items; checklist, not headings; complete (3 points), honest (5), usable (5) | "What every main result needs" |
| 3: type per result, nearest row; five rows; approximation, difference, second program, hardware | "Questions by result type" |
| 4: order of sections, only structure, no separate conclusions | "Structure" (as a list) |
| 5: outer layer; go through the work again; two layers and table; all bullets | "Report on a whole piece of work" |
| 6: reader, "not independently reviewed", tool limits, questions 1 to 7, at most twice | "Questions for a new reader" |
| 7: format, length, Chinese and other languages, comparison | "Languages, formats and limits set by the user" |

Links and paths: section numbers became links; the hep-detector guidance is linked as two pages; the location of
`review.py` and its page are given; the two arguments of `audit_claims.py --compare` are named.
Added, not in the requirements: a sentence sending papers to paper planning, the list of files, and the "Done when" line,
which repeats existing rules only.

### Departures from the wording of the requirements, after the review

| Section | Now | Why |
|---|---|---|
| 1 | a single-topic report also needs the new reader's questions | step 5 of the working order asks for them |
| 3, analysis row; difference between results | "uncertainty budget"; the statement is whether the budget includes the difference; words of agreement or tension follow `scientific-style.md`, "Interpretation wording" | "the uncertainty contains it" invites a compatibility claim by eye, which that page forbids |
| 5, check made while writing | its comparison also follows the wording rule | same reason |
| 6, opening | reader gets the report and the list in every format; `review.py` is an optional addition for Markdown | `review.py` does not ask these questions, so it cannot replace the list |
| 6, question 1 | "summary" instead of "abstract" | the structure has a summary, no abstract |
| 7, length | second file first, appendix only if the limit does not cover it | an appendix inside the limit saves nothing |
| 7, Chinese | `ctex` and XeLaTeX only for LaTeX; the log must show no "Missing character" | Markdown needs neither; the default font drops common Traditional characters silently (reviewer's finding, not tested here) |

## Placing examples in the seven items

Invented examples, to test that no item needs one format, language or host.

| Kind | 1 Question | 2 Inputs | 3 Method | 4 Reasoning | 5 Intermediate | 6 Checks | 7 Result, limits |
|---|---|---|---|---|---|---|---|
| Derivation: two-flavour survival probability | P at given L/E? | mixing angle, mass splitting, L, E | evolve mass states, project on flavour | expansion valid for m << E, with the numbers | phase difference; amplitude before squaring | limits L = 0 and zero angle; number by hand; matter effect not tested | formula and value; vacuum only |
| Analysis: selection efficiency per bin | efficiency in each bin? | passed and total counts per bin | tag and probe, background subtraction | why the probe is unbiased here | background per bin, raw efficiency | closure on simulation, varied tag; its deviation in the uncertainty | table with uncertainty; range of the tag sample |
| Test: thermal cycling of 12 modules | do they meet the leakage limit? | limit, version and date, meter error | cycles, temperatures, order of measurement | why the cycle represents service | leakage of each module before and after | control module; retest of one failure not done | 11 of 12 pass; cause of the failure open |
| Computation: gain simulation | gain against voltage? | geometry, gas, versions, seeds | program settings, step size | why step and sample size suffice | convergence table | known gas case; one voltage outside the tuned range | curve; the Penning factor is from the model |
| Decision: choice of readout chip | which chip? | requirements, data of all options | selection rule | why the rule fits the requirement | table of options against requirements | numbers marked measured or simulated; irradiation not checked | chip B, date; what would reverse it |
| Other: survey of published data sets above 1 TeV | which exist and are usable? | search terms, databases, date | inclusion rule | why the rule finds the relevant sets | list with reasons for exclusion | second search route; theses not searched | list valid to the date |

All fit. For the survey the nearest row is analysis (selection and exclusion apply; closure and correlated uncertainties
do not), and the rule "say what differs" covers it. For a decision, item 5 is the table of options, not a calculation.

## Tests

| Check | Result |
|---|---|
| size | 14,291 bytes |
| links | all links to existing pages and anchors resolve; three point to files of other lanes (below) |
| forbidden words (Slurm, Linux, `tests/`, `docs/dev/`, evals) | none |
| `scripts/audit_claims.py --compare A B` on an English and a Chinese sentence | runs, exit 0 |
| `review.py` | takes one Markdown document (its docstring and `independent-review.md`) |
| `check_instruction_text.py`, `check_host_neutral.py`, `check_layering.py` | pass (exit 0) after the review changes; only line breaks were changed afterwards |
| `check_packaging.py`, `check_naming.py` | **no result**: each stopped after 55 s of CPU time on the login node; run them in a job |
| `check_wiring.py` | not run; expected to fail on a lane alone |

## Lines for shared files

- `skills/hep-authoring/SKILL.md`, Resources table, before the planning row (shorten other labels first, see `TASK.md`):
  `| Technical report, also of all work done | [technical reports](references/technical-reports.md) |`
- `skills/hep-authoring/README.md`: "fifty-one references" becomes "fifty-two references".
- `CHANGELOG.md`, `## Unreleased`:
  ``- hep-authoring: new page `references/technical-reports.md`, rules for technical reports on single results and on a whole piece of work.``
- `docs/reference-inventory.md` and its JSON: regenerate with `python3 tools/reference_inventory.py`.

## Open points

1. These links resolve only after the other lanes are merged: `../assets/paper/technical-report-skeleton.tex`,
   `../examples/technical-report/`, `../../hep-computing/references/work-notes.md`.
2. `check_packaging.py` and `check_naming.py` still need a complete run.
3. The item labels of the skeleton (`item:<result-id>:<item-id>`) are not in the rules, because sections 1 to 7 of the
   requirements do not name them; the skeleton must explain them itself.
4. `audit_claims.py --compare` reads "1,500" as 1 and 500 and reports a false difference against "1500" (reproduced).
   Known limit; the thousands separator is a planned later fix.
5. Only 45 bytes are left in the page; a later revision has to shorten something first.

## Corrected after the first look

One agent wrote a report from the rules and the skeleton only, another one read it. Changed: length guide also for one
main result and without formulas; the summary names the case its numbers hold for, and carries "not independently
reviewed"; assumed inputs and the equation of a test of an approximation.
