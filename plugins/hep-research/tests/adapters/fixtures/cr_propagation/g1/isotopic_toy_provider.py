"""SYNTHETIC cr-provider/1 isotopic toy (cr-flux-fits work package G1): power-law local interstellar spectra of 10B,
11B and 12C per E_k/n, J(E) = a E^-g with 12C: a = 1e4, g = 2.7; 10B: a = 300, g = 2.7 + delta; 11B: a = 700,
g = 2.7 + delta (arbitrary units; not physics). Observables: B/C, the ratio of the bin integrals of 10B + 11B and 12C
(on the axis rigidity each isotope over the E_k/n interval of the bin for its own Z and A), and C, the bin-averaged
carbon flux. Tables: 20 nodes per decade of E_k/n covering 0.8 times the lowest to 1.25 times the highest E_k/n the bins
need (plus phi when modulating), as the USINE provider's grid. With want isotopic-lis the result carries the unmodulated
tables (isotopic_lis).

Two declarations share this entrypoint; G1_TOY_DECLARATION selects one: "plain" (default; isotopic-toy-declaration.json,
no modulation block) or "modulating" (isotopic-toy-modulating-declaration.json, a test double of USINE: with
phi_2011_2016_gv in the point each isotope is modulated here, by the force-field function of the plugin's tool in
process at the table's nodes, and the predictions are top-of-atmosphere). G1_TOY_MODE "scaled-isotopes" multiplies the
isotopic_lis tables by 1.1 (they are then not the tables behind the prediction: a negative fixture).
Run as an entrypoint: python3 isotopic_toy_provider.py --request R --response S (or --serve).
"""
import json
import math
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLUGIN = HERE.parents[4]
sys.dont_write_bytecode = True
for entry in (str(PLUGIN), str(PLUGIN / "skills" / "hep-measurement" / "scripts")):
    if entry not in sys.path:
        sys.path.insert(0, entry)
from core.constants.physical import nuclear_mass_gev  # noqa: E402
from core.provider.entrypoint import provider_main  # noqa: E402

DECLARATIONS = {"plain": "isotopic-toy-declaration.json", "modulating": "isotopic-toy-modulating-declaration.json"}
PHI = "phi_2011_2016_gv"
ISOTOPES = {"10B": (5, 10, 300.0, True), "11B": (5, 11, 700.0, True), "12C": (6, 12, 1.0e4, False)}
TERMS = {"B/C": (["10B", "11B"], ["12C"]), "C": (["12C"], [])}
SPECIES = {"B/C": [{"name": "boron", "charge_sign": "pos"}, {"name": "carbon", "charge_sign": "pos"}],
           "C": [{"name": "carbon", "charge_sign": "pos"}]}
FLUX_UNIT = "[GeV/n m^{2} s sr]^{-1}"


def declaration() -> dict:
    name = DECLARATIONS[os.environ.get("G1_TOY_DECLARATION", "plain")]
    return json.loads((HERE / name).read_text(encoding="utf-8"))


def lis(nuclide: str, delta: float, e: float) -> float:
    _, _, a, secondary = ISOTOPES[nuclide]
    return a * e ** -(2.7 + (delta if secondary else 0.0))


def ekn_from_rigidity(r: float, z: int, a: int) -> float:
    m = nuclear_mass_gev(z, a)
    return (math.sqrt((r * z) ** 2 + m ** 2) - m) / a


def ekn_edges(axis: str, edges, nuclide: str) -> list:
    z, a = ISOTOPES[nuclide][:2]
    return list(edges) if axis == "ekn" else [ekn_from_rigidity(r, z, a) for r in edges]


def grid(lo: float, hi: float) -> list:
    k0, k1 = math.floor(20 * math.log10(0.8 * lo)), math.ceil(20 * math.log10(1.25 * hi))
    return [10 ** (k / 20) for k in range(k0, k1 + 1)]


def integral(xs, ys, a: float, b: float) -> float:
    total = 0.0
    for i in range(len(xs) - 1):
        lo, hi = max(a, xs[i]), min(b, xs[i + 1])
        if hi > lo:
            s = math.log(ys[i + 1] / ys[i]) / math.log(xs[i + 1] / xs[i])
            total += ys[i] * xs[i] / (s + 1.0) * ((hi / xs[i]) ** (s + 1.0) - (lo / xs[i]) ** (s + 1.0))
    return total


