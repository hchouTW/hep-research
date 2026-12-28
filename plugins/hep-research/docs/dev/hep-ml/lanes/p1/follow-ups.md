# Open points of lane P1

## For JN-5
- The page contains numbers of `lanes/p2/numbers-for-p1.md` at commit `1d023035d`; each is in `numbers-used.json` with its row. Repeat:
  `studies/check_records.py <plugin root> <sources> 6cb09cb14 --pulse-commit <final commit of P2>`.
- Three marked places (`<!-- numbers pending: ... -->`) wait for corrected results of P2: mixed next to held-out channels,
  saturation, two pulses and time against the template fit. The comments go when the numbers come.
- The coverage on channels not seen in training (57.6%, 57.0%, 14% to 90%) is from review 1 of P2, one training, seed 6. Replace it by
  the result of the asset when that reports coverage.
- The page names `waveform_regressor.py --example noise` and `--example single-pulse`. Until P2 is merged the asset is a stub, so P1
  must be merged with P2 or after it.

- `1.8% (0.4%)`, `-0.64 (0.02)`, `1.50 (0.03)` and "five seeds" are of the old file and change with the new one (review 1, m1).

## For the page uncertainty-and-calibration.md (text taken out here, it is general)
- "The Gaussian likelihood divides the gradient of the mean for each event by its predicted variance. Badly fitted regions then count less
  and less, and the mean can stay poor. Remedy of the authors: weight the loss of each event by sigma^(2 beta) without a gradient through
  this factor; beta = 0.5 was generally the best compromise in their tests, which hold no detector data (M. Seitzer et al., ICLR 2022,
  arXiv:2203.09168v2, secs. 3 and 4.1, read 2026-12-28)."

## Left out
- No statement on how much a network gains over a filter in recorded data: neither publication on waveforms has it.
- No statement on charge networks for nuclei from a publication: none was read. That paragraph is reasoning, without numbers.
- Efficiency of the pixel networks of 2017 (about 90% for two particles, 85% for three): simulation, not needed for the advice.
- arXiv:2609.22269 (overlapping pulses of silicon photomultipliers): no reference shown, dropped after review 1.
- arXiv:2205.03413 and arXiv:1602.01392 were downloaded, not read in full, and are not cited.
