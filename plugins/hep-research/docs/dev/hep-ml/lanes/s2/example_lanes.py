"""Throw-away examples of the lanes B1, B2, C2 and F2 on the seams of the BDT trainer. SYNTHETIC data, not product code.

Usage: example_lanes.py PLUGIN_ROOT REPORT.json

For each lane the code below is appended to copies of the files that the lane owns, and to nothing else. Every example adds a
configuration key with its check, needed columns, a field in run_summary.json and one in the output, and then the special
needs of the lane. Then all four are put together, as the merge does. Exit 0 when every check holds.
"""
import csv
import filecmp
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

EVALUATION = '''
from bdt_inputs import InputError, numeric_column  # noqa: E402
_known_checks, _known_columns, _known_evaluate = check_config, needed_columns, evaluate
DEFAULTS["working_point_bins"] = None


def check_config(cfg):
    _known_checks(cfg)
    bins = cfg["working_point_bins"]
    if bins is not None and not (isinstance(bins, dict) and {"column", "edges"} <= set(bins)):
        raise InputError("working_point_bins needs column and edges")


def needed_columns(cfg):
    return _known_columns(cfg) + ([cfg["working_point_bins"]["column"]] if cfg["working_point_bins"] else [])


def evaluate(args, state):
    _known_evaluate(args, state)
    np, bins = state["np"], state["cfg"]["working_point_bins"]
    if not bins:
        return
    value, rows = numeric_column(state, bins["column"]), []
    for low, high in zip(bins["edges"][:-1], bins["edges"][1:]):
        inside = (value >= low) & (value < high)
        score, y, w = (state[name][inside] for name in ("score", "y", "w"))
        for point in working_points(np, score, y, w, state["cfg"]["working_point_efficiencies"]):
            left = n_eff(np, w[(y == 0) & (score >= point["score_cut"])])
            rows.append({"low": low, "high": high, **point, "background_n_eff": left, "statistics_limited": left < 10})
    if any(r["statistics_limited"] for r in rows):
        state["warnings"].append("a bin has fewer than 10 effective background entries above its cut")
    state["result_additions"]["working_points_per_bin"] = rows
    state["summary_additions"]["working_points_per_bin"] = rows
'''

FOLDS = '''
from bdt_inputs import stored_column  # noqa: E402
from check_split_integrity import canonical_key  # noqa: E402
_known_checks, _known_columns, _known_assign = check_config, needed_columns, assign_folds


def check_config(cfg):
    _known_checks(cfg)
    if not cfg.get("fold_manifest"):
        return
    try:
        record = json.loads(Path(cfg["fold_manifest"]).read_text(encoding="utf-8")).get("assignment") or {}
    except (OSError, ValueError, AttributeError) as exc:
        raise InputError(f"cannot read fold_manifest: {exc}") from exc
    if not cfg.get("fold_group_columns"):  # the names are filled in here, before needed_columns is called
        cfg["fold_group_columns"] = record.get("group_columns")
    if not (cfg.get("id") and cfg["fold_group_columns"]):
        raise InputError("fold_manifest needs id, and fold_group_columns unless the manifest has the record assignment")


def needed_columns(cfg):
    return _known_columns(cfg) + (cfg.get("fold_group_columns") or [])


def assign_folds(args, state):
    """Folds of a manifest; the validation part by whole groups, another one for each test fold."""
    np, cfg = state["np"], state["cfg"]
    state["summary_additions"].update(fold_group_columns=None, assignment=None)
    if not cfg.get("fold_manifest"):
        return _known_assign(args, state)
    manifest = json.loads(Path(cfg["fold_manifest"]).read_text())
    keys, rule, _ = event_keys(state["columns"], cfg, state["n"])
    K, names, record = cfg["folds"], cfg["fold_group_columns"], manifest["assignment"]
    fold_of = {canonical_key(i): k for k in range(K) for i in manifest[f"fold{k}"]}
    group_of = {canonical_key(i): g for i, g in manifest["groups"].items()}
    ids = [canonical_key(i) for i in state["ids"]]
    if set(ids) != set(fold_of):
        raise InputError("the table and fold_manifest do not hold the same ids")
    columns = [[canonical_key(v, record["case_sensitive"]) for v in stored_column(state, c)] for c in names]
    groups = [g[0] if len(names) == 1 else json.dumps(list(g)) for g in zip(*columns)]
    if groups != [group_of[i] for i in ids]:
        raise InputError("the group columns of the table and the groups of fold_manifest differ")
    fold, rows = np.array([fold_of[i] for i in ids]), []
    for k in range(K):
        rest = sorted({g for g, f in zip(groups, fold) if f != k}, key=lambda g: (fold_rules.group_hash(g, record["salt"]), g))
        chosen = set(rest[:max(2, round(cfg["validation_fraction"] * len(rest)))])
        rows.append((fold != k) & np.array([g in chosen for g in groups]))
    state.update(n_folds=K, event_keys=keys, split_groups=groups, fold=fold, validation_rows=rows, grouping_key="+".join(names), fold_rule={
        **rule, "method": f"group hash mod {K}", "salt": record["salt"], "validation_salt": record["salt"]})
    state["summary_additions"].update(assignment=record, fold_group_columns={
        "columns": names, "case_sensitive": record["case_sensitive"]})
    state["result_additions"]["validation_groups"] = [sorted({g for g, v in zip(groups, part) if v}) for part in rows]
'''

