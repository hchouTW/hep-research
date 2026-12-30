# What each trigger-design rule reads, and what happens when it is not there

Table for the reviewer of `contracts/trigger_design.py` (contract `trigger-design/1`). It is checked by
`tests/contracts/test_trigger_design_omissions.py`: the test removes and renames every field, list item and id of every
passing fixture, one at a time, and accepts silence only for the edits in its list `REVIEWED`, each with a reason.

How to read the columns:

- E error, U unresolved, W warning; the finding code follows without its prefix `trigger_design.tdN_`.
- **Absent**: the field or block is left out. **Unknown**: it holds the marker `'unknown'`. For every rule, an unknown that
  `unresolved_inputs` does not list by its full path (`paths[6].budget_share`, with or without `$.extension.`, or as a JSON pointer) is E
  `unresolved_not_listed`; the name of the field alone lists nothing; a listed one is U `input_unresolved` (W inside the
  accidental, channel-independence and veto-loss fields). The column gives what the rule adds.
  An unknown is never an error (one exception in "Known limits": an unknown rate behind two stages).
  It hides no error that does not depend on it: `tests/contracts/test_trigger_design_right_designs.py`
  sets every field that may be unknown, alone and together with the others of its object, in every passing design. Ids and
  references are names, so the schema refuses `'unknown'` there, except for `reference_path`; variable names may be unknown.
- **Off**: a path is off in a column when its prescale there, or that of every seed, is 0. Where nothing is accepted nothing is
  demanded: no rates, tables, usage, live times or live fraction of a stage whose paths are all off, no pattern, unique rate or
  accidentals of a path that is off. When an unknown prescale decides whether something is off, the demand is U.
- **Unlinked**: an id, variable or window that matches nothing. For every rule an id that is absent from its table is E
  `td0_unresolved_id`, and TD1 to TD13 do not run until it is repaired.
- **Repeated**: an id, a row with the same key, or an item of a list of names that is used twice is E
  `td0_duplicate_id`, `td0_repeated_row` or `td0_repeated_item` everywhere. The column gives what is particular.
- **Other file**: the number or list also stands in another file. For every file, a changed hash is E `file_hash_mismatch`, a
  missing one E `file_missing`, one outside the root E `file_outside_root`; these three need the project check.
- Under the label `illustrative` the findings of TD1, TD2, TD4, TD5, TD7, TD8, TD10, TD11 and TD12, and every U for an absent
  field, are W; TD6 and TD13 do not apply.
- A dash means that the case cannot occur.
- Codes that only compare two numbers that are both there (`budget_exceeded`, `target_not_met`, `off_plateau`, `margin_not_kept`,
  `bound_too_small` and similar) are not listed.

## Single-file rules

