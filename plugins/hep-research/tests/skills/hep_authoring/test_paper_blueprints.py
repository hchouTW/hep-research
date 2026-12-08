"""Com6: paper blueprints (assets/paper-blueprints.json) and check_manuscript.py --blueprint TYPE. Oracles: a search
draft without a systematics table is listed as missing it; a complete draft lists nothing; the blueprint never changes
the exit code (advisory); every entry names a public author guideline it was read from, or says to-verify; length
limits are not restated (they live in latex-venue-setup.md). A5a: the file validates against its documented schema
(assets/paper-blueprints.json against assets/paper-blueprints.schema.json), so a new type is a data change; the schema
refuses malformed entries; declared artifact kinds, claim types and extension fields name real contract terms. A5b:
the types cosmic-ray-flux-measurement (covers ratios) and time-series-measurement list what a complete synthetic draft
carries as found and a draft without exposure or response stability as missing; Chinese thesis keywords are detected;
type names do not collide with capability ids; content coverage works for the new types by declared kinds only. The
types differential-measurement, oscillation, phenomenology and thesis-chapter (Chinese keywords) behave the same, and
the null-result variant of search (--blueprint-variant) adds its items, refuses a variant the type does not declare
(exit 2), and validates against the schema. All drafts are SYNTHETIC."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
SCRIPT = PLUGIN / "skills" / "hep-authoring" / "scripts" / "check_manuscript.py"
BLUEPRINTS = PLUGIN / "skills" / "hep-authoring" / "assets" / "paper-blueprints.json"
GENRES = PLUGIN / "skills" / "hep-authoring" / "references" / "paper-genre-variants.md"
SCHEMA = PLUGIN / "skills" / "hep-authoring" / "assets" / "paper-blueprints.schema.json"
PLAN_SCRIPT = PLUGIN / "skills" / "hep-authoring" / "scripts" / "check_paper_plan.py"
CAPABILITY_MAP = PLUGIN / "docs" / "capability-map.json"
sys.path.insert(0, str(PLUGIN))
from contracts.schema import validate  # noqa: E402

SYST_TABLE = r"""
\begin{table}
\caption{Systematic uncertainties on the expected background yield (SYNTHETIC).}
\begin{tabular}{lc} Source & Uncertainty \\ Jet energy scale & 3\% \\ \end{tabular}
\end{table}
"""
SEARCH = r"""\documentclass{article}
\begin{document}
\begin{abstract}A SYNTHETIC search for a new resonance.\end{abstract}
\section{Introduction}
This work extends previously published searches.
\section{Signal model}
The benchmark model predicts a narrow resonance.
\section{Event selection}
The selection requires two jets.
\section{Background estimation}
The background is estimated in a control region.
\section{Systematic uncertainties}
%SYST%
\section{Results}
The observed yield agrees with the expected background. Upper limits are set at 95\% confidence level with the CLs method.
Data availability: the results are provided in HEPData.
\section{Conclusion}
No excess is found.
\end{document}
"""


def run(*args):
    p = subprocess.run([sys.executable, "-B", str(SCRIPT), *map(str, args)], capture_output=True, text=True, timeout=600)
    return p.returncode, p.stdout, p.stderr


class Blueprints(unittest.TestCase):
    def draft(self, d, with_table=True):
        (Path(d) / "main.tex").write_text(SEARCH.replace("%SYST%", SYST_TABLE if with_table else ""), encoding="utf-8")
        return Path(d)

    def test_search_without_a_systematics_table_is_listed(self):
        with tempfile.TemporaryDirectory() as d:
            self.draft(d, with_table=False)
            code0, _, _ = run(d)
            code, out, _ = run(d, "--blueprint", "search", "--format", "json")
            self.assertEqual(code, code0)  # advisory: the exit code does not change
            rep = json.loads(out)
            bp = rep["blueprint"]
            self.assertEqual(bp["type"], "search")
            self.assertIn("systematics-table", bp["missing"])
            self.assertTrue(any(f["code"] == "manuscript.blueprint_missing" and f["severity"] == "advisory"
                                for f in rep["findings"]))

    def test_complete_search_draft_lists_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            self.draft(d)
            code0, _, _ = run(d)
            code, out, _ = run(d, "--blueprint", "search", "--format", "json")
            self.assertEqual(code, code0)
            self.assertEqual(json.loads(out)["blueprint"]["missing"], [])
            code, text, _ = run(d, "--blueprint", "search")
            self.assertEqual(code, code0)
            self.assertIn("advisory", text)

    def test_every_entry_is_sourced_or_to_verify_and_types_are_documented(self):
        doc = json.loads(BLUEPRINTS.read_text(encoding="utf-8"))
        self.assertEqual(set(doc["types"]), {"search", "precision-measurement", "instrumentation", "letter",
                                     "cosmic-ray-flux-measurement", "time-series-measurement",
                                     "differential-measurement", "oscillation", "phenomenology", "thesis-chapter"})
        text = GENRES.read_text(encoding="utf-8")
        for name, bp in doc["types"].items():
            self.assertIn(bp["genre_section"], text, name)
            for item in bp["items"]:
                with self.subTest(type=name, item=item["id"]):
                    src = item["source"]
                    self.assertTrue(src == "to-verify" or src in doc["sources"], src)
                    self.assertTrue(item["detect"])
        for sid, s in doc["sources"].items():
            self.assertTrue(s["url"].startswith("https://") and s["read"], sid)
        self.assertNotIn("3,750", json.dumps(doc))  # limits stay in latex-venue-setup.md

    def test_unknown_type_is_bad_usage(self):
        with tempfile.TemporaryDirectory() as d:
            self.draft(d)
            code, _, _ = run(d, "--blueprint", "novel")
            self.assertEqual(code, 2)


FLUX_SYST = r"""
\begin{table}
\caption{Systematic uncertainties of the flux per rigidity bin (SYNTHETIC).}
\begin{tabular}{lc} Source & Uncertainty \\ Acceptance & 2\% \\ \end{tabular}
\end{table}
"""
FLUX = r"""\documentclass{article}
\begin{document}
\begin{abstract}A SYNTHETIC measurement of the flux of a placeholder species and of a placeholder ratio.\end{abstract}
\section{Introduction}
This work extends previously published measurements.
\section{Flux definition}
The flux is defined as $\Phi(R) = N / (A\, T\, \epsilon\, \Delta R)$ in rigidity bins; the ratio is computed per bin.
%EXPOSURE%
\section{Selection}
The selection efficiencies are taken from data; the background from other species is estimated from templates.
\section{Unfolding}
The migration between measured and true rigidity is corrected by unfolding with the resolution from simulation.
\section{Systematic uncertainties}
%SYST%
The uncertainties are correlated between bins as described by the covariance matrix.
\section{Data}
The data were collected between two placeholder dates; solar modulation affects the lowest bins.
\begin{table}\caption{The flux and the ratio per rigidity bin (SYNTHETIC).}\end{table}
\section{Results}
The flux is compared with earlier measurements in the same rigidity variable. Data availability: HEPData.
\section{Conclusions}
Placeholder conclusions.
\end{document}
"""
EXPOSURE = "The acceptance is computed from simulation and the live time from the trigger records, giving the exposure."
FLUX_ZH = r"""\documentclass{ctexrep}
\begin{document}
\chapter*{摘要}
合成（SYNTHETIC）的通量量測。
\chapter{緒論}
本章延伸既有的量測。
\section{通量}
通量的定義為各剛度區間的事件數除以接受度、活時間與區間寬度。選擇效率由資料求得，背景由模板估計。
以反摺積修正遷移，解析度取自模擬。各區間的不確定度相關，以協方差矩陣描述。資料期間受太陽調制影響。
\begin{table}\caption{各剛度區間的系統誤差（SYNTHETIC）。}\end{table}
\begin{table}\caption{各剛度區間的通量（SYNTHETIC）。}\end{table}
本章與既有量測比較。資料公開於公開資料庫。
\chapter{討論與結論}
佔位結論。
\end{document}
"""
SERIES = r"""\documentclass{article}
\begin{document}
\begin{abstract}A SYNTHETIC time series of a placeholder flux.\end{abstract}
\section{Introduction}
This work extends previously published measurements.
\section{Time binning}
The flux is measured per solar rotation; the time bins follow the data-taking gaps.
%STABILITY%
\section{Systematic uncertainties}
Time-dependent systematic uncertainties are separated from those common to all bins.
\section{Variation}
A periodogram is computed and the trials over the scanned periods are accounted for.
\begin{table}\caption{The flux per time bin (SYNTHETIC).}\end{table}
The series is compared with a reference series over the same intervals. Data availability: HEPData.
\section{Conclusions}
Placeholder conclusions.
\end{document}
"""
STABILITY = "The detector response and the live time are monitored for stability over the whole period."


class NewPaperTypes(unittest.TestCase):
    """A5b: cosmic-ray-flux-measurement (covers ratios) and time-series-measurement."""

    def blueprint(self, tex, btype):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "main.tex").write_text(tex, encoding="utf-8")
            code0, _, _ = run(d)
            code, out, _ = run(d, "--blueprint", btype, "--format", "json")
            self.assertEqual(code, code0)  # advisory: the exit code does not change
            return json.loads(out)["blueprint"]

    def test_complete_flux_draft_lists_nothing(self):
        bp = self.blueprint(FLUX.replace("%EXPOSURE%", EXPOSURE).replace("%SYST%", FLUX_SYST), "cosmic-ray-flux-measurement")
        self.assertEqual(bp["missing"], [])
        self.assertIn("flux-definition", bp["found"])

    def test_flux_draft_without_exposure_or_systematics_table_is_listed(self):
        bp = self.blueprint(FLUX.replace("%EXPOSURE%", "").replace("%SYST%", ""), "cosmic-ray-flux-measurement")
        self.assertIn("exposure", bp["missing"])
        self.assertIn("systematics-table", bp["missing"])
        self.assertNotIn("bin-correlations", bp["missing"])

    def test_chinese_thesis_keywords_are_detected(self):
        bp = self.blueprint(FLUX_ZH, "cosmic-ray-flux-measurement")
        self.assertEqual(bp["missing"], [])

    def test_time_series_draft(self):
        bp = self.blueprint(SERIES.replace("%STABILITY%", STABILITY), "time-series-measurement")
        self.assertEqual(bp["missing"], [])
        bp = self.blueprint(SERIES.replace("%STABILITY%", ""), "time-series-measurement")
        self.assertEqual(bp["missing"], ["response-stability"])

    def test_type_names_do_not_collide_with_capability_ids(self):
        doc = json.loads(BLUEPRINTS.read_text(encoding="utf-8"))
        cmap = json.loads(CAPABILITY_MAP.read_text(encoding="utf-8"))
        ids = set()

        def walk(node):
            if isinstance(node, dict):
                if isinstance(node.get("id"), str):
                    ids.add(node["id"])
                for v in node.values():
                    walk(v)
            elif isinstance(node, list):
                for v in node:
                    walk(v)
        walk(cmap)
        self.assertIn("cosmic-ray-flux", ids)  # the names the new types must not take
        self.assertIn("time-series", ids)
        self.assertFalse(set(doc["types"]) & ids)

    def test_new_types_declare_owner_skills_for_artifact_items(self):
        doc = json.loads(BLUEPRINTS.read_text(encoding="utf-8"))
        for btype in ("cosmic-ray-flux-measurement", "time-series-measurement"):
            items = {i["id"]: i for i in doc["types"][btype]["items"]}
            with self.subTest(type=btype):
                self.assertNotIn("satisfied_by", items["abstract"])
                self.assertEqual(items["data-availability"]["satisfied_by"], [{"artifact_type": "dataset-record"}])
                for item in items.values():
                    self.assertTrue(item["source"] == "to-verify" or item["source"] in doc["sources"])
        flux = {i["id"]: i for i in doc["types"]["cosmic-ray-flux-measurement"]["items"]}
        self.assertIn({"artifact_type": "measurement-spec", "extension_field": "ratio"}, flux["flux-definition"]["satisfied_by"])

    def test_content_coverage_for_the_flux_type(self):
        def envelope(aid, atype, extension):
            return {"artifact_id": aid, "artifact_type": atype, "status": ["synthetic"], "objective": "SYNTHETIC fixture",
                    "extension": extension}
        with tempfile.TemporaryDirectory() as d:
            arts = Path(d) / "arts"
            arts.mkdir()
            (arts / "ds.json").write_text(json.dumps(envelope("syn-ds", "dataset-record", {
                "covariance": {"kind": "placeholder"}, "period": {"start": "placeholder"}})), encoding="utf-8")
            p = subprocess.run([sys.executable, "-B", str(PLAN_SCRIPT), "--mode", "content-coverage", "--blueprint",
                                "cosmic-ray-flux-measurement", "--artifacts-dir", str(arts)],
                               capture_output=True, text=True, timeout=600)
            self.assertEqual(p.returncode, 0, p.stderr)
            items = {i["id"]: i for i in json.loads(p.stdout)["modes"]["content-coverage"]["items"]}
            self.assertEqual(items["bin-correlations"]["verdict"], "satisfied")
            self.assertEqual(items["data-taking-period"]["verdict"], "satisfied")
            self.assertEqual(items["exposure"]["verdict"], "none")
            self.assertEqual(items["exposure"]["owner_skill"], "hep-measurement")
            self.assertEqual(items["abstract"]["verdict"], "not-declared")


def doc_tex(body, abstract=True):
    head = "\\begin{abstract}A SYNTHETIC placeholder result.\\end{abstract}\n" if abstract else ""
    return "\\documentclass{article}\n\\begin{document}\n" + head + body + "\n\\end{document}\n"


SYST_CAPTION = "\\begin{table}\\caption{Systematic uncertainties (SYNTHETIC).}\\end{table}\n"
TYPE_DRAFTS = {
    "differential-measurement": (doc_tex(r"""\section{Introduction}
