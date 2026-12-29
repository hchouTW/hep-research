# Trigger System Design

What to state and compute for a trigger, and the samples that measure its efficiency. Tag and probe, prescale weights, luminosity, dead time:
[triggers, luminosity and pileup](triggers-luminosity-pileup.md). hep-measurement has efficiency methods, figures of merit
([analysis design](../../hep-measurement/references/analysis-design.md)) and the
[design with offline cuts](../../hep-measurement/references/trigger-and-selection-design.md). A design is a
`trigger-design` artifact (`contracts/schemas/ext_trigger_design.json`); names in code font are its terms or a tool's.

A path is one selection with its prescale and output streams. Environment codes: COL collider; FXT fixed target; SPC space
and balloon; UGD underground, neutrino and rare-event; GND ground-based arrays; NUC nuclear and low-energy.

## Relations

`R` rate, `tau` window or pulse width, `d` prescale, `eps` efficiency.

| # | Relation | Status and validity | Source |
|---|---|---|---|
| T1 | rate from recorded events: `R = sum(w)/T`, `sigma = sqrt(sum(w^2))/T`; `T` live time, `w = 1/P(event recorded)` | every event of interest has `P > 0`; many events | standard |
| T2 | `R_OR = sum_p R_p K_p` over exclusive patterns `p` of fired paths; `K_p = 1 - prod(1 - 1/d_i)` over the paths in `p` for independent prescales, `max(1/d_i)` when one random number is shared (`coherent`) | exact | first: arXiv:0901.4118, eq. 11; second derived here |
| T3 | rate against a condition `x`: `R = c + a x + b x^2`; `c` noise, `a` single interactions, `b` overlap of two | inside the measured range | standard |
| T4 | cores of a software stage: `R_in sum_s P_s t_s / u`; `P_s` fraction of events that reach step `s`, `t_s` its mean time, `u` the allowed load | steady state, means | derived here |
| T5 | k-of-n efficiency: `P(at least k)` of independent channels, by recursion for unequal ones; times `1 - c` for a common loss `c` that the channel efficiencies exclude | exact for that model | standard |
| T6 | accidentals, `pulse-overlap` (each channel a gate of its own width, ANDed): `sum_S prod(R_i tau_i) sum(1/tau_i)` over the subsets `S` of `k` channels | leading order in `v = sum(R_i tau_i)` | arXiv:2402.16605, p. 3, for one `S`; sum derived here |
| T7 | accidentals, `first-hit-opens-window` (window as wide as the width of the channel that opens it): `sum_S prod(R_i) sum(tau_i^(k-1))` | leading order in `v = sum(R_i) max(tau_i)` | derived here |
| T8 | real (k-1)-fold hits plus one random hit: `R_real R_j (2 tau - s)`, summed over the other channels `j`; `s` time spread of the real hits | equal widths, `R_j tau << 1` | derived here |
| T9 | loss by random vetoes: `1 - exp(-R_v w)`; `w` range of veto times that kill the event, for overlapping pulses the sum of both widths | Poisson veto hits | derived here |
| T10 | sliding window of length `tau`, hits at rate `r`: the count rises to `m` at the rate `r P(N = m-1)`, `N` Poisson with mean `r tau` | exact, Poisson hits | derived here |
| T11 | variance of an efficiency: `(N/N_eff) {eps(1-eps)/S + f [(1-eps)^2 B_pass + eps^2 B_fail]/S^2}` from `S` signal and `B` background probes kept; `f = 1` for a known background, `1 + 1/r` for a sideband `r` times as wide as the signal region; a fit adds its own variance | first order; needs about 10 failing probes | derived here |

For identical channels T6 and T7 are both `C(n,k) k tau^(k-1) R^k`, with `v = n R tau`.

## Rates and bandwidth

- **State** the source class of the sample. `zero-bias` (random triggers on live time) has no bias and few events for selective
  paths. `enhanced-bias-weighted` mixes selective triggers with a random one; `w` undoes its prescales. `unbiased-stream` is a loose
  trigger with a prescale: it says nothing about events that this trigger misses. `simulation` gives `provisional` rates only.
  `online-monitoring`, the counters of a running menu, holds for that menu only.
- **Compute** by T1, event by event. A total comes from the OR (T2), never from the sum of the path rates; pairwise overlaps do not
  fix it for three or more paths. The unique rate, of events that no other path keeps, is what a path costs. Bandwidth is
  `sum(w size)/T`, with an event counted once per output stream it is written to.