| Rule | Reads | Absent | Unknown | Unlinked | Repeated | Other file |
|---|---|---|---|---|---|---|
| TD0 stage order | `graph.stages[].after` | one stage without it: it is the first; two, or one next to a stage with `[]`: U `stage_order_not_stated` | not allowed by the schema | cycle E `cycle`; stage without path, input and output W `stage_not_connected` | general | - |
| TD0 seeds | `paths[].seeds`, `stage`, `after` | U `seeds_not_stated` when a stage before has paths; without such a path no seed is possible. `[]` names no particular seed: every path of the stages in `after` is one, and a stage without paths passes on what reaches it. TD0 output, TD1, TD2, TD5 and TD8 then treat them as named | not allowed | seed in no stage before: E `seed_not_upstream`; seed before a stage in between that has paths U `seed_skips_stage`; cycle E `cycle` | general | - |
| TD0 output | `paths[].streams`, `seeds`, `role` | physics path without a stream, also through later paths: E `no_output_stream`; other roles W | not allowed | general | general | stream lists of the rate table: TD3 |
| TD0 cover | `conditions.variables`, `conditions.bins`, `prescale_columns[].intervals` | limits of a variable E `condition_interval`; an interval or limit left out means the whole range, and an overlap is then E `condition_overlap`; an uncovered range E `condition_gap` | U; the known edges are still checked, and an overlap for every value of the unknown edge is E `condition_overlap` | interval of an unknown variable, or a category the variable has not: E `condition_interval` | general | - |
| TD0 logic | `logic.op` and the fields of the operator | `terms`, `k`, `n`, `veto`, `variable`, `comparison`, `value`: E `logic_incomplete`; parameters of window multiplicity, external and random, model and working point of a score: W `logic_parameter_not_stated` | TD0 silent, the rule that needs the number reports | `veto` elsewhere than on k-of-n, coincidence-veto or the whole logic of a path with seeds: E `veto_not_allowed`; `accept` with another field, or inside a logic: E `accept_with_condition`; score cut and `working_point` differ: W `working_point_differs` | equal terms of a coincidence, or a number of terms that is not n: W `terms_incomplete` | - |
| TD0 names and units | every variable name in logic, probes, chain and bindings; `unit` of thresholds | one threshold of two without its unit: E `unit_differs` | an unknown unit is not compared | names that differ in case or separators only: W `variable_spelled_differently` | - | - |
| TD0 mode | `mode`, `existing_menu` | incremental without the menu: E `existing_menu_missing` | - | general | general | - |
| TD0 required seeds | `required_seeds` of plans and bindings; for the entry they take the place of the seeds of that path | the seeds of the path count | not allowed | seed that is no possible seed of the path, or a path that is not of the entry: E `required_seed_not_possible`. Direct seeds only: a seed of a seed cannot be required. Required seeds that are off in every column W `physics_path_switched_off`; in some that the sizing or the rates count W `required_seed_switched_off` | general | - |
| TD1 plan | `efficiency_plan[].path`, `role`, `probed_variables`, `logic` | plan E `plan_missing`; for a path with `accept`, that of a seed that cuts (none is asked where unselected events reach the path; beside a physics path among its seeds, named or not, seeds of other roles do not count, nor do seeds that are off in every column; a seed with a plan ends its branch). A plan of its own measures the cuts of these seeds, and its reference is compared with them; probes E `probed_variables_missing`; logic U `path_logic_not_stated`; variables of an opaque node (score, external, window multiplicity, k-of-n without terms) U `path_cuts_not_stated`, also for a seed that is no physics path | general | cut without a probe, of the path or of a seed that is no physics path and that no plan measures, W `cut_not_probed`; probe without a cut, seeds included, W `probed_not_cut` | several plans of one path: each is judged | - |
| TD1 reference | `method`, `reference_path`, logic of the reference and of all its seeds, `both_fired_rule`, `streams` | reference E `reference_missing`; for tag-and-probe U `tag_path_not_stated`; logic or cut variables of the reference or a seed U `reference_cuts_not_stated`; rule W `both_fired_rule_missing`; own stream W `reference_not_written` | U | common variable, any node and any seed that some column does not switch off, those of `[]` included: E `reference_not_independent`; reference equal to the path E `reference_missing` | - | - |
| TD1 looser reference | `implied_reference`; logic of path and reference with their seeds, in every column as for a bootstrap | the reference is judged as an independent one; inefficiency or its uncertainty E `reference_inefficiency_missing` | U | path that accepts what the reference rejects E `reference_not_implied`; same logic E `reference_not_looser`; own inefficiency 1 E `reference_loses_all`; conditions that are no threshold decide U `implication_not_decided`; with a method that has no such reference W `implied_reference_not_read` | - | - |
| TD1 subsystems, shared seeds | `paths[].subsystems` for `subsystem-orthogonal`; seeds of path and reference | W `subsystems_not_stated` | U | part in the path, or in a seed of it that has no plan and does not seed the reference, and in the reference or a selecting seed of it E `subsystem_shared`; seed of both that is no physics path, selects, and has no plan W `shared_seed_not_measured` | general | - |
| TD1 tag and probe, injection | `tag_and_probe`, `injection` | E `tag_and_probe_missing`, `injection_missing`; the rate may be `not-applicable` | U | event fired by the probe or by either: E `probe_fires_event` | - | - |
| TD1 bootstrap | `chain`; logic and `score` of path and reference with their seeds, evaluated in every prescale column as the events that each accepts (next section); `prescale`, `prescales`; `probed_variables` | chain E `chain_missing`; non-nested term E `non_nested_term_missing`; logic, or cut variables of an opaque node, that decide the answer U `chain_not_decided` | U; two unknown values are never equal; an unknown prescale of a seed U only when the answer depends on it | reference that reaches no value of the chain variable beyond those of the path E `reference_not_looser`; `nested: true` against the logic: `chain_not_nested`, E when the reference misses events by their value of the chain variable or a probed one, W when by another cut or seed, U when an opaque condition leaves that open; the finding names the columns; E and U of columns that a sizing by column does not count: one W `column_not_counted` | equal cuts count once | - |
| TD1 emulation | `online_inputs.emulator_agreement[].path` | W `emulator_agreement_missing` | - | general | general | - |
| TD1 bias check | `bias_check.status`, `result`, `file` | E `bias_check_missing`, `bias_check_result_missing`; planned U `bias_check_not_run` | U | above three standard deviations W `bias_check_significant`; method `simulation` without a sample of origin data in `bias_check.samples` E `bias_check_not_on_data`; with the status `synthetic` a synthetic sample that `sizing.samples` does not name stands for data | - | general |
| TD1, TD2 switched-off path | `prescale`, `prescales`, seeds | default 1, W `prescale_not_stated` when neither the path nor a column states it; a prescale above 1 in some columns only W `prescale_assumed` | U | physics path off in every column W `physics_path_switched_off`; reference off in every column, or in one where a path it measures runs and the sizing counts probes, E `path_switched_off`; where the path runs and the sizing counts nothing W `column_not_measured` | - | rate table: TD3 |
| TD2 budget share | `budget_share` of every path, `budget.rate_hz` and the rates of its stage | of a reference or unbiased path E `budget_share_missing`, also for 0, but not for `accept` without a prescale | U | reference or unbiased path that no plan uses U `path_not_sized`, unless its `purpose` is `rates`; that purpose and a plan that uses it E `purpose_differs`; a purpose of another role W `purpose_not_read`; shares of a stage above 1 in sum E `budget_shares_above_one`; share below the rate of the path W `budget_share_below_rate` | - | - |
| TD2 sizing, one share | `sizing.prescale` or `unreduced_fraction`, `bins[].signal_probes`, `efficiency`, `target_sigma` | sizing E `sizing_missing`; a part of the form, or both forms, E `sizing_incomplete` | U | share above the kept share of the reference in any column E `prescale_larger_than_sized` | general | - |
| TD2 sizing by column | `sizing.bins[].columns[]`: `column`, share, probes, backgrounds | as above, for every column; a column left out counts no probes, the stricter case | U | share against that column alone, a switched-off one included when it counts probes: E `prescale_larger_than_sized` | column twice in a bin: E `repeated_row` | - |
| TD2 background | `background_estimate`, `background_pass`, `background_fail`, `sideband_width_ratio`, `fitted_background_variance` | counts without an estimate, an estimate without counts, ratio or variance: E `sizing_incomplete`; no estimate in tag-and-probe U `background_not_stated` | U | - | - | - |
| TD2 samples and weights | `sizing.samples`, `weight_inflation`, source class of the rates | samples U `sizing_samples_not_stated`; inflation for weighted samples W `weight_inflation_not_stated` | U | general | general | - |
| TD2 kept share | `kept_shares`, prescales of the path and all seeds | several seeds, or `[]` behind several paths, and the answer depends on the mixture: U `kept_share_not_stated` | U | stated share above the largest possible E `stated_share_too_large` | - | - |
| TD2 result | `efficiency_plan[].result` | the whole: silent, not measured yet; uncertainty U `result_uncertainty_not_stated`; process W `result_process_not_stated` | U | uncertainty above the largest target of the sizing W `result_above_target`; uncertainty 0 W `result_uncertainty_zero` | - | - |
| TD3 stage without paths, or with a path that takes everything (`accept`, prescale 1, no running seed left out) | `or_rate_hz`, `bandwidth_Bps` of the stage and of those in `after`; for the path the event rate only, and its patterns | its own entry: with one stage before it the rates are those of that stage; rates of a stage before it U `inflow_not_stated`, with a path silent; no table is asked of a stage without paths | not compared; the marker is reported. An unknown prescale or rounding that decides U | below the largest or above the sum of what feeds it E `passed_rate_differs`; so are patterns without the path that takes everything. Two counts pass, see "Rates behind a stage with dead time"; a live fraction that is not known and decides U | - | - |
| TD3 totals | `or_rate_hz`, `bandwidth_Bps`, `paths[]`, `pattern_table`, prescales, streams | estimate E `rate_estimate_missing`; table E `pattern_table_missing`; stream bandwidths or prescale model where needed E `table_incomplete`; unique rate of a new path E `unique_rate_missing` | U | total or path rate that the table does not give E `or_rate_mismatch`, `bandwidth_mismatch`, `path_rate_mismatch`; without a table, a path rate above the stage rate E `path_rate_mismatch`; pattern of several streams without `stream_bandwidth_Bps` W `stream_bandwidth_not_stated`; bandwidth taken from the existing paths above that of the stage E `bandwidth_taken_too_large` | set of paths twice E `pattern_repeated` | next section |
| TD3 menu | paths of the stage against the paths of the table, inline or, in the project check, in a file | path in no pattern E `table_paths_missing`, unless it is off in the column | - | path of another stage E `unresolved_id`; rate after prescales of a switched-off path, or in raw bits of a path whose seeds are all off, E `switched_off_path_fires`; not in raw bits if the prescale of the path itself is 0 or unknown: at 0 it adds nothing to the totals, and an unknown one is reported with the totals | - | E `table_other_menu` in both directions |
| TD3 uncertainties | `*_uncertainty_*`, `extrapolation` | W `rate_uncertainty_not_stated` | general | - | - | - |
| TD4 budget | `budget`, `headroom`, rates and `usage` of every column | budget U `budget_not_stated`, and without rates U `stage_rates_not_stated`; headroom E `headroom_missing`; column E `column_missing`; usage of a limited component E `usage_missing`; limit of a given usage W `usage_without_limit` | U | the recomputed totals decide, not the declared ones | general | the project check judges the budgets again with the totals of the opened tables |
| TD4 averages, threads | `averaged_over_columns`, `conditions.bins[].wall_clock_s`; `threads_per_core` | the limit holds in every column; time of a column, or a bin in two columns, U `column_time_not_stated`; one thread for each core. Rates are those of the live time of the stage, so `rate_hz` and `bandwidth_Bps` are multiplied with its live fraction; where this is not known, a mean above the limit is only an upper value, U | U | average of a limit that is not stated E `averaged_limit_missing`; threads without `farm_cores` W `threads_not_read` | general | - |
| TD4 stage inputs | `usage.input_rate_hz`, `live_time[].input_rate_hz`, OR rates of the stages in `after` | the comparison is not possible; the field itself is needed by `farm_cores` and the live fraction, which report it | general | W `input_rate_differs`, `output_above_input`, `dead_time_rate_too_low` | - | - |
| TD4 live fraction | `dead_time`, `live_time[]` | model U `dead_time_not_stated`; time constant or target E `live_fraction_target_missing`; bin, or its `live_fraction` for the models simulated, measured and throttled, E `live_time_missing` | U | general | general | - |
| TD4 variations | `robustness[]`, `must_hold`, `targets[]` | block U `robustness_not_stated`; no numbers U `variation_without_numbers`; no rates or no live times at all W `variation_not_complete`, some columns or bins only as for the estimate; `must_hold` counts as true. With `must_hold` false a budget, live fraction or target is W at most, and so is everything that is open in the variation, but for `variation_without_numbers` and an unknown `source_class` of one of its columns: TD10 judges the classes of all blocks together, U `input_unknown` at `rate_estimate.source_class`. Rates that contradict each other (TD3) stay E | U | general | general | - |
| TD5 link | `variable`, `trigger_variables`, `paths` of a binding; cuts of the bound paths and their seeds, every node | block U `offline_binding_not_stated`; no link U `binding_not_linked`; `[]` states that there is none; `paths` left out means every physics path | U | listed variable that no bound path cuts on U `binding_not_linked`; cut of a physics path or of its seeds that no binding of that path follows: E `variable_not_bound` when any binding states an offline cut on the variable, else W | general | - |
| TD5 required seeds | `required_seeds` of a binding and of the plans of its paths | in one of the two W `required_seeds_differ` | not allowed | the same | general | - |
| TD5 plateau | `turn_on`, `analysis_range`, `cut`, `plateau_threshold`, `plateau_end`, `delta_plateau`, `turn_on_applied`, `shape_uncertainty` | curve or range E `turn_on_missing`; model W `turn_on_model_not_stated`; threshold W `plateau_threshold_not_stated`; one of two sides U `plateau_side_not_stated`; reason or shape uncertainty E | U | curve shorter than the range E `curve_incomplete`; cut outside `analysis_range` E `cut_outside_range` | general | - |
| TD6 samples | `optimization_samples`, `evaluation_samples`, `cross_fitting`, sample files and roles | block E `optimization_missing`; samples of a search E `search_samples_missing`; with the method `none` only W `cut_samples_not_stated`; file of a data sample U `sample_file_not_stated`, of another W | U | sample in both sets E `samples_not_disjoint`; measurement sample E `measurement_sample_used` | one file under two ids is one sample | general |
| TD6 search record | method, search space, evaluations, selection rule, Pareto file, optimism, flatness, value and uncertainty of the figure of merit | W `search_not_stated`; optimism or uncertainty after cross-fitting U `cross_fitted_value_not_stated`; description of the method `other` U `method_not_described` | general | method `none` with any of these E `search_stated_without_search` | general | general |
| TD7 | `accidentals`, `channel_independence`, veto losses of every k-of-n and coincidence-veto node, at any depth; rate and treatment in `accidentals` of a window multiplicity | E `statement_missing`; a majority without any of these, in a path of class event or score, W `window_not_stated`; losses for every node with a `veto`; uncertainty or file of the test W `test_not_documented`; validity variable E `validity_variable_missing` | W | logic and accidentals with two windows, channel by channel when they are lists, W `window_differs`; a list without one width for each channel (`n`, else the number of terms; for a coincidence-veto whose only term is a majority, the `n` of that majority), or for hits in a window, E `windows_not_by_channel`; `random_veto_loss` 1 E `veto_rejects_all`; `sliding-window` or `control-count` on another node than a window multiplicity E `window_multiplicity_only`; 'and' with a window W `window_without_coincidence` | - | general |
| TD8 | stage kind, `streaming`, self-trigger paths, `unreduced_sample`, its plan and trigger; in every prescale column in which the stage runs: share that the sizing assumes <= fraction <= share that the random trigger keeps | sample E `unreduced_sample_missing`, not for a streaming stage without paths, whose running paths all have `accept`, or in which one `accept` path takes everything that reaches the stage in every column (prescale 1, no running seed left out), where it may be stated and is then judged; a stage that takes everything and writes smaller events than it reads W `events_made_smaller`; `streaming` of a software stage that no stage feeds W `streaming_not_stated`; neither `fraction` nor `columns`, or both, E `fraction_not_stated`; one `fraction` with a random trigger whose kept shares differ, or a running column left out of `columns`, U `fraction_by_column_not_stated` | U, the other columns are judged | plan without a sizing E `fraction_not_sized`; fraction below the sizing E `fraction_too_small`; above what the trigger keeps, also where the stage runs and the trigger is off, E `fraction_not_kept`; either is U in a column in which an unknown prescale decides whether the stage runs; with one `fraction` not where TD2 already gives an error for the trigger that is off | column twice E `repeated_row` | - |
| TD9 | every number and the `evidence_ids` around it, with a non-synthetic profile or `illustrative` | E `evidence_missing` | an unknown is no number | next section | - | next section |
| TD10 | `source_class` of the estimate and of every column, origin of the rate samples | the class of a column defaults to that of the estimate, which the schema requires | U | `online-monitoring` in the mode `new` or with a path outside `existing_menu` W `rates_of_another_menu`; column of a variation that states `online-monitoring` W `variation_from_monitoring`; simulated sample with another class of the estimate, whatever a variation says, E `source_class_mismatch`; simulation without `provisional` E `not_provisional` | - | E `table_other_source` |
| TD11 live fraction | `objective.live_fraction`, `live_time`, dead times, `wall_clock_s` | objective U `objective_not_stated`; live fraction below 0.99 and not in the objective E `live_fraction_missing`; terms of the sum W `sum_not_stated` | U | mean rate E `not_summed_over_bins`; live time E `live_time_counted_twice`; other figure of merit than the yield W `not_the_yield_form`; spread in the bins E `within_bin_term_too_large` | - | - |
| TD11 figure of merit | `figure_of_merit`, `aggregation`, `evaluator`, `signals[].weight` | with the search method `none` nothing is asked; else U `figure_of_merit_not_stated`; no signal W `signals_not_stated` | general | - | general | - |
| TD12 | `combination` of plans and bindings, `object_multiplicity` | combination for several objects E `combination_missing`; assumption or test E `independence_not_tested`; both fields of a binding W `multiplicity_not_stated` | general | - | - | general |
| TD13 samples | `samples[].roles`, and the blocks that name samples | rate samples U `rate_samples_not_stated` | U | data sample that no block names U `sample_not_named`; roles that differ from the use W `sample_roles_differ`; `low` above `high` in `observables_read` E `interval_reversed` | general | next section |
| Online quantities | `online_inputs`, inputs of the stages, cut variables | W `online_inputs_not_stated`, also for a missing sample, uncertainty or file | general | quantity that no stage and no path uses W `online_input_not_linked` | general | general |

