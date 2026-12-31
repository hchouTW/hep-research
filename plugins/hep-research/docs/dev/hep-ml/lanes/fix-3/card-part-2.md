# Card of unit FIX-3, part 2: points of join JN-6 and of the text check

Fixed before the first run of the code below; `card.md` is unchanged and its rows stay valid. Core-hours: 6 for everything, as before.

| Id | Check | Expected |
| --- | --- | --- |
| C1 | Parquet folder, first part in half precision, a later part with integers of 16 bits or more (2049) | refused with part, column and types; also inside a list and by both BDT tools, which use the same function |
| C2 | The same with integers of 8 bits, which half precision holds exactly | read as before |
| C3 | Parquet folder with a link to a missing file, also in a hive folder and behind a linked folder | refused with the name of the link, by the reader and by the list of files that `apply_bdt.py` hashes |
| C4 | Links to files that exist; missing targets under names that pyarrow leaves out (`_x`, `.x`) | read as before |
| C5 | `calibration.py`: empty or blank cell in the id column of a CSV file or JSON sample | exit 2, message with the number of such events and the first one; repeated ids are still taken as groups |
| C6 | Help of `make_grouped_splits.py` and `inference.py`, docstring of `train_bdt.py` | no reader "as soon as"; no parked tool; only numbers of the record of lane C2 |
| V2 | Broken variants of C1 to C5 | each one caught |
