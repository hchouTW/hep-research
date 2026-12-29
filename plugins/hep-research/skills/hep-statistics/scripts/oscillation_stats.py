"""Statistics specific to neutrino oscillations (hep-statistics DOM-6): Feldman-Cousins intervals of oscillation
parameters (periodic delta_CP, physical boundaries, the theta23 octant), mass-ordering tests with toys, raster and
global scans of a two-flavour (sterile) mixing, and the pull and covariance treatments of systematic shifts.

A thin domain package (Part B section 2.1 G4): it assembles a binned Poisson model of an oscillation experiment and
sets the domain defaults; the inference is the general engine's. Intervals use the Neyman / Feldman-Cousins
construction of core/stats/intervals.py (INF-1) on that model, toys follow core/stats/toy_ensemble.py (R2): the ensemble
kind is declared (--ensemble, no default) and every toy has the seed toy_seed(seed, i). Oscillation probabilities are
hep-theory's (handoff): the three-flavour probabilities come from skills/hep-theory/scripts/neutrino_oscillation.py
(probabilities, loaded from its file; needs NumPy), the two-flavour limit P = sin^2 2theta sin^2(k dm2 L / E) uses
that tool's phase factor k = 1.267 (the limit its reference names as the oracle). Output is labeled
[General method]; nothing here is the performance of any experiment, and there are no built-in parameter values.

Input (--input FILE, JSON): channels [{name, probability, baseline_km, bins [{energy_gev or energies_gev (nodes
averaged with equal weights), unoscillated, background, observed}]}], angle_unit (deg, default, or rad), parameters
[{name, value, role poi | nuisance | fixed, lower, upper, constraint {sigma, observed (default value)}}].
probability: {kind two-flavour, mode appearance | disappearance} (parameters sin2_2theta, dm2 in eV^2) or {kind
three-flavour, from, to (e, mu, tau), antineutrino, density_g_cm3 (default 0, vacuum), ye (default 0.5)} (parameters
theta12, theta13, theta23, delta_cp, dm21, dm31 as in hep-theory's conventions). Optional parameters signal_norm and
background_norm multiply the oscillated signal and the background. Expected count of a bin: signal_norm x unoscillated
x mean P + background_norm x background. Gaussian constraints add (value - observed)^2 / (2 sigma^2) to -ln L, with
the observed values as the auxiliary measurement of the toys. delta_cp is periodic (360 deg or 2 pi rad) and takes no
bounds; angles default to [0, 90] deg, sin2_2theta to [0, 1], dm2, dm21 and the norms to lower 0.

Subcommands:
  interval       --poi NAME --toys T --seed S --ensemble KIND [--points N] [--poi-range LO HI] [--cl CL]
                 Feldman-Cousins interval of one parameter (Neyman construction with the two-sided profile likelihood
                 ratio, nuisances profiled; intervals.py neyman, ordering feldman-cousins). A periodic POI (delta_cp)
                 is scanned on N equally spaced values over one period (no --poi-range) and the accepted set is
                 reported as arcs on the circle: an arc through the wrap point is one arc (wraps true), never two
                 pieces truncated at 0 and 2 pi. Other POIs: --poi-range is required and the accepted set is reported
                 as its runs of accepted grid values (two runs when, for example, both theta23 octants are allowed).
                 Every fit starts from both theta23 octants when theta23 is free, and from four phases when a free
                 parameter is periodic (the lowest converged fit is kept). A free mass splitting is scanned for other
                 minima (search_splittings). The Wilks set (t <= chi2_1 quantile) is
                 printed under not_used for comparison only: oscillation parameters violate Wilks' conditions.
  mass-ordering  --toys T --seed S --ensemble KIND
                 T = chi2_min(inverted) - chi2_min(normal) = 2 (NLL_IO - NLL_NO), each ordering fitted with the sign of
                 dm31 fixed (the inverted fit mirrors dm31's value and bounds, or takes its "inverted" block). The two
                 orderings are not nested: Wilks is never used. Observed p-values from toys under each ordering (normal
                 seed S, inverted seed S + 1), generated at each ordering's point (declared values for plug-in,
                 conditional fit on the data for the conditional kinds): p_inverted = P(T >= T_obs | IO), p_normal =
                 P(T <= T_obs | NO). Beside them the Gaussian-limit approximation of Blennow, Coloma, Huber and Schwetz
                 (2014): T ~ N(+T0, 2 sqrt T0) under NO and N(-T0, 2 sqrt T0) under IO, T0 from the Asimov data set of
                 each ordering; sqrt(T0) is reported only as the approximate median sensitivity (its definition stated),
                 never as the observed significance. With toys the approximation is checked at T_obs by the R1
                 approximation rule (condition gaussian-limit); without toys the run is incomplete (exit 3).
  raster         --dm2-range LO HI --dm2-points N | --dm2-values V1,V2,... --toys T --seed S --ensemble KIND
                 [--mixing-range LO HI] [--mixing-points N]
                 Two-flavour raster scan: at each fixed dm2 a one-parameter Feldman-Cousins interval of sin2_2theta. It
                 answers "which mixing amplitudes are excluded at this dm2" (coverage holds row by row).
  global-scan    the same options: two-parameter Feldman-Cousins construction on the (sin2_2theta, dm2) grid with
                 t = 2 (NLL(s, dm2) - NLL_min over both), the minimum taken over the grid and refined by a fit. It
                 answers "which (sin2_2theta, dm2) pairs are excluded jointly"; its region is not the union of the
                 raster intervals, and dm2 is undefined at zero mixing (a Davies case: toys, never chi2_2).
  pull-covariance --input FILE (JSON: observed, prediction, stat_sigma or stat_covariance, shifts [{name, up,
                 down (optional)}]) chi2 by the covariance method r^T (V + sum s s^T)^-1 r and by the pull method
                 min over xi of (r - S xi)^T V^-1 (r - S xi) + xi^T xi. They are equal (Woodbury identity) when the
                 prediction is linear in the pulls, the errors are Gaussian with a covariance that does not depend on
                 the parameters, and the pulls have unit Gaussian priors; asymmetric shifts (down != -up) break the
                 first condition and the difference is reported with a warning.

Applicability (hep-statistics R6b): every subcommand checks the conditions declared in
contracts/tool_contracts/oscillation_stats.json (through core/stats/applicability_table.json) and prints them as
"assumption_ledger"; interval and raster add the conditions of the engine's neyman operation. --applicability FILE
gives overrides and declarations (references/applicability.md).
Exit codes: 0 ok; 1 failed (a fit on the data failed); 2 rejected input; 3 incomplete (toys missing or failed, a
calibration not done, NumPy missing for three-flavour probabilities, or the applicability declaration is missing).
Standard library only for two-flavour models and pull-covariance; three-flavour probabilities need NumPy.
Importable: parse_experiment, build_model, OscProblem, accepted_arcs, accepted_runs, interval, mass_ordering, raster,
global_scan, pull_covariance.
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
import json
import math
import sys
from pathlib import Path
from statistics import NormalDist

try:  # importing this module changes sys.path only when the plugin root is not importable yet
    import core.stats  # noqa: F401
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from core import trace  # noqa: E402
from core.stats import applicability  # noqa: E402
from core.stats import intervals as iv  # noqa: E402
from core.stats import model_spec as ms  # noqa: E402
from core.stats import toy_ensemble as te  # noqa: E402
from core.stats._linalg import LinAlgError, cholesky, solve  # noqa: E402
from core.stats.fit_diagnostics import FitLog  # noqa: E402

LABEL = "[General method]"
ENTRY = "skills/hep-statistics/scripts/oscillation_stats.py"   # key of the declarations in the applicability table
THEORY_TOOL = Path(__file__).resolve().parents[2] / "hep-theory" / "scripts" / "neutrino_oscillation.py"
KIND_PARAMETERS = {"two-flavour": ("sin2_2theta", "dm2"),
                   "three-flavour": ("theta12", "theta13", "theta23", "delta_cp", "dm21", "dm31")}
NORMS = ("signal_norm", "background_norm")
FLAVOURS = ("e", "mu", "tau")
PERIODIC = "delta_cp"
OCTANT = "theta23"
MAX_BINS = 1000                 # bins over all channels (input check)
MAX_NODES = 64                  # energy nodes per bin
MAX_GRID_POINTS = 2500          # grid values of a raster or global scan
GLOBAL_SCAN_MAX_FITS = 5_000_000   # [Proposal] fits a global scan may run (G grid values x T toys x (G + 1) fits)
MIN_EXPECTED_COUNT = 10.0       # [Proposal] the asymptotic-counts screen (the contract's default)
GAUSSIAN_TAU = 0.2              # [Proposal] tau_approx of the gaussian-limit check (relative to the toy p)
GAUSSIAN_MIN_EXCEEDANCES = 10   # toys beyond T_obs needed before the gaussian-limit check can decide
OCTANT_RESOLVED_DELTA_NLL = 0.5      # [Proposal] Delta(-ln L) between the octant minima below which the octant is unresolved
PERIODIC_STARTS = 4
AMPLITUDE = "sin2_2theta"
SPLITTINGS = ("dm2", "dm21", "dm31")
SPLITTING_PHASE = 0.2               # [Proposal] step of the scan for other minima in a mass splitting, in the phase dm^2 L / E (its period is pi)
SPLITTING_POINTS = 4000             # points of that scan, at most; a result says when the step had to be longer
SPLITTING_LOOKS = 60                # its lowest local minima, in which the other parameters are fitted
SPLITTING_STARTS = 8                # and full fits from the lowest of these
TOY_RISE = 1.0                      # a toy takes only the local minima of the scan less than this above its best fit so far
SPLITTING_TURNS = 3                 # scans, while each finds a lower minimum
SPLITTING_STEPS = 6                 # steps of the fit of the other parameters
SPLITTING_REACH = 4.0               # without a bound the scan ends at this multiple of the splitting
COARSE_NOTE = (f"splitting-scan-coarse: the allowed range of the mass splitting holds more oscillations than a scan with {SPLITTING_POINTS} points "
               "resolves, so a lower minimum of -ln L can be missed: give the splitting bounds or a constraint")
CACHE_LIMIT = 200000
_ND = NormalDist()
_THEORY: dict = {}


class OscError(ValueError):
    """Rejected input (exit 2)."""


class OscFailed(RuntimeError):
    """A fit on the observed data failed (exit 1)."""


class OscIncomplete(RuntimeError):
    """A needed dependency is missing (incomplete, exit 3)."""


# ------------------------------------------------------------------------------------------- the theory handoff
def theory():
    """hep-theory's neutrino_oscillation.py, loaded once from its file (the probabilities handoff)."""
    if "mod" not in _THEORY:
        import importlib.util
        spec = importlib.util.spec_from_file_location("hep_theory_neutrino_oscillation", THEORY_TOOL)
        if spec is None or spec.loader is None:
            raise OscIncomplete(f"cannot load the hep-theory oscillation tool {THEORY_TOOL}")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _THEORY["mod"] = mod
        _THEORY["k"] = mod.phase_factor()
    return _THEORY["mod"]


