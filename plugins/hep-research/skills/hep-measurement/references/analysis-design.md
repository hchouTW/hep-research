# Analysis Design, Data Quality, and Blinding

## Write the measurement spec

The skill has one spec format, the JSON `measurement-spec`: copy `<plugin root>/skills/hep-measurement/assets/measurement_spec.template.json` and fill it with the field guide [measurement_spec.template.md](../assets/measurement_spec.template.md). It covers collider, cosmic-ray and neutrino normalization kinds. Start with the estimand in one sentence (quantity, species or process, variable and range, level, frame, what is held fixed), then the observable, period, selections, backgrounds, corrections, systematics and blinding. For signal strength, document the reference cross section and branching ratio. Inference settings (parameter of interest, test statistic, confidence level) are not part of the spec: they belong to hep-statistics. Experiment conventions live in the bound profile (an experiment profile may have its own spec format and auditor).

Keep unknown physical inputs `unknown` or `not-provided` and list them in `unresolved_inputs`. Independent exploration may continue, but reported yields and inference require sourced inputs. Synthetic demonstrations may define arbitrary values if both files and reports label them synthetic.

## Event and object definitions

Physics rules any pipeline must implement (code patterns: [analysis data pipelines](../../hep-computing/references/analysis-data-pipelines.md)):

- **Stable event keys.** Identify events by run, luminosity block (or time) and event number, plus dataset or production identity for simulation; compare outputs by these keys, never by row index.
- **Duplicates across streams.** An event recorded in several data streams is counted once; remove duplicates before any yield.
- **Signed weights.** Keep generator weights signed through every step and normalize with the signed pre-skim sum ([weights and normalization](weights-normalization.md)).

Record run/luminosity-block/event identification, duplicate removal across data streams, data-quality flags, certified run/luminosity selections, and luminosity sources. A repeated event in different streams must not be counted twice. MC event identifiers may not be globally unique: include dataset, file, or production identity as needed.

Specify identification, isolation, kinematic acceptance, overlap removal, primary-vertex selection, pileup mitigation, and trigger matching. Correcting before ordering and ordering before correcting can give different results; follow the formal object definition. Use wrapped differences for azimuthal angles and distinguish pseudorapidity from rapidity. Document energy and momentum units.

Check era-dependent trigger menus, prescales, turn-ons, plateaus, and OR/overlap logic. Do not multiply efficiencies of correlated trigger paths as though they were independent. MC trigger scale factors must match the selection, run period, and object requirements.

## Trigger efficiency from data

- **Orthogonal reference trigger (collider).** Measure the efficiency of the signal trigger on events recorded by a
  trigger that does not depend on the probed quantity (a muon trigger for a jet or missing-energy trigger), with the
  offline selection applied: `eps = N(reference and signal trigger) / N(reference)`, binned in the offline variable.
- **Bootstrap.** For a high threshold, chain the efficiencies: `eps(T2) = eps(T2 | T1) x eps(T1)`, each measured where
  the looser trigger T1 (often prescaled) is itself efficient or measured. The chain holds only when T2 implies T1
  (nested triggers, e.g. the same seed with a higher threshold); otherwise `eps(T2) = P(T1 and T2) + P(T2 and not T1)`
  and the second term is measured or shown to be zero.
- **Unbiased or prescaled samples (space and fixed-target instruments).** A minimum-bias or unbiased trigger recorded
  with a prescale p gives `eps = N(unbiased and physics) / N(unbiased)` on the recorded events; the prescale cancels in
  the ratio, but every rate or exposure computed from the unbiased stream is multiplied by p, and the unbiased sample's
  own selection (its acceptance, a different detector requirement) must be applied to both numerator and denominator.
- **Trigger-bias checks.** The reference must not bias the probed variable: compare two different references, check the
  efficiency versus variables the reference could correlate with (multiplicity, pileup, time), and use exact binomial
  intervals near 0 or 1 (hep-statistics, or `core/stats/tail_estimation.py`).

