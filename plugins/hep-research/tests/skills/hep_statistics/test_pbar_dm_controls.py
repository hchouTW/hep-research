"""cr-flux-fits P2: the transport-prior refusal (P2-1), the loop limits (P2-4) and the run cap (P2-5) of the p-bar/p
dark-matter search, with mock providers and fits only (no provider run).

P2-1: examples/pbar-dm-search/transport_prior_check.py accepts each family's full F1C-R16 transport block (route M;
the Sigma_T blocks of P2's design p2-bg-design-1, written below) or a joint fit, and refuses a covariance that lacks a
constrained coordinate, one that lacks its off-diagonal terms, and a Gaussian on delta alone.
P2-4 and P2-5: examples/pbar-dm-search/scan_limits.py with providers whose fits always fail, and with tiny caps in the
basis branch and in the fallback branch; a derived budget above 5000 is refused unless the recorded maintainer cap
(run-cap.json, escalation 76) covers it.
"""
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
EXAMPLE = PLUGIN / "examples" / "pbar-dm-search"
if str(EXAMPLE) not in sys.path:
    sys.path.insert(0, str(EXAMPLE))

try:
    import numpy as np
    HAVE_NUMPY = True
except ImportError:  # pragma: no cover
    HAVE_NUMPY = False

import scan_limits as sl  # noqa: E402

# inv(fisher_full) blocks over the constrained transport coordinates of the F1C records r16-BIG-6 and r17-SLIM-final
# (P2 design record p2-bg-design-1, Sigma_T; the same numbers as the records' fisher_full)
SIGMA_T = {
    "BIG": [[0.07310857981403303, -0.01104354656066681, -1.4637310797007843, 0.008436792937116131, -0.03599743533161552],
            [-0.011043546560666856, 0.0017455706303691615, 0.22339655110011705, -0.001132948265372251,
             0.0040598886093755684],
            [-1.4637310797007832, 0.22339655110011583, 34.88608119125262, -0.1415486089030718, 1.2339174081609408],
            [0.008436792937115885, -0.0011329482653722038, -0.14154860890306584, 0.03264861796354823,
             0.00855762124824219],
            [-0.035997435331613606, 0.004059888609375249, 1.2339174081608992, 0.008557621248242315,
             0.12771721888239926]],
    "SLIM": [[0.007558704313861594, -0.0007849849104449179, -0.0002588081572561774, 0.0028896361079081096],
             [-0.0007849849104449178, 0.0001058161569497451, 1.0633262064356726e-05, -0.0003172126885067127],
             [-0.0002588081572561886, 1.063326206435797e-05, 0.011413030779427758, 0.0034729808996083094],
             [0.0028896361079081153, -0.0003172126885067132, 0.0034729808996083102, 0.0092766523835722]],
}


