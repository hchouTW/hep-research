- hep-ml: `apply_bdt.py` reads three inputs that `train_bdt.py` already took: a `.parquet` folder of parts, the short name of a leaf of a split ROOT branch, and
  RNTuple fields with a dot in their names. The reading is now in `assets/table_reader.py`, so other tools with that reader know the names, too. The hash of a
  folder is that of the sorted list of its files with their hashes, those behind links included. `--out` inside the folder is refused.
- hep-ml: **Refused now** by `assets/table_reader.py`: a ROOT branch that was created after the first events. Its values were returned at the wrong rows (from
  row 0), without a message.
- hep-ml: **Refused now** by `train_bdt.py`, which read such folders before: a `.parquet` folder whose parts store a needed column in different types, when the
  conversion to the type of the first part can change values (the text 04 to 4, double to single precision, numbers to text). Wider types stay allowed. Write
  all parts with one type.
- hep-ml: **Changed numbers** in `apply_bdt.py`: a run that records `"single_precision": true` for its sentinels is followed in that: the declared number is missing
  also as stored in single precision, and the short form of a declared single-precision number, too. Before, such a sample was refused, or its values were used as numbers
  with a warning. Runs without the record are scored as before.
- hep-ml: `apply_bdt.py` no longer refuses new time stamps in bursts that are stored more coarsely than those of the training (milliseconds against microseconds).
  Where events come in bursts, chance hides noise in any number of names: only the warning tells. The price: 1,000 training names with noise among 100,000 new
  events of 3 rows each were refused in 36 of 40 toys before and now give a warning only; with one row for each event they are refused in 40 of 40 as before.
- hep-ml: `apply_bdt.py` warns when a field of an RNTuple was added after the first rows (the format gives zeros there).
- hep-ml: `apply_bdt.py` ends without scores also when SIGTERM or SIGINT arrives while Python closes a file. The exception was lost there, the run went on and
  wrote its output, and further signals had no effect.
- hep-ml: `inference.py` says that a calibration map of two classes is undecided also when only the test of the log-odds is.
- hep-ml: `train_bdt.py` announces a feature without values in one class only when chance does not explain it (5 or more expected), with the number of events that have
  it. A folder in `--out-dir` with the name of a result file is refused before the run instead of a traceback.
- hep-ml: `correct_inputs.py` always runs the split test; the reason `not-available` is gone.
