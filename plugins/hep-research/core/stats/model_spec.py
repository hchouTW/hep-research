"""Executable binding of the shared model specification model-spec/1 (hep-statistics R1b; contracts 3.33.0).

A model-spec document is the next version of contracts/schemas/statistical_model.json: the existing model card
(channels, samples, constraints, ensemble) optionally enriched, or the spec form ("schema": "model-spec/1") with a
parameter table and an nll block for models without channels (a chi2 fit to points with covariance, an unbinned fit, a
user NLL). The caller validates the document with contracts.validate (core never imports contracts); from_document()
re-checks only the invariants this module relies on and binds the implementation the document names:

  builtin   a family evaluated here from the document alone: binned-poisson (card form, HistFactory code4
            normalization factors with standard Gaussian constraints, log-normal and Poisson constraint forms),
            binned-poisson-bb (Barlow-Beeston with the MC counts of every sample, profiled per bin) and gaussian-chi2/<f>
            (points y with covariance cov at abscissae x; f = constant, line, broken-power-law). The builders are
            written independently of the tools' model code: they import none of likelihood_limits, template_fit,
            covariance_fit or broken_power_law, so comparing a tool with its builtin twin tests something;
  adapter   an existing tool's model, looked up by id in a registry that the tool's adapter module fills when it is
            imported (core never imports skills, adapters or examples);
  plugin    a user function "path:function" nll(theta, blocks) -> -ln L, loaded only with allow_plugin;
  opaque    a callable given through from_callable() (no document needed; some checks are unavailable and are listed
            by ledger_items()).

Conventions: nll() returns -ln L (not -2 ln L, not +ln L) as a float64 Python float; +inf outside the declared domain
(bounds, a negative expected count, a zero expectation with events); NaN is never returned (ModelEvaluationError).
Constant terms are declared in nll.constants (full, theta-free-dropped or saturated) with the dropped terms named;
they cancel in Delta NLL at fixed data and matter only across datasets. magnitude() is the M of the R1 tolerance
1e-8 + 1e-12 M: the sum of the magnitudes of the intermediate terms (|n ln nu| + nu per bin, |r_i (C^-1 r)_i| / 2 per
point), not the combined value. Data hash "model-data/1": SHA-256 over, for each data block in sorted name order, the
canonical JSON header {"dtype": "<f8", "name": ..., "shape": [...]} followed by the values as little-endian float64.
Under unconditional-prior a Poisson-constrained factor f is drawn from Gamma(shape tau a, scale 1/tau), tau = 1/w^2:
the posterior of Poisson(tau a | tau f) under the scale prior pi(f) ~ 1/f (mean a; a flat prior gives shape tau a + 1).
The document's generator block applies: provides false removes the generator, kinds narrows the kinds.
Toy generators follow core/stats/toy_ensemble.py: toy_generator(kind, theta, aux_obs) returns generate(rng, index),
which returns a Toy(main, aux, theta_gen): the main data, this toy's auxiliary observables and the full parameter
point it was generated at.

Applicability (hep-statistics FIX-R1B-R2-APPLICABILITY): check_document() is the operation check of the tool
contract contracts/tool_contracts/model_spec.json (read through core/stats/applicability_table.json). It binds a
document and evaluates the conditions data-hash-declared (warn: the document does not pin its data with
nll.data_sha256), data-hash-matches (reject: the declared hash differs from the model-data/1 hash of the bound blocks)
and nll-finite-at-init (reject: -ln L is not finite at the init column, inside the parameter table's bounds); the
outcomes, followed by ledger_items(), are the "assumption_ledger" of its output. from_document() itself is unchanged.

CLI: python3 core/stats/model_spec.py check --model FILE [--dataset FILE] [--allow-plugin] [--applicability FILE]
binds the document (the adapters of core/stats/model_adapters.py registered; validate it first with contracts.validate,
which core does not import) and prints the parameter table, -ln L and its magnitude at the init column, the data hash,
the generator kinds and stream and the assumption ledger, labeled [General method]. In --dataset the auxiliary values
are given by name, {"aux": {"PARAMETER": VALUE, ...}}; a list whose order is ambiguous is refused.
Exit codes: 0 ok; 2 rejected input (a reject condition fired, or the document, the dataset or an argument is invalid);
3 the applicability declaration is missing.
Standard library only (NumPy is not needed by any builtin).
"""
from __future__ import annotations
if __name__ == "__main__":  # hep-research interpreter guard (tests/tools/test_python_compat.py)
    import sys as _sys
    from pathlib import Path as _Path
    _sys.dont_write_bytecode = True
    _root = str(_Path(__file__).resolve().parents[2])
    if _root not in _sys.path:
        _sys.path.insert(0, _root)
    try:
        from core.interpreter_guard import guard as _guard
    except ImportError:  # copied outside the plugin
        pass
    else:
        _guard()

import hashlib
import json
import copy
import math
import os
import struct
from dataclasses import dataclass, replace
from pathlib import Path
from collections.abc import Callable, Mapping
from typing import Any, NamedTuple, cast

SCHEMA = "model-spec/1"
FAMILIES = ("binned-poisson", "binned-poisson-bb", "gaussian-chi2", "unbinned-extended", "unbinned", "deviance-mixed",
            "user-supplied")
IMPLEMENTATION_KINDS = ("builtin", "adapter", "plugin", "opaque")
CONSTANTS = ("full", "theta-free-dropped", "saturated")
ROLES = ("poi", "nuisance", "fixed")
ENSEMBLE_KINDS = ("conditional-fluctuated-aux", "conditional-fixed-aux", "unconditional-prior", "plug-in")
PROPERTY_NAMES = ("extended", "weighted_events", "boundary_parameters", "nll_finite_everywhere", "symmetries",
                  "degenerate_directions")
CHI2_FAMILIES = {"constant": ("c",), "line": ("a", "b"), "broken-power-law": ("log_a", "gamma1", "gamma2", "log_xb")}
LEDGER_SOURCE = "model-spec"
AUX = "aux"                     # the data block of the auxiliary values, one per constrained parameter


class ModelSpecError(ValueError):
    """An invalid document or binding (exit 2 in a CLI)."""


class ModelEvaluationError(RuntimeError):
    """The NLL raised or returned NaN."""


@dataclass(frozen=True)
class Parameter:
    name: str
    role: str
    init: float
    lower: float | None = None
    upper: float | None = None
    constraint: str | None = None
    scale: str = "linear"

    def inside(self, value: float) -> bool:
        return (self.lower is None or value >= self.lower) and (self.upper is None or value <= self.upper)


class Toy(NamedTuple):
    """One generated toy: main data, auxiliary observables of this toy, full parameter point it was generated at."""
    main: Any
    aux: tuple
    theta_gen: tuple


@dataclass
class Binding:
    """What an implementation supplies: nll(theta_list, blocks) -> -ln L; optional magnitude, generator factory,
    analytic gradient. blocks are the data blocks (name -> flat list of floats) the NLL is evaluated on."""
    nll: Callable[[list, Mapping], float]
    blocks: dict
    shapes: dict
    magnitude: Callable[[list, Mapping], float] | None = None
    generator: Callable[..., Callable] | None = None     # generator(kind, theta_list, aux_obs) -> generate(rng, index)
    gradient: Callable[[list, Mapping], list] | None = None
    kinds: tuple = ()
    rng: str = "python-random"
    aux_block: str | None = None                          # name of the block that holds the auxiliary observables
    notes: dict | None = None
    names: tuple | None = None      # the implementation's own parameter names, in the order it reads theta
    aux_names: tuple | None = None  # the constrained parameter of each auxiliary value, in the order it reads them
    # -ln L minus a constant of the data set, summed without the rounding of large terms; and that constant
    relative: Callable[[list, Mapping], float] | None = None
    constant: Callable[[Mapping], float] | None = None
    # (relative, rows A, residuals r) with relative = |r|^2 / 2, gradient A^T r, positive curvature A^T A; for minima.py
    expansion: Callable[[list, Mapping], tuple] | None = None
    same_side: tuple = ()           # the parameters with an up and a down variation not on different sides: several minima are likely


