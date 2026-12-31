# Generative Fast Simulation: Training and Validation

Learned surrogates of detector simulation (calorimeter showers, full events, detector response) and of event
generation. Generic generative-model mechanics are in [generative-models.md](generative-models.md). Validation
against the full simulation as a statement about the detector is hep-detector's
([detector-simulation.md](../../hep-detector/references/detector-simulation.md)). This file covers the
model-side choices and the evidence the ML side must deliver. Citations were looked up on INSPIRE-HEP or arXiv on
2026-10-13.

## Families in use

- **GANs:** CaloGAN (Paganini, de Oliveira, Nachman, PRL 120 (2018) 042003, arXiv:1705.02355) started the line.
  Fast to sample, but mode collapse and training instability make the tails unreliable.
- **Normalizing flows:** CaloFlow (Krause & Shih, PRD 107 (2023) 113003, arXiv:2106.05285). Exact likelihood, stable
  training, and a usable density for diagnostics. Sampling cost depends on the architecture: autoregressive flows are
  slow in one direction, and distillation is the usual fix.
- **Diffusion and flow matching** (Lipman et al., arXiv:2210.02747, for flow matching): currently the highest
  fidelity in community comparisons, at the price of many network evaluations per sample. Distillation or
  consistency methods trade fidelity for speed; measure both.
- **Point-cloud generators:** for sparse, high-granularity calorimeters, generating hits as a set avoids the cost of
  mostly empty voxel grids.

The CaloChallenge 2022 report (Krause et al., arXiv:2410.21611; the Rep. Prog. Phys. 88 (2025) 116201 details are
`unverified`: not on the arXiv page) compares these
families on common datasets and metrics. Use its datasets and metrics as the baseline vocabulary.

## Conditioning and the training domain

Fast simulation is conditional:

- **Conditions:** incident energy, angle, position, particle type, and sometimes detector conditions.
- **Training domain:** the conditioning range is the training domain. Record it in the `ml-artifact`. Flag requests
  outside it; extrapolating in energy is the most common silent failure.
- **Steep spectra:** sample the conditions log-uniformly (or flat in the variable that matters) for training, so the
  high-energy end is not starved.
- **Per-condition validation:** validate every metric below per condition bin, not only integrated.

## Physics constraints to check

- **Energy:** total deposited energy against the incident energy (sampling fraction, leakage). Check the response
  and resolution per energy bin, not only the mean.
- **Positivity and sparsity:** fraction of empty cells, the distribution of cell energies near the readout
  threshold, and no negative energies. Many models need an explicit treatment of the threshold.
- **Shower shape:**
  - longitudinal and lateral profiles and their moments (centroid, width) per layer;
  - layer energy fractions;
  - correlations between layers. Independent per-layer agreement is not enough.
- **Tails and rare topologies:** late or punch-through showers, early conversions, leakage. These matter for
  resolution tails and for fake rates, and generative models under-populate them.

## Metrics

No single number validates a fast simulation. Report a set:

1. **High-level feature histograms** (energies, shower moments, layer fractions), each with a separation power or χ²
   against the full simulation, using reference samples independent of the training.
2. **Classifier two-sample test.** Train a classifier to separate generated from full-simulation showers, on low-level
   inputs (cells) and on high-level features. An AUC near 0.5 means that this classifier found no difference in this
   sample, not that there is none. It is one of the CaloChallenge metrics, reported alongside the others; no single
   metric suffices.
   - **Calibrate the test:** give the AUC with an error from the test half, and the AUC of the same classifier on two
     independent full-simulation samples. Half of a sample gives a larger error, not another expected value.
   - **Report its power.** An AUC of 0.5 alone shows nothing: a weak classifier or a small sample also gives 0.5.
     Inject a known distortion into a full-simulation sample (a few percent on a layer energy, a shifted shower
     depth), rerun the same test, and report the smallest distortion it detects. Classifier two-sample tests:
     Lopez-Paz & Oquab, arXiv:1610.06545 (abstract read 2026-10-14).
   - **Find where it fails:** inspect which events the classifier finds easiest to separate.
3. **Fréchet and kernel physics distances (FPD, KPD)** on high-level features. These are sample-based metrics with
   defined uncertainties, preferred to image-based FID for physics (Kansal et al., PRD 107 (2023) 076017,
   arXiv:2211.10295).
