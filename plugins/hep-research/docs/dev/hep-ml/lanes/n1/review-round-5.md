# Disposition of review round 5 (reviewed head 58b4c036f), second worker

No change of the method or of a decision: `studies/same_decisions.py` finds 2,820 of 2,820 outputs identical, new fields removed, over all 282 cases of both studies.

| Finding | Disposition |
| --- | --- |
| R5-1 major, missing value of large weight | page: rate by weight from an own run (`studies/absent_value.py`, 400 toys per case), weighted simulation beside data named; `remark` in the output and the block; changelog; ledger gap |
| R5-2 minor, one weight only | page and ledger gap give weights 5 to 100; the card lists the limit as not met at 50 and 100, the earlier row stays |
| R5-3 minor, `loss_not_found` | uses the distance of the loss with the others in proportion; the limits in `few_values` are null when the distances did not run |
| R5-4 minor, `no_trace` | added to both drafts; `review-5/adv.py` reports no problem |
| R5-5 minor, remedy and evidence without groups | remedy covers input without groups; evidence test fails on the released script by assertion |
| R5-6 minor, which p-value decided | `ks.decided_by`, `ks_decided_by` in the block |

**When the remark appears.** The reviewer's condition alone, a value with rows in one sample only, holds for every value of a continuous feature, so it would mark nearly every shift between weighted samples.
The remark needs a stretch without rows that chance does not explain, and a distance that is not above `critical_d` without the rows there. A shift that stays without the absent values is not marked.

**Numbers against those of the reviewer** (true, weights 5, 20, 50, 100, 200): 20 weighted runs of 40 beside 20,000 unit rows 4%, 16%, 42%, 67%, 83% (0.9%, 17%, 41%, 64%, 79%);
simulation with weight 100 beside 20 runs, 2%: 37% (42%); both weighted alike at 100: 13.0% (14.3%). They agree within the statistical errors, except perhaps at weight 5 (4.0% of 400 against 0.9% of 224).
The released script gives 2% to 4% with weighted runs, but 11% to 56% beside 800 single weighted rows.

**Still without a remark:** both samples weighted alike; verdicts from the classifier test alone.

**Card.** Rows were only added after the runs of round 5, under their own heading. The card frozen before the runs of round 4 has the SHA-256 bf956797fb6010cdfde5f8f3b70d5dd341d9f7b4ba94fdf47d59e671e2f4ee1a.
