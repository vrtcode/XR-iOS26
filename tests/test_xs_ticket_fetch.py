import hashlib
import os
import plistlib
import tempfile
import unittest
from pathlib import Path
from subprocess import CompletedProcess
from unittest.mock import patch

from xr26_inspector import xs_ticket_fetch


def _tlv(tag, payload):
    return bytes((tag, len(payload))) + payload


def _property(name, kind, value):
    return _tlv(0x30, _tlv(0x16, name.encode()) + _tlv(kind, value))


def _ticket(board=0x0E, nonce_hex="aa" * 32):
    return _tlv(0x30, b"".join((
        _property("CHIP", 0x02, (0x8020).to_bytes(2, "big")),
        _property("BORD", 0x02, bytes((board,))),
        _property("ECID", 0x02, (123).to_bytes(8, "big")),
        _property("BNCH", 0x04, bytes.fromhex(nonce_hex)),
    )))


QUERY = ("MODEL: d321ap\nCPID: 0x8020\nBDID: 0x0e\nECID: 0x7b\n"
         "MODE: DFU\nPWND: usbliter8\nNONC: " + "aa" * 32 + "\nSNON: " + "bb" * 20)


class XSTicketFetchTests(unittest.TestCase):
    @unittest.skipUnless(os.getenv("XR26_XS_SELECTED_MANIFEST"),
                         "set XR26_XS_SELECTED_MANIFEST for the pinned D321AP plist")
    def test_accepts_real_selected_manifest(self):
        xs_ticket_fetch._verified_manifest(Path(os.environ["XR26_XS_SELECTED_MANIFEST"]))

    def test_requires_exact_xs_dfu_identity(self):
        with patch.object(xs_ticket_fetch.subprocess, "check_output", return_value=QUERY):
            device = xs_ticket_fetch.read_dfu(Path("irecovery"))
        self.assertEqual(device["ecid"], 123)
        self.assertEqual(device["nonce_sha256"],
                         hashlib.sha256(bytes.fromhex("aa" * 32)).hexdigest())
        with patch.object(xs_ticket_fetch.subprocess, "check_output",
                          return_value=QUERY.replace("d321ap", "n841ap")):
            with self.assertRaisesRegex(ValueError, "D321AP"):
                xs_ticket_fetch.read_dfu(Path("irecovery"))

    def test_unreviewed_manifest_stops_before_device_query(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "selected.plist"
            source.write_bytes(b"not reviewed")
            with patch.object(xs_ticket_fetch.subprocess, "check_output") as query:
                with self.assertRaisesRegex(ValueError, "SHA-256"):
                    xs_ticket_fetch.fetch(source, root / "irecovery",
                                          root / "tsschecker", root / "output")
            query.assert_not_called()
            self.assertFalse((root / "output").exists())

    def test_printed_tss_response_is_validated_and_reused_without_nonce_filename(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            selected = root / "selected.plist"
            selected.write_bytes(b"pinned manifest supplied by offline selector")
            irecovery = root / "irecovery"
            checker = root / "tsschecker"
            irecovery.write_bytes(b"tool")
            checker.write_bytes(b"tool")
            response = plistlib.dumps({"ApImg4Ticket": _ticket()}).decode()
            printed = "common.c:printing bytes plist:\n" + response
            with patch.object(xs_ticket_fetch, "_verified_manifest"), patch.object(
                    xs_ticket_fetch.subprocess, "check_output", return_value=QUERY), patch.object(
                    xs_ticket_fetch.subprocess, "run",
                    return_value=CompletedProcess([], 0, stdout=printed, stderr="")) as run:
                first = xs_ticket_fetch.fetch(selected, irecovery, checker, root / "output")
                second = xs_ticket_fetch.fetch(selected, irecovery, checker, root / "output")
            self.assertFalse(first["reused"])
            self.assertTrue(second["reused"])
            self.assertEqual(run.call_count, 1)
            command = run.call_args.args[0]
            self.assertIn("--print-tss-response", command)
            self.assertNotIn("-s", command)
            self.assertNotIn("--save-path", command)
            self.assertEqual(command[command.index("-d") + 1], "iPhone11,2")
            self.assertEqual(command[command.index("-B") + 1], "d321ap")
            self.assertEqual((root / "output/ticket.im4m").read_bytes(), _ticket())
            self.assertNotIn("aa" * 32, str(root / "output/ticket.im4m"))
            self.assertNotIn("aa" * 32, (root / "output/request.json").read_text())

    def test_wrong_board_or_nonce_ticket_is_not_saved(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            selected = root / "selected.plist"
            selected.write_bytes(b"pinned manifest supplied by offline selector")
            irecovery = root / "irecovery"
            checker = root / "tsschecker"
            irecovery.write_bytes(b"tool")
            checker.write_bytes(b"tool")
            for case, ticket in (("wrong-board", _ticket(board=0x0C)),
                                 ("wrong-nonce", _ticket(nonce_hex="cc" * 32))):
                with self.subTest(case=case):
                    response = plistlib.dumps({"ApImg4Ticket": ticket}).decode()
                    with patch.object(xs_ticket_fetch, "_verified_manifest"), patch.object(
                            xs_ticket_fetch.subprocess, "check_output", return_value=QUERY), patch.object(
                            xs_ticket_fetch.subprocess, "run",
                            return_value=CompletedProcess([], 0, stdout=response, stderr="")):
                        with self.assertRaises(ValueError):
                            xs_ticket_fetch.fetch(selected, irecovery, checker, root / "output")
                    self.assertFalse((root / "output/ticket.im4m").exists())


if __name__ == "__main__":
    unittest.main()
