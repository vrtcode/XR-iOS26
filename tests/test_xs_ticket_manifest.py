import os
import plistlib
import tempfile
import unittest
from pathlib import Path

from xr26_inspector.xs_ticket_manifest import SELECTED_SHA256, select


class XSTicketManifestTests(unittest.TestCase):
    def test_rejects_unreviewed_manifest_without_output(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "BuildManifest.plist"
            source.write_bytes(plistlib.dumps({"BuildIdentities": []}))
            output = root / "selected"
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                select(source, output)
            self.assertFalse(output.exists())

    @unittest.skipUnless(os.getenv("XR26_XS_BUILDMANIFEST"),
                         "set XR26_XS_BUILDMANIFEST for the pinned 22H390 manifest")
    def test_real_d321ap_erase_identity_is_selected_alone(self):
        source = Path(os.environ["XR26_XS_BUILDMANIFEST"])
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "selected"
            report = select(source, output)
            document = plistlib.loads((output / "BuildManifest.selected.plist").read_bytes())
            self.assertEqual(report["selected_sha256"], SELECTED_SHA256)
            self.assertEqual(report["component_count"], 77)
            self.assertEqual(len(document["BuildIdentities"]), 1)
            identity = document["BuildIdentities"][0]
            self.assertEqual(identity["Info"]["DeviceClass"], "d321ap")
            self.assertEqual(identity["ApBoardID"], "0x0E")
            self.assertIn("iBSS", identity["Manifest"])
            self.assertIn("iBEC", identity["Manifest"])
            self.assertFalse(report["ticket_requested"])


if __name__ == "__main__":
    unittest.main()
