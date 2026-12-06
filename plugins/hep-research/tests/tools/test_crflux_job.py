"""tools/crflux_job.py (cr-flux-fits ENV, plan section 0.4 step 2): the job entry validates its site file, refuses a
binary whose sha256 differs, loads the listed modules in a clean shell, writes one JSON result per job, reports a
missing build dependency before any step runs, and enumerates the live test cases without running them. Nothing here
builds or runs USINE or DRAGON2, submits a job or opens a network connection."""
from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import crflux_job  # noqa: E402

TOOL = ROOT / "tools" / "crflux_job.py"
COMMIT = "a" * 40


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class Site:
    """A temporary site: a fake installation, a fake module system and a chunk output folder."""

    def __init__(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name).resolve()   # log_dir resolves; a TMPDIR behind a symlink must compare equal
        self.src = self.root / "usine"
        (self.src / "bin").mkdir(parents=True)
        (self.src / ".git").mkdir()
        (self.src / ".git" / "HEAD").write_text(COMMIT + "\n")
        self.binary = self.src / "bin" / "usine"
        self.binary.write_text("#!/bin/sh\nexit 1\n")
        (self.src / "inputs" / "XS_NUCLEI").mkdir(parents=True)
        (self.src / "inputs" / "init.TEST.par").write_text("par\n")
        (self.src / "inputs" / "XS_NUCLEI" / "sigInel.dat").write_text("xs\n")
        (self.src / "inputs" / "qi_CST_old.dat").write_text("stray cache\n")
        (self.src / ".git" / "config").write_text("[core]\n")
        self.init = self.root / "modules.sh"
        self.init.write_text('export MODULEPATH=/lmod/default\n'
                             'module() { if [ "$1" = load ]; then shift; for m in "$@"; do\n'
                             '  [ "$MODULEPATH" = /lmod/default ] && { echo "not in MODULEPATH: $m" >&2; return 1; }\n'
                             '  [ "$m" = broken/1 ] && { echo "no module $m" >&2; return 1; }\n'
                             '  export CRFLUX_FAKE_MODULES="${CRFLUX_FAKE_MODULES:+$CRFLUX_FAKE_MODULES:}$m"; done;\n'
                             '  elif [ "$1" = list ]; then echo "Currently Loaded: $CRFLUX_FAKE_MODULES" >&2;\n'
                             '  else echo "module $*: MODULEPATH=$MODULEPATH"; fi; }\n')
        self.chunk = self.root / "outputs" / "c0000"
        (self.chunk / ".run-x").mkdir(parents=True)
        self.out = self.chunk / ".run-x" / "out.json"
        self.path = self.root / "crflux-site.json"
        self.doc = {"format": "crflux-site/1",
                    "modules": {"init": str(self.init), "modulepath": [str(self.root / "modulefiles")],
                                "load": ["gcc/13.1.0", "root/v6.40.02"]},
                    "codes": {"usine": {"source": str(self.src), "prefix": str(self.src), "commit": COMMIT,
                                        "binary": str(self.binary), "sha256": sha(self.binary)}},
                    "variables": {"HEP_USINE_BIN": str(self.binary), "HEP_USINE_DATA": str(self.src)},
                    "live_tests": {"HEP_USINE_LIVE_TEST": "0"}}
        self.write()

    def write(self, **changes):
        self.doc.update(changes)
        self.path.write_text(json.dumps(self.doc))

    def cleanup(self):
        self.temp_dir.cleanup()


