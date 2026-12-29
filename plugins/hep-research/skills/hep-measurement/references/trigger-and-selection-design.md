# Designing a Trigger and an Offline Selection Together

The trigger decides which events the offline selection can see, and the offline cuts decide which part of the trigger's turn-on
matters. A design that fixes one side first can waste budget, or have an efficiency that nobody can measure.

How trigger systems behave is in hep-detector's [trigger system design](../../hep-detector/references/trigger-system-design.md),
efficiency methods and figures of merit in [analysis design](analysis-design.md), intervals for efficiencies in
[histograms and efficiencies](histograms-efficiencies.md#efficiencies).

The result is a `trigger-design` artifact (`contracts/schemas/ext_trigger_design.json`). Names in code font are its fields, their
values, or tools; tools named without an owner are in `<plugin root>/skills/hep-detector/scripts/`. A *path* is one trigger selection
with its prescale and output streams. A *prescale* `d` keeps one event in `d`.

## Which tool is enough

- **Offline cuts only.** hep-statistics' `cutflow_optimize.py` is enough when the trigger, its prescales and the event content are
  fixed, every candidate reads the same recorded events, and cuts on trigger variables stay on the plateau. It compares steps of a
  `cutflow/1` document and gives held-out values
  ([commands](../../hep-statistics/references/core-stats-commands.md#cut-optimization-cutflow_optimizepy)).
- **A trigger choice is open** (threshold, logic, prescale, event content, or a cut on the turn-on): rate, live time and efficiency
  change together. Use the steps below with `hep-detector/scripts/trigger_selection_optimize.py`. It judges rate, bandwidth and a minimum
  live fraction of **one** stage. Apply every other limit (computing time, latency, buffers, further stages) **before** the search: leave the
  options that break it out of `search_space`, or give only passing designs as `user-candidates`.
- **`mode`**: `new` designs the whole menu, the set of all paths. `incremental` adds paths to an `existing_menu` that stays as it is.
  The cost of the new paths is the rate and bandwidth of the whole menu with them minus those without them: run `trigger_rate.py` twice.
  The unique rate of one path (`unique_rate_hz`, events that no other path keeps) is not that cost: two identical new paths each have a
  unique rate of 0. `bandwidth_taken_from_existing_Bps` is what the existing paths lose, for example through larger prescales; it is 0 if
  nothing about them changes. In the optimizer the existing menu goes into `fixed_paths`, so budgets are judged with it. Its draft always
  says `new`: set `mode`, `existing_menu` and these two quantities yourself.

Typical cases; state your own:

| Detector | Condition variable | Budget that often binds | Reference that often exists |
|---|---|---|---|
| Collider | luminosity, pileup | accept rate, storage bandwidth, farm time | path of another subsystem, zero-bias, tag and probe |
| Fixed target, beam line | beam intensity, spill structure | dead time, buffer per spill | prescaled minimum-bias path |
| Space, balloon | geomagnetic cutoff, temperature | live time, downlink | prescaled unbiased path |
| Underground, neutrino | noise, season, source runs | storage or remote link | injected waveforms, calibration source, random trigger |
| Streaming readout | beam intensity, channel noise | storage bandwidth, farm time | unreduced fraction, injected waveforms |

## 1. Fix the goal and register it

- **Decide** the estimand, the signal or signal family, the background models, the operating conditions, the budgets and one figure of
  merit. For several signals: the worst one, a weighted sum, or a Pareto front (the designs that no other one beats in every objective).
- **Compute** the expected yield. If the dead time is not negligible, it contains the live fraction `f`, the part of the time in which
  the stage can accept an event, and is a sum over condition bins `c`:

  `Y = sum_c eps_c f(n_c) A_c t_c`

  `eps_c` is the efficiency of trigger and offline cuts together, `n_c` the **input** rate of all triggers that cause dead time, `A_c` the
  signal rate per unit of live time, and `t_c` the **wall-clock** time. `A_c` is cross section times acceptance times the delivered luminosity
  per time or the beam rate and the target particles per area, or flux times acceptance (and transmission where it applies). A recorded
  luminosity, or an exposure from the [correction chain](correction-chain.md), already contains the live time; with it `f` would count twice.
  Choose bins so narrow that the spread of the rate inside them changes `Y` by less than 0.1 of its uncertainty. Test it by computing `Y`
  again with each bin split into finer ones; the difference is `within_bin_term`. If it is larger, split the bins, or use the recorded
  rate `m`, in which `f = 1 - m tau` is linear (non-paralyzable dead time, `eps_c A_c` constant in the bin).
- **Artifact**: `mode`, `conditions.variables`, `conditions.bins[].wall_clock_s`, `graph.stages[].budget` with `headroom` (the free share
  of a budget), `dead_time`, and `objective` (`family`, `figure_of_merit`, `aggregation`, `signals`, `live_fraction`, `registration`).
  `registration` names a decision record of category `selection`, with a full time stamp earlier than the search.
- **Mistake**: `f` at the mean rate. It is biased, and it can select the wrong trigger.

<!-- example: synthetic numbers -->
Synthetic: half of the time is quiet and half is busy, the dead time is 20 us (non-paralyzable), and 3/4 of the signal arrives in the
quiet half. A loose trigger has an efficiency of 0.95 and input rates of 2 and 20 kHz; a tight one has 0.90 with 1 and 10 kHz.

| Trigger | `f` quiet, busy | Yield summed over bins | Yield with `f` at the mean rate |
|---|---|---|---|
| Loose | 0.962, 0.714 | **0.855** | 0.779 |
| Tight | 0.980, 0.833 | 0.849 | **0.811** |

The mean rate selects the wrong trigger. Live fractions:
`coincidence_logic.py dead-time --set dead_time_model=non-paralyzable --set dead_time_s=2e-5 --set input_rates_hz=[2000,20000]`, then with
`[1000,10000]`, and `[11000]` and `[5500]` for the mean rates.
<!-- /example -->

**Check:** The decision record is older than the search, and the sum uses input rates, condition bins and wall-clock time.

## 2. List the choices, with a reference for each

- **Decide** the trigger inputs, the logic, the offline variables and the options for the event content (full, reduced, or online objects
  only). For each trigger condition name the sample that will measure its efficiency, and plan the bias check.
- **Check** that the reference does not cut on the probed variable. Tag-and-probe, bootstrap and injection have their own
  requirements ([methods](analysis-design.md#trigger-efficiency-from-data)). Drop a condition without any possible reference, or
  carry it as a risk: its plan has the method `unknown`, listed in `unresolved_inputs`, a `planned` bias check, a sizing and the reason
  in `notes`. The design then stays unresolved.
- **Seeds**: `seeds` says what may start a path. If the analysis asks for one of them, name it in `required_seeds` of the plan and of the
  offline binding; its cuts then replace those of the other seeds.
- **Special references**: a looser reference that every event of the path fires states `implied_reference` with its own inefficiency.
  Method `subsystem-orthogonal` compares the `subsystems` of path and reference, with their seeds. Method `simulation` needs a bias check on `data`
  (`bias_check.samples`). A path that takes every event (`accept`) is covered by the plans of its seeds.
- **Artifact**: `graph.stages[].inputs`, `graph.streams[]` (`event_content`, `event_size_bytes`), `paths[]` (`logic`, `seeds`, `role`,
  `probed_variables`), `efficiency_plan[]` (`method`, `reference_path`, `bias_check`, `both_fired_rule`). While a bias check is only
  `planned`, the design is `unresolved`.
- **Mistake**: a reference that shares a cut with the probed path, often through its seed; an event content without the quantities that
  the offline cut or the efficiency measurement needs.

<!-- example: XENONnT -->
The software trigger of XENON1T cut long events at a maximum duration, which made some backgrounds harder to estimate. XENONnT stores
everything above the digitizer thresholds: the large signals that any trigger would keep dominate the data volume
(arXiv:2212.11032, pp. 7-8).
<!-- /example -->

**Check:** Every physics path has a plan with a reference, injection or source, and a bias check that is a measurement; any other path is
listed as unresolved.

## 3. Estimate rates on unbiased data

- **Decide** which sample stands for each condition: `zero-bias`, `enhanced-bias-weighted` or `unbiased-stream` data. Rates from `simulation` make
  the design `provisional`; replace them when data exist. `online-monitoring` gives the rates of the running menu only, not of a new path.
  An unbiased path that serves the rates and no efficiency has the `purpose` `rates`.
- **Compute** rates and bandwidth event by event with `trigger_rate.py`: the total from the OR of all paths, the unique rate, and the table of
  fired patterns. Take signal efficiencies of an OR from the decisions of each event too: those of correlated paths do not multiply.
- **Artifact**: `samples[]` (`origin`, `roles`, `release_id`, `observables_read`, `regions_read`), `rate_estimate` (`source_class`, `columns[]`,
  `live_time[]`, `extrapolation`), `exposure_record`, the record of which data the session has seen, and in `paths[].logic`:
  `accidentals`, `channel_independence`, `random_veto_loss`, `veto_self_inefficiency`.
- **Coincidences and vetoes**: state the accidental rate and the loss of good events to random vetoes (`coincidence_logic.py`), and test
  on unbiased data that the channels are independent, for example with a delayed window. Rates from unbiased data already contain the
  accidentals; adding them would count them twice. A simulation without overlaid noise lacks both effects: include them there.
- **Mistake**: a rate sample that holds the blinded region, read without saying so; the sum of the path rates as the total.

**Check:** Each rate has a source class and an uncertainty, and no blinded observable or region was read.

## 4. Search over trigger and offline cuts together

- **Decide** the search space: thresholds, logic, the required number `k` of `n` channels, prescales, event content and offline cuts. A
  step finer than the sample can resolve tunes on noise.
- **Compute** with `hep-detector/scripts/trigger_selection_optimize.py`. Its inputs are the design space, samples with roles, status and
  weights, conditions and prescale columns, budgets, and the objective, which can come from a hep-statistics evaluator. Methods:
  `grid` for few parameters; `nsga2`, a genetic search, for many or categorical parameters and several objectives; `knapsack` to share
  bandwidth among many paths, with an upper limit of the gap to the best value; `user-candidates` to compare proposed menus.
  A design made elsewhere states `other` with a `method_description`, or `none` if nothing was searched: then no evaluation sample, figure of
  merit or objective is asked, only the samples that set the cuts.
- **Prescale columns** map an interval of the condition to one prescale per path (0 switches it off; the tools take integers). Every budget
  holds in every column, but for those in `averaged_over_columns`, which hold for the mean weighted with time.
  The optimizer has no limit on the mean over several columns: entered for each column it is stricter than needed. Leave it out of the
  search, and check the mean for each design before you take it.
  A column can span several condition bins; compute the live fraction per bin. Give the reference paths their share from the start.
- **Offline cuts on trigger variables** stay on the plateau: the whole selected range lies within `delta_plateau` of the plateau value, in every
  bin of the turn-on. To cut on the turn-on, set `turn_on_applied`, correct for the curve, and put its `shape_uncertainty` into the
  figure of merit. Fit: hep-statistics' `efficiency.py turn-on`.
- **A cut on a trained score** is the threshold of a path like any other: the score is a variable of each event, and its cut goes into
  `search_space`. hep-ml trains the score and can give a working point from the ROC curve alone. That curve does not know the
  budget: its false-positive rate times the input rate of the same event mix is the rate of this path alone, before its prescale. It holds
  neither the events that other paths keep anyway, nor prescales, event sizes or dead time. So take the cut from unbiased events
  with the whole menu: the rate of the OR after prescales, in every condition.
  The optimizer has no limit for a single path: if this path has one, compute its rate at each cut with `trigger_rate.py`, and leave
  the cuts that break the limit out of `search_space`.
  Choose the cut on events that did not train the score, and evaluate it on events used for neither. After a new training,
  or if the online version of the score differs, choose it again. Name `model`, `working_point` and `rate_stability_check` in `paths[].score`.
  The optimizer writes the path with the `class` `event` and the `op` `threshold`. Set both to `score` in the design: the check compares
  the cut with `working_point` only for the `op` `score`. This has a price: the check does not compare two `score` nodes, so a `bootstrap` plan
  whose reference is a looser cut on the same score stays `unresolved`. For such a pair keep `event` and `threshold` in both paths, and
  compare the cut with `working_point` yourself.
  List the inputs of the score in `cut_variables` of this node and also in `probed_variables` of the path: a reference that cuts on one of
  them is not independent, and the check refuses it only if `probed_variables` names the input.
- **Artifact**: `optimization` (`search_space`, `method`, `evaluations`, `optimization_samples`, `search_run`), `prescale_columns[]`,
  `offline_binding[]`. The tool writes the offline selection as `cutflow/1` and, with evaluation samples or cross-fitting, a draft
  design; `unresolved_inputs` lists what stays open in it, for example reference paths, efficiency plan, robustness and
  registration. Enter other limits in `graph.stages[].budget`, and what the design uses of them in
  `rate_estimate.columns[].stages[].usage` and again in the columns of every variation (step 6): `cpu_s_per_event` with
  `input_rate_hz`, `latency_s`, buffers, `storage_or_downlink_Bps`. A limit without an entry is not tested.
- **Budgets that differ between columns**: a stage has one budget in the artifact. For each quantity take the column
  with the smallest limit x (1 - headroom) and enter its limit and headroom (with different headrooms: that product as the limit and
  headroom 0), if every column meets it, also in every variation that must hold. Else leave it unresolved and name the optimizer's
  report. Never enter the loosest.
- **Mistake**: the trigger first and the cuts afterwards. The budget then pays for events that the offline cuts remove.

<!-- example: synthetic numbers; LHCb; IceCube DeepCore -->
Synthetic: unbiased events arrive at 1 kHz with a score spread evenly between 0 and 1. Another path keeps 100 Hz of them whatever their
score, and the budget is 300 Hz. The score path alone reaches 300 Hz with a cut at 0.70, but the menu then has 370 Hz. A
cut at 0.80 gives 200 Hz for the path and 280 Hz for the menu.
LHCb divided 1 MHz of first-stage output among 35 selections and 80 signal channels by moving 16 thresholds, with the total rate from
9 million minimally biased events and the thresholds on a grid to avoid tuning on noise. Against thresholds chosen by hand, the
efficiency rose by about 30 % for beauty and 70 % for charm and semileptonic
channels on average, with 200 kHz less output (arXiv:2502.09557, pp. 6-7, 13).
IceCube DeepCore set one goal for trigger, online filter and offline veto together: reject cosmic-ray muons by at least 10^5 and keep
well over half of the contained signal. The satellite bandwidth entered the choice of the filter's cut (arXiv:1109.6096, p. 15).
<!-- /example -->

**Check:** The search read optimization samples only, and every plateau condition and budget was a constraint in
it. Limits that the tool does not know had already restricted the search space. To filter the front afterwards can lose the best design.

## 5. Choose by the registered rule

- **Decide** nothing new. Apply the rule from step 1 to the Pareto front.
- **Compute** the flatness: the figure of merit at neighbouring points relative to the chosen one, on the evaluation sample. On a
  flat optimum a simpler or cheaper design is as good; the rule can say so in advance, and then acts on the front of the optimization
  sample. The flatness is a report, not a second choice. With cross-fitting the tool gives no flatness.
  If no trigger event tests the chosen design, the optimizer names the best design whose limits can be judged, but does not choose it.
- **Artifact**: `optimization.pareto_file`, `selection_rule`, `flatness`.
- **Mistake**: a new rule after seeing the front. If the rule must change, write a new decision record that says what was seen.

**Check:** Another person who applies the rule to the stored front gets the same point.

## 6. Vary the conditions

- **Decide** which variations the design must survive: higher rate or noise, a dead channel, another season, orbit or beam
  structure, and shifts of the online inputs within their measured agreement between data and simulation.
- **Compute** rates, live fractions and targets again for each variation, in every prescale column. Measure the agreement of the inputs with
  `trigger_emulation_check.py online-inputs`.
- **Artifact**: `robustness[]` (`must_hold`, `columns`, `live_time`, `targets`) and `online_inputs`.
- **If a variation fails** that must hold, return to step 4 with tighter budgets or a smaller search space, and with new evaluation events if
  the old ones were looked at (step 8). Do not pick another design from the front by hand.
- **Mistake**: varying only the signal efficiency. A small shift of an energy scale moves the rate of a steep spectrum much more.

**Check:** Every variation with `must_hold` keeps every budget and target in every column.

## 7. Size the references

- **Decide** the target uncertainty of the efficiency per bin from the uncertainty budget of the measurement.
- **Compute** the largest integer prescale, or the smallest unreduced fraction, with `reference_sizing.py`. The unreduced fraction is the random
  part of a stream that is kept without reduction; a streaming or self-triggered stage needs one. Count probes after the offline
  selection, per prescale column, with their background. If the share of the references in the budget changes, return to step 4,
  with new evaluation events if the old ones were looked at (step 8).
- **Artifact**: `efficiency_plan[].sizing`, `paths[].budget_share`, `graph.stages[].unreduced_sample`; once measured, `efficiency_plan[].result`
  (`value`, `uncertainty`, `process`), whose uncertainty is compared with the target.
- **Mistake**: one prescale for all energies. The bin with the fewest probes decides, and a falling spectrum empties the last bins.

<!-- example: synthetic numbers; AMS-02 -->
Synthetic: with 100 000 probes without background and a target of 0.005, the largest prescale is 127 at an efficiency of 0.98 but 27 at 0.90.
An offline cut moved down the turn-on thus needs 4.6 times as many reference events (3600 against 784). Run `reference_sizing.py --input
SIZING.json`, where SIZING.json is `{"width": "standard-deviation", "weight_inflation": 1, "background": {"estimate": "none"}, "columns":
[{"column": "all", "prescale": "search"}], "bins": [{"bin": "lowest", "efficiency": 0.98, "target_sigma": 0.005, "columns": [{"column": "all",
"signal_probes": 100000}]}]}`; then with 0.90.
In an electron and positron analysis with AMS-02 data, unbiased triggers with prescales of 100 and 1000 left six events above about
15 GeV, so the uncertainty there was extrapolated from lower energies; the efficiency is above 0.9999 at 95 % level
(arXiv:2006.13210, pp. 95, 115).
<!-- /example -->

**Check:** Each bin meets its target at the chosen integer prescale, and the references are inside the budgets.

## 8. Evaluate on events that did not choose

- **Decide** before the search between two ways. Either split the events into disjoint optimization and evaluation samples, or cross-fit:
  divide them into folds and evaluate each fold with the design chosen on the others. State the smallest effective size of a fold.
  Cross-fitting uses every event, but leaves uncertainties and flatness `unknown`: the project check, and a `measurement-spec` that
  names the design, then stay unresolved. For a design that a measurement will use, set evaluation events aside if they suffice.
- **Compute** the figure of merit on the evaluation sample, its uncertainty from the finite samples, and the optimism: the value on the
  optimization sample minus the value on the evaluation sample. For disjoint samples the two variances add. Folds share events, and
  when a budget decides between designs a small fluctuation changes the choice: no resampling tried here gave an error that holds, so
  the optimizer reports the uncertainties of a cross-fitted value and of its optimism as `unknown`. If you need them, set events
  aside for an evaluation sample. A cross-fitted value describes the procedure, not the final design itself: the optimizer judges
  budgets and the minimum live fraction on the mean over the folds and reports `feasible` as `not-evaluated`. Name an `event_key`;
  without it, copies of an event cannot be told from equal values.
- **Artifact**: `optimization.evaluation_samples` or `cross_fitting` (`folds`, `minimum_effective_size`, `effective_size`), `optimism`,
  `figure_of_merit_value`, `figure_of_merit_uncertainty`. A value from the sample that made the choice has the status
  `optimization-biased` (in the optimizer's report it is a label).
- **Mistake**: changing the design after a look at the evaluation sample, which is then an optimization sample. Events that give the
  final result are in neither.

**Check:** Optimism has an uncertainty, or `unknown` listed in `unresolved_inputs` after cross-fitting. The quoted figure of
merit comes from the evaluation sample or from cross-fitting.

## 9. Close the loop

- **Decide** the closure test before running it: the synthetic truth, the number of replicas and the tolerance.
- **Compute** with synthetic events of known efficiency that contain background and pass the chosen trigger and prescales. Measure the
  efficiency exactly as planned, and compare with the truth on the analysis population, bin by bin, as pulls (difference over
  uncertainty). The mean pull of `N` replicas is known to `1/sqrt(N)`, to 0.07 for 200.
- **Test the bias check too.** Correlate one reference with the physics path through a hidden variable, such as multiplicity or
  noise: the bias check must see it. With a generator that draws both decisions independently the check cannot fail. A correlation
  that both references share does not show when they are compared.
- **Artifact**: `bias_check.result` with its file, measured on data when they exist. A product of efficiencies over paths, stages or objects needs a
  test of independence (`combination`). The `measurement-spec` names the design in `trigger_design_ref` and the plan entry in
  `corrections[].trigger_plan_ref` (capability `measurement:trigger-design-v1`).
- **Mistake**: closure with the simulation that chose the design, taken as proof for data.

<!-- example: NA62 -->
NA62 multiplies the efficiencies of two trigger levels. It tested their independence with a muon control sample taken with the signal
trigger and with the minimum-bias trigger, and took the difference of up to 5 % as an uncertainty (arXiv:2103.15389, p. 12).
<!-- /example -->

Then run `contracts/validate.py`, and the project check, which also reads the decision, exposure and rate files:
`python3 "<plugin root>/contracts/trigger_design.py" check --root PROJECT --artifacts DIR --decisions DIR --exposure FILE`.

**Check:** The plan gives back the known efficiency, a planted correlation is found, and both commands end without errors or unresolved findings.
After cross-fitting only the flatness and the two uncertainties of steps 5 and 8 may stay unresolved, with the finding on
`objective.live_fraction` that follows from them; do not delete these fields.

## Sources

Pages are PDF page indices of the arXiv file. All read 2026-12-27 in the passages cited.

<!-- example: apparatus sources -->
- T. Evans, C. Fitzpatrick, J. Horswill (LHCb trigger), arXiv:2502.09557. IceCube, arXiv:1109.6096. XENON, arXiv:2212.11032.
- NA62, arXiv:2103.15389. N. Zimmermann (AMS-02 data), thesis, RWTH Aachen (2020), arXiv:2006.13210.
<!-- /example -->
