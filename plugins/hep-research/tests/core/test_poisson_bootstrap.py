"""hep-statistics UNC-2: the event-keyed Poisson bootstrap of core/stats/poisson_bootstrap.py (importable API).

Oracles (spec Part B section 7.1 part 1, tolerances fixed here before the first run):
- the weight scheme: SplitMix64 against its published reference outputs for seed 0, the Poisson(1) thresholds
  recomputed in 80-digit decimal arithmetic, the NumPy weights equal to the standard-library reference element by
  element, golden weights of one fixed key (a changed hash, encoding or threshold fails here), and the frequencies of
  the weights against Poisson(1) (chi2 with 4 degrees of freedom below 30, p about 2e-5; deterministic keys);
- the correlation of measurements with known overlap: for sums, the exact bootstrap covariance sum_e a_e b_e equals
  the hand-computed value exactly, and the replica estimate agrees with it within 4 standard errors
  ((1 - rho^2)/sqrt(R) for the correlation, sqrt(2/R) relative for a variance): nested samples rho = sqrt(n_B/n_A),
  partial overlap n_AB/sqrt(n_A n_B), disjoint 0, signed weights sum ab/sqrt(sum a^2 sum b^2); for means and ratios
  the linearized (influence-function) correlation computed by hand, within 4 standard errors plus 0.01 for the
  linearization;
- a negative benchmark: resampling bin contents (each measurement's count independently) instead of events gives a
  correlation near 0 for overlapping measurements, far from the event-level answer (the spec's warning);
- metamorphic tests (section 7.3): event order, measurement order and a common scale of the contributions.
All inputs SYNTHETIC.
"""
import math
import random
import sys
import unittest
from decimal import Decimal, getcontext
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from core.stats import poisson_bootstrap as pb  # noqa: E402

try:
    import numpy as np
except ImportError:  # the NumPy parts skip
    np = None

DATA_SCHEME = {"scope": "cross-analysis", "kind": "data", "fields": {"run": "run", "event": "event"},
        "stream_policy": "physical-event"}


def scheme(**changes):
    return pb.normalize_scheme(dict(DATA_SCHEME, **changes))


def keyed_hashes(s, n, run=1):
    return [pb.event_hash(s, [run, i]) for i in range(n)]


def needs_numpy(case):
    return unittest.skipIf(np is None, "NumPy not installed")(case)


