"""Read-only signing inventory for the exact D321AP offline stages."""
from __future__ import annotations

import argparse
import hashlib
import json
import plistlib
from pathlib import Path

from .config import load, save
from .source_boot import digest, selected_identity
from .target_profiles import XS
from .xs_aop_inputs import AOP_SHA256
from .xs_audio_build import OUTPUT_SHA256 as AUDIO_SHA256
from .xs_audio_runtime_build import OUTPUT_SHA256 as AUDIO_RUNTIME_SHA256
from .xs_hardware_inputs import EXPECTED_SHA256 as HARDWARE_SHA256
from .xs_peripheral_build import OUTPUT_SHA256 as PERIPHERAL_SHA256
from .xs_sep_inputs import SOURCES as SEP_SOURCES
from .xs_timing_inputs import PREFIX as TIMING_PREFIX, SOURCES as TIMING_SOURCES
from .xs_touch_contract import _im4p_type

STAGES = {
    "peripherals": ("xs-peripheral-stage", "xs-peripheral-build.json"),
    "audio": ("xs-audio-stage", "xs-audio-build.json"),
    "audio_runtime": ("xs-audio-runtime-stage", "xs-audio-runtime-build.json"),
    "hardware": ("xs-hardware-stage", "xs-hardware-inputs.json"),
    "aop": ("xs-aop-stage", "xs-aop-inputs.json"),
    "timing": ("xs-timing-stage", "xs-timing-inputs.json"),
    "sep": ("xs-sep-stage", "xs-sep-inputs.json"),
}
KERNELS = {
    "peripherals": ("XS-Peripherals.macho", PERIPHERAL_SHA256),
    "audio": ("XS-Peripherals-Audio.macho", AUDIO_SHA256),
    "audio_runtime": ("XS-Peripherals-Audio-Runtime.macho", AUDIO_RUNTIME_SHA256),
}
STOCK_COMPONENTS = {
    "DeviceTree": ("hardware", "DeviceTree.d321ap.im4p",
                   HARDWARE_SHA256["DeviceTree.d321ap.im4p"], "dtre"),
    "Multitouch": ("hardware", "D321_Multitouch.im4p",
                   HARDWARE_SHA256["D321_Multitouch.im4p"], "mtfw"),
    "AOP": ("aop", "aopfw-iphone11aop.RELEASE.im4p", AOP_SHA256, "aopf"),
    "SEP": ("sep", "sep-firmware.d321.RELEASE.im4p",
            SEP_SOURCES["xs"]["sep_sha256"], "sepi"),
}
TARGET_MANIFESTS = {
    "ipad_a12": ("ipad-BuildManifest.plist",
                  "5cc30b2602a77c9a2e316af101fe5433dadf57bb6e300ef5f0a8a5b1d4b8cd26"),
    "iphone11pro": ("iphone11pro-manifest/23A355__iPhone12,3_5/BuildManifest.plist",
                    "f0b0a4d6abf1613bac9c3404c50f0e10b840dc1916188635841bf67365857876"),
}


def _regular(path: Path) -> Path:
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Expected a regular file: {path}")
    return path


def _exact(path: Path, expected_sha256: str) -> Path:
    _regular(path)
    if digest(path) != expected_sha256:
        raise ValueError(f"Reviewed SHA-256 differs: {path}")
    return path


def _read_stage_reports(root: Path) -> dict:
    reports = {}
    for role, (folder, filename) in STAGES.items():
        path = _regular(root / folder / filename)
        report = load(path)
        if (report.get("offline_verified") is not True
                or report.get("boot_candidate") is not False):
            raise ValueError(f"XS stage has an invalid offline/boot status: {role}")
        target = report.get("target") or {}
        if (target.get("product_type") != XS.product_type
                or target.get("board", "").lower() != XS.board):
            raise ValueError(f"XS stage target differs from D321AP: {role}")
        if role == "sep" and (report.get("sep_runtime_verified") is not False
                              or report.get("passcode_verified") is not False
                              or report.get("stock_file_unchanged") is not True):
            raise ValueError("XS SEP runtime or passcode status differs from reviewed offline stage")
        reports[role] = {"path": str(path), "sha256": digest(path),
                         "offline_verified": True, "boot_candidate": False}
    return reports


