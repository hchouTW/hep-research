"""SYNTHETIC cr-provider/1 lepton toy (cr-flux-fits work package G3, criterion G3-3): e+ and e- fluxes and the positron
fraction on the energy axis (GeV), declared with observable_semantics. Not physics: power laws chosen for exact bin
integrals, e+ = 0.1 E^-3.0 and e- = 1.0 E^-3.3 (arbitrary units).

The environment variable G3_TOY_MODE selects how the fraction is formed (the fluxes are always the exact bin integrals):
  ok              Int e+ / (Int e+ + Int e-), the bin-integrated fraction (positive fixture)
  averaged        as ok, but the two fluxes are returned as bin averages (labelled bin-averaged): the same fraction, not a
                  negative case
  representative  e+ / (e+ + e-) of the fluxes at the bin's geometric centre, labelled bin-integrated (negative fixture)
  pointwise       the bin average in ln E of the pointwise fraction e+(E) / (e+(E) + e-(E)), labelled bin-integrated
                  (negative fixture)
Run as an entrypoint: python3 lepton_toy_provider.py --request R --response S (or --serve).
"""
import json
import math
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLUGIN = HERE.parents[4]
sys.dont_write_bytecode = True
if str(PLUGIN) not in sys.path:
    sys.path.insert(0, str(PLUGIN))
from core.provider.entrypoint import provider_main  # noqa: E402

DECLARATION = json.loads((HERE / "lepton-toy-declaration.json").read_text(encoding="utf-8"))
SPECTRA = {"e+": (0.1, 3.0), "e-": (1.0, 3.3)}
FRACTION = "e+/(e++e-)"


def flux(species: str, e: float) -> float:
    a, g = SPECTRA[species]
    return a * e ** -g


def integral(species: str, lo: float, hi: float) -> float:
    a, g = SPECTRA[species]
    return a * (lo ** (1.0 - g) - hi ** (1.0 - g)) / (g - 1.0)


def fraction_values(bins, mode: str) -> list:
    out = []
    for lo, hi in bins:
        if mode == "representative":
            e = math.sqrt(lo * hi)
            out.append(flux("e+", e) / (flux("e+", e) + flux("e-", e)))
        elif mode == "pointwise":
            n = 64
            xs = [math.exp(math.log(lo) + (k + 0.5) * (math.log(hi) - math.log(lo)) / n) for k in range(n)]
            out.append(sum(flux("e+", x) / (flux("e+", x) + flux("e-", x)) for x in xs) / n)
        else:
            p, m = integral("e+", lo, hi), integral("e-", lo, hi)
            out.append(p / (p + m))
    return out


def prediction(obs: dict, values: list, semantics: str, quantity: str, unit: str, point: dict) -> dict:
    edges = [obs["bins"][0][0]] + [hi for _, hi in obs["bins"]]
    signs = {"e+": "pos", "e-": "neg"}
    species = [{"name": "e+", "charge_sign": "pos"}, {"name": "e-", "charge_sign": "neg"}] if quantity == "fraction" \
        else [{"name": obs["id"], "charge_sign": signs[obs["id"]]}]
    return {"observable": {"quantity": quantity, "species": species, "axis": "energy",
                           "variables": [{"name": "energy", "unit": "GeV", "edges": edges}],
                           "level": "top-of-instrument",   # a core level term; its class is lis (unmodulated)
                           "normalization": {"kind": "exposure", "value": "not-applicable"},
                           "bin_semantics": semantics, "unit": unit},
            "parameter_point": dict(point), "representation": "numerical",
            "values": {"edges": edges, "values": values, "unit": unit}, "uncertainties": [],
            "allowed_transformations": []}


def evaluate_point(request, point, context):
    mode = os.environ.get("G3_TOY_MODE", "ok")
    preds = []
    for obs in request["observables"]:
        if obs["id"] == FRACTION:
            preds.append(prediction(obs, fraction_values(obs["bins"], mode), "bin-integrated", "fraction", "1", point))
            continue
        ints = [integral(obs["id"], lo, hi) for lo, hi in obs["bins"]]
        if mode == "averaged":
            preds.append(prediction(obs, [v / (hi - lo) for v, (lo, hi) in zip(ints, obs["bins"])], "bin-averaged",
                                    "flux", "m^-2 sr^-1 s^-1 GeV^-1", point))
        else:
            preds.append(prediction(obs, ints, "bin-integrated", "flux", "m^-2 sr^-1 s^-1", point))
    return {"predictions": preds, "labels": ["synthetic"], "numerical_tolerance": 1e-14, "computational_run_ref": None}


if __name__ == "__main__":
    sys.exit(provider_main(DECLARATION, evaluate_point))