class WeightScheme(unittest.TestCase):
    def test_splitmix64_reference_outputs(self):
        # the first three outputs of SplitMix64 seeded with 0 (Steele, Lea and Flood 2014; java.util.SplittableRandom)
        self.assertEqual([pb._splitmix(0, r) for r in range(3)],
                         [0xE220A8397B1DCDAF, 0x6E789E6AA1B965F4, 0x06C45D188009454F])

    def test_thresholds_are_the_poisson1_cdf(self):
        getcontext().prec = 80
        e1, f, c, want = Decimal(-1).exp(), Decimal(1), Decimal(0), []
        for k in range(17):
            f = f * k if k else f
            c += e1 / f
            want.append(int((c * 2 ** 53).to_integral_value(rounding="ROUND_FLOOR")))
        self.assertEqual(list(pb.POISSON1_THRESHOLDS), want)
        self.assertLess(2 ** 53 - pb.POISSON1_THRESHOLDS[-1], 16)  # mass above weight 17 below 1e-15

    def test_golden_weights_of_one_key(self):
        s = scheme()
        self.assertEqual(pb.key_bytes(s, [1, 42]), b'["hep-research-poisson-bootstrap","cross-analysis",1,42]')
        h = pb.event_hash(s, [1, 42])
        self.assertEqual(h, 0x58786386C1DBF7D2)
        self.assertEqual([pb.poisson_weight(h, r) for r in range(12)], [1, 0, 1, 0, 0, 0, 1, 1, 1, 1, 0, 0])

    def test_digest_ignores_field_names_but_not_the_namespace(self):
        a = scheme()
        b = scheme(fields={"run": "RunNumber", "event": "evt"})
        self.assertEqual(pb.scheme_digest(a), pb.scheme_digest(b))
        self.assertEqual(pb.event_hash(a, [7, 9]), pb.event_hash(b, [7, 9]))
        c = scheme(namespace="another-campaign")
        self.assertNotEqual(pb.scheme_digest(a), pb.scheme_digest(c))
        self.assertNotEqual(pb.event_hash(a, [7, 9]), pb.event_hash(c, [7, 9]))
        d = scheme(fields={"run": "run", "block": "lb", "event": "event"})
        self.assertNotEqual(pb.scheme_digest(a), pb.scheme_digest(d))

    def test_single_analysis_seed_changes_the_weights(self):
        s1 = pb.normalize_scheme({"scope": "single-analysis", "seed": 1})
        s2 = pb.normalize_scheme({"scope": "single-analysis", "seed": 2})
        w1 = [pb.poisson_weight(pb.event_hash(s1, [i]), 0) for i in range(200)]
        w2 = [pb.poisson_weight(pb.event_hash(s2, [i]), 0) for i in range(200)]
        self.assertNotEqual(w1, w2)
        self.assertEqual(pb.key_values(s1, {"key": {}}, 17), [17])

    def test_malformed_schemes_are_rejected(self):
        bad = [None, {}, {"scope": "global"}, dict(DATA_SCHEME, kind="mc"), dict(DATA_SCHEME, stream_policy=None),
               dict(DATA_SCHEME, stream_policy="per-stream"), dict(DATA_SCHEME, fields={"run": "run", "event": "e", "lumi": "l"}),
               dict(DATA_SCHEME, seed=1), dict(DATA_SCHEME, hash="md5"), {"scope": "single-analysis"},
               {"scope": "single-analysis", "seed": True}, {"scope": "single-analysis", "seed": 1, "kind": "data"},
               {"scope": "cross-analysis", "kind": "simulation", "fields": {"sample": "s", "event": "e"},
                "stream_policy": "physical-event"}]
        for decl in bad:
            with self.subTest(decl=decl):
                with self.assertRaises(pb.BootstrapError):
                    pb.normalize_scheme(decl)

    def test_required_roles(self):
        self.assertEqual(pb.keys_missing_roles(scheme(fields={"run": "run"})), ["event"])
        sim = pb.normalize_scheme({"scope": "cross-analysis", "kind": "simulation", "fields": {"event": "e"}})
        self.assertEqual(pb.keys_missing_roles(sim), ["sample"])
        self.assertEqual(pb.key_values(scheme(), {"key": {"run": 1, "event": 2.0}}, 0), None)  # float key
        self.assertEqual(pb.key_values(scheme(), {"key": {"run": 1, "event": True}}, 0), None)

    def test_key_values_are_canonical(self):
        """Review r1 B3: the JSON type of a key value does not change the weights; ambiguous strings are refused."""
        c = pb.canonical_key_value
        for v, want in ((17, 17), ("17", 17), ("-3", -3), ("0", 0), ("run-A", "run-A"), ("ü", "ü"),
                        ("007", None), ("+5", None), ("-0", None), (" 5", None), ("5 ", None), ("", None),
                        ("a\tb", None), ("\x7f", None), ("\ud800", None), (True, None), (1.0, None), (None, None)):
            self.assertEqual(c(v), want, repr(v))
        s = scheme()
        self.assertEqual(pb.key_values(s, {"key": {"run": "1", "event": "42"}}, 0), [1, 42])
        self.assertEqual(pb.event_hash(s, pb.key_values(s, {"key": {"run": "1", "event": "42"}}, 0)),
                         0x58786386C1DBF7D2)  # the golden key, read as text
        self.assertEqual(pb.mixed_type_roles(s, [[1, 2], ["x", 3]]), ["run"])
        self.assertEqual(pb.mixed_type_roles(s, [[1, 2], [4, 3]]), [])
        with self.assertRaises(pb.BootstrapError):
            scheme(namespace="12")
        with self.assertRaises(pb.BootstrapError):
            scheme(namespace="a\nb")

    def test_hash_functions_canonicalize_themselves(self):
        """Review r2 R2-3: event_hash and key_bytes apply the canonical form, so callers hashing keys directly (MOD-1,
        SEL-5) cannot reintroduce the type defect; integer keys keep their bytes (the golden key and the study)."""
        s = scheme()
        self.assertEqual(pb.event_hash(s, ["1", 5]), pb.event_hash(s, [1, 5]))
        self.assertEqual(pb.key_bytes(s, ["1", "42"]), b'["hep-research-poisson-bootstrap","cross-analysis",1,42]')
        self.assertEqual(pb.event_hash(s, [1, 42]), 0x58786386C1DBF7D2)
        for bad in ("007", "+5", " 5", "", "a\tb", 2.0, True, None, "1" + "0" * 5000):
            with self.assertRaises(pb.BootstrapError, msg=repr(bad)[:20]):
                pb.event_hash(s, [1, bad])
        self.assertIsNone(pb.canonical_key_value("1" + "0" * 4300))
        self.assertEqual(pb.canonical_key_value("1" + "0" * 4299), 10 ** 4299)
        self.assertIsNone(pb.canonical_key_value(10 ** 4300))
        self.assertEqual(pb.canonical_key_value("\u0661\u0662"), "\u0661\u0662")  # Arabic-Indic digits: text
        self.assertEqual(pb.canonical_key_value("\ufeff5"), "\ufeff5")  # U+FEFF is not whitespace: text
        self.assertIsNone(pb.canonical_key_value("\u00a05"))  # U+00A0 is whitespace: ambiguous
        self.assertNotEqual(pb.event_hash(s, [1, "\u00e9"]), pb.event_hash(s, [1, "e\u0301"]))  # no normalization

    @needs_numpy
    def test_numpy_weights_equal_the_reference(self):
        rng = random.Random(11)
        hashes = [0, 1, 2 ** 64 - 1, 2 ** 63] + [rng.getrandbits(64) for _ in range(196)]
        w = pb.event_weights(hashes, 1000, 50)
        ref = [[pb.poisson_weight(h, 1000 + r) for r in range(50)] for h in hashes]
        self.assertEqual(w.tolist(), ref)

    @needs_numpy
    def test_weight_frequencies_are_poisson1(self):
        w = pb.event_weights(keyed_hashes(scheme(), 20000), 0, 5).ravel()
        n = w.size
        p = [math.exp(-1) / math.factorial(k) for k in range(4)]
        p.append(1 - sum(p))
        obs = [int(np.sum(w == k)) for k in range(4)] + [int(np.sum(w >= 4))]
        chi2 = sum((o - n * q) ** 2 / (n * q) for o, q in zip(obs, p))
        self.assertLess(chi2, 30.0, obs)
        self.assertAlmostEqual(float(w.mean()), 1.0, delta=4 * math.sqrt(1 / n))
        self.assertAlmostEqual(float(w.var()), 1.0, delta=4 * math.sqrt(2 / n) + 4 / math.sqrt(n))

    @needs_numpy
    def test_replicas_and_events_are_uncorrelated(self):
        w = pb.event_weights(keyed_hashes(scheme(), 20000), 0, 4).astype(float)
        c = np.corrcoef(w, rowvar=False)
        off = c[~np.eye(4, dtype=bool)]
        self.assertLess(float(np.max(np.abs(off))), 4 / math.sqrt(20000))
        # neighbouring event numbers (keys differing in the last digit) are not correlated either
        self.assertLess(abs(float(np.corrcoef(w[:-1, 0], w[1:, 0])[0, 1])), 4 / math.sqrt(20000))


