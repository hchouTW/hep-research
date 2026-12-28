"""BDT trainer, part 6: the output folder, scores.csv, the model files, run_summary.json and the output.

How the parts work together: bdt_inputs.py.

What apply_bdt.py reads from the run summary to judge a new sample: id_column, rounds_per_fold, training_sample_kind (as the
configuration declares it, else null), missing_rates, and the domain models.

Domain models. For each frequent pattern of missing features one DomainModel of check_surrogate_domain.py, fitted on a seeded
subsample of at most domain_events rows of the whole training table. Event weights are not used. One set serves all folds: a flag says
that an event is unlike the training sample as a whole, not unlike the training part of its own fold. The 1% thresholds come
from held-out rows that the model was not fitted on. A pattern with fewer than MINIMUM_ROWS rows has no such threshold: it gets no
model, and domain_not_modelled gives the reason. flagged_fraction says how far the 1% can be off after so few held-out rows, and
includes that a feature without variation in the fitted rows can have another value in a new event.
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import re
import sys
from pathlib import Path

_ASSETS = Path(__file__).resolve().parent
for _folder in (_ASSETS, _ASSETS.parent / "scripts"):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))
from bdt_folds import folds_record  # noqa: E402
from bdt_inputs import InputError  # noqa: E402
from bdt_weights import weights_record  # noqa: E402

DEFAULTS = {"domain_events": 10_000, "domain_max_patterns": 20}
RESULT_FILES = ("scores.csv", "model_fold*", "domain_model_*.json")  # patterns of the files that only a finished training writes
# every file that a run writes into --out-dir
RUN_FILE = re.compile(r"(fold_manifest|split_report|run_summary)\.json|scores\.csv|model_fold\d+\.(json|ubj)|domain_model_\d+\.json")
SAMPLE_KINDS = ("simulation", "data", "mixed")
HELD_OUT = 200  # the 99.5% rank of n held-out values, ceil(0.995 (n + 1)), exists for n >= 199 only
MINIMUM_ROWS = 2 * HELD_OUT  # as many rows for the fit
ROUNDING = 2.0 ** -24  # largest relative error of a number stored as float32, the precision in which the trees compare
RESOLVED = 100  # a direction is whitened when its spread is this many times the rounding along it
LARGEST_ALLOWANCE = 0.1  # a threshold that rounding raises by more than this fraction is not used


def check_config(cfg: dict) -> None:
    kind = cfg.get("training_sample_kind")
    if kind is not None and kind not in SAMPLE_KINDS:
        raise InputError(f"training_sample_kind must be one of {SAMPLE_KINDS}, or left out when it is not known")
    events, patterns = cfg["domain_events"], cfg["domain_max_patterns"]
    if isinstance(events, bool) or not isinstance(events, int) or (events != 0 and events < MINIMUM_ROWS):
        raise InputError(f"domain_events must be an integer of at least {MINIMUM_ROWS}, or 0 for no domain models")
    if isinstance(patterns, bool) or not isinstance(patterns, int) or patterns < 1:
        raise InputError("domain_max_patterns must be an integer >= 1")
    for key in ("units", "missing_values", "hyperparameters"):  # copied to the run summary, which is strict JSON
        try:
            json.dumps(cfg[key], allow_nan=False)
        except ValueError as exc:
            raise InputError(f"{key} holds NaN or an infinite number, which the run summary cannot store"
                             + (" (NaN always counts as missing and needs no entry)" if key == "missing_values" else "")) from exc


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


# ---------------------------------------------------------------- domain models

def missing_patterns(np, x) -> tuple[list[tuple[list[int], object]], object]:
    """The patterns of missing features, the most frequent one first, as (columns that are missing, rows); and the rows
    with a value that is infinite in single precision, which belong to no pattern."""
    n, d = x.shape
    bits, infinite = np.zeros((n, 8 * math.ceil(d / 64)), dtype=np.uint8), np.zeros(n, dtype=bool)
    for j in range(d):  # one column at a time: no copy of the whole matrix
        with np.errstate(over="ignore"):
            infinite |= np.isinf(x[:, j].astype(np.float32))
        bits[:, j // 8] |= np.isnan(x[:, j]).astype(np.uint8) << (j % 8)
    finite, words = np.flatnonzero(~infinite), bits.view(np.uint64)
    if words.shape[1] == 1:
        kinds, number = np.unique(words[finite, 0], return_inverse=True)
    else:
        kinds, number = np.unique(words[finite], axis=0, return_inverse=True)
    order = np.argsort(number.ravel(), kind="stable")
    rows = np.split(finite[order], np.cumsum(np.bincount(number.ravel(), minlength=len(kinds)))[:-1]) if len(kinds) else []
    patterns = [(np.flatnonzero(np.isnan(x[r[0]])).tolist(), r) for r in rows]
    return sorted(patterns, key=lambda p: (-len(p[1]), p[0])), np.flatnonzero(infinite)


def split_rows(np, n: int, seed: int, groups=None):
    """(held-out rows, fitted rows, text): half of a small sample is held out, a fifth of a large one; whole groups if given."""
    wanted = max(round(0.2 * n), min(n // 2, 1000))
    if groups is None:
        order = np.random.default_rng(seed).permutation(n)
        return order[:wanted], order[wanted:], "random"
    names, number, sizes = np.unique(np.asarray(groups), return_inverse=True, return_counts=True)
    order = np.random.default_rng(seed).permutation(len(names))
    taken = order[:int(np.searchsorted(np.cumsum(sizes[order]), wanted)) + 1]
    held = np.isin(number, taken)
    if len(taken) < 2:
        raise ValueError("the held-out rows all belong to one group")
    if n - held.sum() < HELD_OUT:
        raise ValueError(f"the groups held out leave {n - held.sum()} rows for the fit, fewer than {HELD_OUT}")
    return np.flatnonzero(held), np.flatnonzero(~held), f"grouped ({len(taken)} of {len(names)} groups held out)"


def fit_domain_model(np, x, limits, seed: int, groups=None):
    """(DomainModel, largest rounding allowance) for rows without missing values. limits(j) gives the smallest and largest value of
    feature j in all rows of the pattern, not only in x.

    The statistics are those of DomainModel and its own code computes them; the fit differs from DomainModel.fit in three points:
      units       Every feature is measured in its own rounding to single precision (2^-24 of its largest value), and the axes are
                  those of the covariance in these units. DomainModel drops directions with little variance compared with the
                  largest one in the units of the table, so it hardly looks at a feature in small units.
      precision   Rounding to single precision moves an event by a known amount along each direction. A direction whose spread
                  is less than RESOLVED times that amount, such as a + b - c for a feature c = a + b, is not whitened. It enters the
                  residual, in units of its spread or of the rounding, whichever is larger.
      allowance   Each threshold is raised by the largest shift that rounding can cause in its own directions. Otherwise rounding
                  decides about the events that lie exactly on a threshold, which are many for discrete features. For whitened
                  directions this is at most 1/RESOLVED of the spread each; a threshold that is not large against it is refused."""
    from check_surrogate_domain import DomainModel
    x = np.asarray(x, dtype=float)
    held_out, fitted, holdout = split_rows(np, len(x), seed, groups)
    sample = x[fitted]
    lowest, highest = sample.min(axis=0), sample.max(axis=0)
    size = np.maximum(np.abs(lowest), np.abs(highest))
    constant = lowest == highest
    mean, tolerance = lowest.copy(), np.zeros(len(size))
    for j in np.flatnonzero(constant):  # every value of the training rows is allowed, in both precisions
        low, high = limits(j)
        tolerance[j] = max(high - mean[j], mean[j] - low) + 2 * ROUNDING * max(abs(low), abs(high))
    basis = null = np.zeros((0, 0))
    allowance = {"mahalanobis": 0.0, "knn": 0.0, "residual": 0.0}
    if (active := ~constant).any():
        center, step = sample[:, active].mean(axis=0), ROUNDING * size[active]
        scaled = (sample[:, active] - center) / step
        _, axes = np.linalg.eigh(np.atleast_2d(np.cov(scaled, rowvar=False)))
        sigma, moved = (scaled @ axes).std(axis=0, ddof=1), np.abs(axes).sum(axis=0)
        resolved = sigma > RESOLVED * moved
        unit = np.where(resolved, sigma, np.maximum(sigma, moved))
        allowance["mahalanobis"] = allowance["knn"] = float(np.linalg.norm((moved / unit)[resolved]))
        allowance["residual"] = float(np.linalg.norm((moved / unit)[~resolved]))
        mean[active] = center
        axes = axes / unit / step[:, None]
        basis, null = axes[:, resolved], axes[:, ~resolved]
    quantile = 0.99
    level = 1 - (1 - quantile) / 2
    record = {"method": DomainModel.METHOD + "; directions within single-precision rounding in the residual", "d": x.shape[1],
              "quantile": quantile, "k": 5, "seed": seed, "level": level, "holdout": holdout, "n_training": len(x),
              "n_fit": len(fitted), "n_held_out": len(held_out), "continuous": list(range(x.shape[1])), "categorical": {},
              "whitener": {"mean": mean, "constant": constant, "constant_tol": tolerance, "dim": basis.shape[1],
                           "dropped": null.shape[1], "scale": 1.0, "basis": basis, "null": null},
              "z_fit": (sample[:, active] - mean[active]) @ basis if active.any() else np.zeros((len(sample), 0)),
              "thresholds": {"mahalanobis": math.inf, "knn": math.inf, "residual": None}, "residual_floor": 0.0,
              "threshold_capped_at_held_out_max": False, "estimated_false_positive_rate": None, "false_positive_count": 0,
              "false_positive_tested": 0}
    model = DomainModel.from_dict(record)
    statistics = model.details(x[held_out])[0][2]
    rank, largest = math.ceil((len(held_out) + 1) * level), 0.0
    for name in ("mahalanobis", "knn", "residual"):
        value = float(np.sort(statistics[name])[rank - 1])
        if name != "residual" and value > 1e-9:  # zero for repeated discrete values
            largest = max(largest, allowance[name] / value)
        model.thresholds[name] = value + allowance[name] if name != "residual" or null.shape[1] else None
    if largest > LARGEST_ALLOWANCE:
        raise ValueError(f"rounding to single precision would raise a threshold by {largest:.0%}: the features vary too little compared "
                         "with their size; subtract a constant from them")
    return model, largest


def flagged_fraction(model, rows: int) -> dict:
    """The fraction of new events of the same population that the model flags. With n held-out events the fraction above the
    value of rank r follows Beta(n + 1 - r, r) for each statistic; ties make it smaller. A feature that is constant in the
    fitted rows flags an event with a value outside its range in all rows of the pattern; 3 / (rows + 1) is the 95% limit of that chance.
    Everything is added up, which is a bound whatever the correlation."""
    if model.holdout != "random":
        return {"expected_at_most": None, "limit_95": None,
                "reason": "several rows share a group; the number of independent held-out events is not known"}
    from scipy.special import betaincinv
    statistics = 2 * bool(model.white.dim) + bool(model.white.dropped)
    rank = math.ceil((model.n_held + 1) * model.level)
    above = model.n_held + 1 - rank
    constant = 3 * int(model.white.constant.sum()) / (rows + 1)
    limit = statistics * float(betaincinv(above, rank, 1 - 0.05 / statistics)) if statistics else 0.0
    return {"expected_at_most": min(1.0, statistics * above / (model.n_held + 1) + constant), "limit_95": min(1.0, limit + constant),
            "reason": None}


def write_domain_models(state: dict) -> dict:
    """Writes one file per modelled pattern. Returns domain_models (left out when no pattern was looked at) and
    domain_not_modelled for the run summary."""
    np, cfg, x, names = state["np"], state["cfg"], state["x"], state["cfg"]["features"]
    failure = None if cfg["domain_events"] else "domain_events is 0"
    if failure is None:
        try:
            from check_surrogate_domain import NumericalFailure
            from scipy.spatial import cKDTree  # noqa: F401  used by DomainModel
        except ImportError as exc:
            failure = f"a package is missing: {exc}"
    if failure:
        return {"domain_not_modelled": {"rows": state["n"], "patterns": [], "further_patterns": 0, "reason": failure}}
    seed = int(cfg["seed"]) % 2 ** 32
    patterns, infinite = missing_patterns(np, x)
    models, left_out = [], []
    if len(infinite):
        left_out.append({"missing_features": None, "rows": len(infinite), "reason": "an infinite value in single precision"})
    for number, (gone, rows) in enumerate(patterns):
        kept = [j for j in range(len(names)) if j not in set(gone)]
        entry = {"missing_features": [names[j] for j in gone], "rows": len(rows)}
        if not kept:
            left_out.append({**entry, "reason": "no feature has a value"})
            continue
        if len(rows) < MINIMUM_ROWS:
            left_out.append({**entry, "reason": f"fewer than {MINIMUM_ROWS} rows: the 1% threshold cannot be calibrated"})
            continue
        if number >= cfg["domain_max_patterns"]:
            left_out.append({**entry, "reason": f"not among the {cfg['domain_max_patterns']} most frequent patterns (domain_max_patterns)"})
            continue
        chosen = rows
        if len(rows) > cfg["domain_events"]:
            chosen = rows[np.sort(np.random.default_rng(seed).choice(len(rows), cfg["domain_events"], replace=False))]
        groups = [state["split_groups"][i] for i in chosen.tolist()]
        try:
            with np.errstate(over="ignore", invalid="ignore", divide="ignore"):  # a failure is recorded, not printed
                model, allowance = fit_domain_model(np, x[np.ix_(chosen, kept)],
                                                    lambda j: (float(x[rows, kept[j]].min()), float(x[rows, kept[j]].max())), seed,
                                                    groups if len(set(groups)) < len(groups) else None)
                content = json.dumps(model.to_dict(), separators=(",", ":"), allow_nan=False).encode()
        except (NumericalFailure, ValueError) as exc:
            left_out.append({**entry, "reason": f"the domain model could not be fitted: {exc}"})
            continue
        file = f"domain_model_{len(models)}.json"
        (state["out_dir"] / file).write_bytes(content)
        models.append({"missing_features": entry["missing_features"], "features": [names[j] for j in kept], "file": file,
                       "sha256": "sha256:" + hashlib.sha256(content).hexdigest(), "rows": len(rows), "events": len(chosen),
                       "seed": seed, "held_out_events": model.n_held, "flagged_fraction": flagged_fraction(model, len(rows)),
                       "dropped_directions": model.white.dropped, "constant_features": int(model.white.constant.sum()),
                       "rounding_allowance": allowance})
    return {"domain_models": models, "domain_not_modelled": {
        "rows": sum(e["rows"] for e in left_out), "patterns": left_out[:20], "further_patterns": len(left_out[20:]), "reason": None}}


# ---------------------------------------------------------------- what a new sample is compared with

def rounded_sentinels(state: dict) -> dict:
    """Features that hold their declared sentinel rounded to single precision: the trainer compares exactly and took these
    values for numbers."""
    np, cfg, found = state["np"], state["cfg"], {}
    for j, name in enumerate(cfg["features"]):
        if name not in cfg["missing_values"]:
            continue
        declared = float(cfg["missing_values"][name])
        with np.errstate(over="ignore"):
            stored = float(np.float32(declared))
        if stored != declared and math.isfinite(stored) and (rows := int((state["x"][:, j] == stored).sum())):
            found[name] = {"declared": declared, "stored": stored, "rows": rows}
    for name, value in found.items():
        text = (f"feature {name!r}: {value['rows']} rows hold {value['stored']!r}, the sentinel {value['declared']!r} rounded to single "
                "precision. They were trained as ordinary values, not as missing ones. Store the column as float64, or declare the "
                "rounded value in missing_values")
        state["warnings"].append(text)
        print(f"WARNING: {text}", file=sys.stderr)
    return found


def add_sample_records(state: dict) -> None:
    """The fields of the run summary with which apply_bdt.py judges a new sample; the domain models also go to stdout."""
    np, cfg, x = state["np"], state["cfg"], state["x"]
    rounded, domain = rounded_sentinels(state), write_domain_models(state)
    state["summary_additions"].update(
        id_column={"name": cfg["id"], "kind": "column"} if cfg.get("id") else {"name": None, "kind": "row-number"},
        rounds_per_fold=[m["rounds"] for m in state["models"]],
        training_sample_kind=cfg.get("training_sample_kind"),
        missing_rates={f: int(state["n"] - np.isfinite(x[:, j]).sum()) / state["n"] for j, f in enumerate(cfg["features"])},
        **({"rounded_sentinels": rounded} if rounded else {}), **domain)
    state["result_additions"]["domain_check"] = {
        "models": [{k: m[k] for k in ("missing_features", "rows", "events", "held_out_events", "flagged_fraction", "dropped_directions",
                                      "constant_features", "rounding_allowance")}
                   for m in domain.get("domain_models", [])], "not_modelled": domain["domain_not_modelled"]}


# ---------------------------------------------------------------- stages

def keep_manifest(path: Path, out_dir: Path) -> None:
    """Refuses a manifest of the user that this run would replace or remove, also through a link."""
    for written in sorted(out_dir.iterdir()) if out_dir.is_dir() else ():
        if RUN_FILE.fullmatch(written.name) and written.exists() and written.samefile(path):
            raise InputError(f"fold_manifest {path} is {written}, a file that this run writes: it would be lost. Copy the manifest to another "
                             "folder, or choose another --out-dir")


def open_output(args, state: dict) -> None:
    out_dir = Path(args.out_dir)
    if (manifest := state["cfg"].get("fold_manifest")) is not None:
        keep_manifest(manifest.path, out_dir)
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
    add_sample_records(state)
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
