# WP-G execution log

Card: `tasks/wp-g.md`, registered with SHA-256 `3a000ef5fdabe989e2f0bb6506e18fdc47979c9738ec1526d1cce40f89f0c7e9` before any run it judges. Branch point: `4812833d5`; snapshot `<work root>/wp-g/snapshots/base.json`.

- **Sources.** arXiv versions, 2026-12-24, full relevant sections (places in the pages). `to-verify` of item 3: the SIDIS statement is in arXiv:2409.03691, Sec. 2.3.2 (pp. 10-11); arXiv:2604.04765, Sec. 1.5, gives the reason only. arXiv:2607.07811 exists; its "few per cent" is the parity-violating electron single-spin asymmetry, not a double-spin asymmetry.
- **Zenodo.** The Yellow Report record refused automated access (403); arXiv:2103.05419 was read instead.
- **Differences from Part B, written as the sources say.** (a) D1 says that H1 (arXiv:2403.10109) unfolds detector, background and QED effects together. Eqs. (7) and (8) unfold to the level with radiation and apply a separate published factor. The page keeps the joint unfolding as route 2, without that source. (b) The Yellow Report contrasts HERA's simulations with factors applied afterwards; H1 and ZEUS do apply bin factors, computed with a radiating generator in the cuts of the measurement. (c) The STAR paper gives no condition for the relative-luminosity approximation. The derived one is (P_1 P_2 A)^2 and |Delta r/r| small against 1. (d) "Same reconstruction method" is a sufficient choice: ZEUS (arXiv:2405.18136) uses another method at hadron level, and the unfolding carries the difference. (e) ZEUS and H1 mean different contents by "Born"; the page asks for the content in words.
- **No row for beam-gas background.** Not in item 3, cut for the size limit.
- **Broken variants.** 60 variants of the code (10), the template (1), the DIS page (47) and the QED section (2). First run: 58 caught, 1 not applied because of a line break, 1 not caught (sign of the polarized tail). The test got a calculation from the two states; both are caught now. Statements in words (for example "2 (E_e - E_g)", "one more factor A", the offset factor (1 - f)/f) are matched as text and recomputed beside it, so a rewording also fails.
- **Snapshot.** 160 files, reviews identical to the branch point.
- **Quick load.** 25,520 bytes (branch point 25,472; one routing row of 48 bytes).
- **Not run.** Full Slurm runs, independent review and merge belong to the coordinator.