WEIGHTS = '''
from bdt_inputs import need  # noqa: E402
_known_checks, _known_fold_weights = check_config, fold_weights
POLICIES["resample"] = {"refuses": False, "absolute": False, "keeps": True, "density": None,
                        "description": "physical weights after cell resampling in the training and validation parts",
                        "treatment": "resampled", "treatment_without": "none-present", "treatment_in_training": "resampled"}


def check_config(cfg):
    _known_checks(cfg)
    if "resample_scale" in cfg and len(cfg["resample_scale"]) != len(cfg["features"]):
        raise InputError("resample_scale needs one number per feature")


def fold_weights(args, state, train, validation):
    if args.negative_weights != "resample":
        return _known_fold_weights(args, state, train, validation)
    need("scipy")
    from hep_metrics import cell_resample  # here, not at the top: it imports NumPy, and --help must work without it
    np, signed, scale = state["np"], state["training_weight"], state["cfg"].get("resample_scale")
    if not scale or np.isnan(state["x"]).any():
        raise InputError("resample needs resample_scale and features without missing values")
    changed, report = signed.copy(), []
    for part in (train, validation):
        for cls in (0, 1):
            rows = np.flatnonzero(part & (state["y"] == cls))
            changed[rows], cells = cell_resample(state["x"][rows], signed[rows], scale)
            report.append(int((changed[rows] < 0).sum()))
    if any(report):
        raise Stop("incomplete", reason="negative cells remain", weights=state["weights"])
    state["weights"].setdefault("negative_after_resampling", []).append(report)
    state["training_weight"] = changed  # the class factors and the normalization follow as for every policy
    try:
        return _known_fold_weights(args, state, train, validation)
    finally:
        state["training_weight"] = signed
'''

RECORDS = '''
_known_checks, _known_summary = check_config, write_summary
DEFAULTS.update(domain_events=10_000)
RESULT_FILES += ("domain_model*",)


def check_config(cfg):
    _known_checks(cfg)
    if cfg.get("training_sample_kind") not in (None, "simulation", "data", "mixed"):
        raise InputError("training_sample_kind must be simulation, data or mixed")


def write_summary(args, state):
    from check_surrogate_domain import DomainModel
    np, x, names, models = state["np"], state["x"], state["cfg"]["features"], []
    missing, seed = ~np.isfinite(x), int(state["cfg"]["seed"])
    for number, pattern in enumerate(np.unique(missing, axis=0)):
        rows = np.flatnonzero((missing == pattern).all(axis=1))
        if len(rows) < 50 or pattern.all():
            continue
        chosen = np.sort(np.random.default_rng(seed).permutation(rows)[:state["cfg"]["domain_events"]])
        path = state["out_dir"] / f"domain_model{number}.json"
        path.write_text(json.dumps(DomainModel.fit(x[chosen][:, ~pattern], seed=seed).to_dict()), encoding="utf-8")
        models.append({"missing_features": [f for f, m in zip(names, pattern) if m],
                       "features": [f for f, m in zip(names, pattern) if not m],
                       "file": path.name, "sha256": "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest(), "rows": len(rows),
                       "events": len(chosen), "seed": seed})
    state["summary_additions"].update(rounds_per_fold=[m["rounds"] for m in state["models"]], domain_models=models,
                                      training_sample_kind=state["cfg"].get("training_sample_kind"),
                                      missing_rates=dict(zip(names, missing.mean(axis=0).tolist())))
    state["result_additions"]["domain_models"] = len(models)
    _known_summary(args, state)
'''

