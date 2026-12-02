"""The simcal id migration (A40-A43) and the Stage B checker questions Q1-Q4 (A44); task card
docs/dev/simulator-calibration/simcal-tasks/id-migration.md.

- the attestation tool (contracts/migrate_simcal_ids.py, core/simcal/migrate.py) on the 0.69.0 files of
  tests/core/data/legacy-0.69/, on a real hash chain built here, and its negative controls;
- the 0.73.0 reader rule (core/simcal/legacy.py ATTESTED_ONLY, off below 0.73.0) and the golden attestation (A41);
- the rewrite core behind --rewrite (unused until approved): bottom-up rehash, event records as written, id-migrated;
- Q1-Q3 findings of core.simcal.chain.g4sim_findings on the hep-detector binding examples; Q4 the bb_fit start.
Every input is synthetic."""
from __future__ import annotations

import copy
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "core"))

import simcal_fixtures as F  # noqa: E402
from contracts.schema import validate  # noqa: E402
from core.canonical import canonical_sha256  # noqa: E402
from core.simcal import chain, design_g4sim, io, legacy, migrate  # noqa: E402
from core.simcal.data_release import release_hash  # noqa: E402
from core.simcal.deps import finalize_result, version_id  # noqa: E402

LEGACY = ROOT / "tests" / "core" / "data" / "legacy-0.69"
GOLDEN = ROOT / "tests" / "core" / "data" / "simcal_p5_identity.json"
GOLDEN_ATTESTATION = ROOT / "tests" / "core" / "data" / "simcal_p5_identity.attestation.json"
TOOL = ROOT / "contracts" / "migrate_simcal_ids.py"
EXAMPLES = ROOT / "skills" / "hep-detector" / "assets" / "simulation-calibration"
OLD_ID = re.compile(r'"(calibration-[a-z-]+/1|g4sim-calib-eval-state/1)"')
CAPTURE_ENV = {"python": "3.13.2", "numpy": "2.2.2", "scipy": "1.16.1"}


def tool(*args, env=None):
    res = subprocess.run([sys.executable, "-I", str(TOOL), *map(str, args)], capture_output=True, text=True,
                         timeout=600, env=env)
    return res.returncode, json.loads(res.stdout)


def old(doc):
    """A document as 0.69.0 wrote it: every schema id replaced by its old id."""
    if isinstance(doc, dict):
        out = {k: old(v) for k, v in doc.items()}
        if out.get("schema") in legacy.NEW_TO_OLD_ID:
            out["schema"] = legacy.NEW_TO_OLD_ID[out["schema"]]
        return out
    if isinstance(doc, list):
        return [old(v) for v in doc]
    return doc


def write(folder: Path, docs: dict) -> None:
    for name, doc in docs.items():
        (folder / name).write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")


def chain_docs(opened: bool = True) -> dict:
    """A real chain under the old ids: a parent release and two releases (the calibration one derived from the
    parent), a contract citing them, a plan, a result with its kappa (and its version payload), a downstream contract
    and result citing the first result (upstream and nuisance_versions), a ledger with a fit read and (opened) a
    validation read through the first contract."""
    from core.simcal.data_release import kappa_id
    rels = {k: old(v) for k, v in F.releases().items()}
    cal, val = rels[F.CAL], rels[F.VAL]
    parent = copy.deepcopy(cal)
    parent["submitter"] = "parent release"
    cal["lineage"] = dict(cal["lineage"], derived_from=[release_hash(parent)])
    contract = old(F.contract())
    contract["data"] = {"calibration_releases": [release_hash(cal)], "validation_releases": [release_hash(val)]}
    plan = {"schema": "calibration-plan/1", "design_points": [], "note": "synthetic"}
    csha, psha = canonical_sha256(contract), canonical_sha256(plan)
    payload = {"contract_sha256": csha, "data_sha256": [release_hash(cal), release_hash(val)], "plan_sha256": psha,
               "engine_version": "1.16.0", "parent_versions": [], "values": {"theta": 1.0}}
    base = json.loads((LEGACY / "result.json").read_text())
    result = {k: v for k, v in base.items() if k not in ("version_id", "result_sha256")}
    result.update(contract_sha256=csha, contract_versions=[csha], data_sha256=payload["data_sha256"],
                  plan_sha256=psha, upstream=[], kappa=kappa_id(csha, psha, str(base["engine_version"])))
    result = finalize_result(result, payload)
    down_c = copy.deepcopy(contract)
    down_c["upstream"] = [{"result_sha256": result["result_sha256"], "usages": ["production"]}]
    dsha = canonical_sha256(down_c)
    payload2 = dict(payload, contract_sha256=dsha, parent_versions=[result["version_id"]], values={"theta": 2.0})
    down_r = {k: v for k, v in base.items() if k not in ("version_id", "result_sha256")}
    down_r.update(contract_sha256=dsha, contract_versions=[dsha], data_sha256=payload2["data_sha256"],
                  plan_sha256=psha, upstream=[{"result_sha256": result["result_sha256"], "usages": ["production"]}],
                  nuisance_versions=[result["version_id"]], validation={"V": "not-applicable"})
    down_r["grade"] = dict(down_r["grade"], own_grade="calibrated-unvalidated",      # not validated: no opening (V11)
                           effective_grade="calibrated-unvalidated")
    down_r = finalize_result(down_r, payload2)
    events = [{"unit": "evt-0001", "release_sha256": release_hash(cal), "channel": {"contract_sha256": csha},
               "kappa": None, "kind": "fit", "seq": 1}]
    if opened:
        events.append({"unit": "evt-1001", "release_sha256": release_hash(val), "channel": {"contract_sha256": csha},
                       "kappa": "k" * 64, "kind": "validation", "seq": 2})
    ledger = {"schema": "calibration-ledger/1", "seq": len(events), "events": events, "failure_records": [],
              "drafts": {}}
    return {"parent.json": parent, "cal.json": cal, "val.json": val, "contract.json": contract, "plan.json": plan, "result.json": result,
            "payload.json": payload, "down_contract.json": down_c, "down_result.json": down_r,
            "payload_down.json": payload2, "ledger.json": ledger}


