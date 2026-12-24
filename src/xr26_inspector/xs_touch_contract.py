"""Check the offline D321AP panel/touch bindings without preparing a boot image."""
from __future__ import annotations

import argparse
import json
import plistlib
from pathlib import Path

from .config import save
from .device_tree_build import parse
from .display_transplant import parse_outer
from .source_boot import digest
from .xs_hardware_inputs import EXPECTED_SHA256 as HARDWARE_SHA256, _verify_d321_tree
from .xs_peripheral_build import INPUT_SHA256, OUTPUT_SHA256

KEXTS = {
    "lcd": "com.apple.driver.AppleSummitLCD",
    "display_pmu": "com.apple.driver.AppleAcornDisplayPMU",
    "touch_eeprom": "com.apple.driver.AppleEmbeddedTouchEEPROM",
    "touch_transport": "com.apple.driver.AppleHIDTransportSPI",
    "multitouch_driver": "com.apple.driver.AppleMultitouchDriver",
    "multitouch_spi": "com.apple.driver.AppleMultitouchSPI",
}
HOST_KEXTS = ("touch_transport", "multitouch_driver", "multitouch_spi")
BINDINGS = {
    "lcd": ("AppleSummitLCD", "AppleSummitLCD", "AppleARMMIPIDSIDevice", "lcd,summit"),
    "display_pmu": ("AppleAcornDisplayPMU", "AppleAcornDisplayPMU", "AppleARMIICDevice", "display-pmu,acorn"),
    "touch_eeprom": ("AppleEmbeddedTouchEEPROM", "AppleEmbeddedTouchEEPROMDriver",
                     "AppleARMNORFlashDevice", "display-generic-data,rw"),
    "touch_transport": ("AppleHIDTransportDeviceSPI", "AppleHIDTransportDeviceSPI",
                        "AppleARMSPIDevice", "hid-transport,k1"),
    "multitouch_driver": ("AppleMultitouchHIDService (0x0D,0x00)",
                          "AppleMultitouchHIDService", "IOHIDInterface", None),
}


def _exact(path: Path, expected: str, label: str) -> Path:
    path = path.expanduser()
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"{label} must be a regular file")
    path = path.resolve(strict=True)
    if digest(path) != expected:
        raise ValueError(f"{label} SHA-256 differs from reviewed input")
    return path


def _field(data: bytes, offset: int) -> tuple[int, bytes, int]:
    if offset + 2 > len(data):
        raise ValueError("IM4P DER is truncated")
    tag, first = data[offset:offset + 2]
    offset += 2
    if first & 0x80:
        width = first & 0x7f
        if not 1 <= width <= 4 or offset + width > len(data):
            raise ValueError("IM4P DER length is invalid")
        length = int.from_bytes(data[offset:offset + width], "big")
        offset += width
    else:
        length = first
    end = offset + length
    if end > len(data):
        raise ValueError("IM4P DER field exceeds file")
    return tag, data[offset:end], end


def _im4p_type(data: bytes) -> str:
    tag, body, end = _field(data, 0)
    if tag != 0x30 or end != len(data):
        raise ValueError("Touch firmware is not a complete IM4P container")
    pos = end - len(body)
    tag, marker, pos = _field(data, pos)
    if tag != 0x16 or marker != b"IM4P":
        raise ValueError("Touch firmware has no IM4P marker")
    tag, kind, pos = _field(data, pos)
    if tag != 0x16:
        raise ValueError("Touch firmware IM4P type is invalid")
    tag, version, _ = _field(data, pos)
    if tag != 0x16 or not version:
        raise ValueError("Touch firmware IM4P version is invalid")
    return kind.decode("ascii")


def _records(path: Path, roles: tuple[str, ...]) -> dict:
    data = path.read_bytes()
    outer = parse_outer(data)
    section = outer["prelink_info"]
    raw = data[section["offset"]:section["offset"] + section["size"]].split(b"\0", 1)[0]
    records = plistlib.loads(raw)["_PrelinkInfoDictionary"]
    by_id = {record["CFBundleIdentifier"]: record for record in records}
    for role in roles:
        kid = KEXTS[role]
        if kid not in outer["entries"] or kid not in by_id:
            raise ValueError(f"{path.name} lacks executable or prelink metadata for {role}: {kid}")
    return {role: by_id[KEXTS[role]] for role in roles}


