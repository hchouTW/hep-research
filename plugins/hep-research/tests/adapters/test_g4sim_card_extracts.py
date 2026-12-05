"""The S6 and S7 cases gates (adapters/geant4/assets/g4sim_cases_gate_s6.py, _s7.py) read their task card's tolerance
table from a verbatim extract shipped next to them (g4sim_cases_s6.card_rows.json, _s7), because the registered cards
under docs/dev/ are not in the upload package. The extract must stay equal to the card in force: its SHA-256 is the
card's and the card's latest registration in docs/dev/geant4-architecture/g4sim-task-registry.json, its table is the
card's table line by line, and the gate's card_rows() gives the same rows from it as from the card text. A later
registration of either card fails here until the extract is regenerated."""
import hashlib
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

PLUGIN = Path(__file__).resolve().parents[2]
ASSETS = PLUGIN / "adapters/geant4/assets"
ARCH = PLUGIN / "docs/dev/geant4-architecture"
CARDS = {"s6": "| Case | Level | Quantity |", "s7": "| Case | Level | Quantity | Reference | Tolerance |"}


def load_gate(phase: str):
    path = ASSETS / f"g4sim_cases_gate_{phase}.py"
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class CardExtracts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry = json.loads((ARCH / "g4sim-task-registry.json").read_text(encoding="utf-8"))["registrations"]

    def extract(self, phase: str) -> dict:
        return json.loads((ASSETS / f"g4sim_cases_{phase}.card_rows.json").read_text(encoding="utf-8"))

    def test_extract_names_the_card_in_force(self):
        for phase in CARDS:
            with self.subTest(phase=phase):
                ex = self.extract(phase)
                self.assertEqual(ex["schema"], "g4sim-card-rows/1")
                self.assertEqual(ex["card"], f"g4sim-tasks/{phase.upper()}.md")
                card = (ARCH / ex["card"]).read_bytes()
                latest = [e for e in self.registry if e["card"] == ex["card"]][-1]
                self.assertEqual(hashlib.sha256(card).hexdigest(), ex["card_sha256"])
                self.assertEqual(latest["sha256"], ex["card_sha256"])
                self.assertEqual(latest["registered_at"], ex["registered_at"])

    def test_table_is_the_cards_table_verbatim(self):
        for phase, header in CARDS.items():
            with self.subTest(phase=phase):
                ex = self.extract(phase)
                lines = (ARCH / ex["card"]).read_text(encoding="utf-8").splitlines()
                start = next(i for i, line in enumerate(lines) if line.startswith(header))
                end = start
                while end < len(lines) and lines[end].startswith("|"):
                    end += 1
                self.assertEqual(ex["table"], lines[start:end])
                self.assertGreater(len(ex["table"]), 2)

    def test_card_rows_from_the_extract_equal_those_from_the_card(self):
        for phase in CARDS:
            with self.subTest(phase=phase):
                gate = load_gate(phase)
                from_extract = gate.card_rows()
                card = ARCH / self.extract(phase)["card"]
                with tempfile.TemporaryDirectory() as td:
                    whole = Path(td) / "card.json"  # the whole card as the "table": card_rows() then parses the card text
                    whole.write_text(json.dumps({"table": card.read_text(encoding="utf-8").splitlines()}), encoding="utf-8")
                    with mock.patch.object(gate, "CARD_ROWS", whole):
                        from_card = gate.card_rows()
                self.assertEqual(from_extract, from_card)
                self.assertTrue(from_extract)


if __name__ == "__main__":
    unittest.main()
