"""transition_radiation.py: TR window, spectrum and yield, per-track scores, efficiencies and statuses.

Oracles (tolerances fixed before the first run; expected values never taken from the tool; this module does not
import the tool):
- interface, vacuum-medium: the spectrum integrated over energy equals alpha z^2 gamma hbar omega_p / 3 (PDG RPP 2026
  passage review sec. 34.7.3, eq. 34.45, p. 35), for z = 1 and z = 2, to 1e-3 relative;
- photons above hbar omega_0: N = (alpha z^2 / pi) ((ln(gamma hbar omega_p / hbar omega_0) - 1)^2 + pi^2 / 12)
  (eq. 34.47, p. 36; corrections of order (omega_0 / gamma omega_p)^2): at omega_0 = gamma omega_p / 100 to 2e-3,
  at gamma omega_p / 10 (PDG's worked value 2.519 alpha z^2 / pi) to 3e-2; above a fixed energy the count grows as
  the formula's (ln gamma)^2 between gamma = 1e3 and 1e4;
- hbar omega_p = 28.81 eV sqrt(rho <Z/A>) (eq. 34.46);
- a thick foil in vacuum radiates twice the interface energy: the average modulation <4 sin^2(phi1/2)> = 2
  (arXiv:1111.4188 sec. 2.1, p. 3, and eq. 7), to 1e-2;
- stack: an independent transcription of eqs. 10-11 (sec. 2.4, p. 5) at three energies with absorption, to 1e-4;
  the foil-count dependence (1 - exp(-N sigma)) / sigma, saturating near 1/sigma foils, to 1e-9; without absorption,
  a direct numerical angle integral of eqs. 1, 4 and 5 (sec. 2.2, p. 3) with N = 500 foils, to 2e-2 (the sum over
  maxima is its many-foil limit);
- window: the analytic and practical forms of PDG RPP 2026 detectors review sec. 35.6.5, pp. 44-45, hand-computed with
  hbar c = 197.3269804 MeV fm (CODATA), to 1e-9; gamma_sat / gamma_thr = 0.6 sqrt(l2/l1) and sqrt(l2/l1);
- score: on Gaussian-binned references the LLR equals the closed-form sum of log density ratios computed here;
- efficiency: Clopper-Pearson bounds checked by exhaustive binomial sums for small n;
- statuses: below-onset and TR-saturated just below and above the thresholds, from momentum and from rigidity and
  charge; a gamma between two disjoint tuned-validity ranges (inside their hull) is out-of-range;
  conditions-mismatch; insufficient-layers;
- negative controls: a simulated column whose mean is twice the reference fails; a missing file is exit 2 with a JSON
  status; a tolerance cannot be widened without a justification (in the controls module).
All inputs are SYNTHETIC; outputs carry status_label unvalidated (no qualifying benchmark dataset), or synthetic
where a synthetic-labelled input is read (the input-label rule; test_t_lbl_tr_labels.py).
"""
import csv
import json
import math
import statistics
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
TOOL = ROOT / "skills" / "hep-detector" / "scripts" / "transition_radiation.py"
ASSET = ROOT / "skills" / "hep-detector" / "assets" / "trd-references.synthetic.json"
ALPHA = 1.0 / 137.035999084
HBARC_EV_UM = 0.1973269804  # 197.3269804 MeV fm
NORMAL = statistics.NormalDist()


def run(*args, timeout=300):
    res = subprocess.run([sys.executable, "-B", "-I", str(TOOL), *map(str, args)], capture_output=True, text=True,
                         timeout=timeout)
    try:
        return res.returncode, json.loads(res.stdout)
    except json.JSONDecodeError:
        raise AssertionError(res.stdout[-2000:] + res.stderr[-2000:]) from None


def rel(a, b):
    return abs(a - b) / abs(b)


