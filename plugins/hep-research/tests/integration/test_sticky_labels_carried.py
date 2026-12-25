"""Every consumer of the contracts carries every propagating (sticky) label of its inputs.

The list is contracts/validate.py STICKY_STATUSES. A consumer with its own copy loses a label added later without a
word: contracts 3.32.0 added optimization-biased and component-unclosed, and four copies were not extended (sci-fix
STICKY-LABEL-LOCAL-COPIES). The tests loop over STICKY_STATUSES, so a new label is covered without an edit here, and
SourceScan fails on a literal copy that misses one and is not reviewed below. All inputs are SYNTHETIC."""
from __future__ import annotations

import argparse
import ast
import copy
import functools
import importlib
import itertools
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[2]
for _p in (PLUGIN / "skills" / "hep-detector" / "scripts", PLUGIN / "skills" / "hep-authoring" / "scripts", PLUGIN):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from contracts.comparison.gate import check, gate  # noqa: E402
from contracts.validate import LABEL_EVIDENCE, STICKY_STATUSES, validate_artifact  # noqa: E402
from contracts.vocab import Vocabulary  # noqa: E402

VOCAB = Vocabulary()
LABELS = sorted(VOCAB.terms("artifact_statuses"))
STICKY = frozenset(STICKY_STATUSES)
RESPONSE = PLUGIN / "skills" / "hep-detector" / "scripts" / "build_response.py"

# Literal collections that name MIN_LABELS or more sticky labels but not all of them, each reviewed: none decides which
# labels an output carries. A new sticky label makes every other literal copy fail here.
MIN_LABELS = 4
REVIEWED = {
    ("adapters/hepdata/assets/hepdata_export.py", "FLAGGED"): "words of a note; every label is in the keywords and the comment",
    ("skills/hep-authoring/scripts/communication_lib/claims.py", "_STATUS_WORDS"): "words compared between two versions of a text",
    ("skills/hep-detector/scripts/calibration_solver.py", "LABEL_PRIORITY"): "order only",
    ("skills/hep-detector/scripts/calorimeter_cluster_shapes.py", "LEAD_ORDER"): "order only",
    ("skills/hep-detector/scripts/check_geant4_study.py", "LABEL_PRECEDENCE"): "order only",
    ("skills/hep-detector/scripts/check_geant4_study.py", "REFERENCE_BLOCKING"): "what blocks an upgrade; the labels are carried",
    ("skills/hep-detector/scripts/geant4_benchmarks.py", "LABEL_PRECEDENCE"): "order only",
    ("skills/hep-detector/scripts/multisample_pid.py", "PRECEDENCE"): "order only",
    ("skills/hep-detector/scripts/software_compensation.py", "LABEL_PRECEDENCE"): "order only",
    ("skills/hep-detector/scripts/software_compensation.py", "label"): "when unvalidated is added; the carried labels stay",
    ("skills/hep-measurement/scripts/systematics_table_tex.py", "FLAGGED"): "words of a caption; every label is in the table's comment",
    ("skills/hep-ml/assets/train_classifier.py", "choices"): "accepted labels; another one is refused",
    ("skills/hep-ml/scripts/train_emulator.py", "STATUSES"): "accepted labels; another one is refused",
    ("skills/hep-ml/scripts/write_ml_artifact.py", "LABELS"): "accepted labels; another one is refused",
    ("skills/hep-statistics/scripts/result_artifact.py", "LABELS"): "accepted --label values; failed is added from the run status",
}


def side(status=()):
    return {"observable": {"quantity": "x", "variables": [{"name": "x", "unit": "1", "edges": [0.0, 1.0]}]},
            "parameter_point": {}, "status": list(status), "uncertainties": [], "allowed_transformations": None,
            "covariance": None, "corrections": []}


def subsets(items):
    return itertools.chain.from_iterable(itertools.combinations(items, n) for n in range(len(items) + 1))


@functools.lru_cache(maxsize=None)
def partial_copies(root: Path):
    """(file, name) of every literal list, tuple, set or dict with MIN_LABELS or more sticky labels, but not all."""
    found = set()
    for top in ("contracts", "core", "adapters", "skills", "profiles"):
        for path in sorted((root / top).rglob("*.py")):
            text = path.read_text(encoding="utf-8")
            if sum(label in text for label in STICKY) < MIN_LABELS:
                continue
            tree = ast.parse(text)
            names = {}
            for node in ast.walk(tree):
                if isinstance(node, (ast.Assign, ast.AnnAssign)):
                    target = node.targets[0] if isinstance(node, ast.Assign) else node.target
                    names.update({id(x): ast.unparse(target) for x in ast.walk(node)})
                elif isinstance(node, ast.keyword) and node.arg:
                    names.update({id(x): node.arg for x in ast.walk(node)})
            for node in ast.walk(tree):
                cells = node.keys if isinstance(node, ast.Dict) else getattr(node, "elts", [])
                words = {c.value for c in cells if isinstance(c, ast.Constant) and isinstance(c.value, str)}
                if len(words & STICKY) >= MIN_LABELS and not STICKY <= words:
                    found.add((path.relative_to(root).as_posix(), names.get(id(node), "?")))
    return frozenset(found)


