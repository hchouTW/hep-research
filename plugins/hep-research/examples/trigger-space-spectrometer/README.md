# Trigger and offline selection of a space spectrometer (SYNTHETIC)

**SYNTHETIC and ILLUSTRATIVE.** An invented spectrometer in low Earth orbit: four time-of-flight planes, an anticoincidence counter around the
aperture, a slow readout, and a rare signal of negative particles. It has the structure of such instruments and no number of any of them.
It shows the steps of `skills/hep-measurement/references/trigger-and-selection-design.md` with the tools of `skills/hep-detector/scripts/`.

```bash
python3 examples/trigger-space-spectrometer/run.py                  # from the plugin root; about 25 s; writes output/
python3 examples/trigger-space-spectrometer/run.py --out FOLDER     # the same into another folder
python3 examples/trigger-space-spectrometer/run.py --out FOLDER --with-samples     # with the event samples: a complete project
python3 contracts/trigger_design.py check --root FOLDER --artifacts FOLDER/artifacts --decisions FOLDER/decisions --exposure FOLDER/exposure.json
```

Exit 0 when every criterion passes, 1 otherwise. Needs NumPy and SciPy. A second run on the same machine gives the same files, in any folder. On another
type of processor the numbers agree up to rounding, but some hashes can differ: `draft_sha256` and the hashes of `pareto.json` and of the cut flow in
`computational_run.json`, and with them those that `trigger_design.json` quotes. The optimizer takes them from unrounded numbers, whose last digits depend
on the linear-algebra library.

| File in `output/` | Content |
|---|---|
| `report.md` | read this first |
| `results.json` | every number, with the closure, the bias check and the tests of the coincidences |
| `rate_table.json` | rates of the menu in every orbit bin (`trigger-rate-table/1`) |
| `artifacts/trigger_design.json` | the design (`trigger-design/1`), status `synthetic` |
| `artifacts/computational_run.json`, `artifacts/pareto.json` | search run and candidates; `<project>`, `<plugin>`, `<python>`: folders of the machine |
| `decisions/objective.json` | the decision on the objective, made before any sample was opened |
| `exposure.json` | which sample was opened when |

The times in the decision, the exposure record and the run are those of an invented history.

The event samples (8 MB) and the cut flow are not in `output/`. The design and the run name them by their hashes, so the project check needs a folder that
`--with-samples` wrote. On `output/` itself it reports the missing files.

## The menu

| Path | Condition | Prescale |
|---|---|---|
| `negative` | 3 of 4 planes, no veto, online charge one, online score of negative bending above a threshold | 1 |
| `charge_one` | 3 of 4 planes, no veto, online charge one | 200, 50, 20 |
| `high_charge` | 3 of 4 planes, online charge above one | 1 |
| `unbiased` | 3 of 4 planes, nothing else | from the sizing |
| `calorimeter` | energy in the calorimeter, nothing else | from the sizing |

The prescale depends on the charge and on the orbit: three prescale columns at low, middle and high geomagnetic cutoff. `high_charge` has no veto, because
heavy particles fire the counter with their own secondaries (60 % of them in this model).

## What it shows

- **The objective.** Yield = sum over ten cutoff bins of efficiency x live fraction x signal rate per second of live time x wall-clock time. The live
  fraction comes from the input rate of the bin. An exposure that already holds the live time would count it twice.
- **Two wrong objectives choose other thresholds.** The efficiency alone takes the loosest one and loses 15 % of the yield. The live fraction at the
  time-averaged input rate takes a too tight one and loses 6 to 7 %: a few bins at low cutoff give most of the rate and little of the time.
- **Why the mean rate is wrong here.** Its error has two terms, `-tau T cov(efficiency x signal rate, recorded rate)` and a convexity term that is never
  negative. They can cancel if the signal is most frequent where the rate is high. Here the signal lies above every cutoff, so its rate is the same
  in every bin, and its efficiency falls where the rate is high, because the veto counter is busier there. Both terms are positive.
- **Accidentals.** In the bin with the lowest rate the leading-order formula is valid, in the bin with the highest rate it is not, and the tool simulates.
  In both, the rate for independent planes is far too low: side-going particles that cross two planes, together with another hit, dominate. In the bin with the
  highest rate the hits give 546 +- 12 Hz, independent planes 87 Hz. The pair test finds the side-going particles, and delayed planes measure the accidentals.
  Delayed planes take the hits of other side pairs for random ones: long simulations give an estimate 3 % too high in that bin.
- **The budgets exclude no candidate here.** The largest expected input rate of any candidate is 23 kHz, and 32 kHz are allowed; the live fraction also stays
  above its limit. The dead time alone makes a loose threshold expensive. With a rate budget of 7.5 kHz the search would move to the threshold 2.5.
- **Reference sizing.** `reference_sizing.py` takes the largest prescale of each column that meets every target. Signal bins are merged within a prescale
  column. The live fractions that the sizing assumes are checked after the search.
- **Closure and bias check.** The efficiency from `unbiased` is compared with the truth and with the efficiency from `calorimeter`. The hidden variable is
  the orbit position inside a bin: the veto counter is busier at one end. If `unbiased` keeps events more often there, its efficiency is biased, and the check
  sees it. The correlation enters one reference only; one that both share would not show in their difference.
- **Bias check of the rare path.** The negative path alone cuts on the online score, so its check uses negative particles, not the many of charge one. It
  reaches 0.011, about the targets of its sizing (0.010 to 0.020). In the low-cutoff column alone it reaches only 0.10, so a bias there could hide.

## What the checks of the design still say

`contracts/validate.py` and the project check find no error and nothing open. Their warnings stay on purpose:

| Warning | Why |
|---|---|
| `online_inputs_not_stated` | every sample is simulated and there is no emulator: neither data against simulation nor emulator against data is compared |
| `td5_variable_not_bound`, three paths | no offline cut follows veto, online charge or single planes; the measured efficiency holds their losses |
| `td13_no_specification` | the example has no measurement-spec, and synthetic events have nothing to blind |
| `project_check_required`, from `validate.py` only | it reads one file; the project check above does the rest |

**Inefficiency of the reference.** Every physics path asks for three planes, as `unbiased` does, so an event of a path also fires `unbiased`. The efficiency
plans therefore do not see what the planes themselves lose. The design states this loss: a particle that crosses all four planes fires fewer than three with
the probability 0.0052, from the plane efficiency of 0.97 in the model. The offline selection asks for three planes, too, so on the events it keeps the
loss is zero, and it belongs to the efficiency of the offline selection.

## Limits

- The offline selection has no background, and the veto acts on it only through the trigger. A real rare signal needs the tools for background.
- The purely random coincidences (68 Hz at the lowest cutoff by the leading-order formula, at most 1 % of the input rate) are not in the event
  samples. The side pairs with another hit are, at a rate that counts a coincidence of two pairs more than once. At the lowest cutoff it is 5 % above the
  leading-order formula and 7 % above simulated hits; the input rate changes by 0.05 %.
- The turn-on curve is calculated from the resolution of the online score in the model (0.15), not fitted. `results.json` holds both under `turn_on`, with the
  mean difference of online and offline score in the simulated signal. That number checks the simulation only; no data are compared with it.
- One design and one orbit: the size of the losses above is a property of this model.
