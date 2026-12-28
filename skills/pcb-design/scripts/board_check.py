"""KiCad 10 DRC and conservative two-layer plot staging. Run on a project copy."""

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

LAYERS = "F.Cu,B.Cu,F.Mask,B.Mask,F.Silkscreen,B.Silkscreen,Edge.Cuts"
FUNCTIONS = {
    "Copper,L1,Top", "Copper,L2,Bot", "SolderMask,Top", "SolderMask,Bot",
    "Legend,Top", "Legend,Bot", "Profile",
}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_plots(folder):
    jobs = list(folder.glob("*.gbrjob"))
    if len(jobs) != 1:
        raise ValueError("Expected one Gerber job")
    job = json.loads(jobs[0].read_text(encoding="utf-8"))
    if job["GeneralSpecs"]["LayerNumber"] != 2:
        raise ValueError("Preset requires exactly two copper layers")
    records = job["FilesAttributes"]
    files = {p.name: p for p in folder.glob("*.gbr")}
    if (len(files) != len(FUNCTIONS) or len(records) != len(files)
            or {row["Path"] for row in records} != set(files)
            or {row["FileFunction"] for row in records} != FUNCTIONS):
        raise ValueError("Incomplete or unexpected Gerber layer inventory")
    for row in records:
        data = files[row["Path"]].read_text(encoding="utf-8")
        # KiCad uses SolderMask in the job but Soldermask in X2, and qualifies Profile.
        function = row["FileFunction"].replace("SolderMask", "Soldermask")
        if function == "Profile":
            function = "Profile,NP"
        if f"%TF.FileFunction,{function}*%" not in data or not data.rstrip().endswith("M02*"):
            raise ValueError(f"Invalid or mismatched Gerber: {row['Path']}")
    drills = list(folder.glob("*.drl"))
    if not drills:
        raise ValueError("Missing Excellon output")
    for path in drills:
        data = path.read_text(encoding="utf-8")
        if (not data.startswith("M48") or "METRIC" not in data or not data.rstrip().endswith("M30")
                or not re.search(r"^X[-.\d]+Y[-.\d]+", data, re.M)):
            raise ValueError(f"Expected metric drill hits: {path.name}")
    return {p.name: digest(p) for p in sorted(folder.iterdir())}


def run(board, out, export, report):
    if board.suffix != ".kicad_pcb" or not board.is_file():
        raise ValueError("Expected an existing .kicad_pcb")
    schematic = board.with_suffix(".kicad_sch")
    project = board.with_suffix(".kicad_pro")
    inputs = [board, schematic, project, board.with_suffix(".kicad_dru")]
    hashes = {p.name: digest(p) for p in inputs if p.is_file()}
    report.update(inputs=hashes, parity="NOT_EVALUATED", commands=[])
    version = subprocess.check_output(["kicad-cli", "version"], text=True, timeout=30).strip()
    report["version"] = version
    if not version.startswith("10."):
        raise ValueError(f"Expected KiCad 10, got {version}")

    def cli(*args, source=board):
        kind = "sch" if source == schematic else "pcb"
        cmd = ["kicad-cli", kind, *map(str, args), str(source)]
        report["commands"].append(cmd)
        return subprocess.run(cmd, check=False, timeout=300).returncode

    drc = out / "drc.json"
    parity = ["--schematic-parity"] if schematic.is_file() else []
    rc = cli("drc", "--format", "json", "--all-track-errors", "--severity-all",
             "--exit-code-violations", "--refill-zones", *parity, "-o", drc)
    if rc not in (0, 5):
        raise RuntimeError(f"DRC command failed ({rc})")
    data = json.loads(drc.read_text(encoding="utf-8"))
    if data["source"] != board.name:
        raise ValueError("Unexpected DRC source")
    keys = ["violations", "unconnected_items"]
    if parity:
        keys.append("schematic_parity")
    if any(not isinstance(data[key], list) for key in keys):
        raise ValueError("Invalid DRC report")
    report["counts"] = {key: len(data[key]) for key in keys}
    report["ignored_checks"] = data.get("ignored_checks", [])
    if parity:
        report["parity"] = "FINDINGS" if data["schematic_parity"] else "CHECKED"
    if rc or any(report["counts"].values()):
        report["status"] = "FINDINGS"
        return 2
    if export and not (parity and project.is_file()):
        report["status"] = "MISSING_PROJECT_OR_SCHEMATIC"
        return 2
    if not export:
        report["status"] = "DRC_CLEAR"
        return 0

    erc = out / "erc.json"
    rc = cli("erc", "--format", "json", "--severity-all", "--exit-code-violations",
             "-o", erc, source=schematic)
    if rc not in (0, 5):
        raise RuntimeError(f"ERC command failed ({rc})")
    data = json.loads(erc.read_text(encoding="utf-8"))
    sheets = data["sheets"]
    if (data["source"] != schematic.name or not isinstance(sheets, list) or not sheets
            or any(not isinstance(sheet["violations"], list) for sheet in sheets)):
        raise ValueError("Invalid ERC report")
    report["erc_ignored_checks"] = data.get("ignored_checks", [])
    count = sum(len(sheet["violations"]) for sheet in sheets)
    report["counts"]["erc"] = count
    if rc or count:
        report["status"] = "FINDINGS"
        return 2

    with TemporaryDirectory(dir=out) as tmp:
        if cli("export", "gerbers", "--no-protel-ext", "--check-zones", "-l", LAYERS, "-o", tmp):
            raise RuntimeError("Gerber export failed")
        if cli("export", "drill", "--excellon-units", "mm", "-o", tmp):
            raise RuntimeError("Drill export failed")
        inventory = verify_plots(Path(tmp))
        if hashes != {p.name: digest(p) for p in inputs if p.is_file()}:
            raise ValueError("Design inputs changed during export")
        Path(tmp).rename(out / "candidate")
        report.update(status="REVIEW_REQUIRED", files=inventory)
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("board", type=Path)
    parser.add_argument("-o", "--output", required=True, type=Path)
    parser.add_argument("--export", action="store_true", help="Stage two-layer plots for review")
    args = parser.parse_args()
    out = args.output.resolve()
    try:
        out.mkdir(parents=True, exist_ok=False)
    except OSError as exc:
        parser.error(f"Use a fresh output directory: {exc}")
    report = {"status": "ERROR"}
    try:
        return run(args.board.resolve(), out, args.export, report)
    except (OSError, RuntimeError, subprocess.SubprocessError, ValueError, KeyError, TypeError) as exc:
        report["error"] = str(exc)
        print(exc, file=sys.stderr)
        return 1
    finally:
        (out / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(report["status"], out / "report.json")


if __name__ == "__main__":
    sys.exit(main())