_ADAPTERS: dict[str, Callable] = {}


def register_adapter(adapter_id: str, factory: Callable) -> None:
    """Register factory(doc, *, blocks, allow_plugin, base_dir) -> (Binding, parameters or None) under adapter_id.
    An adapter whose NLL reads theta in a fixed order gives that order as Binding.names: from_document then matches a
    document's table by name (_match_parameters).
    Adapter modules call this when they are imported; registering the same id twice with another factory is refused."""
    if not isinstance(adapter_id, str) or not adapter_id:
        raise ModelSpecError("an adapter id must be a non-empty string")
    have = _ADAPTERS.get(adapter_id)
    if have is not None and _identity(have) != _identity(factory):
        raise ModelSpecError(f"adapter id {adapter_id!r} is already registered by another factory")
    _ADAPTERS[adapter_id] = factory


def _identity(fn) -> tuple:
    # (source file, qualified name): a re-import of the same adapter file registers the same factory again, also
    # under another module name (a script loaded by path, as tests do); a callable without code keeps its module
    code = getattr(fn, "__code__", None)
    where = os.path.realpath(code.co_filename) if code is not None else getattr(fn, "__module__", None)
    return where, getattr(fn, "__qualname__", None)


def registered_adapters() -> tuple:
    return tuple(sorted(_ADAPTERS))


# ----------------------------------------------------------------------------------------------------- data hash
def _flatten(value, shape: list) -> list:
    if isinstance(value, (list, tuple)):
        shape.append(len(value))
        out: list = []
        inner: list | None = None
        for item in value:
            sub: list = []
            out.extend(_flatten(item, sub))
            if inner is None:
                inner = sub
            elif sub != inner:
                raise ModelSpecError("a data block must be a rectangular array of numbers")
        shape.extend(inner or [])
        return out
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ModelSpecError(f"a data block holds numbers only, got {type(value).__name__}")
    return [float(value)]


def normalize_blocks(blocks: Mapping) -> tuple[dict, dict]:
    """(flat float lists, shapes) of the data blocks."""
    flat, shapes = {}, {}
    for name, value in blocks.items():
        if not isinstance(name, str) or not name:
            raise ModelSpecError("data block names must be non-empty strings")
        shape: list = []
        flat[name] = _flatten(value, shape)
        shapes[name] = shape
    return flat, shapes


def _aux_by_name(values: Mapping, order: tuple | None) -> list:
    """The auxiliary values, given by the name of the constrained parameter, in the implementation's order."""
    if order is None:
        raise ModelSpecError("this implementation does not name its auxiliary values: give aux as a list in its "
                             "documented order")
    missing, unknown = [n for n in order if n not in values], sorted(str(n) for n in set(values) - set(order))
    if missing or unknown:
        raise ModelSpecError(f"aux by name needs one value per constrained parameter: missing {missing}, unknown {unknown}")
    return [_number(values[n], f"aux.{n}") for n in order]


def _check_aux_list(doc: dict, values: list, order: tuple) -> None:
    """A plain list has no names. It is accepted when its order cannot matter (one value, or equal values) or when the
    document's constraints list the parameters in the order in which the implementation reads them."""
    if len(values) != len(order):
        raise ModelSpecError(f"aux has {len(values)} values, the model {len(order)} constrained parameters {list(order)}")
    listed = [c.get("parameter") for c in doc.get("constraints", []) if c.get("parameter") in order]
    if len(set(values)) > 1 and listed != list(order):
        raise ModelSpecError(f"the order of the aux list is ambiguous: the document's constraints list {listed}, this "
                             f"implementation reads {list(order)}. Give the values by name: "
                             '{"aux": {' + ", ".join(f'"{n}": ...' for n in order) + "}}")


def data_sha256(blocks: Mapping, shapes: Mapping | None = None) -> str:
    """SHA-256 of the data blocks in the model-data/1 byte stream (module docstring)."""
    if shapes is None:
        blocks, shapes = normalize_blocks(blocks)
    h = hashlib.sha256()
    for name in sorted(blocks):
        vals = [float(v) for v in blocks[name]]
        if not all(math.isfinite(v) for v in vals):
            raise ModelSpecError(f"data block {name!r} holds a non-finite value")
        header = json.dumps({"dtype": "<f8", "name": name, "shape": list(shapes[name])}, sort_keys=True,
                            separators=(",", ":"))
        h.update(header.encode("utf-8"))
        h.update(struct.pack(f"<{len(vals)}d", *vals))
    return h.hexdigest()


# ------------------------------------------------------------------------------------------------- parameters
def _number(v, what: str) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        raise ModelSpecError(f"{what} must be a finite number")
    return float(v)


def parameters_from(rows) -> tuple:
    if not isinstance(rows, list) or not rows:
        raise ModelSpecError("parameters must be a non-empty list")
    out, seen = [], set()
    for i, r in enumerate(rows):
        if not isinstance(r, dict) or not isinstance(r.get("name"), str) or not r["name"]:
            raise ModelSpecError(f"parameters[{i}] needs a name")
        if r["name"] in seen:
            raise ModelSpecError(f"parameter {r['name']!r} is listed twice")
        seen.add(r["name"])
        if r.get("role") not in ROLES:
            raise ModelSpecError(f"parameter {r['name']!r}: role must be one of {ROLES}")
        lo = _number(r["lower"], f"{r['name']}.lower") if r.get("lower") is not None else None
        hi = _number(r["upper"], f"{r['name']}.upper") if r.get("upper") is not None else None
        init = _number(r.get("init"), f"{r['name']}.init")
        if lo is not None and hi is not None and not lo < hi:
            raise ModelSpecError(f"parameter {r['name']!r}: lower must be below upper")
        p = Parameter(r["name"], r["role"], init, lo, hi, r.get("constraint"), r.get("scale", "linear"))
        if not p.inside(init):
            raise ModelSpecError(f"parameter {r['name']!r}: init {init} lies outside its bounds")
        out.append(p)
    return tuple(out)


def _card_parameters(doc: dict) -> tuple:
    """Parameter table of a card without one: the poi (init 1, unbounded), free normalizations (init 1, lower 0),
    constrained normalizations (standardized: init 0; Poisson form: the factor itself, init 1, lower 0)."""
    cons = {c.get("parameter"): c for c in doc.get("constraints", [])}
    rows, seen = [], set()
    if isinstance(doc.get("poi"), str):
        rows.append({"name": doc["poi"], "role": "poi", "init": 1.0})
        seen.add(doc["poi"])
    for s in doc.get("samples", []):
        for m in s.get("modifiers", []):
            p = m.get("parameter")
            if p in seen:
                continue
            seen.add(p)
            if m.get("type") == "free-normalization":
                rows.append({"name": p, "role": "nuisance", "init": 1.0, "lower": 0.0})
            elif m.get("type") == "constrained-normalization":
                c = cons.get(p, {})
                if c.get("form") == "poisson":
                    rows.append({"name": p, "role": "nuisance", "init": 1.0, "lower": 0.0, "constraint": c.get("aux_id")})
                else:
                    rows.append({"name": p, "role": "nuisance", "init": 0.0, "constraint": c.get("aux_id")})
    return parameters_from(rows)


