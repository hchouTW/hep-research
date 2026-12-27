# space_spectrometer.json: notes

Sources read (full text, copies under `T3/sources/`). The two ids of the task are what the task expects:
- arXiv:1402.0467, C. Consolandi, proton flux of AMS-02 (proceedings). Section 5.2: unbiased sample. Nothing on charge-dependent paths.
- arXiv:1402.0437, C. Corti, electron and positron spectra of AMS-02 (proceedings). Section 4.1: three paths, veto, two prescales.

Neither describes a charge-dependent path, a stage structure or the orbit dependence. Added, found through INSPIRE full-text search, both public on arXiv:
- arXiv:2007.08392, B. Beischer (thesis), section 3.4: thresholds, fast and level-1 stages, seven paths. Main source of the logic.
- arXiv:2006.13210, N. Zimmermann (thesis), sections 3.8, 4.5.2, 4.5.3: paths, use of the unbiased paths, orbit.

Also read, not cited: arXiv:1612.08562 (repeats 3 of 4 without veto, 1 %). Searched for trigger text only: 1612.08441, 1508.07759, 1510.09215.
Page numbers are the printed ones.

## 1. Numbers

Unit changes: percent of the signal to a fraction of it; ns to s. "k" and "n" are read from words ("three out of the four").

| JSON path | Value | Source | Place | Sentence or cell |
|---|---|---|---|---|
| `prescale_columns[0,1].prescales.unbiased_time_of_flight`, `paths[9].prescale` | 100 | 1402.0467; 1402.0437; 2007.08392 | sec. 5.2 p. 4; sec. 4.1 p. 7; sec. 3.4 p. 74 | "1/100 of the events with a coincidence of signals from at least 3 TOF planes are tagged as unbiased" |
| `prescale_columns[0,1].prescales.unbiased_calorimeter`, `paths[10].prescale` | 1000 | 1402.0437; 2007.08392 | sec. 4.1 p. 7; sec. 3.4 p. 74 | "1/1000 of the events having an energy deposit in the ECAL" ; "A prescaling factor of 1000 is applied" |
| `prescale_columns[0].prescales.fast_ion_veto_eight`, `prescale_columns[1].prescales.fast_ion_veto_five` | 0 | 2007.08392 | footnote 3, p. 74 | "less than 5 ACC hits until 26th of February 2016 when it was changed to less than 8 hits" (0 = setting not in use; encoding, not a published prescale) |
| `paths[0].logic.k`, `.n`; `paths[9].logic.k`, `.n` | 3, 4 | 2007.08392 | sec. 3.4 p. 73 | "FTCP0: CP signal in at least three out of the four layers" |
| `paths[1].logic.k`, `.n`; `paths[6].logic.k`, `.n` | 4, 4 | 2007.08392 | p. 73 | "coincidence within 640 ns of the BZ signals from all four layers" |
| `paths[1].logic.window_s`, `paths[6].logic.window_s` | 6.4e-7 | 2007.08392 | p. 73 | as above, 640 ns |
| `paths[7].logic.terms[0].k`, `.n` | 4, 4 | 1402.0437; 2007.08392 | p. 7; p. 73 | "FTCT1: CT signal in all four layers" |
| `paths[2].logic.terms[0,1].k`, `.n`; `paths[7].logic.terms[1,2].k`, `.n`; `paths[10].logic.terms[0,1].k`, `.n` | 2, 3 | 2007.08392; 1402.0437 | p. 73, 74; p. 7 | "at least two out of the three superlayers exceed the threshold" |
| `paths[0,3,9].logic.terms[0-3].value`, `paths[7].logic.terms[0].terms[0-3].value` | 0.5 | 2007.08392 | p. 72 | "The high threshold (HT) at approximately 50 % of the MIP signal" |
| `paths[1,4,5,6].logic.terms[0-3].value` | 4.0 | 2007.08392 | p. 73 | "The super-high threshold (SHT) at approximately four times the MIP signal" |
| `paths[3,4,5,9].logic.window_s`, `paths[7].logic.terms[0].window_s` | 2.4e-7 | 2007.08392 | p. 73 | "opens a 240 ns gate to latch all the signals from TOF, ACC and ECAL" |
| `paths[3].logic.veto.value` | 1 | 2007.08392 | p. 74 | "ACC0: Number of ACC hits is zero" (the veto condition is its complement) |
| `paths[4].logic.veto.value` | 5 | 2007.08392; 2006.13210 | footnote 3 p. 74; p. 40 | "The setting was less than 5 ACC hits until 26th of February 2016" (complement) |
| `paths[5].logic.veto.value` | 8 | 2007.08392 | footnote 3 p. 74 | "changed to less than 8 hits to improve the trigger efficiency for very heavy nuclei" (complement) |
| `paths[8].logic.terms[0,1].value` | 20 | 2007.08392 | p. 74 | "ECALA&: Shower zenith angle less than 20° in both XZ and YZ planes" |

Where the sources disagree (the encoding follows 2007.08392, the most detailed):

| Item | 2007.08392 | other |
|---|---|---|
| Electron path, planes | 4 of 4 | 4 of 4 in 1402.0437; 3 of 4 in 2006.13210 |
| Photon path | calorimeter only | 1402.0437: also no four-plane coincidence |
| Unbiased calorimeter path | either view | 1402.0437: "satisfying the electron trigger condition", which is both views |
| Slow ion path | fast slow-ion bit only | 2006.13210: equal to the normal ion path except for the gate, so with the veto |
| Calorimeter superlayers used | 2 to 7 | 1402.0437: 1 to 6 (left out of the encoding) |

