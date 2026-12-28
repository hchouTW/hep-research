# Decisions of the schema revision to trigger-design/1

Input: `schema-gaps.md` and "Carried to later phases" in `gates/T1.md`, `gates/T2.md` and `gates/T3.md`. Written before the revision.

**Rule for groups 2 to 5.** A field is added when a rule or a tool reads it, or when a rule is silent without it. What only describes a system stays in
`notes`, because an optional field that nothing reads can be wrong without anyone seeing it. It can still be added later as a minor change.

## Group 1: all 15 rows are closed

The direct form of each case (now in `test_trigger_design_accepted_designs.py`) passes without an error or an open finding. Beside every row a wrong design with
the same property is still refused, and has a test. One row is an exception: in `rates-from-monitoring` the wrong design gets a warning and
passes. The monitoring of another menu can be a fair first estimate, and the design does not say how much the menus differ.

| Row | Change | Wrong design that stays refused |
| --- | --- | --- |
| budgeted-stage-without-paths | no table asked of a stage without paths; its rates are compared with those of the stages in `after` | rates that differ from the inflow; depth over the limit |
| limit-on-the-average | budget `averaged_over_columns`: names of limits that hold for the time-weighted mean | mean above the limit; no time for a column (open) |
| seeds-read-as-requirements | a plan and a binding can name the seeds that the analysis requires (`required_seeds`) | a required seed that is not a possible seed of the path; a required seed that shares the probed variable |
| looser-reference | a plan can state that the path implies the reference, checked where the logic allows, `k-of-n` too, with the reference's own inefficiency | a reference that is tighter in one term or in k; no number for its inefficiency |
| path-without-cut | operator `accept`; plans and bindings of the seeds are used | `accept` behind a seed without a plan; `accept` with terms; `accept` with fewer events than its stage reads |
| lossless-streaming-stage | TD8 leaves out a stage without paths | a streaming stage with a threshold and no unreduced sample |
| time-per-thread | `threads_per_core` beside the farm | the product above the cores |
| no-search | method `none`; no evaluation sample and no objective asked | `none` with evaluations, a search space or a figure of merit |
| prescale-not-an-integer | 0 or any number of at least 1 | 0.5 |
| rates-from-monitoring | `online-monitoring` | rates for a changed menu taken from it (warning) |
| dead-time-throttled-or-measured | models `throttled` and `measured`, with the fraction in `live_time` | the fraction missing |
| other-search-method | `other` with a description | without the description |
| majority-without-window | accidentals asked only for a node with a window or a path of a class with one | a coincidence class without a window |
| veto-on-a-seeded-path | `veto` on the logic of any path with seeds; its two losses asked | veto on an unseeded threshold; losses missing |
| unbiased-path-for-rates | `purpose` of an unbiased path: `efficiency` (default) or `rates` | `rates` while a plan uses the path as its reference |

## Groups 2 to 5: every row

One line for each row of `schema-gaps.md`, with its text as the page has it. `tests/contracts/test_trigger_design_accepted_designs.py` compares the two lists.
"Added" is a field, a value or a finding. "Covered" means that a form of the schema already says it. "Declined" goes to `notes`.

### Group 2: a rule is silent

| Row | Decision | What, or why not |
| --- | --- | --- |
| `subsystem-orthogonal` compares variable names only: a cluster angle and a track angle pass as independent | Added | `subsystems` of a path. The same subsystem in path and reference is an error, none stated a warning |
| Path and reference share a seed that nothing measures: the loss at that seed is invisible | Added | Warning in TD1 |
| A path without `prescale` counts as 1 | Added | Warning if no prescale is stated |
| One unknown edge of a condition interval switches off the cover check of every column; no open interval | Added | The known edges are checked; a side left out of a condition interval is open |
| Buffer: inflow, outflow, size and decision time are never compared | Declined | A mean inflow and outflow do not decide the filling, which depends on the time structure. Said in the schema comment |
| No accidental or fake rate is asked of a window multiplicity | Added | TD7 reads `accidentals` there, too |
| Hits, modules and events are compared as if they were the same rate | Declined | No unit of the decision: a rule could only compare two texts. Known limit of `rule-inputs.md`: rates stand in one unit; the stage that joins hits into events has a path with that condition, and TD3 then compares nothing. Without the path the difference is an error, not silent |

