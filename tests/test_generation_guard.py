"""Execute the generated Thumb guard with an optional Unicorn test dependency."""
import struct
import unittest

from shiny_patcher import (
    HOOK_OWNER_FLAG_EWRAM_ADDR, build_canonical_create_mon_hook,
    build_generation_interrupt_guard, decode_thumb_bl_target,
)

try:
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE
    from unicorn.arm_const import (
        UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
        UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7,
        UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11,
        UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC,
    )
except ImportError:
    Uc = None


class GuardEncodingTests(unittest.TestCase):
    def test_call_target_and_literal_alignment(self):
        for cave in (0x400000, 0x400004):
            hook = build_generation_interrupt_guard(cave, 0x3A808)
            self.assertEqual((decode_thumb_bl_target(hook, 28) + cave) & 0xFFFFFFFF, 0x3A808)
            self.assertEqual(hook[-4:], struct.pack('<I', 0x04000208))
            self.assertEqual(len(hook) % 4, 0)


@unittest.skipIf(Uc is None, 'Install Unicorn to execute the generated ARM code')
class GuardExecutionTests(unittest.TestCase):
    def run_guard(self, initial_ime):
        base, target, end = 0x08000000, 0x08001000, 0x08003000
        cave, stack, ime = base + 0x2000, 0x03007000, 0x04000208
        cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        for start, size in ((base, 0x4000), (0x03000000, 0x8000), (0x04000000, 0x1000)):
            cpu.mem_map(start, size)
        cpu.mem_write(cave, build_generation_interrupt_guard(cave - base, target - base))
        cpu.mem_write(target, b'\x70\x47')  # bx lr; the callback checks the callee ABI
        cpu.mem_write(ime, struct.pack('<H', initial_ime))
        args = (0, 0xDEADBEEF, 1, 0x12345678)
        cpu.mem_write(stack, struct.pack('<4I', *args))
        regs = (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
                UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7,
                UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11)
        values = (0x03004360, 280, 5, 32, *range(0x44444444, 0x4444444C))
        for reg, value in zip(regs, values):
            cpu.reg_write(reg, value)
        cpu.reg_write(UC_ARM_REG_SP, stack)
        cpu.reg_write(UC_ARM_REG_LR, end | 1)
        called = []

        def at_instruction(uc, address, size, _):
            if address != target:
                return
            called.append(address)
            self.assertEqual([uc.reg_read(r) for r in regs[:4]], list(values[:4]))
            sp = uc.reg_read(UC_ARM_REG_SP)
            self.assertEqual(sp % 8, stack % 8)
            self.assertEqual(bytes(uc.mem_read(sp, 16)), struct.pack('<4I', *args))
            self.assertEqual(bytes(uc.mem_read(ime, 2)), b'\0\0')
            # A retail callee may clobber all argument/scratch registers.
            for index, reg in enumerate(regs[:4]):
                uc.reg_write(reg, 0xABCD0000 + index)

        cpu.hook_add(UC_HOOK_CODE, at_instruction)
        cpu.emu_start(cave | 1, end, count=100)
        self.assertEqual(called, [target])
        self.assertEqual(cpu.reg_read(UC_ARM_REG_SP), stack)
        self.assertEqual([cpu.reg_read(r) for r in regs[4:]], list(values[4:]))
        self.assertEqual(bytes(cpu.mem_read(stack, 16)), struct.pack('<4I', *args))
        self.assertEqual(bytes(cpu.mem_read(ime, 2)), struct.pack('<H', initial_ime))
        self.assertEqual(cpu.reg_read(UC_ARM_REG_R0), 0xABCD0000)

    def test_enabled_interrupts_restored(self):
        self.run_guard(1)

    def test_disabled_interrupts_stay_disabled(self):
        self.run_guard(0)


@unittest.skipIf(Uc is None, 'Install Unicorn to execute the generated ARM code')
class PrimaryHookExecutionTests(unittest.TestCase):
    """Control-flow tests, not a substitute for executing retail generation."""

    def run_hook(self, pids, *, owner=0, skip_caller=False):
        base, retry, cave, end = 0x08000000, 0x08001000, 0x08002000, 0x08003000
        stack, mon, caller = 0x03007000, 0x03004360, 0x08003801
        cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        for start, size in ((base, 0x4000), (0x03000000, 0x8000), (0x02000000, 0x40000)):
            cpu.mem_map(start, size)
        cpu.mem_write(cave, build_canonical_create_mon_hook(
            cave - base, retry - base, 3, 5, 6, (0x4640, 0x2138),
            (caller,) if skip_caller else (),
        ))
        cpu.mem_write(mon, struct.pack('<II', pids[0], 0))
        cpu.mem_write(stack + 24, struct.pack('<I', 32))
        cpu.mem_write(stack + 48, struct.pack('<I', caller))
        cpu.mem_write(HOOK_OWNER_FLAG_EWRAM_ADDR, struct.pack('<I', owner))
        cpu.reg_write(UC_ARM_REG_SP, stack)
        cpu.reg_write(UC_ARM_REG_LR, end | 1)
        saved_regs = (UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7,
                      UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11)
        saved_values = (0, 0x55555555, 280, 5, mon, 0x99999999, 0xAAAAAAAA, 0xBBBBBBBB)
        for reg, value in zip(saved_regs, saved_values):
            cpu.reg_write(reg, value)
        attempts = []

        def at_retry(uc, address, size, _):
            if address != retry:
                return
            self.assertEqual(uc.reg_read(UC_ARM_REG_R3), 32)
            attempts.append(address)
            self.assertLess(len(attempts), len(pids), 'Unexpected extra generation attempt')
            uc.mem_write(mon, struct.pack('<II', pids[len(attempts)], 0))
            # Model the caller returning from generation into the same BL hook.
            uc.reg_write(UC_ARM_REG_LR, end | 1)
            uc.reg_write(UC_ARM_REG_PC, cave | 1)

        cpu.hook_add(UC_HOOK_CODE, at_retry)
        cpu.emu_start(cave | 1, end, count=5000)
        self.assertEqual(cpu.reg_read(UC_ARM_REG_PC), end)
        self.assertEqual(cpu.reg_read(UC_ARM_REG_SP), stack)
        self.assertEqual([cpu.reg_read(r) for r in saved_regs], list(saved_values))
        self.assertEqual(cpu.reg_read(UC_ARM_REG_R0), mon)
        self.assertEqual(cpu.reg_read(UC_ARM_REG_R1), 0x38)
        return len(attempts), struct.unpack('<I', cpu.mem_read(stack + 20, 4))[0]

    def test_first_shiny_is_accepted_without_retry(self):
        self.assertEqual(self.run_hook([0]), (0, 0))

    def test_shiny_stops_retries_early(self):
        retries, _ = self.run_hook([0x00100000, 0])
        self.assertEqual(retries, 1)

    def test_retry_budget_exhausts_exactly(self):
        self.assertEqual(self.run_hook([0x00100000] * 4), (3, 0xA5A50000))

    def test_outer_owner_suppresses_primary_retries(self):
        self.assertEqual(self.run_hook([0x00100000], owner=1), (0, 0))

    def test_owned_caller_return_suppresses_primary_retries(self):
        self.assertEqual(self.run_hook([0x00100000], skip_caller=True), (0, 0))


if __name__ == '__main__':
    unittest.main()
