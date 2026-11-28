"""transition_radiation.py closure test and negative control (Tool hooks of transition-radiation-detectors.md).

Oracles and controls (tolerances are the page's defaults, fixed before the first run; this module does not import the
tool; all inputs SYNTHETIC: Gaussian per-layer deposits, references from the same closed-form densities):
- closure: two halves drawn from the references' own model pass; a test half whose deposits are scaled by 1.3 fails
  (the negative control of the closure test); too few events are inconclusive; the Sidak per-bin level
  (1 - alpha)^(1/n_bins) is recorded; a tolerance above the page's default without a justification is refused;
  each leg pinned alone (a test half with only the signal, or only the background, scaled fails through that leg);
  --min-background at the passing count and one above it; the inconclusive-share cap (1 of 2 bins inconclusive is
  inconclusive at 0.3 and 0.49, passes at a justified 0.5; no conclusive bin never passes); the working point is
  fixed on the reference-half signal (efficiency ceil(0.9 n) / n; unchanged when background tracks are dropped);
- negative control: radiator-first muons drawn from the electrons' distribution at equal beta gamma pass; muons with
  a lower, shifted deposit (what a momentum-dependent estimator or mismatched references would give) fail;
  momentum-binned references that cannot be rebinned to the gamma bin are inapplicable (exit 3, reported as not
  done); too few events are inconclusive.
"""
import csv
import json
import math
import random
import statistics
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
TOOL = ROOT / "skills" / "hep-detector" / "scripts" / "transition_radiation.py"
EDGES = [float(x) for x in range(-20, 51)]
LAYERS = [str(i) for i in range(6)]
MASS = {"e": 0.000511, "pi": 0.13957, "mu": 0.10566}


def run(*args, timeout=600):
    res = subprocess.run([sys.executable, "-B", "-I", str(TOOL), *map(str, args)], capture_output=True, text=True,
                         timeout=timeout)
    try:
        return res.returncode, json.loads(res.stdout)
    except json.JSONDecodeError:
        raise AssertionError(res.stdout[-2000:] + res.stderr[-2000:]) from None


def density(mu, sd):
    n = statistics.NormalDist(mu, sd)
    return [(n.cdf(b) - n.cdf(a)) / (b - a) for a, b in zip(EDGES, EDGES[1:])]


def refs(binning, bins, model):
    return {"format": "trd-references/1", "version": "control-test-1", "status_label": "synthetic",
            "binning": binning, "species_mass_GeV": MASS, "min_layers": 4, "path_length_cm": 1.0,
            "conditions": {"gain": [0.9, 1.1]},
            "bins": [{"low": lo, "high": hi, "species": {
                s: {"layers": {la: {"edges": EDGES, "density": density(*model[(lo, hi)][s])} for la in LAYERS}}
                for s in model[(lo, hi)]}} for lo, hi in bins]}


def tracks(rng, species, n, p, mu, sd, half, scale=1.0, start=0):
    rows = []
    for i in range(n):
        tid = f"{species}-{half}-{p}-{start + i}"
        for la in LAYERS:
            dep = min(max(rng.gauss(mu, sd), -19.5), 49.5) * scale
            rows.append({"track": tid, "layer": la, "deposit_keV": round(dep, 4), "path_cm": 1.0,
                         "momentum_GeV": p, "gain": 1.0, "species": species, "half": half})
    return rows


