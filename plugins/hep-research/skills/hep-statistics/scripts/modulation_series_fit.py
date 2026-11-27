#!/usr/bin/env python3
"""Time-series fit of solar modulation: per-period modulation parameters on one shared LIS (cr-flux-fits T1).

Purpose: fit multi-species, multi-period flux series (one binned payload per period, for example an experiment's
per-Bartels-rotation records) with one LIS source and one modulation model of the M1 library, as the plan's section 1
architecture states: propagate once, modulate many times. Needs NumPy and SciPy.

Model. Species s, period p, rigidity bin i:
  m_{s,p,i} = <J_TOA(R; LIS_s(u), phi_eff(model, v_p, g))>_bin_i x (1 + delta_{s,p,i} (A_s b_s)_i)
  -ln L = 1/2 sum_s r_s^T C_s(tau)^-1 r_s + 1/2 |b|^2,  r_s = y_s - m_s (period-major, bins inside the range)
u the outer parameters: the free LIS knots lis_<s>_knot_<k> (spline mode) or the provider's transport parameters
(provider mode), the shared modulation parameters g of the model (R0_mod_gv; phi0_gv, phi1_gv), and the
time-independent nuisances b (rule P23: explicit nuisances, never in C). v_p the per-period parameters of the model
(force field phi_<period>_gv; energy-dependent-ff corti_phi_low/high_<period>_gv; cholis2016-per-period phi_<period>_gv
and, only in periods where some series has the drifting sign qA < 0, cholis_drift_<period>_<s>_gv: the names of
propagation_fit.fit_side_bindings, N13/M1). phi_eff is the M1 library's effective potential
(skills/hep-measurement/scripts/solar_modulation_models.py solve_phi, called per integration node; the force field
needs no call, phi_eff = phi), and the force field is then applied in process to every node: E' = E + |Z| phi_eff,
J_TOA,R(R) = E (E + 2m) / (E' (E' + 2m)) (beta / beta') J_LIS,R(R') (Gleeson and Axford 1968, the formula of
solar_modulation_force_field.py, checked against it in the tests). A bin value is the integral over the bin with 8
Gauss-Legendre nodes in ln R divided by the bin width (rule P2: bin integrals, never a representative abscissa).
C_s(tau) and the nuisances come from H2: build_covariance.build_series on the record (trimmed to the series range)
with the committed lengths file: statistical diagonal, time-dependent D (R_T(tau) kron R_E) D, time-independent parts
returned as nuisances with their energy correlation R_E, which enter here as b_s with prior N(0, 1) on the
eigenmode amplitudes, (A_s)_{:,j} = sqrt(lambda_j) V_{:,j}, keeping the modes with lambda >= eigen_fraction_min x
lambda_max (the lengths file's nuisance_prior_rule); delta = sigma_time_independent / y_record (relative). Species
are independent of each other (no cross-record correlation is modelled; stated in every result). tau is a model
alternative (P23): a fit runs every tau of covariance.tau_corr_days (at least three, T1-3) and reports each as a row
of the family table; covariance models are compared by their validation, not by delta chi2 (P25).

Algorithm (section 1; caps of the card). Outer loop over u (at most 50 iterations): Levenberg-Marquardt on the
profiled -ln L(u) = min_v -ln L(u, v) with the variable-projection gradient and Schur-complement Hessian; each
iteration evaluates the LIS once per free LIS parameter for the Jacobian and once per trial step, and every period is
modulated from those same LIS evaluations, so the LIS (provider) calls per outer iteration do not depend on the number
of periods (T1-2). Inner loop over v given u (at most 20 sweeps): each sweep forms the joint Gauss-Newton system of
all per-period parameters (the Jacobian is block sparse: one period's parameters move only its own rows), takes one
bounded joint Newton step, then a block-coordinate pass, one bounded Gauss-Newton step per period against the full
C^-1 (tau > 0 couples neighbouring periods); converged when the inner EDM (1/2 g^T H^-1 g of -ln L in v) is at most
the inner tolerance (default 1e-8). Outer convergence: profiled EDM at most EDM_TOL_BASE (1e-5, never loosened;
loop.edm_tolerance may only tighten it). Then one global Newton step on (u, v) confirms the point and gives the full
covariance H^-1 of every parameter. Either cap reached: status not-converged with the cap named (T1-5); a
non-positive-definite global Hessian or a parameter on a bound: not-converged as well, with chi2 still reported (a
test statistic never needs a positive-definite Hessian). Every step respects the parameter bounds (projection and
backtracking). No file is read inside a fit (escalation 28): records and covariances are loaded once.

Outputs (per tau): status, chi2 and degrees of freedom, every parameter with its uncertainty, the per-period series
(per period the single-period uncertainty and, beside it, the uncertainty of the difference to the previous period
of the grid, T1-4), the full covariance and correlation of all fitted parameters, the nuisance pulls, autocorrelation
diagnostics of the residuals (per series the per-period mean whitened residual, its autocorrelation at lags 1..10
and the Ljung-Box p-value, on the periods the series has), the LIS calls per outer iteration, the loop counts, the
labels (synthetic, single-nuclide-approximation for an element fitted as one nuclide), the M1 validity notes
(below-R0, outside-validated-species counts), modulation.parameter_meaning, and the period grid with each series'
mask (a period of the grid that a series lacks; H1 records the missing rotations per species).

LIS sources (lis.source):
  spline    the N1 spline LIS (propagation_fit.SplineLIS: natural cubic spline of ln J_LIS per GV in ln R through the
            knots, never extrapolated). Needs no Gate F declaration.
  provider  a cr-provider/1 provider's unmodulated isotopic LIS (want isotopic-lis) through core/provider's
            ProviderRunner, one point per LIS evaluation. Refused unless lis.gate_declaration names a Gate F
            declaration (format crflux-gate-f/1: {"format", "f1c_state": "merged" | "open" | "blocked",
            "declared_default": null | one of NOISE_TREATMENTS, "f1c_merge_commit", "source"}) with f1c_state merged
            and a declared default, and lis.noise_treatment (recorded in the run configuration and the result) equals
            that default: reason gate-f-closed or noise-treatment-not-default (exit 1; T1-6). While F1C has declared
            nothing, every provider-mode run is refused.

Configuration (JSON): {"status", "lis", "series": [{"name", "measurement" (dataset record with a per-period payload,
a key ending in ":periods"), "species" (a LIS species), "range": [lo, hi] (record axis units, bins fully inside),
"charge_sign" (charge-dependent models), "derive_time_independent" (H2's --derive-time-independent, only where the
source states the quadrature rule)}], "covariance": {"lengths" (H2 lengths file), "scale" (H2 scale factor),
"tau_corr_days": [...]}, "modulation": {"model", "bounds": {tool parameter: [min, max]} applied to every period,
"heliosphere": {period: {...}} (Cholis models), "rigidity_side": "toa" | "lis" (Cholis models)}, "fixed": {name:
value}, "start": {name or tool parameter: value}, "loop": {"edm_tolerance", "inner_edm_tolerance"} (tighter only),
"closure": {...} (synthetic only)}. Closure: {"truth": {every parameter but the nuisances}, "tau_corr_days", "n",
"first", "seed", "start": {...}}: toys y = m(truth) (1 + delta A b_true) + L e, b_true ~ N(0, 1) and e ~ N(0, 1)
from toy_seed(seed, index), C scaled to the truth (relative components x the truth prediction); each toy is fitted
from closure.start (the result records whether that start equals the truth).

Subcommands: fit --input CFG [--out DIR]; closure --input CFG [--out FILE].
Exit codes: 0 ok; 1 not-converged or refused (gate-f-closed, noise-treatment-not-default, lis-range, ...); 2 bad
input or NumPy/SciPy missing (as the other marked hep-statistics scripts); 3 incomplete input. Output: one JSON object with a status key.
Run: python3 <plugin root>/skills/hep-statistics/scripts/modulation_series_fit.py fit --input series.json --out DIR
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
import copy
import json
import math
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
PLUGIN = HERE.parents[2]
sys.path.insert(0, str(PLUGIN))
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(PLUGIN / "skills" / "hep-measurement" / "scripts"))

try:  # --help works without them; main() refuses to run without them
    import numpy as np
    from scipy.interpolate import CubicSpline
    from scipy.linalg import cho_factor, cho_solve, solve_triangular
    from scipy import stats
except ImportError:  # pragma: no cover
    np = None

LABEL = "[General method]"
OUTER_CAP = 50              # card T1: maximum outer iterations
SWEEP_CAP = 20              # card T1: maximum block-coordinate sweeps per outer iteration
MAX_TRIALS = 6              # Levenberg-Marquardt trial steps per outer iteration
INNER_EDM_TOL = 1e-8        # inner (per-period) EDM tolerance of -ln L
V_DIFF_STEP = 1e-5          # central-difference step of the per-period parameters (relative, at least 1e-5 GV)
MIN_TAU_ALTERNATIVES = 3    # T1-3
GAUSS_LEGENDRE_NODES = 8    # per bin, in ln R (as propagation_fit spline-lis)
ACF_MAX_LAG = 10
NOISE_TREATMENTS = ("more-digits", "more-digits-whitened", "response-surface")   # F1C outcome order (§F1C)
GATE_FORMAT = "crflux-gate-f/1"
LIS_SOURCES = ("spline", "provider")
SPECIES_INDEPENDENCE = ("species are independent: no correlation between the records' systematics is modelled "
                        "(an assumption; H2 builds one covariance per record)")
CONFIG_KEYS = {"status", "lis", "series", "covariance", "modulation", "fixed", "start", "loop", "closure"}


def _tools():
    """propagation_fit (N1 spline LIS, names, errors), solar_modulation_models (M1), build_covariance (H2)."""
    import propagation_fit as pf_tool
    import solar_modulation_models as m1
    import build_covariance as h2
    return pf_tool, m1, h2


class SeriesNotConverged(RuntimeError):
    def __init__(self, reason: str, detail: str, **info):
        super().__init__(f"{reason}: {detail}")
        self.reason, self.detail, self.info = reason, detail, info


# --------------------------------------------------------------------------------------------------- LIS sources
class LisCurve:
    """ln J_LIS(R) per GV of one nucleus (charge z, mass number a) as a cubic spline in ln R, never extrapolated."""

    def __init__(self, species, z, a, mass, spline, ln_lo, ln_hi):
        self.species, self.z, self.a, self.mass = species, z, a, mass
        self.spline, self.ln_lo, self.ln_hi = spline, ln_lo, ln_hi

    def ln_flux(self, ln_r):
        pf_tool = _tools()[0]
        if np.min(ln_r) < self.ln_lo - 1e-12 or np.max(ln_r) > self.ln_hi + 1e-12:
            raise pf_tool.FitRefused("lis-range", f"species {self.species}: the LIS is needed at R = "
                                     f"[{math.exp(np.min(ln_r)):.6g}, {math.exp(np.max(ln_r)):.6g}] GV, outside "
                                     f"[{math.exp(self.ln_lo):.6g}, {math.exp(self.ln_hi):.6g}] GV (never extrapolated)")
        return self.spline(ln_r)


class SplineSource:
    """The N1 spline LIS: one LisCurve per species from the knot values; calls counts LIS evaluations."""
    kind = "spline"

    def __init__(self, species_cfg: dict):
        pf_tool = _tools()[0]
        if not isinstance(species_cfg, dict) or not species_cfg:
            raise pf_tool.FitInputError("lis.species is empty")
        self.lis = {s: pf_tool.SplineLIS(s, d.get("z"), d.get("a"), d.get("knots_gv")) for s, d in species_cfg.items()}
        self.names = [n for sp in self.lis.values() for n in sp.names]
        self.bounds = {}
        self.calls = 0

    def evaluate(self, params: dict) -> dict:
        self.calls += 1
        return {s: LisCurve(s, sp.z, sp.a, sp.mass, sp.spline([params[n] for n in sp.names]), sp.x[0], sp.x[-1])
                for s, sp in self.lis.items()}

    def describe(self) -> dict:
        return {"source": "spline", "species": {s: {"z": sp.z, "a": sp.a, "mass_gev": sp.mass,
                                                    "knots_gv": np.exp(sp.x).tolist()} for s, sp in self.lis.items()}}


def check_gate_f(lis_cfg: dict, base: Path) -> dict:
    """T1-6: provider mode only with an open Gate F and the noise treatment F1C declared as its default."""
    pf_tool = _tools()[0]
    ref = lis_cfg.get("gate_declaration")
    if ref is None:
        raise pf_tool.FitRefused("gate-f-closed", "provider mode needs lis.gate_declaration, the Gate F declaration "
                                 f"({GATE_FORMAT}) of the merged F1C; without it Gate F is closed (plan section 0.4)")
    decl = pf_tool._load(ref, base, "lis.gate_declaration")
    if not isinstance(decl, dict) or decl.get("format") != GATE_FORMAT:
        raise pf_tool.FitInputError(f"lis.gate_declaration must have format {GATE_FORMAT!r}")
    state, default = decl.get("f1c_state"), decl.get("declared_default")
    if state not in ("merged", "open", "blocked"):
        raise pf_tool.FitInputError("gate declaration f1c_state must be merged, open or blocked")
    if default is not None and default not in NOISE_TREATMENTS:
        raise pf_tool.FitInputError(f"gate declaration declared_default must be null or one of {list(NOISE_TREATMENTS)}")
    if state != "merged" or default is None:
        raise pf_tool.FitRefused("gate-f-closed", f"F1C is {state} and has declared no default noise treatment "
                                 f"(declared_default {default!r}): every provider-mode run is refused")
    treatment = lis_cfg.get("noise_treatment")
    if treatment != default:
        raise pf_tool.FitRefused("noise-treatment-not-default", f"the run configuration's lis.noise_treatment is "
                                 f"{treatment!r}, not the treatment F1C declared as the default ({default!r})")
    return {"format": GATE_FORMAT, "f1c_state": state, "declared_default": default, "noise_treatment": treatment,
            "f1c_merge_commit": decl.get("f1c_merge_commit")}


class ProviderSource:
    """A cr-provider/1 provider's unmodulated isotopic LIS (want isotopic-lis), one point per evaluation, through
    core/provider's ProviderRunner. Built only after check_gate_f passed. Each LIS species maps to one nuclide."""
    kind = "provider"

    def __init__(self, lis_cfg: dict, base: Path):
        pf_tool = _tools()[0]
        from core.provider.runner import ProviderRunner
        from core.constants.physical import nuclear_mass_gev
        lis_cfg = pf_tool._keys(lis_cfg, ["source", "gate_declaration", "noise_treatment", "registry", "provider",
                                          "provider_version", "transport", "parameters", "nuclides", "observables",
                                          "cache_dir"], "lis")
        self.gate = check_gate_f(lis_cfg, base)
        reg = lis_cfg.get("registry")
        if not isinstance(reg, str):
            raise pf_tool.FitInputError("lis.registry (a provider registry from tools/provider_registry.py) is required")
        params = lis_cfg.get("parameters") or {}
        if not isinstance(params, dict) or not params:
            raise pf_tool.FitInputError("lis.parameters: {name: {\"bounds\": [min, max]}} of the transport point")
        self.names = sorted(params)
        self.bounds = {n: tuple(pf_tool._num(v, f"lis.parameters.{n}.bounds") for v in (params[n].get("bounds") or [])[:2])
                       for n in self.names}
        self.nuclides = {}
        for s, d in (lis_cfg.get("nuclides") or {}).items():
            d = pf_tool._keys(d, ["nuclide", "z", "a"], f"lis.nuclides.{s}")
            self.nuclides[s] = (d.get("nuclide"), int(d.get("z")), int(d.get("a")),
                                nuclear_mass_gev(int(d.get("z")), int(d.get("a"))))
        if not self.nuclides:
            raise pf_tool.FitInputError("lis.nuclides: {species: {nuclide, z, a}} (one nuclide per LIS species)")
        self.request = {"protocol": "cr-provider/1", "provider": lis_cfg.get("provider"),
                        "provider_version": lis_cfg.get("provider_version"), "transport": lis_cfg.get("transport"),
                        "observables": lis_cfg.get("observables"), "want": ["isotopic-lis"]}
        reg_path = Path(reg) if Path(reg).is_absolute() else base / reg
        self.runner = ProviderRunner(str(reg_path), cache_dir=lis_cfg.get("cache_dir"), session="serve")
        self.calls = 0

    def evaluate(self, params: dict) -> dict:
        pf_tool = _tools()[0]
        self.calls += 1
        point = {n: float(params[n]) for n in self.names}
        answer = self.runner.evaluate(dict(self.request, points=[point]))
        res = (answer.get("results") or [None])[0]
        if not isinstance(res, dict) or res.get("status") != "ok":
            raise pf_tool.FitRefused("provider-failed", f"the provider answered {answer.get('status')}: "
                                     f"{(res or {}).get('reason')} {(res or {}).get('detail', '')}"[:300])
        tables = res["isotopic_lis"]["isotopes"]
        out = {}
        for s, (nuc, z, a, mass) in self.nuclides.items():
            t = tables.get(nuc)
            if t is None:
                raise pf_tool.FitRefused("provider-failed", f"no isotopic LIS table for {nuc}")
            ekn, flux = np.asarray(t["ekn"], dtype=float), np.asarray(t["flux"], dtype=float)
            ek = ekn * a
            p = np.sqrt(ek * (ek + 2 * mass))
            r = p / z
            beta = p / (ek + mass)
            flux_r = flux * (z / a) * beta            # dE_kn / dR = (Z / A) beta
            if np.any(flux_r <= 0):
                raise pf_tool.FitRefused("provider-failed", f"{nuc}: non-positive LIS flux")
            lr = np.log(r)
            out[s] = LisCurve(s, z, a, mass, CubicSpline(lr, np.log(flux_r), bc_type="natural"), lr[0], lr[-1])
        return out

    def describe(self) -> dict:
        return {"source": "provider", "provider": self.request["provider"],
                "provider_version": self.request["provider_version"], "gate": self.gate,
                "nuclides": {s: v[0] for s, v in self.nuclides.items()}}

    def close(self):
        self.runner.close()


