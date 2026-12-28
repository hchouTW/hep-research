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


def linear_split_test(Xr, wr, gr, Xt, wt, gt, *, alpha, seed, classifier="logistic", pairs="all", same_group_kind=True):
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

    def test_clean_features(self):
        """A real peak in a smooth spectrum, also rounded or in float32, counts, charges and flags are no sentinels."""
        rng = np.random.default_rng(4)
        n = 20000
        peak = np.where(rng.random(n) < 0.3, rng.normal(91.2, 2.5, n), 40 + rng.exponential(40, n))
        cases = {"peak": peak, "float32": peak.astype("float32"), "rounded": np.round(peak / 0.25) * 0.25,
                 "rounded finer": np.round(peak, 1), "whole numbers": np.round(peak), "counts": rng.poisson(1.2, n),
                 "steep counts": rng.geometric(0.9, n) - 1, "charge": rng.choice([-1, 1], n), "charge with 0": rng.choice([-1, 0, 1], n),
                 "rare flag": rng.random(n) < 0.002, "codes": rng.choice([11, 13, 211, 2212], n), "phi": rng.uniform(-np.pi, np.pi, n),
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
        for i in range(1990):
            manifest[f"fold{columns['run'][i] % 3}"].append(f"{i}.0" if i % 2 else i)
        path = self.dir / "splits.json"
        path.write_text(json.dumps(manifest))
        options = (*self.ONLY, "--group-column", "run", "--event-column", "id", "--ignore-columns", "part", "--split-manifest", path)
        report = self.run_tool("--events", self.table(**columns), *options, code=0)
        record = report["checks"]["split"]
        self.assertEqual((record["rows_without_split"], [t["split"] for t in record["tests"]]), (10, ["fold0", "fold1", "fold2"]))
        self.assertAlmostEqual(record["alpha_per_test"], 0.05 / 3)
        self.assertEqual({c.kwargs["alpha"] for c in self.split_test.call_args_list}, {0.05 / 3})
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
        paths = [self.table(f"{p}.npz", **{k: v[process_names == p] for k, v in columns.items()}) for p in ("top", "qcd")]
        report = self.run_tool("--events", *paths, *self.ONLY, "--ignore-columns", "file,run", code=0)
        self.assertEqual((report["rows"], report["checks"]["source"]["status"]), (2000, "reported-only"))

    def test_a_source_that_is_the_group(self):
        columns = self.sources()
        report = self.run_tool("--events", self.table(**columns), *self.ONLY, "--group-column", "file", "--source-column", "file",
                               "--process-column", "process", "--ignore-columns", "run", code=3)
        self.assertEqual((report["verdict"], report["not_run"]), ("inconclusive", [{"check": "source", "reason": "source-is-the-group"}]))

    def test_one_file_per_process(self):
        columns = self.sources(shift=3.0)
        columns["file"] = columns["process"]
        report = self.run_tool("--events", self.table(**columns), *self.ONLY, "--group-column", "run", "--source-column", "file",
                               "--process-column", "process", code=0)
        self.assertEqual(report["checks"]["source"]["tests"], [])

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
        }
        for message, arguments in cases.items():
            with self.subTest(message=message):
                report = self.run_tool(*arguments, code=2)
                self.assertEqual(report["status"], "rejected")
                self.assertIn(message, report["error"])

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
        self.assertEqual((res.returncode, res.stderr), (0, ""), res.stdout)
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
