"""Packaging-scan rules (tools/check_packaging.py): the local-hostname rule still catches hostnames and no longer
flags the Claude Code file names CLAUDE.local.md and settings.local.json, which the independent review host notes
must name (maintainer decision 2026-10-21); the private-path rule still catches Claude session folders."""
import base64
import importlib.util
import json
import re
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("check_packaging", ROOT / "tools" / "check_packaging.py")
CP = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(CP)
# planted values are assembled at run time, so this shipped file does not trip the scan it tests
LOCAL, TMP, PROJECTS = "." + "local", "/" + "tmp/claude", "." + "claude/projects/"


class LocalHostnameRuleTests(unittest.TestCase):
    def test_hostnames_are_still_caught(self):
        for text in (f"ssh mymac{LOCAL}", f"host-1{LOCAL}:8080", f"see build-box{LOCAL}.", f"printer{LOCAL}/queue"):
            self.assertTrue(CP.RESTRICTED.search(text), text)

    def test_claude_code_file_names_are_not_hostnames(self):
        for text in (f"CLAUDE{LOCAL}.md", f".claude/settings{LOCAL}.json", f"`CLAUDE{LOCAL}.md` in the working directory"):
            self.assertIsNone(CP.RESTRICTED.search(text), text)


class PrivatePathRuleTests(unittest.TestCase):
    def test_session_folders_are_still_caught(self):
        for text in (f"{TMP}-501/x/scratchpad", f"/private{TMP}-0/p", f"~/{PROJECTS}-a-b/s/tool-results"):
            self.assertTrue(CP.PRIVATE.search(text), text)

    def test_placeholder_patterns_are_not_private_paths(self):
        for text in ("<tmp>/claude-<uid>/<project-slug>/*/scratchpad", "<claude-config>/projects/<project-slug>/*/tool-results"):
            self.assertIsNone(CP.PRIVATE.search(text), text)
            self.assertIsNone(CP.RESTRICTED.search(text), text)


class TextRuleTests(unittest.TestCase):
    """A text is searched only for the alternatives whose literals it holds; the match must be that of the joined pattern."""

    # one text per alternative, in the order of the rule; the parts are joined at run time (see above)
    PLANTED = {"PRIVATE": (("/ho", "me/ab/"), ("/Us", "ers/a.b/"), ("C:\\\\Us", "ers\\\\"), ("/mnt/pro", "ject-files"), ("/tmp/cl", "aude"),
                           (".cla", "ude/projects/")),
               "SECRET": (("BEGIN RSA PRIV", "ATE KEY"), ("gh", "p_" + 10 * "a1"), ("sk-a", "nt-" + 5 * "b-"), ("AK", "IA" + 8 * "A1"),
                          ("api", "_key = 'abcdefgh'")),
               "RESTRICTED": (("/e", "os/"), ("/a", "fs/"), ("/cvm", "fs/ams"), ("lxp", "lus7"), ("/Us", "ers/"), ("-Us", "ers-"),
                              ("/tm", "p/abc1/"), ("hitr", "onhub"), ("mac.lo", "cal"), ("AMSCh", "ain"), ("AMSEv", "entR"),
                              ("AMSDa", "taDir"), ("vd", "ev"), ("ISS", ".B12")),
               "LEGACY": (("agen", "tic_ai-skills"), ("3e99", "5a4"), (".leg", "acy/"), ("lega", "cy_id"), ("ported", " from"),
                          ("migrated", " routing"), ("lega", "cy `a-b spec"), ("migra", "tion map"), ("ams-ana", "lysis"),
                          ("fetch_", "legacy"))}

    def test_every_alternative_is_found_through_its_literals(self):
        for name, planted in self.PLANTED.items():
            rule = getattr(CP, name)
            self.assertEqual(len(planted), len(rule.alternatives), f"{name}: plant one text per alternative")
            joined = re.compile(rule.pattern, re.I if rule.ignore_case else 0)
            texts = ["".join(parts) for parts in planted]
            for text, (_, alone) in zip(texts, rule.alternatives):
                self.assertTrue(alone.search(text), (name, text))
            spelled = [t for text in texts for t in (text, text.upper(), text.lower())]
            pairs = [f"{a} {b}\n" for a in spelled for b in texts]
            for text in [*spelled, *pairs, "", "nothing here"]:
                got, expected = rule.search(text), joined.search(text)
                self.assertEqual(got and (got.span(), got.group(0)), expected and (expected.span(), expected.group(0)), text)

    def test_the_other_literals_of_an_alternative(self):
        for text in ("api" + "-key: 'abcdefgh'", "API" + "KEY=\"abcdefgh\"", "tok" + "en : 'abcdefgh'", "pass" + "word='abcdefgh'"):
            self.assertTrue(CP.SECRET.search(text), text)
        for text in ("migrated" + " from", "migration" + "-map"):
            self.assertTrue(CP.LEGACY.search(text), text)

    def test_letters_outside_ascii_that_count_as_ascii(self):
        """re.IGNORECASE takes some other characters for ASCII letters: FOLDED holds all of them."""
        others = "".join(map(chr, (*range(128, 0xD800), *range(0xE000, 0x110000))))
        self.assertEqual(set(re.findall("[a-z]", others, re.I)), set(CP.TextRule.FOLDED.findall(others)))
        self.assertTrue(CP.SECRET.search("pa\u017f" + "sword = 'abcdefgh'"))
        self.assertTrue(CP.LEGACY.search("m\u0131gration" + " map"))


