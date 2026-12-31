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


def refused_cases():
    """The same for invocations that were refused already."""
    rows = run_rows(12)
    gaps = [{**r, "run": ""} if k < 2 else r for k, r in enumerate(rows)]
    timed = (*KEYS, "--mode", "temporal")
    return [
        ("null group", "t.csv", gaps, KEYS),
        ("missing column", "t.csv", rows, ("--id-column", "event", "--group-column", "sector")),
        ("missing column in JSON", "t.json", rows, ("--id-column", "number", "--group-column", "run")),
        ("repeated ID", "t.csv", [*rows, rows[0]], KEYS),
        ("no rows", "t.csv", "event,run\n", KEYS),
        ("no JSON", "t.json", "{", KEYS),
        ("sum of the fractions", "t.csv", rows, (*KEYS, "--fractions", "0.6", "0.6", "0.2")),
        ("one split", "t.csv", rows, (*KEYS, "--fractions", "1", "0", "0")),
        ("one fold", "t.csv", rows, (*KEYS, "--folds", "1")),
        ("too many folds", "t.csv", rows, (*KEYS, "--folds", "20")),
        ("temporal without times", "t.csv", rows, timed),
        ("temporal folds", "t.csv", rows, (*timed, "--time-column", "time", "--folds", "3")),
        ("temporal strata", "t.csv", rows, (*timed, "--time-column", "time", "--stratify-column", "period")),
        ("text as time", "t.csv", rows, (*timed, "--time-column", "label")),
        ("empty class", "t.csv", [{**r, "label": "s" if r["run"] == "run3" else "b"} for r in rows], (*KEYS, "--label-column", "label")),
        ("flag as group", "t.json", [{**r, "run": True} for r in rows], KEYS)]


def run_case(module, file_name, content, options):
    """(exit code, bytes of the manifest, stdout without the paths) of one call of a version of the script."""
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
        return code, out.read_bytes() if out.exists() else b"", without_paths(shown.getvalue(), table, out)


def without_paths(text, table, out):
    """JSON text with OUT and TABLE for the two paths, also where JSON writes their characters as \\uXXXX."""
    for path, name in ((out, "OUT"), (table, "TABLE")):
        for form in (json.dumps(str(path))[1:-1], str(path)):
            text = text.replace(form, name)
    return text


def as_before(text):
    """Stdout without the additions: `warnings` for a CSV file the shared reader refuses, `status_label` of a refusal, and
    the mode hash in the refusal of temporal folds, and the record `assignment`."""
    report = json.loads(text.replace("--mode random-groups or hash only", "--mode random-groups only"))
    if report["status"] == "ok":
        return json.dumps({k: v for k, v in report.items() if k not in ("warnings", "assignment")}, indent=1) + "\n"
    return json.dumps({k: v for k, v in report.items() if k != "status_label"}) + "\n"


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

