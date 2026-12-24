import os
import tempfile
import unittest
from pathlib import Path

from xr26_inspector.xs_iboot_build import OUTPUT_SHA256, build


class XSIBootBuildTests(unittest.TestCase):
    def test_rejects_unreviewed_input_without_output(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            stock = root / "stock"
            stock.mkdir()
            (stock / "iBSS.raw").write_bytes(b"not D321AP iBoot")
            (stock / "iBEC.raw").write_bytes(b"not D321AP iBoot")
            output = root / "output"
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                build(stock, output)
            self.assertFalse(output.exists())

    @unittest.skipUnless(os.getenv("XR26_XS_STOCK_IBOOT_DIR"),
                         "set XR26_XS_STOCK_IBOOT_DIR for the pinned D321AP 22H390 payloads")
    def test_real_d321ap_payloads_produce_pinned_offline_stage(self):
        stock = Path(os.environ["XR26_XS_STOCK_IBOOT_DIR"])
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "stage"
            report = build(stock, output)
            self.assertEqual(report["output_sha256"], OUTPUT_SHA256)
            self.assertEqual(report["patch_count"], 4)
            self.assertFalse(report["boot_candidate"])
            self.assertFalse(report["personalized"])
            self.assertEqual((output / "iBSS.raw").read_bytes(),
                             (output / "iBEC.raw").read_bytes())
            self.assertEqual(len((output / "iBSS.raw").read_bytes()), 2192904)
            self.assertTrue((output / "xs-iboot-build.json").is_file())


if __name__ == "__main__":
    unittest.main()
