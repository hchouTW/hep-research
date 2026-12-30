- FIX-7, not run: ONNX and TMVA files against the scores of the run (row E5). onnxmltools, onnx, onnxruntime and ROOT are not installed, and the shared software folder of the site gave input/output errors.
  Stand-ins show which model the converters are given. `test_onnx_file_gives_the_scores_of_the_run` and `test_tmva_file_gives_the_scores_of_the_run` run by themselves where the packages exist.
- FIX-7, open: `train_bdt.py` does not read the labels of a table that `correct_inputs.py` wrote (its record beside the table has them). Name them with `--label` or `--status`. The same holds for tables of any origin.
- FIX-7, open (FIX7-R1-m1): `train_classifier.py --status synthetic --status observed`, or `observed` with the built-in sample, trains and then gets no artifact. `hand_over.label_conflict(status_labels(args))` before the
  training refuses it, as in `train_bdt.py`; it needs an import and a check, and FIX-8 works in that file.
- FIX-7, open: `search_hyperparameters.py` and `weak_supervision_tests.py` write the label of their own `--status`; the trainings inside them are their own and get no other.
- FIX-7, open: `score_cut` stands in no file of the run, only in the output of `train_bdt.py` (as before, said in the help).
- FIX-7, limit: a label is compared as a word. `--status preliminary` beside `synthetic` gives a warning, though both can be true; both are kept.
- FIX-7, limit: an ml-artifact of `write_ml_artifact.py` cannot have the status `observed`: the contract wants an input artifact with that label, and the writer lists files. For a run or a calibration on data the label is left out, and `notes` and stderr say that data were used.
  A way to list the data as an input would be a change of the writer.
- FIX-7, limit: `train_bdt.py --status validated-in-scope` is in the run summary now, and the contract refuses the artifact unless a passed split check and a physics downstream item are given. Before, the option was only echoed.
- FIX-7, limit: the points of `objective: asimov` are ranked at the luminosity of the validation parts. A repair would scale the yields and could change the selected model; that needs a correction of its own. The help and the page say it.
- FIX-7: the variants of `lanes/jn-3/studies/broken_variants.py` that change the calibration warnings point at `inference.py`; the functions are in `assets/hand_over.py` now. The study is a record of its commit and was not changed.
- FIX-7, open: `compare_quantized_scores.py` reports the labels of both files, but not the `calibration_warnings` of their sidecars. It compares two scores with each other and makes no statement on the map.
- FIX-7, limit: the warning about a bias after the map (T8-3-M1) also comes for good fitted maps, because the test finds the small error of the fit sample: 2 to 70 of 300 with the generator of JN-3, 47 of 200 for Platt with a rare signal
  (`fitted-map-warnings.json`, measured by the statistics reviewer; scripts and output in `<work root>/lanes/fix-7/review-1-stat`). About 1% holds only for exactly calibrated scores. The text tells the reader to judge the size. Open: a rule that takes the error of the fit sample into account.
