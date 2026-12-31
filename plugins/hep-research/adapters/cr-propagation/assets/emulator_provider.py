#!/usr/bin/env python3
"""cr-provider/1 entrypoint of the emulator: B/C from the hep-ml Gaussian-process emulator of USINE, inside its domain.

It reads only an ml-artifact (task surrogate, written by hep-ml's write_ml_artifact.py) and the model file the
artifact lists as its checkpoint (format gp-pca-emulator/1, written by hep-ml's train_emulator.py) and imports no
skill: the Gaussian-process prediction and the stored DomainModel are evaluated here from the model's numbers (the
adapter tests check both against hep-ml's own classes; the domain check here has no allowance for rounding, see
Emulator.domain_status). Default artifact: the committed E2 emulator
tests/adapters/fixtures/cr_propagation/e2/emulator.ml-artifact.json; HEP_EMULATOR_ML_ARTIFACT names another one (then
the provider version is the declared version + '+model.' + the first 12 hex digits of the model's sha256, so a
registry entry or cache made for the committed model never answers for it).

Per-model declaration: a model whose outputs list "observables" (each {id, axis, unit, edges, start, observable}:
a slice of the output vector, its bins and the observable block of the training runs' predictions) declares its own
observables, axes, axis ranges and domain (its feature boxes); the provider version then always carries
'+model.<hash>'. A model without that list (the committed E2 model) is answered exactly as before: B/C on rigidity
with the adapter.json declaration. --declaration prints the effective declaration, for a registry entry.

Checks at start (any failure fails every request with provider-error, R4): the model file's sha256 equals the
artifact's model_hash; the artifact is a surrogate whose extrapolation_policy action is reject; the model's feature
boxes equal the declared domain (the model's own box for a per-model declaration); the model reproduces its stored
self-check predictions: ln mean and ln sigma each within max(1e-9, 1e-4 x the stored ln sigma) at every check point
and output (platform rounding far below the emulator's own uncertainty is harmless; a misread model is not). A kernel matrix that does not factorize as stored (near-singular: it can factorize on one
platform and not on another) is factorized with a jitter of 1e-14, else 1e-13, times its mean diagonal.
Request: transport null or equal to the training transport (the model's context; else the request is refused with
out-of-domain: the emulator knows no other transport), compared after normalise_transport, which drops an injection
item's spectrum_variable equal to the USINE translator's default (DEFAULT_SPECTRUM_VARIABLE, the same rendered USINE
inputs; cr-propagation L2); another spectrum_variable stays and is refused; observable B/C on axis rigidity with bins that are a contiguous
run of the training bins (edges equal within relative 1e-9; else unsupported-observable); want lis only (not
decomposable). Point: inside the declared box (protocol) and 'inside' by the DomainModel (unit-cube coordinates);
'sparse' or 'outside' is refused with out-of-domain and the DomainModel's reasons, or with
--allow-outside-validated-range evaluated and labelled outside-validated-range (r3 5.2, E2).
Values: exp of the emulated ln(B/C) per bin (the training values were USINE's ratios of bin integrals, r3 P2).
Uncertainties (P10): the emulator error as kind numerical, one fully correlated component per principal component
(scale x latent GP sigma x basis, times the value) and one uncorrelated component for the dropped components; their
quadrature sum is the emulator's variance per bin and their sum of outer products its covariance between bins.
Labels: the training data's labels from the model (synthetic, unvalidated). numerical_tolerance: the largest relative
hold-out error recorded in the artifact's regression_validation (max_relative_error), else null. Deterministic.

Usage:
  python3 emulator_provider.py --request REQUEST.json --response RESPONSE.json [--allow-outside-validated-range]
  python3 emulator_provider.py --serve [--allow-outside-validated-range]
  python3 emulator_provider.py --declaration
Exit codes: 0 ok, 1 refused or every point failed, 3 some points failed, or NumPy/SciPy missing (status
missing-dependency on stdout, a failed response with provider-error written), 2 unreadable request or unwritable
response.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ADAPTER = HERE.parent
PLUGIN_ROOT = ADAPTER.parents[1]
sys.dont_write_bytecode = True
if str(PLUGIN_ROOT) not in sys.path:
    sys.path.insert(0, str(PLUGIN_ROOT))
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

PROVIDER_ID = "emulator"
ARTIFACT_ENV = "HEP_EMULATOR_ML_ARTIFACT"
DEFAULT_ARTIFACT = PLUGIN_ROOT / "tests" / "adapters" / "fixtures" / "cr_propagation" / "e2" / "emulator.ml-artifact.json"
MODEL_FORMAT = "gp-pca-emulator/1"
EDGE_RTOL = 1e-9
# Self-check: ln mean and ln sigma each within max(SELF_CHECK_ATOL, SELF_CHECK_SIGMA_FRACTION x stored ln sigma).
# libm/BLAS differ across platforms; simulated 1-2 ulp kernel drift moves the E2 model by at most 9e-7 x sigma
# (VALIDATION CRPROP-CIFIX), so 1e-4 x sigma leaves a margin of about 100 and stays far below the emulator's error.
SELF_CHECK_ATOL = 1e-9
SELF_CHECK_SIGMA_FRACTION = 1e-4
# Cholesky jitter (times the mean diagonal), tried in turn only when the kernel matrix as stored does not factorize:
# a near-singular matrix can factorize on one platform and fail by one rounding on another.
CHOLESKY_JITTER = (1e-14, 1e-13)
SQRT5 = math.sqrt(5.0)


class ModelError(RuntimeError):
    """The artifact or model cannot be used (every request fails with provider-error)."""


class DomainRefusal(Exception):
    """A point the DomainModel puts outside the training domain (refused with out-of-domain)."""


# ---------------------------------------------------------------------------------------------- model
def _cholesky(k):
    """The lower Cholesky factor of k; if k does not factorize as stored, of k plus the smallest CHOLESKY_JITTER
    step (times its mean diagonal) that does. Only the emulator sigma uses the factor."""
    import numpy as np

    try:
        return np.linalg.cholesky(k)
    except np.linalg.LinAlgError as exc:
        first = exc
    scale = float(np.mean(np.diag(k)))
    for step in CHOLESKY_JITTER:
        try:
            return np.linalg.cholesky(k + step * scale * np.eye(len(k)))
        except np.linalg.LinAlgError:
            continue
    raise ModelError(f"the model's kernel matrix cannot be factorized, even with a jitter of {CHOLESKY_JITTER[-1]} "
                     f"times its mean diagonal: {first}")


def _self_check_problem(mean, sigma, ref_mean, ref_sigma) -> str | None:
    """None if ln mean and ln sigma are each within max(SELF_CHECK_ATOL, SELF_CHECK_SIGMA_FRACTION x ref_sigma) of
    the stored self-check; else the worst deviations (absolute, over ref_sigma, over |ref|) and where they occur."""
    import numpy as np

    bound = np.maximum(SELF_CHECK_ATOL, SELF_CHECK_SIGMA_FRACTION * ref_sigma)
    parts, failed = [], False
    for name, got, ref in (("ln mean", mean, ref_mean), ("ln sigma", sigma, ref_sigma)):
        dev = np.abs(got - ref)
        failed = failed or bool((~(dev <= bound)).any())
        excess = np.where(np.isnan(dev), np.inf, dev - bound)    # the worst point: furthest beyond its bound
        worst = np.unravel_index(int(np.argmax(excess)), dev.shape)
        i, j = (int(v) for v in worst)
        with np.errstate(divide="ignore", invalid="ignore"):
            over_sigma, relative = (dev / ref_sigma).max(), (dev / np.abs(ref)).max()
        parts.append(f"{name}: worst at check point {i} output {j}, deviation {dev.max():.3e} absolute, "
                     f"{over_sigma:.3e} x sigma, {relative:.3e} relative; at the worst point {dev[i, j]:.3e} "
                     f"against the bound {bound[i, j]:.3e}")
    return "; ".join(parts) if failed else None


def _matern52(xa, xb, lengths, signal):
    import numpy as np

    diff = (xa[:, None, :] - xb[None, :, :]) / lengths
    r = np.sqrt(np.maximum((diff ** 2).sum(axis=2), 0.0))
    return signal * (1.0 + SQRT5 * r + 5.0 / 3.0 * r ** 2) * np.exp(-SQRT5 * r)


class Emulator:
    """The Gaussian-process emulator and its domain, from an ml-artifact and its model file."""

    def __init__(self, artifact_path: Path):
        import numpy as np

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
        checkpoints = [o.get("ref") for o in self.artifact.get("outputs") or [] if o.get("kind") == "checkpoint"]
        if len(checkpoints) != 1:
            raise ModelError("the artifact must list exactly one checkpoint (the model file)")
        model_path = self.artifact_path.parent / checkpoints[0]
        try:
            raw = model_path.read_bytes()
        except OSError as exc:
            raise ModelError(f"cannot read the model file {checkpoints[0]}: {exc}") from None
        self.model_sha256 = hashlib.sha256(raw).hexdigest()
        if ext.get("model_hash") != "sha256:" + self.model_sha256:
            raise ModelError(f"the model file's sha256 {self.model_sha256[:12]}... is not the artifact's model_hash")
        model = json.loads(raw)
        if model.get("format") != MODEL_FORMAT:
            raise ModelError(f"the model is not {MODEL_FORMAT}")
        self.model, self.ext = model, ext
        self.features = model["features"]
        self.x = np.asarray(model["training_unit"], float)
        self.mean = np.asarray(model["output_mean"], float)
        self.basis = np.asarray(model["basis"], float)
        self.residual_var = np.asarray(model["residual_variance"], float)
        self.components = []
        for comp in model["components"]:
            lengths, signal, nugget = np.asarray(comp["lengths"], float), float(comp["signal"]), float(comp["nugget"])
            chol = _cholesky(_matern52(self.x, self.x, lengths, signal) + nugget * np.eye(len(self.x)))
            self.components.append((lengths, signal, float(comp["scale"]), np.asarray(comp["alpha"], float), chol))
        self.domain = model.get("domain_model")
        if self.domain is None:
            raise ModelError("the model has no DomainModel (trained on too few points)")
        self._tree = None
        check = model.get("self_check") or {}
        mean, sigma, _ = self.predict_unit(np.asarray(check.get("unit"), float))
        problem = _self_check_problem(mean, sigma, np.asarray(check["transformed_mean"], float),
                                      np.asarray(check["transformed_sigma"], float))
        if problem:
            raise ModelError(f"the model does not reproduce its self-check predictions ({problem})")
        context = model.get("context") or {}
        self.transport = context.get("transport")
        declared = model["outputs"].get("observables")
        self.per_model = isinstance(declared, list)
        if self.per_model:
            self.observables = [dict(o, edges=[float(e) for e in o["edges"]], start=int(o["start"]))
                                for o in declared]
            if sum(len(o["edges"]) - 1 for o in self.observables) != int(model["outputs"]["count"]):
                raise ModelError("the observables' bins do not add up to the model's output count")
        else:   # the E2 format: one B/C vector on rigidity
            self.edges = [float(e) for e in model["outputs"]["edges"]]
            self.observables = [{"id": "B/C", "axis": "rigidity", "unit": "GV", "edges": self.edges, "start": 0}]

    def unit(self, point: dict):
        import numpy as np

        row = []
        for feat in self.features:
            value, lo, hi = float(point[feat["name"]]), feat["min"], feat["max"]
            if feat["scale"] == "log":
                row.append((math.log(value) - math.log(lo)) / (math.log(hi) - math.log(lo)) if value > 0 else -math.inf)
            else:
                row.append((value - lo) / (hi - lo))
        return np.asarray(row, float)

    def predict_unit(self, u):
        """(ln mean, ln sigma, per-component ln sigma vectors) for unit-cube rows u."""
        import numpy as np
        from scipy.linalg import solve_triangular

        u = np.atleast_2d(u)
        mean = np.repeat(self.mean[None, :], len(u), axis=0)
        var = np.repeat(self.residual_var[None, :], len(u), axis=0)
        parts = []
        for c, (lengths, signal, scale, alpha, chol) in enumerate(self.components):
            ks = _matern52(u, self.x, lengths, signal)
            v = solve_triangular(chol, ks.T, lower=True)
            latent = np.maximum(signal - (v ** 2).sum(axis=0), 0.0)
            mean += np.outer(scale * (ks @ alpha), self.basis[:, c])
            var += np.outer(scale ** 2 * latent, self.basis[:, c] ** 2)
            parts.append(np.outer(scale * np.sqrt(latent), self.basis[:, c]))
        return mean, np.sqrt(var), parts

    def domain_status(self, u) -> tuple[str, list[str]]:
        """The DomainModel's status of one unit-cube row, with the distances and thresholds of
        check_surrogate_domain.DomainModel but without its allowance for rounding. So this check is stricter: a point whose
        distance lies on a threshold, as on a regular grid of training points, can be refused here and be inside there."""
        import numpy as np
        from scipy.spatial import cKDTree

        dm = self.domain
        if not np.all(np.isfinite(u)):
            return "outside", ["non-finite"]
        white = dm["whitener"]
        cont = [int(j) for j in dm["continuous"]]
        xc = u[cont]
        mean = np.asarray(white["mean"], float)
        constant = np.asarray(white["constant"], bool)
        tol = np.asarray(white["constant_tol"], float)
        mismatch = bool((np.abs(xc[constant] - mean[constant]) > tol[constant]).any())
        active = ~constant
        thresholds = dm["thresholds"]
        reasons = []
        maha = knn = resid = 0.0
        if active.any():
            dim, dropped = int(white["dim"]), int(white["dropped"])
            basis = np.asarray(white["basis"], float).reshape(int(active.sum()), dim)
            xa = xc[active] - mean[active]
            z = xa @ basis
            maha = float(np.linalg.norm(z))
            if dropped:
                null = np.asarray(white["null"], float).reshape(int(active.sum()), dropped)
                resid = float(np.linalg.norm(xa @ null))
            if dim:
                if self._tree is None:
                    self._tree = cKDTree(np.asarray(dm["z_fit"], float).reshape(int(dm["n_fit"]), dim))
                dist, _ = self._tree.query(z[None, :], k=[int(dm["k"])])
                knn = float(dist[0, 0])
        out = maha > thresholds["mahalanobis"]
        if thresholds["residual"] is not None:
            out = out or resid > thresholds["residual"]
        sparse = (not out) and knn > thresholds["knn"]
        if maha > thresholds["mahalanobis"]:
            reasons.append("Mahalanobis distance above threshold (far from the training cloud)")
        if thresholds["residual"] is not None and resid > thresholds["residual"]:
            reasons.append("off a near-zero-variance direction of the training data (a constraint it obeys)")
        if mismatch:
            reasons.append("a feature constant in training has another value")
        if sparse and not mismatch:
            reasons.append("k-NN distance above threshold (in a hole or thin region of the training data)")
        if out or mismatch:
            return "outside", reasons
        return ("sparse" if sparse else "inside"), reasons


# ---------------------------------------------------------------------------------------------- provider
def artifact_path() -> Path:
    return Path(os.environ[ARTIFACT_ENV]) if os.environ.get(ARTIFACT_ENV) else DEFAULT_ARTIFACT


def declaration(emulator: Emulator | None = None) -> dict:
    adapter = json.loads((ADAPTER / "adapter.json").read_text(encoding="utf-8"))
    decls = adapter["provider"] if isinstance(adapter["provider"], list) else [adapter["provider"]]
    decl = dict(next(d for d in decls if d["id"] == PROVIDER_ID))
    decl.setdefault("version", adapter["version"])
    if emulator is not None and (os.environ.get(ARTIFACT_ENV) or emulator.per_model):
        decl["version"] = f"{decl['version']}+model.{emulator.model_sha256[:12]}"
    if emulator is not None and emulator.per_model:
        obs = emulator.observables
        decl["domain"] = {f["name"]: {"min": f["min"], "max": f["max"]} for f in emulator.features}
        decl["observables"] = sorted({o["id"] for o in obs})
        decl["axes"] = sorted({o["axis"] for o in obs})
        decl["axis_ranges"] = {a: {"min": min(o["edges"][0] for o in obs if o["axis"] == a),
                                   "max": max(o["edges"][-1] for o in obs if o["axis"] == a)} for a in decl["axes"]}
        decl["output_units"] = {"ratio": "1", "energy": ", ".join(sorted({f"{o['unit']} (axis {o['axis']})"
                                                                          for o in obs}))}
        decl["description"] = (f"Gaussian-process emulator {emulator.artifact.get('artifact_id')} (per-model "
                               f"declaration): {', '.join(o['id'] + ' on ' + o['axis'] for o in obs)}")
    return decl


def _observable_slot(emulator: Emulator, obs: dict):
    """The model's observable entry for a requested (id, axis), or None."""
    return next((o for o in emulator.observables if o["id"] == obs.get("id") and o["axis"] == obs.get("axis")), None)


