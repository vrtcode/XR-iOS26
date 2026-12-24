import tempfile
import unittest
from pathlib import Path

from xr26_inspector.xs_timing_inputs import stage


class XSTimingInputsTests(unittest.TestCase):
    def test_rejects_unreviewed_xs_touch_before_output(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            inputs = [root / name for name in ("D321.Touch.plist", "D321.Default.plist",
                                                "D421.Touch.plist", "D421.Default.plist")]
            for path in inputs:
                path.write_bytes(b"not a reviewed timing profile")
            output = root / "out"
            with self.assertRaisesRegex(ValueError, "SHA-256 differs"):
                stage(*inputs, output)
            self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
