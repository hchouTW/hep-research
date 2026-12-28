"""tail_extrapolation.py: the envelope of a run whose nominal model failed (sci-fix evidence), over every choice of
models, nominal model and prescription on four count histograms. Whether a model passes its validation, and what it
predicts in the signal region, is decided here by scipy.optimize.curve_fit (weighted least squares) on the bin
integrals, not by the tool's likelihood fit. Inputs are SYNTHETIC."""
import contextlib
import io
import itertools
import json
import math
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(PLUGIN / "skills" / "hep-statistics" / "scripts"))
try:
    import numpy as np
    from scipy.optimize import curve_fit
    from scipy.stats import norm
except ImportError:
    np = None

EDGES = [float(x) for x in range(100, 205, 5)]
CR_BINS, VR_BINS, SR_BINS = slice(0, 12), slice(9, 12), slice(12, 20)   # 100-160, 145-160 and 160-200


def exponential(edge, n, lam):
    return -n * np.exp(-lam * (edge - 100))


def power_law(edge, n, gamma):
    return -n * (edge / 100) ** (1 - gamma)


def flat(edge, rate):
    return rate * edge


FAMILIES = {"exponential": (exponential, (1000.0, 0.03)), "power-law": (power_law, (1000.0, 4.0)),
            "plugin": (flat, (10.0,))}


def binned(primitive, *theta):
    edge = np.array(EDGES)
    return primitive(edge[1:], *theta) - primitive(edge[:-1], *theta)


def oracle(name, counts):
    """(passes, prediction in the signal region, its error) of a family, from SciPy's least squares: the fit without
    the validation region predicts its count, compared with the observed one by a Gaussian z test; the fit of the
    whole control region gives the prediction."""
    primitive, start = FAMILIES[name]

    def fit(use):
        idx = np.arange(20)[use]
        n = np.array(counts, float)[idx]
        theta, cov = curve_fit(lambda i, *th: binned(primitive, *th)[i.astype(int)], idx, n, p0=start,
                               sigma=np.sqrt(np.maximum(n, 1.0)), absolute_sigma=True, maxfev=20000)

        def predict(region):
            mu = binned(primitive, *theta)[region].sum()
            grad = np.array([(binned(primitive, *(theta + h))[region].sum() - mu) / h[k]
                             for k, h in enumerate(np.diag(1e-5 * np.abs(theta) + 1e-9))])
            return mu, math.sqrt(grad @ cov @ grad)
        return predict
    mu, err = fit(slice(0, 9))(VR_BINS)
    seen = sum(counts[VR_BINS])
    p = 2 * norm.sf(abs(seen - mu) / math.sqrt(mu + err ** 2))
    return p, *fit(CR_BINS)(SR_BINS)


@unittest.skipUnless(np, "NumPy and SciPy are needed")
class FailedRunEnvelope(unittest.TestCase):
    def test_every_model_choice_and_prescription(self):
        """Domain: four histograms (an exponential and a power-law tail with 20000 events, an exponential with 400,
        the first with the validation-region counts tripled) x the seven non-empty sets of three families
        (exponential, power law, a flat plugin) x the nominal model x no prescription, half-range or uniform: 144
        runs. Expected: the run is ok exactly when the oracle passes the nominal model; the envelope lists the models
        the oracle passes; low, high, interval and gaussian_sigma are null on a failed run and, on an ok run, low and
        high are the extreme oracle predictions within 1.5 of their own errors (two estimators of one fit), with
        gaussian_sigma the declared fraction of high - low. No oracle p-value lies between 0.003 and 0.3 (the
        declared limit is 0.05)."""
        import tail_extrapolation as tail
        exp_big = [round(v) for v in binned(exponential, 20000.0, 0.05)]
        shapes = {"exponential": exp_big, "power law": [round(v) for v in binned(power_law, 20000.0, 6.0)],
                  "few events": [round(v) for v in binned(exponential, 400.0, 0.05)],
                  "bump": exp_big[:9] + [3 * v for v in exp_big[9:12]] + exp_big[12:]}
        wrong, total, failed_with_others = [], 0, 0
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            (d / "flat.py").write_text("START = [10.0]\n\ndef bin_integral(theta, lo, hi):\n"
                                       "    return theta[0] * (hi - lo)\n", encoding="utf-8")
            for shape, counts in shapes.items():
                judged = {m: oracle(m, counts) for m in FAMILIES}
                self.assertFalse([m for m, (p, _, _) in judged.items() if 0.003 < p < 0.3], (shape, judged))
                for size in (1, 2, 3):
                    for models in itertools.combinations(FAMILIES, size):
                        passing = [m for m in models if judged[m][0] >= 0.05]
                        for nominal, rule in itertools.product(models, (None, "half-range", "uniform")):
                            doc = {"variable": "SYNTHETIC mass", "edges": EDGES, "counts": counts,
                                   "control_region": [100.0, 160.0], "signal_region": [160.0, 200.0],
                                   "validation_region": [145.0, 160.0], "models": list(models), "nominal": nominal,
                                   "max_extrapolation": 60.0, "validation_alpha": 0.05, "cl": 0.6827}
                            doc.update({"plugin": str(d / "flat.py")} if "plugin" in models else {},
                                       **({"envelope_prescription": rule} if rule else {}))
                            (d / "in.json").write_text(json.dumps(doc))
                            buf = io.StringIO()
                            with contextlib.redirect_stdout(buf):
                                code = tail.main(["--input", str(d / "in.json"), "--allow-plugin"])
                            out = json.loads(buf.getvalue())
                            env, ok = out["envelope"], nominal in passing
                            total += 1
                            failed_with_others += bool(passing) and not ok
                            good = (code, out["status"]) == ((0, "ok") if ok else (1, "failed")) and \
                                sorted(env["models"]) == sorted(passing)
                            numbers = [env["low"], env["high"], env["interval"], env["gaussian_sigma"]]
                            if not ok:
                                good = good and numbers == [None] * 4
                            elif good:
                                lo = min((judged[m][1:] for m in passing))
                                hi = max((judged[m][1:] for m in passing))
                                width = {None: None, "half-range": 2.0, "uniform": math.sqrt(12)}[rule]
                                good = abs(env["low"] - lo[0]) <= 1.5 * lo[1] and abs(env["high"] - hi[0]) <= 1.5 * hi[1] \
                                    and env["interval"][0] < env["low"] and env["interval"][1] > env["high"] and (
                                        env["gaussian_sigma"] is None if width is None else
                                        abs(env["gaussian_sigma"] - (env["high"] - env["low"]) / width) < 1e-9)
                            if not good:
                                wrong.append((shape, models, nominal, rule, code, env["models"], numbers, passing))
        self.assertEqual(total, 144)
        self.assertGreaterEqual(failed_with_others, 20)   # the runs whose envelope was wrong before the correction
        self.assertEqual(wrong, [], f"{len(wrong)} of 144 runs wrong")


if __name__ == "__main__":
    unittest.main()