A number that is too large or too small to compute with is E `number_out_of_range` (no rule number); the rules after it do not
run. In a rate-table file it is E `trigger_rate_table.number_out_of_range`.

## How TD1 decides on a bootstrap

Both answers, "is the reference looser" and "does T2 imply T1", come from one description of each path: the list of the
alternatives of its logic, each a set of limits on variables. `and` and a chain of seeds intersect, `or` and alternative
seeds unite, k-of-n is the union of its combinations; one threshold shared by n channels is a limit on the k-th largest value.

- T2 implies T1 when the reference covers every alternative of the path, also with several of its own together. The decision is
  exact in the stated variables, taken as independent of each other.
- "Looser" means: at some values of everything else at which the path accepts events, the reference accepts a value of the chain
  variable below all that the path accepts (or above all of them). So the reference, or a seed of it, must itself cut on the chain
  variable. A reference that does not cut on it is no bootstrap: use the method `unbiased-stream`, or `implied_reference`.
- Both are decided in each prescale column in which the path runs, with the seeds that are on there. A column in which the reference
  is off is left to TD2. A finding of several columns is one finding that names them. In columns in which a sizing by column counts
  no probes, errors and open answers are one W `column_not_counted`; with one share, or without a sizing, every column counts.
- A score, an external signal, a window multiplicity, a coincidence window, a veto and an unstated logic are conditions without a
  threshold. The same condition in both paths, with the same parameters, cancels. A veto is one condition on every operator: it rejects the event,
  so neither the terms beside it nor their window belong to it. Otherwise the answer counts only if it is the
  same whether the condition holds or not; if not, U `chain_not_decided`. When the reference misses events of the path, all settings of the conditions
  that it has are tried, up to 8 conditions: an event that it misses by a measured variable in a mixture of true and false conditions only makes
  `chain_not_nested` U, and so do more than 8 conditions. A random trigger is independent of everything.
