"""Study of lane P2 after review round 2, rows W25 to W27 of the card.

  delay_and_channels_study.py run TASK OUT      tasks 0-9: fits for two seeds, one training with all targets, one with channels
  delay_and_channels_study.py collect FOLDER COMMIT    adds the files of the tasks and prints the rows
Run from plugins/hep-research, at commit 45210a10c: since review round 3 its cases with probability 0.5 are refused."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path.cwd() / "skills" / "hep-ml" / "assets"))
KNOWN = ("nominal", "same channels")  # samples with the channels of training
TARGETS = ["amplitude", "second_amplitude", "second_delay"]


def fit(wave, config, seed, number, steps):
    pulses = wave.generate_pulses(config, number, seed, (3, 1))
    try:
        facts = wave.classical_estimates({**config, "fit_grid": steps}, config, pulses, None)[1]["fit"]
    except wave.InputError as error:
        return {"refused": str(error)}
    worst = max((change / limit, f"{name} ({part})") for name, parts in facts["change_with_half_the_step"].items()
                for part, (change, limit) in parts.items())
    return {"refused": None, "undetermined": facts["second_delay_undetermined"], "largest change over limit": worst}


def run(task, out):
    import torch
    import waveform_regressor as wave
    torch.set_num_threads(1)
    results = {"fits": [], "networks": []}
    for probability in (1.0, 0.5):
        changes = {"second_pulse": {"probability": probability}, "noise": {"sigma": 1.0, "correlation": 0.0}, "targets": TARGETS}
        config = wave.read_config(changes)
        for seed, number, steps in [(s, 8000, n) for s in (2 * task + 1, 2 * task + 2) for n in (config["fit_grid"], 3)] + [
                (100 + task, 40_000, config["fit_grid"])]:
            results["fits"].append({"probability": probability, "seed": seed, "pulses": number, "fit_grid": steps,
                                    **fit(wave, config, seed, number, steps)})
    probability, kind, seed = (1.0, 0.5)[task % 2], ("conv", "dense")[task // 2 % 2], task + 1
    config = wave.read_config({**wave.EXAMPLES["two-pulses"], "second_pulse": {"probability": probability}, "targets": TARGETS,
                               "network": {"kind": kind}})
    found = wave.run_study(config, seed)[0]["samples"]["nominal"]
    delay = found["targets"]["second_delay"]
    results["networks"].append({"probability": probability, "network": kind, "seed": seed,
                                "undetermined": found["fit"]["second_delay_undetermined"],
                                "without_classical_estimate": {t: found["targets"][t]["without_classical_estimate"] for t in TARGETS},
                                "errors of second_delay": delay["errors"], "warnings": found["warnings"]})
    example = wave.EXAMPLES["channels"]
    samples = {**example["test_samples"], "wider shape": {"channels": {"stretch_spread": 0.15}},
               "wider gain": {"channels": {"gain_spread": 0.1}}}
    report = wave.run_study(wave.read_config({**example, "test_samples": samples, "network": {"kind": kind}}), seed)[0]
    results["channels"] = {"seed": seed, "network": kind, "samples": {
        name: {**{k: s["channels"][k] for k in ("number", "seen_in_training", "number_seen_in_training")},
               "rms_error": s["targets"]["amplitude"]["errors"]["network"]["rms_error"],
               "coverage": s["targets"]["amplitude"]["pull"]["all"]["within_1_sigma"], "warnings": s["warnings"]}
        for name, s in report["samples"].items()}}
    Path(out, f"result-{task}.json").write_text(json.dumps(results))


def collect(folder, commit):
    tasks = [json.loads(Path(folder, f"result-{i}.json").read_text()) for i in range(10)]
    fits = [f for t in tasks for f in t["fits"]]
    fine, coarse = [f for f in fits if f["fit_grid"] != 3], [f for f in fits if f["fit_grid"] == 3]
    networks = [n for t in tasks for n in t["networks"]]
    seen = [(name, s) for t in tasks for name, s in t["channels"]["samples"].items()]
    rows = {
        "W25": {"default refused": sum(bool(f["refused"]) for f in fine), "of": len(fine),
                "fit_grid 3 refused": sum(bool(f["refused"]) for f in coarse), "of coarse": len(coarse)},
        "W26": {"passed": sum(n["without_classical_estimate"] == {
            "amplitude": 0, "second_amplitude": 0, "second_delay": n["undetermined"]["pulses"]} for n in networks), "of": len(networks)},
        "W27": {"passed": sum(s["number_seen_in_training"] == (s["number"] if name in KNOWN else 0)
                              and any("not in training" in w for w in s["warnings"]) == (name not in KNOWN) for name, s in seen),
                "of": len(seen)}}
    Path(__file__).with_name("delay-and-channels-result.json").write_text(json.dumps(
        {"commit": commit, "rows": rows, "fits": fits, "networks": networks, "channels": [t["channels"] for t in tasks]}, indent=1) + "\n")
    print(json.dumps(rows, indent=1))


if __name__ == "__main__":
    if sys.argv[1] == "run":
        run(int(sys.argv[2]), sys.argv[3])
    else:
        collect(*sys.argv[2:])
