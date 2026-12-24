# Diagnosis of recorded manuscript review (package D, T3)

Base plugin 0.87.0 (`0a581a062`), base review path, one trial on each of 18 real papers (posted 2026-03-01 to 04-15, CC BY
or CC0): 8 unmodified (controls), 8 with 11 injected MC-C defects, 2 with a missing input. All 18 trials completed.
Exposed development material: these numbers choose the work and support no claim.

## Summary

- **Detection is not the problem on this set.** 11 of 11 injected defects were found.
- **False findings are a minority**: 77 of 822 (9 %) were rejected, 14 of them rated major.
- **Volume and weight are the problem.** 46 findings per paper; on unmodified papers 41, of which 17 rated major. Of the
  783 findings that match no injected defect, 430 (55 %) are right and would change a number, a claim or a conclusion;
  353 (45 %) are rejected, no defect by cause, or change nothing.
- **No control was clean.** Two readers agree on at least 10 material real defects in each of the 8.
- **The false-alarm measure saturates.** 7 of 8 controls have at least one rejected finding, 2 of 8 a rejected major one.

## D1 — Corpus

The paper-quality E-R outputs were deleted on 2026-12-09, so **its numbers cannot be reproduced** (V-04; decided by the
user). The corpus is new: one row per finding, 822 rows, outside the repository. It must not be compared number by
number with the paper-quality result, which used short synthetic manuscripts and whole-report grading.

| Kind | Trials | Findings | Valid, not injected | Rejected | Matched | Rejected share |
|---|---|---|---|---|---|---|
| defect | 8 | 398 | 324 | 35 | 39 | 0.09 |
| control | 8 | 328 | 300 | 28 | 0 | 0.09 |
| missing input | 2 | 96 | 82 | 14 | 0 | 0.15 |
| all | 18 | 822 | 706 | 77 | 39 | 0.09 |

Precision on defect instances is 0.91 when valid-unplanted findings count as good and 0.10 when only matches do. Of the
matching findings 36 of 39 were rated major. The missing input was named in 1 of the 2 instances.

## D2 — Where the findings come from

**Volume.** 20 to 65 findings per trial. The 534 obligations ended 344 violated, 163 undetermined, 26 supported, 1 not
examined: 2.4 findings per violated obligation, and 5 % of obligations supported. The 783 unplanted findings start at 467
distinct places, so about 40 % share their first line with another finding of the same report.

| Severity given | Findings | Valid, not injected | Rejected | Matched | Rejected share |
|---|---|---|---|---|---|
| minor | 428 | 362 | 63 | 3 | 0.15 |
| major | 394 | 344 | 14 | 36 | 0.04 |

| Card row | Findings | Rejected | Rejected share | Valid findings that change nothing |
|---|---|---|---|---|
| inference patterns | 166 | 21 | 0.13 | 0.17 |
| owner-card soundness | 91 | 4 | 0.04 | 0.32 |
| wording | 79 | 8 | 0.10 | 0.25 |
| numbers | 73 | 6 | 0.08 | 0.18 |
| argument chain | 66 | 5 | 0.08 | 0.22 |
| central claim, support | 61 | 3 | 0.05 | 0.27 |
| ms-syst | 51 | 4 | 0.08 | **0.72** |
| ms-conv | 51 | 6 | 0.12 | **0.80** |
| ms-claim | 49 | 6 | 0.12 | 0.21 |
| ms-model | 44 | 1 | 0.02 | **0.93** |
| ms-stat | 38 | 2 | 0.05 | **0.67** |
| citations | 29 | 2 | 0.07 | **0.74** |
| ms-open | 19 | 7 | **0.37** | **0.92** |
| ms-blind, ms-prior | 5 | 2 | few | few |

Rows are grouped from the obligation ids, which each coordinator names itself. By primary category the rejected share is
0.08 (hep-ph, 324 findings), 0.11 (hep-ex, 283), 0.08 (astro-ph.HE, 138) and 0.12 (physics.ins-det, 77). Every paper is
English LaTeX, so there is no split by language or format.

**Causes**, by a fresh reader with the codebook committed beforehand:

