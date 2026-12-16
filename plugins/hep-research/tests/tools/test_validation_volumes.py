"""The validation record in volumes (FIX-VALIDATION-VOLUMES, maintainer decision 2026-12-07, "Split into volumes"):
docs/validation/VALIDATION-vol<N>.md, oldest first, then VALIDATION.md as the current volume (tools/validation_volumes.py).

- Every file of the record is under the per-file limit of tools/check_packaging.py (MAX_BYTES, unchanged).
- The index in VALIDATION.md links every volume and lists each volume's section names as they are.
- Lines only moved: the volumes followed by VALIDATION.md without its preamble begin with the record as it was before the
  split, byte for byte. The SHA-256 and length of that record (VALIDATION.md at fa7345440) are recorded here, so the
  check needs no git history and keeps holding while sections are appended and when a later volume is split off
  verbatim.
- The helper finds a section's file, and its CLI reports the record.
"""
from __future__ import annotations

import hashlib
import io
import json
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools import validation_volumes as vv  # noqa: E402
from tools.check_packaging import MAX_BYTES  # noqa: E402

# VALIDATION.md at fa7345440, the fork point of FIX-VALIDATION-VOLUMES, with main 0.80.0's nine redactions
# (merge 2026-12-16; before them: 2143662 bytes, SHA-256 2664f99c408ca3a4aa2095710d92e749ec9ee23676de8d2d851efba66569ec9f)
PRE_SPLIT_BYTES = 2143553
PRE_SPLIT_SHA256 = "caebfcb694935bbba0be8a68083031da4fe9317f6d7ab4cedc387c95ccf3cdd3"
INDEX_LIST = re.compile(r"^vol(\d+): (.*?)\.$", re.M | re.S)


def preamble() -> str:
    return vv.preamble((ROOT / vv.CURRENT).read_text(encoding="utf-8"))


class RecordFiles(unittest.TestCase):
    def test_there_are_volumes_and_a_current_volume(self):
        names = [p.name for p in vv.record_files(ROOT)]
        self.assertGreaterEqual(len(names), 3)
        self.assertEqual(names[-1], "VALIDATION.md")
        self.assertEqual(names[:-1], [f"VALIDATION-vol{i}.md" for i in range(1, len(names))])

    def test_every_file_is_under_the_packaging_limit(self):
        self.assertEqual(MAX_BYTES, 2 * 1024 * 1024)
        for path in vv.record_files(ROOT):
            with self.subTest(file=path.name):
                self.assertLess(path.stat().st_size, MAX_BYTES)

    def test_volumes_hold_whole_sections(self):
        """A volume after the first, and VALIDATION.md after its preamble, start at a '## ' heading."""
        for path in vv.volumes(ROOT)[1:]:
            with self.subTest(file=path.name):
                self.assertTrue(path.read_text(encoding="utf-8").startswith("## "))
        self.assertTrue(vv.body((ROOT / vv.CURRENT).read_text(encoding="utf-8")).startswith("## "))


class Index(unittest.TestCase):
    def test_preamble_is_marked_and_dated(self):
        head = preamble()
        self.assertTrue(head.startswith("# VALIDATION"))
        self.assertIn(vv.INDEX_BEGIN, head)
        self.assertTrue(head.endswith(vv.INDEX_END + "\n\n"))
        self.assertIn('"Split into volumes (Recommended)" on 2026-12-07', " ".join(head.split()))
        self.assertIn(PRE_SPLIT_SHA256, head)

    def test_index_links_every_volume(self):
        head = preamble()
        for path in vv.volumes(ROOT):
            with self.subTest(volume=path.name):
                self.assertIn(f"]({vv.VOLUME_DIR}/{path.name})", head)
        linked = set(re.findall(r"\]\(docs/validation/(VALIDATION-vol\d+\.md)\)", head))
        self.assertEqual(linked, {p.name for p in vv.volumes(ROOT)})

    def test_index_lists_each_volumes_sections(self):
        lists = {int(n): [" ".join(name.split()) for name in re.findall(r"`([^`]+)`", names)]   # wrapped lines
                 for n, names in INDEX_LIST.findall(preamble())}
        volumes = vv.volumes(ROOT)
        self.assertEqual(sorted(lists), list(range(1, len(volumes) + 1)))
        for number, path in enumerate(volumes, 1):
            with self.subTest(volume=path.name):
                self.assertEqual(lists[number], vv.section_names(path.read_text(encoding="utf-8")))


