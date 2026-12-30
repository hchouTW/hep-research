"""hep-statistics MOD-1: the effective likelihood for weighted MC in template_fit.py (eff-fit, eff-toys), the rules for
bins with net weight <= 0, mixed signs and no MC, the Poisson-bootstrap option, and the Barlow-Beeston-lite
applicability condition of likelihood_limits.py. SYNTHETIC inputs; standard library only.

Four-part set (spec Part B 7.1): oracles (the negative-binomial closed form of the effective likelihood for equal
weights, the Poisson limit, an exact sum of logarithms at large alpha, the zero-event prescription in closed form;
agreement with the full Barlow-Beeston fit and, for nearly exact MC, with the naive fit); coverage is the preregistered
study (docs/dev/hep-statistics-plan/studies/MOD-1, development record; source repository only) plus a fast smoke run
of eff-toys here; negative benchmarks (net weight <= 0 and mixed signs rejected, never truncated; bootstrap without
events or seed rejected; few effective entries warned); label and ledger propagation (rules and outcomes in
assumption_ledger, through result_artifact.py to the publication gate). Metamorphic: bin permutation and the scale
invariance of a template's weights and generated total. Tolerances fixed before the first run.
"""
import contextlib
import io
import json
import math
import random
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from core.stats import applicability as ap  # noqa: E402
from core.stats import likelihood_limits as ll  # noqa: E402
from core.stats import template_fit as tf  # noqa: E402

ENTRY = "core/stats/template_fit.py"
PS = [(i + 1) / 36 for i in range(8)]
PB = [(8 - i) / 36 for i in range(8)]


def weighted_doc(seed=5, n_mc=900, low=0.25, high=1.75, events=False):
    """Two weighted templates (rising signal, falling background, 8 bins) and data at yields 1500 + 1500."""
    rng = random.Random(seed)
    tmpl = {}
    for name, p in (("sig", PS), ("bkg", PB)):
        bins, ws = [], []
        for i in range(8):
            for _ in range(int(n_mc * p[i])):
                bins.append(i)
                ws.append(rng.uniform(low, high))
        if events:
            tmpl[name] = {"events": {"bin": bins, "w": ws}}
        else:
            sw, s2 = [0.0] * 8, [0.0] * 8
            for b, w in zip(bins, ws):
                sw[b] += w
                s2[b] += w * w
            tmpl[name] = {"sumw": sw, "sumw2": s2}
    counts = [round(1500 * PS[i] + 1500 * PB[i]) for i in range(8)]
    return {"data": counts, "templates": tmpl}


def run(*argv, doc=None, appl=None):
    with tempfile.TemporaryDirectory() as td:
        path = Path(td) / "in.json"
        path.write_text(json.dumps(doc))
        extra = []
        if appl is not None:
            (Path(td) / "appl.json").write_text(json.dumps(appl))
            extra = ["--applicability", str(Path(td) / "appl.json")]
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = tf.main([argv[0], "--input", str(path), *argv[1:], *extra])
        return code, json.loads(buf.getvalue())


def ledger(out):
    return {i["name"]: i for i in out.get("assumption_ledger", [])}


