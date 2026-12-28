# Seams of the BDT trainer, walked through for the lanes B1, B2, C2 and F2

The rules and the keys of `state` are in the docstring of `assets/bdt_inputs.py`. This page goes through the needs of each lane
in the task file and says where each one goes. "Shown" means that `example_lanes.py` builds and runs it end to end, alone and
with the other three lanes together; it also checks that no other file differs. "Placed" means that the place exists and was
read, but nothing was run. `example_tests.py` runs the existing tests with the code of one lane. All paths are in `skills/hep-ml/`.

Every module: a new key goes into `DEFAULTS` (reported under `defaults_used`) or is read with `cfg.get`; its check into
`check_config`; its columns into `needed_columns`. An absent column is refused by name.

## B1: `assets/bdt_evaluation.py`

| Need | Place | |
| --- | --- | --- |
| `working_point_bins`, its check, a bin column that is no feature | `DEFAULTS`, `check_config`, `needed_columns`; values from `numeric_column` | Shown |
| Points per bin, n_eff, `statistics-limited`, warning | Called in `evaluate`; `result_additions`, `summary_additions`, `warnings` | Shown |
| Two uncertainties on the global points | The rows of `working_points` in this module; more fields per row | Placed |
| Bootstrap that repeats the choice | Unit: `state["event_keys"]`, always the event key, also when the folds follow groups; score, y, w, fold; the seed is `cfg["seed"]` | Placed |

## B2: `assets/bdt_folds.py`, `assets/bdt_weights.py`

| Need | Place | |
| --- | --- | --- |
| `--negative-weights resample` | One entry in `POLICIES`; choices, help, texts and labels follow | Shown |
| Resampling per class in the training and in the validation part, never in the test fold | `fold_weights(args, state, train, validation)`; features in `state["x"]` | Shown |
| Selection keeps the signed weights | `validation_objective` uses `state["w"]`, never the fold weights | Shown by structure |
| Missing values and negative cells refused, cell report | `InputError` or `Stop` in `fold_weights`; report in `state["weights"]` | Shown |
| `fold_manifest`, required `id`, `fold_group_columns` | `check_config`, `needed_columns`, `stored_column`, `assign_folds` | Shown |
| No `fold_group_columns`: the names come from the manifest's `assignment` | `check_config` reads the manifest and fills `cfg["fold_group_columns"]`; it runs before `needed_columns` | Shown |
| Groups in the written fold manifest | `state["split_groups"]`; `state["event_keys"]` must be set too and stays the event key | Shown |
| `cell_resample` | `need("scipy")` and the import of `hep_metrics` inside the function: `--help` must work without NumPy | Shown |
| Validation part by whole groups, another one for each test fold | `validation_rows` holds one mask per fold | Shown |
| `folds.method`, `salt`, `validation_salt`, `grouping_key` | `state["fold_rule"]`, `state["grouping_key"]` | Shown |
| `fold_group_columns`, `assignment` | `summary_additions` | Shown |
| Draw within each class, refusals for groups | `assign_folds` and `check_folds` | Placed |
| Faster keys, split check without a subprocess (WP-F item 3) | `event_keys`, `check_folds` | Placed |

Refusals in `assign_folds` come before the output folder is made. The order for one fold stays: policy, class factors, mean |w|.

## C2: `assets/bdt_records.py`

| Need | Place | |
| --- | --- | --- |
| `training_sample_kind`, `domain_events` | `check_config`, `DEFAULTS` | Shown |
| `rounds_per_fold`, `missing_rates`, `domain_models` with files | `write_summary`: `state["models"]`, `state["x"]` (NaN = missing), `state["out_dir"]`, `summary_additions` | Shown |
| Files of an earlier run named by a failed run | `RESULT_FILES` | Shown, by the existing test with the added pattern |
| The run folder still validates with the domain models in it | `write_ml_artifact.py` lists the files of `domain_models` as outputs and checks their sha256 | Shown |

## F2: `assets/bdt_inputs.py`, `assets/bdt_backends.py`, `scripts/train_bdt.py`

| Need | Place | |
| --- | --- | --- |
| Read only the needed columns, as arrays; float32 features | `read_events`: `needed_columns` of all modules, and the event-number columns. The others take columns only through `numeric_column` and `stored_column`, which F2 may change inside; `event_keys` takes lists and arrays | Shown |
| `importance_events` | `DEFAULTS`, `add_importance` | Shown |
| Keep the best models only; folds or grid points outside | `train_and_select`; it ends with `accept_models`, which refuses a model without a split and warns | Shown |
| One matrix per fold, `device`, recorded | `train_and_select`, the backend classes, `record_environment` | `device` recorded: shown; the rest placed |
| Text of the new keys in the docstring | `scripts/train_bdt.py` | Placed |

## Where the split is not the plain table of the task file

- The checks of all keys that exist today stay together in `bdt_inputs.check_config`, in their old order. Divided among the
  modules they would run in another order, and a configuration with two faults would get another message.
- `needed_columns` of `bdt_folds.py` leaves out the event-number columns: `event_keys` refuses an absent one later, with its own
  text, as before.
- The mass column is converted in `bdt_inputs.read_events`, because a faulty one was always reported there. New columns use
  `numeric_column` in the module that needs them.
- `validation_rows` is new: one mask per fold instead of one for all, because lane B2 needs it.
- Two known differences from the parent, both without effect on a result: `"event_number": []` ended in a traceback with a
  ValueError and still does, with another text; and the names `whole_number`, `PLAIN_INTEGER`, `Skl` and `js_distance`, which no
  test and no tool imports, are gone from `train_bdt.py`, as are `load_config`, `read_table`, `need`, the metric functions and the backends.
- No test patches a name of `train_bdt.py`; the names that tests call are imported there and are the same objects.

## What the checks showed

- **Comparison** (`compare_outputs.py`): 197 runs (127 good, 70 refused, incomplete or failed) and 841 configurations with one or two
  faults are byte-identical to the parent's. Two runs of the parent do not differ either, so nothing is normalized; only the folder
  of the program is replaced in stderr, and of a traceback the last line is compared. All 11 deliberate changes are found. In the
  first round four were not: one named a text that had moved to another module, and for three no case could show the change. Three
  cases were added (a sentinel inside the range of the feature, a noisy validation loss, 40 working points).
- **Examples** (`example_lanes.py`): 37 checks hold. A first version asked for a signal efficiency within 0.03 of its target
  in each bin; one bin gave 0.54. That is a property of the present working points, not of the seams: with few shallow trees many
  events share a score and cannot be separated. The example now recounts the efficiency from `scores.csv`. Lane B1 should not test
  end-to-end efficiencies more tightly than the ties allow.
- **Time** (`timing.py`, 200,000 events, 20 features): the first measurement failed its limit (1.06 against 1.03, medians of three).
  It read the parent from the local disk and the new code from the shared file system, and single runs took 10 to 19 s. Repeated with
  both on the local disk and nine repetitions: wall time 1.003, processor time 1.007, memory 0.985. The rest is about 0.1 s in
  `event_keys`, because `fold_rules.py` does more checks per key than the old code; lane B2 can remove it (WP-F item 3).