- The parameters of a score are those of its node and the `model` and `working_point` of the `score` block of its path; one that is
  missing or unknown is never equal to another. A score cut as a threshold at the working point is a threshold; when the score blocks
  of path and reference name different models for one variable, U. When the models differ or are unknown and a working point is
  missing or unknown, any variable that both cut with a threshold can be that score: U, which asks for the working point.
  In a path that has a score node, too, that node is the score unless a threshold is at the stated working point; then only that variable can be it.
- A variable that is cut both plainly and per channel, or in two sets of channels, is such a condition too.
- More than 500 alternatives of a path, or 200000 comparisons for a plan in all its columns: U `chain_not_decided`. The settings of the conditions
  that the reference has are counted apart, from 0 for each set of columns with the same paths off, up to 120000 comparisons. So neither the order of
  the columns nor the other comparisons of the plan change the answer of the settings. The finding of a whole column can still depend on the order:
  the 200000 comparisons are shared, and a costly column that comes first can leave the later ones undecided (U, never a wrong answer). Above
  the limit of the settings it is `chain_not_nested` U: give path and reference fewer
  alternatives or seeds. In a menu with 8 conditions and one alternative for each object this starts at about 40 alternatives, earlier when an object
  needs several. The limit is on comparisons, not on time: on a login node one column took 0.3 s for 20 objects that each count 2 of 8 channels, and
  up to 4 s for the slowest menus tried (20 objects, each with three windows of the measured variable); six columns took 2 s and up to 9 s. With
  unknown prescales the settings are counted anew for each on and off, up to 16 times for a column: 14 s for one column with 4 unknown prescales and 40 objects. More than
  4 unknown prescales among the path, the reference and their seeds in one column: U.

