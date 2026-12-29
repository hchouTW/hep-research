"""H1 (cr-flux-fits) value records: provenance of every transcribed value (claim, source URL, access date), payload shape,
per-source systematics with their time class or an unresolved entry, the scale uncertainty, rotation lists, the
latest-result file, the PAMELA record and the reproduction-target versions. The values themselves are checked against
the downloaded tables by an independent agent (H1-4), not here: these tests read only the shipped files.
Run from the profile folder with `python3 -m unittest discover -s tests -t tests -v`."""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]  # the ams-02 profile folder
sys.path.insert(0, str(ROOT.parents[2]))  # plugin root
from contracts.validate import Report, check_binned  # noqa: E402

DATASETS = ROOT / "datasets"
EVIDENCE = ROOT / "evidence"
SOURCES = {s["id"]: s for s in json.loads((EVIDENCE / "sources.json").read_text(encoding="utf-8"))}
CLAIMS = {c["id"]: c for c in json.loads((EVIDENCE / "claims.json").read_text(encoding="utf-8"))}
LATEST = json.loads((EVIDENCE / "latest-results.json").read_text(encoding="utf-8"))
ROTATIONS = json.loads((EVIDENCE / "rotation-lists.json").read_text(encoding="utf-8"))
ACCESSED = {"2026-11-22", "2026-12-29"}  # H1; the tables of PRL 136, 241002 other than silicon
CHECKED = "2026-12-29"  # last latest-result check


def load(name):
    return json.loads((DATASETS / name).read_text(encoding="utf-8"))


VALUE_RECORDS = {f.name: load(f.name) for f in sorted(DATASETS.glob("*.json")) if "ams02:transcription" in load(f.name)["extension"]}
# H1's AMS-only assertions apply to AMS records; non-AMS value records (N1's Voyager 1 records, ams02:non_ams) are
# tested in test_n1_voyager_records.py (escalation 34)
AMS_VALUE_RECORDS = {k: v for k, v in VALUE_RECORDS.items() if not v["extension"].get("ams02:non_ams")}


def payloads(ext):
    if "data" in ext:
        yield "data", ext["data"]
    for p in ext.get("ams02:periods", []):
        yield p["period"], p["data"]


class ProvenanceTests(unittest.TestCase):
    def test_value_records_exist(self):
        self.assertEqual(len(AMS_VALUE_RECORDS), 41)

    def test_every_value_has_a_claim_url_and_access_date(self):
        """H1-1: the record's transcription block names the claim, the table URL and the access date; the claim cites
        the record's source, gives the URL in its location and names the record file."""
        for name, doc in VALUE_RECORDS.items():
            ext = doc["extension"]
            t = ext["ams02:transcription"]
            ams = name in AMS_VALUE_RECORDS
            if ams:
                self.assertTrue(t["source_url"].startswith("https://ams02.space/sites/default/files/publication/"), name)
                self.assertIn(t["accessed"], ACCESSED, name)
            self.assertRegex(t["sha256"], r"^[0-9a-f]{64}$", name)
            c = CLAIMS[t["claim"]]
            self.assertEqual(c["source_ids"], ext["source_evidence_ids"], name)
            self.assertIn(t["source_url"], c["location"], name)
            self.assertIn(f"accessed {t['accessed']}", c["location"], name)
            self.assertIn(f"datasets/{name}", c["claim"], name)
            self.assertIn(t["sha256"], c["claim"], name)
            self.assertEqual(c["last_reviewed"], t["accessed"], name)
            self.assertIn(t["claim"], doc["provenance"]["evidence_ids"], name)

    def test_claims_are_not_stronger_than_their_sources_and_tier_1(self):
        for name, doc in VALUE_RECORDS.items():
            src = SOURCES[doc["extension"]["source_evidence_ids"][0]]
            if name in AMS_VALUE_RECORDS:
                self.assertEqual(src["tier"], 1, name)
            self.assertEqual(src["verification_level"], "full-text", name)

    def test_status_labels(self):
        for name, doc in VALUE_RECORDS.items():
            self.assertEqual(doc["status"], ["observed", "unvalidated"], name)
            self.assertEqual(doc["extension"]["status"], "published", name)


