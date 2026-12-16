"""hep-statistics CMB-2: skills/hep-statistics/scripts/unfolding_coverage_gate.py (spec Part B section 6.7 CMB-2).

Four-part test set (section 7.1), fast tier; tolerances fixed here before the first run:
- oracle: the toy count equals the closed form (m = 60, C = 0.683: 2,378; 2,380 at C = 0.6827, the spec's "about 2,400";
  the binomial floor 2,167 at C = 0.6827; delta 0.03 at 68.27% and 0.015 at 95%), with the normal quantile checked
  against an erfc bisection to 1e-9; at a single truth the gate's per-bin and joint coverage equal those of the existing
  core/stats/unfolding_diagnostics.py outer-coverage exactly when no toy's covariance is near singular (same toys, fixed
  and GCV-chosen settings, with response and efficiency sources), and its bias equals the outer-coverage bias to 1e-9
  relative; the bias-correction matrix equals 2I - A R at K = 1 and the expectation identity E[x_bc] - t = -(I - A
  R)^(K+1) t holds to 1e-9 relative; the joint statistic equals d^T C^-1 d from a direct solve (1e-9 relative), its
  pseudo-inverse the sum over the r largest eigenpairs; the one-sided upper bound equals
  tail_estimation.one_sided_upper.
- coverage (smoke only; the acceptance is the preregistered study gate_family, docs/dev/hep-statistics-plan/studies/
  CMB-2, development record): the full-rank inversion of a 6-bin problem covers within four binomial errors of
  0.6827 in every bin and jointly (400 toys); the study script reproduces the gate's counts, is deterministic, and
  two partial runs merge to the one-run counts; its configuration equals examples/unfolding-coverage/run.py.
- negative benchmarks: a strongly regularized Tikhonov fails (exit 1); an omitted efficiency term fails (the
  outer-coverage negative baseline); a rank-deficient TSVD covariance fails under the inverse rule and passes the
  joint test with the declared pseudo-inverse rank; choose fails when no setting passes; fewer toys than required
  with every test passing is incomplete (exit 3); a delta above the default warns; rejected inputs (exit 2).
- label and ledger propagation: the ledger reaches result_artifact.py and the publication gate summary; the contract
  equals the generated table and passes tool_contract.check; every declared condition is recorded; the gate's
  coverage_report fulfils the R8 regularization obligation coverage-report.
Metamorphic tests: the family result at truth t equals the single-truth run with seed + t; partial index ranges
merge to the one-run counts; the transposed response orientation gives the same output. Seeds used here: 1-99 on the
6-bin problem; on the study's configuration only seeds 1 and 2, for the determinism and identity checks (no coverage
is asserted there). All inputs SYNTHETIC.
"""
import contextlib
import copy
import importlib.util
import io
import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[3]
SCRIPTS = ROOT / "skills" / "hep-statistics" / "scripts"
SCRIPT = SCRIPTS / "unfolding_coverage_gate.py"
STUDY = ROOT / "docs" / "dev" / "hep-statistics-plan" / "studies" / "CMB-2"
ENTRY = "skills/hep-statistics/scripts/unfolding_coverage_gate.py"
sys.path.insert(0, str(ROOT))


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


ucg = load(SCRIPT, "unfolding_coverage_gate_test")


def _cdf(z):
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def spectrum(slope, n=6, total=6000.0):
    w = [math.exp(-slope * (j + 0.5)) for j in range(n)]
    return [total * v / sum(w) for v in w]


def response(n=6, res=0.6, eff=0.9):
    return [[(_cdf((i + 1 - (j + 0.5)) / res) - _cdf((i - (j + 0.5)) / res)) * eff for j in range(n)] for i in range(n)]


def problem_doc(procedure, **extra):
    doc = {"response": response(), "truth": spectrum(0.4),
           "truths": [{"name": "model", "values": spectrum(0.4)}, {"name": "flat", "values": spectrum(0.2)},
                      {"name": "steep", "values": spectrum(0.7)}],
           "procedure": procedure}
    doc.update(extra)
    return doc