class Rule:
    """The 0.73.0 rule on (through its environment variable), with the given attestation files; state reset."""

    def __init__(self, *paths):
        self.paths = [str(p) for p in paths]

    def __enter__(self):
        self.saved = {k: os.environ.get(k) for k in (legacy.ATTESTED_ONLY_ENV, legacy.ATTESTATION_ENV)}
        os.environ[legacy.ATTESTED_ONLY_ENV] = "1"
        os.environ[legacy.ATTESTATION_ENV] = os.pathsep.join(self.paths)
        legacy._attested.clear()
        legacy._loaded_paths.clear()
        return self

    def __exit__(self, *exc):
        for k, v in self.saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        legacy._attested.clear()
        legacy._loaded_paths.clear()


RULE_VARIABLES = (legacy.ATTESTED_ONLY_ENV, legacy.ATTESTATION_ENV)


def reset_rule_state():
    for state in (legacy._attested, legacy._loaded_paths, legacy._opted_out_noticed, legacy._noticed):
        state.clear()


class ReaderRule(unittest.TestCase):
    """In-process rule tests: the caller's rule variables (HEP_RESEARCH_SIMCAL_ATTESTED_ONLY,
    HEP_RESEARCH_SIMCAL_ID_ATTESTATIONS) are removed for each test and restored after it (review F1)."""

    def setUp(self):
        saved = {k: os.environ.pop(k, None) for k in RULE_VARIABLES}
        reset_rule_state()

        def restore():
            for k, v in saved.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
            reset_rule_state()
        self.addCleanup(restore)

    def test_independent_of_the_callers_rule_variables(self):
        """The two in-process switch tests pass whatever rule variables the caller exports (review F1): an
        attestation (the committed legacy-0.69 one, as the CHANGELOG tells users to name), a missing attestation
        path, and the rule variable at 0 or 1."""
        names = [f"tests.core.test_simcal_migrate.ReaderRule.{t}"
                 for t in ("test_switch_follows_the_release", "test_a46_opt_out")]
        base = {k: v for k, v in os.environ.items() if k not in RULE_VARIABLES}
        for exported in ({legacy.ATTESTATION_ENV: str(ROOT / "tests" / "core" / "data" / "legacy-0.69.attestation.json")},
                         {legacy.ATTESTATION_ENV: str(ROOT / "no-such-attestation.json")},
                         {legacy.ATTESTED_ONLY_ENV: "0"}, {legacy.ATTESTED_ONLY_ENV: "1"}):
            res = subprocess.run([sys.executable, "-B", "-m", "unittest", *names], cwd=ROOT, capture_output=True,
                                 text=True, timeout=300, env=dict(base, **exported))
            self.assertEqual(res.returncode, 0, (exported, res.stderr[-2000:]))

    def test_switch_follows_the_release(self):
        """The switch is the current release's (A40, A46): off below RULE_ON_IN, on from it (the plugin manifest's
        version). Off: an unattested old-id file is read. On: it is refused without the variable, read with the
        opt-out HEP_RESEARCH_SIMCAL_ATTESTED_ONLY=0 (with its warning), and an attested one is read."""
        import contextlib
        import io as stdio
        self.assertEqual((legacy.RULE_ON_IN, legacy.REMOVED_IN), ("0.73.0", "0.74.0"))    # A46
        manifest = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text())

        def release(v):
            return tuple(int(x) for x in re.match(r"(\d+)\.(\d+)\.(\d+)", v).groups())
        rule_on = release(manifest["version"]) >= release(legacy.RULE_ON_IN)
        self.assertEqual(legacy.ATTESTED_ONLY, rule_on, f"plugin {manifest['version']}, rule on from {legacy.RULE_ON_IN}")
        f = LEGACY / "fixture.json"
        doc = json.loads(f.read_text())
        saved = os.environ.get(legacy.ATTESTED_ONLY_ENV)

        def state(env):
            if env is None:
                os.environ.pop(legacy.ATTESTED_ONLY_ENV, None)
            else:
                os.environ[legacy.ATTESTED_ONLY_ENV] = env
            for s in (legacy._attested, legacy._loaded_paths, legacy._opted_out_noticed, legacy._noticed):
                s.clear()
        try:
            state(None)
            if not rule_on:
                self.assertIsNone(legacy.old_id_refusal(json.loads((LEGACY / "contract.json").read_text())))
                self.assertTrue(legacy.is_schema(doc, "simcal-fixture/1"))
                self.assertEqual(io.load(str(f)), doc)
                return
            self.assertTrue(legacy.attested_only())
            with self.assertRaises(io.InputError):                                  # refused
                io.load(str(f))
            self.assertFalse(legacy.is_schema(doc, "simcal-fixture/1"))
            state("0")                                                              # the opt-out (A46)
            err = stdio.StringIO()
            with contextlib.redirect_stderr(err):
                self.assertEqual(io.load(str(f)), doc)
            self.assertTrue(err.getvalue().startswith("simcal.legacy_schema_id_opt_out: "), err.getvalue())
            state(None)
            with tempfile.TemporaryDirectory() as d:                                # attested: read
                att = Path(d) / "att.json"
                self.assertEqual(tool(f, "--attest", att)[0], 0)
                self.assertGreater(legacy.add_attestation(str(att)), 0)
                self.assertEqual(io.load(str(f)), doc)
        finally:
            state(saved)

    def test_rule_on_reads_old_ids_only_when_attested(self):
        with tempfile.TemporaryDirectory() as d:
            att = Path(d) / "att.json"
            rc, out = tool(LEGACY, "--base", LEGACY, "--attest", att)
            self.assertEqual((rc, out["status"]), (0, "written"), out)
            self.assertFalse(validate(json.loads(att.read_text()), "simcal_id_attestation.json").errors)
            fixture = json.loads((LEGACY / "fixture.json").read_text())
            with Rule():                                         # on, nothing attested: refused
                self.assertFalse(legacy.is_schema(fixture, "simcal-fixture/1"))
                self.assertIn("simcal.legacy_schema_id_unattested", legacy.old_id_refusal(fixture))
                with self.assertRaises(io.InputError):
                    io.load(str(LEGACY / "fixture.json"))
            with Rule(att):                                      # on, attested: read as before
                self.assertTrue(legacy.is_schema(fixture, "simcal-fixture/1"))
                for f in sorted(LEGACY.glob("*.json")):
                    self.assertEqual(io.load(str(f)), json.loads(f.read_text()), f.name)
                self.assertTrue(legacy.is_schema({"schema": "simcal-fixture/1"}, "simcal-fixture/1"))  # new ids

    def test_a46_opt_out(self):
        """A46: with the switch on (as the 0.73.0 release set it), HEP_RESEARCH_SIMCAL_ATTESTED_ONLY=0 reads an
        unattested old-id file with one warning per id naming 0.74.0; without it the file is refused; in 0.72.x the
        variable at 0 or any other value keeps the default (rule off), and 1 turns the rule on."""
        import contextlib
        import io as stdio
        f = LEGACY / "fixture.json"
        doc = json.loads(f.read_text())
        saved = (legacy.ATTESTED_ONLY, os.environ.get(legacy.ATTESTED_ONLY_ENV))

        def state(env):
            if env is None:
                os.environ.pop(legacy.ATTESTED_ONLY_ENV, None)
            else:
                os.environ[legacy.ATTESTED_ONLY_ENV] = env
            legacy._attested.clear()
            legacy._loaded_paths.clear()
            legacy._opted_out_noticed.clear()
            legacy._noticed.clear()
        try:
            legacy.ATTESTED_ONLY = True                       # 0.73.x (the switch as released)
            state(None)
            with self.assertRaises(io.InputError):
                io.load(str(f))
            self.assertFalse(legacy.is_schema(doc, "simcal-fixture/1"))
            for other in ("", "yes", "2"):                    # not an opt-out: the default (rule on)
                state(other)
                self.assertIsNotNone(legacy.old_id_refusal(doc), other)
            state("0")
            err = stdio.StringIO()
            with contextlib.redirect_stderr(err):
                self.assertEqual(io.load(str(f)), doc)
                self.assertEqual(io.load(str(f)), doc)
                self.assertTrue(legacy.is_schema(doc, "simcal-fixture/1"))
            lines = err.getvalue().splitlines()
            self.assertTrue(lines and all(x.startswith("simcal.legacy_schema_id_opt_out: ") and "0.74.0" in x
                                          for x in lines), lines)
            self.assertEqual(len(lines), len(set(lines)))   # once per id
            legacy.ATTESTED_ONLY = False                      # 0.72.x
            for env in (None, "0", "yes"):
                state(env)
                self.assertFalse(legacy.attested_only(), env)
                self.assertIsNone(legacy.old_id_refusal(doc), env)
            state("1")
            self.assertTrue(legacy.attested_only())
            self.assertIsNotNone(legacy.old_id_refusal(doc))
        finally:
            legacy.ATTESTED_ONLY = saved[0]
            state(saved[1])

    def test_byte_modified_attested_file_is_refused(self):     # negative control
        with tempfile.TemporaryDirectory() as d:
            att, f = Path(d) / "att.json", Path(d) / "contract.json"
            f.write_text((LEGACY / "contract.json").read_text())
            self.assertEqual(tool(f, "--attest", att)[0], 0)
            doc = json.loads(f.read_text())
            doc["series"] = str(doc.get("series")) + "-edited"
            f.write_text(json.dumps(doc))
            with Rule(att):
                self.assertIsNotNone(legacy.old_id_refusal(doc))
                with self.assertRaises(io.InputError):
                    io.load(str(f))

    def test_schema_values_that_are_not_ids(self):              # review V5
        docs = [{"schema": "simcal-plan/1", "x": {"schema": ["a"]}}, {"a": [{"schema": {"type": "object"}}]},
                {"schema": []}]
        with Rule():
            for doc in docs:
                self.assertIsNone(legacy.old_id_refusal(doc))
                self.assertFalse(legacy.is_schema(doc, "simcal-fixture/1"))
        with tempfile.TemporaryDirectory() as d:
            write(Path(d), {f"x{i}.json": doc for i, doc in enumerate(docs)})
            self.assertEqual(tool(d, "--check")[0], 0)

    def test_tampered_attestation_is_ignored(self):            # negative control
        with tempfile.TemporaryDirectory() as d:
            att = Path(d) / "att.json"
            self.assertEqual(tool(LEGACY / "contract.json", "--attest", att)[0], 0)
            a = json.loads(att.read_text())
            a["documents"].append(dict(a["documents"][0], doc_sha256="0" * 64))
            att.write_text(json.dumps(a))
            with Rule(att):
                self.assertEqual(legacy.add_attestation(a), 0)
                self.assertIsNotNone(legacy.old_id_refusal(json.loads((LEGACY / "contract.json").read_text())))


