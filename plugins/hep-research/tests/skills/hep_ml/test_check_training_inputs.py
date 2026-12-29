"""check_training_inputs.py: sentinels, constant and class-only features, leakage probes, copies, and the script contract.

split_test (I5) is replaced by a small stand-in that keeps the interface: a linear classifier trained on half of the
groups, with the variance from the other half. The real one is tested with this tool in the join JN-6."""
import contextlib
import io
import json
import subprocess
import sys
import tempfile
import types
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import numpy as np
from scipy import stats

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "skills" / "hep-ml" / "scripts"))
import check_training_inputs as tool  # noqa: E402

from tests.skills.hep_ml import interface_checks as checks  # noqa: E402

SCRIPT = ROOT / "skills" / "hep-ml" / "scripts" / "check_training_inputs.py"


def linear_split_test(Xr, wr, gr, Xt, wt, gt, *, alpha, seed, classifier="logistic", pairs="all", same_group_kind=True, one_population=False):
    rng = np.random.default_rng(seed)
    gr = np.arange(len(Xr)).astype(str) if gr is None else gr
    gt = np.char.add("t", np.arange(len(Xt)).astype(str)) if gt is None else gt
    labels = np.union1d(gr, gt)
    held = dict(zip(labels.tolist(), (rng.permutation(len(labels)) % 2).tolist()))
    hr, ht = (np.array([held[g] == 1 for g in side.tolist()]) for side in (gr, gt))
    groups = {"reference": len(np.unique(gr[hr])), "target": len(np.unique(gt[ht]))}
    out = {"status": "not-run", "reason": "too-few-groups", "rejects": None, "auc": None, "auc_se": None, "t": None, "dof": None,
           "p": None, "perfect_separation": False, "n_test_groups": groups, "n_train_rows": int((~hr).sum() + (~ht).sum()),
           "n_columns": Xr.shape[1] + 1, "critical_auc": None, "classifier": classifier, "alpha": alpha, "seed": seed}
    if min(groups.values()) < 4:
        return out
    X, y = np.vstack([Xr[~hr], Xt[~ht]]), np.repeat([-1.0, 1.0], [(~hr).sum(), (~ht).sum()])
    centre, scale = X.mean(axis=0), X.std(axis=0) + 1e-12
    beta = np.linalg.lstsq(np.column_stack([np.ones(len(X)), (X - centre) / scale]), y, rcond=None)[0][1:]
    sr, st = ((x - centre) / scale @ beta for x in (Xr[hr], Xt[ht]))
    placement = [stats.rankdata(np.concatenate([st, sr]))[:len(st)] - stats.rankdata(st),
                 stats.rankdata(np.concatenate([sr, st]))[:len(sr)] - stats.rankdata(sr)]
    auc = float(placement[0].mean() / len(sr))
    parts = []
    for u, g, other in ((1 - placement[1] / len(st), gr[hr], len(st)), (placement[0] / len(sr), gt[ht], len(sr))):
        sums = np.bincount(np.unique(g, return_inverse=True)[1], u - u.mean()) / len(u)
        parts.append((float(sums @ sums) * len(sums) / (len(sums) - 1), len(sums) - 1))
    variance = sum(v for v, _ in parts)
    if variance < 1e-20:
        return {**out, "status": "ok", "reason": None, "rejects": auc > 0.5, "auc": auc, "auc_se": 0.0, "p": float(auc <= 0.5),
                "perfect_separation": auc == 1}
    dof = variance ** 2 / sum(v ** 2 / f for v, f in parts)
    t = (auc - 0.5) / variance ** 0.5
    p = float(stats.t.sf(t, dof))
    return {**out, "status": "ok", "reason": None, "rejects": auc > 0.5 and p < alpha, "auc": auc, "auc_se": variance ** 0.5,
            "t": t, "dof": dof, "p": p, "critical_auc": 0.5 + float(stats.t.isf(alpha, dof)) * variance ** 0.5}


class ToolCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)
        patched = mock.patch.object(tool, "split_test", side_effect=self.checked_split_test)
        self.split_test = patched.start()
        self.addCleanup(patched.stop)

    def checked_split_test(self, *arguments, **options):
        self.assertEqual((options["same_group_kind"], options["one_population"]), (True, True))  # the parts are of one table
        result = linear_split_test(*arguments, **options)
        self.assertEqual(checks.split_test_problems(result), [])
        return result

    def table(self, name="events.npz", /, **columns):
        with zipfile.ZipFile(self.dir / name, "w") as archive:  # np.savez has no column called "file"
            for column, values in columns.items():
                with archive.open(f"{column}.npy", "w", force_zip64=True) as entry:
                    np.lib.format.write_array(entry, np.asarray(values), allow_pickle=False)
        return str(self.dir / name)

    def run_tool(self, *arguments, code=None):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            try:
                found = tool.main([str(a) for a in arguments])
            except SystemExit as stop:
                found = stop.code
        report = json.loads(out.getvalue(), parse_constant=lambda name: self.fail(f"{name} in the output"))
        if code is not None:
            self.assertEqual(found, code, report.get("findings") or report.get("error") or report.get("not_run"))
        return report

    def rules(self, report):
        return sorted({(f["check"], f["rule"], f.get("feature")) for f in report["findings"]}, key=str)


def clean(rows=4000, seed=1, features=4):
    """Two classes with a real difference in every feature, one event per row."""
    rng = np.random.default_rng([20261229, 100, seed])
    label = rng.integers(0, 2, rows)
    X = rng.normal(size=(rows, features)) + 0.5 * label[:, None]
    return {"label": label, "id": np.arange(rows), **{f"x{j}": X[:, j] for j in range(features)}}


