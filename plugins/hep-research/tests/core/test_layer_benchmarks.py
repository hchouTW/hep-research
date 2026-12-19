"""Layer benchmarks of hep-statistics T3 (Part B §7.7, §8), exactly as registered before the run in
docs/dev/hep-statistics-plan/studies/T3/layer_benchmarks.prereg.json (approved 2026-12-18, commit 8676e2285).
Deterministic: no toys, no seeds. REAL published records already in the repository; nothing is fetched.

- T3-B-L0, build_covariance.py dataset: on 12 AMS-02 dataset records, s_k = sqrt(C_kk) of the matrix written with
  --out (--lengths skills/hep-statistics/assets/crflux-covariance/lengths.json --scale 1 --exclude statistical) is
  compared with the published total systematic error T_k (extension.ams02:systematic_total). A bin passes when the
  band [sqrt(sum max(0, c_i - h(c_i))^2), sqrt(sum (c_i + h(c_i))^2)] of the per-source columns c_i
  (extension.ams02:systematics.per_source) overlaps [T_k - h(T_k), T_k + h(T_k)], with h(v) = 0.5 x 10^-d (d the
  decimals of the shortest repr of v), and s_k equals sqrt(sum c_i^2) to relative 1e-12. A record passes when every
  bin passes; T3-B-L0 passes when at least one record passes (the test also pins that all 12 pass, as at
  a5b7361ec). Every failing record and bin is reported; the largest |s_k - T_k| / T_k per record is reported, not
  gated. Only the diagonal is benchmarked: the correlation model (the lengths) is not, and the tool's status of the
  systematic-only C is failed for 10 of the 12 records (reported, not gated). h(0.0) is 0.05 by this rule (repr
  "0.0"); future registries should state h(0) = 0 (the review recomputed L0 with h(0) = 0: same verdict, N1).
- T3-B-L1, covariance_fit.py fit: tests/adapters/fixtures/cr_propagation/r3/r3_campaign.py data at HEAD (about 60 s);
  the eight CRFLUX-R3 rows (WINDOW_PARAM_SIGMA 0.2, WINDOW_CHI2 2 around 50 for 68 dof, WINDOW_Z 0.15 around 4.07)
  must all pass.
- T3-B-L2, poisson_diagnostics.py fc-interval: the slow tier of tests.core.test_published_tables (HEP_SLOW_TESTS=1),
  run as its own campaign; not repeated here.

`python3 -m tests.core.test_layer_benchmarks --report OUT.json` writes the L0 and L1 results (the record of T3.md).
Run the tests from the plugin root with `python3 -m unittest tests.core.test_layer_benchmarks`.
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import math
import subprocess
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "skills" / "hep-statistics" / "scripts"
for _p in (str(ROOT), str(SCRIPTS)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

try:
    import numpy  # noqa: F401
    import scipy  # noqa: F401
    HAVE_NP = True
except ImportError:  # pragma: no cover
    HAVE_NP = False

DATASETS = ROOT / "profiles" / "experiments" / "ams-02" / "datasets"
LENGTHS = ROOT / "skills" / "hep-statistics" / "assets" / "crflux-covariance" / "lengths.json"
R3 = ROOT / "tests" / "adapters" / "fixtures" / "cr_propagation" / "r3" / "r3_campaign.py"
L0_RECORDS = ("positron-flux-2019-v2", "boron-to-carbon-2016-v2", "boron-to-carbon-2021-review", "carbon-flux-2023",
              "helium-flux-2021-review", "iron-flux-2021", "magnesium-flux-2023", "neon-flux-2023",
              "nitrogen-flux-2021-review", "oxygen-flux-2023", "proton-flux-2021-review", "silicon-flux-2026")
ASSEMBLY_RTOL = 1e-12
L1_ROWS = 8


def half_unit(v: float) -> float:
    """h(v) = 0.5 x 10^-d, d the number of decimals in the shortest repr of the transcribed float."""
    exp = Decimal(repr(float(v))).as_tuple().exponent
    return 0.5 * 10.0 ** (-max(0, -int(exp)))


def _dataset_matrix(path: Path) -> tuple[int, dict, list | None]:
    import build_covariance as bc
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "cov.json"
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = bc.main(["dataset", "--record", str(path), "--lengths", str(LENGTHS), "--scale", "1",
                            "--exclude", "statistical", "--out", str(out)])
        doc = json.loads(out.read_text(encoding="utf-8")) if out.exists() else None
    return code, json.loads(buf.getvalue()), (doc or {}).get("matrix")


def l0_record(name: str) -> dict:
    """The T3-B-L0 verdict of one record, with every failing bin."""
    path = DATASETS / f"{name}.json"
    ext = json.loads(path.read_text(encoding="utf-8"))["extension"]
    total = [float(v) for v in ext["ams02:systematic_total"]["values"]]
    names = list(ext["ams02:systematics"]["per_source"])
    cols = {u["name"]: [float(v) for v in u["values"]] for u in ext["data"]["uncertainties"]}
    code, out, matrix = _dataset_matrix(path)
    res = {"record": name, "exit_code": code, "status": out.get("status"), "per_source": names, "n": len(total),
           "validation": out.get("validation"), "covariance_valid": {i["name"]: i["result"] for i in
                                                                    out.get("assumption_ledger", [])}.get(
                                                                        "covariance-valid")}
    # the registered quantity is the diagonal of the matrix written with --out; the run's status (a systematic-only
    # C may fail Cholesky) is reported beside the verdict, not gated (the registry gates the diagonal only)
    if matrix is None:
        res.update(passed=False, reason=out.get("error") or out.get("reason") or "no matrix written", failing_bins=[])
        return res
    failing, max_rel = [], 0.0
    for k, t in enumerate(total):
        c = [cols[n][k] for n in names]
        s = math.sqrt(matrix[k][k])
        quad = math.sqrt(sum(x * x for x in c))
        lo = math.sqrt(sum(max(0.0, x - half_unit(x)) ** 2 for x in c))
        hi = math.sqrt(sum((x + half_unit(x)) ** 2 for x in c))
        ht = half_unit(t)
        overlap = lo <= t + ht and hi >= t - ht
        assembly = abs(s - quad) <= ASSEMBLY_RTOL * max(quad, sys.float_info.min)
        if t > 0:
            max_rel = max(max_rel, abs(s - t) / t)
        if not (overlap and assembly):
            failing.append({"bin": k, "s_k": s, "T_k": t, "h_T": ht, "band": [lo, hi], "overlap": overlap,
                            "assembly": assembly, "components": dict(zip(names, c))})
    res.update(passed=not failing, failing_bins=failing, max_relative_difference=max_rel)
    return res


def run_l0() -> dict:
    records = [l0_record(n) for n in L0_RECORDS]
    return {"id": "T3-B-L0", "records": records, "passing": [r["record"] for r in records if r["passed"]],
            "failing": [r["record"] for r in records if not r["passed"]],
            "passed": any(r["passed"] for r in records)}


def run_l1() -> dict:
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "r3.json"
        cp = subprocess.run([sys.executable, "-B", str(R3), "data", "--out", str(out)], capture_output=True,
                            text=True, timeout=1800)
        res = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {}
    rows = (res.get("tolerance") or {}).get("rows", [])
    return {"id": "T3-B-L1", "exit_code": cp.returncode, "status": res.get("status"), "rows": rows,
            "passed": cp.returncode == 0 and len(rows) == L1_ROWS and all(r["pass"] for r in rows),
            "stderr_tail": cp.stderr[-2000:]}


@unittest.skipUnless(HAVE_NP, "NumPy/SciPy missing")
class L0Benchmark(unittest.TestCase):
    def test_half_unit_follows_the_shortest_repr(self):
        for v, h in ((0.052, 5e-4), (0.00224, 5e-6), (5e-05, 5e-6), (2.5e-05, 5e-7), (12.0, 0.05), (3.0, 0.05)):
            self.assertAlmostEqual(half_unit(v), h, delta=1e-6 * h)

    @unittest.skipUnless(DATASETS.is_dir(), "the AMS-02 profile is not in this copy (the AMS-optional check removes it)")
    def test_t3_b_l0_at_least_one_record_passes(self):
        res = run_l0()
        self.assertEqual([r["record"] for r in res["records"]], list(L0_RECORDS))
        for r in res["records"]:
            self.assertIn(r["status"], ("ok", "failed"), r)
            self.assertIsNotNone(r["validation"], r)
        self.assertTrue(res["passed"], json.dumps(res, indent=1)[:4000])
        # regression pin beyond the registered verdict (at least one record): all 12 passed at a5b7361ec
        self.assertEqual(res["passing"], list(L0_RECORDS), res["failing"])


@unittest.skipUnless(HAVE_NP, "NumPy/SciPy missing")
@unittest.skipUnless(DATASETS.is_dir(), "the AMS-02 profile is not in this copy (the AMS-optional check removes it)")
class L1Benchmark(unittest.TestCase):
    def test_t3_b_l1_all_eight_crflux_r3_rows_pass(self):
        res = run_l1()
        self.assertEqual(len(res["rows"]), L1_ROWS, res)
        self.assertTrue(res["passed"], json.dumps(res, indent=1)[:4000])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--report", required=True, help="write the L0 and L1 results to this JSON file")
    ap.add_argument("--only", choices=("L0", "L1"), default=None)
    a = ap.parse_args(argv)
    rep = {"registry": "docs/dev/hep-statistics-plan/studies/T3/layer_benchmarks.prereg.json"}
    if a.only in (None, "L0"):
        rep["L0"] = run_l0()
    if a.only in (None, "L1"):
        rep["L1"] = run_l1()
    Path(a.report).write_text(json.dumps(rep, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: v.get("passed") for k, v in rep.items() if isinstance(v, dict)}))
    return 0 if all(v.get("passed") for v in rep.values() if isinstance(v, dict)) else 1


if __name__ == "__main__":
    sys.exit(main())