# name: digest of stdout, written by the version before
REFUSED = {
    "null group": "2636d261d8fcdb80",
    "missing column": "69a7b26d7c24c5fb",
    "missing column in JSON": "0348864cf4059039",
    "repeated ID": "b7909b694587eaa9",
    "no rows": "7ddf7a05c80fe422",
    "no JSON": "d74112d0a2239c9c",
    "sum of the fractions": "aa61380c510cdf15",
    "one split": "b0e9d5943b789d15",
    "one fold": "158ae720e7681f49",
    "too many folds": "33865f2b7b3abcde",
    "temporal without times": "808923e11797e701",
    "temporal folds": "bfc3d820b7811f19",
    "temporal strata": "9082b904640cfccd",
    "text as time": "c1274882dc105f6e",
    "empty class": "63bd023f1ca0a847",
    "flag as group": "6d793425bef6c90f",
}
CHECKER_REPORTS = "02f76cdf227f9652"  # digest of ten reports of check_split_integrity.py, written by the version before
# the long options of the version before; every prefix that named one of them must still do so
EARLIER_OPTIONS = ("--id-column", "--group-column", "--time-column", "--label-column", "--allow-empty-class", "--stratify-column",
                   "--mode", "--fractions", "--folds", "--seed", "--null-group-policy", "--case-sensitive", "--format", "--status",
                   "--out", "--help")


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
    def test_calls_without_a_new_option_add_the_record_only(self):
        """Without the record "assignment" the manifest and the report have the bytes of the version before."""
        for name, file_name, content, options in unchanged_cases():
            with self.subTest(name):
                code, manifest, shown = run_case(mgs, file_name, content, options)
                warned = "warnings" in json.loads(shown)
                self.assertEqual((code, warned), (0, name == "blank and ragged lines"))
                split, report = json.loads(manifest), json.loads(shown)
                if not warned:
                    self.assertEqual(shown, json.dumps(report, indent=1) + "\n")
                record = split.pop("assignment")
                self.assertEqual((report["assignment"], record["case_sensitive"]), (record, "--case-sensitive" in options))
                self.assertEqual((digest(json.dumps(split, indent=1) + "\n"), digest(as_before(shown))), UNCHANGED[name])

    def test_refused_calls_differ_by_the_status_label_only(self):
        for name, file_name, content, options in refused_cases():
            with self.subTest(name):
                code, manifest, shown = run_case(mgs, file_name, content, options)
                self.assertEqual((code, manifest, json.loads(shown)["status_label"]), (2, b"", "unvalidated"))
                self.assertEqual(digest(as_before(shown)), REFUSED[name])

    def test_only_the_paths_are_taken_out_of_the_text(self):
        for folder in ("/tmp/plain", "/tmp/hep \u6e2c\u8a66 paths"):
            table, out = Path(folder) / "t.csv", Path(folder) / "splits.json"
            for ascii_only in (True, False):
                with self.subTest(folder, ascii_only=ascii_only):
                    shown = json.dumps({"out": str(out), "error": f"{table}: no rows in \u6e2c.csv"}, ensure_ascii=ascii_only)
                    self.assertEqual(json.loads(without_paths(shown, table, out)), {"out": "OUT", "error": "TABLE: no rows in \u6e2c.csv"})

    def test_every_earlier_abbreviation_still_names_its_option(self):
        parser = mgs.build_parser()
        checked = 0
        for option in EARLIER_OPTIONS:
            for end in range(3, len(option) + 1):
                prefix = option[:end]
                if [o for o in EARLIER_OPTIONS if o.startswith(prefix)] != [option] or option == "--help":
                    continue
                values = {"--fractions": ["0.5", "0.3", "0.2"], "--mode": ["temporal"], "--folds": ["3"], "--seed": ["4"],
                          "--format": ["json"], "--status": ["synthetic"], "--null-group-policy": ["drop"],
                          "--allow-empty-class": [], "--case-sensitive": []}.get(option, ["value"])
                required = [x for o in ("--id-column", "--group-column", "--out") for x in (o, "first")]
                with self.subTest(prefix), contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(vars(parser.parse_args(["t.csv", *required, prefix, *values])),
                                     vars(parser.parse_args(["t.csv", *required, option, *values])))
                checked += 1
        self.assertGreater(checked, 100)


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

    def test_few_or_unequal_groups_give_a_warning(self):
        """The standard deviation of a fraction f is sqrt(f (1 - f) sum n^2) / sum n; the limit is a quarter of f. For equal
        groups and f = 0.2 that is 64 groups."""
        def equal(count, large=1):
            return [{"event": f"e{g}_{i}", "run": str(g)} for g in range(count) for i in range(large if g == 0 else 1)]
        for rows, warned in ((equal(63), True), (equal(65), False), (equal(300), False), (equal(300, 60), True)):
            report = self.made(rows, "--mode", "hash")[0]
            self.assertEqual(any("uncertain" in w for w in report.get("warnings", [])), warned, len(rows))
        self.assertIn("['val', 'test']", self.made(equal(63), "--mode", "hash")[0]["warnings"][0])
        self.assertNotIn("warnings", self.split(equal(20))[1])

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
                ("--drop-removed-rows", ("--drop-removed-rows",))):
            self.refused(pattern, rows, "--mode", "hash", *options)
        self.refused("--salt works with --mode hash only", rows, "--salt", "s")
        self.refused("received no group.*--folds", rows[:60], "--mode", "hash", "--folds", "15")
        self.refused("cannot fill", rows[:3], "--mode", "hash")