class SentinelTests(ToolCase):
    ONLY = ("--label-column", "label", "--ignore-columns", "id", "--skip", "constant,features,keys,duplicates,permuted,split,source")

    def test_five_percent_of_minus_999(self):
        columns = clean(20000)
        rows = np.random.default_rng(2).choice(20000, 1000, replace=False)
        columns["x2"][rows] = -999.0
        report = self.run_tool("--events", self.table(**columns), *self.ONLY, code=1)
        self.assertEqual(len(report["findings"]), 1)
        finding = report["findings"][0]
        self.assertEqual({k: finding[k] for k in ("feature", "rule", "value", "rows", "fraction")},
                         {"feature": "x2", "rule": "usual-default", "value": -999.0, "rows": 1000, "fraction": 0.05})
        signal = columns["label"][rows].sum() / columns["label"].sum()
        self.assertAlmostEqual(finding["fraction_per_class"]["1"], signal, places=12)

    def planted(self, column, *arguments):
        columns = {**clean(len(column)), "x0": column}
        report = self.run_tool("--events", self.table(**columns), *self.ONLY, *arguments)
        self.listed = {(v["let_through_because"], v["value"]) for v in report["values_to_check"]}
        self.assertEqual(report["verdict"], "problems-found" if report["findings"] else "values-to-check" if self.listed else "no-problem-found")
        return sorted((f["rule"], f["value"]) for f in report["findings"])

    def test_each_rule(self):
        rng = np.random.default_rng(3)
        n = 5000
        normal, positive, counts = rng.normal(size=n), rng.exponential(50, n), rng.poisson(6, n).astype(float)

        def put(column, *spikes):
            column = column.copy()
            for i, value in enumerate(spikes):
                column[i * 100:(i + 1) * 100] = value
            return column
        cases = {
            "-1 in a positive feature": (put(positive, -1), [("usual-default", -1.0)]),
            "-1 in counts": (put(counts, -1), [("usual-default", -1.0)]),
            "two defaults": (put(normal, -999, -998), [("usual-default", -999.0), ("usual-default", -998.0)]),
            "two defaults in counts": (put(counts, -999, -998), [("usual-default", -999.0), ("usual-default", -998.0)]),
            "a default in a flag": (put((normal > 0).astype(float), 999), [("usual-default", 999.0)]),
            "a default far inside a wide range": (put(positive * 1000, -999), [("usual-default", -999.0)]),
            "the limit of float32": (put(normal, 3.4028234663852886e38), [("usual-default", 3.4028234663852886e38)]),
            "far from the rest": (put(normal, 50), [("far-spike", 50.0)]),
            "far from counts": (put(counts, 1000), [("far-spike", 1000.0)]),
            "clipped at the maximum": (np.minimum(positive, 100), [("repeated-extreme", 100.0)]),
            "a whole-number feature that saturates": (np.minimum(np.floor(positive * 5), 500), [("repeated-extreme", 500.0)]),
            "one value inside the range": (put(normal, 0), [("repeated-value", 0.0)]),
            "nan and infinity": (put(normal, np.nan, -np.inf), [("nonfinite", "-inf"), ("nonfinite", "nan")]),
        }
        for name, (column, expected) in cases.items():
            with self.subTest(name=name):
                self.assertEqual(self.planted(column), expected)

    def test_values_in_single_precision(self):
        """-999.9 in float32 is -999.9000244140625: found as a default, and matched when it is declared."""
        x = np.random.default_rng(17).exponential(300, 5000)
        for value in (-999.0, -999.9, -99.9, -999.99, -9999.9, -9999.99, 9999.9, 3.4028234663852886e38):
            x[:300] = value
            for dtype in ("float32", "float64"):
                with self.subTest(value=value, dtype=dtype):
                    stored = float(np.asarray(value, dtype))
                    self.assertEqual(self.planted(x.astype(dtype)), [("usual-default", stored)])
        for value, dtype in ((-999.9, "float32"), (-1e30, "float32"), (-999.9, "float64"), (-1e300, "float64")):
            x[:300] = value
            columns = {**clean(5000), "x0": x.astype(dtype)}
            for option, rows in (("--missing-values", {"x0": 300}), ("--real-values", {})):
                with self.subTest(value=value, dtype=dtype, option=option):
                    report = self.run_tool("--events", self.table(**columns), *self.ONLY, option, f"x0={value}", code=0)
                    self.assertEqual((report["declared_missing_rows"], report["declared_without_rows"]), (rows, []))

    def test_a_declaration_that_matches_no_row(self):
        columns = clean()
        columns["x1"][:400] = -999
        report = self.run_tool("--events", self.table(**columns), *self.ONLY, "--missing-values", "*=-999", "--missing-values", "x0=-999",
                               "--missing-values", "x1=-998", "--real-values", "*=5e9", "--real-values", "x1=nan", code=0)
        self.assertEqual(report["declared_without_rows"],
                         ["--missing-values x0=-999", "--missing-values x1=-998", "--real-values *=5e9", "--real-values x1=nan"])

    def test_codes_and_ratios(self):
        rng = np.random.default_rng(18)
        n = 20000
        codes = {"nuclei": ([-1, 1, 2, 6, 8, 26], [.01, .8, .15, .02, .015, .005]), "layers": ([-1, 1, 2, 3, 4], None),
                 "mass points": ([200, 300, 400, 500, 600, 2000], None), "particles": ([11, -11, 211, -211, 2212, 321, 1000010020], None)}
        listed = {"nuclei": ("charge-or-flag", -1.0), "layers": ("charge-or-flag", -1.0), "mass points": ("code-or-parameter-point", 2000.0),
                  "particles": ("code-or-parameter-point", 1000010020.0)}
        for name, (values, shares) in codes.items():
            with self.subTest(name=name):
                self.assertEqual(self.planted(rng.choice(values, n, p=shares).astype(float)), [])
                self.assertIn(listed[name], self.listed)
        for a, b in ((5, 8), (3, 20), (20, 30), (50, 60)):
            with self.subTest(ratio=(a, b)):
                ratio = rng.poisson(a, n) / np.maximum(rng.poisson(b, n), 1)
                self.assertEqual(self.planted(ratio), [])
                self.assertLessEqual({reason for reason, _ in self.listed}, {"many-values-repeat"})
                ratio[:400] = 0
                self.assertEqual(self.planted(ratio), [])
                self.assertIn(("many-values-repeat", 0.0), self.listed)
                ratio[:400] = -0.5
                self.assertEqual([v for _, v in self.planted(ratio)], [-0.5])
        for name, values, expected in (("a layer with 0", [-1, 0, 1, 2, 3], ("usual-default", -1.0)),
                                       ("a far negative code", [-50, 1, 2, 3, 4, 5], ("far-spike", -50.0))):
            with self.subTest(name=name):
                self.assertEqual(self.planted(rng.choice(values, n).astype(float)), [expected])

    def test_several_codes(self):
        """The examples of the second review, up to eight values, inside and below the range."""
        rng, n = np.random.default_rng(23), 20000
        for name, column, codes in (("inside", rng.normal(0, 100, n), -10.0 * np.arange(1, 9)),
                                    ("below", rng.exponential(50, n), -1.0 * np.arange(1, 9)),
                                    ("below a normal one", rng.normal(0, 100, n), -600 - 10.0 * np.arange(8)),
                                    ("above a normal one", rng.normal(0, 100, n), 600 + 10.0 * np.arange(8)),
                                    ("not from -1 on", rng.exponential(50, n), -1.0 * np.arange(2, 8))):
            for number in (1, 4, 5, 6, 8):
                for rows in (400, 1000):
                    changed, wanted = column.copy(), codes[:number].tolist()
                    for i, value in enumerate(wanted):
                        changed[i * rows:(i + 1) * rows] = value
                    with self.subTest(name=name, number=number, rows=rows):
                        self.assertEqual(sorted(v for _, v in self.planted(changed)), sorted(wanted))

    def test_values_let_through_are_listed(self):
        rng, n = np.random.default_rng(24), 20000
        cases = {"a count from 1 on": (1.0 + rng.poisson(2, n), -1, "charge-or-flag"), "a flag": (rng.integers(0, 2, n), -1, "charge-or-flag"),
                 "whole numbers": (rng.poisson(300, n), 225, "whole-numbers"), "counts": (rng.poisson(3, n), -2, "negative-among-counts"),
                 "a wide range": (33 * rng.integers(0, 30, n), 999, "nines-near-the-range")}
        for name, (column, value, reason) in cases.items():
            column = column.astype(float)
            column[:400] = value
            columns = {**clean(n), "x0": column}
            with self.subTest(name=name):
                report = self.run_tool("--events", self.table(**columns), *self.ONLY, code=0)
                self.assertEqual((report["status"], report["verdict"], report["findings"]), ("ok", "values-to-check", []))
                found = [v for v in report["values_to_check"] if v["value"] == value]
                self.assertEqual([(v["let_through_because"], v["rows"], v["fraction"]) for v in found], [(reason, 400, 0.02)])
                self.assertEqual(found[0]["declare_with"], [f"--missing-values x0={float(value)}", f"--real-values x0={float(value)}"])
                for declaration in found[0]["declare_with"]:
                    self.run_tool("--events", self.table(**columns), *self.ONLY, *declaration.split(" "), code=0)
                    self.assertEqual(self.planted(column, *declaration.split(" ")), [])
                    self.assertNotIn(value, {v for _, v in self.listed})
        saturated = np.minimum(np.floor(rng.exponential(300, n)), 999)  # nines at the end of the range that are a real spike
        self.assertEqual(self.planted(saturated), [("repeated-extreme", 999.0)])

    def test_clean_features(self):
        """A real peak in a smooth spectrum, also rounded or in float32, counts, charges and flags are no sentinels."""
        rng = np.random.default_rng(4)
        n = 20000
        peak = np.where(rng.random(n) < 0.3, rng.normal(91.2, 2.5, n), 40 + rng.exponential(40, n))
        cases = {"peak": peak, "float32": peak.astype("float32"), "rounded": np.round(peak / 0.25) * 0.25,
                 "rounded finer": np.round(peak, 1), "whole numbers": np.round(peak), "counts": rng.poisson(1.2, n),
                 "steep counts": rng.geometric(0.9, n) - 1, "charge": rng.choice([-1, 1], n), "charge with 0": rng.choice([-1, 0, 1], n),
                 "rare flag": rng.random(n) < 0.002, "codes": rng.choice([11, 13, 211, 2212], n), "phi": rng.uniform(-np.pi, np.pi, n),
                 "a value 12 times": np.concatenate([np.zeros(12), rng.normal(size=4988)]),
                 "many counts": rng.poisson(300, n), "heavy tail": rng.pareto(1.5, n)}
        for name, column in cases.items():
            with self.subTest(name=name):
                self.assertEqual(self.planted(np.asarray(column, dtype=float)), [])

    def test_declared_values(self):
        column = np.random.default_rng(5).normal(size=3000)
        column[:300], column[300:600] = -999, 0
        self.assertEqual(self.planted(column), [("repeated-value", 0.0), ("usual-default", -999.0)])
        self.assertEqual(self.planted(column, "--missing-values", "x0=-999", "--real-values", "x0=0"), [])
        self.assertEqual(self.planted(column, "--missing-values", "*=-999"), [("repeated-value", 0.0)])
        column[:300] = np.nan
        self.assertEqual(self.planted(column, "--missing-values", "x0=nan", "--real-values", "*=0"), [])
        columns = {**clean(3000), "x0": column}
        for wrong in ("x0", "x9=1", "x0=abc", "=1"):
            self.assertIn("need FEATURE=NUMBER", self.run_tool("--events", self.table(**columns), *self.ONLY, "--missing-values", wrong,
                                                                code=2)["error"])


