# Follow-ups of lane D1

| For | What |
| --- | --- |
| D2, JN-3 | A regression model has `output_offset` and `output_scale` in its configuration. `build_model` and `load_model` apply them; a direct `MLPClassifier(...)` would give values in units of the spread |
| O1, JN-3 | Read the mask column with `as_stored`: a mask that comes as float is refused, as I7 says |
| T8 | Lines in `SKILL.md`, the README of the skill and the capability matrix on set models, regression and resume. The decorrelation page can name `--disco-lambda` and `--parameter-columns` |
| Reference pages | A squared-error regression on a skewed target needs a large validation split: with 10,000 events the noise of the validation loss picked epochs whose mean was off by 5 to 8%, with 60,000 the error was about 1% |
