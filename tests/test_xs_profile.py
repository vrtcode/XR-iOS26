import hashlib
import plistlib
import tempfile
import unittest
import zipfile
from pathlib import Path
from subprocess import CompletedProcess
from unittest.mock import patch

from xr26_inspector import device_check, source_boot
from xr26_inspector.target_profiles import XR, XS


class XSProfileTests(unittest.TestCase):
    def test_xs_identity_is_distinct_from_xr(self):
        self.assertEqual((XS.product_type, XS.board, XS.cpid, XS.bdid),
                         ("iPhone11,2", "d321ap", 0x8020, 0x0E))
        self.assertEqual(XS.lockdown_expected(), {
            "ProductType": "iPhone11,2", "ProductVersion": "18.7.12", "BuildVersion": "22H390"})
        self.assertNotEqual(XS.board, XR.board)

    def test_device_check_accepts_only_selected_xs(self):
        values = XS.lockdown_expected()
        responses = [CompletedProcess([], 0, "device-id\n", "")]
        responses.extend(CompletedProcess([], 0, value + "\n", "") for value in values.values())
        with patch.object(device_check, "_which", return_value="tool"), patch.object(
                device_check, "_run", side_effect=responses):
            self.assertTrue(device_check.inspect(XS)["ready"])

        wrong = [CompletedProcess([], 0, "device-id\n", ""),
                 CompletedProcess([], 0, "iPhone11,8\n", "")]
        wrong.extend(CompletedProcess([], 0, value + "\n", "")
                     for value in list(values.values())[1:])
        with patch.object(device_check, "_which", return_value="tool"), patch.object(
                device_check, "_run", side_effect=wrong):
            self.assertFalse(device_check.inspect(XS)["ready"])

    def test_xs_stock_stage_uses_d321ap_erase_identity(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            ipsw = root / "xs.ipsw"
            payload = b"stock-xs-kernel"
            digest = hashlib.sha384(payload).digest()
            identities = [{
                "Info": {"DeviceClass": board, "Variant": "Customer Erase Install (IPSW)"},
                "Manifest": {"KernelCache": {"Info": {"Path": "kernelcache"}, "Digest": digest}},
            } for board in ("n841ap", "d321ap")]
            manifest = {"ProductBuildVersion": "22H390", "BuildIdentities": identities}
            with zipfile.ZipFile(ipsw, "w") as archive:
                archive.writestr("BuildManifest.plist", plistlib.dumps(manifest))
                archive.writestr("kernelcache", payload)
            tool = root / "img4"
            tool.write_bytes(b"stub")
            with patch.dict(source_boot.COMPONENTS, {"xs": ("KernelCache",)}), patch.dict(
                    source_boot.RAW, {"xs": ()}):
                report = source_boot.stage({"xs": str(ipsw)}, root / "output", tool,
                                           roles=("xs",))
            record = report["roles"]["xs"]["components"]["KernelCache"]
            self.assertEqual(record["sha384"], digest.hex())
            self.assertEqual((root / "output/xs/KernelCache.im4p").read_bytes(), payload)


if __name__ == "__main__":
    unittest.main()
