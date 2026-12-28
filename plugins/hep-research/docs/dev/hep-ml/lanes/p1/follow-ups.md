# Open points of lane P1

## For JN-5
- Every number of P2 on the page is in `numbers-used.json` with its row, from commit `3c28f0329f9862dcfad618db6ece42a34261abb2`; no place is
  left open. If P2 changes once more, repeat `studies/check_records.py <plugin root> <sources> 6cb09cb14 --pulse-commit <commit>`.
- The page names options and entries of `waveform_regressor.py`. On the branch of P1 alone that asset is a stub, so P1 is merged with P2 or
  after it.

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
