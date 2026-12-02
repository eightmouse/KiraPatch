"""Execute the pidloop hook and site patch on Unicorn without a ROM.

A hand-written Thumb Random() (same LCG as retail) and libgcc-style
_call_via_rX veneers stand in for the game. The tests check the shipping
hook bytes against a pure-Python model of the loop.
"""
import random
import struct
import unittest

from shiny_patcher import (
    PIDLOOP_HOOK_ENTRY, PIDLOOP_MAX_ATTEMPTS, PIDLOOP_SITE_SIZE, PidLoopSite,
    build_odds_plan, build_pidloop_hook, build_pidloop_site_patch,
)
from unicorn import UC_ARCH_ARM, UC_MODE_THUMB, Uc
from unicorn.arm_const import (
    UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6,
    UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11,
    UC_ARM_REG_SP,
)

ROM = 0x08000000
RANDOM_OFF = 0x1000
VENEERS_OFF = 0x3000
SITE_OFF = 0x2000
HOOK_OFF = 0xF00000
RNG = 0x03005000
SB2_PTR = 0x0300500C
SB2 = 0x02001000
IME = 0x04000208
STACK = 0x03007E00
SENTINEL = 0x03007FF0
MASK = 0xFFFFFFFF


def lcg(s):
    return (s * 0x41C64E6D + 0x6073) & MASK


def model(seed, tid, sid, attempts, ot_type):
    """Expected (personality, rng_after, pairs drawn)."""
    if ot_type in (1, 2):
        attempts = 1
    s = seed
    for n in range(1, attempts + 1):
        s = lcg(s); low = s >> 16
        s = lcg(s); high = s >> 16
        if (low ^ high ^ tid ^ sid) < 8:
            break
    return low | (high << 16), s, n


def random_function():
    code = [0x4A04, 0x6811, 0x4804, 0x4348, 0x4904, 0x1840, 0x6010, 0x0C00, 0x4770, 0x0000]
    return struct.pack('<10H', *code) + struct.pack('<III', RNG, 0x41C64E6D, 0x6073)


def veneers():
    return b''.join(struct.pack('<HH', 0x4700 | (r << 3), 0x46C0) for r in range(8))