def evaluate_point(request, point, context):
    from solar_modulation_force_field import force_field
    delta, phi = float(point.get("delta", 0.5)), float(point.get(PHI, 0.0))
    need = [e for obs in request["observables"] for nuc in sum(TERMS[obs["id"]], [])
            for e in ekn_edges(obs["axis"], [obs["bins"][0][0]] + [b for _, b in obs["bins"]], nuc)]
    nodes = grid(min(need), max(need) + phi)
    lis_tables = {n: (nodes, [lis(n, delta, e) for e in nodes]) for n in ISOTOPES}
    tables = lis_tables
    if phi:
        tables = {}
        for n, (z, a, _, _) in ISOTOPES.items():
            mass = nuclear_mass_gev(z, a)
            keep = [e for e in nodes if e + z * phi / a <= nodes[-1]]
            tables[n] = (keep, [force_field(e, "Ek_per_nucleon", mass, z, phi, "modulate",
                                            lis=lambda x, n=n: lis(n, delta, x), mass_number=a)["flux_toa"]
                                for e in keep])
    preds, terms = [], []
    for obs in request["observables"]:
        num, den = TERMS[obs["id"]]
        edges = [obs["bins"][0][0]] + [b for _, b in obs["bins"]]

        def ints(nuc):
            e = ekn_edges(obs["axis"], edges, nuc)
            return [integral(*tables[nuc], lo, hi) for lo, hi in zip(e, e[1:])]
        n_int = [sum(v) for v in zip(*[ints(x) for x in num])]
        if den:
            d_int = [sum(v) for v in zip(*[ints(x) for x in den])]
            values, quantity, unit = [a / b for a, b in zip(n_int, d_int)], "ratio", "1"
        else:
            values = [v / (hi - lo) for v, (lo, hi) in zip(n_int, obs["bins"])]
            quantity, unit = "flux", "(GeV/n m^2 s sr)^-1" if obs["axis"] == "ekn" else "(GV m^2 s sr)^-1"
        variable = ("kinetic_energy_per_nucleon", "GeV/n") if obs["axis"] == "ekn" else ("rigidity", "GV")
        preds.append({"observable": {"quantity": quantity, "process": f"SYNTHETIC isotopic toy {obs['id']}",
                                     "species": SPECIES[obs["id"]],
                                     "variables": [{"name": variable[0], "unit": variable[1], "edges": edges}],
                                     "phase_space": {"definition": "SYNTHETIC", "fiducial": False},
                                     "level": "top-of-atmosphere" if phi else "crsr:local-interstellar",
                                     "normalization": {"kind": "exposure", "value": "not-applicable"},
                                     "bin_semantics": "bin-averaged", "unit": unit,
                                     "conventions": {"energy_variable": "the ratio of the bin-integrated fluxes (r3 P2)"
                                                     if den else "bin average of the flux over the bin"}},
                      "parameter_point": dict(point), "representation": "numerical",
                      "values": {"edges": edges, "values": values, "unit": unit}, "uncertainties": [],
                      "allowed_transformations": []})
        terms.append({"id": obs["id"], "numerator": list(num), "denominator": list(den)})
    out = {"predictions": preds, "labels": ["synthetic"], "numerical_tolerance": 1e-9, "computational_run_ref": None}
    if "isotopic-lis" in context["want"]:
        scale = 1.1 if os.environ.get("G1_TOY_MODE") == "scaled-isotopes" else 1.0
        used = sorted({n for t in terms for n in t["numerator"] + t["denominator"]})
        out["isotopic_lis"] = {"variable": "kinetic_energy_per_nucleon", "unit": "GeV/n", "flux_unit": FLUX_UNIT,
                               "isotopes": {n: {"charge": ISOTOPES[n][0], "mass_number": ISOTOPES[n][1],
                                                "ekn": list(lis_tables[n][0]),
                                                "flux": [scale * y for y in lis_tables[n][1]]} for n in used},
                               "observables": terms}
    return out


if __name__ == "__main__":
    sys.exit(provider_main(declaration(), evaluate_point))
