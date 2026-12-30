# E-R2 report: manuscript review on held-out papers

Reviews 2026-12-27 and 2026-12-28, grading and audit 2026-12-30. Arm A: 0.87.0 (`0a581a062`). Arm B: `96a9ca554`. Protocol `rp-er2/1`:
`evals/research_communication/authoring-items/manuscript-review-2/protocol.md`. Numbers: `er2-results/`. No paper text is quoted here.

## 1. Decision

**Arm B is not shown to be better than arm A: rule 3 (detection kept) fails; rules 1, 2, 4, 5 and 6 hold.**
Ratios B to A with 95 % intervals: burden 0.525 (0.438 to 0.619), sensitivity burden 0.534 (0.448 to 0.625), material findings 0.957 (0.834 to 1.082).

| Rule | Arm A | Arm B | Limit | Holds |
|---|---|---|---|---|
| 1 Burden: rejected or immaterial findings per control review | 16.29 | 8.37 | p 0.05 and 0.025; found 8e-12 and 6e-5 | yes |
| 2 The same with empty queries | 16.29 | 8.51 | as rule 1; found 1.2e-11 and 6e-5 | yes |
| 3 Detection D on injected defects | 0.938 (0.75 to 1.0), N 8 | 0.864 (0.727 to 0.955), N 11 | lower bound of B 0.80 | **no** |
| 4 Rejected majors per control review | 0.54 | 0.22 | not higher | yes |
| 5 Reviews complete; interruptions; isolation | 48 of 48; 1; met | 89 of 90; 4; met | 88 of 90; 10 %; met | yes |
| 6 Material findings per control review | 14.82 | 14.54 | 0.75 times A | yes |

All graders were calibrated. With one judgement per problem for both arms the burden ratio is 0.547, below the 0.8 at which wording could explain it.

## 2. Suite

30 instances, 138 reviews (48 A, 90 B): 14 unmodified papers, 11 instances with 19 injected defects, 3 with a defect the authors later corrected, 2 with
a withheld input. Four instances (2 controls, 2 with defects) are in Traditional Chinese. The pool gave no usable case of a changed confidence level or
of an overstated agreement; in English, only number changes occur more than once and no removed qualifier occurs.

## 3. Detection by type, arm B

| Type | Used in development | Found |
|---|---|---|
| number changed | yes | 15 of 24 |
| systematic removed | yes | 9 of 9 |
| uncertainty type | yes | 6 of 6 |
| qualifier removed | yes | 3 of 3 |
| local as global | no | 6 of 6 |
| sidedness | no | 6 of 6 |
| figure only | no | 3 of 3 |
| **natural, corrected later by the authors** | - | **2 of 9** (D 0.22, 0 to 0.33, 3 papers) |

Arm A was not run on the natural defects, so nothing can be said about a change there.

**What the three natural defects are** (read after the score, changes nothing above). Two are slips of typing: a digit missing in the name of an object
(`r790f9c6b`) and a misplaced bracket (`rd726aa59`). One is an error of physics as printed: a wrong sign in a phase in an appendix (`rdd721ee7`), missed in all
3 reviews; no card row asks for equations. Of the two credits, the one of `rd726aa59` cites the line; the one of `r790f9c6b` is about another
statement and looks wrong. So 1 of 9 is the fair count, and the set hardly measures what a referee is asked for.

**Verification.** It took out 80 of arm B's findings; the graders had rejected 20 of them, and 60 were valid. It costs one or two of the 5.6 dispatches of a review.

**Found by arm A in both trials and by arm B in none:** `r30ae0143-d1` and `r4285367c-d2`; section 4 reads them.

## 4. Why rule 3 fails (read after the score; changes nothing in section 1)

In four papers the same wrong number was injected in the abstract and in the conclusions, as two defects. A finding can be credited with one defect only.
All 9 misses of arm B are in three of these papers (`r30ae0143`, `r4285367c`, `radd08f0b`). In each of the 9, the finding credited with the other defect
names the wrong number in both places. The misses therefore come from the way merged findings are counted, not from errors that the reviews left out.
This is a fault of the suite and the matching rule, both written by the developer and frozen before the runs. The reading was done by the developer's own
context, without a second reader, after the score was known. It explains the result and does not replace it.

## 5. Audit by the user

The user judged 24 findings on controls without seeing arm or outcome. Weighted agreement on empty against not empty: **0.907** (A 0.892, B 0.922), above
the 0.8 that asks for a warning. It differs on 2 of 24, both called immaterial by the graders and material by the user.

**"Rejected" does not mean false.** The graders' rule rejects a finding that is false, or true but not a real problem. They had rejected 8 of the 24; the user
called all 8 true but without consequence, and none of the 24 false. So the counts of rejected findings are no counts of false statements.
(Corrected on 2026-12-30: this section first said that the answers cast doubt on the rejections.)

## 6. Other measures

| Measure | Arm A | Arm B |
|---|---|---|
| Control reviews with a rejected finding | 26 of 28 | 24 of 41 |
| Findings per review | 34.0 | 26.6 |
| Words per finding | 24 | 45 |
| Queries / observations per review | 0 / 0 | 1.1 / 23.9 |
| Points raised outside the plan, not graded | 9.9 | 5.9 |
| Withheld input named | 2 of 4 | 3 of 6 |
| Tier reached R2 / R1 | 42 / 6 | 86 / 3 |
| Cost per review (USD) | 5.39 | 7.87 |

Reviews cost USD 988 and grading USD 322, together 1,309 of the approved 1,900.

## 7. Claim

By section 9 of the protocol, independent of the decision: `hep-review/manuscript-review` is `evaluated-scope` for presentation-level review of English LaTeX HEP
papers of 2,000 to 6,000 words at tier R2. It quotes the English figures: D 0.833 (0.667 to 0.944, N 9) on injected and 0.222 (0 to 0.333, N 3) on natural defects; burden
8.23 per control review. The protocol allows "up to four" defects; the English instances held one or two, and the claim says so. Usage warnings:
a rejected finding on 21 of 35 English control reviews (0.60, above 0.2), and D on natural defects below 0.8. The protocol does not say whether its
warning on D covers natural defects; it is given here, the stricter reading.

**The claim states what was measured. It does not say that the new path is better than 0.87.0.**

## 8. Limits

- Injected defects are more regular than natural ones, and a model vetted them: D on them is an upper view. The natural defects are few, and most were missed.
- No citation defect was in the suite, so the review of citations is measured only through the requests that needed a withheld record.
- One model family reviews, vets, grades and judges materiality. Real mistakes in controls are judged, not known.
- The developer wrote the catalogue, the review rules, the suite tools and this report.
- Papers are selected by open licence, length and category. Measured inside the E0 sandbox on Linux only.
