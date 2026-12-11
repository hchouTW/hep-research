"""Tests of skills/hep-statistics/scripts/cutflow_compare.py (hep-statistics SEL-6, Part B section 6.6).

Four-part test set (section 7.1): oracles (Fisher and McNemar against SciPy and closed forms, the delta-method variance
against the per-event sum), coverage (PreregisteredCoverage: exact size of the exact tests and toy size of the normal
and published tests, as pre-registered in docs/dev/hep-statistics-plan/studies/SEL-6/coverage.prereg.json, a
development record), negative benchmarks (rejected and incomplete inputs, routes), label and ledger propagation
(result_artifact.build, then the publication gate). Metamorphic tests: swapping the sides, permuting event rows.
"""
from __future__ import annotations

import contextlib
import functools
import hashlib
import io
import json
import math
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "skills" / "hep-statistics" / "scripts"))

import cutflow_compare as cc  # noqa: E402
from core.stats import applicability as ap  # noqa: E402

PREREG = ROOT / "docs" / "dev" / "hep-statistics-plan" / "studies" / "SEL-6" / "coverage.prereg.json"
EXAMPLE = ROOT / "examples" / "recasting" / "published_cutflow.json"
CHAIN = [("root", None), ("s1", "root"), ("s2", "s1"), ("s3", "s2")]

try:
    import numpy as np
except ImportError:  # pragma: no cover
    np = None
try:
    from scipy import stats as scipy_stats
except ImportError:  # pragma: no cover
    scipy_stats = None


# ------------------------------------------------------------------------------------------------ document builder
def build_document(folder: Path, steps, samples, stem="cf") -> Path:
    """Write a cutflow/1 document. samples: dicts with name, kind, weights and either yields (given as is) or events:
    [(key, weight, {step: 0/1 predicate}, {step: changed weight})]; aggregates and the CSV (sha256) are computed."""
    doc = {"schema": "cutflow/1", "cutflow_id": stem, "required_extensions": [],
           "steps": [{"name": n, "kind": "initial" if p is None else "selection", "parent": p, "definition": n}
                     for n, p in steps], "samples": []}
    parent = dict(steps)
    order = [n for n, _ in steps]
    for s in samples:
        out = {k: v for k, v in s.items() if k not in ("events", "change")}
        out.setdefault("status_label", "synthetic")
        if s["kind"] == "mc":
            out.setdefault("generator", "synthetic")
            out.setdefault("normalization", {"applied": False})
        if "events" in s:
            change = s.get("change", ())
            rows, yields, prods = [], {n: {"n": 0, "w": []} for n in order}, {}
            for key, w0, flags, sw in s["events"]:
                surv, wt = {}, {}
                for n in order:
                    p = parent[n]
                    surv[n] = True if p is None else surv[p] and flags.get(n, 1) == 1
                    wt[n] = w0 if p is None else sw.get(n, wt[p]) if n in change else wt[p]
                    if surv[n]:
                        yields[n]["n"] += 1
                        yields[n]["w"].append(wt[n])
                for n in change:
                    if surv[n]:
                        prods.setdefault(n, []).append(wt[parent[n]] * wt[n])
                rows.append((key, w0, flags, sw))
            y = {}
            for n in order:
                e = {"n": yields[n]["n"]}
                if s["weights"] in ("non-negative", "signed"):
                    e["sumw"] = math.fsum(yields[n]["w"])
                    e["sumw2"] = math.fsum(x * x for x in yields[n]["w"])
                    if s["weights"] == "signed":
                        neg = [x for x in yields[n]["w"] if x < 0]
                        e.update(n_neg=len(neg), sumw_neg=-math.fsum(neg),
                                 sumw_pos=math.fsum(x for x in yields[n]["w"] if x >= 0))
                if n in change:
                    e["weight_change"] = {"description": "scale factor", "kind": "scale-factor"}
                y[n] = e
            out["yields"] = y
            header = ["run", "event"] + (["w"] if s["weights"] in ("non-negative", "signed") else []) + \
                [f"pass_{n}" for n in order[1:]] + [f"w_{n}" for n in change]
            lines = [",".join(header)]
            for key, w0, flags, sw in rows:
                cells = [str(key[0]), str(key[1])] + ([repr(w0)] if "w" in header else [])
                cells += [str(flags.get(n, 1)) for n in order[1:]]
                cells += [repr(sw[n]) if n in sw else repr(w0) for n in change]
                lines.append(",".join(cells))
            raw = ("\n".join(lines) + "\n").encode()
            name = f"{stem}_{s['name']}.csv"
            (folder / name).write_bytes(raw)
            ev = {"path": name, "sha256": hashlib.sha256(raw).hexdigest(), "format": "csv",
                  "key_columns": ["run", "event"], "flag_semantics": "predicate",
                  "flag_columns": {n: f"pass_{n}" for n in order[1:]}}
            if "w" in header:
                ev["weight_column"] = "w"
            if change:
                ev["step_weight_columns"] = {n: f"w_{n}" for n in change}
            out["events"] = ev
        doc["samples"].append(out)
    path = folder / f"{stem}.json"
    path.write_text(json.dumps(doc, indent=1))
    return path


def chain_events(n0, probs, seed, weight=None, first_key=0):
    """Deterministic pseudo-random events for a chain root -> s1 -> s2 -> s3 (Python's random, seed given)."""
    import random
    r = random.Random(seed)
    out = []
    for i in range(n0):
        flags, alive = {}, True
        for k, p in enumerate(probs, start=1):
            f = int(r.random() < p) if alive else 0
            flags[f"s{k}"] = f
            alive = alive and f == 1
        w = weight(r) if weight else 1.0
        out.append(((1, first_key + i), w, flags, {}))
    return out


def cli(*argv, appl=None):
    args = list(argv)
    applicability_file = None
    if appl is not None:
        applicability_file = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
        json.dump(appl, applicability_file)
        applicability_file.close()
        args += ["--applicability", applicability_file.name]
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            try:
                code = cc.main(args)
            except SystemExit as exc:
                code = exc.code
    finally:
        if applicability_file is not None:
            os.unlink(applicability_file.name)
    return code, json.loads(buf.getvalue())


def item(out, name):
    return next(i for i in out["assumption_ledger"] if i["name"] == name)


class Folder(unittest.TestCase):
    def setUp(self):
        self._workdir = tempfile.TemporaryDirectory()
        self.dir = Path(self._workdir.name)

    def tearDown(self):
        self._workdir.cleanup()