def eq10(e_ev, gamma, w1, w2, l1, l2, nf, sigma):
    """Independent transcription of arXiv:1111.4188 eqs. 10-11 (sum to convergence, no tail model)."""
    r1 = e_ev * l1 / (2 * HBARC_EV_UM) * (gamma ** -2 + (w1 / e_ev) ** 2)
    r2 = e_ev * l1 / (2 * HBARC_EV_UM) * (gamma ** -2 + (w2 / e_ev) ** 2)
    kappa = l2 / l1
    s = 0.0
    n = 0
    while True:
        th = (2 * math.pi * n - (r1 + kappa * r2)) / (1 + kappa)
        n += 1
        if th <= 0:
            continue
        term = th * (1 / (r1 + th) - 1 / (r2 + th)) ** 2 * (1 - math.cos(r1 + th))
        s += term
        if th > 2e4:
            break
    neff = nf if sigma == 0 else (1 - math.exp(-nf * sigma)) / sigma
    return 4 * ALPHA / (kappa + 1) * neff * s


def direct_stack(e_ev, gamma, w1, w2, l1, l2, nf):
    """d W / d omega from eqs. 1, 4, 5 (no absorption), integrated over the angle by brute force in x = k theta^2."""
    k = e_ev * l1 / (2 * HBARC_EV_UM)
    r1 = k * (gamma ** -2 + (w1 / e_ev) ** 2)
    r2 = k * (gamma ** -2 + (w2 / e_ev) ** 2)
    kappa = l2 / l1
    period = 2 * math.pi / (1 + kappa)
    h = period / nf / 12.0
    xmax = 50.0
    n = int(xmax / h)
    total = 0.0
    for i in range(1, n):
        x = i * h
        f = x * (1 / (r1 + x) - 1 / (r2 + x)) ** 2
        phi1 = r1 + x
        phi12 = r1 + kappa * r2 + x * (1 + kappa)
        sh = math.sin(phi12 / 2)
        if abs(sh) < 1e-12:
            stack = nf * nf
        else:
            stack = (math.sin(nf * phi12 / 2) / sh) ** 2
        total += f * 4 * math.sin(phi1 / 2) ** 2 * stack
    return ALPHA / math.pi * total * h


def gauss_density(mu, sd, edges):
    n = statistics.NormalDist(mu, sd)
    return [(n.cdf(b) - n.cdf(a)) / (b - a) for a, b in zip(edges, edges[1:])]


def write_csv(path, rows):
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


