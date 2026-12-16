# Python API and format readers

The `hep_statistics` package in `<plugin root>/skills/hep-statistics/scripts/hep_statistics/` is a thin Python layer over the command-line tools of this skill. It adds no method: every entry point runs the tool's own command-line entry in the calling process and returns what the CLI prints. Use it from a notebook or a driver script; for a one-off answer, run the CLI.

## Contents

1. [Calling a tool](#calling-a-tool)
2. [Entry points](#entry-points)
3. [Same output as the CLI](#same-output-as-the-cli)
4. [Format readers](#format-readers)
5. [Asymmetric errors](#asymmetric-errors)

## Calling a tool

```python
import sys
sys.path.insert(0, "<plugin root>/skills/hep-statistics/scripts")
import hep_statistics as hs

r = hs.cls_limit(n=2, b=3.7, cl=0.95)
r.exit_code, r.status, r.json["observed_upper_limit"]
r.argv          # the CLI command that gives the same bytes (tool path relative to <plugin root>)
```

- Keyword options become flags: `sigma_b=0.5` is `--sigma-b 0.5`; `True` is the bare flag; `False` or `None` leaves it out; a list repeats the flag. Positional arguments pass through as strings.
- `input=` is a file path (a relative path resolves against your working directory, as on the CLI), a dict or list (written as JSON to a temporary file for the call), or the `Result` of another call (for `result_artifact`, whose `--cli-output` is a tool's output). The temporary file is deleted before the call returns, so `r.argv` then names a file that no longer exists and a tool that echoes its input path shows the temporary name; to keep a runnable command, write the input to a file and pass its path.
- `hs.run(tool, ...)` runs any other tool of the plugin the same way, for example `hs.run("core/stats/statistical_toys.py", subcommand="boundary", n=5, b=1.2)`.
- The result is a `Result`: `exit_code`, `stdout_bytes`, `stderr_bytes`, `argv`, and the parsed `json` and `status`. Exit codes and statuses are the tool's own ([core/stats guide](core-stats-guide.md)); the API never raises on a refused input, it returns exit 2 as the CLI does.

## Entry points

One per tool in the Default column of the Step 0 table (the frozen list and the defaults added since):

| Entry point | CLI |
|---|---|
| `cls_limit`, `fc_interval` | `poisson_diagnostics.py cls-limit`, `fc-interval` |
| `profile_cls`, `profile_significance` | `likelihood_limits.py profile-cls`, `profile-significance` |
| `shape_limit`, `shape_significance`, `contour` | `likelihood_limits.py shape-limit`, `shape-significance`, `contour` (`input=`) |
| `covariance_fit` | `covariance_fit.py fit` (`input=`) |
| `pdf_reweighting` | `pdf_reweighting.py` (`input=`, positional) |
| `c90_fit` | `modulation_series_fit.py c90-fit` (`input=`) |
| `ratio_cov`, `unfold_scan` | `statistical_toys.py ratio-cov`, `unfold-scan` (`input=`) |
| `unfolding_closure` | `unfolding_diagnostics.py closure` (`input=`) |
| `bayes_diagnose`, `bayes_posterior` | `bayes_diagnostics.py diagnose`, `posterior` (`input=`) |
| `model_comparison_lrt` | `model_comparison.py lrt` (`input=`) |
| `simcal_check`, `simcal_p4` | `simcal_chain.py check`, `p4` (`input=` is the contract) |
| `li_ma_significance` | `li_ma_significance.py` |
| `look_elsewhere_brute`, `look_elsewhere_gross_vitells` | `look_elsewhere.py brute`, `gross-vitells` (`input=`) |
| `look_elsewhere_2d_euler` | `look_elsewhere_2d.py euler` (`input=`) |
| `gof` | `sensitivity_and_gof.py gof` (`input=`) |
| `split_consistency` | `split_consistency.py` (`input=`) |
| `combine_measurements` | `combine_measurements.py` (`input=`, positional) |
| `project_uncertainty` | `project_uncertainty.py` (`input=`, positional) |
| `tail_extrapolation` | `tail_extrapolation.py` (`input=`) |
| `pcl_efficiency`, `efficiency_interval` | `pcl_efficiency_ratio.py efficiency`, `efficiency.py interval` |
| `result_artifact` | `result_artifact.py` (`input=` is the tool output, `--cli-output`) |

Also `roofit_result` (`roofit_fit_check.py result`, the RooFitResult reader; needs PyROOT). `hs.ENTRY_POINTS` lists them with their tool path and input option.

## Same output as the CLI

An API result and a CLI run with the same arguments, working directory and environment give the same exit code and the same stdout bytes, provided the caller keeps the conditions at the end of this section. This holds because:

- the tool file runs as `__main__` with the CLI's `sys.argv`, and its folder first on `sys.path`;
- the plugin's modules are imported fresh for the call and the caller's are restored afterwards, so no state carries over between calls, and the provenance block lists the tool's modules, not this package;
- nothing is recomputed, rounded or relabelled: status labels, the applicability block and the assumption ledger come from the tool. `HEP_RESEARCH_REPRODUCIBLE=1` rounds in both or in neither.

Conditions on the caller:

- Do not run other threads that print or import plugin modules during a call. The lock serializes API calls only; the output capture and the fresh plugin modules are process-wide, so another thread's print lands in the tool's output.
- Keep the default warning filters and NumPy error state: under `-W error`, a test runner's filters or a changed `np.seterr`, a tool warning can become an exception (exit 1) where the CLI succeeds.
- The tool's folder is put first on your `sys.path`; a module of yours that shadows one the tool imports changes the run (the CLI has only the tool folder and site).

A tool that is slow on the CLI is as slow here. Output files a tool writes (`--out`) are its own.

## Format readers

`hep_statistics.formats` is one front end to the readers the plugin already has; it adds a reader only where none existed (TGraphAsymmErrors, TMatrixDSym). `formats.READERS` lists every reader with its owner, entry, output, units and handling of asymmetric errors.

| Format | Reader (owner) | From Python |
|---|---|---|
| dataset-record | `formats.read_dataset_record` (hep-statistics) | table: edges, values, unit, components; `dataset_payload` gives the stored payload back |
| HEPData table (JSON; YAML with PyYAML) and its covariance table | the `hepdata_record` reader of `<plugin root>/adapters/hepdata/` (HEPData adapter) | run it, then `read_dataset_record` on its output |
| CSV, FITS (astropy) or HEPData table with a spec | `hep-theory/scripts/import_published_table.py` (hep-theory) | run it, then `read_dataset_record` |
| published text matrix | `build_covariance.py import-matrix` (hep-statistics) | `formats.read_matrix(path, record)` (needs NumPy) |
| TH1 to TH3 | the canonical reader of `hep-computing/scripts/check_histogram_errors.py`, also used by `hep-computing/scripts/summarize_histogram_statistics.py`; `hep-computing/scripts/compare_root_histograms.py`; the event-display `export_histogram` asset (hep-computing); `hep-measurement/scripts/check_systematic_variations.py --input` (hep-measurement) | run the owner's script |
| RooFitResult | `roofit_fit_check.py result` (hep-statistics) | `hs.roofit_result(file=..., name=..., edm_max=...)` |
| TGraphAsymmErrors, TMatrixDSym | `hep_statistics.root_objects` (hep-statistics) | `formats.read_root_object(path, name, kind)` |

The ROOT readers use PyROOT, else uproot (`backend="auto"`, or name one); with neither, they raise `MissingBackend` (the CLI class missing-dependency). A TGraphAsymmErrors gives its axis titles (`x_title`, `y_title`, where a TGraph keeps its units; `None` when none is stored). A TMatrixDSym file stores the packed upper triangle (ROOT's streamer), which the uproot path expands, so a file always gives a symmetric matrix; any other element count is refused, and an in-memory object whose two triangles differ is refused, never symmetrized. A TGraph, TGraphErrors, float or general matrix is refused with its class name. Readers raise `ReaderError` on bad input (the CLI class rejected).

## Asymmetric errors

No reader turns an asymmetric error into a symmetric one:

- in a dataset-record an asymmetric error is a pair of components named `<name> (+)` and `<name> (-)`, marked `"gaussian": false` by the HEPData adapter's reader and writer and by `hep-theory/scripts/import_published_table.py`; `read_dataset_record` lists each pair in `asymmetric` whatever its flag and keeps both sides as stored;
- a non-Gaussian component named as one side without the other is listed in `one_sided` and kept as stored;
- `build_covariance.py dataset` and `series` refuse either in a covariance (exit 2); `dataset` builds when both sides are `--exclude`d (carry the error in the fit);
- `formats.require_symmetric(table)` refuses a table with either, for a use that needs symmetric errors: give a symmetric component explicitly, with its rule, rather than averaging the two sides;
- TGraphAsymmErrors low and high errors stay separate (`eyl`, `eyh`); `symmetric_y_points` only counts points where they are equal.