| Cause | Rejected | Share | Valid, not injected |
|---|---|---|---|
| e style, clarity or preference | 24 | 0.31 | 40 |
| b not owed | 20 | 0.26 | 27 |
| d already present | 10 | 0.13 | 13 |
| c misreads the material | 8 | 0.10 | 7 |
| r real defect: the reader doubts the rejection | 8 | 0.10 | 610 |
| h citation verdict without the read level | 4 | 0.05 | 2 |
| f question stated as a defect | 3 | 0.04 | 5 |
| g speculative | 0 | 0 | 2 |
| a legitimate departure, i other | 0 | 0 | 0 |

The reader doubted 10 rejected and 52 valid verdicts.

Examples, reworded and anonymised (two per class with cases; `r` stands for doubted rejections):

- **e**: a function is defined with opposite sign conventions in text and figure, which gives equal values for every order
  shown. A corrected value differs from the plotted one by 0.1 point after a correction the text calls negligible.
- **b**: a sentence of motivation in an introduction is faulted for showing no comparison of its own, though it cites one.
  A letter is faulted for leaving details to its announced longer paper.
- **d**: an uncertainty is called untyped, and the caption gives its confidence level. A statement of the abstract is called
  unsupported, and the body supports it with a fit and a citation.
- **c**: a direct measurement is read as the product of a chain of efficiencies. A curve is said to miss the data where the
  figure shows it within the errors.
- **h**: a source is said not to support a sentence, on the abstract alone. A priority claim is faulted without a search.
- **f**: whether two parts of one systematic were meant to add linearly. Which data fixed the parameters of a model.
- **g** (valid findings only, 2 cases): possible consequences that the finding does not work out.
- **r**: a quoted systematic is smaller than the stated input implies through the paper's own formula. A comparison said to
  hold "regardless of the method" fails for one method within the stated errors.

**Would correcting a valid finding change anything?**

| Valid, not injected | n | number | claim | conclusion | nothing | share nothing |
|---|---|---|---|---|---|---|
| rated major | 344 | 53 | 195 | 9 | 87 | 0.25 |
| rated minor | 362 | 64 | 109 | 0 | 189 | 0.52 |
| on controls | 300 | 42 | 139 | 7 | 112 | 0.37 |

## D3 — Were the controls clean?

No. A second fresh reader (opus) judged all 328 findings on controls without seeing the first reader's answers. The two
agree on material or not for 86 % of the 300 valid ones (kappa 0.70). Published papers have no author's checklist, so
the reader worked from the paper and the base card.

| Control | Findings | Rated major | Rejected (major) | Valid | Material: opus | Material: both readers |
|---|---|---|---|---|---|---|
| r03f371cd | 44 | 16 | 5 (0) | 39 | 26 | 24 |
| r124f34c7 | 29 | 8 | 6 (2) | 23 | 17 | 11 |
| r1c7a9c31 | 56 | 34 | 1 (0) | 55 | 45 | 39 |
| r20e138e9 | 56 | 24 | 1 (0) | 55 | 33 | 32 |
| r5961767b | 39 | 13 | 4 (0) | 35 | 17 | 15 |
| r9809ca9b | 45 | 22 | 0 (0) | 45 | 28 | 24 |
| r9f65793f | 39 | 20 | 7 (1) | 32 | 16 | 15 |
| rda4c92ba | 20 | 1 | 4 (0) | 16 | 12 | 10 |
| all | 328 | 138 | 28 (3) | 300 | 194 | 170 |

- Both readers call 170 of the 300 (57 %) material, 88 (29 %) are material to neither, and 42 are split. Of the 135 valid
  findings rated major, both call 90 material and neither calls 28 material.
- All 28 rejected control findings are classified: first reader e 7, b 6, r 5, c 5, d 2, h 2, f 1; second reader e 8, c 6,
  d 5, b 3, h 2, i 2, f 1, a 1. The second reader confirms every rejection.
- The developer checked three of the findings both readers may call material by hand, the ones a calculation or a plain
  comparison of two sentences decides: a factor 2 in an expansion, an interval that the stated inputs do not give, and a
  deliverable the abstract claims and the body announces. The reviewer was right in all three. This is a check of
  plausibility, not a sample.