# ------------------------------------------------------------------------------------------------ 1. oracles
class ExactTestOracles(unittest.TestCase):
    @unittest.skipIf(scipy_stats is None, "SciPy not installed")
    def test_fisher_equals_scipy(self):
        import random
        r = random.Random(20261210)
        for _ in range(3000):
            a, b, c, d = (r.randint(0, r.choice([3, 10, 60, 400])) for _ in range(4))
            ref = scipy_stats.fisher_exact([[a, b], [c, d]]).pvalue
            self.assertLessEqual(abs(cc.fisher_exact(a, b, c, d) - ref), 1e-9 * max(ref, 1e-300) + 1e-15, (a, b, c, d))

    @unittest.skipIf(scipy_stats is None, "SciPy not installed")
    def test_fisher_large_counts_equals_scipy(self):
        ref = scipy_stats.fisher_exact([[995000, 5000], [994600, 5400]]).pvalue
        self.assertAlmostEqual(cc.fisher_exact(995000, 5000, 994600, 5400) / ref, 1.0, places=6)

    def test_fisher_ties_and_degenerate_tables(self):
        self.assertAlmostEqual(cc.fisher_exact(0, 1, 5, 4), 1.0, places=12)  # both tables equally likely (SciPy: 1.0)
        self.assertEqual(cc.fisher_exact(0, 0, 3, 4), 1.0)        # one fixed margin
        self.assertAlmostEqual(cc.fisher_exact(3, 0, 0, 3), 0.1, places=12)   # 2 / C(6, 3)

    def test_mcnemar_equals_closed_form(self):
        for b, c in ((0, 0), (0, 5), (3, 9), (12, 2), (40, 70), (500, 500)):
            n = b + c
            tail = sum(math.comb(n, k) for k in range(min(b, c) + 1)) / 2 ** n if n else 1.0
            self.assertAlmostEqual(cc.mcnemar_exact(b, c), min(1.0, 2 * tail), places=12)

    def test_negative_counts_rejected(self):
        with self.assertRaises(cc.CompareError):
            cc.fisher_exact(-1, 2, 3, 4)
        with self.assertRaises(cc.CompareError):
            cc.mcnemar_exact(1.5, 2)


class EfficiencyOracles(unittest.TestCase):
    def test_delta_method_equals_the_per_event_sum(self):
        import random
        r = random.Random(7)
        wr = [r.lognormvariate(0, 0.5) * (1 if r.random() > 0.1 else -1) for _ in range(300)]
        passed = [r.random() < 0.6 for _ in wr]
        wk = [w * (0.9 + 0.2 * r.random()) for w in wr]       # a weight change at the step
        W_r, W_k = math.fsum(wr), math.fsum(k for k, p in zip(wk, passed) if p)
        eps = W_k / W_r
        direct = math.fsum((k * p - eps * w) ** 2 for w, k, p in zip(wr, wk, passed)) / W_r ** 2
        out = cc.conditional_efficiency(W_k, W_r, c_kk=math.fsum(k * k for k, p in zip(wk, passed) if p),
                                        c_rr=math.fsum(w * w for w in wr),
                                        c_rk=math.fsum(w * k for w, k, p in zip(wr, wk, passed) if p), unweighted=False)
        self.assertAlmostEqual(out["variance"] / direct, 1.0, places=10)

    def test_unit_weights_reduce_to_binomial(self):
        out = cc.conditional_efficiency(30, 120)
        self.assertEqual((out["eps"], out["variance"]), (0.25, 0.25 * 0.75 / 120))
        same = cc.conditional_efficiency(30.0, 120.0, c_kk=30.0, c_rr=120.0, c_rk=30.0, unweighted=False)
        self.assertAlmostEqual(same["variance"], 0.25 * 0.75 / 120, places=15)

    def test_zero_reference_is_undefined_not_nan(self):
        out = cc.conditional_efficiency(0, 0)
        self.assertIsNone(out["eps"])
        self.assertEqual(out["reason"], "undefined: n_parent=0")

    def test_published_variance_nested_formula(self):
        out = cc.published_conditional(23.6, 32.3, 0.154, 0.18)
        eps = 23.6 / 32.3
        self.assertAlmostEqual(out["variance"], (0.154 ** 2 * (1 - 2 * eps) + eps ** 2 * 0.18 ** 2) / 32.3 ** 2, places=15)
        bad = cc.published_conditional(9.0, 10.0, 0.5, 0.1)     # s_k >> s_r: not nested statistical errors
        self.assertIsNone(bad["variance"])
        self.assertIn("not nested", bad["reason"])


# ------------------------------------------------------------------------------------------------ sync (acceptance)
class Sync(Folder):
    def two(self, ev_a, ev_b, weights="unit"):
        a = build_document(self.dir, CHAIN, [{"name": "fw_a", "kind": "mc", "weights": weights, "events": ev_a}], "a")
        b = build_document(self.dir, CHAIN, [{"name": "fw_b", "kind": "mc", "weights": weights, "events": ev_b}], "b")
        return str(a), str(b)

    def test_identical_inputs_give_zero_discordance(self):
        ev = chain_events(400, (0.8, 0.5, 0.3), 1)
        a, b = self.two(ev, ev)
        code, out = cli("sync", "--cutflow", a, "--other", b, "--tolerance-count", "0")
        self.assertEqual((code, out["status"], out["sync_passed"]), (0, "ok", True))
        for r in out["steps"]:
            self.assertEqual((r["pass_a_only"], r["pass_b_only"], r["discordant_events"]), (0, 0, []))
        self.assertEqual(item(out, "event-keys-available")["result"], "pass")

    def test_injected_discordant_events_are_counted_and_listed(self):
        ev = chain_events(400, (0.8, 0.5, 0.3), 2)
        flipped = []
        changed = list(ev)
        for i, (key, w, flags, sw) in enumerate(ev):
            if len(flipped) < 7 and flags["s1"] == 1 and flags["s2"] == 1 and flags["s3"] == 1:
                changed[i] = (key, w, {**flags, "s2": 0, "s3": 0}, sw)
                flipped.append(key)
        a, b = self.two(ev, changed)
        code, out = cli("sync", "--cutflow", a, "--other", b, "--tolerance-count", "0")
        rows = {r["step"]: r for r in out["steps"]}
        self.assertEqual((rows["s2"]["pass_a_only"], rows["s2"]["pass_b_only"], rows["s2"]["discordant"]), (7, 0, 7))
        self.assertEqual(sorted((d["key"]["run"], d["key"]["event"]) for d in rows["s2"]["discordant_events"]),
                         sorted((str(k[0]), str(k[1])) for k in flipped))
        self.assertEqual(rows["s1"]["discordant"], 0)
        self.assertEqual(rows["s3"]["discordant"], 7)
        self.assertFalse(out["sync_passed"])
        self.assertEqual(out["failed_steps"], ["s2", "s3"])
        code, out = cli("sync", "--cutflow", a, "--other", b, "--tolerance-count", "7")
        self.assertTrue(out["sync_passed"])

    def test_balanced_discordance_fails_the_sync_although_mcnemar_does_not_reject(self):
        ev = chain_events(2000, (1.0, 0.5, 1.0), 3)
        changed, b_left, c_left = [], 500, 500
        for key, w, flags, sw in ev:
            if flags["s2"] == 1 and b_left:
                flags, b_left = {**flags, "s2": 0, "s3": 0}, b_left - 1
            elif flags["s2"] == 0 and c_left:
                flags, c_left = {**flags, "s2": 1, "s3": 1}, c_left - 1
            changed.append((key, w, flags, sw))
        a, b = self.two(ev, changed)
        code, out = cli("sync", "--cutflow", a, "--other", b, "--tolerance-fraction", "0.01", "--max-listed", "3")
        r = {x["step"]: x for x in out["steps"]}["s2"]
        self.assertEqual((r["pass_a_only"], r["pass_b_only"]), (500, 500))
        self.assertEqual(r["secondary_mcnemar_p"], 1.0)
        self.assertFalse(r["within_tolerance"])
        self.assertFalse(out["sync_passed"])
        self.assertEqual((len(r["discordant_events"]), r["listed_truncated"]), (3, True))

    def test_events_in_one_table_only_count_from_the_root_and_warn(self):
        ev = chain_events(300, (0.8, 0.5, 0.3), 4)
        a, b = self.two(ev, ev[:-5])
        code, out = cli("sync", "--cutflow", a, "--other", b, "--tolerance-count", "100")
        self.assertEqual(out["steps"][0]["step"], "root")
        self.assertEqual(out["steps"][0]["discordant"], 5)
        self.assertEqual(len(out["only_in_a"]), 5)
        self.assertEqual(item(out, "same-input-events")["action"], "warned")

    def test_tolerance_is_required(self):
        ev = chain_events(50, (0.8, 0.5, 0.3), 5)
        a, b = self.two(ev, ev)
        code, out = cli("sync", "--cutflow", a, "--other", b)
        self.assertEqual((code, out["status"]), (2, "rejected"))
        self.assertIn("pre-registered tolerance", out["error"])
        code, out = cli("sync", "--cutflow", a, "--other", b, "--tolerance-fraction", "1.5")
        self.assertEqual(code, 2)

    def test_without_event_tables_routes_to_counts_with_a_warning(self):
        y = lambda n: {"root": {"n": n}, "s1": {"n": n - 10}, "s2": {"n": n - 40}, "s3": {"n": n - 90}}  # noqa: E731
        a = build_document(self.dir, CHAIN, [{"name": "fw_a", "kind": "mc", "weights": "unit", "yields": y(1000)}], "ya")
        b = build_document(self.dir, CHAIN, [{"name": "fw_b", "kind": "mc", "weights": "unit", "yields": y(1003)}], "yb")
        code, out = cli("sync", "--cutflow", str(a), "--other", str(b), "--tolerance-count", "2")
        self.assertEqual(out["operation"], "sync-counts")
        self.assertEqual(item(out, "event-keys-available")["action"], "method-switched")
        self.assertEqual(item(out, "event-level-agreement-unverified")["action"], "warned")
        self.assertEqual([r["count_difference"] for r in out["steps"]], [3, 3, 3, 3])
        self.assertFalse(out["sync_passed"])
        self.assertNotIn("p_value", json.dumps(out["steps"]))   # no statistical errors in a count sync