class Tool(unittest.TestCase):
    def test_legacy_round_trip(self):
        """The 8 files of 0.69.0 (and the contract, plan and release nested in each of its 2 fixtures) verify as
        written. The fixtures, contract and plan form a closed set (contract.json cites the fixtures' nested release);
        the result and its contract cite releases and a contract that are not among the files, so a rewrite of the
        whole folder is refused (closure.open)."""
        rc, out = tool(LEGACY, "--base", LEGACY, "--check")
        self.assertEqual((rc, out["status"]), (0, "ok"), out)
        old_docs = [f for f in out["files"] if f["old_id"]]
        self.assertEqual(len({f["path"] for f in old_docs}), 7)          # snapshot_template.json is not simcal
        self.assertEqual(len([f for f in old_docs if f["pointer"]]), 6)  # contract, plan, release of both fixtures
        self.assertEqual({c["path"] for c in out["open_citations"]}, {"result.json", "result_contract.json"})
        self.assertIn("result_sha256", next(f for f in old_docs if f["path"] == "result.json")["checks"])
        self.assertTrue(out["open_citations"])
        with tempfile.TemporaryDirectory() as d:
            rc, out = tool(LEGACY, "--base", LEGACY, "--rewrite", d, "--record", Path(d) / "r.json", "--dry-run")
            self.assertEqual(rc, 1)
            self.assertIn("closure.open", {r["code"] for r in out["refusals"]})
            self.assertEqual(list(Path(d).iterdir()), [])

    def test_attestation_is_idempotent(self):
        with tempfile.TemporaryDirectory() as d:
            a, b = Path(d) / "a.json", Path(d) / "b.json"
            self.assertEqual(tool(LEGACY, "--base", LEGACY, "--attest", a)[0], 0)
            self.assertEqual(tool(LEGACY, "--base", LEGACY, "--attest", b)[0], 0)
            self.assertEqual(a.read_bytes(), b.read_bytes())

    def test_tampered_result_hash_is_refused(self):            # negative control
        with tempfile.TemporaryDirectory() as d:
            r = json.loads((LEGACY / "result.json").read_text())
            r["beta_hat"] = {"tampered": 1}
            write(Path(d), {"result.json": r})
            rc, out = tool(d, "--attest", Path(d) / "att.json")
            self.assertEqual((rc, out["status"]), (1, "refused"))
            self.assertEqual([x["code"] for x in out["refusals"]], ["hash.result_sha256"])
            self.assertFalse((Path(d) / "att.json").exists())

    def test_nested_release_hash_is_verified(self):            # negative control (review V2)
        with tempfile.TemporaryDirectory() as d:
            fx = json.loads((LEGACY / "fixture.json").read_text())
            fx["release"]["release_sha256"] = "0" * 64
            write(Path(d), {"fixture.json": fx})
            rc, out = tool(d, "--attest", Path(d) / "att.json")
            self.assertEqual((rc, [x["code"] for x in out["refusals"]]), (1, ["hash.release_sha256"]))

    def test_unknown_old_looking_id_is_rejected(self):        # negative control
        with tempfile.TemporaryDirectory() as d:
            write(Path(d), {"x.json": {"schema": "calibration-something/1"}})
            rc, out = tool(d, "--check")
            self.assertEqual((rc, out["status"]), (2, "rejected"))
            self.assertEqual(out["refusals"][0]["code"], "id.unknown")

    def test_bad_input(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "x.json").write_text("{not json")
            self.assertEqual(tool(d, "--check")[0], 2)
            self.assertEqual(tool(Path(d) / "missing.json", "--check")[0], 2)
            self.assertEqual(tool(d)[0], 2)                                    # no mode
            self.assertEqual(tool(d, "--rewrite", d)[0], 2)                    # no --record


