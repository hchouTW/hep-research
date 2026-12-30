# Open points of FIX-8

| Where | What |
| --- | --- |
| `export_bdt.py` (done by FIX-7, `e4c1a01b5`, SFA-2026-215, 142 before the merge of main) | The exports hold the rounds up to the best one now; the text below is the state before. With `early_stopping_rounds` the saved XGBoost model holds the trees after the best round too. `train_bdt.py` and `apply_bdt.py` use only the first `rounds_per_fold`, a program that reads the file uses all. Toy with 20 waiting rounds: 10 of 30 and 16 of 36 trees, scores differ by up to 0.42. Seen with XGBoost on `model_fold*.json`; the exports to TMVA and ONNX were read, not run (ROOT and ONNX were not installed). Proposal: export the model cut to the recorded rounds, as a science correction of its own |
| `inference.py` | The checkpoint does not name the device and the PyTorch version of the training, so a change of either gives no message. In fp32 this moves scores in the last digits only |
| `fp16` | Needs CUDA. No run was made: the rule is tested with a checkpoint that names fp16, on the CPU |
| `interfaces.md` | [elsewhere.md](elsewhere.md) |
| `train_classifier.py`, `inference.py` | Without NumPy they end with a traceback and exit 1 instead of `missing-dependency` and exit 3: `import numpy` stands at module level. Existed before, not changed by this unit (found by the G8 check at e01b1d524, same at 282948e8e). NumPy is a requirement of both assets |
