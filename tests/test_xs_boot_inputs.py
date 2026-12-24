import tempfile
import unittest
from pathlib import Path

from xr26_inspector.xs_boot_inputs import verify


class XSBootInputsTests(unittest.TestCase):
    def test_rejects_unreviewed_manifest_before_report(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "xs-BuildManifest.plist").write_bytes(b"not reviewed")
            report = root / "xs-boot-inputs.json"
            with self.assertRaisesRegex(ValueError, "XS BuildManifest SHA-256"):
                verify(root, report)
            self.assertFalse(report.exists())


if __name__ == "__main__":
    unittest.main()