def audit(root: Path, output: Path) -> dict:
    root = root.expanduser().resolve(strict=True)
    reports = _read_stage_reports(root)
    kernels = {}
    for role, (filename, expected_hash) in KERNELS.items():
        path = _exact(root / STAGES[role][0] / filename, expected_hash)
        with path.open("rb") as stream:
            magic = stream.read(4)
        if magic != b"\xcf\xfa\xed\xfe":
            raise ValueError(f"XS stage is not a raw 64-bit Mach-O: {path}")
        kernels[role] = {"path": str(path), "sha256": expected_hash,
                         "bytes": path.stat().st_size, "format": "raw_macho64",
                         "img4_ticket_present": False}

    manifest_path = _exact(root / "xs-BuildManifest.plist",
                           HARDWARE_SHA256["BuildManifest.plist"])
    manifest = plistlib.loads(manifest_path.read_bytes())
    if (manifest.get("ProductVersion") != XS.native_version
            or manifest.get("ProductBuildVersion") != XS.native_build
            or XS.product_type not in manifest.get("SupportedProductTypes", [])):
        raise ValueError("BuildManifest is not the reviewed XS 22H390 manifest")
    identity = selected_identity(manifest, XS.board, tuple(STOCK_COMPONENTS))
    components = {}
    for name, (role, filename, expected_hash, expected_type) in STOCK_COMPONENTS.items():
        path = _exact(root / STAGES[role][0] / filename, expected_hash)
        data = path.read_bytes()
        kind = _im4p_type(data)
        if kind != expected_type:
            raise ValueError(f"XS stock IM4P type differs: {name}")
        manifest_entry = identity["Manifest"][name]
        actual_sha384 = hashlib.sha384(data).digest()
        if actual_sha384 != manifest_entry["Digest"]:
            raise ValueError(f"XS stock IM4P digest differs from BuildManifest: {name}")
        components[name] = {"path": str(path), "sha256": expected_hash,
                            "sha384": actual_sha384.hex(), "bytes": len(data),
                            "format": "im4p", "im4p_type": kind,
                            "manifest_path": manifest_entry["Info"]["Path"],
                            "manifest_digest_matched": True,
                            "img4_ticket_present": False}

    for folder, _ in STAGES.values():
        unexpected = [str(path) for path in (root / folder).rglob("*")
                      if path.suffix.lower() in {".img4", ".im4m"}]
        if unexpected:
            raise ValueError(f"Unreviewed IMG4/IM4M in XS offline stage: {unexpected}")

    target_manifests = {}
    for role, (relative_path, expected_hash) in TARGET_MANIFESTS.items():
        path = _exact(root / relative_path, expected_hash)
        donor_manifest = plistlib.loads(path.read_bytes())
        if (donor_manifest.get("ProductVersion") != "26.0.1"
                or donor_manifest.get("ProductBuildVersion") != "23A355"):
            raise ValueError(f"Target donor manifest build differs: {role}")
        products = sorted(donor_manifest.get("SupportedProductTypes", []))
        boards = sorted({str(item.get("Info", {}).get("DeviceClass", "")).lower()
                         for item in donor_manifest.get("BuildIdentities", [])})
        if XS.product_type in products or XS.board in boards:
            raise ValueError(f"Review required: target donor manifest includes XS: {role}")
        target_manifests[role] = {"path": str(path), "sha256": expected_hash,
                                  "build": "23A355", "supported_product_types": products,
                                  "board_classes": boards, "supports_d321ap": False}

    timing_inputs = {}
    for role in ("xs_touch", "xs_default"):
        filename, expected_size, expected_hash = TIMING_SOURCES[role]
        path = _exact(root / STAGES["timing"][0] / TIMING_PREFIX / filename,
                      expected_hash)
        data = path.read_bytes()
        if len(data) != expected_size or not data.startswith(b"bplist00"):
            raise ValueError(f"XS timing format or size differs: {filename}")
        plistlib.loads(data)
        timing_inputs[filename] = {"path": str(path), "sha256": expected_hash,
                                   "bytes": expected_size, "format": "binary_plist",
                                   "native_input_preserved": True}

    result = {
        "target": {"product_type": XS.product_type, "board": XS.board,
                   "native_build": XS.native_build, "target_build": "23A355"},
        "stage_reports": reports,
        "modified_kernel_stages": kernels,
        "unchanged_stock_components": components,
        "stock_build_manifest": {"path": str(manifest_path),
                                 "sha256": HARDWARE_SHA256["BuildManifest.plist"],
                                 "build": XS.native_build},
        "target_donor_manifests": target_manifests,
        "unchanged_stock_timing_inputs": timing_inputs,
        "signing_gate": {
            "stock_component_manifest_digests_matched": True,
            "target_donor_manifests_support_d321ap": False,
            "personalized_im4m_present": False,
            "modified_kernel_apple_authorization_verified": False,
            "current_device_nonce_verified": False,
            "ios26_system_seal_verified": False,
            "sep_runtime_verified": False,
            "passcode_verified": False,
            "boot_candidate": False,
        },
    }
    save(output, result)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Audit exact XS offline artifact signing status")
    parser.add_argument("--artifacts-root", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    print(json.dumps(audit(args.artifacts_root, args.output), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
