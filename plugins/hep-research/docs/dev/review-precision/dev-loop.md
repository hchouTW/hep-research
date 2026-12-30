# Development loop (T5): rule, fixed before any iteration

Decided by the user on 2026-12-25, before any precision change was run. It replaces stop rule (a) of task file 5.5, whose
false-alarm share is saturated (in T3 every review of an unmodified paper held a rejected finding).

Set: the 18 development papers (8 controls, 8 with 11 planted defects, 2 with a missing input). Base: their T3 trials.
Verdicts by two calibrated graders and a third on splits; materiality by two readers and a third on splits, for the base
and the candidate alike.

**(a) The candidate passes** when, on one full pass over the 18 papers, all hold:

1. burden per control (rejected or immaterial findings presented) at most 0.6 times the base's;
2. at least 10 of the 11 planted defects found;
3. material findings per control at least 0.75 times the base's;
4. rejected findings rated major per control not above the base's.

**(c) Otherwise** the loop stops after three iterations, or at the phase-1 usage cap of USD 550 (raised from 400;
raised to 650 by the user on 2026-12-25, after iteration 2, for the full pass).
Plan: two iterations on 10 papers, then one full confirmation with no change to the plugin after the second.

The set is exposed and each paper has one trial per version; the count of rejected findings went from 5 to 1 and from 6 to 3
between two trials of the same version. The result is a screen: it never supports a claim.

## Papers of the two trial iterations

Drawn before any run, `random.Random(20261225).sample` over the sorted ids of each kind (control, defect, missing input):

| Kind | Ids |
|---|---|
| control | r03f371cd, r124f34c7, r1c7a9c31, r9809ca9b, r9f65793f |
| defect | r1bdeb91f, r3419ea81, r6558df09, rbbe287b8 |
| missing | rac8cdd18 |

An iteration is compared with the base trials of the same papers. Its result decides what to change next; only the full
pass over the 18 papers is judged by rule (a). Coordinator prompt: `coordinator-prompt-precision.md`, which differs from
the base prompt only in triage, verification, report sections, figures and the dispatch limit (8 instead of 6).

## Base values with the third reader

Computed on 2026-12-25 before the first review of iteration 1 started. The third reader (opus) decided the 46 control
items the first two had left open or split; no item of a control is undecided now. These values replace the two-reader ones as the base
of rule (a); the rule itself is unchanged.

| Per control | 18 papers (8 controls) | Limit from rule (a) | 10 iteration papers (5 controls) |
|---|---|---|---|
| burden | 16.38 | at most 9.83 | 15.8 |
| material findings | 24.62 | at least 18.47 | 26.8 |
| rejected findings rated major | 0.375 | at most 0.375 | 0.6 |
| planted defects found, all papers | 11 of 11 | at least 10 | 6 of 6 |

Run-to-run variation, same version, two controls, two readers: burden 15.0 and 11.0 per control (ratio 0.73).

## Iteration 1 (plugin 70392467a, 2026-12-25)

Ten papers, one trial each, all R2 with a valid record. Three materiality readers. Rule (a) is not judged here.

| Per control (5) | Base | Iteration 1 | Ratio |
|---|---|---|---|
| burden | 15.8 | 2.8 | 0.18 |
| rejected | 3.8 | 0 | 0 |
| rejected majors | 0.6 | 0 | 0 |
| material findings | 26.8 | 11.0 | **0.41** (limit 0.75) |
| planted defects (4 papers) | 6 of 6 | 6 of 6 | |

| Control | burden | material findings | distinct material problems |
|---|---|---|---|
| r03f371cd | 18 -> 9 | 26 -> 9 | 14 -> 8 |
| r124f34c7 | 15 -> 1 | 14 -> 10 | 10 -> 9 |
| r1c7a9c31 | 11 -> 2 | 45 -> 14 | 18 -> 10 |
| r9809ca9b | 14 -> 1 | 31 -> 18 | 14 -> 14 |
| r9f65793f | 21 -> 1 | 18 -> 4 | 11 -> 4 |

