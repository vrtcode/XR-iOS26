import tempfile
import unittest
from pathlib import Path

from xr26_inspector.xs_aop_inputs import stage


class XSAOPInputsTests(unittest.TestCase):
    def test_rejects_unreviewed_manifest_before_output(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manifest = root / "BuildManifest.plist"
            firmware = root / "aopfw-iphone11aop.RELEASE.im4p"
            manifest.write_bytes(b"not the reviewed BuildManifest")
            firmware.write_bytes(b"not stock AOP firmware")
            output = root / "out"
            with self.assertRaisesRegex(ValueError, "BuildManifest SHA-256"):
                stage(manifest, firmware, output)
            self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
