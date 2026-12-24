"""Read-only XS hardware and artifact preflight; never enters DFU or boots."""
from __future__ import annotations

import argparse
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

from . import device_check, xs_boot_inputs, xs_sep_kext_contract, xs_signing_audit, xs_touch_contract
from .config import save
from .target_profiles import XS


def run(artifacts_root: Path, output: Path) -> dict:
    root = artifacts_root.expanduser().resolve(strict=True)
    output = output.expanduser()
    if output.is_symlink():
        raise ValueError("XS preflight output must not be a symlink")
    native = root / "xs/22H390__iPhone11,2/kernelcache.release.iPhone11,2_4_6"
    ipad = root / "ipad/23A355__iPad11,1/kernelcache.release.iPad11,1_2_3_4"
    iphone11pro = root / "iphone11pro/23A355__iPhone12,3/kernelcache.release.iPhone12,3_5"
    hardware = root / "xs-hardware-stage"

    device = device_check.inspect(XS)
    reports = {}
    errors = {}
    checks = {
        "stock_boot_inputs": lambda: xs_boot_inputs.verify(root, root / "xs-boot-inputs.json"),
        "signing": lambda: xs_signing_audit.audit(root, root / "xs-signing-audit.json"),
        "touch": lambda: xs_touch_contract.verify(
            hardware, native, ipad, root / "xs-peripheral-stage/XS-Peripherals.macho",
            root / "xs-touch-contract"),
        "sep_kext": lambda: xs_sep_kext_contract.verify(
            native, ipad, iphone11pro, hardware / "DeviceTree.d321ap.dtb",
            root / "xs-sep-kext-contract.json"),
    }
    for name, check in checks.items():
        try:
            reports[name] = check()
        except (OSError, ValueError, KeyError, TypeError, IndexError) as error:
            errors[name] = {"type": type(error).__name__, "detail": str(error)}

    signing = reports.get("signing", {})
    gate = signing.get("signing_gate", {})
    donors = signing.get("target_donor_manifests", {})
    touch = reports.get("touch", {})
    sep = reports.get("sep_kext", {})
    stock = reports.get("stock_boot_inputs", {})
    offline_checks_passed = (
        not errors and len(signing.get("stage_reports", {})) == 7
        and len(stock.get("components", {})) == 10
        and stock.get("stock_inputs_verified") is True
        and touch.get("static_contract_pass") is True
        and sep.get("offline_verified") is True
        and gate.get("stock_component_manifest_digests_matched") is True
    )
    blockers = []
    if device.get("ready") is not True:
        blockers.append("xs_device_identity_unverified")
    for name in checks:
        if name in errors:
            blockers.append(f"{name}_offline_check_failed")
    if not errors and not offline_checks_passed:
        blockers.append("offline_contract_incomplete")
    if not donors or any(item.get("supports_d321ap") is not False for item in donors.values()):
        blockers.append("target_manifest_status_unknown")
    elif all(item["supports_d321ap"] is False for item in donors.values()):
        blockers.append("no_d321ap_target_manifest")
    if gate.get("personalized_im4m_present") is not True:
        blockers.append("no_personalized_xs_ticket")
    if gate.get("modified_kernel_apple_authorization_verified") is not True:
        blockers.append("modified_kernel_authorization_unverified")
    if gate.get("ios26_system_seal_verified") is not True:
        blockers.append("ios26_system_seal_unverified")
    if gate.get("sep_runtime_verified") is not True:
        blockers.append("sep_runtime_unverified")
    if gate.get("boot_candidate") is not True:
        blockers.append("no_xs_boot_candidate")
    # boot_transport, ticket_fetch and the installation CLI still pin XR N841AP/BDID 0x0C.
    blockers.append("no_xs_boot_transport")

    result = {
        "observed_at_utc": datetime.now(timezone.utc).isoformat(),
        "target": {"product_type": XS.product_type, "board": XS.board,
                   "cpid": f"0x{XS.cpid:04X}", "bdid": f"0x{XS.bdid:02X}",
                   "native_build": XS.native_build, "target_build": "23A355"},
        "artifacts_root": str(root),
        "device": device,
        "device_ready": device.get("ready") is True,
        "offline_reports": {
            "stock_boot_inputs": str(root / "xs-boot-inputs.json") if "stock_boot_inputs" in reports else None,
            "signing": str(root / "xs-signing-audit.json") if "signing" in reports else None,
            "touch": str(root / "xs-touch-contract/xs-touch-contract.json") if "touch" in reports else None,
            "sep_kext": str(root / "xs-sep-kext-contract.json") if "sep_kext" in reports else None,
        },
        "offline_check_errors": errors,
        "offline_checks_passed": offline_checks_passed,
        "host_tools": {name: {"path": shutil.which(name), "available": shutil.which(name) is not None}
                       for name in ("idevice_id", "ideviceinfo", "irecovery", "usbliter8ctl")},
        "signing_gate": gate,
        "blockers": blockers,
        "boot_test_ready": False,
        "device_mode_changed": False,
        "device_write_attempted": False,
    }
    save(output, result)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check an XS and exact offline artifacts before any boot test")
    parser.add_argument("--artifacts-root", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    result = run(args.artifacts_root, args.output)
    print(json.dumps({key: result[key] for key in (
        "device_ready", "offline_checks_passed", "blockers", "boot_test_ready",
        "device_mode_changed", "device_write_attempted")}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
