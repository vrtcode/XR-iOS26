import tempfile
import unittest
from pathlib import Path

from xr26_inspector.xs_sep_inputs import stage


class XSSEPInputsTests(unittest.TestCase):
    def test_rejects_unreviewed_manifest_before_output(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            inputs = [root / name for name in ("xs.plist", "sep-firmware.d321.RELEASE.im4p",
                                                "ipad.plist", "sep-firmware.j210.RELEASE.im4p",
                                                "pro.plist", "sep-firmware.d421.RELEASE.im4p")]
            for path in inputs:
                path.write_bytes(b"not a reviewed SEP input")
            output = root / "out"
            with self.assertRaisesRegex(ValueError, "BuildManifest SHA-256"):
                stage(*inputs, output)
            self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
