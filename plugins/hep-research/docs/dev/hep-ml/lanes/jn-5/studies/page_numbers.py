"""Do the trainings at the merged commit repeat the numbers of the page? Rows S1 and S2 of the card of join JN-5.

  page_numbers.py run INDEX OUT       seed 21 + INDEX: the study of lane P2 with the convolutional network, and the example with a second pulse
                                      that is absent in half of the cases; writes OUT/result-INDEX.json and OUT/absent-INDEX.json
  page_numbers.py compare FOLDER      prints JSON; exit 0 when every printed number is met, 1 if not
Run from plugins/hep-research."""
import importlib.util
import json
import math
import re
import sys
from pathlib import Path

LANES = Path("docs/dev/hep-ml/lanes")
PAGE = Path("skills/hep-ml/references/detector-signal-ml.md")
FIRST_SEED = 21
spec = importlib.util.spec_from_file_location("waveform_study", LANES / "p2/studies/waveform_study.py")
study = importlib.util.module_from_spec(spec)
spec.loader.exec_module(study)

NOISE, CHANNELS, PAIR = "W12", "W13", "W11"
# text on the page (with the number as the first group and its scatter as the second) -> row and key of the study
PRINTED = [
    (r"\| White, as in training \| 0\.793 \| 0\.793 \| ([\d.]+) \(([\d.]+)\)", "W5 white", "ratio"),
    (r"\| White, as in training .*?\| ([\d.]+) \(([\d.]+)\) \|\n", "W8 white", "width"),
    (r"\| Correlated \| 0\.825 \| 1\.232 \| ([\d.]+) \(([\d.]+)\)", NOISE, "resolution over matched filter"),
    (r"\| Correlated .*?\| ([\d.]+) \(([\d.]+)\) \|\n", NOISE, "pull width"),
    (r"matched filter again \(ratio ([\d.]+) \(([\d.]+)\)", "W5 correlated 0.7", "ratio"),
    (r"matched filter again .*?pull\s+width ([\d.]+) \(([\d.]+)\)", "W8 correlated 0.7", "width"),
    (r"it flags ([\d.]+)% \(([\d.]+)%\)", NOISE, "out of domain"),
    (r"at the edge: bias\s+(−[\d.]+) \(([\d.]+)\)", "W6 correlated 0.5", "upper bias / network"),
    (r"and spread ([\d.]+) \(([\d.]+)\) in the last bin", "W6 correlated 0.5", "upper spread / network"),
    (r"resolution of the filter: ratio ([\d.]+) \(([\d.]+)\)", "W5 correlated 0.5", "ratio"),
    (r"example the pull has the width ([\d.]+) \(([\d.]+)\)", "W8 correlated 0.5", "width"),
    (r"bias (−[\d.]+) \(([\d.]+)\) and the pull width", "W10", "bias_saturated"),
    (r"and the pull width ([\d.]+) \(([\d.]+)\)\. With the cut", "W10", "saturated"),
    (r"\(example `saturation`\) the width is ([\d.]+) \(([\d.]+)\)", "W9", "saturated"),
    (r"divided by that of the fit is ([\d.]+) \(([\d.]+)\)", "W19 time, noise 0.1", "ratio"),
    (r"0\.1 per sample and ([\d.]+) \(([\d.]+)\) at 0\.03", "W19 time, noise 0.03", "ratio"),
]
for title, key in (("RMS error, network", "network"), ("RMS error, filter with the nominal shape", "optimal_filter_nominal_shape"),
                   ("RMS error, filter with the constants of each channel", "optimal_filter_known_channel"),
                   ("Pulls within one σ, network (68% wanted)", "within_1_sigma, all")):
    cell = r"([\d.]+)%? \(([\d.]+)%?\)"
    PRINTED.append((re.escape(f"| {title} | ") + cell, CHANNELS, f"same channels / {key}"))
    PRINTED.append((re.escape(f"| {title} | ") + r"[^|]+\| " + cell, CHANNELS, f"held-out channels / {key}"))
