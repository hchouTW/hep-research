"""Matrix element method (MEM) likelihood: per-event integrals over the parton level with a transfer function, the
acceptance normalization, the transfer-function uncertainty as nuisance parameters, per-event integration precision and
closure (hep-statistics MOD-8). Needs NumPy and SciPy, imported inside the functions;
skills/hep-statistics/scripts/matrix_element_likelihood.py is the command line.

Model. An event is one reconstructed value x (inside the reconstruction window [x_lo, x_hi]); its parton-level value y
lies in the parton range [y_lo, y_hi]. Each process k has a squared matrix element |M_k|^2(y; theta) (a closed-form
family below; its overall constant cancels), the parton-level efficiency eps(y) is declared, and the transfer function
W(x | y) is Gaussian with mean y + delta and width s sigma0(y), sigma0(y) = sqrt(a^2 + (b y)^2) (a = sigma_abs,
b = sigma_rel). The per-event probability is the mixture
    P(x_i | theta) = sum_k f_k I_k(x_i; theta) / sigma_k(theta),
    I_k(x; theta)  = integral over y of |M_k|^2(y; theta) eps(y) W(x | y) dy                 (per-event integral),
    sigma_k(theta) = integral over y of |M_k|^2(y; theta) eps(y) A(y) dy,
    A(y)           = Phi((x_hi - y - delta) / s sigma0(y)) - Phi((x_lo - y - delta) / s sigma0(y)) (acceptance),
so that every P(. | theta) integrates to 1 over the window: sigma_k is the acceptance normalization (the acceptance
correction). With acceptance=False the normalization is the total integral of |M_k|^2 eps (A = 1): this is the known
wrong normalization of the negative test and of the closure study's negative control, never offered by the command
line. -ln L = -sum_i ln P(x_i | theta) + (s - 1)^2 / 2 u_s^2 + delta^2 / 2 u_d^2: the transfer-function scale s
("tf.scale", nominal 1) and shift delta ("tf.shift", nominal 0) are nuisance parameters with Gaussian constraints of
the declared widths u_s, u_d (spec Part B section 6.4 MOD-8: the transfer-function uncertainty becomes a nuisance);
a width of 0 fixes the parameter at its nominal value. f_k are the observed fractions ("fraction.<process>" for all
processes but the last, which gets 1 - sum; each must be >= 0). Shape-only (not extended): the event count carries
no information.

Families (parameters named "<process>.<parameter>"; |M|^2 is evaluated relative to its own scale):
  breit-wigner  mass M > 0, width G > 0: (M G)^2 / ((y^2 - M^2)^2 + (M G)^2) (relativistic, y an invariant mass)
  angular-afb   afb: 1 + y^2 + (8/3) afb y (y = cos theta, the parton range inside [-1, 1]; positive for |afb| < 3/4)
  exponential   slope: exp(-slope (y - y_lo))
  flat          no parameter: 1
Efficiency: eps(y) = 1 + e (2 (y - y_lo) / (y_hi - y_lo) - 1), |e| < 1 (input "efficiency_slope", default 0).
The families are synthetic closed forms for testing and for simple analyses; matrix elements of real processes come
from hep-theory and transfer functions from hep-detector (the handoff of spec MOD-8).

Per-event integration (randomized quasi Monte Carlo with the simulator-inference engine's scrambled Sobol points,
the numbers of core/simcal/design.py sobol_points, computed here by scipy.stats.qmc so that this module does not
import the engine). For event i the parton value is drawn from the transfer function inverted
at the event and truncated to the parton range: y = c_i + h_i z, c_i = x_i - delta, h_i = s sigma0(c_i), z the
standard-normal quantile of a point u of [Phi(alpha_i), Phi(beta_i)] (alpha_i, beta_i the range edges in units of h_i
around c_i). With q the density of that truncated proposal, I_k = mean over points of |M_k|^2 eps W / q. The points
are M scrambled Sobol points shifted per event and replica (Cranley-Patterson rotation by uniform shifts from the
integration seed): R independent replicas of M points each. The same points are used at every theta (common random
numbers), so -ln L is smooth in theta; the estimate entering -ln L is the mean of the R replicas. Precision: with
sigma_i the standard error of P_i from the replica spread, the Monte Carlo noise of the integrals biases -ln L by about
B = (1/2) sum_i (sigma_i / P_i)^2 (E[-ln(P + e)] = -ln P + var / 2 P^2); precision() reports B, which must be << 0.5
(spec MOD-8), and the integration-seed repetition (a refit with independent points) is done by the caller.
Normalization (deterministic): composite Gauss-Legendre (16 nodes per panel) on segments split at the window edges
shifted by delta and at the Breit-Wigner peaks M +- (0, 0.5, 1, 2, 5, 20) G; normalization_check() repeats it with twice
the panels and returns the relative difference per process.

Generation (closure toys): a process is chosen with probability f_k, y is drawn by rejection sampling from
|M_k|^2 eps on the parton range (piecewise-constant envelope on 512 cells, 1.25 times the largest value found on
each cell's sub-grid, the peak included; a draw above the envelope raises MatrixElementError: never a silent
truncation), x = y + delta + s sigma0(y) N(0, 1), and the pair is kept when x lies in the window (redrawn otherwise, so
the observed fractions are f_k).
Fitting goes through the shared model specification (core/stats/model_spec.py from_callable, an opaque model) and the
general interval engine (core/stats/intervals.py: bounded Newton fits judged by fit_diagnostics, Wald and profile
intervals), so the MEM likelihood is a model of the model layer and the inference is the shared one.
"""
from __future__ import annotations

