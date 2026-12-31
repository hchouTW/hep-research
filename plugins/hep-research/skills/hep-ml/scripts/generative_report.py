#!/usr/bin/env python3
"""Compare a generated sample with full simulation in bins of the conditions, with the power of the comparison. The error rate is
that of the whole report, and a report that finds nothing says which declared distortions it would have found.
Method and advice: <plugin root>/skills/hep-ml/references/fast-simulation-validation.md, "Validation report".

Input: two tables (.csv, .npz, .parquet, .root) with one row per shower or event: high-level features and the condition columns. Rows are
unweighted. Full simulation must not have been used to train the generator; this cannot be seen from the files.
Configuration (JSON). Required:
  features     list of columns; an energy is {"name": "e_layer1", "threshold": 0.1}: its share below the threshold and below 0 is tested
  conditions   list of {"column": "energy", "edges": [1, 10, 100]} or {"column": "particle", "values": ["electron", "pion"]}; every
               combination is a bin. A bin contains its lower edge, the last one both. [] compares all rows together
  distortions  what the comparison has to be able to find, a list of {"kind": ..., "feature": ..., "strength": s, "scan": [...]}:
                 shift        x + s standard deviations       width        distance to the mean times 1 + s
                 factor       x (1 + s)                       tail-loss    share s of the rows above the 99% quantile is lost
                 decorrelate  share s of the values exchanged among the rows     dropout  share s set to 0
               A feature with few distinct values keeps to them; a value that more than 5% of the rows hold, such as the zeros of
               an energy, is left in place by shift and width.
               scan: further strengths for the smallest one found (default: strength times 1/4, 1/2, 2, 4)
Optional, with the default: group_column (null; a name, or {"reference": a, "generated": b}): rows that are not independent, for example the
  showers of one particle; same_group_kind (null: false if the two columns have different names; false: the groups of the two samples are different things, such as files beside runs); error_rate (0.05); minimum_power (0.8); power_repeats (200 at most, fewer when
  the power is clearly above or below the required one); power_rows (20000);
  bins (20); tail_fraction (0.01); classifier ("logistic", or "bdt" with the extra bdt); pairs ("all", or a list of [a, b]);
  distance_scale ("reference-sd", "reference-max" or "none"); seed (1; set it before the first report and do not choose among seeds).

What decides, in every bin and in all bins together:
  histogram    homogeneity chi-square of each feature in quantile bins of both samples together
  tails        rows beyond the pooled 1% and 99% quantiles; energies: rows below the threshold and below 0 (Fisher's exact test)
  split test   a classifier trained on half of the groups and tested on the other half (split_test of domain_shift_report.py)
  Half of the error rate goes to the features, half to the split tests, each with Holm's correction over all bins.
  Groups in one sample only, 1.5 times as many effective groups in one as in the other, or same_group_kind false: the sample with fewer groups may
  miss a value that whole groups share. Then every test also needs hidden_groups_test of domain_shift_report.py, and a difference that chance could
  explain in this way is a reason for "inconclusive", not a finding. The size of a group must not depend on its content.
Before that the conditions with edges are matched: the ratio of the two spectra is fitted in each bin, and rows are dropped at random until
both samples have one spectrum (compared_rows). A bin where this fails is not compared, nor one with conditions that vary inside a group, unless
both samples hold the same lists of them. Shared events are looked for.
Descriptive, without a verdict: separation power, Frechet and kernel distance with error and finite-sample floor, correlations.
Power: fraction of repeated injections of a distortion, in one bin at a time, that the tests of this bin find. For each injection the rows
of both files are dealt out at random to two samples of the present sizes, and one of them is distorted. With groups in one sample only the rows
cannot be exchanged: there is no power, and a report without findings is inconclusive.

Output: one JSON object on stdout, also in --out: status, status_label, verdict (difference-found, no-difference-found, inconclusive),
reasons, notes, findings, cells, power, not_seen, same_group_kind (the value used, null without groups in both files), defaults_used, and generative_validation for write_ml_artifact.py.
Exit codes: 0 every test ran, found nothing and had the power in the bins where the feature varies; 1 difference found; 2 bad input; 3 inconclusive, or a package is missing.
Run: python3 <plugin root>/skills/hep-ml/scripts/generative_report.py --reference FILE --generated FILE --config FILE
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
import importlib.util
import itertools
import json
import math
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # importing siblings and plugin packages leaves no __pycache__ (F-10)
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # the plugin root
from core.stats.multiplicity import adjust  # noqa: E402
from core.stats.tail_estimation import clopper_pearson  # noqa: E402
from core.status import add_status_argument, exit_code  # noqa: E402

for _folder in ("assets", "scripts"):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / _folder))
import domain_shift_report as shift_report  # noqa: E402
import table_reader  # noqa: E402

try:  # --help works without them; run() refuses to run without them
    import numpy as np
    from scipy import special
except ImportError:  # pragma: no cover
    np = special = None  # type: ignore[assignment]

INSTALL = "pip install 'numpy>=2.4,<3' 'scipy>=1.17,<2'"
ALL_BINS = "all bins"
SPLIT_TEST = "split test"
KINDS = {"shift": math.inf, "width": math.inf, "factor": math.inf, "tail-loss": 1.0, "decorrelate": 1.0, "dropout": 1.0}  # largest strength
SCAN = (0.25, 0.5, 2.0, 4.0)
MIN_EXPECTED = 10          # expected rows of the smaller sample in a histogram bin
CONDITION_RATE = 0.05      # error rate of all comparisons of the conditions after the matching together
COPY_LEVEL = 1e-6          # level of the test for shared events
JACKKNIFE_BLOCKS = 40
FLOOR_HALVES = 200
DEALT_BLOCKS = 80          # blocks of the rows of both files for the quantile of the floor
LARGEST_VALUE = 1e50       # larger ones overflow in products of squares
KERNEL_ROWS = 4000
KERNEL_DEGREE = 4
POINT_SHARE = 0.05         # share of the rows from which a value counts as a point of its own, such as the zeros of an energy
UNITS_PER_TERM = 10        # rows (groups) of the smaller sample per term in the fit of the ratio of the spectra; half of them must be kept
LACKING_RATIO = 50         # one sample lacks conditions that are so many times more frequent in the other one
LACKING_UNITS = 20         # if this concerns more units than this
EARLY_REPEATS = 50         # after every 50 injections it is checked whether more are needed
EARLY_LEVEL = 0.998        # confidence of the interval used for that
MAX_CELLS = 2000
DEFAULTS = {"group_column": None, "same_group_kind": None, "error_rate": 0.05, "minimum_power": 0.8, "power_repeats": 200,
            "power_rows": 20_000, "bins": 20, "tail_fraction": 0.01, "classifier": "logistic", "pairs": "all",
            "distance_scale": "reference-sd", "seed": 1}
NOT_SEEN = [
    "a distortion weaker than the smallest strength listed under power, or of a kind that was not declared",
    "a fault that is confined to a small part of a condition bin, or to rows outside all bins",
    "a change inside one histogram bin of a feature, and a change among the most extreme rows of a tail (each tail is one count)",
    "features that are not in the list, and low-level structure that they do not carry",
    "events of the full simulation that were used to train the generator"]


class InputError(ValueError):
    """Bad input: exit 2."""


class JsonArgumentParser(argparse.ArgumentParser):
    """argparse that also prints the reason as JSON on stdout: exit 2 = invalid input."""

    def error(self, message):
        print(json.dumps({"status": "rejected", "error": message}, indent=1))
        self.print_usage(sys.stderr)
        self.exit(2, f"{self.prog}: error: {message}\n")


# ---- configuration ---------------------------------------------------------------------------------------------------

def is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def known_keys(entry, allowed, where: str) -> None:
    if not isinstance(entry, dict):
        raise InputError(f"{where}: an object is needed, not {entry!r}")
    unknown = sorted(set(entry) - set(allowed))
    if unknown:
        raise InputError(f"{where}: unknown key {', '.join(map(repr, unknown))}; known: {', '.join(allowed)}")


def read_config(path: str) -> dict:
    """The checked configuration with all defaults, and defaults_used."""
    try:
        given = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError) as exc:
        raise InputError(f"--config: not readable as JSON ({exc})") from exc
    return checked_config(given)


def checked_config(given) -> dict:
    known_keys(given, ("features", "conditions", "distortions", *DEFAULTS), "configuration")
    for key in ("features", "conditions", "distortions"):
        if not isinstance(given.get(key), list):
            raise InputError(f"configuration: {key} is needed, a list")
    config = {**DEFAULTS, **given}
    config["defaults_used"] = [f"{k}: {json.dumps(v)}" for k, v in DEFAULTS.items() if k not in given]
    names, thresholds = [], []
    for entry in given["features"]:
        entry = {"name": entry} if isinstance(entry, str) else entry
        known_keys(entry, ("name", "threshold"), "features")
        if not isinstance(entry.get("name"), str) or not entry["name"]:
            raise InputError("features: every feature needs a name")
        threshold = entry.get("threshold")
        if threshold is not None and (not is_number(threshold) or threshold < 0):
            raise InputError(f"features: the threshold of {entry['name']} must be a number, 0 or more")
        names.append(entry["name"])
        thresholds.append(threshold)
    if not names or len(set(names)) != len(names):
        raise InputError("features: at least one is needed, and none twice")
    config["features"], config["thresholds"] = names, thresholds
    columns = []
    for entry in given["conditions"]:
        known_keys(entry, ("column", "edges", "values"), "conditions")
        if not isinstance(entry.get("column"), str) or ("edges" in entry) == ("values" in entry):
            raise InputError("conditions: every condition needs a column and either edges or values")
        columns.append(entry["column"])
        if "edges" in entry:
            edges = entry["edges"]
            if not isinstance(edges, list) or len(edges) < 2 or not all(map(is_number, edges)) or any(b <= a for a, b in zip(edges, edges[1:])):
                raise InputError(f"conditions: the edges of {entry['column']} must be two or more increasing numbers")
        else:
            values = entry["values"]
            if not isinstance(values, list) or not values or not (all(isinstance(v, str) for v in values) or all(map(is_number, values))):
                raise InputError(f"conditions: the values of {entry['column']} must be a list of texts or a list of numbers")
            if len(set(values)) != len(values):
                raise InputError(f"conditions: a value of {entry['column']} is listed twice")
    if len(set(columns)) != len(columns):
        raise InputError("conditions: a column is listed twice")
    if math.prod(len(c.get("values", c.get("edges", [0])[1:])) for c in given["conditions"]) > MAX_CELLS:
        raise InputError(f"conditions: more than {MAX_CELLS} bins")
    if not given["distortions"]:
        raise InputError("distortions: at least one is needed. Without it a report that finds nothing would say nothing")
    config["distortions"] = [checked_distortion(entry, names) for entry in given["distortions"]]
    for key, good in (("error_rate", lambda v: 0 < v < 0.5), ("minimum_power", lambda v: 0 < v < 1), ("tail_fraction", lambda v: 0 < v <= 0.1)):
        if not is_number(config[key]) or not good(config[key]):
            raise InputError(f"{key}: {config[key]!r} is outside the allowed range")
    for key, least, most in (("power_repeats", 20, 100_000), ("power_rows", 100, 10_000_000), ("bins", 2, 200), ("seed", 0, 2**63 - 1)):
        if not isinstance(config[key], int) or isinstance(config[key], bool) or not least <= config[key] <= most:
            raise InputError(f"{key}: a whole number from {least} to {most} is needed, not {config[key]!r}")
    if config["same_group_kind"] is not None and not isinstance(config["same_group_kind"], bool):
        raise InputError("same_group_kind: null, true or false")
    for key, allowed in (("classifier", shift_report.CLASSIFIERS), ("distance_scale", ("reference-sd", "reference-max", "none"))):
        if config[key] not in allowed:
            raise InputError(f"{key}: one of {', '.join(allowed)}, not {config[key]!r}")
    if config["pairs"] != "all":
        pairs = config["pairs"]
        if not isinstance(pairs, list) or not all(isinstance(p, list) and len(p) == 2 and p[0] != p[1] and all(x in names for x in p) for p in pairs):
            raise InputError('pairs: "all", or a list of pairs of different features')
        config["pairs"] = [tuple(names.index(x) for x in p) for p in pairs]
    group = config["group_column"]
    if isinstance(group, dict):
        known_keys(group, ("reference", "generated"), "group_column")
        group = (group.get("reference"), group.get("generated"))
    else:
        group = (group, group)
    if not all(g is None or (isinstance(g, str) and g) for g in group):
        raise InputError("group_column: null, a name, or an object with reference and generated")
    if any(g in names for g in group):
        raise InputError("group_column: a feature cannot name the groups")
    config["group_column"] = group
    config["kind_from_names"] = config["same_group_kind"] is None
    if config["kind_from_names"]:
        config["same_group_kind"] = None in group or group[0] == group[1]
    return config


def checked_distortion(entry, names) -> dict:
    known_keys(entry, ("kind", "feature", "strength", "scan"), "distortions")
    kind, feature, strength = entry.get("kind"), entry.get("feature"), entry.get("strength")
    if kind not in KINDS:
        raise InputError(f"distortions: the kind must be one of {', '.join(KINDS)}, not {kind!r}")
    if feature not in names:
        raise InputError(f"distortions: {feature!r} is not one of the features")
    if kind == "decorrelate" and len(names) < 2:
        raise InputError("distortions: decorrelate needs a second feature")

    def allowed(s):
        return is_number(s) and s != 0 and (abs(s) <= KINDS[kind] if KINDS[kind] == math.inf else 0 < s <= KINDS[kind])

    scan = entry.get("scan", [strength * f for f in SCAN if allowed(strength * f)] if is_number(strength) else [])
    if not allowed(strength) or not isinstance(scan, list) or not all(map(allowed, scan)):
        raise InputError(f"distortions: a strength of {kind} must be a number other than 0" + (", from 0 to 1" if KINDS[kind] == 1 else ""))
    if any(s * strength < 0 for s in scan) or (kind in ("width", "factor") and min(strength, *scan, 0) <= -1):
        raise InputError(f"distortions: the strengths of {kind} must have one sign" + (" and lie above -1" if kind in ("width", "factor") else ""))
    return {"kind": kind, "feature": feature, "strength": strength, "scan": sorted({float(s) for s in scan} - {float(strength)}, key=abs)}


# ---- reading ---------------------------------------------------------------------------------------------------------

def read_sample(path: str, config: dict, group: str | None, sample: str, tree) -> dict:
    """features [n, d], conditions {column: values}, groups or None."""
    ranged, listed_columns = ([c["column"] for c in config["conditions"] if kind in c] for kind in ("edges", "values"))
    numeric = list(dict.fromkeys(config["features"] + ranged))
    stored = list(dict.fromkeys(listed_columns + ([group] if group else [])))
    if set(stored) & set(numeric):  # a column in two forms
        table = table_reader.read_table(path, numeric, tree=tree)
        stored_table = table_reader.read_table(path, stored, as_stored=tuple(stored), tree=tree)
    else:
        table = stored_table = table_reader.read_table(path, numeric + stored, as_stored=tuple(stored), tree=tree)
    rows = {len(column) for column in table.values()}
    if rows == {0}:
        raise InputError(f"{sample}: no rows")
    for name, column in (*((n, table[n]) for n in numeric), *((n, stored_table[n]) for n in stored)):
        if column.ndim != 1 or column.dtype == object:
            raise InputError(f"{sample}: {name} needs one value per row")
    for name in numeric:
        bad = ~np.isfinite(table[name])
        if bad.any():
            raise InputError(f"{sample}: {name} has {int(bad.sum())} of {len(bad)} values that are not finite (first row {int(np.argmax(bad))}, counted from 0). "
                             "In a generated sample this is a fault of the generator: report the number; leave the rows out only with a statement "
                             "that the comparison covers the others")
    conditions = {c["column"]: (stored_table if "values" in c else table)[c["column"]] for c in config["conditions"]}
    groups = None
    if group:
        try:
            groups = shift_report._group_codes(stored_table[group], f"{sample}: {group}")[1]
        except shift_report.InputError as exc:
            raise InputError(str(exc)) from exc
    return {"X": np.column_stack([table[f] for f in config["features"]]) + 0.0, "conditions": conditions, "groups": groups,
            "labels": stored_table[group] if group else None}


def same_precision(first, second):
    """Two columns in one precision: a value stored in single precision in one file only would not equal its double in the other."""
    with np.errstate(over="ignore"):
        a, b = first.astype("float32"), second.astype("float32")
    single = np.array_equal(a, first), np.array_equal(b, second)
    if any(single) and not all(single) and np.isfinite(a).all() and np.isfinite(b).all():
        return a.astype("float64"), b.astype("float64")
    return first, second


def bin_numbers(values, condition: dict):
    """Number of the bin of each row, -1 outside. The last bin contains its upper edge."""
    if "edges" in condition:
        edges = np.array(condition["edges"], dtype="float64")
        with np.errstate(over="ignore"):
            if np.array_equal(values.astype("float32"), values) and np.isfinite(edges.astype("float32")).all():  # 0.7 is stored below 0.7
                edges = edges.astype("float32").astype("float64")
        number = np.searchsorted(edges, values, side="right") - 1
        number[values == edges[-1]] = len(edges) - 2
        return np.where(number > len(edges) - 2, -1, number)
    number = np.full(len(values), -1)
    for k, wanted in enumerate(condition["values"]):
        if isinstance(wanted, str):
            number[values.astype(str) == wanted] = k
        else:
            try:
                numeric = values.astype("float64")
            except ValueError as exc:
                raise InputError(f"conditions: {condition['column']} holds text, but its values are numbers") from exc
            with np.errstate(over="ignore"):
                single = np.array_equal(numeric.astype("float32"), numeric)
                number[(numeric == wanted) | (single & (numeric == np.float64(np.float32(wanted))))] = k
    return number


def cell_table(config: dict):
    """[(name, tuple of bin numbers)] of all combinations."""
    parts = []
    for c in config["conditions"]:
        if "edges" in c:
            e, last = c["edges"], len(c["edges"]) - 2
            parts.append([f"{c['column']} {a:g} to {b:g}" + (" (included)" if k == last and last else "") for k, (a, b) in enumerate(zip(e, e[1:]))])
        else:
            parts.append([f"{c['column']} = {v}" for v in c["values"]])
    return [", ".join(p) for p in itertools.product(*parts)]


# ---- tests of one feature --------------------------------------------------------------------------------------------

def fisher_p(a: int, marked: int, n: int, total: int) -> float:
    """Two-sided Fisher p-value: a of the n rows of one sample are among the marked ones of all rows."""
    if 2 * marked > total:
        a, marked = n - a, total - marked
    k = np.arange(max(0, marked - (total - n)), min(marked, n) + 1)
    if len(k) < 2:
        return 1.0
    g = special.gammaln
    log_p = -(g(k + 1.0) + g(marked - k + 1.0) + g(n - k + 1.0) + g(total - n - marked + k + 1.0))
    p = np.exp(log_p - log_p.max())
    return min(1.0, float(p[p <= p[a - k[0]] * (1 + 1e-7)].sum() / p.sum()))


def spread_by_group(numbers, bins: int, groups):
    """(fractions h, covariance of h, degrees of freedom) from leaving out one group at a time; without groups each row is one."""
    n = len(numbers)
    if groups is None:
        h = np.bincount(numbers, minlength=bins) / n
        return h, (np.diag(h) - np.outer(h, h)) / (n - 1), n - 1.0
    codes = np.unique(groups, return_inverse=True)[1].ravel()
    count = int(codes.max()) + 1
    table = np.bincount(codes * bins + numbers, minlength=count * bins).reshape(count, bins) / n
    share, h = table.sum(axis=1), table.sum(axis=0)
    change = (table - share[:, None] * h) / (1 - share[:, None])
    change -= change.mean(axis=0)
    return h, (count - 1) / count * change.T @ change, shift_report._variance_dof(share)


def homogeneity(number_r, number_g, bins: int, groups_r, groups_g) -> dict:
    """Test that rows fall into the bins with the same probabilities in both samples for independent rows (Pearson, Fisher for two bins) and, with groups, for the spread between them (first two moments of the statistic): the larger p-value."""
    n_r, n_g = len(number_r), len(number_g)
    counts_r, counts_g = np.bincount(number_r, minlength=bins), np.bincount(number_g, minlength=bins)
    pooled, size = (counts_r + counts_g) / (n_r + n_g), 1 / n_r + 1 / n_g
    h_r, h_g = counts_r / n_r, counts_g / n_g
    chi2 = float(((h_r - h_g) ** 2 / (pooled * size)).sum())
    if bins == 2:
        p = fisher_p(int(counts_r[0]), int(counts_r[0] + counts_g[0]), n_r, n_r + n_g)
    else:
        p = float(special.chdtrc(bins - 1, chi2))
    effect = 1.0
    if groups_r is not None or groups_g is not None:
        (_, v_r, f_r), (_, v_g, f_g) = spread_by_group(number_r, bins, groups_r), spread_by_group(number_g, bins, groups_g)
        ratio_r, ratio_g = v_r / (pooled * size)[:, None], v_g / (pooled * size)[:, None]
        t_r, t_g, both = float(np.trace(ratio_r)), float(np.trace(ratio_g)), ratio_r + ratio_g
        mean = t_r + t_g
        if mean > 1e-15:
            m = max(1.0, mean ** 2 / float((both * both.T).sum()))
            f = mean ** 2 / (t_r ** 2 / f_r + t_g ** 2 / f_g)
            p = max(p, float(special.fdtrc(m, m * f, chi2 / mean)))
            effect = max(1.0, mean / (bins - 1))
    worst = int(np.argmax(np.abs(h_r - h_g) / np.sqrt(pooled)))
    total = h_r + h_g
    return {"p": p, "chi2": chi2, "dof": bins - 1, "separation_power": float(0.5 * ((h_r - h_g) ** 2 / total).sum()),
            "separation_power_floor": effect * (bins - 1) * size / 4, "worst": worst, "h_r": h_r, "h_g": h_g}


def histogram_cuts(ordered, bins: int, least_pooled: float):
    """Upper limits of the histogram bins, from the sorted pooled values: equal contents, equal values together, no light bin."""
    n = len(ordered)
    wanted = min(bins, int(n // least_pooled))
    if wanted < 2:
        return ordered[-1:]
    cuts = np.unique(ordered[np.ceil(n * np.arange(1, wanted + 1) / wanted).astype(int) - 1])
    contents = np.diff(np.searchsorted(ordered, cuts, side="right"), prepend=0)
    kept, held = [], 0
    for cut, content in zip(cuts, contents):
        held += content
        if held >= least_pooled:
            kept.append(cut)
            held = 0
    if held or not kept:
        kept = kept[:-1] + [cuts[-1]]
    return np.array(kept)


def units(rows: int, groups) -> float:
    return rows if groups is None else float(shift_report.effective_groups(np.ones(rows), groups))


def hidden_groups_p(number_r, number_g, groups_r, groups_g, same_kind: bool) -> float | None:
    """p-value of hidden_groups_test for the numbers of the bins, None where the groups of the two samples are alike enough in kind and number."""
    codes = [None if g is None else np.unique(g, return_inverse=True)[1].ravel() for g in (groups_r, groups_g)]
    ones = [np.ones(len(number)) for number in (number_r, number_g)]
    side = shift_report.side_with_few_groups(ones[0], codes[0], ones[1], codes[1], same_kind)
    if side is None:
        return None
    few, many = (0, 1) if side == "reference" else (1, 0)
    numbers = number_r, number_g
    return shift_report.hidden_groups_test(numbers[few], ones[few], codes[few], numbers[many], ones[many],
                                           other_codes=None if shift_report.grouped_side(*codes) else codes[many])[0]


def feature_tests(x_r, x_g, groups_r, groups_g, threshold, bins: int, tail: float, same_kind: bool = True, level: float = 1.0) -> tuple[dict, list]:
    """({test: result}, [tests without a result]) of one feature in one cell; results hold p and what was compared. With groups a
    bin and a marked part need MIN_EXPECTED expected groups: the rows of a rare value can all lie in one group, and a sample without
    this group does not show how large the spread is. A p-value up to level is raised to that of hidden_groups_p, and p_without_missed_groups holds
    the one before; above level nothing can be found, and it stays."""
    ordered = np.sort(np.concatenate([x_r, x_g]), kind="stable")
    n, smaller = len(ordered), min(units(len(x_r), groups_r), units(len(x_g), groups_g))
    is_grouped = groups_r is not None or groups_g is not None
    out: dict = {}
    if ordered[0] == ordered[-1]:
        return out, []
    missing = []

    def compared(number_r, number_g, count):
        result = homogeneity(number_r, number_g, count, groups_r, groups_g)
        hidden = hidden_groups_p(number_r, number_g, groups_r, groups_g, same_kind) if is_grouped and result["p"] <= level else None
        extra = {} if hidden is None else {"p_without_missed_groups": result["p"]}
        return {**result, "p": max(result["p"], hidden or 0.0)}, extra

    def split(name, mark_r, mark_g, where):
        marked = int(mark_r.sum() + mark_g.sum())
        if is_grouped and 0 < marked < n and min(marked, n - marked) / n * smaller < MIN_EXPECTED * (1 - 1e-9):
            missing.append(name)
        elif 0 < marked < n:
            r, extra = compared(mark_r.astype(np.int64), mark_g.astype(np.int64), 2)
            out[name] = {"p": r["p"], "where": where, "reference": float(mark_r.mean()), "generated": float(mark_g.mean()), **extra}

    cuts = histogram_cuts(ordered, bins, MIN_EXPECTED * n / smaller)
    if len(cuts) > 1:
        r, extra = compared(np.searchsorted(cuts, x_r), np.searchsorted(cuts, x_g), len(cuts))
        k = r["worst"]
        low, high = float(ordered[0] if k == 0 else cuts[k - 1]), float(cuts[k])
        out["histogram"] = {"p": r["p"], "where": f"largest difference {'from' if k == 0 else 'above'} {low:.6g} to {high:.6g}",
                            "reference": float(r["h_r"][k]), "generated": float(r["h_g"][k]),
                            **{key: r[key] for key in ("chi2", "dof", "separation_power", "separation_power_floor")}, **extra}
    else:
        values, counts = np.unique(ordered, return_counts=True)
        if 2 * counts.max() >= n and smaller >= shift_report.MIN_GROUPS:
            common = values[np.argmax(counts)]
            split("histogram", x_r == common, x_g == common, f"rows equal to the most common value {common:.6g}")
        else:
            missing.append("histogram")
    upper, lower = ordered[math.ceil(n * (1 - tail)) - 1], ordered[min(n - 1, math.floor(n * tail))]
    split("upper tail", x_r > upper, x_g > upper, f"above {upper:.6g}")
    split("lower tail", x_r < lower, x_g < lower, f"below {lower:.6g}")
    if threshold is not None:
        split("below threshold", x_r < threshold, x_g < threshold, f"below {threshold:g}")
        if threshold > 0:
            split("negative", x_r < 0, x_g < 0, "below 0")
    return out, missing


def tests_per_cell(thresholds) -> int:
    return sum(3 + (0 if t is None else 1 if t == 0 else 2) for t in thresholds)


# ---- one cell --------------------------------------------------------------------------------------------------------

class Settings:
    """What the tests of a cell need from the configuration, and the level of each test."""

    def __init__(self, config: dict, cells: int):
        self.config, self.features, self.thresholds = config, config["features"], config["thresholds"]
        self.bins, self.tail = config["bins"], config["tail_fraction"]
        self.feature_tests, self.split_tests = cells * tests_per_cell(self.thresholds), cells
        self.feature_level = config["error_rate"] / 2 / self.feature_tests
        self.split_level = config["error_rate"] / 2 / self.split_tests

    def split_test(self, X_r, X_g, groups_r, groups_g, seed: int, same_kind=None) -> dict:
        """I5 on the features that vary; the pairs are renumbered."""
        both = np.vstack([X_r[:1], X_g])
        varies = np.flatnonzero((X_r.max(axis=0) != X_r.min(axis=0)) | (both.max(axis=0) != both.min(axis=0)))
        pairs = self.config["pairs"]
        if pairs != "all":
            position = {int(j): k for k, j in enumerate(varies)}
            pairs = [(position[a], position[b]) for a, b in pairs if a in position and b in position]
        try:
            return shift_report.split_test(X_r[:, varies], np.ones(len(X_r)), groups_r, X_g[:, varies], np.ones(len(X_g)), groups_g,
                                           alpha=self.split_level, seed=seed, classifier=self.config["classifier"], pairs=pairs,
                                           same_group_kind=self.config["same_group_kind"] if same_kind is None else same_kind)
        except shift_report.InputError as exc:
            raise InputError(str(exc)) from exc


def few_groups(groups, rows: int) -> bool:
    return shift_report.effective_groups(np.ones(rows), groups) < shift_report.MIN_GROUPS * (1 - 1e-9)


def finds(settings: Settings, X_r, X_g, groups_r, groups_g, seed: int) -> bool:
    """Whether a test of this cell rejects at the first step of Holm's procedure."""
    if not (few_groups(groups_r, len(X_r)) or few_groups(groups_g, len(X_g))):
        for j, threshold in enumerate(settings.thresholds):
            found, _ = feature_tests(X_r[:, j], X_g[:, j], groups_r, groups_g, threshold, settings.bins, settings.tail,
                                     settings.config["same_group_kind"], settings.feature_level)
            if any(t["p"] <= settings.feature_level for t in found.values()):
                return True
    if (X_r.max(axis=0) == X_r.min(axis=0)).all() and (X_g == X_r[0]).all():
        return False
    result = settings.split_test(X_r, X_g, groups_r, groups_g, seed)
    return result["status"] == "ok" and result["p"] <= settings.split_level