### Group 3: information lost in several architectures

| Row | Decision | What, or why not |
| --- | --- | --- |
| Measured efficiency: value, bound, uncertainty, data/simulation factor, period, denominator selection, process, group of paths; several references in one estimator with a combined prescale; a product of factors over stages | Added in part | `result` (value, uncertainty, process); the uncertainty is compared with the target of the sizing. The estimator, `reference_paths`, `factors`, the denominator selection, bounds and the data/simulation factor: declined, since no rule judges how an efficiency was computed. The correction of the measurement-spec holds them |
| Efficiency from simulated events has no method; `injection.rate_hz` is required even where no rate is injected | Added | Method `simulation` (bias check on data asked), and `not-applicable` for the injection rate |
| Budget of a stream; rate and bandwidth of a stream | Declined | `stream_bandwidth_Bps` of a pattern gives the bandwidth of each stream. A limit of a stream is the limit of a stage of its own |
| Peak and average limit of one quantity; limit for each column; external hold of a buffer | Added in part | `averaged_over_columns` for the average. A second limit of the same quantity is a `targets` row of a variation; a target has a minimum, so give the margin (limit minus use) with the minimum 0. `hold_on` and limits by column: no rule reads them; time lost by a hold is the live fraction of the model `throttled` |
| Peak or mean rate; class of a rate from the running menu or a design target | Added in part | Source class `online-monitoring`. The statistic of a rate: declined, a rate is the mean over its column, and a peak is a column or a variation of its own. A design target is a limit, not an estimate |
| Readout window of a trigger, merging of windows | Declined | It changes the event size, which `stream_bandwidth_Bps` and `bandwidth_Bps` contain. No rule computes them from a window |
| Data held in a buffer until another stage decides | Declined | `buffer_s` in budget and usage gives the time that is needed. No rule reads who waits for whom |
| Threshold that changes with the column or the date | Declined | Two paths, each with the prescale 0 where it does not run. TD1 then compares each column with its own logic |
| Several cuts on the same object; "at least one object with ..." | Declined | One threshold on a variable of the best object, or an `external` node with its `cut_variables`. TD1 cannot compare logic object by object. TD7 asks no accidentals of a majority without a window |
| What a multiplicity counts, and its topology | Declined | `cut_variables`, `n`, the class and the `subsystems` of the path say what is counted, and TD1 reads them. A topology has no order from loose to tight that a rule could use; a node with one is compared as equal or open |
| Dead time from a full memory or of single channels (throttling and measured fractions: group 1) | Covered | Models `measured` and `throttled`, with the live fraction of the stage |
| Values that are bounds or ranges | Declined | The rules compare numbers. Give the number on the safe side of the limit and say in `notes` that it is a bound; a range is two variations |
| Event size by column, content by path or class of hit, size before or after reduction, part of an event kept | Declined | The bandwidth of each column contains it. `event_size_bytes` is a mean of the stream, for display only |
| A stage or path that decides without acting, or is switched off; a path that did not exist in a column; decision bits recorded in the events of other paths | Declined | Off, or not there, is the prescale 0 in the column. A path that decides without acting is a path of a stage of its own beside the acting one, with the role `monitoring`, the streams `[]` and the budget `not-applicable` (W `no_output_stream`). In the acting stage its events would count as accepted |
| Groups of paths or signals with a number of members | Declined | A row for each member; the rules follow single paths |
| Several objectives, required efficiency, value of the figure of merit, gain over the existing menu | Added in part | `figure_of_merit_value`; `optimization-biased` stays the label that decides. A required efficiency is a `targets` row; several objectives are the family `multi-signal`, with its `aggregation`. Gain over the menu: no rule reads it |
| Unreduced sample given as a rate, a share of the time, or without a sizing | Declined | Both convert to the fraction; said in the comment. Without a sizing nothing says whether the sample is large enough |
| Strict comparisons, "not", categories | Declined | `>=` and `<=` with the next value say the same for counts, and there is no difference for continuous quantities. A category is an `external` node; "not" is a `veto` of a path with seeds |

