# Open points of FIX-10

| Where | What |
| --- | --- |
| `check_surrogate_domain.py` | A relation that is not exact but holds within less than the rounding is a whitened direction with a spread of its own. With 1e-4 spreads around it at 10,000 spreads from zero, 50% of the usual events in single precision are flagged (99.7% before). More room would hide far events in the other features |
| `check_surrogate_domain.py` | Not recognized as rounded: half precision, longer numbers with few digits in a text, and features calculated from single precision, such as the summary features of set models from float32 particles |
| `check_surrogate_domain.py` | Few values that are no short decimals (1/3), trained in single and checked in double precision, are flagged as before |
| `check_surrogate_domain.py` | A number in double precision that single precision holds exactly counts as single. A time in seconds since 1970 does so in one of 128 cases; then a relation has room for about 100 s in that event |
| `check_surrogate_domain.py` | Categories (`categorical`) are compared exactly: 0.1 in single precision is another category than 0.1 in double precision |
| `adapters/cr-propagation` | It evaluates a stored domain model with its own code and has no room for rounding. Its inputs are coordinates of a unit cube in double precision; a training design on a grid could be flagged by chance |
| Ledger | `ledger-entries.json` holds two entries and one advisory without a number; the maintainer assigns it and signs. Severities S2 and S4 and the link to ML-DOMAIN are proposals |