Contracts 3.41.0 also read which objects a cut is about, and what one condition says about another:

- One variable name is one number per event ("the highest jet ET"), and cuts on it from both sides are a window. The name stands for several objects
  when two terms of one majority or coincidence cut on it (two muons, a prompt and a delayed pulse), or when it is the score of two models. Then a lower limit is
  on the largest value and an upper limit on the smallest, so the two do not exclude each other. That several objects pass at once is a condition of its
  own, and so are cuts from both sides in one `and`: one object in the window.
- What a veto rejects and what a coincidence or a count implies is used in both answers. An error is given only where it holds for every reading of the
  stated logic; where the readings differ the answer is U or, for a path that may never fire, no finding.
- A veto that joins cuts on several variables in an `and` may mean one object with all these properties (a hard forward jet), while the path asks for them of two objects.
  Such a veto never proves that a path accepts nothing. The same cuts as a majority of all terms ("2 of 2") are read as cuts on the event, which can prove it.
- Of ordered thresholds in one majority only the loosest combinations are compared, since they contain the others.

`tests/contracts/test_trigger_design_oracle.py` compares the rule with a direct evaluation of random menus on a grid.

## Measurement-spec

`trigger_design_ref` and `corrections[].trigger_plan_ref` need the capability `measurement:trigger-design-v1` in a specification of
any contract version: E `measurement.trigger_design_capability_missing`. With `trigger_design_ref`, also in any version: the design is in `inputs[]` with
its type and `sha256`, E `trigger_design_input_missing`; there is a trigger-efficiency correction, and each of them names its plan,
E `trigger_plan_ref_missing`. A specification that declares the capability and uses neither key gets no finding.