class Oracles(unittest.TestCase):
    def test_equal_weights_negative_binomial(self):
        # m MC events of weight w: alpha = m + 1, beta = 1 / w, L = C(k + m, k) w^k (1 + w)^-(k + m + 1)
        for m, w, k in ((3, 0.5, 0), (3, 0.5, 4), (20, 2.0, 37), (200, 0.1, 25), (5000, 1.3, 6400)):
            exact = (math.lgamma(k + m + 1) - math.lgamma(k + 1) - math.lgamma(m + 1) + k * math.log(w)
                     - (k + m + 1) * math.log1p(w))
            got = tf.eff_bin_log_likelihood(k, m * w, m * w * w) - math.lgamma(k + 1)
            self.assertLess(abs(got - exact), 1e-9 * max(1.0, abs(exact)), (m, w, k))

    def test_poisson_limit(self):
        for k, mu in ((0, 3.0), (7, 4.2), (150, 160.0)):
            pois = (k * math.log(mu) if k else 0.0) - mu
            self.assertEqual(tf.eff_bin_log_likelihood(k, mu, 0.0), pois)
            self.assertLess(abs(tf.eff_bin_log_likelihood(k, mu, 1e-12 * mu) - pois), 1e-6)

    def test_large_alpha_has_no_cancellation(self):
        for alpha, k in ((1e12, 5), (3e7, 40), (10.0, 3), (10.000001, 3), (9.999999, 3)):
            exact = math.fsum(math.log(alpha + i) for i in range(k))
            self.assertLess(abs(tf._lgamma_ratio(alpha, k) - exact), 1e-12 * abs(exact), (alpha, k))

    def test_zero_event_prescription(self):
        # alpha = 1, beta = 1 / wbar: L(k) = wbar^k / (1 + wbar)^(k + 1), finite (mu = 0 alone would give L = 0)
        for wbar, k in ((0.7, 0), (0.7, 3), (2.5, 1)):
            exact = k * math.log(wbar) - (k + 1) * math.log1p(wbar)
            self.assertLess(abs(tf.eff_bin_log_likelihood_ab(k, 1.0, 1.0 / wbar) - math.lgamma(k + 1) - exact), 1e-12)
        with self.assertRaises(tf.ToyError):
            tf.eff_bin_log_likelihood(2, 0.0, 0.49)

    def test_nearly_exact_mc_equals_naive(self):
        doc = weighted_doc()
        for t in doc["templates"].values():   # 1e6 times more MC events of 1e-6 the weight: same sum w
            t["sumw2"] = [v * 1e-6 for v in t["sumw2"]]
        out = tf.eff_fit(doc)
        for n in ("sig", "bkg"):
            e, nv = out["effective_likelihood"][n], out["naive"][n]
            self.assertLess(abs(e["yield"] / nv["yield"] - 1), 1e-3)
            self.assertLess(abs(e["error"] / nv["error"] - 1), 1e-2)

    def test_agrees_with_full_barlow_beeston_for_unit_weights(self):
        rng = random.Random(11)
        tmpl = {n: [sum(1 for _ in range(int(450 * p[i])) if rng.random() < 0.97) for i in range(8)]
                for n, p in (("sig", PS), ("bkg", PB))}
        doc = {"data": [round(1500 * PS[i] + 1500 * PB[i]) for i in range(8)], "templates": tmpl}
        eff, bb = tf.eff_fit(doc), tf.bb_fit(doc)
        for n in ("sig", "bkg"):
            self.assertLess(abs(eff["effective_likelihood"][n]["error"] / bb["barlow_beeston"][n]["error"] - 1), 0.1)
            self.assertLess(abs(eff["effective_likelihood"][n]["yield"] - bb["barlow_beeston"][n]["yield"]),
                            0.25 * bb["barlow_beeston"][n]["error"])

    def test_error_inflation_follows_the_mc_to_data_ratio(self):
        # k = N_eff / Y ~ 0.45 here: the effective-likelihood error exceeds the naive one by about sqrt(1 + 1/k)
        out = tf.eff_fit(weighted_doc())
        infl = out["error_inflation_eff_over_naive"]["sig"]
        self.assertTrue(1.5 < infl < 2.0, infl)


class Metamorphic(unittest.TestCase):
    def test_bin_permutation(self):
        doc = weighted_doc()
        perm = [3, 0, 7, 5, 1, 6, 2, 4]
        pd = {"data": [doc["data"][i] for i in perm],
              "templates": {n: {k: [t[k][i] for i in perm] for k in ("sumw", "sumw2")} for n, t in doc["templates"].items()}}
        a, b = tf.eff_fit(doc), tf.eff_fit(pd)
        for n in ("sig", "bkg"):
            self.assertLess(abs(a["effective_likelihood"][n]["yield"] / b["effective_likelihood"][n]["yield"] - 1), 1e-6)

    def test_weight_scale_invariance(self):
        doc = weighted_doc()
        scaled = json.loads(json.dumps(doc))
        c = 7.3
        t = scaled["templates"]["sig"]
        t["sumw"] = [v * c for v in t["sumw"]]
        t["sumw2"] = [v * c * c for v in t["sumw2"]]
        scaled["mc_events"] = {"sig": c * sum(doc["templates"]["sig"]["sumw"])}
        a, b = tf.eff_fit(doc), tf.eff_fit(scaled)
        for n in ("sig", "bkg"):
            self.assertLess(abs(a["effective_likelihood"][n]["yield"] / b["effective_likelihood"][n]["yield"] - 1), 1e-6)


