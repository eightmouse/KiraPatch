"""ROM-free checks for the CPU harness. ROM sweeps run via tools/cpu_sweep.py."""
import random
import struct
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))

from gen3_cpu import SYMBOLS, _thumb_bl_target, method1_from_seed, verify_symbols  # noqa: E402
from gen3_method1 import recover_method1_seeds  # noqa: E402


class Method1ModelTests(unittest.TestCase):
    def test_model_round_trips_through_seed_recovery(self):
        picker = random.Random(7)
        for _ in range(25):
            seed = picker.getrandbits(32)
            exp = method1_from_seed(seed)
            self.assertIn(seed, recover_method1_seeds(exp.pid, exp.ivs30))

    def test_known_answer(self):
        # Checked against FireRed rev 0 CreateMon running in the harness.
        exp = method1_from_seed(0x12345678)
        self.assertEqual((exp.pid, exp.ivs30, exp.rng_after), (0x84EA0B71, 0x3A70598A, 0xF4E023DC))


class SymbolTableTests(unittest.TestCase):
    def test_rejects_wrong_rom(self):
        with self.assertRaises(ValueError):
            verify_symbols(bytes(0x100000), SYMBOLS[0xDD88761C])

    def test_bl_decoding(self):
        # FireRed CreateMon's call to CreateBoxMon: 0x0803DA96 -> 0x0803DAC4.
        hi = 0xF000 | ((0x0803DAC4 - 0x0803DA9A) >> 12 & 0x7FF)
        lo = 0xF800 | ((0x0803DAC4 - 0x0803DA9A) >> 1 & 0x7FF)
        rom = bytearray(0x3DA9A)
        struct.pack_into('<HH', rom, 0x3DA96, hi, lo)
        self.assertEqual(_thumb_bl_target(bytes(rom), 0x3DA96), 0x0803DAC4)


if __name__ == '__main__':
    unittest.main()
