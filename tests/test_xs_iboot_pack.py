import os
import shutil
import tempfile
import unittest
from pathlib import Path

from xr26_inspector.xs_iboot_pack import PACKED_SHA256, pack


class XSIBootPackTests(unittest.TestCase):
    def test_rejects_unreviewed_raw_without_output(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            stage = root / "stage"
            stage.mkdir()
            for name in ("iBSS", "iBEC"):
                (stage / f"{name}.raw").write_bytes(b"not the pinned XS stage")
            output = root / "packed"
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                pack(stage, root / "unused-stock", output, Path("/missing/ipsw"))
            self.assertFalse(output.exists())

    @unittest.skipUnless(
        os.getenv("XR26_XS_STOCK_IBOOT_IM4P_DIR")
        and os.getenv("XR26_XS_IBOOT_STAGE_DIR") and shutil.which("ipsw"),
        "set stock IM4P and raw stage directories; install ipsw for the real roundtrip",
    )
    def test_real_d321ap_im4p_roundtrip(self):
        stock = Path(os.environ["XR26_XS_STOCK_IBOOT_IM4P_DIR"])
        stage = Path(os.environ["XR26_XS_IBOOT_STAGE_DIR"])
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "packed"
            report = pack(stage, stock, output, Path(shutil.which("ipsw")))
            self.assertEqual(report["files"], PACKED_SHA256)
            self.assertFalse(report["personalized"])
            self.assertFalse(report["boot_candidate"])
            for name in ("iBSS", "iBEC"):
                self.assertTrue((output / f"{name}.im4p").is_file())
            self.assertTrue((output / "xs-iboot-pack.json").is_file())


if __name__ == "__main__":
    unittest.main()
