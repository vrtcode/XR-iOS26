"""Request a stock XS ticket only after exact D321AP DFU and nonce checks."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import plistlib
import re
import subprocess
import tempfile
from pathlib import Path

from .config import save
from .target_profiles import XS
from .ticket_meta import parse_ticket
from .xs_ticket_manifest import SELECTED_SHA256

TSS_SERVER = "https://gs.apple.com/TSS/controller?action=2"


def _field(output: str, name: str) -> str:
    match = re.search(r"^" + re.escape(name) + r":\s*(.*?)\s*$", output, re.M)
    if match is None or not match.group(1):
        raise ValueError(f"XS DFU query lacks {name}")
    return match.group(1)


def read_dfu(irecovery: Path) -> dict:
    try:
        output = subprocess.check_output(
            [str(irecovery), "-q"], stderr=subprocess.STDOUT, text=True, timeout=15
        )
    except (OSError, subprocess.SubprocessError):
        raise RuntimeError("XS DFU query failed") from None
    try:
        identity = (_field(output, "MODEL").lower(), int(_field(output, "CPID"), 16),
                    int(_field(output, "BDID"), 16))
        ecid = int(_field(output, "ECID"), 16)
        nonce = _field(output, "NONC")
        sepnonce = _field(output, "SNON") if re.search(r"^SNON:", output, re.M) else None
    except ValueError:
        raise ValueError("XS DFU identity or nonce is malformed") from None
    if identity != (XS.board, XS.cpid, XS.bdid) or ecid <= 0:
        raise ValueError("DFU target is not the expected XS D321AP")
    if _field(output, "MODE").upper() != "DFU" or _field(output, "PWND") != "usbliter8":
        raise ValueError("XS D321AP is not in the expected pwned DFU mode")
    if not re.fullmatch(r"[0-9A-Fa-f]{64}", nonce):
        raise ValueError("XS DFU APNonce must be exactly 32 bytes")
    if sepnonce in (None, "N/A"):
        sepnonce = None
    elif not re.fullmatch(r"(?:[0-9A-Fa-f]{2}){1,64}", sepnonce):
        raise ValueError("XS DFU SEP nonce is malformed")
    return {"ecid": ecid, "apnonce": nonce.lower(),
            "sepnonce": sepnonce.lower() if sepnonce else None,
            "nonce_sha256": hashlib.sha256(bytes.fromhex(nonce)).hexdigest()}


def _verified_manifest(path: Path) -> None:
    if path.is_symlink() or not path.is_file():
        raise ValueError("XS selected BuildManifest must be a regular file")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != SELECTED_SHA256:
        raise ValueError("XS selected BuildManifest SHA-256 differs from reviewed input")
    manifest = plistlib.loads(data)
    identities = manifest.get("BuildIdentities", [])
    if (manifest.get("ProductBuildVersion") != XS.native_build
            or len(identities) != 1):
        raise ValueError("XS selected BuildManifest identity is not unique")
    identity = identities[0]
    if (identity.get("Info", {}).get("DeviceClass") != XS.board
            or identity.get("Info", {}).get("Variant") != "Customer Erase Install (IPSW)"
            or identity.get("ApChipID") != f"0x{XS.cpid:04X}"
            or identity.get("ApBoardID") != f"0x{XS.bdid:02X}"):
        raise ValueError("XS selected BuildManifest target differs")


def _printed_ticket(output: str) -> bytes:
    if len(output) > 2 * 1024 * 1024:
        raise ValueError("TSS response output is oversized")
    plists = re.findall(r"<\?xml\b.*?</plist>", output, re.S)
    if len(plists) != 1:
        raise ValueError("TSS response does not contain one printed plist")
    try:
        response = plistlib.loads(plists[0].encode())
    except plistlib.InvalidFileException:
        raise ValueError("TSS response plist is malformed") from None
    ticket = response.get("ApImg4Ticket") if isinstance(response, dict) else None
    if not isinstance(ticket, bytes):
        raise ValueError("TSS response contains no ApImg4Ticket")
    return ticket


def fetch(selected_manifest: Path, irecovery: Path, tsschecker: Path,
          output: Path, *, force: bool = False) -> dict:
    selected_manifest = selected_manifest.expanduser()
    _verified_manifest(selected_manifest)
    for tool in (irecovery, tsschecker):
        if not tool.is_file():
            raise FileNotFoundError(tool)
    device = read_dfu(irecovery)
    output = output.expanduser()
    if output.is_symlink():
        raise ValueError("XS ticket output directory must not be a symlink")
    output.mkdir(parents=True, exist_ok=True, mode=0o700)
    output.chmod(0o700)
    ticket_path = output / "ticket.im4m"
    if ticket_path.is_symlink():
        raise ValueError("XS ticket output must not be a symlink")
    report_path = output / "request.json"
    if ticket_path.is_file() and report_path.is_file() and not force:
        try:
            previous = json.loads(report_path.read_text())
            parsed = parse_ticket(ticket_path.read_bytes(), XS)
            if (previous.get("selected_manifest_sha256") == SELECTED_SHA256
                    and parsed["ECID"] == device["ecid"]
                    and parsed["apnonce_sha256"] == device["nonce_sha256"]):
                return {**previous, "reused": True}
        except (OSError, ValueError, KeyError, TypeError):
            pass

    command = [str(tsschecker), "-d", XS.product_type, "-B", XS.board,
               "-m", str(selected_manifest), "-e", hex(device["ecid"]),
               "-Z", XS.native_build, "-E", "-b", "--apnonce", device["apnonce"],
               "--print-tss-response", "--server-url", TSS_SERVER]
    if device["sepnonce"] is not None:
        command.extend(("--sepnonce", device["sepnonce"]))
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.SubprocessError):
        raise RuntimeError("XS TSS request failed before a ticket was verified") from None
    if result.returncode:
        raise RuntimeError("XS TSS request did not return a signed ticket")
    ticket = _printed_ticket(result.stdout)
    parsed = parse_ticket(ticket, XS)
    if (parsed["ECID"] != device["ecid"]
            or parsed["apnonce_sha256"] != device["nonce_sha256"]):
        raise ValueError("XS TSS ticket does not match the current DFU identity")

    with tempfile.NamedTemporaryFile(dir=output, delete=False) as temporary:
        temporary_path = Path(temporary.name)
        try:
            os.chmod(temporary_path, 0o600)
            temporary.write(ticket)
            temporary.flush()
            os.fsync(temporary.fileno())
            temporary_path.replace(ticket_path)
        finally:
            temporary_path.unlink(missing_ok=True)
    if ticket_path.read_bytes() != ticket:
        raise ValueError("XS ticket readback differs")
    report = {"target": {"product_type": XS.product_type, "board": XS.board,
                         "cpid": f"0x{XS.cpid:04X}", "bdid": f"0x{XS.bdid:02X}"},
              "selected_manifest_sha256": SELECTED_SHA256,
              "apnonce_sha256": device["nonce_sha256"],
              "ticket_sha256": parsed["ticket_sha256"],
              "ticket_path": str(ticket_path.resolve()),
              "stock_manifest_only": True,
              "modified_payload_authorization_verified": False,
              "reused": False}
    save(report_path, report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fetch a stock XS ticket from pwned DFU")
    parser.add_argument("--selected-manifest", required=True, type=Path)
    parser.add_argument("--irecovery", required=True, type=Path)
    parser.add_argument("--tsschecker", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    report = fetch(args.selected_manifest, args.irecovery, args.tsschecker, args.output)
    print(json.dumps({"ticket_sha256": report["ticket_sha256"],
                      "stock_manifest_only": report["stock_manifest_only"],
                      "modified_payload_authorization_verified":
                          report["modified_payload_authorization_verified"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