INPUTS = '''
_known_events = read_events


def read_events(args, state):
    """Only the needed columns, as arrays; float32 features."""
    cfg = state["cfg"]
    keys = cfg["event_number"] if isinstance(cfg["event_number"], list) else [cfg["event_number"]]
    wanted = {c for module in state["modules"] for c in module.needed_columns(cfg)} | set(keys)

    def reader(path, cfg):
        if path.suffix != ".npz":
            return {c: v for c, v in known(path, cfg).items() if c in wanted}
        with state["np"].load(path, allow_pickle=False) as table:
            return {c: table[c] for c in table.files if c in wanted}
    global read_table
    known, read_table = read_table, reader
    try:
        _known_events(args, state)
    finally:
        read_table = known
    state["x"] = state["x"].astype("float32")
    state["result_additions"]["columns_read"] = sorted(state["columns"])
'''

BACKENDS = '''
_known_checks, _known_environment = check_config, record_environment
DEFAULTS.update(importance_events=20_000, device="cpu")


def check_config(cfg):
    _known_checks(cfg)
    if cfg["device"] not in ("cpu", "cuda"):
        raise InputError("device must be cpu or cuda")


def record_environment(args, state):
    _known_environment(args, state)
    state["environment"]["device"] = state["cfg"]["device"]


def train_and_select(args, state):
    """Folds outside, grid points inside (one matrix per fold is then possible), and only the best models are kept."""
    np, cfg, backend, x, y = (state[name] for name in ("np", "cfg", "backend", "x", "y"))
    names = sorted(cfg["hyperparameters"])
    grid = [dict(zip(names, combo)) for combo in itertools.product(*(cfg["hyperparameters"][g] for g in names))]
    best, objective = None, []
    for hp in grid:
        models, values = [], []
        for k in range(state["n_folds"]):
            parts, weights = fold_parts(state, k), state["fold_weights"][k]
            train, stop = parts["train"], parts["early_stopping"]
            models.append(backend.fit(np, x[train], y[train], weights[train], x[stop], y[stop], weights[stop], hp))
            values.append(validation_objective(state, k, backend.predict(np, models[k], x[parts["validation"]]))
                          if state["validation_usable"][k] else float("nan"))
        objective.append(float(np.nanmean(values)))
        if math.isfinite(objective[-1]) and (best is None or objective[-1] > objective[best[0]]):
            best = len(objective) - 1, models
    if best is None:
        raise InputError("no hyperparameter point has a finite validation objective")
    accept_models(state, grid, objective, *best)


def add_importance(args, state):
    np, all_events = state["np"], state["x"]
    chosen = np.sort(np.random.default_rng(int(state["cfg"]["seed"])).permutation(state["n"])[:state["cfg"]["importance_events"]])
    folds = [all_events[chosen[state["fold"][chosen] == k]] for k in range(state["n_folds"])]
    state["importance"] = {**state["backend"].importance(np, state["models"], folds), "events": len(chosen)}
    state["summary_additions"]["importance_events"] = len(chosen)
'''

LANES = {"B1": {"bdt_evaluation.py": EVALUATION}, "B2": {"bdt_folds.py": FOLDS, "bdt_weights.py": WEIGHTS},
         "C2": {"bdt_records.py": RECORDS}, "F2": {"bdt_inputs.py": INPUTS, "bdt_backends.py": BACKENDS}}


def patched(root, top, lanes):
    """A copy of the plugin in which only the files of these lanes differ."""
    copy = Path(top, "-".join(lanes) or "unchanged")
    for part in ("skills/hep-ml", "core", "contracts"):
        shutil.copytree(root / part, copy / part, ignore=shutil.ignore_patterns("__pycache__"))
    for lane in lanes:
        for file, code in LANES[lane].items():
            path = copy / "skills/hep-ml/assets" / file
            path.write_text(path.read_text(encoding="utf-8") + "\n" + code, encoding="utf-8")
    assets, scripts = "skills/hep-ml/assets", "skills/hep-ml/scripts"
    files = [f"{folder}/{p.name}" for folder in (assets, scripts) for p in (root / folder).glob("*.py")]
    changed = sorted(Path(f).name for f in files if not filecmp.cmp(root / f, copy / f, shallow=False))
    assert changed == sorted(f for lane in lanes for f in LANES[lane]), changed
    return copy