INVERSION = {"method": "tsvd", "values": [6], "criterion": "fixed"}
GRID = [1e-5, 1e-4, 1e-3, 1e-2, 1e-1]


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from core.stats import applicability
        cls.ap = applicability

    def run_op(self, command, doc=None, toys=None, seed=None, options=None, **kw):
        opts = options or self.ap.read_options(None)
        return ucg.run(command, opts, copy.deepcopy(doc) if doc is not None else None, toys, seed, **kw)

    def ledger(self, out):
        return {i["name"]: i for i in out["assumption_ledger"]}

    def cli(self, *args, input_doc=None):
        with tempfile.TemporaryDirectory() as td:
            argv = list(args)
            if input_doc is not None:
                p = Path(td) / "in.json"
                p.write_text(json.dumps(input_doc), encoding="utf-8")
                argv += ["--input", str(p)]
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                try:
                    code = ucg.main(argv)
                except SystemExit as exc:
                    code = exc.code
            return code, json.loads(buf.getvalue())


class Oracles(Base):
    def test_toy_count_closed_form(self):
        r = ucg.toys_required(19, 3, 0.683, 0.03, 0.05)       # m = 60, C = 0.683: the spec's "about 2,400"
        self.assertEqual((r["tests"], r["toys_bonferroni"]), (60, 2378))
        self.assertEqual(ucg.toys_required(19, 3)["toys_bonferroni"], 2380)   # C = 0.6827
        r = ucg.toys_required(10, 5)
        self.assertEqual((r["tests"], r["toys_binomial_error"], r["toys_bonferroni"], r["required"]), (55, 2167, 2341, 2341))
        self.assertAlmostEqual(ucg.default_delta(0.6827), 0.03)
        self.assertAlmostEqual(ucg.default_delta(0.95), 0.015)
        # the normal quantile against an independent erfc bisection
        target = 0.05 / 55   # one-sided tail alpha / m
        lo, hi = 0.0, 10.0
        for _ in range(200):
            mid = 0.5 * (lo + hi)
            lo, hi = (mid, hi) if 0.5 * math.erfc(mid / math.sqrt(2)) > target else (lo, mid)
        self.assertAlmostEqual(r["z"], 0.5 * (lo + hi), delta=1e-9)
        # m binomial tests at exactly nominal: the Bonferroni bound on the pass probability >= 1 - alpha
        self.assertGreaterEqual(1 - r["tests"] * 0.5 * math.erfc(r["z"] / math.sqrt(2)), 0.95 - 1e-12)

    def test_single_truth_equals_outer_coverage(self):
        from core.stats.unfolding_diagnostics import outer_coverage
        cases = [({"method": "tikhonov", "values": [1e-3], "criterion": "fixed"}, {}),
                 ({"method": "tikhonov", "values": GRID, "criterion": "gcv"}, {}),
                 ({"method": "tikhonov", "values": [1e-3], "criterion": "fixed"},
                  {"mc_events_per_truth_bin": [4000] * 6, "efficiency_uncertainty": {"sigma": 0.03, "correlation": {"kind": "exponential", "length": 2}}})]
        for proc, extra in cases:
            doc = problem_doc(proc, **extra)
            problem = ucg.Problem(doc)
            p = ucg.Procedure(proc, problem.n_truth)
            counts = ucg.run_family(problem, [p], 11, 0, 60)[p.name]["model"]
            ref = outer_coverage(dict(doc, test_truth=doc["truths"][0]["values"]), proc["method"], proc["values"],
                                 proc["criterion"], 60, 11)
            self.assertEqual([c / 60 for c in counts["covered"]], [b["coverage"] for b in ref["per_bin"]], proc)
            self.assertEqual(counts["joint_covered"] / 60, ref["simultaneous_coverage"])
            ok = 60 - sum(counts["failed"].values())
            self.assertEqual(ok, ref["outcomes"]["ok"])
            for j, b in enumerate(ref["per_bin"]):
                self.assertAlmostEqual(counts["sum_estimate"][j] / ok - doc["truths"][0]["values"][j], b["bias"],
                                       delta=1e-9 * abs(b["truth"]))

    def test_bias_correction_matrix_and_expectation(self):
        from core.stats.unfolding_diagnostics import linear_matrix
        problem = ucg.Problem(problem_doc(INVERSION))
        a = linear_matrix("tikhonov", 1e-2, problem.r, problem.mu_w)
        n = problem.n_truth
        ar = [[sum(a[j][i] * problem.r[i][k] for i in range(n)) for k in range(n)] for j in range(n)]
        p1 = ucg.bias_correction_matrix(a, problem.r, 1)
        for j in range(n):
            for k in range(n):
                self.assertAlmostEqual(p1[j][k], (2.0 if j == k else 0.0) - ar[j][k], delta=1e-12)
        t = problem.truths[1]
        mu = [sum(problem.r[i][j] * t[j] for j in range(n)) for i in range(n)]
        for kk in (1, 3):
            p = ucg.bias_correction_matrix(a, problem.r, kk)
            pa = [[sum(p[j][l] * a[l][i] for l in range(n)) for i in range(n)] for j in range(n)]
            expect = [sum(pa[j][i] * mu[i] for i in range(n)) - t[j] for j in range(n)]
            m = [[(1.0 if j == k else 0.0) - ar[j][k] for k in range(n)] for j in range(n)]
            v = t[:]
            for _ in range(kk + 1):
                v = [sum(m[j][l] * v[l] for l in range(n)) for j in range(n)]
            for j in range(n):
                self.assertAlmostEqual(expect[j], -v[j], delta=1e-9 * max(t))

    def test_joint_statistic_inverse_and_pseudo_inverse(self):
        from core.stats._linalg import jacobi_eigh, solve
        from core.stats.toy_ensemble import ToyFailure
        c = [[4.0, 1.0, 0.5], [1.0, 3.0, 0.2], [0.5, 0.2, 2.0]]
        d = [1.0, -2.0, 0.5]
        chi2, k = ucg.joint_statistic(c, d, "inverse", 3, 1e-12)
        x = solve(c, [[v] for v in d])
        self.assertAlmostEqual(chi2, sum(d[j] * x[j][0] for j in range(3)), delta=1e-9 * chi2)
        self.assertEqual(k, 3)
        # rank-2 matrix: inverse fails, pseudo-inverse with the declared rank uses the two positive eigenpairs
        u, w = [1.0, 2.0, 0.0], [0.0, 1.0, -1.0]
        c2 = [[u[i] * u[j] * 2.0 + w[i] * w[j] * 0.5 for j in range(3)] for i in range(3)]
        with self.assertRaises(ToyFailure):
            ucg.joint_statistic(c2, d, "inverse", 3, 1e-12)
        vals, vecs = jacobi_eigh(c2, 200, criterion="diagonal")
        top = sorted(range(3), key=lambda i: -vals[i])[:2]
        ref = sum(sum(vecs[j][i] * d[j] for j in range(3)) ** 2 / vals[i] for i in top)
        chi2, k = ucg.joint_statistic(c2, d, "pseudo-inverse", 2, 1e-12)
        self.assertAlmostEqual(chi2, ref, delta=1e-9 * ref)
        self.assertEqual(k, 2)
        with self.assertRaises(ToyFailure):
            ucg.joint_statistic(c2, d, "pseudo-inverse", 3, 1e-12)

    def test_verdict_counting_and_upper_bound(self):
        from core.stats.tail_estimation import one_sided_upper
        problem = ucg.Problem(problem_doc(INVERSION))
        req = ucg.toys_required(problem.n_truth, 3)
        n = req["required"]
        good = {"generated": n, "covered": [round(0.69 * n)] * 6, "joint_covered": round(0.7 * n),
                "failed": {"fit_failed": 0, "invalid_data": 0, "error": 0}, "sum_estimate": [0.0] * 6,
                "sum_estimate_sq": [0.0] * 6, "chosen": {}}
        counts = {name: copy.deepcopy(good) for name in problem.names}
        res = ucg.verdict(problem, counts, req)
        self.assertEqual(res["verdict"], "pass")
        row = res["truths"][0]["per_bin"][0]
        self.assertAlmostEqual(row["upper_bound_one_sided"], one_sided_upper(row["covered"], n, 1 - 0.05 / 21), delta=1e-15)
        counts["flat"]["covered"][3] = math.ceil(0.6527 * n) - 1      # one bin just below nominal - delta
        res = ucg.verdict(problem, counts, req)
        self.assertEqual(res["verdict"], "fail")
        self.assertEqual(res["failing_tests"], [{"truth": "flat", "test": "bin 3", "coverage": counts["flat"]["covered"][3] / n}])
        counts["flat"]["covered"][3] = math.ceil(0.6527 * n)            # at the threshold passes
        self.assertEqual(ucg.verdict(problem, counts, req)["verdict"], "pass")


