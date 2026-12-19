"""build_covariance.py dataset brought to robust (hep-statistics T3; Part B §7.1-§7.4, §8): the four-part test set,
the property of §7.2, fault injection of §7.4 and every applicability condition of contracts/tool_contracts/
build_covariance.json firing on an input outside it. The metamorphic cases are in tests/core/metamorphic_cases_t3.py.
Inputs are SYNTHETIC records (no experiment).

- Oracle: the matrix of a 5-bin record equals the sum of D R D written here from the formulas (log10-gauss kernel of
  each declared length, statistical length 0), relative 1e-13.
- Coverage (SLOW tier, HEP_SLOW_TESTS=1; Part B 7.1 acceptance): Gaussian toys y ~ N(0, C_true) with C_true from the
  same formulas; chi2 = y^T C^-1 y with the tool's C must follow chi2_n. 4000 toys (seed 20261218, a test seed outside
  every study stream): the fraction below the chi2_n 68.27% quantile is within delta = 0.03 of 0.6827 (§7.1 default at
  C = 0.68) with binomial error <= 0.01, and the mean chi2 is within 4 standard errors of n. A wrong C (statistical
  part dropped) must fail the same rule (negative control). N: the §7.1 rule needs N >= C (1 - C) (z / delta)^2 =
  0.2166 (1.645 / 0.03)^2 = 651; N = 4000 gives binomial error 0.0074. These parameters were committed before the slow
  run and are its registration. The fast tier keeps a 400-toy sanity check (CoverageSanity) that claims no acceptance.
- Negative benchmarks: every reject condition (exit 2, status rejected) and covariance-valid (exit 1, failed).
- Ledger: every condition is in assumption_ledger; a failed run's covariance-valid item travels through
  result_artifact.py into the artifact, whose publication gate does not pass.
- Property (§7.2, hypothesis, skipped without it): an assembled covariance is positive semi-definite and passes, or
  the run is failed or rejected; never ok with a matrix that is not PSD.
- Fault injection (§7.4): a fully correlated copy of a source (the same name twice) is refused (before T3 it was
  summed twice and returned ok); a single fully correlated source (rank one) and an empty matrix are failed, never ok;
  a NaN or negative column is refused.
Run from the plugin root with `python3 -m unittest tests.core.test_build_covariance_robust`.
"""
import contextlib
import io
import json
import math
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "skills" / "hep-statistics" / "scripts"
for _p in (str(ROOT), str(SCRIPTS)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from tests.core.test_properties import HAVE, SKIP, fast, given, st  # noqa: E402

try:
    import numpy as np
    HAVE_NP = True
except ImportError:  # pragma: no cover
    HAVE_NP = False
try:
    import scipy  # noqa: F401
    HAVE_SCIPY = HAVE_NP
except ImportError:  # pragma: no cover
    HAVE_SCIPY = False

EDGES = [1.0, 2.0, 4.0, 8.0, 16.0, 32.0]
TIME_INTEGRATED = "not-applicable: time-integrated table (one period)"
LENGTHS = {"kernel": "log10-gauss", "components": {
    "statistical": {"length": 0, "basis": "synthetic"}, "acceptance": {"length": 0.3, "basis": "synthetic"},
    "unfolding": {"length": 0.1, "basis": "synthetic"}, "rigidity_scale": {"length": "inf", "basis": "synthetic"}},
    "assumptions": ["synthetic"]}
CONDITIONS = ("components-unique", "time-integrated-components", "components-symmetric", "lengths-declared",
              "uncertainties-finite-nonnegative", "covariance-valid")


def unc(name, values, cls=TIME_INTEGRATED, kind="systematic"):
    return {"name": name, "kind": kind, "values": list(values), "correlation": "unknown", "x:time_class": cls}


def record(uncs, edges=EDGES, values=(100.0, 50.0, 20.0, 8.0, 3.0)):
    return {"extension": {"data": {"edges": list(edges), "values": list(values), "unit": "u", "uncertainties": uncs}}}


def default_uncs():
    return [unc("statistical", [1.0, 0.8, 0.5, 0.3, 0.2], "statistical (per period)", "statistical"),
            unc("acceptance", [2.0, 1.0, 0.4, 0.16, 0.06]), unc("unfolding", [0.7, 0.4, 0.3, 0.2, 0.1]),
            unc("rigidity_scale", [0.5, 0.3, 0.2, 0.1, 0.1])]


def dataset(rec, *extra, lengths=None):
    """(exit code, stdout JSON, --out document or None) of build_covariance.py dataset, in process."""
    import build_covariance as bc
    with tempfile.TemporaryDirectory() as d:
        rp, lp, op = Path(d) / "rec.json", Path(d) / "len.json", Path(d) / "cov.json"
        rp.write_text(json.dumps(rec), encoding="utf-8")
        lp.write_text(json.dumps(lengths or LENGTHS), encoding="utf-8")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = bc.main(["dataset", "--record", str(rp), "--lengths", str(lp), "--out", str(op), *extra])
        doc = json.loads(op.read_text(encoding="utf-8")) if op.exists() else None
    return code, json.loads(buf.getvalue()), doc


def kernel(x, ell):
    """R_ij = exp(-0.5 (log10(x_i / x_j) / ell)^2), written from the formula (0: identity, inf: ones)."""
    n = len(x)
    if ell == 0:
        return [[1.0 if i == j else 0.0 for j in range(n)] for i in range(n)]
    if math.isinf(ell):
        return [[1.0] * n for _ in range(n)]
    return [[math.exp(-0.5 * (math.log10(x[i] / x[j]) / ell) ** 2) for j in range(n)] for i in range(n)]


def oracle(uncs, lengths=LENGTHS, edges=EDGES, exclude=()):
    x = [math.sqrt(lo * hi) for lo, hi in zip(edges[:-1], edges[1:])]
    n = len(x)
    c = [[0.0] * n for _ in range(n)]
    for u in uncs:
        if u["name"] in exclude:
            continue
        ell = lengths["components"][u["name"]]["length"]
        r = kernel(x, math.inf if ell == "inf" else float(ell))
        s = u["values"]
        for i in range(n):
            for j in range(n):
                c[i][j] += s[i] * s[j] * r[i][j]
    return c


def items(out):
    return {i["name"]: i for i in out["assumption_ledger"]}


@unittest.skipUnless(HAVE_NP, "NumPy missing")
class Oracle(unittest.TestCase):
    def test_matrix_is_the_formula_sum_of_its_sources(self):
        for exclude in ((), ("statistical",), ("rigidity_scale",)):
            code, out, doc = dataset(record(default_uncs()), *(["--exclude", ",".join(exclude)] if exclude else []))
            self.assertEqual((code, out["status"]), (0, "ok"), out)
            ref = np.array(oracle(default_uncs(), exclude=exclude))
            self.assertTrue(np.allclose(doc["matrix"], ref, rtol=1e-13, atol=0), exclude)

    def test_diagonal_is_the_quadrature_sum_whatever_the_lengths(self):
        """R_kk = 1 for every kernel, so sqrt(C_kk) is the quadrature sum of the columns at any scale factor."""
        u = default_uncs()
        quad = [math.sqrt(sum(c["values"][k] ** 2 for c in u)) for k in range(5)]
        for scale in ("0.5", "1", "3"):
            _, _, doc = dataset(record(u), "--scale", scale)
            for k in range(5):
                self.assertAlmostEqual(math.sqrt(doc["matrix"][k][k]), quad[k], delta=1e-12 * quad[k])


@unittest.skipUnless(HAVE_SCIPY, "NumPy/SciPy missing")
class Coverage(unittest.TestCase):
    """Part B 7.1 coverage acceptance of the dataset covariance (slow tier, see the module docstring)."""
    N_TOYS, SEED, LEVEL, DELTA = 4000, 20261218, 0.6827, 0.03

    def setUp(self):
        if os.environ.get("HEP_SLOW_TESTS") != "1":
            self.skipTest("slow: set HEP_SLOW_TESTS=1 (the 7.1 coverage acceptance)")

    def _verdict(self, c_true, c_used):
        from scipy import stats
        rng = np.random.default_rng(self.SEED)
        n = c_true.shape[0]
        y = rng.multivariate_normal(np.zeros(n), c_true, size=self.N_TOYS)
        chi2 = np.einsum("ti,ij,tj->t", y, np.linalg.inv(c_used), y)
        q = stats.chi2.ppf(self.LEVEL, n)
        frac = float(np.mean(chi2 <= q))
        err = math.sqrt(frac * (1 - frac) / self.N_TOYS)
        mean_ok = abs(float(chi2.mean()) - n) <= 4 * math.sqrt(2 * n / self.N_TOYS)
        return frac, err, frac >= self.LEVEL - self.DELTA and frac <= self.LEVEL + self.DELTA and mean_ok

    def test_chi2_with_the_assembled_matrix_follows_chi2_n(self):
        _, _, doc = dataset(record(default_uncs()))
        c_true = np.array(oracle(default_uncs()))
        frac, err, ok = self._verdict(c_true, np.array(doc["matrix"]))
        self.assertLessEqual(err, 0.01)
        self.assertTrue(ok, (frac, err))

    def test_negative_control_a_matrix_without_its_statistical_part_fails(self):
        _, _, doc = dataset(record(default_uncs()), "--exclude", "statistical")
        frac, err, ok = self._verdict(np.array(oracle(default_uncs())), np.array(doc["matrix"]))
        self.assertFalse(ok, (frac, err))


@unittest.skipUnless(HAVE_SCIPY, "NumPy/SciPy missing")
class CoverageSanity(Coverage):
    """Fast tier: the same construction at 400 toys (seed 20261219), a smoke check only: it asserts a fraction within
    0.1 of 0.6827 and claims no 7.1 acceptance (that is Coverage, slow tier)."""
    N_TOYS, SEED, DELTA = 400, 20261219, 0.1

    def setUp(self):
        pass

    def test_chi2_with_the_assembled_matrix_follows_chi2_n(self):
        _, _, doc = dataset(record(default_uncs()))
        frac, err, ok = self._verdict(np.array(oracle(default_uncs())), np.array(doc["matrix"]))
        self.assertTrue(ok, (frac, err))

    def test_negative_control_a_matrix_without_its_statistical_part_fails(self):
        _, _, doc = dataset(record(default_uncs()), "--exclude", "statistical")
        frac, err, ok = self._verdict(np.array(oracle(default_uncs())), np.array(doc["matrix"]))
        self.assertFalse(ok, (frac, err))


@unittest.skipUnless(HAVE_NP, "NumPy missing")
class NegativeAndLedger(unittest.TestCase):
    def assert_rejected(self, rec, text, *extra, lengths=None):
        code, out, _ = dataset(rec, *extra, lengths=lengths)
        self.assertEqual((code, out["status"]), (2, "rejected"), out)
        self.assertIn(text, out["error"])

    def test_every_reject_condition_fires_outside_its_domain(self):
        u = default_uncs()
        self.assert_rejected(record(u + [unc("acceptance", [1.0] * 5)]), "listed twice")            # components-unique
        self.assert_rejected(record([unc("acceptance", [1.0] * 5, "time-dependent")]), "time class")  # time-integrated
        lengths = json.loads(json.dumps(LENGTHS))
        for side in ("energy (+)", "energy (-)"):
            lengths["components"][side] = {"length": 0.3, "basis": "synthetic"}
        self.assert_rejected(record(u + [unc("energy (+)", [0.1] * 5), unc("energy (-)", [0.1] * 5)]),
                             "asymmetric", lengths=lengths)                                        # components-symmetric
        self.assert_rejected(record(u + [unc("trigger", [0.1] * 5)]), "never defaulted")             # lengths-declared
        bad = default_uncs()
        bad[1]["values"][2] = -0.4
        self.assert_rejected(record(bad), "finite and >= 0")                       # uncertainties-finite-nonnegative

    def test_covariance_valid_fails_and_the_ledger_holds_the_gate(self):
        import result_artifact as ra
        from contracts.validate import publication_gate
        code, out, _ = dataset(record([unc("rigidity_scale", [0.5, 0.3, 0.2, 0.1, 0.1])]))
        self.assertEqual((code, out["status"]), (1, "failed"), out)
        it = items(out)
        self.assertEqual(set(it), set(CONDITIONS))
        self.assertEqual((it["covariance-valid"]["result"], it["covariance-valid"]["action"]), ("fail", "none"))
        with tempfile.TemporaryDirectory() as d:
            src, dst = Path(d) / "cli.json", Path(d) / "art.json"
            src.write_text(json.dumps(out))
            with contextlib.redirect_stdout(io.StringIO()):
                ra.main(["--cli-output", str(src), "--paradigm", "likelihood-only", "--poi", "covariance",
                         "--label", "synthetic", "--artifact-id", "synthetic-t3-build-covariance", "--out", str(dst)])
            art = json.loads(dst.read_text())
        ledger = {i["name"]: i for i in art["extension"]["assumption_ledger"]}
        self.assertEqual(ledger["covariance-valid"]["result"], "fail")
        self.assertNotEqual(publication_gate(art)["status"], "pass")

    def test_an_ok_run_lists_every_condition_as_pass(self):
        code, out, _ = dataset(record(default_uncs()))
        self.assertEqual(code, 0)
        self.assertEqual({k: v["result"] for k, v in items(out).items()}, dict.fromkeys(CONDITIONS, "pass"))


@unittest.skipUnless(HAVE_NP, "NumPy missing")
class FaultInjection(unittest.TestCase):
    def test_fully_correlated_copy_is_refused_not_counted_twice(self):
        code, out, _ = dataset(record(default_uncs() + [default_uncs()[3]]))
        self.assertEqual(code, 2, out)
        self.assertIn("count it twice", out["error"])

    def test_rank_one_and_empty_matrices_are_never_ok(self):
        for rec, extra in ((record([unc("rigidity_scale", [0.5, 0.3, 0.2, 0.1, 0.1])]), ()),
                           (record(default_uncs()), ("--exclude", "statistical,acceptance,unfolding,rigidity_scale"))):
            code, out, _ = dataset(rec, *extra)
            self.assertEqual((code, out["status"]), (1, "failed"), out)

    def test_nan_and_inf_columns_are_refused(self):
        for v in (float("nan"), float("inf")):
            bad = default_uncs()
            bad[2]["values"][0] = v
            code, out, _ = dataset(record(bad))
            self.assertEqual(code, 2, (v, out))
            self.assertIn("finite and >= 0", out["error"])

    def test_missing_applicability_declaration_is_incomplete_exit_3(self):
        """The dataset operation without its declaration (contract) is incomplete, exit 3 (contract failure_states)."""
        from unittest import mock
        from core.stats import applicability

        def missing(*_a, **_k):
            raise applicability.DeclarationMissing("no declaration (test)")
        with mock.patch.object(applicability, "load", missing):
            code, out, _ = dataset(record(default_uncs()))
        self.assertEqual((code, out["status"]), (3, "incomplete"), out)
        self.assertEqual(out["incomplete_reasons"], ["applicability-declaration-missing"])


@unittest.skipUnless(HAVE and HAVE_NP, SKIP + "; build_covariance needs NumPy")
class Properties(unittest.TestCase):
    @fast(30)
    @given(st.lists(st.tuples(st.sampled_from(("acceptance", "unfolding", "rigidity_scale")),
                              st.lists(st.floats(0.0, 5.0, allow_nan=False), min_size=5, max_size=5)),
                    min_size=1, max_size=3, unique_by=lambda t: t[0]),
           st.lists(st.floats(0.0, 2.0, allow_nan=False), min_size=5, max_size=5),
           st.sampled_from(("0.5", "1", "2")))
    def test_assembled_matrix_is_psd_or_the_run_is_not_ok(self, systs, stat, scale):
        """§7.2: an assembled covariance is always positive semi-definite, or it is rejected (or failed)."""
        uncs = [unc("statistical", stat, "statistical (per period)", "statistical")]
        uncs += [unc(name, vals) for name, vals in systs]
        code, out, doc = dataset(record(uncs), "--scale", scale)
        self.assertIn(out["status"], ("ok", "failed", "rejected"))
        if out["status"] == "ok":
            m = np.array(doc["matrix"])
            self.assertTrue(np.allclose(m, m.T, rtol=0, atol=0))
            self.assertGreaterEqual(float(np.linalg.eigvalsh(m).min()), -1e-10 * max(1.0, float(np.abs(m).max())))
            self.assertTrue(out["validation"]["cholesky"])
        else:
            self.assertNotEqual(code, 0)


if __name__ == "__main__":
    unittest.main()
