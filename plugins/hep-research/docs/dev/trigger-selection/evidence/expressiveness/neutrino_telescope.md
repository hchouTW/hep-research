# neutrino_telescope.json: notes

Written for `trigger-design/1-rc`: the gaps, forms and counts of findings below are those of that version. The JSON file is now at `trigger-design/1`; `../../schema-decisions.md` says what changed.

Sources read (copies under `T3/sources/`):
- arXiv:1109.6096, IceCube Collaboration, design and performance of DeepCore: sections 2.2, 3.2, 3.3, table 1 read. It is the paper the task expects.
- arXiv:0810.4930, IceCube data acquisition, reference [13] of that paper: sections 2.2, 2.4.6, 3.3.2 and 4.1 to 4.6 read. Used for the structure below the
  multiplicity trigger; no value of the file is taken from it. It is also the source of the window convention of `paths[1]`.
Not read: arXiv:1612.05093 (later paper on the online systems; found on INSPIRE, no reference of 1109.6096). It may describe more of the menu.

## 1. Numbers

Unit changes: us to s; GB/day to B/s (1 GB = 1e9 B, 1 day = 86400 s, three digits kept).

| JSON path | Value | Source | Place | Sentence or cell |
|---|---|---|---|---|
| `paths[1].logic.k` | 2 | 1109.6096 | sec. 3.2 p. 11 | "satisfied when two or more DOMs in close proximity to one another" |
| `paths[1].logic.window_s`, `paths[1].logic.accidentals.window_s` | 1e-6 | 1109.6096 | sec. 3.2 p. 11 | "register hits within a ±1 µs time window" (largest time difference; see N2) |
| `paths[2].logic.minimum_multiplicity` | 8 | 1109.6096 | sec. 3.2 p. 12 | "eight or more DOMs satisfying the HLC condition within a 5 µs time window" |
| `paths[2].logic.window_s` | 5e-6 | 1109.6096 | sec. 3.2 p. 12 | as above |
| `paths[3].logic.minimum_multiplicity`, `paths[4].logic.terms[0].minimum_multiplicity` | 3 | 1109.6096 | sec. 3.2 p. 12 | "an independent SMT3 trigger, with a 2.5 µs time window"; "only three HLC hits" |
| `paths[3].logic.window_s`, `paths[4].logic.terms[0].window_s` | 2.5e-6 | 1109.6096 | sec. 3.2 p. 12 | as above |
| `paths[4].logic.veto.terms[0].value` | 0.25 | 1109.6096 | sec. 3.3 p. 15 | "one hit within a particle speed window between +0.25 and +0.4 m/ns" |
| `paths[4].logic.veto.terms[1].value` | 0.4 | 1109.6096 | sec. 3.3 p. 15 | as above |
| `rate_estimate.columns[0].stages[0].or_rate_hz` | 1900 | 1109.6096 | table 1 p. 18 | All IceCube Triggers, Data (IC79), annual average, Hz |
| `rate_estimate.columns[0].stages[0].paths[0].rate_hz` | 185 | 1109.6096 | table 1 p. 18 | DeepCore SMT3 Trigger, Data (IC79): 185 (9.7%) |
| `rate_estimate.columns[0].stages[1].paths[0].rate_hz` | 17.5 | 1109.6096 | table 1 p. 18 | DeepCore Online Filter, Data (IC79): 17.5 (0.9%) |
| `rate_estimate.columns[0].stages[1].paths[0].bandwidth_Bps` | 46300 | 1109.6096 | sec. 3.3 p. 16 | "the online filter passed data at about 4 GB/day, about 5% of the available satellite bandwidth" (4e9 / 86400 = 4.63e4) |

"79" and "86" appear only as names of the configuration ("79-string", "86-string", table 1).
Stated in part, but `unknown` in the file:
- Threshold of a module: 0810.4930 gives the lowest setting only, about 0.25 of a photoelectron (sec. 2.2 p. 7; sec. 2.4.6 p. 13 says as low as 1/6), not the one in use.
- Dead time: 0810.4930 sec. 4.6 p. 31 gives 50 ns at the end of a coincidence window and up to 22.5 us when both digitizers are busy, for a single module in the
  baseline mode, and an estimated total fraction of at most about 1e-4. That is no model and no single time constant of the stage (N14).

Not stated, so `unknown`: number of modules in a neighbourhood, event sizes, downlink limit and headroom,
bandwidth of the triggers and of all filters together, OR rate of the filter stage, pattern tables, source class, veto losses, efficiency methods. Each `unknown` has its reason in `unresolved_inputs`.

## 2. Constructs used

| Construct | JSON path |
|---|---|
| G2 | `graph.stages[0-3].after`: self-trigger, hardware, software, filter |
| G3 | `paths[0,1].class` (self-trigger-channel), `paths[2,3].class` (time-window-multiplicity), `paths[4].class` (event) |
| G9 | `graph.streams[0,1]`: event content; the sizes are `unknown` because the source gives none |

## 3. Gaps

