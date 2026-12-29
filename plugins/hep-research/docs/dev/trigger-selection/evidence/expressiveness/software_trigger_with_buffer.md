# software_trigger_with_buffer.json

Written for `trigger-design/1-rc`: the gaps, forms and counts of findings below are those of that version. The JSON file is now at `trigger-design/1`; `../../schema-decisions.md` says what changed.

Sources, all read on 2026-12-27 from arxiv.org (PDF): 2506.20309v2 full text and Figures 1, 2; 2305.10515 sections 10.5, 10.6 (first part), 11 to 11.5.3, the stream passage and Table 13 of 12.8.3 (p. 177), and Fig. 124 with footnote 91 only;
2503.19582 text and Figure 6; 2502.09557v2 full text.

**The source of the task does not hold the whole architecture.** arXiv:2506.20309 describes the offline "Sprucing". It names two trigger stages and the streams, but no
disk buffer, no online calibration, no first-stage lines, no CPU figure and no figure of merit. These come from three further papers: 2305.10515 (its Ref. [2]),
2503.19582 (its Ref. [15]) and 2502.09557 (Ref. [6] of 2503.19582). Every object cites the paper that it follows.

## 1. Numbers (18)

Page: printed page. Paths start at `extension`.

| JSON path | value | source | place | sentence or cell |
|---|---|---|---|---|
| graph.stages[0].budget.rate_hz | 1.0e6 (1 MHz) | 2502.09557 | 2.1, p. 5 | "ORlimit is usually 1 MHz." |
| graph.stages[1].budget.buffer_bytes | 3.0e16 (30 PB) | 2305.10515 | 11.2.1, p. 145 | "result in an optimal buffer size of around 30 PB" |
| graph.stages[1].budget.buffer_s | 288000 (80 h) | 2305.10515 | 11.2.1, p. 146 | "80 hours of LHC collisions to be buffered at an HLT1 output rate of 1 MHz" |
| graph.stages[2].budget.bandwidth_Bps | 1.0e10 (10 GB/s) | 2506.20309 | 2.1, p. 3 | "a design data rate to tape of 10 GB/s" |
| graph.stages[3].budget.bandwidth_Bps | 3.5e9 (3.5 GB/s) | 2506.20309 | 2.1, p. 3 | "reduce this data rate to 3.5 GB/s where it can reasonably be saved to disk" |
| graph.streams[1].event_size_bytes | 114900 (114.9 kB) | 2506.20309 | Table 2, p. 8 | FULL, before Sprucing |
| graph.streams[2].event_size_bytes | 13400 (13.4 kB) | 2506.20309 | Table 2, p. 8 | TURBO, before Sprucing |
| graph.streams[3].event_size_bytes | 176900 (176.9 kB) | 2506.20309 | Table 2, p. 8 | TURCAL, before Sprucing |
| graph.streams[4].event_size_bytes | 33800 (33.8 kB) | 2506.20309 | Table 2, p. 8 | FULL, after Sprucing |
| graph.streams[5].event_size_bytes | 10200 (10.2 kB) | 2506.20309 | Table 2, p. 8 | TURBO, after Sprucing |
| graph.streams[6].event_size_bytes | 21200 (21.2 kB) | 2506.20309 | Table 2, p. 8 | TURCAL, after Sprucing |
| paths[4].logic.terms[2].value | 2900 MeV | 2305.10515 | 11.3.2, p. 149 | "requires that the dimuon invariant mass be above 2900 MeV" |
| rate_estimate.columns[0].stages[0].or_rate_hz | 1.0e6 (1 MHz) | 2503.19582 | 2.2, p. 5 of the PDF | "an input rate of around 1 MHz (nominal HLT1 output rate)" |
| rate_estimate.columns[0].stages[0].usage.input_rate_hz | 3.0e7 (30 MHz) | 2502.09557 | 2.1, p. 5 | "events per second that HLT1 processes at nominal luminosity during data taking (~ 30 MHz)" |
| rate_estimate.columns[0].stages[1].bandwidth_Bps | 3.44e9 (3.44 GB/s) | 2503.19582 | Fig. 6, p. 8 of the PDF | Total, "Current" |
| rate_estimate.columns[0].stages[1].paths[0].bandwidth_Bps | 6.7e8 (0.67 GB/s) | 2503.19582 | Fig. 6 | Full, "Current" |
| rate_estimate.columns[0].stages[1].paths[1].bandwidth_Bps | 2.42e9 (2.42 GB/s) | 2503.19582 | Fig. 6 | Turbo, "Current" |
| rate_estimate.columns[0].stages[1].paths[2].bandwidth_Bps | 3.0e8 (0.3 GB/s) | 2503.19582 | Fig. 6 | TurCal, "Current" |

