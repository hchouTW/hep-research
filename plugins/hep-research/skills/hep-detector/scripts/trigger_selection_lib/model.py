"""What one design gives on a set of events: rates, live fractions, yields, figures of merit and constraints. The input format and the
formulas are in the help text of trigger_selection_optimize.py."""
from __future__ import annotations

import functools
import hashlib
import itertools
import json
import math
import re
from dataclasses import dataclass, field, replace
from pathlib import Path

import numpy as np
from contracts.trigger_design import DELTA_PLATEAU, curve_range, exceeds
from core.stats._poisson import asimov_q0_counting
from core.status import ARTIFACT_LABELS
from trigger_rate import MODELS, SOURCE_CLASSES, InputError, Refusal, choice, column_values, distinct, fields, identifier, items, number, read_budget, read_table, whole

BLOCK = 65_536                # events that fit into the cache
COMPARISONS = {">": np.greater, ">=": np.greater_equal, "<": np.less, "<=": np.less_equal}
ROLES = ("physics", "reference", "unbiased", "monitoring")
FIGURES = ("asimov-significance", "punzi", "yield", "efficiency-at-budget", "evaluator")
GENE_TYPES = {"real": ("low", "high"), "integer": ("low", "high"), "levels": ("levels",), "categorical": ("options",), "subset": ("options",)}
CHANCE_PROBABILITY = 1e-4     # largest probability of agreement by chance at which two samples count as holding the same events
DOUBTFUL_PROBABILITY = 1e-2   # the same for a warning
SAME_SUM = 1e-6               # relative difference of two sums of weights that rounding and single precision can give


def words(value, where) -> str:
    if not isinstance(value, str) or not value.strip():
        raise InputError(f"{where}: a text is needed")
    return value


# ------------------------------------------------------------------------------------------------ search space
@dataclass(frozen=True)
class Gene:
    name: str
    type: str
    low: float = 0.0
    high: float = 0.0
    values: tuple = ()        # levels or options

    def library_genes(self) -> list:
        if self.type == "subset":
            return [{"type": "bit"}] * len(self.values)
        if self.type == "categorical":
            return [{"type": "cat", "n": len(self.values)}]
        if self.type == "levels":  # ordered, so a small mutation goes to a near level
            return [{"type": "int", "lo": 0, "hi": len(self.values) - 1}]
        return [{"type": "real" if self.type == "real" else "int", "lo": self.low, "hi": self.high}]

    def decode(self, part) -> object:
        if self.type == "subset":
            return tuple(v for v, on in zip(self.values, part, strict=True) if on)
        return self.values[part[0]] if self.values else part[0]

    def every_value(self) -> list:
        if self.type == "real":
            raise InputError(f"search_space.{self.name}: the method grid needs levels, not a real range")
        if self.type == "integer":
            return list(range(int(self.low), int(self.high) + 1))
        if self.type == "subset":
            if len(self.values) > 20:
                raise InputError(f"search_space.{self.name}: too many subsets for a grid; use knapsack or nsga2")
            return [self.decode(bits) for bits in itertools.product((0, 1), repeat=len(self.values))]
        return list(self.values)

    def read_value(self, value, where) -> object:
        if self.type == "subset":
            chosen = distinct([choice(v, where, self.values) for v in items(value, where, empty=True)], where)
            return tuple(v for v in self.values if v in chosen)
        if self.type == "categorical":
            return choice(value, where, self.values)
        value = number(value, where)
        if self.type == "levels" and value not in self.values or self.type == "integer" and value != int(value) or self.type != "levels" and not self.low <= value <= self.high:
            raise InputError(f"{where}: {value:g} is not in the search space")
        return int(value) if self.type == "integer" else value

    def neighbours(self, value, step) -> list:
        """Values one step away; a categorical gene has none."""
        if self.type == "real":
            near = [min(max(value + sign * step * (self.high - self.low), self.low), self.high) for sign in (-1, 1)]
        elif self.type == "integer":
            near = [v for v in (value - 1, value + 1) if self.low <= v <= self.high]
        elif self.type == "levels":
            place = self.values.index(value)
            near = [self.values[i] for i in (place - 1, place + 1) if 0 <= i < len(self.values)]
        elif self.type == "subset":
            near = [tuple(v for v in self.values if (v in value) != (v == changed)) for changed in self.values]
        else:
            near = []
        return [v for v in dict.fromkeys(near) if v != value]


def read_gene(doc, place) -> Gene:
    where = f"search_space[{place}]"
    kind = choice(doc.get("type") if isinstance(doc, dict) else None, f"{where}.type", GENE_TYPES)
    fields(doc, where, ("name", "type", *GENE_TYPES[kind]))
    name = identifier(doc["name"], f"{where}.name")
    where = f"search_space.{name}"
    if kind in ("real", "integer"):
        read = number if kind == "real" else lambda value, at: int(whole(value, at, low=-10 ** 15))
        low, high = read(doc["low"], f"{where}.low"), read(doc["high"], f"{where}.high")
        if low >= high:
            raise InputError(f"{where}: low must be below high")
        return Gene(name, kind, low, high)
    if kind == "levels":
        levels = distinct([number(v, f"{where}.levels") for v in items(doc["levels"], f"{where}.levels")], f"{where}.levels") if doc["levels"] else []
        if not levels or levels != sorted(levels):
            raise InputError(f"{where}.levels: numbers in rising order are needed")
        return Gene(name, kind, levels[0], levels[-1], tuple(levels))
    return Gene(name, kind, values=tuple(distinct([identifier(v, f"{where}.options") for v in items(doc["options"], f"{where}.options")], f"{where}.options")))


class Space:
    """The genes, and what the parts of the input that depend on them stand for."""

    def __init__(self, doc):
        self.genes = [read_gene(g, i) for i, g in enumerate(items(doc, "search_space", empty=True))]
        distinct([g.name for g in self.genes], "search_space")
        self.by_name = {g.name: g for g in self.genes}

    def alternatives(self, node, where) -> list:
        """What a part can stand for: itself, or each of its cases."""
        if not (isinstance(node, dict) and "gene" in node and "cases" in node):
            return [node]
        fields(node, where, ("gene", "cases"))
        gene = self.by_name.get(node["gene"]) if isinstance(node["gene"], str) else None
        if gene is None or gene.type != "categorical" or not isinstance(node["cases"], dict) or set(node["cases"]) != set(gene.values):
            raise InputError(f"{where}: cases need a categorical gene and one entry for each of its options")
        return [node["cases"][v] for v in gene.values]

    def limits(self, node, where, integer=False) -> tuple:
        """(smallest, largest) value of a NUMBER; checks it."""
        found = []
        for part in self.alternatives(node, where):
            if isinstance(part, dict) and set(part) == {"gene"}:
                gene = self.by_name.get(part["gene"]) if isinstance(part["gene"], str) else None
                if gene is None or gene.type not in ("real", "integer", "levels"):
                    raise InputError(f"{where}: {part['gene']!r} is not a gene with numbers")
                if integer and (gene.type == "real" or any(v != int(v) for v in (gene.low, gene.high, *gene.values))):
                    raise InputError(f"{where}: the gene {gene.name} must have whole numbers")
                if integer and gene.low < 0:
                    raise InputError(f"{where}: the gene {gene.name} must not be negative")
                found += [gene.low, gene.high]
            else:
                found.append(whole(part, where) if integer else number(part, where))
        return min(found), max(found)

    @staticmethod
    def resolve(node, design):
        """The part for one design."""
        while isinstance(node, dict) and "gene" in node:
            value = design[node["gene"]]
            node = node["cases"][value] if "cases" in node else value
        return node

    @classmethod
    def count(cls, node, design) -> int:
        """A k or a prescale; the value of a gene with levels is a float, and the contract needs an integer."""
        return int(cls.resolve(node, design))