def overlap_events(n_a_only, n_ab, n_b_only, a=lambda i: 1.0, b=lambda i: 1.0, value=None):
    """Events with keys (run 1, event i): A-only, shared, B-only; channels A and B with contributions a(i), b(i)."""
    events, i = [], 0
    for part, chans in ((n_a_only, "A"), (n_ab, "AB"), (n_b_only, "B")):
        for _ in range(part):
            ch = {}
            if "A" in chans:
                ch["A"] = a(i)
            if "B" in chans:
                ch["B"] = b(i)
            e = {"key": {"run": 1, "event": i}, "channels": ch}
            if value is not None:
                e["values"] = {"x": value(i)}
            events.append(e)
            i += 1
    return events


def bootstrap(events, measurements, replicas=4000, s=None):
    s = s or scheme()
    hashes = [pb.event_hash(s, pb.key_values(s, e, i)) for i, e in enumerate(events)]
    cols = pb.accumulator_columns(measurements)
    a = pb.column_matrix(events, cols, measurements)
    vals = pb.replica_statistics(pb.bootstrap_sums(hashes, a, 0, replicas), cols, measurements)
    cov = pb.replica_covariance(vals)
    return cov, pb.correlation_matrix(cov), a, cols


SUMS = [{"name": "A", "statistic": "sum", "channel": "A"}, {"name": "B", "statistic": "sum", "channel": "B"}]