class FeatureTests(ToolCase):
    BASE = ("--label-column", "label", "--event-column", "id")

    def test_clean_table_passes(self):
        report = self.run_tool("--events", self.table(**clean()), *self.BASE, code=0)
        self.assertEqual((report["status"], report["verdict"], report["findings"]), ("ok", "no-problem-found", []))
        self.assertEqual({k: v["status"] for k, v in report["checks"].items()},
                         {**dict.fromkeys(tool.CHECKS, "ok"), **dict.fromkeys(("keys", "split", "source"), "not-requested")})
        self.assertEqual((report["rows"], sum(report["classes"].values())), (4000, 4000))
        self.assertIn("alpha", report["defaults_used"])
        self.assertNotIn("event_column", report["defaults_used"])

    def test_label_copy(self):
        columns = clean()
        for name, copy in (("copy", columns["label"] * 2.0), ("reversed", 1.0 - columns["label"]),
                           ("noisy", columns["label"] + 0.01 * columns["x0"])):
            with self.subTest(name=name):
                report = self.run_tool("--events", self.table(**columns, planted=copy), *self.BASE, code=1)
                self.assertIn(("features", "implausibly-strong", "planted"), self.rules(report))
                self.assertEqual(report["checks"]["features"]["single_feature_auc"][0]["feature"], "planted")

    def test_separation_without_order(self):
        """The two examples of the review: the rank AUC of both is 0.5, and each separates the classes completely."""
        columns, rng = clean(6000), np.random.default_rng(19)
        signal, n = columns["label"] == 1, 6000
        cases = {"code": np.where(signal, rng.choice([-11, 11], n), rng.choice([-211, 211], n)),
                 "continuous": np.where(signal, rng.normal(0, 0.01, n), rng.choice([-1, 1], n) * rng.normal(5, 0.01, n)),
                 "zero or not": np.where(signal, 0, rng.choice([-1, 1], n) * rng.exponential(1, n))}
        weight = rng.choice([-1.0, 1.0, 2.0], n)
        for name, column in cases.items():
            with self.subTest(name=name):
                report = self.run_tool("--events", self.table(**columns, planted=column, w=weight), *self.BASE, "--weight-column", "w",
                                       "--skip", "sentinels,constant", code=1)
                self.assertEqual(self.rules(report), [("features", "separates-without-order", "planted")])
                finding = report["findings"][0]
                self.assertGreater(finding["separation"], 0.995)
                self.assertLess(abs(finding["auc"] - 0.5), 0.05)
                report = self.run_tool("--events", self.table(**columns, planted=column), *self.BASE, "--accept-features", "planted",
                                       "--skip", "sentinels,constant", code=0)
                self.assertEqual([(r["feature"], r["separation"] > 0.995) for r in report["accepted_features"]], [("planted", True)])

    def test_separation_agrees_with_the_optimum(self):
        """Two centred normal distributions with the width ratio 4: the best AUC is (2/pi) atan(4) = 0.844, the rank AUC 0.5."""
        rng = np.random.default_rng(20)
        label = rng.integers(0, 2, 40000)
        x = rng.normal(size=40000) * np.where(label == 1, 1, 4)
        record = self.run_tool("--events", self.table(label=label, x=x), "--label-column", "label", "--skip", "sentinels,permuted",
                               code=0)["checks"]["features"]["single_feature_auc"][0]
        self.assertAlmostEqual(record["separation"], 2 / np.pi * np.arctan(4), delta=0.006)
        self.assertAlmostEqual(record["auc"], 0.5, delta=0.01)

    def test_separation_is_learned_on_other_groups(self):
        """Every run has one class and a value of its own: seen runs would give the class away, others do not."""
        run = np.repeat(np.arange(200), 20)
        columns = {"label": np.random.default_rng(21).permutation(200)[run] % 2, "run": run, "x": run * 1.0, "y": clean(4000)["x0"]}
        options = ("--label-column", "label", "--skip", "sentinels,constant,duplicates,permuted")
        record = self.run_tool("--events", self.table(**columns), *options, "--group-column", "run", code=0)["checks"]["features"]
        self.assertLess(max(r["separation"] for r in record["single_feature_auc"]), 0.65)
        record = self.run_tool("--events", self.table(**columns), *options, "--ignore-columns", "run", code=1)["checks"]["features"]
        self.assertGreater(record["single_feature_auc"][0]["separation"], 0.99)

    def test_a_separation_that_chance_can_give(self):
        """With 8 rows of a class among 100 features the finding is held back, and the check says so."""
        columns = clean(4000, features=1)
        columns["label"] = (np.arange(4000) % 500 == 0).astype(int)
        columns["planted"] = np.where(columns["label"] == 1, 0, np.random.default_rng(22).choice([-1, 1], 4000))
        options = (*self.BASE, "--skip", "sentinels,constant,permuted")
        report = self.run_tool("--events", self.table(**columns), *options, code=3)
        self.assertEqual(report["not_run"], [{"check": "features", "reason": "strong-feature-may-be-chance"}])
        self.assertEqual(report["checks"]["features"]["may_be_chance"][0]["feature"], "planted")
        columns["label"] = (np.arange(4000) % 100 == 0).astype(int)
        columns["planted"] = np.where(columns["label"] == 1, 0, columns["planted"] + (columns["planted"] == 0))
        finding = self.run_tool("--events", self.table(**columns), *options, code=1)["findings"][0]
        self.assertAlmostEqual(finding["chance_bound"] / 0.5 ** 40, 2, places=6)  # 40 rows, two features, AUC 1
        columns["w"] = np.where(np.arange(4000) == 0, 1e4, 1.0)  # one row has nearly all the weight of its class
        report = self.run_tool("--events", self.table(**columns), *options, "--weight-column", "w", code=3)
        self.assertEqual(report["not_run"], [{"check": "features", "reason": "strong-feature-may-be-chance"}])
        run = np.repeat(np.arange(16), 250)  # 8 runs of each class count as 8, not as 2,000 rows
        columns = {"label": run % 2, "run": run, "y": clean()["x0"], "planted": np.where(run % 2, 0, columns["planted"] + (columns["planted"] == 0))}
        options = ("--label-column", "label", "--group-column", "run", "--folds", "3", "--skip", "sentinels,constant,permuted,duplicates")
        record = self.run_tool("--events", self.table(**columns), *options, code=3)["checks"]["features"]["may_be_chance"][0]
        self.assertAlmostEqual(record["chance_bound"], 2 * 0.5 ** 8, places=12)

    def test_a_strong_run_offset_that_chance_can_give(self):
        """The rank AUC of a run offset is 0 or 1 by chance if few runs have one class each, or nearly."""
        for runs, other, code in ((8, 0, 3), (8, 1, 3), (40, 0, 1), (40, 1, 1)):
            run = np.repeat(np.arange(runs), 200)
            label = np.where(np.arange(len(run)) % 200 < other, 1 - run % 2, run % 2)
            columns = {"label": label, "run": run, "y": clean(len(run))["x0"],
                       "x": run % 2 + 0.05 * np.random.default_rng(25).normal(size=len(run))}
            with self.subTest(runs=runs, other=other):
                report = self.run_tool("--events", self.table(**columns), "--label-column", "label", "--group-column", "run", "--skip",
                                       "sentinels,constant,permuted,duplicates", code=code)
                records = report["checks"]["features"]["may_be_chance"] or report["findings"]
                self.assertEqual([(r["rule"], r["feature"]) for r in records], [("implausibly-strong", "x")])
                share = 1 if not other else 0.99  # correlation of the class within a run, about
                per_run = tool.chance_bound(max(records[0]["auc"], 1 - records[0]["auc"]), 1)
                self.assertAlmostEqual(np.log(records[0]["chance_bound"] / 4) / np.log(per_run), runs / 2 / share, delta=0.05 * runs)
        self.assertAlmostEqual(tool.chance_bound(0.9, 10), (0.9 ** 0.9 * 0.1 ** 0.1 * 2) ** -10, places=12)

    def test_accepted_feature(self):
        columns = clean()
        columns["mass"] = columns["label"] * 6.0 + columns["x0"]
        path = self.table(**columns, planted=1.0 * columns["label"])
        report = self.run_tool("--events", path, *self.BASE, "--accept-features", "mass", code=1)
        self.assertNotIn("mass", {f["feature"] for f in report["findings"]})
        self.assertIn(("features", "implausibly-strong", "planted"), self.rules(report))
        self.assertGreater(report["accepted_features"][0]["auc"], 0.99)
        self.assertEqual(report["inputs"]["accept_features"], "mass")
        columns["gap"] = np.where(columns["label"] == 1, np.nan, columns["x1"])  # missing in one class
        options = (*self.BASE, "--skip", "sentinels,constant", "--missing-values", "gap=nan", "--accept-features")
        self.run_tool("--events", self.table(**columns), *options, "mass", code=1)
        report = self.run_tool("--events", self.table(**columns), *options, "mass,gap", code=0)
        self.assertEqual({r["feature"] for r in report["accepted_features"]}, {"mass", "gap", "gap is missing"})
        self.assertIn("no features", self.run_tool("--events", path, *self.BASE, "--accept-features", "mas", code=2)["error"])

    def test_a_class_without_weight_or_rows(self):
        columns = clean()
        columns["w"] = np.where(columns["label"] == 1, 0.0, 1.0)
        columns["planted"] = columns["label"] + 0.1 * columns["x0"]
        report = self.run_tool("--events", self.table(**columns), *self.BASE, "--weight-column", "w", "--skip", "sentinels", code=3)
        self.assertEqual(report["not_run"], [{"check": "features", "reason": "class-without-weight"}])
        self.assertEqual(report["checks"]["features"]["classes_without_weight"], ["1"])
        columns = clean()
        columns["label"][:5] = 2
        report = self.run_tool("--events", self.table(**columns), *self.BASE, "--skip", "sentinels,features,permuted", code=3)
        self.assertEqual((report["not_run"], report["checks"]["constant"]["classes_not_compared"]),
                         ([{"check": "constant", "reason": "class-with-too-few-rows"}], ["2"]))

    def test_label_copy_with_three_classes(self):
        columns = clean()
        columns["label"] = np.random.default_rng(6).choice(["b", "B", "light"], 4000)
        columns["planted"] = np.unique(columns["label"], return_inverse=True)[1].astype(float)
        report = self.run_tool("--events", self.table(**columns), *self.BASE, code=1)
        self.assertEqual(len(report["classes"]), 3)  # the case of a class name counts
        self.assertIn(("features", "implausibly-strong", "planted"), self.rules(report))

    def test_only_simulation_fills_a_feature(self):
        columns = clean()
        filled = np.random.default_rng(7).normal(size=4000)
        for name, empty in (("zero", 0.0), ("nan", np.nan)):
            columns["truth"] = np.where(columns["label"] == 1, filled, empty)
            with self.subTest(name=name):
                report = self.run_tool("--events", self.table(**columns), *self.BASE, "--missing-values", "*=nan", code=1)
                found = [f for f in report["findings"] if f["rule"] == "class-only"]
                self.assertEqual([(f["feature"], f["class"], f["value"]) for f in found], [("truth", "0", 0.0 if name == "zero" else None)])

    def test_flags(self):
        """A flag set in simulation only is found; a rare flag that a small class happens to lack is not."""
        columns = clean()
        columns["flag"] = columns["label"].astype(float)
        self.assertIn(("constant", "class-only", "flag"), self.rules(self.run_tool("--events", self.table(**columns), *self.BASE, code=1)))
        columns["flag"] = np.zeros(4000)
        columns["flag"][np.flatnonzero(columns["label"])[:8]] = 1  # 0.4% of one class: chance (1 - 0.004)^2000 = 3e-4
        self.run_tool("--events", self.table(**columns), *self.BASE, code=0)

    def test_flags_of_whole_runs_are_judged_by_the_number_of_runs(self):
        """Five flags per run without relation to the class: no finding with 8 to 40 runs of one class each. Something that varies within a
        run, and is filled in one class only, is a finding with two runs already."""
        skip = ("--skip", "features,duplicates,permuted,sentinels,keys", "--label-column", "label", "--group-column", "run")
        doubtful = 0
        for n_runs in (8, 12, 20, 40):
            for seed in range(60):
                rng = np.random.default_rng([n_runs, seed])
                run = np.repeat(np.arange(n_runs), 100)
                flags = rng.integers(0, 2, (n_runs, 5)).astype(float)
                table = self.table(label=run % 2, run=run, x=rng.normal(size=len(run)), **{f"f{j}": flags[run, j] for j in range(5)})
                report = self.run_tool("--events", table, *skip)
                self.assertEqual([f for f in report["findings"] if f["rule"] == "class-only"], [], (n_runs, seed))
                undecided = report["checks"]["constant"]["may_be_chance"]
                self.assertEqual({"check": "constant", "reason": "class-only-may-be-chance"} in report["not_run"], bool(undecided))
                doubtful += bool(undecided)
        self.assertGreater(doubtful, 20)  # stated, not dropped
        run = np.repeat([0, 1], 500)
        rng = np.random.default_rng(5)
        for name, filled in (("continuous", rng.normal(size=1000)), ("flag", rng.integers(0, 2, 1000).astype(float))):
            report = self.run_tool("--events", self.table(label=run, run=run, x=rng.normal(size=1000), truth=np.where(run == 1, filled, 0.0)),
                                   *skip, code=1)
            self.assertEqual([(f["feature"], f["rule"]) for f in report["findings"]], [("truth", "class-only")], name)

    def test_constant_feature(self):
        report = self.run_tool("--events", self.table(**clean(), one=np.ones(4000)), *self.BASE, code=1)
        self.assertEqual(self.rules(report), [("constant", "constant", "one")])

    def test_auc_agrees_with_scipy(self):
        rng = np.random.default_rng(8)
        values, positive = np.round(rng.normal(size=300), 1), rng.random(300) < 0.4
        copies = rng.integers(0, 4, 300)
        expanded, flags = np.repeat(values, copies), np.repeat(positive, copies)
        expected = stats.mannwhitneyu(expanded[flags], expanded[~flags]).statistic / (flags.sum() * (~flags).sum())
        self.assertAlmostEqual(tool.rank_auc(np, values, positive, copies.astype(float)), expected, places=12)

    def test_weights_enter_as_absolute_values(self):
        columns = clean()
        weight = np.random.default_rng(9).choice([-1.0, 1.0, 2.0], 4000)
        aucs = [self.run_tool("--events", self.table(**columns, w=w), *self.BASE, "--weight-column", "w", code=0)
                ["checks"]["features"]["single_feature_auc"] for w in (weight, np.abs(weight))]
        self.assertEqual(*aucs)


