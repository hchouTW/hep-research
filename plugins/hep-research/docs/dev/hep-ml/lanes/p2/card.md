# Regress pulse parameters from sampled waveforms with a predicted uncertainty (lane P2)

## Background
hep-detector hands waveform reconstruction to hep-ml, and hep-ml has no example of it. Users who train such a regression go wrong in known places: the network is compared with a weaker filter than the detector has, its smaller spread near the edges of the training range is taken for a better resolution, its error estimate is never checked, and saturated pulses get a number that looks like any other. `assets/waveform_regressor.py` is a stub.

## Objective
One asset trains a small convolutional or dense network on synthetic pulses through the trainer modules, predicts value and uncertainty, and compares both with the classical estimator under equal conditions, on test pulses that training never saw.

## Scope

### In Scope
- Files owned and changed: `skills/hep-ml/assets/waveform_regressor.py`, `tests/skills/hep_ml/test_waveform_regressor.py`; regenerated inventories if a gate asks for them.
- WP-P item 5 and the rows "Optimal case", "Shrinkage", "Reference", "Useful case", "Noise", "Uncertainty" and "Channels".
- Interface used: I7, version 4. Interface provided: none.
- `numbers-for-p1.md`: the numbers that lane P1 copies into its page in JN-5.

### Out of Scope
- The page `detector-signal-ml.md` (P1), the trainer modules (D1), serving through `inference.py` (D2).
- Constants of any detector; claims about real pulses.

## Repository Context
- `training_models.register_model`, `build_model`; `training_loop.fit`, `batch_loader`, `predict`, `save_checkpoint`, `load_model`; `training_data.apply_preprocessing`, `domain_record`.
- Reference: `skills/hep-detector/scripts/frontend_response.py optimal-filter` (standard library, amplitudes in units of the noise per sample).
- `core/status.py` for run statuses and exit codes.

## Technical Approach
1. Generator (NumPy): pulse shape (CR-(RC)^n or a table), noise by correlation, autocorrelation or covariance matrix, amplitude range, time jitter, second pulse, saturation level, channels with their own gain and shape. Every choice is an input with a recorded default.
2. Classical side: optimal filter with the covariance of the sample under test, on unsaturated samples only; template fit with free time or second pulse, bounded to the same ranges that the network was trained on; for one pulse and a flat spectrum also the posterior mean, the smallest mean squared error any estimator can have.
3. Network: mean and log sigma per target, Gaussian negative log-likelihood, trained with `fit`; saturation flags are inputs.
4. Report on independent samples, in bins of truth: bias, spread, slope of the response, resolution corrected for the slope, the ratio to the reference on the same pulses with its error, pull and coverage. Saturated and out-of-domain pulses are flagged and reported apart.
5. Test samples may differ from training in named parts (noise, channels), which gives the "Noise" and "Channels" rows.

## Deliverables
- The asset, its test module, a study over five seeds with its result, `numbers-for-p1.md`, CHANGELOG text, `state.yaml`.

## Acceptance Criteria
All tolerances are fixed here, before the first run. sigma_F is the standard deviation of the optimal filter. SE is the statistical error from the test sample.

| Id | Check | Expected value and tolerance | Kind |
| --- | --- | --- | --- |
| W1 | Weights and variance of the built-in filter against `frontend_response.py optimal-filter`, correlated and measured noise, several shapes | 1e-9 relative | independent implementation |
| W2 | Generator: sample covariance of the noise, 200,000 pulses, each element | 5 SE; pulse shape 1e-12; clipping exact | analytic |
| W3 | Template fit: free time and two pulses against a bounded SciPy minimization | chi-square not above SciPy's by more than what one half grid step costs (0.05 in the test) | third party |
| W4 | Corrected resolution of a linearly shrunk filter equals that of the filter; quoted error of the ratio against the scatter over toys | 1e-9; 25% | analytic, toys |
| W5 | Optimal case, both networks, bins at least 3 sigma_F inside the range | ratio to the filter at most 1.10, and not below 1 - 3 SE (information bound). Single bins: not below 1 - 4 SE | theorem |
| W6 | Shrinkage: last bin of width sigma_F at the upper edge | bias and spread each within 0.10 sigma_F of the ideal estimator, computed in the test with a truncated normal; spread below 0.8 sigma_F together with an absolute bias above 0.3 sigma_F | analytic |
| W7 | Mean squared error over the training spectrum against the posterior mean | not smaller by more than 3 SE (paired) | theorem |
| W8 | Pull width on the training domain, both networks, at least 20,000 pulses | 1 within 0.1; coverage of one sigma 0.683 within 0.05 | definition |
| W9 | Saturation: flags; pull width of saturated and of unsaturated pulses apart, saturated pulses in training | flags exact; each width 1 within 0.1 | behavioral |
| W10 | Network trained without saturated pulses, used on saturated ones | all of them flagged; the pull width is above 1.5, which shows that the flag is needed | control |
| W11 | Two pulses with free delay: network and template fit in bins of the delay | reported, whichever wins; neither has a smaller mean squared error than the posterior mean from numerical integration in the test, by more than 3 SE; network at most 1.25 times its RMS | numerical integration |
| W12 | Trained on white noise, tested on correlated noise (0.7 per sample) | resolution within 10% of the filter with white-noise weights, whose variance w^T R w is analytic; worse than the matched filter by more than 3 SE; pull width further from 1 than on white noise | analytic |
| W13 | Held-out channels next to the channels of training | both in the report, no channel in common, RMS error larger for the held-out ones | behavioral |
| W14 | Checkpoint | `metadata_problems` empty; `load_model` gives the same output | behavioral |
| W15 | Loss against `scipy.stats.norm.logpdf`; weights | 1e-6 relative | third party |
| W16 | Bad configuration, occupied folder: exit 2; PyTorch missing: exit 3, nothing written; no traceback; two runs with one seed give the same report | exact | behavioral |

