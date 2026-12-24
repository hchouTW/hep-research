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

Charge sign (cr-flux-fits T2). modulation.polarity = {era_a_polarity, era_b_polarity, switch_date, transition:
{start, end}, source, family, shared, bounds, periods} with model cholis2016-per-period sets each period's polarity
epoch from dates committed before the fit (R9; a period's time is its rotation midpoint) and refuses
modulation.heliosphere beside it. Families (P18, P24): segmented-transition (the reference: era A, the transition
segment, where each sign has its own force-field potential, phi_<p>_gv and phi_<p>_gv + ffsign_dphi_<p>_neg_gv, and era
B), two-era (a step at switch_date) and logistic (the drift amplitude shared out between the two signs by L(t) = 1 / (1
+ exp(-Delta_80 (t - t_half_days) / transition_days)), Delta_80 = 4.39, with t_half_days and transition_days shared).
Every period has periods x signs parameters; shared must list, before the fit, exactly the time-independent shared
parameters (R0_mod_gv; the logistic's two): a per-epoch set is refused (per-epoch-parameters), also when declared
shared (T2-5). Opposite charges must share periods, axis, bin edges and exposure definition (charge-sign-gate, T2-1;
periods "common" restricts every series to the periods all have). The families command fits the three on the same
data at every tau and gives Delta chi2 = -2 ln L(reference) - -2 ln L(alternative) and the nested two-era - logistic;
family-toys generates toys under one family and fits all three (toy calibration, non-nested). c90-fit, c90-closure,
c90-predict: the C90 logistic fit of a per-rotation ratio record (R0, C, t_half per bin below 6 GeV with a common Delta
t; above, Delta t fixed and t_half = tau (E/GeV)^rho, C90 Eq. 18, from the low bins; stage-3 errors propagated).
Their configuration key "stage1": "per-bin" fits each low bin with its own Delta t instead and takes Delta t as the
weighted constant of those (S42's own form; its chi2 tests energy independence); absent or "joint" keeps T2's form.
Joint form (hep-statistics FUP4-BENCH, sci-fix C90-FIT-DT-FIRST-ORDER-BIAS): the reported stage1.transition_days is
the maximum-likelihood Delta t minus its first-order bias (Box 1971; -2.0 d, -0.088 sigma, at the T2-4 truth), with
the uncorrected value in transition_days_mle and the bias in transition_days_first_order_bias; stages 2 and 3 use
the maximum-likelihood Delta t. The per-bin form is not corrected.
hysteresis: a loop diagnostic from a fit result only (T2-3).

Subcommands: fit --input CFG [--out DIR]; closure --input CFG [--out FILE]; gate, families, family-toys, c90-fit,
c90-closure, c90-predict --input CFG [--out FILE]; hysteresis --result RESULT --x SLOT --y SLOT [--family F]
[--segment-by-epoch].
Exit codes: 0 ok; 1 not-converged or refused (gate-f-closed, noise-treatment-not-default, lis-range, ...); 2 bad
input or NumPy/SciPy missing (as the other marked hep-statistics scripts); 3 incomplete input. Output: one JSON object with a status key.
c90-fit applicability (hep-statistics T2; contracts/tool_contracts/modulation_series_fit.json through
core/stats/applicability_table.json; --applicability FILE): "assumption_ledger" with stage1-interior (fail: no stage-1
parameter on a bound) and fit-converged (fail: every stage's optimizer succeeded with EDM <= EDM_TOL_BASE and a
positive-definite Hessian); either failing keeps the status not-converged (exit 1). stage1-joint-form (warn): the
per-bin stage-1 form is outside the validated domain (its synthetic closure failed), so it is reported with a warning,
status unchanged. A missing declaration is
incomplete (exit 3), a bad --applicability file rejected (exit 2).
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
                 eigen_fraction_min: float, keep_periods=None):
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
        if keep_periods is not None:      # T2: the periods every charge-sign pair shares (modulation.polarity.periods)
            periods = [q for q in periods if q.get("period") in keep_periods]
            pkey = [k for k in self.record["extension"] if k == "periods" or k.endswith(":periods")][0]
            self.record["extension"][pkey] = periods
            if not periods:
                raise pf_tool.FitInputError(f"series {self.name}: no period left after the common-period restriction")
        self.axis = {"variable": var.get("name"), "unit": var.get("unit")}
        self.record_raw = record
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
        pol_cfg = (cfg.get("modulation") or {}).get("polarity") if isinstance(cfg.get("modulation"), dict) else None
        keep = common_periods(cfg.get("series") or [], base) if isinstance(pol_cfg, dict) and \
            pol_cfg.get("periods") == "common" else None
        self.series = [Series(e, base, lis_species, synthetic, lengths, self.scale, rule, keep)
                       for e in cfg.get("series") or []]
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
        spec = pf_tool._keys(spec, ["model", "bounds", "heliosphere", "rigidity_side", "polarity"], "modulation")
        self.model = spec.get("model", pf_tool.FORCE_FIELD_MODEL)
        self.family = None
        self.name_bounds = {}
        if spec.get("polarity") is not None:     # T2: a polarity family assigns the polarity of every period
            self.family = PolarityFamily(spec["polarity"], self, spec)
            spec = dict(spec, heliosphere=self.family.heliosphere())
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
        if self.family is not None:
            self.family.rebind(self)
        self.tool_params = list(decl["parameters"])
        self.slots = [t for t in self.tool_params
                      if any(isinstance(bind.get(t), str) and f"_{lab}_" in bind[t] for lab, bind in self.bindings.items())]
        self.global_tool = [t for t in self.tool_params if t not in self.slots]
        self.global_names = sorted({b[t] for b in self.bindings.values() for t in self.global_tool
                                    if isinstance(b.get(t), str)})
        if self.family is not None:
            self.global_names = self.global_names + self.family.global_names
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
        if self.family is not None:
            self.family.set_bounds(self)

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
        if self.family is not None:
            self.parameter_count = self.family.check_count(self)
            self.charge_gate = charge_sign_gate(self.series)

    def bounds_of(self, name: str):
        if name in self.name_bounds:
            return self.name_bounds[name]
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
        b = [self.name_bounds.get(self.vnames[g, j], self.tool_bounds[self.slots[j]]) for g, j in self.v_index]
        lo = np.array([x[0] for x in b], dtype=float)
        hi = np.array([x[1] for x in b], dtype=float)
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
        if self.family is not None:
            return self.family.phi_eff(self, s, curve, V, glob, gidx)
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
        step = self._reduced_step(x, step, g, H, free, lo, hi)
        for _ in range(10):
            Vn = self.set_v(V, self._project(x + step, lo, hi))
            musn = self.means(curves, Vn, glob, b)
            if self.delta_nll(mus, musn, b, b) <= 0:
                return Vn, musn
            step *= 0.5
        return V, mus

    @staticmethod
    def _reduced_step(x, step, g, H, free, lo, hi):
        """Projected Newton (two-metric) correction: coordinates the full step would carry across a bound are put on
        that bound, and the Newton step of the others is re-solved given their move, so a coordinate held at a bound
        does not spoil the step of its neighbours. Returns the step unchanged when nothing is clipped (interior)."""
        target = np.minimum(np.maximum(x + step, lo), hi)
        clip = np.array([k for k in free if target[k] != x[k] + step[k]], dtype=int)
        if clip.size == 0:
            return step
        rest = np.array([k for k in free if k not in set(clip.tolist())], dtype=int)
        out = np.zeros_like(step)
        out[clip] = target[clip] - x[clip]
        if rest.size:
            try:
                rhs = g[rest] + H[np.ix_(rest, clip)] @ out[clip]
                out[rest] = -np.linalg.solve(H[np.ix_(rest, rest)], rhs)
            except np.linalg.LinAlgError:
                return step
        return out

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
            free_g = self._free(x, grad, lo_g, hi_g)      # a coordinate held at its bound stays out of the solve
            if free_g.size == 0:
                continue
            step = np.zeros_like(x)
            try:
                step[free_g] = -np.linalg.solve(hess[np.ix_(free_g, free_g)], grad[free_g])
            except np.linalg.LinAlgError:
                continue
            step = self._reduced_step(x, step, grad, hess, free_g, lo_g, hi_g)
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
                # variable projection over the free per-period coordinates only: one held at its bound does not
                # respond to u (all of them when none is at a bound, the interior case)
                vlo, vhi = m.v_bounds()
                vf = self._free(self.get_v(V), gv, vlo, vhi)
                coupling_free = Huv[:, vf]
                try:
                    fv = cho_factor(Hvv[np.ix_(vf, vf)], lower=True)
                    Hp = Huu - coupling_free @ cho_solve(fv, coupling_free.T)
                    gp = gu - coupling_free @ cho_solve(fv, gv[vf])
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
                    dv = np.zeros(len(m.v_index))
                    dv[vf] = -cho_solve(fv, coupling_free.T @ (un - u_vec()))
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
        held = set(at_bound)       # the EDM over the coordinates not on a bound (a constrained minimum's check)
        free = np.array([n not in held for n in m.names], dtype=bool)
        edm_free = self.edm(g[free], H[np.ix_(free, free)])[0] if free.any() else 0.0
        return {"converged": ok, "reason": reason, "x": x, "cov": cov, "chi2": 2 * nll - float(b @ b),
                "nll": nll, "edm": edm1, "edm_free_subspace": edm_free, "edm_before_global_step": edm0,
                "global_step_taken": took,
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
            "edm_free_subspace": res["edm_free_subspace"], "edm_before_global_step": res["edm_before_global_step"],
            "global_step_taken": res["global_step_taken"],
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
    if model.family is not None:
        mod["polarity_family"] = model.family.describe()
        mod["parameter_count"] = model.parameter_count
        mod["charge_sign_gate"] = model.charge_gate
    if model.model == "cholis2016-per-period":
        mod["parameter_meaning"] = {
            "phi_<period>_gv": "the drift-free part phi0 |B| / 4 nT of Cholis et al. Eq. (12), shared by both charge "
                               "signs; not the force-field potential of every species (compare across models with care)",
            "cholis_drift_<period>_<s>_gv": "phi1 (|B| / 4 nT) (alpha / (pi/2))^4 for the drifting sign s (qA < 0)"}
        if model.family is not None:
            mod["parameter_meaning"].update(model.family.meaning())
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


def _closure_setup(cfg: dict, base: Path) -> dict:
    """What a synthetic closure fixes before its toys: the model, the truth (nuisances 0), tau, toy range and seed,
    the start, the truth prediction per series and C(tau) scaled to it, with its weights and Cholesky factors."""
    pf_tool = _tools()[0]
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
    return {"model": model, "truth": truth, "tau": tau, "n": n_toys, "first": first, "seed": seed, "start": start,
            "bases": bases, "weights": weights, "chols": [chol for _, chol in weights]}


def closure_draw(rng, model: SeriesModel, bases: list, chols: list) -> tuple:
    """One closure toy from a NumPy generator: b_true ~ N(0, 1) (one per nuisance), then per series the truth
    prediction times the nuisance factor plus correlated noise L z, in this order (the stream of every closure
    output; the model-spec modulation-series generator calls it). Returns (b_true, [y per series])."""
    b_true = rng.standard_normal(len(model.nuisance_names))
    ys = []
    for s, sl, base_mu, ch in zip(model.series, model.nu_slices(), bases, chols):
        mu = (base_mu * s.nuisance_factor(b_true[sl])).ravel()
        ys.append((mu + ch @ rng.standard_normal(mu.size)).reshape(base_mu.shape))
    return b_true, ys


def closure_fit(model: SeriesModel, tau: float, ys: list, weights: list, start: dict) -> dict:
    """The fit of one closure toy as a closure row reports it (converged, reason, chi2, x, sigma, ...)."""
    pf_tool = _tools()[0]
    row = {}
    fitter = Fitter(model, tau, ys, weights)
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
    return row


def run_closure(cfg: dict, base: Path) -> dict:
    """Synthetic closure: truth -> toys from C(tau) scaled to the truth and nuisances b_true ~ N(0, 1) -> fits."""
    from core.stats.toy_ensemble import toy_seed
    st = _closure_setup(cfg, base)
    model, truth, tau, start = st["model"], st["truth"], st["tau"], st["start"]
    n_toys, first, seed = st["n"], st["first"], st["seed"]
    s_free = [n for n in model.names]
    rows = []
    for i in range(first, first + n_toys):
        tseed = toy_seed(seed, i)
        rng = np.random.default_rng(tseed)
        b_true, ys = closure_draw(rng, model, st["bases"], st["chols"])
        row = {"index": i, "seed": tseed, "b_true": b_true.tolist()}
        row.update(closure_fit(model, tau, ys, st["weights"], start))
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


# --------------------------------------------------------------------------------------------------- T2: charge sign
FAMILIES = ("segmented-transition", "logistic", "two-era")   # the reference first (plan card T2 step 2)
USABLE_REASONS = (None, "at-bound")   # a family statistic: a confirmed minimum, also one with a parameter on a bound
REFERENCE_FAMILY = "segmented-transition"
DELTA_80 = 4.39             # C90 / S42 Eq. (3): Delta t is the 10%-90% transition time (2 ln 9 = 4.394)
LOGISTIC_SHARED = ("t_half_days", "transition_days")
REVERSAL_PREFIX = "ffsign_dphi"   # <m>_<param>_<period>_<s>_gv (N13): the negative sign's offset in the reversal segment
EPOCH_TOKENS = ("era", "epoch", "reversal", "transition_segment", "before", "after")
POLARITY_KEYS = {"family", "era_a_polarity", "era_b_polarity", "transition", "switch_date", "source", "shared",
                 "bounds", "periods"}


BARTELS_EPOCH = (1832, 2, 8)   # rotation 1 starts 1832-02-08; 27-day rotations, as hep-theory's bartels_rotation.py
BARTELS_DAYS = 27              # (WDC Kp/Ap format; rotation 2426 starts 2011-05-15; checked against it in the tests)


def rotation_bounds(rotation: int):
    """(start, end exclusive) dates of Bartels rotation n."""
    import datetime as dt
    start = dt.date(*BARTELS_EPOCH) + dt.timedelta(days=BARTELS_DAYS * (int(rotation) - 1))
    return start, start + dt.timedelta(days=BARTELS_DAYS)


def rotation_mid_days(rotation: int, origin) -> float:
    """Midpoint of a Bartels rotation in days after the date `origin` (rotation n covers 27 UT days)."""
    start, end = rotation_bounds(rotation)
    return (start - origin).days + 0.5 * (end - start).days


def _date(text, what):
    import datetime as dt
    pf_tool = _tools()[0]
    try:
        return dt.date.fromisoformat(str(text))
    except ValueError:
        raise pf_tool.FitInputError(f"{what} must be an ISO date YYYY-MM-DD, got {text!r}") from None


def common_periods(entries: list, base: Path) -> set:
    """The period labels every series of the configuration has (modulation.polarity.periods = "common")."""
    pf_tool = _tools()[0]
    sets = []
    for e in entries:
        rec = pf_tool._load(e.get("measurement"), base, f"series[{e.get('name')}].measurement")
        ext = rec.get("extension") or {}
        pkey = [k for k in ext if k == "periods" or k.endswith(":periods")]
        if len(pkey) != 1:
            raise pf_tool.FitInputError(f"series {e.get('name')}: the record has no per-period payload")
        sets.append({q.get("period") for q in ext[pkey[0]]})
    return set.intersection(*sets) if sets else set()


def _exposure_definition(record: dict) -> dict:
    """What a record states about how its exposure and time bins were built: the source papers and every
    method-module declaration (an extension key ending in ':method_module'), and the period span."""
    ext = record.get("extension") or {}
    out = {"source_evidence_ids": sorted(ext.get("source_evidence_ids") or [])}
    for k, v in sorted(ext.items()):
        if k.endswith(":method_module"):
            out[k] = v
    return out


def charge_sign_gate(series: list) -> dict:
    """T2-1: opposite charges are compared only on the same periods, axis and exposure definitions. Every series
    with charge_sign pos is paired with every series with charge_sign neg; each pair must have the same period labels
    (and rotation numbers), the same axis variable and unit, the same bin edges and the same exposure definition
    (source papers and method modules of the records). Refused otherwise (reason charge-sign-gate)."""
    pf_tool = _tools()[0]
    pos = [s for s in series if s.charge_sign == "pos"]
    neg = [s for s in series if s.charge_sign == "neg"]
    if not pos or not neg:
        raise pf_tool.FitRefused("charge-sign-gate", "a charge-sign comparison needs at least one series of each sign "
                                 f"(pos {[s.name for s in pos]}, neg {[s.name for s in neg]})")
    pairs = []
    for a in pos:
        for b in neg:
            checks = {
                "periods": a.periods == b.periods and a.rotations == b.rotations,
                "axis": a.axis == b.axis,
                "edges": a.edges.shape == b.edges.shape and bool(np.allclose(a.edges, b.edges, rtol=1e-12, atol=0)),
                "exposure": _exposure_definition(a.record_raw) == _exposure_definition(b.record_raw)}
            pairs.append({"pos": a.name, "neg": b.name, "checks": checks,
                          "exposure_definition": _exposure_definition(a.record_raw), "periods": len(a.periods)})
            bad = [k for k, ok in checks.items() if not ok]
            if bad:
                raise pf_tool.FitRefused("charge-sign-gate", f"series {a.name} (pos) and {b.name} (neg) differ in "
                                         f"{bad}: opposite charges must share the period, axis and exposure "
                                         "definitions (restrict both to their common periods with "
                                         "modulation.polarity.periods = \"common\")")
    return {"status": "pass", "pairs": pairs}


class PolarityFamily:
    """How the charge-sign-dependent term of cholis2016-per-period follows the polarity epoch of each period (P18;
    card T2 step 2). Every period keeps its own two parameters (periods x signs, T2-5): phi_<p>_gv, shared by the two
    signs, and one charge-sign-dependent term. Families:
      segmented-transition  (reference) era A before transition.start: the drift term on the sign that drifts under
                            era_a_polarity (qA < 0); era B from transition.end on: under era_b_polarity; the periods in
                            [transition.start, transition.end) are a separate segment without a drift pattern: each
                            sign has its own force-field potential, phi_<p>_gv (pos) and phi_<p>_gv +
                            ffsign_dphi_<p>_neg_gv (neg).
      two-era               era A before switch_date, era B from it on; no transition segment.
      logistic              the drift amplitude cholis_drift_<p>_<s>_gv (s: the drifting sign at the period under
                            switch_date) acts on the two signs with weights 1 - L(t) and L(t) for the signs drifting in
                            era A and era B, L(t) = 1 / (1 + exp(-Delta_80 (t - t_half) / Delta t)), t in days after
                            switch_date, with t_half_days and transition_days shared (time-independent) parameters.
                            Delta t -> 0 gives a step at t_half (two eras at a free switch), not the reference.
    A period's time is the midpoint of its Bartels rotation. Epoch edges and the switch date are inputs with their
    source (committed before the fit, R9), never fitted."""

    def __init__(self, cfg: dict, model, spec: dict):
        pf_tool = _tools()[0]
        if not isinstance(cfg, dict):
            raise pf_tool.FitInputError("modulation.polarity must be an object")
        per_epoch = [k for k in cfg if k not in POLARITY_KEYS]
        if per_epoch:
            if any(any(t in k for t in EPOCH_TOKENS + ("per_epoch", "parameter_sets")) for k in per_epoch):
                raise pf_tool.FitRefused("per-epoch-parameters", f"modulation.polarity.{per_epoch}: one parameter set "
                                         "per epoch is refused; every period has its own parameters (one phi per "
                                         "period, P18)")
            raise pf_tool.FitInputError(f"modulation.polarity: unknown keys {sorted(per_epoch)}")
        if model.model != "cholis2016-per-period":
            raise pf_tool.FitInputError("modulation.polarity needs model cholis2016-per-period (the charge-sign-"
                                        "dependent term of M1 with one set of parameters per period)")
        if spec.get("heliosphere"):
            raise pf_tool.FitInputError("modulation.polarity assigns each period's polarity: give no "
                                        "modulation.heliosphere with it")
        self.family = cfg.get("family")
        if self.family not in FAMILIES:
            raise pf_tool.FitInputError(f"modulation.polarity.family must be one of {list(FAMILIES)}")
        self.pol_a, self.pol_b = cfg.get("era_a_polarity"), cfg.get("era_b_polarity")
        if {self.pol_a, self.pol_b} != {"pos", "neg"}:
            raise pf_tool.FitInputError("era_a_polarity and era_b_polarity must be pos and neg (one each)")
        if not isinstance(cfg.get("source"), str) or len(cfg["source"].strip()) < 10:
            raise pf_tool.FitInputError("modulation.polarity.source: name the source of the epoch edges and the "
                                        "switch date (R9: committed before the fit)")
        self.source = cfg["source"]
        self.switch = _date(cfg.get("switch_date"), "modulation.polarity.switch_date")
        tr = cfg.get("transition") or {}
        if not isinstance(tr, dict) or set(tr) != {"start", "end"}:
            raise pf_tool.FitInputError("modulation.polarity.transition = {start, end} (ISO dates) is required")
        self.transition_start = _date(tr["start"], "transition.start")
        self.transition_end = _date(tr["end"], "transition.end")
        if not self.transition_start < self.switch < self.transition_end:
            raise pf_tool.FitInputError("the switch date must lie inside the transition segment")
        self.cfg_bounds = cfg.get("bounds") or {}
        self.declared_shared = cfg.get("shared")
        self.periods_rule = cfg.get("periods")
        if self.periods_rule not in (None, "common"):
            raise pf_tool.FitInputError('modulation.polarity.periods must be "common" or absent')
        self.drift_a = pf_tool.drift_sign(self.pol_a)
        self.drift_b = pf_tool.drift_sign(self.pol_b)
        self.time = {}
        self.epoch = {}
        tr0 = (self.transition_start - self.switch).days
        tr1 = (self.transition_end - self.switch).days
        for lab in model.grid:
            t = rotation_mid_days(model.rotation[lab], self.switch)
            self.time[lab] = t
            if self.family == "segmented-transition":
                self.epoch[lab] = "A" if t < tr0 else ("B" if t >= tr1 else "reversal")
            else:
                self.epoch[lab] = "A" if t < 0 else "B"
        self.global_names = list(LOGISTIC_SHARED) if self.family == "logistic" else []

    def heliosphere(self) -> dict:
        """The polarity per period that M1's binding names follow (the reversal segment is rebound below)."""
        return {lab: {"polarity": self.pol_a if (e == "A" or (e == "reversal" and self.time[lab] < 0)) else self.pol_b}
                for lab, e in self.epoch.items()}

    def rebind(self, model):
        for lab in model.grid:
            if self.epoch[lab] == "reversal":
                model.bindings[lab] = {"phi_gv": f"phi_{lab}_gv", "drift_gv": f"{REVERSAL_PREFIX}_{lab}_neg_gv",
                                       "R0_mod_gv": "R0_mod_gv"}

    def set_bounds(self, model):
        pf_tool = _tools()[0]
        need = list(self.global_names) + (["ffsign_dphi"] if "reversal" in self.epoch.values() else [])
        unknown = set(self.cfg_bounds) - set(need) - {"drift"}
        if unknown:
            raise pf_tool.FitInputError(f"modulation.polarity.bounds: unknown {sorted(unknown)} (needs {need})")
        if "drift" in self.cfg_bounds:      # optional: the per-period drift amplitude as an unconstrained estimator
            need = need + ["drift"]
        for k in need:
            b = self.cfg_bounds.get(k)
            if not isinstance(b, list) or len(b) != 2:
                raise pf_tool.FitInputError(f"modulation.polarity.bounds.{k} = [min, max] is required")
            lo, hi = (pf_tool._num(v, f"polarity.bounds.{k}") for v in b)
            if not lo < hi or (k == "transition_days" and lo <= 0):
                raise pf_tool.FitInputError(f"modulation.polarity.bounds.{k}: min < max (transition_days > 0)")
            if k == "drift":
                if lo < 0 and model.rigidity_side != "toa":
                    raise pf_tool.FitInputError("a negative drift bound needs rigidity_side toa (M1's solve_phi takes "
                                                "potentials >= 0)")
                for g, lab in enumerate(model.grid):
                    n = model.bindings[lab].get("drift_gv")
                    if isinstance(n, str) and n.startswith("cholis_drift_"):
                        model.name_bounds[n] = (lo, hi)
                self.drift_bounds = (lo, hi)
            elif k == "ffsign_dphi":
                for lab in model.grid:
                    if self.epoch[lab] == "reversal":
                        model.name_bounds[f"{REVERSAL_PREFIX}_{lab}_neg_gv"] = (lo, hi)
            else:
                model.name_bounds[k] = (lo, hi)

    def listed_shared(self, model) -> list:
        """The time-independent shared parameters this family lists before the fit (T2-5)."""
        return sorted(set(n for n in model.global_names))

    def check_count(self, model) -> dict:
        """T2-5: modulation parameters = periods x signs + the listed shared ones; a shared parameter may not depend
        on time or epoch, and one parameter set per epoch is refused, also when declared as shared."""
        pf_tool = _tools()[0]
        listed = self.listed_shared(model)
        decl = self.declared_shared
        if not isinstance(decl, list) or not all(isinstance(x, str) for x in decl):
            raise pf_tool.FitRefused("per-epoch-parameters" if isinstance(decl, dict) else "shared-not-declared",
                                     "modulation.polarity.shared must list, before the fit, the names of the "
                                     f"time-independent shared parameters ({listed}); a per-epoch mapping is refused")
        labels = set(model.grid)
        timed = [x for x in decl if any(t in x.lower() for t in EPOCH_TOKENS) or any(f"_{lab}_" in x or x.endswith(
            f"_{lab}") for lab in labels) or x.lower().endswith(("_a", "_b", "_a_gv", "_b_gv"))]
        if timed:
            raise pf_tool.FitRefused("per-epoch-parameters", f"declared shared parameters {timed} depend on time or "
                                     "epoch: a shared parameter is time-independent, and one parameter set per "
                                     "epoch is refused (one phi per period, P18)")
        if sorted(set(decl)) != listed or len(decl) != len(set(decl)):
            raise pf_tool.FitRefused("shared-parameters-mismatch", f"declared shared {sorted(decl)} differ from the "
                                     f"parameters the model lists {listed}")
        signs = sorted({s.charge_sign for s in model.series})
        per_period = {}
        for g, lab in enumerate(model.grid):
            names = [n for n in model.vnames[g] if n]
            per_period[lab] = names
            present = {s.charge_sign for s in model.series if lab in set(s.periods)}
            if len(names) != len(signs) or present != set(signs):
                raise pf_tool.FitRefused("parameter-count", f"period {lab}: {len(names)} modulation parameters for "
                                         f"signs {sorted(present)}; periods x signs is required (T2-5)")
        n_per = sum(len(v) for v in per_period.values())
        total = n_per + len(listed)
        if total != len(model.grid) * len(signs) + len(listed):
            raise pf_tool.FitRefused("parameter-count", "internal count mismatch")
        return {"periods": len(model.grid), "signs": signs, "per_period_parameters": n_per,
                "shared_listed": listed, "shared_declared": sorted(decl), "fixed_shared": sorted(
                    n for n in listed if n in model.fixed), "total_modulation_parameters": total,
                "rule": "periods x signs + listed time-independent shared parameters (T2-5)"}

    def weights(self, sign: str, t, glob: dict):
        """Weight of the drift amplitude on charge sign `sign` at times t (days after switch_date)."""
        t = np.asarray(t, dtype=float)
        if self.family == "logistic":
            x = -DELTA_80 * (t - glob["t_half_days"]) / glob["transition_days"]
            ell = 0.5 * (1.0 + np.tanh(-0.5 * x))          # 1 / (1 + exp(x)), overflow-free
            return (1.0 - ell) * (sign == self.drift_a) + ell * (sign == self.drift_b)
        era_b = np.array([self.epoch_at(v) == "B" for v in t])
        return np.where(era_b, float(sign == self.drift_b), float(sign == self.drift_a))

    def epoch_at(self, t):
        if self.family == "segmented-transition":
            tr0, tr1 = (self.transition_start - self.switch).days, (self.transition_end - self.switch).days
            return "A" if t < tr0 else ("B" if t >= tr1 else "reversal")
        return "A" if t < 0 else "B"

    def phi_eff(self, model, s, curve, V, glob, gidx):
        """phi_eff per (row, bin, node): phi + w_s(t) drift shape(R, beta; R0) in the eras, phi (+ dphi for the
        negative sign) in the reversal segment. R and beta at TOA in closed form (checked against M1's solve_phi);
        rigidity_side lis through M1's solve_phi with the weighted amplitude."""
        _, m1, _ = _tools()
        labs = [model.grid[g] for g in gidx]
        t = np.array([self.time[lab] for lab in labs])
        rev = np.array([self.epoch[lab] == "reversal" for lab in labs])
        jp, jd = model.slots.index("phi_gv"), model.slots.index("drift_gv")
        phi, second = V[gidx, jp], V[gidx, jd]
        w = self.weights(s.charge_sign, t, glob)
        amp = np.where(rev, 0.0, w * second)
        off = np.where(rev & (s.charge_sign == "neg"), second, 0.0)
        r0 = glob["R0_mod_gv"]
        if model.rigidity_side == "toa":
            p = s.nodes_r * curve.z
            ek = np.sqrt(p * p + curve.mass ** 2) - curve.mass
            beta = p / (ek + curve.mass)
            shape = m1.drift_shape(s.nodes_r, beta, r0)
            return (phi + off)[:, None, None] + amp[:, None, None] * shape[None, :, :]
        out = np.empty((len(labs),) + s.nodes_r.shape)
        p = s.nodes_r * curve.z
        ek = np.sqrt(p * p + curve.mass ** 2) - curve.mass
        other = "neg" if s.charge_sign == "pos" else "pos"     # H(-qA) = 1, the weight carries the sign dependence
        inputs = {"charge_sign": s.charge_sign, "polarity": other, "rigidity_side": "lis"}
        for k in range(len(labs)):
            par = {"phi_gv": float(phi[k] + off[k]), "drift_gv": float(amp[k]), "R0_mod_gv": r0}
            for idx in np.ndindex(ek.shape):
                out[(k,) + idx] = m1.solve_phi("cholis2016-per-period", par, float(ek[idx]), curve.mass, curve.z,
                                               inputs)[0]
        return out

    def describe(self) -> dict:
        counts = {e: sum(1 for v in self.epoch.values() if v == e) for e in ("A", "reversal", "B")}
        return {"family": self.family, "reference_family": REFERENCE_FAMILY, "era_a_polarity": self.pol_a,
                "era_b_polarity": self.pol_b, "drifting_sign": {"A": self.drift_a, "B": self.drift_b},
                "switch_date": self.switch.isoformat(), "transition": {"start": self.transition_start.isoformat(),
                                                                       "end": self.transition_end.isoformat()},
                "transition_used": self.family == "segmented-transition", "source": self.source,
                "time_of_period": "midpoint of its Bartels rotation, days after switch_date",
                "delta_80": DELTA_80 if self.family == "logistic" else None,
                "epoch_of_period": dict(self.epoch), "periods_per_epoch": counts,
                "edges_committed_before_fit": "inputs only, never fitted (R9)"}

    def meaning(self) -> dict:
        out = {}
        if self.family == "segmented-transition":
            out[f"{REVERSAL_PREFIX}_<period>_neg_gv"] = ("reversal segment only: the negative sign's force-field "
                                                         "potential minus phi_<period>_gv (no drift term there)")
        if self.family == "logistic":
            out["cholis_drift_<period>_<s>_gv"] = ("logistic family: the period's drift amplitude, on the two signs "
                                                   "with weights 1 - L(t) (era A drifting sign) and L(t) (era B)")
            out["t_half_days"] = "logistic midpoint, days after switch_date (time-independent, shared)"
            out["transition_days"] = "logistic 10%-90% duration Delta t in days (Delta_80 = 4.39; shared)"
        return out


def run_gate(cfg: dict, base: Path) -> dict:
    """T2-1 alone: build the series of a configuration (its periods restricted to the common ones when
    modulation.polarity.periods is "common") and run charge_sign_gate; no fit."""
    pf_tool = _tools()[0]
    cov_cfg = (cfg or {}).get("covariance") or {}
    h2 = _tools()[2]
    lpath = Path(cov_cfg.get("lengths", ""))
    lpath = lpath if lpath.is_absolute() else base / lpath
    try:
        ldoc = h2.load_json(lpath)
        lengths = h2.Lengths(ldoc, lpath.name)
    except h2.InputError as exc:
        raise pf_tool.FitInputError(f"covariance.lengths: {exc}") from None
    rule = (ldoc.get("nuisance_prior_rule") or {}).get("eigen_fraction_min")
    pol = ((cfg.get("modulation") or {}).get("polarity") or {})
    keep = common_periods(cfg.get("series") or [], base) if pol.get("periods") == "common" else None
    lis = (cfg.get("lis") or {}).get("species") or {}
    series = [Series(e, base, lis, cfg.get("status") == "synthetic", lengths, float(cov_cfg.get("scale", 1.0)),
                     rule, keep) for e in cfg.get("series") or []]
    return {"tool": "modulation_series_fit.py", "label": LABEL, "command": "gate", "status": "ok",
            "gate": charge_sign_gate(series)}


def _family_config(cfg: dict, family: str) -> tuple[dict, dict]:
    """(SeriesModel configuration of one family, its families entry) from a families configuration."""
    pf_tool = _tools()[0]
    fams = cfg.get("families")
    if not isinstance(fams, dict) or set(fams) != set(FAMILIES):
        raise pf_tool.FitInputError(f"families must give each of {list(FAMILIES)}: {{shared, start}}")
    entry = pf_tool._keys(fams[family] or {}, ["shared", "start", "start_scan"], f"families.{family}")
    scan = entry.get("start_scan")
    if scan is not None and (not isinstance(scan, dict) or len(scan) != 1
                             or not all(isinstance(v, (int, float)) for v in next(iter(scan.values())) or [None])):
        raise pf_tool.FitInputError(f"families.{family}.start_scan = {{one parameter: [start values]}}")
    out = {k: copy.deepcopy(v) for k, v in cfg.items() if k not in ("families", "toys")}
    mod = out.setdefault("modulation", {})
    pol = dict(mod.get("polarity") or {})
    if "family" in pol or "shared" in pol:
        raise pf_tool.FitInputError("families: modulation.polarity gives the epochs only; family and shared come "
                                    "from families.<family>")
    pol.update(family=family, shared=entry.get("shared"))
    if family != "logistic":
        pol["bounds"] = {k: v for k, v in (pol.get("bounds") or {}).items() if k not in LOGISTIC_SHARED}
    if family != "segmented-transition":
        pol["bounds"] = {k: v for k, v in (pol.get("bounds") or {}).items() if k != "ffsign_dphi"}
    mod["polarity"] = pol
    start = dict(out.get("start") or {})
    start.update(entry.get("start") or {})
    out["start"] = start
    return out, entry


def family_starts(model, start: dict, entry: dict) -> list:
    """The starts of one family's fit: its start, or one start per value of its committed start_scan (a
    multi-start over a parameter whose -ln L has several minima, e.g. the logistic midpoint); the fit keeps the usable
    one with the lowest -2 ln L."""
    scan = entry.get("start_scan")
    if not scan:
        return [start]
    (name, values), = scan.items()
    if name not in model.all_names:
        raise _tools()[0].FitInputError(f"start_scan names an unknown parameter {name}")
    return [dict(start, **{name: float(v)}) for v in values]


def _best(tries: list) -> tuple:
    """(index, entry) of the usable try with the lowest -2 ln L, else (None, None)."""
    ok = [(k, t) for k, t in enumerate(tries) if t.get("reason") in USABLE_REASONS and t.get("m2lnl") is not None]
    return min(ok, key=lambda kt: kt[1]["m2lnl"]) if ok else (None, None)


def family_deltas(chi2: dict) -> dict:
    """Delta chi2 = chi2(reference) - chi2(alternative) for each alternative, and the nested pair
    chi2(two-era) - chi2(logistic) (two-era is the logistic at the Delta t = 0 boundary with t_half at the switch)."""
    ref = chi2.get(REFERENCE_FAMILY)
    out = {}
    for alt in ("logistic", "two-era"):
        out[f"{REFERENCE_FAMILY}_minus_{alt}"] = None if ref is None or chi2.get(alt) is None else ref - chi2[alt]
    a, b = chi2.get("two-era"), chi2.get("logistic")
    out["two-era_minus_logistic"] = None if a is None or b is None else a - b
    return out


def run_families(cfg: dict, base: Path) -> dict:
    """The three polarity families on the same data, at every tau alternative: fits and the Delta chi2 table."""
    pf_tool = _tools()[0]
    if not isinstance(cfg, dict) or cfg.get("status") == "synthetic" or cfg.get("closure") is not None:
        raise pf_tool.FitInputError("families takes observed or user data; synthetic toys run family-toys")
    out = {"tool": "modulation_series_fit.py", "label": LABEL, "command": "families", "families": {}}
    chi2 = {}
    built = {}
    for fam in FAMILIES:          # every family is built and checked (T2-1, T2-5) before any fit
        fcfg, _ = _family_config(cfg, fam)
        model = SeriesModel(fcfg, base)
        if len(set(model.taus)) < MIN_TAU_ALTERNATIVES:
            raise pf_tool.FitInputError(f"covariance.tau_corr_days needs at least {MIN_TAU_ALTERNATIVES} alternatives")
        _, entry = _family_config(cfg, fam)
        built[fam] = (model, family_starts(model, _start(model, fcfg.get("start"), pf_tool), entry))
    for fam in FAMILIES:
        model, starts = built[fam]
        head = _header(model)
        fits = []
        for tau in model.taus:
            covs = [s.covariance(tau) for s in model.series]
            tries = []
            for start in starts:
                try:
                    f = fit_one(model, tau, [s.y_record for s in model.series], covs, start)
                except (ValueError, np.linalg.LinAlgError, FloatingPointError) as exc:
                    f = {"tau_corr_days": tau, "status": "failed", "reason": "numerical-failure",
                         "detail": str(exc)[:300]}
                if f.get("chi2") is not None and f.get("nuisance_penalty") is not None:
                    f["m2lnl"] = f["chi2"] + f["nuisance_penalty"]
                tries.append(f)
            k, f = _best(tries)
            if f is None:
                f = tries[0]
            if len(starts) > 1:
                f = dict(f, start_scan=[{"start": {n: st[n] for n in starts[0] if st[n] != starts[0][n]} or "first",
                                         "reason": t.get("reason"), "m2lnl": t.get("m2lnl")}
                                        for st, t in zip(starts, tries)], start_scan_used=k)
            fits.append(f)
            if f.get("reason") in USABLE_REASONS and f.get("chi2") is not None:
                chi2.setdefault(tau, {})[fam] = f["chi2"] + f["nuisance_penalty"]
        out["families"][fam] = {"header": head, "fits": fits}
    taus = sorted({f["tau_corr_days"] for v in out["families"].values() for f in v["fits"]})
    out["delta_chi2"] = [{"tau_corr_days": t, "chi2": chi2.get(t, {}), **family_deltas(chi2.get(t, {}))} for t in taus]
    out["delta_chi2_definition"] = ("-2 ln L (chi2 plus the nuisance penalty) of the reference minus that of the "
                                    "alternative, from every fit that reached a confirmed minimum (also one with a "
                                    "parameter on a bound, whose status is recorded); positive favours the "
                                    "alternative. Families "
                                    "are not nested (P24): calibrate by toys generated under each family in turn "
                                    "(family-toys); two-era vs logistic is the nested pair (boundary Delta t = 0)")
    out["status"] = "ok" if all(f["status"] == "ok" for v in out["families"].values() for f in v["fits"]) \
        else "not-converged"
    return out


def run_family_toys(cfg: dict, base: Path) -> dict:
    """Toys generated under one family at a given point (its fit to the data), each fitted by all three families.
    toys: {generate, truth (every non-nuisance parameter of that family), tau_corr_days, n, first, seed}. Each family
    starts from families.<family>.start (recorded, with whether it equals the generating truth)."""
    pf_tool = _tools()[0]
    from core.stats.toy_ensemble import toy_seed
    toys = pf_tool._keys(cfg.get("toys") or {}, ["generate", "truth", "tau_corr_days", "n", "first", "seed",
                                                  "return_parameters"], "toys")
    keep_x = toys.get("return_parameters") is True   # every fitted value (a stand-in data fit feeding later toys)
    gen = toys.get("generate")
    if gen not in FAMILIES:
        raise pf_tool.FitInputError(f"toys.generate must be one of {list(FAMILIES)}")
    tau = pf_tool._num(toys.get("tau_corr_days"), "toys.tau_corr_days")
    n_toys = pf_tool._int(toys.get("n"), "toys.n", 1, 100000)
    first = pf_tool._int(toys.get("first", 0), "toys.first", 0, 10 ** 9)
    seed = pf_tool._int(toys.get("seed"), "toys.seed", 0, 2 ** 31 - 1)
    models, starts = {}, {}
    for fam in FAMILIES:
        fcfg, _ = _family_config(cfg, fam)
        fcfg["status"] = cfg.get("status")
        models[fam] = SeriesModel(fcfg, base)
        _, entry = _family_config(cfg, fam)
        starts[fam] = family_starts(models[fam], _start(models[fam], fcfg.get("start"), pf_tool), entry)
    gm = models[gen]
    truth = {n: pf_tool._num(v, f"toys.truth.{n}") for n, v in (toys.get("truth") or {}).items()}
    want = [n for n in gm.all_names if n not in gm.nuisance_names]
    if set(truth) != set(want):
        raise pf_tool.FitInputError(f"toys.truth must give every parameter of {gen} but the nuisances: missing "
                                    f"{sorted(set(want) - set(truth))}, unknown {sorted(set(truth) - set(want))}")
    truth.update({n: 0.0 for n in gm.nuisance_names})
    lis_p, glob, V, _ = gm.unpack(truth)
    curves = gm.source.evaluate(lis_p)
    bases = [gm.base_mean(s, curves, V, glob) for s in gm.series]
    covs = []
    for s, mu in zip(gm.series, bases):
        sc = (mu / s.y_record).ravel()
        covs.append(s.covariance(tau) * np.outer(sc, sc))
    weights = weights_of(covs)
    rows = []
    for i in range(first, first + n_toys):
        tseed = toy_seed(seed, i)
        rng = np.random.default_rng(tseed)
        b_true = rng.standard_normal(len(gm.nuisance_names))
        ys = []
        for s, sl, mu, (_, ch) in zip(gm.series, gm.nu_slices(), bases, weights):
            m_ = (mu * s.nuisance_factor(b_true[sl])).ravel()
            ys.append((m_ + ch @ rng.standard_normal(m_.size)).reshape(mu.shape))
        row = {"index": i, "seed": tseed, "fits": {}}
        for fam in FAMILIES:
            tries = []
            for st in starts[fam]:
                fitter = Fitter(models[fam], tau, ys, weights)
                try:
                    res = fitter.fit(st)
                    b_fit = res["state"][3]
                    tries.append({"converged": res["converged"], "reason": res["reason"], "chi2": res["chi2"],
                                  "m2lnl": res["chi2"] + float(b_fit @ b_fit), "at_bound": res["at_bound"],
                                  "edm": res["edm"], "edm_free_subspace": res["edm_free_subspace"],
                                  "outer_iterations": res["outer_iterations"],
                                  "shared": {n: float(res["x"][models[fam].names.index(n)])
                                             for n in models[fam].u_glob}})
                    if keep_x:
                        tries[-1]["parameters"] = dict(models[fam].fixed, **{
                            n: float(v) for n, v in zip(models[fam].names, res["x"])})
                except SeriesNotConverged as exc:
                    tries.append({"converged": False, "reason": exc.reason, "chi2": exc.info.get("chi2")})
                except pf_tool.FitRefused as exc:
                    tries.append({"converged": False, "reason": exc.reason})
                except (ValueError, np.linalg.LinAlgError, FloatingPointError) as exc:
                    tries.append({"converged": False, "reason": "numerical-failure", "detail": str(exc)[:300]})
            k, best = _best(tries)
            row["fits"][fam] = best if best is not None else tries[0]
            if len(tries) > 1:
                row["fits"][fam] = dict(row["fits"][fam], start_scan_used=k,
                                        start_scan=[{"reason": t.get("reason"), "m2lnl": t.get("m2lnl")}
                                                    for t in tries])
        ok = all(row["fits"][f].get("reason", "failed") in USABLE_REASONS and "m2lnl" in row["fits"][f]
                 for f in FAMILIES)
        row["all_usable"] = ok
        row["delta_chi2"] = family_deltas({f: row["fits"][f]["m2lnl"] for f in FAMILIES}) if ok else None
        rows.append(row)
    return {"tool": "modulation_series_fit.py", "label": LABEL, "status": "ok", "command": "family-toys",
            "status_label": cfg.get("status"), "generate": gen, "tau_corr_days": tau, "n": n_toys, "first": first,
            "seed": seed, "truth": {n: truth[n] for n in want},
            "start_equals_truth": {f: [all(st.get(n) == truth.get(n) for n in want if n in st) for st in starts[f]]
                                   for f in FAMILIES},
            "nuisance_generation": "b_true ~ N(0, 1) per toy; every fit's prior is centred at 0",
            "covariance_scaling": "C(tau) of each record scaled bin by bin to the generating prediction",
            "toys": rows}


def failed_toy_pilot(pilot: dict) -> dict:
    """The failed-toy rule's input from a family-toys pilot output: a toy fails unless all its family fits are
    usable (all_usable)."""
    toys = pilot.get("toys") or []
    if not toys:
        raise _tools()[0].FitInputError("the failed-toy pilot has no toys")
    return {"pilot_failures": sum(1 for t in toys if not t.get("all_usable")), "pilot_toys": len(toys)}


def calibrate_families(observed: dict, toy_docs: list, failed_toy_rule: dict | None = None) -> dict:
    """Toy-calibrated p-values of the observed Delta chi2 (families result) from family-toys outputs. For
    D = chi2(reference) - chi2(alt): under the reference, p = P(D_toy >= D_obs); under the alternative,
    p = P(D_toy <= D_obs). Nested pair N = chi2(two-era) - chi2(logistic): under two-era, p = P(N_toy >= N_obs), with
    the Chernoff value (1/2 chi2_1 + 1/2 chi2_2) beside it as a reference only: with a positive floor on Delta t the
    pair is only approximately nested and t_half is not identifiable at Delta t -> 0, so the mixture does not apply.
    The p-values use the usable toys only; beside each: k of n_usable, the conservative bracket [k/n, (k + f)/n] over
    all n toys with the f failed ones counted in neither or in the tail, the binomial Monte Carlo error, and "< 1/n"
    with the 95% upper limit when k = 0.
    failed_toy_rule {pilot_failures f, pilot_toys n_p} (failed_toy_pilot): T1's rule relative to the pilot, per set
    of n toys mu = n (f + 1) / (n_p + 2); a set with more failures than the 99.9% Poisson quantile of mu is not
    calibrated (calibrated false, every p null) and the result's status is partial. Without a rule, calibrated is
    null (not judged)."""
    out = []
    uncalibrated = []
    for row in observed.get("delta_chi2", []):
        tau = row["tau_corr_days"]
        res = {"tau_corr_days": tau, "observed": {k: row.get(k) for k in row if k.endswith(("logistic", "two-era"))},
               "calibration": {}}
        for doc in toy_docs:
            if doc.get("tau_corr_days") != tau:
                continue
            gen = doc["generate"]
            ok = [t for t in doc["toys"] if t.get("all_usable")]
            c = res["calibration"].setdefault(gen, {"n_toys": 0, "n_failed": 0, "deltas": {}})
            c["n_toys"] += len(doc["toys"])
            c["n_failed"] += len(doc["toys"]) - len(ok)
            for t in ok:
                for k, v in t["delta_chi2"].items():
                    c["deltas"].setdefault(k, []).append(v)
        for gen, c in res["calibration"].items():
            if failed_toy_rule is None:
                c["failed_toy_rule"], c["calibrated"] = None, None
            else:
                f, n_p = int(failed_toy_rule["pilot_failures"]), int(failed_toy_rule["pilot_toys"])
                mu = c["n_toys"] * (f + 1) / (n_p + 2)
                thr = int(stats.poisson.ppf(0.999, mu))
                c["failed_toy_rule"] = {"rule": "T1: mu = n (f + 1) / (n_pilot + 2); judged when failures <= the "
                                                "99.9% Poisson quantile of mu", "pilot_failures": f,
                                        "pilot_toys": n_p, "n_toys": c["n_toys"], "mu": mu, "threshold": thr,
                                        "failures": c["n_failed"], "judged": c["n_failed"] <= thr}
                c["calibrated"] = c["n_failed"] <= thr
                if not c["calibrated"]:
                    uncalibrated.append({"tau_corr_days": tau, "generate": gen, "failures": c["n_failed"],
                                         "threshold": thr})
            c["p_values"] = {}
            for k, vals in c["deltas"].items():
                obs = res["observed"].get(k)
                if obs is None or not vals:
                    continue
                v = np.asarray(vals)
                if k == "two-era_minus_logistic":
                    if gen != "two-era":
                        continue
                    tail, side = v >= obs, "upper (null two-era)"
                else:
                    alt = k.split("_minus_")[1]
                    if gen == REFERENCE_FAMILY:
                        tail, side = v >= obs, "upper (null reference)"
                    elif gen == alt:
                        tail, side = v <= obs, f"lower (null {alt})"
                    else:
                        continue
                if c["calibrated"] is False:
                    c["p_values"][k] = {"p": None, "side": side, "reason": "not calibrated: failed-toy rule"}
                    continue
                kk, nu, n = int(np.sum(tail)), int(v.size), c["n_toys"]
                p = kk / nu
                ent = {"p": float(np.mean(tail)), "side": side, "k": kk, "n_usable": nu,
                       "p_text": f"< 1/{nu} (0 of {nu})" if kk == 0 else f"{p:.3f}",
                       "bracket": [kk / n, (kk + c["n_failed"]) / n],
                       "mc_error": float(math.sqrt(p * (1 - p) / nu)) if kk else None}
                if kk == 0:     # no binomial error at k = 0: the 95% upper limit instead (about 3/n)
                    ent["upper_limit_95"] = float(1.0 - 0.05 ** (1.0 / nu))
                if k == "two-era_minus_logistic":
                    ent["chernoff_reference_p"] = float(0.5 * stats.chi2.sf(max(obs, 0), 1)
                                                        + 0.5 * stats.chi2.sf(max(obs, 0), 2))
                c["p_values"][k] = ent
            c["deltas"] = {k: {"n": len(v), "mean": float(np.mean(v)), "sd": float(np.std(v, ddof=1)) if len(v) > 1
                               else None} for k, v in c["deltas"].items()}
        out.append(res)
    return {"status": "partial" if uncalibrated else "ok", "calibration": out, "uncalibrated_sets": uncalibrated,
            "failed_toy_rule": failed_toy_rule}


# ----------------------------------------------------------------------- T2 step 2b: the C90 ratio logistic fit
C90_RANGE_GEV = (1.0, 21.0)     # C90: fits over 1-21 GeV; bins fully inside (C248: n_E = 32, 14 below 6 GeV)
C90_SPLIT_GEV = 6.0             # C90: four free parameters below 6 GeV; Delta t fixed and Eq. (18) above
C90_T_REV = "2013-07-01"        # C90 / S42: t_rev = 1 July 2013, the centre of the period without defined polarity


def logistic_fraction(t, t_half, dt):
    """1 / (exp(-(t - t_half) / (dt / Delta_80)) + 1), overflow-free."""
    return 0.5 * (1.0 + np.tanh(0.5 * DELTA_80 * (np.asarray(t, dtype=float) - t_half) / dt))


def c90_ratio(t, r0, c, t_half, dt):
    """C90 Eq. (17) (S42 Eq. 3): R_e(t) = R0 [1 + C / (exp(-(t - t_1/2) / (Delta t / Delta_80)) + 1)]."""
    return r0 * (1.0 + c * logistic_fraction(t, t_half, dt))


def _c90_jac(t, r0, c, th, dt):
    """d R / d (r0, c, t_half, dt) at times t (columns)."""
    ell = logistic_fraction(t, th, dt)
    dl = ell * (1.0 - ell)
    return np.stack([1.0 + c * ell, r0 * ell, -r0 * c * dl * DELTA_80 / dt,
                     -r0 * c * dl * DELTA_80 * (t - th) / dt ** 2], axis=-1)


def _c90_hess(t, r0, c, th, dt):
    """Second derivatives of R at times t in (r0, c, t_half, dt): shape (len(t), 4, 4). With u = Delta_80 (t - t_half)
    / dt, l = 1 / (1 + exp(-u)), g = l (1 - l) and g' = g (1 - 2 l): u_th = -Delta_80 / dt, u_dt = -u / dt,
    u_th,dt = Delta_80 / dt^2, u_dt,dt = 2 u / dt^2, u_th,th = 0."""
    t = np.asarray(t, dtype=float)
    ell = logistic_fraction(t, th, dt)
    g = ell * (1.0 - ell)
    gp = g * (1.0 - 2.0 * ell)
    u = DELTA_80 * (t - th) / dt
    u_th = np.full_like(t, -DELTA_80 / dt)
    u_dt = -u / dt
    H = np.zeros(t.shape + (4, 4))
    H[:, 0, 1] = ell
    H[:, 0, 2] = c * g * u_th
    H[:, 0, 3] = c * g * u_dt
    H[:, 1, 2] = r0 * g * u_th
    H[:, 1, 3] = r0 * g * u_dt
    H[:, 2, 2] = r0 * c * gp * u_th ** 2
    H[:, 2, 3] = r0 * c * (gp * u_th * u_dt + g * DELTA_80 / dt ** 2)
    H[:, 3, 3] = r0 * c * (gp * u_dt ** 2 + g * 2.0 * u / dt ** 2)
    iu = np.triu_indices(4, 1)
    H[:, iu[1], iu[0]] = H[:, iu[0], iu[1]]
    return H


def c90_first_order_bias(t, s_low, q, dt, cov1, J1) -> np.ndarray:
    """First-order (O(1/n)) bias of the joint stage-1 least-squares estimate (Box 1971, J. R. Stat. Soc. B 33, 171;
    the nonlinear-regression bias b = -1/2 V F^T d, d_n = tr(V H_n), F the whitened model Jacobian, H_n the whitened
    Hessian of point n, V = (F^T F)^-1), evaluated at the estimate. t: times; s_low: (len(t), nl) errors of the low
    bins; q: (nl, 3) per-bin (R0, C, t_half); cov1 = V in the stage-1 order (Delta t, then R0_k, C_k, t_half_k);
    J1 the Jacobian of the whitened residuals (-F), rows ordered as (time, bin)."""
    nl = q.shape[0]
    d = np.zeros((t.size, nl))
    for k in range(nl):
        H = _c90_hess(t, q[k, 0], q[k, 1], q[k, 2], dt) / s_low[:, k][:, None, None]
        idx = [1 + 3 * k, 2 + 3 * k, 3 + 3 * k, 0]
        d[:, k] = np.einsum("ab,nab->n", cov1[np.ix_(idx, idx)], H)
    return 0.5 * cov1 @ (J1.T @ d.ravel())       # -1/2 V F^T d with F = -J1


class RatioData:
    """A per-rotation ratio record (one binned payload per Bartels rotation, in energy) as arrays: times (days after
    t_rev, rotation midpoints), the bins fully inside the range split at C90_SPLIT_GEV, values and errors
    (statistical and systematic added in quadrature, uncorrelated: no correlation is published, P23)."""

    def __init__(self, record: dict, t_rev: str = C90_T_REV, rng_gev=C90_RANGE_GEV, split=C90_SPLIT_GEV,
                 energy_point: str = "geometric-centre"):
        pf_tool = _tools()[0]
        ext = record.get("extension") or {}
        pkey = [k for k in ext if k == "periods" or k.endswith(":periods")]
        if len(pkey) != 1:
            raise pf_tool.FitInputError("the ratio record has no per-period payload")
        periods = ext[pkey[0]]
        var = ((ext.get("observable") or {}).get("variables") or [{}])[0]
        self.axis = {"variable": var.get("name"), "unit": var.get("unit")}
        edges = np.asarray(periods[0]["data"]["edges"], dtype=float)
        for q in periods:
            if q["data"]["edges"] != periods[0]["data"]["edges"]:
                raise pf_tool.FitInputError(f"period {q.get('period')}: bin edges differ")
        lo, hi = edges[:-1], edges[1:]
        keep = np.where((lo >= rng_gev[0] - 1e-12) & (hi <= rng_gev[1] + 1e-12))[0]
        if keep.size == 0:
            raise pf_tool.FitInputError("no bin inside the C90 range")
        straddle = [i for i in keep if lo[i] < split < hi[i]]
        if straddle:
            raise pf_tool.FitInputError(f"bins straddle {split} GeV: {straddle}")
        self.edges_lo, self.edges_hi = lo[keep], hi[keep]
        if energy_point != "geometric-centre":
            raise pf_tool.FitInputError("energy_point: geometric-centre is the only choice (E of Eq. (18))")
        self.energy = np.sqrt(self.edges_lo * self.edges_hi)
        self.low = self.edges_hi <= split + 1e-12
        origin = _date(t_rev, "t_rev")
        self.t_rev = origin.isoformat()
        self.rotations = [int(q["bartels_rotation"]) for q in periods]
        self.periods = [q.get("period") for q in periods]
        self.t = np.array([rotation_mid_days(r, origin) for r in self.rotations])
        self.y = np.array([[float(q["data"]["values"][i]) for i in keep] for q in periods])
        var2 = np.zeros_like(self.y)
        for k, q in enumerate(periods):
            for u in q["data"].get("uncertainties") or []:
                var2[k] += np.array([float(u["values"][i]) for i in keep]) ** 2
        self.sigma = np.sqrt(var2)
        if np.any(self.sigma <= 0):
            raise pf_tool.FitInputError("every ratio needs a positive uncertainty")
        self.record_id = ext.get("dataset_id")

    def describe(self) -> dict:
        return {"record": self.record_id, "axis": self.axis, "rotations": len(self.rotations),
                "bins": int(self.energy.size), "bins_below_split": int(self.low.sum()),
                "bins_above_split": int((~self.low).sum()), "range_gev": list(C90_RANGE_GEV),
                "split_gev": C90_SPLIT_GEV, "t_rev": self.t_rev, "time_of_period": "rotation midpoint",
                "energy_of_bin": "geometric centre sqrt(E_lo E_hi), used only in Eq. (18)",
                "errors": "statistical and systematic in quadrature per point, uncorrelated (none published)"}


def _edm(g, H):
    try:
        return float(0.5 * g @ np.linalg.solve(H, g))
    except np.linalg.LinAlgError:
        return float("inf")


def _sandwich(M, cov):
    """M cov M^T. A per-bin stage 1 with an undetermined bin has infinite variances in cov where M is zero (the bin's
    zero weight); only the columns M uses enter then. A finite cov (every joint-form fit) takes the plain product."""
    if np.all(np.isfinite(cov)):
        return M @ cov @ M.T
    nz = np.flatnonzero(np.any(M != 0, axis=0))
    return M[:, nz] @ cov[np.ix_(nz, nz)] @ M[:, nz].T


def _c90_transition_undetermined(r, r0, c, si) -> bool:
    """True when no (t_half, Delta t) anywhere changes -ln L of the bin by more than EDM_TOL_BASE: moving them changes
    the model by R0 C (l' - l) with |l' - l| <= 1, so each whitened residual r_t by at most b_t = |R0 C| / sigma_t and
    |Delta chi2| <= sum (2 |r_t| b_t + b_t^2). Then the bin has no transition the data can see (C = 0 to the
    convergence tolerance) and its t_half and Delta t are not identified: the Hessian is singular in them, exactly
    (C = 0) or to roundoff (|C| ~ 1e-16), and whether its EDM can be evaluated depends on the BLAS kernels."""
    b = abs(r0 * c) / si
    return bool(0.5 * float(np.sum(2.0 * np.abs(r) * b + b * b)) <= _tools()[0].EDM_TOL_BASE)


def c90_fit(table: RatioData, y=None, start: dict | None = None, stage1: str = "joint") -> dict:
    """C90's procedure on one ratio table (values y, default the record's):
    stage 1, the bins below the split jointly: R0_i, C_i, t_half_i per bin and one common Delta t;
    stage 2, Eq. (18) t_half(E) - t_rev = tau (E/GeV)^rho fitted to the stage-1 t_half_i with their covariance (GLS);
    stage 3, each bin above the split: R0_i and C_i with Delta t fixed at stage 1 and t_half from Eq. (18).
    Uncertainties: stage 1 from its Hessian; tau, rho from the GLS; stage 3 conditional (as C90, Delta t and t_half
    fixed) and propagated (adding the uncertainty of Delta t, tau and rho by the implicit-function derivative; used for
    pulls). Converged when every stage's optimizer succeeded, its EDM <= EDM_TOL_BASE and its Hessian is positive
    definite; chi2 is reported in every case.
    stage1 = "per-bin" replaces stage 1 by C90's own form (S42: Eq. (3) fitted per energy bin, Delta t the best-fit
    constant of the per-bin values, Fig. 4a); see _c90_fit_per_bin. The default "joint" is T2's form, unchanged."""
    if stage1 == "per-bin":
        return _c90_fit_per_bin(table, y, start)
    if stage1 != "joint":
        raise _tools()[0].FitInputError('stage1: "joint" or "per-bin"')
    from scipy.optimize import least_squares
    pf_tool = _tools()[0]
    y = table.y if y is None else y
    s = table.sigma
    t = table.t
    lo_idx = np.where(table.low)[0]
    hi_idx = np.where(~table.low)[0]
    nl = lo_idx.size
    st = start or {}
    dt0 = float(st.get("transition_days", 600.0))
    th0 = float(st.get("t_half_days", 0.0))
    c0 = float(st.get("c", 0.5))
    r0_start = y[: min(10, y.shape[0])].mean(axis=0)

    def unpack1(p):
        return p[0], p[1:].reshape(nl, 3)

    def res1(p):
        dt, q = unpack1(p)
        m = c90_ratio(t[:, None], q[:, 0][None, :], q[:, 1][None, :], q[:, 2][None, :], dt)
        return ((y[:, lo_idx] - m) / s[:, lo_idx]).ravel()

    def jac1(p):
        dt, q = unpack1(p)
        J = np.zeros((t.size, nl, 1 + 3 * nl))
        for k in range(nl):
            d = _c90_jac(t, q[k, 0], q[k, 1], q[k, 2], dt) / s[:, lo_idx[k]][:, None]
            J[:, k, 1 + 3 * k:4 + 3 * k] = -d[:, :3]
            J[:, k, 0] = -d[:, 3]
        return J.reshape(t.size * nl, 1 + 3 * nl)

    p0 = np.concatenate([[dt0], np.column_stack([r0_start[lo_idx], np.full(nl, c0), np.full(nl, th0)]).ravel()])
    lb = np.concatenate([[1.0], np.tile([1e-12, -np.inf, -3000.0], nl)])
    ub = np.concatenate([[5000.0], np.tile([np.inf, np.inf, 5000.0], nl)])
    s1 = least_squares(res1, p0, jac=jac1, bounds=(lb, ub), method="trf", x_scale="jac", xtol=1e-14, ftol=1e-14,
                       gtol=1e-12, max_nfev=2000)
    J1 = jac1(s1.x)
    H1 = J1.T @ J1
    g1 = J1.T @ res1(s1.x)
    edm1 = _edm(g1, H1)
    try:
        np.linalg.cholesky(H1)
        cov1 = np.linalg.inv(H1)
        # T2 (fault injection, degenerate direction): a Hessian that is singular to rounding (C_i = 0 leaves t_half_i
        # undetermined) can pass the Cholesky test and give a covariance with non-positive variances
        pd1 = bool(np.all(np.isfinite(cov1)) and np.all(np.diag(cov1) > 0)) and not _c90_undetermined(cov1, lb, ub)
        if not pd1:
            cov1 = None
    except np.linalg.LinAlgError:
        cov1, pd1 = None, False
    dt_hat, q1 = unpack1(s1.x)
    chi2_low = (res1(s1.x).reshape(t.size, nl) ** 2).sum(axis=0)
    at_bound1 = bool(np.any(np.isclose(s1.x, lb) | np.isclose(s1.x, ub)))
    out = {"stage1": {"success": bool(s1.success), "edm": edm1, "positive_definite": pd1, "at_bound": at_bound1,
                      "chi2": float(chi2_low.sum()), "ndf": int(t.size * nl - (1 + 3 * nl)),
                      "transition_days": float(dt_hat),
                      "transition_days_sigma": None if cov1 is None else float(math.sqrt(cov1[0, 0]))}}
    conv = bool(s1.success) and pd1 and edm1 <= pf_tool.EDM_TOL_BASE and not at_bound1
    bins = []
    for k, i in enumerate(lo_idx):
        sig = None if cov1 is None else np.sqrt(np.diag(cov1)[1 + 3 * k:4 + 3 * k])
        bins.append({"bin": int(i), "e_lo_gev": float(table.edges_lo[i]), "e_hi_gev": float(table.edges_hi[i]),
                     "stage": 1, "r0": float(q1[k, 0]), "c": float(q1[k, 1]), "t_half_days": float(q1[k, 2]),
                     "sigma": None if sig is None else {"r0": float(sig[0]), "c": float(sig[1]),
                                                        "t_half_days": float(sig[2])},
                     "chi2": float(chi2_low[k]), "ndf_bin": int(t.size - 3)})
    out["bins"] = bins
    out["converged"] = conv
    if not conv:
        out["reason"] = "stage-1-not-converged"
        out["chi2_total"] = float(chi2_low.sum())
        return out
    # FUP4-BENCH (sci-fix C90-FIT-DT-FIRST-ORDER-BIAS): the reported Delta t is the maximum-likelihood estimate minus
    # its first-order bias (Box 1971; about -2.0 d, -0.088 sigma, at the T2-4 truth, where the closure measured
    # -0.075 and -0.134 sigma); stages 2 and 3 stay the maximum-likelihood chain (they use transition_days_mle)
    bias = c90_first_order_bias(t, s[:, lo_idx], q1, dt_hat, cov1, J1)
    dt_rep = float(dt_hat - bias[0])
    out["stage1"].update(transition_days=dt_rep, transition_days_mle=float(dt_hat),
                         transition_days_first_order_bias=float(bias[0]),
                         bias_correction="first order (Box 1971), Delta t only; stages 2 and 3 use the "
                                         "maximum-likelihood Delta t")
    # stage 2: Eq. (18) by GLS on the stage-1 t_half
    th_idx = np.array([1 + 3 * k + 2 for k in range(nl)])
    dt_row = np.zeros(cov1.shape[0])
    dt_row[0] = 1.0
    res = _c90_stages_2_3(table, y, out, bins, cov1, th_idx, q1[:, 2], dt_hat, dt_row)
    if "shared" in res:
        res["shared"]["values"][0] = dt_rep
        res["shared"]["transition_days_mle"] = float(dt_hat)
    return res


def _c90_fit_per_bin(table: RatioData, y=None, start: dict | None = None) -> dict:
    """C90's stage 1 as S42 states it (R4, escalation 53): each bin below the split fitted on its own with
    (R0_i, C_i, t_half_i, Delta t_i) free (the joint form's bounds and starts); the common Delta t is the weighted
    constant fit to the Delta t_i (weights 1 / sigma_i^2 from each bin's Hessian; the bins are independent, as the
    record's errors are), whose chi2 against ndf = n - 1 is the energy-independence test; then stages 2 and 3 as in
    the joint form, Eq. (18) by GLS on the per-bin t_half_i (a diagonal covariance: one block per bin) and the
    Delta t error propagated through the constant fit's weights. Converged when every bin's fit succeeded, has
    EDM <= EDM_TOL_BASE, a positive-definite Hessian and no parameter on a bound, and stages 2 and 3 converge; no
    bin is dropped. A bin without a visible transition (_c90_transition_undetermined) is undetermined: its t_half_i
    and Delta t_i are held at the starts with infinite variance (weight 0 in the constant fit and Eq. (18)), and the
    rules apply to its (R0_i, C_i) only; fewer than three determined bins stop the fit (stage-1-undetermined)."""
    from scipy.optimize import least_squares
    pf_tool = _tools()[0]
    y = table.y if y is None else y
    s = table.sigma
    t = table.t
    lo_idx = np.where(table.low)[0]
    nl = lo_idx.size
    st = start or {}
    dt0 = float(st.get("transition_days", 600.0))
    th0 = float(st.get("t_half_days", 0.0))
    c0 = float(st.get("c", 0.5))
    r0_start = y[: min(10, y.shape[0])].mean(axis=0)
    lb = np.array([1e-12, -np.inf, -3000.0, 1.0])
    ub = np.array([np.inf, np.inf, 5000.0, 5000.0])
    cov1 = np.zeros((4 * nl, 4 * nl))
    pd_all, bins, per_bin, ok = True, [], [], True
    chi2_low = np.zeros(nl)
    for k, i in enumerate(lo_idx):
        yi, si = y[:, i], s[:, i]

        def res(p, yi=yi, si=si):
            return (yi - c90_ratio(t, p[0], p[1], p[2], p[3])) / si

        def jac(p, si=si):
            return -_c90_jac(t, p[0], p[1], p[2], p[3]) / si[:, None]

        f = least_squares(res, [r0_start[i], c0, th0, dt0], jac=jac, bounds=(lb, ub), method="trf", x_scale="jac",
                          xtol=1e-14, ftol=1e-14, gtol=1e-12, max_nfev=2000)
        x = f.x
        undet = _c90_transition_undetermined(res(x), x[0], x[1], si)
        if undet:
            # no transition: t_half_i, Delta t_i held at their starts (any value fits as well); R0_i, C_i the linear
            # least squares at that shape (R = R0 + (R0 C) l), whose convergence rule is checked on (R0_i, C_i) only
            ell = logistic_fraction(t, th0, dt0)
            coef = np.linalg.lstsq(np.column_stack([np.ones_like(t), ell]) / si[:, None], yi / si, rcond=None)[0]
            x = np.array([coef[0], coef[1] / coef[0], th0, dt0])
            undet = _c90_transition_undetermined(res(x), x[0], x[1], si)
        J = jac(x)
        free = slice(0, 2) if undet else slice(0, 4)
        H = J[:, free].T @ J[:, free]
        edm = _edm(J[:, free].T @ res(x), H)
        try:
            np.linalg.cholesky(H)
            ci = np.full((4, 4), np.nan)
            ci[free, free] = np.linalg.inv(H)
            if undet:            # not identified: infinite variance, so zero weight in the constant fit and Eq. (18)
                ci[:2, 2:] = ci[2:, :2] = 0.0
                ci[2:, 2:] = np.diag([np.inf, np.inf])
                pd = True
            else:
                pd = not _c90_undetermined(ci, lb, ub)   # T2: an undetermined parameter is not a minimum
                if not pd:
                    ci = np.full((4, 4), np.nan)
        except np.linalg.LinAlgError:
            ci, pd = np.full((4, 4), np.nan), False
        at_b = bool(np.any(np.isclose(x[free], lb[free]) | np.isclose(x[free], ub[free])))
        conv_i = bool(f.success) and pd and edm <= pf_tool.EDM_TOL_BASE and not at_b
        ok = ok and conv_i
        pd_all = pd_all and pd
        cov1[4 * k:4 * k + 4, 4 * k:4 * k + 4] = ci
        chi2_low[k] = float(res(x) @ res(x))
        sig = np.sqrt(np.diag(ci)) if pd else None
        per_bin.append({"success": bool(f.success), "edm": edm, "positive_definite": pd, "at_bound": at_b,
                        "converged": conv_i, "undetermined": undet})
        bins.append({"bin": int(i), "e_lo_gev": float(table.edges_lo[i]), "e_hi_gev": float(table.edges_hi[i]),
                     "stage": 1, "stage1_form": "per-bin", "r0": float(x[0]), "c": float(x[1]),
                     "t_half_days": float(x[2]), "transition_days": float(x[3]),
                     "sigma": None if sig is None else {"r0": float(sig[0]), "c": float(sig[1]),
                                                        "t_half_days": float(sig[2]),
                                                        "transition_days": float(sig[3])},
                     "chi2": chi2_low[k], "ndf_bin": int(t.size - (2 if undet else 4)), "edm": edm,
                     "converged": conv_i})
        if undet:
            bins[-1]["transition"] = ("undetermined: C_i = 0 to the convergence tolerance, so t_half_i and Delta t_i "
                                      "are held at their starts with no error and enter with zero weight")
    out = {"stage1": {"form": "per-bin", "success": all(b["success"] for b in per_bin),
                      "edm": max(b["edm"] for b in per_bin), "positive_definite": pd_all,
                      "at_bound": any(b["at_bound"] for b in per_bin), "chi2": float(chi2_low.sum()),
                      "ndf": int(sum(t.size - (2 if b["undetermined"] else 4) for b in per_bin)),
                      "bins_converged": int(sum(b["converged"] for b in per_bin)), "bins": nl,
                      "bins_undetermined": int(sum(b["undetermined"] for b in per_bin))}}
    out["bins"] = bins
    if not (ok and pd_all):
        out.update(converged=False, reason="stage-1-not-converged", chi2_total=float(chi2_low.sum()))
        out["stage1"].update(transition_days=None, transition_days_sigma=None)
        return out
    use = np.array([not b["undetermined"] for b in per_bin])
    if use.sum() < 3:     # Eq. (18) has two parameters: it needs at least three bins with a transition (ndf >= 1)
        out.update(converged=False, reason="stage-1-undetermined", chi2_total=float(chi2_low.sum()))
        out["stage1"].update(transition_days=None, transition_days_sigma=None)
        return out
    dti = np.array([b["transition_days"] for b in bins])
    vi = np.array([cov1[4 * k + 3, 4 * k + 3] for k in range(nl)])
    w = (1.0 / vi) / np.sum(1.0 / vi)            # an undetermined bin: vi = inf, its weight exactly 0
    dt_hat = float(w @ dti)
    chi2_c = float(np.sum((dti[use] - dt_hat) ** 2 / vi[use]))
    ndf_c = int(use.sum() - 1)
    out["stage1"].update(transition_days=dt_hat, transition_days_sigma=float(math.sqrt(1.0 / np.sum(1.0 / vi))),
                         constant_fit={"what": "weighted constant fit to the per-bin Delta t_i (S42 Fig. 4a); its "
                                               "chi2 is the energy-independence test", "chi2": chi2_c,
                                       "ndf": ndf_c, "p_value": float(stats.chi2.sf(chi2_c, ndf_c)),
                                       "weights": w.tolist()})
    dt_row = np.zeros(4 * nl)
    dt_row[4 * np.arange(nl) + 3] = w
    th_idx = (4 * np.arange(nl) + 2)[use]
    th = np.array([b["t_half_days"] for b in bins])[use]
    res = _c90_stages_2_3(table, y, out, bins, cov1, th_idx, th, dt_hat, dt_row, use)
    if "linear_map" in res:
        res["linear_map"]["sel1"] = np.array([4 * k + j for k in range(nl) for j in range(3)])
    return res


def _c90_undetermined(cov, lb, ub) -> bool:
    """T2 (fault injection, degenerate direction): a parameter whose standard error exceeds the width of its finite
    allowed range is not determined by the data (C_i = 0 leaves t_half_i and Delta t free), so the fit has no
    minimum to report even when its Hessian passes the Cholesky test. A per-bin bin without a visible transition is
    handled before this check (_c90_transition_undetermined: held at its starts with zero weight)."""
    width = np.asarray(ub, dtype=float) - np.asarray(lb, dtype=float)
    fin = np.isfinite(width)
    var = np.diag(cov)
    return bool(np.any(~np.isfinite(var[fin])) or np.any(np.sqrt(np.maximum(var[fin], 0.0)) > width[fin]))


def _c90_stages_2_3(table: RatioData, y, out: dict, bins: list, cov1, th_idx, th, dt_hat, dt_row,
                    use=None) -> dict:
    """Stages 2 and 3 of C90's procedure after a converged stage 1 (joint or per-bin): cov1 is the stage-1
    covariance, th_idx the indices of the t_half_i in it, th their values, dt_hat the common Delta t and dt_row its
    linear map from the stage-1 parameters (a unit vector for the joint form; the weights of the constant fit for
    the per-bin form). The arithmetic is the joint form's, moved here unchanged (R4). use (per-bin form) marks the
    low bins with a determined t_half, those th_idx and th list; an undetermined bin has zero weight in Eq. (18)."""
    pf_tool = _tools()[0]
    from scipy.optimize import least_squares
    s = table.sigma
    t = table.t
    lo_idx = np.where(table.low)[0]
    hi_idx = np.where(~table.low)[0]
    S = cov1[np.ix_(th_idx, th_idx)]
    try:
        Lc = np.linalg.cholesky(S)
    except np.linalg.LinAlgError:  # T2: the stage-1 covariance of the t_half_i is not positive definite
        out["converged"] = False
        out["reason"] = "stage-1-covariance-not-positive-definite"
        out["chi2_total"] = out["stage1"]["chi2"] if "chi2" in out.get("stage1", {}) else None
        return out
    E = table.energy[lo_idx] if use is None else table.energy[lo_idx[use]]

    def res2(p):
        return solve_triangular(Lc, th - p[0] * E ** p[1], lower=True)

    def jac2(p):
        K = np.column_stack([E ** p[1], p[0] * E ** p[1] * np.log(E)])
        return -solve_triangular(Lc, K, lower=True)

    tau0 = float(th[np.argmin(E)]) if th[np.argmin(E)] > 1 else 500.0
    s2 = least_squares(res2, [tau0, -0.3], jac=jac2, method="lm", xtol=1e-15, ftol=1e-15, gtol=1e-14)
    J2 = jac2(s2.x)
    H2m = J2.T @ J2
    edm2 = _edm(J2.T @ res2(s2.x), H2m)
    try:
        np.linalg.cholesky(H2m)
        cov2 = np.linalg.inv(H2m)
        pd2 = True
    except np.linalg.LinAlgError:
        cov2, pd2 = None, False
    tau_hat, rho_hat = s2.x
    out["stage2"] = {"success": bool(s2.success), "edm": edm2, "positive_definite": pd2,
                     "tau_days": float(tau_hat), "rho": float(rho_hat),
                     "sigma": None if cov2 is None else {"tau_days": float(math.sqrt(cov2[0, 0])),
                                                         "rho": float(math.sqrt(cov2[1, 1]))},
                     "chi2": float(res2(s2.x) @ res2(s2.x)), "ndf": int(E.size - 2)}
    if not (s2.success and pd2 and edm2 <= pf_tool.EDM_TOL_BASE):
        out.update(converged=False, reason="stage-2-not-converged")
        return out
    # joint covariance of eta = (Delta t, tau, rho): A maps the t_half to (tau, rho) (linearized GLS)
    K = -Lc @ J2                                       # d f / d (tau, rho) unwhitened
    Si = np.linalg.inv(S)
    A = cov2 @ K.T @ Si                                # (2 x nl)
    M = np.zeros((3, cov1.shape[0]))
    M[0] = dt_row
    M[1:, th_idx] = A
    cov_eta = _sandwich(M, cov1)
    out["shared"] = {"names": ["transition_days", "tau_days", "rho"], "values": [float(dt_hat), float(tau_hat),
                                                                                  float(rho_hat)],
                     "covariance": cov_eta.tolist()}
    # stage 3: per bin above the split, (R0, C) with Delta t and t_half(E) fixed
    chi2_hi = 0.0
    hi_ok = True
    G_rows, H_inv_blocks = [], []
    for i in hi_idx:
        th_i = tau_hat * table.energy[i] ** rho_hat
        ell = logistic_fraction(t, th_i, dt_hat)
        X = np.column_stack([np.ones_like(t), ell]) / s[:, i][:, None]
        coef, *_ = np.linalg.lstsq(X, y[:, i] / s[:, i], rcond=None)
        r0, cc = coef[0], coef[1] / coef[0]
        d = _c90_jac(t, r0, cc, th_i, dt_hat) / s[:, i][:, None]
        Jt = -d[:, :2]
        # eta derivatives: d m / d dt directly, and through t_half = tau E^rho
        e = table.energy[i]
        Je = -np.column_stack([d[:, 3], d[:, 2] * e ** rho_hat, d[:, 2] * tau_hat * e ** rho_hat * math.log(e)])
        r = (y[:, i] - c90_ratio(t, r0, cc, th_i, dt_hat)) / s[:, i]
        Ht = Jt.T @ Jt
        edm3 = _edm(Jt.T @ r, Ht)
        try:
            np.linalg.cholesky(Ht)
            Hti = np.linalg.inv(Ht)
        except np.linalg.LinAlgError:
            hi_ok = False
            Hti = np.full((2, 2), np.nan)
        G = -Hti @ (Jt.T @ Je)
        G_rows.append(G)
        H_inv_blocks.append(Hti)
        tot = Hti + G @ cov_eta @ G.T
        chi2_i = float(r @ r)
        chi2_hi += chi2_i
        hi_ok = hi_ok and edm3 <= pf_tool.EDM_TOL_BASE
        bins.append({"bin": int(i), "e_lo_gev": float(table.edges_lo[i]), "e_hi_gev": float(table.edges_hi[i]),
                     "stage": 3, "r0": float(r0), "c": float(cc), "t_half_days": float(th_i),
                     "t_half_from": "Eq. (18)", "transition_days_fixed": float(dt_hat),
                     "sigma_conditional": {"r0": float(math.sqrt(Hti[0, 0])), "c": float(math.sqrt(Hti[1, 1]))},
                     "sigma": {"r0": float(math.sqrt(tot[0, 0])), "c": float(math.sqrt(tot[1, 1]))},
                     "chi2": chi2_i, "ndf_bin": int(t.size - 2), "edm": edm3})
    out["stage3"] = {"chi2": chi2_hi, "ndf": int(t.size * hi_idx.size - 2 * hi_idx.size), "converged": hi_ok}
    out["chi2_total"] = float(out["stage1"]["chi2"] + chi2_hi)
    out["converged"] = bool(hi_ok)
    if not hi_ok:
        out["reason"] = "stage-3-not-converged"
    out["linear_map"] = {"M": M, "cov1": cov1, "G": G_rows, "H_inv": H_inv_blocks}
    return out


def c90_pull_vector(fit: dict, truth_bins: list) -> tuple:
    """(names, pulls) of every per-bin free parameter: R0, C, t_half below the split; R0, C above (propagated
    sigma), against the truth per bin."""
    names, pulls = [], []
    for b, tr in zip(fit["bins"], truth_bins):
        keys = ("r0", "c", "t_half_days") if b["stage"] == 1 else ("r0", "c")
        for k in keys:
            names.append(f"bin{b['bin']}_{k}")
            pulls.append((b[k] - tr[k]) / b["sigma"][k])
    return names, np.array(pulls)


def c90_covariance_of_pulls(fit: dict) -> np.ndarray:
    """Linearized joint covariance of the per-bin free parameters (order of c90_pull_vector) at a converged fit:
    stage 1 from its Hessian, stage 3 = its own noise plus G eta, with eta = M theta_1 (stage 1 to (Delta t, tau,
    rho)); bins above the split share only eta."""
    lm = fit["linear_map"]
    cov1, M, Gs, Hs = lm["cov1"], lm["M"], lm["G"], lm["H_inv"]
    sel1 = lm.get("sel1")      # per-bin form: the (R0, C, t_half) of each bin, without its Delta t_i
    if sel1 is None:
        n1 = cov1.shape[0] - 1
        sel1 = np.arange(1, 1 + n1)
    n1 = len(sel1)
    nh = len(Gs)
    size = n1 + 2 * nh
    C = np.zeros((size, size))
    C[:n1, :n1] = cov1[np.ix_(sel1, sel1)]
    nz = np.flatnonzero(np.any(M != 0, axis=0)) if not np.all(np.isfinite(cov1)) else slice(None)
    cross = M[:, nz] @ cov1[nz][:, sel1]           # cov(eta, theta_1); an undetermined bin: M is zero there
    cov_eta = _sandwich(M, cov1)
    for a, Ga in enumerate(Gs):
        ia = slice(n1 + 2 * a, n1 + 2 * a + 2)
        C[ia, :n1] = Ga @ cross
        C[:n1, ia] = C[ia, :n1].T
        for b, Gb in enumerate(Gs):
            ib = slice(n1 + 2 * b, n1 + 2 * b + 2)
            C[ia, ib] = Ga @ cov_eta @ Gb.T + (Hs[a] if a == b else 0.0)
    return C


def c90_truth(table: RatioData, cfg: dict) -> dict:
    """Synthetic truth on the record's grid: Delta t, tau, rho from cfg; R0_i the mean of the record's ratio in bin i
    over its first `r0_rotations` rotations; C_i = c_at_1gev (1 - ln E / ln e_zero_gev), floored at 0."""
    pf_tool = _tools()[0]
    dt = pf_tool._num(cfg.get("transition_days"), "truth.transition_days")
    tau = pf_tool._num(cfg.get("tau_days"), "truth.tau_days")
    rho = pf_tool._num(cfg.get("rho"), "truth.rho")
    c1 = pf_tool._num(cfg.get("c_at_1gev"), "truth.c_at_1gev")
    ez = pf_tool._num(cfg.get("e_zero_gev"), "truth.e_zero_gev")
    nr = pf_tool._int(cfg.get("r0_rotations"), "truth.r0_rotations", 1, 1000)
    r0 = table.y[:nr].mean(axis=0)
    c = np.clip(c1 * (1.0 - np.log(table.energy) / math.log(ez)), 0.0, None)
    th = tau * table.energy ** rho
    bins = [{"r0": float(r0[i]), "c": float(c[i]), "t_half_days": float(th[i])} for i in range(table.energy.size)]
    order = list(np.where(table.low)[0]) + list(np.where(~table.low)[0])
    mean = np.array([c90_ratio(table.t, bins[i]["r0"], bins[i]["c"], bins[i]["t_half_days"], dt)
                     for i in range(table.energy.size)]).T
    return {"transition_days": dt, "tau_days": tau, "rho": rho, "bins": bins, "order": order, "mean": mean,
            "rule": cfg}


def _c90_data(cfg: dict, base: Path) -> RatioData:
    pf_tool = _tools()[0]
    rec = pf_tool._load(cfg.get("measurement"), base, "measurement")
    return RatioData(rec, cfg.get("t_rev", C90_T_REV))


def _c90_stage1(cfg: dict) -> str:
    """The configuration's "stage1" option: absent or "joint" (T2's form, the default) or "per-bin" (R4)."""
    v = cfg.get("stage1", "joint")
    if v not in ("joint", "per-bin"):
        raise _tools()[0].FitInputError('stage1: "joint" or "per-bin"')
    return v


def _c90_mark(doc: dict, cfg: dict) -> dict:
    """Records the per-bin option in a result; a joint-form result stays exactly as before the option existed."""
    if "stage1" in cfg:
        doc["stage1"] = cfg["stage1"]
    if cfg.get("stage1") == "per-bin" and "procedure" in doc:
        doc["procedure"] = ("C90 (Phys. Rept. review, Sec. 16, Eqs. 17-18; S42 Eqs. 3-4), read as three stages, "
                            "stage 1 per bin with Delta t_i free and Delta t their weighted constant (S42 Fig. 4a); "
                            "Delta_80 = 4.39")
    return doc


def run_c90_fit(cfg: dict, base: Path) -> dict:
    pf_tool = _tools()[0]
    cfg = pf_tool._keys(cfg, ["status", "measurement", "t_rev", "start", "stage1"], "c90 configuration")
    table = _c90_data(cfg, base)
    fit = c90_fit(table, start=cfg.get("start"), stage1=_c90_stage1(cfg))
    fit.pop("linear_map", None)
    return _c90_mark({"tool": "modulation_series_fit.py", "label": LABEL, "command": "c90-fit",
                      "status_label": cfg.get("status"),
                      "status": "ok" if fit["converged"] else "not-converged", "data": table.describe(),
                      "procedure": "C90 (Phys. Rept. review, Sec. 16, Eqs. 17-18; S42 Eqs. 3-4), read as three stages; "
                                   "Delta_80 = 4.39", "fit": fit}, cfg)


def run_c90_closure(cfg: dict, base: Path) -> dict:
    """Synthetic closure of the C90 fit: toys y = R_true + sigma e (sigma the record's errors scaled to the truth)."""
    pf_tool = _tools()[0]
    from core.stats.toy_ensemble import toy_seed
    cfg = pf_tool._keys(cfg, ["status", "measurement", "t_rev", "start", "truth", "n", "first", "seed", "stage1"],
                        "c90 closure configuration")
    form = _c90_stage1(cfg)
    if cfg.get("status") != "synthetic":
        raise pf_tool.FitInputError('c90-closure needs "status": "synthetic"')
    table = _c90_data(cfg, base)
    tr = c90_truth(table, cfg.get("truth") or {})
    sig = table.sigma * (tr["mean"] / table.y)
    n_toys = pf_tool._int(cfg.get("n"), "n", 1, 100000)
    first = pf_tool._int(cfg.get("first", 0), "first", 0, 10 ** 9)
    seed = pf_tool._int(cfg.get("seed"), "seed", 0, 2 ** 31 - 1)
    start = cfg.get("start") or {}
    tbins = [tr["bins"][i] for i in tr["order"]]
    toy_data = copy.copy(table)
    toy_data.sigma = sig
    rows = []
    for i in range(first, first + n_toys):
        tseed = toy_seed(seed, i)
        rng = np.random.default_rng(tseed)
        y = tr["mean"] + sig * rng.standard_normal(sig.shape)
        f = c90_fit(toy_data, y, start, stage1=form)
        row = {"index": i, "seed": tseed, "converged": f["converged"], "reason": f.get("reason"),
               "chi2_total": f.get("chi2_total")}
        if f["converged"]:
            names, pulls = c90_pull_vector(f, tbins)
            row.update(transition_days=f["stage1"]["transition_days"],
                       transition_days_sigma=f["stage1"]["transition_days_sigma"],
                       tau_days=f["stage2"]["tau_days"], rho=f["stage2"]["rho"], tau_rho_sigma=f["stage2"]["sigma"],
                       pulls=pulls.tolist(), stage1_edm=f["stage1"]["edm"])
            if "transition_days_mle" in f["stage1"]:      # joint form (FUP4-BENCH): the uncorrected estimate too
                row["transition_days_mle"] = f["stage1"]["transition_days_mle"]
            if form == "per-bin":
                row["constant_fit_chi2"] = f["stage1"]["constant_fit"]["chi2"]
                row["transition_days_per_bin"] = [b["transition_days"] for b in f["bins"] if b["stage"] == 1]
        rows.append(row)
    return _c90_mark({"tool": "modulation_series_fit.py", "label": LABEL, "command": "c90-closure", "status": "ok",
            "status_label": "synthetic", "data": table.describe(),
            "truth": {"transition_days": tr["transition_days"], "tau_days": tr["tau_days"], "rho": tr["rho"],
                      "bins": tbins, "rule": tr["rule"]},
            "pull_names": c90_pull_names(table), "n": n_toys, "first": first, "seed": seed,
            "start": {"transition_days": float(start.get("transition_days", 600.0)),
                      "t_half_days": float(start.get("t_half_days", 0.0)), "c": float(start.get("c", 0.5)),
                      "r0": "mean of the toy's first 10 rotations per bin"},
            "start_equals_truth": False, "errors": "the record's per-point errors scaled to the truth, uncorrelated",
            "toys": rows}, cfg)


def c90_pull_names(table: RatioData) -> list:
    out = []
    for i in list(np.where(table.low)[0]):
        out += [f"bin{i}_r0", f"bin{i}_c", f"bin{i}_t_half_days"]
    for i in list(np.where(~table.low)[0]):
        out += [f"bin{i}_r0", f"bin{i}_c"]
    return out


def ks_pass_probability(corr: np.ndarray, n_draws: int, seed: int, alpha: float = 0.01) -> dict:
    """If the n-toy mean pulls are sqrt(n) m ~ N(0, corr) (large n), the probability that a KS test of the
    components against N(0, 1) gives p > alpha; and the same for independent components (corr = 1)."""
    rng = np.random.default_rng(seed)
    lc = np.linalg.cholesky(corr + 1e-12 * np.eye(corr.shape[0]))
    z = rng.standard_normal((n_draws, corr.shape[0])) @ lc.T
    p = np.array([stats.kstest(v, "norm").pvalue for v in z])
    zi = rng.standard_normal((n_draws, corr.shape[0]))
    pi = np.array([stats.kstest(v, "norm").pvalue for v in zi])
    return {"alpha": alpha, "n_draws": n_draws, "seed": seed, "pass_probability": float(np.mean(p > alpha)),
            "pass_probability_independent": float(np.mean(pi > alpha))}


def run_c90_predict(cfg: dict, base: Path) -> dict:
    """Pre-toy (Fisher) prediction for the T2-4 KS clause: the linearized correlation of the per-bin pulls at the
    truth (a fit of the noise-free truth table gives the estimator's linear map) and the KS pass probability."""
    pf_tool = _tools()[0]
    cfg = pf_tool._keys(cfg, ["status", "measurement", "t_rev", "start", "truth", "n", "first", "seed", "stage1"],
                        "c90 closure configuration")
    table = _c90_data(cfg, base)
    tr = c90_truth(table, cfg.get("truth") or {})
    d2 = copy.copy(table)
    d2.sigma = table.sigma * (tr["mean"] / table.y)
    f = c90_fit(d2, tr["mean"], {"transition_days": tr["transition_days"], "t_half_days": 0.0},
                stage1=_c90_stage1(cfg))
    if not f["converged"]:
        raise pf_tool.FitRefused("not-converged", "the noise-free truth table did not fit")
    C = c90_covariance_of_pulls(f)
    sd = np.sqrt(np.diag(C))
    R = C / np.outer(sd, sd)
    off = R[~np.eye(R.shape[0], dtype=bool)]
    names = c90_pull_names(table)
    nl = int(table.low.sum())
    within = [R[3 * k, 3 * k + 1] for k in range(nl)]
    doc = {"tool": "modulation_series_fit.py", "label": LABEL, "command": "c90-predict", "status": "ok",
            "status_label": "synthetic", "data": table.describe(), "pulls": len(names),
            "fisher_transition_days_sigma": f["stage1"]["transition_days_sigma"],
            "correlation_summary": {"mean_offdiagonal": float(off.mean()), "mean_abs_offdiagonal": float(
                np.abs(off).mean()), "max_abs_offdiagonal": float(np.abs(off).max()),
                "first_eigenvalue_fraction": float(np.linalg.eigvalsh(R)[-1] / R.shape[0]),
                "within_bin_r0_c_low": [float(x) for x in within]},
            "ks": ks_pass_probability(R, 4000, 2611271), "names": names, "correlation": R.tolist()}
    return _c90_mark(doc, cfg)


# ----------------------------------------------------------------------- T2 step 3: hysteresis from T1 output
def slot_kind(name: str, period: str) -> str:
    """What a tool slot's parameter is, without its period: cholis_drift_br2426_pos_gv -> cholis_drift_<p>_pos_gv."""
    return name.replace(f"_{period}_", "_<p>_")


def run_hysteresis(result: dict, x_slot: str, y_slot: str, window: int, fit_index: int, draws: int, seed: int,
                   segment: bool = False) -> dict:
    """Hysteresis diagnostic from a modulation_series_fit fit result only (T2-3): two per-period series of the same
    fit (tool parameters x_slot and y_slot, e.g. phi_gv and drift_gv), their centred moving averages over `window`
    grid periods, the signed area of the loop the averaged curve traces, closed by the chord from its last point to
    its first (shoelace), and the largest separation in y
    between two periods with equal averaged x on different branches (before and after the extremum of x). The
    uncertainties come from draws of the per-period values from the fit's full covariance. No refit.
    A loop needs each series to be one quantity. In a polarity-family fit a slot changes meaning across epochs (the
    drift_gv slot is the positive-sign drift in era A, the negative-sign force-field offset ffsign_dphi in the
    transition segment, the negative-sign drift in era B), so a series whose parameter kind (its name without the
    period) changes between periods is refused (slot-changes-meaning); segment=True instead gives one diagnostic per
    contiguous run of periods with the same kinds (too short a run is listed as skipped). A fit with a parameter on a
    bound is refused (not-converged): Gaussian covariance draws are not valid there."""
    pf_tool = _tools()[0]
    fits = result.get("fits") or []
    if not fits or fit_index >= len(fits):
        raise pf_tool.FitInputError("the result has no fit at that index (a fit result of modulation_series_fit.py)")
    fit = fits[fit_index]
    if fit.get("status") != "ok":
        raise pf_tool.FitRefused("not-converged", "the fit is not converged: no hysteresis diagnostic")
    names = fit["covariance"]["names"]
    cov = fit["covariance"]["matrix"]
    rows = [r for r in fit["period_series"] if x_slot in r["parameters"] and y_slot in r["parameters"]]
    kinds = [(slot_kind(r["parameters"][x_slot]["name"], r["period"]),
              slot_kind(r["parameters"][y_slot]["name"], r["period"])) for r in rows]
    if len(set(kinds)) > 1:
        runs = []
        for r, k in zip(rows, kinds):
            if runs and runs[-1]["kinds"] == k:
                runs[-1]["rows"].append(r)
            else:
                runs.append({"kinds": k, "rows": [r]})
        desc = [f"{g['kinds'][0]} / {g['kinds'][1]}: {g['rows'][0]['period']}-{g['rows'][-1]['period']}"
                for g in runs]
        if not segment:
            raise pf_tool.FitRefused("slot-changes-meaning", f"the {x_slot} / {y_slot} series change parameter "
                                     "between periods (" + "; ".join(desc) + "): a loop across them mixes different "
                                     "quantities; pass segment (--segment-by-epoch) for one loop per run")
        segs = []
        for g in runs:
            sub = dict(fit, period_series=g["rows"])
            ent = {"x_kind": g["kinds"][0], "y_kind": g["kinds"][1], "first": g["rows"][0]["period"],
                   "last": g["rows"][-1]["period"], "periods": len(g["rows"])}
            try:
                ent["diagnostic"] = run_hysteresis({"fits": [sub], "status_label": result.get("status_label")},
                                                   x_slot, y_slot, window, 0, draws, seed)
            except pf_tool.FitInputError as exc:
                ent["skipped"] = str(exc)
            segs.append(ent)
        return {"tool": "modulation_series_fit.py", "label": LABEL, "command": "hysteresis", "status": "ok",
                "input": "a modulation_series_fit fit result only (no refit, T2-3)",
                "status_label": result.get("status_label"), "tau_corr_days": fit.get("tau_corr_days"),
                "x": x_slot, "y": y_slot, "segmented": "one loop per run of periods with the same parameter kinds",
                "segments": segs}
    if len(rows) < 2 * window + 2:
        raise pf_tool.FitInputError(f"too few periods with both {x_slot} and {y_slot} for a {window}-period window")
    xn = [r["parameters"][x_slot]["name"] for r in rows]
    yn = [r["parameters"][y_slot]["name"] for r in rows]
    x = np.array([r["parameters"][x_slot]["value"] for r in rows])
    y = np.array([r["parameters"][y_slot]["value"] for r in rows])

    def stats_of(x, y):
        k = np.ones(window) / window
        xs, ys = np.convolve(x, k, mode="valid"), np.convolve(y, k, mode="valid")
        xc, yc = np.append(xs, xs[0]), np.append(ys, ys[0])      # closed by the chord from the last to the first
        area = 0.5 * float(np.sum(xc[:-1] * yc[1:] - xc[1:] * yc[:-1]))
        j = int(np.argmax(xs)) if abs(xs.max() - xs.mean()) >= abs(xs.min() - xs.mean()) else int(np.argmin(xs))
        best = 0.0
        if 1 <= j < xs.size - 1:
            a_x, a_y, b_x, b_y = xs[:j + 1], ys[:j + 1], xs[j:], ys[j:]
            lo, hi = max(a_x.min(), b_x.min()), min(a_x.max(), b_x.max())
            if hi > lo:
                grid = np.linspace(lo, hi, 50)
                oa, ob = np.argsort(a_x), np.argsort(b_x)
                d = np.interp(grid, a_x[oa], a_y[oa]) - np.interp(grid, b_x[ob], b_y[ob])
                best = float(d[np.argmax(np.abs(d))])
        return xs, ys, area, best, j

    xs, ys, area, sep, j = stats_of(x, y)
    idx = [names.index(n) if n in names else None for n in xn + yn]
    sig_area = sig_sep = None
    if cov is not None and all(i is not None for i in idx):
        C = np.asarray(cov)[np.ix_(idx, idx)]
        rng = np.random.default_rng(seed)
        lc = np.linalg.cholesky(C + 1e-15 * np.trace(C) / C.shape[0] * np.eye(C.shape[0]))
        a_s, s_s = [], []
        for _ in range(draws):
            v = np.concatenate([x, y]) + lc @ rng.standard_normal(C.shape[0])
            _, _, a, s_, _ = stats_of(v[:x.size], v[x.size:])
            a_s.append(a)
            s_s.append(s_)
        sig_area, sig_sep = float(np.std(a_s, ddof=1)), float(np.std(s_s, ddof=1))
    return {"tool": "modulation_series_fit.py", "label": LABEL, "command": "hysteresis", "status": "ok",
            "input": "a modulation_series_fit fit result only (no refit, T2-3)",
            "status_label": result.get("status_label"), "tau_corr_days": fit.get("tau_corr_days"),
            "x": x_slot, "y": y_slot, "periods": len(rows), "window_periods": window,
            "window_note": "a moving average over consecutive periods of the series, not over time: a missing "
                           "rotation is skipped, so a window spanning a gap covers more than `window` rotations; "
                           "the default 14 is a convention, not a sourced rule",
            "loop_area": area, "loop_area_sigma": sig_area, "branch_turn_period": rows[j + window // 2]["period"],
            "max_branch_separation_y": sep, "max_branch_separation_sigma": sig_sep,
            "uncertainty": f"{draws} draws from the fit's full covariance (seed {seed})" if sig_area is not None
            else "no covariance in the result", "moving_average": {"x": xs.tolist(), "y": ys.tolist()}}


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
    for name, hlp in (("gate", "T2-1: the charge-sign gate of a configuration's series (no fit)"),
                      ("families", "T2: the three polarity families on one data configuration, Delta chi2 table"),
                      ("family-toys", "T2: toys generated under one family, each fitted by all three"),
                      ("c90-fit", "T2 step 2b: the C90 logistic fit of a per-rotation ratio record"),
                      ("c90-closure", "T2-4: synthetic closure toys of the C90 fit"),
                      ("c90-predict", "T2-4: pre-toy Fisher prediction of the per-bin pull correlation")):
        q = sub.add_parser(name, help=hlp)
        q.add_argument("--input", required=True)
        q.add_argument("--out", help="write the result JSON to this file as well")
        if name == "c90-fit":
            _applicability().add_argument(q)
    h = sub.add_parser("hysteresis", help="T2-3: hysteresis diagnostic from a fit result (T1 output only)")
    h.add_argument("--result", required=True, help="result.json of modulation_series_fit.py fit or families")
    h.add_argument("--x", required=True, help="tool parameter of the x series (e.g. phi_gv)")
    h.add_argument("--y", required=True, help="tool parameter of the y series (e.g. drift_gv)")
    h.add_argument("--family", help="for a families result: which family's fits")
    h.add_argument("--fit-index", type=int, default=0, help="which tau alternative (index into fits)")
    h.add_argument("--window", type=int, default=14, help="moving-average window in grid periods (default 14)")
    h.add_argument("--draws", type=int, default=2000)
    h.add_argument("--seed", type=int, default=2611273)
    h.add_argument("--segment-by-epoch", action="store_true",
                   help="when a slot changes parameter between periods (polarity families): one loop per run")
    h.add_argument("--out")
    args = ap.parse_args(argv)
    if np is None:
        print(json.dumps({"status": "rejected", "error": "modulation_series_fit.py needs NumPy and SciPy"}))
        return 2
    pf_tool = _tools()[0]
    path = Path(args.result if args.command == "hysteresis" else args.input)
    try:
        cfg = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(json.dumps({"status": "rejected", "error": f"cannot read {path}: {exc}"}))
        return 2
    if args.command not in ("fit", "closure") and not isinstance(cfg, dict):
        print(json.dumps({"status": "rejected", "error": f"{path}: the input must be a JSON object", "label": LABEL}))
        return 2
    base = path.resolve().parent
    ctx = None
    if args.command == "c90-fit":
        ap_mod = _applicability()
        try:
            ctx = ap_mod.Context(ap_mod.load(C90_ENTRY, "c90-fit"),
                                 ap_mod.read_options(args.applicability, pf_tool.FitInputError),
                                 error=pf_tool.FitInputError)
        except ap_mod.DeclarationMissing as exc:
            print(json.dumps({"status": "incomplete", "incomplete_reasons": ["applicability-declaration-missing"],
                              "error": str(exc), "label": LABEL}))
            return 3
        except pf_tool.FitInputError as exc:
            print(json.dumps({"status": "rejected", "error": str(exc), "label": LABEL}))
            return 2
    runners = {"fit": run_fit, "closure": run_closure, "gate": run_gate, "families": run_families,
               "family-toys": run_family_toys, "c90-fit": run_c90_fit, "c90-closure": run_c90_closure,
               "c90-predict": run_c90_predict}
    try:
        if args.command == "hysteresis":
            doc = cfg
            if args.family:
                doc = dict((cfg.get("families") or {}).get(args.family) or {}, status_label=cfg.get("status_label"))
            if args.window < 1 or args.draws < 2:
                raise pf_tool.FitInputError("--window >= 1 and --draws >= 2")
            result = run_hysteresis(doc, args.x, args.y, args.window, args.fit_index, args.draws, args.seed,
                                    args.segment_by_epoch)
        else:
            result = runners[args.command](cfg, base)
            if ctx is not None:
                fit = result["fit"]
                ctx.check("stage1-interior", not fit["stage1"]["at_bound"])
                ctx.check("fit-converged", bool(fit["converged"]), evidence={"reason": fit.get("reason")})
                form = _c90_stage1(cfg)
                ctx.check("stage1-joint-form", form == "joint", evidence={"stage1": form})
                result = ctx.finish(result)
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


C90_ENTRY = "skills/hep-statistics/scripts/modulation_series_fit.py"  # key of the declaration in the applicability table


def _applicability():
    """core.stats.applicability, imported when first used (the plugin root is added only if the import needs it)."""
    try:
        from core.stats import applicability
    except ImportError:
        root = str(Path(__file__).resolve().parents[3])
        if root not in sys.path:
            sys.path.insert(0, root)
        from core.stats import applicability
    return applicability


# ------------------------------------------------------------------------------- model-spec/1 adapter (R2)
MODEL_SPEC_ID = "modulation-series"
MODEL_SPEC_PROVENANCE_KEY = "modulation_series_closure"


def _model_spec_factory(doc, *, blocks, allow_plugin=False, base_dir=None):
    """model-spec adapter of a synthetic closure (hep-statistics R2; design R1a section 6): -ln L = chi2 / 2 + b.b / 2,
    the closure fit's own objective (Fitter.means, Fitter.nll) with C(tau) scaled to the closure truth, over the
    parameters model.all_names (the configuration's fixed ones role fixed, the nuisances role nuisance with their unit
    normal prior centred at 0, the others role poi). The closure configuration (status synthetic, closure block) is
    metadata.provenance.modulation_series_closure; paths in it resolve against base_dir. Data block observed: the
    series' values, flattened series by series (default: the records' values). Generator: closure_draw, kind
    unconditional-prior (each toy draws b_true from the prior, the prior centre stays 0), numpy-pcg64 from
    toy_seed(seed, index): with theta at the closure truth the toys are the closure's toys. The generator takes the
    nuisances' values from the prior draw, never from theta: theta must give them as 0 (the prior centre), and a
    nonzero nuisance in theta is refused rather than silently replaced (a conditional ensemble is not provided).
    C(tau), and so the toys' noise and the fit's errors, is scaled once to the closure truth's prediction: a toy study
    at theta away from the truth keeps the truth-scaled errors (it does not rescale C(tau) to theta)."""
    del allow_plugin
    from core.stats.model_spec import Binding, ModelSpecError, Toy, parameters_from
    if np is None:
        raise ModelSpecError(f"{MODEL_SPEC_ID}: needs NumPy and SciPy")
    pf_tool = _tools()[0]
    cfg = ((doc.get("metadata") or {}).get("provenance") or {}).get(MODEL_SPEC_PROVENANCE_KEY)
    if not isinstance(cfg, dict):
        raise ModelSpecError(f"{MODEL_SPEC_ID}: metadata.provenance.{MODEL_SPEC_PROVENANCE_KEY} must be a closure "
                             "configuration")
    try:
        st = _closure_setup(copy.deepcopy(cfg), Path(base_dir) if base_dir is not None else PLUGIN)
    except (pf_tool.FitInputError, pf_tool.FitRefused) as exc:
        raise ModelSpecError(f"{MODEL_SPEC_ID}: {exc}") from exc
    model, tau, weights, chols = st["model"], st["tau"], st["weights"], st["chols"]
    names = list(model.all_names)
    nuis = set(model.nuisance_names)
    rows = []
    for n in names:
        lo, hi = model.bounds_of(n)
        role = "fixed" if n in model.fixed else ("nuisance" if n in nuis else "poi")
        rows.append({"name": n, "role": role, "init": float(model.fixed.get(n, st["truth"][n])),
                     "lower": float(lo) if np.isfinite(lo) else None, "upper": float(hi) if np.isfinite(hi) else None})
    params = parameters_from(rows)
    sizes = [s.n_periods * s.n_bins for s in model.series]
    flat = {"observed": [float(v) for s in model.series for v in s.y_record.ravel()]}
    flat.update(blocks)
    if len(flat["observed"]) != sum(sizes):
        raise ModelSpecError(f"{MODEL_SPEC_ID}: data block observed needs {sum(sizes)} values")
    shapes = {"observed": [sum(sizes)]}

    def split(obs):
        out, j = [], 0
        for s, k in zip(model.series, sizes):
            out.append(np.asarray(obs[j:j + k], dtype=float).reshape(s.n_periods, s.n_bins))
            j += k
        return out

    def state(th):
        lis_p, glob, V, bvec = model.unpack(dict(zip(names, th)))
        return model.source.evaluate(lis_p), V, glob, bvec

    def residuals(th, b):
        curves, V, glob, bvec = state(th)
        fitter = Fitter(model, tau, split(b["observed"]), weights)
        return fitter, fitter.means(curves, V, glob, bvec), bvec

    def nll(th, b):
        fitter, mus, bvec = residuals(th, b)
        return fitter.nll(mus, bvec)

    def magnitude(th, b):
        fitter, mus, bvec = residuals(th, b)
        tot = 0.5 * float(np.sum(bvec * bvec))
        for y, mu, w in zip(fitter.ys, mus, fitter.W):
            r = y - mu
            tot += 0.5 * float(np.sum(np.abs(r * (w @ r))))
        return tot

    def generator(kind, th, aux_obs):
        del kind, aux_obs   # unconditional-prior only; the prior centre (the auxiliary observable) is 0
        nu_index = [names.index(n) for n in model.nuisance_names]
        moved = [names[i] for i in nu_index if th[i] != 0.0]
        if moved:
            raise ModelSpecError(f"{MODEL_SPEC_ID}: the unconditional-prior generator draws the nuisances from their "
                                 f"prior and would replace the values given in theta; give them as 0, not {moved}")
        curves, V, glob, _ = state(th)
        bases = [model.base_mean(s, curves, V, glob) for s in model.series]

        def generate(rng, index):
            b_true, ys = closure_draw(rng, model, bases, chols)
            th_gen = list(th)
            for k, i in enumerate(nu_index):
                th_gen[i] = float(b_true[k])
            return Toy(ys, tuple(0.0 for _ in nu_index), tuple(th_gen))
        return generate

    return Binding(nll, flat, shapes, magnitude, generator, None, ("unconditional-prior",), "numpy-pcg64", None,
                   {"tool": "modulation_series_fit.py closure (Fitter.nll)", "closure": st}, tuple(names)), params


def closure_model_spec(cfg: dict, base: Path):
    """The ModelSpec (model-spec/1, adapter modulation-series) of a synthetic closure configuration."""
    from core.stats.model_spec import from_document
    doc = {"schema": "model-spec/1",
           "nll": {"family": "gaussian-chi2", "implementation": {"kind": "adapter", "ref": MODEL_SPEC_ID},
                   "constants": "theta-free-dropped",
                   "dropped_terms": ["ln det C(tau) / 2", "n ln(2 pi) / 2", "the normalizations of the unit normal "
                                     "nuisance priors"]},
           "generator": {"provides": True, "rng": "numpy-pcg64", "kinds": ["unconditional-prior"]},
           "metadata": {"provenance": {MODEL_SPEC_PROVENANCE_KEY: cfg}}}
    return from_document(doc, base_dir=base)


def register_model_spec_adapter() -> None:
    """Register the modulation-series adapter (model-spec/1); idempotent."""
    from core.stats.model_spec import register_adapter
    register_adapter(MODEL_SPEC_ID, _model_spec_factory)


register_model_spec_adapter()


if __name__ == "__main__":
    sys.exit(main())