def _bin_slice(edges: list[float], wanted: list[float]) -> slice | None:
    """The slice of training bins whose edges equal `wanted` (relative 1e-9), or None."""
    for start, edge in enumerate(edges):
        if abs(edge - wanted[0]) <= EDGE_RTOL * abs(edge):
            stop = start + len(wanted) - 1
            if stop < len(edges) and all(abs(edges[start + i] - w) <= EDGE_RTOL * abs(w) for i, w in enumerate(wanted)):
                return slice(start, stop)
            return None
    return None


# usine_translate.DEFAULT_SPECTRUM_VARIABLE, inlined to keep this provider's imports minimal (a test pins the two equal):
# an injection item without spectrum_variable is translated per E_k/n, so stating that value changes no USINE input
DEFAULT_SPECTRUM_VARIABLE = "kinetic_energy_per_nucleon"


def normalise_transport(transport):
    """The transport block with every sources.injection[i].spectrum_variable equal to DEFAULT_SPECTRUM_VARIABLE removed
    (the implicit and explicit forms render identical USINE inputs); anything else, and a non-object, is unchanged.
    Used only to compare a request's block with the training block; cache keys hash the block as sent."""
    if not isinstance(transport, dict):
        return transport
    src = transport.get("sources")
    inj = src.get("injection") if isinstance(src, dict) else None
    if not isinstance(inj, list):
        return transport
    items = [{k: v for k, v in item.items() if not (k == "spectrum_variable" and v == DEFAULT_SPECTRUM_VARIABLE)}
             if isinstance(item, dict) else item for item in inj]
    return dict(transport, sources=dict(src, injection=items))


