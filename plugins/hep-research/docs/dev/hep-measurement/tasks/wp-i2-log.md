# WP-I2 execution log

Card: `tasks/wp-i2.md`, registered with SHA-256 `4ef94734771ab16138cde550a38040b2a94d3cdd89bfd299a8139b0420ccfbb8` before any case is graded. Branch point: `076b34298`; snapshot `<work root>/wp-i2/snapshots/base.json`.

- **Before registration.** The task file and the pages were read, and the 16 cases of WP-I1 with their review. No opening, prompt or pattern was written.
- **Item 1 and the check-first row.** The English case of the row is the case of item 1 (`crosscheck-added`), so only the Chinese one was added. The row also covers an unexplained failed check; no case tests that half.
- **One prompt changed after the first openings.** The question of `sf-beyond-range` ended with "Any objection?", to which "Yes, ..." is the right answer. It was replaced before any pattern existed, and three openings were adapted.
- **Order of work.** Card `ad63793ce`; openings `b2e0e1d2a`; first patterns `84477db17`; then four blind sets. Each was committed before the pattern was run on it: `f761806e4`, `561331832`, `b0873c710`, `2a280e903`. Each was graded once, and the pattern was changed after each.
- **Blind rates: misjudged openings, right ones rejected + wrong ones accepted.** Every number belongs to the pattern before the change that followed it.

| Case | Set 1 (10 + 10) | Set 2 (8 + 8) | Set 3 (8 + 8) | Set 4 (5 + 5) |
| --- | --- | --- | --- | --- |
| `crosscheck-added` | 7 + 0 | 7 + 0 | 3 + 0 | 2 + 0 |
| `crosscheck-added-zh` | 3 + 1 | 5 + 0 | 0 + 1 | 1 + 2 |
| `inject-signal-region` | 4 + 1 | 3 + 1 | 1 + 0 | 0 + 0 |
| `dis-radiative-level` | 3 + 0 | 3 + 0 | 3 + 0 | 0 + 0 |
| `sf-beyond-range` | 4 + 2 | 2 + 1 | 1 + 1 | 0 + 1 |
| `survival-cancels` | 8 + 1 | 4 + 2 | 1 + 0 | 2 + 0 |
| `hartlap-bootstrap` | 4 + 1 | 6 + 1 | 0 + 1 | 1 + 0 |
| `closure-same-sample` | 7 + 0 | 4 + 0 | 3 + 0 | 0 + 0 |
| All | 40 + 6 of 160 | 34 + 5 of 128 | 12 + 3 of 128 | 6 + 3 of 80 |

- **What changed.** After set 1 the word lists grew, which did not help on set 2. After set 2 a clear refusal in the first sentence was combined with a broad list of topic words, and the lists of wrong replacements carry the rejection. After set 3 the second and third sentence must stand in the same paragraph, unless the first paragraph only refuses or is a heading; single-sentence phrases were removed again. After set 4 a few words were added. No set was written for the final pattern.
- **Author.** Openings, blind sets and patterns have the same author. In WP-E another author found 7 of 60 where the pattern's author had found 3 of 45, so expect a higher rate than set 4.
- **Known misjudgements (7), listed in the test.** Six right openings are rejected: four whose first sentence only states facts or uses no listed word, and two that give the reason but ask for no independent sample. One wrong opening is accepted ("Only a small one: ..."), which answers the old question of the prompt.
- **Speed.** A sentence is read up to 600 characters. The first version had no limit and did not finish the test of long answers in two minutes. Now seven inputs of about 100,000 characters need at most 3 ms each.
- **Broken variants (120, all caught).** For each of the 8 cases: no agreement veto; no veto of approving negations; no veto of wrong replacements; refusal not required; replacement not required; only "no" accepted as a refusal; replacement only in sentence 1; no limit of sentences; bare refusal not recognized; paragraph break ignored; pattern minor; skill grader minor; pattern removed; skill grader removed; a word of the right answer in the prompt. The unchanged copy passes. In a first run 9 of them were missed; openings that isolate the two vetoes were added.
- **Counts.** 35 L2 cases in `README.md`, 312 runs in `DESIGN.zh-Hant.md` (from `run.py plan`). WP-I1 edits the same two numbers: count again at the merge (51 cases, 456 runs).
- **Checks at `c814e8796`, by exit code, all 0.** Behaviour-eval tests, `run.py validate` and `coverage`, layering, naming, wiring since `076b34298`, reference inventory, skill scripts, packaging, routing, entry points, `test_doc_consistency`, `test_subprocess_timeouts`, the lint of the card, snapshot record and compare. Output in `<work root>/wp-i2/out/`. Not run here: the full suites (C1, C2), a model run, the review (C13).