class ExtensionTests(SplitCase):
    MODES = {"fractions": (), "folds": ("--folds", "5"), "two splits": ("--fractions", "0.7", "0", "0.3"),
             "strata": ("--stratify-column", "period"), "strata in folds": ("--stratify-column", "period", "--folds", "3"),
             "temporal": ("--mode", "temporal", "--time-column", "time")}

    def without_record(self, name="old.json"):
        """The manifest as an earlier version wrote it."""
        path = self.folder / name
        manifest = json.loads(path.read_text(encoding="utf-8"))
        del manifest["assignment"]
        path.write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")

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
        report = self.extended(equal, "--seed", "5", "--fractions", "0.6", "0.2", "0.2")[0]
        for name, wanted in zip(SPLITS, (0.6, 0.2, 0.2)):
            self.assertLessEqual(abs(report["splits"][name]["groups"] - wanted * 700), 1)
        self.split(equal[:800], "--folds", "5", name="old.json")
        report = self.extended(equal, "--folds", "5")[0]
        self.assertEqual({s["groups"] for s in report["splits"].values()}, {140})

    def test_unequal_old_folds_are_filled_up(self):
        """Old folds of 100, 10 and 10 rows and 18 new groups of 10 rows: 100 rows in each fold."""
        def group(name, size):
            return [{"event": f"{name}_{i}", "run": name} for i in range(size)]
        rows = [*group("a", 100), *group("b", 10), *group("c", 10)]
        old = {"fold0": [r["event"] for r in rows[:100]], "fold1": [r["event"] for r in rows[100:110]],
               "fold2": [r["event"] for r in rows[110:]], "groups": {r["event"]: r["run"] for r in rows}}
        (self.folder / "old.json").write_text(json.dumps(old), encoding="utf-8")
        report = self.extended([*rows, *(r for g in range(18) for r in group(f"late{g}", 10))], "--folds", "3")[0]
        self.assertEqual([report["splits"][f"fold{k}"]["rows"] for k in range(3)], [100, 100, 100])

    def test_each_stratum_is_filled_up_on_its_own(self):
        """Old fractions 0.4/0.3/0.3, new ones 0.6/0.2/0.2: every stratum reaches the new fractions within one group."""
        rows = [{"event": f"e{r}_{i}", "run": str(r), "period": "P1" if r % 4 == 0 else "P2"} for r in range(800) for i in range(3)]
        strata = ("--stratify-column", "period")
        self.split(rows[:1200], *strata, "--fractions", "0.4", "0.3", "0.3", name="old.json")
        report = self.extended(rows, *strata, "--fractions", "0.6", "0.2", "0.2")[0]
        for stratum, groups in (("p1", 200), ("p2", 600)):
            for name, wanted in zip(SPLITS, (0.6, 0.2, 0.2)):
                self.assertLessEqual(abs(report["strata"][stratum]["splits"][name] / 3 - wanted * groups), 1, (stratum, name))
        self.split(rows[:1200], *strata, "--folds", "4", name="old.json")
        report = self.extended(rows, *strata, "--folds", "4")[0]
        self.assertEqual([set(report["strata"][s]["splits"].values()) for s in ("p1", "p2")], [{150}, {450}])

    def test_fractions_and_folds_come_from_the_old_record(self):
        equal = [{"event": f"e{r}", "run": str(r)} for r in range(140)]
        chosen = ("--fractions", "0.8", "0.1", "0.1")
        self.split(equal[:100], *chosen, name="legacy.json")
        taken = self.made(equal, "--extend", str(self.folder / "legacy.json"))[0]
        self.assertEqual((taken["assignment"]["fractions"], taken["taken_from_old_manifest"]), ([0.8, 0.1, 0.1], ["--fractions"]))
        self.without_record("legacy.json")
        first = self.made(equal[:120], *chosen, "--extend", str(self.folder / "legacy.json"), name="old.json")[0]
        self.assertNotIn("warnings", first)
        report, manifest = self.extended(equal)
        self.assertEqual([report["splits"][n]["groups"] for n in SPLITS], [112, 14, 14])
        self.assertEqual(manifest["assignment"]["fractions"], [0.8, 0.1, 0.1])
        self.assertEqual((report["taken_from_old_manifest"], report["defaults_used"]), (["--fractions"], ["--mode", "--seed"]))
        self.assertNotIn("warnings", report)
        report = self.extended(equal, "--fractions", "0.6", "0.2", "0.2")[0]  # an explicit value wins and is reported
        self.assertEqual(report["assignment"]["fractions"], [0.6, 0.2, 0.2])
        self.assertRegex(" ".join(report["warnings"]), r"made with fractions \[0.8, 0.1, 0.1\]")
        report = self.made(equal, "--extend", str(self.folder / "legacy.json"))[0]  # no record: the default, with a warning
        self.assertRegex(" ".join(report["warnings"]), "no record of its fractions.*0.6 0.2 0.2")
        self.assertEqual((report["assignment"]["fractions"], report["defaults_used"]), ([0.6, 0.2, 0.2], ["--mode", "--seed", "--fractions"]))
        self.split(equal[:100], "--folds", "4", name="legacy.json")
        self.without_record("legacy.json")
        self.made(equal[:120], "--folds", "4", "--extend", str(self.folder / "legacy.json"), name="old.json")
        report = self.extended(equal)[0]
        self.assertEqual((report["folds"], report["taken_from_old_manifest"]), (4, ["--folds"]))
        self.assertEqual({entry["groups"] for entry in report["splits"].values()}, {35})
        self.refused("has the splits", equal, *chosen, "--extend", str(self.folder / "old.json"))

    def test_a_hash_manifest_is_extended_by_its_own_rule(self):
        rows = run_rows(200)
        for options in (("--folds", "3"), ("--fractions", "0.5", "0.3", "0.2")):
            self.made(rows[:300], "--mode", "hash", "--salt", "abc", *options, name="old.json")
            anew = self.made(rows, "--mode", "hash", "--salt", "abc", *options)[1]
            report, manifest = self.extended(rows, "--mode", "hash")
            self.assertEqual(manifest["assignment"].pop("extended_from"), checks.sha256_of(self.folder / "old.json"))
            self.assertEqual(manifest, anew)
            self.assertEqual(report["taken_from_old_manifest"], [options[0], "--salt"])
            for other in (("--salt", "b"), ("--fractions", "0.4", "0.4", "0.2"), ("--folds", "3", "--salt", "b")):
                self.refused("--extend: (with --mode hash|the old manifest has the splits)", rows, "--mode", "hash", *other,
                             "--extend", str(self.folder / "old.json"))

    def test_a_split_that_is_too_large_already_gets_no_new_group(self):
        equal = [{"event": f"e{r}", "run": str(r)} for r in range(110)]
        self.split(equal[:100], "--fractions", "0.2", "0.4", "0.4", name="old.json")
        report = self.extended(equal, "--fractions", "0.6", "0.2", "0.2")[0]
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
        self.assertNotIn("warnings", report)
        self.without_record()
        self.assertNotIn("warnings", self.extended(rows + later_rows, *options)[0])  # the fractions only name the splits here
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
        self.assertEqual((report["defaults_used"], report["taken_from_old_manifest"]), (["--mode"], ["--fractions"]))
        self.without_record()
        report = self.extended(run_rows(35), "--seed", "4")[0]
        self.assertEqual((report["defaults_used"], report["taken_from_old_manifest"]), (["--mode", "--fractions"], []))

    def test_rows_that_are_gone_need_a_word(self):
        rows = run_rows(60)
        before = placed(self.split(rows, name="old.json")[2])
        old = ("--extend", str(self.folder / "old.json"))
        self.refused(r"\d+ ID\(s\) of the old manifest", rows[20:], *old)
        report, manifest = self.made(rows[20:], *old, "--drop-removed-rows")
        self.assertEqual(report["extension"]["rows_removed"], 20)
        self.assertEqual(placed(manifest), {i: before[i] for i in placed(manifest)})

    def test_an_old_manifest_of_another_rule_is_refused(self):
        rows = run_rows(60)
        old = ("--extend", str(self.folder / "old.json"))
        timed = ("--mode", "temporal", "--time-column", "time")
        self.split(rows, name="old.json")
        self.refused("made with --mode random-groups, not hash", rows, *old, "--mode", "hash")
        self.refused("made with --mode random-groups, not temporal", rows, *old, *timed)
        self.refused("has the splits", rows, *old, "--folds", "3")
        self.refused("has the splits", rows, *old, "--fractions", "0.5", "0.5", "0")
        moved = [{**rows[0], "run": "elsewhere"}, *rows[1:]]
        self.refused("another group than in the old", moved, *old)
        composite = ("--id-column", "event", "--group-column", "run", "lumi")
        self.refused(r"has group_columns \['run'\]", rows, *old, keys=composite)
        self.without_record()
        self.refused("another group than in the old", rows, *old, keys=composite)
        self.split(rows, "--mode", "hash", "--salt", "abc", name="old.json")
        self.refused("add --mode hash, which takes the salt", rows, *old)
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
            "record: unknown mode 'banana'": {**good, "assignment": {"mode": "banana"}},
            "fractions 'half'": {**good, "assignment": {"mode": "random-groups", "folds": None, "fractions": "half"}},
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
            self.assertEqual((out.exists(), "Traceback" in result.stderr), (code == 0, False))
        self.assertRegex(checks_json(result.stdout)["install"], "numpy")


