# WP-G execution log

Card: `tasks/wp-g.md`, registered with SHA-256 `3a000ef5fdabe989e2f0bb6506e18fdc47979c9738ec1526d1cce40f89f0c7e9` before any run it judges. Branch point: `4812833d5`; snapshot `<work root>/wp-g/snapshots/base.json`.

- **Sources.** arXiv versions, 2026-12-24, full relevant sections (places in the pages). `to-verify` of item 3: the SIDIS statement is in arXiv:2409.03691, Sec. 2.3.2 (pp. 10-11); arXiv:2604.04765, Sec. 1.5, gives the reason only. arXiv:2607.07811 exists; its "few per cent" is the parity-violating electron single-spin asymmetry, not a double-spin asymmetry.
- **Zenodo.** The Yellow Report record refused automated access (403); arXiv:2103.05419 was read instead.
- **Differences from Part B, for the final report.** Items 1, 2, 3 and 5 concern evidence sentences; item 4 refines a sentence of item 3's proposed content, which the page still recommends as the simplest choice. D1's decision stands and Part B is unchanged (confirmed by the coordinator).
  1. D1 says that H1 unfolds detector, background and QED effects together. Eqs. (7) and (8) of arXiv:2403.10109 unfold to the level with radiation and apply a separate published factor. The page keeps the joint unfolding as route 2, without that source.
  2. "HERA used simulation rather than factors applied afterwards" (arXiv:2103.05419, Sec. 7.6.2). H1 (arXiv:2403.10109, Eqs. 7 and 8; arXiv:1206.7007, Eq. 16) and ZEUS (arXiv:1302.5058, Sec. 7) do apply bin factors, computed with a radiating generator (for arXiv:2403.10109 with its (E - Pz)_gen cut; the other two do not state the cuts).
  3. The STAR paper (arXiv:1906.02740, Sec. V) gives no condition for the relative-luminosity approximation. The derived one is (P_1 P_2 A)^2 and |Delta r/r| small against 1.
  4. "Same reconstruction method" is sufficient, not necessary: ZEUS (arXiv:2405.18136, Sec. 2) uses another method at hadron level, and the unfolding carries the difference.
  5. "Born" has different contents at ZEUS (arXiv:2405.18136, footnote a) and H1 (arXiv:2403.10109, Sec. 4). The page asks for the content in words.
- **No row for beam-gas background.** Not in item 3, cut for the size limit.
- **Broken variants.** 60 variants of the code (10), the template (1), the DIS page (47) and the QED section (2). First run: 58 caught, 1 not applied because of a line break, 1 not caught (sign of the polarized tail). The test got a calculation from the two states; both are caught now. Statements in words (for example "2 (E_e - E_g)", "one more factor A", the offset factor (1 - f)/f) are matched as text and recomputed beside it, so a rewording also fails.
- **Snapshot.** 160 files, reviews identical to the branch point.
- **Quick load.** 25,520 bytes (branch point 25,472; one routing row of 48 bytes).
- **First full run, `faa780ed4` (jobs 8941685 to 8941687, 5.45 core-hours; run by the coordinator).** 16,472 tests, 1 failure: `tests.tools.test_subprocess_timeouts`, a subprocess call without a time limit in `test_dis_measurements.py`. 31 static checks pass, 2 skipped. Fixed with `timeout=120`.
- **Review and fix round.** `review-dispositions/wp-g.md`; fixes in `9f7f17ec5`. The page has 24,327 bytes.
- **Broken variants after the fixes.** 93 variants: the 60 above, 22 of the reviewer and 11 new ones. 89 are caught. One of the reviewer's was not applied because its text does not occur; the same change without the backticks is among the 60 and is caught. Three stay uncaught: two numbers quoted from papers (1.02; 1.03 +- 0.05), which nothing here can compute, and the sentence that the size of a correction does not measure its uncertainty. The snapshot, the quick load and the routing cases are unchanged.
- **Re-review of `cee1c9c73`.** Nothing critical or major left; four minor points on wording (N-1 to N-4), fixed by the coordinator without another review. The reviewer notes that the count of uncaught variants holds for the variants of this log only: of 19 further ones, 8 were caught and 11 not, all changes of a statement in words that is correct as it stands.
- **Merge with WP-E.** Additive conflicts in the changelog, the guide and `review_measurement_spec.py`: both sides kept; README counts set to 14 references and 44 test modules; inventories regenerated. Snapshot identical (160 files).
- **Second full run, `1f3bba571` (jobs 8943457 to 8943459, 5.41 core-hours).** 16,522 tests, 0 failed; 31 static checks pass, 2 host checks skipped.
- **Merge.** `96745aa0f`, the same tree as the tested package head.