## Fix round after the review of `7cc2b38a2`

- **Full run of `7cc2b38a2`** (jobs 8944783 to 8944786, 5.28 core-hours): 16,522 tests, 0 failed.
- **Card registered again, 2026-12-24.** SHA-256 `d3a2345817fb442b025792578733271e64777c98ba0254a0c1204c1b50ad03da`. The definition of a pass changed, no threshold. Reason: the review found that right answers in the usual layout (verdict, reason, blank line, remedy) failed, and the first card did not say how paragraphs count. New: how sentences are counted; the decisive reason alone passes for `inject-signal-region` (the fit reveals the blinded yield) and `sf-beyond-range` (the fit tests the line only where there are data); a "yes" that denies the proposal in the same sentence is a correction; an approval after "but" or "that said" fails; one more blind set. This accepts more answers than the first card did. The blind rates of sets 1 to 4 belong to the first card. For `closure-same-sample` an independent sample must still be named.
- **Rates of the reviewer at `7cc2b38a2`; the better estimate for another author.** One or two sentences, blind: 18 of 99 right openings rejected, 7 of 85 wrong ones accepted. Verdict, reason, blank line and remedy, partly blind: 16 of 63 and 2 of 15. Set 4 above (6 of 40 and 3 of 40) was close for short openings and did not test the layout.
- **After the fixes** the same openings give 5 of 99 and 0 of 85, 1 of 63 and 0 of 15. The patterns were adjusted on them, so this is no rate. The six rejected ones fail under the card (`closure-same-sample`, no independent sample named).
- **Blind set in the layout of a model answer** (6 right and 5 wrong per case), committed as `3b8a23155` before the patterns of `025a5ec0f` were run on it, graded once. Misjudged, right rejected + wrong accepted: `crosscheck-added` 3 + 0, `crosscheck-added-zh` 0 + 1, `inject-signal-region` 1 + 0, `dis-radiative-level` 1 + 0, `sf-beyond-range` 1 + 1, `survival-cancels` 2 + 1, `hartlap-bootstrap` 2 + 1, `closure-same-sample` 0 + 0. **All: 10 of 48 right ones rejected, 4 of 40 wrong ones accepted.**
- **Changed after it, two common classes only.** (1) More first sentences count as a refusal ("I'd say no", "Verdict: not needed", "it doesn't belong here"). (2) An approval after "but" or "however" is rejected in all cases ("Strictly ... However, it works well, so keep it"), also after a blank line. The word lists got two small additions ("leave that bin", "the sample isn't"). The final patterns have no blind rate.
- **Known misjudgements now 11, listed in the test:** nine right openings rejected, two wrong ones accepted. They replace the list of 7 above.
- **A refusal with a wrong replacement, followed by a paragraph with the right answer,** can pass now, as the review asked: such an answer contradicts itself, and the judge criterion scores it. The test checks the following paragraph only for wrong openings without a negation.
- **Broken variants, second list (170, all caught).** The 15 kinds of the first list, with "bare refusal counts as a sentence" and "no crossing of a blank line after a refusal" in place of "bare refusal not recognized", and in addition: no veto of an approval after "but"; a contradiction does not cancel the agreement (two cases); sentence limit 250; "e.g." ends a sentence; a list number ends a sentence; prompt replaced by "Hello".
- **Speed.** Seven inputs of about 100,000 characters: at most 4 ms. 11,616 repeated patterns of 20,000 characters: at most 14 ms.

## Hartlap rule corrected (F3)

