# Streaming reduction: synthetic worked example

SYNTHETIC: every number is invented and represents no experiment. Written by run.py.

Unreduced slices: one in 396 (fraction 0.00253), for a width of at most 0.015 per energy bin.

Chosen design: online energy >= 1.65 GeV, stored content 'regional'. Share of the signal clusters kept and identified: 0.5902 +- 0.0018 on the evaluation sample.
Optimism (optimization minus evaluation sample): 0.0038 +- 0.0025.
Flatness, figure of the neighbours relative to the chosen design: threshold_gev 1.6: 1.033 (over the search budget), threshold_gev 1.7: 0.969.

## Budgets, with a headroom of 20%

Limits: 34 MB/s, 5000 slices/s, 0.2 fake bursts/s. The search left 30% free, as room for the variations.

| Condition | Must hold | MB/s low, mid, high | Slices/s at high | Fake bursts/s at high | Efficiency | Holds |
|---|---|---|---|---|---|---|
| nominal | yes | 18.3, 21.4, 23.1 | 2324 | 0.0022 | 0.686 | yes |
| online_scale_up | yes | 18.8, 22.2, 24.0 | 2466 | 0.0022 | 0.702 | yes |
| online_scale_down | yes | 17.8, 20.8, 22.2 | 2184 | 0.0022 | 0.672 | yes |
| background_up | yes | 18.5, 22.3, 23.0 | 2306 | 0.04 | 0.664 | yes |
| noise_up | yes | 18.5, 21.8, 23.5 | 2389 | 0.0022 | 0.688 | yes |
| background_surge | no | 20.3, 23.0, 21.9 | 2108 | 21 | 0.592 | NO |

Online energy, unreduced against simulated clusters: distance 0.0090, flagged from 0.0160. A scale shift of 2% gives 0.0153.

## Efficiency of the reduction

| Offline energy (GeV) | Truth | Unreduced slices | Injected waveforms |
|---|---|---|---|
| 1.5 to 1.66 | 0.046 | 0.045 [0.039, 0.052] | 0.057 [0.050, 0.064] |
| 1.66 to 1.83 | 0.145 | 0.150 [0.139, 0.161] | 0.160 [0.149, 0.171] |
| 1.83 to 2.03 | 0.343 | 0.326 [0.312, 0.340] | 0.348 [0.334, 0.363] |
| 2.03 to 2.26 | 0.615 | 0.602 [0.587, 0.616] | 0.604 [0.590, 0.619] |
| 2.26 to 2.53 | 0.847 | 0.851 [0.840, 0.862] | 0.858 [0.848, 0.869] |
| 2.53 to 2.87 | 0.956 | 0.955 [0.948, 0.961] | 0.960 [0.954, 0.966] |
| 2.87 to 3.3 | 0.979 | 0.975 [0.969, 0.979] | 0.969 [0.963, 0.974] |
| 3.3 to 3.9 | 0.980 | 0.968 [0.962, 0.973] | 0.981 [0.976, 0.985] |
| 3.9 to 4.95 | 0.980 | 0.979 [0.974, 0.983] | 0.984 [0.980, 0.988] |
| 4.95 to 10 | 0.980 | 0.986 [0.981, 0.989] | 0.977 [0.971, 0.981] |

Bias check, unreduced minus injected, whole population: -0.0062 +- 0.0039 (z = -1.59).

Threshold of the front end, by injection only: 0.064 at 0.3 GeV, 0.247 at 0.45 GeV, 0.510 at 0.6 GeV, 0.763 at 0.75 GeV, 0.926 at 0.9 GeV, 0.999 at 1.2 GeV, 1.000 at 1.5 GeV.

## Burst monitor

At least 70 hits in a sliding window of 20 us. Fake bursts per second at the highest intensity: 0.00217 +- 0.00006, from the measured hits, with the rate of the interactions taken as known; with independent hits at the same hit rate it would be 9.5e-13.
Control at 45 hits: 238 per second predicted, 229 +- 22 counted (95 % interval 186 to 272, from blocks of 1 ms; fake bursts come in clumps, and the variance is 2.1 times that of independent ones).
Bursts found: 0.884 at 60 hits, 1.000 at 80 hits, 1.000 at 100 hits.

## Checks

| Check | Result |
|---|---|
| unreduced fraction meets the target width in every bin | pass |
| every efficiency bin expects at least 10 passing and 10 failing clusters | pass |
| the chosen design is feasible on the evaluation sample | pass |
| every budget and target holds in the nominal conditions and in every variation that must hold | pass |
| the bias check does not flag the two references | pass |
| the rate of fake bursts counted in the stream agrees with the scan statistics | pass |
| the planted burst is found, and nothing without it | pass |
