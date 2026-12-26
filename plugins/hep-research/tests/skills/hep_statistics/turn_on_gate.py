"""Helpers of the turn-on gate C3 (docs/dev/trigger-selection/registrations.md): the registered designs, the per-toy
distances between `efficiency.py turn-on` with its opt-in options and the independent reference of T0, and planted
wrong implementations. All inputs SYNTHETIC. No tests here: test_efficiency_turn_on*.py use it."""
import importlib.util
import math
import sys
import types
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
SCRIPT = PLUGIN / "skills" / "hep-statistics" / "scripts" / "efficiency.py"
EVIDENCE = PLUGIN / "docs" / "dev" / "trigger-selection" / "evidence"
TOLERANCE = 1e-3  # registered: in standard errors of the threshold (design D: also of the falling edge's parameters)
C_REF, COVERAGE_HALF_WIDTH = 0.6718, 0.0423  # registered band 0.629 to 0.714, 2000 toys
C_OUT_LIMIT = 0.469                          # registered lower limit of the combined interval's coverage, 2000 toys
PULL_LIMIT = 0.11                            # registered limit of the falling-edge mean pull, 2000 toys
# New gate seeds (the registration fixes only 6101 to 6104 and says "disjoint from the reference's")
SEEDS = {"coverage": 7301, "out-of-family": 7302, "edge-width": 7303, "edge-pull": 7304}
EXACT = {"A": ("REGISTERED", "erf", 6101), "B": ("UNREACHED", "erf", 6102), "C": ("GOMPERTZ", "gompertz", 6103),
         "D": (None, None, 6104)}


def evidence():
    """(reference, study) modules of T0, or None when the development records are not in this copy."""
    if not (EVIDENCE / "turn_on_profile_reference.py").is_file():
        return None
    if str(EVIDENCE) not in sys.path:
        sys.path.insert(0, str(EVIDENCE))
    import turn_on_coverage_study
    import turn_on_profile_reference
    return turn_on_profile_reference, turn_on_coverage_study


def tool(edits=()):
    """efficiency.py as a module; edits: (original, planted) texts for a copy, each original exactly once."""
    if str(PLUGIN) not in sys.path:
        sys.path.insert(0, str(PLUGIN))
    if not edits:
        spec = importlib.util.spec_from_file_location("efficiency_turn_on_tool", SCRIPT)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    text = SCRIPT.read_text(encoding="utf-8")
    for original, planted in edits:
        if text.count(original) != 1:
            raise AssertionError(f"planted text found {text.count(original)} times: {original}")
        text = text.replace(original, planted)
    mod = types.ModuleType("efficiency_turn_on_mutant")
    mod.__file__ = str(SCRIPT)
    exec(compile(text, "planted efficiency.py", "exec"), mod.__dict__)
    return mod


def toys(name, count=200):
    """The first `count` of the 200 registered toys of a design: x, passed."""
    _, study = evidence()
    design, shape, seed = EXACT[name]
    if name == "D":
        x, passed = study.generate_falling(200, seed)
    else:
        x, passed, _ = study.generate(getattr(study, design), shape, study.EVENTS, 200, seed)
    return x, passed[:count]


def fit(module, name, x, passed):
    """The tool on one toy with the options of the gate."""
    return module.turn_on_extended(x, passed, [500] * len(x), free=True, falling=name == "D", declared_range=(0.0, 60.0),
                                   spread=name != "D")


def reference(name, x, passed):
    import numpy as np
    ref, _ = evidence()
    trials, out = 500.0, {}
    if name == "D":
        best = ref.fit_with_falling_edge(x, passed, trials, x_min=0.0, x_max=60.0)
        out.update({q: best[q] for q in ("mu_high", "sigma_high", "mu_high_error", "sigma_high_error")})
        out["failures"] = int(np.count_nonzero(~best["converged"]))
    else:
        out["spread"], fits = ref.shape_spread(x, passed, trials, 60.0)
        best = fits["erf"]
        out["failures"] = sum(int(np.count_nonzero(~f["converged"])) for f in fits.values())
    interval = ref.profile_interval(x, passed, trials, best)
    out["failures"] += int(interval["failed"].sum())
    out.update(threshold=best["threshold"], low=interval["low"], high=interval["high"], error=best["hessian_error"])
    return out


