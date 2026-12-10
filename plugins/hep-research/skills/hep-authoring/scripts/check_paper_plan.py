#!/usr/bin/env python3
"""Check a paper plan file (assets/paper/paper-plan.schema.json; references/paper-planning.md) and run its modes.

Usage:
  check_paper_plan.py --plan PLAN.json
  check_paper_plan.py --mode plan-structure --plan PLAN.json [--manuscript MAIN.tex|MAIN.md] [--project-root DIR]
  check_paper_plan.py --mode content-coverage [--blueprint TYPE [--blueprint-variant NAME]]
                      (--project-root DIR | --artifacts-dir DIR)
                      [--record RECORD.json ...] [--plan PLAN.json] [--stage STAGE]
  check_paper_plan.py --mode argument --plan PLAN.json [--record RECORD.json ...]

The plan's shape is validated first: an invalid plan (schema, a duplicate id, an id that is or starts with a number
form, a decimal, percentage, uncertainty, exponent form, name = number or integer with a unit in free text, a heuristic
pattern; a float label planned twice) exits 2 before any mode runs. The plan refers to results, citations and claims
by id only; it holds no number of a result. A partial plan is valid: each mode runs on the parts it needs and says so
when they are absent.

Modes (--mode may be repeated; without one only the shape is checked):
  plan-structure    against the manuscript (--manuscript, else the plan's draft, relative to the plan file; LaTeX
                    through its literal includes, or Markdown): planned sections present and in order, each section's
                    length against its budget share (counting convention in the report: words, one unit per CJK
                    character, one per inline formula; floats, display equations and commands not counted), floats
                    placed in the planned section, supplement floats absent from the manuscript. Needs plan sections.
  content-coverage  for a blueprint type (--blueprint, else the plan's blueprint; --blueprint-variant applies one of
                    the type's variants, for example search: null-result) and a project: the artifacts in
                    artifacts_dir (--artifacts-dir, else the project's hep-research.project.json artifacts_dir, default
                    ./hep-research-artifacts/), the communication records (--record, else every communication artifact
                    found there) and the plan's content items: per blueprint item, the artifacts, claims and record
                    fields that satisfy it by the kinds and fields the blueprint declares (satisfied_by); items with none,
                    each with the owner skill to ask; items whose only evidence carries a status the intended stage
                    (--stage, else the plan's intended_stage) cannot show, from assets/paper/stage-rules.json (encoded
                    from references/collaboration-results-lifecycle.md). Matching is by declared kinds and fields only;
                    no text is read.
  argument          the argument map (plan claims and assumptions; references/paper-argument-design.md): every claim
                    located in the abstract or conclusions (else every claim nothing else rests on, else every claim)
                    reaches evidence leaves (artifacts or citations) through its support with no cycle (a cycle outside
                    that set is reported too); each carries the qualifier ids,
                    the assumptions (by used_by) and the non-observed statuses of the claims it rests on, or a
                    removed_qualifiers entry for each; with a communication record (--record, else the plan's
                    communication_record), every claim_id exists there. Structural checks of declared fields only: no
                    text is read and no warrant is judged. Needs plan claims.

Findings are advisory and never change the exit code; each carries a label (declared-fields: compared declared fields;
counted: a count under the stated convention). Exit codes: 0 the requested checks ran; 2 invalid invocation, a missing
input, an invalid plan, an option of a mode not requested, a --record that is not a JSON object (or whose extension
is not one, or whose extension.claims is not a list), a project config that is not an object or whose artifacts_dir is
not a string, an unknown blueprint type, variant or stage; 3 a requested mode could not run (the plan lacks the part
it needs) or includes could not be followed. Output: one JSON object (report_version 1.0.0) with status. Read-only;
standard library only.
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
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLUGIN = HERE.parents[2]
sys.dont_write_bytecode = True  # importing siblings and plugin packages leaves no __pycache__ (F-10)
for _p in (str(PLUGIN), str(HERE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from communication_lib import blueprints as B  # noqa: E402
from communication_lib import manuscript_text as T  # noqa: E402
from communication_lib import paper_plan as P  # noqa: E402

CONFIG_NAME = "hep-research.project.json"
DEFAULT_ARTIFACTS_DIR = "hep-research-artifacts"


def emit(report: dict, code: int) -> int:
    report = {"report_version": "1.0.0", "tool": "check_paper_plan",
              "status": {0: "pass", 2: "input-error", 3: "incomplete"}[code], "exit_code": code, **report}
    print(json.dumps(report, indent=1, ensure_ascii=False, default=str))
    return code


def fail(msg: str, **extra) -> int:
    print(f"error: {msg}", file=sys.stderr)
    return emit({"message": msg, **extra}, 2)


def _artifacts_dir(args) -> Path | None:
    """The artifacts folder; ValueError when the project config is not an object or its artifacts_dir not a string."""
    if args.artifacts_dir:
        return args.artifacts_dir
    if args.project_root is None:
        return None
    cfg = args.project_root / CONFIG_NAME
    rel = DEFAULT_ARTIFACTS_DIR
    if cfg.is_file():
        try:
            doc = json.loads(cfg.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            doc = {}
        if not isinstance(doc, dict):
            raise ValueError(f"{cfg} is not a JSON object")
        rel = doc.get("artifacts_dir", rel)
        if not isinstance(rel, str) or not rel:
            raise ValueError(f"{cfg}: artifacts_dir is not a non-empty string")
    return (args.project_root / rel)


def _load_record(r: Path):
    """(doc, None) for a communication record file, or (None, the reason it is refused)."""
    if not r.is_file():
        return None, f"record {r} is not a file"
    try:
        doc = P.load_json(r)
    except (OSError, ValueError) as exc:
        return None, f"record {r} is not readable JSON: {exc}"
    if not isinstance(doc, dict):
        return None, f"record {r} is not a JSON object (a communication record)"
    if doc.get("extension") is not None and not isinstance(doc["extension"], dict):
        return None, f"record {r}: extension is not an object"
    if (doc.get("extension") or {}).get("claims") is not None and not isinstance(doc["extension"]["claims"], list):
        return None, f"record {r}: extension.claims is not a list"
    return doc, None


def _read_artifacts(folder: Path):
    arts, skipped = [], []
    for p in sorted(folder.rglob("*.json")):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            skipped.append({"path": str(p), "reason": f"unreadable: {exc}"})
            continue
        if isinstance(d, dict) and isinstance(d.get("artifact_type"), str) and d["artifact_type"] \
                and isinstance(d.get("artifact_id"), str) and d["artifact_id"]:
            arts.append((p, d))
        else:
            skipped.append({"path": str(p), "reason": "not an artifact envelope (no string artifact_type and artifact_id)"})
    return arts, skipped


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--plan", type=Path, metavar="PLAN.json", help="the paper plan file (beside the draft)")
    ap.add_argument("--mode", action="append", choices=P.MODES, default=[], help="a check to run (repeatable)")
    ap.add_argument("--manuscript", type=Path, metavar="MAIN.tex|MAIN.md", help="plan-structure: the manuscript (default: the plan's draft)")
    ap.add_argument("--project-root", type=Path, metavar="DIR", help="the project folder (hep-research.project.json); "
                    "also bounds which included files are opened")
    ap.add_argument("--artifacts-dir", type=Path, metavar="DIR", help="content-coverage: the artifacts folder (default: from the project)")
    ap.add_argument("--record", type=Path, action="append", default=[], metavar="RECORD.json",
                    help="content-coverage, argument: a communication record (repeatable; default: those in artifacts_dir "
                    "for content-coverage, the plan's communication_record for argument)")
    ap.add_argument("--blueprint", metavar="TYPE", help="content-coverage: a type of assets/paper-blueprints.json (default: the plan's)")
    ap.add_argument("--blueprint-variant", metavar="NAME", help="content-coverage: a variant the blueprint type declares "
                    "(for example search: null-result)")
    ap.add_argument("--stage", metavar="STAGE", help="content-coverage: the intended stage, a key of assets/paper/stage-rules.json "
                    "(default: the plan's intended_stage)")
    try:
        args = ap.parse_args(argv)
    except SystemExit as exc:
        return fail("invalid invocation (see --help)") if exc.code else 0

    # an option of a mode that was not requested would be ignored silently: refuse it
    owners = {"--manuscript": ("plan-structure",), "--artifacts-dir": ("content-coverage",),
              "--blueprint": ("content-coverage",), "--blueprint-variant": ("content-coverage",),
              "--stage": ("content-coverage",), "--record": ("content-coverage", "argument"),
              "--project-root": ("plan-structure", "content-coverage")}
    for opt, modes in owners.items():
        given = getattr(args, opt[2:].replace("-", "_"))
        if given not in (None, []) and not set(modes) & set(args.mode):
            return fail(f"{opt} applies only to --mode {' or '.join(modes)}, which was not requested")

    plan = None
    if args.plan is not None:
        if not args.plan.is_file():
            return fail(f"plan {args.plan} is not a file")
        try:
            plan = P.load_json(args.plan)
        except (OSError, ValueError) as exc:
            return fail(f"plan {args.plan} is not readable JSON: {exc}")
        errors = P.validate_plan(plan)
        if errors:
            return fail("the plan does not match assets/paper/paper-plan.schema.json", plan_errors=errors)
    elif not args.mode:
        return fail("give --plan PLAN.json and/or --mode")
    report = {"plan": str(args.plan) if args.plan else None,
              "plan_parts": P.parts_present(plan) if plan else [], "modes": {}, "findings": []}
    code = 0

    if "plan-structure" in args.mode:
        if plan is None:
            return fail("plan-structure needs --plan")
        if not plan.get("sections"):  # a partial plan: the mode cannot run, whatever the manuscript
            report["modes"]["plan-structure"] = {"ran": False, "reason": "the plan has no sections (a partial plan)"}
            code = 3
        else:
            manuscript = args.manuscript or ((args.plan.parent / plan["draft"]) if plan.get("draft") else None)
            if manuscript is None:
                return fail("plan-structure needs --manuscript or a draft in the plan")
            if not manuscript.is_file():
                return fail(f"manuscript {manuscript} is not a file")
            build = manuscript.resolve().parent
            ms = T.read_manuscript(manuscript, args.project_root or build, build)
            res = P.plan_structure(plan, ms)
            res["ran"] = True
            report["modes"]["plan-structure"] = res
            report["findings"] += res["findings"]
            if res["coverage"] != "complete":
                code = 3

    if "content-coverage" in args.mode:
        btype = args.blueprint or (plan or {}).get("blueprint")
        blueprints = B.load()
        if not btype:
            return fail("content-coverage needs --blueprint TYPE or a blueprint in the plan")
        if btype not in blueprints["types"]:
            return fail(f"unknown blueprint type {btype!r}; known: {', '.join(sorted(blueprints['types']))}")
        variant = args.blueprint_variant
        if variant and variant not in blueprints["types"][btype].get("variants", {}):
            return fail(f"blueprint type {btype!r} declares no variant {variant!r}; known: "
                        f"{', '.join(sorted(blueprints['types'][btype].get('variants', {}))) or 'none'}")
        rules = P.load_json(P.STAGE_RULES)
        stage = args.stage or (plan or {}).get("intended_stage")
        if stage and stage not in rules["stages"]:
            return fail(f"unknown stage {stage!r}; known: {', '.join(rules['stages'])}")
        try:
            folder = _artifacts_dir(args)
        except ValueError as exc:
            return fail(f"project config: {exc}")
        if folder is None:
            return fail("content-coverage needs --project-root or --artifacts-dir")
        if args.project_root is not None and not args.project_root.is_dir():
            return fail(f"project root {args.project_root} is not a folder")
        if not folder.is_dir():
            return fail(f"artifacts_dir {folder} is not a folder")
        artifacts, skipped = _read_artifacts(folder)
        records = []
        for r in args.record:
            doc, why = _load_record(r)
            if why:
                return fail(why)
            records.append((r, doc))
        if not args.record:
            records = [(p, d) for p, d in artifacts if d.get("artifact_type") == "communication"]
        res = P.content_coverage(btype, blueprints, artifacts, records, plan, stage, rules, variant=variant)
        res["artifacts_dir"] = str(folder)
        res["skipped_files"] = skipped
        res["ran"] = True
        report["modes"]["content-coverage"] = res
        report["findings"] += res["findings"]
    if "argument" in args.mode:
        if plan is None:
            return fail("argument needs --plan")
        if not plan.get("claims"):
            report["modes"]["argument"] = {"ran": False, "reason": "the plan has no claims (a partial plan)"}
            code = 3
        else:
            paths = list(args.record)
            if not paths and plan.get("communication_record"):
                paths = [args.plan.parent / plan["communication_record"]]
            ids = None
            if paths:
                ids = set()
                for r in paths:
                    doc, why = _load_record(r)
                    if why:
                        return fail(why)
                    ids |= P.record_claim_ids([(r, doc)])
            res = P.argument_map(plan, ids)
            res["records"] = [str(r) for r in paths]
            res["ran"] = True
            report["modes"]["argument"] = res
            report["findings"] += res["findings"]
    report["note"] = "advisory: findings never change the exit code"
    return emit(report, code)


if __name__ == "__main__":
    sys.exit(main())