def phase_k() -> float:
    theory()
    return _THEORY["k"]


def two_flavour_p(s: float, dm2: float, L_km: float, E_gev: float, mode: str) -> float:
    """P = sin^2 2theta sin^2(k dm2 L / E) (appearance) or 1 - that (disappearance)."""
    p = s * math.sin(phase_k() * dm2 * L_km / E_gev) ** 2
    return p if mode == "appearance" else 1.0 - p


# --------------------------------------------------------------------------------------------- input
def _num(x, what: str, low=None, high=None, strict_low=False) -> float:
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x):
        raise OscError(f"{what} must be a finite number, got {x!r}")
    if low is not None and (x <= low if strict_low else x < low):
        raise OscError(f"{what} must be {'>' if strict_low else '>='} {low}, got {x!r}")
    if high is not None and x > high:
        raise OscError(f"{what} must be <= {high}, got {x!r}")
    return float(x)


class Channel:
    """One oscillation channel: its probability, baseline and bins (energies, unoscillated signal, background, counts)."""

    def __init__(self, doc, index: int) -> None:
        if not isinstance(doc, dict):
            raise OscError(f"channels[{index}] must be an object")
        self.name = doc.get("name") or f"channel{index}"
        if not isinstance(self.name, str):
            raise OscError(f"channels[{index}].name must be a string")
        prob = doc.get("probability")
        if not isinstance(prob, dict) or prob.get("kind") not in KIND_PARAMETERS:
            raise OscError(f"channel {self.name}: probability.kind must be one of {list(KIND_PARAMETERS)}")
        self.kind = prob["kind"]
        if self.kind == "two-flavour":
            self.mode = prob.get("mode")
            if self.mode not in ("appearance", "disappearance"):
                raise OscError(f"channel {self.name}: two-flavour mode must be appearance or disappearance")
        else:
            self.src, self.dst = prob.get("from"), prob.get("to")
            if self.src not in FLAVOURS or self.dst not in FLAVOURS:
                raise OscError(f"channel {self.name}: three-flavour from and to must be one of {list(FLAVOURS)}")
            self.anti = prob.get("antineutrino", False)
            if not isinstance(self.anti, bool):
                raise OscError(f"channel {self.name}: antineutrino must be true or false")
            self.density = _num(prob.get("density_g_cm3", 0.0), f"channel {self.name}: density_g_cm3", 0.0)
            self.electron_fraction = _num(prob.get("ye", 0.5), f"channel {self.name}: ye", 0.0, 1.0)
        self.L = _num(doc.get("baseline_km"), f"channel {self.name}: baseline_km", 0.0)
        bins = doc.get("bins")
        if not isinstance(bins, list) or not bins:
            raise OscError(f"channel {self.name}: bins must be a non-empty list")
        self.energies, self.unosc, self.bkg, self.observed = [], [], [], []
        for j, b in enumerate(bins):
            what = f"channel {self.name} bin {j}"
            if not isinstance(b, dict):
                raise OscError(f"{what} must be an object")
            nodes = b.get("energies_gev", [b.get("energy_gev")] if "energy_gev" in b else None)
            if not isinstance(nodes, list) or not nodes or len(nodes) > MAX_NODES:
                raise OscError(f"{what}: give energy_gev or energies_gev (1 to {MAX_NODES} nodes)")
            self.energies.append([_num(e, f"{what} energy", 0.0, strict_low=True) for e in nodes])
            self.unosc.append(_num(b.get("unoscillated"), f"{what} unoscillated", 0.0))
            self.bkg.append(_num(b.get("background", 0.0), f"{what} background", 0.0))
            n = b.get("observed")
            if isinstance(n, bool) or not isinstance(n, (int, float)) or not math.isfinite(n) or n < 0 or n != int(n):
                raise OscError(f"{what}: observed must be a non-negative integer count, got {n!r}")
            self.observed.append(int(n))
        self._cache: dict = {}

    @property
    def parameters(self) -> tuple:
        return KIND_PARAMETERS[self.kind]

    def probabilities(self, vals: tuple, angle_unit: str) -> list:
        """Mean P over the energy nodes of each bin at the oscillation parameters vals (in self.parameters order)."""
        hit = self._cache.get(vals)
        if hit is not None:
            return hit
        if len(self._cache) > CACHE_LIMIT:
            self._cache.clear()
        if self.kind == "two-flavour":
            s, dm2 = vals
            out = [math.fsum(two_flavour_p(s, dm2, self.L, e, self.mode) for e in nodes) / len(nodes)
                   for nodes in self.energies]
        else:
            th = theory()
            try:
                import numpy  # noqa: F401
            except ImportError:
                raise OscIncomplete("three-flavour probabilities need NumPy (hep-theory neutrino_oscillation.py)") from None
            out = []
            for nodes in self.energies:
                acc = []
                for e in nodes:
                    m = th.probabilities(*vals, self.L, e, self.density, self.electron_fraction, anti=self.anti, angle_unit=angle_unit)
                    acc.append(m["matrix"][self.src][self.dst])
                out.append(math.fsum(acc) / len(acc))
        self._cache[vals] = out
        return out


class Experiment:
    """A parsed oscillation experiment: channels, angle unit and the parameter table."""

    def __init__(self, channels, angle_unit: str, rows: list) -> None:
        self.channels, self.angle_unit, self.rows = channels, angle_unit, rows
        self.names = [r["name"] for r in rows]
        self.period = 360.0 if angle_unit == "deg" else 2.0 * math.pi
        self.right = 90.0 if angle_unit == "deg" else 0.5 * math.pi
        self.observed = [n for c in channels for n in c.observed]
        self.constrained = [r["name"] for r in rows if r.get("constraint")]

    def row(self, name: str) -> dict:
        return self.rows[self.names.index(name)]

    def expected(self, th: list) -> list:
        v = dict(zip(self.names, th))
        sn, bn = v.get("signal_norm", 1.0), v.get("background_norm", 1.0)
        out: list = []
        for c in self.channels:
            p = c.probabilities(tuple(v[n] for n in c.parameters), self.angle_unit)
            out += [sn * u * q + bn * b for u, q, b in zip(c.unosc, p, c.bkg)]
        return out


def parse_experiment(doc) -> Experiment:
    if not isinstance(doc, dict):
        raise OscError("the input must be a JSON object")
    chans = doc.get("channels")
    if not isinstance(chans, list) or not chans:
        raise OscError("channels must be a non-empty list")
    channels = [Channel(c, i) for i, c in enumerate(chans)]
    if len({c.name for c in channels}) != len(channels):
        raise OscError("channel names must be distinct")
    if sum(len(c.unosc) for c in channels) > MAX_BINS:
        raise OscError(f"at most {MAX_BINS} bins over all channels")
    unit = doc.get("angle_unit", "deg")
    if unit not in ("deg", "rad"):
        raise OscError("angle_unit must be deg or rad")
    needed = []
    for c in channels:
        needed += [n for n in c.parameters if n not in needed]
    allowed = set(needed) | set(NORMS)
    params = doc.get("parameters")
    if not isinstance(params, list) or not params:
        raise OscError("parameters must be a non-empty list")
    right = 90.0 if unit == "deg" else 0.5 * math.pi
    rows, seen = [], set()
    for i, p in enumerate(params):
        if not isinstance(p, dict) or not isinstance(p.get("name"), str):
            raise OscError(f"parameters[{i}] needs a name")
        name = p["name"]
        if name not in allowed:
            raise OscError(f"parameter {name!r} is not used by these channels (allowed: {sorted(allowed)})")
        if name in seen:
            raise OscError(f"parameter {name!r} is listed twice")
        seen.add(name)
        role = p.get("role", "fixed")
        if role not in ("poi", "nuisance", "fixed"):
            raise OscError(f"parameter {name}: role must be poi, nuisance or fixed")
        value = _num(p.get("value"), f"parameter {name}: value")
        lo, hi = p.get("lower"), p.get("upper")
        if name == PERIODIC:
            if lo is not None or hi is not None:
                raise OscError("periodic-parameter-unbounded: delta_cp is periodic (360 deg or 2 pi rad) and takes no "
                               "lower or upper bound; its intervals are arcs on the circle, never truncated at 0 and "
                               "2 pi")
        else:
            default = {"sin2_2theta": (0.0, 1.0), "dm2": (0.0, None), "dm21": (0.0, None), "signal_norm": (0.0, None),
                       "background_norm": (0.0, None)}.get(name, (0.0, right) if name.startswith("theta") else
                                                         (None, None))
            lo = default[0] if lo is None else _num(lo, f"parameter {name}: lower")
            hi = default[1] if hi is None else _num(hi, f"parameter {name}: upper")
            phys = default if name != "dm31" else (None, None)
            if (phys[0] is not None and lo < phys[0]) or (phys[1] is not None and hi > phys[1]):
                raise OscError(f"parameter {name}: bounds [{lo}, {hi}] leave its physical range {list(phys)}")
            if lo is not None and hi is not None and not lo < hi:
                raise OscError(f"parameter {name}: lower must be below upper")
            if (lo is not None and value < lo) or (hi is not None and value > hi):
                raise OscError(f"parameter {name}: value {value} lies outside [{lo}, {hi}]")
        row = {"name": name, "role": role, "init": value, "lower": lo, "upper": hi}
        cons = p.get("constraint")
        if cons is not None:
            if not isinstance(cons, dict):
                raise OscError(f"parameter {name}: constraint must be an object {{sigma, observed}}")
            row["constraint"] = {"sigma": _num(cons.get("sigma"), f"parameter {name}: constraint.sigma", 0.0,
                                               strict_low=True),
                                 "observed": _num(cons.get("observed", value), f"parameter {name}: constraint.observed")}
            if role == "fixed":
                raise OscError(f"parameter {name}: a fixed parameter takes no constraint")
        if name == "dm31" and p.get("inverted") is not None:
            inv = p["inverted"]
            if not isinstance(inv, dict):
                raise OscError("parameter dm31: inverted must be an object {value, lower, upper}")
            row["inverted"] = {k: _num(inv.get(k), f"dm31 inverted.{k}") for k in ("value", "lower", "upper")}
        rows.append(row)
    missing = [n for n in needed if n not in seen]
    if missing:
        raise OscError(f"parameters {missing} are needed by the channels (give role fixed to hold one)")
    return Experiment(channels, unit, rows)


