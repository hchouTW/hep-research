"""Acceptance studies of lane A. SYNTHETIC data only. Usage: study_a.py MODE (invariance|exhaustive|rows|records)

Run inside a driver job in plugins/hep-research of the commit under test; writes JSON to $HEPML_OUT. The parent tree is
exported from Git into $TMPDIR. invariance and exhaustive are job arrays: each task takes every n-th case. The base
seed is 0, so the result does not depend on the number of tasks."""
import contextlib, importlib.util, io, itertools, json, math, os, re, subprocess, sys, tempfile
from pathlib import Path

MODE = sys.argv[1]
OUT, T, N = Path(os.environ["HEPML_OUT"]), int(os.environ.get("HEPML_TASK", 0)), int(os.environ.get("HEPML_NTASKS", 1))
WORK_DIR, HERE = Path(os.environ["TMPDIR"]), Path.cwd()
BASE = "33407bfa9"


def tree(commit):
    """The whole repository at a commit, outside Git; returns its plugin root."""
    d = WORK_DIR / f"tree-{commit[:9]}"
    if not d.exists():
        env = {**os.environ, "GIT_INDEX_FILE": str(WORK_DIR / f"idx-{commit[:9]}")}
        top = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, check=True).stdout.strip()
        subprocess.run(["git", "read-tree", commit], cwd=top, env=env, check=True)
        subprocess.run(["git", "checkout-index", "-a", "-f", f"--prefix={d}/"], cwd=top, env=env, check=True)
    return d / "plugins" / "hep-research"


def load(root, name="tool"):
    spec = importlib.util.spec_from_file_location(name, root / "skills/hep-ml/scripts/train_bdt.py")
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    return mod


def helpers():
    sys.path.insert(0, str(HERE)); import tests.skills.hep_ml.test_train_bdt as t
    return t


def call(mod, d, columns, fmt="npz", **over):
    """One run of the tool in this process: exit code, output, scores."""
    import csv, numpy as np
    d = Path(d)
    if fmt == "npz":
        np.savez(d / "x.npz", **columns)
    else:
        with open(d / "x.csv", "w", newline="") as fh:
            w = csv.writer(fh); w.writerow(columns); w.writerows(zip(*(np.asarray(v).tolist() for v in columns.values())))
    cfg = {"features": [f"f{i}" for i in range(4)], "label": "label", "weight": "w", "event_number": "evt", "folds": 2, "backend": "xgboost",
           "objective": "auc", "hyperparameters": {"max_depth": [3], "learning_rate": [0.1], "n_estimators": [60]}, **over}
    (d / "c.json").write_text(json.dumps(cfg)); buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = mod.main(["--data", str(d / f"x.{fmt}"), "--config", str(d / "c.json"), "--negative-weights", "reject", "--status", "synthetic", "--out-dir", str(d / "o")])
    out = json.loads(buf.getvalue()); s = None
    if code == 0:
        with open(d / "o/scores.csv") as fh: s = [float(r["score"]) for r in csv.DictReader(fh)]
    return code, out, s


def save(name, record):
    (OUT / f"{name}.{T}.json").write_text(json.dumps(record, indent=1)); print(json.dumps(record)[:3000])


def invariance():
    t, mod, rows = helpers(), load(HERE), []
    cases = list(itertools.product(range(60), ("xgboost", "sklearn"), (False, True)))[T::N]
    for seed, backend, spread in cases:
        ref, worst, same = None, 0.0, True
        for f in (1.0, 1e-8, 1e-6, 1e-4, 1e-2, 1e3):
            columns = t.shifted_gaussians(n=3000, seed=seed, spread=spread); columns["w"] = columns["w"] * f
            with tempfile.TemporaryDirectory() as d:
                code, out, s = call(mod, d, columns, backend=backend, hyperparameters={"max_depth": [2, 3], "learning_rate": [0.1], "n_estimators": [40]})
            if code: same, worst = False, math.inf; break
            got = (out["hyperparameters"]["selected"], s); ref = ref or got
            same &= got[0] == ref[0]; worst = max(worst, max(abs(a - b) for a, b in zip(s, ref[1])))
        rows.append({"seed": seed, "backend": backend, "spread": spread, "same_point": same, "max_score_difference": worst})
    bad = [r for r in rows if not r["same_point"] or r["max_score_difference"] > 1e-6]
    save("invariance", {"runs": len(rows), "failures": bad, "largest": max(r["max_score_difference"] for r in rows)}); return bool(bad)