Previously published measurements are extended.
\section{Fiducial phase space}
The result is quoted at particle level in a fiducial phase space.
%DROP%
\section{Unfolding}
The distributions are unfolded with a regularised method; closure tests check the bias.
\section{Uncertainties}
""" + SYST_CAPTION + r"""The covariance between bins is provided.
\section{Results}
The result is compared with predictions at particle level. Data availability: HEPData.
\section{Conclusions}
Placeholder."""), "The binning follows the resolution and purity in each bin.", "binning"),
    "oscillation": (doc_tex(r"""\section{Introduction}
Previously published measurements are extended.
\section{Beam}
The flux prediction and the exposure in protons on target are given for the placeholder baseline.
The cross-section model and its uncertainties are described.
%DROP%
\section{Samples}
The samples are split by flavour; the reconstructed neutrino energy is used.
""" + SYST_CAPTION + r"""\section{Fit}
The oscillation fit assumes a mass ordering; nuisance parameters are profiled.
Confidence regions are built with the unified approach of Feldman and Cousins.
The result is compared with other measurements. Data availability: HEPData.
\section{Conclusions}
Placeholder."""), "A near detector constrains the flux and interaction uncertainties.", "flux-and-cross-section-constraint"),
    "phenomenology": (doc_tex(r"""\section{Introduction}
