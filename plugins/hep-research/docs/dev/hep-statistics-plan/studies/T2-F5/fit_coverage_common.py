"""Shared code of the T2-F5 fit-coverage studies covfit_coverage and tail_coverage (task spec Part B section 7.1
item 2, the coverage part of the four-part set, for two Step 0 default tools of R4: covariance_fit.py fit and
tail_extrapolation.py; T2 follow-up plan, section T2-F5). Development record (source repository only); not a
command-line tool (see the two study scripts).

Each tool runs end to end through its command line (main(argv) in process, the JSON it prints parsed as a user reads
it). Toy j of configuration k draws its data with random.Random(toy_ensemble.toy_seed(seed + k, j)). The verdict is
the CMB-2 pattern: every preregistered test's coverage point estimate is at least C - delta, delta =
min(0.03, 0.3 (1 - C)), with at least the preregistered number of toys in its denominator and a binomial error of
at most 0.01.
"""
import os

for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ[_v] = "1"

import contextlib  # noqa: E402
import importlib.util  # noqa: E402
import io  # noqa: E402
import json  # noqa: E402
import math  # noqa: E402
import sys  # noqa: E402
from pathlib import Path  # noqa: E402
from statistics import NormalDist  # noqa: E402

sys.dont_write_bytecode = True
PLUGIN = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(PLUGIN))
SCRIPTS = PLUGIN / "skills" / "hep-statistics" / "scripts"

EXIT_OUTCOMES = {0: "ok", 1: "failed", 2: "rejected", 3: "incomplete"}


def delta(cl: float) -> float:
    return min(0.03, 0.3 * (1.0 - cl))


def toy_count(m: int, cl: float, alpha: float = 0.05) -> int:
    """CMB-2 pattern (Part B section 7.1 item 2): N >= z^2_{1-alpha/m} C (1 - C) / delta^2 and binomial error <= 0.01."""
    z = NormalDist().inv_cdf(1.0 - alpha / m)
    return max(math.ceil(z * z * cl * (1 - cl) / delta(cl) ** 2), math.ceil(cl * (1 - cl) / 0.01 ** 2))


def load_tool(name: str):
    """The skill script `name`.py as a module (scripts are not a package)."""
    spec = importlib.util.spec_from_file_location(f"t2f5_{name}", SCRIPTS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def run_tool(tool, argv: list) -> tuple:
    """tool.main(argv) in process: (exit code, the JSON it printed, or None)."""
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
        try:
            code = tool.main([str(a) for a in argv])
        except SystemExit as exc:   # argparse refusals
            code = exc.code if isinstance(exc.code, int) else 2
    text = buf.getvalue().strip()
    try:
        return code, json.loads(text) if text else None
    except ValueError:
        return code, None


def outcome(code) -> str:
    return EXIT_OUTCOMES.get(code, "rejected")


def judge(prereg: dict, rows_in: list) -> dict:
    """rows_in: [{test, cl, covered, denominator, required, ...}]; the CMB-2 verdict over them. The binomial-error
    clause is the design one, sqrt(C (1 - C) / N) <= 0.01 at the nominal C (the clause the toy count is derived
    from); the observed binomial error is reported."""
    rows, ok, complete = [], True, True
    for r in rows_in:
        n, k, cl = r["denominator"], r["covered"], r["cl"]
        c_hat = k / n if n else float("nan")
        err = math.sqrt(max(c_hat * (1.0 - c_hat), 0.0) / n) if n else float("nan")
        design_err = math.sqrt(cl * (1.0 - cl) / n) if n else float("nan")
        enough = n >= r["required"] and design_err <= 0.01
        complete &= bool(r.get("complete", True)) and enough
        passed = enough and c_hat >= cl - delta(cl)
        ok &= passed
        rows.append({**r, "coverage": c_hat, "binomial_error": err, "design_binomial_error": design_err,
                     "threshold": cl - delta(cl), "pass": passed})
    return {"study": prereg["study"], "m": prereg["m"], "rows": rows,
            "verdict": "inconclusive" if not complete else ("pass" if ok else "fail")}


def main_for(run, verdict) -> "callable":
    def main(argv=None) -> int:
        import argparse
        ap = argparse.ArgumentParser(description="T2-F5 fit coverage study")
        sub = ap.add_subparsers(dest="cmd", required=True)
        r = sub.add_parser("run")
        r.add_argument("--prereg", required=True)
        r.add_argument("--start", type=int, required=True)
        r.add_argument("--stop", type=int, required=True)
        r.add_argument("--out", required=True)
        v = sub.add_parser("verdict")
        v.add_argument("--prereg", required=True)
        v.add_argument("--merged", required=True)
        args = ap.parse_args(argv)
        prereg = json.loads(Path(args.prereg).read_text(encoding="utf-8"))
        if args.cmd == "run":
            if not 0 <= args.start < args.stop <= prereg["items"]:
                print(f"range [{args.start}, {args.stop}) outside the {prereg['items']} items", file=sys.stderr)
                return 2
            Path(args.out).write_text(json.dumps(run(prereg, args.start, args.stop), indent=1) + "\n",
                                      encoding="utf-8")
            return 0
        merged = json.loads(Path(args.merged).read_text(encoding="utf-8"))
        res = verdict(prereg, merged["merged"] if isinstance(merged.get("merged"), dict) else merged)
        print(json.dumps(res, indent=1))
        return 0 if res["verdict"] == "pass" else 1
    return main
