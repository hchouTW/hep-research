"""cr-flux-fits P2: the usine provider 0.8.0 change of decisions.md escalation 74.

(1) a dark-matter halo source of antiprotons (transport block dark_matter; point parameters dm_mass_gev and
dm_sigmav_cm3_s), in USINE's 2D model only, refused in 1D; (2) declared per-set antiproton tables
('declared:<sha256>:<path>') whose digests the run record lists; and the condition of the decision: a request without
either translates, renders and records bit-identically to provider 0.7.0 (reference digests written from the 0.7.0
tree, tests/adapters/fixtures/cr_propagation/p2/no-dm-identity-0.7.0.json). Offline: no USINE run. The rendering
digests of transports with source abundances need USINE's inputs folder (HEP_USINE_DATA); without it only their
translation digests are compared, and the test says so in its subTest names."""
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

    def test_version_is_0_8_0_with_dm_domain(self):
        decl = prov.declaration()
        self.assertEqual(decl["version"], "0.8.0")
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


if __name__ == "__main__":
    unittest.main()
