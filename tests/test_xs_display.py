import array
import unittest

from xr26_inspector.display_transplant import find_adrp_consumers


class XSDisplayTests(unittest.TestCase):
    def test_eeprom_adrp_consumer_after_conditional_branches(self):
        # Reduced from the stock 23A355 EEPROM driver: ADRP x14 is consumed
        # by a store 44 instructions later, beyond the XR scanner's window.
        insns = array.array("I", [0xD503201F] * 50)
        insns[0] = 0xB000E1EE
        insns[1] = 0x54000040
        insns[44] = 0xB90ED5DF
        self.assertEqual(find_adrp_consumers(insns, 0, 14, max_insns=32,
                                              allow_conditional=False), [])
        found = find_adrp_consumers(insns, 0, 14, max_insns=64,
                                    allow_conditional=True)
        self.assertEqual([(i, consumer[0]) for i, _, consumer in found], [(44, "MEM")])

    def test_eeprom_consumer_reachable_only_through_conditional_target(self):
        insns = array.array("I", [0xD503201F] * 50)
        insns[0] = 0xB000E1EE
        insns[1] = 0xB4000560  # cbz x0, instruction 44
        insns[2] = 0xD65F03C0  # ret on the other path
        insns[44] = 0xB90ED5DF
        insns[45] = 0xD65F03C0
        found = find_adrp_consumers(insns, 0, 14, max_insns=64,
                                    allow_conditional=True, follow_branches=True)
        self.assertEqual([(i, consumer[0]) for i, _, consumer in found], [(44, "MEM")])


if __name__ == "__main__":
    unittest.main()