# ------------------------------------------------------------------------------------------------ stepwise and paired
class Stepwise(Folder):
    def test_unweighted_steps_use_fisher(self):
        a = build_document(self.dir, CHAIN, [
            {"name": "data", "kind": "data", "weights": "unit",
             "yields": {"root": {"n": 1000}, "s1": {"n": 800}, "s2": {"n": 410}, "s3": {"n": 120}}},
            {"name": "sim", "kind": "mc", "weights": "unit",
             "yields": {"root": {"n": 2000}, "s1": {"n": 1600}, "s2": {"n": 800}, "s3": {"n": 300}}}])
        code, out = cli("stepwise", "--cutflow", str(a), "--sample-a", "data", "--sample-b", "sim")
        self.assertEqual(code, 0)
        rows = {r["step"]: r for r in out["steps"]}
        self.assertEqual(rows["s3"]["test"], "fisher-exact")
        self.assertAlmostEqual(rows["s3"]["p_value"], cc.fisher_exact(120, 290, 300, 500), places=15)
        if scipy_stats is not None:
            self.assertAlmostEqual(rows["s3"]["p_value"], scipy_stats.fisher_exact([[120, 290], [300, 500]]).pvalue, places=10)
        self.assertEqual(out["family"]["m"], 3)
        self.assertEqual(out["family"]["correction"], "holm")
        self.assertEqual(item(out, "samples-independent")["action"], "warned")
        code, out = cli("stepwise", "--cutflow", str(a), "--sample-a", "data", "--sample-b", "sim",
                        appl={"declarations": [{"name": "samples-independent", "justification": "data and simulation"}]})
        self.assertEqual(item(out, "samples-independent")["action"], "declared")

    def test_a_real_difference_is_rejected(self):
        a = build_document(self.dir, CHAIN, [
            {"name": "data", "kind": "data", "weights": "unit",
             "yields": {"root": {"n": 4000}, "s1": {"n": 3200}, "s2": {"n": 1300}, "s3": {"n": 390}}},
            {"name": "sim", "kind": "mc", "weights": "unit",
             "yields": {"root": {"n": 4000}, "s1": {"n": 3200}, "s2": {"n": 1600}, "s3": {"n": 480}}}])
        code, out = cli("stepwise", "--cutflow", str(a), "--sample-a", "data", "--sample-b", "sim")
        rows = {r["step"]: r for r in out["steps"]}
        self.assertTrue(rows["s2"]["rejected"])
        self.assertFalse(rows["s1"]["rejected"])
        self.assertFalse(rows["s3"]["rejected"])       # same conditional efficiency 0.3, although cumulative differs

    def test_weighted_side_uses_the_delta_method_and_the_weight_change_needs_C(self):
        ev = chain_events(600, (0.8, 0.5, 0.3), 6, weight=lambda r: r.lognormvariate(0, 0.5))
        sw = [(k, w, f, {"s2": w * 0.95}) for k, w, f, _ in ev]
        a = build_document(self.dir, CHAIN, [
            {"name": "data", "kind": "data", "weights": "unit",
             "yields": {"root": {"n": 600}, "s1": {"n": 480}, "s2": {"n": 240}, "s3": {"n": 70}}},
            {"name": "sim", "kind": "mc", "weights": "non-negative", "events": sw, "change": ("s2",)}])
        code, out = cli("stepwise", "--cutflow", str(a), "--sample-a", "data", "--sample-b", "sim")
        self.assertEqual((code, out["status"]), (0, "ok"))
        s2 = {r["step"]: r for r in out["steps"]}["s2"]
        self.assertEqual(s2["test"], "normal (delta method)")
        self.assertEqual(s2["b"]["cross_product_from"], "event table")
        doc = json.loads(a.read_text())
        sim = doc["samples"][1]
        del sim["events"]                       # without the event table and without weight products: incomplete
        p2 = self.dir / "noevents.json"
        p2.write_text(json.dumps(doc))
        code, out = cli("stepwise", "--cutflow", str(p2), "--sample-a", "data", "--sample-b", "sim")
        self.assertEqual((code, out["status"]), (3, "incomplete"))
        self.assertIn("C_ab cannot be formed", {r["step"]: r for r in out["steps"]}["s2"]["reason"])
        c = math.fsum(w * w * 0.95 for _, w, f, _ in ev if f["s1"] and f["s2"])
        sim["weight_products"] = [{"ancestor": "s1", "descendant": "s2", "value": c}]
        p2.write_text(json.dumps(doc))
        code, out = cli("stepwise", "--cutflow", str(p2), "--sample-a", "data", "--sample-b", "sim")
        self.assertEqual((code, out["status"]), (0, "ok"))
        self.assertEqual({r["step"]: r for r in out["steps"]}["s2"]["b"]["cross_product_from"], "declared weight product")

    def test_low_effective_sample_size_warns(self):
        ev = chain_events(12, (0.8, 0.6, 0.6), 8, weight=lambda r: r.lognormvariate(0, 1.5))
        a = build_document(self.dir, CHAIN, [
            {"name": "data", "kind": "data", "weights": "unit",
             "yields": {"root": {"n": 50}, "s1": {"n": 40}, "s2": {"n": 25}, "s3": {"n": 15}}},
            {"name": "sim", "kind": "mc", "weights": "non-negative", "events": ev}])
        code, out = cli("stepwise", "--cutflow", str(a), "--sample-a", "data", "--sample-b", "sim")
        self.assertEqual(item(out, "effective-sample-size")["action"], "warned")

    def test_masked_missing_and_zero_steps(self):
        a = build_document(self.dir, CHAIN, [
            {"name": "data", "kind": "data", "weights": "unit",
             "yields": {"root": {"n": 100}, "s1": {"n": 0}, "s2": {"n": 0}, "s3": {"masked": {"reason": "blinded"}}}},
            {"name": "sim", "kind": "mc", "weights": "unit",
             "yields": {"root": {"n": 100}, "s1": {"n": 10}, "s2": {"n": 5}, "s3": {"n": 1}}}])
        code, out = cli("stepwise", "--cutflow", str(a), "--sample-a", "data", "--sample-b", "sim")
        rows = {r["step"]: r for r in out["steps"]}
        self.assertEqual((code, out["status"]), (0, "ok"))
        self.assertIn("undefined: n_parent=0", rows["s2"]["reason"])
        self.assertNotIn("p_value", rows["s2"])
        self.assertEqual(rows["s3"]["reason"], "masked (blinded)")
        self.assertEqual(out["family"]["m"], 1)
        doc = json.loads(a.read_text())
        doc["samples"][1]["yields"]["s2"] = {"missing": "not-provided"}
        p2 = self.dir / "missing.json"
        p2.write_text(json.dumps(doc))
        code, out = cli("stepwise", "--cutflow", str(p2), "--sample-a", "data", "--sample-b", "sim")
        self.assertEqual((code, out["status"]), (3, "incomplete"))

    def test_cumulative_comparison_routes_to_conditional_efficiencies(self):
        a = build_document(self.dir, CHAIN, [
            {"name": "data", "kind": "data", "weights": "unit",
             "yields": {"root": {"n": 100}, "s1": {"n": 80}, "s2": {"n": 40}, "s3": {"n": 12}}},
            {"name": "sim", "kind": "mc", "weights": "unit",
             "yields": {"root": {"n": 100}, "s1": {"n": 82}, "s2": {"n": 41}, "s3": {"n": 13}}}])
        code, out = cli("cumulative", "--cutflow", str(a), "--sample-a", "data", "--sample-b", "sim")
        self.assertEqual((code, out["operation"]), (0, "stepwise"))
        first = out["assumption_ledger"][0]
        self.assertEqual((first["name"], first["action"], first["method_switched_to"]),
                         ("cumulative-steps-correlated", "method-switched", "stepwise"))
        appl = {"overrides": [{"condition": "cumulative-steps-correlated", "holds": True, "justification": "x"}]}
        code, out = cli("cumulative", "--cutflow", str(a), "--sample-a", "data", "--sample-b", "sim", appl=appl)
        self.assertEqual(code, 2)                # the route is not overridable

    def test_shared_events_route_to_paired(self):
        ev = chain_events(500, (0.8, 0.5, 0.3), 9)
        a = build_document(self.dir, CHAIN, [{"name": "sel_a", "kind": "mc", "weights": "unit", "events": ev}], "pa")
        b = build_document(self.dir, CHAIN, [{"name": "sel_b", "kind": "mc", "weights": "unit", "events": ev}], "pb")
        code, out = cli("stepwise", "--cutflow", str(a), "--other", str(b))
        self.assertEqual(out["operation"], "paired")
        it = item(out, "samples-unpaired")
        self.assertEqual((it["result"], it["action"], it["method_switched_to"]), ("fail", "method-switched", "paired"))
        self.assertEqual([r["p_value"] for r in out["steps"]], [1.0, 1.0, 1.0])

    def test_disjoint_event_tables_stay_unpaired(self):
        a = build_document(self.dir, CHAIN, [{"name": "x", "kind": "data", "weights": "unit",
                                              "events": chain_events(200, (0.8, 0.5, 0.3), 10)}], "da")
        b = build_document(self.dir, CHAIN, [{"name": "y", "kind": "mc", "weights": "unit",
                                              "events": chain_events(200, (0.8, 0.5, 0.3), 11, first_key=10000)}], "db")
        code, out = cli("stepwise", "--cutflow", str(a), "--other", str(b))
        self.assertEqual((out["operation"], item(out, "samples-unpaired")["result"]), ("stepwise", "not-checked"))
        self.assertIn("never paired automatically", item(out, "samples-unpaired")["evidence"]["value"]["basis"])
        self.assertEqual(item(out, "event-keys-not-paired")["result"], "pass")
        self.assertNotIn("samples-independent", [i["name"] for i in out["assumption_ledger"]])

    def test_colliding_keys_of_independent_samples_are_not_pairs(self):
        """Review r1 B1: data and simulation keyed by row index (1, 0..299) share every key by accident."""
        da = build_document(self.dir, CHAIN, [{"name": "x", "kind": "data", "weights": "unit",
                                               "events": chain_events(300, (0.8, 0.5, 0.3), 21)}], "ka")
        mb = build_document(self.dir, CHAIN, [{"name": "y", "kind": "mc", "weights": "unit",
                                               "events": chain_events(300, (0.8, 0.5, 0.3), 22)}], "kb")
        code, out = cli("stepwise", "--cutflow", str(da), "--other", str(mb))
        self.assertEqual((code, out["operation"], out["status"]), (0, "stepwise", "ok"))
        self.assertEqual(item(out, "samples-unpaired")["result"], "not-checked")
        keys = item(out, "event-keys-not-paired")
        self.assertEqual((keys["result"], keys["action"]), ("fail", "warned"))
        self.assertEqual(keys["evidence"]["value"]["shared_events"], 300)
        self.assertTrue(any(w.startswith("event-keys-not-paired") for w in out["warnings"]))
        self.assertEqual({r["test"] for r in out["steps"]}, {"fisher-exact"})        # unpaired, not McNemar
        # same kind, a few colliding keys (30 of 300 in both tables): below the 0.5 [Proposal] threshold, not pairs
        mc_a = build_document(self.dir, CHAIN, [{"name": "p", "kind": "mc", "weights": "unit",
                                                 "events": chain_events(300, (0.8, 0.5, 0.3), 23)}], "kc")
        mc_b = build_document(self.dir, CHAIN, [{"name": "q", "kind": "mc", "weights": "unit",
                                                 "events": chain_events(300, (0.8, 0.5, 0.3), 24, first_key=270)}], "kd")
        code, out = cli("stepwise", "--cutflow", str(mc_a), "--other", str(mc_b))
        self.assertEqual((out["operation"], item(out, "samples-unpaired")["result"]), ("stepwise", "pass"))
        self.assertAlmostEqual(item(out, "samples-unpaired")["evidence"]["value"]["paired_overlap_fraction"], 0.1)
        self.assertEqual(item(out, "event-keys-not-paired")["action"], "warned")

    def test_same_kind_row_index_keys_are_paired_unless_overridden(self):
        """Review r2 C-r2-1, as documented: keys cannot show whether equal keys are the same events."""
        a = build_document(self.dir, CHAIN, [{"name": "a", "kind": "mc", "weights": "unit",
                                              "events": chain_events(300, (0.8, 0.5, 0.3), 33)}], "ra")
        b = build_document(self.dir, CHAIN, [{"name": "b", "kind": "mc", "weights": "unit",
                                              "events": chain_events(300, (0.8, 0.5, 0.3), 34)}], "rb")
        code, out = cli("stepwise", "--cutflow", str(a), "--other", str(b))
        self.assertEqual(out["operation"], "paired")
        bad = {"overrides": [{"condition": "samples-unpaired", "value": 1.5, "justification": "x"}]}
        code, out = cli("stepwise", "--cutflow", str(a), "--other", str(b), appl=bad)
        self.assertEqual(code, 2)                                     # review r2 N-r2-1: a fraction
        keep = {"overrides": [{"condition": "samples-unpaired", "holds": True, "justification": "row-index keys"}]}
        code, out = cli("stepwise", "--cutflow", str(a), "--other", str(b), appl=keep)
        self.assertEqual(out["operation"], "stepwise")

    def test_the_pairing_route_is_overridable_with_a_justification(self):
        ev = chain_events(300, (0.8, 0.5, 0.3), 25)
        a = build_document(self.dir, CHAIN, [{"name": "a", "kind": "mc", "weights": "unit", "events": ev}], "oa")
        b = build_document(self.dir, CHAIN, [{"name": "b", "kind": "mc", "weights": "unit", "events": ev}], "ob")
        keep = {"overrides": [{"condition": "samples-unpaired", "holds": True,
                               "justification": "independent productions whose keys repeat"}]}
        code, out = cli("stepwise", "--cutflow", str(a), "--other", str(b), appl=keep)
        self.assertEqual((code, out["operation"]), (0, "stepwise"))
        it = item(out, "samples-unpaired")
        self.assertEqual((it["result"], it["action"], it["override"]["holds"]), ("fail", "none", True))
        d = build_document(self.dir, CHAIN, [{"name": "d", "kind": "data", "weights": "unit", "events": ev}], "od")
        force = {"overrides": [{"condition": "samples-unpaired", "holds": False,
                                "justification": "the simulation was run on the data events (embedding)"}]}
        code, out = cli("stepwise", "--cutflow", str(d), "--other", str(b), appl=force)
        self.assertEqual(out["operation"], "paired")

    def test_bad_inputs_are_rejected(self):
        a = build_document(self.dir, CHAIN, [
            {"name": "data", "kind": "data", "weights": "unit",
             "yields": {"root": {"n": 100}, "s1": {"n": 80}, "s2": {"n": 40}, "s3": {"n": 12}}},
            {"name": "pub", "kind": "published", "weights": "non-negative", "source": "x",
             "yields": {"root": {"sumw": 10.0}, "s1": {"sumw": 8.0}}}])
        code, out = cli("stepwise", "--cutflow", str(a), "--sample-a", "data", "--sample-b", "pub")
        self.assertEqual(code, 2)
        self.assertIn("published", out["error"])
        rising = json.loads(a.read_text())
        rising["samples"][0]["yields"]["s2"]["n"] = 90       # CF-03: rising unweighted count
        p2 = self.dir / "rising.json"
        p2.write_text(json.dumps(rising))
        code, out = cli("stepwise", "--cutflow", str(p2), "--sample-a", "data", "--sample-b", "pub")
        self.assertEqual(code, 2)
        self.assertIn("rejected", out["error"])
        other = build_document(self.dir, [("root", None), ("s2", "root"), ("s1", "s2"), ("s3", "s1")], [
            {"name": "d2", "kind": "data", "weights": "unit",
             "yields": {"root": {"n": 100}, "s2": {"n": 80}, "s1": {"n": 40}, "s3": {"n": 12}}}], "tree")
        code, out = cli("stepwise", "--cutflow", str(a), "--other", str(other), "--sample-a", "data")
        self.assertEqual(code, 2)
        self.assertIn("step trees differ", out["error"])
        for argv in (("stepwise",), ("stepwise", "--cutflow", str(self.dir / "absent.json")),
                     ("stepwise", "--cutflow", str(a), "--level", "1.5"), ("nonsense",)):
            code, out = cli(*argv)
            self.assertEqual((code, out["status"]), (2, "rejected"), argv)

    def test_a_missing_declaration_is_incomplete(self):
        a = build_document(self.dir, CHAIN, [
            {"name": "data", "kind": "data", "weights": "unit", "yields": {"root": {"n": 10}, "s1": {"n": 8}}},
            {"name": "sim", "kind": "mc", "weights": "unit", "yields": {"root": {"n": 10}, "s1": {"n": 7}}}])
        with mock.patch.object(ap, "load", side_effect=ap.DeclarationMissing("no entry")):
            code, out = cli("stepwise", "--cutflow", str(a), "--sample-a", "data", "--sample-b", "sim")
        self.assertEqual((code, out["status"]), (3, "incomplete"))


