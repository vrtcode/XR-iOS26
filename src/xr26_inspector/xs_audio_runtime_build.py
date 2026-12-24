"""Apply the reviewed XS audio instruction anchors to an offline kernel only."""
from __future__ import annotations

import argparse
import json
import tempfile
from pathlib import Path

from .audio_kext_transplant import parse_inner, parse_outer
from .config import save
from .kernel_build import AUDIO_RUNTIME_PATCHES, _apply
from .source_boot import digest
from .target_profiles import XS
from .xs_audio_build import OUTPUT_SHA256 as AUDIO_SHA256, _records

# Six XS codec instructions differ from the XR anchors at the same file offsets.
# All ten replacements are the existing XR audio replacements, and every source
# byte is checked against the exact XS audio-stage hash before writing output.
XS_ANCHORS = {
    0x208E934: "a13a47f9",
    0x20C4F70: "e86240b9",
    0x20C4F78: "e86200b9",
    0x20CBCFC: "e1f646f9",
    0x20CBD70: "e1f646f9",
    0x20CC06C: "e1f646f9",
}
XS_AUDIO_RUNTIME_PATCHES = tuple(
    (offset, XS_ANCHORS.get(offset, before), after)
    for offset, before, after in AUDIO_RUNTIME_PATCHES
)
OUTPUT_SHA256 = "945fab508c337f90ddf5f5d2003d808aad5b4c3a0c9d04d984483cf4ec6264b3"
OUTPUT_NAME = "XS-Peripherals-Audio-Runtime.macho"


def build(audio_kernel: Path, output: Path) -> dict:
    audio_kernel = audio_kernel.expanduser()
    if audio_kernel.is_symlink() or not audio_kernel.is_file():
        raise ValueError("XS audio source must be a regular file")
    audio_kernel = audio_kernel.resolve(strict=True)
    if digest(audio_kernel) != AUDIO_SHA256:
        raise ValueError("XS audio source SHA-256 differs from reviewed offline stage")

    source = audio_kernel.read_bytes()
    outer = parse_outer(source)
    codec = "com.apple.driver.AppleCS42L75Audio"
    if codec not in outer["entries"]:
        raise ValueError("XS audio source lacks the CS42L75 codec")
    executable = parse_inner(source, outer["entries"][codec]["fileoff"])["segs"]["__TEXT_EXEC"]
    for offset, before, _ in XS_AUDIO_RUNTIME_PATCHES:
        if not (executable["fileoff"] <= offset
                and offset + len(bytes.fromhex(before)) <= executable["fileoff"] + executable["filesize"]):
            raise ValueError(f"XS audio instruction is outside CS42L75 __TEXT_EXEC: {offset:#x}")
    patched = _apply(source, XS_AUDIO_RUNTIME_PATCHES, "XS audio runtime")
    output = output.expanduser().resolve()
    output.mkdir(parents=True, exist_ok=True)
    destination = output / OUTPUT_NAME
    with tempfile.TemporaryDirectory(dir=output) as directory:
        candidate = Path(directory) / OUTPUT_NAME
        candidate.write_bytes(patched)
        if digest(candidate) != OUTPUT_SHA256:
            raise ValueError("XS audio runtime output SHA-256 differs from reviewed offline output")
        before_records, before_entries = _records(audio_kernel)
        after_records, after_entries = _records(candidate)
        if before_records != after_records or before_entries != after_entries:
            raise ValueError("XS audio runtime patch changed KEXT metadata or fileset entries")
        candidate.replace(destination)

    result = {
        "target": {"product_type": XS.product_type, "board": XS.board},
        "input": {"path": str(audio_kernel), "sha256": AUDIO_SHA256},
        "output": {"path": str(destination), "sha256": OUTPUT_SHA256,
                   "bytes": destination.stat().st_size},
        "patches": [{"offset": f"0x{offset:x}", "expected": before, "replacement": after}
                    for offset, before, after in XS_AUDIO_RUNTIME_PATCHES],
        "kext_metadata_preserved": True,
        "all_patches_in_xs_codec_text": True,
        "offline_verified": True,
        "boot_candidate": False,
        "runtime_audio_verified": False,
    }
    save(output / "xs-audio-runtime-build.json", result)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build the XS offline audio runtime patch stage")
    parser.add_argument("--audio-kernel", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    print(json.dumps(build(args.audio_kernel, args.output), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
