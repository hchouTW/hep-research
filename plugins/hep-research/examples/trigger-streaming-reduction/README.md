# Software reduction of a streaming readout (SYNTHETIC)

A detector without a global trigger still selects: its channels trigger themselves, and software drops most of the stream to fit the storage
bandwidth. This example designs such a reduction, measures its efficiency in two ways, and flags bursts of beam background. All numbers are
invented. The structure resembles a detector at an electron-ion collider; no experiment is represented.

```bash
python3 examples/trigger-streaming-reduction/run.py          # from the plugin root, about half a minute; writes output/
```

`output/report.md` is the result to read, `output/summary.json` holds every number. The design is `output/artifacts/trigger_design.json`; it names
the objective, which was registered before the search with the optimization sample already open, the exposure record,
the search run and the samples. The sample files are large and are not
stored: `optimization_sample.json`, `evaluation_sample.json`, `reference_samples.json` and `quiet_stream.json` give seed and size, and `run.py`
makes the events again. The search run is the record of the whole run and lists these four files as its inputs. The times in the decision, the
exposure record and the run are those of an invented history. Check the design with

```bash
python3 contracts/trigger_design.py check --root examples/trigger-streaming-reduction/output \
    --artifacts examples/trigger-streaming-reduction/output/artifacts
```

The check ends without an error or an open finding. Three warnings stay, for two reasons:

- `td4_budget_exceeded` (rate and bandwidth of the burst monitor): the variation `background_surge` breaks this budget. It does not have to hold, and the
  failure is part of the result.
- `td13_no_specification`: no measurement uses this design, so nothing says which observables would be blinded. All data are synthetic.

Validating the file alone with `contracts/validate.py` also warns that this project check is needed.

## What the generator contains

- Slices of 10 us at three beam intensities, with a Poisson number of background interactions (2, 4 or 6 on average). This number is the
  **occupancy**.
- Waveforms of 12 samples with noise. Each background interaction leaves a tail under the four baseline samples, so the online energy of a
  cluster comes out 0.09 GeV lower per interaction. Busy slices are therefore lost more often.
- Signal clusters with an exponential spectrum. 2 % lie in channels that the software masks.
- Some background interactions leave clusters of their own; they fill the bandwidth.

The efficiency has a direct calculation, `true_efficiency`: a sum over the occupancy and an integral over the spectrum in each energy bin.

## Steps

1. **Size the unreduced fraction** (`reference_sizing.py`): one slice in 396 is stored whole, for a width of 0.015 in each energy bin. The
   efficiency is taken as one half, the worst case, because the threshold is not chosen yet.
2. **Search** (`trigger_selection_optimize.py`): energy threshold and stored content together, with the unreduced slices as a fixed part of the
   bandwidth. The search leaves 30 % of each limit free, the design only 20 %. The difference is room for shifted conditions.
3. **Judge** the chosen design on slices that did not choose it (`trigger_rate.py`): each budget at each intensity, nominal and with a shifted
   online energy scale, more background or more noise.
4. **Compare the online inputs** (`trigger_emulation_check.py`): energies as distributions, decisions slice by slice.
5. **Measure the efficiency** with the unreduced slices and with injected waveforms, and compare the two.
6. **Burst monitor** (`coincidence_logic.py`): at least 70 hits in a sliding window of 20 us. The three slices that the window touches are stored
   whole.

## What to take from it

- **One definition for both methods.** The population is all signal clusters in bins of *offline* energy, with the spectrum, the mixture of
  intensities and the occupancy that the signal has. Pulses injected with a flat spectrum, at one intensity or into quiet waveforms would measure
  another number, and the comparison would show a difference that is no fault of the detector.
- **The unreduced slices must be drawn blindly.** If busy slices are lost before they are stored, the sample prefers quiet slices, and the
  efficiency comes out too high. The energy bins on the plateau do not show it; those on the turn-on do. The comparison with injection finds
  a large loss of this kind. A small one stays below its resolution. A fault that both methods share stays invisible.
- **The front end needs injection.** A cluster below the threshold of its channel leaves no hit in the reduced stream. Here the threshold is far
  below the analysis range, so the loss is negligible, and `front_end` in the summary shows it.
- **More background does not always mean more rate.** The tails lower the online energy, so at the highest intensity the efficiency falls and the
  rate does not rise.
- **Hits come in groups.** The hits of one interaction are simultaneous. The fake rate of the burst monitor uses the measured number of hits per
  interaction; independent hits at the same rate would give a value lower by nine orders of magnitude. A control at a lower multiplicity is
  counted in the stream itself.
- **Fake bursts come in clumps.** A sliding window that is almost full crosses the limit several times in a row. A Poisson interval for the control
  count is then too short: in 1000 simulated streams it held the exact rate in 80.5 %, not in 95 %. The example takes the variance from blocks of
  1 ms, and this interval held it in 94.5 % (class `FakeBursts` of the test, with `HEP_SLOW_TESTS=1`).
- **An exact calculation keeps the uncertainty of its input.** The formula for the rate of fake bursts is exact, but the number of hits per
  interaction is measured, in 1 s of the stream at the highest intensity. This gives a relative uncertainty of 2.7 % at the highest intensity,
  3.4 % at the middle one and 4.4 % at the lowest. The design states it with every rate of the burst monitor. It is too small to change a verdict.
- **The rate of the background interactions is taken as known.** The stated uncertainty does not include it. The fake rate is very sensitive to it: 0.1 %
  more interactions give 2.1 % more fake bursts at the highest intensity and 2.3 % more at the lowest (logarithmic slopes 21.1 and 23.1).
  If this rate were counted in the same 1 s, with a relative uncertainty of 0.13 %, it would add another 2.7 % at the highest intensity. A real
  design has to include this term.
- **A variation that fails is reported.** With 60 % more background the burst monitor fires at 21 Hz and exceeds its budget. This variation is not one
  that must hold; the table shows it all the same.

## Simplifications

The offline energy has no resolution of its own. The offline identification is pure and independent of the reduction, so it is not part of
the efficiency. A signal cluster has its channel to itself, and it counts as kept only if this channel passes the threshold. In a real
stream a slice kept because of another channel also holds the cluster; the share of clusters stored is then higher, and it grows with the
occupancy. The recorded and the simulated online energies come from one generator, so their agreement is expected. The readout has no dead
time.