import math

FAMILIES = {"breit-wigner": ("mass", "width"), "angular-afb": ("afb",), "exponential": ("slope",), "flat": ()}
TF_PARAMETERS = ("tf.scale", "tf.shift")
TF_NOMINAL = {"tf.scale": 1.0, "tf.shift": 0.0}
MODEL_KEYS = {"parton_range", "reco_window", "processes", "transfer_function", "efficiency_slope", "parameters"}
TF_KEYS = {"family", "sigma_abs", "sigma_rel", "scale_uncertainty", "shift_uncertainty"}
PROCESS_KEYS = {"name", "family"}
MAX_PROCESSES = 3
GAUSS_LEGENDRE_NODES = 16                    # Gauss-Legendre nodes per panel of the normalization
PANELS = 8                       # panels per segment (normalization_check uses twice as many)
BREIT_WIGNER_BREAKS = (0.0, 0.5, 1.0, 2.0, 5.0, 20.0)   # Breit-Wigner segment breaks at M +- k G
PROFILE_XTOL = 1e-3              # profile-interval endpoints to 1e-3 of the POI's Wald sigma
PROFILE_STEPS = 40
ENVELOPE_CELLS = 512
ENVELOPE_SUBGRID = 9
ENVELOPE_SAFETY = 1.25
MAX_GENERATION_ROUNDS = 2000


class MatrixElementError(ValueError):
    """An input the method cannot use (rejected, exit 2), or a generator envelope violation."""


def _num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _pair(doc, key):
    v = doc.get(key)
    if not (isinstance(v, list) and len(v) == 2 and all(_num(t) for t in v) and v[0] < v[1]):
        raise MatrixElementError(f"{key} is [lower, upper] with lower < upper")
    return float(v[0]), float(v[1])


