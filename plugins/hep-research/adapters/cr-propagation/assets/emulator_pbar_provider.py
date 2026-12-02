#!/usr/bin/env python3
"""cr-provider/1 entrypoint of emulator-pbar: p-bar/p, p-bar, p and He (and the dark-matter excess) from the P2
emulator model, inside its declared domain and only when its declared accuracy passed.

It reads an ml-artifact (task surrogate, written by skills/hep-ml/scripts/write_ml_artifact.py from the run summary of
emulator_pbar_model.py train) named by HEP_EMULATOR_PBAR_ML_ARTIFACT and the model file it lists as its checkpoint
(format emulator-pbar/1). No model is committed: without the variable every request fails with provider-error.
Standard library only (the model is evaluated by emulator_pbar_model's pure-Python functions).

Checks at start (any failure fails every request with provider-error, R4): the model file's sha256 equals the
artifact's model_hash; the artifact is a surrogate whose extrapolation_policy action is reject; the model's accuracy
rule is this code's ACCURACY_RULE (same sha256); the model's accuracy check passed; and the declared accuracy is
re-evaluated here from the held-out direct runs stored in the model and must pass again (a misread model, or a model
whose recorded verdict its own numbers contradict, is refused).
Request: transport null or equal (canonical sha256) to the model's transport block; observables among the model's, on
its axis, with bins a contiguous run of its data bins (edges within relative 1e-9; else unsupported-observable); want
lis only. Point: every coordinate parameter of the model; fixed parameters may be given only at their value; the
dark-matter parameters dm_mass_gev (a template mass, relative 1e-9) and dm_sigmav_cm3_s (>= 0; absent or 0: background
only). A point outside the domain (the box-only rule of check_surrogate_domain.py on the coordinates, the declared
balls' norms and the physical bounds: emulator_pbar_model.domain_status) is refused with out-of-domain, or with
--allow-outside-validated-range evaluated and labelled outside-validated-range; a dark-matter mass without template is
always refused (no interpolation in mass). Values: background exp(ln model) plus the dark-matter excess, which is
exactly linear in dm_sigmav_cm3_s. Uncertainties: none (the emulator error is bounded by the declared accuracy, 0.1
sigma_data); numerical_tolerance: the largest relative held-out error of the background. Labels: the model's.

Usage:
  python3 emulator_pbar_provider.py --request REQUEST.json --response RESPONSE.json [--allow-outside-validated-range]
  python3 emulator_pbar_provider.py --serve [--allow-outside-validated-range]
  python3 emulator_pbar_provider.py --declaration
Exit codes: 0 ok, 1 refused or every point failed, 3 some points failed, 2 unreadable request or unwritable response.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ADAPTER = HERE.parent
PLUGIN_ROOT = ADAPTER.parents[1]
sys.dont_write_bytecode = True
for _p in (str(PLUGIN_ROOT), str(HERE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import emulator_pbar_model as epm  # noqa: E402
from core.provider.entrypoint import respond, write_json_atomic  # noqa: E402
from core.provider.hashing import canonical_sha256  # noqa: E402
from core.provider.protocol import (  # noqa: E402
    OUTSIDE_LABEL,
    OUTSIDE_OPTION,
    failed_response,
    failed_result,
    response_status,
)
from core.status import exit_code  # noqa: E402

PROVIDER_ID = "emulator-pbar"
ARTIFACT_ENV = "HEP_EMULATOR_PBAR_ML_ARTIFACT"
EDGE_RTOL = 1e-9
DM_PARAMETERS = ("dm_mass_gev", "dm_sigmav_cm3_s")


class ModelError(RuntimeError):
    """The artifact or model cannot be used (every request fails with provider-error)."""


class Refusal(Exception):
    def __init__(self, reason: str, detail: str):
        super().__init__(detail)
        self.reason, self.detail = reason, detail


class PbarEmulator:
    def __init__(self, artifact_path: Path):
        self.artifact_path = Path(artifact_path)
        try:
            self.artifact = json.loads(self.artifact_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise ModelError(f"cannot read the ml-artifact {self.artifact_path.name}: {exc}") from None
        ext = self.artifact.get("extension") or {}
        if self.artifact.get("artifact_type") != "ml-artifact" or ext.get("task") != "surrogate":
            raise ModelError("the artifact is not an ml-artifact of task surrogate")
        if (ext.get("extrapolation_policy") or {}).get("action") != "reject":
            raise ModelError("the artifact's extrapolation_policy action is not reject")
        refs = [o.get("ref") for o in self.artifact.get("outputs") or [] if o.get("kind") == "checkpoint"]
        if len(refs) != 1:
            raise ModelError("the artifact must list exactly one checkpoint (the model file)")
        try:
            raw = (self.artifact_path.parent / refs[0]).read_bytes()
        except OSError as exc:
            raise ModelError(f"cannot read the model file {refs[0]}: {exc}") from None
        self.model_sha256 = hashlib.sha256(raw).hexdigest()
        if ext.get("model_hash") != "sha256:" + self.model_sha256:
            raise ModelError(f"the model file's sha256 {self.model_sha256[:12]}... is not the artifact's model_hash")
        model = json.loads(raw)
        if model.get("format") != epm.FORMAT:
            raise ModelError(f"the model is not {epm.FORMAT}")
        if model.get("accuracy_rule") != epm.ACCURACY_RULE or model.get("accuracy_rule_sha256") != epm.rule_sha256():
            raise ModelError("the model was validated under another accuracy rule than the declared one")
        if not (model.get("accuracy") or {}).get("passed"):
            raise ModelError("the model failed its declared accuracy on the held-out points: not usable")
        problems = epm.check_coordinates(model.get("coordinates"))
        if problems:
            raise ModelError("; ".join(problems))
        self.model, self.ext, self.spec = model, ext, model["coordinates"]
        self._recheck()
        self.observables = model["background"]["observables"]
        self.coord_params = epm.coordinate_parameters(self.spec)
        self.fixed = self.spec.get("fixed") or {}
        self.has_dm = bool((model.get("dm") or {}).get("templates"))

    def _recheck(self) -> None:
        held = self.model.get("held_out") or {}
        bg = epm.background_accuracy(self.model, self.spec, held.get("background") or [], self.model["sigma_data"])
        if not bg["passed"]:
            raise ModelError(f"the declared background accuracy does not hold when re-evaluated (worst {bg['worst']})")
        if self.model.get("dm") is not None:
            dm = epm.dm_accuracy(self.model, self.spec, held.get("dm") or [])
            if not dm["passed"]:
                raise ModelError("the declared dark-matter accuracy does not hold when re-evaluated")
        self.tolerance = max([r["max_relative_error"] for r in bg["points"]] or [0.0])


def artifact_path() -> Path | None:
    return Path(os.environ[ARTIFACT_ENV]) if os.environ.get(ARTIFACT_ENV) else None


def declaration(emulator: PbarEmulator | None = None) -> dict:
    """The adapter.json declaration; with a model, its own observables, axes, ranges and domain (a box containing
    the model's domain; the exact domain is checked per point) and the version + '+model.<sha256[:12]>'."""
    adapter = json.loads((ADAPTER / "adapter.json").read_text(encoding="utf-8"))
    decls = adapter["provider"] if isinstance(adapter["provider"], list) else [adapter["provider"]]
    decl = copy.deepcopy(next(d for d in decls if d["id"] == PROVIDER_ID))
    decl.setdefault("version", adapter["version"])
    if emulator is None:
        return decl
    obs = emulator.observables
    decl["version"] = f"{decl['version']}+model.{emulator.model_sha256[:12]}"
    domain = dict(emulator.model["parameter_box"])
    if emulator.has_dm:
        masses = [t["mass_gev"] for t in emulator.model["dm"]["templates"]]
        domain["dm_mass_gev"] = {"min": min(masses), "max": max(masses)}
        domain["dm_sigmav_cm3_s"] = dict(decl["domain"].get("dm_sigmav_cm3_s") or {"min": 0.0, "max": 1e-22})
    decl["domain"] = domain
    decl["observables"] = sorted({o["id"] for o in obs})
    decl["axes"] = sorted({o["axis"] for o in obs})
    decl["axis_ranges"] = {a: {"min": min(o["edges"][0] for o in obs if o["axis"] == a),
                               "max": max(o["edges"][-1] for o in obs if o["axis"] == a)} for a in decl["axes"]}
    sem = decl.get("observable_semantics") or {}
    decl["observable_semantics"] = {k: dict(v, axis=[o["axis"] for o in obs if o["id"] == k])
                                    for k, v in sem.items() if k in decl["observables"]}
    return decl


def _slot(emulator: PbarEmulator, obs: dict):
    return next((o for o in emulator.observables if o["id"] == obs.get("id") and o["axis"] == obs.get("axis")), None)


def _bin_slice(edges: list[float], wanted: list[float]) -> slice | None:
    for start, edge in enumerate(edges):
        if abs(edge - wanted[0]) <= EDGE_RTOL * abs(edge):
            stop = start + len(wanted) - 1
            if stop < len(edges) and all(abs(edges[start + i] - w) <= EDGE_RTOL * abs(w) for i, w in enumerate(wanted)):
                return slice(start, stop)
            return None
    return None


def request_problem(request, emulator: PbarEmulator):
    if not isinstance(request, dict) or not isinstance(request.get("observables"), list):
        return None
    transport = request.get("transport")
    if transport is not None and canonical_sha256(transport) != canonical_sha256(emulator.model.get("transport")):
        return ("out-of-domain", "the emulator was trained for one transport block; a request naming another cannot "
                "be emulated")
    for obs in request["observables"]:
        slot = _slot(emulator, obs) if isinstance(obs, dict) else None
        if slot is None:
            if isinstance(obs, dict) and obs.get("id") in {o["id"] for o in emulator.observables}:
                return ("unsupported-observable", f"{obs['id']} is emulated on the axis "
                        f"{next(o['axis'] for o in emulator.observables if o['id'] == obs['id'])} only")
            continue  # undeclared: refused by respond()
        try:
            wanted = [float(obs["bins"][0][0])] + [float(b[1]) for b in obs["bins"]]
        except (TypeError, IndexError, ValueError, KeyError):
            return None
        if _bin_slice(slot["edges"], wanted) is None:
            return ("unsupported-observable", f"{slot['id']} bins must be a contiguous run of the data bins "
                    f"({slot['edges'][0]:g} ... {slot['edges'][-1]:g}, {len(slot['edges']) - 1} bins)")
    return None


def point_values(emulator: PbarEmulator, point: dict, allow_outside: bool) -> tuple[dict, bool, str]:
    """({observable: values over all data bins}, outside, domain note); raises Refusal."""
    known = set(emulator.coord_params) | set(emulator.fixed) | (set(DM_PARAMETERS) if emulator.has_dm else set())
    extra = sorted(set(point) - known)
    if extra:
        raise Refusal("unknown-parameter", f"parameters {extra} are not parameters of this emulator model")
    missing = sorted(set(emulator.coord_params) - set(point))
    if missing:
        raise Refusal("invalid-request", f"the point lacks the model's coordinate parameters {missing}")
    for p, v in emulator.fixed.items():
        if p in point and abs(point[p] - v) > epm.FIXED_RTOL * max(1.0, abs(v)):
            raise Refusal("out-of-domain", f"{p} is held at {v!r} in this model, the point gives {point[p]!r}")
    try:
        z = epm.to_coordinates(emulator.spec, point)
    except ValueError as exc:
        raise Refusal("out-of-domain", str(exc)) from None
    status, outside_features = epm.domain_status(emulator.spec, point)
    outside = status != "inside"
    if outside and not allow_outside:
        raise Refusal("out-of-domain", f"outside the emulator's domain ({epm.DOMAIN_RULE}): {outside_features}")
    values = epm.background(emulator.model, z)
    sigmav = float(point.get("dm_sigmav_cm3_s", 0.0))
    if sigmav < 0:
        raise Refusal("out-of-domain", "dm_sigmav_cm3_s must be >= 0")
    if sigmav > 0:
        if "dm_mass_gev" not in point:
            raise Refusal("invalid-request", "dm_sigmav_cm3_s > 0 needs dm_mass_gev")
        template = epm.dm_template(emulator.model, float(point["dm_mass_gev"]))
        if template is None:
            raise Refusal("out-of-domain", f"no dark-matter template at dm_mass_gev={point['dm_mass_gev']!r} "
                          f"(masses {[t['mass_gev'] for t in emulator.model['dm']['templates']]}; no interpolation)")
        excess = epm.dm_excess(emulator.model, template, z, sigmav)
        values = {k: [v + e for v, e in zip(vals, excess.get(k) or [0.0] * len(vals))] for k, vals in values.items()}
    return values, outside, status


def _prediction(emulator: PbarEmulator, slot: dict, edges: list[float], vals: list[float], point: dict,
                status: str) -> dict:
    block = copy.deepcopy(slot.get("observable") or {})
    variables = block.get("variables") or [{"name": slot["axis"], "unit": slot.get("unit")}]
    block["variables"] = [dict(variables[0], edges=edges)]
    if isinstance(block.get("validity_range"), dict):
        block["validity_range"] = dict(block["validity_range"], min=edges[0], max=edges[-1])
    unit = (slot.get("observable") or {}).get("unit") or slot.get("value_unit") or "1"
    return {"observable": block, "derivation_status": "numerical-evidence",
            "parameter_point": {**{k: float(v) for k, v in point.items()},
                                "emulator_model": "sha256:" + emulator.model_sha256,
                                "ml_artifact": emulator.artifact.get("artifact_id"), "domain_status": status},
            "representation": "numerical",
            "values": {"edges": edges, "values": [float(v) for v in vals], "unit": unit},
            "uncertainties": [],
            "allowed_transformations": ["sub-range of the data bins"]}


def emulator_respond(request, decl: dict, emulator: PbarEmulator, allow_outside: bool) -> dict:
    problem = request_problem(request, emulator)
    if problem:
        return failed_response(request, *problem)
    refused: dict[int, Refusal] = {}

    def evaluate_point(req, point, context):
        try:
            values, outside, status = point_values(emulator, point, allow_outside)
        except Refusal as exc:
            refused[id(point)] = exc
            raise
        preds = []
        for obs in req["observables"]:
            edges = [float(obs["bins"][0][0])] + [float(b[1]) for b in obs["bins"]]
            slot = _slot(emulator, obs)
            sl = _bin_slice(slot["edges"], edges)
            preds.append(_prediction(emulator, slot, edges, values[slot["id"]][sl], point, status))
        labels = list(emulator.model.get("labels") or [])
        if outside or context["outside"]:
            labels.append(OUTSIDE_LABEL)
        return {"predictions": preds, "labels": labels, "computational_run_ref": None,
                "numerical_tolerance": emulator.tolerance}

    response = respond(request, decl, evaluate_point, allow_outside)
    if refused and response.get("results"):
        for k, point in enumerate(request["points"]):
            if id(point) in refused:
                exc = refused[id(point)]
                response["results"][k] = failed_result(k, point, exc.reason, exc.detail)
        response["status"] = response_status(response["results"])
    return response


def load_emulator():
    path = artifact_path()
    if path is None:
        return None, f"no model: set {ARTIFACT_ENV} to the emulator-pbar ml-artifact (none is committed)"
    try:
        return PbarEmulator(path), None
    except (ModelError, KeyError, TypeError, ValueError) as exc:
        return None, f"{type(exc).__name__}: {exc}"


def answer(request, allow_outside: bool, emulator, problem) -> dict:
    if emulator is None:
        return failed_response(request, "provider-error", f"the emulator cannot be loaded ({problem})")
    return emulator_respond(request, declaration(emulator), emulator, allow_outside)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--request", type=Path, help="request file (with --response)")
    parser.add_argument("--response", type=Path, help="response file to write (with --request)")
    parser.add_argument("--serve", action="store_true", help="JSON Lines session on stdin/stdout")
    parser.add_argument("--declaration", action="store_true",
                        help="print the effective declaration of the configured model (for a registry entry)")
    parser.add_argument(OUTSIDE_OPTION, action="store_true", dest="allow_outside",
                        help=f"evaluate points outside the domain; their results are labelled {OUTSIDE_LABEL}")
    args = parser.parse_args(argv)
    emulator, problem = load_emulator()
    if args.declaration:
        if emulator is None:
            print(json.dumps({"status": "failed", "error": f"the emulator cannot be loaded ({problem})"}))
            return 1
        print(json.dumps({"status": "ok", "declaration": declaration(emulator)}, sort_keys=True))
        return 0
    if args.serve:
        if args.request or args.response:
            parser.error("--serve takes no --request or --response")
        for line in sys.stdin:
            if not line.strip():
                continue
            try:
                request = json.loads(line)
            except ValueError as exc:
                response = failed_response(None, "invalid-request", f"not JSON: {exc}")
            else:
                response = answer(request, args.allow_outside, emulator, problem)
            sys.stdout.write(json.dumps(response, sort_keys=True) + "\n")
            sys.stdout.flush()
        return 0
    if not (args.request and args.response):
        parser.error("give --request and --response, or --serve")
    try:
        request = json.loads(args.request.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        response, code = failed_response(None, "invalid-request", f"cannot read the request: {exc}"), 2
    else:
        response = answer(request, args.allow_outside, emulator, problem)
        code = exit_code(response["status"])
    try:
        write_json_atomic(args.response, response)
    except OSError as exc:
        print(json.dumps({"status": "rejected", "error": f"cannot write the response: {exc}"}))
        return 2
    print(json.dumps({"status": response["status"], "response": str(args.response)}))
    return code


if __name__ == "__main__":
    sys.exit(main())
