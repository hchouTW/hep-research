"""M8: isotope_fraction.py. Oracles: the mass resolution from rigidity and velocity, (sigma_m/m)^2 = (sigma_R/R)^2 +
gamma^4 (sigma_beta/beta)^2, grows as gamma^2 when beta -> 1; known isotope fractions are recovered from a synthetic
data histogram; over 400 toys the fraction pulls have width 0.85-1.15 (slow tier); MC-only templates whose tails are
not validated on data give unvalidated; the result carries the template overlap, the shifts for the resolution
nuisances and a composition table spectrum_transform.py reads. Inputs are SYNTHETIC."""
import importlib.util
import json
import math
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
SCRIPT = PLUGIN / "skills" / "hep-measurement" / "scripts" / "isotope_fraction.py"
CONFIG = PLUGIN / "skills" / "hep-measurement" / "assets" / "isotope-fraction.example.json"
TRUE = {"7Be": 0.55, "9Be": 0.30, "10Be": 0.15}
try:
    import numpy as np
    HAVE_NUMPY = True
except ImportError:
    HAVE_NUMPY = False


def run(*args):
    p = subprocess.run([sys.executable, "-B", str(SCRIPT), *map(str, args)], capture_output=True, text=True, timeout=600)
    return p.returncode, (json.loads(p.stdout) if p.stdout.strip().startswith("{") else p.stdout + p.stderr)


