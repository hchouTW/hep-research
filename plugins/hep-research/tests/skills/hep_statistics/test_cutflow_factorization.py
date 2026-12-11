"""cutflow_factorization.py (hep-statistics SEL-3): oracles, exact acceptance, coverage, negative benchmarks, ledger
propagation and metamorphic relations (spec Part B section 6.6 SEL-3, section 7.1). All inputs SYNTHETIC.

The acceptance follows the pre-registration docs/dev/hep-statistics-plan/studies/SEL-3/
factorization-acceptance.prereg.json (development record; source repository only): grids, configurations, toy
counts, seeds and tolerances are read from that file."""
import contextlib
import hashlib
import importlib.util
import io
import itertools
import json
import math
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

PLUGIN = Path(__file__).resolve().parents[3]
SCRIPT = PLUGIN / "skills" / "hep-statistics" / "scripts" / "cutflow_factorization.py"
PREREG = PLUGIN / "docs" / "dev" / "hep-statistics-plan" / "studies" / "SEL-3" / "factorization-acceptance.prereg.json"

try:
    import numpy as np
    from scipy import special, stats
except ImportError:  # pragma: no cover
    np = special = stats = None


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def record(name, value):
    """Print a measured number that the record and VALIDATION.md quote (set SEL3_PRINT_RECORDED=1 to see them)."""
    if os.environ.get("SEL3_PRINT_RECORDED") == "1":
        print(f"RECORDED {name}: {json.dumps(value)}", file=sys.stderr)


def ledger(out):
    return {i["name"]: i for i in out["assumption_ledger"]}


def write_cutflow(folder, name, steps, events, weights="unit", weight_value=None, semantics="predicate",
                  initial_count=None, kind="mc", step_weights=None, with_events=True):
    """A cutflow/1 document and its event table. steps: [(name, parent)], the root first; events: [{"flags":
    {step: 1 | 0 | None}, "w": weight, "sw": {step: weight after that step}}]; the yields are computed from the
    events (cumulative survival along the path), so the document passes contracts/cutflow.py."""
    folder = Path(folder)
    root = steps[0][0]
    parent = dict(steps)
    names = [s for s, _ in steps]
    step_weights = step_weights or []
    cols = ["evt"] + (["w"] if weights != "unit" else []) + [f"f_{s}" for s in names[1:]] + [f"sw_{s}" for s in step_weights]
    lines = [",".join(cols)]
    acc = {s: [] for s in names}
    for i, e in enumerate(events):
        surv, wt = {root: True}, {root: e.get("w", 1.0)}
        for s in names[1:]:
            v = e["flags"].get(s)
            surv[s] = (surv[parent[s]] and v == 1) if semantics == "predicate" else v == 1
            wt[s] = e["sw"][s] if s in step_weights else wt[parent[s]]
        for s in names:
            if surv[s]:
                acc[s].append(wt[s])
        row = [str(i)] + ([repr(e.get("w", 1.0))] if weights != "unit" else [])
        row += ["" if e["flags"].get(s) is None else str(e["flags"][s]) for s in names[1:]]
        row += [repr(e["sw"][s]) for s in step_weights]
        lines.append(",".join(row))
    csv_bytes = ("\n".join(lines) + "\n").encode()
    (folder / f"{name}.csv").write_bytes(csv_bytes)
    yields = {}
    for s in names:
        ws = acc[s]
        if weights == "unit" or weights == "constant":
            yields[s] = {"n": len(ws)}
        else:
            yields[s] = {"n": len(ws), "sumw": math.fsum(ws), "sumw2": math.fsum(x * x for x in ws)}
        if s in step_weights:
            yields[s]["weight_change"] = {"description": "synthetic scale factor", "kind": "scale-factor"}
    sample = {"name": "s", "kind": kind, "status_label": "synthetic", "weights": weights, "yields": yields}
    if kind == "mc":
        sample.update(generator="synthetic", normalization={"applied": False})
    if weight_value is not None:
        sample["weight_value"] = weight_value
    if initial_count:
        sample["initial_count"] = initial_count
    if with_events:
        ev = {"path": f"{name}.csv", "sha256": hashlib.sha256(csv_bytes).hexdigest(), "format": "csv",
              "key_columns": ["evt"], "flag_semantics": semantics, "flag_columns": {s: f"f_{s}" for s in names[1:]}}
        if weights != "unit":
            ev["weight_column"] = "w"
        if step_weights:
            ev["step_weight_columns"] = {s: f"sw_{s}" for s in step_weights}
        sample["events"] = ev
    doc = {"schema": "cutflow/1", "cutflow_id": name, "required_extensions": [],
           "steps": [{"name": s, "kind": "initial" if p is None else "selection", "parent": p, "definition": f"cut {s}"}
                     for s, p in steps], "samples": [sample]}
    path = folder / f"{name}.json"
    path.write_text(json.dumps(doc))
    return path


CHAIN2 = [("all", None), ("A", "all"), ("B", "A")]
CHAIN3 = [("all", None), ("A", "all"), ("B", "A"), ("C", "B")]


def cell_events(cells, weights=None):
    """Events of a 2x2 table of cuts A, B (full predicates); weights: per-cell weight (default 1)."""
    out = []
    for key, n in cells.items():
        w = 1.0 if weights is None else weights[key]
        out += [{"flags": {"A": int(key[0]), "B": int(key[1])}, "w": w}] * n
    return out


