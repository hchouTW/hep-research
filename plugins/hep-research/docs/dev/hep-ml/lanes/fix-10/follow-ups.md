# Open points of FIX-10

| Where | What |
| --- | --- |
| `check_surrogate_domain.py` | A relation that is not exact but holds within less than the rounding is a whitened direction with a spread of its own. With 1e-4 spreads around it at 10,000 spreads from zero, 50% of the usual events in single precision are flagged (99.7% before). More room would hide far events in the other features |
| `check_surrogate_domain.py` | Not recognized as rounded: half precision, longer numbers with few digits in a text, and features calculated from single precision, such as the summary features of set models from float32 particles |
| `check_surrogate_domain.py` | Few values that are no short decimals (1/3), trained in single and checked in double precision, are flagged as before |
| `check_surrogate_domain.py` | A table without types (CSV, JSON): a relation between columns in single and in double precision is flagged in usual events (29% to 99% from 100 spreads off zero on, as in 0.101.0). With the types (`inference.py` on .npz, Parquet, ROOT) it is not |
| `check_surrogate_domain.py` | A table without types: when all numbers of a relation in double precision have few digits, they count as single. Runs that start and end on whole 10 minutes, in seconds since 1970: a length that is wrong by 30 to 200 s (0.03 to 0.2 of its spread) is found in 29% to 32% of the events, with the types in 100%. Starts on whole hours with lengths in whole seconds: 98.6% |
| `check_surrogate_domain.py` | A relation among whole numbers near 2^23 in a table without types: a break by one count is lost in 99% of the events, by two counts it is found |
| Other callers of `DomainModel` | No types are given for the summary features of set models. `waveform_regressor.py` gives its array, whose type counts when it is float32. The records of `train_bdt.py` have limits of their own and need none |
| `check_surrogate_domain.py` | Categories (`categorical`) are compared exactly: 0.1 in single precision is another category than 0.1 in double precision |
| `adapters/cr-propagation` | It evaluates a stored domain model with its own code and has no room for rounding, so it is stricter than the class: of the points of a training design on a 12 x 12 grid it refused up to 2.1% that the class calls inside (review 1 of FIX-10), none of a random design. The docstring says so. The repair is the room for double precision, one line; the room for single precision is not needed for coordinates of a unit cube |
| Ledger | `ledger-entries.json` holds two entries and one advisory without a number; the maintainer assigns it and signs. Severities S2 and S4 and the link to ML-DOMAIN are proposals |