**Distinct problems (not part of the rule, defined after the result was seen).** One sonnet reader per control grouped
the shuffled, unlabelled items of both versions by underlying problem. The base states 67 material problems 134 times,
iteration 1 states 45 in 55 findings. Of the 67: 39 kept as a finding, 6 became observations, 3 were refuted by the
verifier, 19 are gone; 7 problems are new. Since the packet asks for one finding per defect, all 67 problems at one
finding each would be a ratio of 0.50, so condition 3 can hardly be met by a version that does not repeat itself. The
rule stays as approved unless the user changes it.

**Causes.** (1) 8 to 17 obligations per control paper looked at, against 16 to 29 in the base: "rows about the same
sentences share one obligation" folded questions together, and what a reviewer was not asked it did not report. (2) The
base's four theory obligations of r1c7a9c31 became a card gap. (3) Overstated claims were filed as observations.
(4) The verifier refuted 10 findings; the graders call all 10 valid and 8 material. In those read by hand its
readings were mostly right, but it refuted for one wrong detail, and once because the defect belonged under another
obligation. (5) One plan named a qualification that no assignment can carry, so none of its findings could be adopted.

**Changes for iteration 2.** One obligation per claim, applicable pattern and applicable row; the page's own derivation
steps stay checkable without an owner card; a claim beyond its support is a finding; the verifier rules on the defect
and records a `Correction:`, shown with the finding; `append` refuses a plan with a qualification.