class PidLoopHookTests(unittest.TestCase):
    def run_site(self, seed, tid, sid, attempts, ot_type, ime=1):
        site = PidLoopSite(SITE_OFF, RANDOM_OFF, 0x9405, 10, SB2_PTR)
        uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        uc.mem_map(ROM, 0x01000000)
        for base, size in ((0x02000000, 0x40000), (0x03000000, 0x8000), (0x04000000, 0x1000)):
            uc.mem_map(base, size)
        uc.mem_write(ROM + RANDOM_OFF, random_function())
        uc.mem_write(ROM + VENEERS_OFF, veneers())
        uc.mem_write(ROM + HOOK_OFF, build_pidloop_hook(HOOK_OFF, site, attempts))
        patch = build_pidloop_site_patch(site, HOOK_OFF + PIDLOOP_HOOK_ENTRY, VENEERS_OFF + 4)
        self.assertEqual(len(patch), PIDLOOP_SITE_SIZE)
        # Wrap the site like CreateBoxMon does: lr is saved in the prologue,
        # because the site's long call overwrites it.
        uc.mem_write(ROM + SITE_OFF - 4, struct.pack('<HH', 0xB500, 0x46C0))  # push {lr}; nop
        uc.mem_write(ROM + SITE_OFF, patch + struct.pack('<HH', 0xBC01, 0x4700))  # pop {r0}; bx r0
        uc.mem_write(SB2_PTR, struct.pack('<I', SB2))
        uc.mem_write(SB2 + 0x0A, struct.pack('<HH', tid, sid))
        uc.mem_write(RNG, struct.pack('<I', seed))
        uc.mem_write(IME, struct.pack('<H', ime))
        callee = {UC_ARM_REG_R5: 0x55555555, UC_ARM_REG_R6: 0x66666666, UC_ARM_REG_R7: 0x77777777,
                  UC_ARM_REG_R8: 0x88888888, UC_ARM_REG_R9: 0x99999999, UC_ARM_REG_R11: 0xBBBBBBBB}
        for reg, value in callee.items():
            uc.reg_write(reg, value)
        uc.reg_write(UC_ARM_REG_R10, ot_type)
        uc.reg_write(UC_ARM_REG_SP, STACK)
        uc.reg_write(UC_ARM_REG_LR, SENTINEL | 1)
        uc.emu_start(ROM + SITE_OFF - 4 | 1, SENTINEL, count=10_000_000)
        self.assertEqual(uc.reg_read(UC_ARM_REG_PC) & ~1, SENTINEL)
        self.assertEqual(uc.reg_read(UC_ARM_REG_SP), STACK)
        for reg, value in callee.items():
            self.assertEqual(uc.reg_read(reg), value, f'callee-saved register {reg} clobbered')
        self.assertEqual(uc.reg_read(UC_ARM_REG_R10), ot_type)
        self.assertEqual(struct.unpack('<H', uc.mem_read(IME, 2))[0], ime, 'REG_IME not restored')
        stored = struct.unpack('<I', uc.mem_read(STACK - 4 + 0x14, 4))[0]  # [sp,#0x14] inside the frame
        self.assertEqual(uc.reg_read(UC_ARM_REG_R4), stored, 'r4 should hold the personality, as in vanilla')
        rng_after = struct.unpack('<I', uc.mem_read(RNG, 4))[0]
        return stored, rng_after

    def test_matches_model_for_player_ot_id(self):
        picker = random.Random(3)
        for attempts in (1, 2, 129, 4000):
            for _ in range(12):
                seed, tid, sid = picker.getrandbits(32), picker.getrandbits(16), picker.getrandbits(16)
                pid, rng_after, _ = model(seed, tid, sid, attempts, 0)
                self.assertEqual(self.run_site(seed, tid, sid, attempts, 0), (pid, rng_after))

    def test_finds_shiny_and_stops(self):
        # Pick a trainer ID that makes the 5th pair shiny; the hook must stop there.
        seed = 0x1234ABCD
        s = seed
        for _ in range(5):
            s = lcg(s); low = s >> 16
            s = lcg(s); high = s >> 16
        tid = 0x0F0F
        sid = low ^ high ^ tid
        pid, rng_after, pairs = model(seed, tid, sid, 1000, 0)
        self.assertLessEqual(pairs, 5)
        got = self.run_site(seed, tid, sid, 1000, 0)
        self.assertEqual(got, (pid, rng_after))
        self.assertLess((pid & 0xFFFF) ^ (pid >> 16) ^ tid ^ sid, 8)

    def test_preset_and_random_ot_ids_draw_one_pair(self):
        picker = random.Random(5)
        for ot_type in (1, 2):
            for _ in range(10):
                seed = picker.getrandbits(32)
                pid, rng_after, pairs = model(seed, 0, 0, 1000, ot_type)
                self.assertEqual(pairs, 1)
                self.assertEqual(self.run_site(seed, 0, 0, 1000, ot_type), (pid, rng_after))

    def test_ime_disabled_stays_disabled(self):
        pid, rng_after, _ = model(77, 1, 2, 50, 0)
        self.assertEqual(self.run_site(77, 1, 2, 50, 0, ime=0), (pid, rng_after))


class PidLoopPlanTests(unittest.TestCase):
    def test_attempts(self):
        self.assertEqual(build_odds_plan(64, 'pidloop').reroll_attempts, 129)
        self.assertEqual(build_odds_plan(256, 'pidloop').reroll_attempts, 32)
        plan = build_odds_plan(1, 'pidloop')
        self.assertEqual(plan.reroll_attempts, PIDLOOP_MAX_ATTEMPTS)
        self.assertLess(plan.effective_one_in, 1.001)
        # The legacy canonical cap is unchanged.
        self.assertEqual(build_odds_plan(1, 'auto').reroll_attempts, 1024)


if __name__ == '__main__':
    unittest.main()
