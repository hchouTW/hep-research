# lartpc_burst.json

Written for `trigger-design/1-rc`: the gaps, forms and counts of findings below are those of that version. The JSON file is now at `trigger-design/1`; `../../schema-decisions.md` says what changed.

Source: arXiv:2002.03010, "DUNE Far Detector Technical Design Report, Volume IV: Far Detector Single-phase Technology". It is the volume that holds the
data acquisition chapter (Chapter 7, from printed page 7-403), so no other volume was needed. Read on 2026-12-27: section 1.9 and sections 7.1 to
7.3.4 (without 7.2.2), 7.4.2.1 to 7.4.2.3 from the text layer of the PDF (Figure 7.5 through its text labels; Figures 7.18 to 7.20 captions only). Pages are the printed ones.

The source has three levels: primitives, candidates, module-level decision. It names **no separate level of trigger activities**; the
task's "activities" are therefore not encoded.

Validator: ok, 0 errors, 71 warnings, 41 unresolved findings; 42 leaves are unknown, each listed with its reason (the one inside `accidentals` is reported as a warning). 16 numeric leaves.

## 1. Numbers

`S` = `extension.graph.stages`, `P` = `extension.paths`, `R` = `extension.rate_estimate.columns[nominal].stages[0]`. Source id: arxiv:2002.03010 everywhere.

| JSON path | value | source id | place | sentence or cell |
|---|---|---|---|---|
| S[raw_data_buffer].budget.buffer_s | 10 | arxiv:2002.03010 | 7.2.1.2, p. 7-413 | "retain all unbiased data while processing up to 10 s of data for the trigger decision preceding a SNB trigger" |
| S[raw_data_buffer].budget.bandwidth_Bps | 1.5e12 | arxiv:2002.03010 | Table 7.2, SP-DAQ-1, p. 7-409 | "1.5 TB/s per single phase detector module" (TB to B) |
| S[output_buffer].budget.buffer_s | 604800 | arxiv:2002.03010 | 7.3.4.3, p. 7-430 | "sufficient to buffer the nominal output of the entire FD for about one week" (week to s) |
| S[high_level_filter].budget.storage_or_downlink_Bps | 1.25e9 | arxiv:2002.03010 | Table 7.2, SP-DAQ-2, p. 7-409 | "10 Gb/s average storage throughput; 100 Gb/s peak temporary storage throughput per single phase detector module" (bit to byte) |
| graph.streams[localized_record].event_size_bytes | 6.5e9 | arxiv:2002.03010 | Table 7.3, p. 7-414 | "Full size of Localized Event Record per Module 6.5 GB" |
| graph.streams[extended_record].event_size_bytes | 1.2e14 | arxiv:2002.03010 | Table 7.3, p. 7-414 | "Full size of Extended Event Record per Module 120 TB" |
| P[high_energy_candidate].logic.value | 10 | arxiv:2002.03010 | 7.3.3, p. 7-422 | "algorithms for creating high-energy trigger candidates target a trigger efficiency of 50% at 10 MeV visible energy" |
| P[localized_high_energy].logic.value | 10 | arxiv:2002.03010 | 7.4.2.3, p. 7-444 | "the corresponding effective threshold for localized triggers for the system is at ∼10 MeV" |
| P[random_request].logic.rate_hz | 5.208333e-4 (45/86400) | arxiv:2002.03010 | Table 7.1, p. 7-412 | "Random triggers 60 TB; 45 per day; 5.4 ms readout" (per day to per s) |
| P[beam_coincidence].logic.terms[0].value | 10 | arxiv:2002.03010 | Table 7.1, p. 7-412 | "10 MeV threshold in coincidence with beam time, including cosmic coincidence" |
| P[single_low_energy_interaction].logic.value | 10 | arxiv:2002.03010 | Table 7.2, SP-DAQ-8, p. 7-411 | "trigger and acquire data on visible energy deposition > 10 MeV of single neutrino interactions" (`>` written as `>=`) |
| P[extended_low_energy_burst].logic.window_s | 10 | arxiv:2002.03010 | 7.3.3.3, p. 7-427 | "low energy candidates found in coincidence over the integration period of up to 10 s across the full detector module" |
| R.or_rate_hz and R.pattern_table.patterns[0].rate_hz | 1e7 | arxiv:2002.03010 | 7.3.3.1, p. 7-426 | "dominated by the rate of decay of naturally occurring 39Ar, which is about 10 MHz per module" |
| R.bandwidth_Bps and R.pattern_table.patterns[0].bandwidth_Bps | 2e8 | arxiv:2002.03010 | 7.3.3.1, p. 7-426 | "a detector module trigger primitive aggregate rate of 200 MB/s" |

