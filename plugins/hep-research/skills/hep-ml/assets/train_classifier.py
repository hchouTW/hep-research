#!/usr/bin/env python3
"""PyTorch trainer for physics events: classification or regression with an MLP, a Particle Flow Network or ParT-lite;
grouped splits, event weights, held-out test.

Data, two ways:
  --data events.csv --split-manifest splits.json
      Real data: CSV, .npz, Parquet or ROOT, as far as assets/table_reader.py reads them. The table has an id column,
      feature columns, a label column (integer class index, or a name from --label-names; the target of a regression) and
      optionally a weight column. The manifest is the JSON that check_split_integrity.py reads
      ({"train": [ids], "val": [ids], "test": [ids], "groups": {id: group}}); rows are matched by id.
  (no --data)
      Synthetic events in groups of --synthetic-group-size that share a latent offset (like events from one run
      block or one generator job), split by group, never by row. The generated manifest is written to the output
      directory and checked like a real one, so the script runs immediately. MLP classification only.

Before any model is built, scripts/check_split_integrity.py --strict runs on the manifest; training is refused
(exit 1) unless it passes. --allow-unchecked-split overrides that, and the summary then records "fail" or "not-run".

Models: --model mlp on the feature columns; pfn and part-lite (set_classifier.py) on the particles of --particle-columns,
with --features as optional event-level features. A particle column holds one value per particle: an .npz array [rows,
particles] with --mask-column (1 for a real particle, 0 for padding), or a list column. Only the first --max-particles of
a row are used; the fraction of training rows that lose a particle is recorded.

Event weights: evaluation weights are the signed input weights; training weights are derived from them
(--negative-weights, --class-balancing) and recorded separately in the checkpoint. The loss is
hep_losses.weighted_bce for two classes, a signed-weight cross-entropy otherwise; batches whose per-class net
weight is not positive are counted (training_log.json). Model selection uses the validation split only; working
points (thresholds at fixed signal efficiency) are fixed on validation and applied unchanged to the test split,
which is evaluated once, after selection.

Options for the physics:
  --task regression     --loss mse (conditional mean), l1 (median), huber, quantile (--quantile). The model gives the target
                        in its own unit. run_summary.json gets regression_validation; --closure-data adds the closure on a
                        second sample, which should have another truth spectrum.
                        A few events of a long tail dominate the squared error, so with mse the validation loss is
                        noisy and can select a wrong epoch. For y = exp(0.8 x + 0.5 e), x and e normal, three
                        runs with 10,000 validation events learned a mean that was 0.8, 5.7 and 7.3% off on average, and
                        three with 80,000 one that was 0.6, 1.0 and 2.4% off. Give more validation events, or learn the logarithm or a quantile of the target.
  --missing-values      numbers that stand for "no value" (-999): they become the training mean, and an indicator column
                        tells the model. Non-finite values are refused.
  --parameter-columns   parameterized training: in every split background gets parameter points drawn from the signal of
                        that split, seeded with --seed, so that the parameter alone does not tell the classes apart.
  --disco-lambda        adds lambda * dCor^2(score, --protected-column) of the background events of a batch to the loss
                        (DisCo) and to the value that selects the epoch. A batch with fewer than half the expected
                        background events (the last one of an epoch) counts without the penalty, which is biased there:
                        training_log.json has their number per epoch, the summary their share, and above 10% there is a
                        warning. The classification loss is sum(w l) / sum|w|, so with negative weights lambda is relative to
                        that and not to a loss per net yield. The same training without the penalty runs
                        afterwards as the reference: the summary has the sculpting on the test split with and without it.

Long runs: --patience stops early. last.pt holds everything needed to go on: the same command with --resume last.pt gives
the same result as an uninterrupted run (exactly on a CPU). --stop-after-epoch N ends this call after N epochs in total,
exit 0, without touching the test split: it writes the checkpoints, training_log.json and val_scores.csv.

Precision: --precision bf16 or fp16 is for the training steps only. The epoch selection, val_scores.csv, test_scores.csv, the
working points and the closure use fp32 ("scoring_precision" in the summary and the checkpoints), as inference.py does: scores
in bf16 have so few distinct values that many events lie exactly on a cut.

On stdout: text lines while it runs, then one line of JSON with status and status_label, for a refused run too.
All input files are read and checked before the training starts. Only then config.json is written, and the checkpoints,
summary, scores and log of an earlier run in --output-dir are removed, so that files of two runs never stand side by side
(split_check.json is written by the check itself). With --resume last.pt of the same folder both checkpoints stay until an
epoch replaces them.

Outputs in --output-dir: config.json, split_manifest.json (synthetic only), split_check.json, best.pt, last.pt,
training_log.json, val_scores.csv (calibration fit sample), test_scores.csv, run_summary.json. Checkpoints hold
plain types only and load with torch.load(..., weights_only=True).
--config config.yaml supplies defaults; flags given on the command line override it.
Exit codes: 0 done, 1 split check did not pass (training refused), 2 usage or input error, 3 PyTorch or the package of a
table format not available.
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
import pickle
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
CONFIG_RENAMES = {"learning_rate": "lr", "type": "model"}
NAME_LISTS = ("features", "label_names", "particle_columns", "parameter_columns", "domain_features")
SCORING_PRECISION = "fp32"  # of every score that selects, is written or fixes a cut, whatever --precision says
LARGE_SHARE_WITHOUT_PENALTY = 0.1  # [Proposal] share of the training batches without the DisCo penalty that gives a warning
# options that may differ between the parts of a resumed run: places, and what does not change the numbers
RESUME_FREE = {"output_dir", "resume", "stop_after_epoch", "device", "loader", "num_workers", "config", "status", "data",
               "split_manifest", "closure_data"}


# argparse accepts any unambiguous abbreviation; these were unambiguous before newer options came, and they keep their meaning
EARLIER_ABBREVIATIONS = {"allow-unchecked-split": "a", "status": "st", "train-size": "tr", "precision": "p pr",
                         "resample-max-cell": "r re res", "class-balancing": "cl"}


def full_option_names(argv) -> list[str]:
    """The command line with the abbreviations above written out, also in the form --st=VALUE."""
    full = {f"--{short}": f"--{name}" for name, forms in EARLIER_ABBREVIATIONS.items() for short in forms.split()}
    words = [str(word).partition("=") for word in (sys.argv[1:] if argv is None else argv)]
    return [full.get(name, name) + equals + value for name, equals, value in words]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", help="YAML file with defaults (sections data/model/training are flattened)")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--device", default="auto")
    data = parser.add_argument_group("data")
    data.add_argument("--data", help="table of events: CSV, .npz, Parquet or ROOT (requires --split-manifest)")
    data.add_argument("--tree", help="name of the tree in a ROOT file")
    data.add_argument("--split-manifest", help="JSON split manifest (check_split_integrity.py format)")
    data.add_argument("--allow-unchecked-split", action="store_true",
                      help="train even if the split check fails or cannot run (recorded in run_summary.json)")
    data.add_argument("--id-col", default="id")
    data.add_argument("--label-col", default="label", help="class label, or the target of a regression")
    data.add_argument("--weight-col", help="per-event weight column (signed weights allowed)")
    data.add_argument("--features", help="comma-separated feature columns (default: every other column; for a set "
                      "model these are the event-level features, default none)")
    data.add_argument("--particle-columns", help="comma-separated particle columns of a set model")
    data.add_argument("--mask-column", help="mask of the particle columns [rows, particles]: 1 real particle, 0 padding")
    data.add_argument("--max-particles", type=int, help="particles kept per row, in stored order (default: the largest "
                      "number in the training split)")
    data.add_argument("--domain-features", help="set models: comma-separated summary features of the domain check: "
                      "multiplicity, sum:NAME, max:NAME, event features (default: all of them)")
    data.add_argument("--missing-values", nargs="+", metavar="VALUE", help="default values that mean 'no value': a number "
                      "for every event-level feature that has it in the training split, or NAME=NUMBER (repeatable). Write "
                      "a negative number with an exponent as -1000, NAME=-1e3 or --missing-values=-1e3")
    data.add_argument("--parameter-columns", help="comma-separated parameters (a mass hypothesis) among the features")
    data.add_argument("--protected-column", help="variable the score should not depend on (with --disco-lambda); it is no "
                      "feature unless --features names it")
    data.add_argument("--closure-data", help="regression: a second table with the same columns, not used in training")
    data.add_argument("--label-names", help="comma-separated class names, in class-index order")
    data.add_argument("--units", help="JSON file mapping feature name -> unit")
    data.add_argument("--grouping-key", help="what the manifest groups are (run/lumi block, generator job, ...)")
    data.add_argument("--status", action="append",
                      choices=("synthetic", "asimov", "observed", "preliminary", "unvalidated", "user-supplied"),
                      help="status label of the input data, written to run_summary.json (repeatable); the synthetic "
                      "path always records 'synthetic'. observed beside synthetic or asimov is refused, because no artifact can carry both")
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
    model.add_argument("--model", choices=("mlp", "pfn", "part-lite"), default="mlp")
    model.add_argument("--hidden-dim", type=int, default=128, help="width of the hidden layers; token width of part-lite")
    model.add_argument("--dropout", type=float, default=0.2, help="mlp and part-lite; pfn has none")
    model.add_argument("--latent-dim", type=int, default=64, help="pfn: size of the pooled representation")
    model.add_argument("--pool", choices=("sum", "mean"), default="sum", help="pfn: pooling over the particles")
    model.add_argument("--attention-heads", type=int, default=4, help="part-lite")
    model.add_argument("--attention-blocks", type=int, default=2, help="part-lite")
    train = parser.add_argument_group("training")
    train.add_argument("--task", choices=("classification", "regression"), default="classification")
    train.add_argument("--loss", choices=("mse", "l1", "huber", "quantile"), help="regression (default mse). mse on a target "
                       "with a long tail needs a large validation split, see above")
    train.add_argument("--huber-delta", type=float, help="where the Huber loss becomes linear, in the unit of the target "
                       "(default: the standard deviation of the training target)")
    train.add_argument("--quantile", type=float, default=0.5, help="quantile learned with --loss quantile")
    train.add_argument("--response-kind", choices=("auto", "ratio", "difference"), default="auto",
                       help="regression report: prediction / truth or prediction - truth (auto: ratio if every truth of the "
                       "test split is positive)")
    train.add_argument("--response-bins", type=int, default=10, help="regression report: quantile bins")
    train.add_argument("--disco-lambda", type=float, default=0.0, help="strength of the DisCo penalty (two classes), relative to a classification "
                       "loss normalized by the sum of |w|")
    train.add_argument("--disco-reference", choices=("train", "none"), default="train",
                       help="train the same model without the penalty for the comparison (doubles the time), or not")
    train.add_argument("--batch-size", type=int, default=128)
    train.add_argument("--loader", choices=("memory", "dataloader"),
                       help="memory: index whole batches; dataloader: collate row by row with --num-workers processes "
                       "(default: memory without workers). Both give the same batches")
    train.add_argument("--num-workers", type=int, default=0)
    train.add_argument("--epochs", type=int, default=10)
    train.add_argument("--patience", type=int, help="stop after this many epochs without a better validation value")
    train.add_argument("--stop-after-epoch", type=int, help="end this call after so many epochs in total, without changing "
                       "the learning-rate schedule and without evaluating the test split; go on with --resume")
    train.add_argument("--resume", metavar="last.pt", help="go on from last.pt of a run with the same options and sample")
    train.add_argument("--lr", type=float, default=1e-3)
    train.add_argument("--weight-decay", type=float, default=1e-4)
    train.add_argument("--grad-clip", type=float, default=1.0)
    train.add_argument("--precision", choices=("fp32", "bf16", "fp16"), default="fp32",
                       help="of the training steps: bf16 autocast on CPU or CUDA; fp16 (with a gradient scaler) on CUDA only. "
                       "Scores are always computed in fp32")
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
        try:
            raw = yaml.safe_load(handle)
        except yaml.YAMLError as exc:
            raise ValueError(f"{path} is not a YAML file: {exc}") from None
    raw = {} if raw is None else raw
    if not isinstance(raw, dict):
        raise ValueError(f"{path} must hold a map of keys and values, not a {type(raw).__name__}")
    flat = {}
    for key, value in raw.items():
        if isinstance(value, dict):
            flat.update(value)
        else:
            flat[key] = value
    options = {action.dest: action for action in parser._actions if action.dest not in ("help", "config")}
    out = {}
    for key, value in flat.items():
        dest = CONFIG_RENAMES.get(key, str(key)).replace("-", "_")
        if dest not in options:
            raise ValueError(f"unknown config key {key!r} in {path}")
        if dest in NAME_LISTS and isinstance(value, list):
            value = ",".join(map(str, value))
        if value is not None and (isinstance(options[dest], argparse._AppendAction) or options[dest].nargs == "+"):  # these hold a list
            convert = str if dest == "missing_values" else options[dest].type or (lambda v: v)
            try:
                value = [convert(v) for v in (value if isinstance(value, list) else [value])]
            except (TypeError, ValueError) as exc:
                raise ValueError(f"config key {key!r} in {path}: {exc}") from None
        choices = options[dest].choices
        unknown = [v for v in (value if isinstance(value, list) else [value]) if choices and v not in choices]
        if unknown and value is not None:
            raise ValueError(f"config key {key!r} in {path}: {unknown[0]!r} is not one of {list(choices)}")
        out[dest] = value
    return out


def parse_args(argv=None) -> argparse.Namespace:
    parser, argv = build_parser(), full_option_names(argv)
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
    print(json.dumps({"status": "missing-dependency", "status_label": "unvalidated", "error": "torch"}))
    sys.exit(3)

sys.path.insert(0, str(HERE))
from hand_over import label_conflict  # noqa: E402
from models import state_dict_hash  # noqa: E402
from table_reader import MissingDependency, varying  # noqa: E402
from training_data import (TREATMENT, InputError, apply_particle_preprocessing, apply_preprocessing,  # noqa: E402
                           assign_splits, canonical_key, domain_record, domain_warnings, draw_background_parameters, fill_missing,
                           first_particles, fit_missing_values, fit_particle_standardization, fit_standardization,
                           is_sentinel, make_synthetic, read_events, run_split_check, summary_features,
                           training_weights)
from training_loop import (FitError, FitSettings, batch_loader, classification_loss, decorrelated_loss,  # noqa: E402
                           evaluate, evaluate_regression, fit, get_device, predict, regression_loss, regression_report,
                           save_checkpoint, sculpting, seed_everything, validation_dependence, weighted_auc,
                           weighted_loss_np, working_points_test, working_points_val)
from training_models import build_model  # noqa: E402

MAX_PARAMETER_POINTS = 50  # with more points in the test signal, no AUC per point


def weights_hash(path: Path) -> str:
    """sha256 over the model weights only (parameter names, dtypes, shapes and bytes, in name order): the hash names
    the model, not the file, so it does not change with paths, optimizer state or the epoch counter."""
    return state_dict_hash(torch.load(path, map_location="cpu", weights_only=True)["model_state_dict"])


def write_scores(path: Path, ids, y, w, scores, labels) -> None:
    """id, label (the target of a regression), weight and score of every event."""
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        score_cols = ["score"] if scores.ndim == 1 else [f"score_{name}" for name in labels]
        writer.writerow(["id", "label", "weight", *score_cols])
        whole = np.issubdtype(y.dtype, np.integer)
        for i in range(len(ids)):
            row_scores = [scores[i]] if scores.ndim == 1 else list(scores[i])
            writer.writerow([ids[i], int(y[i]) if whole else repr(float(y[i])), repr(float(w[i])),
                             *(repr(float(s)) for s in row_scores)])


def _names(text: str | None) -> list[str] | None:
    return text.split(",") if text else None


# ---------------------------------------------------------------- options

def check_options(args, device) -> None:
    """Refuse combinations that have no meaning, before anything is read or written."""
    sets, regression = args.model != "mlp", args.task == "regression"
    rules = [
        (args.precision == "fp16" and device.type != "cuda", "--precision fp16 needs a CUDA device; use bf16 on CPU"),
        (args.data and not args.split_manifest,
         "--data needs --split-manifest (a grouped split; see scripts/make_grouped_splits.py)"),
        (args.split_manifest and not args.data,
         "--split-manifest needs --data (the synthetic path writes its own manifest)"),
        (not args.data and (sets or regression or args.disco_lambda or args.parameter_columns or args.missing_values),
         "the synthetic events serve a plain MLP classifier only; give --data and --split-manifest"),
        (sets and not args.particle_columns, f"--model {args.model} needs --particle-columns"),
        (not sets and (args.particle_columns or args.mask_column or args.max_particles or args.domain_features),
         "--particle-columns, --mask-column, --max-particles and --domain-features need --model pfn or part-lite"),
        (args.max_particles is not None and args.max_particles < 1, "--max-particles must be at least 1"),
        (not regression and (args.loss or args.huber_delta is not None or args.closure_data),
         "--loss, --huber-delta and --closure-data need --task regression"),
        (args.huber_delta is not None and (args.loss != "huber" or not args.huber_delta > 0),
         "--huber-delta needs --loss huber and a positive number"),
        (not 0 < args.quantile < 1, "--quantile must lie between 0 and 1"),
        (args.response_bins < 1, "--response-bins must be at least 1"),
        (regression and (args.negative_weights == "resample" or args.class_balancing != "none" or args.label_names),
         "--negative-weights resample, --class-balancing and --label-names need classes, not --task regression"),
        (regression and (args.disco_lambda or args.parameter_columns),
         "--disco-lambda and --parameter-columns need a two-class classification"),
        (not (args.disco_lambda >= 0 and math.isfinite(args.disco_lambda)), "--disco-lambda must be a number >= 0"),
        (bool(args.disco_lambda) != bool(args.protected_column), "--disco-lambda and --protected-column need each other"),
        (min(args.batch_size, args.epochs, args.hidden_dim, args.latent_dim, args.attention_heads, args.attention_blocks) < 1,
         "--batch-size, --epochs, --hidden-dim, --latent-dim, --attention-heads and --attention-blocks must be at least 1"),
        (not 0 <= args.dropout <= 1, "--dropout must lie between 0 and 1"),
        (args.num_workers < 0, "--num-workers must not be negative"),
        (args.loader == "memory" and args.num_workers, "--loader memory has no workers; drop --num-workers"),
        (any(v is not None and v < 1 for v in (args.patience, args.stop_after_epoch)),
         "--patience and --stop-after-epoch must be at least 1"),
    ]
    for wrong, message in rules:
        if wrong:
            raise InputError(message)


def options_at_default(args) -> list[str]:
    defaults = vars(build_parser().parse_args([]))
    return sorted(k for k, v in vars(args).items() if k in defaults and v == defaults[k])


def load_resume_point(args) -> dict | None:
    """The checkpoint of --resume, refused when an option that shapes the result differs."""
    if not args.resume:
        return None
    try:
        checkpoint = torch.load(args.resume, map_location="cpu", weights_only=True)
        first, has_state = checkpoint["config"], isinstance(checkpoint.get("resume"), dict)
    except (pickle.UnpicklingError, RuntimeError, KeyError, AttributeError, TypeError, EOFError) as exc:
        raise InputError(f"--resume {args.resume}: not a checkpoint of this trainer ({type(exc).__name__})") from None
    if not has_state:
        raise InputError(f"--resume {args.resume}: no resume state in this file; use last.pt")
    changed = [f"--{k.replace('_', '-')} ({first.get(k)} -> {v})" for k, v in vars(args).items()
               if k not in RESUME_FREE and first.get(k) != v]
    recorded = (checkpoint.get("metadata") or {}).get("scoring_precision", first.get("precision"))
    if recorded != SCORING_PRECISION:
        raise InputError(f"--resume {args.resume}: the first part selected its best epoch on scores in {recorded}, this version uses "
                         f"{SCORING_PRECISION}; the two do not compare. Train again from the start")
    if changed:
        raise InputError("a resumed run must keep its options (the learning-rate schedule depends on --epochs); changed: "
                         + ", ".join(changed))
    return checkpoint


def chosen_device(name: str) -> torch.device:
    try:
        device = get_device(name)
        torch.zeros(1, device=device).cpu()
    except (RuntimeError, AssertionError, NotImplementedError) as exc:
        raise InputError(f"--device {name}: {str(exc).splitlines()[0]}") from None
    return device


def declared_missing_values(tokens, x_train, others: dict, features, parameters) -> dict:
    """{feature: [numbers]} from --missing-values. A bare number counts for every feature that has it in the training split.
    others: the rows of every other sample by its name; a missing value that training does not have is refused there."""
    common, named = [], {}
    for token in tokens or []:
        name, _, text = token.rpartition("=")
        try:
            number = float(text)
        except ValueError:
            number = math.nan
        if not math.isfinite(number):
            raise InputError(f"--missing-values {token!r}: need NUMBER or NAME=NUMBER, finite")
        if name and (name not in features or name in parameters):
            raise InputError(f"--missing-values {token!r}: {name!r} is no event-level feature, or a parameter")
        (named.setdefault(name, []) if name else common).append(number)
    found: dict = {}
    for j, feature in enumerate(features):
        for number in [] if feature in parameters else dict.fromkeys(named.get(feature, []) + common):
            elsewhere = [name for name, x in others.items() if is_sentinel(x[:, j], [number]).any()]
            if is_sentinel(x_train[:, j], [number]).any():
                found.setdefault(feature, []).append(number)
            elif elsewhere:
                raise InputError(f"feature {feature!r} has the missing value {number} in {' and '.join(elsewhere)} but not in "
                                 "training: the model cannot learn what it means")
            elif feature in named and number in named[feature]:
                raise InputError(f"feature {feature!r} never has the declared missing value {number} in the training split")
    unused = [v for v in common if not any(v in values for values in found.values())]
    if unused:
        print(f"note: the missing value(s) {unused} occur in no feature of the training split", file=sys.stderr)
    return found


# ---------------------------------------------------------------- inputs and models

def _rows(inputs, rows):
    return tuple(a[rows] for a in inputs) if isinstance(inputs, tuple) else inputs[rows]


def model_inputs(events: dict, steps: list, particle_names: list, max_particles: int | None):
    """The input of the model for all rows: an array, or for sets (particles, mask) and the event features, if any."""
    event_level = apply_preprocessing(events["x"], steps, events["features"])
    if not particle_names:
        return event_level
    cut, kept = first_particles(events["particles"], events["mask"], max_particles)
    particles = apply_particle_preprocessing(cut, kept, steps, particle_names).astype(np.float32)
    return (particles, kept, event_level) if events["features"] else (particles, kept)


def model_configuration(args, n_inputs: int, n_particle_features: int, n_outputs: int) -> dict:
    """The configuration for build_model. n_inputs: event-level columns, indicators included."""
    if args.model == "mlp":
        return {"type": "MLPClassifier", "input_dim": n_inputs, "hidden_dim": args.hidden_dim, "num_classes": n_outputs,
                "dropout": args.dropout}
    common = {"n_feat": n_particle_features, "n_out": n_outputs, **({"n_event": n_inputs} if n_inputs else {})}
    if args.model == "pfn":
        return {"type": "PFN", **common, "hidden": args.hidden_dim, "latent": args.latent_dim, "pool": args.pool}
    return {"type": "ParTLite", **common, "dim": args.hidden_dim, "heads": args.attention_heads,
            "depth": args.attention_blocks, "ff": 2 * args.hidden_dim, "dropout": args.dropout}


def sample_hash(arrays) -> str:
    """sha256 over the arrays that training and selection see: a resumed run must see the same."""
    digest = hashlib.sha256()
    for array in arrays:
        array = np.ascontiguousarray(array)
        digest.update(f"{array.dtype}|{array.shape}|".encode())
        digest.update(array.tobytes())
    return "sha256:" + digest.hexdigest()


# ---------------------------------------------------------------- reports

def parameter_report(points, columns, x, y, w, score_of) -> dict:
    """points: the parameter points of the training signal. x, y, w: the test split. The parameters alone must not separate
    the classes, and the AUC of every parameter point compares its signal with all background evaluated at that point."""
    places = [j for j, _ in columns]
    out = {"draw": "per split: whole points of the signal of that split, probability proportional to its net weight",
           "n_points_train": len(points), "points_train": points.tolist() if len(points) <= MAX_PARAMETER_POINTS else None,
           "auc_parameter_alone_test": {name: _auc(x[:, j], y, w) for j, name in columns}}
    at_test = np.unique(x[y == 1][:, places], axis=0)
    if len(at_test) <= MAX_PARAMETER_POINTS:
        out["auc_per_point_test"] = []
        for point in at_test:
            chosen = (y == 0) | (x[:, places] == point).all(axis=1)
            moved = x[chosen].copy()
            moved[:, places] = point
            out["auc_per_point_test"].append({"point": point.tolist(), "n_signal": int((y[chosen] == 1).sum()),
                                              "auc_weighted": _auc(score_of(chosen, moved), y[chosen], w[chosen])})
    return out


def _auc(score, y, w):
    try:
        return weighted_auc(score, y, w)
    except ValueError:
        return None


def decorrelation_report(args, min_events: int, batches: tuple[int, int], with_penalty: dict, reference: dict | None) -> dict:
    """min_events: batches with fewer background events had no penalty. batches: all of the training, and those without penalty.
    with_penalty, reference: the output of sculpting on the test split."""
    out = {"method": "DisCo", "lambda": args.disco_lambda, "protected_column": args.protected_column,
           "applied_to": "background events of a batch, weights |w|, float32",
           "min_background_events": min_events, "batches": batches[0], "batches_without_penalty": batches[1],
           "share_without_penalty": batches[1] / batches[0], "computed_on": "test",
           "with_penalty": with_penalty, "reference": reference or {"status": "not-run", "reason": "--disco-reference none"}}
    if reference:
        out["reference_definition"] = "the same training with lambda 0"
        out["rejection_loss"] = [
            {"target_eff_s": a["target_eff_s"],
             "relative_loss": 1.0 - a["rejection"] / b["rejection"] if a.get("rejection") and b.get("rejection") else None}
            for a, b in zip(with_penalty["working_points"], reference["working_points"])]
    return out


# ---------------------------------------------------------------- the run

def run(args) -> int:
    if conflict := label_conflict(status_labels(args)):
        raise InputError(f"--status: {conflict}")
    device = chosen_device(args.device)
    check_options(args, device)
    resume = load_resume_point(args)
    seeds = seed_everything(args.seed)
    regression, particle_names = args.task == "regression", _names(args.particle_columns) or []
    parameters = _names(args.parameter_columns) or []
    output_dir = Path(args.output_dir)

    columns = {"id_column": args.id_col, "label_column": args.label_col, "weight_column": args.weight_col,
               "label_names": _names(args.label_names), "units_file": args.units, "grouping_key": args.grouping_key,
               "task": args.task, "particle_features": particle_names, "mask_column": args.mask_column, "tree": args.tree}
    if args.data:  # read before anything is written: a missing package or a bad table leaves no output
        data = read_events(args.data, args.split_manifest, features=_names(args.features),
                           protected_column=args.protected_column, parameter_columns=parameters, **columns)
    closure = read_events(args.closure_data, None, features=data["features"], **columns) if args.closure_data else None
    for path, events in ((args.data, data if args.data else {}), (args.closure_data, closure or {})):
        if events.get("unused_masks"):
            print(f"WARNING: --mask-column is not given, and {path} has the column(s) {events['unused_masks']} that look like a mask: "
                  "every entry of the particle columns is taken as a real particle, padding too", file=sys.stderr)
    if closure and particle_names and not args.mask_column and (data["particles_stored_as"], closure["particles_stored_as"]) == ("lists", "arrays"):
        raise InputError(f"{args.closure_data} has arrays of particles without a mask, the training table lists: padding would count as "
                         "particles. Store both in the same way")
    output_dir.mkdir(parents=True, exist_ok=True)
    configuration = json.dumps(vars(args), indent=2)  # written when the training starts
    if not args.data:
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
            return _stopped("refused", 1, args, message)
        print(f"WARNING: training on an unchecked split ({message})", file=sys.stderr)
    idx = assign_splits(data)
    if idx["unassigned"]:
        print(f"note: {idx['unassigned']} event(s) are in no split and are not used", file=sys.stderr)

    y, w, labels, features = data["y"], data["w"], data["labels"], data["features"]
    n_classes = 1 if regression else len(labels)
    if n_classes != 2 and (args.disco_lambda or parameters):
        raise InputError("--disco-lambda and --parameter-columns need a two-class classification")
    tr, va, te = idx["train"], idx["val"], idx["test"]
    parameter_places = [(features.index(name), name) for name in parameters]
    if parameters:
        data["x"] = data["x"].copy()
        for k, rows in enumerate((tr, va, te)):  # training weights: |w| with abs, otherwise signed sums per point
            size = np.abs(w[rows]) if k == 0 and args.negative_weights == "abs" else w[rows]
            data["x"][rows] = draw_background_parameters(data["x"][rows], y[rows], size, [j for j, _ in parameter_places],
                                                         [args.seed, k])
    x = data["x"]

    # preprocessing, fitted on the training split only
    preprocessing = []
    others = {"validation": x[va], "test": x[te], **({"--closure-data": closure["x"]} if closure else {})}
    missing = declared_missing_values(args.missing_values, x[tr], others, features, parameters)
    if missing:
        preprocessing.append(fit_missing_values(x[tr], missing, features))
    x_filled = fill_missing(x, preprocessing, features)
    if features:
        preprocessing.append(fit_standardization(x_filled[tr], features))
    domain_names, max_particles, inputs_record = features, None, None
    seen = x_filled  # what the domain check sees
    if particle_names:
        count = data["mask"].sum(axis=1)[tr]
        max_particles = args.max_particles or max(int(count.max()), 1)
        cut, kept = first_particles(data["particles"][tr], data["mask"][tr], max_particles)
        preprocessing.append(fit_particle_standardization(cut, kept, particle_names))
        inputs_record = {"kind": "sets", "particle_features": particle_names, "mask": args.mask_column,
                         "stored_as": data["particles_stored_as"],
                         "event_features": features, "max_particles": max_particles,
                         "truncated_fraction": float((count > max_particles).mean())}
        clash = [f for f in features if f == "multiplicity" or f.startswith(("sum:", "max:"))]
        if clash:
            raise InputError(f"event feature(s) {clash} have the name of a summary feature; rename the column")
        domain_names = _names(args.domain_features) or [
            "multiplicity", *(f"{kind}:{f}" for f in particle_names for kind in ("sum", "max")), *features]
        if len(set(domain_names)) != len(domain_names):
            raise InputError("--domain-features names a summary feature twice")
        seen = summary_features(domain_names, data["particles"], data["mask"], particle_names, x_filled, features)
    groups_train = [idx["groups"].get(canonical_key(data["ids"][i])) for i in tr]
    domain = domain_record(seen[tr], groups_train, args.ood_quantile, args.seed)
    domain_notes = domain_warnings(domain, domain_names)
    for text in domain_notes:
        print(f"WARNING: {text}", file=sys.stderr)
    z = model_inputs(data, preprocessing, particle_names, max_particles)

    class_of = np.zeros(len(y), dtype=int) if regression else y
    keep, w_train_all, train_weight_record = training_weights(
        class_of[tr], w[tr], n_classes, negative_weights=args.negative_weights, class_balancing=args.class_balancing,
        x=seen[tr], resample_max_cell=args.resample_max_cell)
    tr_fit = tr[keep]
    eval_has_negative = bool((w < 0).any())
    unit_eval = bool(np.all(w == 1.0))
    weights_summary = {
        "source": data["weight_source"],
        "negative_weight_treatment": ("none-present" if not eval_has_negative else TREATMENT[args.negative_weights]),
        "class_balancing": args.class_balancing,
        "used_in": ["loss"] + ([] if unit_eval else ["metrics"]),  # unit weights too: an ml-artifact refuses an empty list
    }
    weights_metadata = {"training": {"source": data["weight_source"], **train_weight_record},
                        "evaluation": {"source": data["weight_source"], "treatment": "signed, unmodified",
                                       "n_negative": int((w < 0).sum())}}
    weights_summary.update(weights_metadata)  # training and evaluation weights recorded separately (contracts 2.8.0)

    n_inputs = (z[2] if len(z) == 3 else np.zeros((1, 0))).shape[1] if particle_names else z.shape[1]
    model_config = model_configuration(args, n_inputs, len(particle_names), n_classes if n_classes > 2 else 1)
    loss_record, loss_value, extra = None, None, ()
    if regression:
        center, spread = float(y[tr].mean()), float(y[tr].std())
        if spread <= 1e-5 * abs(center):
            raise InputError(f"the target {labels[0]!r} varies by less than 1e-5 of its mean on the training split; subtract "
                             "a constant, or fix the input")
        model_config.update(output_offset=center, output_scale=spread)
        loss_record = {"kind": args.loss or "mse"}
        if args.loss == "huber":
            loss_record["huber_delta"] = args.huber_delta if args.huber_delta is not None else spread
        if args.loss == "quantile":
            loss_record["quantile"] = args.quantile
        train_loss = regression_loss(**loss_record, scale=spread)
        loss_value = regression_loss(**loss_record)
        try:  # what the report needs from the samples, before the training: here with the truth as the prediction
            response_kind = regression_report(y[te], y[te], w[te], kind=args.response_kind)["response_kind"]
            if closure:
                closure_inputs = model_inputs(closure, preprocessing, particle_names, max_particles)
                regression_report(closure["y"], closure["y"], closure["w"], kind=response_kind)
        except ValueError as exc:
            raise InputError(f"regression report of the test split or --closure-data: {exc}") from None
    if args.disco_lambda:
        protected = data["protected"]
        shift, width = float(protected[tr].mean()), float(protected[tr].std())
        if not varying(protected[tr]):
            raise InputError(f"the protected column {args.protected_column!r} is constant on the training split")
        protected_scaled = (protected - shift) / width
        extra = (protected_scaled[tr_fit],)
        per_batch = min(args.batch_size, len(tr_fit)) * float((y[tr_fit] == 0).mean())
        min_events = max(math.ceil(per_batch / 2), 2)
        if per_batch < 100:
            print(f"WARNING: about {per_batch:.0f} background events per batch: the DisCo penalty needs several hundred, and "
                  f"batches with fewer than {min_events} get no penalty at all; raise --batch-size", file=sys.stderr)
    metadata = {"status": status_labels(args), "task": args.task, "features": features, "units": data["units"], "labels": labels,
                "model": model_config, "preprocessing": preprocessing, "training_domain": domain,
                "weights": weights_metadata, "seeds": seeds, "precision": args.precision,
                "scoring_precision": SCORING_PRECISION, "grouping_key": data["grouping_key"], "split_manifest": str(Path(data["manifest"]).resolve()),
                "split_manifest_sha256": manifest_sha256}
    if inputs_record:
        metadata.update(inputs=inputs_record, domain_features=domain_names)
    if loss_record:
        metadata["loss"] = loss_record
    if parameters:  # the grid of the training signal is the domain of a parameter; its range, for a check at inference
        grid = np.unique(x[tr][y[tr] == 1][:, [j for j, _ in parameter_places]], axis=0)
        metadata["parameterization"] = {"columns": parameters, "seed": args.seed, "range": {
            name: [float(grid[:, k].min()), float(grid[:, k].max())] for k, name in enumerate(parameters)}}
    target = y.astype(np.float32) if regression else y
    seen_by_training = [*(z if isinstance(z, tuple) else (z,)), target, w]
    sample = sample_hash([*(a[rows] for rows in (tr_fit, va) for a in seen_by_training), w_train_all[keep], *extra])
    config = {**vars(args), "training_sample_sha256": sample}
    if resume and (resume["config"].get("training_sample_sha256") != sample
                   or resume["metadata"].get("split_manifest_sha256") != manifest_sha256):
        raise InputError(f"--resume {args.resume}: the events, weights or split differ from those of the first part")

    def scores_of(model, inputs):
        if not regression:
            return predict(model, inputs, device=device, precision=SCORING_PRECISION)
        return predict(model, inputs, device=device, precision=SCORING_PRECISION, output_kind="raw")[:, 0]

    def train_model(strength: float, name: str = "", checkpoint: dict | None = None) -> tuple:
        """One training from the seed on; name: prefix of its checkpoint files. Returns the best model and the state."""
        seed_everything(args.seed)
        batches = batch_loader(_rows(z, tr_fit), target[tr_fit], w_train_all[keep], extra=extra if strength else (),
                               batch_size=args.batch_size, seed=args.seed, num_workers=args.num_workers,
                               pin_memory=device.type == "cuda", loader=args.loader)
        model = build_model(model_config)
        parts = {}

        def validation(trained):
            scores = scores_of(trained, _rows(z, va))
            if regression:
                return evaluate_regression(scores, y[va], w[va], loss_value)["loss_weighted"]
            value = weighted_loss_np(scores, y[va], w[va])
            if strength:
                parts["val_loss_weighted"] = value
                parts["val_distance_correlation_sq"] = validation_dependence(scores, y[va], w[va], protected_scaled[va],
                                                                             args.seed)
                value += strength * parts["val_distance_correlation_sq"]
            return value

        def after_epoch(state, improved):
            last = state["history"][-1]
            last.update(parts)
            if strength:
                last["train"]["batches_without_penalty"] = loss.batches_without_penalty
                loss.batches_without_penalty = 0
            print(f"{name}epoch={state['epoch'] + 1:03d}/{args.epochs:03d} train_loss={last['train']['loss_weighted']:.4f} "
                  f"val_loss={last['val_loss_weighted']:.4f} "
                  + (f"val_dcor2={parts['val_distance_correlation_sq']:.4f} " if strength else "")
                  + f"nonpositive_net_weight_batches={last['train']['nonpositive_net_weight_batches']}"
                  + (f" batches_without_penalty={last['train']['batches_without_penalty']}" if strength else ""), flush=True)
            if improved:
                save_checkpoint(output_dir / f"{name}best.pt", state, metadata, config)
            if not name:
                save_checkpoint(output_dir / "last.pt", state, metadata, config, resume=True)

        settings = FitSettings(epochs=args.epochs, learning_rate=args.lr, weight_decay=args.weight_decay,
                               grad_clip=args.grad_clip, precision=args.precision, device=device,
                               n_classes=None if regression else n_classes, extra_columns=1 if strength else 0,
                               validation_name="val_objective" if strength else "val_loss_weighted",
                               patience=args.patience, stop_after_epoch=None if name else args.stop_after_epoch)
        loss = train_loss if regression else decorrelated_loss(strength, min_events) if strength else classification_loss
        return model, fit(model, batches, validation, loss, settings, after_epoch, resume=checkpoint)

    old = ["run_summary.json", "test_scores.csv", "val_scores.csv", "training_log.json", "reference_best.pt"]
    if not (resume and Path(args.resume).resolve() == (output_dir / "last.pt").resolve()):
        old += ["best.pt", "last.pt"]
    for name in old:  # of an earlier run: never beside the files of this one
        (output_dir / name).unlink(missing_ok=True)
    (output_dir / "config.json").write_text(configuration)
    try:
        model, state = train_model(args.disco_lambda, checkpoint=resume)
    except (FitError, ValueError) as exc:
        raise InputError(str(exc)) from None
    best, history = state["best"], state["history"]
    best_path = output_dir / "best.pt"
    if resume and (not best_path.is_file() or weights_hash(best_path) != state_dict_hash(model.state_dict())):
        # the best epoch belongs to the first part, whose best.pt is in another folder
        save_checkpoint(best_path, {**state, "epoch": best["epoch"]}, metadata, config)
    bad = sum(h["train"]["nonpositive_net_weight_batches"] for h in history)
    if bad:
        print(f"WARNING: {bad} training batch(es) had a class with non-positive net weight; consider larger batches "
              "or a resampling treatment (see the hep-ml guidance on negative weights)", file=sys.stderr)
    count = (sum(h["train"]["batches"] for h in history), sum(h["train"].get("batches_without_penalty", 0) for h in history))
    if count[1] > LARGE_SHARE_WITHOUT_PENALTY * count[0]:
        print(f"WARNING: {count[1]} of {count[0]} training batches had fewer than {min_events} background events and so no DisCo "
              "penalty: lambda acted on the others only; raise --batch-size", file=sys.stderr)
    (output_dir / "training_log.json").write_text(json.dumps(
        {"epochs": history, "nonpositive_net_weight_batches": bad, "best": best,
         "unassigned_events": idx["unassigned"], "stopped": state["stopped"], "epochs_planned": args.epochs,
         "defaults_used": options_at_default(args)}, indent=2))

    # selection is finished: the model holds the weights of best.pt; fix working points on val, evaluate test once
    val_scores = scores_of(model, _rows(z, va))
    scores_path, val_scores_path = output_dir / "test_scores.csv", output_dir / "val_scores.csv"
    write_scores(val_scores_path, [data["ids"][i] for i in va], y[va], w[va], val_scores, labels)
    if state["stopped"] == "stop-after-epoch":
        print(f"stopped after epoch {state['epoch'] + 1} of {args.epochs}; test split not evaluated; go on with "
              f"--resume {output_dir / 'last.pt'}")
        return _finished(args, stopped=state["stopped"], epoch=state["epoch"] + 1, epochs_planned=args.epochs,
                         resume_with=str((output_dir / "last.pt").resolve()))

    def metrics_of(scores, rows):
        if regression:
            return evaluate_regression(scores, y[rows], w[rows], loss_value)
        return evaluate(scores, y[rows], w[rows], labels)
    test_scores = scores_of(model, _rows(z, te))
    metrics = {"val": metrics_of(val_scores, va), "test": metrics_of(test_scores, te)}
    metrics["val"]["selection"] = dict(best)
    if n_classes == 2:
        metrics["val"]["working_points"] = working_points_val(val_scores, y[va], w[va], args.working_points)
        metrics["test"]["working_points"] = working_points_test(test_scores, y[te], w[te],
                                                                metrics["val"]["working_points"])
    write_scores(scores_path, [data["ids"][i] for i in te], y[te], w[te], test_scores, labels)

    optional: dict = {}  # blocks of the summary that only some options fill
    if inputs_record:
        optional.update(inputs=inputs_record, domain_features={
            f: [domain["min"][i], domain["max"][i]] for i, f in enumerate(domain_names)})
    if parameters:
        def score_at(chosen, moved):
            part = {"x": moved, "features": features}
            if particle_names:
                part.update(particles=data["particles"][te][chosen], mask=data["mask"][te][chosen])
            return scores_of(model, model_inputs(part, preprocessing, particle_names, max_particles))
        optional.update(parameters=parameters, parameterization={**metadata["parameterization"], **parameter_report(
            grid, parameter_places, x[te], y[te], w[te], score_at)})
    if args.disco_lambda:
        shaped = sculpting(test_scores, y[te], w[te], protected[te], metrics["test"]["working_points"], args.seed)
        reference = None
        if args.disco_reference == "train":
            try:
                plain, _ = train_model(0.0, "reference_")
            except (FitError, ValueError) as exc:
                raise InputError(f"reference without the penalty: {exc}") from None
            points = working_points_val(scores_of(plain, _rows(z, va)), y[va], w[va], args.working_points)
            plain_scores = scores_of(plain, _rows(z, te))
            reference = sculpting(plain_scores, y[te], w[te], protected[te],
                                  working_points_test(plain_scores, y[te], w[te], points), args.seed)
            reference["auc_weighted"] = _auc(plain_scores, y[te], w[te])
        optional["decorrelation"] = decorrelation_report(args, min_events, count, shaped, reference)
    if regression:
        try:
            report = regression_report(test_scores, y[te], w[te], kind=args.response_kind, bins=args.response_bins)
            report["computed_on"] = "test"
            if closure:
                report["closure_alt_spectrum"] = closure_report(args, data, closure, tr, report["response_kind"],
                                                                scores_of(model, closure_inputs), loss_value)
        except ValueError as exc:
            raise InputError(f"regression report: {exc}") from None
        optional.update(loss=loss_record, regression_validation=report, output_semantics="regression-value")

    ranges = {f: [float(x_filled[tr][:, j].min()), float(x_filled[tr][:, j].max())] for j, f in enumerate(features)}
    if particle_names:
        ranges.update({f: [float(cut[kept][:, j].min()), float(cut[kept][:, j].max())]
                       for j, f in enumerate(particle_names)})
    labels_out = status_labels(args)
    summary = {
        **({"status": labels_out} if labels_out else {}),
        "task": args.task, "features": particle_names + features, "units": data["units"], "labels": labels,
        "grouping_key": data["grouping_key"], "split_manifest": str(Path(data["manifest"]).resolve()),
        "split_manifest_sha256": manifest_sha256,
        "split_check": {k: split_check[k] for k in ("tool", "result", "report")},
        "training_domain": ranges, **({"domain_warnings": domain_notes} if domain_notes else {}),
        "preprocessing": preprocessing, "weights": weights_summary,
        "model_hash": weights_hash(best_path), "checkpoint": str(best_path.resolve()),
        "environment": {"torch_version": torch.__version__, "device": str(device), "precision": args.precision,
                        "seeds": seeds},
        "scoring_precision": SCORING_PRECISION,
        "metrics": metrics, "scores": {"val": str(val_scores_path.resolve()), "test": str(scores_path.resolve())},
        **optional,
    }
    (output_dir / "run_summary.json").write_text(json.dumps(_finite(summary), indent=2, allow_nan=False))
    test = metrics["test"]
    shown = (f"rmse={test['rmse_weighted']}" if regression
             else f"auc={test.get('auc_weighted', test.get('auc_weighted_one_vs_rest'))}")
    print(f"best epoch {best['epoch'] + 1} ({best['name']}={best['value']:.4f}); test (held out): "
          f"loss={test['loss_weighted']:.4f} {shown}")
    print(f"run summary: {output_dir / 'run_summary.json'}")
    return _finished(args, run_summary=str((output_dir / "run_summary.json").resolve()), model_hash=summary["model_hash"])


def _spectrum(y, w) -> dict:
    """Mean and standard deviation of the truth with signed weights, null when these do not allow them."""
    total = float(w.sum())
    mean = float(np.sum(w * y)) / total if total > 0 else None
    variance = float(np.sum(w * (y - mean) ** 2)) / total if total > 0 else -1.0
    return {"truth_mean": mean, "truth_standard_deviation": math.sqrt(variance) if variance >= 0 else None}


def closure_report(args, events: dict, second: dict, train_rows, kind: str, prediction, loss_value) -> dict:
    """Response and resolution on a second sample. Its truth spectrum should differ from that of training; both are given."""
    trained = {canonical_key(events["ids"][i]) for i in train_rows}
    shared = sum(canonical_key(value) in trained for value in second["ids"])
    if shared:
        print(f"WARNING: {shared} id(s) of --closure-data are ids of training events: the closure is independent only if "
              "these are other events", file=sys.stderr)
    report = regression_report(prediction, second["y"], second["w"], kind=kind, bins=args.response_bins)
    return {"status": "done", "file": str(Path(args.closure_data).resolve()), "ids_shared_with_training": shared,
            **_spectrum(second["y"], second["w"]),
            **{f"training_{k}": v for k, v in _spectrum(events["y"][train_rows], events["w"][train_rows]).items()},
            "metrics": evaluate_regression(prediction, second["y"], second["w"], loss_value),
            **{k: v for k, v in report.items() if k != "closure_alt_spectrum"}}


def _finite(o):
    """Replace non-finite floats with None so run_summary.json is strict JSON."""
    if isinstance(o, dict):
        return {k: _finite(v) for k, v in o.items()}
    if isinstance(o, list):
        return [_finite(v) for v in o]
    if isinstance(o, float) and not math.isfinite(o):
        return None
    return o


def status_labels(args) -> list[str]:
    """The labels of the run summary and of the checkpoint: --status, and synthetic for the built-in sample."""
    return list(dict.fromkeys(([] if args.data else ["synthetic"]) + list(args.status or [])))


def _label(args) -> str:
    return ",".join(status_labels(args)) or "unvalidated"


def _finished(args, **report) -> int:
    """The last line on stdout of a successful run: one line of JSON."""
    print(json.dumps({"status": "ok", "status_label": _label(args), **report, "defaults_used": options_at_default(args)}))
    return 0


def _stopped(status: str, code: int, args, message: str) -> int:
    """JSON on stdout for a run that ends without a model; the message is also on stderr."""
    print(json.dumps({"status": status, "status_label": _label(args), "error": message}))
    return code


def main(argv=None) -> int:
    args = parse_args(argv)
    try:
        return run(args)
    except MissingDependency as exc:
        print(f"{Path(__file__).name}: {exc}", file=sys.stderr)
        return _stopped("missing-dependency", 3, args, str(exc))
    except (InputError, OSError, json.JSONDecodeError) as exc:
        print(f"{Path(__file__).name}: error: {exc}", file=sys.stderr)
        return _stopped("rejected", 2, args, str(exc))


if __name__ == "__main__":
    sys.exit(main())
