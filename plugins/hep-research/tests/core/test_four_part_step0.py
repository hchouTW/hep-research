"""Four-part test set (Part B section 7.1) for Step 0 tools whose Capabilities row was below
tested-in-declared-environment (hep-statistics T2, review r1 B2): oracle, coverage, negative benchmark, and label and
ledger propagation, for `simcal_chain.py check` and `p4` and `unfolding_diagnostics.py closure`.

Tolerances are registered here, before the runs (section 7.1 item 1):
- simcal oracle: exact equality with the hand-derived graph results (the checks are deterministic set computations);
- closure coverage: TSVD keeping every singular value (the exact inverse) of the 4-bin test response, Poisson toys
  at the test truth, N = 1500 toys, seed 20261210. Pass when every per-bin mean pull satisfies |m| <= 3/sqrt(N) and
  every per-bin pull width w satisfies |w - 1| <= 3/sqrt(2 N). Per-bin 68.27% coverage of the analytic sigma is
  counted from the same toys and passes when it is >= 0.6827 - 0.03 (CMB-2 rule, delta = 0.03, m = 4 bins: N needs
  z_(1-0.05/4)^2 C (1 - C) / delta^2 = 1206 <= 1500; binomial error 0.012 at N = 1500, so the error clause uses the
  4-bin mean coverage, binomial error 0.006).
Coverage does not apply to `simcal_chain.py` check and p4: they return no estimate and no interval, only deterministic
graph verdicts (reasoned not-applicable, recorded in docs/capability-matrix.md).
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

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "skills" / "hep-statistics" / "scripts"))

from core.simcal import chain  # noqa: E402
from core.stats import unfolding_diagnostics as ud  # noqa: E402
from tests.core.test_applicability_step0 import load_script, run  # noqa: E402
from tests.core.test_stats_unfolding_diagnostics import N, make_doc  # noqa: E402

FIXTURES = ROOT / "core" / "simcal" / "data"


def _gate_of(cli_out: dict, workdir: Path, name: str):
    """Write the CLI output through result_artifact.py and return (artifact, publication gate)."""
    import result_artifact as ra
    from contracts.validate import publication_gate
    src, dst = workdir / f"{name}.cli.json", workdir / f"{name}.art.json"
    src.write_text(json.dumps(cli_out))
    with contextlib.redirect_stdout(io.StringIO()):
        code = ra.main(["--cli-output", str(src), "--poi", "mu", "--construction", "asymptotic",
                        "--test-statistic", "q_mu_tilde", "--label", "observed", "--artifact-id",
                        f"synthetic-t2-{name}", "--out", str(dst)])
    art = json.loads(dst.read_text())
    return code, art, publication_gate(art)


# a chain root -> mid -> det -> obs, with a side branch side -> obs
GRAPH = {"nodes": [dict(id=n, kind="stage", kernel="density", stage=str(k))
                   for k, n in enumerate(("root", "mid", "det", "side"))]
         + [{"id": "obs", "kind": "observation", "kernel": "deterministic", "stage": "4"}],
         "edges": [{"from": "root", "to": "mid"}, {"from": "mid", "to": "det"}, {"from": "det", "to": "obs"},
                   {"from": "side", "to": "obs"}]}


class SimcalChainOracle(unittest.TestCase):
    def test_p4_reachability_matches_the_hand_derivation(self):
        """p4 oracle (section 3.4, derived by hand). An injection on mid->det (det is upstream of obs) constrains a
        theta on det (det->obs avoids the edge) and on side (side->obs avoids it), but not on root or mid (every path
        to obs crosses the edge). A known input into the root constrains every node with a path to obs."""
        inj = {"id": "inj", "type": "mid-chain-injection", "edge": {"from": "mid", "to": "det"}, "observation": "obs"}
        known = {"id": "known", "type": "known-input", "edge": {"into": "root"}, "observation": "obs"}
        pars = [{"name": f"t_{n}", "role": "theta", "nodes": [n]} for n in ("root", "mid", "det", "side")]
        got = chain.p4({"stage_graph": GRAPH, "references": [inj], "parameters": pars})
        self.assertEqual(got["parameters"], {"t_root": [], "t_mid": [], "t_det": ["inj"], "t_side": ["inj"]})
        self.assertEqual((got["status"], got["unconstrainable"]), ("failed", ["t_root", "t_mid"]))
        got = chain.p4({"stage_graph": GRAPH, "references": [inj, known], "parameters": pars})
        self.assertEqual(got["parameters"], {"t_root": ["known"], "t_mid": ["known"], "t_det": ["inj", "known"],
                                             "t_side": ["inj", "known"]})
        self.assertEqual(got["status"], "passed")
        disabled = dict(known, enabled=False)
        got = chain.p4({"stage_graph": GRAPH, "references": [inj, disabled], "parameters": pars})
        self.assertEqual(got["unconstrainable"], ["t_root", "t_mid"])

    def test_check_findings_match_the_hand_derivation(self):
        """check oracle: the graph above is a DAG with every reference placed (no finding); a known input into a
        non-root node and an injection on an edge that does not exist are each one finding of the stated code; an
        edge obs -> root closes a cycle."""
        self.assertEqual(chain.check_graph(GRAPH), [])
        good = [{"id": "known", "type": "known-input", "edge": {"into": "root"}, "observation": "obs"}]
        self.assertEqual(chain.check_references(GRAPH, good), [])
        bad = [{"id": "k2", "type": "known-input", "edge": {"into": "mid"}, "observation": "obs"},
               {"id": "i2", "type": "mid-chain-injection", "edge": {"from": "root", "to": "det"}, "observation": "obs"}]
        self.assertEqual([f["code"] for f in chain.check_references(GRAPH, bad)],
                         ["reference.known_input_edge", "reference.injection_not_split"])
        cyc = dict(GRAPH, edges=GRAPH["edges"] + [{"from": "obs", "to": "root"}])
        self.assertEqual([f["code"] for f in chain.check_graph(cyc)], ["graph.cycle"])


class SimcalChainLedger(unittest.TestCase):
    def test_failed_check_and_p4_ledgers_hold_the_artifact_gate(self):
        """Label and ledger propagation: the failed stage-graph-dag item of check (a cycle) and the failed
        reference-coverage item of p4 travel through result_artifact.py into the artifact, whose publication gate
        does not pass; the passing fixture's ledger travels too and does not hold the gate on its own."""
        sm = load_script("simcal_chain")
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            fx = json.loads((FIXTURES / "ecal.json").read_text())
            edges = fx["contract"]["stage_graph"]["edges"]
            edges.append({"from": edges[-1]["to"], "to": edges[0]["from"]})
            (d / "cyc.json").write_text(json.dumps(fx))
            code, out = run(sm.main, ["check", "--contract", str(d / "cyc.json")])
            self.assertEqual((code, out["status"]), (1, "failed"))
            _, art, gate = _gate_of(out, d, "cyc")
            items = {i["name"]: i for i in art["extension"]["assumption_ledger"]}
            self.assertEqual((items["stage-graph-dag"]["result"], items["stage-graph-dag"]["action"]), ("fail", "none"))
            self.assertNotEqual(gate["status"], "passed")
            fx = json.loads((FIXTURES / "toy_detector_subgraph.json").read_text())
            fx["contract"]["references"] = [dict(r, enabled=r["id"] == "single_photoelectron")
                                            for r in fx["contract"]["references"]]
            (d / "sub.json").write_text(json.dumps(fx))
            code, out = run(sm.main, ["p4", "--contract", str(d / "sub.json")])
            self.assertEqual(code, 1)
            _, art, gate = _gate_of(out, d, "p4")
            items = {i["name"]: i for i in art["extension"]["assumption_ledger"]}
            self.assertEqual(items["reference-coverage"]["result"], "fail")
            self.assertNotEqual(gate["status"], "passed")
            code, out = run(sm.main, ["check", "--contract", str(FIXTURES / "ecal.json")])
            self.assertEqual(code, 0)
            _, art, gate = _gate_of(out, d, "ok")
            self.assertEqual({i["result"] for i in art["extension"]["assumption_ledger"]}, {"pass"})