| # | What the source describes | Nearest form used | What is lacking | Compatible change | Severity |
|---|---|---|---|---|---|
| N1 | Local coincidence between nearest and next-nearest neighbours on one string (sec. 3.2) | `k-of-n`, k = 2, n `unknown`, text | n channels without topology: a sliding neighbourhood and the number of its copies cannot be stated; both set the accidental rate | optional `neighbourhood` (text or adjacency) and `groups` | loses information |
| N2 | Window of ±1 us (sec. 3.2) | `window_s` 1e-6 with `accidentals.window_convention` `first-hit-opens-window`, which makes it the largest time difference | nothing is lost; the convention stands in `accidentals`, away from the `window_s` of the logic, and `window-multiplicity` asks for none | `window_convention` beside `window_s`, or a sentence in the schema | cosmetic (factor 2 if the convention is not read) |
| N3 | Local coincidence acts on hits; multiplicity acts on events (sec. 3.2) | both as paths; stage 2 has no rate | paths and rates have no unit (hit, module, event), so TD3 and TD4 would compare hits with events | `decision_unit` of a stage or path | loses information |
| N4 | The multiplicity counts only the modules of the fiducial volume (sec. 3.2) | the variable name and a note | `window-multiplicity` has no field for the set of channels | optional `channels` | loses information |
| N5 | After a trigger the readout is widened to ±10 us around it (sec. 3.2) | left out | no readout window; it sets event size and overlap of events | `readout_window` of a path or stage | loses information |
| N6 | In one event, hits with the coincidence give detailed data, isolated hits reduced data and are not used by the trigger (sec. 3.2) | text in `streams[0].event_content` | `event_content` is one text for a stream; there is no "not" operator to define isolated hits as a path | structured content by hit class with sizes; operator `not` | loses information |
| N7 | The filter rejects an event if at least one hit of the veto region has a speed in a window (sec. 3.3) | `coincidence-veto` with one term that repeats the seed (W `td0_terms_incomplete`) and a veto that is an `and` of two thresholds | (a) No node for "at least m objects with these cuts". (b) A veto on a seeded path that has no coincidence of its own cannot be stated: `veto` is allowed only on `k-of-n` and `coincidence-veto`, so the seed has to be repeated as a term | (a) node `count-of-objects` (cuts, minimum). (b) `veto` on any path with seeds, or operator `not` | loses information: the "at least one hit" is only in notes, and the filter looks like a coincidence |
| N8 | Signal efficiency of trigger and filter from simulated neutrinos (fig. 7, 8, 12; table 1) | two plans with method `unknown` | no efficiency method says "simulation"; no place for the resulting efficiency | method `simulation`, allowed with the status `provisional`; optional `result` | loses information |
| N9 | Rates of recorded data in normal operation (table 1) | `source_class` `unknown` | no class for the rates of a running menu | class `recorded-rates` | loses information |
| N10 | Exclusive rate of the fiducial trigger below 10 Hz (sec. 3.2) | left out | a value cannot be a bound | bound form for a number (as S5, S10 of the space file) | loses information |
| N11 | Data and signal rates, the latter by direction, side by side (table 1) | data only | rates of one total sample; none for a process | optional `processes` in `path_rate` | loses information |
| N12 | The filter sends about 4 GB/day, about 5 % of the satellite bandwidth (sec. 3.3) | `bandwidth_Bps` 4.63e4 of the path, with a note; the 5 % in the note only. Total usage of the link `unknown`, because the other filters share it. Limit of the link `unknown`, because the source does not state it: it is only implied by the two rounded numbers (about 80 GB/day) and is therefore not entered | `budget_share` is a share of the rate budget, so a share of a bandwidth has no field; nor has the averaging period of a bandwidth | `bandwidth_share` of a path; `averaging_period_s` of a limit or a bandwidth | loses information (narrower than before: the daily volume has a place) |
| N13 | Filtered events go by satellite daily; all events go on portable media once per season (sec. 3.3) | two streams, transport in notes | a stream has no destination, transport or delay, and no limit of its own | optional `destination`, `delay`, `budget` of a stream | loses information |
| N14 | Dead time occurs inside single modules, independently of each other: 50 ns after a coincidence window, up to 22.5 us when both digitizers are busy, in total at most about 1e-4 (0810.4930 sec. 4.6 p. 31) | `dead_time.model` and `tau_s` `unknown`, values in the note | dead time belongs to a stage as a whole, with one time constant; no bound on the dead fraction | `scope`: `stage` or `channel`; list of components; bound on the total | loses information |
| N15 | Goal of a muon rejection of at least 1e5 for trigger, filter and offline veto together, with signal efficiency well over 50 % (sec. 3.3) | left out (no `objective`) | no required rejection or efficiency for a chain of stages | `requirements` in `objective` | loses information |
| N16 | The other filters are named as a group (sec. 3.3) | one path without logic | a group of paths cannot be marked as such | `group: true` with a text | cosmetic |

None of these blocks the architecture.

Validator (contracts/validate.py): 0 errors, 47 warnings, 17 unresolved (all of them listed unknowns). Warning codes: td0_terms_incomplete 1, td1_plan_missing 4, td1_path_logic_not_stated 1,
td1_probed_variables_missing 1, td1_cut_not_probed 1, td1_input_unknown 2, td1_bias_check_missing 2, td2_sizing_missing 2, td3_rate_uncertainty_not_stated 1,
td4_budget_not_stated 3, td4_stage_rates_not_stated 3, td4_dead_time_not_stated 3, td4_column_missing 1, td4_input_unknown 2, td4_usage_without_limit 1,
td4_robustness_not_stated 1, td5_offline_binding_not_stated 1, td5_variable_not_bound 6, td7_statement_missing 2, td8_unreduced_sample_missing 2,
td10_input_unknown 1, td11_objective_not_stated 1, td13_rate_samples_not_stated 1, online_inputs_not_stated 1, project_check_required 1, input_unresolved (veto losses) 2.