class CopyTests(ToolCase):
    BASE = ("--label-column", "label", "--event-column", "id")

    def test_one_event_under_two_ids(self):
        columns = clean()
        columns = {k: np.concatenate([v, v[:40]]) for k, v in columns.items()}
        path = self.table(**columns)
        report = self.run_tool("--events", path, *self.BASE, code=0)  # the same id: a repeated row, no leak
        self.assertEqual(report["checks"]["duplicates"]["rows_repeated_under_one_event_key"], 80)
        columns["id"][4000:] += 10000
        columns["x1"][4000] += 1e-9  # one is no exact copy any more
        report = self.run_tool("--events", self.table(**columns), *self.BASE, code=1)
        self.assertEqual(self.rules(report), [("duplicates", "equal-features-under-different-events", None)])
        finding = report["findings"][0]
        self.assertEqual((finding["contents"], finding["rows"], finding["contents_with_several_classes"]), (39, 78, 0))
        self.assertIn({"rows": [2, 4002], "events": ["1", "10001"]}, finding["examples"])

    def test_a_whole_table_twice(self):
        columns = {k: np.concatenate([v, v]) for k, v in clean().items() if k != "id"}
        report = self.run_tool("--events", self.table(**columns), "--label-column", "label", code=1)
        self.assertEqual(report["findings"][0]["contents"], 4000)

    def test_coarse_features_repeat_by_chance(self):
        rng = np.random.default_rng(10)
        n_jets = rng.poisson(3, 4000).astype(float)
        columns = {"label": rng.integers(0, 2, 4000), "n": n_jets, "n2": 2 * n_jets}
        report = self.run_tool("--events", self.table(**columns), "--label-column", "label", "--skip", "sentinels", code=3)
        self.assertEqual((report["verdict"], report["not_run"]), ("inconclusive", [{"check": "duplicates", "reason": "features-too-coarse"}]))
        # rows without jets have all jet features equal; the others are unique
        jet = np.where(n_jets == 0, -999.0, rng.normal(size=4000))
        report = self.run_tool("--events", self.table(**columns, jet=jet), "--label-column", "label", "--skip", "sentinels",
                               "--missing-values", "jet=-999", code=0)

    def test_keys(self):
        columns = clean(400)
        group, split = np.arange(400) // 10, np.where(np.arange(400) < 200, "train", "Test")
        columns["id"][5] = columns["id"][300]
        path = self.table(**columns, run=group, part=split)
        report = self.run_tool("--events", path, *self.BASE, "--group-column", "run", "--split-column", "part", "--skip", "split", code=1)
        self.assertEqual({f["rule"]: f["examples"] for f in report["findings"]},
                         {"event-in-several-groups": ["300"], "event-in-several-splits": ["300"]})
        split[205] = "TRAIN"
        report = self.run_tool("--events", self.table(**columns, run=group, part=split), *self.BASE, "--group-column", "run",
                               "--split-column", "part", "--skip", "split", code=1)
        self.assertIn("group-in-several-splits", {f["rule"] for f in report["findings"]})