for low in (0, 1, 2, 5):
    for column, (row, key) in enumerate(((PAIR, "network"), (PAIR, "template_fit"), (f"{PAIR} clear second pulse", "network"),
                                         (f"{PAIR} clear second pulse", "template_fit"))):
        PRINTED.append((rf"\| {low}-{low + 1} \|(?: [^|]+\|){{{column}}} ([\d.]+) \(([\d.]+)\)", row, f"{low}-{low + 1} / {key}"))


def run(index, out):
    study.run(2 * (FIRST_SEED - 1 + index), out)  # an even task is the convolutional network with the seed 1 + task / 2
    (Path(out) / f"result-{2 * (FIRST_SEED - 1 + index)}.json").rename(Path(out) / f"result-{index}.json")
    import waveform_regressor as wave
    config = wave.read_config({"noise": study.WHITE, "second_pulse": {"probability": 0.5}, "targets": ["amplitude", "second_amplitude"]})
    report = wave.run_study(config, FIRST_SEED + index)[0]
    part = report["samples"]["nominal"]["targets"]
    (Path(out) / f"absent-{index}.json").write_text(json.dumps({"seed": FIRST_SEED + index, **{
        name: part[name]["pull"]["all"]["within_1_sigma"] for name in config["targets"]}}))


def mean_and_scatter(values):
    mean = math.fsum(values) / len(values)
    return mean, math.sqrt(math.fsum((v - mean) ** 2 for v in values) / (len(values) - 1))


def compare(folder, page):
    results = [json.loads(p.read_text()) for p in sorted(Path(folder).glob("result-*.json"))]
    absent = [json.loads(p.read_text()) for p in sorted(Path(folder).glob("absent-*.json"))]
    seeds = sorted(r["seed"] for r in results)
    if seeds != [FIRST_SEED + i for i in range(4)] or {r["network"] for r in results} != {"conv"} or len(absent) != 4:
        raise SystemExit(f"need the convolutional network with four seeds from {FIRST_SEED}, found {seeds}")
    found = [{row: dict(study.flat(numbers)) for row, (_, numbers) in study.rows_of_the_card(r).items()} for r in results]
    earlier = json.loads((LANES / "p2/studies/study-result.json").read_text())["numbers"]
    checked = []
    for pattern, row, key in PRINTED:
        hits = re.findall(pattern, page, re.S if r"\s" in pattern else 0)
        if len(hits) != 1:
            raise SystemExit(f"{len(hits)} places on the page for {pattern}")
        text, scale = hits[0][0].replace("−", "-"), 100 if "%" in pattern and row in (NOISE, CHANNELS) and "RMS" not in pattern else 1
        printed, digit = float(text), 10.0 ** -len(text.partition(".")[2])
        mean, scatter = mean_and_scatter([scale * f[row][key] for f in found])
        limit = 5 * scale * earlier[row]["conv"][key][1] * math.sqrt(1 / 4 + 1 / 10) + digit
        checked.append({"row": row, "number": key, "page": printed, "mean": round(mean, 4), "scatter": round(scatter, 4),
                        "limit": round(limit, 4), "met": abs(mean - printed) <= limit})
    return {"seeds": seeds, "numbers": len(checked), "met": sum(c["met"] for c in checked), "checked": checked,
            "coverage_with_absent_second_pulse": {name: [round(v, 4) for v in (*mean_and_scatter([a[name] for a in absent]),
                                                                              *(a[name] for a in absent))]
                                                  for name in ("amplitude", "second_amplitude")}}


if __name__ == "__main__":
    if sys.argv[1] == "run":
        run(int(sys.argv[2]), sys.argv[3])
    else:
        report = compare(sys.argv[2], PAGE.read_text(encoding="utf-8"))
        print(json.dumps(report, indent=1))
        sys.exit(0 if report["met"] == report["numbers"] else 1)
