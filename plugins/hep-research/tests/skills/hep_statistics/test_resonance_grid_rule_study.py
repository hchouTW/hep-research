"""hep-statistics FUP6-DOM8: the runner docs/dev/hep-statistics-plan/studies/FUP6-DOM8/grid_rule_coverage.py at small N,
on copies of the preregistration with seeds outside its streams (9995xx): restart, split into tasks, refusals, the data
of a truth, one decision against a whole run of the command line, and verdicts on made-up lines. These tests never claim
the acceptance criterion."""
import copy
import importlib.util
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True

STUDY = ROOT / "docs" / "dev" / "hep-statistics-plan" / "studies" / "FUP6-DOM8"
PREREG = json.loads((STUDY / "grid_rule_coverage.prereg.json").read_text(encoding="utf-8"))
_spec = importlib.util.spec_from_file_location("fup6_dom8_grid_rule_coverage", STUDY / "grid_rule_coverage.py")
S = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(S)
try:
    import numpy as np
    import scipy  # noqa: F401
    HAVE_NUMPY = True
except ImportError:
    HAVE_NUMPY = False


def small(names, data_sets=2, toys=3, **more):
    p = copy.deepcopy(PREREG)
    p["truths"] = [t for t in p["truths"] if t["name"] in names]
    p.update(status="FROZEN: small copy", data_sets_per_truth=data_sets, toys=toys, checked_data_sets=1,
             grid_runs_per_truth=1, grid_points=5, seed_data=999501, seed_fc=999601, seed_cls=999701, **more)
    p["tool_sha256"] = {f: S.sha256(ROOT / f) for f in p["tool_sha256"]}
    p["script_sha256"] = {f: S.sha256(STUDY / f) for f in p["script_sha256"]}
    return p