class PayloadTests(unittest.TestCase):
    def test_payloads_are_valid_binned_data(self):
        for name, doc in VALUE_RECORDS.items():
            ext = doc["extension"]
            for where, b in payloads(ext):
                rep = Report()
                check_binned(b, rep, f"{name}:{where}", ext["observable"])
                self.assertFalse(rep.errors, (name, where, [e.message for e in rep.errors]))
                self.assertEqual(b["unit"], ext["observable"]["unit"], (name, where))

    def test_one_payload_shape_per_record(self):
        for name, doc in AMS_VALUE_RECORDS.items():
            ext = doc["extension"]
            self.assertNotEqual("data" in ext, "ams02:periods" in ext, name)

    def test_no_correlation_is_invented(self):
        """Tables give no correlations: every component stays 'unknown' and the covariance absent until H2 (P22)."""
        for name, doc in VALUE_RECORDS.items():
            ext = doc["extension"]
            self.assertEqual(ext["covariance"]["status"], "absent", name)
            for where, b in payloads(ext):
                for u in b["uncertainties"]:
                    self.assertEqual(u["correlation"], "unknown", (name, where, u["name"]))

    def test_bin_semantics_and_axis_are_stated(self):
        for name, doc in VALUE_RECORDS.items():
            obs = doc["extension"]["observable"]
            self.assertEqual(obs["bin_semantics"], "bin-averaged", name)
            if name in AMS_VALUE_RECORDS:
                self.assertIn(obs["variables"][0]["name"], ("rigidity", "energy"), name)
            self.assertIn("ams02:bin_semantics_evidence", obs, name)
            self.assertIn("ams02:representative_abscissa", doc["extension"], name)


class SystematicsTests(unittest.TestCase):
    def test_every_component_has_a_time_class(self):
        for name, doc in VALUE_RECORDS.items():
            for where, b in payloads(doc["extension"]):
                for u in b["uncertainties"]:
                    self.assertTrue(u.get("ams02:time_class"), (name, where, u["name"]))

    def test_per_source_breakdown_or_unresolved(self):
        """H1-3 and the stop rule: a table without per-source systematics is listed in unresolved_inputs, never split."""
        for name, doc in VALUE_RECORDS.items():
            ext, unresolved = doc["extension"], " ".join(doc["unresolved_inputs"])
            if "ams02:periods" in ext:
                comps = ext["ams02:systematics"]["components_per_period"]
                self.assertTrue(any(c != "statistical" for c in comps) or "total" in unresolved, name)
                continue
            if ext["ams02:systematics"]["per_source"]:
                self.assertIn("ams02:systematic_total", ext, name)
                self.assertLess(ext["ams02:systematic_total"]["max_relative_difference"], 0.1, name)
            else:
                self.assertIn("per-source systematic breakdown", unresolved, name)

    def test_scale_uncertainty_or_unresolved(self):
        for name, doc in VALUE_RECORDS.items():
            ext = doc["extension"]
            if "ams02:scale_uncertainty" in ext:
                self.assertIn(ext["ams02:scale_uncertainty"]["claim"], CLAIMS, name)
            else:
                self.assertIn("scale width", " ".join(doc["unresolved_inputs"]), name)

    def test_shared_scale_widths_cite_claims(self):
        s = LATEST["scale_uncertainties"]
        self.assertEqual((s["rigidity_scale"]["value"], s["rigidity_scale"]["unit"]), (0.034, "TV^-1"))
        self.assertIn("0.034 TV^-1", CLAIMS[s["rigidity_scale"]["claim"]]["claim"])
        self.assertIn("2% at 2-300 GeV", CLAIMS[s["energy_scale"]["claim"]]["claim"])