class Spec:
    """A validated MEM model (module docstring). Parameters keep the order of the input table; the transfer-function
    parameters tf.scale and tf.shift are appended (fixed at their nominal value) when the table omits them."""

    def __init__(self, doc: dict):
        if not isinstance(doc, dict):
            raise MatrixElementError("model is a JSON object")
        extra = sorted(set(doc) - MODEL_KEYS)
        if extra:
            raise MatrixElementError(f"unknown model key(s): {', '.join(extra)}")
        self.y_lo, self.y_hi = _pair(doc, "parton_range")
        self.x_lo, self.x_hi = _pair(doc, "reco_window")
        procs = doc.get("processes")
        if not (isinstance(procs, list) and 1 <= len(procs) <= MAX_PROCESSES):
            raise MatrixElementError(f"processes is a list of 1 to {MAX_PROCESSES} processes")
        self.processes = []
        for i, p in enumerate(procs):
            if not isinstance(p, dict) or set(p) - PROCESS_KEYS or not isinstance(p.get("name"), str) or not p["name"]:
                raise MatrixElementError(f"processes[{i}] is {{name, family}}")
            if p.get("family") not in FAMILIES:
                raise MatrixElementError(f"processes[{i}].family is one of {sorted(FAMILIES)}")
            if "." in p["name"] or p["name"] in ("tf", "fraction"):
                raise MatrixElementError(f"processes[{i}].name may not contain '.' or be 'tf' or 'fraction'")
            self.processes.append((p["name"], p["family"]))
        if len({n for n, _ in self.processes}) != len(self.processes):
            raise MatrixElementError("process names are unique")
        if any(f == "angular-afb" for _, f in self.processes) and not (-1.0 <= self.y_lo and self.y_hi <= 1.0):
            raise MatrixElementError("angular-afb: y is cos theta, so the parton range lies inside [-1, 1]")
        if any(f == "breit-wigner" for _, f in self.processes) and self.y_lo < 0:
            raise MatrixElementError("breit-wigner: y is an invariant mass, so the parton range starts at >= 0")
        es = doc.get("efficiency_slope", 0.0)
        if not (_num(es) and abs(es) < 1):
            raise MatrixElementError("efficiency_slope is a number with |e| < 1 (eps > 0 on the parton range)")
        self.efficiency_slope = float(es)
        tf = doc.get("transfer_function")
        if not isinstance(tf, dict) or set(tf) - TF_KEYS:
            raise MatrixElementError(f"transfer_function is an object with keys {sorted(TF_KEYS)}")
        if tf.get("family", "gaussian") != "gaussian":
            raise MatrixElementError("transfer_function.family: only gaussian")
        for key in ("sigma_abs", "sigma_rel", "scale_uncertainty", "shift_uncertainty"):
            if key in ("scale_uncertainty", "shift_uncertainty") and key not in tf:
                raise MatrixElementError(f"transfer_function.{key} is required (the transfer-function uncertainty "
                                         "becomes a nuisance; 0 declares that part exact)")
            v = tf.get(key, 0.0)
            if not (_num(v) and v >= 0):
                raise MatrixElementError(f"transfer_function.{key} is a number >= 0")
        self.sigma_abs, self.sigma_rel = float(tf.get("sigma_abs", 0.0)), float(tf.get("sigma_rel", 0.0))
        if self.sigma_abs == 0 and self.sigma_rel == 0:
            raise MatrixElementError("transfer_function: sigma_abs or sigma_rel is > 0")
        if self.sigma_abs == 0 and self.y_lo <= 0 < self.y_hi:
            raise MatrixElementError("transfer_function: a purely relative width needs a parton range with y > 0")
        self.uncertainty = {"tf.scale": float(tf["scale_uncertainty"]), "tf.shift": float(tf["shift_uncertainty"])}
        if self.uncertainty["tf.scale"] >= 0.5:
            raise MatrixElementError("transfer_function.scale_uncertainty is < 0.5 (the scale stays positive)")
        self.model_parameters = [f"{n}.{q}" for n, f in self.processes for q in FAMILIES[f]]
        self.model_parameters += [f"fraction.{n}" for n, _ in self.processes[:-1]]
        rows = doc.get("parameters")
        if not isinstance(rows, list):
            raise MatrixElementError("parameters is a list of {name, init, lower, upper, role}")
        table = {}
        for i, r in enumerate(rows):
            if not isinstance(r, dict) or not isinstance(r.get("name"), str):
                raise MatrixElementError(f"parameters[{i}] is an object with a name")
            if r["name"] in table:
                raise MatrixElementError(f"parameter {r['name']!r} is listed twice")
            table[r["name"]] = r
        known = set(self.model_parameters) | set(TF_PARAMETERS)
        unknown = sorted(set(table) - known)
        if unknown:
            raise MatrixElementError(f"unknown parameter(s) {unknown}; the model has {sorted(known)}")
        missing = [n for n in self.model_parameters if n not in table]
        if missing:
            raise MatrixElementError(f"parameters missing from the table: {missing}")
        for name in TF_PARAMETERS:
            if name not in table:
                u = self.uncertainty[name]
                nom = TF_NOMINAL[name]
                table[name] = ({"name": name, "init": nom, "role": "fixed"} if u == 0 else
                               {"name": name, "init": nom, "lower": nom - 6 * u, "upper": nom + 6 * u,
                                "role": "nuisance"})
        self.rows = [table[n] for n in [r["name"] for r in rows] + [n for n in TF_PARAMETERS
                                                                     if n not in {r["name"] for r in rows}]]
        for r in self.rows:
            for key in ("init", "lower", "upper"):
                if key in r and r[key] is not None and not _num(r[key]):
                    raise MatrixElementError(f"parameter {r['name']!r}: {key} is a finite number")
            if not _num(r.get("init")):
                raise MatrixElementError(f"parameter {r['name']!r}: init is a finite number")
            if r.get("role") not in ("poi", "nuisance", "fixed"):
                raise MatrixElementError(f"parameter {r['name']!r}: role is poi, nuisance or fixed")
            lo, hi = r.get("lower"), r.get("upper")
            if lo is not None and hi is not None and not lo < hi:
                raise MatrixElementError(f"parameter {r['name']!r}: lower < upper")
            if (lo is not None and r["init"] < lo) or (hi is not None and r["init"] > hi):
                raise MatrixElementError(f"parameter {r['name']!r}: init lies outside its bounds")
        self.names = [r["name"] for r in self.rows]
        pois = [r["name"] for r in self.rows if r["role"] == "poi"]
        if len(pois) != 1:
            raise MatrixElementError(f"exactly one parameter has role poi (found {pois})")
        self.poi = pois[0]
        self.index = {n: i for i, n in enumerate(self.names)}

    def roles(self) -> dict:
        return {r["name"]: r["role"] for r in self.rows}

    def init(self) -> list:
        return [float(r["init"]) for r in self.rows]

    def model_rows(self) -> list:
        """The parameter table in the model-spec/1 form (name, init, lower, upper, role)."""
        return [{k: r[k] for k in ("name", "init", "lower", "upper", "role") if r.get(k) is not None}
                for r in self.rows]

    def record(self) -> dict:
        return {"parton_range": [self.y_lo, self.y_hi], "reco_window": [self.x_lo, self.x_hi],
                "processes": [{"name": n, "family": f} for n, f in self.processes],
                "efficiency_slope": self.efficiency_slope,
                "transfer_function": {"family": "gaussian", "sigma_abs": self.sigma_abs, "sigma_rel": self.sigma_rel,
                                      "scale_uncertainty": self.uncertainty["tf.scale"],
                                      "shift_uncertainty": self.uncertainty["tf.shift"]},
                "parameters": self.model_rows()}

    # ------------------------------------------------------------------------------------- the model functions
    def matrix_element(self, k: int, y, th):
        """|M_k|^2(y; theta) (NumPy array), or None when theta is outside the family's domain."""
        import numpy as np
        name, fam = self.processes[k]
        if fam == "flat":
            return np.ones_like(y)
        if fam == "exponential":
            return np.exp(-th[self.index[f"{name}.slope"]] * (y - self.y_lo))
        if fam == "angular-afb":
            a = th[self.index[f"{name}.afb"]]
            if not abs(a) < 0.75:
                return None
            return 1.0 + y * y + (8.0 / 3.0) * a * y
        m, g = th[self.index[f"{name}.mass"]], th[self.index[f"{name}.width"]]
        if not (m > 0 and g > 0):
            return None
        mg2 = (m * g) ** 2
        return mg2 / ((y * y - m * m) ** 2 + mg2)

    def efficiency(self, y):
        return 1.0 + self.efficiency_slope * (2.0 * (y - self.y_lo) / (self.y_hi - self.y_lo) - 1.0)

    def sigma0(self, y):
        import numpy as np
        return np.sqrt(self.sigma_abs ** 2 + (self.sigma_rel * y) ** 2)

    def fractions(self, th):
        """Observed fractions f_k, or None when one is negative."""
        fr = [th[self.index[f"fraction.{n}"]] for n, _ in self.processes[:-1]]
        last = 1.0 - sum(fr)
        out = fr + [last]
        if any(f < 0 for f in out):
            return None
        return out

    def tf(self, th) -> tuple:
        return th[self.index["tf.scale"]], th[self.index["tf.shift"]]

    def breaks(self, th, shift: float) -> list:
        pts = {self.y_lo, self.y_hi, self.x_lo - shift, self.x_hi - shift}
        for name, fam in self.processes:
            if fam == "breit-wigner":
                m, g = th[self.index[f"{name}.mass"]], th[self.index[f"{name}.width"]]
                for b in BREIT_WIGNER_BREAKS:
                    pts.update((m - b * g, m + b * g))
        return sorted(p for p in pts if self.y_lo <= p <= self.y_hi)

    def normalizations(self, th, *, acceptance: bool = True, panels: int = PANELS):
        """sigma_k(theta) per process (NumPy array), or None outside the domain."""
        import numpy as np
        s, d = self.tf(th)
        if not s > 0:
            return None
        edges = self.breaks(th, d)
        t, w = _gauss_legendre()
        nodes, weights = [], []
        for a, b in zip(edges[:-1], edges[1:]):
            if not b > a:
                continue
            pe = np.linspace(a, b, panels + 1)
            half = 0.5 * (pe[1:] - pe[:-1])
            mid = 0.5 * (pe[1:] + pe[:-1])
            nodes.append((mid[:, None] + half[:, None] * t[None, :]).ravel())
            weights.append((half[:, None] * w[None, :]).ravel())
        y, wt = np.concatenate(nodes), np.concatenate(weights)
        base = self.efficiency(y)
        if acceptance:
            from scipy.special import ndtr
            sig = s * self.sigma0(y)
            base = base * (ndtr((self.x_hi - y - d) / sig) - ndtr((self.x_lo - y - d) / sig))
        values = []
        for k in range(len(self.processes)):
            me = self.matrix_element(k, y, th)
            if me is None or not np.all(np.isfinite(me)) or np.any(me <= 0):
                return None
            values.append(float(np.sum(wt * me * base)))
        out = np.array(values)
        if not np.all(np.isfinite(out)) or np.any(out <= 0):
            return None
        return out


