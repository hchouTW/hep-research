# self_triggered_xenon.json

Written for `trigger-design/1-rc`: the gaps, forms and counts of findings below are those of that version. The JSON file is now at `trigger-design/1`; `../../schema-decisions.md` says what changed.

Sources, read on 2026-12-27 from the text layer of the PDFs: arXiv:1906.00819 ("The XENON1T Data Acquisition System", full text); arXiv:2212.11032 ("The
Triggerless Data Acquisition System of the XENONnT Experiment", sections 1 to 6.3 and the start of 6.4; the rest not read). Pages are the printed ones. Figures: captions only.

The two papers describe **two systems**. The first has self-triggered channels, a database buffer and a software trigger that discards the data between
events. The second removed the software trigger: all pulses above the channel threshold are stored and events are found later. One file cannot hold both, so the file
encodes the first. The second is cited once (stage pulse_database, its section 2.2 describes the buffer and the deletion) and appears in the gaps. No number comes from it.

Nothing is **injected**: the source compares simulated waveforms with radon-220 data. `waveform-injection` is the nearest method (gap 1).

Validator: ok, 0 errors, 75 warnings, 41 unresolved (all listed unknowns, each with its reason). 56 numeric leaves: 18 values and 38 settings 0 or 1.

## 1. Numbers

`S` = `extension.graph.stages`, `P` = `extension.paths`, `C` = `extension.rate_estimate.columns`. Source id: arxiv:1906.00819 everywhere.

| JSON path | value | source id | place | sentence or cell |
|---|---|---|---|---|
| S[channel_digitization].budget.bandwidth_Bps | 3e8 | arxiv:1906.00819 | 2.1, pp. 3-4 | "a maximum readout rate of 300 MB/s is achieved for the complete system" |
| S[channel_digitization].budget.latency_s | 1.022e-5 | arxiv:1906.00819 | 2.3, pp. 6-7 | "delayed at the input stage in a FIFO by a user configurable time of up to 10.22 µs (XENON1T uses this maximum value)" |
| S[pulse_database].budget.buffer_s | 21600 | arxiv:1906.00819 | 3.1, p. 9 | "pre-trigger data is stored in the buffer databases for six hours before being cleared" (h to s) |
| S[software_trigger].unreduced_sample.columns[trigger_disabled].fraction | 1 | arxiv:1906.00819 | 3.2, p. 9 | "Lower-energy signals can still be studied in special run modes where the trigger is disabled" |
| S[software_trigger].unreduced_sample.columns[five other modes].fraction | 0 | arxiv:1906.00819 | 3, p. 8 | "The data in between events [...] is discarded to save storage space, except in special run modes" |
| graph.streams[events].event_size_bytes | 1.68e6 | arxiv:1906.00819 | Table 1, p. 3 | "Dark matter search mode; 6; 1.68" (MB) |
| graph.streams[led_waveforms].event_size_bytes | 3.0e5 | arxiv:1906.00819 | Table 1, p. 3 | "LED; 450; 0.30" (MB) |
| P[channel_self_trigger].logic.value | 15 | arxiv:1906.00819 | 2.1, p. 4 | "The self-trigger threshold was set to 15 ADC counts, or 2.06 mV for the majority of channels" |
| P[s1_trigger].logic.minimum_multiplicity | 50 | arxiv:1906.00819 | 3.2, p. 9 | "with the coincidence level set to 50 pulses for S1 and 60 pulses for S2" |
| P[s2_trigger].logic.minimum_multiplicity | 60 | arxiv:1906.00819 | 3.2, p. 9 | same sentence |
| P[s1_trigger].logic.window_s | 1e-7 | arxiv:1906.00819 | 3.2, p. 9 | "recognizing the tight time coincidence (within 100 ns) of S1 signals" |
| C[dark_matter_search].stages[0].or_rate_hz | 5 | arxiv:1906.00819 | 3.2, p. 11 | "At the XENON1T background event rate of ∼5 Hz, the output data stream is approximately 30 GB/hour" |
| C[dark_matter_search].stages[0].bandwidth_Bps | 8333333.33 (30e9/3600) | arxiv:1906.00819 | 3.2, p. 11 | same sentence (GB/hour to B/s) |
| C[radon_220_calibration].stages[0].or_rate_hz | 100 | arxiv:1906.00819 | Table 1, p. 3 | "220Rn; 100" (maximum event rate, Hz) |
| C[krypton_83m_calibration].stages[0].or_rate_hz | 200 | arxiv:1906.00819 | Table 1, p. 3 | "83mKr; 200" |
| C[americium_beryllium_calibration].stages[0].or_rate_hz | 11 | arxiv:1906.00819 | Table 1, p. 3 | "241AmBe; 11" |
| C[neutron_generator_calibration].stages[0].or_rate_hz | 30 | arxiv:1906.00819 | Table 1, p. 3 | "Neutron Generator; 30" |
| C[led_calibration].stages[0].or_rate_hz | 450 | arxiv:1906.00819 | Table 1, p. 3 | "LED; 450" |
| offline_binding[s2_analysis_threshold].cut.low and analysis_range.low | 200 | arxiv:1906.00819 | 3.2, pp. 9-10 | "above the analysis threshold of 200 PE (dashed line)" |
| prescale_columns[led_calibration].prescales: channel_self_trigger 0, led_external_trigger 1 | 0, 1 | arxiv:1906.00819 | 2.1, p. 4 | "Except during LED calibration measurements, which utilize an external periodic NIM trigger [...], digitizers are operated using a custom self-triggering firmware" |
| prescale_columns[six other modes].prescales: channel_self_trigger 1, led_external_trigger 0 | 1, 0 | arxiv:1906.00819 | 2.1, p. 4 | same sentence |
| prescale_columns[trigger_disabled].prescales: s1_trigger 0, s2_trigger 0, all_pulses 1 | 0, 0, 1 | arxiv:1906.00819 | 3.2, p. 9 | "special run modes where the trigger is disabled" |
| prescale_columns[five other modes].prescales: s1_trigger 1, s2_trigger 1, all_pulses 0 | 1, 1, 0 | arxiv:1906.00819 | 3, p. 8 | "The data in between events [...] is discarded [...] except in special run modes" |

The 0 and 1 are on/off settings read from the sentences; the source has no prescales. Decimal prefixes are assumed. The dark matter column takes
the rate and data stream of one sentence; Table 1 gives 6 Hz as the maximum for that mode. The other columns are maxima.

Text values that are not in the file: single-photoelectron acceptance (93 ± 3) %, efficiency over 98 % at 200 PE, high-energy veto of about 1.5e5 PE and 10 ms,
radon-220 data volume (150 GB per hour without and 35 GB with the high-energy veto, 2.3, p. 6: one column cannot hold both), event window 1 ms, merging up to 10 ms, dead time below 1 % (see the gaps).

Warnings: td1 (plan_missing x2, bias_check_missing x2, input_unknown x2), td2 (sizing_missing x3, path_switched_off, input_unknown),
td3 rate_uncertainty_not_stated, td4 (column_missing x28, input_unknown x16, usage_without_limit x4, usage_missing, robustness_not_stated), td5
(variable_not_bound x3, turn_on_missing), td7 statement_missing (muon veto), td8 (unreduced_sample_missing, fraction_not_sized), td10
input_unknown, td11 objective_not_stated, td12 multiplicity_not_stated, td13 rate_samples_not_stated, online_inputs_not_stated, project_check_required.

## 2. Constructs

| construct | JSON path |
|---|---|
| G1 budget vector | S[channel_digitization].budget (bandwidth_Bps, latency_s); S[pulse_database].budget (buffer_s, buffer_bytes) |
| G2 stage graph | S[*].after: self-trigger, buffer, software, file building; a parallel hardware stage for the muon veto |
| G3 path classes | P[channel_self_trigger] self-trigger-channel; P[s1_trigger], P[s2_trigger], P[muon_veto_coincidence] time-window-multiplicity; P[led_external_trigger] external |
| G5 efficiency methods | efficiency_plan[s2_efficiency_from_simulated_waveforms] waveform-injection; [s2_efficiency_in_s1_triggered_events] orthogonal-reference |
| G6 columns over conditions | prescale_columns: seven operating modes |
| G9 streams | graph.streams: four |
| unreduced sample | S[software_trigger].unreduced_sample and P[all_pulses] (trigger-disabled runs) |

## 3. Gaps

| what the source describes (place) | nearest form used | what the schema or a rule lacks | how a compatible change could close it | severity |
|---|---|---|---|---|
| 1. Trigger efficiency from simulated waveforms (3.2, p. 9, Fig. 4) | waveform-injection with `where` "in simulation", rate_hz unknown | no method for simulated events; `injection.rate_hz` is required and has no "not-applicable" | enum value `simulation`; allow `not-applicable` for injection.rate_hz | loses information |
| 2. Measured results: over 98 % at the analysis threshold in the centre; single-photoelectron acceptance (93 ± 3) % (abstract; 2.1, p. 4; 3.2, p. 10) | left out | a plan has targets and expected efficiency for sizing, no result; a turn-on point takes no bound | optional `plan.result {efficiency, uncertainty or lower_bound, condition}` | loses information |
| 3. High-energy veto: a pulse above about 1.5e5 PE inhibits all digitizers for 10 ms, in radon and neutron-generator runs only (2.3, p. 6) | words in dead_time.notes, latency_s | `veto` is allowed on k-of-n and coincidence-veto only; no veto that acts on a whole stage, has a length, or is on in some columns | optional `stage.vetoes [{logic, length_s, columns, random_loss}]` | loses information |
| 4. Busy: one full digitizer memory blocks all boards until it is read (2.3, pp. 5-6); measured dead time below 1 % in dark matter mode (1, p. 2) | dead_time.model unknown | models none, non-paralyzable, paralyzable, simulated; none is buffer occupancy, and a measured live fraction has no place | enum values `buffer-full` and `measured`, with live_time.live_fraction read for both | loses information |
| 5. Event window of 1 ms around each trigger; overlapping windows are merged up to 10 ms, then cut (3.2, p. 10) | words in event_content | no readout window, no merging rule | `readout_window {before_s, after_s, merge_overlaps, maximum_s}` (same field as in lartpc_burst gap 2) | loses information |
| 6. The software trigger reads time and channel only; the file builder then fetches the waveforms from the buffer (3.2, pp. 9-10) | event_file_building has both software_trigger and pulse_database in `after`; inputs, notes | narrower than first stated: the read-back edge exists and is now used. Missing is only that the buffer holds the data until the decision (lartpc_burst gap 1) | `stage.holds_data_for` | loses information |
| 7. The count is of self-triggers of many channels (3.2, p. 9) | `seeds` | seeds select events; a single pulse is not an event. The hits that a multiplicity counts cannot be named | `counted_paths` on the node (same as lartpc_burst gap 12) | loses information |
| 8. Pulse groups are first classified by their spread in time as prompt or delayed, then compared with 50 or 60 (3.2, p. 9) | two paths with their own variables | no classification step that makes two paths exclusive | optional `exclusive_with: [paths]` | cosmetic |
| 9. Threshold of 15 ADC counts, up to 30 for 30 noisy channels (2.1, p. 4) | value of the majority, note | one value per node, no map over channels | optional `value_by_group [{group, value}]` | loses information |
| 10. Trigger-disabled runs as unreduced data (3, p. 8; 3.2, p. 9). The source uses them to study signals below the threshold; it does not say that the trigger efficiency is measured in them | operating-mode column with fraction 1, path all_pulses | corrected: no rule refuses this. The TD2 error `path_switched_off` outside `illustrative` comes from the missing sizing; with sizing by column (`sizing.bins[].columns`) it becomes the warning `column_not_measured` (tried). What remains: the fraction is a share of events inside a column, while separate runs have a share of the run time; and `sizing_plan` is required although the source has no sizing, so the plan trigger_disabled_sample exists only to fill it | `sizing_plan: unknown` allowed; optional `time_fraction` | loses information |
| 11. "Keep everything" path (same place) | class event, role unbiased, no logic. TD1 asks an unbiased path for no plan and no probes, so this path gives none of those errors. In /1 the path has the operator `accept` | no operator that accepts all; `random` needs a rate | operator `all` | cosmetic |
| 12. Buffer time six hours in dark matter mode, under two minutes in calibration; data are deleted only if there is no supernova warning (3.1, p. 9) | value of the first mode, note | two things: (a) budgets do not depend on the column; (b) no external signal that holds the content of a buffer | (a) optional `budget.columns`; (b) optional `stage.hold_on: [paths]`, naming an external path | loses information |
| 13. Event size from 0.30 to 2.84 MB by operating mode (Table 1, p. 3), as a function of the signal size (eq. 2.1) | size of the dark matter mode | one event_size_bytes per stream | optional `event_size_by_column` | loses information |
| 14. Reference and measured path share the channel self-trigger as seed (3.2, p. 10) | orthogonal-reference | TD1 compares probed variables only, so the shared seed gives no finding: this method cannot show a loss at the channel threshold | a warning in TD1 when path and reference have a common seed whose own path has no plan | loses information |
| 15. The muon veto has its own trigger and the data are combined in the analysis (2.5, p. 8) | parallel first stage and stream | no statement that two branches are matched offline by time | optional `streams[].combined_with` | cosmetic |
| 16. The successor stores all pulses; events are found later and can be found again with other settings (arXiv:2212.11032, 2.2, pp. 4-5; 4.3, p. 14) | not encoded | an online decision and a repeatable offline one look alike in the graph | optional `stage.reversible: true` (nothing is discarded) | loses information |
| 17. The successor's event condition: a peak above 100 PE with fewer than 8 other large peaks in a 100 ms window (arXiv:2212.11032, 4.3, p. 14) | not encoded | window-multiplicity has a minimum only | optional `maximum_multiplicity` | loses information |
| 18. A system without a trigger decision: every pulse above the channel threshold is stored, events are found later from the stored data (arXiv:2212.11032, 2.2, pp. 4-5; 4.3, p. 14) | not encoded; tried separately, not in one of the files, as self-trigger, storage and event finding with a status other than illustrative | corrected: the schema can express it. The storage is a stage of kind buffer without paths, which passes on what reaches it, and gives no error. Two things are left: `streaming: true` on that buffer gives `td8_unreduced_sample_missing` (lartpc_burst gap 21), and a budget on it meets lartpc_burst gap 22. The other errors (TD1 plan and TD8 at the channel threshold, TD1 plan of the event finding, missing rates and optimization) are fair questions or missing inputs | as lartpc_burst gaps 21 and 22 | loses information |
| 19. Buffer that holds the data for six hours, and file building; neither selects anything (3.1, p. 9; 3.2, p. 10) | pulse_database and event_file_building: a budget, no paths, no rate entry | same as lartpc_burst gap 22, tried at both stages in the dark matter column: no entry gives `td4_column_missing`; an entry gives `td3_pattern_table_missing`, or with the pattern of no path `td3_or_rate_mismatch` and `td3_bandwidth_mismatch` | as lartpc_burst gap 22 | refuses a correct design outside `illustrative` |

No gap blocks the first system as an illustrative file; outside `illustrative`, gap 19 refuses the stated depth of its buffer. The second system, which is not encoded, can be written too: its storage
is a buffer without paths (gap 18).
