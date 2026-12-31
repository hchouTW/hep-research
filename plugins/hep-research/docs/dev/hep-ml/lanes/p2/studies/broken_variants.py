"""Broken variants of waveform_regressor.py: each must be caught by at least one test of the lane.

  broken_variants.py TASK NTASKS OUT [FIRST]    runs every NTASKS-th variant, from number FIRST on, on a copy of the plugin and writes OUT/variants-TASK.json
Run from plugins/hep-research."""
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ASSET = "skills/hep-ml/assets/waveform_regressor.py"
FAST, NETWORKS = "GeneratorTests ClassicalTests ComparisonTests RefusalTests", "NetworkTests"
VARIANTS = {  # name: (text, replacement, test classes to run)
    "filter ignores the covariance": ("solved = np.linalg.solve(covariance, shape)", "solved = shape", FAST),
    "variance as if the matrix were its inverse": (
        "return solved / information, 1.0 / math.sqrt(information)",
        "return solved / information, 1.0 / math.sqrt(float(shape @ covariance @ shape))", FAST),
    "noise with the transposed factor": ("@ lower.T\n    if config", "@ lower\n    if config", FAST),
    "ratio without the slope": ('"resolution": spread / slope if slope > 0', '"resolution": spread if slope > 0', FAST),
    "ratio error without the correlation": ("rho = joint / math.sqrt(", "rho = 0 * joint / math.sqrt(", FAST),
    "level itself not counted": ("return np.asarray(waveforms) >= min(", "return np.asarray(waveforms) > min(", FAST),
    "level only in double precision": ("min(level, float(np.float32(level)))", "level", FAST),
    "filter uses saturated samples": ("in _patterns(saturated, *waveforms.shape):\n        if np.any",
                                      "in _patterns(None, *waveforms.shape):\n        if np.any", FAST),
    "fit without the sides of the bounds": ("    for a, b in pairs:", "    for a, b in pairs[:1]:", FAST),
    "samples share one stream": ("rng = np.random.default_rng([seed, *stream])", "rng = np.random.default_rng([seed])", FAST),
    "held-out channels are the trained ones": ('[seed, 4, channels["set"] + 1, i]', "[seed, 4, i]", FAST),
    "truth leaks into the first sample": (
        "    return {\"waveforms\": waveforms, \"truth\": truth,",
        "    waveforms[:, 0] += 0.5 * truth[\"amplitude\"]\n    return {\"waveforms\": waveforms, \"truth\": truth,", NETWORKS),
    "sigma read as variance": ("sigma, lowest = np.exp(outputs[:, k:])", "sigma, lowest = np.exp(outputs[:, k:] / 2)", NETWORKS),
    "loss without the factor one half": ("(0.5 * pull ** 2 + log_sigma)", "(pull ** 2 + log_sigma)", NETWORKS),
    "reference always with training noise": ('covariance = noise_covariance(sample["noise"]', 'covariance = noise_covariance(config["noise"]',
                                             NETWORKS),
    "network without saturation flags": ("flags = saturated_samples(waveforms, level)\n",
                                         "flags = 0 * saturated_samples(waveforms, level)\n", FAST),
    "uncertainty of the channels from the pulses": (
        "spread = float(square.std(ddof=1) / math.sqrt(len(square)) / (2 * rms)) if len(square) > 1 else None",
        "spread = rms / math.sqrt(2 * len(error))", NETWORKS),
    "saturated pulses not flagged": ('"saturated": None if level is None else saturated_samples(waveforms, level).any(axis=1)',
                                     '"saturated": None if level is None else saturated_samples(waveforms, level).all(axis=1)', NETWORKS),
    "fit without refinement": ("    for _ in range(60):", "    for _ in range(1):", FAST),
    "refinement from the lowest scan point only": ("axis=1)[:, :3]", "axis=1)[:, :1]", FAST),
    "refinement without neighbours": ("size[rows] /= np.where(best == 0, 4.0", "size[rows] /= np.where(best >= 0, 40.0", FAST),
    "unconverged fit accepted": ("if not change <= limit:", "if False:", FAST),
    "equal minima resolved by rounding": ("(this < objective - 1e-11 * total)", "(this < objective + 1e-6 * total)", FAST),
    "validation on the channels of training": ("VALIDATION_CHANNELS = -1", "VALIDATION_CHANNELS = 0", NETWORKS),
    "channels redrawn when their number changes": ('[seed, 4, channels["set"] + 1, i]',
                                                   '[seed, 4, channels["set"] + 1, i, channels["number"]]', FAST),
    "coverage error counts pulses, not channels": ("    if channel is None:\n        error", "    if True:\n        error", FAST),
    "no warning on the coverage": ("> max(3 * error, 0.02)", "> 1", FAST),
    "flagged pulses not apart": ('else pulls(~outside)', 'else pulls(slice(None))', NETWORKS),
    "no lower limit of sigma": ('"sigma": np.maximum(sigma, lowest)', '"sigma": sigma', NETWORKS),
    "lower limit of sigma too high": ("np.quantile(sigma, 0.001, axis=0)", "np.quantile(sigma, 0.2, axis=0)", NETWORKS),
    "channels seen by their set only": ('for key in ("set", "gain_spread", "stretch_spread")', 'for key in ("set",)', NETWORKS),
    "undetermined delays kept": ("np.where(unknown, np.nan, part[", "np.where(False, np.nan, part[", FAST),
    "delay undetermined only at amplitude 0": ("* (high - low) > math.sqrt(12))", "> 0)", FAST),
    "limit of the delay counts saturated samples": ("in _patterns(saturated, *slope.shape)", "in _patterns(None, *slope.shape)", FAST),
    "pulse seen by one fit only not checked": ('"second_delay" in names and "second_amplitude" not in names', "False", FAST),
    "delay of absent pulses trained": ('    _check_delay_defined(config, "")\n', "", FAST),
    "delay of absent pulses tested": ('        _check_delay_defined(sample, where + ".", targets)\n', "", FAST),
    "finer scan advised for saturated pulses": ("saturated is not None and saturated.any()", "False", FAST),
    "saturation blamed without saturated samples": ("saturated is not None and saturated.any()", "saturated is not None", FAST),
}