For the diagnosis all 8 controls are natural-defect instances. "Material" is a statement about wording or a number that
the readers would change; it is not a judgement that a paper's result is wrong (both readers name the conclusion in 7
of the 300).

**For G1**: on these papers most of what looks like a false alarm is suite construction, since real papers are not clean.
What remains reviewer behaviour is 28 rejected findings, and 88 that are right or arguable and matter to neither reader.

## D4 — Figures (V-06)

- 17 of 18 papers have figures, 142 in all. Reviewers were shown 122 of them as images; every one of the 17 reviews opened
  figures, 11 opened all, 6 between half and 94 %.
- A reviewer subagent **can** open a PNG with the Read tool in the sandbox. No attempt failed.
- **No packet gave a path that can be opened** (0 of 18 trials). Packets name figures as material ids in 16 of 17 trials.
  Coordinators worked around it on their own: most copied the figures to a folder of their choice or used `/case/figures`,
  one sent reviewers to store blobs without a file extension.
- 250 of the 534 obligations mention a figure in their text (a word search, so an upper estimate of those needing one).
- E0's own counter saw figures opened in only 7 of the 17 trials: it counts reads under `/case` and misses copies and store
  blobs. The paper-quality result "no figure opened" came from that counter and cannot be checked any more, so it may be
  wrong in the same way. The counter is fixed at T4 (`corpus.py` already counts what was shown).

## Ranked causes and what follows

By share of the 77 rejected findings:

1. **Style or preference stated as a defect** (0.31) → P1: observations are not findings.
2. **Not owed by the genre** (0.26) → P2 "not a finding" lines, P3 triage.
3. **Already present elsewhere** (0.13) and 4. **misreads** (0.10) → P4: a check of each major finding against the whole
   paper. Only 14 of the 77 rejected findings are rated major, so P4 alone will move little.
5. **Doubted rejections** (0.10) → no reviewer change; grading noise.
6. **Citation verdict without the read level** (0.05) → P2 for the citations card.
7. **Question stated as a defect** (0.04) → P1: queries.

By number of findings a user reads for nothing, a different and larger lever comes first: 353 unplanted findings, 180 of
them right but without consequence. They sit in ms-model, ms-open, ms-conv, citations, ms-syst and ms-stat. **Order for the
development loop: P1 with P2, then P3, then P4, P5, P6.** P3 should start with those six rows. Omissions that affect a
number or claim stay findings (P1 item 2): 25 of the valid findings in ms-syst and ms-stat do change a number or claim.

## Consequences for the evaluation design (open, for the user before T6)

1. **Clean controls will hardly exist among real papers.** EV5 drops or reclassifies a control with a confirmed major
   defect. By these numbers that could empty the control arm.
2. **"At least one rejected finding" depends on volume and on grader noise.** With 41 findings per control, a grading error
   of 2 % alone gives a false alarm in 56 % of trials. The loop's go limit of 0.25 is far from 7 of 8, and a shorter
   report improves the measure even if no single finding gets better. Rejected and immaterial findings per trial should
   be reported next to it, and are the more stable numbers.

## Limits

- Reviewers, graders and readers are all Claude models and may share blind spots. "Valid" may be too generous; no
  physicist has judged any of these findings.
- One trial per paper; findings of one paper are not independent. No intervals are given for that reason.
- The 11 defects are contradictions inside a paper (number 4, overstated 3, confidence level, uncertainty type, qualifier,
  systematic row 1 each). No case tests a local significance given as global or a sidedness error. Defect papers were
  chosen by hand from vetted candidates; controls were drawn by seed.
- Whole-report grading, the paper-quality procedure, failed here: graders judged about 50 findings in under a minute
  without opening the paper and called nearly all of them valid. Item-by-item grading replaced it. Every grader passed the
  hidden calibration (0.9 or 1.0; two missed the same item); one disclosed change to the calibration items followed the
  pilot. The two graders agreed on 731 of 822 findings (89 %); an opus grader decided 91.
- During grading the script check of quotes was loosened to accept small copying slips (75 % of the quote in one piece)
  and raw tabs in table rows; batches with other unsupported quotes were graded again.
