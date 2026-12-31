# Answers to the reviews of FIX-4

## Review 1 (commit 2ea2ea2bc: 0 critical, 1 major, 5 minor)

| Finding | Answer |
| --- | --- |
| F4-1 major, wrong fold without a name | VALIDATION says: 9,475 stated, in 2,080 a name equals another training name and events get a wrong fold without being named. The limit was already told to users, so page and help are unchanged: "Group names alone are not proof" in `multivariate-analysis-bdt-nn.md`, "groups" in the help of `apply_bdt.py`, and its message on stderr |
| F4-2, source of the speed-up | Both texts: nearly all from the TreeSHAP subsample; 0.92 with all events explained, 0.95 with scikit-learn |
| F4-3, 37 of 100 | Added |
| F4-4, reach of the checker | Every number of the three texts is compared with a list that was read (`numbers-read.json`), 22 numbers of CHANGELOG and README have a record, counts of scripts and pages come from the files, the parked lane is searched in all files of the skills and as prose. The damages of the review are variants. What no check sees stands in the help |
| F4-5, time limit of the BDT job | 90 minutes instead of 60, comment 20 to 59 minutes. Not divided: `test_pyproject.py`, the ledger and the gate scripts read one job |
| F4-6, "above" | The entries are named by id; note for T10 in `follow-ups.md` |

**All sentences "N of M" read again against the record.** The records confirm the others; changed or completed in VALIDATION:

- c2: 68 of the 80 settings can be compared, not all 80.
- jn-1: 0 refused holds after a repair; before it 35 of 100 in one case.
- jn-7: 131 equal runs of 209 cases.
- g: "a real gain found in 20 of 20" was a large gain; the rates for a gain of the declared size are added. 59 of the 60 null searches are `inconclusive`. Copies: which ones were tested, and that fewer than ten are not refused.
- jn-3: up to 36 of 300 maps undecided. q2: the first run with fresh seeds failed. m1: 76 of 2,304 settings accepted below the bar.