@unittest.skipUnless(HAVE_NUMPY, "numpy is needed")
class TransportPriorRefusal(unittest.TestCase):
    """P2-1: transport enters through the full covariance or the joint fit; a Gaussian on delta alone is refused."""

    @classmethod
    def setUpClass(cls):
        import transport_prior_check as tpc
        cls.tpc = tpc

    def full(self, family):
        return {"kind": "covariance", "family": family, "coordinates": list(self.tpc.FAMILIES[family]["constrained"]),
                "matrix": copy.deepcopy(SIGMA_T[family]), "source": "F1C-R16 Fisher block"}

    def test_families_and_d_t(self):
        self.assertEqual(self.tpc.d_transport("BIG"), 6)
        self.assertEqual(self.tpc.d_transport("SLIM"), 4)

    def test_full_block_accepted(self):
        for fam in ("BIG", "SLIM"):
            with self.subTest(family=fam):
                prior = self.full(fam)
                self.assertEqual(self.tpc.transport_prior_problems(prior), [])
                self.assertIs(self.tpc.require_transport_prior(prior, reference=self.full(fam)), prior)
                # coordinate order does not matter, the reference comparison permutes
                order = list(reversed(range(len(prior["coordinates"]))))
                perm = dict(prior, coordinates=[prior["coordinates"][i] for i in order],
                            matrix=[[prior["matrix"][i][j] for j in order] for i in order])
                self.assertEqual(self.tpc.transport_prior_problems(perm, reference=self.full(fam)), [])

    def test_reference_from_fisher_full(self):
        cov = np.asarray(SIGMA_T["BIG"])
        coords = ["phi_2011_2016_gv"] + self.tpc.FAMILIES["BIG"]["constrained"] + ["V_A_kms"]
        big = np.eye(len(coords)) * 0.5
        big[1:6, 1:6] = cov
        big[1:6, 0] = big[0, 1:6] = 0.01
        fisher = {"coordinates": coords, "matrix": np.linalg.inv(big).tolist()}
        ref = self.tpc.covariance_from_fisher_full(fisher, "BIG")
        np.testing.assert_allclose(ref["matrix"], cov, rtol=1e-8, atol=1e-12)
        self.assertEqual(self.tpc.transport_prior_problems(self.full("BIG"), reference=ref), [])

    def test_missing_constrained_coordinate_refused(self):
        for fam in ("BIG", "SLIM"):
            for drop in self.tpc.FAMILIES[fam]["constrained"]:
                with self.subTest(family=fam, dropped=drop):
                    prior = self.full(fam)
                    k = prior["coordinates"].index(drop)
                    keep = [i for i in range(len(prior["coordinates"])) if i != k]
                    prior["coordinates"] = [prior["coordinates"][i] for i in keep]
                    prior["matrix"] = [[SIGMA_T[fam][i][j] for j in keep] for i in keep]
                    problems = self.tpc.transport_prior_problems(prior)
                    self.assertTrue(any("lacks constrained coordinates" in p and drop in p for p in problems),
                                    problems)
                    with self.assertRaises(self.tpc.TransportPriorRefused):
                        self.tpc.require_transport_prior(prior)

    def test_held_and_unknown_coordinates_refused(self):
        prior = self.full("BIG")
        prior["coordinates"].append("V_A_kms")
        prior["matrix"] = [row + [0.1] for row in prior["matrix"]] + [[0.1] * 5 + [1.88]]
        self.assertTrue(any("held" in p for p in self.tpc.transport_prior_problems(prior)))
        prior = self.full("SLIM")
        prior["coordinates"][2] = "L_kpc"
        self.assertTrue(any("not in family SLIM" in p for p in self.tpc.transport_prior_problems(prior)))

    def test_missing_off_diagonal_terms_refused(self):
        for fam in ("BIG", "SLIM"):
            n = len(SIGMA_T[fam])
            diag = self.full(fam)
            diag["matrix"] = [[SIGMA_T[fam][i][j] if i == j else 0.0 for j in range(n)] for i in range(n)]
            nulls = self.full(fam)
            nulls["matrix"] = [[SIGMA_T[fam][i][j] if i == j else None for j in range(n)] for i in range(n)]
            one = self.full(fam)
            one["matrix"][0][1] = one["matrix"][1][0] = 0.0
            for label, prior, needle in (("diagonal", diag, "all its off-diagonal terms"),
                                         ("nulls", nulls, "lacks off-diagonal terms"),
                                         ("one pair zeroed", one, "lacks off-diagonal terms")):
                with self.subTest(family=fam, case=label):
                    problems = self.tpc.transport_prior_problems(prior)
                    self.assertTrue(any(needle in p for p in problems), problems)
            # a sigma-only list of rows (no matrix) is refused too
            sig = {"kind": "covariance", "family": fam, "coordinates": self.full(fam)["coordinates"],
                   "matrix": [[SIGMA_T[fam][i][i]] for i in range(n)]}
            self.assertTrue(self.tpc.transport_prior_problems(sig))

    def test_altered_off_diagonal_against_reference_refused(self):
        prior = self.full("SLIM")
        prior["matrix"][1][2] = prior["matrix"][2][1] = 0.5 * SIGMA_T["SLIM"][1][2]  # non-zero but not F1C's
        self.assertEqual(self.tpc.transport_prior_problems(prior), [])  # positive definite, plausible by itself
        problems = self.tpc.transport_prior_problems(prior, reference=self.full("SLIM"))
        self.assertTrue(any("differs from the family's F1C reference block" in p for p in problems), problems)

    def test_gaussian_on_delta_alone_refused(self):
        sd = SIGMA_T["BIG"][1][1] ** 0.5
        forms = [
            {"kind": "gaussian", "family": "BIG", "parameter": "delta", "mean": 0.504, "sigma": sd},
            {"kind": "covariance", "family": "BIG", "coordinates": ["delta"], "matrix": [[SIGMA_T["BIG"][1][1]]]},
            {"kind": "covariance", "family": "SLIM", "coordinates": ["delta"], "matrix": [[SIGMA_T["SLIM"][1][1]]]},
            {"family": "SLIM", "sigmas": {"delta": 0.0103}},
        ]
        for prior in forms:
            with self.subTest(prior=prior):
                problems = self.tpc.transport_prior_problems(prior)
                self.assertEqual(len(problems), 1)
                self.assertIn("Gaussian on delta alone is refused", problems[0])
                with self.assertRaises(self.tpc.TransportPriorRefused):
                    self.tpc.require_transport_prior(prior)

    def test_joint_fit(self):
        ok = {"kind": "joint-fit", "family": "BIG", "free": self.tpc.FAMILIES["BIG"]["constrained"] + ["V_A_kms"]}
        self.assertEqual(self.tpc.transport_prior_problems(ok), [])
        only_delta = {"kind": "joint-fit", "family": "BIG", "free": ["delta"]}
        self.assertTrue(any("leaves constrained coordinates fixed" in p
                            for p in self.tpc.transport_prior_problems(only_delta)))

    def test_not_positive_definite_or_asymmetric_refused(self):
        prior = self.full("SLIM")
        prior["matrix"][0][1] = prior["matrix"][1][0] = 0.01  # |rho| >> 1
        self.assertTrue(any("positive definite" in p for p in self.tpc.transport_prior_problems(prior)))
        prior = self.full("SLIM")
        prior["matrix"][0][3] *= 1.1
        self.assertTrue(any("not symmetric" in p for p in self.tpc.transport_prior_problems(prior)))
        self.assertTrue(self.tpc.transport_prior_problems(dict(self.full("SLIM"), family="NOPE")))

    def test_cli(self):
        script = EXAMPLE / "transport_prior_check.py"
        with tempfile.TemporaryDirectory() as scratch:
            good, bad = Path(scratch) / "good.json", Path(scratch) / "bad.json"
            good.write_text(json.dumps(self.full("BIG")), encoding="utf-8")
            bad.write_text(json.dumps({"kind": "covariance", "family": "BIG", "coordinates": ["delta"],
                                       "matrix": [[0.0017]]}), encoding="utf-8")
            for path, code, status in ((good, 0, "passed"), (bad, 1, "rejected")):
                out = subprocess.run([sys.executable, str(script), str(path)], capture_output=True, text=True,
                                     timeout=120)
                self.assertEqual(out.returncode, code, out.stderr)
                self.assertEqual(json.loads(out.stdout)["status"], status)
            out = subprocess.run([sys.executable, str(script), str(Path(scratch) / "absent.json")], capture_output=True,
                                 text=True, timeout=120)
            self.assertEqual(out.returncode, 2)