def distances(module, name, count=200):
    """(largest distance per clause in standard errors, failures of the tool, failures of the reference, toys that
    fail any clause). A missing number is an infinite distance."""
    x, passed = toys(name, count)
    ref = reference(name, x, passed)
    worst, failures, bad = {}, 0, 0
    for i in range(len(passed)):
        out = fit(module, name, x, passed[i])
        failures += out["failures"]["fits"] + out["failures"]["interval_roots"]
        th, err = out.get("threshold") or {}, ref["error"][i]
        lo, hi = th.get("interval") or (math.nan, math.nan)
        found = {"threshold": (th.get("value", math.nan) - ref["threshold"][i]) / err,
                 "endpoints": max(abs(lo - ref["low"][i]), abs(hi - ref["high"][i])) / err}
        if name == "D":
            pars = out["parameters"] or {}
            for q in ("mu_high", "sigma_high"):
                found[q] = (pars.get(q, {}).get("value", math.nan) - ref[q][i]) / ref[q + "_error"][i]
        else:
            syst, t, spread = out.get("shape_systematic") or {}, ref["threshold"][i], ref["spread"][i]
            a, b = syst.get("combined_interval") or (math.nan, math.nan)
            found["spread"] = ((math.nan if syst.get("spread") is None else syst["spread"]) - spread) / err
            found["combined"] = max(abs(a - (t - math.hypot(t - ref["low"][i], spread))),
                                    abs(b - (t + math.hypot(ref["high"][i] - t, spread)))) / err
        found = {q: (math.inf if math.isnan(v) else abs(v)) for q, v in found.items()}
        bad += any(v > TOLERANCE for v in found.values())
        worst = {q: max(v, worst.get(q, 0.0)) for q, v in found.items()}
    return worst, failures, ref["failures"], bad


