"""Verify and stage unmodified D321AP DeviceTree and touch firmware inputs."""
from __future__ import annotations

import argparse
import hashlib
import json
import plistlib
import shutil
from pathlib import Path

from .config import save
from .device_tree_build import im4p_version, parse
from .source_boot import digest, selected_identity
from .target_profiles import XS

EXPECTED_SHA256 = {
    "BuildManifest.plist": "ce612e630dfa58c1049be9bcbeff3f1b43ec07e1a1b2bc053bf93c5daa2e412d",
    "DeviceTree.d321ap.im4p": "543d06b017d76c8129a76fc58e0b7f76f15108162e217ae994f5e5625fc698f9",
    "DeviceTree.d321ap.dtb": "134a0cf0cb16653b218c698dd3d8270222fe6850ef62d3b0c24474e647757efe",
    "D321_Multitouch.im4p": "3ce645e803d6d0c7b59e529efafb84a653c1da157d720b1fb633fa98012287a0",
}
MANIFEST_PATHS = {
    "DeviceTree": "Firmware/all_flash/DeviceTree.d321ap.im4p",
    "Multitouch": "Firmware/D321_Multitouch.im4p",
}
BINDINGS = {
    "/arm-io/mipi-dsim/lcd": b"lcd,summit\0",
    "/arm-io/i2c3/display-pmu": b"display-pmu,acorn\0",
    "/arm-io/i2c3/display-eeprom/display-eeprom-generic-data": b"display-generic-data,rw\0",
    "/arm-io/spi1/multi-touch": b"hid-transport,k1\0",
}


def _verified_file(path: Path, label: str) -> Path:
    path = path.expanduser()
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"{label} must be a regular file")
    path = path.resolve(strict=True)
    if digest(path) != EXPECTED_SHA256[label]:
        raise ValueError(f"{label} SHA-256 differs from reviewed stock input")
    return path


def _verify_d321_tree(data: bytes) -> dict:
    root = parse(data)
    compatible = root.prop("compatible").value.split(b"\0")
    if (root.prop("target-type").value != b"D321\0"
            or b"D321AP" not in compatible or XS.product_type.encode() not in compatible):
        raise ValueError("DeviceTree target identity is not D321AP/iPhone11,2")
    for path, expected in BINDINGS.items():
        if root.path(path).prop("compatible").value != expected:
            raise ValueError(f"D321AP DeviceTree binding differs: {path}")
    return {path: value.rstrip(b"\0").decode("ascii") for path, value in BINDINGS.items()}


def stage(manifest_path: Path, dtree_im4p: Path, dtree_raw: Path,
          multitouch_im4p: Path, output: Path) -> dict:
    paths = {"BuildManifest.plist": manifest_path,
             "DeviceTree.d321ap.im4p": dtree_im4p,
             "DeviceTree.d321ap.dtb": dtree_raw,
             "D321_Multitouch.im4p": multitouch_im4p}
    verified = {name: _verified_file(path, name) for name, path in paths.items()}

    manifest = plistlib.loads(verified["BuildManifest.plist"].read_bytes())
    if (manifest.get("ProductVersion") != XS.native_version
            or manifest.get("ProductBuildVersion") != XS.native_build
            or XS.product_type not in manifest.get("SupportedProductTypes", [])):
        raise ValueError("BuildManifest version or XS product identity differs")
    identity = selected_identity(manifest, XS.board, tuple(MANIFEST_PATHS))
    components = {}
    for key, member in MANIFEST_PATHS.items():
        item = identity["Manifest"][key]
        if item["Info"]["Path"] != member:
            raise ValueError(f"D321AP {key} component path differs")
        source = verified["DeviceTree.d321ap.im4p" if key == "DeviceTree"
                          else "D321_Multitouch.im4p"]
        actual = hashlib.sha384(source.read_bytes()).digest()
        if actual != item["Digest"]:
            raise ValueError(f"D321AP {key} SHA-384 differs from BuildManifest")
        components[key] = {"path": member, "sha384": actual.hex(),
                           "sha256": digest(source), "bytes": source.stat().st_size}

    if not im4p_version(verified["DeviceTree.d321ap.im4p"]):
        raise ValueError("DeviceTree IM4P version is empty")
    bindings = _verify_d321_tree(verified["DeviceTree.d321ap.dtb"].read_bytes())

    output = output.expanduser().resolve()
    output.mkdir(parents=True, exist_ok=True)
    staged_names = ("DeviceTree.d321ap.im4p", "DeviceTree.d321ap.dtb", "D321_Multitouch.im4p")
    for name in staged_names:
        destination = output / name
        if destination.is_symlink():
            raise ValueError(f"Staged file is a symlink: {destination}")
        if destination.exists() and (not destination.is_file()
                                     or digest(destination) != EXPECTED_SHA256[name]):
            raise ValueError(f"Existing staged file differs: {destination}")
    for name in staged_names:
        destination = output / name
        if not destination.exists():
            shutil.copyfile(verified[name], destination)
        if digest(destination) != EXPECTED_SHA256[name]:
            raise ValueError(f"Staged file readback differs: {destination}")

    result = {
        "target": {"product_type": XS.product_type, "board": XS.board,
                   "native_version": XS.native_version, "native_build": XS.native_build},
        "manifest_sha256": EXPECTED_SHA256["BuildManifest.plist"],
        "components": components,
        "bindings": bindings,
        "files": {name: {"path": str(output / name), "sha256": EXPECTED_SHA256[name]}
                  for name in staged_names},
        "stock_files_unchanged": True,
        "offline_verified": True,
        "boot_candidate": False,
    }
    save(output / "xs-hardware-inputs.json", result)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Stage exact stock XS DeviceTree and touch firmware")
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--dtree-im4p", required=True, type=Path)
    parser.add_argument("--dtree-raw", required=True, type=Path)
    parser.add_argument("--multitouch-im4p", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    print(json.dumps(stage(args.manifest, args.dtree_im4p, args.dtree_raw,
                           args.multitouch_im4p, args.output), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
