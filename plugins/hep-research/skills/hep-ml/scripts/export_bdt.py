#!/usr/bin/env python3
"""Export a trained xgboost BDT (a train_bdt.py fold model) for deployment: JSON or UBJSON through save_model, ONNX, or
a ROOT file for TMVA RBDT inference (ML3 extensions).

Formats:
  json, ubj  xgboost's own formats (Booster.load_model then save_model); no pickle is read or written.
  onnx       onnxmltools.convert_xgboost (optional: onnxmltools and onnx, which the plugin does not install); needs
             --n-features for the input shape.
  tmva       ROOT.TMVA.Experimental.SaveXGBoost (optional: PyROOT with TMVA and xgboost in the same interpreter; ROOT
             6.x writes a file that TMVA's RBDT reads); needs --n-features. The model is re-read as an XGBClassifier.
Rounds. A model trained with early stopping also holds the rounds after the best one. train_bdt.py and apply_bdt.py do not use them,
  and other programs would, so they are left out: the export holds the rounds up to best_iteration, which XGBoost stores in the
  model file. This holds for any model file, also one that train_bdt.py did not write. A file without best_iteration is exported
  whole, and so is a linear model (gblinear), which has no rounds to leave out. "rounds" gives exported, in_file and basis (the reason);
  stderr says when rounds were left out. The source file still holds all of them.
A missing optional package gives status missing-dependency (exit 3) with the install command; nothing is written.
The output records the sha256 of the written file, to pass on as model_hash.
Usage: export_bdt.py MODEL.json|MODEL.ubj --to json|ubj|onnx|tmva --out PATH [--n-features N] [--key-name NAME]
       [--status LABEL]
Labels. When the run_summary.json beside the model is that of its run (the hash of the models fits), "input_status_labels" has the
  status labels of the run, otherwise it is null. A --status that is not among them gives a warning on stderr and in "warnings".
Output JSON: status (ok, rejected, missing-dependency), status_label, inputs, defaults_used, out, sha256, format, rounds,
  input_status_labels, warnings.
Exit codes: 0 written; 2 bad input (unreadable model, a best_iteration that does not fit it, missing --n-features); 3 a missing optional package.
"""
from __future__ import annotations
if __name__ == "__main__":  # hep-research interpreter guard (tests/tools/test_python_compat.py)
    import sys as _sys
    from pathlib import Path as _Path
    _sys.dont_write_bytecode = True
    _root = str(_Path(__file__).resolve().parents[3])
    if _root not in _sys.path:
        _sys.path.insert(0, _root)
    try:
        from core.interpreter_guard import guard as _guard
    except ImportError:  # copied outside the plugin
        pass
    else:
        _guard()

import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # importing plugin packages leaves no __pycache__ (F-10)
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # the plugin root
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "assets"))
from core.status import add_status_argument, exit_code  # noqa: E402
import hand_over  # noqa: E402

INSTALL = {"xgboost": "pip install 'xgboost>=3.4,<4'  (optional extra `bdt`)",
           "onnx": "pip install onnxmltools onnx  (not part of the plugin's extras; check their licenses first)",
           "tmva": "ROOT with TMVA, in an interpreter that also has xgboost (conda-forge root, LCG or "
                   "`pip install root`; see skills/hep-computing/references/root-usage-patterns.md)"}


class Stop(Exception):
    def __init__(self, status, **fields):
        super().__init__(status)
        self.status, self.fields = status, fields


def _need(name):
    try:
        return __import__(name)
    except ImportError as exc:
        raise Stop("missing-dependency", error=f"{name} is not installed ({exc})",
                   install=INSTALL["tmva" if name == "ROOT" else ("onnx" if name.startswith("onnx") else name)]) from exc


def used_rounds(booster) -> dict:
    """How many boosting rounds a prediction with this model uses: those up to the best one of early stopping, as the scikit-learn
    interface of XGBoost and train_bdt.py take them."""
    total = booster.num_boosted_rounds()
    try:
        best = booster.attr("best_iteration")
    except AssertionError:  # xgboost does not expect an empty text
        best = ""
    if best is None:
        return {"exported": total, "in_file": total, "basis": "the model file names no best_iteration: all rounds"}
    if json.loads(booster.save_config())["learner"]["gradient_booster"]["name"] == "gblinear":
        return {"exported": total, "in_file": total, "basis": "a linear model has no rounds to leave out: exported whole"}
    if not (best.isdecimal() and int(best) < total):
        raise Stop("rejected", error=f"the model file names best_iteration {best!r} and holds {total} rounds")
    return {"exported": int(best) + 1, "in_file": total, "basis": "best_iteration of the model file (early stopping)"}