class Paired(Folder):
    def test_conditional_mcnemar_per_step(self):
        ev = chain_events(800, (0.8, 0.5, 0.3), 12)
        changed = []
        for i, (key, w, flags, sw) in enumerate(ev):
            if i % 20 == 0 and flags["s1"] == 1 and flags["s2"] == 0:
                flags = {**flags, "s2": 1, "s3": 0}
            changed.append((key, w, flags, sw))
        a = build_document(self.dir, CHAIN, [{"name": "sel_a", "kind": "mc", "weights": "unit", "events": ev}], "qa")
        b = build_document(self.dir, CHAIN, [{"name": "sel_b", "kind": "mc", "weights": "unit", "events": changed}], "qb")
        code, out = cli("paired", "--cutflow", str(a), "--other", str(b))
        s2 = {r["step"]: r for r in out["steps"]}["s2"]
        self.assertEqual(s2["pass_a_only"], 0)
        self.assertGreater(s2["pass_b_only"], 0)
        self.assertAlmostEqual(s2["p_value"], cc.mcnemar_exact(0, s2["pass_b_only"]), places=15)
        self.assertEqual(s2["at_risk"], sum(1 for _, _, f, _ in ev if f["s1"]))
        self.assertEqual(item(out, "events-matched")["result"], "pass")
        self.assertEqual(item(out, "event-counts-unweighted")["result"], "pass")

    def test_nothing_at_risk_has_no_p_value_and_no_match_is_incomplete(self):
        """Review r2 C-r2-2: a step with no event at risk is not a p = 1 test, and a run with no matched event is
        incomplete."""
        ev = chain_events(200, (0.8, 0.5, 0.3), 31)
        dead = [(k, w, {**f, "s1": 0, "s2": 0, "s3": 0}, sw) for k, w, f, sw in ev]   # B: nothing passes s1
        a = build_document(self.dir, CHAIN, [{"name": "a", "kind": "mc", "weights": "unit", "events": ev}], "za")
        b = build_document(self.dir, CHAIN, [{"name": "b", "kind": "mc", "weights": "unit", "events": dead}], "zb")
        code, out = cli("paired", "--cutflow", str(a), "--other", str(b))
        rows = {r["step"]: r for r in out["steps"]}
        self.assertEqual((code, out["status"]), (0, "ok"))
        self.assertIsNotNone(rows["s1"]["p_value"])
        for st in ("s2", "s3"):
            self.assertEqual(rows[st]["at_risk"], 0)
            self.assertIsNone(rows[st]["p_value"])
            self.assertIn("undefined", rows[st]["reason"])
        self.assertEqual(out["family"]["m"], 1)
        other = build_document(self.dir, CHAIN, [{"name": "c", "kind": "mc", "weights": "unit",
                                                  "events": chain_events(200, (0.8, 0.5, 0.3), 32, first_key=5000)}], "zc")
        code, out = cli("paired", "--cutflow", str(a), "--other", str(other))
        self.assertEqual((code, out["status"], out["matched_events"], out["family"]["m"]), (3, "incomplete", 0, 0))
        self.assertTrue(any("nothing is paired" in r for r in out["incomplete_reasons"]))

    def test_without_event_tables_is_incomplete(self):
        a = build_document(self.dir, CHAIN, [
            {"name": "x", "kind": "mc", "weights": "unit", "yields": {"root": {"n": 10}, "s1": {"n": 8}}},
            {"name": "y", "kind": "mc", "weights": "unit", "yields": {"root": {"n": 10}, "s1": {"n": 7}}}])
        code, out = cli("paired", "--cutflow", str(a))
        self.assertEqual((code, out["status"], out["incomplete_reasons"]), (3, "incomplete", ["event-table-missing"]))


