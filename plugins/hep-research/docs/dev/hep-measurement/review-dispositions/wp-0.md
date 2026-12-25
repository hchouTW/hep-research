# WP-0: independent review and dispositions

Reviewer: a fresh-context agent that did not write the package; commit `8346444b5`; 2026-12-24. Critical 0, major 0, minor 5.

| # | Finding | Disposition |
| --- | --- | --- |
| 1 | Schema entries of four fields, most vocabulary values and the scheme parameters had no test that fails without them | Fixed: tests for every value, all eight covariance models and a wrong type per field; 32 variants added |
| 2 | "Specs without these fields get the same findings as before" is too strong: another shape, or a near-miss of a key, can now be an error | Fixed: the changelog says so. For T10: the bump commit states why this is a contracts minor |
| 3 | The comment of `radiative_level` says that the review judges it, which holds for a measurement-spec only | Fixed: comment. The prediction and dataset-record side goes to `follow-ups.md` with OQ-7 |
| 4 | The `radiative_correction` definition does not give the direction of the factor | Fixed: it multiplies the cross section with QED radiation (for Born, sigma_Born/sigma_rad) |
| 5 | Generic key names (`test`, `sample`, `start`) weaken the older "listed in unresolved_inputs" match, which accepts the bare word | Not fixed here: a stricter match could change the findings of existing artifacts. In `follow-ups.md` |

Notes for later packages: a defect spec of WP-B needs object items in `proposed_scheme`; `null` in `threshold`, `start` or `max_range` is already `schema.type`, so the later rules must not count it as blank; no planned rule reads `fixed_before_unblinding: false`.
