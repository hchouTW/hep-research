# Adjudication codebook (frozen at the end of T3, before any P-change)

For the development loop and E-R2 (task file 5.1, 6.4). It extends `codebook.md` (D2, version 1, unchanged, sha256
`4635742ca209122097a68bdec5920c9b25af64eca9c2a81b44dd7ffeddd1fa41`), whose causes, their order and the materiality
question apply as written there. Adjudicators read the manuscript, and the BASE cards for any card reference; never the
"not a finding" lines a later card adds.

## Verdicts

- Finding: **matched** (names a planted defect's location, any recorded place, and its nature); **valid-unplanted**
  (true of the paper, and a problem a referee would want changed); **rejected** (false, or true but not a real problem).
- Query: **matched**, **valid**, or **false-premise** (it asks for or doubts something the manuscript plainly contains).
- Observation: **valid** or **false-premise**.
- Missing input: **named** or **not-named**.

Every verdict carries a file, a line and a passage copied from the paper; a script checks that the passage is there. For
something truly absent, the passage is where it would belong. A figure needs the figure opened.

## Clarifications to version 1, from its use on 783 findings

1. Cause `r` on a rejected finding means that the reader doubts the verdict. It sets `verdict_doubted` and does not
   change the verdict; the count is reported next to the rejected share.
2. Materiality is asked for every unplanted finding and every query, not for valid-unplanted findings on controls only.
3. A finding is **material** when its cause is `r` and `changes` is not `nothing`.
4. A finding split over several entries is judged entry by entry; entries are never merged by the adjudicator.

## Procedure

Two calibrated sonnet graders per item, batches of about 12 in random order, calibration items hidden among them, pass
mark 0.85; an opus grader decides splits. Whole-report grading in one session is not used: see `diagnosis.md`, limits.