# ------------------------------------------------------------------------------------------------ published (acceptance)
class Published(Folder):
    def test_example_comparison(self):
        """The published cutflow of examples/recasting (acceptance): tau = 0.2, alpha = 0.05 as pre-registered."""
        code, out = cli("published", "--cutflow", str(EXAMPLE), "--tolerance-fraction", "0.2")
        self.assertEqual((code, out["status"], out["m"]), (0, "ok", 5))
        self.assertTrue(out["agrees"])
        rows = {r["step"]: r for r in out["steps"]}
        self.assertAlmostEqual(rows["trigger_and_cleaning"]["recast"]["eps"], 17020 / 20000, places=15)
        self.assertAlmostEqual(rows["trigger_and_cleaning"]["published"]["eps"], 34.4 / 40.0, places=15)
        self.assertAlmostEqual(out["z"], 2.5758293035489, places=9)
        self.assertEqual(item(out, "published-uncertainty-given")["result"], "pass")
        self.assertEqual(item(out, "published-uncertainty-statistical")["action"], "warned")
        self.assertEqual(out["source"].split(",")[0], "invented record of the J7 recasting example (examples/recasting/run.py)")
        code, strict = cli("published", "--cutflow", str(EXAMPLE), "--tolerance-fraction", "0")
        self.assertFalse(strict["agrees"])                     # a 2.9 sigma deviation at the trigger step
        # pulls -2.93 (trigger_and_cleaning) and -2.91 (met_gt_200) against z_{1-0.05/10} = 2.576, m = 5
        self.assertEqual(strict["disagreeing_steps"], ["trigger_and_cleaning", "met_gt_200"])

    def test_missing_uncertainties_warn_and_inconsistent_ones_are_incomplete(self):
        doc = json.loads(EXAMPLE.read_text())
        pub = doc["samples"][1]["yields"]
        del pub["met_gt_200"]["uncertainty"]
        p2 = self.dir / "nounc.json"
        p2.write_text(json.dumps(doc))
        code, out = cli("published", "--cutflow", str(p2), "--tolerance-fraction", "0.2")
        self.assertEqual((code, item(out, "published-uncertainty-given")["action"]), (0, "warned"))
        doc = json.loads(EXAMPLE.read_text())
        doc["samples"][1]["yields"]["sr_mass_150_1000"]["uncertainty"] = 2.0
        p2.write_text(json.dumps(doc))
        code, out = cli("published", "--cutflow", str(p2), "--tolerance-fraction", "0.2")
        self.assertEqual((code, out["status"]), (3, "incomplete"))

    def test_steps_absent_from_the_publication_are_listed_not_incomplete(self):
        doc = json.loads(EXAMPLE.read_text())
        del doc["samples"][1]["yields"]["lepton_veto"]
        p2 = self.dir / "fewer.json"
        p2.write_text(json.dumps(doc))
        code, out = cli("published", "--cutflow", str(p2), "--tolerance-fraction", "0.2")
        rows = {r["step"]: r for r in out["steps"]}
        self.assertEqual((code, out["m"]), (0, 4))
        self.assertIn("not in the published cutflow", rows["lepton_veto"]["reason"])
        self.assertEqual(rows["two_jets_pt_gt_50"]["reference_step"], "trigger_and_cleaning")

    def test_nothing_comparable_is_incomplete_not_a_disagreement(self):
        """Review r1 C3: a published cutflow with the root step only."""
        doc = json.loads(EXAMPLE.read_text())
        root = next(iter(doc["samples"][1]["yields"]))
        doc["samples"][1]["yields"] = {root: doc["samples"][1]["yields"][root]}
        p2 = self.dir / "rootonly.json"
        p2.write_text(json.dumps(doc))
        code, out = cli("published", "--cutflow", str(p2), "--tolerance-fraction", "0.2")
        self.assertEqual((code, out["status"], out["m"], out["agrees"]), (3, "incomplete", 0, None))
        self.assertTrue(any("no step could be compared" in r for r in out["incomplete_reasons"]))

    def test_tolerance_required_and_roles_checked(self):
        code, out = cli("published", "--cutflow", str(EXAMPLE))
        self.assertEqual(code, 2)
        code, out = cli("published", "--cutflow", str(EXAMPLE), "--tolerance-fraction", "0.2",
                        "--recast", "published_benchmark")
        self.assertEqual(code, 2)


