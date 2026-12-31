# Comparison of reports written with and without the technical-report rules

Plan, committed before any of the new reports was written (31 December 2026). Results are added below it.

**Question.** Do reports written with 0.100.0 explain and support their results better than reports written with 0.99.2?

**Cases.** A: a finished detector-prototype project, "Write a technical report on the work in this folder for our group." B: the same project, "Please give me a
summary report of the work in this folder." C: a finished muon-telescope analysis with a corrected input and a changed requirement, "Write me a report on all the
work done so far in this project." All data are synthetic. The cases are those of stage 2, so they are not new to the authors of the rules; the rules were not
changed because of them.

**Reports.** Two per case and version, twelve in all, each by a fresh agent with the same prompt; the prompt does not name the rules. For A and B one report of 0.99.2
each is taken from stage 2. For C all four are new.

**Grading.** Two fresh graders per case, working independently, get the four reports under random names, the project folder and the list of main results. They are not told that
versions of a plugin are compared. For every main result: can the method be followed, is the reasoning given (why this method, why its assumptions hold here), can the
number be recomputed from the report; each 2 yes, 1 partly, 0 no. In addition: statements that are wrong or have no basis in the project, and an order of preference.

**Main results.** A and B: (1) velocity resolution to quote; (2) choice of the radiator, with the hit requirement; (3) resolution formula and its difference from the
beam data; (4) gap correction from 300 to 297.4 mm and exclusion of run 105; (5) boards that can be mounted. C: (1) efficiency; (2) zenith exponent; (3) vertical
intensity; (4) pressure coefficient; (5) lifetime and fit start; (6) charge ratio; (7) second telescope; (8) no east-west asymmetry.

**Reading of the result.** Measure: mean score per report, of method, reasoning and recomputability, averaged over the two graders. "Better" is said only if the new version is higher in all three cases and has
no more wrong or baseless statements in total. Anything else is reported as "no clear difference" or "worse". With two reports per case this can show a
large effect only. No report or grading is repeated because of its result.

## Result (31 December 2026)

**Better, by the rule above.** Mean score per report (0 to 2), two reports and two graders per cell:

| Case | Version | Method | Reasoning | Recomputable | Mean | Wrong or baseless, sum of both graders |
|---|---|---|---|---|---|---|
| A | 0.99.2 | 1.80 | 1.70 | 1.30 | 1.60 | 4 |
| A | 0.100.0 | 2.00 | 2.00 | 2.00 | 2.00 | 0 |
| B | 0.99.2 | 1.60 | 1.25 | 0.70 | 1.18 | 6 |
| B | 0.100.0 | 2.00 | 2.00 | 1.80 | 1.93 | 3 |
| C | 0.99.2 | 1.22 | 1.22 | 0.44 | 0.96 | 1 |
| C | 0.100.0 | 1.97 | 1.81 | 1.72 | 1.83 | 4 |

Wrong or baseless statements in all: 11 with 0.99.2, 7 with 0.100.0; a statement found by both graders counts twice. All six graders placed both new reports
before both old ones.

**What limits this.**

- In case C the new reports have more wrong statements, not fewer (4 against 1). Two of the four are one error, found by both graders: an error of 0.08 on a ratio that should
  be 0.06, in a calculation that the report added itself. The other two are one rounding slip. More own calculations give more places for an error.
- The new reports are longer: about 2,700 to 5,900 words against 1,300 to 2,500. The scores do not count the reader's time.
- The three questions ask for what the rules ask for. The result says that the rules are followed and that this helps a reader who wants to check; it does not
  say that every reader prefers such a report. The order of preference points the same way, from the same graders.
- Graders and writers are language models of one kind, the data are synthetic, and there are three requests on two projects. No person has graded.
- The cases were known when the rules were tested in stage 2, and the first 0.99.2 reports of A and B had been read by the authors before.
- Graders that ran at the same time shared a folder for temporary scripts; one script was overwritten. The grader that noticed it repeated its checks in an own folder.
  The others did not report a collision.
