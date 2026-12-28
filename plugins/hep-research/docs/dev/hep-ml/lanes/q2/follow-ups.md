# Follow-ups of lane Q2

- **Row S2 of the card (`biased` after a Platt map from calibrated input, at most 10% in each case) is not met**: condition judged wrong by the reviewer (Section 3.8, step 4). 16 of 168 cases exceed it (separation 2 to 4, prior 1e-2 or below), at about 15% to 85%. Evidence of the reviewer, 27 cases with 200 toys each: the error of these maps from integrals over the densities is real, and the outcome `biased` is right. The outcome stays; the row is not edited.
- S2b had too few toys in 88 of 177 cases, most at separation 4 or more: how often a correct map is called biased there is not shown (stated on the page).
- For a temperature the count of terms in the fit sample does not tell right from wrong maps (`studies/fit_sample_terms.py`): below 25 terms the odds were right within 5% at separations 3 and 4 with prior 1e-3, and wrong by a factor of 3 at separation 6 with prior 1e-2. The run warns with "may not". A test that separates them would need the uncertainty of the temperature and its effect on the odds.
- `inference.py` does not yet pass on the warnings of a calibration (JN-3).