# ------------------------------------------------------------------------------------------------------- logic
def read_logic(node, space, where) -> set:
    """Checks a LOGIC; the columns it reads."""
    op = choice(node.get("op") if isinstance(node, dict) else None, f"{where}.op", ("threshold", "and", "or", "k-of-n", "coincidence-veto"))
    if op == "threshold":
        fields(node, where, ("op", "variable", "comparison", "value"))
        choice(node["comparison"], f"{where}.comparison", COMPARISONS)
        space.limits(node["value"], f"{where}.value")
        return {identifier(v, f"{where}.variable") for v in space.alternatives(node["variable"], f"{where}.variable")}
    fields(node, where, ("op", "terms", *{"k-of-n": ("k",), "coincidence-veto": ("veto",)}.get(op, ())))
    terms = items(node["terms"], f"{where}.terms")
    columns = set().union(*(read_logic(t, space, f"{where}.terms[{i}]") for i, t in enumerate(terms)))
    if op == "k-of-n":
        low, high = space.limits(node["k"], f"{where}.k", integer=True)
        if low < 1 or high > len(terms):
            raise InputError(f"{where}.k: 1 to {len(terms)} is needed")
    return columns | read_logic(node["veto"], space, f"{where}.veto") if op == "coincidence-veto" else columns


def bind(node, design) -> tuple:
    """A LOGIC for one design, as nested tuples: equal conditions of several paths are equal, and are decided once."""
    if node["op"] == "threshold":
        return "threshold", Space.resolve(node["variable"], design), node["comparison"], Space.resolve(node["value"], design)
    terms = tuple(bind(t, design) for t in node["terms"])
    extra = {"k-of-n": lambda: Space.count(node["k"], design), "coincidence-veto": lambda: bind(node["veto"], design)}.get(node["op"], lambda: None)()
    return node["op"], terms, extra


def logic_variables(bound) -> set:
    if bound[0] == "threshold":
        return {bound[1]}
    return set().union(*(logic_variables(t) for t in bound[1])) | (logic_variables(bound[2]) if bound[0] == "coincidence-veto" else set())


def closed_edge(comparison, value) -> float:
    """The number that gives the same decision with >= or <=, which are the only comparisons of the contract."""
    return {">": lambda: math.nextafter(value, math.inf), "<": lambda: math.nextafter(value, -math.inf)}.get(comparison, lambda: value)()


def plateau_ends(curve, analysis_range, comparison, value) -> tuple:
    """(largest efficiency in the analysis range, smallest one in the selected range), by the rule TD5 of contracts/trigger_design.py; (0, 0) if the
    cut lies outside the analysis range or leaves nothing of it, or if the curve does not cover the whole analysis range."""
    (low, high), edge = analysis_range, closed_edge(comparison, value)
    start, stop = (edge, high) if comparison in (">", ">=") else (low, edge)
    if (exceeds(low, start) or exceeds(stop, high) or not start < stop or any(a["x"] >= b["x"] for a, b in itertools.pairwise(curve))
            or exceeds(curve[0]["x"], low) or exceeds(high, curve[-1]["x"])):
        return 0.0, 0.0
    return curve_range(curve, low, high)[1], curve_range(curve, start, stop)[0]


def compare(values, comparison, edge) -> np.ndarray:
    """values > edge and so on, decided as in double precision; for float32 values the edge moves to the float32 number with the same decisions."""
    if values.dtype == np.float32:
        with np.errstate(over="ignore"):  # a value beyond float32 becomes infinite, which decides the same
            near, down = np.float32(edge), comparison in (">", "<=")
        if (float(near) > edge) if down else (float(near) < edge):
            near = np.nextafter(near, np.float32(-np.inf if down else np.inf))
        edge = near
    return COMPARISONS[comparison](values, edge)


def combine(op, parts, extra) -> np.ndarray:
    if op == "k-of-n":
        count = parts[0].astype(np.uint8 if len(parts) < 256 else np.int64)
        for part in parts[1:]:
            count += part
        return count >= extra
    result = parts[0]
    for part in parts[1:]:
        result = result | part if op == "or" else result & part
    return result & ~extra if op == "coincidence-veto" else result


def decide(bound, block, known) -> np.ndarray:
    """Decision of each event of a block; known keeps those already made for this block."""
    if bound not in known:
        if bound[0] == "threshold":
            known[bound] = compare(block[bound[1]], *bound[2:])
        else:
            op, terms, extra = bound
            known[bound] = combine(op, [decide(t, block, known) for t in terms], decide(extra, block, known) if op == "coincidence-veto" else extra)
    return known[bound]


def reachable(node, space, columns, some=True) -> np.ndarray:
    """Events that some design of the search space can accept, or (some = False) that every design accepts."""
    if node["op"] == "threshold":
        low, high = space.limits(node["value"], "value")
        edge = low if (node["comparison"] in (">", ">=")) == some else high
        parts = [compare(columns[v], node["comparison"], edge) for v in space.alternatives(node["variable"], "variable")]
        return combine("or" if some else "and", parts, None)
    parts = [reachable(t, space, columns, some) for t in node["terms"]]
    extra = None
    if node["op"] == "k-of-n":
        extra = space.limits(node["k"], "k", integer=True)[0 if some else 1]
    elif node["op"] == "coincidence-veto":
        extra = reachable(node["veto"], space, columns, not some)
    return combine(node["op"], parts, extra)


def kept_probability(masks, shares, model) -> np.ndarray | None:
    """Probability that at least one fired path keeps the event; a boolean array if no path is prescaled, None if no path is on."""
    if not masks:
        return None
    sure = [m for m, share in zip(masks, shares, strict=True) if share == 1.0]
    certain = combine("or", sure, None) if sure else None
    rest = [(m, share) for m, share in zip(masks, shares, strict=True) if share != 1.0]
    if not rest:
        return certain
    kept = rest[0][0] * rest[0][1]
    for mask, share in rest[1:]:
        kept = np.maximum(kept, mask * share) if model == "coherent" else kept + mask * share * (1.0 - kept)
    if certain is not None:
        kept[certain] = 1.0
    return kept


# ----------------------------------------------------------------------------------------------------- samples
@dataclass(eq=False)
class EventSet:
    """The events of a sample in one condition bin. Those that no design can accept come last; only their weights are kept."""
    sample: str
    columns: dict             # values of the first `reached` events
    weight: np.ndarray        # of all events
    reached: int
    scale: float = 1.0        # rate samples: 1/live time
    generated: float | None = None
    skimmed: bool = False     # generated was given: the events that the skim dropped are not here
    ids: np.ndarray | None = None  # number of each event in its role; equal for the same event in several bins, processes and rate samples
    total: float = 0.0
    weighted_sizes: dict = field(default_factory=dict)

    def __post_init__(self):
        self.total = float(self.weight.sum()) if self.generated is None else self.generated

    def part(self, chosen, share, normalized=True) -> EventSet:
        """The chosen events, which stand for a share of the sample; not normalized: with that share of the whole sum of weights as their total."""
        front = chosen[:self.reached]
        known = self.generated is not None or not normalized
        return replace(self, columns={k: v[front] for k, v in self.columns.items()}, weight=self.weight[chosen], reached=int(front.sum()), scale=self.scale / share,
                       generated=self.total * share if known else None, ids=self.ids[chosen], weighted_sizes={})

    def left_out(self) -> tuple:
        """(sum of weights, mean weight) of the generated events that the file does not hold; their weights are taken to be like those in the file."""
        total = abs(float(self.weight.sum()))
        return (max(0.0, self.total - float(self.weight.sum())), float(self.weight @ self.weight) / total) if self.skimmed and total else (0.0, 1.0)

    def blocks(self):
        for start in range(0, self.reached, BLOCK):
            piece = slice(start, min(start + BLOCK, self.reached))
            yield piece, {k: v[piece] for k, v in self.columns.items()}

    def weight_times_size(self, size) -> np.ndarray:
        """Weight times event size of a stream; size: (column or None, factor, bytes)."""
        if size not in self.weighted_sizes:
            column, factor, constant = size
            volume = constant if column is None else self.columns[column].astype(float) * factor + constant
            self.weighted_sizes[size] = self.weight[:self.reached] * volume
        return self.weighted_sizes[size]