# ------------------------------------------------------------------------------------------------ metamorphic
class Metamorphic(Folder):
    def test_swapping_the_sides(self):
        ev = chain_events(500, (0.8, 0.5, 0.3), 13)
        other = [(k, w, ({**f, "s3": 1 - f["s3"]} if f["s1"] and f["s2"] and i % 9 == 0 else f), sw)
                 for i, (k, w, f, sw) in enumerate(ev)]
        a = build_document(self.dir, CHAIN, [{"name": "fa", "kind": "mc", "weights": "unit", "events": ev}], "ma")
        b = build_document(self.dir, CHAIN, [{"name": "fb", "kind": "mc", "weights": "unit", "events": other}], "mb")
        _, ab = cli("sync", "--cutflow", str(a), "--other", str(b), "--tolerance-count", "0")
        _, ba = cli("sync", "--cutflow", str(b), "--other", str(a), "--tolerance-count", "0")
        for x, y in zip(ab["steps"], ba["steps"]):
            self.assertEqual((x["pass_a_only"], x["pass_b_only"], x["discordant"]),
                             (y["pass_b_only"], y["pass_a_only"], y["discordant"]))
            self.assertEqual(x["secondary_mcnemar_p"], y["secondary_mcnemar_p"])
        yd = {"root": {"n": 1000}, "s1": {"n": 800}, "s2": {"n": 410}, "s3": {"n": 120}}
        ys = {"root": {"n": 900}, "s1": {"n": 700}, "s2": {"n": 380}, "s3": {"n": 130}}
        d = build_document(self.dir, CHAIN, [{"name": "data", "kind": "data", "weights": "unit", "yields": yd},
                                             {"name": "sim", "kind": "mc", "weights": "unit", "yields": ys}], "sw")
        _, x = cli("stepwise", "--cutflow", str(d), "--sample-a", "data", "--sample-b", "sim")
        _, y = cli("stepwise", "--cutflow", str(d), "--sample-a", "sim", "--sample-b", "data")
        for r, s in zip(x["steps"], y["steps"]):
            self.assertAlmostEqual(r["difference"], -s["difference"], places=15)
            self.assertAlmostEqual(r["p_value"], s["p_value"], places=12)

    def test_permuting_event_rows_changes_nothing(self):
        ev = chain_events(300, (0.8, 0.5, 0.3), 14, weight=lambda r: r.lognormvariate(0, 0.3))
        alt = [(k, w, ({**f, "s1": 1 - f["s1"], "s2": 0, "s3": 0} if i % 17 == 0 else f), sw) for i, (k, w, f, sw) in enumerate(ev)]
        a = build_document(self.dir, CHAIN, [{"name": "fa", "kind": "mc", "weights": "non-negative", "events": ev}], "ra")
        b = build_document(self.dir, CHAIN, [{"name": "fb", "kind": "mc", "weights": "non-negative", "events": alt}], "rb")
        r = build_document(self.dir, CHAIN, [{"name": "fb", "kind": "mc", "weights": "non-negative",
                                              "events": list(reversed(alt))}], "rr")
        _, x = cli("sync", "--cutflow", str(a), "--other", str(b), "--tolerance-count", "0")
        _, y = cli("sync", "--cutflow", str(a), "--other", str(r), "--tolerance-count", "0")
        strip = lambda out: [{k: v for k, v in s.items() if k != "discordant_events"} for s in out["steps"]]  # noqa: E731
        self.assertEqual(strip(x), strip(y))
        key = lambda out: [sorted((e["key"]["run"], e["key"]["event"]) for e in s["discordant_events"]) for s in out["steps"]]  # noqa: E731
        self.assertEqual(key(x), key(y))


