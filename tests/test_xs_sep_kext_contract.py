import tempfile
import unittest
from pathlib import Path

from xr26_inspector.xs_sep_kext_contract import verify


class XSSEPKextContractTests(unittest.TestCase):
    def test_rejects_unreviewed_kernel_before_writing_report(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            inputs = [root / name for name in ("xs.macho", "ipad.macho", "pro.macho", "xs.dtb")]
            for path in inputs:
                path.write_bytes(b"not a reviewed stock artifact")
            report = root / "xs-sep-kext-contract.json"
            with self.assertRaisesRegex(ValueError, "XS native kernel SHA-256"):
                verify(*inputs, report)
            self.assertFalse(report.exists())


if __name__ == "__main__":
    unittest.main()