# --------------------------------------------------------------------------------------------- the model
def build_model(exp: Experiment, rows: list | None = None, observed=None) -> ms.ModelSpec:
    """The binned Poisson model of exp (rows: a modified parameter table, same names and order; observed: replaces the
    counts). Data blocks observed and aux; a generator for the four ensemble kinds (Gaussian constraints)."""
    rows = rows or exp.rows
    names = [r["name"] for r in rows]
    if names != exp.names:
        raise OscError("internal: the parameter table changed its names")
    params = ms.parameters_from([dict(r, constraint="gaussian" if r.get("constraint") else None) for r in rows])
    cons = [(names.index(r["name"]), r["constraint"]["sigma"]) for r in rows if r.get("constraint")]
    blocks = {"observed": list(exp.observed if observed is None else observed),
              "aux": [r["constraint"]["observed"] for r in rows if r.get("constraint")]}
    i31 = names.index("dm31") if "dm31" in names else -1

    def measured(th, i):   # a dm31 constraint measures |dm31| (the same auxiliary measurement for both orderings)
        return abs(th[i]) if i == i31 else th[i]
    shapes = {"observed": [len(blocks["observed"])], "aux": [len(blocks["aux"])]}

    def parts(th, b):
        pt = ms._poisson_terms(b["observed"], exp.expected(th))
        if pt is None:
            return None
        c = [0.5 * ((measured(th, i) - a) / s) ** 2 for (i, s), a in zip(cons, b["aux"])]
        return pt, c

    def nll(th, b):
        r = parts(th, b)
        return math.inf if r is None else math.fsum(r[0][0]) + math.fsum(r[1])

    def magnitude(th, b):
        r = parts(th, b)
        return math.inf if r is None else math.fsum(r[0][1]) + math.fsum(r[1])

    model_box: list = []

    def conditional(th, aux):
        """Nuisances at their conditional best fit on the observed data, the other parameters held."""
        model = model_box[0]
        free = [i for i, p in enumerate(params) if p.role == "nuisance"]
        if not free:
            return list(th)
        r = multistart_fit(model, exp, {"observed": blocks["observed"], "aux": list(aux)}, free, list(th))
        if not r.ok:   # never fall back to the declared values: the toys would come from another point
            raise OscFailed("the conditional fit of the nuisances for the toy generator failed "
                            f"({'; '.join(r.reasons) or 'not converged'}); no toys were generated")
        return list(r.x)

    def generator(kind, th, aux_obs):
        aux0 = list(blocks["aux"]) if aux_obs is None else list(aux_obs)
        th_gen = conditional(th, aux0) if kind.startswith("conditional") else list(th)

        def generate(rng, index):
            t = list(th_gen)
            if kind == "unconditional-prior":
                for (i, s), a in zip(cons, aux0):
                    t[i] = a + s * rng.gauss(0.0, 1.0)
                    if i == i31 and th_gen[i] < 0:
                        t[i] = -t[i]
                    p = params[i]
                    if not p.inside(t[i]):
                        raise te.ToyFailure("generation_failed")
            main = [ms.poisson_draw(rng, max(v, 0.0)) for v in exp.expected(t)]
            aux = ([measured(t, i) + s * rng.gauss(0.0, 1.0) for i, s in cons] if kind == "conditional-fluctuated-aux"
                   else aux0)
            return ms.Toy(main, tuple(aux), tuple(t))
        return generate

    doc = {"schema": ms.SCHEMA, "mode": "opaque", "parameters": [dict(r) for r in rows],
           "nll": {"family": "binned-poisson", "constants": "theta-free-dropped",
                   "implementation": {"kind": "opaque", "ref": "oscillation_stats.binned-poisson"}},
           "generator": {"provides": True, "kinds": list(ms.ENSEMBLE_KINDS)}}
    binding = ms.Binding(nll, blocks, shapes, magnitude, generator, None, ms.ENSEMBLE_KINDS, "python-random", "aux",
                         {"family": "binned-poisson"})
    model = ms.ModelSpec(doc, params, binding, opaque=True)
    model_box.append(model)
    model.measured_aux = lambda th: [measured(th, i) for i, _s in cons]   # type: ignore[attr-defined]
    return model


def _expanded_starts(model, exp: Experiment, x0: list, free: list) -> list:
    """x0, and its images: four phases of a free periodic parameter, both octants of a free theta23."""
    starts = [list(x0)]
    names = model.names
    if PERIODIC in names and names.index(PERIODIC) in free:
        i = names.index(PERIODIC)
        starts = [s[:i] + [s[i] + k * exp.period / PERIODIC_STARTS] + s[i + 1:] for s in starts
                  for k in range(PERIODIC_STARTS)]
    if OCTANT in names and names.index(OCTANT) in free:
        i = names.index(OCTANT)
        p = model.parameters[i]
        mirrored = []
        for s in starts:
            m = exp.right - s[i]
            if abs(m - s[i]) > 1e-9 * exp.right and p.inside(m):
                mirrored.append(s[:i] + [m] + s[i + 1:])
        starts += mirrored
    return starts


def _clamp(v: float, lo, hi) -> float:
    if lo is not None and v < lo:
        return lo
    if hi is not None and v > hi:
        return hi
    return v


def _splitting_starts(found, exp: Experiment, x: list, i: int, rise: float) -> list:
    """Starts at the local minima of -ln L in the mass splitting i with the other parameters at x, a free sin^2 2theta at the best of a
    few values: the probability is periodic in dm^2 L / E, and each period can hold a minimum. The step is SPLITTING_PHASE of the fastest
    phase; with more than SPLITTING_POINTS it is longer, and found.coarse says so. At the lowest of these minima the other parameters
    are fitted (minima.search); then the ones more than rise above the best fit so far are left out."""
    low, up = found.lower[i], found.upper[i]
    if low is None or up is None:
        size = SPLITTING_REACH * max(abs(x[i]), abs(exp.rows[i]["init"]))
        low, up = -size if low is None else low, size if up is None else up
    fastest = max(phase_k() * c.L / e for c in exp.channels for nodes in c.energies for e in nodes)
    points = max(3, min(SPLITTING_POINTS, 1 + math.ceil((up - low) * fastest / SPLITTING_PHASE)))
    at = [low + (up - low) * k / (points - 1) for k in range(points)]
    a = exp.names.index(AMPLITUDE) if AMPLITUDE in exp.names else -1
    sizes = [x[a]] if a not in found.free else [x[a], *(found.lower[a] + (found.upper[a] - found.lower[a]) * k / 5 for k in range(1, 6))]
    centre = [float(exp.rows[j]["init"]) if j in found.free and exp.rows[j].get("constraint") else v for j, v in enumerate(x)]
    others = [x] if centre == x else [x, centre]        # the first fit can have pulled a normalization far to make up for a wrong splitting
    scan = [min((found.f(z), z) for z in ([v if j == i else s if j == a else q for j, q in enumerate(y)] for y in others for s in sizes))
            for v in at]
    near = (up - low) / (points - 1)         # the known minimum itself is no new start
    found.coarse = getattr(found, "coarse", False) or near * fastest > 1.01 * SPLITTING_PHASE
    ends = sorted((h, z) for k, (h, z) in enumerate(scan) if h <= min(h for h, _ in scan[max(k - 1, 0):k + 2]) and abs(z[i] - x[i]) > near
                  and math.isfinite(h))[:SPLITTING_LOOKS]
    rest = [j for j in found.free if j != i]
    if rest:                                 # the other parameters followed the first fit so far: which minimum is lower depends on them
        expand = iv.minima.Differences(found.f, [[_width(found, exp, x, j) ** -2 if j == k else 0.0 for k in rest] for j in rest], rest)
        ends = sorted(e[:2] for h, z in ends for e in iv.minima.search(expand, [z], rest, found.lower, found.upper, (), SPLITTING_STEPS))
    return [z for h, z in ends if h < found.best.nll + rise][:SPLITTING_STARTS]


def _width(found, exp: Experiment, x: list, i: int) -> float:
    """A typical error of parameter i: only the steps of the differences follow from it."""
    con, low, up = exp.rows[i].get("constraint"), found.lower[i], found.upper[i]
    return con["sigma"] if con else 0.1 * (up - low if None not in (low, up) else abs(x[i]) or 1.0)


def search_splittings(found, exp: Experiment, rise: float = math.inf) -> None:
    """More fits of found from _splitting_starts of every free mass splitting, on the data and in the toys (TOY_RISE) alike."""
    for i in found.free:
        for _ in range(SPLITTING_TURNS if exp.names[i] in SPLITTINGS else 0):
            before = found.best
            if not found.ok:
                break
            for start in _splitting_starts(found, exp, before.x, i, rise):
                found.attempt(start)
            if not found.best.nll < before.nll - iv.DNLL_TOL:       # else once more, beside the lower minimum
                break


