"""tools/check_retired_names.py: the maintained tree spells no skill name retired in contracts 3.0.0; a planted name is
found, history files are not scanned, and case matters (ordinary text such as a capitalised compound is not a name).
The retired name is built from parts so this file does not spell it."""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import check_retired_names as crn  # noqa: E402

OLD = "-".join(("physics", "ml"))


def run(argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = crn.main(argv)
    return code, json.loads(out.getvalue())


class RetiredNameTests(unittest.TestCase):
    def test_tree_is_clean(self):
        code, res = run([])
        self.assertEqual((code, res["hits"]), (0, []))

    def test_planted_name_is_found_and_history_is_not_scanned(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for rel in ("docs/a.md", "CHANGELOG.md", "release-manifests/0.1.0.json", "docs/dev/old.md",
                        "profiles/experiments/x/evidence/claims.json"):
                (root / rel).parent.mkdir(parents=True, exist_ok=True)
                (root / rel).write_text(f"intro\nsee {OLD} here\n", encoding="utf-8")
            (root / "docs" / "b.md").write_text(f"{OLD.title()} researcher\n", encoding="utf-8")
            code, res = run(["--root", str(root)])
        self.assertEqual((code, res["status"], res["hits"]), (1, "fail", [{"file": "docs/a.md", "line": 2}]))

    def test_evals_folder_is_scanned_without_its_run_records(self):
        """evals/ at the repository root is maintained text too; its dated run artifacts (results/, outputs/), the
        'Runs so far' sections of its READMEs and the dated split plan are history and are not scanned."""
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            plugin = repo / "plugins" / "p"
            (plugin / "docs").mkdir(parents=True)
            (plugin / "docs" / "a.md").write_text("clean\n", encoding="utf-8")
            files = {
                "evals/x/README.md": f"# X\nsee {OLD} here\n\n## Runs so far\n| run | {OLD} |\n\n## Status\n{OLD} again\n",
                "evals/x/cases/cases.json": f'{{"skill": "{OLD}"}}\n',
                "evals/x/results/r1.json": f'{{"skill": "{OLD}"}}\n',
                "evals/x/outputs/o1.json": f'{{"skill": "{OLD}"}}\n',
                "evals/split-communication-eval-plan.md": f"# plan\n{OLD}\n",
            }
            for rel, text in files.items():
                (repo / rel).parent.mkdir(parents=True, exist_ok=True)
                (repo / rel).write_text(text, encoding="utf-8")
            code, res = run(["--root", str(plugin), "--evals", str(repo / "evals")])
        self.assertEqual((code, res["status"]), (1, "fail"))
        self.assertEqual(res["hits"], [{"file": "evals/x/README.md", "line": 2},
                                       {"file": "evals/x/README.md", "line": 8},
                                       {"file": "evals/x/cases/cases.json", "line": 1}])

    def test_evals_found_next_to_the_plugin_and_absent_in_a_standalone_copy(self):
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            plugin = repo / "plugins" / "p"
            plugin.mkdir(parents=True)
            self.assertEqual(crn.default_evals(plugin), None)
            (repo / "evals").mkdir()
            self.assertEqual(crn.default_evals(plugin), (repo / "evals").resolve())
            alone = repo / "copy"
            alone.mkdir()
            self.assertEqual(crn.default_evals(alone), None)

    def test_repository_evals_are_clean(self):
        evals = crn.default_evals(ROOT)
        if evals is None:
            self.skipTest("no evals/ next to this plugin copy (upload package or relocated copy)")
        code, res = run(["--evals", str(evals)])
        self.assertEqual((code, res["hits"]), (0, []))

    def test_words_equal_the_plain_regex_and_stay_fast_on_long_runs(self):
        import random
        import time
        rnd = random.Random(20261219)
        for _ in range(5000):
            line = "".join(rnd.choice("ab1-_ X.") for _ in range(rnd.randint(0, 40)))
            self.assertEqual(crn.words(line), crn.WORD.findall(line), line)
        blob = "a1" * 200000 + f" {OLD} " + "Zz9" * 100000
        start = time.monotonic()
        self.assertEqual(crn.words(blob), [OLD])
        self.assertLess(time.monotonic() - start, 5.0)

    def test_bad_input(self):
        self.assertEqual(run(["--nope"])[0], 2)
        self.assertEqual(run(["--root", "/no/such/folder"])[0], 2)
        self.assertEqual(run(["--evals", "/no/such/folder"])[0], 2)


if __name__ == "__main__":
    unittest.main()
