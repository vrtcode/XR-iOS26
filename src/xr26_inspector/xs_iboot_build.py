"""Build a hash-pinned, offline D321AP 22H390 iBoot research stage."""
from __future__ import annotations

import argparse
import hashlib
import json
import tempfile
from pathlib import Path

from .config import save
from .iboot_build import BOOT_ARGS
from .source_boot import digest
from .target_profiles import XS

STOCK_SHA256 = "b87bc04a5568b76cb43bf0d2de5455bd3d296814920bfd339473fbb9cd674f17"
OUTPUT_SHA256 = "85e0d244195306f8586ed6ccf7f737abe67eb61baafc5679a9269f902820396f"
PATCHES = (
    (0x2A170, bytes.fromhex("c0010034"), bytes.fromhex("0e000014")),
    (0x2C850, bytes.fromhex("e00314aa"), bytes.fromhex("000080d2")),
    (0x30034, bytes.fromhex("620600f0422c0f91"), bytes.fromhex("e20800b042402091")),
    (0x14D810, bytes(96), BOOT_ARGS.ljust(96, b"\x00")),
)


def patch_stock(source: bytes) -> bytes:
    if hashlib.sha256(source).hexdigest() != STOCK_SHA256:
        raise ValueError("XS D321AP 22H390 iBoot source SHA-256 differs from reviewed input")
    candidate = bytearray(source)
    for offset, before, replacement in PATCHES:
        if len(before) != len(replacement) or candidate[offset:offset + len(before)] != before:
            raise ValueError(f"XS iBoot patch anchor differs at {offset:#x}")
        candidate[offset:offset + len(before)] = replacement
    result = bytes(candidate)
    if hashlib.sha256(result).hexdigest() != OUTPUT_SHA256:
        raise ValueError("XS iBoot output SHA-256 differs from reviewed offline stage")
    if result.count(BOOT_ARGS + b"\x00") != 1:
        raise ValueError("XS iBoot boot arguments are not unique")
    return result


def build(stock_dir: Path, output: Path) -> dict:
    stock_dir = stock_dir.expanduser().resolve(strict=True)
    sources = {}
    for name in ("iBSS", "iBEC"):
        path = stock_dir / f"{name}.raw"
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"XS {name} source must be a regular file")
        sources[name] = patch_stock(path.read_bytes())
    if sources["iBSS"] != sources["iBEC"]:
        raise ValueError("XS iBSS and iBEC raw payloads differ")

    output = output.expanduser()
    if output.is_symlink():
        raise ValueError("XS iBoot output directory must not be a symlink")
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output) as directory:
        temporary = Path(directory)
        for name, payload in sources.items():
            path = temporary / f"{name}.raw"
            path.write_bytes(payload)
            if digest(path) != OUTPUT_SHA256:
                raise ValueError(f"XS {name} output readback SHA-256 differs")
            path.replace(output / path.name)

    report = {
        "target": {"product_type": XS.product_type, "board": XS.board,
                   "stock_build": XS.native_build},
        "stock_sha256": STOCK_SHA256,
        "output_sha256": OUTPUT_SHA256,
        "output_directory": str(output.resolve()),
        "patch_count": len(PATCHES),
        "patches": [{"offset": f"0x{offset:x}", "expected": before.hex(),
                     "replacement": replacement.hex()}
                    for offset, before, replacement in PATCHES],
        "boot_args": BOOT_ARGS.decode(),
        "boot_args_inherited_from_xr": True,
        "offline_verified": True,
        "personalized": False,
        "boot_candidate": False,
        "device_boot_verified": False,
    }
    save(output / "xs-iboot-build.json", report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build the XS offline iBoot research stage")
    parser.add_argument("--stock-dir", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    result = build(args.stock_dir, args.output)
    print(json.dumps({"output_sha256": result["output_sha256"],
                      "patch_count": result["patch_count"],
                      "boot_candidate": result["boot_candidate"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
