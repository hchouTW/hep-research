# Gaps of trigger-design/1-rc found by the expressiveness suite

Input for the single schema revision in T4, kept as a historical list. **The revision is made:** `trigger-design/1` closes all rows of group 1, and
`schema-decisions.md` has a decision with its reason for every other row. The errors and detours below are those of the release candidate.

The eight encodings of `tests/contracts/trigger_design_expressiveness/` gave 133 single gaps; each is kept with its source and place in
`evidence/expressiveness/<encoding>.md`. This page merges them. The last column names them by the file and their number there:
`collider` = collider_two_level, `software` = software_trigger_with_buffer, `ee` = low_multiplicity_ee, `space` = space_spectrometer,
`telescope` = neutrino_telescope, `lartpc` = lartpc_burst, `xenon` = self_triggered_xenon, `score` = anomaly_score_path.

All eight files validated without an error in the release candidate, so gate X1 needed no revision. **Group 1:** a correct design was refused in its
direct form once it was not `illustrative`. For the other groups T4 decided each row.

Each row of group 1 has its tests in `tests/contracts/test_trigger_design_accepted_designs.py`: the direct forms, which pass now; the detours, which
passed before and still do; and wrong designs with the same property, which are refused (for `rates-from-monitoring`: which get a warning).
A detour was no reason to leave a row open. The list holds
what these eight systems and three reviews showed; it is not proved complete.

The errors that the eight files themselves gave with another status (`synthetic`, `unvalidated`) were those of group 1 and:

- Missing inputs, most of them: plans, sizing, bias checks, rate columns of stages with paths, pattern tables, turn-on curves. One of them looks like a
  refusal: `td2_path_switched_off` in `xenon`. It goes when the plan states its sizing by column.
- Right. The source of `software` tunes and evaluates on the same samples, which TD6 refuses. TD8 asks a stage that can lose events (the thresholds of
  `telescope` and `xenon`) for an unreduced sample; the sources state none, and without one the loss there is not measured.

Further candidates from the earlier phases are in `gates/T1.md` and `gates/T2.md` ("Carried to later phases").

## 1. A rule refused a correct design in its direct form (closed)