_GL: list = []


def _gauss_legendre():
    """The GAUSS_LEGENDRE_NODES-point Gauss-Legendre nodes and weights on [-1, 1] (computed once)."""
    if not _GL:
        import numpy as np
        _GL.extend(np.polynomial.legendre.leggauss(GAUSS_LEGENDRE_NODES))
    return _GL[0], _GL[1]


def model_from(doc) -> Spec:
    return Spec(doc)


class Likelihood:
    """-ln L of the MEM model for fixed events and fixed integration points (module docstring)."""

    def __init__(self, spec: Spec, events, *, points: int = 32, replicas: int = 8, seed: int = 1,
                 acceptance: bool = True):
        import numpy as np
        x = np.asarray(events, dtype=float)
        if x.ndim != 1 or x.size == 0 or not np.all(np.isfinite(x)):
            raise MatrixElementError("events is a non-empty list of finite numbers")
        if points < 2 or replicas < 2:
            raise MatrixElementError("at least 2 integration points and 2 replicas")
        self.spec, self.x = spec, x
        self.points, self.replicas, self.seed = int(points), int(replicas), int(seed)
        self.acceptance = acceptance
        self.u = integration_points(x.size, self.points, self.replicas, self.seed)
        self.n_evaluations = 0
        self._fraction_index = {spec.index[f"fraction.{n}"] for n, _ in spec.processes[:-1]}
        self._cache: dict = {}

    def _integrals(self, th):
        """P_ir per event and replica (NumPy array), or None outside the domain. Multichannel importance sampling with
        the balance heuristic: the transfer-function channel and one Breit-Wigner channel per breit-wigner process,
        each mapping the same uniforms; every point is weighted by the mixture density of all channels."""
        sp = self.spec
        s, d = sp.tf(th)
        fr = sp.fractions(th)
        if fr is None or not s > 0:
            return None
        key = tuple(v for i, v in enumerate(th) if i not in self._fraction_index)
        parts = self._cache.get(key)
        if parts is None:
            parts = self._process_integrals(th)
            if len(self._cache) >= 8:
                self._cache.pop(next(iter(self._cache)))
            self._cache[key] = parts
        if parts is None:
            return None
        return sum(f * part for f, part in zip(fr, parts))

    def _process_integrals(self, th):
        """Per process k the (events x replicas) array I_k / sigma_k, or None outside the domain."""
        import numpy as np
        from scipy.special import ndtr, ndtri
        sp = self.spec
        s, d = sp.tf(th)
        norms = sp.normalizations(th, acceptance=self.acceptance)
        if norms is None:
            return None
        x = self.x
        c = x - d
        h = s * sp.sigma0(c)
        if np.any(h <= 0):
            return None
        alpha, beta = (sp.y_lo - c) / h, (sp.y_hi - c) / h
        sign = np.where(alpha > 0, -1.0, 1.0)       # proposal centre below the range: work with the upper tails
        lo_t, hi_t = ndtr(sign * alpha), ndtr(sign * beta)
        mass = sign * (hi_t - lo_t)
        if np.any(mass <= 0):
            return None
        cc, hh, mm, sg = c[:, None, None], h[:, None, None], mass[:, None, None], sign[:, None, None]
        z = sg * ndtri(lo_t[:, None, None] + sg * mm * self.u)
        channels = [np.clip(cc + hh * z, sp.y_lo, sp.y_hi)]
        cauchy = []
        for name, fam in sp.processes:
            if fam != "breit-wigner":
                continue
            m, g = th[sp.index[f"{name}.mass"]], th[sp.index[f"{name}.width"]]
            if not (m > 0 and g > 0):
                return None
            gam = 0.5 * g
            f_lo = math.atan((sp.y_lo - m) / gam) / math.pi
            f_hi = math.atan((sp.y_hi - m) / gam) / math.pi
            cauchy.append((m, gam, f_hi - f_lo))
            channels.append(np.clip(m + gam * np.tan(math.pi * (f_lo + self.u * (f_hi - f_lo))), sp.y_lo, sp.y_hi))
        parts = [0.0] * len(sp.processes)
        root2pi = math.sqrt(2.0 * math.pi)
        for y in channels:
            zq = (y - cc) / hh
            phi = np.exp(-0.5 * zq * zq)
            q = phi / (root2pi * hh * mm)
            for m, gam, width in cauchy:
                t = (y - m) / gam
                q = q + 1.0 / (math.pi * gam * width * (1.0 + t * t))
            q = q / len(channels)
            if sp.sigma_rel == 0:      # constant width: the transfer function is the proposal's Gaussian
                tf = phi / (root2pi * hh)
            else:
                sig = s * sp.sigma0(y)
                r = (x[:, None, None] - y - d) / sig
                tf = np.exp(-0.5 * r * r) / (root2pi * sig)
            base = sp.efficiency(y) * tf / q
            for k in range(len(sp.processes)):
                me = sp.matrix_element(k, y, th)
                if me is None:
                    return None
                parts[k] = parts[k] + np.mean(me * base, axis=2) / (norms[k] * len(channels))
        return parts

    def per_event(self, th):
        """(P_i, sigma_i) per event: the replica mean and its standard error; None outside the domain."""
        pr = self._integrals(list(th))
        if pr is None:
            return None
        return pr.mean(axis=1), pr.std(axis=1, ddof=1) / math.sqrt(self.replicas)

    def nll(self, th) -> float:
        import numpy as np
        self.n_evaluations += 1
        th = [float(v) for v in th]
        pr = self._integrals(th)
        if pr is None:
            return math.inf
        pi = pr.mean(axis=1)
        if not np.all(np.isfinite(pi)) or np.any(pi <= 0):
            return math.inf
        out = -float(np.sum(np.log(pi)))
        for name in TF_PARAMETERS:
            u = self.spec.uncertainty[name]
            if u > 0:
                out += 0.5 * ((th[self.spec.index[name]] - TF_NOMINAL[name]) / u) ** 2
        return out if math.isfinite(out) else math.inf

    def precision(self, th) -> dict | None:
        """B = (1/2) sum_i (sigma_i / P_i)^2 (the bias of -ln L from the integration noise) and the largest
        relative per-event error; None outside the domain."""
        import numpy as np
        pe = self.per_event(th)
        if pe is None:
            return None
        p, se = pe
        rel = se / p
        return {"nll_bias": float(0.5 * np.sum(rel * rel)), "max_relative_error": float(np.max(rel)),
                "median_relative_error": float(np.median(rel)), "points": self.points, "replicas": self.replicas,
                "seed": self.seed}

    def normalization_check(self, th) -> dict | None:
        """Relative difference of sigma_k between PANELS and 2 PANELS panels per segment, and N times the largest
        (the size of the resulting shift of -ln L)."""
        import numpy as np
        a = self.spec.normalizations(th, acceptance=self.acceptance)
        b = self.spec.normalizations(th, acceptance=self.acceptance, panels=2 * PANELS)
        if a is None or b is None:
            return None
        rel = np.abs(a - b) / b
        return {"relative_error": [float(v) for v in rel], "events_times_relative_error": float(self.x.size * rel.max()),
                "normalization": [float(v) for v in b]}


