# Open points of FIX-9

| Where | What |
| --- | --- |
| `check_surrogate_domain.py` | A sample in single precision that obeys an exact relation, c = a + b, still has usual events flagged (audit B3): the tolerance of the relation is smaller than the rounding of the sample. A false alarm, and the new warning names the relation. `bdt_records.py` has a tolerance made of the rounding of each feature, which could be used here too |
| `check_surrogate_domain.py` | A feature is constant when its spread is below 1e-9 of its size. One number stored partly in single and partly in double precision has a larger spread (6e-8) and counts as a feature that varies |
| `check_surrogate_domain.py` | With several dropped directions the residual is one number for all of them. After the division by the spreads they have one unit, but a relation that holds to 1e-15 and one that holds to 1e-6 share a threshold |
| `adapters/cr-propagation` | It evaluates a stored domain model with its own code and gives no warning for an earlier record with dropped directions. The emulators that are pinned there have none, and their features are coordinates of a unit cube, so units play no part |
| `train_bdt.py`, regression | Metrics use the absolute weights, as before. Whether signed weights are the better choice for `mean_bias` and `response` was not decided here; the warning gives both values of the mean bias only |
| `train_bdt.py` on Parquet folders, 0.99.1 | Keys that are text in one part and numbers in another (04 and 4) were merged into one event, which puts both into one fold. No wrong score follows, so it has no ledger entry of its own; the branch refuses such a folder |
| `train_bdt.py` on ROOT files, 0.99.1 | A branch that was created after the first events ended with an error in every case tried (feature, weight, target, mass, key), so there is no ledger entry. The earlier words in the CHANGELOG said that the values stood at the wrong rows; they are corrected |
| `write_ml_artifact.py` | The new warning reads `verdict` and `run_status`. A tool that says it with another key is not covered |