def main(task, tasks, out, first=0):
    results = {}
    for name in list(VARIANTS)[first:][task::tasks]:
        text, replacement, classes = VARIANTS[name]
        copy = Path(os.environ["TMPDIR"], f"variant-{task}")
        shutil.rmtree(copy, ignore_errors=True)
        for folder in ("skills/hep-ml", "skills/hep-detector/scripts", "core", "tests/skills/hep_ml"):
            shutil.copytree(folder, copy / folder)
        for package in ("tests", "tests/skills"):
            for init in Path(package).glob("__init__.py"):
                shutil.copy(init, copy / package)
        source = (copy / ASSET).read_text(encoding="utf-8")
        if source.count(text) != 1:
            results[name] = {"error": f"the text occurs {source.count(text)} times"}
            continue
        (copy / ASSET).write_text(source.replace(text, replacement), encoding="utf-8")
        module = "tests.skills.hep_ml.test_waveform_regressor"
        done = subprocess.run([sys.executable, "-m", "unittest", *(f"{module}.{c}" for c in classes.split())], cwd=copy,
                              capture_output=True, text=True)
        caught = sorted(set(re.findall(r"^(?:FAIL|ERROR): (\w+)", done.stderr, re.M)))
        results[name] = {"caught_by": caught, "exit": done.returncode}
        print(name, caught, flush=True)
    Path(out, f"variants-{task}.json").write_text(json.dumps(results, indent=1))
    return 0 if all(r.get("caught_by") for r in results.values()) else 1


if __name__ == "__main__":
    sys.exit(main(int(sys.argv[1]), int(sys.argv[2]), sys.argv[3], int((sys.argv + [0])[4])))