Not found in any source, so `unknown`: downlink limit, headroom, budget shares, dead-time model and constant, event size after reduction,
random and self-veto losses, result of the check of the unbiased paths, counting rule of the electron-based photon plan.
Left out rather than listed one by one: accidentals and channel independence (W `td7_statement_missing`), calorimeter thresholds ("layer-dependent").

## 2. Constructs used

| Construct | JSON path |
|---|---|
| G2 | `graph.stages` exist (fast, then level one), both of kind hardware; not claimed |
| G3 | `paths[1].class`, `paths[6].class` (time-window-multiplicity); roles physics and unbiased |
| G5 | `efficiency_plan[0-6]` (unbiased-stream), `efficiency_plan[7]` (subsystem-orthogonal) |
| G6 | `prescale_columns[0,1]` over `ion_veto_setting`; `conditions.bins` over `orbit_region` |

No source states a prescale that depends on the orbit. The columns are therefore the two published settings of the ion veto; the orbit enters
the condition bins only.

## 3. Gaps

| # | What the source describes | Nearest form used | What is lacking | Compatible change | Severity |
|---|---|---|---|---|---|
| S1 | The unbiased path is a looser coincidence of the same planes (3 of 4, no veto) and measures paths that need 4 of 4 (1402.0467 sec. 5.2) | `unbiased-stream`; W `td1_reference_not_independent` on 6 of the 7 unbiased-stream plans | TD1 knows an independent reference, or a bootstrap on one variable. A reference looser in k and without the veto is neither. Without the label `illustrative` this is an error for a published standard method | Let a plan state that the path implies the reference and that the result is conditional on it, with the reference's own inefficiency as a required number; or let `chain` take several variables and k | blocks the architecture for a non-illustrative design |
| S2 | The efficiency is that of the OR of all physics paths for a selected species (1402.0467 eq. 3) | one plan for each path, with a note | `plan.path` is one id | optional `paths` list (OR) and `population` | loses information |
| S3 | Two unbiased samples enter one estimator; events with both bits have their own combined prescale (2006.13210 sec. 4.5.2) | two plans for `electron` | `reference_path` is one id; no estimator or weight field | optional `reference_paths` and `estimator` | loses information |
| S4 | A threshold (veto multiplicity) changed on a date (2007.08392 footnote 3) | two paths, one switched off in each column | columns vary prescales only, not cuts; there is no validity period | optional overrides of cut values in a column, or a continuous time variable with dates | loses information: one path looks like two |
| S5 | Rates from "a few hundred Hz up to 2,000 Hz close to the geomagnetic poles" (2006.13210 sec. 2.5) | left out | rates belong to prescale columns; the prescales do not follow the orbit, so a rate for an orbit region has no place except `live_time[].input_rate_hz`, which needs a whole `rate_estimate`; ranges and maxima have no form | rates for a condition bin; a `bound` or range beside a value | loses information |
| S6 | Measured live fraction for every second and position, very low in the South Atlantic Anomaly (2006.13210 sec. 4.5.3) | categorical `orbit_region`, no limits | `live_fraction` is read for the model `simulated` only; a region in two coordinates or "elsewhere" has no numeric form | dead-time model `measured`; a region given by a file | loses information |
| S7 | The trigger decision takes about 1 us and is a large part of the dead time (2006.13210 sec. 3.8) | text in `dead_time.notes` | a used latency exists only inside `rate_estimate.columns[].stages[].usage`; a partial contribution to the dead time has no field | `latency_s` of the stage itself; list of dead-time contributions | loses information |
| S8 | A third, software stage exists and is switched off (2006.13210 sec. 3.8) | left out; file note | a stage has no state; without paths it is W `stage_not_connected` | optional `active` for a stage | loses information |
| S9 | 1 % systematic error from the size of the unbiased sample (1402.0467 sec. 5.2) | left out | sizing holds a target, not an achieved uncertainty | optional `achieved_uncertainty` in a plan | loses information |
| S10 | Upper limit on the inefficiency of the veto counters, 1.5e-5 at 95 % CL (2006.13210 p. 39) | left out | the two veto losses are signal losses; the failure of the veto to reject has no field, nor has an upper limit | optional `veto_inefficiency`, with a limit form | loses information |
| S11 | "Less than 20 degrees" (2007.08392 p. 74), hit counts "less than 5" | `<=` 20; the complement `>=` 5 as the veto | `comparison` has `>=` and `<=` only | add `<`, `>` | cosmetic |
| S12 | Any fast path opens the gate and every level-one condition is then evaluated from the latched signals | `seeds: []` | TD5 asks for bindings of calorimeter variables for `single_charge`, since every fast path counts as its seed though its own logic implies one of them | drop alternative seeds that the path's own logic makes irrelevant | cosmetic (extra warnings) |
| S13 | About 3.7 Mbit for each event before the onboard reduction; average output 10 Mbit/s (2006.13210 sec. 4.1) | `event_size_bytes` unknown | one size for a stream, without saying before or after reduction; a time-averaged usage has no place outside a column | `event_size_basis`; averaging period of a usage | loses information |

Validator (contracts/validate.py): 0 errors, 64 warnings, 22 unresolved (all of them listed unknowns). Warning codes: td1_plan_missing 3, td1_reference_not_independent 6,
td1_bias_check_missing 1, td1_bias_check_result_missing 7, td2_sizing_missing 8, td2_input_unknown 2, td3_rate_estimate_missing 1, td4_budget_not_stated 1,
td4_dead_time_not_stated 1, td4_robustness_not_stated 1, td5_offline_binding_not_stated 1, td5_variable_not_bound 9, td7_statement_missing 14,
td11_objective_not_stated 1, online_inputs_not_stated 1, project_check_required 1, input_unresolved (veto losses) 6.
