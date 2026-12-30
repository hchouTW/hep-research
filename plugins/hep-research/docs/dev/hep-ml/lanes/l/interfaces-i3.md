# Text of lane L for `docs/dev/hep-ml/interfaces.md`, section I3

The integrator enters it. Heading of the section: "## I3: scored sample (lanes C1 and D2; read by E and L)". In the version note, L is no longer in the list
of parked lanes: `score_pair_problems` and the file of another tool are back.

Row to add to the table of the comparisons, and the paragraph below the table (as in version 4):

| A model and its quantized version, event by event (L) | The ids, as sets of text; with two sidecars also `score_kind`, `score_columns` and `fold_rule` | `model_hash` and `calibration`, which L reports; the order of the rows | `score_pair_problems(first, second)` |


L also takes a file of another tool, without a sidecar. That file needs the columns `id` (unique) and `score`; an empty score is a missing
one, other columns are ignored unless the user names them. L then compares `score` only, reports the hash of the file with
`model_hash: null` and `calibration: null`, and names the file as "without a sidecar". What the sidecar would have said (score kind, fold
rule) is not assumed to be equal: L reports it as not checked. A sidecar that exists must fit its file, otherwise exit 2. A calibrated
score is compared only when both files have one. Fixture without a sidecar: `scored_sample_other_tool.csv`.
