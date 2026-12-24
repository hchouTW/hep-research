"""The quadratic (EFT-like) signal parametrization shared by eft_scan.py and syst_templates.py morph --method quadratic,
and its model-spec/1 adapter "eft-quadratic" (hep-statistics DOM-11; MOD-2 morphing). Standard library only.

Form (the input of skills/hep-statistics/scripts/eft_scan.py and the "eft_scan_input" that syst_templates.py morph
--method quadratic prints): {"b": [nbins], "I": [[nbins] per coefficient], "Q": [[[nbins] per coefficient] per
coefficient]}, one or two coefficients c, and
    nu_i(c) = b_i + sum_k c_k I_ki + sum_k sum_l c_k c_l Q_kli.
The quadratic sum runs over every ordered pair (k, l), so the coefficient of c_k c_l (k != l) is Q_kl + Q_lk. A cross
term B_kl that a source counts once (hep-theory's eft_truncation.py: B_ij multiplies C_i C_j once, i <= j) enters as
Q_kl = Q_lk = B_kl / 2; putting B_kl into both Q_kl and Q_lk counts it twice.

Functions (Python API; nothing here is a CLI):
  validate(model)               (number of coefficients, number of bins); ValueError on a malformed form
  expected(model, c)            nu(c) per bin
  nll(model, c, observed)       -ln L = sum_i (nu_i - n_i ln nu_i), ln n! dropped; +inf when any nu_i <= 0 (also in an
                                empty bin: eft_scan.py's domain rule, stricter than model_spec's nu = 0 with n = 0)
  magnitude(model, c, observed) sum_i |n_i ln nu_i| + nu_i, the M of the R1 tolerance 1e-8 + 1e-12 M
  from_morphing_basis(coef, dim) the form from the per-bin monomial coefficients of syst_templates.quadratic_basis
                                (monomials 1, c, c^2 or 1, c1, c2, c1^2, c1 c2, c2^2)
  from_truncation_bins(docs, names) the form from one eft_truncation.py input per bin (x_sm, linear, quadratic,
                                lambda_tev): b = x_sm, I_k = A_k / Lambda^2, Q_kk = B_kk / Lambda^4, Q_kl = Q_lk =
                                B_kl / (2 Lambda^4), so c is the Wilson coefficient C itself
  model_spec_document(model, names, bounds) the model-spec/1 document that binds the form through this adapter

Adapter "eft-quadratic" (registered when this module is imported; core/stats/model_adapters.py imports it): nll.family
binned-poisson, the form in metadata.provenance.eft_quadratic, the data block "observed" (the counts n), one parameter
per coefficient (role poi). The NLL is nll() above. Generator: plug-in (there are no nuisance parameters, so the toys
are Poisson draws at nu(theta)), python-random, model_spec.poisson_draw.
"""
from __future__ import annotations

import math

from core.stats.model_spec import Binding, ModelSpecError, Toy, parameters_from, poisson_draw, register_adapter

ADAPTER_ID = "eft-quadratic"
PROVENANCE_KEY = "eft_quadratic"