def multistart_fit(model, exp: Experiment, dataset, free: list, x0: list, extra=(), further=None) -> iv.Fit:
    """The lowest converged bounded fit (intervals._bounded_fit, judged by the boundary conditions of section 3.7) over
    the starts extra, the expanded images of x0 (the domain's multistart default) and search_splittings; refused when a fit from another
    start was refused at a lower -ln L. further(found), when given, looks for more minima (intervals.Problem.look_further)."""
    f = (lambda x: model.nll(x, dataset))
    lower = [p.lower for p in model.parameters]
    upper = [p.upper for p in model.parameters]
    found = iv._Lowest(f, free, lower, upper)
    for s in list(extra) + _expanded_starts(model, exp, x0, free):
        found.attempt([_clamp(v, lower[i], upper[i]) for i, v in enumerate(s)])
    search_splittings(found, exp, TOY_RISE if further is None else math.inf)
    if further is not None:
        further(found)
    return found.result()


class OscProblem(iv.Problem):
    """intervals.Problem whose fits are the domain's multistart (both octants, four phases of a periodic nuisance)."""

    def __init__(self, model, exp: Experiment, poi: str | None = None, log: FitLog | None = None) -> None:
        super().__init__(model, poi, log)
        self.exp = exp
        self.coarse = False             # the scan of a mass splitting had to take longer steps than SPLITTING_PHASE
        self.unconstrained = tuple(n for n in (model.names[i] for i in self.free) if n in SPLITTINGS and n not in exp.constrained)

    def look_further(self, found, held: dict) -> None:
        self.coarse = self.coarse or getattr(found, "coarse", False)
        super().look_further(found, held)

    def minima_warnings(self) -> list:
        return super().minima_warnings() + ([COARSE_NOTE] if self.coarse else [])

    def fit(self, dataset=None, mu: float | None = None, starts=()) -> iv.Fit:
        free = [i for i in self.free if mu is None or i != self.p]
        base = self.model.init()
        if mu is None and dataset is None:
            starts = [*starts, *self.observed_starts]
        if mu is not None:
            base[self.p] = float(mu)
            starts = [list(s[:self.p]) + [float(mu)] + list(s[self.p + 1:]) for s in starts]
        best = multistart_fit(self.model, self.exp, dataset, free, base, starts,
                              None if dataset is not None else lambda found: self.look_further(found, {} if mu is None else {self.p: float(mu)}))
        self.log.record(iv._Verdict(best))   # type: ignore[arg-type]  (duck-typed as intervals.Problem.fit does)
        return best


# --------------------------------------------------------------------------------------- accepted sets
def accepted_runs(rows: list) -> list:
    """Maximal runs of accepted grid values (rows sorted by mu): [[first, last], ...]."""
    runs: list = []
    for r in rows:
        if r["accepted"]:
            if runs and runs[-1][2]:
                runs[-1][1] = r["mu"]
            else:
                runs.append([r["mu"], r["mu"], True])
        elif runs:
            runs[-1][2] = False
    return [[a, b] for a, b, _ in runs]


def accepted_arcs(values: list, accepted: list, period: float) -> dict:
    """Accepted grid values on a circle (values equally spaced over one period, ascending) as arcs: an arc through the
    wrap point is one arc (wraps true, its end given also unwrapped, beyond the period)."""
    n = len(values)
    if n < 2 or len(accepted) != n:
        raise OscError("internal: an arc needs at least two grid values")
    step = period / n
    if all(accepted):
        return {"full_circle": True, "arcs": [], "period": period, "grid_step": step}
    if not any(accepted):
        return {"full_circle": False, "empty": True, "arcs": [], "period": period, "grid_step": step}
    k0 = next(k for k in range(n) if not accepted[k])         # start the walk at a rejected value
    arcs, k = [], 0
    while k < n:
        j = (k0 + k) % n
        if accepted[j]:
            start, length = j, 0
            while k < n and accepted[(k0 + k) % n]:
                length += 1
                k += 1
            end = (start + length - 1) % n
            unwrapped = values[start] + (length - 1) * step
            arcs.append({"from": values[start], "to": values[end], "wraps": end < start,
                         "to_unwrapped": unwrapped, "n_values": length, "length": (length - 1) * step})
        else:
            k += 1
    arcs.sort(key=lambda a: a["from"])
    return {"full_circle": False, "arcs": arcs, "period": period, "grid_step": step}


# --------------------------------------------------------------------------------------- engine runs
class DomainRun(iv.Run):
    """intervals.Run on a model built here (not read from a file): the engine's neyman operation, its contexts and
    selections, on an OscProblem."""

    def __init__(self, args, options, model, prob) -> None:   # noqa: D107  (intervals.Run.__init__ reads a file)
        self.args, self.options = args, options
        self.contexts = []
        self.selections = []
        self.reg = iv.xp.registry()
        self.model, self.prob = model, prob
        self.ensemble_sample = []


def _neyman_args(cl, toys, seed, ensemble, theta_gen, lo, hi, points) -> argparse.Namespace:
    return argparse.Namespace(command="neyman", cl=cl, ordering="feldman-cousins", statistic="q-mu", step=None,
                              plain_construction=False, toys=toys, seed=seed, ensemble=ensemble, theta_gen=theta_gen,
                              poi_range=[lo, hi], points=points, allow_plugin=False, extension_registry=None)


def _ctx(op: str, options) -> applicability.Context:
    return applicability.Context(applicability.load(ENTRY, op), options, error=OscError)


def _wrap(exp: Experiment, theta: dict) -> dict:
    if PERIODIC in theta and theta[PERIODIC] is not None:
        theta = dict(theta, **{PERIODIC: theta[PERIODIC] % exp.period})
    return theta


def _octant_check(ctx, exp: Experiment, model, glob: iv.Fit) -> dict | None:
    """Both octant minima of a free theta23 on the data; warn when they are closer than OCTANT_RESOLVED_DELTA_NLL."""
    if OCTANT not in model.names or model.parameters[model.index(OCTANT)].role == "fixed":
        return None
    i = model.index(OCTANT)
    free = [k for k, p in enumerate(model.parameters) if p.role != "fixed"]
    low, high = [p.lower for p in model.parameters], [p.upper for p in model.parameters]
    out = {}
    for side, (lo, hi) in (("lower", (low[i], 0.5 * exp.right)), ("upper", (0.5 * exp.right, high[i]))):
        if lo is None or hi is None or not lo < hi:
            return None
        lw, up = list(low), list(high)
        lw[i], up[i] = lo, hi
        x0 = list(glob.x)
        if not lo <= x0[i] <= hi:          # start from the mirror image of the best fit in the other octant
            x0[i] = _clamp(exp.right - x0[i], lo, hi)
        found = iv._Lowest(lambda x: model.nll(x), free, lw, up)
        for start in (x0[i], 0.5 * (lo + hi), lo + 0.1 * (hi - lo), hi - 0.1 * (hi - lo)):   # a few starts per side
            xs = list(x0)
            xs[i] = start
            found.attempt(xs)
        search_splittings(found, exp)
        r = found.result()
        edge = 0.5 * exp.right     # theta23 = 45 deg (pi/4): the boundary between the octants
        at_boundary = abs(r.x[i] - edge) <= 1e-6 * exp.right
        out[side] = {"ok": r.ok, "nll": r.nll, OCTANT: r.x[i], "at_octant_boundary": at_boundary}
    if not (out["lower"]["ok"] and out["upper"]["ok"]):
        return out
    out["delta_nll"] = abs(out["lower"]["nll"] - out["upper"]["nll"])
    out["minimum_at_octant_boundary"] = [sd for sd in ("lower", "upper") if out[sd]["at_octant_boundary"]]
    # a side whose minimum sits on 45 deg has no interior minimum: the delta_nll then compares the other side's
    # minimum with maximal mixing, which is reported (not hidden) through the flag
    ctx.check("octant-resolved", out["delta_nll"], evidence={"delta_nll": out["delta_nll"],
                                                             "minimum_at_octant_boundary": out["minimum_at_octant_boundary"]})
    return out