def request_problem(request, emulator: Emulator):
    """(reason, detail) for a request this emulator cannot answer beyond the generic protocol checks, else None."""
    if not isinstance(request, dict) or not isinstance(request.get("observables"), list):
        return None  # malformed: the generic checks of respond() report it
    transport = request.get("transport")
    if transport is not None and (canonical_sha256(normalise_transport(transport))
                                  != canonical_sha256(normalise_transport(emulator.transport))):
        return ("out-of-domain", "the emulator was trained for one transport block (sha256 "
                f"{canonical_sha256(emulator.transport)[:12]}...); a request naming another cannot be emulated")
    for obs in request["observables"]:
        slot = _observable_slot(emulator, obs) if isinstance(obs, dict) else None
        if slot is None:
            continue  # undeclared observables and axes are refused by respond()
        bins = obs.get("bins")
        try:
            wanted = [float(bins[0][0])] + [float(b[1]) for b in bins]
        except (TypeError, IndexError, ValueError):
            return None
        edges = slot["edges"]
        if _bin_slice(edges, wanted) is None:
            return ("unsupported-observable", f"{slot['id']} bins must be a contiguous run of the training bins "
                    f"(edges {edges[0]:g} ... {edges[-1]:g} {slot['unit']}, {len(edges) - 1} bins)")
    return None