def _sobol_unit(points: int, seed: int):
    """points scrambled 1-D Sobol points in [0, 1): the same numbers as the engine's
    core/simcal/design.sobol_points({"u": [0.0, 1.0]}, points, seed) (random_base2 for a power of two, else random;
    0 + u * 1 is u exactly), kept here so that this L1 module does not depend on the L4 engine (FUP4-LAYER N4)."""
    from scipy.stats import qmc
    s = qmc.Sobol(1, scramble=True, seed=int(seed))
    m = int(round(math.log2(points))) if points > 0 else 0
    u = s.random_base2(m) if 2 ** m == points else s.random(points)
    return u[:, 0]


def integration_points(n_events: int, points: int, replicas: int, seed: int):
    """(n_events, replicas, points) uniforms: scrambled Sobol points (the engine's, _sobol_unit) rotated per event and
    replica."""
    import numpy as np
    base = _sobol_unit(points, seed)
    shifts = np.random.default_rng(seed).random((n_events, replicas))
    u = (base[None, None, :] + shifts[:, :, None]) % 1.0
    return np.clip(u, 1e-15, 1.0 - 1e-15)


# ----------------------------------------------------------------------------------------------- generation
def _envelope(spec: Spec, k: int, th):
    import numpy as np
    edges = np.linspace(spec.y_lo, spec.y_hi, ENVELOPE_CELLS + 1)
    sub = edges[:-1, None] + (edges[1:] - edges[:-1])[:, None] * np.linspace(0, 1, ENVELOPE_SUBGRID)[None, :]
    vals = spec.matrix_element(k, sub, th)
    if vals is None:
        raise MatrixElementError("the generation point lies outside the matrix element's domain")
    vals = vals * spec.efficiency(sub)
    height = vals.max(axis=1)
    name, fam = spec.processes[k]
    if fam == "breit-wigner":
        m = th[spec.index[f"{name}.mass"]]
        if spec.y_lo <= m <= spec.y_hi:
            cell = min(int((m - spec.y_lo) / (spec.y_hi - spec.y_lo) * ENVELOPE_CELLS), ENVELOPE_CELLS - 1)
            peak = spec.matrix_element(k, np.array([m]), th)[0] * spec.efficiency(np.array([m]))[0]
            height[cell] = max(height[cell], peak)
    return edges, ENVELOPE_SAFETY * height