def interval(exp: Experiment, args, options) -> tuple[dict, list]:
    """Feldman-Cousins interval of args.poi; returns the result and the contexts (engine first, then this tool's)."""
    model = build_model(exp)
    prob = OscProblem(model, exp, args.poi)
    run = DomainRun(args, options, model, prob)
    own = _ctx("interval", options)
    periodic = prob.poi == PERIODIC
    if periodic:
        if args.poi_range is not None:
            ctx_ok = abs((args.poi_range[1] - args.poi_range[0]) - exp.period) <= 1e-9 * exp.period
            own.check("periodic-grid-one-period", ctx_ok, evidence={"poi_range": args.poi_range, "period": exp.period})
            lo = args.poi_range[0]
        else:
            own.check("periodic-grid-one-period", True, evidence={"period": exp.period})
            lo = 0.0
        n = args.points
        if n < 4:
            raise OscError("--points must be at least 4 for a periodic POI")
        hi = lo + exp.period * (n - 1) / n
    else:
        if args.poi_range is None:
            raise OscError("interval: --poi-range LO HI is required for a non-periodic POI")
        lo, hi, n = args.poi_range[0], args.poi_range[1], args.points
    if not args.toys:
        raise OscError("interval: the Feldman-Cousins construction needs --toys, --seed and --ensemble (oscillation "
                       "parameters violate Wilks' conditions; no asymptotic interval is offered)")
    sub = _neyman_args(args.cl, args.toys, args.seed, args.ensemble, args.theta_gen, lo, hi, n)
    run.args = sub
    res = iv.restarted(run, lambda r: iv.run_neyman(r, sub))
    run.contexts.append(own)
    out = {"label": LABEL, "operation": "interval", "poi": prob.poi, "cl": args.cl, "periodic": periodic,
           "method": "Feldman-Cousins (Neyman construction, two-sided profile likelihood ratio, nuisances profiled; "
                     "core/stats/intervals.py neyman)", "engine": {k: v for k, v in res.items()
                                                                 if k not in ("interval", "construction")}}
    cons = res.get("construction")
    if cons is not None:
        rows = cons["rows"]
        out["construction"] = cons
        if periodic:
            out["accepted_set"] = accepted_arcs([r["mu"] for r in rows], [r["accepted"] for r in rows], exp.period)
        else:
            out["accepted_set"] = {"runs": accepted_runs(rows), "convex": cons.get("convex", True),
                                   "lower_at_grid_end": cons.get("lower_at_grid_end"),
                                   "upper_at_grid_end": cons.get("upper_at_grid_end")}
        z2 = _ND.inv_cdf(0.5 * (1.0 + args.cl)) ** 2
        wilks = [{"mu": r["mu"], "accepted": r["tests"]["two-sided"]["t_obs"] <= z2} for r in rows]
        out["not_used"] = {"wilks_set": (accepted_arcs([w["mu"] for w in wilks], [w["accepted"] for w in wilks],
                                                       exp.period) if periodic else {"runs": accepted_runs(wilks)}),
                           "reason": f"t <= chi2_1 quantile {z2:.6g}: Wilks' theorem fails for oscillation parameters "
                                     "(physical boundaries, periodicity, degeneracies); shown for comparison only"}
    glob = prob.fit(None, None)
    if glob.ok:
        theta = _wrap(exp, dict(zip(model.names, glob.x)))
        out["global_fit"] = {"theta": theta, "nll": glob.nll}
        octant = _octant_check(own, exp, model, glob)
        if octant is not None:
            out["octant"] = octant
    for k in ("status", "incomplete_reasons", "warnings", "empty"):
        if k in res:
            out[k] = res[k]
    return out, [run]


# --------------------------------------------------------------------------------------- mass ordering
def _ordering_rows(exp: Experiment, inverted: bool) -> list:
    rows = []
    for r in exp.rows:
        r = dict(r, role="nuisance" if r["role"] == "poi" else r["role"])
        if r["name"] == "dm31":
            if r["init"] <= 0 or (r["lower"] is not None and r["lower"] < 0):
                raise OscError("mass-ordering: give dm31 for the normal ordering (value > 0, lower >= 0); the "
                               "inverted ordering mirrors its value and bounds, or takes its inverted block")
            if r["lower"] is None:
                r["lower"] = 0.0
            if inverted:
                inv = r.get("inverted")
                if inv is not None:
                    if not (inv["lower"] < inv["upper"] <= 0 and inv["lower"] <= inv["value"] <= inv["upper"]):
                        raise OscError("mass-ordering: dm31 inverted needs lower < upper <= 0 and value inside")
                    r.update(init=inv["value"], lower=inv["lower"], upper=inv["upper"])
                else:
                    r.update(init=-r["init"], lower=None if r["upper"] is None else -r["upper"], upper=-r["lower"])
            r.pop("inverted", None)
        rows.append(r)
    if "dm31" not in [r["name"] for r in rows]:
        raise OscError("mass-ordering needs a three-flavour channel (parameter dm31)")
    return rows


def _fit_hyp(model, exp: Experiment, dataset, seen: set | None = None) -> iv.Fit:
    """The global fit of an ordering; with seen, for the data and the Asimov data sets, also the search for other minima, which adds
    "several", "unsearched" and "coarse" to seen when it found others, could not start or had to scan in long steps."""
    free = [i for i, p in enumerate(model.parameters) if p.role != "fixed"]
    aux = dict(zip(exp.constrained, (dataset or model.blocks)["aux"]))
    spread = {i: (math.copysign(aux[r["name"]], model.init()[i]), r["constraint"]["sigma"])
              for i, r in enumerate(exp.rows) if i in free and r["name"] in aux}

    def look(found):
        ends = iv.other_minima(found, spread) if found.ok else []
        near = [e for e in iv.minima.distinct(ends, free) if e[0] <= found.best.nll + iv.FAR_END]
        seen.update(k for k, on in (("several", len(near) > 1), ("unsearched", found.unsearched), ("coarse", getattr(found, "coarse", False))) if on)
    return multistart_fit(model, exp, dataset, free, model.init(), (), look if seen is not None else None)


def _tail(k: int, n: int) -> dict:
    p = k / n if n else None
    out = {"k": k, "n": n, "p": p}
    if n:
        out["mc_error"] = math.sqrt(max(p * (1 - p), 0.0) / n)
        if k == 0:
            out["upper_bound_95"] = 1.0 - 0.05 ** (1.0 / n)
    return out


def _z(p):
    if p is None:
        return None
    if p <= 0.0:
        return math.inf
    if p >= 1.0:
        return -math.inf
    return -_ND.inv_cdf(p)


def gaussian_tail(t: float, t0: float, upper: bool, sign: float) -> float | None:
    """P(T >= t) (upper) or P(T <= t) for T ~ N(sign t0, 2 sqrt t0); None when t0 <= 0."""
    if not t0 > 0:
        return None
    zz = (t - sign * t0) / (2.0 * math.sqrt(t0))
    return 0.5 * math.erfc((zz if upper else -zz) / math.sqrt(2.0))       # 1 - cdf(zz) would end at 0 from 8.3 standard deviations on


def mass_ordering(exp: Experiment, args, options) -> tuple[dict, list]:
    ctx = _ctx("mass-ordering", options)
    models = {"normal": build_model(exp, _ordering_rows(exp, False)),
              "inverted": build_model(exp, _ordering_rows(exp, True))}
    seen: set = set()
    fits = {h: _fit_hyp(m, exp, None, seen) for h, m in models.items()}
    ok = all(f.ok for f in fits.values())
    ctx.check("fit-converged", ok, evidence=None if ok else {h: f.reasons for h, f in fits.items() if not f.ok})
    out = {"label": LABEL, "operation": "mass-ordering",
           "fits": {h: {"ok": f.ok, "nll": f.nll if math.isfinite(f.nll) else None,
                        "theta": _wrap(exp, dict(zip(models[h].names, f.x)))} for h, f in fits.items()}}
    if not ok:
        out["status"] = "failed"
        return out, [ctx]
    t_obs = 2.0 * (fits["inverted"].nll - fits["normal"].nll)
    out["statistic"] = {"definition": "T = chi2_min(IO) - chi2_min(NO) = 2 (NLL_IO - NLL_NO); T > 0 favours the normal "
                                      "ordering; the orderings are not nested, so T has no chi2 reference",
                        "observed": t_obs}
    min_exp = min(min(exp.expected(fits[h].x)) for h in fits)
    ctx.check("asymptotic-counts", min_exp, evidence={"min_expected": min_exp})
    # Asimov T0 of each ordering at its generation point
    kind = args.ensemble
    # toys are generated from the declared values (plug-in, unconditional-prior) or, for the conditional kinds, from
    # the generator's conditional fit started there (the same multistart as the fit above, hence the same point)
    gen = {h: m.init() for h, m in models.items()}
    asimov_at = {h: (list(fits[h].x) if kind is None or kind.startswith("conditional") else gen[h]) for h in models}
    t0 = {}
    for h, other in (("normal", "inverted"), ("inverted", "normal")):
        asimov = {"observed": exp.expected(asimov_at[h]), "aux": models[h].measured_aux(asimov_at[h])}
        a_h, a_o = _fit_hyp(models[h], exp, asimov, seen), _fit_hyp(models[other], exp, asimov, seen)
        t0[h] = 2.0 * (a_o.nll - a_h.nll) if a_h.ok and a_o.ok else None
    free_splittings = [n for n in exp.names if n in SPLITTINGS and n not in exp.constrained
                       and models["normal"].parameters[models["normal"].index(n)].role != "fixed"]
    notes = iv.minima_messages("several" in seen, (), free_splittings, unsearched="unsearched" in seen)
    if notes or "coarse" in seen:
        out["warnings"] = notes + ([COARSE_NOTE] if "coarse" in seen else [])
    out["asimov"] = {"T0_normal": t0["normal"], "T0_inverted": t0["inverted"],
                     "generation_points": {h: _wrap(exp, dict(zip(models[h].names, asimov_at[h]))) for h in gen},
                     "definition": "T0 of an ordering: T on the Asimov data set of that ordering (expected counts and "
                                   "constraint values at its generation point), wrong ordering minus true"}
    approx = {"p_inverted": gaussian_tail(t_obs, t0["inverted"], True, -1.0) if t0["inverted"] else None,
              "p_normal": gaussian_tail(t_obs, t0["normal"], False, 1.0) if t0["normal"] else None,
              "model": "Gaussian limit (Blennow, Coloma, Huber and Schwetz 2014): T ~ N(+T0, 2 sqrt T0) under NO, "
                       "N(-T0, 2 sqrt T0) under IO"}
    out["median_sensitivity"] = {
        "normal_true_z": math.sqrt(t0["normal"]) if t0["normal"] and t0["normal"] > 0 else None,
        "inverted_true_z": math.sqrt(t0["inverted"]) if t0["inverted"] and t0["inverted"] > 0 else None,
        "definition": "sqrt(T0): in the Gaussian limit the median experiment of the true ordering rejects the other "
                      "with p = 1 - Phi(sqrt T0) (one-sided); an approximation to the median sensitivity, never the "
                      "observed significance"}
    if not args.toys:
        out["observed"] = {"normal_approximation": approx}
        ctx.check("gaussian-limit", False, calibration=None,
                  message="the observed p-values need toys (--toys, --seed, --ensemble); the Gaussian-limit numbers "
                          "are not calibrated")
        return out, [ctx]
    if args.seed is None or kind is None:
        raise OscError("mass-ordering with --toys needs --seed and --ensemble (the ensemble kind has no default)")
    results, samples = {}, {}
    for h, seed in (("normal", args.seed), ("inverted", args.seed + 1)):
        spec = te.EnsembleSpec(kind=kind, seed=seed, n_toys=args.toys)
        sample: list = []

        def ev(toy, index, _sample=sample):
            if len(_sample) < iv.ENSEMBLE_SAMPLE_TOYS:
                _sample.append((list(toy.aux), list(toy.theta_gen)))
            ds = {"observed": list(toy.main), "aux": list(toy.aux)}
            fn, fi = _fit_hyp(models["normal"], exp, ds), _fit_hyp(models["inverted"], exp, ds)
            if not (fn.ok and fi.ok):
                raise te.ToyFailure("fit_failed")
            return 2.0 * (fi.nll - fn.nll)
        try:
            results[h] = te.run_model(spec, models[h], gen[h], ev)
        except te.EnsembleError as exc:
            raise OscError(f"ensemble: {exc}") from exc
        samples[h] = sample
    for h in results:
        smp = samples[h]
        aux = [s[0] for s in smp] if any(s[0] for s in smp) else None
        ctx.ensemble(kind, aux, [s[1] for s in smp], list(fits[h].x) if kind.startswith("conditional") else None)
    vals = {h: [v for _, o, v in r["rows"] if o == "ok" and v is not None and math.isfinite(v)]
            for h, r in results.items()}
    failed = sum(r["generated"] - len(vals[h]) for h, r in results.items())
    ctx.check("toy-failure-rate", failed / max(1, 2 * args.toys))
    k_io = sum(1 for v in vals["inverted"] if v >= t_obs)
    k_no = sum(1 for v in vals["normal"] if v <= t_obs)
    toys_out = {"p_inverted": _tail(k_io, len(vals["inverted"])), "p_normal": _tail(k_no, len(vals["normal"])),
                "seeds": {"normal": args.seed, "inverted": args.seed + 1}, "ensemble": kind, "failed_toys": failed}
    toys_out["z_inverted"] = _z(toys_out["p_inverted"]["p"])
    toys_out["z_normal"] = _z(toys_out["p_normal"]["p"])
    dist = {}
    for h, v in vals.items():
        if len(v) > 1:
            mean = math.fsum(v) / len(v)
            sd = math.sqrt(math.fsum((x - mean) ** 2 for x in v) / (len(v) - 1))
            dist[h] = {"mean": mean, "sd": sd}
    toys_out["distribution"] = dist
    out["observed"] = {"toys": toys_out, "normal_approximation": approx}
    # the R1 approximation rule at T_obs for each ordering, m = 2 comparisons
    z = _ND.inv_cdf(1.0 - 0.05 / 4.0)
    verdicts, undecided = {}, False
    for h, key in (("inverted", "p_inverted"), ("normal", "p_normal")):
        tail = toys_out[key]
        pa = approx[key]
        if pa is None or tail["n"] == 0:
            undecided = True
            continue
        if min(tail["k"], tail["n"] - tail["k"]) < GAUSSIAN_MIN_EXCEEDANCES:
            undecided = True
            verdicts[h] = {"decided": False, "reason": f"fewer than {GAUSSIAN_MIN_EXCEEDANCES} toys on one side of T_obs"}
            continue
        tol = GAUSSIAN_TAU * tail["p"] + z * tail["mc_error"]
        verdicts[h] = {"decided": True, "toy_p": tail["p"], "approx_p": pa, "tolerance": tol,
                       "agrees": abs(pa - tail["p"]) <= tol}
    toys_out["gaussian_limit_check"] = {"rule": f"|p_approx - p_toy| <= {GAUSSIAN_TAU} p_toy + z_(1-0.05/4) sigma_toy",
                                        "per_ordering": verdicts}
    if undecided:
        outcome = "undecided"
    else:
        outcome = "holds" if all(v["agrees"] for v in verdicts.values()) else "fails"
    cal = {"method": "toys at T_obs, R1 approximation rule", "n_toys": args.toys, "tolerance": GAUSSIAN_TAU,
           "outcome": outcome, "verdict": json.dumps({h: v.get("agrees") for h, v in verdicts.items()})}
    if outcome == "fails":
        cal["method_switched_to"] = "toys"
    ctx.check("gaussian-limit", outcome == "holds", calibration=cal)
    if failed:
        out["status"] = "incomplete"
        out["incomplete_reasons"] = ["toy-fits-failed"]
    return out, [ctx]


