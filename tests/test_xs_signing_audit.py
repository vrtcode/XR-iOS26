import json
import tempfile
import unittest
from pathlib import Path

from xr26_inspector.xs_signing_audit import STAGES, audit


class XSSigningAuditTests(unittest.TestCase):
    def test_rejects_stage_claiming_a_boot_candidate(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for role, (folder, filename) in STAGES.items():
                path = root / folder / filename
                path.parent.mkdir()
                path.write_text(json.dumps({
                    "target": {"product_type": "iPhone11,2", "board": "d321ap"},
                    "offline_verified": True,
                    "boot_candidate": role == "audio_runtime",
                }))
            output = root / "xs-signing-audit.json"
            with self.assertRaisesRegex(ValueError, "invalid offline/boot status"):
                audit(root, output)
            self.assertFalse(output.exists())

    def test_rejects_sep_stage_claiming_runtime_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for role, (folder, filename) in STAGES.items():
                path = root / folder / filename
                path.parent.mkdir()
                path.write_text(json.dumps({
                    "target": {"product_type": "iPhone11,2", "board": "d321ap"},
                    "offline_verified": True,
                    "boot_candidate": False,
                    "sep_runtime_verified": role == "sep",
                    "passcode_verified": False,
                    "stock_file_unchanged": True,
                }))
            output = root / "xs-signing-audit.json"
            with self.assertRaisesRegex(ValueError, "SEP runtime or passcode status"):
                audit(root, output)
            self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
