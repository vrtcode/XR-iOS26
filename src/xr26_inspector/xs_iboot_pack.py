"""Wrap the pinned XS raw iBoot stage in offline, unsigned IM4P containers."""
from __future__ import annotations

import argparse
import json
import subprocess
import tempfile
from pathlib import Path

from .config import save
from .source_boot import digest
from .target_profiles import XS
from .xs_boot_inputs import INPUTS
from .xs_iboot_build import OUTPUT_SHA256 as RAW_SHA256

IBOOT_VERSION = "iBoot-11881.140.96.700.4"
PACKED_SHA256 = {
    "iBSS.im4p": "d645b157aa629973057e25999e2f5d6216aed2d3b6ac1a3a67e5f1817a2c208a",
    "iBEC.im4p": "1b1a689525d3e863c15328f1eecc8d31e43f8abb91b343cd064aed96570719fb",
}


def _exact(path: Path, expected: str, label: str) -> Path:
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"XS {label} must be a regular file")
    if digest(path) != expected:
        raise ValueError(f"XS {label} SHA-256 differs from reviewed input")
    return path


def _run(*command: str) -> str:
    return subprocess.run(command, check=True, capture_output=True, text=True).stdout


def _check_info(ipsw_tool: Path, path: Path, kind: str) -> None:
    details = _run(str(ipsw_tool), "img4", "im4p", "info", str(path))
    fields = dict(line.strip().split(":", 1) for line in details.splitlines()
                  if ":" in line)
    if (fields.get("Tag", "").strip() != "IM4P"
            or fields.get("Type", "").strip() != kind
            or fields.get("Version", "").strip() != IBOOT_VERSION
            or fields.get("Compression", "").strip() != "LZFSE"):
        raise ValueError(f"XS {kind} IM4P metadata differs from reviewed stock format")


def pack(stage_dir: Path, stock_dir: Path, output: Path, ipsw_tool: Path) -> dict:
    stage_dir = stage_dir.expanduser().resolve(strict=True)
    raw = {name: _exact(stage_dir / f"{name}.raw", RAW_SHA256, f"{name} raw stage")
           for name in ("iBSS", "iBEC")}
    stock_dir = stock_dir.expanduser().resolve(strict=True)
    stock = {}
    for name in ("iBSS", "iBEC"):
        filename = f"{name}.d321.RELEASE.im4p"
        stock[name] = _exact(stock_dir / filename, INPUTS[name][1], f"{name} stock IM4P")

    if not ipsw_tool.is_file():
        raise FileNotFoundError(ipsw_tool)
    for name in ("iBSS", "iBEC"):
        _check_info(ipsw_tool, stock[name], name.lower())
    tool_version = _run(str(ipsw_tool), "version").strip()

    output = output.expanduser()
    if output.is_symlink():
        raise ValueError("XS IM4P output directory must not be a symlink")
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output) as directory:
        temporary = Path(directory)
        for name in ("iBSS", "iBEC"):
            image = temporary / f"{name}.im4p"
            extracted = temporary / f"{name}.reextracted.raw"
            kind = name.lower()
            _run(str(ipsw_tool), "img4", "im4p", "create", "--type", kind,
                 "--version", IBOOT_VERSION, "--compress", "lzfse_iboot",
                 "--output", str(image), str(raw[name]))
            _check_info(ipsw_tool, image, kind)
            if digest(image) != PACKED_SHA256[image.name]:
                raise ValueError(f"XS {name} packed IM4P SHA-256 differs from reviewed output")
            _run(str(ipsw_tool), "img4", "im4p", "extract", "--output",
                 str(extracted), str(image))
            if digest(extracted) != RAW_SHA256:
                raise ValueError(f"XS {name} packed IM4P payload does not roundtrip")
        for name in ("iBSS", "iBEC"):
            (temporary / f"{name}.im4p").replace(output / f"{name}.im4p")

    report = {
        "target": {"product_type": XS.product_type, "board": XS.board,
                   "stock_build": XS.native_build},
        "raw_sha256": RAW_SHA256,
        "stock_im4p_sha256": {name: INPUTS[name][1] for name in ("iBSS", "iBEC")},
        "tool_version": tool_version,
        "im4p_version": IBOOT_VERSION,
        "compression": "lzfse_iboot",
        "files": PACKED_SHA256,
        "output_directory": str(output.resolve()),
        "roundtrip_verified": True,
        "personalized": False,
        "boot_candidate": False,
    }
    save(output / "xs-iboot-pack.json", report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Pack the XS offline iBoot research stage")
    parser.add_argument("--stage-dir", required=True, type=Path)
    parser.add_argument("--stock-dir", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--ipsw-tool", required=True, type=Path)
    args = parser.parse_args(argv)
    result = pack(args.stage_dir, args.stock_dir, args.output, args.ipsw_tool)
    print(json.dumps({"files": result["files"],
                      "roundtrip_verified": result["roundtrip_verified"],
                      "boot_candidate": result["boot_candidate"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
