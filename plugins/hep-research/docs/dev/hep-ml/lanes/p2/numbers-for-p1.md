# Numbers of `waveform_regressor.py` for the page `detector-signal-ml.md` (join JN-5)

**Changed after review round 1.** A changed number is followed by its old value: "0.67 (0.01) [was 0.68]". Numbers without a mark are unchanged as
printed. The section "Channels" is new as a whole, because the example changed. The section "Time" is new.

All pulses are synthetic. Pulse: CR-(RC)^4, peaking time 1.8 sampling periods, 10 samples from 3 periods before the peak. Amplitudes in units of
the noise per sample, flat from 0 to 20. sigma_F: standard deviation of the optimal filter. Each number: mean over 10 training seeds [was 5],
standard deviation over the seeds in brackets, 40,000 test pulses per seed, convolutional network. The dense network agrees unless said.
Source: `studies/study-result.json` (seeds 1 to 10); `studies/repetition-result.json` (seeds 11 to 15) agrees within the scatter. Repeat with `waveform_regressor.py --example NAME --seed N --out-dir OUT`; a seed gives the same digits only on
the same type of processor with the same library versions, so compare with the scatter.

## Shrinkage (example `single-pulse`, noise correlation 0.5 per sample, sigma_F = 0.95)

Last bin of width sigma_F at the upper edge of the training range, in units of sigma_F:

| Estimator | Bias | Spread of estimate - truth |
| --- | --- | --- |
| Optimal filter | 0.00 (0.02) [was (0.03)] | 1.00 (0.01) |
| Network | -0.65 (0.02) [was -0.64] | 0.56 (0.01) |
| Posterior mean (ideal, flat spectrum) | -0.64 (0.01) | 0.55 (0.01) |

- The lower edge is the mirror image: bias +0.64 (0.02), spread 0.57 (0.01) [was 0.56].
- At least 3 sigma_F inside the range, and corrected for the slope of the response, network and filter have the same resolution: ratio
  1.000 (0.001). The information bound allows no value below 1.
- The bias at the edge does not show in the pull of the whole sample: width 1.00 (0.00), 68% within one sigma.
- With 60,000 training pulses instead of 200,000, the edge spread of the dense network was up to 0.15 sigma_F above the ideal, while
  the resolution inside the range did not change: the edges need the most pulses.

## Noise (example `noise`: trained on white noise, tested on noise with correlation 0.7 per sample)

| Test noise | sigma_F with the right covariance | Filter with white-noise weights | Network: resolution / sigma_F | Network: pull width |
| --- | --- | --- | --- | --- |
| White, as in training | 0.793 | 0.793 | 1.000 (0.001) | 1.00 (0.00) |
| Correlated | 0.825 | 1.232 | 1.51 (0.02) [was 1.50 (0.03)] | 1.54 (0.01) |

- The network behaves like the filter with stale weights (ratio 1.01 (0.02)). It loses 50% in resolution, and its sigma is too small by a third.
- Trained on the correlated noise, it reaches the matched filter again: ratio 1.000 (0.001), pull width 1.00 (0.00).
- The check of the training domain does not find this: 1.9% (0.4%) [was 1.8%] of the pulses are flagged, against about 1% by construction. The
  coverage does, and the example prints a warning.

## Time (new; amplitudes 5 to 20, start of the pulse free within half a period, white noise): the reference must be converged

| Noise per sample | RMS error of the time, network | Template fit | Resolution, network / fit |
| --- | --- | --- | --- |
| 0.1 | 0.0096 (0.0001) | 0.0094 (0.0000) | 1.006 (0.002) |
| 0.03 | 0.0030 (0.0000) | 0.0028 (0.0000) | 1.020 (0.004) |

- The fit reaches the information bound, and the network comes within 1 to 2% of it.
- The first version of the example took the best point of a scan with steps of 1/60 period and did not refine it. At noise 0.03 this fit had an RMS error
  of 0.0056, and the network seemed to be better by a factor of 2. A fit on a grid needs a refinement and a check with half the step. The
  example now does both, and refuses the comparison when an RMS error moves by more than a third of its statistical error.

## Useful case (example `two-pulses`, white noise): RMS error of the first amplitude against the delay of the second pulse

Second pulse with amplitude flat from 0 to 20 and delay flat from 0 to 6 periods. The template fit has free amplitudes and delay, bounded to the
same ranges, and is converged: half the step changes no RMS error in this table by more than 0.001%.