# ---- distances -------------------------------------------------------------------------------------------------------

def frechet(mean_1, cov_1, mean_2, cov_2):
    """Squared Frechet distance of Gaussians; stacks of means [..., d] and covariances [..., d, d]."""
    value, vector = np.linalg.eigh(cov_1)
    root = (vector * np.sqrt(np.maximum(value, 0))[..., None, :]) @ np.swapaxes(vector, -1, -2)
    middle = np.linalg.eigvalsh(root @ cov_2 @ root)
    trace = np.trace(cov_1, axis1=-2, axis2=-1) + np.trace(cov_2, axis1=-2, axis2=-1)
    return ((mean_1 - mean_2) ** 2).sum(axis=-1) + trace - 2 * np.sqrt(np.maximum(middle, 0)).sum(axis=-1)


def blocks_of(groups, rows: int, rng):
    """Random blocks of whole groups (rows without groups)."""
    codes = np.arange(rows) if groups is None else np.unique(groups, return_inverse=True)[1].ravel()
    count = int(codes.max()) + 1
    return (rng.permutation(count) % min(JACKKNIFE_BLOCKS, count))[codes]


class Moments:
    """Numbers of rows, sums and sums of products per block; mean and covariance of any choice of blocks."""

    def __init__(self, X, block):
        k = int(block.max()) + 1
        order = np.argsort(block, kind="stable")
        parts = np.split(X[order], np.searchsorted(block[order], np.arange(1, k)))
        self.n = np.array([len(p) for p in parts], dtype=float)
        self.first = np.array([p.sum(axis=0) for p in parts])
        self.second = np.array([p.T @ p for p in parts])

    def of(self, chosen):
        """chosen: [..., blocks] of 0 and 1."""
        n = chosen @ self.n
        mean = chosen @ self.first / n[..., None]
        second = np.tensordot(chosen, self.second, axes=1)
        return n, mean, (second - n[..., None, None] * mean[..., :, None] * mean[..., None, :]) / (n - 1)[..., None, None]