Previously published calculations are extended.
\section{Model}
We state the assumptions and the validity range of the placeholder model.
The predictions are computed at next-to-leading order with tools whose version is given.
%DROP%
\section{Data}
We use data from placeholder measurements with their covariance.
\section{Results}
A fit to the data gives the exclusion. The result is compared with earlier calculations.
The code is available in a public repository.
\section{Conclusions}
Placeholder."""), "Scale variations and parton distribution uncertainties are combined.", "theory-uncertainties"),
    "thesis-chapter": (doc_tex(r"""\chapter{量測}
本章說明量測方法，並承接前一章。本人負責分析的主要部分（作者的貢獻）。
\section{分析方法}
詳細的推導與定義。
%DROP%
曾嘗試另一種方法，最後未採用。各項系統誤差逐一評估。
\section{結果}
結果與不確定度。本章改寫自已發表的論文。
\section{小結}
佔位小結。""", abstract=False), "以交叉檢查與閉合測試驗證方法。", "validation"),
}
NULL_SEARCH_EXTRA = r"""
No significant excess is observed; the largest local deviation is quoted with its global significance.
The expected limit is shown with its $\pm 1\sigma$ and $\pm 2\sigma$ bands.
Limits use the CLs method with asymptotic formulae, within the benchmark model.
"""


class MoreNewPaperTypes(unittest.TestCase):
    """A5b: differential-measurement, oscillation, phenomenology, thesis-chapter, and search's null-result variant."""

    def blueprint(self, tex, *args):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "main.tex").write_text(tex, encoding="utf-8")
            code0, _, _ = run(d)
            code, out, _ = run(d, "--blueprint", *args, "--format", "json")
            self.assertEqual(code, code0)  # advisory: the exit code does not change
            return json.loads(out)["blueprint"]

    def test_complete_and_incomplete_drafts_per_type(self):
        for btype, (tex, kept, item_id) in TYPE_DRAFTS.items():
            with self.subTest(type=btype):
                self.assertEqual(self.blueprint(tex.replace("%DROP%", kept), btype)["missing"], [])
                self.assertEqual(self.blueprint(tex.replace("%DROP%", ""), btype)["missing"], [item_id])

    def test_null_result_variant_of_search(self):
        with tempfile.TemporaryDirectory() as d:
            Blueprints().draft(d)
            tex = (Path(d) / "main.tex").read_text(encoding="utf-8")
        plain = self.blueprint(tex, "search")
        self.assertEqual(plain["missing"], [])
        self.assertNotIn("variant", plain)
        bp = self.blueprint(tex, "search", "--blueprint-variant", "null-result")
        self.assertEqual(bp["variant"], "null-result")
        self.assertEqual(set(bp["missing"]), {"observed-and-expected", "largest-deviation", "exclusion-scope"})
        full = tex.replace("\\section{Conclusion}", NULL_SEARCH_EXTRA + "\\section{Conclusion}")
        self.assertEqual(self.blueprint(full, "search", "--blueprint-variant", "null-result")["missing"], [])

    def test_variant_usage_errors(self):
        with tempfile.TemporaryDirectory() as d:
            Blueprints().draft(d)
            self.assertEqual(run(d, "--blueprint", "letter", "--blueprint-variant", "null-result")[0], 2)
            self.assertEqual(run(d, "--blueprint-variant", "null-result")[0], 2)
            self.assertEqual(run(d, "--blueprint", "search", "--blueprint-variant", "novel")[0], 2)

    def test_variant_is_not_a_separate_type(self):
        doc = json.loads(BLUEPRINTS.read_text(encoding="utf-8"))
        self.assertNotIn("null-search", doc["types"])
        self.assertIn("null-result", doc["types"]["search"]["variants"])
        for variant in doc["types"]["search"]["variants"].values():
            for it in variant.get("add", []) + variant.get("replace", []):
                self.assertTrue(it["source"] == "to-verify" or it["source"] in doc["sources"])

    def test_variant_schema(self):
        doc = json.loads(BLUEPRINTS.read_text(encoding="utf-8"))
        ok = json.loads(json.dumps(doc))
        ok["types"]["letter"]["variants"] = {"synthetic": {"description": "SYNTHETIC", "omit": ["abstract"]}}
        self.assertTrue(validate(ok, str(SCHEMA)).ok)
        for bad in ({"omit": ["abstract"]},                                        # no description
                    {"description": "SYNTHETIC", "add": [{"id": "x"}]},             # malformed item
                    {"description": "SYNTHETIC", "drop": ["abstract"]}):            # unknown key
            doc2 = json.loads(json.dumps(doc))
            doc2["types"]["letter"]["variants"] = {"synthetic": bad}
            with self.subTest(bad=bad):
                self.assertFalse(validate(doc2, str(SCHEMA)).ok)


