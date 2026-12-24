"""Verify and stage the unmodified stock D321AP AOP firmware input."""
from __future__ import annotations

import argparse
import hashlib
import json
import plistlib
import shutil
from pathlib import Path

from .config import save
from .source_boot import digest, selected_identity
from .target_profiles import XS
from .xs_hardware_inputs import EXPECTED_SHA256 as HARDWARE_SHA256
from .xs_touch_contract import _im4p_type

MANIFEST_SHA256 = HARDWARE_SHA256["BuildManifest.plist"]
AOP_SHA256 = "b2db1b944c45ace286393d4f093af92abf41f10893b8f70e09ca666736850fe9"
AOP_NAME = "aopfw-iphone11aop.RELEASE.im4p"
AOP_MEMBER = f"Firmware/AOP/{AOP_NAME}"


def _exact(path: Path, expected: str, label: str) -> Path:
    path = path.expanduser()
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"{label} must be a regular file")
    path = path.resolve(strict=True)
    if digest(path) != expected:
        raise ValueError(f"{label} SHA-256 differs from reviewed stock input")
    return path


def stage(manifest_path: Path, aop_im4p: Path, output: Path) -> dict:
    manifest_path = _exact(manifest_path, MANIFEST_SHA256, "BuildManifest")
    aop_im4p = _exact(aop_im4p, AOP_SHA256, "D321AP AOP")
    manifest = plistlib.loads(manifest_path.read_bytes())
    if (manifest.get("ProductVersion") != XS.native_version
            or manifest.get("ProductBuildVersion") != XS.native_build
            or XS.product_type not in manifest.get("SupportedProductTypes", [])):
        raise ValueError("BuildManifest version or XS product identity differs")
    identity = selected_identity(manifest, XS.board, ("AOP",))
    component = identity["Manifest"]["AOP"]
    if component["Info"]["Path"] != AOP_MEMBER:
        raise ValueError("D321AP AOP manifest path differs")
    sha384 = hashlib.sha384(aop_im4p.read_bytes()).digest()
    if sha384 != component["Digest"]:
        raise ValueError("D321AP AOP SHA-384 differs from BuildManifest")
    if _im4p_type(aop_im4p.read_bytes()) != "aopf":
        raise ValueError("D321AP AOP IM4P type differs")

    output = output.expanduser().resolve()
    output.mkdir(parents=True, exist_ok=True)
    destination = output / AOP_NAME
    if destination.is_symlink() or (destination.exists() and
                                    (not destination.is_file() or digest(destination) != AOP_SHA256)):
        raise ValueError("Existing staged AOP file differs")
    if not destination.exists():
        shutil.copyfile(aop_im4p, destination)
    if digest(destination) != AOP_SHA256:
        raise ValueError("Staged AOP readback differs")

    result = {
        "target": {"product_type": XS.product_type, "board": XS.board,
                   "native_version": XS.native_version, "native_build": XS.native_build},
        "manifest_sha256": MANIFEST_SHA256,
        "aop": {"manifest_path": AOP_MEMBER, "sha384": sha384.hex(),
                "sha256": AOP_SHA256, "bytes": destination.stat().st_size,
                "im4p_type": "aopf", "staged_path": str(destination)},
        "stock_file_unchanged": True,
        "offline_verified": True,
        "boot_candidate": False,
    }
    save(output / "xs-aop-inputs.json", result)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Stage exact stock XS AOP firmware")
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--aop-im4p", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    print(json.dumps(stage(args.manifest, args.aop_im4p, args.output), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
