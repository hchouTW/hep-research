"""What TD0 and TD1 of trigger-design/1 conclude from a coincidence or a veto, against enumerated hit times: each channel has one hit at one of a few
times, or none, with a height. The truth is computed here, with no function of contracts/trigger_design.py."""
from __future__ import annotations

import itertools
import random
import sys
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from contracts.trigger_design import RegionPair, accepts_nothing, node_region, with_origin  # noqa: E402

CHANNELS = ("a", "b", "c")
TIMES = tuple(0.5 * i for i in range(9))             # half the step of the windows, so that hits can lie between two of them
HEIGHTS = (1.0, 2.0)
HITS = [None, *itertools.product(TIMES, HEIGHTS)]


def fires(node: dict, hits: dict) -> bool:
    """At least k of the named channels have a hit above their height within the window."""
    if "veto" in node and fires(node["veto"], hits):
        return False
    if "terms" in node:
        times = [hits[t["variable"]][0] for t in node["terms"] if hits[t["variable"]] and hits[t["variable"]][1] >= t["value"]]
    else:
        times = [hit[0] for hit in hits.values() if hit]
    window = node["window_s"]
    return any(sum(start <= t <= start + window for t in times) >= node["k"] for start in times)


def coincidence(rng: random.Random, named: bool, most: int = 3) -> dict:
    window = float(rng.choice((1, 2, 3, 4)))
    if not named:                                         # a count of all channels, whatever their heights are
        return {"op": "k-of-n", "k": rng.randint(1, 3), "n": 3, "window_s": window, "cut_variables": ["layer"]}
    chosen = rng.sample(CHANNELS, rng.randint(2, most))
    return {"op": "k-of-n", "k": rng.randint(2, len(chosen)), "n": len(chosen), "window_s": window, "terms": [
        {"op": "threshold", "variable": name, "comparison": ">=", "value": rng.choice(HEIGHTS), "unit": "mV"} for name in sorted(chosen)]}


def region(node: dict) -> list:
    return node_region(with_origin(node, {"class": "event"}), "path")


class HitTimes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.events = [dict(zip(CHANNELS, chosen)) for chosen in itertools.product(HITS, repeat=len(CHANNELS))]

    def test_a_coincidence_that_follows_from_another_one(self):
        """What is taken as implied is implied, and all that is implied is found."""
        rng, seen = random.Random(41), Counter()
        for _ in range(250):
            named = rng.random() < 0.7
            strict, loose = coincidence(rng, named), coincidence(rng, named)
            truth = not any(fires(strict, hits) and not fires(loose, hits) for hits in self.events)
            found = RegionPair(region(strict), region(loose)).nested()
            seen[truth, found] += 1
            with self.subTest(strict=strict, loose=loose):
                self.assertFalse(found is True and not truth)
                self.assertFalse(found is False and truth)
                if truth:
                    self.assertIs(found, True)
        self.assertGreater(min(seen[True, True], seen[False, None] + seen[False, False]), 30, seen)

    def test_a_veto_that_rejects_all_that_is_asked_for(self):
        """A path that is said to accept nothing accepts no event; one that accepts nothing is found, unless the veto may look back."""
        rng, seen = random.Random(43), Counter()
        for _ in range(250):
            named = rng.random() < 0.7
            node = dict(coincidence(rng, named), veto=coincidence(rng, named))
            truth = not any(fires(node, hits) for hits in self.events)
            found = all(map(accepts_nothing, region(node)))
            looks_back = node["veto"]["k"] == 1 and (node["k"] == 1 or node["veto"]["window_s"] > node["window_s"])
            seen[truth, found] += 1
            with self.subTest(node=node):
                self.assertFalse(found and not truth)
                if truth and not looks_back:
                    self.assertTrue(found)
        self.assertGreater(min(seen[True, True], seen[False, False]), 30, seen)


if __name__ == "__main__":
    unittest.main()
