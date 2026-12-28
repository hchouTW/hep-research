"""hep-statistics FUP5-DOM8: the study script docs/dev/hep-statistics-plan/studies/FUP5-DOM8/boundary_limits.py at small
N (A9.6 fast tier), on copies of the three preregistrations with seeds outside the study's streams (9995xx): partition
independence, the classes and verdicts on synthetic counts (an undefined complete-run coverage is never "coverage"),
the run-level counters, and the derivations, script hashes and seed ranges of the draft preregistrations. These tests
never claim the acceptance criterion."""
import copy
import hashlib
import importlib.util
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True

STUDIES = ROOT / "docs" / "dev" / "hep-statistics-plan" / "studies"
STUDY = STUDIES / "FUP5-DOM8"
COVERAGE = json.loads((STUDY / "boundary_coverage.prereg.json").read_text(encoding="utf-8"))
FITS = json.loads((STUDY / "high_count_fit_check.prereg.json").read_text(encoding="utf-8"))
RUNS = json.loads((STUDY / "run_completeness.prereg.json").read_text(encoding="utf-8"))
_spec = importlib.util.spec_from_file_location("fup5_dom8_boundary_limits", STUDY / "boundary_limits.py")
S = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(S)
try:
    import numpy  # noqa: F401
    import scipy  # noqa: F401
    HAVE_NUMPY = True
except ImportError:
    HAVE_NUMPY = False


def smoke(prereg, names, toys, inner):
    p = copy.deepcopy(prereg)
    p["configurations"] = [c for c in p["configurations"] if c["name"] in names]
    p.update(toys_per_configuration=toys, inner_toys=inner, seed_outer=999501, seed_fc=999601, seed_cls=999701,
             status="FROZEN: smoke copy")
    p["items"] = S.n_items(p)
    if "run_order" in p:
        p["run_order"] = list(range(S.streams(p)))
    p["tool_sha256"] = {f: hashlib.sha256((ROOT / f).read_bytes()).hexdigest() for f in p["tool_sha256"]}
    return p


def data_set(prereg, name, j=0):
    """(tool input, problem, global fit, g_true) of one pseudo-experiment of a smoke copy."""
    tool = S.F4._tool()
    doc = S.draw(prereg, 0, j)
    spec = tool.load_interference(doc, False)
    prob = tool._bind(spec, spec["points"][0], prereg["ensemble"])[2]
    return doc, prob, prob.fit(None, None), prereg["configurations"][0]["g_true"]