class VerbatimMove(unittest.TestCase):
    def test_record_begins_with_the_pre_split_record(self):
        record = vv.text(ROOT).encode("utf-8")
        self.assertGreaterEqual(len(record), PRE_SPLIT_BYTES)
        self.assertEqual(hashlib.sha256(record[:PRE_SPLIT_BYTES]).hexdigest(), PRE_SPLIT_SHA256)

    def test_preamble_is_the_only_text_outside_the_record(self):
        current = (ROOT / vv.CURRENT).read_text(encoding="utf-8")
        self.assertEqual(vv.preamble(current) + vv.body(current), current)
        for marker in (vv.INDEX_BEGIN, vv.INDEX_END):   # as a line of its own; the record may name it in text
            self.assertIsNone(re.search(rf"^{re.escape(marker)}$", vv.text(ROOT), re.M), marker)


class ReaderFunctions(unittest.TestCase):
    def test_body_of_a_text_without_index_is_the_text(self):
        self.assertEqual(vv.body("# V\n\n## A\n"), "# V\n\n## A\n")
        self.assertEqual(vv.preamble("# V\n\n## A\n"), "")

    def test_section_names(self):
        self.assertEqual(vv.section_names("## A-1 (2026)\nx\n## 0.6.17 release check (E2)\n## B — c\n## C: d\n### E\n"),
                         ["A-1", "0.6.17 release check", "B", "C"])

    def test_file_with_section(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / vv.VOLUME_DIR).mkdir(parents=True)
            (root / vv.VOLUME_DIR / "VALIDATION-vol2.md").write_text("## B (2)\n", encoding="utf-8")
            (root / vv.VOLUME_DIR / "VALIDATION-vol10.md").write_text("## C (3)\n", encoding="utf-8")
            (root / vv.VOLUME_DIR / "VALIDATION-vol1.md").write_text("# V\n\n## A (1)\n", encoding="utf-8")
            (root / vv.CURRENT).write_text(f"# V\n{vv.INDEX_BEGIN}\n## X (index)\n{vv.INDEX_END}\n\n## D (4)\n", encoding="utf-8")
            self.assertEqual([p.name for p in vv.volumes(root)], ["VALIDATION-vol1.md", "VALIDATION-vol2.md", "VALIDATION-vol10.md"])
            self.assertEqual(vv.text(root), "# V\n\n## A (1)\n## B (2)\n## C (3)\n## D (4)\n")
            self.assertEqual(vv.file_with_section("A", root).name, "VALIDATION-vol1.md")
            self.assertEqual(vv.file_with_section("C", root).name, "VALIDATION-vol10.md")
            self.assertEqual(vv.file_with_section("D", root).name, "VALIDATION.md")
            self.assertIsNone(vv.file_with_section("X", root))
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(vv.main(["--root", td, "--section", "B"]), 0)
            self.assertEqual(json.loads(out.getvalue())["file"], "docs/validation/VALIDATION-vol2.md")
            with redirect_stdout(io.StringIO()):
                self.assertEqual(vv.main(["--root", td, "--section", "X"]), 1)
                self.assertEqual(vv.main(["--root", str(root / "missing")]), 2)

    def test_sections_named_in_this_plugin(self):
        self.assertEqual(vv.file_with_section("CRPROP-K1", ROOT).name, "VALIDATION-vol1.md")
        self.assertEqual(vv.file_with_section("ACTS-TRACKING-T07", ROOT).name, "VALIDATION-vol2.md")
        self.assertEqual(vv.file_with_section("HEPSTATS-R4-ROUTING", ROOT).name, "VALIDATION.md")


if __name__ == "__main__":
    unittest.main()
