# WP-B execution log

Card: `tasks/wp-b.md`, registered with SHA-256 `0bd8c2cc964918e0bcf5259dee367c09c87f82213e317c7073be48f09c654552` before any run it judges. Branch point: `c10dfd087`.

- **Pilots after registration, other seeds.** `chain_closure.py`: seed 5, up to 1,500 toys. With the first sample sizes every defect had an expected significance above 150, so the power could not be tested; the samples were made ten times smaller and the background fraction set to 0.0115, which puts its two defects at 5.6, just above the threshold 5.26. `sf_coverage.py`: seed 6, 300 toys.
- **Registered studies at `1b8bff623`.** Both passed every criterion; results in `studies/wp-b/` (`sf_coverage.json`, `chain_closure.first.json`). Extrapolation, 4,000 toys per truth: coverage 0.6875 to 0.6968 at 0.6827 and 0.9495 to 0.9598 at 0.95; the right family fails its validation at 0.045 to 0.055. A bend at x = 20 is rejected in 0.9988 of the toys, a bend at x = 40 in 0.754; for both the interval at `max_range` never contains the truth, also not in the toys that pass. The page says so. Chain: the nominal chain is rejected at 0.0248, every defect at 0.999 or more, the second spectrum is accepted at 0.994.
- **Change after the first result (chain study).** The rejection rate of the nominal chain was low partly because the covariance counted the Poisson variance of the generated truth, which cancels in recovered minus truth. The covariance was corrected, the page got the sentence, and the chain moved to `tests/skills/hep_measurement/synthetic_chain.py`. The study is repeated with the registered seed, toys and criteria.
- **Background mode unchanged.** Three inputs (one family; three families with a prescription; beyond the declared distance at 0.95) give byte-identical results with the script of the branch point and this one.
- **C3.** 160 files, reviews identical to the branch point.
- **Chain study repeated with the corrected covariance.** Every criterion passed (`studies/wp-b/chain_closure.json`): the nominal chain is rejected at 0.0315, every defect at 0.999 or more, the second spectrum is accepted at 0.9915.
- **First full run, `e5c5bb7f4` (jobs 8935015 to 8935017, 5.15 core-hours).** 23 failures in 16,421 tests. Cause: the tool contract named a failure state `refused`, which the schema does not have, and `tools/skill_scripts.json` was not regenerated. Both fixed; the refusal is part of the one failure state with exit 1.
- **Broken variants at `e5c5bb7f4`.** 56 variants, 5 not caught: one changed nothing; the others (both sources given, a failed family in the envelope, a zero fraction, the number of defects in the threshold) got a test.
- **Review and fix round.** `review-dispositions/wp-b.md`.
- **Second full run, `6df88f2b9` (jobs 8936088 to 8936090, 5.20 core-hours).** 16,428 tests, 0 failed; 31 static checks pass, 2 host checks skipped.
- **Extrapolation study repeated at `6df88f2b9`.** The result file is byte-identical to the first.
- **Final full run, `624634e6d` (jobs 8936526 to 8936528, 5.37 core-hours).** 16,430 tests, 0 failed; 31 static checks pass, 2 skipped. Snapshot identical (160 files). Quick load 25,472 bytes, unchanged.
- **Merge.** `d2746a6a7`, the tree of `624634e6d`.