# --------------------------------------------------------------------------------------------------- data series
def _trim_record(record: dict, lo: float, hi: float, h2) -> tuple:
    """A copy of a per-period record restricted to the bins inside [lo, hi] (every period, every column)."""
    ext = record.get("extension") or {}
    pkey = [k for k in ext if k == "periods" or k.endswith(":periods")]
    if len(pkey) != 1:
        raise h2.InputError("the record has no per-period payload (one key ending in ':periods')")
    periods = ext[pkey[0]]
    edges = periods[0]["data"]["edges"]
    keep = [i for i, (a, b) in enumerate(zip(edges, edges[1:])) if lo <= a and b <= hi]
    if not keep:
        raise h2.InputError(f"no bin inside the range [{lo}, {hi}]")
    trimmed = []
    for per in periods:
        e = per["data"]["edges"]
        if e != edges:
            raise h2.InputError(f"period {per.get('period')}: bin edges differ from the first period")
        q = copy.deepcopy(per)
        q["data"]["edges"] = [e[keep[0]]] + [e[i + 1] for i in keep]
        q["data"]["values"] = [per["data"]["values"][i] for i in keep]
        for u in q["data"].get("uncertainties") or []:
            u["values"] = [u["values"][i] for i in keep]
        for k in list(q):
            if k.endswith(":systematic_total") and isinstance(q[k], list):
                q[k] = [q[k][i] for i in keep]
        trimmed.append(q)
    out = {k: v for k, v in record.items() if k != "extension"}
    out["extension"] = {k: v for k, v in ext.items() if k != pkey[0]}
    out["extension"][pkey[0]] = trimmed
    return out, trimmed


