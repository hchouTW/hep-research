"""hep-statistics UNC-2: the command line of core/stats/poisson_bootstrap.py and its applicability conditions
(contracts/tool_contracts/poisson_bootstrap.json).

- Acceptance (spec Part B section 6.5 UNC-2): two independently run analyses (separate processes, their own event lists
  in different orders, different field names, extra events of their own) produce identical weights for the same event
  keys; replicas computed by two analyses on their own events pair through `covariance` to the correlation of the
  shared events.
- Negative benchmarks (section 7.1 part 3): every declared condition fires on an input outside it and passes inside it
  (reject exit 2, refuse and fail exit 1, calibrate incomplete exit 3 with replicas_needed, warn exit 0 with the
  warning), overrides and declarations are recorded.
- Label and ledger propagation (section 7.1 part 4): the ledger reaches the statistical-result artifact of
  result_artifact.py and the publication gate unchanged.
All inputs SYNTHETIC.
"""
import contextlib
import importlib.util
import io
import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from core.stats import applicability as ap  # noqa: E402
from core.stats import poisson_bootstrap as pb  # noqa: E402

try:
    import numpy  # noqa: F401
    HAVE_NUMPY = True
except ImportError:
    HAVE_NUMPY = False

MODULE = ROOT / "core" / "stats" / "poisson_bootstrap.py"
DATA_SCHEME = {"scope": "cross-analysis", "kind": "data", "fields": {"run": "run", "event": "event"},
        "stream_policy": "physical-event"}


def overlap(n_a_only, n_ab, n_b_only, run=1):
    events, i = [], 0
    for part, chans in ((n_a_only, "A"), (n_ab, "AB"), (n_b_only, "B")):
        for _ in range(part):
            events.append({"key": {"run": run, "event": i}, "channels": {c: 1.0 for c in chans}})
            i += 1
    return events


SUMS = [{"name": "A", "statistic": "sum", "channel": "A"}, {"name": "B", "statistic": "sum", "channel": "B"}]


class Base(unittest.TestCase):
    def setUp(self):
        self.workdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.workdir.cleanup)
        self.n = 0

    def file(self, doc) -> str:
        self.n += 1
        p = Path(self.workdir.name) / f"in{self.n}.json"
        p.write_text(json.dumps(doc))
        return str(p)

    def run_cli(self, argv):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = pb.main(argv)
        return code, json.loads(buf.getvalue())

    def correlate(self, events, measurements=SUMS, scheme=DATA_SCHEME, replicas=2000, extra=()):
        return self.run_cli(["correlate", "--input", self.file({"scheme": scheme, "events": events,
                                                                 "measurements": measurements}),
                             "--replicas", str(replicas)] + list(extra))

    def item(self, out, name):
        hits = [i for i in out.get("assumption_ledger", []) if i["name"] == name]
        return hits[-1] if hits else None


