import tempfile
import unittest
from pathlib import Path

from xr26_inspector.audio_kext_transplant import XR18_EXPLICIT_OVERRIDES, XS18_EXPLICIT_OVERRIDES
from xr26_inspector.xs_audio_build import _victim_matches, build


class XSAudioBuildTests(unittest.TestCase):
    def test_victim_name_match_finds_d321_hardware(self):
        record = {"IOKitPersonalities": {"example": {
            "IONameMatch": ["usbc,spmi", "unrelated"],
        }}}
        self.assertEqual(_victim_matches(record, {"usbc,spmi", "lcd,summit"}),
                         ["usbc,spmi"])

    def test_xs_source_overrides_do_not_reuse_xr_addresses(self):
        self.assertEqual(len(XS18_EXPLICIT_OVERRIDES), len(XR18_EXPLICIT_OVERRIDES))
        self.assertEqual(set(XS18_EXPLICIT_OVERRIDES.values()),
                         set(XR18_EXPLICIT_OVERRIDES.values()))
        self.assertFalse(set(XS18_EXPLICIT_OVERRIDES) & set(XR18_EXPLICIT_OVERRIDES))

    def test_rejects_unreviewed_inputs_before_output(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            paths = [root / name for name in ("peripherals.macho", "xs.macho", "pro.macho")]
            for path in paths:
                path.write_bytes(b"not an official reviewed kernel")
            output = root / "out"
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                build(*paths, output, hardware_stage=root / "hardware")
            self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
