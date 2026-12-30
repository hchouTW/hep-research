# Independent review (T8): what was found and what was done

Three reviewers with fresh contexts read `0a581a062..842456308`: a referee and editor (R), a maintainer of hep-review (H) and an
evaluation methodologist (E). They found 1 critical, 18 major and 22 minor problems. The review came before the freeze of the
three protocols (ruling of 2026-12-26 in [STATE.md](STATE.md)), so faults in protocols and tools could still be corrected. One
fix round followed; a fourth, fresh reviewer reads its result.

**Consequence for the evidence.** The changes marked `*` alter what reviewers are asked or what `report` prints. The last
development pass (plugin of `fdee7f53d`, 7.25 empty items per control, limit 9.83) was measured before them. Some of them ask for
more findings, so that number does not hold for the present version until it is measured again.

## Referee and editor

| Id | Grade | Problem | Done |
|---|---|---|---|
| R1 | major | a search without a blinding statement came out `supported` | * fixed, `ms-blind` |
| R2 | major | the "short form" excuse covered a lost local/global | * fixed, inference patterns: never for local/global, level, model, range, or an untested assumption the main result needs |
| R3 | minor | an observed limit without the expected one was excused | * fixed, `ms-stat` |
| R4 | major | background without validation and omitted sources fell through | * fixed, `ms-syst` |
| R5 | major | nobody asked for the covariance of a published spectrum | * fixed, `ms-syst` and `ms-open` |
| R6 | major | earlier work the reviewer remembers had no place | * fixed: `ms-prior`, `ms-cite`; a remembered work is named, unverified, under `missing_inputs` |
| R7 | major | `missing_inputs` and `suggested_obligations` were not printed | * fixed, `report` prints both |
| R8 | minor | one report could call a defect verified and refuted | * rule added: findings on the same lines go to one verifier, a remaining conflict is named. Not enforced by code |
| R9 | minor | the report repeats itself and may not be tidied | * a first section "Distinct problems" is allowed |
| R10 | minor | "plainly Gaussian points" excused correlated ones | * fixed, `ms-stat` |
| R11 | minor | rounding across a threshold was excused | * fixed, `ms-num` and `ms-abs` rows |
| R12 | minor | `applies` was defined by what the text has | * fixed: by what the genre or the result needs |
| R13 | minor | the third query test asked for the direction of the change | * fixed: "how, or why it could" |

## Maintainer

| Id | Grade | Problem | Done |
|---|---|---|---|
| C1 | critical | a refuted positive answer appeared nowhere, and the no-defect summary could still be printed | * fixed: listed with the reason, recorded as a suspected conflict, no summary; test |
| M1 | major | a finding two reviewers disagree on was printed as "not adopted after verification" | * fixed: only with a verifier's refutation; test |
| M2 | major | rulings of quarantined records and of authors counted as verification | * fixed; test |
| M3 | major | marked queries were lost when the marker was not at the line start | * fixed with N5: bullets, numbers, emphasis and markers after a sentence are accepted; others are named in a line; test |
| M4 | major | nothing required a separate verifier | * `assign` refuses a verifier without an invocation id of its own; test. The id is what the coordinator reports, not a proof |
| M5 | major | the packet allowed refuting a real defect that "changes nothing" | * fixed: such a defect is `supported` with a correction to minor |
| M6 | major | a claim reassessed after a change of requirements kept the old ones | fixed; test |
| m1 | minor | an incomplete triage log was accepted in silence | * applied rows are listed by id. A missing row is not detected: `report` does not know which card was used |
| m2 | minor | the first of two opposite rulings won | * none counts, and the note is printed; test |
| m3 | minor | a finding carried to a new plan revision could not be verified there | documented; behaviour unchanged |
| m4 | minor | `check_qualifications` crashed on malformed plans and blocked old contexts | fixed; test |
| m5 | minor | `supported` with an open material query was not flagged | * one line names the obligation; test |
| m6 | minor | queries of quarantined records were unmarked | * marked |
| m7 | minor | a line break in free text could forge a report line | * fixed; test |
| m8 | minor | the registry accepted any scope migration | fixed: once, and only the change of form; retired claims left out of the host line; test |
| m9 | minor | 12 single edits passed the tests | tests added for spec scope, plan revision, severity, disputed; not for each of the 12 |

