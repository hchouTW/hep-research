# Numbers of `waveform_regressor.py` for the page `detector-signal-ml.md` (join JN-5)

All pulses are synthetic. Pulse: CR-(RC)^4, peaking time 1.8 sampling periods, 10 samples from 3 periods before the peak. Amplitudes in units of
the noise per sample, flat from 0 to 20. sigma_F: standard deviation of the optimal filter. Each number: mean over 5 training seeds,
standard deviation over the seeds in brackets, 40,000 test pulses per seed, convolutional network. The dense network agrees unless said.
Source: `studies/study-result.json` (seeds 1 to 5); `studies/repetition-result.json` (seeds 6 to 10) agrees within the scatter, except where said. Repeat with `waveform_regressor.py --example NAME --seed N --out-dir OUT`.

## Shrinkage (example `single-pulse`, noise correlation 0.5 per sample, sigma_F = 0.95)

Last bin of width sigma_F at the upper edge of the training range, in units of sigma_F:

| Estimator | Bias | Spread of estimate - truth |
| --- | --- | --- |
| Optimal filter | 0.00 (0.03) | 1.00 (0.01) |
| Network | -0.64 (0.02) | 0.56 (0.01) |
| Posterior mean (ideal, flat spectrum) | -0.64 (0.01) | 0.55 (0.01) |

- The lower edge is the mirror image: bias +0.64 (0.02), spread 0.56 (0.01).
- At least 3 sigma_F inside the range, and corrected for the slope of the response, network and filter have the same resolution: ratio
  1.000 (0.001). The information bound allows no value below 1.
- The bias at the edge does not show in the pull of the whole sample: width 1.00 (0.00), 68% within one sigma.
- With 60,000 training pulses instead of 200,000, the edge spread of the dense network was up to 0.14 sigma_F above the ideal, while
  the resolution inside the range did not change: the edges need the most pulses.

## Noise (example `noise`: trained on white noise, tested on noise with correlation 0.7 per sample)

| Test noise | sigma_F with the right covariance | Filter with white-noise weights | Network: resolution / sigma_F | Network: pull width |
| --- | --- | --- | --- | --- |
| White, as in training | 0.793 | 0.793 | 1.000 (0.001) | 1.00 (0.00) |
| Correlated | 0.825 | 1.232 | 1.50 (0.03) | 1.54 (0.01) |

- The network behaves like the filter with stale weights (ratio 1.01 (0.02)). It loses 50% in resolution, and its sigma is too small by a third.
- Trained on the correlated noise, it reaches the matched filter again: ratio 1.000 (0.001), pull width 1.00 (0.00).
- The check of the training domain does not find this: 1.8% (0.4%) of the pulses are flagged, against about 1% by construction.

## Useful case (example `two-pulses`, white noise): RMS error of the first amplitude against the delay of the second pulse

Second pulse with amplitude flat from 0 to 20 and delay flat from 0 to 6 periods. The template fit has free amplitudes and delay, bounded to the
same ranges.

| Delay (periods) | Network | Template fit | Network, second amplitude > 5 sigma_F | Template fit, same pulses |
| --- | --- | --- | --- | --- |
| 0-1 | 3.32 (0.04) | 4.38 (0.04) | 3.60 (0.06) | 4.48 (0.05) |
| 1-2 | 1.41 (0.01) | 1.74 (0.05) | 1.32 (0.02) | 1.41 (0.02) |
| 2-3 | 0.94 (0.01) | 1.25 (0.04) | 0.82 (0.01) | 0.83 (0.00) |
| 3-4 | 0.87 (0.01) | 1.16 (0.11) | 0.77 (0.01) | 0.78 (0.01) |
| 4-5 | 0.87 (0.02) | 1.16 (0.07) | 0.77 (0.01) | 0.78 (0.01) |
| 5-6 | 0.90 (0.01) | 1.19 (0.06) | 0.77 (0.01) | 0.78 (0.01) |

- The network wins below about 2 periods, partly because it knows the spectrum of training: its error there includes the shrinkage.
- At large delay the fit loses only where the second pulse is weak: with nothing to fix the delay, the best-fitting delay is often a wrong
  one near the first pulse. With a clear second pulse both agree within 1 to 2%.
- These are RMS errors under the spectrum of training, not resolutions at equal bias.

## Saturation (example `saturation`, white noise, level 14)

- In training, with a flag per sample as input: pull width 1.00 (0.00) for saturated and for other pulses. RMS error of saturated pulses 1.05 (0.00),
  against 1.29 (0.01) for the filter on the unsaturated samples. Part of the gain is information that this filter does not use: that the cut samples
  were above the level, and the end of the spectrum.
- Not in training (level 12): saturated pulses have the bias -2.5 (0.0) and the pull width 2.1 (0.0), dense 2.0 (0.0). All are flagged when the level is given.

## Channels (example `channels`, 16 channels in training, gain spread 5%, shape spread 10%, amplitudes 0 to 50)

| | Channels of training | 200 other channels |
| --- | --- | --- |
| RMS error, network | 1.43 (0.17) | 1.98 (0.28) |
| RMS error, filter with the nominal shape | 1.82 (0.27) | 2.08 (0.11) |
| RMS error, filter with the constants of each channel | 0.95 (0.01) | 0.96 (0.01) |
| Pulls within one sigma, network (68% wanted) | 68% | 58% (2%) |
| Pull width, network | 1.00 (0.01) | 1.43 (0.13); dense network 1.78 (0.59) |

- On mixed channels the network looks much better than the nominal filter; on channels it has not seen, the advantage is within the scatter over the
  seeds (with seeds 6 to 10: 2.08 (0.31) against 2.04 (0.11), so none), and its sigma is too small.
- The width of the pull is not a stable number here. With seed 6 it was 341 (convolutional) and 543 (dense): for some pulses of extreme channels the
  network gave a sigma of about 0.001 with an error of about 20. The largest pulls were all flagged as outside the training domain; without the
  flagged pulses the width was 1.6 and 1.8. Outside the domain a predicted sigma can be wrong by any factor, so use the flag and quote the coverage.
- A filter calibrated per channel beats both. The uncertainty comes from the number of channels: 0.11 (16 channels) and 0.09 (200), not from the pulses.