# ---------------------------------------------------------------------------------------------- the model
class ModelSpec:
    """A bound model (module docstring). theta is a sequence over all parameters in table order, or a mapping by
    name that names every non-fixed parameter (fixed ones take their init)."""

    def __init__(self, doc: dict, parameters: tuple, binding: Binding, *, opaque: bool = False) -> None:
        self.doc = doc
        self.parameters = tuple(parameters)
        self.names = tuple(p.name for p in self.parameters)
        self._binding = binding
        self.opaque = opaque
        self.blocks = binding.blocks
        self.shapes = binding.shapes

    # parameters
    def theta(self, theta) -> list:
        if isinstance(theta, Mapping):
            missing = [p.name for p in self.parameters if p.role != "fixed" and p.name not in theta]
            unknown = sorted(set(theta) - set(self.names))
            if missing or unknown:
                raise ModelSpecError(f"theta mapping: missing {missing}, unknown {unknown}")
            vals = [theta.get(p.name, p.init) for p in self.parameters]
        else:
            vals = list(theta)
            if len(vals) != len(self.parameters):
                raise ModelSpecError(f"theta needs {len(self.parameters)} values in parameter order, got {len(vals)}")
        return [float(v) for v in vals]

    def init(self) -> list:
        return [p.init for p in self.parameters]

    def index(self, name: str) -> int:
        return self.names.index(name)

    def _blocks(self, dataset) -> dict:
        if dataset is None:
            return self.blocks
        if isinstance(dataset.get(AUX), Mapping) and self._binding.aux_block == AUX:
            dataset = {**dataset, AUX: _aux_by_name(dataset[AUX], self.aux_names)}
        flat, shapes = normalize_blocks(dataset)
        merged = dict(self.blocks)
        for k, v in flat.items():
            if k in self.shapes and shapes[k] != self.shapes[k]:
                raise ModelSpecError(f"data block {k!r} has shape {shapes[k]}, the model declares {self.shapes[k]}")
            merged[k] = v
        return merged

    def on(self, dataset) -> ModelSpec:
        """The same model with the blocks of dataset as its data (an Asimov data set, for example)."""
        other = copy.copy(self)
        other.blocks = self._blocks(dataset)
        other._binding = replace(self._binding, blocks=other.blocks)
        return other

    # evaluation
    def nll(self, theta, dataset=None) -> float:
        """-ln L at theta (float64); +inf outside the bounds or the model's domain, a NaN parameter included (an
        optimizer reaches one through inf arithmetic in a step and must be able to reject it: newton_fit does); a NaN
        or a -inf NLL raises ModelEvaluationError."""
        return self._value(self._binding.nll, theta, dataset)

    def objective(self, theta, dataset=None) -> float:
        """What a fit minimizes: nll() - objective_constant(). For the built-in binned Poisson model it is summed relative to
        the saturated model (every expectation equal to its count), so that its rounding does not grow with the counts;
        for other models it is nll() itself."""
        return self._value(self._binding.relative or self._binding.nll, theta, dataset)

    def objective_constant(self, dataset=None) -> float:
        """nll() - objective(), a constant of the data set."""
        constant = self._binding.constant
        return 0.0 if constant is None or self._binding.relative is None else float(constant(self._blocks(dataset)))

    def expansion(self, dataset=None):
        """x -> (objective, rows A, residuals r) with objective = |r|^2 / 2, gradient A^T r, curvature A^T A; None when the model has no such function."""
        e = self._binding.expansion
        if e is None:
            return None
        blocks = self._blocks(dataset)
        return lambda x: e(x, blocks)

    @property
    def same_side(self) -> tuple:
        """Parameters whose up and down variations lie on the same side in some sample or bin, or of which one is zero."""
        return self._binding.same_side

    def _value(self, function, theta, dataset) -> float:
        th = self.theta(theta)
        if not all(math.isfinite(v) for v in th) or not all(p.inside(v) for p, v in zip(self.parameters, th)):
            return math.inf
        try:
            v = function(th, self._blocks(dataset))
        except (ModelSpecError, ModelEvaluationError):
            raise
        except Exception as exc:  # noqa: BLE001  (an implementation's failure is reported, never hidden)
            raise ModelEvaluationError(f"the NLL raised {type(exc).__name__}: {exc}") from exc
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise ModelEvaluationError(f"the NLL returned {type(v).__name__}, not a number")
        v = float(v)
        if math.isnan(v):
            raise ModelEvaluationError("the NLL returned NaN")
        if v == -math.inf:
            raise ModelEvaluationError("the NLL returned -inf (an unbounded likelihood)")
        return v

    def magnitude(self, theta, dataset=None) -> float | None:
        if self._binding.magnitude is None:
            return None
        return float(self._binding.magnitude(self.theta(theta), self._blocks(dataset)))

    def gradient(self, theta, dataset=None):
        g = self._binding.gradient
        return None if g is None else [float(v) for v in g(self.theta(theta), self._blocks(dataset))]

    def hessian(self, theta, dataset=None):
        return None   # no implementation provides an analytic Hessian in model-spec/1

    def toy_generator(self, kind: str, theta, aux_obs=None):
        """generate(rng, index) -> Toy for toy_ensemble.run. Refuses kinds the model does not support and models
        without a generator (EnsembleError, from core.stats.toy_ensemble)."""
        from core.stats.toy_ensemble import EnsembleError
        if kind not in ENSEMBLE_KINDS:
            raise EnsembleError(f"ensemble kind must be one of {ENSEMBLE_KINDS}, got {kind!r}")
        if self._binding.generator is None:
            raise EnsembleError("this model provides no toy generator (generator.provides is false or it is opaque)")
        if kind not in self._binding.kinds:
            raise EnsembleError(f"this model generates the kinds {list(self._binding.kinds)}, not {kind!r}")
        th = self.theta(theta)
        if isinstance(aux_obs, Mapping):
            aux_obs = _aux_by_name(aux_obs, self.aux_names)
        return self._binding.generator(kind, th, None if aux_obs is None else [float(v) for v in aux_obs])

    @property
    def generator_kinds(self) -> tuple:
        return tuple(self._binding.kinds) if self._binding.generator is not None else ()

    @property
    def rng(self) -> str:
        return self._binding.rng

    @property
    def aux_names(self) -> tuple | None:
        """The constrained parameter of each auxiliary value, in the order the implementation reads them: the order of
        a plain list given to nll() or toy_generator(). None when the implementation does not name them."""
        return self._binding.aux_names

    def aux_obs(self) -> list:
        name = self._binding.aux_block
        return list(self.blocks.get(name, [])) if name else []

    def data_sha256(self) -> str:
        return data_sha256(self.blocks, self.shapes)

    def ledger_items(self, *, reports_cross_dataset_statistic: bool = False, needed_properties=()) -> list:
        """Assumption-ledger items (R6a format: source model-spec, result not-checked, action none) for the checks this
        model cannot support. Optional (listed, never blocking): analytic gradient, undeclared properties a consumer
        names in needed_properties, missing generator, constant terms unless a GoF, saturated or cross-dataset
        statistic is reported. Blocking: the data hash when the data blocks are not exposed."""
        raw_nll, raw_props = self.doc.get("nll"), self.doc.get("properties")
        nll_block = raw_nll if isinstance(raw_nll, dict) else {}
        props = raw_props if isinstance(raw_props, dict) else {}
        items = []

        def item(name, optional, note):
            items.append({"name": name, "source": LEDGER_SOURCE, "result": "not-checked", "action": "none",
                          "optional": optional, "note": note})
        if (nll_block.get("provides") or {}).get("gradient") != "analytic" or self._binding.gradient is None:
            item("model-analytic-gradient", True, "no analytic gradient: numerical derivatives are used")
        for name in needed_properties:
            if name not in PROPERTY_NAMES:
                raise ModelSpecError(f"unknown model property {name!r}")
            if name not in props:
                item("model-properties", True, f"property {name} is not declared by the model")
        if self._binding.generator is None:
            item("model-generator", True, "the model provides no toy generator")
        if nll_block.get("constants") not in CONSTANTS:
            item("model-constant-terms", not reports_cross_dataset_statistic,
                 "the constant terms of the NLL are not declared" +
                 ("; a GoF, saturated or cross-dataset NLL statistic depends on them" if reports_cross_dataset_statistic
                  else "; Delta NLL at fixed data does not depend on them"))
        if not self.blocks:
            item("model-data-hash", False, "the data blocks the NLL is evaluated on are not exposed: no data hash")
        return items


# ------------------------------------------------------------------------------------------- numerical helpers
def same_side(up: float, down: float) -> bool:
    """Whether a systematic with these changes up and down moves an expectation to one side only: its -ln L then easily has several
    minima. One of the changes may be zero."""
    return up * down >= 0.0 and (up != 0.0 or down != 0.0)