def jackknife(whole: float, without_r, without_g):
    """(estimate without the bias of order 1/n, standard error) from the values without one block of either sample."""
    estimate, variance = whole, 0.0
    for left_out in (without_r, without_g):
        k = len(left_out)
        estimate -= (k - 1) * (float(left_out.mean()) - whole)
        variance += (k - 1) / k * float(((left_out - left_out.mean()) ** 2).sum())
    return estimate, math.sqrt(variance)


def random_halves(blocks: int, rng):
    """[halves, blocks] of 0 and 1: which blocks form the first half."""
    side = np.arange(blocks) < blocks // 2
    return np.array([rng.permutation(side) for _ in range(FLOOR_HALVES)], dtype=float)


def scaled_floor(values, sizes_1, sizes_2, n_r: float, n_g: float) -> dict:
    """The distance of two halves of full simulation, brought to the sizes of the comparison: under the null it scales with 1/n_1 + 1/n_2."""
    scaled = values * (1 / n_r + 1 / n_g) / (1 / sizes_1 + 1 / sizes_2)
    return {"mean": float(scaled.mean()), "quantile_95": float(np.quantile(scaled, 0.95, method="higher"))}


def dealt_blocks(groups_r, groups_g, n_r: int, n_g: int, rng):
    """(block of every row of both samples together, choices [FLOOR_HALVES, blocks] of the blocks that play full simulation), sizes as in the
    comparison; None if only one sample has groups. Under equal laws the rows (groups) can be exchanged."""
    if (groups_r is None) != (groups_g is None):
        return None
    if groups_r is None:
        codes, units_r = np.arange(n_r + n_g), n_r
    else:
        code_r, code_g = (np.unique(g, return_inverse=True)[1].ravel() for g in (groups_r, groups_g))
        units_r = int(code_r.max()) + 1
        codes = np.concatenate([code_r, code_g + units_r])
    total = int(codes.max()) + 1
    count = min(total, max(DEALT_BLOCKS, min(5 * DEALT_BLOCKS, math.ceil(8 * total / min(units_r, total - units_r)))))
    side = np.arange(count) < min(count - 2, max(2, round(count * units_r / total)))
    return (rng.permutation(total) % count)[codes], np.array([rng.permutation(side) for _ in range(FLOOR_HALVES)], dtype=float)