def labels_of_the_run(model: Path) -> list[str] | None:
    """The status labels in the run summary beside the model file, None when there is none or it belongs to other files."""
    try:
        summary = json.loads((model.parent / "run_summary.json").read_text(encoding="utf-8"))
        names = [Path(p).name for p in summary["models"]]
        content = b"".join((model.parent / name).read_bytes() for name in names)
        if model.name in names and summary["model_hash"] == "sha256:" + hashlib.sha256(content).hexdigest():
            return hand_over.label_list(summary.get("status"))
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def export(args) -> dict:
    src = Path(args.model)
    if not src.is_file():
        raise Stop("rejected", error=f"{src} not found")
    if args.to in ("onnx", "tmva") and not args.n_features:
        raise Stop("rejected", error=f"--to {args.to} needs --n-features (the model's input dimension)")
    if args.to == "onnx":
        onnxmltools = _need("onnxmltools")
        _need("onnx")
    if args.to == "tmva":
        ROOT = _need("ROOT")
    xgb = _need("xgboost")
    booster = xgb.Booster()
    try:
        booster.load_model(str(src))
    except Exception as exc:  # xgboost raises XGBoostError for an unreadable file
        raise Stop("rejected", error=f"{src} is not an xgboost model: {exc}") from exc
    rounds = used_rounds(booster)
    shortened = rounds["exported"] < rounds["in_file"]
    if shortened:
        booster = booster[:rounds["exported"]]  # without the attribute best_iteration: all its rounds count
    out = Path(args.out)
    if args.to in ("json", "ubj"):
        if out.suffix.lstrip(".") != args.to:
            raise Stop("rejected", error=f"--out must end in .{args.to} (xgboost picks the format from the suffix)")
        booster.save_model(str(out))
    elif args.to == "onnx":
        from onnxmltools.convert.common.data_types import FloatTensorType
        model = onnxmltools.convert_xgboost(booster, initial_types=[("input", FloatTensorType([None, args.n_features]))])
        out.write_bytes(model.SerializeToString())
    else:
        clf = xgb.XGBClassifier()
        clf.load_model(booster.save_raw("json") if shortened else str(src))
        ROOT.TMVA.Experimental.SaveXGBoost(clf, args.key_name, str(out), num_inputs=args.n_features)
    if shortened:
        print(f"exported {rounds['exported']} of {rounds['in_file']} rounds: those up to the best round of early stopping, which the "
              "scores of the training run use", file=sys.stderr)
    labels = labels_of_the_run(src)
    warnings = hand_over.label_warnings(getattr(args, "named_status", None), labels or [], "the training run")
    for text in warnings:
        print(f"warning: {text}", file=sys.stderr)
    return {"out": str(out), "format": args.to, "rounds": rounds, "input_status_labels": labels, "warnings": warnings,
            "sha256": hashlib.sha256(out.read_bytes()).hexdigest(),
            "source": {"path": str(src), "sha256": hashlib.sha256(src.read_bytes()).hexdigest()},
            "xgboost": xgb.__version__}


class JsonArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        print(json.dumps({"status": "rejected", "error": message}, indent=1))
        self.print_usage(sys.stderr)
        self.exit(2, f"{self.prog}: error: {message}\n")


def main(argv=None) -> int:
    ap = JsonArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("model", help="an xgboost model saved with save_model (.json or .ubj)")
    ap.add_argument("--to", required=True, choices=("json", "ubj", "onnx", "tmva"))
    ap.add_argument("--out", required=True)
    ap.add_argument("--n-features", type=int)
    ap.add_argument("--key-name", default="bdt", help="object name in the ROOT file (tmva; default bdt)")
    add_status_argument(ap)
    args = hand_over.parse_with_label(ap, argv)
    given = {t.split("=")[0] for t in (sys.argv[1:] if argv is None else argv) if t.startswith("--")}
    head = {"status_label": args.status, "inputs": {k: v for k, v in vars(args).items() if k not in ("status", "named_status")},
            "defaults_used": [k for k in ("key_name", "status") if f"--{k.replace('_', '-')}" not in given]}
    try:
        out = export(args)
    except Stop as stop:
        print(json.dumps({"status": stop.status, **head, **stop.fields}, indent=1))
        return exit_code(stop.status)
    except OSError as exc:
        print(json.dumps({"status": "rejected", **head, "error": str(exc)}, indent=1))
        return exit_code("rejected")
    print(json.dumps({"status": "ok", **head, **out}, indent=1))
    return exit_code("ok")


if __name__ == "__main__":
    sys.exit(main())
