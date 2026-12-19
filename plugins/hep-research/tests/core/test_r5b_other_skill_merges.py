"""hep-statistics R5b: the two other-skill merges the user approved on 2026-12-18 (Q-R5b-1, D2 and D3).

D2: hep-ml train_bdt.py asimov_z calls core/stats/_poisson.py asimov_q0_counting. Golden test: the function as it was
before the merge (FORK b73d9d431, copied verbatim) gives the same float bit for bit (repr equality) on a grid that
includes zero, negative, tiny and huge s and b.
D3: hep-detector charge_confusion_rate.py calls the public names log_likelihood_barlow_beeston, nelder_mead,
fit_yields_full and hessian_cov of core/stats/template_fit.py instead of the private _ll_bb, _nelder_mead,
_fit_yields_full and _hessian_cov. The public names are the same function objects (no wrapper), so its results cannot
change (its other private calls, _diagnostics and _load, were not part of D3); tests/skills/hep_detector/
test_charge_confusion_rate.py runs the script itself. Loading train_bdt.py needs whatever it imports at module level.
"""
import importlib.util
import math
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
TRAIN_BDT = ROOT / "skills" / "hep-ml" / "scripts" / "train_bdt.py"
PUBLIC = {"log_likelihood_barlow_beeston": "_ll_bb", "nelder_mead": "_nelder_mead",
          "fit_yields_full": "_fit_yields_full", "hessian_cov": "_hessian_cov"}
CHARGE_CONFUSION = ROOT / "skills" / "hep-detector" / "scripts" / "charge_confusion_rate.py"


def old_train_bdt_asimov_z(s, b):
    if s <= 0 or b <= 0:
        return 0.0
    return math.sqrt(max(2.0 * ((s + b) * math.log1p(s / b) - s), 0.0))


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TrainBdtAsimov(unittest.TestCase):
    def test_unchanged_bit_for_bit(self):
        tb = _load(TRAIN_BDT, "train_bdt_r5b_golden")
        vals = [0, 0.0, -1.0, 1e-300, 1e-12, 1e-7, 0.3, 1, 7, 47.5, 1e3, 1e6, 3e9]
        for s in vals:
            for b in vals:
                self.assertEqual(repr(tb.asimov_z(s, b)), repr(old_train_bdt_asimov_z(s, b)), (s, b))
        self.assertEqual(tb.asimov_z(float(10), float(100)), old_train_bdt_asimov_z(10.0, 100.0))


class ChargeConfusionPublicNames(unittest.TestCase):
    def test_public_names_are_the_private_functions(self):
        from core.stats import template_fit as tf
        for public, private in PUBLIC.items():
            self.assertIs(getattr(tf, public), getattr(tf, private), public)

    def test_script_uses_only_the_public_names(self):
        text = CHARGE_CONFUSION.read_text(encoding="utf-8")
        code = "\n".join(line.split("#", 1)[0] for line in text.splitlines())
        # the four merged names only; _diagnostics and _load stay private calls (outside the approved D3, R5b record)
        self.assertEqual(sorted(set(re.findall(r"template_fit\._[a-z]\w*", code))),
                         ["template_fit._diagnostics", "template_fit._load"])
        for public in PUBLIC:
            self.assertIn(f"template_fit.{public}(", code)


if __name__ == "__main__":
    unittest.main()