## Project check

| Check | Reads | Absent | Unlinked or different | Other file |
|---|---|---|---|---|
| Rate table | `pattern_table {ref, sha256}`: entries, prescales, stream lists, source class, samples | entry of the column and stage E `table_entry_missing`; path of the stage E `table_other_menu` | other prescale, stream list or stage E `table_other_menu`; other class E `table_other_source`; other samples W `table_other_samples`. Then TD3 and TD4 as for an inline table | the table's own totals are recomputed: E `table_invalid` |
| Evidence | `evidence_ids`, evidence of the bound profile, literature records of the folder | see TD9 | id in neither: E `evidence_unresolved` | an invalid literature record gives no evidence: W `literature_record_invalid` |
| Exposure | `exposure_record`, `samples[].release_id` | record E `exposure_record_missing`; release E `sample_not_in_exposure_record` | other record than `--exposure` E `exposure_record_other` | invalid record E `exposure_record_invalid`; optimization sample that was released with, or whose `regions_read` names, a signal region, an unblinded result or a sealed value E `signal_region_optimized`, blinded or not |
| Registration | `objective.registration`, `optimization.search_run` | either E `registration_missing` | category other than selection E `decision_category`; outside `--decisions` E `decision_outside_folder` | run invalid E `search_run_invalid`; times equal or without an offset U `order_not_established`; registered later E `registered_after_search` |
| Blinding | `trigger_design_ref` and `blinding.mask` of each measurement-spec, `observables_read`, `regions_read` | no specification names the design W `no_specification`; reads not stated U `reads_not_declared`; mask U `input_unknown`; an unknown limit that decides, or a mask with `low` above `high`, U `input_unknown` | names are compared without case and separators; a blinded range that was read E `blinded_data_read` | specification invalid E `spec_invalid` |
| Plan references | `corrections[].trigger_plan_ref`, `trigger_design_ref` | plan without the design E `spec_design_not_named`, and in the single file E `measurement.trigger_design_ref_missing` | plan that is absent E `plan_ref_unresolved`; design that is absent U `spec_design_not_found` | simulated rates behind a correction W `provisional_in_closure` |
| Folder | the trigger-designs under `--artifacts` | E `none_found` | - | a design labelled `validated-in-scope` with any error or unresolved finding E `validated_label_unsupported` |

## Counts

`subsystems` is a statement about a whole path, so a path that also uses a veto counter lists more parts than its count uses. Counts that only a number or one
common threshold identifies stay open if the two lists differ. Channels that are named one by one stay open only if the two lists have no part in common.

TD1 compares two k-of-n nodes without terms, or two window multiplicities, when both state `cut_variables`. The same `cut_variables` and `n` (for hits: the
same class of the path) are the same channels, unless the two paths state unlike `subsystems`.

| Window of the reference | Number asked by the reference | Result |
| --- | --- | --- |
| the same | smaller | the path implies it |
| the same | the same | the same logic, so the reference is not looser |
| the same | larger | not implied |
| longer | smaller or the same | the path implies it |
| longer | larger | open |
| shorter | any | open: among many hits in the long window some are close together |

A `k-of-n` with k = 1 does not depend on its window, nor on whether one is stated; inside a `coincidence-veto` with a window it stays open against
a shorter one. A `k-of-n` without a window is one with a window of any length; a window multiplicity without a window stays open.
The messages list the open counts in words.

A count with terms is one condition: its number, its window and the thresholds of its terms belong together. It implies another count of the same terms
only if its number is at least as large, its window at most as long and every threshold at least as tight, all in the same node. "2 of 4 in 100 ns
and 3 of 4 in 200 ns" does not imply "3 of 4 in 100 ns". Everything else about counts stays open: another `n`, other variables, no
variables, a list of windows that differs, or a threshold on one of the variables beside them (there a smaller number is still implied).

## Rates behind a stage with dead time