def make_inputs(folder, fold_rules):
    rng, n = np.random.default_rng(4), 1500
    label = np.arange(n) % 2
    period = np.array([f"P{i:02d}" for i in rng.integers(0, 24, n)])
    table = {"id": np.arange(n) + 7000, "event": np.arange(n), "period": period, "label": label, "f0": rng.normal(label, 1),
             "f1": rng.normal(0.5 * label, 1), "momentum": rng.uniform(1, 100, n), "unused": np.zeros(n)}
    table["gappy"] = np.where(rng.random(n) < 0.2, np.nan, rng.normal(label, 1))
    table["w"] = rng.uniform(0.5, 1.5, n) * np.where(rng.random(n) < 0.1, -0.3, 1)
    np.savez(folder / "events.npz", **table)
    fold = [fold_rules.group_fold(p.casefold(), "salt", 3) for p in period]
    manifest = {f"fold{k}": [str(i) for i, f in zip(table["id"], fold) if f == k] for k in range(3)}
    manifest["groups"] = {str(i): p.casefold() for i, p in zip(table["id"], period)}
    manifest["assignment"] = {"mode": "hash", "salt": "salt", "seed": None, "folds": 3, "fractions": None,
                              "group_columns": ["period"], "case_sensitive": False, "tool_version": "0.0.0"}
    (folder / "manifest.json").write_text(json.dumps(manifest))
    return table


CONFIG = {"features": ["f0", "f1"], "label": "label", "weight": "w", "event_number": "event", "id": "id", "folds": 3,
          "backend": "xgboost", "objective": "auc", "working_point_efficiencies": [0.5],
          "hyperparameters": {"max_depth": [2, 3], "learning_rate": [0.2], "n_estimators": [20]}, "early_stopping_rounds": 5}


def train(tool, folder, name, policy="drop", **config):
    (folder / f"{name}.json").write_text(json.dumps({**CONFIG, **config}))
    done = subprocess.run([sys.executable, "-B", str(tool / "skills/hep-ml/scripts/train_bdt.py"), "--data", str(folder / "events.npz"),
                           "--config", str(folder / f"{name}.json"), "--negative-weights", policy, "--out-dir", str(folder / "out" / name)],
                          capture_output=True, text=True, timeout=600)
    if not done.stdout:
        raise SystemExit(f"{name}: {done.stderr}")
    summary = folder / "out" / name / "run_summary.json"
    return done.returncode, json.loads(done.stdout), json.loads(summary.read_text()) if summary.exists() else {}


def scores(folder, name):
    with open(folder / "out" / name / "scores.csv", encoding="utf-8") as fh:
        return [float(r["score"]) for r in csv.DictReader(fh)]


def counted(folder, name, table, row):
    """Signal efficiency of one bin, from the score file and the bin column."""
    kept = (table["momentum"] >= row["low"]) & (table["momentum"] < row["high"]) & (table["label"] == 1)
    return table["w"][kept & (np.array(scores(folder, name)) >= row["score_cut"])].sum() / table["w"][kept].sum()