@unittest.skipUnless(HAVE_NUMPY, "the tool's interval constructions need NumPy and SciPy")
class Items(unittest.TestCase):
    def test_coverage_items_partition(self):
        p = smoke(COVERAGE, ("I_nb1", "K_nb1"), 2, 15)
        whole = S.run(p, 0, 4)
        a, b = S.run(p, 0, 1), S.run(p, 1, 4)
        self.assertEqual(whole, {k: a[k] + b[k] for k in a})
        for nm in ("I_nb1", "K_nb1"):
            self.assertEqual(whole[f"{nm}_toys"], 2)
            for m in S.METHODS:
                self.assertEqual(whole[f"{nm}_{m}_failed_toys"], 0)

    def test_whole_run_items(self):
        p = smoke(RUNS, ("I_g0",), 1, 4)
        out = S.run(p, 0, 2)
        for m in S.METHODS:
            self.assertEqual((out[f"I_g0_{m}_runs"], out[f"I_g0_{m}_fit_incomplete"]), (1, 0))
            self.assertEqual(out[f"I_g0_{m}_ok"] + out[f"I_g0_{m}_unresolved_only"], 1)

    def test_refuses_other_files(self):
        """A tool or script that is not the preregistered one: nothing runs."""
        p = smoke(COVERAGE, ("I_g0",), 1, 5)
        S.check_hashes(p)
        for field in ("tool_sha256", "base_script_sha256"):
            q = copy.deepcopy(p)
            q[field][next(iter(q[field]))] = "0" * 64
            with self.assertRaisesRegex(SystemExit, "nothing was run"):
                S.run(q, 0, 1)
        q = {**smoke(RUNS, ("I_g0",), 1, 5), "run_order": [0, 0]}
        with self.assertRaisesRegex(SystemExit, "run_order"):
            S.run(q, 0, 1)
        with self.assertRaisesRegex(SystemExit, "boundary_limits.py"):
            S.run({**p, "script_sha256": "0" * 64}, 0, 1)

    def test_refuses_a_draft(self):
        for prereg, name in ((COVERAGE, "I_g0"), (RUNS, "I_g0"), (FITS, "W_g60")):
            p = smoke(prereg, (name,), 1, 5)
            self.assertTrue(prereg["status"].startswith("FROZEN"))
            for status in ("DRAFT: not frozen", "DRAFT", ""):
                with self.assertRaisesRegex(SystemExit, "not frozen"):
                    S.run({**p, "status": status}, 0, 1)

    def test_hashed_files_hold_the_fit_code(self):
        """Every module of core/ that a run of the tool loads, in a fresh process, and the applicability table."""
        code = ("import contextlib, io, json, sys\n"
                "sys.path[:0] = [sys.argv[1], sys.argv[1] + '/skills/hep-statistics/scripts']\n"
                "import resonance_search\n"
                "with contextlib.redirect_stdout(io.StringIO()):\n"
                "    resonance_search.main(sys.argv[2:])\n"
                "print(json.dumps([m.__file__ for n, m in sys.modules.items() if n.split('.')[0] == 'core'\n"
                "                  and getattr(m, '__file__', None)]))\n")
        with tempfile.TemporaryDirectory() as work:
            doc = Path(work) / "in.json"
            doc.write_text(json.dumps(S.draw(smoke(COVERAGE, ("K_nb1",), 1, 5), 0, 0)), encoding="utf-8")
            done = subprocess.run([sys.executable, "-B", "-c", code, str(ROOT), "interference-interval", "--input",
                                   str(doc), "--construction", "fc", "--toys", "2", "--seed", "999801", "--points", "3",
                                   "--ensemble", COVERAGE["ensemble"]], capture_output=True, text=True, timeout=300)
        self.assertEqual(done.returncode, 0, done.stderr[-500:])
        loaded = {str(Path(f).resolve().relative_to(ROOT)) for f in json.loads(done.stdout)}
        self.assertIn("core/stats/tail_estimation.py", loaded)
        loaded -= {"core/stats/scaled_fit.py", "core/stats/minima.py"}          # added after these plans were frozen
        for p in (COVERAGE, RUNS, FITS):
            self.assertLessEqual({*loaded, "core/stats/applicability_table.json",
                                  "skills/hep-statistics/scripts/resonance_search.py"}, set(p["tool_sha256"]))

    def test_high_count_fit_check(self):
        """Many events and a wide g_range: the data fits agree with the own minimizer; no construction is run."""
        p = smoke(FITS, tuple(c["name"] for c in FITS["configurations"]), 2, 0)
        p["check_toys"] = 2
        out = S.run(p, 0, p["items"])
        self.assertEqual(S.verdict(p, out)["verdict"], "fits-agree", out)
        self.assertEqual(sum(v for k, v in out.items() if k.endswith("_checked")), p["items"])
        out["H_nb1_checked"] -= 1
        self.assertEqual(S.verdict(p, out)["verdict"], "inconclusive")
        out["H_nb1_check_data_failed"] += 1
        self.assertEqual(S.verdict(p, out)["verdict"], "FAIL-fit-check")

    def test_unchecked_data_sets_are_counted(self):
        """A failed data fit and a g_true that the grid leaves out, inside and beyond the first check_toys."""
        p = smoke(COVERAGE, ("S_gp10",), 2, 5)
        p["check_toys"] = 1
        tool = S.F4._tool()
        bad = tool._intervals().Fit([0.0], 0.0, False, ["x"])
        out = S.empty(p)
        prob = mock.Mock(fit=lambda *_a, **_k: bad)
        with mock.patch.object(tool, "_bind", lambda *_a: (None, None, prob)):
            for i in (0, 1):
                S.coverage_item(p, i, out, tool)
        self.assertEqual([out[f"S_gp10_{x}"] for x in ("checked", "check_data_failed", "fc_observed_fit_failed")],
                         [0, 1, 2])
        out = S.empty(p)
        with mock.patch.object(tool, "_excluded", lambda *_a: [(0.5, 1.5)]):
            for i in (0, 1):
                S.coverage_item(p, i, out, tool)
        self.assertEqual([out[f"S_gp10_{x}"] for x in ("checked", "check_excluded", "cls_excluded")], [0, 1, 2])

    def test_independent_fit_check(self):
        """The tool agrees with the own minimizer without a nuisance, with each kind of nuisance and beyond the excluded
        interval; a fit in the wrong minimum is seen."""
        for name in ("J_nb1", "K_nb1", "L_nb1", "K_f1", "T_f0", "S_gp10"):
            p = smoke(COVERAGE, (name,), 3, 5)
            for j in range(3):
                doc, prob, glob, g = data_set(p, name, j)
                out = S.independent_check(p, doc, prob, glob, g)
                self.assertEqual({x for x, v in out.items() if v} - {"check_g"}, {"checked"}, (name, j))
        p = smoke(COVERAGE, ("J_f45",), 1, 5)
        doc, prob, glob, g = data_set(p, "J_f45")
        shallow = S.F4._tool()._intervals().Fit([0.65], glob.nll + 60.0, True)
        out = S.independent_check(p, doc, prob, shallow, g)
        self.assertEqual((out["check_worse"], out["check_lower"]), (1, 0))
        out = S.independent_check(p, doc, prob, glob, g)
        self.assertEqual((out["check_worse"], out["check_t"], out["check_failed"]), (0, 0, 0))

    def test_signal_nuisance_input(self):
        doc = S.tool_input(COVERAGE["cases"]["L"], [100] * 10, 2.0)
        plain = S.tool_input(COVERAGE["cases"]["J"], [100] * 10)
        self.assertEqual(doc["background"], plain["background"])
        self.assertAlmostEqual(doc["interference"][4] / plain["interference"][4], 1.02)
        self.assertAlmostEqual(doc["nuisances"][0]["width"], 0.01 / 1.02)
        self.assertEqual(doc["nuisances"][0]["applies_to"], "signal")

    def test_a_failure_of_one_method_does_not_skip_the_other(self):
        from core.stats import intervals as iv
        p = smoke(COVERAGE, ("S_gp10",), 1, 5)
        with mock.patch.object(iv, "neyman_grid", side_effect=iv.FitFailed("x")):
            out = S.run(p, 0, 1)
        self.assertEqual(out["S_gp10_fc_observed_fit_failed"], 1)
        self.assertEqual(sum(out[f"S_gp10_cls_{x}"] for x in S.LOST if x != "unresolved"), 0)

    def test_run_failures_are_counted_by_reason(self):
        p = smoke(RUNS, ("I_g0",), 1, 4)
        tool = S.F4._tool()

        def printed(doc, code):
            def main(_argv):
                print(json.dumps(doc))
                return code
            return main
        for doc, code, field in (({"status": "rejected"}, 2, "rejected"), ({"status": "failed"}, 1, "data_fit_failed"),
                                 ({"status": "incomplete", "failed_toys": 3, "incomplete_reasons":
                                   ["toy-fits-failed", "cls-unresolved"]}, 3, "toy_fits_failed"),
                                 ({"status": "incomplete", "failed_toys": 0, "incomplete_reasons":
                                   ["cls-unresolved"]}, 3, "unresolved_only"),
                                 ({"status": "ok", "failed_toys": 0}, 0, "ok")):
            out = S.empty(p)
            with mock.patch.object(tool, "main", printed(doc, code)):
                S.completeness_item(p, 1, out, tool)
            self.assertEqual(out[f"I_g0_cls_{field}"], 1, field)
            self.assertEqual(out["I_g0_cls_fit_incomplete"], int(field not in ("ok", "unresolved_only")), field)

    def test_unresolved_cls_values_are_reported(self):
        p = smoke(RUNS, ("J_f45",), 1, 4)
        tool = S.F4._tool()
        rows = [{"g": g} for g in (-2.0, 0.0, 4.3, 4.475, 4.65)]
        for lost, near in (([-2.0, 0.0], 0), ([0.0, 4.475], 1)):
            doc = {"status": "incomplete", "failed_toys": 0, "incomplete_reasons": ["cls-unresolved"], "rows": rows,
                   "unresolved_g": lost}
            out = S.empty(p)
            with mock.patch.object(tool, "main", lambda _a, _d=doc: print(json.dumps(_d)) or 3):
                S.completeness_item(p, 1, out, tool)
            self.assertEqual([out[f"J_f45_cls_{x}"] for x in ("unresolved_values", "unresolved_at_truth",
                                                              "unresolved_only", "fit_incomplete")], [2, near, 1, 0])

    def test_left_out_share(self):
        r = S.left_out_share(COVERAGE, "J", 0.1, 1.0, 20000, 999801)
        self.assertAlmostEqual(r["exact"], 0.3296, delta=1e-4)
        self.assertAlmostEqual(r["left_out"] / r["draws"], r["exact"], delta=0.015)