# --------------------------------------------------------------------------------------- raster and global scans
def _scan_grids(args) -> tuple[list, list]:
    if args.dm2_values:
        try:
            dm2 = [float(v) for v in args.dm2_values.split(",")]
        except ValueError:
            raise OscError("--dm2-values must be comma-separated numbers") from None
    elif args.dm2_range:
        lo, hi = args.dm2_range
        if not (lo > 0 and hi > lo) or args.dm2_points < 2:
            raise OscError("--dm2-range needs 0 < LO < HI and --dm2-points >= 2 (log-spaced)")
        dm2 = [lo * (hi / lo) ** (k / (args.dm2_points - 1)) for k in range(args.dm2_points)]
    else:
        raise OscError("give --dm2-range LO HI with --dm2-points, or --dm2-values")
    if not all(math.isfinite(v) and v > 0 for v in dm2) or any(b <= a for a, b in zip(dm2, dm2[1:])):
        raise OscError("dm2 values must be positive and increasing")
    lo, hi = args.mixing_range
    if not 0.0 <= lo < hi <= 1.0 or args.mixing_points < 2:
        raise OscError("--mixing-range must lie in [0, 1] with LO < HI, and --mixing-points >= 2")
    mix = [lo + (hi - lo) * k / (args.mixing_points - 1) for k in range(args.mixing_points)]
    if len(mix) * len(dm2) > MAX_GRID_POINTS:
        raise OscError(f"the scan grid has {len(mix) * len(dm2)} values, above {MAX_GRID_POINTS}")
    return mix, dm2


def _two_flavour_rows(exp: Experiment, dm2_fixed: float | None) -> list:
    if "sin2_2theta" not in exp.names or "dm2" not in exp.names:
        raise OscError("raster and global-scan need two-flavour channels (parameters sin2_2theta and dm2)")
    rows = []
    for r in exp.rows:
        r = dict(r)
        if r["name"] == "sin2_2theta":
            r["role"] = "poi"
        elif r["role"] == "poi":
            r["role"] = "nuisance"
        if r["name"] == "dm2":
            if dm2_fixed is None:
                r["role"] = "nuisance"
            else:
                r.update(role="fixed", init=dm2_fixed, lower=None, upper=None)
                r.pop("constraint", None)
        rows.append(r)
    return rows


def _parse_theta_gen(exp: Experiment, args, scanned) -> dict | None:
    """--theta-gen validated: a JSON object {nuisance: number} naming only free parameters that are not scanned
    (the POI, or sin2_2theta and dm2 of a scan), with finite values inside their bounds; only with --ensemble plug-in.
    Anything else is rejected (OscError, exit 2), never passed on or applied partly."""
    text = getattr(args, "theta_gen", None)
    if text is None:
        return None
    if args.ensemble != "plug-in":
        raise OscError("--theta-gen is used only with --ensemble plug-in (the nuisance point the toys are made at)")
    try:
        plug = json.loads(text)
    except ValueError as exc:
        raise OscError(f"--theta-gen is not JSON: {exc}") from None
    if not isinstance(plug, dict):
        raise OscError("--theta-gen must be a JSON object {nuisance: value}")
    rows = {r["name"]: r for r in exp.rows}
    out = {}
    for k, v in plug.items():
        r = rows.get(k)
        if r is None or r["role"] == "fixed" or k in scanned:
            raise OscError(f"--theta-gen: {k!r} is not a nuisance of this run (allowed: "
                           f"{sorted(n for n, x in rows.items() if x['role'] != 'fixed' and n not in scanned)})")
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
            raise OscError(f"--theta-gen: {k!r} must be a finite number")
        if (r["lower"] is not None and v < r["lower"]) or (r["upper"] is not None and v > r["upper"]):
            raise OscError(f"--theta-gen: {k} = {v} lies outside [{r['lower']}, {r['upper']}]")
        out[k] = float(v)
    return out


def _toy_required(args, what: str) -> None:
    if not args.toys or args.seed is None or args.ensemble is None:
        raise OscError(f"{what} needs --toys, --seed and --ensemble (a Feldman-Cousins construction; no chi2 reference)")


def raster(exp: Experiment, args, options) -> tuple[dict, list]:
    _toy_required(args, "raster")
    mix, dm2 = _scan_grids(args)
    own = _ctx("raster", options)
    rows, runs, statuses = [], [], []
    for m in dm2:
        rws = _two_flavour_rows(exp, m)
        model = build_model(exp, rws)
        prob = OscProblem(model, exp, "sin2_2theta")
        sub = _neyman_args(args.cl, args.toys, args.seed, args.ensemble, args.theta_gen, mix[0], mix[-1], len(mix))
        run = DomainRun(sub, options, model, prob)
        try:
            res = iv.restarted(run, lambda r, _sub=sub: iv.run_neyman(r, _sub))
        except iv.FitFailed as exc:
            own.check("fit-converged", False, evidence={"dm2": m, "reasons": [str(exc)]})
            return {"label": LABEL, "operation": "raster", "status": "failed", "rows": rows,
                    "error": f"dm2 = {m:g}: {exc}"}, [own]
        res = iv.finish(run, res)
        st = res.get("status", "ok")
        statuses.append(st)
        rows.append({"dm2": m, "interval": res.get("interval"), "runs": accepted_runs(res["construction"]["rows"])
                     if "construction" in res else None, "status": st,
                     "ledger_not_pass": [i["name"] for i in res.get("assumption_ledger", [])
                                         if i.get("result") != "pass" or i.get("action") != "none"]})
        runs.append(run)
    own.check("fit-converged", True)
    out = {"label": LABEL, "operation": "raster", "cl": args.cl, "rows": rows,
           "question": "raster scan: at each fixed dm2, which sin2_2theta values are accepted (a one-parameter "
                       "Feldman-Cousins construction per row; coverage holds row by row, not for the (sin2_2theta, "
                       "dm2) pair)",
           "method": "Feldman-Cousins in sin2_2theta at fixed dm2 (core/stats/intervals.py neyman)",
           "grid": {"mixing": mix, "dm2": dm2}, "toys": args.toys, "seed": args.seed, "ensemble": args.ensemble}
    rank = {"ok": 0, "incomplete": 1, "failed": 2, "refused": 3}
    worst = max(statuses, key=lambda s: rank.get(s, 2))
    out["status"] = worst
    if worst == "incomplete":
        out["incomplete_reasons"] = ["raster-row-incomplete"]
    return out, [own] + runs[:1]


