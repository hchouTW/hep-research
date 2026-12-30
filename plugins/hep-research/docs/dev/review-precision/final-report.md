# review-precision: final report

2026-12-30. Branch `task/review-precision` on 0.87.0 (`0a581a062`); shipped code as evaluated at `96a9ca554`. Nothing is pushed, merged or released.

## Result

**The new review path raises about half as many findings without consequence and keeps the material ones, but the held-out comparison did not pass:
one of its six registered rules, detection kept, failed.** It is not shown to be better than 0.87.0.

| Held-out evaluation | Result | Claim |
|---|---|---|
| E-R2, manuscripts (138 reviews) | empty findings per unmodified paper 16.29 to 8.37; material ones 14.8 to 14.5; injected defects found 0.864, lower bound 0.727 against the limit 0.80; natural defects 2 of 9 | `manuscript-review`: `evaluated-scope`, English LaTeX papers of 2,000 to 6,000 words, two usage warnings |
| E-S2, multi-step statistics (60 reviews) | 100 of 102 found; false alarms 5 of 15 | `statistics-multi-step`: `evaluated-scope`, one usage warning |
| E-S1, single-page statistics (16 reviews, public suite) | 4 of 4 found; false alarm 1 of 4 | `statistics-single-page`: stays `needs-reassessment` (user) |

All 9 misses on injected defects are one wrong number planted in two places and reported in one finding, which the frozen matching rule credits once.
This was read after the score and does not change it. Details and limits: [E-R2 report](er2-report.md), [statistics report](../hep-review/g4-report.md).

## What changed in the plugin

- Findings, queries to the authors and observations are separate; each card row says when it is violated and what is not a finding.
- A fresh reviewer checks findings before they are adopted; refuted ones stay in the report with the reason.
- Reports are ordered by weight; figures are opened, not judged from the caption.
- A capability claim names what a host must be able to do, not one host.
- A review costs about 46 % more (USD 7.87 against 5.39 in E-R2).

## Open points

1. **Natural defects are mostly missed** (3 papers only, base not run on them). Two of the three are typing slips; the third, a wrong sign in an appendix
   equation, was missed in all 3 reviews.
2. The matching rule should credit one finding with every defect it names, or a suite should not plant one error twice. Needs a new protocol and new papers.
3. False alarms on correct statistics analyses: 5 of 15; two come from an incomplete case text.
4. "Rejected" covers findings that are false and findings that are true but no real problem; the user's audit called all 8 of its rejected ones the latter.
5. Whether to merge is the decision of the maintainer: the comparison as registered failed.

## Departures from the task

- The old E-R outputs no longer existed; the diagnosis used 18 new development papers (V-04).
- Three test files changed after the freeze, because they pinned the old claim states. No shipped code and no frozen file changed.
- The manuscript claim is narrower than the protocol allows: one or two defects per paper, as measured in English, instead of up to four.

## Cost

Phase 1 about USD 799, recheck 104, E-S1 and E-S2 about 26, E-R2 1,309.