- **No event passed**: the rate is not zero; for equal weights the 95 % upper limit is `3.0 w p/T`,
  with `p` the largest probability that the prescales of the menu keep an event (1 without prescales). With unequal weights it is `unknown`.
- **A sample holds only what its trigger could record.** A path that was off or not covered has no rate from it, nor has a total with
  that path, unless a seed or a path that always fires with it kept a chance for each event. Undo the prescales of all stages up to the
  one that wrote the events; such a sample gives no rate of an earlier stage.
- **Mistake**: mean size times rate, when large events fire more paths; one large weight that hides a small effective sample.

<!-- example: synthetic numbers; ATLAS and CMS practice -->
Synthetic: with 10^6 zero-bias events at 30 MHz each event stands for 30 Hz, and a path that none of them fires is below
90 Hz at 95 % level. Three paths of 1 kHz with pairwise overlaps of 0.25 kHz have an OR between 2.25 and 2.5 kHz.
ATLAS records about 10^6 enhanced-bias events in an hour at 300 Hz; the predicted total rate has a statistical uncertainty of
1 %, that of a single path 10 % on average (arXiv:2007.12539, pp. 19, 27).
<!-- /example -->

**Check:** Source class, live time and weights are stated, totals come from the OR, and paths without events have an upper limit.

## Extrapolation over conditions

- **State** the variable (luminosity, pileup, beam intensity, geomagnetic cutoff, season, temperature), its measured and target range.
- **Compute** with T3. Fix `c = 0` only if there is no rate without beam or source. Accidental k-fold rates grow as `R^k`; sums over
  the whole detector, such as missing energy, grow faster than linearly. Quote the uncertainty of the
  fit and the spread between acceptable forms. Along an orbit or a season take rates per interval, not the mean.
- **Test each quantity, not only the total**: the bandwidth grows faster if the event size grows with `x`, and a path can
  follow another power than the OR. Take a form that holds all. A test with few events or no spare point proves nothing.
- **Mistake**: scaling with the ratio of the intensities; a fit across a change of the menu.

<!-- example: CMS -->
CMS fits its first-level rates by quadratic functions through the origin. One published fit for a prescale column is
`1.44 x + 0.012 x^2` kHz at pileup `x` (arXiv:2006.10165, p. 8). It gives 94 kHz at 47 and 130 kHz at 60; linear scaling
gives 120 kHz (evaluated here).
<!-- /example -->

**Check:** Form, range and both uncertainties are given; a second form was tried for a target outside the data.

## Budgets and prescale columns

- **State** per stage a budget with `headroom`: `rate_hz`, `bandwidth_Bps`, `cpu_s_per_event` and `farm_cores`,
  `latency_s`, `buffer_s` or `buffer_bytes`, `storage_or_downlink_Bps`. A time per event for each thread needs `threads_per_core`. A limit
  on the mean over time goes into `averaged_over_columns`, with the time of every column.
- **A stage without paths** (buffer, event builder) passes on every event: its rates are those of the stages before it.
  All rates are per live time of the stage; its dead time stands apart.
- **Prescale columns** map intervals of the condition to one prescale per path. They cover the range without gaps
  or overlaps; every column is checked against every budget. The contract takes 0 or any number of at least 1, the tools
  take integers only.
- **Mistake**: a budget checked at the peak only: relaxed prescales can use more.

<!-- example: limits of four kinds of instruments -->
CMS lowers prescales in columns as the beam intensity falls (arXiv:2006.10165, p. 7). The LHCb design writes 10 GB/s to tape, which needs
73 % of its programme in a stream with reduced event content (arXiv:2506.20309, pp. 5-6). Fermi-LAT filters 2-4 kHz on
board to about 400 Hz for the downlink (arXiv:0902.1089, p. 6). Each station of the Pierre Auger surface array reduces 3 kHz of
muons to about 20 Hz to fit its radio link (arXiv:1111.6764, pp. 10-11).
<!-- /example -->

**Check:** Every budget holds in every column.

## Computing model of a software stage

- **State** the input rate, the steps with mean time and fraction reached, the hardware, and the conditions of the timing sample.
- **Compute** with T4. Among independent filters of one chain, run first the one with the smallest `t/(1 - kept fraction)`. Measure on
  events accepted by the stage before, at the target condition: times grow with occupancy. A disk buffer lets
  the farm follow the average, not the peak rate.
- **Mistake**: the median time, or the time of one path alone when paths share reconstruction. Set a timeout for the tail and
  say what happens then.