def global_scan(exp: Experiment, args, options) -> tuple[dict, list]:
    _toy_required(args, "global-scan")
    mix, dm2 = _scan_grids(args)
    ctx = _ctx("global-scan", options)
    rows_full = _two_flavour_rows(exp, None)
    for r in rows_full:
        if r["name"] == "dm2":   # the global fit is refined inside the scanned dm2 range
            r.update(lower=dm2[0], upper=dm2[-1], init=_clamp(r["init"], dm2[0], dm2[-1]))
    full = build_model(exp, rows_full)
    i_dm2 = full.index("dm2")
    probs = {}
    for m in dm2:
        model = build_model(exp, _two_flavour_rows(exp, m))
        probs[m] = (model, OscProblem(model, exp, "sin2_2theta"))
    fullprob = OscProblem(full, exp, "sin2_2theta")
    n_grid = len(mix) * len(dm2)
    cost = {"grid_values": n_grid, "toys_per_value": args.toys, "fits": n_grid * args.toys * (n_grid + 1),
            "definition": "every toy is profiled over the whole grid (G fits) plus one refining fit, at each of the G "
                          "grid values"}
    if cost["fits"] > GLOBAL_SCAN_MAX_FITS:
        raise OscError(f"global-scan would run {cost['fits']} fits (G = {n_grid} grid values, {args.toys} toys each), "
                       f"above {GLOBAL_SCAN_MAX_FITS} [Proposal]: use a coarser grid, fewer toys, or partition the grid")
    fails = [0]

    def profile_grid(ds):
        grid = {}
        for m in dm2:
            _model, p = probs[m]
            for s in mix:
                r = p.fit(ds, s)
                if not r.ok:
                    fails[0] += 1
                grid[(s, m)] = r.nll if r.ok else math.inf
        best = min(grid, key=lambda key: grid[key])
        x0 = full.init()
        x0[full.index("sin2_2theta")], x0[i_dm2] = best
        ref = fullprob.fit(ds, None, [x0])
        glob = min(grid[best], ref.nll if ref.ok else math.inf)
        return grid, glob, best

    grid_obs, glob_obs, best_obs = profile_grid(None)
    ok = math.isfinite(glob_obs)
    ctx.check("fit-converged", ok, evidence=None if ok else {"reason": "no grid value has a finite likelihood"})
    if not ok:
        return {"label": LABEL, "operation": "global-scan", "status": "failed"}, [ctx]
    no_mixing = best_obs[0] <= 0.0   # dm2 is undefined at zero mixing: every dm2 gives the same likelihood there
    ctx.check("minimum-inside-dm2-grid", no_mixing or best_obs[1] not in (dm2[0], dm2[-1]),
              evidence={"best_grid_point": {"sin2_2theta": best_obs[0], "dm2": best_obs[1]},
                        "dm2_undefined_at_best": no_mixing})
    alpha = 1.0 - args.cl
    rows, failed, sample = [], 0, []
    for m in dm2:
        model, p = probs[m]
        for s in mix:
            t_obs = 2.0 * (grid_obs[(s, m)] - glob_obs)
            th = p.model.init()
            th[p.p] = s
            if args.ensemble == "plug-in":
                for k, v in (_parse_theta_gen(exp, args, ("sin2_2theta", "dm2")) or {}).items():
                    th[model.index(k)] = v
            spec = te.EnsembleSpec(kind=args.ensemble, seed=args.seed, n_toys=args.toys)

            first = not rows

            def ev(toy, index, _s=s, _m=m, _first=first):
                if _first and len(sample) < iv.ENSEMBLE_SAMPLE_TOYS:   # the ensemble check reads one grid value
                    sample.append((list(toy.aux), list(toy.theta_gen)))
                ds = {"observed": list(toy.main), "aux": list(toy.aux)}
                g, gl, _b = profile_grid(ds)
                if not math.isfinite(gl) or not math.isfinite(g[(_s, _m)]):
                    raise te.ToyFailure("fit_failed")
                return 2.0 * (g[(_s, _m)] - gl)
            try:
                res = te.run_model(spec, model, th, ev)
            except te.EnsembleError as exc:
                raise OscError(f"ensemble: {exc}") from exc
            vals = [v for _, o, v in res["rows"] if o == "ok" and v is not None and math.isfinite(v)]
            failed += res["generated"] - len(vals)
            k = sum(1 for v in vals if v >= t_obs - 1e-9)
            pv = (k + 1) / (len(vals) + 1) if vals else None    # the data count as one more toy (intervals.neyman_grid)
            rows.append({"sin2_2theta": s, "dm2": m, "t_obs": t_obs, "k": k, "n": len(vals), "p": pv,
                         "accepted": pv is not None and pv > alpha})
    if sample:
        aux = [x[0] for x in sample] if any(x[0] for x in sample) else None
        ctx.ensemble(args.ensemble, aux, [x[1] for x in sample], None)
    ctx.check("toy-failure-rate", failed / max(1, len(rows) * args.toys))
    region = []
    for m in dm2:
        acc = [r["sin2_2theta"] for r in rows if r["dm2"] == m and r["accepted"]]
        region.append({"dm2": m, "accepted_sin2_2theta": [min(acc), max(acc)] if acc else None,
                       "runs": accepted_runs([{"mu": r["sin2_2theta"], "accepted": r["accepted"]}
                                              for r in rows if r["dm2"] == m])})
    out = {"label": LABEL, "operation": "global-scan", "cl": args.cl, "rows": rows, "region": region,
           "best_fit": {"sin2_2theta": best_obs[0], "dm2": best_obs[1], "nll": glob_obs},
           "question": "global scan: which (sin2_2theta, dm2) pairs are accepted jointly (a two-parameter "
                       "Feldman-Cousins construction); not the union of raster intervals",
           "method": "Neyman construction on the (sin2_2theta, dm2) grid, t = 2 (NLL(s, dm2) - min over the grid "
                     "refined by a fit), toys at each grid value",
           "toys": args.toys, "seed": args.seed, "ensemble": args.ensemble, "failed_toys": failed, "cost": cost,
           "random_numbers": "common random numbers: the toys of every grid value use the same --seed stream "
                             "(toy i of each grid value draws from toy_seed(seed, i)), so neighbouring grid values "
                             "are correlated and their acceptances are not independent"}
    if failed:
        out["status"] = "incomplete"
        out["incomplete_reasons"] = ["toy-fits-failed"]
    return out, [ctx]


# --------------------------------------------------------------------------------------- pull and covariance
def _solve_vec(a, v, what: str) -> list:
    """x with a x = v (core/stats/_linalg.solve on a one-column matrix)."""
    return [row[0] for row in solve(a, [[x] for x in v], error=OscError, what=what)]


def _vec(x, what: str, n: int | None = None) -> list:
    if not isinstance(x, list) or not x or (n is not None and len(x) != n):
        raise OscError(f"{what} must be a list of {n if n is not None else 'one or more'} numbers")
    return [_num(v, what) for v in x]