Unit changes: k, G, P are powers of ten; 80 h = 288000 s. "Around", "usually" and "nominal" are lost in the plain numbers. 30 PB and 80 h are the result of a simulation of the
fill structure for the best buffer size, encoded as limits. The three streams of Fig. 6 add up to less than the total, because the total also holds three technical streams.
The measured disk bandwidths and the nominal first-stage rate do not belong to one operating point: in October 2024 the first stage "had been deliberately loosened to allow
20% more output" (2503.19582, sec. 3, p. 6 of the PDF). The calibration stream holds the entire event (2305.10515, 12.8.3, p. 177: "the FULL and TurCal streams, where the entire
event is persisted").
The sources differ on the calibration stream offline: 2506.20309 (2.1, p. 5) describes only a reduced content for each line, 2305.10515 (12.8.3, p. 177) says that the events of
the FULL and TurCal streams are "slimmed and filtered offline". The variables of paths[12] are therefore `unknown`. Rates of the streams are given only as fractions to tape (FULL 26%,
Turbo 68%, TurCal 6%; 2305.10515, Table 13), so the offline rates stay `unknown`.
2305.10515 (p. 144) also gives 2 MHz as the maximal output rate that the system should support; the limit in the file is the working one.

## 2. Constructs

| Construct | JSON path |
|---|---|
| G1 budget vector | graph.stages[0].budget (rate, bandwidth unknown), graph.stages[1].budget (buffer_bytes, buffer_s), graph.stages[2].budget (bandwidth, CPU per event and cores unknown), graph.stages[3].budget |
| G2 graph of stages | graph.stages: first_software_stage -> disk_buffer -> second_software_stage -> offline_selection |
| G4 figure of merit for many signals | objective (multi-signal, weighted, four groups of signals); optimization |
| G9 streams | graph.streams (seven, with content; six with a size) |
| also used: G3 path classes | paths[].class: event, score, calibration |

Warnings of the validator (no error): td1_plan_missing 10, td5_variable_not_bound 10, td1_cut_not_probed 6, td4_dead_time_not_stated 4, td1_path_cuts_not_stated 4,
td4_usage_without_limit 4, td4_input_unknown 3, td4_column_missing 2, and one each of td0_logic_parameter_not_stated, td4_robustness_not_stated, td5_offline_binding_not_stated,
online_inputs_not_stated, td1_probed_variables_missing, td3_rate_uncertainty_not_stated, td10_input_unknown, project_check_required. 49 listed unknowns are "unresolved".

## 3. Gaps