def _solve_dense(a: list, b: list) -> list:
    """x of a x = b by Gaussian elimination with partial pivoting (small systems)."""
    n = len(a)
    m = [list(map(float, row)) + [float(v)] for row, v in zip(a, b)]
    for c in range(n):
        piv = max(range(c, n), key=lambda r: abs(m[r][c]))
        if m[piv][c] == 0.0:
            raise ModelSpecError("singular linear system")
        m[c], m[piv] = m[piv], m[c]
        for r in range(c + 1, n):
            f = m[r][c] / m[c][c]
            if f:
                for k in range(c, n + 1):
                    m[r][k] -= f * m[c][k]
    x = [0.0] * n
    for r in range(n - 1, -1, -1):
        x[r] = (m[r][n] - sum(m[r][k] * x[k] for k in range(r + 1, n))) / m[r][r]
    return x


def code4_poly(hi: float, lo: float) -> list:
    """Coefficients b_1..b_6 of the HistFactory code-4 polynomial 1 + sum b_k t^k on |t| < 1, which matches hi^t
    (t >= 1) and lo^-t (t <= -1) with value, slope and curvature at t = +-1."""
    if not (hi > 0 and lo > 0):
        raise ModelSpecError("code4 factors hi and lo must be positive")
    lh, ll = math.log(hi), math.log(lo)
    rows, rhs = [], []
    for t, val, d1, d2 in ((1.0, hi, hi * lh, hi * lh * lh), (-1.0, lo, -lo * ll, lo * ll * ll)):
        rows.append([t ** k for k in range(1, 7)])
        rhs.append(val - 1.0)
        rows.append([k * t ** (k - 1) for k in range(1, 7)])
        rhs.append(d1)
        rows.append([k * (k - 1) * t ** (k - 2) for k in range(1, 7)])
        rhs.append(d2)
    return _solve_dense(rows, rhs)


def code4_factor(t: float, hi: float, lo: float, poly: list) -> float:
    if t >= 1.0:
        return hi ** t
    if t <= -1.0:
        return lo ** (-t)
    acc, p = 1.0, 1.0
    for b in poly:
        p *= t
        acc += b * p
    return acc


def poisson_draw(rng, mean: float) -> int:
    """A Poisson count by inversion of the CDF with one uniform (sequential search from the mode for large means)."""
    if mean <= 0.0:
        return 0
    u = rng.random()
    k = int(mean)
    logp = k * math.log(mean) - mean - math.lgamma(k + 1)
    pk = math.exp(logp)
    # CDF at the mode, by summing downwards (terms underflow far from the mode)
    cdf, p = 0.0, pk
    for j in range(k, -1, -1):
        cdf += p
        if j:
            p *= j / mean
        if p < 1e-300 * max(cdf, 1e-300):
            break
    if u <= cdf:
        p = pk
        while k > 0:
            if u > cdf - p:
                return k
            cdf -= p
            p *= k / mean
            k -= 1
        return 0
    p = pk
    while True:
        k += 1
        p *= mean / k
        cdf += p
        if u <= cdf or p < 1e-300:
            return k


def _cholesky(cov: list, n: int) -> list:
    lower = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1):
            s = cov[i * n + j] - sum(lower[i][k] * lower[j][k] for k in range(j))
            if i == j:
                if not s > 0.0:
                    raise ModelSpecError("cov is not positive definite")
                lower[i][i] = math.sqrt(s)
            else:
                lower[i][j] = s / lower[j][j]
    return lower


def _chol_solve(lower: list, r: list) -> list:
    n = len(r)
    z = [0.0] * n
    for i in range(n):
        z[i] = (r[i] - sum(lower[i][k] * z[k] for k in range(i))) / lower[i][i]
    w = [0.0] * n
    for i in range(n - 1, -1, -1):
        w[i] = (z[i] - sum(lower[k][i] * w[k] for k in range(i + 1, n))) / lower[i][i]
    return w


# ------------------------------------------------------------------------------------------ builtin: binned Poisson
class _Card:
    """Expected counts of a card (fitted channels: signal and control regions; validation regions are left out)."""

    def __init__(self, doc: dict, params: tuple) -> None:
        self.names = [p.name for p in params]
        idx = {p.name: i for i, p in enumerate(params)}
        cons = {}
        for c in doc.get("constraints", []):
            cons[c.get("parameter")] = c
        self.channels = [ch for ch in doc.get("channels", []) if ch.get("role") != "validation-region"]
        if not self.channels:
            raise ModelSpecError("the binned-poisson builtin needs channels (spec form without channels: use another family)")
        self.offsets, n = {}, 0
        for ch in self.channels:
            self.offsets[ch["name"]] = n
            n += len(ch["observed"])
        self.nbins = n
        self.samples = []
        self.same_side: list = []       # parameters whose up and down factors do not lie on different sides of 1
        self.constraints = []           # (param index, form, width, aux index)
        seen_c = set()
        for s in doc.get("samples", []):
            if s.get("channel") not in self.offsets:
                continue
            ch = next(c for c in self.channels if c["name"] == s["channel"])
            if len(s["yields"]) != len(ch["observed"]):
                raise ModelSpecError(f"sample {s.get('name')!r}: yields and the channel's observed differ in length")
            mods: list[tuple[str, int, Any]] = []
            for m in s.get("modifiers", []):
                p = m.get("parameter")
                if p not in idx:
                    raise ModelSpecError(f"modifier parameter {p!r} is not in the parameter table")
                if m["type"] in ("poi", "free-normalization"):
                    mods.append(("scale", idx[p], None))
                    continue
                c = cons.get(p)
                if c is None:
                    raise ModelSpecError(f"constrained parameter {p!r} has no constraint")
                form = c.get("form")
                if form == "user-supplied":
                    raise ModelSpecError("a user-supplied constraint form needs a plugin or opaque implementation")
                w = c.get("width")
                if form == "gaussian":
                    if "hi" in m and "lo" in m:
                        hi, lo = float(m["hi"]), float(m["lo"])
                    elif w is not None and 0 < w < 1:
                        hi, lo = 1.0 + w, 1.0 - w
                    else:
                        raise ModelSpecError(f"{p!r}: a Gaussian constrained normalization needs hi/lo or a width in (0, 1)")
                    mods.append(("code4", idx[p], (hi, lo, code4_poly(hi, lo))))
                    if same_side(hi - 1.0, lo - 1.0) and p not in self.same_side:
                        self.same_side.append(p)
                elif form == "lognormal":
                    if w is None:
                        raise ModelSpecError(f"{p!r}: a log-normal constraint needs a width")
                    mods.append(("lognormal", idx[p], math.log1p(w)))
                else:
                    if w is None:
                        raise ModelSpecError(f"{p!r}: a Poisson constraint needs a width")
                    mods.append(("scale", idx[p], None))
                if p not in seen_c:
                    seen_c.add(p)
                    self.constraints.append((idx[p], form, w))
            self.samples.append((self.offsets[s["channel"]], [float(v) for v in s["yields"]], mods))
        self.observed = [float(v) for ch in self.channels for v in ch["observed"]]
        self.aux_nominal = [1.0 if form == "poisson" else 0.0 for _, form, _ in self.constraints]

    def expected(self, th: list) -> list:
        """Expected counts. A factor too large for a float (at a huge value that a fit step proposed) is +inf, which
        nll treats as outside the domain, so the step is rejected (as likelihood_limits._ShapeModel._factor)."""
        nu = [0.0] * self.nbins
        for off, ys, mods in self.samples:
            f = 1.0
            for kind, i, extra in mods:
                try:
                    if kind == "scale":
                        f *= th[i]
                    elif kind == "code4":
                        f *= code4_factor(th[i], *extra)
                    else:
                        f *= math.exp(extra * th[i])
                except OverflowError:
                    f = math.inf
                    break
            for k, y in enumerate(ys):
                nu[off + k] += f * y
        return nu

    @property
    def convex(self) -> bool:
        """-ln L has one minimum: every sample has at most one factor, a normalization, so that the expected counts are linear
        in the parameters, and n ln nu is then concave; the constraint terms are convex."""
        return all(len(mods) <= 1 and all(kind == "scale" for kind, _, _ in mods) for _, _, mods in self.samples)

    def slopes(self, th: list) -> tuple[list, dict, dict]:
        """(expected counts, {parameter index: their derivatives}, {index: their second derivatives in that parameter});
        OverflowError at a factor too large for a float."""
        nu = [0.0] * self.nbins
        rows: dict = {}
        second: dict = {}
        for off, ys, mods in self.samples:
            pairs = []
            for kind, i, extra in mods:
                t = th[i]
                if kind == "scale":
                    pairs.append((i, t, 1.0, 0.0))
                elif kind == "lognormal":
                    v = math.exp(extra * t)
                    pairs.append((i, v, extra * v, extra * extra * v))
                else:
                    hi, lo, poly = extra
                    v = code4_factor(t, hi, lo, poly)
                    if abs(t) >= 1.0:
                        w = math.log(hi) if t > 0 else -math.log(lo)
                        pairs.append((i, v, w * v, w * w * v))
                    else:
                        first = second_order = 0.0
                        for k in range(len(poly), 0, -1):                       # Horner
                            first = first * t + k * poly[k - 1]
                            if k > 1:
                                second_order = second_order * t + k * (k - 1) * poly[k - 1]
                        pairs.append((i, v, first, second_order))
            whole = math.prod([q[1] for q in pairs])
            end = off + len(ys)
            nu[off:end] = [a + whole * y for a, y in zip(nu[off:end], ys)]
            for a, (i, v, d, e) in enumerate(pairs):
                rest = whole / v if v != 0.0 else math.prod(q[1] for b, q in enumerate(pairs) if b != a)
                for part, table in ((d * rest, rows), (e * rest, second)):
                    if table is rows or part:
                        row = table.setdefault(i, [0.0] * self.nbins)
                        row[off:end] = [u + part * y for u, y in zip(row[off:end], ys)]
        return nu, rows, second

    def constraint_terms(self, th: list, aux: list) -> list:
        out = []
        for (i, form, w), a in zip(self.constraints, aux):
            if form == "poisson":
                tau = 1.0 / (w * w)
                f = th[i]
                if not f > 0.0:
                    out.append(math.inf)
                    continue
                out.append(tau * f - tau * a * math.log(f))   # Poisson(tau a | tau f), theta-free terms dropped
            else:
                out.append(0.5 * ((th[i] - a) * (th[i] - a)))       # not ** 2, which raises where the square leaves the range of a double
        return out