4. **Downstream closure.** Run the experiment's reconstruction and a representative analysis selection on generated
   and full-simulation samples. Compare reconstructed energy scale and resolution, identification efficiencies, and
   the analysis observable. This is the metric that decides use, and it needs hep-detector.
5. **Timing and resources:** per shower, on the target hardware, at the batch size the production would use, against
   the full simulation. A speed-up that disappears at production batch size is not a speed-up.

## Statistical meaning of generated samples

A generator trained on N events does not create N′ ≫ N independent events' worth of information. Its samples can
interpolate and smooth, and in some regimes estimate a distribution better than the raw training histogram (Butter
et al., "GANplifying Event Samples", SciPost Phys. 10 (2021) 139, arXiv:2008.06545). But the gain is bounded and
model-dependent.

- **Estimate the effective statistical power.** For example, compare to histograms built from training subsets of
  increasing size.
- **Carry a model uncertainty.** Use an ensemble of generators, or the difference to the full simulation in the
  closure, as a systematic.
- **Never treat the generator as an independent sample** of the full simulation.

## Deliverables

- the `ml-artifact` with the conditioning range, training samples and their simulation version, and model hash;
- metric set 1–5 per condition bin, with the reference-sample sizes;
- the list of known failures (tails, edges, rare particle types) and the regions where the fast simulation must not
  be used;
- handoff to hep-detector for the detector-level validation statement.

## Validation report

`<plugin root>/skills/hep-ml/scripts/generative_report.py` compares two tables of high-level features (`.csv`, `.npz`,
`.parquet`, `.root`; one row per shower) in bins of the conditions and prints the block `generative_validation` of the
`ml-artifact`: copy it into the run summary of the training under this name, then run `scripts/write_ml_artifact.py`. It does items 1 to 3 of the metrics; low-level inputs, closure and timing stay to be done.

```bash
python3 <plugin root>/skills/hep-ml/scripts/generative_report.py --reference full.npz --generated fast.npz --config report.json --out report_out.json
```

```json
{"features": ["shower_depth", {"name": "e_layer1", "threshold": 0.1}],
 "conditions": [{"column": "energy", "edges": [1, 10, 100]}, {"column": "particle", "values": ["electron", "pion"]}],
 "distortions": [{"kind": "factor", "feature": "e_layer1", "strength": 0.03},
                 {"kind": "decorrelate", "feature": "shower_depth", "strength": 0.3}]}
```

**Verdict**

| `verdict` | Exit | Meaning |
| --- | --- | --- |
| `difference-found` | 1 | A test rejects after the correction for all tests in all bins. `findings` names bin, feature and test |
| `no-difference-found` | 0 | Every test ran, none rejects, and each declared distortion would have been found with a power of at least 0.8 in every single bin where its feature varies in full simulation. `bins_without_power` names the bins where it is constant. The verdict holds for these distortions only; `not_seen` lists the rest |
| `inconclusive` | 3 | Anything else; `reasons` says what is missing |

**How to use it**

- **Declare the distortions first,** from what the analysis can tolerate: 1% on the energy scale is another requirement than
  10%. A strength chosen after the first report to make it pass says nothing. `smallest_found_in_every_bin` gives the
  weakest strength of the scan that the samples can show.
- **Choose the kind that fits the feature.** `factor` for energies, `shift` and `width` for shapes, `dropout` for cells that
  are empty too often, `tail-loss` for rare topologies, `decorrelate` for correlations.
- **Every bin costs power.** The error rate is shared by all tests, and each bin must have the power by itself. Few wide
  bins with a clear question are better than many empty ones. A fault in one bin can be invisible in the sum of all bins.
- **Generate at the conditions of the full simulation.** Then nothing has to be matched. If the spectra differ, the script
  fits their ratio in each bin and drops rows at random until both samples have one spectrum. A fault at conditions where many rows
  were dropped is seen with fewer rows (`compared_rows`).
  - A bin is not compared, and the report is `inconclusive`, with fewer than 40, 110 or 210 rows per sample for one, two
    or three conditions with edges, with spectra that hardly overlap, or when the kept conditions still differ.
  - The fit describes smooth ratios. A gap or a narrow peak in one spectrum is noticed only if the conditions themselves show
    it at this sample size. Do not use a sample with such a spectrum.
  - Declare every condition that the generator uses. A different spectrum of a condition that is not declared looks like a fault.