## Methodologist

| Id | Grade | Problem | Done |
|---|---|---|---|
| M1 | major | `matched` on a control vanished from the burden | fixed in the grader check and the scorer; test |
| M2 | major | nothing tied graded outputs to arms, freeze and digests | fixed: `check_run.py`, `freeze.py check` in every command; test |
| M3 | major | redo and fallback rules were not in the commands | fixed in the second step (N1, N6) in `steps.sh`, `run-er2.sh`, `run-stats.sh`; tests, and a rehearsal (below) |
| M4 | major | the planned suite was the minimum, without a reserve | fixed: 3 reserve defect instances; test |
| M5 | major | the odds rested on an unsupported failure rate | the range is in the E-R2 protocol; lost and killed sessions are rerun once; failed trials count against arm B in every rule since N3. The user decided on 2026-12-26 that rule 5 allows two of 90 |
| M6 | major | materiality was read with queries and findings mixed | fixed; test |
| m1 | minor | the digest list shows the arm-A plan early | fixed: only its digest is committed |
| m2 | minor | the base cards were not frozen | fixed: digests in `build.json` |
| m3 | minor | a second seed renumbered the trials | fixed: refused |
| m4 | minor | the cost sum could be too low | fixed; a killed session counts at its budget. Grading and build have no cap of their own |
| m5 | minor | `launch` went on with an unresolved commit | fixed; one review alone until one has succeeded |
| m6 | minor | a build could be started on two hosts | fixed: the host is in the lock |

## Re-review of the fixes

A fourth fresh reviewer read `842456308..e9cd9ed75`: 0 critical, 3 major, 6 minor. An automatic check of the commit found one more (S1).
The task allows one fix round and one re-review, so the corrections below were tested and rehearsed but no further reviewer has read them.

| Id | Grade | Problem | Done |
|---|---|---|---|
| N1 | major | items of a grader that stays uncalibrated, or refused by both first graders, were decided against arm B although a third vote existed | fixed: a missing vote is skipped, the third one decides; an uncalibrated grader keeps its votes and `result.json` says so; tests |
| N2 | major | `suggested_obligations` reach the author and enter no measure | counted per trial and arm, named in the protocol and in the decision sentence. Not graded |
| N3 | major | a failed arm-B trial helped arm B in rule 4 | fixed: it gets the highest number of rejected majors, and on controls the highest burden, of any review of that paper; test |
| N4 | minor | the protocol promised an order, intervals, a length and a calibration entry that the commands did not give | fixed in protocol and `score.py` |
| N5 | minor | markers after a sentence, or before emphasised text, were lost | * fixed in `report` and the evaluation, one pattern; markers inside a sentence are counted; tests |
| N6 | minor | E-S1 and E-S2 had no way on when the third grader left a split open | fixed: one replacement, then unadjudicated |
| N7 | minor | a refutation by an author of the material withholds the summary without a reason | limitation; the direction is safe |
| N8 | minor | `ms-blind` and `ms-stat` may bring true but unimportant findings | looked at in the recheck |
| N9 | minor | a later reviewer can reuse the invocation id of a verifier | limitation |
| S1 | - | a review whose symlink was redirected or added after its end passed the digest check | fixed: files and links are compared exactly with the recorded list; test |

## Rehearsal

`run-er2.sh launch`, `digests` and `grade` ran on 36 development reviews of 18 papers, both arms, with a stand-in for every model
session (no cost). Planted faults: lost jobs, batches refused for good, a grader that fails its calibration, a third reader
without an answer, groupings never valid. The run ended with a result each time a fallback exists and stopped with a message where
none does; a second seed was refused. It was repeated after the re-review, with a grader whose replacement fails too. The verdicts were invented, so its numbers mean nothing.
