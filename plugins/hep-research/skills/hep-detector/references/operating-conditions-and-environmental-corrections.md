# Operating Conditions and Environmental Corrections

The response of a detector follows its surroundings: temperature, pressure, gas density, supply voltage, magnetic field,
particle rate. This page covers how to measure such a dependence, with the lag between sensor and device, how to correct
for it, how alignment follows deformation, and what to do with periods of high rate or background. It does not repeat the
neighbouring topics: calibration constants with intervals of validity and stability tests
([calibration and alignment](calibration-and-alignment.md)), gas gain ([signal formation](signal-formation-and-readout.md)),
calibration in place ([in-situ calibration](in-situ-calibration-methods.md)), alignment methods
([in-situ alignment](in-situ-alignment-and-momentum-scale.md)), and dead time ([dead time and live
time](triggers-luminosity-pileup.md)). Changes of the trigger efficiency are covered by hep-measurement ([analysis
design](../../hep-measurement/references/analysis-design.md)).

`X` is the environmental variable as read by the sensor, `y` the response. Environment codes: COL collider; FXT fixed target
and test beam; SPC space and balloon; UGD underground, neutrino and rare-event; GND ground-based arrays; NUC nuclear and
low-energy.

## Relations

| # | Relation | Status and validity | Source |
|---|---|---|---|
| O1 | `y(t) = a + b [X_lag(t) - X_ref] + c (t - t_ref)`; corrected response `y - b [X_lag - X_ref]` | linear response, inside the validity range of the measurement | standard |
| O2 | pure delay: `X_lag(t) = X(t - d)`; first-order response: `X_lag(t) = int_0^inf X(t - s) exp(-s/tau)/tau ds` | the second for a device that exchanges heat, or gas, at a rate proportional to the difference | standard |
| O3 | first-order response to a sine of angular frequency `w`: amplitude smaller by `1/sqrt(1 + w^2 tau^2)`, late by `arctan(w tau)/w`; a fit without the lag gives `b/(1 + w^2 tau^2)` | exact, after the start has died out | derived here |
| O4 | linear ramp `X = r t`: a lag `d` or `tau` changes `y` by the constant `-b r d` | exact; the lag is not identifiable, because `a` absorbs it | derived here |
| O5 | drift `c t` left out of the fit: bias of `b` is `c cov(X, t)/var(X)` | exact for equal weights | derived here |
| O6 | noise of variance `s^2` in the readings: `b` is smaller by `var(X)/(var(X) + s^2)` | large samples, no lag | standard |
| O7 | residuals with autocorrelation `r` from one point to the next (first-order autoregressive): the variance of `b` is larger by `(1 + r)/(1 - r)` | long series, `X` changing slowly | standard |
| O8 | one shift per interval `T`, from tracks at rate `R` with residual width `s`, while the module moves at speed `v`: `sigma^2 = s^2/(R T) + v^2 T^2/12`, smallest at `T^3 = 6 s^2/(R v^2)` | steady motion, independent tracks, no other degree of freedom | derived here |
| O9 | events of bad periods removed, exposure kept: the rate comes out multiplied by the kept fraction of the exposure | exact for a constant rate | derived here |
| O10 | cycle of period `P` read every `h`, readings joined by straight lines: the variable is flattened, and `b` is multiplied by `3 sinc^2(h/P)/(2 + cos(2 pi h/P))`, about `1 + (pi h/P)^2/3`, with `sinc(x) = sin(pi x)/(pi x)` | sine, evenly spaced readings, `h` below `P/2` | derived here |

<!-- example: synthetic numbers -->
O3: a daily cycle and `tau = 3 h` give `w tau = 0.79`: the response is late by 2.5 h, and a fit without the lag finds 62 % of
the coefficient. O8: `s = 50 um`, 10 tracks per minute and `v = 0.05 um` per minute give intervals of 84 minutes and
2.1 um; with 20 minutes it would be 3.5 um. O10: a daily cycle read every 3 h gives a coefficient 5 % too large, every 6 h 22 %.
<!-- /example -->