class AlwaysFailingFits:
    """Mock provider whose fits never converge: counts every attempt."""

    def __init__(self):
        self.calls = []

    def fit(self, mass, attempt):
        self.calls.append((mass, attempt))
        raise sl.FitFailed("mock: no convergence")

    def toy(self, i):
        self.calls.append(("toy", i))
        raise sl.FitFailed("mock: toy fit failed")


class LoopLimits(unittest.TestCase):
    """P2-4: forced failures hit 'at most 5 restarts per mass point' and 'stop when more than 2% of toys fail'."""

    def test_limits_are_the_card_values(self):
        self.assertEqual(sl.MAX_RESTARTS_PER_MASS, 5)
        self.assertEqual(sl.MAX_FAILED_TOY_FRACTION, 0.02)

    def test_restart_cap_hit_and_reported(self):
        mock = AlwaysFailingFits()
        masses = [10.0, 100.0, 1000.0]
        rep = sl.scan_masses(mock.fit, masses)
        self.assertEqual(rep["status"], "limit-reached")
        self.assertEqual(rep["restart_cap_hit"], masses)
        for p in rep["points"]:
            self.assertEqual((p["status"], p["reason"], p["attempts"], p["restarts"]), ("failed", "restart-cap", 6, 5))
            self.assertIn("after 5 restarts", p["message"])
        self.assertEqual(len(mock.calls), 6 * len(masses))   # never a 7th attempt
        self.assertEqual(sorted({a for _, a in mock.calls}), [0, 1, 2, 3, 4, 5])

    def test_restart_succeeds_within_cap(self):
        rep = sl.fit_mass_point(lambda m, a: {"converged": a == 5, "t": 1.0}, 50.0)
        self.assertEqual((rep["status"], rep["restarts"]), ("ok", 5))
        rep = sl.fit_mass_point(lambda m, a: {"converged": a == 6}, 50.0)
        self.assertEqual(rep["reason"], "restart-cap")

    def test_toy_failure_limit_hit_and_reported(self):
        mock = AlwaysFailingFits()
        rep = sl.run_toys(mock.toy, n_toys=1000, t_observed=4.0)
        self.assertEqual((rep["status"], rep["reason"]), ("stopped", "toy-failure-limit"))
        self.assertEqual(rep["n_failed"], 21)            # the first count above 2% of 1000
        self.assertEqual(rep["n_run"], 21)
        self.assertEqual(len(mock.calls), 21)            # stopped there
        self.assertEqual(rep["p_conservative"], 1.0)     # failed toys count as exceeding
        self.assertIsNone(rep["p_failed_excluded"])      # nothing left once they are excluded
        self.assertIn("more than 2%", rep["message"])

    def test_failed_toys_counted_as_exceeding_and_excluded(self):
        # 200 toys, statistic i/200 * 2 (so 25 of the good ones exceed t_obs = 1.75), toys 3, 77, 150, 199 fail:
        # 4 = 2% of 200 is not more than 2%, so the loop completes
        fails = {3, 77, 150, 199}
        stat = (lambda i: None if i in fails else 2.0 * i / 200)
        rep = sl.run_toys(stat, n_toys=200, t_observed=1.75)
        self.assertEqual(rep["status"], "completed")
        exceed = sum(1 for i in range(200) if i not in fails and 2.0 * i / 200 >= 1.75)
        self.assertEqual(rep["n_exceeding"], exceed)
        self.assertAlmostEqual(rep["p_conservative"], (exceed + 4) / 200)
        self.assertAlmostEqual(rep["p_failed_excluded"], exceed / 196)
        # a fifth failure is more than 2%: stopped at that toy
        fails.add(180)
        rep = sl.run_toys(stat, n_toys=200, t_observed=1.75)
        self.assertEqual((rep["status"], rep["n_failed"], rep["n_run"]), ("stopped", 5, 200))
        fails.discard(199)
        rep = sl.run_toys(stat, n_toys=200, t_observed=1.75)
        self.assertEqual(rep["status"], "completed")