def cli(*argv):
    proc = subprocess.run([sys.executable, "-I", str(TOOL), *map(str, argv)], capture_output=True, text=True, timeout=300,
                          env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    return proc.returncode, json.loads(proc.stdout) if proc.stdout.strip() else {}


def inproc(*argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = crflux_job.main([str(a) for a in argv])
    return code, json.loads(buf.getvalue())


class SiteFileTests(unittest.TestCase):
    def setUp(self):
        self.s = Site()

    def tearDown(self):
        self.s.cleanup()

    def test_valid_site_checks_its_binaries(self):
        code, rep = cli("--site", self.s.path, "check-site")
        self.assertEqual((code, rep["status"]), (0, "ok"), rep)
        self.assertEqual(rep["binaries"], {"usine": sha(self.s.binary)})

    def test_invalid_site_files_are_refused_with_exit_2(self):
        bad = [{"format": "other"}, {"extra": 1}, {"variables": {"HEP_USINE_BIN": "relative/usine"}},
               {"variables": {"HEP_OTHER": "/x"}}, {"live_tests": {"HEP_USINE_LIVE_TEST": "yes"}},
               {"modules": {"init": "/x/../y", "modulepath": ["/m"], "load": ["gcc/13.1.0"]}},
               {"modules": {"init": "/x", "modulepath": ["/m"], "load": ["gcc 13; rm"]}},
               {"modules": {"init": "/x", "load": ["gcc/13.1.0"]}},
               {"modules": {"init": "/x", "modulepath": ["/a:/b"], "load": ["gcc/13.1.0"]}},
               {"codes": {"usine": {"source": "/a", "prefix": "/a", "commit": "fb53006d", "binary": "/a/b", "sha256": None}}}]
        original = json.loads(self.s.path.read_text())
        for change in bad:
            with self.subTest(change=change):
                self.s.write(**dict(original, **change))
                code, rep = cli("--site", self.s.path, "check-site")
                self.assertEqual((code, rep["status"]), (2, "error"), rep)

    def test_changed_binary_is_refused_before_anything_runs(self):
        self.s.binary.write_text("#!/bin/sh\nexit 0\n")
        code, rep = cli("--site", self.s.path, "usine-rerun", "--run", "harmonized-v1", "--out", self.s.out)
        self.assertEqual((code, rep["status"]), (3, "refused"), rep)
        self.assertIn("differs", rep["error"])
        self.assertFalse(self.s.out.exists())

    def test_a_run_needs_a_recorded_hash(self):
        doc = json.loads(self.s.path.read_text())
        doc["codes"]["usine"]["sha256"] = None
        self.s.write(**doc)
        code, rep = cli("--site", self.s.path, "usine-rerun", "--run", "0", "--out", self.s.out)
        self.assertEqual(code, 3, rep)
        self.assertIn("not built yet", rep["error"])

    def test_unknown_recorded_run_is_bad_input(self):
        code, rep = cli("--site", self.s.path, "usine-rerun", "--run", "99", "--out", self.s.out)
        self.assertEqual(code, 2, rep)

    def test_offset_moves_the_index_and_is_bounded(self):
        code, rep = cli("--site", self.s.path, "usine-rerun", "--run", "3", "--offset", "4", "--out", self.s.out)
        self.assertEqual(code, 2, rep)
        self.assertIn("--run 7", rep["error"])
        # 12 live USINE cases since cr-flux-fits N2 (its primary-flux and PRV cases; P1 added the 10th): 8 + 4 is past them
        code, rep = cli("--site", self.s.path, "live-test", "usine", "--case", "8", "--offset", "4", "--out", self.s.out)
        self.assertEqual(code, 2, rep)
        self.assertIn("--case 12", rep["error"])


class ModuleAndProbeTests(unittest.TestCase):
    def setUp(self):
        self.s = Site()

    def tearDown(self):
        self.s.cleanup()

    def test_modules_load_in_a_clean_shell(self):
        env, log = crflux_job.module_environment(crflux_job.load_site(self.s.path), crflux_job.base_environment())
        self.assertEqual(env["CRFLUX_FAKE_MODULES"], "gcc/13.1.0:root/v6.40.02")
        self.assertEqual(env["MODULEPATH"], str(self.s.root / "modulefiles"))
        self.assertIn("Currently Loaded", log)
        self.assertNotIn("CRFLUX_NOT_PASSED", env)

    def test_a_module_that_does_not_load_stops_the_job(self):
        self.s.write(modules={"init": str(self.s.init), "modulepath": ["/m"], "load": ["broken/1"]})
        with self.assertRaises(crflux_job.SiteError) as ctx:
            crflux_job.module_environment(crflux_job.load_site(self.s.path), crflux_job.base_environment())
        self.assertEqual(ctx.exception.code, 3)

    def test_probe_writes_the_synthetic_toy_and_node_facts(self):
        with mock.patch.object(crflux_job, "CLONE_HOSTS", ()), mock.patch.dict(os.environ, {"CRFLUX_NOT_PASSED": "1"}):
            code, rep = inproc("--site", self.s.path, "probe", "--start", 0, "--stop", 100, "--seed", 7, "--out", self.s.out)
        self.assertEqual(code, 0, rep)
        res = json.loads(self.s.out.read_text())
        self.assertEqual((res["n"], res["sum"], res["seed_sum"]), (100, sum(range(100)), 7))
        self.assertEqual(res["node"]["shared_fs"]["site_file_sha256"], sha(self.s.path))
        self.assertTrue(res["node"]["shared_fs"]["plugin_root_visible"])
        self.assertEqual(res["node"]["outbound_tcp"], {})
        self.assertIn("fitsio.h", res["node"]["dependencies"]["headers"])
        self.assertEqual(res["node"]["modules"]["status"], "loaded")
        self.assertIn("MODULEPATH after init: /lmod/default", res["node"]["modules"]["diagnostics"]["output"])

    def test_probe_records_a_failed_module_load_and_goes_on(self):
        self.s.write(modules={"init": str(self.s.init), "modulepath": [str(self.s.root)], "load": ["broken/1"]})
        with mock.patch.object(crflux_job, "CLONE_HOSTS", ()):
            code, rep = inproc("--site", self.s.path, "probe", "--start", 0, "--stop", 10, "--seed", 1, "--out", self.s.out)
        self.assertEqual(code, 0, rep)
        res = json.loads(self.s.out.read_text())
        self.assertEqual((res["n"], res["node"]["modules"]["status"]), (10, "failed"))
        self.assertIn("module spider broken/1", res["node"]["modules"]["diagnostics"]["output"])


class BuildTests(unittest.TestCase):
    def setUp(self):
        self.s = Site()

    def tearDown(self):
        self.s.cleanup()

    def test_source_at_another_commit_is_not_built(self):
        (self.s.src / ".git" / "HEAD").write_text("b" * 40 + "\n")
        code, rep = inproc("--site", self.s.path, "build", "usine", "--out", self.s.out)
        self.assertEqual(code, 0, rep)
        res = json.loads(self.s.out.read_text())
        self.assertEqual((res["status"], res["stage"]), ("failed", "source"))
        self.assertFalse((self.s.src / "build").exists())

    def test_missing_dragon2_dependency_is_reported_before_any_step(self):
        d2 = self.s.root / "dragon2"
        (d2 / ".git").mkdir(parents=True)
        (d2 / ".git" / "HEAD").write_text(COMMIT + "\n")
        doc = json.loads(self.s.path.read_text())
        doc["codes"]["dragon2"] = {"source": str(d2), "prefix": str(self.s.root / "d2-prefix"), "commit": COMMIT,
                                   "binary": str(self.s.root / "d2-prefix" / "bin" / "DRAGON"), "sha256": None}
        self.s.write(**doc)
        real = crflux_job.which
        with mock.patch.object(crflux_job, "which", lambda n, env: None if n == "gsl-config" else real(n, env)), \
                mock.patch.object(crflux_job, "find_header", lambda n, env: None):
            code, rep = inproc("--site", self.s.path, "build", "dragon2", "--out", self.s.out)
        self.assertEqual(code, 0, rep)
        res = json.loads(self.s.out.read_text())
        self.assertEqual(res["status"], "missing-dependency")
        self.assertTrue({"gsl-config", "fitsio.h", "gsl/gsl_vector.h"} <= set(res["missing"]))
        self.assertEqual(res["steps"], [])
        self.assertFalse((self.s.root / "d2-prefix" / "build").exists())

    def test_autotools_stamps_are_ordered_and_in_the_past(self):
        build = self.s.root / "d2build"
        (build / "m4").mkdir(parents=True)
        (build / "cparamlib").mkdir()
        for rel in ("aclocal.m4", "m4/ltversion.m4", "configure", "Makefile.in", "cparamlib/Makefile.in", "config.h.in"):
            (build / rel).write_text("x")
        import time as _time
        now = _time.time()
        crflux_job.stamp_autotools_order(build, now)
        mtime = {rel: (build / rel).stat().st_mtime for rel in ("aclocal.m4", "m4/ltversion.m4", "configure",
                                                                  "Makefile.in", "cparamlib/Makefile.in", "config.h.in")}
        self.assertTrue(all(m < now for m in mtime.values()), mtime)
        self.assertLess(mtime["aclocal.m4"], mtime["configure"])
        self.assertEqual(mtime["aclocal.m4"], mtime["m4/ltversion.m4"])
        self.assertLess(mtime["configure"], mtime["Makefile.in"])
        self.assertEqual(mtime["Makefile.in"], mtime["config.h.in"])
        probe = build / "conftest.file"  # what configure's sanity check creates: newer than configure
        probe.write_text("x")
        self.assertGreater(probe.stat().st_mtime, mtime["configure"])

    def test_root_config_shim_prints_the_old_version_form(self):
        real = self.s.root / "root-config"
        real.write_text('#!/bin/bash\nif [ "$1" = --version ]; then echo 6.40.02; else echo "args:$*"; fi\n')
        real.chmod(0o755)
        shim = self.s.root / "shim"
        shim.write_text(crflux_job.root_config_shim(str(real)))
        shim.chmod(0o755)
        self.assertEqual(subprocess.run([str(shim), "--version"], capture_output=True, text=True, timeout=60).stdout, "6.40/02\n")
        self.assertEqual(subprocess.run([str(shim), "--libs", "--version"], capture_output=True, text=True,
                                        timeout=60).stdout,
                         "args:--libs --version\n")


class BundleFitTests(unittest.TestCase):
    def test_no_shebang_so_an_execution_bundle_accepts_the_entry(self):
        self.assertFalse(TOOL.read_bytes().startswith(b"#!"))


class ScratchTests(unittest.TestCase):
    def test_tmpdir_is_private_and_inside_the_chunk_output_folder(self):
        s = Site()
        try:
            logs = crflux_job.log_dir(s.out)
            scratch = crflux_job.scratch_dir(logs)
            self.assertEqual(scratch.parent.parent, s.chunk)
            self.assertEqual(scratch.stat().st_mode & 0o777, 0o700)
            env, _ = crflux_job.job_environment(crflux_job.load_site(s.path), scratch)
            self.assertEqual(env["TMPDIR"], str(scratch))
        finally:
            s.cleanup()

    def test_every_job_environment_gets_the_chunk_scratch(self):
        import ast
        calls = [n for n in ast.walk(ast.parse(TOOL.read_text())) if isinstance(n, ast.Call)
                 and getattr(n.func, "id", None) == "job_environment"]
        self.assertTrue(calls)
        self.assertTrue(all(len(c.args) == 2 for c in calls), [c.lineno for c in calls if len(c.args) != 2])
        with self.assertRaises(TypeError):
            crflux_job.job_environment({})

    def test_build_sets_tmpdir_inside_the_chunk_output_folder(self):
        s = Site()
        seen = {}
        try:
            real = crflux_job.job_environment

            def spy(site, scratch):
                seen["scratch"] = scratch
                return real(site, scratch)
            (s.src / ".git" / "HEAD").write_text("b" * 40 + "\n")  # stops at the source check, after the environment
            with mock.patch.object(crflux_job, "job_environment", spy):
                inproc("--site", s.path, "build", "usine", "--out", s.out)
            self.assertEqual(seen["scratch"].parent.parent, s.chunk)
            self.assertEqual(seen["scratch"].name, "scratch")
        finally:
            s.cleanup()

    def test_no_mode_uses_the_nodes_local_temporary_folder(self):
        text = TOOL.read_text()
        self.assertNotIn("/var/tmp", text)
        self.assertNotIn("mkdtemp", text)


class UsineHomeTests(unittest.TestCase):
    def setUp(self):
        self.s = Site()
        self.site = crflux_job.load_site(self.s.path)
        self.logs = crflux_job.log_dir(self.s.out)

    def tearDown(self):
        self.s.cleanup()

    def test_home_links_every_input_but_the_bessel_caches(self):
        home = crflux_job.usine_home(self.site, self.logs)
        root = home["home"]
        self.assertEqual(root.parent, self.logs)
        self.assertFalse((root / "bin" / "usine").is_symlink())
        self.assertEqual(sha(root / "bin" / "usine"), sha(self.s.binary))
        for rel in ("inputs/init.TEST.par", "inputs/XS_NUCLEI/sigInel.dat"):
            self.assertTrue((root / rel).is_symlink(), rel)
            self.assertEqual(os.path.realpath(root / rel), str((self.s.src / rel).resolve()))
        self.assertFalse((root / "inputs" / "XS_NUCLEI").is_symlink())
        self.assertFalse(os.path.lexists(root / "inputs" / "qi_CST_old.dat"))
        self.assertEqual(home["guard"]["excluded_qi"], ["qi_CST_old.dat"])
        self.assertEqual((home["guard"]["links"], home["guard"]["qi_links"]), (3, 0))  # two inputs and .git
        env = crflux_job.home_environment({"PATH": "/usr/bin"}, home)
        self.assertEqual((env["USINE"], env["HEP_USINE_DATA"]), (str(root), str(root / "inputs")))
        self.assertEqual(env["HEP_USINE_BIN"], str(root / "bin" / "usine"))

    def test_guard_refuses_a_link_to_a_prefix_bessel_cache(self):
        home = crflux_job.usine_home(self.site, self.logs)
        os.symlink(self.s.src / "inputs" / "qi_CST_old.dat", home["inputs"] / "renamed.dat")
        with self.assertRaises(crflux_job.SiteError) as ctx:
            crflux_job.guard_home(home["home"], self.s.src)
        self.assertEqual(ctx.exception.code, 3)
        self.assertIn("qi cache", str(ctx.exception))

    def test_guard_refuses_links_outside_the_prefix_and_extra_real_files(self):
        home = crflux_job.usine_home(self.site, self.logs)
        os.symlink(self.s.path, home["inputs"] / "elsewhere.dat")
        with self.assertRaises(crflux_job.SiteError):
            crflux_job.guard_home(home["home"], self.s.src)
        (home["inputs"] / "elsewhere.dat").unlink()
        (home["inputs"] / "real.dat").write_text("x")
        with self.assertRaises(crflux_job.SiteError):
            crflux_job.guard_home(home["home"], self.s.src)

    def test_a_changed_prefix_binary_is_refused(self):
        doc = json.loads(self.s.path.read_text())
        doc["codes"]["usine"]["sha256"] = "0" * 64
        with self.assertRaises(crflux_job.SiteError) as ctx:
            crflux_job.usine_home(doc, self.logs)
        self.assertEqual(ctx.exception.code, 3)

    def test_record_sees_caches_written_in_the_home_and_a_changed_prefix(self):
        home = crflux_job.usine_home(self.site, self.logs)
        (home["inputs"] / "qi_CST_new.dat").write_text("cache\n")
        rec = crflux_job.home_record(home)
        self.assertTrue(rec["prefix_unchanged"], rec["prefix_changes"])
        self.assertEqual(rec["qi_written_in_home"], ["inputs/qi_CST_new.dat"])
        (self.s.src / "inputs" / "qi_CST_written_by_mistake.dat").write_text("cache\n")
        rec = crflux_job.home_record(home)
        self.assertFalse(rec["prefix_unchanged"])
        self.assertIn({"path": "inputs/qi_CST_written_by_mistake.dat", "change": "added"}, rec["prefix_changes"])
        self.assertTrue((self.logs / "usine-home.json").is_file())

    def test_qiz_caches_are_excluded_too(self):
        (self.s.src / "inputs" / "qiz_CST_old_zmax4.dat").write_text("stray\n")
        home = crflux_job.usine_home(self.site, self.logs)
        self.assertEqual(sorted(home["guard"]["excluded_qi"]), ["qi_CST_old.dat", "qiz_CST_old_zmax4.dat"])
        (home["inputs"] / "qiz_new.dat").write_text("cache\n")
        self.assertEqual(crflux_job.home_record(home)["qi_written_in_home"], ["inputs/qiz_new.dat"])

    def test_rerun_results_merge_across_chunks(self):
        from core.partition import engine
        a = crflux_job.mergeable({"status": "passed", "max_rel_diff": 0.0, "run": "x", "usine_home": {"prefix_unchanged": True}})
        b = crflux_job.mergeable({"status": "failed", "max_rel_diff": 2e-6, "run": "y", "usine_home": {"prefix_unchanged": True}})
        merged = engine._combine_with_rules([a, b], {"max_rel_diff": "max", "records": "concat", "status": "first"})
        self.assertEqual((merged["n_chunks"], merged["n_passed"], merged["n_failed"]), (2, 1, 1))
        self.assertEqual((merged["max_rel_diff"], [r["run"] for r in merged["records"]]), (2e-6, ["x", "y"]))

    def test_dragon2_guard_sees_a_write_into_its_prefix_or_data(self):
        prefix, data_folder = self.s.root / "d2", self.s.root / "d2src" / "data"
        (prefix / "bin").mkdir(parents=True)
        data_folder.mkdir(parents=True)
        (data_folder / "table.dat").write_text("x")
        site = dict(self.site, variables={"HEP_DRAGON2_DATA": str(data_folder)},
                    codes=dict(self.site["codes"], dragon2={"source": str(data_folder.parent), "prefix": str(prefix),
                                                            "commit": "a" * 40, "binary": str(prefix / "bin" / "DRAGON"),
                                                            "sha256": None}))
        guard = crflux_job.dragon2_guard(site)
        self.assertTrue(crflux_job.dragon2_record(guard)["prefix_unchanged"])
        (data_folder / "written.dat").write_text("y")
        rec = crflux_job.dragon2_record(guard)
        self.assertFalse(rec["prefix_unchanged"])
        self.assertEqual(rec["prefix_changes"][0]["path"], "written.dat")

    def test_a_changed_prefix_fails_the_chunk_with_exit_5(self):
        changed = {"status": "passed", "usine_home": {"prefix_unchanged": False, "prefix_changes": [{"path": "x"}]}}
        with mock.patch.object(crflux_job, "mode_usine_rerun", lambda args, site: dict(changed)):
            code, rep = inproc("--site", self.s.path, "usine-rerun", "--run", "0", "--out", self.s.out)
        self.assertEqual((code, rep["status"]), (5, "prefix-changed"))
        self.assertEqual(json.loads(self.s.out.read_text())["records"][0]["status"], "prefix-changed")


class DepsTests(unittest.TestCase):
    def setUp(self):
        self.s = Site()
        self.prefix = self.s.root / "deps"
        self.tarball = self.s.root / "gsl-2.8.tar.gz"
        self.tarball.write_bytes(b"not really a tarball")
        doc = json.loads(self.s.path.read_text())
        doc["deps"] = {"prefix": str(self.prefix),
                       "sources": {"gsl": {"version": "2.8", "tarball": str(self.tarball), "sha256": sha(self.tarball)}}}
        self.s.write(**doc)

    def tearDown(self):
        self.s.cleanup()

    def test_deps_block_is_validated(self):
        site = crflux_job.load_site(self.s.path)
        for bad in ({"prefix": "rel"}, {"prefix": "/p", "sources": {"zlib": {}}},
                    {"prefix": "/p", "sources": {"gsl": {"version": "x", "tarball": "/t", "sha256": "0" * 64}}}):
            with self.subTest(bad=bad), self.assertRaises(crflux_job.SiteError):
                doc = dict(site, deps=bad)
                self.s.path.write_text(json.dumps(doc))
                crflux_job.load_site(self.s.path)

    def test_the_deps_prefix_comes_first_once_it_exists(self):
        site = crflux_job.load_site(self.s.path)
        self.assertEqual(crflux_job.deps_environment({"PATH": "/usr/bin"}, site), {"PATH": "/usr/bin"})
        self.prefix.mkdir()
        env = crflux_job.deps_environment({"PATH": "/usr/bin"}, site)
        self.assertEqual(env["PATH"], f"{self.prefix}/bin:/usr/bin")
        self.assertEqual((env["CPATH"], env["LD_LIBRARY_PATH"]), (f"{self.prefix}/include", f"{self.prefix}/lib"))

    def test_a_tarball_with_another_hash_is_not_unpacked(self):
        self.tarball.write_bytes(b"changed")
        code, rep = inproc("--site", self.s.path, "build-deps", "--out", self.s.out)
        self.assertEqual(code, 0, rep)
        res = json.loads(self.s.out.read_text())
        self.assertEqual((res["status"], res["packages"]["gsl"]["steps"]), ("failed", []))
        self.assertFalse((self.prefix / "src").exists())

    def test_missing_zlib_for_cfitsio_is_reported_before_any_step(self):
        doc = json.loads(self.s.path.read_text())
        doc["deps"]["sources"]["cfitsio"] = {"version": "4.6.4", "tarball": str(self.tarball), "sha256": sha(self.tarball)}
        self.s.write(**doc)
        with mock.patch.object(crflux_job, "find_header", lambda n, env: None):
            code, rep = inproc("--site", self.s.path, "build-deps", "--out", self.s.out)
        res = json.loads(self.s.out.read_text())
        self.assertEqual((res["status"], res["missing"]), ("missing-dependency", ["zlib.h"]))

    def test_one_package_builds_alone_and_an_unlisted_one_is_refused(self):
        self.tarball.write_bytes(b"changed")
        code, rep = inproc("--site", self.s.path, "build-deps", "--package", "gsl", "--out", self.s.out)
        self.assertEqual(sorted(json.loads(self.s.out.read_text())["packages"]), ["gsl"])
        code, rep = inproc("--site", self.s.path, "build-deps", "--package", "cfitsio", "--out", self.s.out)
        self.assertEqual(code, 2, rep)


class CaseListTests(unittest.TestCase):
    def test_live_cases_name_existing_tests_of_the_live_classes(self):
        for target, classes in crflux_job.LIVE_CLASSES.items():
            code, rep = cli("live-test", target, "--list")
            self.assertEqual(code, 0, rep)
            self.assertEqual(rep["cases"], sorted(rep["cases"]))
            self.assertTrue(rep["cases"])
            self.assertEqual({c.split(".")[-2] for c in rep["cases"]}, set(classes))

    def test_recorded_runs_match_the_live_test_list(self):
        import tests.adapters.test_cr_propagation as live
        self.assertEqual(crflux_job.RERUN_RUNS, live.USINE_RUNS)
        self.assertEqual(crflux_job.USINE_RTOL, live.USINE_LIVE_RTOL)


class ToolModeTests(unittest.TestCase):
    def setUp(self):
        self.s = Site()

    def tearDown(self):
        self.s.cleanup()

    def test_a_script_outside_the_plugin_is_refused(self):
        outside = self.s.root / "x.py"
        outside.write_text("print('{}')\n")
        code, rep = cli("--site", self.s.path, "tool", outside, "--out", self.s.out)
        self.assertEqual(code, 2, rep)

    def test_tool_result_records_exit_status_and_json_output(self):
        code, rep = cli("--site", self.s.path, "tool", TOOL, "--site", self.s.path, "check-site", "--out", self.s.out)
        self.assertEqual(code, 0, rep)
        res = json.loads(self.s.out.read_text())
        self.assertEqual((res["exit_status"], res["output"]["status"]), (0, "ok"))
        self.assertEqual(res["tool"], "tools/crflux_job.py")


if __name__ == "__main__":
    unittest.main()