class IndependentAnalyses(Base):
    def test_two_processes_give_identical_weights_for_the_same_keys(self):
        ev1 = [{"key": {"run": r, "event": e}} for r in (1, 2) for e in range(40)]
        ev2 = [{"key": {"RunNumber": r, "evt": e, "other": "x"}} for r in (2, 1, 3) for e in range(39, -1, -1)]
        s2 = dict(DATA_SCHEME, fields={"run": "RunNumber", "event": "evt"})
        outs = []
        for scheme, events in ((DATA_SCHEME, ev1), (s2, ev2)):
            cp = subprocess.run([sys.executable, str(MODULE), "weights", "--input",
                                 self.file({"scheme": scheme, "events": events}), "--replicas", "25",
                                 "--first-replica", "1000"], capture_output=True, text=True, timeout=120, cwd=str(ROOT))
            self.assertEqual(cp.returncode, 0, cp.stderr[-800:])
            outs.append(json.loads(cp.stdout))
        self.assertEqual(outs[0]["scheme_digest"], outs[1]["scheme_digest"])
        w1 = {(e["key"]["run"], e["key"]["event"]): e["weights"] for e in outs[0]["events"]}
        w2 = {(e["key"]["RunNumber"], e["key"]["evt"]): e["weights"] for e in outs[1]["events"]}
        self.assertEqual(len(set(w1) & set(w2)), 80)
        for k in w1:
            self.assertEqual(w1[k], w2[k], k)
        self.assertEqual(len({tuple(v) for v in w1.values()}), 80)  # replicas differ between events

    def test_integer_and_text_event_numbers_give_identical_weights(self):
        """Review r1 B3: one analysis reads run and event numbers as integers (ROOT), another as text (CSV); two
        processes must give the same weights to the same events, and to no other."""
        ev1 = [{"key": {"run": r, "event": e}} for r in (7, 8) for e in range(30)]
        ev2 = [{"key": {"run": str(r), "event": str(e)}} for r in (8, 7) for e in range(29, -1, -1)]
        outs = []
        for events in (ev1, ev2):
            cp = subprocess.run([sys.executable, str(MODULE), "weights", "--input",
                                 self.file({"scheme": DATA_SCHEME, "events": events}), "--replicas", "20"],
                                capture_output=True, text=True, timeout=120, cwd=str(ROOT))
            self.assertEqual(cp.returncode, 0, cp.stderr[-800:])
            outs.append(json.loads(cp.stdout))
        w1 = {(e["key"]["run"], e["key"]["event"]): e["weights"] for e in outs[0]["events"]}
        w2 = {(int(e["key"]["run"]), int(e["key"]["event"])): e["weights"] for e in outs[1]["events"]}
        self.assertEqual(w1, w2)
        self.assertEqual(len({tuple(v) for v in w1.values()}), 60)

    @unittest.skipIf(not HAVE_NUMPY, "NumPy not installed")
    def test_integer_and_text_analyses_pair_to_the_overlap_correlation(self):
        """Review r1 B3: the cross-analysis int-versus-string case through covariance: rho = 0.5, not 0."""
        ev1 = [{"key": {"run": 3, "event": i}, "channels": {"A": 1.0, "Atot": 1.0}} for i in range(2000)]
        ev2 = [{"key": {"run": "3", "event": str(i)}, "channels": {"B": 1.0, "Btot": 1.0}}
               for i in range(1000, 3000)]
        reps = []
        for events, name in ((ev1, "A"), (ev2, "B")):
            ms = [{"name": name, "statistic": "sum", "channel": name},
                  {"name": name + "tot", "statistic": "sum", "channel": name + "tot"}]
            _, out = self.correlate(events, ms, replicas=3000, extra=["--emit-replicas"])
            rv = out["replica_values"][0]
            rv["analysis"] = f"analysis-{name}"
            reps.append(rv)
        code, out = self.run_cli(["covariance", "--input", self.file({"measurements": reps})])
        self.assertEqual(code, 0, out)
        self.assertLess(abs(out["correlation"][0][1] - 0.5), 4 * 0.75 / math.sqrt(3000), out["correlation"])

    def test_mixed_and_ambiguous_key_types_are_rejected(self):
        """Review r1 B3: run 5 and "5" are one event (a duplicate); a role holding integers and non-numeric strings,
        and integer-like strings that are not canonical, are rejected."""
        base = [{"key": {"run": 5, "event": i}} for i in range(4)]
        for events, needle in (
                (base + [{"key": {"run": "5", "event": "0"}}], "event-keys-unique"),
                (base + [{"key": {"run": "five", "event": 9}}], "hold integers for some events"),
                (base + [{"key": {"run": 5, "event": "007"}}], "ambiguous"),
                (base + [{"key": {"run": 5, "event": "+9"}}], "ambiguous"),
                (base + [{"key": {"run": 5, "event": "-0"}}], "ambiguous"),
                (base + [{"key": {"run": 5, "event": "a\nb"}}], "acceptable value")):
            code, out = self.run_cli(["weights", "--input", self.file({"scheme": DATA_SCHEME, "events": events}),
                                      "--replicas", "3"])
            self.assertEqual((code, out["status"]), (2, "rejected"), events[-1])
            self.assertIn(needle, out["error"])

    @unittest.skipIf(not HAVE_NUMPY, "NumPy not installed")
    def test_replicas_of_two_analyses_pair_to_the_overlap_correlation(self):
        """Analysis 1 selects events 0..1999 (measurement A), analysis 2 events 1000..2999 (measurement B), each with
        its own event list; covariance pairs their replicas: rho = 1000 / 2000 within 4 (1 - rho^2) / sqrt(R)."""
        ev1 = [{"key": {"run": 1, "event": i}, "channels": {"A": 1.0, "Atot": 1.0}} for i in range(2000)]
        ev2 = [{"key": {"run": 1, "event": i}, "channels": {"B": 1.0, "Btot": 1.0}} for i in range(2999, 999, -1)]
        reps = []
        for events, name in ((ev1, "A"), (ev2, "B")):
            ms = [{"name": name, "statistic": "sum", "channel": name},
                  {"name": name + "tot", "statistic": "sum", "channel": name + "tot"}]
            code, out = self.correlate(events, ms, replicas=3000, extra=["--emit-replicas"])
            self.assertEqual(code, 1)  # A and Atot are the same measurement: not positive definite (refused)
            self.assertEqual(self.item(out, "covariance-positive-definite")["result"], "fail")
            rv = out["replica_values"][0]
            rv["analysis"] = f"analysis-{name}"
            reps.append(rv)
        code, out = self.run_cli(["covariance", "--input", self.file({"measurements": reps,
                                                                       "chain": "deterministic selection; sums"})])
        self.assertEqual(code, 0, out)
        rho = out["correlation"][0][1]
        self.assertLess(abs(rho - 0.5), 4 * 0.75 / math.sqrt(3000), rho)
        self.assertEqual(self.item(out, "same-weight-scheme")["result"], "pass")
        self.assertEqual(self.item(out, "weights-through-chain")["action"], "warned")

    @unittest.skipIf(not HAVE_NUMPY, "NumPy not installed")
    def test_emitted_replicas_round_trip(self):
        code, a = self.correlate(overlap(500, 500, 500), replicas=1500, extra=["--emit-replicas"])
        self.assertEqual(code, 0, a)
        reps = [dict(r, analysis="one") for r in a["replica_values"]]
        code, b = self.run_cli(["covariance", "--input", self.file({"measurements": reps})])
        self.assertEqual(code, 0, b)
        for x, y in zip(sum(a["covariance"], []), sum(b["covariance"], [])):
            self.assertAlmostEqual(x, y, delta=1e-9 * abs(x))


