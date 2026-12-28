"""Study of lane P2: the examples of waveform_regressor.py for five training seeds and both networks.

  waveform_study.py run TASK OUT      seed 1 + TASK // 2, network conv (even) or dense (odd); writes OUT/result-TASK.json.
                                      Tasks 0-19: seeds 1-10, both networks; 20-29: seeds 11-15
  waveform_study.py collect FOLDER COMMIT NUMBER    adds the files: the rows W5 to W13 and W17 to W22 of the card per training, and the table for P1
Run from plugins/hep-research."""
import json
import resource
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path.cwd() / "skills" / "hep-ml" / "assets"))

WHITE = {"sigma": 1.0, "correlation": 0.0}
CORRELATED = {"sigma": 1.0, "correlation": 0.7}
CASES = ("single-pulse", "trained on white noise", "trained on correlated noise", "saturation", "two-pulses", "channels",
         "time, noise 0.1", "time, noise 0.03")


def configurations(wave):
    return {"single-pulse": wave.EXAMPLES["single-pulse"],
            "trained on white noise": {"noise": WHITE, "test_samples": {
                "white": {}, "correlated": {"noise": CORRELATED}, "cut": {"saturation": 12.0}}},
            "trained on correlated noise": {"noise": CORRELATED, "test_samples": {"correlated": {}, "white": {"noise": WHITE}}},
            **{f"time, noise {n:g}": {"time_jitter": 0.5, "amplitude": [5.0, 20.0], "noise": {"sigma": n, "correlation": 0.0},
                                      "targets": ["amplitude", "time"]} for n in (0.1, 0.03)},
            **{name: wave.EXAMPLES[name] for name in ("saturation", "two-pulses", "channels")}}