def _finite(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _row(v, n: int | None, what: str) -> list:
    if not isinstance(v, list) or not v or (n is not None and len(v) != n) or not all(_finite(x) for x in v):
        raise ValueError(f"{what} must be a list of {n if n is not None else 'one or more'} finite numbers")
    return [float(x) for x in v]


def validate(model) -> tuple[int, int]:
    """(number of coefficients, number of bins) of a well-formed form; ValueError otherwise."""
    if not isinstance(model, dict):
        raise ValueError("the quadratic form is an object with b, I and Q")
    b = _row(model.get("b"), None, "b")
    nb = len(b)
    lin = model.get("I")
    if not isinstance(lin, list) or len(lin) not in (1, 2):
        raise ValueError("I holds one row of bins per coefficient (one or two coefficients)")
    k = len(lin)
    for a, r in enumerate(lin):
        _row(r, nb, f"I[{a}]")
    quad = model.get("Q")
    if not isinstance(quad, list) or len(quad) != k or not all(isinstance(r, list) and len(r) == k for r in quad):
        raise ValueError(f"Q is {k} x {k} rows of bins (one per ordered pair of coefficients)")
    for a in range(k):
        for c in range(k):
            _row(quad[a][c], nb, f"Q[{a}][{c}]")
    return k, nb


def expected(model: dict, c) -> list:
    b, lin, quad = model["b"], model["I"], model["Q"]
    k = len(lin)
    out = []
    for i in range(len(b)):
        v = float(b[i]) + math.fsum(c[a] * lin[a][i] for a in range(k))
        v += math.fsum(c[a] * c[d] * quad[a][d][i] for a in range(k) for d in range(k))
        out.append(v)
    return out


def _terms(model: dict, c, observed):
    nu = expected(model, c)
    if any(not (math.isfinite(v) and v > 0.0) for v in nu):
        return None
    vals, mags = [], []
    for n, v in zip(observed, nu):
        nl = n * math.log(v) if n > 0 else 0.0
        vals.append(v - nl)
        mags.append(abs(nl) + v)
    return vals, mags


def nll(model: dict, c, observed) -> float:
    t = _terms(model, c, observed)
    return math.inf if t is None else math.fsum(t[0])


def magnitude(model: dict, c, observed) -> float:
    t = _terms(model, c, observed)
    return math.inf if t is None else math.fsum(t[1])


def from_morphing_basis(coef: list, dim: int) -> dict:
    """The form from per-bin monomial coefficients (rows 1, c, c^2 or 1, c1, c2, c1^2, c1 c2, c2^2): the c1 c2 row is
    split evenly over Q_12 and Q_21."""
    if dim == 1:
        return {"b": coef[0], "I": [coef[1]], "Q": [[coef[2]]]}
    half = [v / 2.0 for v in coef[4]]
    return {"b": coef[0], "I": [coef[1], coef[2]], "Q": [[coef[3], half], [half, coef[5]]]}


TRUNCATION_REQUIRED = ("basis", "normalization", "input_scheme", "lambda_tev", "operators", "x_sm", "linear")


def _check_truncation_input(d, j: int) -> None:
    """Refuse what hep-theory eft_truncation.py evaluate() refuses (same rules, bin j named)."""
    if not isinstance(d, dict):
        raise ValueError(f"bin {j}: an eft_truncation.py input object")
    missing = [x for x in TRUNCATION_REQUIRED if x not in d]
    if missing:
        raise ValueError(f"bin {j}: missing convention or input fields: {missing}")
    for x in ("basis", "normalization", "input_scheme"):
        if not isinstance(d[x], str) or not d[x].strip():
            raise ValueError(f"bin {j}: {x} must be a non-empty string (a convention travels with the prediction)")
    ops = d["operators"]
    if (not isinstance(ops, list) or not ops
            or not all(isinstance(o, str) and o.strip() and "*" not in o for o in ops)):
        raise ValueError(f"bin {j}: operators must be a non-empty list of operator names (strings without '*')")
    if len(set(ops)) != len(ops):
        raise ValueError(f"bin {j}: operators lists a name twice: {ops}")
    if not _finite(d["lambda_tev"]) or d["lambda_tev"] <= 0:
        raise ValueError(f"bin {j}: lambda_tev must be a positive number")
    if not _finite(d["x_sm"]):
        raise ValueError(f"bin {j}: x_sm must be a finite number")
    if not isinstance(d["linear"], dict):
        raise ValueError(f"bin {j}: linear must be an object {{operator: A_i}}")
    for x, v in d["linear"].items():
        if x not in ops:
            raise ValueError(f"bin {j}: linear coefficient {x!r} is not in the declared operator list")
        if not _finite(v):
            raise ValueError(f"bin {j}: linear[{x}] must be a finite number")
    quadratic = d.get("quadratic", {})
    if not isinstance(quadratic, dict):
        raise ValueError(f"bin {j}: quadratic must be an object {{'i*j': B_ij}}")
    seen: dict = {}
    for key, v in quadratic.items():
        parts = key.split("*")
        if len(parts) != 2:
            raise ValueError(f"bin {j}: quadratic key {key!r} does not split into exactly two operators 'i*j'")
        if any(x not in ops for x in parts):
            raise ValueError(f"bin {j}: quadratic key {key!r} names an operator outside the declared list")
        pair = (min(parts), max(parts))
        if pair in seen:
            raise ValueError(f"bin {j}: the pair {pair[0]}, {pair[1]} is spelled twice ({seen[pair]!r}, {key!r})")
        if not _finite(v):
            raise ValueError(f"bin {j}: quadratic[{key}] must be a finite number")
        seen[pair] = key
    off = sorted(seen[q] for q in seen if q[0] != q[1])
    conv = d.get("cross_term_convention")
    if off and (not isinstance(conv, str) or not conv.strip()):
        raise ValueError(f"bin {j}: off-diagonal quadratic terms {off} need a cross_term_convention string")
    if "quadratic_flag_fraction" in d and (not _finite(d["quadratic_flag_fraction"])
                                           or d["quadratic_flag_fraction"] < 0):
        raise ValueError(f"bin {j}: quadratic_flag_fraction must be a number >= 0")
    if not isinstance(d.get("points", []), list) or not all(isinstance(x, dict) for x in d.get("points", [])):
        raise ValueError(f"bin {j}: points must be a list of objects {{operator: C_i}}")


def from_truncation_bins(docs: list, names: list) -> dict:
    """The form from one eft_truncation.py input per bin, for the coefficients names (one or two operators of every
    bin's operator list). Each bin's lambda_tev rescales: I_k = A_k / Lambda^2, Q_kk = B_kk / Lambda^4 and a cross term
    B_kl (key "k*l" or "l*k", counted once) gives Q_kl = Q_lk = B_kl / (2 Lambda^4). An input eft_truncation.py
    refuses is refused here too."""
    if not isinstance(names, list) or len(names) not in (1, 2) or len(set(names)) != len(names):
        raise ValueError("names lists one or two distinct operators")
    if not isinstance(docs, list) or not docs:
        raise ValueError("docs is a list of eft_truncation.py inputs, one per bin")
    k = len(names)
    b: list[float] = []
    lin: list[list[float]] = [[] for _ in range(k)]
    quad: list[list[list[float]]] = [[[] for _ in range(k)] for _ in range(k)]
    for j, d in enumerate(docs):
        _check_truncation_input(d, j)
        if any(nm not in d["operators"] for nm in names):
            raise ValueError(f"bin {j}: operators must list {names}")
        lam = float(d["lambda_tev"])
        linear, quadratic = d["linear"], d.get("quadratic", {})
        b.append(float(d["x_sm"]))
        for a, nm in enumerate(names):
            lin[a].append(float(linear.get(nm, 0.0)) / lam ** 2)
        for a in range(k):
            for c in range(k):
                keys = {f"{names[a]}*{names[c]}", f"{names[c]}*{names[a]}"}
                v = next((quadratic[x] for x in keys if x in quadratic), 0.0)
                quad[a][c].append(float(v) / lam ** 4 / (1.0 if a == c else 2.0))
    return {"b": b, "I": lin, "Q": quad}


def model_spec_document(model: dict, names: list | None = None, bounds: list | None = None) -> dict:
    """A model-spec/1 document binding the form through the eft-quadratic adapter (data block "observed" supplied as
    the dataset); bounds: [lower, upper] per coefficient, optional."""
    k, _ = validate(model)
    names = names or [f"c{a + 1}" for a in range(k)]
    if len(names) != k:
        raise ValueError(f"names needs {k} entries")
    rows = []
    for a, nm in enumerate(names):
        row = {"name": nm, "role": "poi", "init": 0.0}
        if bounds is not None:
            lo, hi = bounds[a]
            row.update(lower=float(lo), upper=float(hi))
        rows.append(row)
    return {"schema": "model-spec/1", "parameters": rows,
            "nll": {"family": "binned-poisson", "implementation": {"kind": "adapter", "ref": ADAPTER_ID},
                    "constants": "theta-free-dropped", "dropped_terms": ["ln n!"]},
            "generator": {"provides": True, "rng": "python-random", "kinds": ["plug-in"]},
            "ensemble": "plug-in",
            "metadata": {"provenance": {PROVENANCE_KEY: {"b": list(model["b"]), "I": model["I"], "Q": model["Q"],
                                                         "names": list(names)}}}}


def _factory(doc: dict, *, blocks, allow_plugin=False, base_dir=None):
    del allow_plugin, base_dir
    form = ((doc.get("metadata") or {}).get("provenance") or {}).get(PROVENANCE_KEY)
    try:
        k, nb = validate(form)
    except ValueError as exc:
        raise ModelSpecError(f"{ADAPTER_ID}: metadata.provenance.{PROVENANCE_KEY}: {exc}") from None
    if "observed" not in blocks:
        raise ModelSpecError(f"{ADAPTER_ID}: data block observed (the counts n) is missing")
    obs = blocks["observed"]
    if len(obs) != nb or any(not _finite(x) or x < 0 for x in obs):
        raise ModelSpecError(f"{ADAPTER_ID}: observed needs {nb} non-negative counts")
    if len(doc.get("parameters") or []) != k:
        raise ModelSpecError(f"{ADAPTER_ID}: the form has {k} coefficient(s); the parameter table lists "
                             f"{len(doc.get('parameters') or [])}")

    def nll_fn(th, b):
        return nll(form, th, b["observed"])

    def magnitude_fn(th, b):
        return magnitude(form, th, b["observed"])

    def generator(kind, th, aux_obs):
        del kind, aux_obs
        nu = expected(form, list(th))
        bad = [i for i, v in enumerate(nu) if not v > 0]
        if bad:   # outside the Poisson domain (the NLL is +inf there): refused, never clipped to zero
            from core.stats.toy_ensemble import EnsembleError
            raise EnsembleError(f"eft-quadratic: expected counts <= 0 in bins {bad} at {list(th)}: no toy is drawn "
                             "outside the Poisson domain")

        def generate(rng, index):
            del index
            return Toy([poisson_draw(rng, v) for v in nu], (), tuple(th))
        return generate

    names = (form or {}).get("names")     # the coefficients' names in the order of I and Q; without them the table is read by position
    if names is not None and (not isinstance(names, list) or len(names) != k or not all(isinstance(n, str) for n in names)):
        raise ModelSpecError(f"{ADAPTER_ID}: metadata.provenance.{PROVENANCE_KEY}.names lists the {k} coefficient names")
    names = None if names is None else tuple(names)
    params = parameters_from(doc["parameters"]) if doc.get("parameters") else None
    return Binding(nll_fn, dict(blocks), {"observed": [nb]}, magnitude_fn, generator, None, ("plug-in",),
                   "python-random", None, {"tool": "eft_scan.py scan (quadratic form)", "coefficients": k}, names), params


register_adapter(ADAPTER_ID, _factory)
