"""BDT trainer, part 6: the output folder, scores.csv, the model files, run_summary.json and the output.

How the parts work together: bdt_inputs.py.
"""
from __future__ import annotations

import csv
import hashlib
import json
import sys
from pathlib import Path

_ASSETS = Path(__file__).resolve().parent
if str(_ASSETS) not in sys.path:
    sys.path.insert(0, str(_ASSETS))
from bdt_folds import folds_record  # noqa: E402
from bdt_inputs import InputError  # noqa: E402
from bdt_weights import weights_record  # noqa: E402

DEFAULTS: dict = {}
RESULT_FILES = ("scores.csv", "model_fold*")  # patterns of the files that only a finished training writes


def check_config(cfg: dict) -> None:
    """Checks of new keys go here."""


def needed_columns(cfg: dict) -> list[str]:
    return []


def leftover_files(out_dir: Path) -> list[str]:
    """Result files of an earlier run in the output folder."""
    return sorted(p.name for pattern in RESULT_FILES for p in out_dir.glob(pattern))


def with_additions(record: dict, additions: dict) -> dict:
    """The record with the fields that modules added; a field that is already there is never replaced."""
    if twice := sorted(set(record) & set(additions)):
        raise RuntimeError(f"added fields {twice} exist already")
    return {**record, **additions}


# ---------------------------------------------------------------- stages

def open_output(args, state: dict) -> None:
    out_dir = Path(args.out_dir)
    try:
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "run_summary.json").unlink(missing_ok=True)  # it would name files of an earlier run
    except OSError as exc:
        raise InputError(f"cannot create {out_dir}: {exc}") from exc
    state["out_dir"] = out_dir


def write_scores(args, state: dict) -> None:
    reg = state["regression"]
    columns = [state["ids"], *(state[name].tolist() for name in ("fold", "y", "w", "score"))]  # Python numbers: faster to write
    with open(state["out_dir"] / "scores.csv", "w", newline="", encoding="utf-8") as fh:
        wr = csv.writer(fh)
        wr.writerow(["id", "fold", "label", "weight", "prediction" if reg else "score"])
        for row_id, fold, label, weight, score in zip(*columns):
            wr.writerow([row_id, fold, repr(label) if reg else int(label), repr(weight), repr(score)])


def save_models(args, state: dict) -> None:
    """Saves the fold models; model_hash covers the files, or the trees when the backend has no file format."""
    backend = state["backend"]
    h = hashlib.sha256()
    model_files = []
    for k, m in enumerate(state["models"]):
        path = backend.save(m, state["out_dir"] / f"model_fold{k}")
        if path is not None:
            h.update(path.read_bytes())
            model_files.append(str(path.resolve()))
        else:
            h.update(backend.tree_hash(m))
    state.update(model_hash="sha256:" + h.hexdigest(), model_files=model_files)


def write_summary(args, state: dict) -> None:
    np, cfg, x, reg, out_dir = (state[name] for name in ("np", "cfg", "x", "regression", "out_dir"))
    finite = np.isfinite(x)
    domain = {f: [float(np.min(x[finite[:, j], j])), float(np.max(x[finite[:, j], j]))]
              for j, f in enumerate(cfg["features"]) if finite[:, j].any()}
    status_labels = list(dict.fromkeys(args.label or []))
    summary = {
        **({"status": status_labels} if status_labels else {}),
        "task": cfg["task"], "features": cfg["features"], "units": cfg["units"] or {},
        "labels": [cfg["label"]] if reg else ["background", "signal"],
        **({"output_semantics": "regression-value", "regression_validation": state["regression_validation"]} if reg else {}),
        "grouping_key": state["grouping_key"],
        "split_manifest": str(state["split_manifest"].resolve()), "split_manifest_sha256": state["split_manifest_sha256"],
        "split_check": {"tool": "check_split_integrity.py", "result": "pass", "report": str(state["split_report"].resolve())},
        "training_domain": domain,
        "preprocessing": ([{"step": "missing-value sentinels to NaN", "features": cfg["missing_values"]}]
                          if cfg["missing_values"] else []),
        "weights": weights_record(args, state),
        "model_hash": state["model_hash"], "models": state["model_files"],
        "environment": state["environment"],
        "metrics": {"val": {"objective": cfg["objective"], "grid": [{"hyperparameters": g, "mean_objective": o}
                                                                    for g, o in zip(state["grid"], state["objective"])]},
                    "test": state["test_metrics"]},
        "scores": {"test": str((out_dir / "scores.csv").resolve())},
        "folds": folds_record(state),
    }
    state["summary"] = with_additions(summary, state["summary_additions"])
    (out_dir / "run_summary.json").write_text(json.dumps(state["summary"], indent=1, allow_nan=False), encoding="utf-8")


def run_result(args, state: dict) -> dict:
    """The fields of the output on stdout."""
    cfg, backend, best = state["cfg"], state["backend"], state["selected"]
    result = {"backend": f"{backend.name} {backend.version()}",
              "folds": state["summary"]["folds"],
              "hyperparameters": {"selected": state["grid"][best], "selected_on": "validation folds",
                                  "objective": cfg["objective"], "mean_objective": state["objective"][best],
                                  "grid_size": len(state["grid"])},
              "rounds_per_fold": [m["rounds"] for m in state["models"]],
              "metrics": {"test": state["test_metrics"]}, "working_points": state["working_points"],
              "overtraining": state["overtraining"],
              "importance": state["importance"], "weights": state["weights"], "model_hash": state["model_hash"],
              "warnings": state["warnings"],
              **({"mass_sculpting": state["mass_sculpting"]} if state["mass_sculpting"] else {}),
              "run_summary": str((state["out_dir"] / "run_summary.json").resolve())}
    return with_additions(result, state["result_additions"])