def kernel_sums(X, Y, block_x, block_y):
    """Sum of the kernel over the pairs of every two blocks."""
    order_x, order_y = np.argsort(block_x, kind="stable"), np.argsort(block_y, kind="stable")
    start_x = np.searchsorted(block_x[order_x], np.arange(block_x.max() + 1))
    start_y = np.searchsorted(block_y[order_y], np.arange(block_y.max() + 1))
    rows = np.empty((len(X), len(start_y)))
    Y = Y[order_y]
    for first in range(0, len(X), 1000):
        plus_one = X[order_x[first:first + 1000]] @ Y.T / X.shape[1] + 1.0
        kernel = plus_one
        for _ in range(KERNEL_DEGREE - 1):  # much faster than a power
            kernel = kernel * plus_one
        rows[first:first + 1000] = np.add.reduceat(kernel, start_y, axis=1)
    return np.add.reduceat(rows, start_x, axis=0)


def within(sums, n, chosen):
    """Mean kernel over pairs from different blocks, for each choice of blocks [..., blocks]."""
    pairs = (chosen @ n) ** 2 - chosen ** 2 @ n ** 2
    return (((chosen @ sums) * chosen).sum(axis=-1) - chosen ** 2 @ np.diag(sums)) / pairs


def distances(X_r, X_g, groups_r, groups_g, scale_kind: str, rng) -> dict:
    """Frechet and kernel distance with errors and floors, or the reason why there is none."""
    centre, spread = X_r.mean(axis=0), X_r.std(axis=0)
    varies = table_reader.varying(X_r) & (spread > 1e-12 * np.abs(X_r).max(axis=0))
    if scale_kind == "reference-max":
        centre, spread = np.zeros(X_r.shape[1]), np.abs(X_r).max(axis=0)
    elif scale_kind == "none":
        centre, spread = np.zeros(X_r.shape[1]), np.ones(X_r.shape[1])
    d = int(varies.sum())
    if not d:
        return {"reason": "no feature varies in full simulation"}
    if few_groups(groups_r, len(X_r)) or few_groups(groups_g, len(X_g)) or min(len(X_r), len(X_g)) < 4 * (d + 2):
        return {"reason": "too few rows or groups"}
    X_r, X_g = ((X[:, varies] - centre[varies]) / spread[varies] for X in (X_r, X_g))
    block_r, block_g = blocks_of(groups_r, len(X_r), rng), blocks_of(groups_g, len(X_g), rng)
    out: dict = {"features": d}

    m_r, m_g = Moments(X_r, block_r), Moments(X_g, block_g)
    one_r, one_g = np.ones(len(m_r.n)), np.ones(len(m_g.n))
    (_, *whole_r), (_, *whole_g) = m_r.of(one_r), m_g.of(one_g)
    plain = float(frechet(*whole_r, *whole_g))
    (_, *less_r), (_, *less_g) = m_r.of(1 - np.eye(len(one_r))), m_g.of(1 - np.eye(len(one_g)))
    estimate, error = jackknife(plain, frechet(*less_r, *whole_g), frechet(*less_g, *whole_r))
    halves = random_halves(len(one_r), rng)
    (n_1, *first), (n_2, *second) = m_r.of(halves), m_r.of(1 - halves)
    floor = {"mean": scaled_floor(frechet(*first, *second), n_1, n_2, len(X_r), len(X_g))["mean"], "quantile_95": None}
    dealt = dealt_blocks(groups_r, groups_g, len(X_r), len(X_g), rng)
    if dealt is not None:
        moments = Moments(np.vstack([X_r, X_g]), dealt[0])
        (n_1, *first), (n_2, *second) = moments.of(dealt[1]), moments.of(1 - dealt[1])
        floor["quantile_95"] = scaled_floor(frechet(*first, *second), n_1, n_2, len(X_r), len(X_g))["quantile_95"]
    out["frechet"] = ({"estimate": estimate, "error": error, "plain": plain, "floor_of_plain": floor}
                      if all(math.isfinite(v) for v in (estimate, error, plain, *floor.values()) if v is not None) else {"reason": "the moments overflow: outliers"})

    keep_r, keep_g = (np.sort(rng.permutation(len(X))[:KERNEL_ROWS]) for X in (X_r, X_g))
    X_r, X_g = X_r[keep_r], X_g[keep_g]
    block_r, block_g = (np.unique(b, return_inverse=True)[1].ravel() for b in (block_r[keep_r], block_g[keep_g]))
    n_r, n_g = np.bincount(block_r).astype(float), np.bincount(block_g).astype(float)
    with np.errstate(over="ignore", invalid="ignore"):
        rr, gg, rg = kernel_sums(X_r, X_r, block_r, block_r), kernel_sums(X_g, X_g, block_g, block_g), kernel_sums(X_r, X_g, block_r, block_g)

        def squared(chosen_r, chosen_g):
            cross = ((chosen_r @ rg) * chosen_g).sum(axis=-1) / ((chosen_r @ n_r) * (chosen_g @ n_g))
            return within(rr, n_r, chosen_r) + within(gg, n_g, chosen_g) - 2 * cross

        one_r, one_g = np.ones(len(n_r)), np.ones(len(n_g))
        value = float(squared(one_r, one_g))
        _, error = jackknife(value, squared(1 - np.eye(len(n_r)), one_g), squared(one_r, 1 - np.eye(len(n_g))))
        halves = random_halves(len(n_r), rng)
        other = 1 - halves
        apart = within(rr, n_r, halves) + within(rr, n_r, other) - 2 * ((halves @ rr) * other).sum(axis=1) / ((halves @ n_r) * (other @ n_r))
        floor = {"mean": scaled_floor(apart, halves @ n_r, other @ n_r, len(X_r), len(X_g))["mean"], "quantile_95": None}
        dealt = dealt_blocks(*(None if g is None else g[keep] for g, keep in ((groups_r, keep_r), (groups_g, keep_g))), len(X_r), len(X_g), rng)
        if dealt is not None:
            both, (block, sides) = np.vstack([X_r, X_g]), dealt
            sums, n, others = kernel_sums(both, both, block, block), np.bincount(block).astype(float), 1 - sides
            apart = within(sums, n, sides) + within(sums, n, others) - 2 * ((sides @ sums) * others).sum(axis=1) / ((sides @ n) * (others @ n))
            floor["quantile_95"] = scaled_floor(apart, sides @ n, others @ n, len(X_r), len(X_g))["quantile_95"]
    out["kernel"] = ({"estimate": value, "error": error, "floor": floor, "rows": [len(X_r), len(X_g)]}
                     if all(map(math.isfinite, (value, error, *(v for v in floor.values() if v is not None)))) else {"reason": "the kernel overflows: outliers"})
    return out


