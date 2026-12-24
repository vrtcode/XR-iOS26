"""Verify exact stock D321AP IM4P inputs without building a boot candidate."""
from __future__ import annotations

import argparse
import hashlib
import json
import plistlib
from pathlib import Path

from .config import save
from .source_boot import digest, selected_identity
from .target_profiles import XS
from .xs_aop_inputs import AOP_SHA256
from .xs_hardware_inputs import EXPECTED_SHA256 as HARDWARE_SHA256
from .xs_sep_inputs import SOURCES as SEP_SOURCES
from .xs_touch_contract import _im4p_type

SOURCE_PREFIX = "xs-stock-boot-source/22H390__iPhone11,2_4_6"
INPUTS = {
    "iBSS": (f"{SOURCE_PREFIX}/Firmware/dfu/iBSS.d321.RELEASE.im4p",
             "e84ac8476368a25a8a139ddd2cdac8483a834489c3e1af368c9bba5f5c86c5fb", "ibss"),
    "iBEC": (f"{SOURCE_PREFIX}/Firmware/dfu/iBEC.d321.RELEASE.im4p",
             "79a103466ff2fbc411bb8b79c188c5053bbf3159b9a1493f3b6a1ed3497315cd", "ibec"),
    "ISP": (f"{SOURCE_PREFIX}/Firmware/isp_bni/adc-petra-d3x.im4p",
            "ed04a95155bd300f1f12397f2d975e634fcbe44bb127b9796f7a882b727b3ed6", "ispf"),
    "GFX": (f"{SOURCE_PREFIX}/Firmware/agx/armfw_g11p.im4p",
            "e0f4bf320aa4173ab0f5a11ecf82fe2e073d46770c0444024acbd6bbbb2195d4", "gfxf"),
    "ANE": (f"{SOURCE_PREFIX}/Firmware/ane/h11_ane_fw_quin.im4p",
            "7eec5bf4bbe3f6e8042d44e9e81344a27f014fb06a0ffb280d01d2a879ddf320", "anef"),
    "SIO": (f"{SOURCE_PREFIX}/Firmware/SmartIOFirmware_ASCv2.im4p",
            "237f3ffd3973fdb5eef07fc46543ff30646099062ca183f764afcef2618dc622", "siof"),
    "DeviceTree": ("xs-hardware-stage/DeviceTree.d321ap.im4p",
                   HARDWARE_SHA256["DeviceTree.d321ap.im4p"], "dtre"),
    "Multitouch": ("xs-hardware-stage/D321_Multitouch.im4p",
                   HARDWARE_SHA256["D321_Multitouch.im4p"], "mtfw"),
    "AOP": ("xs-aop-stage/aopfw-iphone11aop.RELEASE.im4p", AOP_SHA256, "aopf"),
    "SEP": ("xs-sep-stage/sep-firmware.d321.RELEASE.im4p",
            SEP_SOURCES["xs"]["sep_sha256"], "sepi"),
}


def _exact(path: Path, expected_hash: str, label: str) -> Path:
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"{label} must be a regular file")
    path = path.resolve(strict=True)
    if digest(path) != expected_hash:
        raise ValueError(f"{label} SHA-256 differs from reviewed input")
    return path


def verify(artifacts_root: Path, output: Path) -> dict:
    root = artifacts_root.expanduser().resolve(strict=True)
    manifest_path = _exact(root / "xs-BuildManifest.plist",
                           HARDWARE_SHA256["BuildManifest.plist"], "XS BuildManifest")
    manifest = plistlib.loads(manifest_path.read_bytes())
    if (manifest.get("ProductVersion") != XS.native_version
            or manifest.get("ProductBuildVersion") != XS.native_build
            or XS.product_type not in manifest.get("SupportedProductTypes", [])):
        raise ValueError("XS BuildManifest product or build differs")
    identity = selected_identity(manifest, XS.board, tuple(INPUTS))
    if identity.get("ApChipID") != f"0x{XS.cpid:04X}" or identity.get("ApBoardID") != f"0x{XS.bdid:02X}":
        raise ValueError("XS BuildManifest chip or board differs")

    components = {}
    for key, (relative_path, expected_hash, expected_type) in INPUTS.items():
        path = _exact(root / relative_path, expected_hash, f"XS {key}")
        entry = identity["Manifest"][key]
        member = entry.get("Info", {}).get("Path")
        expected_trusted = key != "Multitouch"
        if (not member or Path(member).name != path.name
                or entry.get("Trusted") is not expected_trusted):
            raise ValueError(f"XS {key} manifest path or trust flag differs")
        data = path.read_bytes()
        actual_sha384 = hashlib.sha384(data).digest()
        if actual_sha384 != entry.get("Digest"):
            raise ValueError(f"XS {key} SHA-384 differs from BuildManifest")
        kind = _im4p_type(data)
        if kind != expected_type:
            raise ValueError(f"XS {key} IM4P type differs")
        components[key] = {"path": str(path), "manifest_member": member,
                           "sha256": expected_hash, "sha384": actual_sha384.hex(),
                           "bytes": len(data), "im4p_type": kind,
                           "manifest_digest_matched": True,
                           "manifest_trusted": expected_trusted}

    result = {
        "target": {"product_type": XS.product_type, "board": XS.board,
                   "cpid": f"0x{XS.cpid:04X}", "bdid": f"0x{XS.bdid:02X}",
                   "stock_build": XS.native_build},
        "stock_manifest": {"path": str(manifest_path),
                           "sha256": HARDWARE_SHA256["BuildManifest.plist"]},
        "components": components,
        "stock_inputs_verified": True,
        "stock_files_unchanged": True,
        "ios26_d321_manifest_available": False,
        "personalized_im4m_present": False,
        "boot_candidate": False,
    }
    output = output.expanduser()
    if output.is_symlink():
        raise ValueError("XS boot input report must not be a symlink")
    save(output, result)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify the pinned stock XS boot IM4P files")
    parser.add_argument("--artifacts-root", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    result = verify(args.artifacts_root, args.output)
    print(json.dumps({"stock_inputs_verified": result["stock_inputs_verified"],
                      "components": sorted(result["components"]),
                      "boot_candidate": result["boot_candidate"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
