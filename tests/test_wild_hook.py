"""ROM-free checks for the wild (Method H) hook pieces and sweep helpers."""
import random
import struct
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))

from shiny_patcher import (  # noqa: E402
    ROM_SPECS, ThumbAsm, _entry_patch, _outbreak_level_code, build_odds_plan, decode_thumb_bl_target,
    encode_thumb_bl, patch_data, reroll_supported,
)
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


class OutbreakLevelCodeTests(unittest.TestCase):
    def test_copies_the_level_load_before_the_repel_check(self):
        # Ruby's SetUpMassOutbreakEncounter: flag test, then
        # r0 = gSaveBlock1.outbreakPokemonLevel; bl IsWildLevelAllowedByRepel
        data = bytearray(0x200)
        start, repel = 0x100, 0x180
        code = [0xB530, 0x0600, 0x0E00, 0x2801, 0xD10E, 0x4806, 0x21AC, 0x0189, 0x1840, 0x7800]
        for i, hw in enumerate(code):
            struct.pack_into('<H', data, start + 2 * i, hw)
        bl_at = start + 2 * len(code)
        data[bl_at:bl_at + 4] = encode_thumb_bl(bl_at, repel)
        struct.pack_into('<I', data, ((start + 10 + 4) & ~3) + 0x18, 0x02025734)
        self.assertEqual(_outbreak_level_code(data, start, repel), [
            ('lit', 0, 0x02025734), ('hw', 0x21AC), ('hw', 0x0189), ('hw', 0x1840), ('hw', 0x7800)])

    def test_refuses_position_dependent_code(self):
        data = bytearray(0x200)
        code = [0xB530, 0xD100, 0xE000]                      # an unconditional branch in the way
        for i, hw in enumerate(code):
            struct.pack_into('<H', data, 0x100 + 2 * i, hw)
        data[0x106:0x10A] = encode_thumb_bl(0x106, 0x180)
        with self.assertRaises(ValueError):
            _outbreak_level_code(data, 0x100, 0x180)


class LcgDistanceTests(unittest.TestCase):
    def test_round_trip(self):
        picker = random.Random(9)
        for _ in range(100):
            start = picker.getrandbits(32)
            steps = picker.randrange(0, 20000)
            self.assertEqual(lcg_distance(start, advance(start, steps)), steps)


class RevisionGateTests(unittest.TestCase):
    def test_only_verified_revisions_are_patched(self):
        verified = {spec.name + spec.revision for spec in ROM_SPECS if reroll_supported(spec)}
        self.assertEqual(len(verified), 11)               # every known revision (3.2.0)
        plan = build_odds_plan(64, 'auto')
        for spec in ROM_SPECS:
            if reroll_supported(spec):
                continue
            with self.assertRaisesRegex(ValueError, "isn't supported"):
                patch_data(bytearray(0x100), spec, plan)


if __name__ == '__main__':
    unittest.main()