def pull_covariance(doc, options) -> tuple[dict, list]:
    ctx = _ctx("pull-covariance", options)
    if not isinstance(doc, dict):
        raise OscError("the input must be a JSON object")
    y = _vec(doc.get("observed"), "observed")
    n = len(y)
    t = _vec(doc.get("prediction"), "prediction", n)
    if "stat_covariance" in doc:
        cov = doc["stat_covariance"]
        if not isinstance(cov, list) or len(cov) != n:
            raise OscError(f"stat_covariance must be {n} x {n}")
        V = [_vec(row, "stat_covariance row", n) for row in cov]
        if any(abs(V[i][j] - V[j][i]) > 1e-12 * max(abs(V[i][j]), math.sqrt(abs(V[i][i] * V[j][j])))
               for i in range(n) for j in range(i)):
            raise OscError("stat_covariance must be symmetric")
    else:
        sig = _vec(doc.get("stat_sigma"), "stat_sigma", n)
        if any(s <= 0 for s in sig):
            raise OscError("stat_sigma must be positive")
        V = [[sig[i] ** 2 if i == j else 0.0 for j in range(n)] for i in range(n)]
    shifts = doc.get("shifts")
    if not isinstance(shifts, list) or not shifts:
        raise OscError("shifts must be a non-empty list of {name, up, down (optional)}")
    names, up, down = [], [], []
    for k, s in enumerate(shifts):
        if not isinstance(s, dict) or not isinstance(s.get("name"), str):
            raise OscError(f"shifts[{k}] needs a name")
        names.append(s["name"])
        u = _vec(s.get("up"), f"shift {s['name']} up", n)
        d = _vec(s["down"], f"shift {s['name']} down", n) if s.get("down") is not None else [-v for v in u]
        up.append(u)
        down.append(d)
    if len(set(names)) != len(names):
        raise OscError("shift names must be distinct")
    try:
        cholesky(V, "stat_covariance")
    except LinAlgError:
        ctx.check("covariance-positive-definite", False)
    sym = [[0.5 * (u - d) for u, d in zip(uk, dk)] for uk, dk in zip(up, down)]   # the symmetric (linear) part
    asym = max((abs(u + d) / max(1e-300, abs(u) + abs(d)) for uk, dk in zip(up, down) for u, d in zip(uk, dk)
                if abs(u) + abs(d) > 0), default=0.0)
    ctx.check("linear-in-pulls", asym, evidence={"max_relative_asymmetry": asym})
    ctx.check("gaussian-errors")
    r = [a - b for a, b in zip(y, t)]
    K = len(names)
    C = [[V[i][j] + math.fsum(sym[k][i] * sym[k][j] for k in range(K)) for j in range(n)] for i in range(n)]
    try:
        cholesky(C, "total covariance")
        w = _solve_vec(C, r, "total covariance")
    except LinAlgError:
        ctx.check("covariance-positive-definite", False)
        raise OscError("covariance-positive-definite: V + sum s s^T is not positive definite") from None
    chi2_cov = math.fsum(a * b for a, b in zip(r, w))
    # pull method, linear part: normal equations (S^T V^-1 S + I) xi = S^T V^-1 r
    vin = [_solve_vec(V, [sym[k][i] for i in range(n)], "stat_covariance") for k in range(K)]
    vr = _solve_vec(V, r, "stat_covariance")
    A = [[math.fsum(sym[a][i] * vin[b][i] for i in range(n)) + (1.0 if a == b else 0.0) for b in range(K)]
         for a in range(K)]
    rhs = [math.fsum(sym[a][i] * vr[i] for i in range(n)) for a in range(K)]
    xi = _solve_vec(A, rhs, "pull normal matrix")

    def chi2_pull(x, piecewise):
        """chi2 of the pull method at pulls x: linear shifts x sym, or piecewise x up (x >= 0) and |x| down (x < 0)."""
        pred = list(t)
        for k in range(K):
            for i in range(n):
                if not piecewise:
                    pred[i] += x[k] * sym[k][i]
                else:
                    pred[i] += x[k] * up[k][i] if x[k] >= 0 else -x[k] * down[k][i]
        res = [a - b for a, b in zip(y, pred)]
        q = _solve_vec(V, res, "stat_covariance")
        return math.fsum(a * b for a, b in zip(res, q)) + math.fsum(v * v for v in x)
    chi2_lin = chi2_pull(xi, False)
    Ainv = solve(A, [[1.0 if i == j else 0.0 for j in range(K)] for i in range(K)], error=OscError,
                 what="pull normal matrix")
    out = {"label": LABEL, "operation": "pull-covariance", "chi2_covariance": chi2_cov, "chi2_pull": chi2_lin,
           "difference": chi2_lin - chi2_cov, "n_bins": n, "n_shifts": K,
           "pulls": [{"name": nm, "value": xi[k], "error": math.sqrt(Ainv[k][k])} for k, nm in enumerate(names)],
           "equivalence": "chi2 by the pull method equals chi2 by the covariance method (Woodbury identity) when the "
                          "prediction is linear in the pulls, the errors are Gaussian with a parameter-independent "
                          "covariance and the pulls have unit Gaussian priors; the pull method also gives the pulls"}
    if asym > 0:
        from core.stats.fit_diagnostics import newton_fit
        fit = newton_fit(lambda x: chi2_pull(x, True), list(xi))
        out["asymmetric"] = {"chi2_pull_piecewise": fit.fval, "pulls": dict(zip(names, fit.x)),
                             "converged": fit.ok, "difference_to_covariance": fit.fval - chi2_cov,
                             "note": "pulls with piecewise-linear shifts (up for xi >= 0, down for xi < 0); the "
                                     "covariance method uses the symmetric part (up - down) / 2"}
    return out, [ctx]


# --------------------------------------------------------------------------------------- CLI
class JsonArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        print(json.dumps({"label": LABEL, "status": "rejected", "error": message}, indent=1))
        self.exit(2)


def build_parser() -> argparse.ArgumentParser:
    p = JsonArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter,
                           epilog=__doc__.split("\n\n", 1)[1])
    sub = p.add_subparsers(dest="command", required=True, parser_class=JsonArgumentParser)

    def toys(q, cl=0.6827, plug=True):
        q.add_argument("--input", required=True, help="oscillation experiment (JSON; module --help)")
        q.add_argument("--cl", type=float, default=cl, help=f"confidence level (default {cl})")
        q.add_argument("--toys", type=int, default=0, help=f"toys per grid value or ordering (1 to {iv.MAX_TOYS})")
        q.add_argument("--seed", type=int, help="required with --toys")
        q.add_argument("--ensemble", choices=te.ENSEMBLES, help="required with --toys: the toy ensemble kind")
        if plug:
            q.add_argument("--theta-gen", help="plug-in ensemble: JSON object of nuisance values the toys are made at")
        applicability.add_argument(q)

    a = sub.add_parser("interval", help="Feldman-Cousins interval of one oscillation parameter")
    toys(a)
    a.add_argument("--poi", help="the parameter of interest (default: the single poi row)")
    a.add_argument("--poi-range", type=float, nargs=2, metavar=("LO", "HI"),
                   help="grid range (required unless the POI is periodic: then one period starting at LO)")
    a.add_argument("--points", type=int, default=41, help="grid values (default 41)")
    sub_mo = sub.add_parser("mass-ordering", help="normal against inverted ordering with toys")
    toys(sub_mo, plug=False)
    for name in ("raster", "global-scan"):
        q = sub.add_parser(name, help=f"two-flavour {name}")
        toys(q, 0.9)
        q.add_argument("--dm2-range", type=float, nargs=2, metavar=("LO", "HI"), help="dm2 range (log-spaced grid)")
        q.add_argument("--dm2-points", type=int, default=11, help="dm2 grid values (default 11)")
        q.add_argument("--dm2-values", help="comma-separated dm2 values (instead of --dm2-range)")
        q.add_argument("--mixing-range", type=float, nargs=2, default=[0.0, 1.0], metavar=("LO", "HI"),
                       help="sin2_2theta range (default 0 1)")
        q.add_argument("--mixing-points", type=int, default=21, help="sin2_2theta grid values (default 21)")
    pc = sub.add_parser("pull-covariance", help="chi2 by the pull and the covariance methods")
    pc.add_argument("--input", required=True, help="JSON: observed, prediction, stat_sigma or stat_covariance, shifts")
    applicability.add_argument(pc)
    return p


def _check_cl(cl) -> None:
    if not 0.0 < cl < 1.0:
        raise OscError("--cl must lie in (0, 1)")


def run(args) -> tuple[dict, list]:
    options = applicability.read_options(args.applicability, OscError)
    try:
        doc = json.loads(Path(args.input).read_text(encoding="utf-8"))
    except OSError as exc:
        raise OscError(f"cannot read the input file: {exc}") from None
    except ValueError as exc:
        raise OscError(f"the input file is not JSON: {exc}") from None
    if args.command == "pull-covariance":
        return pull_covariance(doc, options)
    _check_cl(args.cl)
    if args.toys and not 1 <= args.toys <= iv.MAX_TOYS:
        raise OscError(f"--toys must lie in [1, {iv.MAX_TOYS}]")
    exp = parse_experiment(doc)
    if args.command in ("interval", "raster", "global-scan") and getattr(args, "theta_gen", None) is not None:
        pois = [r["name"] for r in exp.rows if r["role"] == "poi"]
        scanned = ((args.poi,) if args.poi else tuple(pois)) if args.command == "interval" else ("sin2_2theta", "dm2")
        _parse_theta_gen(exp, args, scanned)
    try:
        return {"interval": interval, "mass-ordering": mass_ordering, "raster": raster,
                "global-scan": global_scan}[args.command](exp, args, options)
    except ms.ModelSpecError as exc:
        raise OscError(str(exc)) from None


def _finish(result: dict, parts: list) -> dict:
    base = result.get("status", "ok")
    ledger, warnings = [], list(result.get("warnings") or [])
    status, reasons = base, list(result.get("incomplete_reasons") or [])
    for part in parts:
        if isinstance(part, iv.Run):
            done = iv.finish(part, {"status": "ok"})
            ledger += [i for i in done["assumption_ledger"] if i not in ledger]
            warnings += [w for w in done.get("warnings", []) if w not in warnings]
            st = done["status"]
            reasons += [r for r in done.get("incomplete_reasons", []) if r not in reasons]
        else:
            done = part.finish({"status": "ok"})
            ledger += done["assumption_ledger"]
            warnings += [w for w in done.get("warnings", []) if w not in warnings]
            st = part.status("ok")
            reasons += [r for r in done.get("incomplete_reasons", []) if r not in reasons]
        rank = {"ok": 0, "incomplete": 1, "failed": 2, "refused": 3}
        if rank.get(st, 0) > rank.get(status, 0):
            status = st
    result["assumption_ledger"] = ledger
    result["status"] = status
    if warnings:
        result["warnings"] = warnings
    if status == "incomplete" and reasons:
        result["incomplete_reasons"] = reasons
    else:
        result.pop("incomplete_reasons", None)
    return result


def _jsonable(x):
    if isinstance(x, float) and not math.isfinite(x):
        return None
    return str(x)


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        result, parts = run(args)
        result = _finish(result, parts)
    except applicability.DeclarationMissing as exc:
        print(json.dumps({"label": LABEL, "status": "incomplete", "error": str(exc)}, indent=1))
        return 3
    except OscIncomplete as exc:
        print(json.dumps({"label": LABEL, "status": "incomplete", "error": str(exc)}, indent=1))
        return 3
    except (OscError, iv.IntervalsError, applicability.ApplicabilityError) as exc:
        if isinstance(exc, iv.FitFailed):
            print(json.dumps({"label": LABEL, "status": "failed", "error": str(exc)}, indent=1))
            return 1
        print(json.dumps({"label": LABEL, "status": "rejected", "error": str(exc)}, indent=1))
        return 2
    except OscFailed as exc:
        print(json.dumps({"label": LABEL, "status": "failed", "error": str(exc)}, indent=1))
        return 1
    print(json.dumps({**_clean(result), "trace": trace.provenance()}, indent=1, default=_jsonable))
    return {"ok": 0, "failed": 1, "refused": 1, "incomplete": 3}.get(result["status"], 1)


def _clean(x):
    if isinstance(x, float):
        return x if math.isfinite(x) else None
    if isinstance(x, dict):
        return {k: _clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_clean(v) for v in x]
    return x


if __name__ == "__main__":
    sys.exit(main())
