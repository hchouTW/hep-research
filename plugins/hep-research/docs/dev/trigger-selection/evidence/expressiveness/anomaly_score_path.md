# anomaly_score_path

Written for `trigger-design/1-rc`: the gaps, forms and counts of findings below are those of that version. The JSON file is now at `trigger-design/1`; `../../schema-decisions.md` says what changed.

Main source: arXiv:2312.10009, read in full. arXiv:2006.10165 is cited for what the main source does not say: the threshold (Table 1 p. 5) and the Tight quality (Table 2 p. 8) of
L1_SingleMu22, the meaning of the zero-bias trigger (sec. 4 p. 4), and the calorimeter and muon triggers that build the objects (sec. 5 p. 7). Of that paper these passages were read, not the whole.
The page is the printed page number. Unit change: ns to s.
The source tests the paths in a copy of the global trigger that starts no readout. The four paths therefore have the role `monitoring` in a parallel stage.

## 1. Numbers

| JSON path (inside `extension`) | value | source id | place | sentence or cell |
| --- | --- | --- | --- | --- |
| `graph.stages[2].budget.latency_s` | 5e-08 | arxiv:2312.10009 | sec. 3 (p. 3) | the synthesized VHDL code meets the L1T latency requirement of 50 ns |
| `paths[0].logic.terms[0].value` | 22 | arxiv:2006.10165 | Table 1 (p. 5) | L1 SingleMu22: Single muon with pT > 22 GeV |
| `paths[0].logic.terms[1].value` | 3 | arxiv:2006.10165 | Table 2 (p. 8), terms used | Tight quality: muons with hits in at least 3 different muon stations. |
| `paths[0].prescale` | 1 | arxiv:2312.10009 | Fig. 4 caption (p. 5) | the L1_SingleMu22 un-prescaled single muon reference trigger |
| `paths[2].logic.value` | 1250 | arxiv:2312.10009 | Table 3 caption (p. 4) | 4 Anomaly Detection thresholds: scores >1250, >250, >25, and >5 from top to bottom |
| `paths[2].score.working_point` | 1250 | arxiv:2312.10009 | Table 3 caption (p. 4) | 4 Anomaly Detection thresholds: scores >1250, >250, >25, and >5 from top to bottom |
| `paths[3].logic.value` | 250 | arxiv:2312.10009 | Table 3 caption (p. 4) | 4 Anomaly Detection thresholds: scores >1250, >250, >25, and >5 from top to bottom |
| `paths[3].score.working_point` | 250 | arxiv:2312.10009 | Table 3 caption (p. 4) | 4 Anomaly Detection thresholds: scores >1250, >250, >25, and >5 from top to bottom |
| `paths[4].logic.value` | 25 | arxiv:2312.10009 | Table 3 caption (p. 4) | 4 Anomaly Detection thresholds: scores >1250, >250, >25, and >5 from top to bottom |
| `paths[4].score.working_point` | 25 | arxiv:2312.10009 | Table 3 caption (p. 4) | 4 Anomaly Detection thresholds: scores >1250, >250, >25, and >5 from top to bottom |
| `paths[5].logic.value` | 5 | arxiv:2312.10009 | Table 3 caption (p. 4) | 4 Anomaly Detection thresholds: scores >1250, >250, >25, and >5 from top to bottom |
| `paths[5].score.working_point` | 5 | arxiv:2312.10009 | Table 3 caption (p. 4) | 4 Anomaly Detection thresholds: scores >1250, >250, >25, and >5 from top to bottom |
| `rate_estimate.columns[0].stages[1].usage.latency_s` | 5e-08 | arxiv:2312.10009 | Table 2 (p. 3) | AXOL1TL: 2 ticks (50 ns), 2.1%, ∼ 0%, 0%, 0% |

## 2. Constructs

| construct | JSON path (inside `extension`) |
| --- | --- |
| G3 class score | `paths[2..5]`: class `score`, `logic.op` score, `score` block |
| G4 figure of merit | `objective.family` signal-family-coverage-per-bandwidth, `figure_of_merit` efficiency-at-budget |
| G8 incremental mode | `mode`, `existing_menu`, `rate_estimate.columns[0].stages[1].paths[].unique_rate_hz` and `bandwidth_taken_from_existing_Bps` (unknown, the source gives none) |
| also used: G1, G2 | `graph.stages[2].budget.latency_s`; two stages after `object_reconstruction` |

## 3. Gaps