class RealChain(unittest.TestCase):
    def test_chain_verifies_and_attests(self):
        with tempfile.TemporaryDirectory() as d:
            write(Path(d), chain_docs())
            rc, out = tool(d, "--base", d, "--check")
            self.assertEqual((rc, out["status"]), (0, "ok"), out["refusals"])
            self.assertEqual(out["open_citations"], [])
            by = {f["path"]: f for f in out["files"]}
            self.assertIn("version_id (payload)", by["result.json"]["checks"])
            # A42: the opening is recorded on the ledger, the contract it read through and that contract's result
            self.assertTrue(by["ledger.json"]["validation_opened"])
            self.assertTrue(by["contract.json"]["validation_opened"])
            self.assertTrue(by["result.json"]["validation_opened"])
            self.assertFalse(by["down_result.json"]["validation_opened"])

    def test_rewrite_core(self):
        """Behind --rewrite: bottom-up rehash; every rewritten hash recomputes; the ledger is left as written (A43); the
        opened result gains id-migrated, its grade and uses kept (A42, A43); writing is refused until approved."""
        with tempfile.TemporaryDirectory() as d:
            docs = chain_docs()
            write(Path(d), docs)
            loaded = migrate.load_set([d], Path(d))
            report = migrate.verify(loaded)
            res = migrate.rewrite(loaded, report)
            self.assertEqual(res["status"], "ok", res.get("refusals"))
            self.assertFalse(validate(res["record"], "simcal_id_migration.json").errors)
            rewritten, hmap = res["documents"], res["hash_map"]
            self.assertNotIn("ledger.json", rewritten)
            self.assertEqual(res["record"]["event_records_as_written"], ["ledger.json"])
            self.assertFalse(OLD_ID.search(json.dumps(rewritten)))
            cal, val = rewritten["cal.json"], rewritten["val.json"]
            self.assertEqual(rewritten["contract.json"]["data"]["calibration_releases"], [release_hash(cal)])
            self.assertEqual(hmap[release_hash(docs["cal.json"])], release_hash(cal))
            csha = canonical_sha256(rewritten["contract.json"])
            r, p = rewritten["result.json"], rewritten["payload.json"]
            self.assertEqual((r["contract_sha256"], p["contract_sha256"]), (csha, csha))
            self.assertEqual(r["version_id"], version_id(p))
            self.assertEqual(r["result_sha256"], canonical_sha256({k: v for k, v in r.items() if k != "result_sha256"}))
            self.assertIn(migrate.MIGRATED_FLAG, r["grade"]["flags"])
            self.assertEqual(r["grade"]["uses"], docs["result.json"]["grade"]["uses"])
            dr = rewritten["down_result.json"]
            self.assertNotIn(migrate.MIGRATED_FLAG, dr["grade"]["flags"])
            self.assertEqual(rewritten["down_contract.json"]["upstream"][0]["result_sha256"], r["result_sha256"])
            self.assertEqual(rewritten["payload_down.json"]["parent_versions"], [r["version_id"]])
            self.assertEqual(dr["version_id"], version_id(rewritten["payload_down.json"]))
            # review V3: lineage, nuisance_versions and kappa follow the map; the rewritten set has no open citation
            from core.simcal.data_release import kappa_id
            self.assertEqual(cal["lineage"]["derived_from"], [release_hash(rewritten["parent.json"])])
            self.assertEqual(dr["nuisance_versions"], [r["version_id"]])
            self.assertEqual(r["kappa"], kappa_id(csha, canonical_sha256(rewritten["plan.json"]), str(r["engine_version"])))
            self.assertEqual(hmap[docs["result.json"]["kappa"]], r["kappa"])
            with tempfile.TemporaryDirectory() as d3:
                write(Path(d3), {**rewritten, "ledger.json": docs["ledger.json"]})
                rc, out = tool(d3, "--check")
                self.assertEqual((rc, out["status"]), (0, "ok"))
                ledger_open = {c["field"] for c in out["open_citations"] if c["path"].endswith("ledger.json")}
                self.assertEqual({c["path"].rsplit("/", 1)[-1] for c in out["open_citations"]}, {"ledger.json"})
                self.assertTrue(ledger_open)        # the ledger keeps the old hashes (A43): resolved through hash_map
                self.assertTrue(all(c["sha256"] in hmap for c in out["open_citations"]))
            row = next(f for f in res["record"]["files"] if f["path"] == "result.json")
            self.assertTrue(row["lock_attested_only_by_record"])
            # the ledger's old hashes resolve through the map (A43)
            ev = docs["ledger.json"]["events"][1]
            self.assertEqual(hmap[ev["channel"]["contract_sha256"]], csha)
            self.assertEqual(hmap[ev["release_sha256"]], release_hash(val))
            # idempotence: the rewritten set has nothing left to rewrite
            with tempfile.TemporaryDirectory() as d2:
                write(Path(d2), rewritten)
                again = migrate.load_set([d2], Path(d2))
                res2 = migrate.rewrite(again, migrate.verify(again))
                self.assertEqual((res2["status"], res2["documents"], res2["hash_map"]), ("ok", {}, {}))
            # the CLI: dry run ok, writing refused until the author approves (A40)
            out_dir = Path(d) / "out"
            out_dir.mkdir()
            rc, out = tool(*[Path(d) / n for n in docs], "--base", d, "--rewrite", out_dir, "--record",
                           Path(d) / "rec.json", "--dry-run")
            self.assertEqual((rc, out["status"]), (0, "ok"))
            rc, out = tool(*[Path(d) / n for n in docs], "--base", d, "--rewrite", out_dir, "--record",
                           Path(d) / "rec.json")
            self.assertEqual((rc, out["refusals"][0]["code"]), (1, "rewrite.not_approved"))
            self.assertEqual(list(out_dir.iterdir()), [])

    def test_opened_result_without_its_ledger_is_refused(self):     # negative control (review V4)
        with tempfile.TemporaryDirectory() as d:
            write(Path(d), {k: v for k, v in chain_docs().items() if k != "ledger.json"})
            loaded = migrate.load_set([d], Path(d))
            res = migrate.rewrite(loaded, migrate.verify(loaded))
            self.assertEqual(res["status"], "refused")
            self.assertEqual({(r["code"], r["path"]) for r in res["refusals"]}, {("rewrite.opening_unproven", "result.json")})

    def test_fixture_nested_contract_is_remapped(self):        # review V10
        """A fixture whose nested contract cites top-level releases of the set: the rewrite remaps them, and the
        rewritten set has no open citation outside the ledger."""
        docs = chain_docs()
        docs["fx.json"] = {"schema": "calibration-fixture/1", "fixture": "nested", "description": "synthetic",
                           "status": "synthetic", "contract": copy.deepcopy(docs["contract.json"]),
                           "plan": copy.deepcopy(docs["plan.json"])}
        with tempfile.TemporaryDirectory() as d:
            write(Path(d), docs)
            loaded = migrate.load_set([d], Path(d))
            res = migrate.rewrite(loaded, migrate.verify(loaded))
            self.assertEqual(res["status"], "ok", res.get("refusals"))
            fx = res["documents"]["fx.json"]
            self.assertEqual(fx["contract"]["data"]["calibration_releases"],
                             [release_hash(res["documents"]["cal.json"])])
            with tempfile.TemporaryDirectory() as d2:
                write(Path(d2), {**res["documents"], "ledger.json": docs["ledger.json"]})
                rc, out = tool(d2, "--base", d2, "--check")
                self.assertEqual({c["path"] for c in out["open_citations"]}, {"ledger.json"})

    def test_nested_copy_of_a_top_level_plan(self):            # review V14: the third review's case
        """A fixture nesting a plan and a release identical to top-level ones, whose nested contract cites a contract
        and a result of the set: no false rewrite.cycle, and the rewrite does not depend on the fixture's file name
        (fx.json sorts before plan.json, zfx.json after it: the rename control)."""
        docs = chain_docs()
        nested = copy.deepcopy(docs["down_contract.json"])
        nested["previous_version_sha256"] = canonical_sha256(docs["contract.json"])
        fixture = {"schema": "calibration-fixture/1", "fixture": "nested", "description": "synthetic",
                   "status": "synthetic", "contract": nested, "plan": copy.deepcopy(docs["plan.json"]),
                   "release": copy.deepcopy(docs["cal.json"])}
        out = {}
        for name in ("fx.json", "zfx.json"):
            with tempfile.TemporaryDirectory() as d:
                write(Path(d), {**docs, name: fixture})
                loaded = migrate.load_set([d], Path(d))
                res = migrate.rewrite(loaded, migrate.verify(loaded))
            self.assertEqual(res["status"], "ok", (name, res.get("refusals")))
            rewritten = res["documents"]
            stale = {h for doc in rewritten.values() for h in re.findall(r"[0-9a-f]{64}", json.dumps(doc))
                     if res["hash_map"].get(h, h) != h}
            self.assertEqual(stale, set(), name)
            self.assertEqual(rewritten[name]["contract"]["upstream"][0]["result_sha256"],
                             rewritten["result.json"]["result_sha256"])
            self.assertEqual(rewritten[name]["contract"]["previous_version_sha256"],
                             canonical_sha256(rewritten["contract.json"]))
            out[name] = (res["hash_map"], rewritten.pop(name), rewritten)
        self.assertEqual(out["fx.json"], out["zfx.json"])

    def test_opening_evidence(self):                           # review V11
        docs = chain_docs()
        with tempfile.TemporaryDirectory() as d:                 # V not-applicable, ledger in the set: not refused
            write(Path(d), docs)
            loaded = migrate.load_set([d], Path(d))
            self.assertEqual(migrate.rewrite(loaded, migrate.verify(loaded))["status"], "ok")
        bad = copy.deepcopy(docs)                                # a validated grade, validation {}, no kappa
        bad["down_result.json"]["grade"] = docs["result.json"]["grade"]
        bad["down_result.json"]["validation"] = {}
        from core.simcal.deps import finalize_result as fin
        bad["down_result.json"] = fin({k: v for k, v in bad["down_result.json"].items()
                                       if k not in ("version_id", "result_sha256")}, bad["payload_down.json"])
        with tempfile.TemporaryDirectory() as d:
            write(Path(d), bad)
            loaded = migrate.load_set([d], Path(d))
            res = migrate.rewrite(loaded, migrate.verify(loaded))
            self.assertEqual({(r["code"], r["path"]) for r in res["refusals"]},
                             {("rewrite.opening_unproven", "down_result.json")})

    def test_kappa_over_the_other_plan_form(self):             # review V12
        """A non-ASCII plan; the result cites its canonical/1 hash but kappa was written by validate.kappa_record over
        the ASCII form: the rewrite recomputes kappa in that form."""
        import hashlib
        from core.simcal.validate import kappa_record
        docs = chain_docs()
        docs["plan.json"]["note"] = "synthétique"
        psha = canonical_sha256(docs["plan.json"])
        csha = canonical_sha256(docs["contract.json"])
        r = docs["result.json"]
        payload = dict(docs["payload.json"], plan_sha256=psha)
        rec = kappa_record(csha, docs["plan.json"], str(r["engine_version"]))
        self.assertNotEqual(rec["plan_sha256"], psha)
        base = {k: v for k, v in r.items() if k not in ("version_id", "result_sha256")}
        base.update(plan_sha256=psha, kappa=rec["kappa"])
        docs["result.json"], docs["payload.json"] = finalize_result(base, payload), payload
        p2 = dict(docs["payload_down.json"], plan_sha256=psha, parent_versions=[docs["result.json"]["version_id"]])
        dc = copy.deepcopy(docs["down_contract.json"])
        dc["upstream"] = [{"result_sha256": docs["result.json"]["result_sha256"], "usages": ["production"]}]
        p2["contract_sha256"] = canonical_sha256(dc)
        dr = {k: v for k, v in docs["down_result.json"].items() if k not in ("version_id", "result_sha256")}
        dr.update(plan_sha256=psha, contract_sha256=p2["contract_sha256"], contract_versions=[p2["contract_sha256"]],
                  upstream=dc["upstream"], nuisance_versions=[docs["result.json"]["version_id"]])
        docs["down_contract.json"], docs["payload_down.json"] = dc, p2
        docs["down_result.json"] = finalize_result(dr, p2)
        with tempfile.TemporaryDirectory() as d:
            write(Path(d), docs)
            loaded = migrate.load_set([d], Path(d))
            res = migrate.rewrite(loaded, migrate.verify(loaded))
            self.assertEqual(res["status"], "ok", res.get("refusals"))
            new_plan, new_c = res["documents"]["plan.json"], canonical_sha256(res["documents"]["contract.json"])
            ascii_new = hashlib.sha256(json.dumps(new_plan, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
            want = hashlib.sha256(f"{new_c}|{ascii_new}|{r['engine_version']}".encode()).hexdigest()
            self.assertEqual(res["documents"]["result.json"]["kappa"], want)

    def test_rewrite_needs_closure_and_payload(self):          # negative controls
        docs = chain_docs()
        with tempfile.TemporaryDirectory() as d:
            write(Path(d), {k: v for k, v in docs.items() if k != "val.json"})       # a cited release outside
            loaded = migrate.load_set([d], Path(d))
            res = migrate.rewrite(loaded, migrate.verify(loaded))
            self.assertEqual(res["status"], "refused")
            self.assertIn("closure.open", {r["code"] for r in res["refusals"]})
        with tempfile.TemporaryDirectory() as d:
            write(Path(d), {k: v for k, v in docs.items() if k != "payload_down.json"})
            loaded = migrate.load_set([d], Path(d))
            res = migrate.rewrite(loaded, migrate.verify(loaded))
            self.assertIn("rewrite.payload_missing", {r["code"] for r in res["refusals"]})


class GoldenAttestation(unittest.TestCase):
    """A41: the attestation beside the golden covers exactly the 23 old-id cases' inputs and is what the tool writes."""

    def old_cases(self, golden):
        return sorted(k for k, c in golden["cases"].items() if c["kind"] == "cli"
                      and OLD_ID.search("".join(v if isinstance(v, str) else json.dumps(v) for v in c["files"].values())))

    def test_attestation_is_the_tools_output(self):
        golden = json.loads(GOLDEN.read_text())
        cases = self.old_cases(golden)
        self.assertEqual(len(cases), 23)
        with tempfile.TemporaryDirectory() as d:
            for cid in cases:
                for name, text in golden["cases"][cid]["files"].items():
                    (Path(d) / cid).mkdir(exist_ok=True)
                    (Path(d) / cid / name).write_text(text)
            att = Path(d) / "att.json"
            rc, _ = tool(d, "--base", d, "--attest", att)
            self.assertEqual(rc, 0)
            self.assertEqual(json.loads(att.read_text()), json.loads(GOLDEN_ATTESTATION.read_text()))
        doc = json.loads(GOLDEN_ATTESTATION.read_text())
        self.assertFalse(validate(doc, "simcal_id_attestation.json").errors)
        self.assertEqual({d["path"].split("/")[0] for d in doc["documents"]}, set(cases))

    def test_0_73_flip_keeps_the_23_cases(self):
        """T3 (judged only in the capture environment): under the rule with the attestation the 23 cases give the
        golden's bytes; without it (negative control) every one differs."""
        import simcal_phase5_gates as G
        if G.environment() != CAPTURE_ENV:
            self.skipTest(f"T3 is judged in the capture environment {CAPTURE_ENV}, not {G.environment()}")
        threads = {v: os.environ.get(v) for v in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS")}
        if any(t != "1" for t in threads.values()):      # the capture environment runs one BLAS thread (gate record)
            self.skipTest(f"T3 is judged with one BLAS thread, not {threads}")
        golden = json.loads(GOLDEN.read_text())
        renamed = {"contract_check_accepted", "contract_check_rejected"}   # differ since 0.70.0 by script names (A38)
        saved = G.GOLDEN_ATTESTATION
        with Rule():
            try:
                for cid in self.old_cases(golden):
                    case = golden["cases"][cid]
                    G.GOLDEN_ATTESTATION = saved
                    if cid in renamed:                   # judged by exit code and the refusal only
                        now = G.run_case(case)
                        self.assertEqual(now["returncode"], case["golden"]["returncode"], cid)
                        self.assertNotIn("legacy_schema_id_unattested", now["stdout"], cid)
                        G.GOLDEN_ATTESTATION = Path("/nonexistent")
                        self.assertIn("legacy_schema_id_unattested", G.run_case(case)["stdout"], cid)
                        continue
                    self.assertTrue(G.compare_case(case["golden"], G.run_case(case))["identical"], cid)
                    G.GOLDEN_ATTESTATION = Path("/nonexistent")
                    self.assertFalse(G.compare_case(case["golden"], G.run_case(case))["identical"], cid)
            finally:
                G.GOLDEN_ATTESTATION = saved


def example(name):
    d = json.loads((EXAMPLES / f"{name}.binding.example.json").read_text())
    return copy.deepcopy(d["contract_fragment"]), copy.deepcopy(d["plan"])


def codes(contract, plan):
    return [f["code"] for f in chain.g4sim_findings(contract, plan)]


class CheckerQuestions(unittest.TestCase):
    def test_examples_unchanged(self):                         # T5 positive controls
        for f in sorted(EXAMPLES.glob("*.binding.example.json")):
            c, p = example(f.name.split(".")[0])
            self.assertEqual(codes(c, p), [], f.name)

    def test_stage_reads_match_the_digitization(self):
        self.assertEqual(chain.STAGE_READS["4b"], design_g4sim.SENSOR_FIELDS)
        # review V7: the scintillation stage's fields are those job_from_documents reads with _value(sc, ...)
        import inspect
        src = inspect.getsource(design_g4sim.job_from_documents)
        self.assertEqual(set(chain.STAGE_READS["2:scintillation"]), set(re.findall(r'_value\(sc, "([a-z_A-Z]+)"\)', src)))

    def test_q1_parameter_the_stage_never_reads(self):         # negative
        c, p = example("hcal")
        c["parameters"].append({"name": "sipm_pixels", "role": "theta", "nodes": ["sensor"],
                                "mechanism": "nonlinearity", "physical_bounds": [100.0, 1e5],
                                "sampling_bounds": [500.0, 2e4],
                                "bindings": [{"document": "response-pipeline",
                                              "pointer": "/stages/2/parameters/saturation_pixels/value"}]})
        self.assertIn("binding.parameter_not_read", codes(c, p))
        self.assertEqual(chain.g4sim_candidates(c, p)["parameters"]["sipm_pixels"], [])
        c, p = example("ecal")
        ly = next(x for x in c["parameters"] if x["name"] == "light_yield")
        ly["bindings"][0]["pointer"] = "/stages/0/parameters/no_such_parameter/value"
        self.assertEqual(codes(c, p), ["binding.parameter_not_read"])

    def test_q2_injection_before_stage3(self):                 # negative and positive control
        c, p = example("ecal")
        c["references"].append({"id": "laser", "type": "mid-chain-injection",
                                "edge": {"from": "quanta", "to": "collection"}})
        self.assertIn("binding.injection_before_stage3", codes(c, p))
        c, p = example("ecal")
        c["references"].append({"id": "led", "type": "mid-chain-injection",
                                "edge": {"from": "collection", "to": "pde"}})
        p["node_binding"]["pde_split"] = True
        self.assertNotIn("binding.injection_before_stage3", codes(c, p))
        self.assertNotIn("binding.injection_light_pde", codes(c, p))

    def test_q3_optical_path_needs_efficiency_one(self):       # negative and positive control (review V1)
        c, p = example("dirc")
        c["references"].append({"id": "photons", "type": "mid-chain-injection", "edge": {"from": "tir", "to": "pde"}})
        self.assertIn("binding.injection_optical_pde", codes(c, p))
        p["node_binding"]["pde_split"] = True
        c["pde_split"] = {"parameters": ["pde_scale"], "sensor_surfaces": ["photocathode"], "model": "scale"}
        c["parameters"].append({"name": "pde_scale", "role": "theta", "nodes": ["pde"], "mechanism": "efficiency",
                                "physical_bounds": [0.0, 1.0], "sampling_bounds": [0.2, 0.6],
                                "bindings": [{"document": "evaluator", "pointer": "/pde"}]})
        self.assertIn("binding.injection_optical_pde", codes(c, p))        # no efficiency stated: not readable here
        for eff, fires in (("0.25", True), ("1", False)):
            p["node_binding"]["sensor_efficiency"] = {"photocathode": [eff, eff]}
            self.assertEqual("binding.injection_optical_pde" in codes(c, p), fires, eff)
            self.assertEqual("pde_split.optical_efficiency_not_one" in self.contract_codes(c, eff), fires, eff)

    def test_q3_classic_split_not_refused(self):              # review V9: the reviewer's counterexample
        """The classic PDE split of section 6.7 keeps the physical efficiency in production (0.25): a mid-chain
        injection out of the simulation on an edge the plan-level rule allows (here transport -> quanta, rows 1->2) gets
        no optical_efficiency_not_one, with or without a `mapping` entry, in both map modes."""
        import test_simcal_pde_split as TP
        for mode in ("fixed", "varies-with-theta"):
            c = TP.contract(map_mode=mode)
            c["references"].append({"id": "hits", "type": "mid-chain-injection",
                                    "edge": {"from": "transport", "to": "quanta"}, "observation": "module"})
            for mapping in (False, True):
                entry = {"detector_spec": "spec.json"}
                if mapping:
                    entry["mapping"] = {"segmentation": {}, "component": "c"}
                self.assertNotIn("pde_split.optical_efficiency_not_one", self.contract_codes(c, "0.25", entry),
                                 (mode, mapping))

    def contract_codes(self, contract, efficiency, entry=None):
        """simcal_contract.py check --model-documents's PDE-split rules (pde_documents) on a detector spec whose
        sensor surface `photocathode` has the given production efficiency, with no efficiency map (optical path)."""
        import importlib.util
        import test_simcal_pde_split as TP
        spec = importlib.util.spec_from_file_location("simcal_contract_cli", ROOT / "skills" / "hep-statistics" /
                                                      "scripts" / "simcal_contract.py")
        cli = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cli)
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "spec.json").write_text(json.dumps(TP.optical_spec(efficiency=efficiency)))
            (Path(d) / "docs.json").write_text(json.dumps({"nominal": entry or {"detector_spec": "spec.json"}}))
            return {f["code"] for f in cli.pde_documents(contract, str(Path(d) / "docs.json"))}


class BbFitStart(unittest.TestCase):
    """Q4 (CHK-AT-08-01 reproduced against bb_fit): a naive fit trapped at the wrong-yield floor no longer traps the
    Barlow-Beeston fit; an untrapped fit is unchanged bit for bit."""
    TRAPPED = {"data": [67592, 201993, 403635, 204999, 78358, 28056, 11381, 3761],
               "templates": {"right": [389, 1212, 2481, 1180, 431, 34, 3, 1],
                             "wrong": [1, 4, 57, 356, 1212, 2456, 1276, 380]},
               "mc_events": {"right": 11290, "wrong": 11290}}       # 1e6 events, c = 0.05, seed 1: oracle 0.050

    def test_trapped_toy(self):
        from core.stats import template_fit as T
        r = T.bb_fit(copy.deepcopy(self.TRAPPED))
        bb = r["barlow_beeston"]
        rate = bb["wrong"]["yield"] / (bb["wrong"]["yield"] + bb["right"]["yield"])
        self.assertGreater(rate, 0.03)                       # before the fix: about 7e-7, status ok
        self.assertLess(rate, 0.07)

    def test_untrapped_fit_unchanged(self):
        from core.stats import template_fit as T
        doc = copy.deepcopy(self.TRAPPED)
        doc["data"] = [max(1, v // 20) for v in doc["data"]]       # 5e4 events: not trapped
        names, counts, m, mc = T._load(doc)
        yn = T._fit_yields_full(counts, m, mc, "naive")[0]
        self.assertEqual(T._fit_bb(counts, m, mc, yn)[:3], T._fit_yields_full(counts, m, mc, "bb", yn)[:3])


if __name__ == "__main__":
    unittest.main()
