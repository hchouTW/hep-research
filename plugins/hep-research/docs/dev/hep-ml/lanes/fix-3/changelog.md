# Texts for T9 (unit FIX-3)

## CHANGELOG
Already in the file: the three tools of the parked lanes are out of the "in preparation" list, and the new page is named. To add with the entries of the lanes:

- `sbi_diagnostics.py`: an unused column with one value per draw is named in `notes` under any name, since it may hold weights.
- `search_hyperparameters.py`: a split manifest that lists an id twice in one split is refused with the number, the id and the split.
- Behaviour evaluation: the grader `json_answer` reads a command as the shell and `argparse` would (module form, variables, `bash -c`, short options;
  `echo`, unknown and ambiguous options are refused); `train.log` of the case tiny-weights states the split.
- Parquet folders (`table_reader.py`, and with it all tools that read them): a link to a file that does not exist is **now refused**; pyarrow leaves it out without a
  message, so its events were missing from table and hash. Integers of 16 bits or more in a later part are refused when the first part has half precision, which
  would round them (2049 to 2048).
- `calibration.py`: an empty cell in the id column is **now refused** (exit 2) with the number of such events. The same holds for an empty or
  blank string in a JSON sample, which was taken as an ordinary id. Before, empty cells of a CSV file counted as one repeated id. This makes the sentence "an id column without one id per event" of lane Q2 true for CSV files too.
- `train_bdt.py`: the help gives the numbers of the recorded study of the domain models (0.38%, 53.8%, 1.04%, 57.1%).

## README and capability matrix
The rows of the parked lanes are gone. What still says "in preparation" or "registered only" belongs to tools that are built: use the texts of their lanes.
After that no file should say `not-implemented` for hep-ml.