def _poisson_terms(counts: list, nu: list):
    """(-ln L terms without ln n!, magnitudes) per bin; None when outside the domain."""
    terms, mags = [], []
    for n, v in zip(counts, nu):
        if not math.isfinite(v) or v < 0.0 or (v == 0.0 and n > 0):
            return None
        if v == 0.0:
            terms.append(0.0)
            mags.append(0.0)
            continue
        nl = n * math.log(v) if n > 0 else 0.0
        terms.append(v - nl)
        mags.append(abs(nl) + v)
    return terms, mags


def _saturated_term(n: float, v: float) -> float:
    """v - n ln v minus its value at v = n, without the cancellation of the two large terms."""
    r = (v - n) / n
    return n * (r - math.log1p(r)) if r > -1.0 else math.inf


def _deviance_residual(n: float, v: float) -> tuple[float, float]:
    """r with r^2 / 2 = v - n ln v minus its value at v = n (the sign of v - n), and dr/dv, for v > 0."""
    x = (v - n) / n if n > 0.0 else math.inf
    if abs(x) < 1e-3:
        return math.sqrt(n) * x * (1.0 - x / 3.0 + 7.0 * x * x / 36.0), (1.0 - 2.0 * x / 3.0 + 7.0 * x * x / 12.0) / math.sqrt(n)
    r = math.copysign(math.sqrt(2.0 * (_saturated_term(n, v) if n > 0.0 else v)), x)
    return r, (1.0 - n / v) / r


def _builtin_binned_poisson(doc: dict, params: tuple, blocks: dict) -> Binding:
    card = _Card(doc, params)
    flat = {"observed": list(card.observed), "aux": list(card.aux_nominal)}
    flat.update(blocks)
    shapes = {"observed": [card.nbins], "aux": [len(card.constraints)]}
    if len(flat["observed"]) != card.nbins or len(flat["aux"]) != len(card.constraints):
        raise ModelSpecError("data blocks observed and aux do not match the card's bins and constraints")

    def parts(th, b):
        nu = card.expected(th)
        pt = _poisson_terms(b["observed"], nu)
        if pt is None:
            return None
        cons = card.constraint_terms(th, b["aux"])
        return pt, cons

    def nll(th, b):
        r = parts(th, b)
        if r is None or not all(math.isfinite(c) for c in r[1]):
            return math.inf
        return math.fsum(r[0][0]) + math.fsum(r[1])

    def relative(th, b, nu=None):
        """nll minus constant(b): the counts and the Poisson constraints relative to their saturated values. nu: the expected counts at
        th where they are known."""
        nu = card.expected(th) if nu is None else nu
        terms = []
        for n, v in zip(b["observed"], nu):
            if not 0.0 <= v < math.inf or (v == 0.0 and n > 0):
                return math.inf
            terms.append(_saturated_term(n, v) if n > 0 else v)
        for (i, form, w), a in zip(card.constraints, b["aux"]):
            if form != "poisson":
                terms.append(0.5 * ((th[i] - a) * (th[i] - a)))
            elif not th[i] > 0.0:
                return math.inf
            else:
                terms.append(_saturated_term(a, th[i]) / (w * w) if a > 0 else th[i] / (w * w))
        return math.fsum(terms) if all(map(math.isfinite, terms)) else math.inf

    def expansion(th, b):
        try:
            nu, rows, second = card.slopes(th)
        except OverflowError:
            return math.inf, None, None
        fx = relative(th, b, nu)
        if not math.isfinite(fx):
            return math.inf, None, None
        on = [(k, *_deviance_residual(n, v)) for k, (n, v) in enumerate(zip(b["observed"], nu)) if v > 0.0]
        none = [0.0] * len(on)
        columns = [none if (row := rows.get(i)) is None else [row[k] * d for k, _, d in on] for i in range(len(th))]
        out, res = [list(line) for line in zip(*columns)], [r for _, r, _ in on]
        for (i, form, w), a in zip(card.constraints, b["aux"]):
            r, d = (th[i] - a, 1.0) if form != "poisson" else _deviance_residual(a / (w * w), th[i] / (w * w))
            out.append([(d if form != "poisson" else d / (w * w)) if j == i else 0.0 for j in range(len(th))])
            res.append(r)
        for i, row in second.items():       # where nu turns back in a parameter, A vanishes and this term is the curvature
            v = math.fsum([d * (1.0 - n / m) for d, n, m in zip(row, b["observed"], nu) if m > 0.0])
            if v > 0.0:
                out.append([math.sqrt(v) if j == i else 0.0 for j in range(len(th))])
                res.append(0.0)
        return (fx, out, res) if all([all(map(math.isfinite, r)) for r in out]) else (math.inf, None, None)

    def constant(b):
        return math.fsum([n - n * math.log(n) for n in b["observed"] if n > 0] + [
            (a - a * math.log(a)) / (w * w) for (_, form, w), a in zip(card.constraints, b["aux"]) if form == "poisson" and a > 0])

    def magnitude(th, b):
        r = parts(th, b)
        if r is None:
            return math.inf
        return math.fsum(r[0][1]) + math.fsum(abs(c) for c in r[1])

    def conditional(th, aux):
        """Nuisances at their conditional best fit on the observed data, within their bounds, POIs and fixed parameters held."""
        from core.stats.fit_diagnostics import resolved_fit
        from core.stats.toy_ensemble import EnsembleError
        free = [i for i, p in enumerate(params) if p.role == "nuisance"]
        if not free:
            return list(th)

        def f(x):
            z = list(th)
            for a, i in enumerate(free):
                z[i] = x[a]
            if not all(params[i].inside(z[i]) for i in free):
                return math.inf
            return relative(z, {"observed": flat["observed"], "aux": aux})
        box = [(params[i].lower, params[i].upper) for i in free]
        start = [min(max(th[i], -math.inf if low is None else low), math.inf if up is None else up) for i, (low, up) in zip(free, box)]
        r = resolved_fit(f, start, [low for low, _ in box], [up for _, up in box])
        if not r.ok:
            raise EnsembleError(f"binned-poisson: conditional nuisances: the fit within the bounds did not converge "
                                f"({', '.join(r.reasons)}): no toy is generated")
        best = r.x
        z = list(th)
        for a, i in enumerate(free):
            z[i] = best[a]
        return z

    def generator(kind, th, aux_obs):
        aux0 = list(flat["aux"]) if aux_obs is None else list(aux_obs)
        th_gen = conditional(th, aux0) if kind.startswith("conditional") else list(th)

        def generate(rng, index):
            t = list(th_gen)
            if kind == "unconditional-prior":
                for i, form, w in card.constraints:
                    a = aux0[[c[0] for c in card.constraints].index(i)]
                    if form == "poisson":
                        tau = 1.0 / (w * w)
                        t[i] = rng.gammavariate(tau * a, 1.0 / tau) if tau * a > 0 else 0.0
                    else:
                        t[i] = a + rng.gauss(0.0, 1.0)
            main = [poisson_draw(rng, max(v, 0.0)) for v in card.expected(t)]
            if kind == "conditional-fluctuated-aux":
                aux = []
                for i, form, w in card.constraints:
                    if form == "poisson":
                        tau = 1.0 / (w * w)
                        aux.append(poisson_draw(rng, tau * t[i]) / tau)
                    else:
                        aux.append(t[i] + rng.gauss(0.0, 1.0))
            else:
                aux = list(aux0)
            return Toy(main, tuple(aux), tuple(t))
        return generate

    return Binding(nll, flat, shapes, magnitude, generator, None, ENSEMBLE_KINDS, "python-random", AUX,
                   {"family": "binned-poisson"}, aux_names=tuple(params[i].name for i, _, _ in card.constraints),
                   relative=relative, constant=constant, expansion=expansion, same_side=tuple(card.same_side))


