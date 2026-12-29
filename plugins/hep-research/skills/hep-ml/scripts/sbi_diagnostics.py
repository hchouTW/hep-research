#!/usr/bin/env python3
"""Check the output of a trained estimator for simulation-based inference: posterior draws, or ratio estimates, from files of any
framework. The error rate is that of the whole report, and a report that finds nothing states what it could have found.
Method and advice: <plugin root>/skills/hep-ml/references/sbi-training.md, "Diagnostics from files".

--kind posterior: simulations whose true parameters were drawn from the prior, each with L draws of the estimated posterior.
  Arrays (.npz, list columns of .parquet and .root): --truth-columns [N] and --draw-columns [N, L], one of each per parameter, or one pair
  [N, D] and [N, L, D]. First axis: simulations. Tables with one row per draw (also .csv): add --simulation-column.
  sbc       ranks of the true value among the draws, equal values in random order: L + 1 equally likely ranks
  tarp      ranks of its distance to a random point (arXiv:2302.03026), for all parameters together
  coverage  the same ranks in bins of --data-columns. These columns must be computed from the simulated data alone: never from the true
            values, never from the draws in the file. A column that is recognized as one of these is named and not used; checks that
            the values do not allow (whole numbers, few draws) are listed as not made.
  sharpness width of the posterior over the width of the prior, from the chance that two draws are closer than two true values
  --draws-are is needed. independent: serial correlation, copied draws and random numbers shared by the simulations are looked for,
  and make the report inconclusive. Shuffled chains and a bias common to all draws of a simulation cannot be seen.
  The simulations must be independent, with true values from the prior; one data set or parameter point per simulation.
  correlated: chains in the order of the sampler, without burn-in; they are thinned.
  Draws count once each: resample weighted draws to unweighted ones first; notes name unused columns with one value per draw. Memory: about 80 bytes per draw, 7 GB for 100,000 simulations
  of 1,000 draws. For larger files use fewer draws of each simulation, or a random part of the simulations.
--kind ratio: r = p1/p0 for independent, unweighted events of p1 (label 1) and p0 (label 0), as --ratio-column or as the natural
  logarithm in --log-ratio-column.
  reliability    in bins of r: number of events of p1 against the probability that r gives
  normalization  mean of this probability against the fraction of p1
  identities     E0[r] = 1 and E1[1/r] = 1; not tested, and the report inconclusive, when rare large values dominate the mean

Error rate: p-values of the rank tests come from simulated counts, so they hold for few simulations too; Holm's procedure over all tests.
Power: fraction of repeated injections of a declared fault that the report finds at the given sample size: a posterior too narrow by the
factor --power-width, or shifted by --power-shift of its width, everywhere and in one data bin; for ratios log r divided by the factor, and
shifted by the number. If one of them is below --min-power, a report without a finding is inconclusive.
Output: one JSON object on stdout, also in --out: status, status_label, verdict (miscalibrated, no-problem-found, uninformative,
inconclusive), reasons, findings, tests, power, defaults_used, and for posteriors sbi_validation for write_ml_artifact.py.
Exit codes: 0 every check ran, found nothing and had the power; 1 miscalibrated; 2 bad input; 3 inconclusive, or a package is missing.
Run: python3 <plugin root>/skills/hep-ml/scripts/sbi_diagnostics.py --estimates FILE --kind posterior --draws-are independent
  --truth-columns mu,sigma --draw-columns mu_draws,sigma_draws --data-columns x_mean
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
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # importing siblings and plugin packages leaves no __pycache__ (F-10)
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # the plugin root
from core.stats.multiplicity import adjust  # noqa: E402
from core.stats.tail_estimation import clopper_pearson  # noqa: E402
from core.status import add_status_argument, exit_code  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "assets"))
import table_reader  # noqa: E402

try:  # --help works without them; run() refuses to run without them
    import numpy as np
    from scipy import special, stats
except ImportError:  # pragma: no cover
    np = special = stats = None  # type: ignore[assignment]

INSTALL = "pip install 'numpy>=2.4,<3' 'scipy>=1.17,<2'"
DISTANCE = "distance to a random point"
LEVELS = (0.68, 0.95)      # central intervals whose coverage is listed
MIN_TOYS = 20_000          # simulated count tables behind a p-value; more when there are many tests
MAX_TOYS = 4_000_000
POWER_TOYS = 4000
BIN_SIMULATIONS = 300      # simulations per data bin that the default aims at
UNINFORMATIVE = 0.95       # posterior width over prior width from which a parameter counts as uninformative
SERIAL_LIMIT = 0.01        # mean autocorrelation of draws called independent that is reported
THINNED_LIMIT = 0.02       # largest autocorrelation left after thinning
TAIL_LIMIT = 0.1           # skewness of r over sqrt(events) up to which the normal error of its mean is used
MIN_FOR_COLUMN_CHECK = 200
COLUMN_PAIRS = 5000        # neighbours in a data column that are compared
COARSE = 100               # fewer distinct values than this: whole numbers or classes, where equal values are no sign of a copy
LARGEST_LIMIT = 0.1        # chains too few or too short to show an autocorrelation below this are not tested
SPLIT_EXPLAINED = 0.01     # share of the class variance explained by r below which r is called uninformative


class InputError(ValueError):
    """Bad input: exit 2."""


class JsonArgumentParser(argparse.ArgumentParser):
    """argparse that also prints the reason as JSON on stdout: exit 2 = invalid input."""

    def error(self, message):
        print(json.dumps({"status": "rejected", "error": message}, indent=1))
        self.print_usage(sys.stderr)
        self.exit(2, f"{self.prog}: error: {message}\n")


def existing_file(path: str) -> Path:
    if not Path(path).is_file():
        raise InputError(f"no such file: {path}")
    return Path(path)


def names_of(text: str | None) -> list[str]:
    names = [x.strip() for x in (text or "").split(",") if x.strip()]
    if len(set(names)) != len(names):
        raise InputError(f"a column is named twice: {text}")
    return names


# ---- reading ---------------------------------------------------------------------------------------------------------

def finite(name: str, values):
    bad = ~np.isfinite(values)
    if bad.any():
        rows = np.unique(np.nonzero(bad)[0])
        raise InputError(f"{name}: {int(bad.sum())} values that are not finite, in {len(rows)} rows (first: {rows[:5].tolist()}, counted "
                         "from 0). A failed simulation is a result: count it, and leave it out of the file only with a statement that "
                         "the report covers the others")
    return values


def equal_lengths(name: str, rows, correlated: bool, rng):
    """[N, L] from one array per simulation; the shortest length for all: the first draws of a chain, a random choice of others."""
    lengths = np.array([len(r) for r in rows])
    if not lengths.size or lengths.min() < 1:
        raise InputError(f"{name}: a simulation without draws")
    keep = int(lengths.min())
    if keep == lengths.max() or correlated:
        return np.stack([np.asarray(r[:keep], dtype="float64") for r in rows]), keep, None
    order = [np.sort(rng.permutation(n)[:keep]) for n in lengths]
    return np.stack([np.asarray(r, dtype="float64")[k] for r, k in zip(rows, order)]), keep, order


def only_text(args, name) -> bool:
    """True if the column was read as text and no cell is a finite number: names, no weights with a few empty cells."""
    try:
        cells = table_reader.read_table(args.estimates, [name], as_stored=(name,), tree=args.tree)[name]
    except table_reader.TableError:
        return False

    def finite_number(cell):
        try:
            return math.isfinite(float(cell))
        except (TypeError, ValueError, OverflowError):
            return False
    return cells.dtype.kind == "U" and not any(map(finite_number, cells.ravel().tolist()))


def unused_columns(args, used, per_draw) -> list[str]:
    """Notes on the columns that may hold weights: by their name, or because they have one value per draw. One is read at a time."""
    notes = []
    for name in table_reader.table_columns(args.estimates, tree=args.tree):
        if name in used:
            continue
        if "weight" in str(name).lower():
            notes.append(f"column {name} is not used: every draw and every simulation counts once. Weighted draws must be resampled to unweighted ones first")
            continue
        try:
            values = table_reader.read_table(args.estimates, [name], tree=args.tree)[name]
        except table_reader.TableError as exc:
            if not only_text(args, name):
                notes.append(f"column {name} is not used and could not be read as numbers ({exc}): if these are weights of the draws, this "
                             "report does not hold; resample the draws to unweighted ones first")
            continue
        if per_draw(values):
            notes.append(f"column {name} is not used, and has one value per draw: if these are weights, this report does not hold; "
                         "resample the draws to unweighted ones first")
    return notes


def read_posterior(args, rng):
    """names, truth [N, D], draws [N, L, D], data {name: [N]}, notes."""
    truth_names, draw_names = names_of(args.truth_columns), names_of(args.draw_columns)
    data_names = names_of(args.data_columns)
    if not truth_names or len(truth_names) != len(draw_names):
        raise InputError("--truth-columns and --draw-columns need the same number of names, in the same order")
    for name in data_names:
        if name in truth_names or name in draw_names:
            raise InputError(f"--data-columns: {name} is a column of true values or of draws. Bins of the true value are not nominal for "
                             "a correct posterior, and the draws share their fluctuation with the test")
    correlated = args.draws_are == "correlated"
    notes: list[str] = []
    wanted = truth_names + draw_names + data_names
    if len(set(wanted)) != len(wanted):
        raise InputError("a column is used for two purposes")
    if args.simulation_column:
        if args.simulation_column in wanted:
            raise InputError("--simulation-column is also named as another column")
        table = table_reader.read_table(args.estimates, wanted + [args.simulation_column], as_stored=(args.simulation_column,), tree=args.tree)
        ids = table[args.simulation_column]
        if ids.ndim != 1 or not len(ids):
            raise InputError("--simulation-column needs one value per row, and at least one row")
        if ids.dtype.kind == "f":
            finite(args.simulation_column, ids)
        for name in wanted:
            if table[name].ndim != 1 or table[name].dtype == object:
                raise InputError(f"{name}: with --simulation-column every column has one number per row")
            finite(name, table[name])
        _, group = np.unique(ids, return_inverse=True)
        order = np.argsort(group, kind="stable")
        starts = np.concatenate([[0], np.flatnonzero(np.diff(group[order])) + 1])
        for name in truth_names + data_names:
            values = table[name][order]
            if (np.maximum.reduceat(values, starts) != np.minimum.reduceat(values, starts)).any():
                raise InputError(f"{name}: differs between rows of one simulation")
            table[name] = values[starts]
        columns = {name: np.split(table[name][order], starts[1:]) for name in draw_names}

        def varies_within_simulation(values):
            values = values[order] if values.ndim == 1 else np.zeros(1)
            return len(values) == len(order) and (np.maximum.reduceat(values, starts) != np.minimum.reduceat(values, starts)).any()
        notes += unused_columns(args, {*wanted, args.simulation_column}, varies_within_simulation)
    else:
        table = table_reader.read_table(args.estimates, wanted, tree=args.tree)
        for name in truth_names + data_names:
            if table[name].dtype == object:
                raise InputError(f"{name}: needs one number per simulation")
            finite(name, table[name])
        columns = {name: table[name] for name in draw_names}
        first_draws = columns[draw_names[0]]

        def shaped_like_draws(values):
            if values.dtype == object or first_draws.dtype == object:
                return [np.shape(row)[:1] for row in values] == [np.shape(row)[:1] for row in first_draws]
            return values.ndim > 1 and values.shape[:2] == first_draws.shape[:2]
        notes += unused_columns(args, {*wanted, args.simulation_column}, shaped_like_draws)
    count = len(table[truth_names[0]])
    if not count:
        raise InputError("no simulations in the file")
    for name in data_names:
        table[name] = table[name].reshape(count, -1)
        if table[name].shape[1] != 1:
            raise InputError(f"{name}: a data column has one number per simulation")
        table[name] = table[name][:, 0]
    draws, kept = [], []
    if any(not isinstance(columns[n], np.ndarray) or columns[n].dtype == object for n in draw_names):
        lengths = [np.array([len(r) for r in columns[n]]) for n in draw_names]
        if any((x != lengths[0]).any() for x in lengths):
            raise InputError("the parameters have different numbers of draws in one simulation")
        first = None
        for name in draw_names:
            if first is None:
                array, keep, first = equal_lengths(name, columns[name], correlated, rng)
            else:
                array = np.stack([np.asarray(r, dtype="float64")[:keep] if first is None else np.asarray(r, dtype="float64")[k]
                                  for r, k in zip(columns[name], first or [None] * count)])
            draws.append(array)
            kept.append(keep)
        if lengths[0].min() != lengths[0].max():
            notes.append(f"the simulations have {lengths[0].min()} to {lengths[0].max()} draws; {kept[0]} of each are used, "
                         + ("the first of the chain" if correlated else "chosen at random"))
        draws = np.stack(draws, axis=2)
        truth = np.stack([table[n].reshape(count, -1)[:, 0] for n in truth_names], axis=1)
    elif len(truth_names) == 1:
        truth, draws = table[truth_names[0]], columns[draw_names[0]]
        truth = truth.reshape(count, -1) if truth.ndim < 3 else truth
        draws = draws[:, :, None] if draws.ndim == 2 else draws
        if truth.ndim != 2 or draws.ndim != 3 or draws.shape[2] != truth.shape[1]:
            raise InputError(f"shapes {table[truth_names[0]].shape} of {truth_names[0]} and {columns[draw_names[0]].shape} of {draw_names[0]} do "
                             "not fit: [N] with [N, L], or [N, D] with [N, L, D]; the first axis is the simulation. Tables with one row "
                             "per draw need --simulation-column")
    else:
        for t, d in zip(truth_names, draw_names):
            if table[t].reshape(count, -1).shape[1] != 1 or columns[d].ndim not in (2, 3) or columns[d].reshape(count, -1).shape[1] != columns[d].shape[1]:
                raise InputError(f"{t}, {d}: with several columns each parameter has true values [N] and draws [N, L]")
        if len({columns[d].shape[1] for d in draw_names}) != 1:
            raise InputError("the parameters have different numbers of draws")
        truth = np.stack([table[t].reshape(count) for t in truth_names], axis=1)
        draws = np.stack([columns[d].reshape(count, -1) for d in draw_names], axis=2)
    if draws.shape[1] < 1 or truth.shape[1] < 1:
        raise InputError("no draws or no parameters in the file")
    finite("draws", draws)
    if count == draws.shape[1]:
        notes.append(f"{count} simulations and {count} draws: the shape cannot show whether the axes are in the right order")
    names = truth_names if len(truth_names) == truth.shape[1] else [f"{truth_names[0]}[{k}]" for k in range(truth.shape[1])]
    for k in range(truth.shape[1]):  # single precision on one side only would split equal values: round both, a function of the parameter
        with np.errstate(over="ignore"):
            t32, d32 = truth[:, k].astype("float32"), draws[:, :, k].astype("float32")
        if (np.array_equal(t32, truth[:, k]) or np.array_equal(d32, draws[:, :, k])) and np.isfinite(t32).all() and np.isfinite(d32).all():
            truth[:, k], draws[:, :, k] = t32, d32
    return names, truth, draws, {n: table[n] for n in data_names}, notes


# ---- ranks and their null distribution -------------------------------------------------------------------------------

def random_ranks(truth, draws, rng):
    """Rank 0..L of each true value among its L draws; equal values in random order."""
    below = (draws < truth[:, None]).sum(axis=1)
    equal = (draws == truth[:, None]).sum(axis=1)
    return below + rng.integers(0, equal + 1)


def rank_groups(draws: int, simulations: int):
    """Edges and expected shares of the groups of neighbouring ranks 0..draws."""
    groups = min(draws + 1, max(5, min(20, simulations // 20)))
    edges = np.arange(groups + 1) * (draws + 1) // groups
    return edges, np.diff(edges) / (draws + 1)


def shape_scores(edges, shares):
    """The first two orthonormal polynomials of the rank over the groups: shift and width."""
    x = (edges[:-1] + edges[1:] - 1) / 2.0
    x = x / max(x.max(), 1.0)
    rows, basis = [], [np.ones(len(x))]
    for power in (1, 2)[: len(x) - 1]:
        v = x ** power
        for _ in range(2):  # twice: rounding
            for b in basis:
                v = v - (shares * v * b).sum() * b
        v = v / math.sqrt((shares * v * v).sum())
        basis.append(v)
        rows.append(v)
    return np.array(rows).reshape(len(rows), len(x))


def count_statistics(counts, shares, scores):
    n = counts.sum(axis=-1, keepdims=True)
    pearson = ((counts - n * shares) ** 2 / (n * shares)).sum(axis=-1)
    smooth = ((counts @ scores.T) ** 2).sum(axis=-1) / n[..., 0]
    return np.round(pearson, 7), np.round(smooth, 7)  # equal tables give equal values


class RankTest:
    """Test of uniform ranks 0..draws for n simulations, from simulated count tables."""

    def __init__(self, draws: int, simulations: int, toys: int, rng):
        self.edges, self.shares = rank_groups(draws, simulations)
        self.scores = shape_scores(self.edges, self.shares)
        self.n, self.toys = simulations, toys
        parts = [count_statistics(rng.multinomial(simulations, self.shares, size=min(100_000, toys - k)), self.shares, self.scores)
                 for k in range(0, toys, 100_000)]
        pearson, smooth = (np.concatenate(p) for p in zip(*parts))
        self.sorted = np.sort(pearson), np.sort(smooth)
        self.smaller = np.sort(np.minimum(self._tail(0, pearson), self._tail(1, smooth)))

    def _tail(self, which, values, extra=0):
        return (extra + self.toys - np.searchsorted(self.sorted[which], values, side="left")) / (self.toys + 1)

    def p_values(self, counts):
        pearson, smooth = count_statistics(np.atleast_2d(counts), self.shares, self.scores)
        smaller = np.minimum(self._tail(0, pearson, 1), self._tail(1, smooth, 1))
        return (1 + np.searchsorted(self.smaller, smaller + 1e-12, side="right")) / (self.toys + 1)

    def counts(self, ranks):
        return np.histogram(ranks, bins=np.append(self.edges[:-1], self.edges[-1]) - 0.5)[0]


def rank_shape(ranks, draws: int) -> dict:
    """Shift and width of the posterior as the ranks show them, in normal scores."""
    scores = special.ndtri((np.arange(draws + 1) + 0.5) / (draws + 1))
    z = scores[ranks]
    n, mean = len(z), float(z.mean())
    spread = float(z.std() / scores.std()) if draws else 1.0
    seen = []
    if abs(mean) * math.sqrt(n) > 3 * max(spread, 0.1):
        seen.append((abs(mean), "shifted-low" if mean > 0 else "shifted-high"))
    if draws > 1:
        change = abs(math.log(max(spread, 1e-3)))
        if change * math.sqrt(2 * n) > 3:
            seen.append((change, "too-narrow" if spread > 1 else "too-wide"))
    return {"shape": [name for _, name in sorted(seen, reverse=True)] or ["other"], "posterior_shift_in_widths": round(-mean, 4),
            "true_spread_over_posterior_width": round(spread, 4)}


def interval_coverage(ranks, draws: int) -> list[dict]:
    """Central intervals by ranks: a..L-a are accepted, nominal (L + 1 - 2a)/(L + 1)."""
    out = []
    for level in LEVELS:
        cut = max(1, round((1 - level) * (draws + 1) / 2))
        if draws + 1 - 2 * cut < 1:
            continue
        inside = int(((ranks >= cut) & (ranks <= draws - cut)).sum())
        low, high = clopper_pearson(inside, len(ranks))
        out.append({"nominal": (draws + 1 - 2 * cut) / (draws + 1), "observed": inside / len(ranks), "interval_68": [low, high]})
    return out


def distance_box(truth, draws):
    """Box of the reference points and scales: from true values and draws together, so that no value is singled out."""
    step = max(1, len(truth) // 2000)
    pooled = np.concatenate([truth[::step, None, :], draws[::step]], axis=1).reshape(-1, truth.shape[1])
    low, high = np.quantile(pooled, [0.005, 0.995], axis=0)
    flat = high <= low
    low, high = np.where(flat, pooled.min(axis=0), low), np.where(flat, pooled.max(axis=0), high)
    return low, high


def distance_ranks(truth, draws, reference, low, high, rng):
    used = high > low
    if not used.any():
        return None
    out = np.empty(len(truth), dtype=np.int64)
    rows = max(1, 4_000_000 // (draws.shape[1] * draws.shape[2]))
    for k in range(0, len(truth), rows):
        part = slice(k, k + rows)
        both = np.concatenate([truth[part, None, :], draws[part]], axis=1)[:, :, used]
        d = (((both - reference[part, None, :][:, :, used]) / (high - low)[used]) ** 2).sum(axis=2)
        out[part] = random_ranks(d[:, 0], d[:, 1:], rng)
    return out


# ---- bins of the data ------------------------------------------------------------------------------------------------

def equal_content_bins(values, bins: int):
    """Bin number of each value; neighbouring bins of about equal content, equal values together, no empty bin."""
    distinct, group, counts = np.unique(values, return_inverse=True, return_counts=True)
    target, number, filled = len(values) / bins, 0, 0
    of_value = np.empty(len(distinct), dtype=np.int64)
    for k, c in enumerate(counts):
        of_value[k] = number
        filled += c
        if filled >= target * (1 - 1e-9):
            number, filled = number + 1, 0
    if filled and number and filled < target / 2:  # a small rest joins the last bin
        of_value[of_value == number] = number - 1
    return of_value[group]


def closeness(gap, draw_gaps, rng):
    """Position in (0, 1) of each gap among the gaps of the draws, equal values in random order: uniform if they have one law."""
    below, equal = (draw_gaps < gap[:, None]).sum(axis=1), (draw_gaps == gap[:, None]).sum(axis=1)
    return (below + rng.random(len(gap)) * (equal + 1)) / (draw_gaps.shape[1] + 1)


def computed_from_truth(column, truth, draws, names, first, second, rng) -> tuple[str | None, list[str]]:
    """Neighbours in a data column have true values as far apart as two draws of the same two simulations, if the posterior is right. The
    comparison is made pair by pair, so the width of the posterior may differ from simulation to simulation."""
    rows, notes = np.concatenate([first, second]), []
    reading = ": it was computed from it, or the data fix this value far better than the posterior says"
    values = column[rows] - column[rows].mean()
    design = np.column_stack([np.ones(len(rows)), truth[rows] - truth[rows].mean(axis=0)])
    solution = np.linalg.lstsq(design, values, rcond=None)[0]
    rest = values - design @ solution
    if values.std() > 0 and rest.std() < 1e-3 * values.std():
        moved = ((draws[rows] - truth[rows][:, None]) * solution[1:]).sum(axis=2)
        unit = 1e-9 * values.std()  # draws of a simulation without noise obey the relation up to the rounding of the computer
        if (closeness(np.abs(rest) // unit, np.abs(rest[:, None] - moved) // unit, rng) <= 0.1).mean() > 0.9:
            return "is a linear function of the true values, which the draws do not follow" + reading, notes
    for k, name in enumerate(names):
        t, d = truth[:, k], draws[:, :, k]
        gap, draw_gaps = np.abs(t[first] - t[second]), np.abs(d[first] - d[second])
        place = closeness(gap, draw_gaps, rng)
        distinct, dense = np.unique(t, return_inverse=True)
        if len(distinct) < COARSE:  # whole numbers and classes: neighbours are equal, except at the few borders
            differ, expected = int((gap > 0).sum()), float((draw_gaps > 0).mean(axis=1).sum())
            fixed = differ <= len(distinct) and expected >= 20 + 4 * differ
        else:
            near = (np.abs(dense[first] - dense[second]) <= 3).mean()
            fixed = near >= 0.2 and (place <= 0.1).mean() >= 0.1 + max(0.15, 1.5 / math.sqrt(len(gap)))
        if fixed:
            return f"fixes the true value of {name} far better than the posterior does" + reading, notes
        closer = float(1 - place.mean())
        if closer > 0.6 and (closer - 0.5) * math.sqrt(12 * len(gap)) > 5:
            notes.append(f"given this column, {name} varies less than its posterior says (true values closer than draws in {closer:.0%} of the pairs): either the "
                         "posterior is too wide or does not use the information in the column, or the column was computed from the true value; "
                         "then a finding in its bins means nothing")
    return None, notes


def computed_from_draws(column, truth, draws, names, first, second, rng) -> tuple[str | None, list[str]]:
    """Halves a, b of the draws of two neighbours 1 and 2 in the column: a1 + b1 is as far from a2 + b2 as a1 + a2 from b1 + b2, and as
    a1 + b2 from b1 + a2, when the column knows the data only: four values of one law. A column computed from the draws brings a1 + b1
    and a2 + b2 together. This holds for every law, also with equal values."""
    rows = np.concatenate([first, second])
    column, truth, draws = column[rows], truth[rows], draws[rows]
    first, second = np.arange(len(first)), np.arange(len(first), len(rows))
    count, length, _ = draws.shape
    unchecked: list[str] = []
    half = length // 2
    noise_of_means = []
    order = rng.random((count, length), dtype="float32").argsort(axis=1)  # the draws may be sorted; one order for all parameters
    for k, name in enumerate(names):
        d = draws[:, :, k]
        own = (d == column[:, None]).any(axis=1) | (d.astype("float32") == column.astype("float32")[:, None]).any(axis=1)
        if own.all() and (d.max(axis=1) > d.min(axis=1)).mean() > 0.5:
            if (d == truth[:, k][:, None]).any(axis=1).mean() < 0.5:
                return f"is one of the draws of {name}", unchecked
            unchecked.append(f"whether it is one of the draws of {name}: these values repeat too often")
        if length < 4:
            continue
        mixed = np.take_along_axis(d, order, axis=1)
        parts = mixed[:, :half], mixed[:, half: 2 * half]
        for what, f in (("mean", lambda a: a.mean(axis=1)), ("median", lambda a: np.median(a, axis=1)), ("spread", lambda a: a.std(axis=1)),
                        ("16% quantile", lambda a: np.quantile(a, 0.16, axis=1)), ("84% quantile", lambda a: np.quantile(a, 0.84, axis=1))):
            one, two = f(parts[0]), f(parts[1])
            if what == "mean":
                noise_of_means.append((one - two) / 2)
            a1, a2, b1, b2 = one[first], one[second], two[first], two[second]
            gap, others = np.abs(a1 + b1 - a2 - b2), np.abs(np.stack([a1 + a2 - b1 - b2, a1 + b2 - b1 - a2], axis=1))
            if ((others == gap[:, None]).all(axis=1)).mean() > 0.5:
                unchecked.append(f"whether it was computed from the {what} of the draws of {name}: this takes few values")
                continue
            share = float((closeness(gap, others, rng) <= 1 / 3).mean())
            if share > 1 / 3 + max(0.1, 2.4 / math.sqrt(len(first))):
                return f"follows the {what} of the tested draws of {name} more closely than their random fluctuation allows", unchecked
    if length < 4:
        return None, [*unchecked, "whether it was computed from the draws: fewer than 4 draws"]
    means = draws.mean(axis=1)
    design = np.column_stack([np.ones(count), means - means.mean(axis=0)])
    solution = np.linalg.lstsq(design, column - column.mean(), rcond=None)[0]
    rest = column - column.mean() - design @ solution
    noise = np.abs(np.column_stack(noise_of_means) @ solution[1:])
    if ((np.abs(rest) < 0.25 * noise) & (noise > 1e-9 * column.std())).mean() > 0.5:
        return "is a linear function of the means of the draws", unchecked
    return None, unchecked


def data_column_problem(column, truth, draws, names, rng):
    """(reason to refuse the column or None, notes, checks that could not be made)."""
    count, length, _ = draws.shape
    for k, name in enumerate(names):
        if np.array_equal(column, truth[:, k]) or np.array_equal(column.astype("float32"), truth[:, k].astype("float32")):
            return f"is the true value of {name}", [], []
        if (draws[:, :, k] == column[:, None]).all(axis=0).any() and count > 1 and (draws[:, :, k].max(axis=1) > draws[:, :, k].min(axis=1)).mean() > 0.5:
            return f"is one of the draws of {name}", [], []
    if count < MIN_FOR_COLUMN_CHECK or length < 3:
        return None, [], [f"whether it was computed from the true value or the draws: needs {MIN_FOR_COLUMN_CHECK} simulations and 3 draws"]
    mixed = rng.permutation(count)  # equal values of the column in random order, whatever the order of the file
    order = mixed[np.argsort(column[mixed], kind="stable")]
    first, second = order[: count // 2 * 2: 2], order[1::2]
    if len(first) > COLUMN_PAIRS:
        some = rng.permutation(len(first))[:COLUMN_PAIRS]
        first, second = first[some], second[some]
    problem, notes = computed_from_truth(column, truth, draws, names, first, second, rng)
    if problem:
        return problem, notes, []
    problem, unchecked = computed_from_draws(column, truth, draws, names, first, second, rng)
    return problem, notes, unchecked


# ---- independence of the draws ---------------------------------------------------------------------------------------

def chain_ranks(draws):
    """Within-chain ranks, centred, unit variance; rows without variation are left out. None for sorted rows, whose order says nothing."""
    varied = draws.max(axis=1) > draws.min(axis=1)
    x = draws[varied]
    if not len(x) or x.shape[1] < 4:
        return None, varied
    step = np.diff(x, axis=1)
    if ((step >= 0).all(axis=1) | (step <= 0).all(axis=1)).mean() > 0.5:
        return None, varied
    ranks = stats.rankdata(x, axis=1)
    ranks -= ranks.mean(axis=1, keepdims=True)
    return ranks / ranks.std(axis=1, keepdims=True), varied


def folded(z):
    f = np.abs(z)
    f = f - f.mean(axis=1, keepdims=True)
    spread = f.std(axis=1, keepdims=True)
    return np.divide(f, spread, out=np.zeros_like(f), where=spread > 1e-12)


def dependence_found(draws, truth, names) -> tuple[list[str], list[str]]:
    """What speaks against draws that are called independent, and what could not be looked at."""
    found, unseen = [], []
    count, length, _ = draws.shape
    for k, name in enumerate(names):
        x = draws[:, :, k]
        z, _ = chain_ranks(x)
        if z is None:
            unseen.append(f"{name}: the draws are sorted, constant or fewer than 4, so their order shows no correlation")
        else:
            for f in (z, folded(z)):
                mean = float((f[:, :-1] * f[:, 1:]).sum(axis=1).mean() / length + 1 / length)  # -1/L for independent draws
                if abs(mean) > SERIAL_LIMIT and abs(mean) * math.sqrt(len(f) * length) > 5:
                    found.append(f"{name}: successive draws are correlated ({mean:.3f} on average)")
                    break
            total = float((z.sum(axis=0) ** 2).sum() / len(z))
            if len(z) > 1 and stats.chi2.sf(total * (length - 1) / length, length - 1) < 1e-9:
                found.append(f"{name}: the draws of different simulations rise and fall together, as with the same random numbers")
        if length < 2:
            continue
        ordered = np.sort(x, axis=1) + 0.0
        copies, reason = copied_draws(ordered, x, truth[:, k])
        if copies:
            found.append(f"{name}: draws are copies of each other (resampled, or a chain that stood still)")
        elif reason:
            unseen.append(f"{name}: {reason}")
        equal, reason = equal_simulations(ordered)
        if equal:
            found.append(f"{name}: different simulations have the same draws")
        elif reason:
            unseen.append(f"{name}: {reason}")
    return found, unseen


def runs_of_equal(ordered):
    """Of sorted rows: every distinct value of a row, how often it occurs there, and its row."""
    starts = np.concatenate([np.ones((len(ordered), 1), dtype=bool), ordered[:, 1:] != ordered[:, :-1]], axis=1)
    return ordered[starts], np.diff(np.append(np.flatnonzero(starts.ravel()), starts.size)), np.nonzero(starts)[0]


def more_equal_than_rounding(values, sizes, row) -> bool:
    """Rounded independent values are equal about as often as they differ by one unit of the rounding, half of the pairs either way."""
    pairs = float((sizes * (sizes - 1.0)).sum() / 2)
    inside = row[1:] == row[:-1]
    gap = np.where(inside, np.diff(values), np.inf)
    unit = np.full(int(row.max()) + 1, np.inf)
    np.minimum.at(unit, row[1:], gap)
    beside = float((sizes[1:] * sizes[:-1] * 1.0)[inside & (gap <= 1.5 * unit[row[1:]])].sum() / 2)
    return pairs > 3 * beside + 3


def copied_draws(ordered, draws, truth) -> tuple[bool, str | None]:
    """Copies make draws equal more often than rounding does, and more often than a draw equals the true value."""
    count, length = ordered.shape
    if not (ordered[:, 1:] == ordered[:, :-1]).any():
        return False, None
    part = np.unique(np.linspace(0, count - 1, min(count, 5000)).astype(int))
    values, sizes, row = runs_of_equal(ordered[part])
    distinct, where = np.unique(values, return_inverse=True)
    if len(distinct) < min(COARSE, 0.5 * len(part) * length):
        return False, "whole numbers or classes: copied draws and shared parameter points cannot be told from equal values"
    share = np.bincount(where, weights=sizes) / sizes.sum()
    single = (share >= 0.01) & (share > 10 * np.median(share))  # a value with a probability of its own, such as a bound
    kept = ~single[where]
    if not kept.any():
        return False, None
    values, sizes, row = values[kept], sizes[kept], row[kept]
    within = float((sizes * (sizes - 1.0)).sum() / (len(part) * length * (length - 1)))
    with_truth = (draws == truth[:, None]).mean(axis=1) * ~np.isin(truth, distinct[single])
    by_chance = float(with_truth.mean() + 4 * with_truth.std() / math.sqrt(count) + 3 / (count * length))
    return within * length > 0.02 and within > 3 * by_chance and more_equal_than_rounding(values, sizes, row), None


def equal_simulations(ordered) -> tuple[bool, str | None]:
    """Simulations with the same draws, unless that many can agree by chance, as for whole numbers and few draws."""
    count, length = ordered.shape
    numbers: dict = {}
    for k, r in enumerate(ordered):
        numbers.setdefault(hashlib.blake2b(r.tobytes(), digest_size=16).digest(), []).append(k)
    doubles = [members for members in numbers.values() if len(members) > 1 and ordered[members[0], 0] < ordered[members[0], -1]]
    extra = sum(len(m) - 1 for m in doubles)
    if extra <= 0.01 * count:
        return False, None
    unique = np.array([m[0] for m in numbers.values()])
    unique = unique[np.unique(np.linspace(0, len(unique) - 1, min(len(unique), 5000)).astype(int))]
    distinct, times = np.unique(runs_of_equal(ordered[unique])[0], return_counts=True)
    improbable = tried = 0
    for members in doubles[:: max(1, len(doubles) // 500)]:
        values, sizes, _ = runs_of_equal(ordered[members[:1]])
        place = np.minimum(np.searchsorted(distinct, values), len(distinct) - 1)
        elsewhere = np.where(distinct[place] == values, times[place], 0) - np.isin(members[0], unique)
        # an upper bound of the probability of these draws: 100 times the frequency in the file, or the frequency in the row
        chance = np.where(elsewhere <= 0, 0.0, np.where(sizes > 1, sizes / length, np.minimum(1.0, 100 * elsewhere / (len(unique) * length))))
        tried += len(members) - 1
        if (chance == 0).any() or (special.gammaln(length + 1) - special.gammaln(sizes + 1).sum() + (sizes * np.log(chance)).sum()
                                   + math.log(count)) < math.log(0.01):
            improbable += len(members) - 1
    if improbable / tried * extra > 0.01 * count:
        return True, None
    return False, "different simulations have equal draws, as often as such values can agree by chance"


def thinning(draws, names, groups) -> tuple[int | None, dict]:
    """Smallest lag at which the mean autocorrelation is small for every parameter and in every group of simulations."""
    count, length, _ = draws.shape
    longest = length // 10
    record: dict = {"chain_length": length}
    if longest < 1:
        return None, {**record, "reason": "fewer than 10 states per chain"}
    good, size = np.ones(longest + 1, dtype=bool), 2 ** math.ceil(math.log2(2 * length))
    good[0] = False
    least, largest = math.inf, THINNED_LIMIT
    for k, name in enumerate(names):
        z, varied = chain_ranks(draws[:, :, k])
        if z is None:
            if varied.any():
                return None, {**record, "reason": f"{name}: the chains are sorted or shorter than 4, their order is lost"}
            continue
        for f in (z, folded(z)):
            acf = np.empty((len(f), longest + 1), dtype="float32")
            for a in range(0, len(f), 2000):
                part = np.fft.irfft(np.abs(np.fft.rfft(f[a:a + 2000], size, axis=1)) ** 2, size, axis=1)[:, : longest + 1]
                acf[a:a + 2000] = part / (length - np.arange(longest + 1))
            for member in groups:
                rows = member[varied]
                if not rows.any():
                    continue
                rho = acf[rows].mean(axis=0).astype("float64")
                below = np.flatnonzero(rho < 0.02)
                time = max(1.0, 1 + 2 * rho[1: below[0] if len(below) else None].sum())
                rho = rho + time / length  # the chain mean takes this much away
                limit = max(THINNED_LIMIT, 3 * math.sqrt(time / (rows.sum() * length)))  # 3 standard errors, when these are larger
                largest = max(largest, limit)
                good &= np.abs(rho) <= limit
                least = min(least, length / time)
    lags = [t for t in range(1, longest + 1) if good[t] and (2 * t > longest or good[2 * t]) and (3 * t > longest or good[3 * t])]
    record["effective_size"] = None if math.isinf(least) else round(least, 1)
    record["autocorrelation_limit"] = round(largest, 4)
    if largest > LARGEST_LIMIT:
        return None, {**record, "reason": f"too few or too short chains: an autocorrelation below {largest:.2f} cannot be shown"}
    if not lags:
        return None, {**record, "reason": f"the chains are correlated over more than a tenth of their length ({longest} states)"}
    return lags[0], {**record, "every": lags[0], "kept": len(range(0, length, lags[0]))}


# ---- posterior report ------------------------------------------------------------------------------------------------

def faulty_shares(cumulative, sorted_draws, edges):
    """Share of each rank group when the true value follows a faulty law: one draw takes its place, the other L - 1 remain."""
    length = sorted_draws.shape[1]
    mass = cumulative(np.arange(length + 1) / length)
    if not (sorted_draws[:, 1:] == sorted_draws[:, :-1]).any():
        return np.add.reduceat(np.diff(mass), edges[:-1])[None]
    out = np.empty((len(sorted_draws), len(edges) - 1))
    index = np.arange(length)
    for k in range(0, len(sorted_draws), 2000):
        s = sorted_draws[k:k + 2000]
        first = np.concatenate([np.ones((len(s), 1), dtype=bool), s[:, 1:] != s[:, :-1]], axis=1)
        last = np.concatenate([first[:, 1:], np.ones((len(s), 1), dtype=bool)], axis=1)
        low = np.maximum.accumulate(np.where(first, index, 0), axis=1)
        high = np.minimum.accumulate(np.where(last, index + 1, length)[:, ::-1], axis=1)[:, ::-1]
        out[k:k + 2000] = np.add.reduceat((mass[high] - mass[low]) / (high - low), edges[:-1], axis=1)
    return out


def posterior_report(args) -> tuple[str, dict]:
    rng = np.random.default_rng(args.seed)
    names, truth, draws, data_columns, notes = read_posterior(args, rng)
    count, defaults = len(truth), []
    reasons: list[str] = []
    bins = args.data_bins
    if bins is None:
        bins = max(2, min(10, count // BIN_SIMULATIONS))
        if data_columns:
            defaults.append(f"--data-bins {bins}")
    groups = {name: equal_content_bins(values, bins) for name, values in data_columns.items()}
    independence: dict = {"declared": args.draws_are}
    valid = True
    if args.draws_are == "correlated":
        members = [np.ones(count, dtype=bool)] + [g == b for g in groups.values() for b in range(g.max() + 1)]
        lag, independence["thinning"] = thinning(draws, names, members)
        if lag is None:
            valid = False
            reasons.append("draws not tested: " + independence["thinning"]["reason"])
        else:
            draws = draws[:, ::lag]
    else:
        independence["found"], independence["not_looked_at"] = dependence_found(draws, truth, names)
        independence["not_visible"] = "shuffled chains; a bias common to all draws of one simulation"
        if independence["found"]:
            valid = False
            reasons += ["the draws are not independent: " + x for x in independence["found"]]
    length = draws.shape[1]
    fixed = [n for k, n in enumerate(names) if truth[:, k].min() == truth[:, k].max() and draws[:, :, k].min() == draws[:, :, k].max()
             and truth[0, k] == draws[0, 0, k]]
    if fixed:
        reasons.append("nothing to test, true value and draws are one constant: " + ", ".join(fixed))

    columns: list[dict] = []
    for name in data_columns:
        problem, remarks, unchecked = data_column_problem(data_columns[name], truth, draws, names, rng)
        used = problem is None and int(groups[name].max()) > 0
        if problem is None and not used:
            problem = "has one bin only"
        columns.append({"name": name, "used": used, "bins": int(groups[name].max()) + 1, **({"problem": problem} if problem else {}), **({"notes": remarks} if remarks else {}), **({"not_checked": unchecked} if unchecked else {})})
        if problem:
            reasons.append(f"data column {name} not used: it {problem}")
    if not data_columns and not args.average_only:
        reasons.append("coverage in bins of the data not checked: name --data-columns, or accept this with --average-only")

    low, high = distance_box(truth, draws)
    reference = low + (high - low) * rng.random(truth.shape)
    ranks = {name: random_ranks(truth[:, k], draws[:, :, k], rng) for k, name in enumerate(names) if name not in fixed}
    together = distance_ranks(truth, draws, reference, low, high, rng)
    if together is not None:
        ranks[DISTANCE] = together
    places: list[tuple] = [(None, None, np.ones(count, dtype=bool))]
    for column in columns:
        if column["used"]:
            places += [(column["name"], b, groups[column["name"]] == b) for b in range(column["bins"])]
    cells = [(q, *place) for place in places for q in ranks if place[0] is None or q != DISTANCE or len(names) > 1]
    if not cells:
        return "incomplete", {"verdict": "inconclusive", "reasons": reasons, "notes": notes, "findings": [], "kind": "posterior", "simulations": count,
                              "draws_per_simulation": length, "parameters": names, "tests": [], "defaults_used": defaults, "sbi_validation": None}
    toys = max(MIN_TOYS, math.ceil(20 * len(cells) / args.error_rate))
    if toys > MAX_TOYS:
        raise InputError(f"{len(cells)} tests at the error rate {args.error_rate} need more than {MAX_TOYS} simulated tables: use fewer parameters, "
                         "data columns or bins, or a larger --error-rate")
    known: dict = {}

    def rank_test(draw_number: int, simulations: int) -> RankTest:
        key = draw_number, simulations
        if key not in known:
            known[key] = RankTest(draw_number, simulations, toys, np.random.default_rng([args.seed, *key]))
        return known[key]

    tests = []
    for quantity, column, b, member in cells:
        r = ranks[quantity][member]
        rank_law = rank_test(length, len(r))
        where: object = "all simulations"
        if column is not None:
            inside = data_columns[column][member]
            where = {"column": column, "bin": b, "from": float(inside.min()), "to": float(inside.max())}
        tests.append({"quantity": quantity, "where": where, "simulations": len(r), "p_value": float(rank_law.p_values(rank_law.counts(r))[0]),
                      "coverage": interval_coverage(r, length) if quantity != DISTANCE else None})
    for entry, adjusted, (quantity, _, _, member) in zip(tests, adjust([t["p_value"] for t in tests], "holm"), cells):
        entry["adjusted_p_value"] = adjusted
        entry["found"] = bool(adjusted <= args.error_rate)
        if entry["found"]:
            shape = rank_shape(ranks[quantity][member], length)
            entry.update(shape if quantity != DISTANCE else {"shape": ["see the curve in sbi_validation.tarp"]})

    power = posterior_power(args, names, draws, reference, low, high, places, rank_test, args.error_rate / len(cells), rng)
    weak = [p for p in power["injections"] if p["power"] < args.min_power and p["quantity"] != DISTANCE]
    if weak:
        worst = min(weak, key=lambda p: p["power"])
        reasons.append(f"too few simulations or draws: {len(weak)} of the declared faults would be found with a power below {args.min_power:g}, the least "
                       f"visible ({worst['fault']} in {worst['quantity']}, {worst['where']}) with {worst['power']:.2f}")

    sharpness = []
    for k, name in enumerate(names):
        ratio = width_ratio(truth[:, k], draws[:, :, k], rng)
        sharpness.append({"parameter": name, "posterior_over_prior_width": ratio, "uninformative": None if ratio is None else ratio >= UNINFORMATIVE})
    findings = [t for t in tests if t["found"]] if valid else []
    if findings:
        status, verdict = "failed", "miscalibrated"
    elif reasons:
        status, verdict = "incomplete", "inconclusive"
    else:
        status, verdict = "ok", "uninformative" if all(s["uninformative"] for s in sharpness) else "no-problem-found"
    repeated = [n for k, n in enumerate(names) if n in ranks and COARSE <= len(np.unique(truth[:, k])) < 0.9 * count
                and more_equal_than_rounding(*runs_of_equal(np.sort(truth[:, k])[None]))]
    if repeated:
        notes.append(f"true values of {', '.join(repeated)} occur several times, more often than by rounding. If simulations share a parameter point, "
                     "their ranks are not independent and the error rate does not hold")
    if independence.get("not_looked_at") or any(c.get("not_checked") for c in columns):
        notes.append("not every check of the input could be made: see independence.not_looked_at and data_columns, not_checked")
    if any(s["uninformative"] for s in sharpness):
        notes.append("a posterior as wide as the prior says nothing about its parameter, also when it is calibrated: "
                     + ", ".join(s["parameter"] for s in sharpness if s["uninformative"]))
    joint = [p for p in power["injections"] if p["quantity"] == DISTANCE and p["power"] < args.min_power]
    if joint and len(names) > 1:
        notes.append(f"the test of all parameters together would find {joint[0]['fault']} with a power of {joint[0]['power']:.2f} only; a wrong correlation "
                     "between parameters shows in this test alone")
    if args.average_only and not data_columns:
        notes.append("tested on average over the prior only: a posterior can pass this and be wrong in every region of the data")
    if not valid:
        notes.append("the p-values below assume independent draws and give no verdict here")
    average = {t["quantity"]: t for t in tests if t["where"] == "all simulations"}
    report = {
        "verdict": verdict, "reasons": reasons, "notes": notes, "findings": findings, "kind": "posterior",
        "simulations": count, "draws_per_simulation": length, "parameters": names, "independence": independence, "data_columns": columns,
        "error_rate": {"whole_report": args.error_rate, "tests": len(cells), "correction": "Holm", "simulated_tables_per_p_value": toys},
        "power": power, "sharpness": sharpness, "tests": tests,
        "assumption": "the true values were drawn from the prior of the posterior, and the data from the simulator at these values"}
    if args.true_value_bins:
        report["coverage_by_true_value"] = {
            "note": "no verdict: in bins of the true value a correct posterior is not nominal",
            "bins": [{"parameter": n, "from": float(truth[g == b, k].min()), "to": float(truth[g == b, k].max()), "simulations": int((g == b).sum()),
                      "coverage": interval_coverage(ranks[n][g == b], length)}
                     for k, n in enumerate(names) if n in ranks for g in [equal_content_bins(truth[:, k], args.true_value_bins)] for b in range(g.max() + 1)]}
    outcome = {"verdict": verdict, "error_rate_of_the_report": args.error_rate, "simulations": count, "draws": length}
    report["sbi_validation"] = {
        "coverage": {"method": "central intervals by ranks", **outcome, "intervals": {n: average[n]["coverage"] for n in names if n in average},
                     "in_bins_of": [c["name"] for c in columns if c["used"]], "bins_found": sum(t["where"] != "all simulations" for t in findings)},
        "sbc": {"method": "uniform ranks", "adjusted_p_values": {n: average[n]["adjusted_p_value"] for n in names if n in average}},
        **({"tarp": {"method": "ranks of the distance to a random point, uniform in the box of the central 99% of true values and draws",
                     "adjusted_p_value": average[DISTANCE]["adjusted_p_value"], "curve": distance_curve(ranks[DISTANCE], length)}}
           if DISTANCE in average else {}),
        "sharpness": {s["parameter"]: s["posterior_over_prior_width"] for s in sharpness},
        "power": {"minimum": power["minimum"], "faults": power["faults"]}, "handoff": "hep-statistics"}
    report["defaults_used"] = defaults
    return status, report


def width_ratio(truth, draws, rng) -> float | None:
    """Width of the posterior over that of the prior, from the chance that two draws of a simulation are closer than two true values:
    the ratio of the widths for normal laws, and meaningful for heavy tails and classes too."""
    count, length = draws.shape
    if count < 2 or length < 2 or truth.min() == truth.max():
        return None
    mixed = rng.permutation(truth)
    steps = rng.permutation(np.arange(1, min(count, 1000)))[: max(1, min(20, 2_000_000 // count))]
    prior = np.sort(np.concatenate([np.abs(mixed - np.roll(mixed, step)) for step in steps]))
    row = np.arange(count)
    closer = []
    for _ in range(10):  # random places: the draws may be sorted
        one = rng.integers(0, length, count)
        gap = np.abs(draws[row, one] - draws[row, (one + rng.integers(1, length, count)) % length])
        closer.append(1 - (np.searchsorted(prior, gap, "left") + np.searchsorted(prior, gap, "right")).mean() / 2 / len(prior))
    share = float(np.mean(closer))
    return float(min(1e6, 1 / math.tan(math.pi / 2 * share))) if share > 0 else 1e6


def distance_curve(ranks, draws: int) -> list[list[float]]:
    points = np.unique(np.linspace(0, draws + 1, 21).round().astype(int))
    return [[float(k / (draws + 1)), float((ranks < k).mean())] for k in points]


def posterior_power(args, names, draws, reference, low, high, places, rank_test, level, rng) -> dict:
    """Fraction of faulty posteriors found by the tests of the affected quantity at p <= rate / number of tests (Holm's first step)."""
    width, shift = args.power_width, args.power_shift
    faults = {f"width x {width:g}": lambda u: special.ndtr(width * special.ndtri(u)),
              f"shift {shift:g} widths": lambda u: special.ndtr(special.ndtri(u) - shift)}
    count, length, _ = draws.shape
    out: dict = {"faults": list(faults), "level_per_test": level, "minimum": None, "required": args.min_power, "injections": [],
                 "meaning": "one draw takes the place of the true value; the fault acts on its normal score"}
    if length < 2:
        out["injections"] = [{"quantity": n, "fault": f, "where": "everywhere", "power": 0.0} for n in names for f in faults]
        out["minimum"] = 0.0
        return out

    def found(shares, simulations):
        rank_law = rank_test(length - 1, simulations)
        tables = rng.multinomial(simulations, shares / shares.sum(), size=POWER_TOYS)
        return float((rank_law.p_values(tables) <= level).mean())

    for k, name in enumerate(names):
        ordered = np.sort(draws[:, :, k], axis=1)
        for fault, cumulative in faults.items():
            seen: dict = {}
            shares_by_edges: dict = {}
            for column, b, member in places:
                n = int(member.sum())
                edges, _ = rank_groups(length - 1, n)
                if len(edges) not in shares_by_edges:
                    shares_by_edges[len(edges)] = faulty_shares(cumulative, ordered, edges)
                shares = shares_by_edges[len(edges)]
                shares = shares[0] if len(shares) == 1 and count > 1 else shares[member].mean(axis=0)
                where = "everywhere" if column is None else f"in one bin of {column}"
                key = where, n, shares.round(12).tobytes()
                if key not in seen:
                    seen[key] = found(shares, n)
            for where in dict.fromkeys(key[0] for key in seen):
                value, n = min((v, key[1]) for key, v in seen.items() if key[0] == where)
                out["injections"].append({"quantity": name, "fault": fault, "where": where, "simulations": n, "power": value})
    if (high > low).any():  # the distance, with the fault in all parameters at once
        rows = np.unique(np.linspace(0, count - 1, min(count, 5000)).astype(int))
        part, centre, spread = draws[rows], draws[rows].mean(axis=1, keepdims=True), draws[rows].std(axis=1, keepdims=True)
        edges, _ = rank_groups(length - 1, count)
        for fault, change in zip(faults, (lambda a: centre + width * (a - centre), lambda a: a - shift * spread)):
            tables = np.zeros(len(edges) - 1)
            for _ in range(max(1, 10_000 // len(rows))):
                pick = rng.integers(0, length, len(rows))
                rest = np.arange(length - 1)[None] + (np.arange(length - 1)[None] >= pick[:, None])
                others = change(part)[np.arange(len(rows))[:, None], rest]
                r = distance_ranks(part[np.arange(len(rows)), pick], others, reference[rows], low, high, rng)
                tables += np.histogram(r, bins=edges - 0.5)[0]
            out["injections"].append({"quantity": DISTANCE, "fault": fault + ", all parameters", "where": "everywhere", "simulations": count,
                                      "power": found(tables, count)})
    out["minimum"] = min(p["power"] for p in out["injections"] if p["quantity"] != DISTANCE)
    return out


# ---- ratio report ----------------------------------------------------------------------------------------------------

def reliability(log_ratio, label, group):
    """Per bin: events, events of p1, mean probability of p1 that the ratio gives, two-sided binomial p-value."""
    prior = math.log(label.sum() / (len(label) - label.sum()))
    chance = special.expit(log_ratio + prior)
    n = np.bincount(group)
    seen = np.bincount(group, weights=label)
    expected = np.clip(np.bincount(group, weights=chance) / n, 0, 1)
    return n, seen, expected, binomial_p(seen, n, expected), chance


def binomial_p(seen, n, chance):
    return np.minimum(1.0, 2 * np.minimum(stats.binom.cdf(seen, n, chance), stats.binom.sf(seen - 1, n, chance)))


def identity(own, other_inverse, name: str) -> dict:
    """E[r] = 1 from the values of r in its own sample; the other sample gives E[r^2] and E[r^3] for an exact ratio."""
    n, mean = len(own), float(own.mean())
    out = {"identity": name, "events": n, "mean": None, "standard_error": None, "effective_events": 0.0, "largest_share": 1.0, "tail": None,
           "tested": False}
    if not np.isfinite(own).all() or mean == 0 or n < 2:
        return out

    def tail(second, third):
        variance = second - 1
        return variance, (third - 3 * second + 2) / variance ** 1.5 / math.sqrt(n) if variance > 1e-12 else 0.0

    scaled = own / mean
    with np.errstate(over="ignore", invalid="ignore"):
        first = tail(float((scaled ** 2).mean()), float((scaled ** 3).mean()))
        second = tail(float(other_inverse.mean()), float((other_inverse ** 2).mean()))
    skew = max((abs(x[1]) if math.isfinite(x[1]) else math.inf) for x in (first, second))
    variance = max(first[0] * mean ** 2 * n / (n - 1), second[0] if math.isfinite(second[0]) else 0.0, 0.0)
    out.update(mean=mean, standard_error=math.sqrt(variance / n), effective_events=float(n / (scaled ** 2).mean()),
               largest_share=float(scaled.max() / n), tail=skew if math.isfinite(skew) else None, tested=bool(skew <= TAIL_LIMIT))
    if out["tested"]:
        off = mean - 1
        out["p_value"] = float(2 * stats.t.sf(abs(off) / out["standard_error"], n - 1)) if variance > 0 else float(abs(off) < 1e-9)
    return out


def ratio_report(args) -> tuple[str, dict]:
    if bool(args.ratio_column) == bool(args.log_ratio_column):
        raise InputError("--kind ratio needs --ratio-column (r = p1/p0) or --log-ratio-column (its natural logarithm), not both")
    column = args.ratio_column or args.log_ratio_column
    if column == args.label_column:
        raise InputError("the ratio and the label are the same column")
    table = table_reader.read_table(args.estimates, [column, args.label_column], tree=args.tree)
    value, label = table[column], table[args.label_column]
    if value.ndim != 1 or label.ndim != 1 or value.dtype == object or label.dtype == object:
        raise InputError("ratio and label need one number per event")
    if np.isnan(value).any():
        raise InputError(f"{column}: {int(np.isnan(value).sum())} values are not a number")
    if not np.isin(label, (0, 1)).all():
        raise InputError(f"{args.label_column}: must be 1 for events of p1, the numerator, and 0 for events of p0")
    if args.ratio_column and (value < 0).any():
        raise InputError(f"{column}: {int((value < 0).sum())} negative values. A ratio of densities is never negative; logarithms belong in --log-ratio-column")
    n, n1 = len(label), int(label.sum())
    if not 0 < n1 < n:
        raise InputError("events of both p0 and p1 are needed")
    notes = [f"column {c} is not used: every event counts once" for c in table_reader.table_columns(args.estimates, tree=args.tree)
             if "weight" in str(c).lower()]
    with np.errstate(divide="ignore", over="ignore"):
        log_ratio = np.log(value) if args.ratio_column else value
        ratio, inverse = np.exp(log_ratio), np.exp(-log_ratio)
    defaults, reasons = [], []
    bins = args.ratio_bins
    if bins is None:
        bins = max(2, min(10, n // BIN_SIMULATIONS))
        defaults.append(f"--ratio-bins {bins}")
    group = equal_content_bins(log_ratio, bins)
    events, seen, expected, p_bins, chance = reliability(log_ratio, label, group)
    one = label == 1
    tests = [{"test": "reliability", "from": finite_or_none(ratio[group == b].min()), "to": finite_or_none(ratio[group == b].max()), "events": int(events[b]),
              "observed_fraction_p1": float(seen[b] / events[b]), "expected_fraction_p1": float(expected[b]), "p_value": float(p_bins[b])}
             for b in range(len(events))]

    off = float(chance.mean() - n1 / n)
    parts = [(int(m.sum()), chance[m]) for m in (~one, one)]
    skew = max(abs(float(stats.skew(c))) / math.sqrt(k) if c.std() > 1e-12 else 0.0 for k, c in parts)
    if min(k for k, _ in parts) > 1 and skew <= TAIL_LIMIT:
        terms = [(k / n) ** 2 * c.var(ddof=1) / k for k, c in parts]
        error = math.sqrt(sum(terms))
        freedom = sum(terms) ** 2 / sum(t ** 2 / (k - 1) for t, (k, _) in zip(terms, parts)) if error > 1e-15 else 1.0
        p = float(2 * stats.t.sf(abs(off) / error, freedom)) if error > 1e-15 else float(abs(off) < 1e-9)
        tests.append({"test": "normalization", "mean_probability_of_p1": off + n1 / n, "fraction_p1": n1 / n, "standard_error": error, "p_value": p})
    else:
        reasons.append("normalization not tested: too few events near the other class for its error")
    identities = [identity(ratio[~one], ratio[one], "E0[r] = 1"), identity(inverse[one], inverse[~one], "E1[1/r] = 1")]
    for entry in identities:
        if entry["tested"]:
            tests.append({"test": entry["identity"], "p_value": entry.pop("p_value")})
        else:
            reasons.append(f"{entry['identity']} not tested: rare large values dominate the mean ({entry['effective_events']:.0f} effective of "
                           f"{entry['events']} events, largest share {entry['largest_share']:.2g})")
    impossible = int(np.isposinf(log_ratio[~one]).sum() + np.isneginf(log_ratio[one]).sum())
    if impossible:
        tests.append({"test": "impossible events", "events": impossible, "p_value": 0.0})
    for entry, adjusted in zip(tests, adjust([t["p_value"] for t in tests], "holm")):
        entry.update(adjusted_p_value=adjusted, found=bool(adjusted <= args.error_rate))
    level = args.error_rate / len(tests)

    rng = np.random.default_rng([args.seed, 1])
    prior = math.log(n1 / (n - n1))
    injections = []
    tables = rng.binomial(events, expected, size=(POWER_TOYS, len(events)))
    for fault, changed in ((f"log r / {args.power_width:g}", log_ratio / args.power_width), (f"log r + {args.power_shift:g}", log_ratio + args.power_shift)):
        wrong = np.clip(np.bincount(group, weights=special.expit(changed + prior)) / events, 0, 1)
        injections.append({"fault": fault, "power": float((binomial_p(tables, events, wrong) <= level).any(axis=1).mean())})
    minimum = min(i["power"] for i in injections)
    explained = float(1 - (chance * (1 - chance)).mean() / (n1 / n * (1 - n1 / n)))
    if minimum < args.min_power:
        reasons.append((f"r is close to 1 for nearly all events, so a stretched log r changes little: found with a power of {minimum:.2f}, below "
                        f"{args.min_power:g}. At r = 1 no number of events helps" if explained < SPLIT_EXPLAINED else
                        f"too few events: a declared fault would be found with a power of {minimum:.2f}, below {args.min_power:g}"))
    findings = [t for t in tests if t["found"]]
    if findings:
        status, verdict = "failed", "miscalibrated"

        def fits(other):
            return bool((reliability(other, label, equal_content_bins(other, bins))[3] > level).all())
        if fits(-log_ratio):
            notes.append("the inverse of the column fits: it seems to hold p0/p1, or the labels are exchanged")
        if args.log_ratio_column and (value > 0).all() and fits(np.log(value)):
            notes.append("the column fits as a ratio, not as a logarithm: use --ratio-column")
        if args.ratio_column and fits(value):
            notes.append("the column fits as a logarithm of the ratio: use --log-ratio-column")
    elif reasons:
        status, verdict = "incomplete", "inconclusive"
    else:
        status, verdict = "ok", "uninformative" if explained < SPLIT_EXPLAINED else "no-problem-found"
    return status, {
        "verdict": verdict, "reasons": reasons, "notes": notes, "findings": findings, "kind": "ratio", "events": {"p0": n - n1, "p1": n1},
        "error_rate": {"whole_report": args.error_rate, "tests": len(tests), "correction": "Holm"}, "identities": identities, "tests": tests,
        "power": {"injections": injections, "level_per_test": level, "minimum": minimum, "required": args.min_power, "meaning": "found in the bins of r"},
        "class_variance_explained": explained, "defaults_used": defaults,
        "assumption": "independent events, unweighted; copies of an event or several ratios of one simulation are not noticed",
        "sbi_validation_note": "the artifact block needs coverage of the resulting intervals or posteriors, which a ratio check does not give"}


def finite_or_none(x):
    return float(x) if math.isfinite(x) else None


# ---- command line ----------------------------------------------------------------------------------------------------

def run(args) -> tuple[str, dict]:
    existing_file(args.estimates)
    if np is None or stats is None:
        return "missing-dependency", {"package": "numpy, scipy", "install": INSTALL}
    for name, value, good in (("--error-rate", args.error_rate, 0 < args.error_rate < 0.5), ("--min-power", args.min_power, 0 < args.min_power < 1),
                              ("--power-width", args.power_width, 0 < args.power_width < 1),
                              ("--power-shift", args.power_shift, 0 < args.power_shift < math.inf), ("--seed", args.seed, args.seed >= 0),
                              ("--data-bins", args.data_bins, args.data_bins is None or 2 <= args.data_bins <= 1000),
                              ("--ratio-bins", args.ratio_bins, args.ratio_bins is None or 2 <= args.ratio_bins <= 1000),
                              ("--true-value-bins", args.true_value_bins, 0 <= args.true_value_bins <= 1000)):
        if not good:
            raise InputError(f"{name}: {value} is outside the allowed range")
    if args.out and Path(args.out).resolve() == Path(args.estimates).resolve():
        raise InputError("--out would overwrite the input")
    if args.out and not Path(args.out).resolve().parent.is_dir():
        raise InputError(f"--out: no such folder: {Path(args.out).parent}")
    ratio_only = {"--ratio-column": args.ratio_column, "--log-ratio-column": args.log_ratio_column, "--ratio-bins": args.ratio_bins}
    posterior_only = {"--draws-are": args.draws_are, "--data-columns": args.data_columns, "--data-bins": args.data_bins,
                      "--average-only": args.average_only, "--simulation-column": args.simulation_column, "--true-value-bins": args.true_value_bins}
    wrong = [k for k, v in (ratio_only if args.kind == "posterior" else posterior_only).items() if v]
    if wrong:
        raise InputError(f"{', '.join(wrong)}: not an option of --kind {args.kind}")
    if args.kind == "posterior" and args.draws_are is None:
        raise InputError("--draws-are independent or correlated is needed: the tests hold for independent draws, and chains must be thinned")
    if args.kind == "posterior" and args.average_only and args.data_columns:
        raise InputError("--average-only and --data-columns exclude each other")
    try:
        status, report = (posterior_report if args.kind == "posterior" else ratio_report)(args)
    except table_reader.MissingDependency as exc:
        return "missing-dependency", {"package": exc.package, "install": exc.install}
    except table_reader.TableError as exc:
        hint = ". The first axis of every array is the simulation" if args.kind == "posterior" else ""
        raise InputError(f"{exc}{hint}") from exc
    digest = hashlib.sha256()
    with open(args.estimates, "rb") as handle:
        while chunk := handle.read(1 << 20):
            digest.update(chunk)
    settings = (("--error-rate", args.error_rate, 0.05), ("--min-power", args.min_power, 0.8), ("--power-width", args.power_width, 0.7),
                ("--power-shift", args.power_shift, 0.3), ("--seed", args.seed, 1))
    report["defaults_used"] += [f"{k} {v:g}" for k, v, default in settings if v == default]
    return status, {**report, "seed": args.seed, "inputs": [{"file": Path(args.estimates).name, "sha256": "sha256:" + digest.hexdigest()}]}


def build_parser() -> argparse.ArgumentParser:
    parser = JsonArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--estimates", required=True, metavar="FILE", help="estimator output for simulations with known parameters")
    parser.add_argument("--kind", required=True, choices=("posterior", "ratio"), help="what the file holds: posterior samples or density ratios")
    parser.add_argument("--tree", help="tree of a ROOT file")
    parser.add_argument("--out", metavar="FILE", help="write the report also to this file")
    parser.add_argument("--error-rate", type=float, default=0.05, help="false alarms of the whole report (default 0.05)")
    parser.add_argument("--min-power", type=float, default=0.8, help="power below which finding nothing is inconclusive (default 0.8)")
    parser.add_argument("--power-width", type=float, default=0.7, help="declared fault: width of the posterior times this (default 0.7)")
    parser.add_argument("--power-shift", type=float, default=0.3, help="declared fault: shift in posterior widths, or of log r (default 0.3)")
    parser.add_argument("--seed", type=int, default=1, help="random order of equal values, reference points, simulated tables (default 1)")
    group = parser.add_argument_group("posterior")
    group.add_argument("--truth-columns", default="truth", metavar="NAMES", help="true values, comma-separated (default truth)")
    group.add_argument("--draw-columns", default="draws", metavar="NAMES", help="draws, in the same order (default draws)")
    group.add_argument("--simulation-column", metavar="NAME", help="simulation id of a table with one row per draw")
    group.add_argument("--draws-are", choices=("independent", "correlated"), help="required")
    group.add_argument("--data-columns", metavar="NAMES", help="quantities computed from the simulated data alone")
    group.add_argument("--data-bins", type=int, metavar="N", help="bins of each (default: about 300 simulations each, 2 to 10)")
    group.add_argument("--average-only", action="store_true", help="accept a report without bins of the data")
    group.add_argument("--true-value-bins", type=int, default=0, metavar="N", help="also list the coverage in bins of the true value, without a verdict")
    group = parser.add_argument_group("ratio")
    group.add_argument("--label-column", default="label", metavar="NAME", help="1 for events of p1, 0 for p0 (default label)")
    group.add_argument("--ratio-column", metavar="NAME", help="r = p1/p0")
    group.add_argument("--log-ratio-column", metavar="NAME", help="natural logarithm of r")
    group.add_argument("--ratio-bins", type=int, metavar="N", help="bins of r (default: about 300 events each, 2 to 10)")
    add_status_argument(parser)
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        status, report = run(args)
        text = json.dumps({"status": status, "status_label": args.status, **report}, indent=1, allow_nan=False)
        if args.out and status in ("ok", "failed", "incomplete"):
            Path(args.out).write_text(text + "\n", encoding="utf-8")
    except InputError as exc:
        status, text = "rejected", json.dumps({"status": "rejected", "status_label": args.status, "error": str(exc)}, indent=1)
    except OSError as exc:
        status, text = "rejected", json.dumps({"status": "rejected", "status_label": args.status, "error": f"cannot read or write: {exc}"}, indent=1)
    print(text)
    return exit_code(status)


if __name__ == "__main__":
    sys.exit(main())