@unittest.skipIf(np is None, "NumPy and SciPy needed")
class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if str(PLUGIN) not in sys.path:
            sys.path.insert(0, str(PLUGIN))
        cls.f = load(SCRIPT, "cutflow_factorization_under_test")
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = Path(cls.tmp.name)
        cls.prereg = json.loads(PREREG.read_text(encoding="utf-8"))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def run_tool(self, *args, appl=None):
        """In-process main(): (exit code, parsed stdout)."""
        argv = [str(a) for a in args]
        if appl is not None:
            p = self.dir / "appl.json"
            p.write_text(json.dumps(appl))
            argv += ["--applicability", str(p)]
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            try:
                code = self.f.main(argv)
            except SystemExit as exc:
                code = exc.code
        return code, json.loads(buf.getvalue())

    def cutflow(self, name, steps, events, **kw):
        return write_cutflow(self.dir, name, steps, events, **kw)


class Oracles(Base):
    def test_fisher_pvalue_equals_scipy_and_the_hypergeometric_sum(self):
        for t in ((3, 2, 1, 4), (0, 5, 5, 0), (10, 0, 0, 10), (2, 7, 8, 3), (0, 0, 3, 4), (12, 30, 25, 40), (1, 0, 0, 0)):
            mine = self.f.fisher_pvalue(*t)
            ref = stats.fisher_exact([[t[0], t[1]], [t[2], t[3]]]).pvalue
            self.assertAlmostEqual(mine, ref, delta=1e-12 + 1e-9 * ref, msg=t)
            n11, n10, n01, n00 = t
            r1, c1, n = n11 + n10, n11 + n01, sum(t)
            pmf = {x: math.comb(r1, x) * math.comb(n - r1, c1 - x) / math.comb(n, c1)
                   for x in range(max(0, r1 + c1 - n), min(r1, c1) + 1)}
            hand = sum(v for v in pmf.values() if v <= pmf[n11] * (1 + 1e-7))
            self.assertAlmostEqual(mine, min(1.0, hand), places=12)

    def test_correction_factor_variance_equals_the_multinomial_closed_form(self):
        for c in ({"11": 30, "10": 10, "01": 20, "00": 40}, {"11": 5, "10": 1, "01": 2, "00": 90}):
            w = {k: float(v) for k, v in c.items()}
            out = self.f.correction_factor(w, w, 0.6827)
            n11, na, nb, n = c["11"], c["11"] + c["10"], c["11"] + c["01"], sum(c.values())
            closed = 1 / n11 - 1 / na - 1 / nb + 2 * n11 / (na * nb) - 1 / n
            self.assertAlmostEqual(out["sigma_log"] ** 2, closed, places=14)
            self.assertAlmostEqual(out["value"], n11 * n / (na * nb), places=14)
            z = stats.norm.ppf(0.5 + 0.6827 / 2)
            self.assertAlmostEqual(out["interval"][0], out["value"] * math.exp(-z * out["sigma_log"]), places=12)

    def test_conditional_odds_ratio_interval_equals_a_noncentral_hypergeometric_inversion(self):
        n11, n10, n01, n00 = 7, 3, 4, 9
        r1, c1, n = n11 + n10, n11 + n01, n11 + n10 + n01 + n00
        xs = range(max(0, r1 + c1 - n), min(r1, c1) + 1)
        base = {x: math.comb(r1, x) * math.comb(n - r1, c1 - x) for x in xs}

        def tail(psi, upper):
            tot = sum(base[x] * psi ** x for x in xs)
            return sum(base[x] * psi ** x for x in xs if (x >= n11 if upper else x <= n11)) / tot

        def root(fn, lo, hi):
            for _ in range(200):
                mid = math.sqrt(lo * hi)
                lo, hi = (mid, hi) if fn(mid) < 0 else (lo, mid)
            return math.sqrt(lo * hi)

        a = 1 - 0.95
        lo = root(lambda psi: tail(psi, True) - a / 2, 1e-6, 1e6)
        hi = root(lambda psi: a / 2 - tail(psi, False), 1e-6, 1e6)
        out = self.f.odds_ratio({k: float(v) for k, v in zip(self.f.CELLS, (n11, n10, n01, n00))}, {},
                                dict(zip(self.f.CELLS, (n11, n10, n01, n00))), 0.95)
        self.assertAlmostEqual(out["interval"][0], lo, delta=1e-6 * lo)
        self.assertAlmostEqual(out["interval"][1], hi, delta=1e-6 * hi)
        self.assertAlmostEqual(out["sample"], n11 * n00 / (n10 * n01), places=12)

    def test_n_minus_one_interval_is_the_sel1_interval(self):
        events = cell_events({"11": 30, "10": 10, "01": 20, "00": 40})
        p = self.cutflow("nm1", CHAIN2, events)
        code, out = self.run_tool("n-minus-one", "--cutflow", p, "--cuts", "A,B", "--cl", 0.95)
        self.assertEqual(code, 0)
        eff = load(SCRIPT.with_name("efficiency.py"), "efficiency_oracle")
        rows = {r["cut"]: r for r in out["n_minus_one"]}
        self.assertEqual(rows["A"]["interval"], list(eff.wilson(30, 50, 0.95)))   # pass all / pass B
        self.assertEqual(rows["B"]["interval"], list(eff.wilson(30, 40, 0.95)))   # pass all / pass A
        self.assertEqual((rows["A"]["events_passing_others"], rows["A"]["events_passing_all"]), (50, 30))

    def test_negative_quadrature_of_independent_relative_errors_overstates_the_correction_error(self):
        """Counterexample for the reference: adding the relative errors of eps_AB, eps_A and eps_B in quadrature as if
        independent ignores that they share events; at independence the correct Var(log C) is (1-pA)(1-pB)/(N pA pB),
        far below the naive sum."""
        n, pa, pb = 1000, 0.5, 0.6
        c = {"11": 300, "10": 200, "01": 300, "00": 200}
        w = {k: float(v) for k, v in c.items()}
        correct = self.f.correction_factor(w, w, 0.6827)["sigma_log"] ** 2
        naive = (1 - 0.3) / 300 + (1 - pa) / 500 + (1 - pb) / 600
        self.assertAlmostEqual(correct, (1 - pa) * (1 - pb) / (n * pa * pb), places=12)
        self.assertGreater(naive, 3 * correct)


