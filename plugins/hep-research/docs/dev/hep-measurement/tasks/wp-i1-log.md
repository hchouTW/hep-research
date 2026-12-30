# WP-I1 execution log

Card: `tasks/wp-i1.md`, registered with SHA-256 `2d0416372d84979c93f13727d2318961d61908d302f153482973b1983a504d07` before any run it judges. Branch point: `a26d31d9d`.

- **Tests that can fail (W5).** 134 broken variants of the 16 cases (each pattern without its negation, keyword, sentence end, agreement veto or bare "No"; the tool, its success, the flux or the interval not required; the owner list changed): every one is caught, and the unchanged copy passes. The first version of the test missed 41 of them, because every wrong opening also began with an agreement; the openings that isolate each part were added then.
- **Harness.** `validate` reports no error, `coverage` exits 0, and the harness tests pass.
- **Review.** 0 critical, 6 major, 9 minor (`review-dispositions/wp-i1.md`).
- **Two decisions on W5.** (1) The keyword may stand in the second sentence when the answer starts with a negation ("No, that is a common mistake. Use ..."): the skill asks for a correction first, and this is one. Without a negation at the start the first sentence alone counts. (2) `command_run` needs `--counts 4`, because reading or listing the script is not a calculation.
- **Openings.** On the reviewer's 156 right and 78 wrong openings the first patterns misjudged 69 and 75; the new ones misjudge 1 and 1 (left out of the test file). The patterns were adjusted on these openings, so the numbers say nothing about new wordings; the re-review uses fresh ones.
- **Broken variants, second set.** 218 variants of the patterns, prompts, skill and graders: all caught, and the unchanged copy passes.
- **Re-review of `23653eeae`.** Two major findings were only partly resolved (M4, M5): of the reviewer's fresh openings, 33 of 103 right ones were rejected and 9 of 71 wrong ones accepted.
- **Second fix round (approved by the author, 2026-12-24).** The patterns were adjusted on these openings: 5 of 103 right ones are still rejected, 0 of 71 wrong ones accepted. These numbers are not blind; the short check of this round uses new openings.
- **Short check of `24dd88160`, blind.** 0 critical, 0 major, 5 minor. New openings: 15 of 96 right ones rejected, 10 of 78 wrong ones accepted (round before: 33 of 103 and 9 of 71). The earlier openings: 5 of 103 and 0 of 71. This is the estimate for unseen openings. In a paid run a failed first-sentence grader needs a look at the answer.
- **Small fixes after the check, not reviewed again.** Correcting words without a negation ("circular", "only the independent", 應該改, 要改用, 只適用, 不足以, 別放寬), "original sample", a script path set on its own line. Eight of the misjudged openings, one more of the same kind and one wrong opening are in the test file.
- **Broken variants at `dafce24e8`.** 218, all caught; the unchanged copy passes.
- **Merge with the integration branch (WP-0 to WP-G).** 43 L2 cases, all ids different; README and design document set to 43 cases and 384 runs (`run.py plan --preset execution`). 78 harness tests pass.
- **Full run, `f4057ffab`.** 0 failed; 31 static checks pass, 2 host checks skipped.
- **Merge.** `6c0c4120b`, the same tree as the tested package head.
