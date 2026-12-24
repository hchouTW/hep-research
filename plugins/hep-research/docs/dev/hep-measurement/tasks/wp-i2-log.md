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
