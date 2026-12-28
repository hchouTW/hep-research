#!/usr/bin/env python3
"""Check a training table before any model is trained: sentinel values, constant or class-only features, leakage and
duplicated events, in one report. The table is not changed: nothing is repaired or dropped.
Method and advice: <plugin root>/skills/hep-ml/references/ml-analysis-training-and-data.md, "Input checks before training".

Checks (names for --skip):
  sentinels    default values in a feature, by three rules on its exact values. usual-default: nines (-999, 9999, -998),
               -1 below a feature that is never negative, or the limit of a number type, repeated and outside the range of the
               rest. far-spike: a repeated value further from the rest (5 or more values) than the rest is wide. repeated-extreme and
               repeated-value: a value at least --spike-ratio times as frequent as the 20 values next to it, in a feature with
               50 or more distinct values; a feature with only whole numbers is tested at its maximum only, since small counts
               repeat by nature. "Repeated" is --min-fraction of the rows, and at least 10. NaN and infinity are reported too.
  constant     features with one value; class-only: features constant within one class (or missing there) while the others vary so
               much that chance gives this with a probability below 1e-6.
  features     AUC of every single feature, and of "is missing", one class against the rest. 1 - AUC counts as well.
               Flagged from --max-feature-auc on.
  keys         an event key in several groups, or a group in several splits.
  duplicates   rows with equal values in all features (128-bit content hash) under different event keys; without
               --event-column every row is an event. Only contents with a value that no other content has count, in a feature
               most of whose values are unique; without such a feature, or with fewer than 40% distinct rows, the check cannot run.
  permuted     training on permuted labels must give AUC 0.5. The classifier is the nearest neighbour in the feature ranks,
               because it memorizes: with a share q of rows that have a copy in the training folds its AUC is 1/2 + q/2. Folds hold
               whole groups. Whole groups are permuted if each has one class, otherwise whole events over the sample, never
               within groups. Mean of the per-fold AUCs over --permutations; flagged above 0.51 and 3 standard errors.
  split        can a classifier tell one split from the others by the features? With --split-column or --split-manifest.
  source       the same for the source files, only within one class and one declared process. Without --process-column it is
               reported and does not enter the verdict: files of different processes differ for good reason.
               split and source use split_test of domain_shift_report.py: trained on half of the groups, tested on the other half,
               variance from the groups. The tests that enter the verdict share --alpha equally. A source that is itself one
               group gives no verdict.
Declared values: --missing-values FEATURE=VALUE (or *=VALUE, also nan) are taken out before the other checks, and enter the split tests
as the feature mean plus an indicator; --real-values FEATURE=VALUE are kept and are no finding.
Groups: --group-column, else --event-column, else each row. Keys are compared as in check_split_integrity.py. Event
weights enter as |w| in the AUC of single features and in the split tests; the other checks count rows.
Not seen: a leak through a combination of features that no single feature shows and that the split tests do not cover; near-duplicates;
a sentinel inside the range of a feature of small whole numbers.

Input: one or more tables (.csv, .npz, .parquet, .root) with the same columns. Do not pass observed data of a blinded region.
Output: one JSON object on stdout, also in --out: status, status_label, verdict (problems-found, no-problem-found, inconclusive), findings, checks
(one record each, with status ok, found, reported-only, not-run and its reason, not-requested or skipped), inputs, defaults_used, rows, classes.
Exit codes: 0 every requested check ran and found nothing; 1 something was found; 2 bad input; 3 a requested check could
not run and nothing was found, or a package is missing.
Run: python3 <plugin root>/skills/hep-ml/scripts/check_training_inputs.py --events FILE --label-column COLUMN
  [--group-column RUN] [--event-column RUN,EVENT] [--weight-column W] [--source-column FILE --process-column PROCESS]
  [--split-manifest SPLITS.json | --split-column SPLIT] [--missing-values '*=-999'] [--real-values iso=0]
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
import math
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # importing siblings and plugin packages leaves no __pycache__ (F-10)
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # the plugin root
from core.status import add_status_argument, exit_code  # noqa: E402

for _folder in (Path(__file__).resolve().parent, Path(__file__).resolve().parents[1] / "assets"):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))
import table_reader  # noqa: E402
from check_split_integrity import RESERVED_KEYS, canonical_key, is_null_group  # noqa: E402

CHECKS = ("sentinels", "constant", "features", "keys", "duplicates", "permuted", "split", "source")
MAX_CLASSES = 50          # more distinct labels are no class labels
MIN_REPEATS = 10          # rows that make a value "repeated", whatever --min-fraction says
NEIGHBOURS = 10           # distinct values on each side a repeated value is compared with
MIN_DISTINCT = 50         # distinct values a feature needs for that comparison
CHANCE = 1e-6             # probability below which a feature constant within one class is no accident
PERMUTED_TOLERANCE = 0.01  # excess of the permuted-label AUC over 0.5 that counts
MIN_DISTINCT_ROWS = 0.4   # share of distinct rows below which equal rows say nothing (a table given twice has 0.5)
EXAMPLES = 10             # event keys listed per finding
NINES = re.compile(r"-?9{2,}[0-9]?(\.9+)?")
TYPE_LIMITS = (2.0 ** 31 - 1, -2.0 ** 31, 2.0 ** 32 - 1, 2.0 ** 63, -2.0 ** 63, 3.4028234663852886e38, -3.4028234663852886e38,
               1.7976931348623157e308, -1.7976931348623157e308)
INSTALL = "pip install 'numpy>=2.4,<3' 'scipy>=1.17,<2'"


class InputError(ValueError):
    """Bad input: exit 2."""


class JsonArgumentParser(argparse.ArgumentParser):
    """argparse that also prints the reason as JSON on stdout: exit 2 = invalid input."""

    def error(self, message):
        print(json.dumps({"status": "rejected", "error": message}, indent=1))
        self.print_usage(sys.stderr)
        self.exit(2, f"{self.prog}: error: {message}\n")


# ---------------------------------------------------------------- input

def names(text: str | None) -> list[str]:
    return [n.strip() for n in text.split(",") if n.strip()] if text else []


def declared_values(items, features, option: str) -> dict[str, list[float]]:
    """{feature: values} of FEATURE=VALUE options; * stands for every feature."""
    out = {f: [] for f in features}
    for item in items or []:
        name, equals, text = item.rpartition("=")
        try:
            value = float(text)
        except ValueError:
            equals = ""
        if not equals or (name != "*" and name not in out):
            raise InputError(f"{option} {item!r}: need FEATURE=NUMBER with a feature of the table, or *=NUMBER")
        for feature in features if name == "*" else [name]:
            out[feature].append(value)
    return out


def key_texts(np, column, name: str, case_sensitive: bool):
    """The comparison form of every key of a column (check_split_integrity.canonical_key). An empty key is refused."""
    distinct, codes = np.unique(column, return_inverse=True)
    texts = []
    for value in distinct.tolist():
        if is_null_group(value):
            row = int(np.argmax(codes == len(texts))) + 1
            raise InputError(f"column {name!r}, row {row}: empty key {value!r}")
        texts.append(canonical_key(value, case_sensitive))
    return np.array(texts, dtype=np.str_)[codes.ravel()]


def load(np, args) -> dict:
    """The features (rows by features, float64) and the key columns as text, of all files in the order given."""
    keys = {"label": [args.label_column], "group": names(args.group_column), "event": names(args.event_column),
            "process": names(args.process_column), "source": names(args.source_column), "split": names(args.split_column)}
    named = [c for columns in keys.values() for c in columns]
    header = table_reader.table_columns(args.events[0], tree=args.tree)
    ignored = names(args.ignore_columns)
    features = names(args.features) or [c for c in header if c not in {*named, *ignored, args.weight_column}]
    unknown = [c for c in [*features, *ignored, *named] if c not in header]
    if unknown:
        raise InputError(f"column(s) {unknown} not found (the table has {header})")
    if not features or len(set(features)) != len(features):
        raise InputError("need at least one feature column, each named once")
    if set(features) & {args.label_column, args.weight_column}:
        raise InputError("the label or weight column is also a feature")
    wanted = list(dict.fromkeys([*features, *([args.weight_column] if args.weight_column else []), *named]))
    parts = []
    for path in args.events:
        if set(table_reader.table_columns(path, tree=args.tree)) != set(header):
            raise InputError(f"{path}: other columns than {args.events[0]}")
        numeric = [c for c in wanted if c in features or c == args.weight_column]
        parts.append(table_reader.read_table(path, numeric, tree=args.tree))
        shapes = {c: a.shape for c, a in parts[-1].items() if a.ndim != 1 or a.dtype == object}
        if shapes:
            raise InputError(f"{path}: {sorted(shapes)} have no single number per row; name the flat features with --features")
        stored = table_reader.read_table(path, named, as_stored=named, tree=args.tree)
        exact = {args.label_column, *keys["process"]}  # two classes may differ by case only
        parts[-1]["_keys"] = {c: key_texts(np, a, c, args.case_sensitive or c in exact) for c, a in stored.items()}
    rows = [len(p[features[0]]) for p in parts]
    if not sum(rows):
        raise InputError("the table has no rows")
    X = np.empty((sum(rows), len(features)))
    for j, feature in enumerate(features):
        X[:, j] = np.concatenate([p.pop(feature) if feature not in named else p[feature] for p in parts])

    def key(columns):
        texts = [np.concatenate([p["_keys"][c] for p in parts]) for c in columns]
        if len(texts) < 2:
            return texts[0] if texts else None
        return np.array([json.dumps(list(t)) for t in zip(*(t.tolist() for t in texts))])
    out = {"features": features, "X": X, **{name: key(columns) for name, columns in keys.items()}}
    if out["source"] is None and len(parts) > 1:
        out["source"] = np.repeat([f"file {i}: {Path(p).name}" for i, p in enumerate(args.events)], rows)
    out["w"] = np.ones(len(X))
    if args.weight_column:
        out["w"] = np.concatenate([p[args.weight_column] for p in parts])
        if not np.isfinite(out["w"]).all():
            raise InputError(f"column {args.weight_column!r}: non-finite weights")
        out["w"] = np.abs(out["w"])
    return out


def manifest_split(np, path, event, case_sensitive: bool):
    """The split of every row by its event key, as text; "" for a key that the manifest does not list."""
    if event is None:
        raise InputError("--split-manifest needs --event-column, the ids of the manifest")
    try:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise InputError(f"cannot read {path}: {exc}") from exc
    if not isinstance(payload, dict):
        raise InputError(f"{path}: not a split manifest")
    where = {}
    for name, ids in payload.items():
        if name in RESERVED_KEYS:
            continue
        if not isinstance(ids, list):
            raise InputError(f"{path}: split {name!r} is not a list of ids")
        for i in ids:
            key = canonical_key(i, case_sensitive)
            if where.setdefault(key, name) != name:
                raise InputError(f"{path}: id {key!r} is in the splits {where[key]!r} and {name!r}; run check_split_integrity.py")
    distinct, codes = np.unique(event, return_inverse=True)
    out = np.array([where.get(k, "") for k in distinct.tolist()], dtype=np.str_)[codes.ravel()]
    if (out == "").all():
        raise InputError(f"{path}: none of its ids is an event key of the table")
    return out


# ---------------------------------------------------------------- values of single features

def usual_default(value: float, low: float, high: float, distinct_rest: int) -> bool:
    """A value that programs write for "not there", outside the range [low, high] of the other values."""
    if low <= value <= high:
        return False
    if value == -1:
        return low >= 0 and distinct_rest >= 3  # not a charge or a flag of -1 and 1
    if any(math.isclose(value, limit, rel_tol=1e-6) for limit in TYPE_LIMITS):
        return True
    if not NINES.fullmatch(f"{value:.10g}"):
        return False
    gap = low - value if value < low else value - high
    return value < 0 <= low or gap >= 0.1 * (high - low)


def sentinel_values(np, values, real, min_count: int, ratio: float) -> list[tuple[str, float, int]]:
    """(rule, value, rows) of the suspected default values among finite values."""
    distinct, counts = np.unique(values, return_counts=True)
    n = len(distinct)
    if n < 2:
        return []
    nines = np.array([False] * n)
    for i in np.flatnonzero((counts >= 2) & (np.abs(distinct) >= 90)):
        nines[i] = NINES.fullmatch(f"{distinct[i]:.10g}") is not None
    frequent = (counts >= min_count) & (counts >= ratio * np.median(counts))
    suspects = frequent | nines
    candidates = np.flatnonzero((counts >= min_count) | nines | ((counts >= 2) & (np.abs(distinct) >= 2.0 ** 31 - 1)))
    if len(candidates) > 1000:  # a rounded feature: every value repeats; only those that stand out can be spikes
        candidates = np.flatnonzero(suspects | (np.isin(np.arange(n), [0, n - 1]) & (counts >= min_count)))
    out = []
    for i in candidates:
        value, count = float(distinct[i]), int(counts[i])
        if value in real:
            continue
        keep = ~suspects
        keep[i] = False
        if keep.sum() < 3:
            keep = ~nines
            keep[i] = False
        rest = distinct[keep]
        if not len(rest):
            continue
        low, high = float(rest[0]), float(rest[-1])
        if usual_default(value, low, high, len(rest)) and (value != -1 or count >= min_count):
            out.append(("usual-default", value, count))
        elif count < min_count:
            continue
        elif len(rest) >= 5 and np.abs(rest - value).min() > high - low:
            out.append(("far-spike", value, count))
        elif n >= MIN_DISTINCT:
            extreme = i in (0, n - 1)
            if (rest == np.floor(rest)).all() and i != n - 1:
                continue
            near = np.concatenate([counts[max(0, i - NEIGHBOURS):i], counts[i + 1:i + 1 + NEIGHBOURS]])
            if count >= ratio * np.median(near):
                out.append(("repeated-extreme" if extreme else "repeated-value", value, count))
    return out


def sentinels(np, sample, classes, args) -> dict:
    findings, X = [], sample["X"]
    min_count = max(MIN_REPEATS, math.ceil(args.min_fraction * len(X)))
    for j, feature in enumerate(sample["features"]):
        column, missing = X[:, j], sample["missing"][:, j]
        found = [("nonfinite", mark, column == value if value == value else np.isnan(column))
                 for mark, value in (("nan", math.nan), ("inf", math.inf), ("-inf", -math.inf))]
        found = [(rule, mark, rows & ~missing) for rule, mark, rows in found]
        values = column[np.isfinite(column) & ~missing]
        found += [(rule, value, (column == value) & ~missing)
                  for rule, value, _ in sentinel_values(np, values, sample["real"][feature], min_count, args.spike_ratio)]
        for rule, value, rows in found:
            if rows.any():
                findings.append({"feature": feature, "rule": rule, "value": value, "rows": int(rows.sum()),
                                 "fraction": float(rows.mean()),
                                 "fraction_per_class": {c: float(rows[of_class].mean()) for c, of_class in classes.items()}})
    return {"min_rows": min_count, "findings": findings}


def constant_features(np, sample, classes) -> dict:
    findings = []
    for j, feature in enumerate(sample["features"]):
        column = np.where(np.isfinite(sample["X"][:, j]) & ~sample["missing"][:, j], sample["X"][:, j], np.nan)

        def same(value, rows):
            return np.isnan(rows) if np.isnan(value) else rows == value
        if same(column[0], column).all():
            findings.append({"feature": feature, "rule": "constant", "value": number_or_null(column[0])})
            continue
        for name, of_class in classes.items():
            inside, outside = column[of_class], column[~of_class]
            if len(inside) < MIN_REPEATS or not same(inside[0], inside).all():
                continue
            differ = 1 - float(same(inside[0], outside).mean())
            if differ == 1 or len(inside) * math.log1p(-differ) < math.log(CHANCE):
                findings.append({"feature": feature, "rule": "class-only", "class": name, "value": number_or_null(inside[0]),
                                 "rows": len(inside), "fraction_with_another_value_elsewhere": differ})
    return {"findings": findings}


def number_or_null(value):
    return float(value) if math.isfinite(value) else None


def rank_auc(np, values, positive, w) -> float | None:
    """P(value of a positive row > value of another row), ties half, weights w >= 0; None if a side has no weight."""
    codes = np.unique(values, return_inverse=True)[1].ravel()
    above, below = np.bincount(codes, w * positive), np.bincount(codes, w * ~positive)
    if not (above.sum() > 0 and below.sum() > 0):
        return None
    return float(np.sum(above * (np.cumsum(below) - below / 2)) / (above.sum() * below.sum()))


def single_features(np, sample, classes, args) -> dict:
    """The strongest class of every feature. Two classes are one question, so the first is left out."""
    table, findings = [], []
    questions = list(classes.items())[1:] if len(classes) == 2 else list(classes.items())
    for j, feature in enumerate(sample["features"]):
        there = np.isfinite(sample["X"][:, j]) & ~sample["missing"][:, j]
        columns = [(feature, sample["X"][there, j], there)]
        if not there.all() and there.any():
            columns.append((f"{feature} is missing", (~there).astype(float), np.ones(len(there), dtype=bool)))
        for name, values, rows in columns:
            aucs = {c: rank_auc(np, values, of_class[rows], sample["w"][rows]) for c, of_class in questions}
            aucs = {c: a for c, a in aucs.items() if a is not None}
            if not aucs:
                continue
            strongest = max(aucs, key=lambda c: abs(aucs[c] - 0.5))
            table.append({"feature": name, "auc": aucs[strongest], "class": strongest})
            if max(aucs[strongest], 1 - aucs[strongest]) >= args.max_feature_auc:
                findings.append({**table[-1], "rule": "implausibly-strong", "limit": args.max_feature_auc})
    table.sort(key=lambda r: -abs(r["auc"] - 0.5))
    return {"single_feature_auc": table, "findings": findings}


# ---------------------------------------------------------------- keys and copies

def spread_keys(np, keys, over) -> list[str]:
    """The keys that occur with more than one value of over."""
    codes = np.unique(keys, return_inverse=True)[1].ravel()
    pairs = np.unique(np.stack([codes, np.unique(over, return_inverse=True)[1].ravel()]), axis=1)
    several = np.flatnonzero(np.bincount(pairs[0]) > 1)
    return np.unique(keys)[several].tolist()


def key_overlaps(np, sample) -> dict:
    findings, ran = [], []
    for rule, inner, outer in (("event-in-several-groups", "event", "group"), ("group-in-several-splits", "group", "split"),
                               ("event-in-several-splits", "event", "split")):
        if sample[inner] is None or sample[outer] is None:
            continue
        ran.append(rule)
        rows = sample[outer] != ""
        found = spread_keys(np, sample[inner][rows], sample[outer][rows]) if rows.any() else []
        if found:
            findings.append({"rule": rule, "number": len(found), "examples": found[:EXAMPLES]})
    if not ran:
        return {"status": "not-requested", "needs": "two of --event-column, --group-column and a split"}
    return {"compared": ran, "findings": findings}


def duplicated_events(np, sample) -> dict:
    X = np.where(sample["missing"], np.nan, sample["X"]) + 0.0  # -0.0 and 0.0 are one value
    X[np.isnan(X)] = np.nan  # and all NaN one bit pattern
    digests = np.frombuffer(b"".join(hashlib.blake2b(row.tobytes(), digest_size=16).digest() for row in X), "u8").reshape(-1, 2)
    order = np.lexsort(digests.T)
    codes = np.empty(len(X), dtype=int)
    codes[order] = np.concatenate([[0], np.cumsum((digests[order[1:]] != digests[order[:-1]]).any(axis=1))])
    first, counts = np.unique(codes, return_index=True, return_counts=True)[1:]
    telling = np.zeros(len(first), dtype=bool)  # contents with a value that no other content has, in a fine feature
    fine = []
    for j, feature in enumerate(sample["features"]):
        value_codes, rows = np.unique(X[first, j], return_inverse=True, return_counts=True)[1:]
        alone = (rows[value_codes.ravel()] == 1) & ~np.isnan(X[first, j])
        if alone.mean() >= 0.5:
            fine.append(feature)
            telling |= alone
    if not fine or len(first) < MIN_DISTINCT_ROWS * len(X):
        return {"status": "not-run", "reason": "features-too-coarse", "detail": "no feature has mostly unique values, or most rows "
                "repeat another one, so equal rows are expected by chance"}
    repeated = (counts > 1) & telling
    rows = np.flatnonzero(repeated[codes])
    if sample["event"] is None:
        several = repeated
    else:
        pairs = np.unique(np.stack([codes[rows], np.unique(sample["event"][rows], return_inverse=True)[1].ravel()]), axis=1)
        several = np.bincount(pairs[0], minlength=len(first)) > 1
    rows_found = np.flatnonzero(several[codes])
    out = {"rows_repeated_under_one_event_key": int(len(rows) - len(rows_found)), "unique_features": fine, "findings": []}
    if len(rows_found):
        order = rows_found[np.argsort(codes[rows_found], kind="stable")]
        groups = sorted(np.split(order, np.flatnonzero(np.diff(codes[order])) + 1), key=lambda g: g[0])
        finding = {"rule": "equal-features-under-different-events", "contents": len(groups), "rows": len(order),
                   "fraction": len(order) / len(X),
                   "contents_with_several_classes": sum(len(set(sample["label"][g].tolist())) > 1 for g in groups),
                   "examples": [{"rows": [int(r) + 1 for r in g[:EXAMPLES]],
                                 "events": None if sample["event"] is None else sample["event"][g[:EXAMPLES]].tolist()}
                                for g in groups[:EXAMPLES]]}
        if sample["split"] is not None:
            finding["contents_in_several_splits"] = sum(len(set(sample["split"][g].tolist()) - {""}) > 1 for g in groups)
        out["findings"].append(finding)
    return out


# ---------------------------------------------------------------- permuted labels

def nearest_rows(np, X, train, tested):
    """Index into train of the nearest training row of every tested row (Euclidean, brute force in blocks)."""
    A, squares = X[train], (X[train] ** 2).sum(axis=1)
    out = np.empty(len(tested), dtype=int)
    for start in range(0, len(tested), 1000):
        B = X[tested[start:start + 1000]]
        out[start:start + 1000] = np.argmin(squares - 2 * (B @ A.T), axis=1)
    return train[out]


def permuted_labels(np, labels, units, rng):
    """New labels per row: every unit takes the labels of another one, in random order and repeated or cut to its size.

    For units of one class this is a permutation of the labels of whole units. Labels never depend on the features."""
    n_units = int(units.max()) + 1
    order = np.lexsort((rng.random(len(units)), units))  # the rows of each unit together, in random order
    sizes = np.bincount(units, minlength=n_units)
    starts = np.cumsum(sizes) - sizes
    place = np.empty(len(units), dtype=int)
    place[order] = np.arange(len(units)) - starts[units[order]]  # number of the row within its unit
    donor = rng.permutation(n_units)[units]
    return labels[order][starts[donor] + place % sizes[donor]]


def balanced_auc(np, found, true, n_classes: int) -> float | None:
    """Mean over the classes present of the AUC of the flag "this class was found"; None if only one is present."""
    table = np.bincount(true * n_classes + found, minlength=n_classes ** 2).reshape(n_classes, n_classes)
    of_class, hits, called = table.sum(axis=1), np.diag(table), table.sum(axis=0)
    there = of_class > 0
    if there.sum() < 2:
        return None
    right = hits[there] / of_class[there]
    wrong = (called - hits)[there] / (of_class.sum() - of_class[there])
    return float(np.mean((1 + right - wrong) / 2))


def permutation_probe(np, sample, args) -> dict:
    from scipy.stats import rankdata
    rng = np.random.default_rng([args.seed, 1])

    def codes_of(keys):
        return np.arange(len(sample["X"])) if keys is None else np.unique(keys, return_inverse=True)[1].ravel()
    events = codes_of(sample["event"])
    labels, groups = codes_of(sample["label"]), events if sample["group"] is None else codes_of(sample["group"])
    if len(events) > args.max_probe_rows:  # whole events at random; every group stays represented by its share
        size, order = np.bincount(events), rng.permutation(int(events.max()) + 1)
        chosen = np.zeros(len(size), dtype=bool)
        chosen[order[np.cumsum(size[order]) <= args.max_probe_rows]] = True
        rows = chosen[events]
        events, labels, groups = (np.unique(c[rows], return_inverse=True)[1].ravel() for c in (events, labels, groups))
    else:
        rows = np.ones(len(events), dtype=bool)
    out = {"rows_used": int(rows.sum())}
    if out["rows_used"] < 2:
        return {**out, "status": "not-run", "reason": "too-few-rows"}
    n_classes, n_groups = int(labels.max()) + 1, int(groups.max()) + 1
    pairs = np.unique(np.stack([groups, labels]), axis=1)
    pure = len(pairs[0]) == n_groups and n_groups < len(groups)
    units = groups if pure else events
    out.update({"permuted_units": "groups" if pure and sample["group"] is not None else "events", "units": int(units.max()) + 1, "folds": args.folds,
                "permutations": args.permutations, "tolerance": PERMUTED_TOLERANCE})
    per_class = np.bincount(np.unique(np.stack([units, labels]), axis=1)[1], minlength=n_classes)
    if n_classes < 2 or per_class.min() < 2 or n_groups < args.folds:
        return {**out, "status": "not-run", "reason": "too-few-groups"}
    X = sample["X"][rows]
    X = np.where(np.isnan(X) | sample["missing"][rows], -np.inf, X)
    X = np.column_stack([rankdata(x) for x in X.T]) / len(X)
    fold = (rng.permutation(n_groups) % args.folds)[groups]
    neighbours = []
    for k in range(args.folds):
        tested, train = np.flatnonzero(fold == k), np.flatnonzero(fold != k)
        neighbours.append((tested, nearest_rows(np, X, train, tested)))
    means = []
    for _ in range(args.permutations):
        shuffled = permuted_labels(np, labels, units, rng)
        aucs = [balanced_auc(np, shuffled[near], shuffled[tested], n_classes) for tested, near in neighbours]
        aucs = [a for a in aucs if a is not None]
        if aucs:
            means.append(float(np.mean(aucs)))
    if len(means) < 2:
        return {**out, "status": "not-run", "reason": "too-few-groups"}
    auc, error = float(np.mean(means)), float(np.std(means, ddof=1) / math.sqrt(len(means)))
    out.update({"auc": auc, "auc_se": error, "auc_spread": float(np.std(means, ddof=1)), "findings": []})
    if auc > 0.5 + PERMUTED_TOLERANCE and auc > 0.5 + 3 * error:
        out["findings"].append({"rule": "permuted-labels-are-learned", "auc": auc, "auc_se": error,
                                "implied_share_of_rows_with_a_copy": 2 * auc - 1})
    return out


# ---------------------------------------------------------------- split and source

def split_test(*arguments, **options) -> dict | None:
    """domain_shift_report.split_test, or None when the installed copy does not have it."""
    try:
        from domain_shift_report import split_test as run_test
    except ImportError:
        return None
    return run_test(*arguments, **options)


def test_columns(np, sample, rows, pairs):
    """Finite, varying columns for a split test: a missing value becomes the mean of the feature, with an indicator column."""
    columns, column_names = [], []
    for j, feature in enumerate(sample["features"]):
        x = sample["X"][rows, j]
        there = np.isfinite(x) & ~sample["missing"][rows, j]
        if there.any():
            columns.append(np.where(there, x, x[there].mean()))
            column_names.append(feature)
        if not there.all():
            columns.append((~there).astype(float))
            column_names.append(f"{feature} is missing")
    varying = [i for i, x in enumerate(columns) if x.min() < x.max()]
    column_names = [column_names[i] for i in varying]
    if pairs != "all":
        pairs = [(column_names.index(a), column_names.index(b)) for a, b in pairs if {a, b} <= set(column_names)]
    return np.column_stack([columns[i] for i in varying]) if varying else None, column_names, pairs


def one_against_rest(np, sample, inside, rest, alpha, args) -> dict:
    """The split test of the rows inside (target) against rest (reference)."""
    rows = np.concatenate([rest, inside])
    X, column_names, pairs = test_columns(np, sample, rows, args.pair_list)
    if X is None:
        return {"status": "not-run", "reason": "no-varying-feature"}
    keys = sample["group"] if sample["group"] is not None else sample["event"]
    n, w = len(rest), sample["w"][rows]
    if not (w[:n].sum() > 0 and w[n:].sum() > 0):
        return {"status": "not-run", "reason": "no-weight"}
    result = split_test(X[:n], w[:n], None if keys is None else keys[rest], X[n:], w[n:], None if keys is None else keys[inside],
                        alpha=alpha, seed=args.seed, classifier=args.classifier, pairs=pairs, same_group_kind=True)
    if result is None:
        return {"status": "not-run", "reason": "split-test-not-installed"}
    return {**result, "columns": column_names}


def split_questions(np, sample) -> list[dict]:
    known = np.flatnonzero(sample["split"] != "")
    splits = np.unique(sample["split"][known]).tolist()
    chosen = splits[1:] if len(splits) == 2 else splits
    return [{"split": s, "inside": known[sample["split"][known] == s], "rest": known[sample["split"][known] != s]}
            for s in chosen] if len(splits) > 1 else []


def source_questions(np, sample) -> list[dict]:
    """Every source against the others of the same class and process."""
    process_names = np.full(len(sample["X"]), "") if sample["process"] is None else sample["process"]
    keys = sample["group"] if sample["group"] is not None else sample["event"]
    out = []
    for label, name in sorted(set(zip(sample["label"].tolist(), process_names.tolist()))):
        rows = np.flatnonzero((sample["label"] == label) & (process_names == name))
        sources = np.unique(sample["source"][rows]).tolist()
        for source in (sources[1:] if len(sources) == 2 else sources if len(sources) > 1 else []):
            inside = sample["source"][rows] == source
            question = {"class": label, "process": name or None, "source": source, "inside": rows[inside], "rest": rows[~inside]}
            if keys is not None and min(len(np.unique(keys[question[side]])) for side in ("inside", "rest")) < 2:
                question["reason"] = "source-is-the-group"
            out.append(question)
    return out


def recognition(np, sample, questions, alpha, args, rule: str) -> dict:
    """The split tests of one check; the caller has divided alpha."""
    tests, findings, not_run = [], [], []
    for question in questions:
        about = {k: v for k, v in question.items() if k not in ("inside", "rest", "reason")}
        if "reason" in question:
            result = {"status": "not-run", "reason": question["reason"]}
        else:
            result = one_against_rest(np, sample, question["inside"], question["rest"], alpha, args)
        tests.append({**about, "result": result})
        if result["status"] != "ok":
            not_run.append({**about, "reason": result["reason"]})
        elif result["rejects"]:
            findings.append({"rule": rule, **about, "auc": result["auc"], "auc_se": result["auc_se"], "p": result["p"]})
    return {"tests": tests, "findings": findings, "tests_not_run": not_run}


# ---------------------------------------------------------------- report

def recognition_checks(np, sample, args) -> dict:
    """The checks split and source. Those that enter the verdict share alpha; tests that are only reported do not take part."""
    skipped, questions = names(args.skip), {}
    for check, asked, needs in (("split", split_questions, "--split-column or --split-manifest"),
                                ("source", source_questions, "--source-column, or several files")):
        if check not in skipped:
            questions[check] = {"status": "not-requested", "needs": needs} if sample[check] is None else asked(np, sample)
    reported = {"source"} if sample["process"] is None else set()
    entering = [q for check, asked in questions.items() if isinstance(asked, list) and check not in reported for q in asked]
    out = {}
    for check, asked in questions.items():
        if not isinstance(asked, list):
            out[check] = asked
            continue
        if len(asked) > args.max_tests:
            out[check] = {"status": "not-run", "reason": "too-many-tests", "tests_wanted": len(asked)}
            continue
        shared = len(asked) if check in reported else len(entering)
        out[check] = {"alpha_per_test": args.alpha / shared if shared else None,
                      **recognition(np, sample, asked, args.alpha / max(shared, 1), args, f"{check}-recognized-from-features")}
        if check == "split":
            out[check]["rows_without_split"] = int((sample["split"] == "").sum())
        if not asked and check == "split":
            out[check].update(status="not-run", reason="only-one-split")
        elif not asked:
            out[check]["note"] = "no class and process with several sources"
        if check in reported:
            out[check]["status"] = "reported-only"
            out[check]["note"] = "no --process-column: files may differ because their processes do"
    return out


def check_table(np, args) -> tuple[str, dict]:
    sample = load(np, args)
    if args.split_manifest:
        sample["split"] = manifest_split(np, args.split_manifest, sample["event"], args.case_sensitive)
    features = sample["features"]
    declared = declared_values(args.missing_values, features, "--missing-values")
    sample["real"] = declared_values(args.real_values, features, "--real-values")
    sample["missing"] = np.zeros(sample["X"].shape, dtype=bool)
    for j, feature in enumerate(features):
        for value in declared[feature]:
            sample["missing"][:, j] |= np.isnan(sample["X"][:, j]) if math.isnan(value) else sample["X"][:, j] == value
    pairs = args.pairs
    if pairs != "all":
        pairs = [] if pairs == "none" else [tuple(names(p.replace(":", ","))) for p in names(pairs)]
        if any(len(p) != 2 or p[0] == p[1] or not set(p) <= set(features) for p in pairs):
            raise InputError(f"--pairs {args.pairs!r}: need all, none, or A:B,A:C with two different features")
    args.pair_list = pairs
    class_names, sizes = np.unique(sample["label"], return_counts=True)
    if not 2 <= len(class_names) <= MAX_CLASSES:
        raise InputError(f"column {args.label_column!r} has {len(class_names)} distinct labels; need 2 to {MAX_CLASSES} classes")
    classes = {c: sample["label"] == c for c in class_names.tolist()}
    table_checks = {"sentinels": lambda: sentinels(np, sample, classes, args), "constant": lambda: constant_features(np, sample, classes),
                    "features": lambda: single_features(np, sample, classes, args), "keys": lambda: key_overlaps(np, sample),
                    "duplicates": lambda: duplicated_events(np, sample), "permuted": lambda: permutation_probe(np, sample, args)}
    skipped = names(args.skip)
    checks = {name: check() for name, check in table_checks.items() if name not in skipped}
    checks.update(recognition_checks(np, sample, args))
    findings, not_run = [], []
    for name in CHECKS:
        record = checks.setdefault(name, {"status": "skipped"})
        if "status" not in record:
            record["status"] = "found" if record["findings"] else "not-run" if record.get("tests_not_run") else "ok"
            findings += [{"check": name, **f} for f in record["findings"]]
        if record["status"] == "not-run" or (record["status"] == "found" and record.get("tests_not_run")):
            not_run.append({"check": name, "reason": record.get("reason") or record["tests_not_run"][0]["reason"]})
    status, verdict = (("failed", "problems-found") if findings else ("incomplete", "inconclusive") if not_run else
                       ("ok", "no-problem-found"))
    return status, {"verdict": verdict, "findings": findings, "not_run": not_run,
                    "rows": len(sample["X"]), "features": features, "classes": dict(zip(class_names.tolist(), sizes.tolist())),
                    "groups": None if sample["group"] is None else len(np.unique(sample["group"])),
                    "declared_missing_rows": {f: int(n) for f, n in zip(features, sample["missing"].sum(axis=0)) if n},
                    "checks": {name: checks[name] for name in CHECKS}}


def run(args) -> tuple[str, dict]:
    for path in [*args.events, *([args.split_manifest] if args.split_manifest else [])]:
        if not Path(path).is_file():
            raise InputError(f"no such file: {path}")
    if args.split_manifest and args.split_column:
        raise InputError("give --split-column or --split-manifest, not both")
    if set(names(args.skip)) - set(CHECKS):
        raise InputError(f"--skip {args.skip}: the checks are {', '.join(CHECKS)}")
    limits = {"--alpha": 0 < args.alpha < 1, "--min-fraction": 0 < args.min_fraction < 1, "--spike-ratio": args.spike_ratio > 1,
              "--max-feature-auc": 0.5 < args.max_feature_auc <= 1, "--permutations": args.permutations >= 2,
              "--folds": args.folds >= 2, "--max-probe-rows": args.max_probe_rows >= 100, "--max-tests": args.max_tests >= 1,
              "--seed": args.seed >= 0}
    wrong = [option for option, good in limits.items() if not good]
    if wrong:
        raise InputError(f"value out of range: {', '.join(wrong)}")
    try:
        import numpy as np
        import scipy.stats  # noqa: F401
    except ImportError as exc:
        return "missing-dependency", {"error": f"{exc.name} is not installed", "install": INSTALL}
    try:
        return check_table(np, args)
    except table_reader.MissingDependency as exc:
        return "missing-dependency", {"error": str(exc), "install": exc.install}


def build_parser() -> argparse.ArgumentParser:
    parser = JsonArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    add = parser.add_argument
    add("--events", required=True, nargs="+", metavar="FILE", help="training table(s); several files are one table, each a source")
    add("--label-column", required=True, metavar="COLUMN", help="column with the class labels")
    add("--tree", help="tree of ROOT files")
    add("--features", metavar="A,B", help="feature columns (default: every column with no other role)")
    add("--ignore-columns", metavar="A,B", help="columns that are no features, for example the mass")
    add("--group-column", metavar="A,B", help="column(s) of the group that a split keeps together (run, event, seed)")
    add("--event-column", metavar="A,B", help="column(s) of the event id")
    add("--weight-column", metavar="COLUMN", help="event weights, used as |w|")
    add("--process-column", metavar="COLUMN", help="physics process; sources are compared only within one process")
    add("--source-column", metavar="COLUMN", help="source file (default: the files of --events, if several)")
    add("--split-column", metavar="COLUMN", help="split of every row")
    add("--split-manifest", metavar="FILE", help="split manifest of make_grouped_splits.py; its ids are the --event-column")
    add("--case-sensitive", action="store_true", help="keep the case of ids, groups, sources and splits (default: folded)")
    add("--missing-values", action="append", metavar="FEATURE=VALUE", help="declared missing value; * for all features; repeatable")
    add("--real-values", action="append", metavar="FEATURE=VALUE", help="a repeated value that is no default; repeatable")
    add("--skip", metavar="CHECK,CHECK", help=f"checks to leave out: {', '.join(CHECKS)}")
    add("--min-fraction", type=float, default=0.001, help="fraction of the rows that makes a value repeated (default 0.001)")
    add("--spike-ratio", type=float, default=20.0, help="frequency of a spike over that of its neighbours (default 20)")
    add("--max-feature-auc", type=float, default=0.99, help="AUC from which one feature is flagged (default 0.99)")
    add("--permutations", type=int, default=100, help="label permutations (default 100)")
    add("--folds", type=int, default=5, help="folds of the permuted-label check (default 5)")
    add("--max-probe-rows", type=int, default=20000, help="rows of the permuted-label check, whole events at random (default 20000)")
    add("--alpha", type=float, default=0.05, help="error rate of all split and source tests in the verdict together (default 0.05)")
    add("--max-tests", type=int, default=50, help="more tests than this in one check are not run (default 50)")
    add("--classifier", choices=("logistic", "bdt"), default="logistic", help="classifier of the split tests (bdt: extra `bdt`)")
    add("--pairs", default="all", metavar="A:B,A:C", help="products in the logistic fit: all (up to 50 features), none, or a list")
    add("--seed", type=int, default=0)
    add("--out", metavar="FILE", help="also write the report here")
    add_status_argument(parser)
    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    given = {t.split("=")[0] for t in (sys.argv[1:] if argv is None else argv) if t.startswith("--")}
    defaults = [a.dest for a in parser._actions if a.dest not in ("help", "events", "label_column", "tree", "out")
                and not set(a.option_strings) & given]
    inputs = {k: v for k, v in vars(args).items() if k != "status"}
    head = {"status_label": args.status, "inputs": inputs, "defaults_used": defaults}
    if args.out and not Path(args.out).absolute().parent.is_dir():
        parser.error(f"--out {args.out}: no such folder")
    try:
        status, report = run(args)
    except ValueError as exc:  # InputError, TableError, a key that is none, or data the split test refuses
        status, report = "rejected", {"error": str(exc)}
    inputs.pop("pair_list", None)
    text = json.dumps({"status": status, **head, **report}, indent=1, allow_nan=False)
    print(text)
    if args.out and status not in ("rejected", "missing-dependency"):
        Path(args.out).write_text(text + "\n", encoding="utf-8")
    return exit_code(status)


if __name__ == "__main__":
    sys.exit(main())
