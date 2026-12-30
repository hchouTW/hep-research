"""WP1: adapters/geant4 (Geant4 11.4.3 build, official examples, layered_sim runs, implementation checks, oracle).

Offline tests use a fake layered_sim executable (a Python script with the same file interface) and replay recorded real
runs from tests/adapters/fixtures/geant4/ (Geant4 11.4.3 on E2, 2026-10-21: the build records, excerpts of local
example outputs, layered_sim runs of the checks and the mirrors, paths written as ~ or <plugin root>). No test links,
imports or needs Geant4. Set HEP_GEANT4_LIVE_TEST=1 and HEP_GEANT4_CONFIG (a JSON {"build_record", "layered_sim"})
to rerun the live tests. All geometries are invented (SYNTHETIC) except the two example mirrors."""
import ast
import gzip
import hashlib
import json
import os
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[2]
ADAPTER = PLUGIN / "adapters" / "geant4"
ASSETS = ADAPTER / "assets"
FIX = PLUGIN / "tests" / "adapters" / "fixtures" / "geant4"
J14 = PLUGIN / "examples" / "geant4-thin-silicon"
sys.path.insert(0, str(PLUGIN))
from contracts.validate import validate_artifact  # noqa: E402

LIVE = os.environ.get("HEP_GEANT4_LIVE_TEST") == "1" and os.environ.get("HEP_GEANT4_CONFIG")

FAKE_SIM = r'''#!/usr/bin/env python3
"""Fake layered_sim: the real program's file interface with deterministic invented events (no Geant4)."""
import json, os, sys
DATA_VARS = ("G4NEUTRONHPDATA", "G4LEDATA", "G4LEVELGAMMADATA", "G4RADIOACTIVEDATA", "G4PARTICLEXSDATA", "G4PIIDATA",
             "G4REALSURFACEDATA", "G4SAIDXSDATA", "G4ABLADATA", "G4INCLDATA", "G4ENSDFSTATEDATA", "G4CHANNELINGDATA",
             "G4PARTICLEHPDATA", "G4NUDEXLIBDATA", "G4URRPTDATA", "GEANT4_DATA_DIR")
spec = json.load(open(sys.argv[1]))
if any(c.startswith("/fake/refuse") for c in spec.get("ui_commands", [])):
    print('LAYERED_SIM_STATUS {"status": "rejected", "error": "UI command refused"}')
    sys.exit(2)
slabs = []
for layer in spec["geometry"]["layers"]:
    for s in layer["slabs"]:
        if s["name"] not in slabs:
            slabs.append(s["name"])
cols = ["event", "chunk", "weight", "primary_pdg", "primary_ekin_MeV", "primary_x_mm", "primary_y_mm", "primary_z_mm",
        "primary_dx", "primary_dy", "primary_dz"]
for n in slabs:
    cols += [f"edep_{n}_MeV", f"chlen_{n}_mm", f"plen_{n}_mm"]
cols += ["edep_world_MeV", "leak_gamma_MeV", "leak_e_MeV", "leak_nu_MeV", "leak_other_MeV", "killed_booked_MeV",
         "killed_unbooked_MeV", "killed_eplus", "exit_ekin_MeV", "primary_eloss_MeV", "exit_dx", "exit_dy", "exit_dz",
         "primary_fate", "primary_end_x_mm", "primary_end_process", "n_sec_gamma", "n_sec_electron", "n_sec_positron",
         "n_sec_other"]
e0 = spec["gun"]["energy_MeV"]
first, n = spec["run"].get("first_event", 0), spec["run"]["events"]
with open(spec["output"]["csv"], "w") as fh:
    fh.write("# SIMULATION\n" + ",".join(cols) + "\n")
    for ev in range(first, first + n):
        dep = 0.001 * (1 + (ev * 7919) % 13) / len(slabs)
        row = [ev, spec["run"].get("chunk", 0), 1, 13, e0, -1, 0, 0, 1, 0, 0]
        for _ in slabs:
            row += [dep, 0.3, 0.3]
        loss = dep * len(slabs)
        row += [0, 0, 0, 0, e0 - loss, 0, 0, 0, e0 - loss, loss, 1, 0, 0, 1, 0.15, "Transportation", 0, 0, 0, 0]
        fh.write(",".join(map(str, row)) + "\n")
json.dump({"materials": [{"name": "G4_Si", "density_g_cm3": 2.33, "radiation_length_cm": 9.37,
                          "nuclear_interaction_length_cm": 46.5, "mean_excitation_energy_eV": 173.0}]},
          open(spec["output"]["materials"], "w"))
json.dump({"geant4_version": "fake", "before_initialization": {},
           "after_run": {k: os.environ[k] for k in DATA_VARS if k in os.environ}}, open(spec["output"]["datapaths"], "w"))
# adapter 0.2.0 side files: probe.json (a geometry tree that follows the spec), column_map.json, summary.json
out_dir = os.path.dirname(spec["output"]["csv"])
user = {m["name"]: m for m in spec.get("materials", [])}
ui = spec.get("ui_commands", [])
def mat(name):
    dens = 1e-25 if name == "G4_Galactic" else user.get(name, {}).get("density_g_cm3", 2.33)
    if "/fake/inconsistent" in ui and name == g["world"]["material"]:
        dens = 1.2e-3  # the probe sees air where spec/1 says vacuum
    return {"name": name, "density_g_cm3": float(dens).hex(), "state": "solid", "temperature_K": (293.15).hex(),
            "pressure_Pa": (101325.0).hex(), "mean_excitation_energy_eV": (173.0).hex(),
            "elements": [{"symbol": "Si", "z": (14.0).hex(), "a_g_mole": (28.0855).hex(), "mass_fraction": (1.0).hex()}]}
def box(hx, hy, hz):
    return {"type": "G4Box", "parameters": {"half_x_mm": float(hx).hex(), "half_y_mm": float(hy).hex(),
                                            "half_z_mm": float(hz).hex()}}
g = spec["geometry"]
defs = {s["name"]: s for layer in g["layers"] for s in layer["slabs"]}
stack = sum(layer.get("repeat", 1) * sum(s["thickness_mm"] for s in layer["slabs"]) for layer in g["layers"])
lat = g["lateral_mm"]
w = g["world"]
wx, wy, wz = (w["scale"] * stack, w["scale"] * lat, w["scale"] * lat) if "scale" in w else w["size_mm"]
lvs = [{"id": 0, "name": "World", "solid": box(wx / 2, wy / 2, wz / 2), "material": w["material"], "field": None,
        "user_limits": None, "region": "DefaultRegionForTheWorld"}]
for i, n in enumerate(slabs):
    lvs.append({"id": i + 1, "name": n, "solid": box(defs[n]["thickness_mm"] / 2, lat / 2, lat / 2),
                "material": defs[n]["material"], "field": None, "user_limits": None, "region": None})
zero = (0.0).hex()
pls = [{"name": "World", "copy_number": 0, "logical": 0, "mother_logical": None, "translation_mm": [zero] * 3,
        "rotation": None, "kind": "placement"}]
x, copy = -stack / 2, 0
for layer in g["layers"]:
    for _ in range(layer.get("repeat", 1)):
        for s in layer["slabs"]:
            t = s["thickness_mm"]
            pls.append({"name": s["name"], "copy_number": copy, "logical": slabs.index(s["name"]) + 1,
                        "mother_logical": 0, "translation_mm": [float(x + t / 2 + s.get("shift_mm", 0)).hex(), zero, zero],
                        "rotation": None, "kind": "placement"})
            x, copy = x + t, copy + 1
names = [w["material"]] + [defs[n]["material"] for n in slabs]
geometry = {"units": {"length": "mm"}, "logical_volumes": lvs, "placements": pls,
            "materials": [mat(n) for n in dict.fromkeys(names)], "global_field": None, "gdml_sha256": None}
probe = {"probe_version": "g4sim-probe/1", "engine": "geant4", "engine_version": "11.4.3", "recorded": True,
         "application_state": "GeomClosed", "couples": 2, "note": "fake", "geometry": geometry,
         "random_state_unchanged": True}
if "/fake/unrecorded" in ui:
    probe = {k: v for k, v in probe.items() if k != "geometry"}
    probe.update(recorded=False, application_state="Idle", couples=0)
json.dump(probe, open(os.path.join(out_dir, "probe.json"), "w"))
json.dump({"column_map_version": "simulation-columns/1", "producer": "fake layered_sim",
           "columns": [{"semantic": c, "column": c, "unit": "", "definition": "", "file": "csv",
                        "operation": {"kind": "rename"}} for c in cols]}, open(os.path.join(out_dir, "column_map.json"), "w"))
obs = spec["output"].get("observables")
if obs:
    sys.path.insert(0, "@PLUGIN@")
    from core.simulation import summary as S
    rows = []
    for line in open(spec["output"]["csv"]).read().splitlines()[2:]:
        r = {}
        for c, v in zip(cols, line.split(",")):
            try:
                r[c] = float(v)
            except ValueError:
                r[c] = v
        rows.append(r)
    b = spec["output"]["blocks"]
    doc = S.build(rows, obs, b["block_size"], b["blocks"], b.get("first_event", 0),
                  {"seeding": spec["run"].get("seeding", "stream"), "weight_column": "unit"},
                  {"name": "layered_sim", "version": "fake"})
    json.dump(doc, open(os.path.join(out_dir, "summary.json"), "w"))
print("LAYERED_SIM_STATUS {\"status\": \"ok\"}")
'''


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def run(script, *args, env=None, cwd=None, timeout=600):
    p = subprocess.run([sys.executable, "-B", str(script), *map(str, args)], capture_output=True, text=True,
                       timeout=timeout, env=env, cwd=cwd)
    try:
        out = json.loads(p.stdout)
    except ValueError:
        out = {"raw": p.stdout[-500:], "stderr": p.stderr[-500:]}
    return p.returncode, out