class ContentCoverageVariant(unittest.TestCase):
    """check_paper_plan.py --mode content-coverage applies a declared variant through blueprints.resolve."""

    def run_coverage(self, *extra):
        with tempfile.TemporaryDirectory() as d:
            arts = Path(d) / "arts"
            arts.mkdir()
            (arts / "sr.json").write_text(json.dumps({
                "artifact_id": "syn-sr", "artifact_type": "statistical-result", "status": ["synthetic"],
                "objective": "SYNTHETIC fixture", "extension": {"significance": {"kind": "placeholder"}}}),
                encoding="utf-8")
            return subprocess.run([sys.executable, "-B", str(PLAN_SCRIPT), "--mode", "content-coverage", "--blueprint",
                                   "search", "--artifacts-dir", str(arts), *extra],
                                  capture_output=True, text=True, timeout=600)

    def test_null_result_variant_items_are_covered(self):
        p = self.run_coverage("--blueprint-variant", "null-result")
        self.assertEqual(p.returncode, 0, p.stderr)
        res = json.loads(p.stdout)["modes"]["content-coverage"]
        self.assertEqual(res["variant"], "null-result")
        items = {i["id"]: i for i in res["items"]}
        for added in ("largest-deviation", "limit-construction", "exclusion-scope"):
            self.assertIn(added, items)
        self.assertEqual(items["largest-deviation"]["verdict"], "satisfied")
        self.assertEqual(items["limit-construction"]["verdict"], "none")
        self.assertEqual(items["limit-construction"]["owner_skill"], "hep-statistics")
        self.assertIn("observed-and-expected", items)

    def test_without_variant_the_base_type_is_used(self):
        p = self.run_coverage()
        self.assertEqual(p.returncode, 0, p.stderr)
        res = json.loads(p.stdout)["modes"]["content-coverage"]
        self.assertIsNone(res["variant"])
        self.assertNotIn("largest-deviation", {i["id"] for i in res["items"]})

    def test_undeclared_variant_exits_2(self):
        p = self.run_coverage("--blueprint-variant", "no-such-variant")
        self.assertEqual(p.returncode, 2)
        report = json.loads(p.stdout)
        self.assertEqual(report["status"], "input-error")
        self.assertIn("no-such-variant", report["message"])


