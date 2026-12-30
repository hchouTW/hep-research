"""What the tools of a chain hand on: the status labels of the inputs and the warnings of a calibration file (standard library).

training -> calibration.py -> apply_bdt.py or inference.py -> score_systematics.py, and write_ml_artifact.py. One module, so that every
tool reads the same file in the same way.

  Labels    Status labels are carried from inputs to outputs. --status describes the input that the user names in this call and is
            "status_label" in the output; "input_status_labels" lists the labels that the other inputs brought along (training run,
            calibration, scored samples). Nothing is removed or replaced: a result is only as good as the weakest label of the two.
            --status that is not among the labels of the inputs gives a warning.
  Warnings  calibration_warnings(path, document) for the output of calibration.py: how the map was judged (worse, biased, undecided, on its
            own fit sample), a bias of the log-odds that is left after the map, and every warning in the file.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

if (_ROOT := str(Path(__file__).resolve().parents[3])) not in sys.path:
    sys.path.insert(0, _ROOT)  # the plugin root
from core.status import DEFAULT_LABEL  # noqa: E402


# ---------------------------------------------------------------- status labels

def parse_with_label(parser, argv=None):
    """parser.parse_args for a parser with --status (core.status). named_status is the label that the user gave, None without one;
    status is as before, with the default."""
    parser.set_defaults(status=None)
    args = parser.parse_args(argv)
    args.named_status, args.status = args.status, args.status or DEFAULT_LABEL
    return args


def label_list(value) -> list[str]:
    """The labels in a field of a record: one text, a list of texts, or nothing; each once."""
    values = [value] if isinstance(value, str) else value if isinstance(value, (list, tuple)) else []
    return list(dict.fromkeys(v for v in values if isinstance(v, str) and v))


def label_conflict(labels) -> str | None:
    """Labels that the artifact contract does not allow together (contracts/validate.py, status.conflict), None when there are none."""
    simulated = [x for x in ("synthetic", "asimov") if x in labels]
    if "observed" in labels and simulated:
        return f"the status label 'observed' cannot stand beside {' and '.join(map(repr, simulated))}: no ml-artifact can carry both"
    return None


def label_warnings(named: str | None, labels: list[str], what: str) -> list[str]:
    """named: --status as given, None without it. labels: those that `what` carries."""
    found = [f"{what} carries the label 'failed'"] if "failed" in labels else []
    if named and labels and named not in labels:
        found.append(f"--status {named}, but {what} carries {', '.join(labels)}. Both are kept in the output")
    return found


# ---------------------------------------------------------------- calibration files

def numbers(*values) -> bool:
    """Finite numbers that fit a float; True and False are none."""
    try:
        return all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in values)
    except OverflowError:
        return False


JUDGED = {"biased": "the map is biased on its evaluation sample",
          "worse": "the scores are worse after the map than before it",
          "inconclusive": "the evaluation sample does not decide whether the scores are calibrated after the map"}


# [Proposal] a bias after the map is worth a warning from these sizes on; the first two are the limits of "compatible" in calibration.py
COMMON_FACTOR, BIN_FACTOR, ECE_OVER_FLOOR, SIGNIFICANT = 1.25, 2.0, 2.0, 3.0


def log_odds_after(doc: dict) -> list[tuple[str | None, dict, dict]]:
    """(class, None for two; its table of the log-odds after the map; the block with its ECE) of every class in the file."""
    tables = doc["log_odds"].get("after") if isinstance(doc.get("log_odds"), dict) else None
    if not isinstance(tables, dict):
        return []
    if not doc["calibration"].get("classes"):
        return [(None, tables, doc["metrics"] if isinstance(doc.get("metrics"), dict) else {})]
    per_class = doc["per_class"] if isinstance(doc.get("per_class"), list) else []
    ece = {r["class"]: r for r in per_class if isinstance(r, dict) and isinstance(r.get("class"), str)}
    names = [c for c in label_list(doc["calibration"]["classes"]) if isinstance(tables.get(c), dict)]
    return [(c, tables[c], ece.get(c, {})) for c in names]


def bias_left(table: dict, ece: dict) -> str | None:
    """The size of a significant bias of the log-odds after the map, None if there is none or it is too small to matter."""
    if table.get("verdict") != "biased":
        return None

    def size(row, value, error, limit):
        """(factor, text) when the bias is significant and its factor above the limit."""
        found = row.get(value), row.get(error)
        if not numbers(*found) or abs(found[0]) < max(SIGNIFICANT * found[1], math.log(limit)):
            return None
        return abs(found[0]), f"too {'high' if found[0] > 0 else 'low'} by a factor of {math.exp(min(abs(found[0]), 700)):.3g}"
    parts, offset = [], size(table, "offset", "offset_uncertainty", COMMON_FACTOR)
    if offset:
        parts.append(f"all odds {offset[1]}")
    rows = [r for r in table["bins"] if isinstance(r, dict)] if isinstance(table.get("bins"), list) else []
    bins = [(*found, r) for r in rows if (found := size(r, "bias", "uncertainty", BIN_FACTOR))]
    if bins:
        _, text, row = max(bins, key=lambda b: b[0])
        limits = [f"{word} {row[end]:.3g}" for word, end in (("from", "lo"), ("up to", "hi")) if numbers(row.get(end))]
        parts.append(f"the odds {text} for log-odds {' '.join(limits) or 'of any size'}")
    left, floor = ece.get("ece_after"), ece.get("ece_floor_after")
    if numbers(left, floor) and left > ECE_OVER_FLOOR * floor:
        parts.append(f"ECE {left:.2g}, where {floor:.2g} is expected from the number of events")
    if parts and numbers(table.get("offset"), table.get("offset_uncertainty")):
        parts.append(f"offset {table['offset']:+.3g} +- {table['offset_uncertainty']:.2g}")
    return ", ".join(parts) or None


def bias_warnings(doc: dict, texts: list[str]) -> list[str]:
    """One text with the classes whose log-odds are still biased after the map, for a file of an older calibration.py, which said it only
    when its outcome rested on the log-odds. A file with the texts needs no more."""
    if any("the calibrated log-odds are biased" in text for text in texts):
        return []
    found = [(name, bias_left(table, ece)) for name, table, ece in log_odds_after(doc)]
    said = "; ".join(size if name is None else f"class {name!r}: {size}" for name, size in found if size)
    return [f"the log-odds are still biased after the map on its evaluation sample ({said}). Its class fractions or its shapes are not "
            "those of the fit sample, or the map cannot describe the error"] if said else []


def calibration_texts(doc: dict) -> list[str]:
    """The warnings in the output of calibration.py, each once. Files of older versions may lack every one of these lists."""
    found = []
    for texts in (doc.get("warnings"), doc["calibration"].get("warnings"), doc.get("map_warnings")):
        found += [texts] if isinstance(texts, str) else [t for t in texts if isinstance(t, str)] if isinstance(texts, list) else []
    return list(dict.fromkeys(found))


def calibration_warnings(path, doc: dict) -> list[str]:
    """What a user of the map must know: how it was judged, and every warning of the file. path: put in front, None for a record
    that must not depend on the place of the file."""
    block = doc["calibration"]
    words = dict.fromkeys(w for w in (block.get("outcome"), doc.get("verdict")) if isinstance(w, str) and w in JUDGED)
    judged = [JUDGED[w] for w in words]
    if not judged and doc.get("inconclusive_tests"):  # two classes: the verdict rests on the ECE, the test of the log-odds is undecided
        judged.append(JUDGED["inconclusive"])
    check = block.get("sample_check")
    if isinstance(check, dict) and check.get("disjoint") is False:
        judged.append("the map was judged on its own fit sample, which says nothing about other events")
    texts = calibration_texts(doc)
    found = dict.fromkeys([*judged, *bias_warnings(doc, texts), *texts])
    return [text if path is None else f"{path}: {text}" for text in found]


def calibration_labels(doc: dict) -> list[str]:
    """The labels of a calibration file: its own, and those of its inputs."""
    return list(dict.fromkeys(label_list(doc.get("status_label")) + label_list(doc.get("input_status_labels"))))
