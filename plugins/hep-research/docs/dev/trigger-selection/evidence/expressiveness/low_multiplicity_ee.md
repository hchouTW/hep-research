# low_multiplicity_ee.json

Written for `trigger-design/1-rc`: the gaps, forms and counts of findings below are those of that version. The JSON file is now at `trigger-design/1`; `../../schema-decisions.md` says what changed.

Source, read on 2026-12-27 from arxiv.org (PDF): 2407.00965v2, sections I to V, the start of VI, and the trigger parts of VII. It is a luminosity measurement with Bhabha, two-photon and
dimuon events; the trigger is described only as far as these channels need it. No other source was used.

## 1. Numbers (56, of which two are structural zeros)

Source of all rows: 2407.00965. Page: page of the PDF. Paths start at `extension`.

| JSON path | value | place | sentence or cell |
|---|---|---|---|
| prescale_columns[0], [1].prescales.ecl_two_cluster_bhabha | 0, 0 | V, p. 7 | "after May 2021, a new L1 trigger bit was introduced". **Structural**: the 0 states that the path did not exist; it is not a number of the source |
| graph.stages[0].budget.rate_hz | 3.0e4 (30 kHz) | II, p. 3 | "a maximum output rate of 30 kHz" |
| graph.stages[0].budget.latency_s | 4.4e-6 (4.4 us) | II, p. 3 | "a fixed latency of 4.4 µs" |
| graph.stages[1].budget.rate_hz | 1.0e4 (10 kHz) | II, p. 3 | "filters them to a maximum output rate of 10 kHz" |
| paths[0].logic.terms[0].value | 2 GeV | V, p. 7 | "at least one ECL cluster with energy E > 2 GeV in the c.m. frame" |
| paths[0].logic.terms[1], [2].value | 32.2, 124.6 deg | V, p. 7 | "polar angle range of 32.2° < θ < 124.6° in the lab frame" |
| paths[1].logic.terms[0].value | 20 deg | V, p. 7 | "\|θ1 + θ2 − 180°\| < 20°" |
| paths[1].logic.terms[1].value | 40 deg | V, p. 7 | "\|\|ϕ1 − ϕ2\| − 180°\| < 40° in the c.m. frame" |
| paths[1].logic.terms[2], [3].value | 2.5, 4 GeV | V, p. 7 | "both have energies greater than 2.5 GeV, with at least one of them greater than 4 GeV" |
| paths[2].logic.terms[0].value | 2 GeV | V, p. 7 | "E1, E2 < 2 GeV" |
| paths[2].logic.terms[1], [2].value | 165, 190 deg | V, p. 7 | "165° < θ1 + θ2 < 190°" |
| paths[2].logic.terms[3], [4].value | 160, 200 deg | V, p. 7 | "160° < \|ϕ1 − ϕ2\| < 200°" |
| paths[4].logic.terms[0], [1].value | 30, 180 deg | V, p. 7 | "polar angle range of 30° < θ < 180° in the lab frame" |
| paths[5].logic.terms[0].value | 4 GeV | V, p. 7 | "at least one ECL cluster with energy E > 4 GeV" |
| paths[5].logic.terms[1].value | 2 GeV | V, p. 7 | "2 GeV < E2 < E1" |
| paths[5].logic.terms[2] to [5].value | 32, 130, 32, 130 deg | V, p. 7 | "32° < θ1, θ2 < 130°" |
| paths[5].logic.terms[6].value | 3 deg | V, p. 7 | "\|\|ϕ1 − ϕ2\| − 180°\| < 3°" |
| paths[6].logic.terms[0], [1].value | 3, 2.5 GeV | V, p. 7 | "momentum thresholds of p1 > 3 GeV and p2 > 2.5 GeV" |
| paths[6].logic.terms[2], [3].value | 0, 1 GeV | V, p. 7 | "greater than 0 GeV and less than 1 GeV" |
| offline_binding[0], [1].analysis_range | 2.5 to 5.82 GeV (twice) | IV, p. 3 | "fall within the range of 2.50 to 5.82 GeV" |
| offline_binding[0].cut.low | 4 GeV | IV, p. 3 | "greater than 4 GeV ... in Bhabha and digamma candidate events" |
| offline_binding[1].cut.low | 3 GeV | IV, p. 3 | "greater than 3 GeV ... in dimuon candidate events" |
| offline_binding[2].cut.high | 0.5 GeV | IV, p. 3 | "energy deposited in the ECL for a muon candidate track be less than 0.5 GeV" |
| offline_binding[3].cut | 37.8, 120.5 deg | IV, p. 4 | "37.8° < θ1, θ2 < 120.5° in the laboratory frame" |
| offline_binding[4], [5].cut.high | 5, 5 deg | IV, p. 4 | "Δθ12 < 5° and the azimuthal opening angle ... Δϕ12 < 5°" |
| offline_binding[6].cut.high | 2.5 deg | IV, p. 4 | "tighter requirement for digamma events, Δϕ12 < 2.5°" |
| offline_binding[7].analysis_range, .cut | 2.5 to 5.82 GeV (twice) | IV, p. 3 | the same range; it holds for "the selected tracks or clusters", so for the lower energy too |
| offline_binding[0], [1].object_multiplicity | 1, 1 | IV, p. 3 | "the energy of the higher-energy particle in the two final-state particles": the cut acts on one object |
| offline_binding[8].cut.low | 1 GeV | IV, p. 6 | "at least two tracks matched with ECL clusters with energies greater than 1 GeV" |
| offline_binding[2] to [8].object_multiplicity | 2 (seven times) | IV, p. 3 | "we select the two tracks with the highest momenta, and for digamma events ... the two clusters" |

