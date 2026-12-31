"""tools/reference_inventory.py: the committed inventory is current, a duplicated reference is
listed as an overlapping pair, and --check fails when a reference is added."""
import importlib.util
import itertools
import json
import shutil
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("reference_inventory", PLUGIN / "tools" / "reference_inventory.py")
ri = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ri)


class ReferenceInventoryTests(unittest.TestCase):
    def test_committed_inventory_is_current(self):
        self.assertEqual(ri.main(["--check"]), 0)

    def test_duplicate_is_detected_and_check_fails_when_a_reference_is_added(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for skill in ("alpha", "beta"):
                (root / "skills" / skill / "references").mkdir(parents=True)
                (root / "skills" / skill / "SKILL.md").write_text("[a](references/one.md)\n")
            text = " ".join(f"word{i}" for i in range(400))
            (root / "skills" / "alpha" / "references" / "one.md").write_text(text)
            # same skill: a listed overlap, not an error (a cross-skill pair fails since X2: test_reference_overlap_error)
            (root / "skills" / "alpha" / "references" / "copy-of-one.md").write_text(text + " extra tail words here")
            (root / "skills" / "beta" / "references" / "other.md").write_text(" ".join(f"x{i}" for i in range(400)))
            inv = ri.build(root, 0.08, with_git=False)
            self.assertEqual(len(inv["references"]), 3)
            pair = inv["overlap_pairs"][0]
            self.assertEqual({Path(pair["a"]).name, Path(pair["b"]).name}, {"one.md", "copy-of-one.md"})
            self.assertGreater(pair["jaccard"], 0.9)
            self.assertTrue(next(r for r in inv["references"] if r["path"].endswith("alpha/references/one.md"))["linked_from_skill_md"])
            (root / "docs").mkdir()
            out = root / "docs" / "inv.json"  # docs/ is not searched for citations, as in the plugin
            out.write_text(json.dumps(inv))
            old = ri.ROOT
            ri.ROOT = root
            try:
                self.assertEqual(ri.main(["--check", "--json", str(out)]), 0)
                (root / "skills" / "beta" / "references" / "new.md").write_text("new reference")
                self.assertEqual(ri.main(["--check", "--json", str(out)]), 1)
            finally:
                ri.ROOT = old

    def test_citations_and_shared_shingles_equal_the_direct_search(self):
        """Oracle: the definition itself, one search per name and text and one intersection per pair. The names include one
        that ends another, one with .md inside, and texts that end in the middle of a name."""
        names = {"fit.md", "unfit.md", "a.mdx.md", "notes-on-fit.md", "zz.md"}
        texts = {"1": "see (references/unfit.md)", "2": "fit.md", "3": "FIT.md it.md", "4": "a.mdx.md and a.md", "5": "notes-on-fit.m",
                 "6": "", "7": "xfit.mdfit.md\nnotes-on-fit.md.md", "8": "\u00e9fit.md"}
        self.assertEqual(ri.citations(names, texts), {n: {f for f, t in texts.items() if n in t} for n in names})
        sh = {k: ri.shingles(text) for k, text in {
            "a": " ".join(f"w{i}" for i in range(40)), "b": " ".join(f"w{i}" for i in range(20, 60)),
            "c": " ".join(f"w{i}" for i in range(35, 80)), "d": "short", "e": " ".join(f"v{i}" for i in range(30))}.items()}
        shared = ri.shared_counts(sh)
        for a, b in itertools.combinations(sh, 2):
            self.assertEqual(shared[a, b], len(sh[a] & sh[b]), (a, b))
        self.assertGreater(shared["a", "b"], 0)


if __name__ == "__main__":
    unittest.main()
