"""ROM-free checks for the wild (Method H) hook pieces and sweep helpers."""
import random
import struct
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))

from shiny_patcher import ThumbAsm, _entry_patch, decode_thumb_bl_target  # noqa: E402
from cpu_sweep import advance, lcg_distance  # noqa: E402


class EntryPatchTests(unittest.TestCase):
    def check(self, entry):
        patch = _entry_patch(entry, 0xEB0000)
        hw = struct.unpack_from('<HH', patch)
        self.assertEqual(hw[0] & 0xFF00, 0x4B00)          # ldr r3,[pc,#imm]
        self.assertEqual(hw[1], 0x4718)                   # bx r3
        lit = ((entry + 4) & ~3) + ((hw[0] & 0xFF) << 2)
        self.assertEqual(lit % 4, 0)
        value = struct.unpack_from('<I', patch, lit - entry)[0]
        self.assertEqual(value, 0x08EB0001)
        return patch

    def test_aligned_entry_is_eight_bytes(self):
        self.assertEqual(len(self.check(0x82AEC)), 8)

    def test_unaligned_entry_pads_to_literal(self):
        self.assertEqual(len(self.check(0x82AEE)), 10)


class ThumbAsmTests(unittest.TestCase):
    def test_bl_label_resolves_forward_and_back(self):
        a = ThumbAsm(0x1000)
        a.label('top')
        a.hw(0x46C0)
        a.bl_label('end')
        a.bl_label('top')
        a.label('end')
        a.hw(0x4770)
        code = bytearray(0x1000) + bytearray(a.finish())
        self.assertEqual(decode_thumb_bl_target(code, 0x1002), 0x100A)
        self.assertEqual(decode_thumb_bl_target(code, 0x1006), 0x1000)


class LcgDistanceTests(unittest.TestCase):
    def test_round_trip(self):
        picker = random.Random(9)
        for _ in range(100):
            start = picker.getrandbits(32)
            steps = picker.randrange(0, 20000)
            self.assertEqual(lcg_distance(start, advance(start, steps)), steps)


if __name__ == '__main__':
    unittest.main()
