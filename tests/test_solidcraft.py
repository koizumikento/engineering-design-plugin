import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

SKILL = Path(__file__).resolve().parents[1] / "skills/mechanical-cad"
SCRIPT = SKILL / "scripts/solidcraft_check.py"
spec = importlib.util.spec_from_file_location("solidcraft_check", SCRIPT)
sc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sc)
CLI = os.environ.get("SOLIDCRAFT_CLI") or shutil.which("solidcraft-cli")


class SolidCraftChecks(unittest.TestCase):
    def setUp(self):
        self.box = [[-32, -15, 0], [32, 15, 3]]
        self.native = {
            "body_count": 1,
            "bodies": [{"closed": True, "bbox": dict(zip(("min", "max"), self.box))}],
            "timeline": [],
            "total": {"open_bodies_skipped": 0},
        }

    def test_combined_bounds(self):
        self.native["body_count"] = 2
        self.native["bodies"].append({"closed": True, "bbox": {
            "min": [-2, -4, -5], "max": [2, 4, -1]}})
        self.assertEqual(sc.bounds(self.native), [[-32, -15, -5], [32, 15, 3]])

    def test_open_invalid_and_suppressed(self):
        self.native["total"]["open_bodies_skipped"] = 1
        with self.assertRaises(ValueError):
            sc.bounds(self.native)
        self.native["total"]["open_bodies_skipped"] = 0
        self.native["timeline"] = [dict(error=None, rolled_back=False, warning=None,
                                        suppressed=True, name="Hole")]
        with self.assertRaisesRegex(ValueError, "Hole"):
            sc.bounds(self.native)
        self.native["timeline"] = []
        self.box[0][0] = float("nan")
        with self.assertRaises(ValueError):
            sc.bounds(self.native)

    def test_size_and_translation_checked_separately(self):
        size = [64, 30, 3]
        self.assertTrue(sc.compare(self.box, self.box, size, 0))
        self.assertFalse(sc.compare(self.box, self.box, [60, 30, 3], 0.01))
        moved = [[0, -15, 0], [64, 15, 3]]
        self.assertFalse(sc.compare(self.box, moved, size, 0.01))
        for tol in (-1, float("inf"), float("nan")):
            with self.assertRaises(ValueError):
                sc.compare(self.box, self.box, size, tol)

    def test_reject_existing_output(self):
        with TemporaryDirectory() as temp:
            out = Path(temp) / "report.json"
            out.write_text("keep")
            result = subprocess.run([sys.executable, str(SCRIPT), "input.sc", "-o", temp,
                                     "--size", "64", "30", "3", "--solids", "1",
                                     "--tolerance", "0.01"], capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(out.read_text(), "keep")

    @unittest.skipUnless(CLI, "Optional SolidCraft CLI")
    def test_reference_example_rebuild_and_independent_step(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            reference = (SKILL / "references/solidcraft.md").read_text(encoding="utf-8")
            blocks = reference.split("```json\n")[1:]
            scripts = [block.split("\n```")[0] for block in blocks]
            example, = [s for s in scripts if isinstance(json.loads(s), dict)]
            (root / "plate.json").write_text(example, encoding="utf-8")
            subprocess.run([CLI, "run", "plate.json", "--param-check", "strict", "--save",
                            "plate.sc", "--quiet"], cwd=root, check=True)
            initial = sc.digest(root / "plate.sc")
            subprocess.run([CLI, "run", "--in", "plate.sc", "--param", "plateWidth=64 mm",
                            "--save", "rev-b.sc", "--quiet"], cwd=root, check=True)
            self.assertEqual(initial, sc.digest(root / "plate.sc"))
            for width, expected in ((64, 0), (60, 2)):
                out = root / str(width)
                result = subprocess.run([sys.executable, str(SCRIPT), "rev-b.sc", "--cli", CLI,
                                         "--size", str(width), "30", "3", "--solids", "1",
                                         "--tolerance", "0.01", "-o", str(out)], cwd=root)
                self.assertEqual(result.returncode, expected)
                report = json.loads((out / "report.json").read_text())
                self.assertEqual(report["step_sha256"], sc.digest(out / "model.step"))
                self.assertTrue(report["valid"])
                self.assertEqual(report["step_solids"], 1)