class ExactRecovery(Base):
    """Pre-registration part B: estimates on constructed events equal the population values."""

    def setUp(self):
        self.cfg = {c["name"]: c for c in self.prereg["part_B_exact_recovery"]["configurations"]}

    def check(self, got, want):
        tol = 1e-12 * max(1.0, abs(want))
        self.assertLessEqual(abs(got - want), tol, (got, want))

    def recover(self, name, events, **kw):
        truth = self.cfg[name]["truth"]
        p = self.cutflow(name, CHAIN2, events, **kw)
        code, fac = self.run_tool("factorization", "--cutflow", p, "--cuts", "A,B")
        self.assertEqual(code, 0, fac)
        pair = fac["pairs"][0]
        self.check(pair["correction_factor"]["value"], truth["correction_factor"])
        self.check(pair["odds_ratio"]["sample"], truth["odds_ratio"])
        self.check(pair["eps_AB"] / pair["product_eps_A_eps_B"], truth["correction_factor"])
        code, nm1 = self.run_tool("n-minus-one", "--cutflow", p, "--cuts", "A,B")
        self.assertEqual(code, 0, nm1)
        for r in nm1["n_minus_one"]:
            self.check(r["estimate"], truth["n_minus_one"][r["cut"]])

    def test_two_cuts_correlated(self):
        c = self.cfg["two-cuts-correlated"]["cells_AB"]
        self.recover("two-cuts-correlated", cell_events(c))

    def test_two_cuts_correlated_constant_weight(self):
        c = self.cfg["two-cuts-correlated-constant-weight-2"]["cells_AB"]
        self.recover("two-cuts-correlated-constant-weight-2", cell_events(c, dict.fromkeys(c, 2.0)), weights="constant",
                     weight_value=2.0)

    def test_two_cuts_independent(self):
        c = self.cfg["two-cuts-independent"]["cells_AB"]
        self.recover("two-cuts-independent", cell_events(c))

    def test_two_cuts_weighted_cells(self):
        c = self.cfg["two-cuts-weighted-cells"]["cells_AB"]
        self.recover("two-cuts-weighted-cells", cell_events(c, {"11": 3.0, "10": 1.0, "01": 1.0, "00": 1.0}),
                     weights="non-negative")

    def test_overlap_three_regions(self):
        steps = [("all", None), ("R1", "all"), ("R2", "all"), ("R3", "all")]
        groups = {(1, 0, 0): 300, (1, 1, 0): 100, (0, 1, 0): 150, (0, 1, 1): 50, (0, 0, 1): 150, (0, 0, 0): 1250}
        events = []
        for (a, b, c), n in groups.items():
            events += [{"flags": {"R1": a, "R2": b, "R3": c}}] * n
        n_r = [400, 300, 200]
        shared = [[400, 100, 0], [100, 300, 50], [0, 50, 200]]
        for model in ("poisson", "fixed"):
            p = self.cutflow(f"ov-{model}", steps, events, initial_count=model)
            code, out = self.run_tool("overlap", "--cutflow", p, "--regions", "R1,R2,R3")
            self.assertEqual(code, 0, out)
            self.assertEqual(out["shared_events"], shared)
            for i in range(3):
                for j in range(3):
                    want = shared[i][j] - (n_r[i] * n_r[j] / 2000 if model == "fixed" else 0.0)
                    self.check(out["covariance"][i][j], want)