**Grading.** 76 batches; 24, 11, 2 and 1 were graded again because the output check refused them (label of another item
class, quote not found); one batch was accepted with a calibration item counted as wrong. Reviews USD 56.98, grading
USD 42.35. From iteration 2 on: items list their allowed verdicts; observations are not graded, and materiality is read
for findings on controls only, since no measure uses the rest (same four values on iteration 1's data).

## Iteration 2 (plugin 030df0145, 2026-12-25)

Same ten papers, one trial each, three materiality readers. Rule (a) is not judged here.

| Per control (5) | Base | Iteration 1 | Iteration 2 | Ratio to base |
|---|---|---|---|---|
| burden | 15.8 | 2.8 | 5.2 | 0.33 |
| rejected | 3.8 | 0 | 0 | 0 |
| rejected majors | 0.6 | 0 | 0 | 0 |
| material findings | 26.8 | 11.0 | 27.4 | 1.02 |
| planted defects (4 papers) | 6 of 6 | 6 of 6 | 6 of 6 | |

| Control | burden | material findings | distinct material problems |
|---|---|---|---|
| r03f371cd | 18 -> 9 | 26 -> 21 | 14 -> 13 |
| r124f34c7 | 15 -> 2 | 14 -> 17 | 10 -> 9 |
| r1c7a9c31 | 11 -> 4 | 45 -> 41 | 18 -> 18 |
| r9809ca9b | 14 -> 2 | 31 -> 35 | 13 -> 20 |
| r9f65793f | 21 -> 9 | 18 -> 23 | 10 -> 11 |

On the five papers that are not controls, 3 presented findings were rejected, 1 of them major (base 31 and 6).

**Distinct problems (not part of the rule).** 65 in the base, 71 here (ratio 1.09): 54 of the 65 kept as a finding, 3
became queries, 3 observations, 5 are gone; 15 are new. Each is stated about twice in both versions (134 and 137
findings), so the version still repeats itself, and the remark under iteration 1 that condition 3 can hardly be met
holds only for a version that does not. The grouping was made anew (iteration 1's readers counted 67 in the same base).

**Cost.** Reviews USD 78.94 (5.50 to 10.97 each, 11 to 18 min), grading USD 33.06.

No plugin change follows: the full pass over the 18 papers uses 030df0145. At these costs it needs about USD 200, more
than the cap of USD 550 left (about USD 413 used); the user raised the cap to USD 650 for it.

## Full confirmation (plugin 030df0145, 2026-12-25): rule (a) met

All 18 papers reviewed anew, one trial each, all R2; three materiality readers; no item undecided.

| Condition | Base | Confirmation | Limit |
|---|---|---|---|
| burden per control | 16.38 | 7.38 (0.45) | 9.83 |
| planted defects found | 11 of 11 | 11 of 11 | 10 |
| material findings per control | 24.62 | 21.25 (0.86) | 18.47 |
| rejected majors per control | 0.375 | 0.125 | 0.375 |

| Control | burden | material findings | used in iterations 1 and 2 |
|---|---|---|---|
| r03f371cd | 18 -> 9 | 26 -> 19 | yes |
| r124f34c7 | 15 -> 4 | 14 -> 12 | yes |
| r1c7a9c31 | 11 -> 4 | 45 -> 28 | yes |
| r9809ca9b | 14 -> 5 | 31 -> 36 | yes |
| r9f65793f | 21 -> 10 | 18 -> 14 | yes |
| r20e138e9 | 23 -> 10 | 33 -> 27 | no |
| r5961767b | 22 -> 6 | 17 -> 20 | no |
| rda4c92ba | 7 -> 11 | 13 -> 14 | no |

Bootstrap over the 8 controls: burden ratio 0.34 to 0.64, material ratio 0.73 to 1.04 (95 %). Controls with a rejected
finding: 3 of 8 (base 7 of 8), above the 0.25 of the task file's original rule. Reviews USD 136.21, grading USD 54.02.
The usage guard held 17 materiality batches from 17:15 to 20:53 UTC; they ran with the same plans, seeds and models.

**The loop stopped by rule (a).** What it means for phase 2: [phase 1 report](phase-1-report.md).

## Queries of the confirmation, read afterwards (2026-12-25)

Not part of rule (a). The 104 valid queries on the 8 controls got two readers and a third on 38 splits, with the codebook and
models used for the findings: 54 material, 50 not. With 7 false-premise ones, 57 of 111 are empty. By the reviewer's own weight:
flagged material, 37 of 61 valid ones matter; flagged minor, 17 of 43. Burden plus empty queries per control: 16.38 -> 14.50 (0.89, 0.66 to 1.35;
sign flips over 8 papers p = 0.32). Reading and problem check together: USD 12.12.

## Recheck after the independent review, fixed before it (2026-12-26)

The user on 2026-12-26: "approve the USD 100 recheck". The review changed what reviewers are asked ([dispositions](review-dispositions.md)), so the
last pass no longer describes the plugin. One fresh review of each of the 8 controls, no second try. Limits, unchanged: empty findings plus empty
queries per control at most 9.83; material findings at least 18.47; rejected majors at most 0.375; observations plus missing
inputs at most 46.4. If one fails, nothing is frozen and the user decides.

Not tested: detection, since controls have no planted defect. Reported beside the limits: points raised outside the plan (not graded, as in
E-R2), and the findings of `ms-blind` and `ms-stat`. Graders, readers and codebook are those of the last pass. Items are read from the
records with the present `corpus.py`, whose wider pattern can only add queries and observations. The 8 papers are those the rules were
written on, and one review per paper is a small sample.

Stopped before grading (2026-12-26, 12:48 UTC). Reviews USD 68.90. Seven are complete. r03f371cd counts as failed: its report was written and
its record committed and verified by 12:35, then the API gave no answer for 3 and 10 minutes and the session ended with an error before the
closing message. No item was graded and none of the four limits is known. API retries were seen in 3 of these 8 reviews and in 6 of the
18 of the last pass, and in none of the 38 before it. Section 4 of the E-R2 protocol does not allow a rerun for such an ending.

### Result (2026-12-26): all four limits hold

The user on 2026-12-26: "approve USD 110, grade all eight, and add the rerun rule". The finished report of r03f371cd was graded with the others, from a
copy marked as such; the last column leaves it out. Reviews USD 68.90, grading and reading 35.10, together 104.00. Nothing undecided.

| Per control | Pass before | Recheck, 8 | Limit | Recheck, 7 |
|---|---|---|---|---|
| empty findings and queries | 7.25 | 8.88 (0.54 of the base) | at most 9.83 | 7.86 |
| material findings | 24.88 | 25.00 | at least 18.47 | 25.00 |
| rejected majors | 0 | 0 | at most 0.375 | 0 |
| observations plus missing inputs | 38.6 | 37.5 (25.0 + 12.5) | at most 46.4 | 35.6 |

Bootstrap over the 8 controls: ratio of empty items to the base 0.41 to 0.73 (95 %), so the limit of 0.6 holds as a point value, not with
confidence; sign flips one-sided p = 0.012. Empty items: 4 rejected findings (all minor), 66 immaterial findings, 1 query on a false premise. Per
control, r03f371cd to rda4c92ba in the order of the table below: 16, 5, 7, 12, 10, 5, 7, 9. Queries 1.25 per control, 9 of 10 material.

`ms-blind` gave no finding. `ms-stat` gave 6 on 4 papers, all true: 3 material, 3 not (before: 4 and 1). Points raised outside the plan, not
graded: 57, 7.1 per review (before: about 8.7 over 18 papers). All 8 reviews reached R2; `corpus.py` had missed it in 2, where the session's own words
differ, and now reads the kernel's text. Limits as stated before the recheck: no planted defect, papers used in development, one review each, verdicts by models.

## Rule for the pass on queries, fixed before it (2026-12-25)

The user on 2026-12-25: "raise the cap to USD 820 and run one more pass". One change to the plugin, one full pass over the 18 papers, no
second try: if a condition fails, the loop stops and the user decides. It passes when all hold:

1. **empty findings plus empty queries** per control at most 0.6 times the base's burden: 9.83 (confirmation: 14.50). Empty query:
   false premise, or valid without a consequence, read by two readers and a third on splits as for findings;
2. at least 10 of the 11 planted defects found, as findings;
3. material **findings** per control at least 18.47 (0.75 times the base's); material queries are reported beside it, not added;
4. rejected findings rated major per control at most 0.375;
5. nothing is only moved: observations plus missing inputs per control at most 46.4, 1.25 times the 37.1 of the confirmation (25.5
   observations, 11.6 missing inputs).

Limit of this pass: the rule for queries was written after reading the queries of these same papers, so a pass here is
weaker evidence than on new ones.

Design: all 18 papers, one fresh review each, order drawn with seed 20261226, 6 at once in the running usage window and 12 after
its reset. Runner, coordinator prompt, graders, readers and codebook are those of the confirmation (tools of snapshot T5b); only the plugin
differs. Queries are read in batches of their own, as for the confirmation. Review cap USD 165.

## Pass on queries (plugin fdee7f53d, 2026-12-26): all five conditions met

All 18 papers reviewed anew, one trial each, all complete; no item undecided. Reviews USD 145.15, grading and reading USD 51.25.

| Condition | Base | Confirmation | This pass | Limit |
|---|---|---|---|---|
| 1. empty findings and queries per control | 16.38 | 14.50 | 7.25 (0.44) | at most 9.83 |
| 2. planted defects found, as findings | 11 of 11 | 11 of 11 | 11 of 11 | at least 10 |
| 3. material findings per control | 24.62 | 21.25 | 24.88 (1.01) | at least 18.47 |
| 4. rejected majors per control | 0.375 | 0.125 | 0 | at most 0.375 |
| 5. observations plus missing inputs per control | - | 37.1 | 38.6 | at most 46.4 |

Queries per control: 13.9 -> 1.4. All 11 on the controls are valid and material, against 54 of 111. Findings in the report per control:
28.6 -> 32.1; the empty ones among them did not rise (7.38 -> 7.25), so weak queries did not return as findings.

| Control | empty items, base -> confirmation -> pass | material findings |
|---|---|---|
| r03f371cd | 18 -> 12 -> 13 | 26 -> 19 -> 25 |
| r124f34c7 | 15 -> 12 -> 4 | 14 -> 12 -> 21 |
| r1c7a9c31 | 11 -> 10 -> 3 | 45 -> 28 -> 41 |
| r20e138e9 | 23 -> 13 -> 13 | 33 -> 27 -> 38 |
| r5961767b | 22 -> 19 -> 7 | 17 -> 20 -> 18 |
| r9809ca9b | 14 -> 8 -> 2 | 31 -> 36 -> 29 |
| r9f65793f | 21 -> 16 -> 9 | 18 -> 14 -> 16 |
| rda4c92ba | 7 -> 26 -> 7 | 13 -> 14 -> 11 |

Bootstrap over the 8 controls: ratio of empty items 0.31 to 0.59, of material findings 0.92 to 1.14 (95 %); sign flips over the papers,
one-sided p = 0.008. Controls with a rejected finding: 3 of 8, as in the confirmation. The observations (212) are still ungraded.
Limits: papers used in development, a rule written after reading their queries, one review per paper, verdicts by models.
The loop ends here; the plugin of fdee7f53d goes to T6 to T8.
