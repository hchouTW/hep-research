# Answers to the review of the network chain (T8, second reviewer)

| Finding | Reproduced | Answer |
| --- | --- | --- |
| M1, bf16 scores and fp32 application | Yes. 12,000 test events: 1,385 against 11,950 distinct scores, efficiency 0.5003 recorded and 0.4978 found; no word on precision | Trainer scores in fp32, `inference.py` uses the recorded precision and warns of another one. Own toy with 400,000 events per class: signal efficiency lower by 1.37% (at 0.05) to 0.01% (at 0.9) of its value; the reviewer found 1.6% to 0.6% between 0.05 and 0.5 |
| m1, options that no page names | Yes | One sentence each on the topic pages, half a line in `SKILL.md` |
| m2, ids of external scores compared as text | Yes. 12 of 15 manifests in the new test | `canonical_key` for ids and folds, with the case rule of the manifest |
| m3, lists and padded arrays | Yes | Lists after masked arrays: same scores. Arrays after lists, and arrays without the mask of the training: exit 2. Unused mask columns: warning, in training too |
| m4, m5 | Not looked at | Unit FIX-7 |

# Answers to the reviews of the statistics tools and of the closing texts

| Finding | Reproduced | Answer |
| --- | --- | --- |
| T8-3-m2, undeclared weights in `domain_shift_report.py` | Yes, by the new test on the code before | `notes`, also in the block for the `ml-artifact`, and an entry in `defaults_used`. Verdict and numbers unchanged |
| T8-3-m3, the same in `weak_supervision_tests.py` | Yes | The same note for `--background` and `--signal`. Tables that a generator writes are not looked at |
| T8-3-m4, `critical_auc` missing in the block | Yes | `classifier_critical_auc` in `result`. The schema has `result` as a free object, and `interfaces.md` does not describe this block, so neither changes |
| T8-4-1, how a block gets into the `ml-artifact` | Yes. The test follows the steps of the page: refused without a calibration record, written with it | One sentence on three pages; on `sbi-training.md` also the calibration record for a posterior |
| T8-4-2, routing part 14 bytes too long | Yes | One row shorter by 18 bytes |
| T8-4-3, T8-4-4 | Not looked at | The coordinator |