class Verdicts(unittest.TestCase):
    def counts(self, **change):
        n = COVERAGE["toys_per_configuration"]
        out = S.empty(COVERAGE)
        for c in COVERAGE["configurations"]:
            out.update({f"{c['name']}_toys": n, f"{c['name']}_fc_covered": round(0.95 * n),
                        f"{c['name']}_cls_covered": round(0.97 * n), f"{c['name']}_checked": COVERAGE["check_toys"]})
        out.update(change)
        return S.verdict(COVERAGE, out)

    def test_pass_over_and_short(self):
        self.assertEqual(self.counts()["verdict"], "PASS")
        self.assertEqual(self.counts(I_g0_cls_covered=2140)["verdict"], "PASS")
        self.assertEqual(self.counts(I_g0_fc_covered=2130)["verdict"], "PASS-FC-over-covers")
        self.assertEqual(self.counts(I_g0_toys=2139)["verdict"], "inconclusive")

    def test_undefined_complete_run_coverage_is_not_coverage(self):
        for lost, covered in ((2140, 0), (2139, 0), (1740, 100)):   # none, one, 400 complete runs
            r = self.counts(J_nb1_fc_covered=covered, J_nb1_fc_toy_fits_failed=lost)
            self.assertEqual((r["verdict"], r["classes"]["no-estimate"], r["classes"]["coverage"]),
                             ("FAIL-no-estimate", ["J_nb1/fc"], []))

    def test_incomplete_and_coverage(self):
        r = self.counts(J_nb3_cls_covered=1660, J_nb3_cls_unresolved=400)      # 1660 / 1740 = 0.954
        self.assertEqual((r["verdict"], r["classes"]["incomplete"]), ("FAIL-incomplete", ["J_nb3/cls"]))
        r = self.counts(J_nb3_cls_covered=1500, J_nb3_cls_unresolved=400)      # 1500 / 1740 = 0.862
        self.assertEqual((r["verdict"], r["classes"]["coverage"]), ("FAIL-coverage", ["J_nb3/cls"]))
        r = self.counts(J_nb3_cls_covered=1500, J_nb1_fc_covered=0, J_nb1_fc_error=2140)
        self.assertEqual(r["verdict"], "FAIL-coverage")                        # precedence
        self.assertEqual(self.counts(I_g0_fc_covered=2001)["verdict"], "PASS")   # 0.93505
        self.assertEqual(self.counts(I_g0_fc_covered=2000)["verdict"], "FAIL-coverage")

    def test_fit_check_fails_the_study(self):
        for field in S.CHECK_FAILS:
            done = {"T_f0_checked": 199} if field == "check_data_failed" else {}
            r = self.counts(**{f"T_f0_{field}": 1, "J_nb3_cls_covered": 1500, **done})
            self.assertEqual((r["verdict"], r["fit_check_failed"]), ("FAIL-fit-check", ["T_f0"]))
        self.assertEqual(self.counts(T_f0_check_g=3, T_f0_check_lower=1)["verdict"], "PASS")

    def test_no_pass_without_the_fit_check(self):
        """Every one of the check_toys data sets is compared, left out by the grid, or a failed data fit."""
        r = self.counts(**{f"{c['name']}_checked": 0 for c in COVERAGE["configurations"]})
        self.assertEqual((r["verdict"], len(r["fit_check_short"])), ("inconclusive", 17))
        r = self.counts(I_g0_checked=199)
        self.assertEqual((r["verdict"], r["fit_check_short"]), ("inconclusive", ["I_g0"]))
        self.assertEqual(self.counts(K_nb1_checked=199, K_nb1_check_excluded=1)["verdict"], "PASS")
        r = self.counts(I_g0_checked=180, I_g0_check_data_failed=20)
        self.assertEqual((r["verdict"], r["fit_check_failed"], r["fit_check_short"]), ("FAIL-fit-check", ["I_g0"], []))

    def test_a_proven_failure_outranks_missing_data(self):
        gone = {"I_g0_toys": 2100, "J_gm2_checked": 150, "K_g0_checked": 150, "K_g0_check_excluded": 50}
        r = self.counts(**gone)
        self.assertEqual((r["verdict"], r["short"], r["fit_check_short"], r["fit_check_left_out"]),
                         ("inconclusive", ["I_g0"], ["J_gm2"], ["K_g0"]))
        self.assertEqual(self.counts(**gone, T_f0_check_worse=1)["verdict"], "FAIL-fit-check")
        self.assertEqual(self.counts(**gone, J_gm2_check_t=1)["verdict"], "FAIL-fit-check")     # in a short one too
        self.assertEqual(self.counts(**gone, J_nb3_cls_covered=1500)["verdict"], "FAIL-coverage")
        lost = {"J_nb1_fc_covered": 0, "J_nb1_fc_toy_fits_failed": 2140}
        self.assertEqual(self.counts(**gone, **lost)["verdict"], "FAIL-no-estimate")
        for name in ("I_g0", "J_gm2", "K_g0"):                          # an open configuration proves no under-coverage
            r = self.counts(**gone, **{f"{name}_fc_covered": 1500})
            self.assertEqual((r["verdict"], r["classes"]["coverage"]), ("inconclusive", [f"{name}/fc"]))
        fits = S.empty(FITS)
        fits.update({"H_nb1_toys": 40, "H_nb1_checked": 39, "H_nb1_check_data_failed": 1})
        self.assertEqual(S.verdict(FITS, fits)["verdict"], "FAIL-fit-check")
        self.assertEqual(S.verdict(FITS, {**fits, "H_nb1_check_data_failed": 0})["verdict"], "inconclusive")
        runs = S.empty(RUNS)
        self.assertEqual(S.verdict(RUNS, runs)["verdict"], "inconclusive")
        runs.update({"K_nb1_fc_runs": 20, "K_nb1_fc_fit_incomplete": 4})
        self.assertEqual(S.verdict(RUNS, runs)["verdict"], "inconclusive")
        self.assertEqual(S.verdict(RUNS, {**runs, "K_nb1_fc_fit_incomplete": 5})["verdict"], "FAIL-fit-incomplete")
        twice = {**runs, "K_nb1_fc_runs": 520, "K_nb1_fc_fit_incomplete": 6}                # merged twice: no proof
        self.assertEqual(S.verdict(RUNS, twice)["verdict"], "inconclusive")

    def test_many_left_out_data_sets_are_no_pass(self):
        """More than 5% of the check_toys data sets left out by the grid: too few comparisons, inconclusive."""
        for prereg in (COVERAGE, FITS):
            self.assertEqual((prereg["check_toys"], prereg["check_excluded_max"]), (200, 10))
        self.assertEqual(self.counts(K_nb1_checked=190, K_nb1_check_excluded=10)["verdict"], "PASS")
        r = self.counts(K_nb1_checked=189, K_nb1_check_excluded=11)
        self.assertEqual((r["verdict"], r["fit_check_left_out"], r["fit_check_short"]), ("inconclusive", ["K_nb1"], []))
        fits = S.empty(FITS)
        fits.update({f"{c['name']}_{x}": 200 for c in FITS["configurations"] for x in ("toys", "checked")})
        self.assertEqual(S.verdict(FITS, fits)["verdict"], "fits-agree")
        r = S.verdict(FITS, {**fits, "N_f45_checked": 189, "N_f45_check_excluded": 11})
        self.assertEqual((r["verdict"], r["fit_check_left_out"]), ("inconclusive", ["N_f45"]))

    def test_run_completeness(self):
        base = S.empty(RUNS)
        base.update({k: RUNS["toys_per_configuration"] for k in base if k.endswith("_runs")})
        self.assertEqual(S.verdict(RUNS, base)["verdict"], "fit-complete")
        r = S.verdict(RUNS, {**base, "J_nb1_cls_unresolved_only": 195})
        self.assertEqual((r["verdict"], r["cls_unresolved_share"]["J_nb1/cls"]), ("fit-complete", 0.75))
        self.assertEqual(S.verdict(RUNS, {**base, "J_nb1_cls_fit_incomplete": 4})["verdict"], "fit-complete")
        r = S.verdict(RUNS, {**base, "J_nb1_cls_fit_incomplete": 5})
        self.assertEqual((r["verdict"], r["fit_incomplete"]), ("FAIL-fit-incomplete", ["J_nb1/cls"]))
        self.assertEqual(S.verdict(RUNS, {**base, "K_nb1_fc_runs": 259})["verdict"], "inconclusive")


