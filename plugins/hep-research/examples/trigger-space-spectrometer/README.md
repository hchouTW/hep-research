# Trigger and offline selection of a space spectrometer (SYNTHETIC)

**SYNTHETIC and ILLUSTRATIVE.** An invented spectrometer in low Earth orbit: four time-of-flight planes, an anticoincidence counter around the
aperture, a slow readout, and a rare signal of negative particles. It has the structure of such instruments and no number of any of them.
It shows the steps of `skills/hep-measurement/references/trigger-and-selection-design.md` with the tools of `skills/hep-detector/scripts/`.

```bash
python3 examples/trigger-space-spectrometer/run.py                  # from the plugin root; about 25 s; writes output/
python3 examples/trigger-space-spectrometer/run.py --out FOLDER     # the same into another folder
```

Exit 0 when every pre-declared criterion passes, 1 otherwise. Needs NumPy and SciPy. The output holds `report.md` (read this first), `results.json`
and `rate_table.json` (`trigger-rate-table/1`). It is regenerated with rounded numbers, so a second run gives the same files.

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
  In both, the formula of independent planes is far too low: side-going particles that cross two planes and one random hit in a third one dominate. The pair
  test finds them, and delayed planes measure the accidentals.
- **Reference sizing.** `reference_sizing.py` takes the largest prescale of each column that meets every target. Signal bins are merged within a prescale
  column. The live fractions that the sizing assumes are checked after the search.
- **Closure and bias check.** The efficiency from `unbiased` is compared with the truth and with the efficiency from `calorimeter`. The hidden variable is
  the orbit position inside a bin: the veto counter is busier at one end. If `unbiased` keeps events more often there, its efficiency is biased, and the check
  sees it. The correlation enters one reference only; one that both share would not show in their difference.

## Limits

- The offline selection has no background, and the veto acts on it only through the trigger. A real rare signal needs the tools for background.
- The purely random coincidences (87 Hz at the lowest cutoff, at most 1 % of the input rate) are not in the event samples; the side pairs with
  a random hit are.
- The turn-on curve comes from the resolution of the model, not from a fit.
- One design and one orbit: the size of the losses above is a property of this model.
