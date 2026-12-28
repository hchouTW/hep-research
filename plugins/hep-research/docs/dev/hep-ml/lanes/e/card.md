# Turn scored systematic variations into binned templates (lane E)

## Background
A classifier output is often the fitted observable. Its systematic variations must be scored again by the same frozen model, because events migrate between score bins. No tool of the plugin does this (task file, Appendix A, E6). The Monte Carlo error of a difference is usually far smaller than that of two independent samples, because both hold the same events; a tool that ignores this hides real shifts, and one that assumes it wrongly invents them.

## Objective
`score_systematics.py` writes a HistFactory workspace that pyhf reads, a shape-limit input where that format can hold the set, and a summary with the error of every difference, from scored samples of one frozen model. It refuses sets that cannot be compared.

## Scope

### In Scope
- Files owned and changed: `skills/hep-ml/scripts/score_systematics.py`, the section "Systematic variations as templates" of `skills/hep-ml/references/ml-analysis-decorrelation-and-systematics.md`, `tests/skills/hep_ml/test_score_systematics.py`, this folder; regenerated inventories if a gate asks for them.
- Interfaces used: I1 (reader), I3 (scored sample, `template_set_problems`). Interface provided: none; the configuration file is documented in the script.

### Out of Scope
- `examples/analysis-to-paper/run.py` and runs with real scores of C1 and D2 (JN-2).
- Smoothing, symmetrization, pruning, fits and limits (hep-statistics). README, CHANGELOG and capability-matrix lines: their text is in `elsewhere.md`, for the owner of these files.

## Repository Context
- `skills/hep-statistics/scripts/syst_templates.py` and `core/stats/likelihood_limits.py` read the shape-limit input; caps in `SHAPE_ASYMPTOTIC_CAPS` and `SHAPE_MAX_NUISANCES`.
- `skills/hep-ml/assets/table_reader.py`, `core/status.py`, `tests/skills/hep_ml/interface_checks.py` and its fixtures.
- pyhf 0.7.6: `staterror` has one parameter per bin, width from the quadrature sum of the samples over their summed yield, fixed where that sum is zero.

## Technical Approach
1. Read the nominal sample(s) and one sample per side of a variation, or weight columns of the nominal sample. Check sidecar, hash, model, calibration and fold rule before any number is used.
2. Per event i and bin b, d_ib = w'_i [i in b, varied] - w_i [i in b, nominal]. Shift D_b = sum d_ib, variance sum d_ib^2, over the union of the events. With a correlation group (several rows of one collision) d is summed per group first.
3. The user must say for each varied sample whether it holds the `same-events` or is `independent`; there is no default. Equal ids of two independent productions would otherwise be taken for shared events. Events of independent samples add w^2 of both.
4. Signed weights stay signed. Nothing is clipped. A negative nominal or varied content, a bin with nothing expected, or a background without events in a bin (unless allowed by the configuration) gives `refused`, exit 1, no file.
5. Workspace: one modifier name per source in all samples it moves; one-sided: `lo_data` equal to the nominal; `staterror` shared by all samples; observations are the Asimov sum.
6. Shape-limit input only when no source moves signal and background and no limit is exceeded; otherwise the reason goes into the summary.

## Deliverables
- Script, page section and test module; `studies/broken_variants.py` and its result; `elsewhere.md`; `state.yaml`.

## Acceptance Criteria
All tolerances are fixed here, before the first run.

| Id | Check | Expected value and tolerance | Basis |
| --- | --- | --- | --- |
| W1 | pyhf reads the workspace (schema check on); expectation at theta = 0, +1, -1 of each source equals the sums of weights per bin, counted in the test by a plain loop | 1e-9 relative | pyhf, exhaustive |
| W2 | A source in signal and background is one parameter; two sources are two | exact | pyhf |
| W3 | Fit of the Asimov data of mu = 1 and of mu = 1.7 | mu within 1e-3 | pyhf |
| W4 | `staterror` widths of pyhf equal sqrt(sum w^2) / sum w of the bin over all samples | 1e-9 relative | pyhf, exhaustive |
| L1 | Two-sided variation with non-integer yields: `positivity`, `smooth` and `prune` of `syst_templates.py` | exit 0 each | other tool |
| L2 | Two-point variation: `symmetrize --method mirror-up` with its declaration, then `down_err` from the summary, then `smooth` | exit 0 each | other tool |
| L3 | A shared source; nine nuisances; 101 bins; b above 1e4; mc_stat above 100; total above 1e6 | no file, reason names the limit; workspace is written | behavioral |
| C1 | One Gaussian feature, linear score, shift 0.2 sigma, 200,000 events: nominal and varied contents against the normal integral | each bin within 5 of its own errors | closed form |
| C2 | Same: error of the shift against sqrt(n P(event changes bin b)) from the normal integral | 5% in bins with more than 2,000 expected movers | closed form |
| C3 | 400 toys of 2,000 events, shared events: pulls (D - expected D) / error, RMS over all bins | 0.90 to 1.10 | closed form |
| C4 | Same toys with a second, independent sample that has the same ids: declared `independent`, RMS as in C3; declared `same-events` | 0.90 to 1.10; the control must be above 1.10 | closed form, control |
| B1 | Fully shared events, signed weights: error against 500 Poisson bootstrap replicas of the events | within 10% in every bin; the independent-sample formula is off by more than 10% in every bin | resampling |
| B2 | Rows in groups of 1 to 4 with a group column: error against 500 bootstrap replicas of the groups | within 10% in every bin; without the column off by more than 10% in at least one bin | resampling |
| H1 | Hand-made table: an event that stays, one that moves, one that disappears, one that appears, one with a negative weight | exact fractions | by hand |
| E1 | Change of the working-point efficiency and its error against 500 bootstrap replicas | value 1e-12; error within 10% | resampling |
| R1 | Different model hash, calibration or fold rule; changed CSV; data as input; a label not named; the same id with another label | no file; exit 2 | behavioral |
| R2 | Negative content, empty expectation, empty background bin; event outside the edges or without a score | refused unless the configuration allows it (never for the first two) | behavioral |
| R3 | Bad configuration (unknown, missing or repeated key, unsorted edges, NaN), missing file, NumPy missing | exit 2, 2, 3, no traceback, nothing written | behavioral |
| I1 | Row order and renamed ids (consistently) | same templates and errors, 1e-12 | invariant |

- Broken variants that must be killed: independent-sample variance; modifier name per sample; mirrored one-sided side; |w| for w; bin of the nominal event used for the varied one; group column ignored; calibration check removed; observations rounded; signal left out of `staterror`; matching across classes by id alone; upper edge open.
- Gates G1 to G9 and ACC. G4 may show only the lines of `elsewhere.md`.
- Reported without a limit: time and peak memory for 1,000,000 events with one weight and one re-scored variation.
- Core-hours: 14 (G1 1.5, G2 8, G3 2, repeats after review the rest).
- Fix rounds: at most three; after that stop and report.

## Validation
- `python3 -m unittest tests.skills.hep_ml.test_score_systematics`; the broken variants on a copy of the needed files.
- Lane-level G2, G1 and G3 as Slurm jobs; G3 with the reader and workspace modules and pyhf required.

## Open Questions
- None that blocks.

## References
- Task file: WP-E, D1, Sections 3.5, 3.6, 4.2; `interfaces.md` I1 and I3.
- `skills/hep-statistics/references/nuisance-modeling.md`, sections on one-sided systematics and MC statistics.