class MockProvider:
    """A provider that counts runs. Basis branch: n_basis runs per (point, halo), masses by linear combination."""

    n_basis = 3

    def __init__(self):
        self.runs = 0

    def background(self, point):
        self.runs += 1
        return {"pbar/p": [1e-4 * (1 + point)]}

    def basis(self, point, halo):
        self.runs += self.n_basis
        return [[float(point + j)] for j in range(self.n_basis)]

    def combine(self, basis, mass):
        return sum(b[0] for b in basis) / mass

    def dm_off(self, point, halo):
        self.runs += 1
        return 0.0

    def dm_on(self, point, halo, mass):
        self.runs += 1
        return 1.0 / mass


class RunCap(unittest.TestCase):
    """P2-5: a forced test reaches the approved run cap and stops with a report in both branches; a derived budget
    above the provisional 5000 is refused until the maintainer approves it."""

    POINTS, HALOS, MASSES = [0, 1, 2, 3], ["NFW", "Einasto"], [10.0, 100.0, 1000.0]

    def test_recorded_cap_cites_escalation_76(self):
        rec = sl.load_run_cap()
        self.assertEqual(rec["provisional_cap"], 5000)
        self.assertEqual(sl.approved_cap(rec), 5000)
        self.assertEqual(rec["approved_cap"]["approved_by"], "maintainer")
        self.assertIn("escalation 76", rec["approved_cap"]["source"])

    def test_cost_per_point(self):
        self.assertEqual(sl.runs_per_transport_point("basis", 2, 53, 3), 7)
        self.assertEqual(sl.runs_per_transport_point("fallback", 2, 3, None), 9)
        with self.assertRaises(ValueError):
            sl.runs_per_transport_point("other", 1, 1, 1)

    def test_cap_reached_and_stops_in_both_branches(self):
        for branch, per_point in (("basis", 7), ("fallback", 9)):
            with self.subTest(branch=branch):
                prov = MockProvider()
                cap = 6 + per_point + per_point // 2   # 6 used before, room for one and a half transport points
                budget = sl.RunBudget(cap, used=6)
                rep = sl.scan_transport_points(prov, self.POINTS, self.HALOS, self.MASSES, branch, budget,
                                               preflight=False)
                self.assertEqual(rep["status"], "stopped")
                self.assertTrue(rep["reason"].startswith("run-cap"))
                self.assertLessEqual(budget.used, cap)
                self.assertEqual(prov.runs, budget.used - 6)          # every run made was charged first
                self.assertEqual(rep["runs_used"], prov.runs)
                self.assertGreater(rep["not_done_runs"], 0)
                self.assertTrue(rep["refused_call"].startswith("point 1"))
                self.assertIn("point 0 background", rep["completed"])
                if branch == "basis":   # the whole mass grid of point 0 came from the basis, with no extra run
                    self.assertEqual(sum(k.startswith("0|") for k in rep["templates"]), 6)

    def test_preflight_blocks_before_any_run(self):
        for branch in sl.BRANCHES:
            with self.subTest(branch=branch):
                prov = MockProvider()
                budget = sl.RunBudget(20, used=6)
                rep = sl.scan_transport_points(prov, self.POINTS, self.HALOS, self.MASSES, branch, budget)
                self.assertEqual((rep["status"], rep["runs_used"], prov.runs, budget.used), ("blocked", 0, 0, 6))
                self.assertIn("past the cap", rep["reason"])

    def test_scan_inside_cap_completes(self):
        for branch, per_point in (("basis", 7), ("fallback", 9)):
            with self.subTest(branch=branch):
                prov = MockProvider()
                budget = sl.RunBudget(sl.approved_cap(sl.load_run_cap()), used=6)
                rep = sl.scan_transport_points(prov, self.POINTS, self.HALOS, self.MASSES, branch, budget)
                self.assertEqual((rep["status"], rep["runs_used"]), ("completed", 4 * per_point))
                self.assertEqual(len(rep["templates"]), 4 * 2 * 3)

    def test_derived_budget_above_5000_refused_until_approved(self):
        none = {"format": "pbar-dm-run-cap/1", "provisional_cap": 5000}
        self.assertEqual(sl.check_derived_budget(4869, none)["status"], "accepted")
        rep = sl.check_derived_budget(5001, none)
        self.assertEqual(rep["status"], "refused")
        self.assertIn("no maintainer-approved cap", rep["reason"])
        with self.assertRaises(sl.BudgetRefused):
            sl.require_derived_budget(9151, none)
        # a cap not approved by the maintainer, or citing no escalation answer, is no approval
        for bad in ({"runs": 9200, "approved_by": "orchestrator", "source": "escalation 76"},
                    {"runs": 9200, "approved_by": "maintainer", "source": "worker estimate"},
                    {"runs": "9200", "approved_by": "maintainer", "source": "escalation 76"}):
            with self.subTest(cap=bad):
                self.assertEqual(sl.check_derived_budget(9151, dict(none, approved_cap=bad))["status"], "refused")
        # the recorded answer to escalation 76 (cap 5000): option B's worst case passes, option A's does not
        rec = sl.load_run_cap()
        self.assertEqual(sl.check_derived_budget(4869, rec)["status"], "accepted")
        rep = sl.check_derived_budget(9151, rec)
        self.assertEqual(rep["status"], "refused")
        self.assertIn("above the maintainer-approved cap 5000", rep["reason"])
        # a later maintainer answer that raises the cap allows it
        raised = dict(rec, approved_cap=dict(rec["approved_cap"], runs=9200, source="escalation 99 (hypothetical)"))
        self.assertEqual(sl.require_derived_budget(9151, raised)["approved_cap"], 9200)

    def test_run_cap_record_validation(self):
        with tempfile.TemporaryDirectory() as scratch:
            path = Path(scratch) / "cap.json"
            path.write_text(json.dumps({"format": "pbar-dm-run-cap/1", "provisional_cap": 6000}), encoding="utf-8")
            with self.assertRaises(ValueError):
                sl.load_run_cap(path)


if __name__ == "__main__":
    unittest.main()
