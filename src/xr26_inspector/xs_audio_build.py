"""Build and verify the offline D321AP audio KEXT stage."""
from __future__ import annotations

import argparse
import json
import plistlib
import struct
import tempfile
from pathlib import Path

from .audio_kext_transplant import parse_inner, parse_outer, transplant, walk_all_chained_fixups
from .config import save
from .device_tree_build import parse
from .source_boot import digest
from .target_profiles import XS
from .xs_hardware_inputs import EXPECTED_SHA256 as HARDWARE_SHA256, _verify_d321_tree
from .xs_peripheral_build import INPUT_SHA256 as STOCK_SHA256, OUTPUT_SHA256 as PERIPHERAL_SHA256
from .xs_peripheral_build import _peripheral_metadata

INPUT_SHA256 = {
    "xs_peripherals_23A355": PERIPHERAL_SHA256,
    "xs_native_22H390": STOCK_SHA256["xs_native_22H390"],
    "iphone11pro_23A355": STOCK_SHA256["iphone11pro_23A355"],
}
OUTPUT_SHA256 = "da4ff6aefce7d76c995dacd3494a46044e3c9a3d8376e3e54830cd199e1f74ee"
OUTPUT_NAME = "XS-Peripherals-Audio.macho"
AUDIO_KEXTS = {
    "com.apple.driver.AppleCS42L75Audio": "xs_native_22H390",
    "com.apple.driver.AppleCS35L27Amp": "iphone11pro_23A355",
    "com.apple.driver.AppleEmbeddedAudioResourceManager": "iphone11pro_23A355",
}
REMOVED_KEXTS = (
    "com.apple.driver.AppleHPM",
    "com.apple.driver.AppleANXDPTX",
    "com.apple.driver.AppleCS42L83Audio",
    "com.apple.driver.AppleCS46L10Audio",
    "com.apple.driver.AppleMAX98728Amp",
    "com.apple.driver.AppleUVDMDriver",
)


def _records(path: Path) -> tuple[dict, set[str]]:
    data = path.read_bytes()
    outer = parse_outer(data)
    section = outer["prelink_info"]
    xml = data[section["offset"]:section["offset"] + section["size"]].split(b"\0", 1)[0]
    records = plistlib.loads(xml)["_PrelinkInfoDictionary"]
    by_id = {record["CFBundleIdentifier"]: record for record in records}
    return by_id, set(outer["entries"])


def _metadata(record: dict) -> dict:
    return {"version": record["CFBundleVersion"],
            "personalities": record["IOKitPersonalities"],
            "dependencies": record["OSBundleLibraries"]}


def _victim_matches(record: dict, device_names: set[str]) -> list[str]:
    matches = set()
    for personality in record.get("IOKitPersonalities", {}).values():
        value = personality.get("IONameMatch", [])
        names = [value] if isinstance(value, str) else value
        matches.update(name for name in names if name in device_names)
    return sorted(matches)


def _device_names(root) -> set[str]:
    names = set()
    for item in root.properties:
        if item.name in ("compatible", "name"):
            names.update(part.decode("latin1") for part in item.value.split(b"\0") if part)
    for child in root.children:
        names.update(_device_names(child))
    return names


