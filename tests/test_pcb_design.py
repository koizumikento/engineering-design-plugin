import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / "skills/pcb-design/scripts/board_check.py"
spec = importlib.util.spec_from_file_location("board_check", SCRIPT)
pcb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pcb)


class BoardTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.board = self.root / "test.kicad_pcb"
        self.board.write_text("(kicad_pcb)")
        self.board.with_suffix(".kicad_pro").write_text("{}")
        self.sch = self.board.with_suffix(".kicad_sch")
        self.sch.write_text('(kicad_sch (version 20231120)(generator "eeschema")(lib_symbols))')
        self.drc = dict(source=self.board.name, violations=[], unconnected_items=[], schematic_parity=[])
        self.erc = dict(source=self.sch.name, sheets=[{"violations": []}])
        self.out = self.root / "check"
        self.out.mkdir()

    def run_check(self, export=True, rc=0):
        def cli(cmd, **kwargs):
            if cmd[2] == "drc":
                self.assertEqual("--schematic-parity" in cmd, self.sch.exists())
                Path(cmd[cmd.index("-o") + 1]).write_text(json.dumps(self.drc))
            if cmd[2] == "erc":
                Path(cmd[cmd.index("-o") + 1]).write_text(json.dumps(self.erc))
            return subprocess.CompletedProcess(cmd, rc)

        report = {}
        with patch.object(subprocess, "check_output", return_value="10.0.8"), \
                patch.object(subprocess, "run", side_effect=cli):
            code = pcb.run(self.board, self.out, export, report)
        return code, report

    def test_findings_even_if_exit_zero(self):
        for key in ("violations", "unconnected_items", "schematic_parity"):
            with self.subTest(key=key):
                self.drc[key] = [{"severity": "warning"}]
                code, report = self.run_check()
                self.assertEqual((code, report["status"], len(report["commands"])), (2, "FINDINGS", 1))
                self.drc[key] = []
        self.assertEqual(self.run_check(rc=5)[0], 2)

    def test_missing_inputs_block_export_only(self):
        self.sch.unlink()
        self.assertEqual(self.run_check()[0], 2)
        code, report = self.run_check(export=False)
        self.assertEqual((code, report["parity"]), (0, "NOT_EVALUATED"))

    def test_malformed_or_incomplete_output(self):
        with self.assertRaisesRegex(ValueError, "Gerber job"):
            self.run_check()
        self.assertFalse((self.out / "candidate").exists())
        del self.drc["unconnected_items"]
        with self.assertRaises(KeyError):
            self.run_check()
        with self.assertRaises(RuntimeError):
            self.run_check(rc=1)

    def test_erc_on_other_sheet_stops_export(self):
        self.erc["sheets"].append({"violations": [{"severity": "error"}]})
        code, report = self.run_check()
        self.assertEqual((code, report["counts"]["erc"], len(report["commands"])), (2, 1, 2))
        self.assertFalse((self.out / "candidate").exists())
        self.erc["sheets"] = []
        with self.assertRaisesRegex(ValueError, "ERC report"):
            self.run_check()

    def test_previous_output_preserved(self):
        sentinel = self.out / "report.json"
        sentinel.write_text("old")
        result = subprocess.run([sys.executable, str(SCRIPT), str(self.board), "-o", str(self.out)],
                                capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(sentinel.read_text(), "old")

    def test_inventory_and_truncated_files(self):
        rows = []
        for i, function in enumerate(sorted(pcb.FUNCTIONS)):
            layer = self.out / f"{i}.gbr"
            rows.append({"FileFunction": function, "Path": layer.name})
            tag = function.replace("SolderMask", "Soldermask").replace("Profile", "Profile,NP")
            layer.write_text(f"%TF.FileFunction,{tag}*%\nM02*")
        job = self.out / "board.gbrjob"
        data = {"GeneralSpecs": {"LayerNumber": 2}, "FilesAttributes": rows}
        job.write_text(json.dumps(data))
        drill = self.out / "board.drl"
        drill.write_text("M48\nMETRIC\nX10Y10\nM30")
        self.assertEqual(len(pcb.verify_plots(self.out)), 9)
        drill.write_text("M48\nMETRIC\nM30")
        with self.assertRaisesRegex(ValueError, "drill"):
            pcb.verify_plots(self.out)
        layer.write_text("M02*")
        with self.assertRaisesRegex(ValueError, "mismatched"):
            pcb.verify_plots(self.out)
        data["GeneralSpecs"]["LayerNumber"] = 4
        job.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, "two copper"):
            pcb.verify_plots(self.out)

    @unittest.skipUnless(shutil.which("kicad-cli"), "Optional KiCad 10 smoke test")
    def test_real_kicad(self):
        if not subprocess.check_output(["kicad-cli", "version"], text=True).startswith("10."):
            self.skipTest("Requires KiCad 10")
        fixture = Path(__file__).parent / "fixtures/two-layer.kicad_pcb"
        shutil.copyfile(fixture, self.board)
        report = {}
        self.assertEqual(pcb.run(self.board, self.out, True, report), 0)
        self.assertEqual(report["status"], "REVIEW_REQUIRED")
        self.assertEqual(report["files"], pcb.verify_plots(self.out / "candidate"))
        self.assertEqual(fixture.read_bytes(), self.board.read_bytes())