def generate(spec: Spec, th, n: int, rng):
    """n events x at theta (module docstring); MatrixElementError when the envelope is violated."""
    import numpy as np
    th = [float(v) for v in th]
    fr = spec.fractions(th)
    s, d = spec.tf(th)
    if fr is None or not s > 0:
        raise MatrixElementError("the generation point has a negative fraction or a scale <= 0")
    counts = rng.multinomial(n, fr)
    out = []
    for k, want in enumerate(counts):
        if want == 0:
            continue
        edges, height = _envelope(spec, k, th)
        widths = edges[1:] - edges[:-1]
        prob = height * widths / np.sum(height * widths)
        got: list = []
        for _ in range(MAX_GENERATION_ROUNDS):
            m = max(64, 4 * (want - len(got)))
            cell = rng.choice(len(prob), size=m, p=prob)
            y = edges[cell] + widths[cell] * rng.random(m)
            f = spec.matrix_element(k, y, th) * spec.efficiency(y)
            if np.any(f > height[cell]):
                raise MatrixElementError("generation: the matrix element exceeds its rejection envelope (refine the "
                                         "parton range or the family parameters)")
            y = y[rng.random(m) * height[cell] < f]
            x = y + d + s * spec.sigma0(y) * rng.standard_normal(y.size)
            got.extend(x[(x >= spec.x_lo) & (x <= spec.x_hi)].tolist())
            if len(got) >= want:
                break
        else:
            raise MatrixElementError("generation: too few events fall inside the reconstruction window")
        out.extend(got[:want])
    arr = np.array(out)
    rng.shuffle(arr)
    return arr