class Preregistrations(unittest.TestCase):
    def test_script_hashes(self):
        for p in (COVERAGE, RUNS, FITS):
            for name, want in {p["script"]: p["script_sha256"], **p["base_script_sha256"]}.items():
                self.assertEqual(hashlib.sha256((STUDY / name).read_bytes()).hexdigest(), want, name)

    def test_items_and_sizes(self):
        for p in (COVERAGE, RUNS, FITS):
            self.assertEqual(p["items"], S.n_items(p))
            self.assertEqual(p["items"] % p["chunk_size"], 0)
        self.assertEqual((RUNS["chunk_size"], RUNS["items"] // RUNS["chunk_size"]), (7, 520))
        names = [RUNS["configurations"][q // 2]["name"] for q in RUNS["run_order"]]
        self.assertEqual(sorted(RUNS["run_order"]), list(range(14)))        # every run type once per pseudo-experiment
        for half in (names[:7], names[7:]):                                 # the slow cases K and L in every chunk
            self.assertEqual((half.count("K_nb1"), half.count("L_nb1")), (1, 1))
        sz = S.sizing(RUNS)
        self.assertEqual((sz["m"], sz["allowed_fit_incomplete"]), (14, 4))
        self.assertGreaterEqual(COVERAGE["toys_per_configuration"], S.sizing(COVERAGE)["n_min"])

    @unittest.skipUnless(HAVE_NUMPY, "the regime derivation binds the tool's model (NumPy)")
    def test_truths_and_exclusion(self):
        for p in (COVERAGE, RUNS, FITS):
            d = S.derive(p)
            for c in p["configurations"]:
                self.assertAlmostEqual(c["g_true"], d["truths"][c["name"]], delta=1e-9, msg=c["name"])
                self.assertLess(d["configurations"][c["name"]]["excluded_probability"], 0.001)
        d = S.derive(COVERAGE)
        gaps = d["configurations"]["I_g15"]["bound_distance_sigma_g"]
        self.assertAlmostEqual(gaps, 0.293, delta=0.001)

    def test_a_truth_beyond_the_excluded_interval(self):
        """Both studies hold data that only the far-minimum fit describes; every truth is an allowed g."""
        tool = S.F4._tool()
        for p in (COVERAGE, RUNS, FITS):
            far = 0
            for c in p["configurations"]:
                b, s, i, _w = S.F4.shapes(p["cases"][c["case"]])
                cut = tool._excluded(b, s, i, *p["cases"][c["case"]]["g_range"])
                self.assertFalse(any(lo < c["g_true"] < hi for lo, hi in cut), c["name"])
                far += any(0.0 < hi < c["g_true"] for _lo, hi in cut)
            self.assertGreaterEqual(far, 2, p["study"])

    def test_seed_ranges_are_free(self):
        own = {}
        for p in (COVERAGE, RUNS, FITS):
            lo, hi = p["seed_range"]
            k = len(p["configurations"])
            names = [x for x in ("seed_outer", "seed_fc", "seed_cls") if x in p]
            bases = [p[x] + i for x in names for i in range(k)]
            self.assertEqual(len(set(bases)), len(names) * k)
            self.assertTrue(all(lo <= b <= hi for b in bases))
            own[p["study"]] = (lo, hi)
        spans = sorted(own.values())
        self.assertTrue(all(b < c for (_a, b), (c, _d) in zip(spans, spans[1:])))
        for path in STUDIES.glob("**/*.prereg.json"):
            if path.parent == STUDY:
                continue
            for number in map(int, re.findall(r"\b\d{9}\b", path.read_text(encoding="utf-8"))):
                self.assertFalse(any(lo <= number <= hi for lo, hi in own.values()), (path.name, number))


if __name__ == "__main__":
    unittest.main()
