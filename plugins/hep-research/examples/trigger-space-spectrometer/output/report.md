# Trigger of a space spectrometer: results

**SYNTHETIC and ILLUSTRATIVE: invented spectrometer, orbit and particles; describes no experiment.** Written by `run.py`.

| Orbit bin | Charge-one rate (Hz) | Input rate, samples (Hz) | Input rate, model (Hz) | Live fraction, model | `charge_one` efficiency, truth | `charge_one` efficiency from `unbiased` |
|---|---|---|---|---|---|---|
| cutoff_01 | 29336 | 7971 +- 280 | 8227 | 0.288 | 0.7209 | 0.7208 |
| cutoff_02 | 26844 | 7112 +- 253 | 7590 | 0.305 | 0.7297 | 0.7308 |
| cutoff_03 | 20481 | 6165 +- 206 | 5928 | 0.360 | 0.7547 | 0.7543 |
| cutoff_04 | 9921 | 2933 +- 98 | 3061 | 0.521 | 0.8108 | 0.8111 |
| cutoff_05 | 3519 | 1102 +- 36 | 1143 | 0.745 | 0.8673 | 0.8682 |
| cutoff_06 | 1346 | 456 +- 14 | 450 | 0.881 | 0.9012 | 0.9012 |
| cutoff_07 | 641 | 224 +- 7 | 228 | 0.936 | 0.9189 | 0.9237 |
| cutoff_08 | 352 | 127 +- 4 | 127 | 0.963 | 0.9292 | 0.9340 |
| cutoff_09 | 214 | 76 +- 2 | 77 | 0.977 | 0.9358 | 0.9398 |
| cutoff_10 | 139 | 50 +- 2 | 50 | 0.985 | 0.9404 | 0.9470 |

The efficiencies above are those of the path `charge_one`, from simulated reference data of a quarter of a day. Those of the path `negative`, which the design optimizes, come from the whole mission, in one bin for each prescale column:

| Prescale column | Probes | `negative` efficiency, truth | `negative` efficiency from `unbiased` |
|---|---|---|---|
| low_cutoff | 633 | 0.7374 | 0.7283 |
| middle_cutoff | 1174 | 0.8702 | 0.8671 |
| high_cutoff | 708 | 0.9312 | 0.9407 |

| Objective | Threshold | Planes | Offline cut | Binned yield, evaluation events | Below the binned point |
|---|---|---|---|---|---|
| binned | 1.25 | 3 | 1.75 | 330681 | - |
| efficiency_only | 0.0 | 3 | 0.5 | 281267 | 14.9 %, 52.6 paired sigma |
| mean_rate | 2.5 | 3 | 3.0 | 309781 | 6.3 %, 6.3 paired sigma |

The budgets exclude no candidate: all 20 candidates with the offline cut on the plateau meet every constraint. The largest expected input rate is 23021 Hz, and 32000 Hz are allowed.

Optimism of the binned search: -2173 +- 4155 events.

| Variation | Must hold | Largest rate (Hz) | Lowest live fraction | Budgets | Yield / nominal | Passed |
|---|---|---|---|---|---|---|
| rate_up_20_percent | True | 9566 | 0.258 | hold | 0.975 | True |
| online_score_shift_up | True | 8555 | 0.280 | hold | 0.990 | True |
| online_score_shift_down | True | 7428 | 0.310 | hold | 1.009 | True |
| veto_noise | True | 7772 | 0.300 | hold | 0.955 | True |
| dead_plane | False | 7283 | 0.314 | hold | 0.926 | True |

| 3 of 4 planes | Validity variable | Independent planes (Hz) | Expected (Hz) | Observed (Hz) | From delayed planes (Hz) | Pair excess |
|---|---|---|---|---|---|---|
| inside_validity | 0.00097 | 0.0017 | 0.067 | 0.0667 +- 0.015 | 0.07 +- 0.017 | 132 sigma |
| outside_validity | 0.036 | 86.8 | 561 | 546 +- 12 | 558 +- 16 | 160 sigma |

Bias check of the negative path, on negative particles: 0.0170 +- 0.0114.

Bias check of the charge-one path, unbiased path minus calorimeter path: -0.0012 +- 0.0017. With an injected correlation between the unbiased path and the orbit position: -0.0124 +- 0.0017.

| Criterion | Passed |
|---|---|
| bias check passes without and fails with the correlation | True |
| bias checks of the negative and the high-charge path pass | True |
| both other points are at least 3 paired sigma worse | True |
| chosen design is the best one of the generating model | True |
| delayed planes give the observed accidentals within 4 sigma | True |
| every budget holds in every orbit bin | True |
| every variation passes | True |
| live fractions are not below those of the sizing | True |
| rates agree with the generating model within 4 sigma | True |
| the efficiency alone chooses another point | True |
| the live fraction at the mean rate chooses another point | True |
| the pair test finds dependent planes | True |
| within a bin the spread of the rate changes the yield by less than 0.1 of its uncertainty | True |
