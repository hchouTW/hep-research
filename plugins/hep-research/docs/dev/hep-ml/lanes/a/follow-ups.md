# Follow-ups of lane A

- The committed output of `examples/analysis-to-paper/` was written by plugin 0.54.0 (contracts 3.18.0). A rerun on the parent differs from it in
  four files, in the version stamps and the hashes that follow from them. So the acceptance row "committed output byte-identical" was
  read as: the committed files are untouched, and a rerun on the fix is byte-identical to a rerun on the parent. Regenerating the example is not part of
  this lane.
- After a `failed` run the `scores.csv` and the models of an earlier run stay in `--out-dir`; the output names them. Only `run_summary.json` is removed, as
  the task asks. A run that ends as `rejected` or `incomplete` before the folder is prepared leaves an earlier summary in place.
- The entry BDT-EVENT-KEY-FORM has no advisory: the task plans two. It carries an `advisory_waiver` whose field `decided` the maintainer fills in, or it
  gets an advisory.
- `docs/capability-matrix.md` does not name the three new options (file not owned by this lane).
- The effect of a plain mean instead of `math.fsum` on scikit-learn scores (task file: up to 0.13) was not seen in a short search with this lane's toy; the
  rounding is therefore tested on the weights themselves (`MeanOneWeights`), not on scores.
