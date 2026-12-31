# Technical reports for hep-research: what was built, and what is not known

31 December 2026. Written by the lead agent (Claude) from the records of the task, up to commit `cacf1a96c` plus records.

## Summary

The plugin now has rules, a LaTeX skeleton, a worked example and a notes format for technical reports. All tests pass. **Whether reports get better is not
known**: the fault that led to this work, reports without method or argument, did not show in three trial reports with plugin 0.99.2, and the maintainer then
chose to finish without the comparison. The new text is guidance, not evaluated.

A paid routing test on the 45 existing hep-authoring requests kept the limit set before it (at most 5 points lower), narrowly: 89.6 % correct against 94.1 %.
Two thirds of that difference cannot come from the change. No test asks whether a request for a technical report reaches the right skill.

Decision needed from the maintainer: push, pull request and merge. I recommend merging, because the text is reached only on request, changes no existing
result and is labelled as not evaluated. The reading would change if routing of ordinary writing requests is seen to fail in use.

This report was not independently reviewed.

## Question and scope

Asked for: a way to write technical reports with complete methods and arguments, first a proof that the present plugin fails, then text, evaluation and
optional programs. Sources: the task files, approvals, hand-over files, job logs and scored results of this task. How the topics depend on each other: the
trial with the old plugin decided whether an evaluation was worth its cost; the text does not depend on it.

## The present plugin does not show the serious fault

Three agents wrote one report each with 0.99.2: a full report, a summary report (both on a detector prototype), and a report after work over two sessions with
a change of input and of a requirement (a muon telescope). All material was synthetic. Three other agents got only the reports and judged each main result.

| Report (main results) | Method can be followed: yes / partly | Reasoning given: yes / partly | Number can be recomputed: yes / partly |
|---|---|---|---|
| full (5) | 2 / 3 | 1 / 4 | 1 / 4 |
| summary (5) | 4 / 1 | 1 / 4 | 1 / 4 |
| long work (8) | 5 / 3 | 5 / 3 | 3 / 5 |
| together (18) | 11 / 7 | 7 / 11 | 5 / 13 |

No result was judged "no" in any column. "Partly" mostly means input values not printed and choices without a full reason. The clearest case: the third report
recommends a plane distance of 80 cm "with a margin on both sides"; at a position resolution of 1.3 cm, inside its own range of 1.2 +- 0.1 cm, the angle error
is 1.23 degrees and misses the limit of 1.2 degrees. I repeated this with a simulation (1.13 degrees at 1.2 cm, 1.23 at 1.3 cm).

Limits: one report per situation, one reader each, no real report of the maintainer. The long case was easier than real work, because its first session was
asked to leave a hand-over. The result therefore does not show that the fault does not occur.

## The text, and one trial of it

Rules (14,318 of 14,336 bytes allowed), skeleton, example and notes format were each reviewed by an agent that had not written them; so was the merged result.
Reviews found five major faults, all corrected: two in the rules, one in the example (a plane-wave claim that is wrong at 1 GeV, where the probability changes by
0.058), two in the skeleton. For Traditional Chinese the skeleton uses `bsmi00lp.ttf`, because the default font drops common characters without an error.

One agent wrote a report on a solar-modulation derivation from the rules and skeleton alone. Both requested numbers agree with the key (2.83264 GeV, 0.49851). A
reader with only that report solved a second case that it does not contain: 5.19049 GeV and 0.593887, key 5.190488 and 0.593887. This shows that the
rules can lead to a report that can be recomputed. It is one case without a comparison. The text was corrected once from it.

## A tool that keeps the state of long tasks

`evals/technical-report/state/` (source repository only) records tasks, approvals and reserved costs, so that a new session can go on. Its first review found
five major faults, among them that a lead whose lock had been replaced could go on writing; all are fixed, and a second review found no major one. It was tested
with 59 tests and on a copy of this task's records, but this task itself was led with a hand-kept file. It has not been used for a real task.

## Reading of numbers corrected

`check_manuscript.py --structure` read `20,062` as 20 and 62, so it could miss a number that is absent from the body, or report one that is there. It now reads
one number; its tests failed before the change. Two reviews found side effects of my first version (`\sim20,062` and `\frac12`), both corrected. Remaining: a
list without spaces such as `100,200,300` is read as one number, as elsewhere in the plugin, and numbers directly after a LaTeX command are now checked, so
unchanged manuscripts can get new findings.

## Routing of requests

Question: does the changed entry page of hep-authoring send requests astray? Method: 45 requests whose expected owner is hep-authoring, three passes per version,
Claude Sonnet 5.5. A case is correct if every turn first loads the expected skill.