- **Set `seed` before the first report** and do not choose among seeds. The dropped rows and the halves of the split test are random, so
  a fault near the limit is found with one seed and not with another; the error rate holds for one seed set beforehand.
- **Rows that belong together** (showers of one particle, hits of one event) need `group_column`. A bin needs
  about 40 groups in each sample, and the tails more: 1,000 groups for a tail of 1%, 100 with `"tail_fraction": 0.1`. A
  tail, threshold or negative share that has too few groups for a test makes the report `inconclusive`.
  - Conditions that vary inside a group, such as the energies of the particles of one event, cannot be matched. Both
    samples must then hold the same groups of conditions, or the bin is not compared.
  - With groups in one sample only, such a report ends as `difference-found` or `inconclusive`: rows and groups cannot be exchanged, so
    the power is not computed. Give the other sample its groups if it has any.
  - The sample with fewer groups can miss a value that whole groups share. With groups in one sample, or 1.5 times as many in one as in the
    other, a difference counts only if chance cannot explain it in this way; otherwise a reason names the feature
    ([rule and power](robustness-and-distribution-shift.md)). More groups in the smaller sample settle it.
  - `"same_group_kind": false` if the groups of the two samples are different things, such as files beside runs. The rule then
    applies at every ratio. By default (`null`) two different column names count as two kinds, which costs
    power, and a note says so: set `true` for runs that only have another column name. The report states the value used.
- **Weights are not used.** The two samples are compared at given conditions, where an event weight has no meaning.
- **Large samples find everything.** With 10⁶ showers a difference can be significant and harmless. Then read the size:
  separation power beside its floor, the distances, the closure of the analysis.

**What it computes, per bin and for all bins together**

- *Decides:* the homogeneity χ² of each feature in bins of equal content, Fisher's exact test for the share of rows in each
  tail, below the threshold and below zero, and the split test of `domain_shift_report.py`
  ([method](robustness-and-distribution-shift.md)). Cuts come from both samples together, so ties and zeros keep the p-values
  valid. Features and split tests get half of the error rate each, with Holm's correction.
- *Describes only:* everything else, with these definitions.
  - Separation power ½ Σ (h₁ − h₂)² / (h₁ + h₂) of normalized histograms, as in the CaloChallenge report (arXiv:2410.21611,
    eq. 39), with its expected value for equal distributions, (B − 1)(1/n₁ + 1/n₂)/4 for B bins.
  - Fréchet distance. Its estimate from a finite sample is biased; arXiv:2211.10295 extrapolates to infinite size from at least
    20,000 rows. A condition bin seldom has them, so the script removes the 1/n term by the jackknife and gives the error of that.
    Features are scaled by their standard deviation in full simulation; `"distance_scale": "reference-max"` scales as the
    JetNet code does. Numbers with different scaling, features or method are not comparable.
  - Kernel distance with the kernel of fourth order that arXiv:2211.10295 recommends, unbiased, from at most 4,000 rows per sample.
    Its error is large when the estimate is large and small when it is small, so an estimate that is too low also has an
    error that is too small. Do not read estimate ± error as a normal interval, nor count standard deviations with it.
  - **Floor.** Two random halves of full simulation show what a distance is when nothing is wrong, but at half the size. For
    equal distributions both distances scale with 1/n₁ + 1/n₂, so the floor is brought to the size of the comparison by this
    factor (`mean`). `quantile_95` comes from the rows of both files dealt out at random at the sizes of the comparison: equal
    samples exceed it in 5% of the cases, also with skewed features. Compare both with `plain` of the Fréchet distance,
    not with its `estimate`, whose floor is 0.
- *Power:* the rows of both files are dealt out at random to two samples of the present sizes, one is distorted, and the tests
  run at the level of the report. Drawing full simulation with replacement instead overstates the power, because a shifted
  copy of the same rows also differs by their finite number.

**What it cannot see:** whether full simulation was used in the training (keep an independent sample), features that are not
in the list, a fault inside a small part of a bin, extremes beyond the 1% tails. Files that share events are recognized by
equal rows when the features are continuous. The statement that a sample may be used for a detector study is hep-detector's.
