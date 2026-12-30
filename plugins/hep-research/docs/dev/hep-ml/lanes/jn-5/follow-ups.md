# Notes and follow-ups of join JN-5

**Rows of WP-H and WP-K.** Settled on 2026-12-30: lanes H and K were built after the first part of this join, and their rows are in `card.md`, History, 2026-12-30. The rows that stay not run are in `state.yaml` (`rows_not_run`).

**Where the pulse asset and the trainer of D1 meet.** The asset uses `build_model`, `fit`, `batch_loader`, `predict`, `save_checkpoint` and `domain_record`. The
command line `train_classifier.py` cannot train the asset's network (a model with mean and log sigma is no choice of `--model`), so the rows of WP-P were run
with its MLP and squared error, on tables of the same generator. "Uncertainty" and "Saturation" of WP-P need the asset's loss: they are repeated by S1.
The page says so under "Training example" since review round 1 (j1). A command line of the asset for tables, splits and weights does not exist; it would be new work.

**Limit of the rows on trees.** P5 finds a training without weights, but not one with their square root (AUC lower by 0.008 only). P5b, which finds it,
is a row for the network: no error of the direction that trees learn was derived. The weights of `train_bdt.py` are tested in lane A.

**What the join found**
- The trainer's MLP needs as many pulses at the edges as the asset: with 60,000 pulses and 25 epochs the spread in the edge bin was 0.78 sigma_F instead of 0.56 (bias met).
  The resolution inside was that of the filter. No fault of the code; the page says so in one sentence.
- All 40 printed results are repeated by four new seeds at the merged commit (`studies/page-numbers-result.json`).

**Open points of `jn5-todo.md`**

| Point | Answer |
| --- | --- |
| Tables from `numbers-for-p1.md`, comments `numbers pending`, 57% | Done in lane P1; none is left (test in `test_lane_p1.py`), repeated here by S1 |
| README, capability matrix, CHANGELOG of P2 | Not done here: marked T9, and other lanes write the same lines. Texts in `texts-for-other-files.md` |
| P2 rows W13, W21 | Already in `docs/dev/hep-ml/follow-ups.md`; for the final report |
| Page above 24 KB | 31.4 KB (33.0 before), warning only, accepted by the orchestrator |
| Help: first amplitude when the second pulse can be absent | Done: 74.2% (0.5%) and 82.3% (0.3%) within one sigma, four seeds. The seeds seen before gave 75.5% and 73.8% |
| n1 | `numbers-used.json` holds whole rows and phrases, the heads of the tables and the settings of the examples (j3); 23 more broken variants, all found |
| n2 | Rule in "The reference to beat", and "Deployment" refers to it |
| n3 | Levels 12 and 14 and the range of amplitudes are on the page |
| n4 | Sentence below the table |
| n5 | Cut: second LHCb entry, ALICE entry, structure of the pixel networks, five copies per event, the row on flagged pulses, the numbers of the sentence on 60,000 pulses, and four sentences more. The records of the sources follow |

**For others**
- The ALICE paper (arXiv:2403.17436v3) was the only published example on the page for missing subdetectors; the method text stays. Its checked phrases are in the history of `lanes/p1/sources-and-claims.json`.
- `lanes/p1/numbers-used.json` names the commit of the help text. If `waveform_regressor.py` or `numbers-for-p1.md` changes, repeat `lanes/p1/studies/check_records.py`.
