#!/usr/bin/env python3
"""Survival probability of nuclei crossing detector material, and first-order fragmentation feed-down (D4).

Purpose: the two nuclear-interaction corrections of a nuclei measurement in a detector (see
<plugin root>/skills/hep-detector/references/nuclear-interactions-in-detector-material.md): a species loses the
fraction 1 - P that interacts in the material above the measuring layers, and a heavier species that fragments there
can be reconstructed as a lighter one (feed-down).

Method:
- interaction length per layer: 1/lambda = sum_i w_i N_A sigma_i / A_i (mass fractions w_i, target mass numbers A_i
  in g/mol, inelastic cross sections sigma_i per nucleus; N_A from core/constants, CODATA 2022), so a pure layer has
  lambda = A / (N_A sigma);
- survival over the layers: P = exp(-sum_k x_k / lambda_k) (grammage x_k in g/cm2); the flux correction is 1/P;
- cross-section scale: with every sigma of a species scaled by (1 + s), dP/ds = P ln P at s = 0; --scale-nuisance S
  reports P at s = -S and +S;
- first-order feed-down into a lighter species: N_feed = N_heavy (1 - P_heavy) f(heavy -> light), with the
  fragmentation fraction f from the table and N_heavy the number arriving above the material (no re-interaction of
  the fragment, no second-step fragmentation); dN_feed/ds_heavy = -N_heavy f P_heavy ln P_heavy. The tool has no
  charges: it checks only that the two species differ, not that the first is heavier.
- cross sections that depend on energy, momentum or rigidity: tables, interpolated as declared and never extrapolated;
  every quantity is then given at each point of --points. The cross sections are taken as constant along the stack: with
  an appreciable energy loss in the material this fails, and simulation is needed. A point is not a bin average: for a
  wide bin or a steep cross section average P over the bin with a declared spectrum. One scale s moves all points of a
  species together, so its variation is fully correlated between them; an uncertainty that depends on energy needs its
  own shape. Feed-down is computed only in kinetic energy or momentum per nucleon, which a fragment keeps in the
  straight-ahead approximation; heavy and light species are then at the same point.
Assumptions: straight-through crossing (the grammage is along the track), first-order feed-down; without --points one
energy point (the cross sections are those at the energy of interest). There are no built-in cross sections; the table must name
its source, or the output is labelled unvalidated whatever --status says. Every cross section is read under the key
"inelastic", whatever its kind: for a charge-tagged selection put the charge-changing cross sections there and name
the kind in "source" (the output does not record the kind otherwise).

Input (JSON):
  --layers   {"layers": [{"name", "grammage_g_cm2", "composition": [{"target", "A", "mass_fraction"}]}]}
  --species  {"species": [{"name", "arriving"?}]}   (arriving: count above the material, for feed-down)
  --xs       {"source": TEXT, "unit": "mb"|"b"|"cm2", "inelastic": {SPECIES: {TARGET: sigma}},
              "fragmentation_fraction"?: {HEAVY: {LIGHT: f}}}
             A sigma may be a table {"x": [...], "sigma": [...], "axis"?}, x increasing, mixed with numbers as needed.
             Tables need "axis": {"variable": "kinetic_energy"|"momentum"|"rigidity", "unit": "MeV"|"GeV"|"TeV",
             "MeV/c"|"GeV/c"|"TeV/c" or "MV"|"GV"|"TV", "basis": "total"|"per_nucleon"} for the file or for each table,
             the same for all species in the call, and "interpolation": "linear"|"log-log" for the file.
  --points   {"axis": {...as above, the same}, "x": [...], "arriving"?: {SPECIES: [count above the material per point]}}
             needed with tables; nothing is converted between variables or units
Output JSON: status (ok, rejected), status_label, inputs, defaults_used, warnings, species (per layer lambda,
survival_probability, correction_factor, dP_dscale, scale_variation), feeddown (from, to, fraction, events,
dN_dscale), points (only with --points: axis, interpolation, x, and for all species the same quantities as lists over x;
species and feeddown then hold only what does not depend on a table), and recipe_steps: the corrections as recipe steps with the correction keys of
measurement:correction-keys-v1 (effects survival and fragmentation_feeddown of contracts/vocab/effects.json).
Exit codes: 0 ok; 2 bad input (missing file, species or cross section; mass fractions that do not sum to 1;
non-finite or negative numbers; a fragmentation fraction from a species into itself; a point outside a table, tables
without axis, interpolation or --points, different axes, feed-down with tables in another variable). Standard library only.
Usage: survival_feeddown.py compute --layers L.json --species S.json --xs XS.json [--points P.json]
       [--scale-nuisance S]
       [--stage top-of-instrument] [--status LABEL]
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
import bisect
import hashlib
import json
import math
import sys
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
sys.dont_write_bytecode = True  # importing core leaves no __pycache__ (F-10)
sys.path.insert(0, str(PLUGIN))
from core import constants  # noqa: E402
from core.status import add_status_argument, exit_code  # noqa: E402

LABEL = "[General method]"
UNITS = {"mb": "mb", "b": "b", "cm2": "cm2"}
FRACTION_TOL = 1e-9
MAX_DEPTH = 700  # sum x/lambda above which exp(-depth) underflows
AXIS_UNITS = {"kinetic_energy": ("MeV", "GeV", "TeV"), "momentum": ("MeV/c", "GeV/c", "TeV/c"), "rigidity": ("MV", "GV", "TV")}
BASES = ("total", "per_nucleon")
INTERPOLATIONS = ("linear", "log-log")


class InputError(ValueError):
    pass


class JsonArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        print(json.dumps({"status": "rejected", "error": message}, indent=1))
        self.print_usage(sys.stderr)
        self.exit(2, f"{self.prog}: error: {message}\n")


def _num(x, where: str, positive: bool = False) -> float:
    if isinstance(x, bool) or not isinstance(x, (int, float)) or (isinstance(x, int) and abs(x) > sys.float_info.max) or not math.isfinite(x):
        raise InputError(f"{where}: {x!r} is not a finite number")
    if x < 0 or (positive and x == 0):
        raise InputError(f"{where}: must be {'> 0' if positive else '>= 0'}")
    return float(x)


def _load(path: Path, key: str) -> tuple[dict, str]:
    try:
        raw = Path(path).read_bytes()
        doc = json.loads(raw)
    except (OSError, ValueError) as exc:
        raise InputError(f"cannot read {path}: {exc}") from None
    if not isinstance(doc, dict) or key not in doc:
        raise InputError(f"{path}: expected a JSON object with '{key}'")
    return doc, hashlib.sha256(raw).hexdigest()


def inverse_lengths(layers: list, sigma_cm2: dict, species: str) -> list[float]:
    """1/lambda (cm2/g) per layer for one species."""
    na = constants.constant("avogadro_constant").value
    out = []
    for k, layer in enumerate(layers):
        where = f"layers[{k}]"
        comp = layer.get("composition")
        if not isinstance(comp, list) or not comp:
            raise InputError(f"{where}: composition must be a non-empty list")
        total = sum(_num(c.get("mass_fraction"), f"{where}.mass_fraction") for c in comp)
        if abs(total - 1.0) > FRACTION_TOL:
            raise InputError(f"{where}: mass fractions sum to {total}, not 1")
        inv = 0.0
        for c in comp:
            target = c.get("target")
            if not isinstance(target, str) or target not in sigma_cm2:
                raise InputError(f"no inelastic cross section for {species} on {target!r}")
            inv += c["mass_fraction"] * na * sigma_cm2[target] / _num(c.get("A"), f"{where}.A", positive=True)
        out.append(inv)
    return out


def check_structure(layers, species) -> None:
    if not isinstance(species, list) or not all(isinstance(s, dict) and isinstance(s.get("name"), str) for s in species):
        raise InputError("species must be a list of objects with a name")
    if not isinstance(layers, list) or not all(isinstance(la, dict) and isinstance(la.get("composition"), list)
                                               and all(isinstance(c, dict) for c in la["composition"]) for la in layers):
        raise InputError("layers must be a list of objects with a composition")


def fragmentation(xs_doc: dict) -> dict:
    fractions = xs_doc.get("fragmentation_fraction") or {}
    if not isinstance(fractions, dict) or not all(isinstance(targets, dict) for targets in fractions.values()):
        raise InputError("xs.fragmentation_fraction must be an object {heavy: {light: fraction}}")
    return fractions


def read_axis(axis, where: str) -> dict:
    """variable, unit and basis of a table or of the evaluation points"""
    if not isinstance(axis, dict) or set(axis) != {"variable", "unit", "basis"}:
        raise InputError(f"{where}: an axis with variable, unit and basis is needed")
    if not isinstance(axis["variable"], str) or axis["variable"] not in AXIS_UNITS:
        raise InputError(f"{where}: variable must be one of {', '.join(AXIS_UNITS)}")
    if axis["unit"] not in AXIS_UNITS[axis["variable"]]:
        raise InputError(f"{where}: unit of {axis['variable']} must be one of {', '.join(AXIS_UNITS[axis['variable']])}")
    if axis["basis"] not in BASES or (axis["variable"] == "rigidity" and axis["basis"] != "total"):
        raise InputError(f"{where}: basis must be one of {', '.join(BASES)}, and total for rigidity")
    return axis


def _numbers(values, where: str) -> list[float]:
    if not isinstance(values, list) or not values:
        raise InputError(f"{where}: a non-empty list of numbers is needed")
    return [_num(v, f"{where}[{i}]") for i, v in enumerate(values)]


def read_table(table: dict, where: str, xs_doc: dict, axis: dict) -> tuple[list[float], list[float]]:
    """x and sigma of one table on the axis of the evaluation points"""
    extra = sorted(set(table) - {"x", "sigma", "axis", "note"})
    if extra or not {"x", "sigma"} <= set(table):
        raise InputError(f"{where}: a table has x, sigma and optionally axis and note" + (f", not {', '.join(extra)}" if extra else ""))
    own = read_axis(table.get("axis", xs_doc.get("axis")), where)
    if own != axis:
        raise InputError(f"{where}: the table is given in {own}, the points in {axis}; nothing is converted")
    if xs_doc.get("interpolation") not in INTERPOLATIONS:
        raise InputError(f"xs.interpolation must be one of {', '.join(INTERPOLATIONS)}")
    x, sigma = _numbers(table["x"], f"{where}.x"), _numbers(table["sigma"], f"{where}.sigma")
    if len(x) != len(sigma) or len(x) < 2:
        raise InputError(f"{where}: x and sigma need the same length, at least 2")
    if any(b <= a for a, b in zip(x, x[1:])):
        raise InputError(f"{where}: x must increase, without repeated values")
    if xs_doc["interpolation"] == "log-log" and (x[0] <= 0 or min(sigma) <= 0):
        raise InputError(f"{where}: log-log interpolation needs x > 0 and sigma > 0")
    return x, sigma


def interpolate(x: list[float], sigma: list[float], at: float, log: bool, where: str) -> float:
    if not x[0] <= at <= x[-1]:
        raise InputError(f"{where}: the point {at:g} is outside the table ({x[0]:g} to {x[-1]:g}); nothing is extrapolated")
    k = min(max(bisect.bisect_right(x, at) - 1, 0), len(x) - 2)
    if at in (x[k], x[k + 1]):
        return sigma[k] if at == x[k] else sigma[k + 1]
    if log:
        part = math.log(at / x[k]) / math.log(x[k + 1] / x[k])
        return sigma[k] * (sigma[k + 1] / sigma[k]) ** part
    return sigma[k] + (sigma[k + 1] - sigma[k]) * (at - x[k]) / (x[k + 1] - x[k])


def species_with_tables(species_doc: dict, xs_doc: dict) -> set[str]:
    inel = xs_doc.get("inelastic")
    names = [s.get("name") for s in species_doc["species"] if isinstance(s, dict)] if isinstance(species_doc["species"], list) else []
    return {n for n in names if isinstance(inel, dict) and isinstance(n, str) and isinstance(inel.get(n), dict)
            and any(isinstance(v, dict) for v in inel[n].values())}


def compute_points(layers_doc: dict, species_doc: dict, xs_doc: dict, points_doc: dict, scale: float | None) -> tuple[dict, list[str]]:
    """the quantities of compute at every point, for all species: one call of compute per point"""
    axis = read_axis(points_doc.get("axis"), "points.axis")
    at = _numbers(points_doc["x"], "points.x")
    extra = sorted(set(points_doc) - {"axis", "x", "arriving", "note"})
    if extra:
        raise InputError(f"points: unknown entries {', '.join(extra)}")
    inel, names = xs_doc["inelastic"], [s["name"] for s in species_doc["species"]]
    if not isinstance(inel, dict):
        raise InputError("xs.inelastic must be an object {species: {target: sigma}}")
    layers = layers_doc["layers"]
    log = xs_doc.get("interpolation") == "log-log"
    tables = {(n, t): read_table(v, f"xs.inelastic.{n}.{t}", xs_doc, axis)
              for n in names if isinstance(inel.get(n), dict) for t, v in inel[n].items() if isinstance(v, dict)}
    arriving = points_doc.get("arriving", {})
    if not isinstance(arriving, dict) or set(arriving) - set(names):
        raise InputError("points.arriving: an object {species: [count per point]} for species of --species is needed")
    counts = {n: _numbers(v, f"points.arriving.{n}") for n, v in arriving.items()}
    if any(len(v) != len(at) for v in counts.values()):
        raise InputError("points.arriving: one count per point is needed")
    used = {c.get("target") for layer in layers for c in layer["composition"] if isinstance(c.get("target"), str)}
    pairs = [(h, li) for h, targets in fragmentation(xs_doc).items() for li in targets if h in names and li in names]
    in_tables = {n for n, _ in tables}
    per_point = in_tables | {h for h, li in pairs if li in in_tables}
    for s in species_doc["species"]:
        if s.get("arriving") is not None and s["name"] in per_point:
            raise InputError(f"species {s['name']}: its feed-down is computed per point, so give 'arriving' per point, in --points")
    if pairs and axis["basis"] != "per_nucleon":  # never for rigidity
        raise InputError("feed-down per point needs kinetic energy or momentum per nucleon, which a fragment keeps in the straight-ahead "
                         f"approximation; the points are in {axis['variable']}, {axis['basis']}. Without feed-down leave out fragmentation_fraction")
    # a count given once, for a feed-down that is the same at every point: its events are in the top-level feeddown
    counted = tuple(f"feed-down {s['name']} -> " for s in species_doc["species"] if s.get("arriving") is not None)
    results, warnings = [], []
    for k, x in enumerate(at):
        sigma = {n: {t: (interpolate(*tables[n, t], x, log, f"xs.inelastic.{n}.{t}") if (n, t) in tables else v)
                     for t, v in inel[n].items() if (n, t) not in tables or t in used} if isinstance(inel.get(n), dict) else inel.get(n)
                 for n in names if n in inel}
        here = [{"name": n, **({"arriving": counts[n][k]} if n in counts else {})} for n in names]
        result, found = compute(layers_doc, {"species": here}, {**xs_doc, "inelastic": sigma}, scale)
        results.append(result)
        warnings += [w for w in found if w not in warnings and not w.startswith(counted)]

    def over_points(rows: list[dict], keys: tuple) -> dict:
        return {key: [row[key] for row in rows] for key in keys}
    species = []
    for rows in zip(*(r["species"] for r in results)):
        entry = {"species": rows[0]["species"], "from_table": any(n == rows[0]["species"] for n, _ in tables),
                 **over_points(rows, ("survival_probability", "correction_factor", "dP_dscale"))}
        if scale is not None:
            entry["scale_variation"] = {"s": scale, **over_points([r["scale_variation"] for r in rows], ("down", "up"))}
        species.append(entry)
    feed = [{**{key: rows[0][key] for key in ("from", "to", "fraction")}, **over_points(rows, ("probability_per_arriving", "events", "dN_dscale"))}
            for rows in zip(*(r["feeddown"] for r in results))]
    return {"axis": axis, "interpolation": xs_doc.get("interpolation") if tables else None, "x": at, "species": species, "feeddown": feed,
            "correlation": "one scale nuisance per species, fully correlated between the points"}, warnings


def compute(layers_doc: dict, species_doc: dict, xs_doc: dict, scale: float | None) -> tuple[dict, list[str]]:
    warnings = []
    unit = xs_doc.get("unit")
    if not isinstance(unit, str) or unit not in UNITS:
        raise InputError(f"xs.unit must be one of {sorted(UNITS)}")
    to_cm2 = constants.convert(1.0, unit, "cm2")
    layers = layers_doc["layers"]
    if not isinstance(layers, list) or not layers:
        raise InputError("layers must be a non-empty list")
    grammage = [_num(layer.get("grammage_g_cm2"), f"layers[{k}].grammage_g_cm2") for k, layer in enumerate(layers)]
    inel = xs_doc.get("inelastic")
    if not isinstance(inel, dict):
        raise InputError("xs.inelastic must be an object {species: {target: sigma}}")
    rows, prob = [], {}
    for s in species_doc["species"]:
        name = s.get("name") if isinstance(s, dict) else None
        if name not in inel:
            raise InputError(f"no inelastic cross sections for species {name!r}")
        if not isinstance(inel[name], dict):
            raise InputError(f"xs.inelastic.{name}: an object {{target: sigma}} is needed")
        sig = {t: _num(v, f"xs.inelastic.{name}.{t}") * to_cm2 for t, v in inel[name].items()}
        inv = inverse_lengths(layers, sig, name)
        tau = math.fsum(x * i for x, i in zip(grammage, inv))
        if not math.isfinite(tau) or tau > MAX_DEPTH:
            raise InputError(f"{name}: sum x/lambda = {tau} makes the survival probability underflow; check the units")
        if tau == 0:
            raise InputError(f"{name}: zero material or zero cross sections: nothing to correct")
        p = math.exp(-tau)
        prob[name] = p
        row = {"species": name, "layers": [{"name": layer.get("name"), "grammage_g_cm2": x,
                                             "interaction_length_g_cm2": (1.0 / i if i > 0 else None)}
                                            for layer, x, i in zip(layers, grammage, inv)],
               "survival_probability": p, "correction_factor": 1.0 / p, "dP_dscale": p * math.log(p)}
        if scale is not None:
            row["scale_variation"] = {"s": scale, "down": math.exp(-tau * (1 - scale)), "up": math.exp(-tau * (1 + scale))}
        rows.append(row)
    feed = []
    arriving = {s["name"]: s.get("arriving") for s in species_doc["species"]}
    for heavy, targets in fragmentation(xs_doc).items():
        for light, f in targets.items():
            f = _num(f, f"xs.fragmentation_fraction.{heavy}.{light}")
            if f > 1:
                raise InputError(f"fragmentation fraction {heavy} -> {light} is above 1")
            if heavy == light:
                raise InputError(f"fragmentation fraction {heavy} -> {light}: a species cannot feed down into itself")
            if heavy not in prob or light not in prob:
                warnings.append(f"fragmentation {heavy} -> {light} skipped: both species must be listed")
                continue
            n = arriving.get(heavy)
            if n is None:
                warnings.append(f"feed-down {heavy} -> {light}: no 'arriving' count for {heavy}; only the probability")
            p = prob[heavy]
            entry = {"from": heavy, "to": light, "fraction": f, "probability_per_arriving": (1 - p) * f,
                     "events": None if n is None else _num(n, f"species.{heavy}.arriving") * (1 - p) * f,
                     "dN_dscale": None if n is None else -n * f * p * math.log(p)}
            feed.append(entry)
    return {"species": rows, "feeddown": feed}, warnings


def recipe_steps(result: dict, digest: str, stage: str) -> list[dict]:
    steps = []
    for fd in result["feeddown"]:
        steps.append({"step_id": f"feeddown-{fd['from']}-to-{fd['to']}".lower(), "operator": "subtract_background",
                      "effect_keys": {"fragmentation_feeddown": {"target_scope": f"species:{fd['to']}",
                                                                 "calibration_digest": digest, "variation_id": "nominal",
                                                                 "stage": stage}}})
    for row in result["species"]:
        steps.append({"step_id": f"survival-{row['species']}".lower(), "operator": "divide_effective_exposure",
                      "effect_keys": {"survival": {"target_scope": f"species:{row['species']}",
                                                   "calibration_digest": digest, "variation_id": "nominal",
                                                   "stage": stage}}})
    return steps


def main(argv=None) -> int:
    ap = JsonArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="command", required=True)
    p = sub.add_parser("compute", help="survival probabilities and feed-down")
    p.add_argument("--layers", type=Path, required=True)
    p.add_argument("--species", type=Path, required=True)
    p.add_argument("--xs", type=Path, required=True)
    p.add_argument("--points", type=Path, help="JSON file: evaluation points for cross sections given as tables")
    p.add_argument("--scale-nuisance", type=float, dest="scale_nuisance")
    p.add_argument("--stage", default="top-of-instrument", help="correction-key stage (default top-of-instrument)")
    add_status_argument(p)
    args = ap.parse_args(argv)
    given = {t.split("=")[0] for t in (sys.argv[1:] if argv is None else argv) if t.startswith("--")}
    inputs = {k: (str(v) if isinstance(v, Path) else v) for k, v in vars(args).items() if k != "points" or v is not None}
    defaults = [k for k in ("stage", "status") if f"--{k}" not in given]
    try:
        layers, _ = _load(args.layers, "layers")
        species, _ = _load(args.species, "species")
        xs, digest = _load(args.xs, "inelastic")
        check_structure(layers["layers"], species["species"])
        scale = None if args.scale_nuisance is None else _num(args.scale_nuisance, "--scale-nuisance")
        if scale is not None and scale >= 1:
            raise InputError("--scale-nuisance must be below 1")
        tabulated, points = species_with_tables(species, xs), None
        if tabulated and args.points is None:
            raise InputError(f"the cross sections of {', '.join(sorted(tabulated))} are tables: give the evaluation points with --points")
        if args.points is None:
            result, warnings = compute(layers, species, xs, scale)
        else:
            points_doc, points_digest = _load(args.points, "x")
            points, warnings = compute_points(layers, species, xs, points_doc, scale)
            points["sha256"] = points_digest
            fixed = [s for s in species["species"] if s["name"] not in tabulated]
            result = compute(layers, {"species": fixed}, xs, scale)[0]
    except InputError as exc:
        print(json.dumps({"status": "rejected", "status_label": args.status, "inputs": inputs, "error": str(exc)},
                         indent=1))
        return exit_code("rejected")
    label = args.status
    source = xs.get("source")
    if not (isinstance(source, str) and source.strip()):
        warnings.append("the cross-section table names no source: output labelled unvalidated")
        label = "unvalidated"
    out = {"status": "ok", "status_label": label, "inputs": inputs, "defaults_used": defaults, "warnings": warnings,
           "label": LABEL, "xs_source": source, "xs_sha256": digest,
           "method": "P = exp(-sum x_k / lambda_k), 1/lambda = sum_i w_i N_A sigma_i / A_i; first-order feed-down "
                     "N_heavy (1 - P_heavy) f", **result,
           **({} if points is None else {"points": points}),
           "recipe_steps": recipe_steps(result if points is None else points, digest, args.stage),
           "effects": {"survival": "contracts/vocab/effects.json survival",
                       "fragmentation_feeddown": "contracts/vocab/effects.json fragmentation_feeddown"}}
    print(json.dumps(out, indent=1))
    return exit_code("ok")


if __name__ == "__main__":
    sys.exit(main())