| # | what the source describes (place) | nearest form used | what the schema or a rule lacks | compatible change | severity |
| --- | --- | --- | --- | --- | --- |
| 1 | Test crate: copy of the global trigger with the same inputs that does not trigger the readout (sec. 4 p. 4) | second hardware stage in parallel, role `monitoring`, note | no state for a stage or path that decides without acting; a `physics` path there would need an output stream, so the paths cannot be marked as physics candidates | optional `deployment` (active, shadow, planned) on stage or path; `shadow` needs no stream | loses information |
| 2 | The decision bits of the copy are stored in events that the production trigger saved (sec. 4 p. 4) | text in `streams[0].event_content` | the decision bits of a path cannot be recorded in the events that other paths saved; `streams` means that the path writes the event. A state `shadow` (gap 1) would say that the path does not act, not where its bits are | optional `recorded_in` on a path | loses information |
| 3 | Gain in signal efficiency over the existing menu: 46, 100, 133 percent at 1, 5, 10 kHz (Table 1 p. 3) | left out; note in `objective` | no field for the value of a figure of merit, for a gain relative to the existing menu, or for its value at several rates | optional `objective.results[]` {signal, rate_hz, value, relative_to} | loses information |
| 4 | The rates in Table 1 are not linked to the four score thresholds; 'rate' is not said to be total or unique (Table 1 p. 3) | path rates and unique rates unknown | a working point can be stated by its score only, not by a target rate | optional `score.target_rate_hz` with total or unique | loses information |
| 5 | The existing menu appears as one overall rate and one named algorithm (Fig. 4 p. 5) | `existing_menu.paths` with two paths; `rate_estimate.columns[0].stages[0].or_rate_hz` unknown (figure only) | the menu must be enumerated, and an incomplete list looks complete; the overall rate has a place, `or_rate_hz` of the stage | optional `existing_menu.complete` (yes, no) | loses information |
| 6 | FPGA use of the algorithm: LUT, FF, DSP, BRAM fractions (Table 2 p. 3) | left out | budget and usage have no logic resources | optional `logic_resources` map in `budget` and `usage` | loses information |
| 7 | Latency requirement of 50 ns for this algorithm inside the global trigger (sec. 3 p. 3) | `latency_s` of the test-crate stage with a note | latency is a property of the stage; read literally, the file states 50 ns for the whole stage | optional latency budget and usage on a path | loses information |
| 8 | Fired events in hardware and in emulation, and mismatches (Table 3 p. 4, Table 4 p. 5) | `emulator_agreement` with both counts unknown | needs agreeing events and all events compared; the published form is fired in each and mismatches | allow `fired_hardware`, `fired_emulation`, `mismatches` in place of the two | loses information |
| 9 | Which events the comparison used: Run 368566, and unbiased 2023 data (Tables 3, 4) | samples that no block names (warnings `td13_sample_not_named`, also for the training and the threshold sample) | `emulator_agreement` has no `sample`, while `data_model_agreement` has one | optional `sample` in `emulator_agreement` | loses information |
| 10 | Half of 10.5 million unbiased events trains the score, half sets the thresholds (sec. 2 p. 2) | role `optimization` for the training half | no role `training`, no field for the number of events or for the sample of a score model | add the role `training`; optional `score.training_sample` | loses information |
| 11 | The training data are quoted differently: 2023 data (sec. 2), Run 367883 (Table 1), 2018 data (Fig. 4), so at least two versions of the model | one text in `score.model` | no version or training sample of the model, so results of different versions cannot be told apart | optional `score.model_version`, with `score.training_sample` | loses information |
| 12 | The firmware compares an integer that is 16 times the score (Table 3 caption p. 4) | note in `score` | no scale between the physical and the online value | optional `online_scale` on a node | cosmetic |
| 13 | The score is a mean-squared latent term of a model trained without signals; the aim is many signatures without a signal list (sec. 1, 2) | family signal-family-coverage-per-bandwidth with one signal | the family has no way to state 'no signal model' | optional `signal_agnostic` flag in `objective` | cosmetic |
| 14 | Rates of the menu and of the four paths are read from the online monitoring of the test crate (Fig. 4 caption p. 5) | `rate_estimate.source_class` unknown, no `samples` | no source class for online monitoring: the enum describes recorded or simulated samples | add `online-monitoring` to `source_class` (as gap 8 of collider_two_level) | loses information |
| 15 | Strict cuts, on the score: >1250, >250, >25, >5 (Table 3 caption p. 4); and on the muon: pT > 22 GeV (2006.10165 Table 1 p. 5) | `>=` | no strict comparison | add `>` and `<` (as gap 17 of collider_two_level) | cosmetic |

## Validator findings (no error)

| severity | finding | count |
| --- | --- | --- |
| unresolved | `trigger_design.input_unresolved` | 50 |
| unresolved | `trigger_design.td0_input_unknown` | 1 |
| warning | `trigger_design.online_inputs_not_stated` | 1 |
| warning | `trigger_design.project_check_required` | 1 |
| warning | `trigger_design.td0_no_output_stream` | 4 |
| warning | `trigger_design.td10_input_unknown` | 1 |
| warning | `trigger_design.td13_rate_samples_not_stated` | 1 |
| warning | `trigger_design.td13_sample_not_named` | 4 |
| warning | `trigger_design.td1_plan_missing` | 1 |
| warning | `trigger_design.td1_probed_variables_missing` | 1 |
| warning | `trigger_design.td2_budget_share_missing` | 1 |
| warning | `trigger_design.td2_path_not_sized` | 1 |
| warning | `trigger_design.td3_rate_uncertainty_not_stated` | 1 |
| warning | `trigger_design.td4_budget_not_stated` | 1 |
| warning | `trigger_design.td4_input_unknown` | 8 |
| warning | `trigger_design.td4_robustness_not_stated` | 1 |
| warning | `trigger_design.td4_stage_rates_not_stated` | 1 |
| warning | `trigger_design.td4_usage_without_limit` | 1 |
| warning | `trigger_design.td5_offline_binding_not_stated` | 1 |
| warning | `trigger_design.td5_variable_not_bound` | 1 |

## Remarks

- Tables 3 and 4 give counts of fired events. The file does not turn them into agreeing events of all events, because the total is not stated.
- Table 4 has mismatches (19, 253, 93) larger than the difference of the two counts, so they are counted event by event.
- The text of sec. 3 calls 50 ns the "L1T latency requirement"; the whole hardware trigger has about 4 microseconds (2006.10165 p. 1).
- The threshold and quality of the single-muon path are those of Run 2. The main source names the algorithm in the menu of 2023 and does not repeat its definition.
- Rates in Fig. 4 were not read off the figure. They are from a model trained on 2018 data. The zero-bias half of the 2023 data served to choose the thresholds (sec. 2, Fig. 2, which shows counts); it is not the source of these rates.
- No downstream (software) stage is encoded: the source only announces it for 2024.
