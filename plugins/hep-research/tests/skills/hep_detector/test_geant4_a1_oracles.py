"""Geant4 program stage A1 (sci-fix evidence): exhaustive domains against SciPy's own Welch tests.

Three rules (isolation, negative control judged on the observable, equivalence gate) are run through the command lines
of geant4_benchmarks.py and check_geant4_study.py in a form that the commits before the corrections read too: a
benchmark entry names both the per-event CSV (read before CV-A1) and the block summary of the same events (read
since), with the single negative_control key both accept; the gate reads legacy single-run summaries. One event per
block, so a bootstrap over events and a batch mean over blocks estimate the same standard error, and a difference
between the commits is the rule, not the error estimator.

Expected values never come from the plugin: the reference stopping power is the printed ionization loss of a 300 MeV
muon in silicon (PDG muon table, 1.665 MeV cm2/g, row of examples/geant4-thin-silicon/refdata/pdg-silicon-2024.json,
which test_geant4_benchmarks.py shows the script's Bethe formula to match within 0.3 %); the detection limit a control
is compared with uses the confidence interval of scipy.stats.ttest_ind (Welch); the gate uses two one-sided
scipy.stats Welch tests. The quantile 0.977, the factor 1.1, the level 0.05 and the se target are the rules' declared
numbers (program spec A1.8, A1.10), not calibrated here. All events SYNTHETIC."""
import contextlib
import importlib.util
import io
import itertools
import json
import math
import statistics
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
SCRIPTS = PLUGIN / "skills" / "hep-detector" / "scripts"
ASSETS = PLUGIN / "skills" / "hep-detector" / "assets"
REF = PLUGIN / "examples" / "geant4-thin-silicon" / "refdata" / "pdg-silicon-2024.json"
sys.path.insert(0, str(PLUGIN))
try:
    from scipy import stats
except ImportError:
    stats = None
try:
    import sympy
except ImportError:
    sympy = None
try:
    from core.simulation import summary as S  # the block summary; the isolation commits read only the CSV
except ImportError:
    S = None

K = 16                                  # blocks of one event
ZIGZAG = [(-1) ** i for i in range(K)]  # mean 0: block means m (1 + s) and m (1 - s)
TRANSMITTED = [{"column": "primary_fate", "op": "==", "value": 1},
               {"column": "primary_end_process", "op": "==", "value": "Transportation"}]
ION, DENSITY, THICK_CM = 1.665, 2.329, 0.03   # PDG table row T = 300 MeV; silicon; 0.3 mm
LOSS = ION * DENSITY * THICK_CM         # MeV, the reference energy loss


def silicon():
    v = json.loads(REF.read_text(encoding="utf-8"))["values"]
    st = {k: x for k, x in v["sternheimer"].items() if k != "I_eV"}
    return {"name": "Si_study", "density_g_cm3": DENSITY, "z_over_a": 14 / 28.0855,
            "mean_excitation_eV": v["mean_excitation_eV"], "sternheimer": st, "reference_origin": "independent",
            "reference_source": "PDG atomic and nuclear properties, silicon, 2024 (test copy)"}


def losses(rel, spread):
    """The K block (= event) energy losses with mean (1 + rel) LOSS and relative scatter `spread` of the reference."""
    return [LOSS * (1 + rel + spread * z) for z in ZIGZAG]


