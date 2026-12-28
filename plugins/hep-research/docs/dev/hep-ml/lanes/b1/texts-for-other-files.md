# Texts for files that lane B1 does not own

**Docstring of `scripts/train_bdt.py`** (lane F2, JN-7)

- Optional key: `"working_point_bins"` ({"column": COL, "edges": [...]}; needs working_point_efficiencies; a cut per bin, low <= value < high).
- In "checks": "Working points: score cuts at the target signal efficiencies, from the out-of-fold scores with physical weights (simulation), with
  the efficiency reached, the uncertainty of each efficiency for a given and for a chosen cut, raw and effective entries, and the mark
  statistics-limited below 10 effective entries; with working_point_bins also per bin of a column".
- In "Output": "working_point_definition" and, with bins, "working_points_per_bin" (also in run_summary.json).
- Exit code 2 also when the physical weights of a class sum to 0 in the sample or in a fold (a traceback before); up to rounding: a warning, and the AUC concerned is null.

**CHANGELOG.md**, section Unreleased:

- hep-ml: `train_bdt.py` gives every working point an uncertainty for the cut as it is and one for a cut that is chosen again on each sample, the
  rejection, raw and effective entries, and a mark with a reason where fewer than 10 effective entries carry a number. The new key
  `working_point_bins` gives a cut per bin of any column. Cuts and efficiencies of existing calls do not change; the output has more fields.

**`references/multivariate-analysis-bdt-nn.md`, "XGBoost in an analysis"** (section of lane A), at "Working points": add "with uncertainties, and
per bin on request: see "Working points per bin"".

**`README.md` of hep-ml**, line of `train_bdt.py`: "working points with uncertainties, also per bin".

**`docs/capability-matrix.md`**, row of the BDT trainer: evidence `tests/skills/hep_ml/test_bdt_evaluation.py` (closed forms, 500 toys per kind of
uncertainty) and the study in the lane folder.

**Run summary (I2)**, optional field `working_points_per_bin`: `{"column", "edges", "bin_rule", "bins": [{"low", "high", "signal", "background",
"working_points"}], "rows_outside", "definition"}`; absent without the key.
