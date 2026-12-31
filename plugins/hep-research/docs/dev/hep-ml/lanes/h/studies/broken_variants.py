"""Runs the tests of lane H against deliberately broken copies of the script. Usage: broken_variants.py OUT.json [PARALLEL [NAME ...]]
With names only these variants and the control run.
Each variant replaces one piece of text; a variant that no test catches, or text that is not there, is a failure of this study."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[6]
SCRIPT, TESTS = "skills/hep-ml/scripts/omnifold_train.py", "tests/skills/hep_ml/test_omnifold_train.py"
VARIANTS = {
    "no defect (control)": ("", ""),
    "a missing declaration gets a default": ("        if name not in document:\n", "        document.setdefault(name, \"none\")\n        if False:\n"),
    "fakes dropped without a word": ("if config[name] == \"none\" and rows.any():", "if False:"),
    "negative weights accepted under none": ("if config[\"negative_weights\"] == \"none\" and (weight < 0).any():", "if False:"),
    "signed weights trained as absolute ones": ("            return weight * (p - label), weight * p * (1 - p)", "            return abs(weight) * (p - label), abs(weight) * p * (1 - p)"),
    "ratio without the class sums": ("start_target[mine] - shift) + shift", "start_target[mine] - shift)"),
    "ratio upside down": ("return [np.exp(values) for values in found]", "return [np.exp(-values) for values in found]"),
    "step 1 ignores the push weights": ("current[:int(detector.sum())] = (w * push)[detector]", "current[:int(detector.sum())] = w[detector]"),
    "omega without the push weights": ("omega[detector] = push[detector] * ratio * scale", "omega[detector] = ratio * scale"),
    "step 2 left out": ("push[particle] = start * change", "push[particle] = omega[particle]"),
    "incremental step used as full": ("push[particle] = start * change", "push[particle] = change"),
    "no scaling": ("return wanted / reached if self.config[\"renormalize\"] else 1.0", "return 1.0"),
    "lost events keep the weight 1": ("                    omega[lost] = push[lost]\n", "                    omega[lost] = 1.0\n"),
    "learned inefficiency is the prior one": ("if config[\"inefficiency\"] == \"learned\":", "if False:"),
    "learned fakes are the prior ones": ("if fake.any() and config[\"fakes\"] == \"learned\":", "if False:"),
    "prior fakes are learned": ("if fake.any() and config[\"fakes\"] == \"learned\":", "if fake.any():"),
    "background added with the wrong sign": ("-w_background if subtract else w_background, int(subtract)", "w_background, int(subtract)"),
    "background ignored": ("*([(background, -w_background if subtract", "*([(background, 0 * w_background if subtract"),
    "events scored by their own model": ("train = fold != k if K > 1", "train = fold == k if K > 1"),
    "no cross-fitting": ("train = fold != k if K > 1", "train = fold >= 0 if K > 1"),
    "folds by row": ("return ids, groups, np.array([fold_of[g] for g in groups], dtype=np.int64)", "return ids, groups, np.arange(len(ids)) % K"),
    "another salt": ("fold_rules.group_fold(g, config[\"fold_salt\"], K)", "fold_rules.group_fold(g, \"x\", K)"),
    "Poisson number per row": ("poisson(1.0, len(codes)).astype(float)[inverse]", "poisson(1.0, len(groups)).astype(float)"),
    "one Poisson stream for all samples": ("[seed, STREAMS[stream], replica]", "[seed, replica]"),
    "bootstrap resamples the simulation always": ("if \"simulation\" in bootstrap[\"sources\"]:", "if True:"),
    "bootstrap leaves the data alone": ("if \"measured\" in bootstrap[\"sources\"]:", "if False:"),
    "replica histograms without the Poisson weights": ("replica_runs.append((weights[0],", "replica_runs.append((w,"),
    "members with one seed": ("(STREAMS[stream], index, m), keep)", "(STREAMS[stream], index, 0), keep)"),
    "prior weights not used": ("varied = np.where(simulation.particle, w * simulation.extra[name], w)", "varied = w"),
    "prior dependence without the prior in the filling": ("prior_runs[name] = (varied,", "prior_runs[name] = (w,"),
    "effective number of rows": ("sums = np.bincount(groups, weight)", "sums = weight"),
    "events outside the range ignored": ("if (most := max(outside, key=outside.get)) and outside[most] >", "if (most := max(outside, key=outside.get)) and 0 >"),
    "dominance ignored": ("        entry[\"enough_events\"] = not found", "        found = []\n        entry[\"enough_events\"] = not found"),
    "support not judged": ("        if entry[\"share\"] > limits[limit]:", "        if False:"),
    "support of single features only": ("*pairs[:SUPPORT_PAIRS], *([tuple(range(d))] if d > 2 else [])]", "]"),
    "lost events not seen in the simulation": ("(\"simulation_without_measured\", 0, \"unmatched_share\",", "(\"simulation_without_measured\", 0, \"support_resolution\","),
    "background does not explain measured events": ("if own == 1 and len(self.parts) > 2 and len(lonely):", "if False:"),
    "events without weight count as support": ("few[light] = held[light] < net[light] * VANISHING", "pass"),
    "a sample too small for the support test is ok": ("[reason] if resolution > limits[\"support_resolution\"] else []", "[]"),
    "rounded numbers stay on their values": ("if not len(value):", "if True:"),
    "measured sample not judged": ("    inputs, reasons = judge_inputs(np, config, simulation, measured, background)\n", "    inputs, reasons = judge_inputs(np, config, simulation, measured, background)\n    reasons = []\n"),
    "background not taken off the measured sample": ("[(background.groups, -background.weight)]", "[]"),
    "fakes not taken off the measured sample": ("    if fake.any():  # learned", "    if False:  # learned"),
    "measured rows instead of groups": ("parts = [(measured.groups, measured.weight),", "parts = [(np.arange(len(measured)), measured.weight),"),
    "placeholders accepted": ("        if marked.any():\n", "        if False:\n"),
    "a placeholder that both samples hold is refused": ("(seen is None or not (seen[:, j] == np.float32(value)).any())", "True"),
    "declared values of missing quantities ignored": ("config[\"missing_quantity_values\"], 10, 20.0)", "[], 10, 20.0)"),
    "no relation of the levels not noticed": ("if before > 5 * first and", "if False and"),
    "prior that removes a region accepted": ("if removed > config[\"limits\"][\"unsupported_share\"] else []", "if False else []"),
    "constant factor counts as a prior": ("varied[inside] *= float(w[inside].sum()) / float(varied[inside].sum())", "pass"),
    "failed closure ends the run": ("        except Unfinished as exc:  # half of the events", "        except ZeroDivisionError as exc:  # half of the events"),
    "yield outside the edges not given": ("low, high = self.rows & (values < entry[\"edges\"][0])", "low, high = self.rows & (values < -1e300)"),
    "averages start anew": ("start_target[mine] - shift) + shift", "0 * start_target[mine]) + shift"),
    "the trees start anew": ("groups[rows], self.number(seed, k), None if start is None else start[rows] - shift, label is None)", "groups[rows], self.number(seed, k), None if start is None else 0 * start[rows], label is None)"),
    "both start anew": ("(X_all, fold_all, log_of(b * max(level, 1e-300)))", "(X_all, fold_all, log_of(0 * b + 1.0))"),
    "averages with the trees of step 1": ("settings[\"rounds_of_averages\" if average else \"rounds\"]", "settings[\"rounds\"]"),
    "a network is always used": ("network.size.fill_(0.0)", "pass"),
    "detector tests ignored": ("    reasons += found + not_closer + not_described\n", "    reasons += found + not_closer\n"),
    "detector tests without the priors": ("        found += detector_tests(np, config, simulation, varied", "        detector_tests(np, config, simulation, varied"),
    "detector tests before the unfolding": ("detector_tests(np, config, simulation, w * nominal[-1], measured, background)", "detector_tests(np, config, simulation, w * nominal[0], measured, background)"),
    "errors by row in the detector tests": ("return float((np.bincount(groups, share * influence) ** 2).sum())", "return float(((share * influence) ** 2).sum())"),
    "error of one sample only": ("error = math.sqrt(x + y)", "error = math.sqrt(x)"),
    "no correction for the number of tests": (" / (means if entry[\"test\"].startswith(\"the mean of\") else len(found) - means)", ""),
    "pairs not compared": ("*((4, [i, j]) for i, j in pairs)", ""),
    "covariances not compared": ("for kind, texts in labels.items():", "for kind, texts in list(labels.items())[:2]:"),
    "cells without their covariance": ("- mixed - mixed.T", ""),
    "background left out of the detector tests": ("            seen.append((extra[0], -extra[1], extra[2]))", "            pass"),
    "added background with a free scale": ("simulated[0][1] * (wanted / reached)", "simulated[0][1]"),
    "stated smallest shift without its power": ("(z + 1.28) * errors[text]", "z * errors[text]"),
    "samples too small for the detector tests are ok": ("if coarse > limits[\"detector_resolution\"]:", "if False:"),
    "a feature that nothing follows is not named": ("if abs(slope) > 0.01 * s > 0]", "if s > 0]"),
    "a small simulation without replicas is ok": ("        if replicas and \"simulation\" in bootstrap[\"sources\"]:", "        if True:"),
    "replicas of the data alone are enough": ("        if replicas and \"simulation\" in bootstrap[\"sources\"]:", "        if replicas:"),
    "replicas do not help a small simulation": ("        if replicas and \"simulation\" in bootstrap[\"sources\"]:", "        if False:"),
    "any simulation is large enough": ("    if inputs[\"simulation_with_both_levels\"][\"effective_events\"] < inputs", "    if 0 * inputs[\"simulation_with_both_levels\"][\"effective_events\"] > inputs"),
    "a simulation of the same size is too small": ("[\"simulation_with_both_levels\"][\"effective_events\"] < inputs", "[\"simulation_with_both_levels\"][\"effective_events\"] <= inputs"),
    "the block for the artifact has no result of the run": ("\"run_status\": status, **{k: report[k] for k in (\"verdict\", \"ok_covers\", \"reasons\", \"warnings\")}, \"closure\"", "\"closure\""),
    "the block for the artifact has no warnings": ("(\"verdict\", \"ok_covers\", \"reasons\", \"warnings\")}", "(\"verdict\", \"ok_covers\", \"reasons\")}"),
    "a verdict per iteration beside the one of the run": ("entry[\"enough_events\"] = not found", "entry[\"enough_events\"], entry[\"verdict\"] = not found, \"inconclusive\" if found else \"ok\""),
    "enough events stated without a look": ("entry[\"enough_events\"] = not found", "entry[\"enough_events\"] = True"),
    "the report does not say what ok covers": ("\"ok_covers\": OK_COVERS, ", ""),
    "leaves count weight, not events": (" * self.weight_of_an_event(weight, label)", ""),
    "rise of the distance ignored": ("        if risen:\n", "        if False:\n"),
    "a rise within the error counts": ("max(after[best - 1], first) +", "after[best - 1] +"),
    "a moving result is ok": ("limit=limit, moving=changes[name][-1] > limit)", "limit=limit, moving=False)"),
    "width not looked at": ("for kind, v in entry.items()}}", "for kind, v in entry.items() if kind == \"mean\"}}"),
    "distance to the data ignored": ("        if after[-1] > max(", "        if False and after[-1] > max("),
    "cell of a value from its own sample only": ("np.minimum.at(lower, at, low)", "lower[at] = low"),
    "the edge of a group forgotten in the stated share": ("limit + 1.5 * self.neighbours / self.size, ", ""),
    "share of a repeated value ignored": ("(reasons if above else notes)", "notes"),
    "repeated value without a warning": ("if repeated.any() and not marked.any():", "if False:"),
    "a ratio without a bound accepted": ("(values < 600).all()", "True"),
    "covariance about zero": ("np.cov(table, rowvar=False, ddof=1)", "table.T @ table / len(table)"),
    "upper edges in the next bin": ("place = np.searchsorted(edges, values, side=\"right\") - 1", "place = np.searchsorted(edges, values, side=\"right\")"),
    "closure without a second half": ("return part(simulation, ~first), pseudo, rest", "return part(simulation, first), pseudo, rest"),
    "same events in other folds not reported": ("            if folds.setdefault(g, k) != k:", "            if False:"),
    "events without particle level get a weight": ("(nominal * w * rows).T}", "(nominal * w).T}"),
    "output not cleaned after a signal": ("    Interrupted.received.append(signal.Signals(number_of_signal).name)\n    raise Interrupted(Interrupted.received[0])", "    os._exit(3)"),
    "existing folder replaced": ("if out_dir.exists() and (not out_dir.is_dir() or any(out_dir.iterdir())):", "if False:"),
    "missing backend not caught": ("    except ImportError as exc:\n        raise Unfinished(\"missing-dependency\", error=f\"the backend", "    except ZeroDivisionError as exc:\n        raise Unfinished(\"missing-dependency\", error=f\"the backend"),
    "network without the class weights": ("label[~held].astype(np.float32), weight[~held],", "label[~held].astype(np.float32), abs(weight[~held]),"),
    "network output as a probability": ("output_kind=\"raw\")[:, 0]", "output_kind=\"probability\")"),
    "ids kept in single precision": ("if values.dtype.kind == \"f\" and (fault := lost_digits(np, values, values.dtype.name)):", "if False and (fault := None):"),
}


def run_variant(item, scratch: Path) -> tuple[str, dict]:
    name, (old, replacement) = item
    text = (ROOT / SCRIPT).read_text(encoding="utf-8")
    if text.count(old) != 1 and old:
        return name, {"caught": False, "problem": f"text found {text.count(old)} times"}
    copy = Path(tempfile.mkdtemp(dir=scratch)) / "plugin"
    shutil.copytree(ROOT, copy, ignore=shutil.ignore_patterns("docs", "evals", "examples", "profiles", "node_modules", ".git"))
    (copy / SCRIPT).write_text(text.replace(old, replacement) if old else text, encoding="utf-8")
    done = subprocess.run([sys.executable, "-B", "-m", "unittest", *(["-f"] if old else []), TESTS.removesuffix(".py").replace("/", ".")], cwd=copy, capture_output=True, text=True,
                          env={**os.environ, "OMP_NUM_THREADS": "1"}, timeout=1800)
    failing = sorted(set(re.findall(r"^(?:FAIL|ERROR): (\w+)", done.stderr, re.MULTILINE)))
    shutil.rmtree(copy.parent, ignore_errors=True)
    return name, {"caught": bool(failing), "by": failing, **({} if old else {"control_passes": done.returncode == 0, "tail": done.stderr[-600:]})}


def main() -> int:
    chosen = {name: change for name, change in VARIANTS.items() if len(sys.argv) < 4 or name in sys.argv[3:] or not change[0]}
    with tempfile.TemporaryDirectory() as scratch, ThreadPoolExecutor(int(sys.argv[2]) if len(sys.argv) > 2 else 2) as pool:
        found = dict(pool.map(lambda item: run_variant(item, Path(scratch)), chosen.items()))
    control = found.pop("no defect (control)")
    missed = [name for name, entry in found.items() if not entry["caught"]]
    result = {"variants": len(found), "caught": len(found) - len(missed), "missed": missed, "control": control, "results": found}
    Path(sys.argv[1]).write_text(json.dumps(result, indent=1) + "\n")
    print(json.dumps({k: result[k] for k in ("variants", "caught", "missed")}), control["control_passes"])
    return 0 if not missed and control["control_passes"] else 1


if __name__ == "__main__":
    sys.exit(main())