def load():
    spec = importlib.util.spec_from_file_location("isotope_fraction", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Resolution(unittest.TestCase):
    def test_gamma_squared_growth(self):
        code, out = run("resolution", "--sigma-r-rel", "0", "--sigma-beta", "0.001", "--beta", "0.9", "0.99", "0.999")
        self.assertEqual(code, 0, out)
        for row in out["points"]:
            g = 1 / math.sqrt(1 - row["beta"] ** 2)
            self.assertAlmostEqual(row["sigma_m_over_m"], g * g * 0.001 / row["beta"], places=12)
        r = [p["sigma_m_over_m"] for p in out["points"]]
        self.assertGreater(r[2] / r[1], 9)  # gamma^2 grows about tenfold from 0.99 to 0.999


@unittest.skipUnless(HAVE_NUMPY, "isotope_fraction.py fit needs numpy")
class Fractions(unittest.TestCase):
    def data_file(self, d, seed, n=6000):
        mod = load()
        cfg = json.loads(CONFIG.read_text())
        truth = mod.build_templates(dict(cfg, mc_events_per_isotope=400000), seed=seed + 1000)
        rng = np.random.default_rng(seed)
        bins = []
        for k in range(len(cfg["rigidity_edges"]) - 1):
            shapes = {iso: np.array(truth["templates"][k][iso]) / truth["generated"][iso] for iso in TRUE}
            mu = sum(n * TRUE[iso] * shapes[iso] / sum(TRUE[i] * shapes[i].sum() for i in TRUE) for iso in TRUE)
            bins.append(rng.poisson(mu).tolist())
        p = Path(d) / "data.json"
        p.write_text(json.dumps({"bins": bins}), encoding="utf-8")
        return p

    def test_known_fractions_recovered(self):
        with tempfile.TemporaryDirectory() as d:
            data = self.data_file(d, 7)
            code, out = run("fit", "--config", CONFIG, "--data", data, "--seed", "3")
        self.assertEqual(code, 0, out)
        self.assertEqual(out["status_label"], "unvalidated")  # MC-only tails
        for row in out["bins"]:
            for iso, f in TRUE.items():
                fr = row["fractions"][iso]
                # fractions are of the isotopes inside the accepted beta range, which favours no isotope much here
                self.assertLess(abs(fr["value"] - f), 4 * fr["error"] + 0.03, (iso, fr))
            self.assertIn("overlap", row)
            self.assertIn("sigma_beta_scale", row["nuisance_shifts"])
        table = out["composition_table"]
        self.assertEqual(table["kind"], "table")
        self.assertEqual(sorted(i["A"] for i in table["isotopes"]), [7, 9, 10])

    @unittest.skipUnless(os.environ.get("HEP_SLOW_TESTS") == "1", "slow: set HEP_SLOW_TESTS=1")
    def test_slow_pull_widths_400_toys(self):
        mod = load()
        cfg = json.loads(CONFIG.read_text())
        pulls = {iso: [] for iso in TRUE}
        with tempfile.TemporaryDirectory() as d:
            for t in range(400):
                data = json.loads(self.data_file(d, 100 + t).read_text())
                res = mod.fit_all(cfg, data, seed=5000 + t, nuisance_shifts=False)
                row = res["bins"][0]
                truth_frac = res["true_reference"] if "true_reference" in res else TRUE
                for iso in TRUE:
                    fr = row["fractions"][iso]
                    pulls[iso].append((fr["value"] - truth_frac[iso]) / fr["error"])
        for iso, v in pulls.items():
            m = sum(v) / len(v)
            w = math.sqrt(sum((x - m) ** 2 for x in v) / (len(v) - 1))
            with self.subTest(iso=iso):
                self.assertTrue(0.85 < w < 1.15, (iso, m, w))
                self.assertLess(abs(m), 0.3, (iso, m))


class Refusals(unittest.TestCase):
    def test_bad_inputs(self):
        with tempfile.TemporaryDirectory() as d:
            bad = Path(d) / "c.json"
            cfg = json.loads(CONFIG.read_text())
            cfg["isotopes"] = [{"name": "7Be"}, {"name": "8Xx"}]
            bad.write_text(json.dumps(cfg), encoding="utf-8")
            data = Path(d) / "d.json"
            data.write_text(json.dumps({"bins": [[1] * 15, [1] * 15]}), encoding="utf-8")
            code, out = run("fit", "--config", bad, "--data", data, "--seed", "1")
            self.assertEqual(code, 2, out)
            self.assertEqual(out["status"], "rejected")
            code, out = run("resolution", "--sigma-r-rel", "0.01", "--sigma-beta", "0.001", "--beta", "1.2")
            self.assertEqual(code, 2, out)
            self.assertEqual(out["status"], "rejected")


class SmallFractionInterval(unittest.TestCase):
    """The 68.27% profile interval of a fraction at zero, in samples so large that the whole interval is narrower than
    1e-5: its end times the sample size is a number of events and does not depend on the size."""

    @staticmethod
    def interval(n, mc_a=(5e9, 5e9, 0.0, 0.0), mc_b=(0.0, 0.0, 5e9, 5e9), observed=None):
        out = load().fit_bin(list(observed or [n / 2, n / 2, 0.0, 0.0]), {"A": list(mc_a), "B": list(mc_b)}, {"A": 1e10, "B": 1e10}, {})
        return out["fractions"]["B"]["profile_interval_68"], out["fractions"]["A"]["profile_interval_68"]

    def test_no_event_in_the_signal_bins_closed_form(self):
        # separated isotopes and no event of B: -ln L = nu_B + const, so the end is at nu_B = 1/2 event
        for n in (1e4, 1e5, 1e6, 1e8):
            with self.subTest(events=n):
                b, a = self.interval(n)
                self.assertEqual(b[0], 0.0)
                self.assertAlmostEqual(b[1] * n, 0.5, delta=0.02)
                self.assertAlmostEqual((1 - a[0]) * n, 0.5, delta=0.02)

    def test_no_event_in_the_signal_bins_against_sympy(self):
        # SymPy: -ln L of n events in the bins of A and none in those of B, the total at its maximum for each fraction
        try:
            import sympy as sp
        except ImportError:
            self.skipTest("SymPy is needed")
        total, f, n = sp.symbols("total f n", positive=True)
        nll = total - n * sp.log(total * (1 - f))
        rise = sp.simplify(nll.subs(total, n) - nll.subs({total: n, f: 0}))
        self.assertEqual(sp.solve(sp.diff(nll, total), total), [n])
        want = sp.solve(sp.Eq(rise, sp.Rational(1, 2)), f)[0]
        for events in (10000, 1000000):
            with self.subTest(events=events):
                b, _ = self.interval(float(events))
                self.assertAlmostEqual(b[1] / float(want.subs(n, events)), 1.0, delta=0.04)

    def test_overlapping_templates_against_scipy(self):
        try:
            from scipy import optimize
        except ImportError:
            self.skipTest("SciPy is needed")
        pa, pb = (0.5, 0.5 - 3e-7, 3e-7), (0.1, 0.1, 0.8)
        for n in (1e5, 1e6, 1e7):
            with self.subTest(events=n):
                observed = [n / 2, n / 2, 0.0]

                def profile(f):
                    p = [(1 - f) * a + f * b for a, b in zip(pa, pb)]
                    # the total is free: at its maximum it equals the number of events
                    return -sum(d * math.log(q * n / (n * sum(p))) for d, q in zip(observed, p) if d > 0)
                base = profile(0.0)
                want = optimize.brentq(lambda f: profile(f) - base - 0.5, 0.0, 50.0 / n, xtol=1e-6 / n, rtol=1e-12)
                b, _ = self.interval(n, [1e10 * v for v in pa], [1e10 * v for v in pb], observed)
                self.assertAlmostEqual(b[1] / want, 1.0, delta=0.05)

    def test_control_bisection_to_a_fixed_width_cannot_see_the_end(self):
        # negative control: 1e6 events, end at 5e-7; halving [0, 0.05] down to a width of 1e-5 and taking the middle
        a, b = 0.0, 0.05
        while b - a > 1e-5:
            m = 0.5 * (a + b)
            a, b = (a, m) if m > 5e-7 else (m, b)
        self.assertGreater(0.5 * (a + b) / 5e-7, 5.0)


if __name__ == "__main__":
    unittest.main()