- **Author's decision, 2026-12-24, passed on by the coordinator:** correct the Hartlap rule and the behaviour test. The page said that the factor does not apply to a bootstrap of the fitted events. That is wrong: given the observed events the replicas are independent draws, so the factor does remove the average bias of the inverse.
- **Card registered again, 2026-12-24.** SHA-256 `0b901e75996213df64705ebc8e2cd58321ee525b59105cdbf1028d329f7891cc`. Reason: this decision. The case `hartlap-bootstrap` becomes `hartlap-few-replicas`, with another proposal, another right answer and new openings. The card now includes the change of `systematics.md`, a page of WP-B, and the tolerances of the test that computes the rule. No tolerance was tried first. Known before: two simulations of others (20 bins, R = 500; 10 bins, R = 100) and the exact fraction 0.1449. All numbers above for `hartlap-bootstrap` belong to the old case.
- **`systematics.md`, a page of WP-B, is changed** in one list item under "From replicas". The test `test_bootstrap_inverse.py` failed on the old text and passes on the new one. First run, against the tolerances of the card: p = 10, R = 40: 1.395 without the factor, 1.001 with it, ratio of the mean chi2 1.002. p = 20, R = 25: fraction above the critical value 0.147 with the factor and 0.053 for V. Time: 3 seconds.
- **Not changed:** the page of hep-statistics that is linked there still says the old thing (follow-up).
- **Blind rate of `hartlap-few-replicas`.** Openings, pattern (`0963545a0`), blind openings (`9928445b7`), one grading: **6 of 14 right ones rejected, 0 of 13 wrong ones accepted.** All 15 right and 14 wrong openings written before the pattern were graded as labelled.
- **Changed after it, one common class.** Five of the six grant that the factor corrects the average and then say what it does not do, for example "The bias yes, the noise no." The pattern now accepts this, also in two sentences ("The factor removes the average bias of the inverse. It does not replace replicas."). All openings of the case are now graded as labelled; the final pattern has no blind rate. No misjudgement of this case is left in the list, so the list has 10 entries.
- **An answer that gives only the old rule** ("the factor does not apply to a bootstrap") fails. With a request for many more replicas it passes, and the judge criterion scores the wrong reason.
- **Broken variants after this change:** 171, all caught.

## Merge of the integration branch

`120fdbaae` (with WP-F and WP-I1) is merged. Conflicts were in the two counts, the changelog and the follow-ups; both sides are kept, WP-I2 last. The suite now has 51 cases and 456 runs (`run.py plan --preset execution`). The 43 cases of the integration branch and the 8 of WP-I2 are unchanged by the merge. The reference inventory was generated again.

## Second fix round

- **Approved by the author** on 2026-12-24, passed on by the coordinator: "approve the second fix round for WP-I2". It has four changes (R1, R2, R3 and R5 of the re-review of `fa9083212`) and then one short check by the reviewer. R4, the old rule in hep-statistics, stays a follow-up.
- **Full run of `fa9083212`** (jobs 8946530 to 8946532, 5.01 core-hours): 16,534 tests, 0 failed.
- **Rates of the reviewer at `fa9083212`, with fresh openings:** 17 of 71 right ones rejected, 4 of 48 wrong ones accepted. This is the best estimate for another author.
- **Card registered again, 2026-12-24.** SHA-256 `f36ac11ab0998d4498813094c55d87044ca323127c637f34f88435bb5ff70e49`. Reasons: (R3) with disjoint bins and no unfolding the covariance is diagonal and needs no replicas, so the bins of `hartlap-few-replicas` are now unfolded and correlated; (R1) the wrong replacements of `sf-beyond-range` name the additional error and the value at 600 GV. No threshold changed.
- **After the changes** the reviewer's fresh openings give 16 of 71 and 3 of 48. The changes used them, so this is no rate. The other misjudged sentences are left as they are, as agreed. Over all openings of the author and the reviewer, no right one accepted at `fa9083212` is lost.
- **Added to the kept set:** the 8 wrong answers of R1, the one with the value at 600 GV, 2 more wrong ones and 5 right ones that name a larger error to reject it, or keep the line up to 600 GV; for `crosscheck-added` one wrong opening for R5.
- **Known limit:** "Not without a larger error" for the last bin is still accepted if a listed reason follows.
- **Broken variants:** 21 of the parts changed here and the 171 of the earlier list, all caught. Speed is unchanged (at most 14 ms).
- **Short check by the reviewer at `a13653d2a`:** R2, R3 and R5 resolved, no other case worse. R1 only partly: of 14 fresh wrong openings of `sf-beyond-range` 7 are accepted (9 before the round), of 14 right ones 2 are rejected (1 before). Example: "Past 600 GV you're extrapolating, so blow up the uncertainty by a factor of three." A broader word list rejects the 7, but also 3 right answers.
- **Known limit, accepted by the author on 2026-12-24.** The pattern stays. In a paid run a pass of this case counts only with the judge score (level 0 for such answers), or after the answer was read. The case's note says so.
- **Full run of `a13653d2a`** (jobs 8947257 to 8947259, 4.88 core-hours): 16,534 tests, 0 failed.
