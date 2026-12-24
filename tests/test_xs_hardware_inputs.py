import tempfile
import unittest
from pathlib import Path

from xr26_inspector.xs_hardware_inputs import stage


class XSHardwareInputsTests(unittest.TestCase):
    def test_rejects_unreviewed_manifest_before_output(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manifest = root / "BuildManifest.plist"
            dtree = root / "DeviceTree.d321ap.im4p"
            raw = root / "DeviceTree.d321ap.dtb"
            touch = root / "D321_Multitouch.im4p"
            for path in (manifest, dtree, raw, touch):
                path.write_bytes(b"not a stock firmware component")
            output = root / "stage"
            with self.assertRaisesRegex(ValueError, r"BuildManifest[.]plist SHA-256"):
                stage(manifest, dtree, raw, touch, output)
            self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
