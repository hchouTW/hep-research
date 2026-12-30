# FIX-7: words for files that this unit does not write

## `interfaces.md`, version line
Additions of FIX-7, all optional: labels and calibration warnings in the sidecar (I3), who writes `status` (I2).

## I2, `run_summary.json` of `train_bdt.py`
| `status` | list of strings | As before; now `--label` and, when it is given, `--status`. Missing without both |

## I2, checkpoint of `train_classifier.py`
| `metadata.status` | list of strings | The labels of the run summary. Older checkpoints: `config.status` |

## I3, sidecar of a scored sample
| `calibration_warnings` | list of strings | Optional, only with a `calibration`. What the file of `calibration.py` says about its map: how it was judged, and every warning; without the path of the file. An empty list means that there was nothing to say. Missing in older files: a reader says that it does not know |
| `input_status_labels` | list of strings | Optional. Labels of the training run and of the calibration. `status_label` stays the label of the sample. A consumer carries both |

`calibration_warnings` is not part of what samples of one set must share; `calibration` is, as before.

## Output of `calibration.py`
| `input_status_labels` | list of strings | Only with `--run-summary`: the labels of the training run |

| `bias_warnings` | list of strings | The size of every bias of the log-odds after the map; also in `warnings` and `calibration.warnings` |

## Section 3 of the task file, configuration of `score_systematics.py`
| `working_point_column` | text or null | The column that `working_point` cuts on. Null: the raw score that belongs to `score_column` |

## Rule for a further tool
`--status` through `hand_over.parse_with_label`; a warning through `label_warnings`; the text of a calibration file through `calibration_warnings`.