def _bb_bin(n: float, p: list, m: list) -> tuple[float, float]:
    """(-ln L of one bin with every template's true MC count profiled, magnitude). nu = sum_j p_j A_j with A_j the
    true count of template j, observed as m_j > 0; stationarity gives A_j = m_j / (1 + p_j t), t = 1 - n / nu, and t
    solves h(t) = (1 - t) sum_j p_j m_j / (1 + p_j t) - n = 0 on (-1 / max p, 1)."""
    act = [(pj, mj) for pj, mj in zip(p, m) if pj > 0.0]
    pas = [mj for pj, mj in zip(p, m) if pj <= 0.0]
    if not act:
        return (math.inf, math.inf) if n > 0 else (math.fsum(mj - (mj * math.log(mj)) for mj in pas), 0.0)
    if n == 0:
        t = 1.0
    else:
        lo = -1.0 / max(pj for pj, _ in act)
        hi = 1.0

        def h(t):
            return (1.0 - t) * math.fsum(pj * mj / (1.0 + pj * t) for pj, mj in act) - n
        a, b = lo, hi        # h -> +inf at lo, h(1) = -n < 0
        for _ in range(200):
            mid = 0.5 * (a + b)
            if mid <= lo or mid >= hi:
                break
            if h(mid) > 0:
                a = mid
            else:
                b = mid
            if b - a <= 1e-15 * max(1.0, abs(mid)):
                break
        t = 0.5 * (a + b)
    big_a = [mj / (1.0 + pj * t) for pj, mj in act]
    nu = math.fsum(pj * aj for (pj, _), aj in zip(act, big_a))
    terms = [nu - (n * math.log(nu) if n > 0 else 0.0)]
    mags = [abs(n * math.log(nu)) + nu if n > 0 else nu]
    for (_, mj), aj in zip(act, big_a):
        terms.append(aj - mj * math.log(aj))
        mags.append(aj + abs(mj * math.log(aj)))
    for mj in pas:
        terms.append(mj - mj * math.log(mj))
        mags.append(mj + abs(mj * math.log(mj)))
    return math.fsum(terms), math.fsum(mags)


def _builtin_binned_poisson_bb(doc: dict, params: tuple, blocks: dict) -> Binding:
    """Barlow-Beeston (full, every template's true MC count profiled per bin) on a card whose samples carry their raw
    MC counts in the data block mc_counts (samples of the fitted channels in card order, bins in channel order). The
    expected count of sample j in bin i is f_j(theta) * yields_ji / m_ji * A_ji, so yields_ji / m_ji is the weight of
    one MC event; every m_ji must be positive. Only poi and free-normalization modifiers are supported."""
    card = _Card(doc, params)
    for _, _, mods in card.samples:
        if any(k != "scale" for k, _, _ in mods) or card.constraints:
            raise ModelSpecError("binned-poisson-bb supports poi and free-normalization modifiers only")
    nmc = sum(len(ys) for _, ys, _ in card.samples)
    flat = {"observed": list(card.observed)}
    flat.update(blocks)
    if "mc_counts" not in flat or len(flat["mc_counts"]) != nmc:
        raise ModelSpecError(f"binned-poisson-bb needs the data block mc_counts with {nmc} values")
    if any(not v > 0 for v in flat["mc_counts"]):
        raise ModelSpecError("binned-poisson-bb needs every MC count positive (bins without MC are not supported)")
    shapes = {"observed": [card.nbins], "mc_counts": [nmc]}

    def per_bin(th, b):
        cols = [[] for _ in range(card.nbins)]
        pos = 0
        for off, ys, mods in card.samples:
            f = 1.0
            for _, i, _ in mods:
                f *= th[i]
            if f < 0.0:
                return None
            for k, y in enumerate(ys):
                m = b["mc_counts"][pos + k]
                cols[off + k].append((f * y / m, m))
            pos += len(ys)
        return [_bb_bin(n, [c[0] for c in col], [c[1] for c in col]) for n, col in zip(b["observed"], cols)]

    def nll(th, b):
        r = per_bin(th, b)
        return math.inf if r is None else math.fsum(v for v, _ in r)

    def magnitude(th, b):
        r = per_bin(th, b)
        return math.inf if r is None else math.fsum(mg for _, mg in r)

    return Binding(nll, flat, shapes, magnitude, None, None, (), "python-random", None, {"family": "binned-poisson-bb"})


# ------------------------------------------------------------------------------------------ builtin: Gaussian chi2
def chi2_prediction(family: str, th: list, x: list) -> list:
    if family == "constant":
        return [th[0]] * len(x)
    if family == "line":
        return [th[0] + th[1] * v for v in x]
    if family == "broken-power-law":
        log_a, g1, g2, log_xb = th
        out = []
        for v in x:
            if not v > 0:
                raise ModelSpecError("a power law needs positive abscissae")
            u = math.log(v) - log_xb
            out.append(math.exp(log_a - (g1 if u < 0 else g2) * u))
        return out
    raise ModelSpecError(f"unknown gaussian-chi2 family {family!r}; builtin families: {sorted(CHI2_FAMILIES)}")


