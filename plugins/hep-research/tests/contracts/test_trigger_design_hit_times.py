"""What TD0 and TD1 of trigger-design/1 conclude from a coincidence or a veto, against enumerated hit times: each channel has one hit at one of a few
times, or none, with a height; for the vetoes also two hits. The truth is computed here, with no function of contracts/trigger_design.py."""
from __future__ import annotations

import itertools
import math
import random
import sys
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from contracts.trigger_design import RegionPair, accepts_nothing, node_region, objects_of, with_origin  # noqa: E402

CHANNELS = ("a", "b", "c")
TIMES = tuple(0.5 * i for i in range(9))             # half the step of the windows, so that hits can lie between two of them
HEIGHTS = (1.0, 2.0)
HITS = [None, *itertools.product(TIMES, HEIGHTS)]
SPARSE = tuple(itertools.product((0.0, 1.5, 3.0), HEIGHTS))
PAIRS = [(), *itertools.combinations(SPARSE, 1), *itertools.combinations(SPARSE, 2)]


def fires(node: dict, hits: dict) -> bool:
    """At least k of the named channels have a hit above their height within the window; without a window, in the event."""
    if "veto" in node and fires(node["veto"], hits):
        return False
    least = {t["variable"]: t["value"] for t in node["terms"]} if "terms" in node else dict.fromkeys(CHANNELS, 0.0)
    times = {name: [t for t, height in hits[name] if height >= limit] for name, limit in least.items()}
    window = node.get("window_s", math.inf)
    return any(sum(any(start <= t <= start + window for t in own) for own in times.values()) >= node["k"] for start in itertools.chain(*times.values()))


def coincidence(rng: random.Random, named: bool, most: int = 3) -> dict:
    window = float(rng.choice((1, 2, 3, 4)))
    if not named:                                         # a count of all channels, whatever their heights are
        return {"op": "k-of-n", "k": rng.randint(1, 3), "n": 3, "window_s": window, "cut_variables": ["layer"]}
    chosen = rng.sample(CHANNELS, rng.randint(2, most))
    return {"op": "k-of-n", "k": rng.randint(2, len(chosen)), "n": len(chosen), "window_s": window, "terms": [
        {"op": "threshold", "variable": name, "comparison": ">=", "value": rng.choice(HEIGHTS), "unit": "mV"} for name in sorted(chosen)]}


def region(node: dict) -> list:
    return node_region(with_origin(node, {"class": "event"}), "path", objects_of(node))


class HitTimes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.events = [dict(zip(CHANNELS, ((hit,) if hit else () for hit in chosen))) for chosen in itertools.product(HITS, repeat=len(CHANNELS))]
        cls.repeated = [dict(zip(CHANNELS, chosen)) for chosen in itertools.product(PAIRS, repeat=len(CHANNELS))]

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
        """A path that is said to accept nothing accepts no event, and one with a veto on the whole event that accepts nothing is found. A veto with
        a window of its own gets no answer: the design does not say when it looks."""
        rng, seen = random.Random(43), Counter()
        for _ in range(250):
            named = rng.random() < 0.7
            node = dict(coincidence(rng, named), veto=coincidence(rng, named))
            timed = rng.random() < 0.2
            if not timed:
                del node["veto"]["window_s"]
            truth = not any(fires(node, hits) for hits in itertools.chain(self.events, self.repeated))
            found = all(accepts_nothing(box, objects_of(node)) for box in region(node))
            seen[timed, truth, found] += 1
            with self.subTest(node=node):
                self.assertIs(found, truth and not timed)
        self.assertGreater(min(seen[False, True, True], seen[False, False, False], seen[True, True, False]), 10, seen)


if __name__ == "__main__":
    unittest.main()