@unittest.skipUnless(HAVE_NUMPY, "the tool's interval constructions need NumPy and SciPy")
class Runs(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.work = Path(folder.name)

    def lines(self, name):
        return S.read_lines(self.work / name)[0]

    def test_restart_and_split(self):
        """A file cut in the middle of a line is continued to the same bytes; two tasks give the items of one."""
        p = small(("w10_near1_up", "fixed_up1_near1"))
        self.assertEqual(S.n_items(p), 6)
        S.run(p, 0, 4, self.work / "whole")
        whole = (self.work / "whole").read_bytes()
        ends = [m.end() for m in re.finditer(b"\n", whole)]
        for cut, left in ((ends[0] - 5, 4), (ends[2] + 7, 2), (ends[3], 1), (len(whole), 0)):
            (self.work / "cut").write_bytes(whole[:cut])
            self.assertEqual(S.run(p, 0, 4, self.work / "cut"), left)
            self.assertEqual((self.work / "cut").read_bytes(), whole)
        S.run(p, 0, 1, self.work / "a")
        S.run(p, 1, 4, self.work / "b")
        self.assertEqual(self.lines("a")[1:] + self.lines("b")[1:], self.lines("whole")[1:])

    def test_refusals(self):
        p = small(("control",))
        out = self.work / "out"
        for status in ("DRAFT", ""):
            with self.assertRaisesRegex(SystemExit, "not frozen"):
                S.run({**p, "status": status}, 0, 1, out)
        for field in ("tool_sha256", "script_sha256"):
            for name in p[field]:
                with self.assertRaisesRegex(SystemExit, re.escape(name) + ".*|nothing was run: .*" + Path(name).name):
                    S.run({**p, field: {**p[field], name: "0" * 64}}, 0, 1, out)
        self.assertFalse(out.exists())
        with self.assertRaisesRegex(SystemExit, "outside"):
            S.run(p, 0, S.n_items(p) + 1, out)
        S.run(p, 0, 1, out)
        for q, stop in (({**p, "toys": 4}, 1), (p, 2)):
            with self.assertRaisesRegex(SystemExit, "another preregistration or range"):
                S.run(q, 0, stop, out)

    def test_whole_run_prints_the_point_decision(self):
        """The command line takes the decision of point_result at g_true, here at a g excluded at nominal nuisances."""
        p = small(("fixed_up1_near1",), data_sets=0, toys=19)
        row = S.item(p, 0)
        self.assertEqual((row["kind"], row["excluded"]), ("grid", 1))
        for m in S.METHODS:
            self.assertIn(row[f"{m}_printed"], ("contains", "leaves-out"))
            self.assertTrue(S.grid_agrees(row, m), row)

    def test_data_of_a_truth(self):
        """At the pull of the truth the input of every data set has the true yields; the pull is standard normal."""
        p = small([t["name"] for t in PREREG["truths"]])
        for k, t in enumerate(p["truths"]):
            true = S.yields(p, t)
            pulls = []
            for j in range(40):
                doc = S.draw(p, k, j)
                self.assertEqual(doc, S.draw(p, k, j))
                if t["data"] == "fixed":
                    self.assertEqual({**doc, "observed": 0}, {**S.yields(p, t, t["theta_true"]), "observed": 0})
                    self.assertEqual(doc["background"], p["cases"][t["case"]]["background"])
                    continue
                key = "background" if t["nuisance"] == "background" else "signal"
                ratio = true[key][0] / doc[key][0]
                pulls.append(next(x for x in np.linspace(-6, 6, 120001) if S.F5._response(x, t["width"]) >= ratio)
                             if j < 2 else 0.0)
                for y in ("background", "signal", "interference"):
                    f = ratio if (y == "background") == (key == "background") else 1.0
                    np.testing.assert_allclose(np.array(doc[y]) * f, true[y], rtol=1e-12)
            self.assertLess(max(map(abs, pulls), default=0.0), 5.0)


@unittest.skipUnless(HAVE_NUMPY, "the criteria need SciPy")
class Criteria(unittest.TestCase):
    def test_committed_numbers(self):
        self.assertEqual(S.derive(PREREG), PREREG["criteria"])
        for t in PREREG["truths"]:
            self.assertAlmostEqual(S.g_of_rule(PREREG, t), t["g_true"], places=9)
        self.assertEqual(S.n_items(PREREG), PREREG["items"])
        self.assertLessEqual(PREREG["criteria"]["family_error_rate_at_most"], 0.05)
        for cl in {t["cl"] for t in PREREG["truths"]}:
            x = (1.0 - cl) * (PREREG["toys"] + 1)
            self.assertAlmostEqual(x, round(x), places=9)

    def test_least_covered_is_the_binomial_quantile(self):
        """Against a sum of the exact probabilities."""
        from fractions import Fraction
        from math import comb
        n, cl, alpha = 60, Fraction(19, 20), Fraction(1, 100)
        c, total = 0, Fraction(0)
        while total + comb(n, c) * cl ** c * (1 - cl) ** (n - c) <= alpha:
            total += comb(n, c) * cl ** c * (1 - cl) ** (n - c)
            c += 1
        self.assertEqual(S.least_covered(n, 0.95, 0.01), c)

    def test_tasks_cover_every_item_once(self):
        text = (STUDY / "grid_rule_coverage.sbatch").read_text(encoding="utf-8")
        v = {k: int(re.search(rf"\b{k}=(\d+)", text)[1]) for k in ("POINT_ITEMS", "POINT_CHUNK", "GRID_ITEMS",
                                                                    "GRID_CHUNK")}
        self.assertEqual((v["POINT_ITEMS"], v["POINT_ITEMS"] + v["GRID_ITEMS"]), (S.point_items(PREREG), PREREG["items"]))
        points = -(-v["POINT_ITEMS"] // v["POINT_CHUNK"])
        tasks = points - (-v["GRID_ITEMS"] // v["GRID_CHUNK"])
        self.assertEqual(tasks, PREREG["tasks"]["number"])
        self.assertIn(f"--array=0,{points} ", text)
        self.assertRegex(text, rf"--array=1-{points - 1},{points + 1}-{tasks - 1}%\d+ ")
        h, m, s = map(int, re.search(r"--time=(\d+):(\d+):(\d+)", text).groups())
        self.assertLess(tasks * (h + m / 60 + s / 3600), 600.0)
        for node in ("06", "07", "08", "09", "23"):
            self.assertIn(f"hpa-wn{node}", re.search(r"--exclude=(\S+)", text)[1])


@unittest.skipUnless(HAVE_NUMPY, "the criteria need SciPy")
class Verdicts(unittest.TestCase):
    def made_up(self, lost=None, answer="rejected", change=None):
        """One file with every item: truth -> number of data sets that are not covered, for both methods."""
        rows = [S.header(PREREG)]
        n_truths, first = len(PREREG["truths"]), S.point_items(PREREG)
        for i in range(PREREG["items"]):
            j, k = divmod(i if i < first else i - first, n_truths)
            name = PREREG["truths"][k]["name"]
            got = answer if i < first and j < (lost or {}).get(name, 0) else "covered"
            row = {"i": i, "truth": name, "excluded": 0, "on_bound": 0, "tool_toys": 0, "fc": got, "cls": got}
            row.update({"kind": "point"} if i < first else
                       {"kind": "grid", "fc_printed": "contains", "cls_printed": "contains"})
            rows.append(row)
        for i, fields in (change or {}).items():
            rows[i + 1].update(fields)
        return rows

    def test_threshold(self):
        n = PREREG["data_sets_per_truth"]
        for name in ("w01_near03", "w10_near1_cl99"):
            cl = next(t["cl"] for t in PREREG["truths"] if t["name"] == name)
            most = n - PREREG["criteria"]["per_truth"][str(cl)]["least_covered"]
            self.assertEqual(S.verdict(PREREG, [self.made_up({name: most})])["verdict"], "PASS")
            for answer in S.ANSWERS[1:]:
                res = S.verdict(PREREG, [self.made_up({name: most + 1}, answer)])
                self.assertEqual((res["verdict"], len(res["failures"])), ("FAIL", 2), answer)
                self.assertEqual(res["truths"][name]["fc"][answer], most + 1)

    def test_overall(self):
        """A small loss everywhere passes every truth and fails the sum."""
        whole = PREREG["criteria"]["overall"]
        each = (whole["of"] - whole["least_covered"]) // whole["truths"]
        names = [t["name"] for t in PREREG["truths"] if t["cl"] == PREREG["overall_cl"]]
        self.assertEqual(S.verdict(PREREG, [self.made_up(dict.fromkeys(names, each))])["verdict"], "PASS")
        res = S.verdict(PREREG, [self.made_up(dict.fromkeys(names, each + 1))])
        self.assertEqual([f.split(":")[0] for f in res["failures"]], ["overall fc", "overall cls"])

    def test_other_failures(self):
        first = S.point_items(PREREG)
        for change in ({0: {"check_t": 1}}, {3: {"check_data_failed": 1}}, {first: {"fc_printed": "leaves-out"}},
                       {first: {"cls_printed": "no-interval"}}, {first + 1: {"cls": "rejected"}}):
            self.assertEqual(S.verdict(PREREG, [self.made_up(change=change)])["verdict"], "FAIL", change)
        same = {first: {"cls": "rejected", "cls_printed": "leaves-out"}}
        self.assertEqual(S.verdict(PREREG, [self.made_up(change=same)])["verdict"], "PASS")

    def test_incomplete(self):
        rows = self.made_up()
        self.assertEqual(S.verdict(PREREG, [rows[:-1]])["verdict"], "INCONCLUSIVE")
        self.assertEqual(S.verdict(PREREG, [rows, [rows[0], rows[5]]])["repeated_items"], 1)
        self.assertEqual(S.verdict(PREREG, [rows, [rows[0], rows[5]]])["verdict"], "INCONCLUSIVE")
        other = [{**rows[0], "prereg_sha256": "0"}, *rows[1:]]
        self.assertEqual(S.verdict(PREREG, [other])["verdict"], "INCONCLUSIVE")
        lost = self.made_up({"control": 400})
        self.assertEqual(S.verdict(PREREG, [lost[:20000]])["verdict"], "FAIL")


if __name__ == "__main__":
    unittest.main()