# ---- power -----------------------------------------------------------------------------------------------------------

def law_of(x, pooled) -> dict:
    """What a distortion needs to know of a feature in a cell. A feature with few distinct values (counts, flags) keeps to these values;
    a value that many rows hold in a feature with many others (the zeros of an energy) is not moved by shift and width. Otherwise every
    distortion, however small, would show by values that full simulation never has. Mean, spread and
    tail are those of full simulation (x)."""
    values, counts = np.unique(pooled, return_counts=True)
    discrete = len(values) <= max(20, len(pooled) / 5)
    return {"mean": float(x.mean()), "sd": float(x.std()), "upper": float(np.quantile(x, 0.99, method="inverted_cdf")),
            "values": values if discrete else None, "held": values[counts > POINT_SHARE * len(pooled)]}


def between(values, x, rng):
    """x moved to one of the two neighbouring values, at random such that its mean stays."""
    x = np.clip(x, values[0], values[-1])
    above = np.clip(np.searchsorted(values, x), 1, len(values) - 1)
    low, high = values[above - 1], values[above]
    return np.where(rng.random(len(x)) < (x - low) / (high - low), high, low)


def distorted(X, kind: str, j: int, strength: float, law: dict, rng):
    X = X.copy()
    x, n = X[:, j], len(X)
    if kind in ("shift", "width", "factor"):
        moved = (x + strength * law["sd"] if kind == "shift" else law["mean"] + (1 + strength) * (x - law["mean"]) if kind == "width"
                 else x * (1 + strength))
        if law["values"] is not None:
            moved = between(law["values"], moved, rng)
        elif kind != "factor":
            moved = np.where(np.isin(x, law["held"]), x, moved)
        x[:] = moved
    elif kind == "dropout":
        x[rng.random(n) < strength] = 0.0
    elif kind == "decorrelate":
        moved = np.flatnonzero(rng.random(n) < strength)
        x[moved] = x[rng.permutation(moved)]
    else:  # tail-loss
        inside = x <= law["upper"]
        lost = np.flatnonzero(~inside & (rng.random(n) < strength))
        if inside.any():
            X[lost] = X[rng.choice(np.flatnonzero(inside), len(lost))]
    return X


class MixedSamples:
    """Pairs of samples of the sizes of a cell: its rows of both files (whole groups) are dealt out at random, so that the two have one
    distribution. Full simulation alone has rows for half the size only, and rows drawn twice overstate the power: a shifted copy of a
    sample differs from the sample by the roughness of its finite number of rows."""

    def __init__(self, X_r, X_g, groups_r, groups_g, most_rows: int):
        self.X, self.groups, self.reason = np.vstack([X_r, X_g]), None, None
        n_r, n_g = len(X_r), len(X_g)
        if (groups_r is None) != (groups_g is None):
            self.reason = "only one of the samples has groups, so rows cannot be exchanged between them"
            return
        if groups_r is None:
            units_r, units_g = n_r, n_g
        else:
            code_r, code_g = (np.unique(g, return_inverse=True)[1].ravel() for g in (groups_r, groups_g))
            units_r, units_g = int(code_r.max()) + 1, int(code_g.max()) + 1
            self.groups = np.concatenate([code_r, code_g + units_r])
        self.total = units_r + units_g
        share = min(1.0, most_rows / max(n_r, n_g))
        self.lower_limit = share < 1
        self.units_r, self.units_g = max(2, round(units_r * share)), max(2, round(units_g * share))

    def draw(self, rng):
        place = rng.permutation(self.total)
        if self.groups is not None:
            place = place[self.groups]
        first, second = place < self.units_r, (place >= self.units_r) & (place < self.units_r + self.units_g)
        groups = (None, None) if self.groups is None else (self.groups[first], self.groups[second])
        return self.X[first], groups[0], self.X[second], groups[1]


def cell_power(settings: Settings, X_r, X_g, groups_r, groups_g, distortion: dict, stream: list) -> dict:
    """Power for the declared strength, and the smallest strength of the scan that is found often enough."""
    config = settings.config
    sample = MixedSamples(X_r, X_g, groups_r, groups_g, config["power_rows"])
    if sample.reason:
        return {"power": None, "reason": sample.reason}
    j = settings.features.index(distortion["feature"])
    if X_r[:, j].min() == X_r[:, j].max():
        return {"power": None, "constant": True, "reason": "the feature is constant here"}
    law = law_of(X_r[:, j], sample.X[:, j])
    repeats = config["power_repeats"]

    def power(strength: float) -> dict:
        rng = np.random.default_rng([*stream, *np.frombuffer(np.float64(strength).tobytes(), dtype="uint32").tolist()])
        count = done = 0
        while done < repeats:
            first, groups_1, second, groups_2 = sample.draw(rng)
            second = distorted(second, distortion["kind"], j, strength, law, rng)
            count += finds(settings, first, second, groups_1, groups_2, int(rng.integers(2**31)))
            done += 1
            if done % EARLY_REPEATS == 0:  # enough when the power is clearly on one side of the required one
                low, high = clopper_pearson(count, done, EARLY_LEVEL)
                if low > config["minimum_power"] or high < config["minimum_power"]:
                    break
        low, high = clopper_pearson(count, done)
        return {"strength": strength, "power": count / done, "interval_68": [low, high], "repeats": done}

    declared = power(distortion["strength"])
    tried, smallest = [declared], None
    strong = declared["power"] >= config["minimum_power"]
    if strong:
        smallest = distortion["strength"]
    scan = [s for s in distortion["scan"] if (abs(s) < abs(distortion["strength"])) == strong]
    for strength in reversed(scan) if strong else scan:
        tried.append(power(strength))
        enough = tried[-1]["power"] >= config["minimum_power"]
        if enough:
            smallest = strength
        if enough != strong:
            break
    return {"power": declared["power"], "interval_68": declared["interval_68"], "repeats": declared["repeats"], "smallest_found": smallest, "tried": sorted(tried, key=lambda t: abs(t["strength"])),
            **({"lower_limit": True} if sample.lower_limit else {})}


# ---- checks before the comparison ------------------------------------------------------------------------------------

def condition_p(values_r, values_g, groups_r, groups_g, bins: int) -> float | None:
    """p-value of the comparison of a condition in both samples; None for a constant condition or too few rows."""
    ordered = np.sort(np.concatenate([values_r, values_g]))
    cuts = histogram_cuts(ordered, bins, MIN_EXPECTED * len(ordered) / min(units(len(values_r), groups_r), units(len(values_g), groups_g)))
    if len(cuts) < 2:
        return None
    return homogeneity(np.searchsorted(cuts, values_r), np.searchsorted(cuts, values_g), len(cuts), groups_r, groups_g)["p"]


def condition_terms(values):
    """(terms [rows, terms], fitted): Legendre polynomials of the pooled ranks of the conditions and their products. fitted marks those
    that describe the ratio of the spectra; the others only test whether these are enough."""
    axes = []
    for column in values.T:
        _, code, count = np.unique(column, return_inverse=True, return_counts=True)
        rank = (2 * np.cumsum(count) - count) / len(column) - 1
        axes.append([special.eval_legendre(d, rank)[code.ravel()] for d in range(1, min(6, len(count) - 1) + 1)])
    terms = [(axis[d], d < 4) for axis in axes for d in range(len(axis))]
    for first, second in itertools.combinations(axes, 2):
        terms += [(first[a] * second[b], a + b < 2) for a in range(min(3, len(first))) for b in range(min(3, len(second)))]
    return np.column_stack([t for t, _ in terms]), np.array([f for _, f in terms])


