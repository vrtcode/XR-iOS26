"""Select the exact stock D321AP erase identity for a later TSS request."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import plistlib
import tempfile
from pathlib import Path

from .config import save
from .source_boot import selected_identity
from .target_profiles import XS
from .xs_boot_inputs import INPUTS
from .xs_hardware_inputs import EXPECTED_SHA256

SOURCE_SHA256 = EXPECTED_SHA256["BuildManifest.plist"]
SELECTED_SHA256 = "a5f46445b6fdeeeeb1407f38df433dd149c3522ea90853c25067fe246d5f21c9"
COMPONENT_COUNT = 77


def select(source: Path, output: Path) -> dict:
    source = source.expanduser()
    if source.is_symlink() or not source.is_file():
        raise ValueError("XS BuildManifest source must be a regular file")
    raw = source.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SOURCE_SHA256:
        raise ValueError("XS BuildManifest SHA-256 differs from reviewed stock input")
    manifest = plistlib.loads(raw)
    if (manifest.get("ProductVersion") != XS.native_version
            or manifest.get("ProductBuildVersion") != XS.native_build
            or XS.product_type not in manifest.get("SupportedProductTypes", [])):
        raise ValueError("XS BuildManifest product or build differs")
    identity = selected_identity(manifest, XS.board, ("iBSS", "iBEC"))
    if (identity.get("ApChipID"), identity.get("ApBoardID")) != (
            f"0x{XS.cpid:04X}", f"0x{XS.bdid:02X}"):
        raise ValueError("XS erase identity chip or board differs")
    components = identity.get("Manifest", {})
    if len(components) != COMPONENT_COUNT:
        raise ValueError("XS erase identity component count differs")
    for name in ("iBSS", "iBEC"):
        expected_member = INPUTS[name][0].split("/Firmware/dfu/", 1)[1]
        expected_member = "Firmware/dfu/" + expected_member
        record = components[name]
        if (record.get("Info", {}).get("Path") != expected_member
                or record.get("Trusted") is not True
                or not isinstance(record.get("Digest"), bytes)
                or len(record["Digest"]) != 48):
            raise ValueError(f"XS erase identity {name} component differs")

    manifest["BuildIdentities"] = [identity]
    selected = plistlib.dumps(manifest, sort_keys=False)
    if hashlib.sha256(selected).hexdigest() != SELECTED_SHA256:
        raise ValueError("XS selected BuildManifest SHA-256 differs from reviewed output")
    output = output.expanduser()
    if output.is_symlink():
        raise ValueError("XS selected manifest output directory must not be a symlink")
    output.mkdir(parents=True, exist_ok=True)
    destination = output / "BuildManifest.selected.plist"
    with tempfile.NamedTemporaryFile(dir=output, delete=False) as temporary:
        temporary_path = Path(temporary.name)
        try:
            os.chmod(temporary_path, 0o600)
            temporary.write(selected)
            temporary.flush()
            os.fsync(temporary.fileno())
            temporary_path.replace(destination)
        finally:
            temporary_path.unlink(missing_ok=True)
    if hashlib.sha256(destination.read_bytes()).hexdigest() != SELECTED_SHA256:
        raise ValueError("XS selected BuildManifest readback differs")

    report = {
        "target": {"product_type": XS.product_type, "board": XS.board,
                   "cpid": f"0x{XS.cpid:04X}", "bdid": f"0x{XS.bdid:02X}",
                   "stock_build": XS.native_build},
        "source_sha256": SOURCE_SHA256,
        "selected_sha256": SELECTED_SHA256,
        "selected_path": str(destination.resolve()),
        "variant": identity["Info"]["Variant"],
        "component_count": len(components),
        "ticket_requested": False,
        "personalized": False,
        "boot_candidate": False,
    }
    save(output / "xs-ticket-manifest.json", report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Select the stock XS TSS manifest offline")
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    report = select(args.source, args.output)
    print(json.dumps({"selected_sha256": report["selected_sha256"],
                      "component_count": report["component_count"],
                      "ticket_requested": report["ticket_requested"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
