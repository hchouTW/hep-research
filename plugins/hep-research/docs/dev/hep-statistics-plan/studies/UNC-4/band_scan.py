"""UNC-4 band scan: relative difference of the Asimov expected CLs bands from the exact enumerated bands for a
single-bin counting experiment with a known background at 95% CL, on a fine grid of b (step-8 review r2, B4).
Development record (source repository only); deterministic, standard library, login node (a few minutes).

The exact band is the expectation of the toy quantile (lower empirical quantile, Hyndman-Fan type 1), so this scan
gives the asymptotic-versus-toy difference up to Monte Carlo noise. Grid: b = 10..50 step 0.05 and 50..200 step 0.1
(200 is the largest b expected_bands.py accepts for a counting experiment).

  python3 docs/dev/hep-statistics-plan/studies/UNC-4/band_scan.py [--out FILE]
Prints (and writes) JSON: per range, the worst relative difference (asymptotic - exact) / exact over the five bands,
with its b and band, and the largest positive difference.
"""
import argparse
import importlib.util
import json
import sys
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(PLUGIN))
sys.dont_write_bytecode = True
_spec = importlib.util.spec_from_file_location("unc4_band_scan_eb", PLUGIN / "skills" / "hep-statistics" / "scripts"
                                               / "expected_bands.py")
E = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(E)
BANDS = ("-2sigma", "-1sigma", "median", "+1sigma", "+2sigma")
RANGES = (("b = 10-50", 10.0, 50.0, 0.05), ("b = 50-200", 50.0, 200.0, 0.1))


def scan() -> dict:
    out = {}
    for name, lo, hi, step in RANGES:
        worst, high = (0.0, None, None), (0.0, None, None)
        k = 0
        while lo + k * step <= hi + 1e-9:
            b = round(lo + k * step, 6)
            k += 1
            asym = E.asymptotic_bands(b=b)["bands"]
            exact = E.exact_band(b, 0.95)
            exact = exact.get("bands", exact)
            for band in BANDS:
                d = (asym[band] - exact[band]) / exact[band]
                if d < worst[0]:
                    worst = (d, b, band)
                if d > high[0]:
                    high = (d, b, band)
        out[name] = {"points": k, "most_negative": {"relative_difference": round(worst[0], 4), "b": worst[1],
                                                    "band": worst[2]},
                     "most_positive": {"relative_difference": round(high[0], 4), "b": high[1], "band": high[2]}}
    return {"model": "single-bin counting, known background, CL 0.95", "scan": out}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path)
    a = ap.parse_args(argv)
    res = scan()
    text = json.dumps(res, indent=1)
    print(text)
    if a.out:
        a.out.write_text(text + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