class Coverage(Base):
    def test_inversion_covers_smoke(self):
        out = self.run_op("gate", problem_doc(INVERSION, delta=0.2), 400, 21)
        err = math.sqrt(0.6827 * 0.3173 / 400)
        for t in out["truths"]:
            for b in t["per_bin"]:
                self.assertLess(abs(b["coverage"] - 0.6827), 4 * err, (t["name"], b["bin"]))
            self.assertLess(abs(t["joint"]["coverage"] - 0.6827), 4 * err)
            self.assertEqual(sum(t["failed"].values()), 0)

    def study_prereg(self, seed):
        prereg = json.loads((STUDY / "gate_family.prereg.json").read_text(encoding="utf-8"))
        return dict(prereg, seed=seed)   # never the study's own seed stream

    def test_study_script_reproduces_the_gate_and_merges(self):
        st = load(STUDY / "gate_family.py", "cmb2_study")
        prereg = self.study_prereg(1)
        per = prereg["toys_per_truth"]
        whole = st.run_items(prereg, per - 3, per + 3)       # straddles truths 0 and 1
        self.assertEqual(whole, st.run_items(prereg, per - 3, per + 3))
        parts = [st.run_items(prereg, per - 3, per), st.run_items(prereg, per, per + 3)]
        for k in whole:
            if isinstance(whole[k], int):
                self.assertEqual(parts[0][k] + parts[1][k], whole[k], k)
            else:
                self.assertAlmostEqual(parts[0][k] + parts[1][k], whole[k], delta=1e-9 * max(1.0, abs(whole[k])), msg=k)
        from core.partition.engine import _non_additive
        self.assertFalse([k for k in whole if _non_additive(k)])
        # truth 1 ("test"), toys 0..2 equal the gate's toys with seed + 1
        problem = ucg.Problem(st.problem_doc(prereg))
        procs = st.procedures(prereg, problem.n_truth)
        ref = ucg.run_family(problem, procs, prereg["seed"], 0, 3)
        for p in procs:
            got = st._cell(parts[1], p.name, "test", problem.n_truth, p.settings)
            self.assertEqual(got["covered"], ref[p.name]["test"]["covered"], p.name)
            self.assertEqual(got["joint_covered"], ref[p.name]["test"]["joint_covered"])
        self.assertEqual(prereg["items"], per * len(prereg["truths"]))

    def test_study_configuration_is_the_example(self):
        st = load(STUDY / "gate_family.py", "cmb2_study_cfg")
        prereg = self.study_prereg(2)
        self.assertTrue(st.check_config(prereg)["match"])
        try:
            import numpy  # noqa: F401
        except ImportError:
            self.skipTest("numpy is required for examples/unfolding-coverage/run.py")
        ex = load(ROOT / "examples" / "unfolding-coverage" / "run.py", "unfolding_coverage_run_cmb2")
        r = ex.response()
        self.assertLess(max(abs(r[i][j] - prereg["response"][i][j]) for i in range(10) for j in range(10)), 1e-12)
        for name, slope in (("model", 0.35), ("test", 0.25)):
            vals = next(t["values"] for t in prereg["truths"] if t["name"] == name)
            self.assertLess(max(abs(a - b) for a, b in zip(ex.spectrum(slope), vals)), 1e-9)
        self.assertLess(max(abs(a - b) for a, b in zip(ex.spectrum(0.35), prereg["weights_truth"])), 1e-9)


