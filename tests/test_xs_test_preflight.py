import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from xr26_inspector.xs_test_preflight import run


class XSTestPreflightTests(unittest.TestCase):
    def test_connected_xs_and_verified_offline_inputs_do_not_authorize_boot(self):
        device = {"ready": True, "target_profile": "xs", "ProductType": "iPhone11,2",
                  "ProductVersion": "18.7.12", "BuildVersion": "22H390"}
        signing = {"stage_reports": {name: {} for name in (
                       "peripherals", "audio", "audio_runtime", "hardware", "aop", "timing", "sep")},
                   "modified_kernel_stages": {"audio_runtime": {}},
                   "unchanged_stock_components": {"SEP": {}},
                   "target_donor_manifests": {
                       "ipad_a12": {"supports_d321ap": False},
                       "iphone11pro": {"supports_d321ap": False}},
                   "signing_gate": {"stock_component_manifest_digests_matched": True,
                                    "personalized_im4m_present": False,
                                    "modified_kernel_apple_authorization_verified": False,
                                    "boot_candidate": False}}
        touch = {"static_contract_pass": True, "boot_candidate": False}
        sep = {"offline_verified": True, "pearl": {"absent_from_ipad_host": True},
               "sep_runtime_verified": False, "boot_candidate": False}
        stock = {"stock_inputs_verified": True,
                 "components": {name: {} for name in (
                     "iBSS", "iBEC", "ISP", "GFX", "ANE", "SIO", "DeviceTree",
                     "Multitouch", "AOP", "SEP")}, "boot_candidate": False}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with patch("xr26_inspector.xs_test_preflight.device_check.inspect", return_value=device), \
                 patch("xr26_inspector.xs_test_preflight.xs_signing_audit.audit", return_value=signing), \
                 patch("xr26_inspector.xs_test_preflight.xs_touch_contract.verify", return_value=touch), \
                 patch("xr26_inspector.xs_test_preflight.xs_sep_kext_contract.verify", return_value=sep), \
                 patch("xr26_inspector.xs_test_preflight.xs_boot_inputs.verify", return_value=stock):
                result = run(root, root / "xs-test-preflight.json")
            self.assertTrue(result["device_ready"])
            self.assertTrue(result["offline_checks_passed"])
            self.assertFalse(result["boot_test_ready"])
            self.assertIn("no_d321ap_target_manifest", result["blockers"])
            self.assertIn("no_xs_boot_transport", result["blockers"])
            self.assertTrue((root / "xs-test-preflight.json").is_file())


if __name__ == "__main__":
    unittest.main()