def number_column(table, name, where) -> np.ndarray:
    """A column as finite numbers; float32 and small integers stay float32, which holds them exactly."""
    raw = table.get(name)
    small = isinstance(raw, np.ndarray) and (raw.dtype == np.float32 or raw.dtype.kind in "biu" and raw.dtype.itemsize <= 2)
    if small and raw.ndim == 1 and np.all(np.isfinite(raw)):
        return raw.astype(np.float32, copy=False)
    return column_values(table, name, where)


def row_keys(columns) -> np.ndarray:
    """One 64-bit number per event from its values, rounded to float32 so that a copy with fewer digits is found; unsigned integers are used as they are."""
    key = np.zeros(columns[0].size, np.uint64)
    for values in columns:
        bits = values if values.dtype.kind == "u" else (values.astype(np.float32) + np.float32(0)).view(np.uint32)
        key = (key ^ bits.astype(np.uint64)) * np.uint64(0x9E3779B97F4A7C15)
        key ^= key >> np.uint64(29)
    return key


def rounded(values, form) -> np.ndarray:
    """The values with a number of decimals or of significant digits."""
    values, (kind, count) = values.astype(float), form
    with np.errstate(divide="ignore"):
        power = count if kind == "decimals" else np.minimum(count - 1 - np.floor(np.log10(np.abs(values), out=np.zeros(values.size), where=values != 0)), 300)
    scale = 10.0 ** power
    return np.rint(values * scale) / scale


def decimal_form(values) -> tuple | None:
    """The coarsest decimal form that holds every value, as in a text file or for whole numbers; None for more than 7 digits."""
    exact = 1.2e-7 if values.dtype == np.float32 else 1e-12
    for form in [("decimals", n) for n in range(7)] + [("digits", n) for n in range(2, 7 if values.dtype == np.float32 else 8)]:
        if all(np.all(np.abs(rounded(v, form) - v) <= exact * np.abs(v)) for v in (values[:100], values)):
            return form
    return None


