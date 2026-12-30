"""FUP6-DOM8 coverage study of the grid rule of `resonance_search.py interference-interval`: a coupling g that is
excluded only at the nominal nuisances is tested with toys at the conditional best fit. Development record (source
repository only), not a command-line tool of the plugin. Preregistration: grid_rule_coverage.prereg.json.

Two kinds of item, in one index range:
  point  i < K N: truth k = i % K, data set j = i // K. The rule is applied to the single grid value g_true, with the
         functions of the tool in the order of interference_interval (point_result), for fc and cls. Toys of a grid
         value do not depend on the other values, so this is the decision a whole run takes at g_true.
  grid   K N <= i < K N + K G: a run of the command line, fc and cls, on a grid that holds g_true, compared with
         point_result on the same input and seed: g_true lies in the printed allowed set exactly when it is accepted.

Data. True yields: background b F_b(theta_true), signal part (g^2 S + g I) F_s(theta_true), F the code-4 response.
  fixed        the auxiliary value is 0 in every data set, only the counts vary; the input is the nominal model.
               The pull of the truth is theta_true. Coverage claimed: at this theta_true, given that auxiliary value.
  fluctuating  counts and an auxiliary measurement vary. The pull of the truth is standard normal at every truth;
               theta_true only sets the true yields (theta_true = +1, width 0.1: a true background 10% above b). The
               input format has the auxiliary value 0, so the nominal yields of a data set are the true ones divided by
               F(pull), and the model of the input gives the true yields exactly at that pull. Re-centring the response
               at the auxiliary value with the same relative width is a choice of this study: the code-4 response is
               not exactly shift-invariant. Coverage claimed: over counts and auxiliary value, at these true yields.

run writes one JSON line per item to --out, after a header that names the preregistration and the checksums, and
flushes it to disk. The same command again continues after the last whole line; a line cut by a kill is dropped. No
times or host names are in the lines, so they do not depend on the split into tasks (`--times F` writes times apart).
An unexpected exception in the work of one item is a row with the answer "error", which never covers and fails the
fit or grid check of that item. A fault of the node (OSError, MemoryError: full disk, no memory) writes no row and stops
the task, which can be started again; a failed check of the preregistration, the files or the versions stops it too.
"covered" means that g_true is in the allowed set, not that a whole run ends with status ok.
verdict needs every item exactly once, from files with one header, else it is inconclusive (or fails, if a failure is
proven already). Everything that gives no answer at g_true counts as not covering.
Run: grid_rule_coverage.py derive|run|verdict --prereg P [--start A --stop B --out F [--times F] | --results F ...]
"""
import argparse
import contextlib
import hashlib
import importlib.util
import io
import json
import math
import os
import sys
import tempfile
import time
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("fup5_dom8_boundary_limits_base",
                                               HERE.parent / "FUP5-DOM8" / "boundary_limits.py")
F5 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(F5)            # the independent minimizer (no code of the tool); puts the plugin on sys.path
PLUGIN = F5.F4.PLUGIN
METHODS = ("fc", "cls")
NODE_FAULTS = (OSError, MemoryError)     # not a property of the tool: no row, the task can be started again
# answers of a method at g_true; only the first one covers
ANSWERS = ("covered", "rejected", "not-tested", "data-fit-failed", "toys-failed", "unresolved", "refused", "error")
CHECK_FAILS = ("check_worse", "check_t", "check_failed", "check_data_failed", "check_not_tested",
               "check_error")


