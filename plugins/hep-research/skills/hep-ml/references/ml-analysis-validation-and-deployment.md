# Validation and deployment of an analysis classifier

Part of [ml-analysis.md](ml-analysis.md), the hep-ml entry reference for machine learning in an analysis
(read its splits and metrics first). Citations give arXiv identifiers looked up on INSPIRE-HEP or arXiv on
2026-10-13; they point to the method, not to a validated recipe for any experiment.

## Validation

Inspect performance, calibration, overtraining, domain shift, score-tail populations, and nuisance dependence by
process, era, and phase space. Use independent samples or event-level resampling for uncertainty estimates.
Standard unweighted KS p-values may not apply to weighted train/test distributions. Compare weighted empirical CDFs
directly with a weighted KS statistic, or use a permutation or bootstrap test that resamples with the event weights
as importance weights, rather than dropping the overtraining check.

Check mass sculpting after score selections (see [mass sculpting and decorrelation](ml-analysis-decorrelation-and-systematics.md#mass-sculpting-and-decorrelation)). If the analysis fits a mass spectrum, validate the
background parameterization in each score category.

When the classifier score becomes an observable, propagate systematic changes through features, inference, and
category migration. Preserve preprocessing, feature order, units, model parameters, versions, and inference
checksums. Compare training and deployment scores for identical events.

Device and precision change the numbers too. The same model and seed give slightly different weights and scores on
CPU and GPU, on different GPU types or torch builds, and in fp32 versus mixed precision. Training losses differing at
the 0.1 % level were observed in the plugin's GPU validation runs (`<plugin root>/VALIDATION.md`, entry
TORCH-GPU-RUN). When a score is cut on, events near the cut move
between categories. Either evaluate in the build, device and precision the model was validated in, or measure the
migration on identical events across the deployment environments and treat it as a systematic. Never mix training
and inference environments silently.

## Deployment in experiment software and triggers

- **Offline frameworks:** export the frozen model to a framework the experiment supports, for example ONNX Runtime
  or ROOT's TMVA SOFIE ([export-and-deployment.md](export-and-deployment.md)). Then verify score agreement on
  identical events: the same inputs, preprocessing and feature order must give the same score within a stated
  tolerance.
- **Hardware triggers:** the latency budget (sub-microsecond to microseconds at a first-level trigger) and the resources force
  small models, fixed-point arithmetic, pruning and quantization-aware training.
  - Compare the bit-accurate emulation with the floating-point model on identical events:
    [Comparing a quantized model](#comparing-a-quantized-model).
  - Measure the trigger efficiency turn-on in data with an orthogonal trigger
    ([triggers](../../hep-detector/references/triggers-luminosity-pileup.md#trigger-turn-on-curves-and-plateau-requirements)).
  - Treat a firmware/emulation difference as a trigger systematic.

### Choosing a model for a latency budget

1. Write down two numbers: the time from the last input to the decision, after subtracting links, unpacking, input scaling and
   the decision logic; and the time between two inputs. The first limits the latency, the second the initiation interval.
   A design can meet one and miss the other.
2. Take the simplest model that reaches the physics goal at the wanted rate: cuts, a few shallow trees, a small dense network,
   and only then convolutions or sets. Compare them at the same background rate, not by AUC.
3. Reuse of multipliers usually saves resources, and costs latency and interval. If a model does not fit and the budget leaves no
   time for reuse, make it smaller or its numbers coarser.
4. Estimates before synthesis rank candidates. Only the placed and routed full design shows that one of them fits.

**Quantization.** Rounding a trained model (post-training quantization) needs no training and is the first test. If its change of the
efficiency at the working point is too large at the bit width that fits, train with the quantization in the loop. The quantized
model is then another model: validate it like a new one, and compare it with the floating-point model as below. Fix the bit
widths on validation events and compare on events that chose nothing.

**Precision.** Choose the integer bits from the largest value that occurs, including rare inputs, pile-up and noise; the fraction bits from
the threshold: many distinct scores must lie near it. Say what an overflow does. One that saturates piles up at the
end of the range; one that wraps can give a high-energy event a low score.

<!-- example: source citation -->
hls4ml, a compiler from trained networks to FPGA and ASIC designs (J. Duarte et al., JINST 13 (2018) P07027, arXiv:1804.06913; platform paper
arXiv:2512.01463v1; documentation of version 1.4.0; the last two read 2026-12-28):

- Training with the intended bit width allows stronger quantization at the same accuracy than rounding afterwards (paper, sec. 2).
- `fixed<X,Y>` has X bits in total and Y integer bits with the sign (documentation, "Configuration").
- Conversion can be bit-exact when the model has quantizers between all layers with arithmetic; models of HGQ and HGQ2 are converted so by default
  (paper, secs. 4.1 and 5.3; documentation, "Model-wise Precision Inference"). It is not always possible: many activation functions are
  tables (documentation, "Frequently asked questions"). So compare in any case.
- Version 1.4.0 deprecates the Keras 2 front end, with QKeras and HGQ on Keras 2, and names QKeras v3 and HGQ2 on Keras 3 instead ("Release
  Notes"). The QKeras of the paper (sec. 7.1) is the one on Keras 2.
- `compile()` and `predict()` run the generated C++ code on the CPU, similar to a C simulation; synthesis is a separate step,
  `build()` ("ModelGraph Class").
- Even place and route of the generated block is done alone, with only the clock constrained: the slack does not cover the paths
  from its input ports or to its output ports ("Vivado/Vitis"). The resource tables of the paper's evaluation (sec. 9) are from such runs.
- Large or complex models can fail in synthesis (paper, secs. 3 and 11).
<!-- /example -->

## Comparing a quantized model

`<plugin root>/skills/hep-ml/scripts/compare_quantized_scores.py` compares two score files of the same events: the floating-point model and its
bit-accurate emulation, from any tool chain. It needs only the columns `id` and `score`; scored samples of `apply_bdt.py` and
`assets/inference.py` fit as they are.

```bash
python3 <plugin root>/skills/hep-ml/scripts/compare_quantized_scores.py --reference float.csv --quantized emulation.csv \
  --tolerances tolerances.json
```

You declare the tolerances; the tool asks for them and has no default. Take them from the analysis: how much signal
efficiency may be lost, by how much the rate may rise. Declare them before you look at the comparison. An example (numbers to replace):

<!-- example: tolerances.json -->
```json
{
  "label_column": "label",
  "weight_column": "weight",
  "bins": {"column": "energy", "edges": [0, 20, 50, 100]},
  "thresholds": [
    {"name": "same cut", "cut": 0.9},
    {"name": "same rate", "class": "background", "efficiency": 0.01, "reach": "at-most"}
  ],
  "number_format": {"total_bits": 16, "integer_bits": 1, "signed": true},
  "tolerances": [
    {"quantity": "efficiency_change", "class": "signal", "limit": 0.01},
    {"quantity": "relative_efficiency_change", "class": "background", "thresholds": ["same cut"], "maximum": 0.05, "bins": "overall"},
    {"quantity": "clipped_fraction", "class": "signal", "limit": 0.001}
  ]
}
```
<!-- /example -->

| Verdict | Meaning | Exit code |
| --- | --- | --- |
| `pass` | Every interval lies inside its tolerance, in the whole sample and in every bin | 0 |
| `fail` | At least one lies outside, at a level corrected for the number of comparisons | 1 |
| `inconclusive` | Too few events, a few heavy events or groups that carry a cell, an empty bin, a cut at which both models accept or both reject every event, or a target that no cut of one model reaches; `reason` says which | 3 |

**How to read it**

- **Same events.** Only events whose decision changes carry the uncertainty. Two separate binomial errors would be too large by
  far when few events migrate. Name a `group_column` when rows are correlated.
- **No migrated event is no proof.** With 0 of n equal-weight events the migrated fraction is below 3/n at 95% confidence. A limit on the 99% quantile of
  the difference needs at least 299 independent events.
- **Heavy events and groups.** One event of weight 50 that did not migrate here may do so in another sample. The limits allow for that: up to 3 such events
  more, or 3 whole groups, even when none was seen. With widely spread weights they are therefore wide, often several times the value. Weights that
  the sample does not contain are not covered. Below 10 effective entries a cell has no limits.
- **The largest difference** is a statement on these events only. `largest_difference` with the limit 0 tests bit-exactness on them.
- **Declared cut or target.** With the same cut on both models, a shift of the scores changes the rate. A target gives each model its
  own cut, which is how a trigger is tuned to a rate. Its interval covers every pair of cuts that these events do not exclude; it is conservative, often two
  or more times as wide as needed, and far wider still when the two models hardly differ. The rarer side of the target must hold at least 10 times the largest weight of an event or group of that class:
  a target of 1% needs 1,000 background events of equal weight, better many more (table below). Compare at a declared cut when that is enough.
- **A declared cut that only one model reaches** can `pass`: when the quantized scores end at 0.98 and the cut is 0.99, all of the signal above it is lost, but a loss
  inside your tolerance is accepted. The report then has the warning `passes: nothing`; read it as a cut that the output format cannot serve.
- **Discrete scores.** A quantized score has few values and many ties, so not every efficiency can be set. A chosen cut lies between two
  distinct scores; `tighter_cut` and `looser_cut` show the neighbours, `reachable_efficiencies` all of them. If the
  steps are too coarse for the rate, the output needs more fraction bits or the cut belongs on the logit, before the sigmoid.
- **Events for a target.** The smallest tolerance on the change of the signal efficiency that passes when the cut is chosen on the background, in a few toys
  per cell with unit weights and scores that are identical or rounded to 10 bits:

  | Background events | Target 1% | Target 10% |
  | --- | --- | --- |
  | 2,000 | 0.11 to 0.13 | 0.019 to 0.030 |
  | 10,000 | 0.018 to 0.030 | 0.003 to 0.005 |
  | 100,000 | 0.002 to 0.006 | 0.0004 to 0.002 |

  So the example above (0.01 at a target of 1%, in every bin) needs roughly 30,000 to 60,000 background events in each bin (interpolated). Coarse scores may never pass:
  with 6 bits it was about 0.045 even with 500,000 events, because a neighbouring cut stays possible. The numbers depend on the shape of the scores.
- **Large relative changes.** The upper limit of `relative_efficiency_change` is slightly low when the efficiency more than doubles: 8% of 1,500 toys missed it instead of
  5%, with 300 events and an efficiency that rises from about 0.3 to 0.8. Up to 40% change it holds.
- **Saturation.** `clipped_fraction` judges every event whose reference lies beyond an end of the declared `number_format` by more than one step,
  whatever was stored. The report divides them into `clipped` (stored at that end), `wrapped` (on the other half of the range) and `other_overflow` (elsewhere,
  as after an overflow to zero); the last two give a warning. Events beyond by one step or less are only counted (`up_to_one_step_beyond`): look at them when the step
  is coarse. A sigmoid that reaches 1.0 in floating point is one step above the last value 1 − 2⁻ⁿ and does not count. Without a
  declared format the ends of the sample are only a hint: a sample that never reached the end looks the same.
- **Scales.** Declare `quantized_unit` for scores stored as integers, and the transform `sigmoid` for a file that holds logits.
- Look at the bins with the largest inputs and at the rarest classes; a sample that lacks them shows nothing about them.

**What the emulation does not prove**

- Timing closure, latency and resources: they need synthesis, place and route of the full design, at its clock.
- The input: number format, scale, order and alignment of the words on the link, missing or late inputs. Feed the emulation with
  recorded link words, not with the floating-point training table.
- The firmware itself: replay test vectors through the board and compare bit by bit.
- The efficiency in data, and agreement of simulation and data: measure the turn-on.
