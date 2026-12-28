# Joint design of a two-level collider trigger and an offline selection (SYNTHETIC)

A search for two signals needs trigger thresholds and offline cuts. This example chooses them together and compares the result with the usual
order, first the trigger and then the cuts. It then checks budgets, turn-ons and the measured efficiency. All numbers are invented; no experiment
is represented.

```bash
python3 examples/trigger-collider-two-level/run.py          # from the plugin root, about 20 s; writes output/
```

| File in `output/` | Content |
| --- | --- |
| `results.json` | every number of the study |
| `artifacts/trigger_design.json` | the design in the form `trigger-design/1` |
| `artifacts/search_run.json` | record of the search |
| `decisions/objective.json` | the objective, registered before the search |
| `records/exposure.json` | which samples were looked at, and when |
| `samples/optimization.json`, `samples/evaluation.json` | seed and sizes of the two samples |

The events themselves are not stored. `design_samples` in `run.py` makes them again from the seed; run the command above to get everything. On another
machine the last digits can differ, and then the file hashes in the artifacts differ too.

```bash
OUT=examples/trigger-collider-two-level/output
python3 contracts/trigger_design.py check --root $OUT --artifacts $OUT/artifacts          # checks the design and its records
```

The check gives `ok` with one warning, `td13_no_specification`: no measurement specification names this design, so nothing says which observables are
blinded. The example ends before a measurement is specified, and its events are synthetic.
`contracts/validate.py` on the single file gives two warnings that ask for the check above.

The exit code is 0 when every entry of `checks` in `output/results.json` is true. NumPy and SciPy are needed.

## The model

- Three pileup columns (20 to 35, 35 to 50, 50 to 65), each with its own prescales. The rates are proportional to the pileup.
- An online quantity is the offline quantity plus noise. The noise of the missing energy (met) grows as the square root of the pileup.
- First level (L1): lepton, dilepton, jet and met seeds, at most 66 kHz with 25 % headroom.
- Software level (HLT): the paths `single_lepton`, `dilepton`, `jet`, `met`, the prescaled `met_reference`, and `jet_reduced`, which stores online
  objects only. At most 2.3 GB/s and 2.5 kHz with 10 % headroom.
- Two signals. The light one has soft leptons and little met, the heavy one is harder. The objective is their mean Asimov significance.

## Two designs with the same rules

| | Joint | Sequential |
| --- | --- | --- |
| First | thresholds and cuts together, for the mean significance | thresholds with the largest mean signal efficiency in the loosest offline acceptance |
| Then | nothing | the best offline cuts behind these thresholds, for the mean significance |
| HLT thresholds (lepton, met) | 45, 120 GeV | 28, 130 GeV |
| Offline cuts (lepton, met) | 49, 168 GeV | 49, 178 GeV |
| Mean significance, evaluation events | 4.70 | 4.55 |

Both get the same events, candidate values, budgets, headroom and plateau rule. Every sequential design is also a point of the joint search, so the
joint design cannot lose on the events of the search. On the evaluation events it can.

**Gain: 0.156 +- 0.073.** The uncertainty is paired: both designs are judged on the same events, so most fluctuations cancel. The uncertainties of
the two figures, 0.13 and 0.14, would give 0.19 if they were combined as independent. One study of this size shows a gain at about two standard
deviations.
Over 2000 repetitions with other seeds the mean gain is 0.232, about 5 % of the significance, and the central 68 % of them lie between 0.136 and
0.330. In 13 % both designs accept the same evaluation events, and the gain is zero. The spectra were chosen so that a gain exists; its size says nothing
about a real experiment.

Why there is a gain: the sequential design spends bandwidth on a low lepton threshold, because that gives the most signal events. The best
offline cut lies far above it, so these events are not used. The joint design gives the bandwidth to a lower met threshold, and the offline met cut
follows it down.

## What to take from it

- **Search with more headroom than the design needs.** The search leaves 25 % of the bandwidth free, the design has to leave 10 %. The difference is
  room for the variations that must hold: 10 % more background, met scale +2 %, lepton scale +1 %. The figure of merit is computed again in each
  variation: with 10 % more background it keeps 0.953 of its value.
- **Fit the turn-on in every column.** The met plateau starts 31 GeV above the threshold at low pileup and 43 GeV above it at high pileup. The cut has
  to clear the worst column; here it does so by 5 GeV.
- **Optimism is a difference with an uncertainty.** The figure on the optimization events minus that on the evaluation events is -0.15 +- 0.18 here. A
  negative value is a fluctuation, not a bonus.
- **Cost of a new path.** In the incremental mode the menu stays fixed and a path for a softer lepton with met (22 and 70 GeV) is added. It costs
  78 MB/s at high pileup, the bandwidth of the events that no other path kept, and raises the efficiency of the light signal in its region from 0.877
  to 0.971. All physics paths of the menu count here, the jet path with its prescale of 2 at high pileup. The offline cuts lie on the turn-on of
  this path, so the turn-on has to be applied as a correction.
- **Measure the path that was chosen.** Its efficiency is measured with tag-and-probe (background subtracted with a sideband) and with
  `met_reference`, at its own threshold of 45 GeV. Above the offline cut the results are 0.9003 +- 0.0024 and 0.8999 +- 0.0031. The bias check
  compares them bin by bin and finds a relative shift of 0.0001 +- 0.0041. These numbers are in the plans of the design.
- **Close the method against a known truth.** The closure compares both methods with the truth of the model. It is a test of the method, not of the
  chosen path: its threshold is 40 GeV. In `results.json` it is `closure`, with one simulated measurement; the tests repeat it 200 times. The
  measurement of the chosen path is `single_lepton_efficiency`.
- **Two references can disagree for a physical reason.** `met_reference` has small prescales at low pileup, so its events have less pileup than the
  analysis. If the online identification gets worse with pileup, the reference reads too high and tag-and-probe stays right. In the closure at
  40 GeV the bias check sees a shift of 2.7 %; it does not see one of 0.25 %.
- **A bias check compares, it does not prove.** A fault that moves both methods in the same way stays invisible.

## Simplifications

The noise is Gaussian and independent between quantities. No stage has dead time. Recorded and simulated online inputs come from one generator, so
they agree by construction. Probes of tag-and-probe are taken as unbiased by the tag. The other paths are measured with synthetic
top-quark pairs, whose leptons, jets and met are independent.