class Window(unittest.TestCase):
    def test_analytic_and_practical_forms(self):
        l1, l2, w = 15.0, 200.0, 20.0
        code, out = run("window", "--l1-um", l1, "--l2-um", l2, "--omega1-ev", w, "--formula-set", "analytic")
        self.assertEqual(code, 0)
        self.assertLess(rel(out["gamma_thr"], l1 * w / HBARC_EV_UM), 1e-9)
        self.assertLess(rel(out["gamma_sat"], 0.6 * w * math.sqrt(l1 * l2) / HBARC_EV_UM), 1e-9)
        self.assertLess(rel(out["omega_max_keV"], l1 * w * w / (2 * math.pi * HBARC_EV_UM) / 1000), 1e-9)
        self.assertLess(rel(out["ratio_gamma_sat_over_gamma_thr"], 0.6 * math.sqrt(l2 / l1)), 1e-9)
        code, pr = run("window", "--l1-um", l1, "--l2-um", l2, "--omega1-ev", w, "--formula-set", "practical")
        self.assertEqual(code, 0)
        self.assertLess(rel(pr["gamma_thr"], 3e3 * w * 0.015), 1e-9)
        self.assertLess(rel(pr["gamma_sat"], 3e3 * w * math.sqrt(0.015 * 0.2)), 1e-9)
        self.assertLess(rel(pr["omega_max_keV"], 0.65 * 0.015 * w * w), 1e-9)
        self.assertLess(rel(pr["ratio_gamma_sat_over_gamma_thr"], math.sqrt(l2 / l1)), 1e-9)
        # only gamma_sat agrees between the sets (page Relations): within 2% here, gamma_thr does not
        self.assertLess(rel(pr["gamma_sat"], out["gamma_sat"]), 0.02)
        self.assertGreater(rel(pr["gamma_thr"], out["gamma_thr"]), 0.3)

    def test_statuses_from_momentum_and_from_rigidity(self):
        l1, l2, w, m = 15.0, 200.0, 20.0, 0.000511
        thr, sat = l1 * w / HBARC_EV_UM, 0.6 * w * math.sqrt(l1 * l2) / HBARC_EV_UM
        common = ["window", "--l1-um", l1, "--l2-um", l2, "--omega1-ev", w, "--formula-set", "analytic",
                  "--hypothesis", f"x={m}"]
        for gam, want in ((thr * 0.99, "below-onset"), (thr * 1.01, "rising"), (sat * 0.99, "rising"),
                          (sat * 1.01, "TR-saturated")):
            p = m * math.sqrt(gam * gam - 1)
            code, out = run(*common, "--momentum", p)
            self.assertEqual(code, 0)
            self.assertEqual(out["hypotheses"]["x"]["status"], want, gam)
            code, out2 = run(*common, "--rigidity", p / 2, "--charge", -2)
            self.assertEqual(out2["hypotheses"]["x"]["status"], want)
            self.assertLess(rel(out2["hypotheses"]["x"]["gamma"], gam), 1e-9)

    def test_onset_curve_governs_and_validity_is_a_union(self):
        base = ["window", "--l1-um", 15, "--l2-um", 200, "--omega1-ev", 20, "--formula-set", "analytic",
                "--hypothesis", "x=1.0"]
        # gamma = sqrt(1 + p^2) for m = 1; below the analytic gamma_thr but above the measured rise
        p = math.sqrt(1200.0 ** 2 - 1)
        code, out = run(*base, "--momentum", p, "--onset-range", 500, 9000, "--onset-rise", 1000,
                        "--onset-plateau", 4000)
        self.assertEqual(out["hypotheses"]["x"]["status"], "rising")
        self.assertEqual(out["hypotheses"]["x"]["status_basis"], "onset-curve")
        # validity ranges 100-500 and 2000-6000: gamma 1200 is inside the hull, outside the union
        code, out = run(*base, "--momentum", p, "--validity", "e=2000:6000", "--validity", "mu=100:500")
        self.assertEqual(out["hypotheses"]["x"]["range_status"], "out-of-range")
        self.assertEqual(out["tuned_validity"]["union"], [[100.0, 500.0], [2000.0, 6000.0]])
        p_in = math.sqrt(3000.0 ** 2 - 1)
        code, out = run(*base, "--momentum", p_in, "--validity", "e=2000:6000", "--validity", "mu=100:500")
        self.assertEqual(out["hypotheses"]["x"]["range_status"], "in-range")


