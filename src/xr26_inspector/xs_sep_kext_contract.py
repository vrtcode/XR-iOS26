"""Read-only SEP KEXT inventory for exact XS, A12 iPad and iPhone 11 Pro kernels."""
from __future__ import annotations

import argparse
import hashlib
import json
import plistlib
from pathlib import Path

from .audio_kext_transplant import parse_inner, parse_outer
from .config import save
from .device_tree_build import parse
from .source_boot import digest
from .target_profiles import XS
from .xs_hardware_inputs import EXPECTED_SHA256 as HARDWARE_SHA256
from .xs_peripheral_build import INPUT_SHA256

COMMON_KEXTS = (
    "com.apple.driver.AppleSEPManager",
    "com.apple.driver.AppleSEPKeyStore",
    "com.apple.driver.AppleSEPCredentialManager",
    "com.apple.iokit.AppleSEPGenericTransfer",
)
PEARL_KEXT = "com.apple.driver.ApplePearlSEPDriver"
KEXTS = (*COMMON_KEXTS, PEARL_KEXT)
SOURCE_HASHES = {
    "xs": INPUT_SHA256["xs_native_22H390"],
    "ipad": INPUT_SHA256["ipad_23A355"],
    "iphone11pro": INPUT_SHA256["iphone11pro_23A355"],
}
EXPECTED_PRESENCE = {
    "xs": set(KEXTS),
    "ipad": set(COMMON_KEXTS),
    "iphone11pro": set(KEXTS),
}
PEARL_IDENTITY_FIELDS = ("IOClass", "IOProviderClass", "IONameMatch", "IOUserClientClass")


def _exact(path: Path, expected_hash: str, label: str) -> Path:
    path = path.expanduser()
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"{label} must be a regular file")
    path = path.resolve(strict=True)
    if digest(path) != expected_hash:
        raise ValueError(f"{label} SHA-256 differs from reviewed input")
    return path


def _kernel(path: Path, role: str) -> dict:
    data = path.read_bytes()
    outer = parse_outer(data)
    section = outer["prelink_info"]
    xml = data[section["offset"]:section["offset"] + section["size"]].split(b"\0", 1)[0]
    records = plistlib.loads(xml)["_PrelinkInfoDictionary"]
    by_id = {item["CFBundleIdentifier"]: item for item in records}
    if len(by_id) != len(records):
        raise ValueError(f"{role} has duplicate KEXT metadata identifiers")
    kexts = {}
    for kid in KEXTS:
        in_metadata = kid in by_id
        in_fileset = kid in outer["entries"]
        if in_metadata != in_fileset:
            raise ValueError(f"{role} SEP KEXT executable/metadata mismatch: {kid}")
        present = in_metadata and in_fileset
        if present != (kid in EXPECTED_PRESENCE[role]):
            raise ValueError(f"{role} SEP KEXT presence differs from reviewed kernel: {kid}")
        if not present:
            kexts[kid] = {"present": False}
            continue
        inner = parse_inner(data, outer["entries"][kid]["fileoff"])
        segment = inner["segs"].get("__TEXT_EXEC")
        if not segment or not segment["filesize"]:
            raise ValueError(f"{role} SEP KEXT lacks __TEXT_EXEC: {kid}")
        start, size = segment["fileoff"], segment["filesize"]
        if start + size > len(data):
            raise ValueError(f"{role} SEP KEXT __TEXT_EXEC exceeds kernel: {kid}")
        record = by_id[kid]
        kexts[kid] = {
            "present": True,
            "version": record["CFBundleVersion"],
            "dependencies": record.get("OSBundleLibraries", {}),
            "io_kit_personalities": record.get("IOKitPersonalities", {}),
            "text_exec": {"bytes": size, "sha256": hashlib.sha256(data[start:start + size]).hexdigest()},
        }
    return {"path": str(path), "sha256": SOURCE_HASHES[role],
            "bytes": len(data), "kexts": kexts,
            "dependency_versions": {kid: item.get("CFBundleVersion") for kid, item in by_id.items()}}