class BlueprintSchema(unittest.TestCase):
    """A5a: the documented, tested schema; a new paper type is a data change."""

    def setUp(self):
        self.doc = json.loads(BLUEPRINTS.read_text(encoding="utf-8"))

    def ok(self, doc):
        return validate(doc, str(SCHEMA)).ok

    def test_shipped_file_validates(self):
        rep = validate(self.doc, str(SCHEMA))
        self.assertTrue(rep.ok, [f.as_dict() for f in rep.errors])

    def test_a_new_type_is_a_data_change(self):
        doc = json.loads(json.dumps(self.doc))
        doc["types"]["synthetic-example-type"] = {"genre_section": "## Search papers", "items": [
            {"id": "a-result", "description": "a SYNTHETIC result item", "detect": ["placeholder"], "where": "text",
             "source": "to-verify", "satisfied_by": [{"artifact_type": "statistical-result", "extension_field": "results"},
                                                     {"claim_type": "measurement"}], "owner_skill": "hep-statistics"},
            {"id": "a-text-item", "description": "a SYNTHETIC text-only item", "detect": ["placeholder"], "where": "text",
             "source": "to-verify"}]}
        self.assertTrue(self.ok(doc))

    def test_malformed_entries_are_refused(self):
        base = {"id": "x", "description": "SYNTHETIC", "detect": ["x"], "where": "text", "source": "to-verify"}
        bad_items = [
            dict(base, satisfied_by=[{"artifact_type": "statistical-result"}]),                    # no owner_skill
            dict(base, satisfied_by=[{"claim_type": "measurement", "extension_field": "results"}], owner_skill="hep-statistics"),
            dict(base, satisfied_by=[{"artifact_type": "statistical-result", "claim_type": "measurement"}],
                 owner_skill="hep-statistics"),
            dict(base, satisfied_by=[{"artifact_type": "manuscript"}], owner_skill="hep-statistics"),
            dict(base, satisfied_by=[], owner_skill="hep-statistics"),
            dict(base, id="Bad Id"),
            dict(base, where="caption"),
            {k: v for k, v in base.items() if k != "source"},
            dict(base, extra="field"),
        ]
        for item in bad_items:
            doc = json.loads(json.dumps(self.doc))
            doc["types"]["search"]["items"].append(item)
            with self.subTest(item=item):
                self.assertFalse(self.ok(doc))
        doc = json.loads(json.dumps(self.doc))
        doc["version"] = "1.0.0"
        self.assertFalse(self.ok(doc))

    def test_declared_kinds_and_fields_name_contract_terms(self):
        schemas = PLUGIN / "contracts" / "schemas"
        envelope = json.loads((schemas / "envelope.json").read_text(encoding="utf-8"))
        comm = json.loads((schemas / "ext_communication_traceability.json").read_text(encoding="utf-8"))
        bp_schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
        props = bp_schema["$defs"]["satisfier"]["properties"]
        self.assertEqual(set(props["artifact_type"]["enum"]), set(envelope["properties"]["artifact_type"]["enum"]) - {"communication"})

        def find(node):
            if isinstance(node, dict):
                if isinstance(node.get("claim_type"), dict) and "enum" in node["claim_type"]:
                    return node["claim_type"]["enum"]
                return next((r for r in map(find, node.values()) if r), None)
            if isinstance(node, list):
                return next((r for r in map(find, node) if r), None)
            return None
        claim_types = set(find(comm))
        self.assertEqual(set(props["claim_type"]["enum"]), claim_types)
        declared = 0
        for name, bp in self.doc["types"].items():
            for item in bp["items"]:
                for sat in item.get("satisfied_by", []):
                    declared += 1
                    if "extension_field" in sat:
                        ext = json.loads((schemas / ("ext_" + sat["artifact_type"].replace("-", "_") + ".json"))
                                         .read_text(encoding="utf-8"))
                        with self.subTest(type=name, item=item["id"]):
                            self.assertIn(sat["extension_field"].split(".")[0], ext["properties"])
        self.assertGreater(declared, 10)


if __name__ == "__main__":
    unittest.main()