- Study: W5 to W13 for five training seeds (1 to 5) and both networks; the numbers in the page are means over the seeds with their standard deviation. A single seed that misses a tolerance is reported as a failure of the row.
- Broken variants that must be caught: variance formula with the inverse of the wrong matrix; truth leaking into a sample; no response correction; log sigma read as log variance; saturation flag with the clipped value missed; filter always with training noise; seed of the test sample equal to that of training; channels of the held-out sample equal to those of training.
- Gates G1 to G9 and ACC; G3 torch. The test module is run once against the present head of lane D1.
- Core-hours: 15 for the lane, gate jobs included.
- At most three fix rounds; then stop and report.

### Rows added after review round 1
Fixed before any run of the changed code. W1 to W16 stay as they are.

Tolerance T for the numerical error of the reference: a third of the statistical error (SE) of the RMS error in question. It then adds at most 6% to that error in quadrature. For Gaussian errors SE / RMS = 1 / sqrt(2 n), so T is 0.12% for 40,000 pulses.

| Id | Check | Expected value and tolerance | Kind |
| --- | --- | --- | --- |
| W17 | Convergence of the template fit: RMS error of the time (one pulse, free time) and of the first amplitude (two pulses, all and per bin of the delay), default step against half the step; largest amplitude over noise 20 (default), 60, 200 and 600 | change at most T | convergence |
| W18 | Time of the default fit against a bounded SciPy minimization, amplitude over noise 200 and 600 | RMS error equal within T of the sample; chi-square not above SciPy's by more than 0.001, which is 0.03 sigma of the time | third party |
| W19 | Network against the converged fit for the time, amplitudes 5 to 20, noise 0.1 and 0.03, bins at least 3 sigma inside | combined ratio not below 1 - 3 SE (information bound), at most 1.25 | theorem |
| W20 | A comparison with a fit that is not converged | refused before the training, exit 2, the message names `fit_grid` | behavioral |
| W21 | Pull, coverage with its uncertainty, and the width between the 16% and 84% quantiles, for pulses inside and outside the training domain apart. Warning where the coverage differs from 0.683 by more than 3 of its uncertainties and by more than 0.02 (a posterior that is not Gaussian need not give 0.683) | warning for held-out channels, for correlated noise after white training and for saturated pulses not in training; none on the samples like training; ten of ten trainings | behavioral |
| W22 | Lower limit of sigma | on the samples like training the coverage changes by at most 0.002 and the width by at most 0.01 | control |
| W23 | Channels of training, validation and held-out sample | none in common; a sample that takes channels of training says how many | behavioral |
| W24 | Seed, threads, sizes and values out of range; a checkpoint that cannot be written | JSON with a status, exit 2 or 1, no traceback | behavioral |

- The uncertainty for held-out channels from the choice of the training channels: standard deviation over the ten seeds, reported.
- Core-hours: 25 for the lane.

### Rows added after review round 2
Fixed before any run of the changed code. All earlier rows stay as they are.

When the delay of a second pulse is undetermined: with fitted amplitude A, unit pulse h at the fitted time and h' its derivative with respect to the time, the samples fix the delay to 1 / (A sqrt(h'^T R^-1 h')) at best, even if all else is known. A delay that is flat over a range of width D has the standard deviation D / sqrt(12) without any measurement. Where the first number is not below the second, the pulse says nothing about its delay, so the limit is A = sqrt(12) / (D sqrt(h'^T R^-1 h')). Amplitude 0 is always below it. Only unsaturated samples count.

| Id | Check | Expected value and tolerance | Kind |
| --- | --- | --- | --- |
| W25 | Two pulses, targets amplitude, second_amplitude and second_delay, probability 1 and 0.5, default scan, 20 seeds of 8,000 pulses each | no refusal; with fit_grid 3 a refusal for every seed | behavioral |
| W26 | Errors of second_delay | pulses with an undetermined delay in none of them, neither for the fit nor for the network; number and share in the report; the limit equals the formula with a numerical derivative within 1e-3 | analytic |
| W27 | Test sample with the set of training and another spread | no channel counts as seen, warning; same constants: all seen | behavioral |

- Core-hours: 32 for the lane.

### Rows added after review round 3
Fixed before any run of the changed code. An absent second pulse has no delay, so the target second_delay needs probability 1. The parts of W25 and W26 with probability below 1
and this target are replaced by W28; at commit 45210a10c they passed as written. The rows themselves stay as they are.

| Id | Check | Expected value and tolerance | Kind |
| --- | --- | --- | --- |
| W28 | Target second_delay with a probability below 1, in training or in a test sample | exit 2 before training, the message names the reason and both ways out; probability 1, and the targets amplitude and second_amplitude at probability 0.5: accepted | behavioral |
| W29 | Fit not converged in a second-pulse target, with saturated samples | the message says that a finer scan may not help and to use the target amplitude only; without saturation: raise fit_grid | behavioral |

- Core-hours: 38 for the lane. No study is repeated.

## Validation
- The test module on the login node or as a job; G1, lane-level G2 and G3 as jobs; the study as an array of 10 tasks at the commit under test.

## Open Questions
- None that blocks.

## References
- Task file: WP-P, WP-D, Sections 3.5, 3.6, 4.2; `interfaces.md` I7; `skills/hep-detector/references/front-end-waveform-processing.md`.
