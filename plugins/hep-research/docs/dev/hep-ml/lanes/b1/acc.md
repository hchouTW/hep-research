# Acceptance of lane B1

| Row | Result | Evidence |
| --- | --- | --- |
| WP-B, per bin | met | `test_bdt_evaluation.py`, G2 and G3 |
| WP-B, uncertainty over 500 toys within 10% | met | the same |
| WP-B, defaults | met | `studies/compare_with_parent.py` |
| Card, coverage 0.683 (0.04) and size within 10% at 20 or more expected effective entries | **not met** | run 503; 8 values outside, all with scores in steps of 0.1 |
| Replacement for tied scores, chosen after the results were seen: coverage at most 0.04 below that of the true spread, size 0.90 to 1.15 | met | the same toys: largest shortfall 0.034, size 0.96 to 1.12 |
| Other rows of the card | met | runs in `state.yaml` |

**The row that is not met.** Ruling of the reviewer in round 1 (Section 3.8, step 4): the condition is wrong for tied scores, the code is right.
In own toys of the reviewer, 20,000 per setting, the coverage in seven of the eight settings is 0.637 to 0.654, and the true
standard deviation itself covers only 0.640 to 0.658, because the result is shifted by about 0.3 standard deviations and has steps. No correct
standard deviation can meet 0.683 (0.04) reliably there. The eighth setting is too large by 11%, on the safe side. The row in the card is not edited.
No formula and no limit of the uncertainties was changed after the ruling. The row is also in `../../follow-ups.md`.
