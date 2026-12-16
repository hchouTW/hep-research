#!/usr/bin/env python3
"""Stage graph, candidate methods and reference coverage (simulator calibration workflow, Part B sections 3.1, 3.4,
3.6; owner of the DAG and injection-point split, candidate methods and gate P4).

  simcal_chain.py check      --contract FILE                 the stage graph and the placement of references
  simcal_chain.py candidates --contract FILE --plan FILE     candidate methods per parameter (section 3.6 step 1)
  simcal_chain.py p4         --contract FILE                 directed reachability: can each theta be constrained?
FILE is a simcal-contract/1 (or a simcal-fixture/1, whose contract and plan are used). With g4sim (a plan
with node_binding, phase 3) the candidates come from section 11.4 Table 2: each theta/phi's field bindings give its
rows, the node binding (Table 1) the preconditions; each candidate states whether it forms event weights (D75) and
each excluded method its reason (moments-only recording, a fast_sim_envelope, D83 (7) for a misaligned geometry).
Output: one JSON object; status ok/passed (exit 0), failed (exit 1: findings, a parameter without candidate, or P4
failed, remedy level contract), incomplete (exit 3: a PDE-split parameter applied by the evaluator, section 6.7),
rejected (exit 2: unreadable input). Standard library only. Phases 0 and 3 (section 17).
Applicability (hep-statistics T2; contracts/tool_contracts/simcal_chain.json through core/stats/applicability_table.json;
--applicability FILE on check and p4): "assumption_ledger" lists stage-graph-dag and references-placed (fail: the
findings above) and, for p4, reference-coverage (fail: a theta no enabled reference can constrain, gate P4). A missing
declaration is incomplete (exit 3); a bad --applicability file is rejected (exit 2).
"""
from __future__ import annotations
if __name__ == "__main__":  # hep-research interpreter guard (tests/tools/test_python_compat.py)
    import sys as _sys
    from pathlib import Path as _Path
    _sys.dont_write_bytecode = True
    _root = str(_Path(__file__).resolve().parents[3])
    if _root not in _sys.path:
        _sys.path.insert(0, _root)
    try:
        from core.interpreter_guard import guard as _guard
    except ImportError:  # copied outside the plugin
        pass
    else:
        _guard()

import argparse
import sys

from core.simcal import chain, io

ENTRY = "skills/hep-statistics/scripts/simcal_chain.py"  # key of the declarations in the applicability table
DECLARED = ("check", "p4")  # operations with applicability declarations (T2)


def _contract_and_plan(path, plan_path=None):
    doc = io.load(path)
    if not isinstance(doc, dict):
        raise io.InputError("a contract or fixture is a JSON object")
    contract, plan = (doc["contract"], doc.get("plan")) if doc.get("schema") == "simcal-fixture/1" else (doc, None)
    if plan_path:
        plan = io.load(plan_path)
    if not isinstance(contract.get("stage_graph"), dict):
        raise io.InputError("the contract has no stage_graph")
    return contract, plan


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("check", "candidates", "p4"):
        p = sub.add_parser(name)
        p.add_argument("--contract", required=True)
        if name == "candidates":
            p.add_argument("--plan", help="simcal-plan/1 (default: the fixture's plan)")
        else:
            from core.stats import applicability
            applicability.add_argument(p)
    args = ap.parse_args(argv)

    def go():
        ctx = None
        if args.cmd in DECLARED:
            from core.stats import applicability
            try:
                ctx = applicability.Context(applicability.load(ENTRY, args.cmd),
                                            applicability.read_options(args.applicability, io.InputError),
                                            error=io.InputError)
            except applicability.DeclarationMissing as exc:
                return {"status": "incomplete", "incomplete_reasons": ["applicability-declaration-missing"],
                        "error": str(exc)}
        contract, plan = _contract_and_plan(args.contract, getattr(args, "plan", None))
        graph_findings = chain.check_graph(contract["stage_graph"])
        findings = graph_findings or chain.check_references(contract["stage_graph"], contract.get("references", []))
        if ctx is not None:
            ctx.check("stage-graph-dag", not graph_findings, evidence={"findings": len(graph_findings)})
            if not graph_findings:
                ctx.check("references-placed", not findings, evidence={"findings": len(findings)})
        if args.cmd == "check" or findings:
            out = {"status": "failed" if findings else "ok", "findings": findings}
            return ctx.finish(out) if ctx is not None else out
        try:
            if args.cmd == "p4":
                out = chain.p4(contract)
                ctx.check("reference-coverage", out["status"] == "passed",
                          evidence={"unconstrainable": out["unconstrainable"]})
                return ctx.finish(out)
            if plan is None:
                raise io.InputError("candidates needs --plan (or a fixture with a plan)")
            return chain.candidate_methods(contract, plan)
        except KeyError as exc:
            raise io.InputError(f"a parameter acts on an undeclared node {exc}") from None
        except (AttributeError, TypeError) as exc:
            raise io.InputError(f"malformed plan or node binding: {exc}") from None
    return io.run(go)


if __name__ == "__main__":
    sys.exit(main())
