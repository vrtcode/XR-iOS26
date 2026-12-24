"""Build the D321AP panel/touch KEXT stage from three exact stock kernels.

This output is an offline peripheral artifact, not a bootable XS kernel.
"""
from __future__ import annotations

import argparse
import json
import plistlib
import tempfile
from pathlib import Path

from .config import save
from .display_transplant import parse_outer, transplant
from .source_boot import digest
from .target_profiles import XS

INPUT_SHA256 = {
    "xs_native_22H390": "181893658858bf8a66d2bc60a54da70eb9f7324b1ddbd07295e178b0d9674782",
    "ipad_23A355": "48a78c14d093a427e66a55d0a414b4a01383585ba101575e4cb3048038d4b8fd",
    "iphone11pro_23A355": "be1114f967b0200e9a223960781a6322900b0464ef7d648dbbd59ec40c40f9e8",
}
OUTPUT_SHA256 = "21a0738ff8dcb021fd2dbe73bf7a7e2130d4fe40e9b4a0cdfee9e413599b94f2"
OUTPUT_NAME = "XS-Peripherals.macho"


def _peripheral_metadata(path: Path) -> dict:
    data = path.read_bytes()
    outer = parse_outer(data)
    section = outer["prelink_info"]
    xml = data[section["offset"]:section["offset"] + section["size"]].split(b"\0", 1)[0]
    records = plistlib.loads(xml)["_PrelinkInfoDictionary"]
    by_id = {record["CFBundleIdentifier"]: record for record in records}
    required = XS.display_kexts + (XS.touch_eeprom_kext,)
    metadata = {}
    for kid in required:
        if kid not in outer["entries"] or kid not in by_id:
            raise ValueError(f"Missing executable {kid} in {path}")
        item = by_id[kid]
        metadata[kid] = {
            "version": item["CFBundleVersion"],
            "personalities": item["IOKitPersonalities"],
            "dependencies": item["OSBundleLibraries"],
        }
    return metadata


def build(xs_native: Path, ipad_26: Path, iphone11pro_26: Path, output: Path) -> dict:
    paths = {"xs_native_22H390": xs_native, "ipad_23A355": ipad_26,
             "iphone11pro_23A355": iphone11pro_26}
    verified = {}
    for role, path in paths.items():
        path = path.expanduser().resolve(strict=True)
        actual = digest(path)
        if actual != INPUT_SHA256[role]:
            raise ValueError(f"{role} SHA-256 differs from reviewed stock kernel")
        paths[role] = path
        verified[role] = {"path": str(path), "sha256": actual}

    xs_native = paths["xs_native_22H390"]
    ipad_26 = paths["ipad_23A355"]
    iphone11pro_26 = paths["iphone11pro_23A355"]

    native_metadata = _peripheral_metadata(xs_native)
    donor_metadata = _peripheral_metadata(iphone11pro_26)
    if native_metadata != donor_metadata:
        raise ValueError("iOS 26 Pro peripheral versions, dependencies or IOKit personalities differ from native XS")

    output.mkdir(parents=True, exist_ok=True)
    destination = output / OUTPUT_NAME
    with tempfile.TemporaryDirectory(dir=output) as directory:
        candidate = Path(directory) / OUTPUT_NAME
        transplant_report = transplant(ipad_26, iphone11pro_26, candidate, profile=XS)
        actual_output = digest(candidate)
        if actual_output != OUTPUT_SHA256:
            raise ValueError("XS peripheral kernel SHA-256 differs from reviewed offline output")
        if _peripheral_metadata(candidate) != donor_metadata:
            raise ValueError("Built XS peripheral metadata differs from verified donor")
        transplant_report["out_kc"] = str(destination)
        candidate.replace(destination)

    result = {
        "target": {"product_type": XS.product_type, "board": XS.board,
                   "cpid": f"0x{XS.cpid:x}", "bdid": f"0x{XS.bdid:x}"},
        "inputs": verified,
        "peripheral_metadata_equal_to_native_xs": True,
        "output": {"path": str(destination), "sha256": OUTPUT_SHA256,
                   "bytes": destination.stat().st_size},
        "transplant": transplant_report,
        "offline_verified": True,
        "boot_candidate": False,
    }
    save(output / "xs-peripheral-build.json", result)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build the XS D321AP panel/touch KEXT stage")
    parser.add_argument("--xs-native-kernel", required=True, type=Path)
    parser.add_argument("--ipad26-kernel", required=True, type=Path)
    parser.add_argument("--iphone11pro26-kernel", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    result = build(args.xs_native_kernel, args.ipad26_kernel,
                   args.iphone11pro26_kernel, args.output)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
