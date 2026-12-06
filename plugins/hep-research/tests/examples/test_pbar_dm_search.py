"""cr-flux-fits P2: the usine provider 0.8.0 change of decisions.md escalation 74.

(1) a dark-matter halo source of antiprotons (transport block dark_matter; point parameters dm_mass_gev and
dm_sigmav_cm3_s), in USINE's 2D model only, refused in 1D; (2) declared per-set antiproton tables
('declared:<sha256>:<path>') whose digests the run record lists; and the condition of the decision: a request without
either translates, renders and records bit-identically to provider 0.7.0 (reference digests written from the 0.7.0
tree, tests/adapters/fixtures/cr_propagation/p2/no-dm-identity-0.7.0.json). Offline: no USINE run. The rendering
digests of transports with source abundances need USINE's inputs folder (HEP_USINE_DATA); without it only their
translation digests are compared, and the test says so in its subTest names.
The record digest leaves out versions.plugin (release metadata); its references were re-frozen at the RC3 merge,
translation and file digests unchanged (escalation 119, maintainer decision B)."""
import copy
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

PLUGIN = Path(__file__).resolve().parents[2]
ASSETS = PLUGIN / "adapters" / "cr-propagation" / "assets"
FIX = PLUGIN / "tests" / "adapters" / "fixtures" / "cr_propagation" / "p2"
for entry in (str(PLUGIN), str(ASSETS)):
    if entry not in sys.path:
        sys.path.insert(0, entry)
import usine_provider as prov  # noqa: E402
import usine_translate as tr  # noqa: E402

TABLE = FIX / "dm-spectrum-synthetic.json"
CASES = {c["name"]: c for c in json.loads((FIX / "no-dm-cases.json").read_text(encoding="utf-8"))["cases"]}


def declared(path: Path) -> str:
    return f"declared:{hashlib.sha256(path.read_bytes()).hexdigest()}:{path.resolve()}"


def dm_block(**over) -> dict:
    block = {"halo_profile": "nfw", "rs_kpc": 24.42, "rho_sun_gev_cm3": 0.3, "r_sun_kpc": 8.33, "r_core_kpc": 0.1,
             "annihilation_factor": 0.5, "spectrum_file": declared(TABLE), "mass_gev": 100.0, "sigmav_cm3_s": 3e-26}
    block.update(over)
    return block


def case(name: str, dark=None):
    c = copy.deepcopy(CASES[name])
    if dark is not None:
        c["request"]["transport"]["dark_matter"] = dark
    return c["request"], c["point"]


def spec_of(request, point):
    transport, notes = prov.transport_for(request, point)
    phi, mods = prov.run_options(point)
    return prov.point_spec(transport, "ptest", request["observables"], phi, mods, prov.numerics(point),
                           prov.point_abundances(point))


def fparser_eval(formula: str, **variables) -> float:
    """Evaluate the subset of fparser syntax the translator writes (if, exp, log, sqrt, max, ^) in Python."""
    py = formula.replace("^", "**")
    env = {"exp": math.exp, "log": math.log, "sqrt": math.sqrt, "max": max,
           "if_": lambda c, a, b: a if c else b, **variables}
    py = re.sub(r"\bif\(", "if_(", py)
    return eval(py, {"__builtins__": {}}, env)   # noqa: S307 - the translator's own formula, test only


class NoDarkMatterBitIdentical(unittest.TestCase):
    """Escalation 74 condition: without a dark-matter source or a declared table, 0.8.0 equals 0.7.0."""

    def test_translation_render_and_record_equal_0_7_0(self):
        ref = json.loads((FIX / "no-dm-identity-0.7.0.json").read_text(encoding="utf-8"))["digests"]
        cmd = [sys.executable, "-I", str(FIX / "no_dm_identity.py"), "--plugin-root", str(PLUGIN)]
        usine_inputs = os.environ.get("HEP_USINE_DATA")
        if usine_inputs and Path(usine_inputs).is_dir():
            cmd += ["--data-dir", usine_inputs]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300, cwd=tempfile.gettempdir())
        self.assertEqual(proc.returncode, 0, proc.stderr[-2000:])
        now = json.loads(proc.stdout)["digests"]
        self.assertEqual(set(now), set(ref))
        for name, row in now.items():
            for level, digest in row.items():
                with self.subTest(case=name, level=level):
                    self.assertEqual(digest, ref[name][level])
            if set(row) != set(ref[name]):
                with self.subTest(case=name, level="render and record (need HEP_USINE_DATA)"):
                    self.skipTest("HEP_USINE_DATA not set: rendering digests of this case not compared")

    def test_switch_off_and_no_dm_keys(self):
        req, pt = case("pbar-2d-raised")
        spec = spec_of(req, pt)
        self.assertFalse(spec["switches"]["IsPrimExotic"])
        self.assertNotIn("dark_matter", spec)
        self.assertNotIn("declared_inputs", spec)

    def test_version_is_0_8_1_with_dm_domain(self):
        decl = prov.declaration()
        self.assertEqual(decl["version"], "0.8.1")
        self.assertEqual(decl["domain"]["dm_mass_gev"], {"min": 5.0, "max": 100000.0})
        self.assertEqual(decl["domain"]["dm_sigmav_cm3_s"], {"min": 0.0, "max": 1e-22})