A stage that takes everything (no path, or an `accept` path) behind a stage that is live for 90 % of the time and writes 1000 Hz of its live time:

- 900 Hz is the rate of the live time of the stage itself, as the schema says. The dead time of the stage before is part of that live time.
- 1000 Hz is the rate of the live time of the stage before, copied.

TD3 accepts both and what lies between, for the rate and the bandwidth. Below 900 Hz or above 1000 Hz is E `passed_rate_differs`. The live fraction
of the stage itself does not enter: 900 Hz stays right if it is live for half of the time, 450 Hz contains its own dead time and is wrong.
With several stages before it, the largest of their lower values and the sum of their rates are the limits. Behind stages that only pass events on,
the lower value goes back to the last stage that selects. If the live fraction is not known, a rate below that of the stage before is U.
The other comparisons with the stages in `after` (`input_rate_differs`, `output_above_input`) are warnings; they use the copied rate.

## What stays silent

No rule can see these; a reviewer of a design must.

- A wrong name that looks like a right one: a misspelled variable of a reference (its cut then counts as another variable),
  or a misspelled observable in `observables_read`. Only case and separators are compared.
- A list that is stated and too short: seeds, cut variables of an opaque node, observables or regions read.
- TD1 bootstrap: a prescale above 1 does not enter "T2 implies T1". A reference, or a seed of it, with a larger prescale than the
  path misses events of the path at random. A prescale of 0 does enter.
- TD1 bootstrap: variables that depend on each other. The rule takes them as independent, so it can report a chain as not nested
  (E or W) that a relation between two variables makes nested. A measured non-nested term, also zero, settles it.
- TD8: a random trigger whose sizing plan names no reference path is compared with the sizing only.
- A selection that is no path: a stage without paths is taken to pass on every event, whatever its description says. TD3 sees it in the rates,
  if the design states them on both sides.
- A coincidence of signals that is written as a majority of a path of class event, without a window: the only trace is W `window_not_stated`.
- A control count whose ratio is far from 1: the ratio and its uncertainty are asked, not judged.
- A physics path with `accept` and seeds `[]`, beside a path of another role that cuts and has no plan: the design claims nothing for the events that only
  the other path took.
- A variation whose columns name no source class while the estimate is from `online-monitoring`.
- Counts that follow from others by arithmetic: three hits in 200 ns hold two in 100 ns, and four layers above 2 hold two layers above
  1 and 2. A reference that adds only such a condition is taken as looser, though it accepts no other events.
- Buffers: the inflow, the outflow and the depth are not combined. A mean inflow and outflow do not decide the filling, which depends on
  the time structure.
- An `accept` path that in truth drops events, where its rate is not compared: the stage that feeds it states no rates, the prescale of the path is above 1,
  the path names only some of the paths before it as seeds, or a stage that hands on unselected data feeds it beside one that selects. A loss within
  the declared rounding is silent everywhere.
- A stage that takes everything and loses no more events than the stage before it loses by dead time.
- A detector part with two names in `subsystems`.
- `event_size_bytes` of a stream: it is display only, and nothing compares it with bandwidth over rate.
- A signal region under another name: `regions_read` is compared with the blinding mask of the bound specifications and with the
  terms `signal-region`, `unblinded-result` and `sealed-value` of the exposure record.
- Texts, labels and descriptions, and the fields that the schema calls display only.

## Known limits

The rules could judge these better; they do not yet.

- TD3, hits, modules and events have no unit. A stage without paths that joins ten hits into one event gets E `passed_rate_differs`. Give the stage a
  path with the condition that joins them (a window multiplicity): nothing is then compared but W `output_above_input`. Or state the rates of
  both stages in the same unit. A sum of rates in two units is silent.
- TD2, W `budget_share_below_rate` reads a table in a file not at all, only the path rates that the design states beside it.
- TD4, the mean over the columns has the live fraction of the stage itself. Dead time of an earlier stage is not in it, and `farm_cores` have none: the
  mean is then an upper value.
- TD3, unknown rate behind two stages: where two stages in a row take everything and the rate of the stage before them is unknown, a rate of the second
  one that contains the dead time gets E `passed_rate_differs`, though it can be right. Copy the rate of the stage before until the unknown is settled.
- TD3, bandwidth behind an `accept` path: the lower value of the bandwidth does not go back through a stage with an `accept` path, only that of
  the rate. A later stage whose bandwidth contains the dead time gets E `passed_rate_differs`. State there the bandwidth of the stage before, or
  the one with the dead time in the stage of the `accept` path already.
- TD4, a stage without paths and without rates takes the declared rates of the stage before it, not the totals of its table. An excess within the
  declared rounding is silent there. Give the stage its own rates, those of the table.
- TD4 in the project check: a budget error of the declared total is taken back when the table in the file is within the limit. If a measurement-spec names
  the design, E `dependency.source_invalid` stays, since the single file is not valid. Declare the total that the table gives.

- TD1 bootstrap, right designs that stay unresolved (`chain_not_decided`):
  - two working points of one score, written as `score` nodes. Write the score as a `threshold` node on its variable.
  - a variable that is cut plainly in one path or seed and per channel (one threshold for n channels) in another. Give the variable
    of the seed its own name.
  - equal conditions whose `terms` or `cut_variables` are listed in another order. List them in the same order.
  - a reference whose veto is a looser threshold than that of the path. No workaround; a reference without the veto is decided.
