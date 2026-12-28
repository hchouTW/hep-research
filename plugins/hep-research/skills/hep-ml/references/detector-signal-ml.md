# Machine Learning on Detector Signals

Learned estimators on front-end signals: waveforms, clusters of hits, and the combined identification of particles. This
page covers the training side: inputs, labels, splits, the reference to beat, and the uncertainty of the learned
estimate. The physics of the front end, the optimal filter as the reference, and the validation of the reconstructed
object are hep-detector's
([front-end electronics and signal processing](../../hep-detector/references/front-end-electronics-and-signal-processing.md)).

## Waveforms

In preparation: amplitude, time and overlapping pulses from sampled waveforms, compared with the optimal filter.
Training asset, also in preparation: `<plugin root>/skills/hep-ml/assets/waveform_regressor.py`.

## Cluster and hit splitting

In preparation: the number of particles per cluster, then their positions with an uncertainty per object.

## Learned particle identification

In preparation: the combination of subdetectors, with the likelihood ratio as the baseline.

## Learned digitization

Fast learned digitization is a conditional generative model: [fast-simulation-validation.md](fast-simulation-validation.md),
with the report in its section [Validation report](fast-simulation-validation.md#validation-report).

## Deployment

Small models and quantization: [export-and-deployment.md](export-and-deployment.md). The comparison of a model with its
quantized version: [Comparing a quantized model](ml-analysis-validation-and-deployment.md#comparing-a-quantized-model).