class Spectrum(unittest.TestCase):
    def interface(self, gamma, z=1, w=20.0, lo=1e-6, hi=1e2, points=2001):
        e = gamma * w / 1000.0  # gamma hbar omega_p in keV
        return run("spectrum", "--configuration", "interface", "--gamma", gamma, "--charge", z,
                   "--foil-plasma-ev", w, "--gap-plasma-ev", 0, "--energy-min", lo * e, "--energy-max", hi * e,
                   "--points", points)

    def test_interface_total_energy_and_z2(self):
        for z in (1, 2):
            code, out = self.interface(1000.0, z=z)
            self.assertEqual(code, 0)
            self.assertEqual(out["status_label"], "unvalidated")
            want = ALPHA * z * z * 1000.0 * 20.0 / 3.0 / 1000.0  # keV
            self.assertLess(rel(out["total_energy_keV"], want), 1e-3)

    def test_photon_counts_eq_34_47(self):
        def formula(frac):
            return ALPHA / math.pi * ((math.log(1 / frac) - 1) ** 2 + math.pi ** 2 / 12)
        for frac, tol in ((0.01, 2e-3), (0.1, 3e-2)):
            code, out = self.interface(1000.0, lo=frac, hi=1e2)
            self.assertLess(rel(out["photon_count"], formula(frac)), tol, frac)
        self.assertLess(abs(formula(0.1) / (ALPHA / math.pi) - 2.519), 1e-3)  # PDG's worked value
        # (ln gamma)^2 growth above a fixed energy: 0.2 keV, i.e. gamma hbar omega_p / 100 at gamma = 1e3
        counts = {}
        for g in (1e3, 1e4):
            code, out = run("spectrum", "--configuration", "interface", "--gamma", g, "--foil-plasma-ev", 20,
                            "--gap-plasma-ev", 0, "--energy-min", 0.2, "--energy-max", g * 20 / 1000 * 100,
                            "--points", 2001)
            counts[g] = out["photon_count"]
            want = ALPHA / math.pi * ((math.log(g * 20 / 200) - 1) ** 2 + math.pi ** 2 / 12)
            self.assertLess(rel(counts[g], want), 2e-3)

    def test_plasma_energy_from_density(self):
        code, out = run("spectrum", "--configuration", "interface", "--gamma", 1000, "--foil-density", 1.39,
                        "--foil-z-over-a", 0.52, "--gap-plasma-ev", 0, "--energy-min", 1, "--energy-max", 10,
                        "--points", 11)
        self.assertEqual(code, 0)
        self.assertLess(rel(out["media"]["foil_plasma_eV"], 28.81 * math.sqrt(1.39 * 0.52)), 1e-12)

    def test_thick_foil_is_twice_the_interface(self):
        gamma, w = 1000.0, 20.0
        e = gamma * w / 1000.0
        code, out = run("spectrum", "--configuration", "foil", "--gamma", gamma, "--foil-plasma-ev", w,
                        "--gap-plasma-ev", 0, "--foil-um", 10000, "--energy-min", 1e-4 * e, "--energy-max", 1e2 * e,
                        "--points", 301)
        self.assertEqual(code, 0, out)
        self.assertLess(rel(out["total_energy_keV"], 2 * ALPHA * gamma * w / 3 / 1000), 1e-2)

    def test_stack_matches_eq10_transcription_with_absorption(self):
        with tempfile.TemporaryDirectory() as workdir:
            foil, gap = Path(workdir) / "foil.csv", Path(workdir) / "gap.csv"
            write_csv(foil, [{"energy_keV": 1, "absorption_length_cm": 0.002},
                             {"energy_keV": 100, "absorption_length_cm": 0.002}])
            write_csv(gap, [{"energy_keV": 1, "absorption_length_cm": 50.0},
                            {"energy_keV": 100, "absorption_length_cm": 50.0}])
            l1, l2, nf = 25.0, 1500.0, 200
            sigma = l1 * 1e-4 / 0.002 + l2 * 1e-4 / 50.0
            code, out = run("spectrum", "--configuration", "stack", "--gamma", 2e4, "--foil-plasma-ev", 20,
                            "--gap-plasma-ev", 0.7, "--foil-um", l1, "--gap-um", l2, "--n-foils", nf,
                            "--foil-attenuation", foil, "--gap-attenuation", gap, "--energy-min", 2,
                            "--energy-max", 32, "--points", 5)
            self.assertEqual(code, 0, out)
            for row in out["spectrum"][::2]:
                want = eq10(row["energy_keV"] * 1000, 2e4, 20, 0.7, l1, l2, nf, sigma)
                self.assertLess(rel(row["dW_dE"], want), 1e-4, row["energy_keV"])
            # saturation with the foil count: dW(N) / dW(N') = (1 - exp(-N sigma)) / (1 - exp(-N' sigma))
            code, few = run("spectrum", "--configuration", "stack", "--gamma", 2e4, "--foil-plasma-ev", 20,
                            "--gap-plasma-ev", 0.7, "--foil-um", l1, "--gap-um", l2, "--n-foils", 10,
                            "--foil-attenuation", foil, "--gap-attenuation", gap, "--energy-min", 2,
                            "--energy-max", 32, "--points", 5)
            ratio = (1 - math.exp(-10 * sigma)) / (1 - math.exp(-nf * sigma))
            for a, b in zip(few["spectrum"], out["spectrum"]):
                self.assertLess(rel(a["dW_dE"] / b["dW_dE"], ratio), 1e-9)

    def test_stack_without_absorption_matches_direct_angle_integral(self):
        l1, l2, nf, gamma, w1, w2 = 20.0, 200.0, 500, 1e4, 20.0, 5.0
        code, out = run("spectrum", "--configuration", "stack", "--gamma", gamma, "--foil-plasma-ev", w1,
                        "--gap-plasma-ev", w2, "--foil-um", l1, "--gap-um", l2, "--n-foils", nf, "--no-absorption",
                        "--energy-min", 5, "--energy-max", 15, "--points", 3)
        self.assertEqual(code, 0, out)
        for row in (out["spectrum"][0], out["spectrum"][-1]):
            want = direct_stack(row["energy_keV"] * 1000, gamma, w1, w2, l1, l2, nf)
            self.assertLess(rel(row["dW_dE"], want), 2e-2, row["energy_keV"])

    def test_detected_fraction(self):
        with tempfile.TemporaryDirectory() as workdir:
            det = Path(workdir) / "xe.csv"
            write_csv(det, [{"energy_keV": 0.5, "absorption_length_cm": 1.0},
                            {"energy_keV": 200, "absorption_length_cm": 1.0}])
            code, out = run("spectrum", "--configuration", "interface", "--gamma", 1000, "--foil-plasma-ev", 20,
                            "--gap-plasma-ev", 0, "--energy-min", 1, "--energy-max", 100, "--detector-attenuation",
                            det, "--detector-thickness-cm", 0.5)
            self.assertEqual(code, 0, out)
            self.assertLess(rel(out["detected_energy_keV"], out["total_energy_keV"] * (1 - math.exp(-0.5))), 1e-9)

    def test_compare_with_a_simulated_column(self):
        code, ref = run("spectrum", "--configuration", "interface", "--gamma", 1000, "--foil-plasma-ev", 20,
                        "--gap-plasma-ev", 0, "--energy-min", 0.02, "--energy-max", 2000, "--points", 801)
        mean_mev = ref["total_energy_keV"] / 1000.0
        rng = __import__("random").Random(7)
        with tempfile.TemporaryDirectory() as workdir:
            good, bad, few = Path(workdir) / "good.csv", Path(workdir) / "bad.csv", Path(workdir) / "few.csv"
            vals = [rng.gauss(1.0, 0.2) for _ in range(400)]
            m = sum(vals) / len(vals)
            write_csv(good, [{"xtr_created_MeV": mean_mev * v / m} for v in vals])
            write_csv(bad, [{"xtr_created_MeV": 2 * mean_mev * v / m} for v in vals])
            write_csv(few, [{"xtr_created_MeV": mean_mev * v / m} for v in vals[:5]])
            args = ["spectrum", "--configuration", "interface", "--gamma", 1000, "--foil-plasma-ev", 20,
                    "--gap-plasma-ev", 0, "--energy-min", 0.02, "--energy-max", 2000, "--points", 801,
                    "--tolerance", 0.05]
            code, out = run(*args, "--compare-csv", good)
            self.assertEqual((code, out["status"], out["comparison"]["check_status"]), (0, "passed", "passed"))
            code, out = run(*args, "--compare-csv", bad)  # negative control: twice the reference
            self.assertEqual((code, out["status"], out["comparison"]["check_status"]), (1, "failed", "failed"))
            code, out = run(*args, "--compare-csv", few)
            self.assertEqual((code, out["comparison"]["check_status"]), (3, "inconclusive"))
            code, out = run(*args[:-2], "--compare-csv", good)
            self.assertEqual((code, out["status"]), (2, "rejected"))

    def test_stack_needs_absorption_stated(self):
        code, out = run("spectrum", "--configuration", "stack", "--gamma", 1e4, "--foil-plasma-ev", 20,
                        "--gap-plasma-ev", 0.7, "--foil-um", 25, "--gap-um", 1500, "--n-foils", 100,
                        "--energy-min", 1, "--energy-max", 50)
        self.assertEqual((code, out["status"]), (2, "rejected"))
        self.assertIn("no-absorption", out["error"])


