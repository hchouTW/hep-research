# Decisions of the schema revision to trigger-design/1

Input: `schema-gaps.md` and "Carried to later phases" in `gates/T1.md`, `gates/T2.md` and `gates/T3.md`. Written before the revision.

**Rule for groups 2 to 5.** A field is added when a rule or a tool reads it, or when a rule is silent without it. What only describes a system stays in
`notes`, because an optional field that nothing reads can be wrong without anyone seeing it. It can still be added later as a minor change.

## Group 1: all 15 rows are closed

The direct form of each case in `test_trigger_design_refused_designs.py` passes without an error or an open finding. Beside every row a wrong design with
the same property is still refused, and has a test.

| Row | Change | Wrong design that stays refused |
| --- | --- | --- |
| budgeted-stage-without-paths | no table asked of a stage without paths; its rates are compared with those of the stages in `after` | rates that differ from the inflow; depth over the limit |
| limit-on-the-average | budget `averaged_over_columns`: names of limits that hold for the time-weighted mean | mean above the limit; no time for a column (open) |
| seeds-read-as-requirements | a plan and a binding can name the seeds that the analysis requires (`required_seeds`) | a required seed that is not a possible seed of the path; a required seed that shares the probed variable |
| looser-reference | a plan can state that the path implies the reference, checked where the logic allows, `k-of-n` too, with the reference's own inefficiency | a reference that is tighter in one term or in k; no number for its inefficiency |
| path-without-cut | operator `accept`; plans and bindings of the seeds are used | `accept` behind a seed without a plan; `accept` with terms |
| lossless-streaming-stage | TD8 leaves out a stage without paths | a streaming stage with a threshold and no unreduced sample |
| time-per-thread | `threads_per_core` beside the farm | the product above the cores |
| no-search | method `none`; no evaluation sample and no objective asked | `none` with evaluations, a search space or a figure of merit |
| prescale-not-an-integer | 0 or any number of at least 1 | 0.5 |
| rates-from-monitoring | `online-monitoring` | rates for a changed menu taken from it (warning) |
| dead-time-throttled-or-measured | models `throttled` and `measured`, with the fraction in `live_time` | the fraction missing |
| other-search-method | `other` with a description | without the description |
| majority-without-window | accidentals asked only for a node with a window or a path of a class with one | a coincidence class without a window |
| veto-on-a-seeded-path | `veto` on the logic of any path with seeds; its two losses asked | veto on an unseeded threshold; losses missing |
| unbiased-path-for-rates | `purpose` of an unbiased path: `efficiency` (default) or `rates` | `rates` while a plan uses the path as its reference |

## Group 2: a rule is silent

| Gap | Decision |
| --- | --- |
| subsystem-orthogonal compares names only | Add `subsystems` to a path. The same subsystem in path and reference is an error, none stated a warning |
| Path and reference share a seed that nothing measures | Add a warning |
| No prescale stated | Add a warning |
| One unknown edge switches off the cover check | Check the known edges; a side left out of a condition interval is open |
| Buffer filling and depth never compared | Decline: a mean inflow and outflow do not decide the filling, which depends on the time structure. Stated in the schema comment |
| No accidental rate asked of a window multiplicity | Add to TD7 |

## Groups 3 to 5

| Gap | Decision |
| --- | --- |
| Efficiency from simulation has no method; injection rate always asked | Add method `simulation` (bias check on data asked) and `not-applicable` for the injection rate |
| Value of a measured efficiency | Add `result` (value, uncertainty, process) to a plan; the uncertainty is asked and compared with the target of the sizing |
| Value of the figure of merit (T2) | Add `figure_of_merit_value`; `optimization-biased` stays the label that decides |
| `unknown` leaves that nobody listed; `unknown` fields deleted from a cross-fitted design (T2, T3) | Compare the full path; missing optimism or uncertainty of a cross-fitted figure is open, as `unknown` is |
| Window of unequal channels; comment on `retriggering` (T1) | `window_s` can be a list by channel; correct the comment |
| N2, half or full width of a window | A sentence in the schema |
| Dead time of single channels or a full memory | Covered by the models `measured` and `throttled` |
| Unreduced sample as a rate or a share of the time | Decline: both convert to the fraction; stated in the comment |
| Strict comparisons, `not`, categories | Decline: `>=` and `<=` with the next value say the same for counts, and there is no difference for continuous quantities |
| Budgets of streams, limits by column, readout windows, held data, cut values by column, event size by column, states, member counts, several objectives, all rows of group 4 | Decline: no rule or tool reads them; `notes` |
| Group 5 | Decline, but for N2 |