### Group 4: information lost in one architecture

| Row | Decision | What, or why not |
| --- | --- | --- |
| Calibration task that reads a buffer and gates a later stage (the reason for the buffer) | Declined | It keeps or rejects no event; its time is in `buffer_s` |
| Processors other than CPU cores; logic resources of an FPGA | Declined | No rule can compute the need of a design from what it states. A comparison typed by hand is a `targets` row: the margin (what there is minus what is needed) with the minimum 0 |
| Cut stated as the fraction of events that it rejects | Declined | The rates of the stage give the fraction; the threshold is `unknown` until it is chosen |
| Rate as the working point of a score; training sample and version of a score model; incomplete existing menu | Declined | `score.model` names model and version, and the training belongs to the record of the model. The working point is a threshold, since the rate follows from it. Missing paths of a menu are open inputs |
| Emulator agreement as fired in each and mismatches, and its sample | Covered in part | `emulator_agreement`: agreeing events, events and a file, which holds the rest. No rule reads the two mismatches apart |
| Processing delay of a stream | Declined | No limit depends on it; a latency limit belongs to a stage |
| Failure of a veto to reject; veto on a whole stage with a length | Declined | Events that a veto fails to reject are background, and no rule judges a background: give them in `notes`, not in `veto_self_inefficiency` or `random_veto_loss`, which are both losses of signal. No rule reads the length of a veto. The time that a veto on a whole stage takes is the live fraction of the model `throttled` or `measured`. A veto on single paths is stated on a path with seeds, a k-of-n or a coincidence-veto; a threshold of a first stage takes none |
| Latency of a single path; allowed absolute rate of a path | Declined | The latency of a stage is that of its slowest path. `budget_share` times the limit is the allowed rate |
| Rates for each process or for a condition bin | Declined | Limits hold for the sum of the processes. A condition bin with rates of its own is a prescale column |
| Upper limit of a multiplicity; threshold by group of channels; repeatable offline decision | Declined | An upper limit is a threshold `<=` on the count, or a `veto` where one is allowed: on a path with seeds, a k-of-n or a coincidence-veto. Channels with unlike thresholds are terms. How an offline decision is repeated changes no rule |
| Input bandwidth of a stage; coincidence of several detector modules, limits shared by them | Declined | The input is the output of the stages in `after`. A coincidence of modules is a stage behind them, and a shared limit is that of a stage that both feed |

### Group 5: cosmetic

The whole list is declined: the rows concern names, order and texts, and change no answer. N2, the half or full width of a window, is added as a
sentence in the schema.

## Carried from the earlier phases

| Gap | Decision |
| --- | --- |
| `unknown` leaves that nobody listed; `unknown` fields deleted from a cross-fitted design (T2, T3) | Compare the full path; missing optimism or uncertainty of a cross-fitted figure is open, as `unknown` is |
| Window of unequal channels; comment on `retriggering` (T1) | `window_s` can be a list by channel; the comment is corrected |

## Added during the revision: needs of the worked examples

The streaming example found both. They are part of the same revision.

