"""Every relative Markdown link in a file the upload zip keeps names a file the zip keeps, or a folder holding one.

The kept files come from tools/check_packaging.py (files() and upload_files(): the plugin's .gitattributes read the
way git archive reads them). Links inside fenced code blocks and inline code spans are not links. No other check
catches a link whose target the repository no longer holds: check_packaging.py only follows references into the trees
the package leaves out, and only when the target exists in the repository (decision of 2026-12-01: no shipped file
links to a path the package leaves out)."""
import importlib.util
import posixpath
import re
import unittest
from pathlib import Path
from urllib.parse import unquote

PLUGIN = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("check_packaging_links", PLUGIN / "tools" / "check_packaging.py")
cp = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(cp)

# (file, link target) -> reason. The test also fails when a listed exception no longer occurs.
KNOWN_BROKEN = {
    ("profiles/experiments/ams-02/modules/methods/reconstruction-and-data-quality.md", "../software/api-usage.md"):
        "the target is missing from the repository at c243b1b8 (a broken link outside the left-out trees; out of "
        "scope of the upload-package task of 2026-12-05)",
}

FENCE = re.compile(r"^\s{0,3}(`{3,}|~{3,})")
CODE_SPAN = re.compile(r"(`+)(?:(?!\1).)+?\1")
INLINE_LINK = re.compile(r"!?\[(?:[^\[\]]|\[[^\[\]]*\])*\]\(\s*(<[^>]*>|[^\s()]*(?:\([^\s()]*\)[^\s()]*)*)(?:\s+[\"'(][^)]*)?\)")
REF_DEF = re.compile(r"^\s{0,3}\[[^\]]+\]:\s*(<[^>]*>|\S+)")
SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")


def link_targets(text: str):
    """(line number, target) of every inline link, image and reference definition outside code."""
    fence = None
    for n, line in enumerate(text.splitlines(), 1):
        m = FENCE.match(line)
        if fence:
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence):
                fence = None
            continue
        if m:
            fence = m.group(1)
            continue
        line = CODE_SPAN.sub("", line)
        found = [t.group(1) for t in INLINE_LINK.finditer(line)]
        ref = REF_DEF.match(line)
        if ref:
            found.append(ref.group(1))
        for target in found:
            yield n, target.strip("<>")


def local_path(target: str) -> str | None:
    """The path part of a relative link, or None for a URL, an anchor in the same file or an absolute path."""
    if not target or target.startswith(("#", "/")) or SCHEME.match(target):
        return None
    path = unquote(target.split("#", 1)[0].split("?", 1)[0])
    return path or None


def broken_links(root: Path, kept: list[Path]) -> set[tuple[str, str]]:
    kept_rel = {p.relative_to(root).as_posix() for p in kept}
    folders = {parent.as_posix() for rel in kept_rel for parent in Path(rel).parents if parent != Path(".")}
    bad = set()
    for rel in sorted(kept_rel):
        if not rel.endswith(".md"):
            continue
        text = (root / rel).read_text(encoding="utf-8", errors="replace")
        for _, target in link_targets(text):
            path = local_path(target)
            if path is None:
                continue
            name = posixpath.normpath(posixpath.join(posixpath.dirname(rel), path))
            if name == "." or name.startswith("../"):
                inside = name == "."
            else:
                inside = name in kept_rel or name in folders
            if not inside:
                bad.add((rel, target))
    return bad


class ShippedLinkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.kept = cp.upload_files(cp.files())
        cls.bad = broken_links(cp.ROOT, cls.kept)

    def test_kept_files_were_listed(self):
        self.assertGreater(len(self.kept), 1000)

    def test_every_shipped_link_resolves_inside_the_package(self):
        unexpected = sorted(self.bad - set(KNOWN_BROKEN))
        self.assertEqual(unexpected, [], "links to files the upload zip does not hold:\n"
                         + "\n".join(f"  {f} -> {t}" for f, t in unexpected))

    def test_listed_exceptions_still_occur(self):
        stale = sorted(set(KNOWN_BROKEN) - self.bad)
        self.assertEqual(stale, [], "exceptions that no longer occur; remove them from KNOWN_BROKEN")


class LinkParserTests(unittest.TestCase):
    def test_code_is_not_a_link(self):
        text = "a [x](one.md) `[y](two.md)` b\n```\n[z](three.md)\n```\n~~~~\n[w](four.md)\n~~~~\n[v](five.md \"t\")\n"
        self.assertEqual([t for _, t in link_targets(text)], ["one.md", "five.md"])

    def test_urls_anchors_and_reference_definitions(self):
        text = "[a](https://x.org/a.md) [b](#sec) [c](<sp ace.md>) [d](d.md#frag)\n[ref]: ../r.md\n"
        paths = [local_path(t) for _, t in link_targets(text)]
        self.assertEqual(paths, [None, None, "sp ace.md", "d.md", "../r.md"])


if __name__ == "__main__":
    unittest.main()