class Rules(unittest.TestCase):
    def signed(self):
        doc = weighted_doc()
        t = doc["templates"]["bkg"]
        t["weights"] = "signed"
        t["sumw_neg"] = [0.0] * 8
        t["sumw"][7], t["sumw_neg"][7] = -2.0, 12.0     # net weight < 0 in bin 8
        t["sumw2"][7] = 30.0
        t["sumw"][6], t["sumw_neg"][6] = t["sumw"][6] - 6.0, 6.0   # mixed signs, positive net, bin 7
        t["sumw2"][6] += 18.0
        return doc

    def test_net_weight_not_positive_is_rejected_not_truncated(self):
        code, out = run("eff-fit", doc=self.signed())
        self.assertEqual(code, 2)
        self.assertIn("net-weight-positive", out["error"])
        self.assertIn("never truncated", out["error"])

    def test_merge_then_mixed_sign_is_rejected_by_default(self):
        doc = self.signed()
        doc["mc_rules"] = {"net_weight": "merge"}
        code, out = run("eff-fit", doc=doc)
        self.assertEqual(code, 2)
        self.assertIn("positive-weights-per-bin", out["error"])

    def test_merge_with_moment_match(self):
        doc = self.signed()
        doc["mc_rules"] = {"net_weight": "merge", "mixed_sign": "moment-match"}
        code, out = run("eff-fit", doc=doc)
        self.assertEqual(code, 0, out)
        self.assertEqual(out["bins"], 7)
        self.assertEqual(out["mc_handling"]["merged_bins"], [[7, 8]])
        led = ledger(out)
        self.assertEqual(led["net-weight-positive"]["result"], "pass")
        self.assertEqual(led["net-weight-positive"]["evidence"]["merged_bins"], [[7, 8]])
        self.assertEqual(led["mixed-sign-moment-match"]["action"], "warned")
        self.assertTrue(any(w.startswith("mixed-sign-moment-match") for w in out["warnings"]))

    def test_sumw2_above_sumw_squared_is_mixed(self):
        doc = weighted_doc()
        t = doc["templates"]["sig"]
        t["sumw2"][4] = t["sumw"][4] ** 2 * 1.5     # only signed weights give sum w^2 > (sum w)^2
        inp = tf._load_eff(doc)
        self.assertEqual(inp["mixed"], [("sig", 4)])

    def empty_doc(self):
        doc = weighted_doc()
        for t in doc["templates"].values():
            t["sumw"][0] = t["sumw2"][0] = 0.0
        doc["data"][0] = 3
        return doc

    def test_empty_bin_mean_weight_prescription(self):
        code, out = run("eff-fit", doc=self.empty_doc())
        self.assertEqual(code, 0, out)
        led = ledger(out)
        self.assertEqual(led["empty-mc-bins"]["action"], "warned")
        self.assertEqual(led["empty-mc-bins"]["evidence"], {"rule": "mean-weight", "bins": [1]})
        self.assertTrue(math.isfinite(out["effective_likelihood"]["sig"]["yield"]))

    def test_empty_bin_merge(self):
        doc = self.empty_doc()
        doc["mc_rules"] = {"empty_bin": "merge"}
        code, out = run("eff-fit", doc=doc)
        self.assertEqual(code, 0, out)
        self.assertEqual(out["mc_handling"]["merged_bins"], [[1, 2]])
        self.assertEqual(ledger(out)["empty-mc-bins"]["result"], "pass")

    def test_unknown_rule_rejected(self):
        doc = weighted_doc()
        doc["mc_rules"] = {"net_weight": "clip"}
        self.assertEqual(run("eff-fit", doc=doc)[0], 2)

    def test_few_effective_entries_warned(self):
        doc = weighted_doc(n_mc=12)
        code, out = run("eff-fit", doc=doc)
        self.assertEqual(ledger(out)["effective-mc-entries"]["action"], "warned")
        override = {"overrides": [{"condition": "effective-mc-entries", "value": 1, "justification": "probe"}]}
        code, out = run("eff-fit", doc=doc, appl=override)
        self.assertEqual(ledger(out)["effective-mc-entries"]["result"], "pass")