def scan(files: dict[str, str | bytes]) -> list[dict]:
    """Findings of tools/check_packaging.py --root on a temp tree holding files (not a git checkout)."""
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        for rel, body in files.items():
            p = root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(body, bytes):
                p.write_bytes(body)
            else:
                p.write_text(body, encoding="utf-8")
        res = subprocess.run([sys.executable, "-I", str(ROOT / "tools" / "check_packaging.py"), "--root", str(root)],
                             capture_output=True, text=True, timeout=120)
    return [f for f in json.loads(res.stdout)["findings"] if f["rule"] != "size-statement-drift"]


HOME = "/" + "Users/alice/"


class TextScanCoverageTests(unittest.TestCase):
    """T27: only files with a suffix in TEXT were scanned, so a .hh header, a suffix-less shim or a .patch was not."""

    def test_every_text_file_is_scanned(self):
        for rel in ("adapters/g4/include/Probe.hh", "skills/a/scripts/shim", "docs/fix.patch", "examples/x/Snakefile",
                    "examples/x/run.out", "LICENSE"):
            with self.subTest(file=rel):
                found = scan({rel: f"#include <x>\nconst char* p = \"{HOME}secret\";\n"})
                self.assertIn(("private-path", rel), {(f["rule"], f["file"]) for f in found}, found)

    def test_binary_files_are_not_scanned(self):
        self.assertEqual(scan({"docs/img.bin": b"\x89PNG\x00\x00" + HOME.encode() + b"secret"}), [])


class BatchSiteFactTests(unittest.TestCase):
    """T29: site keys were matched case-sensitively and only at the top level or in a direct slurm/htcondor block."""

    def test_nested_and_mixed_case_site_keys_are_found(self):
        cases = ({"backend": "slurm", "Partition": "gpu-real"},
                 {"sites": [{"backend": "slurm", "account": "realacct"}]},
                 {"backend": "slurm", "slurm": {"partition": "synthetic-qos", "nested": {"account": "realacct"}}},
                 {"campaign": {"HTCondor": {"Requirements": "Machine == real"}}},
                 {"backend": "SLURM", "QOS": "long"})
        for obj in cases:
            with self.subTest(obj=obj):
                found = scan({"examples/x/batch.json": json.dumps(obj)})
                self.assertEqual([f["rule"] for f in found], ["batch-site-fact"], found)

    def test_placeholders_and_synthetic_values_pass(self):
        obj = {"sites": [{"backend": "slurm", "Partition": "<partition>", "account": "synthetic-acct",
                          "slurm": {"qos": "<qos>"}}], "partition": "not a batch scope"}
        self.assertEqual(scan({"examples/x/batch.json": json.dumps(obj)}), [])


class PlaceholderEmailTests(unittest.TestCase):
    """T30: a placeholder local part (author, user, ...) was exempt at any domain, so author@<real domain> passed."""

    def test_placeholder_local_part_at_a_real_domain_is_reported(self):
        for addr in ("author" + "@" + "cern.ch", "user" + "@" + "gmail.com", "your.name" + "@" + "uni.edu"):
            with self.subTest(addr=addr):
                found = scan({"docs/probe.md": f"contact {addr}\n"})
                self.assertEqual([(f["rule"], f["detail"]) for f in found], [("email", addr)])

    def test_reserved_domains_are_exempt(self):
        for addr in ("author@example.org", "user@example.com", "bob@example.net", "first.last@mail.example.com",
                     "you@lab.example", "a@host.invalid", "x@ci.test", "noreply@anthropic.com"):
            with self.subTest(addr=addr):
                self.assertEqual(scan({"docs/probe.md": f"contact {addr}\n"}), [])
        self.assertTrue(scan({"docs/probe.md": "bob" + "@" + "notexample.com\n"}))



def root_file(node=bytes(6), sub_node=bytes(6), title=b"", big=False, hole=0, shift=0):
    """The records of a ROOT file with a top directory and one folder in it, laid out as in the TFile and TDirectory documentation.
    hole: zero bytes before the folder, as uproot leaves them; shift: error of the place that the folder gives for itself."""
    seek = "q" if big else "i"

    def uuid(host):
        return b"\0\1" + b"\1" * 10 + host

    def record(kind, payload, name=b"", at=0):
        head = struct.calcsize(f">ihiIhh{seek}{seek}") + 3 + len(kind) + len(name) + len(title)
        return struct.pack(f">ihiIhh{seek}{seek}", head + len(payload), 1004 if big else 4, len(payload), 0, head, 1, at, 0) \
            + bytes([len(kind)]) + kind + bytes([len(name)]) + name + bytes([len(title)]) + title + payload, head

    def directory(host):
        return struct.pack(f">hIIii{seek}{seek}{seek}", 1005 if big else 5, 0, 0, 0, 0, 0, 0, 0) + uuid(host)
    top, name_length = record(b"TFile", b"\1f\0" + directory(node))
    gap = struct.pack(">i", -20) + bytes(16 + hole)
    folder = record(b"TDirectoryFile", directory(sub_node), b"d", 100 + len(top) + len(gap) + shift)[0]
    end = 100 + len(top) + len(gap) + len(folder)
    version = 1063210 if big else 63210
    header = b"root" + struct.pack(f">ii{seek}{seek}iiiBi{seek}i", version, 100, end, 0, 0, 0, name_length + 3, 4, 101, 0, 0) + uuid(node)
    return header.ljust(100, b"\0") + top + gap + folder