def exhaustive():
    """Every weak ordering and labelling of 1 to 7 rows, unit weights, against counting at every distinct threshold."""
    import numpy as np
    t, mod, n_cases, bad = helpers(), load(HERE), 0, []
    counts = {}
    for n in range(1, 8):
        for i, scores in enumerate(t.weak_orderings(n)):
            counts[n] = i + 1
            if i % N != T: continue
            s = np.array(scores, float)
            for labels in itertools.product((0, 1), repeat=n):
                want = t.brute_force_z(scores, labels); got = mod.best_asimov(np, s, np.array(labels, float), np.ones(n), 1.0); n_cases += 1
                if abs(got - want) > 1e-12 * max(want, 1.0): bad.append([scores, labels, got, want])
    save("exhaustive", {"cases": n_cases, "weak_orderings": counts, "failures": len(bad), "first": bad[:3]}); return bool(bad)


def rows():
    import numpy as np
    from sklearn.ensemble import HistGradientBoostingClassifier
    from sklearn.metrics import roc_auc_score
    t, fixed, old, res, ok = helpers(), load(HERE, "new"), load(tree(BASE), "old"), {}, {}
    g = t.shifted_gaussians
    def go(mod, columns, **o):
        with tempfile.TemporaryDirectory() as d: c, out, s = call(mod, d, columns, **o)
        return {"exit": c, "status": out["status"], "auc": out.get("metrics", {}).get("test", {}).get("auc_weighted"), "warnings": out.get("warnings", []), "folds": out.get("folds")}, s, out
    near = lambda r, tol=0.015: r["exit"] == 0 and abs(r["auc"] - t.TOY_AUC) <= tol
    light = lambda r: any("lighter class" in w for w in r["warnings"])
    def put(k, r, good): res[k] = {**{a: b for a, b in r.items() if a != "folds"}, "ok": bool(good)}
    for ratio in (1e-4, 1e-5):
        r = go(fixed, g(signal=ratio))[0]; put(f"starvation xgboost {ratio:g}", r, r["status"] == "failed" or light(r))
        r = go(fixed, g(signal=ratio), class_balancing="equal-sum")[0]; put(f"starvation xgboost equal-sum {ratio:g}", r, near(r))
        r = go(fixed, g(signal=ratio), backend="sklearn")[0]; put(f"starvation sklearn {ratio:g}", r, near(r) and not light(r))
    n = dict(training_weight_scale="none")
    r = go(fixed, g(signal=1e-4, background=1e-4), **n)[0]; put("control xgboost none 1e-4", r, r["status"] == "failed")
    r, p = go(fixed, g(signal=1e-3, background=1e-3), **n)[0], go(old, g(signal=1e-3, background=1e-3))[0]
    r["parent_auc"] = p["auc"]; put("control xgboost none 1e-3", r, r["status"] == "failed" or abs(r["auc"] - p["auc"]) < 1e-9)
    r = go(fixed, g(signal=1e-4, background=1e-4), backend="sklearn", **n)[0]; put("control sklearn none 1e-4", r, r["exit"] == 0)
    r = go(fixed, g(signal=1e-8, background=1e-8), backend="sklearn", **n)[0]; put("control sklearn none 1e-8", r, r["status"] == "failed")
    u = g(); X = np.column_stack([u[f"f{i}"] for i in range(4)]); fold = u["evt"] % 2; direct = np.empty(len(fold))
    for k in (0, 1):
        e = HistGradientBoostingClassifier(max_depth=3, learning_rate=0.1, max_iter=60, early_stopping=False, random_state=0).fit(X[fold != k], u["label"][fold != k]); direct[fold == k] = e.predict_proba(X[fold == k])[:, 1]
    third = roc_auc_score(u["label"], direct)
    for b in ("xgboost", "sklearn"):
        r = go(fixed, g(signal=1e-4, background=1e-4), backend=b)[0]; put(f"analytic {b}", r, near(r)); r = {**r, "direct_auc": third}; put(f"independent {b}", r, abs(r["auc"] - third) <= 0.01)
        c = g(n=1000); c.update({f"f{i}": np.ones(1000) for i in range(4)}); r = go(fixed, c, backend=b)[0]; put(f"no split {b}", r, (r["exit"], r["status"]) == (1, "failed"))
    # integer keys: the same folds, validation parts and scores as the parent (unit weights)
    d0 = g(n=4000); d0["run"] = 1 + np.arange(4000) // 100
    for b, keys, fmt in itertools.product(("xgboost", "sklearn"), ("evt", ["run", "evt"]), ("npz", "csv")):
        a, sa, _ = go(fixed, d0, backend=b, event_number=keys, fmt=fmt, early_stopping_rounds=5, folds=3); p, sp, _ = go(old, d0, backend=b, event_number=keys, fmt=fmt, early_stopping_rounds=5, folds=3)
        put(f"integer keys as parent {b} {keys} {fmt}", a, sa == sp and a["folds"]["rows_per_fold"] == p["folds"]["rows_per_fold"])
    # Appendix B on both trees
    for name, root in (("fix", HERE), ("parent", tree(BASE))):
        res[f"appendix B {name}"] = subprocess.run([sys.executable, "-B", str(Path(os.environ["HEPML_REPRO"])), str(root), str(WORK_DIR / f"repro-{name}")], capture_output=True, text=True).stdout.splitlines()
    b = res["appendix B fix"]; auc = [re.search(r"auc=(\S+)", x)[1] for x in b[:3]]; sel = [x.split("selected=")[1] for x in b[3:]]; z = [float(re.search(r"Z=(\S+)", x)[1]) for x in b[3:]]
    ok["appendix B: equal AUC, same model, Z within 5%"] = len(set(auc)) == 1 and sel[0] == sel[1] and abs(z[0] / z[1] - 1) <= 0.05
    # the worked example: committed output, and the BDT path on both trees
    ex = {}
    for name, root in (("fix", tree(subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip())), ("parent", tree(BASE))):
        ref = {p.relative_to(root): p.read_bytes() for p in (root / "examples/analysis-to-paper/output").rglob("*") if p.is_file()}
        script = root / "examples/analysis-to-paper/run.py"; text = script.read_text(); assert text.count("    work_dir.cleanup()\n") == 1
        script.write_text(text.replace("    work_dir.cleanup()\n", "    if a.with_bdt:\n        shutil.copy(work / 'bdt' / 'scores.csv', out / 'scores.csv')\n    work_dir.cleanup()\n"))  # keep the scores
        for mode in ([], ["--with-bdt"]):
            o = WORK_DIR / f"ex-{name}{len(mode)}"; q = subprocess.run([sys.executable, "-B", str(root / "examples/analysis-to-paper/run.py"), "--out", str(o), *mode], capture_output=True, text=True, cwd=root)
            ex[name, len(mode)] = {"exit": q.returncode, "tail": (q.stdout + q.stderr)[-1500:], "files": {str(p.relative_to(o)): p.read_bytes() for p in o.rglob("*") if p.is_file()}}
        same = [k for k, v in ref.items() if ex[name, 0]["files"].get(str(k.relative_to("examples/analysis-to-paper/output"))) != v]
        res[f"example output {name}"] = {"files": len(ref), "different_from_committed": [str(x) for x in same]}
    # the committed files carry the versions of the release that wrote them, so a rerun differs from them on the parent as well:
    # the committed files must be untouched, and the rerun byte-identical to the parent's rerun
    ok["example: committed output untouched"] = subprocess.run(["git", "diff", "--quiet", BASE, "HEAD", "--", "examples/analysis-to-paper"]).returncode == 0
    ok["example: rerun byte-identical to the parent's"] = ex["fix", 0]["files"] == ex["parent", 0]["files"] and res["example output fix"] == res["example output parent"] and len(ex["fix", 0]["files"]) > 0
    f, p = ex["fix", 1], ex["parent", 1]; sc = [k for k in f["files"] if k.endswith("scores.csv")]
    res["example --with-bdt"] = {"exit": [f["exit"], p["exit"]], "scores_files": sc, "tail": f["tail"], "files_that_differ": [k for k in f["files"] if f["files"][k] != p["files"].get(k)]}
    ok["example --with-bdt: same scores"] = f["exit"] == p["exit"] == 0 and bool(sc) and all(f["files"][k] == p["files"].get(k) for k in sc)
    bad = [k for k, v in res.items() if isinstance(v, dict) and v.get("ok") is False] + [k for k, v in ok.items() if not v]
    save("rows", {"checks": ok, "rows": res, "bad": bad}); print("BAD", bad); return bool(bad)


