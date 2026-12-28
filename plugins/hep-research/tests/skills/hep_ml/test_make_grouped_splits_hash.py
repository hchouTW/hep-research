"""Splits that do not move: --mode hash and --extend of make_grouped_splits.py, the record `assignment` (I4), input through
the shared reader (I1), and manifests without a new option, which stay byte-identical to those of the version before.

Expected values: the splits of twelve groups were computed with sha256sum and Perl; the digests of UNCHANGED come from the
script at commit e53f68aa4; the scatter of the fractions is the binomial formula."""
import contextlib
import csv
import hashlib
import io
import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
for _folder in (ROOT, ROOT / "skills" / "hep-ml" / "scripts", ROOT / "skills" / "hep-ml" / "assets"):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))
import check_split_integrity  # noqa: E402
import make_grouped_splits as mgs  # noqa: E402
import table_reader  # noqa: E402
from tests.skills.hep_ml import interface_checks as checks  # noqa: E402

try:
    import numpy as np
except ImportError:
    np = None

SCRIPT = ROOT / "skills" / "hep-ml" / "scripts" / "make_grouped_splits.py"
KEYS = ("--id-column", "event", "--group-column", "run")
SPLITS = ("train", "val", "test")

# group, split for 0.6/0.2/0.2, fold of 5, fold of 3; salt "o2"
HAND_COMPUTED = (
    ("1", "train", 1, 2), ("2", "test", 3, 2), ("7", "val", 3, 1), ("007", "train", 3, 1), ("run1", "test", 3, 0),
    ("run2", "train", 3, 0), ("p07", "test", 2, 2), ("2024a", "train", 3, 0), ("42", "test", 3, 1),
    ("1001", "train", 4, 1), ("p\u00e9riode", "test", 2, 0), ('["1", "12"]', "train", 1, 2))


def run_rows(runs, first=0):
    """Rows of whole runs; run r has 1 + r mod 7 events, a time that grows with r, a class and a period."""
    return [{"event": f"e{r}_{i}", "run": f"run{r}", "lumi": str(i % 2), "time": str(100 * r + i),
             "label": "signal" if (r + i) % 3 == 0 else "background", "period": f"P{r % 3}"}
            for r in range(first, first + runs) for i in range(1 + r % 7)]