class SourceScan(unittest.TestCase):
    def test_no_unreviewed_partial_copy_of_the_sticky_labels(self):
        self.assertEqual(sorted(partial_copies(PLUGIN) - set(REVIEWED)), [],
                         "use contracts.validate.STICKY_STATUSES, or review the list and add it to REVIEWED")

    def test_no_stale_review(self):
        self.assertEqual(sorted(set(REVIEWED) - partial_copies(PLUGIN)), [])

    def test_the_scan_finds_a_copy(self):
        with tempfile.TemporaryDirectory() as td:
            (Path(td) / "core").mkdir()
            (Path(td) / "core" / "a.py").write_text(f"OLD = {STICKY_STATUSES[:-1]!r}\nFULL = {STICKY_STATUSES!r}\n")
            self.assertEqual(partial_copies(Path(td)), {("core/a.py", "OLD")})


class ComparisonGate(unittest.TestCase):
    def test_every_label_set_of_one_side(self):
        """All 2^n sets of the artifact labels on the prediction, then on the measurement."""
        self.assertLessEqual(STICKY, set(LABELS))
        bad = []
        for labels in subsets(LABELS):
            want = sorted(STICKY.intersection(labels))
            for p, m in ((labels, ()), ((), labels)):
                got = gate(side(p), side(m), vocab=VOCAB)["carried_statuses"]
                if got != want:
                    bad.append((p, m, got))
        self.assertEqual(len(bad), 0, bad[:3])

    def test_every_pair_of_labels_on_two_sides(self):
        bad = [(p, m) for p, m in itertools.product(LABELS, repeat=2)
               if gate(side([p]), side([m]), vocab=VOCAB)["carried_statuses"] != sorted(STICKY & {p, m})]
        self.assertEqual(bad, [])

    def test_the_labels_of_two_artifacts_are_what_the_validator_asks_of_their_consumer(self):
        """The gate result of two artifacts gives a consumer that validates; without any one of its labels it does not."""
        pred = json.loads((PLUGIN / "contracts/fixtures/artifacts/valid/prediction.json").read_text(encoding="utf-8"))
        meas = json.loads((PLUGIN / "contracts/fixtures/artifacts/valid/dataset_record.json").read_text(encoding="utf-8"))
        for label in STICKY_STATUSES:
            with self.subTest(label=label):
                pred["status"], meas["status"] = [label], ["unvalidated"]
                carried = check(pred, meas, {})["carried_statuses"]
                doc = copy.deepcopy(meas)
                doc["inputs"] = [{"ref": "p.json", "status": pred["status"]}, {"ref": "m.json", "status": meas["status"]}]
                doc["status"] = carried
                self.assertNotIn("status.not_propagated", {f.code for f in validate_artifact(doc).errors})
                for one in carried:
                    doc["status"] = [s for s in carried if s != one]
                    self.assertIn("status.not_propagated", {f.code for f in validate_artifact(doc).errors})


class EvidencedLabelMayBeDropped(unittest.TestCase):
    def test_only_beside_its_own_ledger_item(self):
        """contracts 3.32.0: LABEL_EVIDENCE is the one exemption, and it is not widened to another label."""
        doc = json.loads((PLUGIN / "contracts/fixtures/artifacts/valid/statres_frequentist.json").read_text(encoding="utf-8"))
        for label, name in LABEL_EVIDENCE.items():
            for item_name in LABEL_EVIDENCE.values():
                with self.subTest(label=label, item=item_name):
                    d = copy.deepcopy(doc)
                    d["inputs"] = [{"ref": "a.json", "status": [label]}]
                    d["extension"]["assumption_ledger"] = [
                        {"name": item_name, "result": "pass", "action": "none",
                         "evidence_ref": {"ref": "closure.json", "sha256": "0" * 64}}]
                    codes = {f.code for f in validate_artifact(d).errors}
                    self.assertEqual("status.not_propagated" in codes, item_name != name)


