"""Reopen a trusted SolidCraft design and independently check a fresh STEP export."""

import argparse
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def bounds(data):
    """Return native world bounds for closed solids only."""
    bodies = data["bodies"]
    if not bodies or data["body_count"] != len(bodies) or data["total"]["open_bodies_skipped"]:
        raise ValueError("Expected a nonempty design containing only closed solids")
    for item in data["timeline"]:
        if item["error"] or item["rolled_back"] or item["warning"] or item["suppressed"]:
            raise ValueError(f"Review timeline feature: {item['name']}")
    for body in bodies:
        box = body["bbox"]
        if body["closed"] is not True or len(box["min"]) != 3 or len(box["max"]) != 3:
            raise ValueError("Missing closed body or 3D bounds")
        for lo, hi in zip(box["min"], box["max"]):
            if not (math.isfinite(lo) and math.isfinite(hi) and lo < hi):
                raise ValueError("Invalid body bounds")
    return [[fn(body["bbox"][key][i] for body in bodies) for i in range(3)]
            for key, fn in (("min", min), ("max", max))]


def compare(native, step, size, tolerance):
    if not math.isfinite(tolerance) or tolerance < 0:
        raise ValueError("Specify a finite nonnegative tolerance in mm")
    if len(size) != 3 or not all(math.isfinite(x) and x > 0 for x in size):
        raise ValueError("Specify three finite positive dimensions in mm")
    for box in (native, step):
        if not all(math.isfinite(x) for corner in box for x in corner):
            return False
        if any(hi <= lo or abs(hi - lo - target) > tolerance
               for lo, hi, target in zip(*box, size, strict=True)):
            return False
    return all(abs(a - b) <= tolerance for left, right in zip(native, step, strict=True)
               for a, b in zip(left, right, strict=True))


def check(args, report):
    import build123d as cad

    source = args.design.resolve(strict=True)
    if source.suffix.lower() != ".sc" or not source.is_file() or args.solids <= 0:
        raise ValueError("Use a .sc design and a positive solid count")
    report.update(source_sha256=digest(source), build123d=cad.__version__,
                  expected_mm=args.size, tolerance_mm=args.tolerance, expected_solids=args.solids)

    def cli(*command):
        return subprocess.check_output(
            [args.cli, *command], encoding="utf-8", timeout=180
        )

    report["cli"] = cli("--version").strip()
    data = json.loads(cli("eval", str(source), "--fail-on-import-warnings"))
    report["native_mm"] = bounds(data)
    report["native_bodies"] = data["body_count"]
    step = args.output / "model.step"
    cli("run", "--in", str(source), "--out", str(step), "--fail-on-import-warnings", "--quiet")
    if digest(source) != report["source_sha256"]:
        raise ValueError("Source changed during verification")
    report["step_sha256"] = digest(step)
    shape = cad.import_step(step)
    box = shape.bounding_box()
    report["step_mm"] = [list(box.min), list(box.max)]
    solids = shape.solids()
    report["step_solids"] = len(solids)
    report["valid"] = bool(shape.is_valid and solids and all(
        s.is_valid and math.isfinite(s.volume) and s.volume > 0 for s in solids))
    matches = compare(report["native_mm"], report["step_mm"], args.size, args.tolerance)
    if matches and report["valid"] and data["body_count"] == len(solids) == args.solids:
        report["status"] = "BOUNDS_AND_SOLIDS_MATCH"
        return 0
    report["status"] = "MISMATCH"
    return 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("design", type=Path)
    parser.add_argument("-o", "--output", required=True, type=Path)
    parser.add_argument("--size", nargs=3, required=True, type=float, metavar=("X", "Y", "Z"))
    parser.add_argument("--solids", type=int, required=True)
    parser.add_argument("--tolerance", required=True, type=float)
    parser.add_argument("--cli", default="solidcraft-cli")
    args = parser.parse_args()
    if not all(math.isfinite(x) and x > 0 for x in args.size) or not (
            math.isfinite(args.tolerance) and args.tolerance >= 0 and args.solids > 0):
        parser.error("Invalid dimensions, tolerance or count")
    try:
        args.output.mkdir(parents=True, exist_ok=False)
    except OSError as exc:
        parser.error(f"Use a fresh directory: {exc}")
    report = {"status": "ERROR"}
    try:
        return check(args, report)
    except (OSError, ValueError, RuntimeError, TypeError, KeyError, ImportError,
            subprocess.SubprocessError) as exc:
        report["error"] = str(exc)
        print(exc, file=sys.stderr)
        return 1
    finally:
        path = args.output / "report.json"
        path.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        print(report["status"], path)


if __name__ == "__main__":
    sys.exit(main())