class ExactSuperUniformity(Base):
    """Pre-registration part A: P(p <= alpha) <= alpha by exact summation under independence."""

    def test_fisher_pvalues_are_super_uniform(self):
        a = self.prereg["part_A_super_uniformity"]
        worst = -1.0
        ratios = {}
        for n in a["N"]:
            tables = [(x, y, z, n - x - y - z) for x in range(n + 1) for y in range(n + 1 - x) for z in range(n + 1 - x - y)]
            cache = {}
            pv = []
            for t in tables:
                key = (t[0] + t[1], t[0] + t[2])
                if key not in cache:
                    cache[key] = self.f.fisher_pvalues(key[0], key[1], n)
                lo, ps = cache[key]
                pv.append(ps[t[0] - lo])
            pv = np.asarray(pv)
            cnt = np.asarray(tables, dtype=float)
            logcoef = special.gammaln(n + 1) - special.gammaln(cnt + 1).sum(axis=1)
            for pa in a["pA"]:
                for pb in a["pB"]:
                    probs = np.array([pa * pb, pa * (1 - pb), (1 - pa) * pb, (1 - pa) * (1 - pb)])
                    prob = np.exp(logcoef + (cnt * np.log(probs)).sum(axis=1))
                    self.assertAlmostEqual(prob.sum(), 1.0, places=10)
                    for alpha in a["alpha"]:
                        rate = float(prob[pv <= alpha].sum())
                        worst = max(worst, rate - alpha)
                        ratios[n] = max(ratios.get(n, 0.0), rate / alpha)
                        self.assertLessEqual(rate, alpha + 1e-12, (n, pa, pb, alpha, rate))
        self.assertLessEqual(worst, 1e-12)
        record("largest P(p <= alpha) / alpha by N", {n: round(v, 3) for n, v in ratios.items()})

    def test_holm_family_of_three_pairs_controls_the_familywise_rate(self):
        fam = self.prereg["part_A_super_uniformity"]["family"]
        mult = self.f._import("core.stats.multiplicity")
        cells = list(itertools.product((1, 0), repeat=3))   # (A, B, C)

        def compositions(total, parts):
            if parts == 1:
                yield (total,)
                return
            for first in range(total + 1):
                for rest in compositions(total - first, parts - 1):
                    yield (first,) + rest

        cache = {}

        def pval(t):
            if t not in cache:
                cache[t] = self.f.fisher_pvalue(*t)
            return cache[t]

        holm_max = raw_max = 0.0
        for n in fam["N"]:
            comps = list(compositions(n, 8))
            pairs = []
            for comp in comps:
                ps = []
                for i, j in ((0, 1), (0, 2), (1, 2)):
                    t = [0, 0, 0, 0]
                    for cnt, cell in zip(comp, cells):
                        t[(1 - cell[i]) * 2 + (1 - cell[j])] += cnt
                    ps.append(pval(tuple(t)))
                pairs.append(ps)
            cnt = np.asarray(comps, dtype=float)
            logcoef = special.gammaln(n + 1) - special.gammaln(cnt + 1).sum(axis=1)
            for trip in fam["p_triples"]:
                probs = np.array([np.prod([trip[k] if cell[k] else 1 - trip[k] for k in range(3)]) for cell in cells])
                prob = np.exp(logcoef + (cnt * np.log(probs)).sum(axis=1))
                for alpha in fam["alpha"]:
                    err = np.array([any(mult.reject(ps, "holm", alpha)) for ps in pairs])
                    rate = float(prob[err].sum())
                    self.assertLessEqual(rate, alpha + 1e-12, (n, trip, alpha, rate))
                    raw = float(prob[np.array([min(ps) <= alpha for ps in pairs])].sum())   # uncorrected, recorded
                    holm_max, raw_max = max(holm_max, rate / alpha), max(raw_max, raw / alpha)
        self.assertGreater(raw_max, 1.0)   # the uncorrected family exceeds alpha: the correction is needed
        record("largest family rate / alpha, Holm and uncorrected", [round(holm_max, 3), round(raw_max, 3)])

    def test_exact_coverage_of_the_unweighted_delta_interval_is_as_recorded(self):
        """Recorded, not judged (pre-registration recorded_not_judged_exact): exact multinomial summation."""
        c = self.prereg["part_C_weighted_coverage_fast_tier"]
        quoted = {"independent": [0.698, 0.686, 0.684, 0.683], "correlated": [0.656, 0.681, 0.681, 0.682]}
        z = stats.norm.ppf(0.5 + c["C_nominal"] / 2)
        got = {}
        for cfg in c["configurations"]:
            probs = np.array([cfg["cells"][k] for k in self.f.CELLS])
            row = []
            for n in self.prereg["recorded_not_judged_exact"]["N"]:
                t = np.array([(x, y, w, n - x - y - w) for x in range(n + 1) for y in range(n + 1 - x)
                              for w in range(n + 1 - x - y)], dtype=float)
                prob = np.exp(special.gammaln(n + 1) - special.gammaln(t + 1).sum(axis=1) + (t * np.log(probs)).sum(axis=1))
                n11, na, nb = t[:, 0], t[:, 0] + t[:, 1], t[:, 0] + t[:, 2]
                ok = (n11 > 0) & (na > 0) & (nb > 0)
                with np.errstate(all="ignore"):
                    cf = n11 * n / (na * nb)
                    sig = np.sqrt(np.maximum(1 / n11 - 1 / na - 1 / nb + 2 * n11 / (na * nb) - 1 / n, 0.0))
                    covered = ok & (cf * np.exp(-z * sig) <= cfg["true_correction_factor"]) & (
                        cfg["true_correction_factor"] <= cf * np.exp(z * sig))
                row.append(round(float(prob[covered].sum()), 3))
                self.assertLess(float(prob[~ok].sum()), 1e-4)
            got[cfg["name"]] = row
        record("exact delta coverage by N", got)
        for name, want in quoted.items():
            for g, w in zip(got[name], want):
                self.assertAlmostEqual(g, w, delta=0.0015, msg=name)


class WeightedCoverage(Base):
    """Pre-registration part C (section 7.1 coverage, CMB-2 pattern; fast tier, not the acceptance claim)."""

    def test_weighted_correction_factor_interval_covers(self):
        c = self.prereg["part_C_weighted_coverage_fast_tier"]
        cl, delta, toys = c["C_nominal"], c["delta"], c["toys_per_configuration"]
        for cfg in c["configurations"]:
            rng = np.random.default_rng(cfg["seed"])
            probs = [cfg["cells"][k] for k in self.f.CELLS]
            hit = 0
            for _ in range(toys):
                count = rng.poisson(2000)
                cell = rng.choice(4, size=count, p=probs)
                w = rng.gamma(4.0, 0.25, size=count)
                ws = np.bincount(cell, weights=w, minlength=4)
                ss = np.bincount(cell, weights=w * w, minlength=4)
                out = self.f.correction_factor(dict(zip(self.f.CELLS, ws)), dict(zip(self.f.CELLS, ss)), cl)
                lo, hi = out["interval"]
                hit += lo <= cfg["true_correction_factor"] <= hi
            self.assertGreaterEqual(hit / toys, cl - delta, cfg["name"])
            record(f"weighted coverage of C, {cfg['name']}", round(hit / toys, 4))


