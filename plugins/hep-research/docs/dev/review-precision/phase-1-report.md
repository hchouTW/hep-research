# Phase 1 report: precision of recorded manuscript review

2026-12-25. Covers T0 to T5 of the review-precision task. Measured version: `030df0145`; base: 0.87.0 (`0a581a062`).

## Correction, 2026-12-25 (after the pre-freeze review)

**The go signal below is withdrawn: it rests on findings alone.** The new version also writes queries to the authors, which
the base does not. The confirmation reviews hold 111 on the 8 unmodified papers: 7 with a false premise, and 104 valid ones whose
materiality had not been read. This report did not say so. They have now been read as the findings were:

| Per unmodified paper | Base | New | Ratio (95 % range over papers) |
|---|---|---|---|
| empty findings (the burden of the rule) | 16.38 | 7.38 | 0.45 (0.34 to 0.64) |
| empty findings and empty queries | 16.38 | 14.50 | 0.89 (0.66 to 1.35) |
| the same without queries the reviewer itself called minor (computed, not tried) | 16.38 | 11.13 | 0.68 |

- 57 of the 111 queries are empty: 50 have no consequence, 7 a false premise. The other 54 matter.
- Counted together the improvement is not shown. On rda4c92ba the empty items rose from 7 to 26.
- The approved stop rule named findings only, so it was met as written. It did not test what the task is for.
- The 204 observations on these papers are still ungraded; the report sets them apart as remarks on clarity and style.
- Wording: with one judgement per problem for both versions the burden ratio is 0.44 instead of 0.45. Of 109 problems
  both versions reported, 8 were judged material only in the new version's words and 6 only in the base's.
- With empty queries at this rate the E-R2 decision, which now counts them, would pass in about 1 to 12 % of simulated evaluations.

## Second correction, 2026-12-26: a further pass meets the stricter limits

The rule for queries was tightened (`fdee7f53d`) and all 18 papers were reviewed again, with limits fixed before the change.

| Per unmodified paper | Base | Confirmation | New pass | Limit |
|---|---|---|---|---|
| empty findings and empty queries | 16.38 | 14.50 | **7.25** (0.44; 95 % range 0.31 to 0.59) | 9.83 |
| planted defects found, all papers | 11 of 11 | 11 of 11 | 11 of 11 | 10 |
| material findings | 24.62 | 21.25 | 24.88 (1.01) | 18.47 |
| rejected findings rated major | 0.375 | 0.125 | 0 | 0.375 |
| observations plus missing inputs | - | 37.1 | 38.6 | 46.4 |

- **The signal for E-R2 is go again, on the count that includes queries.** It supports no claim: the papers were used in development and
  the rule was written after reading their queries.
- Chance that E-R2 passes, simulated: about 0.7 if the effect holds and D is 0.95; about 0.5 if D is 0.90
  ([protocol](../../../../../evals/research_communication/authoring-items/manuscript-review-2/protocol.md), section 8).
- Phase 1 used about USD 799 of the USD 820 cap. A review now costs USD 8.06 on average, about 50 % more than the base. The
  estimate for E-R2 stays at USD 1,900.

The sections below describe the confirmation of 2026-12-25 and are kept as written.

## Result as first reported

**The changed review path passes the approved stop rule on the 18 development papers, so the signal for the held-out
evaluation of manuscript review (2b-R) is go.** Each version reviewed each paper once in the comparison.

| Condition | Base | New | Limit | Met |
|---|---|---|---|---|
| Burden: rejected or immaterial findings per unmodified paper | 16.38 | 7.38 (0.45 x) | 9.83 (0.6 x) | yes |
| Planted defects found | 11 of 11 | 11 of 11 | 10 | yes |
| Material findings per unmodified paper | 24.62 | 21.25 (0.86 x) | 18.47 (0.75 x) | yes |
| Rejected findings rated major, per unmodified paper | 0.375 | 0.125 | 0.375 | yes |

This is a screen on papers used for development. It chooses what goes on to the held-out test and supports no claim.

## How sure is it

- **Resampling the 8 unmodified papers** gives a 95 % range of 0.34 to 0.64 for the burden ratio and 0.73 to 1.04 for the
  material ratio. Both ranges cross their limit slightly: the pass is likely, not certain. The range does not include
  the variation between two reviews of the same paper.
- **Papers not used in the trial rounds.** On the 3 unmodified papers the rounds never touched, the burden ratio is 0.52
  and the material ratio 0.97; on the 5 that were used, 0.41 and 0.81. All 18 were used for the diagnosis.
- **One paper got worse**: the burden fell on 7 of the 8 papers and rose from 7 to 11 on rda4c92ba.
- **Round two looked better than the confirmation on the same 5 papers**: material findings 27.4 there, 21.8 here, with an
  unchanged plugin. Single reviews vary this much.