class _Bench(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d = Path(t.name)
        (self.d / "study.json").write_text(json.dumps({"schema": "geant4-study-spec/1", "materials": [silicon()]}))

    def events(self, name, loss):
        rows = [{"event": i, "primary_eloss_MeV": v, "edep_Si_MeV": v, "primary_fate": 1,
                 "primary_end_process": "Transportation"} for i, v in enumerate(loss)]
        (self.d / f"{name}.csv").write_text("# SIMULATION\n" + ",".join(rows[0]) + "\n" + "".join(
            ",".join(map(repr, r.values())).replace("'", "") + "\n" for r in rows))
        if S is not None:
            decl = [{"name": "loss", "source_column": "primary_eloss_MeV", "selection": TRANSMITTED,
                     "bins": {"lo": 0.0, "hi": 1.0, "width": 0.004}}]
            (self.d / f"{name}.json").write_text(json.dumps(S.build(rows, decl, 1, len(rows))))
        return {"csv": f"{name}.csv", "summary": f"{name}.json"}

    def run_record(self, name, world="G4_Galactic", materials=(), slabs=("Si",), repeat=1):
        kinds = {"Si": {"name": "Si", "material": "Si_study", "thickness_mm": 0.3, "sensitive": True},
                 "Ab": {"name": "Ab", "material": "G4_W", "thickness_mm": 3.5}}
        sim = {"geometry": {"lateral_mm": 10.0, "layers": [{"repeat": repeat, "slabs": [kinds[s] for s in slabs]}],
                            "world": {"material": world, "scale": 1.2}},
               "materials": [{"name": "Si_study", "z": 14, "a_g_mole": 28.0855, "density_g_cm3": DENSITY}, *materials]}
        (self.d / name).write_text(json.dumps({"artifact_type": "computational-run", "artifact_id": name[:-5],
                                               "extension": {"simulation": sim}}))
        return name

    def entry(self, nominal, control, injected, **over):
        return {"benchmark": "stopping-power", **nominal, "observable": "loss", "particle": "mu-", "energy_MeV": 300.0,
                "material": "Si_study", "slab": "Si", "thickness_mm": 0.3, "run_record": self.record,
                "tolerance": {"reference_accuracy_relative": 0.03, "k_sigma": 3},
                "negative_control": {**control, "injected": "density", "injected_relative": injected}, **over}

    def bench(self, entries):
        (self.d / "cfg.json").write_text(json.dumps({"schema": "geant4-benchmarks/1", "study_spec": "study.json",
                                                     "benchmarks": entries}))
        p = subprocess.run([sys.executable, "-B", str(SCRIPTS / "geant4_benchmarks.py"), "run", "--config",
                            str(self.d / "cfg.json")], capture_output=True, text=True, timeout=300)
        out = json.loads(p.stdout)
        self.assertIn("benchmarks", out, out)
        self.assertEqual(len(out["benchmarks"]), len(entries))
        return out["benchmarks"]


def welch_detection_limit(nominal, control):
    """tol + |rel| + t_0.977(nu) SE(shift): the half-width of SciPy's Welch confidence interval at 0.954 (0.977 on
    each side) is t_0.977(nu) SE of the difference of the means."""
    ci = stats.ttest_ind(control, nominal, equal_var=False).confidence_interval(0.954)
    mean = statistics.fmean(nominal)
    tol = 0.03 + 3 * float(stats.sem(nominal)) / mean
    rel = mean / LOSS - 1
    return tol + abs(rel) + (ci.high - ci.low) / 2 / LOSS


@unittest.skipUnless(stats, "the oracle is scipy.stats")
class NegativeControls(_Bench):
    def setUp(self):
        super().setUp()
        self.record = self.run_record("run.json")

    def limits(self, ratios, shifts, rels=(-0.01, 0.0, 0.01), scatters=(0.01, 0.02)):
        """[(case, benchmark, nominal losses, control losses)] over nominal offset x scatter x control scatter x shift."""
        cases = list(itertools.product(rels, scatters, ratios, shifts))
        runs = [(losses(rel, s), losses(rel + shift, ratio * s)) for rel, s, ratio, shift in cases]
        out = self.bench([self.entry(self.events(f"n{i}", nom), self.events(f"c{i}", ctl), case[3])
                          for i, (case, (nom, ctl)) in enumerate(zip(cases, runs))])
        return [(case, b, *d) for case, b, d in zip(cases, out, runs)]

    def assert_welch_limits(self, rows):
        """The reported limit is that of SciPy's Welch interval. Tolerance, fixed beforehand: 0.004 for the reference (0.3 %
        on |rel| and the tolerance terms)."""
        wrong = []
        for case, b, nom, ctl in rows:
            dl = welch_detection_limit(nom, ctl)
            if abs(b["detection_limit_relative"] - dl) > 0.004:
                wrong.append((case, round(b["detection_limit_relative"], 4), round(dl, 4)))
        self.assertEqual(wrong, [], f"{len(wrong)} of {len(rows)} cases wrong")

    def test_detection_limit_of_controls_no_wider_than_the_nominal(self):
        """GEANT4-DETECTION-LIMIT (the quantile of the shift's SE): 24 benchmarks, control scatter 1/2 and 1 times the
        nominal one, shift +-0.2. Wider controls: see the next test."""
        rows = self.limits((0.5, 1), (0.2, -0.2))
        self.assertEqual(len(rows), 24)
        self.assert_welch_limits(rows)

    def test_detection_limit_of_wide_controls_and_large_shifts(self):
        """GEANT4-LOSS-SE-OWN-MEAN: control scatter 2, 4 and 8 times the nominal one, shift +-0.2 and +-0.5."""
        rows = self.limits((2, 4, 8), (0.2, -0.2, 0.5, -0.5))
        self.assertEqual(len(rows), 72)
        self.assert_welch_limits(rows)

    @unittest.skipUnless(sympy, "the closed form comes from SymPy")
    def test_standard_error_of_the_shift_in_closed_form(self):
        """GEANT4-LOSS-SE-OWN-MEAN. SymPy's variance of one block drawn from the K blocks r + s and r - s (units of the
        reference) gives the SE of a mean of K blocks, sqrt(var / (K - 1)), so the SE of shift = (control - nominal) /
        reference: r, and with it the shift, drops out. Tolerance: 1 % for the reference."""
        from sympy.stats import FiniteRV, variance
        r, s_n, s_c = sympy.symbols("r s_n s_c", positive=True)

        def squared_se(s):
            half = sympy.Rational(1, 2)
            return variance(FiniteRV("block", {r + s: half, r - s: half})) / (K - 1)
        se = sympy.simplify(sympy.sqrt(squared_se(s_n) + squared_se(s_c)))
        self.assertEqual(se.free_symbols, {s_n, s_c})
        for (rel, s, ratio, shift), b, _, _ in self.limits((1, 4), (0.05, 0.2, -0.2, 0.5, -0.5), rels=(0.0, 0.02)):
            with self.subTest(rel=rel, scatter=s, ratio=ratio, shift=shift):
                want = float(se.subs({s_n: s, s_c: ratio * s}))
                self.assertLess(abs(b["negative_control"]["controls"][0]["se_of_shift"] / want - 1), 0.01)

    def test_detection_limit_does_not_depend_on_the_shift(self):
        """Invariant of the same rule: with fixed scatters every shift has the same limit."""
        by_scatter = {}
        for (_, s, ratio, _), b, _, _ in self.limits((1, 4), (0.05, 0.2, -0.2, 0.5, -0.5), rels=(0.0,)):
            by_scatter.setdefault((s, ratio), []).append(b["detection_limit_relative"])
        for case, limits in by_scatter.items():
            with self.subTest(case=case):
                self.assertLess(max(limits) - min(limits), 1e-4)  # each reference is taken at the mean energy of its run

    def test_the_oracle_rejects_a_standard_error_in_units_of_the_own_mean(self):
        """Negative control: the rule before the correction (each SE divided by the mean of its own run), rebuilt here, is off
        SciPy's limit by more than the tolerance for every control four times wider that is shifted by -0.5."""
        for s in (0.01, 0.02):
            nom, ctl = losses(0.0, s), losses(-0.5, 4 * s)
            own = [float(stats.sem(x)) / statistics.fmean(x) for x in (nom, ctl)]
            nu = (own[0] ** 2 + own[1] ** 2) ** 2 / ((own[0] ** 4 + own[1] ** 4) / (K - 1))
            before = 0.03 + 3 * own[0] + stats.t.ppf(0.977, nu) * math.hypot(*own)
            self.assertGreater(before - welch_detection_limit(nom, ctl), 2 * 0.004)

    def test_small_shifts_were_right_before(self):
        """Negative control: for a shift of 0.1 % the own mean and the reference are the same number to 0.1 %."""
        self.assert_welch_limits(self.limits((1, 4), (0.001, -0.001), rels=(0.0,)))

    def test_control_judged_on_its_shift_whatever_was_declared(self):
        """GEANT4-CONTROL-SHIFT. Domain: true shift of the observable {0.01, 0.055, 0.08, 0.2, 0.5} of either sign x
        declared injection {0.01, 0.055, 0.5, -0.055, -0.5}: 50 benchmarks. Oracle: the control is caught when its
        own mean is off the printed reference by more than its tolerance, and it is at the claimed limit exactly when
        it is caught and |shift| <= 1.1 DL with the Welch DL above, whatever injection was declared. No case lies
        within 0.004 of either threshold (the 0.3 % of the reference, and the script's scaling of the control's SE by
        the control's own mean, below 0.1 % of the reference where a verdict is close)."""
        nom = losses(0.0, 0.02)
        n = self.events("nominal", nom)
        entries, want = [], []
        for i, (size, sign) in enumerate(itertools.product((0.01, 0.055, 0.08, 0.2, 0.5), (1, -1))):
            ctl = losses(sign * size, 0.02)
            files = self.events(f"c{i}", ctl)
            dl = welch_detection_limit(nom, ctl)
            tol_c = 0.03 + 3 * float(stats.sem(ctl)) / statistics.fmean(ctl)
            self.assertGreater(min(abs(size - tol_c), abs(size - 1.1 * dl)), 0.004)
            for declared in (0.01, 0.055, 0.5, -0.055, -0.5):
                entries.append(self.entry(n, files, declared))
                want.append((sign * size, declared, size > tol_c, size > tol_c and size <= 1.1 * dl))
        got = [(b["negative_control"]["status"] == "caught", b["negative_control"]["at_claimed_detection_limit"])
               for b in self.bench(entries)]
        wrong = [(w, g) for w, g in zip(want, got) if w[2:] != g]
        self.assertEqual(len(want), 50)
        self.assertEqual({w[2:] for w in want}, {(True, True), (True, False), (False, False)})
        self.assertEqual(wrong, [], f"{len(wrong)} of 50 cases wrong")


class IsolatedTarget(_Bench):
    def test_validation_evidence_only_from_an_isolated_target(self):
        """GEANT4-ISOLATION. Domain: worlds (G4_Galactic, a declared material of 1e-25 g/cm3, one of 1e-5 g/cm3,
        G4_AIR) x placements (the target alone; an absorber beside it, outside or inside the target; two repeats of
        the pair inside it), 16 run records, and an entry without a run record; every benchmark passes and its
        control is caught. Oracle: evidence exactly when the world is a vacuum and nothing outside the target is
        placed (program spec A1.3), a truth table written here."""
        gas = {"z": 1, "a_g_mole": 1.008}
        worlds = {"G4_Galactic": (True, []), "Vac": (True, [{"name": "Vac", "density_g_cm3": 1e-25, **gas}]),
                  "Gas": (False, [{"name": "Gas", "density_g_cm3": 1e-5, **gas}]), "G4_AIR": (False, [])}
        placements = {"alone": (True, ("Si",), 1, ["Si"]), "absorber outside": (False, ("Si", "Ab"), 1, ["Si"]),
                      "absorber inside": (True, ("Si", "Ab"), 1, ["Si", "Ab"]),
                      "two repeats": (True, ("Si", "Ab"), 2, ["Si", "Ab"])}
        self.record = None
        nominal, control = self.events("n", losses(0.0, 0.01)), self.events("c", losses(0.2, 0.01))
        entries, want = [], []
        for i, ((world, (vacuum, mats)), (label, (inside, slabs, repeat, target))) in enumerate(
                itertools.product(worlds.items(), placements.items())):
            entries.append(self.entry(nominal, control, 0.2, target_slabs=target, run_record=self.run_record(
                f"run{i}.json", world, mats, slabs, repeat)))
            want.append(((world, label), vacuum and inside))
        entries.append({k: v for k, v in entries[0].items() if k != "run_record"})
        want.append((("no run record", ""), False))
        out = self.bench(entries)
        self.assertEqual({(b["verdict"], b["negative_control"]["status"]) for b in out}, {("pass", "caught")})
        wrong = [(case, b["validation_evidence"]) for b, (case, w) in zip(out, want) if b["validation_evidence"] != w]
        self.assertEqual((len(want), sum(w for _, w in want)), (17, 6))
        self.assertEqual(wrong, [], f"{len(wrong)} of 17 cases wrong")


@unittest.skipUnless(stats, "the oracle is scipy.stats")
class EquivalenceGate(unittest.TestCase):
    TOL, M = 0.01, 3   # relative tolerance of mean_deposit_MeV; three observables x one parameter

    def _summary(self, d, name, cut, mean, se, ls):
        st = {"default_cut_mm": cut, "step_limit_mm": 0.0, "em_constructor": ls["physics"].get("em_constructor"),
              "reference_list": ls["physics"].get("reference_list"), "ui_commands": [],
              "particle": ls["gun"]["particle"], "energy_MeV": ls["gun"]["energy_MeV"]}
        flat = {"mpv_deposit_MeV": 0.084, "mpv_loss_MeV": 0.084, "tail_fraction": 0.03}
        p = d / f"{name}.json"
        p.write_text(json.dumps({
            "schema": "geant4-run-summary/1", "run_record": {"artifact_id": name, "sha256": "0" * 64},
            "csv": {"name": "x.csv", "sha256": "0" * 64}, "events": 10 ** 6, "settings": st, "spec_sha256": None,
            "data_path_problems": [], "datasets_content_match": True, "bootstrap": {"resamples": 200, "seed": 1},
            "observables": {"mean_deposit_MeV": {"value": mean, "se": se},
                            **{k: {"value": v, "se": 1e-6 * v} for k, v in flat.items()}}}))
        return p

    def test_gate_against_two_one_sided_welch_tests(self):
        """GEANT4-GATE-IUT. Domain: relative difference between the two finest cuts -1.5 to 1.5 tolerances in steps
        of 0.25 x relative se of each point {0.05, 0.1, 0.15, 0.2, 0.3, 0.5} tolerances: 78 gates; the other two
        observables agree. Oracle: scipy.stats.ttest_ind_from_stats on samples of 10^6 with those means and standard
        errors. Pass (exit 0): both one-sided tests reject a difference beyond the tolerance at 0.05 and each point
        meets the se target tol / (4 sqrt 2); fail (1): one of them shows a difference beyond it at 0.05 / 3;
        otherwise incomplete (3)."""
        spec = importlib.util.spec_from_file_location("check_geant4_study_oracle", SCRIPTS / "check_geant4_study.py")
        with mock_path(SCRIPTS):
            study_tool = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(study_tool)
        n, b, tol = 10 ** 6, 0.1, self.TOL

        def p_less(a, limit, se):   # Welch: evidence for a < limit
            return float(stats.ttest_ind_from_stats(a, se * math.sqrt(n), n, limit, se * math.sqrt(n), n,
                                                    equal_var=False, alternative="less").pvalue)
        wrong, seen = [], set()
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            (d / "geant4-layered-sim.example.json").write_bytes(
                (ASSETS / "geant4-layered-sim.example.json").read_bytes())
            ls = json.loads((d / "geant4-layered-sim.example.json").read_text(encoding="utf-8"))
            study = json.loads((ASSETS / "geant4-study-spec.example.json").read_text(encoding="utf-8"))
            study["physics"]["layered_sim_spec"] = "geant4-layered-sim.example.json"
            (d / "study.json").write_text(json.dumps(study))
            self.assertEqual(study["convergence_plan"]["tolerance_relative"]["mean_deposit_MeV"], tol)
            self.assertEqual(len(study["convergence_plan"]["observables"]), self.M)
            for i, rel_se in itertools.product(range(-6, 7), (0.05, 0.1, 0.15, 0.2, 0.3, 0.5)):
                a, se = b * (1 + 0.25 * i * tol), rel_se * tol * b
                inside = max(p_less(a, b * (1 + tol), se), p_less(b * (1 - tol), a, se))   # TOST p-value
                outside = min(p_less(b * (1 + tol), a, se), p_less(a, b * (1 - tol), se))
                self.assertGreater(min(abs(inside - 0.05), abs(outside - 0.05 / self.M)), 1e-4)
                want = (0 if inside <= 0.05 and rel_se * tol <= tol / (4 * math.sqrt(2)) else
                        1 if outside <= 0.05 / self.M else 3)
                args = ["run", "--spec", str(d / "study.json")]
                for name, cut, mean in (("a", 0.01, a), ("b", 0.03, b), ("c", 0.1, b)):
                    args += ["--summary", f"scan={self._summary(d, name, cut, mean, se, ls)}"]
                with contextlib.redirect_stdout(io.StringIO()):
                    code = study_tool.main(args)
                seen.add(want)
                if code != want:
                    wrong.append((0.25 * i, rel_se, code, want))
        self.assertEqual(seen, {0, 1, 3})
        self.assertEqual(wrong, [], f"{len(wrong)} of 78 gates wrong")


@contextlib.contextmanager
def mock_path(folder):
    """The script's folder first on sys.path while it is imported (it imports its sibling geant4_benchmarks)."""
    sys.path.insert(0, str(folder))
    try:
        yield
    finally:
        sys.path.remove(str(folder))


if __name__ == "__main__":
    unittest.main()
