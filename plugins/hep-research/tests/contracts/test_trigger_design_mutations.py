"""Every node of the valid trigger-design fixtures mutated four ways, one at a time (tests/contracts/mutations.py): the validator reports and never raises.

The other artifacts are mutated in test_robustness.py. These fixtures are large, so they have modules of their own: the ones about rates and prescale
columns are in test_trigger_design_mutations_rates.py, all others here. The comparison gate is not run on the mutations: it validates a design again and
refuses it by its type, which is tested once for each fixture."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from contracts.comparison import gate as gate_cli  # noqa: E402
from contracts.validate import validate_artifact  # noqa: E402
from tests.contracts.mutations import single_mutations  # noqa: E402

VALID = ROOT / "contracts" / "fixtures" / "artifacts" / "valid"
FIXTURES = sorted(VALID.glob("trigger_design*.json"))
RATES = [p for p in FIXTURES if any(word in p.stem for word in ("raw_bits", "coincidence_veto", "incremental", "sized_by_column"))]


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def mutate_all(case: unittest.TestCase, fixtures: list) -> None:
    """Fails with the fixture and the mutation that raise."""
    for path in fixtures:
        count = 0
        for what, mutated in single_mutations(load(path)):
            count += 1
            try:
                validate_artifact(mutated)
            except Exception as exc:  # noqa: BLE001 - the point is to report any exception with its input
                case.fail(f"{path.name}: {what}: {type(exc).__name__}: {exc}")
        case.assertGreater(count, 1000, path.name)


class TriggerDesignMutations(unittest.TestCase):
    def test_every_single_mutation(self):
        self.assertGreater(len(RATES), 0)
        mutate_all(self, [p for p in FIXTURES if p not in RATES])

    def test_the_comparison_gate_refuses_a_design_by_its_type(self):
        measured = load(VALID / "dataset_record.json")
        for path in FIXTURES:
            for pair in ((load(path), measured), (load(VALID / "prediction.json"), load(path))):
                result = gate_cli.check(*pair, {})
                self.assertEqual((result["status"], {f["code"] for f in result["findings"]}), ("refused", {"gate.wrong_artifact_type"}), path.name)


if __name__ == "__main__":
    unittest.main()