class ClosureCoverage(unittest.TestCase):
    TOYS, SEED = 1500, 20261210

    def test_exact_inverse_pulls_and_coverage_in_toys(self):
        """Coverage (section 7.1 item 2, tolerances in the module docstring): the closure tool's mean pulls and pull
        widths of the exact inverse at N = 1500 toys, and the 68.27% coverage of its analytic sigma from the same
        Poisson toys (same seed, same draw order as the tool)."""
        doc = make_doc(test_tilt=0.3)
        res = ud.closure(doc, "tsvd", N, self.TOYS, self.SEED)
        self.assertTrue(res["sigma_source"].startswith("analytic"))
        for m in res["mean_pull_per_bin"]:
            self.assertLessEqual(abs(m), 3.0 / math.sqrt(self.TOYS), res["mean_pull_per_bin"])
        # per-bin widths and coverage, recomputed from the tool's own estimator, sigma and draw order
        r, truth, prior, p = ud._unpack(doc, "tsvd", N)
        test_truth = doc["test_truth"]
        est, a = ud._estimator("tsvd", p, r, ud._mu(r, truth), prior)
        mu_test = ud._mu(r, test_truth)
        sigma = [math.sqrt(c[j]) for j, c in enumerate(ud._cov(a, mu_test))]
        rng = random.Random(self.SEED)
        draws = [est([ud.poisson_draw(rng, m) for m in mu_test]) for _ in range(self.TOYS)]
        means = [sum(x[j] for x in draws) / self.TOYS for j in range(N)]
        for j in range(N):
            self.assertAlmostEqual((means[j] - test_truth[j]) / sigma[j], res["mean_pull_per_bin"][j], places=9)
        cover = []
        for j in range(N):
            pulls = [(x[j] - test_truth[j]) / sigma[j] for x in draws]
            width = ud._std(pulls)
            self.assertLessEqual(abs(width - 1.0), 3.0 / math.sqrt(2.0 * self.TOYS), (j, width))
            cover.append(sum(abs(z) <= 1.0 for z in pulls) / self.TOYS)
        for c in cover:
            self.assertGreaterEqual(c, 0.6827 - 0.03, cover)
        mean_cover = sum(cover) / N
        self.assertLessEqual(math.sqrt(mean_cover * (1 - mean_cover) / (N * self.TOYS)), 0.01)