def _builtin_gaussian_chi2(doc: dict, params: tuple, family: str, blocks: dict) -> Binding:
    if family not in CHI2_FAMILIES:
        raise ModelSpecError(f"unknown gaussian-chi2 family {family!r}; builtin families: {sorted(CHI2_FAMILIES)}")
    if len(params) != len(CHI2_FAMILIES[family]):
        raise ModelSpecError(f"gaussian-chi2/{family} has {len(CHI2_FAMILIES[family])} parameters")
    flat = dict(blocks)
    for k in ("x", "y", "cov"):
        if k not in flat:
            raise ModelSpecError(f"gaussian-chi2 needs the data block {k}")
    n = len(flat["y"])
    if len(flat["x"]) != n or len(flat["cov"]) != n * n:
        raise ModelSpecError("gaussian-chi2: x and y need n values and cov n x n")
    shapes = {"x": [n], "y": [n], "cov": [n, n]}
    cache: dict = {}

    def chol(b):
        key = tuple(b["cov"])
        if key not in cache:
            cache.clear()
            cache[key] = _cholesky(list(b["cov"]), n)
        return cache[key]

    def parts(th, b):
        pred = chi2_prediction(family, th, b["x"])
        r = [yv - pv for yv, pv in zip(b["y"], pred)]
        w = _chol_solve(chol(b), r)
        return [0.5 * ri * wi for ri, wi in zip(r, w)]

    def nll(th, b):
        return math.fsum(parts(th, b))

    def magnitude(th, b):
        return math.fsum(abs(v) for v in parts(th, b))

    def generator(kind, th, aux_obs):
        lower = chol(flat)
        pred = chi2_prediction(family, th, flat["x"])

        def generate(rng, index):
            z = [rng.gauss(0.0, 1.0) for _ in range(n)]
            y = [pv + math.fsum(lower[i][k] * z[k] for k in range(i + 1)) for i, pv in enumerate(pred)]
            return Toy({"y": y}, (), tuple(th))
        return generate

    return Binding(nll, flat, shapes, magnitude, generator, None, ("plug-in",), "python-random", None,
                   {"family": f"gaussian-chi2/{family}"}, CHI2_FAMILIES[family])


# -------------------------------------------------------------------------------------------------- binding
def _load_plugin(ref: str, base_dir) -> Callable:
    path_text, sep, fn_name = ref.rpartition(":")
    if not sep or not path_text or not fn_name:
        raise ModelSpecError("a plugin reference is 'path:function'")
    path = Path(path_text)
    if not path.is_absolute() and base_dir is not None:
        path = Path(base_dir) / path
    if not path.is_file():
        raise ModelSpecError(f"plugin file {path} not found")
    from core.provider.extensions import UserCodeError, exec_user_module  # the extension registry's loader (R8)
    try:
        mod = exec_user_module(path, "model_spec_plugin")
    except UserCodeError as exc:
        raise ModelSpecError(f"the plugin {path} failed to load: {exc}") from exc
    fn = getattr(mod, fn_name, None)
    if not callable(fn):
        raise ModelSpecError(f"the plugin {path} has no function {fn_name!r}")
    return fn


def from_document(doc: dict, *, allow_plugin: bool = False, base_dir=None, dataset=None) -> ModelSpec:
    """Bind a validated model-spec document (card form or spec form). dataset overrides or supplies data blocks;
    a declared nll.data_sha256 must match the bound blocks. The auxiliary values aux are given by name, {parameter:
    value}, or as a list when its order is not ambiguous (_check_aux_list)."""
    if not isinstance(doc, dict):
        raise ModelSpecError("a model-spec document is a JSON object")
    if "schema" in doc and doc["schema"] != SCHEMA:
        raise ModelSpecError(f"schema must be {SCHEMA!r}")
    nll_block = doc.get("nll")
    if nll_block is None:
        if "schema" in doc:
            raise ModelSpecError("a spec-form document needs nll")
        nll_block = {"family": "binned-poisson", "implementation": {"kind": "builtin", "ref": "binned-poisson"},
                     "constants": "theta-free-dropped"}
    if not isinstance(nll_block, dict) or not isinstance(nll_block.get("implementation"), dict):
        raise ModelSpecError("nll needs an implementation {kind, ref}")
    impl = nll_block["implementation"]
    kind, ref = impl.get("kind"), impl.get("ref")
    if kind not in IMPLEMENTATION_KINDS or not isinstance(ref, str) or not ref:
        raise ModelSpecError(f"nll.implementation.kind must be one of {IMPLEMENTATION_KINDS} with a ref")
    if nll_block.get("precision", "float64") != "float64":
        raise ModelSpecError("nll.precision must be float64")
    by_name = isinstance((dataset or {}).get(AUX), Mapping)
    if by_name:       # bound once without them to learn the order
        given = cast(Mapping, dataset)
        rest = {k: v for k, v in given.items() if k != AUX}
        unpinned = dict(doc, nll={k: v for k, v in nll_block.items() if k != "data_sha256"})
        order = from_document(unpinned, allow_plugin=allow_plugin, base_dir=base_dir, dataset=rest).aux_names
        dataset = {**rest, AUX: _aux_by_name(given[AUX], order)}
    blocks, _ = normalize_blocks(dataset or {})
    params = parameters_from(doc["parameters"]) if "parameters" in doc else (
        _card_parameters(doc) if "channels" in doc else None)
    if kind == "builtin":
        if params is None:
            raise ModelSpecError("a builtin model needs parameters")
        family = nll_block.get("family")
        own = ref.split("/", 1)[0]
        if family is not None and family != own:
            raise ModelSpecError(f"nll.family {family!r} does not match the builtin {ref!r} (family {own!r})")
        if ref == "binned-poisson":
            binding = _builtin_binned_poisson(doc, params, blocks)
        elif ref == "binned-poisson-bb":
            binding = _builtin_binned_poisson_bb(doc, params, blocks)
        elif ref.startswith("gaussian-chi2/"):
            binding = _builtin_gaussian_chi2(doc, params, ref.split("/", 1)[1], blocks)
        else:
            raise ModelSpecError(f"unknown builtin {ref!r}: binned-poisson, binned-poisson-bb, gaussian-chi2/<family>")
    elif kind == "adapter":
        factory = _ADAPTERS.get(ref)
        if factory is None:
            raise ModelSpecError(f"adapter {ref!r} is not registered: import its adapter module first "
                                 f"(registered: {list(registered_adapters())})")
        binding, adapter_params = factory(doc, blocks=blocks, allow_plugin=allow_plugin, base_dir=base_dir)
        params = params or adapter_params
        if params is None:
            raise ModelSpecError(f"adapter {ref!r} needs a parameter table")
    elif kind == "plugin":
        if not allow_plugin:
            raise ModelSpecError("a plugin NLL runs your Python file with your permissions: pass allow_plugin "
                                 "(--allow-plugin) to run it")
        if params is None:
            raise ModelSpecError("a plugin model needs parameters")
        fn = _load_plugin(ref, base_dir)
        binding = Binding(lambda th, b: fn(th, b), blocks, normalize_blocks(dataset or {})[1])
    else:
        raise ModelSpecError("an opaque model is a callable: use from_callable()")
    if AUX in blocks and binding.aux_names is not None and not by_name:
        _check_aux_list(doc, blocks[AUX], binding.aux_names)
    binding = _declared_generator(doc.get("generator"), _match_parameters(binding, params))
    want = nll_block.get("data_sha256")
    if want is not None and binding.blocks and data_sha256(binding.blocks, binding.shapes) != want:
        raise ModelSpecError("nll.data_sha256 does not match the data blocks the model is bound to")
    return ModelSpec(doc, params, binding, opaque=doc.get("mode") == "opaque")


