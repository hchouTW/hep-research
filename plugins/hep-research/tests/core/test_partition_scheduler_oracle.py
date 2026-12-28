"""Oracles for sci-fix ROBUST-CAMPAIGN through campaign.submit() and engine.merge(), which are older than the fix.
A scripted scheduler keeps its own list of accepted jobs; nothing reaches a real scheduler."""
import collections
import itertools
import math
import tempfile
import unittest
from pathlib import Path

from core.partition import campaign as cp
from core.partition import engine
from tests.core.partition_helpers import ScriptedExecutor, make_campaign

CONFIG = {"max_attempts": 2, "resources": {"time": "00:10:00"}}


class Killed(BaseException):
    """Stands in for a kill of the submitting process."""


class CountingScheduler(ScriptedExecutor):
    """Accepts jobs one by one into its own list; the client is killed after `survives` accepted jobs (None: never)."""

    def __init__(self, survives=None):
        super().__init__({})
        self.survives, self.accepted = survives, []

    def submit(self, plan):
        for row in plan["rows"]:
            if len(self.accepted) == self.survives:
                raise Killed()
            self.accepted.append(row["chunk_id"])
        if self.survives is not None:
            raise Killed()
        return super().submit(plan)


class SchedulerCountOracle(unittest.TestCase):
    def test_no_chunk_is_sent_to_the_scheduler_twice_after_a_kill(self):
        """Exhaustive over a stated domain: campaigns of 1 to 5 chunks, the submitting process killed after the
        scheduler accepted 0, 1, ... or all of them (20 cases), then the user submits again. The two schedulers' own
        lists give the number of jobs per chunk. A chunk may run at most once, whatever the campaign recorded."""
        for chunks in range(1, 6):
            for survives in range(chunks + 1):
                with self.subTest(chunks=chunks, accepted=survives), tempfile.TemporaryDirectory() as td:
                    cdir, _, _ = make_campaign(Path(td), chunks, 1)
                    first, second = CountingScheduler(survives), CountingScheduler()
                    with self.assertRaises(Killed):
                        cp.submit(cdir, first, CONFIG, approved=True)
                    self.assertEqual(len(first.accepted), survives)
                    try:
                        cp.submit(cdir, second, CONFIG, approved=True)
                    except cp.CampaignError:
                        pass  # refusing the second submit is a right answer; sending a chunk again is not
                    sent = collections.Counter(first.accepted + second.accepted)
                    self.assertEqual({c: n for c, n in sent.items() if n > 1}, {}, "chunks sent more than once")

    def test_a_merge_is_the_sum_of_finite_numbers_or_nothing(self):
        """Exhaustive over a stated domain: all 16 two-chunk results drawn from 2, 0.5, NaN and infinity, and
        the text '3' twice (text beside a number raised a TypeError before the fix, no silent result). The expected sum is math.fsum when both are finite numbers; any other set has no sum, so the merge
        must give no merged value."""
        for results in [*itertools.product((2, 0.5, math.nan, math.inf), repeat=2), ("3", "3")]:
            valid = all(not isinstance(r, str) and math.isfinite(r) for r in results)
            with self.subTest(results=results), tempfile.TemporaryDirectory() as td:
                manifest = engine.make_manifest("oracle", 2, 1, 1)
                feed = iter(results)
                engine.run(manifest, td, lambda chunk: {"x": next(feed)})
                merged = engine.merge(manifest, td)["merged"]
                self.assertEqual(merged, {"x": math.fsum(results)} if valid else None)


if __name__ == "__main__":
    unittest.main()