## Measuring a dependence

1. **Measure the coefficient for the device, not for the material.** It contains the sensor, its supply and its
   electronics, and it differs between channels. Give it with its uncertainty and its validity range: the values of
   `X_lag`, of the bias and of the rate for which it was measured. Common cases:

| Response | Follows | Note |
|---|---|---|
| gain of a photosensor | temperature, bias voltage | for a silicon photomultiplier the voltage above breakdown counts, and breakdown moves with temperature |
| light yield of a scintillator | temperature | sign and size depend on the material; the electronics adds its own part |
| pedestal and noise | temperature, rate | take from empty events of the same period |
| timing offset | temperature of cables and electronics | a common shift cancels in differences, that of one channel does not |
| gas gain, drift velocity | gas density `P/T`, composition | gain: [signal formation](signal-formation-and-readout.md); measure `P` and `T` at the gas volume |
| magnetic field | current, temperature of a permanent magnet | the momentum scale follows |

2. **Choose the lag model from the physics, before the fit.** A `lag` arises when the sensor is not where the device is. A
   pure delay fits transport (gas or coolant in a pipe). A `first-order` response fits a mass that warms through a
   thermal resistance; `tau` is heat capacity times resistance. If the device lags the sensor, fold the readings by O2. In the
   reverse case, a slow sensor on a fast device, the true variable would have to be unfolded from the readings, which
   amplifies their noise: do not; place a faster sensor, or use only periods of slow change.
3. **Check that the lag is `identifiable`.** The variable must change on time scales comparable to the lag. A ramp does not show
   it (O4), nor does a cycle much longer than the lag. If the profile of chi-square against the lag is flat, take the lag from a
   dedicated test (a step of the heater) and state it as an input. The same holds for a weak dependence: without a significant one the
   lag has no meaning, and the best of many lags gives a coefficient away from zero by chance.
4. **Read the variable often** compared with its fastest change and with the lag (O10). Compare the result with that from half of the
   readings, thinned by time: readings in pairs hide their real distance. The same holds for the data to be corrected. Do not join readings across an outage: leave out the points whose lag window touches it. A cycle shorter than two
   reading intervals stays invisible.
5. **Look at the correlation with time.** Seasons, ageing and gas purity also change with time. If `X` and `t` are correlated, the
   coefficient is `confounded` with every other drift (O5): fit a time term, and report the correlation. The time term
   costs precision; a period in which `X` goes up and down again gives it back.
6. **Test the residuals.** An acceptable chi-square does not show that they are independent: a missing variable or a
   wrong lag leaves residuals that resemble their neighbours, and the interval is too short (O7). Look for steps with the
   tools of the calibration page: a step is a change of hardware or of settings, and needs a new era, not a new coefficient.
   Residuals against `X_lag` show whether the response is linear.
7. **Do not correct outside the validity range.** Flag these points; extend the measurement or exclude them.

When several time scales act, one coefficient each for the slow and the fast part is an alternative to a lag model: the
daily mean, and the deviation from it.

<!-- example: DAMPE, Pierre Auger Observatory -->
In the first year in orbit the signals of the DAMPE calorimeter changed by -1.162 % per degree C overall and by -0.47 to
-1.60 % per degree C from bar to bar; a change by about 8 degrees C meant about 9 % in the energy scale. The fit
used only 2 to 9 degrees C, because beyond it the calorimeter had not reached thermal equilibrium
(arXiv:1709.03735, pp. 1, 6). In a thermal vacuum test on the ground the mean was -1.322 % per degree C, electronics
included (arXiv:1604.08060, p. 4): the coefficient belongs to the conditions of its measurement. The Pierre Auger
Observatory fits its event rate with separate coefficients for the daily mean of the air density, -1.99 +- 0.04 per kg m^-3,
and for the deviation from it, -0.53 +- 0.05 per kg m^-3 (arXiv:0906.5497, pp. 14, 16). There it is mostly the
shower that changes, not the detector (p. 21).
<!-- /example -->