class Negative(Base):
    def test_strong_regularization_fails(self):
        code, out = self.cli("gate", "--toys", "200", "--seed", "31",
                             input_doc=problem_doc({"method": "tikhonov", "values": [1.0], "criterion": "fixed"}))
        self.assertEqual(code, 1)
        self.assertEqual((out["status"], out["verdict"]), ("failed", "fail"))
        led = self.ledger(out)
        self.assertEqual((led["coverage-per-bin"]["result"], led["coverage-joint"]["result"]), ("fail", "fail"))
        self.assertEqual(out["coverage_report"]["outcome"], "fails")

    def test_omitted_efficiency_term_fails(self):
        doc = problem_doc({"method": "tikhonov", "values": [1e-4], "criterion": "fixed"},
                          efficiency_uncertainty={"sigma": 0.1, "correlation": {"kind": "full"}},
                          covariance_omits=["efficiency"], delta=0.1)
        out = self.run_op("gate", doc, 200, 32)
        self.assertEqual(out["status"], "failed")
        self.assertFalse(out["problem"]["sources_in_covariance"]["efficiency"])
        doc.pop("covariance_omits")
        self.assertNotEqual(self.run_op("gate", doc, 200, 32)["verdict"], "fail")

    def test_rank_deficient_covariance_needs_the_declared_rank(self):
        proc = {"method": "tsvd", "values": [4], "criterion": "fixed"}
        out = self.run_op("gate", problem_doc(proc, delta=0.4), 40, 33)
        self.assertTrue(all(t["failed"]["fit_failed"] == 40 for t in out["truths"]))
        self.assertEqual(out["status"], "failed")
        out = self.run_op("gate", problem_doc(proc, delta=0.4, joint={"rule": "pseudo-inverse", "rank": 4}), 40, 33)
        self.assertTrue(all(sum(t["failed"].values()) == 0 for t in out["truths"]))
        self.assertEqual(out["problem"]["joint"]["degrees_of_freedom"], 4)

    def test_choose_fails_when_no_setting_passes(self):
        doc = problem_doc({"method": "tikhonov", "values": [0.3, 1.0, 3.0]})
        code, out = self.cli("choose", "--toys", "100", "--seed", "34", input_doc=doc)
        self.assertEqual(code, 1)
        self.assertIsNone(out["chosen_setting"])
        self.assertEqual(self.ledger(out)["setting-passes"]["result"], "fail")

    def test_choose_picks_and_verifies_on_independent_toys(self):
        doc = problem_doc({"method": "tikhonov", "values": [1.0, 1e-6, 3.0]}, delta=0.15)
        out = self.run_op("choose", doc, 100, 35)
        self.assertEqual([c["setting"] for c in out["candidates"]], [1e-6, 1.0, 3.0])
        self.assertEqual(out["chosen_setting"], 1e-6)
        self.assertEqual(out["verification"]["seeds"]["model"], 35 + 1000)
        self.assertEqual(out["status"], "incomplete")                # 100 toys < required
        self.assertEqual(self.ledger(out)["verification-passes"]["result"], "pass")

    def test_too_few_toys_is_incomplete_and_large_delta_warns(self):
        code, out = self.cli("gate", "--toys", "100", "--seed", "36", input_doc=problem_doc(INVERSION, delta=0.2))
        self.assertEqual(code, 3)
        self.assertEqual((out["status"], out["verdict"]), ("incomplete", "insufficient-toys"))
        led = self.ledger(out)
        self.assertEqual(led["toy-count-sufficient"]["result"], "fail")
        self.assertEqual(led["delta-default"]["action"], "warned")
        self.assertIn("calibration-not-done", out["incomplete_reasons"])
        self.assertEqual(out["coverage_report"]["outcome"], "undecided")

    def test_rejected_inputs(self):
        bad = []
        d = problem_doc(INVERSION)
        d["truths"] = d["truths"][:2]
        bad.append(d)
        d = problem_doc(INVERSION)
        d["response"][0][0] = 0.99
        bad.append(d)                                            # a column summing above 1
        d = problem_doc(INVERSION)
        for row in d["response"]:
            row[5] = 0.0
        bad.append(d)                                            # truth bin with counts and no efficiency
        for proc in ({"method": "dagostini", "values": [3], "criterion": "fixed"},
                     {"method": "tikhonov", "values": GRID, "criterion": "aic"},
                     {"method": "tikhonov", "values": [1e-3, 1e-2], "criterion": "fixed"},
                     {"method": "tikhonov", "values": [1e-3], "criterion": "fixed", "undersmooth_steps": 1},
                     {"method": "tikhonov", "values": GRID, "criterion": "gcv", "bias_correction_iterations": 2},
                     {"method": "tikhonov", "values": GRID, "criterion": "gcv", "interval": "wald"},
                     {"method": "tikhonov", "values": GRID, "criterion": "gcv", "colour": 1},
                     {"method": "tsvd", "values": [7], "criterion": "fixed"}):
            bad.append(problem_doc(proc))
        bad.append(problem_doc(INVERSION, joint={"rule": "inverse", "rank": 3}))
        bad.append(problem_doc(INVERSION, joint={"rule": "pseudo-inverse", "rank": 7}))
        bad.append(problem_doc(INVERSION, nominal=0.3))
        bad.append(problem_doc(INVERSION, delta=0.7, nominal=0.6))
        d = problem_doc(INVERSION)
        d["truths"][1]["name"] = "model"
        bad.append(d)
        d = problem_doc(INVERSION)
        d["truths"][2]["values"] = d["truths"][2]["values"][:5]
        bad.append(d)
        for k, doc in enumerate(bad):
            code, out = self.cli("gate", "--toys", "20", "--seed", "1", input_doc=doc)
            self.assertEqual((code, out["status"]), (2, "rejected"), (k, out))
        code, out = self.cli("gate", "--toys", "5", "--seed", "1", input_doc=problem_doc(INVERSION))
        self.assertEqual(code, 2)
        code, out = self.cli("choose", "--toys", "20", "--seed", "1", input_doc=problem_doc(
            {"method": "tikhonov", "values": GRID, "criterion": "gcv"}))
        self.assertEqual(code, 2)
        code, out = self.cli("plan", "--bins", "10", "--truths", "5", "--nominal", "1.5")
        self.assertEqual(code, 2)


