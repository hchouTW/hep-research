# Words for interfaces.md

**I7, keys of `metadata`** (new row): `scoring_precision` | `"fp32"`, `"bf16"` or `"fp16"`, optional (FIX-8) | Precision of the scores from which epoch, working points and score files were made; the trainer writes
`"fp32"` whatever `precision` says. Absent: the scores were made in `precision`. Same key at the top level of `run_summary.json`. A checkpoint with neither key says nothing about precision: `inference.py` takes fp32 and warns.

**I7, `inputs`** (addition): `"stored_as": "arrays"` or `"lists"`, optional (FIX-8), of the training table. After `"lists"` padded arrays are refused; absent: not known, arrays are taken. A table of lists needs no column for `mask`.

**I7, resume** (addition): a `last.pt` whose scores were not made in fp32 is refused.

**I3, sidecar** (new row): `scoring_precision` | object, optional (FIX-8), written by `inference.py` for a network | `{"used": ..., "recorded": ... or null, "training": ... or null}`. Absent: single precision.

**I4** (changes): `make_grouped_splits.py` writes `assignment` in every mode, so only manifests of earlier versions and of other tools lack it. `inference.py --external-scores` takes the case rule from it; without the
record, a manifest that lists ids which differ in case only is read with case, any other without.

**I3, "One template set (E)"** (addition to "Must be equal"): `scoring_precision.used`, with absent equal to fp32. Checked by `score_systematics.py`, not by `template_set_problems`.
