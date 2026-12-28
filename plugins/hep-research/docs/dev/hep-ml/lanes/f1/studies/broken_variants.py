"""Run the lane's tests against broken variants of cell_resample. Usage: broken_variants.py PLUGIN_ROOT WORK_FOLDER

Exit 0 if the unbroken copy passes and every variant is noticed. The variants are made in copies of the needed files."""
import re
import shutil
import subprocess
import sys
from pathlib import Path

VARIANTS = {
    "tie check removed": ("and np.all(np.diff(square) > 1e-12 * square[1:] + 1e-290)", ""),
    "threshold check removed": ("square[-1] * (1 + 1e-12) + 1e-290 < bound", "True"),
    "norms not scaled down": ("0.5 * (1 - 8 * (d + 8) * eps)", "0.5"),
    "candidates not sorted": ("order = np.argsort(square)", "order = np.arange(len(square))"),
    "event after the cell not checked": ("reach = min(size + 1, len(w))", "reach = min(size, len(w))"),
    "weights of the block start used": ("_cell_from_row(known[seed], w, cap)", "_cell_from_row(known[seed], old, cap)"),
    "seeds without a row skipped": ("if w[seed] >= 0:\n                continue", "if w[seed] >= 0 or (rows and seed not in known):\n                continue"),
    "seeds of a block fixed at its start": ("for seed in chunk:", "for seed in pending:"),
    "cap off by one": ("size = min(size, cap, len(w))", "size = min(size, cap + 1, len(w))"),
    "capped cell called resolved": ("resolved = bool(enough.size and size <= cap)", "resolved = True"),
    "negative cell of all events called resolved": ("bool(enough.size and size <= cap)", "bool(size <= cap)"),
    "overflow of the norms ignored": ("if not np.all(np.isfinite(half_norm)):", "if False:"),
    "sum of the cell not kept": ("* total / absolute", "* abs(total) / absolute"),
    "absolute weights kept": ("w[cell] = np.abs(w[cell]) * total / absolute", "w[cell] = np.abs(w[cell])"),
    "scale ignored": ("z = x / (np", "z = x + 0 * (np"),
}
MODULE = "tests.skills.hep_ml.test_hep_metrics_cell_resample"


def noticed_by(plugin_root, folder, change):
    for name in ("skills/hep-ml/assets/hep_metrics.py", MODULE.replace(".", "/") + ".py"):
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(plugin_root / name, folder / name)
    if change:
        source = folder / "skills/hep-ml/assets/hep_metrics.py"
        text = source.read_text()
        if text.count(change[0]) != 1:
            raise SystemExit(f"variant does not apply: {change[0]!r}")
        text = text.replace(*change)
        if " old, " in change[1]:
            text = text.replace("        known = dict(", "        old = w.copy()\n        known = dict(")
        source.write_text(text)
    done = subprocess.run([sys.executable, "-B", "-m", "unittest", MODULE], cwd=folder, capture_output=True, text=True)
    return done.returncode, sorted(set(re.findall(r"^(?:FAIL|ERROR): (\w+)", done.stderr, re.M)))


def main():
    plugin_root, work_folder = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    code, _ = noticed_by(plugin_root, work_folder / "unbroken", None)
    print(f"unbroken copy: {'passes' if code == 0 else 'FAILS'}", flush=True)
    missed = code != 0
    for number, (name, change) in enumerate(VARIANTS.items()):
        code, names = noticed_by(plugin_root, work_folder / f"variant{number}", change)
        print(f"{name}: {'noticed by ' + ', '.join(names) if code else 'NOT NOTICED'}", flush=True)
        missed |= code == 0
    return int(missed)


if __name__ == "__main__":
    sys.exit(main())