def log_spectrum_ratio(terms, is_generated):
    """ln of the density of the generated units over that of full simulation, times the ratio of their numbers: logistic regression."""
    design = np.column_stack([np.ones(len(terms)), terms])
    penalty = np.full(design.shape[1], 1e-3)
    share = is_generated.mean()
    coefficients = np.zeros(design.shape[1])
    coefficients[0] = math.log(share / (1 - share))

    def loss(c):
        odds = design @ c
        return float(np.logaddexp(0, odds).sum() - odds[is_generated].sum() + 0.5 * (penalty * c * c).sum())

    now = loss(coefficients)
    for _ in range(50):
        chance = special.expit(design @ coefficients)
        slope = design.T @ (chance - is_generated) + penalty * coefficients
        step = np.linalg.solve((design * (chance * (1 - chance))[:, None]).T @ design + np.diag(penalty), slope)
        while loss(coefficients - step) > now + 1e-9 and np.abs(step).max() > 1e-9:
            step = step / 2
        coefficients = coefficients - step
        now = loss(coefficients)
        if np.abs(step).max() < 1e-6:
            break
    return design @ coefficients


def matched_rows(first, second, conditions_r, conditions_g, groups_r, groups_g, rng, cell_r=None, cell_g=None) -> dict:
    """rows_r, rows_g: the rows (positions first, second of the samples) at matched conditions; lacking: the share of the rows of each sample
    at conditions that the other one lacks; left: p-value of a remaining difference; or reason, why the samples cannot be compared.
    With o the ratio of the spectra (generated over full simulation), a unit of full simulation is kept with probability min(1, o), a generated
    one with min(1, 1/o): the kept ones have one distribution of all conditions together. With groups whole groups are kept or
    lost. cell_r, cell_g: numbers of the bins."""
    taken = []
    for rows, values, cell, groups in ((first, conditions_r, cell_r, groups_r), (second, conditions_g, cell_g, groups_g)):
        codes = np.arange(len(rows)) if groups is None else np.unique(groups, return_inverse=True)[1].ravel()
        table = np.column_stack([np.zeros(len(rows)) if cell is None else cell, values]) + 0.0
        taken.append((codes, table, np.unique(codes, return_index=True)[1]))
    result = {"rows_r": first, "rows_g": second, "lacking": {"reference": 0.0, "generated": 0.0}, "reason": None}

    def same_lists() -> bool:
        lists = []
        for codes, table, start in taken:
            order = np.lexsort((*table.T, codes))
            lists.append(sorted(part.tobytes() for part in np.split(table[order], np.flatnonzero(np.diff(codes[order])) + 1)))
        return lists[0] == lists[1]

    if any((table != table[start][codes]).any() for codes, table, start in taken):
        if not same_lists():
            result["reason"] = "conditions vary inside the groups and the two samples do not hold the same lists of them, so they cannot be matched"
        return result
    n_r, n_g = (len(start) for *_, start in taken)
    pooled, is_generated = np.vstack([table[start] for _, table, start in taken]), np.arange(n_r + n_g) >= n_r
    if n_r == n_g and same_lists():
        return result
    keep, lacking = np.zeros(len(pooled), dtype=bool), np.zeros(2)
    for number in np.unique(pooled[:, 0]):
        inside = np.flatnonzero(pooled[:, 0] == number)
        values, generated = pooled[inside, 1:], is_generated[inside]
        smaller = int(min(generated.sum(), len(inside) - generated.sum()))
        if not smaller:
            lacking[int(generated[0])] += len(inside)
            continue
        values = values[:, values.min(axis=0) < values.max(axis=0)]
        log_ratio, needed = np.full(len(inside), math.log(generated.sum() / (~generated).sum())), 0
        if values.shape[1]:
            terms, fitted = condition_terms(values)
            needed = UNITS_PER_TERM * int(fitted.sum())
            if smaller < needed:
                result["reason"] = (f"too few rows or groups to match the conditions, {needed} are needed in each sample for {values.shape[1]} "
                                    f"condition{'s' * (values.shape[1] > 1)} that vary inside a bin")
                return result
            log_ratio = log_spectrum_ratio(terms[:, fitted], generated)
        log_ratio = log_ratio - math.log(n_g / n_r)
        keep[inside] = np.log(rng.random(len(inside))) < np.where(generated, -log_ratio, log_ratio)
        lacking += (~generated & (log_ratio < -math.log(LACKING_RATIO))).sum(), (generated & (log_ratio > math.log(LACKING_RATIO))).sum()
        if 2 * min((keep[inside] & generated).sum(), (keep[inside] & ~generated).sum()) < needed:
            result["reason"] = "the spectra of the conditions differ too much for the number of rows to be matched"
            return result
    lacking[lacking <= LACKING_UNITS] = 0
    result["lacking"] = {"reference": float(lacking[0] / n_r), "generated": float(lacking[1] / n_g)}
    result["rows_r"], result["rows_g"] = first[keep[:n_r][taken[0][0]]], second[keep[n_r:][taken[1][0]]]
    result["left"] = left_p(pooled[keep], is_generated[keep])
    return result