class RotationTests(unittest.TestCase):
    def test_rotation_lists_are_consistent_and_cited(self):
        """H1-5: every per-rotation series has its rotation list, a claim citing its source, and its source label."""
        for r in ROTATIONS["rotation_series"]:
            self.assertEqual(len(r["rotations_present"]), r["count"], r["series"])
            span = set(range(r["first"], r["last"] + 1))
            self.assertEqual(sorted(span - set(r["rotations_present"])), r["missing_inside_span"], r["series"])
            self.assertIn(r["source"], CLAIMS[r["claim"]]["source_ids"], r["series"])
            self.assertTrue(r["source_label"], r["series"])
            if r["values_record"]:
                ext = load(r["values_record"] + ".json")["extension"]
                self.assertEqual(ext["ams02:rotations"]["present"], r["rotations_present"], r["series"])
                self.assertEqual([p["bartels_rotation"] for p in ext["ams02:periods"]], r["rotations_present"], r["series"])
        for r in ROTATIONS["multi_rotation_series"]:
            self.assertEqual(len(r["periods"]), r["count"], r["series"])
            self.assertIn(r["source"], CLAIMS[r["claim"]]["source_ids"], r["series"])
            self.assertTrue(r["source_label"], r["series"])

    def test_q7_counts(self):
        by = {r["series"]: r["count"] for r in ROTATIONS["rotation_series"]}
        self.assertEqual((by["proton"], by["electron"], by["positron"], by["antiproton"]), (143, 144, 144, 139))


class LatestResultTests(unittest.TestCase):
    def test_every_observable_has_a_latest_record(self):
        """H1-2: each observable names its latest record (with claim) and lists what it supersedes."""
        self.assertEqual(LATEST["verification_date"], CHECKED)
        self.assertTrue(all(q["ran"] == CHECKED and q["claim"] in CLAIMS for q in LATEST["queries"]))
        needed = {"proton", "helium", "carbon", "oxygen", "nitrogen", "antiproton flux", "antiproton-to-proton",
                  "positron flux", "electron flux", "positron fraction", "boron-to-carbon", "helium isotopes",
                  "phosphorus flux", "chlorine flux", "argon flux", "potassium flux", "calcium flux", "fluorine flux", "sulfur flux"}
        seen = " | ".join(o["observable"] for o in LATEST["observables"])
        for n in needed:
            self.assertIn(n, seen)
        for o in LATEST["observables"]:
            self.assertTrue((ROOT / o["latest"]["record"]).is_file(), o["observable"])
            self.assertIn(o["latest"]["claim"], CLAIMS, o["observable"])
            self.assertIsInstance(o["superseded"], list, o["observable"])
            for s in o["superseded"] + o["also_current"]:
                self.assertIn(s["source"], SOURCES, o["observable"])
                if s.get("record"):
                    self.assertTrue((ROOT / s["record"]).is_file(), (o["observable"], s["record"]))

    def test_old_records_are_kept_beside_new_versions(self):
        for name, doc in VALUE_RECORDS.items():
            v = doc["extension"].get("ams02:version")
            if v:
                old = v["previous_artifact_id"].replace("ams02-dataset-", "") + ".json"
                self.assertNotIn("ams02:transcription", load(old)["extension"], name)


class ReproductionTargetTests(unittest.TestCase):
    TARGETS = {"R1": ["proton-flux-2021-review.json"],
               "R2": ["antiproton-flux-2016.json", "boron-to-carbon-2016-v2.json", "pamela-antiproton-flux-2013.json"],
               "R3": ["positron-flux-2019-v2.json"], "R4": ["positron-to-electron-ratio-br-2018.json"]}

    def test_each_target_version_has_a_record_with_its_role(self):
        """H1-6: the dataset version each reproduction paper used is transcribed (or, for PAMELA, recorded) with claims."""
        for track, files in self.TARGETS.items():
            for f in files:
                ext = load(f)["extension"]
                self.assertTrue(any(r.startswith(track) for r in ext["ams02:roles"]), (track, f))

    def test_r4_energy_bins_and_n_e(self):
        ext = load("positron-to-electron-ratio-br-2018.json")["extension"]
        edges = ext["observable"]["variables"][0]["edges"]
        self.assertEqual((len(edges) - 1, len(ext["ams02:periods"])), (49, 79))
        inside = [(a, b) for a, b in zip(edges, edges[1:]) if a >= 1.0 and b <= 21.0]
        below = [x for x in inside if x[1] <= 6.0]
        above = [x for x in inside if x[0] >= 6.0]
        self.assertEqual((len(inside), len(below), len(above)), (32, 14, 18))
        claim = next(c for c in CLAIMS.values() if c["claim"].startswith("R4 energy-bin count"))
        self.assertIn("n_E = 32, of which 14 lie below 6 GeV", claim["claim"])
        self.assertIn("18 above", claim["claim"])

    def test_pamela_record_is_labelled_non_ams_and_holds_no_values(self):
        doc = load("pamela-antiproton-flux-2013.json")
        ext = doc["extension"]
        self.assertTrue(ext["ams02:non_ams"])
        self.assertIn("PAMELA", ext["ams02:source_label"])
        self.assertNotIn("data", ext)
        self.assertEqual(SOURCES[ext["source_evidence_ids"][0]]["tier"], 5)
        for cid in doc["provenance"]["evidence_ids"]:
            if ":C" in cid:
                self.assertEqual(CLAIMS[cid]["support_kind"], "third_party_context")
        self.assertTrue(any("PAMELA antiproton table" in u and "not transcribed" in u for u in doc["unresolved_inputs"]))
        self.assertEqual(ext["ams02:table_fetch"]["accessed"], "2026-11-22")