# ------------------------------------------------------------------------------------------------ 4. ledger
class Ledger(Folder):
    def artifact(self, out):
        sys.path.insert(0, str(ROOT / "skills" / "hep-statistics" / "scripts"))
        import result_artifact as ra
        a = SimpleNamespace(paradigm="frequentist", construction="other", test_statistic="other",
                            coverage_check="not-checked", coverage_method="exact tests (SEL-6 prereg)",
                            coverage_value=None, coverage_n_toys=None, label=["synthetic"], backend=None, poi=["eps"],
                            model=None, prior=None, sampler=None, assume_status=None, artifact_id="sel6-ledger",
                            objective="SEL-6", created="2026-12-10")
        return ra.build(out, a, None)

    def test_route_and_warning_reach_the_gate_summary(self):
        a = build_document(self.dir, CHAIN, [
            {"name": "data", "kind": "data", "weights": "unit",
             "yields": {"root": {"n": 100}, "s1": {"n": 80}, "s2": {"n": 40}, "s3": {"n": 12}}},
            {"name": "sim", "kind": "mc", "weights": "unit",
             "yields": {"root": {"n": 100}, "s1": {"n": 82}, "s2": {"n": 41}, "s3": {"n": 13}}}])
        code, out = cli("cumulative", "--cutflow", str(a), "--sample-a", "data", "--sample-b", "sim")
        art = self.artifact(out)
        self.assertEqual(json.dumps(art["extension"]["assumption_ledger"], sort_keys=True),
                         json.dumps(out["assumption_ledger"], sort_keys=True))
        from contracts.validate import publication_gate, validate_artifact
        self.assertTrue(validate_artifact(art).ok, validate_artifact(art).as_dict())
        summary = {i["name"]: i for i in publication_gate(art)["ledger_summary"]}
        self.assertEqual(summary["cumulative-steps-correlated"]["action"], "method-switched")
        self.assertEqual(summary["samples-independent"]["action"], "warned")

    def test_incomplete_run_reaches_the_artifact_as_incomplete(self):
        a = build_document(self.dir, CHAIN, [
            {"name": "x", "kind": "mc", "weights": "unit", "yields": {"root": {"n": 10}, "s1": {"n": 8}}},
            {"name": "y", "kind": "mc", "weights": "unit", "yields": {"root": {"n": 10}, "s1": {"n": 7}}}])
        code, out = cli("paired", "--cutflow", str(a))
        art = self.artifact(out)
        from contracts.validate import publication_gate
        self.assertEqual(art["extension"]["results"]["cli_status"], "incomplete")
        self.assertNotEqual(publication_gate(art)["status"], "passed")

    def test_declarations_equal_the_contract(self):
        contract = json.loads((ROOT / "contracts" / "tool_contracts" / "cutflow_compare.json").read_text())
        table = ap.table()["entries"][cc.ENTRY]
        self.assertEqual(sorted(table), sorted(cc.OPERATIONS))
        for o in contract["operations"]:
            self.assertEqual(o["applicability"], table[o["operation_id"]])
        from contracts.tool_contract import check
        res = check(contract, help_check=False)
        self.assertEqual(res["status"], "pass", res["findings"])


# ------------------------------------------------------------------------------------------------ 2. coverage
def _binom_pmf(n, p):
    if p in (0.0, 1.0):
        return [1.0 if (k == 0) == (p == 0.0) and k in (0, n) else 0.0 for k in range(n + 1)]
    lp, lq = math.log(p), math.log1p(-p)
    return [math.exp(cc._log_comb(n, k) + k * lp + (n - k) * lq) for k in range(n + 1)]


@functools.lru_cache(maxsize=None)
def _fisher_table(na, nb):
    """fisher_exact p-values of every table (k_a, k_b), computed once per (n_a, n_b)."""
    return tuple(tuple(cc.fisher_exact(ka, na - ka, kb, nb - kb) for kb in range(nb + 1)) for ka in range(na + 1))


def fisher_size(na, nb, p, alpha):
    pa, pb, pv = _binom_pmf(na, p), _binom_pmf(nb, p), _fisher_table(na, nb)
    return math.fsum(pa[ka] * pb[kb] for ka in range(na + 1) for kb in range(nb + 1) if pv[ka][kb] <= alpha)


@functools.lru_cache(maxsize=None)
def _mcnemar_rejection(d, alpha):
    """P(mcnemar_exact(b, d - b) <= alpha) for b ~ Bin(d, 1/2), computed once per (d, alpha)."""
    ph = _binom_pmf(d, 0.5)
    return math.fsum(ph[b] for b in range(d + 1) if cc.mcnemar_exact(b, d - b) <= alpha)


def mcnemar_size(n, q, alpha):
    pd = _binom_pmf(n, q)
    return math.fsum(pd[d] * _mcnemar_rejection(d, alpha) for d in range(n + 1))


def _toy_seed(base, i):
    from core.stats.toy_ensemble import toy_seed
    return toy_seed(base, i)


def _chain_flags(rng, n0, probs):
    """Survival matrix (n0 x K): event passes step k with probability p_k given step k-1."""
    alive = np.ones(n0, dtype=bool)
    out = []
    for p in probs:
        alive = alive & (rng.random(n0) < p)
        out.append(alive.copy())
    return out