def _check_binding(record: dict, personality: str, io_class: str,
                   provider: str, name: str | None) -> dict:
    item = record.get("IOKitPersonalities", {}).get(personality)
    if not isinstance(item, dict) or item.get("IOClass") != io_class or item.get("IOProviderClass") != provider:
        raise ValueError(f"IOKit personality differs: {personality}")
    matches = item.get("IONameMatch", [])
    if isinstance(matches, str):
        matches = [matches]
    if name is not None and name not in matches:
        raise ValueError(f"IOKit personality {personality} lacks {name}")
    return {"personality": personality, "io_class": io_class,
            "provider": provider, "name_match": name}


def _identity(record: dict) -> dict:
    return {name: {key: item.get(key) for key in ("IOClass", "IOProviderClass", "IONameMatch")}
            for name, item in record.get("IOKitPersonalities", {}).items()}


def verify(hardware_stage: Path, xs_native_kernel: Path, ipad26_kernel: Path,
           peripheral_kernel: Path, output: Path) -> dict:
    dt = _exact(hardware_stage / "DeviceTree.d321ap.dtb",
                HARDWARE_SHA256["DeviceTree.d321ap.dtb"], "D321AP DeviceTree")
    touch = _exact(hardware_stage / "D321_Multitouch.im4p",
                   HARDWARE_SHA256["D321_Multitouch.im4p"], "D321AP touch firmware")
    native = _exact(xs_native_kernel, INPUT_SHA256["xs_native_22H390"], "XS native kernel")
    host = _exact(ipad26_kernel, INPUT_SHA256["ipad_23A355"], "iOS 26 A12 host kernel")
    built = _exact(peripheral_kernel, OUTPUT_SHA256, "XS peripheral kernel")

    root = parse(dt.read_bytes())
    tree_bindings = _verify_d321_tree(dt.read_bytes())
    touch_node = root.path("/arm-io/spi1/multi-touch")
    image_tag = touch_node.prop("image-tag").value[::-1].decode("ascii")
    firmware_type = _im4p_type(touch.read_bytes())
    if image_tag != "mtfw" or firmware_type != image_tag:
        raise ValueError("D321AP touch image-tag differs from stock firmware IM4P type")
    video_mode = int.from_bytes(root.path("/arm-io/mipi-dsim/lcd").prop("video-mode").value, "little")
    if video_mode != 1:
        raise ValueError("D321AP panel video-mode differs from stock XS")

    native_records = _records(native, tuple(KEXTS))
    host_records = _records(host, HOST_KEXTS)
    built_records = _records(built, tuple(KEXTS))
    bindings = {}
    for role, args in BINDINGS.items():
        bindings[role] = _check_binding(built_records[role], *args)
        if _identity(built_records[role]) != _identity(native_records[role]):
            raise ValueError(f"Built {role} IOKit identity differs from stock XS")
    for role in HOST_KEXTS:
        for field in ("CFBundleVersion", "IOKitPersonalities", "OSBundleLibraries"):
            if built_records[role].get(field) != host_records[role].get(field):
                raise ValueError(f"Built {role} {field} differs from iOS 26 A12 host")

    result = {
        "target": "iPhone11,2/D321AP",
        "source_hashes": {"devicetree": digest(dt), "touch_firmware": digest(touch),
                          "xs_native_kernel": digest(native), "ipad26_kernel": digest(host),
                          "xs_peripheral_kernel": digest(built)},
        "devicetree_bindings": tree_bindings,
        "touch_image_tag": image_tag,
        "touch_firmware_im4p_type": firmware_type,
        "xs_panel_video_mode": video_mode,
        "kernel_bindings": bindings,
        "kernel_versions": {role: {"stock_xs": native_records[role]["CFBundleVersion"],
                                   "ios26_output": built_records[role]["CFBundleVersion"]}
                            for role in KEXTS},
        "ios26_touch_transport_matches_host": True,
        "stock_xs_iokit_identity_matches_output": True,
        "static_contract_pass": True,
        "runtime_touch_verified": False,
        "boot_candidate": False,
    }
    output = output.expanduser().resolve()
    output.mkdir(parents=True, exist_ok=True)
    save(output / "xs-touch-contract.json", result)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify the offline XS panel/touch binding chain")
    parser.add_argument("--hardware-stage", required=True, type=Path)
    parser.add_argument("--xs-native-kernel", required=True, type=Path)
    parser.add_argument("--ipad26-kernel", required=True, type=Path)
    parser.add_argument("--peripheral-kernel", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    print(json.dumps(verify(args.hardware_stage, args.xs_native_kernel,
                            args.ipad26_kernel, args.peripheral_kernel, args.output), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
