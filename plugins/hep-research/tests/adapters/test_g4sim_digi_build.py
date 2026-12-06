"""The build identity of g4sim_digi (simcal task g4sim-digi, WP1a item 2): the source hash of g4sim_digi/sources.txt, computed alike by
Python and CMake, embedded by CMakeLists.txt and printed by --source-sha256; a plain g++ build reports "unset" and "unknown". Skipped where
no C++17 compiler (or, for the CMake cases, no cmake) is found."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import g4sim_digi_support as support  # noqa: E402

CMAKE = shutil.which("cmake")
IDENTITY_KEYS = ["source_sha256", "compiler", "compiler_version", "fp_contract"]


def identity(program: Path) -> dict:
    done = subprocess.run([str(program), "--source-sha256"], capture_output=True, text=True, timeout=60, check=True)
    lines = done.stdout.splitlines()
    if len(lines) != 1:
        raise AssertionError(f"--source-sha256 printed {len(lines)} lines")
    return json.loads(lines[0])


def copy_sources(assets: Path) -> None:
    """The files of sources.txt and the CMake project, in a fresh assets tree."""
    for path in [*support.source_paths(), "g4sim_digi/sources.txt", "g4sim_digi/CMakeLists.txt"]:
        (assets / path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(support.ASSETS / path, assets / path)


class SourceList(unittest.TestCase):
    def test_the_list_names_every_file_the_target_compiles_or_includes(self):
        found, queue = set(), ["g4sim_digi/g4sim_digi.cc"]
        while queue:
            path = queue.pop()
            found.add(path)
            for name in re.findall(r'^#include "([^"]+)"', (support.ASSETS / path).read_text(encoding="utf-8"), re.MULTILINE):
                where = next(f"{folder}/{name}" for folder in ("g4sim_digi", "g4sim") if (support.ASSETS / folder / name).is_file())
                if where not in found:
                    queue.append(where)
        self.assertEqual(sorted(support.source_paths()), sorted(found))

    def test_the_hash_follows_the_definition(self):
        listed = sorted(support.source_paths())
        self.assertEqual(listed, sorted(listed, key=lambda path: path.encode("utf-8")))  # code-point order is byte order here
        self.assertRegex(support.source_sha256(), r"^[0-9a-f]{64}$")


@unittest.skipUnless(support.COMPILER, "no C++ compiler")
class PlainBuild(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = Path(tempfile.mkdtemp())

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.folder, ignore_errors=True)

    def test_a_plain_build_reports_unset_and_unknown(self):
        found = identity(support.build(self.folder, "plain", defines=()))
        self.assertEqual(list(found), IDENTITY_KEYS)
        self.assertEqual((found["source_sha256"], found["fp_contract"]), ("unset", "unknown"))
        self.assertIn(found["compiler"], ("gcc", "clang"))
        self.assertTrue(found["compiler_version"])

    def test_the_two_definitions_are_reported(self):
        found = identity(support.build(self.folder, "declared"))
        self.assertEqual((found["source_sha256"], found["fp_contract"]), (support.source_sha256(), "off"))

    def test_fast_math_is_refused(self):
        source = support.ASSETS / "g4sim_digi/g4sim_digi.cc"
        done = subprocess.run([support.COMPILER, *support.FLAGS, "-ffast-math", "-fsyntax-only", "-I", str(source.parent), "-I",
                               str(support.ASSETS / "g4sim"), str(source)], capture_output=True, text=True, timeout=600, check=False)
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("-ffast-math", done.stderr)


@unittest.skipUnless(support.COMPILER and CMAKE, "no C++ compiler or no cmake")
class CmakeBuild(unittest.TestCase):
    def test_cmake_embeds_the_python_hash_and_a_rebuild_after_an_edit_the_new_one(self):
        with tempfile.TemporaryDirectory() as temporary:
            assets, build = Path(temporary) / "assets", Path(temporary) / "build"
            copy_sources(assets)
            self.assertEqual(support.source_sha256(assets), support.source_sha256())
            subprocess.run([CMAKE, "-S", str(assets / "g4sim_digi"), "-B", str(build), "-DCMAKE_BUILD_TYPE=Release"], check=True,
                           capture_output=True, timeout=600)
            subprocess.run([CMAKE, "--build", str(build)], check=True, capture_output=True, timeout=600)
            found = identity(build / "g4sim_digi")
            self.assertEqual(found["source_sha256"], support.source_sha256())
            self.assertEqual(found["fp_contract"], "off")
            for edited in ("g4sim_digi/g4sim_digi.cc", "g4sim/Philox.hh"):
                before = support.source_sha256(assets)
                with open(assets / edited, "a", encoding="utf-8") as handle:
                    handle.write("// an edit\n")
                later = time.time() + 2      # make compares whole seconds on some hosts: the edit must look newer
                os.utime(assets / edited, (later, later))
                subprocess.run([CMAKE, "--build", str(build)], check=True, capture_output=True, timeout=600)
                after = support.source_sha256(assets)
                self.assertNotEqual(after, before, edited)
                self.assertEqual(identity(build / "g4sim_digi")["source_sha256"], after, edited)


if __name__ == "__main__":
    unittest.main()
