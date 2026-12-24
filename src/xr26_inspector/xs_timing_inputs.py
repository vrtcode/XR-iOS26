"""Stage exact stock D321AP timing data and compare the iOS 26 D421AP donor."""
from __future__ import annotations

import argparse
import json
import math
import plistlib
import shutil
import tempfile
from pathlib import Path

from .config import save
from .source_boot import digest
from .target_profiles import XS

PREFIX = Path("System/Library/EventTimingProfiles")
SOURCES = {
    "xs_touch": ("D321.Touch.plist", 165,
                 "a40f1454354d2697d701616b68a50db25948dd49d72b975b8a49470ed283ae1a"),
    "xs_default": ("D321.Default.plist", 42,
                   "9261ecceda608ef174256e5fdc774c1e6e3dcf533409c1bc393d490d01c713f1"),
    "donor_touch": ("D421.Touch.plist", 165,
                    "18f23ddc6731e98c8f7304b00c2e1abea04eec82b4c3aec0165599fca4fd6d7d"),
    "donor_default": ("D421.Default.plist", 42,
                      "9261ecceda608ef174256e5fdc774c1e6e3dcf533409c1bc393d490d01c713f1"),
}
def _read_exact(role: str, path: Path) -> tuple[Path, dict]:
    name, expected_size, expected_hash = SOURCES[role]
    path = path.expanduser()
    if path.is_symlink() or not path.is_file() or path.name != name:
        raise ValueError(f"Expected regular {name} input")
    path = path.resolve(strict=True)
    data = path.read_bytes()
    if (len(data) != expected_size or digest(path) != expected_hash
            or not data.startswith(b"bplist00")):
        raise ValueError(f"{name} size, format or SHA-256 differs from reviewed input")
    value = plistlib.loads(data)
    if not isinstance(value, dict):
        raise ValueError(f"{name} is not a plist dictionary")
    return path, value


def _touch_values(value: dict, role: str) -> dict[str, float]:
    if set(value) != {"Profiles"} or not isinstance(value["Profiles"], dict):
        raise ValueError(f"{role} timing schema differs")
    profiles = value["Profiles"]
    if set(profiles) != {"Touch"} or not isinstance(profiles["Touch"], dict):
        raise ValueError(f"{role} touch profile differs")
    touch = profiles["Touch"]
    if (set(touch) != {"Latency", "Ready", "TimestampConfidence"}
            or not isinstance(touch["Ready"], dict)
            or set(touch["Ready"]) != {"ReceiveDeadline"}):
        raise ValueError(f"{role} timing fields differ")
    values = {"Latency": touch["Latency"],
              "ReceiveDeadline": touch["Ready"]["ReceiveDeadline"],
              "TimestampConfidence": touch["TimestampConfidence"]}
    if any(not isinstance(item, (int, float)) or isinstance(item, bool)
           or not math.isfinite(item) or item <= 0 for item in values.values()):
        raise ValueError(f"{role} timing values are invalid")
    return values


def stage(xs_touch: Path, xs_default: Path, donor_touch: Path,
          donor_default: Path, output: Path) -> dict:
    supplied = {"xs_touch": xs_touch, "xs_default": xs_default,
                "donor_touch": donor_touch, "donor_default": donor_default}
    verified = {role: _read_exact(role, path) for role, path in supplied.items()}
    if verified["xs_default"][1] != {} or verified["donor_default"][1] != {}:
        raise ValueError("Default timing profiles differ from empty stock dictionaries")
    native_values = _touch_values(verified["xs_touch"][1], "D321AP")
    donor_values = _touch_values(verified["donor_touch"][1], "D421AP")
    if native_values == donor_values:
        raise ValueError("Expected D321AP and D421AP timing values to differ")

    output = output.expanduser()
    if output.is_symlink():
        raise ValueError("XS timing output must not be a symlink")
    output = output.resolve()
    destination_dir = output / PREFIX
    destination_dir.mkdir(parents=True, exist_ok=True)
    staged = {}
    for role in ("xs_touch", "xs_default"):
        name, size, expected_hash = SOURCES[role]
        destination = destination_dir / name
        if destination.is_symlink() or (destination.exists() and
                                        (not destination.is_file() or digest(destination) != expected_hash)):
            raise ValueError(f"Existing XS timing output differs: {destination}")
        if not destination.exists():
            with tempfile.NamedTemporaryFile(dir=destination_dir, delete=False) as temporary:
                temporary_path = Path(temporary.name)
            try:
                shutil.copyfile(verified[role][0], temporary_path)
                if digest(temporary_path) != expected_hash:
                    raise ValueError(f"XS timing copy differs: {name}")
                temporary_path.replace(destination)
            finally:
                temporary_path.unlink(missing_ok=True)
        if digest(destination) != expected_hash:
            raise ValueError(f"XS timing staged readback differs: {name}")
        staged[name] = {"path": str(destination), "sha256": expected_hash, "bytes": size}

    result = {
        "target": {"product_type": XS.product_type, "board": XS.board,
                   "native_build": XS.native_build, "target_build": "23A355"},
        "sources": {role: {"path": str(path), "sha256": SOURCES[role][2],
                           "bytes": SOURCES[role][1]}
                    for role, (path, _) in verified.items()},
        "touch_values": {"d321ap_22H390": native_values,
                         "d421ap_23A355": donor_values},
        "same_timing_schema": True,
        "touch_values_equal": False,
        "staged_native_files": staged,
        "native_files_unchanged": True,
        "offline_verified": True,
        "boot_candidate": False,
        "runtime_touch_verified": False,
    }
    save(output / "xs-timing-inputs.json", result)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Stage exact XS timing inputs for offline comparison")
    parser.add_argument("--xs-touch", required=True, type=Path)
    parser.add_argument("--xs-default", required=True, type=Path)
    parser.add_argument("--donor-touch", required=True, type=Path)
    parser.add_argument("--donor-default", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    print(json.dumps(stage(args.xs_touch, args.xs_default,
                           args.donor_touch, args.donor_default, args.output), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
