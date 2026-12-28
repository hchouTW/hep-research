#!/usr/bin/env python3
"""PyTorch classifier training template for physics events: grouped splits, event weights, held-out test.

Data, two ways:
  --data events.csv --split-manifest splits.json
      Real data. The CSV has an id column, feature columns, a label column (integer class index, or a name from
      --label-names) and optionally a weight column. The manifest is the JSON that check_split_integrity.py reads
      ({"train": [ids], "val": [ids], "test": [ids], "groups": {id: group}}); rows are matched by id.
  (no --data)
      Synthetic events in groups of --synthetic-group-size that share a latent offset (like events from one run
      block or one generator job), split by group, never by row. The generated manifest is written to the output
      directory and checked like a real one, so the script runs immediately.

Before any model is built, scripts/check_split_integrity.py --strict runs on the manifest; training is refused
(exit 1) unless it passes. --allow-unchecked-split overrides that, and the summary then records "fail" or "not-run".

Event weights: evaluation weights are the signed input weights; training weights are derived from them
(--negative-weights, --class-balancing) and recorded separately in the checkpoint. The loss is
hep_losses.weighted_bce for two classes, a signed-weight cross-entropy otherwise; batches whose per-class net
weight is not positive are counted (training_log.json). Model selection uses the validation split only; working
points (thresholds at fixed signal efficiency) are fixed on validation and applied unchanged to the test split,
which is evaluated once, after selection.

Outputs in --output-dir: config.json, split_manifest.json (synthetic only), split_check.json, best.pt, last.pt,
training_log.json, val_scores.csv (calibration fit sample), test_scores.csv, run_summary.json. Checkpoints hold
plain types only and load with torch.load(..., weights_only=True).
--config config.yaml supplies defaults; flags given on the command line override it.
Exit codes: 0 done, 1 split check did not pass (training refused), 2 usage or input error, 3 PyTorch not available.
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
import csv
import hashlib
import json
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
CONFIG_RENAMES = {"learning_rate": "lr"}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", help="YAML file with defaults (sections data/model/training are flattened)")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--device", default="auto")
    data = parser.add_argument_group("data")
    data.add_argument("--data", help="CSV of events (requires --split-manifest)")
    data.add_argument("--split-manifest", help="JSON split manifest (check_split_integrity.py format)")
    data.add_argument("--allow-unchecked-split", action="store_true",
                      help="train even if the split check fails or cannot run (recorded in run_summary.json)")
    data.add_argument("--id-col", default="id")
    data.add_argument("--label-col", default="label")
    data.add_argument("--weight-col", help="per-event weight column (signed weights allowed)")
    data.add_argument("--features", help="comma-separated feature columns (default: every other column)")
    data.add_argument("--label-names", help="comma-separated class names, in class-index order")
    data.add_argument("--units", help="JSON file mapping feature name -> unit")
    data.add_argument("--grouping-key", help="what the manifest groups are (run/lumi block, generator job, ...)")
    data.add_argument("--status", action="append",
                      choices=("synthetic", "asimov", "observed", "preliminary", "unvalidated", "user-supplied"),
                      help="status label of the input data, written to run_summary.json (repeatable); the synthetic "
                      "path always records 'synthetic'")
    synth = parser.add_argument_group("synthetic data (used without --data)")
    synth.add_argument("--train-size", type=int, default=8000)
    synth.add_argument("--val-size", type=int, default=2000)
    synth.add_argument("--test-size", type=int, default=2000)
    synth.add_argument("--input-dim", type=int, default=32)
    synth.add_argument("--num-classes", type=int, default=2)
    synth.add_argument("--synthetic-group-size", type=int, default=8)
    synth.add_argument("--synthetic-negative-fraction", type=float, default=0.0,
                       help="fraction of synthetic events with negative weight (like NLO generators)")
    model = parser.add_argument_group("model")
    model.add_argument("--hidden-dim", type=int, default=128)
    model.add_argument("--dropout", type=float, default=0.2)
    train = parser.add_argument_group("training")
    train.add_argument("--batch-size", type=int, default=128)
    train.add_argument("--num-workers", type=int, default=2)
    train.add_argument("--epochs", type=int, default=10)
    train.add_argument("--lr", type=float, default=1e-3)
    train.add_argument("--weight-decay", type=float, default=1e-4)
    train.add_argument("--grad-clip", type=float, default=1.0)
    train.add_argument("--precision", choices=("fp32", "bf16", "fp16"), default="fp32",
                       help="bf16 autocast on CPU or CUDA; fp16 (with a gradient scaler) on CUDA only")
    train.add_argument("--negative-weights", choices=("signed", "abs", "resample"), default="signed",
                       help="training treatment of negative weights; evaluation always keeps them signed. signed: "
                       "keep them (large batches); abs: train on |w| (biased where negative weights cluster; the bias "
                       "warning is recorded); resample: cell resampling per class in the standardized inputs "
                       "(Andersen & Maier, arXiv:2109.07851). Dropping them is not offered: it biases the result.")
    train.add_argument("--resample-max-cell", type=int, default=200,
                       help="largest cell for --negative-weights resample (default 200 events)")
    train.add_argument("--class-balancing", choices=("none", "equal-sum"), default="none",
                       help="equal-sum: rescale training weights so every class has the same sum of weights")
    train.add_argument("--working-points", type=float, nargs="+", default=[0.3, 0.5, 0.7],
                       help="signal efficiencies for the working points (two-class only)")
    train.add_argument("--ood-quantile", type=float, default=0.999,
                       help="target in-distribution acceptance of the training-domain model (thresholds calibrated on "
                       "held-out training rows; scripts/check_surrogate_domain.py)")
    train.add_argument("--output-dir", default="runs/example")
    return parser


def config_defaults(path: str, parser: argparse.ArgumentParser) -> dict:
    """Flatten a config YAML into argparse defaults; unknown keys are an error, not silently ignored."""
    try:
        import yaml
    except ModuleNotFoundError as exc:
        raise ValueError(f"--config needs PyYAML ({exc})") from exc
    with open(path, encoding="utf-8") as handle:
        raw = yaml.safe_load(handle) or {}
    flat = {}
    for key, value in raw.items():
        if isinstance(value, dict):
            flat.update(value)
        else:
            flat[key] = value
    model_type = flat.pop("type", "mlp")
    if model_type != "mlp":
        raise ValueError(f"config model.type {model_type!r}: this template trains an MLP only")
    dests = {action.dest for action in parser._actions} - {"help", "config"}
    out = {}
    for key, value in flat.items():
        dest = CONFIG_RENAMES.get(key, key).replace("-", "_")
        if dest not in dests:
            raise ValueError(f"unknown config key {key!r} in {path}")
        if dest in ("features", "label_names") and isinstance(value, list):
            value = ",".join(map(str, value))
        out[dest] = value
    return out


def parse_args(argv=None) -> argparse.Namespace:
    parser = build_parser()
    pre, _ = parser.parse_known_args(argv)
    if pre.config:
        try:
            parser.set_defaults(**config_defaults(pre.config, parser))
        except (OSError, ValueError) as exc:
            parser.error(str(exc))
    return parser.parse_args(argv)


if __name__ == "__main__":
    parse_args()  # --help and usage errors work without PyTorch

try:
    import torch
except ModuleNotFoundError as _exc:
    if __name__ != "__main__":
        raise
    print(f"{Path(__file__).name}: torch not available ({_exc}); check the environment with "
          "scripts/check_pytorch_env.py", file=sys.stderr)
    sys.exit(3)

sys.path.insert(0, str(HERE))
from models import state_dict_hash  # noqa: E402
from training_data import (TREATMENT, InputError, apply_preprocessing, assign_splits, canonical_key,  # noqa: E402
                           domain_record, fit_standardization, make_synthetic, read_events, run_split_check,
                           training_weights)
from training_loop import (FitError, FitSettings, batch_loader, classification_loss, evaluate, fit,  # noqa: E402
                           get_device, predict, save_checkpoint, seed_everything, weighted_loss_np,
                           working_points_test, working_points_val)
from training_models import build_model  # noqa: E402


def weights_hash(path: Path) -> str:
    """sha256 over the model weights only (parameter names, dtypes, shapes and bytes, in name order): the hash names
    the model, not the file, so it does not change with paths, optimizer state or the epoch counter."""
    return state_dict_hash(torch.load(path, map_location="cpu", weights_only=True)["model_state_dict"])

def write_scores(path: Path, ids, y, w, scores, labels) -> None:
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        score_cols = ["score"] if scores.ndim == 1 else [f"score_{name}" for name in labels]
        writer.writerow(["id", "label", "weight", *score_cols])
        for i in range(len(ids)):
            row_scores = [scores[i]] if scores.ndim == 1 else list(scores[i])
            writer.writerow([ids[i], int(y[i]), repr(float(w[i])), *(repr(float(s)) for s in row_scores)])


def _names(text: str | None) -> list[str] | None:
    return text.split(",") if text else None


def run(args) -> int:
    seeds = seed_everything(args.seed)
    device = get_device(args.device)
    if args.precision == "fp16" and device.type != "cuda":
        raise InputError("--precision fp16 needs a CUDA device; use bf16 on CPU")
    if args.data and not args.split_manifest:
        raise InputError("--data needs --split-manifest (a grouped split; see scripts/make_grouped_splits.py)")
    if args.split_manifest and not args.data:
        raise InputError("--split-manifest needs --data (the synthetic path writes its own manifest)")
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "config.json").write_text(json.dumps(vars(args), indent=2))

    if args.data:
        data = read_events(args.data, args.split_manifest, id_column=args.id_col, label_column=args.label_col,
                           weight_column=args.weight_col, features=_names(args.features),
                           label_names=_names(args.label_names), units_file=args.units, grouping_key=args.grouping_key)
    else:
        data = make_synthetic(output_dir, sizes=(args.train_size, args.val_size, args.test_size),
                              n_features=args.input_dim, n_classes=args.num_classes,
                              group_size=args.synthetic_group_size,
                              negative_fraction=args.synthetic_negative_fraction, seed=args.seed)
    split_check = run_split_check(data["manifest"], output_dir)
    # F-08: the manifest's bytes as trained on; inference.py --split-manifest compares a manifest with it
    manifest_sha256 = "sha256:" + hashlib.sha256(Path(data["manifest"]).read_bytes()).hexdigest()
    if split_check["result"] != "pass":
        message = f"split check {split_check['result']}: {split_check['detail']}"
        if not args.allow_unchecked_split:
            print(f"refusing to train: {message} (report: {split_check['report']}); fix the split, or pass "
                  "--allow-unchecked-split to override (recorded in run_summary.json)", file=sys.stderr)
            return 1
        print(f"WARNING: training on an unchecked split ({message})", file=sys.stderr)
    idx = assign_splits(data)
    if idx["unassigned"]:
        print(f"note: {idx['unassigned']} event(s) are in no split and are not used", file=sys.stderr)

    x, y, w, labels, features = data["x"], data["y"], data["w"], data["labels"], data["features"]
    n_classes = len(labels)
    tr, va, te = idx["train"], idx["val"], idx["test"]
    keep, w_train_all, train_weight_record = training_weights(
        y[tr], w[tr], n_classes, negative_weights=args.negative_weights, class_balancing=args.class_balancing, x=x[tr],
        resample_max_cell=args.resample_max_cell)
    tr_fit = tr[keep]
    preprocessing = [fit_standardization(x[tr], features)]
    groups_train = [idx["groups"].get(canonical_key(data["ids"][i])) for i in tr]
    domain = domain_record(x[tr], groups_train, args.ood_quantile, args.seed)
    z = apply_preprocessing(x, preprocessing, features)

    eval_has_negative = bool((w < 0).any())
    unit_eval = bool(np.all(w == 1.0))
    weights_summary = {
        "source": data["weight_source"],
        "negative_weight_treatment": ("none-present" if not eval_has_negative else TREATMENT[args.negative_weights]),
        "class_balancing": args.class_balancing,
        "used_in": ([] if unit_eval and args.class_balancing == "none" else ["loss"]) + ([] if unit_eval else ["metrics"]),
    }
    weights_metadata = {"training": {"source": data["weight_source"], **train_weight_record},
                        "evaluation": {"source": data["weight_source"], "treatment": "signed, unmodified",
                                       "n_negative": int((w < 0).sum())}}
    weights_summary.update(weights_metadata)  # training and evaluation weights recorded separately (contracts 2.8.0)

    out_dim = 1 if n_classes == 2 else n_classes
    model_config = {"type": "MLPClassifier", "input_dim": len(features), "hidden_dim": args.hidden_dim,
                    "num_classes": out_dim, "dropout": args.dropout}
    metadata = {"task": "classification", "features": features, "units": data["units"], "labels": labels,
                "model": model_config, "preprocessing": preprocessing, "training_domain": domain,
                "weights": weights_metadata, "seeds": seeds, "precision": args.precision,
                "grouping_key": data["grouping_key"], "split_manifest": str(Path(data["manifest"]).resolve()),
                "split_manifest_sha256": manifest_sha256}

    batches = batch_loader(z[tr_fit], y[tr_fit], w_train_all[keep], batch_size=args.batch_size, seed=args.seed,
                           num_workers=args.num_workers, pin_memory=device.type == "cuda")
    model = build_model(model_config)

    def scores_of(rows):
        return predict(model, z[rows], device=device, precision=args.precision)

    def after_epoch(state, improved):
        last = state["history"][-1]
        print(f"epoch={state['epoch'] + 1:03d}/{args.epochs:03d} train_loss={last['train']['loss_weighted']:.4f} "
              f"val_loss={last['val_loss_weighted']:.4f} "
              f"nonpositive_net_weight_batches={last['train']['nonpositive_net_weight_batches']}")
        save_checkpoint(output_dir / "last.pt", state, metadata, vars(args))
        if improved:
            save_checkpoint(output_dir / "best.pt", state, metadata, vars(args))

    settings = FitSettings(epochs=args.epochs, learning_rate=args.lr, weight_decay=args.weight_decay,
                           grad_clip=args.grad_clip, precision=args.precision, device=device, n_classes=n_classes,
                           keep_best=False)  # the best model is read back from best.pt
    try:
        state = fit(model, batches, lambda _: weighted_loss_np(scores_of(va), y[va], w[va]), classification_loss,
                    settings, after_epoch)
    except FitError as exc:
        raise InputError(str(exc)) from None
    best, history = state["best"], state["history"]
    bad = sum(h["train"]["nonpositive_net_weight_batches"] for h in history)
    if bad:
        print(f"WARNING: {bad} training batch(es) had a class with non-positive net weight; consider larger batches "
              "or a resampling treatment (see the hep-ml guidance on negative weights)", file=sys.stderr)
    (output_dir / "training_log.json").write_text(json.dumps(
        {"epochs": history, "nonpositive_net_weight_batches": bad, "best": best,
         "unassigned_events": idx["unassigned"]}, indent=2))

    # selection is finished: reload the best model, fix working points on val, evaluate test once
    best_path = output_dir / "best.pt"
    model.load_state_dict(torch.load(best_path, map_location=device, weights_only=True)["model_state_dict"])
    val_scores, test_scores = scores_of(va), scores_of(te)
    metrics = {"val": evaluate(val_scores, y[va], w[va], labels), "test": evaluate(test_scores, y[te], w[te], labels)}
    metrics["val"]["selection"] = dict(best)
    if n_classes == 2:
        metrics["val"]["working_points"] = working_points_val(val_scores, y[va], w[va], args.working_points)
        metrics["test"]["working_points"] = working_points_test(test_scores, y[te], w[te],
                                                                metrics["val"]["working_points"])
    scores_path, val_scores_path = output_dir / "test_scores.csv", output_dir / "val_scores.csv"
    write_scores(scores_path, [data["ids"][i] for i in te], y[te], w[te], test_scores, labels)
    write_scores(val_scores_path, [data["ids"][i] for i in va], y[va], w[va], val_scores, labels)

    labels_out = list(dict.fromkeys((["synthetic"] if not args.data else []) + list(args.status or [])))
    summary = {
        **({"status": labels_out} if labels_out else {}),
        "task": "classification", "features": features, "units": data["units"], "labels": labels,
        "grouping_key": data["grouping_key"], "split_manifest": str(Path(data["manifest"]).resolve()),
        "split_manifest_sha256": manifest_sha256,
        "split_check": {k: split_check[k] for k in ("tool", "result", "report")},
        "training_domain": {f: [domain["min"][i], domain["max"][i]] for i, f in enumerate(features)},
        "preprocessing": preprocessing, "weights": weights_summary,
        "model_hash": weights_hash(best_path), "checkpoint": str(best_path.resolve()),
        "environment": {"torch_version": torch.__version__, "device": str(device), "precision": args.precision,
                        "seeds": seeds},
        "metrics": metrics, "scores": {"val": str(val_scores_path.resolve()), "test": str(scores_path.resolve())},
    }
    (output_dir / "run_summary.json").write_text(json.dumps(_finite(summary), indent=2, allow_nan=False))
    test = metrics["test"]
    shown = test.get("auc_weighted", test.get("auc_weighted_one_vs_rest"))
    print(f"best epoch {best['epoch'] + 1} ({best['name']}={best['value']:.4f}); test (held out): "
          f"loss={test['loss_weighted']:.4f} auc={shown}")
    print(f"run summary: {output_dir / 'run_summary.json'}")
    return 0


def _finite(o):
    """Replace non-finite floats with None so run_summary.json is strict JSON."""
    if isinstance(o, dict):
        return {k: _finite(v) for k, v in o.items()}
    if isinstance(o, list):
        return [_finite(v) for v in o]
    if isinstance(o, float) and not math.isfinite(o):
        return None
    return o


def main(argv=None) -> int:
    args = parse_args(argv)
    try:
        return run(args)
    except (InputError, OSError, json.JSONDecodeError) as exc:
        print(f"{Path(__file__).name}: error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
