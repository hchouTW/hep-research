"""Fast tier of the INF-1 study scripts (docs/dev/hep-statistics-plan/studies/INF-1, task spec Part A A9.6): at
small N, the count schema, determinism, and two partial runs merging to the one-run result; the verdict functions on
synthetic counts. The preregistrations are read, never written."""
import copy
import importlib
import json
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
STUDY = ROOT / "docs" / "dev" / "hep-statistics-plan" / "studies" / "INF-1"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(STUDY))


STUDIES = ("toy_cls_agreement", "boundary_coverage", "nuisance_grid_coverage", "pyhf_toy_cls")
SEED_KEYS = {"seed", "inner_seed", "supersedes", "seed_disjointness"}
SEED_RANGE = range(202614000, 202616000)   # INF-1's seed bases, disjoint from the other packages' studies


def prereg(name: str, superseded: bool = False) -> dict:
    """The current preregistration <name>2.prereg.json; <name>.prereg.json (2026-12-08) is superseded, never run."""
    return json.loads((STUDY / f"{name}{'' if superseded else '2'}.prereg.json").read_text(encoding="utf-8"))


def seed_bases(name: str, p: dict) -> set:
    """Every base integer the study passes to toy_ensemble.toy_seed (the study scripts' derivations)."""
    if "comparisons" in p:
        return {p["seed"] + 100 * c + off for c in range(1, len(p["comparisons"]) + 1)
                for off in p["seed_offsets"].values()}
    return {p[k] + c for k in ("seed", "inner_seed") for c in range(len(p["configurations"]))}


def merge(a: dict, b: dict) -> dict:
    return {k: a[k] + b[k] for k in a}


class ToyClsAgreementStudyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importlib.import_module("toy_cls_agreement")
        p = prereg("toy_cls_agreement")
        small = copy.deepcopy(p)
        small["comparisons"] = [c for c in p["comparisons"] if c["id"] in ("c01", "c06")]
        small["n_toys"] = small["items"] = 4
        cls.prereg, cls.small = p, small

    def test_prereg_follows_the_r1_rule(self):
        p = self.prereg
        self.assertEqual(p["m"], len(p["comparisons"]))
        self.assertGreaterEqual(p["n_toys"], max(c["pilot"]["n_required"] for c in p["comparisons"]))
        self.assertEqual(p["n_toys"] % p["chunk_size"], 0)

    def test_partial_runs_merge_to_the_whole_and_repeat(self):
        whole = self.mod.run(self.small, 0, 4)
        self.assertEqual(set(whole), set(self.mod.all_keys(self.small)))
        self.assertEqual(merge(self.mod.run(self.small, 0, 2), self.mod.run(self.small, 2, 4)), whole)
        self.assertEqual(whole, self.mod.run(self.small, 0, 4))
        for c in self.small["comparisons"]:
            for impl in ("new", "old"):
                for ens in ("sb", "b"):
                    k = lambda w: whole[self.mod.key(c["id"], impl, ens, w)]  # noqa: E731
                    self.assertEqual(k("n") + k("failed"), 4)
                    self.assertLessEqual(k("k"), k("n"))
        self.assertFalse([k for k in whole if any(w in k for w in ("seed", "mean", "median"))])

    def test_verdict_on_synthetic_counts(self):
        p = copy.deepcopy(self.small)
        p["n_toys"] = 100000
        counts = dict.fromkeys(self.mod.all_keys(p), 0)
        for c in p["comparisons"]:
            for impl in ("new", "old"):
                counts[self.mod.key(c["id"], impl, "sb", "n")] = counts[self.mod.key(c["id"], impl, "b", "n")] = 100000
                counts[self.mod.key(c["id"], impl, "sb", "k")] = 20000
                counts[self.mod.key(c["id"], impl, "b", "k")] = 80000
        self.assertEqual(self.mod.verdict(p, {"merged": counts})["verdict"], "pass")
        counts[self.mod.key("c01", "new", "sb", "k")] = 22000
        self.assertEqual(self.mod.verdict(p, counts)["verdict"], "fail")
        counts[self.mod.key("c01", "new", "sb", "n")] = 99999
        self.assertEqual(self.mod.verdict(p, counts)["verdict"], "inconclusive")


class CoverageStudyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importlib.import_module("neyman_coverage_common")

    def small(self, name):
        p = copy.deepcopy(prereg(name))
        p["configurations"] = p["configurations"][:2]
        p["toys_per_configuration"], p["inner_toys"] = 2, 30
        p["items"] = 4
        return p

    def test_prereg_follows_the_coverage_pattern(self):
        for name in ("boundary_coverage", "nuisance_grid_coverage"):
            p = prereg(name)
            need = self.mod.toy_count(p["m"], p["cls"])
            self.assertEqual(p["m"], len(p["configurations"]) * len(p["orderings"]) * len(p["cls"]), name)
            self.assertGreaterEqual(p["toys_per_configuration"], need["n"], name)
            self.assertEqual(p["items"], p["toys_per_configuration"] * len(p["configurations"]), name)
            self.assertIn(-2.0, [c["theta_true"] for c in p["configurations"]], name)
            self.assertIn(2.0, [c["theta_true"] for c in p["configurations"]], name)

    def test_partial_runs_merge_to_the_whole_and_repeat(self):
        p = self.small("boundary_coverage")
        whole = self.mod.run(p, 0, 4)
        self.assertEqual(set(whole), set(self.mod.all_keys(p)))
        self.assertEqual(merge(self.mod.run(p, 0, 1), self.mod.run(p, 1, 4)), whole)
        self.assertEqual(whole, self.mod.run(p, 0, 4))
        for c in p["configurations"]:
            self.assertEqual(whole[f"{c['name']}_toys"], 2)

    def test_verdict_on_synthetic_counts(self):
        p = self.small("nuisance_grid_coverage")
        counts = dict.fromkeys(self.mod.all_keys(p), 0)
        for c in p["configurations"]:
            counts[f"{c['name']}_toys"] = 2
            for o in p["orderings"]:
                for cl in p["cls"]:
                    counts[f"{c['name']}_{o}_{self.mod.cl_tag(cl)}_covered"] = 2
        self.assertEqual(self.mod.verdict(p, counts)["verdict"], "pass")
        counts[f"{p['configurations'][0]['name']}_upper_cl95_covered"] = 1
        self.assertEqual(self.mod.verdict(p, counts)["verdict"], "fail")
        first = p["configurations"][0]["name"]
        counts[f"{first}_toys"] = 1
        for key in counts:
            if key.startswith(f"{first}_") and key.endswith("_covered"):
                counts[key] = 1
        self.assertEqual(self.mod.verdict(p, counts)["verdict"], "inconclusive")


class PyhfToyClsStudyTests(unittest.TestCase):
    """The pyhf/RooStats study is preregistered and not run in INF-1 (no pyhf, no ROOT): its prereg and verdict."""

    @classmethod
    def setUpClass(cls):
        cls.mod = importlib.import_module("pyhf_toy_cls")
        cls.prereg = prereg("pyhf_toy_cls")

    def test_prereg_and_keys(self):
        p = self.prereg
        self.assertEqual(p["m"], len(p["comparisons"]))
        self.assertEqual({tuple(c["pair"]) for c in p["comparisons"]}, set(self.mod.PAIRS))
        self.assertEqual(len(self.mod.all_keys(p)), len(set(self.mod.all_keys(p))))

    def test_verdict_on_synthetic_counts(self):
        p = copy.deepcopy(self.prereg)
        p["n_toys"] = 100000
        counts = dict.fromkeys(self.mod.all_keys(p), 0)
        for c in p["comparisons"]:
            for impl in c["pair"]:
                for ens, k in (("sb", 20000), ("b", 80000)):
                    counts[self.mod.key(c["id"], impl, ens, "n")] = 100000
                    counts[self.mod.key(c["id"], impl, ens, "k")] = k
        self.assertEqual(self.mod.verdict(p, counts)["verdict"], "pass")
        c0 = p["comparisons"][0]
        counts[self.mod.key(c0["id"], c0["pair"][1], "sb", "k")] = 23000
        self.assertEqual(self.mod.verdict(p, counts)["verdict"], "fail")

    def test_run_needs_pyhf(self):
        try:
            import pyhf  # noqa: F401
        except ImportError:
            self.skipTest("pyhf not installed (the study runs where pyhf and ROOT exist)")
        small = copy.deepcopy(self.prereg)
        small["comparisons"] = [c for c in small["comparisons"] if c["pair"][1] == "core"][:1]
        small["n_toys"] = small["items"] = 2
        whole = self.mod.run(small, 0, 2)
        self.assertEqual(merge(self.mod.run(small, 0, 1), self.mod.run(small, 1, 2)), whole)


class SupersededPreregTests(unittest.TestCase):
    """The new preregistrations change only the seed bases of the superseded ones (user ruling A4 #5, 2026-12-08)."""

    def test_only_the_seeds_changed(self):
        for name in STUDIES:
            old, current = prereg(name, superseded=True), prereg(name)
            changed = {k for k in set(old) | set(current) if old.get(k) != current.get(k)}
            self.assertLessEqual(changed, SEED_KEYS, name)
            self.assertNotEqual(old["seed"], current["seed"], name)
            self.assertIn(f"{name}.prereg.json", current["supersedes"], name)

    def test_seed_bases_are_disjoint_and_in_the_inf1_range(self):
        seen = {}
        for name in STUDIES:
            bases = seed_bases(name, prereg(name))
            self.assertLessEqual(bases, set(SEED_RANGE), name)
            for other, b in seen.items():
                self.assertFalse(bases & b, (name, other))
            seen[name] = bases


if __name__ == "__main__":
    unittest.main()