- TD1 bootstrap, a veto that is a threshold is a condition without a threshold also where it contradicts the other cuts. When a
  shared seed has a veto on the chain variable, or on another variable that the paths cut, or when a seed of one side asks for a signal
  that the other side has a veto on, a reference that is not looser can pass without a finding, and a chain that is nested can get E
  `chain_not_nested`. Where the veto has no loss to state (TD7), write it
  as a `threshold` node in the other direction.
- TD1, a signal that both sides ask for in one alternative and veto in another: a chain that is nested can get E `chain_not_nested` or E
  `reference_not_implied` (W and U are possible, too). Take the cut that both alternatives share out of them: "E above 28, or E above 20 with a veto on A"
  for "E above 28 and A, or E above 20 with a veto on A". It also holds when only the reference does so: with the path "E above 28, or E above 24 with
  A" and the reference "E above 10 and 5 hits with A, or E above 28 with a veto on A", the loss is by the hits only, but the chain gets E
  `chain_not_nested` for W. Use a reference without A in either alternative, "E above 10 and 5 hits"; then W comes.
- TD1, `subsystems` are not compared for a count in a veto: the same count in two detectors, with the same `cut_variables`, cancels without a finding.
  Give the channels of each detector their own name in `cut_variables`; then the vetoes are two conditions.
- TD1, a veto that another veto or a seed contains: with a veto on C in the path and one on "C or D" in the shared seed, a reference without the veto
  on C accepts no further events, but is taken as looser. Leave out the veto that the other one contains; then the finding comes.
- TD0, a path that accepts nothing gets E `path_never_fires` (contracts 3.41.0; W before) where the stated logic proves it: thresholds that exclude each
  other, and a veto on the whole event that holds whenever the cuts and seeds do ("at least 2 of 8" and a veto on "at least 1 of 8" without a window). Plain
  cuts "jet ET above 50" and "jet ET below 30" are about one number and exclude each other: give two jets two names, or write them as two terms of a
  majority. Not found: a veto with a window of its own, since the design does not say when it looks (it may ask for an earlier hit or burst); a veto that joins
  cuts on several variables in an `and`; a veto on a variable of several objects when another object can pass it; a veto whose counters are
  stated in other `subsystems` than those of the seed; a veto that only two conditions together imply; logic with more alternatives than TD1 compares.
- TD1, a reference with a veto on the counters that the path asks for never fires together with the path. A bootstrap gets E `reference_not_looser`, an
  `implied_reference` only U `implication_not_decided`. If only one alternative of the reference has the veto, and only that one is looser, a bootstrap gets U
  `chain_not_decided`, or E when the path adds no condition of its own; an `implied_reference` gets no finding, since the reference does accept other events.
  Take the veto out of the reference. If the reference also has a higher threshold or another alternative, a loss that only the veto makes can get E
  `chain_not_nested` for W; the counters as one `external` signal make it U.
- TD1, a condition that another one implies is found for coincidences in which each channel has a term, and for counts of the same channels: "A and B in
  coincidence" after A, B and C in the same window, "2 of 3 within 200 ns" after "3 of 3 within 300 ns" (contracts 3.41.0). A reference without it then gets E
  `reference_not_looser`. Not found: a coincidence with a threshold beside one with a lower threshold and a separate cut, and what only two conditions
  together imply; there an `implied_reference` gives no finding and a bootstrap U `chain_not_decided`. Leave out of the path what its seed implies.
- TD1 bootstrap, several objects under one variable name: "one muon above 28" as the reference for "muons above 28 and 24" measures the second
  muon but not the first. Whether it is looser depends on which muon the chain variable means: U `chain_not_decided`. "One muon above 24" is looser and has no finding.
  Contracts 3.40 gave E `reference_not_looser` in some of these cases. Give the two objects two variables, as "leading" and "second muon"; then all is decided.
- TD1 bootstrap, a parameter that is left out of an external or window-multiplicity node counts as equal in both paths: the
  only trace is W `logic_parameter_not_stated`. State the signal, or the multiplicity and the window, of every such node. The model and
  working point of a score are not affected.
- TD1 bootstrap, scores as thresholds that are left open (different or unknown models): this U replaces the whole comparison, so an
  error that does not depend on the score, such as a reference with a higher energy threshold, shows only once the score is settled.
  Give the scores of two models two variables; then everything is compared.
- TD1 bootstrap, a physical variable that both paths cut at a value equal to the working points of two different models is taken for the
  score: U. Move one of the numbers in the last digits (0.5 to 0.500001).
- TD1 bootstrap, a path and a reference that never run in the same column are not compared at all; the only trace is W of TD2
  `column_not_measured`, though such a plan measures nothing. Check that the two share a column in which the sizing counts probes.
- TD8, a column in which the stage runs and the sizing counts no probes: a fraction of 0 passes there, and so does a column left out
  of `columns` while the random trigger is off. A stage whose only fraction above 0 belongs to a column in which it is idle
  passes too. Size the plan in every column in which the stage runs; then the first two are reported.
