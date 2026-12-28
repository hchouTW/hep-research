# Texts for T9 (unit FIX-3)

## CHANGELOG
Already in the file: the three tools of the parked lanes are out of the "in preparation" list, and the new page is named. To add with the entries of the lanes:

- `sbi_diagnostics.py`: an unused column with one value per draw is named in `notes` under any name, since it may hold weights.
- `search_hyperparameters.py`: a split manifest that lists an id twice in one split is refused with the number, the id and the split.
- Behaviour evaluation: the grader `json_answer` reads a command as the shell and `argparse` would (module form, variables, `bash -c`, short options;
  `echo`, unknown and ambiguous options are refused); `train.log` of the case tiny-weights states the split.

## README and capability matrix
The rows of the parked lanes are gone. What still says "in preparation" or "registered only" belongs to tools that are built: use the texts of their lanes.
After that no file should say `not-implemented` for hep-ml.