def asset(name):
    return ASSETS / name


def tree_hash(root):
    sys.path.insert(0, str(ASSETS))
    import geant4_build
    return geant4_build.tree_hash(Path(root))


class _Tmp(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.d = Path(self._t.name)

    def tearDown(self):
        self._t.cleanup()

    def write(self, name, doc):
        p = self.d / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(doc if isinstance(doc, str) else json.dumps(doc), encoding="utf-8")
        return p

    def fake_install(self):
        """A fake installation and its build record (one dataset, a geant4-config that prints 11.4.3)."""
        if getattr(self, "_install", None):
            return self._install
        inst = self.d / "install"
        ds = inst / "share" / "Geant4" / "data" / "G4EMLOW8.8"
        ds.mkdir(parents=True)
        (ds / "table.dat").write_text("fake data\n")
        (inst / "bin").mkdir()
        cfg = inst / "bin" / "geant4-config"
        cfg.write_text("#!/bin/sh\necho 11.4.3\n")
        cfg.chmod(cfg.stat().st_mode | stat.S_IEXEC)
        digest, n = tree_hash(ds)
        rec = json.loads((FIX / "records" / "geant4-build.computational-run.json").read_text(encoding="utf-8"))
        rec["extension"]["build"].update(install_prefix=str(inst), datasets=[
            {"name": "G4EMLOW", "version": "8.8", "envvar": "G4LEDATA", "path": str(ds), "content_sha256": digest,
             "n_files": n, "md5_verified": True}])
        rec["extension"]["build"]["geant4_config"]["version"] = "11.4.3"
        self._install = (self.write("build.json", rec), ds)
        return self._install

    def fake_exe(self):
        exe = self.d / "fake_layered_sim"
        exe.write_text(f"#!{sys.executable}\n" + FAKE_SIM.split("\n", 1)[1].replace("@PLUGIN@", str(PLUGIN)))
        exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
        return exe


def spec(**over):
    s = json.loads((FIX / "specs" / "overlap_shifted_slab.json").read_text(encoding="utf-8"))
    s["geometry"]["layers"][0]["slabs"][1].pop("shift_mm")
    s["note"] = "SYNTHETIC test spec"
    s["run"]["events"] = 40
    for k, v in over.items():
        s[k] = v
    return s


class Declaration(unittest.TestCase):
    def test_adapter_json_and_licence_boundary(self):
        doc = json.loads((ADAPTER / "adapter.json").read_text(encoding="utf-8"))
        self.assertEqual(doc["id"], "adapter:geant4")
        self.assertEqual(doc["owner_skill"], "hep-detector")
        lb = doc["licence_boundary"]
        for phrase in ("Geant4 Software License, Version 1.0, 28 June 2006", "Apache-2.0", "Geant4 itself is not bundled", "PYTHON-LICENSE.txt", "GEANT4-LICENSE.txt",
                       "separate executable", "JSON and CSV", "G5"):
            self.assertIn(phrase, lb)
        listed = set(doc["assets"])
        for src in ("CMakeLists.txt", "Spec.cc", "Detector.cc", "Physics.cc", "Actions.cc",
                    "layered_sim.cc", "spec.schema.json", "output.schema.json"):
            self.assertIn(f"assets/layered_sim/{src}", listed)
        # adapter 0.2.0 (A2.8): every file under g4sim/ and schemas/, and summary_from_csv.py, is an asset; adapter
        # 0.3.0 (B1.9): also every file under element_sim/ and simroot/, and element_spec.py; 0.4.0 (B2.9): every file
        # under simreco/ and simreco_spec.py; 0.6.0: g4sim/Geant4FromConfig.cmake (registered installations);
        # 0.17.0: geant4_run.py scan steps declare the executable and build record as native_inputs (PR #411);
        # 0.17.1: build and build-sim judge their inputs before checking for cmake; 0.18.0: the g4sim evaluator is
        # g4sim_simcal_eval.py (simcal rename); 0.19.0: the deprecated alias g4sim_calib_eval.py is removed (A47, A56);
        # 0.20.0: the S6 and S7 cases gates and their card extracts are assets (upload package), and
        # g4sim_inventory.py collect refuses a short source; 0.21.0 (simcal task g4sim-digi): g4sim_digi bit-identical with
        # the Python digitization on large counts, squares and refusals, --no-times, --quantile-draws/--quantile-channels,
        # --conditions, --source-sha256 and sources.txt, g5_confirmed.txt; g4sim_simcal_eval.py calls it (evaluator.digitizer);
        # 0.22.0 (FIX-GEANT4-ASYM): geant4_run.py table writes the coverage-0.90 interval as a '(+)'/'(-)' pair;
        # 0.22.1 (RNG-POISSON-LARGE-MEAN): g4sim_digi itself refuses a mean dark count above 1e12, as digitize.check_job does
        self.assertEqual(doc["version"], "0.22.1")
        on_disk = {f"assets/{p.relative_to(ASSETS)}" for d in ("g4sim", "schemas", "element_sim", "simroot", "simreco")
                   for p in (ASSETS / d).iterdir() if p.is_file()}
        self.assertLessEqual(on_disk | {"assets/summary_from_csv.py", "assets/element_spec.py",
                                        "assets/simreco_spec.py"}, listed)
        self.assertNotIn("assets/layered_sim/MiniJson.hh", listed)

    def test_adapter_python_imports_no_skill_script_and_no_geant4(self):
        for py in ASSETS.glob("*.py"):
            tree = ast.parse(py.read_text(encoding="utf-8"))
            mods = [a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names]
            mods += [n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module]
            with self.subTest(script=py.name):
                self.assertFalse([m for m in mods if m.split(".")[0] in ("skills", "geant4_benchmarks",
                                                                         "check_geant4_study", "geant4_pybind")], mods)

    def test_ui_commands_are_applied_after_the_physics_list_and_before_initialize(self):
        src = (ASSETS / "layered_sim" / "layered_sim.cc").read_text(encoding="utf-8")
        i_phys = src.index("rm->SetUserInitialization(phys)")
        i_ui = src.index("ui->ApplyCommand(cmd)")
        i_init = src.index('ui->ApplyCommand("/run/initialize")')
        self.assertLess(i_phys, i_ui)
        self.assertLess(i_ui, i_init)

    def test_no_replicas_and_every_slab_checked_for_overlaps(self):
        det = (ASSETS / "layered_sim" / "Detector.cc").read_text(encoding="utf-8")
        self.assertNotIn("G4PVReplica", det)
        self.assertIn("false, fPlacements, true);", det)  # pSurfChk on for every slab placement


class Build(_Tmp):
    def good(self):
        return json.loads(asset("build_spec.example.json").read_text(encoding="utf-8"))

    def test_bad_build_specs_are_rejected(self):
        bads = []
        for path, value in (("geant4.commit", "2ee379e6"), ("cmake_options.CMAKE_CXX_STANDARD", "14"),
                            ("cmake_options.GEANT4_INSTALL_DATA", "ON"), ("datasets.source", "ftp")):
            s = self.good()
            k1, k2 = path.split(".")
            s[k1][k2] = value
            bads.append(s)
        for bad in bads:
            with self.subTest(bad=bad):
                code, out = run(asset("geant4_build.py"), "build", "--spec", self.write("b.json", bad), "--work",
                                self.d / "w", "--record", self.d / "r.json")
                self.assertEqual(code, 2, out)
                self.assertEqual(out["status"], "rejected")

    def test_missing_git_exits_3(self):
        env = dict(os.environ, PATH=str(self.d / "empty"))
        code, out = run(asset("geant4_build.py"), "build", "--spec", asset("build_spec.example.json"), "--work",
                        self.d / "w", "--record", self.d / "r.json", env=env)
        self.assertEqual(code, 3, out)
        self.assertEqual(out["status"], "missing-dependency")

    def test_dataset_definitions_and_content_hash(self):
        sys.path.insert(0, str(ASSETS))
        import geant4_build
        src = self.d / "src" / "cmake" / "Modules"
        src.mkdir(parents=True)
        (src / "G4DatasetDefinitions.cmake").write_text(
            "geant4_add_dataset(\n  NAME      G4EMLOW\n  VERSION   8.8\n  FILENAME  G4EMLOW\n  EXTENSION tar.gz\n"
            "  ENVVAR    G4LEDATA\n  MD5SUM    0123456789abcdef0123456789abcdef\n  )\n")
        defs = geant4_build.dataset_definitions(self.d / "src")
        self.assertEqual(defs["G4EMLOW"]["envvar"], "G4LEDATA")
        self.assertEqual(defs["G4EMLOW"]["md5"], "0123456789abcdef0123456789abcdef")
        a = self.d / "a"
        a.mkdir()
        (a / "x").write_text("1")
        h1 = geant4_build.tree_hash(a)
        (a / "x").write_text("2")
        self.assertNotEqual(h1, geant4_build.tree_hash(a))

    def test_check_finds_a_changed_dataset(self):
        rec, ds = self.fake_install()
        code, out = run(asset("geant4_build.py"), "check", "--record", rec)
        self.assertEqual(code, 0, out)
        (ds / "table.dat").write_text("another copy\n")
        code, out = run(asset("geant4_build.py"), "check", "--record", rec)
        self.assertEqual(code, 1, out)
        self.assertTrue(out["differences"])

    def test_recorded_builds_match_and_validate(self):
        a = json.loads((FIX / "records" / "geant4-build.computational-run.json").read_text(encoding="utf-8"))
        b = json.loads((FIX / "records" / "geant4-build-clean-rebuild.computational-run.json").read_text(encoding="utf-8"))
        for rec in (a, b):
            self.assertTrue(validate_artifact(rec).ok)
            bd = rec["extension"]["build"]
            self.assertEqual(bd["commit"], "2ee379e6843e55b9c6bbb835d2a2b03cc998fef0")
            self.assertEqual(bd["geant4_config"]["version"], "11.4.3")
            self.assertEqual(bd["cmake_cxx_standard"], "17")
            self.assertTrue(all(d["md5_verified"] and d["n_files"] > 0 for d in bd["datasets"]))
            self.assertIn("information only", bd["geant4_config"]["check_datasets_note"])
            self.assertEqual(rec["status"], ["unvalidated"])
        self.assertEqual([d["content_sha256"] for d in a["extension"]["build"]["datasets"]],
                         [d["content_sha256"] for d in b["extension"]["build"]["datasets"]])
        self.assertNotIn("/" + "Users/", json.dumps(a) + json.dumps(b))  # split: the packaging scan reads this file


class Examples(_Tmp):
    def source_tree(self, overrides=None):
        """A fake Geant4 source tree whose reference outputs are the recorded local excerpts."""
        sys.path.insert(0, str(ASSETS))
        import geant4_examples as E
        src = self.d / "src"
        for name in ("B1", "B4a", "TestEm3", "TestEm5"):
            folder, *_rest = E.EXAMPLES[name]
            ref = src / "examples" / folder / E.EXAMPLES[name][3]
            ref.parent.mkdir(parents=True, exist_ok=True)
            text = (FIX / "out" / f"{name}-local.out").read_text(encoding="utf-8")
            for a, b in (overrides or {}).get(name, []):
                text = text.replace(a, b)
            ref.write_text(text, encoding="utf-8")
        return src

    def test_extractors_tag_run_ids_and_both_b1_formats(self):
        code, out = run(asset("geant4_examples.py"), "extract", "--example", "TestEm5", "--out-file",
                        FIX / "out" / "TestEm5-local.out")
        self.assertEqual(code, 0, out)
        self.assertEqual(sorted({q["run"] for q in out["quantities"]}), [0, 1, 2, 3, 4])
        text = (FIX / "out" / "B1-local.out").read_text(encoding="utf-8")
        self.assertIn("; rms =", text)
        ref_style = self.write("b1.out", text.replace("; rms =", "  rms ="))
        a = run(asset("geant4_examples.py"), "extract", "--example", "B1", "--out-file", FIX / "out" / "B1-local.out")[1]
        b = run(asset("geant4_examples.py"), "extract", "--example", "B1", "--out-file", ref_style)[1]
        self.assertEqual([q["value"] for q in a["quantities"]], [q["value"] for q in b["quantities"]])
        self.assertEqual(len(a["quantities"]), 2)

    def test_testem3_meanings(self):
        q = {(r["run"], r["quantity"]): r for r in run(asset("geant4_examples.py"), "extract", "--example", "TestEm3",
                                                       "--out-file", FIX / "out" / "TestEm3-local.out")[1]["quantities"]}
        self.assertFalse(q[(0, "eleak_MeV")]["compared"])  # anti-correlated with edep_total
        self.assertFalse(q[(1, "edep_total_MeV")]["compared"])  # biased run
        self.assertIn("not a standard error", q[(0, "resolution_G4_Pb_percent")]["se_formula"])
        rms = q[(0, "edep_rms_G4_Pb_MeV")]["value"]
        self.assertGreater(q[(0, "edep_G4_Pb_MeV")]["se"], rms / 10 * 0.99)  # RMS/sqrt(100) plus rounding

    def test_compare_passes_identical_and_flags_a_shift_then_pools_a_rerun(self):
        src = self.source_tree()
        local = FIX / "out" / "TestEm5-local.out"
        code, out = run(asset("geant4_examples.py"), "compare", "--source", src, "--local", f"TestEm5={local}")
        self.assertEqual(code, 0, out)
        self.assertTrue(all(abs(r["z"]) < 1e-9 for r in out["examples"]["TestEm5"]["rows"]))
        shifted = self.write("em5.out", local.read_text(encoding="utf-8").replace("6.348 keV", "6.548 keV"))
        code, out = run(asset("geant4_examples.py"), "compare", "--source", src, "--local", f"TestEm5={shifted}")
        self.assertEqual(code, 1, out)
        self.assertEqual(out["status"], "rerun-required")
        code, out = run(asset("geant4_examples.py"), "compare", "--source", src, "--local",
                        f"TestEm5={shifted},{local}")
        row = next(r for r in out["examples"]["TestEm5"]["rows"] if r["run"] == 0 and r["quantity"] == "edep_MeV")
        self.assertEqual(row["pooled"]["runs"], 2)  # pooled with the rerun, never replaced by it

    def test_b4a_smoke(self):
        src = self.source_tree()
        code, out = run(asset("geant4_examples.py"), "smoke", "--source", src, "--local", FIX / "out" / "B4a-local.out")
        self.assertEqual(code, 0, out)
        src = self.source_tree({"B4a": [("G4_Pb", "G4_Fe")]})
        code, out = run(asset("geant4_examples.py"), "smoke", "--source", src, "--local", FIX / "out" / "B4a-local.out")
        self.assertEqual(code, 1, out)
        self.assertFalse(out["checks"]["material_table_matches"])

    def test_recorded_comparison_table(self):
        t = json.loads((FIX / "records" / "examples-compare-s1.json").read_text(encoding="utf-8"))
        self.assertEqual(t["status"], "ok")
        self.assertEqual(t["m_compared"], 48)
        self.assertAlmostEqual(t["z_crit"], 3.2790243, places=6)
        for name, ex in t["examples"].items():
            for r in ex["rows"]:
                with self.subTest(example=name, run=r["run"], q=r["quantity"]):
                    self.assertIn("run", r)
                    self.assertTrue(r["se_formula"])
                    self.assertLessEqual(abs(r["z"]), t["z_crit"])
                    self.assertEqual(r["verdict"], "pass")


class RunAndPartition(_Tmp):
    def go(self, s, *extra, env=None, run_id="r1"):
        rec, _ = self.fake_install()
        sp = self.write(f"{run_id}.spec.json", s)
        return run(asset("geant4_run.py"), "run", "--spec", sp, "--exe", self.fake_exe(), "--build-record", rec,
                   "--work", self.d / "work", "--run-id", run_id, "--record", self.d / "art" / f"{run_id}.json",
                   "--created", "2026-10-21", *extra, env=env)

    def test_missing_executable_exits_3(self):
        rec, _ = self.fake_install()
        code, out = run(asset("geant4_run.py"), "run", "--spec", self.write("s.json", spec()), "--exe",
                        self.d / "none", "--build-record", rec, "--work", self.d / "w", "--run-id", "r", "--record",
                        self.d / "r.json")
        self.assertEqual(code, 3, out)
        self.assertEqual(out["status"], "missing-dependency")

    def test_bad_specs_are_rejected(self):
        bads = [spec(ui_commands=["/run/beamOn 10"]), spec(gun={"particle": "e-", "energy_MeV": -1}),
                spec(physics={"default_cut_mm": 1.0, "em_constructor": "G4EmStandardPhysics",
                              "reference_list": "FTFP_BERT"}),
                spec(unknown_key=1), spec(run={"events": 0, "seeds": [1, 2]})]
        for k, bad in enumerate(bads):
            with self.subTest(k=k):
                code, out = self.go(bad, run_id=f"bad{k}")
                self.assertEqual(code, 2, out)

    def test_mixture_materials_are_checked(self):
        alloy = {"name": "W_alloy", "density_g_cm3": 19.0,
                 "components": [{"material": "G4_W", "mass_fraction": 0.94}, {"material": "G4_Ni", "mass_fraction": 0.04},
                                {"material": "G4_Cu", "mass_fraction": 0.02}]}
        self.assertEqual(self.go(spec(materials=[alloy]), run_id="mix")[0], 0)
        bads = [{**alloy, "components": alloy["components"][:2]},  # fractions sum to 0.98
                {**alloy, "components": [{"material": "W_undefined", "mass_fraction": 0.5},
                                         {"material": "G4_Ni", "mass_fraction": 0.5}]},
                {**alloy, "z": 74, "a_g_mole": 183.84},  # one element and a mixture at once
                {**alloy, "components": [{"material": "G4_W", "mass_fraction": 1.0}]}]
        for k, bad in enumerate(bads):
            with self.subTest(k=k):
                code, out = self.go(spec(materials=[bad]), run_id=f"badmix{k}")
                self.assertEqual(code, 2, out)
                self.assertIn("materials[0]", out["error"])

    def test_run_writes_a_valid_unvalidated_record_with_a_simulation_block(self):
        code, out = self.go(spec(ui_commands=["/process/msc/Skin 1"]))
        self.assertEqual(code, 0, out)
        rec = json.loads((self.d / "art" / "r1.json").read_text(encoding="utf-8"))
        self.assertTrue(validate_artifact(rec).ok, validate_artifact(rec).as_dict())
        self.assertEqual(rec["status"], ["unvalidated"])
        self.assertEqual(rec["provenance"]["producer_skill"], "hep-detector")
        sim = rec["extension"]["simulation"]
        for k in ("geant4", "datasets", "physics", "ui_commands", "cuts", "step_limits", "spec_sha256",
                  "material_dump_sha256", "random", "events", "run_manager", "threads"):
            self.assertIn(k, sim)
        self.assertEqual(sim["ui_commands"], ["/process/msc/Skin 1"])
        self.assertTrue(all(d["path_match"] and d["content_match"] for d in sim["datasets"]))
        csv = (self.d / "work" / "r1" / "events.csv").read_text(encoding="utf-8").splitlines()
        self.assertEqual(csv[0], "# SIMULATION")
        eff = json.loads((self.d / "work" / "r1" / "spec.json").read_text(encoding="utf-8"))
        self.assertEqual(eff["output"]["csv"], "events.csv")  # no absolute path in the effective spec

    def test_another_copy_of_the_data_fails_the_run(self):
        other = self.d / "copy" / "G4EMLOW8.8"
        other.mkdir(parents=True)
        (other / "table.dat").write_text("fake data\n")
        code, out = self.go(spec(), "--data-override", f"G4LEDATA={other}")
        self.assertEqual(code, 1, out)
        rec = json.loads((self.d / "art" / "r1.json").read_text(encoding="utf-8"))
        self.assertIn("failed", rec["status"])
        self.assertTrue(rec["extension"]["simulation"]["data_path_problems"])

    def test_a_refusal_by_the_program_writes_no_record(self):
        code, out = self.go(spec(ui_commands=["/fake/refuse"]))
        self.assertEqual(code, 2, out)
        self.assertFalse((self.d / "art" / "r1.json").exists())

    def test_scan_writes_a_workflow_that_run_workflow_runs(self):
        rec, _ = self.fake_install()
        base = self.write("base.json", spec())
        grid = self.write("grid.json", {"name": "cuts", "parameters": {"physics.default_cut_mm": [1.0, 0.1]}})
        code, out = run(asset("geant4_run.py"), "scan", "--base", base, "--grid", grid, "--exe", self.fake_exe(),
                        "--build-record", rec, "--out-dir", self.d / "scan", "--events-per-second", "1000",
                        "--created", "2026-10-21")
        self.assertEqual(code, 0, out)
        code, out = run(PLUGIN / "skills" / "hep-computing" / "scripts" / "run_workflow.py",
                        self.d / "scan" / "workflow.json", "--work", self.d / "scan", "--created", "2026-10-21")
        self.assertEqual(code, 0, out)
        for sid in ("cuts-000", "cuts-001"):
            self.assertTrue((self.d / "scan" / "runs" / f"{sid}.computational-run.json").is_file())  # orchestration
            g4 = json.loads((self.d / "scan" / "records" / f"{sid}.computational-run.json").read_text(encoding="utf-8"))
            self.assertIn("simulation", g4["extension"])
        code, out = run(asset("geant4_run.py"), "scan", "--base", base, "--grid", grid, "--exe", self.fake_exe(),
                        "--build-record", rec, "--out-dir", self.d / "slow", "--events-per-second", "0.001")
        self.assertEqual(code, 2, out)
        self.assertIn("partition", out["error"])

    def test_scan_declares_its_executable_so_a_changed_binary_reruns(self):
        """T12 stage 2 fix round 1 (I1, N7 of t12-stage-plan.md): the scan's steps declare the executable and the build record as
        native_inputs, so run_workflow.py --incremental skips when nothing changed and reruns when the binary changes, with the
        executable outside home and under home (written ~/...). The runner runs in this process with a pinned release digest, as
        test_workflow_b1.py does: in a development tree INC-03 never skips."""
        import contextlib
        import importlib.util
        import io
        from unittest import mock
        spec_ = importlib.util.spec_from_file_location("run_workflow_g4scan", PLUGIN / "skills" / "hep-computing" / "scripts"
                                                       / "run_workflow.py")
        runner = importlib.util.module_from_spec(spec_)
        spec_.loader.exec_module(runner)
        runner.plugin_release = lambda root=None: {"release": "g4scan-test", "digest": "d" * 64, "source": "pinned by the test"}
        rec, _ = self.fake_install()
        base = self.write("base.json", spec())
        grid = self.write("grid.json", {"name": "cuts", "parameters": {"physics.default_cut_mm": [1.0]}})
        for case, home in (("outside home", self.d / "elsewhere"), ("under home", self.d)):
            with self.subTest(case=case):
                home.mkdir(exist_ok=True)
                env = {**os.environ, "HOME": str(home)}
                out_dir = self.d / f"scan-{case.replace(' ', '-')}"
                exe = self.fake_exe()
                code, out = run(asset("geant4_run.py"), "scan", "--base", base, "--grid", grid, "--exe", exe, "--build-record", rec,
                                "--out-dir", out_dir, "--events-per-second", "1000", "--created", "2026-11-13", env=env)
                self.assertEqual(code, 0, out)
                step = json.loads((out_dir / "workflow.json").read_text())["steps"][0]
                expected = [str(exe), str(rec)] if case == "outside home" else ["~" + str(exe)[len(str(home)):],
                                                                                "~" + str(rec)[len(str(home)):]]
                self.assertEqual(step["native_inputs"], expected)

                def go(*extra):
                    buffer = io.StringIO()
                    with mock.patch.dict(os.environ, {"HOME": str(home)}), contextlib.redirect_stdout(buffer):
                        code_ = runner.main([str(out_dir / "workflow.json"), "--work", str(out_dir), "--created", "2026-11-13",
                                             *extra])
                    return code_, json.loads(buffer.getvalue())
                self.assertEqual(go()[0], 0)
                code, out = go("--incremental")
                self.assertEqual((code, [s_.get("skipped", False) for s_ in out["steps"]]), (0, [True]), out)
                exe.write_text(exe.read_text() + "# rebuilt\n")
                code, out = go("--incremental")
                self.assertEqual((code, [s_.get("skipped", False) for s_ in out["steps"]]), (0, [False]), out)

    def test_partition_merge_equals_a_single_run_and_refuses_nothing_twice(self):
        rec, _ = self.fake_install()
        s = spec()
        s["run"]["events"] = 60
        sp = self.write("s.json", s)
        lp = PLUGIN / "skills" / "hep-computing" / "scripts" / "local_partition.py"
        man, state, work = self.d / "m.json", self.d / "state", self.d / "chunks"
        self.assertEqual(run(lp, "plan", "--job", "g4", "--items", 60, "--chunk-size", 25, "--seed", 3, "--out", man)[0], 0)
        q = shlex.quote  # the template is shlex-split, so fixed paths with spaces must be quoted
        cmd = (f"{q(sys.executable)} -B {q(str(asset('geant4_run.py')))} chunk --spec {q(str(sp))} --exe {q(str(self.fake_exe()))} "
               f"--build-record {q(str(rec))} --work {q(str(work))} --start {{start}} --stop {{stop}} --seed {{seed}} --id {{id}} --out {{out}}")
        code, out = run(lp, "run", "--manifest", man, "--state", state, "--cmd", cmd)
        self.assertEqual(code, 0, out)
        code, merged = run(lp, "merge", "--manifest", man, "--state", state, "--rule", "csv=concat", "--rule",
                           "records=concat")
        self.assertEqual(code, 0, merged)
        mfile = self.write("merged.json", merged)
        code, out = self.go(s, run_id="single")
        code, summ = run(asset("geant4_run.py"), "summarize", "--merged", mfile, "--work", work, "--single-record",
                         self.d / "art" / "single.json")
        self.assertEqual(code, 0, summ)
        self.assertEqual((summ["n_events"], summ["duplicate_events"], summ["events_in_csv"]), (60, 0, 60))
        self.assertTrue(all(abs(r["z"]) < 1e-9 for r in summ["comparison"]))  # the fake is event-number deterministic

    def test_reduce_is_byte_reproducible(self):
        self.go(spec())
        csv = self.d / "work" / "r1" / "events.csv"
        a = run(asset("geant4_run.py"), "reduce", "--csv", csv, "--columns", "event", "edep_Pb_MeV", "--out",
                self.d / "a.csv.gz")[1]
        b = run(asset("geant4_run.py"), "reduce", "--csv", csv, "--columns", "event", "edep_Pb_MeV", "--out",
                self.d / "b.csv.gz")[1]
        self.assertEqual(a["sha256"], b["sha256"])
        self.assertTrue(gzip.decompress((self.d / "a.csv.gz").read_bytes()).startswith(b"# SIMULATION\nevent,"))


OBS = [{"name": "dep", "source_column": "edep_Pb_MeV", "bins": {"lo": 0.0, "hi": 0.02, "width": 0.001},
        "thresholds": [0.005]},
       {"name": "loss_transmitted", "source_column": "primary_eloss_MeV", "bins": {"lo": 0.0, "hi": 0.02, "width": 0.001},
        "selection": [{"column": "primary_fate", "op": "==", "value": 1},
                      {"column": "primary_end_process", "op": "==", "value": "Transportation"}]}]
NEW_SPEC_FIELDS = {"run": ("seeding", "logical_run_seed"), "output": ("observables", "blocks", "debug_observable_dump")}


def a2_spec(**over):
    s = spec(**over)
    s["run"].update(seeding="per-event", logical_run_seed=12345)
    s.setdefault("output", {}).update(observables=json.loads(json.dumps(OBS)), blocks={"blocks": 4, "block_size": 10})
    return s


class BoundaryArtifacts(_Tmp):
    """Geant4 program A2 (adapter 0.2.0) with the fake layered_sim: new spec fields in all three places, the summary,
    column map and effective config of a run, the spec-v1/tree-v1 consistency check and the run record fields."""

    def go(self, s, run_id="r1", work="work"):
        rec, _ = self.fake_install()
        sp = self.write(f"{run_id}.spec.json", s)
        return run(asset("geant4_run.py"), "run", "--spec", sp, "--exe", self.fake_exe(), "--build-record", rec,
                   "--work", self.d / work, "--run-id", run_id, "--record", self.d / "art" / f"{run_id}.json",
                   "--created", "2026-10-24")

    def test_new_spec_fields_live_in_all_three_places(self):
        schema = json.loads((ASSETS / "layered_sim" / "spec.schema.json").read_text(encoding="utf-8"))
        spec_cc = (ASSETS / "layered_sim" / "Spec.cc").read_text(encoding="utf-8")
        run_py = (ASSETS / "geant4_run.py").read_text(encoding="utf-8")
        for section, keys in NEW_SPEC_FIELDS.items():
            for k in keys:
                with self.subTest(field=f"{section}.{k}"):
                    self.assertIn(k, schema["properties"][section]["properties"])
                    self.assertIn(f'"{k}"', spec_cc)
                    self.assertIn(f'"{k}"', run_py)

    def test_new_fields_are_accepted_and_unknown_or_broken_ones_refused(self):
        from contracts.schema import validate
        schema = str(ASSETS / "layered_sim" / "spec.schema.json")
        good = a2_spec()
        good["output"]["debug_observable_dump"] = True
        self.assertTrue(validate(good, schema).ok, validate(good, schema).errors[:3])
        self.assertEqual(self.go(good)[0], 0)
        bads = {"unknown run key": lambda s: s["run"].update(seedling="per-event"),
                "unknown output key": lambda s: s["output"].update(summary=True),
                "per-event without S": lambda s: s["run"].pop("logical_run_seed"),
                "bad seeding": lambda s: s["run"].update(seeding="per-job"),
                "blocks without observables": lambda s: s["output"].pop("observables"),
                "unknown column": lambda s: s["output"]["observables"][0].update(source_column="edep_W_MeV"),
                "dump without observables": lambda s: (s["output"].pop("observables"), s["output"].pop("blocks"),
                                                       s["output"].update(debug_observable_dump=True)),
                "one block": lambda s: s["output"]["blocks"].update(blocks=1),
                "blocks start after the run": lambda s: s["output"]["blocks"].update(first_event=5),
                "string source column": lambda s: s["output"]["observables"][0].update(
                    source_column="primary_end_process"),
                "contains on a number column": lambda s: s["output"]["observables"][0].update(
                    selection=[{"column": "primary_pdg", "op": "contains", "value": 2}]),
                "contains with a numeric value": lambda s: s["output"]["observables"][0].update(
                    selection=[{"column": "primary_end_process", "op": "contains", "value": 5}])}
        for name, mutate in bads.items():
            s = a2_spec()
            mutate(s)
            with self.subTest(bad=name):
                code, out = self.go(s, run_id="bad")
                self.assertEqual(code, 2, out)
                if name.startswith("unknown") and "key" in name:
                    self.assertFalse(validate(s, schema).ok)

    def test_run_record_carries_the_boundary_artifacts_argv_and_release(self):
        code, out = self.go(a2_spec())
        self.assertEqual(code, 0, out)
        rec = json.loads((self.d / "art" / "r1.json").read_text(encoding="utf-8"))
        self.assertTrue(validate_artifact(rec).ok, validate_artifact(rec).as_dict())
        ext, sim = rec["extension"], rec["extension"]["simulation"]
        self.assertTrue(ext["argv"][1].endswith("geant4_run.py"))
        self.assertIn(ext["argv"][1], ext["script_sha256"])
        self.assertIn("plugin_release", rec["versions"])
        self.assertEqual(sim["seeding"], "per-event")
        for k in ("summary", "column_map", "effective_config"):
            self.assertIn(k, sim)
        self.assertEqual(sim["summary"]["sha256"], ext["output_hashes"]["r1/summary.json"])
        summ = json.loads((self.d / "work" / "r1" / "summary.json").read_text(encoding="utf-8"))
        self.assertEqual(summ["run"]["run_record"], {"artifact_id": "geant4-run-r1"})
        self.assertEqual(summ["run"]["settings"]["particle"], sim["gun"]["particle"])
        self.assertTrue(summ["run"]["datasets_content_match"])
        self.assertEqual(sim["summary"]["sha256"], sha256(self.d / "work" / "r1" / "summary.json"))
        ec = sim["effective_config"]
        stored = json.loads((self.d / "work" / ec["ref"]).read_text(encoding="utf-8"))
        self.assertEqual(stored["config_sha256"], ec["config_sha256"])
        self.assertEqual(stored["seeding"], {"mode": "per-event", "logical_run_seed": 12345})
        self.assertTrue(any(k.startswith("g4sim/") for k in sim["program"]["sources_sha256"]))

    def test_the_study_check_reads_the_layered_sim_summary(self):
        """Found by the A8 new-problem run: the study check read run fields only summary_from_csv.py wrote."""
        s = a2_spec()
        self.assertEqual(self.go(s)[0], 0)
        sys.path.insert(0, str(PLUGIN / "skills" / "hep-detector" / "scripts"))
        import check_geant4_study as C
        study = {"physics": {"layered_sim": s}, "observables": json.loads(json.dumps(OBS)), "blocks": {"K": 4},
                 "convergence_plan": {}}
        summ = C.load_summary(str(self.d / "work" / "r1" / "summary.json"), study)
        self.assertEqual(summ["run_record"]["artifact_id"], "geant4-run-r1")
        self.assertEqual(C.check_records(study, [summ]), [])

    def test_an_effective_config_is_stored_once_per_content(self):
        s1, s2 = a2_spec(), a2_spec()
        s2["run"]["seeds"] = [7, 8]  # stream seeds are not part of the configuration
        self.assertEqual(self.go(s1, run_id="a")[0], 0)
        self.assertEqual(self.go(s2, run_id="b")[0], 0)
        ra = json.loads((self.d / "art" / "a.json").read_text(encoding="utf-8"))["extension"]["simulation"]
        rb = json.loads((self.d / "art" / "b.json").read_text(encoding="utf-8"))["extension"]["simulation"]
        self.assertEqual(ra["effective_config"]["config_sha256"], rb["effective_config"]["config_sha256"])
        self.assertEqual(len(list((self.d / "work" / "effective_configs").glob("*.json"))), 1)
        s3 = a2_spec()
        s3["physics"]["default_cut_mm"] = 0.05  # not seen by the fake's probe: the seeding differs instead
        s3["run"]["logical_run_seed"] = 99
        self.assertEqual(self.go(s3, run_id="c")[0], 0)
        self.assertEqual(len(list((self.d / "work" / "effective_configs").glob("*.json"))), 2)

    def test_a_deliberate_inconsistency_between_spec_v1_and_tree_v1_is_refused(self):
        s = a2_spec()
        s["geometry"]["world"]["material"] = "G4_Galactic"
        self.assertEqual(self.go(s, run_id="vacuum")[0], 0)  # consistent: both isolated for the whole stack
        s["ui_commands"] = ["/fake/inconsistent"]  # the probe sees air where spec/1 says vacuum
        code, out = self.go(s)
        self.assertEqual(code, 2, out)
        self.assertIn("tree-v1", out["error"])
        self.assertFalse((self.d / "art" / "r1.json").exists())

    def test_an_unrecorded_probe_cannot_upgrade(self):
        code, out = self.go(a2_spec(ui_commands=["/fake/unrecorded"]))
        self.assertEqual(code, 0, out)
        sim = json.loads((self.d / "art" / "r1.json").read_text(encoding="utf-8"))["extension"]["simulation"]
        self.assertEqual((sim["effective_config"]["recorded"], sim["effective_config"]["source"]), (False, "declared"))
        sys.path.insert(0, str(PLUGIN / "skills" / "hep-detector" / "scripts"))
        import geant4_benchmarks as G
        conf = G.configuration({"benchmark": "stopping-power", "run_record": "art/r1.json", "target_slabs": ["Pb"]},
                               self.d)
        self.assertIsNone(conf["configuration"])
        self.assertIn("cannot upgrade", conf["configuration_gap"])

    def test_a_tree_v1_record_gives_a_tree_v1_configuration(self):
        self.assertEqual(self.go(a2_spec())[0], 0)
        sys.path.insert(0, str(PLUGIN / "skills" / "hep-detector" / "scripts"))
        import geant4_benchmarks as G
        conf = G.configuration({"benchmark": "stopping-power", "run_record": "art/r1.json", "target_slabs": ["Pb"]},
                               self.d)
        self.assertEqual(conf["hash_scheme"], "tree-v1")

    def test_partition_summaries_merge_without_reading_a_csv(self):
        rec, _ = self.fake_install()
        s = a2_spec()
        s["run"]["events"] = 40
        sp = self.write("s.json", s)
        lp = PLUGIN / "skills" / "hep-computing" / "scripts" / "local_partition.py"
        man, state, work = self.d / "m.json", self.d / "state", self.d / "chunks"
        self.assertEqual(run(lp, "plan", "--job", "g4", "--items", 40, "--chunk-size", 10, "--seed", 3, "--out", man)[0], 0)
        q = shlex.quote  # the template is shlex-split, so fixed paths with spaces must be quoted
        cmd = (f"{q(sys.executable)} -B {q(str(asset('geant4_run.py')))} chunk --spec {q(str(sp))} --exe {q(str(self.fake_exe()))} "
               f"--build-record {q(str(rec))} --work {q(str(work))} --start {{start}} --stop {{stop}} --seed {{seed}} --id {{id}} --out {{out}}")
        self.assertEqual(run(lp, "run", "--manifest", man, "--state", state, "--cmd", cmd)[0], 0)
        code, merged = run(lp, "merge", "--manifest", man, "--state", state, "--rule", "csv=concat", "--rule",
                           "records=concat", "--rule", "summaries=concat")
        self.assertEqual(code, 0, merged)
        mfile = self.write("merged.json", merged)
        for f in work.glob("c*/events.csv"):
            f.unlink()  # the summary path must not need them
        code, summ = run(asset("geant4_run.py"), "summarize", "--merged", mfile, "--work", work)
        self.assertEqual(code, 0, summ)
        self.assertEqual((summ["source"], summ["summaries"], summ["events_in_blocks"]), ("summaries", 4, 40))
        self.assertEqual(self.go(s, run_id="single")[0], 0)
        single = json.loads((self.d / "work" / "single" / "summary.json").read_text(encoding="utf-8"))
        sys.path.insert(0, str(PLUGIN))
        from core.simulation import estimates
        want = estimates.estimate(single, {"name": "dep", "estimator": "mean"})
        self.assertAlmostEqual(summ["observables"]["dep"]["mean"], want["value"], places=12)

    def test_scan_writes_per_event_specs_for_new_studies(self):
        rec, _ = self.fake_install()
        base = self.write("base.json", spec())
        grid = self.write("grid.json", {"name": "cuts", "parameters": {"physics.default_cut_mm": [1.0, 0.1]}})
        sys.path.insert(0, str(PLUGIN))
        from core.simulation.seeds import logical_run_seed
        for seeding, want in (("per-event", "per-event"), ("stream", None)):
            out_dir = self.d / f"scan-{seeding}"
            code, out = run(asset("geant4_run.py"), "scan", "--base", base, "--grid", grid, "--exe", self.fake_exe(),
                            "--build-record", rec, "--out-dir", out_dir, "--events-per-second", "1000",
                            *(["--seeding", seeding] if seeding == "stream" else []))
            self.assertEqual(code, 0, out)
            s0 = json.loads((out_dir / "specs" / "cuts-000.json").read_text(encoding="utf-8"))
            self.assertEqual(s0["run"].get("seeding"), want)
            if want:
                self.assertEqual(s0["run"]["logical_run_seed"], logical_run_seed("cuts", "scan", "cuts-000"))

    def test_scan_gives_each_point_its_own_seed_when_the_base_seeds_per_event(self):
        """Review finding (A8): a base spec with per-event seeding gave every point the base's S."""
        rec, _ = self.fake_install()
        base_spec = spec()
        base_spec["run"].update(seeding="per-event", logical_run_seed=12345)
        base = self.write("base-pe.json", base_spec)
        grid = self.write("grid.json", {"name": "cuts", "parameters": {"physics.default_cut_mm": [1.0, 0.1]}})
        out_dir = self.d / "scan-pe"
        code, out = run(asset("geant4_run.py"), "scan", "--base", base, "--grid", grid, "--exe", self.fake_exe(),
                        "--build-record", rec, "--out-dir", out_dir, "--events-per-second", "1000", "--study-id", "st")
        self.assertEqual(code, 0, out)
        seeds = [json.loads((out_dir / "specs" / f"cuts-00{k}.json").read_text(encoding="utf-8"))["run"]["logical_run_seed"]
                 for k in (0, 1)]
        sys.path.insert(0, str(PLUGIN))
        from core.simulation.seeds import logical_run_seed
        self.assertEqual(seeds, [logical_run_seed("st", "scan", f"cuts-00{k}") for k in (0, 1)])
        self.assertNotEqual(seeds[0], seeds[1])
        # the workflow step passes the point's S, role and id, so its run record is hash-v1 (review finding, A8)
        step = json.loads((out_dir / "workflow.json").read_text(encoding="utf-8"))["steps"][0]
        argv = step["argv"]
        self.assertEqual(argv[argv.index("--logical-run-seed") + 1], str(seeds[0]))
        self.assertEqual((argv[argv.index("--evidence-role") + 1], argv[argv.index("--point-id") + 1]),
                         ("scan", "cuts-000"))
        code, out = run(PLUGIN / "skills" / "hep-computing" / "scripts" / "run_workflow.py", out_dir / "workflow.json",
                        "--work", out_dir, "--created", "2026-10-24")
        self.assertEqual(code, 0, out)
        sim = json.loads((out_dir / "records" / "cuts-000.computational-run.json").read_text(encoding="utf-8"))[
            "extension"]["simulation"]
        self.assertEqual((sim["seed_scheme"], sim["logical_run_seed"]), ("hash-v1", seeds[0]))

    def test_verify_reads_the_geometry_tree(self):
        self.assertEqual(self.go(a2_spec())[0], 0)
        code, out = run(asset("geant4_verify.py"), "overlaps", "--run-record", self.d / "art" / "r1.json")
        self.assertEqual(out["geometry_source"], "effective config")
        self.assertEqual(out["placements_expected"], 2)

    def test_sources_hash_covers_every_build_file(self):
        sys.path.insert(0, str(ASSETS))
        import geant4_run
        for group, listed in geant4_run.SIM_SOURCES.items():  # adapter 0.3.0: one group per program (B1.9)
            files = {f"{group}/{p.name}" for p in (ASSETS / group).iterdir()
                     if p.suffix in (".cc", ".hh", ".cmake") or p.name == "CMakeLists.txt"}
            if group == "g4sim":  # selftest.cc is built by the tests only; 0.6.0: the geant4-config build helper
                files = {f for f in files if f.endswith((".hh", ".cmake"))}
                files -= {"g4sim/BirksTerms.hh", "g4sim/KillProcess.hh", "g4sim/Philox.hh", "g4sim/ScintillationSplit.hh", "g4sim/HitColumns.hh", "g4sim/ExternalEvents.hh", "g4sim/PlaneCrossing.hh", "g4sim/FieldMap.hh", "g4sim/Optics.hh"}  # g4sim S3, S4, S7: compiled only into g4sim_run
                files -= {"g4sim/ProbeV2.hh", "g4sim/Accounting.hh"}  # g4sim S1: compiled only into re-acquisition copies, so it is no source of these programs
            with self.subTest(group=group):
                self.assertEqual(files, set(listed))
        for program, groups in geant4_run.PROGRAM_GROUPS.items():
            keys = set(geant4_run.program_sources(program))
            self.assertEqual(keys, {s for g in groups for s in geant4_run.SIM_SOURCES[g]})


class StudyLayerColumns(unittest.TestCase):
    """A2.6 (D9): hep-detector's Geant4 study scripts name no layered_sim CSV column; they read semantic names through
    a run's column map (or the legacy map, a data file)."""

    PATTERNS = ("edep_", "chlen_", "plen_", "leak_", "killed_", "exit_d", "exit_ekin", "primary_", "n_sec_")
    EXACT = ("event", "chunk", "weight")
    SEMANTIC = ("primary_path_length",)  # element_sim's semantic column-map name (B1), not a CSV column

    def literals(self, path):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        doc_nodes = {id(n.body[0].value) for n in ast.walk(tree)
                     if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef)) and n.body
                     and isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant)}
        for n in ast.walk(tree):
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in doc_nodes:
                yield n.lineno, n.value

    def test_no_csv_column_names_in_the_study_scripts(self):
        scripts = PLUGIN / "skills" / "hep-detector" / "scripts"
        for name in ("geant4_benchmarks.py", "check_geant4_study.py"):
            for line, s in self.literals(scripts / name):
                with self.subTest(script=name, line=line):
                    self.assertFalse((s.startswith(self.PATTERNS) and s not in self.SEMANTIC) or s in self.EXACT,
                                     f"{name}:{line} {s!r}")

    def test_the_scan_catches_a_column_name(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            (tmp / "x.py").write_text('"""doc edep_Si_MeV"""\nX = "primary_eloss_MeV"\n', encoding="utf-8")
            self.assertEqual([s for _, s in self.literals(tmp / "x.py")], ["primary_eloss_MeV"])
        finally:
            shutil.rmtree(tmp)

    def test_the_legacy_map_covers_the_layered_sim_columns(self):
        sys.path.insert(0, str(PLUGIN / "skills" / "hep-detector" / "scripts"))
        sys.path.insert(0, str(ASSETS))
        import geant4_benchmarks as G
        import geant4_run
        cols = geant4_run.csv_columns(spec(output={"per_instance": True}))
        legacy = G.Columns()
        unmapped = [c for c in cols if legacy.semantic(c) == c]
        self.assertEqual(unmapped, [])
        self.assertEqual(legacy.semantic("edep_copy3_MeV"), "energy_deposit.copy3")
        self.assertEqual(legacy.semantic("edep_Si_MeV"), "energy_deposit.Si")
        self.assertEqual(legacy.semantic("edep_world_MeV"), "energy_deposit.world")
        from contracts.schema import validate
        doc = json.loads(G.LEGACY_COLUMNS.read_text(encoding="utf-8"))
        self.assertTrue(validate(doc, str(ASSETS / "schemas" / "column_map.schema.json")).ok)


class ImplementationChecks(_Tmp):
    """Recorded real runs (Geant4 11.4.3 on E2) replayed through geant4_verify.py."""

    def verify(self, check, rid, *extra, work=FIX / "runs"):
        return run(asset("geant4_verify.py"), check, "--run-record", FIX / "records" / f"{rid}.computational-run.json",
                   "--work", work, *extra)

    def test_recorded_records_validate(self):
        for f in (FIX / "records").glob("*.computational-run.json"):
            with self.subTest(record=f.name):
                rec = json.loads(f.read_text(encoding="utf-8"))
                self.assertTrue(validate_artifact(rec).ok)
                self.assertIn("unvalidated", rec["status"])
                self.assertNotIn("validated-in-scope", rec["status"])

    def test_overlaps(self):
        self.assertEqual(self.verify("overlaps", "budget_geantino_testem3")[0], 0)
        code, out = self.verify("overlaps", "overlap_shifted_slab")
        self.assertEqual(code, 1, out)
        self.assertGreater(out["overlap_reports"], 0)
        self.assertIn("not a proof", out["note"])

    def test_material_budget_and_a_tampered_dump(self):
        code, out = self.verify("budget", "budget_geantino_testem3")
        self.assertEqual(code, 0, out)
        self.assertAlmostEqual(out["spec_x_over_X0"], out["scan_x_over_X0"], places=9)
        work = self.d / "w"
        shutil.copytree(FIX / "runs" / "budget_geantino_testem3", work / "budget_geantino_testem3")
        dump = work / "budget_geantino_testem3" / "materials.json"
        d = json.loads(dump.read_text(encoding="utf-8"))
        for m in d["materials"]:
            if m["name"] == "Galactic":
                m["density_g_cm3"] *= 1.1
        dump.write_text(json.dumps(d), encoding="utf-8")
        code, out = self.verify("budget", "budget_geantino_testem3", work=work)
        self.assertEqual(code, 1, out)

    def test_energy_balance_and_its_negative_controls(self):
        code, out = self.verify("balance", "balance_killed_tracks", "--tolerance-mev", "0.001")
        self.assertEqual(code, 0, out)
        self.assertTrue(out["closure_test"])
        self.assertGreater(out["events_with_killed_eplus"], 0)
        for inj in ("omit-positron-mass", "double-count-booked"):
            with self.subTest(inject=inj):
                code, out = self.verify("balance", "balance_killed_tracks", "--tolerance-mev", "0.001", "--inject", inj)
                self.assertEqual(code, 1, out)
                self.assertEqual(out["events_beyond_tolerance"], out["events"])

    def test_an_injection_with_nothing_to_act_on_is_not_a_pass(self):
        code, out = self.verify("balance", "overlap_shifted_slab", "--tolerance-mev", "0.001", "--inject",
                                "omit-positron-mass")  # an e- run without killed tracks
        self.assertEqual(code, 3, out)
        self.assertEqual(out["events_affected_by_injection"], 0)

    def test_mirrors_against_the_local_examples(self):
        for rid, ex in (("mirror-testem3", "TestEm3"), ("mirror-testem5_run0", "TestEm5")):
            with self.subTest(example=ex):
                code, out = self.verify("mirror", rid, "--example", ex, "--local-out",
                                        FIX / "out" / f"{ex}.mirror-reference.out")
                self.assertEqual(code, 0, out)
                self.assertTrue(all(r["verdict"] == "pass" for r in out["rows"]))

    def test_data_paths(self):
        self.assertEqual(self.verify("datapaths", "budget_geantino_testem3")[0], 0)
        code, out = self.verify("datapaths", "dataoverride")
        self.assertEqual(code, 1, out)
        self.assertTrue(any("G4LEDATA" in p for p in out["problems"]))

    def test_check_record_carries_the_input_labels(self):
        rec = self.d / "check.json"
        code, out = self.verify("balance", "balance_killed_tracks", "--tolerance-mev", "0.001", "--record", rec,
                                "--created", "2026-10-21")
        doc = json.loads(rec.read_text(encoding="utf-8"))
        self.assertTrue(validate_artifact(doc).ok, validate_artifact(doc).as_dict())
        self.assertEqual(doc["inputs"][0]["status"], ["unvalidated"])
        self.assertIn("unvalidated", doc["status"])


class Oracle(_Tmp):
    """geant4_run.py oracle calls skills/hep-detector/scripts/geant4_benchmarks.py through a subprocess on the J14
    recorded proton run (stopping power against Bethe) and its negative control."""

    def config(self, csv):
        """The stopping-power benchmark on a block summary made from the CSV with summary_from_csv.py (CV-A1), with
        J14's two recorded controls."""
        rec = J14 / "recorded"
        summ = self.d / (csv.name.split(".")[0] + ".summary.json")
        code, out = run(asset("summary_from_csv.py"), "--csv", csv, "--observables", J14 / "study-sp.json",
                        "--block-size", "1875", "--blocks", "16", "--run-record",
                        rec / "runs" / "sp-nominal.computational-run.json", "--out", summ)
        self.assertEqual(code, 0, out)
        ctrl = json.loads((rec / "control-sp.json").read_text(encoding="utf-8"))["controls"]
        cfg = {"schema": "geant4-benchmarks/1", "study_spec": str(J14 / "study-sp.json"), "benchmarks": [
            {"benchmark": "stopping-power", "summary": str(summ), "observable": "loss_transmitted_MeV",
             "particle": "proton", "energy_MeV": 100.0, "material": "Si_study", "slab": "Si", "thickness_mm": 0.3,
             "tolerance": {"reference_accuracy_relative": 0.03, "k_sigma": 3},
             "negative_controls": [{"summary": str(rec / "blocks" / f"{rid}.json"), **c} for rid, c in sorted(ctrl.items())]}]}
        return self.write("cfg.json", cfg)

    def test_recorded_output_passes_and_a_tampered_one_fails(self):
        good = J14 / "recorded" / "events" / "sp-nominal.csv.gz"
        code, out = run(asset("geant4_run.py"), "oracle", "--benchmark-config", self.config(good))
        self.assertEqual(code, 0, out)
        self.assertEqual(out["benchmarks"], {"stopping-power": "pass"})
        lines = gzip.decompress(good.read_bytes()).decode().splitlines()
        cols = lines[1].split(",")
        k = cols.index("primary_eloss_MeV")
        tampered = lines[:2]
        for ln in lines[2:]:
            v = ln.split(",")
            v[k] = repr(float(v[k]) * 1.10)
            tampered.append(",".join(v))
        bad = self.d / "tampered.csv.gz"
        bad.write_bytes(gzip.compress(("\n".join(tampered) + "\n").encode(), mtime=0))
        code, out = run(asset("geant4_run.py"), "oracle", "--benchmark-config", self.config(bad))
        self.assertEqual(code, 1, out)
        self.assertEqual(out["failed"], ["stopping-power"])


@unittest.skipUnless(LIVE, "set HEP_GEANT4_LIVE_TEST=1 and HEP_GEANT4_CONFIG to rerun with Geant4")
class Live(_Tmp):
    def setUp(self):
        super().setUp()
        cfg = json.loads(Path(os.path.expanduser(os.environ["HEP_GEANT4_CONFIG"])).read_text(encoding="utf-8"))
        self.build = os.path.expanduser(cfg["build_record"])
        self.exe = os.path.expanduser(cfg["layered_sim"])

    def go(self, s, rid):
        sp = self.write(f"{rid}.json", s)
        return run(asset("geant4_run.py"), "run", "--spec", sp, "--exe", self.exe, "--build-record", self.build,
                   "--work", self.d / "work", "--run-id", rid, "--record", self.d / f"{rid}.rec.json", timeout=3600)

    def small(self, **over):
        s = json.loads((ASSETS / "layered_sim" / "mirror_testem5_run0.json").read_text(encoding="utf-8"))
        s.pop("source")
        s["run"]["events"] = 2000
        s["physics"]["regions"] = [{"name": "SiRegion", "slabs": ["Si"], "cut_mm": 0.007}]
        s.update(over)
        return s

    def test_build_record_still_matches_the_installation(self):
        code, out = run(asset("geant4_build.py"), "check", "--record", self.build, timeout=3600)
        self.assertEqual(code, 0, out)

    def test_em_commands_exist_between_physics_construction_and_initialization(self):
        code, out = self.go(self.small(ui_commands=["/process/msc/Skin 1",
                                                    "/process/em/AddPAIRegion all SiRegion PAI"]), "ui")
        self.assertEqual(code, 0, out)
        log = (self.d / "work" / "ui" / "log.txt").read_text(encoding="utf-8", errors="replace")
        self.assertIn('LAYERED_SIM_UI "/process/em/AddPAIRegion all SiRegion PAI" 0', log)
        code, out = self.go(self.small(ui_commands=["/process/em/noSuchCommand 1"]), "badui")
        self.assertEqual(code, 2, out)

    def test_mt_run_is_merged_in_event_order(self):
        s = self.small()
        s["run"].update(run_manager="mt", threads=2)
        code, out = self.go(s, "mt")
        self.assertEqual(code, 0, out)
        rows = (self.d / "work" / "mt" / "events.csv").read_text(encoding="utf-8").splitlines()[2:]
        events = [int(r.split(",")[0]) for r in rows]
        self.assertEqual(events, list(range(2000)))

    def test_a_mixture_material_is_built_with_its_mass_fractions(self):
        alloy = {"name": "W_alloy", "density_g_cm3": 19.0,
                 "components": [{"material": "G4_W", "mass_fraction": 0.94}, {"material": "G4_Ni", "mass_fraction": 0.04},
                                {"material": "G4_Cu", "mass_fraction": 0.02}]}
        s = self.small(materials=[alloy])
        s["geometry"]["layers"] = [{"repeat": 1, "slabs": [{"name": "W", "material": "W_alloy", "thickness_mm": 0.5,
                                                            "sensitive": True}]}]
        s["geometry"]["world"] = {"material": "G4_Galactic", "scale": 1.2}
        s["physics"].pop("regions")
        s["run"]["events"] = 50
        code, out = self.go(s, "mix")
        self.assertEqual(code, 0, out)
        dump = json.loads((self.d / "work" / "mix" / "materials.json").read_text(encoding="utf-8"))
        w = next(m for m in dump["materials"] if m["name"] == "W_alloy")
        self.assertAlmostEqual(w["density_g_cm3"], 19.0, places=9)
        # 1/X0 = sum w_i / X0_i (mass fractions); PDG X0: W 6.76, Ni 12.68, Cu 12.86 g/cm2
        x0 = 1 / (0.94 / 6.76 + 0.04 / 12.68 + 0.02 / 12.86) / 19.0
        self.assertAlmostEqual(w["radiation_length_cm"], x0, delta=0.01 * x0)

    def test_leakage_by_face_adds_up_to_the_total(self):
        s = self.small()
        s["geometry"]["layers"] = [{"repeat": 10, "slabs": [{"name": "PbGl", "material": "G4_GLASS_LEAD",
                                                             "thickness_mm": 2.0, "sensitive": True}]}]
        s["geometry"]["lateral_mm"] = 100.0
        s["geometry"]["world"] = {"material": "G4_Galactic", "scale": 1.2}
        s["gun"] = {"particle": "e-", "energy_MeV": 1000.0, "world_fraction": -0.499}
        s["physics"] = {"em_constructor": "G4EmStandardPhysics_option4", "default_cut_mm": 0.7}
        s["run"]["events"] = 200
        code, out = self.go(s, "leak")
        self.assertEqual(code, 0, out)
        lines = (self.d / "work" / "leak" / "events.csv").read_text(encoding="utf-8").splitlines()
        cols = lines[1].split(",")
        for ln in lines[2:]:
            v = dict(zip(cols, ln.split(",")))
            cats = sum(float(v[c]) for c in ("leak_gamma_MeV", "leak_e_MeV", "leak_nu_MeV", "leak_other_MeV"))
            faces = sum(float(v[c]) for c in ("leak_rear_MeV", "leak_front_MeV", "leak_lateral_MeV"))
            self.assertAlmostEqual(cats, faces, delta=1e-6 * max(cats, 1.0))

    def test_mirror_run_passes_the_checks(self):
        code, out = self.go(self.small(), "m5")
        self.assertEqual(code, 0, out)
        for check in ("overlaps", "datapaths"):
            c, o = run(asset("geant4_verify.py"), check, "--run-record", self.d / "m5.rec.json")
            self.assertEqual(c, 0, o)


if __name__ == "__main__":
    unittest.main()
