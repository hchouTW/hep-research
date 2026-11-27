"""N1 (cr-flux-fits) Voyager 1 records: the H and He intensities of Cummings et al. 2016 (Tables 7 and 8), transcribed
as non-AMS dataset records labelled with their source (N1-4, as H1-1): claim, table URL, access date and file hash;
the payload shape (contiguous segments, because the table leaves intervals between telescopes uncovered); no invented
correlation; the unmodulated location. The values themselves are checked against the downloaded tables by an
independent agent (N1-4, as H1-4), not here: these tests read only the shipped files.
Run from the profile folder with `python3 -m unittest discover -s tests -t tests -v`."""
import json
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
ACCESSED = "2026-11-27"
URL = "https://iopscience.iop.org/0004-637X/831/1/18/suppdata/apjaa2409t{}_ascii.txt?doi=10.3847/0004-637X/831/1/18"
RECORDS = {"voyager1-proton-lis-2016.json": (7, "hydrogen", 15, [8, 1, 6], (3.0, 346.0)),
           "voyager1-helium-lis-2016.json": (8, "helium", 16, [8, 8], (3.0, 661.4))}


def load(name):
    return json.loads((DATASETS / name).read_text(encoding="utf-8"))


class VoyagerProvenanceTests(unittest.TestCase):
    def test_records_carry_claim_url_access_date_and_source_label(self):
        for name, (table, species, _, _, _) in RECORDS.items():
            doc = load(name)
            ext = doc["extension"]
            t = ext["ams02:transcription"]
            self.assertTrue(ext["ams02:non_ams"], name)
            self.assertIn("Voyager 1", ext["ams02:source_label"], name)
            self.assertIn("Cummings et al., ApJ 831, 18 (2016)", ext["ams02:source_label"], name)
            self.assertEqual(t["source_url"], URL.format(table), name)
            self.assertEqual(t["accessed"], ACCESSED, name)
            self.assertRegex(t["sha256"], r"^[0-9a-f]{64}$", name)
            c = CLAIMS[t["claim"]]
            self.assertEqual(c["source_ids"], ext["source_evidence_ids"], name)
            self.assertIn(t["source_url"], c["location"], name)
            self.assertIn(f"accessed {ACCESSED}", c["location"], name)
            self.assertIn(f"datasets/{name}", c["claim"], name)
            self.assertIn(t["sha256"], c["claim"], name)
            self.assertEqual(c["support_kind"], "third_party_context", name)
            self.assertEqual(c["scope"]["species"], [species], name)
            self.assertIn(t["claim"], doc["provenance"]["evidence_ids"], name)
            self.assertIn("erratum", t)
            self.assertEqual(doc["status"], ["observed", "unvalidated"], name)

    def test_source_row_is_a_non_ams_tier_5_row(self):
        sids = {load(n)["extension"]["source_evidence_ids"][0] for n in RECORDS}
        self.assertEqual(len(sids), 1)
        src = SOURCES[sids.pop()]
        self.assertEqual(src["tier"], 5)
        self.assertEqual(src["formal_status"], "other-experiment")
        self.assertIn("10.3847/0004-637X/831/1/18", src["dois"])
        self.assertIn("10.3847/1538-4357/ae0c98", src["dois"])  # the erratum (D4)
        self.assertEqual(src["verification_date"], ACCESSED)
        self.assertEqual((src["data_taking_period"]["start"], src["data_taking_period"]["end"]),
                         ("2012-12-07", "2015-06-30"))


class VoyagerPayloadTests(unittest.TestCase):
    def test_segments_are_valid_contiguous_binned_payloads(self):
        for name, (_, _, n_bins, sizes, (lo, hi)) in RECORDS.items():
            ext = load(name)["extension"]
            self.assertNotIn("data", ext, name)
            segs = ext["ams02:segments"]
            self.assertEqual([len(s["data"]["values"]) for s in segs], sizes, name)
            self.assertEqual(sum(sizes), n_bins, name)
            obs = ext["observable"]
            for s in segs:
                rep = Report()
                check_binned(s["data"], rep, f"{name}:segment{s['segment']}", obs)
                self.assertFalse(rep.errors, (name, [e.message for e in rep.errors]))
                self.assertEqual(s["data"]["unit"], obs["unit"], name)
                for key in ("representative_abscissa", "counts", "telescope_type"):
                    self.assertEqual(len(s[key]), len(s["data"]["values"]), (name, key))
            for a, b in zip(segs, segs[1:]):  # segments in table order, separated by uncovered intervals
                self.assertLess(a["data"]["edges"][-1], b["data"]["edges"][0], name)
            self.assertEqual((segs[0]["data"]["edges"][0], segs[-1]["data"]["edges"][-1]), (lo, hi), name)
            self.assertEqual(obs["bin_semantics"], "bin-averaged", name)

    def test_no_correlation_is_invented_and_components_are_kept(self):
        for name in RECORDS:
            ext = load(name)["extension"]
            self.assertEqual(ext["covariance"]["status"], "absent", name)
            for s in ext["ams02:segments"]:
                self.assertEqual([u["name"] for u in s["data"]["uncertainties"]],
                                 ["statistical_and_point_to_point", "absolute_intensity"], name)
                for u in s["data"]["uncertainties"]:
                    self.assertEqual(u["correlation"], "unknown", name)
                    self.assertTrue(u.get("ams02:time_class"), name)
                sig = s["data"]["uncertainties"][0]       # statistical with a 5% point-to-point systematic (F8)
                self.assertIn("5% point-to-point systematic", sig["ams02:kind_flag"], name)
            unresolved = " ".join(load(name)["unresolved_inputs"])
            self.assertIn("per-source systematic breakdown", unresolved, name)
            self.assertIn("scale width", unresolved, name)

    def test_location_is_outside_the_heliosphere(self):
        for name in RECORDS:
            ext = load(name)["extension"]
            self.assertIn("local interstellar medium", ext["ams02:location"], name)
            self.assertIn("unmodulated", ext["ams02:location"], name)


if __name__ == "__main__":
    unittest.main()