class HeavyNucleiTests(unittest.TestCase):
    """The tables of PRL 136, 241002 (P, Cl, Ar, K, Ca, Si, F, S and three ratios)."""
    FLUXES = {"phosphorus": 1200.0, "chlorine": 1200.0, "potassium": 1200.0, "argon": 3000.0, "calcium": 3000.0,
              "silicon": 3000.0, "fluorine": 3000.0, "sulfur": 3000.0}
    RATIOS = {"phosphorus-to-sulfur": ("phosphorus", "sulfur"), "chlorine-to-argon": ("chlorine", "argon"),
              "potassium-to-calcium": ("potassium", "calcium")}

    @staticmethod
    def values(stem):
        b = load(stem + "-2026.json")["extension"]["data"]
        return b["edges"], b["values"]

    def test_the_fluxes_share_their_bins(self):
        longest = self.values("silicon-flux")[0]
        for name, end in self.FLUXES.items():
            edges, values = self.values(name + "-flux")
            self.assertEqual((edges[0], edges[-1]), (2.15, end), name)
            self.assertEqual(edges, longest[:len(edges)], name)
            self.assertEqual(len(values), len(edges) - 1, name)

    def test_ratio_records_are_the_named_ratio(self):
        """The header of the P/S file says P/Si; the values must be the ratio in the record's name. The paper's ratio is not
        exactly the quotient of its fluxes: every bin agrees within 1.5 statistical errors, half of them within 0.1%."""
        for stem, (top, bottom) in self.RATIOS.items():
            ext = load(stem + "-2026.json")["extension"]
            quotient = [a / b for a, b in zip(self.values(top + "-flux")[1], self.values(bottom + "-flux")[1])]
            stat = ext["data"]["uncertainties"][0]["values"]
            off = [r / q - 1 for r, q in zip(ext["data"]["values"], quotient)]
            self.assertTrue(all(abs(r - q) < 1.5 * s for r, q, s in zip(ext["data"]["values"], quotient, stat)), stem)
            self.assertLess(sorted(map(abs, off))[len(off) // 2], 0.001, stem)
            self.assertIn("ams02:quotient_check", ext, stem)

    def test_the_paper_s_components_follow_from_the_tables(self):
        """Table I: the sum of a primary part (Si) and a secondary part (F) gives the primary fraction at 100 GV and the flux."""
        table = {"phosphorus": (0.0034, 0.33, 17, 5), "sulfur": (0.161, 0.33, 90, 1), "chlorine": (0.0097, 0.30, 38, 5),
                 "argon": (0.022, 0.48, 47, 3), "potassium": (0.0046, 0.47, 16, 5), "calcium": (0.077, 0.45, 77, 2)}
        edges, si = self.values("silicon-flux")
        f = self.values("fluorine-flux")[1]
        i = next(i for i, (a, b) in enumerate(zip(edges, edges[1:])) if a <= 100.0 < b)
        for name, (primary, secondary, percent, error) in table.items():
            p, s = primary * si[i], secondary * f[i]
            self.assertLess(abs(100 * p / (p + s) - percent), error, name)
            self.assertLess(abs((p + s) / self.values(name + "-flux")[1][i] - 1), 0.1, name)


class SizeTests(unittest.TestCase):
    def test_each_record_below_the_fixture_limit(self):
        for f in DATASETS.glob("*.json"):
            self.assertLess(f.stat().st_size, 2 * 1024 * 1024, f.name)
        self.assertTrue(all(re.match(r"^[a-z0-9-]+\.json$", f.name) for f in DATASETS.glob("*.json")))


if __name__ == "__main__":
    unittest.main()