class PermutedLabelTests(ToolCase):
    def probe(self, *arguments, **columns):
        report = self.run_tool("--events", self.table(**columns), "--label-column", "label", *arguments,
                               "--skip", "sentinels,constant,features,keys,duplicates,split,source")
        return report["checks"]["permuted"], report

    def test_events_on_both_sides_of_a_fold(self):
        """Expected AUC 1/2 + q/2, q the share of rows with a copy in the training folds, counted here from the design."""
        columns = clean(3000)
        n_pairs = 600
        rng = np.random.default_rng(11)
        doubled = {k: np.concatenate([v, v[:n_pairs]]) for k, v in columns.items()}
        group = np.concatenate([np.arange(3000), 3000 + np.arange(n_pairs)])  # the copy has its own group: a wrong grouping
        doubled["x3"] = doubled["x3"] + 1e-9 * rng.normal(size=3000 + n_pairs)
        record, report = self.probe("--event-column", "id", "--group-column", "group", **doubled, group=group)
        q = 2 * n_pairs / (3000 + n_pairs) * 4 / 5  # 5 folds: the copy is in another fold with probability 4/5
        self.assertAlmostEqual(record["auc"], 0.5 + q / 2, delta=0.01)
        self.assertEqual([f["rule"] for f in report["findings"]], ["permuted-labels-are-learned"])
        record, report = self.probe("--event-column", "id", **doubled)  # the event is the group: clean
        self.assertEqual((report["status"], record["permuted_units"]), ("ok", "events"))
        self.assertAlmostEqual(record["auc"], 0.5, delta=0.01)
        doubled["id"] = np.arange(3000 + n_pairs)  # copies under ids of their own get labels of their own: not seen here
        record, _ = self.probe("--event-column", "id", "--group-column", "group", **doubled, group=group)
        self.assertAlmostEqual(record["auc"], 0.5, delta=0.01)
        exact = {**doubled, "x3": np.concatenate([columns["x3"], columns["x3"][:n_pairs]])}  # but by the check duplicates
        report = self.run_tool("--events", self.table(**exact, group=group), "--label-column", "label", "--event-column", "id",
                               "--group-column", "group", code=1)
        self.assertEqual([(f["check"], f["contents"]) for f in report["findings"]], [("duplicates", n_pairs)])

    def test_which_units_are_permuted(self):
        rng = np.random.default_rng(12)
        run = np.repeat(np.arange(100), 20)
        offset = rng.normal(size=100)[run]
        pure = {"label": run % 2, "x": offset + 0.1 * rng.normal(size=2000), "run": run, "id": np.arange(2000)}
        record, report = self.probe("--event-column", "id", "--group-column", "run", **pure)
        self.assertEqual((record["permuted_units"], record["units"], report["status"]), ("groups", 100, "ok"))
        mixed = {**pure, "label": np.where(run < 50, run % 2, rng.integers(0, 2, 2000))}
        record, report = self.probe("--event-column", "id", "--group-column", "run", **mixed)
        self.assertEqual((record["permuted_units"], record["units"], report["status"]), ("events", 2000, "ok"))

    def test_new_labels(self):
        """Events of one class take the class of another event as a whole; the features have no part in it."""
        rng = np.random.default_rng(13)
        units = np.repeat(np.arange(200), rng.integers(1, 5, 200))
        of_unit = rng.integers(0, 3, 200)
        shuffled = tool.permuted_labels(np, of_unit[units], units, rng)
        per_unit = [set(shuffled[units == u].tolist()) for u in range(200)]
        self.assertEqual({len(s) for s in per_unit}, {1})
        self.assertEqual(sorted(s.pop() for s in per_unit), sorted(of_unit.tolist()))
        self.assertGreater((shuffled != of_unit[units]).mean(), 0.5)
        mixed = tool.permuted_labels(np, np.tile([0, 1], 100), np.repeat(np.arange(100), 2), rng)  # both classes in each event
        self.assertEqual(mixed.reshape(-1, 2).sum(axis=1).tolist(), [1] * 100)
        self.assertGreater(len(set(mixed[::2].tolist())), 1)  # the place in the event tells nothing

    def test_too_few_groups(self):
        run = np.repeat(np.arange(4), 100)
        columns = {"label": run % 2, "x": np.random.default_rng(14).normal(size=400), "run": run}
        record, report = self.probe("--group-column", "run", **columns)
        self.assertEqual((record["reason"], report["status"]), ("too-few-groups", "incomplete"))

    def test_large_tables_are_thinned_by_events(self):
        columns = clean(5000)
        columns["id"] = np.arange(5000) // 2
        columns["label"] = columns["label"][columns["id"]]
        record, _ = self.probe("--event-column", "id", "--max-probe-rows", "1001", **columns)
        self.assertEqual((record["rows_used"], record["units"]), (1000, 500))
        report = self.run_tool("--events", self.table(**clean(5000)), "--label-column", "label", "--event-column", "id", "--max-probe-rows",
                               "1000", code=0)
        self.assertEqual(report["sampled"], [{"check": "permuted", "rows_used": 1000, "rows": 5000}])
        self.assertEqual(self.run_tool("--events", self.table(**clean(5000)), "--label-column", "label", code=0)["sampled"], [])