Unit changes: kHz to Hz, µs to s. Every strict limit of the source is written as `>=` or `<=`. "Both clusters below 2 GeV" is written as a cut on the leading one. The source does not state the
frame of the energies of paths[1] and of any quantity of paths[2], so these variable names carry no frame.

Not in the file, because no trigger path cuts on the variable: dimuon mass above 9 GeV/c2 (IV, p. 4).

Each software path is in the binding of every offline cut of its channel in the file, since the offline selection of a channel holds for its software bit. A hardware path is only in the
bindings of the variables that it cuts on.

## 2. Constructs

| Construct | JSON path |
|---|---|
| G5 efficiency methods | efficiency_plan[0] to [2]: `subsystem-orthogonal`, calorimeter paths against paths[3] (drift chamber); efficiency_plan[3] to [5]: `orthogonal-reference` |
| G7 combination of objects | offline_binding[2] to [8]: object_multiplicity 2 with `event-level-measurement`; efficiency_plan[0] to [2].combination |
| G7 independence statement | efficiency_plan[3] to [5].combination: `per-path-factors`, independence_test `unknown`. This is the combination of the two trigger **levels** (Eq. 3), not of objects; the source reports no test. The pair efficiencies are measured for the event, so no independence of the two objects is assumed, and none is stated |
| also used: G1, G2, G6 | graph.stages[].budget; graph.stages; prescale_columns (three data-taking periods) |

Reading of an unclear passage: the source calls the new bit of May 2021 "additional"; whether events then need the old bit, the new one or either is not said. The two are separate paths here.

Warnings of the validator (no error): td5_turn_on_missing 9, td1_bias_check_missing 6, td2_sizing_missing 6, td5_variable_not_bound 3, td1_cut_not_probed 3, td1_reference_not_written 3,
td1_reference_cuts_not_stated 3, td4_dead_time_not_stated 2, td2_input_unknown 2, and one each of td4_robustness_not_stated, online_inputs_not_stated, td1_reference_not_independent,
td3_rate_estimate_missing, td11_objective_not_stated, project_check_required. 17 listed unknowns are "unresolved".

## 3. Gaps

