# Open points of FIX-9

| Where | What |
| --- | --- |
| `check_surrogate_domain.py` | A sample in single precision that obeys an exact relation, c = a + b, still has usual events flagged (audit B3): the tolerance of the relation is smaller than the rounding of the sample. A false alarm, and the new warning names the relation. `bdt_records.py` has a tolerance made of the rounding of each feature, which could be used here too |
| `check_surrogate_domain.py` | A feature is constant when its values differ by less than 1e-12 of its size. One number stored partly in single and partly in double precision has a larger spread (6e-8) and counts as a feature that varies |
| `check_surrogate_domain.py` | With several dropped directions the residual is one number for all of them. After the division by the spreads they have one unit, but a relation that holds to 1e-15 and one that holds to 1e-6 share a threshold |
| `check_surrogate_domain.py` | A constant below 1.2e-38 loses digits in single precision (or becomes 0), so it counts as another value there. A tolerance for it would hide real changes of a feature in such a unit |
| `check_surrogate_domain.py` | The warning for extreme training values looks for one point per feature. Several of them, such as 20 markers that were not declared, hide a feature too and are not named |
| `check_surrogate_domain.py` | The warning for records of earlier versions names a feature that is hidden. When the largest spread is 1e4 to 1e5 times that of the others, only small breaks of an exact relation are missed (about 1e-6 of the largest spread), and there is no warning |
| `adapters/cr-propagation` | It evaluates a stored domain model with its own code and gives no warning for an earlier record with dropped directions. The emulators that are pinned there have none, and their features are coordinates of a unit cube, so units play no part |
| `train_bdt.py`, regression | Metrics use the absolute weights, as before. Whether signed weights are the better choice for `mean_bias` and `response` was not decided here; the warning gives both values of the mean bias only |
| `train_bdt.py` on Parquet folders, 0.99.1 | Keys that are text in one part and numbers in another (04 and 4) were merged into one event, which puts both into one fold. No wrong score follows, so it has no ledger entry of its own; the branch refuses such a folder |
| `train_bdt.py` on ROOT files, 0.99.1 | A branch that was created after the first events ended with an error in every case tried (feature, weight, target, mass, key), so there is no ledger entry. The earlier words in the CHANGELOG said that the values stood at the wrong rows; they are corrected |
| `write_ml_artifact.py` | The new warning reads `verdict` and `run_status`. A tool that says it with another key is not covered |