def verify(xs_native_kernel: Path, ipad26_kernel: Path, iphone11pro26_kernel: Path,
           xs_dtree: Path, output: Path) -> dict:
    paths = {
        "xs": _exact(xs_native_kernel, SOURCE_HASHES["xs"], "XS native kernel"),
        "ipad": _exact(ipad26_kernel, SOURCE_HASHES["ipad"], "iOS 26 A12 iPad kernel"),
        "iphone11pro": _exact(iphone11pro26_kernel, SOURCE_HASHES["iphone11pro"],
                              "iOS 26 iPhone 11 Pro kernel"),
    }
    dtree = _exact(xs_dtree, HARDWARE_SHA256["DeviceTree.d321ap.dtb"], "XS DeviceTree")
    tree = parse(dtree.read_bytes())
    pearl_node = tree.path("/arm-io/pearl-sep")
    if (pearl_node.prop("device_type").value != b"pearl-sep\0"
            or pearl_node.prop("compatible").value != b"biosensor,pearl\0"):
        raise ValueError("XS DeviceTree Pearl node differs from reviewed input")

    inspected = {role: _kernel(path, role) for role, path in paths.items()}
    xs = inspected["xs"]["kexts"]
    ipad = inspected["ipad"]["kexts"]
    pro = inspected["iphone11pro"]["kexts"]
    common_metadata_equal = {
        kid: all(ipad[kid][field] == pro[kid][field]
                 for field in ("version", "dependencies", "io_kit_personalities"))
        for kid in COMMON_KEXTS
    }
    common_text_equal = {
        kid: ipad[kid]["text_exec"]["sha256"] == pro[kid]["text_exec"]["sha256"]
        for kid in COMMON_KEXTS
    }
    native_pearl = xs[PEARL_KEXT]["io_kit_personalities"]["ApplePearlSEPDriver"]
    donor_pearl = pro[PEARL_KEXT]["io_kit_personalities"]["ApplePearlSEPDriver"]
    pearl_identity_equal = all(native_pearl.get(key) == donor_pearl.get(key)
                               for key in PEARL_IDENTITY_FIELDS)
    pearl_dependencies = {
        kid: {"required_version": required,
              "ipad_metadata_version": inspected["ipad"]["dependency_versions"].get(kid),
              "metadata_present": kid in inspected["ipad"]["dependency_versions"]}
        for kid, required in pro[PEARL_KEXT]["dependencies"].items()
    }

    for source in inspected.values():
        del source["dependency_versions"]
    result = {
        "target": {"product_type": XS.product_type, "board": XS.board,
                   "native_build": XS.native_build, "target_build": "23A355"},
        "source_kernels": inspected,
        "xs_device_tree": {"path": str(dtree), "sha256": HARDWARE_SHA256["DeviceTree.d321ap.dtb"],
                           "pearl_node_path": "/arm-io/pearl-sep", "compatible": "biosensor,pearl"},
        "ios26_common_kext_metadata_equal": common_metadata_equal,
        "ios26_common_kext_text_exec_equal": common_text_equal,
        "pearl": {"absent_from_ipad_host": not ipad[PEARL_KEXT]["present"],
                  "xs_and_donor_iokit_identity_equal": pearl_identity_equal,
                  "xs_iokit_personality": native_pearl,
                  "donor_iokit_personality": donor_pearl,
                  "donor_dependencies_in_ipad_host": pearl_dependencies,
                  "all_dependency_metadata_present": all(item["metadata_present"]
                                                       for item in pearl_dependencies.values())},
        "offline_verified": True,
        "sep_runtime_verified": False,
        "face_id_verified": False,
        "passcode_verified": False,
        "boot_candidate": False,
    }
    if output.is_symlink():
        raise ValueError("SEP KEXT report must not be a symlink")
    save(output.expanduser(), result)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Inspect exact XS and iOS 26 SEP KEXT metadata")
    parser.add_argument("--xs-native-kernel", required=True, type=Path)
    parser.add_argument("--ipad26-kernel", required=True, type=Path)
    parser.add_argument("--iphone11pro26-kernel", required=True, type=Path)
    parser.add_argument("--xs-dtree", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    print(json.dumps(verify(args.xs_native_kernel, args.ipad26_kernel,
                            args.iphone11pro26_kernel, args.xs_dtree, args.output), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