@unittest.skipIf(np is None, "NumPy not installed")
class KnownOverlap(unittest.TestCase):
    R = 4000

    def check_sums(self, events, rho_true, var_a, var_b, cov_ab):
        cov, rho, a, cols = bootstrap(events, SUMS, self.R)
        gram = a.T @ a  # the exact bootstrap covariance of the two sums
        self.assertEqual([float(gram[0, 0]), float(gram[1, 1]), float(gram[0, 1])], [var_a, var_b, cov_ab])
        se = (1 - rho_true ** 2) / math.sqrt(self.R)
        self.assertLess(abs(float(rho[0, 1]) - rho_true), 4 * se + 1e-12, (float(rho[0, 1]), rho_true))
        for k, v in ((0, var_a), (1, var_b)):
            self.assertLess(abs(float(cov[k, k]) / v - 1), 4 * math.sqrt(2 / self.R))

    def test_nested_samples(self):
        # B (500 events) inside A (2000): rho = sqrt(n_B / n_A) = 0.5
        self.check_sums(overlap_events(1500, 500, 0), math.sqrt(500 / 2000), 2000.0, 500.0, 500.0)

    def test_partial_overlap(self):
        # n_A = n_B = 2000 sharing 1000: rho = 1000 / 2000
        self.check_sums(overlap_events(1000, 1000, 1000), 0.5, 2000.0, 2000.0, 1000.0)

    def test_small_overlap(self):
        self.check_sums(overlap_events(1800, 200, 1800), 0.1, 2000.0, 2000.0, 200.0)

    def test_disjoint_samples(self):
        self.check_sums(overlap_events(1000, 0, 1000), 0.0, 1000.0, 1000.0, 0.0)

    def test_signed_weights(self):
        fa, fb = (lambda i: 1.0 + i % 3), (lambda i: float(i % 5) - 1.0)
        events = overlap_events(700, 1500, 800, fa, fb)
        sa = math.fsum(e["channels"].get("A", 0.0) ** 2 for e in events)
        sb = math.fsum(e["channels"].get("B", 0.0) ** 2 for e in events)
        sab = math.fsum(e["channels"].get("A", 0.0) * e["channels"].get("B", 0.0) for e in events)
        self.check_sums(events, sab / math.sqrt(sa * sb), sa, sb, sab)

    def linearized(self, events, infl_a, infl_b):
        ca = [infl_a(e) for e in events]
        cb = [infl_b(e) for e in events]
        return math.fsum(x * y for x, y in zip(ca, cb)) / math.sqrt(math.fsum(x * x for x in ca) *
                                                                    math.fsum(y * y for y in cb))

    def test_means_of_overlapping_samples(self):
        rng = random.Random(3)
        xs = [rng.expovariate(1.0) for _ in range(3000)]
        events = overlap_events(1000, 1000, 1000, value=lambda i: xs[i])
        ms = [{"name": "mA", "statistic": "mean", "channel": "A", "value": "x"},
              {"name": "mB", "statistic": "mean", "channel": "B", "value": "x"}]
        _, rho, _, _ = bootstrap(events, ms, self.R)

        def infl(ch):
            members = [e for e in events if ch in e["channels"]]
            mean = math.fsum(e["values"]["x"] for e in members) / len(members)
            return lambda e: (e["values"]["x"] - mean) / len(members) if ch in e["channels"] else 0.0
        want = self.linearized(events, infl("A"), infl("B"))
        self.assertLess(abs(float(rho[0, 1]) - want), 4 * (1 - want ** 2) / math.sqrt(self.R) + 0.01, (rho, want))

    def test_ratios_of_overlapping_samples(self):
        rng = random.Random(4)
        passed = [rng.random() < 0.6 for _ in range(3000)]
        events = overlap_events(1000, 1000, 1000)
        for e, p in zip(events, passed):
            for ch in list(e["channels"]):
                if p:
                    e["channels"][ch + "pass"] = 1.0
        ms = [{"name": "eA", "statistic": "ratio", "numerator": "Apass", "denominator": "A"},
              {"name": "eB", "statistic": "ratio", "numerator": "Bpass", "denominator": "B"}]
        _, rho, _, _ = bootstrap(events, ms, self.R)

        def infl(ch):
            den = sum(1 for e in events if ch in e["channels"])
            eff = sum(1 for e in events if ch + "pass" in e["channels"]) / den
            return lambda e: (e["channels"].get(ch + "pass", 0.0) - eff * e["channels"].get(ch, 0.0)) / den
        want = self.linearized(events, infl("A"), infl("B"))
        self.assertLess(abs(float(rho[0, 1]) - want), 4 * (1 - want ** 2) / math.sqrt(self.R) + 0.01, (rho, want))

    def test_bin_content_resampling_misses_the_overlap(self):
        """Negative benchmark: resampling each measurement's count independently (bin contents, not events) gives a
        correlation near 0 for two measurements that share half their events; the event-level answer is 0.5."""
        events = overlap_events(1000, 1000, 1000)
        _, rho, _, _ = bootstrap(events, SUMS, self.R)
        gen = np.random.default_rng(12)
        wrong = np.corrcoef(gen.poisson(2000, self.R), gen.poisson(2000, self.R))[0, 1]
        se = 1 / math.sqrt(self.R)
        self.assertLess(abs(float(wrong)), 4 * se)
        self.assertGreater(float(rho[0, 1]) - float(wrong), 0.5 - 8 * se)

    def test_replicas_partition_and_merge(self):
        """Replica ranges [0, 1000) and [1000, 2000) computed apart are the replicas of one run [0, 2000)."""
        events = overlap_events(300, 300, 300)
        s = scheme()
        hashes = [pb.event_hash(s, pb.key_values(s, e, i)) for i, e in enumerate(events)]
        cols = pb.accumulator_columns(SUMS)
        a = pb.column_matrix(events, cols, SUMS)
        whole = pb.bootstrap_sums(hashes, a, 0, 2000)
        parts = np.vstack([pb.bootstrap_sums(hashes, a, 0, 1000), pb.bootstrap_sums(hashes, a, 1000, 1000)])
        self.assertTrue(np.array_equal(whole, parts))