| Gap | Errors and open findings of 1-rc | Detour, and what it costs | Closure in /1, and the proposal | Found in |
| --- | --- | --- | --- | --- |
| `budgeted-stage-without-paths`: a buffer or an event builder passes on every event and has a budget | No rate entry: `td4_column_missing`. Entry without a table: `td3_pattern_table_missing`. With the pattern of no path: `td3_or_rate_mismatch`, `td3_bandwidth_mismatch`, because TD3 counts these events as rejected | The limits stand in the budget of the stage that writes or reads the buffer; the buffer has no limit of its own | Closed: TD3 asks no table of a stage without paths and compares its rates with those of the stages in `after`. Without an entry it has the rates of the one stage before it; a limit of its depth still needs the stated use. Proposed: for a stage without paths TD3 asks for no table and compares its rates with those of the stages in `after` | lartpc 22, xenon 19 (also the buffers of `software` and `collider`) |
| `limit-on-the-average`: "allowed to evolve during an LHC fill while ensuring that the average does not exceed 2 GB/s" | `td4_budget_exceeded` in the columns above the average | A target in a variation, "limit minus mean, at least 0", or the drain rate of a buffer. The mean is typed, not computed from the columns | Closed: budget `averaged_over_columns` names the limits that hold for the mean over the columns, weighted with their time. Proposed: averaging time beside a limit; TD4 compares such a limit with the mean over the columns, weighted with their time | collider 3, lartpc 6 |
| `seeds-read-as-requirements`: `seeds` says what may start a path; the analysis asks for one of them only | `td1_reference_not_independent`, `td5_variable_not_bound`, because the cuts of every seed count | A second path with the one seed stands for the pair of bits; it is no path of the menu, and every pattern has to list it | Closed: `required_seeds` in a plan and in a binding, read by TD1, TD2 and TD5. Proposed: a list of paths that an analysis channel requires, read by TD1 and TD5 in place of the open seed list | ee B2 (3 errors) |
| `looser-reference`: an unbiased path that asks for 3 of 4 planes without the veto measures paths that ask for 4 of 4 | `td1_reference_not_independent`: both cut on the same planes | Method `bootstrap`. It passes if the terms and the windows of the two coincidences agree; otherwise it stays open, as in `space`, and the path has to state counts of planes, which loses the logic of each plane and the window. The method then does not say that the reference is prescaled and unbiased | Closed: `implied_reference` in a plan, with the inefficiency of the reference and its uncertainty; TD1 compares the logic. Proposed: a plan states that the path implies the reference, checked on `k-of-n` nodes too; the reference's own inefficiency is a required number | space S1 (6 errors) |
| `path-without-cut`: a burst store, a scouting path or a beam gate accepts every event that reaches it | `td1_plan_missing`, `td1_probed_variables_missing`; `td5_variable_not_bound` where the seed cuts on a variable; as an unbiased path `td2_budget_share_missing` and `td2_path_not_sized` | Repeat the plan and the binding of the seed; or drop the path and let its seed write the stream, which loses its rate in that stage. Without a seed there is no plan to repeat | Closed: operator `accept`; the plans and bindings of the seeds count, and no share is asked where the path has no prescale. Proposed: operator `accept`; TD1 and TD5 take the plans and the bindings of the seeds, and ask for nothing where there is no seed; TD2 asks for no share where nothing limits the path | lartpc 15, software S17, collider 9, xenon 18 (operator only: xenon 11) |
| `lossless-streaming-stage`: a buffer takes a continuous stream and discards nothing | `td8_unreduced_sample_missing` | An unreduced sample with the fraction 1; it needs the name of a sizing plan, which has no meaning here. Or leave out `streaming` | Closed: TD8 leaves out a streaming stage without paths. Proposed: tD8 leaves out a stage without paths | lartpc 21, xenon 18 |
| `time-per-thread`: a processing time for each thread, and a farm counted in cores. In `collider`, 600 ms at 100 kHz need 60,000 cores by the product, and the source has about 30,000; that its time counts for a thread is our reading | `td4_budget_exceeded` | State the time for a core, which the source does not give | Closed: `threads_per_core` beside `farm_cores`. Proposed: `threads_per_core`, or the basis of `cpu_s_per_event` | collider 19 |
| `no-search`: a menu made without a search, and so without a stated objective | `td6_optimization_missing`, `td11_objective_not_stated` | `user-candidates` with one candidate; an objective still has to be named | Closed: method `none`; no evaluation sample and no objective asked. Proposed: `method: none`, with the samples that set the cuts; no objective asked there | no number (all files but `software`) |
| `prescale-not-an-integer`: a prescale "can be any value greater than or equal to one" | `schema.any_of`, also with the label illustrative | A random selection in the logic of the path, which hides the prescale from TD2, TD3 and TD8 | Closed: a prescale is 0 or any number of at least 1. Proposed: a number that is 0 or at least 1 | collider 20 |
| `rates-from-monitoring`: rates read from the online monitoring of a running menu | `input_unresolved`, `td10_input_unknown` | none tried | Closed: source class `online-monitoring`. Proposed: value `online-monitoring` of `source_class` | collider 8, score 14 |
| `dead-time-throttled-or-measured`: dead time from throttling, or a measured live fraction | `input_unresolved`, `td4_input_unknown`, `td11_input_unknown` | none tried | Closed: models `throttled` and `measured`, with `live_fraction` in each row of `live_time`. Proposed: models `throttled` and `measured`, with the measured fraction | collider 12, xenon 4 |
| `other-search-method`: a gradient search | `input_unresolved` | none tried | Closed: method `other` with `method_description`. Proposed: value `other` with a description | software S10 |
| `majority-without-window`: at least k of n objects or layers of one event | `td7_statement_missing` | Write out the combinations with `or` and `and`, which grows fast with n | Closed: TD7 asks for accidentals where the node has a window or the path is of a class with one; else a warning. Proposed: tD7 asks for a window and accidentals only for a class with a window | ee B9, collider 11, telescope N7 |
| `veto-on-a-seeded-path`: a path of a later stage rejects events with a veto | `td0_veto_not_allowed`; as a coincidence with one term `td7_statement_missing` | An upper cut on the veto variable; its two losses are then not asked for | Closed: `veto` on the whole logic of a path with seeds; its two losses are asked. Proposed: `veto` on any path with seeds | telescope N7 |
| `unbiased-path-for-rates`: an unbiased path that serves the rate estimate and no efficiency | `td2_path_not_sized` | Role `monitoring`, which hides that the path is unbiased | Closed: `purpose` of an unbiased path: `efficiency` or `rates`. Proposed: a purpose of the path, or a sizing for the rates | no number (review 3) |

## 2. A rule stays silent where it should speak

| Gap | Proposal | Found in |
| --- | --- | --- |
| `subsystem-orthogonal` compares variable names only: a cluster angle and a track angle pass as independent | Subsystem of each path or input, compared by TD1 | ee B1 |
| Path and reference share a seed that nothing measures: the loss at that seed is invisible | Warning in TD1 | xenon 14 |
| A path without `prescale` counts as 1 | Warning if no prescale is stated | collider 16 |
| One unknown edge of a condition interval switches off the cover check of every column; no open interval | Check the known edges; allow an open end | collider 15 |
| Buffer: inflow, outflow, size and decision time are never compared | TD4 check of the filling and of the depth against the latency it covers | software S2, lartpc 1 |
| No accidental or fake rate is asked of a window multiplicity | TD7 reads `accidentals` there, too | lartpc 8, telescope N1 |
| Hits, modules and events are compared as if they were the same rate | Unit of the decision of a stage | telescope N3 |