class ClosureNegative(unittest.TestCase):
    def test_biased_regularized_closure_is_warned(self):
        """Negative benchmark: Tikhonov at relative strength 0.1 on a test truth tilted by 30% (200 toys, seed 1) is
        biased; closure keeps status ok and warns closure-bias-negligible and mean-pull-unbiased (section 7.4: never
        an unwarned ok), while the analytic pull width stays covered."""
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / "in.json"
            src.write_text(json.dumps(make_doc(test_tilt=0.3)))
            code, out = run(ud.main, ["closure", "--method", "tikhonov", "--param", "0.1", "--toys", "200",
                                      "--seed", "1", "--input", str(src)])
        self.assertEqual(code, 0, out)
        got = {i["name"]: (i["result"], i["action"]) for i in out["assumption_ledger"]}
        self.assertEqual(got["closure-bias-negligible"], ("fail", "warned"))
        self.assertEqual(got["mean-pull-unbiased"], ("fail", "warned"))
        self.assertEqual(got["pull-width-covered"], ("pass", "none"))


class ClosureLedger(unittest.TestCase):
    def test_warned_closure_items_reach_the_artifact(self):
        """Label and ledger propagation: closure of a test truth equal to the model truth carries the warned
        test-truth-differs item; result_artifact.py copies it into the artifact ledger unchanged."""
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "in.json").write_text(json.dumps(make_doc(test_tilt=0.0)))
            code, out = run(ud.main, ["closure", "--method", "tikhonov", "--param", "0.01", "--toys", "50",
                                      "--seed", "1", "--input", str(d / "in.json")])
            self.assertEqual(code, 0, out)
            warned = [i for i in out["assumption_ledger"] if i["name"] == "test-truth-differs"]
            self.assertEqual([(i["result"], i["action"]) for i in warned], [("fail", "warned")])
            _, art, _ = _gate_of(out, d, "closure")
            self.assertIn(warned[0], art["extension"]["assumption_ledger"])


if __name__ == "__main__":
    unittest.main()