class LedgerPropagation(Base):
    def artifact(self, out):
        ra = load(SCRIPTS / "result_artifact.py", "result_artifact_cmb2")
        a = SimpleNamespace(paradigm="frequentist", construction="other", test_statistic="q_mu",
                            coverage_check="not-checked", coverage_method="unfolding coverage gate (CMB-2 probe)",
                            coverage_value=None, coverage_n_toys=None, label=["synthetic"], backend=None, poi=["truth"],
                            model=None, prior=None, sampler=None, assume_status=None, artifact_id="cmb2-ledger",
                            objective="CMB-2", created="2026-12-10")
        return ra.build(out, a, None)

    def test_ledger_reaches_the_artifact_and_the_gate_summary(self):
        out = self.run_op("gate", problem_doc(INVERSION, delta=0.2), 60, 41)
        art = self.artifact(out)
        self.assertEqual(json.dumps(art["extension"]["assumption_ledger"], sort_keys=True),
                         json.dumps(out["assumption_ledger"], sort_keys=True))
        from contracts.validate import publication_gate, validate_artifact
        self.assertTrue(validate_artifact(art).ok, validate_artifact(art).as_dict())
        summary = {i["name"]: i for i in publication_gate(art)["ledger_summary"]}
        self.assertEqual(summary["delta-default"]["action"], "warned")
        self.assertEqual(summary["toy-count-sufficient"]["result"], "fail")

    def test_declarations_equal_the_contract(self):
        contract = json.loads((ROOT / "contracts" / "tool_contracts" / "unfolding_coverage_gate.json").read_text())
        table = self.ap.table()["entries"][ENTRY]
        self.assertEqual(sorted(table), ["choose", "gate", "plan"])
        for o in contract["operations"]:
            self.assertEqual(o["applicability"], table[o["operation_id"]])
        from contracts.tool_contract import check
        res = check(contract, help_check=False)
        self.assertEqual(res["status"], "pass", res["findings"])

    def test_every_declared_condition_is_recorded(self):
        table = self.ap.table()["entries"][ENTRY]
        out = self.run_op("gate", problem_doc(INVERSION, delta=0.2), 40, 42)
        self.assertEqual(set(self.ledger(out)), {c["id"] for c in table["gate"]["conditions"]})
        out = self.run_op("choose", problem_doc({"method": "tikhonov", "values": [1e-6, 1e-4]}, delta=0.2), 40, 43)
        self.assertEqual(set(self.ledger(out)), {c["id"] for c in table["choose"]["conditions"]})
        out = self.run_op("plan", bins=10, truths=5)
        self.assertEqual(set(self.ledger(out)), {c["id"] for c in table["plan"]["conditions"]})
        self.assertEqual((out["required"], out["tests"]), (2341, 55))

    def test_coverage_report_fulfils_the_regularization_obligation(self):
        from core.stats import extension_points as xp
        reg = xp.registry()
        for v, action in (("pass", "calibrated"), ("insufficient-toys", "none")):
            sel = xp.select(reg, "regularization", "tikhonov", options=self.ap.read_options(None))
            item = sel.fulfil("coverage-report", ucg.coverage_report({"verdict": v, "failing_tests": [], "tests": 21,
                                                                      "toys": 2341}))
            self.assertEqual((item["calibration"]["method"], item["action"]), ("unfolding-coverage-gate", action))


