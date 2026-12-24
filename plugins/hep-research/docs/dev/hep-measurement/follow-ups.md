# Follow-ups of the hep-measurement strengthening task

- **Comparison gate and `radiative_level` (OQ-7).** `contracts/comparison/gate.py` does not read the field, and nothing judges its value in a prediction or dataset-record.
- **Loose match of `unresolved_inputs` (WP-0 review, finding 5).** `_listed` in `contracts/validate.py` accepts the bare key as a word in any entry. With keys such as `test` or `sample`, an unlisted missing marker can count as listed. A stricter match needs its own check against existing artifacts.
- **Pointer in hep-detector (WP-B review, B-10).** `skills/hep-detector/references/nuclear-interactions-in-detector-material.md` line 7 points to "Nuclei and isotopes" of `correction-chain.md`; the survival text is now under "Survival in the material".

- **Not from this task: `tests/adapters/test_g4sim_digi_fuzz.py` fails on macOS for one random seed.** Scheduled `platforms` run on `main` at `a696bad3b` (2026-12-24, attempt 2), fuzz seed 3417218870, a job with `sensor.gate_ns` = 2**53: charges near 4.5e14 differ between C++ and Python by a relative 1e-7. The same seed passes on Linux. The size of the difference is that of another Poisson draw at a very large mean, so a platform difference of the mathematical library in the sampler is suspected, not shown. The test takes a random seed in every run, so the failure is occasional.