@unittest.skipIf(not HAVE_NUMPY, "NumPy not installed")
class Conditions(Base):
    def test_a_good_run_passes_every_condition(self):
        code, out = self.correlate(overlap(1000, 1000, 1000), replicas=2000)
        self.assertEqual(code, 0, out)
        self.assertEqual(out["status"], "ok")
        names = [i["name"] for i in out["assumption_ledger"]]
        self.assertEqual(names, ["event-keys-declared", "event-keys-unique", "bootstrap-counts-sufficient",
                                 "replicas-defined", "covariance-positive-definite", "replicas-converged"])
        self.assertTrue(all(i["result"] == "pass" for i in out["assumption_ledger"]))
        self.assertEqual(out["exact_bootstrap_covariance"], [[2000.0, 1000.0], [1000.0, 2000.0]])
        self.assertEqual(out["scheme_digest"], pb.scheme_digest(pb.normalize_scheme(DATA_SCHEME)))

    def test_missing_event_keys_are_rejected(self):
        events = overlap(10, 10, 10)
        del events[3]["key"]["event"]
        code, out = self.correlate(events)
        self.assertEqual((code, out["status"]), (2, "rejected"))
        self.assertIn("event-keys-declared", out["error"])
        code, out = self.correlate(overlap(10, 10, 10), scheme=dict(DATA_SCHEME, fields={"run": "run"}))
        self.assertEqual(code, 2)
        self.assertIn("lacks the key roles ['event']", out["error"])
        sim = {"scope": "cross-analysis", "kind": "simulation", "fields": {"event": "event"}}
        code, out = self.correlate(overlap(10, 10, 10), scheme=sim)
        self.assertEqual(code, 2)
        self.assertIn("['sample']", out["error"])

    def test_duplicate_keys_are_rejected(self):
        events = overlap(10, 10, 10)
        events[5]["key"] = dict(events[4]["key"])
        code, out = self.correlate(events)
        self.assertEqual(code, 2)
        self.assertIn("event-keys-unique", out["error"])

    def test_few_events_warn(self):
        code, out = self.correlate(overlap(3, 4, 3), replicas=2000)
        self.assertEqual(code, 0, out)
        it = self.item(out, "bootstrap-counts-sufficient")
        self.assertEqual((it["result"], it["action"]), ("fail", "warned"))
        self.assertTrue(any(w.startswith("bootstrap-counts-sufficient") for w in out["warnings"]))

    def test_threshold_override_is_recorded(self):
        app = self.file({"overrides": [{"condition": "bootstrap-counts-sufficient", "value": 5,
                                        "justification": "model-based covariance compared separately"}]})
        code, out = self.correlate(overlap(3, 4, 3), replicas=2000, extra=["--applicability", app])
        self.assertEqual(code, 0)
        it = self.item(out, "bootstrap-counts-sufficient")
        self.assertEqual((it["result"], it["override"]["value"], it["override"]["default"]), ("pass", 5, 10))

    def test_undefined_ratio_fails(self):
        events = overlap(2, 2, 2)
        events[0]["channels"]["Apass"] = 1.0
        events[5]["channels"]["Bpass"] = 1.0
        ms = [{"name": "eA", "statistic": "ratio", "numerator": "Apass", "denominator": "A"},
              {"name": "eB", "statistic": "ratio", "numerator": "Bpass", "denominator": "B"}]
        code, out = self.correlate(events, ms, replicas=500)
        self.assertEqual((code, out["status"]), (1, "failed"))
        self.assertEqual(self.item(out, "replicas-defined")["result"], "fail")
        self.assertIsNone(out["covariance"])

    def test_duplicate_measurement_is_refused(self):
        ms = SUMS + [{"name": "A again", "statistic": "sum", "channel": "A"}]
        code, out = self.correlate(overlap(500, 500, 500), ms, replicas=2000)
        self.assertEqual((code, out["status"]), (1, "refused"))
        it = self.item(out, "covariance-positive-definite")
        self.assertEqual(it["result"], "fail")
        self.assertGreater(it["evidence"]["max_abs_correlation"], 1 - 1e-12)

    def test_too_few_replicas_are_incomplete(self):
        code, out = self.correlate(overlap(500, 500, 500), replicas=400)
        self.assertEqual((code, out["status"]), (3, "incomplete"))
        it = self.item(out, "replicas-converged")
        self.assertEqual((it["result"], it["action"]), ("fail", "none"))
        self.assertIn("calibration-not-done", out["incomplete_reasons"])
        rho = out["correlation"][0][1]
        self.assertEqual(out["replicas_needed"], math.ceil(((1 - rho ** 2) / 0.03) ** 2))
        self.assertGreater(out["replicas_needed"], 400)

    def test_weighted_mean_needs_the_value(self):
        events = overlap(5, 5, 5)
        ms = [{"name": "m", "statistic": "mean", "channel": "A", "value": "x"}, SUMS[1]]
        for e in events[:4]:
            e["values"] = {"x": 1.0}
        code, out = self.correlate(events, ms)
        self.assertEqual(code, 2)
        self.assertIn("has no value 'x'", out["error"])

    def test_single_analysis_scheme(self):
        events = [{"channels": e["channels"]} for e in overlap(800, 800, 800)]
        code, out = self.correlate(events, scheme={"scope": "single-analysis", "seed": 7}, replicas=2000,
                                   extra=["--emit-replicas"])
        self.assertEqual(code, 0, out)
        reps = out["replica_values"]
        reps[0]["analysis"], reps[1]["analysis"] = "one", "two"
        code, cov = self.run_cli(["covariance", "--input", self.file({"measurements": reps})])
        self.assertEqual(code, 2)
        self.assertIn("scheme-scope", cov["error"])
        reps[1]["analysis"] = "one"
        code, cov = self.run_cli(["covariance", "--input", self.file({"measurements": reps})])
        self.assertEqual(code, 0, cov)

    def test_mixed_schemes_or_ranges_are_rejected(self):
        _, a = self.correlate(overlap(400, 400, 400), replicas=1200, extra=["--emit-replicas"])
        _, b = self.correlate(overlap(400, 400, 400), scheme=dict(DATA_SCHEME, namespace="other"), replicas=1200,
                              extra=["--emit-replicas"])
        code, out = self.run_cli(["covariance", "--input", self.file({"measurements": [a["replica_values"][0],
                                                                                         b["replica_values"][1]]})])
        self.assertEqual(code, 2)
        self.assertIn("same-weight-scheme", out["error"])
        shifted = dict(a["replica_values"][1], first_replica=5)
        code, out = self.run_cli(["covariance", "--input", self.file({"measurements": [a["replica_values"][0],
                                                                                         shifted]})])
        self.assertEqual(code, 2)

    def test_declared_chain_is_recorded(self):
        _, a = self.correlate(overlap(400, 400, 400), replicas=1200, extra=["--emit-replicas"])
        app = self.file({"declarations": [{"name": "weights-through-chain",
                                           "justification": "both fits and the sideband background reran per replica"}]})
        code, out = self.run_cli(["covariance", "--input", self.file({"measurements": a["replica_values"]}),
                                  "--applicability", app])
        self.assertEqual(code, 0, out)
        it = self.item(out, "weights-through-chain")
        self.assertEqual((it["result"], it["action"]), ("not-checked", "declared"))
        self.assertNotIn("warnings", out)

    def test_counts_not_given_are_not_checked(self):
        _, a = self.correlate(overlap(400, 400, 400), replicas=1200, extra=["--emit-replicas"])
        reps = [{k: v for k, v in r.items() if k not in ("events", "effective_events")} for r in a["replica_values"]]
        code, out = self.run_cli(["covariance", "--input", self.file({"measurements": reps})])
        self.assertEqual(code, 0, out)
        self.assertEqual(self.item(out, "bootstrap-counts-sufficient")["result"], "not-checked")

    def test_counts_are_checked_on_the_measurements_that_give_them(self):
        """Review r1 B2: one measurement gives 4 events, the other none: the check runs on the first and warns."""
        _, a = self.correlate(overlap(400, 400, 400), replicas=1200, extra=["--emit-replicas"])
        reps = [{k: v for k, v in r.items() if k not in ("events", "effective_events")} for r in a["replica_values"]]
        reps[0]["events"] = 4
        code, out = self.run_cli(["covariance", "--input", self.file({"measurements": reps})])
        self.assertEqual(code, 0, out)
        it = self.item(out, "bootstrap-counts-sufficient")
        self.assertEqual((it["result"], it["action"]), ("fail", "warned"))
        self.assertEqual(it["evidence"]["value"]["effective_events"], {reps[0]["name"]: 4})
        self.assertEqual(it["evidence"]["value"]["measurements_without_counts"], [reps[1]["name"]])

    def test_huge_contributions_do_not_overflow(self):
        """Review r1 N1: contributions of 1e200 (squares overflow a float) give a defined rejection (exit 2, JSON), not a
        traceback; the effective event count itself is computed without overflow."""
        events = overlap(30, 30, 30)
        for e in events:
            e["channels"] = {c: 1e200 for c in e["channels"]}
        code, out = self.correlate(events, replicas=500)
        self.assertEqual((code, out["status"]), (2, "rejected"))
        self.assertIn("overflows", out["error"])
        self.assertAlmostEqual(pb.effective_events([1e200] * 60), 60.0, places=9)

    def test_overflowing_sums_and_infinite_replicas_are_rejected_as_such(self):
        """Review r2 R2-4: contributions of 1e307 overflow the nominal sums (not a zero denominator); a replica value
        written 1e400 parses to infinity and is rejected as not finite (exit 2), not counted as undefined."""
        events = overlap(30, 30, 30)
        for e in events:
            e["channels"] = {c: 1e307 for c in e["channels"]}
        code, out = self.correlate(events, replicas=500)
        self.assertEqual((code, out["status"]), (2, "rejected"))
        self.assertIn("overflows", out["error"])
        self.assertNotIn("zero denominator", out["error"])
        _, a = self.correlate(overlap(400, 400, 400), replicas=1200, extra=["--emit-replicas"])
        a["replica_values"][0]["replicas"][3] = 123456.789012345
        text = json.dumps({"measurements": a["replica_values"]})
        first = "123456.789012345"
        self.assertEqual(text.count(first), 1)
        self.n += 1
        p = Path(self.workdir.name) / f"in{self.n}.json"
        p.write_text(text.replace(first, "1e400"))
        code, out = self.run_cli(["covariance", "--input", str(p)])
        self.assertEqual((code, out["status"]), (2, "rejected"))
        self.assertIn("not finite", out["error"])

    def test_very_long_decimal_key_is_rejected_cleanly(self):
        """Review r2 R2-1: a canonical decimal string beyond 4300 digits gives exit 2 with JSON, not a traceback."""
        events = [{"key": {"run": 1, "event": i}} for i in range(3)] + [{"key": {"run": 1, "event": "1" + "0" * 5000}}]
        cp = subprocess.run([sys.executable, str(MODULE), "weights", "--input",
                             self.file({"scheme": DATA_SCHEME, "events": events}), "--replicas", "3"],
                            capture_output=True, text=True, timeout=120, cwd=str(ROOT))
        self.assertEqual(cp.returncode, 2, cp.stderr[-500:])
        out = json.loads(cp.stdout)
        self.assertEqual(out["status"], "rejected")
        self.assertIn("event-keys-declared", out["error"])
        self.assertNotIn("Traceback", cp.stderr)

    def test_undefined_replica_fails_and_infinity_is_rejected(self):
        _, a = self.correlate(overlap(400, 400, 400), replicas=1200, extra=["--emit-replicas"])
        reps = a["replica_values"]
        reps[0]["replicas"][3] = None  # the analysis's chain failed in replica 3: never dropped
        code, out = self.run_cli(["covariance", "--input", self.file({"measurements": reps})])
        self.assertEqual((code, out["status"]), (1, "failed"))
        self.assertEqual(self.item(out, "replicas-defined")["evidence"]["undefined_replicas"], 1)
        reps[0]["replicas"][3] = 1e400  # json writes Infinity: rejected as not a finite number
        code, out = self.run_cli(["covariance", "--input", self.file({"measurements": reps})])
        self.assertEqual(code, 2)