EDGES = [float(x) for x in range(-20, 51)]
LAYERS = [str(i) for i in range(6)]


def refs(binning, bins, model, conditions=None, radiator=None, min_layers=4, masses=None):
    out = {"format": "trd-references/1", "version": "test-1", "status_label": "synthetic", "binning": binning,
           "species_mass_GeV": masses or {"e": 0.000511, "pi": 0.13957, "mu": 0.10566},
           "min_layers": min_layers, "path_length_cm": 1.0,
           "conditions": conditions if conditions is not None else {"gain": [0.9, 1.1]}, "bins": []}
    if radiator:
        out["radiator"] = radiator
    for lo, hi in bins:
        out["bins"].append({"low": lo, "high": hi, "species": {
            s: {"layers": {la: {"edges": EDGES, "density": gauss_density(mu, sd, EDGES)} for la in LAYERS}}
            for s, (mu, sd) in model.items()}})
    return out


class Score(unittest.TestCase):
    def test_log_ratio_equals_closed_form_and_statuses(self):
        model = {"e": (8.0, 3.0), "pi": (6.0, 3.0)}
        ref = refs("momentum", [(0.5, 3.0), (3.0, 10.0)], model)
        dens = {s: gauss_density(mu, sd, EDGES) for s, (mu, sd) in model.items()}
        deps = [7.3, 11.2, 4.4, 9.9, 6.1, 8.8]
        rows = []
        for tid, p, gain, n_layers, path in (("ok", 2.0, 1.0, 6, 2.0), ("cond", 2.0, 1.3, 6, 1.0),
                                             ("few", 2.0, 1.0, 3, 1.0), ("far", 20.0, 1.0, 6, 1.0)):
            for la in range(n_layers):
                rows.append({"track": tid, "layer": str(la), "deposit_keV": deps[la] * path, "path_cm": path,
                             "momentum_GeV": p, "gain": gain})
        with tempfile.TemporaryDirectory() as workdir:
            rp, hp = Path(workdir) / "ref.json", Path(workdir) / "hits.csv"
            rp.write_text(json.dumps(ref))
            write_csv(hp, rows)
            code, out = run("score", hp, "--references", rp)
        self.assertEqual(code, 0, out)
        by = {t["track"]: t for t in out["tracks"]}
        want = sum(math.log(dens["e"][int(x + 20)]) - math.log(dens["pi"][int(x + 20)]) for x in deps)
        self.assertLess(abs(by["ok"]["llr"]["e/pi"] - want), 1e-9)  # path 2 cm scaled back to 1 cm
        self.assertEqual(by["ok"]["layers_used"], 6)
        self.assertEqual(by["cond"]["status"], "conditions-mismatch")
        self.assertEqual(by["few"]["status"], "insufficient-layers")
        self.assertIsNone(by["few"]["llr"]["e/pi"])
        self.assertEqual(by["far"]["status"], "out-of-range")
        self.assertEqual(out["status_label"], "synthetic")  # carried from the synthetic references (label rule)

    def test_gamma_binned_union_not_hull_and_gamma_statuses(self):
        model = {"e": (8.0, 3.0), "mu": (8.0, 3.0)}
        radiator = {"formula_set": "analytic", "gamma_thr": 1500.0, "gamma_sat": 3300.0,
                    "tuned": {"parameters": {"l1_um": 12}, "validity": {"e": [2000, 6000], "mu": [100, 500]}}}
        ref = refs("gamma", [(50.0, 1e5)], model, radiator=radiator)
        rows = []
        for tid, gam in (("hole", 1200.0), ("inside", 3000.0)):
            p = 0.10566 * math.sqrt(gam * gam - 1)  # the mu hypothesis has this gamma
            for la in range(6):
                rows.append({"track": tid, "layer": str(la), "deposit_keV": 8.0, "path_cm": 1.0, "momentum_GeV": p,
                             "gain": 1.0})
        with tempfile.TemporaryDirectory() as workdir:
            rp, hp = Path(workdir) / "ref.json", Path(workdir) / "hits.csv"
            rp.write_text(json.dumps(ref))
            write_csv(hp, rows)
            code, out = run("score", hp, "--references", rp, "--pairs", "e:mu")
        by = {t["track"]: t for t in out["tracks"]}
        self.assertEqual(by["hole"]["hypotheses"]["mu"]["range_status"], "out-of-range")
        self.assertIsNone(by["hole"]["llr"]["e/mu"])
        self.assertEqual(by["hole"]["hypotheses"]["mu"]["gamma_status"], "below-onset")
        self.assertEqual(by["inside"]["hypotheses"]["mu"]["range_status"], "in-range")
        self.assertEqual(by["inside"]["hypotheses"]["mu"]["gamma_status"], "rising")
        self.assertEqual(by["inside"]["hypotheses"]["e"]["gamma_status"], "TR-saturated")

    def test_shipped_synthetic_asset_scores(self):
        ref = json.loads(ASSET.read_text())
        self.assertEqual(ref["status_label"], "synthetic")
        rows = [{"track": "t1", "layer": str(la), "deposit_keV": 9.0, "path_cm": 1.0, "momentum_GeV": 2.0,
                 "gain": 1.0, "xe_pressure_mbar": 850, "temperature_C": 20} for la in range(6)]
        with tempfile.TemporaryDirectory() as workdir:
            hp = Path(workdir) / "hits.csv"
            write_csv(hp, rows)
            code, out = run("score", hp, "--references", ASSET)
        self.assertEqual(code, 0, out)
        self.assertEqual(out["tracks"][0]["status"], "ok")
        self.assertGreater(out["tracks"][0]["llr"]["e/pi"], 0)
        self.assertEqual(out["references"]["reference_status_label"], "synthetic")