def chance_of_equal_counts(first, second) -> tuple:
    """(events of the first sample that have an equal partner of their own in the second, log of a limit on the probability that independent samples agree as well as these).

    The limit holds for any two distributions of independent events, also with repeated values. For samples of Poisson size, n1 of the m events with one
    value in both samples together are binomial, and sum (n1 - n2)^2/m is at least that of binomials with probability 1/2; copies make it smaller.
    Chernoff limit on that. For fixed sizes it is divided by the probability that Poisson numbers have these sizes.
    """
    pooled, place = np.unique(np.concatenate([first, second]), return_inverse=True)
    a, b = (np.bincount(p, minlength=pooled.size).astype(float) for p in np.split(place, [first.size]))
    both = a + b
    many = both > 1
    observed = float(np.sum((a - b)[many] ** 2 / both[many]))
    tilt = np.logspace(-2, 8, 80)
    total = observed * tilt
    for m, repeats in zip(*np.unique(both[many], return_counts=True), strict=True):
        middle, reach = m // 2, 5 * math.sqrt(m) + 2          # ten standard deviations
        k = np.arange(max(0, middle - reach // 1), min(m, middle + reach // 1) + 1)
        steps = np.concatenate([[0.0], np.cumsum(np.log((m - k[:-1]) / (k[:-1] + 1)))])
        weight = np.exp(steps - steps.max())
        total += repeats * np.log(np.exp(-np.outer(tilt, (2 * k - m) ** 2 / m)) @ (weight / weight.sum()) + 1e-300)
    sizes = sum(n * math.log(n) - n - math.lgamma(n + 1) for n in (first.size, second.size))
    return int(np.minimum(a, b).sum()), min(0.0, float(total.min()) - sizes)


def chance_of_single_pairs(first, second) -> tuple:
    """(rows that occur once in each sample, upper limit on the number expected by chance, log of the probability of so many): independent events agree
    between two samples at most as often as inside them, so the number of rows that occur twice or more in one of them measures the chance."""
    (a, copies), (b, others) = (np.unique(rows, return_counts=True) for rows in (first, second))
    single, repeated = np.intersect1d(a[copies == 1], b[others == 1], assume_unique=True).size, int((copies > 1).sum() + (others > 1).sum())
    expected = repeated + 3.0 * math.sqrt(repeated) + 3.0
    return single, expected, single - expected - single * math.log(single / expected) if single > expected else 0.0


def chance_of_equal_order(rows) -> float:
    """Log of the probability that events in random order come in the order of another sample with the same rows."""
    return math.fsum(math.lgamma(n + 1) for n in np.unique(rows, return_counts=True)[1].tolist()) - math.lgamma(rows.size + 1)


@dataclass(eq=False)
class Sample:
    entry: dict               # as in the input
    bins: list
    parts: dict               # condition bin: EventSet
    path: Path | None
    sha256: str | None
    values: dict = field(default_factory=dict)   # of all events, for the search for shared events
    weight: np.ndarray | None = None
    keys: np.ndarray | None = None               # from event_key
    known_rows: dict = field(default_factory=dict)
    known_forms: dict = field(default_factory=dict)

    def column(self, name) -> np.ndarray:
        return self.weight if name is None else self.values[name]

    def form(self, name) -> tuple | None:
        if name not in self.known_forms:
            self.known_forms[name] = decimal_form(self.column(name))
        return self.known_forms[name]

    def rows(self, columns) -> np.ndarray:
        """A number for each event from its values, rounded to float32; columns: ((name, or None for the weight, decimal forms to apply first), ...)."""
        if columns not in self.known_rows:
            self.known_rows[columns] = row_keys([functools.reduce(rounded, forms, self.column(name)) for name, forms in columns])
        return self.known_rows[columns]

    def repeated_rows(self) -> int:
        """Number of events whose values and weight, with all digits, are those of an earlier one; only values that occur twice in every column are compared."""
        def digits(name) -> np.ndarray:
            values = self.column(name)[left]
            return values if values.dtype == np.float32 else (values + 0.0).view(np.uint64)
        left = np.arange(self.weight.size)
        for name in (*self.values, None):
            keys = row_keys([digits(name)])
            values = np.sort(keys)
            repeated = values[1:][values[1:] == values[:-1]]
            if repeated.size < left.size / 2:             # else the column has few values and excludes little
                left = left[np.isin(keys, repeated)]
            if not left.size:
                return 0
        return left.size - np.unique(row_keys([digits(name) for name in (*sorted(self.values), None)])).size

    def full_rows(self, names) -> np.ndarray:
        """The rows with all their digits, without those that occur twice, and those with short numbers only."""
        values = [self.column(n).astype(float) for n in names]
        rows, counts = np.unique(row_keys([v.view(np.uint64) for v in values])[np.any([v != v.astype(np.float32) for v in values], axis=0)], return_counts=True)
        return rows[counts == 1]

    def in_order(self, names) -> bool:
        """Whether a column is sorted: then the order of the events says nothing."""
        return any(np.all(steps >= 0) or np.all(steps <= 0) for steps in (np.diff(self.column(n)) for n in names) if steps.any())


def read_sample(doc, place, problem, base, cull=True) -> Sample:
    """Reads and checks a sample; cull drops the values of events that no design can accept."""
    where = f"samples[{place}]"
    if isinstance(doc, dict) and doc.get("role") == "measurement":
        raise Refusal(f"{where}: a sample with the role measurement must not be read during the design; remove it from the input")
    fields(doc, where, ("id", "role", "kind", "condition_bin", "origin", "status", "weight_column"),
           ("process", "source_class", "live_time_s", "generated_weight", "file", "tree", "events", "release_id"))
    where = f"sample {identifier(doc['id'], f'{where}.id')}"
    choice(doc["role"], f"{where}.role", ("optimization", "evaluation"))
    kind = choice(doc["kind"], f"{where}.kind", ("rate", "signal", "background"))
    choice(doc["origin"], f"{where}.origin", ("data", "simulation", "synthetic"))
    labels = distinct([choice(v, f"{where}.status", ARTIFACT_LABELS) for v in items(doc["status"], f"{where}.status")], f"{where}.status")
    if doc["origin"] == "synthetic" and "synthetic" not in labels:
        raise InputError(f"{where}: a synthetic sample carries the status label synthetic")
    needed, foreign = (("source_class", "live_time_s"), ("process", "generated_weight")) if kind == "rate" else (("process",), ("source_class", "live_time_s"))
    if "release_id" in doc:
        words(doc["release_id"], f"{where}.release_id")
    if any(k not in doc for k in needed) or any(k in doc for k in foreign):
        raise InputError(f"{where}: the kind {kind} needs {', '.join(needed)} and has no {', '.join(foreign)}")
    if kind == "rate":
        choice(doc["source_class"], f"{where}.source_class", SOURCE_CLASSES)
        if (doc["origin"] == "simulation") != (doc["source_class"] == "simulation") and doc["origin"] != "synthetic":
            raise InputError(f"{where}: the origin {doc['origin']} does not fit the source class {doc['source_class']}")
        paths, wanted = list(problem.paths.values()), set(problem.size_columns)
    else:
        if problem.processes.get(choice(doc["process"], f"{where}.process", problem.processes))["kind"] != kind:
            raise InputError(f"{where}: the process {doc['process']} is not a {kind}")
        paths, wanted = [problem.paths[p] for p in problem.processes[doc["process"]]["paths"]], set(problem.offline_columns)
    wanted = wanted.union(*(p["columns"] for p in paths))
    # where the events lie
    spec = doc["condition_bin"]
    column = spec.get("column") if isinstance(spec, dict) else None
    if isinstance(spec, dict) and (set(spec) != {"column"} or not isinstance(column, str)):
        raise InputError(f"{where}.condition_bin: give the id of a bin, a list of ids, or {{\"column\": name}}")
    if column and any(b["interval"] is None for b in problem.bins.values()):
        raise InputError(f"{where}: a condition column needs an interval in every condition bin")
    names = list(problem.bins) if column else distinct([choice(b, f"{where}.condition_bin", problem.bins) for b in (spec if isinstance(spec, list) else [spec])], where)

    def for_bins(key, above=0) -> dict:
        """A number, or with a condition column one for each bin."""
        value = doc[key]
        if column:
            fields(value, f"{where}.{key}: with a condition column", names)
            return {b: number(value[b], f"{where}.{key}.{b}", above=above) for b in names}
        return dict.fromkeys(names, number(value, f"{where}.{key}", above=above))
    live_times = for_bins("live_time_s") if kind == "rate" else {}
    generated = for_bins("generated_weight") if "generated_weight" in doc else {}
    if ("file" in doc) == ("events" in doc):
        raise InputError(f"{where}: give either file or events")
    weight_name = doc["weight_column"]
    if weight_name is not None and not isinstance(weight_name, str):
        raise InputError(f"{where}.weight_column: a column name, or null for unweighted events")
    path = digest = None
    everything = wanted | set(problem.event_key) | {c for c in (weight_name, column) if c}
    if "file" in doc:
        if not isinstance(doc["file"], str):
            raise InputError(f"{where}.file: a file name is needed")
        path = Path(base) / doc["file"]
        table = read_table(path, everything, doc.get("tree"))
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
    elif isinstance(doc["events"], dict):
        table = doc["events"]
    else:
        raise InputError(f"{where}.events: an object of columns is needed")
    values = {k: number_column(table, k, where) for k in sorted(wanted | ({column} if column else set()))}
    lengths = {v.size for v in values.values()} | ({len(table[weight_name])} if weight_name in table else set())
    if len(lengths) != 1:
        raise InputError(f"{where}: " + ("the columns have different lengths" if lengths else "no column is read"))
    count = lengths.pop()
    weight = np.ones(count) if weight_name is None else column_values(table, weight_name, where)
    if kind == "rate" and np.any(weight <= 0):
        raise InputError(f"{where}: weights that undo a selection are positive")
    if kind == "rate" and any(np.any(values[c] < 0) for c in problem.size_columns):
        raise InputError(f"{where}: an event size is negative")
    keys = event_keys(table, problem.event_key, count, where) if problem.event_key else None
    reach = combine("or", [reachable(p["logic"], problem.space, values) for p in paths], None) if paths else np.zeros(count, bool)
    if not cull:
        reach = np.ones(count, bool)
    elif kind != "rate":
        for cut in problem.offline:
            reach = reach & reachable(cut["logic"], problem.space, values)
    parts, whole_set = {}, None
    placed = np.zeros(count, bool)
    for b in names:
        inside = np.ones(count, bool)
        if column:
            low, high = problem.bins[b]["interval"]
            inside = compare(values[column], ">=", low) & compare(values[column], "<", high)
            placed |= inside
        if whole_set is None or column:
            order = np.concatenate([np.flatnonzero(inside & reach), np.flatnonzero(inside & ~reach)])
            reached = int(np.sum(inside & reach))
            whole_set = EventSet(doc["id"], {k: values[k][order[:reached]] for k in wanted}, weight[order], reached, 1.0 / live_times[b] if kind == "rate" else 1.0,
                                 generated.get(b), b in generated, order)
        stored = weight[inside]
        if b in generated and not np.any(stored < 0) and stored.sum() > generated[b] * (1.0 + SAME_SUM):
            raise Refusal(f"{where}, condition bin {b}: generated_weight {generated[b]:g} is below the sum of the weights in the file, {stored.sum():g}; it is the sum before the skim")
        if kind != "rate" and problem.processes[doc["process"]]["expected"][b] > 0 and not whole_set.total > 0:
            raise Refusal(f"{where}, condition bin {b}: no events, or a sum of weights that is not positive; an efficiency is not defined")
        parts[b] = whole_set
    if column and not np.all(placed):
        raise InputError(f"{where}: {int(np.sum(~placed))} events lie in no condition bin")
    return Sample(doc, names, parts, path, digest, values, weight, keys)


def event_keys(table, names, count, where) -> np.ndarray:
    columns = []
    for name in names:
        raw = table.get(name)
        try:
            if isinstance(raw, list) or isinstance(raw, np.ndarray) and raw.dtype.kind in "US":   # text of a .csv file, or numbers of a JSON file
                if any(isinstance(v, (bool, float)) for v in raw):
                    raise ValueError
                raw = [int(v) for v in raw]
                raw = np.array(raw, np.uint64 if max(raw, default=0) >= 2 ** 63 else np.int64)
        except (ValueError, TypeError, OverflowError):
            raw = None
        if not isinstance(raw, np.ndarray) or raw.shape != (count,) or raw.dtype.kind not in "iu":
            raise InputError(f"{where}: the event key '{name}' must hold one integer of at most 64 bits per event")
        columns.append(raw.astype(np.uint64))
    return row_keys(columns)


def shared_events(a, b, pairs) -> tuple:
    """(what two samples share: "rows" the same events in the same order, "some" events, "open" if it is not excluded, or None; description); pairs:
    number of pairs of samples that are compared, for the probability of a wrong answer in any of them."""
    if a.sha256 and a.sha256 == b.sha256 and a.entry.get("tree") == b.entry.get("tree"):
        return "rows", "the same events in equal files"
    if a.keys is not None:
        between = np.intersect1d(a.keys, b.keys).size
        return ("some" if between else None), f"{between} equal event keys"
    names = tuple(sorted(set(a.values) & set(b.values)))
    if not names or not a.weight.size or not b.weight.size:
        return None, ""
    tests, found = 8 * pairs, (None, "")     # with and without the weight, as they are and in the decimal form of the other one, order and counts
    limit, doubt = (math.log(p / tests) for p in (CHANCE_PROBABILITY, DOUBTFUL_PROBABILITY))
    for columns in (names, (*names, None)):
        forms = tuple((c, () if a.form(c) == b.form(c) else tuple(f for f in (a.form(c), b.form(c)) if f)) for c in columns)
        for used in dict.fromkeys((tuple((c, ()) for c in columns), forms)):
            first, second = a.rows(used), b.rows(used)
            text = f"values{' and weights' * (None in columns)} in {', '.join(names)}{', rounded' * any(f for _, f in used)}"
            same = np.array_equal(first, second)
            if same and not a.in_order(columns) and chance_of_equal_order(first) < limit:
                return "rows", f"the same events: all rows are equal and in the same order, {text}"
            partners, chance = chance_of_equal_counts(first, second)
            text = f"{partners} pairs of equal {text}, probability of chance below {math.exp(max(min(0.0, chance + math.log(tests)), -700)):.1g}"
            if partners and chance < limit:
                return "rows" if same else "some", text
            if partners and (chance < doubt or first.size == second.size and np.ptp(first) and np.array_equal(np.sort(first), np.sort(second))):
                found = "open", text
    long = any(a.form(c) is None and b.form(c) is None for c in names)
    equal = np.intersect1d(a.full_rows(names), b.full_rows(names)).size if long and found[0] is None else 0
    if equal:
        return "open", f"{equal} pairs of values in {', '.join(names)} that are equal in all digits"
    if found[0] is None:
        for columns in (names, (*names, None)):
            used = tuple((c, ()) for c in columns)
            single, expected, chance = chance_of_single_pairs(a.rows(used), b.rows(used))
            if chance < doubt:
                return "open", (f"{single} pairs of equal values{' and weights' * (None in columns)} in {', '.join(names)}, rounded to float32; "
                                f"the repeated rows inside the samples allow at most {expected:.3g} by chance")
    return found


def identify_events(samples) -> list:
    """Refuses the same events in both roles, and in two entries of one process whose events cannot be matched; numbers the events of each role, the
    same event with the same number, so that its effects are added before squaring; returns warnings."""
    warnings, hint = [], "If they are different events, name an event_key that proves it, with a column that tells the samples apart"
    numbers, used, pairs = {}, {"optimization": 0, "evaluation": 0}, max(1, math.comb(len(samples), 2))
    for i, sample in enumerate(samples):
        role = sample.entry["role"]
        for other in samples[:i]:
            kind, text = shared_events(other, sample, pairs)
            if kind is None:
                continue
            names = f"the samples {other.entry['id']} ({other.entry['role']}) and {sample.entry['id']} ({role})"
            if kind == "open":
                warnings.append(f"{names} may share events ({text}): name an event_key to decide")
            elif other.entry["role"] != role:
                raise Refusal(f"{names} share events ({text}); a value on events that chose the design is biased: use disjoint samples or cross_fitting. {hint}")
            elif kind == "rows":
                numbers.setdefault(i, numbers[samples.index(other)])
            elif kind == "some" and sample.keys is None:
                if (other.entry["kind"], other.entry.get("process")) == (sample.entry["kind"], sample.entry.get("process")):
                    raise Refusal(f"{names} share events ({text}); give one entry with a list of condition bins, or an event_key. {hint}")
                warnings.append(f"{names} share events ({text}), which are treated as independent, so uncertainties can be too small: name an event_key")
        if i not in numbers:
            numbers[i] = np.arange(sample.weight.size) + used[role]
            used[role] += sample.weight.size
    for role in used:
        chosen = [i for i, s in enumerate(samples) if s.entry["role"] == role]
        if chosen and samples[chosen[0]].keys is not None:
            place = np.unique(np.concatenate([samples[i].keys for i in chosen]), return_inverse=True)[1]
            numbers.update(zip(chosen, np.split(place, np.cumsum([samples[i].weight.size for i in chosen])[:-1]), strict=True))
    for i, sample in enumerate(samples):
        for part in {id(p): p for p in sample.parts.values()}.values():
            part.ids = numbers[i][part.ids]
    return warnings


# ----------------------------------------------------------------------------------------------------- problem
class Problem:
    """The input without its events."""

    def __init__(self, doc, base):
        fields(doc, "input", ("problem_id", "condition_bins", "prescale_columns", "prescale_model", "dead_time", "streams", "paths", "menu", "offline", "search_space",
                              "processes", "samples", "objective", "selection_rule", "search"),
               ("note", "condition_variable", "budget_scope", "fixed_paths", "event_key", "cross_fitting", "flatness_step", "registration"))
        self.id = identifier(doc["problem_id"], "problem_id")
        self.space = Space(doc["search_space"])
        self.read_paths(doc)
        self.read_conditions(doc)
        self.offline = [self.read_offline(cut, i) for i, cut in enumerate(items(doc["offline"], "offline", empty=True))]
        distinct([c["id"] for c in self.offline], "offline")
        self.offline_columns = set().union(*(c["columns"] for c in self.offline))
        self.processes = {}
        for i, entry in enumerate(items(doc["processes"], "processes")):
            self.read_process(entry, f"processes[{i}]")
        self.event_key = distinct([identifier(k, "event_key") for k in items(doc.get("event_key", []), "event_key", empty=True)], "event_key")
        self.objective = Objective(doc["objective"], self, base)
        self.rule = self.read_rule(doc["selection_rule"])
        self.flatness_step = number(doc.get("flatness_step", 0.05), "flatness_step", above=0, high=1)
        self.registration = doc.get("registration", "unknown")
        if self.registration != "unknown":
            fields(self.registration, "registration", ("ref", "sha256"))
            words(self.registration["ref"], "registration.ref")
            if not re.fullmatch("[0-9a-f]{64}", words(self.registration["sha256"], "registration.sha256")):
                raise InputError("registration.sha256: 64 digits 0-9 a-f are needed")

    def read_paths(self, doc) -> None:
        if not isinstance(doc["streams"], dict):
            raise InputError("streams: an object is needed")
        self.size_columns = set()
        for name, size in doc["streams"].items():
            for option in self.space.alternatives(size, f"streams.{identifier(name, 'streams')}"):
                self.size_columns |= {self.read_size(option, f"streams.{name}")[0]} - {None}
        self.streams = doc["streams"]
        self.paths = {}
        for i, path in enumerate(items(doc["paths"], "paths")):
            fields(path, f"paths[{i}]", ("id", "logic", "streams"), ("role",))
            name = identifier(path["id"], f"paths[{i}].id")
            if name in self.paths:
                raise InputError(f"paths: {name} listed twice")
            role = choice(path.get("role", "physics"), f"path {name}: role", ROLES)
            written = distinct([choice(s, f"path {name}: streams", self.streams) for s in items(path["streams"], f"path {name}: streams")], f"path {name}: streams")
            self.paths[name] = {"id": name, "logic": path["logic"], "streams": written, "role": role, "columns": read_logic(path["logic"], self.space, f"path {name}: logic")}

        def path_list(value, where) -> list:
            return distinct([choice(p, where, self.paths) for p in items(value, where, empty=True)], where)
        self.fixed_paths, self.menu = path_list(doc.get("fixed_paths", []), "fixed_paths"), doc["menu"]
        gene = self.space.by_name.get(self.menu["gene"]) if isinstance(self.menu, dict) and set(self.menu) == {"gene"} else None
        if gene is not None and gene.type == "subset":
            path_list(list(gene.values), "menu")
        else:
            for option in self.space.alternatives(self.menu, "menu"):
                path_list(option, "menu")

    @staticmethod
    def read_size(size, where) -> tuple:
        if isinstance(size, dict) and "bytes" in size:
            return None, 0.0, number(fields(size, where, ("bytes",))["bytes"], where, low=0)
        fields(size, where, ("column",), ("factor", "offset_bytes"))
        return (identifier(size["column"], where), number(size.get("factor", 1), f"{where}.factor", low=0), number(size.get("offset_bytes", 0), f"{where}.offset_bytes", low=0))

    def read_conditions(self, doc) -> None:
        self.columns = {}
        for i, column in enumerate(items(doc["prescale_columns"], "prescale_columns")):
            fields(column, f"prescale_columns[{i}]", ("id", "prescales"), ("budget",))
            name = identifier(column["id"], f"prescale_columns[{i}].id")
            fields(column["prescales"], f"column {name}: prescales", self.paths)
            for path, d in column["prescales"].items():
                self.space.limits(d, f"column {name}: prescale of {path}", integer=True)
            budget = read_budget(column["budget"], f"column {name}: budget") if "budget" in column else {"headroom": 0.0}
            for limit in ("rate_hz", "bandwidth_Bps"):
                if limit in budget and (budget[limit] == "unknown" or not budget[limit] * (1.0 - budget["headroom"]) > 0):
                    raise InputError(f"column {name}: budget.{limit}: a positive number and a headroom below 1 are needed")
            if name in self.columns:
                raise InputError(f"prescale_columns: {name} listed twice")
            self.columns[name] = {"id": name, "prescales": column["prescales"], "budget": budget}
        self.model = choice(doc["prescale_model"], "prescale_model", MODELS)
        dead_time = doc["dead_time"]
        model = choice(dead_time.get("model") if isinstance(dead_time, dict) else None, "dead_time.model", ("none", "non-paralyzable", "paralyzable"))
        fields(dead_time, "dead_time", ("model",) if model == "none" else ("model", "tau_s", "rate"), () if model == "none" else ("minimum_live_fraction",))
        self.dead_time = {"model": model, "tau_s": 0.0, "rate": "after-prescales"}
        if model != "none":
            self.dead_time.update(tau_s=number(dead_time["tau_s"], "dead_time.tau_s", low=0),
                                  rate=choice(dead_time["rate"], "dead_time.rate", ("after-prescales", "before-prescales", "given")))
        self.minimum_live = number(dead_time["minimum_live_fraction"], "dead_time.minimum_live_fraction", low=0, high=1) if "minimum_live_fraction" in dead_time else None
        self.variable = doc.get("condition_variable")
        if self.variable is not None:
            fields(self.variable, "condition_variable", ("name", "unit"))
            identifier(self.variable["name"], "condition_variable.name")
            words(self.variable["unit"], "condition_variable.unit")
        self.bins = {}
        for i, entry in enumerate(items(doc["condition_bins"], "condition_bins")):
            given = self.dead_time["rate"] == "given"
            fields(entry, f"condition_bins[{i}]", ("id", "prescale_column", "wall_clock_s") + ("input_rate_hz",) * given, ("interval",))
            name = identifier(entry["id"], f"condition_bins[{i}].id")
            interval = entry.get("interval")
            if interval is not None:
                interval = [number(v, f"condition bin {name}: interval") for v in items(interval, f"condition bin {name}: interval")]
                if len(interval) != 2 or interval[0] >= interval[1] or self.variable is None:
                    raise InputError(f"condition bin {name}: an interval is [low, high] of the condition_variable")
            if name in self.bins:
                raise InputError(f"condition_bins: {name} listed twice")
            self.bins[name] = {"id": name, "column": choice(entry["prescale_column"], f"condition bin {name}: prescale_column", self.columns), "interval": interval,
                               "wall_clock_s": number(entry["wall_clock_s"], f"condition bin {name}: wall_clock_s", above=0),
                               "input_rate_hz": number(entry["input_rate_hz"], f"condition bin {name}: input_rate_hz", low=0) if given else None}
        intervals = sorted(b["interval"] for b in self.bins.values() if b["interval"])
        if any(a[1] > b[0] for a, b in itertools.pairwise(intervals)):
            raise InputError("condition_bins: the intervals overlap")
        self.members = {c: [b["id"] for b in self.bins.values() if b["column"] == c] for c in self.columns}
        empty = [c for c, members in self.members.items() if not members]
        if empty:
            raise InputError(f"prescale_columns: {', '.join(empty)} has no condition bin")
        several = any(len(m) > 1 for m in self.members.values())
        if several and "budget_scope" not in doc:
            raise InputError("budget_scope is needed: a prescale column has several condition bins")
        self.scope = choice(doc.get("budget_scope", "each-condition-bin"), "budget_scope", ("each-condition-bin", "time-average"))

    def read_offline(self, cut, place) -> dict:
        fields(cut, f"offline[{place}]", ("id", "logic"), ("plateau",))
        where = f"offline cut {identifier(cut['id'], f'offline[{place}].id')}"
        cut = {**cut, "columns": read_logic(cut["logic"], self.space, where)}
        if "plateau" not in cut:
            return cut
        plateau, where = cut["plateau"], f"{where}: plateau"
        fields(plateau, where, ("threshold", "abscissa", "curves", "analysis_range", "trigger_variable"), ("delta_plateau", "delta_plateau_reason", "turn_on_applied", "shape_uncertainty"))
        if cut["logic"]["op"] != "threshold":
            raise InputError(f"{where}: the cut must be a single threshold")
        low, _ = self.space.limits(plateau["threshold"], f"{where}.threshold")
        if choice(plateau["abscissa"], f"{where}.abscissa", ("offset", "ratio")) == "ratio" and low <= 0:
            raise InputError(f"{where}: a ratio needs positive thresholds")
        for curve in items(plateau["curves"], f"{where}.curves"):
            fields(curve, f"{where}.curves", ("bin", "points"))
            words(curve["bin"], f"{where}.curves.bin")
            points = [(number(fields(p, f"{where}.points", ("x", "efficiency"))["x"], f"{where}.x"), number(p["efficiency"], f"{where}.efficiency", low=0, high=1))
                      for p in items(curve["points"], f"{where}.points")]
            if len(points) < 2 or any(a[0] >= b[0] for a, b in itertools.pairwise(points)):
                raise InputError(f"{where}: a curve needs at least two points with rising x")
        ends = items(plateau["analysis_range"], f"{where}.analysis_range")
        if len(ends) != 2 or number(ends[0], where) >= number(ends[1], where):
            raise InputError(f"{where}.analysis_range: [low, high] is needed")
        applied = plateau.get("turn_on_applied", False)
        wide = exceeds(number(plateau.get("delta_plateau", DELTA_PLATEAU), f"{where}.delta_plateau", above=0, high=1), DELTA_PLATEAU)
        if not isinstance(applied, bool) or (applied or wide) != ("shape_uncertainty" in plateau):
            raise InputError(f"{where}: turn_on_applied true, or a delta_plateau above {DELTA_PLATEAU}, needs a shape_uncertainty, and only then")
        if applied or wide:
            number(plateau["shape_uncertainty"], f"{where}.shape_uncertainty", above=0, high=1)
        if wide != ("delta_plateau_reason" in plateau):
            raise InputError(f"{where}: a delta_plateau above {DELTA_PLATEAU} needs a delta_plateau_reason, and only then")
        if wide:
            words(plateau["delta_plateau_reason"], f"{where}.delta_plateau_reason")
        if not any(plateau["trigger_variable"] in p["columns"] for p in self.paths.values() if p["role"] == "physics"):
            raise InputError(f"{where}.trigger_variable: no physics path cuts on {plateau['trigger_variable']}")
        return cut

    def read_process(self, entry, where) -> None:
        fields(entry, where, ("id", "kind", "rate_per_live_second"), ("paths",))
        name = identifier(entry["id"], f"{where}.id")
        where = f"process {name}"
        if name in self.processes:
            raise InputError(f"processes: {name} listed twice")
        rates = fields(entry["rate_per_live_second"], f"{where}: rate_per_live_second", self.bins)
        counted = [p for p, path in self.paths.items() if path["role"] == "physics"]
        if "paths" in entry:
            counted = distinct([choice(p, f"{where}: paths", self.paths) for p in items(entry["paths"], f"{where}: paths")], f"{where}: paths")
        expected = {b: number(rates[b], f"{where}: rate_per_live_second.{b}", low=0) * self.bins[b]["wall_clock_s"] for b in self.bins}
        self.processes[name] = {"id": name, "kind": choice(entry["kind"], f"{where}: kind", ("signal", "background")), "paths": counted, "expected": expected,
                                "produced": math.fsum(expected.values())}
        if not self.processes[name]["produced"] > 0:
            raise InputError(f"{where}: the rate is 0 in every condition bin")

    def read_rule(self, doc) -> dict:
        kind = choice(doc.get("rule") if isinstance(doc, dict) else None, "selection_rule.rule", ("best-figure-of-merit", "smallest-use-within"))
        pareto = self.objective.aggregation == "pareto"
        fields(doc, "selection_rule", ("rule",) + ("fraction",) * (kind == "smallest-use-within") + ("scalar",) * pareto)
        if pareto:
            self.objective.scalar = choice(doc["scalar"], "selection_rule.scalar", ("minimum", "weighted"))
            self.objective.check_weights()
        if "fraction" in doc:
            number(doc["fraction"], "selection_rule.fraction", above=0, high=1)
        return doc

    # -- one design
    def design_key(self, design) -> tuple:
        return tuple(design[g.name] for g in self.space.genes)

    def bind(self, design) -> dict:
        """The menu, the logic and the sizes of one design."""
        chosen = {*self.fixed_paths, *Space.resolve(self.menu, design)}
        active = [p for p in self.paths if p in chosen]
        shares = {c: {p: 1.0 / d if d else 0.0 for p in active for d in [Space.count(column["prescales"][p], design)]} for c, column in self.columns.items()}
        return {"active": active, "logic": {p: bind(self.paths[p]["logic"], design) for p in active}, "shares": shares,
                "offline": [bind(c["logic"], design) for c in self.offline],
                "sizes": {s: self.read_size(Space.resolve(size, design), s) for s, size in self.streams.items() if any(s in self.paths[p]["streams"] for p in active)}}

    def bound_paths(self, plateau, bound) -> list:
        """The active physics paths that cut on the trigger variable of a plateau; without one there is no turn-on."""
        return [p for p in bound["active"] if self.paths[p]["role"] == "physics" and plateau["trigger_variable"] in logic_variables(bound["logic"][p])]

    def plateau_state(self, design, bound) -> tuple:
        """(largest shortfall of an offline cut from its plateau, factor on the signal yields for cuts on the turn-on)."""
        shortfall, factor = 0.0, 1.0
        for cut, decided in zip(self.offline, bound["offline"], strict=True):
            plateau = cut.get("plateau")
            if plateau is None or not self.bound_paths(plateau, bound):
                continue
            ends = [plateau_ends(c["curve"], plateau["analysis_range"], *decided[2:]) for c in self.placed_curves(plateau, design)]

            def lack(delta, ends=ends) -> float:
                return max(1.0 - delta - least / top if top > 0 else 1.0 for top, least in ends) if any(not top > 0 or exceeds(top * (1.0 - delta), least) for top, least in ends) else 0.0
            delta = plateau.get("delta_plateau", DELTA_PLATEAU)
            if lack(delta) and not plateau.get("turn_on_applied"):
                shortfall = max(shortfall, lack(delta))
            elif lack(min(delta, DELTA_PLATEAU)):
                factor *= 1.0 - plateau["shape_uncertainty"]
        return shortfall, factor

    @staticmethod
    def placed_curves(plateau, design) -> list:
        """The turn-on curves in the offline variable, for the online threshold of a design."""
        threshold = Space.resolve(plateau["threshold"], design)
        place = (lambda x: threshold + x) if plateau["abscissa"] == "offset" else (lambda x: threshold * x)
        return [{"bin": c["bin"], "curve": [{"x": place(p["x"]), "efficiency": p["efficiency"]} for p in c["points"]]} for c in plateau["curves"]]


# --------------------------------------------------------------------------------------------- figure of merit
def asimov_significance(signal, background, relative=0.0) -> float | None:
    """None without a value: a negative signal, or a background that is not positive."""
    if signal < 0 or not background > 0:
        return None
    ratio = signal / background
    if ratio >= 0.5:
        return math.sqrt(max(asimov_q0_counting(signal, background, (relative * background) ** 2 if relative else None), 0.0))
    # the closed form loses its digits: q = 2 b sum (-1)^(k+1) (1 - r^k) ratio^(k+1)/(k (k+1)) with r = v/(b + v), v the variance of the background
    share, factor, power, total = relative ** 2 * background / (1.0 + relative ** 2 * background), 0.0, 1.0, 0.0
    for k in range(1, 60):
        factor = factor * share + 1.0             # (1 - r^k)/(1 - r)
        term = factor * power / (k * (k + 1))
        total += term
        if abs(term) < 1e-17 * total:
            break
        power *= -ratio
    return signal * math.sqrt(2.0 * total / (background * (1.0 + relative ** 2 * background)))


def punzi_figure(efficiency, background, a) -> float | None:
    return efficiency / (a / 2.0 + math.sqrt(background)) if background >= 0 and efficiency >= 0 else None


class Objective:
    def __init__(self, doc, problem, base):
        kind = choice(doc.get("figure_of_merit") if isinstance(doc, dict) else None, "objective.figure_of_merit", FIGURES)
        fields(doc, "objective", ("figure_of_merit",) + {"punzi": ("punzi_a",), "evaluator": ("evaluator",)}.get(kind, ()),
               ("aggregation", "weights") + ("background_relative_uncertainty",) * (kind == "asimov-significance"))
        self.kind, self.processes = kind, problem.processes
        self.signals = [p for p, v in problem.processes.items() if v["kind"] == "signal"]
        self.backgrounds = [p for p, v in problem.processes.items() if v["kind"] == "background"]
        if not self.signals:
            raise InputError("processes: a signal is needed")
        if kind in ("asimov-significance", "punzi", "evaluator") and not self.backgrounds:
            raise InputError(f"processes: the figure {kind} needs a background")
        self.a = number(doc["punzi_a"], "objective.punzi_a", above=0) if kind == "punzi" else None
        self.relative = number(doc.get("background_relative_uncertainty", 0), "objective.background_relative_uncertainty", low=0)
        if (len(self.signals) > 1) != ("aggregation" in doc):
            raise InputError("objective.aggregation is needed for several signals, and only then")
        self.aggregation = choice(doc["aggregation"], "objective.aggregation", ("minimum", "weighted", "pareto")) if "aggregation" in doc else "single"
        self.scalar = self.aggregation
        self.weights = doc.get("weights")
        if self.aggregation == "pareto" and len(self.signals) > 3:
            raise InputError("objective: a Pareto front has at most three signals")
        self.check_weights()
        self.table = self.read_evaluator(doc["evaluator"], base) if kind == "evaluator" else None

    def check_weights(self) -> None:
        if self.scalar == "weighted":
            fields(self.weights, "objective.weights", self.signals)
            for name, weight in self.weights.items():
                number(weight, f"objective.weights.{name}", low=0)
            if not any(self.weights.values()):
                raise InputError("objective.weights: at least one weight must be above 0")

    @staticmethod
    def read_evaluator(ref, base) -> dict:
        fields(ref, "objective.evaluator", ("file", "sha256"))
        try:
            raw = (Path(base) / str(ref["file"])).read_bytes()
            doc = json.loads(raw)
        except (OSError, ValueError) as exc:
            raise InputError(f"cannot read the evaluator: {exc}") from None
        if hashlib.sha256(raw).hexdigest() != ref["sha256"]:
            raise Refusal("the evaluator has another sha256 than stated: it changed after it was named")
        fields(doc, "evaluator", ("schema", "quantity", "better", "status", "signal_yield", "background_yield", "figure"), ("note", "producer"))
        choice(doc["schema"], "evaluator.schema", ("figure-table/1",))
        choice(doc["better"], "evaluator.better", ("larger", "smaller"))
        for label in items(doc["status"], "evaluator.status"):
            choice(label, "evaluator.status", ARTIFACT_LABELS)
        axes = [np.array([number(v, f"evaluator.{k}", low=0) for v in items(doc[k], f"evaluator.{k}")]) for k in ("signal_yield", "background_yield")]
        rows = [[number(v, "evaluator.figure") for v in items(row, "evaluator.figure")] for row in items(doc["figure"], "evaluator.figure")]
        if any(a.size < 2 or np.any(np.diff(a) <= 0) for a in axes) or len(rows) != axes[0].size or any(len(r) != axes[1].size for r in rows):
            raise InputError("evaluator: two or more rising yields per axis, and one row of figures per signal yield, are needed")
        figure = np.array(rows)
        if doc["better"] == "smaller" and np.any(figure <= 0):
            raise InputError("evaluator: a figure of which the smaller one is better must be positive")
        return {"signal": axes[0], "background": axes[1], "figure": figure, "better": doc["better"], "quantity": doc["quantity"], "status": doc["status"]}

    def look_up(self, signal, background) -> float | None:
        s, b, figure = (self.table[k] for k in ("signal", "background", "figure"))
        if not (s[0] <= signal <= s[-1] and b[0] <= background <= b[-1]):
            return None
        i, j = (min(int(np.searchsorted(axis, x, "right")) - 1, axis.size - 2) for axis, x in ((s, signal), (b, background)))
        u, v = (signal - s[i]) / (s[i + 1] - s[i]), (background - b[j]) / (b[j + 1] - b[j])
        return float((1 - u) * ((1 - v) * figure[i, j] + v * figure[i, j + 1]) + u * ((1 - v) * figure[i + 1, j] + v * figure[i + 1, j + 1]))

    def figures(self, yields, factor=1.0) -> list:
        """The figure of each signal, or None; factor lowers the signal yields."""
        background, out = math.fsum(yields[p] for p in self.backgrounds), []
        for name in self.signals:
            signal = yields[name] * factor
            efficiency = signal / self.processes[name]["produced"]
            out.append({"asimov-significance": lambda: asimov_significance(signal, background, self.relative), "punzi": lambda: punzi_figure(efficiency, background, self.a),
                        "yield": lambda: signal if signal >= 0 else None, "efficiency-at-budget": lambda: efficiency if efficiency >= 0 else None,
                        "evaluator": lambda: self.look_up(signal, background)}[self.kind]())
        return out

    def smaller_is_better(self) -> bool:
        return self.table is not None and self.table["better"] == "smaller"

    def goodness(self, figure) -> float | None:
        """What is maximized: the figure, or 1/figure."""
        return None if figure is None else 1.0 / figure if self.smaller_is_better() else figure

    def combined(self, figures) -> float | None:
        """One number for all signals, by the aggregation (for pareto by the scalar of the selection rule)."""
        if None in figures:
            return None
        if self.scalar == "weighted":
            return math.fsum(self.weights[p] * f for p, f in zip(self.signals, figures, strict=True))
        return max(figures) if self.smaller_is_better() else min(figures)


# --------------------------------------------------------------------------------------------- one evaluation
def fired_paths(bound, names, column, block, known) -> tuple:
    on = [p for p in names if p in bound["shares"][column] and bound["shares"][column][p] > 0]
    return [decide(bound["logic"][p], block, known) for p in on], [bound["shares"][column][p] for p in on]


def rate_sums(events, bound, column, problem) -> dict:
    """Rate after and before the prescales and bandwidth, from the decisions of every event."""
    active, model = bound["active"], problem.model
    after = before = 0.0
    written = dict.fromkeys(bound["sizes"], 0.0)
    writers = {s: [p for p in active if s in problem.paths[p]["streams"]] for s in written}
    raw_too = problem.dead_time["rate"] == "before-prescales"
    for piece, block in events.blocks():
        known, weight = {}, events.weight[piece]
        masks, shares = fired_paths(bound, active, column, block, known)
        kept = kept_probability(masks, shares, model)
        if kept is None:
            break
        total = float(weight @ kept)
        after += total
        if raw_too:
            before += float(weight @ combine("or", masks, None))
        for stream, names in writers.items():
            size, share = bound["sizes"][stream], kept
            if len(names) < len(active):
                share = kept_probability(*fired_paths(bound, names, column, block, known), model)
                if share is None:
                    continue
            if size[0] is None:
                written[stream] += size[2] * (total if share is kept else float(weight @ share))
            else:
                written[stream] += float(events.weight_times_size(size)[piece] @ share)
    return {"rate_hz": after * events.scale, "raw_rate_hz": before * events.scale, "bandwidth_Bps": math.fsum(written.values()) * events.scale}


def selected_sum(events, bound, column, names, model) -> float:
    total = 0.0
    for piece, block in events.blocks():
        known = {}
        kept = kept_probability(*fired_paths(bound, names, column, block, known), model)
        if kept is None:
            break
        for cut in bound["offline"]:
            kept = kept * decide(cut, block, known)
        total += float(events.weight[piece] @ kept)
    return total


def live_fraction(dead_time, rate) -> float:
    occupancy = rate * dead_time["tau_s"]
    return {"none": lambda: 1.0, "non-paralyzable": lambda: 1.0 / (1.0 + occupancy), "paralyzable": lambda: math.exp(-occupancy)}[dead_time["model"]]()


def evaluate(problem, events, design) -> dict:
    """Rates, live fractions, yields, figures and constraints of one design; events: {(process or "rate", condition bin): EventSet}."""
    bound = problem.bind(design)
    sums, bins, yields, efficiencies = {}, {}, {}, {}
    for name, entry in problem.bins.items():
        source = events["rate", name]
        key = id(source), entry["column"]
        if key not in sums:
            sums[key] = rate_sums(source, bound, entry["column"], problem)
        rates = sums[key]
        causing = {"after-prescales": rates["rate_hz"], "before-prescales": rates["raw_rate_hz"], "given": entry["input_rate_hz"]}[problem.dead_time["rate"]]
        bins[name] = {"rate_hz": rates["rate_hz"], "bandwidth_Bps": rates["bandwidth_Bps"], "input_rate_hz": causing, "live_fraction": live_fraction(problem.dead_time, causing)}
    for physics_process, entry in problem.processes.items():
        parts = {}
        for name, expected in entry["expected"].items():
            if expected == 0:
                continue
            source, column = events[physics_process, name], problem.bins[name]["column"]
            key = id(source), column, physics_process
            if key not in sums:
                sums[key] = selected_sum(source, bound, column, entry["paths"], problem.model) / source.total
            parts[name] = sums[key]
        efficiencies[physics_process] = parts
        yields[physics_process] = math.fsum(eff * bins[name]["live_fraction"] * entry["expected"][name] for name, eff in parts.items())
    uses = {}
    for name, column in problem.columns.items():
        for quantity in ("rate_hz", "bandwidth_Bps"):
            if quantity in column["budget"]:
                uses[quantity, name] = column_value(problem, bins, name, quantity) / (column["budget"][quantity] * (1.0 - column["budget"]["headroom"]))
    shortfall, factor = problem.plateau_state(design, bound)
    live_lack = 0.0 if problem.minimum_live is None else max(0.0, problem.minimum_live - min(b["live_fraction"] for b in bins.values()))
    use = max(uses.values(), default=0.0)
    figures = problem.objective.figures(yields, factor)
    return {"design": design, "bins": bins, "efficiencies": efficiencies, "yields": yields, "signal_factor": factor, "uses": uses, "use": use, "figures": figures,
            "figure": problem.objective.combined(figures), "plateau_shortfall": shortfall, "live_fraction_shortfall": live_lack,
            "violation": max(0.0, use - 1.0, shortfall, live_lack), "bound": bound}


def column_value(problem, bins, column, quantity) -> float:
    members = problem.members[column]
    if problem.scope == "each-condition-bin":
        return max(bins[b][quantity] for b in members)
    clock = [problem.bins[b]["wall_clock_s"] for b in members]
    return math.fsum(t * bins[b][quantity] for t, b in zip(clock, members, strict=True)) / math.fsum(clock)
