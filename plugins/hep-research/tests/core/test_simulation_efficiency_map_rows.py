"""Task g4sim-digi WP6 (D-5, g4sim S7): core/simulation/efficiency_map._row finds a bin's row by its `bin` value when it
is not at its own position. A compact transit skeleton with a missing bin (digitize._transit_document of a job that
holds only the batch's bins, design_g4sim.job_from_documents) was refused with map-bin for every bin above the gap; it
now digitizes, and gives the channel and time rows of g4sim_digi, which finds rows by key. A missing bin still raises
map-bin "not in the map", a duplicated one "appears n times"; complete maps keep the positional path; the lookup memo
holds the list by strong reference and never returns another document's row. Synthetic (the S8 gate fixture B)."""
from __future__ import annotations

import copy
import gc
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "adapters" / "geant4" / "tests" / "g4proto" / "s8_gates"))

import digi_determinism as S8  # noqa: E402
from core.simulation import digitize, efficiency_map as em  # noqa: E402

ASSETS = ROOT / "adapters" / "geant4" / "assets"
COMPILER = shutil.which("g++") or shutil.which("clang++")


def skeleton(bins: list) -> dict:
    return {"form": {"kind": em.FORM, "transit_edges_ns": [0.0, 1.0, 2.0],
                     "bins": [{"bin": b, "transit_counts": [1 + b, 2]} for b in bins]}}


def dropped(job: dict, rows: list, drop: set) -> tuple:
    job = copy.deepcopy(job)
    for b in drop:
        job["efficiencies"].pop(str(b))
        job["timing"]["transit"]["counts"].pop(str(b))
    return job, [r for r in rows if r[2] not in drop]


class Lookup(unittest.TestCase):
    def test_positional_rows_unchanged(self):
        doc = skeleton(list(range(5)))
        for b in range(5):
            self.assertIs(em._row(doc, b), doc["form"]["bins"][b])

    def test_gaps_find_rows_by_bin(self):
        doc = skeleton([1, 2, 4, 7])
        for b in (1, 2, 4, 7):
            self.assertEqual(em._row(doc, b)["bin"], b)
        self.assertEqual(em.transit_ns(doc, 7, 0.5), em.transit_ns(skeleton(list(range(8))), 7, 0.5))

    def test_missing_and_duplicated_bins(self):
        doc = skeleton([1, 2, 4])
        for b in (0, 3, 5, -1):
            with self.assertRaises(em.MapError) as cm:
                em._row(doc, b)
            self.assertEqual((cm.exception.code, str(cm.exception)), ("map-bin", f"bin {b} is not in the map"))
        dup = skeleton([1, 3, 3])
        with self.assertRaises(em.MapError) as cm:
            em._row(dup, 3)
        self.assertEqual(str(cm.exception), "bin 3 appears 2 times in the map")
        at_home = skeleton([0, 1, 1])                     # a duplicate at its own position: that row, as before
        self.assertIs(em._row(at_home, 1), at_home["form"]["bins"][1])

    def test_memo_strong_reference_and_no_foreign_rows(self):
        seen = set()
        for k in range(300):                              # dropped and re-created lists: ids get reused
            bins = [1 + (k % 5), 7 + (k % 3)]
            doc = skeleton(bins)
            seen.add(id(doc["form"]["bins"]))
            for b in bins:
                self.assertIs(em._row(doc, b), next(r for r in doc["form"]["bins"] if r["bin"] == b))
            self.assertIs(em._ROW_MEMO[0], doc["form"]["bins"])
            del doc
            gc.collect()
        doc = skeleton([2, 5])
        em._row(doc, 5)
        doc["form"]["bins"][1]["bin"] = 6                   # changed in place, same list and length
        self.assertEqual(em._row(doc, 6)["bin"], 6)
        with self.assertRaises(em.MapError):
            em._row(doc, 5)
        doc["form"]["bins"].append({"bin": 9, "transit_counts": [1]})   # the length changed
        self.assertEqual(em._row(doc, 9)["bin"], 9)

    def test_a_memo_hit_is_rechecked_and_a_new_length_looks_again(self):
        doc = skeleton([2, 5])
        em._row(doc, 5)                                     # the memo now holds this list
        doc["form"]["bins"][1]["bin"] = 6                   # changed in place: the memo's row for 5 is now bin 6
        with self.assertRaises(em.MapError) as cm:
            em._row(doc, 5)
        self.assertEqual(str(cm.exception), "bin 5 is not in the map")
        doc = skeleton([2, 5])
        em._row(doc, 5)
        doc["form"]["bins"].append({"bin": 5, "transit_counts": [1]})   # a second row of bin 5: the length changed
        with self.assertRaises(em.MapError) as cm:
            em._row(doc, 5)
        self.assertEqual(str(cm.exception), "bin 5 appears 2 times in the map")