def _declared_observable(emulator: Emulator, slot: dict, edges: list[float]) -> dict:
    """A per-model observable block: the training runs' block with this request's bins and validity range (process,
    species and conventions unchanged: the emulated quantity is the training runs' quantity)."""
    import copy

    block = copy.deepcopy(slot.get("observable") or {})
    variables = block.get("variables") or [{"name": slot["axis"], "unit": slot["unit"]}]
    block["variables"] = [dict(variables[0], edges=edges)]
    if isinstance(block.get("validity_range"), dict):
        block["validity_range"] = dict(block["validity_range"], min=edges[0], max=edges[-1])
    return block   # the same quantity as the training runs'; the emulator is named in parameter_point


def prediction(emulator: Emulator, obs: dict, point: dict, values, comps, residual, status: str) -> dict:
    edges = [float(obs["bins"][0][0])] + [float(b[1]) for b in obs["bins"]]
    ctx = emulator.model.get("context") or {}
    uncertainties = [{"name": f"emulator-pc{c + 1}", "kind": "numerical", "correlation": "fully-correlated",
                      "gaussian": True, "values": [float(v) for v in part]} for c, part in enumerate(comps)]
    uncertainties.append({"name": "emulator-dropped-components", "kind": "numerical", "correlation": "uncorrelated",
                          "gaussian": True, "values": [float(v) for v in residual]})
    if emulator.per_model:
        return {"observable": _declared_observable(emulator, _observable_slot(emulator, obs), edges),
                "derivation_status": "numerical-evidence",
                "parameter_point": {**{k: float(v) for k, v in point.items()},
                                    "emulator_model": "sha256:" + emulator.model_sha256,
                                    "ml_artifact": emulator.artifact.get("artifact_id"), "domain_status": status,
                                    "training_provider": f"{ctx.get('provider')} {ctx.get('provider_version')}"},
                "representation": "numerical",
                "values": {"edges": edges, "values": [float(v) for v in values], "unit": "1"},
                "uncertainties": uncertainties,
                "allowed_transformations": ["solar modulation per isotope is not possible: the emulator gives element "
                                            "ratios only", "sub-range of the training bins"]}
    return {
        "observable": {
            "quantity": "ratio",
            "process": "unmodulated local interstellar B/C emulated from USINE V3.5 runs (Gaussian-process emulator "
                       f"{emulator.artifact.get('artifact_id')}): ratio of bin integrals of 10B+11B over 12C as "
                       "in the training runs",
            "species": [{"name": "boron"}, {"name": "carbon"}],
            "variables": [{"name": "rigidity", "unit": "GV", "edges": edges}],
            "phase_space": {"definition": "local interstellar flux at the observer of the training runs, before solar "
                                          "modulation", "fiducial": False},
            "level": "crsr:local-interstellar",
            "normalization": {"kind": "exposure", "value": "not-applicable",
                              "convention": "ratio of two bin-integrated fluxes; the normalization cancels"},
            "bin_semantics": "bin-averaged",
            "unit": "1",
            "conventions": {"energy_variable": "rigidity in GV: the ratio of the bin-integrated fluxes of the training "
                                               "runs (r3 P2), isotopes summed at equal rigidity (P3)",
                            "frame": "Galactic rest frame (interstellar gas at rest)"},
            "validity_range": {"variable": "rigidity", "min": edges[0], "max": edges[-1], "unit": "GV"},
        },
        "derivation_status": "numerical-evidence",
        "parameter_point": {**{k: float(v) for k, v in point.items()},
                            "emulator_model": "sha256:" + emulator.model_sha256,
                            "ml_artifact": emulator.artifact.get("artifact_id"), "domain_status": status,
                            "training_provider": f"{ctx.get('provider')} {ctx.get('provider_version')}"},
        "representation": "numerical",
        "values": {"edges": edges, "values": [float(v) for v in values], "unit": "1"},
        "uncertainties": uncertainties,
        "allowed_transformations": ["solar modulation per isotope is not possible: the emulator gives element ratios "
                                    "only", "sub-range of the training bins"],
    }


