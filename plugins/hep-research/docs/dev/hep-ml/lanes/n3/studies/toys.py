"""Toy study S1 to S6 of lane N3. SYNTHETIC. Usage: toys.py MODE; reads HEPML_TASK, HEPML_NTASKS, HEPML_OUT.
Counts only; add.py applies the gates. Runs in plugins/hep-research of the commit under test."""
import json, math, os, resource, subprocess, sys, time
from pathlib import Path
import numpy as np
sys.path.insert(0, "skills/hep-ml/scripts")
import compare_model_runs as cmr
mode, task, n_tasks = sys.argv[1], int(os.environ["HEPML_TASK"]), int(os.environ["HEPML_NTASKS"])
out = Path(os.environ["HEPML_OUT"]); B = 1000
phi = lambda x: math.exp(-x * x / 2) / math.sqrt(2 * math.pi)
SLOPE = phi(1 / math.sqrt(2)) / math.sqrt(2)                              # d AUC / d separation at separation 1
STANDARD_ERROR_TEST = 0.01483                                                         # SE of the AUC difference, 1000+1000 events, independent arms (checked by the study's own mean variance)

def arm(rng, y, common, tau, seeds, sep=1.0, **cols):
    d = {"id": np.arange(y.size), "label": y, **cols}
    for s in range(seeds): d[f"score_{s}"] = common + y * (sep + rng.normal(0, tau))
    return d
def judge(b, v):
    r = cmr.compare_events(cmr.check_events(b, "baseline", "auc"), cmr.check_events(v, "variant", "auc"), "auc", resamples=B)
    lines = cmr.verdict(r); u = r["uncertainty"]
    return lines[0].startswith("Supported"), r["mean_difference"], u["test_sample_variance"], u["seed_variance"], u["dof"]
def size(rng, seeds, ratio, kind):
    n = 2000; y = np.arange(n) % 2
    tau = STANDARD_ERROR_TEST / ratio * math.sqrt(seeds / 2) / SLOPE; g = np.arange(n) // 50; cols = {}
    if kind.startswith("group"): cols["group"] = g
    if kind == "group-signed": cols["weight"] = np.where(rng.permutation(n) < n // 10, -1.0, 1.0)
    if kind == "rare": y = (np.arange(n) < 20).astype(int)
    arms = []
    for _ in range(2):
        z = rng.normal(size=n)
        if kind in ("group", "group-signed", "ungrouped-control"): z = z + rng.normal(0, 0.3, 40)[g] * (2 * y - 1)
        arms.append(arm(rng, y, z, tau, seeds, **cols))
    return judge(*arms)
CONF = [(s, r, "plain") for s in (3, 5, 10) for r in (3, 1, 0.3)] + [(5, 3, k) for k in ("group", "group-signed", "ungrouped-control", "rare")]
if mode in ("toys", "pilot"):
    n_size, n_power = (400, 100) if mode == "toys" else (20, 5)
    jobs = [("size", c, i) for c in range(len(CONF)) for i in range(n_size)] + [("power", 100, i) for i in range(n_power)]
    from statistics import NormalDist
    sep2 = math.sqrt(2) * NormalDist().inv_cdf(NormalDist().cdf(1 / math.sqrt(2)) + 0.03)
    t0, res = time.time(), {}
    for what, c, i in jobs[task::n_tasks]:
        rng = np.random.default_rng(np.random.SeedSequence([20261228, c, i]))
        if what == "size": h = size(rng, *CONF[c]); good = h[0]
        else:
            y = np.arange(20000) % 2; h = judge(*(arm(rng, y, rng.normal(size=20000), 0.003 / SLOPE, 5, sep=s) for s in (1.0, sep2))); good = h[0] and h[1] > 0
        r = res.setdefault(str(c), {"n": 0, "hits": 0, "d2": 0, "vt": 0, "vs": 0, "dof": 0, "d": 0})
        for k, x in zip(("n", "hits", "d", "d2", "vt", "vs", "dof"), (1, int(good), h[1], h[1] ** 2, h[2], h[3], h[4])): r[k] += x
    (out / f"toys.{task}.json").write_text(json.dumps({"conf": CONF, "res": res, "seconds": time.time() - t0}))
elif mode == "appendix":                                                  # S5: the toy of Appendix C, through the command line
    g = np.random.default_rng(0); hits = seed_only = 0; work_dir = Path(os.environ["TMPDIR"])
    for _ in range(60):
        y = (g.random(2000) < 0.5).astype(int); z = g.normal(size=(2000, 2)) + y[:, None]; f = []
        for j in range(2):
            d = {"id": np.arange(2000), "label": y, **{f"score_{s}": z[:, j] + 0.05 * g.normal(size=2000) for s in range(5)}}
            f.append(work_dir / f"{j}.npz"); np.savez(f[-1], **d)
        p = subprocess.run([sys.executable, "-B", "skills/hep-ml/scripts/compare_model_runs.py", "--baseline-events", f[0], "--variant-events", f[1], "--json", "--status", "synthetic"], capture_output=True, text=True)
        o = json.loads(p.stdout); hits += o["verdict"][0].startswith("Supported")
    (out / "appendix.json").write_text(json.dumps({"claims": int(hits), "of": 60}))
elif mode == "large":                                                     # S6: time and peak memory, through the command line
    rng = np.random.default_rng(1); work_dir = Path(os.environ["TMPDIR"]); res = []
    for n in (20000, 200000, 1000000):
        y = np.arange(n) % 2; f = []
        for j in range(2): f.append(work_dir / f"l{j}.npz"); np.savez(f[-1], **arm(rng, y, rng.normal(size=n), 0.01, 5))
        t0 = time.time(); p = subprocess.run([sys.executable, "-B", "skills/hep-ml/scripts/compare_model_runs.py", "--baseline-events", f[0], "--variant-events", f[1], "--json"], capture_output=True, text=True)
        res.append({"events": n, "seconds": round(time.time() - t0, 1), "rc": p.returncode, "peak_rss_mb": round(resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / 1024)})
        (out / "large.json").write_text(json.dumps(res))