## Alignment that follows the conditions

Supports expand, cooling changes with the power of the electronics, magnets pull. Alignment then moves within minutes (power
switched on), days (sunlight, orbit) or seasons.

- **Choose the interval by two errors** (O8): too short, and the `tracks per interval` do not reach the target precision; too
  long, and the movement inside the interval remains. Count tracks per module after the selection, not events.
- **Free only what moves.** A few degrees of freedom of large structures need few tracks; the fine structure keeps the constants
  of a long period. This is what makes short intervals possible.
- **Watch the weak modes.** Deformations that leave the residuals unchanged can change from one interval to the next and
  shift the momentum scale. Constrain each interval to the long-period solution, and follow a resonance mass or a survey
  against time ([in-situ alignment](in-situ-alignment-and-momentum-scale.md)).
- **Test the stability between intervals.** The scatter of the constants compared with their statistical error shows real
  movement; a jump at an interval boundary with no cause in the operation log is a warning. Test on tracks not used in the fit.
- **A parameter can be modelled** by the measured temperature (O1) between alignments, with the same rules as above.

<!-- example: ATLAS inner detector -->
Changes of the module temperature bent the staves of the innermost pixel layer of ATLAS by up to 30 um between fills and
up to 10 um within one fill. Constants for the movement of whole detectors and one bowing parameter per stave were determined
every 20 minutes at the start of a fill and every 100 minutes later (arXiv:2007.07624, pp. 18, 20).
<!-- /example -->

## Periods of high rate or high background

Beam losses, radiation belts, solar particle events or a calibration source raise the occupancy, the dead time and the
baseline together. There are two ways out:

- **Exclude** by a criterion declared before the result is known, on a quantity that does not depend on the signal: a rate of
  random triggers, a counter, a position in the orbit. Not on the event itself.
- **Correct** with a stated model for each of the three effects: occupancy (efficiency against local rate, from data of
  different rate), dead time (measured live time) and baseline (from random triggers of the same period). Show that the result
  does not depend on the rate.

Rates, buffers and live time of a trigger designed for such periods: [trigger system design](trigger-system-design.md).

In both cases events and exposure, or luminosity, must use the `same choice`: remove whole periods from both (O9), as in the
[correction chain](../../hep-measurement/references/correction-chain.md). A veto of single events is not
contained in the exposure: its loss must be measured separately, for example with random triggers. A veto of time windows is. Extend the window beyond the visible disturbance: baselines and
temperatures need time to recover.

<!-- example: ATLAS, GERDA, Fermi-LAT -->
ATLAS rejects short time periods around noise bursts of its liquid-argon calorimeter, not single events, so that the loss of
luminosity can be calculated (arXiv:1405.3768, p. 10). GERDA excludes periods in which the test pulses jump or drift by more
than 1 keV, and counts the loss of exposure, a few per cent (arXiv:2103.13777, p. 6). The Fermi-LAT suspends science
data in the South Atlantic Anomaly, about 15 % of the time (arXiv:1206.1896, p. 25).
<!-- /example -->

## Common misconceptions and failure modes

- **"The coefficient is on the data sheet."** That one holds for a typical sensor at one bias, without the rest of the chain.
- **"No lag was seen, so there is none."** With a slow variable none can be seen (O4). It appears when the conditions change
  fast.
- **A coefficient that depends on the season or on the time of day.** The sign of a missing lag (O3) or of a missing
  variable.
- **Correcting twice.** Constants from frequent calibration already contain the temperature of their period. Correct only for
  the difference to that temperature.
- **Correcting with the variable that also changes the signal.** The atmosphere changes both the showers and the detector:
  separate them, or correct the sum once.
- **Averaging the conditions.** The response at the mean temperature is not the mean response if it is not linear or if the
  exposure is uneven ([time dependence](calibration-and-alignment.md)).
- **Excluding what looks bad in the result.** The criterion must not see the signal.

## Deliverables

