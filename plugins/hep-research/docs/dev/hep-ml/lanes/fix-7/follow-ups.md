- FIX-7, not run: ONNX and TMVA files against the scores of the run (row E5). onnxmltools, onnx, onnxruntime and ROOT are not installed, and the shared software folder of the site gave input/output errors.
  Stand-ins show which model the converters are given. `test_onnx_file_gives_the_scores_of_the_run` and `test_tmva_file_gives_the_scores_of_the_run` run by themselves where the packages exist.
- FIX-7, open: `train_bdt.py` does not read the labels of a table that `correct_inputs.py` wrote (its record beside the table has them). Name them with `--label` or `--status`. The same holds for tables of any origin.
- FIX-7, open: `search_hyperparameters.py` and `weak_supervision_tests.py` write the label of their own `--status`; the trainings inside them are their own and get no other.
- FIX-7, open: `score_cut` stands in no file of the run, only in the output of `train_bdt.py` (as before, said in the help).
- FIX-7, limit: a label is compared as a word. `--status preliminary` beside `synthetic` gives a warning, though both can be true; both are kept.
- FIX-7, limit: with `observed` for the calibration and `synthetic` for the training (simulation calibrated on data) the contract allows only one of them in an artifact. The label of the run stays, and a warning in the calibration block says so.
- FIX-7, limit: the points of `objective: asimov` are ranked at the luminosity of the validation parts. A repair would scale the yields and could change the selected model; that needs a correction of its own. The help and the page say it.
- FIX-7: the variants of `lanes/jn-3/studies/broken_variants.py` that change the calibration warnings point at `inference.py`; the functions are in `assets/hand_over.py` now. The study is a record of its commit and was not changed.
- FIX-7, open: `compare_quantized_scores.py` reports the labels of both files, but not the `calibration_warnings` of their sidecars. It compares two scores with each other and makes no statement on the map.