def left_p(pooled, is_generated) -> float | None:
    """Smallest p-value, times the number of bins, of the terms that the fit of the ratio of the spectra did not have (matched units)."""
    found = []
    for number in np.unique(pooled[:, 0]):
        inside = pooled[:, 0] == number
        values, generated = pooled[inside, 1:], is_generated[inside]
        smaller = min(generated.sum(), len(generated) - generated.sum())
        values = values[:, values.min(axis=0) < values.max(axis=0)]
        if not values.shape[1] or not smaller:
            continue
        terms, fitted = condition_terms(values)
        others = terms[:, ~fitted][:, :int(smaller) // UNITS_PER_TERM]
        if not others.shape[1]:
            continue
        design = np.column_stack([np.ones(len(terms)), terms[:, fitted]])
        others = others - design @ np.linalg.lstsq(design, others, rcond=None)[0]
        difference = others[generated].mean(axis=0) - others[~generated].mean(axis=0)
        value, vector = np.linalg.eigh(np.atleast_2d(np.cov(others.T)))
        good = value > 1e-9
        if good.any():
            size = 1 / generated.sum() + 1 / (~generated).sum()
            found.append(float(special.chdtrc(int(good.sum()), ((difference @ vector[:, good]) ** 2 / value[good]).sum() / size)))
    return min(1.0, min(found) * len(found)) if found else None


def shared_rows(X_r, X_g) -> dict:
    """Feature rows that occur twice in both files together: one copy in each file more often than in half of the cases is no chance."""
    with np.errstate(over="ignore"):
        rows = np.ascontiguousarray((np.vstack([X_r, X_g]).astype("float32") + 0.0).astype("float32"))
    keys = rows.view(np.dtype((np.void, rows.dtype.itemsize * rows.shape[1]))).ravel()
    _, code, count = np.unique(keys, return_inverse=True, return_counts=True)
    code = code.ravel()
    from_r = np.bincount(code[:len(X_r)], minlength=len(count))
    pairs = count == 2
    both, twice = int((pairs & (from_r == 1)).sum()), int(pairs.sum())
    p = float(special.bdtrc(both - 1, twice, 0.5)) if both else 1.0
    from_g = count - from_r
    return {"rows_in_both": both, "shared": p < COPY_LEVEL, "repeated_reference": float(from_r[from_r > 1].sum() / len(X_r)),
            "repeated_generated": float(from_g[from_g > 1].sum() / len(X_g))}


def listed(names) -> str:
    names = list(dict.fromkeys(names))
    return ", ".join(names[:3]) + (f" and {len(names) - 3} others" if len(names) > 3 else "")


# ---- report ----------------------------------------------------------------------------------------------------------

def make_cells(config: dict, reference: dict, generated: dict) -> tuple[list, dict]:
    """[(name, rows of full simulation, rows of the generated sample)], the single bins first, and the rows outside all bins."""
    names = cell_table(config)
    if not config["conditions"]:
        return [(ALL_BINS, np.ones(len(reference["X"]), dtype=bool), np.ones(len(generated["X"]), dtype=bool))], {"reference": 0, "generated": 0}
    numbers = []
    shape = [len(c["values"]) if "values" in c else len(c["edges"]) - 1 for c in config["conditions"]]
    for sample in (reference, generated):
        parts = [bin_numbers(sample["conditions"][c["column"]], c) for c in config["conditions"]]
        inside = np.all([p >= 0 for p in parts], axis=0)
        numbers.append(np.where(inside, np.ravel_multi_index([np.maximum(p, 0) for p in parts], shape), -1))
    cells = [(name, numbers[0] == k, numbers[1] == k) for k, name in enumerate(names)]
    if len(names) > 1:
        cells.append((ALL_BINS, numbers[0] >= 0, numbers[1] >= 0))
    reference["cell"], generated["cell"] = numbers
    return cells, {"reference": int((numbers[0] < 0).sum()), "generated": int((numbers[1] < 0).sum())}


def compare(config: dict, reference: dict, generated: dict, with_power: bool = True, descriptive: bool = True) -> tuple[str, dict]:
    """The whole report for two samples as read_sample returns them. Without power a report never says
    no-difference-found; without the descriptive part it has no distances, floors and correlations."""
    d, names = len(config["features"]), config["features"]
    reference, generated = dict(reference), dict(generated)
    pairs = [same_precision(reference["X"][:, j], generated["X"][:, j]) for j in range(d)]
    reference["X"], generated["X"] = (np.column_stack([p[k] for p in pairs]) for k in (0, 1))
    ranged = [c["column"] for c in config["conditions"] if "edges" in c]
    reference["conditions"], generated["conditions"] = dict(reference["conditions"]), dict(generated["conditions"])
    for column in ranged:
        reference["conditions"][column], generated["conditions"][column] = same_precision(reference["conditions"][column], generated["conditions"][column])
    cells, outside = make_cells(config, reference, generated)
    for name, sample in (("full simulation", reference), ("generated sample", generated)):
        if (np.abs(sample["X"]) > LARGEST_VALUE).any():
            column = int(np.argmax((np.abs(sample["X"]) > LARGEST_VALUE).any(axis=0)))
            raise InputError(f"{name}: {names[column]} has values above {LARGEST_VALUE:g}. Treat them like values that are not finite: report their number")
    settings = Settings(config, len(cells))
    several = len(cells) > 1
    checks = len(cells) * (len(ranged) + 1)
    condition_level = CONDITION_RATE / max(1, checks)
    trouble: dict = {}  # text -> cells
    notes: list = []
    untested: dict = {}  # cell -> features
    no_histogram: dict = {}
    by_chance: dict = {}  # cell -> features with a difference that groups missed by chance could explain
    entries, feature_list, split_list = [], [], []
    varied = np.zeros(d, dtype=bool)
    fixed: dict = {}  # feature -> bins where it is constant in full simulation
    strange: dict = {}  # (feature, bin) -> generated rows with another value than this constant

    used = []  # (cell, compared rows of full simulation, compared rows of the generated sample)
    for number, (cell, rows_r, rows_g) in enumerate(cells):
        rows_r, rows_g, available = np.flatnonzero(rows_r), np.flatnonzero(rows_g), {"reference": int(rows_r.sum()), "generated": int(rows_g.sum())}
        together = several and cell == ALL_BINS
        refused, left = None, None
        if (ranged or together) and min(len(rows_r), len(rows_g)) > 1:
            values = [np.column_stack([s["conditions"][c][m].astype(float) for c in ranged]) if ranged else np.empty((len(m), 0))
                      for s, m in ((reference, rows_r), (generated, rows_g))]
            bins_of = [s["cell"][m] if together else None for s, m in ((reference, rows_r), (generated, rows_g))]
            match = matched_rows(rows_r, rows_g, *values, *(None if s["groups"] is None else s["groups"][m] for s, m in ((reference, rows_r), (generated, rows_g))),
                                 np.random.default_rng([config["seed"], 3, number]), *bins_of)
            rows_r, rows_g, refused, left = match["rows_r"], match["rows_g"], match["reason"], match.get("left")
            lonely = " and ".join(f"{share:.0%} of the {'rows of full simulation' if s == 'reference' else 'generated rows'}" for s, share in match["lacking"].items() if share)
            if lonely and not together:
                trouble.setdefault(f"{lonely} are at conditions that the other sample lacks", []).append(cell)
        if not refused:
            used.append((cell, rows_r, rows_g))
        X_r, X_g = reference["X"][rows_r], generated["X"][rows_g]
        g_r, g_g = (None if s["groups"] is None else s["groups"][m] for s, m in ((reference, rows_r), (generated, rows_g)))
        label_r, label_g = (None if s["groups"] is None else s["labels"][m] for s, m in ((reference, rows_r), (generated, rows_g)))
        entry: dict = {"cell": cell, "rows": available, "compared_rows": {"reference": len(X_r), "generated": len(X_g)}, "comparable": None, "tested": False}
        entries.append(entry)
        if min(len(X_r), len(X_g)) < 2:
            empty = [s for s, X in (("full simulation", X_r), ("the generated sample", X_g)) if len(X) < 2]
            trouble.setdefault(f"nothing to compare, fewer than 2 rows in {' and '.join(empty)}", []).append(cell)
            continue
        entry["groups"] = {s: None if g is None else len(np.unique(g)) for s, g in (("reference", g_r), ("generated", g_g))}
        enough = not (few_groups(g_r, len(X_r)) or few_groups(g_g, len(X_g)))
        seen = {}
        for column in ranged if enough else ():
            p = condition_p(reference["conditions"][column][rows_r], generated["conditions"][column][rows_g], g_r, g_g, config["bins"])
            if p is not None:
                seen[column] = p
        if left is not None:
            seen["combinations"] = left
        different = [c for c, p in seen.items() if p <= condition_level]
        entry["condition_p_values"] = seen
        if different and not refused:
            refused = f"the matching did not make the distributions of {', '.join(different)} equal"
        entry["comparable"] = entry["tested"] = not refused
        if refused:
            if together:
                notes.append(f"{ALL_BINS} together not compared: {refused}; the single bins decide")
            else:
                trouble.setdefault(f"not compared, {refused} (generate at the conditions of the full simulation, or use more rows or finer bins)", []).append(cell)

        entry["features"] = {}
        constant = (X_r == X_r[0]).all(axis=0) & (X_g == X_r[0]).all(axis=0)
        varied |= ~constant
        for j, name in enumerate(names):
            if (X_r[:, j] == X_r[0, j]).all() and entry["tested"] and not together:
                fixed.setdefault(name, []).append(cell)
                if not constant[j]:
                    strange[name, cell] = int((X_g[:, j] != X_r[0, j]).sum())
            if constant[j]:
                entry["features"][name] = {"constant": float(X_r[0, j])}
                continue
            row: dict = {}
            if enough:
                found, missing = feature_tests(X_r[:, j], X_g[:, j], g_r, g_g, settings.thresholds[j], settings.bins, settings.tail,
                                               config["same_group_kind"], config["error_rate"] / 2)
                for kind, result in found.items():
                    row[kind] = result
                    if entry["tested"]:
                        if result.get("p_without_missed_groups", 1.0) <= settings.feature_level < result["p"]:
                            by_chance.setdefault(cell, []).append(name)
                        feature_list.append({"cell": cell, "feature": name, "test": kind, "result": result})
                if "histogram" in missing and entry["tested"]:
                    no_histogram.setdefault(cell, []).append(name)
                if set(missing) - {"histogram"} and entry["tested"]:
                    row["not_tested"] = sorted(set(missing) - {"histogram"})
                    untested.setdefault(cell, []).append(name)
            entry["features"][name] = row
        if not enough and not refused:
            trouble.setdefault(f"features not tested, fewer than {shift_report.MIN_GROUPS} rows or groups of equal size in a sample", []).append(cell)
        if constant.all():
            continue
        result = settings.split_test(X_r, X_g, label_r, label_g, config["seed"])
        entry["split_test"] = {k: result[k] for k in ("status", "reason", "reason_detail", "auc", "auc_se", "p", "critical_auc", "n_test_groups", "n_columns",
                                                      "perfect_separation") if k in result}
        entry["split_test"]["n_test_groups"] = {"reference": result["n_test_groups"]["reference"], "generated": result["n_test_groups"]["target"]}
        if result["status"] == "ok" and entry["tested"]:
            split_list.append({"cell": cell, "feature": None, "test": SPLIT_TEST, "result": entry["split_test"]})
        elif entry["tested"]:
            trouble.setdefault(f"split test not run, {result['reason']}", []).append(cell)
        if not descriptive:
            continue
        rng = np.random.default_rng([config["seed"], 1, number])
        entry["distances"] = distances(X_r, X_g, g_r, g_g, config["distance_scale"], rng)
        if few_groups(g_r, len(X_r)):
            entry["split_test"]["floor"] = None
        else:
            half = blocks_of(g_r, len(X_r), rng)
            half = half < (int(half.max()) + 1) // 2
            floor = {"auc": None, "auc_se": None}
            if not (X_r == X_r[0]).all():
                floor = settings.split_test(X_r[half], X_r[~half], *((None, None) if g_r is None else (g_r[half], g_r[~half])), config["seed"])
            entry["split_test"]["floor"] = {"auc": floor["auc"], "auc_se": floor["auc_se"], "rows": [int(half.sum()), int((~half).sum())]}
        try:
            drivers = shift_report.pair_drivers(X_r, np.ones(len(X_r)), g_r, X_g, np.ones(len(X_g)), g_g, names, config["pairs"])[:3]
            entry["correlations"] = [{("generated" if k == "target" else k): v for k, v in pair.items()} for pair in drivers]
        except shift_report.InputError:  # pragma: no cover
            entry["correlations"] = []

    findings = []
    for tests, count in ((feature_list, settings.feature_tests), (split_list, settings.split_tests)):
        p_values = [t["result"]["p"] for t in tests] + [1.0] * (count - len(tests))
        for checked, adjusted in zip(tests, adjust(p_values, "holm")):
            checked["result"]["adjusted_p"] = adjusted
            if adjusted <= config["error_rate"] / 2:
                findings.append({"cell": checked["cell"], "feature": checked["feature"], "test": checked["test"],
                                 **{k: v for k, v in checked["result"].items() if k in ("where", "reference", "generated", "auc", "auc_se", "p", "adjusted_p")}})
    findings.sort(key=lambda f: f["adjusted_p"])
    if not varied.all():
        trouble[f"{listed(names[j] for j in np.flatnonzero(~varied))} without any variation: nothing was tested there, leave it out"] = [ALL_BINS]
    if no_histogram:
        trouble[f"histogram not tested for {listed(n for f in no_histogram.values() for n in f)}, too few rows or groups for two bins with {MIN_EXPECTED} expected in "
                "each"] = list(no_histogram)
    if untested:
        trouble[f"tails or shares below a threshold not tested for {listed(n for f in untested.values() for n in f)}, fewer than {MIN_EXPECTED} groups are expected "
                "in them (use more groups, or a larger tail_fraction)"] = list(untested)
    if by_chance:
        trouble[f"difference of {listed(n for f in by_chance.values() for n in f)} not decided: the sample with fewer groups may miss a value that whole groups share, "
                "and chance could explain the difference. More groups in this sample settle it"] = list(by_chance)
    for (name, cell), rows in strange.items():
        if not any((f["feature"], f["cell"]) == (name, cell) for f in findings):
            trouble.setdefault(f"{name} is constant in full simulation but not in {rows} generated rows, too few for a verdict", []).append(cell)
    if fixed:
        notes.append("without power, because the feature is constant in full simulation there: " + "; ".join(f"{name} in {listed(where)}" for name, where in fixed.items()))
    if not feature_list:
        trouble.setdefault("no feature was tested", []).append(ALL_BINS)

    copies = shared_rows(reference["X"], generated["X"])
    if copies["shared"]:
        trouble.setdefault(f"{copies['rows_in_both']} rows are in both files: the samples share events, so the differences look too small", []).append(ALL_BINS)
    if copies["repeated_generated"] > max(0.01, 2 * copies["repeated_reference"]):
        notes.append(f"{copies['repeated_generated']:.1%} of the generated rows occur more than once in the generated file ({copies['repeated_reference']:.1%} in full "
                     "simulation): a generator that repeats itself, or a resampled file, whose rows are not independent")
    names_of_groups = config["group_column"]
    if None not in names_of_groups and names_of_groups[0] != names_of_groups[1] and config["kind_from_names"]:
        notes.append(f"the groups of the two samples ({' and '.join(names_of_groups)}) count as of different kinds, because the columns have different names. That "
                     "costs power. If they are one kind of thing, such as runs in both files, set same_group_kind to true")
    if any(outside.values()):
        notes.append(f"outside every condition bin and not compared: {outside['reference']} rows of full simulation, {outside['generated']} generated rows")
    if not config["conditions"]:
        notes.append("compared without conditions: a fault at some conditions only can be hidden, and a different spectrum of the conditions looks like a fault")
    negative = [f"{names[j]} ({int((generated['X'][:, j] < 0).sum())} rows)" for j, t in enumerate(settings.thresholds)
                if t is not None and (generated["X"][:, j] < 0).any() and not (reference["X"][:, j] < 0).any()]
    if negative:
        notes.append(f"negative in the generated sample and never in full simulation: {listed(negative)}")

    power = {"minimum_required": config["minimum_power"], "most_repeats": config["power_repeats"], "level_per_feature_test": settings.feature_level,
             "level_per_split_test": settings.split_level, "distortions": [], "minimum": None,
             "meaning": "fraction of injections, in one bin at a time, that the tests of this bin find; injected into the rows of both files, dealt out anew each time"}
    if with_power:
        add_power(power, trouble, config, settings, used, reference, generated)
    else:
        trouble.setdefault("the power was not computed", []).append(ALL_BINS)
    reasons = [text if where == [ALL_BINS] else f"{text}: {listed(where)}" for text, where in trouble.items()]
    if findings:
        status, verdict = "failed", "difference-found"
    elif reasons:
        status, verdict = "incomplete", "inconclusive"
    else:
        status, verdict = "ok", "no-difference-found"
    not_seen = NOT_SEEN + [shift_report.BLIND_TO[config["classifier"]]]
    return status, {
        "verdict": verdict, "reasons": reasons, "notes": notes, "findings": findings,
        "error_rate": {"whole_report": config["error_rate"], "feature_tests": settings.feature_tests, "split_tests": settings.split_tests,
                       "correction": "Holm, half of the rate for each of the two families", "conditions": CONDITION_RATE},
        "power": power, "cells": entries, "outside": outside, "shared_events": copies, "not_seen": not_seen,
        "assumption": "independent rows or groups; full simulation that the generator was not trained on",
        "generative_validation": validation_block(config, verdict, reasons, findings, entries, power, not_seen, fixed),
        "same_group_kind": None if reference["groups"] is None or generated["groups"] is None else config["same_group_kind"],
        "defaults_used": config["defaults_used"], "seed": config["seed"]}


def add_power(power: dict, trouble: dict, config, settings, cells, reference, generated) -> None:
    single = [cell for cell, *_ in cells if cell != ALL_BINS or not config["conditions"]]
    for number, distortion in enumerate(config["distortions"] if single else ()):
        record = {"kind": distortion["kind"], "feature": distortion["feature"], "strength": distortion["strength"], "cells": []}
        text = f"{distortion['kind']} {distortion['strength']:g} of {distortion['feature']}"
        weak = []
        for k, (cell, rows_r, rows_g) in enumerate(cells):
            if cell not in single or min(len(rows_r), len(rows_g)) < 2:
                continue
            groups_r, groups_g = (None if s["groups"] is None else s["groups"][m] for s, m in ((reference, rows_r), (generated, rows_g)))
            result = cell_power(settings, reference["X"][rows_r], generated["X"][rows_g], groups_r, groups_g, distortion, [config["seed"], 2, number, k])
            record["cells"].append({"cell": cell, **result})
            if result["power"] is None and not result.get("constant"):
                trouble.setdefault(f"power not computed: {result['reason']}", []).append(cell)
            elif result["power"] is not None and result["power"] < config["minimum_power"]:
                weak.append((result["power"], cell, result.get("lower_limit", False)))
        known = [c["power"] for c in record["cells"] if c["power"] is not None]
        record["power"] = min(known) if known else None
        found = [c.get("smallest_found") for c in record["cells"] if c["power"] is not None]
        record["smallest_found_in_every_bin"] = max(found, key=abs) if found and None not in found else None
        power["distortions"].append(record)
        if weak:
            value, cell, limited = min(weak)
            trouble.setdefault(f"too little power: {text} would be found with a power of {value:.2f} only ({cell}; below {config['minimum_power']:g} in {len(weak)} of "
                               f"{len(single)} bins)" + (". This is a lower limit, from fewer rows than the sample has: raise power_rows" if limited else ""),
                               []).append(ALL_BINS)
        if not known:
            trouble.setdefault(f"no power for {text}: it could not be injected in any bin", []).append(ALL_BINS)
    known = [r["power"] for r in power["distortions"]]
    power["minimum"] = min(known) if known and None not in known else None


def validation_block(config, verdict, reasons, findings, entries, power, not_seen, fixed) -> dict:
    observables = {}
    for name in config["features"]:
        rows = [(e["cell"], e["features"][name]["histogram"]) for e in entries if "histogram" in e.get("features", {}).get(name, {})]
        rows = [(cell, h) for cell, h in rows if "separation_power" in h]
        worst = max(rows, key=lambda r: r[1]["separation_power"] - r[1]["separation_power_floor"], default=None)
        observables[name] = {
            "largest_separation_power": None if worst is None else {"cell": worst[0], "value": worst[1]["separation_power"], "floor": worst[1]["separation_power_floor"]},
            "differences_found": [{"cell": f["cell"], "test": f["test"]} for f in findings if f["feature"] == name]}
    return {
        "verdict": verdict, "reasons": reasons, "observables": observables,
        "two_sample_test": {
            "method": f"{config['classifier']} classifier, trained on half of the groups and tested on the other half, with chi-square and Fisher tests per "
                      f"feature, in every condition bin; error rate {config['error_rate']:g} for the whole report",
            "power": power["minimum"], "injected_distortion": [{k: r[k] for k in ("kind", "feature", "strength", "power", "smallest_found_in_every_bin")}
                                                               for r in power["distortions"]],
            "auc": {e["cell"]: e["split_test"]["auc"] for e in entries if "split_test" in e}, "not_seen": not_seen},
        "bins_without_power": fixed,
        "conditioning_range": {c["column"]: {"values": c["values"]} if "values" in c else {"from": c["edges"][0], "to": c["edges"][-1], "edges": c["edges"]}
                               for c in config["conditions"]},
        "detector_statement": "hep-detector"}


# ---- command line ----------------------------------------------------------------------------------------------------

def run(args) -> tuple[str, dict]:
    for path in (args.reference, args.generated, args.config):
        if not Path(path).is_file():
            raise InputError(f"no such file: {path}")
    if np is None or special is None:
        return "missing-dependency", {"package": "numpy, scipy", "install": INSTALL}
    inputs = [Path(p).resolve() for p in (args.reference, args.generated, args.config)]
    if args.out:
        if Path(args.out).resolve() in inputs:
            raise InputError("--out would overwrite an input")
        if not Path(args.out).resolve().parent.is_dir():
            raise InputError(f"--out: no such folder: {Path(args.out).parent}")
    config = read_config(args.config)
    if config["classifier"] == "bdt" and importlib.util.find_spec("xgboost") is None:
        return "missing-dependency", {"package": "xgboost", "install": shift_report.INSTALL_BDT}
    try:
        samples = [read_sample(path, config, group, name, args.tree) for path, group, name in
                   zip((args.reference, args.generated), config["group_column"], ("full simulation", "generated sample"))]
        weights = [c for p in (args.reference, args.generated) for c in table_reader.table_columns(p, tree=args.tree) if "weight" in str(c).lower()]
    except table_reader.MissingDependency as exc:
        return "missing-dependency", {"package": exc.package, "install": exc.install}
    except table_reader.TableError as exc:
        raise InputError(str(exc)) from exc
    status, report = compare(config, *samples)
    weights = [c for c in dict.fromkeys(weights) if c not in config["features"]]
    if weights:
        report["notes"].append(f"not used: column {', '.join(weights)}; every row counts once")
    return status, {**report, "inputs": [{"role": role, "file": p.name, "sha256": "sha256:" + file_hash(p)}
                                         for role, p in zip(("reference", "generated", "config"), inputs)]}


def file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


def main(argv=None) -> int:
    parser = JsonArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--reference", required=True, metavar="FILE",
                        help="full-simulation table: features and condition columns")
    parser.add_argument("--generated", required=True, metavar="FILE", help="generated table with the same columns")
    parser.add_argument("--config", required=True, metavar="FILE", help="JSON: features, condition bins, declared distortions")
    parser.add_argument("--tree", help="tree of the ROOT files")
    parser.add_argument("--out", metavar="FILE", help="write the report also to this file")
    add_status_argument(parser)
    args = parser.parse_args(argv)
    try:
        status, report = run(args)
    except InputError as exc:
        status, report = "rejected", {"error": str(exc)}
    text = json.dumps({"status": status, "status_label": args.status, **report}, indent=1, allow_nan=False)
    if args.out and status not in ("rejected", "missing-dependency"):
        Path(args.out).write_text(text + "\n", encoding="utf-8")
    print(text)
    return exit_code(status)


if __name__ == "__main__":
    sys.exit(main())