def emulator_respond(request, decl: dict, emulator: Emulator, allow_outside: bool) -> dict:
    """respond() of core/provider with the emulator's request checks first and the DomainModel per point."""
    problem = request_problem(request, emulator)
    if problem:
        return failed_response(request, *problem)
    refused: dict[int, str] = {}

    def evaluate_point(req, point, context):
        u = emulator.unit(point)
        status, reasons = emulator.domain_status(u)
        outside = context["outside"]
        if status != "inside":
            if not allow_outside:
                refused[id(point)] = f"DomainModel status {status}: {'; '.join(reasons)}"
                raise DomainRefusal(refused[id(point)])
            outside = True
        mean, _, parts = emulator.predict_unit(u)
        values = [math.exp(v) for v in mean[0]]
        preds = []
        for obs in req["observables"]:
            wanted = [float(obs["bins"][0][0])] + [float(b[1]) for b in obs["bins"]]
            slot = _observable_slot(emulator, obs)
            local = _bin_slice(slot["edges"], wanted)
            sl = slice(slot["start"] + local.start, slot["start"] + local.stop)
            vals = values[sl]
            comps = [[p[0][i] * values[i] for i in range(sl.start, sl.stop)] for p in parts]
            residual = [math.sqrt(emulator.residual_var[i]) * values[i] for i in range(sl.start, sl.stop)]
            preds.append(prediction(emulator, obs, point, vals, comps, residual, status))
        labels = list((emulator.model.get("training") or {}).get("status") or [])
        if outside:
            labels.append(OUTSIDE_LABEL)
        tol = (emulator.ext.get("regression_validation") or {}).get("max_relative_error")
        return {"predictions": preds, "labels": labels, "computational_run_ref": None,
                "numerical_tolerance": float(tol) if isinstance(tol, (int, float)) else None}

    response = respond(request, decl, evaluate_point, allow_outside)
    if refused and response.get("results"):
        for k in range(len(response["results"])):
            point = request["points"][k]
            if id(point) in refused:
                response["results"][k] = failed_result(k, point, "out-of-domain", refused[id(point)])
        response["status"] = response_status(response["results"])
    return response


def load_emulator():
    """(emulator, None) or (None, reason) for the configured artifact."""
    try:
        return Emulator(artifact_path()), None
    except (ModelError, KeyError, TypeError, ValueError) as exc:
        return None, f"{type(exc).__name__}: {exc}"


def answer(request, allow_outside: bool, emulator, problem) -> dict:
    if emulator is None:
        return failed_response(request, "provider-error", f"the emulator cannot be loaded ({problem})")
    decl = declaration(emulator)
    box = {f["name"]: {"min": f["min"], "max": f["max"]} for f in emulator.features}
    if box != decl["domain"]:
        return failed_response(request, "provider-error", "the model's feature boxes differ from the declared domain")
    return emulator_respond(request, decl, emulator, allow_outside)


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
    try:
        import numpy  # noqa: F401
        import scipy.linalg  # noqa: F401
        import scipy.spatial  # noqa: F401
    except ImportError as exc:  # the hep-computing script contract: exit 3, status missing-dependency
        missing = f"NumPy and SciPy are needed: {exc}"
        if args.response and not args.serve:
            try:
                write_json_atomic(args.response, failed_response(None, "provider-error", missing))
            except OSError:
                pass
        print(json.dumps({"status": "missing-dependency", "error": missing}))
        return 3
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