def write(workdir, ref, rows):
    rp, hp = Path(workdir) / "ref.json", Path(workdir) / "hits.csv"
    rp.write_text(json.dumps(ref))
    with open(hp, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    return rp, hp


MOM_BINS = [(0.5, 3.0), (3.0, 10.0)]
MOM_MODEL = {(0.5, 3.0): {"e": (8.0, 3.0), "pi": (6.0, 3.0)}, (3.0, 10.0): {"e": (9.0, 3.0), "pi": (6.2, 3.0)}}


def closure_rows(n, scale_test=1.0, seed=11, species_scale=None):
    """n: events per species and half (or one count per bin); species_scale: {species: scale} of the test half."""
    rng = random.Random(seed)
    rows = []
    counts = n if isinstance(n, tuple) else (n,) * len(MOM_BINS)
    for (lo, hi), p, nb in zip(MOM_BINS, (1.5, 6.0), counts):
        for s in ("e", "pi"):
            mu, sd = MOM_MODEL[(lo, hi)][s]
            scale = scale_test if species_scale is None else species_scale.get(s, 1.0)
            rows += tracks(rng, s, nb, p, mu, sd, "ref")
            rows += tracks(rng, s, nb, p, mu, sd, "test", scale=scale)
    return rows


def holds_zero(interval):
    return interval[0] <= 0 <= interval[1]


class Closure(unittest.TestCase):
    def closure(self, rows, *extra):
        with tempfile.TemporaryDirectory() as workdir:
            rp, hp = write(workdir, refs("momentum", MOM_BINS, MOM_MODEL), rows)
            return run("closure", hp, "--references", rp, "--signal", "e", "--background", "pi",
                       "--signal-efficiency", 0.9, "--alpha", 0.05, *extra)

    def test_same_model_halves_pass(self):
        code, out = self.closure(closure_rows(2000))
        self.assertEqual((code, out["status"], out["check_status"]), (0, "passed", "passed"), out.get("bins"))
        self.assertLess(abs(out["per_bin_level"] - 0.95 ** 0.5), 1e-12)
        self.assertEqual(out["n_bins"], 2)
        self.assertLess(abs(out["signal_tolerance"] - 0.025), 1e-12)
        self.assertEqual(out["status_label"], "synthetic")  # carried from the synthetic references (label rule)

    def test_scaled_half_fails(self):
        code, out = self.closure(closure_rows(2000, scale_test=1.3))
        self.assertEqual((code, out["status"], out["check_status"]), (1, "failed", "failed"))
        self.assertIn("failed", [b["bin_status"] for b in out["bins"]])

    def test_few_events_inconclusive(self):
        code, out = self.closure(closure_rows(40))
        self.assertEqual((code, out["status"], out["check_status"]), (3, "incomplete", "inconclusive"))

    def test_wider_tolerance_needs_justification(self):
        rows = closure_rows(40)
        code, out = self.closure(rows, "--signal-tolerance", 0.2)
        self.assertEqual((code, out["status"]), (2, "rejected"))
        code, out = self.closure(rows, "--max-inconclusive", 0.5)
        self.assertEqual((code, out["status"]), (2, "rejected"))
        code, out = self.closure(rows, "--signal-tolerance", 0.2, "--justification", "pilot sample, recorded")
        self.assertNotEqual(code, 2)
        self.assertEqual(out["tolerances_above_default"], ["--signal-tolerance"])

    def test_signal_leg_alone_fails(self):
        # only the test-half signal moves: the signal-difference interval excludes 0, the background one holds it
        code, out = self.closure(closure_rows(2000, species_scale={"e": 1.3}))
        self.assertEqual((code, out["check_status"]), (1, "failed"))
        legs = [(holds_zero(b["signal_difference_interval"]), holds_zero(b["background_difference_interval"]))
                for b in out["bins"] if b["bin_status"] == "failed"]
        self.assertIn((False, True), legs, out["bins"])

    def test_background_leg_alone_fails(self):
        # only the test-half background moves: the background-difference interval alone excludes 0
        code, out = self.closure(closure_rows(2000, species_scale={"pi": 1.3}))
        self.assertEqual((code, out["check_status"]), (1, "failed"))
        legs = [(holds_zero(b["signal_difference_interval"]), holds_zero(b["background_difference_interval"]))
                for b in out["bins"] if b["bin_status"] == "failed"]
        self.assertIn((True, False), legs, out["bins"])

    def test_min_background_count(self):
        rows = closure_rows(2000)
        code, out = self.closure(rows)
        self.assertEqual(out["check_status"], "passed")
        self.assertEqual(out["min_background"], 10)
        passing = [b["background_ref_passing"] for b in out["bins"]]
        self.assertTrue(all(k >= 10 for k in passing))
        code, out = self.closure(rows, "--min-background", min(passing))  # at the count: still conclusive
        self.assertEqual(out["check_status"], "passed")
        code, out = self.closure(rows, "--min-background", min(passing) + 1)  # one short: that bin inconclusive
        states = [b["bin_status"] for b in out["bins"]]
        self.assertEqual(states.count("inconclusive"), 1, out["bins"])
        self.assertEqual((code, out["check_status"]), (3, "inconclusive"))  # 1 of 2 bins exceeds the 0.3 cap

    def test_inconclusive_share_cap(self):
        rows = closure_rows((2000, 40))  # bin 1 conclusive, bin 2 too few events
        code, out = self.closure(rows)
        self.assertEqual([b["bin_status"] for b in out["bins"]], ["passed", "inconclusive"])
        self.assertEqual((code, out["check_status"], out["max_inconclusive_share"]), (3, "inconclusive", 0.3))
        just = ("--justification", "share widened for this test, recorded")
        code, out = self.closure(rows, "--max-inconclusive", 0.49, *just)
        self.assertEqual(out["check_status"], "inconclusive")
        code, out = self.closure(rows, "--max-inconclusive", 0.5, *just)
        self.assertEqual((code, out["check_status"]), (0, "passed"))
        self.assertEqual(out["tolerances_above_default"], ["--max-inconclusive"])
        code, out = self.closure(closure_rows((40, 40)), "--max-inconclusive", 0.99, *just)
        self.assertEqual(out["check_status"], "inconclusive")  # no conclusive bin never passes

    def test_working_point_fixed_on_reference_signal(self):
        rows = closure_rows(2000)
        code, out = self.closure(rows)
        for b in out["bins"]:
            n = b["counts"]["ref"]["sig"]
            self.assertGreaterEqual(b["signal_efficiency"]["ref"], 0.9)
            self.assertLess(b["signal_efficiency"]["ref"], 0.9 + 2.0 / n)
        # dropping reference-half background tracks leaves the working point unchanged
        thinned = [r for r in rows if not (r["species"] == "pi" and r["half"] == "ref"
                                          and int(r["track"].rsplit("-", 1)[1]) % 2)]
        code2, out2 = self.closure(thinned)
        self.assertEqual([b["threshold"] for b in out["bins"]], [b["threshold"] for b in out2["bins"]])
        self.assertNotEqual(out["bins"][0]["counts"]["ref"]["bkg"], out2["bins"][0]["counts"]["ref"]["bkg"])


GAMMA_BINS = [(500.0, 1e4)]
GAMMA_MODEL = {(500.0, 1e4): {"e": (8.0, 3.0), "pi": (6.0, 3.0)}}


def control_rows(n_e, n_mu, mu_shift=0.0, seed=5, gamma=2000.0):
    rng = random.Random(seed)
    p_e = MASS["e"] * math.sqrt(gamma ** 2 - 1)
    p_mu = MASS["mu"] * math.sqrt(gamma ** 2 - 1)  # equal beta gamma
    rows = tracks(rng, "e", n_e, p_e, 8.0, 3.0, "ref")
    rows += tracks(rng, "e", n_e, p_e, 8.0, 3.0, "test")
    rows += tracks(rng, "mu", n_mu, p_mu, 8.0 - mu_shift, 3.0, "test")
    return rows


class NegativeControl(unittest.TestCase):
    def control(self, ref, rows):
        with tempfile.TemporaryDirectory() as workdir:
            rp, hp = write(workdir, ref, rows)
            return run("negative-control", hp, "--references", rp, "--signal", "e", "--control", "mu",
                       "--background", "pi", "--signal-efficiency", 0.9, "--alpha", 0.05, "--gamma-bins",
                       "1000,5000")

    def test_muons_like_electrons_pass(self):
        code, out = self.control(refs("gamma", GAMMA_BINS, GAMMA_MODEL), control_rows(3000, 3000))
        self.assertEqual((code, out["check_status"]), (0, "passed"), out.get("bins"))
        self.assertLess(abs(out["per_bin_level"] - 0.95), 1e-12)
        self.assertNotIn("momentum_independence", out)

    def test_shifted_muons_fail(self):
        code, out = self.control(refs("gamma", GAMMA_BINS, GAMMA_MODEL), control_rows(3000, 3000, mu_shift=1.5))
        self.assertEqual((code, out["status"], out["check_status"]), (1, "failed", "failed"))
        self.assertEqual(out["momentum_independence"], "not shown")
        self.assertIsNotNone(out["bins"][0]["control_rejection"])

    def test_momentum_binned_not_rebinnable_is_inapplicable(self):
        code, out = self.control(refs("momentum", MOM_BINS, MOM_MODEL), control_rows(50, 50))
        self.assertEqual((code, out["status"], out["check_status"]), (3, "incomplete", "inapplicable"))
        self.assertEqual(out["momentum_independence"], "not shown")

    def test_few_events_inconclusive(self):
        code, out = self.control(refs("gamma", GAMMA_BINS, GAMMA_MODEL), control_rows(30, 30))
        self.assertEqual((code, out["check_status"]), (3, "inconclusive"))


if __name__ == "__main__":
    unittest.main()
