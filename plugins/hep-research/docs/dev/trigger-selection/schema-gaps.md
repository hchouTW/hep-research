# Gaps of trigger-design/1-rc found by the expressiveness suite

Input for the single schema revision in T4. The eight encodings of `tests/contracts/trigger_design_expressiveness/` gave 132 single gaps;
each is kept with its source and place in `evidence/expressiveness/<encoding>.md`. This page merges them. The last column names them
by the file and their number there: `collider` = collider_two_level, `software` = software_trigger_with_buffer, `ee` = low_multiplicity_ee,
`space` = space_spectrometer, `telescope` = neutrino_telescope, `lartpc` = lartpc_burst, `xenon` = self_triggered_xenon, `score` = anomaly_score_path.

All eight files validate without an error as they are, so gate X1 needs no revision. **Group 1 must be closed in T4:** there a correct design
is refused once it is not `illustrative`. For the other groups T4 decides each row: add, or decline with a reason. Every proposal is
optional and additive; none was tried yet.

Each row of group 1 has a test, `tests/contracts/test_trigger_design_refused_designs.py`: the smallest correct design with that property, made from the
passing synthetic design, and every error it gets. Table 1b also has another form of the same design that says nothing false and passes. T4 closes a row
when the direct form passes.

The errors that the eight files themselves give with another status (`synthetic`, `unvalidated`) are those of group 1 and:

- Missing inputs, most of them: plans, sizing, bias checks, rate columns of stages with paths, pattern tables, turn-on curves. One of them looks like a
  refusal: `td2_path_switched_off` in `xenon`. It goes when the plan states its sizing by column.
- Right. The source of `software` tunes and evaluates on the same samples, which TD6 refuses. TD8 asks a stage that can lose events (the thresholds of
  `telescope` and `xenon`) for an unreduced sample; the sources state none, and without one the loss there is not measured.

Further candidates from the earlier phases are in `gates/T1.md` and `gates/T2.md` ("Carried to later phases").

## 1. A rule refuses a correct design

### 1a. No form passes

"No form" means: none that keeps the limit or the condition and says nothing false.

| Gap | Errors, and the forms that were tried | Proposal | Found in |
| --- | --- | --- | --- |
| `budgeted-stage-without-paths`: a buffer or an event builder passes on every event and has a budget | No rate entry: `td4_column_missing`. An entry without a table: `td3_pattern_table_missing`. With the only table that can be written, the pattern of no path: `td3_or_rate_mismatch`, `td3_bandwidth_mismatch`, because TD3 counts these events as rejected. The table `unknown` stays open. Only an invented path of role `monitoring`, a false zero rate or no budget passes | For a stage without paths TD3 asks for no table and compares its rates with those of the stages in `after` | lartpc 22, xenon 19 (also the buffers of `software` and `collider`) |
| `limit-on-the-average`: "allowed to evolve during an LHC fill while ensuring that the average does not exceed 2 GB/s" | `td4_budget_exceeded` in the columns above the average. Without the limit it passes; for a buffer that is emptied to tape, the drain rate can be stated instead, which leaves the average unchecked | Averaging time beside a limit; TD4 compares such a limit with the mean over the columns, weighted with their time | collider 3 |
| `seeds-read-as-requirements`: `seeds` says what may start a path; the analysis asks for one of them only | `td1_reference_not_independent`, `td5_variable_not_bound`, because the cuts of every seed count (3 errors in `ee`). Naming the one seed passes, but says that the software level reads only that path | A list of paths that an analysis channel requires, read by TD1 and TD5 in place of the open seed list | ee B2 |

### 1b. Only a detour passes

| Gap | Errors | Detour, and what it costs | Proposal | Found in |
| --- | --- | --- | --- | --- |
| `looser-reference`: an unbiased path that asks for 3 of 4 planes without the veto measures paths that ask for 4 of 4 | `td1_reference_not_independent` (6 errors in `space`): both cut on the same planes | Method `bootstrap` on the number of planes above a threshold; the path states the counts at both thresholds. The logic of each plane and the time window are lost. With the logic of each plane, `bootstrap` stays open (`td1_chain_not_decided`) | A plan states that the path implies the reference, checked on `k-of-n` nodes too; the reference's own inefficiency is a required number | space S1 |
| `path-without-cut`: a burst store or a scouting path accepts every event of its seed | `td1_plan_missing`, `td1_probed_variables_missing`; TD5 where the seed cuts on a variable; TD2 `budget_share_missing` where it is an unbiased path | Repeat the plan and the binding of the seed for the path; or drop the path and let its seed write the stream, which loses its rate in that stage | Operator `accept`; TD1 and TD5 take the plans and the bindings of the seeds; TD2 asks for no share where nothing limits the path | lartpc 15, software S17, collider 9, xenon 18 (operator only: xenon 11) |
| `lossless-streaming-stage`: a buffer takes a continuous stream and discards nothing | `td8_unreduced_sample_missing` | State an unreduced sample with the fraction 1, for which a sizing plan must be named that has no meaning here; or leave out `streaming` | TD8 leaves out a stage without paths | lartpc 21, xenon 18 |
| `time-per-thread`: a processing time for each thread, and a farm counted in cores | `td4_budget_exceeded`: 600 ms at 100 kHz need 60,000 cores by the product; the source has about 30,000. That its time counts for a thread is our reading | Count the farm in threads | `threads_per_core`, or the basis of `cpu_s_per_event` | collider 19 |
| `no-search`: a menu made without a search | `td6_optimization_missing` in every file but `software` | `user-candidates` with one candidate | `method: none`, with the samples that set the cuts | no number |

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
| Peak or mean rate; class of a rate from online monitoring, the running menu or a design target | Statistic of a rate; values for `source_class` | collider 7, 8, score 14, software S13, telescope N9 |
| Readout window of a trigger, merging of windows | `readout_window` of a path or stream | lartpc 2, telescope N5, xenon 5 |
| Data held in a buffer until another stage decides | `holds_data_for` of a stage | lartpc 1, xenon 6, software S1 |
| Threshold that changes with the column or the date | Cut values by column, or paths marked as variants of one | collider 6, space S4, ee B7 |
| Several cuts on the same object; "at least one object with ..."; a veto on a seeded path that has no coincidence of its own | Node that counts objects passing its terms, no accidentals asked; `veto` on a path with seeds | collider 11, ee B9, telescope N7 |
| What a multiplicity counts, and its topology | `counted_paths`, `channels`, `neighbourhood` | telescope N1, N4, lartpc 12, 13, xenon 7 |
| Dead time from throttling, a full memory, single channels; a measured live fraction | Models `throttled`, `buffer-full`, `measured`; scope stage or channel | collider 12, space S6, S7, telescope N14, xenon 4 |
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
| Optimization method other than the four of the tool (gradient search) | software S10 |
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