The threshold of the localized trigger is the effective one (section 1.9, p. 1-16/1-17, says "as low as 10 MeV"). The cut itself is on the summed ADC value of a candidate and
has no published value; full efficiency is required above 100 MeV (Table 7.2, SP-DAQ-7).

Decimal prefixes are assumed (1 GB = 1e9 B). The pattern table repeats the total because the stage has one path; it adds no information.

Readings that are mine and not the source's: the order buffer then primitives (they run in parallel, gap 1); the place of the random trigger
(the source does not say where it is made); `seeds` of the beam path; that calibration and random records pass the high-level filter.

The source is not consistent in three places that touch the encoding. (a) Section 1.9 says "An extended high-energy trigger will open a readout window of 100 s"; chapter 7 says extended
low-energy trigger throughout. Chapter 7 is used.
(b) Order of output buffer and high-level filter: 7.3.4, p. 7-428, has "serving them to the high level filter and storing the filtered data into the output buffer";
7.3.1 (p. 7-417) and 7.3.4.3 (p. 7-430) have the buffer first, since it "decouples the production of data from filtering". The file has buffer, then filter. The 10 Gb/s stand at the filter
because it is the last stage; they are a storage throughput that the source requires, not a limit of the filter.
(c) Rate into the burst store (7.3.2, p. 7-420): each readout unit "must accept the full data rate", but "4 Tbit/s guarantee the ability to store two SNB events simultaneously",
while the full stream of 1.5 TB/s is 12 Tbit/s. The bandwidth of the burst store stays unknown for this reason.

Left out on purpose: the photon-detector branch. It has its own primitives and candidates in parallel to those of the time projection chamber, and both are combined at the module-level
trigger (7.3.3, p. 7-422; Figure 7.7). The schema could hold it as a second pair of stages; the source validates the TPC branch only, so that one is encoded.

Warnings: td1 (plan_missing x9, path_logic_not_stated x3, probed_variables_missing x3, bias_check_missing x3, input_unknown x3), td2 (sizing_missing x3,
path_not_sized x2, input_unknown x2), td3 rate_uncertainty_not_stated, td4 (usage_without_limit x8, column_missing x7, input_unknown x2,
robustness_not_stated), td5 (variable_not_bound x12, offline_binding_not_stated), td8 (fraction_not_sized x2, unreduced_sample_missing,
streaming_not_stated), td0 no_output_stream (beam_spill_prediction), td10 input_unknown, td11 objective_not_stated, td13 rate_samples_not_stated,
online_inputs_not_stated, project_check_required.

## 2. Constructs

| construct | JSON path |
|---|---|
| G1 budget vector | S[raw_data_buffer].budget (buffer_s, bandwidth_Bps, buffer_bytes); S[output_buffer].budget (buffer_s, buffer_bytes); S[high_level_filter].budget (storage_or_downlink_Bps, cpu_s_per_event) |
| G2 stage graph | S[*].after: eight stages of kinds buffer, front-end-self-trigger, software, filter; two first stages, one side branch (burst_store) |
| G3 path classes | P[channel_primitive] self-trigger-channel; P[extended_low_energy_burst] time-window-multiplicity; external, calibration, periodic-random |
| G9 streams | graph.streams: localized, extended, primitives |

## 3. Gaps