# ---------------------------------------------------------------------------------------------- fitting
def problem(lik: Likelihood):
    """The intervals.Problem of the likelihood: an opaque model-spec/1 model (from_callable) with its parameter table."""
    from core.stats import intervals, model_spec
    model = model_spec.from_callable(lik.nll, lik.spec.model_rows(),
                                     properties={"extended": False, "weighted_events": False},
                                     constants="theta-free-dropped")
    return intervals.Problem(model, lik.spec.poi)


def profile_interval(prob, glob, cl: float, sigma: float, xtol: float = PROFILE_XTOL) -> dict:
    """Two-sided profile-likelihood interval of the POI: the values where the profiled -ln L rises by z^2 / 2 (z of
    intervals.z_level), bracketed outward from the MLE in steps starting at z sigma (growing by 1.5) and solved by
    Brent's method to xtol sigma, each point a conditional fit of intervals.Problem.profile. The same definition as
    intervals.profile_interval, with an independent root finder. As there, each conditional fit starts at the nearest accepted
    point, one below the global fit gives no end, and a jump to another minimum is no crossing."""
    from scipy.optimize import brentq
    from core.stats import intervals
    from core.stats.fit_diagnostics import DNLL_TOL
    z = intervals.z_level(cl, "unified")
    level = 0.5 * z * z
    mu_hat = glob.x[prob.p]
    lo_b, hi_b = prob.poi_bounds
    cache: dict = {}
    near = [(mu_hat, glob.x)]

    class _Failed(Exception):
        pass

    def rise(mu):
        mu = float(mu)
        if mu not in cache:
            cond = prob.profile(None, mu, glob, min(near, key=lambda q: abs(q[0] - mu))[1])
            if not cond.ok or cond.nll < glob.nll - DNLL_TOL:
                raise _Failed
            cache[mu] = cond.nll - glob.nll - level
            near.append((mu, cond.x))
        return cache[mu]
    out: dict = {"level_delta_nll": level, "z": z, "method": f"Brent to {xtol:g} sigma on conditional fits"}
    for key, direction, bound in (("upper", 1.0, hi_b), ("lower", -1.0, lo_b)):
        out[key], out[f"{key}_at_bound"], out[f"{key}_bracketed"] = None, False, False
        a, step = mu_hat, z * sigma
        try:
            for _ in range(PROFILE_STEPS):
                b = a + direction * step
                if bound is not None and (b - bound) * direction >= 0:
                    b = bound
                if rise(b) >= 0:
                    end = float(brentq(rise, min(a, b), max(a, b), xtol=xtol * sigma))
                    if abs(rise(end)) > 0.01 * level + 2.0 * xtol * z:      # 2: the slope at the end is about z / sigma
                        raise _Failed
                    out[key] = end
                    out[f"{key}_bracketed"] = True
                    break
                if bound is not None and b == bound:
                    out[key], out[f"{key}_at_bound"], out[f"{key}_bracketed"] = float(bound), True, True
                    break
                a, step = b, 1.5 * step
        except _Failed:
            out[f"{key}_fit_failed"] = True
    out["conditional_fits"] = len(cache)
    return out


def fit(lik: Likelihood, cl: float = 0.6827, *, interval: bool = True, starts=()) -> dict:
    """MLE, Wald and profile interval of the POI (intervals.py Problem and wald_interval on the model-spec binding)."""
    from core.stats import intervals
    prob = problem(lik)
    glob = prob.fit(None, None, starts)
    out = {"ok": bool(glob.ok), "theta": list(glob.x), "nll": glob.nll, "reasons": list(glob.reasons),
           "at_bound": dict(glob.at_bound), "boundary_minimum": glob.boundary}
    if not glob.ok:
        return out
    wald = intervals.wald_interval(prob, glob, cl, "unified")
    out["wald"] = wald
    if wald.get("reason"):
        out["reasons"].append(wald["reason"])
    if interval and wald.get("hessian_pd"):
        out["profile"] = profile_interval(prob, glob, cl, wald["sigma"])
    return out


