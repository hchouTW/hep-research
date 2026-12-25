#!/usr/bin/env python3
"""Two estimates on the same data: Barlow's bounds on the error of their difference, or input for split_consistency.py.

Which check needs which tool, and what to do with the outcome:
<plugin root>/skills/hep-measurement/references/analysis-validation.md, "Independent analyses and consistency checks".

bounds   two methods on the same data, correlation unknown. With sigma_0 the Cramer-Rao bound of the estimated quantity
         (the smallest error an unbiased estimator can reach on these data),
           |sqrt(s1^2 - s0^2) - sqrt(s2^2 - s0^2)| <= sigma_Delta <= sqrt(s1^2 - s0^2) + sqrt(s2^2 - s0^2)
         (R. Barlow, hep-ex/0207026, Sec. 4.1). The bounds coincide when one method is efficient (s1 = s0). Per bin the
         output gives both bounds and |Delta| in units of each: at least `z_min`, at most `z_max` (null: no upper limit,
         because the lower bound is zero). No consistency input is written: the correlation is unknown.
         The errors are statistical errors only, and sigma_0 belongs to the same likelihood at the same parameter values
         as s1 and s2 (an expected sigma_0 next to observed errors is not that). Near s1 = s0 the bounds react strongly
         to sigma_0: repeat the run with sigma_0 varied within its own accuracy.
         Input: {"analyses": [{"id", "values", "sigmas"}, {"id", "values", "sigmas"}], "sigma_0": [...],
                 "sigma_0_source": text, "quantity": text}; the last two are optional. sigma_0 can come from
         hep-statistics' fisher_forecast.py at the fitted parameter values. Without sigma_0 the run is incomplete; a
         sigma_0 above an analysis's error is refused.
convert  the JSON output of cutflow_stats.py variation, or of poisson_bootstrap.py covariance (or correlate), into the
         two splits and the cross covariance that split_consistency.py reads. The covariance is the source's own: copied
         from the bootstrap; for a variation, which states sigma_diff, the cross term (V_a + V_b - sigma_diff^2)/2 that
         returns it. Only a bootstrap output can give more than one bin. --split ID NAME [NAME ...], given twice, says
         which measurements form each split, bin by bin; it may be left out when the source holds only two. A source
         that is incomplete, that switched method, or whose assumption ledger holds a failed precondition is refused,
         also when the user overrode the failure or loosened its threshold (poisson_bootstrap.py covariance reports
         weights-through-chain as failed until it is declared with --applicability; cutflow_stats.py variation reports
         the declaration mc_correction "fixed" as failed: use its own z then). A precondition the source did not
         check, or took from the user's declaration, is passed on as a warning. A joint covariance that is not positive definite is refused.

No verdict is given: split_consistency.py tests the difference, multiple_testing.py corrects for the number of checks.
Status: --status (default unvalidated) labels the inputs and is echoed as status_label. Standard library only.
Exit codes: 0 ok; 1 refused (the check of the input failed); 2 invalid input; 3 incomplete (sigma_0 or a nominal value
is missing).
Run: python3 <plugin root>/skills/hep-measurement/scripts/compare_analyses.py bounds --input methods.json
     python3 <plugin root>/skills/hep-measurement/scripts/compare_analyses.py convert --input covariance.json \\
         --split main main_bin1 main_bin2 --split check check_bin1 check_bin2 --out splits.json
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

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # the plugin root, also under python3 -I
from core.status import add_status_argument, exit_code  # noqa: E402

LABEL = "[General method]"
SIGMA_0_ROUNDING = 1e-9  # relative excess of sigma_0 over an error that is read as rounding, not as a violation
# ledger entries about the test over the variations, not preconditions of a pair's covariance
OUTCOME_CONDITIONS = {"shift-consistent-with-statistics", "systematic-listing", "trend-available"}
NESTED_ONLY = {"subset-error-larger"}  # not checked means that the source holds no nested pair
BOOTSTRAP_OPERATIONS = ("covariance", "correlate")


class InputError(ValueError):
    """The input cannot be read or used (exit 2)."""


class Refused(ValueError):
    """The input was read and its check failed (exit 1)."""


class Incomplete(ValueError):
    """A needed value is missing (exit 3)."""


class JsonArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        print(json.dumps({"status": "rejected", "error": message}, indent=1))
        self.print_usage(sys.stderr)
        self.exit(2, f"{self.prog}: error: {message}\n")


def _reject_constant(token):
    raise InputError(f"non-finite number {token} in the input")


def _number(x, name: str, positive: bool = False) -> float:
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        raise InputError(f"{name} must be a number")
    try:
        x = float(x)
    except OverflowError:
        x = math.inf
    if not math.isfinite(x) or (positive and x <= 0):
        raise InputError(f"{name} must be a finite number" + (" > 0" if positive else ""))
    return x


def _numbers(x, name: str, positive: bool = False) -> list[float]:
    if not isinstance(x, list) or not x:
        raise InputError(f"{name} must be a non-empty list of numbers")
    return [_number(v, f"{name}[{i}]", positive) for i, v in enumerate(x)]


def _excess(sigma: float, sigma_0: float) -> float:
    """sqrt(sigma^2 - sigma_0^2), without the loss of precision near sigma = sigma_0; 0 for a sigma_0 above sigma by
    rounding only (the caller refuses a larger one)."""
    return math.sqrt(max(sigma - sigma_0, 0.0)) * math.sqrt(sigma + sigma_0)


def barlow_bounds(sigma_1: float, sigma_2: float, sigma_0: float) -> tuple[float, float]:
    """(lower, upper) bound on the error of the difference of two unbiased estimates on the same data."""
    a, b = _excess(sigma_1, sigma_0), _excess(sigma_2, sigma_0)
    return abs(a - b), a + b


def run_bounds(doc: dict) -> dict:
    extra = set(doc) - {"analyses", "sigma_0", "sigma_0_source", "quantity"}
    if extra:
        raise InputError(f"unknown fields {sorted(extra)}")
    analyses = doc.get("analyses")
    if not isinstance(analyses, list) or len(analyses) != 2 or not all(isinstance(a, dict) for a in analyses):
        raise InputError("analyses must be a list of exactly two objects {id, values, sigmas}")
    ids, values, sigmas = [], [], []
    for a in analyses:
        if set(a) != {"id", "values", "sigmas"} or not isinstance(a["id"], str) or not a["id"].strip():
            raise InputError("each analysis is exactly {id, values, sigmas} with a non-empty text id")
        ids.append(a["id"])
        values.append(_numbers(a["values"], f"values of {a['id']}"))
        sigmas.append(_numbers(a["sigmas"], f"sigmas of {a['id']}", positive=True))
    if ids[0] == ids[1]:
        raise InputError(f"both analyses have the id {ids[0]!r}")
    n = len(values[0])
    if {len(x) for x in values + sigmas} != {n}:
        raise InputError("values and sigmas of both analyses need the same number of bins")
    if doc.get("sigma_0") is None:
        raise Incomplete("sigma_0 is missing: the bounds need the Cramer-Rao bound of the estimated quantity (for "
                         "example from hep-statistics' fisher_forecast.py); it is not assumed")
    sigma_0 = _numbers(doc["sigma_0"], "sigma_0", positive=True)
    if len(sigma_0) != n:
        raise InputError(f"sigma_0 has {len(sigma_0)} bins, the analyses have {n}")
    bins, warnings = [], []
    for i in range(n):
        s1, s2, s0 = sigmas[0][i], sigmas[1][i], sigma_0[i]
        for name, s in zip(ids, (s1, s2)):
            if s0 > s * (1.0 + SIGMA_0_ROUNDING):
                raise Refused(f"bin {i}: sigma_0 = {s0:g} is larger than the error {s:g} of {name}, but no unbiased "
                              "estimator is below the Cramer-Rao bound: sigma_0 was evaluated at other parameter "
                              "values than the errors, or an error, sigma_0 or the assumption of no bias is wrong")
        lower, upper = barlow_bounds(s1, s2, s0)
        delta = values[0][i] - values[1][i]
        if not math.isfinite(delta) or not math.isfinite(upper):
            raise InputError(f"bin {i}: the difference or its error overflows double precision; rescale the values")
        z_min, z_max = (0.0, 0.0) if delta == 0 else (
            abs(delta) / upper if upper > 0 else None, abs(delta) / lower if lower > 0 else None)
        if any(z is not None and not math.isfinite(z) for z in (z_min, z_max)):
            raise InputError(f"bin {i}: the difference in units of its error overflows double precision")
        if delta != 0 and upper == 0:
            warnings.append(f"bin {i}: both errors equal sigma_0, so the two estimates must be equal, but they differ "
                            f"by {delta:g}: the difference is not statistical, or an error or sigma_0 is wrong")
        bins.append({"bin": i, "difference": delta, "sigma_delta_lower": lower, "sigma_delta_upper": upper,
                     "z_min": z_min, "z_max": z_max})
    if not str(doc.get("sigma_0_source") or "").strip():
        warnings.append("sigma_0_source is not given: state where the Cramer-Rao bound comes from")
    out = {"mode": "bounds", "analyses": ids, "bins": bins, "warnings": warnings,
           "method": "Barlow, hep-ex/0207026, Sec. 4.1: bounds on sigma_Delta for an unknown correlation"}
    out.update({k: doc[k] for k in ("quantity", "sigma_0_source") if k in doc})
    return out


def _loosened(entry: dict) -> bool:
    """True when the user replaced the threshold of a condition by one that is easier to meet."""
    override = entry.get("override")
    if not isinstance(override, dict) or override.get("kind") != "threshold":
        return False
    default, used = (_number(override.get(k), f"override of {entry['name']}") for k in ("default", "value"))
    evidence = entry.get("evidence")
    op = evidence.get("op") if isinstance(evidence, dict) else None
    if op in (">=", ">"):
        return used < default
    if op in ("<=", "<"):
        return used > default
    return used != default


def _preconditions(doc: dict) -> list[str]:
    """Refuse a source run whose preconditions failed; return the names of those it did not check."""
    ledger = doc.get("assumption_ledger")
    if not isinstance(ledger, list) or not all(isinstance(e, dict) and isinstance(e.get("name"), str) for e in ledger):
        raise InputError("the source output has no assumption_ledger: its preconditions cannot be checked")
    ledger = [e for e in ledger if e["name"] not in OUTCOME_CONDITIONS]
    failed = [e for e in ledger if e.get("result") == "fail" or e.get("action") == "method-switched"]
    if failed:
        raise Refused("the source run reports failed preconditions: "
                      + "; ".join(f"{e['name']} ({e.get('note') or 'no reason given'})" for e in failed))
    loosened = [e["name"] for e in ledger if _loosened(e)]
    if loosened:
        raise Refused(f"the threshold of {loosened} was loosened for the source run: rerun it with the declared "
                      "threshold")
    if doc.get("status") != "ok":
        why = doc.get("incomplete_reasons") or doc.get("error")
        raise Refused(f"the source run has status {doc.get('status')!r} ({why}): only a completed run is converted")
    return sorted({e["name"] for e in ledger if e.get("result") != "pass"
                   and not (e["name"] in NESTED_ONLY and e.get("result") == "not-checked")})


def _from_bootstrap(doc: dict) -> tuple[list, dict, dict]:
    names, nominal, cov = doc.get("measurements"), doc.get("nominal"), doc.get("covariance")
    if not isinstance(names, list) or not all(isinstance(n, str) for n in names) or len(set(names)) != len(names):
        raise InputError("the source output has no list of distinct measurement names")
    n = len(names)
    if not isinstance(cov, list) or len(cov) != n or not all(isinstance(r, list) and len(r) == n for r in cov):
        raise InputError(f"the source output has no {n} x {n} covariance")
    if not isinstance(nominal, list) or len(nominal) != n:
        raise InputError("the source output has no nominal value list of the measurements")
    values = dict(zip(names, nominal))
    matrix = {(a, b): _number(cov[i][j], f"covariance[{i}][{j}]")
              for i, a in enumerate(names) for j, b in enumerate(names)}
    return names, values, matrix


def _from_variation(doc: dict) -> tuple[list, dict, dict]:
    points, tests = doc.get("points"), doc.get("tests")
    if not isinstance(points, list) or len(points) < 2 or not isinstance(tests, list) \
            or not all(isinstance(p, dict) and isinstance(p.get("name"), str) for p in points) \
            or not all(isinstance(t, dict) and isinstance(t.get("variation"), str) for t in tests):
        raise InputError("the source output has no named points and tests")
    names = [p["name"] for p in points]
    if len(set(names)) != len(names):
        raise InputError("the source output has two points of the same name")
    parts_of = {t.get("variation"): t.get("variance_parts") for t in tests}
    with_simulation = any(isinstance(p, dict) and "simulation" in p for p in parts_of.values())
    values, matrix = {}, {}
    for p in points:
        name = p["name"]
        values[name] = p.get("value")
        matrix[(name, name)] = _number(p.get("sigma"), f"sigma of {name}", positive=True) ** 2
        if with_simulation:
            matrix[(name, name)] += _number(p.get("mc_sigma"), f"mc_sigma of {name}") ** 2
    nominal = names[0]
    for t in tests:
        name = t.get("variation")
        if name not in values or name == nominal:
            raise InputError(f"the source output tests the unknown variation {name!r}")
        if t.get("sigma_diff") is None:
            continue  # no covariance of this pair: refused when it is asked for
        sigma_diff = _number(t["sigma_diff"], f"sigma_diff of {name}", positive=True)
        block = 0.5 * (matrix[(nominal, nominal)] + matrix[(name, name)] - sigma_diff ** 2)
        matrix[(nominal, name)] = matrix[(name, nominal)] = block
    return names, values, matrix


def _splits(names: list, given: list | None) -> list[tuple[str, list]]:
    if not given:
        if len(names) != 2:
            raise InputError(f"the source holds {len(names)} measurements {names}: give --split ID NAME [NAME ...] "
                             "twice")
        return [(n, [n]) for n in names]
    if len(given) != 2 or any(len(g) < 2 for g in given):
        raise InputError("give --split exactly twice, each with an id and at least one measurement name")
    splits = [(g[0], g[1:]) for g in given]
    used = [n for _, members in splits for n in members]
    if splits[0][0] == splits[1][0]:
        raise InputError(f"both splits have the id {splits[0][0]!r}")
    if set(used) - set(names):
        raise InputError(f"unknown measurements {sorted(set(used) - set(names))}; the source holds {names}")
    if len(set(used)) != len(used):
        raise InputError("a measurement is used twice in the splits")
    if len(splits[0][1]) != len(splits[1][1]):
        raise InputError("both splits need the same number of bins")
    return splits


def _positive_definite(m: list) -> bool:
    """Cholesky decomposition of the correlation matrix succeeds."""
    n = len(m)
    if not all(math.isfinite(v) for row in m for v in row) or any(m[i][i] <= 0 for i in range(n)):
        return False
    scale = [math.sqrt(m[i][i]) for i in range(n)]
    low = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1):
            rest = m[i][j] / scale[i] / scale[j] - sum(low[i][k] * low[j][k] for k in range(j))
            if i == j:
                if rest <= n * sys.float_info.epsilon:
                    return False
                low[i][i] = math.sqrt(rest)
            else:
                low[i][j] = rest / low[j][j]
    return True


def run_convert(doc: dict, given: list | None) -> dict:
    operation = doc.get("operation")
    if operation == "variation-bootstrap":
        _preconditions(doc)
        raise Refused("a variation-bootstrap output does not hold the covariance of its replicas: give the replicas to "
                      "poisson_bootstrap.py covariance and convert that output")
    if operation != "variation" and operation not in BOOTSTRAP_OPERATIONS:
        raise InputError(f"operation {operation!r}: only outputs of cutflow_stats.py variation and "
                         "poisson_bootstrap.py covariance or correlate are converted")
    unchecked = _preconditions(doc)
    names, values, matrix = _from_variation(doc) if operation == "variation" else _from_bootstrap(doc)
    splits = _splits(names, given)
    if operation == "variation" and any(len(members) != 1 for _, members in splits):
        raise InputError("a variation output holds single results: name one measurement per split")
    (id_a, bins_a), (id_b, bins_b) = splits
    missing = [n for n in bins_a + bins_b if values[n] is None]
    if missing:
        raise Incomplete(f"the source gives no nominal value of {missing}")

    def block(rows, columns):
        absent = [(r, c) for r in rows for c in columns if (r, c) not in matrix]
        if absent:
            raise Refused(f"the source states no error of the difference for {absent}: a variation output compares "
                          f"each variation with {names[0]!r} only")
        return [[matrix[(r, c)] for c in columns] for r in rows]

    members = bins_a + bins_b
    if not _positive_definite(block(members, members)):
        raise Refused("the joint covariance of the two splits is not positive definite (for example a correlation of 1 "
                      "between results with different errors): split_consistency.py cannot use it")
    converted = {"splits": [{"id": i, "values": [_number(values[n], f"value of {n}") for n in bins],
                             "covariance": block(bins, bins)} for i, bins in splits],
                 "cross_covariance": [{"a": id_a, "b": id_b, "block": block(bins_a, bins_b)}]}
    source = {k: doc[k] for k in ("operation", "quantity", "scheme", "scheme_digest", "first_replica", "replicas",
                                  "mc_correction") if k in doc}
    warnings = []
    if unchecked:
        warnings.append(f"not checked by the source run, or only declared: {unchecked}; the converted covariance holds "
                        "only if they are true")
    return {"mode": "convert", "source": source, "split_consistency_input": converted, "warnings": warnings}


def build_parser() -> argparse.ArgumentParser:
    ap = JsonArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="mode", required=True, parser_class=JsonArgumentParser)
    b = sub.add_parser("bounds", help="bounds on the error of the difference of two methods on the same data")
    b.add_argument("--input", required=True, type=Path, help="JSON with analyses and sigma_0")
    c = sub.add_parser("convert", help="split_consistency.py input from a variation or Poisson-bootstrap output")
    c.add_argument("--input", required=True, type=Path, help="JSON output of the source tool")
    c.add_argument("--split", action="append", nargs="+", metavar="ID_OR_NAME",
                   help="ID NAME [NAME ...]: the measurements of one split, in bin order (give it twice)")
    c.add_argument("--out", type=Path, help="write the split_consistency.py input alone to this file")
    for p in (b, c):
        add_status_argument(p)
    return ap


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        doc = json.loads(args.input.read_text(encoding="utf-8"), parse_constant=_reject_constant)
        if not isinstance(doc, dict):
            raise InputError("the input must be a JSON object")
        body = run_bounds(doc) if args.mode == "bounds" else run_convert(doc, args.split)
        status = "ok"
        if args.mode == "convert" and args.out:
            args.out.write_text(json.dumps(body["split_consistency_input"], indent=1) + "\n", encoding="utf-8")
    except Refused as exc:
        status, body = "refused", {"error": str(exc)}
    except Incomplete as exc:
        status, body = "incomplete", {"error": str(exc)}
    except OverflowError:
        status, body = "rejected", {"error": "a number of the input overflows double precision: rescale it"}
    except (OSError, ValueError, RecursionError) as exc:
        status, body = "rejected", {"error": str(exc)}
    print(json.dumps({"status": status, "status_label": args.status, "label": LABEL, **body}, indent=1))
    if status != "ok":
        print(f"compare_analyses.py: error: {status}: {body['error']}", file=sys.stderr)
    return exit_code(status)


if __name__ == "__main__":
    sys.exit(main())
