import importlib.util
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts.cad_runner import evaluate_expectations
from scripts import integration_checker as fit


class QualityTests(unittest.TestCase):
    def test_invalid_expectations(self):
        inspection = {"components": [{"label": "part"}] * 2, "topology": {"solids": 2}}
        for contract in (
            {"toplogy": {}}, {"topology": {"typo": None}}, {"tolerance_mm": float("nan")},
            {"tolerance_mm": 0.1}, {"components": {"part": {}}},
            {"components": {"other": {"positon": {}}}},
        ):
            with self.subTest(contract=contract), self.assertRaises(ValueError):
                evaluate_expectations(inspection, contract)

    def test_units_and_partial_data(self):
        self.assertEqual(fit.parse_dimensions("30 × 10 mm", 2), (30, 10))
        for text in ("2 x 4 in", "2 x 4 ±1 mm", "2 x 4 x 6"):
            self.assertEqual(fit.parse_dimensions(text, 2), (None, None))
        self.assertIsNone(fit.parse_scalar("0.02 in"))
        self.assertEqual(fit.parse_points("(1, 2), unknown"), [])

    def test_invalid_geometry(self):
        board = fit.PCBSpec(10, 10, 1.6, [(0, 0)], max_component_height=1)
        box = fit.EnclosureSpec(20, 20, 10, [(0, 0)], 2)
        for value in (float("nan"), -1, float("inf")):
            for check in (fit.check_pcb_clearance, fit.check_height_clearance, fit.check_mounting_holes):
                self.assertEqual(check(board, box, value).status, "ERROR")
        board.width = 0
        board.thickness = -1
        self.assertEqual(fit.check_pcb_clearance(board, box, 1).status, "ERROR")
        self.assertEqual(fit.check_height_clearance(board, box, 1).status, "ERROR")

    def test_mounting_order(self):
        board = fit.PCBSpec(mounting_holes=[(1, 0), (0, 0)])
        box = fit.EnclosureSpec(boss_positions=[(0.5, 0), (2, 0)])
        for _ in range(2):
            self.assertEqual(fit.check_mounting_holes(board, box, 1).status, "CONDITIONAL")
            self.assertEqual(fit.check_mounting_holes(board, box, 0.9).status, "FAIL")
            board.mounting_holes.reverse()
        box.boss_positions = [(0, 0)] * 2
        self.assertEqual(fit.check_mounting_holes(board, box, 1).status, "ERROR")

    def test_kicad_from_cli(self):
        script = Path(__file__).resolve().parents[1] / "skills/circuit-design/scripts/kicad_env.py"
        spec = importlib.util.spec_from_file_location("kicad_env", script)
        env = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(env)
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, {"USERPROFILE": temp, "HOME": temp}, clear=True):
            root = Path(temp).resolve() / "10.0"
            support = root / "share/kicad"
            (support / "symbols").mkdir(parents=True)
            with patch.object(env.shutil, "which", return_value=str(root / "bin/kicad-cli.exe")):
                self.assertEqual(env.find_kicad_shared_support(10), support)