| # | What the source describes | Nearest form used | What is lacking | Compatible change | Severity |
|---|---|---|---|---|---|
| S1 | Calibration and alignment run on samples taken from the buffer; their constants go back to the first stage and are required before the second one starts (2305.10515, 10.5.2, 11.5) | notes of disk_buffer and second_software_stage; a calibration path and its stream | `after` is an event flow. There is no task that reads a buffer and gives conditions, no "stage waits for", and a feedback edge would be a cycle | optional `graph.conditions_tasks[]`: reads (stage or stream), feeds (stages), required_before (stages), duration_s | loses information; it is the reason for the buffer |
| S2 | The second stage also works between fills and has to process about half of the first-stage output rate (2305.10515, 11.2.1; 2502.09557, 1.2) | none in the file | A buffer stage may state its own output rate, and the second stage then takes it as input without a finding (tried with synthetic numbers). But no rule compares inflow, outflow, event size and buffer size, so an overflow is not found | optional `duty_cycle` or drain rate of a buffer stage, and a TD4 check of the filling | loses information |
| S3 | The first stage runs on GPUs: around 500 can be installed, around 200 are needed (2305.10515, 11.2.1). The second stage runs on more than 3000 servers (10.6, p. 141; about 3500 nodes in footnote 91, p. 178), at 296.2 Hz on one representative server in simulation (Fig. 124, p. 180) | text in the notes of the first budget; cpu_s_per_event and farm_cores of the second stage `unknown` | Computing is CPU seconds per event and cores only. A number of servers and a throughput for each server cannot be stated, and do not convert without the number of cores | optional `processors {kind, limit, throughput_hz_per_processor}` | loses information |
| S4 | Bandwidth targets for each stream: 5.9, 2.5, 1.6 GB/s to tape (2506.20309, Fig. 1) and 0.8, 2.5, 0.2 GB/s to disk (2503.19582, Fig. 6) | stage totals only | A budget belongs to a stage, not to a stream. In Fig. 6 the calibration stream is above its own target while the total is below its target; TD4 cannot see this | optional `bandwidth_budget_Bps` of a stream, compared with the sum of stream_bandwidth_Bps | loses information |
| S5 | 401, 2502 and 147 lines in the three streams (2506.20309, 2.1); targets are set for small groups (2503.19582, 1) | one path for each group, logic `external` | A path cannot stand for a group of lines; the count and the internal overlap are lost, and TD1 and TD5 ask for one plan and one binding for the group | optional `member_count` and `members_file` of a path | loses information |
| S6 | Each line chooses what is kept; several lines give the union of their requests (2305.10515, 11.4.2) | event_content and average size of the stream | Content and size belong to the stream. An event size that depends on the lines that fired is only possible through the bandwidth of each pattern | optional `persisted_content` and `event_size_bytes` of a path, with a union rule | loses information |
| S7 | Tape streams are written by one stage and read by the next; the disk streams have other content | separate streams `*_tape` and `*_disk` | A stream does not name the medium or the stage that writes and reads it; that is seen from the paths only | optional `written_by`, `read_by`, `medium` of a stream | cosmetic |
| S8 | Loss = sum of w_i (1 - eff_i / eff_i_max)^2, eff_i scaled by limit/rate above the limit (2502.09557, 2.1) | `efficiency-at-budget`, `weighted` | No value of figure_of_merit for a loss relative to the best single-channel efficiency, no per-signal reference value, no soft budget penalty | enum value `normalised-efficiency-loss`; optional `reference_efficiency` of a signal; optional `budget_penalty` | loses information; the encoded name is not the published function |
| S9 | 80 channels, weights usually one for each channel (2502.09557, 2.1) | four groups with unknown weights | A signal cannot be a group with a number of members; the weight of a group is not the weight of a channel | optional `member_count` of a signal, or a file with the list | loses information |
| S10 | Gradient search (Adam), compared with a genetic algorithm (2502.09557, 2.2) | method `unknown`, with a note | `optimization.method` has only grid, nsga2, knapsack, user-candidates. `unknown` is wrong here: the method is known | enum value `gradient` or `other` with `method_description` | loses information |
| S11 | Tunings at several limits between 0.5 and 1.5 MHz (2502.09557, 2.1, 3) | one limit | A variation changes rates, not limits; a prescale column cannot have another budget | optional `budget` in a variation or a column | loses information |
| S12 | Selection by a curve in the plane of two variables (2502.09557, 1.3) | `external` with cut_variables | No node for a cut on two correlated variables; it is opaque for TD1 and TD5 | optional op `region` with variables and an expression as text | cosmetic |
| S13 | Nominal rates of one stage beside measured ones of another; targets of a design report | source_class `unknown` | source_class has no value for a nominal or target rate, nor for rates measured behind the first stage, and it is set for a column, not for a stage | enum values `design-target`, `triggered-data`; optional `source_class` of a stage | loses information |
| S14 | First-stage bandwidth given as a range, 70 to 200 GB/s (2305.10515, Fig. 108) | bandwidth_Bps `unknown` | A leaf is one number | optional `low` and `high` beside a value, or a stated range type | cosmetic |
| S15 | Full and incremental repeated offline passes over the same tape data (2506.20309, 2.2) | text in the notes of offline_selection | No repeated pass of a stage | none proposed; outside a trigger design | cosmetic |
| S16 | The occupancy cut before the first stage rejects "the 7% of busiest minimum bias events" (2305.10515, 11.3.1, p. 147) | threshold on tracker_occupancy, value `unknown` | A threshold node holds a value, not the fraction of events that it rejects or the reference sample of that fraction | optional `rejected_fraction` with its sample beside `value` | loses information |
| S17 | The turbo stream passes the offline stage without a selection; it is only split into sub-streams (2506.20309, 2.1, p. 4) | a physics path of the offline stage: `external` with cut_variables [], probed_variables [] | No operator for "accept every event". Written as a path, it gets E td1_plan_missing and E td1_probed_variables_missing outside `illustrative`, though there is nothing to probe. The errors can be avoided: without the path, and with turbo_disk as a second stream of its seed exclusive_lines, both go and no new one comes (tried on a scratch copy). But then the offline stage has no path for this stream: its measured bandwidth (2.42 GB/s) has no row there (E td0_unresolved_id if it is kept), and the disk bandwidth counts for the second software stage, or is entered there as 0. A stage without paths does not help, because it passes the other streams too and writes none; the role monitoring is false | op `accept`; TD1 and TD5 take the plan and the bindings of the seeds for such a path | loses information; no refusal, since a form without the errors exists |

Not encoded, though the schema may allow it: the heavy-ion streams (2506.20309, 2.2) and the technical streams of 2503.19582, Fig. 6.