def records():
    """Per-test results on the parent of each fix commit and on mutants of the head: argument 2 is the JSON plan
    [{"name":, "commit":, "replace": [[old, new], ...], "tests": [...]}]; the test files are those of the head."""
    plan, res = json.loads(Path(sys.argv[2]).read_text())[T::N], []
    for job in plan:
        root = tree(job["commit"]); f = root / "skills/hep-ml/scripts/train_bdt.py"; text = keep = f.read_text()
        for a, b in job.get("replace", []):
            assert text.count(a) == 1, (job["name"], text.count(a), a); text = text.replace(a, b)
        f.write_text(text)
        for p in (HERE / "tests/skills/hep_ml").glob("test_train_bdt*.py"): (root / "tests/skills/hep_ml" / p.name).write_bytes(p.read_bytes())
        for test_name in job["tests"]:
            q = subprocess.run([sys.executable, "-B", "-m", "unittest", "tests.skills.hep_ml.test_train_bdt." + test_name], cwd=root, capture_output=True, text=True)
            err = re.findall(r"^(\w+(?:Error|Exception))\b.*$", q.stderr, re.M); why = re.findall(r"^\w+(?:Error|Exception)\b.*$", q.stderr, re.M)
            state = "skip" if "skipped=" in q.stderr[-60:] else "pass" if q.returncode == 0 else "fail" if err and set(err) == {"AssertionError"} else "error"
            res.append({"tree": job["name"], "test": test_name, "result": state, "failure": sorted(set(err)), "why": [w[:200] for w in why[:3]]})
        f.write_text(keep)
    save("records", res); return False