def closure(spec: Spec, truth, n_events: int, start: int, stop: int, seed: int, *, points: int = 32,
            replicas: int = 8, cl: float = 0.6827, acceptance: bool = True) -> list:
    """Toys start <= i < stop at truth: generate n_events with toy_seed(seed, i), fit with independent integration
    points, and return per toy {index, ok, estimate, sigma (Wald), pull, covered (the Wald interval at cl)}; a toy
    whose generation raises MatrixElementError is {index, ok: False, error}.
    The constraint centres of tf.scale and tf.shift stay at nominal in every toy (global observables not randomized),
    so the toy spread of the POI excludes the transfer-function uncertainty that the Wald error includes: pull width
    and Wald coverage are conditional on nominal transfer-function constraints, not a coverage check of the interval
    when that uncertainty is comparable to the statistical error."""
    import numpy as np
    from core.stats import intervals
    from core.stats.toy_ensemble import toy_seed
    p = spec.index[spec.poi]
    z = intervals.z_level(cl, "unified")
    out = []
    for i in range(start, stop):
        rng = np.random.default_rng(toy_seed(seed, i))
        try:
            events = generate(spec, truth, n_events, rng)
        except MatrixElementError as exc:  # e.g. an envelope violation: a failed toy, counted, never a traceback
            out.append({"index": i, "ok": False, "error": str(exc)})
            continue
        lik = Likelihood(spec, events, points=points, replicas=replicas, seed=int(rng.integers(1, 2 ** 62)),
                         acceptance=acceptance)
        res = fit(lik, cl, interval=False, starts=[list(truth)])
        rec: dict[str, object] = {"index": i, "ok": bool(res["ok"] and res.get("wald", {}).get("hessian_pd"))}
        if rec["ok"]:
            est, sig = res["theta"][p], res["wald"]["sigma"]
            rec.update(estimate=est, sigma=sig, pull=(est - truth[p]) / sig, covered=bool(abs(est - truth[p]) <= z * sig))
        out.append(rec)
    return out


def summarize_closure(records: list, truth_poi: float) -> dict:
    """Bias of the POI estimate with its standard error, toy standard deviation, pull mean and width, and the coverage
    of the Wald interval (at the cl of closure())."""
    ok = [r for r in records if r["ok"]]
    n = len(ok)
    out: dict = {"n_toys": len(records), "n_failed": len(records) - n,
                 "failure_fraction": (len(records) - n) / len(records) if records else None}
    if n < 2:
        out.update(bias=None, bias_error=None, toy_sd=None)
        return out
    est = [r["estimate"] - truth_poi for r in ok]
    mean = sum(est) / n
    sd = math.sqrt(sum((e - mean) ** 2 for e in est) / (n - 1))
    pulls = [r["pull"] for r in ok]
    pm = sum(pulls) / n
    out.update(bias=mean, bias_error=sd / math.sqrt(n), toy_sd=sd, pull_mean=pm,
               pull_width=math.sqrt(sum((q - pm) ** 2 for q in pulls) / (n - 1)))
    out["wald_coverage"] = sum(r["covered"] for r in ok) / n
    return out


CLOSURE_TOLERANCE = 0.1   # [Proposal] tolerated closure bias, in toy standard deviations
CLOSURE_Z = 1.959964      # z_(1 - alpha / 2), alpha 0.05: the R1 approximation rule for one comparison
CLOSURE_Z_BETA = 0.841621  # z_(1 - beta), beta 0.2: its power condition


def closure_outcome(summary: dict, tolerance: float = CLOSURE_TOLERANCE) -> dict:
    """The R1 approximation rule for "the estimate is unbiased", with tau = tolerance x toy sd and
    sigma_comb = bias_error (the standard error of the toy mean): fails when |bias| > tau + z sigma_comb; holds when
    |bias| <= tau + z sigma_comb and the power condition (z + z_beta) sigma_comb <= tau is met; undecided otherwise
    (too few converged toys to resolve tau, or fewer than two). z = CLOSURE_Z, z_beta = CLOSURE_Z_BETA."""
    bias, err, sd = summary.get("bias"), summary.get("bias_error"), summary.get("toy_sd")
    if bias is None or err is None or sd is None or not err > 0:
        return {"outcome": "undecided", "verdict": "fewer than two converged closure toys"}
    tau = tolerance * sd
    bound = tau + CLOSURE_Z * err
    out = {"significance": abs(bias) / err, "tau": tau, "bound": bound,
           "power_condition": (CLOSURE_Z + CLOSURE_Z_BETA) * err <= tau}
    if abs(bias) > bound:
        return {**out, "outcome": "fails",
                "verdict": f"closure bias {bias:.4g} exceeds tau + z sigma_comb = {bound:.3g} (tau {tolerance:g} toy sd "
                           f"= {tau:.3g}, sigma_comb {err:.2g})"}
    if not out["power_condition"]:
        return {**out, "outcome": "undecided",
                "verdict": f"(z + z_beta) sigma_comb = {(CLOSURE_Z + CLOSURE_Z_BETA) * err:.3g} exceeds tau = "
                           f"{tau:.3g} ({tolerance:g} toy sd): more closure toys are needed (about "
                           f"{math.ceil(((CLOSURE_Z + CLOSURE_Z_BETA) / tolerance) ** 2)})"}
    return {**out, "outcome": "holds",
            "verdict": f"closure bias {bias:.4g} +- {err:.2g} within tau + z sigma_comb = {bound:.3g} "
                       f"(toy sd {sd:.3g})"}