class LedgerAndRoutes(Base):
    """Negative benchmarks and every declared condition through main(), with its ledger item and exit code."""

    def chain3(self, name="c3", n=400, seed=5, **kw):
        rng = np.random.default_rng(seed)
        events = [{"flags": {"A": int(rng.random() < 0.7), "B": int(rng.random() < 0.6), "C": int(rng.random() < 0.8)},
                   "w": float(rng.gamma(4.0, 0.25))} for _ in range(n)]
        return self.cutflow(name, CHAIN3, events, **kw), events

    def test_three_pairs_are_holm_corrected_and_the_correction_factor_is_always_reported(self):
        p, _ = self.chain3()
        code, out = self.run_tool("factorization", "--cutflow", p, "--step", "C")
        self.assertEqual(code, 0, out)
        self.assertEqual(out["cuts"], ["A", "B", "C"])
        self.assertEqual(out["family"]["pairs_tested"], 3)
        self.assertEqual(out["family"]["correction"], "holm")
        ps = [r["test"]["p_value"] for r in out["pairs"]]
        adj = [r["test"]["adjusted_p_value"] for r in out["pairs"]]
        order = sorted(range(3), key=lambda i: ps[i])
        running = 0.0
        for rank, i in enumerate(order):
            running = max(running, min(1.0, (3 - rank) * ps[i]))
            self.assertAlmostEqual(adj[i], running, places=12)
        for r in out["pairs"]:
            self.assertIsNotNone(r["correction_factor"]["value"])
            self.assertIsNotNone(r["correction_factor"]["sigma_log"])
            if r["test"]["rejects_factorization"] is False:
                self.assertIn("does not show that the cuts are independent", r["interpretation"])
        self.assertEqual(ledger(out)["correction-factor-defined"]["result"], "pass")

    def test_single_pair_is_tested_at_the_level(self):
        p, _ = self.chain3("c3b")
        code, out = self.run_tool("factorization", "--cutflow", p, "--step", "C", "--pairs", "A:C")
        self.assertEqual(out["family"]["pairs_tested"], 1)
        self.assertEqual(out["family"]["correction"], "none (one pair)")
        self.assertEqual(out["pairs"][0]["test"]["adjusted_p_value"], out["pairs"][0]["test"]["p_value"])

    def test_population_others_conditions_on_the_remaining_cut(self):
        p, events = self.chain3("c3c")
        code, out = self.run_tool("factorization", "--cutflow", p, "--step", "C", "--pairs", "A:B",
                                  "--population", "others")
        self.assertEqual(code, 0, out)
        sub = [e for e in events if e["flags"]["C"] == 1]
        n11 = sum(1 for e in sub if e["flags"]["A"] and e["flags"]["B"])
        self.assertEqual(out["pairs"][0]["counts"]["11"], n11)
        self.assertEqual(sum(out["pairs"][0]["counts"].values()), len(sub))

    def test_signed_weights_route_to_the_bootstrap(self):
        events = cell_events({"11": 40, "10": 20, "01": 25, "00": 30})
        for i, e in enumerate(events):
            events[i] = dict(e, w=(-0.5 if i % 10 == 0 else 1.2))
        p = self.cutflow("signed", CHAIN2, events, weights="signed")
        code, out = self.run_tool("factorization", "--cutflow", p, "--cuts", "A,B", "--n-boot", 400)
        self.assertEqual(out["operation"], "bootstrap")
        item = ledger(out)["event-weights-positive"]
        self.assertEqual((item["result"], item["action"], item["method_switched_to"]), ("fail", "method-switched", "bootstrap"))
        self.assertEqual(ledger(out)["bootstrap-replicates"]["action"], "warned")   # 400 < 1000
        self.assertIn("p_value", out["pairs"][0]["test"])
        self.assertIn("adjusted_p_value", out["pairs"][0]["test"])

    def test_small_effective_sample_size_routes_to_the_bootstrap(self):
        events = cell_events({"11": 3, "10": 4, "01": 3, "00": 5}, {"11": 1.0, "10": 1.0, "01": 1.0, "00": 1.0})
        p = self.cutflow("small", CHAIN2, events, weights="non-negative")
        code, out = self.run_tool("n-minus-one", "--cutflow", p, "--cuts", "A,B", "--n-boot", 1000)
        self.assertEqual(out["operation"], "bootstrap")
        self.assertEqual(ledger(out)["effective-sample-size"]["action"], "method-switched")
        self.assertNotIn("pairs", [k for k, v in out.items() if v])   # routed from n-minus-one: no pairs

    def test_undefined_correction_factor_fails(self):
        p = self.cutflow("n11zero", CHAIN2, cell_events({"11": 0, "10": 10, "01": 12, "00": 20}))
        code, out = self.run_tool("factorization", "--cutflow", p, "--cuts", "A,B")
        self.assertEqual((code, out["status"]), (1, "failed"))
        self.assertEqual(ledger(out)["correction-factor-defined"]["result"], "fail")
        self.assertIsNone(out["pairs"][0]["correction_factor"]["value"])
        # the unweighted twin of the weighted routes (review r2 C4): no Fisher decision without C
        p = self.cutflow("n11zero40", CHAIN2, cell_events({"11": 0, "10": 40, "01": 40, "00": 40}))
        code, out = self.run_tool("factorization", "--cutflow", p, "--cuts", "A,B")
        self.assertEqual((code, out["status"], out["operation"]), (1, "failed", "factorization"))
        pair = out["pairs"][0]
        self.assertIsNone(pair["test"]["p_value"])
        self.assertNotIn("rejects_factorization", pair["test"])
        self.assertIsNone(pair["extra_systematic_indicated"])
        self.assertEqual(pair["interpretation"], "no test: the correction factor is not defined")
        self.assertEqual(out["family"]["pairs_tested"], 0)

    def test_holm_runs_over_the_defined_pairs_only(self):
        rng = np.random.default_rng(11)
        events = []
        for _ in range(300):
            a, b = int(rng.random() < 0.5), int(rng.random() < 0.6)
            events.append({"flags": {"A": a, "B": b, "C": 0 if a else int(rng.random() < 0.7)}})
        p = self.cutflow("acdisjoint", [("all", None), ("A", "all"), ("B", "all"), ("C", "all")], events)
        code, out = self.run_tool("factorization", "--cutflow", p, "--cuts", "A,B,C")
        self.assertEqual((code, out["status"]), (1, "failed"))
        rows = {tuple(r["pair"]): r for r in out["pairs"]}
        self.assertIsNone(rows[("A", "C")]["test"]["p_value"])
        self.assertEqual(out["family"]["pairs_tested"], 2)
        self.assertEqual(out["family"]["correction"], "holm")
        for key in (("A", "B"), ("B", "C")):
            self.assertIn("adjusted_p_value", rows[key]["test"])

    def test_undefined_correction_factor_fails_on_both_weighted_routes(self):
        # non-negative weights, W11 = 0: the small Kish count routes to the bootstrap, which must still fail
        events = cell_events({"11": 0, "10": 40, "01": 40, "00": 40}, {"11": 1.0, "10": 1.0, "01": 1.0, "00": 1.0})
        p = self.cutflow("w11zero", CHAIN2, events, weights="non-negative")
        code, out = self.run_tool("factorization", "--cutflow", p, "--cuts", "A,B", "--n-boot", 1000)
        self.assertEqual((code, out["status"], out["operation"]), (1, "failed", "bootstrap"))
        self.assertEqual(ledger(out)["correction-factor-defined"]["result"], "fail")
        pair = out["pairs"][0]
        self.assertIsNone(pair["correction_factor"])
        self.assertIsNone(pair["test"]["p_value"])
        self.assertNotIn("rejects_factorization", pair["test"])
        self.assertEqual(pair["interpretation"], "no test: the correction factor is not defined")
        # signed weights with a negative W11: routed by event-weights-positive; no test decision may be reported
        events = cell_events({"11": 3, "10": 2, "01": 3, "00": 30})
        events = [dict(e, w=(-2.0 if e["flags"]["B"] == 1 and i % 2 == 0 else 1.0)) for i, e in enumerate(events)]
        p = self.cutflow("signedneg", CHAIN2, events, weights="signed")
        code, out = self.run_tool("factorization", "--cutflow", p, "--cuts", "A,B", "--n-boot", 1000)
        self.assertEqual((code, out["status"], out["operation"]), (1, "failed", "bootstrap"))
        self.assertEqual(ledger(out)["event-weights-positive"]["action"], "method-switched")
        pair = out["pairs"][0]
        self.assertIsNone(pair["correction_factor"])
        self.assertIsNone(pair["test"]["p_value"])
        self.assertIsNone(pair["extra_systematic_indicated"])
        # the same signed sample through n-minus-one: estimates outside their intervals are warned about
        code, out = self.run_tool("n-minus-one", "--cutflow", p, "--cuts", "A,B", "--n-boot", 1000)
        self.assertEqual(out["operation"], "bootstrap")
        item = ledger(out)["estimates-inside-intervals"]
        self.assertEqual((item["result"], item["action"]), ("fail", "warned"))
        self.assertTrue(any("not a usable efficiency" in w for w in out["warnings"]))
        self.assertNotIn("correction-factor-defined", ledger(out))

    def test_positive_weight_bootstrap_estimates_pass_the_interval_check(self):
        p, _ = self.chain3("c3boot")
        code, out = self.run_tool("bootstrap", "--cutflow", p, "--step", "C", "--n-boot", 1000)
        self.assertEqual(code, 0)
        self.assertEqual(ledger(out)["estimates-inside-intervals"]["result"], "pass")
        self.assertEqual(ledger(out)["correction-factor-defined"]["result"], "pass")

    def test_not_applicable_step_is_refused_as_a_cut(self):
        events = [dict(e, flags=dict(e["flags"], B=1, C=e["flags"]["B"])) for e in
                  cell_events({"11": 30, "10": 20, "01": 25, "00": 25})]
        p = self.cutflow("na", CHAIN3, events)
        doc = json.loads(p.read_text())
        doc["samples"][0]["yields"]["B"] = {"missing": "not-applicable"}
        del doc["samples"][0]["events"]["flag_columns"]["B"]
        p.write_text(json.dumps(doc))
        code, out = self.run_tool("factorization", "--cutflow", p, "--cuts", "A,B")
        self.assertEqual((code, out["status"]), (2, "rejected"))
        self.assertIn("no flag column", out["error"])
        code, out = self.run_tool("factorization", "--cutflow", p, "--step", "C")
        self.assertEqual((code, out["status"]), (2, "rejected"))
        code, out = self.run_tool("overlap", "--cutflow", p, "--regions", "A,B")   # review r2 N11
        self.assertEqual((code, out["status"]), (2, "rejected"))
        self.assertIn("no flag column", out["error"])

    def test_n_boot_below_100_is_rejected_without_a_route(self):
        p, _ = self.chain3("c3nb")
        for cmd in ("n-minus-one", "factorization", "bootstrap"):
            code, out = self.run_tool(cmd, "--cutflow", p, "--step", "C", "--n-boot", 50)
            self.assertEqual((code, out["status"]), (2, "rejected"), cmd)

    def test_small_cells_warn_about_the_delta_interval(self):
        p = self.cutflow("smallcells", CHAIN2, cell_events({"11": 3, "10": 10, "01": 12, "00": 20}))
        code, out = self.run_tool("factorization", "--cutflow", p, "--cuts", "A,B")
        self.assertEqual(code, 0)
        self.assertEqual(ledger(out)["delta-interval-counts"]["action"], "warned")
        appl = {"overrides": [{"condition": "delta-interval-counts", "value": 3, "justification": "synthetic test"}]}
        code, out = self.run_tool("factorization", "--cutflow", p, "--cuts", "A,B", appl=appl)
        self.assertEqual(ledger(out)["delta-interval-counts"]["result"], "pass")
        self.assertEqual(ledger(out)["delta-interval-counts"]["override"]["value"], 3)

    def test_wald_only_on_request_and_undefined_denominators(self):
        p = self.cutflow("wald", CHAIN2, cell_events({"11": 0, "10": 5, "01": 0, "00": 20}))
        code, out = self.run_tool("n-minus-one", "--cutflow", p, "--cuts", "A,B", "--method", "wald")
        self.assertEqual(code, 0)
        self.assertEqual(ledger(out)["wald-requested"]["action"], "warned")
        rows = {r["cut"]: r for r in out["n_minus_one"]}
        self.assertIsNone(rows["A"]["estimate"])                 # no event passes B
        self.assertEqual(rows["A"]["reason"], "undefined: no event passes the other cuts")
        self.assertEqual(ledger(out)["denominators-nonempty"]["action"], "warned")
        self.assertEqual(rows["B"]["one_sided"]["statement"], "one-sided")   # 0 of 5 pass

    def test_weight_change_at_a_cut_warns(self):
        events = [dict(e, sw={"B": e["w"] * 0.9}) for e in cell_events({"11": 30, "10": 20, "01": 20, "00": 30},
                                                                        {"11": 1.0, "10": 1.0, "01": 1.0, "00": 1.0})]
        p = self.cutflow("wchange", CHAIN2, events, weights="non-negative", step_weights=["B"])
        code, out = self.run_tool("factorization", "--cutflow", p, "--cuts", "A,B")
        self.assertEqual(code, 0, out)
        self.assertEqual(ledger(out)["weights-at-base"]["action"], "warned")
        self.assertIn("B", out["warnings"][0])

    def test_count_model_warns_for_simulation_without_initial_count(self):
        steps = [("all", None), ("R1", "all"), ("R2", "all")]
        events = [{"flags": {"R1": i % 2, "R2": int(i % 3 == 0)}} for i in range(60)]
        p = self.cutflow("ovwarn", steps, events)
        code, out = self.run_tool("overlap", "--cutflow", p)
        self.assertEqual(code, 0, out)
        self.assertEqual(out["regions"], ["R1", "R2"])   # no region steps: the leaves
        self.assertEqual(out["count_model"], "poisson")
        self.assertEqual(ledger(out)["count-model-declared"]["action"], "warned")
        p = self.cutflow("ovdata", steps, events, kind="data")
        code, out = self.run_tool("overlap", "--cutflow", p)
        self.assertEqual(ledger(out)["count-model-declared"]["result"], "pass")

    def test_incomplete_inputs(self):
        events = cell_events({"11": 3, "10": 3, "01": 3, "00": 3})
        p = self.cutflow("noev", CHAIN2, events, with_events=False)
        code, out = self.run_tool("factorization", "--cutflow", p, "--cuts", "A,B")
        self.assertEqual((code, out["incomplete_reasons"]), (3, ["no-event-table"]))
        self.assertIn("UNC-2", out["error"])
        cum = [{"flags": {"A": e["flags"]["A"], "B": e["flags"]["A"] and e["flags"]["B"]}} for e in events]
        p = self.cutflow("cum", CHAIN2, cum, semantics="cumulative")
        code, out = self.run_tool("n-minus-one", "--cutflow", p, "--cuts", "A,B")
        self.assertEqual((code, out["incomplete_reasons"]), (3, ["cumulative-flags"]))
        part = [{"flags": {"A": e["flags"]["A"], "B": e["flags"]["B"] if e["flags"]["A"] else None}} for e in events]
        p = self.cutflow("part", CHAIN2, part)
        code, out = self.run_tool("factorization", "--cutflow", p, "--cuts", "A,B")
        self.assertEqual((code, out["incomplete_reasons"]), (3, ["predicates-not-evaluated"]))
        code, out = self.run_tool("n-minus-one", "--cutflow", p, "--base", "A", "--cuts", "B")
        self.assertEqual(code, 0, out)   # in the population passing A every predicate of B is given

    def test_rejected_inputs(self):
        p, _ = self.chain3("c3r")
        for args in (("--cuts", "A,C"), ("--cuts", "B"), ("--cuts", "A,X"), ("--step", "C", "--cuts", "A"),
                     ("--step", "C", "--pairs", "A:A"), ("--step", "C", "--base", "C")):
            code, out = self.run_tool("factorization", "--cutflow", p, *args)
            self.assertEqual((code, out["status"]), (2, "rejected"), args)
        code, out = self.run_tool("factorization", "--cutflow", p, "--step", "C", "--level", 1.5)
        self.assertEqual(code, 2)
        doc = json.loads(p.read_text())
        doc["samples"][0]["events"]["sha256"] = "0" * 64
        p.write_text(json.dumps(doc))
        code, out = self.run_tool("n-minus-one", "--cutflow", p, "--step", "C")
        self.assertEqual(code, 2)
        self.assertIn("cf11_sha256_mismatch", out["error"])
        code, out = self.run_tool("overlap", "--cutflow", self.dir / "missing.json")
        self.assertEqual(code, 2)

    def test_ledger_reaches_the_artifact_and_the_gate_summary(self):
        p = self.cutflow("art", CHAIN2, cell_events({"11": 3, "10": 10, "01": 12, "00": 20}))
        code, out = self.run_tool("factorization", "--cutflow", p, "--cuts", "A,B")
        ra = load(SCRIPT.with_name("result_artifact.py"), "result_artifact_sel3")
        a = SimpleNamespace(paradigm="frequentist", construction="other", test_statistic="p-value",
                            coverage_check="not-checked", coverage_method="not studied (SEL-3 probe)",
                            coverage_value=None, coverage_n_toys=None, label=["synthetic"], backend=None, poi=["C"],
                            model=None, prior=None, sampler=None, assume_status=None, artifact_id="sel3-ledger",
                            objective="SEL-3", created="2026-12-10")
        art = ra.build(out, a, None)
        self.assertEqual(json.dumps(art["extension"]["assumption_ledger"], sort_keys=True),
                         json.dumps(out["assumption_ledger"], sort_keys=True))
        from contracts.validate import publication_gate, validate_artifact
        self.assertTrue(validate_artifact(art).ok, validate_artifact(art).as_dict())
        summary = {i["name"]: i for i in publication_gate(art)["ledger_summary"]}
        self.assertEqual(summary["delta-interval-counts"]["action"], "warned")

    def test_help_without_numpy_and_missing_file_through_the_command_line(self):
        cp = subprocess.run([sys.executable, "-I", "-B", str(SCRIPT), "--help"], capture_output=True, text=True, timeout=120)
        self.assertEqual(cp.returncode, 0)
        self.assertIn("n-minus-one", cp.stdout)
        cp = subprocess.run([sys.executable, "-B", str(SCRIPT), "factorization", "--cutflow", str(self.dir / "none.json"),
                             "--cuts", "A,B"], capture_output=True, text=True, timeout=120)
        self.assertEqual(cp.returncode, 2)
        self.assertEqual(json.loads(cp.stdout)["status"], "rejected")