| Delay (periods) | Network | Template fit | Network, second amplitude > 5 sigma_F | Template fit, same pulses |
| --- | --- | --- | --- | --- |
| 0-1 | 3.30 (0.06) [was 3.32] | 4.93 (0.06) [was 4.38] | 3.59 (0.05) [was 3.60] | 4.90 (0.06) [was 4.48] |
| 1-2 | 1.41 (0.01) | 1.83 (0.07) [was 1.74] | 1.32 (0.02) | 1.39 (0.02) [was 1.41] |
| 2-3 | 0.94 (0.01) | 1.29 (0.07) [was 1.25] | 0.81 (0.01) [was 0.82] | 0.83 (0.01) |
| 3-4 | 0.87 (0.01) | 1.21 (0.06) [was 1.16] | 0.77 (0.01) | 0.78 (0.01) |
| 4-5 | 0.87 (0.01) | 1.20 (0.11) [was 1.16] | 0.77 (0.01) | 0.78 (0.01) |
| 5-6 | 0.90 (0.01) | 1.26 (0.08) [was 1.19] | 0.77 (0.01) | 0.78 (0.01) |

- The network wins below about 2 periods, partly because it knows the spectrum of training: its error there includes the shrinkage.
- At large delay the fit loses only where the second pulse is weak: with nothing to fix the delay, the best-fitting delay is often a wrong
  one near the first pulse. With a clear second pulse both agree within 1 to 2%.
- These are RMS errors under the spectrum of training, not resolutions at equal bias.
- The coverage of this example is 69% to 70%, not 68.3%, because the errors are not Gaussian (the exact posterior, computed by the reviewer, has 69.6% +- 0.4%), so
  the example can give a warning on the coverage without a fault of sigma.

## Saturation (example `saturation`, white noise, level 14)

- In training, with a flag per sample as input: pull width 1.00 (0.01) [was (0.00)] for saturated and 1.00 (0.00) for other pulses. RMS error of
  saturated pulses 1.05 (0.01) [was (0.00)], against 1.30 (0.01) [was 1.29] for the filter on the unsaturated samples. Part of the gain is information
  that this filter does not use: that the cut samples were above the level, and the end of the spectrum.
- Not in training (level 12): saturated pulses have the bias -2.5 (0.0) and the pull width 2.1 (0.0), dense 2.0 (0.0). All are flagged when the
  level is given.

## Channels (new as a whole; example `channels`, 16 channels in training, gain spread 5%, shape spread 10%, amplitudes 0 to 50)

The validation channels are held out too, so the training stops after 1 to 17 epochs [was: validation on the channels of training].

| | Channels of training | 200 other channels |
| --- | --- | --- |
| RMS error, network | 1.58 (0.17) [was 1.43] | 1.85 (0.11), dense 1.89 (0.13) [was 1.98 (0.28)] |
| RMS error, filter with the nominal shape (not optimal here) | 2.23 (0.27) [was 1.82] | 2.11 (0.06) [was 2.08 (0.11)] |
| RMS error, filter with the constants of each channel | 0.96 (0.01) [was 0.95] | 0.96 (0.00) |
| Pulls within one sigma, network (68% wanted) | 68% (3%), dense 67% (2%) | 62% (4%), dense 59% (3%) [was 58%] |
| the same without the pulses flagged as outside the training domain | 68% (3%), dense 67% (2%) | 62% (4%), dense 60% (3%) [new] |
| Half the distance between the 16% and 84% quantiles of the pull | 0.98 (0.06), dense 1.02 (0.04) | 1.12 (0.12), dense 1.20 (0.08) [new] |

- On channels it has not seen, sigma is too small. **The flag for pulses outside the training domain does not repair this.** It removes extreme
  pulls, but the coverage without the flagged pulses is the same within 1%. Only a sample of other channels shows the true coverage.
- Quote the coverage or the quantile width. The standard deviation of the pull is driven by a few pulses and does not repeat between machines: before
  sigma had a lower limit, one seed gave 341 on one machine and 5.9 on another, with coverages of 56% and 57%.
- The network is better than the filter with the nominal shape, also on other channels: by 0.26 (0.12)
  in RMS error, dense 0.22 (0.14). A filter calibrated per channel beats both by a factor of 2. A ratio below 1 to the nominal filter is no violation of the information bound, because that filter is not optimal here.
- **Uncertainty.** The choice of the 200 test channels gives 0.06 (dense 0.08). The choice of the 16 training channels comes on top and shows only
  over repeated trainings: the RMS error on other channels scatters by 0.11 (dense 0.13) between seeds. With validation on the channels of training this
  scatter was about 0.3 (other channels were drawn then), probably because the network learned the 16 channels by heart. [was: 0.09 from the number of channels]
- The coverage on other channels ranged from 55% to 73% over 30 trainings.
- In 2 of 30 trainings the 200 other channels gave the smaller RMS error, for example 1.71 against 1.88, because the 16 channels of training were
  far from the nominal shape: the nominal filter had 2.48 there and 2.08 on the others.