def write_table(path, rows):
    if path.suffix == ".csv":
        with open(path, "w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    elif path.suffix == ".jsonl":
        path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    elif path.suffix == ".npz":
        np.savez(path, **{name: np.array([r[name] for r in rows]) for name in rows[0]})
    else:
        path.write_text(json.dumps(rows), encoding="utf-8")


def placed(manifest):
    """{ID: split}"""
    return {i: name for name, ids in manifest.items() if name not in check_split_integrity.RESERVED_KEYS for i in ids}


def unchanged_cases():
    """(name, file name, file content or rows, options): invocations that existed before hash mode and --extend."""
    rows = run_rows(40)
    gaps = [{**r, "run": {0: "", 7: "NaN", 11: " none "}.get(k, r["run"])} for k, r in enumerate(rows)]
    dates = [{**r, "time": f"2024-01-{1 + int(r['run'][3:]) % 28:02d}"} for r in rows]
    cased = [{**r, "run": r["run"].upper() if k % 2 else f" {r['run']} "} for k, r in enumerate(rows)]
    numbers = [{"event": k, "run": float(k // 4) if k % 2 else k // 4, "time": k} for k in range(120)]
    index_column = "\n".join([",event,run"] + [f"{k},{r['event']},{r['run']}" for k, r in enumerate(rows)]) + "\n"
    ragged = "event,run\n" + "\n\n".join(f"{r['event']},{r['run']}" for r in rows) + "\nlast\nlong,run1,3\n"
    return [
        ("fractions", "t.csv", rows, KEYS),
        ("seed", "t.csv", rows, (*KEYS, "--seed", "7", "--fractions", "0.5", "0.25", "0.25")),
        ("two splits", "t.csv", rows, (*KEYS, "--fractions", "0.8", "0", "0.2", "--time-column", "time")),
        ("folds", "t.csv", rows, (*KEYS, "--folds", "5", "--label-column", "label")),
        ("temporal", "t.csv", rows, (*KEYS, "--mode", "temporal", "--time-column", "time")),
        ("dates", "t.jsonl", dates, (*KEYS, "--mode", "temporal", "--time-column", "time")),
        ("strata", "t.csv", rows, (*KEYS, "--stratify-column", "period", "--label-column", "label")),
        ("strata in folds", "t.json", rows, (*KEYS, "--stratify-column", "label", "--folds", "4")),
        ("composite", "t.csv", rows, ("--id-column", "event", "--group-column", "run", "lumi", "--seed", "2")),
        ("nulls own group", "t.csv", gaps, (*KEYS, "--null-group-policy", "own-group")),
        ("nulls dropped", "t.json", gaps, (*KEYS, "--null-group-policy", "drop")),
        ("case", "t.csv", cased, (*KEYS, "--case-sensitive")),
        ("case folded", "t.csv", cased, KEYS),
        ("numbers", "t.json", numbers, (*KEYS, "--status", "synthetic")),
        ("pandas index", "t.csv", index_column, KEYS),
        ("blank and ragged lines", "t.csv", ragged, (*KEYS, "--null-group-policy", "own-group")),
        ("other suffix", "t.txt", rows, (*KEYS, "--format", "csv")),
    ]


def run_case(module, file_name, content, options):
    """(exit code, bytes of the manifest, stdout without the output path) of one call of a version of the script."""
    with tempfile.TemporaryDirectory() as td:
        table, out, shown = Path(td) / file_name, Path(td) / "splits.json", io.StringIO()
        if isinstance(content, str):
            table.write_text(content, encoding="utf-8")
        elif table.suffix == ".txt":
            write_table(table.with_suffix(".csv"), content)
            table.with_suffix(".csv").rename(table)
        else:
            write_table(table, content)
        with contextlib.redirect_stdout(shown), contextlib.redirect_stderr(io.StringIO()):
            code = module.main([str(table), "--out", str(out), *options])
        return code, out.read_bytes(), shown.getvalue().replace(str(out), "OUT")


def digest(*parts):
    return hashlib.sha256(b"".join(p if isinstance(p, bytes) else p.encode() for p in parts)).hexdigest()[:16]


# name: digests of the manifest and of stdout, written by the version before
UNCHANGED = {
    "fractions": ("5fda366c4cecdbf4", "906ecf954f8c1bf4"),
    "seed": ("4e8104efda4aa73f", "88114d0ce6b9b072"),
    "two splits": ("34e50bc0f79b901b", "0e947a3e4e5c0c70"),
    "folds": ("397f1a0912d0697f", "7ca196351cb3b542"),
    "temporal": ("fb8a39e372457bca", "9e7e3510900d13b6"),
    "dates": ("34a56b71371e4f59", "a149e66bef80c390"),
    "strata": ("14d6d6cd78542c89", "2d8a7243757a492c"),
    "strata in folds": ("ff8a6eab6a842638", "ba6c11c7ad4d02cc"),
    "composite": ("614e5108698a4cfb", "ad01b02ad936fcd6"),
    "nulls own group": ("f71d1e04424f581d", "ae755e1ded3b7c1c"),
    "nulls dropped": ("c199477604459e93", "219abea827ba02d7"),
    "case": ("dc0d37307f1d1bc2", "3eeace663d5fd41d"),
    "case folded": ("5fda366c4cecdbf4", "906ecf954f8c1bf4"),
    "numbers": ("7fb543fce1f22e5a", "fa35f2d101dec420"),
    "pandas index": ("5fda366c4cecdbf4", "906ecf954f8c1bf4"),
    "blank and ragged lines": ("0af50ca5b6940380", "7f7382c40120c1fc"),
    "other suffix": ("5fda366c4cecdbf4", "906ecf954f8c1bf4"),
}


class SplitCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def split(self, rows, *options, name="splits.json", table="rows.csv", keys=KEYS):
        """(exit code, printed report, manifest or None)"""
        path, out, shown = self.folder / table, self.folder / name, io.StringIO()
        out.unlink(missing_ok=True)
        if isinstance(rows, str):
            path.write_text(rows, encoding="utf-8")
        elif rows is not None:
            write_table(path, rows)
        with contextlib.redirect_stdout(shown), contextlib.redirect_stderr(io.StringIO()):
            code = mgs.main([str(path), "--out", str(out), *keys, *options])
        return code, checks_json(shown.getvalue()), checks.strict_json(out) if out.exists() else None

    def made(self, rows, *options, **where):
        code, report, manifest = self.split(rows, *options, **where)
        self.assertEqual(code, 0, report)
        self.assertEqual(checks.manifest_problems(manifest), [])  # strict split check, record, and the hash rule
        return report, manifest

    def refused(self, pattern, rows, *options, **where):
        code, report, manifest = self.split(rows, *options, **where)
        self.assertEqual((code, report["status"], manifest), (2, "rejected", None), report)
        self.assertIn("status_label", report)
        self.assertRegex(report["error"], pattern)


def checks_json(text):
    def refuse(name):
        raise ValueError(f"{name} is not strict JSON")
    return json.loads(text, parse_constant=refuse)


class UnchangedManifestTests(unittest.TestCase):
    def test_calls_without_a_new_option_give_the_same_bytes_as_before(self):
        for name, file_name, content, options in unchanged_cases():
            with self.subTest(name):
                code, manifest, shown = run_case(mgs, file_name, content, options)
                report = json.loads(shown)
                self.assertEqual((code, "warnings" in report), (0, name in ("pandas index", "blank and ragged lines")))
                if "warnings" in report:  # the one addition: why the shared reader refuses this file
                    del report["warnings"]
                    shown = json.dumps(report, indent=1) + "\n"
                self.assertEqual((digest(manifest), digest(shown)), UNCHANGED[name])
                self.assertNotIn("assignment", json.loads(manifest))


class HashModeTests(SplitCase):
    def test_the_splits_of_twelve_groups_computed_by_hand(self):
        rows = [{"event": f"e{k}", "run": group} for k, (group, *_) in enumerate(HAND_COMPUTED)]
        for place, options in ((1, ()), (3, ("--folds", "3"))):
            manifest = self.made(rows, "--mode", "hash", "--salt", "o2", *options)[1]
            wanted = {f"e{k}": entry[place] if place == 1 else f"fold{entry[place]}" for k, entry in enumerate(HAND_COMPUTED)}
            self.assertEqual(placed(manifest), wanted)
        split_five = mgs._by_hash([g for g, *_ in HAND_COMPUTED], None, 5, "o2")  # fold 0 is empty, so no manifest
        self.assertEqual({g: name for name, gs in split_five.items() for g in gs},
                         {g: f"fold{five}" for g, _, five, _ in HAND_COMPUTED})

    def test_no_old_row_moves_when_runs_come_or_go(self):
        old_rows = run_rows(200)
        for options in ((), ("--folds", "5"), ("--fractions", "0.8", "0.2", "0")):
            before = placed(self.made(old_rows, "--mode", "hash", "--salt", "s", *options)[1])
            for table in (old_rows + run_rows(1, 200), run_rows(7, 1000) + old_rows, old_rows + run_rows(500, 200),
                          old_rows[150:]):
                after = placed(self.made(table, "--mode", "hash", "--salt", "s", *options)[1])
                self.assertEqual(len(after), len(table))
                self.assertEqual({i: after[i] for i in before if i in after}, {i: before[i] for i in before if i in after})
        # the same input moves old rows in the default mode, so the comparison can fail
        before, after = (placed(self.split(t)[2]) for t in (old_rows, old_rows + run_rows(1, 200)))
        self.assertGreater(sum(after[i] != before[i] for i in before), 20)

    def test_the_salt_gives_another_split_and_is_recorded(self):
        rows = run_rows(200)
        report, manifest = self.made(rows, "--mode", "hash")
        self.assertEqual(manifest["assignment"], {
            "mode": "hash", "salt": "hep-ml", "seed": None, "folds": None, "fractions": [0.6, 0.2, 0.2],
            "group_columns": ["run"], "case_sensitive": False, "tool_version": mgs.tool_version()})
        self.assertRegex(manifest["assignment"]["tool_version"], r"^\d+\.\d+\.\d+")
        self.assertEqual(report["defaults_used"], ["--fractions", "--salt"])
        self.assertEqual((report["mode"], report["seed"], report["assignment"]), ("hash", None, manifest["assignment"]))
        other = self.made(rows, "--mode", "hash", "--salt", "b")[1]
        self.assertNotEqual(placed(manifest), placed(other))

    def test_fractions_agree_with_the_request_within_the_scatter_of_the_groups(self):
        rows = [{"event": f"{g}-{i}", "run": str(g)} for g in range(2000) for i in range(1 + g % 9)]
        sizes = [1 + g % 9 for g in range(2000)]
        for options, wanted in (((), dict(zip(SPLITS, (0.6, 0.2, 0.2)))),
                                (("--folds", "5"), {f"fold{k}": 0.2 for k in range(5)})):
            report = self.made(rows, "--mode", "hash", "--salt", "o2", *options)[0]
            for name, fraction in wanted.items():
                entry, scatter = report["splits"][name], math.sqrt(fraction * (1 - fraction))
                self.assertLess(abs(entry["groups"] / 2000 - fraction), 3 * scatter / math.sqrt(2000))
                of_rows = scatter * math.sqrt(sum(n * n for n in sizes)) / sum(sizes)
                self.assertLess(abs(entry["fraction"] - fraction), 3 * of_rows)
                self.assertAlmostEqual(entry["fraction_standard_deviation"], of_rows, places=12)
                self.assertEqual(entry["requested_fraction"], fraction)

    def test_a_group_is_hashed_after_normalization_with_the_recorded_case_rule(self):
        written = [("7", 7.0), ("RunA ", "runa"), ("12", " 12.0")]
        rows = [{"event": f"e{k}{v}", "run": pair[v]} for k, pair in enumerate(written) for v in (0, 1)]
        rows += [{"event": f"f{k}", "run": f"r{k}"} for k in range(30)]
        folded = placed(self.made(rows, "--mode", "hash", table="rows.json")[1])
        self.assertEqual([folded[f"e{k}0"] for k in range(3)], [folded[f"e{k}1"] for k in range(3)])
        kept = self.made(rows, "--mode", "hash", "--case-sensitive", table="rows.json")[1]
        self.assertEqual((kept["groups"]["e10"], kept["assignment"]["case_sensitive"]), ("RunA", True))

    def test_composite_groups_keep_the_order_of_the_columns(self):
        keys = ("--id-column", "event", "--group-column", "run", "lumi")
        manifest = self.made(run_rows(60), "--mode", "hash", keys=keys)[1]
        self.assertEqual(manifest["assignment"]["group_columns"], ["run", "lumi"])
        self.assertEqual(manifest["groups"]["e6_1"], '["run6", "1"]')

    def test_classes_per_fold_are_reported_and_an_empty_class_is_refused(self):
        rows = run_rows(100)
        report = self.made(rows, "--mode", "hash", "--folds", "4", "--label-column", "label")[0]
        totals = {c: sum(s["class_counts"][c] for s in report["splits"].values()) for c in ("signal", "background")}
        self.assertEqual(totals, {c: sum(r["label"] == c for r in rows) for c in totals})
        rare = [{**r, "label": "signal" if r["run"] == "run3" else "background"} for r in rows]
        options = ("--mode", "hash", "--folds", "4", "--label-column", "label")
        self.refused("without events of a class", rare, *options)
        self.made(rare, *options, "--allow-empty-class")

    def test_options_that_do_not_fit_hash_mode_are_refused(self):
        rows = run_rows(60)
        for pattern, options in (
                ("--seed has no effect", ("--seed", "3")), ("--stratify-column does not go", ("--stratify-column", "label")),
                ("non-empty --salt", ("--salt", "")), ("either --folds or --fractions", ("--folds", "3", "--fractions", "1", "0", "0")),
                ("must sum to exactly 1", ("--fractions", "0.7999999", "0.2", "0")), ("at least 2", ("--folds", "1")),
                ("--allow-removed-rows", ("--allow-removed-rows",))):
            self.refused(pattern, rows, "--mode", "hash", *options)
        self.refused("--salt works with --mode hash only", rows, "--salt", "s")
        self.refused("received no group.*--folds", rows[:60], "--mode", "hash", "--folds", "15")
        self.refused("cannot fill", rows[:3], "--mode", "hash")


class ExtensionTests(SplitCase):
    MODES = {"fractions": (), "folds": ("--folds", "5"), "two splits": ("--fractions", "0.7", "0", "0.3"),
             "strata": ("--stratify-column", "period"), "strata in folds": ("--stratify-column", "period", "--folds", "3"),
             "temporal": ("--mode", "temporal", "--time-column", "time")}

    def extended(self, new_table, *options):
        return self.made(new_table, "--extend", str(self.folder / "old.json"), *options)

    def test_no_old_row_moves_and_every_new_row_gets_a_split(self):
        old_rows = run_rows(200)
        for name, options in self.MODES.items():
            before = placed(self.split(old_rows, *options, name="old.json")[2])
            for added_runs in (1, 7, 500):
                with self.subTest(name, added_runs=added_runs):
                    table = run_rows(added_runs, 200) + old_rows
                    report, manifest = self.extended(table, *options)
                    after = placed(manifest)
                    self.assertEqual({i: after[i] for i in before}, before)
                    self.assertEqual(len(after), len(table))
                    self.assertEqual((report["extension"]["groups_kept"], report["extension"]["groups_added"],
                                      report["extension"]["rows_added"]), (200, added_runs, len(table) - len(old_rows)))

    def test_new_runs_restore_the_requested_fractions(self):
        equal = [{"event": f"e{r}_{i}", "run": str(r)} for r in range(700) for i in range(4)]
        self.split(equal[:800], "--fractions", "0.4", "0.3", "0.3", name="old.json")
        report = self.extended(equal, "--seed", "5")[0]
        for name, wanted in zip(SPLITS, (0.6, 0.2, 0.2)):
            self.assertLessEqual(abs(report["splits"][name]["groups"] - wanted * 700), 1)
        self.split(equal[:800], "--folds", "5", name="old.json")
        report = self.extended(equal, "--folds", "5")[0]
        self.assertEqual({s["groups"] for s in report["splits"].values()}, {140})

    def test_a_split_that_is_too_large_already_gets_no_new_group(self):
        equal = [{"event": f"e{r}", "run": str(r)} for r in range(110)]
        self.split(equal[:100], "--fractions", "0.2", "0.4", "0.4", name="old.json")
        report = self.extended(equal)[0]
        self.assertEqual([report["splits"][n]["groups"] for n in SPLITS], [30, 40, 40])

    def test_repeated_extension_by_one_run_follows_the_fractions(self):
        equal = [{"event": f"e{r}", "run": str(r)} for r in range(60)]
        self.split(equal[:20], name="old.json")
        for size in range(21, 61):
            report, manifest = self.extended(equal[:size])
            (self.folder / "old.json").write_text(json.dumps(manifest), encoding="utf-8")
        for name, wanted in zip(SPLITS, (36, 12, 12)):
            self.assertLessEqual(abs(report["splits"][name]["groups"] - wanted), 1)

    def test_a_new_row_of_an_old_run_joins_its_split(self):
        rows = run_rows(30)
        before = placed(self.split(rows, name="old.json")[2])
        after = placed(self.extended([*rows, {**rows[0], "event": "late"}])[1])
        self.assertEqual(after, {**before, "late": before[rows[0]["event"]]})

    def test_temporal_boundaries_hold(self):
        rows = [{"event": f"e{r}_{i}", "run": f"r{r}", "time": str(100 * r + i)} for r in range(10) for i in range(5)]
        options = self.MODES["temporal"]
        self.split(rows, *options, name="old.json")  # runs 0-5 train, 6-7 val, 8-9 test
        later_rows = [{"event": name, "run": name, "time": time} for name, time in
               (("before", "-3"), ("within", "250"), ("gap", "550"), ("begin", "600"), ("inside", "750"), ("after", "5000"))]
        report, manifest = self.extended(rows + later_rows, *options)
        after = placed(manifest)
        self.assertEqual({r["event"]: after[r["event"]] for r in later_rows},
                         {"before": "train", "within": "train", "gap": "train", "begin": "val", "inside": "val", "after": "test"})
        self.assertEqual((manifest["temporal_order"], report["time_ranges_overlap"]), (list(SPLITS), []))
        dated = [{**r, "time": "2024-01-01"} for r in rows + later_rows]
        self.refused("numbers and dates", dated, *options, "--extend", str(self.folder / "old.json"))

    def test_the_record_names_the_old_manifest_and_not_the_mode_hash(self):
        rows = run_rows(30)
        self.split(rows, name="old.json")
        report, manifest = self.extended(run_rows(35), "--seed", "4")
        record = manifest["assignment"]
        self.assertEqual((record["mode"], record["salt"], record["seed"]), ("random-groups", None, 4))
        self.assertEqual(record["extended_from"], checks.sha256_of(self.folder / "old.json"))
        self.assertEqual(report["extension"]["old_manifest_sha256"], record["extended_from"])
        self.assertEqual(report["defaults_used"], ["--mode", "--fractions"])

    def test_rows_that_are_gone_need_a_word(self):
        rows = run_rows(60)
        before = placed(self.split(rows, name="old.json")[2])
        old = ("--extend", str(self.folder / "old.json"))
        self.refused(r"\d+ ID\(s\) of the old manifest", rows[20:], *old)
        report, manifest = self.made(rows[20:], *old, "--allow-removed-rows")
        self.assertEqual(report["extension"]["rows_removed"], 20)
        self.assertEqual(placed(manifest), {i: before[i] for i in placed(manifest)})

    def test_an_old_manifest_of_another_rule_is_refused(self):
        rows = run_rows(60)
        old = ("--extend", str(self.folder / "old.json"))
        timed = ("--mode", "temporal", "--time-column", "time")
        self.split(rows, name="old.json")
        self.refused("not needed with --mode hash", rows, *old, "--mode", "hash")
        self.refused("made with --mode random-groups, not temporal", rows, *old, *timed)
        self.refused("has the splits", rows, *old, "--folds", "3")
        self.refused("has the splits", rows, *old, "--fractions", "0.5", "0.5", "0")
        moved = [{**rows[0], "run": "elsewhere"}, *rows[1:]]
        self.refused("another group than in the old", moved, *old)
        self.refused("another group than in the old", rows, *old, keys=("--id-column", "event", "--group-column", "run", "lumi"))
        self.split(rows, "--mode", "hash", "--salt", "abc", name="old.json")
        self.refused("--salt 'abc'", rows, *old)
        self.split(rows, *timed, name="old.json")
        self.refused("made with --mode temporal, not random-groups", rows, *old)
        extended = self.made(run_rows(61), *old, *timed, name="second.json")[1]
        again = ("--extend", str(self.folder / "second.json"), *timed)
        self.assertEqual(extended["assignment"]["mode"], "temporal")
        self.refused("case_sensitive", run_rows(61), *again, "--case-sensitive")

    def test_an_unsound_old_manifest_is_refused(self):
        rows = run_rows(60)
        good = self.split(rows, name="old.json")[2]
        first, other = good["train"][0], good["val"][0]
        broken = {
            "overlaps_between_splits": {**good, "val": [*good["val"], first]},
            "duplicates_within_split": {**good, "train": [*good["train"], first]},
            "group_leakage": {**good, "groups": {**good["groups"], other: good["groups"][first]}},
            "without a group": {**good, "groups": {}},
            "must be a list of IDs": {**good, "assignmnt": {}},
            "is a JSON object": [good],
            "must be an object": {**good, "assignment": []},
            "need at least two splits": {}}
        for pattern, content in broken.items():
            with self.subTest(pattern):
                (self.folder / "old.json").write_text(json.dumps(content), encoding="utf-8")
                self.refused(pattern, rows, "--extend", str(self.folder / "old.json"))
        (self.folder / "old.json").write_text("{", encoding="utf-8")
        self.refused("cannot use", rows, "--extend", str(self.folder / "old.json"))
        self.refused("cannot use", rows, "--extend", str(self.folder / "absent.json"))


class InputFormatTests(SplitCase):
    def test_null_groups_follow_the_policy_whatever_the_format_writes_for_them(self):
        rows = run_rows(30)
        places = (0, 7, 11)

        def with_nulls(value):
            return [{**r, "run": value} if k in places else r for k, r in enumerate(rows)]
        kinds = {"rows.csv": ("", "nan"), "rows.json": (None, "", "nan"), "rows.jsonl": (None,)}
        if np is not None:
            kinds["rows.npz"] = ("", "nan")
        for policy in ("own-group", "drop"):
            for options in (("--mode", "hash"), ()):
                results = []
                for table, values in kinds.items():
                    for value in values:
                        with self.subTest(table, value=value, policy=policy):
                            self.refused("--null-group-policy", with_nulls(value), *options, table=table)
                            report, manifest = self.made(with_nulls(value), *options, "--null-group-policy", policy, table=table)
                            self.assertEqual(report["null_groups"]["null_group_rows"], 3)
                            results.append(manifest)
                self.assertTrue(all(m == results[0] for m in results))
                lost = {rows[k]["event"] for k in places}
                self.assertEqual(lost & set(results[0]["groups"]), lost if policy == "own-group" else set())

    def test_parquet_and_root_cells_with_none_for_a_null(self):
        """The reader of lane O1 is replaced by its interface: read_cells gives None for a null, tree goes to ROOT only."""
        rows = [{**r, "run": None if k in (0, 7) else k // 5} for k, r in enumerate(run_rows(30))]
        expected = self.made(rows, "--mode", "hash", "--null-group-policy", "own-group", table="rows.json")[1]
        for table, options in (("rows.parquet", ()), ("rows.root", ("--tree", "events"))):
            trees = []

            def columns_of(path, *, tree=None):
                trees.append(tree)
                return list(rows[0])

            def cells_of(path, columns=None, *, tree=None):
                trees.append(tree)
                return {c: [r[c] for r in rows] for c in columns}
            with mock.patch.object(table_reader, "table_columns", columns_of), \
                    mock.patch.object(table_reader, "read_cells", cells_of):
                manifest = self.made(None, "--mode", "hash", "--null-group-policy", "own-group", *options, table=table)[1]
                self.refused("--null-group-policy", None, "--mode", "hash", *options, table=table)
            self.assertEqual(manifest, expected)
            self.assertEqual(set(trees), {"events" if options else None})

    @unittest.skipIf(np is None, "NumPy is not installed")
    def test_arrays_keep_integers_and_text_as_stored(self):
        large = 2 ** 53
        runs = [large, large + 1] + [k // 2 for k in range(58)]
        np.savez(self.folder / "rows.npz", event=np.arange(60), run=np.array(runs), unused=np.zeros((60, 3)))
        manifest = self.made(None, "--mode", "hash", table="rows.npz")[1]
        self.assertEqual([manifest["groups"][i] for i in ("0", "1", "2")], ["9007199254740992", "9007199254740993", "0"])
        self.refused("no column 'lumi'", None, keys=("--id-column", "event", "--group-column", "lumi"), table="rows.npz")
        self.refused("booleans, lists", None, keys=("--id-column", "event", "--group-column", "unused"), table="rows.npz")

    def test_a_csv_file_the_shared_reader_refuses_gives_a_warning_or_a_refusal(self):
        table = "event,run\n" + "\n".join(f"{r['event']},{r['run']}" for r in run_rows(30)) + "\n\nlast,run3\n"
        code, report, manifest = self.split(table, name="old.json")
        self.assertEqual((code, len(report["warnings"])), (0, 1))
        self.assertRegex(report["warnings"][0], "blank line")
        self.assertIn("last", manifest["groups"])
        self.refused("blank line", table, "--mode", "hash")
        self.refused("blank line", table, "--extend", str(self.folder / "old.json"))

    def test_formats_and_trees_that_do_not_fit(self):
        rows = run_rows(30)
        self.refused("--tree applies to ROOT", rows, "--tree", "events")
        self.refused("suffix .npz", rows, "--format", "npz")
        write_table(self.folder / "rows.csv", rows)
        (self.folder / "rows.csv").rename(self.folder / "rows.txt")
        self.refused("suffix .csv", None, "--format", "csv", "--mode", "hash", table="rows.txt")
        self.refused("the table has no rows", "event,run\n", "--mode", "hash")

    def test_csv_needs_the_standard_library_only(self):
        write_table(self.folder / "rows.csv", run_rows(30))
        (self.folder / "rows.npz").write_bytes(b"")
        block = ("import runpy, sys; sys.modules['numpy'] = None; sys.argv = sys.argv[1:]; "
                 "runpy.run_path(sys.argv[0], run_name='__main__')")
        for table, code, status in (("rows.csv", 0, "ok"), ("rows.npz", 3, "missing-dependency")):
            out = self.folder / f"{table}.json"
            result = subprocess.run([sys.executable, "-B", "-c", block, str(SCRIPT), str(self.folder / table), *KEYS,
                                     "--mode", "hash", "--out", str(out)], capture_output=True, text=True, timeout=300)
            self.assertEqual((result.returncode, checks_json(result.stdout)["status"]), (code, status), result.stderr)
            self.assertEqual((out.exists(), result.stderr), (code == 0, ""))
        self.assertRegex(checks_json(result.stdout)["install"], "numpy")


class CheckerTests(unittest.TestCase):
    def test_the_record_must_be_an_object_also_when_it_is_empty(self):
        splits = {"train": ["a"], "test": ["b"], "groups": {"a": "1", "b": "2"}}
        for record in ([], "", 0, False, "hash", ["hash"]):
            with self.assertRaisesRegex(ValueError, "assignment"):
                check_split_integrity.check({**splits, "assignment": record})
        for record in ({}, None, {"mode": "hash"}):
            self.assertTrue(check_split_integrity.check({**splits, "assignment": record}, strict=True)["passed"])

    def test_split_manifest_fixture(self):
        """The split manifest this lane writes (I4)."""
        manifest = checks.strict_json(checks.FIXTURES / "split_manifest_hash.json")
        self.assertEqual(checks.manifest_problems(manifest), [])


if __name__ == "__main__":
    unittest.main()