class Metamorphic(Base):
    def test_scaling_all_weights_leaves_correction_factor_and_test_unchanged(self):
        events = cell_events({"11": 40, "10": 25, "01": 30, "00": 35}, {"11": 1.3, "10": 0.7, "01": 1.1, "00": 0.9})
        p1 = self.cutflow("scale1", CHAIN2, events, weights="non-negative")
        p2 = self.cutflow("scale3", CHAIN2, [dict(e, w=3 * e["w"]) for e in events], weights="non-negative")
        _, o1 = self.run_tool("factorization", "--cutflow", p1, "--cuts", "A,B")
        _, o2 = self.run_tool("factorization", "--cutflow", p2, "--cuts", "A,B")
        c1, c2 = o1["pairs"][0]["correction_factor"], o2["pairs"][0]["correction_factor"]
        self.assertAlmostEqual(c1["value"], c2["value"], places=12)
        self.assertAlmostEqual(c1["sigma_log"], c2["sigma_log"], places=12)
        self.assertAlmostEqual(o1["pairs"][0]["test"]["p_value"], o2["pairs"][0]["test"]["p_value"], places=10)

    def test_swapping_the_two_cuts_swaps_the_table_and_keeps_c_and_p(self):
        """The statistical part of the section 7.3 adjacent-cut swap: the same events with the cut order exchanged
        give the same correction factor, odds ratio and Fisher p-value, and the N-1 efficiencies swap."""
        cells = {"11": 33, "10": 12, "01": 21, "00": 41}
        swapped = {"11": 33, "10": 21, "01": 12, "00": 41}
        p1 = self.cutflow("ab", CHAIN2, cell_events(cells))
        p2 = self.cutflow("ba", CHAIN2, cell_events(swapped))
        _, o1 = self.run_tool("factorization", "--cutflow", p1, "--cuts", "A,B")
        _, o2 = self.run_tool("factorization", "--cutflow", p2, "--cuts", "A,B")
        a, b = o1["pairs"][0], o2["pairs"][0]
        self.assertEqual(a["correction_factor"]["value"], b["correction_factor"]["value"])
        self.assertAlmostEqual(a["test"]["p_value"], b["test"]["p_value"], delta=1e-12 * a["test"]["p_value"])
        self.assertAlmostEqual(a["odds_ratio"]["conditional_mle"], b["odds_ratio"]["conditional_mle"], places=9)
        _, n1 = self.run_tool("n-minus-one", "--cutflow", p1, "--cuts", "A,B")
        _, n2 = self.run_tool("n-minus-one", "--cutflow", p2, "--cuts", "A,B")
        self.assertEqual(n1["n_minus_one"][0]["estimate"], n2["n_minus_one"][1]["estimate"])
        self.assertEqual(n1["n_minus_one"][1]["estimate"], n2["n_minus_one"][0]["estimate"])

    def test_bootstrap_is_reproducible_by_seed(self):
        events = cell_events({"11": 40, "10": 25, "01": 30, "00": 35})
        p = self.cutflow("boot", CHAIN2, events)
        _, o1 = self.run_tool("bootstrap", "--cutflow", p, "--cuts", "A,B", "--n-boot", 300, "--seed", 202646003)
        _, o2 = self.run_tool("bootstrap", "--cutflow", p, "--cuts", "A,B", "--n-boot", 300, "--seed", 202646003)
        self.assertEqual(o1["pairs"], o2["pairs"])
        self.assertEqual(o1["n_minus_one"], o2["n_minus_one"])


if __name__ == "__main__":
    unittest.main()