def sha256(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def check_frozen(prereg: dict) -> None:
    if not str(prereg.get("status", "")).startswith("FROZEN"):
        sys.exit("the preregistration is not frozen, nothing was run")
    wanted = [(PLUGIN / p, h) for p, h in prereg["tool_sha256"].items()]
    wanted += [(HERE / p, h) for p, h in prereg["script_sha256"].items()]
    bad = [str(p) for p, h in wanted if not p.is_file() or sha256(p) != h]
    if bad:
        sys.exit("sha256 differs from the preregistration, nothing was run: " + ", ".join(bad))
    import numpy
    import scipy
    found = {"numpy": numpy.__version__, "scipy": scipy.__version__}
    if found != prereg["software"]:
        sys.exit(f"versions differ from the preregistration, nothing was run: {found}, not {prereg['software']}")


def _tool():
    return F5.F4._tool()


def point_items(prereg: dict) -> int:
    return len(prereg["truths"]) * prereg["data_sets_per_truth"]


def n_items(prereg: dict) -> int:
    return point_items(prereg) + len(prereg["truths"]) * prereg["grid_runs_per_truth"]


# -------------------------------------------------------------------------------------------------- truths and data
def yields(prereg: dict, truth: dict, pull: float = 0.0) -> dict:
    """The input whose nominal yields are the true ones divided by the response at a pull, without counts."""
    case = prereg["cases"][truth["case"]]
    name, w = truth["nuisance"], truth["width"]
    f = float(F5._response(truth["theta_true"], w) / F5._response(pull, w)) if w else 1.0
    fb, fs = (f, 1.0) if name == "background" else (1.0, f)
    return {"background": [x * fb for x in case["background"]], "signal": [x * fs for x in case["signal"]],
            "interference": [x * fs for x in case["interference"]], "g_range": list(case["g_range"]),
            "nuisances": [{"name": "k", "width": w, "applies_to": name}] if w else []}


def true_bound(prereg: dict, truth: dict) -> tuple:
    """(excluded g intervals at the true yields, sigma_g there)."""
    tool = _tool()
    doc = yields(prereg, truth)
    spec = tool.load_interference({**doc, "observed": [round(x) for x in doc["background"]]}, False)
    reg = tool._bind(spec, spec["points"][0], truth["ensemble"])[1]
    return tool._excluded(doc["background"], doc["signal"], doc["interference"], *doc["g_range"]), reg["sigma_g"]


def g_of_rule(prereg: dict, truth: dict) -> float:
    rule = truth["g_rule"]
    if rule["kind"] == "value":
        return rule["value"]
    excluded, sigma = true_bound(prereg, truth)
    lower, upper = excluded[0]
    return lower - rule["sigmas"] * sigma if rule["kind"] == "below-bound" else upper + rule["sigmas"] * sigma


def draw(prereg: dict, k: int, j: int) -> dict:
    """The input of data set j of truth k."""
    import numpy as np
    from core.stats.toy_ensemble import toy_seed
    truth = prereg["truths"][k]
    rng = np.random.default_rng(toy_seed(prereg["seed_data"] + k, j))
    true, g = yields(prereg, truth), truth["g_true"]
    nu = [b + g * g * s + g * i for b, s, i in zip(true["background"], true["signal"], true["interference"])]
    counts = [int(n) for n in rng.poisson(np.maximum(nu, 0.0))]
    # fixed: auxiliary value 0, so the pull is theta_true; fluctuating: standard normal whatever theta_true is
    pull = truth["theta_true"] if truth["data"] == "fixed" else -float(rng.normal())
    return {**yields(prereg, truth, pull), "observed": counts}


# ------------------------------------------------------------------------------------------------ the rule at one g
def point_result(tool, doc: dict, g: float, cl: float, ensemble: str, toys: int, seeds: dict, check=None) -> dict:
    """What interference_interval decides at the grid value g. check: a function (prob, glob) -> dict, called once."""
    from core.stats import intervals as iv
    spec = tool.load_interference(doc, False)
    model, _reg, prob = tool._bind(spec, spec["points"][0], ensemble)
    glob = prob.fit(None, None)
    near, far = tool._left_out(spec, [g])
    out: dict = {"excluded": int(bool(near or far)), "on_bound": 0, "tool_toys": 0, "pull": None,
                 **{f"{m}_accept": None for m in METHODS}}
    if not glob.ok:
        return {**out, **{m: "data-fit-failed" for m in METHODS}, **({"check_data_failed": 1} if check else {})}
    pulled = tool._pulled_points(prob, glob, ensemble, None, near, far)[0]
    if not (near or far):
        g = prob.bound.usable(g, prob.nll_fn(None))     # the tool moves a value on the bound to rounding inside it
    elif not pulled:
        return {**out, **{m: "not-tested" for m in METHODS}, **({"check_not_tested": 1} if check else {})}
    cond = prob.profile(None, g, glob)
    out["on_bound"] = int(bool(getattr(cond, "on_bound", False)))
    if len(cond.x) > 1:
        out["pull"] = round(float(cond.x[1]), 6)
    if check:
        out.update(check(prob, glob))
    held, bad = dict(pulled), []
    if spec["nuisances"]:
        # g = 0 is always on the grid, and the background-only toys of CLs are made there
        refused, bad = tool._refused_points(prob, glob, ensemble, [x for x in sorted({0.0, g}) if x not in pulled])
        held.update(refused)
    out["tool_toys"] = int(g in held)
    if bad:
        return {**out, **{m: "data-fit-failed" for m in METHODS}}
    if held:
        prob.model = tool._HeldModel(model, held)
    for m in METHODS:
        try:
            if m == "fc":
                res = iv.neyman_grid(prob, "feldman-cousins", cl, [g], toys, seeds[m], ensemble)
                accepted = bool(res["rows"][0]["accepted"])
                out["fc_k"] = res["rows"][0]["tests"]["two-sided"]["k"]
            else:
                res = iv.cls_scan(prob, tool._TwoSided(), cl, [g], toys, seeds[m], ensemble)
                row = res["rows"][0]
                accepted = None if row["cls"] is None else row["cls"] >= 1.0 - cl
                out["cls_k_b"] = row["k_b"]
        except iv.FitFailed:
            out[m] = "data-fit-failed"
        except iv.IntervalsError:
            out[m] = "refused"
        except NODE_FAULTS:
            raise
        except Exception as exc:  # noqa: BLE001  (counted as a run without a result, never hidden)
            out[m] = "error"
            out[f"{m}_error"] = error_text(exc)
        else:
            # the accept decision as the tool prints it; the answer is stricter (a failed toy does not cover)
            out[f"{m}_accept"] = None if accepted is None else bool(accepted)
            out[m] = ("toys-failed" if res["failed_toys"] else "unresolved" if accepted is None
                      else "covered" if accepted else "rejected")
    return out


def point_item(prereg: dict, k: int, j: int) -> dict:
    from core.stats.toy_ensemble import toy_seed
    truth, doc = prereg["truths"][k], draw(prereg, k, j)

    def compare(prob, glob):
        return F5.independent_check(prereg, doc, prob, glob, truth["g_true"])
    return point_result(_tool(), doc, truth["g_true"], truth["cl"], truth["ensemble"], prereg["toys"],
                        {m: toy_seed(prereg[f"seed_{m}"] + k, j) for m in METHODS},
                        compare if j < prereg["checked_data_sets"] else None)


# ------------------------------------------------------------------------------------------------ whole-grid runs
def grid_input(prereg: dict, k: int, j: int) -> tuple:
    """(input, g): data set j with the upper end of g_range moved, so that g_true is a value of the grid; g is that
    value with the rounding of the tool."""
    doc, truth = draw(prereg, k, j), prereg["truths"][k]
    lo, hi = doc["g_range"]
    steps = prereg["grid_points"] - 1
    n = next(n for n in range(steps, 0, -1) if lo + (truth["g_true"] - lo) * steps / n >= hi)
    hi = lo + (truth["g_true"] - lo) * steps / n
    return {**doc, "g_range": [lo, hi]}, min(hi, lo + (hi - lo) * n / steps)


def grid_item(prereg: dict, k: int, j: int) -> dict:
    """Data sets after those of the point items (j counts on), so that no draw is used twice."""
    from core.stats.toy_ensemble import toy_seed
    tool, truth = _tool(), prereg["truths"][k]
    j += prereg["data_sets_per_truth"]
    doc, g = grid_input(prereg, k, j)
    seeds = {m: toy_seed(prereg[f"seed_{m}"] + k, j) for m in METHODS}
    point = point_result(tool, doc, g, truth["cl"], truth["ensemble"], prereg["toys"], seeds)
    out = {"excluded": point["excluded"], "on_bound": point["on_bound"]}
    for m in METHODS:
        out.update({x: point[x] for x in (m, f"{m}_accept", f"{m}_error") if x in point})
        out[f"{m}_printed"], error = printed(tool, prereg, truth, doc, g, m, seeds[m])
        if error:
            out[f"{m}_printed_error"] = error
    return out


def printed(tool, prereg: dict, truth: dict, doc: dict, g: float, method: str, seed: int) -> tuple:
    """(contains, leaves-out or no-interval: g and the allowed set that a run of the command line prints; the text of
    an exception, which the tool must not raise, or None)."""
    buf = io.StringIO()
    with tempfile.TemporaryDirectory() as work:
        path = Path(work) / "in.json"
        path.write_text(json.dumps(doc), encoding="utf-8")
        try:
            with contextlib.redirect_stdout(buf):
                tool.main(["interference-interval", "--input", str(path), "--construction", method, "--cl",
                           str(truth["cl"]), "--points", str(prereg["grid_points"]), "--toys", str(prereg["toys"]),
                           "--seed", str(seed), "--ensemble", truth["ensemble"]])
            branches = json.loads(buf.getvalue()).get("allowed_branches")
        except NODE_FAULTS:
            raise
        except Exception as exc:  # noqa: BLE001  (a failed grid check, never hidden)
            return "no-interval", error_text(exc)
    if branches is None:
        return "no-interval", None
    return "contains" if any(a <= g <= c for a, c in branches) else "leaves-out", None


def grid_agrees(row: dict, m: str) -> bool:
    """The printed set holds g_true exactly when the point decision accepts it. An exception on either side is a
    disagreement."""
    if row[m] == "error" or f"{m}_printed_error" in row:
        return False
    return (row[f"{m}_accept"] is True) == (row[f"{m}_printed"] == "contains")


# -------------------------------------------------------------------------------------------------- run and restart
def error_text(exc: Exception) -> str:
    return f"{type(exc).__name__}: {exc}"[:200]


def item(prereg: dict, i: int) -> dict:
    first = point_items(prereg)
    kind, work = ("point", point_item) if i < first else ("grid", grid_item)
    j, k = divmod(i if kind == "point" else i - first, len(prereg["truths"]))
    row = {"i": i, "truth": prereg["truths"][k]["name"], "kind": kind}
    try:
        return {**row, **work(prereg, k, j)}
    except NODE_FAULTS:
        raise
    except Exception as exc:  # noqa: BLE001  (the item must not stop its task for good; it counts against the study)
        row.update(excluded=0, on_bound=0, error=error_text(exc))
        for m in METHODS:
            row.update({m: "error", f"{m}_accept": None})
            if kind == "grid":
                row[f"{m}_printed"] = "no-interval"
        if kind == "point":
            row.update(tool_toys=0, pull=None)
            if j < prereg["checked_data_sets"]:
                row["check_error"] = 1
        return row


def header(prereg: dict) -> dict:
    """The versions are those of the preregistration; check_frozen compares them with the installed ones."""
    text = json.dumps(prereg, sort_keys=True).encode()
    return {"study": prereg["study"], "prereg_sha256": hashlib.sha256(text).hexdigest(), **prereg["software"]}


def read_lines(path: Path) -> tuple:
    """(whole JSON lines, bytes they take): what a killed run left after its last whole line is not counted."""
    rows, size = [], 0
    for raw in path.read_bytes().splitlines(keepends=True):
        try:
            if not raw.endswith(b"\n"):
                break
            rows.append(json.loads(raw))
        except ValueError:
            break
        size += len(raw)
    return rows, size


def run(prereg: dict, start: int, stop: int, out, times=None) -> int:
    """Items [start, stop) that --out does not hold yet; the number of items done now."""
    import fcntl
    check_frozen(prereg)
    _tool()                                 # a tool that does not load stops the run, it is no result
    if not 0 <= start < stop <= n_items(prereg):
        sys.exit(f"items [{start}, {stop}) outside [0, {n_items(prereg)})")
    out = Path(out)
    head = {**header(prereg), "start": start, "stop": stop}
    with open(out, "ab") as fh:
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            sys.exit(f"{out} is in use by another run, nothing was run")
        rows, size = read_lines(out)
        if rows and rows[0] != head:
            sys.exit(f"{out} belongs to another preregistration or range, nothing was run")
        if [r.get("i") for r in rows[1:]] != list(range(start, start + len(rows[1:]))):
            sys.exit(f"{out} does not hold the first items of the range in order, nothing was run")
        fh.truncate(size)

        def put(row):
            fh.write((json.dumps(row, sort_keys=True) + "\n").encode())
            fh.flush()
            os.fsync(fh.fileno())
        if not rows:
            put(head)
        first = start + len(rows[1:])
        for i in range(first, stop):
            t0 = time.monotonic()
            put(item(prereg, i))
            if times:
                with open(times, "a", encoding="utf-8") as tf:
                    tf.write(f"{i} {time.monotonic() - t0:.2f}\n")
    return stop - first


# --------------------------------------------------------------------------------------------- criteria and verdict
def least_covered(n: int, cl: float, alpha: float) -> int:
    """The largest c with P(X < c) <= alpha for X ~ Binomial(n, cl)."""
    from scipy.stats import binom
    c = int(binom.ppf(alpha, n, cl))
    while binom.cdf(c, n, cl) <= alpha:
        c += 1
    return c


def derive(prereg: dict) -> dict:
    """Every number of the criteria from the design: least covered data sets, sizes and power."""
    from scipy.stats import binom
    n, truths = prereg["data_sets_per_truth"], prereg["truths"]
    a_truth = prereg["alpha_per_truth_family"] / (len(METHODS) * len(truths))
    a_all = prereg["alpha_overall_family"] / len(METHODS)
    out: dict = {"alpha_per_truth_result": a_truth, "alpha_per_overall_result": a_all, "per_truth": {}}
    for cl in sorted({t["cl"] for t in truths}):
        c = least_covered(n, cl, a_truth)
        lower = [round(cl - x, 4) for x in ((0.01, 0.015, 0.02) if cl < 0.98 else (0.005, 0.01, 0.02))]
        out["per_truth"][str(cl)] = {"least_covered": c, "of": n, "error_rate": round(float(binom.cdf(c - 1, n, cl)), 8),
                                     "power": {str(x): round(float(binom.cdf(c - 1, n, x)), 4) for x in lower}}
    x0, out["overall"] = prereg["overall_cl"], {}
    for m in METHODS:
        names = prereg["overall_truths"][m]
        if {t["cl"] for t in truths if t["name"] in names} != {x0} or len(set(names)) != len(names):
            sys.exit(f"overall_truths of {m} must be different truths at CL {x0}")
        total = n * len(names)
        c = least_covered(total, x0, a_all)
        out["overall"][m] = {"truths": len(names), "least_covered": c, "of": total,
                             "error_rate": round(float(binom.cdf(c - 1, total, x0)), 8),
                             "power": {str(x): round(float(binom.cdf(c - 1, total, x)), 4)
                                       for x in (0.947, 0.945, 0.94, 0.93)}}
    out["family_error_rate_at_most"] = round(
        len(METHODS) * sum(out["per_truth"][str(t["cl"])]["error_rate"] for t in truths)
        + sum(v["error_rate"] for v in out["overall"].values()), 8)
    return out


def verdict(prereg: dict, files: list, damaged: int = 0) -> dict:
    """files: lists of lines, header first, as read from the files of `run`; damaged: how many of them hold bytes that
    are no whole lines. Two writers of one file, should the lock of `run` fail, leave repeated items, a second header or
    a damaged line: no pass."""
    head, seen, twice, foreign = header(prereg), {}, [], 0
    for rows in files:
        if not rows or {k: rows[0].get(k) for k in head} != head:
            foreign += 1
            continue
        for r in rows[1:]:
            if "i" not in r:
                foreign += 1
                continue
            (twice.append(r["i"]) if r["i"] in seen else seen.__setitem__(r["i"], r))
    limits, n = derive(prereg), prereg["data_sets_per_truth"]
    out: dict = {"truths": {}, "overall": {}, "failures": [], "missing_items": n_items(prereg) - len(seen),
                 "repeated_items": len(twice), "foreign_files": foreign,
                 "damaged_files": damaged, "error_items": sorted(i for i, r in seen.items() if "error" in r)}
    covered, done = dict.fromkeys(METHODS, 0), dict.fromkeys(METHODS, 0)
    for t in prereg["truths"]:
        rows = [r for r in seen.values() if r["truth"] == t["name"]]
        points, grids = ([r for r in rows if r["kind"] == x] for x in ("point", "grid"))
        need = limits["per_truth"][str(t["cl"])]["least_covered"]
        res: dict = {"data_sets": len(points), "least_covered": need, "excluded": sum(r["excluded"] for r in points),
                     "on_bound": sum(r["on_bound"] for r in points), "tool_toys": sum(r["tool_toys"] for r in points),
                     "checked": sum(r.get("checked", 0) for r in points),
                     **{c: sum(r.get(c, 0) for r in points) for c in CHECK_FAILS}}
        for m in METHODS:
            res[m] = {a: sum(r[m] == a for r in points) for a in ANSWERS}
            if t["name"] in prereg["overall_truths"][m]:
                covered[m] += res[m]["covered"]
                done[m] += len(points)
            # proven as soon as too many are not covered, whatever the missing data sets would give
            if len(points) - res[m]["covered"] > n - need:
                out["failures"].append(f"coverage {t['name']} {m}: {res[m]['covered']} of {len(points)}, needs {need} of {n}")
            wrong = [r["i"] for r in grids if not grid_agrees(r, m)]
            res[m]["grid_runs"] = len(grids)
            res[m]["grid_no_interval"] = sum(r[f"{m}_printed"] == "no-interval" for r in grids)
            res[m]["grid_disagree"] = wrong
            if wrong:
                out["failures"].append(f"grid {t['name']} {m}: items {wrong}")
        for c in CHECK_FAILS:
            if res[c]:
                out["failures"].append(f"fit check {t['name']} {c}: {res[c]}")
        out["truths"][t["name"]] = res
    for m, whole in limits["overall"].items():
        out["overall"][m] = {"covered": covered[m], "of": done[m], "least_covered": whole["least_covered"]}
        if done[m] - covered[m] > whole["of"] - whole["least_covered"]:
            out["failures"].append(f"overall {m}: {covered[m]} of {done[m]}, needs {whole['least_covered']}")
    clean = not (out["missing_items"] or twice or foreign or damaged)
    out["verdict"] = "FAIL" if out["failures"] else "PASS" if clean else "INCONCLUSIVE"
    return out


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="FUP6-DOM8 coverage study of the grid rule")
    p.add_argument("mode", choices=("derive", "run", "verdict"))
    p.add_argument("--prereg", required=True)
    p.add_argument("--start", type=int)
    p.add_argument("--stop", type=int)
    p.add_argument("--out")
    p.add_argument("--times")
    p.add_argument("--results", nargs="+")
    a = p.parse_args(argv)
    prereg = json.loads(Path(a.prereg).read_text(encoding="utf-8"))
    if a.mode == "derive":
        print(json.dumps({"g_true": {t["name"]: g_of_rule(prereg, t) for t in prereg["truths"]},
                          "items": n_items(prereg), "criteria": derive(prereg)}, indent=1))
        return 0
    if a.mode == "run":
        if a.start is None or a.stop is None or not a.out:
            p.error("run needs --start, --stop and --out")
        print(f"{run(prereg, a.start, a.stop, a.out, a.times)} items done")
        return 0
    if not a.results:
        p.error("verdict needs --results")
    check_frozen(prereg)
    read = [read_lines(Path(f)) for f in a.results]
    res = verdict(prereg, [rows for rows, _ in read],
                  sum(size != Path(f).stat().st_size for f, (_, size) in zip(a.results, read)))
    print(json.dumps(res, indent=1))
    return 0 if res["verdict"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