class DarkMatterSource(unittest.TestCase):

    def test_refused_in_1d(self):
        req, pt = case("pbar-1d-raised", dm_block())
        with self.assertRaisesRegex(tr.SpecError, "only in the 2D model"):
            spec_of(req, pt)

    def test_point_parameters_without_block_are_refused(self):
        req, pt = case("pbar-2d-raised")
        with self.assertRaisesRegex(prov.PointError, "no dark_matter block"):
            spec_of(req, dict(pt, dm_mass_gev=100.0, dm_sigmav_cm3_s=3e-26))

    def test_point_sets_mass_and_rate(self):
        req, pt = case("pbar-2d-raised", dm_block())
        spec = spec_of(req, dict(pt, dm_mass_gev=1000.0, dm_sigmav_cm3_s=1e-25))
        self.assertEqual(spec["dark_matter"]["mass_gev"], 1000.0)
        self.assertEqual(spec["dark_matter"]["sigmav_cm3_s"], 1e-25)

    def test_2d_translation_and_render(self):
        req, pt = case("pbar-2d-raised", dm_block())
        spec = spec_of(req, pt)
        dm = spec["dark_matter"]
        self.assertTrue(spec["switches"]["IsPrimExotic"])
        q = 0.5 * 3e-26 * (0.3 / 100.0) ** 2 * 1e6 * tr.MYR_S
        self.assertAlmostEqual(dm["q_per_gev_m3_myr"] / q, 1.0, places=12)
        self.assertEqual(dm["spectrum_file"]["sha256"], hashlib.sha256(TABLE.read_bytes()).hexdigest())
        spec["source_q"] = {"1H": 1.0}   # rendering only; the values are filled from USINE's inputs at prepare
        text = tr.render(spec, "<TOOL_HOME>/inputs", "<RUN_DIR>")["usine.init.par"]
        m = "Model2DKisoVc"
        for key, value in (("Species", "DM_HALO|1H-BAR"), ("SpectTempl", "DM_HALO|DMSPEC|q"),
                           ("SpatialTempl", "DM_HALO|DMHALO"), ("SpatialValsPerCR", "DM_HALO|-")):
            self.assertIn(f"{m} @ SrcSteadyState @ {key} @ M=1 @ {value}\n", text)
        self.assertIn("UsineRun @ OnOff @ IsPrimExotic @ M=0 @ true", text)
        # USINE V3.5 collects a subgroup's source names from the FIRST value of each multi-valued parameter
        # (TUModelBase::SetClass_ModelBaseDepMembers, TUInitParEntry::GetVal() = fVal[0]): both sources must be first
        # somewhere, or one is silently dropped (P2-r7 pilot, Slurm 8100049: 'ASTRO=1, DM=0').
        first = {}
        for ln in text.splitlines():
            if ln.startswith(f"{m} @ SrcSteadyState @ "):
                key = ln.split(" @ ")[2]
                first.setdefault(key, ln.split(" @ ")[4].split("|")[0])
        self.assertEqual(set(first.values()), {"ASTRO_STD", "DM_HALO"}, first)
        self.assertEqual(first["Species"], "DM_HALO")
        spectrum = re.search(r"TemplSpectrum @ DMSPEC @ Definition @ M=0 @ FORMULA\|(.*)\n", text).group(1)
        spatial = re.search(r"TemplSpatialDist @ DMHALO @ Definition @ M=0 @ FORMULA\|(.*)\n", text).group(1)
        qline = re.search(r"DM_HALO\|q\[SHARED:([^\]]+)\]", text).group(1)
        self.assertAlmostEqual(float(qline) / q, 1.0, places=12)
        nodes = dm["nodes"]
        for ekn in [nodes[0][0] * 0.5, nodes[0][0], nodes[3][0] * 1.01, nodes[len(nodes) // 2][0], nodes[-1][0],
                    nodes[-1][0] * 1.5, 1.0, 37.0]:
            want = dm_value = tr.dm_spectrum_value(nodes, ekn)
            got = fparser_eval(spectrum, q=1.0, Ekn=ekn)
            self.assertAlmostEqual(got, want, delta=1e-12 * max(abs(dm_value), 1e-300), msg=f"Ekn {ekn}")
        for (e, y) in nodes[1:-1]:
            self.assertAlmostEqual(tr.dm_spectrum_value(nodes, e) / y, 1.0, places=12)
        # the halo factor: 1 at r_sun (any slot pair carrying r and z), squared NFW shape, cored at r_core
        self.assertAlmostEqual(fparser_eval(spatial, t=8.33, x=0.0, y=0.0, z=0.0), 1.0, places=12)
        self.assertAlmostEqual(fparser_eval(spatial, t=0.0, x=8.33, y=0.0, z=0.0), 1.0, places=12)
        nfw = lambda r: 1.0 / (r / 24.42 * (1 + r / 24.42) ** 2)  # noqa: E731
        self.assertAlmostEqual(fparser_eval(spatial, t=3.0, x=0.0, y=4.0, z=0.0), (nfw(5.0) / nfw(8.33)) ** 2,
                               places=10)
        self.assertAlmostEqual(fparser_eval(spatial, t=0.0, x=0.0, y=0.0, z=0.0), (nfw(0.1) / nfw(8.33)) ** 2,
                               places=8)

    def test_spectrum_conversion(self):
        doc = json.loads(TABLE.read_text(encoding="utf-8"))
        nodes, _ = tr.dm_spectrum_nodes(TABLE, 100.0, "1H-bar")
        lx, row = doc["log10x"], doc["dN_dlog10x"][0]
        i = lx.index(-1.5)
        ek = 100.0 * 10 ** -1.5
        hit = [y for e, y in nodes if abs(e / ek - 1) < 1e-12]
        self.assertEqual(len(hit), 1)
        self.assertAlmostEqual(hit[0], row[i] / (ek * math.log(10.0)), places=15)

    def test_einasto(self):
        req, pt = case("pbar-2d-raised", dm_block(halo_profile="einasto", rs_kpc=28.44, einasto_alpha=0.17,
                                                  r_core_kpc=0.0))
        spec = spec_of(req, pt)
        f = tr.dm_spatial_formula(spec["dark_matter"], 15)
        ein = lambda r: math.exp(-(2 / 0.17) * ((r / 28.44) ** 0.17 - 1))  # noqa: E731
        self.assertAlmostEqual(fparser_eval(f, t=2.0, x=0.0, y=1.0, z=0.0), (ein(math.sqrt(5)) / ein(8.33)) ** 2,
                               places=10)

    def test_refusals(self):
        bad = {
            "mass not in the table": (dm_block(mass_gev=200.0), "not a mass of the declared table"),
            "no annihilation factor": ({k: v for k, v in dm_block().items() if k != "annihilation_factor"},
                                       "must be given"),
            "wrong digest": (dm_block(spectrum_file="declared:" + "0" * 64 + f":{TABLE.resolve()}"), "has sha256"),
            "relative path": (dm_block(spectrum_file="declared:" + "0" * 64 + ":rel/x.json"), "declared file is"),
            "unknown profile": (dm_block(halo_profile="burkert"), "halo_profile"),
            "cusp without core": (dm_block(r_core_kpc=0.0), "r_core_kpc must be > 0"),
            "extra key": (dm_block(einasto_alpha=0.17), "not read with halo_profile"),
            "negative rate": (dm_block(sigmav_cm3_s=-1e-26), ">= 0"),
        }
        for label, (block, msg) in bad.items():
            with self.subTest(label):
                req, pt = case("pbar-2d-raised", block)
                with self.assertRaisesRegex(tr.SpecError, msg):
                    spec_of(req, pt)

    def test_needs_antiprotons(self):
        req, pt = case("pbar-2d-raised", dm_block())
        req["transport"]["species"]["antiprotons"] = False
        with self.assertRaisesRegex(tr.SpecError, "species.antiprotons true"):
            spec_of(req, pt)


class DarkMatterSourceGuard(unittest.TestCase):
    """Preverify S3 (escalation 78): the DM source cannot be dropped silently, at translation (_dm_lines) or at run
    time (run_usine reads USINE's own source count). N4: declared files of one name refused. N5: r_core < r_sun."""

    M = "Model2DKisoVc"
    KEYS = ("Species", "SpectAbundInit", "SpectTempl", "SpectValsPerCR", "SpatialTempl", "SpatialValsPerCR")

    def dm(self):
        req, pt = case("pbar-2d-raised", dm_block())
        return spec_of(req, pt)["dark_matter"]

    def lines(self, drop=(), twice=(), cst=True):
        out = []
        for k in self.KEYS:
            if k in drop:
                continue
            out.append(f"{self.M} @ SrcSteadyState @ {k} @ M=1 @ ASTRO_STD|x")
            if k in twice:
                out.append(f"{self.M} @ SrcSteadyState @ {k} @ M=1 @ ASTRO_STD|y")
        if cst:
            out.append("TemplSpatialDist @ CST @ Definition @ M=0 @ FORMULA|1")
        return out

    def test_complete_template_takes_every_line(self):
        out = tr._dm_lines(self.lines(), self.M, self.dm(), 8)
        self.assertEqual(sum(1 for ln in out if " @ M=1 @ DM_HALO|" in ln), 6)
        self.assertEqual(sum(1 for ln in out if ln.startswith("TemplSpatialDist @ DMHALO @ Definition")), 1)

    def test_missing_or_repeated_anchor_refused(self):
        for label, kw in (("no SpatialValsPerCR", {"drop": ("SpatialValsPerCR",)}),
                          ("no Species", {"drop": ("Species",)}),
                          ("SpectTempl twice", {"twice": ("SpectTempl",)}),
                          ("no CST template", {"cst": False})):
            with self.subTest(label):
                with self.assertRaisesRegex(tr.SpecError, "exactly once"):
                    tr._dm_lines(self.lines(**kw), self.M, self.dm(), 8)

    def test_source_count_from_the_usine_log(self):
        self.assertEqual(tr.dm_sources_registered("x\n => 2 (ASTRO=1, DM=1)\n"), (True, [(1, 1)]))
        self.assertEqual(tr.dm_sources_registered(" => 1 (ASTRO=1, DM=0)\n"), (False, [(1, 0)]))
        self.assertEqual(tr.dm_sources_registered("no count here"), (False, []))

    def stand_in(self, td, spec, dm_count):
        """A stand-in binary that writes every expected output and USINE's run log with the given DM count."""
        names = " ".join(f"'{n}'" for n in tr.expected_outputs(spec))
        binary = Path(td) / "bin" / "usine"
        binary.parent.mkdir(exist_ok=True)
        binary.write_text("#!/bin/sh\nmkdir -p \"$3\"\ncd \"$3\" || exit 1\nfor f in " + names + "; do : > \"$f\"; done\n"
                          f"echo ' => {1 + dm_count} (ASTRO=1, DM={dm_count})' > {tr.USINE_RUN_LOG}\nexit 0\n",
                          encoding="utf-8")
        binary.chmod(0o755)
        return binary

    def test_run_not_ok_when_usine_drops_the_source(self):
        root = os.environ.get("HEP_USINE_DATA")
        if not root or not Path(root).is_dir():
            self.skipTest("HEP_USINE_DATA not set: prepare needs USINE's inputs folder")
        req, pt = case("pbar-2d-raised", dm_block())
        for count, want in ((1, True), (0, False)):
            with self.subTest(dm_count=count), tempfile.TemporaryDirectory() as td:
                spec = spec_of(req, pt)
                result = tr.run_usine(spec, Path(td) / "run", self.stand_in(td, spec, count), Path(root), timeout=60)
                self.assertEqual(result["ok"], want, result["log_tail"][:300])
                if not want:
                    self.assertIn("dark-matter source not registered", result["log_tail"])

    def test_declared_files_of_one_name_refused(self):
        with tempfile.TemporaryDirectory() as td:
            entries = {}
            for role, sub in (("pbar_production", "a"), ("pbar_tertiary", "b")):
                p = Path(td) / sub / "table.dat"
                p.parent.mkdir()
                p.write_text(f"# SYNTHETIC {sub}\n", encoding="utf-8")
                entries[role] = {"path": str(p), "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
            with self.assertRaisesRegex(tr.SpecError, "same file name|another declared table"):
                tr.declared_hashes({"declared_inputs": entries})
            del entries["pbar_tertiary"]
            self.assertEqual(len(tr.declared_hashes({"declared_inputs": entries})), 1)

    def test_core_inside_r_sun(self):
        for r_core in (8.33, 9.0):
            with self.subTest(r_core=r_core):
                req, pt = case("pbar-2d-raised", dm_block(r_core_kpc=r_core))
                with self.assertRaisesRegex(tr.SpecError, "r_core_kpc must be < r_sun_kpc"):
                    spec_of(req, pt)
        req, pt = case("pbar-2d-raised", dm_block(r_core_kpc=0.5))   # the centre-only core of P2-R7
        self.assertEqual(spec_of(req, pt)["dark_matter"]["r_core_kpc"], 0.5)


class DeclaredAntiprotonTables(unittest.TestCase):

    def test_declared_production_table_rendered_digested_and_recorded(self):
        with tempfile.TemporaryDirectory() as td:
            table = Path(td) / "dSdEProd_pbar_set_W17.dat"
            table.write_text("# SYNTHETIC stand-in for a per-set USINE-format table (adapter test)\n", encoding="utf-8")
            req, pt = case("pbar-1d-raised")
            req["transport"]["cross_sections"]["antiproton_production_set"] = declared(table)
            spec = spec_of(req, pt)
            dec = spec["declared_inputs"]["pbar_production"]
            self.assertEqual(dec, {"path": str(table.resolve()), "sha256": hashlib.sha256(table.read_bytes()).hexdigest()})
            self.assertNotIn("pbar_production", spec["usine_inputs"])
            spec["source_q"] = {"1H": 1.0}
            text = tr.render(spec, "<TOOL_HOME>/inputs", "<RUN_DIR>")["usine.init.par"]
            self.assertIn(f"Base @ XSections @ fProd @ M=1 @ {table.resolve()}\n", text)
            self.assertIn("<TOOL_HOME>/inputs/XS_ANTINUC/sigInelANN_pbar+HHe_Donato01.dat", text)
            hashes = tr.declared_hashes(spec)
            self.assertEqual(hashes, {f"<DECLARED>/{table.name}": dec["sha256"]})
            result = {"ok": True, "exit_status": 1, "seconds": 1.0, "inputs": {}, "outputs": {}, "command":
                      ["usine", "-l", "x", "y", "q", "0", "1", "1", "0"], "notes": [], "log_tail": "",
                      "usine_inputs": {}, "derived_inputs": {}, "declared_inputs": hashes}
            rec = tr.record(spec, result, Path("/nonexistent/usine"))
            self.assertIn({"path": f"<DECLARED>/{table.name}", "sha256": dec["sha256"], "declared": True},
                          rec["extension"]["input_manifest"])
            self.assertNotIn(td, json.dumps(rec["extension"]["input_manifest"]))
            table.write_text("changed\n", encoding="utf-8")
            with self.assertRaisesRegex(tr.SpecError, "changed"):
                tr.declared_hashes(spec)
            with self.assertRaisesRegex(tr.SpecError, "has sha256"):
                spec_of(req, pt)

    def test_dm_spectrum_file_listed_as_declared(self):
        req, pt = case("pbar-2d-raised", dm_block())
        spec = spec_of(req, pt)
        self.assertEqual(tr.declared_hashes(spec),
                         {f"<DECLARED>/{TABLE.name}": hashlib.sha256(TABLE.read_bytes()).hexdigest()})


class DeclaredBytesUsedAreTheBytesHashed(unittest.TestCase):
    """The approver's code-safety notes on 0.8.0 (P2-r4): no check-then-use window for a declared file."""

    def test_dm_spectrum_converted_from_the_hashed_bytes(self):
        path, digest, table_bytes = tr.declared_bytes(declared(TABLE), "t")
        self.assertEqual(hashlib.sha256(table_bytes).hexdigest(), digest)
        self.assertEqual(tr.dm_spectrum_nodes(table_bytes, 100.0, "1H-bar"), tr.dm_spectrum_nodes(TABLE, 100.0, "1H-bar"))
        with tempfile.TemporaryDirectory() as td:   # the translation never reads the table a second time
            table = Path(td) / TABLE.name
            table.write_bytes(TABLE.read_bytes())
            req, pt = case("pbar-2d-raised", dm_block(spectrum_file=declared(table)))
            real = tr.dm_spectrum_nodes
            calls = []
            tr.dm_spectrum_nodes = lambda src, *a: (calls.append(type(src)), real(src, *a))[1]
            try:
                spec = spec_of(req, pt)
            finally:
                tr.dm_spectrum_nodes = real
            self.assertTrue(calls)
            self.assertEqual(set(calls), {bytes})   # every conversion uses the bytes declared_bytes hashed
            self.assertEqual(spec["dark_matter"]["spectrum_file"]["sha256"], hashlib.sha256(table.read_bytes()).hexdigest())

    def test_declared_table_staged_into_the_run_directory(self):
        with tempfile.TemporaryDirectory() as td:
            table = Path(td) / "dSdEProd_pbar_set_W17.dat"
            table.write_text("# SYNTHETIC stand-in for a per-set USINE-format table (adapter test)\n", encoding="utf-8")
            req, pt = case("pbar-1d-raised")
            req["transport"]["cross_sections"]["antiproton_production_set"] = declared(table)
            spec = spec_of(req, pt)
            before = copy.deepcopy(spec)
            run_dir = Path(td) / "run"
            staged_spec = copy.deepcopy(spec)
            hashes = tr.declared_hashes(staged_spec, run_dir)
            self.assertEqual(spec, before)
            staged = run_dir.resolve() / "declared" / "pbar_production" / table.name
            self.assertEqual(staged_spec["declared_inputs"]["pbar_production"]["path"], str(staged))
            self.assertEqual(staged.read_bytes(), table.read_bytes())
            self.assertEqual(hashes, {f"<DECLARED>/{table.name}": hashlib.sha256(table.read_bytes()).hexdigest()})
            staged_spec["source_q"] = {"1H": 1.0}
            text = tr.render(staged_spec, "<TOOL_HOME>/inputs", str(run_dir.resolve()))["usine.init.par"]
            self.assertIn(f"Base @ XSections @ fProd @ M=1 @ {staged}\n", text)
            self.assertNotIn(str(table.resolve()) + "\n", text)
            table.write_text("changed after the translation\n", encoding="utf-8")   # the copy USINE reads is unchanged
            self.assertEqual(hashlib.sha256(staged.read_bytes()).hexdigest(), hashes[f"<DECLARED>/{table.name}"])

    def test_declared_table_with_source_abundances_records_after_run(self):
        """Escalation 85 (pilot P2-r27): run_usine staged a copy of the spec and filled source_q only there, so
        record() of the caller's spec raised. A stand-in binary (exit 0, no output) runs the real run_usine."""
        root = os.environ.get("HEP_USINE_DATA")
        if not root or not Path(root).is_dir():
            self.skipTest("HEP_USINE_DATA not set: source_q needs USINE's solar-system tables")
        with tempfile.TemporaryDirectory() as td:
            table = Path(td) / "dSdEProd_pbar_set_W17.dat"
            table.write_text("# SYNTHETIC stand-in for a per-set USINE-format table (adapter test)\n", encoding="utf-8")
            req, pt = case("pbar-1d-raised")
            req["transport"]["cross_sections"]["antiproton_production_set"] = declared(table)
            spec = spec_of(req, pt)
            self.assertTrue(spec.get("source_abundances"))
            self.assertNotIn("source_q", spec)
            binary = Path(td) / "bin" / "usine"
            binary.parent.mkdir()
            binary.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            binary.chmod(0o755)
            result = tr.run_usine(spec, Path(td) / "run", binary, Path(root), timeout=60)
            self.assertIn("source_q", spec)   # filled on the caller's spec, not only on the staged copy
            self.assertEqual(spec["declared_inputs"]["pbar_production"]["path"], str(table.resolve()))
            rec = tr.record(spec, result, binary)   # raised SpecError before the fix
            self.assertIn({"path": f"<DECLARED>/{table.name}", "sha256": hashlib.sha256(table.read_bytes()).hexdigest(),
                           "declared": True}, rec["extension"]["input_manifest"])


class SpectrumSupportFloor(unittest.TestCase):
    """Published tables (PPPC 4 DM ID, CosmiXs) have isolated zeros far below 1 MeV (8-decimal rounding, Monte Carlo
    statistics). A zero below the run's lowest antiproton energy is not a gap; one above it still is."""

    @staticmethod
    def table(row):
        lx = [-6.0 + 0.5 * i for i in range(len(row))]   # E_k = 100 GeV x: 1e-4 GeV, 3.2e-4 GeV, ...
        return json.dumps({"format": "dm-channel-spectrum/1", "species": "1H-bar", "x_definition": "E_k/m",
                           "masses_gev": [100.0], "log10x": lx, "dN_dlog10x": [row]}).encode()

    def test_zero_below_the_floor_is_cut_and_noted(self):
        table_bytes = self.table([1e-8, 0.0, 1e-6, 1e-4, 1e-2, 0.5, 0.3, 0.01, 0.0])   # zero at E_k = 3.2e-4 GeV
        with self.assertRaisesRegex(tr.SpecError, "without a gap"):
            tr.dm_spectrum_nodes(table_bytes, 100.0, "1H-bar")   # default floor 0: strict
        nodes, meta = tr.dm_spectrum_nodes(table_bytes, 100.0, "1H-bar", 0.05)
        self.assertAlmostEqual(nodes[0][0], 100.0 * 10 ** -5.0, places=12)
        self.assertEqual(len(nodes), 6)
        self.assertIn("not used", meta["support_note"])

    def test_zero_above_the_floor_is_still_a_gap(self):
        table_bytes = self.table([1e-8, 1e-7, 1e-6, 1e-5, 1e-4, 1e-2, 0.0, 0.3, 0.01])   # zero at E_k = 0.1 GeV
        with self.assertRaisesRegex(tr.SpecError, "without a gap at E_k in \\[0.05, inf\\] GeV"):
            tr.dm_spectrum_nodes(table_bytes, 100.0, "1H-bar", 0.05)

    def test_zero_above_the_ceiling_ends_the_support(self):
        table_bytes = self.table([1e-8, 1e-7, 1e-6, 1e-5, 1e-4, 1e-3, 1e-2, 0.1, 0.5, 0.6, 0.4, 0.0, 0.01])   # 0 at 31.6 GeV
        with self.assertRaisesRegex(tr.SpecError, "without a gap"):
            tr.dm_spectrum_nodes(table_bytes, 100.0, "1H-bar", 0.0, 50.0)
        nodes, meta = tr.dm_spectrum_nodes(table_bytes, 100.0, "1H-bar", 0.0, 20.0)
        self.assertAlmostEqual(nodes[-1][0], 10.0, places=12)
        self.assertIn("1 positive table values outside the support", meta["support_note"])

    def test_translation_uses_the_run_grid_floor(self):
        req, pt = case("pbar-2d-raised", dm_block())
        spec = spec_of(req, pt)
        self.assertEqual(spec["dark_matter"]["support_range_gev"],
                         [tr.antinuc_min(spec), spec["energy_grid"]["ekn_max_gev"]])
        spec["source_q"] = {"1H": 1.0}
        spec["energy_grid"] = dict(spec["energy_grid"], ekn_min_gev=spec["dark_matter"]["support_range_gev"][0] / 10)
        with self.assertRaisesRegex(tr.SpecError, "translate again"):
            tr.render(spec, "<TOOL_HOME>/inputs", "<RUN_DIR>")


class ChannelTableConverter(unittest.TestCase):
    """examples/pbar-dm-search/convert_dm_channel_table.py on SYNTHETIC tables in the PPPC 4 DM ID and CosmiXs
    layouts (no published numbers): the published values pass through unchanged and the provider reads the result."""

    def test_both_layouts(self):
        sys.path.insert(0, str(PLUGIN / "examples" / "pbar-dm-search"))
        try:
            import convert_dm_channel_table as conv
        finally:
            sys.path.pop(0)
        lx = [-3.0, -2.0, -1.0, 0.0]
        vals = {10.0: [0.01, 0.2, 0.3, 0.001], 100.0: [0.02, 0.4, 0.5, 0.002]}
        layouts = {
            "pppc": ("   mDM      Log[10,x]   q     b\n",
                     lambda m, x, v: f"   {m:g}   {x}   0.5   {v:.8f}\n"),
            "cosmixs": ("#DM     Log10[x]   dNdLog10x[q]   dNdLog10x[b]\n",
                        lambda m, x, v: f"{m:e} {x:e} 5.0e-01 {v:e}\n"),
        }
        with tempfile.TemporaryDirectory() as td:
            for fmt, (head, line) in layouts.items():
                table = Path(td) / f"{fmt}.dat"
                table.write_text(head + "".join(line(m, x, v) for m, row in vals.items() for x, v in zip(lx, row)),
                                 encoding="utf-8")
                doc = conv.convert(table, fmt, "b")
                self.assertEqual((doc["masses_gev"], doc["log10x"], doc["x_definition"]), ([10.0, 100.0], lx, "E_k/m"))
                self.assertEqual(doc["dN_dlog10x"], [vals[10.0], vals[100.0]])
                nodes, meta = tr.dm_spectrum_nodes(json.dumps(doc).encode(), 100.0, "1H-bar")
                self.assertAlmostEqual(nodes[1][1], 0.4 / (1.0 * math.log(10.0)), places=12)
                self.assertEqual(meta["channel"], "b")
                with self.assertRaises(SystemExit):
                    conv.convert(table, fmt, "W")



class SemiAnalyticThinDiscSolution(unittest.TestCase):
    """examples/pbar-dm-search/semi_analytic_2d.py, the independent solution of P2-R3 (c) (Barrau et al. 2002
    eqs. 6-8, A.3, A.7; Donato et al. 2004 eqs. 14-17): its known limits, offline and SYNTHETIC (no USINE run)."""

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(PLUGIN / "examples" / "pbar-dm-search"))
        try:
            import semi_analytic_2d as sa
        finally:
            sys.path.pop(0)
        cls.sa = sa
        cls.halo = sa.Halo("nfw", 24.42, 0.3, 8.33, 0.1, 100.0, 3e-26, 0.5)
        cls.flat = staticmethod(lambda e: 0.01 * np.ones_like(np.atleast_1d(e)))   # dN/dE_k 0.01 / GeV, SYNTHETIC

    @staticmethod
    def slab_density(q, K, V, L, h_gamma):
        """Exact 1D slab N(0) for a uniform source q in |z| < L, N(L) = 0, convection V sign(z) (with its 2 V delta(z)
        jump) and a thin-disc loss 2 h Gamma delta(z): K N'' - V N' = -q on 0 < z < L, -2K N'(0+) + 2(V + hG) N(0) = 0,
        solved here by hand (N = a + b exp(Vz/K) + q z / V, or a + b z - q z^2 / 2K at V = 0)."""
        if V == 0:
            return q * L ** 2 / (2 * K) / (1 + h_gamma * L / K)
        m = np.array([[-(V + h_gamma) / K, V / K - (V + h_gamma) / K], [1.0, math.exp(V * L / K)]])
        a, b = np.linalg.solve(m, np.array([-q / V, -q * L / V]))
        return a + b

    def transport(self, **over):
        kw = dict(K=lambda e: 0.3 * np.ones_like(np.atleast_1d(e)), wind_kpc_myr=0.01, L_kpc=10.0, R_kpc=20.0,
                  h_kpc=0.1, n_cm3={"H": 0.9, "He": 0.1},
                  sigma_ann=lambda e, t: {"H": 30.0, "He": 75.0}[t] * np.ones_like(np.atleast_1d(e)))
        kw.update(over)
        return self.sa.Transport(**kw)

    def test_one_dimensional_slab_limit(self):
        """R >> L, observer on the axis, uniform source: the Bessel sum equals the exact slab solution, with and
        without convection and disc annihilation."""
        sa = self.sa
        K, L, R, h, n = 0.3, 4.0, 400.0, 0.1, 4000
        zeta = sa.bessel_zeros(n)
        qi = 2.0 / (zeta * sa.special.j1(zeta))          # Fourier-Bessel coefficients of 1 on [0, R]
        z, wz = sa.vertical_grid(L)
        for V, gamma in ((0.0, 0.0), (0.01, 0.0), (0.01, 0.05), (0.0, 0.05), (0.05, 0.2)):
            with self.subTest(V=V, gamma=gamma):
                got = sa.mode_density_z0(np.tile(qi, (len(z), 1)), z, wz, K, V, L, R, h, gamma).sum()
                self.assertAlmostEqual(got / self.slab_density(1.0, K, V, L, h * gamma), 1.0, delta=1e-5)

    def test_single_mode_against_a_numerical_boundary_value_solution(self):
        """One Bessel mode with a non-uniform source: the closed form equals scipy's solve_bvp of
        K N'' - V N' - K k^2 N = -q(z), N(L) = 0, -2K N'(0) + (2V + 2hG) N(0) = 0."""
        from scipy.integrate import solve_bvp
        sa = self.sa
        K, V, L, R, h, gamma = 0.4, 0.02, 6.0, 20.0, 0.1, 0.03
        k = sa.bessel_zeros(1)[0] / R
        qz = lambda z: np.exp(-z / 1.5) + 0.2   # noqa: E731

        def ode(z, y):
            return np.vstack([y[1], (V * y[1] + K * k * k * y[0] - qz(z)) / K])

        def bc(ya, yb):
            return np.array([-2 * K * ya[1] + 2 * (V + h * gamma) * ya[0], yb[0]])
        zz = np.linspace(0.0, L, 400)
        sol = solve_bvp(ode, bc, zz, np.zeros((2, zz.size)), tol=1e-10, max_nodes=200000)
        self.assertTrue(sol.success, sol.message)
        z, wz = sa.vertical_grid(L)
        got = sa.mode_density_z0(qz(z)[:, None], z, wz, K, V, L, R, h, gamma, 1)[0]
        self.assertAlmostEqual(got / sol.sol(0.0)[0], 1.0, delta=1e-6)

    def test_hankel_projection(self):
        """Known transforms (J0(zeta_3 r/R) -> unit vector, 1 -> 2/(zeta J1(zeta))) and rho^2 reproduced at r_sun."""
        sa = self.sa
        R, n = 20.0, 100
        zeta = sa.bessel_zeros(n)
        unit = sa.hankel_coefficients(lambda r, z: sa.special.j0(zeta[2] * r / R), R, [0.0], n)[0]
        self.assertTrue(np.allclose(unit, np.eye(n)[2], atol=1e-10))
        one = sa.hankel_coefficients(lambda r, z: np.ones_like(r), R, [0.0], n)[0]
        self.assertTrue(np.allclose(one, 2.0 / (zeta * sa.special.j1(zeta)), rtol=1e-10, atol=1e-12))
        rc = self.halo.r_core_kpc
        for z in (1.0, 2.0, 5.0):   # nearer the disc the cored cusp needs far more orders (not a flux quantity)
            with self.subTest(z=z):
                q = sa.hankel_coefficients(self.halo.rho2_rel, R, [z], n,
                                           lambda zz: [math.sqrt(rc * rc - zz * zz)] if zz < rc else [])[0]
                rsun = self.halo.r_sun_kpc
                self.assertAlmostEqual(q @ sa.special.j0(zeta * rsun / R) / float(self.halo.rho2_rel(rsun, z)), 1.0,
                                       delta=1e-4)
        self.assertAlmostEqual(float(self.halo.rho2_rel(8.33, 0.0)), 1.0, places=12)
        self.assertEqual(float(self.halo.rho2_rel(0.0, 0.0)), float(self.halo.rho2_rel(0.06, 0.08)))   # flat core

    def test_bessel_order_convergence_and_quadrature(self):
        """On the P2-R3 geometry (L 10, R 20, h 0.1 kpc, observer 8.3 kpc) 100 orders are within 2e-3 of 200, and
        doubling the quadrature panels changes nothing at 1e-6 (checked with 50 orders)."""
        sa = self.sa
        tp = self.transport(wind_kpc_myr=2.0 * sa.KM_S_TO_KPC_MYR)
        e = np.array([10.0, 100.0])
        ex = sa.expand_halo(self.halo, 20.0, 10.0, 200)
        f100 = sa.pbar_lis_flux(e, tp, self.halo, self.flat, 8.3, 100, ex)
        f200 = sa.pbar_lis_flux(e, tp, self.halo, self.flat, 8.3, 200, ex)
        self.assertTrue(np.all(np.abs(f100 / f200 - 1) < 2e-3), f100 / f200)
        f50 = sa.pbar_lis_flux(e, tp, self.halo, self.flat, 8.3, 50, ex)
        fine = sa.pbar_lis_flux(e, tp, self.halo, self.flat, 8.3, 50, n_lin_r=400, n_lin_z=100)
        self.assertTrue(np.allclose(fine, f50, rtol=1e-6, atol=0), fine / f50)

    def test_linear_in_sigmav_and_inverse_square_in_mass(self):
        sa = self.sa
        tp = self.transport()
        e = np.array([20.0])
        ex = sa.expand_halo(self.halo, 20.0, 10.0, 50)
        base = sa.pbar_lis_flux(e, tp, self.halo, self.flat, 8.3, 50, ex)[0]
        h2 = copy.copy(self.halo)
        h2.sigmav_cm3_s *= 3.0
        self.assertAlmostEqual(sa.pbar_lis_flux(e, tp, h2, self.flat, 8.3, 50, ex)[0] / base, 3.0, places=12)
        h3 = copy.copy(self.halo)
        h3.mass_gev *= 2.0   # same dN/dE_k: the source scales as 1/M^2
        self.assertAlmostEqual(sa.pbar_lis_flux(e, tp, h3, self.flat, 8.3, 50, ex)[0] / base, 0.25, places=12)
        h4 = copy.copy(self.halo)
        h4.sigmav_cm3_s = 0.0
        self.assertEqual(sa.pbar_lis_flux(e, tp, h4, self.flat, 8.3, 50, ex)[0], 0.0)

    def test_units_end_to_end(self):
        """q equals the provider's normalisation, and a uniform source in a wide cylinder (R/L = 10, V_c = 0, no
        annihilation, observer on the axis) gives Phi = v/(4 pi) q dN/dE L^2 / (2K) in (GeV m^2 s sr)^-1."""
        sa = self.sa
        req, pt = case("pbar-2d-raised", dm_block())
        q_prov = spec_of(req, pt)["dark_matter"]["q_per_gev_m3_myr"]
        self.assertAlmostEqual(self.halo.q_norm_per_gev_m3_myr() / q_prov, 1.0, places=9)
        uniform = copy.copy(self.halo)
        uniform.rho2_rel = lambda r, z: np.ones_like(np.asarray(r, dtype=float))
        K, L = 0.3, 4.0
        tp = self.transport(wind_kpc_myr=0.0, sigma_ann=None, L_kpc=L, R_kpc=40.0)
        e = np.array([10.0])
        got = sa.pbar_lis_flux(e, tp, uniform, self.flat, 0.0, 400, n_lin_r=400)[0]
        v = sa.beta_of(10.0) * 299792458.0
        want = v / (4 * math.pi) * self.halo.q_norm_per_gev_m3_myr() * 0.01 * L ** 2 / (2 * K)
        self.assertAlmostEqual(got / want, 1.0, delta=1e-4)

    def test_compare_reads_a_provider_translation_and_judges_10_to_100_gev(self):
        """compare on a translation.json written by the provider (P2-R3 point: V_A 0, no tertiaries), a SYNTHETIC
        USINE-format cross-section table and SYNTHETIC D and E tables: within 5 % in 10-100 GeV passes whatever the
        rest; one judged bin 7 % off fails."""
        sa = self.sa
        req, pt = case("pbar-2d-raised", dm_block())
        spec = spec_of(req, pt)
        spec["transport_pars"]["Va"] = 0.0
        spec["switches"]["IsTertiaries"] = False
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            (td / "inputs" / "XS_ANTINUC").mkdir(parents=True)
            grid = 0.1 * 1e4 ** (np.arange(21) / 20)
            (td / "inputs" / "XS_ANTINUC" / "synthetic_ann.dat").write_text(
                "# SYNTHETIC annihilating cross sections for tests\nsigma    mb       H,He\n0.1 1000 21\n\n1H-bar\n"
                + "".join(f"{40 * e ** -0.4:.6e} {100 * e ** -0.4:.6e}\n" for e in grid), encoding="utf-8")
            spec["usine_inputs"] = dict(spec["usine_inputs"], pbar_inelastic_ann="XS_ANTINUC/synthetic_ann.dat")
            spec_e = {k: v for k, v in copy.deepcopy(spec).items() if k != "dark_matter"}
            (td / "D.json").write_text(json.dumps(spec), encoding="utf-8")
            (td / "E.json").write_text(json.dumps(spec_e), encoding="utf-8")
            tp, halo, spectrum, r_obs, nb, notes = sa.inputs_from_translation(spec, td / "inputs")
            self.assertEqual((tp.L_kpc, tp.R_kpc, tp.h_kpc, r_obs, nb), (10.0, 20.0, 0.1, 8.3, 100))
            self.assertAlmostEqual(tp.n_cm3["H"], 0.9, places=12)
            k_prov = fparser_eval(spec["K_formula"], **spec["transport_pars"], beta=sa.beta_of(50.0),
                                  Rig=float(sa.momentum_gev(50.0)))
            self.assertAlmostEqual(float(tp.K(50.0)) / k_prov, 1.0, places=12)
            self.assertAlmostEqual(tp.sigma_ann(10.0, "He")[0] / (100 * 10 ** -0.4), 1.0, places=6)
            nodes = spec["dark_matter"]["nodes"]
            for ek, y in nodes[1:-1:7]:
                self.assertAlmostEqual(float(spectrum(ek)[0]) / y, 1.0, places=12)
            ekn = np.geomspace(1.0, 79.0, 13)   # the SYNTHETIC spectrum's support ends at 79.4 GeV
            model = sa.pbar_lis_flux(ekn, tp, halo, spectrum, r_obs, nb)
            background = 1e-2 * ekn ** -2.8
            wobble = np.where((ekn >= 10) & (ekn <= 100), 1.0 + 0.03 * np.sin(ekn), 1.4)

            def table(path, flux):
                path.write_text("# USINE V3.5\n# Ekn [GeV/n]   TOA [GeV/n m^{2} s sr]^{-1}\n"
                                + "".join(f"{e:.6e}    {f:.6e}\n" for e, f in zip(ekn, flux)), encoding="utf-8")
            (td / "E" / "out").mkdir(parents=True)
            (td / "D" / "out").mkdir(parents=True)
            table(td / "E" / "out" / sa.LIS_PATTERN, background)
            table(td / "D" / "out" / sa.LIS_PATTERN, background + model * wobble)
            res = sa.compare(spec, td / "D", td / "E", td / "inputs", spec_e, convergence_factor=1)
            self.assertEqual(res["verdict"], "pass", res["worst_judged_bin"])
            self.assertEqual(res["n_judged_bins"], int(np.sum((ekn >= 10) & (ekn <= 100))))
            self.assertTrue(all(res["preconditions"].values()))
            self.assertFalse(all(r["within_tolerance"] for r in res["rows"]))   # outside 10-100 GeV: reported only
            k_bad = int(np.argmax(ekn >= 10)) + 1
            bad = np.where(np.arange(ekn.size) == k_bad, 1.07, wobble)
            table(td / "D" / "out" / sa.LIS_PATTERN, background + model * bad)
            res = sa.compare(spec, td / "D", td / "E", td / "inputs", spec_e, convergence_factor=1)
            self.assertEqual(res["verdict"], "fail")
            self.assertAlmostEqual(res["worst_judged_bin"]["ratio"], 1.07, places=4)
            self.assertAlmostEqual(res["worst_judged_bin"]["ekn_gev"] / ekn[k_bad], 1.0, places=6)
            ekn_all = ekn
            ekn = np.append(ekn_all[:-1], 90.0)   # a judged bin beyond the support: no ratio, listed, fails
            table(td / "E" / "out" / sa.LIS_PATTERN, np.ones(ekn.size))
            table(td / "D" / "out" / sa.LIS_PATTERN, np.ones(ekn.size))
            res = sa.compare(spec, td / "D", td / "E", td / "inputs", spec_e, convergence_factor=1)
            self.assertEqual((res["verdict"], res["judged_bins_without_model_flux"]), ("fail", [90.0]))
            ekn = ekn_all
            spec_va = copy.deepcopy(spec)
            spec_va["transport_pars"]["Va"] = 30.0
            table(td / "E" / "out" / sa.LIS_PATTERN, background)
            table(td / "D" / "out" / sa.LIS_PATTERN, background + model * wobble)
            res = sa.compare(spec_va, td / "D", td / "E", td / "inputs", spec_e, convergence_factor=1)
            self.assertEqual(res["verdict"], "fail")
            self.assertFalse(res["preconditions"]["D: V_A = 0"])

    def test_usine_donato01_table_is_read(self):
        """With USINE's inputs folder: the run's annihilating table parses (first and last tabulated values)."""
        root = os.environ.get("HEP_USINE_DATA")
        if not (root and Path(root).is_dir()):
            self.skipTest("HEP_USINE_DATA not set: USINE's Donato01 table not read")
        xs = self.sa.read_usine_xs_table(Path(root) / "XS_ANTINUC" / "sigInelANN_pbar+HHe_Donato01.dat")
        self.assertEqual(len(xs.ekn), 201)
        self.assertAlmostEqual(xs.ekn[0], 0.1, places=12)
        self.assertAlmostEqual(xs.ekn[-1], 1000.0, places=9)
        self.assertEqual((xs.sigma_mb["H"][0], xs.sigma_mb["He"][0]), (100.96, 254.4032))
        self.assertEqual(float(xs(0.05, "H")[0]), 0.0)
        self.assertTrue(np.all(np.diff(xs(np.geomspace(0.1, 300.0, 50), "H")) < 0))


if __name__ == "__main__":
    unittest.main()