class Rejections(Base):
    def test_malformed_inputs_exit_2_with_json(self):
        cases = [("weights", []), ("weights", {}), ("weights", {"scheme": DATA_SCHEME, "events": []}),
                 ("weights", {"scheme": DATA_SCHEME, "events": [{"key": {"run": 1, "event": 1}}], "x": 1}),
                 ("correlate", {"scheme": DATA_SCHEME, "events": overlap(2, 2, 2), "measurements": SUMS[:1]}),
                 ("correlate", {"scheme": DATA_SCHEME, "events": overlap(2, 2, 2),
                                "measurements": [SUMS[0], {"name": "B", "statistic": "median", "channel": "B"}]}),
                 ("correlate", {"scheme": DATA_SCHEME, "events": overlap(2, 2, 2),
                                "measurements": [SUMS[0], {"name": "B", "statistic": "sum", "channel": "C"}]}),
                 ("covariance", {"measurements": [{"name": "a"}]})]
        for op, doc in cases:
            with self.subTest(op=op, doc=str(doc)[:80]):
                code, out = self.run_cli([op, "--input", self.file(doc)])
                self.assertEqual((code, out["status"]), (2, "rejected"))

    def test_replica_ranges(self):
        f = self.file({"scheme": DATA_SCHEME, "events": [{"key": {"run": 1, "event": 1}}]})
        for argv in (["--replicas", "1"], ["--replicas", "100001"], ["--first-replica", "-1"]):
            with self.subTest(argv=argv):
                code, out = self.run_cli(["weights", "--input", f] + argv)
                self.assertEqual(code, 2)
        code, out = self.run_cli(["weights", "--input", self.file(
            {"scheme": DATA_SCHEME, "events": [{"key": {"run": 1, "event": i}} for i in range(2000)]}), "--replicas", "600"])
        self.assertEqual(code, 2)
        self.assertIn("at most", out["error"])

    def test_weights_need_no_numpy(self):
        hide = ("import runpy, sys; sys.modules['numpy'] = None; sys.argv = sys.argv[1:]; "
                "runpy.run_path(sys.argv[0], run_name='__main__')")
        f = self.file({"scheme": DATA_SCHEME, "events": [{"key": {"run": 1, "event": 42}}]})
        cp = subprocess.run([sys.executable, "-c", hide, str(MODULE), "weights", "--input", f, "--replicas", "12"],
                            capture_output=True, text=True, timeout=120, cwd=str(ROOT))
        self.assertEqual(cp.returncode, 0, cp.stderr[-600:])
        self.assertEqual(json.loads(cp.stdout)["events"][0]["weights"], [1, 0, 1, 0, 0, 0, 1, 1, 1, 1, 0, 0])
        f = self.file({"scheme": DATA_SCHEME, "events": overlap(2, 2, 2), "measurements": SUMS})
        cp = subprocess.run([sys.executable, "-c", hide, str(MODULE), "correlate", "--input", f],
                            capture_output=True, text=True, timeout=120, cwd=str(ROOT))
        self.assertEqual(cp.returncode, 3, cp.stderr[-600:])
        self.assertEqual(json.loads(cp.stdout)["status"], "missing-dependency")