def main():
    root, report = Path(sys.argv[1]).resolve(), {}
    sys.path[:0] = [str(root), str(root / "skills/hep-ml/assets"), str(root / "skills/hep-ml/scripts")]
    import fold_rules
    from tests.skills.hep_ml import interface_checks as checks

    def expect(lane, what, holds):
        report[f"{lane}: {what}"] = bool(holds)

    with tempfile.TemporaryDirectory() as top:
        folder = Path(top)
        table = make_inputs(folder, fold_rules)
        train(root, folder, "plain")
        reference = scores(folder, "plain")
        bins = {"column": "momentum", "edges": [1, 10, 100]}
        by_group = {"fold_manifest": str(folder / "manifest.json"), "fold_group_columns": ["period"]}
        for lanes in (["B1"], ["B2"], ["C2"], ["F2"], ["B1", "B2", "C2", "F2"]):
            tool, lane = patched(root, folder / "trees", lanes), "+".join(lanes)
            code, _, _ = train(tool, folder, "plain")
            now = scores(folder, "plain")
            expect(lane, "scores without the new keys", code == 0 and np.allclose(now, reference, atol=1e-6, rtol=0)
                   and ("F2" in lanes or now == reference))
            if "B1" in lanes:
                code, out, summary = train(tool, folder, "bins", working_point_bins=bins)
                expect(lane, "points per bin in output and summary", code == 0 and len(out["working_points_per_bin"]) == 2
                       and summary["working_points_per_bin"] == out["working_points_per_bin"])
                expect(lane, "efficiency per bin equals a count from scores.csv and the input table", all(
                    abs(r["signal_efficiency"] - counted(folder, "bins", table, r)) < 1e-12 for r in out["working_points_per_bin"]))
                expect(lane, "wrong key refused", train(tool, folder, "bad", working_point_bins=[1])[:1] == (2,))
                code, out, _ = train(tool, folder, "bad", working_point_bins={**bins, "column": "none"})
                expect(lane, "absent column refused by name", code == 2 and "none" in out["error"])
            if "B2" in lanes:
                code, out, summary = train(tool, folder, "groups", policy="resample", resample_scale=[1.0, 1.0], **by_group)
                problems = (checks.fold_record_problems(summary) + checks.applied_run_problems(summary, folder / "out/groups")
                            if code == 0 else [str(out)])
                expect(lane, f"interface I2 with groups and resampling {problems}", not problems)
                fold = {p.casefold(): fold_rules.group_fold(p.casefold(), "salt", 3) for p in table["period"]}
                expect(lane, "validation groups differ by fold and never hold the test fold", code == 0 and all(
                    len(g) >= 2 and all(fold[p] != k for p in g) for k, g in enumerate(out["validation_groups"])))
                expect(lane, "treatment and report of the new policy", summary["weights"]["training"]["negative_weight_treatment"]
                       == "resampled" and len(out["weights"]["negative_after_resampling"]) == 3 and not out["warnings"])
                code, out, summary = train(tool, folder, "record", fold_manifest=by_group["fold_manifest"])
                expect(lane, "group columns taken from the record of the manifest", code == 0 and not checks.fold_record_problems(
                    summary) and summary["fold_group_columns"] == {"columns": ["period"], "case_sensitive": False})
                expect(lane, "manifest without id refused", train(tool, folder, "bad", id=None, **by_group)[0] == 2)
                done = subprocess.run([sys.executable, "-B", str(tool / "skills/hep-ml/scripts/train_bdt.py"), "--help"],
                                      capture_output=True, text=True, timeout=600)
                expect(lane, "help lists the new policy", "drop or resample" in " ".join(done.stdout.split()))
            if "C2" in lanes:
                code, out, summary = train(tool, folder, "records", features=["f0", "gappy"], training_sample_kind="simulation")
                problems = checks.fold_record_problems(summary) + checks.applied_run_problems(summary, folder / "out/records")
                expect(lane, f"interface I2 with domain models {problems}", code == 0 and not problems and out["domain_models"] == 2)
                artifacts = folder / "out/records"  # written beside the other files, then the whole folder is validated
                wrote = subprocess.run([sys.executable, "-B", str(tool / "skills/hep-ml/scripts/write_ml_artifact.py"), "--run-summary",
                                        str(artifacts / "run_summary.json"), "--output-semantics", "score", "--status", "synthetic",
                                        "--out", str(artifacts / "ml.json")], capture_output=True, text=True, timeout=600)
                kinds = [o["kind"] for o in json.loads((artifacts / "ml.json").read_text())["outputs"]] if wrote.returncode == 0 else []
                expect(lane, "domain models are outputs of the ml-artifact", kinds.count("domain-model:0") == 1 == kinds.count("domain-model:1"))
                expect(lane, "fields", summary["rounds_per_fold"] == out["rounds_per_fold"] and summary["missing_rates"]["f0"] == 0
                       and summary["training_sample_kind"] == "simulation")
                expect(lane, "wrong kind refused", train(tool, folder, "bad", training_sample_kind="toy")[0] == 2)
            if "F2" in lanes:
                code, out, summary = train(tool, folder, "fast", importance_events=300)
                expect(lane, "subsample recorded", code == 0 and out["importance"]["events"] == 300 == summary["importance_events"])
                expect(lane, "only needed columns read", "unused" not in out["columns_read"])
                expect(lane, "wrong device refused", train(tool, folder, "bad", device="tpu")[0] == 2)
        code, out, summary = train(tool, folder, "all", policy="resample", resample_scale=[1.0, 1.0], working_point_bins=bins,
                                   training_sample_kind="simulation", importance_events=300, **by_group)
        expect("all", "every feature in one run", code == 0 and {"working_points_per_bin", "assignment", "domain_models",
                                                                "importance_events"} <= set(summary))
        expect("all", "columns of all lanes read", {"momentum", "period", "event", "id"} <= set(out["columns_read"]))
    Path(sys.argv[2]).write_text(json.dumps(report, indent=1))
    print(json.dumps(report, indent=1))
    return 0 if all(report.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