class Series:
    """One species' per-period series: bins inside the range, nodes, H2 covariance per tau, nuisance modes."""

    def __init__(self, entry: dict, base: Path, lis_species, synthetic: bool, lengths, scale: float,
                 eigen_fraction_min: float):
        pf_tool, _, h2 = _tools()
        from core.provider.periods import period_label_problem
        entry = pf_tool._keys(entry, ["name", "measurement", "species", "range", "charge_sign",
                                      "derive_time_independent"], "series[]")
        self.name = entry.get("name")
        if not isinstance(self.name, str) or not self.name:
            raise pf_tool.FitInputError("series[].name is required")
        self.species = entry.get("species")
        if self.species not in lis_species:
            raise pf_tool.FitInputError(f"series {self.name}: species {self.species!r} has no LIS")
        self.charge_sign = entry.get("charge_sign")
        if self.charge_sign is not None and self.charge_sign not in ("pos", "neg"):
            raise pf_tool.FitInputError(f"series {self.name}: charge_sign must be pos or neg")
        record = pf_tool._load(entry.get("measurement"), base, f"series[{self.name}].measurement")
        ext = record.get("extension") or {}
        obs = ext.get("observable") or {}
        if obs.get("quantity") != "differential-flux":
            raise pf_tool.FitRefused("bin-semantics", f"series {self.name}: a differential-flux record is needed")
        var = (obs.get("variables") or [{}])[0]
        if var.get("name") != "rigidity" or var.get("unit") != "GV":
            raise pf_tool.FitInputError(f"series {self.name}: the per-period records are binned in rigidity (GV)")
        rng = entry.get("range")
        if not isinstance(rng, list) or len(rng) != 2:
            raise pf_tool.FitInputError(f"series {self.name}: range [lo, hi] in GV is required")
        lo, hi = (pf_tool._num(v, f"{self.name}.range") for v in rng)
        try:
            self.record, periods = _trim_record(record, lo, hi, h2)
        except h2.InputError as exc:
            raise pf_tool.FitInputError(f"series {self.name}: {exc}") from None
        self.derive = entry.get("derive_time_independent") is True
        self.lengths, self.scale = lengths, scale
        self.eigen_fraction_min = eigen_fraction_min
        self.periods = [q.get("period") for q in periods]
        for lab in self.periods:
            why = period_label_problem(lab, synthetic=synthetic)
            if why:
                raise pf_tool.FitRefused("invalid-period", f"series {self.name}: {why}")
        self.rotations = [q.get("bartels_rotation") for q in periods]
        if len(set(self.periods)) != len(self.periods):
            raise pf_tool.FitInputError(f"series {self.name}: a period appears twice")
        edges = np.asarray(periods[0]["data"]["edges"], dtype=float)
        unit = periods[0]["data"].get("unit", "")
        if not pf_tool._flux_unit_ok(unit, "GV"):
            raise pf_tool.FitInputError(f"series {self.name}: flux unit {unit!r} is not m^-2 sr^-1 s^-1 GV^-1")
        self.edges = edges
        self.y_record = np.array([[pf_tool._num(v, f"{self.name}.values") for v in q["data"]["values"]]
                                  for q in periods])
        if np.any(self.y_record <= 0):
            raise pf_tool.FitInputError(f"series {self.name}: flux values must be positive")
        self.n_periods, self.n_bins = self.y_record.shape
        t, w = np.polynomial.legendre.leggauss(GAUSS_LEGENDRE_NODES)
        la, lb = np.log(edges[:-1]), np.log(edges[1:])
        half = 0.5 * (lb - la)
        self.nodes_r = np.exp(0.5 * (la + lb)[:, None] + half[:, None] * t[None, :])   # bins x nodes (TOA)
        self.weights = half[:, None] * w[None, :] * self.nodes_r / (edges[1:] - edges[:-1])[:, None]
        names = [sp.get("name") for sp in obs.get("species") or [] if isinstance(sp, dict)]
        self.element = [n for n in names if not (isinstance(n, str) and pf_tool.SPLINE_SINGLE_NUCLIDE_SPECIES.match(n))]
        self.labels = list(record.get("status") or []) if isinstance(record.get("status"), list) else []
        self.record_id = ext.get("dataset_id")
        self._cov_cache = {}
        self._nuisances()

    def _build(self, tau: float):
        pf_tool, _, h2 = _tools()
        try:
            res = h2.build_series(self.record, self.lengths, tau, self.scale, None, self.derive)
        except h2.InputError as exc:
            raise pf_tool.FitInputError(f"series {self.name}: {exc}") from None
        return res

    def _nuisances(self):
        """Time-independent nuisances (P23): relative widths delta (periods x bins) and eigenmode columns A."""
        res = self._build(0.0)
        self.components = res["components"]
        self.nuisance_sources = []
        delta_cols, modes = [], []
        for nu in res["nuisances"]:
            sig = np.array([nu["sigma_per_period"][p] for p in self.periods], dtype=float)
            rel = sig / self.y_record
            corr = np.asarray(nu["energy_correlation"], dtype=float)
            vals, vecs = np.linalg.eigh(0.5 * (corr + corr.T))
            order = np.argsort(vals)[::-1]
            vals, vecs = vals[order], vecs[:, order]
            keep = vals >= self.eigen_fraction_min * vals[0]
            self.nuisance_sources.append({"name": nu["name"], "derived": nu["derived"], "energy_length": nu["energy_length"],
                                          "modes": int(keep.sum()),
                                          "dropped_variance_fraction": float(np.clip(vals[~keep], 0, None).sum() / vals.sum())})
            delta_cols.append(rel)
            modes.append(vecs[:, keep] * np.sqrt(vals[keep])[None, :])
        self.delta = delta_cols            # list per source of periods x bins
        self.modes = modes                 # list per source of bins x n_modes
        self.n_nuisances = sum(a.shape[1] for a in modes)
        self.nuisance_names = [f"{self.name}_{src['name']}_mode_{j}"
                               for src, a in zip(self.nuisance_sources, modes) for j in range(a.shape[1])]

    def covariance(self, tau: float) -> np.ndarray:
        """C_stat + C_tdep(tau) of H2 over (period, bin) pairs, absolute (record units)."""
        if tau not in self._cov_cache:
            self._cov_cache = {tau: self._build(tau)["matrix"]}   # keep one tau at a time (memory)
        return self._cov_cache[tau]

    def nuisance_factor(self, b) -> np.ndarray:
        """1 + sum_k delta_k (A_k b_k) per period and bin."""
        out = np.ones_like(self.y_record)
        j = 0
        for rel, a in zip(self.delta, self.modes):
            out = out + rel * (a @ b[j:j + a.shape[1]])[None, :]
            j += a.shape[1]
        return out

    def nuisance_jacobian(self, base_mean) -> np.ndarray:
        """d m / d b: (periods x bins) x n_nuisances, flattened rows."""
        cols = []
        for rel, a in zip(self.delta, self.modes):
            for j in range(a.shape[1]):
                cols.append((base_mean * rel * a[:, j][None, :]).ravel())
        return np.array(cols).T if cols else np.zeros((base_mean.size, 0))


def toa_flux(curve: LisCurve, r_nodes, phi_eff):
    """Force field at the TOA nodes (any shape) with phi_eff broadcast to it."""
    m, z = curve.mass, curve.z
    p = r_nodes * z
    ek = np.sqrt(p * p + m * m) - m
    ek2 = ek + z * phi_eff
    r2 = np.sqrt(ek2 * (ek2 + 2 * m)) / z
    beta = np.sqrt(ek * (ek + 2 * m)) / (ek + m)
    beta2 = np.sqrt(ek2 * (ek2 + 2 * m)) / (ek2 + m)
    jac = ek * (ek + 2 * m) / (ek2 * (ek2 + 2 * m))
    return jac * beta / beta2 * np.exp(curve.ln_flux(np.log(r2)))


