# Gaps of trigger-design/1-rc found by the expressiveness suite

Input for the single schema revision in T4. The eight encodings of `tests/contracts/trigger_design_expressiveness/` gave 129 single gaps;
each is kept with its source and place in `evidence/expressiveness/<encoding>.md`. This page merges them. The last column names them
by the file and their number there: `collider` = collider_two_level, `software` = software_trigger_with_buffer, `ee` = low_multiplicity_ee,
`space` = space_spectrometer, `telescope` = neutrino_telescope, `lartpc` = lartpc_burst, `xenon` = self_triggered_xenon, `score` = anomaly_score_path.

All eight files validate without an error as they are, so gate X1 needs no revision. **Group 1 must be closed in T4:** there a published, correct
design would be refused once it is not `illustrative`. For the other groups T4 decides each row: add, or decline with a reason. Every
proposal is optional and additive; none was tried yet. The errors of group 1 were seen by giving each file another status than `illustrative`.

The other errors in that trial are of three kinds:

- Missing inputs, most of them: plans, sizing, bias checks, rate columns, pattern tables, turn-on curves. One of them looks like a refusal:
  `td2_path_switched_off` in `xenon`. It goes when the plan states its sizing by column.
- Right. The source of `software` tunes and evaluates on the same samples, which TD6 refuses. TD8 asks a stage that can lose events (the thresholds of
  `telescope`, `lartpc` and `xenon`) for an unreduced sample; the sources state none, and without one the loss there is not measured.
- To be decided: `td6_optimization_missing` in every file but `software`. A design made without a search cannot say so (group 3, last row).

Further candidates from the earlier phases are in `gates/T1.md` and `gates/T2.md` ("Carried to later phases").

## 1. A rule refuses a correct published design

| Gap | Proposal | Found in |
| --- | --- | --- |
| **Looser reference on the same detectors.** An unbiased path that asks for 3 of 4 planes without the veto measures paths that ask for 4 of 4. TD1 gives `reference_not_independent`, because both cut on the same planes | A plan can state that the path implies the reference (nested logic, checked where both logics are given). The result is then conditional on the reference, whose own inefficiency is a required number with its evidence | space S1 (6 errors) |
| **Seeds are read as requirements.** `seeds` says what may start a path; the analysis may ask for one of them only. TD1 and TD5 count the cuts of every seed | A list of paths that an analysis channel requires, read by TD1 and TD5 in place of the open seed list | ee B2 (3 errors) |
| **A path that selects nothing.** A burst store, or a scouting path without a threshold of its own, accepts every event of its seed. TD1 asks for a plan and for probed variables (`td1_plan_missing`, `td1_probed_variables_missing`), though the path has no cut to probe, and TD5 for a binding | Operator `accept`; TD1 and TD5 take the plans and the bindings of the seeds for a path whose logic accepts every event | lartpc 15, software S17, collider 9, xenon 11, 18 |
| **A streaming stage that discards nothing.** TD8 asks a lossless buffer or store for an unreduced sample (`td8_unreduced_sample_missing`), though nothing is lost there | TD8 exempts a stage whose paths all accept every event | lartpc 21, xenon 18 |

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
| Averaging time of a limit; peak and average limit; limit for each column | Averaging time beside a limit; limits by column or variation | collider 3, lartpc 5, 6, telescope N12, software S11, xenon 12 |
| Peak or mean rate; class of a rate from online monitoring, the running menu or a design target | Statistic of a rate; values for `source_class` | collider 7, 8, score 14, software S13, telescope N9 |
| Readout window of a trigger, merging of windows | `readout_window` of a path or stream | lartpc 2, telescope N5, xenon 5 |
| Data held in a buffer until another stage decides | `holds_data_for` of a stage | lartpc 1, xenon 6, software S1 |
| Threshold that changes with the column or the date | Cut values by column, or paths marked as variants of one | collider 6, space S4, ee B7 |
| Several cuts on the same object; "at least one object with ..." | Node that counts objects passing its terms, no accidentals asked | collider 11, ee B9, telescope N7 |
| What a multiplicity counts, and its topology | `counted_paths`, `channels`, `neighbourhood` | telescope N1, N4, lartpc 12, 13, xenon 7 |
| Dead time from throttling, a full memory, single channels; a measured live fraction | Models `throttled`, `buffer-full`, `measured`; scope stage or channel | collider 12, space S6, S7, telescope N14, xenon 4 |
| Values that are bounds or ranges | Bound or range beside a value | software S14, space S5, S10, telescope N10, lartpc 19 |
| Event size by column, content by path or class of hit, size before or after reduction, part of an event kept | Sizes by column; content of a path; reduction of a path | collider 5, software S6, space S13, telescope N6, lartpc 16, xenon 13 |
| A stage or path that decides without acting, or is switched off; a path that did not exist in a column | State `active`, `shadow`, `off`; columns in which a path exists | score 1, 2, space S8, ee B8 |
| Groups of paths or signals with a number of members | `member_count` | software S5, S9, telescope N16 |
| Several objectives, required efficiency, value of the figure of merit, gain over the existing menu | Objective for a set of paths; `results[]`; requirements | collider 13, score 3, lartpc 9, telescope N15, software S8 |
| Unreduced sample given as a rate, a share of the time, or without a sizing | `rate_hz` or `time_fraction`; `sizing_plan` may be `unknown` | lartpc 18, xenon 10 |
| Strict comparisons, "not", categories | `>` and `<`; operators `not`, `category` | collider 17, score 15, ee B10, space S11, telescope N6 |
| A design made without a search | `method: none` in `optimization`, with the samples that set the cuts | all files but software (no number) |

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