- **By the task file's original rule it would not pass.** That rule allowed a rejected finding on at most a quarter of the
  unmodified papers; here it is 3 of 8 (base 7 of 8). The user replaced it on 2026-12-25, before any change was tried,
  because that share grows with the length of a report.
- Verdicts and materiality come from models (two readers, a third on splits), not from physicists.

## What the diagnosis found

The base found all planted defects. Its problem was volume: 46 findings per paper, 9 % of them rejected, and 45 % of the
unplanted ones either rejected or without consequence for a number, claim or conclusion ([diagnosis](diagnosis.md)).

## What changed

| Item | Change |
|---|---|
| P1 | three classes: finding, query to the authors, observation; only findings count as defects |
| P2 | each card row says when it is violated and what is not a finding |
| P3 | card rows are sorted before the review, with a logged reason for each one left out |
| P4 | a fresh reviewer checks the findings; a refuted one is not adopted but stays in the report with the reason |
| P5 | the report lists findings by weight, then queries, observations and what was not adopted |
| P6 | figures are named and opened, never judged from the caption (140 of 142 opened, base 122 of 142) |
| P7 | the quick referee read uses the same classes |
| S0 | capability claims are tied to what a host must be able to do, not to one host |

P8, the support matrix text, belongs to T10. The evaluation tools (EV1 to EV9) are built and tested.

## The development loop

| Per unmodified paper, ratio to the base on the same papers | Round one (10 papers) | Round two (10) | Confirmation (18) |
|---|---|---|---|
| burden | 0.18 | 0.33 | 0.45 |
| material findings | **0.41, missed** | 1.02 | 0.86 |
| planted defects | 6 of 6 | 6 of 6 | 11 of 11 |

Round one folded questions together and its checker refuted sound findings over details. Both were corrected for round
two; nothing changed between round two and the confirmation reviews ([development loop](dev-loop.md)).

## Checks

- **Content check:** a marker phrase for every required point of P1 to P7 and S0 is in the committed text (69 of 69).
- **Tests:** the full suite passed on `030df0145` (9 of 9 parts). After the confirmation reviews one closing line was added
  to the claims reference and the suite was run again on `f2530b39c`: 7 of 9 parts passed at once, 2 on a second run. The
  two failures were hep-computing process tests with limits of 1 and 2 seconds, in code this branch does not change.
- The claims registry check lists no problem. Both statistics claims stay `needs-reassessment`, and there is no manuscript
  claim.
- All 18 confirmation reviews reached tier R2.

## Usage

Phase 1 used about USD 603 of the USD 650 cap (task file: 400; raised by the user to 550, then 650). The confirmation
took USD 136 for reviews and USD 54 for grading. A review costs USD 7.57 on average (6.08 to 8.72) and takes 11 to 19
minutes; the base cost about USD 5.4. **The new path therefore costs about 40 % more per review.**

## Phase 2: to be decided by the user

| Part | What | Measured basis | Estimate with 30 % added | Task file |
|---|---|---|---|---|
| 2a | independent review of the branch; statistics pilot (E-S1) | about USD 0.35 per statistics trial; the reviewers are not measured | USD 200, kept from the task file | 200 |
| 2b-S | held-out multi-step statistics test (E-S2) | 60 trials with grading about USD 40, plus building and review | USD 80 | 270 |
| 2b-R | held-out manuscript test (E-R2) | 90 new-path reviews at 7.57, 48 base reviews at 5.4, grading of 138 at 3.3, about USD 50 for building and audit: USD 1,450 | **USD 1,900** | 1,300 |

- **2b-R needs about two weeks of the account's usage.** One five-hour window holds about USD 125 before the tool pauses,
  and phase 1 suggests roughly USD 1,000 per seven days. Both are rough: other use of the account counts too.
- **Risks of 2b-R:** some defect types are rare, so about 400 papers must be fetched; if papers differ strongly, the draft
  simulation gives the detection rule only 0.75 power with 11 instances of the scripted defects.
- **The user's own part:** case seeds, sealing and passphrases, and about 1.5 hours of audit.

**Recommendation.** Approve 2a and 2b-S. For 2b-R, approve first only the drafts, the review of the protocol and the
simulation (about USD 50), and decide on the full run at the gate the task file has for this, H1(b'), when its size and
power are known. Without 2b-R the manuscript changes can ship at evidence level `engineering`, with these numbers
labelled exploratory and no claim.

## Open points

- E-S1 can use 16 instances now; 31 more only if the user has the old g2h seed and g2x archive.
- The new version still states a problem about twice (counted in round two).
- Nothing has been pushed; push, merge and release are not approved.