class CheckerTests(SplitCase):
    """check_split_integrity.py verifies the record of a hash manifest (I4, version 3)."""

    def verdict(self, manifest, *options):
        """(exit code, report) of the check as a program; the text output must agree with the report."""
        path = self.folder / "checked.json"
        path.write_text(json.dumps(manifest), encoding="utf-8")
        command = [sys.executable, "-I", "-B", str(SCRIPT.with_name("check_split_integrity.py")), str(path), *options]
        shown = subprocess.run([*command, "--json"], capture_output=True, text=True, timeout=300)
        text = subprocess.run(command, capture_output=True, text=True, timeout=300)
        self.assertEqual((text.returncode, shown.stderr, text.stderr), (shown.returncode, "", ""))
        self.assertEqual("FAIL  assignment record" in text.stdout,
                         bool(checks_json(shown.stdout).get("assignment_check", {}).get("problems")))
        return shown.returncode, checks_json(shown.stdout)

    def test_manifests_that_follow_their_rule_pass(self):
        rows = run_rows(80)
        cased = [{**r, "run": r["run"].upper() if int(r["run"][3:]) % 2 else r["run"]} for r in rows]
        lanes = ("--id-column", "event", "--group-column", "run", "lumi")
        made = [self.made(rows, "--mode", "hash", "--folds", "5")[1], self.made(rows, "--mode", "hash")[1],
                self.made(cased, "--mode", "hash", "--case-sensitive")[1], self.made(rows, "--mode", "hash", keys=lanes)[1]]
        self.made(rows[:200], "--mode", "hash", name="old.json")
        old = ("--extend", str(self.folder / "old.json"))
        made.append(self.made(rows, "--mode", "hash", *old)[1])
        for manifest in made:
            code, report = self.verdict(manifest, "--strict")
            self.assertEqual((code, report["assignment_check"]), (0, {
                "mode": "hash", "verified": True, "problems": [], "groups_in_wrong_split": 0, "first_groups": []}))
        self.split(rows[:200], name="old.json")
        code, report = self.verdict(self.made(rows, *old)[1], "--strict")
        self.assertEqual((code, report["assignment_check"]["mode"], report["assignment_check"]["verified"]), (0, "random-groups", False))

    def test_rejected_input_carries_the_status_label(self):
        path = self.folder / "damaged.json"
        for content in ("{", "[]", '{"train": 3}'):
            path.write_text(content)
            shown = subprocess.run([sys.executable, "-I", "-B", str(SCRIPT.with_name("check_split_integrity.py")), str(path), "--status", "synthetic"],
                                   capture_output=True, text=True, timeout=300)
            report = json.loads(shown.stdout)
            self.assertEqual((shown.returncode, report["status"], report["status_label"]), (2, "rejected", "synthetic"), content)

    def test_ids_without_a_group_are_not_called_verified(self):
        good = self.made(run_rows(80), "--mode", "hash")[1]
        lost = good["train"][:3]
        for groups, count in (({i: g for i, g in good["groups"].items() if i not in lost}, 3), ({**good["groups"], lost[0]: None}, 1),
                              ({}, len(good["groups"]))):
            code, report = self.verdict({**good, "groups": groups})
            found = report["assignment_check"]
            self.assertEqual((code, report["status"], found["verified"], found["ids_without_group"], found["problems"]),
                             (3, "incomplete", False, count, []))
            text = check_split_integrity._format(report)
            self.assertIn(f"{count} ID(s) have no group", text)
            self.assertNotIn("every group is in the split", text)

    def test_the_case_rule_of_the_record_holds_for_the_leakage_check(self):
        """Run3 and run3 are two groups of a manifest made with --case-sensitive. Without the record they are one, which leaks."""
        rows = [{**r, "run": r["run"].upper() if i % 2 else r["run"]} for i, r in enumerate(run_rows(60))]
        manifest = self.made(rows, "--mode", "hash", "--case-sensitive")[1]
        code, report = self.verdict(manifest, "--strict")
        self.assertEqual((code, report["group_leakage"], report["normalization"]),
                         (0, {}, {"strip_whitespace": True, "case_sensitive": True, "case_sensitive_from": "assignment"}))
        record = manifest.pop("assignment")
        self.assertEqual(self.verdict(manifest, "--strict")[1]["failure_kind"], ["leakage"])
        folded = self.made(rows, "--mode", "hash")[1]  # a real leak is still found under a record with the folding rule
        self.assertFalse(folded["assignment"]["case_sensitive"])
        self.assertIn("leakage", self.verdict({**manifest, "assignment": {**record, "case_sensitive": False}}, "--strict")[1]["failure_kind"])
        places = [i for i in manifest["train"] if sum(manifest["groups"][j] == manifest["groups"][i] for j in manifest["train"]) > 1]
        moved = {**manifest, "assignment": record, "train": [i for i in manifest["train"] if i != places[0]], "test": [*manifest["test"], places[0]]}
        self.assertIn("leakage", self.verdict(moved, "--strict")[1]["failure_kind"])
        for useless in ({"mode": "banana", "case_sensitive": True}, {"mode": "hash", "case_sensitive": "yes"}):
            self.assertIn("leakage", self.verdict({**manifest, "assignment": useless})[1]["failure_kind"])

    def test_manifests_that_do_not_follow_their_rule_fail(self):
        good = self.made(run_rows(200), "--mode", "hash", "--salt", "s")[1]
        record = good["assignment"]
        lost = good["groups"][good["train"][0]]
        members = [i for i in good["train"] if good["groups"][i] == lost]
        exchanged = {**good, "train": good["test"], "test": good["train"]}
        one_moved = {**good, "train": [i for i in good["train"] if i not in members], "val": good["val"] + members}
        for manifest in (exchanged, one_moved, {**good, "assignment": {**record, "salt": "t"}}):
            for options in ((), ("--strict",)):
                code, report = self.verdict(manifest, *options)
                self.assertEqual((code, report["status"], report["failure_kind"]), (1, "failed", ["assignment-rule"]))
                found = report["assignment_check"]
                self.assertEqual(len(found["first_groups"]), min(10, found["groups_in_wrong_split"]))
                if manifest is exchanged:
                    moved = {good["groups"][i] for i in good["train"] + good["test"]}
                    self.assertEqual(found["groups_in_wrong_split"], len(moved))
                if manifest is one_moved:
                    self.assertEqual(found["first_groups"], [{"group": lost, "split": "val", "split_by_rule": "train"}])

    def test_unusable_records_fail(self):
        good = self.made(run_rows(80), "--mode", "hash")[1]
        record = good["assignment"]
        wrong = [("unknown mode 'banana'", {**record, "mode": "banana"}), ("unknown mode 'banana'", {"mode": "banana", "folds": -3}),
                 ("unknown mode None", {}), ("unknown mode", {**record, "mode": ["hash"]}), ("salt", {**record, "salt": None}),
                 ("case_sensitive", {**record, "case_sensitive": "no"}), ("either folds or fractions", {**record, "folds": 3}),
                 ("either folds or fractions", {**record, "fractions": None}),
                 ("folds must be", {**record, "folds": 1, "fractions": None}), ("fractions must be", {**record, "fractions": [0.5, 0.5]}),
                 ("fractions must be", {**record, "fractions": [10 ** 400, 0.5, 0.5]}),
                 ("fractions must be", {**record, "fractions": [0.6, 0.6, 0.2]}), ("fractions must be", {**record, "fractions": "all"})]
        for pattern, content in wrong:
            with self.subTest(content):
                code, report = self.verdict({**good, "assignment": content})
                self.assertEqual((code, report["failure_kind"]), (1, ["assignment-rule"]))
                self.assertRegex(" ".join(report["assignment_check"]["problems"]), pattern)

    def test_a_record_that_is_no_object_is_refused_and_null_is_no_record(self):
        splits = {"train": ["a"], "test": ["b"], "groups": {"a": "1", "b": "2"}}
        for record in ([], "", 0, False, "hash", ["hash"]):
            with self.assertRaisesRegex(ValueError, "assignment"):
                check_split_integrity.check({**splits, "assignment": record})
        self.assertEqual(check_split_integrity.check({**splits, "assignment": None}), check_split_integrity.check(splits))

    def test_manifests_without_a_record_give_the_same_report_as_before(self):
        splits = {"train": ["a", "b"], "test": ["c"], "groups": {"a": "1", "b": "2", "c": "3"}}
        cases = [splits, {**splits, "groups": {"a": "1", "b": "2", "c": "1"}}, {**splits, "groups": {"a": "1"}},
                 {**splits, "test": ["c", "a"]}, {**splits, "timestamps": {"a": 1, "b": 5, "c": 3}, "temporal_order": ["train", "test"]}]
        shown = [json.dumps([check_split_integrity.check(c, strict=strict), check_split_integrity._format(
            check_split_integrity.check(c, strict=strict))]) for c in cases for strict in (False, True)]
        self.assertEqual(digest(*shown), CHECKER_REPORTS)

    def test_split_manifest_fixture(self):
        """The split manifest this lane writes (I4)."""
        manifest = checks.strict_json(checks.FIXTURES / "split_manifest_hash.json")
        self.assertEqual(checks.manifest_problems(manifest), [])


if __name__ == "__main__":
    unittest.main()