class Bootstrap(unittest.TestCase):
    def test_mc_bootstrap_error(self):
        code, out = run("eff-fit", "--mc-bootstrap", "200", "--seed", "4", doc=weighted_doc(events=True))
        self.assertEqual(code, 0, out)
        mb = out["mc_bootstrap"]
        self.assertEqual(mb["replicas_used"], 200)
        for n in ("sig", "bkg"):
            comb, eff = mb["yields"][n]["combined_error"], out["effective_likelihood"][n]["error"]
            self.assertLess(abs(comb / eff - 1), 0.25, (n, comb, eff))
        again = run("eff-fit", "--mc-bootstrap", "200", "--seed", "4", doc=weighted_doc(events=True))[1]
        self.assertEqual(again["mc_bootstrap"], mb)

    def test_bootstrap_needs_events_and_seed(self):
        self.assertEqual(run("eff-fit", "--mc-bootstrap", "50", "--seed", "1", doc=weighted_doc())[0], 2)
        self.assertEqual(run("eff-fit", "--mc-bootstrap", "50", doc=weighted_doc(events=True))[0], 2)

    def test_event_level_equals_sums(self):
        a = tf.eff_fit(weighted_doc(events=True))["effective_likelihood"]
        b = tf.eff_fit(weighted_doc())["effective_likelihood"]
        for n in ("sig", "bkg"):
            self.assertLess(abs(a[n]["yield"] / b[n]["yield"] - 1), 1e-9)


class Toys(unittest.TestCase):
    def test_eff_toys_both_fluctuations(self):
        for extra in ((), ("--mc-fluctuation", "bootstrap")):
            code, out = run("eff-toys", "--toys", "30", "--seed", "3", *extra, doc=weighted_doc(events=True))
            self.assertEqual(code, 0, out)
            self.assertEqual(out["toys_used"] + out["toys_skipped"] + out["toys_failed_fit"], 30)
            self.assertIn("pull_width", out["fits"]["effective_likelihood"]["sig"])
            self.assertEqual(ledger(out)["toy-failure-rate"]["result"], "pass")

    def test_boundary_yields_left_out_of_the_pulls(self):
        # review r1 C1: a tiny true background puts some fitted yields on the 1e-9 bound, where the placeholder
        # variance would give pulls of about 1e153; they are counted (boundary_fits), not pulled
        doc = weighted_doc(n_mc=300)
        doc["true_yields"] = {"sig": 1500.0, "bkg": 0.5}
        out = tf.eff_toys(doc, 60, 9)
        got = out["fits"]["effective_likelihood"]["bkg"]
        self.assertGreater(got["boundary_fits"], 0)
        self.assertLess(got["pull_width"], 20.0)
        self.assertLess(abs(got["mean_pull"]), 20.0)
        self.assertEqual(got["pulls_used"] + got["boundary_fits"], out["toys_used"])
        # review r2 C1-r2: frequent boundary fits are flagged, not hidden
        code, cli = run("eff-toys", "--toys", "60", "--seed", "9", doc=doc)
        item = ledger(cli)["boundary-fits"]
        self.assertEqual((code, item["result"], item["action"]), (0, "fail", "warned"))
        self.assertEqual(ledger(cli)["toy-failure-rate"]["evidence"]["boundary_fits"]["bkg"], got["boundary_fits"])

    def test_forced_boundary_fits_are_warned(self):
        # review r2 C1-r2: 40% of the effective-likelihood fits forced onto the bound must not pass silently
        orig, calls = tf._fit_eff_full, {"n": 0}

        def forced(*a, **k):
            y, th, cov, llv, dg = orig(*a[:7], **k)      # without the maximum already known: every start is fitted
            calls["n"] += 1
            if calls["n"] % 5 in (1, 2):
                y = [y[0], 1e-9]
                dg = dict(dg, outcome="converged-at-boundary", boundary_yields=[1])
            return y, th, cov, llv, dg
        doc = weighted_doc()
        doc["true_yields"] = {"sig": 1500.0, "bkg": 1500.0}   # no truth fit: every call of the fit is a toy fit
        tf._fit_eff_full = forced
        try:
            code, out = run("eff-toys", "--toys", "50", "--seed", "3", doc=doc)
        finally:
            tf._fit_eff_full = orig
        self.assertEqual(code, 0, out)
        self.assertEqual(out["fits"]["effective_likelihood"]["bkg"]["boundary_fits"], 20)
        self.assertEqual(out["fits"]["effective_likelihood"]["bkg"]["pulls_used"], 30)
        self.assertEqual(ledger(out)["boundary-fits"]["action"], "warned")
        self.assertTrue(any(w.startswith("boundary-fits") for w in out["warnings"]))
        code, out = run("eff-toys", "--toys", "50", "--seed", "3", doc=doc)
        self.assertEqual(ledger(out)["boundary-fits"]["result"], "pass")

    def test_failure_warning_names_the_fit(self):
        # review r1 C2: the eff-toys warning names the effective-likelihood fit; the bb/wbb text is unchanged
        self.assertIn("failed the effective-likelihood fit", tf._toy_failure_warning(100, 50, 40, 10, "effective-likelihood")[0])
        self.assertIn("failed the Barlow-Beeston fit", tf._toy_failure_warning(100, 50, 40, 10)[0])
        self.assertIn("skipped as empty (10)", tf._toy_failure_warning(100, 50, 40, 10)[0])
        self.assertIn("skipped as empty or with a bin", tf._toy_failure_warning(100, 50, 40, 10, "x",
                                                                                "empty or with a bin of net weight")[0])

    def test_bootstrap_toys_need_events(self):
        self.assertEqual(run("eff-toys", "--toys", "30", "--seed", "3", "--mc-fluctuation", "bootstrap",
                             doc=weighted_doc())[0], 2)