## 3. Information lost in several architectures

| Gap | Proposal | Found in |
| --- | --- | --- |
| Measured efficiency: value, bound, uncertainty, data/simulation factor, period, denominator selection, process, group of paths; several references in one estimator with a combined prescale; a product of factors over stages | `result[]` in a plan, `paths` (OR), `reference_paths` and `estimator`, `factors` (plan ids) in `combination`, `denominator_selection`, `process` | ee B3 to B6, space S2, S3, S9, lartpc 9, xenon 2, telescope N8, N15 |
| Efficiency from simulated events has no method; `injection.rate_hz` is required even where no rate is injected | Method `simulation`, only with status `provisional` and a bias check on data; `not-applicable` for `injection.rate_hz` | telescope N8, lartpc 10, xenon 1 |
| Budget of a stream; rate and bandwidth of a stream | Optional budget and rates in a stream, read by TD4 | software S4, collider 2, 4, telescope N12, N13 |
| Peak and average limit of one quantity; limit for each column; external hold of a buffer | Two limits; limits by column or variation; `hold_on` (paths) of a stage | lartpc 5, 6, telescope N12, software S11, xenon 12 |
| Peak or mean rate; class of a rate from the running menu or a design target | Statistic of a rate; values for `source_class` | collider 7, 8, software S13, telescope N9 |
| Readout window of a trigger, merging of windows | `readout_window` of a path or stream | lartpc 2, telescope N5, xenon 5 |
| Data held in a buffer until another stage decides | `holds_data_for` of a stage | lartpc 1, xenon 6, software S1 |
| Threshold that changes with the column or the date | Cut values by column, or paths marked as variants of one | collider 6, space S4, ee B7 |
| Several cuts on the same object; "at least one object with ..." | Node that counts objects passing its terms, no accidentals asked | collider 11, ee B9, telescope N7 |
| What a multiplicity counts, and its topology | `counted_paths`, `channels`, `neighbourhood` | telescope N1, N4, lartpc 12, 13, xenon 7 |
| Dead time from a full memory or of single channels (throttling and measured fractions: group 1) | Model `buffer-full`; scope stage or channel | collider 12, space S6, S7, telescope N14, xenon 4 |
| Values that are bounds or ranges | Bound or range beside a value | software S14, space S5, S10, telescope N10, lartpc 19 |
| Event size by column, content by path or class of hit, size before or after reduction, part of an event kept | Sizes by column; content of a path; reduction of a path | collider 5, software S6, space S13, telescope N6, lartpc 16, xenon 13 |
| A stage or path that decides without acting, or is switched off; a path that did not exist in a column; decision bits recorded in the events of other paths | State `active`, `shadow`, `off`; columns in which a path exists; `recorded_in` | score 1, 2, space S8, ee B8 |
| Groups of paths or signals with a number of members | `member_count` | software S5, S9, telescope N16 |
| Several objectives, required efficiency, value of the figure of merit, gain over the existing menu | Objective for a set of paths; `results[]`; requirements | collider 13, score 3, lartpc 9, telescope N15, software S8 |
| Unreduced sample given as a rate, a share of the time, or without a sizing | `rate_hz` or `time_fraction`; `sizing_plan` may be `unknown` | lartpc 18, xenon 10 |
| Strict comparisons, "not", categories | `>` and `<`; operators `not`, `category` | collider 17, score 15, ee B10, space S11, telescope N6 |

## 4. Information lost in one architecture

| Gap | Found in |
| --- | --- |
| Calibration task that reads a buffer and gates a later stage (the reason for the buffer) | software S1 |
| Processors other than CPU cores; logic resources of an FPGA | software S3, score 6 |
| Cut stated as the fraction of events that it rejects | software S16 |
| Rate as the working point of a score; training sample and version of a score model; incomplete existing menu | score 4, 5, 10, 11 |
| Emulator agreement as fired in each and mismatches, and its sample | score 8, 9 |
| Processing delay of a stream | collider 1, telescope N13 |
| Failure of a veto to reject; veto on a whole stage with a length | space S10, xenon 3 |
| Latency of a single path; allowed absolute rate of a path | score 7, lartpc 3, 8 |
| Rates for each process or for a condition bin | telescope N11, space S5 |
| Upper limit of a multiplicity; threshold by group of channels; repeatable offline decision | xenon 17, 9, 16 |
| Input bandwidth of a stage; coincidence of several detector modules, limits shared by them | lartpc 7, 4, 5 |

## 5. Cosmetic

software S7, S12, S15; ee B11, B12, B13; collider 14, 18; score 12, 13; telescope N2; lartpc 11, 14, 17, 20; xenon 8, 15. N2 (a window given as a
half width) can cause an error of a factor 2 and needs at least a sentence in the schema.