# --------------------------------------------------------------------------------------------------- the model
class SeriesModel:
    def __init__(self, cfg: dict, base: Path):
        pf_tool, m1, h2 = _tools()
        cfg = pf_tool._keys(cfg, sorted(CONFIG_KEYS), "configuration")
        self.status = cfg.get("status")
        synthetic = self.status == "synthetic"
        lis_cfg = cfg.get("lis") or {}
        src = lis_cfg.get("source")
        if src not in LIS_SOURCES:
            raise pf_tool.FitInputError(f"lis.source must be one of {list(LIS_SOURCES)}")
        if src == "provider":
            self.source = ProviderSource(lis_cfg, base)      # check_gate_f first (T1-6)
            lis_species = self.source.nuclides
        else:
            pf_tool._keys(lis_cfg, ["source", "species"], "lis (spline)")
            self.source = SplineSource(lis_cfg.get("species"))
            lis_species = self.source.lis
        cov_cfg = pf_tool._keys(cfg.get("covariance") or {}, ["lengths", "scale", "tau_corr_days"], "covariance")
        lpath = cov_cfg.get("lengths")
        if not isinstance(lpath, str):
            raise pf_tool.FitInputError("covariance.lengths (the H2 lengths file) is required")
        lpath = Path(lpath) if Path(lpath).is_absolute() else base / lpath
        try:
            ldoc = h2.load_json(lpath)
            lengths = h2.Lengths(ldoc, lpath.name)
        except h2.InputError as exc:
            raise pf_tool.FitInputError(f"covariance.lengths: {exc}") from None
        rule = (ldoc.get("nuisance_prior_rule") or {}).get("eigen_fraction_min")
        if not isinstance(rule, (int, float)) or not 0 < rule < 1:
            raise pf_tool.FitInputError("the lengths file needs nuisance_prior_rule.eigen_fraction_min (H2)")
        self.lengths_file = {"path": lpath.name, "sha256": h2.file_sha256(lpath), "eigen_fraction_min": rule}
        self.scale = pf_tool._num(cov_cfg.get("scale", 1.0), "covariance.scale")
        self.taus = [pf_tool._num(t, "covariance.tau_corr_days") for t in cov_cfg.get("tau_corr_days") or []]
        if any(t < 0 for t in self.taus):
            raise pf_tool.FitInputError("covariance.tau_corr_days must be >= 0")
        self.series = [Series(e, base, lis_species, synthetic, lengths, self.scale, rule) for e in cfg.get("series") or []]
        if not self.series:
            raise pf_tool.FitInputError("series is empty")
        if len({s.name for s in self.series}) != len(self.series):
            raise pf_tool.FitInputError("series names must be distinct")
        # period grid: union of the series' periods, ordered by Bartels rotation; per-series mask
        rot = {}
        for s in self.series:
            for lab, br in zip(s.periods, s.rotations):
                if rot.setdefault(lab, br) != br:
                    raise pf_tool.FitInputError(f"period {lab} has two rotation numbers")
        self.grid = sorted(rot, key=lambda lab: (rot[lab], lab))
        self.rotation = rot
        gi = {lab: g for g, lab in enumerate(self.grid)}
        for s in self.series:
            s.grid_index = np.array([gi[lab] for lab in s.periods])
            s.missing = [lab for lab in self.grid if lab not in set(s.periods)]
        self._modulation(cfg.get("modulation") or {}, m1, pf_tool)
        self._parameters(cfg, pf_tool)
        loop = pf_tool._keys(cfg.get("loop") or {}, ["edm_tolerance", "inner_edm_tolerance"], "loop")
        self.edm_tol = pf_tool._num(loop.get("edm_tolerance", pf_tool.EDM_TOL_BASE), "loop.edm_tolerance")
        self.inner_tol = pf_tool._num(loop.get("inner_edm_tolerance", INNER_EDM_TOL), "loop.inner_edm_tolerance")
        if not 0 <= self.edm_tol <= pf_tool.EDM_TOL_BASE or not 0 <= self.inner_tol <= INNER_EDM_TOL:
            raise pf_tool.FitInputError(f"loop tolerances may only be tightened: edm_tolerance in [0, "
                                        f"{pf_tool.EDM_TOL_BASE}], inner_edm_tolerance in [0, {INNER_EDM_TOL}]")
        self.labels = sorted({lab for s in self.series for lab in s.labels} | ({"synthetic"} if synthetic else set())
                             | ({pf_tool.SINGLE_NUCLIDE_LABEL} if any(s.element for s in self.series) else set()))
        self.approximations = [{"label": pf_tool.SINGLE_NUCLIDE_LABEL, "series": s.name, "record_species": s.element,
                                "modelled_as": f"Z = {lis_species_z(self, s)}"} for s in self.series if s.element]

    # ---- modulation model (M1)
    def _modulation(self, spec: dict, m1, pf_tool):
        spec = pf_tool._keys(spec, ["model", "bounds", "heliosphere", "rigidity_side"], "modulation")
        self.model = spec.get("model", pf_tool.FORCE_FIELD_MODEL)
        if self.model not in m1.MODELS:
            raise pf_tool.FitInputError(f"modulation.model must be one of {sorted(m1.MODELS)}")
        decl = m1.MODELS[self.model]
        self.charge_dependent = decl["charge_dependent"]
        helio = spec.get("heliosphere") or {}
        need = pf_tool.HELIOSPHERE_INPUTS.get(self.model, ())
        self.helio = {}
        for lab in self.grid:
            h = helio.get(lab) or {}
            miss = [k for k in need if h.get(k) is None]
            if miss:
                raise pf_tool.FitIncomplete(f"modulation.heliosphere.{lab} needs {miss} for {self.model}", [lab])
            self.helio[lab] = {k: h[k] for k in need}
        self.rigidity_side = spec.get("rigidity_side")
        if self.charge_dependent:
            if self.rigidity_side not in m1.RIGIDITY_SIDES:
                raise pf_tool.FitInputError(f"modulation.rigidity_side must be one of {list(m1.RIGIDITY_SIDES)} for "
                                            f"{self.model} (where R and beta are read is a model alternative, M1)")
            for s in self.series:
                if s.charge_sign is None:
                    raise pf_tool.FitInputError(f"series {s.name}: charge_sign is required for {self.model}")
        elif self.rigidity_side is not None:
            raise pf_tool.FitInputError(f"modulation.rigidity_side is only for the Cholis models, not {self.model}")
        drifting = set()
        if "polarity" in need:
            for s in self.series:
                for lab in s.periods:
                    if pf_tool.drift_sign(self.helio[lab]["polarity"]) == s.charge_sign:
                        drifting.add(lab)
        self.drifting = drifting
        # per-period slots (tool parameter -> name per period) and global names
        self.bindings = {lab: pf_tool.fit_side_bindings(self.model, lab, self.helio.get(lab), lab in drifting)
                         for lab in self.grid}
        self.tool_params = list(decl["parameters"])
        self.slots = [t for t in self.tool_params
                      if any(isinstance(bind.get(t), str) and f"_{lab}_" in bind[t] for lab, bind in self.bindings.items())]
        self.global_tool = [t for t in self.tool_params if t not in self.slots]
        self.global_names = sorted({b[t] for b in self.bindings.values() for t in self.global_tool
                                    if isinstance(b.get(t), str)})
        bounds = spec.get("bounds") or {}
        unknown = set(bounds) - set(self.tool_params)
        if unknown:
            raise pf_tool.FitInputError(f"modulation.bounds names no parameter of {self.model}: {sorted(unknown)}")
        self.tool_bounds = {}
        for t in self.tool_params:
            b = bounds.get(t)
            if not isinstance(b, list) or len(b) != 2:
                raise pf_tool.FitInputError(f"modulation.bounds.{t} = [min, max] (GV) is required (the card gives none)")
            lo, hi = (pf_tool._num(v, f"modulation.bounds.{t}") for v in b)
            if not 0 <= lo < hi:
                raise pf_tool.FitInputError(f"modulation.bounds.{t} must satisfy 0 <= min < max")
            self.tool_bounds[t] = (lo, hi)
        self.unconstrained = pf_tool.unconstrained_parameters(self.model, self.helio, _SignView(self.series))

    def period_name(self, g: int, slot: str):
        v = self.bindings[self.grid[g]].get(slot)
        return v if isinstance(v, str) else None

    # ---- parameter layout
    def _parameters(self, cfg: dict, pf_tool):
        nslot = len(self.slots)
        self.vnames = np.full((len(self.grid), nslot), None, dtype=object)
        for g in range(len(self.grid)):
            for j, t in enumerate(self.slots):
                self.vnames[g, j] = self.period_name(g, t)
        all_v = [n for n in self.vnames.ravel() if n]
        self.nuisance_names = [n for s in self.series for n in s.nuisance_names]
        self.all_names = list(self.source.names) + self.global_names + all_v + self.nuisance_names
        if len(set(self.all_names)) != len(self.all_names):
            raise pf_tool.FitInputError("two parameters share a name")
        fixed = cfg.get("fixed") or {}
        unknown = set(fixed) - set(self.all_names)
        if unknown:
            raise pf_tool.FitInputError(f"fixed names unknown parameters {sorted(unknown)}")
        self.fixed = {k: pf_tool._num(v, f"fixed.{k}") for k, v in fixed.items()}
        loose = sorted(set(self.unconstrained) - set(self.fixed))
        if loose:
            raise pf_tool.FitRefused("modulation-parameter-unconstrained",
                                     f"{loose} would be fitted, but no series has qA < 0 in any period, so they do not "
                                     f"enter the {self.model} prediction: fix them instead")
        self.u_lis = [n for n in self.source.names if n not in self.fixed]
        self.u_glob = [n for n in self.global_names if n not in self.fixed]
        self.u_nu = [n for n in self.nuisance_names if n not in self.fixed]
        self.u_names = self.u_lis + self.u_glob + self.u_nu
        self.v_active = np.array([[bool(self.vnames[g, j]) and self.vnames[g, j] not in self.fixed
                                   for j in range(nslot)] for g in range(len(self.grid))], dtype=bool).reshape(
            len(self.grid), nslot)
        self.v_index = [(g, j) for g in range(len(self.grid)) for j in range(nslot) if self.v_active[g, j]]
        self.v_names = [self.vnames[g, j] for g, j in self.v_index]
        self.names = self.u_names + self.v_names

    def bounds_of(self, name: str):
        if name in self.source.bounds:
            return self.source.bounds[name]
        for t in self.tool_params:
            if name in self.global_names and any(b.get(t) == name for b in self.bindings.values()):
                return self.tool_bounds[t]
        return (-np.inf, np.inf)

    def u_bounds(self):
        b = [self.bounds_of(n) for n in self.u_names]
        return np.array([x[0] for x in b], dtype=float), np.array([x[1] for x in b], dtype=float)

    def v_bounds(self):
        lo = np.array([self.tool_bounds[self.slots[j]][0] for _, j in self.v_index], dtype=float)
        hi = np.array([self.tool_bounds[self.slots[j]][1] for _, j in self.v_index], dtype=float)
        return lo, hi

    # ---- packing
    def unpack(self, params: dict):
        """(lis params dict, global dict, V array grid x slots, b vector) from a full name -> value dict."""
        V = np.zeros(self.vnames.shape)
        for g in range(V.shape[0]):
            for j in range(V.shape[1]):
                n = self.vnames[g, j]
                V[g, j] = params[n] if n else 0.0      # an absent drift amplitude is 0 (H(-qA) = 0)
        b = np.array([params[n] for n in self.nuisance_names], dtype=float)
        return ({n: params[n] for n in self.source.names}, {n: params[n] for n in self.global_names}, V, b)

    # ---- predictions
    def phi_eff(self, s: Series, curve: LisCurve, V, glob: dict, rows=None):
        """phi_eff per (period, bin, node) of series s (rows: indices into the series' periods)."""
        _, m1, _ = _tools()
        rows = np.arange(s.n_periods) if rows is None else np.asarray(rows)
        gidx = s.grid_index[rows]
        if self.model == "force-field":
            return V[gidx, 0][:, None, None]
        out = np.empty((rows.size,) + s.nodes_r.shape)
        p = s.nodes_r * curve.z
        ek = np.sqrt(p * p + curve.mass ** 2) - curve.mass
        for k, g in enumerate(gidx):
            lab = self.grid[g]
            params = {}
            for t in self.tool_params:
                name = self.bindings[lab].get(t)
                params[t] = (V[g, self.slots.index(t)] if t in self.slots else glob[name]) if isinstance(name, str) else 0.0
            inputs = dict(self.helio[lab])
            if self.charge_dependent:
                inputs.update(charge_sign=s.charge_sign, rigidity_side=self.rigidity_side)
            for idx in np.ndindex(ek.shape):
                out[(k,) + idx] = m1.solve_phi(self.model, params, float(ek[idx]), curve.mass, curve.z, inputs)[0]
        return out

    def base_mean(self, s: Series, curves: dict, V, glob: dict, rows=None):
        """Bin averages of the modulated LIS (periods x bins), without the nuisance factor."""
        curve = curves[s.species]
        phi = self.phi_eff(s, curve, V, glob, rows)
        flux = toa_flux(curve, s.nodes_r[None, :, :], phi)
        return (flux * s.weights[None, :, :]).sum(axis=2)

    def nu_slices(self):
        out, j = [], 0
        for s in self.series:
            out.append(slice(j, j + s.n_nuisances))
            j += s.n_nuisances
        return out

    def validity(self, curves: dict, V, glob: dict) -> dict:
        """M1 notes at the fitted point: nodes read below R0 (Cholis) and outside-validated-species."""
        _, m1, _ = _tools()
        if self.model == "force-field":
            return {}
        out = {}
        for s in self.series:
            curve = curves[s.species]
            note = {"nodes": int(s.n_periods * s.nodes_r.size)}
            if self.model == "energy-dependent-ff":
                outside = curve.z != 1 or abs(curve.mass / m1.PROTON_MASS_GEV - 1) > 1e-3
                note["outside-validated-species"] = bool(outside)
            if self.charge_dependent:
                r0 = glob.get("R0_mod_gv")
                below = 0
                if r0 is not None:
                    phi = self.phi_eff(s, curve, V, glob)
                    p = s.nodes_r * curve.z
                    ek = np.sqrt(p * p + curve.mass ** 2) - curve.mass
                    ek_read = ek[None] + (curve.z * phi if self.rigidity_side == "lis" else 0.0)
                    r_read = np.sqrt(ek_read * (ek_read + 2 * curve.mass)) / curve.z
                    below = int((r_read < r0).sum())
                note["below-R0"] = below
            out[s.name] = note
        return out