class BuildResponse(unittest.TestCase):
    def test_input_record_labels_reach_the_response(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            (d / "ev.csv").write_text("truth,reco\n" + "".join(f"{t},{t + dx}\n" for t in (5, 15) for dx in (-1, 0, 1)))
            rec = json.loads((PLUGIN / "contracts/fixtures/artifacts/valid/dataset_record.json").read_text(encoding="utf-8"))
            rec["status"] = list(STICKY_STATUSES)
            (d / "in.json").write_text(json.dumps(rec))
            p = subprocess.run(
                [sys.executable, "-B", str(RESPONSE), "build", str(d / "ev.csv"), "--truth-col", "truth", "--reco-col", "reco",
                 "--unweighted", "--all-selected", "--truth-edges", "0", "10", "20", "--reco-edges", "0", "10", "20",
                 "--variable", "x", "--unit", "GeV", "--normalization", "conditional_on_generated", "--acceptance",
                 "inside_matrix", "--residual", "difference", "--intended-use", "forward_folding", "--artifact-id", "r",
                 "--objective", "SYNTHETIC", "--out", str(d / "out.json"), "--input-record", str(d / "in.json")],
                capture_output=True, text=True, timeout=600)
            self.assertEqual(p.returncode, 0, p.stdout[-1500:])
            doc = json.loads((d / "out.json").read_text())
            self.assertEqual(set(doc["status"]), STICKY)
            self.assertEqual(set(doc["inputs"][0]["status"]), STICKY)


class DetectorLabelOrder(unittest.TestCase):
    """The precedence tuples of the detector tools order the labels; a label they do not name is kept."""

    def test_no_label_is_lost(self):
        def calibration(labels):
            args = argparse.Namespace(carried=set(labels), status_requested=None)
            importlib.import_module("calibration_solver").resolve_label(args)
            return [args.status], args.status_labels
        mod = importlib.import_module
        tools = {
            "calibration_solver": calibration,
            "calorimeter_cluster_shapes": lambda x: ([], mod("calorimeter_cluster_shapes")._ordered(x)[1]),
            "check_geant4_study": lambda x: ([], mod("check_geant4_study").stdout_labels(x)["status_labels"]),
            "geant4_benchmarks": lambda x: ([], mod("geant4_benchmarks")._ordered(x)),
            "multisample_pid": lambda x: ([], mod("multisample_pid").resolve_labels(x, None)),
            "software_compensation": lambda x: ([], mod("software_compensation").ordered_labels(x)),
        }
        for name, order in tools.items():
            for labels in subsets(STICKY_STATUSES):
                if labels:
                    lead, got = order(list(labels))
                    self.assertEqual(sorted(got), sorted(labels), name)
                    self.assertLessEqual(set(lead), set(labels), name)


class Writing(unittest.TestCase):
    """hep-authoring: a statement about a labelled claim says the label, whichever sticky label it is."""

    def setUp(self):
        from tests.skills.hep_authoring import comm_fixtures as fixtures
        self.fixtures = fixtures
        self.workdir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.workdir, ignore_errors=True)
        self.p = fixtures.build_project(self.workdir / "project")

    def record(self, label, text=None):
        doc = self.fixtures.clone(self.p["doc"])
        claim = doc["extension"]["claims"][1]
        claim["status"] = [label]
        if text:
            claim["text"] = text
        self.fixtures.write(self.p["record"], doc)
        from contracts.communication_project import resolve_context
        return doc, resolve_context(self.p["record"], self.p["root"])

    def dropped(self, label, text):
        from communication_lib.adaptation import check_adaptation
        doc, ctx = self.record(label)
        man = {"manifest_version": "1.0.0", "brief": {"audience": "public", "format": "summary", "central_claim": "claim:C2",
               "record_ref": "artifacts/comm.json", "record_sha256": self.fixtures.sha(self.p["record"]),
               "indispensable_limitations": []},
               "statements": [{"id": "st:1", "text": text, "claim_ids": ["claim:C2"], "kind": "context"}], "omissions": [],
               "unresolved_inputs": [], "semantic_review": {"by": "a", "date": "2026-12-25", "verdict": "consistent"}}
        return "adaptation.status_dropped" in {f["code"] for f in check_adaptation(doc, ctx, man, text)["findings"]}

    def test_adaptation_reports_a_dropped_label(self):
        for label in STICKY_STATUSES:
            with self.subTest(label=label):
                self.assertTrue(self.dropped(label, "An illustration is shown."))
                self.assertFalse(self.dropped(label, f"An illustration ({label}) is shown."))
        self.assertFalse(self.dropped("observed", "An illustration is shown."))

    def test_audit_warns_when_a_labelled_claim_is_worded_as_measured(self):
        from communication_lib.claims import audit_claims
        policy = json.loads((PLUGIN / "skills/hep-authoring/assets/reporting-policies.json").read_text(encoding="utf-8"))
        for label in (*STICKY_STATUSES, "observed"):
            with self.subTest(label=label):
                doc, ctx = self.record(label, "We measure R = 0.98 in data.")
                codes = {f["code"] for f in audit_claims(doc, ctx, policy)["findings"]}
                self.assertEqual("wording.status_promotion" in codes, label != "observed")


if __name__ == "__main__":
    unittest.main()
