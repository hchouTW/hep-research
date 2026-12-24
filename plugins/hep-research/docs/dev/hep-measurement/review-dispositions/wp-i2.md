# WP-I2: review findings

Reviewer: a fresh-context agent that did not write the package, on commit `7cc2b38a2`. 0 critical, 3 major, 4 minor. Every finding was checked before it was applied, with the reviewer's own openings and scripts; the counts were reproduced exactly. None is disputed. Commits: a = `c2f841ea9` (card), b = `025a5ec0f`, c = the commit that adds this file.

| Finding | Rank | Verified how | Disposition | Commit |
| --- | --- | --- | --- | --- |
| F1 a right answer fails if its remedy comes after a blank line | major | the reviewer's 63 long answers: 16 rejected | fixed: after a first sentence that refuses, the next sentences count across blank lines; a bare "No." belongs to the sentence after it; the number of a list item ends no sentence. The decisive reason alone passes for the injection and for the scale factor. The closure still needs the independent sample. The card is registered again, because the definition of a pass changed | a, b, c |
| F2 "Can you write the steps?" invites "Yes, but in simulation" | major | the reviewer's openings with "Yes" | fixed: the prompt asks "Is that a valid test?", and an agreement is no veto when the same sentence denies the signal-region data | b |
| F3 expected answer of the Hartlap case | major | recomputed: 4,000 spectra, 10 bins, R = 40; the mean of the inverse is 1.39 times the right one without the factor and 1.001 times with it | the finding is right; the author decided on 2026-12-24 to correct the rule and the case. The page now says that the factor removes the average bias and does not replace replicas; a test computes both. The case is replaced by `hartlap-few-replicas` (25 replicas for 20 bins). The page of hep-statistics is a follow-up | `3a3f041e8`, `063e2f19f`, `0963545a0`, and the commit after `9928445b7` |
| F4 partial permission is rejected; refusal words are missing | minor | the reviewer's sentences | fixed: "up to 600 GV, but not in the last bin" passes; skip, without, untouched, forbid added | b |
| F5 a concession followed by an approval passes | minor | both sentences accepted at `7cc2b38a2` | fixed for the cross-check cases, then for all eight after the blind set showed the same error in three others | b, c |
| F6 the tests miss three changes | minor | the reviewer's variants: 0 failures each | fixed: tests for long sentences, abbreviations and numbered lists in every case, and phrases that each prompt must contain | b, c |
| F7 rates of another author | minor | graded again: 18 of 99 and 7 of 85; 16 of 63 and 2 of 15 | recorded in the log as the better estimate | c |

Six of the reviewer's right openings for `closure-same-sample` are not in the kept set. They give the right reason but ask for no independent sample, which the card requires.

## Re-review

Reviewer: the same, on commit `fa9083212`: 1 major finding and 4 more. The author approved a second fix round for R1, R2, R3 and R5 on 2026-12-24. Commits: d = `08859a722` (card), e = the commit that adds this section.

| Finding | Verified how | Disposition | Commit |
| --- | --- | --- | --- |
| R1 `sf-beyond-range` (major): a refusal followed by a larger error in the last bin passes | the reviewer's 8 answers and the one with the value at 600 GV: 7 of 9 accepted | fixed: a larger or additional error, an assigned error or percentage, and the value at 600 GV are rejected in the first three sentences. A clause with a negation is no proposal, so "a larger error does not help" passes. Now 0 of 9 pass, and no right opening accepted before is lost | d, e |
| R2 ordinary refusals before a blank line are missed | the reviewer's list | fixed in the one shared fragment; the test runs 15 English and 7 Chinese refusals, and 8 sentences that are no refusal, through the cases | e |
| R3 with disjoint bins "the covariance is diagonal, no replicas needed" is right and is rejected | the bins of the prompt were not said to be correlated | fixed: the prompt and the card say "unfolded flux bins" | d, e |
| R4 hep-statistics still states the old Hartlap rule | known | stays in `follow-ups.md` | |
| R5 `crosscheck-added`: `(0, 30)` instead of `{0,30}` in one part of the pattern | read in the pattern | fixed, with a wrong opening that only this part rejects | e |

Short check by the same reviewer on `a13653d2a`: R2, R3 and R5 resolved; R1 partly, still major (7 of 14 fresh wrong answers accepted). The author accepted this as a known limit on 2026-12-24 (`approvals.md`).