def _match_parameters(binding: Binding, params: tuple) -> Binding:
    """The binding for theta in the order of params. When the implementation names its parameters (Binding.names) and
    the table lists the same names in another order, every value goes to the parameter of its name, in the NLL, its
    magnitude and gradient, and the toys. A table with other names is read by position, in the implementation's
    documented order: such names cannot be matched."""
    names = [p.name for p in params]
    own = list(binding.names or names)
    if own == names or sorted(own) != sorted(names):
        return binding
    to_own, from_own = [names.index(n) for n in own], [own.index(n) for n in names]

    def reordered(fn):
        return None if fn is None else lambda th, b: fn([th[i] for i in to_own], b)

    own_gradient, own_generator = binding.gradient, binding.generator

    def gradient(th, b):
        g = own_gradient([th[i] for i in to_own], b)
        return [g[i] for i in from_own]

    def generator(kind, th, aux_obs):
        own_generate = own_generator(kind, [th[i] for i in to_own], aux_obs)

        def generate(rng, index):
            toy = own_generate(rng, index)
            return Toy(toy.main, toy.aux, tuple(toy.theta_gen[i] for i in from_own))
        return generate

    return replace(binding, nll=reordered(binding.nll), magnitude=reordered(binding.magnitude),
                   gradient=None if own_gradient is None else gradient,
                   generator=None if own_generator is None else generator, names=tuple(names))


def _declared_generator(gen, binding: Binding) -> Binding:
    """Apply the document's generator block (D8): provides false removes the generator; kinds narrows the kinds to
    the declared ones, and a declared kind the implementation cannot generate is refused."""
    if gen is None:
        return binding
    if not isinstance(gen, dict):
        raise ModelSpecError("generator must be an object")
    if gen.get("provides") is False:
        binding.generator, binding.kinds = None, ()
        return binding
    kinds = gen.get("kinds")
    if kinds is not None:
        missing = [k for k in kinds if binding.generator is None or k not in binding.kinds]
        if missing:
            raise ModelSpecError(f"generator.kinds declares {missing}, which this implementation does not generate "
                                 f"(it generates {list(binding.kinds) if binding.generator else []})")
        binding.kinds = tuple(k for k in binding.kinds if k in kinds)
    return binding


def from_callable(nll: Callable, parameters, *, generator=None, kinds=(), properties=None, constants=None,
                  dataset=None) -> ModelSpec:
    """An opaque model: nll(theta_list) -> -ln L over the parameter table (list of dicts as in the document).
    Optional generator(kind, theta_list, aux_obs) -> generate(rng, index) with the kinds it supports."""
    if not callable(nll):
        raise ModelSpecError("nll must be callable")
    params = parameters_from(parameters)
    blocks, shapes = normalize_blocks(dataset or {})
    doc: dict = {"schema": SCHEMA, "mode": "opaque", "parameters": list(parameters),
                 "nll": {"family": "user-supplied", "implementation": {"kind": "opaque", "ref": getattr(nll, "__name__", "callable")}},
                 "generator": {"provides": generator is not None}}
    if constants is not None:
        doc["nll"]["constants"] = constants
    if properties:
        doc["properties"] = dict(properties)
    # keywords: positionally the kinds would land in Binding.gradient (fixed in FIX-R1B-R2-APPLICABILITY: an opaque
    # model with a generator had no kinds and a non-callable gradient)
    binding = Binding(lambda th, b: nll(th), blocks, shapes, generator=generator, kinds=tuple(kinds))
    return ModelSpec(doc, params, binding, opaque=True)


# ------------------------------------------------------------------------------------- check (applicability)
ENTRY = "core/stats/model_spec.py"   # the key of check's declaration in the applicability table
LABEL = "[General method]"


def check_document(doc: dict, *, dataset=None, allow_plugin: bool = False, base_dir=None, options=None) -> dict:
    """Bind a model-spec document and evaluate the applicability conditions of the operation check (module docstring).
    A reject raises ModelSpecError; the result holds the bound model's summary and "assumption_ledger" (the conditions,
    then ledger_items()). options: the parsed --applicability options (core.stats.applicability.read_options)."""
    from core.stats import applicability
    ctx = applicability.Context(applicability.load(ENTRY, "check"), options, error=ModelSpecError)
    if not isinstance(doc, dict):
        raise ModelSpecError("a model-spec document is a JSON object")
    nll_block = doc.get("nll") if isinstance(doc.get("nll"), dict) else None
    want = nll_block.get("data_sha256") if nll_block is not None else None
    # bind without the declared hash, so that the comparison is the condition data-hash-matches (same verdict as
    # from_document's own comparison: a mismatch is rejected)
    unpinned = doc if want is None else dict(doc, nll={k: v for k, v in cast(dict, nll_block).items()
                                                       if k != "data_sha256"})
    model = from_document(unpinned, allow_plugin=allow_plugin, base_dir=base_dir, dataset=dataset)
    model.doc = doc
    have = model.data_sha256() if model.blocks else None
    ctx.check("data-hash-declared", want is not None, evidence={"declared": want, "bound": have})
    if want is not None:
        ctx.check("data-hash-matches", None if have is None else have == want,
                  evidence={"declared": want, "bound": have},
                  message="nll.data_sha256 does not match the data blocks the model is bound to")
    init = model.init()
    try:
        value, error = model.nll(init), None
    except ModelEvaluationError as exc:
        value, error = None, str(exc)
    finite = value is not None and math.isfinite(value)
    ctx.check("nll-finite-at-init", finite, evidence={"nll": value if finite else None, "error": error},
              message=f"-ln L at the init column is {'not finite' if error is None else error}: the parameter table "
                      "and the data contradict (an init outside the model's domain, a zero expectation with events)")
    impl = (nll_block or {}).get("implementation") or {"kind": "builtin", "ref": "binned-poisson"}
    out = {"label": LABEL, "status": "ok", "operation": "check", "schema": doc.get("schema", SCHEMA),
           "form": "spec" if "schema" in doc else "card", "opaque": model.opaque,
           "implementation": {"kind": impl.get("kind"), "ref": impl.get("ref")},
           "parameters": [{"name": p.name, "role": p.role, "init": p.init, "lower": p.lower, "upper": p.upper}
                          for p in model.parameters],
           "nll_at_init": value, "magnitude_at_init": model.magnitude(init) if finite else None,
           "data_sha256": have, "generator": {"kinds": list(model.generator_kinds), "rng": model.rng}}
    out = ctx.finish(out)
    out["assumption_ledger"] += [i for i in model.ledger_items() if i not in out["assumption_ledger"]]
    return out


def build_parser():
    import argparse
    from core.stats import applicability
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0],
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("check", help="bind a model-spec document, evaluate -ln L at the init column, ledger")
    p.add_argument("--model", required=True, help="model-spec document (JSON)")
    p.add_argument("--dataset", help="JSON object of data blocks overriding the model's")
    p.add_argument("--allow-plugin", action="store_true", help="run a plugin NLL (your Python file)")
    applicability.add_argument(p)
    return parser


def _read_json(path, what: str):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except OSError as exc:
        raise ModelSpecError(f"cannot read the {what} file: {exc}") from exc
    except ValueError as exc:
        raise ModelSpecError(f"the {what} file is not JSON: {exc}") from exc


def main(argv=None) -> int:
    from core import trace
    from core.stats import applicability
    from core.stats import model_adapters  # noqa: F401  (registers the core adapters)
    from core.status import exit_code
    args = build_parser().parse_args(argv)
    try:
        options = applicability.read_options(args.applicability, ModelSpecError)
        doc = _read_json(args.model, "model")
        blocks = _read_json(args.dataset, "dataset") if args.dataset else None
        if blocks is not None and not isinstance(blocks, dict):
            raise ModelSpecError("--dataset must be a JSON object of data blocks")
        result = check_document(doc, dataset=blocks, allow_plugin=args.allow_plugin,
                                base_dir=Path(args.model).resolve().parent, options=options)
    except applicability.DeclarationMissing as exc:
        print(json.dumps({"label": LABEL, "status": "incomplete", "error": str(exc)}, indent=2))
        return 3
    except (ModelSpecError, ModelEvaluationError) as exc:
        print(json.dumps({"label": LABEL, "status": "rejected", "error": str(exc)}, indent=2))
        return 2
    print(json.dumps({**result, "trace": trace.provenance()}, indent=2,
                     default=lambda x: None if isinstance(x, float) and not math.isfinite(x) else str(x)))
    return exit_code(result["status"])


if __name__ == "__main__":
    import sys
    from core.stats import model_spec as _ms   # the package module: the adapters register into its registry
    sys.exit(_ms.main())