Worked example (synthetic): an unbiased stream with prescale 100 records 2000 events, 1900 of which also fire the
physics trigger: eps = 0.950 with a 68% Clopper-Pearson interval of about [0.945, 0.955]; the unbiased stream stands for
200000 triggers. A bootstrap with eps(T2 | T1) = 0.90 and eps(T1) = 0.98 gives eps(T2) = 0.882.

## Regions and categories

Signal regions (SRs) drive signal inference, control regions (CRs) constrain backgrounds, and validation regions (VRs) test extrapolation. A sideband is a specified interval in an observable; it is not automatically background-only. Record region membership and test exclusivity. Events may appear in multiple diagnostic plots, but not in independent Poisson channels without accounting for overlap.

Choose binning using resolution, MC statistics, background stability, systematic uncertainties, and expected sensitivity. Use simulation, independent optimization samples, or Asimov data to set the strategy. Avoid repeatedly changing categories after examining signal-sensitive observations.

## Selection optimization without bias

- **Figure of merit, chosen before optimizing.** `s / sqrt(s + b)` for the statistical precision of a signal yield
  that will be measured (an established signal), not for discovery; for discovery sensitivity the Asimov significance
  `Z_A = sqrt(2 ((s + b) ln(1 + s / b) - s))` at any counts (at s = 10, b = 1 it is 5.7 where `s / sqrt(s + b)` gives
  3.0); it reduces to `s / sqrt(b)` only for s << b
  ([Cowan et al. 2011, arXiv:1007.1727](https://arxiv.org/abs/1007.1727), Sec. 5.1);
  the Punzi figure `eps_s / (a / 2 + sqrt(b))` when the signal rate is unknown and the goal is discovery at a
  significance of a sigma ([Punzi 2003, arXiv:physics/0308063](https://arxiv.org/abs/physics/0308063)). `s / sqrt(b)`
  overstates the sensitivity at small b.
- **Optimize on samples that are not measured.** Use simulation, sidebands or control regions, or an independent
  (disjoint) part of the data, and record which events were used. Optimizing on the events that give the result is
  biased unless a pre-designed procedure removes the bias, such as cross-fitting or k-fold where each event's selection
  is fixed without it ([hep-ml splits](../../hep-ml/references/ml-analysis.md#splits-and-leakage); for a reweighter,
  [backgrounds](backgrounds.md)); validate that procedure (for example on toys) before relying on
  it. Keep three uses apart: independent performance evaluation, method selection, and the formal inference.
  hep-statistics' `cutflow_optimize.py` computes these figures of merit on a `cutflow/1` cutflow, labels a choice
  evaluated on its own sample `optimization-biased`, and gives held-out and K-fold values (and an approximate
  bootstrap correction)
  ([command reference](../../hep-statistics/references/core-stats-commands.md#cut-optimization-cutflow_optimizepy)).
  That covers offline cuts only. When a trigger threshold, logic, prescale or event content is open too, optimize both
  together under the budgets: [trigger and selection design](trigger-and-selection-design.md).
- **Fix the outcome of the optimization** (cuts, categories, binning) before unblinding, and treat later changes with
  the change-review procedure (`review_analysis_change.py`).
- **Choose the blinding mode for what it must hide.** Masking bins, removing events, a hidden common offset and a
  hidden common scale each conceal one feature and keep others (`core/blinding/README.md`): an offset leaks through
  physical boundaries and integer counts (offsets on counts are refused), a scale through scaled counts and unscaled
  companions, a removal through totals shown elsewhere. Run on real data, preparation is the data custodian's
  (`contracts/release_prepare.py`), and `core/blinding/residual.py` checks some of what a prepared release can still
  give away (advisory and partial: an empty result is not proof that nothing leaks).
- **Record what was seen.** The custodian's exposure record (`exposure_record.json`: which releases reached which
  session or relay, and the kinds of data seen) is the source of the `data_exposure` state: give it to
  `review_analysis_change.py --exposure-record` and
  `adapters/batch-schedulers/batch_campaign.py freeze --exposure-record`, and record each analysis decision in a
  decision record bound to the exposure entries seen (`contracts/lineage.py`). A missing record is `unknown`, never
  `unexposed`, and a new session does not reset exposure. In a protected project the blinding tools and the change
  review check the protected inputs first and refuse when they cannot be established.

Worked example (synthetic): s = 10, b = 100 gives `s / sqrt(s + b)` = 0.953 and `Z_A` = 0.984; with a signal efficiency
of 0.5 and a = 3, the Punzi figure is 0.5 / (1.5 + 10) = 0.0435.

## Detector configuration changes (eras)

A detector that changes during data taking (a layer added, a trigger or readout upgrade, a recalibration, a new
reconstruction release, a change of operating conditions) splits the data into eras. Each era can have its own
acceptance, efficiencies, resolution and response, so the design names the eras before any result:

- **Declare them in the spec.** `eras: [{id, start, end, kind, source}]`, with `kind` one of `configuration`,
  `calibration`, `software`, `operating`, and `source` the run log, logbook entry or evidence id that fixes the
  boundary. Optional: `corrections` (effect ids determined for that era), `shared_corrections` (corrections shown to hold
  across eras, with their evidence), `versions` (reconstruction, calibration).
- **No bin crosses a boundary.** A period or time bin that straddles an era boundary mixes two responses into one
  number; split it at the boundary (`era.bin_straddles_boundary`, an error in the review).
- **Corrections per era.** Every correction is either determined for each era or shown to be valid across eras
  (`era.correction_missing`).
- **Correlations across eras.** Each systematic says whether it is correlated, uncorrelated or partially correlated
  across eras (`systematics[].era_correlation`; `era.correlation_undeclared`). A common calibration is usually
  correlated, a per-era efficiency fit uncorrelated; the scheme is evidence for hep-statistics.
- **One processing.** Eras processed with different reconstruction or calibration versions differ for software
  reasons too; reprocess, or declare the change as its own `software` or `calibration` era (`era.version_mismatch`).
- **Combine afterwards.** Check that the eras agree where no physical change is expected before combining them
  (split consistency and the multi-era joint fit belong to hep-statistics: `split_consistency.py`, and "Joint fits of
  several periods" in its time-series reference); a monitored quantity that drifts within an era is a stability
  question for hep-detector.

`review_measurement_spec.py` runs the boundary check whenever the spec declares eras and the other three only when it
declares two or more; specs without eras are reviewed as before.

## Look-elsewhere at the design stage

A search over masses, energies, positions, time windows or catalogs tests many hypotheses; the global significance
depends on how many, so the trials are part of the design, fixed before unblinding:

- Fix the scan grid (range, step or resolution-matched spacing) and every dimension that will be scanned, and write
  them into the plan; adding a dimension after seeing the data adds trials that cannot be counted honestly.
- Decide how the global p-value will be computed (toys of the full scan, or an asymptotic bound for a correlated
  scan) and which local significance is reported next to it. The computation belongs to hep-statistics
  ([look-elsewhere](../../hep-statistics/references/inference-recipes.md#look-elsewhere-global-significance-of-a-scan),
  `skills/hep-statistics/scripts/look_elsewhere.py`; for toys of a complete procedure, the EXPERIMENTAL
  `global_significance.py` in the "Toys, coverage, and trials" section there); the spec records the grid and the
  method.

Worked example (synthetic): a local p-value of 1.0e-3 in a scan of 50 independent windows has a global p-value of
`1 - (1 - 1.0e-3)^50` = 0.0488, about 1.66 sigma instead of 3.09; correlated windows give fewer effective trials, which
only toys or the asymptotic bound can tell.

## Blinding

Define the mask by region, observable interval, and category. Real data arrive as a released blinded derivative, prepared by the data custodian outside the agent session; the agent never reads the unblinded values. In-code masks are defence in depth on such inputs, and the method for synthetic data: filter at read time, or set blinded bins to NaN before plotting, ratio or pull computation. Drawing a shaded box over plotted data does not blind it, so check the rendered output shows no observed points in the region. Uncertainties, ratios and pulls are computed on the blinded data or withheld, never from the unblinded values. A pre-unblinding check of a blinded region uses simulation, Asimov data, or control and validation regions. Apply it to plots, yield tables, ratios, pulls, debug output, caches, and notebook displays. Store Asimov/expected results separately from observed results. Do not use the actual SR count to optimize the supposedly blinded model.

Under applicable collaboration rules, record the frozen commit, model, diagnostics, and unblinding conditions. Never unblind in the agent session: an authorized person does it outside the session once the applicable requirements are satisfied; do not invent approval requirements for unrelated routine work. If an unblinded input reaches the session, stop, report it, and do not use or optimize against it.

## Completion criteria

Definitions map to configuration or code; the input manifest is complete; units, triggers, luminosity, region overlaps, and masks are verifiable. Explain which conclusion each missing input prevents, rather than giving only generic caveats.

<a id="naming-n7"></a>
### Naming: samples, datasets and run ranges (N7)
- **Extractor:** `extract_names.py --surface N7` (hep-measurement; inputs: the sample column of yield tables, measurement-spec eras, dataset-record ids; a dataset_id of a bound profile's dataset record is official, C4)
- **Entity kinds and level floors:** generated from `contracts/naming/surfaces.json`, not restated by hand:

<!-- naming-kinds:N7: generated from contracts/naming/surfaces.json by contracts/naming_registry.py sections; do not edit -->

| Kind | Level floor | Format | Rename policy |
|---|---|---|---|
| `internal_alias` | C1 | — | matrix |
| `run_range` | C1 | — | matrix |
| `dataset` | C2 | — | matrix |

<!-- /naming-kinds:N7 -->

- **The name must say:** the physics process or data stream, the period and the selection stage (`ttbar_powheg_2018`, `data_2017B`); an official dataset name is used as written and aliased, never renamed
- **Rename policy:** matrix; official dataset names are C4 (`source: external`)
- **Rules:** see the registry for surface N7 (`naming.common.*`, `naming.n7.*`, `naming.cross.*`)
- **Good / bad:** `dy_m50_2018`, `pass7_2011_2016` / `sample2`, `mc_new`

Procedure, levels and report: [semantic naming charter](../../hep-computing/references/semantic-naming.md).

<a id="naming-n8"></a>
### Naming: selections, cutflows and regions (N8)
- **Extractor:** `extract_names.py --surface N8` (hep-measurement; inputs: measurement-spec selections and background control regions, the region column of yield tables)
- **Entity kinds and level floors:** generated from `contracts/naming/surfaces.json`, not restated by hand:

<!-- naming-kinds:N8: generated from contracts/naming/surfaces.json by contracts/naming_registry.py sections; do not edit -->

| Kind | Level floor | Format | Rename policy |
|---|---|---|---|
| `selection` | C2 | — | matrix |
| `region` | C2 | — | matrix |

<!-- /naming-kinds:N8 -->

- **The name must say:** what the region selects and what it is for: signal, control or validation, and the defining cut (`sr_2mu_high_mass`, `cr_ttbar_emu`)
- **Rename policy:** matrix
- **Rules:** see the registry for surface N8 (`naming.common.*`, `naming.n8.*`, `naming.cross.*`)
- **Good / bad:** `sr_dimuon_mass_gt_500`, `cr_ttbar_emu` / `region1`, `sel_final`

Procedure, levels and report: [semantic naming charter](../../hep-computing/references/semantic-naming.md).