| what the source describes (place) | nearest form used | what the schema or a rule lacks | how a compatible change could close it | severity |
|---|---|---|---|---|
| 1. Raw data wait in a buffer beside the trigger chain; the module-level command reads the selected channels and times back from it (7.3.2, p. 7-420; Fig. 7.3) | the buffer in `after` of the primitives and also of output_buffer and burst_store, which read from it | narrower than first stated: the read-back edge exists. Missing is its meaning, "held until the decision of stage X", and a rule that compares the buffer depth with the decision time | optional `stage.holds_data_for: [stage ids]`; TD4 then compares buffer_s with the summed latency_s | loses information |
| 2. Each trigger opens its own readout window: 5.4 ms, or 100 s for a burst (Table 7.3; 7.3.3, p. 7-425); 30 s is required, 100 s the goal (p. 7-407) | words in `event_content`; no value in the file | no readout window (length, part before the trigger) on a path or stream | optional `readout_window {before_s, after_s or length_s}` on path or stream | loses information (it defines a burst trigger) |
| 3. Burst decision has up to 10 s, localized decision needs no more than one second of buffer (7.3.2, p. 7-420) | one buffer_s for the longer case; latency_s unknown | latency_s is per stage, not per path | optional `path.latency_s` | loses information |
| 4. Triggers of several modules: a module reads out on the burst command of another one, and the interface forms a coincidence of the modules (7.3.3.4, p. 7-427) | an external path in a second first stage | commands go both ways between equal module graphs, which would be a cycle; no repeated subgraph and no level above the module | optional `graph.replicas` and an external input that names the emitting path; or record as out of scope | loses information |
| 5. 30 PB/year for all four modules; 0.3 Hz mean readout rate when all four are read out (7.2.1.1, p. 7-407) | left out; rate_hz of the module-level stage is unknown, the per-module 10 Gb/s is used | budgets belong to one stage of one graph; no shared budget, no integral per year | optional top-level `shared_budgets [{quantity, value, period, scope}]` | loses information |
| 6. Storage: 10 Gb/s average and 100 Gb/s temporary peak (Table 7.2, SP-DAQ-2) | average only | a limit has one value, without averaging time | optional `averaging_s` or a second `peak` limit | loses information |
| 7. The full input stream of 1.5 TB/s must be accepted (Table 7.2, SP-DAQ-1) | bandwidth_Bps of the lossless buffer, where input equals output | limits describe the output of a stage; no input bandwidth | optional `budget.input_bandwidth_Bps` | cosmetic here, loses information for a stage that reduces |
| 8. One burst trigger per month is allotted, mostly fakes (7.2.1.1, p. 7-407; 7.4.2.3, p. 7-444) | `accidentals` on the window-multiplicity node, treatment simulated, rate_hz unknown (the length of a month is not given) | narrower than first stated: a fake rate can be written. Missing are the allotted rate of one path in absolute units (budget_share needs a stage limit), and a rule: TD7 does not ask a window-multiplicity for its fake rate | optional `path.allowed_rate_hz`; TD7 reads `accidentals` for window-multiplicity | loses information |
| 9. Requirements: > 99 % above 100 MeV; > 95 % for a burst of at least 60 interactions in 12 kt within 10 s (7.2.1.1, p. 7-407; Table 7.2) | left out | no efficiency requirement (value, signal, condition); `target` exists for sizing sigma and for robustness only | optional `path.requirements [{signal, efficiency_minimum, condition}]` | loses information |
| 10. Efficiencies of candidates and bursts come from simulated events (7.4.2.3, p. 7-444, 7-447) | plans with method unknown | no method "simulation" | add the enum value `simulation`, with status provisional and a bias check against data | loses information |
| 11. Energy-weighted burst decision: likelihood of the summed ADC distribution of the candidates over 10 s, against counting (7.4.2.3, p. 7-447) | counting form, since the source describes the weighted one as an option | narrower than first stated: a score node takes `window_s`, the statistic as `variable`, its inputs as `cut_variables`, and `score.model` (tried, no error). Missing is only that the score is formed over all candidates of the window and from which path they come (gap 12) | `counted_paths` of gap 12, allowed on a score node too | cosmetic |
| 12. Which objects a burst counts: isolated low-energy candidates (7.3.3.3, p. 7-427) | `seeds` | seeds mean "at least one of these accepted the event"; a count of accepts of a path over many events is not a seed relation, and the isolation cannot be stated | optional `counted_paths` on the window-multiplicity node | loses information |
| 13. Candidates are clusters of primitives that are near in channel and time (7.3.3.2, p. 7-426; 50 us in 7.4.2.3) | threshold on the cluster energy, text in notes | no operator for adjacency in channel and time | optional node `cluster {channel_distance, time_distance_s}`, or a free `description` on a node | loses information |
| 14. Beam path needs a candidate **and** the spill prediction; the prediction may also change the criteria of other paths (7.3.3.4) | `and` with an external node, seeds candidates only | seeds are alternatives; no conjunction of paths of two branches | optional `seeds_mode: any or all` | cosmetic (logic can carry it) |
| 15. Extended records go through extra storage, nominal ones do not; the store selects nothing (7.3.2, p. 7-420) | stage burst_store with the path burst_recording, which has no logic. Kept because it states that only burst records use the store, as the source says | the written form is refused: outside `illustrative` the path gives `td1_plan_missing` and `td1_probed_variables_missing`, though it has no cut and so nothing to probe (an external node with `cut_variables: []` does not change that). Another form is accepted: burst_store without a path, and extended_record_filter seeded by the two burst paths; both errors go and no new one comes (tried). It loses only the statement that localized records do not pass the store, because a stage without paths passes everything. The role monitoring avoids the errors but is false | an operator that accepts every event (xenon gap 11); TD1 and TD5 then take plan and bindings of the seeds | loses information |
| 16. The filter keeps parts of a record (channel and time frames), possibly lossy (7.3.3.5, p. 7-428; 7.4.2.3) | filter stage, two paths with class unknown | a path accepts or rejects whole events; no reduction of content or size | optional `path.reduction {kind, size_factor}` | loses information |
| 17. Partitions: calibration on one part of the detector during physics data taking (7.2.1.2, p. 7-413; 7.3.1) | one condition value | conditions hold for the whole graph; and a design without conditions must still name a variable and a column | allow a graph with one implicit column; partitions as out of scope | cosmetic |
| 18. Random triggers: 45 per day (Table 7.1) | random path; unreduced_sample with unknown fraction | the kept share must be a fraction of the events; a stream without events has a rate or a share of the time. `sizing_plan` is required although the source has none | optional `rate_hz` or `time_fraction`; allow `sizing_plan: unknown` | loses information |
| 19. Low-energy candidate threshold "at or below 10 MeV" (p. 7-422), primitive size "20 B to 22 B" (p. 7-426), capacity "at least a few PB" (p. 7-430) | unknown | leaves take one number, no bound or range | optional `value_range {low, high}` | cosmetic |
| 20. Extra buffer holds two burst records (7.3.2, p. 7-420); per readout unit about 0.5 TB of raw data buffer and 2 TB of burst store (Fig. 7.5, p. 7-419) | buffer_bytes unknown | no capacity in records, no size per unit times number of units | optional `units` beside a limit | cosmetic |
| 21. The raw data buffer takes a continuous stream and discards nothing (7.3.2, p. 7-420) | `streaming: true` on the buffer | TD8 asks each streaming stage for an unreduced sample, also one that reduces nothing: `td8_unreduced_sample_missing` at raw_data_buffer, an error outside `illustrative`. Without the true statement `streaming` the error is gone. (candidate_generation does reduce; its sample is the random triggers of Table 7.1, now named there) | TD8 leaves out stages of kind buffer, and stages without paths | loses information (the flag must be dropped) |
| 22. Buffers with a stated depth that select nothing: 10 s of raw data (7.2.1.2, p. 7-413), about one week of output (7.3.4.3, p. 7-430) | raw_data_buffer and output_buffer: a budget, no paths, no rate entry | outside `illustrative` a stage without paths that has a budget has no valid rate entry (tried at both stages). No entry: `td4_column_missing`. Entry without a pattern table: `td3_pattern_table_missing`. Entry with the only table that can be written, the pattern of no path: `td3_or_rate_mismatch` and `td3_bandwidth_mismatch`, since TD3 counts those events as rejected, while the schema says that a stage without paths passes on what reaches it. The table `unknown` gives no error but stays unresolved, although nothing is unknown. Without the budget the stage passes, and the depth is lost The depth can be stated in the budget of the stage that writes or reads the buffer, where TD4 checks it (test_trigger_design_refused_designs.py); the buffer then has no limit of its own. | for a stage without paths TD3 asks for no table, or takes the rates of the stages in `after` | refuses a correct design outside `illustrative` |

No gap blocks the architecture as an illustrative file. Outside `illustrative`, gap 22 refuses it: a buffer with a budget cannot state its true rates. Gap 21 asks a
lossless buffer for a sample that has no meaning there, and gap 15 refuses one way to write the burst store, for which another way exists. Gaps 2, 8, 9 and 12 matter most for burst
triggers.