class ContractAndTable(unittest.TestCase):
    def test_every_operation_is_declared(self):
        contract = json.loads((ROOT / "contracts" / "tool_contracts" / "poisson_bootstrap.json").read_text())
        ops = {o["operation_id"]: o for o in contract["operations"]}
        self.assertEqual(set(ops), set(pb.RUNNERS))
        table = ap.table()["entries"][pb.ENTRY]
        for name, o in ops.items():
            self.assertEqual(o["applicability"], table[name])
            self.assertTrue(o["applicability"]["conditions"])

    def test_the_contract_passes_with_the_help_check(self):
        from contracts.tool_contract import check
        doc = json.loads((ROOT / "contracts" / "tool_contracts" / "poisson_bootstrap.json").read_text())
        res = check(doc)
        self.assertEqual(res["status"], "pass", res["findings"])


@unittest.skipIf(not HAVE_NUMPY, "NumPy not installed")
class LedgerPropagation(Base):
    def artifact(self, cli):
        spec = importlib.util.spec_from_file_location("ra_unc2", ROOT / "skills" / "hep-statistics" / "scripts" /
                                                      "result_artifact.py")
        ra = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ra)
        a = SimpleNamespace(paradigm="likelihood-only", construction="other", test_statistic="none",
                            coverage_check="not-checked", coverage_method="not studied", coverage_value=None,
                            coverage_n_toys=None, label=["synthetic"], backend=None, poi=["covariance"], model=None,
                            prior=None, sampler=None, assume_status=None, artifact_id="unc2-ledger",
                            objective="UNC-2 ledger propagation", created="2026-12-10")
        return ra.build(cli, a, None)

    def test_a_warned_ledger_reaches_the_artifact_and_the_gate(self):
        code, cli = self.correlate(overlap(3, 4, 3), replicas=2000)
        self.assertEqual(code, 0)
        art = self.artifact(cli)
        self.assertEqual(json.dumps(art["extension"]["assumption_ledger"], sort_keys=True),
                         json.dumps(cli["assumption_ledger"], sort_keys=True))
        from contracts.validate import publication_gate, validate_artifact
        self.assertTrue(validate_artifact(art).ok, validate_artifact(art).as_dict())
        names = [i["name"] for i in publication_gate(art)["ledger_summary"]]
        self.assertIn("bootstrap-counts-sufficient", names)


if __name__ == "__main__":
    unittest.main()
