"""Verify exact SEP firmware inputs for an offline D321AP comparison."""
from __future__ import annotations

import argparse
import hashlib
import json
import plistlib
import shutil
import tempfile
from pathlib import Path

from .config import save
from .source_boot import digest, selected_identity
from .target_profiles import XS
from .xs_touch_contract import _im4p_type

SOURCES = {
    "xs": {
        "board": "d321ap", "product": "iPhone11,2", "version": "18.7.12", "build": "22H390",
        "chip_id": "0x8020", "board_id": "0x0E",
        "member": "Firmware/all_flash/sep-firmware.d321.RELEASE.im4p",
        "manifest_sha256": "ce612e630dfa58c1049be9bcbeff3f1b43ec07e1a1b2bc053bf93c5daa2e412d",
        "sep_sha256": "c4af4b21ce1c3e58b9e3ce71a4cec227c396306f16ba9568be1c3be1c19295ee",
    },
    "ipad": {
        "board": "j210ap", "product": "iPad11,1", "version": "26.0.1", "build": "23A355",
        "chip_id": "0x8020", "board_id": "0x14",
        "member": "Firmware/all_flash/sep-firmware.j210.RELEASE.im4p",
        "manifest_sha256": "5cc30b2602a77c9a2e316af101fe5433dadf57bb6e300ef5f0a8a5b1d4b8cd26",
        "sep_sha256": "8eeb7b6626e8d413fdd6150d661d7d87bb5502b577d9598d8bba1d6d67992ca2",
    },
    "iphone11pro": {
        "board": "d421ap", "product": "iPhone12,3", "version": "26.0.1", "build": "23A355",
        "chip_id": "0x8030", "board_id": "0x06",
        "member": "Firmware/all_flash/sep-firmware.d421.RELEASE.im4p",
        "manifest_sha256": "f0b0a4d6abf1613bac9c3404c50f0e10b840dc1916188635841bf67365857876",
        "sep_sha256": "de8ecc5c37607d07e0e3833d895234c8c3a7615230238fbfd9161225c9db7593",
    },
}


def _exact(path: Path, expected_hash: str, label: str) -> Path:
    path = path.expanduser()
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"{label} must be a regular file")
    path = path.resolve(strict=True)
    if digest(path) != expected_hash:
        raise ValueError(f"{label} SHA-256 differs from reviewed input")
    return path


def _inspect(role: str, manifest_path: Path, sep_path: Path) -> dict:
    expected = SOURCES[role]
    manifest_path = _exact(manifest_path, expected["manifest_sha256"], f"{role} BuildManifest")
    sep_path = _exact(sep_path, expected["sep_sha256"], f"{role} SEP IM4P")
    if sep_path.name != Path(expected["member"]).name:
        raise ValueError(f"{role} SEP filename differs from BuildManifest")
    manifest = plistlib.loads(manifest_path.read_bytes())
    if (manifest.get("ProductVersion") != expected["version"]
            or manifest.get("ProductBuildVersion") != expected["build"]
            or expected["product"] not in manifest.get("SupportedProductTypes", [])):
        raise ValueError(f"{role} BuildManifest version or product differs")
    identity = selected_identity(manifest, expected["board"], ("SEP", "RestoreSEP"))
    if (identity.get("ApChipID") != expected["chip_id"]
            or identity.get("ApBoardID") != expected["board_id"]):
        raise ValueError(f"{role} SEP chip or board identity differs")
    firmware = identity["Manifest"]["SEP"]
    restore = identity["Manifest"]["RestoreSEP"]
    if (firmware.get("Info", {}).get("Path") != expected["member"]
            or restore.get("Info", {}).get("Path") != expected["member"]
            or firmware.get("Trusted") is not True or restore.get("Trusted") is not True):
        raise ValueError(f"{role} SEP manifest path or trust flag differs")
    data = sep_path.read_bytes()
    actual_sha384 = hashlib.sha384(data).digest()
    if actual_sha384 != firmware["Digest"]:
        raise ValueError(f"{role} SEP IM4P SHA-384 differs from SEP manifest digest")
    if actual_sha384 == restore["Digest"]:
        raise ValueError(f"{role} RestoreSEP digest unexpectedly equals SEP file digest")
    if _im4p_type(data) != "sepi":
        raise ValueError(f"{role} SEP IM4P type differs")
    return {"manifest": {"path": str(manifest_path), "sha256": expected["manifest_sha256"],
                         "build": expected["build"]},
            "firmware": {"path": str(sep_path), "member": expected["member"],
                         "sha256": expected["sep_sha256"], "sha384": actual_sha384.hex(),
                         "bytes": len(data), "im4p_type": "sepi"},
            "board": expected["board"], "chip_id": expected["chip_id"],
            "board_id": expected["board_id"], "manifest_sep_digest_matched": True,
            "restore_sep_uses_same_member_with_distinct_digest": True}


def stage(xs_manifest: Path, xs_sep: Path, ipad_manifest: Path, ipad_sep: Path,
          iphone11pro_manifest: Path, iphone11pro_sep: Path, output: Path) -> dict:
    inputs = {
        "xs": _inspect("xs", xs_manifest, xs_sep),
        "ipad": _inspect("ipad", ipad_manifest, ipad_sep),
        "iphone11pro": _inspect("iphone11pro", iphone11pro_manifest, iphone11pro_sep),
    }
    output = output.expanduser()
    if output.is_symlink():
        raise ValueError("XS SEP output must not be a symlink")
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    destination = output / Path(SOURCES["xs"]["member"]).name
    expected_hash = SOURCES["xs"]["sep_sha256"]
    if destination.is_symlink() or (destination.exists() and
                                    (not destination.is_file() or digest(destination) != expected_hash)):
        raise ValueError("Existing staged XS SEP firmware differs")
    if not destination.exists():
        with tempfile.NamedTemporaryFile(dir=output, delete=False) as temporary:
            temporary_path = Path(temporary.name)
        try:
            shutil.copyfile(inputs["xs"]["firmware"]["path"], temporary_path)
            if digest(temporary_path) != expected_hash:
                raise ValueError("XS SEP staged copy differs")
            temporary_path.replace(destination)
        finally:
            temporary_path.unlink(missing_ok=True)
    if digest(destination) != expected_hash:
        raise ValueError("XS SEP staged readback differs")

    result = {
        "target": {"product_type": XS.product_type, "board": XS.board,
                   "native_build": XS.native_build, "target_build": "23A355"},
        "inputs": inputs,
        "staged_native_sep": {"path": str(destination), "sha256": expected_hash,
                              "bytes": destination.stat().st_size},
        "stock_file_unchanged": True,
        "offline_verified": True,
        "sep_runtime_verified": False,
        "passcode_verified": False,
        "boot_candidate": False,
    }
    save(output / "xs-sep-inputs.json", result)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Stage exact XS SEP firmware for offline comparison")
    for role in ("xs", "ipad", "iphone11pro"):
        parser.add_argument(f"--{role}-manifest", required=True, type=Path)
        parser.add_argument(f"--{role}-sep", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    print(json.dumps(stage(args.xs_manifest, args.xs_sep, args.ipad_manifest,
                           args.ipad_sep, args.iphone11pro_manifest,
                           args.iphone11pro_sep, args.output), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