| Need | Change | Wrong design that stays refused |
| --- | --- | --- |
| A window multiplicity now states its accidentals, but no window convention and no test of independence fitted a sliding window | `window_convention` `sliding-window` and test method `control-count` (rate counted in a control sample over the prediction, with its uncertainty), for `window-multiplicity` only. The validity variable is asked with the leading-order formula only | either of them on a k-of-n; a control count without its uncertainty; the leading-order formula outside its range |
| A buffer without paths may keep an unreduced sample | TD8 does not ask for one there; one that is stated is allowed and judged | a stated fraction below that of its sizing plan |

## Details settled while the rules were written

- A stage without paths and without a rate entry has the rates of the one stage before it. A limit of its depth (`buffer_s`, `buffer_bytes`) still needs
  the stated use, since nothing else gives it. So "no rate entry" passes with limits of the rate and the bandwidth only.
- A majority without a window in a path of class event or score passes with a warning, because a coincidence of signals can be written that way by
  mistake. A coincidence with a veto and one single term behind seeds passes with the warning that `veto` on the path says the same.
- The uncertainty of a measured efficiency above the target of the sizing is a warning, not an error: it may hold systematic parts.
- With the method `none`, the block `objective` may stay.

## Corrections after an independent probe

192 designs were tried on the finished rules, and 14 findings came out. They are corrected without a new field or value; the cases are in `CORRECTIONS` of
`test_trigger_design_accepted_designs.py`.

- A streaming stage whose paths all have `accept` needs no unreduced sample. If it writes smaller events than it reads, it gets a warning: the
  design does not say whether signals were compressed or dropped below a threshold.
- `accept` with seeds `[]` asks for the plans of the physics paths only. With a plan of its own, the reference is compared with the cuts of its seeds.
- Required seeds that are switched off are reported.
- A looser reference must be looser, and must not lose every event. Counts without terms are compared (table in `rule-inputs.md`).
- `subsystem-orthogonal` reads the seeds of the path that have no plan. A seed of both paths is left out, since neither sample knows what it rejects:
  that keeps its own warning.
- The rates of a stage are those of its live time.
- Lists of windows are compared with the number of terms, too. A window multiplicity has no list.
- In a synthetic design a second synthetic sample stands for data in the bias check of the method `simulation`.
- New findings: warnings for a result with uncertainty 0 and for a variation from the monitoring; errors for a veto that rejects every event and for
  columns that overlap for every value of an unknown edge.

### Second round

A second probe and the audit of the example of the space spectrometer gave these corrections, again without a new field. The cases are in
`SECOND_CORRECTIONS` of the same test file.

- `accept`: naming the seeds means the same as `[]`. The logic, the looser reference and the plans are those of the physics seeds if there is one.
  A seed with a plan ends its branch, and a seed that is off in every column asks for nothing.
- A count with terms is one condition. Before, its window was compared apart from its number, so a wrong reference passed.
- An unreduced sample is not asked where one `accept` path takes everything, whatever the other paths of the stage do.
- Unlike `subsystems`: the list belongs to the path. In the example the path `charge_one` lists the time of flight and the veto counter, the reference the time
  of flight only, and both count the same four named planes. So named channels stay open only if the lists have no part in common; counts
  that only a number identifies stay open if the lists differ.

### Third round

An independent review of the rules gave these corrections, without a new field. The cases are in `THIRD_CORRECTIONS` and `PROJECT_CORRECTIONS` of the same file.

- A veto is a condition of its own on every operator, with the variables of the veto only. It rejects the event, so the window of the coincidence is not
  part of it. Before, it was tied to the terms, and the same veto on path and reference hid a reference that was not looser.
- A count of one has no window, whether one is stated or not.
- A stage in which one `accept` path takes everything must have the event rate of what feeds it, and rejects nothing. Its rate can be stated with or
  without the dead time of the stage that feeds it.
- A variation that need not hold leaves nothing open: its missing or unknown inputs are warnings.
- A rate-table file is compared with the paths of the stage like an inline table, and the budgets are judged with its totals.
- The mean over the columns contains the live fraction of the stage.
- New finding: an error for a read interval with low above high.