@unittest.skipIf(np is None, "NumPy not installed")
class Metamorphic(unittest.TestCase):
    def test_event_order_does_not_change_the_replicas(self):
        events = overlap_events(400, 300, 500)
        shuffled = list(events)
        random.Random(8).shuffle(shuffled)
        c1, _, _, _ = bootstrap(events, SUMS, 500)
        c2, _, _, _ = bootstrap(shuffled, SUMS, 500)
        self.assertTrue(np.allclose(c1, c2, rtol=1e-12, atol=0))

    def test_extra_events_do_not_change_other_events_weights(self):
        s = scheme()
        common = keyed_hashes(s, 100)
        more = common + keyed_hashes(s, 50, run=2)
        self.assertTrue(np.array_equal(pb.event_weights(common, 0, 30), pb.event_weights(more, 0, 30)[:100]))

    def test_measurement_order_permutes_the_matrix(self):
        events = overlap_events(400, 300, 500)
        _, r1, _, _ = bootstrap(events, SUMS, 500)
        _, r2, _, _ = bootstrap(events, SUMS[::-1], 500)
        self.assertTrue(np.allclose(r1, r2[::-1, ::-1], rtol=0, atol=1e-12))

    def test_common_scale_scales_the_covariance(self):
        events = overlap_events(400, 300, 500)
        scaled = overlap_events(400, 300, 500, a=lambda i: 2.5, b=lambda i: 2.5)
        c1, r1, _, _ = bootstrap(events, SUMS, 500)
        c2, r2, _, _ = bootstrap(scaled, SUMS, 500)
        self.assertTrue(np.allclose(c2, 6.25 * c1, rtol=1e-12))
        self.assertTrue(np.allclose(r1, r2, rtol=0, atol=1e-12))


@unittest.skipIf(np is None, "NumPy not installed")
class Helpers(unittest.TestCase):
    def test_standard_errors_and_replicas_needed(self):
        rho = np.array([[1.0, 0.5], [0.5, 1.0]])
        se = pb.correlation_standard_errors(rho, 2500)
        self.assertAlmostEqual(float(se[0, 1]), 0.75 / 50)
        self.assertEqual(float(se[0, 0]), 0.0)
        self.assertEqual(pb.replicas_needed(rho, 0.03), 625)
        self.assertEqual(pb.replicas_needed(np.eye(3), 0.03), 1112)

    def test_effective_events(self):
        self.assertEqual(pb.effective_events([1.0] * 7), 7.0)
        self.assertAlmostEqual(pb.effective_events([1.0, 3.0]), 16.0 / 10.0)

    def test_undefined_ratio_replica_is_nan(self):
        vals = pb.replica_statistics([[1.0, 0.0], [2.0, 4.0]], [("channel", "n"), ("channel", "d")],
                                     [{"name": "e", "statistic": "ratio", "numerator": "n", "denominator": "d"}])
        self.assertTrue(math.isnan(vals[0, 0]))
        self.assertEqual(float(vals[1, 0]), 0.5)


if __name__ == "__main__":
    unittest.main()