class _SignView:
    """Adapter for propagation_fit.unconstrained_parameters: one item per (series, period) with period and sign."""

    def __init__(self, series):
        self.items = [type("Term", (), {"period": lab, "charge_sign": s.charge_sign})() for s in series
                      for lab in s.periods]

    def __iter__(self):
        return iter(self.items)


def lis_species_z(model, s):
    src = model.source
    if isinstance(src, SplineSource):
        sp = src.lis[s.species]
        return f"{sp.z}, A = {sp.a}"
    return f"{src.nuclides[s.species][1]}, A = {src.nuclides[s.species][2]}"


# --------------------------------------------------------------------------------------------------- the fitter
class Fitter:
    """Outer LM over u with the per-period parameters profiled by block-coordinate sweeps (section 1)."""

    def __init__(self, model: SeriesModel, tau: float, ys: list, weights: list):
        self.m = model
        self.tau = tau
        self.ys = [y.ravel() for y in ys]
        self.W = [w for w, _ in weights]
        self.L = [chol for _, chol in weights]
        self.rows = []        # per series, per grid period: row slice indices (bins)
        for s in model.series:
            nb = s.n_bins
            self.rows.append({int(g): np.arange(k * nb, (k + 1) * nb) for k, g in enumerate(s.grid_index)})
        self.calls_per_outer = []
        self.sweeps_per_outer = []

    # ---- state helpers
    def evaluate_lis(self, lis_params):
        return self.m.source.evaluate(lis_params)

    def means(self, curves, V, glob, b):
        out = []
        for s, sl in zip(self.m.series, self.m.nu_slices()):
            base = self.m.base_mean(s, curves, V, glob)
            out.append((base * s.nuisance_factor(b[sl])).ravel())
        return out

    def nll(self, mus, b):
        val = 0.5 * float(b @ b)
        for y, mu, w in zip(self.ys, mus, self.W):
            r = y - mu
            val += 0.5 * float(r @ w @ r)
        return val

    def delta_nll(self, mus_old, mus_new, b_old, b_new):
        """-ln L(new) - -ln L(old), without the cancellation of two large numbers."""
        d = 0.5 * float((b_new - b_old) @ (b_new + b_old))
        for y, m0, m1_, w in zip(self.ys, mus_old, mus_new, self.W):
            r0, r1 = y - m0, y - m1_
            d += 0.5 * float((r1 - r0) @ w @ (r1 + r0))
        return d

    # ---- per-period Jacobian (block sparse)
    def _v_steps(self, V):
        """Central-difference points per active (g, j): V - h and V + h clipped to the bounds (one-sided at a bound).
        Central differences, not forward ones: a forward-difference Jacobian error O(h) times the large whitened
        residual C^-1 r sets a floor on the inner EDM near 1e-8 (pilot T1-r1, toys 4, 16 and 23)."""
        m = self.m
        lo, hi = m.v_bounds()
        down, up = V.copy(), V.copy()
        for (g, j), a, z in zip(m.v_index, lo, hi):
            h = V_DIFF_STEP * max(1.0, abs(V[g, j]))
            down[g, j] = max(a, V[g, j] - h)
            up[g, j] = min(z, V[g, j] + h)
        return down, up

    def v_jacobian(self, curves, V, glob, b, mus):
        """d m / d V[g, j] for every active (g, j): per series, an array slot x periods x bins (rows of each period).
        Each slot is differenced for every period at once: a period's parameters move only its own rows."""
        m = self.m
        down, up = self._v_steps(V)
        out = []
        for s, sl in zip(m.series, m.nu_slices()):
            fac = s.nuisance_factor(b[sl])
            per = []
            for j in range(V.shape[1]):
                v_below, v_above = V.copy(), V.copy()
                v_below[:, j], v_above[:, j] = down[:, j], up[:, j]
                width = (up[s.grid_index, j] - down[s.grid_index, j])[:, None]
                with np.errstate(divide="ignore", invalid="ignore"):
                    d = (m.base_mean(s, curves, v_above, glob) - m.base_mean(s, curves, v_below, glob)) * fac / width
                d[~m.v_active[s.grid_index, j]] = 0.0
                per.append(np.nan_to_num(d))
            out.append(np.array(per))
        return out

    def v_system(self, Jv, mus):
        """g_v (gradient of -ln L), H_vv (Gauss-Newton), W J_v per series, for the active per-period parameters."""
        m = self.m
        nv = len(m.v_index)
        col = {gj: k for k, gj in enumerate(m.v_index)}
        g = np.zeros(nv)
        H = np.zeros((nv, nv))
        WJ = []
        for si, (s, jac, mu, w, y) in enumerate(zip(m.series, Jv, mus, self.W, self.ys)):
            z = w @ (y - mu)
            wj = np.zeros((s.n_periods * s.n_bins, nv))
            cols, blocks = [], []
            for k, gi in enumerate(s.grid_index):
                rows = self.rows[si][int(gi)]
                for j in range(jac.shape[0]):
                    c = col.get((int(gi), j))
                    if c is None:
                        continue
                    d = jac[j, k]
                    wj[:, c] = w[:, rows] @ d
                    g[c] -= d @ z[rows]
                    cols.append(c)
                    blocks.append((rows, d))
            for c, (rows, d) in zip(cols, blocks):
                H[c, :] += d @ wj[rows, :]
            WJ.append(wj)
        return g, 0.5 * (H + H.T), WJ

    @staticmethod
    def edm(g, H):
        try:
            fac = cho_factor(H, lower=True)
        except np.linalg.LinAlgError:
            return math.inf, None
        step = -cho_solve(fac, g)
        return float(-0.5 * g @ step), step

    def _project(self, x, lo, hi):
        return np.minimum(np.maximum(x, lo), hi)

    def set_v(self, V, vec):
        V = V.copy()
        for (g, j), val in zip(self.m.v_index, vec):
            V[g, j] = val
        return V

    def get_v(self, V):
        return np.array([V[g, j] for g, j in self.m.v_index])

    # ---- inner loop
    def profile(self, curves, V, glob, b):
        """Minimize over the per-period parameters given the LIS and the outer parameters (at most SWEEP_CAP sweeps)."""
        m = self.m
        lo, hi = m.v_bounds()
        mus = self.means(curves, V, glob, b)
        if not m.v_index:
            return V, mus, 0
        for sweep in range(1, SWEEP_CAP + 1):
            Jv = self.v_jacobian(curves, V, glob, b, mus)
            g, H, _ = self.v_system(Jv, mus)
            free = self._free(self.get_v(V), g, lo, hi)
            edm_v, _ = self.edm(g[free], H[np.ix_(free, free)])
            if edm_v <= m.inner_tol:
                return V, mus, sweep
            V, mus = self._joint_step(curves, V, glob, b, mus, g, H, free, lo, hi)
            V, mus = self._bcd_pass(curves, V, glob, b, mus, lo, hi)
        raise SeriesNotConverged("sweep-cap", f"the per-period profiling did not converge in {SWEEP_CAP} sweeps "
                                 f"(inner EDM {edm_v:.3g} > {m.inner_tol:g})", sweeps=SWEEP_CAP)

    @staticmethod
    def _free(x, g, lo, hi):
        """Coordinates not held at a bound by a gradient pointing outward."""
        at_lo = (x <= lo + 1e-12) & (g > 0)
        at_hi = (x >= hi - 1e-12) & (g < 0)
        return np.flatnonzero(~(at_lo | at_hi))

    def _joint_step(self, curves, V, glob, b, mus, g, H, free, lo, hi):
        if free.size == 0:
            return V, mus
        try:
            fac = cho_factor(H[np.ix_(free, free)], lower=True)
        except np.linalg.LinAlgError:
            return V, mus
        x = self.get_v(V)
        step = np.zeros_like(x)
        step[free] = -cho_solve(fac, g[free])
        for _ in range(10):
            Vn = self.set_v(V, self._project(x + step, lo, hi))
            musn = self.means(curves, Vn, glob, b)
            if self.delta_nll(mus, musn, b, b) <= 0:
                return Vn, musn
            step *= 0.5
        return V, mus

    def _bcd_pass(self, curves, V, glob, b, mus, lo, hi):
        """One bounded Gauss-Newton step per period against the full C^-1 (coupled periods see each other)."""
        m = self.m
        mus = [mu.copy() for mu in mus]
        zs = [w @ (y - mu) for w, y, mu in zip(self.W, self.ys, mus)]
        col = {gj: k for k, gj in enumerate(m.v_index)}
        slices = m.nu_slices()
        for g in range(len(m.grid)):
            js = [j for j in range(V.shape[1]) if (g, j) in col]
            if not js:
                continue
            parts = []                      # (series index, row in series, rows, base row)
            for si, s in enumerate(m.series):
                k = np.flatnonzero(s.grid_index == g)
                if k.size:
                    parts.append((si, int(k[0]), self.rows[si][g]))
            grad = np.zeros(len(js))
            hess = np.zeros((len(js), len(js)))
            jac = {}
            for si, k, rows in parts:
                s = m.series[si]
                fac = s.nuisance_factor(b[slices[si]])[k]
                d = []
                for j in js:
                    h = V_DIFF_STEP * max(1.0, abs(V[g, j]))
                    a, z = max(lo[col[(g, j)]], V[g, j] - h), min(hi[col[(g, j)]], V[g, j] + h)
                    below, above = V.copy(), V.copy()
                    below[g, j], above[g, j] = a, z
                    d.append((m.base_mean(s, curves, above, glob, rows=[k])[0]
                              - m.base_mean(s, curves, below, glob, rows=[k])[0]) * fac / (z - a))
                d = np.array(d)                       # slots x bins
                jac[si] = d
                wrr = self.W[si][np.ix_(rows, rows)]
                grad -= d @ zs[si][rows]
                hess += d @ wrr @ d.T
            x = np.array([V[g, j] for j in js])
            lo_g = np.array([lo[col[(g, j)]] for j in js])
            hi_g = np.array([hi[col[(g, j)]] for j in js])
            try:
                step = -np.linalg.solve(hess, grad)
            except np.linalg.LinAlgError:
                continue
            for _ in range(5):
                xn = self._project(x + step, lo_g, hi_g)
                Vn = V.copy()
                for j, val in zip(js, xn):
                    Vn[g, j] = val
                change, new_rows = 0.0, []
                for si, k, rows in parts:
                    s = m.series[si]
                    fac = s.nuisance_factor(b[slices[si]])[k]
                    nr = m.base_mean(s, curves, Vn, glob, rows=[k])[0] * fac
                    dr = mus[si][rows] - nr            # change of the residual y - mu on these rows
                    wrr = self.W[si][np.ix_(rows, rows)]
                    change += float(dr @ zs[si][rows]) + 0.5 * float(dr @ wrr @ dr)
                    new_rows.append((si, rows, nr, dr))
                if change <= 0:
                    V = Vn
                    for si, rows, nr, dr in new_rows:
                        mus[si][rows] = nr
                        zs[si] += self.W[si][:, rows] @ dr
                    break
                step *= 0.5
        return V, mus

    # ---- outer loop
    def u_jacobian(self, lis_p, glob, V, b, curves, mus):
        """d m / d u per series (rows x n_u): LIS columns by forward differences (one LIS evaluation each), global
        modulation columns by forward differences, nuisance columns analytic."""
        m = self.m
        cols = [[] for _ in m.series]
        for n in m.u_lis:
            h = 1e-6 * max(1.0, abs(lis_p[n]))
            lo, hi = m.bounds_of(n)
            h = h if lis_p[n] + h <= hi else -h
            cp = self.evaluate_lis(dict(lis_p, **{n: lis_p[n] + h}))
            for si, mu in enumerate(self.means(cp, V, glob, b)):
                cols[si].append((mu - mus[si]) / h)
        for n in m.u_glob:
            h = 1e-6 * max(1.0, abs(glob[n]))
            lo, hi = m.bounds_of(n)
            h = h if glob[n] + h <= hi else -h
            for si, mu in enumerate(self.means(curves, V, dict(glob, **{n: glob[n] + h}), b)):
                cols[si].append((mu - mus[si]) / h)
        out = []
        for si, (s, sl) in enumerate(zip(m.series, m.nu_slices())):
            base = m.base_mean(s, curves, V, glob)
            jn = s.nuisance_jacobian(base)
            full = np.zeros((mus[si].size, len(m.u_names)))
            n_dense = len(m.u_lis) + len(m.u_glob)
            if cols[si]:
                full[:, :n_dense] = np.array(cols[si]).T
            for k, n in enumerate(s.nuisance_names):
                if n in m.u_nu:
                    full[:, m.u_names.index(n)] = jn[:, k]
            out.append(full)
        return out

    def full_system(self, Ju, Jv, mus, b):
        """Gradient and Gauss-Newton Hessian of -ln L in (u, v), with the nuisance prior."""
        m = self.m
        nu = len(m.u_names)
        gv, Hvv, WJv = self.v_system(Jv, mus) if m.v_index else (np.zeros(0), np.zeros((0, 0)), None)
        gu = np.zeros(nu)
        Huu = np.zeros((nu, nu))
        Huv = np.zeros((nu, len(m.v_index)))
        for si, (ju, mu, w, y) in enumerate(zip(Ju, mus, self.W, self.ys)):
            wju = w @ ju
            gu -= wju.T @ (y - mu)
            Huu += ju.T @ wju
            if m.v_index:
                Huv += ju.T @ WJv[si]
        bidx = [m.u_names.index(n) for n in m.u_nu]
        bvals = np.array([b[m.nuisance_names.index(n)] for n in m.u_nu])
        gu[bidx] += bvals
        Huu[bidx, bidx] += 1.0
        return gu, 0.5 * (Huu + Huu.T), Huv, gv, Hvv

    def fit(self, start: dict) -> dict:
        m = self.m
        params = dict(start)
        lis_p, glob, V, b = m.unpack(params)
        ulo, uhi = m.u_bounds()
        calls0 = m.source.calls
        curves = self.evaluate_lis(lis_p)
        V, mus, sweeps = self.profile(curves, V, glob, b)
        nll = self.nll(mus, b)
        lam = 1e-3
        u_vec = lambda: np.array([lis_p.get(n, glob.get(n)) if n not in m.nuisance_names  # noqa: E731
                                  else b[m.nuisance_names.index(n)] for n in m.u_names], dtype=float)
        history = []
        converged_outer = False
        for it in range(1, OUTER_CAP + 1):
            c_start = m.source.calls
            Ju = self.u_jacobian(lis_p, glob, V, b, curves, mus)
            Jv = self.v_jacobian(curves, V, glob, b, mus) if m.v_index else None
            gu, Huu, Huv, gv, Hvv = self.full_system(Ju, Jv, mus, b)
            if m.v_index:
                try:
                    fv = cho_factor(Hvv, lower=True)
                    Hp = Huu - Huv @ cho_solve(fv, Huv.T)
                    gp = gu - Huv @ cho_solve(fv, gv)
                except np.linalg.LinAlgError:
                    raise SeriesNotConverged("singular-inner-hessian", "the per-period Hessian is not positive "
                                             "definite", iterations=it, chi2=2 * nll)
            else:
                Hp, gp = Huu, gu
            free = self._free(u_vec(), gp, ulo, uhi)
            edm_p, _ = self.edm(gp[free], Hp[np.ix_(free, free)]) if free.size else (0.0, None)
            history.append({"iteration": it, "nll": nll, "edm_profiled": edm_p})
            if edm_p <= m.edm_tol:
                self.calls_per_outer.append(m.source.calls - c_start)
                self.sweeps_per_outer.append(sweeps)
                converged_outer = True
                break
            accepted = False
            for _ in range(MAX_TRIALS):
                A = Hp[np.ix_(free, free)] + lam * np.diag(np.diag(Hp[np.ix_(free, free)]))
                try:
                    stp = np.zeros(len(m.u_names))
                    stp[free] = -np.linalg.solve(A, gp[free])
                except np.linalg.LinAlgError:
                    lam *= 4
                    continue
                un = self._project(u_vec() + stp, ulo, uhi)
                p_new = dict(lis_p)
                p_new.update(glob)
                for n, val in zip(m.u_names, un):
                    p_new[n] = val
                lis_n = {n: p_new[n] for n in m.source.names}
                glob_n = {n: p_new.get(n, glob.get(n)) for n in m.global_names}
                b_n = b.copy()
                for n in m.u_nu:
                    b_n[m.nuisance_names.index(n)] = p_new[n]
                curves_n = self.evaluate_lis(lis_n) if any(lis_n[n] != lis_p[n] for n in m.u_lis) else curves
                V_guess = V
                if m.v_index:
                    dv = -cho_solve(fv, Huv.T @ (un - u_vec()))
                    lo, hi = m.v_bounds()
                    V_guess = self.set_v(V, self._project(self.get_v(V) + dv, lo, hi))
                V_n, mus_n, sw = self.profile(curves_n, V_guess, glob_n, b_n)
                d = self.delta_nll(mus, mus_n, b, b_n)
                if d <= 0:
                    lis_p, glob, V, b, curves, mus, sweeps = lis_n, glob_n, V_n, b_n, curves_n, mus_n, sw
                    nll += d
                    lam = max(lam / 3, 1e-9)
                    accepted = True
                    break
                lam *= 4
            self.calls_per_outer.append(m.source.calls - c_start)
            self.sweeps_per_outer.append(sweeps)
            history[-1]["accepted"] = accepted
        if not converged_outer:
            raise SeriesNotConverged("outer-iteration-cap", f"the outer loop did not converge in {OUTER_CAP} "
                                     f"iterations (profiled EDM {edm_p:.3g} > {m.edm_tol:g})",
                                     iterations=OUTER_CAP, chi2=2 * nll, history=history[-3:])
        result = self._confirm(lis_p, glob, V, b, curves, mus, nll, ulo, uhi)
        result.update(outer_iterations=len(history), lis_calls_total=m.source.calls - calls0,
                      lis_calls_per_outer_iteration=list(self.calls_per_outer),
                      sweeps_per_outer_iteration=list(self.sweeps_per_outer), history=history)
        return result

    def _confirm(self, lis_p, glob, V, b, curves, mus, nll, ulo, uhi):
        """The global Newton step on (u, v): confirm, take it if it lowers -ln L, and the full covariance."""
        m = self.m
        v_below, v_above = m.v_bounds()

        def system(lis_p, glob, V, b, curves, mus):
            Ju = self.u_jacobian(lis_p, glob, V, b, curves, mus)
            Jv = self.v_jacobian(curves, V, glob, b, mus) if m.v_index else None
            gu, Huu, Huv, gv, Hvv = self.full_system(Ju, Jv, mus, b)
            g = np.concatenate([gu, gv])
            H = np.block([[Huu, Huv], [Huv.T, Hvv]]) if m.v_index else Huu
            return g, H

        def vec(lis_p, glob, V, b):
            u = [lis_p.get(n, glob.get(n)) if n not in m.nuisance_names else b[m.nuisance_names.index(n)]
                 for n in m.u_names]
            return np.concatenate([np.array(u, dtype=float), self.get_v(V)])

        lo = np.concatenate([ulo, v_below])
        hi = np.concatenate([uhi, v_above])
        g, H = system(lis_p, glob, V, b, curves, mus)
        x = vec(lis_p, glob, V, b)
        edm0, step = self.edm(g, H)
        took = False
        if step is not None and edm0 > 0:
            xn = self._project(x + step, lo, hi)
            pn = self.to_params(xn, lis_p, glob)
            lis_n, glob_n, V_n, b_n = m.unpack(pn)
            curves_n = self.evaluate_lis(lis_n) if any(lis_n[n] != lis_p[n] for n in m.u_lis) else curves
            mus_n = self.means(curves_n, V_n, glob_n, b_n)
            d = self.delta_nll(mus, mus_n, b, b_n)
            if d <= 0:
                lis_p, glob, V, b, curves, mus, nll, x = lis_n, glob_n, V_n, b_n, curves_n, mus_n, nll + d, xn
                g, H = system(lis_p, glob, V, b, curves, mus)
                took = True
        edm1, _ = self.edm(g, H)
        try:
            cov = np.linalg.inv(H)
            np.linalg.cholesky(H)
            pd = True
        except np.linalg.LinAlgError:
            cov, pd = None, False
        at_bound = [n for n, v, a, z in zip(m.names, x, lo, hi) if (np.isfinite(a) and v <= a + 1e-9 * max(1, abs(a)))
                    or (np.isfinite(z) and v >= z - 1e-9 * max(1, abs(z)))]
        ok = pd and edm1 <= m.edm_tol and not at_bound
        reason = None if ok else ("hessian-not-positive-definite" if not pd else
                                  "at-bound" if at_bound else "global-newton-not-confirmed")
        return {"converged": ok, "reason": reason, "x": x, "cov": cov, "chi2": 2 * nll - float(b @ b),
                "nll": nll, "edm": edm1, "edm_before_global_step": edm0, "global_step_taken": took,
                "global_step_sigma": None if step is None or cov is None else
                float(np.max(np.abs(step) / np.sqrt(np.clip(np.diag(cov), 1e-300, None)))),
                "at_bound": at_bound, "state": (lis_p, glob, V, b, curves, mus)}

    def to_params(self, x, lis_p, glob):
        m = self.m
        p = dict(m.fixed)
        p.update(lis_p)
        p.update(glob)
        for n, val in zip(m.names, x):
            p[n] = float(val)
        for n in m.nuisance_names:
            p.setdefault(n, 0.0)
        return p

    # ---- diagnostics
    def residual_acf(self, mus) -> dict:
        out = {}
        for si, (s, mu, y, L) in enumerate(zip(self.m.series, mus, self.ys, self.L)):
            e = solve_triangular(L, y - mu, lower=True).reshape(s.n_periods, s.n_bins)
            series = e.mean(axis=1) * math.sqrt(s.n_bins)      # ~ N(0, 1) per period under the model
            n = series.size
            c = series - series.mean()
            denom = float(c @ c)
            lags = min(ACF_MAX_LAG, max(1, n // 4))
            acf = [float(c[:-k] @ c[k:] / denom) if denom > 0 else None for k in range(1, lags + 1)]
            q = n * (n + 2) * sum(a * a / (n - k) for k, a in enumerate(acf, start=1) if a is not None)
            out[s.name] = {"statistic": "per-period mean whitened residual x sqrt(bins), periods in grid order "
                                        "(missing periods skipped)", "n_periods": n,
                           "acf": acf, "ljung_box_q": q, "ljung_box_lags": lags,
                           "ljung_box_p": float(stats.chi2.sf(q, lags)),
                           "chi2_per_period": (e * e).sum(axis=1).tolist()}
        return out


# --------------------------------------------------------------------------------------------------- runs
def _start(model: SeriesModel, cfg_start: dict, pf_tool) -> dict:
    """Every parameter's start: by name, else by tool parameter (all periods), else nuisances 0; fixed win."""
    cfg_start = cfg_start or {}
    unknown = set(cfg_start) - set(model.all_names) - set(model.tool_params)
    if unknown:
        raise pf_tool.FitInputError(f"start names unknown parameters {sorted(unknown)}")
    out = {}
    for n in model.all_names:
        if n in model.fixed:
            out[n] = model.fixed[n]
        elif n in cfg_start:
            out[n] = pf_tool._num(cfg_start[n], f"start.{n}")
        elif n in model.nuisance_names:
            out[n] = 0.0
        else:
            tool = next((t for t in model.tool_params for b in model.bindings.values() if b.get(t) == n), None)
            if tool is None or tool not in cfg_start:
                raise pf_tool.FitInputError(f"start must give {n} (by name, or by its tool parameter for every period)")
            out[n] = pf_tool._num(cfg_start[tool], f"start.{tool}")
    return out


def _summary(model: SeriesModel, fitter: Fitter, res: dict, tau: float) -> dict:
    """The reported fit: parameters, period series with adjacent-difference uncertainties, covariance, diagnostics."""
    names = model.names
    x, cov = res["x"], res["cov"]
    sig = np.sqrt(np.clip(np.diag(cov), 0, None)) if cov is not None else None
    lis_p, glob, V, b, curves, mus = res["state"]
    idx = {n: k for k, n in enumerate(names)}
    series = []
    prev = {}
    for g, lab in enumerate(model.grid):
        row = {"period": lab, "rotation": model.rotation[lab], "parameters": {}}
        for j, t in enumerate(model.slots):
            n = model.vnames[g, j]
            if not n:
                continue
            ent = {"name": n, "value": float(V[g, j]), "fixed": n in model.fixed}
            if n in idx and sig is not None:
                k = idx[n]
                ent["sigma"] = float(sig[k])
                q = prev.get(t)
                if q is not None:
                    var = cov[k, k] + cov[q, q] - 2 * cov[k, q]
                    ent["adjacent_difference"] = {"to": names[q], "value": float(x[k] - x[q]),
                                                  "sigma": float(math.sqrt(max(var, 0.0)))}
                prev[t] = k
            row["parameters"][t] = ent
        row["series_present"] = [s.name for s in model.series if lab in set(s.periods)]
        series.append(row)
    corr = None
    if cov is not None and np.all(sig > 0):
        corr = cov / np.outer(sig, sig)
    ndf = sum(s.n_periods * s.n_bins for s in model.series) - len(names) + len(model.u_nu)
    return {"tau_corr_days": tau, "status": "ok" if res["converged"] else "not-converged", "reason": res["reason"],
            "chi2": res["chi2"], "ndf": ndf, "nuisance_penalty": float(b @ b), "edm": res["edm"],
            "edm_before_global_step": res["edm_before_global_step"], "global_step_taken": res["global_step_taken"],
            "global_step_sigma": res["global_step_sigma"], "at_bound": res["at_bound"],
            "parameters": [{"name": n, "value": float(v), "sigma": None if sig is None else float(sig[k])}
                           for k, (n, v) in enumerate(zip(names, x))],
            "period_series": series,
            "covariance": {"names": names, "matrix": None if cov is None else cov.tolist(),
                           "correlation": None if corr is None else corr.tolist()},
            "nuisance_pulls": {n: float(b[model.nuisance_names.index(n)]) for n in model.u_nu},
            "residual_autocorrelation": fitter.residual_acf(mus),
            "validity": model.validity(curves, V, glob),
            "outer_iterations": res["outer_iterations"],
            "lis_calls_per_outer_iteration": res["lis_calls_per_outer_iteration"],
            "sweeps_per_outer_iteration": res["sweeps_per_outer_iteration"],
            "lis_calls_total": res["lis_calls_total"]}


def _header(model: SeriesModel) -> dict:
    pf_tool = _tools()[0]
    mod = {"model": model.model, "path": "fit-side, in process: phi_eff from solar_modulation_models.solve_phi (M1), "
           "then the force field per node", "per_period_parameters": model.slots,
           "global_parameters": model.global_names, "bounds_gv": {t: list(v) for t, v in model.tool_bounds.items()}}
    if model.charge_dependent:
        mod.update(rigidity_side=model.rigidity_side, drifting_periods=sorted(model.drifting),
                   charge_sign={s.name: s.charge_sign for s in model.series})
    if model.model == "cholis2016-per-period":
        mod["parameter_meaning"] = {
            "phi_<period>_gv": "the drift-free part phi0 |B| / 4 nT of Cholis et al. Eq. (12), shared by both charge "
                               "signs; not the force-field potential of every species (compare across models with care)",
            "cholis_drift_<period>_<s>_gv": "phi1 (|B| / 4 nT) (alpha / (pi/2))^4 for the drifting sign s (qA < 0)"}
    elif model.model == "energy-dependent-ff":
        mod["parameter_meaning"] = {"corti_phi_low/high_<period>_gv": "phi below T_L and above T_H (Corti et al. 2016 "
                                                                    "Eq. (7)); not a force-field phi"}
    else:
        mod["parameter_meaning"] = {"phi_<period>_gv": "the force-field potential of the period for this LIS (P16)"}
    return {"tool": "modulation_series_fit.py", "label": LABEL, "status_label": model.status,
            "lis": model.source.describe(), "modulation": mod,
            "series": [{"name": s.name, "record": s.record_id, "species": s.species, "periods": s.n_periods,
                        "bins_per_period": s.n_bins, "edges_gv": s.edges.tolist(), "missing_periods": s.missing,
                        "covariance_components": [{k: c.get(k) for k in ("name", "time_class", "in_matrix",
                                                                          "length", "derived")} for c in s.components],
                        "time_independent_nuisances": s.nuisance_sources} for s in model.series],
            "period_grid": [{"period": lab, "rotation": model.rotation[lab]} for lab in model.grid],
            "covariance": {"builder": "build_covariance.build_series (H2)", "lengths": model.lengths_file,
                           "scale": model.scale, "species_independence": SPECIES_INDEPENDENCE,
                           "time_independent": "explicit nuisances, never in C (P23)"},
            "loop_caps": {"outer_iterations": OUTER_CAP, "sweeps_per_iteration": SWEEP_CAP,
                          "edm_tolerance": model.edm_tol, "inner_edm_tolerance": model.inner_tol,
                          "edm_tolerance_base": pf_tool.EDM_TOL_BASE},
            "fixed": model.fixed, "labels": model.labels, "approximations": model.approximations}


def weights_of(covs: list) -> list:
    """(C^-1, lower Cholesky factor) per series, computed once per tau."""
    out = []
    for c in covs:
        chol = np.linalg.cholesky(c)
        inv_l = solve_triangular(chol, np.eye(c.shape[0]), lower=True)
        out.append((inv_l.T @ inv_l, chol))
    return out


def fit_one(model: SeriesModel, tau: float, ys, covs, start: dict) -> dict:
    fitter = Fitter(model, tau, ys, weights_of(covs))
    try:
        res = fitter.fit(start)
    except SeriesNotConverged as exc:
        info = {k: v for k, v in exc.info.items() if k != "history"}
        return {"tau_corr_days": tau, "status": "not-converged", "reason": exc.reason, "detail": exc.detail, **info,
                "lis_calls_per_outer_iteration": list(fitter.calls_per_outer),
                "sweeps_per_outer_iteration": list(fitter.sweeps_per_outer)}
    return _summary(model, fitter, res, tau)


def run_fit(cfg: dict, base: Path) -> dict:
    pf_tool = _tools()[0]
    if isinstance(cfg, dict) and (cfg.get("closure") is not None or cfg.get("status") == "synthetic"):
        raise pf_tool.FitInputError("fit takes observed or user data; a synthetic configuration runs closure")
    model = SeriesModel(cfg, base)
    if len(set(model.taus)) < MIN_TAU_ALTERNATIVES:
        raise pf_tool.FitInputError(f"covariance.tau_corr_days needs at least {MIN_TAU_ALTERNATIVES} distinct "
                                    "alternatives (T1-3; tau is unknown, P23)")
    start = _start(model, cfg.get("start"), pf_tool)
    ys = [s.y_record for s in model.series]
    out = _header(model)
    fits = []
    for tau in model.taus:
        covs = [s.covariance(tau) for s in model.series]
        fits.append(fit_one(model, tau, ys, covs, start))
    out["fits"] = fits
    out["family_table"] = [{"tau_corr_days": f["tau_corr_days"], "status": f["status"], "chi2": f.get("chi2"),
                            "ndf": f.get("ndf")} for f in fits]
    out["family_note"] = ("tau alternatives are covariance-model alternatives: compared by the validation of their "
                          "H2 members, not by delta chi2 (P25)")
    out["status"] = "ok" if all(f["status"] == "ok" for f in fits) else "not-converged"
    if hasattr(model.source, "close"):
        model.source.close()
    return out


def run_closure(cfg: dict, base: Path) -> dict:
    """Synthetic closure: truth -> toys from C(tau) scaled to the truth and nuisances b_true ~ N(0, 1) -> fits."""
    pf_tool = _tools()[0]
    from core.stats.toy_ensemble import toy_seed
    if not isinstance(cfg, dict) or cfg.get("status") != "synthetic" or cfg.get("closure") is None:
        raise pf_tool.FitInputError('closure needs "status": "synthetic" and a closure block')
    closure = pf_tool._keys(cfg["closure"], ["truth", "tau_corr_days", "n", "first", "seed", "start"], "closure")
    model = SeriesModel(cfg, base)
    truth = {n: pf_tool._num(v, f"closure.truth.{n}") for n, v in (closure.get("truth") or {}).items()}
    want = [n for n in model.all_names if n not in model.nuisance_names]
    if set(truth) != set(want):
        raise pf_tool.FitInputError(f"closure.truth must give every parameter but the nuisances: missing "
                                    f"{sorted(set(want) - set(truth))}, unknown {sorted(set(truth) - set(want))}")
    for n, v in model.fixed.items():
        if n in truth and v != truth[n]:
            raise pf_tool.FitInputError(f"fixed {n} differs from its truth")
    truth.update({n: 0.0 for n in model.nuisance_names})
    tau = pf_tool._num(closure.get("tau_corr_days"), "closure.tau_corr_days")
    n_toys = pf_tool._int(closure.get("n"), "closure.n", 1, 100000)
    first = pf_tool._int(closure.get("first", 0), "closure.first", 0, 10 ** 9)
    seed = pf_tool._int(closure.get("seed"), "closure.seed", 0, 2 ** 31 - 1)
    start = _start(model, closure.get("start"), pf_tool)
    lis_p, glob, V, b0 = model.unpack(truth)
    curves = model.source.evaluate(lis_p)
    bases = [model.base_mean(s, curves, V, glob) for s in model.series]
    covs = []
    for s, base_mu in zip(model.series, bases):
        scale = (base_mu / s.y_record).ravel()
        c = s.covariance(tau) * np.outer(scale, scale)
        covs.append(c)
    weights = weights_of(covs)
    chols = [chol for _, chol in weights]
    s_free = [n for n in model.names]
    rows = []
    for i in range(first, first + n_toys):
        tseed = toy_seed(seed, i)
        rng = np.random.default_rng(tseed)
        b_true = rng.standard_normal(len(model.nuisance_names))
        ys = []
        for s, sl, base_mu, ch in zip(model.series, model.nu_slices(), bases, chols):
            mu = (base_mu * s.nuisance_factor(b_true[sl])).ravel()
            ys.append((mu + ch @ rng.standard_normal(mu.size)).reshape(base_mu.shape))
        fitter = Fitter(model, tau, ys, weights)
        row = {"index": i, "seed": tseed, "b_true": b_true.tolist()}
        try:
            res = fitter.fit(start)
            sig = np.sqrt(np.clip(np.diag(res["cov"]), 0, None)) if res["cov"] is not None else None
            row.update(converged=res["converged"], reason=res["reason"], chi2=res["chi2"], edm=res["edm"],
                       x=res["x"].tolist(), sigma=None if sig is None else sig.tolist(),
                       outer_iterations=res["outer_iterations"], max_sweeps=max(res["sweeps_per_outer_iteration"]),
                       lis_calls_per_outer_iteration=res["lis_calls_per_outer_iteration"])
        except SeriesNotConverged as exc:
            row.update(converged=False, reason=exc.reason, detail=exc.detail, chi2=exc.info.get("chi2"))
        except pf_tool.FitRefused as exc:
            row.update(converged=False, reason=exc.reason, detail=exc.detail)
        rows.append(row)
    out = _header(model)
    out.update({"status": "ok", "closure": {
        "tau_corr_days": tau, "n": n_toys, "first": first, "seed": seed, "parameters": s_free,
        "truth": {n: truth[n] for n in s_free}, "start": {n: start[n] for n in s_free},
        "start_equals_truth": all(start[n] == truth[n] for n in s_free),
        "nuisance_generation": "b_true ~ N(0, 1) per toy in the data; the fit's prior is centred at 0",
        "covariance_scaling": "C(tau) of the record scaled bin by bin to the truth prediction (relative components)",
        "n_bins": int(sum(s.n_periods * s.n_bins for s in model.series)), "toys": rows}})
    return out


def _emit(doc: dict, out: str | None, as_dir: bool) -> None:
    pf_tool = _tools()[0]
    text = json.dumps(pf_tool._jsonable(doc), indent=1)
    if out:
        path = Path(out)
        if as_dir:
            path.mkdir(parents=True, exist_ok=True)
            path = path / "result.json"
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text + "\n", encoding="utf-8")
    print(text)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    f = sub.add_parser("fit", help="fit every tau alternative of a configuration")
    f.add_argument("--input", required=True, help="configuration JSON (see the module docstring)")
    f.add_argument("--out", help="folder for result.json (written for every outcome, not-converged included)")
    c = sub.add_parser("closure", help="synthetic closure toys of a configuration")
    c.add_argument("--input", required=True)
    c.add_argument("--out", help="write the result JSON to this file as well")
    args = ap.parse_args(argv)
    if np is None:
        print(json.dumps({"status": "rejected", "error": "modulation_series_fit.py needs NumPy and SciPy"}))
        return 2
    pf_tool = _tools()[0]
    path = Path(args.input)
    try:
        cfg = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(json.dumps({"status": "rejected", "error": f"cannot read {path}: {exc}"}))
        return 2
    try:
        result = (run_fit if args.command == "fit" else run_closure)(cfg, path.resolve().parent)
    except pf_tool.FitInputError as exc:
        print(json.dumps({"status": "rejected", "error": str(exc), "label": LABEL}))
        return 2
    except pf_tool.FitIncomplete as exc:
        print(json.dumps({"status": "incomplete", "error": str(exc), "missing": exc.missing, "label": LABEL}))
        return 3
    except pf_tool.FitRefused as exc:
        doc = {"status": "failed", "reason": exc.reason, "detail": exc.detail, "label": LABEL}
        if args.out and args.command == "fit":
            _emit(doc, args.out, True)
        else:
            print(json.dumps(doc))
        return 1
    _emit(result, args.out, args.command == "fit")
    return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main())