def _incoming_victim_references(path: Path) -> dict[str, int]:
    data = path.read_bytes()
    outer = parse_outer(data)
    vm_ranges = []
    file_ranges = []
    for kid in REMOVED_KEXTS:
        if kid not in outer["entries"]:
            raise ValueError(f"XS audio host lacks expected victim executable: {kid}")
        inner = parse_inner(data, outer["entries"][kid]["fileoff"])
        for segment in ("__TEXT", "__TEXT_EXEC", "__DATA_CONST", "__DATA"):
            item = inner["segs"][segment]
            vm_ranges.append((item["vmaddr"], item["vmaddr"] + item["vmsize"]))
            file_ranges.append((item["fileoff"], item["fileoff"] + item["filesize"]))

    def in_range(address: int, ranges: list[tuple[int, int]]) -> bool:
        return any(low <= address < high for low, high in ranges)

    incoming_fixups = 0
    fixups = walk_all_chained_fixups(data, outer)
    for segment in (2, 5):
        for fileoff, target, *_ in fixups[segment]:
            if in_range(target, vm_ranges) and not in_range(fileoff, file_ranges):
                incoming_fixups += 1

    incoming_branches = 0
    for kid, entry in outer["entries"].items():
        if kid in REMOVED_KEXTS:
            continue
        inner = parse_inner(data, entry["fileoff"])
        executable = inner["segs"].get("__TEXT_EXEC")
        if executable is None:
            continue
        raw = data[executable["fileoff"]:executable["fileoff"] + executable["filesize"]]
        for index, (word,) in enumerate(struct.iter_unpack("<I", raw[:len(raw) // 4 * 4])):
            if word >> 26 not in (0x05, 0x25):
                continue
            offset = word & 0x3FFFFFF
            if offset & 0x2000000:
                offset -= 0x4000000
            target = executable["vmaddr"] + index * 4 + offset * 4
            if in_range(target, vm_ranges):
                incoming_branches += 1

    if incoming_fixups or incoming_branches:
        raise ValueError(f"XS audio victims have incoming references: fixups={incoming_fixups}, "
                         f"B/BL={incoming_branches}")
    return {"incoming_fixups": incoming_fixups, "incoming_direct_branches": incoming_branches}


def _check_audio(candidate: Path, xs_native: Path, iphone11pro: Path) -> dict:
    records, executables = _records(candidate)
    donor_records = {"xs_native_22H390": _records(xs_native)[0],
                     "iphone11pro_23A355": _records(iphone11pro)[0]}
    result = {}
    for kid, source in AUDIO_KEXTS.items():
        if kid not in records or kid not in executables:
            raise ValueError(f"XS audio output lacks executable {kid}")
        expected = donor_records[source].get(kid)
        if expected is None or _metadata(records[kid]) != _metadata(expected):
            raise ValueError(f"XS audio output metadata differs from {source}: {kid}")
        result[kid] = {"source": source, "version": records[kid]["CFBundleVersion"]}
    for kid in REMOVED_KEXTS:
        if kid in records or kid in executables:
            raise ValueError(f"XS audio victim remains in output: {kid}")
    for kid, record in records.items():
        for dependency in record.get("OSBundleLibraries", {}):
            if not dependency.startswith("com.apple.kpi.") and dependency not in records:
                raise ValueError(f"XS audio output has missing dependency: {kid} -> {dependency}")
    return result


def build(peripheral_kernel: Path, xs_native_kernel: Path,
          iphone11pro_kernel: Path, output: Path, *, hardware_stage: Path) -> dict:
    inputs = {"xs_peripherals_23A355": peripheral_kernel,
              "xs_native_22H390": xs_native_kernel,
              "iphone11pro_23A355": iphone11pro_kernel}
    verified = {}
    for role, path in inputs.items():
        path = path.expanduser()
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"{role} must be a regular file")
        path = path.resolve(strict=True)
        actual = digest(path)
        if actual != INPUT_SHA256[role]:
            raise ValueError(f"{role} SHA-256 differs from reviewed kernel")
        inputs[role] = path
        verified[role] = {"path": str(path), "sha256": actual}

    dt = hardware_stage.expanduser() / "DeviceTree.d321ap.dtb"
    if dt.is_symlink() or not dt.is_file() or digest(dt) != HARDWARE_SHA256["DeviceTree.d321ap.dtb"]:
        raise ValueError("D321AP DeviceTree SHA-256 differs from reviewed stock input")
    tree = parse(dt.read_bytes())
    _verify_d321_tree(dt.read_bytes())
    device_names = _device_names(tree)
    host_records, _ = _records(inputs["xs_peripherals_23A355"])
    for kid in REMOVED_KEXTS:
        record = host_records.get(kid)
        if record is None:
            raise ValueError(f"XS audio host lacks expected victim: {kid}")
        matches = _victim_matches(record, device_names)
        if matches:
            raise ValueError(f"XS audio victim matches D321AP DeviceTree: {kid} {matches}")
    incoming = _incoming_victim_references(inputs["xs_peripherals_23A355"])

    output = output.expanduser().resolve()
    output.mkdir(parents=True, exist_ok=True)
    destination = output / OUTPUT_NAME
    with tempfile.TemporaryDirectory(dir=output) as directory:
        candidate = Path(directory) / OUTPUT_NAME
        transplant_report = transplant(inputs["xs_peripherals_23A355"],
                                       inputs["xs_native_22H390"],
                                       inputs["iphone11pro_23A355"], candidate,
                                       profile="xs")
        if digest(candidate) != OUTPUT_SHA256:
            raise ValueError("XS audio output SHA-256 differs from reviewed offline output")
        if _peripheral_metadata(candidate) != _peripheral_metadata(inputs["xs_peripherals_23A355"]):
            raise ValueError("XS audio stage changed the verified panel/touch KEXT metadata")
        audio = _check_audio(candidate, inputs["xs_native_22H390"],
                             inputs["iphone11pro_23A355"])
        transplant_report["out_kc"] = str(destination)
        candidate.replace(destination)

    result = {
        "target": {"product_type": XS.product_type, "board": XS.board},
        "inputs": verified,
        "d321ap_devicetree_sha256": HARDWARE_SHA256["DeviceTree.d321ap.dtb"],
        "removed_victim_devicetree_name_matches": 0,
        "removed_victim_references": incoming,
        "output": {"path": str(destination), "sha256": OUTPUT_SHA256,
                   "bytes": destination.stat().st_size},
        "audio_kexts": audio,
        "panel_touch_metadata_preserved": True,
        "audio_metadata_matches_exact_donors": True,
        "transplant": transplant_report,
        "offline_verified": True,
        "boot_candidate": False,
        "runtime_audio_verified": False,
    }
    save(output / "xs-audio-build.json", result)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build the XS D321AP offline audio KEXT stage")
    parser.add_argument("--peripheral-kernel", required=True, type=Path)
    parser.add_argument("--xs-native-kernel", required=True, type=Path)
    parser.add_argument("--iphone11pro-kernel", required=True, type=Path)
    parser.add_argument("--hardware-stage", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    print(json.dumps(build(args.peripheral_kernel, args.xs_native_kernel,
                           args.iphone11pro_kernel, args.output,
                           hardware_stage=args.hardware_stage), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