class BarlowBeestonLite(unittest.TestCase):
    def shape(self, mc_stat):
        bins = [{"n": 12, "b": 10.0, "s": 2.0}, {"n": 25, "b": 20.0, "s": 5.0}]
        if mc_stat is not None:
            for x, m in zip(bins, mc_stat):
                x["mc_stat"] = m
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "in.json"
            p.write_text(json.dumps({"bins": bins}))
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = ll.main(["shape-limit", "--seed", "1", "--input", str(p)])
        return code, json.loads(buf.getvalue())

    def test_few_mc_events_warned(self):
        code, out = self.shape([5.0, 2.0])          # (10/5)^2 = 4 equivalent MC events
        item = ledger(out)["bb-lite-mc-statistics"]
        self.assertEqual((item["result"], item["action"]), ("fail", "warned"))
        self.assertEqual(item["evidence"]["value"], 4.0)
        self.assertTrue(any("eff-fit" in w for w in out["warnings"]))

    def test_enough_mc_events_pass(self):
        self.assertEqual(ledger(self.shape([1.0, 2.0])[1])["bb-lite-mc-statistics"]["result"], "pass")

    def test_no_mc_stat_no_item(self):
        self.assertNotIn("bb-lite-mc-statistics", ledger(self.shape(None)[1]))


class LedgerAndContract(unittest.TestCase):
    def test_ledger_reaches_the_artifact_and_the_gate_summary(self):
        doc = Rules().empty_doc()
        code, out = run("eff-fit", doc=doc)
        import importlib.util
        spec = importlib.util.spec_from_file_location("mod1_result_artifact",
                                                      ROOT / "skills" / "hep-statistics" / "scripts" / "result_artifact.py")
        ra = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ra)
        a = SimpleNamespace(paradigm="frequentist", construction="other", test_statistic="none",
                            coverage_check="not-checked", coverage_method="not studied (MOD-1 probe)",
                            coverage_value=None, coverage_n_toys=None, label=["observed"], backend=None, poi=["sig"],
                            model=None, prior=None, sampler=None, assume_status=None, artifact_id="mod1-ledger",
                            objective="MOD-1", created="2026-12-12")
        art = ra.build(out, a, None)
        self.assertEqual(json.dumps(art["extension"]["assumption_ledger"], sort_keys=True),
                         json.dumps(out["assumption_ledger"], sort_keys=True))
        from contracts.validate import publication_gate, validate_artifact
        self.assertTrue(validate_artifact(art).ok, validate_artifact(art).as_dict())
        summary = {i["name"]: i for i in publication_gate(art)["ledger_summary"]}
        self.assertEqual(summary["empty-mc-bins"]["action"], "warned")

    def test_declarations_equal_the_contract(self):
        contract = json.loads((ROOT / "contracts" / "tool_contracts" / "template_fit.json").read_text())
        table = ap.table()["entries"][ENTRY]
        self.assertEqual(sorted(table), ["eff-fit", "eff-toys"])
        for o in contract["operations"]:
            self.assertEqual(o["applicability"], table[o["operation_id"]])
        from contracts.tool_contract import check
        res = check(contract, help_check=False)
        self.assertEqual(res["status"], "pass", res["findings"])


if __name__ == "__main__":
    unittest.main()