def large():
    """Time and peak memory of one run on 1e6 rows: task 0 to 3 = (fix, parent) x (xgboost, sklearn)."""
    import resource, time, numpy as np
    t = helpers(); name, backend = [(a, b) for a in ("fix", "parent") for b in ("xgboost", "sklearn")][T]
    root = HERE if name == "fix" else tree(BASE); d = WORK_DIR / "large"; d.mkdir(); events = t.shifted_gaussians(n=1000000); events["evt"] = np.arange(1000000)
    np.savez(d / "x.npz", **events); (d / "c.json").write_text(json.dumps({"features": ["f0", "f1", "f2", "f3"], "label": "label", "weight": "w", "event_number": "evt", "folds": 2, "backend": backend,
        "objective": "asimov", "hyperparameters": {"max_depth": [3], "learning_rate": [0.1], "n_estimators": [60]}}))
    t0 = time.time(); q = subprocess.run([sys.executable, "-B", str(root / "skills/hep-ml/scripts/train_bdt.py"), "--data", str(d / "x.npz"), "--config", str(d / "c.json"), "--negative-weights", "reject", "--status", "synthetic", "--out-dir", str(d / "o")], capture_output=True, text=True)
    save("large", {"tree": name, "backend": backend, "rows": 1000000, "exit": q.returncode, "seconds": round(time.time() - t0, 1), "peak_gb": round(resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / 1048576, 2)}); return q.returncode != 0


sys.exit(1 if {"large": large, "invariance": invariance, "exhaustive": exhaustive, "rows": rows, "records": records}[MODE]() else 0)
