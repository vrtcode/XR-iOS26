import tempfile
import unittest
from pathlib import Path

from xr26_inspector.xs_peripheral_build import build


class XSPeripheralBuildTests(unittest.TestCase):
    def test_rejects_unreviewed_kernels_before_output(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            paths = [root / name for name in ("xs.macho", "ipad.macho", "pro.macho")]
            for path in paths:
                path.write_bytes(b"not a reviewed stock kernel")
            output = root / "result"
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                build(*paths, output)
            self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