def run(task, out):
    import torch
    import waveform_regressor as wave
    torch.set_num_threads(1)
    seed, kind = 1 + task // 2, ("conv", "dense")[task % 2]
    results = {"seed": seed, "network": kind, "cases": {}}
    for name, changes in configurations(wave).items():
        start = time.monotonic()
        config = wave.read_config({**changes, "network": {"kind": kind}})
        report, state, metadata = wave.run_study(config, seed)
        results["cases"][name] = {"report": report, "seconds": time.monotonic() - start}
        limited = report["samples"][next(iter(report["samples"]))]
        pulses = wave.generate_pulses(config, 40_000, seed, (9,))  # W22: sigma with and without its lower limit
        widths = []
        for lowest in (metadata["lowest_sigma"], [0.0] * len(metadata["lowest_sigma"])):
            found = wave.estimate(state["model"], {**metadata, "lowest_sigma": lowest}, pulses["waveforms"], check_domain=False)
            widths.append(wave.pull_summary((found["value"][:, 0] - pulses["truth"][config["targets"][0]]) / found["sigma"][:, 0]))
        results["cases"][name]["limit of sigma"] = {
            "coverage": widths[0]["within_1_sigma"] - widths[1]["within_1_sigma"], "width": widths[0]["width"] - widths[1]["width"],
            "raised": limited["sigma_raised_fraction"]}
        if name == "two-pulses":  # pulses whose second pulse is clearly there: above 5 sigma of the filter
            truth = pulses["truth"]
            network = wave.estimate(state["model"], metadata, pulses["waveforms"], check_domain=False)["value"][:, 0]
            fitted = wave.classical_estimates(config, config, pulses, None)[0]["template_fit"]["amplitude"]
            clear = truth["second_amplitude"] > 5 * report["samples"]["nominal"]["filter_sigma"]
            results["clear second pulse"] = [
                {"low": low, "high": low + 1.0, **{key: float(np.sqrt(np.mean((v - truth["amplitude"])[rows] ** 2)))
                                                   for key, v in (("network", network), ("template_fit", fitted))}}
                for low in np.arange(6.0) for rows in [clear & (truth["second_delay"] >= low) & (truth["second_delay"] < low + 1)]]
    results["peak_memory_mb"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    Path(out, f"result-{task}.json").write_text(json.dumps(results))


def rows_of_the_card(result):
    """Row of the card -> (passed, numbers) for one seed and network."""
    def amplitude(case, sample):
        found = result["cases"][case]["report"]["samples"][sample]
        return found, found["targets"]["amplitude"]

    def shown(pull):
        return {k: pull[k] for k in ("mean", "width", "width_68", "within_1_sigma", "within_2_sigma")}

    out = {}
    for name, case, sample in (("W5 correlated 0.5", "single-pulse", "nominal"), ("W5 white", "trained on white noise", "white"),
                               ("W5 correlated 0.7", "trained on correlated noise", "correlated")):
        found, part = amplitude(case, sample)
        inside, sigma = part["interior"], found["filter_sigma"]
        single = min((r["ratio"] - 1) / r["ratio_error"] for r in part["response"])
        out[name] = (inside["ratio"] <= 1.10 and inside["ratio"] >= 1 - 3 * inside["ratio_error"] and single > -4,
                     {"ratio": inside["ratio"], "error": inside["ratio_error"], "lowest single bin in errors": single})
        away = {}
        for side in ("lower", "upper"):
            e = part["edges"][side]["estimators"]
            for key in ("bias", "spread"):
                away[f"{side} {key}"] = {n: e[n][key] / sigma for n in e}
        passed = all(abs(v["network"] - v["posterior_mean"]) <= 0.10 for v in away.values())
        passed = passed and all(away[f"{s} spread"]["network"] < 0.8 and abs(away[f"{s} bias"]["network"]) > 0.3
                                for s in ("lower", "upper"))
        out[name.replace("W5", "W6")] = (passed, away)
        pull = part["pull"]["all"]
        out[name.replace("W5", "W8")] = (abs(pull["width"] - 1) <= 0.1 and abs(pull["within_1_sigma"] - 0.683) <= 0.05, shown(pull))
    for case in ("two-pulses", "saturation"):
        pull = amplitude(case, "nominal")[1]["pull"]["all"]
        out[f"W8 {case}"] = (abs(pull["width"] - 1) <= 0.1 and abs(pull["within_1_sigma"] - 0.683) <= 0.05, shown(pull))
    part = amplitude("saturation", "nominal")[1]
    widths = {k: part["pull"][k]["width"] for k in ("saturated", "not_saturated")}
    out["W9"] = (all(abs(w - 1) <= 0.1 for w in widths.values()),
                 {**widths, "errors_saturated": {k: v["rms_error"] for k, v in part["errors_saturated"].items()},
                  "errors_not_saturated": {k: v["rms_error"] for k, v in part["errors_not_saturated"].items()}})
    part = amplitude("trained on white noise", "cut")[1]
    out["W10"] = (part["pull"]["saturated"]["width"] > 1.5, {
        **{k: part["pull"][k]["width"] for k in ("saturated", "not_saturated")},
        "bias_saturated": part["errors_saturated"]["network"]["bias"]})
    out["W11"] = (None, {f"{r['low']:g}-{r['high']:g}": {k: v["rms_error"] for k, v in r["errors"].items()}
                         for r in amplitude("two-pulses", "nominal")[1]["by_second_delay"]})
    out["W11 clear second pulse"] = (None, {f"{r['low']:g}-{r['high']:g}": {k: r[k] for k in ("network", "template_fit")}
                                            for r in result["clear second pulse"]})
    found, part = amplitude("trained on white noise", "correlated")
    inside, stale = part["interior"], found["filter_training_noise_sigma"]
    resolution = inside["ratio"] * found["filter_sigma"]
    width, plain = part["pull"]["all"]["width"], amplitude("trained on white noise", "white")[1]["pull"]["all"]["width"]
    out["W12"] = (abs(resolution / stale - 1) <= 0.10 and inside["ratio"] > 1 + 3 * inside["ratio_error"]
                  and abs(width - 1) > abs(plain - 1),
                  {"resolution over matched filter": inside["ratio"], "resolution over filter for white noise": resolution / stale,
                   "pull width": width, "pull width on white noise": plain, "matched filter sigma": found["filter_sigma"],
                   "white-noise filter sigma": stale, "out of domain": found["out_of_domain_fraction"]})
    found, part = amplitude("trained on correlated noise", "white")
    out["noise the other way round"] = (None, {
        "resolution over matched filter": part["interior"]["ratio"], "pull width": part["pull"]["all"]["width"]})
    numbers = {}
    for sample in ("same channels", "held-out channels"):
        found, part = amplitude("channels", sample)
        network = found["channels"]["network"]["amplitude"]
        pulls = {f"{key}, {p}": part["pull"][p][key] for p in ("all", "in_domain", "out_of_domain")
                 for key in ("within_1_sigma", "within_1_sigma_uncertainty", "width_68")}
        numbers[sample] = {**{k: v["rms_error"] for k, v in part["errors"].items()}, **pulls,
                           "out of domain": found["out_of_domain_fraction"], "ratio to nominal shape": part["interior"]["ratio"],
                           "ratio to known channel": part["interior_known_channel"]["ratio"],
                           "network by channel": network["rms_error"], "uncertainty": network["uncertainty_between_channels"],
                           "worst channel": network["largest_rms_error"]}
    same, other = numbers["same channels"], numbers["held-out channels"]
    out["W13"] = (other["network by channel"] > same["network by channel"], numbers)
    out["pull width of held-out channels, not repeatable"] = (None, {
        p: amplitude("channels", "held-out channels")[1]["pull"][p]["width"] for p in ("all", "in_domain", "out_of_domain")})
    largest = 0.0
    for case in ("two-pulses", "time, noise 0.1", "time, noise 0.03"):
        found = result["cases"][case]["report"]["samples"]["nominal"]
        for parts in found["fit"]["change_with_half_the_step"].values():
            largest = max(largest, *(change / limit for change, limit in parts.values()))
    out["W17 of the study"] = (largest <= 1, {"largest change over tolerance": largest})
    for case in ("time, noise 0.1", "time, noise 0.03"):
        part = result["cases"][case]["report"]["samples"]["nominal"]["targets"]["time"]
        chosen = [r for r in part["response"] if abs(r["low"]) < 0.41 and abs(r["high"]) < 0.41]
        ratio, error = np.mean([r["ratio"] for r in chosen]), np.sqrt(sum(r["ratio_error"] ** 2 for r in chosen)) / len(chosen)
        out[f"W19 {case}"] = (bool(1 - 3 * error <= ratio <= 1.25), {"ratio": ratio, "error": error, **{
            f"rms {k}": v["rms_error"] for k, v in part["errors"].items()}})
    wrong = {("trained on white noise", "correlated"), ("trained on white noise", "cut"), ("channels", "held-out channels")}
    fine = {("trained on white noise", "white"), ("trained on correlated noise", "correlated"), ("channels", "same channels"),
            *((case, "nominal") for case in ("single-pulse", "saturation", "two-pulses", "time, noise 0.1", "time, noise 0.03"))}
    warned = {(c, s) for c, case in result["cases"].items() for s, found in case["report"]["samples"].items() if found["warnings"]}
    coverage = result["cases"]["channels"]["report"]["samples"]["held-out channels"]["warnings"]
    out["held-out channels, warning from the coverage alone"] = (None, {"given": any("one predicted sigma" in w for w in coverage)})
    out["W21"] = (wrong <= warned and not fine & warned, {"warned without reason": len(fine & warned), "missed": len(wrong - warned)})
    limits = {case: v["limit of sigma"] for case, v in result["cases"].items()}
    out["W22"] = (all(abs(v["coverage"]) <= 0.002 and abs(v["width"]) <= 0.01 for v in limits.values()), limits)
    return out


def flat(value, name=""):
    if isinstance(value, dict):
        for key, v in value.items():
            yield from flat(v, f"{name} / {key}" if name else key)
    elif value is not None:
        yield name, float(value)


def collect(folder):
    results = [json.loads(p.read_text()) for p in sorted(Path(folder).glob("result-*.json"))]
    if len(results) != int(sys.argv[4]):
        raise SystemExit(f"{len(results)} of {sys.argv[4]} results")
    rows = [(r["seed"], r["network"], rows_of_the_card(r)) for r in results]
    summary = {"rows": {}, "numbers": {}, "seconds_per_case": {}, "peak_memory_mb": max(r["peak_memory_mb"] for r in results)}
    for name in rows[0][2]:
        summary["rows"][name] = {f"{kind} {seed}": found[name][0] for seed, kind, found in rows}
        for kind in ("conv", "dense"):
            values = [dict(flat(found[name][1])) for _, k, found in rows if k == kind]
            summary["numbers"].setdefault(name, {})[kind] = {
                key: [round(float(np.mean([v[key] for v in values if key in v])), 4),
                      round(float(np.std([v[key] for v in values if key in v], ddof=1)), 4)]
                for key in values[0] if sum(key in v for v in values) > 1}
    for case in CASES:
        summary["seconds_per_case"][case] = round(float(np.median([r["cases"][case]["seconds"] for r in results])), 1)
    summary["commit"], summary["seeds"] = sys.argv[3], sorted({r["seed"] for r in results})
    print(json.dumps(summary, indent=1))
    return all(v is not False for row in summary["rows"].values() for v in row.values())


if __name__ == "__main__":
    if sys.argv[1] == "run":
        run(int(sys.argv[2]), sys.argv[3])
    else:
        sys.exit(0 if collect(sys.argv[2]) else 1)