<!-- example: ATLAS -->
235 ms per event at 80 kHz loads 67 % of 28 000 cores (arXiv:1611.09661, p. 14; T4 gives the same).
<!-- /example -->

**Check:** Mean times come from events at the stage's input at the target condition.

## Coincidence, majority and veto logic

- **State** `k`, `n`, rate and width of each channel, the `window_convention`, and the counting rule: whether a found coincidence uses up
  its hits, and whether a hit can open a window while one is open. The rule changes the correction, not the leading order.
- **Efficiency** (T5): common losses (gaps, a shared supply, a dead region) do not cancel in the majority. Measure them, and
  state whether the channel efficiencies include them (`efficiency_meaning`).
- **Accidentals**: T6 or T7 for `v <= 0.01`, quoted with the bound `|error| <= 2 v`; above that, use the tool. For unequal widths the
  two formulas differ when `k >= 3`, and `v` differs for any `k`.
- **Trap: a busy fast channel next to a slow one.** `sum(R_i tau_i)` can be small while `sum(R_i) max(tau_i)` is large. Then T7
  fails although the `v` of T6 looks safe.
- **Test independence.** T8 often exceeds the purely random rate, and afterpulses, bursts and common noise break the Poisson model.
  Measure accidentals on unbiased data with one channel delayed by more than any correlation time, or correlate pairs of singles.
- **Veto**: give two losses. The random loss (T9) follows the rate of the veto counters. The self-veto is the signal
  that fires the veto by its own secondaries, e.g. backsplash from a calorimeter; it grows with energy, and segmentation reduces
  it. Measure both on events taken without the veto. A path of a later stage can veto what its seeds accept.
- **Majority within one event** (2 of 3 clusters): no window and no accidentals; leave out `window_s`. The contract then warns, so that a
  coincidence of signals is not written this way by mistake.
- **Tool**: `coincidence_logic.py` takes the convention and reports `v`, flag and bound. Outside the validity range it gives the exact
  pulse-overlap rate, `sum_i R_i exp(-R_i tau_i) P(k-1 other gates up)` with `P(up) = 1 - exp(-R tau)`, and simulates the first-hit window.
- **Mistake**: leaving out `C(n,k)`; the formula of one convention for hardware of the other.

<!-- example: synthetic numbers; IceCube, NA62, Fermi-LAT -->
Synthetic: 3-of-4 at 0.95 per channel gives 0.986, and 0.976 with a common loss of 1 %. Four channels of 1 kHz and 100 ns
give 1.2e-4 Hz of random 3-of-4; a real two-fold rate of 10 Hz (`s = 0`) adds 4e-3 Hz by T8. 2-of-2 with 100 Hz and
10 us against 0.01 Hz and 0.3 s has `v = 0.004` under T6 but 30 under T7, and T7 is 30 times too high. For 2-of-2 at `v = 0.01` the
exact correction is -0.25 to -1.24 %, depending on convention and counting rule. Vetoes at 100 kHz with `w = 1 us` lose 9.5 %.
IceCube requires hits of nearby sensors on a string within +-1 us before it counts 8 of them in 5 us; in its 3-in-2.5-us
trigger this greatly reduces random noise (arXiv:1109.6096, pp. 11-12). In NA62 the vetoes on extra activity keep only 66 +- 1 % of the signal, which depends on beam
intensity (arXiv:2103.15389, p. 12). In EGRET backsplash lowered the efficiency above 10 GeV by at least a factor of two; the Fermi-LAT
veto is segmented for this reason (arXiv:0902.1089, pp. 5-6).
<!-- /example -->

**Check:** Convention, counting rule, `v` and bound are stated, independence was measured, and both veto losses are given.

## Latency, buffers and dead time

- **Fixed latency**: the sum of the worst cases (propagation, serialization, logic, distribution) stays below the depth of the front-end
  pipeline (cells times sampling period). An average does not help: late means lost.
- **Buffers**: size = input rate times holding time, at the peak rate and the longest decision time. For event buffers, simulate the arrival
  times of the real beam, spill or burst structure; a Poisson model at the mean rate can underestimate the overflow.