class Metamorphic(Base):
    def test_family_result_equals_single_truth_runs(self):
        doc = problem_doc({"method": "tikhonov", "values": GRID, "criterion": "gcv", "interval": "bias-corrected"})
        problem = ucg.Problem(doc)
        p = ucg.Procedure(doc["procedure"], problem.n_truth)
        fam = ucg.run_family(problem, [p], 51, 0, 30)[p.name]
        for t, tr in enumerate(doc["truths"]):
            single = ucg.Problem(dict(doc, truths=[tr]))
            one = ucg.run_family(single, [p], 51 + t, 0, 30)[p.name][tr["name"]]
            self.assertEqual(one, fam[tr["name"]])

    def test_partial_ranges_merge(self):
        doc = problem_doc({"method": "tikhonov", "values": GRID, "criterion": "loo_cv", "undersmooth_steps": 1},
                          mc_events_per_truth_bin=[3000] * 6)
        problem = ucg.Problem(doc)
        p = ucg.Procedure(doc["procedure"], problem.n_truth)
        whole = ucg.run_family(problem, [p], 52, 0, 24)
        merged = ucg.merge_counts([ucg.run_family(problem, [p], 52, 0, 10), ucg.run_family(problem, [p], 52, 10, 24)])
        for name in problem.names:
            w, m = whole[p.name][name], merged[p.name][name]
            self.assertEqual((w["covered"], w["joint_covered"], w["generated"], w["failed"], w["chosen"]),
                             (m["covered"], m["joint_covered"], m["generated"], m["failed"], m["chosen"]))
            for a, b in zip(w["sum_estimate"], m["sum_estimate"]):
                self.assertAlmostEqual(a, b, delta=1e-9 * abs(a))

    def test_transposed_orientation_gives_the_same_output(self):
        doc = problem_doc({"method": "tikhonov", "values": [1e-3], "criterion": "fixed"}, delta=0.2)
        doc_t = dict(doc, response=[list(c) for c in zip(*doc["response"])], orientation="rows_truth_cols_reco")
        a, b = self.run_op("gate", doc, 30, 53), self.run_op("gate", doc_t, 30, 53)
        self.assertEqual(a["truths"], b["truths"])


class Cli(unittest.TestCase):
    def test_help_and_argparse_error(self):
        for args in (["--help"], ["gate", "--help"], ["plan", "--help"]):
            p = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, timeout=60)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertIn("usage:", p.stdout)
        p = subprocess.run([sys.executable, str(SCRIPT), "gate", "--toys", "x"], capture_output=True, text=True, timeout=60)
        self.assertEqual(p.returncode, 2)
        self.assertEqual(json.loads(p.stdout)["status"], "rejected")

    def test_plan_cli(self):
        p = subprocess.run([sys.executable, str(SCRIPT), "plan", "--bins", "10", "--truths", "5"], capture_output=True,
                           text=True, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(json.loads(p.stdout)["required"], 2341)


if __name__ == "__main__":
    unittest.main()