def stepwise_toy(setting: str, rng, probs_b=None):
    """One toy of C3: list of per-step results of compare_step (side A unit weights, side B weighted)."""
    probs = [0.8, 0.5, 0.3]
    n0 = 4000
    surv_a = _chain_flags(rng, n0, probs)
    surv_b = _chain_flags(rng, n0, probs_b or probs)
    g = rng.standard_normal(n0)
    w = np.exp(0.5 * g)
    if setting == "W2":
        w = np.where(rng.random(n0) < 0.1, -w, w)
    step_w = [w, w, w]
    if setting == "W3":
        w2 = w * (0.9 + 0.2 * rng.random(n0))
        step_w = [w, w2, w2]
    out = []
    ref_a, ref_w, ref_mask = n0, w, np.ones(n0, dtype=bool)
    for k in range(3):
        na_k = int(surv_a[k].sum())
        ea = cc.conditional_efficiency(na_k, ref_a)
        wk, mk = step_w[k], surv_b[k]
        W_k, W_r = float(wk[mk].sum()), float(ref_w[ref_mask].sum())
        c_kk, c_rr = float((wk[mk] ** 2).sum()), float((ref_w[ref_mask] ** 2).sum())
        c_rk = float((ref_w[mk] * wk[mk]).sum())
        eb = cc.conditional_efficiency(W_k, W_r, c_kk, c_rr, c_rk, unweighted=False)
        if ea.get("eps") is None or eb.get("eps") is None or eb.get("variance") is None:
            out.append({"reason": "undefined"})
        else:
            out.append(cc.compare_step(ea, eb))
        ref_a, ref_w, ref_mask = na_k, wk, mk
    return out


def published_toy(setting: str, rng, z):
    probs = [0.86, 0.94, 0.73, 0.47, 0.84]
    if setting == "P1":
        n_rec, n_pub = 20000, 40000
        surv_r, surv_p = _chain_flags(rng, n_rec, probs), _chain_flags(rng, n_pub, probs)
        rec = [n_rec] + [int(s.sum()) for s in surv_r]
        pub_y = [0.001 * n for n in [n_pub] + [int(s.sum()) for s in surv_p]]
        pub_s = [0.001 * math.sqrt(n) for n in [n_pub] + [int(s.sum()) for s in surv_p]]
    else:
        n_rec, n_pub = 5000, 10000
        surv_r, surv_p = _chain_flags(rng, n_rec, probs), _chain_flags(rng, n_pub, probs)
        rec = [n_rec] + [int(s.sum()) for s in surv_r]
        w = 0.004 * np.exp(0.5 * rng.standard_normal(n_pub))
        masks = [np.ones(n_pub, dtype=bool)] + surv_p
        pub_y = [float(w[m].sum()) for m in masks]
        pub_s = [math.sqrt(float((w[m] ** 2).sum())) for m in masks]
    verdicts = []
    for k in range(1, 6):
        er = cc.conditional_efficiency(rec[k], rec[k - 1])
        ep = cc.published_conditional(pub_y[k], pub_y[k - 1], pub_s[k], pub_s[k - 1])
        if er.get("eps") is None or ep.get("eps") is None or ep.get("variance") is None:
            return None
        verdicts.append(cc.published_verdict(er, ep, 0.0, z)["agrees"])
    return all(verdicts)


@unittest.skipIf(np is None, "NumPy not installed")
class PreregisteredCoverage(unittest.TestCase):
    """Section 7.1 part 2, as pre-registered (coverage.prereg.json, committed before any of these ran)."""

    @classmethod
    def setUpClass(cls):
        cls.prereg = json.loads(PREREG.read_text(encoding="utf-8"))
        cls.results = {}

    @classmethod
    def tearDownClass(cls):
        print("\nSEL-6 coverage results:", json.dumps(cls.results, sort_keys=True), file=sys.stderr)

    def test_E1_fisher_size_is_exactly_at_most_alpha(self):
        e1 = self.prereg["exact"]["E1_fisher_size"]
        worst = 0.0
        for na, nb in e1["grid_n"]:
            for p in e1["grid_p"]:
                for alpha in e1["alpha"]:
                    size = fisher_size(na, nb, p, alpha)
                    worst = max(worst, size / alpha)
                    self.assertLessEqual(size, alpha + 1e-12, (na, nb, p, alpha))
        self.results["E1_max_size_over_alpha"] = worst

    def test_E2_mcnemar_size_is_exactly_at_most_alpha(self):
        e2 = self.prereg["exact"]["E2_mcnemar_size"]
        worst = 0.0
        for n in e2["grid_N"]:
            for q in e2["grid_q"]:
                for alpha in e2["alpha"]:
                    size = mcnemar_size(n, q, alpha)
                    worst = max(worst, size / alpha)
                    self.assertLessEqual(size, alpha + 1e-12, (n, q, alpha))
        self.results["E2_max_size_over_alpha"] = worst

    def test_C3_weighted_stepwise_size(self):
        c3 = self.prereg["toys"]["C3_stepwise_weighted_size"]
        n_toys, required = c3["n_toys"], 1362
        mt = cc._multiplicity()
        for name, spec in c3["settings"].items():
            kept = [0, 0, 0]
            tested = [0, 0, 0]
            holm_any = 0
            for i in range(n_toys):
                rng = np.random.default_rng(_toy_seed(spec["seed"], i))
                rows = stepwise_toy(name, rng)
                ps = []
                for k, r in enumerate(rows):
                    if "p_value" in r:
                        tested[k] += 1
                        kept[k] += r["p_value"] > 0.05
                        ps.append(r["p_value"])
                holm_any += any(mt.reject(ps, "holm", 0.05)) if ps else 0
            fractions = [kept[k] / tested[k] for k in range(3)]
            self.results[f"C3_{name}"] = {"not_rejected_fraction": fractions, "tested": tested,
                                          "holm_fwer": holm_any / n_toys}
            for k in range(3):
                self.assertGreaterEqual(tested[k], required, (name, k))
                self.assertGreaterEqual(fractions[k], 0.935, (name, k))
        shift = c3["recorded_without_criterion"]["power_W1_shift"]
        rejected = 0
        for i in range(shift["n_toys"]):
            rng = np.random.default_rng(_toy_seed(shift["seed"], i))
            r = stepwise_toy("W1", rng, probs_b=[0.75, 0.5, 0.3])[0]
            rejected += "p_value" in r and r["p_value"] <= 0.05
        self.results["C3_power_W1_shift_s1"] = rejected / shift["n_toys"]

    def test_C4_published_false_alarm(self):
        c4 = self.prereg["toys"]["C4_published_false_alarm"]
        z = cc.allowance_quantile(0.05, 5)
        for name, spec in c4["settings"].items():
            agree = tested = 0
            for i in range(c4["n_toys"]):
                rng = np.random.default_rng(_toy_seed(spec["seed"], i))
                v = published_toy(name, rng, z)
                if v is not None:
                    tested += 1
                    agree += v
            self.results[f"C4_{name}"] = {"agree_fraction": agree / tested, "tested": tested}
            self.assertGreaterEqual(tested, 812)
            self.assertGreaterEqual(agree / tested, 0.935, name)


class Timing(unittest.TestCase):
    """The deterministic acceptance and the coverage classes stay in the fast tier (<= 60 s for the module)."""

    def test_help_without_running(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), self.assertRaises(SystemExit) as ctx:
            cc.build_parser().parse_args(["--help"])
        self.assertEqual(ctx.exception.code, 0)
        self.assertIn("stepwise", buf.getvalue())
        t0 = time.perf_counter()
        cc.fisher_exact(10 ** 6 - 5000, 5000, 10 ** 6 - 5400, 5400)
        self.assertLess(time.perf_counter() - t0, 5.0)


if __name__ == "__main__":
    unittest.main()
