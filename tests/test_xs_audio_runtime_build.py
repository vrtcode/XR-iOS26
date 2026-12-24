import tempfile
import unittest
from pathlib import Path

from xr26_inspector.kernel_build import AUDIO_RUNTIME_PATCHES
from xr26_inspector.xs_audio_runtime_build import XS_AUDIO_RUNTIME_PATCHES, build


class XSAudioRuntimeBuildTests(unittest.TestCase):
    def test_xs_anchors_preserve_patch_sites_and_replacements(self):
        self.assertEqual(len(XS_AUDIO_RUNTIME_PATCHES), len(AUDIO_RUNTIME_PATCHES))
        changed = []
        for xr, xs in zip(AUDIO_RUNTIME_PATCHES, XS_AUDIO_RUNTIME_PATCHES):
            self.assertEqual(xr[0], xs[0])
            self.assertEqual(xr[2], xs[2])
            if xr[1] != xs[1]:
                changed.append(xs[0])
        self.assertEqual(changed, [0x208E934, 0x20C4F70, 0x20C4F78,
                                   0x20CBCFC, 0x20CBD70, 0x20CC06C])

    def test_rejects_unreviewed_audio_stage_before_output(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "audio.macho"
            source.write_bytes(b"not a reviewed XS kernel")
            output = root / "out"
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                build(source, output)
            self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
