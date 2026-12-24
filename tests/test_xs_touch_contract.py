import unittest

from xr26_inspector.xs_touch_contract import _check_binding, _im4p_type


class XSTouchContractTests(unittest.TestCase):
    def test_rejects_transport_without_d321_k1_binding(self):
        record = {"IOKitPersonalities": {"AppleHIDTransportDeviceSPI": {
            "IOClass": "AppleHIDTransportDeviceSPI",
            "IOProviderClass": "AppleARMSPIDevice",
            "IONameMatch": ["hid-transport,spi"],
        }}}
        with self.assertRaisesRegex(ValueError, "hid-transport,k1"):
            _check_binding(record, "AppleHIDTransportDeviceSPI",
                           "AppleHIDTransportDeviceSPI", "AppleARMSPIDevice",
                           "hid-transport,k1")

    def test_im4p_type_reads_container_type(self):
        payload = b"\x16\x04IM4P\x16\x05wrong\x16\x011"
        im4p = bytes([0x30, len(payload)]) + payload
        self.assertEqual(_im4p_type(im4p), "wrong")
        with self.assertRaisesRegex(ValueError, "IM4P"):
            _im4p_type(b"not an IM4P container")


if __name__ == "__main__":
    unittest.main()