- Coefficient, lag and its model, each with an interval; validity range; reference value; correlation with time.
- Residuals against time with chi-square, autocorrelation and a test for steps.
- Interval of the alignment, tracks per interval, constants against time.
- List of excluded periods with the criterion, the lost exposure, and the model for what was kept.

## Tool hooks

`environment_response.py fit --input DATA` fits O1 with the lag model `delay` or `first-order`: intervals of the coefficient,
profiled over the lag, and of the lag, chi-square and autocorrelation of the residuals. It refuses a lag that the data do not
show, flags intervals that are too short because of correlated residuals (`inflate` applies O7), and warns of a missing
time term. It leaves out points at gaps of the readings, flags readings too sparse for the coefficient (O10; rounding or
noise of the readings can trigger it in long series), widens the interval of a correction by the error of joining the new readings (only an estimate, which can miss a large part of the true corrections, with
fewer than about six readings per cycle or across an outage declared as trusted), and refuses a
dependence that is not significant after the search over the lags. Limits, conventions of this page that `thresholds` changes: p-value
of the fit 0.01, autocorrelation 0.1, change of chi-square over the lags 4, correlation with time 0.5, warm-up 5 time constants,
gap 3 times the usual spacing (give `max_gap` for regular outages or irregular readings), displacement 0.5 standard errors, p-value of no dependence 0.01. The inflation comes out too small
for short series of a slow variable. `environment_response.py apply --fit FIT --input NEW` corrects a new series and gives no value outside the validity
range. `--residuals FILE` writes a table for `stability_monitor.py`. The readings are taken as free of noise (O6).
Synthetic example: `assets/environment-response.example.json`.

## Environment coverage

| Technique | COL | FXT | SPC | UGD | GND | NUC |
|---|---|---|---|---|---|---|
| Response against an environmental variable | gap | gap | arxiv_1709.03735; arxiv_1604.08060 | gap | arxiv_0906.5497 (event rate) | gap |
| Lag, or separate time scales | gap | gap | arxiv_1709.03735 (equilibrium) | gap | arxiv_0906.5497 | gap |
| Alignment that follows the conditions | arxiv_2007.07624 | gap | gap | gap | gap | gap |
| Periods excluded, exposure adjusted | arxiv_1405.3768 | gap | arxiv_1206.1896 | arxiv_2103.13777 | gap | gap |

Sourced cells lie in four environments. No source was found for FXT and NUC practice. No source read fits a lag of the first
order; that method is general.

## Citations

Source IDs: `arxiv_<id>`; pages are PDF page indices of the arXiv file. All read 2026-12-23.

<!-- example: apparatus sources -->
- Y.-P. Wang et al. (DAMPE), "Temperature effects on MIPs in the BGO calorimeters of DAMPE", Chin. Phys. C 41 (2017) 106001,
  arXiv:1709.03735.
- Y. Wei et al. (DAMPE), "Temperature dependence calibration and correction of the DAMPE BGO electromagnetic
  calorimeter", JINST 11 (2016) T07003, arXiv:1604.08060.
- Pierre Auger Collaboration, "Atmospheric effects on extensive air showers observed with the Surface Detector of the Pierre
  Auger Observatory", Astropart. Phys. 32 (2009) 89, arXiv:0906.5497.
- ATLAS Collaboration, "Alignment of the ATLAS Inner Detector in Run-2", Eur. Phys. J. C 80 (2020) 1194, arXiv:2007.07624.
- ATLAS Collaboration, "Monitoring and data quality assessment of the ATLAS liquid argon calorimeter", JINST 9 (2014)
  P07024, arXiv:1405.3768.
- GERDA Collaboration, "Calibration of the Gerda experiment", Eur. Phys. J. C 81 (2021) 682, arXiv:2103.13777.
- Fermi-LAT Collaboration, "The Fermi Large Area Telescope on orbit: event classification, instrument response
  functions, and calibration", Astrophys. J. Suppl. 203 (2012) 4, arXiv:1206.1896.
<!-- /example -->