| # | What the source describes | Nearest form used | What is lacking | Compatible change | Severity |
|---|---|---|---|---|---|
| B1 | Test triggers use only the calorimeter, reference triggers only the drift chamber (V, p. 6) | `subsystem-orthogonal`, different variable names, input names of the stage | No field names the subdetector of an input, a variable or a path. TD1 compares names only: a cluster angle and a track angle pass as independent, although they are one physical quantity | optional `subsystem` of a stage input and `subsystems` of a path; TD1 compares them for this method | loses information; the point of the method is not checked |
| B2 | Redundant parallel hardware triggers; the software level reads whatever any of them accepts, and the analysis then asks for one hardware bit and one software bit (V, p. 7) | `seeds: []` | `seeds` mixes "what may start the path" with "what the analysis requires". With [] the cuts of all hardware paths count for each software path. Outside `illustrative` this file gets E td5_variable_not_bound twice (software_digamma, software_dimuon) and E td1_reference_not_independent once. All three go when the seeds name only the hardware bit of the channel and, for the reference, ecl_single_cluster (the source does not name the bit of the reference); with the seeds of the physics paths alone, the two of TD5 go | optional `required_paths` of an offline binding, or an `analysis_channels[]` block with the bits of each channel, read by TD1 and TD5 in place of the open seed list | loses information; false errors in a complete design |
| B3 | The software reference is looser than the offline selection, and fully efficient for events that pass it (V, p. 7) | `orthogonal-reference` | The efficiency is defined for events after the offline selection. A plan does not state its denominator selection, and a bootstrap chain is about the tested path, not about the offline selection | optional `denominator_selection` of a plan and `reference_efficiency_after_selection` with uncertainty | loses information |
| B4 | Efficiencies with uncertainties for data and simulation, by period, and correction factors data/simulation (V, p. 7; Table I) | none | A plan has no result; the efficiency in `sizing` is an expectation, not a measurement | optional `result[]` of a plan: column, data and simulation efficiency, factor, uncertainties, evidence | loses information |
| B5 | Total correction = hardware factor times software factor, for each channel (Eq. 3) | `combination` in each software plan | A combination belongs to one plan or binding and does not name the factors. The product over stages has no place of its own | optional `factors` (plan ids) in `combination` | loses information |
| B6 | The efficiency measured with Bhabha events is used for two-photon events; simulated efficiencies differ by process (V, p. 7) | note of efficiency_plan[0] | A plan has a path but no physics process, and no statement that a result is transferred to another process | optional `process` and `applied_to` of a plan | loses information |
| B7 | A misconfiguration: the logic in data was not the intended one, with a further change after August 2020 (V, p. 7) | intended logic, a period boundary, a note | A path has one logic for all columns; no "as run" logic | optional `logic_by_column` or valid columns of a path | loses information |
| B8 | A path that exists only after May 2021 | prescale 0 in the earlier columns | "Did not exist" and "switched off" are the same, and TD9 asks for evidence of a 0 that is in no source | optional `columns` of a path (where it exists) | cosmetic |
| B9 | "At least one cluster" with an energy and an angle; "both clusters" (V, p. 7) | `and` of thresholds, notes, leading and subleading variables | No node says that several cuts hold for the same object, or for how many objects | optional op `object-count` with terms and a minimum count, without the accidentals that TD7 asks of k-of-n | loses information |
| B10 | Strict limits; muon deposit "greater than 0 GeV" (V, p. 7) | `>=` 0 | Only `>=` and `<=`. For a deposit, `>= 0` is always true, while the source asks for a signal | comparisons `>` and `<` | cosmetic, but it changes the meaning of this one cut |
| B11 | A prescale 1/R for each bit; references with prescales other than one (II, p. 3; V, p. 7). The sentence follows the one on the looser software references; whether it covers the hardware reference is not clear | prescale `unknown` | "Known to be above 1, value not given" cannot be stated | none needed for a design; a note is enough | cosmetic |
| B12 | Offline cuts are "tighter than those in the trigger" (IV, p. 3), without turn-on curves. The lower limit of the subleading energy, 2.5 GeV, equals the thresholds of ecl_two_cluster_bhabha and software_dimuon; the 1 GeV cut on matched clusters is looser than the hardware thresholds | cut and analysis_range | A binding without a curve cannot state the online threshold that it exceeds; TD5 reports the curve as missing, and does not say that a cut lies on or below the threshold | none proposed: the rule is right to ask for the curve | cosmetic |
| B13 | A cut on the higher-energy particle, and cuts that both particles pass (IV, p. 3) | object_multiplicity 1 and 2 | The schema does not define object_multiplicity: the objects that the event needs, or those that the cut acts on | a `$comment` that defines the field | cosmetic |