class RootUuidRuleTests(unittest.TestCase):
    """ROOT writes the network address of the machine into its UUIDs. The planted address is from TEST-NET-1 (RFC 5737)."""
    HOST = bytes([1, 2, 0, 192, 0xbe, 0xef])

    def places(self, name, content):
        return [f["detail"] for f in scan({name: content}) if f["rule"] == "host-in-uuid"]

    def test_a_host_part_is_found_in_every_place(self):
        for big in (False, True):
            with self.subTest(big=big):
                self.assertEqual(self.places("tests/a.root", root_file(big=big)), [])
                found = self.places("tests/a.root", root_file(self.HOST, big=big))
                self.assertEqual([where.split(",")[0] for where in found], ["file header", "directory"])
                self.assertEqual([where.split(",")[0] for where in self.places("tests/a.root", root_file(sub_node=self.HOST, big=big))], ["directory"])
        text = b"01010101-0101-11f0-8101-010200c0" + b"beef"
        self.assertRegex(self.places("tests/a.root", root_file(title=text))[0], "^text, byte")
        self.assertTrue(self.places("tests/a.dat2", root_file(self.HOST)))      # by its first bytes, whatever its name

    def test_a_root_file_in_base64_is_decoded(self):
        for node, count in ((bytes(6), 0), (self.HOST, 2)):
            self.assertEqual(len(self.places("tests/a.root.b64", base64.encodebytes(root_file(node)))), count)
        self.assertEqual(len(self.places("tests/a.txt", "cm9vd" + "A" * 12)), 1)       # cut off in the middle
        fixtures = ROOT / "tests" / "skills" / "hep_ml" / "fixtures"
        found = sorted(fixtures.glob("*.root.b64"))
        self.assertTrue(found)
        for path in found:
            self.assertEqual(CP.root_uuid_hosts(base64.b64decode(path.read_text(encoding="utf-8"))), [], path.name)

    def test_a_file_that_cannot_be_followed_is_reported(self):
        good = root_file()
        for content in (good[:60], good[:100] + bytes(len(good) - 100), good[:-10], b"text"):
            self.assertTrue(self.places("tests/a.root", content), len(content))

    def test_zero_bytes_between_records_are_passed_over(self):
        for big in (False, True):
            for hole in (4, 5, 6, 7, 979):
                with self.subTest(big=big, hole=hole):
                    self.assertEqual(self.places("tests/a.root", root_file(big=big, hole=hole)), [])
                    found = self.places("tests/a.root", root_file(sub_node=self.HOST, big=big, hole=hole))
                    self.assertEqual([where.split(",")[0] for where in found], ["directory"])
                    lost = self.places("tests/a.root", root_file(big=big, hole=hole, shift=1))
                    self.assertRegex(lost[0], "no record directly behind the zero bytes")

    def test_the_root_file_of_the_repository(self):
        path = ROOT / "tests" / "skills" / "hep_ml" / "fixtures" / "root_tree_entries" / "trees.root"
        content = path.read_bytes()
        self.assertEqual(CP.root_uuid_hosts(content), [])
        for place in (57, 198):     # the two copies that ROOT wrote
            planted = content[:place] + self.HOST + content[place + 6:]
            self.assertEqual(len(CP.root_uuid_hosts(planted)), 1, place)


class AppleDoubleRuleTests(unittest.TestCase):
    """AC9: an AppleDouble ._x file is rejected; a regular file named ._x is not."""

    def scan(self, content: bytes) -> list[dict]:
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "README.md").write_text("plain\n", encoding="utf-8")
            (Path(d) / "._x").write_bytes(content)
            out = subprocess.run([sys.executable, str(ROOT / "tools" / "check_packaging.py"), "--root", d],
                                 capture_output=True, text=True, timeout=120)
            return [f for f in json.loads(out.stdout)["findings"] if f["file"] == "._x"]

    def test_appledouble_file_is_rejected(self):
        found = self.scan(CP.APPLEDOUBLE_MAGIC + b"\x00\x02\x00\x00Mac OS X        ")
        self.assertEqual([f["rule"] for f in found], ["appledouble"])

    def test_regular_file_named_like_appledouble_is_accepted(self):
        self.assertEqual(self.scan(b"just text, not a resource fork\n"), [])


if __name__ == "__main__":
    unittest.main()