def reference(bins: list, b: int):
    """The rule, written here from its definition (task g4sim-digi WP6, A68 D-5), not from efficiency_map: the row at
    position b when its bin is b (a complete map, unchanged); otherwise the one row whose bin is b; map-bin "not in
    the map" when there is none, "appears n times" when there are n > 1. Returns a position or the message."""
    if 0 <= b < len(bins) and bins[b] == b:
        return b
    at = [i for i, value in enumerate(bins) if value == b]
    if not at:
        return f"bin {b} is not in the map"
    return at[0] if len(at) == 1 else f"bin {b} appears {len(at)} times in the map"


class Exhaustive(unittest.TestCase):
    """Every bin list of length 0 to 5 over the values 0..4 (order and repeats included: 3,906 lists) x every query
    -1..6 (8), each asked twice (forward then reverse order): 62,496 lookups, each against reference(). The lists are new objects each time and the queries of one
    list run in a fixed shuffled order, so memo hits, misses and rebuilds all occur."""
    VALUES, LONGEST, QUERIES = range(5), 5, range(-1, 7)

    def test_every_bin_list_and_query(self):
        import itertools
        import random
        order = list(self.QUERIES)
        random.Random(20261205).shuffle(order)
        count = 0
        for n in range(self.LONGEST + 1):
            for bins in itertools.product(self.VALUES, repeat=n):
                doc = skeleton(list(bins))
                for b in order + order[::-1]:
                    want = reference(list(bins), b)
                    if isinstance(want, str):
                        with self.assertRaises(em.MapError) as cm:
                            em._row(doc, b)
                        self.assertEqual((cm.exception.code, str(cm.exception)), ("map-bin", want), (bins, b))
                    else:
                        self.assertIs(em._row(doc, b), doc["form"]["bins"][want], (bins, b))
                    count += 1
        self.assertEqual(count, 3906 * 16)


@unittest.skipIf(COMPILER is None, "no C++ compiler: g4sim_digi is not built")
class AgainstG4simDigi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.folder = Path(cls.tmp.name)
        cls.program = cls.folder / "g4sim_digi"
        subprocess.run([COMPILER, "-O2", "-std=c++17", "-ffp-contract=off", "-I", str(ASSETS / "g4sim_digi"), "-I",
                        str(ASSETS / "g4sim"), str(ASSETS / "g4sim_digi" / "g4sim_digi.cc"), "-o", str(cls.program)],
                       check=True, capture_output=True, timeout=600)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_fixture_b_with_dropped_bins_equals_g4sim_digi(self):
        job0, rows0 = S8.fixture_jobs(1)["B"], S8.fixture_bins(25, 3)
        for drop in (set(), {0}, {0, 3}, {5, 6, 7}):
            job, rows = dropped(job0, rows0, drop)
            channels, times = digitize.digitize(job, rows)
            jp, bp, cp, tp = (self.folder / n for n in ("job.json", "bins.csv", "c.csv", "t.csv"))
            jp.write_text(json.dumps(digitize.job_with_keys(job)), encoding="utf-8")
            S8.write_bins(bp, rows)
            S8.run_program(self.program, jp, bp, cp, tp)
            got = [(int(e), int(v), int(c), int(n), digitize.from_bits(q), None if int(code) == -1 else int(code))
                   for e, v, c, n, q, code in S8.read_csv(cp)]
            self.assertGreater(len(channels), 200, drop)
            self.assertEqual([(e, v, c, n, q.hex(), code) for e, v, c, n, q, code in channels],
                             [(e, v, c, n, q.hex(), code) for e, v, c, n, q, code in got], drop)
            gt = [(int(e), int(v), int(b), int(c), digitize.from_bits(t)) for e, v, b, c, t in S8.read_csv(tp)]
            self.assertEqual([(*r[:4], r[4].hex()) for r in times], [(*r[:4], r[4].hex()) for r in gt], drop)


if __name__ == "__main__":
    unittest.main()