- **Dead time**: models and measurement: [dead time and live time](triggers-luminosity-pileup.md#dead-time-and-live-time).
  The rate in the model is that of all accepts that block the stage, reference and calibration triggers included. Sum
  signal times live fraction over the conditions; the live fraction at the mean rate is biased. Periods of high rate:
  [operating conditions](operating-conditions-and-environmental-corrections.md#periods-of-high-rate-or-high-background).
  Without a formula, the models `measured` and `throttled` take the live fraction of every condition bin from `live_time`.
- **Mistake**: raising one signal's accept rate and ignoring the live time lost for all others.

<!-- example: synthetic number; ATLAS, XENONnT, streaming at an electron beam -->
Synthetic: 2 and 20 kHz for equal times with 20 us of dead time (non-paralyzable) give a live fraction of 0.838, not the
0.820 of the mean rate. ATLAS blocks four bunch crossings after each accept, about 1 % at 90 kHz, and limits accepts with a leaky-bucket model
of its buffer (arXiv:2007.12539, p. 5). XENONnT stops all digitizers for 1 ms, or until none is busy, when one
is full: a dead fraction of 3e-4 in science data and about 10 % in high-rate calibration, there with a high-energy veto (arXiv:2212.11032, pp. 13, 23).
A buffer of 72 h at 10 GB/s and 60 % beam availability needs 1.6 PB (arXiv:2202.03085, p. 2).
<!-- /example -->

**Check:** The worst-case latency fits, buffers were tested with the real time structure, and the live fraction is summed over conditions.

## Burst triggers

- **State** the multiplicity `m`, the window, whether it is sliding or fixed, the counting rule, and the allowed rate of fake bursts.
- **Compute** the fake rate of a sliding window by T10 for Poisson background. Count each burst once when it blocks or starts one
  readout; that lowers T10. Real background (spallation, radon chains, noise) comes in clusters: use measured background
  periods, or simulate the clusters; shuffled hit times hide them.
- **Test** the prediction on a control sample: the counted over the predicted rate, with its uncertainty (`control-count`,
  with the convention `sliding-window`).
- **Efficiency** against the number of signal hits, then against distance (`1/D^2`) or fluence, for a stated time profile and spectrum.
- **Mistake**: `P(N >= m)` per fixed window used for a sliding one: too low.

<!-- example: synthetic numbers; DUNE -->
Synthetic: with a mean of 2 per window and `m = 10`, a sliding window triggers 6.6 times as often as fixed windows if each burst
counts once, and 8.2 times by T10. At 0.1 background hits per s and 10 s, `m = 8` gives 19 fakes per month; the same rate in clusters of
three: about 3500. DUNE designs for one fake supernova burst per month and more than 95 % efficiency for 60
interactions above 10 MeV in 10 s in 12 kt (arXiv:2002.03010, p. 434).
<!-- /example -->

**Check:** The window convention is stated, and the fake rate comes from measured background.

## Self-triggered and streaming readout

- **State** the threshold per channel, the rate and size of hits, and every later step that drops data. Such a step is a trigger.
- **Data rate** = sum over channels of (signal + noise rate above threshold) times hit size; noise falls steeply with the
  threshold, so give the rate for the noisy channels too.
- **Efficiency**: there is no event without a hit, so the loss at the threshold does not show in the data. Inject waveforms at the
  front end or into recorded noise (`waveform-injection`), or use a source or pulser with its own time stamp (`calibration-source`). Repeat with
  the noise and baseline of each period.
- **Unreduced fraction**: keep a random part of the stream without reduction, sized by T11 like any reference sample; it alone shows
  what the reduction loses. Decide in advance how windows that cross two time slices are treated.
- **Mistake**: "triggerless" taken as fully efficient; injected pulses without the shape or noise of real signals.

<!-- example: XENON, streaming at an electron beam -->
XENON1T compared its trigger efficiency from simulated waveforms with calibration data, and XENONnT stores every signal above the
digitizer threshold (arXiv:1906.00819, p. 12; arXiv:2212.11032, p. 7). In a
streaming test with electrons one software selection tagged every tenth event above a common energy threshold
(arXiv:2202.03085, p. 11).
<!-- /example -->

**Check:** The threshold efficiency was measured by injection or a source, and a sized unreduced sample exists.

## Emulation and online inputs

- **Bits**: compare emulated and recorded decisions event by event, matched by run and event number, before prescales. Give the disagreement
  rate with a Clopper-Pearson interval; none in `n` events means below `3/n` (95 %). Quote it also for events that
  fired: a rare path agrees trivially elsewhere.
- **Inputs**: compare online quantities in data and simulation on unbiased events, in bins of occupancy and time.
- **Tool**: `trigger_emulation_check.py bits` and `online-inputs`. If it warns that the rounding step of a stored input is large, subtract a
  constant in full precision before the values are stored, in both files. Never subtract it from the stored values: the lost digits do not
  come back, and the rounding is flagged as a difference. Without the original values, state the step as the limit of the comparison.
- **Mistake**: equal totals taken as agreement; events that the tested path selected; an emulator with other constants
  than online.

<!-- example: synthetic number; CMS -->
Synthetic: with an integral rate that falls as `E^-5`, an energy scale 2 % too high raises the rate by 10 %. In a test of an anomaly
trigger, hardware and emulator counted 742 and 741 events but disagreed in 19 (arXiv:2312.10009, p. 6).
<!-- /example -->

**Check:** Disagreements are listed per event with an interval, and the inputs were compared on unbiased data.

## Reference samples and their size

- **State** for each physics path the method, the reference path, a bias check with a result, and the target width per bin. Methods and
  reference bias: [reference samples](detector-inputs-to-absolute-measurements.md#efficiency-from-independent-reference-samples)
  and [efficiency from data](../../hep-measurement/references/analysis-design.md#trigger-efficiency-from-data).
- **Compute** the number of probes from T11. The prescale is the largest integer that meets the target in every bin; often the
  bin with fewest probes decides. Near `eps = 1` use the Clopper-Pearson width. Near the plateau, background among failing probes dominates.
- **Events that fire both** the reference and a physics path: fix the rule. In `N(both)/N(reference)` they count in both. In
  `N_phys/(N_phys + d N_only)`, without physics prescales, `N_phys` counts only events that also meet the reference condition,
  `N_only` the kept reference events that fired no physics path; relative uncertainty about `(1 - eps)/sqrt(N_only)`.
- **A looser reference** (3 of 4 planes for a path that needs 4 of 4) may cut on the same variables if every event of the path fires it.
  It must accept other events, too. State `implied_reference` with the reference's own inefficiency and its uncertainty: the ratio does not contain them.
- **Shared seeds**: events that a common seed rejects are in neither sample. Measure the seed with a plan of its own.
- **Tool**: `reference_sizing.py`. The reference gets its own share of the budget.
- **Mistake**: `(S + B)/S` as the inflation; a prescale from the total number of events.

<!-- example: synthetic numbers; AMS-02, Belle II -->
Synthetic: `eps = 0.99 +- 0.003` needs 1100 clean probes. With 10 % background, T11 inflates the variance by 5.95 if it is split
evenly, by 10.9 if all of it fails, and by 15.85 if that is estimated from a sideband with `r = 2`; `(S + B)/S` says 1.1. For 10^6
probes and a target of 0.002 the largest prescale falls from 404 (no background) to 37 (all failing).
AMS-02 keeps 1 % of the events with 3 of 4 time-of-flight planes as unbiased; their number sets the 1 % systematic uncertainty of the
trigger efficiency (arXiv:1402.0467, pp. 5-6). An event kept by two unbiased triggers needs a combined prescale, as in T2
(arXiv:2006.13210, p. 95). Belle II tests calorimeter with drift-chamber triggers (arXiv:2407.00965, p. 6).
<!-- /example -->

**Check:** Every path has a reference with a bias check, a budget share, and a predicted width at the chosen prescale.

## Turn-on

Why the cut belongs on the plateau: [turn-on curves](triggers-luminosity-pileup.md#trigger-turn-on-curves-and-plateau-requirements).
Fit: hep-statistics' `efficiency.py turn-on` ([commands](../../hep-statistics/references/core-stats-commands.md#efficiencies-and-ratios-efficiencypy)). For a design:

- **State** the `plateau` as the largest fitted efficiency in the analysis range, not the asymptote, and the distance `delta_plateau` from it that is
  accepted (default 0.01, relative). The whole selected range must lie inside, also at the upper end: saturation, isolation
  or a veto can make the efficiency fall again.
- **Bin** in what moves the curve: angle, occupancy, period. For several objects measure the efficiency of the event, or test that
  the factors are independent.
- **Mistake**: a threshold in online units compared with an offline cut without the online resolution.

**Check:** The selected range is within `delta_plateau` in every bin, or the turn-on is applied with a shape uncertainty.

## Rare signals

- **Accept first**: for a few expected events, lost signal cannot be recovered, background can. Use the OR of loose
  paths and look at the unique signal efficiency of each per bandwidth.
- **Reduce the event, not the threshold**: bandwidth is rate times size. Online objects alone cannot be reprocessed later.
- **Unknown signals**: a score path needs a fixed working point and a test that its rate is stable with conditions; training: hep-ml.
- **Normalize through the same chain** where possible, so common efficiencies cancel. A random-veto loss cancels only if both pass the same veto.
- **Mistake**: tuning on the events of the search; a path without a reference.

<!-- example: CMS, NA62 -->
In 2018 CMS wrote about 6 kHz of calorimeter-based reduced events of 8.9 kB with 45 MB/s, against 485 MB/s for 600 Hz of
full muon events (arXiv:2403.16134, p. 23). NA62 normalizes its rare kaon decay to a common one from a minimum-bias trigger with prescale 400;
trigger efficiency and random veto remain in the result (arXiv:2103.15389, pp. 8, 11).
<!-- /example -->

**Check:** The loss of each step is known for the signal, and every path of the OR can be measured.

## Tool hooks

In `<plugin root>/skills/hep-detector/scripts/`; formats: `--help`.

- `trigger_rate.py --input MENU`: T1 to T3, OR, unique and per path, by stage and column, rate and bandwidth budgets; writes the pattern table
  (`trigger-rate-table/1`). It refuses samples of different status or source class,
  and answers `unknown` where the sample cannot tell. Rates are per live time.
- `coincidence_logic.py`: T5 to T7, T9, dead time, burst triggers, simulation.
- `trigger_emulation_check.py`, `reference_sizing.py --input SIZING` (T11): above.
- `trigger_selection_optimize.py --input PROBLEM`: online thresholds, menu, prescales and offline cuts together, under budgets in every column.

## Environment coverage

| Technique | COL | FXT | SPC | UGD | GND | NUC |
|---|---|---|---|---|---|---|
| Rates and extrapolation | arxiv_2007.12539; arxiv_2006.10165 | gap | gap | gap | gap | gap |
| Budgets | arxiv_2506.20309 | arxiv_2202.03085 | arxiv_0902.1089 | arxiv_2002.03010 | arxiv_1111.6764 | gap |
| Coincidence and veto | gap | arxiv_2103.15389 | arxiv_0902.1089; arxiv_2006.13210 | arxiv_1109.6096 | gap | gap |
| Burst | gap | gap | gap | arxiv_2002.03010 | gap | gap |
| Streaming | gap | arxiv_2202.03085 | gap | arxiv_1906.00819; arxiv_2212.11032 | gap | gap |
| Emulation | arxiv_2312.10009 | gap | gap | gap | gap | gap |
| Reference samples | arxiv_2407.00965 | arxiv_2103.15389 | arxiv_1402.0467; arxiv_2006.13210 | arxiv_1906.00819 | gap | gap |

No source was found for NUC practice.

## Citations

Source IDs: `arxiv_<id>`; pages are PDF page indices of the arXiv file. All read 2026-12-26 in the passages cited.

<!-- example: apparatus sources -->
- V. Bocci, "A simple model for multiple coincidence SiPM dark noise", arXiv:2402.16605.
- V. Lendermann et al., "Combining triggers in HEP data analysis", Nucl. Instrum. Methods A 604 (2009) 707, arXiv:0901.4118.
- ATLAS: JINST 15 (2020) P10004, arXiv:2007.12539; Eur. Phys. J. C 77 (2017) 317, arXiv:1611.09661.
- CMS: JINST 15 (2020) P10017, arXiv:2006.10165; Phys. Rept. 1115 (2025),
  arXiv:2403.16134; JINST 19 (2024) C03029, arXiv:2312.10009.
- A. Abdelmotteleb et al. (LHCb), Comput. Softw. Big Sci. 9 (2025) 15, arXiv:2506.20309.
- Belle II: Chin. Phys. C 49 (2025) 013001, arXiv:2407.00965. NA62: JHEP 06 (2021) 093, arXiv:2103.15389.
- F. Ameli et al., Eur. Phys. J. Plus 137 (2022) 958, arXiv:2202.03085.
- C. Consolandi (AMS-02), conference paper, arXiv:1402.0467. N. Zimmermann, thesis, RWTH Aachen (2020), arXiv:2006.13210.
- W. B. Atwood et al. (Fermi-LAT), Astrophys. J. 697 (2009) 1071, arXiv:0902.1089.
- IceCube: Astropart. Phys. 35 (2012) 615, arXiv:1109.6096. DUNE: JINST 15 (2020) T08010, arXiv:2002.03010.
- XENON: JINST 14 (2019) P07016, arXiv:1906.00819; JINST 18 (2023) P07054, arXiv:2212.11032.
- Pierre Auger: Nucl. Instrum. Methods A 613 (2010) 29, arXiv:1111.6764.
<!-- /example -->