def binom_cdf(k, n, p):
    return sum(math.comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(k + 1))


class Efficiency(unittest.TestCase):
    def test_working_point_and_exact_intervals(self):
        rows = [{"llr": v, "species": "e", "momentum_GeV": 1.5} for v in range(1, 11)]
        rows += [{"llr": v - 0.5, "species": "pi", "momentum_GeV": 1.5} for v in (1, 2, 3, 4, 9)]
        rows += [{"llr": v, "species": "e", "momentum_GeV": 5.0} for v in range(1, 11)]
        rows += [{"llr": -1, "species": "pi", "momentum_GeV": 5.0} for _ in range(7)]
        with tempfile.TemporaryDirectory() as workdir:
            vp = Path(workdir) / "v.csv"
            write_csv(vp, rows)
            code, out = run("efficiency", vp, "--signal-label", "e", "--background-label", "pi", "--bins",
                            "1,3,10", "--signal-efficiency", 0.8, "--cl", 0.9)
        self.assertEqual(code, 0, out)
        b0, b1 = out["bins"]
        self.assertEqual(b0["threshold"], 3.0)  # the 8 largest of 1..10 are >= 3
        self.assertEqual((b0["signal"]["passed"], b0["background"]["passed"]), (8, 2))  # 3.5 and 8.5
        self.assertEqual(b0["rejection"], 2.5)
        a = 0.05
        lo, hi = b0["background"]["interval"]
        self.assertLess(abs(1 - binom_cdf(1, 5, lo) - a), 1e-9)  # P(X >= 2 | lo) = a
        self.assertLess(abs(binom_cdf(2, 5, hi) - a), 1e-9)  # P(X <= 2 | hi) = a
        self.assertIsNone(b1["rejection"])
        self.assertLess(abs(binom_cdf(0, 7, 1 / b1["rejection_lower_limit"]) - a), 1e-9)


class Cli(unittest.TestCase):
    def test_help_isolated_and_missing_file(self):
        res = subprocess.run([sys.executable, "-I", str(TOOL), "--help"], capture_output=True, text=True,
                             timeout=120)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("negative-control", res.stdout)
        code, out = run("score", "/nonexistent/hits.csv", "--references", "/nonexistent/ref.json")
        self.assertEqual((code, out["status"]), (2, "rejected"))

    def test_python39_grammar(self):
        import ast
        ast.parse(TOOL.read_text(), feature_version=(3, 9))


if __name__ == "__main__":
    unittest.main()