class RecognitionTests(ToolCase):
    ONLY = ("--label-column", "label", "--skip", "sentinels,constant,features,keys,duplicates,permuted")

    def grouped(self, shift=0.0, seed=15):
        """40 runs of 50 rows with run offsets; the runs from 20 on are the test split."""
        rng = np.random.default_rng(seed)
        run = np.repeat(np.arange(40), 50)
        X = rng.normal(size=(2000, 2)) + rng.normal(size=(40, 2))[run] * 0.5
        X[run >= 20, 0] += shift
        return {"label": rng.integers(0, 2, 2000), "run": run, "x": X[:, 0], "y": X[:, 1], "id": np.arange(2000),
                "part": np.where(run < 20, "train", "test")}

    def test_split(self):
        options = (*self.ONLY, "--group-column", "run", "--split-column", "part", "--ignore-columns", "id")
        report = self.run_tool("--events", self.table(**self.grouped()), *options, code=0)
        self.assertEqual((report["checks"]["split"]["alpha_per_test"], len(report["checks"]["split"]["tests"])), (0.05, 1))
        report = self.run_tool("--events", self.table(**self.grouped(shift=2.0)), *options, code=1)
        self.assertEqual([(f["rule"], f["split"]) for f in report["findings"]], [("split-recognized-from-features", "train")])
        groups = self.split_test.call_args.args[2]
        self.assertEqual(len(set(groups.tolist())), 20)  # the test gets the groups, not the rows

    def test_split_manifest(self):
        columns = self.grouped()
        manifest = {"fold0": [], "fold1": [], "fold2": [], "groups": {}, "assignment": {"mode": "hash"}}
        for i in range(1985):
            manifest[f"fold{columns['run'][i] % 3}"].append(f"{i}.0" if i % 2 else i)
        path = self.dir / "splits.json"
        path.write_text(json.dumps(manifest))
        options = (*self.ONLY, "--group-column", "run", "--event-column", "id", "--ignore-columns", "part", "--split-manifest", path)
        report = self.run_tool("--events", self.table(**columns), *options, code=0)
        record = report["checks"]["split"]
        self.assertEqual((record["rows_without_split"], [t["split"] for t in record["tests"]]), (15, ["fold0", "fold1", "fold2"]))
        self.assertIn({"check": "split", "reason": "rows-without-split", "rows": 15}, report["not_in_verdict"])
        self.assertAlmostEqual(record["alpha_per_test"], 0.05 / 3)
        self.assertEqual({c.kwargs["alpha"] for c in self.split_test.call_args_list}, {0.05 / 3})
        path.write_text(json.dumps({k: v[:-20] if k == "fold0" else v for k, v in manifest.items()}))  # 35 of 2,000 rows left out
        report = self.run_tool("--events", self.table(**columns), *options, code=3)
        self.assertEqual(report["not_run"], [{"check": "split", "reason": "rows-without-split"}])
        self.assertEqual(report["checks"]["split"]["status"], "incomplete")
        self.assertAlmostEqual(report["checks"]["split"]["share_without_split"], 0.0175)
        self.assertEqual(len(report["checks"]["split"]["tests"]), 3)  # what can be compared is
        for text, message in (("[]", "not a split manifest"), ('{"a": 1}', "not a list"), ('{"a": ["z"]}', "none of its ids"),
                              ('{"a": [1], "b": [1]}', "in the splits"), ("{", "cannot read")):
            path.write_text(text)
            self.assertIn(message, self.run_tool("--events", self.table(**columns), *options, code=2)["error"])

    def sources(self, shift=0.0):
        """Two processes in two files each, 20 runs per file; file b of the first process may be shifted."""
        rng = np.random.default_rng(16)
        run = np.repeat(np.arange(80), 25)
        file = np.array(["a", "b", "c", "d"])[run // 20]
        process_names = np.where(run < 40, "top", "qcd")
        x = rng.normal(size=2000) + 3.0 * (process_names == "top") + shift * (file == "b")
        return {"label": (process_names == "top").astype(int), "run": run, "file": file, "process": process_names, "x": x}

    def test_source(self):
        options = (*self.ONLY, "--group-column", "run", "--source-column", "file", "--process-column", "process")
        report = self.run_tool("--events", self.table(**self.sources()), *options, code=0)
        asked = [(t["class"], t["process"], t["source"]) for t in report["checks"]["source"]["tests"]]
        self.assertEqual(asked, [("0", "qcd", "d"), ("1", "top", "b")])  # never across processes
        self.assertEqual(report["checks"]["source"]["alpha_per_test"], 0.025)
        report = self.run_tool("--events", self.table(**self.sources(shift=1.0)), *options, code=1)
        self.assertEqual([(f["rule"], f["source"]) for f in report["findings"]], [("source-recognized-from-features", "b")])

    def test_source_without_a_process_is_reported_only(self):
        columns = self.sources(shift=5.0)
        process_names = columns.pop("process")
        report = self.run_tool("--events", self.table(**columns), *self.ONLY, "--group-column", "run", "--source-column", "file", code=0)
        record = report["checks"]["source"]
        self.assertEqual((record["status"], len(record["findings"])), ("reported-only", 1))
        self.assertEqual(report["not_in_verdict"], [{"check": "source", "reason": "no-process-column"}])
        with mock.patch.object(tool, "split_test", return_value=None):  # reported only, but nothing was compared
            report = self.run_tool("--events", self.table(**columns), *self.ONLY, "--group-column", "run", "--source-column", "file", code=3)
        self.assertEqual(report["not_run"], [{"check": "source", "reason": "split-test-not-installed"}])
        report = self.run_tool("--events", self.table(**columns), *self.ONLY, "--group-column", "file", "--source-column", "file",
                               "--ignore-columns", "run", code=3)
        self.assertEqual(report["not_run"], [{"check": "source", "reason": "source-is-the-group"}])
        halves = [self.table(f"{i}.npz", **{k: v[process_names == "top"][i::2] for k, v in columns.items()}) for i in range(2)]
        halves.append(self.table("qcd.npz", **{k: v[process_names == "qcd"] for k, v in columns.items()}))
        report = self.run_tool("--events", *halves, *self.ONLY, "--ignore-columns", "file,run", code=0)
        self.assertEqual((report["rows"], report["checks"]["source"]["status"]), (2000, "reported-only"))
        self.assertEqual(report["checks"]["source"]["one_source_only"], [{"class": "0", "process": None}])

    def test_a_source_that_is_the_group(self):
        columns = self.sources()
        report = self.run_tool("--events", self.table(**columns), *self.ONLY, "--group-column", "file", "--source-column", "file",
                               "--process-column", "process", "--ignore-columns", "run", code=3)
        self.assertEqual((report["verdict"], report["not_run"]), ("inconclusive", [{"check": "source", "reason": "source-is-the-group"}]))

    def test_one_file_per_process(self):
        columns = self.sources(shift=3.0)
        columns["file"] = columns["process"]
        path = self.table(**columns)
        report = self.run_tool("--events", path, *self.ONLY, "--group-column", "run", "--source-column", "file", "--process-column",
                               "process", code=3)  # the comparison was asked for, and there is none
        self.assertEqual(report["not_run"], [{"check": "source", "reason": "one-source-per-process"}])
        self.assertEqual((report["checks"]["source"]["status"], report["not_in_verdict"]), ("not-run", []))
        self.assertEqual(len(report["checks"]["source"]["one_source_only"]), 2)
        some = self.sources()
        some["file"] = np.where(some["process"] == "qcd", "c", some["file"])  # one file for qcd, two for top
        report = self.run_tool("--events", self.table(**some), *self.ONLY, "--group-column", "run", "--source-column", "file",
                               "--process-column", "process", code=0)
        self.assertEqual((report["not_run"], report["checks"]["source"]["status"], len(report["checks"]["source"]["tests"])), ([], "ok", 1))
        self.assertEqual(report["not_in_verdict"], [{"check": "source", "reason": "one-source-per-process", "class": "0", "process": "qcd"}])
        paths = [self.table(f"{p}.npz", **{k: v[columns["file"] == p] for k, v in columns.items()}) for p in ("top", "qcd")]
        report = self.run_tool("--events", *paths, *self.ONLY, "--process-column", "process", "--ignore-columns", "file,run", code=0)
        self.assertEqual((report["checks"]["source"]["status"], report["not_in_verdict"]),
                         ("nothing-to-compare", [{"check": "source", "reason": "one-source-per-process"}]))

    def test_missing_values_enter_as_mean_and_indicator(self):
        columns = self.grouped()
        columns["x"][::4] = -999
        columns["y"][:] = 1.0
        self.run_tool("--events", self.table(**columns), *self.ONLY, "--split-column", "part", "--group-column", "run", "--ignore-columns",
                      "id", "--missing-values", "x=-999", code=0)
        X = np.vstack([self.split_test.call_args.args[i] for i in (0, 3)])
        self.assertEqual(X.shape, (2000, 2))  # x and its indicator; the constant y tells nothing
        there = X[:, 1] == 0
        self.assertEqual((there.sum(), len(set(X[~there, 0].tolist()))), (1500, 1))
        self.assertAlmostEqual(X[~there, 0][0], X[there, 0].mean(), places=12)

    def test_what_cannot_run(self):
        path = self.table(**self.grouped())
        options = ("--events", path, *self.ONLY, "--split-column", "part", "--ignore-columns", "id,run")
        fixture = checks.strict_json(checks.FIXTURES / "split_test.json")["not_run"]
        with mock.patch.object(tool, "split_test", return_value=fixture):
            report = self.run_tool(*options, code=3)
        self.assertEqual(report["not_run"], [{"check": "split", "reason": "too-few-groups"}])
        with mock.patch.object(tool, "split_test", return_value=None):
            self.assertEqual(self.run_tool(*options, code=3)["not_run"][0]["reason"], "split-test-not-installed")
        columns = {**self.grouped(), "part": np.arange(2000) % 60}
        report = self.run_tool("--events", self.table(**columns), *self.ONLY, "--split-column", "part", code=3)
        self.assertEqual(report["checks"]["split"]["reason"], "too-many-tests")
        columns["part"][:] = 1
        report = self.run_tool("--events", self.table(**columns), *self.ONLY, "--split-column", "part", code=3)
        self.assertEqual(report["checks"]["split"]["reason"], "only-one-split")

    def test_pairs(self):
        path = self.table(**self.grouped())
        options = ("--events", path, *self.ONLY, "--split-column", "part", "--ignore-columns", "id,run", "--pairs")
        for text, expected in (("all", "all"), ("none", []), ("y:x", [(1, 0)])):
            self.run_tool(*options, text)
            self.assertEqual(self.split_test.call_args.kwargs["pairs"], expected)
        for text in ("x", "x:x", "x:z"):
            self.run_tool(*options, text, code=2)

    def test_the_installed_split_test_is_used(self):
        mock.patch.stopall()
        module = types.ModuleType("domain_shift_report")
        with mock.patch.dict(sys.modules, {"domain_shift_report": module}):
            self.assertIsNone(tool.split_test(1, alpha=0.1))
            module.split_test = lambda *arguments, **options: (arguments, options)
            self.assertEqual(tool.split_test(1, alpha=0.1), ((1,), {"alpha": 0.1}))


class ContractTests(ToolCase):
    def test_bad_input(self):
        good = clean(100)
        path = self.table(**good)
        base = ("--events", path, "--label-column", "label")
        other = self.table("other.npz", label=good["label"], z=good["x0"])
        text = self.table("text.npz", **good, name=np.array(["a"] * 100))
        empty = self.table("empty.npz", **good, run=np.array(["", "r"] * 50))
        sets = self.table("sets.npz", **good, p=np.zeros((100, 3)))
        one = self.table("one.npz", **{**good, "label": np.zeros(100)})
        cases = {
            "no such file": ("--events", self.dir / "none.csv", "--label-column", "label"),
            "not found": ("--events", path, "--label-column", "lable"),
            "other columns": ("--events", path, other, "--label-column", "label"),
            "not numbers": ("--events", text, "--label-column", "label"),
            "empty key": ("--events", empty, "--label-column", "label", "--group-column", "run"),
            "no single number per row": ("--events", sets, "--label-column", "label"),
            "need 2 to 50 classes": ("--events", one, "--label-column", "label"),
            "distinct labels": ("--events", path, "--label-column", "x0"),
            "out of range: --alpha": (*base, "--alpha", "2"),
            "the checks are": (*base, "--skip", "sentinel"),
            "needs --event-column": (*base, "--split-manifest", path),
            "also a feature": (*base, "--features", "x0,label"),
            "no such folder": (*base, "--out", self.dir / "none" / "r.json"),
            "required": ("--events", path),
            "are no features": (*base, "--accept-features", "id2"),
        }
        for message, arguments in cases.items():
            with self.subTest(message=message):
                report = self.run_tool(*arguments, code=2)
                self.assertEqual(report["status"], "rejected")
                self.assertIn(message, report["error"])

    def test_a_list_is_no_key(self):
        lists = np.empty(100, dtype=object)
        lists[:] = [np.arange(2)] * 100
        with self.assertRaisesRegex(tool.InputError, "column 'hits' has a list per row"):
            tool.key_texts(np, lists, "hits", False)

    def test_command_line(self):
        """As a user runs it: CSV with ids as text, the report file, the label, and the exit code."""
        columns = clean(300)
        names = list(columns)
        lines = [",".join(names)] + [",".join([str(row[0]), f"{row[1]:05d}", *(repr(float(v)) for v in row[2:])])
                                     for row in zip(*columns.values())]
        (self.dir / "t.csv").write_text("\n".join(lines) + "\n")
        out = self.dir / "report.json"
        res = subprocess.run([sys.executable, "-B", str(SCRIPT), "--events", str(self.dir / "t.csv"), "--label-column", "label",
                              "--event-column", "id", "--status", "synthetic", "--out", str(out)], capture_output=True, text=True, timeout=300)
        self.assertEqual((res.returncode, res.stderr), (0, "no-problem-found: 0 finding(s), 0 value(s) to check, 0 check(s) not run or not decided\n"),
                         res.stdout)
        self.assertEqual(json.loads(res.stdout), checks.strict_json(out))
        self.assertEqual(json.loads(res.stdout)["status_label"], "synthetic")

    def test_missing_packages(self):
        path = self.table(**clean(50))
        (self.dir / "t.parquet").write_bytes(b"x")
        for package, events in (("numpy", path), ("scipy", path), ("pyarrow", self.dir / "t.parquet")):
            code = ("import sys, runpy; sys.modules[sys.argv.pop(1)] = None; sys.argv = sys.argv[1:]; "
                    "runpy.run_path(sys.argv[0], run_name='__main__')")
            out = self.dir / "report.json"
            res = subprocess.run([sys.executable, "-B", "-c", code, package, str(SCRIPT), "--events", str(events), "--label-column",
                                  "label", "--out", str(out)], capture_output=True, text=True, timeout=300)
            with self.subTest(package=package):
                self.assertEqual((res.returncode, json.loads(res.stdout)["status"]), (3, "missing-dependency"), res.stderr)
                self.assertIn(package, json.loads(res.stdout)["error"])
                self.assertFalse(out.exists())

    def test_same_seed_same_report(self):
        path = self.table(**clean(500))
        first, second = (self.run_tool("--events", path, "--label-column", "label", "--event-column", "id") for _ in range(2))
        self.assertEqual(first, second)


if __name__ == "__main__":
    unittest.main()