_CURVE = "    value, _, grad = _log_curve(shape, theta[1:], x)\n    raw = theta[0] * np.exp(value)\n"
_DP = "raw[:, None] * np.stack([np.full_like(x, 1 / theta[0]), *grad], axis=1)"
_PROFILE = """                try:
                    found = _solve_turn_on(shape, x, k, n, start, fit["free"], (at, *bounds))
                except (np.linalg.LinAlgError, ArithmeticError, ValueError):  # not finite on the way: only this start fails
                    found = None
"""
_SPREAD = "max(abs(q - t) for q in others.values())"
_ENDS = "[t - math.hypot(t - ends[0], size), t + math.hypot(ends[1] - t, size)]"
_PEAK = "    if len(v) == 2 or slope(high) >= 0:\n        return high\n"
_LEVEL = "    level, _, at_top = _log_curve(shape, v, top)\n"
_ROOT = "math.sqrt(max(rise, 0.0)) - z)\n"
# The registered wrong implementations: name -> (planted edits, {design: the clause that must fail there})
WRONG = {
    "inverse-Fisher interval": (
        [("            ends.append(float(_profile_endpoint(shape, x, k, n, fit, t, error, z, bounds, side)))",
          "            ends.append(t + side * z * error)")], dict.fromkeys("ABCD", "endpoints")),
    "asymptote A as plateau value (rising curve)": ([(_PEAK, _PEAK.replace("return high", "return high + 1e6"))], {"B": "threshold"}),
    "asymptote A as plateau value (falling edge)": ([(_LEVEL, _LEVEL + "    level = 0.0\n")], {"D": "threshold"}),
    "value at the upper end as plateau": ([(_PEAK, "    return high\n")], {"D": "threshold"}),
    "value at the last bin centre as plateau": (
        [("    x, k, n = (np.asarray(q, float) for q in (xs, ks, ns))\n",
          "    x, k, n = (np.asarray(q, float) for q in (xs, ks, ns))\n    high = float(x[-1])\n")], {"B": "threshold"}),
    "crossing on the falling side": ([("    t, error = crossing(-1)\n", "    t, error = crossing(+1)\n")], {"D": "threshold"}),
    "falling edge left out of the fit": (
        [("    x, k, n = (np.asarray(q, float) for q in (xs, ks, ns))\n",
          "    x, k, n = (np.asarray(q, float) for q in (xs, ks, ns))\n    falling = False\n")], {"D": "threshold"}),
    "Delta(2 NLL) = 2": ([(_ROOT, _ROOT.replace("- z", "- z * math.sqrt(2)"))], dict.fromkeys("ABC", "endpoints")),
    "Delta(2 NLL) = 0.5": ([(_ROOT, _ROOT.replace("- z", "- z * math.sqrt(0.5)"))], dict.fromkeys("ABC", "endpoints")),
    "other parameters fixed at the best fit": (
        [(_PROFILE, '                th = np.array(fit["theta"])\n'
                    '                th[1] = _location(shape, list(th[1:]), at, *bounds)[0]\n'
                    '                found = {"theta": th, "converged": True, "deviance": '
                    'float(np.sum(_likelihood(shape, x, k, n, th)[2] ** 2))}\n')], dict.fromkeys("ABC", "endpoints")),
    "chi-square fit instead of the binomial likelihood": (
        [("    return p, dp, root, weight, score\n",
          "    r = (k + 1) / (n + 2)\n    err = np.sqrt(r * (1 - r) / n)\n"
          "    return p, dp, (k / n - p) / err, 1 / err, (k / n - p) / err ** 2\n")], dict.fromkeys("ABC", "threshold")),
    "efficiency averaged over the bin": (
        [(_CURVE, "    parts = [(w, _log_curve(shape, theta[1:], x + d * (x[1] - x[0]))) for w, d in "
                  "((5 / 18, -0.5 * 0.6 ** 0.5), (8 / 18, 0.0), (5 / 18, 0.5 * 0.6 ** 0.5))]\n"
                  "    raw = theta[0] * sum(w * np.exp(c[0]) for w, c in parts)\n"
                  "    full = sum(w * theta[0] * np.exp(c[0])[:, None] * np.stack([np.full_like(x, 1 / theta[0]), *c[2]], "
                  "axis=1) for w, c in parts)\n"), (_DP, "full")], dict.fromkeys("ABC", "threshold")),
    "amplitude without its bound": (
        [("        lower[0], upper[0] = 0.0, 1.0\n", "        lower[0] = 0.0\n"),
         ('fit["theta"][0] > 0.999 or not fit["converged"]):', 'fit["theta"][0] > 1e9):')], {"B": "spread"}),
    "spread from the logistic fit only": ([(_SPREAD, 'abs(others["logistic"] - t)')], dict.fromkeys("ABC", "spread")),
    "half range as spread": (
        [(_SPREAD, "0.5 * (max(t, *others.values()) - min(t, *others.values()))")], dict.fromkeys("ABC", "spread")),
    "standard deviation as spread": ([(_SPREAD, "float(np.std([t, *others.values()], ddof=1))")], dict.fromkeys("ABC", "spread")),
    "spread added linearly": ([(_ENDS, "[ends[0] - size, ends[1] + size]")], dict.fromkeys("ABC", "combined")),
    "spread left out of the combined interval": ([(_ENDS, "list(ends)")], dict.fromkeys("ABC", "combined")),
    "biased edge position": (
        [('    out.update({"parameters": {nm', '    value[3:4] += 0.021  # 0.2 sigma_true\n    out.update({"parameters": {nm')],
        {"D": "mu_high"}),
}


def report(line):
    """The measured numbers of a gate, on stderr so that a passing run shows them, too."""
    print(line, file=sys.stderr, flush=True)