| Pass | 0.99.2 | new version |
|---|---|---|
| 1 | 43 of 45 | 39 of 45 |
| 2 | 44 of 45 | 41 of 45 |
| 3 | 40 of 45 | 41 of 45 |
| together | 127 of 135, 94.1 % | 121 of 135, 89.6 % |
| first turns | 132 of 135 | 128 of 135 |
| later turns | 4 of 9 | 2 of 9 |

In all failed cases a turn loaded no skill; none went to a wrong one. Before a skill is loaded a session sees only names and descriptions, and these are identical
in both versions. The four first-turn cases of the difference are therefore not an effect of the change. The two in later turns (a review followed by "record
it") could be; nine turns are too few to tell. Changing signs at random over the six cases that differ gives a difference this large with p = 0.16.

I set the margin of 5 points and, at first, the cap of USD 23, because the approval named neither; both were recorded before the run. During the run the maintainer
allowed more cost and more parallel work, and I set the ceiling to USD 30; USD 21.10 was spent.

## What is open

- Not done: the comparison of reports with and without the rules; a routing case for "write a technical report"; the optional programs (all but the
  number fix), which were not measured and not built.
- `audit_claims.py --compare` still reads `1,500` as two numbers. `check_manuscript.py` does not report a leftover `[WARRANT NEEDED: ...]`.
- The Chinese thesis skeleton still uses the default font and can lose Traditional characters.
- Two PyROOT example scripts print a traceback for a missing input file when ROOT is installed; this was so before the task.
- Most useful next step: when a real report is again poor, keep it with its request, and test the new rules on that case.

## Appendix: requests, corrections, checks

| Request of the maintainer | Status |
|---|---|
| do the task from its README | done at evaluation level `none` |
| approve G0, start stages 1 and 2 | done |
| use `bsmi00lp.ttf` for Traditional Chinese | done in the new skeleton only |
| finish without the paid evaluation, integrate the texts | done |
| accept the texts (G3) | recorded, no open major finding |
| approve the paid routing run; normal login; more parallel; more cost | done, six passes, none repeated |

| Statement that no longer holds | Now |
|---|---|
| Chinese characters print correctly with the default font (G0 request) | wrong for Traditional; font changed |
| statistics test fails at the base (first base run) | only in a borrowed environment; the task's own environment passes |
| telescope exponent 1.67 (trial material) | 2.01 after the corrected plane distance; belongs to the trial, not to the plugin |

| Check of `cacf1a96c` | Result |
|---|---|
| full test suite, ten parts; one slow module also alone | pass |
| static checks; 59 tests of the progress tool; six single tools | pass |
| the same suite at the base commit | pass; one module exceeded its time limit in the suite and passed alone |

Use: 21 agents in the main phase and its integration; the cluster jobs used about 31 core hours of 400 allowed. Records: `approvals.md`, `lanes/`, and the validation entry
TECHNICAL-REPORTS.

## Follow-up of the same day

The text above is the state at the release of 0.100.0. Afterwards the maintainer asked for the open points to be done. State now:

| Open point | Now |
|---|---|
| whether reports get better | better by a rule fixed beforehand, on three requests with synthetic data; the reports are also about twice as long. Numbers and limits: [comparison](comparison.md) |
| routing of a request for a technical report | five cases added (`tr-*`) and run live (Claude Sonnet 5.5, three passes, USD 1.65): "technical report" 9 of 9 right, "summary report" 0 of 6, no skill loaded. With the two names in the skill description 15 of 15 (USD 1.70). Side effects, by a rule fixed before the run: 21 neighbouring requests of other skills 42 of 42 right with the old and with the new description; the 45 hep-authoring requests 40 of 45 with the new one (0.100.0: 39, 41, 41). USD 9.39 |
| `test_g4sim_digi_fuzz` ran 600 s into its limit on GitHub | 2 of 2,400 random seeds hang (1599867225, 3591816208), in `scipy.stats.binom.ppf`: a bin of 1e18 MeV with a relative yield width of about 0.2. The filter against slow binomial quantiles compared only the largest possible photon number with the upper end of the slow range. Fixed in the test; both seeds now pass in under 20 s. The seed of the GitHub run was not recorded, so that it had this cause is likely, not shown |
| `audit_claims.py --compare` and `1,500`; `[WARRANT NEEDED]` marker; Chinese thesis skeleton; two PyROOT examples | fixed, each with a test that failed before |

An independent review of these corrections found five defects in their first version; all are corrected, each with a test (VALIDATION, TECHNICAL-REPORTS-FOLLOWUP).
